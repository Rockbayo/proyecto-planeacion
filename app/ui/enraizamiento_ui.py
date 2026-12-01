import logging
import streamlit as st
import pandas as pd
import io
from datetime import date

logger = logging.getLogger(__name__)

from app.services.enraizamiento_service import (
    SEMANAS_ENRAIZAMIENTO,
    obtener_catalogo_variedades_enraizamiento,
    normalizar_ejecucion_real_df,
    obtener_semanas_enraizamiento_disponibles,
    generar_plano_enraizamiento_semanal,
    generar_pdf_plano_enraizamiento,
    cargar_inventario_recepcion,
    guardar_inventario_recepcion,
    precargar_inventario_desde_plano,
    ejecutar_compensacion_inventario,
    aprobar_ejecucion_y_descontar_inventario,
    cargar_ejecucion_real,
    guardar_ejecucion_real,
    precargar_ejecucion_desde_plano,
    procesar_carga_masiva_ejecucion,
    calcular_estado_disponibilidad,
    cargar_historico_enraizamiento,
    guardar_correccion_historica,
    sumar_semanas_iso,
)
from app.services.siembra_service import (
    generar_plano_siembra_semanal,
    generar_pdf_plano_siembra,
)
import plotly.graph_objects as go
import base64
from app.ui.styles import render_fiori_table_html, render_fiori_status_band, estilizar_figura_plotly, render_fiori_kpi_cards

@st.dialog("Vista Previa del Documento PDF", width="large")
def modal_preview_pdf_plano(pdf_bytes: bytes, titulo: str, filename: str):
    st.markdown("""
        <style>
        div[data-testid="stDialog"] div[role="dialog"] {
            width: 95vw !important;
            max-width: 96vw !important;
        }
        </style>
    """, unsafe_allow_html=True)
    st.markdown(f"##### {titulo}")
    st.caption("Visualiza el documento oficial en orientación horizontal para verificar asignaciones antes de descargar o imprimir.")

    b64_pdf = base64.b64encode(pdf_bytes).decode('utf-8')
    pdf_iframe = f'<iframe src="data:application/pdf;base64,{b64_pdf}#view=FitH" width="100%" height="680px" style="border: 1px solid #CBD5E1; border-radius: 8px;"></iframe>'
    st.markdown(pdf_iframe, unsafe_allow_html=True)

    st.markdown("<div style='margin-top: 10px; border-top: 1px solid #E2E8F0; padding-top: 10px;'></div>", unsafe_allow_html=True)
    c_d1, c_d2, c_d3 = st.columns([2.0, 1.3, 0.7], vertical_alignment="center")
    with c_d1:
        st.caption("**Impresión Directa:** Usa el icono de impresora en el visor superior o presiona `Ctrl + P` para enviar a la mesa sin guardar en disco.")
    with c_d2:
        if st.download_button(
            label="Confirmar y Descargar PDF",
            data=pdf_bytes,
            file_name=filename,
            mime="application/pdf",
            type="primary",
            use_container_width=True
        ):
            st.toast("Documento PDF descargado exitosamente.")
            st.rerun()
    with c_d3:
        if st.button("Cerrar", key="btn_cerrar_modal_pdf", use_container_width=True):
            st.rerun()

def render_enraizamiento_module(db):
    # Cargar catálogo de variedades para mapeos y listas desplegables
    lista_nombres_db, mapa_variedad_db = obtener_catalogo_variedades_enraizamiento(db=db)

    # 1. Semanas disponibles en el Pedido Aprobado
    modo_plan = "aprobado"
    factor_expansion = 1.0
    correr_variedades = True

    semanas_disp = obtener_semanas_enraizamiento_disponibles(
        modo_plan=modo_plan,
        factor_expansion=factor_expansion,
        correr_variedades=correr_variedades,
        db=db
    )

    if not semanas_disp:
        st.warning("No se encontraron órdenes de siembra en la base de datos de pedidos consolidados.")
        return

    # Resolución atemporal y dinámica de la semana por defecto
    hoy = date.today()
    sem_actual_iso = f"{hoy.isocalendar().year}{hoy.isocalendar().week:02d}"
    default_idx = 0
    for idx, s in enumerate(semanas_disp):
        s_enr = str(s.get("Semana_Enraizamiento", "")).replace("S", "").replace("s", "").strip()
        if s_enr >= sem_actual_iso:
            default_idx = idx
            break

    default_idx_siembra = 0
    for idx, s in enumerate(semanas_disp):
        s_siem = str(s.get("Semana_Siembra", "")).replace("S", "").replace("s", "").strip()
        if s_siem >= sem_actual_iso:
            default_idx_siembra = idx
            break

    # Selector de Semana y Parámetros Operativos (Fiori Horizon Minimalista y Alineado)
    base_capacidad = "std_5200"

    tab_activa = st.session_state.get("tabs_modulo_enraizamiento", "1. Recepción e Inventario")
    es_tab_siembra = (tab_activa == "4. Trasplante a Campo (W+3)")

    if es_tab_siembra:
        if "idx_siembra_activa" not in st.session_state:
            st.session_state["idx_siembra_activa"] = default_idx_siembra
        cur_idx = min(max(0, st.session_state["idx_siembra_activa"]), len(semanas_disp) - 1)
        lbl_selector = "Semana de siembra a programar (Campo):"
        help_selector = "Semana operativa de trasplante a camas en campo definitivo (W+3 respecto a enraizamiento)."
        widget_key = "sel_semana_siembra_campo"
        def format_semana(opt):
            if not opt:
                return ""
            return f"{opt.get('Semana_Siembra_Label', '')} — {opt.get('Temporada', 'Regular')}"
    else:
        if "idx_semana_activa" not in st.session_state:
            st.session_state["idx_semana_activa"] = default_idx
        cur_idx = min(max(0, st.session_state["idx_semana_activa"]), len(semanas_disp) - 1)
        lbl_selector = "Semana de enraizamiento a programar:"
        help_selector = "Semana canónica de clavado en banco de propagación bajo nebulización."
        widget_key = "sel_semana_enraizamiento"
        def format_semana(opt):
            if not opt:
                return ""
            return f"{opt.get('Semana_Enraizamiento_Label', '')} — {opt.get('Temporada', 'Regular')}"

    col_sem, col_info = st.columns([1.35, 2.65], vertical_alignment="top")
    with col_sem:
        semana_sel = st.selectbox(
            lbl_selector,
            options=semanas_disp,
            index=cur_idx,
            format_func=format_semana,
            help=help_selector,
            key=widget_key
        )
        if semana_sel in semanas_disp:
            if es_tab_siembra:
                st.session_state["idx_siembra_activa"] = semanas_disp.index(semana_sel)
            else:
                st.session_state["idx_semana_activa"] = semanas_disp.index(semana_sel)
    with col_info:
        if semana_sel:
            sem_enr_lbl = semana_sel['Semana_Enraizamiento_Label']
            sem_siem_lbl = semana_sel['Semana_Siembra_Label']
            sem_cos_lbl = semana_sel.get('Semana_Cosecha_Label', '')
            
            if es_tab_siembra:
                ruta_span = f'<span><b>Ruta:</b> Siembra <b>{sem_siem_lbl}</b> (Enraizamiento {sem_enr_lbl}) &rarr; Cosecha {sem_cos_lbl}</span>'
            else:
                ruta_span = f'<span><b>Ruta:</b> {sem_enr_lbl} &rarr; Siembra {sem_siem_lbl} &rarr; Cosecha {sem_cos_lbl}</span>'

            info_html = (
                f'<div style="display: flex; flex-direction: column;">'
                f'<div style="font-size: 14px; font-weight: 500; color: #131E29; line-height: 1.5; min-height: 24px; margin-bottom: 4px; display: flex; align-items: center;">'
                f'Ruta Biológica y Estándar Técnico:'
                f'</div>'
                f'<div style="height: 40px; display: flex; align-items: center; justify-content: space-between; background-color: #FFFFFF; border: 1px solid #CBD5E1; border-radius: 8px; padding: 0 14px; font-size: 0.81rem; color: #334155; box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04); box-sizing: border-box; overflow: hidden; white-space: nowrap;">'
                f'{ruta_span}'
                f'<span style="color: #CBD5E1; margin: 0 8px;">|</span>'
                f'<span><b>Estándar Fijo:</b> 5,200 esq/cama (46 band. 112)</span>'
                f'</div>'
                f'</div>'
            )
            st.markdown(info_html, unsafe_allow_html=True)

    # Parámetros operativos de cuadrilla (inicialización reactiva unificada desde config_provider)
    from app.core.config_provider import get_config
    cfg = get_config()
    rends = cfg.get_rendimientos_cuadrilla()

    if "cuadrilla_rend_fijo" not in st.session_state:
        st.session_state["cuadrilla_rend_fijo"] = int(rends["normal"])
    if "cuadrilla_rend_refuerzo" not in st.session_state:
        st.session_state["cuadrilla_rend_refuerzo"] = int(rends["refuerzo"])
    if "cuadrilla_rend_aprendizaje" not in st.session_state:
        st.session_state["cuadrilla_rend_aprendizaje"] = int(rends["aprendizaje"])
    if "cuadrilla_num_fijos" not in st.session_state:
        st.session_state["cuadrilla_num_fijos"] = 4
    if "cuadrilla_num_refuerzo" not in st.session_state:
        st.session_state["cuadrilla_num_refuerzo"] = 0
    if "cuadrilla_num_aprendizaje" not in st.session_state:
        st.session_state["cuadrilla_num_aprendizaje"] = 0

    config_cuadrilla = {
        "operarios_fijos": st.session_state["cuadrilla_num_fijos"],
        "operarios_refuerzo": st.session_state["cuadrilla_num_refuerzo"],
        "operarios_aprendizaje": st.session_state["cuadrilla_num_aprendizaje"],
        "rendimiento_fijo": st.session_state["cuadrilla_rend_fijo"],
        "rendimiento_refuerzo": st.session_state["cuadrilla_rend_refuerzo"],
        "rendimiento_aprendizaje": st.session_state["cuadrilla_rend_aprendizaje"]
    }

    cod_sem = semana_sel['Semana_Enraizamiento'] if semana_sel else "202643"

    # Verificar si existe inventario compensado
    df_inv_guardado = cargar_inventario_recepcion(cod_sem)

    # Generar Plano Operativo
    res_plano = generar_plano_enraizamiento_semanal(
        db=db,
        semana_enraizamiento=cod_sem,
        config_cuadrilla=config_cuadrilla,
        modo_plan=modo_plan,
        factor_expansion=factor_expansion,
        correr_variedades=correr_variedades,
        base_capacidad=base_capacidad,
        df_inventario_ajustado=df_inv_guardado
    )

    kpis = res_plano.get('kpis', {})
    mano_obra = res_plano.get('resumen_mano_obra', {})
    df_detallado = res_plano.get('df_plano_detallado', pd.DataFrame())
    df_res_dia = res_plano.get('df_resumen_diario', pd.DataFrame())

    tot_esq = kpis.get('total_esquejes', 0)
    tot_ban = kpis.get('total_bandejas', 0)
    tot_cam = kpis.get('total_camas', 0)
    tot_op_fijos = mano_obra.get('total_operarios_fijos', 4)

    # Métricas de Inventario de la Semana para visual rápida inmediata
    session_key_inv = f"df_inv_recepcion_{cod_sem}"
    df_inv_kpi = st.session_state.get(session_key_inv)
    if df_inv_kpi is None or df_inv_kpi.empty:
        df_inv_kpi = df_inv_guardado if (df_inv_guardado is not None and not df_inv_guardado.empty) else precargar_inventario_desde_plano(res_plano)

    tot_inv_req = int(pd.to_numeric(df_inv_kpi['Esquejes_Requeridos'], errors='coerce').fillna(0).sum()) if (df_inv_kpi is not None and not df_inv_kpi.empty and 'Esquejes_Requeridos' in df_inv_kpi.columns) else tot_esq
    tot_inv_cf = int(pd.to_numeric(df_inv_kpi['Stock_Cuarto_Frio'], errors='coerce').fillna(0).sum()) if (df_inv_kpi is not None and not df_inv_kpi.empty and 'Stock_Cuarto_Frio' in df_inv_kpi.columns) else 0
    tot_inv_rec = int(pd.to_numeric(df_inv_kpi['Esquejes_Recepcion'], errors='coerce').fillna(0).sum()) if (df_inv_kpi is not None and not df_inv_kpi.empty and 'Esquejes_Recepcion' in df_inv_kpi.columns) else 0
    tot_inv_bajas = int(pd.to_numeric(df_inv_kpi['Bajas_Descartes'], errors='coerce').fillna(0).sum()) if (df_inv_kpi is not None and not df_inv_kpi.empty and 'Bajas_Descartes' in df_inv_kpi.columns) else 0
    tot_inv_disp = int(pd.to_numeric(df_inv_kpi['Total_Disponible'], errors='coerce').fillna(0).sum()) if (df_inv_kpi is not None and not df_inv_kpi.empty and 'Total_Disponible' in df_inv_kpi.columns) else (tot_inv_cf + tot_inv_rec - tot_inv_bajas)
    
    base_req = tot_inv_req if tot_inv_req > 0 else tot_esq
    tot_inv_saldo = tot_inv_disp - base_req
    cob_inv_pct = round((tot_inv_disp / base_req * 100.0), 1) if base_req > 0 else 100.0

    # =========================================================================
    # FLUJO OPERATIVO GUIADO EN 5 PASOS
    # =========================================================================
    tab_inventario, tab_plano, tab_ejecutado, tab_siembra_campo, tab_historico = st.tabs([
        "1. Recepción e Inventario",
        "2. Plano Operativo Semanal",
        "3. Registro de Ejecutado Real",
        "4. Trasplante a Campo (W+3)",
        "5. Histórico y Trazabilidad"
    ], key="tabs_modulo_enraizamiento", on_change="rerun")

    # -------------------------------------------------------------------------
    # PASO 1: CONTROL DE RECEPCIÓN E INVENTARIO (LUNES AM)
    # -------------------------------------------------------------------------
    with tab_inventario:
        saldo_badge_bg = "#ECFDF5" if tot_inv_saldo >= 0 else "#FEF2F2"
        saldo_badge_col = "#047857" if tot_inv_saldo >= 0 else "#B91C1C"
        saldo_badge_txt = "En Balance" if tot_inv_saldo == 0 else ("Superávit" if tot_inv_saldo > 0 else "Faltante")
        saldo_val_str = f"{tot_inv_saldo:+,.0f}".replace("+", "+ ") if tot_inv_saldo >= 0 else f"{tot_inv_saldo:,.0f}"

        render_fiori_kpi_cards([
            {
                "title": "PROGRAMADO (PLANO)",
                "value": f"{base_req:,d}",
                "subvalue": "esq.",
                "badge": f"{tot_ban:,d} band.",
                "badge_bg": "#F1F5F9",
                "badge_color": "#475569",
                "subtext": f"{tot_cam:.1f} camas estándar (5,200)"
            },
            {
                "title": "CUARTO FRÍO",
                "value": f"{tot_inv_cf:,d}",
                "subvalue": "esq.",
                "badge": "Stock Previo",
                "badge_bg": "#EFF6FF",
                "badge_color": "#1D4ED8",
                "subtext": "Existencias en frío"
            },
            {
                "title": "RECEPCIÓN LUNES",
                "value": f"{tot_inv_rec:,d}",
                "subvalue": "esq.",
                "badge": "Despacho MVA",
                "badge_bg": "#EFF6FF",
                "badge_color": "#1D4ED8",
                "subtext": "Material recibido de propagación"
            },
            {
                "title": "SALDO DISPONIBLE",
                "value": saldo_val_str,
                "subvalue": "esq.",
                "badge": saldo_badge_txt,
                "badge_bg": saldo_badge_bg,
                "badge_color": saldo_badge_col,
                "subtext": f"Cobertura: {cob_inv_pct:.1f}% del plano"
            }
        ], margin="4px 0 10px 0")

        col_inv_txt, col_inv_tgl = st.columns([1.618, 1.0], vertical_alignment="center")
        with col_inv_txt:
            st.caption("**Control de Recepción:** Registra existencias en frío, material recibido y bajas sanitarias.")
        with col_inv_tgl:
            if st.session_state.pop(f"force_close_edit_{cod_sem}", False):
                st.session_state[f"toggle_edit_inv_{cod_sem}"] = False
            modo_edicion_inv = st.toggle("Habilitar Modo Edición / Registro", value=False, key=f"toggle_edit_inv_{cod_sem}")

        session_key_inv = f"df_inv_recepcion_{cod_sem}"
        if session_key_inv not in st.session_state:
            df_g = cargar_inventario_recepcion(cod_sem)
            if df_g is not None and not df_g.empty:
                st.session_state[session_key_inv] = df_g
            else:
                st.session_state[session_key_inv] = precargar_inventario_desde_plano(res_plano)

        df_inv = st.session_state[session_key_inv].copy().reset_index(drop=True)

        # Sanitizar columnas numéricas
        for col_req in ['Stock_Cuarto_Frio', 'Esquejes_Recepcion', 'Bajas_Descartes']:
            if col_req not in df_inv.columns:
                df_inv[col_req] = 0
            df_inv[col_req] = pd.to_numeric(df_inv[col_req], errors='coerce').fillna(0).astype(int)

        if 'Esquejes_Requeridos' not in df_inv.columns:
            df_inv['Esquejes_Requeridos'] = 0
        df_inv['Esquejes_Requeridos'] = pd.to_numeric(df_inv['Esquejes_Requeridos'], errors='coerce').fillna(0).astype(int)

        if 'Total_Disponible' not in df_inv.columns:
            df_inv['Total_Disponible'] = df_inv['Stock_Cuarto_Frio'] + df_inv['Esquejes_Recepcion'] - df_inv['Bajas_Descartes']
        if 'Diferencia_Saldo' not in df_inv.columns:
            df_inv['Diferencia_Saldo'] = df_inv['Total_Disponible'] - df_inv['Esquejes_Requeridos']

        cols_inv_show = [
            'Flor', 'Color', 'Variedad', 'Esquejes_Requeridos',
            'Stock_Cuarto_Frio', 'Esquejes_Recepcion', 'Bajas_Descartes',
            'Total_Disponible', 'Diferencia_Saldo', 'Compensacion_Volumen',
            'Reprogramado_Siguiente_Semana', 'Estado_Disponibilidad'
        ]
        cols_inv_avail = [c for c in cols_inv_show if c in df_inv.columns]

        # MODO PROTEGIDO (TABLA FIORI HORIZON ELEGANTE)
        if not modo_edicion_inv:
            if f"msg_save_inv_{cod_sem}" in st.session_state:
                st.success(st.session_state.pop(f"msg_save_inv_{cod_sem}"))

            if 'Compensacion_Volumen' in df_inv.columns:
                tot_comp_vol = int(df_inv['Compensacion_Volumen'].abs().sum() // 2)
                if tot_comp_vol > 0:
                    st.info(f"**Compensación Automática Activa:** El sistema verificó diferencias en recepción y ajustó automáticamente **{tot_comp_vol:,d} esquejes** en módulos de camas completas (5,200) respetando Flor y Color.")
            
            df_inv_ren = df_inv[cols_inv_avail].rename(columns={
                'Flor': 'Flor',
                'Color': 'Color',
                'Variedad': 'Variedad',
                'Esquejes_Requeridos': 'Prog. Plano',
                'Stock_Cuarto_Frio': 'Stock Frío',
                'Esquejes_Recepcion': 'Recibido',
                'Bajas_Descartes': 'Bajas',
                'Total_Disponible': 'Total Disp.',
                'Diferencia_Saldo': 'Diferencia',
                'Compensacion_Volumen': 'Compens.',
                'Reprogramado_Siguiente_Semana': 'Reprog. +1W',
                'Estado_Disponibilidad': 'Estado'
            })

            excel_inv_bytes = io.BytesIO()
            with pd.ExcelWriter(excel_inv_bytes, engine='openpyxl') as wr:
                df_inv.to_excel(wr, index=False, sheet_name='Inventario_Recepcion')

            c_t1, c_b1 = st.columns([2.618, 1.0], vertical_alignment="bottom")
            with c_t1:
                st.markdown("##### Control de Recepción y Cuarto Frío")
            with c_b1:
                st.download_button(
                    label="Exportar Excel",
                    data=excel_inv_bytes.getvalue(),
                    file_name=f"Inventario_Recepcion_{cod_sem}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    width="stretch"
                )

            render_fiori_table_html(df_inv_ren, max_height="540px")

        # MODO EDICIÓN / CAPTURA ACTIVA (ST.DATA_EDITOR)
        else:
            st.caption("**Modo Edición Activo:** Modifica directamente el Stock en Cuarto Frío, Recepción y Bajas. Al terminar, pulsa **Guardar Recepción**.")

            # Barra de herramientas superior
            c_inv_top1, c_inv_top2 = st.columns([1.0, 1.618])
            with c_inv_top1:
                btn_reset_inv = st.button("Recargar Valores del Plano", key="btn_reset_inv", width="stretch", help="Restaura la planilla teórica del plano semanal.")

            nombres_existentes_inv = set(df_inv['Variedad'].dropna().astype(str).str.strip())
            lista_opciones_inv = sorted(list(set(lista_nombres_db) | {n for n in nombres_existentes_inv if n}))

            cols_orden_editor_inv = [
                "Flor", "Color", "Variedad", "Esquejes_Requeridos",
                "Stock_Cuarto_Frio", "Esquejes_Recepcion", "Bajas_Descartes",
                "Total_Disponible", "Diferencia_Saldo", "Compensacion_Volumen",
                "Reprogramado_Siguiente_Semana", "Estado_Disponibilidad", "Observaciones"
            ]
            cols_orden_editor_inv = [c for c in cols_orden_editor_inv if c in df_inv.columns]

            # Formulario por lote: Permite ingresar todos los datos fluidamente sin recargas intermedias
            with st.form(key=f"form_inv_{cod_sem}", clear_on_submit=False):
                df_inv_editado = st.data_editor(
                    df_inv,
                    key=f"editor_inv_{cod_sem}",
                    column_order=cols_orden_editor_inv,
                    num_rows="fixed",
                    width="stretch",
                    height=580,
                    hide_index=True,
                    column_config={
                        "Flor": st.column_config.TextColumn("Flor", disabled=True),
                        "Color": st.column_config.TextColumn("Color", disabled=True),
                        "Variedad": st.column_config.TextColumn("Variedad", disabled=True),
                        "Esquejes_Requeridos": st.column_config.NumberColumn("Programado (Plano)", disabled=True, format="%d"),
                        "Stock_Cuarto_Frio": st.column_config.NumberColumn("Stock Cuarto Frío", min_value=0, step=100, format="%d", help="Existencias en cuarto frío"),
                        "Esquejes_Recepcion": st.column_config.NumberColumn("Recepción Lunes", min_value=0, step=100, format="%d", help="Material recibido de propagación"),
                        "Bajas_Descartes": st.column_config.NumberColumn("Pérdidas / Bajas", min_value=0, step=50, format="%d", help="Mermas sanitarias o daño en transporte"),
                        "Total_Disponible": st.column_config.NumberColumn("Total Disponible", disabled=True, format="%d"),
                        "Diferencia_Saldo": st.column_config.NumberColumn("Diferencia (+/-)", disabled=True, format="%+d"),
                        "Compensacion_Volumen": st.column_config.NumberColumn("Compensación", disabled=True, format="%+d"),
                        "Reprogramado_Siguiente_Semana": st.column_config.NumberColumn("Reprog. (+1w)", disabled=True, format="%d"),
                        "Estado_Disponibilidad": st.column_config.TextColumn("Estado", disabled=True),
                        "Observaciones": st.column_config.TextColumn("Observaciones")
                    }
                )

                st.caption("*Ingresa las cantidades recibidas, existencias o bajas. Al guardar, el sistema verificará automáticamente las diferencias y aplicará la compensación en camas completas (5,200 esq.):*")
                btn_guardar_inv = st.form_submit_button("Guardar Recepción e Inventario (Compensación Automática)", type="primary", width="stretch")

            if btn_reset_inv:
                st.session_state[session_key_inv] = precargar_inventario_desde_plano(res_plano)
                st.session_state.pop(f"editor_inv_{cod_sem}", None)
                st.rerun()

            if btn_guardar_inv:
                if df_inv_editado is not None and not df_inv_editado.empty:
                    df_to_save = df_inv_editado.copy()
                    df_to_save['Stock_Cuarto_Frio'] = pd.to_numeric(df_to_save['Stock_Cuarto_Frio'], errors='coerce').fillna(0).astype(int)
                    df_to_save['Esquejes_Recepcion'] = pd.to_numeric(df_to_save['Esquejes_Recepcion'], errors='coerce').fillna(0).astype(int)
                    df_to_save['Bajas_Descartes'] = pd.to_numeric(df_to_save['Bajas_Descartes'], errors='coerce').fillna(0).astype(int)
                    df_to_save['Esquejes_Requeridos'] = pd.to_numeric(df_to_save['Esquejes_Requeridos'], errors='coerce').fillna(0).astype(int)
                    df_to_save['Total_Disponible'] = df_to_save['Stock_Cuarto_Frio'] + df_to_save['Esquejes_Recepcion'] - df_to_save['Bajas_Descartes']
                    df_to_save['Diferencia_Saldo'] = df_to_save['Total_Disponible'] - df_to_save['Esquejes_Requeridos']

                    for idx_row in df_to_save.index:
                        var_name = str(df_to_save.loc[idx_row, 'Variedad']).strip().lower()
                        if var_name in mapa_variedad_db:
                            df_to_save.loc[idx_row, 'Flor'] = mapa_variedad_db[var_name][0]
                            df_to_save.loc[idx_row, 'Color'] = mapa_variedad_db[var_name][1]
                        df_to_save.loc[idx_row, 'Estado_Disponibilidad'] = calcular_estado_disponibilidad(df_to_save.loc[idx_row])

                    # Verificación autónoma de la necesidad y compensación inteligente sin botones manuales
                    hay_diferencias = (df_to_save['Diferencia_Saldo'] != 0).any()
                    if hay_diferencias:
                        df_final, advs = ejecutar_compensacion_inventario(
                            df_to_save,
                            absorber_excedentes_a_campo=True,
                            db=db
                        )
                        fue_compensado = True
                    else:
                        df_final = df_to_save
                        fue_compensado = False

                    st.session_state[session_key_inv] = df_final
                    exito_save = guardar_inventario_recepcion(df_final, semana_enraizamiento=cod_sem, db=db)
                    if exito_save:
                        st.session_state[f"force_close_edit_{cod_sem}"] = True
                        st.session_state.pop(f"editor_inv_{cod_sem}", None)
                        if fue_compensado:
                            st.session_state[f"msg_save_inv_{cod_sem}"] = f"Recepción e inventario guardados para la semana {cod_sem}. El sistema verificó la necesidad y compensó automáticamente en módulos de camas completas (5,200 esq.)."
                        else:
                            st.session_state[f"msg_save_inv_{cod_sem}"] = f"Recepción e inventario guardados exitosamente para la semana {cod_sem}."
                        st.toast("Inventario y recepción guardados exitosamente.")
                        st.rerun()
                    else:
                        st.error("Error al guardar inventario de recepción en la base de datos.")


    # -------------------------------------------------------------------------
    # PASO 2: PLANO OPERATIVO SEMANAL
    # -------------------------------------------------------------------------
    with tab_plano:
        render_fiori_kpi_cards([
            {
                "title": "PROGRAMA SEMANAL",
                "value": f"{base_req:,d}",
                "subvalue": "esq.",
                "badge": "Plano Oficial",
                "badge_bg": "#F1F5F9",
                "badge_color": "#475569",
                "subtext": f"{len(df_detallado)} lotes de variedad"
            },
            {
                "title": "BANDEJAS (112)",
                "value": f"{tot_ban:,d}",
                "subvalue": "band.",
                "badge": "112 alv/band",
                "badge_bg": "#EFF6FF",
                "badge_color": "#1D4ED8",
                "subtext": "Bandejas requeridas"
            },
            {
                "title": "CAMAS CAMPO",
                "value": f"{int(round(tot_cam)):,d}",
                "subvalue": "camas",
                "badge": "Std 5,200",
                "badge_bg": "#ECFDF5",
                "badge_color": "#047857",
                "subtext": "Superficie en W+3"
            },
            {
                "title": "CAPACIDAD Y CUADRILLA",
                "value": f"{tot_op_fijos}",
                "subvalue": "operarios",
                "badge": f"{kpis.get('horas_requeridas', 0):.1f}h req",
                "badge_bg": "#FEF3C7" if kpis.get('horas_requeridas', 0) > kpis.get('horas_disponibles', 0) else "#ECFDF5",
                "badge_color": "#92400E" if kpis.get('horas_requeridas', 0) > kpis.get('horas_disponibles', 0) else "#047857",
                "subtext": f"Jornada: {kpis.get('horas_disponibles', 0):.1f}h disp"
            }
        ], margin="4px 0 10px 0")

        # Alerta del Motor Autónomo S&OP de Nivelación de Cosechas
        n_adelantados = kpis.get('lotes_adelantados_sop', 0)
        n_pospuestos = kpis.get('lotes_pospuestos_sop', 0)
        tallos_resc = kpis.get('tallos_rescatados_deficit', 0)
        tallos_desc = kpis.get('tallos_descongestionados', 0)
        n_sobrecupo = kpis.get('lotes_sobrecupo_plan', 0)
        n_deficit = kpis.get('lotes_deficit_plan', 0)
        tot_esq_plan = kpis.get('total_esquejes_plan', base_req)
        cump_plan_global = round((kpis.get('tallos_esperados', 0) / kpis.get('tallos_plan_meta', 1)) * 100, 1) if kpis.get('tallos_plan_meta', 0) > 0 else 100.0

        partes_msg = []
        if n_adelantados > 0:
            partes_msg.append(
                f"**{n_adelantados} decisiones de adelanto (Fast-Track)** rescatando **{tallos_resc:,d} tallos** para cubrir déficits en cosecha previa"
            )
        if n_pospuestos > 0:
            partes_msg.append(
                f"**{n_pospuestos} decisiones de desplazamiento de siembra (+1 sem buffer)** descongestionando **{tallos_desc:,d} tallos** de sobrecupo"
            )

        if partes_msg:
            df_adel = df_detallado[df_detallado['Decision_SOP'].astype(str).str.contains('Fast-Track|Adelantado')] if (not df_detallado.empty and 'Decision_SOP' in df_detallado.columns) else pd.DataFrame()
            vars_adel = df_adel['Variedad'].tolist() if not df_adel.empty else []
            vars_txt = f" en variedades: {', '.join(vars_adel[:4])}{' y más' if len(vars_adel) > 4 else ''}" if vars_adel else ""
            
            st.success(
                f"**Motor Autónomo S&OP Activo:** Para nivelar cosechas, el sistema ejecutó automáticamente {' y '.join(partes_msg)}{vars_txt}."
            )
        elif n_sobrecupo > 0 or n_deficit > 0:
            st.info(
                f"**Doble Verificación S&OP (Pedido vs Plan Comercial):** "
                f"Pedido: **{base_req:,d} esq** vs Meta Plan: **{tot_esq_plan:,d} esq** ({cump_plan_global}% global). "
                f"Se detectaron **{n_sobrecupo} lotes con sobrecupo (>115%)** y **{n_deficit} lotes bajo plan**."
            )

        vista_plano = st.radio(
            "Vista del Plano Operativo:",
            options=["Plano Detallado", "Doble Verificación S&OP", "Jornada y Cuadrilla"],
            index=0,
            horizontal=True,
            key=f"rad_vista_plano_{cod_sem}"
        )

        if kpis.get("lotes_freno_inminente", 0) > 0:
            st.warning(
                f"**Gobernanza S&OP Aplicada en Plano:** Se ejecutó Freno de Mano Operativo sobre **{kpis['lotes_freno_inminente']} lotes** "
                f"(-{kpis.get('esquejes_cancelados_inminente', 0):,} esquejes descontados del clavado semanal) para prevenir saturación de suelo o sobrecupos críticos (>110% del plan)."
            )

        if vista_plano == "Plano Detallado":
            # Barra de Herramientas y Filtros en 1 sola fila nivelada con Previsualizador Obligatorio
            c_prev1, c_btn2, c_f1, c_f2 = st.columns([1.5, 1.1, 1.2, 1.2], vertical_alignment="bottom")

            pdf_bytes = generar_pdf_plano_enraizamiento(res_plano)
            with c_prev1:
                if st.button("Ver / Imprimir Plano PDF", type="primary", key=f"btn_prev_pdf_{cod_sem}", width="stretch", help="Abre el plano en orientación horizontal en pantalla para auditar e imprimir directamente sin guardar en disco."):
                    modal_preview_pdf_plano(
                        pdf_bytes=pdf_bytes,
                        titulo=f"Plano Oficial de Enraizamiento — {res_plano['semana_enraizamiento_label']}",
                        filename=f"Plano_Enraizamiento_{res_plano['semana_enraizamiento_label']}.pdf"
                    )

            # Excel curado con decisiones S&OP y destinos efectivos
            cols_excel = [
                "Dia_Programado", "Flor", "Color", "Variedad",
                "Esquejes", "Bandejas_112", "Camas_Campo",
                "Semana_Siembra_Original", "Semana_Siembra",
                "Semana_Cosecha_Original", "Semana_Cosecha",
                "Decision_SOP", "Motivo_SOP", "Temporada"
            ]
            cols_excel_avail = [c for c in cols_excel if c in df_detallado.columns]
            df_excel_export = df_detallado[cols_excel_avail].rename(columns={
                "Dia_Programado": "Día Clavado",
                "Flor": "Flor",
                "Color": "Color",
                "Variedad": "Variedad",
                "Esquejes": "Esquejes a Clavar",
                "Bandejas_112": "Bandejas (112)",
                "Camas_Campo": "Camas (std 5,200)",
                "Semana_Siembra_Original": "Semana Siembra Original",
                "Semana_Siembra": "Semana Siembra Efectiva",
                "Semana_Cosecha_Original": "Semana Cosecha Original",
                "Semana_Cosecha": "Semana Pico Efectiva",
                "Decision_SOP": "Decisión S&OP Autónoma",
                "Motivo_SOP": "Motivo Nivelación Cosechas",
                "Temporada": "Temporada"
            })
            excel_buffer = io.BytesIO()
            with pd.ExcelWriter(excel_buffer, engine='openpyxl') as writer:
                df_excel_export.to_excel(writer, index=False, sheet_name='Plano_Enraizamiento')
                df_res_dia.to_excel(writer, index=False, sheet_name='Resumen_Diario')
            with c_btn2:
                st.download_button(
                    label="Plano en Excel",
                    data=excel_buffer.getvalue(),
                    file_name=f"Plano_Enraizamiento_{res_plano['semana_enraizamiento_label']}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    type="secondary",
                    width="stretch",
                    help="Descarga la data detallada y resumen diario en formato Excel."
                )

            flores_disp = sorted(df_detallado['Flor'].unique()) if not df_detallado.empty else []
            with c_f1:
                filtro_flor = st.multiselect("Flor:", options=flores_disp, default=[], placeholder="Todas las flores", key="filtro_flor_p2")

            dias_disp = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado"]
            with c_f2:
                filtro_dias = st.multiselect("Día:", options=dias_disp, default=[], placeholder="Todos los días", key="filtro_dia_p2")

            df_display = df_detallado.copy()
            if filtro_flor and not df_display.empty:
                df_display = df_display[df_display['Flor'].isin(filtro_flor)]
            if filtro_dias and not df_display.empty:
                df_display = df_display[df_display['Dia_Programado'].isin(filtro_dias)]

            if not df_display.empty:
                df_display['Destino'] = df_display.apply(
                    lambda r: f"S{str(r.get('Semana_Siembra','')).replace('S','')} → S{str(r.get('Semana_Cosecha','')).replace('S','')}", axis=1
                )
                df_display['Camas_Enteras'] = df_display['Camas_Campo'].apply(lambda x: int(round(x)) if pd.notnull(x) else 0)
                def _fmt_decision_sop(val):
                    s = str(val or 'Calendario Estándar').strip()
                    if 'Adelantado' in s or 'Fast-Track' in s:
                        return 'Fast-Track'
                    elif 'Pospuesto' in s or 'Buffer' in s:
                        return 'Buffer Frío (+1W)'
                    elif 'Inminente' in s or 'Freno' in s:
                        return 'Freno Inminente'
                    elif 'Negociable' in s or 'Espera' in s:
                        return 'Negociable (Prov.)'
                    else:
                        return 'Estándar'
                df_display['Decisión S&OP'] = df_display['Decision_SOP'].apply(_fmt_decision_sop)

                cols_tabla_8 = [
                    "Dia_Programado", "Flor", "Color", "Variedad",
                    "Esquejes", "Bandejas_112", "Camas_Enteras", "Destino", "Decisión S&OP"
                ]

                row_tot = {
                    "Dia_Programado": "TOTAL GENERAL",
                    "Flor": "-",
                    "Color": "-",
                    "Variedad": f"{len(df_display)} Variedades",
                    "Esquejes": int(df_display['Esquejes'].sum()),
                    "Bandejas_112": int(df_display['Bandejas_112'].sum()),
                    "Camas_Enteras": int(df_display['Camas_Enteras'].sum()),
                    "Destino": f"{semana_sel['Temporada']}",
                    "Decisión S&OP": "-"
                }
                df_tabla_final = pd.concat([df_display[cols_tabla_8], pd.DataFrame([row_tot])], ignore_index=True)

                df_tabla_ren = df_tabla_final.rename(columns={
                    "Dia_Programado": "Día",
                    "Flor": "Flor",
                    "Color": "Color",
                    "Variedad": "Variedad",
                    "Esquejes": "Esquejes",
                    "Bandejas_112": "Bandejas",
                    "Camas_Enteras": "Camas",
                    "Destino": "Ruta (Siembra → Pico)",
                    "Decisión S&OP": "Decisión S&OP"
                })
                render_fiori_table_html(df_tabla_ren, max_height="540px")

        elif vista_plano == "Doble Verificación S&OP":
            st.markdown("##### Doble Verificación S&OP: Motor Autónomo de Nivelación de Cosechas")
            st.caption("Decisiones autónomas e inteligentes ejecutadas por el sistema para nivelar la oferta comercial: adelanta clavados en recepción ante déficits y corre siembras ante sobrecupos.")
            
            # 4 KPIs Fiori
            col_v1, col_v2, col_v3, col_v4 = st.columns(4)
            with col_v1:
                with st.container(border=True):
                    st.caption("Esquejes Pedido vs Meta")
                    st.markdown(f"**{base_req:,d}** / **{tot_esq_plan:,d}**")
                    st.caption(f"{int(round(tot_cam)):,d} camas vs {kpis.get('total_camas_plan', 0):.1f} plan")
            with col_v2:
                with st.container(border=True):
                    st.caption("Cumplimiento Plan Global")
                    color_cump = "#107E3E" if 90 <= cump_plan_global <= 115 else ("#E9730C" if cump_plan_global > 115 else "#BB0000")
                    st.markdown(f"<span style='color:{color_cump}; font-weight:700; font-size:1.3rem;'>{cump_plan_global}%</span>", unsafe_allow_html=True)
                    st.caption(f"{n_sobrecupo} con sobrecupo / {n_deficit} con déficit")
            with col_v3:
                with st.container(border=True):
                    st.caption("Adelantos Automáticos (Fast-Track)")
                    st.markdown(f"**{n_adelantados} lotes**")
                    st.caption(f"Rescata {tallos_resc:,d} tallos por déficit")
            with col_v4:
                with st.container(border=True):
                    st.caption("Pospuestos (+1 sem Buffer Frío)")
                    st.markdown(f"**{n_pospuestos} lotes**")
                    st.caption(f"Descongestiona {tallos_desc:,d} tallos")

            # Tabla de Decisiones Autónomas S&OP
            if not df_detallado.empty:
                df_verif = df_detallado.copy()
                df_verif['Siembra_Fmt'] = df_verif.apply(
                    lambda r: f"S{str(r.get('Semana_Siembra_Original','')).replace('S','')} → S{str(r.get('Semana_Siembra','')).replace('S','')}"
                    if str(r.get('Semana_Siembra','')).strip() != str(r.get('Semana_Siembra_Original','')).strip()
                    else f"S{str(r.get('Semana_Siembra','')).replace('S','')}",
                    axis=1
                )
                df_verif['Pico_Fmt'] = df_verif.apply(
                    lambda r: f"S{str(r.get('Semana_Cosecha_Original','')).replace('S','')} → S{str(r.get('Semana_Cosecha','')).replace('S','')}"
                    if str(r.get('Semana_Cosecha','')).strip() != str(r.get('Semana_Cosecha_Original','')).strip()
                    else f"S{str(r.get('Semana_Cosecha','')).replace('S','')}",
                    axis=1
                )
                def _fmt_dec_verif(val):
                    s = str(val or 'Calendario Estándar').strip()
                    if 'Adelantado' in s or 'Fast-Track' in s:
                        return 'Fast-Track'
                    elif 'Pospuesto' in s or 'Buffer' in s:
                        return 'Buffer Frío (+1W)'
                    elif 'Inminente' in s or 'Freno' in s:
                        return 'Freno Inminente'
                    elif 'Negociable' in s or 'Espera' in s:
                        return 'Negociable (Prov.)'
                    else:
                        return 'Estándar'
                df_verif['Decision_SOP_Fmt'] = df_verif['Decision_SOP'].apply(_fmt_dec_verif)

                cols_verif = [
                    'Dia_Programado', 'Flor', 'Variedad',
                    'Esquejes', 'Camas_Campo',
                    'Siembra_Fmt', 'Pico_Fmt',
                    'Decision_SOP_Fmt', 'Motivo_SOP',
                    'Cumplimiento_Plan_%', 'Alerta_Doble_Verif'
                ]
                cols_verif_disp = [c for c in cols_verif if c in df_verif.columns]
                
                df_verif_mostrar = df_verif[cols_verif_disp].rename(columns={
                    'Dia_Programado': 'Día',
                    'Flor': 'Flor',
                    'Variedad': 'Variedad',
                    'Esquejes': 'Esquejes',
                    'Camas_Campo': 'Camas',
                    'Siembra_Fmt': 'Siembra',
                    'Pico_Fmt': 'Pico Cosecha',
                    'Decision_SOP_Fmt': 'Decisión S&OP',
                    'Motivo_SOP': 'Motivo Nivelación',
                    'Cumplimiento_Plan_%': '% Plan',
                    'Alerta_Doble_Verif': 'Estado'
                })
                render_fiori_table_html(df_verif_mostrar, max_height="540px")

            # Protocolo Autónomo S&OP: Gobernanza Determinística
            with st.expander("Gobernanza del Motor Autónomo S&OP: Reglas de Nivelación", expanded=False):
                st.markdown(r"""
                * **Déficit en Cosecha Previa (Fast-Track):** Si la semana de corte previa ($W_{c-1}$) tiene déficit ($\ge 2,500$ tallos vs plan comercial), el clavado se adelanta a la semana de recepción ($W_e$), ganando 7 días para suplir ventanas pico de demanda sin favores a propagación.
                * **Sobrecupo en Cosecha Actual (+1 sem Buffer Frío):** Si una variedad supera el 115% de la meta comercial, la siembra se posterga 1 semana conservando el material bajo frío técnico para descongestionar poscosecha.
                * **Cumplimiento en Meta (85% a 115%):** Mantiene la ruta biológica estándar de clavado en banco de 21 días.
                """)

        elif vista_plano == "Jornada y Cuadrilla":
            with st.expander("Configuración de Cuadrilla y Rendimientos de Clavado", expanded=False):
                c_rend1, c_rend2, c_rend3 = st.columns(3)
                with c_rend1:
                    st.number_input(
                        "Rendimiento Operario Normal (esq/h):",
                        min_value=300, max_value=1200, step=25,
                        key="cuadrilla_rend_fijo"
                    )
                with c_rend2:
                    st.number_input(
                        "Rendimiento Refuerzo (esq/h):",
                        min_value=200, max_value=800, step=25,
                        key="cuadrilla_rend_refuerzo"
                    )
                with c_rend3:
                    st.number_input(
                        "Rendimiento Aprendizaje (esq/h):",
                        min_value=100, max_value=600, step=25,
                        key="cuadrilla_rend_aprendizaje"
                    )

                c_op1, c_op2, c_op3 = st.columns(3)
                with c_op1:
                    st.number_input(
                        "Operarios Fijos:",
                        min_value=1, max_value=20, step=1,
                        key="cuadrilla_num_fijos"
                    )
                with c_op2:
                    st.number_input(
                        "Operarios Refuerzo:",
                        min_value=0, max_value=10, step=1,
                        key="cuadrilla_num_refuerzo"
                    )
                with c_op3:
                    st.number_input(
                        "Operarios Aprendizaje:",
                        min_value=0, max_value=10, step=1,
                        key="cuadrilla_num_aprendizaje"
                    )

            st.caption("Nivelación de jornadas efectivas (46.5h semanales, deduciendo 30 min de almuerzo L-V). Concentra el pico de corte los jueves.")

            # Gráfico Plotly sop_mineral de Carga Diaria de Cuadrilla
            if not df_res_dia.empty:
                col_d_nom = 'Día' if 'Día' in df_res_dia.columns else 'Dia'
                col_h_req = 'Horas Requeridas' if 'Horas Requeridas' in df_res_dia.columns else 'Horas_Requeridas'
                col_h_jor = 'Jornada (Horas)' if 'Jornada (Horas)' in df_res_dia.columns else 'Horas_Jornada'

                dias_list = df_res_dia[col_d_nom].tolist()
                req_list = pd.to_numeric(df_res_dia[col_h_req], errors='coerce').fillna(0.0).tolist()
                jor_list = pd.to_numeric(df_res_dia[col_h_jor], errors='coerce').fillna(7.5).tolist()

                op_tot = (
                    int(st.session_state.get("cuadrilla_num_fijos", 4)) +
                    int(st.session_state.get("cuadrilla_num_refuerzo", 0)) +
                    int(st.session_state.get("cuadrilla_num_aprendizaje", 0))
                )
                disp_list = [round(jh * op_tot, 1) for jh in jor_list]
                bar_cols = ["#DC2626" if r > d else "#1E40AF" for r, d in zip(req_list, disp_list)]

                fig_cuad = go.Figure()
                fig_cuad.add_trace(go.Bar(
                    x=dias_list,
                    y=req_list,
                    name="Horas Requeridas",
                    marker=dict(color=bar_cols, line=dict(color="#FFFFFF", width=1)),
                    hovertemplate="<b>%{x}</b><br>Horas Requeridas: <b>%{y:.1f}h</b><extra></extra>"
                ))
                fig_cuad.add_trace(go.Scatter(
                    x=dias_list,
                    y=disp_list,
                    name=f"Límite Disponible ({op_tot} operarios)",
                    mode="lines+markers",
                    line=dict(color="#0F172A", width=2, dash="dot"),
                    marker=dict(size=7, color="#0F172A"),
                    hovertemplate="<b>%{x}</b><br>Horas Disponibles: <b>%{y:.1f}h</b><extra></extra>"
                ))
                fig_cuad = estilizar_figura_plotly(fig_cuad)
                fig_cuad.update_layout(
                    height=290,
                    title=None,
                    legend=dict(
                        orientation="h",
                        yanchor="bottom",
                        y=1.04,
                        xanchor="left",
                        x=0.0,
                        font=dict(size=10.5, color="#334155")
                    ),
                    margin=dict(l=20, r=20, t=35, b=25),
                    yaxis=dict(title=dict(text="Horas Laborales Efectivas", font=dict(size=11, color="#334155"))),
                    xaxis=dict(title=dict(text="Día de la Semana", font=dict(size=11, color="#334155")))
                )
                st.plotly_chart(fig_cuad, use_container_width=True)
                st.caption(
                    f"**Azul Zafiro:** Carga dentro de capacidad. | "
                    f"**Rojo Alerta:** Día con sobrecarga laboral ({op_tot} operarios activos). | "
                    f"**Línea Grafito Punteada:** Límite diario disponible."
                )

                cols_dia_avail = [c for c in ["Día", "Jornada (Horas)", "Esquejes", "Bandejas (112)", "% Semana", "Horas Requeridas", "Operarios Requeridos", "Estado"] if c in df_res_dia.columns]
                if not cols_dia_avail:
                    cols_dia_avail = [c for c in ["Dia", "Horas_Jornada", "Total_Esquejes", "Bandejas (112)", "% Semana", "Horas Requeridas", "Operarios Requeridos", "Estado"] if c in df_res_dia.columns]

                df_dia_ren = df_res_dia[cols_dia_avail].rename(columns={
                    "Dia": "Día",
                    "Horas_Jornada": "Horas Efectivas",
                    "Jornada (Horas)": "Horas Efectivas",
                    "Total_Esquejes": "Esquejes Día",
                    "Esquejes": "Esquejes Día",
                    "Bandejas (112)": "Bandejas Día",
                    "% Semana": "% del Total",
                    "Horas Requeridas": "Horas Req.",
                    "Operarios Requeridos": "Op. Requeridos",
                    "Estado": "Capacidad"
                })
                render_fiori_table_html(df_dia_ren, max_height="280px")


    # -------------------------------------------------------------------------
    # PESTAÑA 3: REGISTRO DE EJECUTADO REAL
    # -------------------------------------------------------------------------
    with tab_ejecutado:
        session_key_ejec = f"df_ejec_real_{cod_sem}"
        df_ej_guardado = cargar_ejecucion_real(cod_sem)
        df_desde_plano = precargar_ejecucion_desde_plano(res_plano)

        # Fusión preservando 100% de variedades del plano + valores ya digitados
        if df_ej_guardado is not None and not df_ej_guardado.empty:
            if not df_desde_plano.empty:
                # Merge exterior/left para asegurar que NINGUNA variedad del plano (como Theron o Top Dollar Pink) se pierda
                cols_plano_base = [c for c in df_desde_plano.columns if c not in ['Bandejas_Reales', 'Esquejes_Reales', 'Observaciones']]
                df_merged = pd.merge(
                    df_desde_plano[cols_plano_base],
                    df_ej_guardado[['Variedad', 'Dia_Clavado', 'Bandejas_Reales', 'Esquejes_Reales', 'Observaciones']],
                    on=['Variedad', 'Dia_Clavado'],
                    how='left'
                )
                df_merged['Bandejas_Reales'] = df_merged['Bandejas_Reales'].fillna(0).astype(int)
                df_merged['Esquejes_Reales'] = df_merged['Esquejes_Reales'].fillna(0).astype(int)
                df_merged['Observaciones'] = df_merged['Observaciones'].fillna('')

                # Incluir también cualquier variedad adicional que se haya guardado y no esté en el plano
                vars_plano = set(df_desde_plano['Variedad'])
                df_extras = df_ej_guardado[~df_ej_guardado['Variedad'].isin(vars_plano)]
                if not df_extras.empty:
                    df_base_ejec = pd.concat([df_merged, df_extras], ignore_index=True)
                else:
                    df_base_ejec = df_merged
            else:
                df_base_ejec = df_ej_guardado.copy()
        else:
            df_base_ejec = df_desde_plano.copy()

        tiene_guardado = df_ej_guardado is not None and not df_ej_guardado.empty and (
            (df_ej_guardado.get('Bandejas_Reales', pd.Series(0)).fillna(0).astype(int) > 0).any() or
            (df_ej_guardado.get('Esquejes_Reales', pd.Series(0)).fillna(0).astype(int) > 0).any()
        )

        modo_edicion_ejec = st.session_state.get(f"toggle_edit_ejec_{cod_sem}", False)

        if session_key_ejec not in st.session_state:
            st.session_state[session_key_ejec] = df_base_ejec.copy()
        else:
            # Asegurar paridad absoluta: si el plano tiene variedades que no están en session_state, sincronizarlas
            curr_df_ss = st.session_state[session_key_ejec]
            vars_en_ss = set(curr_df_ss['Variedad'].dropna().astype(str).str.strip())
            vars_faltantes = [v for v in df_base_ejec['Variedad'].dropna().astype(str).str.strip() if v not in vars_en_ss]
            if vars_faltantes:
                df_faltantes = df_base_ejec[df_base_ejec['Variedad'].isin(vars_faltantes)]
                st.session_state[session_key_ejec] = pd.concat([curr_df_ss, df_faltantes], ignore_index=True)

        df_ejec = st.session_state[session_key_ejec].copy().reset_index(drop=True)

        # Sanitizar columnas numéricas
        for col_req in ['Bandejas_Programadas', 'Esquejes_Programados', 'Bandejas_Reales', 'Esquejes_Reales']:
            if col_req not in df_ejec.columns:
                df_ejec[col_req] = 0
            df_ejec[col_req] = pd.to_numeric(df_ejec[col_req], errors='coerce').fillna(0).astype(int)

        # Recalcular cumplimiento % y estado operativo
        esq_prog = df_ejec['Esquejes_Programados'].replace(0, 1)
        df_ejec['Cumplimiento_Pct'] = ((df_ejec['Esquejes_Reales'] / esq_prog) * 100.0).round(1)

        def _calc_estado_ejec(row):
            b_r = int(row.get('Bandejas_Reales', 0))
            c_pct = float(row.get('Cumplimiento_Pct', 0.0))
            if b_r == 0:
                return "Pendiente"
            elif c_pct >= 99.0:
                return "Completo"
            else:
                return f"Parcial ({c_pct:.0f}%)"

        df_ejec['Estado'] = df_ejec.apply(_calc_estado_ejec, axis=1)

        cols_ej_show = [
            'Dia_Clavado', 'Flor', 'Color', 'Variedad', 'Bandejas_Programadas',
            'Bandejas_Reales', 'Esquejes_Reales', 'Cumplimiento_Pct', 'Estado', 'Observaciones'
        ]
        cols_ej_avail = [c for c in cols_ej_show if c in df_ejec.columns]

        # Métricas analíticas de Cierre y Cumplimiento de Ejecución (conciliadas al 100% con Pestañas 1 y 2)
        tot_req_ej = base_req
        tot_ban_prog = tot_ban
        tot_real_esq = int(pd.to_numeric(df_ejec['Esquejes_Reales'], errors='coerce').fillna(0).sum()) if (df_ejec is not None and not df_ejec.empty and 'Esquejes_Reales' in df_ejec.columns) else 0
        tot_ban_real = int(pd.to_numeric(df_ejec['Bandejas_Reales'], errors='coerce').fillna(0).sum()) if (df_ejec is not None and not df_ejec.empty and 'Bandejas_Reales' in df_ejec.columns) else int(round(tot_real_esq / 112.0))
        tot_cam_real = (tot_real_esq / 5200.0) if tot_real_esq > 0 else 0.0

        saldo_ejec = tot_real_esq - tot_req_ej
        cumpl_pct = round((tot_real_esq / tot_req_ej * 100.0), 1) if tot_req_ej > 0 else (100.0 if tot_real_esq > 0 else 0.0)

        if tot_real_esq == 0:
            badge_ej_txt = "Pendiente Clavado"
            badge_ej_col = "#DC2626"
        elif cumpl_pct >= 99.0:
            badge_ej_txt = f"{cumpl_pct:.1f}% Cumplido"
            badge_ej_col = "#047857"
        elif cumpl_pct >= 90.0:
            badge_ej_txt = f"{cumpl_pct:.1f}% Ajustado"
            badge_ej_col = "#B45309"
        else:
            badge_ej_txt = f"{cumpl_pct:.1f}% Déficit"
            badge_ej_col = "#DC2626"

        cards_ejec = [
            {
                "title": "META PLANO",
                "value": f"{tot_req_ej:,d}",
                "subvalue": "esq.",
                "badge": f"{tot_ban_prog:,d} band.",
                "badge_bg": "#E8F4FD",
                "badge_color": "#0057D2",
                "subtext": "Programación teórica del plano"
            },
            {
                "title": "CLAVADO",
                "value": f"{tot_real_esq:,d}",
                "subvalue": "esq.",
                "badge": f"{tot_ban_real:,d} band.",
                "badge_bg": "#ECFDF5" if tot_real_esq > 0 else "#FEF2F2",
                "badge_color": "#047857" if tot_real_esq > 0 else "#B91C1C",
                "subtext": f"{tot_cam_real:.1f} camas equivalentes"
            },
            {
                "title": "DIFERENCIA",
                "value": f"{saldo_ejec:+,.0f}".replace("+", "+ ") if saldo_ejec >= 0 else f"{saldo_ejec:,.0f}",
                "subvalue": "esq.",
                "badge": "En Balance" if saldo_ejec == 0 else ("Superávit" if saldo_ejec > 0 else "Déficit"),
                "badge_bg": "#ECFDF5" if saldo_ejec >= 0 else "#FEF2F2",
                "badge_color": "#047857" if saldo_ejec >= 0 else "#DC2626",
                "subtext": "Saldo frente a programación"
            },
            {
                "title": "CUMPLIMIENTO",
                "value": f"{cumpl_pct:.1f}%",
                "subvalue": "",
                "badge": badge_ej_txt,
                "badge_bg": "#ECFDF5" if cumpl_pct >= 99 else ("#FEF3C7" if cumpl_pct >= 90 else "#FEF2F2"),
                "badge_color": badge_ej_col,
                "subtext": "Efectividad real de clavado"
            }
        ]
        render_fiori_kpi_cards(cards_ejec, margin="4px 0 10px 0")

        col_ej_txt, col_ej_tgl = st.columns([1.618, 1.0], vertical_alignment="center")
        with col_ej_txt:
            st.caption("**Registro de Clavado Real:** Digita las bandejas clavadas efectivamente en propagación.")
        with col_ej_tgl:
            if st.session_state.pop("cerrar_edicion_ejec", False):
                st.session_state[f"toggle_edit_ejec_{cod_sem}"] = False
            modo_edicion_ejec = st.toggle("Habilitar Modo Edición / Captura", value=modo_edicion_ejec, key=f"toggle_edit_ejec_{cod_sem}")

        # Verificar si la semana ya fue aprobada y conciliada oficialmente
        semana_aprobada = False
        if not df_inv.empty and 'Estado_Aprobacion' in df_inv.columns:
            semana_aprobada = bool((df_inv['Estado_Aprobacion'].astype(str).str.contains("Aprobado", case=False, na=False)).any())

        # MODO PROTEGIDO (TABLA FIORI HORIZON ELEGANTE)
        if not modo_edicion_ejec:
            if semana_aprobada:
                st.success("**Semana Conciliada:** El clavado real ya fue registrado y descontado del inventario de cuarto frío.")

            c_th3, c_exp3 = st.columns([2.618, 1.0], vertical_alignment="bottom")
            with c_th3:
                st.markdown("##### Detalle de Clavado Real por Variedad")
            with c_exp3:
                excel_ej_bytes = io.BytesIO()
                with pd.ExcelWriter(excel_ej_bytes, engine='openpyxl') as wr:
                    df_ejec.to_excel(wr, index=False, sheet_name='Ejecucion_Real')
                st.download_button(
                    label="Exportar Excel",
                    data=excel_ej_bytes.getvalue(),
                    file_name=f"Ejecucion_Real_{cod_sem}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    width="stretch"
                )

            df_ejec_ren = df_ejec[cols_ej_avail].rename(columns={
                'Dia_Clavado': 'Día Clavado',
                'Flor': 'Flor',
                'Color': 'Color',
                'Variedad': 'Variedad',
                'Bandejas_Programadas': 'Bandejas Prog.',
                'Bandejas_Reales': 'Bandejas Clavadas',
                'Esquejes_Reales': 'Esquejes Reales',
                'Cumplimiento_Pct': 'Cumplimiento %',
                'Estado': 'Estado',
                'Observaciones': 'Observaciones'
            })
            render_fiori_table_html(df_ejec_ren, max_height="540px")

            # Alerta informativa si existe descuadre frente al plano teórico (no bloquea el descuento real en cuarto frío)
            hay_descuadre = (saldo_ejec != 0) and not semana_aprobada
            if hay_descuadre:
                st.warning(
                    f"**Diferencia en Clavado Real ({saldo_ejec:+d} esquejes):** "
                    f"El total clavado ({tot_real_esq:,d} esq.) difiere de la programación del plano ({tot_req_ej:,d} esq.). "
                    f"Al aprobar, se descontarán exactamente los **{tot_real_esq:,d} esquejes reales** del inventario en cuarto frío."
                )

            btn_aprob_label = "Volver a Conciliar y Guardar Aprobación" if semana_aprobada else "Aprobar Semana y Descontar Inventario"
            btn_aprob_type = "secondary" if semana_aprobada else "primary"
            btn_aprob_ejec = st.button(
                btn_aprob_label,
                type=btn_aprob_type,
                key="btn_aprob_ejec_locked",
                width="stretch",
                help="Descuenta del cuarto frío los esquejes realmente clavados y transfiere el remanente real a la semana siguiente."
            )

            if btn_aprob_ejec:
                df_curr_ejec = df_ejec.copy()
                guardar_ejecucion_real(df_curr_ejec, semana_enraizamiento=cod_sem)
                st.session_state[session_key_ejec] = df_curr_ejec
                df_curr_inv = st.session_state.get(session_key_inv, df_inv)
                res_aprob = aprobar_ejecucion_y_descontar_inventario(
                    semana_enraizamiento=cod_sem,
                    df_ejecucion_semana=df_curr_ejec,
                    df_inventario_semana=df_curr_inv
                )
                if res_aprob.get("exito"):
                    st.session_state.pop(session_key_inv, None)
                    st.session_state.pop(session_key_ejec, None)
                    st.success(res_aprob.get("mensaje", "Semana aprobada y descontada de cuarto frío exitosamente."))
                    st.toast("Semana aprobada y descontada.")
                    st.rerun()
                else:
                    st.warning(res_aprob.get("mensaje", "No se pudo completar la aprobación."))

        # MODO EDICIÓN / CAPTURA ACTIVA (ST.DATA_EDITOR)
        else:
            st.caption("**Modo Edición Activo:** Ingresa directamente las **Bandejas Clavadas Reales** por variedad. Al terminar, pulsa **Guardar Ejecución Real** o **Aprobar Semana y Descontar Inventario**.")

            # Carga masiva opcional desde Excel (para migración histórica)
            with st.expander("Carga Masiva de Ejecución Real desde Excel (Archivo Histórico)", expanded=False):
                up_ejec_file = st.file_uploader("Seleccionar Excel de ejecución:", type=["xlsx", "xls"], key="up_ejec_rapido")
                if up_ejec_file is not None:
                    if st.button("Procesar Archivo Masivo", type="primary", key="btn_proc_up_ejec"):
                        df_up = pd.read_excel(up_ejec_file)
                        res_c = procesar_carga_masiva_ejecucion(df_up, db)
                        if res_c.get("exito"):
                            st.session_state.pop(session_key_ejec, None)
                            st.toast("Ejecución masiva incorporada exitosamente.")
                            st.rerun()

            # Herramientas superiores
            col_ej_top1, col_ej_top2 = st.columns([1.0, 1.618], vertical_alignment="center")
            with col_ej_top1:
                btn_reload_ejec = st.button(
                    "Recargar desde Plano",
                    key="btn_reload_ejec",
                    type="secondary",
                    use_container_width=True,
                    help="Restaura la programación teórica de clavado del plano semanal asegurando paridad al 100%."
                )
            with col_ej_top2:
                with st.popover("+ Agregar Variedad No Programada", use_container_width=False):
                    st.markdown("###### Registrar Variedad No Programada")
                    st.caption("Permite incorporar al clavado una variedad que no estaba originalmente programada en el plano.")
                    nueva_var_sel = st.selectbox("Variedad del Catálogo:", options=lista_nombres_db, key=f"sel_extra_var_{cod_sem}")
                    nuevo_dia_sel = st.selectbox("Día de Clavado:", options=["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado"], key=f"sel_extra_dia_{cod_sem}")
                    nuevas_ban_val = st.number_input("Bandejas Clavadas:", min_value=1, max_value=5000, value=10, step=1, key=f"num_extra_ban_{cod_sem}")
                    if st.button("Agregar a la Planilla", type="primary", use_container_width=True, key=f"btn_add_extra_{cod_sem}"):
                        flor_ext, color_ext = mapa_variedad_db.get(str(nueva_var_sel).strip().lower(), ("Standard", "Mix"))
                        nueva_fila = {
                            "Semana_Enraizamiento": cod_sem,
                            "Dia_Clavado": nuevo_dia_sel,
                            "Fecha_Clavado": date.today().strftime('%Y-%m-%d'),
                            "Flor": flor_ext,
                            "Color": color_ext,
                            "Variedad": nueva_var_sel,
                            "Bloque_Destino": "Bloque 01",
                            "Bandejas_Programadas": 0,
                            "Esquejes_Programados": 0,
                            "Bandejas_Reales": int(nuevas_ban_val),
                            "Esquejes_Reales": int(nuevas_ban_val * 112),
                            "Camas_Reales": round(nuevas_ban_val * 112 / 5200.0, 2),
                            "Cumplimiento_Pct": 100.0,
                            "Semana_Siembra_Proyectada": sumar_semanas_iso(cod_sem, SEMANAS_ENRAIZAMIENTO),
                            "Estado": "Extra",
                            "Observaciones": "Variedad extemporánea no programada"
                        }
                        df_ss_curr = st.session_state.get(session_key_ejec, df_ejec)
                        st.session_state[session_key_ejec] = pd.concat([df_ss_curr, pd.DataFrame([nueva_fila])], ignore_index=True)
                        st.session_state.pop(f"editor_ejec_{cod_sem}", None)
                        st.toast(f"Variedad {nueva_var_sel} añadida a la planilla.")
                        st.rerun()

            nombres_existentes_ejec = set(df_ejec['Variedad'].dropna().astype(str).str.strip())
            lista_opciones_ejec = sorted(list(set(lista_nombres_db) | {n for n in nombres_existentes_ejec if n}))

            cols_orden_editor_ejec = [
                "Dia_Clavado", "Flor", "Color", "Variedad",
                "Bandejas_Programadas", "Esquejes_Programados",
                "Bandejas_Reales", "Esquejes_Reales", "Cumplimiento_Pct",
                "Estado", "Observaciones"
            ]
            cols_orden_editor_ejec = [c for c in cols_orden_editor_ejec if c in df_ejec.columns]

            # Formulario por lote para ejecución real
            with st.form(key=f"form_ejec_{cod_sem}", clear_on_submit=False):
                df_ejec_editado = st.data_editor(
                    df_ejec,
                    key=f"editor_ejec_{cod_sem}",
                    column_order=cols_orden_editor_ejec,
                    num_rows="dynamic",
                    width="stretch",
                    height=540,
                    hide_index=True,
                    column_config={
                        "Dia_Clavado": st.column_config.SelectboxColumn("Día Clavado", options=["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado"], required=True),
                        "Flor": st.column_config.TextColumn("Flor", disabled=True),
                        "Color": st.column_config.TextColumn("Color", disabled=True),
                        "Variedad": st.column_config.SelectboxColumn("Variedad", options=lista_opciones_ejec, required=True),
                        "Bandejas_Programadas": st.column_config.NumberColumn("Bandejas Prog.", disabled=True, format="%d"),
                        "Esquejes_Programados": st.column_config.NumberColumn("Esquejes Prog.", disabled=True, format="%d"),
                        "Bandejas_Reales": st.column_config.NumberColumn("Bandejas Clavadas (Real)", min_value=0, step=1, format="%d", help="Bandejas de 112 cavidades clavadas realmente"),
                        "Esquejes_Reales": st.column_config.NumberColumn("Esquejes Clavados (Real)", min_value=0, step=1, format="%d", help="Esquejes clavados realmente (se sincroniza con bandejas)"),
                        "Cumplimiento_Pct": st.column_config.NumberColumn("Cumplimiento %", disabled=True, format="%.1f%%"),
                        "Estado": st.column_config.TextColumn("Estado", disabled=True),
                        "Observaciones": st.column_config.TextColumn("Observaciones")
                    }
                )

                st.caption("*Ingresa todas las bandejas clavadas con total fluidez. La página se actualizará y guardará una sola vez al confirmar:*")
                col_ej_btn1, col_ej_btn2 = st.columns([1.0, 1.618])
                with col_ej_btn1:
                    btn_guardar_ejec = st.form_submit_button("Guardar Ejecución Real", type="primary", width="stretch")
                with col_ej_btn2:
                    btn_aprob_ejec_edit = st.form_submit_button("Aprobar Semana y Descontar Inventario", type="secondary", width="stretch")

            if btn_reload_ejec:
                st.session_state[session_key_ejec] = precargar_ejecucion_desde_plano(res_plano)
                st.rerun()

            if btn_guardar_ejec:
                if df_ejec_editado is not None and not df_ejec_editado.empty:
                    df_to_save_ej = normalizar_ejecucion_real_df(df_ejec_editado, mapa_variedad_db)

                    st.session_state[session_key_ejec] = df_to_save_ej
                    st.session_state.pop(f"editor_ejec_{cod_sem}", None)
                    exito_ej = guardar_ejecucion_real(df_to_save_ej, semana_enraizamiento=cod_sem)
                    if exito_ej:
                        st.toast("Ejecución real de clavado guardada exitosamente.")
                        st.success(f"Ejecución de clavado guardada para la semana {cod_sem}.")
                        st.rerun()
                    else:
                        st.error("Error al guardar ejecución real.")

            if btn_aprob_ejec_edit:
                if df_ejec_editado is not None and not df_ejec_editado.empty:
                    df_curr_ejec = normalizar_ejecucion_real_df(df_ejec_editado, mapa_variedad_db)

                    st.session_state[session_key_ejec] = df_curr_ejec
                    st.session_state.pop(f"editor_ejec_{cod_sem}", None)
                    guardar_ejecucion_real(df_curr_ejec, semana_enraizamiento=cod_sem)

                    df_curr_inv = st.session_state.get(session_key_inv, df_inv)
                    res_aprob = aprobar_ejecucion_y_descontar_inventario(
                        semana_enraizamiento=cod_sem,
                        df_ejecucion_semana=df_curr_ejec,
                        df_inventario_semana=df_curr_inv
                    )
                    if res_aprob.get("exito"):
                        st.session_state.pop(session_key_inv, None)
                        st.session_state.pop(session_key_ejec, None)
                        st.session_state["cerrar_edicion_ejec"] = True
                        st.success(res_aprob.get("mensaje", "Semana aprobada y descontada de cuarto frío exitosamente."))
                        st.toast("Semana aprobada y descontada exitosamente.")
                        st.rerun()
                    else:
                        st.warning(res_aprob.get("mensaje", "No se pudo completar la aprobación."))

            # -------------------------------------------------------------------------
    # PASO 4: PLANO DE TRASPLANTE Y ENTREGA A CAMPO (W+3)
    # -------------------------------------------------------------------------
    with tab_siembra_campo:
        sem_siembra_campo = sumar_semanas_iso(cod_sem, 3)
        res_siembra = generar_plano_siembra_semanal(db, sem_siembra_campo)

        if "error" in res_siembra:
            st.info(
                f"**Entrega y Plano de Siembra a Campo — Semana de Siembra {sem_siembra_campo} (W+3)**\n\n"
                f"El plano operativo de siembra en camas definitivas se emite a partir de las bandejas efectivamente clavadas "
                f"en esta semana de enraizamiento (**{cod_sem}**).\n\n"
                f"Por favor confirme y guarde las bandejas clavadas en la pestaña **3. Registro de Ejecutado Real** "
                f"para habilitar automáticamente la hoja de ruta de trasplante, asignación de bloques y descargas PDF/Excel para campo."
            )
        else:
            kpis_s = res_siembra.get('kpis', {})
            df_det_s = res_siembra.get('df_plano_detallado', pd.DataFrame())
            df_dia_s = res_siembra.get('df_resumen_diario', pd.DataFrame())
            df_bloq_s = res_siembra.get('df_resumen_bloques', pd.DataFrame())

            tot_cam_s = kpis_s.get('total_camas', 0)
            tot_plt_s = kpis_s.get('total_plantas', 0)
            tot_ban_s = kpis_s.get('total_bandejas', 0)
            bl_asig = kpis_s.get('bloques_asignados', '-')
            sem_cos_lbl = res_siembra.get('semana_cosecha_label', '-')
            temp_s = res_siembra.get('temporada', 'Regular')

            render_fiori_kpi_cards([
                {
                    "title": "CAMAS A TRASPLANTAR",
                    "value": f"{tot_cam_s:,.1f}",
                    "subvalue": "camas",
                    "badge": f"W+3 ({sem_siembra_campo})",
                    "badge_bg": "#EFF6FF",
                    "badge_color": "#1D4ED8",
                    "subtext": "Superficie efectiva de siembra"
                },
                {
                    "title": "PLÁNTULAS LISTAS",
                    "value": f"{tot_plt_s:,d}",
                    "subvalue": "plántulas",
                    "badge": f"{tot_ban_s:,d} band.",
                    "badge_bg": "#ECFDF5",
                    "badge_color": "#047857",
                    "subtext": "112 plántulas / bandeja"
                },
                {
                    "title": "BLOQUES DESTINO",
                    "value": f"{bl_asig}",
                    "subvalue": "",
                    "badge": "Campo Definitivo",
                    "badge_bg": "#F1F5F9",
                    "badge_color": "#475569",
                    "subtext": "Naves y camas asignadas"
                },
                {
                    "title": "COSECHA PROYECTADA",
                    "value": f"{sem_cos_lbl}",
                    "subvalue": "",
                    "badge": temp_s,
                    "badge_bg": "#ECFDF5" if "Madres" in temp_s or "San Valentín" in temp_s else "#F1F5F9",
                    "badge_color": "#047857" if "Madres" in temp_s or "San Valentín" in temp_s else "#475569",
                    "subtext": "Pico estimado de producción"
                }
            ], margin="4px 0 10px 0")

            # Filtros de Tablero
            c_sf1, c_sf2 = st.columns(2)
            with c_sf1:
                flores_s = sorted(df_det_s['Flor'].unique()) if 'Flor' in df_det_s.columns else []
                filtro_fl_s = st.multiselect("Filtrar por tipo de flor:", options=flores_s, default=[], placeholder="Todas las flores", key=f"flt_fl_s_{cod_sem}")
            with c_sf2:
                dias_s = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado"]
                filtro_dia_s = st.multiselect("Filtrar por día programado:", options=dias_s, default=[], placeholder="Todos los días", key=f"flt_dia_s_{cod_sem}")

            pdf_siem_bytes = generar_pdf_plano_siembra(res_siembra)
            excel_siem_buf = io.BytesIO()
            with pd.ExcelWriter(excel_siem_buf, engine='openpyxl') as wr:
                df_det_s.to_excel(wr, index=False, sheet_name='Plano_Siembra')
                if not df_dia_s.empty:
                    df_dia_s.to_excel(wr, index=False, sheet_name='Resumen_Diario')
                if not df_bloq_s.empty:
                    df_bloq_s.to_excel(wr, index=False, sheet_name='Resumen_Bloques')

            c_t4, c_sprev, c_sbtn2 = st.columns([2.5, 1.5, 1.0], vertical_alignment="bottom")
            with c_t4:
                st.markdown("##### Hoja de Ruta de Siembra en Campo")
            with c_sprev:
                if st.button("Ver / Imprimir Plano PDF", type="primary", key=f"btn_prev_siem_pdf_{cod_sem}", width="stretch", help="Abre el plano de siembra en pantalla para auditar e imprimir directamente sin guardar en disco."):
                    modal_preview_pdf_plano(
                        pdf_bytes=pdf_siem_bytes,
                        titulo=f"Plano Oficial de Siembra en Campo — {res_siembra['semana_siembra_label']}",
                        filename=f"Plano_Siembra_{res_siembra['semana_siembra_label']}.pdf"
                    )
            with c_sbtn2:
                st.download_button(
                    label="Bajar Excel",
                    data=excel_siem_buf.getvalue(),
                    file_name=f"Plano_Siembra_{res_siembra['semana_siembra_label']}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    help="Descarga el plano de siembra en formato Excel.",
                    width="stretch"
                )

            df_s_disp = df_det_s.copy()
            if filtro_fl_s:
                df_s_disp = df_s_disp[df_s_disp['Flor'].isin(filtro_fl_s)]
            if filtro_dia_s:
                df_s_disp = df_s_disp[df_s_disp['Dia_Programado'].isin(filtro_dia_s)]

            cols_s_ord = [
                "Dia_Programado", "Flor", "Color", "Variedad", "Bloque_Destino",
                "Camas_Campo", "Plantas_Sembradas", "Bandejas_112",
                "Ejecutado_Real", "Observaciones"
            ]
            cols_s_ord = [c for c in cols_s_ord if c in df_s_disp.columns]

            row_tot_s = {
                "Dia_Programado": "TOTAL GENERAL",
                "Flor": "-",
                "Color": "-",
                "Variedad": f"{len(df_s_disp)} Variedades",
                "Bloque_Destino": f"{df_s_disp['Bloque_Destino'].nunique()} Bloques" if 'Bloque_Destino' in df_s_disp.columns else "-",
                "Camas_Campo": round(float(df_s_disp['Camas_Campo'].sum()), 1) if 'Camas_Campo' in df_s_disp.columns else 0.0,
                "Plantas_Sembradas": int(df_s_disp['Plantas_Sembradas'].sum()) if 'Plantas_Sembradas' in df_s_disp.columns else 0,
                "Bandejas_112": int(df_s_disp['Bandejas_112'].sum()) if 'Bandejas_112' in df_s_disp.columns else 0,
                "Ejecutado_Real": "",
                "Observaciones": ""
            }
            df_s_con_tot = pd.concat([df_s_disp[cols_s_ord], pd.DataFrame([row_tot_s])], ignore_index=True)
            df_s_fiori = df_s_con_tot.rename(columns={
                "Dia_Programado": "Día Programado",
                "Flor": "Flor",
                "Color": "Color",
                "Variedad": "Variedad",
                "Bloque_Destino": "Bloque Destino",
                "Camas_Campo": "Camas a Sembrar",
                "Plantas_Sembradas": "Plántulas a Sembrar",
                "Bandejas_112": "Bandejas (112)",
                "Ejecutado_Real": "Ejecutado Real",
                "Observaciones": "Observaciones"
            })

            render_fiori_table_html(
                df_s_fiori,
                numeric_cols=["Camas a Sembrar", "Plántulas a Sembrar", "Bandejas (112)"],
                format_dict={"Camas a Sembrar": "{:,.1f}", "Plántulas a Sembrar": "{:,.0f}", "Bandejas (112)": "{:,.0f}"},
                total_row_val="TOTAL GENERAL",
                total_row_col="Día Programado",
                max_height="540px"
            )

            # Sub-sección compacta de Bloques y Distribución
            if not df_bloq_s.empty or not df_dia_s.empty:
                c_sb1, c_sb2 = st.columns([1.1, 1.9])
                with c_sb1:
                    st.markdown("##### Camas por Bloque Receptor")
                    df_bl_ren = df_bloq_s.rename(columns={
                        "Bloque_Destino": "Bloque", "Camas": "Camas", "Plantas": "Plántulas",
                        "Bandejas": "Bandejas", "Variedades": "Lotes"
                    })
                    render_fiori_table_html(df_bl_ren, max_height="220px")
                with c_sb2:
                    st.markdown("##### Distribución por Día")
                    cols_d_show = [c for c in ["Día", "Camas", "Plantas / Esquejes", "Bandejas (112)", "% de la Semana"] if c in df_dia_s.columns]
                    render_fiori_table_html(df_dia_s[cols_d_show], max_height="220px")

    # -------------------------------------------------------------------------
    # PASO 5: HISTÓRICO Y AUDITORÍA DE ENRAIZAMIENTO
    # -------------------------------------------------------------------------
    with tab_historico:
        # 1. Cargar dataset histórico según el tipo de registro seleccionado
        tipo_registro_actual = st.session_state.get("hist_tipo_registro", "Cierres Semanales Consolidados (Aprobados)")
        if "Cierres" in tipo_registro_actual:
            df_hist_raw = cargar_historico_enraizamiento("cierres")
            tipo_clave = "cierres"
        elif "Ejecuci" in tipo_registro_actual:
            df_hist_raw = cargar_historico_enraizamiento("ejecucion")
            tipo_clave = "ejecucion"
        else:
            df_hist_raw = cargar_historico_enraizamiento("inventario")
            tipo_clave = "inventario"

        # 2. Filtrar dataset según estado actual de filtros
        sems_hist_sel = st.session_state.get("hist_filtro_semanas", [])
        var_hist_sel = st.session_state.get("hist_filtro_variedad", "(Todas las Variedades)")

        df_hist_filtered = df_hist_raw.copy() if not df_hist_raw.empty else pd.DataFrame()
        if not df_hist_filtered.empty:
            if sems_hist_sel:
                df_hist_filtered = df_hist_filtered[df_hist_filtered['Semana_Enraizamiento'].astype(str).isin(sems_hist_sel)]
            if var_hist_sel != "(Todas las Variedades)":
                df_hist_filtered = df_hist_filtered[df_hist_filtered['Variedad'].astype(str) == var_hist_sel]

        # 3. Métricas ejecutivas para tarjetas
        tot_esq_hist = 0
        tot_ban_hist = 0
        if not df_hist_filtered.empty:
            if "Esquejes_Reales" in df_hist_filtered.columns:
                tot_esq_hist = int(pd.to_numeric(df_hist_filtered['Esquejes_Reales'], errors='coerce').fillna(0).sum())
                if 'Bandejas_Reales' in df_hist_filtered.columns:
                    tot_ban_hist = int(pd.to_numeric(df_hist_filtered['Bandejas_Reales'], errors='coerce').fillna(0).sum())
                else:
                    tot_ban_hist = int(round(tot_esq_hist / 112.0))
            elif "Esquejes_Clavados_Reales" in df_hist_filtered.columns:
                tot_esq_hist = int(pd.to_numeric(df_hist_filtered['Esquejes_Clavados_Reales'], errors='coerce').fillna(0).sum())
                tot_ban_hist = int(round(tot_esq_hist / 112.0))
            elif "Esquejes_Recepcion" in df_hist_filtered.columns:
                tot_esq_hist = int(pd.to_numeric(df_hist_filtered['Esquejes_Recepcion'], errors='coerce').fillna(0).sum())
                if 'Bandejas_112_Disponibles' in df_hist_filtered.columns:
                    tot_ban_hist = int(pd.to_numeric(df_hist_filtered['Bandejas_112_Disponibles'], errors='coerce').fillna(0).sum())
                else:
                    tot_ban_hist = int(round(tot_esq_hist / 112.0))
            elif "Total_Disponible" in df_hist_filtered.columns:
                tot_esq_hist = int(pd.to_numeric(df_hist_filtered['Total_Disponible'], errors='coerce').fillna(0).sum())
                tot_ban_hist = int(round(tot_esq_hist / 112.0))

        num_sems_hist = df_hist_filtered['Semana_Enraizamiento'].nunique() if not df_hist_filtered.empty and 'Semana_Enraizamiento' in df_hist_filtered.columns else 0
        num_reg_hist = len(df_hist_filtered)

        cump_avg = 100.0
        if not df_hist_filtered.empty:
            if 'Esquejes_Programados' in df_hist_filtered.columns and 'Esquejes_Reales' in df_hist_filtered.columns:
                tot_p_h = float(pd.to_numeric(df_hist_filtered['Esquejes_Programados'], errors='coerce').fillna(0).sum())
                tot_r_h = float(pd.to_numeric(df_hist_filtered['Esquejes_Reales'], errors='coerce').fillna(0).sum())
                cump_avg = round((tot_r_h / tot_p_h) * 100.0, 1) if tot_p_h > 0 else (100.0 if tot_r_h > 0 else 0.0)
            elif 'Cumplimiento_Pct' in df_hist_filtered.columns:
                cump_series = pd.to_numeric(df_hist_filtered['Cumplimiento_Pct'], errors='coerce').dropna()
                if not cump_series.empty:
                    cump_avg = round(float(cump_series.mean()), 1)

        # Tarjetas Fiori Horizon Ejecutivas
        col_cump = "#047857" if cump_avg >= 98 else ("#D97706" if cump_avg >= 90 else "#DC2626")
        num_vars_hist = df_hist_filtered['Variedad'].nunique() if not df_hist_filtered.empty and 'Variedad' in df_hist_filtered.columns else 0

        render_fiori_kpi_cards([
            {
                "title": "ESQUEJES AUDITADOS",
                "value": f"{tot_esq_hist:,d}",
                "subvalue": "esq.",
                "badge": f"{num_reg_hist:,d} reg.",
                "badge_bg": "#F1F5F9",
                "badge_color": "#475569",
                "subtext": f"{num_sems_hist} semanas en histórico"
            },
            {
                "title": "BANDEJAS (112)",
                "value": f"{tot_ban_hist:,d}",
                "subvalue": "band.",
                "badge": "112 alv/band",
                "badge_bg": "#EFF6FF",
                "badge_color": "#1D4ED8",
                "subtext": f"~{int(round(tot_esq_hist / 5200.0)):,d} camas equiv."
            },
            {
                "title": "VARIEDADES",
                "value": f"{num_vars_hist}",
                "subvalue": "genéticas",
                "badge": "Portafolio",
                "badge_bg": "#F1F5F9",
                "badge_color": "#475569",
                "subtext": "Variedades auditadas"
            },
            {
                "title": "CUMPLIMIENTO HISTÓRICO",
                "value": f"{cump_avg:.1f}%",
                "subvalue": "",
                "badge": "Promedio",
                "badge_bg": "#ECFDF5" if cump_avg >= 98 else ("#FEF3C7" if cump_avg >= 90 else "#FEF2F2"),
                "badge_color": col_cump,
                "subtext": "Efectividad histórica de entrega"
            }
        ], margin="4px 0 10px 0")

        # =========================================================================
        # 2. FILTROS DIRECTAMENTE DEBAJO DE LAS TARJETAS
        # =========================================================================
        col_t_reg, col_f_sem, col_f_var = st.columns([1.5, 1.3, 1.2])
        with col_t_reg:
            tipo_registro = st.selectbox(
                "Tipo de Registro Histórico:",
                [
                    "Cierres Semanales Consolidados (Aprobados)",
                    "Ejecución Real de Clavado (Día a Día)",
                    "Control de Inventario y Recepciones Cuarto Frío"
                ],
                key="hist_tipo_registro"
            )

        sems_exist = sorted([str(s) for s in df_hist_raw['Semana_Enraizamiento'].dropna().unique()], reverse=True) if not df_hist_raw.empty and 'Semana_Enraizamiento' in df_hist_raw.columns else []
        with col_f_sem:
            sems_hist_sel = st.multiselect(
                "Filtrar por Grupo de Semanas:",
                options=sems_exist,
                placeholder="Todas las semanas (o selecciona varias)",
                key="hist_filtro_semanas"
            )

        vars_exist = sorted([str(v) for v in df_hist_raw['Variedad'].dropna().unique()]) if not df_hist_raw.empty and 'Variedad' in df_hist_raw.columns else []
        with col_f_var:
            var_hist_sel = st.selectbox(
                "Filtrar por Variedad:",
                ["(Todas las Variedades)"] + vars_exist,
                key="hist_filtro_variedad"
            )

        if df_hist_raw.empty:
            st.info("No se registran datos históricos en el repositorio seleccionado.")
        else:
            # Toolbar de Descarga y Modo Corrección
            c_thist, c_exp_hist = st.columns([1.618, 1.0], vertical_alignment="bottom")
            with c_thist:
                toggle_corr_hist = st.toggle(
                    "Habilitar Modo Corrección Retroactiva",
                    key="toggle_corr_hist",
                    help="Permite ajustar o corregir valores de semanas pasadas de forma directa y segura sin duplicar registros."
                )
            with c_exp_hist:
                buf_hist = io.BytesIO()
                with pd.ExcelWriter(buf_hist, engine='openpyxl') as writer:
                    df_hist_filtered.to_excel(writer, index=False, sheet_name="Historico_Enraizamiento")
                st.download_button(
                    label="Exportar Excel",
                    data=buf_hist.getvalue(),
                    file_name=f"Historico_Enraizamiento_{tipo_clave}_{date.today()}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    key="btn_descarga_hist_excel",
                    width='stretch'
                )

            if not toggle_corr_hist:
                vista_hist = st.radio(
                    "Vista de Auditoría Histórica:",
                    options=["Detalle de Registros Históricos", "Resumen Consolidado por Semana"],
                    horizontal=True,
                    key=f"vista_hist_radio_{tipo_clave}"
                )
                if vista_hist == "Detalle de Registros Históricos":
                    df_hist_display = df_hist_filtered.copy()
                    if 'Semana_Enraizamiento' in df_hist_display.columns:
                        df_hist_display = df_hist_display.sort_values(by='Semana_Enraizamiento', ascending=False, kind='mergesort')
                    if tipo_clave == "cierres":
                        cols_cierre_show = [
                            c for c in [
                                'Semana_Enraizamiento', 'Flor', 'Color', 'Variedad',
                                'Bandejas_Programadas', 'Esquejes_Programados',
                                'Bandejas_Reales', 'Esquejes_Reales',
                                'Diferencia_Ejecucion', 'Cumplimiento_Pct',
                                'Total_Disponible', 'Remanente_Final', 'Observaciones'
                            ] if c in df_hist_display.columns
                        ]
                        df_hist_display = df_hist_display[cols_cierre_show].rename(columns={
                            'Semana_Enraizamiento': 'Semana',
                            'Bandejas_Programadas': 'Band. Prog.',
                            'Esquejes_Programados': 'Esq. Programados',
                            'Bandejas_Reales': 'Band. Ejec.',
                            'Esquejes_Reales': 'Esq. Ejecutados',
                            'Diferencia_Ejecucion': 'Diferencia',
                            'Cumplimiento_Pct': 'Cumplimiento %',
                            'Total_Disponible': 'Disp. Recepción',
                            'Remanente_Final': 'Remanente Frío'
                        })
                    elif tipo_clave == "ejecucion":
                        cols_ej_h = [
                            c for c in [
                                'Semana_Enraizamiento', 'Dia_Clavado', 'Flor', 'Color', 'Variedad',
                                'Bandejas_Programadas', 'Esquejes_Programados',
                                'Bandejas_Reales', 'Esquejes_Reales',
                                'Cumplimiento_Pct', 'Estado', 'Observaciones'
                            ] if c in df_hist_display.columns
                        ]
                        df_hist_display = df_hist_display[cols_ej_h].rename(columns={
                            'Semana_Enraizamiento': 'Semana',
                            'Dia_Clavado': 'Día',
                            'Bandejas_Programadas': 'Band. Prog.',
                            'Esquejes_Programados': 'Esq. Programados',
                            'Bandejas_Reales': 'Band. Ejec.',
                            'Esquejes_Reales': 'Esq. Ejecutados',
                            'Cumplimiento_Pct': 'Cumplimiento %'
                        })
                    render_fiori_table_html(df_hist_display, max_height="540px")
                else:
                    st.caption("**Resumen Consolidado por Grupo de Semanas**")
                    agg_dict = {}
                    if 'Esquejes_Programados' in df_hist_filtered.columns:
                        agg_dict['Esquejes_Programados'] = ('Esquejes_Programados', 'sum')
                    if 'Esquejes_Reales' in df_hist_filtered.columns:
                        agg_dict['Esquejes_Reales'] = ('Esquejes_Reales', 'sum')
                    elif 'Total_Disponible' in df_hist_filtered.columns:
                        agg_dict['Total_Disponible'] = ('Total_Disponible', 'sum')
                    elif 'Esquejes_Recepcion' in df_hist_filtered.columns:
                        agg_dict['Esquejes_Recepcion'] = ('Esquejes_Recepcion', 'sum')

                    if 'Bandejas_Reales' in df_hist_filtered.columns:
                        agg_dict['Bandejas_Reales'] = ('Bandejas_Reales', 'sum')
                    if 'Total_Disponible' in df_hist_filtered.columns and 'Esquejes_Reales' in df_hist_filtered.columns:
                        agg_dict['Total_Disponible'] = ('Total_Disponible', 'sum')

                    agg_dict['Variedades'] = ('Variedad', 'nunique')

                    df_grp_sem = df_hist_filtered.groupby('Semana_Enraizamiento').agg(**agg_dict).reset_index()
                    df_grp_sem = df_grp_sem.sort_values(by='Semana_Enraizamiento', ascending=False, kind='mergesort')

                    if 'Esquejes_Programados' in df_grp_sem.columns and 'Esquejes_Reales' in df_grp_sem.columns:
                        df_grp_sem['Diferencia'] = df_grp_sem['Esquejes_Reales'] - df_grp_sem['Esquejes_Programados']
                        df_grp_sem['Cumplimiento_Pct'] = df_grp_sem.apply(
                            lambda r: round((r['Esquejes_Reales'] / r['Esquejes_Programados']) * 100.0, 1)
                            if r['Esquejes_Programados'] > 0 else (100.0 if r['Esquejes_Reales'] > 0 else 0.0),
                            axis=1
                        )

                    ren_map = {
                        'Semana_Enraizamiento': 'Semana',
                        'Esquejes_Programados': 'Esq. Programados',
                        'Esquejes_Reales': 'Esq. Ejecutados',
                        'Diferencia': 'Diferencia',
                        'Cumplimiento_Pct': 'Cumplimiento %',
                        'Total_Disponible': 'Disp. Recepción',
                        'Esquejes_Recepcion': 'Esquejes Recepción',
                        'Bandejas_Reales': 'Bandejas (112)',
                        'Variedades': 'N° Variedades'
                    }
                    df_grp_ren = df_grp_sem.rename(columns=ren_map)

                    row_tot_grp = {'Semana': 'TOTAL GRUPO'}
                    for c in df_grp_ren.columns:
                        if c == 'Semana':
                            continue
                        elif c == 'Cumplimiento %' and 'Esq. Programados' in df_grp_ren.columns and 'Esq. Ejecutados' in df_grp_ren.columns:
                            tp = float(df_grp_ren['Esq. Programados'].sum())
                            te = float(df_grp_ren['Esq. Ejecutados'].sum())
                            row_tot_grp[c] = round((te / tp) * 100.0, 1) if tp > 0 else 0.0
                        else:
                            row_tot_grp[c] = df_grp_ren[c].sum()
                    df_grp_final = pd.concat([df_grp_ren, pd.DataFrame([row_tot_grp])], ignore_index=True)
                    render_fiori_table_html(df_grp_final, max_height="540px")
            else:
                st.info("**Modo Corrección Activo:** Modifique los datos necesarios y presione 'Guardar Corrección Histórica'. El registro se actualizará de forma directa sin duplicar datos.")
                
                sems_en_filtro = sorted([str(s) for s in df_hist_filtered['Semana_Enraizamiento'].dropna().unique()], reverse=True)
                sem_target = sems_en_filtro[0] if len(sems_en_filtro) == 1 else st.selectbox(
                    "Seleccione la semana específica que desea editar:",
                    options=sems_en_filtro,
                    key=f"sel_target_sem_{tipo_clave}"
                )
                
                df_sub_edit = df_hist_filtered[df_hist_filtered['Semana_Enraizamiento'].astype(str) == str(sem_target)].reset_index(drop=True)
                
                with st.form(key=f"form_hist_{tipo_clave}_{sem_target}", clear_on_submit=False):
                    df_corregido = st.data_editor(
                        df_sub_edit,
                        key=f"editor_hist_{tipo_clave}_{sem_target}",
                        num_rows="dynamic",
                        width='stretch',
                        height=380,
                        hide_index=True
                    )

                    col_save_corr, col_cancel_corr = st.columns([1.0, 1.618])
                    with col_save_corr:
                        btn_save_corr_hist = st.form_submit_button(f"Guardar Corrección Histórica (Semana {sem_target})", type="primary", width='stretch')

                if btn_save_corr_hist:
                    exito_corr = guardar_correccion_historica(
                        tipo_registro=tipo_registro,
                        df_corregido=df_corregido,
                        semana=sem_target
                    )
                    if exito_corr:
                        st.toast(f"Semana {sem_target} corregida exitosamente sin duplicación.")
                        st.success(f"Los cambios de la semana {sem_target} han sido guardados de forma segura en el registro histórico.")
                        st.rerun()
                    else:
                        st.error("Error al guardar la corrección histórica.")
