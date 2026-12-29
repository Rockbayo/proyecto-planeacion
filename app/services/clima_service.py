# -*- coding: utf-8 -*-
"""
Servicio Climático Paramétrico y Multi-Sede (Open-Meteo API)
============================================================
Fase 3.0 — Etapa 2B (White-Label & Escalable):
1. Sincronización multi-sede incremental leyendo geolocalización de `sedes_config`.
2. Parametrización dinámica de temperatura base Grados-Día (`temp_base_gdd`) desde `operacion_gobernanza_config`.
3. Consultas 100% dinámicas sobre `clima_diario_sede` sin valores fijos ni literales.
4. Resiliencia ante contingencias de red (offline fallback) y persistencia relacional SQLite SSOT.
"""

import json
import logging
import urllib.request
import urllib.parse
from datetime import datetime, date, timedelta
from typing import Dict, Any, List, Optional

import pandas as pd
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.core.config_provider import get_config

logger = logging.getLogger(__name__)

FECHA_INICIO_HISTORICO_DEFAULT = "2025-05-01"


def sincronizar_clima_sede(sede_id: str = "CH", db: Optional[Session] = None) -> Dict[str, Any]:
    """
    Sincroniza de forma incremental los datos agroclimáticos para una sede específica en `clima_diario_sede`.
    - Consulta coordenadas (lat, lon, timezone) y temp_base_gdd dinámicamente desde la configuración.
    - Consulta Open-Meteo Archive API desde la última fecha registrada hasta ayer.
    - Consulta Open-Meteo Forecast API para los próximos 16 días.
    - Calcula GDD según la temperatura base del cultivo, radiación, precipitación, amplitud térmica.
    - Ejecuta UPSERT relacional en SQLite.
    """
    close_after = False
    if db is None:
        db = SessionLocal()
        close_after = True

    try:
        cfg = get_config()
        sede_cfg = cfg.get_sede(sede_id)
        lat = float(getattr(sede_cfg, 'latitud', 4.86) or 4.86)
        lon = float(getattr(sede_cfg, 'longitud', -74.06) or -74.06)
        tz_raw = str(getattr(sede_cfg, 'timezone', "America/Bogota") or "America/Bogota")
        tz_encoded = urllib.parse.quote(tz_raw)
        temp_base = float(getattr(cfg.gobernanza, 'temp_base_gdd', 10.0) or 10.0)

        # 1. Determinar última fecha histórica registrada para la sede
        sql_last = text("SELECT MAX(fecha) FROM clima_diario_sede WHERE sede_id = :sede AND tipo_dato = 'HISTORICO';")
        last_hist_fecha = db.execute(sql_last, {"sede": sede_id}).scalar()

        hoy = date.today()
        ayer = hoy - timedelta(days=1)

        if last_hist_fecha:
            dt_last = datetime.strptime(str(last_hist_fecha), "%Y-%m-%d").date()
            start_date_hist = (dt_last + timedelta(days=1)).strftime("%Y-%m-%d")
        else:
            start_date_hist = FECHA_INICIO_HISTORICO_DEFAULT

        end_date_hist = ayer.strftime("%Y-%m-%d")

        registros_historicos_nuevos = 0
        registros_pronostico_nuevos = 0

        upsert_clima_sql = text("""
        INSERT INTO clima_diario_sede 
        (sede_id, fecha, semana_iso, temp_max, temp_min, temp_media, gdd_base, radiacion_mj, precipitacion_mm, humedad_relativa, amplitud_termica, tipo_dato, fecha_sync)
        VALUES (:sede_id, :fecha, :semana_iso, :temp_max, :temp_min, :temp_media, :gdd_base, :radiacion_mj, :precipitacion_mm, :humedad_relativa, :amplitud_termica, :tipo_dato, CURRENT_TIMESTAMP)
        ON CONFLICT(sede_id, fecha) DO UPDATE SET
            semana_iso = excluded.semana_iso,
            temp_max = excluded.temp_max,
            temp_min = excluded.temp_min,
            temp_media = excluded.temp_media,
            gdd_base = excluded.gdd_base,
            radiacion_mj = excluded.radiacion_mj,
            precipitacion_mm = excluded.precipitacion_mm,
            humedad_relativa = excluded.humedad_relativa,
            amplitud_termica = excluded.amplitud_termica,
            tipo_dato = excluded.tipo_dato,
            fecha_sync = CURRENT_TIMESTAMP;
        """)

        # 2. Descargar histórico incremental si corresponde
        if start_date_hist <= end_date_hist:
            url_archive = (
                f"https://archive-api.open-meteo.com/v1/archive?"
                f"latitude={lat}&longitude={lon}&"
                f"start_date={start_date_hist}&end_date={end_date_hist}&"
                f"daily=temperature_2m_max,temperature_2m_min,shortwave_radiation_sum,precipitation_sum,relative_humidity_2m_mean&"
                f"timezone={tz_encoded}"
            )
            data_archive = _fetch_open_meteo_json(url_archive)
            if data_archive and "daily" in data_archive:
                batch_hist = _procesar_bloque_open_meteo(data_archive["daily"], tipo_dato="HISTORICO", sede_id=sede_id, temp_base=temp_base)
                if batch_hist:
                    db.execute(upsert_clima_sql, batch_hist)
                    registros_historicos_nuevos = len(batch_hist)

        # 3. Descargar pronóstico para los próximos 16 días
        url_forecast = (
            f"https://api.open-meteo.com/v1/forecast?"
            f"latitude={lat}&longitude={lon}&"
            f"daily=temperature_2m_max,temperature_2m_min,shortwave_radiation_sum,precipitation_sum,relative_humidity_2m_mean&"
            f"timezone={tz_encoded}&forecast_days=16"
        )
        data_forecast = _fetch_open_meteo_json(url_forecast)
        if data_forecast and "daily" in data_forecast:
            batch_fc = _procesar_bloque_open_meteo(data_forecast["daily"], tipo_dato="PRONOSTICO", sede_id=sede_id, temp_base=temp_base)
            if batch_fc:
                db.execute(upsert_clima_sql, batch_fc)
                registros_pronostico_nuevos = len(batch_fc)

        db.commit()

        resumen = obtener_resumen_clima_sede(sede_id=sede_id, db=db)
        return {
            "status": "success",
            "sede_id": sede_id,
            "municipio": getattr(sede_cfg, 'municipio_ciudad', 'Chía, Cundinamarca'),
            "registros_historicos_nuevos": registros_historicos_nuevos,
            "registros_pronostico_nuevos": registros_pronostico_nuevos,
            "total_dias_en_sqlite": resumen.get("total_dias", 0),
            "rango_fechas": f"{resumen.get('fecha_min')} a {resumen.get('fecha_max')}",
            "mensaje": f"Clima de {getattr(sede_cfg, 'municipio_ciudad', sede_id)} sincronizado: {registros_historicos_nuevos} días históricos y {registros_pronostico_nuevos} días pronosticados."
        }

    except Exception as e:
        if db:
            db.rollback()
        logger.warning(f"Advertencia en sincronización climática Open-Meteo (usando caché SQLite): {e}")
        resumen = obtener_resumen_clima_sede(sede_id=sede_id, db=db)
        return {
            "status": "offline_fallback",
            "sede_id": sede_id,
            "mensaje": f"Modo Offline activo: se utiliza histórico local de SQLite ({resumen.get('total_dias', 0)} días). Error: {e}",
            "total_dias_en_sqlite": resumen.get("total_dias", 0)
        }
    finally:
        if close_after:
            db.close()


def _fetch_open_meteo_json(url: str, timeout: int = 6) -> Optional[dict]:
    """Descarga JSON de Open-Meteo con timeout seguro."""
    req = urllib.request.Request(url, headers={"User-Agent": "Planning-SOP/4.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status == 200:
                return json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        logger.warning(f"Fallo en llamada a {url[:60]}...: {e}")
    return None


def _procesar_bloque_open_meteo(daily_dict: dict, tipo_dato: str, sede_id: str, temp_base: float) -> List[dict]:
    """Transforma el bloque daily de Open-Meteo a registros listos para SQL con temp_base dinámica."""
    times = daily_dict.get("time", [])
    t_maxs = daily_dict.get("temperature_2m_max", [])
    t_mins = daily_dict.get("temperature_2m_min", [])
    rads = daily_dict.get("shortwave_radiation_sum", [])
    rains = daily_dict.get("precipitation_sum", [])
    hums = daily_dict.get("relative_humidity_2m_mean", [])

    batch = []
    for i, t_str in enumerate(times):
        if not t_str:
            continue
        try:
            dt = datetime.strptime(str(t_str), "%Y-%m-%d").date()
            iso_y, iso_w, _ = dt.isocalendar()
            semana_iso = f"S{iso_y}{iso_w:02d}"
        except Exception:
            continue

        t_max = float(t_maxs[i]) if i < len(t_maxs) and t_maxs[i] is not None else 20.0
        t_min = float(t_mins[i]) if i < len(t_mins) and t_mins[i] is not None else 8.0
        t_med = (t_max + t_min) / 2.0
        gdd = max(0.0, t_med - temp_base)
        amp = max(0.0, t_max - t_min)

        rad = float(rads[i]) if i < len(rads) and rads[i] is not None else 16.0
        rain = float(rains[i]) if i < len(rains) and rains[i] is not None else 0.0
        hum = float(hums[i]) if i < len(hums) and hums[i] is not None else 75.0

        batch.append({
            "sede_id": sede_id,
            "fecha": str(t_str),
            "semana_iso": semana_iso,
            "temp_max": round(t_max, 2),
            "temp_min": round(t_min, 2),
            "temp_media": round(t_med, 2),
            "gdd_base": round(gdd, 2),
            "radiacion_mj": round(rad, 2),
            "precipitacion_mm": round(rain, 2),
            "humedad_relativa": round(hum, 2),
            "amplitud_termica": round(amp, 2),
            "tipo_dato": tipo_dato
        })
    return batch


def obtener_clima_semanal_sede(sede_id: str = "CH", db: Optional[Session] = None) -> pd.DataFrame:
    """
    Agrega por `semana_iso` las variables agroclimáticas clave desde `clima_diario_sede`:
    - gdd_semanal (suma)
    - radiacion_prom_mj (promedio)
    - lluvia_semanal_mm (suma)
    - humedad_prom_pct (promedio)
    - amplitud_termica (max(temp_max) - min(temp_min))
    - temp_media_semanal (promedio)
    """
    close_after = False
    if db is None:
        db = SessionLocal()
        close_after = True

    try:
        from datetime import date
        hoy_iso = date.today().isoformat()
        sql = text("""
        SELECT 
            semana_iso,
            SUM(gdd_base) as gdd_semanal,
            SUM(CASE WHEN fecha <= :hoy THEN gdd_base ELSE 0 END) as gdd_acum_hoy,
            SUM(CASE WHEN fecha <= :hoy THEN 1 ELSE 0 END) as dias_transcurridos,
            AVG(radiacion_mj) as radiacion_prom_mj,
            SUM(precipitacion_mm) as lluvia_semanal_mm,
            AVG(humedad_relativa) as humedad_prom_pct,
            (MAX(temp_max) - MIN(temp_min)) as amplitud_termica,
            AVG(temp_media) as temp_media_semanal,
            COUNT(*) as dias_con_dato
        FROM clima_diario_sede
        WHERE sede_id = :sede
        GROUP BY semana_iso
        ORDER BY semana_iso ASC;
        """)
        df = pd.read_sql(sql, db.bind, params={"sede": sede_id, "hoy": hoy_iso}, index_col="semana_iso")
        return df
    finally:
        if close_after:
            db.close()


def calcular_indicadores_calidad_clima(
    sede_id: str = "CH",
    db: Optional[Session] = None,
    dif_umbral_c: float = 12.0,
) -> Dict[str, Any]:
    """
    Calcula indicadores agronómicos de calidad y altura desde clima_diario_sede (CH-CAL-01):
    - Índice DLI / Relación Fototérmica últimas 4–5 semanas (35 días) -> riesgo de bajo calibre.
    - Índice DIF (amplitud térmica) últimas 3–4 semanas (28 días) -> alerta de elongación.
    """
    close_after = False
    if db is None:
        db = SessionLocal()
        close_after = True
    try:
        rows_35 = db.execute(
            text(
                "SELECT radiacion_mj, temp_media, temp_max, temp_min, amplitud_termica "
                "FROM clima_diario_sede WHERE sede_id = :sede "
                "ORDER BY fecha DESC LIMIT 35"
            ),
            {"sede": sede_id},
        ).fetchall()
        if not rows_35:
            return {
                "dli_exterior_mol": 0.0,
                "dli_invernadero_mol": 0.0,
                "relacion_fototermica": 0.0,
                "riesgo_calibre": "sin_datos",
                "riesgo_calibre_label": "Sin datos DLI",
                "dif_prom_c": 0.0,
                "dif_umbral_c": dif_umbral_c,
                "alerta_dif": False,
                "alerta_dif_label": "Sin datos DIF",
            }
        rads = [float(r[0]) for r in rows_35 if r[0] is not None and float(r[0]) > 0]
        tmeds = [
            float(r[1]) if r[1] is not None else ((float(r[2]) + float(r[3])) / 2.0)
            for r in rows_35
            if r[1] is not None or (r[2] is not None and r[3] is not None)
        ]
        rad_prom = float(sum(rads) / len(rads)) if rads else 0.0
        t_med = float(sum(tmeds) / len(tmeds)) if tmeds else 14.0
        dli_ext = round(rad_prom * 2.0, 1)
        dli_inv = round(dli_ext * 0.70, 1)
        rel_ft = round(dli_inv / max(1.0, t_med - 4.0), 2) if dli_inv > 0 else 0.0

        if dli_inv <= 0:
            riesgo_cal = "sin_datos"
            riesgo_lbl = "Sin datos DLI"
        elif dli_inv < 8.0 or rel_ft < 0.75:
            riesgo_cal = "alto"
            riesgo_lbl = "Riesgo bajo calibre"
        elif dli_inv < 10.5:
            riesgo_cal = "moderado"
            riesgo_lbl = "Calibre moderado"
        else:
            riesgo_cal = "optimo"
            riesgo_lbl = "Calibre óptimo"

        difs = []
        for r in rows_35[:28]:
            if r[4] is not None:
                difs.append(float(r[4]))
            elif r[2] is not None and r[3] is not None:
                difs.append(float(r[2]) - float(r[3]))
        dif_prom = round(sum(difs) / len(difs), 1) if difs else 0.0
        alerta_dif = bool(difs and dif_prom >= dif_umbral_c)
        dif_lbl = "Elongación alta (DIF)" if alerta_dif else ("DIF controlado" if difs else "Sin datos DIF")

        return {
            "dli_exterior_mol": dli_ext,
            "dli_invernadero_mol": dli_inv,
            "relacion_fototermica": rel_ft,
            "riesgo_calibre": riesgo_cal,
            "riesgo_calibre_label": riesgo_lbl,
            "dif_prom_c": dif_prom,
            "dif_umbral_c": dif_umbral_c,
            "alerta_dif": alerta_dif,
            "alerta_dif_label": dif_lbl,
        }
    finally:
        if close_after:
            db.close()


def obtener_metricas_semana_actual_clima(sede_id: str = "CH", db: Optional[Session] = None) -> Dict[str, Any]:
    """
    Consulta dinámicamente con SELECT sobre `clima_diario_sede` los indicadores de la última
    semana cerrada o en curso para renderizado 100% libre de hardcoding en M02.
    """
    close_after = False
    if db is None:
        db = SessionLocal()
        close_after = True

    try:
        cfg = get_config()
        sede_cfg = cfg.get_sede(sede_id)
        mun_txt = getattr(sede_cfg, 'municipio_ciudad', 'Chía, Cundinamarca') or 'Chía, Cundinamarca'
        lat = float(getattr(sede_cfg, 'latitud', 4.86) or 4.86)
        lon = float(getattr(sede_cfg, 'longitud', -74.06) or -74.06)

        sql = text("""
        SELECT 
            semana_iso,
            SUM(gdd_base) as gdd_sem,
            AVG(radiacion_mj) as rad_prom,
            SUM(precipitacion_mm) as lluvia_sem,
            AVG(humedad_relativa) as hum_prom,
            (MAX(temp_max) - MIN(temp_min)) as amp_term,
            MIN(fecha) as f_ini,
            MAX(fecha) as f_fin
        FROM clima_diario_sede
        WHERE sede_id = :sede
        GROUP BY semana_iso
        ORDER BY semana_iso DESC
        LIMIT 1;
        """)
        row = db.execute(sql, {"sede": sede_id}).fetchone()

        # Rango global de sincronización
        sql_range = text("SELECT MIN(fecha), MAX(fecha), COUNT(*) FROM clima_diario_sede WHERE sede_id = :sede;")
        r_range = db.execute(sql_range, {"sede": sede_id}).fetchone()

        if row and row[0]:
            cal_ind = calcular_indicadores_calidad_clima(sede_id=sede_id, db=db)
            return {
                "tiene_datos": True,
                "sede_id": sede_id,
                "municipio_ciudad": mun_txt,
                "coordenadas": f"{lat:.2f}° N, {lon:.2f}° W",
                "semana_iso": str(row[0]),
                "gdd_semanal": round(float(row[1] or 0.0), 1),
                "radiacion_prom_mj": round(float(row[2] or 0.0), 1),
                "lluvia_semanal_mm": round(float(row[3] or 0.0), 1),
                "humedad_prom_pct": round(float(row[4] or 0.0), 1),
                "amplitud_termica": round(float(row[5] or 0.0), 1),
                "fecha_min": str(r_range[0]) if r_range and r_range[0] else "N/D",
                "fecha_max": str(r_range[1]) if r_range and r_range[1] else "N/D",
                "total_dias": int(r_range[2]) if r_range and r_range[2] else 0,
                **cal_ind,
            }
        else:
            cal_ind = calcular_indicadores_calidad_clima(sede_id=sede_id, db=db)
            return {
                "tiene_datos": False,
                "sede_id": sede_id,
                "municipio_ciudad": mun_txt,
                "coordenadas": f"{lat:.2f}° N, {lon:.2f}° W",
                "semana_iso": "N/D",
                "gdd_semanal": 0.0,
                "radiacion_prom_mj": 0.0,
                "lluvia_semanal_mm": 0.0,
                "humedad_prom_pct": 0.0,
                "amplitud_termica": 0.0,
                "fecha_min": "N/D",
                "fecha_max": "N/D",
                "total_dias": 0,
                **cal_ind,
            }
    finally:
        if close_after:
            db.close()


def obtener_resumen_clima_sede(sede_id: str = "CH", db: Optional[Session] = None) -> Dict[str, Any]:
    """Retorna métricas generales agregadas del histórico en `clima_diario_sede`."""
    close_after = False
    if db is None:
        db = SessionLocal()
        close_after = True

    try:
        sql = text("""
        SELECT 
            MIN(fecha) as f_min,
            MAX(fecha) as f_max,
            COUNT(*) as tot_dias,
            AVG(gdd_base) as gdd_avg,
            AVG(radiacion_mj) as rad_avg,
            AVG(precipitacion_mm) as lluvia_avg
        FROM clima_diario_sede
        WHERE sede_id = :sede;
        """)
        row = db.execute(sql, {"sede": sede_id}).fetchone()
        if row and row[2] and row[2] > 0:
            return {
                "fecha_min": str(row[0]),
                "fecha_max": str(row[1]),
                "total_dias": int(row[2]),
                "gdd_promedio_dia": round(float(row[3] or 0.0), 2),
                "radiacion_prom_mj": round(float(row[4] or 0.0), 2),
                "lluvia_prom_dia": round(float(row[5] or 0.0), 2)
            }
        return {
            "fecha_min": None,
            "fecha_max": None,
            "total_dias": 0,
            "gdd_promedio_dia": 0.0,
            "radiacion_prom_mj": 0.0,
            "lluvia_prom_dia": 0.0
        }
    finally:
        if close_after:
            db.close()
