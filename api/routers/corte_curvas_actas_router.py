from fastapi import APIRouter
from datetime import date
import io
import logging
import threading
import time
from typing import Optional
from fastapi import Body, Depends, File, HTTPException, Query, Response, UploadFile
import pandas as pd
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.models.models import Variedad
from app.services.database_sync_service import obtener_plan_aprobado_df
from app.services.mva_service import generar_forecast_3_tramos
from app.services.recepcion_diaria_service import obtener_perfil_biologico_corte

logger = logging.getLogger("sop.api")
from api.deps import (
    _clean_val,
    _current_actor,
    _extraer_semanas_horizonte,
    _semana_actual_num,
)

router = APIRouter()

# NOTA ARQUITECTURA MULTI-WORKER (Uvicorn --workers > 1):
# _ACTAS_PLAN_CACHE vive en memoria por proceso (aislado por actor con TTL 30 min y _CCA_LOCK).
# Para escalar a múltiples workers, migrar a almacenamiento compartido por clave (actor, session_id):
#   1) Tabla SQLite/Redis `actas_plan_staging` o archivos Parquet/Pickle temporales en `data/tmp_actas/`
#      escritos de forma atómica (.tmp + os.replace) con limpieza por TTL.
#   2) Mantener la misma interfaz _set_actas_plan_cache / _get_actas_plan_cache / _pop_actas_plan_cache.
_ACTAS_PLAN_CACHE: dict[str, tuple[float, dict]] = {}
_ACTAS_PLAN_TTL_SEC = 1800.0
_ACTAS_DATA_CACHE: dict[str, tuple[float, dict]] = {}
_CORTE_DIARIO_CACHE: dict[tuple[str, str, str, str], tuple[float, dict]] = {}
_CURVAS_CACHE: dict[tuple[str, str, str, str, str], tuple[float, dict]] = {}
_CCA_LOCK = threading.Lock()
_CCA_TTL_SEC = 120.0


def _actas_actor_key() -> str:
    actor = str(_current_actor()[0] or "").strip().lower()
    return actor or "anon"


def _set_actas_plan_cache(entry: dict) -> None:
    now = time.monotonic()
    key = _actas_actor_key()
    with _CCA_LOCK:
        expired = [k for k, (ts, _) in _ACTAS_PLAN_CACHE.items() if now - ts > _ACTAS_PLAN_TTL_SEC]
        for k in expired:
            _ACTAS_PLAN_CACHE.pop(k, None)
        _ACTAS_PLAN_CACHE[key] = (now, entry)


def _get_actas_plan_cache() -> Optional[dict]:
    now = time.monotonic()
    key = _actas_actor_key()
    with _CCA_LOCK:
        hit = _ACTAS_PLAN_CACHE.get(key)
        if not hit:
            return None
        ts, entry = hit
        if now - ts > _ACTAS_PLAN_TTL_SEC:
            _ACTAS_PLAN_CACHE.pop(key, None)
            return None
        return entry


def _pop_actas_plan_cache() -> None:
    key = _actas_actor_key()
    with _CCA_LOCK:
        _ACTAS_PLAN_CACHE.pop(key, None)


def _ensure_actas_staging_table(db: Session) -> None:
    """Crea de forma idempotente la tabla de staging para contrapropuestas EN_REVISION."""
    from sqlalchemy import text as _sqlt
    db.execute(_sqlt("""
        CREATE TABLE IF NOT EXISTS actas_contrapropuesta_staging (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sede_id VARCHAR(20) NOT NULL DEFAULT 'CH',
            estado VARCHAR(30) NOT NULL DEFAULT 'EN_REVISION',
            archivo VARCHAR(255) NOT NULL DEFAULT '',
            fecha_generacion VARCHAR(40) NOT NULL DEFAULT '',
            tallos_solicitados FLOAT NOT NULL DEFAULT 0.0,
            tallos_contrapropuesta FLOAT NOT NULL DEFAULT 0.0,
            registros_produccion INTEGER NOT NULL DEFAULT 0,
            payload_json TEXT NOT NULL,
            actor VARCHAR(100) NOT NULL DEFAULT ''
        )
    """))
    db.flush()


def _df_to_split_dict(df: Optional[pd.DataFrame]) -> Optional[dict]:
    if df is None or not isinstance(df, pd.DataFrame):
        return None
    clean = df.where(pd.notnull(df), None)
    return {
        "columns": [str(c) for c in clean.columns],
        "data": clean.values.tolist(),
    }


def _split_dict_to_df(obj: Optional[dict]) -> Optional[pd.DataFrame]:
    if not obj or not isinstance(obj, dict):
        return None
    return pd.DataFrame(obj.get("data") or [], columns=obj.get("columns") or [])


def _save_actas_staging(
    db: Session,
    *,
    sede_id: str,
    archivo: str,
    tallos_solicitados: float,
    tallos_contrapropuesta: float,
    df_prod: pd.DataFrame,
    df_contra: pd.DataFrame,
    df_backwards: Optional[pd.DataFrame],
) -> dict:
    import json as _json
    from datetime import datetime as _dt
    from sqlalchemy import text as _sqlt

    _ensure_actas_staging_table(db)
    sede_norm = str(sede_id or "CH").strip().upper()
    fecha_gen = _dt.now().isoformat(timespec="seconds")
    payload_str = _json.dumps({
        "df_prod": _df_to_split_dict(df_prod),
        "df_contra": _df_to_split_dict(df_contra),
        "df_backwards": _df_to_split_dict(df_backwards),
    }, default=str)
    db.execute(
        _sqlt("UPDATE actas_contrapropuesta_staging SET estado = 'DESCARTADA' WHERE sede_id = :sede AND estado = 'EN_REVISION'"),
        {"sede": sede_norm},
    )
    db.execute(
        _sqlt("""
            INSERT INTO actas_contrapropuesta_staging
            (sede_id, estado, archivo, fecha_generacion, tallos_solicitados, tallos_contrapropuesta, registros_produccion, payload_json, actor)
            VALUES (:sede, 'EN_REVISION', :arch, :fgen, :tsol, :tcon, :reg, :pay, :act)
        """),
        {
            "sede": sede_norm,
            "arch": str(archivo or "plan.xlsx"),
            "fgen": fecha_gen,
            "tsol": float(tallos_solicitados or 0.0),
            "tcon": float(tallos_contrapropuesta or 0.0),
            "reg": int(len(df_prod)),
            "pay": payload_str,
            "act": _actas_actor_key(),
        },
    )
    db.commit()
    return {"fecha_generacion": fecha_gen, "estado": "EN_REVISION"}


def _load_actas_staging(db: Session, sede_id: Optional[str] = None) -> Optional[dict]:
    import json as _json
    from sqlalchemy import text as _sqlt
    from app.core.database import get_active_sede_id

    _ensure_actas_staging_table(db)
    sede_norm = str(sede_id or get_active_sede_id() or "CH").strip().upper()
    row = db.execute(
        _sqlt("""
            SELECT id, estado, archivo, fecha_generacion, tallos_solicitados, tallos_contrapropuesta, registros_produccion, payload_json
            FROM actas_contrapropuesta_staging
            WHERE sede_id = :sede AND estado = 'EN_REVISION'
            ORDER BY id DESC LIMIT 1
        """),
        {"sede": sede_norm},
    ).fetchone()
    if not row:
        return None
    raw = _json.loads(row[7])
    return {
        "id": int(row[0]),
        "estado": str(row[1]),
        "archivo": str(row[2]),
        "fecha_generacion": str(row[3]),
        "tallos_solicitados": float(row[4] or 0.0),
        "tallos_contrapropuesta": float(row[5] or 0.0),
        "registros_produccion": int(row[6] or 0),
        "df_prod": _split_dict_to_df(raw.get("df_prod")),
        "df_contra": _split_dict_to_df(raw.get("df_contra")),
        "df_backwards": _split_dict_to_df(raw.get("df_backwards")),
    }


def _update_actas_staging_estado(db: Session, nuevo_estado: str, sede_id: Optional[str] = None) -> int:
    from sqlalchemy import text as _sqlt
    from app.core.database import get_active_sede_id

    _ensure_actas_staging_table(db)
    sede_norm = str(sede_id or get_active_sede_id() or "CH").strip().upper()
    res = db.execute(
        _sqlt("UPDATE actas_contrapropuesta_staging SET estado = :est WHERE sede_id = :sede AND estado = 'EN_REVISION'"),
        {"est": nuevo_estado, "sede": sede_norm},
    )
    db.commit()
    return int(res.rowcount or 0)


def limpiar_cache_corte_curvas_actas() -> None:
    """Invalida los cachés en memoria de Corte Diario, Curvas y Actas."""
    with _CCA_LOCK:
        _CORTE_DIARIO_CACHE.clear()
        _CURVAS_CACHE.clear()
        _ACTAS_DATA_CACHE.clear()
        _ACTAS_PLAN_CACHE.clear()


@router.get("/api/corte-diario")
def get_corte_diario(
    semana: Optional[str] = Query(None),
    modo: str = Query("biologico"),
    festivos: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    from app.services.corte_service import (
        DIAS_SEMANA_NOMBRES,
        ajustar_porcentajes_enteros,
        calcular_capacidad_laboral,
        calcular_distribucion_diaria_porcentual,
        calcular_metricas_corte_diario,
        cargar_config_temporadas,
        consolidar_balance_temporadas,
        detectar_festivos_semana,
        generar_matriz_corte_diario,
        obtener_flores_activas_corte,
        obtener_info_temporada,
    )

    from app.core.database import db_sede_key
    festivos_key = (festivos or "").strip() if festivos is not None else "__default__"
    cache_key = (db_sede_key(db), str(semana or ""), str(modo), festivos_key)
    now = time.monotonic()
    with _CCA_LOCK:
        hit = _CORTE_DIARIO_CACHE.get(cache_key)
        if hit and (now - hit[0]) < _CCA_TTL_SEC:
            return hit[1]

    temporadas = cargar_config_temporadas(db=db)
    df_fc = generar_forecast_3_tramos(db, horizonte_semanas=52)
    sems_h = _extraer_semanas_horizonte(df_fc, 52)
    semana_target = semana if (semana and semana in sems_h) else (sems_h[0] if sems_h else _semana_actual_num())

    festivos_det = detectar_festivos_semana(semana_target)
    dias_sugeridos = [f[0] for f in festivos_det]
    dias_festivos = [x.strip() for x in festivos.split(",") if x.strip()] if festivos is not None else dias_sugeridos

    info_temp = obtener_info_temporada(semana_target, temporadas)
    horas, total_horas, lbl_jornada = calcular_capacidad_laboral(info_temp, dias_festivos)
    flores_db = obtener_flores_activas_corte(db)

    es_regla_temporada = bool(
        info_temp.get("es_temporada_domingo") or info_temp.get("s_pre") or info_temp.get("s_ini")
    )
    if modo == "biologico" and not es_regla_temporada:
        perfiles_bio = obtener_perfil_biologico_corte(db=db)
        regimen_clave = "LUNES_FESTIVO_5D" if "Lunes" in dias_festivos else "NORMAL_6D"
        pesos_raw = dict(perfiles_bio.get(regimen_clave, {})) if isinstance(perfiles_bio, dict) else {}
        if pesos_raw:
            for df_dia in dias_festivos:
                if df_dia in pesos_raw:
                    pesos_raw[df_dia] = 0.0
            tot_p = sum(float(v or 0.0) for v in pesos_raw.values())
            pesos_reg = {k: (float(v or 0.0) / tot_p * 100.0) for k, v in pesos_raw.items()} if tot_p > 0 else {}
        else:
            pesos_reg = {}
        if pesos_reg and sum(pesos_reg.values()) > 0 and flores_db:
            p_ent = ajustar_porcentajes_enteros(pesos_reg)
            p_ent["Total"] = sum(p_ent.values())
            config_diario = {fl: p_ent.copy() for fl in flores_db}
            df_config = pd.DataFrame(config_diario).T.reset_index().rename(columns={"index": "Flor"})
            df_config = df_config.reindex(columns=["Flor"] + DIAS_SEMANA_NOMBRES + ["Total"], fill_value=0)
        elif pesos_reg and sum(pesos_reg.values()) > 0:
            config_diario = {}
            df_config = pd.DataFrame(columns=["Flor"] + DIAS_SEMANA_NOMBRES + ["Total"])
        else:
            config_diario, df_config = calcular_distribucion_diaria_porcentual(info_temp, horas, total_horas, flores_db)
    else:
        config_diario, df_config = calcular_distribucion_diaria_porcentual(info_temp, horas, total_horas, flores_db)

    df_diario = generar_matriz_corte_diario(df_fc, semana_target, config_diario)
    metricas = calcular_metricas_corte_diario(df_diario, total_horas)

    totales_diario = {}
    if isinstance(df_diario, pd.DataFrame) and not df_diario.empty:
        for col in ["Vol. Semanal"] + DIAS_SEMANA_NOMBRES + ["Total Tallos"]:
            if col in df_diario.columns:
                totales_diario[col] = round(float(df_diario[col].sum()), 0)

    try:
        df_plan_app = obtener_plan_aprobado_df(db)
    except Exception as exc:
        logger.warning("No se pudo cargar plan aprobado en Corte Diario: %s", exc)
        df_plan_app = pd.DataFrame()
    df_res_seasons, kpis_t = consolidar_balance_temporadas(df_fc, df_plan_app, temporadas)
    tot_temp_plan = 0.0
    tot_temp_oferta = 0.0
    if isinstance(df_res_seasons, pd.DataFrame) and not df_res_seasons.empty:
        for col in ("Plan de Producción", "Oferta Biológica", "Diferencia"):
            if col in df_res_seasons.columns:
                df_res_seasons[col] = df_res_seasons[col].round(0)
        if "Plan de Producción" in df_res_seasons.columns:
            tot_temp_plan = float(df_res_seasons["Plan de Producción"].sum())
        if "Oferta Biológica" in df_res_seasons.columns:
            tot_temp_oferta = float(df_res_seasons["Oferta Biológica"].sum())
    totales_temporadas = {
        "plan": round(tot_temp_plan, 0),
        "oferta": round(tot_temp_oferta, 0),
        "diff": round(tot_temp_oferta - tot_temp_plan, 0),
        "cobertura": round((tot_temp_oferta * 100.0 / tot_temp_plan) if tot_temp_plan > 0 else 0.0, 1),
    }

    from app.core.config_provider import get_config
    flores_esp = [str(k).strip() for k in (get_config(db).especies or {}).keys() if str(k).strip()]
    flores_disp_out = sorted(set(flores_db) | set(flores_esp))

    payload = _clean_val({
        "semana_target": semana_target,
        "semanas": sems_h[:24],
        "modo": modo,
        "dias_nombres": DIAS_SEMANA_NOMBRES,
        "festivos_detectados": [f"{f[0]} ({f[1]})" for f in festivos_det],
        "festivos_detalle": [{"dia": f[0], "nombre": f[1]} for f in festivos_det],
        "dias_festivos": dias_festivos,
        "kpis": {**metricas, "total_horas": round(float(total_horas), 1), "lbl_jornada": str(lbl_jornada)},
        "distribucion_pct": df_config,
        "matriz_diaria": df_diario,
        "totales_diario": totales_diario,
        "balance_temporadas": df_res_seasons,
        "totales_temporadas": totales_temporadas,
        "kpis_temporadas": kpis_t,
        "temporadas": temporadas,
        "flores_disponibles": flores_disp_out,
    })
    with _CCA_LOCK:
        _CORTE_DIARIO_CACHE[cache_key] = (time.monotonic(), payload)
    return payload


@router.post("/api/corte-diario/temporadas")
def post_corte_diario_temporadas(payload: dict = Body(...), db: Session = Depends(get_db)):
    from app.services.corte_service import guardar_config_temporadas
    from app.core.cache_manager import invalidate_all_sop_caches

    rows = payload.get("temporadas", [])
    guardar_config_temporadas(rows, db=db)
    invalidate_all_sop_caches()
    return _clean_val({"ok": True, "temporadas": rows})


@router.post("/api/corte-diario/temporadas/restaurar")
def post_corte_diario_temporadas_restaurar(db: Session = Depends(get_db)):
    from app.services.corte_service import cargar_config_temporadas, restaurar_config_temporadas_estandar
    from app.core.cache_manager import invalidate_all_sop_caches

    restaurar_config_temporadas_estandar(db=db)
    invalidate_all_sop_caches()
    return _clean_val({"ok": True, "temporadas": cargar_config_temporadas(db=db)})


@router.get("/api/curvas")
def get_curvas(
    flor: Optional[str] = Query(None),
    q: Optional[str] = Query(None),
    sem_desde: Optional[str] = Query(None),
    sem_hasta: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    from app.services.forecast_service import calcular_curvas_dinamicas
    from app.services.curvas_service import obtener_historico_curvas_df
    from app.services.variedades_inv_service import obtener_sabanas_labores_semanales
    from app.services.capacidad_finita_service import DIAS_PREPARACION_CAMA

    from app.core.database import db_sede_key
    ckey = (db_sede_key(db), str(flor or ""), str(q or ""), str(sem_desde or ""), str(sem_hasta or ""))
    now = time.monotonic()
    with _CCA_LOCK:
        hit = _CURVAS_CACHE.get(ckey)
        if hit and (now - hit[0]) < _CCA_TTL_SEC:
            return hit[1]

    from app.services.variedad_service import obtener_variedades_operativas_sede

    vars_all = db.query(Variedad).order_by(Variedad.nombre.asc()).all()
    var_flor_map = {v.nombre: (v.flor or "Otro") for v in vars_all}
    var_ciclo_map = {v.nombre: int(v.dias_ciclo or 84) for v in vars_all}
    vars_operativas = obtener_variedades_operativas_sede(db)
    dyn = calcular_curvas_dinamicas(db=db) or {}

    analyzed = []
    for v in vars_operativas:
        d_info = dyn.get(v.nombre)
        if d_info:
            curva = [round(float(d_info.get(f"c{i}", 0.0) or 0.0) * 100.0, 2) for i in range(1, 16)]
            if sum(curva) > 0:
                analyzed.append((v, d_info, curva))
                continue
        curva_static = [round(float(getattr(v, f"c{i}", 0.0) or 0.0) * 100.0, 2) for i in range(1, 16)]
        if sum(curva_static) > 0:
            analyzed.append((v, {}, curva_static))

    por_flor = {}
    for v, _, _ in analyzed:
        fl = v.flor or "Otro"
        por_flor[fl] = por_flor.get(fl, 0) + 1

    filtered = analyzed
    if flor:
        filtered = [item for item in filtered if (item[0].flor or "").lower() == flor.lower()]
    if q:
        ql = q.strip().lower()
        filtered = [
            item for item in filtered
            if ql in (item[0].nombre or "").lower() or ql in (item[0].color or "").lower()
        ]

    catalogo = [{
        "id": v.id,
        "nombre": v.nombre,
        "flor": v.flor,
        "color": v.color or "-",
        "dia_inicio": int(d_info.get("dia_inicio") or v.dia_inicio or 0),
        "dia_pico": int(d_info.get("dia_pico") or v.dia_pico or 0),
        "dias_desb": int(v.dias_desb or 0),
        "corte_luz": int(v.corte_luz or 0),
        "dias_ciclo": int(v.dias_ciclo or 0),
        "aprov_pp_pct": round(float(d_info.get("aprov") if d_info.get("aprov") is not None else (v.aprov_pp or 0.0)) * 100.0, 1),
        "ciclos_analizados": int(d_info.get("num_ciclos_usado") or 0),
        "alpha_usado": round(float(d_info.get("alpha_usado") or 0.0), 2),
        "activo": bool(v.activo),
        "curva": curva,
    } for v, d_info, curva in filtered]

    # --- 1. Análisis por Flor y Periodo (historico_curvas + curvas suavizadas por calibración) ---
    df_hc = obtener_historico_curvas_df(db)
    analisis = {
        "sem_desde": "", "sem_hasta": "", "semanas_disponibles": [],
        "kpis": {"ciclos": 0, "plantas": 0, "tallos": 0, "aprov_pct": 0.0, "dia_inicio": 0, "dia_pico": 0},
        "resumen_flor": [],
        "dias_eje": [],
        "curvas_flor": {},
    }
    perdidas = {"total_perdidas": 0, "pct_sobre_plantas": 0.0, "causas": [], "lotes": []}

    if isinstance(df_hc, pd.DataFrame) and not df_hc.empty:
        df_h = df_hc.copy()
        df_h["_fip"] = pd.to_datetime(df_h["FechaInicioProduccion"], errors="coerce").dt.normalize()
        df_h["_fs"] = pd.to_datetime(df_h["FechaSiembra"], errors="coerce").dt.normalize()
        iso_vals = df_h["_fip"].dt.isocalendar()
        df_h["_sem"] = [
            f"{int(y)}{int(w):02d}" if pd.notna(y) and pd.notna(w) else None
            for y, w in zip(iso_vals.year, iso_vals.week)
        ]
        semanas_disp = sorted({s for s in df_h["_sem"].dropna().tolist()})
        sd = (sem_desde or "").replace("S", "").strip()
        sh = (sem_hasta or "").replace("S", "").strip()
        if not sd and not sh and semanas_disp:
            # Predeterminado: último mes (últimas 4 semanas registradas)
            sh = semanas_disp[-1]
            sd = semanas_disp[-4] if len(semanas_disp) >= 4 else semanas_disp[0]

        cortes_cols = [f"Corte {i}" for i in range(1, 16) if f"Corte {i}" in df_h.columns]
        for cc in cortes_cols:
            df_h[cc] = pd.to_numeric(df_h[cc], errors="coerce").fillna(0.0)
        df_h["NumeroPlantas"] = pd.to_numeric(df_h["NumeroPlantas"], errors="coerce").fillna(0.0)
        df_h["_dens"] = pd.to_numeric(df_h["DensidadSiembra"] if "DensidadSiembra" in df_h.columns else 0.0, errors="coerce").fillna(0.0)
        df_h["_area_m2"] = (df_h["NumeroPlantas"] / df_h["_dens"].where(df_h["_dens"] > 0)).fillna(0.0)
        df_h["_tallos"] = df_h[cortes_cols].sum(axis=1) if cortes_cols else 0.0
        df_h["_flor"] = df_h["Variedad"].map(lambda x: var_flor_map.get(str(x), "Otro"))
        df_h["_d_ini"] = (df_h["_fip"] - df_h["_fs"]).dt.days
        df_h["_d_ini"] = df_h["_d_ini"].where((df_h["_d_ini"] >= 40) & (df_h["_d_ini"] <= 120))
        # Día pico por lote: día inicio + índice del corte máximo
        if cortes_cols:
            c_vals = df_h[cortes_cols].values
            max_idx = c_vals.argmax(axis=1)
            df_h["_d_pico"] = df_h["_d_ini"] + max_idx
        else:
            df_h["_d_pico"] = df_h["_d_ini"]

        from app.core.config_provider import get_config
        especies_cfg = get_config(db).especies or {}

        def _build_resumen_flor(df_sub: pd.DataFrame) -> list[dict]:
            out = []
            for fl_name in sorted(df_sub["_flor"].unique().tolist()):
                if fl_name == "Otro":
                    continue
                sub = df_sub[df_sub["_flor"] == fl_name]
                pl = int(round(sub["NumeroPlantas"].sum()))
                tl = int(round(sub["_tallos"].sum()))
                sub_area = sub[sub["_area_m2"] > 0]
                area_m2 = round(float(sub_area["_area_m2"].sum()), 1)
                tl_area = float(sub_area["_tallos"].sum())
                d_ini_mean = float(sub["_d_ini"].mean()) if sub["_d_ini"].notna().any() else 74.0
                ciclo_trab_dias = sum(var_ciclo_map.get(str(vn), 84) for vn in sub["Variedad"]) / max(1, len(sub))
                esp_obj = especies_cfg.get(fl_name)
                dias_prep = int(getattr(esp_obj, "dias_preparacion_cama", DIAS_PREPARACION_CAMA) if esp_obj is not None and getattr(esp_obj, "dias_preparacion_cama", None) is not None else DIAS_PREPARACION_CAMA)
                out.append({
                    "flor": fl_name,
                    "ciclos": int(len(sub)),
                    "plantas": pl,
                    "tallos": tl,
                    "area_m2": area_m2,
                    "prod_real_tm2": round((tl_area / area_m2) if area_m2 > 0 else 0.0, 1),
                    "aprov_pct": round((tl / pl * 100.0) if pl > 0 else 0.0, 1),
                    "dia_inicio": int(round(sub["_d_ini"].mean())) if sub["_d_ini"].notna().any() else 0,
                    "dia_pico": int(round(sub["_d_pico"].mean())) if sub["_d_pico"].notna().any() else 0,
                    "ciclo_exacto_sem": round((d_ini_mean + 14.0 + dias_prep) / 7.0, 2),
                    "ciclo_trabajado_sem": round(ciclo_trab_dias / 7.0, 2),
                })
            return out

        sem_52_desde = (semanas_disp[-52] if len(semanas_disp) >= 52 else semanas_disp[0]) if semanas_disp else ""
        sem_52_hasta = semanas_disp[-1] if semanas_disp else ""
        df_52w = df_h[df_h["_sem"].notna() & (df_h["_sem"] >= sem_52_desde)] if sem_52_desde else df_h.iloc[0:0]
        sop_planeacion_52w = {
            "sem_desde": sem_52_desde,
            "sem_hasta": sem_52_hasta,
            "lotes": int(len(df_52w)),
            "resumen_flor": _build_resumen_flor(df_52w),
        }

        if sd:
            df_h = df_h[df_h["_sem"].notna() & (df_h["_sem"] >= sd)]
        if sh:
            df_h = df_h[df_h["_sem"].notna() & (df_h["_sem"] <= sh)]

        tot_ciclos = int(len(df_h))
        tot_plantas = int(round(df_h["NumeroPlantas"].sum()))
        tot_tallos = int(round(df_h["_tallos"].sum()))
        aprov_glob = round((tot_tallos / tot_plantas * 100.0) if tot_plantas > 0 else 0.0, 1)
        d_ini_glob = int(round(df_h["_d_ini"].mean())) if df_h["_d_ini"].notna().any() else 0
        d_pico_glob = int(round(df_h["_d_pico"].mean())) if df_h["_d_pico"].notna().any() else 0

        resumen_flor = _build_resumen_flor(df_h)

        # Curvas suavizadas por el modelo de calibración agrupadas por Flor y alineadas desde su Día Inicio promedio
        vars_periodo = set(df_h["Variedad"].dropna().astype(str).tolist())
        flor_curves_raw: dict[str, list[list[float]]] = {}
        flor_curves_fallback: dict[str, list[list[float]]] = {}
        for v, d_info, curva in analyzed:
            fl_name = v.flor or "Otro"
            if fl_name == "Otro":
                continue
            flor_curves_fallback.setdefault(fl_name, []).append(curva)
            if v.nombre in vars_periodo:
                flor_curves_raw.setdefault(fl_name, []).append(curva)

        flor_ini_map = {r["flor"]: r["dia_inicio"] for r in resumen_flor if r.get("dia_inicio")}
        dias_set = set()
        flor_series_map: dict[str, dict[int, float]] = {}
        for fl_name in sorted(flor_ini_map.keys() or flor_curves_fallback.keys()):
            c_list = flor_curves_raw.get(fl_name) or flor_curves_fallback.get(fl_name) or []
            if not c_list:
                continue
            d0 = int(flor_ini_map.get(fl_name) or 73)
            avg_c = [round(sum(row[i] for row in c_list) / len(c_list), 2) for i in range(15)]
            flor_series_map[fl_name] = {d0 + i: avg_c[i] for i in range(15)}
            for i in range(15):
                dias_set.add(d0 + i)

        dias_eje = sorted(dias_set)
        curvas_flor = {
            fl_name: [dmap.get(dv, None) for dv in dias_eje]
            for fl_name, dmap in sorted(flor_series_map.items())
        }

        resumen_variedad = {}
        corte_cols = [f"Corte {i}" for i in range(1, 16) if f"Corte {i}" in df_h.columns]
        for v_name, sub in df_h.groupby("Variedad"):
            pl_v = int(round(sub["NumeroPlantas"].sum()))
            tl_v = int(round(sub["_tallos"].sum()))
            c_sums = [float(pd.to_numeric(sub[c], errors="coerce").fillna(0).sum()) for c in corte_cols]
            tot_c = sum(c_sums)
            curva_v = [round((val / tot_c) * 100.0, 2) if tot_c > 0 else 0.0 for val in c_sums]
            resumen_variedad[str(v_name)] = {
                "ciclos": int(len(sub)),
                "plantas": pl_v,
                "tallos": tl_v,
                "aprov_pct": round((tl_v / pl_v * 100.0) if pl_v > 0 else 0.0, 1),
                "dia_inicio": int(round(sub["_d_ini"].mean())) if sub["_d_ini"].notna().any() else 0,
                "dia_pico": int(round(sub["_d_pico"].mean())) if sub["_d_pico"].notna().any() else 0,
                "curva": curva_v,
            }

        analisis = {
            "sem_desde": sd,
            "sem_hasta": sh,
            "semanas_disponibles": semanas_disp,
            "kpis": {
                "ciclos": tot_ciclos,
                "plantas": tot_plantas,
                "tallos": tot_tallos,
                "aprov_pct": aprov_glob,
                "dia_inicio": d_ini_glob,
                "dia_pico": d_pico_glob,
            },
            "resumen_flor": resumen_flor,
            "sop_planeacion_52w": sop_planeacion_52w,
            "resumen_variedad": resumen_variedad,
            "dias_eje": dias_eje,
            "curvas_flor": curvas_flor,
        }

        # --- 4. Calidad y Pérdidas (Camas Piloto) ---
        causas_cols = [
            "Torcidos", "Tres Puntos", "Ramificado", "Delgados", "D. Mecanico",
            "Vegetativo", "Corto", "Acaros", "Trips", "Pseudomonas",
            "Flor Centro Amarillo", "Mezcla", "Flor Abierta",
        ]
        present_causas = [c for c in causas_cols if c in df_h.columns]
        for cc in present_causas:
            df_h[cc] = pd.to_numeric(df_h[cc], errors="coerce").fillna(0.0)
        df_h["_perd"] = df_h[present_causas].sum(axis=1) if present_causas else 0.0
        tot_perd = int(round(df_h["_perd"].sum()))
        causas_list = []
        for cc in present_causas:
            val = int(round(df_h[cc].sum()))
            if val > 0:
                causas_list.append({
                    "causa": cc,
                    "tallos": val,
                    "pct_perdida": round((val / tot_perd * 100.0) if tot_perd > 0 else 0.0, 1),
                    "pct_plantas": round((val / tot_plantas * 100.0) if tot_plantas > 0 else 0.0, 2),
                })
        causas_list.sort(key=lambda x: x["tallos"], reverse=True)
        acum_pct = 0.0
        for c_it in causas_list:
            acum_pct = min(100.0, acum_pct + float(c_it["pct_perdida"] or 0.0))
            c_it["acum_pct"] = round(acum_pct, 1)

        lotes_df = df_h.sort_values("_fip", ascending=False).head(80)
        lotes_list = [{
            "variedad": str(r["Variedad"]),
            "flor": str(r["_flor"]),
            "bloque": str(r.get("Bloque") or "-"),
            "cama": str(r.get("Cama") or "-"),
            "fecha_cosecha": r["_fip"].strftime("%Y-%m-%d") if pd.notna(r["_fip"]) else "-",
            "plantas": int(round(r["NumeroPlantas"])),
            "tallos": int(round(r["_tallos"])),
            "perdidas": int(round(r["_perd"])),
            "aprov_pct": round((r["_tallos"] / r["NumeroPlantas"] * 100.0) if r["NumeroPlantas"] > 0 else 0.0, 1),
        } for _, r in lotes_df.iterrows()]

        perdidas = {
            "total_perdidas": tot_perd,
            "pct_sobre_plantas": round((tot_perd / tot_plantas * 100.0) if tot_plantas > 0 else 0.0, 1),
            "causas": causas_list,
            "lotes": lotes_list,
        }

    # --- 3. Labores en Cultivo (Desbotone & Arranques semana actual) ---
    iso = date.today().isocalendar()
    try:
        df_desb, df_arr = obtener_sabanas_labores_semanales(db, iso[1], iso[0])
    except Exception as exc:
        logger.warning("No se pudo obtener sábanas de labores en Curvas: %s", exc)
        df_desb, df_arr = pd.DataFrame(), pd.DataFrame()

    desb_rows = [{
        "bloque": str(r.get("Bloque") or "-"),
        "nave": str(r.get("Nave") or "-"),
        "cama": str(r.get("Cama") or "-"),
        "lado": str(r.get("Lado") or "-"),
        "variedad": str(r.get("Variedad") or "-"),
        "dia_desb": str(r.get("Día_Desb") or "-"),
        "fecha_siembra": str(r.get("Fecha Siembra") or "-")[:10],
        "fecha_proy": str(r.get("Fecha Proyectada Desbotone") or "-")[:10],
        "dia_proy": str(r.get("Día Proyectado") or "-"),
    } for _, r in df_desb.iterrows()] if isinstance(df_desb, pd.DataFrame) and not df_desb.empty else []

    arr_rows = [{
        "bloque": str(r.get("Bloque") or "-"),
        "nave": str(r.get("Nave") or "-"),
        "cama": str(r.get("Cama") or "-"),
        "lado": str(r.get("Lado") or "-"),
        "variedad": str(r.get("Variedad") or "-"),
        "fecha_siembra": str(r.get("Fecha Siembra") or "-")[:10],
        "fecha_errad": str(r.get("Fecha Erradicación") or "-")[:10],
        "plantas": int(float(r.get("Plantas en Cama") or 0)),
        "libera_sem": bool(r.get("Se Libera Esta Semana")),
    } for _, r in df_arr.iterrows()] if isinstance(df_arr, pd.DataFrame) and not df_arr.empty else []

    payload = _clean_val({
        "total_variedades": len(analyzed),
        "total_catalogo": len(vars_all),
        "total_filtradas": len(filtered),
        "por_flor": [{"flor": k, "cantidad": val} for k, val in por_flor.items()],
        "catalogo": catalogo,
        "analisis": analisis,
        "labores": {"semana": f"S{iso[0]}{iso[1]:02d}", "desbotone": desb_rows, "arranques": arr_rows},
        "perdidas": perdidas,
    })
    with _CCA_LOCK:
        _CURVAS_CACHE[ckey] = (time.monotonic(), payload)
    return payload


@router.post("/api/curvas/corte-luz")
def post_curvas_corte_luz(payload: dict = Body(...), db: Session = Depends(get_db)):
    from app.services.variedades_inv_service import actualizar_parametro_corte_luz

    cambios = payload.get("cambios")
    if not isinstance(cambios, list):
        if "nombre" in payload and "corte_luz" in payload:
            cambios = [{"nombre": payload["nombre"], "corte_luz": payload["corte_luz"]}]
        else:
            cambios = []

    updated = 0
    for item in cambios:
        nom = str(item.get("nombre") or "").strip()
        if not nom:
            continue
        val = float(item.get("corte_luz") or 0)
        ok, _ = actualizar_parametro_corte_luz(nom, val, db=db)
        if not ok:
            v_m = db.query(Variedad).filter(Variedad.nombre.ilike(nom)).first()
            if v_m:
                v_m.corte_luz = int(round(val))
                db.commit()
                ok = True
        if ok:
            updated += 1
    if updated > 0:
        from app.core.cache_manager import invalidate_all_sop_caches
        invalidate_all_sop_caches()
    return _clean_val({"ok": True, "actualizados": updated})


@router.get("/api/actas")
def get_actas(db: Session = Depends(get_db)):
    from app.core.config_provider import get_config
    from app.models.models import DistribucionMVA, Variedad
    from app.services.enraizamiento_service import clasificar_temporada_semana
    from app.services.produccion_service import obtener_resumen_plan_vigente

    from app.core.database import db_sede_key
    akey = f"{db_sede_key(db)}:summary"
    now = time.monotonic()
    with _CCA_LOCK:
        hit = _ACTAS_DATA_CACHE.get(akey)
        if hit and (now - hit[0]) < _CCA_TTL_SEC:
            return hit[1]

    resumen = obtener_resumen_plan_vigente(db=db) or {}
    df_plan = resumen.get("df_plan")
    if not isinstance(df_plan, pd.DataFrame) or df_plan.empty:
        df_plan = obtener_plan_aprobado_df(db)

    iso = date.today().isocalendar()
    sem_actual_num = f"{iso[0]}{iso[1]:02d}"

    grafica = []
    sems_disp, flores_disp, muestra = [], [], []
    if isinstance(df_plan, pd.DataFrame) and not df_plan.empty:
        df_p = df_plan.copy()
        df_p["Semana"] = df_p["Semana"].astype(str).str.split(".").str[0].str.strip()
        col_ped = "Tallos Pedidos (Plan)" if "Tallos Pedidos (Plan)" in df_p.columns else "Tallos Solicitados (Plan)"
        col_cap = "Tallos a Producir (Capacidad)" if "Tallos a Producir (Capacidad)" in df_p.columns else "Suma de Tallos"
        sems_disp = sorted(df_p["Semana"].dropna().unique().tolist())
        flores_disp = sorted(df_p["Flor"].dropna().astype(str).unique().tolist()) if "Flor" in df_p.columns else []
        g = df_p.groupby("Semana")[[col_ped, col_cap]].sum().reset_index().sort_values("Semana")
        grafica = [{
            "semana": str(r["Semana"]),
            "pedidos": round(float(r[col_ped]), 0),
            "capacidad": round(float(r[col_cap]), 0),
        } for _, r in g.iterrows()]
        muestra = df_p.to_dict(orient="records")

    tot_ped = float(resumen.get("total_pedidos", 0) or 0)
    tot_cap = float(resumen.get("total_capacidad", 0) or 0)
    cumpl = round((tot_cap / tot_ped * 100.0), 1) if tot_ped > 0 else 100.0

    # Tab 2: MVA
    cfg = get_config(db)
    finca_global = cfg.get_sede().codigo
    dist_records = db.query(DistribucionMVA).filter(
        DistribucionMVA.finca.in_([finca_global, "ALL"]),
        DistribucionMVA.variedad_nombre.isnot(None),
        DistribucionMVA.variedad_nombre != "",
        DistribucionMVA.porcentaje > 0,
    ).all()
    temporadas = sorted(list({r.temporada for r in dist_records if r.temporada})) or ["EVERYDAY"]

    desbalances = 0
    if dist_records:
        df_aud = pd.DataFrame([{
            "temporada": str(r.temporada or "").strip().upper(),
            "flor": str(r.flor or "").strip().upper(),
            "color": str(r.color or "").strip().upper(),
            "pct": (r.porcentaje or 0.0) * 100.0,
        } for r in dist_records])
        if not df_aud.empty:
            grp_a = df_aud.groupby(["temporada", "flor", "color"])["pct"].sum().reset_index()
            desbalances = int(len(grp_a[abs(grp_a["pct"] - 100.0) > 0.1]))

    dist_rows = sorted([{
        "id": r.id,
        "temporada": r.temporada,
        "flor": r.flor,
        "color": r.color,
        "variedad": r.variedad_nombre,
        "participacion_pct": round(float(r.porcentaje or 0.0) * 100.0, 2),
    } for r in dist_records], key=lambda x: (str(x["flor"] or "").lower(), str(x["color"] or "").lower(), str(x["variedad"] or "").lower()))

    from app.services.variedad_service import obtener_variedades_operativas_sede

    vars_catalogo = [{
        "nombre": str(v.nombre or "").strip(),
        "flor": str(v.flor or "").strip(),
        "color": str(v.color or "").strip(),
    } for v in obtener_variedades_operativas_sede(db) if v.nombre]

    sv_semanas = [
        s for s in sems_disp
        if str(s).isdigit() and "valentin" in clasificar_temporada_semana(int(s)).lower()
    ]

    from app.core.normalizers import build_goal_line, build_plan_header

    goal_lines = [
        build_goal_line("cumplimiento_mva_meta", "Cumplimiento Plan Maestro", 100.0, "%", "base", "actas"),
        build_goal_line("cumplimiento_mva_piso", "Piso Tolerancia Actas", 95.0, "%", "min", "actas"),
    ]
    plan_header = build_plan_header(
        module="actas",
        db=db,
        sede_id="CH",
        semana_corte=f"S{sem_actual_num}",
        horizonte_semanas=len(sems_disp),
        goal_lines=goal_lines,
    )

    staging = _load_actas_staging(db)
    contra_pendiente = None
    if staging and staging.get("df_contra") is not None:
        df_c = staging["df_contra"]
        contra_pendiente = {
            "id": staging["id"],
            "estado": staging["estado"],
            "archivo": staging["archivo"],
            "fecha_generacion": staging["fecha_generacion"],
            "tallos_solicitados": staging["tallos_solicitados"],
            "tallos_contrapropuesta": staging["tallos_contrapropuesta"],
            "registros_produccion": staging["registros_produccion"],
            "columnas": list(df_c.columns),
            "contrapropuesta": df_c,
        }

    payload = _clean_val({
        "contrapropuesta_pendiente": contra_pendiente,
        "sem_actual_num": sem_actual_num,
        "sv_semanas": sv_semanas,
        "goal_lines": goal_lines,
        "inv_policy": plan_header["inv_policy"],
        "meta": plan_header["meta"],
        "vocabulary": plan_header["vocabulary"],
        "plan_header": plan_header,
        "kpis": {
            "activo": bool(resumen.get("activo", False)),
            "num_semanas": int(resumen.get("num_semanas", len(sems_disp)) or 0),
            "semana_min": resumen.get("semana_min", sems_disp[0] if sems_disp else "-"),
            "semana_max": resumen.get("semana_max", sems_disp[-1] if sems_disp else "-"),
            "fecha_actualizacion": str(resumen.get("fecha_actualizacion", "-")),
            "total_pedidos": round(tot_ped, 0),
            "total_capacidad": round(tot_cap, 0),
            "variacion": round(float(resumen.get("variacion", tot_cap - tot_ped) or 0), 0),
            "sv_capacidad": round(float(resumen.get("sv_capacidad", 0) or 0), 0),
            "cumplimiento_pct": cumpl,
        },
        "grafica": grafica,
        "semanas": sems_disp,
        "flores": flores_disp,
        "muestra_plan": muestra,
        "mva": {
            "kpis": {
                "tipos_activos": len({r.flor for r in dist_records if r.flor}),
                "variedades_mva": len({r.variedad_nombre for r in dist_records if r.variedad_nombre}),
                "desbalances": desbalances,
                "temporadas_count": len(temporadas),
            },
            "temporadas": temporadas,
            "distribucion": dist_rows,
            "catalogo_variedades": vars_catalogo,
        },
    })
    with _CCA_LOCK:
        _ACTAS_DATA_CACHE[akey] = (time.monotonic(), payload)
    return payload


@router.get("/api/ingestas/estado")
def get_ingestas_estado(db: Session = Depends(get_db)):
    from app.core.upload_validator import obtener_estado_ingestas
    return _clean_val({"fuentes": obtener_estado_ingestas(db)})


@router.post("/api/ingestas/preview")
async def post_ingestas_preview(file: UploadFile = File(...)):
    from app.core.upload_validator import previsualizar_excel, validar_y_leer_upload

    content = await validar_y_leer_upload(file, (".xlsx", ".xls"))
    try:
        return _clean_val(previsualizar_excel(content, file.filename or "archivo.xlsx"))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/api/actas/plan/upload")
async def post_actas_plan_upload(file: UploadFile = File(...), db: Session = Depends(get_db)):
    from app.core.database import get_active_sede_id
    from app.core.upload_validator import validar_y_leer_upload
    from app.services.produccion_service import process_plan_produccion

    content = await validar_y_leer_upload(file, (".xlsx", ".xls"))
    sede_cod = str(get_active_sede_id() or "CH").strip().upper()
    try:
        df_prod, df_contra, df_backwards = process_plan_produccion(content, db, sede_id=sede_cod)
        if df_prod.empty:
            raise HTTPException(status_code=400, detail="No se generaron registros válidos del archivo.")
        t_sol = round(float(df_contra["Tallos Solicitados (Plan)"].sum()), 0) if "Tallos Solicitados (Plan)" in df_contra.columns else 0.0
        t_con = round(float(df_contra["Suma de Tallos"].sum()), 0) if "Suma de Tallos" in df_contra.columns else 0.0
        st_meta = _save_actas_staging(
            db,
            sede_id=sede_cod,
            archivo=file.filename or "plan.xlsx",
            tallos_solicitados=t_sol,
            tallos_contrapropuesta=t_con,
            df_prod=df_prod,
            df_contra=df_contra,
            df_backwards=df_backwards,
        )
        _set_actas_plan_cache({
            "df_prod": df_prod,
            "df_contra": df_contra,
            "df_backwards": df_backwards,
            "filename": file.filename,
        })
        with _CCA_LOCK:
            _ACTAS_DATA_CACHE.clear()
        return _clean_val({
            "ok": True,
            "estado": st_meta["estado"],
            "fecha_generacion": st_meta["fecha_generacion"],
            "archivo": file.filename,
            "contrapropuesta": df_contra,
            "columnas": list(df_contra.columns),
            "registros_produccion": len(df_prod),
            "tallos_solicitados": t_sol,
            "tallos_contrapropuesta": t_con,
        })
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/api/actas/plan/contrapropuesta/export")
def get_actas_plan_contrapropuesta_export(db: Session = Depends(get_db)):
    from app.core.database import get_active_sede_id
    from app.services.produccion_service import generar_contrapropuesta_formato_plan

    sede_cod = str(get_active_sede_id() or "CH").strip().upper()
    staging = _load_actas_staging(db, sede_id=sede_cod)
    df_contra = staging.get("df_contra") if staging else None
    if df_contra is None:
        cached = _get_actas_plan_cache()
        df_contra = cached.get("df_contra") if cached else None
    if df_contra is None:
        raise HTTPException(status_code=400, detail="Primero sube y procesa un archivo de plan semanal.")
    df_fmt = generar_contrapropuesta_formato_plan(df_contra)
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df_fmt.to_excel(writer, index=False, sheet_name=sede_cod[:31])
    return Response(
        content=buf.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename=Contrapropuesta_{sede_cod}_{date.today()}.xlsx"},
    )


@router.post("/api/actas/plan/guardar")
def post_actas_plan_guardar(payload: dict = Body(default={}), db: Session = Depends(get_db)):
    from app.core.database import get_active_sede_id
    from app.services.produccion_service import (
        aplicar_meta_productividad_plan,
        sincronizar_plan_maestro_y_detallado,
    )

    sede_cod = str(get_active_sede_id() or "CH").strip().upper()
    staging = _load_actas_staging(db, sede_id=sede_cod)
    if not staging or staging.get("df_prod") is None:
        staging = _get_actas_plan_cache()
    if not staging or staging.get("df_prod") is None:
        raise HTTPException(status_code=400, detail="No hay contrapropuesta en revisión para guardar en firme.")

    df_prod = staging["df_prod"]
    df_bw = staging.get("df_backwards")
    resumen_meta = {"aplicado": False}
    if bool(payload.get("aplicar_meta_productividad", False)):
        pct_extra = float(payload.get("pct_extra", 0.10) or 0.10)
        df_prod, df_bw, resumen_meta = aplicar_meta_productividad_plan(df_prod, df_bw, db=db, pct_extra_max=pct_extra)

    res_sync = sincronizar_plan_maestro_y_detallado(
        df_prod,
        df_backwards=df_bw,
        db=db,
        actualizar_detallado=False,
    )
    _update_actas_staging_estado(db, "APROBADA", sede_id=sede_cod)
    _pop_actas_plan_cache()
    from app.core.cache_manager import invalidate_all_sop_caches
    invalidate_all_sop_caches()
    return _clean_val({"ok": True, "resultado": res_sync, "resumen_meta": resumen_meta})


@router.delete("/api/actas/plan/contrapropuesta")
@router.post("/api/actas/plan/descartar")
def delete_actas_plan_contrapropuesta(db: Session = Depends(get_db)):
    """Descarta el borrador EN_REVISION de contrapropuesta de la sede activa."""
    from app.core.database import get_active_sede_id

    sede_cod = str(get_active_sede_id() or "CH").strip().upper()
    n = _update_actas_staging_estado(db, "DESCARTADA", sede_id=sede_cod)
    _pop_actas_plan_cache()
    with _CCA_LOCK:
        _ACTAS_DATA_CACHE.clear()
    return {"ok": True, "descartados": n}


@router.post("/api/actas/plan/aprobado/upload")
async def post_actas_plan_aprobado_upload(file: UploadFile = File(...), db: Session = Depends(get_db)):
    """Carga directa de Plan Aprobado Final (.xlsx) devuelto por Planeación sin recalcular contrapropuesta."""
    from app.core.database import get_active_sede_id
    from app.core.upload_validator import validar_y_leer_upload
    from app.services.produccion_service import sincronizar_plan_maestro_y_detallado

    content = await validar_y_leer_upload(file, (".xlsx", ".xls"))
    sede_cod = str(get_active_sede_id() or "CH").strip().upper()
    try:
        df_raw = pd.read_excel(io.BytesIO(content))
        if df_raw.empty:
            raise ValueError("El archivo Excel está vacío.")
        col_flor = next((c for c in ["Flor", "Flower"] if c in df_raw.columns), None)
        col_ped = next((c for c in ["Tallos Pedidos (Plan)", "Tallos Solicitados (Plan)", "Suma de Tallos"] if c in df_raw.columns), None)
        col_cap = next((c for c in ["Tallos a Producir (Capacidad)", "Suma de Tallos", "Tallos Pedidos (Plan)"] if c in df_raw.columns), None)
        for req_name, found in (("Flor/Flower", col_flor), ("Semana", "Semana" if "Semana" in df_raw.columns else None), ("Color", "Color" if "Color" in df_raw.columns else None), ("Variedad", "Variedad" if "Variedad" in df_raw.columns else None), ("Tallos", col_cap)):
            if not found:
                raise ValueError(f"Falta la columna requerida '{req_name}' en el Plan Aprobado Final.")

        df_aprob = pd.DataFrame({
            "Semana": df_raw["Semana"],
            "Flor": df_raw[col_flor].astype(str).str.strip(),
            "Color": df_raw["Color"].astype(str).str.strip(),
            "Variedad": df_raw["Variedad"].astype(str).str.strip(),
            "Tallos Pedidos (Plan)": pd.to_numeric(df_raw[col_ped], errors="coerce").fillna(0.0),
            "Tallos a Producir (Capacidad)": pd.to_numeric(df_raw[col_cap], errors="coerce").fillna(0.0),
        })
        df_aprob["Diferencia"] = df_aprob["Tallos a Producir (Capacidad)"] - df_aprob["Tallos Pedidos (Plan)"]
        df_aprob = df_aprob[df_aprob["Tallos a Producir (Capacidad)"] > 0].copy()
        if df_aprob.empty:
            raise ValueError("El archivo no contiene filas con tallos > 0.")

        res_sync = sincronizar_plan_maestro_y_detallado(
            df_aprob,
            df_backwards=None,
            db=db,
            actualizar_detallado=False,
        )
        _update_actas_staging_estado(db, "APROBADA", sede_id=sede_cod)
        _pop_actas_plan_cache()
        from app.core.cache_manager import invalidate_all_sop_caches
        invalidate_all_sop_caches()
        return _clean_val({
            "ok": True,
            "archivo": file.filename,
            "registros_cargados": len(df_aprob),
            "tallos_aprobados": round(float(df_aprob["Tallos a Producir (Capacidad)"].sum()), 0),
            "resultado": res_sync,
        })
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/api/actas/mva/guardar")
def post_actas_mva_guardar(payload: dict = Body(...), db: Session = Depends(get_db)):
    from app.core.config_provider import get_config
    from app.models.models import DistribucionMVA

    rows = payload.get("rows")
    if not isinstance(rows, list) or not rows:
        raise HTTPException(status_code=400, detail="No se recibieron filas válidas de matriz MVA para guardar.")

    # Regla de negocio S&OP: cada grupo (Temporada, Flor, Color) activo debe sumar exactamente 100% (±0.1%)
    sumas_grupo: dict[tuple[str, str, str], dict] = {}
    for r in rows:
        temp = str(r.get("temporada") or "").strip().upper()
        flor = str(r.get("flor") or "").strip()
        color = str(r.get("color") or "").strip()
        pct = float(r.get("participacion_pct", 0.0) or 0.0)
        if pct < 0 or pct > 100:
            raise HTTPException(status_code=400, detail=f"Porcentaje inválido ({pct}%) en {flor} · {color}.")
        if temp and flor and color:
            gk = (temp, flor.upper(), color.upper())
            if gk not in sumas_grupo:
                sumas_grupo[gk] = {"label": f"{temp} · {flor} · {color}", "tot": 0.0}
            sumas_grupo[gk]["tot"] += pct

    desbalances = [
        f"{info['label']}: {round(info['tot'], 2)}%"
        for info in sumas_grupo.values()
        if abs(info["tot"] - 100.0) > 0.1
    ]
    if desbalances:
        raise HTTPException(
            status_code=400,
            detail=f"No se puede guardar: la mezcla por Flor/Color debe sumar 100%. Desbalance en {', '.join(desbalances[:4])}",
        )

    finca_global = get_config(db).get_sede().codigo
    all_dist = db.query(DistribucionMVA).filter(DistribucionMVA.finca.in_([finca_global, "ALL"])).all()
    by_id = {d.id: d for d in all_dist}
    by_key = {
        (
            str(d.temporada or "").strip().upper(),
            str(d.flor or "").strip(),
            str(d.color or "").strip(),
            str(d.variedad_nombre or "").strip(),
        ): d
        for d in all_dist
    }
    actualizados = 0
    for r in rows:
        rid = r.get("id")
        pct = float(r.get("participacion_pct", 0.0) or 0.0) / 100.0
        if rid:
            obj = by_id.get(rid)
            if obj:
                if pct <= 0:
                    db.delete(obj)
                else:
                    obj.porcentaje = pct
                actualizados += 1
        else:
            if pct <= 0:
                continue
            temp = str(r.get("temporada") or "").strip().upper()
            flor = str(r.get("flor") or "").strip()
            color = str(r.get("color") or "").strip()
            var_nom = str(r.get("variedad") or "").strip()
            if not (temp and flor and color and var_nom):
                continue
            existente = by_key.get((temp, flor, color, var_nom))
            if existente:
                existente.porcentaje = pct
            else:
                nuevo = DistribucionMVA(
                    finca=finca_global,
                    temporada=temp,
                    flor=flor,
                    color=color,
                    variedad_nombre=var_nom,
                    porcentaje=pct,
                )
                db.add(nuevo)
                by_key[(temp, flor, color, var_nom)] = nuevo
            actualizados += 1
    db.commit()
    from app.core.cache_manager import invalidate_all_sop_caches
    invalidate_all_sop_caches()
    return {"ok": True, "actualizados": actualizados}


@router.post("/api/actas/variedad/crear")
def post_actas_variedad_crear(payload: dict = Body(...), db: Session = Depends(get_db)):
    from app.models.models import Variedad

    nombre = str(payload.get("nombre") or "").strip()
    flor = str(payload.get("flor") or "").strip()
    color = str(payload.get("color") or "").strip()
    if not nombre or not flor or not color:
        raise HTTPException(status_code=400, detail="Completa nombre, flor y color.")
    if db.query(Variedad).filter(Variedad.nombre.ilike(nombre)).first():
        raise HTTPException(status_code=400, detail="Esa variedad ya existe en el catálogo.")
    db.add(Variedad(nombre=nombre, flor=flor, color=color, dia_inicio=77, dia_pico=84, dias_desb=45, aprov_pp=0.85, c1=0.40, c2=0.60, activo=True))
    db.commit()
    from app.core.cache_manager import invalidate_all_sop_caches
    invalidate_all_sop_caches()
    return {"ok": True, "nombre": nombre}


@router.post("/api/actas/temporada/crear")
def post_actas_temporada_crear(payload: dict = Body(...), db: Session = Depends(get_db)):
    from app.core.config_provider import get_config
    from app.models.models import DistribucionMVA

    nueva = str(payload.get("nueva") or "").strip().upper()
    base = str(payload.get("base") or "").strip()
    if not nueva or not base:
        raise HTTPException(status_code=400, detail="Faltan temporada nueva o base.")
    if db.query(DistribucionMVA).filter(DistribucionMVA.temporada == nueva).first():
        raise HTTPException(status_code=400, detail=f"La temporada '{nueva}' ya existe.")
    finca_global = get_config(db).get_sede().codigo
    base_recs = db.query(DistribucionMVA).filter(DistribucionMVA.temporada == base).all()
    for br in base_recs:
        db.add(DistribucionMVA(
            finca=finca_global, temporada=nueva, flor=br.flor, color=br.color,
            variedad_nombre=br.variedad_nombre, porcentaje=br.porcentaje,
        ))
    db.commit()
    from app.core.cache_manager import invalidate_all_sop_caches
    invalidate_all_sop_caches()
    return {"ok": True, "temporada": nueva, "registros": len(base_recs)}


