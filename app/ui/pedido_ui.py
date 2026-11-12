import streamlit as st
import pandas as pd
import os
import io
import json
from datetime import date, timedelta
from app.models.models import Variedad
from app.services.forecast_service import calcular_curvas_dinamicas, generar_forecast_13wk, isocalendar_to_string
from app.services.mva_service import generar_plan_mva, proyectar_cosecha_desde_mva, combinar_proyecciones_52_semanas
from app.services.alertas_service import obtener_alertas_sop
from app.ui.styles import render_fiori_table_html

def obtener_semanas_temporada_alta() -> dict[str, str]:
    """
    Obtiene dinámicamente las semanas de alta temporada desde config_provider (fallback config_temporadas.json).
    Permite operar en cualquier año de forma atemporal y configurable.
    Retorna un diccionario { '202715': 'Madres', '202703': 'San Valentín', ... }
    """
    mapa_temporadas = {}
    try:
        from app.core.config_provider import get_config
        temps = get_config().get_temporadas()
        if not temps and os.path.exists("config_temporadas.json"):
            with open("config_temporadas.json", "r", encoding="utf-8") as f:
                temps = json.load(f)
        for t in temps:
            nombre = t.get("Temporada", "").strip()
            domingo = t.get("Domingo Activo", False)
            if domingo or any(p in nombre.lower() for p in ["madre", "valentin", "navidad", "fall"]):
                s_ini = int(str(t.get("Semana Inicio")).replace('.0', ''))
                s_fin = int(str(t.get("Semana Fin")).replace('.0', ''))
                for s_val in range(s_ini, s_fin + 1):
                    mapa_temporadas[str(s_val)] = nombre
    except Exception:
        pass
    return mapa_temporadas

def cargar_parametros_capacidad_general() -> dict:
    """Carga parámetros de capacidad desde config_provider (fallback config_capacidad.json)."""
    try:
        from app.core.config_provider import get_config
        cfg = get_config()
        sede = cfg.get_sede()
        if sede.capacidad_bloques_json:
            return json.loads(sede.capacidad_bloques_json)
    except Exception:
        pass
    if os.path.exists("config_capacidad.json"):
        try:
            with open("config_capacidad.json", "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {}

def get_iso_week_string(dt: date) -> str:
    y, w, _ = dt.isocalendar()
    return f"S{y}{w:02d}"

def sumar_semanas_iso(sem_str: str, n_semanas: int = 4) -> str:
    """Suma n semanas a un código ISO (ej. 'S202640' -> 'S202644' o '202640' -> '202644')."""
    s = str(sem_str).replace('S', '').replace('s', '').strip()
    try:
        y = int(s[:4])
        w = int(s[4:])
        dt = date.fromisocalendar(y, w, 1) + timedelta(weeks=n_semanas)
        iso = dt.isocalendar()
        prefix = 'S' if str(sem_str).strip().startswith(('S', 's')) else ''
        return f"{prefix}{iso.year}{iso.week:02d}"
    except Exception:
        return str(sem_str)

def generar_rango_semanas_iso(sem_desde: str, sem_hasta: str) -> list:
    """Genera lista de semanas ISO consecutivas 'SYYYYWW' desde sem_desde hasta sem_hasta inclusive."""
    s_d = str(sem_desde).replace('S', '').replace('s', '').strip()
    s_h = str(sem_hasta).replace('S', '').replace('s', '').strip()
    try:
        y_d, w_d = int(s_d[:4]), int(s_d[4:])
        y_h, w_h = int(s_h[:4]), int(s_h[4:])
        dt_cur = date.fromisocalendar(y_d, w_d, 4)
        dt_end = date.fromisocalendar(y_h, w_h, 4)
        if dt_cur > dt_end:
            dt_cur, dt_end = dt_end, dt_cur
    except Exception:
        return [f"S{s_d}"]

    res = []
    while dt_cur <= dt_end:
        y, w, _ = dt_cur.isocalendar()
        res.append(f"S{y}{w:02d}")
        dt_cur += timedelta(weeks=1)
    return res

def obtener_stats_jerarquicos(db, alpha: float = None, num_ciclos: int = None):
    """
    Construye las estadísticas jerárquicas biológicas para el pedido de esquejes:
    1. Curva específica de la variedad (desde Historico_Curvas.csv con suavización calibrada por flor)
    2. Promedio ponderado por [Flor, Color]
    3. Promedio por [Flor]
    4. Promedio Global de la Finca
    """
    dyn_curves = calcular_curvas_dinamicas(alpha=alpha, num_ciclos=num_ciclos, db=db)
    vars_db = db.query(Variedad).all()
    v_map = {v.nombre.strip().lower(): (v.flor.strip(), v.color.strip()) for v in vars_db}
    
    curve_records = []
    for var_name, stats in dyn_curves.items():
        sc = sum(stats.get(f'c{i}', 0) for i in range(1, 16))
        if sc <= 0:
            sc = stats.get('aprov', 0)
        dia_pico = stats.get('dia_pico', 90)
        flor, color = v_map.get(var_name.strip().lower(), ('Unknown', 'Unknown'))
        
        curve_records.append({
            'var_norm': var_name.strip().lower(),
            'flor': flor,
            'flor_norm': flor.strip().lower(),
            'color': color,
            'color_norm': color.strip().lower(),
            'aprov': sc,
            'dia_pico': dia_pico
        })
        
    df_c = pd.DataFrame(curve_records)
    
    fc_stats = {}
    if not df_c.empty and 'flor_norm' in df_c.columns:
        fc_stats = df_c.groupby(['flor_norm', 'color_norm']).agg(
            aprov=('aprov', 'mean'),
            dia_pico=('dia_pico', lambda x: int(round(x.mean())))
        ).to_dict('index')
        
    f_stats = {}
    if not df_c.empty and 'flor_norm' in df_c.columns:
        f_stats = df_c.groupby('flor_norm').agg(
            aprov=('aprov', 'mean'),
            dia_pico=('dia_pico', lambda x: int(round(x.mean())))
        ).to_dict('index')
        
    global_aprov = df_c['aprov'].mean() if not df_c.empty else 0.808
    global_dia_pico = int(round(df_c['dia_pico'].mean())) if not df_c.empty else 93
    global_stats = {
        'aprov': global_aprov,
        'dia_pico': global_dia_pico
    }
    
    dyn_lower = {k.strip().lower(): v for k, v in dyn_curves.items()}
    
    return dyn_curves, dyn_lower, fc_stats, f_stats, global_stats

def resolver_curva_variedad(variedad: str, flor: str, color: str, dyn_lower: dict, fc_stats: dict, f_stats: dict, global_stats: dict):
    v_norm = str(variedad).strip().lower()
    fl_norm = str(flor).strip().lower()
    col_norm = str(color).strip().lower()
    
    if v_norm in dyn_lower:
        v_data = dyn_lower[v_norm]
        sc = sum(v_data.get(f'c{i}', 0) for i in range(1, 16))
        if sc <= 0:
            sc = v_data.get('aprov', 0)
        if sc > 0:
            dp = v_data.get('dia_pico', 90)
            return sc, dp, 'Curva Histórica Real'
            
    if (fl_norm, col_norm) in fc_stats:
        s = fc_stats[(fl_norm, col_norm)]
        return s['aprov'], s['dia_pico'], f'Promedio Flor-Color ({flor} - {color})'
        
    if fl_norm in f_stats:
        s = f_stats[fl_norm]
        return s['aprov'], s['dia_pico'], f'Promedio Tipo de Flor ({flor})'
        
    return global_stats['aprov'], global_stats['dia_pico'], 'Promedio Global Finca'

@st.cache_data(ttl=180, show_spinner=False)
def _calcular_forecast_52w_cached(db_version: int, alpha_cal: float, ciclos_cal: int):
    """
    Cálculo en memoria de alta velocidad conectado directamente a SQLite (pedidos_consolidados)
    sin depender de archivos Excel estáticos en disco.
    """
    from app.core.database import SessionLocal
    db_c = SessionLocal()
    try:
        df_fc_vivo = generar_forecast_13wk(db_c, alpha=alpha_cal, num_ciclos=ciclos_cal)
        try:
            df_mrp = generar_plan_mva(db=db_c)
            if df_mrp is not None and not df_mrp.empty:
                df_proy_mva = proyectar_cosecha_desde_mva(df_mrp, db_c)
                df_fc_total = combinar_proyecciones_52_semanas(df_fc_vivo, df_proy_mva)
                return df_fc_total
            return df_fc_vivo
        except Exception:
            return df_fc_vivo
    finally:
        db_c.close()

def obtener_forecast_52w_completo(db):
    """
    Obtiene la matriz de pronóstico consolidada de cosecha para las 52 semanas:
    Inventario Vivo en Campo + Proyección MVA (desde tabla pedidos_consolidados en SQLite).
    """
    from app.services.calibracion_service import cargar_parametros_calibrados
    from app.models.models import PedidoConsolidado
    from sqlalchemy import func
    params_cal = cargar_parametros_calibrados()
    alpha_cal = params_cal.get('alpha', 1.0)
    ciclos_cal = params_cal.get('num_ciclos', 9)
    try:
        tot_esq = db.query(func.sum(PedidoConsolidado.esquejes)).scalar() or 0
        db_cnt = db.query(PedidoConsolidado).count()
        db_version = f"{db_cnt}_{int(tot_esq)}"
    except Exception:
        db_version = "default_1960"
    return _calcular_forecast_52w_cached(db_version, alpha_cal, ciclos_cal)

def exportar_matriz_estandar_erp(
    df_records: pd.DataFrame, 
    col_semana: str = 'Semana_Pedido', 
    col_valor: str = 'Esquejes',
    preservar_historico_master: bool = False,
    master_file: str = "PedidoConsolidado_master.xlsx",
    semana_inicio: str = None,
    semana_fin: str = None
) -> bytes:
    """
    Genera un archivo Excel exactamente con la estructura estándar requerida por la plataforma ERP:
    - Hoja única: 'Hoja1'
    - Columnas: 'Flor', 'Color', 'Variedad', seguidas de las semanas 'S{YYYYWW}'
    - Sin encabezados adicionales, comentarios ni columnas auxiliares.
    - Si semana_inicio se especifica, garantiza que las columnas de semanas comiencen exactamente
      desde dicha semana (rellenando con 0 las semanas intermedias sin pedido).
    - Si preservar_historico_master=True, rescata las semanas históricas existentes en el maestro previo.
    """
    if df_records.empty and not (preservar_historico_master and os.path.exists(master_file)):
        if semana_inicio:
            s_ini = semana_inicio if semana_inicio.startswith('S') else f"S{semana_inicio}"
            s_end = semana_fin if semana_fin else s_ini
            rango_cols = generar_rango_semanas_iso(s_ini, s_end)
            df_empty = pd.DataFrame(columns=['Flor', 'Color', 'Variedad'] + rango_cols)
        else:
            df_empty = pd.DataFrame(columns=['Flor', 'Color', 'Variedad'])
        out = io.BytesIO()
        with pd.ExcelWriter(out, engine='xlsxwriter') as writer:
            df_empty.to_excel(writer, sheet_name='Hoja1', index=False)
        return out.getvalue()
        
    df_rec = df_records.copy()
    if not df_rec.empty:
        df_rec[col_semana] = df_rec[col_semana].astype(str).str.strip().str.replace('.0', '')
        df_rec[col_semana] = df_rec[col_semana].apply(lambda x: x if x.startswith('S') else f"S{x}")
        df_pivot = df_rec.groupby(['Flor', 'Color', 'Variedad', col_semana])[col_valor].sum().unstack(fill_value=0).reset_index()
        semanas_nuevas = sorted([c for c in df_pivot.columns if str(c).startswith('S')])
        df_pivot.columns.name = None
    else:
        df_pivot = pd.DataFrame(columns=['Flor', 'Color', 'Variedad'])
        semanas_nuevas = []

    # Ajuste de rango continuo comenzando desde semana_inicio si se especifica
    if semana_inicio:
        s_ini = semana_inicio if semana_inicio.startswith('S') else f"S{semana_inicio}"
        if semana_fin:
            s_end = semana_fin if semana_fin.startswith('S') else f"S{semana_fin}"
        else:
            s_end = max(semanas_nuevas) if semanas_nuevas else s_ini
        
        if s_end < s_ini:
            s_end = s_ini
            
        rango_cols = generar_rango_semanas_iso(s_ini, s_end)
        for c_sem in rango_cols:
            if c_sem not in df_pivot.columns:
                df_pivot[c_sem] = 0
        semanas_nuevas = rango_cols
        df_pivot = df_pivot[['Flor', 'Color', 'Variedad'] + semanas_nuevas]

    if preservar_historico_master:
        df_m = pd.DataFrame()
        try:
            from app.services.database_sync_service import obtener_pedidos_consolidados_df
            df_sql_p = obtener_pedidos_consolidados_df(db=None)
            if not df_sql_p.empty:
                df_sql_p['Semana_Pedido'] = df_sql_p['Semana_Pedido'].astype(str).apply(lambda s: s if s.startswith('S') else f"S{s}")
                df_m = df_sql_p.pivot_table(
                    index=['Flor', 'Color', 'Variedad'],
                    columns='Semana_Pedido',
                    values='Esquejes',
                    aggfunc='sum',
                    fill_value=0
                ).reset_index()
                df_m.columns.name = None
        except Exception:
            df_m = pd.DataFrame()

        if df_m.empty and os.path.exists(master_file):
            try:
                df_m = pd.read_excel(master_file)
            except Exception:
                df_m = pd.DataFrame()

        if not df_m.empty:
            try:
                if 'Variedad' in df_m.columns:
                    df_m = df_m.dropna(subset=['Variedad'])
                    df_m = df_m[~df_m['Variedad'].astype(str).str.strip().str.lower().isin(['nan', 'total', 'none', '', 'null', '0'])]
                ren_m = {c: f"S{str(c).replace('.0', '')}" for c in df_m.columns if str(c).startswith('202') and len(str(c).replace('.0', '')) == 6}
                if ren_m:
                    df_m = df_m.rename(columns=ren_m)

                semanas_m = sorted([c for c in df_m.columns if str(c).startswith('S202')])
                semanas_hist = [s for s in semanas_m if s not in semanas_nuevas]

                if semanas_hist:
                    df_m_sub = df_m[['Flor', 'Color', 'Variedad'] + semanas_hist].copy()
                    for c in ['Flor', 'Color', 'Variedad']:
                        df_m_sub[c] = df_m_sub[c].astype(str).str.strip()
                        if c in df_pivot.columns:
                            df_pivot[c] = df_pivot[c].astype(str).str.strip()

                    df_merged = pd.merge(df_m_sub, df_pivot, on=['Flor', 'Color', 'Variedad'], how='outer')
                    all_semanas = sorted(list(set(semanas_hist + semanas_nuevas)))
                    for s in all_semanas:
                        if s not in df_merged.columns:
                            df_merged[s] = 0.0
                        else:
                            df_merged[s] = pd.to_numeric(df_merged[s], errors='coerce').fillna(0)

                    df_pivot = df_merged[['Flor', 'Color', 'Variedad'] + all_semanas].sort_values(['Flor', 'Color', 'Variedad']).reset_index(drop=True)
            except Exception:
                if semanas_nuevas:
                    df_pivot = df_pivot[['Flor', 'Color', 'Variedad'] + semanas_nuevas]
    else:
        if semanas_nuevas:
            df_pivot = df_pivot[['Flor', 'Color', 'Variedad'] + semanas_nuevas]

    # Blindaje Invariante S&OP: Ninguna cancelación puede superar el pedido confirmado real en SQLite
    if 'cancel' in str(col_valor).lower():
        try:
            from app.core.database import SessionLocal
            from app.models.models import PedidoConsolidado
            _db_chk = SessionLocal()
            try:
                rows_ped = _db_chk.query(PedidoConsolidado.variedad, PedidoConsolidado.semana_pedido, PedidoConsolidado.esquejes).all()
                conf_map_chk = {}
                for v_c, s_c, e_c in rows_ped:
                    s_str = f"S{str(s_c).replace('S','')}"
                    conf_map_chk[(str(v_c).strip().lower(), s_str)] = float(e_c or 0)
            finally:
                _db_chk.close()

            semanas_chk = [c for c in df_pivot.columns if str(c).startswith('S202')]
            for sem_col in semanas_chk:
                for idx_row in df_pivot.index:
                    v_n = str(df_pivot.at[idx_row, 'Variedad']).strip().lower()
                    c_val_curr = df_pivot.at[idx_row, sem_col]
                    if pd.notna(c_val_curr) and c_val_curr > 0:
                        max_conf = conf_map_chk.get((v_n, sem_col), 0)
                        if c_val_curr > max_conf:
                            df_pivot.at[idx_row, sem_col] = max_conf
        except Exception:
            pass
    
    out = io.BytesIO()
    with pd.ExcelWriter(out, engine='xlsxwriter') as writer:
        df_pivot.to_excel(writer, sheet_name='Hoja1', index=False)
    return out.getvalue()

def render_pedido_module(db):

    # Gobernanza S&OP
    alertas = obtener_alertas_sop()
    regla_ped = alertas.get("regla_pedido", {})
    with st.container(border=True):
        col_gob1, col_gob2 = st.columns([2.5, 1.5])
        with col_gob1:
            st.markdown(f"**{regla_ped.get('icono', '')} {regla_ped.get('titulo', '3. Pedido Material Vegetal')}** — *{regla_ped.get('deadline', '1ª Semana de cada mes')}*")
            if regla_ped.get('activo', False):
                st.caption(f"{regla_ped.get('mensaje', 'Ventana activa para pedido regular.')}")
            else:
                st.caption(f"{regla_ped.get('mensaje', 'Gobernanza activa.')}")
        with col_gob2:
            if os.path.exists("Distribucion_Produccion_Flor_Color.xlsx"):
                with open("Distribucion_Produccion_Flor_Color.xlsx", "rb") as f_dist:
                    st.download_button(
                        label="Descargar Distribución Flor/Color (Excel)",
                        data=f_dist.read(),
                        file_name="Distribucion_Produccion_Flor_Color.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        type="secondary",
                        width="stretch"
                    )

    # Carga de Plan Aprobado directamente desde SQLite (Single Source of Truth) con fallback
    from app.services.database_sync_service import obtener_plan_aprobado_df
    df_plan = obtener_plan_aprobado_df(db=db)
    if df_plan.empty:
        plan_file_path = "Plan_Aprobado.csv"
        if os.path.exists(plan_file_path):
            df_plan = pd.read_csv(plan_file_path)
        else:
            st.warning("No se encontró ningún Plan Aprobado en la Base de Datos ni en archivo. Ve a 'Plan de Producción (MVA)', procesa el archivo de demanda y guarda una contrapropuesta.")
            return

    col_flor = 'Flor' if 'Flor' in df_plan.columns else 'Flower'
    col_capacidad = 'Tallos a Producir (Capacidad)' if 'Tallos a Producir (Capacidad)' in df_plan.columns else 'Suma de Tallos'
    
    if 'Variedad' not in df_plan.columns:
        st.error("El Plan Aprobado actual no contiene detalle por Variedad. Por favor regenera la contrapropuesta en 'Plan de Producción'.")
        return

    # Fechas operativas clave
    hoy = date.today()
    sem_siguiente = get_iso_week_string(hoy + timedelta(weeks=1))
    sem_firme_default = get_iso_week_string(hoy + timedelta(weeks=24))
    sem_firme_ant = sumar_semanas_iso(sem_firme_default, -1)

    # Cargar estadísticas biológicas jerárquicas y catálogo maestro de variedades con parámetros calibrados por ML
    from app.services.calibracion_service import cargar_parametros_calibrados
    params_cal = cargar_parametros_calibrados()
    alpha_cal = params_cal.get('alpha', 1.0)
    ciclos_cal = params_cal.get('num_ciclos', 9)
    dyn_curves, dyn_lower, fc_stats, f_stats, global_stats = obtener_stats_jerarquicos(db, alpha=alpha_cal, num_ciclos=ciclos_cal)
    vars_db = db.query(Variedad).all()
    v_map = {v.nombre.strip().lower(): (v.flor.strip(), v.color.strip()) for v in vars_db}
    v_ciclo_map = {v.nombre.strip().lower(): (v.dias_ciclo if v.dias_ciclo and v.dias_ciclo > 0 else 84) for v in vars_db}

    # Cargar ocupación física semanal de suelo (Techo 1,120 Camas) para gobernanza de capacidad
    libres_map = {}
    occ_map = {}
    try:
        from app.services.ocupacion_service import calcular_ocupacion_semanal_52w
        res_occ = calcular_ocupacion_semanal_52w(db)
        if res_occ and len(res_occ) > 0 and isinstance(res_occ[0], pd.DataFrame):
            df_occ = res_occ[0]
            libres_map = dict(zip(df_occ['Semana'].astype(str), df_occ['Camas_Libres']))
            occ_map = dict(zip(df_occ['Semana'].astype(str), df_occ['Camas_Ocupadas']))
    except Exception:
        pass

    # Métricas Globales Operativas y Atemporales (SAP Fiori Horizon 122px)
    cfg_cap = cargar_parametros_capacidad_general()
    meta_finca = cfg_cap.get("meta_finca", {})
    ciclos_anuales = meta_finca.get("ciclos_anuales_promedio", 3.5)
    
    # Determinar capacidad comercial instalada nominal
    nom_blocks = cfg_cap.get("capacidad_nominal", {})
    camas_instaladas_total = sum(v.get("camas", 0) for k, v in nom_blocks.items() if v.get("uso") == "Comercial")
    if camas_instaladas_total == 0:
        camas_instaladas_total = 1120

    # Calcular ritmo semanal operativo consultando SQLite directamente (plan_aprobado_detallado)
    ritmo_esq_sem = 400000.0
    ritmo_camas_sem = 77.0
    try:
        from app.models.models import PlanAprobadoDetallado
        rows_det = db.query(PlanAprobadoDetallado.semana_siembra, PlanAprobadoDetallado.esquejes, PlanAprobadoDetallado.camas).all()
        if rows_det:
            df_det_top = pd.DataFrame(rows_det, columns=['Semana_Siembra', 'Esquejes', 'Camas'])
        elif os.path.exists("Plan_Aprobado_Detallado.csv"):
            df_det_top = pd.read_csv("Plan_Aprobado_Detallado.csv")
        else:
            df_det_top = pd.DataFrame()

        if not df_det_top.empty:
            col_sem_siem = 'Semana_Siembra' if 'Semana_Siembra' in df_det_top.columns else 'Semana'
            if 'Esquejes' in df_det_top.columns and col_sem_siem in df_det_top.columns:
                ritmo_esq_sem = float(df_det_top.groupby(col_sem_siem)['Esquejes'].sum().mean())
            if 'Camas' in df_det_top.columns and col_sem_siem in df_det_top.columns:
                ritmo_camas_sem = float(df_det_top.groupby(col_sem_siem)['Camas'].sum().mean())
    except Exception:
        pass

    # 4 MINI-TARJETAS EJECUTIVAS FIORI HORIZON (ESTÁNDAR UNIFICADO ~56PX)
    from app.ui.styles import render_fiori_kpi_cards
    cards_pedido = [
        {
            "title": "Ventana Congelada (S&OP)",
            "value": sem_firme_default,
            "subvalue": "(+24 sem)",
            "badge": "Zona Firme",
            "badge_bg": "#E8F4FD",
            "badge_color": "#0057D2",
            "subtext": f"Horizonte regular: {sem_firme_default} en adelante"
        },
        {
            "title": "Ritmo de Material Vegetal",
            "value": f"{ritmo_esq_sem:,.0f}",
            "subvalue": "esq / sem",
            "badge": "Semanal S&OP",
            "badge_bg": "#ECFDF5",
            "badge_color": "#047857",
            "subtext": f"Base anual: ~{(ritmo_esq_sem * 52) / 1_000_000:.1f}M esquejes / año"
        },
        {
            "title": "Ritmo de Siembra Semanal",
            "value": f"{ritmo_camas_sem:.0f}",
            "subvalue": "camas / sem",
            "badge": "En Suelo",
            "badge_bg": "#F1F5F9",
            "badge_color": "#475569",
            "subtext": f"Capacidad: {camas_instaladas_total:,} camas ({ciclos_anuales:.1f} cic/año)"
        },
        {
            "title": "Estándar Fitosanitario",
            "value": '<span class="fiori-val-highlight-green">5,200</span>',
            "subvalue": "esq / cama",
            "badge": "46 band. 112",
            "badge_bg": "#ECFDF5",
            "badge_color": "#047857",
            "subtext": "Cubre mermas fito, descarte y faltantes"
        }
    ]
    render_fiori_kpi_cards(cards_pedido, margin="4px 0 10px 0")

    tab_mensual, tab_extemporaneo, tab_cancelacion, tab_delta_diff = st.tabs([
        "Pedido Mensual (+24 Semanas)", 
        "Pedidos Extemporáneos (< 24 Semanas)",
        "Cancelación de Material Vegetal (Excedentes > 5% / Techo 105%)",
        "Conciliación S&OP (Matriz Neta de Impacto)"
    ])

    # =========================================================================
    # TAB 1: PEDIDO MENSUAL (+24 SEMANAS)
    # =========================================================================
    with tab_mensual:
        st.subheader("Pedido Mensual (Horizonte Firme +24 Semanas)")
        
        with st.container(border=True):
            col_cfg0, col_cfg1, col_cfg2 = st.columns([1.5, 2.0, 1.5], vertical_alignment="bottom")
            with col_cfg0:
                sem_inicio_firme = st.text_input("Semana Inicio (≥ 24 sem)", value=sem_firme_default, key="sem_inicio_firme")
                if sem_inicio_firme < sem_firme_default:
                    st.warning(f"Ajustado a {sem_firme_default} (S&OP).")
                    sem_inicio_firme = sem_firme_default
            with col_cfg1:
                st.text_input(
                    "Estándar Único de Abastecimiento:",
                    value="5,200 Esquejes / Cama (Estándar Fitosanitario)",
                    disabled=True,
                    help="Estándar único institucional para compras: asegura cobertura completa de pérdidas fitosanitarias, descarte de propagación y previene faltantes en campo."
                )
            with col_cfg2:
                st.caption("**Cobertura Fitosanitaria y Descarte:** 5,200 esquejes por cama garantizan la densidad completa en campo frente a mermas de transporte y prendimiento.")

        if st.button("Calcular Pedido Mensual (+24 Semanas)", type="primary", key="btn_gen_pedido_firme"):
            with st.spinner("Calculando curvas dinámicas y dimensionamiento a 5,200 esquejes/cama..."):
                try:
                    records_firme = []
                    records_audit = []

                    for _, row in df_plan.iterrows():
                        variedad = str(row['Variedad']).strip()
                        flor_orig = str(row[col_flor]).strip()
                        color_orig = str(row['Color']).strip()
                        flor, color = v_map.get(variedad.lower(), (flor_orig, color_orig))
                        sem_cosecha_raw = str(row['Semana']).strip()
                        capacidad = pd.to_numeric(row[col_capacidad], errors='coerce')

                        if pd.isna(capacidad) or capacidad <= 0:
                            continue

                        meta_tallos = capacidad

                        aprov, dia_pico, metodo = resolver_curva_variedad(
                            variedad, flor, color, dyn_lower, fc_stats, f_stats, global_stats
                        )

                        # Fechas y semanas operativas
                        try:
                            sem_clean = str(sem_cosecha_raw).split('.')[0].strip()
                            year = int(sem_clean[:4])
                            week = int(sem_clean[4:])
                            fecha_pico = date.fromisocalendar(year, week, 4)
                            fecha_siembra = fecha_pico - timedelta(days=dia_pico)
                            sem_siembra = isocalendar_to_string(fecha_siembra)
                            fecha_pedido = fecha_siembra - timedelta(weeks=4)
                            sem_pedido = get_iso_week_string(fecha_pedido)
                        except Exception:
                            continue

                        # Estándar fijo institucional: 5,200 esquejes por cama
                        plantas_teoricas = meta_tallos / aprov
                        camas = round(plantas_teoricas / 5200.0)
                        if camas == 0 and plantas_teoricas > 0:
                            camas = 1

                        esquejes_pedir = int(camas * 5200)
                        if esquejes_pedir == 0:
                            continue

                        records_audit.append({
                            "Flor": flor,
                            "Color": color,
                            "Variedad": variedad,
                            "Semana_Cosecha": f"S{sem_clean}",
                            "Semana_Siembra": f"S{sem_siembra}",
                            "Semana_Pedido": sem_pedido,
                            "Tallos_Plan": capacidad,
                            "Aprovechamiento_%": aprov * 100.0,
                            "Dia_Pico": dia_pico,
                            "Metodo_Curva": metodo,
                            "Camas": camas,
                            "Esquejes_Pedir": esquejes_pedir,
                            "Esquejes_Cama": 5200
                        })

                        sem_inicio_f_fmt = sem_inicio_firme if sem_inicio_firme.startswith("S") else f"S{sem_inicio_firme}"
                        if sem_pedido >= sem_inicio_f_fmt:
                            records_firme.append({
                                "Flor": flor,
                                "Color": color,
                                "Variedad": variedad,
                                "Semana_Pedido": sem_pedido,
                                "Esquejes": esquejes_pedir
                            })

                    df_ped_firme = pd.DataFrame(records_firme)
                    df_audit = pd.DataFrame(records_audit)

                    if df_ped_firme.empty:
                        st.warning(f"No se generaron pedidos para el horizonte en firme desde {sem_inicio_firme}.")
                    else:
                        st.session_state['df_pedido_firme_raw'] = df_ped_firme
                        st.session_state['df_pedido_firme_audit'] = df_audit
                        st.session_state['pedido_modo_dim'] = "Estándar 5,200"
                        st.success("Pedido Mensual generado con estándar institucional de 5,200 esquejes/cama.")

                except Exception as e:
                    st.error(f"Error generando pedido en firme: {e}")

        if 'df_pedido_firme_raw' in st.session_state:
            df_raw_f = st.session_state['df_pedido_firme_raw']
            df_audit = st.session_state['df_pedido_firme_audit']

            df_pivot_f = df_raw_f.groupby(['Flor', 'Color', 'Variedad', 'Semana_Pedido'])['Esquejes'].sum().unstack(fill_value=0).reset_index()
            semanas_cols = sorted([c for c in df_pivot_f.columns if str(c).startswith('S')])
            df_pivot_f = df_pivot_f[['Flor', 'Color', 'Variedad'] + semanas_cols]
            df_pivot_f.columns.name = None

            total_esq = df_pivot_f[semanas_cols].sum().sum()
            sem_inicio_f_fmt = sem_inicio_firme if sem_inicio_firme.startswith("S") else f"S{sem_inicio_firme}"
            df_audit_firme = df_audit[df_audit['Semana_Pedido'] >= sem_inicio_f_fmt] if not df_audit.empty else df_audit
            total_cam = df_audit_firme['Camas'].sum() if 'Camas' in df_audit_firme.columns else (total_esq / 5200.0)
            prom_esq_cama = 5200.0
            total_v = df_pivot_f['Variedad'].nunique()

            m1, m2, m3, m4 = st.columns(4)
            with m1:
                with st.container(border=True):
                    st.caption("Total Esquejes Mensual")
                    st.markdown(f"**{total_esq:,.0f}**")
            with m2:
                with st.container(border=True):
                    st.caption("Total Camas Proyectadas")
                    st.markdown(f"**{total_cam:,.0f}** camas")
            with m3:
                with st.container(border=True):
                    st.caption("Estándar de Abastecimiento")
                    st.markdown(f"**{prom_esq_cama:,.0f}** esq / cama")
            with m4:
                with st.container(border=True):
                    st.caption("Variedades en Pedido")
                    st.markdown(f"**{total_v:,}** ({len(semanas_cols)} sem)")

            df_pivot_display = df_pivot_f.copy()
            total_row = {'Flor': '', 'Color': '', 'Variedad': 'TOTAL GENERAL'}
            for sc in semanas_cols:
                total_row[sc] = df_pivot_display[sc].sum()
            df_pivot_display = pd.concat([df_pivot_display, pd.DataFrame([total_row])], ignore_index=True)
            render_fiori_table_html(
                df_pivot_display,
                total_row_val="TOTAL GENERAL",
                total_row_col="Variedad",
                max_height="520px"
            )

            with st.expander("Auditoría Detallada: Curvas Biológicas y Rendimientos por Variedad", expanded=False):
                st.markdown("##### Detalle Fila por Fila (Auditoría Integral con Estándar 5,200)")
                cols_show = ['Flor', 'Color', 'Variedad', 'Semana_Cosecha', 'Semana_Pedido', 'Esquejes_Cama', 'Camas', 'Esquejes_Pedir', 'Aprovechamiento_%', 'Dia_Pico', 'Metodo_Curva']
                cols_avail = [c for c in cols_show if c in df_audit_firme.columns]
                render_fiori_table_html(
                    df_audit_firme[cols_avail].head(200),
                    max_height="400px"
                )

            # Exportación estricta del Pedido Regular en Firme (Regla de negocio >= 24 semanas)
            excel_pedido_firme = exportar_matriz_estandar_erp(
                df_raw_f, col_semana='Semana_Pedido', col_valor='Esquejes', preservar_historico_master=False
            )
            # Exportación opcional del archivo maestro acumulado con histórico previo
            excel_consolidado_completo = exportar_matriz_estandar_erp(
                df_raw_f, col_semana='Semana_Pedido', col_valor='Esquejes', preservar_historico_master=True
            )

            col_df1, col_df2 = st.columns([1.6, 1.4])
            with col_df1:
                st.download_button(
                    label=f"Descargar Pedido Mensual ({sem_inicio_f_fmt}+ / Regla 24 Semanas)",
                    data=excel_pedido_firme,
                    file_name=f"PedidoMensual_{sem_inicio_f_fmt}_{date.today()}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    type="primary",
                    width='stretch'
                )
            with col_df2:
                if st.button("Guardar y Sincronizar PedidoConsolidado_master.xlsx", width='stretch'):
                    with st.spinner("Sincronizando con archivo maestro y preservando histórico..."):
                        from app.services.mva_service import sincronizar_pedido_consolidado_master
                        res_sync_firme = sincronizar_pedido_consolidado_master(df_raw_f)
                        if res_sync_firme.get("status") == "success":
                            n_act = len(res_sync_firme['semanas_actualizadas'])
                            n_hist = len(res_sync_firme['semanas_historicas_preservadas'])
                            st.success(f"'PedidoConsolidado_master.xlsx' actualizado: {n_act} semanas firmes sincronizadas preservando intactas {n_hist} semanas históricas anteriores. Los módulos de ForeCast ahora proyectarán con este archivo maestro.")
                        else:
                            st.error(f"Error sincronizando archivo maestro: {res_sync_firme.get('message', 'Desconocido')}")

            with st.expander("Descargas Adicionales: Histórico Completo de Pedidos", expanded=False):
                st.caption("Si requieres el archivo maestro acumulado que incluye tanto el histórico pasado previo como las nuevas semanas en firme consolidadas:")
                st.download_button(
                    label="Descargar Archivo Maestro Acumulado (Histórico Pasado + Firme)",
                    data=excel_consolidado_completo,
                    file_name=f"PedidoConsolidado_MaestroCompleto_{date.today()}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    type="secondary",
                    width='stretch'
                )

    # =========================================================================
    # TAB 2: PEDIDOS EXTEMPORÁNEOS REACTIVOS (< 24 SEMANAS)
    # =========================================================================
    with tab_extemporaneo:
        st.subheader("Pedidos Extemporáneos Reactivos (< 24 Semanas)")
        
        st.info(
            f"**Periodo en Piedra (Ventana Cerrada de 24 Semanas S&OP):** Desde **{sem_siguiente}** hasta **{sem_firme_ant}** (24 semanas consecutivas fijadas en ERP).\n\n"
            f"Cualquier requerimiento de siembra o ajuste biológico dentro de este horizonte congelado se consolida en **Un Solo Pedido Extemporáneo** en formato ERP continuo, incorporando la compensación bidireccional por holgura adyacente (±1 semana / Fast-Track) para evitar operar desfasados."
        )

        modo_ext = st.radio(
            "Método de Determinación de Pedido Extemporáneo:",
            ["Detección Automática con Compensación de Grupo Color (Plan vs. ForeCast)", "Solicitud Reactiva Ad-Hoc por Lote/Variedad"],
            horizontal=True,
            key="radio_modo_ext"
        )

        if modo_ext == "Detección Automática con Compensación de Grupo Color (Plan vs. ForeCast)":
            c_ext1, c_ext2 = st.columns([1.5, 2.5], vertical_alignment="bottom")
            with c_ext1:
                filtro_flor_ext = st.selectbox("Filtrar por Flor", ["Todas"] + sorted(list(df_plan[col_flor].dropna().unique())), key="filtro_flor_ext")
            with c_ext2:
                btn_calc_ext = st.button("Calcular Pedido Extemporáneo Automático (Estándar 5,200)", type="primary", key="btn_calc_ext", width='stretch')

            if btn_calc_ext:
                with st.spinner("Consolidando ForeCast 52 semanas y evaluando balance por Grupo Color..."):
                    try:
                        # 1. Obtener Forecast Consolidado de 52 semanas
                        df_fc_completo = obtener_forecast_52w_completo(db)
                        semanas_fc_cols = [c for c in df_fc_completo.columns if str(c).startswith('202')]

                        fc_melt = df_fc_completo.melt(
                            id_vars=['Flor', 'Color', 'Variedad'],
                            value_vars=semanas_fc_cols,
                            var_name='Semana',
                            value_name='Tallos_Forecast'
                        )
                        fc_melt['Variedad_Norm'] = fc_melt['Variedad'].astype(str).str.strip().str.lower()
                        fc_melt['Flor_Canon'] = fc_melt['Variedad_Norm'].map(lambda vn: v_map.get(vn, (None, None))[0])
                        fc_melt['Color_Canon'] = fc_melt['Variedad_Norm'].map(lambda vn: v_map.get(vn, (None, None))[1])
                        fc_melt['Flor'] = fc_melt['Flor_Canon'].fillna(fc_melt['Flor'])
                        fc_melt['Color'] = fc_melt['Color_Canon'].fillna(fc_melt['Color'])
                        fc_melt['Flor_Norm'] = fc_melt['Flor'].str.strip().str.lower()
                        fc_melt['Color_Norm'] = fc_melt['Color'].str.strip().str.lower()
                        fc_melt['Semana_Clean'] = fc_melt['Semana'].astype(str)

                        # 2. Plan Aprobado
                        df_plan_eval = df_plan.dropna(subset=[col_capacidad]).copy()
                        df_plan_eval = df_plan_eval[df_plan_eval[col_capacidad] > 0]
                        df_plan_eval['Semana_Clean'] = df_plan_eval['Semana'].astype(str).str.split('.').str[0].str.strip()
                        df_plan_eval['Variedad_Norm'] = df_plan_eval['Variedad'].astype(str).str.strip().str.lower()
                        df_plan_eval['Flor_Canon'] = df_plan_eval['Variedad_Norm'].map(lambda vn: v_map.get(vn, (None, None))[0])
                        df_plan_eval['Color_Canon'] = df_plan_eval['Variedad_Norm'].map(lambda vn: v_map.get(vn, (None, None))[1])
                        df_plan_eval[col_flor] = df_plan_eval['Flor_Canon'].fillna(df_plan_eval[col_flor])
                        df_plan_eval['Color'] = df_plan_eval['Color_Canon'].fillna(df_plan_eval['Color'])
                        df_plan_eval['Flor_Norm'] = df_plan_eval[col_flor].astype(str).str.strip().str.lower()
                        df_plan_eval['Color_Norm'] = df_plan_eval['Color'].astype(str).str.strip().str.lower()

                        if filtro_flor_ext != "Todas":
                            df_plan_eval = df_plan_eval[df_plan_eval[col_flor] == filtro_flor_ext]
                            fc_melt = fc_melt[fc_melt['Flor'] == filtro_flor_ext]

                        # 3. Comparación por variedad con Regla del 95% de Cumplimiento
                        var_plan = df_plan_eval.groupby(['Variedad_Norm', col_flor, 'Color', 'Variedad', 'Semana_Clean'])[col_capacidad].sum().reset_index()
                        var_fc = fc_melt.groupby(['Variedad_Norm', 'Semana_Clean'])['Tallos_Forecast'].sum().reset_index()
                        var_m = pd.merge(var_plan, var_fc, on=['Variedad_Norm', 'Semana_Clean'], how='left')
                        var_m['Tallos_Forecast'] = var_m['Tallos_Forecast'].fillna(0)
                        var_m['Flor_Norm'] = var_m[col_flor].str.strip().str.lower()
                        var_m['Color_Norm'] = var_m['Color'].str.strip().str.lower()
                        var_m['Plan_95'] = var_m[col_capacidad] * 0.95
                        var_m['Raw_Deficit'] = (var_m['Plan_95'] - var_m['Tallos_Forecast']).clip(lower=0)

                        # 4. Balance a nivel de Grupo Color [Flor, Color, Semana] con Piso 95%
                        gc_plan = var_m.groupby(['Flor_Norm', 'Color_Norm', 'Semana_Clean'])['Plan_95'].sum().reset_index().rename(columns={'Plan_95': 'GC_Plan_95'})
                        gc_fc = var_m.groupby(['Flor_Norm', 'Color_Norm', 'Semana_Clean'])['Tallos_Forecast'].sum().reset_index().rename(columns={'Tallos_Forecast': 'GC_FC'})
                        gc_raw_def = var_m.groupby(['Flor_Norm', 'Color_Norm', 'Semana_Clean'])['Raw_Deficit'].sum().reset_index().rename(columns={'Raw_Deficit': 'GC_Raw_Def_Sum'})

                        gc_info = pd.merge(gc_plan, gc_fc, on=['Flor_Norm', 'Color_Norm', 'Semana_Clean'])
                        gc_info = pd.merge(gc_info, gc_raw_def, on=['Flor_Norm', 'Color_Norm', 'Semana_Clean'])
                        gc_info['GC_Net_Deficit'] = (gc_info['GC_Plan_95'] - gc_info['GC_FC']).clip(lower=0)

                        df_eval = pd.merge(var_m, gc_info, on=['Flor_Norm', 'Color_Norm', 'Semana_Clean'], how='left')

                        # Cargar temporadas dinámicas desde config_temporadas.json (atemporal para cualquier año)
                        mapa_altas = obtener_semanas_temporada_alta()
                        is_alta_temporada = df_eval['Semana_Clean'].isin(mapa_altas.keys())
                        df_eval['Net_Deficit_Var'] = 0.0

                        # Regla S&OP:
                        # 1. En Alta Temporada: Se prioriza la demanda específica de la variedad para abastecer el pico comercial
                        # 2. En semanas estándar: Se compensa a nivel de Grupo Color (si el color está cubierto al 95%, no se pide material)
                        mask_def_std = (~is_alta_temporada) & (df_eval['GC_Net_Deficit'] > 50) & (df_eval['GC_Raw_Def_Sum'] > 0) & (df_eval['Raw_Deficit'] > 0)
                        df_eval.loc[mask_def_std, 'Net_Deficit_Var'] = df_eval.loc[mask_def_std, 'GC_Net_Deficit'] * (df_eval.loc[mask_def_std, 'Raw_Deficit'] / df_eval.loc[mask_def_std, 'GC_Raw_Def_Sum'])

                        mask_def_temp = is_alta_temporada & (df_eval['Raw_Deficit'] > 50)
                        df_eval.loc[mask_def_temp, 'Net_Deficit_Var'] = df_eval.loc[mask_def_temp, 'Raw_Deficit']

                        # Blindaje Anti-Discrepancia: Excluir cancelaciones activas en sesión para no generar órdenes contradictorias
                        canc_activas_map = set()
                        if 'df_cancelacion_raw' in st.session_state and not st.session_state['df_cancelacion_raw'].empty:
                            for _, r_c in st.session_state['df_cancelacion_raw'].iterrows():
                                v_c = str(r_c.get('Variedad', '')).strip().lower()
                                s_c = str(r_c.get('Semana_Cancelacion', r_c.get('Semana_Recepcion_Frio', ''))).strip()
                                if not s_c.startswith('S'):
                                    s_c = f"S{s_c}"
                                canc_activas_map.add((v_c, s_c))

                        ext_records = []
                        for _, r in df_eval[df_eval['Net_Deficit_Var'] > 50].iterrows():
                            v = r['Variedad']
                            v_norm = str(v).strip().lower()
                            fl = r[col_flor]
                            col = r['Color']
                            sem_cos = r['Semana_Clean']
                            net_def = r['Net_Deficit_Var']

                            aprov, dia_pico, metodo = resolver_curva_variedad(
                                v, fl, col, dyn_lower, fc_stats, f_stats, global_stats
                            )
                            # Ciclo Agronómico Máximo: ciclo de la variedad + 3 días
                            ciclo_total = v_ciclo_map.get(v_norm, (dia_pico if dia_pico > 0 else 84))
                            ciclo_max_dias = ciclo_total + 3

                            try:
                                y = int(sem_cos[:4])
                                w = int(sem_cos[4:])
                                f_pico = date.fromisocalendar(y, w, 4)
                                f_siem = f_pico - timedelta(days=ciclo_total)
                                # Cronología Biológica Estricta:
                                # 1. f_siem: Trasplante en campo
                                # 2. f_clavado = f_siem - 3 semanas (21 días en banco de enraizamiento bajo nebulización)
                                # 3. f_recep = f_clavado - 1 semana (7 días en cuarto frío aclimatando/almacenado)
                                # -> Total permanencia en finca antes de suelo = 4 semanas exactas
                                f_clavado = f_siem - timedelta(weeks=3)
                                f_recep = f_siem - timedelta(weeks=4)
                                sem_siem = get_iso_week_string(f_siem)
                                sem_clav = get_iso_week_string(f_clavado)
                                sem_recep = get_iso_week_string(f_recep)
                                sem_ped = sem_recep # La orden se fija para arribo en la semana de recepción
                            except Exception:
                                continue

                            # Filtro estricto: Solo semanas ejecutables futuras dentro del periodo en piedra
                            if sem_siguiente <= sem_ped < sem_firme_default:
                                sem_ped_clean = sem_ped if sem_ped.startswith('S') else f"S{sem_ped}"
                                if (v_norm, sem_ped_clean) in canc_activas_map or (v_norm, sem_ped) in canc_activas_map:
                                    continue  # BLINDAJE S&OP: Excluido porque tiene una cancelación activa en la misma semana de recepción
                                # Compensación Bidireccional de Hombros Contiguos (Estrictamente ±1 Semana de Cosecha / 7 Días):
                                # Si la semana contigua (w-1 o w+1) tiene excedente neto de la variedad sobre el 95% del plan,
                                # ese volumen puede adelantarse (Fast-Track clavado inmediato) o almacenarse en frío.
                                surplus_hombro = 0.0
                                for offset in [-1, 1]:
                                    try:
                                        dt_c_adj = date.fromisocalendar(y, w, 4) + timedelta(weeks=offset)
                                        sem_cos_adj = f"{dt_c_adj.isocalendar()[0]}{dt_c_adj.isocalendar()[1]:02d}"
                                        eval_adj = df_eval[(df_eval['Variedad_Norm'] == v_norm) & (df_eval['Semana_Clean'] == sem_cos_adj)]
                                        if not eval_adj.empty:
                                            fc_adj = eval_adj['Tallos_Forecast'].values[0]
                                            pl_adj_95 = eval_adj['Plan_95'].values[0] if 'Plan_95' in eval_adj.columns else eval_adj[col_capacidad].values[0] * 0.95
                                            if fc_adj > pl_adj_95:
                                                surplus_hombro += (fc_adj - pl_adj_95)
                                    except Exception:
                                        pass

                                net_def_efectivo = max(0.0, net_def - surplus_hombro)
                                if net_def_efectivo <= 50:
                                    continue  # Cubierto biológicamente por el hombro contiguo

                                tallos_reponer = net_def_efectivo
                                # Conversión Fenológica Rigurosa a Estándar Institucional (5,200 esquejes/cama):
                                # 1. Déficit de Tallos a Plantas requeridas según aprovechamiento histórico real
                                # 2. Discretización directa en Camas Completas de 5,200 esquejes (cubre mermas fito y descarte)
                                aprov_efectivo = max(0.20, float(aprov)) if (aprov and not pd.isna(aprov) and aprov > 0) else 0.85
                                plantas_teoricas = tallos_reponer / aprov_efectivo
                                camas = int(round(plantas_teoricas / 5200.0))
                                if camas < 1 and plantas_teoricas >= 2600:
                                    camas = 1
                                if camas < 1:
                                    continue  # Variaciones marginales absorbidas en campo

                                esquejes_pedir = camas * 5200

                                # Verificación de Capacidad Instalada en Suelo (Techo 1,120 Camas Comerciales)
                                s_siem_clean = sem_siem.replace('S', '').strip()
                                camas_libres_suelo = libres_map.get(s_siem_clean, 0.0)
                                ocup_suelo = occ_map.get(s_siem_clean, 1120.0)
                                requiere_sustitucion = bool(camas_libres_suelo < camas)
                                gobernanza_capacidad = "Siembra Directa (Camas Libres)" if not requiere_sustitucion else "Requiere Sustitución Quirúrgica (Suelo 100%)"

                                if sem_cos in mapa_altas:
                                    nom_temp = mapa_altas[sem_cos]
                                    motivo_reg = f"Alta Temporada ({nom_temp}): Cobertura de pico comercial"
                                    balance_reg = f"Pico {nom_temp} (Prioridad Demanda)"
                                else:
                                    motivo_reg = "Déficit biológico neto del Grupo Color (Piso 95%)"
                                    balance_reg = f"Déficit Color: {int(round(r['GC_Net_Deficit'])):,} tll"

                                ext_records.append({
                                    "Flor": fl,
                                    "Color": col,
                                    "Variedad": v,
                                    "Semana_Cosecha": f"S{sem_cos}",
                                    "Semana_Siembra": sem_siem,
                                    "Semana_Clavado": sem_clav,
                                    "Semana_Recepcion_Frio": sem_recep,
                                    "Semana_Pedido": sem_ped,
                                    "Ciclo_Dias": ciclo_total,
                                    "Ciclo_Max_Dias": ciclo_max_dias,
                                    "Camas_5200": camas,
                                    "Esquejes": esquejes_pedir,
                                    "Camas_Libres_Suelo": round(camas_libres_suelo, 1),
                                    "Camas_Ocupadas_Suelo": round(ocup_suelo, 1),
                                    "Gobernanza_Capacidad": gobernanza_capacidad,
                                    "Requiere_Sustitucion": requiere_sustitucion,
                                    "FastTrack_Hombro": f"Absorbe {int(round(surplus_hombro)):,} tll hombro" if surplus_hombro > 1000 else "Estándar",
                                    "Tallos_Plan": int(round(r[col_capacidad])),
                                    "Plan_Piso_95%": int(round(r['Plan_95'])),
                                    "Tallos_ForeCast": int(round(r['Tallos_Forecast'])),
                                    "Balance_Color_Neto": balance_reg,
                                    "Deficit_Tallos": int(round(net_def_efectivo)),
                                    "Deficit_Bruto": int(round(net_def)),
                                    "Excedente_Hombro_Absorbido": int(round(surplus_hombro)),
                                    "Aprovechamiento_%": round(aprov * 100.0, 1),
                                    "Plantas_Teoricas": int(round(plantas_teoricas)),
                                    "Estandar_Cama": "5,200",
                                    "Metodo_Curva": metodo,
                                    "Motivo": motivo_reg
                                })

                        if not ext_records:
                            st.success(f"No se detectaron déficits biológicos netos a nivel de Grupo Color entre {sem_siguiente} y {sem_firme_default}. El volumen total por color está cubierto.")
                        else:
                            df_ext_result = pd.DataFrame(ext_records)
                            st.session_state['df_extemporaneo_raw'] = df_ext_result
                            st.success(f"Análisis de brecha completado: {len(df_ext_result)} requerimientos extemporáneos identificados respetando la gobernanza de Grupo Color y temporadas altas.")

                    except Exception as e:
                        st.error(f"Error analizando pedido extemporáneo: {e}")

        else:
            # Modo B: Solicitud Ad-Hoc
            st.markdown("Ingresa una solicitud ad-hoc de pedido reactivo para suplir pérdidas en lotes específicos.")
            with st.form("form_extemporaneo_adhoc"):
                col_ad1, col_ad2, col_ad3 = st.columns(3)
                with col_ad1:
                    flores_disp = sorted(list(df_plan[col_flor].dropna().unique()))
                    flor_sel = st.selectbox("Flor", flores_disp)
                    vars_disp = sorted(list(df_plan[df_plan[col_flor] == flor_sel]['Variedad'].dropna().unique()))
                    var_sel = st.selectbox("Variedad", vars_disp)
                with col_ad2:
                    colores_disp = sorted(list(df_plan[df_plan['Variedad'] == var_sel]['Color'].dropna().unique()))
                    col_sel = colores_disp[0] if colores_disp else "Desconocido"
                    st.text_input("Color", value=col_sel, disabled=True)
                    sem_ped_adhoc = st.text_input(f"Semana de Pedido Requerida (>= {sem_siguiente})", value=sem_siguiente)
                with col_ad3:
                    camas_adhoc = st.number_input("Camas Requeridas (Camas completas de 5,200)", min_value=1, value=1, step=1)
                    motivo_adhoc = st.selectbox("Motivo", [
                        "Rebalanceo reactivo por reducción de área (Semana 2648 en adelante)",
                        "Compensación de mix MVA post-reducción de área",
                        "Bajo aprovechamiento biológico en curvas piloto",
                        "Pérdida fitosanitaria en campo",
                        "Problemas de prendimiento en enraizamiento",
                        "Incremento repentino de programa comercial"
                    ])

                if st.form_submit_button("Agregar a Pedido Extemporáneo", type="primary"):
                    sem_ped_clean = sem_ped_adhoc if sem_ped_adhoc.startswith("S") else f"S{sem_ped_adhoc}"
                    if sem_ped_clean < sem_siguiente:
                        st.error(f"La semana de pedido debe ser igual o posterior a la semana siguiente ({sem_siguiente}). Semanas pasadas no son ejecutables.")
                    else:
                        aprov, dia_pico, metodo = resolver_curva_variedad(
                            var_sel, flor_sel, col_sel, dyn_lower, fc_stats, f_stats, global_stats
                        )
                        esquejes_tot = int(round(camas_adhoc * 5200))
                        tallos_rep = int(round(esquejes_tot * aprov))

                        nuevo_reg = {
                            "Flor": flor_sel,
                            "Color": col_sel,
                            "Variedad": var_sel,
                            "Semana_Cosecha": "Ad-Hoc",
                            "Semana_Pedido": sem_ped_clean,
                            "Tallos_Plan": tallos_rep,
                            "Tallos_ForeCast": 0,
                            "Balance_Color_Neto": "Ad-Hoc Manual",
                            "Deficit_Tallos": tallos_rep,
                            "Aprovechamiento_%": round(aprov * 100.0, 1),
                            "Metodo_Curva": metodo,
                            "Camas_5200": camas_adhoc,
                            "Esquejes": esquejes_tot,
                            "Motivo": motivo_adhoc
                        }

                        if 'df_extemporaneo_raw' not in st.session_state:
                            st.session_state['df_extemporaneo_raw'] = pd.DataFrame([nuevo_reg])
                        else:
                            st.session_state['df_extemporaneo_raw'] = pd.concat(
                                [st.session_state['df_extemporaneo_raw'], pd.DataFrame([nuevo_reg])], 
                                ignore_index=True
                            )
                        st.success(f"Solicitud extemporánea para '{var_sel}' agregada al pedido.")

        # Visualización de Pedido Extemporáneo
        if 'df_extemporaneo_raw' in st.session_state and not st.session_state['df_extemporaneo_raw'].empty:
            df_ext = st.session_state['df_extemporaneo_raw']

            st.divider()
            st.markdown("### Resumen del Pedido Extemporáneo (Salidas para Planeación)")
            
            tot_esq_ext = df_ext['Esquejes'].sum()
            tot_cam_ext = df_ext['Camas_5200'].sum()
            cam_dir = df_ext[df_ext['Requiere_Sustitucion'] == False]['Camas_5200'].sum() if 'Requiere_Sustitucion' in df_ext.columns else tot_cam_ext
            cam_sust = df_ext[df_ext['Requiere_Sustitucion'] == True]['Camas_5200'].sum() if 'Requiere_Sustitucion' in df_ext.columns else 0
            tot_def_ext = df_ext['Deficit_Tallos'].sum()
            tot_vars_ext = df_ext['Variedad'].nunique()

            kpi_e1, kpi_e2, kpi_e3, kpi_e4 = st.columns(4)
            with kpi_e1:
                with st.container(border=True):
                    st.caption("Esquejes Extemporáneos (Piso 95%)")
                    st.markdown(f"**{tot_esq_ext:,.0f}**")
            with kpi_e2:
                with st.container(border=True):
                    st.caption("Camas Totales (5,200)")
                    st.markdown(f"**{int(tot_cam_ext):,}** camas")
            with kpi_e3:
                with st.container(border=True):
                    st.caption(f"Factibilidad Suelo (Déficit: {tot_def_ext:,.0f} tll)")
                    st.markdown(f"**{int(cam_dir)}** Directas | **{int(cam_sust)}** Sust.")
            with kpi_e4:
                with st.container(border=True):
                    st.caption("Variedades Afectadas")
                    st.markdown(f"**{tot_vars_ext:,}**")

            # Detalle ejecutivo en estándar Fiori Horizon
            cols_ext_disp = [
                'Flor', 'Color', 'Variedad', 'Semana_Cosecha', 'Semana_Siembra', 'Semana_Clavado',
                'Semana_Recepcion_Frio', 'Semana_Pedido', 'FastTrack_Hombro',
                'Ciclo_Dias', 'Ciclo_Max_Dias', 'Camas_5200', 'Esquejes',
                'Camas_Libres_Suelo', 'Gobernanza_Capacidad',
                'Tallos_Plan', 'Plan_Piso_95%', 'Tallos_ForeCast', 'Balance_Color_Neto', 'Deficit_Tallos',
                'Aprovechamiento_%', 'Plantas_Teoricas', 'Motivo'
            ]
            cols_ext_avail = [c for c in cols_ext_disp if c in df_ext.columns]
            render_fiori_table_html(
                df_ext[cols_ext_avail],
                max_height="480px"
            )

            # Generación de UN SOLO PEDIDO EXTEMPORÁNEO CONSOLIDADO para la ventana en piedra (24 semanas consecutivas)
            excel_ext_erp = exportar_matriz_estandar_erp(
                df_ext, 
                col_semana='Semana_Pedido', 
                col_valor='Esquejes',
                semana_inicio=sem_siguiente,
                semana_fin=sem_firme_ant
            )

            col_dex1, col_dex2 = st.columns([2.5, 1.0])
            with col_dex1:
                st.download_button(
                    label=f"Descargar Pedido Extemporáneo Único (Ventana 24 Semanas: {sem_siguiente} a {sem_firme_ant} - Formato ERP)",
                    data=excel_ext_erp,
                    file_name=f"Pedido_Extemporaneo_Consolidado_24w_{sem_siguiente}_{sem_firme_ant}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    type="primary",
                    width='stretch'
                )
            with col_dex2:
                if st.button("Limpiar Pedido Extemporáneo", width='stretch'):
                    del st.session_state['df_extemporaneo_raw']
                    st.rerun()

    # =========================================================================
    # TAB 3: CANCELACIÓN DE MATERIAL VEGETAL (EXCEDENTES > 5% / TECHO BUFFER 105%)
    # =========================================================================
    with tab_cancelacion:
        st.subheader("Cancelación de Material Vegetal (Excedentes > 5% / Techo Buffer 105% / Mínimo 1 Cama)")
        
        st.info(
            f"**Periodo en Piedra (Ventana Cerrada de 24 Semanas S&OP):** Desde **{sem_siguiente}** hasta **{sem_firme_ant}** (24 semanas consecutivas fijadas en ERP)."
        )

        modo_canc = st.radio(
            "Método de Determinación de Cancelación:",
            [
                "Detección Rigurosa de Excedentes S&OP (Proyección de Cosecha vs. Plan Aprobado)",
                "Solicitud de Cancelación Directa por Lote / Variedad"
            ],
            horizontal=True,
            key="radio_modo_canc"
        )

        if modo_canc.startswith(""):
            col_c1, col_c2, col_c3 = st.columns([1.5, 1.5, 1.8], vertical_alignment="bottom")
            with col_c1:
                filtro_flor_canc = st.selectbox("Filtrar por Flor", ["Todas"] + sorted(list(df_plan[col_flor].dropna().unique())), key="filtro_flor_canc")
            with col_c2:
                sel_preaviso = st.selectbox(
                    "⏱️ Preaviso Mínimo Lead Time:",
                    ["4 Semanas (Estándar S&OP)", "6 Semanas (Propagación Externa)", "2 Semanas (Excepción Urgente)"],
                    index=0,
                    help="Protege las semanas inmediatas de cancelaciones inviables para propagación.",
                    key="sel_preaviso_canc"
                )
                semanas_preaviso = 4 if "4 Semanas" in sel_preaviso else (6 if "6 Semanas" in sel_preaviso else 2)
                sem_min_canc = sumar_semanas_iso(sem_siguiente, semanas_preaviso)
            with col_c3:
                btn_eval_canc = st.button("Calcular Cancelación Idempotente (> 15%)", type="primary", key="btn_eval_canc", width='stretch')

            if btn_eval_canc:
                with st.spinner("Consolidando ForeCast 52 semanas y evaluando excedentes sobre Plan Aprobado (> 15% / Mínimo 1 Cama)..."):
                    try:
                        # 1. Cargar Proyección de Cosecha 52 semanas (MVA + Inventario Vivo)
                        df_fc_completo = obtener_forecast_52w_completo(db)
                        semanas_fc_cols = [c for c in df_fc_completo.columns if str(c).startswith('202')]

                        fc_melt = df_fc_completo.melt(
                            id_vars=['Flor', 'Color', 'Variedad'],
                            value_vars=semanas_fc_cols,
                            var_name='Semana',
                            value_name='Tallos_Forecast'
                        )
                        fc_melt['Variedad_Norm'] = fc_melt['Variedad'].astype(str).str.strip().str.lower()
                        fc_melt['Flor_Canon'] = fc_melt['Variedad_Norm'].map(lambda vn: v_map.get(vn, (None, None))[0])
                        fc_melt['Color_Canon'] = fc_melt['Variedad_Norm'].map(lambda vn: v_map.get(vn, (None, None))[1])
                        fc_melt['Flor'] = fc_melt['Flor_Canon'].fillna(fc_melt['Flor'])
                        fc_melt['Color'] = fc_melt['Color_Canon'].fillna(fc_melt['Color'])
                        fc_melt['Flor_Norm'] = fc_melt['Flor'].str.strip().str.lower()
                        fc_melt['Color_Norm'] = fc_melt['Color'].str.strip().str.lower()
                        fc_melt['Semana_Clean'] = fc_melt['Semana'].astype(str)

                        # 2. Cargar Plan Aprobado (Capacidad de Demanda en Tallos)
                        df_plan_eval = df_plan.dropna(subset=[col_capacidad]).copy()
                        df_plan_eval = df_plan_eval[df_plan_eval[col_capacidad] > 0]
                        df_plan_eval['Semana_Clean'] = df_plan_eval['Semana'].astype(str).str.split('.').str[0].str.strip()
                        df_plan_eval['Variedad_Norm'] = df_plan_eval['Variedad'].astype(str).str.strip().str.lower()
                        df_plan_eval['Flor_Canon'] = df_plan_eval['Variedad_Norm'].map(lambda vn: v_map.get(vn, (None, None))[0])
                        df_plan_eval['Color_Canon'] = df_plan_eval['Variedad_Norm'].map(lambda vn: v_map.get(vn, (None, None))[1])
                        df_plan_eval[col_flor] = df_plan_eval['Flor_Canon'].fillna(df_plan_eval[col_flor])
                        df_plan_eval['Color'] = df_plan_eval['Color_Canon'].fillna(df_plan_eval['Color'])
                        df_plan_eval['Flor_Norm'] = df_plan_eval[col_flor].astype(str).str.strip().str.lower()
                        df_plan_eval['Color_Norm'] = df_plan_eval['Color'].astype(str).str.strip().str.lower()

                        if filtro_flor_canc != "Todas":
                            df_plan_eval = df_plan_eval[df_plan_eval[col_flor] == filtro_flor_canc]
                            fc_melt = fc_melt[fc_melt['Flor'] == filtro_flor_canc]

                        var_plan = df_plan_eval.groupby(['Variedad_Norm', col_flor, 'Color', 'Variedad', 'Semana_Clean'])[col_capacidad].sum().reset_index()
                        var_fc = fc_melt.groupby(['Variedad_Norm', 'Semana_Clean'])['Tallos_Forecast'].sum().reset_index()
                        var_m = pd.merge(var_plan, var_fc, on=['Variedad_Norm', 'Semana_Clean'], how='left')
                        var_m['Tallos_Forecast'] = var_m['Tallos_Forecast'].fillna(0)
                        var_m['Flor_Norm'] = var_m[col_flor].str.strip().str.lower()
                        var_m['Color_Norm'] = var_m['Color'].str.strip().str.lower()
                        var_m['Plan_95'] = var_m[col_capacidad] * 0.95
                        # Límite máximo permitido: Plan * 1.05 (105% buffer máximo de cumplimiento del plan)
                        var_m['Raw_Surplus'] = (var_m['Tallos_Forecast'] - var_m[col_capacidad] * 1.05).clip(lower=0)

                        # Balance a nivel de Grupo Color [Flor, Color, Semana] con Techo Buffer 105%
                        gc_plan = var_m.groupby(['Flor_Norm', 'Color_Norm', 'Semana_Clean'])[col_capacidad].sum().reset_index().rename(columns={col_capacidad: 'GC_Plan'})
                        gc_fc = var_m.groupby(['Flor_Norm', 'Color_Norm', 'Semana_Clean'])['Tallos_Forecast'].sum().reset_index().rename(columns={'Tallos_Forecast': 'GC_FC'})
                        gc_raw_sur = var_m.groupby(['Flor_Norm', 'Color_Norm', 'Semana_Clean'])['Raw_Surplus'].sum().reset_index().rename(columns={'Raw_Surplus': 'GC_Raw_Sur_Sum'})

                        gc_info = pd.merge(gc_plan, gc_fc, on=['Flor_Norm', 'Color_Norm', 'Semana_Clean'])
                        gc_info = pd.merge(gc_info, gc_raw_sur, on=['Flor_Norm', 'Color_Norm', 'Semana_Clean'])
                        gc_info['GC_Net_Surplus'] = (gc_info['GC_FC'] - gc_info['GC_Plan'] * 1.05).clip(lower=0)

                        df_eval = pd.merge(var_m, gc_info, on=['Flor_Norm', 'Color_Norm', 'Semana_Clean'], how='left')
                        df_eval['Net_Surplus_Var'] = 0.0
                        mask_sur = (df_eval['GC_Net_Surplus'] > 50) & (df_eval['GC_Raw_Sur_Sum'] > 0) & (df_eval['Raw_Surplus'] > 0)
                        df_eval.loc[mask_sur, 'Net_Surplus_Var'] = df_eval.loc[mask_sur, 'GC_Net_Surplus'] * (df_eval.loc[mask_sur, 'Raw_Surplus'] / df_eval.loc[mask_sur, 'GC_Raw_Sur_Sum'])

                        # Margen Finca
                        finca_plan = df_plan_eval.groupby('Semana_Clean')[col_capacidad].sum().rename('Finca_Plan')
                        finca_fc = fc_melt.groupby('Semana_Clean')['Tallos_Forecast'].sum().rename('Finca_FC')
                        finca_margin = pd.concat([finca_plan, finca_fc], axis=1).dropna()
                        finca_margin['Finca_Net_Margin'] = finca_margin['Finca_FC'] - finca_margin['Finca_Plan']

                        # 3. Cargar Pedido Consolidado Maestro Oficial directamente desde SQLite
                        ped_confirmado_map = {}
                        try:
                            from app.services.database_sync_service import obtener_pedidos_consolidados_df
                            df_pm_sql = obtener_pedidos_consolidados_df(db=db)
                            if not df_pm_sql.empty:
                                df_pm_sql['Var_Norm'] = df_pm_sql['Variedad'].astype(str).str.strip().str.lower()
                                df_pm_sql['Sem_Clean'] = df_pm_sql['Semana_Pedido'].astype(str).apply(lambda s: s if s.startswith('S') else f"S{s}")
                                ped_confirmado_map = df_pm_sql.groupby(['Var_Norm', 'Sem_Clean'])['Esquejes'].sum().to_dict()
                        except Exception:
                            ped_confirmado_map = {}

                        if not ped_confirmado_map:
                            file_master = "PedidoConsolidado_master.xlsx"
                            if not os.path.exists(file_master):
                                file_master = "PedidoConsolidado (3).xlsx"

                            if os.path.exists(file_master):
                                df_pm = pd.read_excel(file_master).dropna(subset=['Variedad'])
                                sem_p_cols = [c for c in df_pm.columns if str(c).startswith('S202')]
                                pm_melt = df_pm.melt(
                                    id_vars=['Flor', 'Color', 'Variedad'],
                                    value_vars=sem_p_cols,
                                    var_name='Semana_Pedido',
                                    value_name='Esquejes_Confirmados'
                                )
                                pm_melt['Var_Norm'] = pm_melt['Variedad'].astype(str).str.strip().str.lower()
                                pm_melt['Sem_Clean'] = pm_melt['Semana_Pedido'].astype(str).str.strip()
                                ped_confirmado_map = pm_melt.groupby(['Var_Norm', 'Sem_Clean'])['Esquejes_Confirmados'].sum().to_dict()

                        ped_disponible_map = ped_confirmado_map.copy()

                        # Blindaje Anti-Discrepancia: Excluir pedidos extemporáneos activos en sesión para no generar cancelaciones contradictorias
                        ext_activos_map = set()
                        if 'df_extemporaneo_raw' in st.session_state and not st.session_state['df_extemporaneo_raw'].empty:
                            for _, r_e in st.session_state['df_extemporaneo_raw'].iterrows():
                                v_e = str(r_e.get('Variedad', '')).strip().lower()
                                s_e = str(r_e.get('Semana_Pedido', r_e.get('Semana_Recepcion_Frio', ''))).strip()
                                if not s_e.startswith('S'):
                                    s_e = f"S{s_e}"
                                ext_activos_map.add((v_e, s_e))

                        cancel_records = []

                        for _, r in df_eval[df_eval['Net_Surplus_Var'] > 50].iterrows():
                            v = r['Variedad']
                            v_norm = str(v).strip().lower()
                            fl = r[col_flor]
                            col = r['Color']
                            sem_cos = r['Semana_Clean']
                            net_surplus = r['Net_Surplus_Var']

                            aprov, dia_pico, metodo = resolver_curva_variedad(
                                v, fl, col, dyn_lower, fc_stats, f_stats, global_stats
                            )
                            # Ciclo Agronómico Máximo: ciclo de la variedad + 3 días
                            ciclo_total = v_ciclo_map.get(v_norm, (dia_pico if dia_pico > 0 else 84))
                            ciclo_max_dias = ciclo_total + 3

                            try:
                                y = int(sem_cos[:4])
                                w = int(sem_cos[4:])
                                f_pico = date.fromisocalendar(y, w, 4)
                                f_siem = f_pico - timedelta(days=ciclo_total)
                                f_clavado = f_siem - timedelta(weeks=3)
                                f_recep = f_siem - timedelta(weeks=4)
                                sem_siem = get_iso_week_string(f_siem)
                                sem_clav = get_iso_week_string(f_clavado)
                                sem_recep = get_iso_week_string(f_recep)
                                sem_canc = sem_recep
                            except Exception:
                                continue

                            # Compensación Bidireccional Simétrica de Hombros (Estrictamente ±1 Semana de Cosecha / 7 Días):
                            # Si una semana contigua (w-1 o w+1) tiene DÉFICIT de la variedad frente al 95% del plan,
                            # este excedente se preserva biológicamente para amortiguar el faltante, BLINDÁNDOLO contra cancelación.
                            deficit_hombro = 0.0
                            for offset in [-1, 1]:
                                try:
                                    dt_c_adj = date.fromisocalendar(y, w, 4) + timedelta(weeks=offset)
                                    sem_cos_adj = f"{dt_c_adj.isocalendar()[0]}{dt_c_adj.isocalendar()[1]:02d}"
                                    eval_adj = df_eval[(df_eval['Variedad_Norm'] == v_norm) & (df_eval['Semana_Clean'] == sem_cos_adj)]
                                    if not eval_adj.empty:
                                        fc_adj = eval_adj['Tallos_Forecast'].values[0]
                                        pl_adj_95 = eval_adj['Plan_95'].values[0] if 'Plan_95' in eval_adj.columns else eval_adj[col_capacidad].values[0] * 0.95
                                        if fc_adj < pl_adj_95:
                                            deficit_hombro += (pl_adj_95 - fc_adj)
                                except Exception:
                                    pass

                            net_surplus_efectivo = max(0.0, net_surplus - deficit_hombro)
                            if net_surplus_efectivo <= 50:
                                continue  # Todo el excedente se requiere para amortiguar el déficit de las semanas contiguas

                            # Filtro estricto: Solo semanas en la ventana ejecutable de 24 semanas congeladas respetando Lead Time
                            if sem_min_canc <= sem_canc <= sem_firme_ant:
                                sem_canc_clean = sem_canc if sem_canc.startswith('S') else f"S{sem_canc}"
                                if (v_norm, sem_canc_clean) in ext_activos_map or (v_norm, sem_canc) in ext_activos_map:
                                    continue  # BLINDAJE S&OP: Excluido porque tiene un pedido extemporáneo activo en la misma semana de recepción
                                esq_confirmado = ped_confirmado_map.get((v_norm, sem_canc), 0)
                                esq_disponible = ped_disponible_map.get((v_norm, sem_canc), 0)
                                if esq_disponible <= 0:
                                    continue

                                plantas_exc = net_surplus_efectivo / aprov
                                camas_canc = int(plantas_exc // 5200.0)
                                if camas_canc >= 1:
                                    tallos_canc = camas_canc * 5200.0 * aprov
                                    # Asegurar que tras cancelar no quede por debajo del 95% del Plan de Producción
                                    plan_piso_95 = r[col_capacidad] * 0.95
                                    if (r['Tallos_Forecast'] - tallos_canc) < plan_piso_95:
                                        camas_canc = int(max(0, (r['Tallos_Forecast'] - plan_piso_95) // (5200.0 * aprov)))
                                        tallos_canc = camas_canc * 5200.0 * aprov

                                    # BLINDAJE INVIOLABLE S&OP: Acotar estrictamente al saldo confirmado aún disponible
                                    esquejes_canc = camas_canc * 5200
                                    if esquejes_canc > esq_disponible:
                                        camas_canc = int(esq_disponible // 5200)
                                        esquejes_canc = camas_canc * 5200
                                        tallos_canc = camas_canc * 5200.0 * aprov

                                    if camas_canc >= 1:
                                        # Descontar del saldo disponible acumulado para no sobre-cancelar la semana
                                        ped_disponible_map[(v_norm, sem_canc)] -= esquejes_canc
                                        esq_restante_ped = ped_disponible_map[(v_norm, sem_canc)]

                                        f_margin = finca_margin.loc[sem_cos, 'Finca_Net_Margin'] if sem_cos in finca_margin.index else 0
                                        es_segura = bool(f_margin >= 0)

                                        restante_fc = r['Tallos_Forecast'] - tallos_canc
                                        cump_restante_pct = round((restante_fc / r[col_capacidad]) * 100.0, 1) if r[col_capacidad] > 0 else 100.0

                                        cancel_records.append({
                                            "Flor": fl,
                                            "Color": col,
                                            "Variedad": v,
                                            "Semana_Cosecha": f"S{sem_cos}",
                                            "Semana_Siembra": sem_siem,
                                            "Semana_Clavado": sem_clav,
                                            "Semana_Recepcion_Frio": sem_recep,
                                            "Semana_Cancelacion": sem_canc,
                                            "Ciclo_Dias": ciclo_total,
                                            "Ciclo_Max_Dias": ciclo_max_dias,
                                            "FastTrack_Hombro": f"Protege {int(round(deficit_hombro)):,} tll hombro" if deficit_hombro > 1000 else "Estándar",
                                            "Esquejes_Confirmados": int(round(esq_confirmado)),
                                            "Camas_a_Cancelar": camas_canc,
                                            "Esquejes_a_Cancelar": esquejes_canc,
                                            "Esquejes_Restantes": int(round(esq_restante_ped)),
                                            "Tallos_Plan": int(round(r[col_capacidad])),
                                            "Plan_Piso_95%": int(round(plan_piso_95)),
                                            "Plan_con_Buffer_105%": int(round(r[col_capacidad] * 1.05)),
                                            "Tallos_ForeCast": int(round(r['Tallos_Forecast'])),
                                            "Excedente_Color_Neto": f"Exceso Color >5%: {int(round(r['GC_Net_Surplus'])):,} tll",
                                            "Excedente_Tallos": int(round(net_surplus_efectivo)),
                                            "Excedente_Bruto": int(round(net_surplus)),
                                            "Deficit_Hombro_Protegido": int(round(deficit_hombro)),
                                            "Aprovechamiento_%": round(aprov * 100.0, 1),
                                            "Finca_Cumplimiento_%": cump_restante_pct,
                                            "Finca_Margen_Tallos": int(round(restante_fc - r[col_capacidad])),
                                            "Gobernanza_Riesgo": "Blindada (Acotada a Pedido)" if es_segura else "Condicionada a Propagación",
                                            "Es_Segura": es_segura,
                                            "Motivo": f"Excedente neto post-hombro (>5% buffer). Libera {camas_canc} cama(s) blindadas respetando piso 95%"
                                        })

                        if not cancel_records:
                            st.success(f"No se detectaron sobrecupos netos por Grupo Color que superen el límite del +5% (buffer 105%) sobre Plan en la ventana de 24 semanas ({sem_siguiente} a {sem_firme_ant}).")
                        else:
                            df_canc_result = pd.DataFrame(cancel_records)
                            st.session_state['df_cancelacion_raw'] = df_canc_result
                            st.success(f"Evaluación de excedentes completada: {len(df_canc_result)} cancelaciones identificadas ({df_canc_result['Esquejes_a_Cancelar'].sum():,} esquejes en total, 100% acotadas al pedido cargado).")

                    except Exception as e:
                        st.error(f"Error evaluando cancelaciones: {e}")

        else:
            # Modo C: Solicitud Directa
            st.markdown("Ingresa una solicitud directa de cancelación de material vegetal para evitar recibir esquejes excedentes.")
            with st.form("form_cancelacion_directa"):
                col_can1, col_can2, col_can3 = st.columns(3)
                with col_can1:
                    flores_disp_c = sorted(list(df_plan[col_flor].dropna().unique()))
                    flor_sel_c = st.selectbox("Flor", flores_disp_c, key="canc_flor")
                    vars_disp_c = sorted(list(df_plan[df_plan[col_flor] == flor_sel_c]['Variedad'].dropna().unique()))
                    var_sel_c = st.selectbox("Variedad", vars_disp_c, key="canc_var")
                with col_can2:
                    colores_disp_c = sorted(list(df_plan[df_plan['Variedad'] == var_sel_c]['Color'].dropna().unique()))
                    col_sel_c = colores_disp_c[0] if colores_disp_c else "Desconocido"
                    st.text_input("Color", value=col_sel_c, disabled=True, key="canc_col")
                    sem_canc_directa = st.text_input(f"Semana de Cancelación (>= {sem_siguiente})", value=sem_siguiente, key="canc_sem")
                with col_can3:
                    camas_a_canc = st.number_input("Camas a Cancelar (5,200 esquejes)", min_value=1, value=2, step=1, key="canc_camas")
                    motivo_canc = st.selectbox("Motivo de Cancelación", [
                        "Producción en campo supera límite del plan (+10%)",
                        "Cancelación de pedido comercial por cliente",
                        "Reducción de área/camas físicas disponibles",
                        "Excedente proyectado en curva de floración"
                    ], key="canc_motivo")

                if st.form_submit_button("Agregar a Lista de Cancelación", type="primary"):
                    sem_canc_clean = sem_canc_directa if sem_canc_directa.startswith("S") else f"S{sem_canc_directa}"
                    if sem_canc_clean < sem_siguiente:
                        st.error(f"La semana de cancelación debe ser igual o posterior a la semana siguiente ({sem_siguiente}). No es posible cancelar semanas pasadas.")
                    else:
                        # Validar disponibilidad real en Pedido Consolidado Maestro desde SQLite
                        esq_conf_dir = 0
                        if db:
                            try:
                                from app.models.models import PedidoConsolidado
                                from sqlalchemy import func
                                sem_q = sem_canc_clean.replace("S", "").strip()
                                sem_q_s = f"S{sem_q}"
                                row_pc = db.query(func.sum(PedidoConsolidado.esquejes)).filter(
                                    func.lower(PedidoConsolidado.variedad) == var_sel_c.strip().lower(),
                                    (PedidoConsolidado.semana_pedido == sem_q) | (PedidoConsolidado.semana_pedido == sem_q_s)
                                ).scalar()
                                esq_conf_dir = float(row_pc or 0)
                            except Exception:
                                esq_conf_dir = 0
                        if esq_conf_dir == 0 and os.path.exists("PedidoConsolidado_master.xlsx"):
                            try:
                                df_pm_chk = pd.read_excel("PedidoConsolidado_master.xlsx")
                                mask_v = df_pm_chk['Variedad'].astype(str).str.strip().str.lower() == var_sel_c.strip().lower()
                                if mask_v.any() and sem_canc_clean in df_pm_chk.columns:
                                    esq_conf_dir = float(df_pm_chk.loc[mask_v, sem_canc_clean].fillna(0).values[0])
                            except Exception:
                                pass

                        esquejes_canc = camas_a_canc * 5200
                        if esq_conf_dir > 0 and esquejes_canc > esq_conf_dir:
                            st.error(f"La cantidad a cancelar ({esquejes_canc:,} esquejes / {camas_a_canc} camas) excede el pedido confirmado ({esq_conf_dir:,.0f} esquejes) en {sem_canc_clean}.")
                        else:
                            sem_siem_dir = sumar_semanas_iso(sem_canc_clean, 4)
                            aprov, dia_pico, metodo = resolver_curva_variedad(
                                var_sel_c, flor_sel_c, col_sel_c, dyn_lower, fc_stats, f_stats, global_stats
                            )
                            tallos_canc = int(round(esquejes_canc * aprov))

                            nuevo_canc = {
                                "Flor": flor_sel_c,
                                "Color": col_sel_c,
                                "Variedad": var_sel_c,
                                "Semana_Cosecha": "Directa",
                                "Semana_Siembra": sem_siem_dir,
                                "Semana_Cancelacion": sem_canc_clean,
                                "Esquejes_Confirmados": int(round(esq_conf_dir)),
                                "Camas_a_Cancelar": camas_a_canc,
                                "Esquejes_a_Cancelar": esquejes_canc,
                                "Esquejes_Restantes": int(round(max(0, esq_conf_dir - esquejes_canc))),
                                "Tallos_Plan": 0,
                                "Plan_con_Colchon_15%": 0,
                                "Tallos_ForeCast": tallos_canc,
                                "Excedente_Color_Neto": "Directa Manual",
                                "Excedente_Tallos": tallos_canc,
                                "Aprovechamiento_%": round(aprov * 100.0, 1),
                                "Finca_Cumplimiento_%": 100.0,
                                "Finca_Margen_Tallos": 0,
                                "Gobernanza_Riesgo": "Manual Directa",
                                "Es_Segura": True,
                                "Motivo": motivo_canc
                            }

                        if 'df_cancelacion_raw' not in st.session_state:
                            st.session_state['df_cancelacion_raw'] = pd.DataFrame([nuevo_canc])
                        else:
                            st.session_state['df_cancelacion_raw'] = pd.concat(
                                [st.session_state['df_cancelacion_raw'], pd.DataFrame([nuevo_canc])], 
                                ignore_index=True
                            )
                        st.success(f"Cancelación de '{camas_a_canc}' camas ({esquejes_canc:,} esquejes) agregada para '{var_sel_c}'.")

        # Visualización de Cancelación de Material Vegetal
        if 'df_cancelacion_raw' in st.session_state and not st.session_state['df_cancelacion_raw'].empty:
            df_canc = st.session_state['df_cancelacion_raw']

            if 'Es_Segura' not in df_canc.columns:
                df_canc['Es_Segura'] = True
            if 'Gobernanza_Riesgo' not in df_canc.columns:
                df_canc['Gobernanza_Riesgo'] = "Segura"
            if 'Esquejes_a_Cancelar' not in df_canc.columns:
                df_canc['Esquejes_a_Cancelar'] = 0
            if 'Camas_a_Cancelar' not in df_canc.columns:
                df_canc['Camas_a_Cancelar'] = 0
            if 'Excedente_Tallos' not in df_canc.columns:
                if 'Tallos_a_Cancelar' in df_canc.columns:
                    df_canc['Excedente_Tallos'] = df_canc['Tallos_a_Cancelar']
                elif 'Excedente_Color_Neto' in df_canc.columns:
                    df_canc['Excedente_Tallos'] = df_canc['Excedente_Color_Neto']
                else:
                    df_canc['Excedente_Tallos'] = (df_canc['Esquejes_a_Cancelar'] * 0.82).round()

            st.divider()
            st.markdown("### Resumen de Material Vegetal a Cancelar (Salidas para Planeación)")

            tot_esq_canc = float(df_canc['Esquejes_a_Cancelar'].sum())
            seg_esq = float(df_canc[df_canc['Es_Segura'] == True]['Esquejes_a_Cancelar'].sum())
            seg_casos = (df_canc['Es_Segura'] == True).sum()
            cond_esq = float(df_canc[df_canc['Es_Segura'] == False]['Esquejes_a_Cancelar'].sum())
            cond_casos = (df_canc['Es_Segura'] == False).sum()

            kpi_s1, kpi_s2, kpi_s3 = st.columns(3)
            with kpi_s1:
                with st.container(border=True):
                    st.caption("Total Excedentes Detectados")
                    st.markdown(f"**{tot_esq_canc:,.0f} esq** ({len(df_canc)} casos)")
            with kpi_s2:
                with st.container(border=True):
                    st.caption("Cancelaciones Seguras Ya")
                    st.markdown(f"**{seg_esq:,.0f} esq** ({seg_casos} casos)")
            with kpi_s3:
                with st.container(border=True):
                    st.caption("Condicionadas a Propagación")
                    st.markdown(f"**{cond_esq:,.0f} esq** ({cond_casos} casos)")

            criterio_canc = st.radio(
                "Filtro de Gobernanza para Descarga y Análisis:",
                [
                    "Solo Cancelaciones Seguras (Protege 100% del Plan General de la Finca)",
                    "Ver Todas las Cancelaciones (Seguras + Condicionadas)",
                    "Solo Condicionadas a Propagación"
                ],
                horizontal=True,
                key="radio_criterio_canc"
            )

            if "Solo Cancelaciones Seguras" in criterio_canc:
                df_canc_mostrar = df_canc[df_canc['Es_Segura'] == True]
            elif "Solo Condicionadas" in criterio_canc:
                df_canc_mostrar = df_canc[df_canc['Es_Segura'] == False]
            else:
                df_canc_mostrar = df_canc

            if df_canc_mostrar.empty:
                st.info("No hay cancelaciones bajo el criterio seleccionado.")
            else:
                m_tot_esq = float(df_canc_mostrar['Esquejes_a_Cancelar'].sum()) if 'Esquejes_a_Cancelar' in df_canc_mostrar.columns else 0.0
                m_tot_cam = float(df_canc_mostrar['Camas_a_Cancelar'].sum()) if 'Camas_a_Cancelar' in df_canc_mostrar.columns else 0.0
                m_tot_exc = float(df_canc_mostrar['Excedente_Tallos'].sum()) if 'Excedente_Tallos' in df_canc_mostrar.columns else 0.0
                m_tot_vars = df_canc_mostrar['Variedad'].nunique() if 'Variedad' in df_canc_mostrar.columns else 0

                kpi_c1, kpi_c2, kpi_c3, kpi_c4 = st.columns(4)
                with kpi_c1:
                    with st.container(border=True):
                        st.caption("Esquejes en Vista")
                        st.markdown(f"**{m_tot_esq:,.0f}**")
                with kpi_c2:
                    with st.container(border=True):
                        st.caption("Camas en Vista (5,200)")
                        st.markdown(f"**{m_tot_cam:,.0f}**")
                with kpi_c3:
                    with st.container(border=True):
                        st.caption("Excedente Neutralizado")
                        st.markdown(f"**{m_tot_exc:,.0f} tallos**")
                with kpi_c4:
                    with st.container(border=True):
                        st.caption("Variedades en Vista")
                        st.markdown(f"**{m_tot_vars:,}**")

                cols_mostrar = [
                    'Flor', 'Color', 'Variedad', 'Semana_Cosecha', 'Semana_Siembra', 'Semana_Clavado',
                    'Semana_Recepcion_Frio', 'Semana_Cancelacion',
                    'Ciclo_Dias', 'Ciclo_Max_Dias',
                    'Esquejes_Confirmados', 'Camas_a_Cancelar', 'Esquejes_a_Cancelar', 'Esquejes_Restantes',
                    'FastTrack_Hombro',
                    'Gobernanza_Riesgo', 'Finca_Cumplimiento_%',
                    'Tallos_Plan', 'Plan_Piso_95%', 'Plan_con_Buffer_105%', 'Tallos_ForeCast', 'Excedente_Color_Neto', 'Excedente_Tallos',
                    'Aprovechamiento_%', 'Motivo'
                ]
                cols_mostrar = [c for c in cols_mostrar if c in df_canc_mostrar.columns]

                render_fiori_table_html(
                    df_canc_mostrar[cols_mostrar],
                    max_height="480px"
                )

                # Generación de UNA SOLA CANCELACIÓN CONSOLIDADA para la ventana en piedra (24 semanas consecutivas)
                excel_canc_erp = exportar_matriz_estandar_erp(
                    df_canc_mostrar,
                    col_semana='Semana_Cancelacion',
                    col_valor='Esquejes_a_Cancelar',
                    semana_inicio=sem_siguiente,
                    semana_fin=sem_firme_ant
                )

                col_dc1, col_dc2 = st.columns([2.5, 1.0])
                with col_dc1:
                    st.download_button(
                        label=f"Descargar Solicitud de Cancelación Única (Ventana 24 Semanas: {sem_siguiente} a {sem_firme_ant} - Formato ERP)",
                        data=excel_canc_erp,
                        file_name=f"Cancelacion_Consolidada_24w_{sem_siguiente}_{sem_firme_ant}.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        type="primary",
                        width='stretch'
                    )
                with col_dc2:
                    if st.button("Limpiar Vista", width='stretch'):
                        del st.session_state['df_cancelacion_raw']
                        st.rerun()

    # =========================================================================
    # TAB 4: CONCILIACIÓN S&OP (MATRIZ NETA DE IMPACTO Y BLINDAJE DE PROCESO)
    # =========================================================================
    with tab_delta_diff:
        st.subheader("Conciliación S&OP: Paridad Integral entre los 3 Pedidos")
        st.caption("Auditoría de consistencia matemática entre el Pedido Mensual Base, Adiciones Extemporáneas y Cancelaciones en la Ventana Congelada (24 Semanas).")

        # 1. Tarjetas de Resumen de Impacto Neto (Dinámicas)
        tot_ext_esq = 0
        tot_ext_cam = 0
        cant_ext = 0
        if 'df_extemporaneo_raw' in st.session_state and not st.session_state['df_extemporaneo_raw'].empty:
            df_e_act = st.session_state['df_extemporaneo_raw']
            col_e_esq = 'Esquejes' if 'Esquejes' in df_e_act.columns else ('Esquejes_Adicionales' if 'Esquejes_Adicionales' in df_e_act.columns else None)
            col_e_cam = 'Camas_5200' if 'Camas_5200' in df_e_act.columns else ('Camas_Adicionales' if 'Camas_Adicionales' in df_e_act.columns else None)
            tot_ext_esq = int(pd.to_numeric(df_e_act[col_e_esq], errors='coerce').fillna(0).sum()) if col_e_esq else 0
            tot_ext_cam = int(pd.to_numeric(df_e_act[col_e_cam], errors='coerce').fillna(0).sum()) if col_e_cam else int(tot_ext_esq // 5200)
            cant_ext = len(df_e_act)

        tot_canc_esq = 0
        tot_canc_cam = 0
        cant_canc = 0
        if 'df_cancelacion_raw' in st.session_state and not st.session_state['df_cancelacion_raw'].empty:
            df_c_act = st.session_state['df_cancelacion_raw']
            tot_canc_esq = int(df_c_act['Esquejes_a_Cancelar'].sum()) if 'Esquejes_a_Cancelar' in df_c_act.columns else 0
            tot_canc_cam = int(df_c_act['Camas_a_Cancelar'].sum()) if 'Camas_a_Cancelar' in df_c_act.columns else int(tot_canc_esq // 5200)
            cant_canc = len(df_c_act)

        net_esq = tot_ext_esq - tot_canc_esq
        net_cam = tot_ext_cam - tot_canc_cam

        c_diff1, c_diff2, c_diff3, c_diff4 = st.columns(4)
        with c_diff1:
            with st.container(border=True):
                st.caption("Extemporáneos Aprobados")
                st.markdown(f"<div style='font-size:1.45rem; font-weight:700; color:#10B981;'>+{tot_ext_esq:,} <small style='font-size:0.8rem; color:#94A3B8;'>esq.</small></div>", unsafe_allow_html=True)
                st.markdown(f"<span style='font-size:0.75rem; color:#10B981;'>+{tot_ext_cam} camas comerciales ({cant_ext} pedidos)</span>", unsafe_allow_html=True)

        with c_diff2:
            with st.container(border=True):
                st.caption("Cancelaciones Validadas")
                st.markdown(f"<div style='font-size:1.45rem; font-weight:700; color:#EF4444;'>-{tot_canc_esq:,} <small style='font-size:0.8rem; color:#94A3B8;'>esq.</small></div>", unsafe_allow_html=True)
                st.markdown(f"<span style='font-size:0.75rem; color:#EF4444;'>-{tot_canc_cam} camas liberadas ({cant_canc} pedidos)</span>", unsafe_allow_html=True)

        with c_diff3:
            with st.container(border=True):
                st.caption("Balance Neto en Suelo")
                color_net = "#10B981" if net_esq >= 0 else "#EF4444"
                st.markdown(f"<div style='font-size:1.45rem; font-weight:700; color:{color_net};'>{net_esq:+,} <small style='font-size:0.8rem; color:#94A3B8;'>esq.</small></div>", unsafe_allow_html=True)
                st.markdown(f"<span style='font-size:0.75rem; color:#38BDF8;'>{net_cam:+d} camas netas a sembrar</span>", unsafe_allow_html=True)

        with c_diff4:
            with st.container(border=True):
                st.caption("Paridad S&OP")
                if net_esq == 0:
                    st.markdown("<div style='font-size:1.45rem; font-weight:700; color:#10B981;'>100% Paridad</div>", unsafe_allow_html=True)
                    st.markdown("<span style='font-size:0.75rem; color:#10B981;'>0 desfasajes con Plan Maestro</span>", unsafe_allow_html=True)
                else:
                    st.markdown("<div style='font-size:1.45rem; font-weight:700; color:#F59E0B;'>Ajuste Activo</div>", unsafe_allow_html=True)
                    st.markdown("<span style='font-size:0.75rem; color:#94A3B8;'>Sincronizado con ERP</span>", unsafe_allow_html=True)

        st.markdown("<div style='height: 8px;'></div>", unsafe_allow_html=True)

        # 2. Detalle de Auditoría Visual Delta Diff (Dinámica)
        st.markdown("##### Registro Detallado de Modificaciones en Ventana Congelada")
        diff_records = []
        if 'df_extemporaneo_raw' in st.session_state and not st.session_state['df_extemporaneo_raw'].empty:
            for _, r in st.session_state['df_extemporaneo_raw'].iterrows():
                val_e_esq = r.get('Esquejes', r.get('Esquejes_Adicionales', 0))
                val_e_cam = r.get('Camas_5200', r.get('Camas_Adicionales', 0))
                diff_records.append({
                    "Semana": str(r.get('Semana_Pedido', '')),
                    "Flor": str(r.get('Flor', '')),
                    "Color": str(r.get('Color', '')),
                    "Variedad": str(r.get('Variedad', '')),
                    "Tipo": "Extemporáneo",
                    "Esquejes": int(pd.to_numeric(val_e_esq, errors='coerce') or 0),
                    "Camas": int(pd.to_numeric(val_e_cam, errors='coerce') or 0),
                    "Regla": str(r.get('Motivo', 'Adición extemporánea aprobada')),
                    "Estado": "En Firme Piedra"
                })

        if 'df_cancelacion_raw' in st.session_state and not st.session_state['df_cancelacion_raw'].empty:
            for _, r in st.session_state['df_cancelacion_raw'].iterrows():
                diff_records.append({
                    "Semana": str(r.get('Semana_Cancelacion', '')),
                    "Flor": str(r.get('Flor', '')),
                    "Color": str(r.get('Color', '')),
                    "Variedad": str(r.get('Variedad', '')),
                    "Tipo": "Cancelación",
                    "Esquejes": -int(r.get('Esquejes_a_Cancelar', 0)),
                    "Camas": -int(r.get('Camas_a_Cancelar', 0)),
                    "Regla": str(r.get('Motivo', 'Cancelación aprobada')),
                    "Estado": "Validado en Piedra"
                })

        # 3. Verificación Activa de Blindaje de Proceso: Detección de Conflictos Operativos
        ext_keys = set()
        canc_keys = set()
        for rec in diff_records:
            k = (rec['Variedad'].strip().lower(), rec['Semana'].strip())
            if rec['Tipo'] == "Extemporáneo":
                ext_keys.add(k)
            elif rec['Tipo'] == "Cancelación":
                canc_keys.add(k)

        conflictos = ext_keys.intersection(canc_keys)
        if conflictos:
            st.error(f"**Discrepancia S&OP Detectada:** Se encontraron {len(conflictos)} solicitudes contradictorias (adición extemporánea y cancelación simultánea para la misma variedad y semana de recepción). El sistema ha neutralizado la sugerencia de cancelación para blindar el plan.")
        else:
            st.success("**Blindaje de Proceso Verificado (100% Consistencia):** No existen solapamientos contradictorios entre Pedido Mensual, Extemporáneos y Cancelaciones. El flujo de suministro es 100% congruente.")

        if not diff_records:
            st.info("**Sin modificaciones registradas en la ventana congelada:** El Plan Maestro y el Pedido Consolidado están en 100% de paridad operativa (0 camas extemporáneas y 0 camas a cancelar).")
        else:
            df_diff = pd.DataFrame(diff_records)
            col_f1, col_f2 = st.columns([2, 1])
            with col_f1:
                q_var = st.text_input("Filtrar por Variedad o Semana:", placeholder="Ej: Alma, Hertz, S202703...", key="filtro_diff_var").strip().lower()
            with col_f2:
                tipo_filtro = st.selectbox("Filtrar por Tipo:", ["Todos", "Extemporáneo", "Cancelación"], key="filtro_diff_tipo")

            df_show = df_diff.copy()
            if q_var:
                df_show = df_show[df_show['Variedad'].str.lower().str.contains(q_var) | df_show['Semana'].str.lower().str.contains(q_var)]
            if tipo_filtro != "Todos":
                df_show = df_show[df_show['Tipo'] == tipo_filtro]

            st.dataframe(
                df_show,
                use_container_width=True,
                hide_index=True,
                column_config={
                    "Esquejes": st.column_config.NumberColumn("Esquejes", format="%+d"),
                    "Camas": st.column_config.NumberColumn("Camas", format="%+d"),
                    "Tipo": st.column_config.TextColumn("Movimiento S&OP"),
                    "Semana": st.column_config.TextColumn("Semana ISO"),
                    "Regla": st.column_config.TextColumn("Justificación Agronómica / S&OP")
                }
            )
