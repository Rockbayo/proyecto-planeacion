import logging
from datetime import timedelta, date
from typing import Any, Dict, Optional
from sqlalchemy.orm import Session
import pandas as pd
import numpy as np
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
# Cache del histórico ya preparado (numérico coercionado + metadatos de variedad) por sede.
# Es independiente de alpha/num_ciclos/params/woy, así que se reutiliza entre las múltiples
# llamadas por woy que hace la estacionalidad del Tramo 3 (SOP-LOGIC-06), evitando recargar
# ~19k filas y re-coercionar columnas en cada llamada.
_CACHE_BASE_HIST = {}

def _get_default_sede() -> str:
    try:
        from app.core.config_provider import get_config
        return get_config().get_sede().codigo
    except Exception:
        return "CH"

def limpiar_cache_curvas_dinamicas():
    """Invalida la caché en memoria de curvas dinámicas."""
    _CACHE_CURVAS_DINAMICAS.clear()
    _CACHE_BASE_HIST.clear()
    _CACHE_HISTORICO_MTIME = 0


def _obtener_base_historico(db):
    """
    Carga y prepara UNA sola vez por sede el histórico de curvas (coerción numérica incluida) y
    los metadatos de variedad (como copias ligeras, no objetos ORM, para que se puedan cachear sin
    riesgo de sesión desacoplada). Reutilizado entre todas las llamadas por woy de la estacionalidad.
    Retorna (df_full, cortes_cols, v_to_flor, vars_meta).
    """
    from app.core.database import db_sede_key
    from types import SimpleNamespace
    k = db_sede_key(db)
    cached = _CACHE_BASE_HIST.get(k)
    if cached is not None:
        return cached

    cortes_cols = [f'Corte {i}' for i in range(1, 16)]
    from app.services.curvas_service import obtener_historico_curvas_df
    try:
        df_full = obtener_historico_curvas_df(db=db)
    except Exception:
        df_full = pd.DataFrame()

    if df_full.empty or 'Variedad' not in df_full.columns:
        res = (df_full, cortes_cols, {}, [], {}, {})
        _CACHE_BASE_HIST[k] = res
        return res

    for c in cortes_cols:
        if c not in df_full.columns:
            df_full[c] = 0.0
    # Coerción numérica UNA sola vez: las columnas quedan float, así el to_numeric interno de
    # _calc_shape_and_aprov sobre cada subconjunto pasa a ser casi gratis (mismo resultado numérico).
    df_full[cortes_cols] = df_full[cortes_cols].apply(pd.to_numeric, errors='coerce').fillna(0.0)
    if 'NumeroPlantas' in df_full.columns:
        df_full['NumeroPlantas'] = pd.to_numeric(df_full['NumeroPlantas'], errors='coerce').fillna(0.0)
    for f in ['FechaSiembra', 'FechaDesbotone', 'FechaInicioProduccion']:
        if f in df_full.columns:
            df_full[f] = pd.to_datetime(df_full[f], errors='coerce')
    if 'FechaSiembra' in df_full.columns:
        df_full = df_full.sort_values('FechaSiembra')

    v_to_flor = {}
    vars_meta = []
    try:
        if db is not None:
            vars_db = db.query(Variedad).all()
        else:
            from app.core.database import SessionLocal
            with SessionLocal() as s_local:
                vars_db = s_local.query(Variedad).all()
        v_to_flor = {v.nombre.strip().lower(): v.flor.strip() for v in vars_db if v.nombre and v.flor}
        vars_meta = [
            SimpleNamespace(
                nombre=v.nombre,
                flor=v.flor,
                variedad_espejo=getattr(v, "variedad_espejo", None),
                dias_ciclo=getattr(v, "dias_ciclo", 0),
                corte_luz=getattr(v, "corte_luz", 0),
            )
            for v in vars_db
        ]
    except Exception:
        pass

    # Agrupar por variedad UNA sola vez (evita groupby sobre ~19k filas en cada llamada por woy).
    grupos = {str(vn): dfg for vn, dfg in df_full.groupby('Variedad', sort=False)}

    # Mapa de espejos (SOP-VAR-01) normalizado, precalculado una vez.
    esp_por_nombre = {
        str(getattr(vm, "nombre", "") or "").strip().lower(): str(getattr(vm, "variedad_espejo", "") or "").strip().lower()
        for vm in vars_meta
    }

    res = (df_full, cortes_cols, v_to_flor, vars_meta, grupos, esp_por_nombre)
    _CACHE_BASE_HIST[k] = res
    return res

def calcular_curvas_dinamicas(
    alpha: float = None,
    num_ciclos: int = None,
    db: Session = None,
    params_por_flor: dict = None,
    woy_ref: Optional[int] = None,
    variedades_filtro: Optional[set] = None,
    base_por_variedad: Optional[dict] = None,
):
    # Retorna un diccionario con las variedades y sus valores suavizados
    # { 'VariedadA': { 'aprov': 0.85, 'dia_inicio': 60, 'c1': ..., 'c15': ..., 'flor': 'Cushion' }, ... }
    # Clave de cache (serializada de forma segura como JSON hashable, invalidada por invalidate_all_sop_caches)
    from app.core.database import db_sede_key
    woy_eff = int(woy_ref) if woy_ref is not None else date.today().isocalendar()[1]
    # El cache global de todas las variedades solo aplica a la llamada completa (sin filtro).
    usar_cache_global = variedades_filtro is None
    cache_key = None
    if usar_cache_global:
        import json
        try:
            params_key = json.dumps(params_por_flor, sort_keys=True) if params_por_flor else None
        except Exception:
            params_key = str(params_por_flor)
        cache_key = (db_sede_key(db), alpha, num_ciclos, params_key, woy_eff if woy_ref is not None else None)
        if cache_key in _CACHE_CURVAS_DINAMICAS:
            return _CACHE_CURVAS_DINAMICAS[cache_key]

    dict_vars = {}
    # Base de histórico preparada y cacheada por sede (carga + coerción numérica + metadatos + grupos + espejos una vez).
    df_full, cortes_cols, v_to_flor, vars_meta, grupos, esp_por_nombre = _obtener_base_historico(db)
    if df_full.empty or 'Variedad' not in df_full.columns:
        return dict_vars

    # Optimización SOP-LOGIC-06: cuando se pide una variedad concreta (resolver estacional por woy),
    # calcular SOLO esa variedad y su espejo, no las ~200. Resultado idéntico para la pedida.
    procesar_norm = None
    if variedades_filtro is not None:
        procesar_norm = {str(v).strip().lower() for v in variedades_filtro}
        for vn in list(procesar_norm):
            esp = esp_por_nombre.get(vn)
            if esp:
                procesar_norm.add(esp)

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

    if procesar_norm is not None:
        items_iter = [(vn, g) for vn, g in grupos.items() if str(vn).strip().lower() in procesar_norm]
    else:
        items_iter = grupos.items()
    for var_name, df_var_all in items_iter:
        if len(df_var_all) == 0:
            continue

        # --- Parte woy-INDEPENDIENTE por variedad (cacheable entre woy del resolver estacional) ---
        # Carga, tipos, agrupación, shape_hist BASE (sin estacionalidad), nuevo y día de inicio no
        # dependen de woy_ref; se calculan una sola vez por variedad y se reutilizan para cada woy.
        cache_entry = base_por_variedad.get(var_name) if base_por_variedad is not None else None
        if cache_entry is None:
            fl_var = v_to_flor.get(var_name.strip().lower(), '')
            fl_cap = fl_var.capitalize()

            if params_por_flor and fl_cap in params_por_flor:
                p_fl = params_por_flor[fl_cap]
                alpha_var = float(p_fl.get('alpha', alpha))
                ciclos_var = int(p_fl.get('num_ciclos', num_ciclos))
            else:
                alpha_var = alpha
                ciclos_var = num_ciclos

            # 1. Histórico Crudo Total BASE (Shape-Scale, sin mezcla estacional todavía)
            shape_hist_base, aprov_hist_base = _calc_shape_and_aprov(df_var_all)

            # Serie woy de siembra (woy-independiente: se calcula una vez; la mezcla depende de woy_ref)
            seas_ok = (len(df_var_all) > ciclos_var) and ('FechaSiembra' in df_var_all.columns)
            if seas_ok:
                _woy_week = pd.to_datetime(df_var_all['FechaSiembra'], errors='coerce').dt.isocalendar().week
                # Array numpy (NaN para NaT) para construir el mask estacional sin lambda por fila.
                woy_vals_cache = pd.to_numeric(_woy_week, errors='coerce').to_numpy(dtype='float64')
                # Matrices numpy de la variedad (una vez) para calcular el shape estacional por woy sin pandas.
                pl_arr_cache = pd.to_numeric(df_var_all['NumeroPlantas'], errors='coerce').fillna(0.0).to_numpy(dtype='float64')
                cortes_arr_cache = df_var_all[cortes_cols].apply(pd.to_numeric, errors='coerce').fillna(0.0).to_numpy(dtype='float64')
                rowsums_arr_cache = cortes_arr_cache.sum(axis=1)
            else:
                woy_vals_cache = None
                pl_arr_cache = cortes_arr_cache = rowsums_arr_cache = None

            dias_inicio_list_hist = (df_var_all['FechaInicioProduccion'] - df_var_all['FechaSiembra']).dt.days.dropna()
            dia_inicio_hist = int(round(float(dias_inicio_list_hist.median()))) if not dias_inicio_list_hist.empty else 0

            # 2. Datos Nuevos (Últimos N Ciclos). Si el tail no tiene plantas, el "nuevo" se iguala al
            #    histórico YA AJUSTADO estacionalmente (como en la versión original): se resuelve por-woy.
            df_var_n = df_var_all.tail(ciclos_var)
            total_plantas_nuevo = df_var_n['NumeroPlantas'].sum() if 'NumeroPlantas' in df_var_n.columns else 0
            nuevo_empty = bool(total_plantas_nuevo == 0)
            if nuevo_empty:
                shape_nuevo = None
                aprov_nuevo = None
                dia_inicio_nuevo = None
            else:
                shape_nuevo, aprov_nuevo = _calc_shape_and_aprov(df_var_n)
                dias_inicio_list = (df_var_n['FechaInicioProduccion'] - df_var_n['FechaSiembra']).dt.days.dropna()
                dia_inicio_nuevo = int(round(float(dias_inicio_list.median()))) if not dias_inicio_list.empty else dia_inicio_hist

            cache_entry = {
                'fl_cap': fl_cap, 'alpha_var': alpha_var, 'ciclos_var': ciclos_var,
                'shape_hist_base': shape_hist_base, 'aprov_hist_base': aprov_hist_base,
                'dia_inicio_hist': dia_inicio_hist, 'woy_vals': woy_vals_cache, 'seas_ok': seas_ok,
                'pl_arr': pl_arr_cache, 'cortes_arr': cortes_arr_cache, 'rowsums_arr': rowsums_arr_cache,
                'nuevo_empty': nuevo_empty, 'shape_nuevo': shape_nuevo, 'aprov_nuevo': aprov_nuevo,
                'dia_inicio_nuevo': dia_inicio_nuevo, 'ciclos_propios': len(df_var_all),
            }
            if base_por_variedad is not None:
                base_por_variedad[var_name] = cache_entry

        fl_cap = cache_entry['fl_cap']
        alpha_var = cache_entry['alpha_var']
        ciclos_var = cache_entry['ciclos_var']
        dia_inicio_hist = cache_entry['dia_inicio_hist']
        # Copias locales de la base: la mezcla estacional de ESTA woy no debe mutar el caché.
        aprov_hist = cache_entry['aprov_hist_base']
        shape_hist = dict(cache_entry['shape_hist_base'])

        # --- Parte woy-DEPENDIENTE: ponderación estacional (±6 semanas, 20% mezcla) sobre la base ---
        if cache_entry['seas_ok']:
            woy_vals = cache_entry['woy_vals']
            # Distancia cíclica ISO (±6 semanas) vectorizada; NaN (NaT) => fuera de ventana.
            dist = np.abs(woy_vals - woy_ref_val)
            seas_mask = np.minimum(dist, 52.0 - dist) <= 6
            seas_mask = np.where(np.isnan(woy_vals), False, seas_mask)
            pl_sub = cache_entry['pl_arr'][seas_mask]
            tot_pl = float(pl_sub.sum())
            if seas_mask.any() and tot_pl > 0:
                # Shape-Scale estacional en numpy (idéntico a _calc_shape_and_aprov sobre df_seas).
                cortes_sub = cache_entry['cortes_arr'][seas_mask]
                rows_sub = cache_entry['rowsums_arr'][seas_mask]
                aprov_seas = float(cortes_sub.sum()) / tot_pl
                valid = (rows_sub > 0) & (pl_sub > 0)
                if valid.any():
                    w_pl = pl_sub[valid]
                    w_tot = float(w_pl.sum())
                    rel = cortes_sub[valid] / rows_sub[valid][:, None]
                    shape_vec = (rel * w_pl[:, None]).sum(axis=0) / w_tot if w_tot > 0 else np.zeros(15)
                    sv_sum = float(shape_vec.sum())
                    if sv_sum > 0:
                        shape_vec = shape_vec / sv_sum
                        aprov_hist = 0.80 * aprov_hist + 0.20 * aprov_seas
                        shape_hist = {i: 0.80 * shape_hist[i] + 0.20 * float(shape_vec[i - 1]) for i in range(1, 16)}
                        sh_sum = sum(shape_hist.values())
                        if sh_sum > 0:
                            shape_hist = {i: v / sh_sum for i, v in shape_hist.items()}

        # Resolver "nuevo" tras la estacionalidad (tail vacío => igual al histórico estacional de esta woy)
        if cache_entry['nuevo_empty']:
            aprov_nuevo = aprov_hist
            shape_nuevo = shape_hist
            dia_inicio_nuevo = dia_inicio_hist
        else:
            shape_nuevo = cache_entry['shape_nuevo']
            aprov_nuevo = cache_entry['aprov_nuevo']
            dia_inicio_nuevo = cache_entry['dia_inicio_nuevo']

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
            if procesar_norm is not None and v_nom.lower() not in procesar_norm:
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

    if usar_cache_global:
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


def construir_resolver_estacional(
    db: Session = None,
    alpha: float = None,
    num_ciclos: int = None,
    params_por_flor: dict = None,
):
    """
    Devuelve una función `resolver(variedad, woy_siembra) -> curva(dict) | None` que entrega
    la curva fenológica suavizada de la variedad evaluada en la ventana estacional de su semana
    ISO de siembra (±6 semanas), cacheada por `woy` dentro de este resolver (además del caché
    global por `(sede, alpha, num_ciclos, params, woy)` de `calcular_curvas_dinamicas`).

    Preserva `alpha`, `num_ciclos` y `params_por_flor` por cierre, para que todos los consumidores
    del Tramo 3 (proyección de cosecha y capacidad finita) resuelvan la misma curva estacional
    sin recalcular todas las variedades por fila.
    """
    cache: Dict[tuple, Any] = {}
    # Caché woy-INDEPENDIENTE por variedad (shape base, nuevo, día inicio, serie woy). alpha/num_ciclos/
    # params están fijos en este resolver, así que es válido reutilizarlo entre todas las woy.
    base_por_variedad: Dict[str, Any] = {}

    # Resolver la calibración persistida UNA sola vez (evita leerla de disco en cada llamada por woy).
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
    # Fijar valores concretos para que calcular_curvas_dinamicas no relea calibración por llamada.
    if params_por_flor is None:
        params_por_flor = {}
    if alpha is None:
        alpha = 1.0
    if num_ciclos is None:
        num_ciclos = 9

    def _resolver(variedad, woy_siembra):
        try:
            w = int(woy_siembra)
        except (TypeError, ValueError):
            return None
        v = str(variedad or "").strip()
        key = (v.lower(), w)
        if key in cache:
            return cache[key]
        # Calcula SOLO esta variedad (+ su espejo) para esta woy, no las ~200. Resultado idéntico.
        cd = calcular_curvas_dinamicas(
            alpha=alpha, num_ciclos=num_ciclos, db=db,
            params_por_flor=params_por_flor, woy_ref=w,
            variedades_filtro={v}, base_por_variedad=base_por_variedad,
        ) or {}
        res = cd.get(v)
        if res is None:
            v_low = v.lower()
            for k, val in cd.items():
                if str(k).strip().lower() == v_low:
                    res = val
                    break
        cache[key] = res
        return res

    return _resolver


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



