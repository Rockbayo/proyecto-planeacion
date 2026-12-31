from fastapi import APIRouter
import logging
import threading
import time
from typing import Optional
from fastapi import Body, Depends, HTTPException, Query, Response
import pandas as pd
from sqlalchemy.orm import Session
from app.core.config_provider import get_config
from app.core.database import get_db
from app.models.models import EjecucionEnraizamiento

logger = logging.getLogger("sop.api")
from api.deps import (
    _clean_val,
    _current_actor,
    _semana_actual_num,
)

router = APIRouter()

_ENRAIZAMIENTO_CACHE: dict[str, tuple[float, dict]] = {}
_ENRAIZAMIENTO_LOCK = threading.Lock()
_ENRAIZAMIENTO_TTL_SEC = 120.0


def limpiar_cache_enraizamiento() -> None:
    """Invalida el caché resumen de ejecución de enraizamiento."""
    with _ENRAIZAMIENTO_LOCK:
        _ENRAIZAMIENTO_CACHE.clear()


@router.get("/api/enraizamiento")
def get_enraizamiento(db: Session = Depends(get_db)):
    from app.core.database import db_sede_key
    ekey = f"{db_sede_key(db)}:summary"
    now = time.monotonic()
    with _ENRAIZAMIENTO_LOCK:
        hit = _ENRAIZAMIENTO_CACHE.get(ekey)
        if hit and (now - hit[0]) < _ENRAIZAMIENTO_TTL_SEC:
            return hit[1]

    rows = db.query(EjecucionEnraizamiento).order_by(EjecucionEnraizamiento.semana_enraizamiento.desc()).all()
    sems = sorted(set(str(r.semana_enraizamiento) for r in rows if r.semana_enraizamiento))
    last3 = set(sems[-3:])
    total_prog = sum(int(r.esquejes_programados or 0) for r in rows)
    total_real = sum(int(r.esquejes_reales or 0) for r in rows)
    esq_3w = sum(int(r.esquejes_reales or r.esquejes_programados or 0) for r in rows if str(r.semana_enraizamiento) in last3)
    cam_3w = sum(float(r.camas_reales or 0) for r in rows if str(r.semana_enraizamiento) in last3)

    por_semana = {}
    for r in rows:
        s = f"S{r.semana_enraizamiento}"
        if s not in por_semana:
            por_semana[s] = {"semana": s, "programados": 0, "reales": 0, "camas": 0.0}
        por_semana[s]["programados"] += int(r.esquejes_programados or 0)
        por_semana[s]["reales"] += int(r.esquejes_reales or 0)
        por_semana[s]["camas"] += float(r.camas_reales or 0)

    detalle = [{
        "semana": f"S{r.semana_enraizamiento}",
        "flor": r.flor,
        "variedad": r.variedad,
        "bloque": r.bloque_destino,
        "esquejes_programados": int(r.esquejes_programados or 0),
        "esquejes_reales": int(r.esquejes_reales or 0),
        "camas_reales": int(round(float(r.camas_reales or 0))),
        "cumplimiento_pct": round(float(r.cumplimiento_pct or 0), 1),
        "estado": r.estado,
    } for r in rows[:120]]

    from app.core.normalizers import build_goal_line

    cfg = get_config(db)
    umb_enr = round(float(cfg.get_umbral_cumplimiento_pct() or 95.0), 1)
    cap_cama = float((cfg.get_constantes_enraizamiento() or {}).get("cap_cama", 5200))
    goal_lines = [
        build_goal_line("cumplimiento_minimo", "Cumplimiento Mínimo S&OP", umb_enr, "%", "min", "enraizamiento"),
        build_goal_line("cumplimiento_objetivo", "Meta Ejecución Plan", 100.0, "%", "base", "enraizamiento"),
        build_goal_line("capacidad_cama_esquejes", "Capacidad Estándar por Cama", cap_cama, "esquejes", "cap", "enraizamiento"),
    ]

    payload = _clean_val({
        "kpis": {
            "total_registros": len(rows),
            "esquejes_3w": esq_3w,
            "camas_3w": int(round(cam_3w)),
            "cumplimiento_global_pct": round((total_real * 100.0 / total_prog) if total_prog > 0 else 100.0, 1),
        },
        "por_semana": [
            {**x, "camas": int(round(float(x.get("camas") or 0)))}
            for x in sorted(por_semana.values(), key=lambda x: x["semana"])[-12:]
        ],
        "detalle": detalle,
        "goal_lines": goal_lines,
    })
    with _ENRAIZAMIENTO_LOCK:
        _ENRAIZAMIENTO_CACHE[ekey] = (time.monotonic(), payload)
    return payload


def _normalizar_inventario_cama_estandar(df_inv: pd.DataFrame, cap_cama: int) -> pd.DataFrame:
    """Normaliza columnas operativas de inventario a múltiplos de cap_cama (ConfigProvider) sin alterar conteos físicos."""
    if not isinstance(df_inv, pd.DataFrame) or df_inv.empty or cap_cama <= 0 or "Esquejes_Requeridos" not in df_inv.columns:
        return df_inv
    from app.services.enraizamiento_service import (
        calcular_esquejes_efectivos_clavar,
        modular_esquejes_cama_completa,
    )
    umbral_min = cap_cama // 2
    df_out = df_inv.copy()
    df_out["Esquejes_Requeridos"] = df_out["Esquejes_Requeridos"].apply(
        lambda v: modular_esquejes_cama_completa(int(round(float(v or 0))), cap_cama, min_camas=1 if float(v or 0) >= umbral_min else 0)
    )
    for col_m in ("Compensacion_Volumen", "Reprogramado_Siguiente_Semana"):
        if col_m in df_out.columns:
            df_out[col_m] = df_out[col_m].apply(
                lambda v: (
                    -modular_esquejes_cama_completa(abs(int(round(float(v or 0)))), cap_cama)
                    if float(v or 0) < 0
                    else modular_esquejes_cama_completa(int(round(float(v or 0))), cap_cama)
                )
            )
    if "Total_Disponible" in df_out.columns:
        df_out["Diferencia_Saldo"] = pd.to_numeric(df_out["Total_Disponible"], errors="coerce").fillna(0).astype(int) - df_out["Esquejes_Requeridos"].astype(int)
    df_out["Esquejes_Efectivos_Clavar"] = df_out.apply(calcular_esquejes_efectivos_clavar, axis=1)
    return df_out


def _sincronizar_ejecucion_desde_plano(df_ejec: pd.DataFrame, plano: dict, cap_cama: int) -> pd.DataFrame:
    """Sincroniza Esquejes_Programados en ejecución con el plano operativo vigente (SSOT)."""
    if not isinstance(df_ejec, pd.DataFrame) or df_ejec.empty or cap_cama <= 0 or "Esquejes_Programados" not in df_ejec.columns:
        return df_ejec
    from app.services.enraizamiento_service import modular_esquejes_cama_completa, normalizar_codigo_semana
    umbral_min = cap_cama // 2
    df_out = df_ejec.copy()
    det = plano.get("df_plano_detallado") if isinstance(plano, dict) else None
    if isinstance(det, pd.DataFrame):
        det_rows = [dict(r) for _, r in det.iterrows()]
    elif isinstance(det, list):
        det_rows = [dict(r) for r in det]
    else:
        det_rows = []

    def _nv(x):
        return str(x or "").strip().lower()

    def _ns(x):
        return normalizar_codigo_semana(str(x or "").strip())

    def _nf(x):
        # Fecha normalizada 'YYYY-MM-DD' o '' (no funde por nan/none/0).
        val = str(x or "").strip()
        return "" if val.lower() in ("", "nan", "none", "nat", "0", "0.0") else val[:10]

    # SOP-LOGIC-07b A4: la llave PRIMARIA es por TRAMO (variedad + fecha_clavado + fecha_siembra + bloque),
    # para NO fundir dos clavados del mismo día de la semana en fechas distintas (p.ej. dos martes), ni dos
    # tramos del mismo día con siembra distinta. Solo cuando una fila no tiene fechas (semana en curso o
    # datos antiguos) se cae a la llave por nombre de día (variedad + siembra + dia + bloque) y luego a
    # (variedad + siembra). Un lote cancelado trae Esquejes=0: 0 también es un valor válido del mapa.
    map_tramo, map_full, map_vs = {}, {}, {}
    for r in det_rows:
        v = _nv(r.get("Variedad"))
        s = _ns(r.get("Semana_Siembra"))
        fc = _nf(r.get("Fecha_Clavado"))
        fs = _nf(r.get("Fecha_Siembra"))
        dia = str(r.get("Dia_Clavado") or r.get("Dia_Programado") or "").strip().lower()
        blq = str(r.get("Bloque_Destino") or "").strip().lower()
        esq = int(round(float(r.get("Esquejes") or 0)))
        if fc and fs:
            map_tramo[(v, fc, fs, blq)] = map_tramo.get((v, fc, fs, blq), 0) + esq
        map_full[(v, s, dia, blq)] = map_full.get((v, s, dia, blq), 0) + esq
        map_vs[(v, s)] = map_vs.get((v, s), 0) + esq

    def _resolver(r):
        v = _nv(r.get("Variedad"))
        s = _ns(r.get("Semana_Siembra_Proyectada") or r.get("Semana_Siembra"))
        fc = _nf(r.get("Fecha_Clavado"))
        fs = _nf(r.get("Fecha_Siembra"))
        dia = str(r.get("Dia_Clavado") or r.get("Dia_Programado") or "").strip().lower()
        blq = str(r.get("Bloque_Destino") or "").strip().lower()
        if fc and fs and (v, fc, fs, blq) in map_tramo:
            return map_tramo[(v, fc, fs, blq)]
        if (v, s, dia, blq) in map_full:
            return map_full[(v, s, dia, blq)]
        if (v, s) in map_vs:
            return map_vs[(v, s)]
        # Sin partida correspondiente en el plano: conservar su programado modulado.
        base = int(round(float(r.get("Esquejes_Programados") or 0)))
        return modular_esquejes_cama_completa(base, cap_cama, min_camas=1 if base >= umbral_min else 0)

    df_out["Esquejes_Programados"] = df_out.apply(_resolver, axis=1)
    return df_out


@router.get("/api/enraizamiento/plano")
def get_enraizamiento_plano(
    semana: Optional[str] = Query(None),
    op_fijos: Optional[int] = Query(None),
    op_refuerzo: Optional[int] = Query(None),
    op_aprendizaje: Optional[int] = Query(None),
    rend_fijo: Optional[int] = Query(None),
    rend_refuerzo: Optional[int] = Query(None),
    rend_aprendizaje: Optional[int] = Query(None),
    modo_plan: str = Query("aprobado"),
    factor_expansion: float = Query(1.0),
    correr_variedades: bool = Query(True),
    base_capacidad: str = Query("std_5200"),
    recargar_inv: bool = Query(False),
    recargar_ejec: bool = Query(False),
    db: Session = Depends(get_db),
):
    from app.core.config_provider import get_config
    from app.services.enraizamiento_service import (
        cargar_ejecucion_real,
        cargar_inventario_recepcion,
        es_semana_aprobada,
        generar_plano_enraizamiento_semanal,
        normalizar_codigo_semana,
        obtener_catalogo_variedades_enraizamiento,
        obtener_plano_congelado,
        obtener_semanas_enraizamiento_disponibles,
        precargar_ejecucion_desde_plano,
        precargar_inventario_desde_plano,
        prog_plano_por_variedad,
        verificar_bloqueo_semana_anterior,
    )

    sems_disp = obtener_semanas_enraizamiento_disponibles(db=db) or []
    sem_codes = [s["Semana_Enraizamiento"] for s in sems_disp if isinstance(s, dict) and s.get("Semana_Enraizamiento")]
    sem_now = _semana_actual_num()
    default_sem = next((c for c in sem_codes if c >= sem_now), sem_codes[-1] if sem_codes else sem_now)
    semana_norm = normalizar_codigo_semana(semana) if semana else ""
    sem_sel = semana_norm if (semana_norm and semana_norm in sem_codes) else default_sem

    rends = get_config(db).get_rendimientos_cuadrilla()
    config_cuadrilla = {
        "operarios_fijos": int(op_fijos) if op_fijos is not None else 4,
        "operarios_refuerzo": int(op_refuerzo) if op_refuerzo is not None else 0,
        "operarios_aprendizaje": int(op_aprendizaje) if op_aprendizaje is not None else 0,
        "rendimiento_fijo": int(rend_fijo) if rend_fijo is not None else int(rends["normal"]),
        "rendimiento_refuerzo": int(rend_refuerzo) if rend_refuerzo is not None else int(rends["refuerzo"]),
        "rendimiento_aprendizaje": int(rend_aprendizaje) if rend_aprendizaje is not None else int(rends["aprendizaje"]),
    }

    const_enr = get_config(db).get_constantes_enraizamiento()
    esq_cama_cfg = int(const_enr["esquejes_por_cama"])

    df_inv = pd.DataFrame() if recargar_inv else (cargar_inventario_recepcion(semana_enraizamiento=sem_sel, db=db) if sem_sel else pd.DataFrame())
    inventario_guardado = bool(isinstance(df_inv, pd.DataFrame) and not df_inv.empty)
    congelado = obtener_plano_congelado(sem_sel, db) if sem_sel else None
    aprobado = es_semana_aprobada(sem_sel, df_inv, db) if sem_sel else False
    bloq_ant, sem_ant_pend = verificar_bloqueo_semana_anterior(sem_sel, db) if sem_sel else (False, "")

    # OBS-07b-2: el borrador debe usar EXACTAMENTE la misma normalización de inventario que el POST
    # /plano/fijar (que normaliza siempre a cama estándar), para que lo que se ve en borrador sea lo que
    # se fija, fila por fila (variedad, siembra, cosecha, día, bloque, esquejes, bandejas, camas). La
    # asignación AUTO de bloque depende de las camas por lote, así que una normalización distinta movía
    # el bloque al fijar. No depende de base_capacidad. El GET sigue sin escribir y, si la semana está
    # aprobada o fijada, se sirve el plano congelado (no se regenera), por lo que esos no cambian.
    if inventario_guardado and not aprobado:
        df_inv = _normalizar_inventario_cama_estandar(df_inv, esq_cama_cfg)

    if congelado is not None:
        plano = congelado
    else:
        plano = generar_plano_enraizamiento_semanal(
            db=db,
            semana_enraizamiento=sem_sel,
            config_cuadrilla=config_cuadrilla,
            modo_plan=modo_plan,
            factor_expansion=factor_expansion,
            correr_variedades=correr_variedades,
            base_capacidad=base_capacidad,
            df_inventario_ajustado=df_inv if inventario_guardado else None,
        ) if sem_sel else {}

    if not inventario_guardado and plano:
        df_inv = precargar_inventario_desde_plano(plano, db=db)

    estado_semana = (
        "APROBADO" if aprobado
        else ("FIJADO" if congelado is not None else ("BORRADOR_PLANO" if inventario_guardado else "SIN_INVENTARIO"))
    )

    df_ejec = pd.DataFrame() if recargar_ejec else cargar_ejecucion_real(semana_enraizamiento=sem_sel, db=db)
    if (not isinstance(df_ejec, pd.DataFrame) or df_ejec.empty) and plano:
        df_ejec = precargar_ejecucion_desde_plano(plano)
    elif isinstance(df_ejec, pd.DataFrame) and not df_ejec.empty and plano:
        df_precarga = precargar_ejecucion_desde_plano(plano)
        if isinstance(df_precarga, pd.DataFrame) and not df_precarga.empty and "Variedad" in df_precarga.columns and "Variedad" in df_ejec.columns:
            vars_exist = set(df_ejec["Variedad"].astype(str).str.strip().str.lower())
            df_faltantes = df_precarga[~df_precarga["Variedad"].astype(str).str.strip().str.lower().isin(vars_exist)]
            if not df_faltantes.empty:
                df_ejec = pd.concat([df_ejec, df_faltantes], ignore_index=True)
    if not aprobado and base_capacidad == "std_5200":
        df_ejec = _sincronizar_ejecucion_desde_plano(df_ejec, plano, esq_cama_cfg)
    cat_raw = obtener_catalogo_variedades_enraizamiento(db=db)
    if isinstance(cat_raw, tuple) and len(cat_raw) == 2:
        nombres_cat, meta_cat = cat_raw
        catalogo_vars = [
            {
                "Variedad": str(nom),
                "Flor": str((meta_cat.get(str(nom).strip().lower()) or ("Estándar", "Mix"))[0]),
                "Color": str((meta_cat.get(str(nom).strip().lower()) or ("Estándar", "Mix"))[1]),
            }
            for nom in (nombres_cat or [])
        ]
    else:
        catalogo_vars = cat_raw or []

    kpis_p = plano.get("kpis", {}) if isinstance(plano, dict) else {}
    mano_obra = plano.get("resumen_mano_obra", {}) if isinstance(plano, dict) else {}
    tot_esq = int(round(float(kpis_p.get("total_esquejes", 0) or 0)))
    tot_ban = int(round(float(kpis_p.get("total_bandejas", 0) or 0)))
    tot_cam = float(kpis_p.get("total_camas", 0) or 0)

    def _sum_col(df_x: pd.DataFrame, col: str) -> int:
        if not isinstance(df_x, pd.DataFrame) or df_x.empty or col not in df_x.columns:
            return 0
        return int(round(float(pd.to_numeric(df_x[col], errors="coerce").fillna(0).sum())))

    tot_inv_req = _sum_col(df_inv, "Esquejes_Requeridos") if isinstance(df_inv, pd.DataFrame) and not df_inv.empty else tot_esq
    tot_inv_cf = _sum_col(df_inv, "Stock_Cuarto_Frio")
    tot_inv_rec = _sum_col(df_inv, "Esquejes_Recepcion")
    tot_inv_bajas = _sum_col(df_inv, "Bajas_Descartes")
    tot_inv_disp = _sum_col(df_inv, "Total_Disponible") if (isinstance(df_inv, pd.DataFrame) and "Total_Disponible" in df_inv.columns) else (tot_inv_cf + tot_inv_rec - tot_inv_bajas)
    base_req = tot_esq if tot_esq > 0 else tot_inv_req
    # ENR-SALDO-01: base del Saldo Disponible segun estado de la semana (la API la rotula; el frontend no la deduce).
    #  - Semana NO aprobada: base = plan de la semana (demanda del plano maestro). Rotulo "vs. plan de la semana".
    #  - Semana aprobada: base = programado aprobado (sin cambiar un numero). Rotulo "vs. programa aprobado".
    plan_sem = int(round(float(kpis_p.get("total_esquejes_plan", 0) or 0)))
    tot_ped = int(round(float(kpis_p.get("total_esquejes_pedido", 0) or 0)))
    if aprobado:
        saldo_base = base_req
        saldo_base_nombre = "programa aprobado"
    else:
        saldo_base = plan_sem if plan_sem > 0 else base_req
        saldo_base_nombre = "plan de la semana"
    tot_inv_saldo = tot_inv_disp - saldo_base
    cob_inv_pct = round((tot_inv_disp / saldo_base * 100.0), 1) if saldo_base > 0 else 100.0

    tot_req_ej = base_req
    tot_ban_prog = tot_ban
    esq_bandeja = float(const_enr["esquejes_por_bandeja"])
    esq_cama = float(const_enr["esquejes_por_cama"])
    tot_real_esq = _sum_col(df_ejec, "Esquejes_Reales") if (isinstance(df_ejec, pd.DataFrame) and "Esquejes_Reales" in df_ejec.columns) else _sum_col(df_ejec, "Esquejes_Clavados_Real")
    tot_ban_real = _sum_col(df_ejec, "Bandejas_Reales") if (isinstance(df_ejec, pd.DataFrame) and "Bandejas_Reales" in df_ejec.columns) else int(round(tot_real_esq / esq_bandeja))
    saldo_ejec = tot_real_esq - tot_req_ej
    cumpl_pct = round((tot_real_esq / tot_req_ej * 100.0), 1) if tot_req_ej > 0 else (100.0 if tot_real_esq > 0 else 0.0)

    df_det = plano.get("df_plano_detallado", [])
    num_lotes = len(df_det) if isinstance(df_det, (list, pd.DataFrame)) else 0
    det_rows = df_det.to_dict("records") if isinstance(df_det, pd.DataFrame) else (df_det if isinstance(df_det, list) else [])
    plano_totales = {
        "esq": sum(int(round(float(r.get("Esquejes") or 0))) for r in det_rows),
        "band": sum(int(round(float(r.get("Bandejas_112") or 0))) for r in det_rows),
        "camas": int(round(sum(float(r.get("Camas_Campo") or 0) for r in det_rows))),
        "camas_fisicas": int(round(sum(float(r.get("Camas_Fisicas") or r.get("Camas_Campo") or 0) for r in det_rows))),
        "tallos": sum(int(round(float(r.get("Tallos_Esperados") or 0))) for r in det_rows),
    }

    # ENR-SALDO-01: pedido de variedades SIN plan de produccion esa semana (se muestra aparte,
    # NO como plan). Detalle por variedad para la ayuda en pantalla.
    pedido_sin_plan = int(round(float(kpis_p.get("pedido_sin_plan", 0) or 0)))
    pedido_sin_plan_detalle = []
    for r in det_rows:
        if r.get("Es_Extemporaneo"):
            continue
        real = int(round(float(r.get("Esquejes_Plan_Real") or 0)))
        meta = int(round(float(r.get("Esquejes_Meta_Plan") or 0)))
        if real == 0 and meta > 0:
            pedido_sin_plan_detalle.append({"variedad": str(r.get("Variedad") or ""), "esquejes": meta})
    pedido_sin_plan_detalle.sort(key=lambda x: x["esquejes"], reverse=True)

    # ENR-SALDO-01 (d): la columna PROG. PLANO toma la MISMA fuente que el KPI de programa y
    # que el plano (prog_plano_por_variedad), INCLUIDOS extemporaneos (p.ej. Hertz 5.200,
    # "fuera del plan"), para que tabla = KPI = plano. Solo se enriquecen las filas "sin
    # calcular" (req=0, efec=0, disp>0) de una semana NO aprobada; el resto queda igual.
    if isinstance(df_inv, pd.DataFrame) and not df_inv.empty and not aprobado:
        mapa_plano = prog_plano_por_variedad(det_rows)

        def _enriquecer_prog_plano(row):
            def _i(k):
                try:
                    v = float(row.get(k) or 0)
                    return 0 if pd.isna(v) else int(v)
                except Exception:
                    return 0
            req = _i("Esquejes_Requeridos"); efe = _i("Esquejes_Efectivos_Clavar"); disp = _i("Total_Disponible")
            vk = str(row.get("Variedad") or "").strip().lower()
            motivo = ""
            if req == 0 and efe == 0 and disp > 0 and vk in mapa_plano:
                info = mapa_plano[vk]
                corr = int(info["esquejes"])
                row["Esquejes_Requeridos"] = corr
                row["Diferencia_Saldo"] = disp - corr
                motivo = info["motivo"]
            row["Motivo_Plano"] = motivo
            return row

        df_inv = df_inv.apply(_enriquecer_prog_plano, axis=1)

    saldo_label = "En Balance" if tot_inv_saldo == 0 else ("Superávit" if tot_inv_saldo > 0 else "Faltante")
    saldo_status = "optimal" if tot_inv_saldo >= 0 else "critical"
    dif_label = "En Balance" if saldo_ejec == 0 else ("Superávit" if saldo_ejec > 0 else "Déficit")
    dif_status = "optimal" if saldo_ejec >= 0 else "critical"
    cumpl_label = "Óptimo" if cumpl_pct >= 99 else ("En Tolerancia" if cumpl_pct >= 90 else "Bajo Meta")
    cumpl_status = "optimal" if cumpl_pct >= 99 else "warning"

    from app.core.normalizers import build_goal_line, build_plan_header

    goal_lines = [
        build_goal_line("capacidad_cama_esquejes", "Capacidad Estándar por Cama", float(esq_cama), "esquejes", "cap", "enraizamiento_plano"),
        build_goal_line("cumplimiento_optimo", "Cumplimiento Óptimo Plano", 99.0, "%", "base", "enraizamiento_plano"),
        build_goal_line("cumplimiento_tolerancia", "Piso Tolerancia Plano", 90.0, "%", "min", "enraizamiento_plano"),
    ]
    from app.core.database import get_active_sede_id
    sede_cod = str(get_active_sede_id() or "CH").strip().upper()
    plan_header = build_plan_header(
        module="enraizamiento_plano",
        db=db,
        sede_id=sede_cod,
        semana_corte=f"S{sem_sel}",
        horizonte_semanas=1,
        goal_lines=goal_lines,
    )

    return _clean_val({
        "semanas_disponibles": sems_disp,
        "semana": sem_sel,
        "estado_semana": estado_semana,
        "constantes": const_enr,
        "inventario_guardado": inventario_guardado,
        "bloqueo_inventario_anterior": bloq_ant,
        "semana_anterior_pendiente": sem_ant_pend if bloq_ant else "",
        "plano_fijado": congelado is not None,
        "fecha_congelado": (congelado or {}).get("fecha_congelado", ""),
        "congelado_por": (congelado or {}).get("congelado_por", ""),
        "semana_siembra": plano.get("semana_siembra_label", ""),
        "semana_cosecha": plano.get("semana_cosecha_label", ""),
        "temporada": plano.get("temporada", ""),
        "kpis_plano": kpis_p,
        "plano_totales": plano_totales,
        "goal_lines": goal_lines,
        "inv_policy": plan_header["inv_policy"],
        "meta": plan_header["meta"],
        "vocabulary": plan_header["vocabulary"],
        "plan_header": plan_header,
        "kpis_tab1": {
            "programado_plano": base_req,
            "total_bandejas": tot_ban,
            "total_camas": int(round(base_req / esq_cama)) if esq_cama > 0 else int(round(tot_cam)),
            "camas_niveladas": int(round(tot_cam)),
            "cuarto_frio": tot_inv_cf,
            "recepcion_lunes": tot_inv_rec,
            "bajas": tot_inv_bajas,
            "total_disponible": tot_inv_disp,
            "saldo_disponible": tot_inv_saldo,
            "saldo_label": saldo_label,
            "saldo_status": saldo_status,
            "cobertura_pct": cob_inv_pct,
            # ENR-SALDO-01: base del saldo (valor y nombre) rotulada por la API.
            "saldo_base": saldo_base,
            "saldo_base_nombre": saldo_base_nombre,
            "saldo_base_rotulo": f"vs. {saldo_base_nombre}",
            "programa_a_clavar": base_req,
            "plan_semana": plan_sem,
            "pedido_referencia": tot_ped,
            "pedido_sin_plan": pedido_sin_plan,
            "pedido_sin_plan_detalle": pedido_sin_plan_detalle,
            "semana_aprobada": bool(aprobado),
            # ENR-SALDO-01: si no hay inventario cargado, el "saldo" no es un faltante real
            # (el material aun no llega); el frontend muestra "Inventario sin cargar" neutro.
            "inventario_cargado": bool(inventario_guardado and tot_inv_disp > 0),
        },
        "kpis_tab2": {
            "programa_semanal": base_req,
            "num_lotes": num_lotes,
            "total_bandejas": tot_ban,
            "total_camas": round(tot_cam, 0),
            "operarios_fijos": int(mano_obra.get("total_operarios_fijos", 4) or 4),
            "horas_requeridas": round(float(kpis_p.get("horas_requeridas", 0) or 0), 1),
            "horas_disponibles": round(float(kpis_p.get("horas_disponibles", 0) or 0), 1),
        },
        "kpis_tab3": {
            "meta_plano": tot_req_ej,
            "bandejas_prog": tot_ban_prog,
            "clavado_real": tot_real_esq,
            "bandejas_real": tot_ban_real,
            "camas_real": int(round(tot_real_esq / esq_cama)),
            "diferencia": saldo_ejec,
            "diferencia_label": dif_label,
            "diferencia_status": dif_status,
            "cumplimiento_pct": cumpl_pct,
            "cumplimiento_label": cumpl_label,
            "cumplimiento_status": cumpl_status,
        },
        "plano_detallado": df_det,
        # SOP-LOGIC-07b: reporte del nivelado de banco del horizonte (frío/banco, días sobre tope,
        # esquejes sin fecha, avisos de capacidad y estado del cálculo). Las columnas por tramo
        # (Fecha_Clavado, Fecha_Siembra, Dias_Frio, Dias_Banco, Dia_Clavado, Motivo_Fecha) viajan en
        # plano_detallado. El frontend las muestra; no deduce fechas por su cuenta.
        "reporte_banco_07b": plano.get("reporte_banco_07b") if isinstance(plano, dict) else None,
        "resumen_diario": plano.get("df_resumen_diario", []),
        "inventario": df_inv,
        "ejecucion": df_ejec,
        "catalogo_variedades": catalogo_vars,
        "config_cuadrilla": config_cuadrilla,
    })


@router.post("/api/enraizamiento/inventario/guardar")
def post_enraizamiento_inventario_guardar(payload: dict = Body(...), db: Session = Depends(get_db)):
    from app.services.enraizamiento_service import (
        calcular_estado_disponibilidad,
        ejecutar_compensacion_inventario,
        guardar_inventario_recepcion,
        verificar_bloqueo_semana_anterior,
    )

    sem = str(payload.get("semana") or "").strip()
    rows = payload.get("rows", [])
    if not sem or not rows:
        raise HTTPException(status_code=400, detail="Faltan semana o registros de inventario.")
    bloq_ant, sem_ant_pend = verificar_bloqueo_semana_anterior(sem, db)
    if bloq_ant:
        raise HTTPException(
            status_code=400,
            detail=f"Debes registrar y aprobar la ejecución de la semana {sem_ant_pend} antes de cargar o guardar el inventario de {sem}.",
        )
    df_inv = pd.DataFrame(rows)
    for col_req in ["Stock_Cuarto_Frio", "Esquejes_Recepcion", "Bajas_Descartes", "Esquejes_Requeridos"]:
        if col_req not in df_inv.columns:
            df_inv[col_req] = 0
        df_inv[col_req] = pd.to_numeric(df_inv[col_req], errors="coerce").fillna(0).astype(int)
    df_inv["Total_Disponible"] = df_inv["Stock_Cuarto_Frio"] + df_inv["Esquejes_Recepcion"] - df_inv["Bajas_Descartes"]
    df_inv["Diferencia_Saldo"] = df_inv["Total_Disponible"] - df_inv["Esquejes_Requeridos"]
    df_inv["Estado_Disponibilidad"] = df_inv.apply(calcular_estado_disponibilidad, axis=1)

    fue_compensado = False
    if (df_inv["Diferencia_Saldo"] != 0).any():
        df_inv, _ = ejecutar_compensacion_inventario(df_inv, semana_enraizamiento=sem, absorber_excedentes_a_campo=True, db=db)
        fue_compensado = True

    from app.core.config_provider import get_config
    esq_cama_cfg = int(get_config(db).get_constantes_enraizamiento()["esquejes_por_cama"])
    df_inv = _normalizar_inventario_cama_estandar(df_inv, esq_cama_cfg)
    res = guardar_inventario_recepcion(df_inv, sem, db=db)
    if not res:
        raise HTTPException(status_code=500, detail="Error persistiendo el inventario de enraizamiento en SQLite.")
    from app.core.cache_manager import invalidate_all_sop_caches
    invalidate_all_sop_caches()
    from app.services.auditoria_service import registrar_evento_auditoria
    registrar_evento_auditoria(db, *_current_actor(), f"Guardado inventario enraizamiento S{sem}")
    return _clean_val({"ok": True, "compensado": fue_compensado, "resultado": res})


@router.post("/api/enraizamiento/plano/fijar")
def post_enraizamiento_plano_fijar(payload: dict = Body(...), db: Session = Depends(get_db)):
    from app.services.enraizamiento_service import (
        cargar_inventario_recepcion,
        generar_plano_enraizamiento_semanal,
        guardar_plano_congelado,
        obtener_plano_congelado,
        verificar_bloqueo_semana_anterior,
    )

    sem = str(payload.get("semana") or "").strip()
    if not sem:
        raise HTTPException(status_code=400, detail="Falta la semana para fijar el plano.")
    bloq_ant, sem_ant_pend = verificar_bloqueo_semana_anterior(sem, db)
    if bloq_ant:
        raise HTTPException(
            status_code=400,
            detail=f"Debes aprobar la semana {sem_ant_pend} y confirmar el inventario de {sem} antes de fijar el plano operativo.",
        )
    df_inv = cargar_inventario_recepcion(semana_enraizamiento=sem, db=db)
    if df_inv is None or df_inv.empty:
        raise HTTPException(status_code=400, detail="Debes guardar primero el inventario de esta semana en Recepción e Inventario.")
    existente = obtener_plano_congelado(sem, db)
    if existente is not None:
        return _clean_val({"ok": True, "ya_fijado": True, "fecha_congelado": existente.get("fecha_congelado", "")})
    esq_cama_cfg = int(get_config(db).get_constantes_enraizamiento()["esquejes_por_cama"])
    df_inv = _normalizar_inventario_cama_estandar(df_inv, esq_cama_cfg)
    plano = generar_plano_enraizamiento_semanal(db=db, semana_enraizamiento=sem, df_inventario_ajustado=df_inv)
    info = guardar_plano_congelado(sem, plano, _current_actor()[1], db)
    from app.core.cache_manager import invalidate_all_sop_caches
    invalidate_all_sop_caches()
    from app.services.auditoria_service import registrar_evento_auditoria
    registrar_evento_auditoria(db, *_current_actor(), f"Fijación de Plano Operativo Enraizamiento S{sem}")
    return _clean_val({"ok": True, "ya_fijado": False, **info})


@router.post("/api/enraizamiento/plano/reabrir")
def post_enraizamiento_plano_reabrir(payload: dict = Body(...), db: Session = Depends(get_db)):
    from app.services.enraizamiento_service import (
        cargar_inventario_recepcion,
        eliminar_plano_congelado,
        es_semana_aprobada,
        guardar_inventario_recepcion,
    )

    _, _, rol = _current_actor()
    if rol.lower().strip() not in ("super admin", "superadmin", "super administrador", "admin", "administrador", "planeador"):
        raise HTTPException(status_code=403, detail="Solo Administrador o Planeador puede reabrir un plano fijado.")
    sem = str(payload.get("semana") or "").strip()
    if not sem:
        raise HTTPException(status_code=400, detail="Falta la semana.")
    df_inv = cargar_inventario_recepcion(semana_enraizamiento=sem, db=db)
    if es_semana_aprobada(sem, df_inv, db):
        raise HTTPException(status_code=400, detail="La semana ya fue aprobada y cerrada; no se puede reabrir.")
    deleted = eliminar_plano_congelado(sem, db)
    if isinstance(df_inv, pd.DataFrame) and not df_inv.empty:
        esq_cama_cfg = int(get_config(db).get_constantes_enraizamiento()["esquejes_por_cama"])
        df_inv = _normalizar_inventario_cama_estandar(df_inv, esq_cama_cfg)
        guardar_inventario_recepcion(df_inv, sem, db=db)
    from app.core.cache_manager import invalidate_all_sop_caches
    invalidate_all_sop_caches()
    from app.services.auditoria_service import registrar_evento_auditoria
    registrar_evento_auditoria(db, *_current_actor(), f"Reapertura de Plano Operativo Enraizamiento S{sem}")
    return _clean_val({"ok": True, "reabierto": deleted})


@router.post("/api/enraizamiento/semana/reabrir-aprobada")
def post_enraizamiento_semana_reabrir_aprobada(payload: dict = Body(...), db: Session = Depends(get_db)):
    from app.core.cache_manager import invalidate_all_sop_caches
    from app.services.auditoria_service import registrar_evento_auditoria
    from app.services.enraizamiento_service import (
        cargar_inventario_recepcion,
        es_semana_aprobada,
        reabrir_semana_aprobada,
    )

    _, _, rol = _current_actor()
    if rol.lower().strip() not in ("super admin", "superadmin", "super administrador", "admin", "administrador", "planeador"):
        raise HTTPException(status_code=403, detail="Solo Administrador o Planeador puede reabrir una semana aprobada.")

    sem = str(payload.get("semana") or "").strip()
    motivo = str(payload.get("motivo") or "").strip()
    if not sem:
        raise HTTPException(status_code=400, detail="Falta la semana a reabrir.")
    if len(motivo) < 8:
        raise HTTPException(status_code=400, detail="Debes indicar un motivo detallado (mínimo 8 caracteres) para la bitácora.")

    df_inv = cargar_inventario_recepcion(semana_enraizamiento=sem, db=db)
    if not es_semana_aprobada(sem, df_inv, db):
        raise HTTPException(status_code=400, detail=f"La semana {sem} no está en estado APROBADO.")

    try:
        res = reabrir_semana_aprobada(sem, db)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    invalidate_all_sop_caches()
    registrar_evento_auditoria(
        db,
        *_current_actor(),
        f"Reapertura excepcional de semana aprobada Enraizamiento S{sem} — Motivo: {motivo}",
    )
    return _clean_val({"ok": True, "resultado": res})


@router.post("/api/enraizamiento/ejecucion/guardar")
def post_enraizamiento_ejecucion_guardar(payload: dict = Body(...), db: Session = Depends(get_db)):
    from app.services.enraizamiento_service import (
        cargar_inventario_recepcion,
        es_semana_aprobada,
        guardar_ejecucion_real,
        obtener_plano_congelado,
    )

    sem = str(payload.get("semana") or "").strip()
    rows = payload.get("rows", [])
    if not sem or not rows:
        raise HTTPException(status_code=400, detail="Faltan semana o registros de ejecución.")
    df_inv = cargar_inventario_recepcion(semana_enraizamiento=sem, db=db)
    if df_inv is None or df_inv.empty:
        raise HTTPException(status_code=400, detail="Debes guardar primero el inventario de la semana en Recepción e Inventario.")
    if obtener_plano_congelado(sem, db) is None:
        raise HTTPException(status_code=400, detail="Debes fijar o imprimir el Plano Operativo de esta semana antes de registrar ejecución.")
    if es_semana_aprobada(sem, df_inv, db):
        raise HTTPException(status_code=400, detail="Esta semana ya fue aprobada y cerrada.")
    df_ejec = pd.DataFrame(rows)
    res = guardar_ejecucion_real(df_ejec, sem, db=db)
    if not res:
        raise HTTPException(status_code=500, detail="Error persistiendo la ejecución real en SQLite.")
    from app.core.cache_manager import invalidate_all_sop_caches
    invalidate_all_sop_caches()
    return _clean_val({"ok": True, "resultado": res})


@router.post("/api/enraizamiento/ejecucion/aprobar")
def post_enraizamiento_ejecucion_aprobar(payload: dict = Body(...), db: Session = Depends(get_db)):
    from app.services.enraizamiento_service import (
        aprobar_ejecucion_y_descontar_inventario,
        cargar_inventario_recepcion,
        es_semana_aprobada,
        obtener_plano_congelado,
    )

    sem = str(payload.get("semana") or "").strip()
    rows = payload.get("rows", [])
    if not sem or not rows:
        raise HTTPException(status_code=400, detail="Faltan semana o registros para aprobar.")
    df_ejec = pd.DataFrame(rows)
    inv_rows = payload.get("inventario")
    df_inv = pd.DataFrame(inv_rows) if inv_rows else cargar_inventario_recepcion(semana_enraizamiento=sem, db=db)
    if df_inv is None or df_inv.empty:
        raise HTTPException(
            status_code=400,
            detail=f"No hay inventario guardado para la semana {sem}. Guarda primero en 'Recepción e Inventario'.",
        )
    if obtener_plano_congelado(sem, db) is None:
        raise HTTPException(status_code=400, detail="Debes fijar o imprimir el Plano Operativo antes de aprobar y descontar.")
    if es_semana_aprobada(sem, df_inv, db):
        raise HTTPException(status_code=400, detail="Esta semana ya fue aprobada y cerrada.")
    res = aprobar_ejecucion_y_descontar_inventario(sem, df_ejec, df_inv, db=db)
    if isinstance(res, dict) and res.get("exito") is False:
        raise HTTPException(status_code=400, detail=str(res.get("mensaje") or "Error al aprobar ejecución."))
    from app.core.cache_manager import invalidate_all_sop_caches
    invalidate_all_sop_caches()
    from app.services.auditoria_service import registrar_evento_auditoria
    registrar_evento_auditoria(db, *_current_actor(), f"Aprobación y cierre de Enraizamiento S{sem}")
    return _clean_val({"ok": True, "resultado": res})


@router.get("/api/enraizamiento/proyeccion-mano-obra")
def get_enraizamiento_proyeccion_mano_obra(
    semana_base: Optional[str] = Query(None),
    horizonte: int = Query(52),
    meses: Optional[str] = Query(None),
    op_fijos: Optional[int] = Query(None),
    rend_fijo: Optional[int] = Query(None),
    db: Session = Depends(get_db),
):
    from app.core.config_provider import get_config
    from app.services.enraizamiento_service import listar_meses_proyeccion_mo, proyectar_mano_obra_semanal

    sem_base = str(semana_base or _semana_actual_num()).strip()
    n_sems = max(1, min(int(horizonte or 52), 52))
    meses_disp, _ = listar_meses_proyeccion_mo(sem_base, n_sems)

    meses_raw = str(meses or "").strip()
    if not meses_raw:
        return _clean_val({
            "semana_base": sem_base,
            "horizonte": n_sems,
            "meses_disponibles": meses_disp,
            "rows": [],
        })

    meses_filtro = None if meses_raw == "*" else [m.strip() for m in meses_raw.split(",") if m.strip()]
    rends = get_config(db).get_rendimientos_cuadrilla()
    config_cuadrilla = {
        "operarios_fijos": int(op_fijos) if op_fijos is not None else 4,
        "operarios_refuerzo": 0,
        "operarios_aprendizaje": 0,
        "rendimiento_fijo": int(rend_fijo) if rend_fijo is not None else int(rends["normal"]),
        "rendimiento_refuerzo": int(rends["refuerzo"]),
        "rendimiento_aprendizaje": int(rends["aprendizaje"]),
    }
    filas = proyectar_mano_obra_semanal(
        db=db,
        semana_base=sem_base,
        horizonte=n_sems,
        config_cuadrilla=config_cuadrilla,
        meses_filtro=meses_filtro,
    )
    return _clean_val({
        "semana_base": sem_base,
        "horizonte": n_sems,
        "meses_disponibles": meses_disp,
        "rows": filas,
    })


@router.post("/api/enraizamiento/proyeccion-mano-obra/pdf")
def post_enraizamiento_proyeccion_mano_obra_pdf(payload: dict = Body(default={}), db: Session = Depends(get_db)):
    from app.core.config_provider import get_config
    from app.services.auditoria_service import registrar_evento_auditoria
    from app.services.enraizamiento_service import (
        generar_pdf_proyeccion_mano_obra,
        listar_meses_proyeccion_mo,
        proyectar_mano_obra_semanal,
    )

    sem_base = str(payload.get("semana_base") or _semana_actual_num()).strip()
    meses_sel = payload.get("meses") or []
    if isinstance(meses_sel, str):
        meses_sel = [m.strip() for m in meses_sel.split(",") if m.strip()]
    meses_disp, _ = listar_meses_proyeccion_mo(sem_base, 52)
    lbl_map = {m["key"]: m["label"] for m in meses_disp}
    meses_labels = [lbl_map[k] for k in meses_sel if k in lbl_map]

    rends = get_config(db).get_rendimientos_cuadrilla()
    config_cuadrilla = {
        "operarios_fijos": int(payload.get("op_fijos") or 4),
        "operarios_refuerzo": 0,
        "operarios_aprendizaje": 0,
        "rendimiento_fijo": int(payload.get("rend_fijo") or rends["normal"]),
        "rendimiento_refuerzo": int(rends["refuerzo"]),
        "rendimiento_aprendizaje": int(rends["aprendizaje"]),
    }
    filas = proyectar_mano_obra_semanal(
        db=db,
        semana_base=sem_base,
        horizonte=52,
        config_cuadrilla=config_cuadrilla,
        meses_filtro=meses_sel if meses_sel else None,
    )
    usuario, nombre, rol = _current_actor()
    pdf_bytes = generar_pdf_proyeccion_mano_obra(
        semana_base=sem_base,
        meses_labels=meses_labels,
        filas=filas,
        actor_nombre=nombre,
        actor_rol=rol,
    )
    registrar_evento_auditoria(db, usuario, nombre, rol, f"Emisión PDF Proyección M.O. S{sem_base} ({', '.join(meses_labels) or 'Todos'})")
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename=Proyeccion_MO_{sem_base}.pdf"},
    )


@router.get("/api/enraizamiento/trasplante")
def get_enraizamiento_trasplante(semana: Optional[str] = Query(None), db: Session = Depends(get_db)):
    from app.services.enraizamiento_service import obtener_datos_comparativos_enraizamiento_y_camas
    from app.services.siembra_service import generar_plano_siembra_semanal

    comp = obtener_datos_comparativos_enraizamiento_y_camas(db=db)
    sem_siembra = semana or _semana_actual_num()
    try:
        plano_siembra = generar_plano_siembra_semanal(db=db, semana_siembra=sem_siembra)
    except Exception as exc:
        plano_siembra = {"error": str(exc)}
    return _clean_val({
        "semana_siembra": sem_siembra,
        "error_siembra": plano_siembra.get("error", ""),
        "kpis_siembra": plano_siembra.get("kpis", {}),
        "semana_cosecha_label": plano_siembra.get("semana_cosecha_label", "-"),
        "temporada_siembra": plano_siembra.get("temporada", "Regular"),
        "liberacion_camas": comp.get("df_liberacion_camas", []),
        "plano_siembra": plano_siembra.get("df_plano_detallado", plano_siembra.get("df_siembra_detallado", [])),
        "resumen_bloques": plano_siembra.get("df_resumen_bloques", []),
        "resumen_diario_siembra": plano_siembra.get("df_resumen_diario", []),
        "comparativo": comp.get("df_comp_enraizamiento", []).head(30) if isinstance(comp.get("df_comp_enraizamiento"), pd.DataFrame) else [],
        "cosecha_vs_plan": comp.get("df_cosecha_vs_plan", []).head(30) if isinstance(comp.get("df_cosecha_vs_plan"), pd.DataFrame) else [],
    })


@router.get("/api/enraizamiento/historico")
def get_enraizamiento_historico(
    tipo_registro: str = Query("Cierres Semanales Consolidados (Aprobados)"),
):
    from app.services.enraizamiento_service import cargar_historico_enraizamiento

    df = cargar_historico_enraizamiento(tipo_registro=tipo_registro)
    if not isinstance(df, pd.DataFrame) or df.empty:
        return {"tipo_registro": tipo_registro, "rows": [], "semanas": [], "variedades": []}
    sems = sorted([str(s) for s in df["Semana_Enraizamiento"].dropna().unique()], reverse=True) if "Semana_Enraizamiento" in df.columns else []
    vars_list = sorted([str(v) for v in df["Variedad"].dropna().unique()]) if "Variedad" in df.columns else []
    return _clean_val({
        "tipo_registro": tipo_registro,
        "rows": df,
        "semanas": sems,
        "variedades": vars_list,
    })


@router.post("/api/enraizamiento/historico/corregir")
def post_enraizamiento_historico_corregir(payload: dict = Body(...), db: Session = Depends(get_db)):
    from app.services.enraizamiento_service import guardar_correccion_historica

    tipo_registro = str(payload.get("tipo_registro") or "").strip()
    semana = str(payload.get("semana") or "").strip()
    rows = payload.get("rows", [])
    if not tipo_registro or not semana or not rows:
        raise HTTPException(status_code=400, detail="Faltan tipo_registro, semana o filas.")
    df_corr = pd.DataFrame(rows)
    try:
        ok = guardar_correccion_historica(
            tipo_registro=tipo_registro,
            df_corregido=df_corr,
            semana=semana,
            db=db,
            actor=_current_actor(),
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    if not ok:
        raise HTTPException(status_code=500, detail="No se pudo guardar la corrección histórica en SQLite.")
    from app.core.cache_manager import invalidate_all_sop_caches
    invalidate_all_sop_caches()
    return _clean_val({"ok": True, "semana": semana})


@router.post("/api/enraizamiento/siembra/pdf")
def post_enraizamiento_siembra_pdf(payload: dict = Body(default={}), db: Session = Depends(get_db)):
    from app.services.siembra_service import (
        generar_pdf_plano_siembra,
        generar_plano_siembra_semanal,
    )

    sem_siembra = str(payload.get("semana") or _semana_actual_num()).strip()
    plano = generar_plano_siembra_semanal(db=db, semana_siembra=sem_siembra)
    usuario, nombre, _rol = _current_actor()
    pdf_bytes = generar_pdf_plano_siembra(plano, generado_por=(nombre or usuario))
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename=Plano_Siembra_{sem_siembra}.pdf"},
    )


@router.post("/api/enraizamiento/plano/pdf")
def post_enraizamiento_plano_pdf(payload: dict = Body(default={}), db: Session = Depends(get_db)):
    from app.services.enraizamiento_service import (
        cargar_inventario_recepcion,
        generar_pdf_plano_enraizamiento,
        generar_plano_enraizamiento_semanal,
        guardar_plano_congelado,
        obtener_plano_congelado,
        verificar_bloqueo_semana_anterior,
    )

    sem = str(payload.get("semana") or _semana_actual_num()).strip()
    bloq_ant, sem_ant_pend = verificar_bloqueo_semana_anterior(sem, db)
    if bloq_ant:
        raise HTTPException(
            status_code=400,
            detail=f"Debes aprobar la semana {sem_ant_pend} y confirmar el inventario de {sem} antes de fijar e imprimir el plano.",
        )
    df_inv = cargar_inventario_recepcion(semana_enraizamiento=sem, db=db)
    if df_inv is None or df_inv.empty:
        raise HTTPException(status_code=400, detail="Debes guardar primero el inventario de la semana en Recepción e Inventario antes de generar el PDF del plano.")
    usuario, nombre, _rol = _current_actor()
    plano = obtener_plano_congelado(sem, db)
    if plano is None:
        raise HTTPException(
            status_code=400,
            detail="Debes fijar el Plano Operativo antes de generar o imprimir el PDF oficial.",
        )
    pdf_bytes = generar_pdf_plano_enraizamiento(plano, generado_por=(nombre or usuario))
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename=Plano_Enraizamiento_{sem}.pdf"},
    )


