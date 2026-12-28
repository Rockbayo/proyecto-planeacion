"""
Servicio de dominio para Capacidad, Ocupación, Cédulas de Cama y Bloque 07.
Centraliza la lógica de negocio, cachés TTL y persistencia fuera del router HTTP.
"""
from __future__ import annotations

import io
import json
import logging
import threading
import time
from datetime import date, datetime, timedelta
from typing import Any, Optional

import pandas as pd
from sqlalchemy.orm import Session, joinedload

from app.core.config_provider import get_config
from app.core.paths import get_data_dir
from app.models.models import EstadoSiembra, Siembra, Ubicacion, Variedad
from app.services.auditoria_service import registrar_evento_auditoria
from app.services.cedula_service import generar_cedula_html_card, obtener_cedulas_inventario_vivo
from app.services.dashboard_service import obtener_ocupacion_fisica_actual
from app.services.ingestar_siembra_service import persistir_siembra_actual_upload
from app.services.ocupacion_service import (
    AREA_BLOQUE_07_PROVISIONAL,
    calcular_ocupacion_semanal_52w,
    obtener_estado_ocupacion_actual,
    obtener_maestro_camas_df,
    obtener_resumen_maestro_camas,
)

logger = logging.getLogger(__name__)

_CAPACIDAD_CACHE: dict[str, tuple[float, dict]] = {}
_CEDULAS_CACHE: dict[str, tuple[float, list]] = {}
_CAPACIDAD_LOCK = threading.Lock()
_CAPACIDAD_TTL_SEC = 120.0


def limpiar_cache_capacidad() -> None:
    """Invalida los cachés de ocupación física y cédulas de inventario vivo."""
    with _CAPACIDAD_LOCK:
        _CAPACIDAD_CACHE.clear()
        _CEDULAS_CACHE.clear()


def _semana_actual_num() -> str:
    iso = date.today().isocalendar()
    return f"{iso[0]}{iso[1]:02d}"


def _aplicar_capacidad_operativa(
    ocupacion_fisica: dict,
    db: Session,
    resumen_maestro: Optional[dict] = None,
    semana_corte: str = "S202648",
) -> dict:
    if not isinstance(ocupacion_fisica, dict):
        return ocupacion_fisica
    from app.core.normalizers import normalizar_codigo_semana
    corte_norm = normalizar_codigo_semana(semana_corte, clamp_week=True) or "202648"
    corte_num = int(corte_norm)
    if int(_semana_actual_num()) >= corte_num:
        res = resumen_maestro or obtener_resumen_maestro_camas(db=db, semana_corte=f"S{corte_norm}")
        cap_op = float(res.get("post_transicion") or 0)
        if cap_op > 0:
            camas_occ = float(ocupacion_fisica.get("camas_comerciales_ocupadas") or ocupacion_fisica.get("camas_fisicas_ocupadas") or 0)
            ocupacion_fisica = dict(ocupacion_fisica)
            ocupacion_fisica["capacidad_nominal_camas"] = ocupacion_fisica.get("capacidad_camas", cap_op)
            ocupacion_fisica["capacidad_camas"] = cap_op
            ocupacion_fisica["ocupacion_pct"] = round((camas_occ / cap_op) * 100.0, 1)
    return ocupacion_fisica


def _obtener_meta_siembra() -> dict:
    from app.core.database import get_active_sede_id, obtener_ultima_ingesta_manifest
    from app.core.paths import get_sede_data_dir

    manifest = obtener_ultima_ingesta_manifest("siembra_activa")
    if manifest:
        return {
            "archivo": manifest["filename"],
            "fecha_carga": manifest["uploaded_at"],
            "sha256": manifest["sha256"],
            "filas_procesadas": manifest["filas_procesadas"],
        }
    meta_p = get_sede_data_dir(get_active_sede_id()) / "siembra_upload_meta.json"
    if meta_p.exists():
        try:
            with open(meta_p, "r", encoding="utf-8") as fh:
                return json.load(fh)
        except Exception:
            pass
    return {"archivo": "siembra_activa.xlsx", "fecha_carga": "-"}


def obtener_capacidad_base(db: Session) -> dict:
    """Calcula o reutiliza desde caché TTL el snapshot completo de capacidad y ocupación."""
    from app.core.database import db_sede_key
    ckey = f"{db_sede_key(db)}:base"
    now = time.monotonic()
    with _CAPACIDAD_LOCK:
        hit = _CAPACIDAD_CACHE.get(ckey)
        if hit and (now - hit[0]) < _CAPACIDAD_TTL_SEC:
            return hit[1]

    sede_info = get_config(db).get_sede()
    sem_corte_num = int(getattr(sede_info, "semana_corte_reduccion", 202648) or 202648)
    sem_corte_lbl = f"S{sem_corte_num}"
    occ_min_opt = float(getattr(sede_info, "ocupacion_min_optima_pct", 85.0) or 85.0)
    occ_max_opt = float(getattr(sede_info, "ocupacion_max_optima_pct", 95.0) or 95.0)

    resumen_maestro = obtener_resumen_maestro_camas(db=db, semana_corte=sem_corte_lbl)
    if isinstance(resumen_maestro, dict):
        resumen_maestro["semana_corte_num"] = sem_corte_num

    ocupacion_fisica = _aplicar_capacidad_operativa(
        obtener_ocupacion_fisica_actual(db=db),
        db=db,
        resumen_maestro=resumen_maestro,
        semana_corte=sem_corte_lbl,
    )
    if isinstance(ocupacion_fisica, dict):
        occ_pct = float(ocupacion_fisica.get("ocupacion_pct") or 0.0)
        ocupacion_fisica["status_ocupacion"] = "optimal" if occ_min_opt <= occ_pct <= occ_max_opt else "warning"

    df_maestro = obtener_maestro_camas_df(db=db, bloque=None)
    df_censo = obtener_estado_ocupacion_actual(db=db)
    oc_sem_res = calcular_ocupacion_semanal_52w(db=db)
    df_52w = oc_sem_res[0] if isinstance(oc_sem_res, tuple) else oc_sem_res

    sem_actual_int = int(_semana_actual_num())
    sem_actual_lbl = f"S{sem_actual_int}"

    sede_cod = str(getattr(sede_info, "codigo", "CH") or "CH").strip().upper()
    if (
        isinstance(df_censo, pd.DataFrame)
        and not df_censo.empty
        and isinstance(resumen_maestro, dict)
        and (sede_cod == "CH" or (isinstance(df_maestro, pd.DataFrame) and not df_maestro.empty))
    ):
        df_pb = resumen_maestro.get("por_bloque")
        if isinstance(df_pb, pd.DataFrame) and not df_pb.empty and "Camas_Post_S202648" in df_pb.columns:
            op_map = {str(r["Bloque"]).strip(): int(r["Camas_Post_S202648"]) for _, r in df_pb.iterrows()}
            baja_map = {str(r["Bloque"]).strip(): int(r.get("Bajas_S202648", 0)) for _, r in df_pb.iterrows()}
            for idx, r in df_censo.iterrows():
                b_code = str(r.get("Bloque", "")).strip()
                if b_code in op_map and str(r.get("Uso", "")) == "Comercial":
                    cap_op = op_map[b_code]
                    cap_orig = float(r.get("Camas_Capacidad") or 0.0)
                    occ = min(float(cap_op), float(r.get("Camas_Ocupadas_Hoy") or 0.0))
                    area_orig = float(r.get("Area_Productiva_m2") or 0.0)
                    m2_cama_prod = (area_orig / cap_orig) if (cap_orig > 0 and area_orig > 0) else float(r.get("m2_Por_Cama_Planos") or 0.0)
                    area_op = round(cap_op * m2_cama_prod, 1) if m2_cama_prod > 0 else area_orig
                    area_occ_b = float(r.get("Area_Ocupada_m2") or 0.0)
                    df_censo.at[idx, "Camas_Capacidad"] = cap_op
                    df_censo.at[idx, "Camas_Ocupadas_Hoy"] = round(occ, 1)
                    df_censo.at[idx, "Camas_Libres_Hoy"] = round(max(0.0, cap_op - occ), 1)
                    df_censo.at[idx, "Ocupacion_%"] = round((occ / cap_op * 100.0) if cap_op > 0 else 0.0, 1)
                    df_censo.at[idx, "Area_Productiva_m2"] = area_op
                    df_censo.at[idx, "Area_Libre_m2"] = round(max(0.0, area_op - area_occ_b), 1)
                    df_censo.at[idx, "Bajas_Programadas"] = baja_map.get(b_code, 0)

    sede_cod = str(getattr(sede_info, "codigo", "CH") or "CH").strip().upper()
    if isinstance(df_censo, pd.DataFrame):
        ubis_07 = db.query(Ubicacion).filter(Ubicacion.bloque == "07").all()
        if ubis_07 or sede_cod == "CH":
            ubi_07_ids = [u.id for u in ubis_07]
            siem_07 = (
                db.query(Siembra)
                .filter(Siembra.ubicacion_id.in_(ubi_07_ids), Siembra.estado == EstadoSiembra.EN_PRODUCCION)
                .all()
                if ubi_07_ids
                else []
            )
            camas_occ_07 = len({s.ubicacion_id for s in siem_07})
            area_07_raw = round(sum(float(u.area_m2 or 0.0) for u in ubis_07), 1)
            area_occ_07_raw = round(sum(float(s.area_m2 or 0.0) for s in siem_07), 1)
            area_07 = area_07_raw if (len(ubis_07) >= 8 and area_07_raw > 0) else round(AREA_BLOQUE_07_PROVISIONAL * 8, 1)
            area_occ_07 = (
                area_occ_07_raw
                if (len(ubis_07) >= 8 and area_occ_07_raw > 0)
                else round(AREA_BLOQUE_07_PROVISIONAL * min(8, camas_occ_07), 1)
            )
            fila_07 = {
                "Bloque": "07",
                "Uso": "Comercial",
                "Naves": 1,
                "Camas_Capacidad": 8,
                "Camas_Ocupadas_Hoy": float(min(8, camas_occ_07)),
                "Camas_Libres_Hoy": float(max(0, 8 - camas_occ_07)),
                "Ocupacion_%": round(min(8, camas_occ_07) / 8.0 * 100.0, 1),
                "Lotes_Sembrados": len(siem_07),
                "Camas_Compartidas": max(0, len(siem_07) - camas_occ_07),
                "Area_Planos_m2": area_07,
                "m2_Por_Cama_Planos": round(area_07 / 8.0, 2) if area_07 > 0 else 0.0,
                "Area_Productiva_m2": area_07,
                "Area_Ocupada_m2": area_occ_07,
                "Area_Libre_m2": round(max(0.0, area_07 - area_occ_07), 1),
                "Densidad_pl_m2": (
                    round(sum(int(s.plantas_sembradas or 0) for s in siem_07) / area_occ_07, 1)
                    if area_occ_07 > 0
                    else 0.0
                ),
            }
            if "Bloque" not in df_censo.columns or "07" not in df_censo["Bloque"].astype(str).values:
                df_censo = pd.concat([df_censo, pd.DataFrame([fila_07])], ignore_index=True)

    if isinstance(df_52w, pd.DataFrame) and not df_52w.empty and "Semana" in df_52w.columns:
        from app.core.normalizers import normalizar_codigo_semana
        sem_nums = pd.to_numeric(df_52w["Semana"].map(normalizar_codigo_semana), errors="coerce").fillna(0).astype(int)
        df_52w_fut = df_52w[sem_nums >= sem_actual_int]
        if not df_52w_fut.empty:
            df_52w = df_52w_fut
        df_52w = df_52w.head(52)

    area_tot = area_occ = area_lib = camas_lib = 0.0
    censo_totales = {
        "naves": 0, "capacidad": 0, "ocupadas": 0.0, "libres": 0.0,
        "ocupacion_pct": 0.0, "lotes": 0, "compartidas": 0, "area_m2": 0.0,
    }
    if isinstance(df_censo, pd.DataFrame) and not df_censo.empty:
        df_com = df_censo[df_censo["Uso"] == "Comercial"] if "Uso" in df_censo.columns else df_censo
        area_tot = float(df_com["Area_Productiva_m2"].sum()) if "Area_Productiva_m2" in df_com.columns else 0.0
        area_occ = float(df_com["Area_Ocupada_m2"].sum()) if "Area_Ocupada_m2" in df_com.columns else 0.0
        area_lib = float(df_com["Area_Libre_m2"].sum()) if "Area_Libre_m2" in df_com.columns else 0.0
        camas_lib = float(df_com["Camas_Libres_Hoy"].sum()) if "Camas_Libres_Hoy" in df_com.columns else 0.0
        cap_c = int(df_com["Camas_Capacidad"].sum()) if "Camas_Capacidad" in df_com.columns else 0
        occ_c = float(df_com["Camas_Ocupadas_Hoy"].sum()) if "Camas_Ocupadas_Hoy" in df_com.columns else 0.0
        censo_totales = {
            "naves": int(df_com["Naves"].sum()) if "Naves" in df_com.columns else 0,
            "capacidad": cap_c,
            "ocupadas": int(round(occ_c)),
            "libres": int(round(camas_lib)),
            "ocupacion_pct": round((occ_c / cap_c * 100.0) if cap_c > 0 else 0.0, 1),
            "lotes": int(df_com["Lotes_Sembrados"].sum()) if "Lotes_Sembrados" in df_com.columns else 0,
            "compartidas": int(df_com["Camas_Compartidas"].sum()) if "Camas_Compartidas" in df_com.columns else 0,
            "area_m2": round(area_tot, 1),
        }
    if isinstance(ocupacion_fisica, dict) and float(ocupacion_fisica.get("capacidad_camas") or 0) > 0:
        occ_com = float(ocupacion_fisica.get("camas_comerciales_ocupadas") or ocupacion_fisica.get("camas_fisicas_ocupadas") or 0)
        camas_lib = max(0.0, float(ocupacion_fisica["capacidad_camas"]) - occ_com)

    ciclos_anuales = float(getattr(sede_info, "ciclos_anuales_promedio", 3.5) or 3.5)
    meta_tallos_m2 = float(getattr(sede_info, "meta_tallos_m2_anual", 265.0) or 265.0)
    duracion_media_sem = round(52.14 / max(0.1, ciclos_anuales), 1)

    base = {
        "semana_actual": sem_actual_lbl,
        "ocupacion_fisica": ocupacion_fisica,
        "resumen_maestro": resumen_maestro,
        "area_resumen": {
            "area_total_m2": round(area_tot, 1),
            "area_ocupada_m2": round(area_occ, 1),
            "area_libre_m2": round(area_lib, 1),
            "area_uso_pct": round((area_occ / area_tot * 100.0) if area_tot > 0 else 0.0, 1),
            "camas_libres_hoy": round(camas_lib, 1),
        },
        "rotacion": {
            "ciclos_anuales": ciclos_anuales,
            "meta_tallos_m2": meta_tallos_m2,
            "duracion_media_sem": duracion_media_sem,
        },
        "censo_totales": censo_totales,
        "censo_bloques": df_censo,
        "ocupacion_52w": df_52w,
        "df_maestro": df_maestro,
    }
    with _CAPACIDAD_LOCK:
        _CAPACIDAD_CACHE[ckey] = (time.monotonic(), base)
    return base


def obtener_catalogo_capacidad(db: Session, bloque: Optional[str] = None) -> dict:
    from app.core.normalizers import build_goal_line, build_inv_policy

    base = obtener_capacidad_base(db)
    df_maestro = base["df_maestro"]
    if bloque and isinstance(df_maestro, pd.DataFrame) and not df_maestro.empty and "Bloque" in df_maestro.columns:
        df_cat = df_maestro[df_maestro["Bloque"].astype(str) == str(bloque)]
    else:
        df_cat = df_maestro
    res_m = base["resumen_maestro"] or {}
    occ_f = base["ocupacion_fisica"] or {}
    goal_lines = [
        build_goal_line("cap_actual", "Techo Operativo Actual", float(res_m.get("camas_comerciales_actual") or occ_f.get("capacidad_camas") or 0), "camas", "cap", "capacidad_52w"),
        build_goal_line("cap_post_corte", "Techo Post-Corte", float(res_m.get("camas_comerciales_reducida") or occ_f.get("capacidad_camas") or 0), "camas", "cap", "capacidad_52w"),
        build_goal_line("occ_optima_min", "Ocupación Mínima Óptima", round(float(occ_f.get("ocupacion_min_optima_pct") or 85.0), 1), "%", "min", "ocupacion"),
        build_goal_line("occ_optima_max", "Ocupación Máxima Óptima", round(float(occ_f.get("ocupacion_max_optima_pct") or 95.0), 1), "%", "cap", "ocupacion"),
        build_goal_line("camas_inv", "Camas Dedicadas INV", int(round(float(occ_f.get("camas_inv_ocupadas") or 0.0))), "camas", "inv", "ocupacion"),
    ]
    return {
        "semana_actual": base["semana_actual"],
        "ocupacion_fisica": base["ocupacion_fisica"],
        "resumen_maestro": base["resumen_maestro"],
        "area_resumen": base["area_resumen"],
        "rotacion": base["rotacion"],
        "censo_totales": base["censo_totales"],
        "censo_bloques": base["censo_bloques"],
        "ocupacion_52w": base["ocupacion_52w"],
        "catalogo_camas": df_cat,
        "total_catalogo": len(df_cat) if isinstance(df_cat, pd.DataFrame) else 0,
        "goal_lines": goal_lines,
        "inv_policy": build_inv_policy(ocupacion_fisica=occ_f),
    }


def _fecha_iso(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, datetime):
        return val.date().isoformat()
    if isinstance(val, date):
        return val.isoformat()
    return str(val).split()[0][:10]


def _obtener_todas_cedulas(db: Session) -> list[dict]:
    from app.core.database import db_sede_key
    ckey = f"{db_sede_key(db)}:all"
    now = time.monotonic()
    with _CAPACIDAD_LOCK:
        hit_ced = _CEDULAS_CACHE.get(ckey)
        if hit_ced and (now - hit_ced[0]) < _CAPACIDAD_TTL_SEC:
            return hit_ced[1]
    todas = obtener_cedulas_inventario_vivo(db)
    with _CAPACIDAD_LOCK:
        _CEDULAS_CACHE[ckey] = (time.monotonic(), todas)
    return todas


def filtrar_cedulas(
    db: Session,
    bloque: Optional[str] = None,
    variedad: Optional[str] = None,
    q: Optional[str] = None,
    fecha_desde: Optional[str] = None,
    fecha_hasta: Optional[str] = None,
) -> list[dict]:
    filtradas = _obtener_todas_cedulas(db)
    if bloque and bloque.lower() not in ("todos", "todas"):
        filtradas = [c for c in filtradas if str(c.get("bloque", "")).strip() == str(bloque).strip()]
    if variedad and variedad.lower() not in ("todos", "todas"):
        filtradas = [c for c in filtradas if str(c.get("variedad", "")).strip().lower() == str(variedad).strip().lower()]
    if q and q.strip():
        qn = q.strip().lower()
        filtradas = [
            c for c in filtradas
            if qn in str(c.get("concat", "")).lower()
            or qn in str(c.get("cama", "")).lower()
            or qn in str(c.get("variedad", "")).lower()
            or qn in str(c.get("flor", "")).lower()
            or qn in str(c.get("color", "")).lower()
        ]
    if fecha_desde:
        fd = _fecha_iso(fecha_desde)
        if fd:
            filtradas = [c for c in filtradas if _fecha_iso(c.get("fecha_siembra")) >= fd]
    if fecha_hasta:
        fh = _fecha_iso(fecha_hasta)
        if fh:
            filtradas = [c for c in filtradas if _fecha_iso(c.get("fecha_siembra")) <= fh]
    return filtradas


def obtener_cedulas_vista(
    db: Session,
    bloque: Optional[str] = None,
    variedad: Optional[str] = None,
    q: Optional[str] = None,
    fecha_desde: Optional[str] = None,
    fecha_hasta: Optional[str] = None,
    reciente_default: bool = False,
) -> dict:
    todas = _obtener_todas_cedulas(db)
    fechas = sorted({_fecha_iso(c.get("fecha_siembra")) for c in todas if c.get("fecha_siembra")})
    fecha_min = fechas[0] if fechas else ""
    fecha_max = fechas[-1] if fechas else ""
    reciente_desde = ""
    if fecha_max:
        try:
            reciente_desde = (date.fromisoformat(fecha_max) - timedelta(days=6)).isoformat()
        except Exception:
            reciente_desde = fecha_max

    if reciente_default and not fecha_desde and not fecha_hasta and not bloque and not variedad and not q:
        fecha_desde = reciente_desde
        fecha_hasta = fecha_max

    filtradas = filtrar_cedulas(
        db,
        bloque=bloque,
        variedad=variedad,
        q=q,
        fecha_desde=fecha_desde,
        fecha_hasta=fecha_hasta,
    )

    por_fecha = todas
    if fecha_desde:
        fd = _fecha_iso(fecha_desde)
        if fd:
            por_fecha = [c for c in por_fecha if _fecha_iso(c.get("fecha_siembra")) >= fd]
    if fecha_hasta:
        fh = _fecha_iso(fecha_hasta)
        if fh:
            por_fecha = [c for c in por_fecha if _fecha_iso(c.get("fecha_siembra")) <= fh]

    bloques = sorted({str(c["bloque"]) for c in por_fecha if c.get("bloque")})
    por_bloq = (
        por_fecha
        if (not bloque or bloque.lower() in ("todos", "todas"))
        else [c for c in por_fecha if str(c.get("bloque", "")).strip() == str(bloque).strip()]
    )
    variedades = sorted({str(c["variedad"]) for c in por_bloq if c.get("variedad")})
    meta_s = _obtener_meta_siembra()
    return {
        "total": len(filtradas),
        "total_inventario": len(todas),
        "totales": {
            "lotes": len(filtradas),
            "plantas": sum(int(c.get("plantas") or 0) for c in filtradas),
        },
        "bloques": bloques,
        "variedades": variedades,
        "fecha_min": fecha_min,
        "fecha_max": fecha_max,
        "reciente_desde": reciente_desde,
        "reciente_hasta": fecha_max,
        "ultima_fecha_siembra": fecha_max,
        "ultima_carga_fecha": meta_s.get("fecha_carga", "-"),
        "ultima_carga_archivo": meta_s.get("archivo", "-"),
        "cedulas": [{**c, "html_card": generar_cedula_html_card(c)} for c in filtradas],
    }


def validar_y_persistir_siembra_upload(filename: str, content: bytes) -> dict:
    import openpyxl

    wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True)
    sheets = wb.sheetnames
    wb.close()
    if "Export" not in sheets:
        raise ValueError("El archivo no contiene la hoja 'Export'.")
    return persistir_siembra_actual_upload(filename or "siembra_activa.xlsx", content)


def _ensure_ubicacion_bloque07(db: Session, cama_num: int, area_m2: float = 0.0) -> Ubicacion:
    cama_str = str(int(cama_num))
    ubi = db.query(Ubicacion).filter(Ubicacion.bloque == "07", Ubicacion.cama == cama_str).first()
    if ubi is None:
        ubi = Ubicacion(
            sede="CH",
            bloque="07",
            nave="01",
            lado="A",
            cama=cama_str,
            area_m2=float(area_m2 or 0.0),
            capacidad_plantas=5200,
        )
        db.add(ubi)
        db.flush()
    return ubi


def obtener_estado_bloque07(db: Session) -> dict:
    ubis = db.query(Ubicacion).filter(Ubicacion.bloque == "07").all()
    ubi_by_cama = {str(u.cama).split(".")[0].strip(): u for u in ubis}
    ubi_ids = [u.id for u in ubis]
    siembras_activas = (
        db.query(Siembra)
        .options(joinedload(Siembra.variedad))
        .filter(Siembra.ubicacion_id.in_(ubi_ids), Siembra.estado == EstadoSiembra.EN_PRODUCCION)
        .all()
        if ubi_ids
        else []
    )
    by_ubi_id: dict[int, list] = {}
    for s in siembras_activas:
        by_ubi_id.setdefault(s.ubicacion_id, []).append(s)

    camas = []
    for n in range(1, 9):
        u = ubi_by_cama.get(str(n))
        lotes = by_ubi_id.get(u.id, []) if u else []
        if not lotes:
            camas.append({
                "cama": n,
                "ocupada": False,
                "siembra_id": None,
                "variedad_id": None,
                "variedad": "",
                "flor": "",
                "color": "",
                "fecha_siembra": "",
                "plantas_sembradas": 0,
                "area_m2": float(u.area_m2 or 0.0) if u else 0.0,
            })
        else:
            for s in lotes:
                v = s.variedad
                camas.append({
                    "cama": n,
                    "ocupada": True,
                    "siembra_id": s.id,
                    "variedad_id": s.variedad_id,
                    "variedad": v.nombre if v else "",
                    "flor": v.flor if v else "",
                    "color": v.color if v else "",
                    "fecha_siembra": s.fecha_siembra.strftime("%Y-%m-%d") if s.fecha_siembra else "",
                    "plantas_sembradas": int(s.plantas_sembradas or 0),
                    "area_m2": float(s.area_m2 or 0.0),
                })

    from app.services.variedad_service import obtener_variedades_operativas_sede

    variedades = [
        {"id": v.id, "nombre": v.nombre, "flor": v.flor, "color": v.color}
        for v in obtener_variedades_operativas_sede(db)
    ]
    return {
        "camas": camas,
        "variedades": variedades,
        "ocupadas": len({c["cama"] for c in camas if c["ocupada"]}),
        "total_camas": 8,
    }


def registrar_siembra_bloque07(db: Session, payload: dict, actor: tuple[str, ...]) -> int:
    cama = int(payload.get("cama") or 0)
    es_parcial = bool(payload.get("es_parcial"))
    variedad_id = int(payload.get("variedad_id") or 0)
    fecha_str = str(payload.get("fecha_siembra") or "").strip()
    plantas = int(payload.get("plantas_sembradas") or 0)
    area_m2 = float(payload.get("area_m2") or 0.0)

    if not es_parcial:
        ubis = db.query(Ubicacion).filter(Ubicacion.bloque == "07").all()
        ubi_by_id = {
            u.id: int(str(u.cama).split(".")[0].strip())
            for u in ubis
            if str(u.cama).split(".")[0].strip().isdigit()
        }
        ocupadas_set = {
            ubi_by_id[s.ubicacion_id]
            for s in (
                db.query(Siembra)
                .filter(Siembra.ubicacion_id.in_(list(ubi_by_id.keys())), Siembra.estado == EstadoSiembra.EN_PRODUCCION)
                .all()
                if ubi_by_id
                else []
            )
            if s.ubicacion_id in ubi_by_id
        }
        cama = next((n for n in range(1, 9) if n not in ocupadas_set), 0)
        if cama == 0:
            raise ValueError("Las 8 camas del Bloque 07 están ocupadas. Activa 'Siembra parcial' si deseas compartir una cama.")
    elif cama < 1 or cama > 8:
        raise ValueError("La cama debe estar entre 1 y 8.")

    if not variedad_id or plantas <= 0 or not fecha_str:
        raise ValueError("Completa variedad, fecha de siembra y cantidad de plantas (> 0).")
    try:
        fecha_dt = datetime.strptime(fecha_str[:10], "%Y-%m-%d").date()
    except ValueError as exc:
        raise ValueError("Formato de fecha inválido (usa YYYY-MM-DD).") from exc

    var = db.query(Variedad).filter(Variedad.id == variedad_id).first()
    if not var:
        raise LookupError("Variedad no encontrada.")

    ubi = _ensure_ubicacion_bloque07(db, cama, area_m2=area_m2)
    if area_m2 > 0:
        ubi.area_m2 = area_m2

    nueva = Siembra(
        ubicacion_id=ubi.id,
        variedad_id=var.id,
        fecha_siembra=fecha_dt,
        area_m2=area_m2,
        plantas_sembradas=plantas,
        plantas_muertas=0,
        estado=EstadoSiembra.EN_PRODUCCION,
    )
    db.add(nueva)
    db.commit()
    registrar_evento_auditoria(db, *actor, f"Registro manual Bloque 07 Cama {cama}: {var.nombre} ({plantas:,} pl)")
    return nueva.id


def finalizar_siembra_bloque07(db: Session, siembra_id: int, actor: tuple[str, ...]) -> int:
    if not siembra_id:
        raise ValueError("Falta el ID de siembra.")
    s = (
        db.query(Siembra)
        .join(Ubicacion, Siembra.ubicacion_id == Ubicacion.id)
        .filter(Siembra.id == siembra_id, Ubicacion.bloque == "07")
        .first()
    )
    if not s:
        raise LookupError("Siembra del Bloque 07 no encontrada.")
    s.estado = EstadoSiembra.TERMINADO
    db.commit()
    registrar_evento_auditoria(db, *actor, f"Finalización cama Bloque 07 (siembra #{siembra_id})")
    return siembra_id
