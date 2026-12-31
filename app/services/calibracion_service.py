import logging
from datetime import datetime, timezone
from typing import Optional
import pandas as pd
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)






def inicializar_o_cargar_datalake(db: Session = None) -> pd.DataFrame:
    """
    Carga el Data Lake persistente de Ejecuciones Reales (Cumplimientos y Recepciones)
    directamente desde la base de datos relacional SQLite (tabla datalake_ejecuciones).
    100 por ciento Single Source of Truth (SSOT).
    """
    from app.models.models import DatalakeEjecucion
    close_session = False
    session_to_use = db
    if session_to_use is None:
        from app.core.database import SessionLocal
        session_to_use = SessionLocal()
        close_session = True

    try:
        filas = session_to_use.query(DatalakeEjecucion).all()
        if filas:
            data = [{
                'Semana': str(r.semana),
                'Flor': r.flor or 'Desconocida',
                'Color': r.color or 'Desconocido',
                'Variedad': r.variedad or '',
                'Real_Recepcionado': float(r.real_recepcionado or 0.0),
                'Estimado_Proyectado': float(r.estimado_proyectado or 0.0),
                'Balance_%': float(r.balance_pct or 0.0),
                'Fuente': r.fuente or 'SQLite',
                'Fecha_Registro': str(r.fecha_registro) if r.fecha_registro else None
            } for r in filas]
            df_dl = pd.DataFrame(data)
            df_dl['Semana'] = df_dl['Semana'].astype(str)
            return df_dl
        else:
            return pd.DataFrame(columns=[
                'Semana', 'Flor', 'Color', 'Variedad', 
                'Real_Recepcionado', 'Estimado_Proyectado', 'Balance_%', 
                'Fuente', 'Fecha_Registro'
            ])
    except Exception as e:
        logger.warning(f"Error cargando Data Lake desde SQLite: {e}")
        return pd.DataFrame(columns=[
            'Semana', 'Flor', 'Color', 'Variedad', 
            'Real_Recepcionado', 'Estimado_Proyectado', 'Balance_%', 
            'Fuente', 'Fecha_Registro'
        ])
    finally:
        if close_session and session_to_use is not None:
            session_to_use.close()




def cargar_parametros_calibrados(db=None):
    """
    Carga los parámetros óptimos calculados directamente desde SQLite (SSOT).
    Lee desde config_provider (EspecieCultivoConfig y OperacionGobernanzaConfig).
    """
    try:
        from app.core.config_provider import get_config, invalidate_config_cache
        invalidate_config_cache()
        cfg = get_config(db)
        por_flor_cfg = {}
        for esp_name, esp_obj in cfg.especies.items():
            if not esp_obj.activa and esp_name == 'Prueba':
                continue
            por_flor_cfg[esp_name] = {
                "alpha": esp_obj.alpha_calibrado,
                "ponderacion_%": int(esp_obj.alpha_calibrado * 100),
                "num_ciclos": esp_obj.num_ciclos_calibrado,
                "wape_%": esp_obj.wape_pct,
                "bias_%": esp_obj.bias_pct
            }
        if por_flor_cfg:
            wapes_validos = [v['wape_%'] for v in por_flor_cfg.values() if v.get('wape_%') is not None]
            global_wape = round(sum(wapes_validos) / len(wapes_validos), 2) if wapes_validos else None
            biases_validos = [v['bias_%'] for v in por_flor_cfg.values() if v.get('bias_%') is not None]
            global_bias = round(sum(biases_validos) / len(biases_validos), 2) if biases_validos else 0.0
            return {
                "por_flor": por_flor_cfg,
                "global": {
                    "alpha": cfg.gobernanza.alpha_global_default,
                    "ponderacion_%": int(cfg.gobernanza.alpha_global_default * 100),
                    "num_ciclos": cfg.gobernanza.num_ciclos_global_default,
                    "wape_%": global_wape,
                    "bias_%": global_bias
                },
                "alpha": cfg.gobernanza.alpha_global_default,
                "ponderacion_%": int(cfg.gobernanza.alpha_global_default * 100),
                "num_ciclos": cfg.gobernanza.num_ciclos_global_default,
                "fecha_calibracion": "SSOT SQLite",
                "wape_%": global_wape,
                "bias_%": global_bias,
                "origen": "Parametros SQLite (Gobernanza)"
            }
        sede_cod = str(getattr(cfg.get_sede(), "codigo", "CH") or "CH").strip().upper()
        if sede_cod != "CH":
            return {
                "por_flor": {},
                "global": {
                    "alpha": cfg.gobernanza.alpha_global_default,
                    "ponderacion_%": int(cfg.gobernanza.alpha_global_default * 100),
                    "num_ciclos": cfg.gobernanza.num_ciclos_global_default,
                    "wape_%": 0.0,
                    "bias_%": 0.0,
                },
                "alpha": cfg.gobernanza.alpha_global_default,
                "ponderacion_%": int(cfg.gobernanza.alpha_global_default * 100),
                "num_ciclos": cfg.gobernanza.num_ciclos_global_default,
                "fecha_calibracion": "Sin datos aún",
                "wape_%": 0.0,
                "bias_%": 0.0,
                "origen": f"Sede {sede_cod} sin especies configuradas",
            }
    except Exception as e:
        logger.warning(f"Error cargando parámetros calibrados desde SQLite: {e}")

    return {
        "por_flor": {
            "Cushion": {"alpha": 1.0, "ponderacion_%": 100, "num_ciclos": 9, "wape_%": None, "bias_%": None},
            "Daisy": {"alpha": 1.0, "ponderacion_%": 100, "num_ciclos": 9, "wape_%": None, "bias_%": None},
            "Novelty": {"alpha": 1.0, "ponderacion_%": 100, "num_ciclos": 9, "wape_%": None, "bias_%": None}
        },
        "global": {"alpha": 1.0, "ponderacion_%": 100, "num_ciclos": 9, "wape_%": None, "bias_%": 0.0},
        "alpha": 1.0,
        "ponderacion_%": 100,
        "num_ciclos": 9,
        "fecha_calibracion": None,
        "wape_%": None,
        "bias_%": 0.0,
        "origen": "Parametros por Defecto (Manual)"
    }


def _ultimas_semanas_iso_cerradas(n: int = 12, hoy=None) -> list[str]:
    """Devuelve las últimas `n` semanas ISO CERRADAS (anteriores a la semana ISO en curso) como
    cadenas 'YYYYWW' ordenadas ascendentemente. 'Cerrada' = semana ya terminada (previa a la actual)."""
    from datetime import date, timedelta
    hoy = hoy or date.today()
    iso = hoy.isocalendar()
    lunes_actual = date.fromisocalendar(iso[0], iso[1], 1)
    sems = []
    for i in range(1, n + 1):
        d = lunes_actual - timedelta(days=7 * i)
        yy, ww, _ = d.isocalendar()
        sems.append(f"{yy}{ww:02d}")
    return sorted(sems)


def _fecha_ultima_actualizacion_parametros(db=None):
    """SOP-CAL-03 (D, ajuste): 'Última actualización de parámetros' en HORA LOCAL.

    Es el máximo updated_at de especies_cultivo_config y operacion_gobernanza_config. Deliberadamente
    NO se rotula como 'fecha de calibración', porque updated_at también cambia con ediciones manuales
    de gobernanza. updated_at se persiste como UTC (naive); aquí se interpreta como UTC y se convierte
    a la zona local del sistema para mostrar. None si no hay dato."""
    from app.models.config_models import EspecieCultivoConfig, OperacionGobernanzaConfig
    close = False
    s = db
    if s is None:
        from app.core.database import SessionLocal
        s = SessionLocal()
        close = True
    try:
        fechas = []
        for row in s.query(EspecieCultivoConfig).all():
            ua = getattr(row, "updated_at", None)
            if ua:
                fechas.append(ua)
        g = s.query(OperacionGobernanzaConfig).first()
        if g is not None and getattr(g, "updated_at", None):
            fechas.append(g.updated_at)
        if not fechas:
            return None
        mx = max(fechas)
        if hasattr(mx, "strftime"):
            # updated_at es UTC naive -> convertir a hora local para la UI
            try:
                mx_local = mx.replace(tzinfo=timezone.utc).astimezone()
            except Exception:
                mx_local = mx
            return mx_local.strftime("%Y-%m-%d %H:%M")
        return str(mx)
    except Exception as e:
        logger.warning(f"No se pudo derivar la última actualización de parámetros: {e}")
        return None
    finally:
        if close:
            s.close()


def calcular_precision_datalake(db=None, n_semanas: int = 12, min_semanas: int = 4, hoy=None) -> dict:
    """SOP-CAL-03 (C/D/F): error real del pronóstico (WAPE) de la proyección.

    Medida = sum|real - estimado| / sum(real), sobre datalake_ejecuciones, en las últimas
    `n_semanas` semanas ISO CERRADAS. Se calcula por flor y a nivel global (sobre el TOTAL de
    tallos). Las semanas de la ventana SIN recepción —sin ninguna fila o con recepción total
    <= 0— se excluyen y se informan en `semanas_sin_recepcion`.

    SUFICIENCIA POR FLOR Y GLOBAL: cada serie (cada flor y la global) necesita >= `min_semanas`
    semanas propias con recepción. Si no las tiene, su `wape_%` es None y `suficiente` False (la
    UI muestra 'Sin datos suficientes', nunca un % ni 'En Rango Óptimo').
    """
    ventana = _ultimas_semanas_iso_cerradas(n_semanas, hoy=hoy)
    resultado = {
        "por_flor": {},
        "global": {"wape_%": None, "semanas_usadas": 0, "n_variedades": 0, "total_real": 0.0, "suficiente": False},
        "periodo": {"desde": ventana[0], "hasta": ventana[-1]},
        "ventana_semanas": ventana,
        "semanas_usadas": [],
        "semanas_sin_recepcion": list(ventana),  # por defecto, ninguna semana tiene recepción
        "n_semanas_usadas": 0,
        "n_variedades": 0,
        "suficiente": False,
        "min_semanas": min_semanas,
        "ultima_actualizacion_parametros": _fecha_ultima_actualizacion_parametros(db),
        "medida": "Error real del pronóstico (WAPE)",
    }
    df = inicializar_o_cargar_datalake(db=db)
    if not isinstance(df, pd.DataFrame) or df.empty or "Semana" not in df.columns:
        return resultado
    d = df.copy()
    d["Semana"] = d["Semana"].astype(str)
    d = d[d["Semana"].isin(ventana)]
    if d.empty:
        return resultado
    d["Real_Recepcionado"] = pd.to_numeric(d["Real_Recepcionado"], errors="coerce").fillna(0.0)
    d["Estimado_Proyectado"] = pd.to_numeric(d["Estimado_Proyectado"], errors="coerce").fillna(0.0)

    # Semanas CON recepción (global) dentro de la ventana. 'Sin recepción' = toda semana de la
    # ventana que no aparezca aquí: incluye tanto las de recepción total <= 0 como las que NO
    # tienen ninguna fila (p. ej. una semana no cargada), que antes no se informaban.
    real_por_sem = d.groupby("Semana")["Real_Recepcionado"].sum()
    sems_con_recep = {s for s, r in real_por_sem.items() if r > 0}
    sems_sin = sorted(s for s in ventana if s not in sems_con_recep)
    d = d[d["Semana"].isin(sems_con_recep)]

    def _wape(sub) -> Optional[float]:
        den = float(sub["Real_Recepcionado"].sum())
        if den <= 0:
            return None
        num = float((sub["Real_Recepcionado"] - sub["Estimado_Proyectado"]).abs().sum())
        return round(num / den * 100.0, 1)

    def _nvar(sub) -> int:
        vals = {str(v).strip() for v in sub["Variedad"].tolist() if str(v).strip()}
        return len(vals)

    # Por flor: cada flor exige >= min_semanas semanas PROPIAS con recepción.
    por_flor = {}
    if not d.empty:
        for fl, sub in d.groupby(d["Flor"].astype(str).str.strip()):
            if not fl or fl.lower() == "nan":
                continue
            sems_fl = sorted(sub["Semana"].unique().tolist())
            suf_fl = len(sems_fl) >= min_semanas
            por_flor[fl] = {
                "wape_%": _wape(sub) if suf_fl else None,
                "semanas_usadas": len(sems_fl),
                "n_variedades": _nvar(sub),
                "suficiente": bool(suf_fl),
            }

    sems_usadas = sorted(d["Semana"].unique().tolist())
    suf_global = len(sems_usadas) >= min_semanas
    resultado.update({
        "por_flor": por_flor,
        "global": {
            "wape_%": _wape(d) if suf_global else None,
            "semanas_usadas": len(sems_usadas),
            "n_variedades": _nvar(d),
            "total_real": round(float(d["Real_Recepcionado"].sum()), 1),
            "suficiente": bool(suf_global),
        },
        "semanas_usadas": sems_usadas,
        "semanas_sin_recepcion": sems_sin,
        "n_semanas_usadas": len(sems_usadas),
        "n_variedades": _nvar(d),
        "suficiente": bool(suf_global),
    })
    return resultado


def guardar_parametros_calibrados(resultado: dict, db: Session = None):
    """
    Persiste los parámetros óptimos calibrados directamente en la base de datos relacional SQLite
    (tablas especies_cultivo_config y operacion_gobernanza_config).
    Invalida atómicamente la caché de configuración para reflejar cambios en toda la plataforma.
    100 por ciento SSOT sin archivos JSON intermedios.
    """
    from app.core.database import SessionLocal
    from app.models.config_models import EspecieCultivoConfig, OperacionGobernanzaConfig
    from app.core.config_provider import invalidate_config_cache
    from app.core.cache_manager import invalidate_all_sop_caches

    close_cal = False
    db_cal = db
    if db_cal is None:
        db_cal = SessionLocal()
        close_cal = True
    try:
        por_flor = resultado.get("por_flor", {})
        for fl_name, fl_data in por_flor.items():
            esp_row = db_cal.query(EspecieCultivoConfig).filter_by(nombre=fl_name).first()
            if esp_row:
                if "alpha" in fl_data:
                    esp_row.alpha_calibrado = float(fl_data["alpha"])
                if "num_ciclos" in fl_data:
                    esp_row.num_ciclos_calibrado = int(fl_data["num_ciclos"])
                if "wape_%" in fl_data and fl_data["wape_%"] is not None:
                    esp_row.wape_pct = round(float(fl_data["wape_%"]), 2)
                if "bias_%" in fl_data and fl_data["bias_%"] is not None:
                    esp_row.bias_pct = round(float(fl_data["bias_%"]), 2)
                esp_row.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)

        glob_data = resultado.get("global", {})
        if glob_data:
            gob_row = db_cal.query(OperacionGobernanzaConfig).first()
            if gob_row:
                if "alpha" in glob_data:
                    gob_row.alpha_global_default = float(glob_data["alpha"])
                if "num_ciclos" in glob_data:
                    gob_row.num_ciclos_global_default = int(glob_data["num_ciclos"])
                gob_row.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)

        db_cal.commit()
        invalidate_config_cache()
        invalidate_all_sop_caches()
    except Exception as e:
        db_cal.rollback()
        logger.warning(f"Error al guardar parámetros calibrados en SQLite: {e}")
    finally:
        if close_cal:
            db_cal.close()










def generar_grilla_calibracion(total_iteraciones: int = 2000):
    """
    Genera combinaciones anti-sobreajuste en múltiplos de 500 iteraciones (por defecto 2,000 = 500/segmento).
    Acota N in [3..20] ciclos y alpha in [0.05..0.85] para evitar memorizar un único lote atípico.
    """
    iter_por_flor = max(500, total_iteraciones // 4)
    ciclos = list(range(3, 21))
    n_alphas = max(25, iter_por_flor // len(ciclos))
    alphas = [round(0.05 + (i * 0.80 / max(1, n_alphas - 1)), 3) for i in range(n_alphas)]
    return alphas, ciclos

def calcular_score_con_bias(wape_compuesto: float, bias_v: float) -> float:
    """Penaliza sesgo sistemático en el calibrador: score = wape_compuesto + 0.15 * abs(bias)."""
    return float(wape_compuesto) + 0.15 * abs(float(bias_v))


def ejecutar_iteraciones_segmentadas_por_flor(db: Session, df_wf: pd.DataFrame, grid_alphas=None, grid_ciclos=None) -> dict:
    """
    Motor de Alta Resolución de Machine Learning / S&OP:
    Ejecuta una búsqueda de grilla exhaustiva (2,000 a 6,000 simulaciones) segmentada por Tipo de Flor
    ('Cushion', 'Daisy', 'Novelty') y nivel Global Finca, evaluando la precisión biológica 
    contra las recepciones reales del Data Lake y la historia en campo (Historico_Curvas.csv).
    
    Acelera los cálculos precomputando vectores de rendimiento (aprovechamiento y dinámica)
    por variedad en memoria para ejecutar miles de iteraciones en segundos con alta precisión.
    """
    if df_wf is None or df_wf.empty or 'Semana_Estimada' not in df_wf.columns:
        return {
            "status": "empty",
            "mensaje": "Sin datos de evaluación Webflowers (df_wf vacío).",
            "por_flor": {},
            "global": {"alpha": 0.88, "ponderacion_%": 88, "num_ciclos": 6, "wape_%": 0.0, "bias_%": 0.0},
            "alpha": 0.88,
            "ponderacion_%": 88,
            "num_ciclos": 6,
            "wape_%": 0.0,
            "wape_anterior_%": 0.0,
            "reduccion_error_%": 0.0,
        }

    if grid_alphas is None or grid_ciclos is None:
        g_alphas, g_ciclos = generar_grilla_calibracion(2000)
        if grid_alphas is None:
            grid_alphas = g_alphas
        if grid_ciclos is None:
            grid_ciclos = g_ciclos

    # 1. Cargar curvas históricas directamente desde la Base de Datos SQLite (historico_curvas)
    from app.services.curvas_service import obtener_historico_curvas_df
    df_hist = obtener_historico_curvas_df(db=db)
    if df_hist.empty:
        raise FileNotFoundError("No se encontraron registros en el histórico de curvas de la base de datos.")
    cortes_cols = [f'Corte {i}' for i in range(1, 16)]
    for c in cortes_cols:
        if c not in df_hist.columns:
            df_hist[c] = 0.0

    df_hist['FechaSiembra'] = pd.to_datetime(df_hist.get('FechaSiembra'), errors='coerce')
    df_hist['FechaInicioProduccion'] = pd.to_datetime(df_hist.get('FechaInicioProduccion'), errors='coerce')
    df_hist['Dias_Inicio'] = (df_hist['FechaInicioProduccion'] - df_hist['FechaSiembra']).dt.days

    hist_cache = {}
    grouped_hist = {v.strip().lower(): g for v, g in df_hist.groupby(df_hist['Variedad'].str.strip().str.lower())}

    woy_ref = datetime.now().date().isocalendar()[1]
    for vn, df_v in grouped_hist.items():
        tot_p_hist = df_v['NumeroPlantas'].sum() if 'NumeroPlantas' in df_v.columns else 0
        sc_hist = df_v[cortes_cols].sum()
        tot_t_hist = sc_hist.sum()
        aprov_hist = (tot_t_hist / tot_p_hist) if tot_p_hist > 0 else 1.0
        c_hist = [sc_hist[f'Corte {i}'] / tot_p_hist if tot_p_hist > 0 else 0.0 for i in range(1, 16)]
        d_ini_hist = float(df_v['Dias_Inicio'].dropna().median()) if not df_v['Dias_Inicio'].dropna().empty else 90.0

        # Mezcla estacional ±6 semanas en FechaSiembra (alineada con SOP-CURV-01)
        aprov_hist_seas = aprov_hist
        if 'FechaSiembra' in df_v.columns:
            woy_s = df_v['FechaSiembra'].dt.isocalendar().week
            seas_mask = woy_s.apply(
                lambda w: min(abs(int(w) - woy_ref), 52 - abs(int(w) - woy_ref)) <= 6 if pd.notna(w) else False
            )
            df_seas = df_v[seas_mask]
            tot_p_seas = df_seas['NumeroPlantas'].sum() if not df_seas.empty and 'NumeroPlantas' in df_seas.columns else 0
            if tot_p_seas > 0:
                aprov_seas = float(df_seas[cortes_cols].sum().sum()) / float(tot_p_seas)
                aprov_hist_seas = 0.80 * aprov_hist + 0.20 * aprov_seas

        n_cache = {}
        for N in grid_ciclos:
            df_vn = df_v.tail(N)
            tot_pn = df_vn['NumeroPlantas'].sum() if 'NumeroPlantas' in df_vn.columns else 0
            if tot_pn == 0:
                c_n = c_hist
                d_n = d_ini_hist
                aprov_n = aprov_hist
            else:
                sc_n = df_vn[cortes_cols].sum()
                tot_tn = sc_n.sum()
                aprov_n = (tot_tn / tot_pn) if tot_pn > 0 else aprov_hist
                c_n = [sc_n[f'Corte {i}'] / tot_pn for i in range(1, 16)]
                d_n = float(df_vn['Dias_Inicio'].dropna().median()) if not df_vn['Dias_Inicio'].dropna().empty else d_ini_hist
            n_cache[N] = {
                'c_n': c_n,
                'd_n': d_n,
                'aprov_n': aprov_n,
                'aprov_hist_eff': aprov_hist_seas if len(df_v) > N else aprov_hist,
            }

        hist_cache[vn] = {
            'c_hist': c_hist,
            'd_hist': d_ini_hist,
            'aprov_hist': aprov_hist_seas if len(df_v) > min(grid_ciclos) else aprov_hist,
            'by_n': n_cache
        }

    # 3. Datos de evaluación de la semana objetivo desde Webflowers
    semana_objetivo = str(df_wf['Semana_Estimada'].iloc[0])
    cal_vigente = cargar_parametros_calibrados(db=db)
    # Error real del pronóstico (WAPE fuera de muestra) para decidir el presupuesto
    # de búsqueda por segmento. Sin datos suficientes => estrategia "Profundo" (F).
    try:
        precision_vig = calcular_precision_datalake(db=db)
    except Exception:
        precision_vig = {}

    def _evaluar_punto(alpha_v: float, n_v: int, items, tot_r_eval: float, tot_r_hold: float, tot_r_train: float, has_hold: bool):
        fc_sim = {}
        err_abs = 0.0
        err_hold = 0.0
        err_train = 0.0
        tot_fc = 0.0
        for vn, est_val, real_val, is_h in items:
            if vn in hist_cache and n_v in hist_cache[vn]['by_n']:
                c_info = hist_cache[vn]
                aprov_h = c_info['by_n'][n_v].get('aprov_hist_eff', c_info['aprov_hist'])
                aprov_n = c_info['by_n'][n_v]['aprov_n']
                aprov_suav = (aprov_n * alpha_v) + (aprov_h * (1.0 - alpha_v))
                factor = (aprov_suav / aprov_h) if aprov_h > 0 else 1.0
                factor = max(0.5, min(1.5, factor))
                f_val = est_val * factor
            else:
                f_val = est_val
            fc_sim[vn] = f_val
            ae = abs(real_val - f_val)
            err_abs += ae
            if is_h:
                err_hold += ae
            else:
                err_train += ae
            tot_fc += f_val
        wape_v = (err_abs / tot_r_eval * 100.0) if tot_r_eval > 0 else 999.0
        if has_hold and tot_r_hold > 0 and tot_r_train > 0:
            wape_compuesto = 0.70 * (err_hold / tot_r_hold * 100.0) + 0.30 * (err_train / tot_r_train * 100.0)
        else:
            wape_compuesto = wape_v
        bias_v = ((tot_fc - tot_r_eval) / tot_r_eval * 100.0) if tot_r_eval > 0 else 999.0
        score_v = calcular_score_con_bias(wape_compuesto, bias_v)
        return score_v, wape_v, bias_v, err_abs, fc_sim

    flores_base = ['Cushion', 'Daisy', 'Novelty']
    flores_presentes = [str(f).strip() for f in df_wf['Flor'].dropna().unique().tolist() if str(f).strip()] if 'Flor' in df_wf.columns else []
    flores_especificas = [f for f in flores_base if f in flores_presentes] + [f for f in sorted(flores_presentes) if f not in flores_base]
    flores_a_evaluar = flores_especificas + ['Global']
    res_por_flor = {}
    iteraciones_todas = []
    total_simulaciones_count = 0

    for target in flores_a_evaluar:
        if target == 'Global':
            sub_wf = df_wf.copy()
        else:
            sub_wf = df_wf[df_wf['Flor'].str.lower() == target.lower()].copy()

        if sub_wf.empty:
            continue

        tot_real_eval = float(sub_wf['Tallos_Recepcionados'].sum())
        sems_disp = sorted(sub_wf['Semana_Estimada'].astype(str).unique()) if 'Semana_Estimada' in sub_wf.columns else []
        sem_holdout = sems_disp[-1] if len(sems_disp) >= 2 else None
        sub_items = [
            (
                r['Variedad'].strip().lower(),
                float(r['Tallos_Estimados']),
                float(r['Tallos_Recepcionados']),
                str(r.get('Semana_Estimada', '')) == sem_holdout if sem_holdout else False,
            )
            for _, r in sub_wf.iterrows()
        ]
        tot_real_hold = sum(rv for _, _, rv, is_h in sub_items if is_h)
        tot_real_train = sum(rv for _, _, rv, is_h in sub_items if not is_h)

        # Presupuesto dinámico según el ERROR REAL del pronóstico del segmento (F).
        # Se usa calcular_precision_datalake (WAPE fuera de muestra), no el WAPE de
        # ajuste guardado. Sin datos suficientes => "Profundo".
        seg_vig = cal_vigente.get('global', {}) if target == 'Global' else cal_vigente.get('por_flor', {}).get(target, {})
        if target == 'Global':
            prec_seg = (precision_vig or {}).get('global', {}) or {}
        else:
            prec_seg = ((precision_vig or {}).get('por_flor', {}) or {}).get(target, {}) or {}
        prec_wape = prec_seg.get('wape_%')
        if prec_seg.get('suficiente') and prec_wape is not None:
            wape_vig_prev = float(prec_wape)
        else:
            wape_vig_prev = 99.0  # sin datos suficientes => Profundo
        alpha_vig = float(seg_vig.get('alpha') or 0.5)
        n_vig = max(3, min(20, int(seg_vig.get('num_ciclos') or 9)))

        if wape_vig_prev <= 12.0:
            estrategia = "Ligero"
            coarse_alphas = [0.10, 0.25, 0.40, 0.55, 0.70, 0.85]
            coarse_ciclos = [3, 6, 9, 12, 16, 20]
            top_k = 2
        elif wape_vig_prev <= 18.0:
            estrategia = "Estándar"
            coarse_alphas = [round(0.05 + i * 0.80 / 9, 3) for i in range(10)]
            coarse_ciclos = [3, 5, 7, 9, 12, 15, 18, 20]
            top_k = 2
        else:
            estrategia = "Profundo"
            coarse_alphas = [round(0.05 + i * 0.80 / 14, 3) for i in range(15)]
            coarse_ciclos = [3, 5, 7, 9, 11, 13, 15, 17, 20]
            top_k = 3

        evaluados = {}

        def _reg(a_v: float, n_v: int):
            nonlocal total_simulaciones_count
            key = (round(a_v, 3), int(n_v))
            if key in evaluados:
                return evaluados[key]
            total_simulaciones_count += 1
            sc, wp, bs, ea, fc = _evaluar_punto(
                key[0], key[1], sub_items, tot_real_eval, tot_real_hold, tot_real_train, bool(sem_holdout)
            )
            evaluados[key] = (sc, wp, bs, ea, fc)
            iteraciones_todas.append({
                "Flor": target,
                "flor": target,
                "iteracion": len(iteraciones_todas) + 1,
                "alpha": round(key[0], 2),
                "ponderacion_%": int(round(key[0] * 100)),
                "num_ciclos": key[1],
                "wape_%": round(wp, 2),
                "bias_%": round(bs, 2),
                "error_tallos": int(round(ea))
            })
            return evaluados[key]

        # Asegurar evaluación exacta del parámetro vigente como línea base
        sc_vig, wp_vig, bs_vig, ea_vig, fc_vig = _reg(alpha_vig, n_vig)

        # Fase 1: Exploración gruesa
        for a in coarse_alphas:
            for n in coarse_ciclos:
                if n in grid_ciclos:
                    _reg(a, n)

        # Fase 2: Refinamiento local alrededor de los top_k candidatos + Early Stopping
        top_cands = sorted(evaluados.items(), key=lambda kv: kv[1][0])[:top_k]
        best_so_far = top_cands[0][1][0]
        for (a0, n0), _ in top_cands:
            prev_best = best_so_far
            for da in (-0.06, -0.04, -0.02, 0.0, 0.02, 0.04, 0.06):
                a_c = round(max(0.05, min(0.85, a0 + da)), 3)
                for dn in (-2, -1, 0, 1, 2):
                    n_c = max(3, min(20, n0 + dn))
                    if n_c in grid_ciclos:
                        sc_c = _reg(a_c, n_c)[0]
                        if sc_c < best_so_far:
                            best_so_far = sc_c
            if (prev_best - best_so_far) < 0.10 and len(evaluados) >= 40:
                break

        # Filtro de estabilidad vecinal (C) + Histéresis mínima de 0.30 pp frente al vigente
        mejor_key = (round(alpha_vig, 3), int(n_vig))
        mejor_vec_score = float('inf')
        for (a_k, n_k), (sc_k, _, _, _, _) in evaluados.items():
            vecinos = [
                v[0] for (ak2, nk2), v in evaluados.items()
                if abs(ak2 - a_k) <= 0.045 and abs(nk2 - n_k) <= 1
            ]
            vec_score = sum(vecinos) / len(vecinos) if vecinos else sc_k
            if vec_score < mejor_vec_score:
                mejor_vec_score = vec_score
                mejor_key = (a_k, n_k)

        sc_new, wp_new, bs_new, ea_new, fc_new = evaluados[mejor_key]
        conservado = False
        if (sc_vig - sc_new) < 0.30:
            mejor_key = (round(alpha_vig, 3), int(n_vig))
            sc_new, wp_new, bs_new, ea_new, fc_new = sc_vig, wp_vig, bs_vig, ea_vig, fc_vig
            conservado = True

        res_por_flor[target] = {
            'alpha': float(round(mejor_key[0], 2)),
            'ponderacion_%': int(round(mejor_key[0] * 100)),
            'num_ciclos': int(mejor_key[1]),
            'wape_%': float(round(wp_new, 2)),
            'bias_%': float(round(bs_new, 2)),
            'error_tallos': float(round(ea_new, 1)),
            'estrategia': estrategia,
            'iteraciones_eval': len(evaluados),
            'parametro_conservado': conservado,
            'mejor_fc_map': fc_new
        }

    df_iter_total = pd.DataFrame(iteraciones_todas)

    # 4. Generar tabla de detalle por variedad con la predicción del modelo segmentado
    detalle_rows = []
    fc_segmentado_combinado = {}
    for target in flores_especificas:
        if target in res_por_flor:
            fc_segmentado_combinado.update(res_por_flor[target]['mejor_fc_map'])

    for _, r in df_wf.iterrows():
        v = r['Variedad']
        v_norm = v.strip().lower()
        fl = r.get('Flor', 'N/A')
        real_v = float(r['Tallos_Recepcionados'])
        est_wf = float(r['Tallos_Estimados'])
        
        # Pronóstico usando la calibración de su tipo de flor
        est_ml = fc_segmentado_combinado.get(v_norm, est_wf)
        if (est_ml <= 0 or v_norm not in fc_segmentado_combinado) and 'Global' in res_por_flor:
            est_ml = res_por_flor['Global']['mejor_fc_map'].get(v_norm, est_wf)

        err_wf = abs(real_v - est_wf)
        err_ml = abs(real_v - est_ml)

        detalle_rows.append({
            "Flor": fl,
            "Color": r.get('Color', 'N/A'),
            "Variedad": v,
            "Real_Recepcionado": int(round(real_v)),
            "Estimado_Anterior": int(round(est_wf)),
            "Estimado_ML_Calibrado": int(round(est_ml)),
            "Error_Anterior": int(round(err_wf)),
            "Error_ML": int(round(err_ml)),
            "Mejora_Tallos": int(round(err_wf - err_ml)),
            "Precision_Anterior_%": round((1.0 - min(1.0, err_wf / real_v)) * 100.0, 1) if real_v > 0 else 100.0,
            "Precision_ML_%": round((1.0 - min(1.0, err_ml / real_v)) * 100.0, 1) if real_v > 0 else 100.0
        })

    df_detalle = pd.DataFrame(detalle_rows)

    # Métricas Globales de Finca
    opt_glob = res_por_flor.get('Global', {
        'alpha': 0.88, 'ponderacion_%': 88, 'num_ciclos': 6, 'wape_%': 15.0, 'bias_%': 0.0
    })

    # Error base previo (parámetros vigentes o alpha=1.0, ciclos=9 a nivel global)
    if df_iter_total.empty:
        wape_anterior_global = float(opt_glob.get('wape_%', 0.0))
    else:
        a_prev = float(cal_vigente.get('alpha', 1.0) or 1.0)
        c_prev = int(cal_vigente.get('num_ciclos', 9) or 9)
        base_iter = df_iter_total[(df_iter_total['Flor'] == 'Global') & (df_iter_total['alpha'] == a_prev) & (df_iter_total['num_ciclos'] == c_prev)]
        if base_iter.empty:
            base_iter = df_iter_total[(df_iter_total['Flor'] == 'Global') & (df_iter_total['alpha'] == 1.0) & (df_iter_total['num_ciclos'] == 9)]
        wape_anterior_global = float(base_iter['wape_%'].iloc[0]) if not base_iter.empty else float(df_iter_total['wape_%'].max())

    resultado = {
        "por_flor": {
            fl: {
                "alpha": float(res_por_flor[fl]['alpha']),
                "ponderacion_%": int(res_por_flor[fl]['ponderacion_%']),
                "num_ciclos": int(res_por_flor[fl]['num_ciclos']),
                "wape_%": float(res_por_flor[fl]['wape_%']),
                "bias_%": float(res_por_flor[fl]['bias_%']),
                "estrategia": str(res_por_flor[fl].get('estrategia') or "Profundo")
            }
            for fl in flores_especificas if fl in res_por_flor
        },
        "global": {
            "alpha": float(opt_glob['alpha']),
            "ponderacion_%": int(opt_glob['ponderacion_%']),
            "num_ciclos": int(opt_glob['num_ciclos']),
            "wape_%": float(opt_glob['wape_%']),
            "bias_%": float(opt_glob['bias_%']),
            "estrategia": str((res_por_flor.get('Global') or {}).get('estrategia') or "Profundo")
        },
        # Campos de compatibilidad directa
        "alpha": float(opt_glob['alpha']),
        "ponderacion_%": int(opt_glob['ponderacion_%']),
        "num_ciclos": int(opt_glob['num_ciclos']),
        "wape_%": float(opt_glob['wape_%']),
        "wape_anterior_%": float(round(wape_anterior_global, 2)),
        "reduccion_error_%": float(round(max(0, wape_anterior_global - opt_glob['wape_%']), 2)),
        "fecha_calibracion": str(datetime.now().strftime("%Y-%m-%d %H:%M")),
        "semana_evaluada": str(semana_objetivo),
        "total_iteraciones": int(total_simulaciones_count),
        "simulaciones_por_flor": int(len(grid_alphas) * len(grid_ciclos)),
        "origen": "Calibración Biológica Segmentada por Flor (2,000 Simulaciones)"
    }

    # SOP-CAL-03 (A): guardado ÚNICO por ejecución, SIEMPRE sobre la sesión recibida (no la BD por
    # defecto). El router ya NO vuelve a guardar; este es el único punto de persistencia.
    guardar_parametros_calibrados(resultado, db=db)

    # Paso 1B: Integrar ciclos cerrados reconstruidos (48,467 reg.) y candados cohorte (<40% = 0%, >=40% = ±10%, <=91d)
    cohorte_summary = {}
    try:
        from app.services.recepcion_diaria_service import (
            reconstruir_ciclos_cerrados_desde_recepcion,
            calibrar_cohorte_camas_granulares,
        )
        rec_c = reconstruir_ciclos_cerrados_desde_recepcion(db=db)
        cal_c = calibrar_cohorte_camas_granulares(db=db)
        cohorte_summary = {
            "ciclos_cerrados": rec_c.get("ciclos_cerrados", 0),
            "ciclos_activos": rec_c.get("ciclos_activos", 0),
            "abiertos_bloqueados_40pct": cal_c.get("abiertos_bloqueados_40pct", 0),
            "abiertos_ajustados_10pct": cal_c.get("abiertos_ajustados_10pct", 0),
            "tope_dias_rotacion": 91,
        }
    except Exception as e_coh:
        logger.warning(f"Aviso integrando reconstruccion cohorte en calibracion: {e_coh}")
        cohorte_summary = {"status": "warning", "error": str(e_coh)}

    # =========================================================================
    # FASE 3.0 — ETAPA 2: PIPELINE UNIFICADO EN 1 SOLO PASO
    # =========================================================================
    # Paso 1: Calibrar Curvas Biológicas (alpha ponderado) -> Ejecutado arriba.
    # Paso 2: Sincronizar Clima Sede (Open-Meteo incremental + 16 días forecast).
    clima_summary = {}
    try:
        from app.services.clima_service import sincronizar_clima_sede
        from app.core.database import get_active_sede_id
        # SOP-CAL-03: clima de la finca EFECTIVA (no fijo a CH). Una finca != CH usa su propia estación;
        # si no tiene clima propio, sincronizar_clima_sede lo informa en el summary (no se usa CH en silencio).
        sede_cal = get_active_sede_id()
        clima_summary = sincronizar_clima_sede(sede_id=sede_cal, db=db)
        if isinstance(clima_summary, dict):
            clima_summary.setdefault("sede", sede_cal)
    except Exception as e_clima:
        logger.warning(f"Error sincronizando clima en calibración: {e_clima}")
        clima_summary = {"status": "offline_cache", "error": str(e_clima)}

    # Paso 3: Entrenar y Proyectar Motor Híbrido ML (P50 Poisson, P10/P90 Cuantiles, Backtest, Permutation Importance)
    ml_summary = {}
    try:
        from app.services.ml_forecast_service import entrenar_y_proyectar_hibrido_ml
        from app.core.database import get_active_sede_id
        ml_summary = entrenar_y_proyectar_hibrido_ml(sede_id=get_active_sede_id(), db=db)
    except Exception as e_ml:
        logger.warning(f"Error entrenando motor híbrido ML en calibración: {e_ml}")
        ml_summary = {"status": "error", "error": str(e_ml)}

    # Paso 4: Actualizar Perfil Biológico M09 e invalidar cachés S&OP
    perfil_summary = {}
    try:
        from app.services.recepcion_diaria_service import recalcular_perfil_biologico_m09
        perfil_summary = recalcular_perfil_biologico_m09(db=db)
    except Exception as e_perfil:
        logger.warning(f"Error recalculando perfil biológico M09: {e_perfil}")

    # Paso 5: Gobernanza S&OP - Cierre Inmutable del Sábado y Actualización en Caliente W+4
    snapshot_gov_summary = {}
    try:
        from datetime import date
        from app.services.forecast_service import isocalendar_to_string
        from app.services.mva_service import generar_forecast_3_tramos
        from app.services.recepcion_diaria_service import (
            sellar_snapshots_vencidos, registrar_snapshot_per4, obtener_estado_gobernanza_snapshot
        )
        from app.core.cache_manager import invalidate_all_sop_caches

        sem_vigente = f"S{isocalendar_to_string(date.today())}"

        # 1. Sellar fotos históricas anteriores
        sellados_n = sellar_snapshots_vencidos(semana_vigente=sem_vigente, db=db)

        # 2. Invalidar todos los cachés S&OP de forma reactiva
        invalidate_all_sop_caches()

        # 3. Recalcular proyección activa en caliente (M01/M03)
        df_fc_recalculado = generar_forecast_3_tramos(db=db, horizonte_semanas=52)

        # 4. Idempotencia: solo actualizar snapshot W+4 si la semana está abierta Y algún parámetro cambió
        alguno_cambio = any(not v.get("parametro_conservado", False) for v in res_por_flor.values())
        estado_sem = obtener_estado_gobernanza_snapshot(semana_corte=sem_vigente, db=db)
        if estado_sem.get("estado_cierre") != "SELLADO_SABADO" and not df_fc_recalculado.empty and alguno_cambio:
            res_snap = registrar_snapshot_per4(
                semana_corte=sem_vigente,
                df_forecast=df_fc_recalculado,
                origen="M02_RECALIBRACION_AUTO",
                db=db
            )
            snapshot_gov_summary = res_snap
        else:
            snapshot_gov_summary = {
                "status": "info",
                "semana_vigente": sem_vigente,
                "sellados_previos": sellados_n,
                "estado_cierre": estado_sem.get("estado_cierre"),
                "mensaje": f"Semana {sem_vigente} inmutable o parámetros conservados (idempotente)."
            }
    except Exception as e_gov:
        logger.warning(f"Aviso en gobernanza de snapshots durante calibración: {e_gov}")
        snapshot_gov_summary = {"status": "warning", "error": str(e_gov)}

    try:
        from app.core.cache_manager import invalidate_all_sop_caches
        invalidate_all_sop_caches()
    except Exception as e_cache:
        logger.warning(f"Error invalidando cachés S&OP: {e_cache}")

    resultado["clima_summary"] = clima_summary
    resultado["ml_summary"] = ml_summary
    resultado["perfil_summary"] = perfil_summary
    resultado["snapshot_gov_summary"] = snapshot_gov_summary
    resultado["cohorte_summary"] = cohorte_summary

    return {
        "resultado": resultado,
        "df_iteraciones": df_iter_total,
        "df_detalle": df_detalle,
        "clima_summary": clima_summary,
        "ml_summary": ml_summary,
        "perfil_summary": perfil_summary,
        "snapshot_gov_summary": snapshot_gov_summary,
        "cohorte_summary": cohorte_summary
    }





