"""
Capa delgada REST API (FastAPI) para el frontend Angular INGOR Planning S&OP.
REGLA INVIOLABLE: 0 logica de negocio duplicada, 0 SQL directo.
Cada endpoint delega 100% a app/services/* y serializa los resultados a JSON.
"""
from datetime import date, datetime, timedelta
import io
import json
import logging
import math
import os
import random
from typing import Any, Optional

logger = logging.getLogger("ingor.api")

from contextvars import ContextVar
from fastapi import Body, Depends, FastAPI, File, HTTPException, Query, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.models import EjecucionEnraizamiento, EstadoSiembra, Siembra, Usuario, Variedad
from app.services.alertas_service import obtener_alertas_sop
from app.services.auditoria_service import obtener_historial_auditoria
from app.services.balance_service import (
    obtener_resumen_temporadas_plan_maestro,
    obtener_serie_plan_maestro_52w,
)
from app.services.calibracion_service import cargar_parametros_calibrados
from app.services.clima_service import obtener_metricas_semana_actual_clima, obtener_clima_semanal_sede
from app.services.dashboard_service import (
    obtener_matriz_cobertura_y_brecha_ssot,
    obtener_ocupacion_fisica_actual,
    obtener_plan_maestro_unificado_52w,
    obtener_signos_vitales_plataforma,
)
from app.services.database_sync_service import (
    obtener_pedidos_consolidados_df,
    obtener_plan_aprobado_detallado_df,
    obtener_plan_aprobado_df,
)
from app.services.fenologia_service import obtener_pulso_termico_lotes
from app.services.forecast_service import isocalendar_to_string
from app.services.mva_service import generar_forecast_3_tramos
from app.services.ocupacion_service import (
    actualizar_cama_maestro,
    calcular_ocupacion_semanal_52w,
    guardar_config_capacidad,
    marcar_nave_baja_maestro,
    obtener_config_capacidad,
    obtener_estado_ocupacion_actual,
    obtener_maestro_camas_df,
    obtener_resumen_maestro_camas,
)
from app.services.recepcion_diaria_service import (
    guardar_recepcion_diaria_sqlite,
    importar_siembras_historicas_excel,
    obtener_estado_gobernanza_snapshot,
    obtener_metricas_recepcion_diaria,
    obtener_perfil_biologico_corte,
    parsear_reporte_recepcion_xls,
    registrar_snapshot_per4,
)
from app.services.variedad_service import procesar_archivos_variedades

app = FastAPI(
    title="INGOR Planning S&OP API (Thin Layer)",
    description="Capa REST delegada 100% a app/services/ sin alterar logica Fase 4.0.",
    version="4.0.0",
)

app.add_middleware(GZipMiddleware, minimum_size=1000)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:4200", "http://127.0.0.1:4200"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def _warmup_forecast_cache():
    import threading

    def _run():
        try:
            from app.core.database import SessionLocal
            with SessionLocal() as db:
                generar_forecast_3_tramos(db, horizonte_semanas=52)
            logger.info("[WARMUP] Forecast 3 tramos precalentado en memoria.")
        except Exception as exc:
            logger.warning("[WARMUP] No se pudo precalentar forecast: %s", exc)

    threading.Thread(target=_run, daemon=True).start()

_CURRENT_ACTOR: ContextVar[dict] = ContextVar(
    "current_actor",
    default={"username": "admin", "nombre": "Administrador S&OP", "rol": "Administrador"},
)


def _current_actor() -> tuple[str, str, str]:
    u = _CURRENT_ACTOR.get()
    return (
        str(u.get("username") or "admin"),
        str(u.get("nombre") or "Administrador S&OP"),
        str(u.get("rol") or "Administrador"),
    )


@app.middleware("http")
async def auth_rbac_middleware(request: Request, call_next):
    path = request.url.path
    if request.method == "OPTIONS" or not path.startswith("/api") or path in ("/api/health", "/api/auth/login", "/api/brand") or (request.method == "GET" and path == "/api/parametrizacion/logo"):
        return await call_next(request)

    from app.core.auth import decode_access_token
    auth_hdr = request.headers.get("Authorization", "")
    token = auth_hdr[7:].strip() if auth_hdr.startswith("Bearer ") else (request.query_params.get("token") or "")
    claims = decode_access_token(token)
    if not claims:
        return JSONResponse(status_code=401, content={"detail": "Sesión no autenticada o expirada"})

    rol = str(claims.get("rol") or "")
    rol_low = rol.lower().strip()
    is_super_admin = rol_low in ("super admin", "superadmin", "super administrador")
    is_admin = is_super_admin or rol_low in ("admin", "administrador", "administrator", "root")
    if (path.startswith("/api/usuarios") or path.startswith("/api/parametrizacion/usuarios") or path == "/api/parametrizacion/backup") and not is_admin:
        return JSONResponse(status_code=403, content={"detail": "Acceso restringido a rol Administrador"})
    if path == "/api/parametrizacion/sedes" and not is_super_admin:
        return JSONResponse(status_code=403, content={"detail": "Solo Super Admin puede crear/administrar fincas globales"})

    tok_ctx = _CURRENT_ACTOR.set({"username": claims.get("sub"), "nombre": claims.get("nombre"), "rol": rol})
    try:
        return await call_next(request)
    finally:
        _CURRENT_ACTOR.reset(tok_ctx)


@app.post("/api/auth/login")
def post_auth_login(payload: dict = Body(...), db: Session = Depends(get_db)):
    from app.core.auth import create_access_token, get_allowed_modules, inicializar_usuarios_base, validar_credenciales
    from app.services.auditoria_service import registrar_evento_auditoria

    inicializar_usuarios_base(db)
    username = str(payload.get("username") or "").strip().lower()
    password = str(payload.get("password") or "").strip()
    ok, msg, user_obj = validar_credenciales(db, username, password)
    if not ok or user_obj is None:
        raise HTTPException(status_code=401, detail=msg)

    modulos = get_allowed_modules(user_obj.rol, db=db)
    user_info = {
        "id": user_obj.id,
        "username": user_obj.username,
        "nombre": user_obj.nombre_completo or user_obj.username,
        "rol": user_obj.rol,
        "sede_codigo": str(getattr(user_obj, "sede_codigo", "ALL") or "ALL"),
        "modulos": modulos,
    }
    token = create_access_token(user_info)
    try:
        user_obj.ultimo_login = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        db.commit()
        registrar_evento_auditoria(db, user_info["username"], user_info["nombre"], user_info["rol"], "Inicio de Sesión V2", origen="Angular V2")
    except Exception:
        pass
    return {"access_token": token, "token_type": "bearer", "user": user_info}


@app.get("/api/auth/me")
def get_auth_me(db: Session = Depends(get_db)):
    from app.core.auth import get_allowed_modules
    u = _CURRENT_ACTOR.get()
    return {
        "username": u.get("username"),
        "nombre": u.get("nombre"),
        "rol": u.get("rol"),
        "modulos": get_allowed_modules(str(u.get("rol") or ""), db=db),
    }


@app.post("/api/auth/logout")
def post_auth_logout(db: Session = Depends(get_db)):
    from app.services.auditoria_service import registrar_evento_auditoria
    un, nom, rol = _current_actor()
    try:
        registrar_evento_auditoria(db, un, nom, rol, "Cierre de Sesión V2", estado_token="Sesión Cerrada", origen="Angular V2")
    except Exception:
        pass
    return {"ok": True}


def _clean_val(v: Any) -> Any:
    if v is None:
        return None
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.floating, float)):
        if math.isnan(float(v)) or math.isinf(float(v)):
            return 0.0
        return float(v)
    if isinstance(v, (np.bool_, bool)):
        return bool(v)
    if isinstance(v, (date, datetime, pd.Timestamp)):
        return v.isoformat()
    if isinstance(v, pd.Series):
        return [_clean_val(x) for x in v.tolist()]
    if isinstance(v, pd.DataFrame):
        return [_clean_dict(row) for row in v.to_dict(orient="records")]
    if isinstance(v, dict):
        return _clean_dict(v)
    if isinstance(v, (list, tuple)):
        return [_clean_val(x) for x in v]
    return v


def _clean_dict(d: dict) -> dict:
    return {str(k): _clean_val(v) for k, v in d.items()}


def _semana_actual_num() -> str:
    iso = date.today().isocalendar()
    return f"{iso[0]}{iso[1]:02d}"


def _aplicar_capacidad_operativa(ocupacion_fisica: dict, db: Session, resumen_maestro: Optional[dict] = None) -> dict:
    if not isinstance(ocupacion_fisica, dict):
        return ocupacion_fisica
    if int(_semana_actual_num()) >= 202648:
        res = resumen_maestro or obtener_resumen_maestro_camas(db=db, semana_corte="S202648")
        cap_op = float(res.get("post_transicion") or 0)
        if cap_op > 0:
            camas_occ = float(ocupacion_fisica.get("camas_fisicas_ocupadas") or 0)
            ocupacion_fisica = dict(ocupacion_fisica)
            ocupacion_fisica["capacidad_nominal_camas"] = ocupacion_fisica.get("capacidad_camas", cap_op)
            ocupacion_fisica["capacidad_camas"] = cap_op
            ocupacion_fisica["ocupacion_pct"] = round((camas_occ / cap_op) * 100.0, 1)
    return ocupacion_fisica


def _extraer_semanas_horizonte(df_fc: pd.DataFrame, horizonte: int, sem_inicio: Optional[str] = None) -> list[str]:
    sems_cols = sorted([str(c) for c in df_fc.columns if str(c).isdigit() and len(str(c)) == 6])
    inicio = sem_inicio if sem_inicio and len(sem_inicio) == 6 else _semana_actual_num()
    sems_h = [s for s in sems_cols if s >= inicio][:horizonte]
    if not sems_h:
        sems_h = sems_cols[:horizonte]
    return sems_h


def _enriquecer_clima_semana_actual(clima: dict, sede_id: str, db: Session) -> dict:
    """Prioriza la semana ISO actual en el resumen climático cuando existe en BD."""
    try:
        df_cl = obtener_clima_semanal_sede(sede_id=sede_id, db=db)
        if isinstance(df_cl, pd.DataFrame) and not df_cl.empty:
            sem_act = _semana_actual_num()
            idx_vals = [str(x).replace("S", "") for x in df_cl.index]
            if sem_act in idx_vals:
                row_cl = df_cl.iloc[idx_vals.index(sem_act)]
                clima["semana_iso"] = f"S{sem_act}"
            else:
                row_cl = df_cl.iloc[-1]
                last_idx = str(df_cl.index[-1])
                clima["semana_iso"] = last_idx if last_idx.startswith("S") else f"S{last_idx}"
            t_med = float(row_cl.get("temp_media_semanal", 15.0))
            amp = float(row_cl.get("amplitud_termica", clima.get("amplitud_termica", 14.0)))
            if "gdd_semanal" in row_cl:
                clima["gdd_semanal"] = round(float(row_cl["gdd_semanal"]), 1)
            if "radiacion_prom_mj" in row_cl:
                clima["radiacion_prom_mj"] = round(float(row_cl["radiacion_prom_mj"]), 1)
            if "lluvia_semanal_mm" in row_cl:
                clima["lluvia_semanal_mm"] = round(float(row_cl["lluvia_semanal_mm"]), 1)
            if "humedad_prom_pct" in row_cl:
                clima["humedad_prom_pct"] = round(float(row_cl["humedad_prom_pct"]), 1)
            clima["temp_max_c"] = round(t_med + amp / 2.0, 1)
            clima["temp_min_c"] = round(t_med - amp / 2.0, 1)
    except Exception:
        pass
    return clima


@app.get("/api/health")
def health():
    return {"status": "ok", "fase": "4.0", "logica_intacta": True}


@app.get("/api/m01/dashboard")
def get_m01_dashboard(
    horizonte: int = Query(52, ge=4, le=52),
    sede_id: str = Query("CH"),
    db: Session = Depends(get_db),
):
    ocupacion = _aplicar_capacidad_operativa(obtener_ocupacion_fisica_actual(db=db), db=db)
    clima = obtener_metricas_semana_actual_clima(sede_id=sede_id, db=db)

    df_fc = generar_forecast_3_tramos(db, horizonte_semanas=max(horizonte, 52))
    sems_h = _extraer_semanas_horizonte(df_fc, horizonte)

    df_plan_raw = obtener_plan_aprobado_df(db)
    plan_unif = obtener_plan_maestro_unificado_52w(db, sems_h, df_plan=df_plan_raw)

    # Mix por tipo de flor en el horizonte (Oferta vs Plan Maestro)
    mix_flores = []
    cobertura_4w = []
    col_flor = next((c for c in ["Flor", "Tipo_Flor", "Tipo", "tipo_flor"] if c in df_fc.columns), None)
    cols_ok = [c for c in sems_h if c in df_fc.columns]

    plan_by_flor: dict[str, float] = {}
    plan_4w_by_flor: dict[str, float] = {}
    if isinstance(df_plan_raw, pd.DataFrame) and not df_plan_raw.empty:
        col_pf = next((c for c in ["Flor", "flor", "Tipo_Flor"] if c in df_plan_raw.columns), None)
        col_sem = next((c for c in ["Semana_str", "Semana", "semana"] if c in df_plan_raw.columns), None)
        col_val = next((c for c in ["Tallos a Producir (Capacidad)", "Tallos Pedidos (Plan)", "Tallos_Plan", "Tallos"] if c in df_plan_raw.columns), None)
        if col_pf and col_sem and col_val:
            df_p = df_plan_raw.copy()
            df_p["_sem"] = df_p[col_sem].astype(str).str.replace("S", "", regex=False).str.strip()
            df_p["_flor_norm"] = df_p[col_pf].astype(str).str.strip().str.lower()
            plan_by_flor = df_p[df_p["_sem"].isin(cols_ok)].groupby("_flor_norm")[col_val].sum().to_dict()
            plan_4w_by_flor = df_p[df_p["_sem"].isin(cols_ok[:4])].groupby("_flor_norm")[col_val].sum().to_dict()

    if not df_fc.empty and col_flor and cols_ok:
        grp = df_fc.groupby(col_flor)[cols_ok].sum().sum(axis=1)
        total_mix = float(grp.sum()) or 1.0
        for flor, val in grp.sort_values(ascending=False).items():
            f_name = str(flor).strip()
            f_key = f_name.lower()
            of_val = float(val)
            pl_val = float(plan_by_flor.get(f_key, 0.0))
            cumpl = (of_val * 100.0 / pl_val) if pl_val > 0 else 100.0
            mix_flores.append({
                "tipo_flor": f_name,
                "tallos": round(of_val, 0),
                "plan_tallos": round(pl_val, 0),
                "participacion_pct": round(of_val * 100.0 / total_mix, 1),
                "cumplimiento_pct": round(cumpl, 0),
            })

        # Cobertura corto plazo W+1 a W+4 por flor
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

    # Serie semanal sincronizada (3 tramos oficiales desde df_fc.attrs['tramos'] + plan + brecha)
    serie_semanal = []
    tramos_meta = getattr(df_fc, "attrs", {}).get("tramos", {})
    sems_t1 = set(str(s) for s in tramos_meta.get("sems_t1", []))
    sems_t2 = set(str(s) for s in tramos_meta.get("sems_t2", []))
    sems_t3 = set(str(s) for s in tramos_meta.get("sems_t3", []))
    if not sems_t1 and not sems_t2 and not sems_t3:
        sems_t1 = set(cols_ok[:10])
        sems_t2 = set(cols_ok[10:14])
        sems_t3 = set(cols_ok[14:])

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
        serie_semanal.append({
            "semana": f"S{sem}",
            "semana_num": sem,
            "tramo_1_campo": round(t1, 0),
            "tramo_2_pedidos": round(t2, 0),
            "tramo_3_plan": round(t3, 0),
            "oferta_total": round(oferta_tot, 0),
            "plan_maestro": round(plan_v, 0),
            "brecha": round(brecha_v, 0),
            "cobertura_pct": round(cob_v, 1),
        })

    total_oferta = sum(x["oferta_total"] for x in serie_semanal)
    total_plan = float(plan_unif.get("total_plan", 0.0))
    brecha_total = total_oferta - total_plan
    cob_global = (total_oferta * 100.0 / total_plan) if total_plan > 0 else 100.0

    # Esquejes en enraizamiento últimas 3 semanas (agregación directa en SQL)
    from sqlalchemy import func as _sqlfunc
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

    # Clima semanal priorizando semana ISO actual
    _enriquecer_clima_semana_actual(clima, sede_id, db)

    # PER4 de la semana en curso (lo congelado hace 4 semanas para esta semana)
    from sqlalchemy import text as _sqlt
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
            _sqlt("SELECT semana_corte, semana_objetivo, SUM(tallos_proyectados) FROM snapshots_proyeccion_per4 GROUP BY semana_corte, semana_objetivo ORDER BY semana_corte DESC, semana_objetivo ASC LIMIT 1")
        ).fetchone()
        if r_ult:
            per4_actual["ultimo_corte"] = r_ult[0]
            per4_actual["ultimo_objetivo"] = r_ult[1]
            per4_actual["ultimo_tallos"] = int(r_ult[2] or 0)
    except Exception as exc:
        logger.warning("No se pudo consultar PER4 semana actual: %s", exc)

    return _clean_val({
        "sede_id": sede_id,
        "horizonte": horizonte,
        "kpis": {
            "oferta_total": round(total_oferta, 0),
            "plan_maestro_total": round(total_plan, 0),
            "brecha_neta": round(brecha_total, 0),
            "cobertura_pct": round(cob_global, 1),
            "ocupacion_camas": ocupacion,
            "enraizamiento_3w": {
                "esquejes": esq_3w,
                "camas": round(cam_3w, 1),
                "semanas": [f"S{s}" for s in last3_enr],
            },
        },
        "clima": clima,
        "per4_actual": per4_actual,
        "serie_semanal": serie_semanal,
        "mix_flores": mix_flores,
        "cobertura_4w": cobertura_4w,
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
                    if wape_v > meta_wape or n_sems < 4 or abs(ult_desv) > 15.0:
                        nivel, accion = "PRIORITARIA", "Tomar cama piloto (alta dispersión)"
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
    except Exception:
        pass
    return foco_piloto


def _generar_plano_camas_piloto(
    db: Session,
    incluir_vigilancia: bool = True,
    incluir_estables: bool = False,
    seed_offset: int = 0,
    bloque: Optional[str] = None,
) -> dict:
    from sqlalchemy import text as sa_text
    from app.services.forecast_service import isocalendar_to_string

    sem_iso = f"S{isocalendar_to_string(date.today())}"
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
        if pct >= 90.0:
            bloques_aptos.add(b_str)

    if not bloques_aptos:
        return {
            "ok": True,
            "semana_iso": sem_iso,
            "ocupacion_finca_pct": ocupacion_finca_pct,
            "bloques_aptos": [],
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

    # Días reales de inicio de producción por variedad desde historico_curvas (fallback: especies_cultivo_config)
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
    dias_inicio_flor = {
        str(r[0]).strip().lower(): int(r[1]) * 7
        for r in db.execute(sa_text(
            "SELECT LOWER(TRIM(nombre)), COALESCE(semanas_a_cosecha, 11) FROM especies_cultivo_config"
        )).fetchall()
        if r[0] and r[1]
    }

    # Agrupar por variedad -> bloque para evitar cruces de corte simultáneos entre bloques (< 21 días)
    por_var_blq: dict[str, dict[str, list[dict]]] = {}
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
        try:
            f_corte_est = (date.fromisoformat(f_siem_str) + timedelta(days=dias_corte)).isoformat()
        except Exception:
            f_corte_est = ""

        n_str = str(nave or "").replace(".0", "").strip()
        c_str = str(cama_raw or "").replace(".0", "").strip()
        por_var_blq.setdefault(var_clean, {}).setdefault(b_clean, []).append({
            "bloque": b_clean,
            "bloque_ocupacion_pct": bloques_occ.get(b_clean, 100.0),
            "nave": n_str,
            "lado": str(lado or "").strip(),
            "cama": c_str,
            "variedad": var_clean,
            "flor": str(fl_nom or "").strip(),
            "fecha_siembra": f_siem_str,
            "fecha_corte_est": f_corte_est,
            "plantas": int(plantas or 0),
            "wape_pct": wape_pct,
            "nivel": nivel,
            "accion": accion,
            "camas_disponibles": 0,
        })

    # Top 5 de mayor WAPE entre las variedades realmente presentes en los bloques aptos
    top5_wape_vars = {
        v_low for v_low, _ in sorted(
            [
                (vc.lower(), foco_map[vc.lower()]["wape_pct"])
                for vc in por_var_blq.keys()
                if vc.lower() in foco_map and foco_map[vc.lower()].get("wape_pct") is not None
            ],
            key=lambda x: -float(x[1]),
        )[:5]
    }

    # Regla de no-cruce (< 21 días entre bloques): concentrar ventanas simultáneas en 1 bloque por ventana
    # manteniendo cobertura de todas las variedades
    seleccion: list[dict] = []
    fechas_activas_por_bloque: dict[str, list[date]] = {}

    def _parse_dt(s: str) -> Optional[date]:
        try:
            return date.fromisoformat(s)
        except Exception:
            return None

    for var_clean in sorted(por_var_blq.keys()):
        blqs_map = por_var_blq[var_clean]
        # Ordenar bloques por cantidad de candidatos desc para maximizar estabilidad de muestra
        blq_orden = sorted(blqs_map.keys(), key=lambda b: (-len(blqs_map[b]), b))
        ventanas_tomadas: list[tuple[str, date]] = []

        for b_clean in blq_orden:
            candidatos = blqs_map[b_clean]
            rng = random.Random(f"{sem_iso}:{seed_offset}:{b_clean}:{var_clean.lower()}")

            # Filtrar candidatos que no se crucen (< 21 días) con otro bloque ya asignado para esta variedad
            # o con otro bloque que ya tenga pilotos en esa misma ventana (±14 días)
            cands_sin_cruce = []
            for c in candidatos:
                dt_c = _parse_dt(c["fecha_siembra"])
                if not dt_c:
                    cands_sin_cruce.append(c)
                    continue
                cruza_var = any(
                    b_prev != b_clean and abs((dt_c - dt_prev).days) < 21
                    for b_prev, dt_prev in ventanas_tomadas
                )
                cruza_otro_bloque = any(
                    b_otro != b_clean and any(abs((dt_c - dt_o).days) < 14 for dt_o in dts_o)
                    for b_otro, dts_o in fechas_activas_por_bloque.items()
                )
                if not cruza_var and not cruza_otro_bloque:
                    cands_sin_cruce.append(c)

            # Si es el primer bloque de esta variedad y todos los candidatos chocan con otro bloque,
            # aun así tomamos 1 muestra para no dejar de tomar datos de la variedad
            pool = cands_sin_cruce if cands_sin_cruce else ([] if ventanas_tomadas else candidatos)
            if not pool:
                continue

            k = min(2 if (var_clean.lower() in top5_wape_vars) else 1, len(pool))
            for cand in rng.sample(pool, k):
                elegida = dict(cand)
                elegida["camas_disponibles"] = len(candidatos)
                seleccion.append(elegida)
                dt_e = _parse_dt(elegida["fecha_siembra"])
                if dt_e:
                    ventanas_tomadas.append((b_clean, dt_e))
                    fechas_activas_por_bloque.setdefault(b_clean, []).append(dt_e)

    def _num_key(val: str) -> tuple[int, str]:
        try:
            return (0, f"{int(float(val)):06d}")
        except Exception:
            return (1, val)

    seleccion.sort(key=lambda x: (_num_key(x["bloque"]), x["nave"], x["lado"], _num_key(x["cama"]), x["variedad"]))
    bloque_fil = str(bloque or "").replace(".0", "").strip()
    if bloque_fil:
        seleccion = [x for x in seleccion if x["bloque"] == bloque_fil]
    bloques_unicos = len({x["bloque"] for x in seleccion})
    return {
        "ok": True,
        "semana_iso": sem_iso,
        "ocupacion_finca_pct": ocupacion_finca_pct,
        "bloques_aptos": sorted(bloques_aptos, key=_num_key),
        "bloque_filtro": bloque_fil or None,
        "total_camas": len(seleccion),
        "bloques": bloques_unicos,
        "items": seleccion,
    }


@app.get("/api/m02/precision")
def get_m02_precision(
    sede_id: str = Query("CH"),
    flor: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    from app.services.calibracion_service import inicializar_o_cargar_datalake

    cal = cargar_parametros_calibrados()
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
    except Exception:
        pulso_rows = {}

    comparativo_yoy = {"anio_prev": None, "anio_curr": None, "vol_prev": 0, "vol_curr": 0, "delta_pct": 0.0, "semanas": [], "serie_prev": [], "serie_curr": []}
    try:
        df_dl = inicializar_o_cargar_datalake(db=db)
        if isinstance(df_dl, pd.DataFrame) and not df_dl.empty:
            if flor:
                df_dl = df_dl[df_dl["Flor"].astype(str).str.lower() == flor.lower()]
            s_str = df_dl["Semana"].astype(str).str.replace("S", "", regex=False)
            df_dl = df_dl.assign(_anio=pd.to_numeric(s_str.str[:4], errors="coerce"), _sem=pd.to_numeric(s_str.str[4:6], errors="coerce")).dropna(subset=["_anio", "_sem"])
            anios = sorted(df_dl["_anio"].astype(int).unique().tolist())
            if len(anios) >= 2:
                y_prev, y_curr = anios[-2], anios[-1]
                grp = df_dl.groupby(["_anio", "_sem"])["Real_Recepcionado"].sum().unstack(level=0, fill_value=0.0)
                max_sem = int(df_dl[df_dl["_anio"] == y_curr]["_sem"].max())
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
    except Exception:
        pass

    foco_piloto = _calcular_foco_piloto_variedades(db)

    return _clean_val({
        "calibracion": cal,
        "recepcion_diaria": recep,
        "clima": clima,
        "pulso_termico": pulso_rows,
        "comparativo_yoy": comparativo_yoy,
        "foco_piloto_variedades": foco_piloto,
        "meta_wape_pct": _get_meta_wape_pct(db),
    })


@app.get("/api/m02/plano-piloto")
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


@app.get("/api/m02/plano-piloto/export")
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
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df_out.to_excel(writer, index=False, sheet_name="Plano_Camas_Piloto")
    buf.seek(0)
    b_suf = f"_B{res['bloque_filtro']}" if res.get("bloque_filtro") else ""
    fname = f"Plano_Camas_Piloto_{res.get('semana_iso', 'S')}{b_suf}.xlsx"
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


_M02_AUTO_CAL_PENDING = {"piloto": False, "recepcion": False}
_M02_LAST_CAL_FINGERPRINT: Optional[tuple] = None


def _ejecutar_calibracion_ml(db: Session, iteraciones: Optional[int] = None, forzar: bool = False) -> dict:
    global _M02_LAST_CAL_FINGERPRINT
    from sqlalchemy import text as sa_text
    from app.services.calibracion_service import (
        ejecutar_iteraciones_segmentadas_por_flor,
        generar_grilla_calibracion,
        guardar_parametros_calibrados,
        inicializar_o_cargar_datalake,
    )
    from app.core.config_provider import get_config, invalidate_config_cache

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
        return {"ok": True, "idempotente": True, "iteraciones": 0, "calibracion": cargar_parametros_calibrados()}

    df_opt_input = df_target.rename(columns={
        "Real_Recepcionado": "Tallos_Recepcionados",
        "Estimado_Proyectado": "Tallos_Estimados",
        "Semana": "Semana_Estimada",
    })
    alphas_grid, ciclos_grid = generar_grilla_calibracion(num_iter)
    res_opt = ejecutar_iteraciones_segmentadas_por_flor(
        db, df_opt_input, grid_alphas=alphas_grid, grid_ciclos=ciclos_grid
    )
    guardar_parametros_calibrados(res_opt.get("resultado", res_opt))
    invalidate_config_cache()
    _M02_LAST_CAL_FINGERPRINT = fp
    return {"ok": True, "idempotente": False, "iteraciones": num_iter, "calibracion": cargar_parametros_calibrados()}


def _registrar_carga_y_autocalibrar(tipo: str, db: Session) -> dict:
    _M02_AUTO_CAL_PENDING[tipo] = True
    if _M02_AUTO_CAL_PENDING["piloto"] and _M02_AUTO_CAL_PENDING["recepcion"]:
        _M02_AUTO_CAL_PENDING["piloto"] = False
        _M02_AUTO_CAL_PENDING["recepcion"] = False
        try:
            cal_res = _ejecutar_calibracion_ml(db)
            return {"ejecutada": True, "iteraciones": cal_res["iteraciones"]}
        except Exception as exc:
            return {"ejecutada": False, "error": str(exc)}
    faltante = "recepcion" if not _M02_AUTO_CAL_PENDING["recepcion"] else "piloto"
    return {"ejecutada": False, "pendiente": faltante}


@app.post("/api/m02/recepcion/upload")
async def post_m02_recepcion_upload(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    content = await file.read()
    buf = io.BytesIO(content)
    buf.name = file.filename or "recepcion.xls"
    try:
        df_parsed = parsear_reporte_recepcion_xls(buf)
        res = guardar_recepcion_diaria_sqlite(df_parsed, db=db)
        conciliaciones = []
        try:
            from app.services.recepcion_diaria_service import conciliar_per4_con_recepcion_diaria
            for sem in (res.get("semanas_detectadas") or []):
                conciliaciones.append(conciliar_per4_con_recepcion_diaria(str(sem), db=db))
        except Exception as exc_c:
            conciliaciones = [{"status": "warning", "mensaje": str(exc_c)}]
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


@app.post("/api/m02/piloto/upload")
async def post_m02_piloto_upload(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    from app.core.cache_manager import invalidate_all_sop_caches
    from app.services.curvas_service import integrar_lotes_camas_piloto
    from app.services.piloto_service import parsear_y_guardar_reporte_piloto

    content = await file.read()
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


@app.post("/api/m02/calibrar")
def post_m02_calibrar(payload: dict = Body(default={}), db: Session = Depends(get_db)):
    try:
        return _clean_val(_ejecutar_calibracion_ml(db, payload.get("iteraciones")))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/m03/balance")
def get_m03_balance(
    horizonte: int = Query(52, ge=4, le=52),
    sem_inicio: Optional[str] = Query(None),
    sem_fin: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    df_fc = generar_forecast_3_tramos(db, horizonte_semanas=52)
    all_sems = sorted([str(c) for c in df_fc.columns if str(c).startswith("202")])
    if sem_inicio and sem_fin:
        s_ini = sem_inicio.replace("S", "").strip()
        s_fin = sem_fin.replace("S", "").strip()
        sems_h = [s for s in all_sems if s_ini <= s <= s_fin]
        if not sems_h:
            sems_h = _extraer_semanas_horizonte(df_fc, horizonte, sem_inicio)
    else:
        sems_h = _extraer_semanas_horizonte(df_fc, horizonte, sem_inicio)
    plan_serie = obtener_serie_plan_maestro_52w(db, sems_h)

    iso = date.today().isocalendar()
    sem_iso = f"S{iso[0]}{iso[1]:02d}"
    sem_w4_dt = date.today() + timedelta(weeks=4)
    iso_w4 = sem_w4_dt.isocalendar()
    sem_w4_num = f"{iso_w4[0]}{iso_w4[1]:02d}"
    sem_w4_lbl = f"S{sem_w4_num}"
    try:
        gobernanza = obtener_estado_gobernanza_snapshot(sem_iso, db=db)
        gobernanza["sellado"] = bool(gobernanza.get("es_sellado") or gobernanza.get("sellado"))
    except Exception:
        gobernanza = {"semana_corte": sem_iso, "sellado": False, "es_sellado": False}

    tallos_w4_proj = float(df_fc[sem_w4_num].sum()) if sem_w4_num in df_fc.columns else 0.0
    gobernanza["semana_objetivo"] = sem_w4_lbl
    gobernanza["tallos_per4"] = int(round(tallos_w4_proj))

    cols_ok = [c for c in sems_h if c in df_fc.columns]
    plan_map = dict(zip(sems_h, plan_serie.get("serie_plan", []))) if plan_serie else {}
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
        brecha_v = oferta_tot - plan_v
        cob_v = (oferta_tot * 100.0 / plan_v) if plan_v > 0 else 100.0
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
            "brecha": round(brecha_v, 0),
            "cobertura_pct": round(cob_v, 1),
        })

    total_oferta = sum(x["oferta_total"] for x in serie_semanal)
    total_plan = float(plan_serie.get("total_plan", 0.0))

    meta_cols = [c for c in ["Flor", "Color", "Variedad"] if c in df_fc.columns]
    df_mat_var = df_fc[meta_cols + cols_ok].copy() if cols_ok else df_fc[meta_cols].copy()
    for c in cols_ok:
        df_mat_var[c] = pd.to_numeric(df_mat_var[c], errors="coerce").fillna(0).round(0).astype(int)
    df_mat_var["Total"] = df_mat_var[cols_ok].sum(axis=1) if cols_ok else 0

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
        "serie_semanal": serie_semanal,
        "matriz_variedades": df_mat_var,
    })


@app.get("/api/m03/brechas")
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
    from app.services.database_sync_service import obtener_plan_aprobado_df

    df_fc = generar_forecast_3_tramos(db, horizonte_semanas=52)
    all_sems = sorted([str(c) for c in df_fc.columns if str(c).startswith("202")])
    if sem_inicio and sem_fin:
        s_ini, s_fin = sem_inicio.replace("S", "").strip(), sem_fin.replace("S", "").strip()
        sems_h = [s for s in all_sems if s_ini <= s <= s_fin] or _extraer_semanas_horizonte(df_fc, horizonte, sem_inicio)
    else:
        sems_h = _extraer_semanas_horizonte(df_fc, horizonte, sem_inicio)
    cols_ok = [c for c in sems_h if c in df_fc.columns]

    sems_eval = [semana.replace("S", "").strip()] if (semana and semana != "Consolidado" and semana.replace("S", "").strip() in cols_ok) else cols_ok
    meta_cols = [c for c in ["Flor", "Color", "Variedad"] if c in df_fc.columns]
    df_fc_sku = df_fc.groupby(meta_cols)[sems_eval].sum().sum(axis=1).reset_index(name="Oferta") if sems_eval else pd.DataFrame(columns=meta_cols + ["Oferta"])

    df_plan_app = obtener_plan_aprobado_df(db=db)
    if not df_plan_app.empty and "Variedad" in df_plan_app.columns:
        col_cap = "Tallos a Producir (Capacidad)" if "Tallos a Producir (Capacidad)" in df_plan_app.columns else "Tallos Pedidos (Plan)"
        df_pf = df_plan_app[df_plan_app["Semana"].astype(str).isin(set(sems_eval))].copy()
        df_plan_sku = df_pf.groupby(["Flor", "Color", "Variedad"])[col_cap].sum().reset_index(name="Plan")
    else:
        df_plan_sku = pd.DataFrame(columns=["Flor", "Color", "Variedad", "Plan"])

    df_gap = pd.merge(df_fc_sku, df_plan_sku, on=["Flor", "Color", "Variedad"], how="outer").fillna(0.0)
    flores_disp = sorted(list(df_gap["Flor"].dropna().astype(str).unique()))
    if flor and flor != "Todas":
        df_gap = df_gap[df_gap["Flor"] == flor]
    colores_disp = sorted(list(df_gap["Color"].dropna().astype(str).unique()))
    if color and color != "Todos":
        df_gap = df_gap[df_gap["Color"] == color]

    df_gap = df_gap[(df_gap["Oferta"] > 0) | (df_gap["Plan"] > 0)].copy()
    if granularidad == "flor":
        df_out = df_gap.groupby("Flor")[["Oferta", "Plan"]].sum().reset_index()
    elif granularidad == "flor_color":
        df_out = df_gap.groupby(["Flor", "Color"])[["Oferta", "Plan"]].sum().reset_index()
    else:
        df_out = df_gap.groupby(["Flor", "Color", "Variedad"])[["Oferta", "Plan"]].sum().reset_index()

    rows = []
    cnt_def = cnt_aj = cnt_meta = cnt_sup = 0
    for _, r in df_out.iterrows():
        of_v = round(float(r["Oferta"]), 0)
        pl_v = round(float(r["Plan"]), 0)
        dif_v = of_v - pl_v
        cob = round((of_v * 100.0 / pl_v), 1) if pl_v > 0 else 100.0
        if cob < 90.0:
            diag = "Déficit (<90%)"
            cnt_def += 1
        elif cob < 95.0:
            diag = "Ajustado (90-94%)"
            cnt_aj += 1
        elif cob <= 105.0:
            diag = "En Meta (95-105%)"
            cnt_meta += 1
        else:
            diag = "Superávit (>105%)"
            cnt_sup += 1
        rows.append({
            "Flor": r.get("Flor", ""),
            "Color": r.get("Color", "-"),
            "Variedad": r.get("Variedad", "-"),
            "Oferta": of_v,
            "Plan": pl_v,
            "Diferencia": dif_v,
            "Cobertura_Pct": cob,
            "Diagnostico": diag,
        })
    rows.sort(key=lambda x: x["Diferencia"])
    return _clean_val({
        "kpis": {
            "deficit": cnt_def,
            "ajustado": cnt_aj,
            "en_meta": cnt_meta,
            "superavit": cnt_sup,
            "total": len(rows),
        },
        "flores": flores_disp,
        "colores": colores_disp,
        "rows": rows,
    })


@app.post("/api/m03/plantillas/procesar")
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

    templates_dict = {}
    for f in files:
        templates_dict[f.filename or "plantilla.xlsx"] = await f.read()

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
        if sem_w4_col in df_fc.columns and "Variedad" in df_fc.columns:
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
                """), batch_p4)
                db.commit()
                per4_congelado = True
    except Exception as exc_per4:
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


@app.post("/api/m03/snapshot/sellar")
def post_m03_sellar_snapshot(db: Session = Depends(get_db)):
    iso = date.today().isocalendar()
    sem_iso = f"S{iso[0]}{iso[1]:02d}"
    try:
        res = registrar_snapshot_per4(sem_iso, db=db)
        return _clean_val({"ok": True, "resultado": res})
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/capacidad/ocupacion")
def get_capacidad_ocupacion(
    bloque: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    from app.core.config_provider import get_config

    resumen_maestro = obtener_resumen_maestro_camas(db=db, semana_corte="S202648")
    ocupacion_fisica = _aplicar_capacidad_operativa(
        obtener_ocupacion_fisica_actual(db=db), db=db, resumen_maestro=resumen_maestro
    )
    df_maestro = obtener_maestro_camas_df(db=db, bloque=bloque)
    df_censo = obtener_estado_ocupacion_actual(db=db)
    oc_sem_res = calcular_ocupacion_semanal_52w(db=db)
    df_52w = oc_sem_res[0] if isinstance(oc_sem_res, tuple) else oc_sem_res

    y_now, w_now, _ = date.today().isocalendar()
    sem_actual_int = int(f"{y_now}{w_now:02d}")

    # Alinear Censo Real por Bloque al techo operativo vigente (ej. 1,120 camas post-S202648)
    if isinstance(df_censo, pd.DataFrame) and not df_censo.empty and isinstance(resumen_maestro, dict):
        df_pb = resumen_maestro.get("por_bloque")
        if isinstance(df_pb, pd.DataFrame) and not df_pb.empty and "Camas_Post_S202648" in df_pb.columns:
            op_map = {str(r["Bloque"]).strip(): int(r["Camas_Post_S202648"]) for _, r in df_pb.iterrows()}
            baja_map = {str(r["Bloque"]).strip(): int(r.get("Bajas_S202648", 0)) for _, r in df_pb.iterrows()}
            for idx, r in df_censo.iterrows():
                b_code = str(r.get("Bloque", "")).strip()
                if b_code in op_map and str(r.get("Uso", "")) == "Comercial":
                    cap_op = op_map[b_code]
                    occ = min(float(cap_op), float(r.get("Camas_Ocupadas_Hoy") or 0.0))
                    df_censo.at[idx, "Camas_Capacidad"] = cap_op
                    df_censo.at[idx, "Camas_Ocupadas_Hoy"] = round(occ, 1)
                    df_censo.at[idx, "Camas_Libres_Hoy"] = round(max(0.0, cap_op - occ), 1)
                    df_censo.at[idx, "Ocupacion_%"] = round((occ / cap_op * 100.0) if cap_op > 0 else 0.0, 1)
                    df_censo.at[idx, "Bajas_Programadas"] = baja_map.get(b_code, 0)
    if isinstance(df_52w, pd.DataFrame) and not df_52w.empty and "Semana" in df_52w.columns:
        sem_nums = pd.to_numeric(df_52w["Semana"].astype(str).str.replace("S", "", regex=False), errors="coerce").fillna(0).astype(int)
        df_52w_fut = df_52w[sem_nums >= sem_actual_int]
        if not df_52w_fut.empty:
            df_52w = df_52w_fut
        df_52w = df_52w.head(52)

    area_tot = 0.0
    area_occ = 0.0
    area_lib = 0.0
    camas_lib = 0.0
    if isinstance(df_censo, pd.DataFrame) and not df_censo.empty:
        df_com = df_censo[df_censo["Uso"] == "Comercial"] if "Uso" in df_censo.columns else df_censo
        area_tot = float(df_com["Area_Productiva_m2"].sum()) if "Area_Productiva_m2" in df_com.columns else 0.0
        area_occ = float(df_com["Area_Ocupada_m2"].sum()) if "Area_Ocupada_m2" in df_com.columns else 0.0
        area_lib = float(df_com["Area_Libre_m2"].sum()) if "Area_Libre_m2" in df_com.columns else 0.0
        camas_lib = float(df_com["Camas_Libres_Hoy"].sum()) if "Camas_Libres_Hoy" in df_com.columns else 0.0
    if isinstance(ocupacion_fisica, dict) and float(ocupacion_fisica.get("capacidad_camas") or 0) > 0:
        camas_lib = max(0.0, float(ocupacion_fisica["capacidad_camas"]) - float(ocupacion_fisica.get("camas_fisicas_ocupadas") or 0))

    sede_info = get_config(db).get_sede()

    return _clean_val({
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
            "ciclos_anuales": float(getattr(sede_info, "ciclos_anuales_promedio", 3.5)),
            "meta_tallos_m2": float(getattr(sede_info, "meta_tallos_m2_anual", 265.0)),
        },
        "censo_bloques": df_censo,
        "ocupacion_52w": df_52w,
        "catalogo_camas": df_maestro,
        "total_catalogo": len(df_maestro) if isinstance(df_maestro, pd.DataFrame) else 0,
    })


@app.get("/api/enraizamiento")
def get_enraizamiento(db: Session = Depends(get_db)):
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
        "camas_reales": round(float(r.camas_reales or 0), 2),
        "cumplimiento_pct": round(float(r.cumplimiento_pct or 0), 1),
        "estado": r.estado,
    } for r in rows[:120]]

    return _clean_val({
        "kpis": {
            "total_registros": len(rows),
            "esquejes_3w": esq_3w,
            "camas_3w": round(cam_3w, 1),
            "cumplimiento_global_pct": round((total_real * 100.0 / total_prog) if total_prog > 0 else 100.0, 1),
        },
        "por_semana": sorted(por_semana.values(), key=lambda x: x["semana"])[-12:],
        "detalle": detalle,
    })


@app.get("/api/pedido-mva")
def get_pedido_mva(corte_base: Optional[str] = Query(None), db: Session = Depends(get_db)):
    from api.pedido_mva_service import get_pedido_mva_resumen

    return _clean_val(get_pedido_mva_resumen(db, corte_base=corte_base or ""))


@app.post("/api/pedido-mva/mensual")
def post_pedido_mva_mensual(payload: dict = Body(default={}), db: Session = Depends(get_db)):
    from api.pedido_mva_service import calcular_pedido_mensual

    corte_base = str(payload.get("corte_base") or "")
    sem_ini = payload.get("sem_inicio_firme")
    return _clean_val(calcular_pedido_mensual(db, corte_base=corte_base, sem_inicio_firme=sem_ini))


@app.post("/api/pedido-mva/extemporaneo")
def post_pedido_mva_extemporaneo(payload: dict = Body(default={}), db: Session = Depends(get_db)):
    from api.pedido_mva_service import build_conciliacion, _read_cancelacion_sql, calcular_pedido_extemporaneo

    corte_base = str(payload.get("corte_base") or "")
    filtro_flor = str(payload.get("filtro_flor") or "Todas")
    res = calcular_pedido_extemporaneo(db, corte_base=corte_base, filtro_flor=filtro_flor)
    res["conciliacion"] = build_conciliacion(res["rows"], _read_cancelacion_sql(db))
    return _clean_val(res)


@app.post("/api/pedido-mva/cancelacion")
def post_pedido_mva_cancelacion(payload: dict = Body(default={}), db: Session = Depends(get_db)):
    from api.pedido_mva_service import build_conciliacion, _read_extemporaneo_sql, calcular_cancelaciones

    corte_base = str(payload.get("corte_base") or "")
    filtro_flor = str(payload.get("filtro_flor") or "Todas")
    preaviso = int(payload.get("preaviso_semanas") or 4)
    res = calcular_cancelaciones(db, corte_base=corte_base, filtro_flor=filtro_flor, preaviso_semanas=preaviso)
    res["conciliacion"] = build_conciliacion(_read_extemporaneo_sql(db), res["rows"])
    return _clean_val(res)


@app.get("/api/pedido-mva/erp-preview")
def get_pedido_mva_erp_preview(
    tipo: str = Query("extemporaneo"),
    corte_base: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    from api.pedido_mva_service import _load_plan_context, _read_cancelacion_sql, _read_extemporaneo_sql
    from app.services.pedido_domain import exportar_matriz_estandar_erp

    ctx = _load_plan_context(db, corte_base=corte_base or "")
    if tipo == "cancelacion":
        df = pd.DataFrame(_read_cancelacion_sql(db))
        _, df_mat = exportar_matriz_estandar_erp(
            df,
            col_semana="Semana_Cancelacion",
            col_valor="Esquejes_a_Cancelar",
            preservar_historico_master=False,
            semana_inicio=ctx["sem_siguiente"],
            semana_fin=ctx["sem_firme_default"],
            return_df=True,
        )
    else:
        df = pd.DataFrame(_read_extemporaneo_sql(db))
        _, df_mat = exportar_matriz_estandar_erp(
            df,
            col_semana="Semana_Pedido",
            col_valor="Esquejes",
            preservar_historico_master=False,
            semana_inicio=ctx["sem_siguiente"],
            semana_fin=ctx["sem_firme_default"],
            return_df=True,
        )
    return _clean_val({"columns": list(df_mat.columns), "rows": df_mat})


@app.get("/api/pedido-mva/export")
def get_pedido_mva_export(
    tipo: str = Query("mensual"),
    corte_base: Optional[str] = Query(None),
    sem_inicio_firme: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    from api.pedido_mva_service import exportar_pedido_excel

    xlsx_bytes, fname = exportar_pedido_excel(db, tipo=tipo, corte_base=corte_base or "", sem_inicio_firme=sem_inicio_firme)
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={fname}"},
    )


@app.post("/api/enraizamiento/upload")
async def post_enraizamiento_upload(file: UploadFile = File(...), db: Session = Depends(get_db)):
    from app.services.enraizamiento_service import procesar_carga_masiva_ejecucion

    content = await file.read()
    try:
        df_up = pd.read_excel(io.BytesIO(content))
        res = procesar_carga_masiva_ejecucion(df_up, db=db)
        return _clean_val({"ok": True, "archivo": file.filename, "resultado": res})
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/enraizamiento/plano")
def get_enraizamiento_plano(
    semana: Optional[str] = Query(None),
    op_fijos: Optional[int] = Query(None),
    op_refuerzo: Optional[int] = Query(None),
    op_aprendizaje: Optional[int] = Query(None),
    rend_fijo: Optional[int] = Query(None),
    rend_refuerzo: Optional[int] = Query(None),
    rend_aprendizaje: Optional[int] = Query(None),
    modo_plan: str = Query("Normal (Según Plan Semanal)"),
    factor_expansion: float = Query(1.0),
    correr_variedades: bool = Query(True),
    base_capacidad: str = Query("bloque"),
    recargar_inv: bool = Query(False),
    recargar_ejec: bool = Query(False),
    db: Session = Depends(get_db),
):
    from app.core.config_provider import get_config
    from app.services.enraizamiento_service import (
        cargar_ejecucion_real,
        cargar_inventario_recepcion,
        generar_plano_enraizamiento_semanal,
        obtener_catalogo_variedades_enraizamiento,
        obtener_semanas_enraizamiento_disponibles,
        precargar_ejecucion_desde_plano,
        precargar_inventario_desde_plano,
    )

    sems_disp = obtener_semanas_enraizamiento_disponibles(db=db) or []
    sem_codes = [s["Semana_Enraizamiento"] for s in sems_disp if isinstance(s, dict) and s.get("Semana_Enraizamiento")]
    sem_now = _semana_actual_num()
    default_sem = next((c for c in sem_codes if c >= sem_now), sem_codes[-1] if sem_codes else sem_now)
    sem_sel = semana if (semana and semana in sem_codes) else default_sem

    rends = get_config().get_rendimientos_cuadrilla()
    config_cuadrilla = {
        "operarios_fijos": int(op_fijos) if op_fijos is not None else 4,
        "operarios_refuerzo": int(op_refuerzo) if op_refuerzo is not None else 0,
        "operarios_aprendizaje": int(op_aprendizaje) if op_aprendizaje is not None else 0,
        "rendimiento_fijo": int(rend_fijo) if rend_fijo is not None else int(rends["normal"]),
        "rendimiento_refuerzo": int(rend_refuerzo) if rend_refuerzo is not None else int(rends["refuerzo"]),
        "rendimiento_aprendizaje": int(rend_aprendizaje) if rend_aprendizaje is not None else int(rends["aprendizaje"]),
    }

    df_inv = pd.DataFrame() if recargar_inv else (cargar_inventario_recepcion(semana_enraizamiento=sem_sel, db=db) if sem_sel else pd.DataFrame())
    plano = generar_plano_enraizamiento_semanal(
        db=db,
        semana_enraizamiento=sem_sel,
        config_cuadrilla=config_cuadrilla,
        modo_plan=modo_plan,
        factor_expansion=factor_expansion,
        correr_variedades=correr_variedades,
        base_capacidad=base_capacidad,
        df_inventario_ajustado=df_inv if (isinstance(df_inv, pd.DataFrame) and not df_inv.empty) else None,
    ) if sem_sel else {}
    if (not isinstance(df_inv, pd.DataFrame) or df_inv.empty) and plano:
        df_inv = precargar_inventario_desde_plano(plano)

    df_ejec = pd.DataFrame() if recargar_ejec else cargar_ejecucion_real(semana_enraizamiento=sem_sel, db=db)
    if (not isinstance(df_ejec, pd.DataFrame) or df_ejec.empty) and plano:
        df_ejec = precargar_ejecucion_desde_plano(plano)
    catalogo_vars = obtener_catalogo_variedades_enraizamiento(db=db) or []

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
    base_req = tot_inv_req if tot_inv_req > 0 else tot_esq
    tot_inv_saldo = tot_inv_disp - base_req
    cob_inv_pct = round((tot_inv_disp / base_req * 100.0), 1) if base_req > 0 else 100.0

    tot_req_ej = base_req
    tot_ban_prog = tot_ban
    tot_real_esq = _sum_col(df_ejec, "Esquejes_Reales") if (isinstance(df_ejec, pd.DataFrame) and "Esquejes_Reales" in df_ejec.columns) else _sum_col(df_ejec, "Esquejes_Clavados_Real")
    tot_ban_real = _sum_col(df_ejec, "Bandejas_Reales") if (isinstance(df_ejec, pd.DataFrame) and "Bandejas_Reales" in df_ejec.columns) else int(round(tot_real_esq / 112.0))
    saldo_ejec = tot_real_esq - tot_req_ej
    cumpl_pct = round((tot_real_esq / tot_req_ej * 100.0), 1) if tot_req_ej > 0 else (100.0 if tot_real_esq > 0 else 0.0)

    df_det = plano.get("df_plano_detallado", [])
    num_lotes = len(df_det) if isinstance(df_det, (list, pd.DataFrame)) else 0

    return _clean_val({
        "semanas_disponibles": sems_disp,
        "semana": sem_sel,
        "semana_siembra": plano.get("semana_siembra_label", ""),
        "semana_cosecha": plano.get("semana_cosecha_label", ""),
        "temporada": plano.get("temporada", ""),
        "kpis_plano": kpis_p,
        "kpis_tab1": {
            "programado_plano": base_req,
            "total_bandejas": tot_ban,
            "total_camas": round(tot_cam, 0),
            "cuarto_frio": tot_inv_cf,
            "recepcion_lunes": tot_inv_rec,
            "bajas": tot_inv_bajas,
            "total_disponible": tot_inv_disp,
            "saldo_disponible": tot_inv_saldo,
            "cobertura_pct": cob_inv_pct,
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
            "camas_real": round(tot_real_esq / 5200.0, 0),
            "diferencia": saldo_ejec,
            "cumplimiento_pct": cumpl_pct,
        },
        "plano_detallado": df_det,
        "resumen_diario": plano.get("df_resumen_diario", []),
        "inventario": df_inv,
        "ejecucion": df_ejec,
        "catalogo_variedades": catalogo_vars,
        "config_cuadrilla": config_cuadrilla,
    })


@app.post("/api/enraizamiento/inventario/guardar")
def post_enraizamiento_inventario_guardar(payload: dict = Body(...), db: Session = Depends(get_db)):
    from app.services.enraizamiento_service import (
        calcular_estado_disponibilidad,
        ejecutar_compensacion_inventario,
        guardar_inventario_recepcion,
    )

    sem = str(payload.get("semana") or "").strip()
    rows = payload.get("rows", [])
    if not sem or not rows:
        raise HTTPException(status_code=400, detail="Faltan semana o registros de inventario.")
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
        df_inv, _ = ejecutar_compensacion_inventario(df_inv, absorber_excedentes_a_campo=True, db=db)
        fue_compensado = True

    res = guardar_inventario_recepcion(df_inv, sem, db=db)
    return _clean_val({"ok": True, "compensado": fue_compensado, "resultado": res})


@app.post("/api/enraizamiento/inventario/compensar")
def post_enraizamiento_inventario_compensar(payload: dict = Body(...), db: Session = Depends(get_db)):
    from app.services.enraizamiento_service import ejecutar_compensacion_inventario, guardar_inventario_recepcion

    sem = str(payload.get("semana") or "").strip()
    rows = payload.get("rows", [])
    if not sem or not rows:
        raise HTTPException(status_code=400, detail="Faltan semana o registros de inventario.")
    df_inv = pd.DataFrame(rows)
    df_comp, resumen = ejecutar_compensacion_inventario(df_inv, absorber_excedentes_a_campo=True, db=db)
    guardar_inventario_recepcion(df_comp, sem, db=db)
    return _clean_val({"ok": True, "resumen": resumen})


@app.post("/api/enraizamiento/ejecucion/guardar")
def post_enraizamiento_ejecucion_guardar(payload: dict = Body(...), db: Session = Depends(get_db)):
    from app.services.enraizamiento_service import guardar_ejecucion_real

    sem = str(payload.get("semana") or "").strip()
    rows = payload.get("rows", [])
    if not sem or not rows:
        raise HTTPException(status_code=400, detail="Faltan semana o registros de ejecución.")
    df_ejec = pd.DataFrame(rows)
    res = guardar_ejecucion_real(df_ejec, sem, db=db)
    return _clean_val({"ok": True, "resultado": res})


@app.post("/api/enraizamiento/ejecucion/aprobar")
def post_enraizamiento_ejecucion_aprobar(payload: dict = Body(...), db: Session = Depends(get_db)):
    from app.services.enraizamiento_service import aprobar_ejecucion_y_descontar_inventario

    sem = str(payload.get("semana") or "").strip()
    rows = payload.get("rows", [])
    if not sem or not rows:
        raise HTTPException(status_code=400, detail="Faltan semana o registros para aprobar.")
    df_ejec = pd.DataFrame(rows)
    res = aprobar_ejecucion_y_descontar_inventario(df_ejec, sem, db=db)
    return _clean_val({"ok": True, "resultado": res})


@app.get("/api/enraizamiento/trasplante")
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


@app.get("/api/enraizamiento/historico")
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


@app.post("/api/enraizamiento/historico/corregir")
def post_enraizamiento_historico_corregir(payload: dict = Body(...)):
    from app.services.enraizamiento_service import guardar_correccion_historica

    tipo_registro = str(payload.get("tipo_registro") or "").strip()
    semana = str(payload.get("semana") or "").strip()
    rows = payload.get("rows", [])
    if not tipo_registro or not semana or not rows:
        raise HTTPException(status_code=400, detail="Faltan tipo_registro, semana o filas.")
    df_corr = pd.DataFrame(rows)
    ok = guardar_correccion_historica(tipo_registro=tipo_registro, df_corregido=df_corr, semana=semana)
    return _clean_val({"ok": bool(ok), "semana": semana})


@app.post("/api/enraizamiento/siembra/pdf")
def post_enraizamiento_siembra_pdf(payload: dict = Body(default={}), db: Session = Depends(get_db)):
    from app.services.siembra_service import (
        generar_pdf_plano_siembra,
        generar_plano_siembra_semanal,
    )

    sem_siembra = str(payload.get("semana") or _semana_actual_num()).strip()
    plano = generar_plano_siembra_semanal(db=db, semana_siembra=sem_siembra)
    pdf_bytes = generar_pdf_plano_siembra(plano)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename=Plano_Siembra_{sem_siembra}.pdf"},
    )


@app.post("/api/enraizamiento/plano/pdf")
def post_enraizamiento_plano_pdf(payload: dict = Body(default={}), db: Session = Depends(get_db)):
    from app.services.enraizamiento_service import generar_pdf_plano_enraizamiento, generar_plano_enraizamiento_semanal

    sem = str(payload.get("semana") or _semana_actual_num()).strip()
    plano = generar_plano_enraizamiento_semanal(db=db, semana_enraizamiento=sem)
    pdf_bytes = generar_pdf_plano_enraizamiento(plano)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename=Plano_Enraizamiento_{sem}.pdf"},
    )


@app.get("/api/corte-diario")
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
        if pesos_reg and sum(pesos_reg.values()) > 0:
            p_ent = ajustar_porcentajes_enteros(pesos_reg)
            p_ent["Total"] = sum(p_ent.values())
            config_diario = {fl: p_ent.copy() for fl in flores_db}
            df_config = pd.DataFrame(config_diario).T.reset_index().rename(columns={"index": "Flor"})
            df_config = df_config[["Flor"] + DIAS_SEMANA_NOMBRES + ["Total"]]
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
    except Exception:
        df_plan_app = pd.DataFrame()
    df_res_seasons, kpis_t = consolidar_balance_temporadas(df_fc, df_plan_app, temporadas)
    if isinstance(df_res_seasons, pd.DataFrame) and not df_res_seasons.empty:
        for col in ("Plan de Producción", "Oferta Biológica", "Diferencia"):
            if col in df_res_seasons.columns:
                df_res_seasons[col] = df_res_seasons[col].round(0)

    return _clean_val({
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
        "kpis_temporadas": kpis_t,
        "temporadas": temporadas,
    })


@app.post("/api/corte-diario/temporadas")
def post_corte_diario_temporadas(payload: dict = Body(...), db: Session = Depends(get_db)):
    from app.services.corte_service import guardar_config_temporadas

    rows = payload.get("temporadas", [])
    guardar_config_temporadas(rows, db=db)
    return _clean_val({"ok": True, "temporadas": rows})


@app.post("/api/corte-diario/temporadas/restaurar")
def post_corte_diario_temporadas_restaurar(db: Session = Depends(get_db)):
    from app.services.corte_service import cargar_config_temporadas, restaurar_config_temporadas_estandar

    restaurar_config_temporadas_estandar(db=db)
    return _clean_val({"ok": True, "temporadas": cargar_config_temporadas(db=db)})


@app.get("/api/curvas")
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

    vars_all = db.query(Variedad).order_by(Variedad.nombre.asc()).all()
    var_flor_map = {v.nombre: (v.flor or "Otro") for v in vars_all}
    dyn = calcular_curvas_dinamicas(db=db) or {}

    analyzed = []
    for v in vars_all:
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
        if sd:
            df_h = df_h[df_h["_sem"].notna() & (df_h["_sem"] >= sd)]
        if sh:
            df_h = df_h[df_h["_sem"].notna() & (df_h["_sem"] <= sh)]

        cortes_cols = [f"Corte {i}" for i in range(1, 16) if f"Corte {i}" in df_h.columns]
        for cc in cortes_cols:
            df_h[cc] = pd.to_numeric(df_h[cc], errors="coerce").fillna(0.0)
        df_h["NumeroPlantas"] = pd.to_numeric(df_h["NumeroPlantas"], errors="coerce").fillna(0.0)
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

        tot_ciclos = int(len(df_h))
        tot_plantas = int(round(df_h["NumeroPlantas"].sum()))
        tot_tallos = int(round(df_h["_tallos"].sum()))
        aprov_glob = round((tot_tallos / tot_plantas * 100.0) if tot_plantas > 0 else 0.0, 1)
        d_ini_glob = int(round(df_h["_d_ini"].mean())) if df_h["_d_ini"].notna().any() else 0
        d_pico_glob = int(round(df_h["_d_pico"].mean())) if df_h["_d_pico"].notna().any() else 0

        resumen_flor = []
        for fl_name in sorted(df_h["_flor"].unique().tolist()):
            if fl_name == "Otro":
                continue
            sub = df_h[df_h["_flor"] == fl_name]
            pl = int(round(sub["NumeroPlantas"].sum()))
            tl = int(round(sub["_tallos"].sum()))
            resumen_flor.append({
                "flor": fl_name,
                "ciclos": int(len(sub)),
                "plantas": pl,
                "tallos": tl,
                "aprov_pct": round((tl / pl * 100.0) if pl > 0 else 0.0, 1),
                "dia_inicio": int(round(sub["_d_ini"].mean())) if sub["_d_ini"].notna().any() else 0,
                "dia_pico": int(round(sub["_d_pico"].mean())) if sub["_d_pico"].notna().any() else 0,
            })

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
        for v_name, sub in df_h.groupby("Variedad"):
            pl_v = int(round(sub["NumeroPlantas"].sum()))
            tl_v = int(round(sub["_tallos"].sum()))
            resumen_variedad[str(v_name)] = {
                "ciclos": int(len(sub)),
                "plantas": pl_v,
                "tallos": tl_v,
                "aprov_pct": round((tl_v / pl_v * 100.0) if pl_v > 0 else 0.0, 1),
                "dia_inicio": int(round(sub["_d_ini"].mean())) if sub["_d_ini"].notna().any() else 0,
                "dia_pico": int(round(sub["_d_pico"].mean())) if sub["_d_pico"].notna().any() else 0,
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
    except Exception:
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

    return _clean_val({
        "total_variedades": len(analyzed),
        "total_catalogo": len(vars_all),
        "total_filtradas": len(filtered),
        "por_flor": [{"flor": k, "cantidad": val} for k, val in por_flor.items()],
        "catalogo": catalogo,
        "analisis": analisis,
        "labores": {"semana": f"S{iso[0]}{iso[1]:02d}", "desbotone": desb_rows, "arranques": arr_rows},
        "perdidas": perdidas,
    })


@app.post("/api/curvas/corte-luz")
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
    return _clean_val({"ok": True, "actualizados": updated})


_ACTAS_PLAN_CACHE: dict[str, Any] = {}


@app.get("/api/actas")
def get_actas(db: Session = Depends(get_db)):
    from app.core.config_provider import get_config
    from app.models.models import DistribucionMVA, Variedad
    from app.services.produccion_service import obtener_resumen_plan_vigente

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

    vars_catalogo = [{
        "nombre": str(v.nombre or "").strip(),
        "flor": str(v.flor or "").strip(),
        "color": str(v.color or "").strip(),
    } for v in db.query(Variedad).filter(Variedad.activo == True).order_by(Variedad.nombre.asc()).all() if v.nombre]

    return _clean_val({
        "sem_actual_num": sem_actual_num,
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
                "tipos_activos": len({r.flor for r in dist_records if r.flor}) or 3,
                "variedades_mva": len({r.variedad_nombre for r in dist_records if r.variedad_nombre}),
                "desbalances": desbalances,
                "temporadas_count": len(temporadas),
            },
            "temporadas": temporadas,
            "distribucion": dist_rows,
            "catalogo_variedades": vars_catalogo,
        },
    })


@app.post("/api/actas/redistribuir")
def post_actas_redistribuir(db: Session = Depends(get_db)):
    from app.services.produccion_service import redistribuir_plan_produccion_con_mva

    res = redistribuir_plan_produccion_con_mva(db)
    if res.get("status") != "success":
        raise HTTPException(status_code=400, detail=res.get("message", "Error redistribuyendo plan"))
    return _clean_val(res)


@app.post("/api/actas/plan/upload")
async def post_actas_plan_upload(file: UploadFile = File(...), db: Session = Depends(get_db)):
    from app.services.produccion_service import process_plan_produccion

    content = await file.read()
    try:
        df_prod, df_contra, df_backwards = process_plan_produccion(content, db)
        if df_prod.empty:
            raise HTTPException(status_code=400, detail="No se generaron registros válidos del archivo.")
        _ACTAS_PLAN_CACHE["latest"] = {
            "df_prod": df_prod,
            "df_contra": df_contra,
            "df_backwards": df_backwards,
            "filename": file.filename,
        }
        return _clean_val({
            "ok": True,
            "archivo": file.filename,
            "contrapropuesta": df_contra,
            "columnas": list(df_contra.columns),
            "registros_produccion": len(df_prod),
            "tallos_solicitados": round(float(df_contra["Tallos Solicitados (Plan)"].sum()), 0) if "Tallos Solicitados (Plan)" in df_contra.columns else 0,
            "tallos_contrapropuesta": round(float(df_contra["Suma de Tallos"].sum()), 0) if "Suma de Tallos" in df_contra.columns else 0,
        })
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/actas/plan/contrapropuesta/export")
def get_actas_plan_contrapropuesta_export():
    from app.services.produccion_service import generar_contrapropuesta_formato_plan

    cached = _ACTAS_PLAN_CACHE.get("latest")
    if not cached or cached.get("df_contra") is None:
        raise HTTPException(status_code=400, detail="Primero sube y procesa un archivo de plan semanal.")
    df_fmt = generar_contrapropuesta_formato_plan(cached["df_contra"])
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="xlsxwriter") as writer:
        df_fmt.to_excel(writer, index=False, sheet_name="CH")
    return Response(
        content=buf.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename=Contrapropuesta_{date.today()}.xlsx"},
    )


@app.post("/api/actas/plan/guardar")
def post_actas_plan_guardar(payload: dict = Body(default={}), db: Session = Depends(get_db)):
    from app.services.produccion_service import (
        aplicar_meta_productividad_plan,
        sincronizar_plan_maestro_y_detallado,
    )

    cached = _ACTAS_PLAN_CACHE.get("latest")
    if not cached:
        raise HTTPException(status_code=400, detail="Primero sube y procesa un archivo de plan semanal.")

    df_prod = cached["df_prod"]
    df_bw = cached.get("df_backwards")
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
    _ACTAS_PLAN_CACHE.pop("latest", None)
    return _clean_val({"ok": True, "resultado": res_sync, "resumen_meta": resumen_meta})


@app.post("/api/actas/mva/guardar")
def post_actas_mva_guardar(payload: dict = Body(...), db: Session = Depends(get_db)):
    from app.core.config_provider import get_config
    from app.models.models import DistribucionMVA

    rows = payload.get("rows")
    if not isinstance(rows, list) or not rows:
        raise HTTPException(status_code=400, detail="No se recibieron filas válidas de matriz MVA para guardar.")

    # Regla de negocio V1: cada grupo (Temporada, Flor, Color) activo debe sumar exactamente 100% (±0.1%)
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
    actualizados = 0
    for r in rows:
        rid = r.get("id")
        pct = float(r.get("participacion_pct", 0.0) or 0.0) / 100.0
        if rid:
            obj = db.query(DistribucionMVA).filter(DistribucionMVA.id == rid).first()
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
            existente = db.query(DistribucionMVA).filter(
                DistribucionMVA.finca.in_([finca_global, "ALL"]),
                DistribucionMVA.temporada == temp,
                DistribucionMVA.flor == flor,
                DistribucionMVA.color == color,
                DistribucionMVA.variedad_nombre == var_nom,
            ).first()
            if existente:
                existente.porcentaje = pct
            else:
                db.add(DistribucionMVA(
                    finca=finca_global,
                    temporada=temp,
                    flor=flor,
                    color=color,
                    variedad_nombre=var_nom,
                    porcentaje=pct,
                ))
            actualizados += 1
    db.commit()
    return {"ok": True, "actualizados": actualizados}


@app.post("/api/actas/variedad/crear")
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
    return {"ok": True, "nombre": nombre}


@app.post("/api/actas/temporada/crear")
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
    return {"ok": True, "temporada": nueva, "registros": len(base_recs)}


@app.get("/api/parametrizacion")
def get_parametrizacion(db: Session = Depends(get_db)):
    from app.core.config_provider import get_config
    from app.models.config_models import EspecieCultivoConfig
    from app.models.models import (
        JornadaLaboral, MaestroCamaFisica, PlanAprobado, PedidoConsolidado,
        HistoricoCurva, EjecucionEnraizamiento, AuditoriaEventoSOP, RolPermiso,
    )

    cfg = obtener_config_capacidad(db=db)
    gc = get_config(db)
    b = gc.brand
    s0 = next(iter(gc.sedes.values()), None)
    if s0 is None:
        raise HTTPException(status_code=404, detail="No hay sedes configuradas en el sistema.")
    g = gc.gobernanza

    brand_dict = {
        "razon_social": b.razon_social,
        "nombre_comercial": b.nombre_comercial,
        "app_title": b.app_title,
        "app_subtitle": b.app_subtitle,
        "app_version": b.app_version,
        "monogram": b.monogram,
        "logo_path": b.logo_path or "",
        "logo_disponible": bool(_resolve_logo_path(b.logo_path)),
        "copyright_text": b.copyright_text,
        "unidad_area": b.unidad_area,
        "unidad_propagacion": b.unidad_propagacion,
        "unidad_cosecha": b.unidad_cosecha,
        "unidad_envase": b.unidad_envase,
    }
    cultivos_list = [{
        "id": c.id,
        "nombre": c.nombre,
        "color_hex": c.color_hex,
        "activa": bool(c.activa),
        "densidad_estandar": float(c.densidad_estandar or 5200),
        "densidad_ponderada_plantas": float(c.densidad_ponderada_plantas or 4639),
        "densidad_ponderada_esquejes": float(c.densidad_ponderada_esquejes or 4871),
        "cavidades_por_bandeja": int(c.cavidades_por_bandeja or 112),
        "bandejas_por_cama": float(c.bandejas_por_cama or 46),
        "dias_ciclo": int(c.dias_ciclo or 84),
        "semanas_a_cosecha": int(c.semanas_a_cosecha or 11),
        "dia_pico": int(c.dia_pico or 70),
        "dias_desbotone": int(c.dias_desbotone or 35),
        "semanas_enraizamiento": int(c.semanas_enraizamiento or 3),
        "alpha_calibrado": float(c.alpha_calibrado or 1.0),
        "num_ciclos_calibrado": int(c.num_ciclos_calibrado or 6),
        "wape_pct": float(c.wape_pct) if c.wape_pct is not None else None,
    } for c in db.query(EspecieCultivoConfig).order_by(EspecieCultivoConfig.id.asc()).all()]

    sede_dict = {
        "codigo": s0.codigo,
        "nombre": s0.nombre,
        "camas_comerciales_actual": float(s0.camas_comerciales_actual or 1168),
        "camas_comerciales_reducida": float(s0.camas_comerciales_reducida or 1120),
        "camas_inv": float(s0.camas_inv or 48),
        "semana_corte_reduccion": int(s0.semana_corte_reduccion or 202648),
        "camas_reducidas": float(s0.camas_reducidas or 48),
        "naves_reducidas": int(s0.naves_reducidas or 6),
        "area_productiva_actual_m2": float(s0.area_productiva_actual_m2 or 64878),
        "area_productiva_reducida_m2": float(s0.area_productiva_reducida_m2 or 62212),
        "ancho_cama_m": float(s0.ancho_cama_m or 1.2),
        "largo_cama_m": float(s0.largo_cama_m or 30.0),
        "area_neta_cama_m2": float(s0.area_neta_cama_m2 or 36.0),
        "meta_tallos_m2_anual": float(s0.meta_tallos_m2_anual or 265.0),
        "plan_tallos_anual_default": float(s0.plan_tallos_anual_default or 15800000),
        "ciclos_anuales_promedio": float(s0.ciclos_anuales_promedio or 3.5),
        "ocupacion_min_optima_pct": float(s0.ocupacion_min_optima_pct or 85.0),
        "ocupacion_max_optima_pct": float(s0.ocupacion_max_optima_pct or 95.0),
        "capacidad_techo_pct": float(s0.capacidad_techo_pct or 105.0),
        "municipio_ciudad": s0.municipio_ciudad or "Chía, Cundinamarca",
        "latitud": float(s0.latitud or 4.86),
        "longitud": float(s0.longitud or -74.06),
        "timezone": s0.timezone or "America/Bogota",
    }

    festivos_list: Any = {}
    try:
        festivos_list = json.loads(g.festivos_json or "{}")
    except Exception as exc:
        logger.warning("Error parseando festivos_json: %s", exc)
        festivos_list = {}

    gob_dict = {
        "jornada_prop_estandar_h": float(g.jornada_prop_estandar_h or 42.0),
        "jornada_prop_temporada_h": float(g.jornada_prop_temporada_h or 47.0),
        "jornada_corte_estandar_h": float(g.jornada_corte_estandar_h or 41.5),
        "jornada_corte_temporada_h": float(g.jornada_corte_temporada_h or 46.5),
        "rend_prop_normal": float(g.rend_prop_normal or 2016),
        "rend_prop_refuerzo": float(g.rend_prop_refuerzo or 1700),
        "rend_prop_aprendizaje": float(g.rend_prop_aprendizaje or 1000),
        "rend_siembra_campo": float(g.rend_siembra_campo or 1700),
        "horizonte_corto_plazo_semanas": int(g.horizonte_corto_plazo_semanas or 13),
        "horizonte_mediano_plazo_semanas": int(g.horizonte_mediano_plazo_semanas or 24),
        "horizonte_largo_plazo_semanas": int(g.horizonte_largo_plazo_semanas or 52),
        "semanas_piedra": int(g.semanas_piedra or 24),
        "buffer_cap_pct": float(g.buffer_cap_pct or 105.0),
        "tolerancia_cancelacion_pct": float(g.tolerancia_cancelacion_pct or 5.0),
        "umbral_diferencia_despreciable": float(g.umbral_diferencia_despreciable or 500),
        "minimo_compensacion_esquejes": float(g.minimo_compensacion_esquejes or 5200),
        "alpha_global_default": float(g.alpha_global_default or 0.5),
        "iteraciones_calibracion": int(g.iteraciones_calibracion or 4000),
        "meta_wape_pct": float(getattr(g, "meta_wape_pct", 18.0) or 18.0),
        "festivos": festivos_list,
    }

    jornadas_list = [{
        "dia": j.dia,
        "horas_ordinarias": float(j.horas_ordinarias or 0),
        "es_laborable": bool(j.es_laborable),
        "descripcion": j.descripcion or "",
    } for j in db.query(JornadaLaboral).order_by(JornadaLaboral.id.asc()).all()]

    tablas_ssot = [
        {"entidad": "Catálogo Maestro de Variedades", "tabla": "variedades", "registros": db.query(Variedad).count(), "desc": "Tipos, colores y ciclos fenológicos"},
        {"entidad": "Infraestructura de Camas Físicas", "tabla": "maestro_camas_fisicas", "registros": db.query(MaestroCamaFisica).count(), "desc": "Distribución de bloques y capacidad de nave"},
        {"entidad": "Inventario Vivo de Siembras", "tabla": "siembras", "registros": db.query(Siembra).count(), "desc": "Siembras activas georreferenciadas en suelo"},
        {"entidad": "Plan Aprobado S&OP", "tabla": "plan_aprobado", "registros": db.query(PlanAprobado).count(), "desc": "Metas comerciales aprobadas por comité"},
        {"entidad": "Pedido Consolidado Master (MVA)", "tabla": "pedidos_consolidados", "registros": db.query(PedidoConsolidado).count(), "desc": "Compromisos consolidados de exportación"},
        {"entidad": "Ejecución Semanal Enraizamiento", "tabla": "ejecucion_enraizamiento", "registros": db.query(EjecucionEnraizamiento).count(), "desc": "Trazabilidad operativa en propagación"},
        {"entidad": "Histórico de Curvas y Calibración", "tabla": "historico_curvas", "registros": db.query(HistoricoCurva).count(), "desc": "Parámetros fenológicos calibrados"},
        {"entidad": "Bitácora de Auditoría S&OP", "tabla": "auditoria_eventos_sop", "registros": db.query(AuditoriaEventoSOP).count(), "desc": "Eventos de trazabilidad SSOT"},
    ]

    roles_db = [r.nombre for r in db.query(RolPermiso).all()] or ["Administrador", "Planeador", "Operador"]
    from app.models.config_models import SedeConfig

    actor_u = db.query(Usuario).filter(Usuario.username == _current_actor()[0]).first()
    actor_rol = str(getattr(actor_u, "rol", "") or "").lower().strip()
    actor_is_super = actor_rol in ("super admin", "superadmin", "super administrador")
    actor_sede = str(getattr(actor_u, "sede_codigo", "ALL") or "ALL").upper()

    sedes = [{"codigo": s.codigo, "nombre": s.nombre} for s in db.query(SedeConfig).order_by(SedeConfig.id.asc()).all()]
    q_users = db.query(Usuario).order_by(Usuario.id.asc()).all()
    usuarios = []
    for u in q_users:
        u_rol = str(getattr(u, "rol", "Operador"))
        u_sede = str(getattr(u, "sede_codigo", "ALL") or "ALL").upper()
        if not actor_is_super:
            if "super" in u_rol.lower():
                continue
            if actor_sede != "ALL" and u_sede not in (actor_sede, "ALL"):
                continue
        usuarios.append({
            "id": u.id,
            "username": u.username,
            "nombre": getattr(u, "nombre_completo", None) or u.username,
            "email": getattr(u, "email", "") or "",
            "rol": u_rol,
            "sede_codigo": u_sede,
            "activo": bool(getattr(u, "activo", True)),
        })

    return _clean_val({
        "brand": brand_dict,
        "cultivos": cultivos_list,
        "sede": sede_dict,
        "gobernanza": gob_dict,
        "jornadas_laborales": jornadas_list,
        "tablas_ssot": tablas_ssot,
        "config_capacidad": cfg,
        "usuarios": usuarios,
        "roles_disponibles": roles_db,
        "maestros": {
            "total_variedades": db.query(Variedad).count(),
            "total_siembras": db.query(Siembra).count(),
            "total_pedidos": db.query(PedidoConsolidado).count(),
        },
    })


@app.post("/api/parametrizacion/identidad")
def post_parametrizacion_identidad(payload: dict = Body(...), db: Session = Depends(get_db)):
    from app.models.config_models import TenantBrandConfig
    from app.core.cache_manager import invalidate_config_cache
    from app.services.auditoria_service import registrar_evento_auditoria

    b = db.query(TenantBrandConfig).first()
    if not b:
        raise HTTPException(status_code=404, detail="Configuración de marca no encontrada")
    for k in (
        "razon_social", "nombre_comercial", "app_title", "app_subtitle", "app_version",
        "monogram", "logo_path", "copyright_text", "unidad_area", "unidad_propagacion",
        "unidad_cosecha", "unidad_envase",
    ):
        if k in payload and payload[k] is not None:
            setattr(b, k, str(payload[k]))
    db.commit()
    invalidate_config_cache()
    registrar_evento_auditoria(db, *_current_actor(), f"Actualización Identidad y Marca ({b.nombre_comercial})")
    return _clean_val({"ok": True})


def _resolve_logo_path(raw_path: str | None) -> str | None:
    if not raw_path:
        return None
    if os.path.exists(raw_path):
        return raw_path
    from pathlib import Path
    from app.core.paths import get_resource_path
    cand = get_resource_path(Path(raw_path).name)
    return str(cand) if cand.exists() else None


@app.get("/api/brand")
def get_public_brand(db: Session = Depends(get_db)):
    from app.models.config_models import TenantBrandConfig

    b = db.query(TenantBrandConfig).first()
    if not b:
        return {"razon_social": "Empresa", "nombre_comercial": "Sede Principal", "app_title": "Planning S&OP", "app_subtitle": "Enterprise", "monogram": "SP", "logo_disponible": False, "logo_url": ""}
    resolved_logo = _resolve_logo_path(b.logo_path)
    has_logo = bool(resolved_logo)
    ver = int(os.path.getmtime(resolved_logo)) if resolved_logo else 0
    return _clean_val({
        "razon_social": b.razon_social,
        "nombre_comercial": b.nombre_comercial,
        "app_title": b.app_title,
        "app_subtitle": b.app_subtitle,
        "monogram": b.monogram,
        "logo_disponible": has_logo,
        "logo_url": f"/api/parametrizacion/logo?v={ver}" if has_logo else "",
    })


@app.get("/api/parametrizacion/logo")
def get_parametrizacion_logo(db: Session = Depends(get_db)):
    from fastapi.responses import FileResponse
    from app.models.config_models import TenantBrandConfig

    b = db.query(TenantBrandConfig).first()
    resolved_logo = _resolve_logo_path(b.logo_path) if b else None
    if not resolved_logo:
        raise HTTPException(status_code=404, detail="Logotipo no configurado")
    return FileResponse(resolved_logo)


@app.post("/api/parametrizacion/logo")
async def post_parametrizacion_logo(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    from app.models.config_models import TenantBrandConfig
    from app.core.cache_manager import invalidate_config_cache
    from app.services.auditoria_service import registrar_evento_auditoria

    fname = (file.filename or "logo.png").lower()
    ext = os.path.splitext(fname)[1]
    if ext not in (".png", ".jpg", ".jpeg", ".webp", ".svg"):
        raise HTTPException(status_code=400, detail="Formato no soportado. Use .png, .jpg, .webp o .svg")
    content = await file.read()
    if not content or len(content) > 2 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Archivo vacío o supera 2 MB")

    from app.core.paths import get_data_dir
    data_dir = get_data_dir()
    for old_ext in (".png", ".jpg", ".jpeg", ".webp", ".svg"):
        old_p = data_dir / f"brand_logo{old_ext}"
        if old_p.exists():
            try:
                old_p.unlink()
            except Exception:
                pass

    dest_path = data_dir / f"brand_logo{ext}"
    with open(dest_path, "wb") as fh:
        fh.write(content)

    b = db.query(TenantBrandConfig).first()
    if not b:
        raise HTTPException(status_code=404, detail="Configuración de marca no encontrada")
    b.logo_path = str(dest_path).replace("\\", "/")
    db.commit()
    invalidate_config_cache()
    registrar_evento_auditoria(db, *_current_actor(), f"Carga Logotipo Corporativo ({file.filename})")
    return _clean_val({"ok": True, "logo_path": b.logo_path, "logo_disponible": True})


def _parse_num(val: Any, field: str, as_int: bool = False) -> Any:
    try:
        num = int(val) if as_int else float(val)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail=f"Valor numérico inválido para '{field}': {val!r}")
    if math.isnan(num) or math.isinf(num):
        raise HTTPException(status_code=400, detail=f"Valor no finito para '{field}'")
    return num


@app.post("/api/parametrizacion/cultivo")
def post_parametrizacion_cultivo(payload: dict = Body(...), db: Session = Depends(get_db)):
    from app.models.config_models import EspecieCultivoConfig
    from app.core.cache_manager import invalidate_config_cache
    from app.services.auditoria_service import registrar_evento_auditoria

    cid = payload.get("id")
    nombre = str(payload.get("nombre") or "").strip()
    if not nombre:
        raise HTTPException(status_code=400, detail="Nombre de cultivo requerido")
    c = db.query(EspecieCultivoConfig).filter(EspecieCultivoConfig.id == cid).first() if cid else None
    if not c:
        c = db.query(EspecieCultivoConfig).filter(EspecieCultivoConfig.nombre.ilike(nombre)).first()
    if not c:
        c = EspecieCultivoConfig(nombre=nombre)
        db.add(c)
    c.nombre = nombre
    if "color_hex" in payload: c.color_hex = str(payload["color_hex"])
    if "activa" in payload: c.activa = bool(payload["activa"])
    for fk in ("densidad_estandar", "densidad_ponderada_plantas", "densidad_ponderada_esquejes", "bandejas_por_cama", "alpha_calibrado"):
        if fk in payload and payload[fk] is not None:
            setattr(c, fk, _parse_num(payload[fk], fk))
    for ik in ("cavidades_por_bandeja", "dias_ciclo", "semanas_a_cosecha", "dia_pico", "dias_desbotone", "semanas_enraizamiento"):
        if ik in payload and payload[ik] is not None:
            setattr(c, ik, _parse_num(payload[ik], ik, as_int=True))
    db.commit()
    invalidate_config_cache()
    registrar_evento_auditoria(db, *_current_actor(), f"Actualización cultivo '{c.nombre}'")
    return _clean_val({"ok": True, "id": c.id})


@app.delete("/api/parametrizacion/cultivo/{cultivo_id}")
def delete_parametrizacion_cultivo(cultivo_id: int, db: Session = Depends(get_db)):
    from app.models.config_models import EspecieCultivoConfig
    from app.core.cache_manager import invalidate_config_cache
    from app.services.auditoria_service import registrar_evento_auditoria

    c = db.query(EspecieCultivoConfig).filter(EspecieCultivoConfig.id == cultivo_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Cultivo no encontrado")
    cnt_vars = db.query(Variedad).filter(Variedad.flor.ilike(c.nombre)).count()
    if cnt_vars > 0:
        raise HTTPException(status_code=400, detail=f"No se puede eliminar '{c.nombre}': tiene {cnt_vars} variedad(es) asociada(s)")
    nombre = c.nombre
    db.delete(c)
    db.commit()
    invalidate_config_cache()
    registrar_evento_auditoria(db, *_current_actor(), f"Eliminación cultivo '{nombre}'")
    return _clean_val({"ok": True, "nombre": nombre})


@app.post("/api/parametrizacion/sedes")
def post_parametrizacion_sede(payload: dict = Body(...), db: Session = Depends(get_db)):
    from app.models.config_models import SedeConfig
    from app.core.cache_manager import invalidate_config_cache
    from app.services.auditoria_service import registrar_evento_auditoria

    codigo = str(payload.get("codigo") or "").strip().upper()
    nombre = str(payload.get("nombre") or "").strip()
    if not codigo or not nombre:
        raise HTTPException(status_code=400, detail="Código y nombre de finca son requeridos")
    if db.query(SedeConfig).filter(SedeConfig.codigo == codigo).first():
        raise HTTPException(status_code=400, detail=f"Ya existe una finca con código '{codigo}'")

    base_s = db.query(SedeConfig).first()
    s = SedeConfig(
        codigo=codigo,
        nombre=nombre,
        municipio_ciudad=str(payload.get("municipio_ciudad") or (base_s.municipio_ciudad if base_s else "Chía, Cundinamarca")),
        timezone=str(payload.get("timezone") or (base_s.timezone if base_s else "America/Bogota")),
        camas_comerciales_actual=_parse_num(payload.get("camas_comerciales_actual", 0), "camas_comerciales_actual"),
        area_productiva_actual_m2=_parse_num(payload.get("area_productiva_actual_m2", 0), "area_productiva_actual_m2"),
        latitud=_parse_num(payload.get("latitud", base_s.latitud if base_s else 4.86), "latitud"),
        longitud=_parse_num(payload.get("longitud", base_s.longitud if base_s else -74.06), "longitud"),
    )
    db.add(s)
    db.commit()
    db.refresh(s)
    invalidate_config_cache()
    registrar_evento_auditoria(db, *_current_actor(), f"Creación finca '{s.codigo} - {s.nombre}'")
    return _clean_val({"ok": True, "id": s.id, "codigo": s.codigo, "nombre": s.nombre})


@app.post("/api/parametrizacion/infraestructura")
def post_parametrizacion_infraestructura(payload: dict = Body(...), db: Session = Depends(get_db)):
    from app.models.config_models import SedeConfig
    from app.core.cache_manager import invalidate_config_cache
    from app.services.auditoria_service import registrar_evento_auditoria

    s = db.query(SedeConfig).first()
    if not s:
        raise HTTPException(status_code=404, detail="Sede no encontrada")
    for fk in (
        "camas_comerciales_actual", "camas_comerciales_reducida", "camas_inv", "camas_reducidas",
        "area_productiva_actual_m2", "area_productiva_reducida_m2", "ancho_cama_m", "largo_cama_m",
        "area_neta_cama_m2", "meta_tallos_m2_anual", "plan_tallos_anual_default", "ciclos_anuales_promedio",
        "ocupacion_min_optima_pct", "ocupacion_max_optima_pct", "capacidad_techo_pct", "latitud", "longitud",
    ):
        if fk in payload and payload[fk] is not None:
            setattr(s, fk, _parse_num(payload[fk], fk))
    for ik in ("semana_corte_reduccion", "naves_reducidas"):
        if ik in payload and payload[ik] is not None:
            setattr(s, ik, _parse_num(payload[ik], ik, as_int=True))
    for sk in ("municipio_ciudad", "timezone"):
        if sk in payload and payload[sk] is not None:
            setattr(s, sk, str(payload[sk]))
    db.commit()
    invalidate_config_cache()
    registrar_evento_auditoria(db, *_current_actor(), f"Actualización Infraestructura sede {s.codigo}")
    return _clean_val({"ok": True})


@app.post("/api/parametrizacion/mano-obra")
def post_parametrizacion_mano_obra(payload: dict = Body(...), db: Session = Depends(get_db)):
    from app.models.config_models import OperacionGobernanzaConfig
    from app.core.cache_manager import invalidate_config_cache
    from app.services.auditoria_service import registrar_evento_auditoria

    g = db.query(OperacionGobernanzaConfig).first()
    if not g:
        raise HTTPException(status_code=404, detail="Gobernanza no encontrada")
    for fk in (
        "jornada_prop_estandar_h", "jornada_prop_temporada_h", "jornada_corte_estandar_h", "jornada_corte_temporada_h",
        "rend_prop_normal", "rend_prop_refuerzo", "rend_prop_aprendizaje", "rend_siembra_campo",
    ):
        if fk in payload and payload[fk] is not None:
            setattr(g, fk, _parse_num(payload[fk], fk))
    db.commit()
    invalidate_config_cache()
    registrar_evento_auditoria(db, *_current_actor(), "Actualización Jornadas y Rendimientos")
    return _clean_val({"ok": True})


@app.post("/api/parametrizacion/gobernanza")
def post_parametrizacion_gobernanza(payload: dict = Body(...), db: Session = Depends(get_db)):
    from app.models.config_models import OperacionGobernanzaConfig
    from app.core.cache_manager import invalidate_config_cache
    from app.services.auditoria_service import registrar_evento_auditoria

    g = db.query(OperacionGobernanzaConfig).first()
    if not g:
        raise HTTPException(status_code=404, detail="Gobernanza no encontrada")
    for ik in ("horizonte_corto_plazo_semanas", "horizonte_mediano_plazo_semanas", "horizonte_largo_plazo_semanas", "semanas_piedra", "iteraciones_calibracion"):
        if ik in payload and payload[ik] is not None:
            setattr(g, ik, _parse_num(payload[ik], ik, as_int=True))
    for fk in ("buffer_cap_pct", "tolerancia_cancelacion_pct", "umbral_diferencia_despreciable", "minimo_compensacion_esquejes", "alpha_global_default", "meta_wape_pct"):
        if fk in payload and payload[fk] is not None:
            setattr(g, fk, _parse_num(payload[fk], fk))
    db.commit()
    invalidate_config_cache()
    registrar_evento_auditoria(db, *_current_actor(), "Actualización Reglas de Gobernanza S&OP")
    return _clean_val({"ok": True})


@app.get("/api/parametrizacion/backup")
def get_parametrizacion_backup():
    from fastapi.responses import FileResponse
    from app.core.paths import get_db_path
    db_path = get_db_path()
    if not db_path.exists():
        raise HTTPException(status_code=404, detail="Base de datos no encontrada")
    return FileResponse(str(db_path), media_type="application/octet-stream", filename="planeacion_backup.db")


@app.get("/api/usuarios")
def get_usuarios_rbac(db: Session = Depends(get_db)):
    from app.models.models import RolPermiso
    from app.core.auth import ALL_SOP_MODULES

    from app.models.config_models import SedeConfig

    actor_u = db.query(Usuario).filter(Usuario.username == _current_actor()[0]).first()
    actor_rol = str(getattr(actor_u, "rol", "") or "").lower().strip()
    actor_is_super = actor_rol in ("super admin", "superadmin", "super administrador")
    actor_sede = str(getattr(actor_u, "sede_codigo", "ALL") or "ALL").upper()

    sedes = [{"codigo": s.codigo, "nombre": s.nombre} for s in db.query(SedeConfig).order_by(SedeConfig.id.asc()).all()]
    q_users = db.query(Usuario).order_by(Usuario.id.asc()).all()
    usuarios = []
    for u in q_users:
        u_rol = str(getattr(u, "rol", "Operador"))
        u_sede = str(getattr(u, "sede_codigo", "ALL") or "ALL").upper()
        if not actor_is_super:
            if "super" in u_rol.lower():
                continue
            if actor_sede != "ALL" and u_sede not in (actor_sede, "ALL"):
                continue
        usuarios.append({
            "id": u.id,
            "username": u.username,
            "nombre": getattr(u, "nombre_completo", None) or u.username,
            "email": getattr(u, "email", "") or "",
            "rol": u_rol,
            "sede_codigo": u_sede,
            "activo": bool(getattr(u, "activo", True)),
        })
    roles = []
    for r in db.query(RolPermiso).order_by(RolPermiso.id.asc()).all():
        try:
            mods = json.loads(r.modulos_json or "[]")
        except Exception as exc:
            logger.warning("Error parseando modulos_json para rol '%s': %s", r.nombre, exc)
            mods = []
        roles.append({
            "id": r.id,
            "nombre": r.nombre,
            "descripcion": r.descripcion or "",
            "modulos": mods,
            "es_sistema": bool(r.es_sistema),
        })
    df_aud = obtener_historial_auditoria(db)
    auditoria = []
    if isinstance(df_aud, pd.DataFrame) and not df_aud.empty:
        for _, r in df_aud.head(120).iterrows():
            auditoria.append({
                "id": r.get("ID"),
                "usuario": r.get("Usuario", "-"),
                "nombre": r.get("Nombre", "-"),
                "rol": r.get("Rol Asignado", "-"),
                "evento": r.get("Evento Registrado", "-"),
                "fecha_hora": r.get("Fecha y Hora", "-"),
                "origen": r.get("Terminal / Origen", "-"),
            })
    return _clean_val({
        "usuarios": usuarios,
        "roles": roles,
        "sedes": sedes,
        "modulos_disponibles": list(ALL_SOP_MODULES),
        "auditoria": auditoria,
    })


@app.post("/api/usuarios/rol")
def post_usuarios_rol(payload: dict = Body(...), db: Session = Depends(get_db)):
    from app.core.auth import guardar_rol_rbac
    from app.services.auditoria_service import registrar_evento_auditoria

    nombre = str(payload.get("nombre") or "").strip()
    descripcion = str(payload.get("descripcion") or "").strip()
    modulos = payload.get("modulos") or []
    es_nuevo = bool(payload.get("es_nuevo", False))
    ok, msg = guardar_rol_rbac(db, nombre=nombre, modulos=modulos, descripcion=descripcion, es_nuevo=es_nuevo)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    registrar_evento_auditoria(db, *_current_actor(), f"Permisos RBAC guardados para rol '{nombre}'")
    return _clean_val({"ok": True, "mensaje": msg})


@app.delete("/api/usuarios/rol/{nombre}")
def delete_usuarios_rol(nombre: str, db: Session = Depends(get_db)):
    from app.core.auth import eliminar_rol_rbac
    from app.services.auditoria_service import registrar_evento_auditoria

    ok, msg = eliminar_rol_rbac(db, nombre)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    registrar_evento_auditoria(db, *_current_actor(), f"Rol RBAC eliminado: '{nombre}'")
    return _clean_val({"ok": True, "mensaje": msg})


@app.post("/api/parametrizacion/usuarios")
def post_parametrizacion_usuario(payload: dict = Body(...), db: Session = Depends(get_db)):
    from app.core.auth import hash_password, validate_password_strength, validate_username
    from app.services.auditoria_service import registrar_evento_auditoria

    username = str(payload.get("username") or "").strip().lower()
    nombre = str(payload.get("nombre_completo") or username).strip()
    email = str(payload.get("email") or "").strip()
    rol = str(payload.get("rol") or "Operador").strip()
    actor_u = db.query(Usuario).filter(Usuario.username == _current_actor()[0]).first()
    actor_is_super = str(getattr(actor_u, "rol", "") or "").lower().strip() in ("super admin", "superadmin", "super administrador")
    if not actor_is_super:
        if "super" in rol.lower():
            raise HTTPException(status_code=403, detail="Solo Super Admin puede asignar el rol Super Admin")
        actor_sede = str(getattr(actor_u, "sede_codigo", "ALL") or "ALL").upper()
        sede_codigo = actor_sede if actor_sede != "ALL" else str(payload.get("sede_codigo") or "ALL").strip().upper()
    else:
        sede_codigo = "ALL" if "super" in rol.lower() else str(payload.get("sede_codigo") or "ALL").strip().upper()
    password = str(payload.get("password") or "").strip()
    ok_u, msg_u = validate_username(username)
    if not ok_u:
        raise HTTPException(status_code=400, detail=msg_u)
    ok_p, msg_p = validate_password_strength(password)
    if not ok_p:
        raise HTTPException(status_code=400, detail=msg_p)
    if db.query(Usuario).filter(Usuario.username == username).first():
        raise HTTPException(status_code=400, detail=f"El usuario '{username}' ya existe")

    u = Usuario(
        username=username,
        nombre_completo=nombre,
        email=email or f"{username}@flores.com",
        password_hash=hash_password(password),
        rol=rol,
        sede_codigo=sede_codigo,
        activo=True,
        creado_en=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    )
    db.add(u)
    db.commit()
    db.refresh(u)
    registrar_evento_auditoria(db, *_current_actor(), f"Creación de usuario '{u.username}' ({u.rol})")
    return _clean_val({"ok": True, "id": u.id, "username": u.username})


@app.patch("/api/parametrizacion/usuarios/{user_id}")
def patch_parametrizacion_usuario(user_id: int, payload: dict = Body(...), db: Session = Depends(get_db)):
    from app.core.auth import hash_password, validate_password_strength
    from app.services.auditoria_service import registrar_evento_auditoria

    u = db.query(Usuario).filter(Usuario.id == user_id).first()
    if not u:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    actor_u = db.query(Usuario).filter(Usuario.username == _current_actor()[0]).first()
    actor_is_super = str(getattr(actor_u, "rol", "") or "").lower().strip() in ("super admin", "superadmin", "super administrador")
    if not actor_is_super and "super" in str(u.rol or "").lower():
        raise HTTPException(status_code=403, detail="Solo Super Admin puede modificar una cuenta Super Admin")
    changes = []
    if "rol" in payload and payload["rol"]:
        new_rol = str(payload["rol"]).strip()
        if not actor_is_super and "super" in new_rol.lower():
            raise HTTPException(status_code=403, detail="Solo Super Admin puede asignar el rol Super Admin")
        u.rol = new_rol
        if "super" in u.rol.lower():
            u.sede_codigo = "ALL"
        changes.append(f"rol={u.rol}")
    if "sede_codigo" in payload and payload["sede_codigo"] is not None:
        if not actor_is_super:
            raise HTTPException(status_code=403, detail="Solo Super Admin puede reasignar fincas")
        u.sede_codigo = "ALL" if "super" in str(u.rol).lower() else str(payload["sede_codigo"]).strip().upper()
        changes.append(f"finca={u.sede_codigo}")
    if "activo" in payload and payload["activo"] is not None:
        u.activo = bool(payload["activo"])
        changes.append(f"activo={u.activo}")
    if "nombre_completo" in payload and payload["nombre_completo"]:
        u.nombre_completo = str(payload["nombre_completo"]).strip()
    if "password" in payload and str(payload["password"] or "").strip():
        new_pwd = str(payload["password"]).strip()
        ok_p, msg_p = validate_password_strength(new_pwd)
        if not ok_p:
            raise HTTPException(status_code=400, detail=msg_p)
        u.password_hash = hash_password(new_pwd)
        changes.append("clave restablecida")
    db.commit()
    if changes:
        registrar_evento_auditoria(db, *_current_actor(), f"Actualización usuario '{u.username}': {', '.join(changes)}")
    return _clean_val({"ok": True, "id": u.id, "rol": u.rol, "activo": bool(u.activo)})


@app.post("/api/capacidad/cama/estado")
def post_capacidad_cama_estado(payload: dict = Body(...), db: Session = Depends(get_db)):
    cama_id = str(payload.get("cama_id", "")).strip()
    activa = bool(payload.get("activa", True))
    semana_baja = str(payload.get("semana_baja", "") or "")
    if not cama_id:
        raise HTTPException(status_code=400, detail="cama_id es requerido")
    res = actualizar_cama_maestro(db, cama_id=cama_id, activa=activa, semana_baja=semana_baja)
    return _clean_val({"ok": True, "resultado": res})


@app.post("/api/capacidad/nave/baja")
def post_capacidad_nave_baja(payload: dict = Body(...), db: Session = Depends(get_db)):
    bloque = str(payload.get("bloque", "")).strip()
    nave = str(payload.get("nave", "")).strip()
    semana_baja = str(payload.get("semana_baja", "S202648")).strip()
    if not bloque or not nave:
        raise HTTPException(status_code=400, detail="bloque y nave son requeridos")
    res = marcar_nave_baja_maestro(db, bloque=bloque, nave=nave, semana_baja=semana_baja)
    return _clean_val({"ok": True, "resultado": res})


def _fecha_iso(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, datetime):
        return val.date().isoformat()
    if isinstance(val, date):
        return val.isoformat()
    return str(val).split()[0][:10]


def _filtrar_cedulas(
    db: Session,
    bloque: Optional[str] = None,
    variedad: Optional[str] = None,
    q: Optional[str] = None,
    fecha_desde: Optional[str] = None,
    fecha_hasta: Optional[str] = None,
) -> list[dict]:
    from app.services.cedula_service import obtener_cedulas_inventario_vivo

    todas = obtener_cedulas_inventario_vivo(db)
    filtradas = todas
    if bloque:
        filtradas = [c for c in filtradas if str(c.get("bloque", "")) == bloque]
    if variedad:
        filtradas = [c for c in filtradas if str(c.get("variedad", "")) == variedad]
    if q:
        ql = q.strip().lower()
        filtradas = [
            c for c in filtradas
            if ql in str(c.get("concat", "")).lower()
            or ql in str(c.get("cama", "")).lower()
            or ql in str(c.get("variedad", "")).lower()
        ]
    if fecha_desde:
        filtradas = [c for c in filtradas if _fecha_iso(c.get("fecha_siembra")) >= fecha_desde]
    if fecha_hasta:
        filtradas = [c for c in filtradas if _fecha_iso(c.get("fecha_siembra")) <= fecha_hasta]
    return filtradas


def _obtener_meta_siembra() -> dict:
    import json
    from app.core.paths import get_data_dir, get_db_path
    meta_path = get_data_dir() / "siembra_upload_meta.json"
    if meta_path.exists():
        try:
            with open(meta_path, "r", encoding="utf-8") as fh:
                return json.load(fh)
        except Exception:
            pass
    db_path = get_db_path()
    ts = datetime.fromtimestamp(db_path.stat().st_mtime).strftime("%Y-%m-%d %H:%M") if db_path.exists() else "-"
    return {"archivo": "Base SSOT (Siembra Actual)", "fecha_carga": ts}


@app.get("/api/capacidad/cedulas")
def get_capacidad_cedulas(
    bloque: Optional[str] = Query(None),
    variedad: Optional[str] = Query(None),
    q: Optional[str] = Query(None),
    fecha_desde: Optional[str] = Query(None),
    fecha_hasta: Optional[str] = Query(None),
    reciente_default: bool = Query(False),
    db: Session = Depends(get_db),
):
    from datetime import timedelta
    from app.services.cedula_service import generar_cedula_html_card, obtener_cedulas_inventario_vivo

    todas = obtener_cedulas_inventario_vivo(db)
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

    filtradas = todas
    if bloque and bloque.lower() not in ("todos", "todas"):
        filtradas = [c for c in filtradas if str(c.get("bloque", "")).strip() == str(bloque).strip()]
    if variedad and variedad.lower() not in ("todos", "todas"):
        filtradas = [c for c in filtradas if str(c.get("variedad", "")).strip().lower() == str(variedad).strip().lower()]
    if q and q.strip():
        qn = q.strip().lower()
        filtradas = [
            c for c in filtradas
            if qn in str(c.get("concat", "")).lower()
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

    bloques = sorted({str(c["bloque"]) for c in todas if c.get("bloque")})
    variedades = sorted({str(c["variedad"]) for c in todas if c.get("variedad")})
    meta_s = _obtener_meta_siembra()
    return _clean_val({
        "total": len(filtradas),
        "total_inventario": len(todas),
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
    })


@app.post("/api/capacidad/cedulas/pdf")
def post_capacidad_cedulas_pdf(
    payload: dict = Body(default={}),
    db: Session = Depends(get_db),
):
    from app.services.cedula_service import generar_pdf_cedulas_rollo

    filtradas = _filtrar_cedulas(
        db,
        bloque=payload.get("bloque") or None,
        variedad=payload.get("variedad") or None,
        q=payload.get("q") or None,
        fecha_desde=payload.get("fecha_desde") or None,
        fecha_hasta=payload.get("fecha_hasta") or None,
    )
    if not filtradas:
        raise HTTPException(status_code=400, detail="No hay cédulas para los filtros seleccionados.")
    pdf_bytes = generar_pdf_cedulas_rollo(filtradas)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": "attachment; filename=Cedulas_Camas.pdf"},
    )


@app.post("/api/capacidad/siembra/upload")
async def post_capacidad_siembra_upload(file: UploadFile = File(...)):
    content = await file.read()
    try:
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True)
        sheets = wb.sheetnames
        wb.close()
        if "Export" not in sheets:
            raise HTTPException(status_code=400, detail="El archivo no contiene la hoja 'Export'.")
        from app.core.paths import get_data_dir
        data_dir = get_data_dir()
        siembra_path = data_dir / "Siembra Actual (16).xlsx"
        with open(siembra_path, "wb") as f:
            f.write(content)
        from app.services.ingestar_siembra_service import ingestar_siembra_actual
        ingestar_siembra_actual(str(siembra_path))
        with open(data_dir / "siembra_upload_meta.json", "w", encoding="utf-8") as fh:
            json.dump({"archivo": file.filename, "fecha_carga": datetime.now().strftime("%Y-%m-%d %H:%M")}, fh)
        return _clean_val({"ok": True, "archivo": file.filename})
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/parametrizacion/capacidad")
def post_parametrizacion_capacidad(payload: dict = Body(...), db: Session = Depends(get_db)):
    from app.services.auditoria_service import registrar_evento_auditoria

    cfg = obtener_config_capacidad(db=db)
    meta = cfg.get("meta_finca", {})
    for k in ("tallos_m2_anual", "ciclos_anuales_promedio", "ancho_cama_m", "largo_cama_m", "area_neta_cama_m2"):
        if k in payload and payload[k] is not None:
            meta[k] = float(payload[k])
    cfg["meta_finca"] = meta
    guardar_config_capacidad(cfg, db=db)
    registrar_evento_auditoria(
        db, *_current_actor(),
        f"Actualización parámetros finca: {meta.get('tallos_m2_anual')} t/m², cama {meta.get('area_neta_cama_m2')} m²",
    )
    return _clean_val({"ok": True, "config_capacidad": obtener_config_capacidad(db=db)})


@app.post("/api/parametrizacion/variedades/upload")
async def post_parametrizacion_variedades_upload(file: UploadFile = File(...), db: Session = Depends(get_db)):
    content = await file.read()
    buf = io.BytesIO(content)
    buf.name = file.filename or "variedades.xlsx"
    try:
        res = procesar_archivos_variedades([buf], db=db)
        return _clean_val({"ok": True, "archivo": file.filename, "resultado": res})
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/parametrizacion/siembras-historicas/upload")
async def post_parametrizacion_siembras_hist(file: UploadFile = File(...), db: Session = Depends(get_db)):
    content = await file.read()
    buf = io.BytesIO(content)
    buf.name = file.filename or "siembras_historicas.xlsx"
    try:
        res = importar_siembras_historicas_excel(buf, db=db)
        return _clean_val({"ok": True, "archivo": file.filename, "resultado": res})
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/parametrizacion/pedido/upload")
async def post_parametrizacion_pedido_upload(file: UploadFile = File(...)):
    from app.services.mva_service import sincronizar_pedido_consolidado_master
    from app.core.cache_manager import invalidate_all_sop_caches

    content = await file.read()
    buf = io.BytesIO(content)
    buf.name = file.filename or "PedidoConsolidado.xlsx"
    res = sincronizar_pedido_consolidado_master(buf)
    if res.get("status") != "success":
        raise HTTPException(status_code=400, detail=res.get("message", "Error procesando Pedido Consolidado"))
    invalidate_all_sop_caches()
    return _clean_val({"ok": True, "archivo": file.filename, "resultado": res})


# Servir frontend Angular compilado en producción (si existe dist/)
_ANGULAR_DIST = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "frontend-angular", "dist", "frontend-angular", "browser")
if os.path.isdir(_ANGULAR_DIST):
    from fastapi.responses import FileResponse as _SpaFileResponse

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_angular_spa(full_path: str):
        if full_path.startswith("api"):
            raise HTTPException(status_code=404, detail="Endpoint no encontrado")
        candidate = os.path.join(_ANGULAR_DIST, full_path)
        if full_path and os.path.isfile(candidate):
            return _SpaFileResponse(candidate)
        return _SpaFileResponse(os.path.join(_ANGULAR_DIST, "index.html"))
