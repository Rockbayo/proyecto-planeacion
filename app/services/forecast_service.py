import logging
from datetime import timedelta, date
from typing import Any, Dict, Optional
from sqlalchemy.orm import Session
import pandas as pd
from app.models.models import Siembra, Variedad, EstadoSiembra

logger = logging.getLogger(__name__)

def isocalendar_to_string(dt: date) -> str:
    """Convierte una fecha a formato AioSemana (ej. 202639).
    Se suma 1 dia para que el Domingo sea considerado el primer dia de la semana operativa."""
    dt_shifted = dt + timedelta(days=1)
    iso_year, iso_week, _ = dt_shifted.isocalendar()
    return f"{iso_year}{iso_week:02d}"

# Cache global en memoria para curvas dinámicas suavizadas
_CACHE_CURVAS_DINAMICAS = {}

def _get_default_sede() -> str:
    try:
        from app.core.config_provider import get_config
        return get_config().get_sede().codigo
    except Exception:
        return "CH"

def limpiar_cache_curvas_dinamicas():
    """Invalida la caché en memoria de curvas dinámicas."""
    _CACHE_CURVAS_DINAMICAS.clear()
    _CACHE_HISTORICO_MTIME = 0

def calcular_curvas_dinamicas(
    alpha: float = None,
    num_ciclos: int = None,
    db: Session = None,
    params_por_flor: dict = None,
    woy_ref: Optional[int] = None,
):
    # Retorna un diccionario con las variedades y sus valores suavizados
    # { 'VariedadA': { 'aprov': 0.85, 'dia_inicio': 60, 'c1': ..., 'c15': ..., 'flor': 'Cushion' }, ... }
    # Clave de cache (serializada de forma segura como JSON hashable, invalidada por invalidate_all_sop_caches)
    import json
    from app.core.database import db_sede_key
    woy_eff = int(woy_ref) if woy_ref is not None else date.today().isocalendar()[1]
    try:
        params_key = json.dumps(params_por_flor, sort_keys=True) if params_por_flor else None
    except Exception:
        params_key = str(params_por_flor)
    cache_key = (db_sede_key(db), alpha, num_ciclos, params_key, woy_eff if woy_ref is not None else None)
    if cache_key in _CACHE_CURVAS_DINAMICAS:
        return _CACHE_CURVAS_DINAMICAS[cache_key]

    dict_vars = {}
    from app.services.curvas_service import obtener_historico_curvas_df
    try:
        df_full = obtener_historico_curvas_df(db=db)
    except Exception:
        df_full = pd.DataFrame()
        
    if df_full.empty:
        return dict_vars
        
    cortes_cols = [f'Corte {i}' for i in range(1, 16)]
    for c in cortes_cols:
        if c not in df_full.columns:
            df_full[c] = 0.0
            
    for f in ['FechaSiembra', 'FechaDesbotone', 'FechaInicioProduccion']:
        if f in df_full.columns:
            df_full[f] = pd.to_datetime(df_full[f], errors='coerce')
            
    if 'Variedad' not in df_full.columns:
        return dict_vars

    # Cargar calibración persistida si no se especifican parámetros manuales
    if params_por_flor is None:
        try:
            from app.services.calibracion_service import cargar_parametros_calibrados
            cal_data = cargar_parametros_calibrados()
            if cal_data.get('fecha_calibracion'):
                params_por_flor = cal_data.get('por_flor')
                if alpha is None:
                    alpha = float(cal_data.get('alpha', 1.0))
                if num_ciclos is None:
                    num_ciclos = int(cal_data.get('num_ciclos', 9))
        except Exception:
            pass

    if alpha is None:
        alpha = 1.0
    if num_ciclos is None:
        num_ciclos = 9

    # Mapeo de Variedad a Tipo de Flor y Variedad Espejo (SOP-VAR-01)
    v_to_flor = {}
    vars_meta = []
    try:
        if db is not None:
            vars_db = db.query(Variedad).all()
            v_to_flor = {v.nombre.strip().lower(): v.flor.strip() for v in vars_db if v.nombre and v.flor}
            vars_meta = list(vars_db)
        else:
            from app.core.database import SessionLocal
            with SessionLocal() as s_local:
                vars_db = s_local.query(Variedad).all()
                v_to_flor = {v.nombre.strip().lower(): v.flor.strip() for v in vars_db if v.nombre and v.flor}
                vars_meta = list(vars_db)
    except Exception:
        pass
        
    if 'FechaSiembra' in df_full.columns:
        df_full = df_full.sort_values('FechaSiembra')

    def _calc_shape_and_aprov(df_sub: pd.DataFrame) -> tuple[dict, float]:
        if df_sub.empty or 'NumeroPlantas' not in df_sub.columns:
            return {i: 0.0 for i in range(1, 16)}, 0.0
        pl_series = pd.to_numeric(df_sub['NumeroPlantas'], errors='coerce').fillna(0.0)
        tot_pl = float(pl_series.sum())
        cortes_mat = df_sub[cortes_cols].apply(pd.to_numeric, errors='coerce').fillna(0.0)
        tot_tl = float(cortes_mat.sum().sum())
        aprov_val = (tot_tl / tot_pl) if tot_pl > 0 else 0.0

        row_sums = cortes_mat.sum(axis=1)
        valid_mask = (row_sums > 0) & (pl_series > 0)
        if not valid_mask.any():
            return {i: 0.0 for i in range(1, 16)}, aprov_val

        w_pl = pl_series[valid_mask]
        w_tot = float(w_pl.sum())
        shape_acc = {}
        for i in range(1, 16):
            rel = cortes_mat.loc[valid_mask, f'Corte {i}'] / row_sums[valid_mask]
            shape_acc[i] = float((rel * w_pl).sum() / w_tot) if w_tot > 0 else 0.0
        s_sum = sum(shape_acc.values())
        if s_sum > 0:
            shape_acc = {i: v / s_sum for i, v in shape_acc.items()}
        return shape_acc, aprov_val

    woy_ref_val = woy_eff

    for var_name, df_var_all in df_full.groupby('Variedad', sort=False):
        if len(df_var_all) == 0:
            continue

        # Determinar alpha y ciclos según el Tipo de Flor de la variedad
        fl_var = v_to_flor.get(var_name.strip().lower(), '')
        fl_cap = fl_var.capitalize()

        if params_por_flor and fl_cap in params_por_flor:
            p_fl = params_por_flor[fl_cap]
            alpha_var = float(p_fl.get('alpha', alpha))
            ciclos_var = int(p_fl.get('num_ciclos', num_ciclos))
        else:
            alpha_var = alpha
            ciclos_var = num_ciclos

        # 1. Histórico Crudo Total (Shape-Scale + Mediana robusta en día inicio)
        shape_hist, aprov_hist = _calc_shape_and_aprov(df_var_all)

        # Ponderación estacional (±6 semanas en FechaSiembra, 20% mezcla sobre el histórico)
        if len(df_var_all) > ciclos_var and 'FechaSiembra' in df_var_all.columns:
            fs_dt = pd.to_datetime(df_var_all['FechaSiembra'], errors='coerce')
            woy_s = fs_dt.dt.isocalendar().week
            seas_mask = woy_s.apply(
                lambda w: min(abs(int(w) - woy_ref_val), 52 - abs(int(w) - woy_ref_val)) <= 6 if pd.notna(w) else False
            )
            df_seas = df_var_all[seas_mask]
            if not df_seas.empty and float(df_seas['NumeroPlantas'].sum()) > 0:
                shape_seas, aprov_seas = _calc_shape_and_aprov(df_seas)
                if sum(shape_seas.values()) > 0:
                    aprov_hist = 0.80 * aprov_hist + 0.20 * aprov_seas
                    shape_hist = {i: 0.80 * shape_hist[i] + 0.20 * shape_seas[i] for i in range(1, 16)}
                    sh_sum = sum(shape_hist.values())
                    if sh_sum > 0:
                        shape_hist = {i: v / sh_sum for i, v in shape_hist.items()}

        dias_inicio_list_hist = (df_var_all['FechaInicioProduccion'] - df_var_all['FechaSiembra']).dt.days.dropna()
        dia_inicio_hist = int(round(float(dias_inicio_list_hist.median()))) if not dias_inicio_list_hist.empty else 0

        # 2. Datos Nuevos (Últimos N Ciclos para esta variedad y flor)
        df_var_n = df_var_all.tail(ciclos_var)
        total_plantas_nuevo = df_var_n['NumeroPlantas'].sum() if 'NumeroPlantas' in df_var_n.columns else 0

        if total_plantas_nuevo == 0:
            aprov_nuevo = aprov_hist
            shape_nuevo = shape_hist
            dia_inicio_nuevo = dia_inicio_hist
        else:
            shape_nuevo, aprov_nuevo = _calc_shape_and_aprov(df_var_n)
            dias_inicio_list = (df_var_n['FechaInicioProduccion'] - df_var_n['FechaSiembra']).dt.days.dropna()
            dia_inicio_nuevo = int(round(float(dias_inicio_list.median()))) if not dias_inicio_list.empty else dia_inicio_hist

        # 3. Suavización Exponencial (Shape-Scale garantizando sum(c1..c15) == aprov_suav)
        aprov_suav = (aprov_nuevo * alpha_var) + (aprov_hist * (1.0 - alpha_var))
        dia_inicio_suav = int(round((dia_inicio_nuevo * alpha_var) + (dia_inicio_hist * (1.0 - alpha_var))))

        shape_suav = {
            i: (shape_nuevo[i] * alpha_var) + (shape_hist[i] * (1.0 - alpha_var))
            for i in range(1, 16)
        }
        ss_sum = sum(shape_suav.values())
        if ss_sum > 0:
            shape_suav = {i: v / ss_sum for i, v in shape_suav.items()}

        curva_suav = {f'c{i}': shape_suav[i] * aprov_suav for i in range(1, 16)}
            
        corte_max = max(curva_suav.items(), key=lambda k: k[1]) if sum(curva_suav.values()) > 0 else ('c1', 0)
        corte_pico_idx = int(corte_max[0].replace('c', '')) - 1
        dia_pico_suav = dia_inicio_suav + corte_pico_idx # Estimación del dia pico en días desde siembra
            
        res = {
            'flor': fl_cap,
            'alpha_usado': alpha_var,
            'num_ciclos_usado': ciclos_var,
            'ciclos_propios': len(df_var_all),
            'aprov': aprov_suav,
            'dia_inicio': dia_inicio_suav,
            'dia_pico': dia_pico_suav
        }
        for i in range(1, 16):
            res[f'c{i}'] = curva_suav[f'c{i}']
            
        dict_vars[var_name] = res

    # Herencia / Shrinkage con Variedad Espejo (SOP-VAR-01)
    if vars_meta:
        from app.services.curvas_service import resolver_curva_variedad_con_espejo
        dict_lower = {k.strip().lower(): k for k in dict_vars.keys()}
        for v_obj in vars_meta:
            v_nom = str(getattr(v_obj, "nombre", "") or "").strip()
            espejo_nom = str(getattr(v_obj, "variedad_espejo", "") or "").strip()
            if not v_nom or not espejo_nom:
                continue
            espejo_key = dict_lower.get(espejo_nom.lower())
            if not espejo_key:
                continue
            curva_esp = dict_vars.get(espejo_key)
            propia_key = dict_lower.get(v_nom.lower())
            curva_prop = dict_vars.get(propia_key) if propia_key else None
            n_prop = int(curva_prop.get("ciclos_propios", 0)) if curva_prop else 0
            if n_prop < 5 and curva_esp:
                merged = resolver_curva_variedad_con_espejo(
                    curva_propia=curva_prop,
                    n_ciclos_propios=n_prop,
                    curva_espejo=curva_esp,
                    dias_ciclo_propio=int(getattr(v_obj, "dias_ciclo", 0) or 0),
                    corte_luz_propio=int(getattr(v_obj, "corte_luz", 0) or 0),
                    nombre_espejo=espejo_key,
                )
                if merged:
                    if getattr(v_obj, "flor", None):
                        merged["flor"] = str(v_obj.flor).strip().capitalize()
                    dict_vars[propia_key or v_nom] = merged

    _CACHE_CURVAS_DINAMICAS[cache_key] = dict_vars
    return dict_vars


def obtener_curva_estacional(
    variedad: str,
    woy_siembra: int,
    alpha: float = None,
    num_ciclos: int = None,
    db: Session = None,
    params_por_flor: dict = None,
) -> Optional[Dict[str, Any]]:
    """
    Retorna la curva fenológica suavizada de `variedad` evaluada en la ventana estacional
    de `woy_siembra` (±6 semanas alrededor de la semana ISO de siembra del lote/pedido),
    cacheada por `(variedad, woy_siembra)` dentro de `calcular_curvas_dinamicas`.
    """
    curvas_w = calcular_curvas_dinamicas(
        alpha=alpha,
        num_ciclos=num_ciclos,
        db=db,
        params_por_flor=params_por_flor,
        woy_ref=int(woy_siembra),
    )
    if not curvas_w:
        return None
    v_clean = str(variedad or "").strip()
    if v_clean in curvas_w:
        return curvas_w[v_clean]
    v_low = v_clean.lower()
    for k, val in curvas_w.items():
        if str(k).strip().lower() == v_low:
            return val
    return None

def generar_forecast_13wk(db: Session, start_date: date = None, alpha: float = None, num_ciclos: int = None, params_por_flor: dict = None):
    """
    Calcula el ForeCast a 10 Semanas Móviles para todos los lotes en producción.
    Cruza el inventario de plantas vivas con la curva productiva de cada variedad.
    Aplica suavización exponencial dinámica segmentada por tipo de flor (Cushion, Daisy, Novelty).
    """
    if not start_date:
        start_date = date.today()
        
    # Calcular las curvas suavizadas dinámicamente con los parámetros calibrados por flor
    curvas_dinamicas = calcular_curvas_dinamicas(alpha=alpha, num_ciclos=num_ciclos, db=db, params_por_flor=params_por_flor)
        
    from sqlalchemy.orm import joinedload
    siembras = db.query(Siembra).options(
        joinedload(Siembra.variedad),
        joinedload(Siembra.ubicacion)
    ).filter(Siembra.estado == EstadoSiembra.EN_PRODUCCION).all()

    
    from app.models.config_models import EspecieCultivoConfig
    _esp_map = {}
    try:
        for _e in db.query(EspecieCultivoConfig).all():
            if _e.nombre:
                _esp_map[str(_e.nombre).strip().lower()] = _e
    except Exception:
        pass

    horizon_end = start_date + timedelta(weeks=13)
    forecast_records = []
    
    for siembra in siembras:
        var = siembra.variedad
        ubi = siembra.ubicacion
        
        # Obtener parámetros dinámicos si existen, si no, usar los de la base de datos (fallback)
        if var.nombre in curvas_dinamicas:
            v_dyn = curvas_dinamicas[var.nombre]
            dia_inicio_var = v_dyn['dia_inicio']
            curvas = [v_dyn[f'c{i}'] for i in range(1, 16)]
        else:
            dia_inicio_var = var.dia_inicio if var.dia_inicio else 0
            curvas = [
                var.c1, var.c2, var.c3, var.c4, var.c5, 
                var.c6, var.c7, var.c8, var.c9, var.c10, 
                var.c11, var.c12, var.c13, var.c14, var.c15
            ]
            # Si en DB la suma de curvas es 1.0 pero aprov_pp es diferente, ajustarlo para S&OP
            suma_c = sum([c for c in curvas if c])
            if abs(suma_c - 1.0) < 0.01 and var.aprov_pp and var.aprov_pp != 1.0:
                curvas = [c * var.aprov_pp if c else 0.0 for c in curvas]

        _esp_obj = _esp_map.get(str(getattr(var, "flor", "") or "").strip().lower())
        _granularidad = str(getattr(_esp_obj, "granularidad_curva", "diaria") or "diaria").strip().lower()
        _tipo_ciclo_esp = str(getattr(_esp_obj, "tipo_ciclo", "ciclo_corto") or "ciclo_corto").strip().lower()
        step_days = 7 if _granularidad == "semanal" else 1
        
        # 1. Cuándo empieza a botar flor este lote?
        fecha_inicio_cosecha = siembra.fecha_siembra + timedelta(days=dia_inicio_var)
        fecha_fin_cosecha = getattr(siembra, "fecha_fin_cosecha", None)

        # 2. Distribuir la cosecha según granularidad (diaria/semanal) y perfil (ciclo_corto vs perenne)
        active_buckets = [(idx, pct) for idx, pct in enumerate(curvas) if pct and pct > 0]
        if _tipo_ciclo_esp == "perenne" and active_buckets:
            max_idx = max(idx for idx, _ in active_buckets)
            ciclo_span_days = max(step_days, (max_idx + 1) * step_days)
            cycle_offset = 0
            # Avanzar rápidamente hasta el inicio de la ventana útil si el lote lleva tiempo sembrado
            if fecha_inicio_cosecha + timedelta(days=ciclo_span_days) < start_date:
                k_skip = (start_date - fecha_inicio_cosecha).days // ciclo_span_days
                cycle_offset = max(0, k_skip * ciclo_span_days)
            while fecha_inicio_cosecha + timedelta(days=cycle_offset) <= horizon_end:
                for dia_indice, porcentaje_cosecha in active_buckets:
                    fecha_corte_dia = fecha_inicio_cosecha + timedelta(days=cycle_offset + (dia_indice * step_days))
                    if fecha_corte_dia > horizon_end or (fecha_fin_cosecha and fecha_corte_dia > fecha_fin_cosecha):
                        continue
                    semana_operativa = isocalendar_to_string(fecha_corte_dia)
                    tallos_esperados = siembra.plantas_sembradas * porcentaje_cosecha
                    if tallos_esperados > 0:
                        forecast_records.append({
                            "Sede": ubi.sede,
                            "Bloque": ubi.bloque,
                            "Cama": ubi.cama,
                            "Flor": var.flor,
                            "Color": var.color,
                            "Variedad": var.nombre,
                            "Semana_Siembra": isocalendar_to_string(siembra.fecha_siembra),
                            "Semana_Cosecha": semana_operativa,
                            "Tallos_Proyectados": int(round(tallos_esperados))
                        })
                cycle_offset += ciclo_span_days
        else:
            for dia_indice, porcentaje_cosecha in active_buckets:
                fecha_corte_dia = fecha_inicio_cosecha + timedelta(days=dia_indice * step_days)
                semana_operativa = isocalendar_to_string(fecha_corte_dia)
                tallos_esperados = siembra.plantas_sembradas * porcentaje_cosecha
                if tallos_esperados > 0:
                    forecast_records.append({
                        "Sede": ubi.sede,
                        "Bloque": ubi.bloque,
                        "Cama": ubi.cama,
                        "Flor": var.flor,
                        "Color": var.color,
                        "Variedad": var.nombre,
                        "Semana_Siembra": isocalendar_to_string(siembra.fecha_siembra),
                        "Semana_Cosecha": semana_operativa,
                        "Tallos_Proyectados": int(round(tallos_esperados))
                    })
                    
    # 2. Incorporar Inventario Vivo en Propagación (Enraizamiento Real Clavado en tránsito a campo)
    # Aplica ÚNICAMENTE para lotes cuya siembra aún no ha sido registrada en el inventario de campo (suelo)
    from app.services.enraizamiento_service import sumar_semanas_iso
    semanas_en_suelo = set(r['Semana_Siembra'] for r in forecast_records)

    from app.services.database_sync_service import obtener_ejecucion_enraizamiento_df
    try:
        df_ejec_real = obtener_ejecucion_enraizamiento_df(db)
        if not df_ejec_real.empty and 'Esquejes_Reales' in df_ejec_real.columns:
            df_ejec_real['Esquejes_Reales'] = pd.to_numeric(df_ejec_real['Esquejes_Reales'], errors='coerce').fillna(0).astype(int)
            df_positivos = df_ejec_real[df_ejec_real['Esquejes_Reales'] > 0].copy()

            if not df_positivos.empty:
                vars_dict_db = {v.nombre.strip().lower(): v for v in db.query(Variedad).all()}

                for _, r_ej in df_positivos.iterrows():
                    try:
                        sem_enr = str(r_ej.get('Semana_Enraizamiento', '')).strip().replace('.0', '')
                        sem_siem = str(r_ej.get('Semana_Siembra_Proyectada', '')).strip().replace('.0', '')
                        if not sem_siem or sem_siem == 'nan' or len(sem_siem) < 6:
                            if sem_enr and sem_enr != 'nan' and len(sem_enr) >= 6:
                                sem_siem = sumar_semanas_iso(sem_enr, 3)
                            else:
                                continue

                        if sem_siem in semanas_en_suelo:
                            continue

                        v_nom = str(r_ej.get('Variedad', '')).strip()
                        v_norm = v_nom.lower()
                        esq_reales = float(r_ej['Esquejes_Reales'])

                        y_s = int(sem_siem[:4])
                        w_s = int(sem_siem[4:])
                        v_dyn_est = obtener_curva_estacional(
                            v_nom, w_s, alpha=alpha, num_ciclos=num_ciclos, db=db, params_por_flor=params_por_flor
                        )
                        if v_dyn_est:
                            dia_ini = v_dyn_est['dia_inicio']
                            dia_pico = v_dyn_est['dia_pico']
                            curvas_v = [v_dyn_est[f'c{idx}'] for idx in range(1, 16)]
                        elif v_nom in curvas_dinamicas:
                            v_dyn = curvas_dinamicas[v_nom]
                            dia_ini = v_dyn['dia_inicio']
                            dia_pico = v_dyn['dia_pico']
                            curvas_v = [v_dyn[f'c{idx}'] for idx in range(1, 16)]
                        elif v_norm in vars_dict_db:
                            vo = vars_dict_db[v_norm]
                            dia_ini = vo.dia_inicio if vo.dia_inicio else 70
                            dia_pico = vo.dia_pico if vo.dia_pico else 77
                            curvas_v = [vo.c1, vo.c2, vo.c3, vo.c4, vo.c5, vo.c6, vo.c7, vo.c8, vo.c9, vo.c10, vo.c11, vo.c12, vo.c13, vo.c14, vo.c15]
                        else:
                            dia_ini = 70
                            dia_pico = 77
                            curvas_v = [1.0] + [0.0] * 14

                        d_opt = ((3 - dia_pico) % 7) + 1
                        f_siem = date.fromisocalendar(y_s, w_s, d_opt)
                        f_ini_c = f_siem + timedelta(days=dia_ini)

                        vo = vars_dict_db.get(v_norm)
                        flor_val = vo.flor if (vo and vo.flor) else str(r_ej.get('Flor', 'Standard')).strip()
                        color_val = vo.color if (vo and vo.color) else str(r_ej.get('Color', 'Mix')).strip()

                        for dia_idx, pct in enumerate(curvas_v):
                            if pct and pct > 0:
                                dt_c = f_ini_c + timedelta(days=dia_idx)
                                sem_op = isocalendar_to_string(dt_c)
                                tallos_est = esq_reales * pct
                                if tallos_est > 0:
                                    forecast_records.append({
                                        "Sede": _get_default_sede(),
                                        "Bloque": str(r_ej.get('Bloque_Destino', '')).strip() or "PROP",
                                        "Cama": "000",
                                        "Flor": flor_val,
                                        "Color": color_val,
                                        "Variedad": v_nom,
                                        "Semana_Siembra": sem_siem,
                                        "Semana_Cosecha": sem_op,
                                        "Tallos_Proyectados": int(round(tallos_est))
                                    })
                    except Exception:
                        continue
    except Exception as e_enr:
        logger.warning(f"Advertencia al proyectar desde enraizamiento ejecutado: {e_enr}")

    # Convertir a DataFrame
    if forecast_records:
        df = pd.DataFrame(forecast_records)
        df_pivot = pd.pivot_table(
            df, 
            values='Tallos_Proyectados', 
            index=['Flor', 'Color', 'Variedad'], 
            columns=['Semana_Cosecha'], 
            aggfunc='sum',
            fill_value=0
        ).reset_index()
    else:
        df_pivot = pd.DataFrame()
        
    # Obtener TODAS las variedades de la base de datos para no omitir ninguna (deduplicadas insensibles a mayúsculas)
    todas_variedades = db.query(Variedad).all()
    lista_vars = []
    seen_vars = set()
    for v in todas_variedades:
        if not v.nombre:
            continue
        v_key = (str(v.flor).strip().capitalize() if v.flor else '', str(v.nombre).strip().lower())
        if v_key in seen_vars:
            continue
        seen_vars.add(v_key)
        lista_vars.append({
            "Sede": _get_default_sede(),
            "Flor": v.flor,
            "Color": v.color,
            "Variedad": v.nombre
        })
    df_todas = pd.DataFrame(lista_vars)
    
    if not df_pivot.empty:
        df_final = pd.merge(df_todas, df_pivot, on=['Flor', 'Color', 'Variedad'], how='left')
        df_final = df_final.fillna(0)
    else:
        df_final = df_todas
        
    return df_final



