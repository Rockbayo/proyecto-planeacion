"""
Módulo de Servicios de Corte Diario y Gestión Estacional (S&OP)
==============================================================
Encapsula toda la lógica de negocio, reglas agronómicas, cálculos laborales,
distribución porcentual (Hamilton/Hare) y consolidación de temporadas.
Desacoplado 100% de la capa de presentación visual (Streamlit).
"""

import math
import json
import logging
from datetime import date, timedelta
from typing import Dict, List, Tuple, Any, Optional
import pandas as pd

from app.services.enraizamiento_service import sumar_semanas_iso

logger = logging.getLogger(__name__)

# Nombres canónicos de los días de la semana (La semana operativa inicia el Domingo)
DIAS_SEMANA_NOMBRES = ["Domingo", "Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado"]

# Catálogo oficial de festivos en Colombia (2026 - 2027)
FESTIVOS_COLOMBIA = {
    # 2026
    "2026-01-01": "Año Nuevo",
    "2026-01-12": "Reyes Magos",
    "2026-03-23": "Día de San José",
    "2026-04-02": "Jueves Santo",
    "2026-04-03": "Viernes Santo",
    "2026-05-01": "Día del Trabajo",
    "2026-05-18": "Ascensión del Señor",
    "2026-06-08": "Corpus Christi",
    "2026-06-15": "Sagrado Corazón de Jesús",
    "2026-06-29": "San Pedro y San Pablo",
    "2026-07-20": "Día de la Independencia",
    "2026-08-07": "Batalla de Boyacá",
    "2026-08-17": "Asunción de la Virgen",
    "2026-10-12": "Día de la Raza",
    "2026-11-02": "Todos los Santos",
    "2026-11-16": "Independencia de Cartagena",
    "2026-12-08": "Inmaculada Concepción",
    "2026-12-25": "Navidad",
    # 2027
    "2027-01-01": "Año Nuevo",
    "2027-01-11": "Reyes Magos",
    "2027-03-22": "Día de San José",
    "2027-03-25": "Jueves Santo",
    "2027-03-26": "Viernes Santo",
    "2027-05-01": "Día del Trabajo",
    "2027-05-10": "Ascensión del Señor",
    "2027-05-31": "Corpus Christi",
    "2027-06-07": "Sagrado Corazón de Jesús",
    "2027-07-05": "San Pedro y San Pablo",
    "2027-07-20": "Día de la Independencia",
    "2027-08-07": "Batalla de Boyacá",
    "2027-08-16": "Asunción de la Virgen",
    "2027-10-18": "Día de la Raza",
    "2027-11-01": "Todos los Santos",
    "2027-11-15": "Independencia de Cartagena",
    "2027-12-08": "Inmaculada Concepción",
    "2027-12-25": "Navidad"
}

# Jornadas Laborales Efectivas (con deducción de 30 min de almuerzo)
HORAS_BASE_ESTANDAR = {
    "Domingo": 0.0,
    "Lunes": 7.5,
    "Martes": 7.5,
    "Miércoles": 7.0,
    "Jueves": 7.5,
    "Viernes": 7.0,
    "Sábado": 5.0
}
TOTAL_HORAS_SEMANA_ESTANDAR = sum(HORAS_BASE_ESTANDAR.values())  # 41.5h efectivas

HORAS_BASE_TEMPORADA = {
    "Domingo": 5.0,
    "Lunes": 7.5,
    "Martes": 7.5,
    "Miércoles": 7.0,
    "Jueves": 7.5,
    "Viernes": 7.0,
    "Sábado": 5.0
}
TOTAL_HORAS_SEMANA_TEMPORADA = sum(HORAS_BASE_TEMPORADA.values())  # 46.5h efectivas

# Sincronización dinámica desde config_provider
try:
    from app.core.config_provider import get_config
    _cfg_corte = get_config()
    _fest = _cfg_corte.get_festivos()
    if _fest:
        FESTIVOS_COLOMBIA.update(_fest)
    TOTAL_HORAS_SEMANA_ESTANDAR = float(_cfg_corte.gobernanza.jornada_corte_estandar_h)
    TOTAL_HORAS_SEMANA_TEMPORADA = float(_cfg_corte.gobernanza.jornada_corte_temporada_h)
except Exception:
    pass

# Proporción de distribución de flor del sábado pre-temporada
SPLIT_SABADO_DEFAULT = {
    "Daisy": {"Viernes": 0.50, "Domingo": 0.50},
    "Cushion": {"Viernes": 0.30, "Domingo": 0.70},
    "Novelty": {"Viernes": 0.35, "Domingo": 0.65}
}


def cargar_config_temporadas(db: Any = None, especie_padre: Optional[str] = None) -> List[Dict[str, Any]]:
    """Carga la configuración oficial de temporadas desde la base de datos SQLite (sin fallback quemado)."""
    try:
        from app.core.config_provider import get_config
        cfg = get_config(db)
        temps = cfg.get_temporadas(especie_padre=especie_padre, db=db)
        return temps or []
    except Exception as e:
        logger.warning(f"Error cargando temporadas desde SQLite: {e}")
    return []


DEFAULT_TEMPORADAS: List[Dict[str, Any]] = [
    {"Temporada": "Fall", "Semana Inicio": 202632, "Semana Fin": 202646, "Domingo Activo": False},
    {"Temporada": "Navidad", "Semana Inicio": 202648, "Semana Fin": 202650, "Domingo Activo": False},
    {"Temporada": "San valentin", "Semana Inicio": 202703, "Semana Fin": 202705, "Domingo Activo": True, "Distribucion Sabado Previo": SPLIT_SABADO_DEFAULT},
    {"Temporada": "Madres", "Semana Inicio": 202715, "Semana Fin": 202717, "Domingo Activo": True, "Distribucion Sabado Previo": SPLIT_SABADO_DEFAULT},
    {"Temporada": "Summer", "Semana Inicio": 202719, "Semana Fin": 202731, "Domingo Activo": False},
]


def guardar_config_temporadas(records: List[Dict[str, Any]], db: Any = None) -> bool:
    """Guarda la configuración de temporadas directamente en la tabla SQLite operacion_gobernanza_config (SSOT)."""
    owns_db = False
    if db is None:
        from app.core.database import SessionLocal
        db = SessionLocal()
        owns_db = True
    try:
        from app.models.config_models import OperacionGobernanzaConfig
        from app.core.config_provider import invalidate_config_cache
        
        gob_row = db.query(OperacionGobernanzaConfig).first()
        if not gob_row:
            gob_row = OperacionGobernanzaConfig(id=1)
            db.add(gob_row)
        
        gob_row.temporadas_json = json.dumps(records, indent=4, ensure_ascii=False)
        db.commit()
        invalidate_config_cache()
        return True
    except Exception as e:
        db.rollback()
        logger.error(f"Error guardando temporadas en SQLite: {e}")
        raise e
    finally:
        if owns_db:
            db.close()


def restaurar_config_temporadas_estandar(db: Any = None) -> List[Dict[str, Any]]:
    """Restaura la configuración oficial de temporadas predeterminadas en SQLite (SSOT)."""
    default_seasons = [dict(item) for item in DEFAULT_TEMPORADAS]
    guardar_config_temporadas(default_seasons, db)
    return default_seasons


def detectar_festivos_semana(sem_str: str) -> List[Tuple[str, str, str]]:
    """
    Detecta festivos oficiales en Colombia para la semana operativa dada (Domingo a Sábado).
    Retorna lista de tuplas: (nombre_dia, nombre_festivo, fecha_str)
    """
    festivos = []
    try:
        s_clean = str(sem_str).split('.')[0].strip()
        y = int(s_clean[:4])
        w = int(s_clean[4:])
        lunes = date.fromisocalendar(y, w, 1)
        domingo = lunes - timedelta(days=1)
        for i, nom_dia in enumerate(DIAS_SEMANA_NOMBRES):
            curr = domingo + timedelta(days=i)
            curr_str = curr.strftime("%Y-%m-%d")
            if curr_str in FESTIVOS_COLOMBIA:
                festivos.append((nom_dia, FESTIVOS_COLOMBIA[curr_str], curr_str))
    except Exception as e:
        logger.warning(f"Error detectando festivos para {sem_str}: {e}")
    return festivos


def ajustar_porcentajes_enteros(pct_dict: Dict[str, float]) -> Dict[str, int]:
    """
    Ajusta una distribución de porcentajes a números enteros de modo que
    la suma sea EXACTAMENTE 100%, utilizando el método del residuo mayor (Hamilton/Hare).
    """
    dias_activos = [d for d, v in pct_dict.items() if v > 0]
    if not dias_activos:
        return {d: 0 for d in pct_dict}
    floors = {d: int(math.floor(pct_dict[d])) for d in dias_activos}
    remainders = {d: pct_dict[d] - floors[d] for d in dias_activos}
    suma_floors = sum(floors.values())
    faltante = 100 - suma_floors
    dias_ordenados = sorted(dias_activos, key=lambda d: remainders[d], reverse=True)
    resultado = {d: 0 for d in pct_dict}
    for d in dias_activos:
        resultado[d] = floors[d]
    for i in range(faltante):
        d = dias_ordenados[i % len(dias_ordenados)]
        resultado[d] += 1
    return resultado


def obtener_info_temporada(semana_target: str, saved_seasons: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Evalúa si la semana operativa corresponde a pre-temporada, inicio de temporada o temporada con domingo activo.
    """
    sem_tgt_clean = str(semana_target).split('.')[0].strip()
    sem_sig_clean = str(sumar_semanas_iso(sem_tgt_clean, 1))
    sem_prev_clean = str(sumar_semanas_iso(sem_tgt_clean, -1))

    s_pre = None
    s_ini = None
    es_temporada_domingo = False
    temporada_actual = None

    try:
        sem_tgt_int = int(sem_tgt_clean)
        for s in saved_seasons:
            ini = int(float(s.get("Semana Inicio", 0)))
            fin = int(float(s.get("Semana Fin", 0)))
            dom_act = s.get("Domingo Activo", False) or "valentin" in str(s.get("Temporada", "")).lower() or "madres" in str(s.get("Temporada", "")).lower()
            
            if int(sem_sig_clean) == ini and dom_act:
                s_pre = s
            if sem_tgt_int == ini and dom_act:
                s_ini = s
            if ini <= sem_tgt_int <= fin:
                temporada_actual = s.get("Temporada", "")
                if dom_act:
                    es_temporada_domingo = True
    except Exception as e:
        logger.warning(f"Error evaluando info de temporada: {e}")

    return {
        "semana_target": sem_tgt_clean,
        "sem_sig": sem_sig_clean,
        "sem_prev": sem_prev_clean,
        "s_pre": s_pre,
        "s_ini": s_ini,
        "es_temporada_domingo": es_temporada_domingo,
        "temporada_actual": temporada_actual
    }


def calcular_capacidad_laboral(
    info_temp: Dict[str, Any],
    dias_festivos: Optional[List[str]] = None
) -> Tuple[Dict[str, float], float, str]:
    """
    Determina las horas efectivas de labor por día considerando temporadas y festivos.
    Retorna (horas_dict, total_horas_efectivas, etiqueta_jornada)
    """
    s_pre = info_temp.get("s_pre")
    es_temporada_domingo = info_temp.get("es_temporada_domingo", False)

    if s_pre:
        horas = HORAS_BASE_ESTANDAR.copy()
        horas["Domingo"] = 0.0
        horas["Sábado"] = 0.0
        lbl_jornada = "Pre-Temporada • Sáb 0h"
    elif es_temporada_domingo:
        horas = HORAS_BASE_TEMPORADA.copy()
        lbl_jornada = "Temporada Pico (Dom Activo)"
    else:
        horas = HORAS_BASE_ESTANDAR.copy()
        lbl_jornada = "Jornada Estándar"

    if dias_festivos:
        for d_fest in dias_festivos:
            if d_fest in horas:
                horas[d_fest] = 0.0
        if not s_pre and not es_temporada_domingo:
            lbl_jornada += f" ({len(dias_festivos)} fest)"

    total_horas = sum(horas.values())
    return horas, total_horas, lbl_jornada


def calcular_distribucion_diaria_porcentual(
    info_temp: Dict[str, Any],
    horas: Dict[str, float],
    total_horas: float,
    flores_db: List[str]
) -> Tuple[Dict[str, Dict[str, int]], pd.DataFrame]:
    """
    Genera la tabla y configuración de porcentajes enteros exactos por tipo de flor (Daisy, Cushion, Novelty).
    Aplica el apriete de corte al viernes en semanas pre-temporada.
    """
    s_pre = info_temp.get("s_pre")
    tot_h_std = sum(HORAS_BASE_ESTANDAR.values()) or 41.5
    pct_sab_teorico = (HORAS_BASE_ESTANDAR.get("Sábado", 5.0) / tot_h_std) * 100.0

    config_diario = {}
    for flor in flores_db:
        if s_pre:
            split_cfg = s_pre.get("Distribucion Sabado Previo", {}).get(
                flor, SPLIT_SABADO_DEFAULT.get(flor, {"Viernes": 0.40, "Domingo": 0.60})
            )
            pct_v_sab = split_cfg["Viernes"] * pct_sab_teorico
            p_base = {
                d: (HORAS_BASE_ESTANDAR[d] / tot_h_std) * 100.0 if float(horas.get(d, 0.0) or 0.0) > 0 else 0.0
                for d in DIAS_SEMANA_NOMBRES
            }
            p_base["Sábado"] = 0.0
            if float(horas.get("Viernes", 0.0) or 0.0) > 0:
                p_base["Viernes"] += pct_v_sab
            p_base["Domingo"] = 0.0
            tot_p = sum(p_base.values())
            p_norm = {d: (val / tot_p * 100.0) if tot_p > 0 else 0.0 for d, val in p_base.items()}
            config_diario[flor] = ajustar_porcentajes_enteros(p_norm)
            config_diario[flor]["Total"] = sum(config_diario[flor].values())
        else:
            pct_base_raw = {dia: (h / total_horas * 100.0) if total_horas > 0 else 0.0 for dia, h in horas.items()}
            config_diario[flor] = ajustar_porcentajes_enteros(pct_base_raw)
            config_diario[flor]["Total"] = sum(config_diario[flor].values())

    df_config = pd.DataFrame(config_diario).T.reset_index().rename(columns={"index": "Flor"})
    cols_order = ["Flor"] + DIAS_SEMANA_NOMBRES + ["Total"]
    return config_diario, df_config[cols_order]


def generar_matriz_corte_diario(
    df_forecast: pd.DataFrame,
    semana_target: str,
    config_diario: Dict[str, Dict[str, int]]
) -> pd.DataFrame:
    """
    Desagrega los tallos semanales proyectados en tallos enteros diarios por variedad
    sin pérdida por redondeo (Hamilton/Hare).
    """
    if df_forecast.empty or semana_target not in df_forecast.columns:
        return pd.DataFrame()

    df_week = df_forecast[['Flor', 'Color', 'Variedad', semana_target]].copy()
    df_week = df_week[df_week[semana_target] > 0].reset_index(drop=True)
    if df_week.empty:
        return pd.DataFrame()

    default_pcts = config_diario.get('Daisy', {d: 0 for d in DIAS_SEMANA_NOMBRES})

    records_diarios = []
    for _, row in df_week.iterrows():
        flor = row['Flor']
        pcts_enteros = config_diario.get(flor, default_pcts)
        vol_semanal = int(round(row[semana_target]))

        tallos_floors = {d: int(math.floor(vol_semanal * (pcts_enteros[d] / 100.0))) for d in DIAS_SEMANA_NOMBRES}
        remainders = {d: (vol_semanal * (pcts_enteros[d] / 100.0)) - tallos_floors[d] for d in DIAS_SEMANA_NOMBRES}
        faltante = vol_semanal - sum(tallos_floors.values())
        dias_ord = sorted(DIAS_SEMANA_NOMBRES, key=lambda d: remainders[d], reverse=True)
        tallos_diarios = tallos_floors.copy()
        for i in range(faltante):
            tallos_diarios[dias_ord[i % len(dias_ord)]] += 1

        rec = {
            "Flor": flor,
            "Color": row['Color'],
            "Variedad": row['Variedad'],
            "Vol. Semanal": vol_semanal
        }
        rec.update(tallos_diarios)
        rec["Total Tallos"] = sum(tallos_diarios.values())
        records_diarios.append(rec)

    return pd.DataFrame(records_diarios)


def calcular_metricas_corte_diario(
    df_diario: pd.DataFrame,
    total_horas_efectivas: float,
    rendimiento_std: float = 250.0
) -> Dict[str, Any]:
    """Calcula las métricas e indicadores de rendimiento de corte de la semana."""
    if df_diario.empty:
        return {
            "tot_vol_sem": 0,
            "num_vars_act": 0,
            "ritmo_prom": 0,
            "dia_pico": "N/A",
            "vol_pico": 0,
            "pct_pico": 0.0,
            "dias_con_actividad": 0,
            "operarios_req": 0.0
        }

    tot_vol_sem = int(df_diario['Total Tallos'].sum())
    num_vars_act = len(df_diario)
    sumas_dias = {d: int(df_diario[d].sum()) for d in DIAS_SEMANA_NOMBRES}
    dias_con_corte = [d for d, v in sumas_dias.items() if v > 0]
    dias_con_actividad = len(dias_con_corte)
    ritmo_prom = int(round(tot_vol_sem / dias_con_actividad)) if dias_con_actividad > 0 else 0
    dia_pico = max(sumas_dias, key=sumas_dias.get) if dias_con_corte else "N/A"
    vol_pico = sumas_dias[dia_pico] if dia_pico != "N/A" else 0
    pct_pico = (vol_pico / tot_vol_sem * 100.0) if tot_vol_sem > 0 else 0.0
    operarios_req = (tot_vol_sem / (total_horas_efectivas * rendimiento_std)) if total_horas_efectivas > 0 else 0.0

    return {
        "tot_vol_sem": tot_vol_sem,
        "num_vars_act": num_vars_act,
        "ritmo_prom": ritmo_prom,
        "dia_pico": dia_pico,
        "vol_pico": vol_pico,
        "pct_pico": pct_pico,
        "dias_con_actividad": dias_con_actividad,
        "operarios_req": operarios_req
    }


def consolidar_balance_temporadas(
    df_forecast_52: pd.DataFrame,
    df_plan_app: pd.DataFrame,
    saved_seasons: List[Dict[str, Any]]
) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """
    Agrupa la oferta biológica de 52 semanas frente al Plan Aprobado por temporada.
    Retorna (df_res_seasons, kpis_temporadas_dict).
    """
    cols_hz = [col for col in df_forecast_52.columns if str(col).startswith('202')]
    df_proj_tot = df_forecast_52[cols_hz].sum()
    has_fc_flor = 'Flor' in df_forecast_52.columns

    plan_series_s = pd.Series(0.0, index=cols_hz)
    has_plan_flor = False
    col_cap_s = None
    col_flor_p = None
    if not df_plan_app.empty and 'Semana' in df_plan_app.columns:
        col_cap_s = 'Tallos a Producir (Capacidad)' if 'Tallos a Producir (Capacidad)' in df_plan_app.columns else 'Suma de Tallos'
        col_flor_p = next((c for c in ('Flor', 'Tipo_Flor', 'Tipo') if c in df_plan_app.columns), None)
        has_plan_flor = col_flor_p is not None
        if col_cap_s in df_plan_app.columns:
            df_plan_app['Sem_Clean'] = df_plan_app['Semana'].astype(str).str.split('.').str[0].str.strip()
            grp_plan = df_plan_app.groupby('Sem_Clean')[col_cap_s].sum()
            for c in cols_hz:
                c_clean = str(c).split('.')[0].strip()
                if c_clean in grp_plan.index:
                    plan_series_s[c] = grp_plan[c_clean]

    season_records = []
    semanas_cubiertas = set()

    for s in saved_seasons:
        s_name = s.get("Temporada", "Sin nombre")
        s_flor = str(s.get("Flor") or "Todas").strip() or "Todas"
        s_ini = int(float(s.get("Semana Inicio", 0)))
        s_fin = int(float(s.get("Semana Fin", 0)))

        sems_in_s = [
            c for c in cols_hz
            if s_ini <= int(float(str(c).split('.')[0].strip())) <= s_fin
        ]
        if s_flor.lower() in ("todas", "all"):
            semanas_cubiertas.update(sems_in_s)

        if s_flor.lower() not in ("todas", "all") and has_fc_flor:
            sub_fc = df_forecast_52[df_forecast_52['Flor'].astype(str).str.strip().str.lower() == s_flor.lower()]
            oferta_t = float(sub_fc[sems_in_s].sum().sum()) if (sems_in_s and not sub_fc.empty) else 0.0
        else:
            oferta_t = float(df_proj_tot[sems_in_s].sum()) if sems_in_s else 0.0

        if s_flor.lower() not in ("todas", "all") and has_plan_flor and col_cap_s in df_plan_app.columns:
            sub_pl = df_plan_app[df_plan_app[col_flor_p].astype(str).str.strip().str.lower() == s_flor.lower()]
            if sems_in_s and not sub_pl.empty:
                grp_sub = sub_pl.groupby('Sem_Clean')[col_cap_s].sum()
                demanda_t = float(sum(grp_sub.get(str(c).split('.')[0].strip(), 0.0) for c in sems_in_s))
            else:
                demanda_t = 0.0
        else:
            demanda_t = float(plan_series_s[sems_in_s].sum()) if sems_in_s else 0.0

        dif_t = oferta_t - demanda_t
        pct_t = (oferta_t / demanda_t * 100.0) if demanda_t > 0 else (100.0 if oferta_t > 0 else 0.0)

        season_records.append({
            "Temporada": s_name,
            "Flor": s_flor,
            "Semanas": f"{s_ini} - {s_fin}" if s_ini > 0 else "N/A",
            "Num Sem": len(sems_in_s),
            "Plan de Producción": demanda_t,
            "Oferta Biológica": oferta_t,
            "Diferencia": dif_t,
            "Cobertura %": pct_t
        })

    # Temporada Every Day (resto del año)
    sems_resto = [c for c in cols_hz if c not in semanas_cubiertas]
    if sems_resto:
        demanda_r = float(plan_series_s[sems_resto].sum())
        oferta_r = float(df_proj_tot[sems_resto].sum())
        dif_r = oferta_r - demanda_r
        pct_r = (oferta_r / demanda_r * 100.0) if demanda_r > 0 else (100.0 if oferta_r > 0 else 0.0)
        season_records.append({
            "Temporada": "Every Day",
            "Flor": "Todas",
            "Semanas": f"{len(sems_resto)} semanas",
            "Num Sem": len(sems_resto),
            "Plan de Producción": demanda_r,
            "Oferta Biológica": oferta_r,
            "Diferencia": dif_r,
            "Cobertura %": pct_r
        })

    df_res_seasons = pd.DataFrame(season_records)
    if df_res_seasons.empty:
        return df_res_seasons, {}

    tot_plan_all = float(df_res_seasons["Plan de Producción"].sum())
    tot_proj_all = float(df_res_seasons["Oferta Biológica"].sum())
    tot_dif_all = tot_proj_all - tot_plan_all
    tot_cob_all = (tot_proj_all / tot_plan_all * 100.0) if tot_plan_all > 0 else 100.0

    df_criticas = df_res_seasons[df_res_seasons["Temporada"] != "Every Day"]
    if not df_criticas.empty:
        min_row = df_criticas.sort_values(by="Diferencia").iloc[0]
        temp_critica = str(min_row["Temporada"])
        dif_critica = float(min_row["Diferencia"])
        pct_critica = float(min_row["Cobertura %"])
    else:
        temp_critica = "Ninguna"
        dif_critica = 0.0
        pct_critica = 100.0

    kpis = {
        "tot_plan_all": tot_plan_all,
        "tot_proj_all": tot_proj_all,
        "tot_dif_all": tot_dif_all,
        "tot_cob_all": tot_cob_all,
        "temp_critica": temp_critica,
        "dif_critica": dif_critica,
        "pct_critica": pct_critica
    }

    return df_res_seasons, kpis


def obtener_flores_activas_corte(db: Any = None) -> List[str]:
    """Retorna la lista ordenada de tipos de flor activos en SQLite (tabla variedades)."""
    from app.core.database import SessionLocal
    from app.models.models import Variedad
    close_sess = db is None
    session = db if db is not None else SessionLocal()
    try:
        filas = session.query(Variedad.flor).distinct().all()
        return sorted({str(f[0]).strip() for f in filas if f and f[0] and str(f[0]).strip()})
    except Exception as e:
        logger.error(f"Error consultando tipos de flor para corte diario: {e}")
        return []
    finally:
        if close_sess:
            session.close()
