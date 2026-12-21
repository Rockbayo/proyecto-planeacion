"""Dependencias y utilidades compartidas de la capa REST API."""
from datetime import date, datetime
import json
import logging
import math
import os
from typing import Any, Optional
from contextvars import ContextVar
from fastapi import HTTPException
import numpy as np
import pandas as pd
from sqlalchemy.orm import Session
from app.services.clima_service import obtener_clima_semanal_sede
from app.services.ocupacion_service import obtener_resumen_maestro_camas

logger = logging.getLogger("sop.api")
_CURRENT_ACTOR: ContextVar[dict] = ContextVar("_CURRENT_ACTOR", default={"username": "admin", "nombre": "Administrador S&OP", "rol": "Administrador"})

def _current_actor() -> tuple[str, str, str]:
    u = _CURRENT_ACTOR.get()
    return (
        str(u.get("username") or "admin"),
        str(u.get("nombre") or "Administrador S&OP"),
        str(u.get("rol") or "Administrador"),
    )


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


_TEMP_ACTUAL_CACHE: dict[str, tuple[float, float]] = {}


def _obtener_temp_actual_live(sede_id: str, db: Session) -> Optional[float]:
    import time
    import urllib.request
    now = time.time()
    cached = _TEMP_ACTUAL_CACHE.get(sede_id)
    if cached and (now - cached[1]) < 600:
        return cached[0]
    lat, lon = 4.86, -74.06
    try:
        from app.models.config_models import SedeConfig
        s = db.query(SedeConfig).filter(SedeConfig.codigo == sede_id).first() or db.query(SedeConfig).first()
        if s:
            lat = float(getattr(s, "latitud", None) or 4.86)
            lon = float(getattr(s, "longitud", None) or -74.06)
    except Exception:
        pass
    try:
        url = f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}&current=temperature_2m&timezone=auto"
        with urllib.request.urlopen(url, timeout=1.5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            t_cur = data.get("current", {}).get("temperature_2m")
            if t_cur is not None:
                val = round(float(t_cur), 1)
                _TEMP_ACTUAL_CACHE[sede_id] = (val, now)
                return val
    except Exception:
        pass
    return cached[0] if cached else None


_CLIMA_SYNC_CACHE: dict[str, float] = {}


def _enriquecer_clima_semana_actual(clima: dict, sede_id: str, db: Session) -> dict:
    """Prioriza la semana ISO actual en el resumen climático y separa GDD acumulado a hoy vs proyección semanal."""
    import time
    t_med_fallback = None
    try:
        sem_act = _semana_actual_num()
        df_cl = obtener_clima_semanal_sede(sede_id=sede_id, db=db)
        idx_vals = [str(x).replace("S", "") for x in df_cl.index] if isinstance(df_cl, pd.DataFrame) and not df_cl.empty else []
        if sem_act not in idx_vals:
            now_ts = time.time()
            last_sync = _CLIMA_SYNC_CACHE.get(sede_id, 0.0)
            if (now_ts - last_sync) >= 900.0:
                _CLIMA_SYNC_CACHE[sede_id] = now_ts
                try:
                    from app.services.clima_service import sincronizar_clima_sede
                    sincronizar_clima_sede(sede_id=sede_id, db=db)
                    df_cl = obtener_clima_semanal_sede(sede_id=sede_id, db=db)
                    idx_vals = [str(x).replace("S", "") for x in df_cl.index] if isinstance(df_cl, pd.DataFrame) and not df_cl.empty else []
                except Exception:
                    pass
        if isinstance(df_cl, pd.DataFrame) and not df_cl.empty:
            if sem_act in idx_vals:
                row_cl = df_cl.iloc[idx_vals.index(sem_act)]
                clima["semana_iso"] = f"S{sem_act}"
            else:
                row_cl = df_cl.iloc[-1]
                last_idx = str(df_cl.index[-1])
                clima["semana_iso"] = last_idx if last_idx.startswith("S") else f"S{last_idx}"
            t_med = float(row_cl.get("temp_media_semanal", 15.0))
            t_med_fallback = round(t_med, 1)
            amp = float(row_cl.get("amplitud_termica", clima.get("amplitud_termica", 14.0)))
            if "gdd_semanal" in row_cl:
                clima["gdd_semanal"] = round(float(row_cl["gdd_semanal"]), 1)
            if "gdd_acum_hoy" in row_cl:
                clima["gdd_acum_hoy"] = round(float(row_cl["gdd_acum_hoy"]), 1)
            if "dias_transcurridos" in row_cl:
                clima["gdd_dias_transcurridos"] = int(row_cl["dias_transcurridos"] or 0)
            if "dias_con_dato" in row_cl:
                clima["gdd_dias_total"] = int(row_cl["dias_con_dato"] or 7)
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
    live_t = _obtener_temp_actual_live(sede_id, db)
    if live_t is not None:
        clima["temp_actual_c"] = live_t
    elif t_med_fallback is not None:
        clima["temp_actual_c"] = t_med_fallback
    return clima


def _resolve_logo_path(raw_path: str | None) -> str | None:
    if not raw_path:
        return None
    if os.path.exists(raw_path):
        return raw_path
    from pathlib import Path
    from app.core.paths import get_resource_path
    cand = get_resource_path(Path(raw_path).name)
    return str(cand) if cand.exists() else None


def _parse_num(val: Any, field: str, as_int: bool = False) -> Any:
    try:
        num = int(val) if as_int else float(val)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail=f"Valor numérico inválido para '{field}': {val!r}")
    if math.isnan(num) or math.isinf(num):
        raise HTTPException(status_code=400, detail=f"Valor no finito para '{field}'")
    return num


def _obtener_meta_siembra() -> dict:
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


