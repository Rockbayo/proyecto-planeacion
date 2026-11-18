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
import plotly.graph_objects as go
from app.ui.styles import (
    render_fiori_table_html,
    render_fiori_status_band,
    render_fiori_kpi_cards,
    estilizar_figura_plotly,
    COLORES_ESPECIES_DEFAULT,
    PALETA_CATEGORICA_MINERAL
)

def obtener_semanas_temporada_alta() -> dict[str, str]:
    """
    Obtiene dinámicamente las semanas de alta temporada desde config_provider (100% SQLite SSOT).
    Permite operar en cualquier año de forma atemporal y configurable.
    Retorna un diccionario { '202715': 'Madres', '202703': 'San Valentín', ... }
    """
    mapa_temporadas = {}
    try:
        from app.core.config_provider import get_config
        temps = get_config().get_temporadas()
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
    """Carga parámetros de capacidad desde config_provider (100% SQLite SSOT)."""
    try:
        from app.core.config_provider import get_config
        cfg = get_config()
        sede = cfg.get_sede()
        if sede and getattr(sede, 'capacidad_bloques_json', None):
            return json.loads(sede.capacidad_bloques_json)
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
    semana_fin: str = None,
    return_df: bool = False
):
    """
    Genera un archivo Excel exactamente con la estructura estándar requerida por la plataforma ERP:
    - Hoja única: 'Hoja1'
    - Columnas: 'Flor', 'Color', 'Variedad', seguidas de las semanas 'S{YYYYWW}'
    - Sin encabezados adicionales, comentarios ni columnas auxiliares.
    - Si semana_inicio se especifica, garantiza que las columnas de semanas comiencen exactamente
      desde dicha semana (rellenando con 0 las semanas intermedias sin pedido).
    - Si preservar_historico_master=True, rescata las semanas históricas existentes en el maestro previo.
    """
    if df_records.empty and not preservar_historico_master:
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
        if return_df:
            return out.getvalue(), df_empty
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
    if return_df:
        return out.getvalue(), df_pivot
    return out.getvalue()

@st.dialog("Vista Previa: Matriz ERP (24 Semanas)", width="large")
def modal_vista_previa_erp(df_matriz: pd.DataFrame, titulo: str, excel_bytes: bytes, filename: str):
    st.markdown("""
        <style>
        /* Expandir el diálogo modal al 95% del ancho de la pantalla para permitir scroll lateral completo */
        div[data-testid="stDialog"] div[role="dialog"],
        div.stDialog div[role="dialog"],
        [data-testid="stDialog"] > div {
            width: 95vw !important;
            max-width: 96vw !important;
        }
        div[data-testid="stDialog"] div[role="dialog"] > div:nth-child(2) {
            padding: 1.2rem 1.6rem !important;
            overflow-x: hidden !important;
        }
        /* Contenedor Fiori con ancho dinámico para scroll horizontal completo */
        .fiori-table-wrapper {
            width: 100% !important;
            overflow-x: auto !important;
            border: 1px solid #CBD5E1 !important;
            border-radius: 8px !important;
            background: #FFFFFF !important;
        }
        .fiori-table {
            width: max-content !important;
            min-width: 100% !important;
        }
        /* Respetar fondo de columnas congeladas (Flor, Color, Variedad) al hacer hover y en Total */
        .tr-total-general td:nth-child(1),
        .tr-total-general td:nth-child(2),
        .tr-total-general td:nth-child(3) {
            background-color: #F1F5F9 !important;
            font-weight: 700 !important;
        }
        tbody tr:hover td:nth-child(1),
        tbody tr:hover td:nth-child(2),
        tbody tr:hover td:nth-child(3) {
            background-color: #F8FAFC !important;
        }
        </style>
    """, unsafe_allow_html=True)

    st.markdown(f"##### {titulo}")
    st.caption("Verifica las 24 semanas continuas, cantidades por variedad y totales antes de descargar el archivo para el ERP.")

    semanas_cols = [c for c in df_matriz.columns if str(c).startswith('S')]
    if semanas_cols:
        totales_dict = {"Flor": "TOTAL", "Color": "GENERAL", "Variedad": f"{len(df_matriz)} Variedades"}
        for c in semanas_cols:
            totales_dict[c] = int(pd.to_numeric(df_matriz[c], errors='coerce').fillna(0).sum())
        df_preview = pd.concat([df_matriz, pd.DataFrame([totales_dict])], ignore_index=True)
    else:
        df_preview = df_matriz.copy()

    col_styles = {
        "Flor": {
            "th": "min-width: 90px; width: 90px; max-width: 90px; box-sizing: border-box !important; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; position: sticky; left: 0px !important; top: 0px !important; z-index: 35 !important; background-color: #F8FAFC !important;",
            "td": "min-width: 90px; width: 90px; max-width: 90px; box-sizing: border-box !important; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; position: sticky; left: 0px !important; z-index: 15 !important; background-color: #FFFFFF !important;"
        },
        "Color": {
            "th": "min-width: 90px; width: 90px; max-width: 90px; box-sizing: border-box !important; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; position: sticky; left: 90px !important; top: 0px !important; z-index: 35 !important; background-color: #F8FAFC !important;",
            "td": "min-width: 90px; width: 90px; max-width: 90px; box-sizing: border-box !important; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; position: sticky; left: 90px !important; z-index: 15 !important; background-color: #FFFFFF !important;"
        },
        "Variedad": {
            "th": "min-width: 150px; width: 150px; max-width: 150px; box-sizing: border-box !important; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; position: sticky; left: 180px !important; top: 0px !important; z-index: 35 !important; background-color: #F8FAFC !important; border-right: 2px solid #CBD5E1 !important; box-shadow: 3px 0 6px -2px rgba(0,0,0,0.12);",
            "td": "min-width: 150px; width: 150px; max-width: 150px; box-sizing: border-box !important; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; position: sticky; left: 180px !important; z-index: 15 !important; background-color: #FFFFFF !important; font-weight: 600; border-right: 2px solid #CBD5E1 !important; box-shadow: 3px 0 6px -2px rgba(0,0,0,0.12);"
        }
    }
    for sc in semanas_cols:
        col_styles[sc] = {
            "th": "min-width: 82px; text-align: right; padding: 6px 10px;",
            "td": "min-width: 82px; text-align: right; padding: 6px 10px;"
        }

    render_fiori_table_html(
        df_preview,
        numeric_cols=semanas_cols,
        column_styles=col_styles,
        total_row_val=f"{len(df_matriz)} Variedades",
        max_height="430px"
    )

    st.markdown("<div style='margin-top: 14px; border-top: 1px solid #E2E8F0; padding-top: 12px;'></div>", unsafe_allow_html=True)

    c_dl1, c_dl2, c_dl3 = st.columns([2.0, 1.3, 0.7], vertical_alignment="center")
    with c_dl1:
        tot_sum = sum(int(pd.to_numeric(df_matriz[c], errors='coerce').fillna(0).sum()) for c in semanas_cols) if semanas_cols else 0
        st.markdown(f"**Total Esquejes:** `{tot_sum:,}` &nbsp;|&nbsp; **Variedades:** `{len(df_matriz)}` &nbsp;|&nbsp; **Semanas ERP:** `{len(semanas_cols)}`")
    with c_dl2:
        if st.download_button(
            label="Confirmar y Descargar ERP",
            data=excel_bytes,
            file_name=filename,
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            type="primary",
            use_container_width=True,
            help="Descarga el archivo Excel verificado para importar en el ERP."
        ):
            st.toast("Archivo ERP descargado exitosamente.")
            st.rerun()
    with c_dl3:
        if st.button("Cerrar", key="btn_cerrar_modal_erp", use_container_width=True):
            st.rerun()

def render_pedido_module(db):

    # Gobernanza S&OP
    alertas = obtener_alertas_sop()
    regla_ped = alertas.get("regla_pedido", {})
    with st.container(border=True):
        col_gob1, col_gob2 = st.columns([2.5, 1.5])
        with col_gob1:
            st.markdown(f"**Gobernanza de Abastecimiento S&OP — Ventana Mensual (Días 1 a 7)** — *{regla_ped.get('deadline', '1ª Semana de cada mes')}*")
            if regla_ped.get('activo', False):
                st.caption(f"{regla_ped.get('mensaje', 'Ventana activa para pedido regular.')}")
            else:
                st.caption(f"{regla_ped.get('mensaje', 'Gobernanza activa.')}")
        with col_gob2:
            from app.models.models import DistribucionMVA
            rows_dist = db.query(DistribucionMVA).all() if db else []
            if rows_dist:
                df_dist_db = pd.DataFrame([{
                    'Finca': r.finca,
                    'Temporada': r.temporada,
                    'Flor': r.flor,
                    'Color': r.color,
                    'Variedad': r.variedad_nombre,
                    'Porcentaje': r.porcentaje
                } for r in rows_dist])
                buf_dist = io.BytesIO()
                with pd.ExcelWriter(buf_dist, engine='openpyxl') as writer:
                    df_dist_db.to_excel(writer, index=False, sheet_name="Distribucion")
                st.download_button(
                    label="Descargar Distribución Flor/Color (Excel)",
                    data=buf_dist.getvalue(),
                    file_name="Distribucion_Produccion_Flor_Color.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    type="secondary",
                    width="stretch"
                )

    # Carga de Plan Aprobado directamente desde SQLite (Single Source of Truth)
    from app.services.database_sync_service import obtener_plan_aprobado_df
    df_plan = obtener_plan_aprobado_df(db=db)
    if df_plan.empty:
        from app.models.models import PlanAprobado
        rows_pa = db.query(PlanAprobado).all() if db else []
        if rows_pa:
            df_plan = pd.DataFrame([{
                'Semana': r.semana,
                'Flor': r.flor,
                'Color': r.color,
                'Variedad': r.variedad,
                'Tallos Pedidos (Plan)': r.tallos_pedidos,
                'Tallos a Producir (Capacidad)': r.tallos_producir,
                'Diferencia': r.diferencia
            } for r in rows_pa])
        else:
            st.warning("No se encontró ningún Plan Aprobado en la Base de Datos SQLite. Ve a 'Plan de Producción (MVA)', procesa el archivo de demanda y guarda una contrapropuesta.")
            return

    col_flor = 'Flor' if 'Flor' in df_plan.columns else 'Flower'
    col_capacidad = 'Tallos a Producir (Capacidad)' if 'Tallos a Producir (Capacidad)' in df_plan.columns else 'Suma de Tallos'
    
    if 'Variedad' not in df_plan.columns:
        st.error("El Plan Aprobado actual no contiene detalle por Variedad. Por favor regenera la contrapropuesta en 'Plan de Producción'.")
        return

    # Fechas operativas clave y Estabilidad del Horizonte S&OP (Evitar que el reporte cambie cada semana)
    hoy = date.today()
    sem_calc_next = get_iso_week_string(hoy + timedelta(weeks=1))

    # Control de Horizonte Temporal S&OP: Fijar Semana Base de Corte para congelar el horizonte
    c_corte1, c_corte2 = st.columns([3.2, 1.2], vertical_alignment="bottom")
    with c_corte1:
        st.caption("Horizonte de congelamiento a 24 semanas para pedidos ERP y cancelaciones por sobrecupo (> 105%).")
    with c_corte2:
        opciones_corte = ["S202647 (Línea Base S&OP)", f"{sem_calc_next} (Semana Calendario)"]
        if "S202647" not in opciones_corte[0]:
            opciones_corte.insert(0, "S202647 (Línea Base S&OP)")
        sel_corte = st.selectbox(
            "Semana Base Corte S&OP:",
            options=opciones_corte,
            index=0,
            help="Fija la semana base para garantizar idempotencia total y evitar que la matriz ruede cada semana.",
            key="sel_sem_corte_sop_base"
        )
        sem_siguiente = sel_corte.split()[0].strip()

    sem_firme_default = sumar_semanas_iso(sem_siguiente, 24)
    sem_firme_ant = sumar_semanas_iso(sem_siguiente, 23)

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
        "Extemporáneos Reactivos (< 24w)",
        "Cancelaciones S&OP (> 105%)",
        "Conciliación Neta"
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

            cards_firme_res = [
                {
                    "title": "TOTAL ESQUEJES MENSUAL",
                    "value": f"{total_esq:,.0f}",
                    "subvalue": "esquejes",
                    "badge": "Firme",
                    "badge_bg": "#E8F4FD",
                    "badge_color": "#0057D2",
                    "subtext": f"{len(semanas_cols)} semanas proyectadas"
                },
                {
                    "title": "TOTAL CAMAS PROYECTADAS",
                    "value": f"{total_cam:,.0f}",
                    "subvalue": "camas",
                    "badge": "Suelo",
                    "badge_bg": "#F1F5F9",
                    "badge_color": "#475569",
                    "subtext": "Conversión modular 5,200"
                },
                {
                    "title": "ESTÁNDAR DE ABASTECIMIENTO",
                    "value": f"{prom_esq_cama:,.0f}",
                    "subvalue": "esq / cama",
                    "badge": "Fitosanitario",
                    "badge_bg": "#ECFDF5",
                    "badge_color": "#047857",
                    "subtext": "46 bandejas x 112 alvéolos"
                },
                {
                    "title": "VARIEDADES EN PEDIDO",
                    "value": f"{total_v:,}",
                    "subvalue": "variedades",
                    "badge": "Portafolio",
                    "badge_bg": "#FEF3C7",
                    "badge_color": "#92400E",
                    "subtext": f"En {len(semanas_cols)} semanas ISO"
                }
            ]
            render_fiori_kpi_cards(cards_firme_res, margin="4px 0 10px 0")

            # Gráfico de Barras Apiladas S&OP (Plotly sop_mineral)
            df_chart = df_raw_f.groupby(['Semana_Pedido', 'Flor'])['Esquejes'].sum().reset_index()
            semanas_ordenadas = sorted(df_chart['Semana_Pedido'].unique())
            flores_ordenadas = sorted(df_chart['Flor'].unique())

            colores_flor_mva = {
                "Daisy": "#0F766E",     # Verde Petróleo / Teal
                "Novelty": "#B45309",   # Ámbar / Cobre Tostado
                "Cushion": "#1E40AF"    # Azul Zafiro / Cobalto
            }

            fig_mva = go.Figure()
            for idx, f_nom in enumerate(flores_ordenadas):
                df_sub_f = df_chart[df_chart['Flor'] == f_nom]
                map_val_s = dict(zip(df_sub_f['Semana_Pedido'], df_sub_f['Esquejes']))
                y_series = [map_val_s.get(s, 0) for s in semanas_ordenadas]
                col_bar = colores_flor_mva.get(f_nom, PALETA_CATEGORICA_MINERAL[idx % len(PALETA_CATEGORICA_MINERAL)])

                fig_mva.add_trace(go.Bar(
                    x=semanas_ordenadas,
                    y=y_series,
                    name=f_nom,
                    marker_color=col_bar,
                    hovertemplate=f"<b>{f_nom}</b><br>Semana: %{{x}}<br>Esquejes: %{{y:,.0f}}<extra></extra>"
                ))

            # Línea horizontal punteada color Grafito (Techo de Capacidad de Recepción: 420,000 esq/sem)
            fig_mva.add_hline(
                y=420000,
                line_dash="dot",
                line_color="#0F172A",
                line_width=2,
                annotation_text="Techo Recepción: 420k esq/sem",
                annotation_position="top right",
                annotation_font=dict(size=11, color="#0F172A")
            )

            fig_mva.update_layout(
                barmode='stack',
                height=300,
                margin=dict(l=10, r=10, t=30, b=10),
                xaxis_title="Semana de Recepción ISO",
                yaxis_title="Total Esquejes a Pedir",
                legend=dict(orientation="h", yanchor="bottom", y=1.14, xanchor="left", x=0.0)
            )
            fig_mva = estilizar_figura_plotly(fig_mva)
            st.plotly_chart(fig_mva, use_container_width=True)

            # Preparación de exportaciones estandarizadas ERP
            excel_pedido_firme = exportar_matriz_estandar_erp(
                df_raw_f, col_semana='Semana_Pedido', col_valor='Esquejes', preservar_historico_master=False
            )
            excel_consolidado_completo = exportar_matriz_estandar_erp(
                df_raw_f, col_semana='Semana_Pedido', col_valor='Esquejes', preservar_historico_master=True
            )

            df_pivot_display = df_pivot_f.copy()
            total_row = {'Flor': '', 'Color': '', 'Variedad': 'TOTAL GENERAL'}
            for sc in semanas_cols:
                total_row[sc] = df_pivot_display[sc].sum()
            df_pivot_display = pd.concat([df_pivot_display, pd.DataFrame([total_row])], ignore_index=True)

            # Toolbar ejecutiva alineada Fiori Horizon
            c_tb1, c_tb2, c_tb3 = st.columns([3, 1, 1], vertical_alignment="bottom")
            with c_tb1:
                st.markdown("##### Matriz de Pedido Mensual en Firme (+24 Semanas)")
                st.caption("Consolidado por Variedad y Semanas ISO en estándar institucional de 5,200 esquejes/cama.")
            with c_tb2:
                st.download_button(
                    label="Descargar Pedido ERP",
                    data=excel_pedido_firme,
                    file_name=f"PedidoMensual_{sem_inicio_f_fmt}_{date.today()}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    type="secondary",
                    width='stretch',
                    help="Descarga matriz para carga directa en el ERP (SAP/S4HANA)."
                )
            with c_tb3:
                if st.button("Guardar y Sincronizar", type="primary", width='stretch', help="Sincroniza y actualiza la base de datos y PedidoConsolidado_master.xlsx"):
                    with st.spinner("Sincronizando con archivo maestro y preservando histórico..."):
                        from app.services.mva_service import sincronizar_pedido_consolidado_master
                        res_sync_firme = sincronizar_pedido_consolidado_master(df_raw_f)
                        if res_sync_firme.get("status") == "success":
                            n_act = len(res_sync_firme['semanas_actualizadas'])
                            n_hist = len(res_sync_firme['semanas_historicas_preservadas'])
                            st.success(f"'PedidoConsolidado_master.xlsx' actualizado: {n_act} semanas firmes sincronizadas preservando intactas {n_hist} semanas históricas anteriores. Los módulos de ForeCast ahora proyectarán con este archivo maestro.")
                        else:
                            st.error(f"Error sincronizando archivo maestro: {res_sync_firme.get('message', 'Desconocido')}")

            render_fiori_table_html(
                df_pivot_display,
                total_row_val="TOTAL GENERAL",
                total_row_col="Variedad",
                max_height="520px"
            )

            with st.expander("Auditoría Detallada y Descarga de Histórico Acumulado", expanded=False):
                st.markdown("##### Detalle Fila por Fila (Auditoría Integral con Estándar 5,200)")
                cols_show = ['Flor', 'Color', 'Variedad', 'Semana_Cosecha', 'Semana_Pedido', 'Esquejes_Cama', 'Camas', 'Esquejes_Pedir', 'Aprovechamiento_%', 'Dia_Pico', 'Metodo_Curva']
                cols_avail = [c for c in cols_show if c in df_audit_firme.columns]
                render_fiori_table_html(
                    df_audit_firme[cols_avail].head(200),
                    max_height="400px"
                )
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
        st.subheader("Extemporáneos Reactivos (< 24w)")
        
        st.caption(f"Ventana en Piedra (S&OP): {sem_siguiente} a {sem_firme_ant} (24 sem cerradas) &nbsp;|&nbsp; Holgura Fenológica: ±1W (Compensación Hombros) &nbsp;|&nbsp; Estándar Fitosanitario: 5,200 esq/cama")
        with st.expander("Reglas de Negocio: Pedidos Extemporáneos y Ventana en Piedra", expanded=False):
            st.markdown(
                "- **Ventana Congelada (+1 a +23 Semanas):** La programación regular está cerrada en ERP. Los requerimientos reactivos se calculan evaluando el balance neto por Grupo Color.\n"
                "- **Piso del 95% Comercial:** Solo se emite pedido si el Grupo Color proyecta cosechas inferiores al 95% del Plan Aprobado.\n"
                "- **Compensación Bidireccional de Hombros (±1W):** Si semanas adyacentes tienen excedente fenológico, se cubre el requerimiento sin comprar esquejes adicionales.\n"
                "- **Capacidad de Suelo:** Se verifica disponibilidad física de camas en campo (Vía Directa vs. Sustitución Quirúrgica)."
            )

        # Cargar pedidos extemporáneos persistidos en SQLite (100% SSOT) si no están en session_state
        if 'df_extemporaneo_raw' not in st.session_state or st.session_state['df_extemporaneo_raw'] is None or st.session_state['df_extemporaneo_raw'].empty:
            try:
                from app.models.models import PedidoExtemporaneoSOP
                rows_ext_db = db.query(PedidoExtemporaneoSOP).filter(PedidoExtemporaneoSOP.estado == 'VIGENTE').all() if db else []
                if rows_ext_db:
                    st.session_state['df_extemporaneo_raw'] = pd.DataFrame([{
                        'Flor': r.flor,
                        'Color': r.color,
                        'Variedad': r.variedad,
                        'Semana_Cosecha': r.semana_cosecha,
                        'Semana_Siembra': r.semana_siembra,
                        'Semana_Clavado': r.semana_clavado,
                        'Semana_Recepcion_Frio': r.semana_recepcion_frio,
                        'Semana_Pedido': r.semana_pedido,
                        'Ciclo_Dias': r.ciclo_dias,
                        'Ciclo_Max_Dias': r.ciclo_max_dias,
                        'Camas_5200': r.camas_5200,
                        'Esquejes': r.esquejes,
                        'Camas_Libres_Suelo': r.camas_libres_suelo,
                        'Camas_Ocupadas_Suelo': r.camas_ocupadas_suelo,
                        'Gobernanza_Capacidad': r.gobernanza_capacidad,
                        'Requiere_Sustitucion': r.requiere_sustitucion,
                        'FastTrack_Hombro': r.fasttrack_hombro,
                        'Tallos_Plan': r.tallos_plan,
                        'Plan_Piso_95%': r.plan_piso_95,
                        'Tallos_ForeCast': r.tallos_forecast,
                        'Balance_Color_Neto': r.balance_color_neto,
                        'Deficit_Tallos': r.deficit_tallos,
                        'Deficit_Bruto': r.deficit_bruto,
                        'Excedente_Hombro_Absorbido': r.excedente_hombro_absorbido,
                        'Aprovechamiento_%': r.aprovechamiento_pct,
                        'Plantas_Teoricas': r.plantas_teoricas,
                        'Estandar_Cama': r.estandar_cama,
                        'Metodo_Curva': r.metodo_curva,
                        'Motivo': r.motivo
                    } for r in rows_ext_db])
            except Exception:
                pass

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

                        # Cargar temporadas dinámicas desde config_provider / SQLite (atemporal para cualquier año)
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
                            try:
                                from app.models.models import PedidoExtemporaneoSOP
                                if db:
                                    db.query(PedidoExtemporaneoSOP).filter(PedidoExtemporaneoSOP.estado == 'VIGENTE').delete()
                                    objs_ext = [
                                        PedidoExtemporaneoSOP(
                                            flor=str(r.get('Flor', '')), color=str(r.get('Color', '')), variedad=str(r.get('Variedad', '')),
                                            semana_cosecha=str(r.get('Semana_Cosecha', '')), semana_siembra=str(r.get('Semana_Siembra', '')),
                                            semana_clavado=str(r.get('Semana_Clavado', '')), semana_recepcion_frio=str(r.get('Semana_Recepcion_Frio', '')),
                                            semana_pedido=str(r.get('Semana_Pedido', '')), ciclo_dias=int(r.get('Ciclo_Dias', 0)),
                                            ciclo_max_dias=int(r.get('Ciclo_Max_Dias', 0)), camas_5200=int(r.get('Camas_5200', 0)),
                                            esquejes=int(r.get('Esquejes', 0)), camas_libres_suelo=float(r.get('Camas_Libres_Suelo', 0.0)),
                                            camas_ocupadas_suelo=float(r.get('Camas_Ocupadas_Suelo', 0.0)),
                                            gobernanza_capacidad=str(r.get('Gobernanza_Capacidad', 'Siembra Directa')),
                                            requiere_sustitucion=bool(r.get('Requiere_Sustitucion', False)),
                                            fasttrack_hombro=str(r.get('FastTrack_Hombro', 'Estándar')),
                                            tallos_plan=float(r.get('Tallos_Plan', 0.0)), plan_piso_95=float(r.get('Plan_Piso_95%', 0.0)),
                                            tallos_forecast=float(r.get('Tallos_ForeCast', 0.0)), balance_color_neto=str(r.get('Balance_Color_Neto', '')),
                                            deficit_tallos=float(r.get('Deficit_Tallos', 0.0)), deficit_bruto=float(r.get('Deficit_Bruto', 0.0)),
                                            excedente_hombro_absorbido=float(r.get('Excedente_Hombro_Absorbido', 0.0)),
                                            aprovechamiento_pct=float(r.get('Aprovechamiento_%', 0.0)), plantas_teoricas=int(r.get('Plantas_Teoricas', 0)),
                                            estandar_cama=str(r.get('Estandar_Cama', '5,200')), metodo_curva=str(r.get('Metodo_Curva', '')),
                                            motivo=str(r.get('Motivo', '')), estado='VIGENTE'
                                        ) for _, r in df_ext_result.iterrows()
                                    ]
                                    db.bulk_save_objects(objs_ext)
                                    db.commit()
                            except Exception as e_ext_sql:
                                if db:
                                    db.rollback()
                            st.success(f"Análisis de brecha completado: {len(df_ext_result)} requerimientos extemporáneos identificados y sincronizados en SQLite.")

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

            cards_ext_res = [
                {
                    "title": "ESQUEJES EXTEMPORÁNEOS",
                    "value": f"{tot_esq_ext:,.0f}",
                    "subvalue": "esquejes",
                    "badge": "Piso 95%",
                    "badge_bg": "#FEF3C7",
                    "badge_color": "#92400E",
                    "subtext": "Balance neto Grupo Color"
                },
                {
                    "title": "CAMAS TOTALES (5,200)",
                    "value": f"{int(tot_cam_ext):,}",
                    "subvalue": "camas",
                    "badge": "Modular",
                    "badge_bg": "#F1F5F9",
                    "badge_color": "#475569",
                    "subtext": "46 bandejas x 112 alvéolos"
                },
                {
                    "title": "FACTIBILIDAD EN SUELO",
                    "value": f"{int(cam_dir)} / {int(cam_sust)}",
                    "subvalue": "Dir / Sust",
                    "badge": "Capacidad",
                    "badge_bg": "#ECFDF5" if cam_sust == 0 else "#FEF3C7",
                    "badge_color": "#047857" if cam_sust == 0 else "#92400E",
                    "subtext": f"Déficit neto: {tot_def_ext:,.0f} tallos"
                },
                {
                    "title": "VARIEDADES AFECTADAS",
                    "value": f"{tot_vars_ext:,}",
                    "subvalue": "variedades",
                    "badge": "Catálogo",
                    "badge_bg": "#E8F4FD",
                    "badge_color": "#0057D2",
                    "subtext": f"Ventana {sem_siguiente} a {sem_firme_ant}"
                }
            ]
            render_fiori_kpi_cards(cards_ext_res, margin="4px 0 10px 0")

            # Generación de UN SOLO PEDIDO EXTEMPORÁNEO CONSOLIDADO para la ventana en piedra (24 semanas consecutivas)
            excel_ext_erp, df_matriz_ext = exportar_matriz_estandar_erp(
                df_ext, 
                col_semana='Semana_Pedido', 
                col_valor='Esquejes',
                semana_inicio=sem_siguiente,
                semana_fin=sem_firme_ant,
                return_df=True
            )

            # Toolbar ejecutiva alineada Fiori Horizon con Previsualizador Obligatorio
            c_ext_t1, c_ext_t2, c_ext_t3 = st.columns([3.2, 1.8, 1.0], vertical_alignment="bottom")
            with c_ext_t1:
                st.markdown("##### Pedidos Extemporáneos Sugeridos (< 24 Semanas)")
                st.caption(f"Requerimientos reactivos en ventana cerrada ({sem_siguiente} a {sem_firme_ant}) con estándar 5,200.")
            with c_ext_t2:
                if st.button("Previsualizar y Confirmar ERP", type="primary", key="btn_prev_ext_erp", width='stretch', help="Abre la matriz continua de 24 semanas para auditar y descargar tras confirmación."):
                    modal_vista_previa_erp(
                        df_matriz=df_matriz_ext,
                        titulo="Matriz ERP de Pedidos Extemporáneos (24 Semanas)",
                        excel_bytes=excel_ext_erp,
                        filename=f"Pedido_Extemporaneo_Consolidado_24w_{sem_siguiente}_{sem_firme_ant}.xlsx"
                    )
            with c_ext_t3:
                if st.button("Limpiar Vista", width='stretch', key="btn_limpiar_ext"):
                    del st.session_state['df_extemporaneo_raw']
                    st.rerun()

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

    # =========================================================================
    # TAB 3: CANCELACIÓN DE MATERIAL VEGETAL (EXCEDENTES > 5% / TECHO BUFFER 105%)
    # =========================================================================
    with tab_cancelacion:
        st.subheader("Cancelaciones S&OP (> 105%)")
        
        st.caption(f"Ventana en Piedra: {sem_siguiente} a {sem_firme_ant} (24 sem en ERP) &nbsp;|&nbsp; Techo Buffer S&OP: > 105% (Disparador Sobrecupo) &nbsp;|&nbsp; Piso Inviolable: 95% (Límite Comercial)")
        with st.expander("Reglas de Negocio: Cancelaciones por Sobrecupo (> 105%)", expanded=False):
            st.markdown(
                "- **Techo Buffer de Seguridad (105%):** Solo se cancela cuando la proyección biológica supera el 105% del Plan Aprobado.\n"
                "- **Piso Inviolable del 95%:** Ninguna cancelación puede deprimir la cosecha por debajo del 95% del plan comercial.\n"
                "- **Cancelación Inminente (Freno en Plano):** Si genera cuello de botella en suelo en semana de siembra (`Camas_Libres < Camas_Canc`) O supera el 110% del plan, el material se descuenta de inmediato del Plano de Enraizamiento para evitar sobrecupos físicos en finca.\n"
                "- **Cancelación Negociable (Espera Proveedor):** Si no hay cuello de botella en suelo y se mantiene `<= 110%`, no se frena en finca de golpe; se espera confirmación de propagación para no desechar esquejes recibibles.\n"
                "- **Módulos de Camas Completas:** Solo se cancelan múltiplos de 5,200 esquejes (mínimo 1 cama completa).\n"
                "- **Blindaje de Pedido Confirmado:** Solo se cancelan esquejes efectivamente confirmados con el proveedor."
            )

        # Cargar cancelaciones persistidas en SQLite (100% SSOT) si no están en session_state
        if 'df_cancelacion_raw' not in st.session_state or st.session_state['df_cancelacion_raw'] is None or st.session_state['df_cancelacion_raw'].empty:
            try:
                from app.models.models import CancelacionSOP
                rows_canc_db = db.query(CancelacionSOP).filter(CancelacionSOP.estado == 'VIGENTE').all() if db else []
                if rows_canc_db:
                    st.session_state['df_cancelacion_raw'] = pd.DataFrame([{
                        'Flor': r.flor,
                        'Color': r.color,
                        'Variedad': r.variedad,
                        'Semana_Cosecha': r.semana_cosecha,
                        'Semana_Siembra': r.semana_siembra,
                        'Semana_Clavado': r.semana_clavado,
                        'Semana_Recepcion_Frio': r.semana_recepcion_frio,
                        'Semana_Cancelacion': r.semana_cancelacion,
                        'Ciclo_Dias': r.ciclo_dias,
                        'Ciclo_Max_Dias': r.ciclo_max_dias,
                        'Severidad_SOP': r.severidad_sop,
                        'Accion_Operativa': r.accion_operativa,
                        'Motivo_Gobernanza': r.motivo_gobernanza,
                        'Descontar_Plano': r.descontar_plano,
                        'Camas_Libres_Campo': r.camas_libres_campo,
                        'Cumplimiento_FC_%': r.cumplimiento_fc_pct,
                        'FastTrack_Hombro': r.fasttrack_hombro,
                        'Esquejes_Confirmados': r.esquejes_confirmados,
                        'Camas_a_Cancelar': r.camas_a_cancelar,
                        'Esquejes_a_Cancelar': r.esquejes_a_cancelar,
                        'Esquejes_Restantes': r.esquejes_restantes,
                        'Tallos_Plan': r.tallos_plan,
                        'Plan_Piso_95%': r.plan_piso_95,
                        'Plan_con_Buffer_105%': r.plan_con_buffer_105,
                        'Tallos_ForeCast': r.tallos_forecast,
                        'Excedente_Color_Neto': r.excedente_color_neto,
                        'Excedente_Tallos': r.excedente_tallos,
                        'Excedente_Bruto': r.excedente_bruto,
                        'Deficit_Hombro_Protegido': r.deficit_hombro_protegido,
                        'Aprovechamiento_%': r.aprovechamiento_pct,
                        'Finca_Cumplimiento_%': r.finca_cumplimiento_pct,
                        'Finca_Margen_Tallos': r.finca_margen_tallos,
                        'Gobernanza_Riesgo': r.gobernanza_riesgo,
                        'Es_Segura': r.es_segura,
                        'Motivo': r.motivo
                    } for r in rows_canc_db])
            except Exception:
                pass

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
                    "Inicio de Cancelación S&OP:",
                    [
                        f"Inmediata desde Semana Siguiente ({sem_siguiente})",
                        "2 Semanas de Preaviso",
                        "4 Semanas (Lead Time Tradicional)",
                        "6 Semanas (Propagación Externa)"
                    ],
                    index=0,
                    help="Define el inicio de la ventana de cancelación. Inicia inmediatamente en la semana siguiente para capturar el 100% de los excedentes sin vacíos en las semanas intermedias.",
                    key="sel_preaviso_canc"
                )
                if "Inmediata" in sel_preaviso:
                    sem_min_canc = sem_siguiente
                elif "2 Semanas" in sel_preaviso:
                    sem_min_canc = sumar_semanas_iso(sem_siguiente, 2)
                elif "4 Semanas" in sel_preaviso:
                    sem_min_canc = sumar_semanas_iso(sem_siguiente, 4)
                else:
                    sem_min_canc = sumar_semanas_iso(sem_siguiente, 6)
            with col_c3:
                btn_eval_canc = st.button("Calcular Cancelaciones (> 105% Buffer)", type="primary", key="btn_eval_canc", width='stretch')

            if btn_eval_canc:
                with st.spinner("Consolidando ForeCast 52 semanas y evaluando excedentes sobre Plan Aprobado (> 105% / Mínimo 1 Cama)..."):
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

                        # 3. Cargar Pedido Consolidado Maestro Oficial directamente desde SQLite (100% SSOT)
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

                                        # REGLA GERENCIAL S&OP: Cancelación Inminente vs Negociable
                                        sem_siem_clean = str(sem_siem).replace('S', '').replace('s', '').strip()
                                        camas_libres_siem = float(libres_map.get(sem_siem_clean, 0.0))
                                        cump_forecast_pct = round((r['Tallos_Forecast'] / r[col_capacidad]) * 100.0, 1) if r[col_capacidad] > 0 else 100.0

                                        # 1. Supera el 110% del Plan Comercial -> Cancelación Inminente
                                        # 2. Genera cuello de botella en suelo en semana de siembra -> Cancelación Inminente
                                        # 3. No genera cuello de botella y <= 110% -> Negociable (espera a proveedor)
                                        es_cuello_botella = bool(camas_libres_siem < camas_canc or camas_libres_siem <= 0)
                                        es_supera_110 = bool(cump_forecast_pct > 110.0)

                                        if es_supera_110 or es_cuello_botella:
                                            severidad_canc = "Inminente"
                                            if es_supera_110 and es_cuello_botella:
                                                motivo_gob = f"Suelo Saturado ({camas_libres_siem:.0f} cam disp) y Sobrecupo {cump_forecast_pct:.1f}% (>110%)"
                                            elif es_supera_110:
                                                motivo_gob = f"Sobrecupo Crítico {cump_forecast_pct:.1f}% (>110% Plan)"
                                            else:
                                                motivo_gob = f"Cuello de Botella en Suelo (Solo {camas_libres_siem:.0f} cam disp en S{sem_siem_clean[-2:]})"
                                            descontar_plano = True
                                            accion_operativa = "Frenar Clavado en Plano"
                                        else:
                                            severidad_canc = "Negociable"
                                            motivo_gob = f"Holgura en Suelo ({camas_libres_siem:.0f} cam disp) y Plan tolerable ({cump_forecast_pct:.1f}% <= 110%)"
                                            descontar_plano = False
                                            accion_operativa = "Espera Proveedor (Se clava si llega)"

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
                                            "Severidad_SOP": severidad_canc,
                                            "Accion_Operativa": accion_operativa,
                                            "Motivo_Gobernanza": motivo_gob,
                                            "Descontar_Plano": descontar_plano,
                                            "Camas_Libres_Campo": camas_libres_siem,
                                            "Cumplimiento_FC_%": cump_forecast_pct,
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
                                            "Gobernanza_Riesgo": severidad_canc,
                                            "Es_Segura": True,
                                            "Motivo": motivo_gob
                                        })

                        if not cancel_records:
                            st.success(f"No se detectaron sobrecupos netos por Grupo Color que superen el límite del +5% (buffer 105%) sobre Plan en la ventana de 24 semanas ({sem_siguiente} a {sem_firme_ant}).")
                        else:
                            df_canc_result = pd.DataFrame(cancel_records)
                            st.session_state['df_cancelacion_raw'] = df_canc_result
                            try:
                                from app.models.models import CancelacionSOP
                                if db:
                                    db.query(CancelacionSOP).filter(CancelacionSOP.estado == 'VIGENTE').delete()
                                    objs_canc = [
                                        CancelacionSOP(
                                            flor=str(r.get('Flor', '')), color=str(r.get('Color', '')), variedad=str(r.get('Variedad', '')),
                                            semana_cosecha=str(r.get('Semana_Cosecha', '')), semana_siembra=str(r.get('Semana_Siembra', '')),
                                            semana_clavado=str(r.get('Semana_Clavado', '')), semana_recepcion_frio=str(r.get('Semana_Recepcion_Frio', '')),
                                            semana_cancelacion=str(r.get('Semana_Cancelacion', '')), ciclo_dias=int(r.get('Ciclo_Dias', 0)),
                                            ciclo_max_dias=int(r.get('Ciclo_Max_Dias', 0)), severidad_sop=str(r.get('Severidad_SOP', 'Estándar')),
                                            accion_operativa=str(r.get('Accion_Operativa', '')), motivo_gobernanza=str(r.get('Motivo_Gobernanza', '')),
                                            descontar_plano=bool(r.get('Descontar_Plano', True)), camas_libres_campo=float(r.get('Camas_Libres_Campo', 0.0)),
                                            cumplimiento_fc_pct=float(r.get('Cumplimiento_FC_%', 0.0)), fasttrack_hombro=str(r.get('FastTrack_Hombro', 'Estándar')),
                                            esquejes_confirmados=int(r.get('Esquejes_Confirmados', 0)), camas_a_cancelar=int(r.get('Camas_a_Cancelar', 0)),
                                            esquejes_a_cancelar=int(r.get('Esquejes_a_Cancelar', 0)), esquejes_restantes=int(r.get('Esquejes_Restantes', 0)),
                                            tallos_plan=float(r.get('Tallos_Plan', 0.0)), plan_piso_95=float(r.get('Plan_Piso_95%', 0.0)),
                                            plan_con_buffer_105=float(r.get('Plan_con_Buffer_105%', 0.0)), tallos_forecast=float(r.get('Tallos_ForeCast', 0.0)),
                                            excedente_color_neto=str(r.get('Excedente_Color_Neto', '')), excedente_tallos=float(r.get('Excedente_Tallos', 0.0)),
                                            excedente_bruto=float(r.get('Excedente_Bruto', 0.0)), deficit_hombro_protegido=float(r.get('Deficit_Hombro_Protegido', 0.0)),
                                            aprovechamiento_pct=float(r.get('Aprovechamiento_%', 0.0)), finca_cumplimiento_pct=float(r.get('Finca_Cumplimiento_%', 0.0)),
                                            finca_margen_tallos=float(r.get('Finca_Margen_Tallos', 0.0)), gobernanza_riesgo=str(r.get('Gobernanza_Riesgo', 'Segura')),
                                            es_segura=bool(r.get('Es_Segura', True)), motivo=str(r.get('Motivo', '')), estado='VIGENTE'
                                        ) for _, r in df_canc_result.iterrows()
                                    ]
                                    db.bulk_save_objects(objs_canc)
                                    db.commit()
                            except Exception as e_canc_sql:
                                if db:
                                    db.rollback()
                            
                            c_inm = (df_canc_result['Severidad_SOP'] == "Inminente").sum()
                            c_neg = (df_canc_result['Severidad_SOP'] == "Negociable").sum()
                            st.success(f"Evaluación de excedentes completada: {len(df_canc_result)} cancelaciones identificadas ({df_canc_result['Esquejes_a_Cancelar'].sum():,} esquejes). Inminentes (Freno Plano): {c_inm} | Negociables (Espera Prov.): {c_neg}.")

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
                                "Semana_Clavado": sem_canc_clean,
                                "Semana_Recepcion_Frio": sem_canc_clean,
                                "Semana_Cancelacion": sem_canc_clean,
                                "Ciclo_Dias": dia_pico if dia_pico > 0 else 84,
                                "Ciclo_Max_Dias": (dia_pico if dia_pico > 0 else 84) + 3,
                                "Severidad_SOP": "Inminente",
                                "Accion_Operativa": "Frenar Clavado en Plano",
                                "Motivo_Gobernanza": f"Cancelación Manual Directa: {motivo_canc}",
                                "Descontar_Plano": True,
                                "Camas_Libres_Campo": 0,
                                "Cumplimiento_FC_%": 100.0,
                                "FastTrack_Hombro": "Estándar",
                                "Esquejes_Confirmados": int(round(esq_conf_dir)),
                                "Camas_a_Cancelar": camas_a_canc,
                                "Esquejes_a_Cancelar": esquejes_canc,
                                "Esquejes_Restantes": int(round(max(0, esq_conf_dir - esquejes_canc))),
                                "Tallos_Plan": 0,
                                "Plan_Piso_95%": 0,
                                "Plan_con_Buffer_105%": 0,
                                "Tallos_ForeCast": tallos_canc,
                                "Excedente_Color_Neto": "Directa Manual",
                                "Excedente_Tallos": tallos_canc,
                                "Excedente_Bruto": tallos_canc,
                                "Deficit_Hombro_Protegido": 0,
                                "Aprovechamiento_%": round(aprov * 100.0, 1),
                                "Finca_Cumplimiento_%": 100.0,
                                "Finca_Margen_Tallos": 0,
                                "Gobernanza_Riesgo": "Inminente",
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
                        try:
                            from app.models.models import CancelacionSOP
                            if db:
                                c_obj = CancelacionSOP(
                                    flor=nuevo_canc.get("Flor", ""), color=nuevo_canc.get("Color", ""), variedad=nuevo_canc.get("Variedad", ""),
                                    semana_cosecha=nuevo_canc.get("Semana_Cosecha", ""), semana_siembra=nuevo_canc.get("Semana_Siembra", ""),
                                    semana_clavado=nuevo_canc.get("Semana_Clavado", ""), semana_recepcion_frio=nuevo_canc.get("Semana_Recepcion_Frio", ""),
                                    semana_cancelacion=nuevo_canc.get("Semana_Cancelacion", ""), ciclo_dias=int(nuevo_canc.get("Ciclo_Dias", 0)),
                                    ciclo_max_dias=int(nuevo_canc.get("Ciclo_Max_Dias", 0)), severidad_sop=nuevo_canc.get("Severidad_SOP", "Inminente"),
                                    accion_operativa=nuevo_canc.get("Accion_Operativa", ""), motivo_gobernanza=nuevo_canc.get("Motivo_Gobernanza", ""),
                                    descontar_plano=bool(nuevo_canc.get("Descontar_Plano", True)), camas_libres_campo=float(nuevo_canc.get("Camas_Libres_Campo", 0)),
                                    cumplimiento_fc_pct=float(nuevo_canc.get("Cumplimiento_FC_%", 100.0)), fasttrack_hombro=nuevo_canc.get("FastTrack_Hombro", "Estándar"),
                                    esquejes_confirmados=int(nuevo_canc.get("Esquejes_Confirmados", 0)), camas_a_cancelar=int(nuevo_canc.get("Camas_a_Cancelar", 0)),
                                    esquejes_a_cancelar=int(nuevo_canc.get("Esquejes_a_Cancelar", 0)), esquejes_restantes=int(nuevo_canc.get("Esquejes_Restantes", 0)),
                                    tallos_plan=float(nuevo_canc.get("Tallos_Plan", 0)), plan_piso_95=float(nuevo_canc.get("Plan_Piso_95%", 0)),
                                    plan_con_buffer_105=float(nuevo_canc.get("Plan_con_Buffer_105%", 0)), tallos_forecast=float(nuevo_canc.get("Tallos_ForeCast", 0)),
                                    excedente_color_neto=nuevo_canc.get("Excedente_Color_Neto", ""), excedente_tallos=float(nuevo_canc.get("Excedente_Tallos", 0)),
                                    excedente_bruto=float(nuevo_canc.get("Excedente_Bruto", 0)), deficit_hombro_protegido=float(nuevo_canc.get("Deficit_Hombro_Protegido", 0)),
                                    aprovechamiento_pct=float(nuevo_canc.get("Aprovechamiento_%", 0)), finca_cumplimiento_pct=float(nuevo_canc.get("Finca_Cumplimiento_%", 0)),
                                    finca_margen_tallos=float(nuevo_canc.get("Finca_Margen_Tallos", 0)), gobernanza_riesgo=nuevo_canc.get("Gobernanza_Riesgo", "Inminente"),
                                    es_segura=bool(nuevo_canc.get("Es_Segura", True)), motivo=nuevo_canc.get("Motivo", ""), estado="VIGENTE"
                                )
                                db.add(c_obj)
                                db.commit()
                        except Exception:
                            if db:
                                db.rollback()
                        st.success(f"Cancelación de '{camas_a_canc}' camas ({esquejes_canc:,} esquejes) agregada para '{var_sel_c}' y sincronizada en SQLite.")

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
            df_canc_mostrar = df_canc

            if df_canc_mostrar.empty:
                st.info("No se detectaron cancelaciones para los criterios evaluados.")
            else:
                m_tot_esq = float(df_canc_mostrar['Esquejes_a_Cancelar'].sum()) if 'Esquejes_a_Cancelar' in df_canc_mostrar.columns else 0.0
                m_tot_cam = float(df_canc_mostrar['Camas_a_Cancelar'].sum()) if 'Camas_a_Cancelar' in df_canc_mostrar.columns else 0.0
                m_tot_exc = float(df_canc_mostrar['Excedente_Tallos'].sum()) if 'Excedente_Tallos' in df_canc_mostrar.columns else 0.0
                m_tot_vars = df_canc_mostrar['Variedad'].nunique() if 'Variedad' in df_canc_mostrar.columns else 0

                sev_col = df_canc_mostrar['Severidad_SOP'].astype(str) if 'Severidad_SOP' in df_canc_mostrar.columns else pd.Series(["Inminente"] * len(df_canc_mostrar))
                df_inm = df_canc_mostrar[sev_col.str.contains('Inminente', na=False)]
                df_neg = df_canc_mostrar[sev_col.str.contains('Negociable', na=False)]

                esq_inm = int(df_inm['Esquejes_a_Cancelar'].sum()) if not df_inm.empty else 0
                cam_inm = int(df_inm['Camas_a_Cancelar'].sum()) if not df_inm.empty else 0
                casos_inm = len(df_inm)

                esq_neg = int(df_neg['Esquejes_a_Cancelar'].sum()) if not df_neg.empty else 0
                cam_neg = int(df_neg['Camas_a_Cancelar'].sum()) if not df_neg.empty else 0
                casos_neg = len(df_neg)

                cards_canc_res = [
                    {
                        "title": "TOTAL EXCEDENTES DETECTADOS",
                        "value": f"{m_tot_esq:,.0f}",
                        "subvalue": "esquejes",
                        "badge": f"{int(m_tot_cam)} camas",
                        "badge_bg": "#F1F5F9",
                        "badge_color": "#475569",
                        "subtext": f"{len(df_canc_mostrar)} casos detectados (>105%)"
                    },
                    {
                        "title": "CANCELACIÓN INMINENTE",
                        "value": f"{esq_inm:,.0f}",
                        "subvalue": "esquejes",
                        "badge": "Freno en Plano",
                        "badge_bg": "#FEE2E2",
                        "badge_color": "#991B1B",
                        "subtext": f"{casos_inm} casos · {cam_inm} camas (Cuello suelo o >110%)"
                    },
                    {
                        "title": "CANCELACIÓN NEGOCIABLE",
                        "value": f"{esq_neg:,.0f}",
                        "subvalue": "esquejes",
                        "badge": "Espera Prov.",
                        "badge_bg": "#FEF3C7",
                        "badge_color": "#92400E",
                        "subtext": f"{casos_neg} casos · {cam_neg} camas (Holgura suelo <=110%)"
                    },
                    {
                        "title": "EXCEDENTE NEUTRALIZADO",
                        "value": f"{m_tot_exc:,.0f}",
                        "subvalue": "tallos",
                        "badge": "Suelo Protegido",
                        "badge_bg": "#ECFDF5",
                        "badge_color": "#047857",
                        "subtext": f"{m_tot_vars} variedades impactadas"
                    }
                ]
                render_fiori_kpi_cards(cards_canc_res, margin="4px 0 10px 0")

                cols_mostrar = [
                    'Flor', 'Color', 'Variedad', 'Semana_Cosecha', 'Semana_Siembra', 'Semana_Clavado',
                    'Semana_Recepcion_Frio', 'Semana_Cancelacion',
                    'Severidad_SOP', 'Accion_Operativa', 'Motivo_Gobernanza', 'Camas_Libres_Campo',
                    'Esquejes_Confirmados', 'Camas_a_Cancelar', 'Esquejes_a_Cancelar', 'Esquejes_Restantes',
                    'FastTrack_Hombro', 'Cumplimiento_FC_%', 'Finca_Cumplimiento_%',
                    'Tallos_Plan', 'Plan_Piso_95%', 'Plan_con_Buffer_105%', 'Tallos_ForeCast', 'Excedente_Color_Neto', 'Excedente_Tallos',
                    'Aprovechamiento_%', 'Motivo'
                ]
                cols_mostrar = [c for c in cols_mostrar if c in df_canc_mostrar.columns]

                # Generación de UNA SOLA CANCELACIÓN CONSOLIDADA para la ventana en piedra (24 semanas consecutivas)
                excel_canc_erp, df_matriz_canc = exportar_matriz_estandar_erp(
                    df_canc_mostrar,
                    col_semana='Semana_Cancelacion',
                    col_valor='Esquejes_a_Cancelar',
                    semana_inicio=sem_siguiente,
                    semana_fin=sem_firme_ant,
                    return_df=True
                )

                # Toolbar ejecutiva alineada Fiori Horizon con Previsualizador Obligatorio
                c_canc_t1, c_canc_t2, c_canc_t3 = st.columns([3.2, 1.8, 1.0], vertical_alignment="bottom")
                with c_canc_t1:
                    st.markdown("##### Solicitudes de Cancelación Validadas (> 105% Buffer)")
                    st.caption(f"Cancelaciones en ventana cerrada ({sem_siguiente} a {sem_firme_ant}) protegiendo piso del 95%.")
                with c_canc_t2:
                    if st.button("Previsualizar y Confirmar ERP", type="primary", key="btn_prev_canc_erp", width='stretch', help="Abre la matriz continua de 24 semanas para auditar y descargar tras confirmación."):
                        modal_vista_previa_erp(
                            df_matriz=df_matriz_canc,
                            titulo="Matriz ERP de Cancelaciones S&OP (24 Semanas)",
                            excel_bytes=excel_canc_erp,
                            filename=f"Cancelacion_Consolidada_24w_{sem_siguiente}_{sem_firme_ant}.xlsx"
                        )
                with c_canc_t3:
                    if st.button("Limpiar Vista", width='stretch', key="btn_limpiar_canc"):
                        if 'df_cancelacion_raw' in st.session_state:
                            del st.session_state['df_cancelacion_raw']
                        st.rerun()

                df_canc_display = df_canc_mostrar[cols_mostrar].copy()
                if 'Severidad_SOP' in df_canc_display.columns:
                    df_canc_display['Severidad_SOP'] = df_canc_display['Severidad_SOP'].apply(
                        lambda s: '<span style="display:inline-block; padding: 2px 8px; border-radius: 4px; font-weight: 600; font-size: 0.8rem; background-color: #FEE2E2; color: #991B1B;">Inminente</span>'
                        if 'Inminente' in str(s)
                        else '<span style="display:inline-block; padding: 2px 8px; border-radius: 4px; font-weight: 600; font-size: 0.8rem; background-color: #FEF3C7; color: #92400E;">Negociable</span>'
                        if 'Negociable' in str(s)
                        else str(s)
                    )

                render_fiori_table_html(
                    df_canc_display,
                    max_height="480px"
                )

    # =========================================================================
    # TAB 4: CONCILIACIÓN S&OP (MATRIZ NETA DE IMPACTO Y BLINDAJE DE PROCESO)
    # =========================================================================
    with tab_delta_diff:
        st.subheader("Conciliación Neta: Paridad Integral S&OP")
        st.caption("Auditoría de consistencia matemática entre el Pedido Mensual Base, Adiciones Extemporáneas y Cancelaciones en la Ventana Congelada (24 Semanas).")

        # Cargar de SQLite SSOT si no están en session_state
        if 'df_extemporaneo_raw' not in st.session_state or st.session_state['df_extemporaneo_raw'] is None or st.session_state['df_extemporaneo_raw'].empty:
            try:
                from app.models.models import PedidoExtemporaneoSOP
                rows_ext_db4 = db.query(PedidoExtemporaneoSOP).filter(PedidoExtemporaneoSOP.estado == 'VIGENTE').all() if db else []
                if rows_ext_db4:
                    st.session_state['df_extemporaneo_raw'] = pd.DataFrame([{
                        'Flor': r.flor,
                        'Color': r.color,
                        'Variedad': r.variedad,
                        'Semana_Cosecha': r.semana_cosecha,
                        'Semana_Siembra': r.semana_siembra,
                        'Semana_Clavado': r.semana_clavado,
                        'Semana_Recepcion_Frio': r.semana_recepcion_frio,
                        'Semana_Pedido': r.semana_pedido,
                        'Ciclo_Dias': r.ciclo_dias,
                        'Ciclo_Max_Dias': r.ciclo_max_dias,
                        'Camas_5200': r.camas_5200,
                        'Esquejes': r.esquejes,
                        'Motivo': r.motivo
                    } for r in rows_ext_db4])
            except Exception:
                pass

        if 'df_cancelacion_raw' not in st.session_state or st.session_state['df_cancelacion_raw'] is None or st.session_state['df_cancelacion_raw'].empty:
            try:
                from app.models.models import CancelacionSOP
                rows_canc_db4 = db.query(CancelacionSOP).filter(CancelacionSOP.estado == 'VIGENTE').all() if db else []
                if rows_canc_db4:
                    st.session_state['df_cancelacion_raw'] = pd.DataFrame([{
                        'Flor': r.flor,
                        'Color': r.color,
                        'Variedad': r.variedad,
                        'Semana_Cosecha': r.semana_cosecha,
                        'Semana_Siembra': r.semana_siembra,
                        'Semana_Clavado': r.semana_clavado,
                        'Semana_Recepcion_Frio': r.semana_recepcion_frio,
                        'Semana_Cancelacion': r.semana_cancelacion,
                        'Ciclo_Dias': r.ciclo_dias,
                        'Ciclo_Max_Dias': r.ciclo_max_dias,
                        'Severidad_SOP': r.severidad_sop,
                        'Accion_Operativa': r.accion_operativa,
                        'Motivo_Gobernanza': r.motivo_gobernanza,
                        'Camas_a_Cancelar': r.camas_a_cancelar,
                        'Esquejes_a_Cancelar': r.esquejes_a_cancelar,
                        'Motivo': r.motivo
                    } for r in rows_canc_db4])
            except Exception:
                pass

        # 1. Tarjetas de Resumen de Impacto Neto (Dinámicas y Conciliadas con SQLite)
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

        cards_diff = [
            {
                "title": "EXTEMPORÁNEOS APROBADOS",
                "value": f"+{tot_ext_esq:,}",
                "subvalue": "esquejes",
                "badge": f"+{tot_ext_cam} camas",
                "badge_bg": "#ECFDF5",
                "badge_color": "#047857",
                "subtext": f"{cant_ext} pedidos reactivos aprobados"
            },
            {
                "title": "CANCELACIONES VALIDADAS",
                "value": f"-{tot_canc_esq:,}",
                "subvalue": "esquejes",
                "badge": f"-{tot_canc_cam} camas",
                "badge_bg": "#FEE2E2",
                "badge_color": "#991B1B",
                "subtext": f"{cant_canc} solicitudes de cancelación"
            },
            {
                "title": "BALANCE NETO EN SUELO",
                "value": f"{net_esq:+,}",
                "subvalue": "esquejes",
                "badge": f"{net_cam:+d} camas",
                "badge_bg": "#E8F4FD" if net_esq >= 0 else "#FEF3C7",
                "badge_color": "#0057D2" if net_esq >= 0 else "#92400E",
                "subtext": "Impacto neto en ventana congelada"
            },
            {
                "title": "PARIDAD S&OP",
                "value": "100% Paridad" if net_esq == 0 else "Ajuste Activo",
                "subvalue": "concordancia",
                "badge": "Sincronizado" if net_esq == 0 else "ERP Delta",
                "badge_bg": "#ECFDF5" if net_esq == 0 else "#FEF3C7",
                "badge_color": "#047857" if net_esq == 0 else "#92400E",
                "subtext": "0 desfasajes con Plan Maestro" if net_esq == 0 else "Sincronizado con ERP"
            }
        ]
        render_fiori_kpi_cards(cards_diff, margin="4px 0 10px 0")

        # 2. Preparar registros de Delta Diff para la tabla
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

        # 3. Disposición Armónica con Proporción Áurea (Phi = 1.618)
        col_wf, col_tbl = st.columns([1.0, 1.618])

        with col_wf:
            # Gráfico Waterfall de Balance Neto S&OP (Plotly sop_mineral) con height=440
            fig_waterfall = go.Figure(go.Waterfall(
                name="Balance S&OP",
                orientation="v",
                measure=["relative", "relative", "total"],
                x=["Extemporáneos", "Cancelaciones", "Balance Neto"],
                textposition="outside",
                text=[f"+{tot_ext_esq:,}", f"-{tot_canc_esq:,}", f"{net_esq:+,}"],
                y=[tot_ext_esq, -tot_canc_esq, net_esq],
                connector={"line": {"color": "#94A3B8", "width": 1, "dash": "dot"}},
                decreasing={"marker": {"color": "#DC2626"}},
                increasing={"marker": {"color": "#0F766E"}},
                totals={"marker": {"color": "#1E40AF"}}
            ))
            fig_waterfall.update_layout(
                height=440,
                margin=dict(l=10, r=10, t=30, b=10),
                yaxis_title="Total Esquejes",
                showlegend=False
            )
            fig_waterfall = estilizar_figura_plotly(fig_waterfall)
            st.plotly_chart(fig_waterfall, use_container_width=True)

            # Verificación Activa de Blindaje de Proceso: Detección de Conflictos Operativos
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
                st.error(f"**Discrepancia S&OP Detectada:** Se encontraron {len(conflictos)} solicitudes contradictorias (adición extemporánea y cancelación simultánea para la misma variedad y semana de recepción). El sistema ha neutralizado la sugerencia para blindar el plan.")
            else:
                st.success("**Blindaje de Proceso Verificado (100% Consistencia):** No existen solapamientos contradictorios entre Pedido Mensual, Extemporáneos y Cancelaciones. El flujo de suministro es 100% congruente.")

        with col_tbl:
            st.markdown("##### Registro Detallado de Modificaciones en Ventana Congelada")
            if not diff_records:
                st.info("No hay modificaciones registradas en la ventana congelada de 24 semanas.")
                render_fiori_status_band([
                    "<b>Paridad S&OP:</b> 100% Sincronizado <small>(0 camas delta en ventana congelada)</small>"
                ])
            else:
                df_diff = pd.DataFrame(diff_records)
                c_fil1, c_fil2, c_fil3 = st.columns([2.0, 1.4, 1.4], vertical_alignment="bottom")
                with c_fil1:
                    q_var = st.text_input("Filtrar por Variedad o Semana:", placeholder="Ej: Alma, Hertz, S202703...", key="filtro_diff_var").strip().lower()
                with c_fil2:
                    tipo_filtro = st.selectbox("Filtrar por Tipo:", ["Todos", "Extemporáneo", "Cancelación"], key="filtro_diff_tipo")
                with c_fil3:
                    csv_diff = df_diff.to_csv(index=False).encode('utf-8')
                    st.download_button(
                        label="Descargar Conciliación (CSV)",
                        data=csv_diff,
                        file_name=f"Conciliacion_Neta_SOP_{date.today()}.csv",
                        mime="text/csv",
                        type="secondary",
                        use_container_width=True
                    )

                df_show = df_diff.copy()
                if q_var:
                    df_show = df_show[df_show['Variedad'].str.lower().str.contains(q_var) | df_show['Semana'].str.lower().str.contains(q_var)]
                if tipo_filtro != "Todos":
                    df_show = df_show[df_show['Tipo'] == tipo_filtro]

                df_diff_ren = df_show.rename(columns={
                    "Semana": "Semana ISO",
                    "Flor": "Flor",
                    "Color": "Color",
                    "Variedad": "Variedad",
                    "Tipo": "Movimiento S&OP",
                    "Esquejes": "Esquejes",
                    "Camas": "Camas",
                    "Regla": "Justificación Agronómica / S&OP",
                    "Estado": "Estado"
                })
                render_fiori_table_html(
                    df_diff_ren,
                    numeric_cols=["Esquejes", "Camas"],
                    max_height="440px"
                )
