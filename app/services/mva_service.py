import logging
import os
import pandas as pd
from datetime import date, timedelta
from app.services.forecast_service import isocalendar_to_string

logger = logging.getLogger(__name__)

_CACHE_FORECAST_3_TRAMOS: dict = {}


def limpiar_cache_forecast_3_tramos() -> None:
    """Invalida la caché en memoria del forecast de 3 tramos."""
    _CACHE_FORECAST_3_TRAMOS.clear()

def _safe_float(val, default: float = 0.0) -> float:
    num = pd.to_numeric(val, errors="coerce")
    return default if pd.isna(num) else float(num)


def _safe_int(val, default: int = 0) -> int:
    num = pd.to_numeric(val, errors="coerce")
    return default if pd.isna(num) else int(round(float(num)))


def iso_add_weeks(iso_str: str, weeks: int) -> str:
    """
    Suma o resta semanas a un string ISO como '202639' (o 'S202639' / 'S2639').
    Retorna el string en formato 'YYYYWW'.
    """
    from app.core.normalizers import normalizar_codigo_semana
    s = normalizar_codigo_semana(iso_str, clamp_week=True)
    if not s:
        return ""
    year = int(s[:4])
    week = int(s[4:])
    dt = date.fromisocalendar(year, week, 1)
    dt_new = dt + timedelta(weeks=weeks)
    new_year, new_week, _ = dt_new.isocalendar()
    return f"{new_year}{new_week:02d}"

def generar_plan_mva(filepath=None, week_is="Pedido", db=None):
    """
    Lee el PedidoConsolidado y explota los materiales calculando las semanas de Siembra.
    Prioriza la consulta directa a SQLite (tabla pedidos_consolidados) para no depender
    de archivos estáticos en disco.
    """
    df_melt = None
    if filepath is not None and isinstance(filepath, str) and os.path.exists(filepath):
        try:
            df = pd.read_excel(filepath)
            if 'Variedad' in df.columns:
                df = df.dropna(subset=['Variedad'])
                df = df[~df['Variedad'].astype(str).str.strip().str.lower().isin(['nan', 'total', 'none', '', 'null'])]
            if 'Color' in df.columns:
                df = df[~df['Color'].astype(str).str.strip().str.lower().isin(['total'])]
            cols_semanas = [c for c in df.columns if str(c).startswith('S202') or str(c).startswith('202')]
            id_vars = [c for c in ['Flor', 'Color', 'Variedad'] if c in df.columns]
            df_melt = pd.melt(df, id_vars=id_vars, value_vars=cols_semanas, var_name='Semana_Archivo', value_name='Cantidad_Archivo')
            df_melt = df_melt[df_melt['Cantidad_Archivo'] > 0].copy()
        except Exception:
            df_melt = None

    if df_melt is None or df_melt.empty:
        # SINGLE SOURCE OF TRUTH: Base de Datos SQLite (tabla pedidos_consolidados)
        from app.core.database import SessionLocal
        from app.models.models import PedidoConsolidado
        _db_mrp = db or SessionLocal()
        try:
            rows_ped = _db_mrp.query(PedidoConsolidado).filter(PedidoConsolidado.esquejes > 0).all()
            if rows_ped:
                df_melt = pd.DataFrame([{
                    'Flor': r.flor,
                    'Color': r.color,
                    'Variedad': r.variedad,
                    'Semana_Archivo': f"S{str(r.semana_pedido).replace('S','')}",
                    'Cantidad_Archivo': float(r.esquejes)
                } for r in rows_ped])
            else:
                df_melt = pd.DataFrame(columns=['Flor', 'Color', 'Variedad', 'Semana_Archivo', 'Cantidad_Archivo'])
        finally:
            if db is None:
                _db_mrp.close()
    
    # Cargar catálogo maestro de variedades desde BD para garantizar flor y color correctos
    from app.core.database import SessionLocal
    from app.core.normalizers import normalizar_color, normalizar_nombre_variedad, normalizar_tipo_flor
    from app.models.models import Variedad
    _db = db if db is not None else SessionLocal()
    try:
        _vars_db = _db.query(Variedad).all()
        v_map = {
            normalizar_nombre_variedad(v.nombre): (normalizar_tipo_flor(v.flor), normalizar_color(v.color))
            for v in _vars_db
        }
    finally:
        if db is None:
            _db.close()

    records = []
    
    for idx, row in df_melt.iterrows():
        sem_str = str(row['Semana_Archivo']).replace('S', '')
        cantidad = row['Cantidad_Archivo']
        
        # Plantas finales a sembrar (el pedido ya tiene aplicado el MVA, por lo que es la misma cantidad)
        plantas_siembra = int(cantidad)
        
        if week_is == "Pedido":
            sem_pedido = sem_str
            sem_siembra = iso_add_weeks(sem_pedido, 4)
        else:
            sem_siembra = sem_str
            sem_pedido = iso_add_weeks(sem_siembra, -4)
            
        v_name = str(row.get("Variedad", "")).strip()
        fl_db, col_db = v_map.get(
            normalizar_nombre_variedad(v_name),
            (normalizar_tipo_flor(row.get("Flor", "")), normalizar_color(row.get("Color", ""))),
        )

        record = {
            "Flor": fl_db,
            "Color": col_db,
            "Variedad": v_name,
            "Semana_Pedido_MV": sem_pedido,
            "Semana_Siembra": sem_siembra,
            "Esquejes_Pedido_MV": cantidad,
            "Esquejes_Para_Siembra (Final)": plantas_siembra
        }
        records.append(record)
        
    df_resultado = pd.DataFrame(records)
    
    # Ordenar por Semana de Pedido y Variedad
    if not df_resultado.empty:
        df_resultado = df_resultado.sort_values(['Semana_Pedido_MV', 'Variedad'])
        
    return df_resultado


def proyectar_cosecha_desde_mva(df_mrp, db, curvas_dinamicas=None, var_dict=None, resolver_estacional=None):
    """
    Toma el DataFrame resultante de generar_plan_mva (que contiene Semana_Siembra y Plantas finales)
    y proyecta la cosecha a futuro (52 semanas) usando las curvas de las variedades.
    Optimizado con modular math O(1), itertuples y agregación directa sin pivot_table lenta.
    """
    from datetime import date, timedelta
    from app.models.models import Variedad
    from app.services.forecast_service import calcular_curvas_dinamicas

    if df_mrp is None or df_mrp.empty:
        return pd.DataFrame()

    if curvas_dinamicas is None:
        curvas_dinamicas = calcular_curvas_dinamicas(db=db)

    if var_dict is None:
        variedades_db = db.query(Variedad).all()
        var_dict = {v.nombre.strip().lower(): v for v in variedades_db}

    from app.models.config_models import EspecieCultivoConfig
    _esp_map = {}
    try:
        for _e in db.query(EspecieCultivoConfig).all():
            if _e.nombre:
                _esp_map[str(_e.nombre).strip().lower()] = _e
    except Exception:
        pass

    data_dict = {}
    col_idx = {name: i for i, name in enumerate(df_mrp.columns)}
    idx_var = col_idx.get('Variedad')
    idx_sem = col_idx.get('Semana_Siembra')
    idx_esq = col_idx.get('Esquejes_Para_Siembra (Final)', col_idx.get('Esquejes', col_idx.get('Plantas_Siembra')))
    idx_flor = col_idx.get('Flor')
    idx_color = col_idx.get('Color')

    if idx_var is None or idx_sem is None:
        return pd.DataFrame()

    for row in df_mrp.itertuples(index=False):
        var_orig = row[idx_var]
        var_norm = str(var_orig).strip().lower()

        sem_val = str(row[idx_sem]).split('.')[0].strip()
        if len(sem_val) < 6:
            continue
        try:
            woy_siembra = int(sem_val[4:])
        except (TypeError, ValueError):
            woy_siembra = None

        # Estacionalidad por semana de siembra de la fila (SOP-LOGIC-06): un pedido futuro
        # usa la curva de su propia woy, no la de date.today(). Fallback a la curva vigente.
        v_est = resolver_estacional(var_orig, woy_siembra) if (resolver_estacional and woy_siembra) else None
        if v_est:
            dia_pico = v_est['dia_pico']
            dia_inicio = v_est['dia_inicio']
            curvas = [v_est[f'c{i}'] for i in range(1, 16)]
        elif var_orig in curvas_dinamicas:
            v_dyn = curvas_dinamicas[var_orig]
            dia_pico = v_dyn['dia_pico']
            dia_inicio = v_dyn['dia_inicio']
            curvas = [v_dyn[f'c{i}'] for i in range(1, 16)]
        elif var_norm in var_dict:
            var = var_dict[var_norm]
            dia_pico = var.dia_pico if var.dia_pico else 70
            dia_inicio = var.dia_inicio if var.dia_inicio else 68
            curvas = [var.c1, var.c2, var.c3, var.c4, var.c5,
                      var.c6, var.c7, var.c8, var.c9, var.c10,
                      var.c11, var.c12, var.c13, var.c14, var.c15]
        else:
            dia_pico = 70
            dia_inicio = 68
            curvas = [1.0] + [0.0] * 14

        val_raw = pd.to_numeric(row[idx_esq], errors='coerce') if idx_esq is not None else 0.0
        if pd.isna(val_raw) or val_raw <= 0:
            continue
        plantas = float(val_raw)

        year = int(sem_val[:4])
        week = int(sem_val[4:])
        d_opt = ((3 - dia_pico) % 7) + 1
        fecha_siembra = date.fromisocalendar(year, week, d_opt)
        fecha_inicio_cosecha = fecha_siembra + timedelta(days=dia_inicio)

        var_obj = var_dict.get(var_norm)
        flor_val = var_obj.flor if (var_obj and var_obj.flor) else (row[idx_flor] if idx_flor is not None else 'General')
        color_val = var_obj.color if (var_obj and var_obj.color) else (row[idx_color] if idx_color is not None else 'Mix')
        key = (flor_val, color_val, var_orig)

        if key not in data_dict:
            data_dict[key] = {}
        row_sems = data_dict[key]
        _esp_obj = _esp_map.get(str(flor_val or "").strip().lower())
        _gran = str(getattr(_esp_obj, "granularidad_curva", "diaria") or "diaria").strip().lower()
        step_days = 7 if _gran == "semanal" else 1

        for dia_indice, pct in enumerate(curvas):
            if pct and pct > 0:
                dt_corte = fecha_inicio_cosecha + timedelta(days=dia_indice * step_days)
                sem_op = isocalendar_to_string(dt_corte)
                row_sems[sem_op] = row_sems.get(sem_op, 0.0) + (plantas * pct)

    if not data_dict:
        return pd.DataFrame()

    rows_list = []
    all_sems = set()
    for (fl, col, var), sems in data_dict.items():
        r_dict = {'Flor': fl, 'Color': col, 'Variedad': var}
        r_dict.update(sems)
        all_sems.update(sems.keys())
        rows_list.append(r_dict)

    df_res = pd.DataFrame(rows_list).fillna(0.0)
    cols_semanas = sorted([c for c in all_sems if str(c).startswith('202')])
    meta_cols = [c for c in ['Flor', 'Color', 'Variedad'] if c in df_res.columns]
    return df_res[meta_cols + cols_semanas]

def extraer_semana_iso(val):
    """
    Extrae el código canónico de semana ISO YYYYWW (ej. '202704', '202643')
    desde múltiples formatos utilizados en plantillas de Webflowers, S&OP y Excel:
    - Fechas ISO en el encabezado: 'Sem4. 2027-01-25', 'Sem. 2026-10-19', '2027-01-25'
    - Fechas en formato DD/MM/YYYY: '25/01/2027', 'Sem4. 25/01/2027'
    - Código ISO de 6 dígitos: '202643', '202704', 202643, 202704.0
    - Código con prefijo S: 'S202643', 'S2643'
    - Objetos date, datetime o Timestamp directos de Excel
    """
    import re
    from datetime import date, datetime
    import pandas as pd

    if val is None:
        return None
    if isinstance(val, (datetime, date, pd.Timestamp)):
        iy, iw, _ = val.isocalendar()
        return f"{iy}{iw:02d}"

    s = str(val).strip()

    # 1. Buscar fecha YYYY-MM-DD (ej. 'Sem4. 2027-01-25')
    m_date = re.search(r'(\d{4})-(\d{1,2})-(\d{1,2})', s)
    if m_date:
        y, m, d = int(m_date.group(1)), int(m_date.group(2)), int(m_date.group(3))
        try:
            return f"{date(y, m, d).isocalendar()[0]}{date(y, m, d).isocalendar()[1]:02d}"
        except Exception:
            pass

    # 2. Buscar fecha DD/MM/YYYY (ej. 'Sem4. 25/01/2027')
    m_date2 = re.search(r'(\d{1,2})/(\d{1,2})/(\d{4})', s)
    if m_date2:
        d, m, y = int(m_date2.group(1)), int(m_date2.group(2)), int(m_date2.group(3))
        try:
            return f"{date(y, m, d).isocalendar()[0]}{date(y, m, d).isocalendar()[1]:02d}"
        except Exception:
            pass

    # 3. Código ISO de 6 dígitos que empiece por 202 (ej. '202643', '202704')
    m_iso = re.search(r'\b(202\d{3})\b', s)
    if m_iso:
        return m_iso.group(1)

    # 4. Número flotante o entero de 6 dígitos (ej. 202643.0)
    try:
        f_val = float(s)
        i_val = int(f_val)
        s_i = str(i_val)
        if len(s_i) == 6 and s_i.startswith('202'):
            return s_i
    except Exception:
        pass

    # 5. Formato S + 6 dígitos o S + 4 dígitos (ej. 'S202643', 'S2643')
    m_s = re.search(r'[sS](\d{4,6})', s)
    if m_s:
        num = m_s.group(1)
        if len(num) == 6:
            return num
        if len(num) == 4:
            return f"20{num}"

    return None

def combinar_proyecciones_52_semanas(df_forecast, df_proyeccion, horizonte_semanas=None):
    """
    Combina el forecast de corto plazo (inventario vivo) con el forecast de largo plazo (MVA / Plan Detallado)
    para crear una proyección consolidada (52 semanas a 91 semanas).
    - Primeras 10 semanas: Vienen de df_forecast (Inventario Vivo en suelo).
    - Siguientes semanas: Vienen de df_proyeccion (MVA / Plan Detallado Aprobado).
    - Si horizonte_semanas es None, retorna todas las semanas disponibles en el horizonte.
    """
    from datetime import date
    from app.services.forecast_service import isocalendar_to_string
    import pandas as pd
    
    meta_cols = ['Flor', 'Color', 'Variedad']
    
    if (df_forecast is None or df_forecast.empty) and (df_proyeccion is None or df_proyeccion.empty):
        return pd.DataFrame(columns=meta_cols)
        
    if df_forecast is None or df_forecast.empty:
        df_p = df_proyeccion.copy()
        for mc in meta_cols:
            if mc not in df_p.columns:
                df_p[mc] = ""
        cols_mva = sorted([c for c in df_p.columns if str(c).startswith('202')])
        cols_ret = cols_mva[:horizonte_semanas] if horizonte_semanas else cols_mva
        return df_p[meta_cols + cols_ret]
        
    if df_proyeccion is None or df_proyeccion.empty:
        df_f = df_forecast.copy()
        for mc in meta_cols:
            if mc not in df_f.columns:
                df_f[mc] = ""
        cols_fc = sorted([c for c in df_f.columns if str(c).startswith('202')])
        cols_ret = cols_fc[:horizonte_semanas] if horizonte_semanas else cols_fc
        return df_f[meta_cols + cols_ret]

    # Asegurar columnas meta
    df_f = df_forecast.copy()
    for mc in meta_cols:
        if mc not in df_f.columns:
            df_f[mc] = ""
            
    df_p = df_proyeccion.copy()
    for mc in meta_cols:
        if mc not in df_p.columns:
            df_p[mc] = ""
    
    # 1. Preparar las 10 semanas de inventario vivo
    semana_actual = isocalendar_to_string(date.today())
    cols_fc = sorted([c for c in df_f.columns if str(c).startswith('202')])
    semanas_viv = [s for s in cols_fc if s >= semana_actual][:10]
    
    df_viv = df_f[meta_cols + semanas_viv].copy()
    
    # 2. Preparar el MVA a partir de la semana 11
    cols_mva = sorted([c for c in df_p.columns if str(c).startswith('202')])
    if semanas_viv:
        ultima_semana_viv = semanas_viv[-1]
        semanas_mva = [s for s in cols_mva if s > ultima_semana_viv]
    else:
        semanas_mva = cols_mva
        
    df_mrp_futuro = df_p[meta_cols + semanas_mva].copy()
    
    # 3. Hacer un merge exterior (outer join) por Flor, Color, Variedad
    df_consolidado = pd.merge(df_viv, df_mrp_futuro, on=meta_cols, how='outer')
    
    # Rellenar nulos con 0
    df_consolidado = df_consolidado.fillna(0)
    
    # Ordenar y seleccionar semanas
    todas_las_semanas = sorted([c for c in df_consolidado.columns if str(c).startswith('202')])
    semanas_final = todas_las_semanas[:horizonte_semanas] if horizonte_semanas else todas_las_semanas
    
    df_final = df_consolidado[meta_cols + semanas_final]
    
    return df_final



def sincronizar_pedido_consolidado_master(
    nuevo_pedido_input, 
    master_filepath: str = "PedidoConsolidado_master.xlsx"
) -> dict:
    """
    Consolida de manera atómica el archivo maestro de Pedido Consolidado (PedidoConsolidado_master.xlsx).
    Aplica exactamente la misma lógica de los planes de producción:
    - Identifica las semanas presentes en el nuevo archivo cargado (ej. desde S202642 hasta S202752).
    - Preserva intactas todas las semanas históricas previas que ya existían en PedidoConsolidado_master.xlsx 
      y que no están en el nuevo archivo (ej. S202634 a S202641).
    - Reemplaza/actualiza únicamente las semanas que vienen en el nuevo documento.
    - Asegura que no se pierdan variedades históricas ni semanas pasadas.
    - Recalcula la columna 'Total' sumando todas las semanas y ordena las columnas cronológicamente.
    - Guarda el resultado en PedidoConsolidado_master.xlsx con hoja única 'Hoja1'.
    
    Retorna un diccionario con:
    - 'status': 'success' o 'error'
    - 'semanas_actualizadas': lista de semanas actualizadas del nuevo archivo
    - 'semanas_historicas_preservadas': lista de semanas históricas conservadas
    - 'total_semanas': total de columnas de semanas consolidadas
    - 'semana_min': primera semana en el consolidado
    - 'semana_max': última semana en el consolidado
    - 'total_variedades': total de registros de variedades
    - 'df_consolidado': DataFrame final resultante
    """
    import io
    import pandas as pd

    try:
        # 1. Cargar el nuevo dataset de pedido
        if isinstance(nuevo_pedido_input, pd.DataFrame):
            df_nuevo = nuevo_pedido_input.copy()
        elif hasattr(nuevo_pedido_input, 'read'): # UploadedFile o BytesIO
            nuevo_pedido_input.seek(0)
            df_nuevo = pd.read_excel(nuevo_pedido_input)
        elif isinstance(nuevo_pedido_input, (bytes, bytearray)):
            df_nuevo = pd.read_excel(io.BytesIO(nuevo_pedido_input))
        elif isinstance(nuevo_pedido_input, str):
            df_nuevo = pd.read_excel(nuevo_pedido_input)
        else:
            return {"status": "error", "message": f"Tipo de entrada no soportado: {type(nuevo_pedido_input)}"}

        # Limpiar filas vacías o de totales
        if 'Variedad' in df_nuevo.columns:
            df_nuevo = df_nuevo.dropna(subset=['Variedad'])
            df_nuevo = df_nuevo[~df_nuevo['Variedad'].astype(str).str.strip().str.lower().isin(['nan', 'total', 'none', '', 'null', '0'])]
        if 'Flor' in df_nuevo.columns:
            df_nuevo = df_nuevo[~df_nuevo['Flor'].astype(str).str.strip().str.lower().isin(['total'])]

        # Estandarizar columnas de semanas a formato 'S{YYYYWW}'
        rename_cols = {}
        for c in df_nuevo.columns:
            c_str = str(c).strip().replace('.0', '')
            if c_str.startswith('202') and len(c_str) == 6:
                rename_cols[c] = f"S{c_str}"
            elif c_str.startswith('S202') and len(c_str) == 7:
                rename_cols[c] = c_str
        if rename_cols:
            df_nuevo = df_nuevo.rename(columns=rename_cols)

        # Si el DataFrame viene desglosado (melted) con columna 'Semana_Pedido' o 'Semana'
        col_sem_cands = [c for c in ['Semana_Pedido', 'Semana', 'Semana_Archivo'] if c in df_nuevo.columns]
        col_val_cands = [c for c in ['Esquejes', 'Cantidad', 'Cantidad_Archivo', 'Esquejes_Pedir'] if c in df_nuevo.columns]
        if col_sem_cands and col_val_cands and not any(str(c).startswith('S202') for c in df_nuevo.columns):
            c_sem = col_sem_cands[0]
            c_val = col_val_cands[0]
            df_nuevo[c_sem] = df_nuevo[c_sem].apply(lambda x: str(x).strip().replace('.0', ''))
            df_nuevo[c_sem] = df_nuevo[c_sem].apply(lambda x: x if x.startswith('S') else f"S{x}")
            id_cols = [c for c in ['Flor', 'Color', 'Variedad'] if c in df_nuevo.columns]
            df_nuevo = df_nuevo.groupby(id_cols + [c_sem])[c_val].sum().unstack(fill_value=0).reset_index()
            df_nuevo.columns.name = None

        # Identificar semanas del nuevo archivo
        semanas_nuevas = sorted([c for c in df_nuevo.columns if str(c).startswith('S202')])
        if not semanas_nuevas:
            return {"status": "error", "message": "No se encontraron columnas de semanas válidas (S{YYYYWW}) en el archivo ingresado."}

        # Asegurar columnas canónicas
        for col_id in ['Flor', 'Color', 'Variedad']:
            if col_id not in df_nuevo.columns:
                df_nuevo[col_id] = "Desconocido"
            df_nuevo[col_id] = df_nuevo[col_id].astype(str).str.strip()

        # 2. Preservar histórico consultando exclusivamente SQLite (tabla pedidos_consolidados)
        semanas_hist = []
        df_master = pd.DataFrame()
        try:
            from app.services.database_sync_service import obtener_pedidos_consolidados_df
            df_sql_ped = obtener_pedidos_consolidados_df()
            if not df_sql_ped.empty:
                df_sql_ped['Semana_Pedido'] = df_sql_ped['Semana_Pedido'].astype(str).apply(lambda s: s if s.startswith('S') else f"S{s}")
                df_master = df_sql_ped.pivot_table(
                    index=['Flor', 'Color', 'Variedad'],
                    columns='Semana_Pedido',
                    values='Esquejes',
                    aggfunc='sum',
                    fill_value=0
                ).reset_index()
                df_master.columns.name = None
        except Exception:
            df_master = pd.DataFrame()

        if not df_master.empty:
            try:
                # Estandarizar columnas del maestro
                ren_m = {}
                for c in df_master.columns:
                    c_str = str(c).strip().replace('.0', '')
                    if c_str.startswith('202') and len(c_str) == 6:
                        ren_m[c] = f"S{c_str}"
                    elif c_str.startswith('S202') and len(c_str) == 7:
                        ren_m[c] = c_str
                if ren_m:
                    df_master = df_master.rename(columns=ren_m)

                if 'Variedad' in df_master.columns:
                    df_master = df_master.dropna(subset=['Variedad'])
                    df_master = df_master[~df_master['Variedad'].astype(str).str.strip().str.lower().isin(['nan', 'total', 'none', '', 'null', '0'])]
                if 'Flor' in df_master.columns:
                    df_master = df_master[~df_master['Flor'].astype(str).str.strip().str.lower().isin(['total'])]

                for col_id in ['Flor', 'Color', 'Variedad']:
                    if col_id in df_master.columns:
                        df_master[col_id] = df_master[col_id].astype(str).str.strip()

                semanas_master = sorted([c for c in df_master.columns if str(c).startswith('S202')])
                # Semanas históricas que NO están en el nuevo archivo ingresado
                semanas_hist = [s for s in semanas_master if s not in semanas_nuevas]

                if semanas_hist:
                    df_master_sub = df_master[['Flor', 'Color', 'Variedad'] + semanas_hist].copy()
                    df_nuevo_sub = df_nuevo[['Flor', 'Color', 'Variedad'] + semanas_nuevas].copy()

                    # Merge outer por [Flor, Color, Variedad]
                    df_consolidado = pd.merge(
                        df_master_sub,
                        df_nuevo_sub,
                        on=['Flor', 'Color', 'Variedad'],
                        how='outer'
                    )
                else:
                    df_consolidado = df_nuevo[['Flor', 'Color', 'Variedad'] + semanas_nuevas].copy()
            except Exception:
                df_consolidado = df_nuevo[['Flor', 'Color', 'Variedad'] + semanas_nuevas].copy()
                semanas_hist = []
        else:
            df_consolidado = df_nuevo[['Flor', 'Color', 'Variedad'] + semanas_nuevas].copy()

        # 3. Consolidar todas las semanas ordenadas cronológicamente
        all_weeks = sorted(list(set(semanas_hist + semanas_nuevas)))
        for w in all_weeks:
            if w not in df_consolidado.columns:
                df_consolidado[w] = 0.0
            else:
                df_consolidado[w] = pd.to_numeric(df_consolidado[w], errors='coerce').fillna(0)

        df_consolidado['Total'] = df_consolidado[all_weeks].sum(axis=1)
        final_cols = ['Flor', 'Color', 'Variedad'] + all_weeks + ['Total']
        df_consolidado = df_consolidado[final_cols].sort_values(['Flor', 'Color', 'Variedad']).reset_index(drop=True)

        # 4. Persistencia Transaccional Directa en SQLite (tabla pedidos_consolidados - 100% SSOT)
        from app.core.database import SessionLocal
        from app.models.models import PedidoConsolidado
        db_sync = SessionLocal()
        try:
            db_sync.query(PedidoConsolidado).delete()
            objs_pc = []
            from app.core.normalizers import normalizar_color, normalizar_tipo_flor
            for _, r_c in df_consolidado.iterrows():
                fl_c = normalizar_tipo_flor(r_c.get('Flor', ''))
                col_c = normalizar_color(r_c.get('Color', '')) if pd.notna(r_c.get('Color')) else ''
                var_c = str(r_c.get('Variedad', '')).strip()
                for w_c in all_weeks:
                    val_c = _safe_float(r_c.get(w_c, 0), 0.0)
                    if val_c > 0:
                        sem_clean_c = str(w_c).replace('S', '').replace('s', '').strip()
                        objs_pc.append(PedidoConsolidado(
                            semana_pedido=sem_clean_c,
                            flor=fl_c,
                            color=col_c,
                            variedad=var_c,
                            esquejes=val_c
                        ))
            db_sync.bulk_save_objects(objs_pc)
            db_sync.flush()
            # 6. Sincronizar Plan Detallado dentro de la misma transacción atómica
            sincronizar_plan_detallado_desde_pedido_master(db=db_sync, commit=False)
            db_sync.commit()
            limpiar_cache_forecast_3_tramos()
        except Exception as e_pc:
            db_sync.rollback()
            logger.exception("Error persistiendo PedidoConsolidado y Plan Detallado en SQLite: %s", e_pc)
            raise
        finally:
            db_sync.close()

        return {
            "status": "success",
            "master_filepath": master_filepath,
            "semanas_actualizadas": semanas_nuevas,
            "semanas_historicas_preservadas": semanas_hist,
            "total_semanas": len(all_weeks),
            "semana_min": all_weeks[0] if all_weeks else "-",
            "semana_max": all_weeks[-1] if all_weeks else "-",
            "total_variedades": len(df_consolidado),
            "df_consolidado": df_consolidado
        }
    except Exception as e:
        return {"status": "error", "message": f"Error al sincronizar Pedido Consolidado Maestro: {str(e)}"}


def sincronizar_plan_detallado_desde_pedido_master(
    master_filepath: str = "PedidoConsolidado_master.xlsx",
    detailed_filepath: str = "Plan_Aprobado_Detallado.csv",
    db = None,
    commit: bool = True,
) -> pd.DataFrame:
    """
    Sincroniza dinámicamente 'Plan_Aprobado_Detallado.csv' a partir del archivo maestro 'PedidoConsolidado_master.xlsx'.
    - Explota los esquejes del pedido en semanas de siembra y enraizamiento vía MVA preservando la integridad biológica y fenológica.
    - Proyecta los tallos comerciales esperados según la fenología y curvas dinámicas calibradas de cada variedad.
    - Preserva semanas históricas anteriores a la primera semana del archivo maestro si existen.
    - Garantiza que los módulos de Enraizamiento, Ocupación y ForeCast operen en tiempo real con cifras vivas sin desfases.
    - Mantiene 'Plan_Aprobado.csv' protegido e inalterado como la meta comercial aprobada por la empresa.
    """
    from app.core.database import SessionLocal
    from app.models.models import Variedad
    from app.services.forecast_service import calcular_curvas_dinamicas

    close_db = False
    if db is None:
        db = SessionLocal()
        close_db = True

    try:
        df_mva = generar_plan_mva(filepath=None, week_is="Pedido")

        if df_mva.empty or 'Semana_Siembra' not in df_mva.columns:
            return pd.DataFrame()

        vars_db = {v.nombre.strip().lower(): v for v in db.query(Variedad).all()}
        curvas_dyn = calcular_curvas_dinamicas(db=db)

        sems_mva_s = sorted([str(s).split('.')[0].strip() for s in df_mva['Semana_Siembra'].unique()])
        sem_min_mva = sems_mva_s[0] if sems_mva_s else '202638'

        # 1. Preservar semanas históricas previas a sem_min_mva consultando SQLite SSOT
        df_hist_past = pd.DataFrame()
        try:
            from app.models.models import PlanAprobadoDetallado
            rows_pad_hist = db.query(PlanAprobadoDetallado).all()
            if rows_pad_hist:
                df_old = pd.DataFrame([{
                    'Flor': r.flor,
                    'Color': r.color,
                    'Variedad': r.variedad,
                    'Semana_Cosecha': r.semana_cosecha,
                    'Semana_Siembra': str(r.semana_siembra).replace('.0', '').strip(),
                    'Semana_Enraizamiento': r.semana_enraizamiento,
                    'Semana_Pedido_MV': r.semana_recepcion,
                    'Esquejes': r.esquejes,
                    'Camas': r.camas,
                    'Aprov_PP': 0.806,
                    'Tallos_Esperados': round(float(r.esquejes or 0) * 0.806, 1),
                    'Dia_Pico': 77,
                    'Dia_Inicio': 70,
                } for r in rows_pad_hist])
                df_hist_past = df_old[df_old['Semana_Siembra'] < sem_min_mva].copy()
        except Exception as e_hist:
            logger.warning(f"Aviso leyendo histórico PlanAprobadoDetallado: {e_hist}")
            df_hist_past = pd.DataFrame()

        # 2. Convertir cada orden del maestro a formato detallado enriquecido con fenología
        records_mva = []
        for _, r in df_mva.iterrows():
            v_name = str(r['Variedad']).strip()
            v_norm = v_name.lower()
            esq = _safe_int(r['Esquejes_Para_Siembra (Final)'], 0)
            sem_s = str(r['Semana_Siembra']).strip().split('.')[0]
            sem_p = str(r.get('Semana_Pedido_MV') or iso_add_weeks(sem_s, -4))
            sem_e = iso_add_weeks(sem_s, -3)

            dp = 77
            aprov = 0.806
            dia_ini = 70
            if v_name in curvas_dyn:
                dp = _safe_int(curvas_dyn[v_name].get('dia_pico', 77), 77) or 77
                aprov_raw = _safe_float(curvas_dyn[v_name].get('aprov', 0.806), 0.806)
                aprov = aprov_raw if aprov_raw > 0 else 0.806
                dia_ini = _safe_int(curvas_dyn[v_name].get('dia_inicio', 70), 70) or 70
            elif v_norm in vars_db:
                vo = vars_db[v_norm]
                dp = _safe_int(vo.dia_pico, 77) or 77
                aprov_raw = _safe_float(vo.aprov_pp, 0.806)
                aprov = aprov_raw if aprov_raw > 0 else 0.806
                dia_ini = _safe_int(vo.dia_inicio, 70) or 70

            sem_c = iso_add_weeks(sem_s, int(round(dp / 7.0)))
            camas = round(esq / 5200.0, 1)
            tallos_esp = int(round(esq * aprov))

            records_mva.append({
                'Flor': r.get('Flor', 'Standard'),
                'Color': r.get('Color', 'Mix'),
                'Variedad': v_name,
                'Semana_Cosecha': sem_c,
                'Semana_Siembra': sem_s,
                'Semana_Enraizamiento': sem_e,
                'Semana_Pedido_MV': sem_p,
                'Esquejes': esq,
                'Camas': camas,
                'Aprov_PP': aprov,
                'Tallos_Esperados': tallos_esp,
                'Dia_Pico': dp,
                'Dia_Inicio': dia_ini
            })

        df_mva_det = pd.DataFrame(records_mva)

        # 3. Concatenar histórico previo y pedidos actualizados
        if not df_hist_past.empty:
            for c in df_mva_det.columns:
                if c not in df_hist_past.columns:
                    df_hist_past[c] = None
            df_consolidado = pd.concat([df_hist_past[df_mva_det.columns], df_mva_det], ignore_index=True)
        else:
            df_consolidado = df_mva_det

        # 4. Guardar archivo detallado de forma atómica
        det_cols = [
            'Flor', 'Color', 'Variedad', 'Semana_Cosecha', 'Semana_Siembra',
            'Semana_Enraizamiento', 'Semana_Pedido_MV', 'Esquejes', 'Camas',
            'Aprov_PP', 'Tallos_Esperados', 'Dia_Pico', 'Dia_Inicio'
        ]
        det_cols = [c for c in det_cols if c in df_consolidado.columns]
        for c_sem in ['Semana_Siembra', 'Semana_Enraizamiento', 'Semana_Cosecha', 'Semana_Pedido_MV']:
            if c_sem in df_consolidado.columns:
                df_consolidado[c_sem] = df_consolidado[c_sem].astype(str).str.replace(r'\.0$', '', regex=True).str.strip()
        df_consolidado = df_consolidado[det_cols].sort_values(['Semana_Siembra', 'Flor', 'Color', 'Variedad']).reset_index(drop=True)

        # 5. Sincronizar atómicamente la tabla SQLite plan_aprobado_detallado (SSOT)
        try:
            from app.models.models import PlanAprobadoDetallado
            db.query(PlanAprobadoDetallado).delete()
            objs_pad = [
                PlanAprobadoDetallado(
                    flor=str(r.get('Flor', '')),
                    color=str(r.get('Color', '')),
                    variedad=str(r.get('Variedad', '')),
                    semana_cosecha=str(r.get('Semana_Cosecha', '')),
                    semana_siembra=str(r.get('Semana_Siembra', '')),
                    semana_enraizamiento=str(r.get('Semana_Enraizamiento', '')),
                    semana_recepcion=str(r.get('Semana_Pedido_MV', '')),
                    esquejes=float(r.get('Esquejes', 0)),
                    camas=float(r.get('Camas', 0)),
                ) for _, r in df_consolidado.iterrows()
            ]
            db.bulk_save_objects(objs_pad)
            if commit:
                db.commit()
                limpiar_cache_forecast_3_tramos()
                try:
                    from app.services.database_sync_service import invalidar_cache_plan_detallado
                    invalidar_cache_plan_detallado()
                except Exception:
                    pass
            else:
                db.flush()
        except Exception as e_sdet:
            if commit:
                db.rollback()
            logger.exception(f"Error crítico sincronizando SQLite plan_aprobado_detallado: {e_sdet}")
            raise

        # 6. Re-aplicar automáticamente ajustes y absorciones de inventario registradas desde SQLite (SSOT)
        try:
            from app.services.database_sync_service import obtener_inventario_esquejes_df, obtener_plan_aprobado_detallado_df
            from app.services.enraizamiento_service import sincronizar_plan_detallado_con_inventario_ajustado
            df_inv_exist = obtener_inventario_esquejes_df(db=db)
            if not df_inv_exist.empty and 'Semana_Enraizamiento' in df_inv_exist.columns:
                for sem_inv in df_inv_exist['Semana_Enraizamiento'].dropna().unique():
                    df_sem_inv = df_inv_exist[df_inv_exist['Semana_Enraizamiento'] == sem_inv]
                    sincronizar_plan_detallado_con_inventario_ajustado(str(sem_inv), df_sem_inv, db=db)
                df_consolidado = obtener_plan_aprobado_detallado_df(db=db)
        except Exception as e_reinv:
            logger.warning(f"Aviso re-aplicando inventario en plan detallado: {e_reinv}")

        return df_consolidado
    finally:
        if close_db:
            db.close()


def _aplicar_nivelacion_y_descarte_tramo3(
    g3_f: pd.DataFrame,
    sems_t3: list[str],
    db,
) -> tuple[pd.DataFrame, dict]:
    """
    Aplica nivelación en cascada (+1 sem) y descarte controlado sobre el Tramo 3:
    1. Detecta semanas con oferta > (100% + tolerancia_sobrecupo_pct)% del plan original.
    2. Traslada excedente a w+1 solo si w+1 tiene holgura física (< max_camas) y comercial (<= techo).
    3. Descarta el remanente que aún exceda el techo comercial para evitar picos irreales.
    """
    resumen = {"traslados": {}, "descartes": {}}
    if g3_f is None or g3_f.empty or not sems_t3:
        return g3_f, resumen

    try:
        from app.core.config_provider import get_config
        from app.services.database_sync_service import obtener_plan_aprobado_df
        from app.services.enraizamiento_service import ESQUEJES_POR_CAMA_ESTANDAR
        from app.services.ocupacion_service import calcular_ocupacion_semanal_52w

        cfg = get_config()
        factor_max = 1.0 + max(0.0, float(cfg.get_tolerancia_sobrecupo_pct())) / 100.0
        df_plan = obtener_plan_aprobado_df(db)
        if df_plan is None or df_plan.empty or "Semana" not in df_plan.columns:
            return g3_f, resumen

        col_val = next(
            (c for c in ["Tallos Pedidos (Plan)", "Tallos a Producir (Capacidad)", "Suma de Tallos"] if c in df_plan.columns),
            None,
        )
        if not col_val:
            return g3_f, resumen

        df_p = df_plan.copy()
        df_p["_sem"] = df_p["Semana"].astype(str).str.replace("S", "", regex=False).str.strip()
        df_p["_val"] = pd.to_numeric(df_p[col_val], errors="coerce").fillna(0.0)
        plan_tot_map = df_p.groupby("_sem")["_val"].sum().to_dict()

        col_var = next((c for c in ["Variedad", "variedad"] if c in df_p.columns), None)
        if col_var:
            from app.core.normalizers import normalizar_nombre_variedad
            df_p["_var"] = df_p[col_var].map(normalizar_nombre_variedad)
            plan_var_map = df_p.groupby(["_var", "_sem"])["_val"].sum().to_dict()
        else:
            plan_var_map = {}

        df_oc = calcular_ocupacion_semanal_52w(db)[0]
        camas_map = (
            dict(zip(df_oc["Semana"].astype(str), pd.to_numeric(df_oc["Camas_Ocupadas"], errors="coerce").fillna(0.0)))
            if df_oc is not None and not df_oc.empty
            else {}
        )

        g3_adj = g3_f.copy()
        aprov_vals = []
        try:
            from app.models.models import Variedad
            aprov_vals = [
                float(v.aprov_pp)
                for v in db.query(Variedad.aprov_pp).all()
                if v.aprov_pp is not None and 0.5 <= float(v.aprov_pp) <= 1.0
            ]
        except Exception:
            aprov_vals = []
        aprov_global = (sum(aprov_vals) / len(aprov_vals)) if aprov_vals else 0.806
        tallos_cama = float(ESQUEJES_POR_CAMA_ESTANDAR) * aprov_global

        for i in range(len(sems_t3) - 1, -1, -1):
            sem = sems_t3[i]
            if sem not in g3_adj.columns:
                continue
            plan_w = float(plan_tot_map.get(sem, 0.0))
            if plan_w <= 0:
                continue

            techo_w = plan_w * factor_max
            oferta_w = float(g3_adj[sem].sum())
            exceso_w = oferta_w - techo_w
            if exceso_w <= 1.0:
                continue

            # Paso 1: Intentar trasladar a w+1 dentro de holgura comercial y física
            if i + 1 < len(sems_t3):
                sem_next = sems_t3[i + 1]
                plan_next = float(plan_tot_map.get(sem_next, 0.0))
                if plan_next > 0 and sem_next in g3_adj.columns:
                    oferta_next = float(g3_adj[sem_next].sum())
                    holgura_com = max(0.0, plan_next * factor_max - oferta_next)
                    sem_next_int = _safe_int(str(sem_next).replace("S", "").split(".")[0], 0)
                    max_camas_next = float(cfg.get_capacidad_camas(sem_next_int or sem_next) or 1128.0)
                    camas_next = float(camas_map.get(sem_next, 0.0))
                    holgura_fis = max(0.0, (max_camas_next - camas_next) * tallos_cama)
                    cap_traslado = min(exceso_w, holgura_com, holgura_fis)

                    if cap_traslado > 1.0:
                        # Priorizar variedades con exceso en sem y déficit en sem_next
                        candidatos = []
                        for v in g3_adj.index:
                            val_v = float(g3_adj.at[v, sem])
                            if val_v <= 0:
                                continue
                            ex_v = max(0.0, val_v - float(plan_var_map.get((v, sem), 0.0)) * factor_max)
                            def_next = max(0.0, float(plan_var_map.get((v, sem_next), 0.0)) - float(g3_adj.at[v, sem_next]))
                            candidatos.append((v, val_v, ex_v, def_next))

                        candidatos.sort(key=lambda x: (x[3] > 0, x[2], x[1]), reverse=True)
                        movido_tot = 0.0
                        rem = cap_traslado
                        for v, val_v, ex_v, _ in candidatos:
                            if rem <= 1.0:
                                break
                            mover = min(rem, ex_v if ex_v > 0 else val_v)
                            if mover > 0:
                                g3_adj.at[v, sem] = max(0.0, val_v - mover)
                                g3_adj.at[v, sem_next] = float(g3_adj.at[v, sem_next]) + mover
                                movido_tot += mover
                                rem -= mover

                        if movido_tot > 0:
                            camas_map[sem] = max(0.0, camas_map.get(sem, 0.0) - movido_tot / tallos_cama)
                            camas_map[sem_next] = camas_map.get(sem_next, 0.0) + movido_tot / tallos_cama
                            resumen["traslados"][f"{sem}->{sem_next}"] = round(movido_tot, 0)
                            exceso_w = float(g3_adj[sem].sum()) - techo_w

            # Paso 2: Descarte controlado del remanente que aún supera el techo
            if exceso_w > 1.0:
                descartado_tot = 0.0
                excesos_v = {}
                for v in g3_adj.index:
                    val_v = float(g3_adj.at[v, sem])
                    if val_v <= 0:
                        continue
                    ex_v = max(0.0, val_v - float(plan_var_map.get((v, sem), 0.0)) * factor_max)
                    if ex_v > 0:
                        excesos_v[v] = ex_v

                sum_ex_v = sum(excesos_v.values())
                if sum_ex_v > 0:
                    ratio = min(1.0, exceso_w / sum_ex_v)
                    for v, ex_v in excesos_v.items():
                        recorte = ex_v * ratio
                        g3_adj.at[v, sem] = max(0.0, float(g3_adj.at[v, sem]) - recorte)
                        descartado_tot += recorte

                rem_ex = float(g3_adj[sem].sum()) - techo_w
                if rem_ex > 1.0:
                    tot_actual = float(g3_adj[sem].sum())
                    if tot_actual > 0:
                        factor_esc = max(0.0, techo_w / tot_actual)
                        g3_adj[sem] = g3_adj[sem] * factor_esc
                        descartado_tot += rem_ex

                if descartado_tot > 0:
                    camas_map[sem] = max(0.0, camas_map.get(sem, 0.0) - descartado_tot / tallos_cama)
                    resumen["descartes"][sem] = round(descartado_tot, 0)

        return g3_adj, resumen
    except Exception as e_niv:
        logger.warning(f"Aviso en nivelación/descarte Tramo 3: {e_niv}")
        return g3_f, resumen


def generar_forecast_3_tramos(db, alpha=None, num_ciclos=None, params_por_flor=None, horizonte_semanas=None, usar_ajuste_gdd: bool = True):
    """
    Arquitectura Oficial S&OP en 3 Tramos sin baches, solapamientos ni duplicaciones:
    - Tramo 1 (sems_t1, 10 semanas desde semana actual): Inventario Vivo en Suelo (lotes activos en Siembra).
    - Tramo 2 (sems_t2, 4 semanas de empalme biológico): Enraizamiento Ejecutado en Bancos de Propagación
      (semanas ejecutadas en plataforma que completan su ciclo hacia corte) más la transición de camas de suelo.
    - Tramo 3 (sems_t3, en adelante hasta el horizonte de 52/91 semanas): Pedido Consolidado Maestro / S&OP Aprobado
      para siembras futuras no ejecutadas, garantizando continuidad agronómica perfecta.
    - usar_ajuste_gdd: Desplazamiento fenológico continuo por acumulación térmica GDD (Fase 4.0 - Etapa 4B).
    """
    import json
    from datetime import timedelta, date
    from app.services.forecast_service import isocalendar_to_string, calcular_curvas_dinamicas
    from app.services.enraizamiento_service import sumar_semanas_iso
    from app.models.models import Variedad, Siembra, EstadoSiembra
    from app.services.database_sync_service import obtener_ejecucion_enraizamiento_df

    from app.core.database import db_sede_key
    hoy = date.today()
    total_sems = horizonte_semanas if horizonte_semanas else 52
    try:
        params_key = json.dumps(params_por_flor, sort_keys=True) if params_por_flor else None
    except Exception:
        params_key = str(params_por_flor)
    cache_key = (db_sede_key(db), alpha, num_ciclos, params_key, total_sems, bool(usar_ajuste_gdd), hoy.isoformat())
    cached_df = _CACHE_FORECAST_3_TRAMOS.get(cache_key)
    if cached_df is not None:
        df_copy = cached_df.copy(deep=True)
        df_copy.attrs = dict(cached_df.attrs)
        return df_copy

    semana_actual = isocalendar_to_string(hoy)
    semanas_futuras = [sumar_semanas_iso(semana_actual, i) for i in range(total_sems)]
    meta_cols = ['Flor', 'Color', 'Variedad']
    
    from app.core.normalizers import normalizar_color, normalizar_nombre_variedad, normalizar_tipo_flor
    from app.services.forecast_service import construir_resolver_estacional
    curvas_dinamicas = calcular_curvas_dinamicas(alpha=alpha, num_ciclos=num_ciclos, db=db, params_por_flor=params_por_flor)
    # Resolver estacional compartido (SOP-LOGIC-06): resuelve la curva por la woy de siembra de
    # cada fila, cacheado por woy. Conserva alpha, num_ciclos y params_por_flor por cierre.
    resolver_estacional = construir_resolver_estacional(
        db=db, alpha=alpha, num_ciclos=num_ciclos, params_por_flor=params_por_flor,
    )
    variedades_db = db.query(Variedad).all()
    var_dict = {normalizar_nombre_variedad(v.nombre): v for v in variedades_db}
    v_map = {
        normalizar_nombre_variedad(v.nombre): {
            'Flor': normalizar_tipo_flor(v.flor),
            'Color': normalizar_color(v.color),
            'Variedad': v.nombre.strip(),
        }
        for v in variedades_db
    }

    # 1. Base Suelo (Camas físicas activas en suelo con desplazamiento continuo GDD;
    #    para especies perennes como Alstroemeria, proyección continua semanal en todo el horizonte)
    from sqlalchemy.orm import joinedload
    from app.models.config_models import EspecieCultivoConfig, SedeConfig
    _esp_rows = db.query(EspecieCultivoConfig).filter(EspecieCultivoConfig.activa == True).all()
    _esp_map = {str(e.nombre or "").strip().lower(): e for e in _esp_rows}
    _sede_cfg = db.query(SedeConfig).first()
    _sede_tipo_ciclo = str(getattr(_sede_cfg, "tipo_cultivo", "ciclo_corto") or "ciclo_corto").strip().lower()
    _meta_anual_m2 = float(getattr(_sede_cfg, "meta_tallos_m2_anual", None) or 0.0)

    siembras = (
        db.query(Siembra)
        .options(joinedload(Siembra.variedad), joinedload(Siembra.ubicacion))
        .filter(Siembra.estado == EstadoSiembra.EN_PRODUCCION)
        .all()
    )
    rec_suelo = []
    perennial_vars: set[str] = set()
    _perenne_avg_sem_by_var: dict[str, float] = {}
    _perenne_area_by_var: dict[str, float] = {}

    has_perenne = _sede_tipo_ciclo == "perenne" or any(
        str(getattr(_esp_map.get(str(getattr(s.variedad, "flor", "") or "").strip().lower()), "tipo_ciclo", "") or "").strip().lower() == "perenne"
        for s in siembras if s.variedad
    )
    if has_perenne:
        from sqlalchemy import text as _sqlt
        bloques_activos = sorted({str(s.ubicacion.bloque).strip() for s in siembras if s.ubicacion and s.ubicacion.bloque})
        for s in siembras:
            if not s.variedad:
                continue
            vn_k = normalizar_nombre_variedad(s.variedad.nombre)
            _perenne_area_by_var[vn_k] = _perenne_area_by_var.get(vn_k, 0.0) + float(s.area_m2 or 0.0)
        try:
            sems_rec = [
                r[0]
                for r in db.execute(_sqlt(
                    "SELECT DISTINCT semana_iso FROM recepcion_diaria_poscosecha "
                    "WHERE tallos > 0 ORDER BY semana_iso DESC LIMIT 26"
                )).fetchall()
                if r[0]
            ]
            if sems_rec:
                min_sem_rec = min(sems_rec)
                rec_agg = db.execute(_sqlt(
                    "SELECT variedad, semana_iso, bloque, SUM(COALESCE(tallos, 0)) AS tot "
                    "FROM recepcion_diaria_poscosecha "
                    "WHERE semana_iso >= :min_sem AND tallos > 0 "
                    "GROUP BY variedad, semana_iso, bloque"
                ), {"min_sem": min_sem_rec}).fetchall()
                var_sem_sum: dict[str, dict[str, float]] = {}
                blq_set = set(bloques_activos)
                for v_r, s_r, b_r, tot_r in rec_agg:
                    if blq_set and str(b_r or "").strip() not in blq_set:
                        continue
                    vn_k = normalizar_nombre_variedad(str(v_r or ""))
                    var_sem_sum.setdefault(vn_k, {})[str(s_r)] = var_sem_sum.get(vn_k, {}).get(str(s_r), 0.0) + float(tot_r or 0.0)
                for vn_k, s_dict in var_sem_sum.items():
                    if s_dict:
                        _perenne_avg_sem_by_var[vn_k] = sum(s_dict.values()) / float(len(s_dict))
        except Exception:
            pass

    gdd_cat = None
    clima_pack = None
    if usar_ajuste_gdd:
        try:
            from app.services.fenologia_service import (
                calcular_requerimiento_gdd_variedades,
                obtener_serie_clima_gdd,
                calcular_desplazamiento_gdd_lote,
                proyectar_curva_con_desplazamiento_gdd
            )
            gdd_cat = calcular_requerimiento_gdd_variedades(db=db)
            clima_pack = obtener_serie_clima_gdd(db=db)
        except Exception as e_gdd:
            logger.warning(f"Aviso inicializando fenología GDD en mva_service: {e_gdd}")
            usar_ajuste_gdd = False

    # Lunes ISO de `semana_actual` (el desplazamiento GDD usa isocalendar() lun-dom, y el domingo ya pertenece a la semana entrante)
    fecha_inicio_proyeccion = (hoy + timedelta(days=1)) if hoy.weekday() == 6 else (hoy - timedelta(days=hoy.weekday()))

    for s in siembras:
        var = s.variedad
        if not var or not s.fecha_siembra:
            continue
        _esp_obj = _esp_map.get(str(getattr(var, "flor", "") or "").strip().lower())
        _tipo_ciclo_esp = str(getattr(_esp_obj, "tipo_ciclo", _sede_tipo_ciclo) or _sede_tipo_ciclo).strip().lower()
        v_dyn = curvas_dinamicas.get(var.nombre, {})
        dia_ini = v_dyn.get('dia_inicio', var.dia_inicio or 0)
        curvas = [v_dyn.get(f'c{i}', 0.0) for i in range(1, 16)]
        f_ini = s.fecha_siembra + timedelta(days=dia_ini)

        if _tipo_ciclo_esp == "perenne":
            vn_k = normalizar_nombre_variedad(var.nombre)
            perennial_vars.add(vn_k)
            sem_ini_cosecha = isocalendar_to_string(f_ini)
            avg_v = _perenne_avg_sem_by_var.get(vn_k, 0.0)
            tot_area_v = _perenne_area_by_var.get(vn_k, 0.0)
            if avg_v > 0 and tot_area_v > 0 and float(s.area_m2 or 0.0) > 0:
                tallos_sem = avg_v * (float(s.area_m2) / tot_area_v)
            elif _meta_anual_m2 > 0 and float(s.area_m2 or 0.0) > 0:
                tallos_sem = float(s.area_m2) * (_meta_anual_m2 / 52.0)
            else:
                active_pcts = [float(p) for p in curvas if p and p > 0]
                tallos_sem = (float(s.plantas_sembradas or 0) * sum(active_pcts) / max(1, len(active_pcts))) if active_pcts else 0.0
            if tallos_sem > 0:
                for sem_fut in semanas_futuras:
                    if sem_fut >= sem_ini_cosecha:
                        rec_suelo.append({
                            'Flor': var.flor, 'Color': var.color, 'Variedad': var.nombre,
                            'sem_corte': sem_fut, 'tallos': tallos_sem
                        })
            continue

        if usar_ajuste_gdd and gdd_cat and clima_pack:
            alpha_v = float(v_dyn.get('alpha_usado', alpha if alpha is not None else 1.0))
            desp = calcular_desplazamiento_gdd_lote(
                fecha_siembra=s.fecha_siembra,
                variedad_nombre=var.nombre,
                flor_tipo=var.flor,
                fecha_referencia=date.today(),
                gdd_catalogo=gdd_cat,
                clima_pack=clima_pack,
                solo_fase_reproductiva=True,
                alpha_calibracion=alpha_v
            )
            delta_d = desp.get("delta_dias", 0.0)
            sem_map = proyectar_curva_con_desplazamiento_gdd(
                plantas=s.plantas_sembradas,
                curva_15_dias=curvas,
                fecha_inicio_base=f_ini,
                delta_dias=delta_d,
                fecha_inicio_proyeccion=fecha_inicio_proyeccion
            )
            for sem_corte, tallos in sem_map.items():
                if tallos > 0:
                    rec_suelo.append({
                        'Flor': var.flor, 'Color': var.color, 'Variedad': var.nombre,
                        'sem_corte': sem_corte, 'tallos': tallos
                    })
        else:
            for dia_idx, pct in enumerate(curvas):
                if pct and pct > 0:
                    f_corte = f_ini + timedelta(days=dia_idx)
                    _iso_c = f_corte.isocalendar()
                    sem_corte = f"{_iso_c[0]}{_iso_c[1]:02d}"
                    tallos = s.plantas_sembradas * pct
                    rec_suelo.append({
                        'Flor': var.flor, 'Color': var.color, 'Variedad': var.nombre,
                        'sem_corte': sem_corte, 'tallos': tallos
                    })
    df_suelo = pd.DataFrame(rec_suelo)
    df_suelo_piv = pd.DataFrame()
    if not df_suelo.empty:
        df_suelo_piv = df_suelo.pivot_table(
            index='Variedad', columns='sem_corte', values='tallos', aggfunc='sum', fill_value=0.0
        ).reset_index()

    # 2. Base Enraizamiento Ejecutado (Bancos de propagación activos con Roll-over y Merma Agronómica)
    # Lógica de Negocio S&OP:
    # 1. Si en una semana cerrada en campo la siembra física fue inferior al enraizamiento ejecutado,
    #    el material remanente no sembrado se transfiere automáticamente a la semana siguiente
    #    aplicándole un 2% de merma técnica por envejecimiento en banco / descarte de manipulación.
    # 2. En la semana actual de siembra (202646), se toma lo que aún está PENDIENTE por sembrar
    #    (Enraizamiento S43 - Siembra preliminar ya registrada en suelo) MÁS el saldo acumulado transferido.
    # 3. Las semanas futuras de enraizamiento (S44, S45) entran completas hacia sus semanas de siembra proyectadas.
    df_enr = obtener_ejecucion_enraizamiento_df(db)
    df_bancos = pd.DataFrame()
    max_sem_enr_ejecutada = 0
    if not df_enr.empty and 'Esquejes_Reales' in df_enr.columns:
        df_enr['Sem_Enr_Int'] = pd.to_numeric(df_enr['Semana_Enraizamiento'], errors='coerce').fillna(0).astype(int)
        df_enr_activos = df_enr[df_enr['Esquejes_Reales'] > 0].copy()
        if not df_enr_activos.empty:
            max_sem_enr_ejecutada = int(df_enr_activos['Sem_Enr_Int'].max())
            df_enr_activos['var_norm'] = df_enr_activos['Variedad'].astype(str).str.strip().str.lower()
            df_enr_activos['sem_siembra_proy'] = df_enr_activos['Semana_Enraizamiento'].apply(
                lambda s: sumar_semanas_iso(str(s).split('.')[0], 3)
            )

            # DataFrame auxiliar de plantas físicas en suelo por variedad y semana
            df_s_aux = pd.DataFrame([
                {
                    'var_norm': s.variedad.nombre.strip().lower(),
                    'sem_siembra': isocalendar_to_string(s.fecha_siembra),
                    'plantas': s.plantas_sembradas
                }
                for s in siembras if s.fecha_siembra and s.variedad
            ])

            # Empalme limpio T1 (suelo) <-> T2 (enraizamiento) en la semana de transición (semana_actual - 1):
            # Si la siembra física registrada en semana_actual - 1 aún es parcial frente al enraizamiento
            # ejecutado para ese mismo ciclo, se proyecta el remanente pendiente en esa misma semana de siembra
            # para que los hombros de T1 y T2 se solapen sin desplazar la oferta +1 semana ni generar huecos.
            from app.services.enraizamiento_service import restar_semanas_iso
            sem_ant_inmediata = restar_semanas_iso(semana_actual, 1)
            enr_ant = df_enr_activos[df_enr_activos['sem_siembra_proy'] == sem_ant_inmediata].groupby('var_norm')['Esquejes_Reales'].sum().to_dict()
            suelo_ant = df_s_aux[df_s_aux['sem_siembra'] == sem_ant_inmediata].groupby('var_norm')['plantas'].sum().to_dict()

            # Construir registros para la proyección de enraizamiento
            recs_enr_proj = []

            # A0. Empalme de transición en semana_actual - 1 (enraizamiento pendiente del mismo ciclo):
            for vn in set(enr_ant.keys()):
                pend_ant = max(0.0, float(enr_ant.get(vn, 0.0)) - float(suelo_ant.get(vn, 0.0)))
                if pend_ant > 10.0 and vn in var_dict:
                    vo = var_dict[vn]
                    recs_enr_proj.append({
                        'Variedad': vo.nombre,
                        'Flor': vo.flor,
                        'Color': vo.color,
                        'Semana_Siembra': sem_ant_inmediata,
                        'Esquejes_Para_Siembra (Final)': pend_ant
                    })

            # A. Para la semana actual (en proceso de siembra operativa):
            e_act = df_enr_activos[df_enr_activos['sem_siembra_proy'] == semana_actual].groupby('var_norm')['Esquejes_Reales'].sum().to_dict()
            s_act = df_s_aux[df_s_aux['sem_siembra'] == semana_actual].groupby('var_norm')['plantas'].sum().to_dict()
            todas_vars_act = set(e_act.keys()).union(set(s_act.keys()))

            for vn in todas_vars_act:
                pend_sembrar = max(0.0, e_act.get(vn, 0.0) - s_act.get(vn, 0.0))
                if pend_sembrar > 0 and vn in var_dict:
                    vo = var_dict[vn]
                    recs_enr_proj.append({
                        'Variedad': vo.nombre,
                        'Flor': vo.flor,
                        'Color': vo.color,
                        'Semana_Siembra': semana_actual,
                        'Esquejes_Para_Siembra (Final)': pend_sembrar
                    })

            # B. Para las semanas futuras de bancos (que aún no tienen siembra en suelo, ej. S47, S48):
            df_bancos_futuros = df_enr_activos[df_enr_activos['sem_siembra_proy'] > semana_actual].copy()
            for _, r_bf in df_bancos_futuros.iterrows():
                recs_enr_proj.append({
                    'Variedad': r_bf['Variedad'],
                    'Flor': r_bf.get('Flor', 'Standard'),
                    'Color': r_bf.get('Color', 'Mix'),
                    'Semana_Siembra': r_bf['sem_siembra_proy'],
                    'Esquejes_Para_Siembra (Final)': r_bf['Esquejes_Reales']
                })

            df_bancos = pd.DataFrame(recs_enr_proj)

    df_proy_bancos = proyectar_cosecha_desde_mva(df_bancos, db, curvas_dinamicas=curvas_dinamicas, var_dict=var_dict, resolver_estacional=resolver_estacional) if not df_bancos.empty else pd.DataFrame()

    # 3. Base Pedido Consolidado Maestro (Directo desde Base de Datos SQLite)
    # BLINDAJE: El pedido futuro toma siembras a partir de semanas de enraizamiento no ejecutadas
    # Si la última semana ejecutada de enraizamiento es 202645, su siembra proyectada es 202648.
    # Por lo tanto, el pedido futuro arranca estrictamente en siembras >= 202649 para no duplicar 202648.
    from app.services.database_sync_service import obtener_plan_aprobado_detallado_df
    df_ped_fut = pd.DataFrame()
    df_det = obtener_plan_aprobado_detallado_df(db)
    
    if max_sem_enr_ejecutada > 0:
        # 100% Móvil y Dinámico según calendario ISO:
        # Se toma la última semana ejecutada de bancos, se proyecta su siembra (+3 semanas)
        # y el pedido maestro toma a partir de la siguiente semana de siembra (+4 semanas en total).
        sem_siem_umbral = int(sumar_semanas_iso(str(max_sem_enr_ejecutada), 4))
    else:
        sem_siem_umbral = int(sumar_semanas_iso(semana_actual, 3))

    if not df_det.empty and 'Esquejes' in df_det.columns:
        df_det['sem_siem_int'] = pd.to_numeric(df_det['Semana_Siembra'], errors='coerce').fillna(0).astype(int)
        df_ped_fut = df_det[df_det['sem_siem_int'] >= sem_siem_umbral].copy()
        df_ped_fut['Esquejes_Para_Siembra (Final)'] = df_ped_fut['Esquejes']
    else:
        df_mva_ped = generar_plan_mva(filepath=None, week_is="Pedido", db=db)
        if not df_mva_ped.empty and 'Semana_Siembra' in df_mva_ped.columns:
            df_mva_ped['sem_siem_int'] = pd.to_numeric(df_mva_ped['Semana_Siembra'], errors='coerce').fillna(0).astype(int)
            df_ped_fut = df_mva_ped[df_mva_ped['sem_siem_int'] >= sem_siem_umbral].copy()

    # Aplicación de Capacidad Finita (1,168 -> 1,128 camas incl. B07) e Índice Histórico de Cumplimiento
    resumen_capacidad_finita = {}
    if not df_ped_fut.empty:
        try:
            from app.services.capacidad_finita_service import (
                calcular_indice_cumplimiento_siembra,
                calcular_ocupacion_suelo_y_bancos,
                aplicar_capacidad_finita_pedido_mva
            )
            tasa_cumpl_map = calcular_indice_cumplimiento_siembra(db)
            camas_occ_base = calcular_ocupacion_suelo_y_bancos(
                siembras=siembras,
                df_bancos=df_bancos,
                var_dict=var_dict,
                curvas_dinamicas=curvas_dinamicas,
                excluir_inv=True,
                resolver_estacional=resolver_estacional,
            )
            df_ped_fut_ejec, resumen_capacidad_finita = aplicar_capacidad_finita_pedido_mva(
                df_ped_fut=df_ped_fut,
                camas_ocupadas=camas_occ_base,
                tasa_cumpl_map=tasa_cumpl_map,
                var_dict=var_dict,
                curvas_dinamicas=curvas_dinamicas,
                resolver_estacional=resolver_estacional,
            )
            df_ped_fut = df_ped_fut_ejec
        except Exception as e_cap:
            logger.warning(f"Aviso aplicando capacidad finita a Pedido MVA: {e_cap}")

    df_proy_ped = proyectar_cosecha_desde_mva(df_ped_fut, db, curvas_dinamicas=curvas_dinamicas, var_dict=var_dict, resolver_estacional=resolver_estacional) if not df_ped_fut.empty else pd.DataFrame()

    # -------------------------------------------------------------
    # Segmentación Dinámica y Canónica de los 3 Tramos S&OP
    # -------------------------------------------------------------
    # Tramo 1 (sems_t1): Estrictamente 10 semanas de Inventario Vivo en Suelo
    sems_t1 = semanas_futuras[:10] if len(semanas_futuras) >= 10 else semanas_futuras
    
    # Tramo 2 (sems_t2): Estrictamente 4 semanas de Enraizamiento Ejecutado en plataforma
    sems_restantes = [s for s in semanas_futuras if s not in sems_t1]
    sems_t2 = sems_restantes[:4] if len(sems_restantes) >= 4 else sems_restantes
    
    # Tramo 3 (sems_t3): De la semana 15 en adelante (Pedido Consolidado Aprobado MVA)
    sems_t3 = [s for s in sems_restantes if s not in sems_t2]

    def pivot_df(df_src, semanas):
        if df_src is None or df_src.empty:
            return pd.DataFrame()
        d = df_src.copy()
        d['var_norm'] = d['Variedad'].map(normalizar_nombre_variedad)
        cols = [c for c in semanas if c in d.columns]
        if not cols:
            return pd.DataFrame(0.0, index=d['var_norm'].unique(), columns=semanas)
        return d.groupby('var_norm')[cols].sum().reindex(columns=semanas, fill_value=0.0)

    # g1: Suelo puro en las 10 semanas vivas (sems_t1)
    g1 = pivot_df(df_suelo_piv, sems_t1)

    # g2: Enraizamiento en bancos para sems_t2 + remanente biológico de suelo + flor del Pedido Aprobado en transición
    # BLINDAJE S&OP: Las semanas de transición (ej. 202705 y 202706) reciben la flor de los bancos ejecutados
    # MÁS la flor que el Pedido Consolidado Aprobado proyecta cosechar en esas mismas semanas para evitar
    # que queden castigadas o desabastecidas artificialmente sin el pedido comercial.
    g2_bancos = pivot_df(df_proy_bancos, sems_t2)
    g2_suelo = pivot_df(df_suelo_piv, sems_t2)
    g2_ped = pivot_df(df_proy_ped, sems_t2)
    
    vars_g2 = sorted(list(set(list(g2_bancos.index) + list(g2_suelo.index) + list(g2_ped.index))))
    g2 = g2_bancos.reindex(index=vars_g2, fill_value=0.0).add(
        g2_suelo.reindex(index=vars_g2, fill_value=0.0), fill_value=0.0
    ).add(
        g2_ped.reindex(index=vars_g2, fill_value=0.0), fill_value=0.0
    )

    # g3: Pedido Consolidado Maestro en sems_t3 + remanente biológico de bancos
    #     (+ oferta continua en suelo para especies perennes sin reemplazo por pedido)
    g3_ped = pivot_df(df_proy_ped, sems_t3)
    g3_bancos = pivot_df(df_proy_bancos, sems_t3)
    g3_suelo_per = pivot_df(df_suelo_piv, sems_t3) if perennial_vars else pd.DataFrame()
    if not g3_suelo_per.empty:
        g3_suelo_per = g3_suelo_per.loc[g3_suelo_per.index.isin(perennial_vars)]
    vars_g3 = sorted(list(set(list(g3_ped.index) + list(g3_bancos.index) + list(g3_suelo_per.index))))
    g3 = g3_ped.reindex(index=vars_g3, fill_value=0.0).add(
        g3_bancos.reindex(index=vars_g3, fill_value=0.0), fill_value=0.0
    ).add(
        g3_suelo_per.reindex(index=vars_g3, fill_value=0.0), fill_value=0.0
    )

    # Catálogo unificado de variedades
    all_vars = sorted(list(set(list(g1.index) + list(g2.index) + list(g3.index))))
    g1_f = g1.reindex(index=all_vars, fill_value=0.0) if not g1.empty else pd.DataFrame(0.0, index=all_vars, columns=sems_t1)
    g2_f = g2.reindex(index=all_vars, fill_value=0.0) if not g2.empty else pd.DataFrame(0.0, index=all_vars, columns=sems_t2)
    g3_f = g3.reindex(index=all_vars, fill_value=0.0) if not g3.empty else pd.DataFrame(0.0, index=all_vars, columns=sems_t3)
    g3_f, nivelacion_t3_resumen = _aplicar_nivelacion_y_descarte_tramo3(g3_f, sems_t3, db)
    
    g_comb = pd.concat([g1_f, g2_f, g3_f], axis=1)
    
    records = []
    for vn in all_vars:
        m = v_map.get(vn, {'Flor': 'Desconocido', 'Color': 'Desconocido', 'Variedad': vn.title()})
        recs = {**m, **g_comb.loc[vn].to_dict()}
        records.append(recs)
        
    semanas_totales_ord = sems_t1 + sems_t2 + sems_t3
    if not records:
        return pd.DataFrame(columns=meta_cols + semanas_totales_ord)
    df_res = pd.DataFrame(records)
    cols_order = meta_cols + [c for c in semanas_totales_ord if c in df_res.columns]
    df_res = df_res[cols_order].fillna(0.0).drop_duplicates(subset=['Variedad'])

    # -------------------------------------------------------------
    # Ajuste Operativo S&OP: Aguante de Flor de Sábado Pre-Temporada
    # -------------------------------------------------------------
    # En temporadas con corte de domingo a domingo (San Valentín, Madres),
    # el sábado inmediatamente anterior no se corta. La fracción de flor
    # aguantada en cama se cosecha el domingo de apertura de la temporada alta.
    # Desplazamos ese volumen retenido desde la semana previa a la de inicio.
    try:
        from app.core.config_provider import get_config
        saved_seasons_cfg = get_config().get_temporadas()
        
        tot_h_std = 41.5
        pct_sab_teorico = 5.0 / tot_h_std
        split_sab_default = {
            "Daisy": {"Viernes": 0.50, "Domingo": 0.50},
            "Cushion": {"Viernes": 0.30, "Domingo": 0.70},
            "Novelty": {"Viernes": 0.35, "Domingo": 0.65}
        }

        for s_cfg in saved_seasons_cfg:
            if s_cfg.get("Domingo Activo", False):
                s_ini_str = str(s_cfg.get("Semana Inicio", "")).split('.')[0].strip()
                if s_ini_str:
                    s_prev_str = sumar_semanas_iso(s_ini_str, -1)
                    if s_prev_str in df_res.columns and s_ini_str in df_res.columns:
                        splits_season = s_cfg.get("Distribucion Sabado Previo", split_sab_default)
                        for idx_r, row_r in df_res.iterrows():
                            fl_r = row_r.get('Flor', 'Daisy')
                            sp_r = splits_season.get(fl_r, split_sab_default.get(fl_r, {"Viernes": 0.40, "Domingo": 0.60}))
                            vol_prev_r = row_r[s_prev_str]
                            if vol_prev_r > 0:
                                t_sab_r = vol_prev_r * pct_sab_teorico
                                t_dom_extra_r = t_sab_r * sp_r.get("Domingo", 0.60)
                                df_res.at[idx_r, s_prev_str] = max(0.0, df_res.at[idx_r, s_prev_str] - t_dom_extra_r)
                                df_res.at[idx_r, s_ini_str] = df_res.at[idx_r, s_ini_str] + t_dom_extra_r
    except Exception as e_cfg:
        logger.warning(f"Aviso aplicando aguante de flor de sábado pre-temporada: {e_cfg}")

    df_res.attrs['tramos'] = {
        'sems_t1': sems_t1,
        'sems_t2': sems_t2,
        'sems_t3': sems_t3
    }
    df_res.attrs['capacidad_finita'] = resumen_capacidad_finita
    df_res.attrs['nivelacion_tramo3'] = nivelacion_t3_resumen
    df_stored = df_res.copy(deep=True)
    df_stored.attrs = dict(df_res.attrs)
    _CACHE_FORECAST_3_TRAMOS[cache_key] = df_stored
    return df_res
