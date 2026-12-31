from fastapi import APIRouter
from datetime import date, timedelta
import io
import logging
import os
import random
import threading
import time
from typing import Optional
from fastapi import Body, Depends, File, HTTPException, Query, Response, UploadFile
import pandas as pd
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.models.models import EjecucionEnraizamiento
from app.services.balance_service import obtener_serie_plan_maestro_52w
from app.services.calibracion_service import cargar_parametros_calibrados
from app.services.clima_service import obtener_metricas_semana_actual_clima
from app.services.dashboard_service import (
    obtener_ocupacion_fisica_actual,
    obtener_plan_maestro_unificado_52w,
)
from app.services.database_sync_service import obtener_plan_aprobado_df
from app.services.fenologia_service import obtener_pulso_termico_lotes
from app.services.forecast_service import isocalendar_to_string
from app.services.mva_service import generar_forecast_3_tramos
from app.services.recepcion_diaria_service import (
    guardar_recepcion_diaria_sqlite,
    obtener_estado_gobernanza_snapshot,
    obtener_metricas_recepcion_diaria,
    parsear_reporte_recepcion_xls,
)

logger = logging.getLogger("sop.api")
from api.deps import (
    _clean_val,
    _enriquecer_clima_semana_actual,
    _extraer_semanas_horizonte,
    _semana_actual_num,
)
from app.services.capacidad_service import _aplicar_capacidad_operativa

router = APIRouter()

_M02_AUTO_CAL_PENDING = {"piloto": False, "recepcion": False}
_M02_LAST_CAL_FINGERPRINT: Optional[tuple] = None
_DASHBOARD_BASE_CACHE: dict[tuple[str, str, int], tuple[float, dict]] = {}
_DASHBOARD_CACHE_LOCK = threading.Lock()
_DASHBOARD_CACHE_TTL_SEC = 120.0
_M02_BASE_CACHE: dict[str, tuple[float, dict]] = {}
_M03_BASE_CACHE: dict[str, tuple[float, dict]] = {}
_M02_M03_CACHE_LOCK = threading.Lock()


def limpiar_cache_dashboard() -> None:
    """Invalida la proyección base cacheada del Dashboard S&OP."""
    with _DASHBOARD_CACHE_LOCK:
        _DASHBOARD_BASE_CACHE.clear()


def limpiar_cache_m02_m03() -> None:
    """Invalida los cachés base de Precisión (M02) y Balance/Brechas (M03)."""
    with _M02_M03_CACHE_LOCK:
        _M02_BASE_CACHE.clear()
        _M03_BASE_CACHE.clear()


def _obtener_dashboard_base(horizonte: int, sede_id: str, db: Session, especie_padre: Optional[str] = None) -> dict:
    """Calcula o reutiliza desde caché TTL la proyección base (52/55 sem) del Dashboard."""
    from app.core.database import db_sede_key
    esp_key = str(especie_padre or "").strip().lower()
    key = (db_sede_key(db), str(sede_id or "CH"), int(horizonte), esp_key)
    now = time.monotonic()
    with _DASHBOARD_CACHE_LOCK:
        hit = _DASHBOARD_BASE_CACHE.get(key)
        if hit and (now - hit[0]) < _DASHBOARD_CACHE_TTL_SEC:
            return hit[1]

    from app.core.config_provider import get_config
    from app.models.config_models import EspecieCultivoConfig, TemporadaFlorConfig
    from app.services.presupuesto_service import obtener_mapa_presupuesto
    from app.services.enraizamiento.helpers import clasificar_temporada_semana
    from sqlalchemy import func as _sqlfunc, text as _sqlt

    cfg = get_config(db)
    sede_cfg = cfg.get_sede(sede_id)
    is_ch = str(getattr(sede_cfg, "codigo", sede_id) or sede_id).strip().upper() == "CH"
    raw_meta = getattr(sede_cfg, "meta_tallos_m2_anual", None)
    meta_anual_m2 = float(raw_meta) if raw_meta is not None else (267.0 if is_ch else 0.0)
    raw_occ_min = getattr(sede_cfg, "ocupacion_min_optima_pct", None)
    raw_occ_max = getattr(sede_cfg, "ocupacion_max_optima_pct", None)
    occ_min_opt = float(raw_occ_min) if raw_occ_min is not None else (85.0 if is_ch else 0.0)
    occ_max_opt = float(raw_occ_max) if raw_occ_max is not None else (95.0 if is_ch else 0.0)
    umb_cumpl = cfg.get_umbral_cumplimiento_pct()
    area_actual_m2 = max(1.0, float(getattr(sede_cfg, "area_productiva_actual_m2", 0.0) or (64878.0 if is_ch else 1.0)))

    especies_activas = [
        str(e.nombre).strip()
        for e in db.query(EspecieCultivoConfig).filter(EspecieCultivoConfig.activa == True).all()
        if str(e.nombre or "").strip()
    ]
    try:
        TemporadaFlorConfig.__table__.create(bind=db.get_bind(), checkfirst=True)
        esp_temps = [
            str(r[0]).strip()
            for r in db.query(TemporadaFlorConfig.especie_padre).filter(TemporadaFlorConfig.activa == True).distinct().all()
            if r[0] and str(r[0]).strip() != "*"
        ]
    except Exception:
        esp_temps = []
    especies_disponibles = sorted(set(especies_activas) | set(esp_temps))
    especie_resuelta = (especie_padre or "").strip() or (especies_activas[0] if len(especies_activas) == 1 else None)

    sem_corte_num = int(getattr(sede_cfg, "semana_corte_reduccion", 202648) or 202648)
    ocupacion = _aplicar_capacidad_operativa(
        obtener_ocupacion_fisica_actual(db=db),
        db=db,
        semana_corte=f"S{sem_corte_num}",
    )
    clima = obtener_metricas_semana_actual_clima(sede_id=sede_id, db=db)

    df_fc = generar_forecast_3_tramos(db, horizonte_semanas=max(horizonte, 52))
    sems_h = _extraer_semanas_horizonte(df_fc, horizonte)

    df_plan_raw = obtener_plan_aprobado_df(db)
    plan_unif = obtener_plan_maestro_unificado_52w(db, sems_h, df_plan=df_plan_raw, preferir_plan_original=True)

    col_flor = next((c for c in ["Flor", "Tipo_Flor", "Tipo", "tipo_flor"] if c in df_fc.columns), None)
    cols_ok = [c for c in sems_h if c in df_fc.columns]

    df_p_norm = pd.DataFrame()
    col_pf_val = None
    plan_4w_by_flor: dict[str, float] = {}
    plan_sem_flor: dict[tuple[str, str], float] = {}
    if isinstance(df_plan_raw, pd.DataFrame) and not df_plan_raw.empty:
        col_pf = next((c for c in ["Flor", "flor", "Tipo_Flor"] if c in df_plan_raw.columns), None)
        col_sem = next((c for c in ["Semana_str", "Semana", "semana"] if c in df_plan_raw.columns), None)
        col_val = next((c for c in ["Tallos Pedidos (Plan)", "Tallos_Plan", "Tallos a Producir (Capacidad)", "Tallos"] if c in df_plan_raw.columns), None)
        if col_pf and col_sem and col_val:
            df_p = df_plan_raw.copy()
            df_p["_sem"] = df_p[col_sem].astype(str).str.replace("S", "", regex=False).str.strip()
            df_p["_flor_norm"] = df_p[col_pf].astype(str).str.strip().str.lower()
            df_p_norm = df_p
            col_pf_val = col_val
            plan_4w_by_flor = df_p[df_p["_sem"].isin(cols_ok[:4])].groupby("_flor_norm")[col_val].sum().to_dict()
            plan_sem_flor = df_p[df_p["_sem"].isin(cols_ok)].groupby(["_sem", "_flor_norm"])[col_val].sum().to_dict()

    cobertura_4w = []
    if not df_fc.empty and col_flor and cols_ok:
        sems_4w = cols_ok[:4]
        grp_4w = df_fc.groupby(col_flor)[sems_4w].sum().sum(axis=1) if sems_4w else pd.Series(dtype=float)
        for flor, val4 in grp_4w.sort_values(ascending=False).items():
            f_name = str(flor).strip()
            f_key = f_name.lower()
            of4 = float(val4)
            pl4 = float(plan_4w_by_flor.get(f_key, 0.0))
            cob4 = (of4 * 100.0 / pl4) if pl4 > 0 else 100.0
            cobertura_4w.append({
                "tipo_flor": f_name,
                "oferta_tallos": round(of4, 0),
                "plan_tallos": round(pl4, 0),
                "cobertura_pct": round(cob4, 1),
                "brecha_tallos": round(of4 - pl4, 0),
            })

    serie_semanal = []
    tramos_meta = getattr(df_fc, "attrs", {}).get("tramos", {})
    sems_t1 = set(str(s) for s in tramos_meta.get("sems_t1", []))
    sems_t2 = set(str(s) for s in tramos_meta.get("sems_t2", []))
    sems_t3 = set(str(s) for s in tramos_meta.get("sems_t3", []))
    if not sems_t1 and not sems_t2 and not sems_t3:
        sems_t1 = set(cols_ok[:10])
        sems_t2 = set(cols_ok[10:14])
        sems_t3 = set(cols_ok[14:])

    oferta_sem_flor = (
        df_fc.assign(_f=df_fc[col_flor].astype(str).str.strip().str.lower()).groupby("_f")[cols_ok].sum().to_dict()
        if (not df_fc.empty and col_flor and cols_ok) else {}
    )
    presupuesto_map = obtener_mapa_presupuesto(db)
    plan_map = dict(zip(sems_h, plan_unif.get("serie_plan", []))) if plan_unif else {}
    for sem in cols_ok:
        oferta_tot = float(df_fc[sem].sum())
        if sem in sems_t1:
            t1, t2, t3 = oferta_tot, 0.0, 0.0
        elif sem in sems_t2:
            t1, t2, t3 = 0.0, oferta_tot, 0.0
        else:
            t1, t2, t3 = 0.0, 0.0, oferta_tot
        plan_v = float(plan_map.get(sem, 0.0))
        brecha_v = oferta_tot - plan_v
        cob_v = (oferta_tot * 100.0 / plan_v) if plan_v > 0 else 100.0
        p_info = presupuesto_map.get(str(sem), {})
        presup_v = float(p_info.get("unidades_semana", 0.0) or 0.0)
        temp_cfg = clasificar_temporada_semana(int(sem), especie_padre=especie_resuelta, db=db) if str(sem).isdigit() else ""
        if not temp_cfg:
            hol_lbl = ""
        elif "valentin" in temp_cfg.lower():
            hol_lbl = "San Valentín"
        elif "every" in temp_cfg.lower() or "regular" in temp_cfg.lower():
            hol_lbl = "Every Day"
        else:
            hol_lbl = temp_cfg
        of_fl = oferta_sem_flor.get(sem, {})
        serie_semanal.append({
            "semana": f"S{sem}",
            "semana_num": sem,
            "tramo_1_campo": round(t1, 0),
            "tramo_2_pedidos": round(t2, 0),
            "tramo_3_plan": round(t3, 0),
            "oferta_daisy": round(float(of_fl.get("daisy", 0.0) or 0.0), 0),
            "oferta_cushion": round(float(of_fl.get("cushion", 0.0) or 0.0), 0),
            "oferta_novelty": round(float(of_fl.get("novelty", 0.0) or 0.0), 0),
            "plan_daisy": round(float(plan_sem_flor.get((sem, "daisy"), 0.0) or 0.0), 0),
            "plan_cushion": round(float(plan_sem_flor.get((sem, "cushion"), 0.0) or 0.0), 0),
            "plan_novelty": round(float(plan_sem_flor.get((sem, "novelty"), 0.0) or 0.0), 0),
            "oferta_total": round(oferta_tot, 0),
            "plan_maestro": round(plan_v, 0),
            "presupuesto": round(presup_v, 0),
            "holiday": hol_lbl,
            "mes": p_info.get("mes", "") if p_info else "",
            "area_productiva_m2": float(
                (p_info.get("area_productiva_m2") if p_info else None)
                or getattr(sede_cfg, "area_productiva_reducida_m2", 62212.0)
                or 62212.0
            ),
            "unids_m2p": float(p_info.get("unids_m2p", 0.0) or 0.0),
            "brecha": round(brecha_v, 0),
            "cobertura_pct": round(cob_v, 1),
        })

    sems_enr_rows = (
        db.query(EjecucionEnraizamiento.semana_enraizamiento)
        .filter(EjecucionEnraizamiento.semana_enraizamiento.isnot(None))
        .distinct()
        .order_by(EjecucionEnraizamiento.semana_enraizamiento.desc())
        .limit(3)
        .all()
    )
    last3_enr = sorted(str(r[0]) for r in sems_enr_rows if r[0])
    esq_3w = 0
    cam_3w = 0.0
    if last3_enr:
        agg_enr = (
            db.query(
                _sqlfunc.coalesce(
                    _sqlfunc.sum(_sqlfunc.coalesce(EjecucionEnraizamiento.esquejes_reales, EjecucionEnraizamiento.esquejes_programados, 0)),
                    0,
                ),
                _sqlfunc.coalesce(_sqlfunc.sum(_sqlfunc.coalesce(EjecucionEnraizamiento.camas_reales, 0.0)), 0.0),
            )
            .filter(EjecucionEnraizamiento.semana_enraizamiento.in_(last3_enr))
            .first()
        )
        if agg_enr:
            esq_3w = int(agg_enr[0] or 0)
            cam_3w = float(agg_enr[1] or 0.0)

    _enriquecer_clima_semana_actual(clima, sede_id, db)

    sem_actual_lbl = f"S{cols_ok[0]}" if cols_ok else isocalendar_to_string(date.today())
    if not sem_actual_lbl.startswith("S"):
        sem_actual_lbl = f"S{sem_actual_lbl}"
    per4_actual = {"semana_objetivo": sem_actual_lbl, "semana_corte": None, "tallos": None, "ultimo_corte": None, "ultimo_objetivo": None, "ultimo_tallos": None}
    try:
        r_p4 = db.execute(
            _sqlt("SELECT semana_corte, SUM(tallos_proyectados) FROM snapshots_proyeccion_per4 WHERE semana_objetivo = :sem GROUP BY semana_corte ORDER BY semana_corte DESC LIMIT 1"),
            {"sem": sem_actual_lbl},
        ).fetchone()
        if r_p4:
            per4_actual["semana_corte"] = r_p4[0]
            per4_actual["tallos"] = int(r_p4[1] or 0)
        r_ult = db.execute(
            _sqlt(
                "SELECT semana_corte, semana_objetivo, SUM(tallos_proyectados) "
                "FROM snapshots_proyeccion_per4 "
                "WHERE COALESCE(origen, '') NOT LIKE 'TEST%' "
                "GROUP BY semana_corte, semana_objetivo "
                "ORDER BY semana_corte DESC, semana_objetivo ASC LIMIT 1"
            )
        ).fetchone()
        if r_ult:
            per4_actual["ultimo_corte"] = r_ult[0]
            per4_actual["ultimo_objetivo"] = r_ult[1]
            per4_actual["ultimo_tallos"] = int(r_ult[2] or 0)
    except Exception as exc:
        logger.warning("No se pudo consultar PER4 semana actual: %s", exc)

    anio_actual = str(_semana_actual_num()).lstrip("S")[:4]
    meta_ytd_m2 = cfg.get_meta_productividad_anio(anio_actual, sede_id)
    prod_ytd = {
        "anio": anio_actual,
        "sems_reales": 0,
        "tallos_reales": 0.0,
        "acumulado_m2": 0.0,
        "meta_anio_m2": round(meta_ytd_m2, 1),
        "serie_acum": [],
    }
    try:
        rows_ytd = db.execute(
            _sqlt(
                "SELECT semana_iso, COALESCE(SUM(tallos), 0) AS tallos "
                "FROM recepcion_diaria_poscosecha "
                "WHERE REPLACE(semana_iso, 'S', '') LIKE :anio_pat "
                "GROUP BY semana_iso "
                "ORDER BY REPLACE(semana_iso, 'S', '')"
            ),
            {"anio_pat": f"{anio_actual}%"},
        ).fetchall()
        acum_tallos = 0.0
        serie_acum = []
        for r_ytd in rows_ytd:
            acum_tallos += float(r_ytd[1] or 0.0)
            serie_acum.append(round(acum_tallos / area_actual_m2, 1))
        prod_ytd["sems_reales"] = len(rows_ytd)
        prod_ytd["tallos_reales"] = round(acum_tallos, 0)
        prod_ytd["acumulado_m2"] = round(acum_tallos / area_actual_m2, 1) if rows_ytd else 0.0
        prod_ytd["serie_acum"] = serie_acum
    except Exception as exc:
        logger.warning("No se pudo calcular productividad_ytd: %s", exc)

    from app.services.recepcion_diaria_service import calcular_aprovechamiento_resumen

    base = {
        "meta_anual_m2": meta_anual_m2,
        "occ_min_opt": occ_min_opt,
        "occ_max_opt": occ_max_opt,
        "umb_cumpl": umb_cumpl,
        "area_actual_m2": area_actual_m2,
        "ocupacion": ocupacion,
        "clima": clima,
        "df_fc": df_fc,
        "col_flor": col_flor,
        "df_p_norm": df_p_norm,
        "col_pf_val": col_pf_val,
        "plan_unif": plan_unif,
        "presupuesto_map": presupuesto_map,
        "cobertura_4w": cobertura_4w,
        "serie_semanal": serie_semanal,
        "esq_3w": esq_3w,
        "cam_3w": cam_3w,
        "last3_enr": last3_enr,
        "per4_actual": per4_actual,
        "anio_actual": anio_actual,
        "meta_futuro_m2": cfg.get_meta_productividad_anio("2027", sede_id),
        "prod_ytd": prod_ytd,
        "aprovechamiento_resumen": calcular_aprovechamiento_resumen(db),
        "especies_disponibles": especies_disponibles,
        "especie_resuelta": especie_resuelta or "",
        "temporadas_pendientes": all(not str(x.get("holiday") or "").strip() for x in serie_semanal) if serie_semanal else not bool(cfg.get_temporadas(especie_padre=especie_resuelta, db=db)),
    }
    with _DASHBOARD_CACHE_LOCK:
        _DASHBOARD_BASE_CACHE[key] = (time.monotonic(), base)
    return base


@router.get("/api/m01/dashboard")
def get_m01_dashboard(
    horizonte: int = Query(52, ge=4, le=104),
    sede_id: str = Query("CH"),
    anio: Optional[str] = Query(None),
    temporada: Optional[str] = Query(None),
    especie_padre: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    base = _obtener_dashboard_base(horizonte, sede_id, db, especie_padre=especie_padre)
    meta_anual_m2 = base["meta_anual_m2"]
    occ_min_opt = base["occ_min_opt"]
    occ_max_opt = base["occ_max_opt"]
    umb_cumpl = base["umb_cumpl"]
    area_actual_m2 = base["area_actual_m2"]
    ocupacion = base["ocupacion"]
    clima = base["clima"]
    df_fc = base["df_fc"]
    col_flor = base["col_flor"]
    df_p_norm = base["df_p_norm"]
    col_pf_val = base["col_pf_val"]
    plan_unif = base["plan_unif"]
    presupuesto_map = base["presupuesto_map"]
    cobertura_4w = base["cobertura_4w"]
    serie_semanal = base["serie_semanal"]
    esq_3w = base["esq_3w"]
    cam_3w = base["cam_3w"]
    last3_enr = base["last3_enr"]
    per4_actual = base["per4_actual"]
    anio_actual = base["anio_actual"]
    meta_futuro_m2 = base["meta_futuro_m2"]
    prod_ytd = base["prod_ytd"]
    aprovechamiento_resumen = base["aprovechamiento_resumen"]

    # Filtros en cascada y serie filtrada (100% calculado en backend)
    anio_clean = (anio or "").strip()
    temp_clean = (temporada or "").strip()
    hol_order = ["San Valentín", "Madres", "Summer", "Fall", "Navidad", "Every Day"]

    anios_disponibles = sorted({
        str(x["semana_num"])[:4]
        for x in serie_semanal
        if len(str(x["semana_num"])) >= 4 and (not temp_clean or (x["holiday"] or "Every Day") == temp_clean)
    })
    temporadas_pendientes = bool(base.get("temporadas_pendientes"))
    hols_set = set() if temporadas_pendientes else {
        (x["holiday"] or "Every Day")
        for x in serie_semanal
        if (not anio_clean or str(x["semana_num"]).startswith(anio_clean)) and str(x.get("holiday") or "").strip()
    }
    temporadas_disponibles = sorted(hols_set, key=lambda k: hol_order.index(k) if k in hol_order else 99)

    serie_filtrada = [
        x for x in serie_semanal
        if (not anio_clean or str(x["semana_num"]).startswith(anio_clean))
        and (not temp_clean or (x["holiday"] or "Every Day") == temp_clean)
    ]
    cols_filt = [x["semana_num"] for x in serie_filtrada]

    # Mix dinámico por tipo de flor sobre las semanas filtradas (sin listas fijas en front)
    from app.core.normalizers import normalizar_tipo_flor
    mix_flores = []
    if not df_p_norm.empty and col_pf_val and cols_filt:
        df_p_norm = df_p_norm.copy()
        df_p_norm["_flor_canon"] = df_p_norm["_flor_norm"].map(lambda x: normalizar_tipo_flor(x).lower())
        plan_by_flor_filt: dict[str, float] = (
            df_p_norm[df_p_norm["_sem"].isin(cols_filt)].groupby("_flor_canon")[col_pf_val].sum().to_dict()
        )
    else:
        plan_by_flor_filt = {}
    if not df_fc.empty and col_flor and cols_filt:
        df_fc_mix = df_fc.copy()
        df_fc_mix["_flor_canon"] = df_fc_mix[col_flor].map(normalizar_tipo_flor)
        grp = df_fc_mix.groupby("_flor_canon")[cols_filt].sum().sum(axis=1)
        total_mix = float(grp.sum()) or 1.0
        for flor, val in grp.sort_values(ascending=False).items():
            f_name = str(flor).strip()
            f_key = f_name.lower()
            of_val = float(val)
            pl_val = float(plan_by_flor_filt.get(f_key, 0.0))
            cumpl = (of_val * 100.0 / pl_val) if pl_val > 0 else 100.0
            mix_flores.append({
                "tipo_flor": f_name,
                "tallos": round(of_val, 0),
                "plan_tallos": round(pl_val, 0),
                "participacion_pct": round(of_val * 100.0 / total_mix, 1),
                "cumplimiento_pct": round(cumpl, 0),
            })

    # KPIs de Presupuesto y Resumen por Holiday / Mes sobre serie filtrada
    sems_con_presup = [x for x in serie_filtrada if x["presupuesto"] > 0]
    presupuesto_total = sum(x["presupuesto"] for x in sems_con_presup)
    oferta_en_presup = sum(x["oferta_total"] for x in sems_con_presup)
    plan_en_presup = sum(x["plan_maestro"] for x in sems_con_presup)
    cumpl_presup_pct = (oferta_en_presup * 100.0 / presupuesto_total) if presupuesto_total > 0 else 0.0
    cumpl_plan_presup_pct = (plan_en_presup * 100.0 / presupuesto_total) if presupuesto_total > 0 else 0.0
    prod_m2_real = (
        sum(x["oferta_total"] / max(1.0, x["area_productiva_m2"]) for x in sems_con_presup) / len(sems_con_presup)
        if sems_con_presup else 0.0
    )
    prod_m2_presup = (
        sum(x["unids_m2p"] for x in sems_con_presup) / len(sems_con_presup)
        if sems_con_presup else 0.0
    )

    hol_acc: dict[str, dict] = {}
    for x in sems_con_presup:
        h_name = x["holiday"] or "Every Day"
        if h_name not in hol_acc:
            hol_acc[h_name] = {"holiday": h_name, "semanas": 0, "oferta_tallos": 0.0, "plan_tallos": 0.0, "presupuesto_tallos": 0.0}
        hol_acc[h_name]["semanas"] += 1
        hol_acc[h_name]["oferta_tallos"] += x["oferta_total"]
        hol_acc[h_name]["plan_tallos"] += x["plan_maestro"]
        hol_acc[h_name]["presupuesto_tallos"] += x["presupuesto"]
    resumen_holidays = []
    for h_key in sorted(hol_acc.keys(), key=lambda k: hol_order.index(k) if k in hol_order else 99):
        row_h = hol_acc[h_key]
        pr_h = row_h["presupuesto_tallos"]
        of_h = row_h["oferta_tallos"]
        resumen_holidays.append({
            "holiday": h_key,
            "semanas": row_h["semanas"],
            "oferta_tallos": round(of_h, 0),
            "plan_tallos": round(row_h["plan_tallos"], 0),
            "presupuesto_tallos": round(pr_h, 0),
            "brecha_presup": round(of_h - pr_h, 0),
            "cumplimiento_presup_pct": round((of_h * 100.0 / pr_h), 1) if pr_h > 0 else 0.0,
        })

    meses_ord = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"]
    mes_acc: dict[str, dict] = {}
    for x in sems_con_presup:
        m_name = x["mes"] or ""
        if not m_name:
            continue
        if m_name not in mes_acc:
            mes_acc[m_name] = {"mes": m_name, "oferta_total": 0.0, "plan_maestro": 0.0, "presupuesto": 0.0}
        mes_acc[m_name]["oferta_total"] += x["oferta_total"]
        mes_acc[m_name]["plan_maestro"] += x["plan_maestro"]
        mes_acc[m_name]["presupuesto"] += x["presupuesto"]
    resumen_mensual = [
        {
            "mes": m,
            "oferta_total": round(mes_acc[m]["oferta_total"], 0),
            "plan_maestro": round(mes_acc[m]["plan_maestro"], 0),
            "presupuesto": round(mes_acc[m]["presupuesto"], 0),
        }
        for m in meses_ord if m in mes_acc
    ]

    total_oferta = sum(x["oferta_total"] for x in serie_filtrada)
    total_plan = (
        sum(x["plan_maestro"] for x in serie_filtrada)
        if (anio_clean or temp_clean)
        else float(plan_unif.get("total_plan", 0.0))
    )
    brecha_total = total_oferta - total_plan
    cob_global = (total_oferta * 100.0 / total_plan) if total_plan > 0 else 100.0

    # Estadísticas del gráfico principal (100% desde backend)
    if serie_filtrada:
        prom_sem = round(total_oferta / len(serie_filtrada), 0)
        pico_row = max(serie_filtrada, key=lambda r: r["oferta_total"])
        min_row = min(serie_filtrada, key=lambda r: r["oferta_total"])
        sems_meta = sum(1 for r in serie_filtrada if r["cobertura_pct"] >= umb_cumpl)
        pico_txt = f"{round(pico_row['oferta_total']):,}".replace(",", ".")
        min_txt = f"{round(min_row['oferta_total']):,}".replace(",", ".")
        estadisticas = {
            "promedio_semanal": prom_sem,
            "semana_pico": f"{pico_row['semana']} ({pico_txt})",
            "semana_minima": f"{min_row['semana']} ({min_txt})",
            "semanas_en_meta": f"{sems_meta} / {len(serie_filtrada)}",
        }
    else:
        estadisticas = {
            "promedio_semanal": 0,
            "semana_pico": "-",
            "semana_minima": "-",
            "semanas_en_meta": "0 / 0",
        }

    # Productividad acumulada YTD real del año en curso o proyección de año futuro

    usar_ytd = (not anio_clean) or (anio_clean == anio_actual)
    if usar_ytd:
        p_anio = anio_actual
        p_es_ytd = True
        p_sems = int(prod_ytd["sems_reales"])
        p_acum = float(prod_ytd["acumulado_m2"])
        p_meta = float(prod_ytd["meta_anio_m2"])
        p_serie = list(prod_ytd["serie_acum"])
    else:
        p_anio = anio_clean
        p_es_ytd = False
        p_sems = len(serie_filtrada)
        p_acum_raw = 0.0
        p_serie = []
        for r_sf in serie_filtrada:
            p_acum_raw += float(r_sf["oferta_total"] or 0.0) / max(1.0, float(r_sf["area_productiva_m2"] or area_actual_m2))
            p_serie.append(round(p_acum_raw, 1))
        p_acum = round(p_acum_raw, 1)
        p_meta = round(float(meta_futuro_m2 if p_anio != anio_actual else prod_ytd["meta_anio_m2"]), 1)

    p_brecha = round(p_acum - p_meta, 1)
    p_avance = round((p_acum * 100.0 / p_meta), 1) if p_meta > 0 else 0.0
    p_ritmo = round(p_acum / p_sems, 1) if p_sems > 0 else 0.0
    p_status = "optimal" if p_brecha >= 0 else ("warning" if p_avance >= umb_cumpl else "critical")

    productividad_resumen = {
        "anio": p_anio,
        "es_ytd": p_es_ytd,
        "semanas": p_sems,
        "acumulado_m2": p_acum,
        "meta_anio_m2": p_meta,
        "brecha_m2": p_brecha,
        "avance_pct": p_avance,
        "ritmo_sem_m2": p_ritmo,
        "status": p_status,
        "serie_acum": p_serie,
    }

    brecha_presup_val = round(oferta_en_presup - presupuesto_total, 0)
    status_presup = "optimal" if brecha_presup_val >= 0 else ("warning" if cumpl_presup_pct >= umb_cumpl else "critical")
    status_plan = "optimal" if brecha_total >= 0 else ("warning" if cob_global >= umb_cumpl else "critical")
    occ_pct_val = float(ocupacion.get("ocupacion_pct", 0.0) or 0.0)
    status_ocupacion = "optimal" if occ_min_opt <= occ_pct_val <= occ_max_opt else "warning"

    from app.core.normalizers import build_goal_line, build_plan_header

    goal_lines = [
        build_goal_line("plan_maestro_promedio", "Plan de Producción (Promedio)", round(total_plan / max(1, len(serie_filtrada)), 0), "tallos", "base", "serie_semanal"),
        build_goal_line("umbral_cumplimiento", "Umbral Cumplimiento S&OP", round(float(umb_cumpl), 1), "%", "min", "cobertura"),
        build_goal_line("meta_productividad_m2", "Meta Productividad Anual", round(float(meta_anual_m2), 1), "tallos/m2", "stretch", "productividad"),
        build_goal_line("ocupacion_optima_min", "Ocupación Mínima Óptima", round(occ_min_opt, 1), "%", "min", "ocupacion"),
        build_goal_line("ocupacion_optima_max", "Ocupación Máxima Óptima", round(occ_max_opt, 1), "%", "cap", "ocupacion"),
    ]
    sem_corte_dash = str(per4_actual.get("semana_corte") or (serie_filtrada[0]["semana"] if serie_filtrada else ""))
    plan_header = build_plan_header(
        module="dashboard",
        db=db,
        sede_id=sede_id,
        semana_corte=sem_corte_dash,
        horizonte_semanas=len(serie_filtrada),
        goal_lines=goal_lines,
    )

    return _clean_val({
        "sede_id": sede_id,
        "horizonte": horizonte,
        "filtros": {
            "anio": anio_clean,
            "temporada": temp_clean,
            "especie_padre": base.get("especie_resuelta", ""),
            "especies_disponibles": base.get("especies_disponibles", []),
            "temporadas_pendientes": temporadas_pendientes,
            "anios_disponibles": anios_disponibles,
            "temporadas_disponibles": temporadas_disponibles,
        },
        "kpis": {
            "oferta_total": round(total_oferta, 0),
            "plan_maestro_total": round(total_plan, 0),
            "brecha_neta": round(brecha_total, 0),
            "cobertura_pct": round(cob_global, 1),
            "tiene_presupuesto": bool(sems_con_presup) or bool(presupuesto_map),
            "presupuesto_total": round(presupuesto_total, 0),
            "oferta_en_presupuesto": round(oferta_en_presup, 0),
            "plan_en_presupuesto": round(plan_en_presup, 0),
            "cumplimiento_presupuesto_pct": round(cumpl_presup_pct, 1),
            "brecha_vs_presupuesto": brecha_presup_val,
            "cumplimiento_plan_vs_presup_pct": round(cumpl_plan_presup_pct, 1),
            "brecha_plan_vs_presupuesto": round(plan_en_presup - presupuesto_total, 0),
            "productividad_m2_real": round(prod_m2_real, 2),
            "productividad_m2_presup": round(prod_m2_presup, 2),
            "meta_tallos_m2_anual": round(meta_anual_m2, 1),
            "ocupacion_min_optima_pct": round(occ_min_opt, 1),
            "ocupacion_max_optima_pct": round(occ_max_opt, 1),
            "umbral_cumplimiento_pct": umb_cumpl,
            "status_presupuesto": status_presup,
            "status_plan": status_plan,
            "status_ocupacion": status_ocupacion,
            "productividad_resumen": productividad_resumen,
            "aprovechamiento_resumen": aprovechamiento_resumen,
            "ocupacion_camas": ocupacion,
            "enraizamiento_3w": {
                "esquejes": esq_3w,
                "camas": int(round(cam_3w)),
                "semanas": [f"S{s}" for s in last3_enr],
            },
        },
        "estadisticas": estadisticas,
        "clima": clima,
        "per4_actual": per4_actual,
        "serie_semanal": serie_filtrada,
        "resumen_mensual": resumen_mensual,
        "resumen_holidays": resumen_holidays,
        "mix_flores": mix_flores,
        "cobertura_4w": cobertura_4w,
        "goal_lines": goal_lines,
        "meta": plan_header["meta"],
        "vocabulary": plan_header["vocabulary"],
        "plan_header": plan_header,
    })


def _get_meta_wape_pct(db: Session) -> float:
    try:
        from app.models.config_models import OperacionGobernanzaConfig
        g = db.query(OperacionGobernanzaConfig).first()
        val = float(getattr(g, "meta_wape_pct", 18.0) or 18.0)
        return val if val > 0 else 18.0
    except Exception:
        return 18.0


def _calcular_foco_piloto_variedades(db: Session) -> list[dict]:
    from app.services.calibracion_service import inicializar_o_cargar_datalake

    meta_wape = _get_meta_wape_pct(db)
    umbral_vig = min(12.0, round(meta_wape * 0.67, 1))
    foco_piloto: list[dict] = []
    try:
        df_fp = inicializar_o_cargar_datalake(db=db)
        if isinstance(df_fp, pd.DataFrame) and not df_fp.empty:
            df_fp = df_fp[(df_fp["Estimado_Proyectado"] > 0) & (df_fp["Real_Recepcionado"] > 0)].copy()
            if not df_fp.empty:
                df_fp["_sem_ord"] = df_fp["Semana"].astype(str).str.replace("S", "", regex=False)
                df_fp["_err_abs"] = (df_fp["Real_Recepcionado"] - df_fp["Estimado_Proyectado"]).abs()
                for (var_n, fl_n), grp_v in df_fp.groupby(["Variedad", "Flor"]):
                    grp_v = grp_v.sort_values("_sem_ord").tail(12)
                    real_sum = float(grp_v["Real_Recepcionado"].sum())
                    err_sum = float(grp_v["_err_abs"].sum())
                    n_sems = int(grp_v["_sem_ord"].nunique())
                    wape_v = round((err_sum / real_sum * 100.0) if real_sum > 0 else 0.0, 1)
                    ult = grp_v.iloc[-1]
                    ult_real = float(ult["Real_Recepcionado"])
                    ult_est = float(ult["Estimado_Proyectado"])
                    ult_desv = round(((ult_real - ult_est) / ult_est * 100.0) if ult_est > 0 else 0.0, 1)
                    motivos = []
                    if wape_v > meta_wape:
                        motivos.append(f"WAPE > {meta_wape:.0f}%")
                    if n_sems < 4:
                        motivos.append(f"{n_sems} sem. (< 4)")
                    if abs(ult_desv) > 15.0:
                        motivos.append(f"últ. desvío {ult_desv:+.1f}%")
                    if motivos:
                        nivel, accion = "PRIORITARIA", f"Tomar cama piloto ({', '.join(motivos)})"
                    elif wape_v > umbral_vig:
                        nivel, accion = "VIGILANCIA", "Alternar ciclo"
                    else:
                        nivel, accion = "ESTABLE", "Omitible este ciclo"
                    foco_piloto.append({
                        "variedad": str(var_n),
                        "flor": str(fl_n),
                        "semanas": n_sems,
                        "wape_pct": wape_v,
                        "ultima_desv_pct": ult_desv,
                        "nivel": nivel,
                        "accion": accion,
                    })
                foco_piloto.sort(key=lambda x: (-{"PRIORITARIA": 2, "VIGILANCIA": 1, "ESTABLE": 0}[x["nivel"]], -x["wape_pct"]))
    except Exception as exc:
        logger.warning("No se pudo calcular foco piloto en M02: %s", exc)
    return foco_piloto


def _generar_plano_camas_piloto(
    db: Session,
    incluir_vigilancia: bool = True,
    incluir_estables: bool = False,
    seed_offset: int = 0,
    bloque: Optional[str] = None,
    max_camas_override: Optional[int] = None,
    max_bloque_override: Optional[int] = None,
) -> dict:
    import math
    from sqlalchemy import text as sa_text
    from app.models.config_models import OperacionGobernanzaConfig
    from app.services.forecast_service import isocalendar_to_string

    sem_iso = f"S{isocalendar_to_string(date.today())}"
    gob = db.query(OperacionGobernanzaConfig).first()
    max_camas_activas = int(max_camas_override if max_camas_override is not None else (getattr(gob, "piloto_max_camas_activas", None) or 30))
    max_camas_bloque = int(max_bloque_override if max_bloque_override is not None else (getattr(gob, "piloto_max_camas_bloque", None) or 8))
    pct_occ_min = float(getattr(gob, "piloto_pct_ocupacion_min_bloque", None) or 90.0)
    dias_sep_blq = int(getattr(gob, "piloto_dias_separacion_bloques", None) or 21)

    foco_list = _calcular_foco_piloto_variedades(db)
    foco_map = {str(r["variedad"]).strip().lower(): r for r in foco_list}

    occ_rows = db.execute(sa_text("""
        SELECT REPLACE(TRIM(u.bloque), '.0', '') AS blq,
               COUNT(DISTINCT u.id) AS total_camas,
               COUNT(DISTINCT CASE WHEN s.id IS NOT NULL AND (s.estado IS NULL OR s.estado != 'ERRADICADA') THEN u.id END) AS sembradas
        FROM ubicaciones u
        LEFT JOIN siembras s ON s.ubicacion_id = u.id
        WHERE u.bloque IS NOT NULL AND LOWER(TRIM(u.bloque)) NOT IN ('', 'nan', 'none')
        GROUP BY REPLACE(TRIM(u.bloque), '.0', '')
    """)).fetchall()

    tot_finca_camas = sum(int(r[1] or 0) for r in occ_rows)
    tot_finca_semb = sum(int(r[2] or 0) for r in occ_rows)
    ocupacion_finca_pct = round((tot_finca_semb / tot_finca_camas * 100.0) if tot_finca_camas > 0 else 0.0, 1)

    bloques_occ: dict[str, float] = {}
    bloques_aptos: set[str] = set()
    for blq, tot_c, semb_c in occ_rows:
        b_str = str(blq or "").strip()
        pct = round((int(semb_c or 0) / int(tot_c or 1) * 100.0) if tot_c else 0.0, 1)
        bloques_occ[b_str] = pct
        if pct >= pct_occ_min:
            bloques_aptos.add(b_str)

    if not bloques_aptos:
        return {
            "ok": True,
            "semana_iso": sem_iso,
            "ocupacion_finca_pct": ocupacion_finca_pct,
            "bloques_aptos": [],
            "max_camas_activas": max_camas_activas,
            "max_camas_bloque": max_camas_bloque,
            "total_camas": 0,
            "bloques": 0,
            "items": [],
        }

    rows = db.execute(sa_text("""
        SELECT REPLACE(TRIM(u.bloque), '.0', ''), COALESCE(u.nave, ''), COALESCE(u.lado, ''), u.cama,
               v.nombre, COALESCE(v.flor, ''), s.fecha_siembra, COALESCE(s.plantas_sembradas, 0)
        FROM siembras s
        JOIN ubicaciones u ON u.id = s.ubicacion_id
        JOIN variedades v ON v.id = s.variedad_id
        WHERE (s.estado IS NULL OR s.estado != 'ERRADICADA')
          AND u.bloque IS NOT NULL AND LOWER(TRIM(u.bloque)) NOT IN ('', 'nan', 'none')
    """)).fetchall()

    # Días reales de inicio de producción y desbotone por variedad
    dias_inicio_var = {
        str(r[0]).strip().lower(): int(round(float(r[1])))
        for r in db.execute(sa_text("""
            SELECT LOWER(TRIM(variedad_nombre)), AVG(julianday(fecha_inicio_produccion) - julianday(fecha_siembra))
            FROM historico_curvas
            WHERE fecha_inicio_produccion IS NOT NULL AND fecha_siembra IS NOT NULL
            GROUP BY LOWER(TRIM(variedad_nombre))
        """)).fetchall()
        if r[0] and r[1]
    }
    dias_desb_var = {
        str(r[0]).strip().lower(): int(r[1])
        for r in db.execute(sa_text("SELECT LOWER(TRIM(nombre)), COALESCE(dias_desb, 0) FROM variedades")).fetchall()
        if r[0] and r[1] and int(r[1]) > 0
    }
    dias_inicio_flor = {
        str(r[0]).strip().lower(): int(r[1]) * 7
        for r in db.execute(sa_text(
            "SELECT LOWER(TRIM(nombre)), COALESCE(semanas_a_cosecha, 11) FROM especies_cultivo_config"
        )).fetchall()
        if r[0] and r[1]
    }

    # Dispersión histórica real por (Variedad, Bloque) y semanas sin piloto (Neyman)
    hoy_dt = date.today()
    var_last_dt: dict[str, date] = {}
    var_blq_last_dt: dict[tuple[str, str], date] = {}
    var_dias_vals: dict[str, list[float]] = {}
    var_blq_dias_vals: dict[tuple[str, str], list[float]] = {}

    try:
        for vn_h, fs_h, fi_h in db.execute(sa_text(
            "SELECT LOWER(TRIM(variedad_nombre)), fecha_siembra, fecha_inicio_produccion "
            "FROM historico_curvas WHERE fecha_siembra IS NOT NULL"
        )).fetchall():
            if not vn_h:
                continue
            try:
                dt_fs = date.fromisoformat(str(fs_h)[:10])
                if vn_h not in var_last_dt or dt_fs > var_last_dt[vn_h]:
                    var_last_dt[vn_h] = dt_fs
                if fi_h:
                    d_c = (date.fromisoformat(str(fi_h)[:10]) - dt_fs).days
                    if 30 <= d_c <= 150:
                        var_dias_vals.setdefault(vn_h, []).append(float(d_c))
            except Exception:
                continue
    except Exception:
        pass

    try:
        for vn_p, blq_p, fs_p, d_ini_p in db.execute(sa_text(
            "SELECT LOWER(TRIM(variedad)), REPLACE(TRIM(bloque), '.0', ''), fecha_siembra, dias_a_inicio_corte "
            "FROM ciclos_piloto WHERE variedad IS NOT NULL"
        )).fetchall():
            if not vn_p or not blq_p:
                continue
            key_vb = (vn_p, str(blq_p).strip())
            try:
                if fs_p:
                    dt_p = date.fromisoformat(str(fs_p)[:10])
                    if vn_p not in var_last_dt or dt_p > var_last_dt[vn_p]:
                        var_last_dt[vn_p] = dt_p
                    if key_vb not in var_blq_last_dt or dt_p > var_blq_last_dt[key_vb]:
                        var_blq_last_dt[key_vb] = dt_p
            except Exception:
                pass
            if d_ini_p is not None and 30 <= float(d_ini_p) <= 150:
                var_dias_vals.setdefault(vn_p, []).append(float(d_ini_p))
                var_blq_dias_vals.setdefault(key_vb, []).append(float(d_ini_p))
    except Exception:
        pass

    def _std(vals: list[float], fallback: float = 3.0) -> float:
        if len(vals) < 2:
            return fallback
        mu = sum(vals) / len(vals)
        return max(0.5, math.sqrt(sum((x - mu) ** 2 for x in vals) / len(vals)))

    # Agrupar por variedad -> bloque y acumular volumen real por variedad
    por_var_blq: dict[str, dict[str, list[dict]]] = {}
    vol_por_var: dict[str, float] = {}
    for b_str, nave, lado, cama_raw, var_nom, fl_nom, f_siem, plantas in rows:
        b_clean = str(b_str or "").strip()
        if b_clean not in bloques_aptos:
            continue
        var_clean = str(var_nom or "").strip()
        if not var_clean:
            continue
        f_info = foco_map.get(var_clean.lower())
        nivel = f_info["nivel"] if f_info else "PRIORITARIA"
        wape_pct = f_info["wape_pct"] if f_info else None
        accion = f_info["accion"] if f_info else "Sin historia WAPE — priorizar"

        if nivel == "VIGILANCIA" and not incluir_vigilancia:
            continue
        if nivel == "ESTABLE" and not incluir_estables:
            continue

        f_siem_str = str(f_siem or "")[:10]
        fl_clean = str(fl_nom or "").strip()
        dias_corte = dias_inicio_var.get(var_clean.lower()) or dias_inicio_flor.get(fl_clean.lower(), 77)
        raw_desb = dias_desb_var.get(var_clean.lower()) or 0
        dias_desb = raw_desb if raw_desb >= 28 else max(28, int(round(dias_corte * 0.62)))
        etapa_c = "PROXIMA"
        prioridad_ventana = 2
        dias_para_corte = 999
        try:
            dt_s_c = date.fromisoformat(f_siem_str)
            dias_sembrada = (date.today() - dt_s_c).days
            dt_corte = dt_s_c + timedelta(days=dias_corte)
            dt_desb = dt_s_c + timedelta(days=dias_desb)
            f_corte_est = dt_corte.isoformat()
            dias_para_corte = (dt_corte - date.today()).days
            if dias_sembrada >= 28:
                if dt_corte - timedelta(days=7) <= date.today():
                    etapa_c = "PRE_COSECHA"
                    prioridad_ventana = 0
                elif dt_desb - timedelta(days=7) <= date.today():
                    etapa_c = "POR_DESBOTONAR"
                    prioridad_ventana = 1
        except Exception:
            f_corte_est = ""

        pl_i = int(plantas or 0)
        vol_por_var[var_clean] = vol_por_var.get(var_clean, 0.0) + float(pl_i)
        n_str = str(nave or "").replace(".0", "").strip()
        c_str = str(cama_raw or "").replace(".0", "").strip()
        por_var_blq.setdefault(var_clean, {}).setdefault(b_clean, []).append({
            "bloque": b_clean,
            "bloque_ocupacion_pct": bloques_occ.get(b_clean, 100.0),
            "nave": n_str,
            "lado": str(lado or "").strip(),
            "cama": c_str,
            "variedad": var_clean,
            "flor": fl_clean,
            "fecha_siembra": f_siem_str,
            "fecha_corte_est": f_corte_est,
            "etapa": etapa_c,
            "prioridad_ventana": prioridad_ventana,
            "dias_para_corte": dias_para_corte,
            "plantas": pl_i,
            "wape_pct": wape_pct,
            "nivel": nivel,
            "accion": accion,
            "camas_disponibles": 0,
        })

    # Peso estadístico Neyman por Variedad: I_v = Volumen_v * WAPE_v * (1 + 0.15 * semanas_sin_piloto)
    impacto_vars: dict[str, float] = {}
    sem_sin_pil_var: dict[str, float] = {}
    for vc in por_var_blq.keys():
        vl = vc.lower()
        last_dt = var_last_dt.get(vl)
        sem_sin = min(26.0, max(0.0, (hoy_dt - last_dt).days / 7.0)) if last_dt else 12.0
        sem_sin_pil_var[vc] = round(sem_sin, 1)
        f_info = foco_map.get(vl)
        wape_eff = float(f_info["wape_pct"]) if (f_info and f_info.get("wape_pct") is not None) else 25.0
        vol_v = max(1.0, vol_por_var.get(vc, 1.0))
        impacto_vars[vc] = vol_v * max(5.0, wape_eff) * (1.0 + 0.15 * sem_sin)

    vars_por_impacto = sorted(por_var_blq.keys(), key=lambda v: (-impacto_vars[v], v))
    vars_por_rotacion = sorted(por_var_blq.keys(), key=lambda v: (-sem_sin_pil_var[v], -impacto_vars[v], v))

    cupo_total = max(1, max_camas_activas)
    cupo_impacto = max(1, int(round(cupo_total * 0.80)))
    seleccion: list[dict] = []
    camas_en_bloque: dict[str, int] = {}
    fechas_activas_por_bloque: dict[str, list[date]] = {}
    ventanas_por_var: dict[str, list[tuple[str, date]]] = {}
    elegidas_keys: set[tuple[str, str, str]] = set()

    def _parse_dt(s: str) -> Optional[date]:
        try:
            return date.fromisoformat(s)
        except Exception:
            return None

    def _intentar_asignar_variedad(var_clean: str, max_k: int) -> int:
        if len(seleccion) >= cupo_total:
            return 0
        blqs_map = por_var_blq[var_clean]
        vl = var_clean.lower()
        std_var = _std(var_dias_vals.get(vl, []), fallback=3.0)

        def _score_bloque(b_clean: str) -> tuple[float, int, str]:
            disp_vb = _std(var_blq_dias_vals.get((vl, b_clean), []), fallback=max(2.0, std_var * 0.85))
            last_vb = var_blq_last_dt.get((vl, b_clean))
            sem_vb = min(26.0, max(0.0, (hoy_dt - last_vb).days / 7.0)) if last_vb else sem_sin_pil_var.get(var_clean, 12.0)
            score = disp_vb * (1.0 + 0.1 * sem_vb) + 0.05 * len(blqs_map[b_clean])
            return (-score, -len(blqs_map[b_clean]), b_clean)

        blq_orden = sorted(blqs_map.keys(), key=_score_bloque)
        asignadas_v = 0
        ventanas_tomadas = ventanas_por_var.setdefault(var_clean, [])

        for b_clean in blq_orden:
            if len(seleccion) >= cupo_total or asignadas_v >= max_k:
                break
            if camas_en_bloque.get(b_clean, 0) >= max_camas_bloque:
                continue

            candidatos = [
                c for c in blqs_map[b_clean]
                if (c["bloque"], c["lado"], c["cama"]) not in elegidas_keys
            ]
            if not candidatos:
                continue

            rng = random.Random(f"{sem_iso}:{seed_offset}:{b_clean}:{vl}")
            cands_sin_cruce = []
            for c in candidatos:
                dt_c = _parse_dt(c["fecha_siembra"])
                if not dt_c:
                    cands_sin_cruce.append(c)
                    continue
                cruza_var = any(
                    b_prev != b_clean and abs((dt_c - dt_prev).days) < dias_sep_blq
                    for b_prev, dt_prev in ventanas_tomadas
                )
                cruza_otro_bloque = any(
                    b_otro != b_clean and any(abs((dt_c - dt_o).days) < max(7, dias_sep_blq - 7) for dt_o in dts_o)
                    for b_otro, dts_o in fechas_activas_por_bloque.items()
                )
                if not cruza_var and not cruza_otro_bloque:
                    cands_sin_cruce.append(c)

            pool = cands_sin_cruce if cands_sin_cruce else ([] if ventanas_tomadas else candidatos)
            if not pool:
                continue

            pool_ventana = [c for c in pool if c.get("prioridad_ventana", 2) <= 1]
            if not pool_ventana:
                continue

            cupo_blq_rem = max_camas_bloque - camas_en_bloque.get(b_clean, 0)
            cupo_tot_rem = cupo_total - len(seleccion)
            k = min(max_k - asignadas_v, cupo_blq_rem, cupo_tot_rem, len(pool_ventana))
            if k <= 0:
                continue

            pool_sorted = sorted(pool_ventana, key=lambda c: (c.get("prioridad_ventana", 2), abs(c.get("dias_para_corte", 999))))

            for cand in pool_sorted[:k]:
                elegida = dict(cand)
                elegida["camas_disponibles"] = len(blqs_map[b_clean])
                elegida["impacto_score"] = round(impacto_vars[var_clean], 0)
                seleccion.append(elegida)
                elegidas_keys.add((elegida["bloque"], elegida["lado"], elegida["cama"]))
                camas_en_bloque[b_clean] = camas_en_bloque.get(b_clean, 0) + 1
                asignadas_v += 1
                dt_e = _parse_dt(elegida["fecha_siembra"])
                if dt_e:
                    ventanas_tomadas.append((b_clean, dt_e))
                    fechas_activas_por_bloque.setdefault(b_clean, []).append(dt_e)
        return asignadas_v

    # Pase 1 (80%): Alto impacto WAPE * Volumen * antigüedad sin piloto
    for idx_v, vc in enumerate(vars_por_impacto):
        if len(seleccion) >= cupo_impacto:
            break
        _intentar_asignar_variedad(vc, max_k=2 if idx_v < 5 else 1)

    # Pase 2 (20% rotativo): Variedades con más semanas sin muestreo aún no cubiertas
    for vc in vars_por_rotacion:
        if len(seleccion) >= cupo_total:
            break
        if vc not in ventanas_por_var or not ventanas_por_var[vc]:
            _intentar_asignar_variedad(vc, max_k=1)

    # Pase 3 (completar cupo si aún hay capacidad disponible en alto impacto)
    for vc in vars_por_impacto:
        if len(seleccion) >= cupo_total:
            break
        _intentar_asignar_variedad(vc, max_k=1)

    def _num_key(val: str) -> tuple[int, str]:
        try:
            return (0, f"{int(float(val)):06d}")
        except Exception:
            return (1, val)

    seleccion.sort(key=lambda x: (_num_key(x["bloque"]), x["nave"], x["lado"], _num_key(x["cama"]), x["variedad"]))
    bloque_fil = str(bloque or "").replace(".0", "").strip()
    if bloque_fil:
        seleccion = [x for x in seleccion if x["bloque"] == bloque_fil]
    bloques_sel = sorted({x["bloque"] for x in seleccion}, key=_num_key)
    bloques_unicos = len(bloques_sel)
    bloques_aptos_out = bloques_sel if (seleccion or bloque_fil) else sorted(bloques_aptos, key=_num_key)
    from app.core.database import get_active_sede_id
    from app.services.piloto_service import obtener_cumplimiento_plano_piloto
    cumplimiento = obtener_cumplimiento_plano_piloto(db, sede_id=get_active_sede_id())
    return {
        "ok": True,
        "semana_iso": sem_iso,
        "ocupacion_finca_pct": ocupacion_finca_pct,
        "bloques_aptos": bloques_aptos_out,
        "bloque_filtro": bloque_fil or None,
        "max_camas_activas": max_camas_activas,
        "max_camas_bloque": max_camas_bloque,
        "total_camas": len(seleccion),
        "bloques": bloques_unicos,
        "cumplimiento": cumplimiento,
        "items": seleccion,
    }


def _obtener_m02_base(sede_id: str, db: Session) -> dict:
    """Calcula o reutiliza desde caché TTL la telemetría y datalake base de M02."""
    from app.core.database import db_sede_key
    key = f"{db_sede_key(db)}:{sede_id or 'CH'}"
    now = time.monotonic()
    with _M02_M03_CACHE_LOCK:
        hit = _M02_BASE_CACHE.get(key)
        if hit and (now - hit[0]) < _DASHBOARD_CACHE_TTL_SEC:
            return hit[1]

    from app.services.calibracion_service import inicializar_o_cargar_datalake, calcular_precision_datalake

    cal = cargar_parametros_calibrados(db=db)
    # SOP-CAL-03 (C/D): precisión REAL fuera de muestra (datalake, 12 semanas ISO cerradas).
    precision_real = calcular_precision_datalake(db=db)
    recep = obtener_metricas_recepcion_diaria(db=db)
    clima = _enriquecer_clima_semana_actual(obtener_metricas_semana_actual_clima(sede_id=sede_id, db=db), sede_id, db)
    try:
        pulso = obtener_pulso_termico_lotes(db=db)
        if isinstance(pulso, dict):
            pulso_rows = {k: v for k, v in pulso.items() if k != "lotes_detalle"}
        elif isinstance(pulso, pd.DataFrame):
            pulso_rows = pulso.head(30)
        else:
            pulso_rows = pulso
    except Exception as exc:
        logger.warning("No se pudo obtener pulso térmico en M02: %s", exc)
        pulso_rows = {}

    df_dl = pd.DataFrame()
    flores_disp: list[str] = []
    try:
        df_dl = inicializar_o_cargar_datalake(db=db)
        if isinstance(df_dl, pd.DataFrame) and not df_dl.empty and "Flor" in df_dl.columns:
            flores_disp = sorted({str(f).strip() for f in df_dl["Flor"].dropna().unique() if str(f).strip()})
    except Exception as exc:
        logger.warning("No se pudo cargar datalake en M02: %s", exc)

    if not flores_disp and isinstance(cal, dict):
        flores_disp = sorted(str(k).strip() for k in (cal.get("por_flor") or {}).keys() if str(k).strip())

    foco_piloto = _calcular_foco_piloto_variedades(db)
    foco_resumen = {
        "prioritarias": sum(1 for r in foco_piloto if r.get("nivel") == "PRIORITARIA"),
        "estables": sum(1 for r in foco_piloto if r.get("nivel") == "ESTABLE"),
    }
    meta_wape = float(_get_meta_wape_pct(db))

    # SOP-CAL-03 (E): esta tabla es el ERROR DE AJUSTE de la calibración (sobre los mismos datos con
    # que se eligieron los parámetros), NO la precisión fuera de muestra. Se rotula como tal.
    wape_tabla = []
    for fl_name, v in (cal.get("por_flor") or {}).items():
        w_val = float(v.get("wape_%", 0.0) or 0.0)
        wape_tabla.append({
            "flor": fl_name,
            "alpha": v.get("alpha", 0),
            "ponderacion": v.get("ponderacion_%", 0),
            "ciclos": v.get("num_ciclos", 0),
            "wape": w_val,
            "bias": v.get("bias_%", 0),
            "etiqueta_medida": "Ajuste de calibración",
            "status": "optimal" if w_val <= meta_wape else "warning",
            "estado_label": "Ajuste bajo" if w_val <= meta_wape else "Ajuste alto",
        })
    g_cal = cal.get("global") or {}
    if g_cal:
        gw_val = float(g_cal.get("wape_%", 0.0) or 0.0)
        wape_tabla.append({
            "flor": "Global",
            "alpha": g_cal.get("alpha", 0),
            "ponderacion": g_cal.get("ponderacion_%", 0),
            "ciclos": g_cal.get("num_ciclos", 0),
            "wape": gw_val,
            "bias": g_cal.get("bias_%", 0),
            "etiqueta_medida": "Ajuste de calibración",
            "status": "optimal" if gw_val <= meta_wape else "warning",
            "estado_label": "Ajuste bajo" if gw_val <= meta_wape else "Ajuste alto",
        })

    # SOP-CAL-03 (C/D): tabla de PRECISIÓN REAL para la UI (por flor + global). Con datos
    # insuficientes (< mínimo de semanas) no se muestra % ni 'En Rango Óptimo'.
    # SOP-CAL-03 (ajuste 2): la suficiencia se evalúa POR FLOR (cada serie con >= mínimo de
    # semanas propias con recepción) y aparte para el Global; una flor insuficiente no muestra
    # % ni 'En Rango Óptimo' aunque otra flor sí tenga datos.
    precision_tabla = []
    for fl_name, pv in (precision_real.get("por_flor") or {}).items():
        w_val = pv.get("wape_%")
        suf_fl = bool(pv.get("suficiente"))
        precision_tabla.append({
            "flor": fl_name,
            "wape": w_val,
            "semanas_usadas": pv.get("semanas_usadas", 0),
            "n_variedades": pv.get("n_variedades", 0),
            "status": ("optimal" if (w_val is not None and w_val <= meta_wape) else "warning") if suf_fl else "insufficient",
            "estado_label": ("En Rango Óptimo" if (w_val is not None and w_val <= meta_wape) else "Desviación Moderada") if suf_fl else "Sin datos suficientes",
        })
    pg = precision_real.get("global") or {}
    pg_w = pg.get("wape_%")
    suf_g = bool(pg.get("suficiente"))
    precision_tabla.append({
        "flor": "Global",
        "wape": pg_w,
        "semanas_usadas": pg.get("semanas_usadas", 0),
        "n_variedades": pg.get("n_variedades", 0),
        "status": ("optimal" if (pg_w is not None and pg_w <= meta_wape) else "warning") if suf_g else "insufficient",
        "estado_label": ("En Rango Óptimo" if (pg_w is not None and pg_w <= meta_wape) else "Desviación Moderada") if suf_g else "Sin datos suficientes",
    })

    base = {
        "calibracion": cal,
        "precision_real": precision_real,
        "precision_tabla": precision_tabla,
        "recepcion_diaria": recep,
        "clima": clima,
        "pulso_termico": pulso_rows,
        "df_dl": df_dl,
        "flores_disponibles": flores_disp,
        "foco_piloto_variedades": foco_piloto,
        "foco_resumen": foco_resumen,
        "wape_tabla": wape_tabla,
        "meta_wape_pct": meta_wape,
    }
    with _M02_M03_CACHE_LOCK:
        _M02_BASE_CACHE[key] = (time.monotonic(), base)
    return base


@router.get("/api/m02/precision")
def get_m02_precision(
    sede_id: str = Query("CH"),
    flor: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    base = _obtener_m02_base(sede_id, db)
    cal = base["calibracion"]
    precision_real = base["precision_real"]
    recep = base["recepcion_diaria"]
    clima = base["clima"]
    pulso_rows = base["pulso_termico"]
    df_dl = base["df_dl"]
    meta_wape = base["meta_wape_pct"]

    delta_dias = float((pulso_rows or {}).get("delta_dias_promedio", 0.0) or 0.0) if isinstance(pulso_rows, dict) else 0.0
    pulso_estado = "Adelantada" if delta_dias < -0.5 else ("Atrasada" if delta_dias > 0.5 else "En Tiempo")

    # SOP-CAL-03 (D): el estado de precisión usa la medida REAL; con datos insuficientes no hay % ni
    # 'En Rango Óptimo'. 'status_wape' se conserva para compatibilidad, pero ahora refleja la precisión real.
    pr_global = float((precision_real.get("global") or {}).get("wape_%") or 0.0)
    pr_suf = bool(precision_real.get("suficiente"))
    status_precision = ("optimal" if pr_global <= meta_wape else "warning") if pr_suf else "insufficient"
    status_wape = status_precision

    comparativo_yoy = {"anio_prev": None, "anio_curr": None, "vol_prev": 0, "vol_curr": 0, "delta_pct": 0.0, "semanas": [], "serie_prev": [], "serie_curr": []}
    try:
        if isinstance(df_dl, pd.DataFrame) and not df_dl.empty:
            df_f = df_dl[df_dl["Flor"].astype(str).str.lower() == flor.lower()] if flor else df_dl
            s_str = df_f["Semana"].astype(str).str.replace("S", "", regex=False)
            df_f = df_f.assign(_anio=pd.to_numeric(s_str.str[:4], errors="coerce"), _sem=pd.to_numeric(s_str.str[4:6], errors="coerce")).dropna(subset=["_anio", "_sem"])
            anios = sorted(df_f["_anio"].astype(int).unique().tolist())
            if len(anios) >= 2:
                y_prev, y_curr = anios[-2], anios[-1]
                grp = df_f.groupby(["_anio", "_sem"])["Real_Recepcionado"].sum().unstack(level=0, fill_value=0.0)
                max_sem = int(df_f[df_f["_anio"] == y_curr]["_sem"].max())
                sems_idx = [s for s in range(1, max_sem + 1) if s in grp.index]
                s_prev = [round(float(grp.loc[s, y_prev]) if y_prev in grp.columns else 0.0, 0) for s in sems_idx]
                s_curr = [round(float(grp.loc[s, y_curr]) if y_curr in grp.columns else 0.0, 0) for s in sems_idx]
                v_prev, v_curr = sum(s_prev), sum(s_curr)
                comparativo_yoy = {
                    "anio_prev": y_prev,
                    "anio_curr": y_curr,
                    "vol_prev": v_prev,
                    "vol_curr": v_curr,
                    "delta_pct": round(((v_curr - v_prev) / v_prev * 100.0) if v_prev > 0 else 0.0, 1),
                    "semanas": [f"S{s:02d}" for s in sems_idx],
                    "serie_prev": s_prev,
                    "serie_curr": s_curr,
                }
    except Exception as exc:
        logger.warning("Error comparativo YoY M02: %s", exc)

    return _clean_val({
        "calibracion": cal,
        "precision_real": precision_real,
        "precision_tabla": base["precision_tabla"],
        "status_precision": status_precision,
        "recepcion_diaria": recep,
        "clima": clima,
        "pulso_termico": pulso_rows,
        "pulso_estado": pulso_estado,
        "status_wape": status_wape,
        "flores_disponibles": base["flores_disponibles"],
        "comparativo_yoy": comparativo_yoy,
        "foco_piloto_variedades": base["foco_piloto_variedades"],
        "foco_resumen": base["foco_resumen"],
        "wape_tabla": base["wape_tabla"],
        "meta_wape_pct": meta_wape,
    })


@router.get("/api/m02/plano-piloto")
def get_m02_plano_piloto(
    incluir_vigilancia: bool = Query(True),
    incluir_estables: bool = Query(False),
    seed_offset: int = Query(0, ge=0),
    bloque: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    return _clean_val(_generar_plano_camas_piloto(
        db,
        incluir_vigilancia=incluir_vigilancia,
        incluir_estables=incluir_estables,
        seed_offset=seed_offset,
        bloque=bloque,
    ))


@router.post("/api/m02/plano-piloto/publicar")
def post_m02_plano_piloto_publicar(
    payload: Optional[dict] = Body(None),
    db: Session = Depends(get_db),
):
    from api.deps import _current_actor
    from app.core.database import get_active_sede_id
    from app.services.piloto_service import publicar_plano_piloto_a_movil
    from app.services.auditoria_service import registrar_evento_auditoria

    body = payload or {}
    items = body.get("items")
    if not isinstance(items, list) or not items:
        res = _generar_plano_camas_piloto(
            db,
            incluir_vigilancia=bool(body.get("incluir_vigilancia", True)),
            incluir_estables=bool(body.get("incluir_estables", False)),
            seed_offset=int(body.get("seed_offset") or 0),
            bloque=body.get("bloque"),
        )
        items = res.get("items", [])

    pub = publicar_plano_piloto_a_movil(db, items=items, sede_id=get_active_sede_id())
    registrar_evento_auditoria(
        db,
        *_current_actor(),
        f"Publicó Plano Oficial Camas Piloto a /movil ({pub['creados']} nuevas, {pub['omitidos']} omitidas)",
    )
    return _clean_val(pub)


@router.get("/api/m02/plano-piloto/export")
def export_m02_plano_piloto(
    incluir_vigilancia: bool = Query(True),
    incluir_estables: bool = Query(False),
    seed_offset: int = Query(0, ge=0),
    bloque: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    from fastapi.responses import StreamingResponse

    res = _generar_plano_camas_piloto(
        db,
        incluir_vigilancia=incluir_vigilancia,
        incluir_estables=incluir_estables,
        seed_offset=seed_offset,
        bloque=bloque,
    )
    rows = res.get("items", [])
    df_out = pd.DataFrame([
        {
            "Bloque": r["bloque"],
            "Nave": r["nave"],
            "Lado": r["lado"],
            "Cama": r["cama"],
            "Variedad": r["variedad"],
            "Flor": r["flor"],
            "Fecha Siembra": r["fecha_siembra"],
            "Corte Est.": r.get("fecha_corte_est", ""),
            "Plantas": r["plantas"],
            "WAPE %": r["wape_pct"] if r["wape_pct"] is not None else "N/A",
            "Nivel Foco": r["nivel"],
            "Camas Candidatas": r["camas_disponibles"],
        }
        for r in rows
    ])
    from app.core.normalizers import append_xlsx_meta_sheet, build_inv_policy, build_plan_meta
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df_out.to_excel(writer, index=False, sheet_name="Plano_Camas_Piloto")
        append_xlsx_meta_sheet(writer, build_plan_meta("m02_plano_piloto", "CH", str(res.get("semana_iso") or ""), 0), build_inv_policy(db=db))
    buf.seek(0)
    b_suf = f"_B{res['bloque_filtro']}" if res.get("bloque_filtro") else ""
    fname = f"Plano_Camas_Piloto_{res.get('semana_iso', 'S')}{b_suf}.xlsx"
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


def _ejecutar_calibracion_ml(db: Session, iteraciones: Optional[int] = None, forzar: bool = False) -> dict:
    global _M02_LAST_CAL_FINGERPRINT
    from sqlalchemy import text as sa_text
    from app.services.calibracion_service import (
        ejecutar_iteraciones_segmentadas_por_flor,
        generar_grilla_calibracion,
        inicializar_o_cargar_datalake,
    )
    from app.core.config_provider import get_config

    gob_iter = int(getattr(get_config(db).gobernanza, "iteraciones_calibracion", 2000) or 2000)
    num_iter = int(iteraciones or max(2000, gob_iter))
    df_wf = inicializar_o_cargar_datalake(db=db)
    df_target = df_wf[df_wf["Estimado_Proyectado"] > 0]
    if df_target.empty:
        df_target = df_wf

    hist_cnt = int(db.execute(sa_text("SELECT COUNT(*) FROM historico_curvas")).scalar() or 0)
    fp = (
        len(df_target),
        round(float(df_target["Real_Recepcionado"].sum()), 1),
        round(float(df_target["Estimado_Proyectado"].sum()), 1),
        hist_cnt,
    )
    if not forzar and _M02_LAST_CAL_FINGERPRINT == fp:
        return {"ok": True, "idempotente": True, "iteraciones": 0, "calibracion": cargar_parametros_calibrados(db=db)}

    df_opt_input = df_target.rename(columns={
        "Real_Recepcionado": "Tallos_Recepcionados",
        "Estimado_Proyectado": "Tallos_Estimados",
        "Semana": "Semana_Estimada",
    })
    alphas_grid, ciclos_grid = generar_grilla_calibracion(num_iter)
    # SOP-CAL-03 (A): ejecutar_iteraciones_segmentadas_por_flor ya persiste UNA sola vez con esta
    # misma sesión (db). No se vuelve a guardar aquí para no duplicar el guardado ni escribir en la BD
    # por defecto.
    res_opt = ejecutar_iteraciones_segmentadas_por_flor(
        db, df_opt_input, grid_alphas=alphas_grid, grid_ciclos=ciclos_grid
    )
    from app.core.cache_manager import invalidate_all_sop_caches
    invalidate_all_sop_caches()
    _M02_LAST_CAL_FINGERPRINT = fp
    return {"ok": True, "idempotente": False, "iteraciones": num_iter, "calibracion": cargar_parametros_calibrados(db=db)}


def _registrar_carga_y_autocalibrar(tipo: str, db: Session) -> dict:
    _M02_AUTO_CAL_PENDING[tipo] = True
    if _M02_AUTO_CAL_PENDING["piloto"] and _M02_AUTO_CAL_PENDING["recepcion"]:
        _M02_AUTO_CAL_PENDING["piloto"] = False
        _M02_AUTO_CAL_PENDING["recepcion"] = False
        try:
            cal_res = _ejecutar_calibracion_ml(db)
            return {"ejecutada": True, "iteraciones": cal_res["iteraciones"]}
        except Exception as exc:
            db.rollback()
            logger.warning("Auto-calibración ML falló: %s", exc)
            return {"ejecutada": False, "error": str(exc)}
    faltante = "recepcion" if not _M02_AUTO_CAL_PENDING["recepcion"] else "piloto"
    return {"ejecutada": False, "pendiente": faltante}


@router.post("/api/m02/recepcion/upload")
async def post_m02_recepcion_upload(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    from app.core.upload_validator import validar_y_leer_upload

    content = await validar_y_leer_upload(file, (".xls", ".xlsx"))
    buf = io.BytesIO(content)
    buf.name = file.filename or "recepcion.xls"
    try:
        from app.core.cache_manager import invalidate_all_sop_caches
        df_parsed = parsear_reporte_recepcion_xls(buf)
        res = guardar_recepcion_diaria_sqlite(df_parsed, db=db)
        invalidate_all_sop_caches()
        conciliaciones = []
        try:
            from app.services.recepcion_diaria_service import conciliar_per4_con_recepcion_diaria
            for sem in (res.get("semanas_detectadas") or []):
                conciliaciones.append(conciliar_per4_con_recepcion_diaria(str(sem), db=db))
        except Exception as exc_c:
            db.rollback()
            logger.warning("Conciliación PER4 falló tras carga de recepción: %s", exc_c)
            conciliaciones = [{"status": "warning", "mensaje": str(exc_c)}]
        try:
            from app.services.piloto_service import sincronizar_ciclos_terminados_a_historico_curvas
            sincronizar_ciclos_terminados_a_historico_curvas(db)
        except Exception as exc_pil:
            db.rollback()
            logger.warning("Sincronización semanal de ciclos piloto Terminado omitida: %s", exc_pil)
        cal_auto = _registrar_carga_y_autocalibrar("recepcion", db)
        return _clean_val({
            "ok": True,
            "archivo": file.filename,
            "resumen": res,
            "conciliacion_per4": conciliaciones,
            "calibracion_auto": cal_auto,
        })
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/api/m02/piloto/upload")
async def post_m02_piloto_upload(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    from app.core.cache_manager import invalidate_all_sop_caches
    from app.core.upload_validator import validar_y_leer_upload
    from app.services.curvas_service import integrar_lotes_camas_piloto
    from app.services.piloto_service import parsear_y_guardar_reporte_piloto

    content = await validar_y_leer_upload(file, (".xls", ".xlsx"))
    try:
        res_pil = parsear_y_guardar_reporte_piloto(content, file.filename or "piloto.xlsx", db=db)
        res_his = integrar_lotes_camas_piloto(content, db)
        invalidate_all_sop_caches()
        cal_auto = _registrar_carga_y_autocalibrar("piloto", db)
        return _clean_val({
            "ok": True,
            "archivo": file.filename,
            "mensaje": f"{res_pil.get('mensaje', '')} | {res_his.get('mensaje', '')}".strip(" |"),
            "calibracion_auto": cal_auto,
        })
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/api/m02/calibrar")
def post_m02_calibrar(payload: dict = Body(default={}), db: Session = Depends(get_db)):
    try:
        return _clean_val(_ejecutar_calibracion_ml(db, payload.get("iteraciones")))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


def _clasificar_cobertura_ibcs(cob: float) -> tuple[str, str, str]:
    """Retorna (diagnostico_label, ibcs_status, color_hex) para cobertura %."""
    from app.core.normalizers import clasificar_cobertura_ibcs_meta

    meta = clasificar_cobertura_ibcs_meta(cob)
    return meta["diagnostico"], meta["status"], meta["color_hex"]


def _obtener_m03_base(db: Session) -> dict:
    """Calcula o reutiliza desde caché TTL el forecast 52w, plan aprobado y gobernanza de M03."""
    from app.core.database import db_sede_key
    key = f"{db_sede_key(db)}:default"
    now = time.monotonic()
    with _M02_M03_CACHE_LOCK:
        hit = _M03_BASE_CACHE.get(key)
        if hit and (now - hit[0]) < _DASHBOARD_CACHE_TTL_SEC:
            return hit[1]

    df_fc = generar_forecast_3_tramos(db, horizonte_semanas=52)
    all_sems = sorted([str(c) for c in df_fc.columns if str(c).startswith("202")])
    df_plan_app = obtener_plan_aprobado_df(db=db)

    iso = date.today().isocalendar()
    sem_iso = f"S{iso[0]}{iso[1]:02d}"
    sem_w4_dt = date.today() + timedelta(weeks=4)
    iso_w4 = sem_w4_dt.isocalendar()
    sem_w4_num = f"{iso_w4[0]}{iso_w4[1]:02d}"
    sem_w4_lbl = f"S{sem_w4_num}"
    try:
        gobernanza = dict(obtener_estado_gobernanza_snapshot(sem_iso, db=db) or {})
        gobernanza["sellado"] = bool(gobernanza.get("es_sellado") or gobernanza.get("sellado"))
    except Exception as exc:
        logger.warning("No se pudo consultar gobernanza PER4 en M03: %s", exc)
        gobernanza = {"semana_corte": sem_iso, "sellado": False, "es_sellado": False}

    tallos_w4_proj = float(df_fc[sem_w4_num].sum()) if sem_w4_num in df_fc.columns else 0.0
    gobernanza["semana_objetivo"] = sem_w4_lbl
    gobernanza["tallos_per4"] = int(round(tallos_w4_proj))

    base = {
        "df_fc": df_fc,
        "all_sems": all_sems,
        "df_plan_app": df_plan_app,
        "gobernanza": gobernanza,
    }
    with _M02_M03_CACHE_LOCK:
        _M03_BASE_CACHE[key] = (time.monotonic(), base)
    return base


@router.get("/api/m03/balance")
def get_m03_balance(
    horizonte: int = Query(52, ge=4, le=52),
    sem_inicio: Optional[str] = Query(None),
    sem_fin: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    base = _obtener_m03_base(db)
    df_fc = base["df_fc"]
    all_sems = base["all_sems"]
    gobernanza = base["gobernanza"]
    if sem_inicio and sem_fin:
        s_ini = sem_inicio.replace("S", "").strip()
        s_fin = sem_fin.replace("S", "").strip()
        sems_h = [s for s in all_sems if s_ini <= s <= s_fin]
        if not sems_h:
            sems_h = _extraer_semanas_horizonte(df_fc, horizonte, sem_inicio)
    else:
        sems_h = _extraer_semanas_horizonte(df_fc, horizonte, sem_inicio)
    plan_serie = obtener_serie_plan_maestro_52w(db, sems_h)
    plan_orig_serie = obtener_serie_plan_maestro_52w(db, sems_h, preferir_plan_original=True)

    cols_ok = [c for c in sems_h if c in df_fc.columns]
    plan_map = dict(zip(sems_h, plan_serie.get("serie_plan", []))) if plan_serie else {}
    plan_orig_map = dict(zip(sems_h, plan_orig_serie.get("serie_plan", []))) if plan_orig_serie else {}
    tramos_meta = getattr(df_fc, "attrs", {}).get("tramos", {})
    sems_t1 = set(str(s) for s in tramos_meta.get("sems_t1", []))
    sems_t2 = set(str(s) for s in tramos_meta.get("sems_t2", []))
    if not sems_t1 and not sems_t2:
        sems_t1 = set(cols_ok[:10])
        sems_t2 = set(cols_ok[10:14])
    col_flor_m03 = next((c for c in ["Flor", "Tipo_Flor", "Tipo", "tipo_flor"] if c in df_fc.columns), None)
    by_flor_cols: dict[str, dict[str, float]] = {}
    if col_flor_m03 and cols_ok:
        df_tmp_f = df_fc[[col_flor_m03] + cols_ok].copy()
        df_tmp_f["_flor_norm"] = df_tmp_f[col_flor_m03].astype(str).str.strip().str.lower()
        by_flor_cols = df_tmp_f.groupby("_flor_norm")[cols_ok].sum().to_dict()
    serie_semanal = []
    for sem in cols_ok:
        oferta_tot = float(df_fc[sem].sum())
        if col_flor_m03:
            by_f = by_flor_cols.get(sem, {})
            of_daisy = float(by_f.get("daisy", 0.0))
            of_cushion = float(by_f.get("cushion", 0.0))
            of_novelty = float(by_f.get("novelty", 0.0))
        else:
            of_daisy = of_cushion = of_novelty = 0.0
        if sem in sems_t1:
            t1, t2, t3 = oferta_tot, 0.0, 0.0
        elif sem in sems_t2:
            t1, t2, t3 = 0.0, oferta_tot, 0.0
        else:
            t1, t2, t3 = 0.0, 0.0, oferta_tot
        plan_v = float(plan_map.get(sem, 0.0))
        plan_orig_v = float(plan_orig_map.get(sem, 0.0))
        brecha_v = oferta_tot - plan_v
        cob_v = (oferta_tot * 100.0 / plan_v) if plan_v > 0 else 100.0
        from app.core.normalizers import clasificar_cobertura_ibcs_meta
        meta_ibcs = clasificar_cobertura_ibcs_meta(cob_v)
        serie_semanal.append({
            "semana": f"S{sem}",
            "semana_num": sem,
            "tramo_1_campo": round(t1, 0),
            "tramo_2_pedidos": round(t2, 0),
            "tramo_3_plan": round(t3, 0),
            "oferta_daisy": round(of_daisy, 0),
            "oferta_cushion": round(of_cushion, 0),
            "oferta_novelty": round(of_novelty, 0),
            "oferta_total": round(oferta_tot, 0),
            "plan_maestro": round(plan_v, 0),
            "plan_original": round(plan_orig_v, 0),
            "brecha": round(brecha_v, 0),
            "cobertura_pct": round(cob_v, 1),
            "color_ibcs": meta_ibcs["color_hex"],
            "semantic_role": meta_ibcs["semantic_role"],
            "ibcs_tier": meta_ibcs["ibcs_tier"],
        })

    try:
        from app.services.ml_forecast_service import obtener_bandas_conformal_balance
        from app.core.database import get_active_sede_id
        bandas_conf = obtener_bandas_conformal_balance(
            db, cols_ok, [float(x["oferta_total"]) for x in serie_semanal],
            sede_id=get_active_sede_id(),
        )
        for item_s, (p10_v, p90_v) in zip(serie_semanal, bandas_conf):
            item_s["oferta_p10"] = p10_v
            item_s["oferta_p90"] = p90_v
    except Exception:
        for item_s in serie_semanal:
            item_s["oferta_p10"] = item_s["oferta_total"]
            item_s["oferta_p90"] = item_s["oferta_total"]

    total_oferta = sum(x["oferta_total"] for x in serie_semanal)
    total_plan = float(plan_serie.get("total_plan", 0.0))

    meta_cols = [c for c in ["Flor", "Color", "Variedad"] if c in df_fc.columns]
    df_mat_var = df_fc[meta_cols + cols_ok].copy() if cols_ok else df_fc[meta_cols].copy()
    for c in cols_ok:
        df_mat_var[c] = pd.to_numeric(df_mat_var[c], errors="coerce").fillna(0).round(0).astype(int)
    df_mat_var["Total"] = df_mat_var[cols_ok].sum(axis=1) if cols_ok else 0

    from app.core.config_provider import get_config
    from app.core.normalizers import build_goal_line, build_inv_policy, build_plan_header

    cfg = get_config(db)
    umb_cob = round(float(cfg.get_umbral_cumplimiento_pct() or 95.0), 1)
    techo_sobrecupo = round(100.0 + max(0.0, float(cfg.get_tolerancia_sobrecupo_pct() or 0.0)), 1)
    goal_lines = [
        build_goal_line("cobertura_min_optima", "Piso Cobertura Óptima", umb_cob, "%", "min", "cobertura"),
        build_goal_line("cobertura_objetivo", "Meta Equilibrio (100%)", 100.0, "%", "base", "cobertura"),
        build_goal_line("cobertura_techo_sobrecupo", "Techo Sobrecupo", techo_sobrecupo, "%", "cap", "cobertura"),
        build_goal_line("brecha_cero", "Punto de Equilibrio", 0.0, "tallos", "base", "brecha_semanal"),
    ]
    inv_pol = build_inv_policy(db=db)
    plan_header = build_plan_header(
        module="balance",
        db=db,
        sede_id="CH",
        semana_corte=str(gobernanza.get("semana_corte") or (f"S{cols_ok[0]}" if cols_ok else "")),
        horizonte_semanas=len(cols_ok),
        goal_lines=goal_lines,
        inv_policy=inv_pol,
    )

    return _clean_val({
        "horizonte": len(cols_ok),
        "semanas": [f"S{s}" for s in cols_ok],
        "semanas_disponibles": [s for s in all_sems if s >= (cols_ok[0] if cols_ok else "")],
        "kpis": {
            "oferta_cosecha": round(total_oferta, 0),
            "plan_maestro": round(total_plan, 0),
            "diferencia_neta": round(total_oferta - total_plan, 0),
            "cobertura_pct": round((total_oferta * 100.0 / total_plan) if total_plan > 0 else 100.0, 1),
        },
        "gobernanza": gobernanza,
        "capacidad_finita": getattr(df_fc, "attrs", {}).get("capacidad_finita") or {},
        "serie_semanal": serie_semanal,
        "matriz_variedades": df_mat_var,
        "goal_lines": goal_lines,
        "inv_policy": inv_pol,
        "meta": plan_header["meta"],
        "vocabulary": plan_header["vocabulary"],
        "plan_header": plan_header,
    })


@router.get("/api/m03/brechas")
def get_m03_brechas(
    horizonte: int = Query(14, ge=4, le=52),
    sem_inicio: Optional[str] = Query(None),
    sem_fin: Optional[str] = Query(None),
    semana: Optional[str] = Query(None),
    flor: Optional[str] = Query(None),
    color: Optional[str] = Query(None),
    granularidad: str = Query("flor"),
    db: Session = Depends(get_db),
):
    base = _obtener_m03_base(db)
    df_fc = base["df_fc"]
    all_sems = base["all_sems"]
    df_plan_app = base["df_plan_app"]
    if sem_inicio and sem_fin:
        s_ini, s_fin = sem_inicio.replace("S", "").strip(), sem_fin.replace("S", "").strip()
        sems_h = [s for s in all_sems if s_ini <= s <= s_fin] or _extraer_semanas_horizonte(df_fc, horizonte, sem_inicio)
    else:
        sems_h = _extraer_semanas_horizonte(df_fc, horizonte, sem_inicio)
    cols_ok = [c for c in sems_h if c in df_fc.columns]

    from app.core.normalizers import normalizar_color
    sems_eval = [semana.replace("S", "").strip()] if (semana and semana != "Consolidado" and semana.replace("S", "").strip() in cols_ok) else cols_ok
    meta_cols = [c for c in ["Flor", "Color", "Variedad"] if c in df_fc.columns]
    if "Color" in df_fc.columns and not df_fc.empty:
        df_fc = df_fc.copy()
        df_fc["Color"] = df_fc["Color"].map(normalizar_color)
    df_fc_sku = df_fc.groupby(meta_cols)[sems_eval].sum().sum(axis=1).reset_index(name="Oferta") if sems_eval else pd.DataFrame(columns=meta_cols + ["Oferta"])

    if not df_plan_app.empty and "Variedad" in df_plan_app.columns:
        col_cap = "Tallos a Producir (Capacidad)" if "Tallos a Producir (Capacidad)" in df_plan_app.columns else "Tallos Pedidos (Plan)"
        df_pf = df_plan_app[df_plan_app["Semana"].astype(str).isin(set(sems_eval))].copy()
        if "Color" in df_pf.columns and not df_pf.empty:
            df_pf["Color"] = df_pf["Color"].map(normalizar_color)
        if col_cap == "Tallos a Producir (Capacidad)" and "Tallos Pedidos (Plan)" in df_pf.columns and not df_pf.empty:
            from app.core.config_provider import get_config
            factor_max = 1.0 + max(0.0, float(get_config(db).get_tolerancia_sobrecupo_pct())) / 100.0
            df_pf[col_cap] = pd.to_numeric(df_pf[col_cap], errors="coerce").fillna(0.0)
            df_pf["Tallos Pedidos (Plan)"] = pd.to_numeric(df_pf["Tallos Pedidos (Plan)"], errors="coerce").fillna(0.0)
            for sem_k, idx_w in df_pf.groupby("Semana").groups.items():
                tot_orig_w = float(df_pf.loc[idx_w, "Tallos Pedidos (Plan)"].sum())
                tot_cap_w = float(df_pf.loc[idx_w, col_cap].sum())
                if tot_orig_w > 0 and tot_cap_w > tot_orig_w * factor_max:
                    df_pf.loc[idx_w, col_cap] = df_pf.loc[idx_w, col_cap] * ((tot_orig_w * factor_max) / tot_cap_w)
        df_plan_sku = df_pf.groupby(["Flor", "Color", "Variedad"])[col_cap].sum().reset_index(name="Plan")
    else:
        df_plan_sku = pd.DataFrame(columns=["Flor", "Color", "Variedad", "Plan"])

    df_gap = pd.merge(df_fc_sku, df_plan_sku, on=["Flor", "Color", "Variedad"], how="outer").fillna(0.0)
    df_gap = df_gap[(df_gap["Oferta"] > 0) | (df_gap["Plan"] > 0)].copy()
    flores_disp = sorted(list(df_gap["Flor"].dropna().astype(str).unique()))
    if flor and flor != "Todas":
        df_gap = df_gap[df_gap["Flor"] == flor]
    colores_disp = sorted(list(df_gap["Color"].dropna().astype(str).unique()))
    if color and color != "Todos":
        df_gap = df_gap[df_gap["Color"] == normalizar_color(color)]
    if granularidad == "flor":
        df_out = df_gap.groupby("Flor")[["Oferta", "Plan"]].sum().reset_index()
    elif granularidad == "flor_color":
        df_out = df_gap.groupby(["Flor", "Color"])[["Oferta", "Plan"]].sum().reset_index()
    else:
        df_out = df_gap.groupby(["Flor", "Color", "Variedad"])[["Oferta", "Plan"]].sum().reset_index()

    rows = []
    cnt_def = cnt_aj = cnt_meta = cnt_sup = 0
    tot_of = tot_pl = 0.0
    for _, r in df_out.iterrows():
        of_v = round(float(r["Oferta"]), 0)
        pl_v = round(float(r["Plan"]), 0)
        tot_of += of_v
        tot_pl += pl_v
        dif_v = of_v - pl_v
        cob = round((of_v * 100.0 / pl_v), 1) if pl_v > 0 else 100.0
        from app.core.normalizers import clasificar_cobertura_ibcs_meta
        meta_row = clasificar_cobertura_ibcs_meta(cob)
        if cob < 90.0:
            cnt_def += 1
        elif cob < 95.0:
            cnt_aj += 1
        elif cob <= 110.0:
            cnt_meta += 1
        else:
            cnt_sup += 1
        rows.append({
            "Flor": r.get("Flor", ""),
            "Color": r.get("Color", "-"),
            "Variedad": r.get("Variedad", "-"),
            "Oferta": of_v,
            "Plan": pl_v,
            "Diferencia": dif_v,
            "Cobertura_Pct": cob,
            "Diagnostico": meta_row["diagnostico"],
            "status": meta_row["status"],
            "semantic_role": meta_row["semantic_role"],
            "ibcs_tier": meta_row["ibcs_tier"],
        })
    rows.sort(key=lambda x: x["Diferencia"])
    from app.core.normalizers import build_plan_header, clasificar_cobertura_ibcs_meta
    tot_cob = round((tot_of * 100.0 / tot_pl), 1) if tot_pl > 0 else 100.0
    tot_meta = clasificar_cobertura_ibcs_meta(tot_cob)
    plan_header = build_plan_header(
        module="brechas",
        db=db,
        sede_id="CH",
        semana_corte=str((base.get("gobernanza") or {}).get("semana_corte") or (f"S{cols_ok[0]}" if cols_ok else "")),
        horizonte_semanas=len(cols_ok),
    )
    return _clean_val({
        "kpis": {
            "deficit": cnt_def,
            "ajustado": cnt_aj,
            "en_meta": cnt_meta,
            "superavit": cnt_sup,
            "total": len(rows),
        },
        "totales": {
            "oferta": round(tot_of, 0),
            "plan": round(tot_pl, 0),
            "diferencia": round(tot_of - tot_pl, 0),
            "cobertura_pct": tot_cob,
            "diagnostico": tot_meta["diagnostico"],
            "status": tot_meta["status"],
            "semantic_role": tot_meta["semantic_role"],
            "ibcs_tier": tot_meta["ibcs_tier"],
        },
        "flores": flores_disp,
        "colores": colores_disp,
        "rows": rows,
        "meta": plan_header["meta"],
        "vocabulary": plan_header["vocabulary"],
        "plan_header": plan_header,
    })


@router.post("/api/m03/plantillas/procesar")
async def post_m03_plantillas_procesar(
    files: list[UploadFile] = File(...),
    formato: str = Query("zip"),
    db: Session = Depends(get_db),
):
    import zipfile
    from app.services.database_sync_service import obtener_plan_aprobado_df
    from app.services.export_plataforma_service import procesar_plantillas_plataforma

    df_fc = generar_forecast_3_tramos(db, horizonte_semanas=52)
    df_plan = None
    try:
        df_p_raw = obtener_plan_aprobado_df(db=db)
        if not df_p_raw.empty:
            col_t = "Tallos a Producir (Capacidad)" if "Tallos a Producir (Capacidad)" in df_p_raw.columns else "Tallos Pedidos (Plan)"
            df_p_raw["Semana"] = df_p_raw["Semana"].apply(lambda v: str(int(float(v))) if pd.notna(v) and str(v).replace(".", "", 1).isdigit() else str(v).strip())
            df_plan = df_p_raw.pivot_table(index="Variedad", columns="Semana", values=col_t, aggfunc="sum", fill_value=0)
            df_plan.index = df_plan.index.astype(str).str.strip().str.lower()
    except Exception:
        df_plan = None

    from app.core.upload_validator import validar_y_leer_upload
    templates_dict = {}
    for f in files:
        templates_dict[f.filename or "plantilla.xlsx"] = await validar_y_leer_upload(f, (".xlsx", ".xls"))

    resultados = procesar_plantillas_plataforma(templates_dict, df_fc, df_plan)
    if not resultados:
        raise HTTPException(status_code=400, detail="No se pudieron procesar las plantillas enviadas.")

    # Congelación automática PER4 al generar archivos de carga a Webflowers (con la proyección exacta de hoy)
    iso_hoy = date.today().isocalendar()
    sem_iso_per4 = f"S{iso_hoy[0]}{iso_hoy[1]:02d}"
    iso_w4 = (date.today() + timedelta(weeks=4)).isocalendar()
    sem_w4_col = f"{iso_w4[0]}{iso_w4[1]:02d}"
    sem_w4_lbl = f"S{sem_w4_col}"
    per4_congelado = False
    try:
        from sqlalchemy import text as _sqlt_p4
        from app.repositories.snapshots_repository import SnapshotsRepository
        if SnapshotsRepository.obtener_estado_snapshot(db, sem_iso_per4) == "SELLADO_SABADO":
            logger.info("Snapshot PER4 %s ya está SELLADO_SABADO; se omite sobrescritura.", sem_iso_per4)
        elif sem_w4_col in df_fc.columns and "Variedad" in df_fc.columns:
            batch_p4 = [
                {
                    "semana_corte": sem_iso_per4,
                    "semana_objetivo": sem_w4_lbl,
                    "variedad": str(r["Variedad"]).strip(),
                    "tallos_proyectados": int(round(float(r[sem_w4_col] or 0))),
                    "origen": "M03_WF_EXPORT",
                }
                for _, r in df_fc[["Variedad", sem_w4_col]].iterrows()
                if str(r["Variedad"]).strip()
            ]
            if batch_p4:
                db.execute(_sqlt_p4("""
                    INSERT INTO snapshots_proyeccion_per4
                    (semana_corte, semana_objetivo, variedad, tallos_proyectados, origen, estado_cierre, fecha_snapshot, ultima_actualizacion)
                    VALUES (:semana_corte, :semana_objetivo, :variedad, :tallos_proyectados, :origen, 'SELLADO_SABADO', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
                    ON CONFLICT(semana_corte, semana_objetivo, variedad) DO UPDATE SET
                        tallos_proyectados = excluded.tallos_proyectados,
                        origen = excluded.origen,
                        estado_cierre = 'SELLADO_SABADO',
                        ultima_actualizacion = CURRENT_TIMESTAMP
                    WHERE COALESCE(snapshots_proyeccion_per4.estado_cierre, '') != 'SELLADO_SABADO'
                """), batch_p4)
                db.commit()
                per4_congelado = True
    except Exception as exc_per4:
        db.rollback()
        logger.warning("No se pudo congelar PER4 %s: %s", sem_iso_per4, exc_per4)

    if formato == "json":
        import base64
        return {
            "ok": True,
            "per4_congelado": per4_congelado,
            "per4_semana": sem_iso_per4,
            "files": [
                {
                    "filename": os.path.basename(fname),
                    "content_b64": base64.b64encode(data_bytes).decode("ascii"),
                }
                for fname, data_bytes in resultados.items()
            ],
        }

    if len(resultados) == 1:
        fname, data_bytes = next(iter(resultados.items()))
        return Response(
            content=data_bytes,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{os.path.basename(fname)}"'},
        )

    zbuf = io.BytesIO()
    with zipfile.ZipFile(zbuf, "w", zipfile.ZIP_DEFLATED) as zf:
        for fname, data_bytes in resultados.items():
            zf.writestr(f"Llena_{fname}", data_bytes)
    return Response(
        content=zbuf.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": "attachment; filename=Plantillas_SOP_Llenas.zip"},
    )


@router.get("/api/m03/what-if/opciones")
@router.get("/api/simulador/whatif/opciones")
def get_m03_whatif_opciones(db: Session = Depends(get_db)):
    """Retorna especies activas, regla 2 vs 3 tramos, variedades, temporadas y bloques de la sede."""
    from app.services.whatif_service import obtener_opciones_whatif
    return _clean_val(obtener_opciones_whatif(db))


@router.get("/api/m03/what-if/siembras-activas")
@router.get("/api/simulador/whatif/siembras-activas")
def get_m03_whatif_siembras_activas(
    bloque: Optional[str] = Query(None),
    semana_siembra: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    """Lista camas activas reales por bloque y semana de siembra en la sede activa."""
    from app.services.whatif_service import obtener_siembras_activas_whatif
    return _clean_val({"siembras": obtener_siembras_activas_whatif(db, bloque=bloque, semana_siembra=semana_siembra)})


@router.post("/api/m03/what-if/simular")
@router.post("/api/simulador/whatif")
def post_m03_whatif_simular(payload: dict = Body(default={}), db: Session = Depends(get_db)):
    """Simula escenarios What-If en memoria (Clima/Demanda, Contingencia MVA, Arranque/Fito, No Siembra Tramo 2)."""
    from app.services.whatif_service import ejecutar_simulacion_whatif

    try:
        return _clean_val(ejecutar_simulacion_whatif(
            db,
            tipo_escenario=str(payload.get("tipo_escenario") or "clima_capacidad"),
            horizonte=int(payload.get("horizonte") or 24),
            delta_temp_c=float(payload.get("delta_temp_c") or 0.0),
            variacion_demanda_pct=float(payload.get("variacion_demanda_pct") or 0.0),
            ajuste_camas_pct=float(payload.get("ajuste_camas_pct") or 0.0),
            mix_flor_deltas=payload.get("mix_flor_deltas") or {},
            temporada=str(payload.get("temporada") or "EVERYDAY"),
            grupo_color=str(payload.get("grupo_color") or ""),
            variedad_saliente=str(payload.get("variedad_saliente") or ""),
            variedad_entrante=str(payload.get("variedad_entrante") or ""),
            pct_reemplazo=float(payload.get("pct_reemplazo") if payload.get("pct_reemplazo") is not None else 100.0),
            bloque=str(payload.get("bloque") or ""),
            variedad=str(payload.get("variedad") or ""),
            semana_siembra=str(payload.get("semana_siembra") or ""),
            camas_arranque=float(payload.get("camas_arranque") or 0.0),
            semana_arranque=str(payload.get("semana_arranque") or ""),
            semana_resiembra=str(payload.get("semana_resiembra") or ""),
            variedad_resiembra=str(payload.get("variedad_resiembra") or ""),
            siembra_ids=payload.get("siembra_ids") or None,
            semana_pedido=str(payload.get("semana_pedido") or ""),
            semana_pedido_hasta=str(payload.get("semana_pedido_hasta") or ""),
            camas_descarte=float(payload.get("camas_descarte") or 0.0),
            esquejes_descarte=int(payload.get("esquejes_descarte") or 0),
        ))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/api/m03/per-auditoria")
def get_m03_per_auditoria(limite: int = Query(24, ge=4, le=52), db: Session = Depends(get_db)):
    """Retorna auditoría semanal PER 4 / PER 1 y cumplimiento de Banda 95-110%."""
    from app.services.whatif_service import obtener_auditoria_per_banda

    return _clean_val(obtener_auditoria_per_banda(db, limite=limite))


@router.get("/api/m03/per-auditoria/export")
def get_m03_per_auditoria_export(limite: int = Query(24, ge=4, le=52), db: Session = Depends(get_db)):
    """Exporta a .xlsx la auditoría semanal PER 4 / PER 1 y Banda 95-110%."""
    from app.services.whatif_service import exportar_per_auditoria_excel

    xlsx_bytes = exportar_per_auditoria_excel(db, limite=limite)
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=Auditoria_PER4_PER1.xlsx"},
    )




