import streamlit as st
import pandas as pd
import io
from datetime import date

from app.models.models import Variedad
from app.services.enraizamiento_service import (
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
)
from app.ui.styles import render_fiori_table_html

def render_enraizamiento_module(db):
    # Cargar catálogo de variedades para mapeos y listas desplegables
    catalogo_vars_db = []
    mapa_variedad_db = {}
    lista_nombres_db = []
    if db is not None:
        try:
            catalogo_vars_db = db.query(Variedad).order_by(Variedad.nombre).all()
            for v in catalogo_vars_db:
                if v.nombre and str(v.nombre).strip():
                    nom = str(v.nombre).strip()
                    lista_nombres_db.append(nom)
                    mapa_variedad_db[nom.lower()] = (
                        str(v.flor).strip() if v.flor else "Estándar",
                        str(v.color).strip() if v.color else "Mix"
                    )
            lista_nombres_db = sorted(list(set(lista_nombres_db)))
        except Exception as e:
            print(f"Error al consultar catálogo de variedades: {e}")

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
        st.warning("⚠️ No se encontraron órdenes de siembra en el archivo de pedidos consolidado maestro.")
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

    # Selector de Semana y Parámetros Operativos
    with st.container(border=True):
        def format_semana(opt):
            cam_txt = f" | {opt.get('Total_Camas', 0):.0f} cam." if opt.get('Total_Camas') else ""
            tot_tll = opt.get('Total_Tallos', 0)
            tll_txt = f" ➔ {tot_tll:,d} tallos" if tot_tll > 0 else ""
            return (
                f"{opt['Semana_Enraizamiento_Label']} "
                f"(Siembra {opt['Semana_Siembra_Label']} ➔ Cosecha {opt.get('Semana_Cosecha_Label', '')} | {opt['Temporada']}) — "
                f"{opt['Total_Esquejes']:,d} esq.{tll_txt} ({opt['Total_Bandejas_112']:,d} band.{cam_txt})"
            )

        col_sem, col_mod, col_cap = st.columns([2.0, 1.0, 1.0])
        with col_sem:
            semana_sel = st.selectbox(
                "Semana de enraizamiento a programar:",
                options=semanas_disp,
                index=default_idx,
                format_func=format_semana,
                help="Semana en la que ingresa el material vegetal a las camas de nebulización en propagación."
            )
        with col_mod:
            modelo_sel = st.selectbox(
                "Modelo operativo:",
                options=["⭐ Plan Operativo Aprobado S&OP", "📋 Base Histórica Plataforma"],
                index=0,
                help="El Plan Operativo Aprobado sincroniza directamente con el pedido aprobado de S&OP."
            )
            if "Base Histórica" in modelo_sel:
                modo_plan = "plataforma_base"

        with col_cap:
            base_cap_sel = st.selectbox(
                "Capacidad Camas:",
                options=[
                    "🏗️ Capacidad Física por Bloque",
                    "🚜 Promedio Ponderado Finca",
                    "📦 Estándar Fijo (5,200 esq/cama)"
                ],
                index=0,
                help="Ajusta el enraizamiento respetando las dimensiones agronómicas del bloque de destino."
            )
            if "Capacidad Física" in base_cap_sel:
                base_capacidad = "bloque"
            elif "Promedio Ponderado" in base_cap_sel:
                base_capacidad = "finca"
            else:
                base_capacidad = "std_5200"

        if semana_sel:
            st.caption(
                f"🌱 **Programa Operativo Semana {semana_sel['Semana_Enraizamiento_Label']}:** "
                f"Siembra en campo: **{semana_sel['Semana_Siembra_Label']}** (3 sem en banco) • "
                f"Cosecha estimada: **{semana_sel.get('Semana_Cosecha_Label', '')}** (Temporada: **{semana_sel['Temporada']}**) • "
                f"Total programado: **{semana_sel['Total_Esquejes']:,d} esquejes** ({semana_sel['Total_Bandejas_112']:,d} bandejas 112, {int(round(semana_sel['Total_Camas'])):,d} camas completas)."
            )

    # Parámetros operativos de cuadrilla (inicialización reactiva en session_state)
    if "cuadrilla_rend_fijo" not in st.session_state:
        st.session_state["cuadrilla_rend_fijo"] = 700
    if "cuadrilla_rend_refuerzo" not in st.session_state:
        st.session_state["cuadrilla_rend_refuerzo"] = 500
    if "cuadrilla_rend_aprendizaje" not in st.session_state:
        st.session_state["cuadrilla_rend_aprendizaje"] = 350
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
    bal_sem = mano_obra.get('balance_semanal_operarios', 0)
    
    if bal_sem >= 0:
        badge_estado_txt = "Cubierta"
        badge_bg = "#ECFDF5"
        badge_col = "#047857"
        bar_col = "#047857"
    elif bal_sem >= -1.0:
        badge_estado_txt = "Ajustada"
        badge_bg = "#FEF3C7"
        badge_col = "#B45309"
        bar_col = "#D97706"
    else:
        badge_estado_txt = f"Sobrecarga (+{abs(bal_sem):.0f})"
        badge_bg = "#FEE2E2"
        badge_col = "#DC2626"
        bar_col = "#DC2626"

    # Métricas de Inventario de la Semana para visual rápida inmediata
    session_key_inv = f"df_inv_recepcion_{cod_sem}"
    df_inv_kpi = st.session_state.get(session_key_inv)
    if df_inv_kpi is None or df_inv_kpi.empty:
        df_inv_kpi = df_inv_guardado if (df_inv_guardado is not None and not df_inv_guardado.empty) else precargar_inventario_desde_plano(res_plano)

    tot_inv_req = int(pd.to_numeric(df_inv_kpi.get('Esquejes_Requeridos', 0), errors='coerce').fillna(0).sum()) if df_inv_kpi is not None and not df_inv_kpi.empty else tot_esq
    tot_inv_cf = int(pd.to_numeric(df_inv_kpi.get('Stock_Cuarto_Frio', 0), errors='coerce').fillna(0).sum()) if df_inv_kpi is not None and not df_inv_kpi.empty else 0
    tot_inv_rec = int(pd.to_numeric(df_inv_kpi.get('Esquejes_Recepcion', 0), errors='coerce').fillna(0).sum()) if df_inv_kpi is not None and not df_inv_kpi.empty else 0
    tot_inv_bajas = int(pd.to_numeric(df_inv_kpi.get('Bajas_Descartes', 0), errors='coerce').fillna(0).sum()) if df_inv_kpi is not None and not df_inv_kpi.empty else 0
    tot_inv_disp = int(pd.to_numeric(df_inv_kpi.get('Total_Disponible', tot_inv_cf + tot_inv_rec - tot_inv_bajas), errors='coerce').fillna(0).sum()) if df_inv_kpi is not None and not df_inv_kpi.empty else (tot_inv_cf + tot_inv_rec - tot_inv_bajas)
    
    base_req = tot_inv_req if tot_inv_req > 0 else tot_esq
    tot_inv_saldo = tot_inv_disp - base_req
    cob_inv_pct = round((tot_inv_disp / base_req * 100.0), 1) if base_req > 0 else 100.0

    if tot_inv_disp == 0 and tot_inv_cf == 0 and tot_inv_rec == 0:
        badge_inv_txt = "Pendiente Ingreso"
        badge_inv_bg = "#FEE2E2"
        badge_inv_col = "#DC2626"
        bar_inv_col = "#DC2626"
        bar_inv_pct = 0.0
    elif cob_inv_pct >= 100.0:
        badge_inv_txt = f"{cob_inv_pct:.0f}% Cubierto"
        badge_inv_bg = "#ECFDF5"
        badge_inv_col = "#047857"
        bar_inv_col = "#047857"
        bar_inv_pct = 100.0
    elif cob_inv_pct >= 90.0:
        badge_inv_txt = f"{cob_inv_pct:.0f}% Cobertura"
        badge_inv_bg = "#FEF3C7"
        badge_inv_col = "#B45309"
        bar_inv_col = "#D97706"
        bar_inv_pct = cob_inv_pct
    else:
        badge_inv_txt = f"{cob_inv_pct:.0f}% Déficit"
        badge_inv_bg = "#FEE2E2"
        badge_inv_col = "#DC2626"
        bar_inv_col = "#DC2626"
        bar_inv_pct = cob_inv_pct

        # =========================================================================
    # FLUJO OPERATIVO GUIADO EN 4 PASOS
    # =========================================================================
    tab_inventario, tab_plano, tab_ejecutado, tab_historico = st.tabs([
        "📦 1. Recepción e Inventario",
        "📋 2. Plano Operativo Semanal",
        "✅ 3. Registro de Ejecutado Real",
        "📜 4. Histórico y Trazabilidad"
    ])

    # -------------------------------------------------------------------------
    # PASO 1: CONTROL DE RECEPCIÓN E INVENTARIO (LUNES AM)
    # -------------------------------------------------------------------------
    with tab_inventario:
        col_inv_head1, col_inv_head2 = st.columns([2.5, 1.5], vertical_alignment="bottom")
        with col_inv_head1:
            st.subheader("📦 1. Control de Recepción de Material Vegetal y Cuarto Frío")
        with col_inv_head2:
            modo_edicion_inv = st.toggle("✏️ Habilitar Modo Edición / Registro", value=False, key=f"toggle_edit_inv_{cod_sem}")

        # 4 Tarjetas Ejecutivas de Inventario Fiori Horizon (122px)
        inv_k1, inv_k2, inv_k3, inv_k4 = st.columns(4)
        with inv_k1:
            with st.container(border=True):
                st.markdown(f"""
                <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                    <div style="display: flex; justify-content: space-between; align-items: center;">
                        <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">📋 Material Requerido</span>
                        <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #E8F4FD; color: #0057D2;">Meta Plano</span>
                    </div>
                    <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                        {base_req:,d} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">esq. prog.</small>
                    </div>
                    <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                        <div style="width: 100%; height: 100%; background-color: #0057D2; border-radius: 3px;"></div>
                    </div>
                    <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                        Semana: <b>{semana_sel['Semana_Enraizamiento_Label']}</b> (Siembra: {semana_sel['Semana_Siembra_Label']})
                    </div>
                </div>
                """, unsafe_allow_html=True)

        with inv_k2:
            with st.container(border=True):
                st.markdown(f"""
                <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                    <div style="display: flex; justify-content: space-between; align-items: center;">
                        <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">❄️ Stock Cuarto Frío</span>
                        <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #F1F5F9; color: #475569;">Lunes AM</span>
                    </div>
                    <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                        {tot_inv_cf:,d} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">esquejes</small>
                    </div>
                    <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                        <div style="width: {min(100.0, (tot_inv_cf / base_req * 100.0) if base_req > 0 else 0):.1f}%; height: 100%; background-color: #64748B; border-radius: 3px;"></div>
                    </div>
                    <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                        Remanente previo en cámara fría
                    </div>
                </div>
                """, unsafe_allow_html=True)

        with inv_k3:
            with st.container(border=True):
                st.markdown(f"""
                <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                    <div style="display: flex; justify-content: space-between; align-items: center;">
                        <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🚚 Recepción Lunes</span>
                        <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #ECFDF5; color: #047857;">Propagación</span>
                    </div>
                    <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                        {tot_inv_rec:,d} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">esquejes</small>
                    </div>
                    <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                        <div style="width: {min(100.0, (tot_inv_rec / base_req * 100.0) if base_req > 0 else 0):.1f}%; height: 100%; background-color: #047857; border-radius: 3px;"></div>
                    </div>
                    <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                        Bajas / Mermas: <b>-{tot_inv_bajas:,d} esq.</b>
                    </div>
                </div>
                """, unsafe_allow_html=True)

        with inv_k4:
            with st.container(border=True):
                st.markdown(f"""
                <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                    <div style="display: flex; justify-content: space-between; align-items: center;">
                        <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">⚖️ Saldo Neto y Cobertura</span>
                        <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: {badge_inv_bg}; color: {badge_inv_col};">{badge_inv_txt}</span>
                    </div>
                    <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                        {tot_inv_disp:,d} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">esquejes disp.</small>
                    </div>
                    <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                        <div style="width: {min(100.0, max(0.0, bar_inv_pct))}%; height: 100%; background-color: {bar_inv_col}; border-radius: 3px;"></div>
                    </div>
                    <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                        Balance vs Plano: <b>{tot_inv_saldo:+d} esq.</b> ({cob_inv_pct:.1f}% cob.)
                    </div>
                </div>
                """, unsafe_allow_html=True)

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
            if 'Compensacion_Volumen' in df_inv.columns:
                tot_comp_vol = int(df_inv['Compensacion_Volumen'].abs().sum() // 2)
                if tot_comp_vol > 0:
                    st.info(f"🤖 **Compensación Automática Activa:** El sistema verificó diferencias en recepción y ajustó automáticamente **{tot_comp_vol:,d} esquejes** en módulos de camas completas (5,200) respetando Flor y Color.")
            st.caption("🔒 **Modo Protegido (Lectura Oficial):** Vista Fiori Horizon protegida contra ediciones accidentales. Activa el interruptor superior para ingresar recepción, mermas o existencias.")
            
            df_inv_ren = df_inv[cols_inv_avail].rename(columns={
                'Flor': 'Flor',
                'Color': 'Color',
                'Variedad': 'Variedad',
                'Esquejes_Requeridos': 'Programado Plano',
                'Stock_Cuarto_Frio': 'Stock Cuarto Frío',
                'Esquejes_Recepcion': 'Recibido Lunes',
                'Bajas_Descartes': 'Pérdidas / Bajas',
                'Total_Disponible': 'Total Disponible',
                'Diferencia_Saldo': 'Diferencia vs Plano',
                'Compensacion_Volumen': 'Compensación (+/-)',
                'Reprogramado_Siguiente_Semana': 'Reprog. (+1w)',
                'Estado_Disponibilidad': 'Estado'
            })
            render_fiori_table_html(df_inv_ren, max_height="480px")

            col_exp1, col_exp2 = st.columns([1.5, 2.5])
            with col_exp1:
                excel_inv_bytes = io.BytesIO()
                with pd.ExcelWriter(excel_inv_bytes, engine='openpyxl') as wr:
                    df_inv.to_excel(wr, index=False, sheet_name='Inventario_Recepcion')
                st.download_button(
                    label="📥 Exportar Inventario a Excel",
                    data=excel_inv_bytes.getvalue(),
                    file_name=f"Inventario_Recepcion_{cod_sem}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    width="stretch"
                )

        # MODO EDICIÓN / CAPTURA ACTIVA (ST.DATA_EDITOR)
        else:
            st.caption("✏️ **Modo Edición Activo:** Modifica directamente el Stock en Cuarto Frío, Recepción y Bajas. Al terminar, pulsa **Guardar Recepción**.")

            # Barra de herramientas superior
            c_inv_top1, c_inv_top2 = st.columns([1.5, 3.5])
            with c_inv_top1:
                btn_reset_inv = st.button("🔄 Recargar Valores del Plano", key="btn_reset_inv", width="stretch", help="Restaura la planilla teórica del plano semanal.")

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
                    num_rows="dynamic",
                    width="stretch",
                    hide_index=True,
                    column_config={
                        "Flor": st.column_config.TextColumn("Flor", disabled=True),
                        "Color": st.column_config.TextColumn("Color", disabled=True),
                        "Variedad": st.column_config.SelectboxColumn("Variedad", options=lista_opciones_inv, required=True),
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

                st.caption("ℹ️ *Ingresa las cantidades recibidas, existencias o bajas. Al guardar, el sistema verificará automáticamente las diferencias y aplicará la compensación en camas completas (5,200 esq.):*")
                btn_guardar_inv = st.form_submit_button("💾 Guardar Recepción e Inventario (Compensación Automática)", type="primary", width="stretch")

            if btn_reset_inv:
                st.session_state[session_key_inv] = precargar_inventario_desde_plano(res_plano)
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
                    exito_save = guardar_inventario_recepcion(df_final, semana_enraizamiento=cod_sem)
                    if exito_save:
                        if fue_compensado:
                            st.toast("✅ Inventario guardado y compensación de camas generada automáticamente.")
                            st.success(f"✅ Recepción e inventario guardados para la semana {cod_sem}. El sistema verificó la necesidad y compensó automáticamente en módulos de camas completas (5,200 esq.).")
                        else:
                            st.toast("✅ Inventario y recepción guardados exitosamente.")
                            st.success(f"✅ Recepción e inventario guardados para la semana {cod_sem}.")
                        st.rerun()
                    else:
                        st.error("Error al guardar inventario de recepción.")


    # -------------------------------------------------------------------------
    # PASO 2: PLANO OPERATIVO SEMANAL
    # -------------------------------------------------------------------------
    with tab_plano:
        st.subheader("📋 2. Plano Operativo Semanal de Clavado por Lote y Variedad")

    # =========================================================================
        # 4 TARJETAS TOP KPI HORIZON (ESTÁNDAR EJECUTIVO FIORI HORIZON 122px)
        # =========================================================================
        kpi_col1, kpi_col2, kpi_col3, kpi_col4 = st.columns(4)
        with kpi_col1:
            with st.container(border=True):
                st.markdown(f"""
                <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                    <div style="display: flex; justify-content: space-between; align-items: center;">
                        <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🌱 Programa Semanal</span>
                        <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: {badge_inv_bg}; color: {badge_inv_col};">{badge_inv_txt}</span>
                    </div>
                    <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                        {base_req:,d} <small style="font-size: 0.74rem; font-weight: 500; color: #64748B;">prog. / {tot_inv_disp:,d} disp.</small>
                    </div>
                    <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                        <div style="width: {min(100.0, max(0.0, bar_inv_pct))}%; height: 100%; background-color: {bar_inv_col}; border-radius: 3px;"></div>
                    </div>
                    <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;" title="Programa de la semana: {base_req:,d} esq. | Material total disponible: {tot_inv_disp:,d} esq. | Saldo: {tot_inv_saldo:+,d} esq. | Frío: {tot_inv_cf:,d} | Rec: {tot_inv_rec:,d}">
                        Saldo disponible: <b>{tot_inv_saldo:+,d} esq.</b> • Frío: {tot_inv_cf:,d} + Rec: {tot_inv_rec:,d}
                    </div>
                </div>
                """, unsafe_allow_html=True)

        with kpi_col2:
            with st.container(border=True):
                st.markdown(f"""
                <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                    <div style="display: flex; justify-content: space-between; align-items: center;">
                        <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">📥 Bandejas Estandarizadas</span>
                        <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #ECFDF5; color: #047857;">112 Cavidades</span>
                    </div>
                    <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                        {tot_ban:,d} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">bandejas</small>
                    </div>
                    <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                        <div style="width: 100%; height: 100%; background-color: #047857; border-radius: 3px;"></div>
                    </div>
                    <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                        Rendimiento: <b>~{kpis.get('rendimiento_ponderado', 700):,.0f} esq/h</b>
                    </div>
                </div>
                """, unsafe_allow_html=True)

        with kpi_col3:
            with st.container(border=True):
                st.markdown(f"""
                <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                    <div style="display: flex; justify-content: space-between; align-items: center;">
                        <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🛏️ Camas Equivalentes</span>
                        <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #F1F5F9; color: #475569;">5,200 / Cama</span>
                    </div>
                    <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                        {int(round(tot_cam)):,d} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">camas</small>
                    </div>
                    <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                        <div style="width: 100%; height: 100%; background-color: #64748B; border-radius: 3px;"></div>
                    </div>
                    <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                        Siembra en campo: <b>{semana_sel['Semana_Siembra_Label']}</b> (3 sem banco)
                    </div>
                </div>
                """, unsafe_allow_html=True)

        with kpi_col4:
            with st.container(border=True):
                st.markdown(f"""
                <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                    <div style="display: flex; justify-content: space-between; align-items: center;">
                        <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">👥 Dotación de Cuadrilla</span>
                        <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: {badge_bg}; color: {badge_col};">{badge_estado_txt}</span>
                    </div>
                    <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                        {tot_op_fijos} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">Operarios</small>
                    </div>
                    <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                        <div style="width: 100%; height: 100%; background-color: {bar_col}; border-radius: 3px;"></div>
                    </div>
                    <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                        Carga: <b>{kpis.get('horas_requeridas', 0):.1f}h req</b> / {kpis.get('horas_disponibles', 0):.1f}h disp
                    </div>
                </div>
                """, unsafe_allow_html=True)




        with st.expander("⚙️ Configuración de Cuadrilla y Rendimientos de Clavado", expanded=False):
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

        es_plano_ajustado = res_plano.get('es_ajustado_inventario', False)
        if es_plano_ajustado:
            st.caption("⚡ **Plano sincronizado con Inventario Real:** Incluye compensaciones en camas completas (5,200).")

        # Botones de Descarga en barra superior
        col_btn1, col_btn2, col_spacer = st.columns([1.5, 1.5, 3])
        pdf_bytes = generar_pdf_plano_enraizamiento(res_plano)
        label_pdf = "📥 Descargar Plano en PDF"

        with col_btn1:
            st.download_button(
                label=label_pdf,
                data=pdf_bytes,
                file_name=f"Plano_Enraizamiento_{res_plano['semana_enraizamiento_label']}.pdf",
                mime="application/pdf",
                type="primary",
                help="Descarga el plano en formato horizontal con firmas y casillas de control para entregar a propagación."
            )

        excel_buffer = io.BytesIO()
        with pd.ExcelWriter(excel_buffer, engine='openpyxl') as writer:
            df_detallado.to_excel(writer, index=False, sheet_name='Plano_Enraizamiento')
            df_res_dia.to_excel(writer, index=False, sheet_name='Resumen_Diario')
        with col_btn2:
            st.download_button(
                label="📊 Descargar Plano en Excel",
                data=excel_buffer.getvalue(),
                file_name=f"Plano_Enraizamiento_{res_plano['semana_enraizamiento_label']}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                type="secondary",
                help="Descarga la data detallada y resumen diario en formato Excel."
            )

        # Filtros rápidos
        c_f1, c_f2 = st.columns(2)
        with c_f1:
            flores_disp = sorted(df_detallado['Flor'].unique()) if not df_detallado.empty else []
            filtro_flor = st.multiselect("Filtrar por tipo de flor:", options=flores_disp, default=[], placeholder="Todas las flores")
        with c_f2:
            dias_disp = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado"]
            filtro_dias = st.multiselect("Filtrar por día programado:", options=dias_disp, default=[], placeholder="Todos los días")

        df_display = df_detallado.copy()
        if filtro_flor and not df_display.empty:
            df_display = df_display[df_display['Flor'].isin(filtro_flor)]
        if filtro_dias and not df_display.empty:
            df_display = df_display[df_display['Dia_Programado'].isin(filtro_dias)]

        if not df_display.empty:
            df_display['Destino'] = df_display.apply(
                lambda r: f"S{str(r.get('Semana_Siembra','')).replace('S','')} ➔ S{str(r.get('Semana_Cosecha','')).replace('S','')}", axis=1
            )
            df_display['Camas_Enteras'] = df_display['Camas_Campo'].apply(lambda x: int(round(x)) if pd.notnull(x) else 0)

            cols_tabla_8 = [
                "Dia_Programado", "Flor", "Color", "Variedad",
                "Esquejes", "Bandejas_112", "Camas_Enteras", "Destino"
            ]

            row_tot = {
                "Dia_Programado": "TOTAL GENERAL",
                "Flor": "-",
                "Color": "-",
                "Variedad": f"{len(df_display)} Variedades",
                "Esquejes": int(df_display['Esquejes'].sum()),
                "Bandejas_112": int(df_display['Bandejas_112'].sum()),
                "Camas_Enteras": int(df_display['Camas_Enteras'].sum()),
                "Destino": f"{semana_sel['Temporada']}"
            }
            df_tabla_final = pd.concat([df_display[cols_tabla_8], pd.DataFrame([row_tot])], ignore_index=True)

            df_tabla_ren = df_tabla_final.rename(columns={
                "Dia_Programado": "Día Clavado",
                "Flor": "Flor",
                "Color": "Color",
                "Variedad": "Variedad",
                "Esquejes": "Esquejes a Clavar",
                "Bandejas_112": "Bandejas (112)",
                "Camas_Enteras": "Camas (5,200)",
                "Destino": "Destino (Siembra ➔ Cosecha)"
            })
            render_fiori_table_html(df_tabla_ren, max_height="480px")

        # SUB-RESUMEN INTEGRADO: DISTRIBUCIÓN DIARIA Y CUADRILLA
        st.divider()
        st.markdown("#### ⏱️ Distribución Diaria de Clavado y Cuadrilla Semanal")
        st.caption("Nivelación de jornadas efectivas (46.5h semanales, deduciendo 30 min de almuerzo L-V). Concentra el pico de corte los jueves.")

        if not df_res_dia.empty:
            cols_dia_disp = [
                "Dia", "Horas_Jornada", "Total_Esquejes", "Bandejas (112)",
                "% Semana", "Horas Requeridas", "Operarios Requeridos", "Estado"
            ]
            cols_dia_avail = [c for c in cols_dia_disp if c in df_res_dia.columns]
            df_dia_ren = df_res_dia[cols_dia_avail].rename(columns={
                "Dia": "Día",
                "Horas_Jornada": "Horas Efectivas",
                "Total_Esquejes": "Esquejes Día",
                "Bandejas (112)": "Bandejas Día",
                "% Semana": "% del Total",
                "Horas Requeridas": "Horas Req.",
                "Operarios Requeridos": "Op. Requeridos",
                "Estado": "Capacidad"
            })
            render_fiori_table_html(df_dia_ren, max_height="300px")


    # -------------------------------------------------------------------------
    # PESTAÑA 3: REGISTRO DE EJECUTADO REAL
    # -------------------------------------------------------------------------
    with tab_ejecutado:
        col_ej_head1, col_ej_head2 = st.columns([2.5, 1.5], vertical_alignment="bottom")
        with col_ej_head1:
            st.subheader("✅ Registro y Cumplimiento de Clavado Real")
        with col_ej_head2:
            if st.session_state.pop("cerrar_edicion_ejec", False):
                st.session_state[f"toggle_edit_ejec_{cod_sem}"] = False
            modo_edicion_ejec = st.toggle("✏️ Habilitar Modo Edición / Captura", value=False, key=f"toggle_edit_ejec_{cod_sem}")

        session_key_ejec = f"df_ejec_real_{cod_sem}"
        df_ej_guardado = cargar_ejecucion_real(cod_sem)
        tiene_guardado = df_ej_guardado is not None and not df_ej_guardado.empty and (
            (df_ej_guardado.get('Bandejas_Reales', pd.Series(0)).fillna(0).astype(int) > 0).any() or
            (df_ej_guardado.get('Esquejes_Reales', pd.Series(0)).fillna(0).astype(int) > 0).any()
        )

        if not modo_edicion_ejec:
            if tiene_guardado:
                st.session_state[session_key_ejec] = df_ej_guardado
            elif session_key_ejec not in st.session_state:
                st.session_state[session_key_ejec] = precargar_ejecucion_desde_plano(res_plano)
        else:
            if session_key_ejec not in st.session_state:
                if tiene_guardado:
                    st.session_state[session_key_ejec] = df_ej_guardado
                else:
                    st.session_state[session_key_ejec] = precargar_ejecucion_desde_plano(res_plano)
            else:
                curr_df_ss = st.session_state[session_key_ejec]
                ss_tot_real = int(pd.to_numeric(curr_df_ss.get('Bandejas_Reales', 0), errors='coerce').fillna(0).sum()) + int(pd.to_numeric(curr_df_ss.get('Esquejes_Reales', 0), errors='coerce').fillna(0).sum())
                if tiene_guardado and ss_tot_real == 0:
                    st.session_state[session_key_ejec] = df_ej_guardado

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
                return "🔴 Pendiente"
            elif c_pct >= 99.0:
                return "🟢 Completo"
            else:
                return f"🟡 Parcial ({c_pct:.0f}%)"

        df_ejec['Estado'] = df_ejec.apply(_calc_estado_ejec, axis=1)

        cols_ej_show = [
            'Dia_Clavado', 'Flor', 'Color', 'Variedad', 'Bandejas_Programadas',
            'Bandejas_Reales', 'Esquejes_Reales', 'Cumplimiento_Pct', 'Estado', 'Observaciones'
        ]
        cols_ej_avail = [c for c in cols_ej_show if c in df_ejec.columns]

        # Métricas analíticas de Cierre y Cumplimiento de Ejecución
        tot_req_ej = int(pd.to_numeric(df_ejec.get('Esquejes_Programados', 0), errors='coerce').fillna(0).sum()) if df_ejec is not None and not df_ejec.empty else tot_esq
        tot_real_esq = int(pd.to_numeric(df_ejec.get('Esquejes_Reales', 0), errors='coerce').fillna(0).sum()) if df_ejec is not None and not df_ejec.empty else 0
        tot_ban_prog = int(pd.to_numeric(df_ejec.get('Bandejas_Programadas', 0), errors='coerce').fillna(0).sum()) if df_ejec is not None and not df_ejec.empty else tot_ban
        tot_ban_real = int(pd.to_numeric(df_ejec.get('Bandejas_Reales', 0), errors='coerce').fillna(0).sum()) if df_ejec is not None and not df_ejec.empty else int(round(tot_real_esq / 112.0))
        tot_cam_real = (tot_real_esq / 5200.0) if tot_real_esq > 0 else 0.0

        saldo_ejec = tot_real_esq - tot_req_ej
        cumpl_pct = round((tot_real_esq / tot_req_ej * 100.0), 1) if tot_req_ej > 0 else (100.0 if tot_real_esq > 0 else 0.0)

        if tot_real_esq == 0:
            badge_ej_txt = "Pendiente Clavado"
            badge_ej_bg = "#FEE2E2"
            badge_ej_col = "#DC2626"
            bar_ej_col = "#DC2626"
            bar_ej_pct = 0.0
        elif cumpl_pct >= 99.0:
            badge_ej_txt = f"{cumpl_pct:.1f}% Cumplido"
            badge_ej_bg = "#ECFDF5"
            badge_ej_col = "#047857"
            bar_ej_col = "#047857"
            bar_ej_pct = min(100.0, cumpl_pct)
        elif cumpl_pct >= 90.0:
            badge_ej_txt = f"{cumpl_pct:.1f}% Ajustado"
            badge_ej_bg = "#FEF3C7"
            badge_ej_col = "#B45309"
            bar_ej_col = "#D97706"
            bar_ej_pct = cumpl_pct
        else:
            badge_ej_txt = f"{cumpl_pct:.1f}% Déficit"
            badge_ej_bg = "#FEE2E2"
            badge_ej_col = "#DC2626"
            bar_ej_col = "#DC2626"
            bar_ej_pct = cumpl_pct

        saldo_camara_remanente = max(0, tot_inv_disp - tot_real_esq)
        pct_aprov = round((tot_real_esq / tot_inv_disp * 100.0), 1) if tot_inv_disp > 0 else 100.0

        # Verificar si la semana ya fue aprobada y conciliada oficialmente
        semana_aprobada = False
        if not df_inv.empty and 'Estado_Aprobacion' in df_inv.columns:
            semana_aprobada = bool((df_inv['Estado_Aprobacion'].astype(str).str.contains("Aprobado", case=False, na=False)).any())

        # 4 Tarjetas Ejecutivas de Cumplimiento Fiori Horizon (122px)
        ej_k1, ej_k2, ej_k3, ej_k4 = st.columns(4)
        with ej_k1:
            with st.container(border=True):
                st.markdown(f"""
                <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                    <div style="display: flex; justify-content: space-between; align-items: center;">
                        <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">📋 Meta Programada</span>
                        <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #E8F4FD; color: #0057D2;">Plano S&OP</span>
                    </div>
                    <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                        {tot_req_ej:,d} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">esq. meta</small>
                    </div>
                    <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                        <div style="width: 100%; height: 100%; background-color: #0057D2; border-radius: 3px;"></div>
                    </div>
                    <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                        Semana: <b>{semana_sel['Semana_Enraizamiento_Label']}</b> • {tot_ban_prog:,d} ban. prog.
                    </div>
                </div>
                """, unsafe_allow_html=True)

        with ej_k2:
            with st.container(border=True):
                st.markdown(f"""
                <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                    <div style="display: flex; justify-content: space-between; align-items: center;">
                        <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">⚡ Clavado Real</span>
                        <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #ECFDF5; color: #047857;">Ejecutado</span>
                    </div>
                    <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                        {tot_real_esq:,d} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">esq. reales</small>
                    </div>
                    <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                        <div style="width: {min(100.0, max(0.0, bar_ej_pct))}%; height: 100%; background-color: #047857; border-radius: 3px;"></div>
                    </div>
                    <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                        {tot_ban_real:,d} bandejas clavadas • <b>{tot_cam_real:.1f} camas</b>
                    </div>
                </div>
                """, unsafe_allow_html=True)

        with ej_k3:
            with st.container(border=True):
                st.markdown(f"""
                <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                    <div style="display: flex; justify-content: space-between; align-items: center;">
                        <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🎯 Cumplimiento de Meta</span>
                        <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: {badge_ej_bg}; color: {badge_ej_col};">{badge_ej_txt}</span>
                    </div>
                    <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                        {cumpl_pct:.1f}% <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">alcanzado</small>
                    </div>
                    <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                        <div style="width: {min(100.0, max(0.0, bar_ej_pct))}%; height: 100%; background-color: {bar_ej_col}; border-radius: 3px;"></div>
                    </div>
                    <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                        Diferencia: <b>{saldo_ejec:+d} esq.</b> vs meta plano
                    </div>
                </div>
                """, unsafe_allow_html=True)

        with ej_k4:
            with st.container(border=True):
                st.markdown(f"""
                <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                    <div style="display: flex; justify-content: space-between; align-items: center;">
                        <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">⚖️ Aprovechamiento</span>
                        <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #F1F5F9; color: #475569;">{pct_aprov:.0f}% Usado</span>
                    </div>
                    <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                        {tot_real_esq:,d} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">/ {tot_inv_disp:,d} disp.</small>
                    </div>
                    <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                        <div style="width: {min(100.0, max(0.0, pct_aprov))}%; height: 100%; background-color: #0284C7; border-radius: 3px;"></div>
                    </div>
                    <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                        Remanente cámara fría: <b>+{saldo_camara_remanente:,d} esq.</b>
                    </div>
                </div>
                """, unsafe_allow_html=True)

        # MODO PROTEGIDO (TABLA FIORI HORIZON ELEGANTE)
        if not modo_edicion_ejec:
            if semana_aprobada:
                st.success("🔒 **Semana Oficialmente Aprobada y Conciliada:** El clavado real ya fue registrado y descontado del inventario de cuarto frío.")
            else:
                st.caption("🔒 **Modo Protegido (Lectura Oficial):** Cumplimiento registrado en propagación. Activa el interruptor superior para registrar o modificar el clavado.")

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
            render_fiori_table_html(df_ejec_ren, max_height="480px")

            col_ap1, col_ap2 = st.columns([2.0, 1.2])
            with col_ap1:
                btn_aprob_label = "🔒 Volver a Conciliar y Guardar Aprobación" if semana_aprobada else "🔒 Aprobar Semana y Descontar Inventario"
                btn_aprob_type = "secondary" if semana_aprobada else "primary"
                btn_aprob_ejec = st.button(btn_aprob_label, type=btn_aprob_type, key="btn_aprob_ejec_locked", width="stretch")
            with col_ap2:
                excel_ej_bytes = io.BytesIO()
                with pd.ExcelWriter(excel_ej_bytes, engine='openpyxl') as wr:
                    df_ejec.to_excel(wr, index=False, sheet_name='Ejecucion_Real')
                st.download_button(
                    label="📥 Exportar Ejecución a Excel",
                    data=excel_ej_bytes.getvalue(),
                    file_name=f"Ejecucion_Real_{cod_sem}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    width="stretch"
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
                    st.success(res_aprob.get("mensaje", "Semana aprobada y descontada de cuarto frío exitosamente."))
                    st.toast("🔒 Semana aprobada y descontada.")
                    st.rerun()
                else:
                    st.warning(res_aprob.get("mensaje", "No se pudo completar la aprobación."))

        # MODO EDICIÓN / CAPTURA ACTIVA (ST.DATA_EDITOR)
        else:
            st.caption("✏️ **Modo Edición Activo:** Ingresa directamente las **Bandejas Clavadas Reales** por variedad. Al terminar, pulsa **Guardar Ejecución Real** o **Aprobar Semana y Descontar Inventario**.")

            # Carga masiva opcional desde Excel (para migración histórica)
            with st.expander("📤 Carga Masiva de Ejecución Real desde Excel (Archivo Histórico)", expanded=False):
                up_ejec_file = st.file_uploader("Seleccionar Excel de ejecución:", type=["xlsx", "xls"], key="up_ejec_rapido")
                if up_ejec_file is not None:
                    if st.button("Procesar Archivo Masivo", type="primary", key="btn_proc_up_ejec"):
                        df_up = pd.read_excel(up_ejec_file)
                        res_c = procesar_carga_masiva_ejecucion(df_up, db)
                        if res_c.get("exito"):
                            st.session_state.pop(session_key_ejec, None)
                            st.toast("✅ Ejecución masiva incorporada exitosamente.")
                            st.rerun()

            # Herramientas superiores
            col_ej_top1, col_ej_top2 = st.columns([1.5, 3.5])
            with col_ej_top1:
                btn_reload_ejec = st.button("🔄 Recargar desde Plano", key="btn_reload_ejec", width="stretch", help="Restaura la programación teórica de clavado del plano semanal.")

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

                st.caption("ℹ️ *Ingresa todas las bandejas clavadas con total fluidez. La página se actualizará y guardará una sola vez al confirmar:*")
                col_ej_btn1, col_ej_btn2 = st.columns([1.5, 2.0])
                with col_ej_btn1:
                    btn_guardar_ejec = st.form_submit_button("💾 Guardar Ejecución Real", type="primary", width="stretch")
                with col_ej_btn2:
                    btn_aprob_ejec_edit = st.form_submit_button("🔒 Aprobar Semana y Descontar Inventario", type="secondary", width="stretch")

            if btn_reload_ejec:
                st.session_state[session_key_ejec] = precargar_ejecucion_desde_plano(res_plano)
                st.rerun()

            if btn_guardar_ejec:
                if df_ejec_editado is not None and not df_ejec_editado.empty:
                    df_to_save_ej = df_ejec_editado.copy()
                    b_ser = pd.to_numeric(df_to_save_ej['Bandejas_Reales'], errors='coerce').fillna(0).astype(int)
                    e_ser = pd.to_numeric(df_to_save_ej['Esquejes_Reales'], errors='coerce').fillna(0).astype(int)

                    mask_e_only = (e_ser > 0) & (b_ser == 0)
                    b_ser[mask_e_only] = (e_ser[mask_e_only] / 112.0).round().astype(int).clip(lower=1)

                    mask_b_only = (b_ser > 0) & (e_ser == 0)
                    e_ser[mask_b_only] = b_ser[mask_b_only] * 112

                    df_to_save_ej['Bandejas_Reales'] = b_ser
                    df_to_save_ej['Esquejes_Reales'] = e_ser

                    def _calc_cump_save(r):
                        p = int(pd.to_numeric(r.get('Esquejes_Programados', 0), errors='coerce') or 0)
                        re = int(pd.to_numeric(r.get('Esquejes_Reales', 0), errors='coerce') or 0)
                        if p > 0:
                            return round(re / p * 100.0, 1)
                        return 100.0 if re > 0 else 0.0

                    df_to_save_ej['Cumplimiento_Pct'] = df_to_save_ej.apply(_calc_cump_save, axis=1)

                    for idx_row in df_to_save_ej.index:
                        var_name = str(df_to_save_ej.loc[idx_row, 'Variedad']).strip().lower()
                        if var_name in mapa_variedad_db:
                            df_to_save_ej.loc[idx_row, 'Flor'] = mapa_variedad_db[var_name][0]
                            df_to_save_ej.loc[idx_row, 'Color'] = mapa_variedad_db[var_name][1]
                        cump = df_to_save_ej.loc[idx_row, 'Cumplimiento_Pct']
                        e_r = df_to_save_ej.loc[idx_row, 'Esquejes_Reales']
                        if e_r == 0:
                            df_to_save_ej.loc[idx_row, 'Estado'] = "🔴 Pendiente"
                        elif cump >= 99.0:
                            df_to_save_ej.loc[idx_row, 'Estado'] = "🟢 Completo"
                        else:
                            df_to_save_ej.loc[idx_row, 'Estado'] = f"🟡 Parcial ({cump:.0f}%)"

                    st.session_state[session_key_ejec] = df_to_save_ej
                    st.session_state.pop(f"editor_ejec_{cod_sem}", None)
                    exito_ej = guardar_ejecucion_real(df_to_save_ej, semana_enraizamiento=cod_sem)
                    if exito_ej:
                        st.toast("✅ Ejecución real de clavado guardada exitosamente.")
                        st.success(f"✅ Ejecución de clavado guardada para la semana {cod_sem}.")
                        st.rerun()
                    else:
                        st.error("Error al guardar ejecución real.")

            if btn_aprob_ejec_edit:
                if df_ejec_editado is not None and not df_ejec_editado.empty:
                    df_curr_ejec = df_ejec_editado.copy()
                    b_ser = pd.to_numeric(df_curr_ejec['Bandejas_Reales'], errors='coerce').fillna(0).astype(int)
                    e_ser = pd.to_numeric(df_curr_ejec['Esquejes_Reales'], errors='coerce').fillna(0).astype(int)

                    mask_e_only = (e_ser > 0) & (b_ser == 0)
                    b_ser[mask_e_only] = (e_ser[mask_e_only] / 112.0).round().astype(int).clip(lower=1)

                    mask_b_only = (b_ser > 0) & (e_ser == 0)
                    e_ser[mask_b_only] = b_ser[mask_b_only] * 112

                    df_curr_ejec['Bandejas_Reales'] = b_ser
                    df_curr_ejec['Esquejes_Reales'] = e_ser

                    def _calc_cump_aprob(r):
                        p = int(pd.to_numeric(r.get('Esquejes_Programados', 0), errors='coerce') or 0)
                        re = int(pd.to_numeric(r.get('Esquejes_Reales', 0), errors='coerce') or 0)
                        if p > 0:
                            return round(re / p * 100.0, 1)
                        return 100.0 if re > 0 else 0.0

                    df_curr_ejec['Cumplimiento_Pct'] = df_curr_ejec.apply(_calc_cump_aprob, axis=1)

                    for idx_row in df_curr_ejec.index:
                        var_name = str(df_curr_ejec.loc[idx_row, 'Variedad']).strip().lower()
                        if var_name in mapa_variedad_db:
                            df_curr_ejec.loc[idx_row, 'Flor'] = mapa_variedad_db[var_name][0]
                            df_curr_ejec.loc[idx_row, 'Color'] = mapa_variedad_db[var_name][1]
                        cump = df_curr_ejec.loc[idx_row, 'Cumplimiento_Pct']
                        e_r = df_curr_ejec.loc[idx_row, 'Esquejes_Reales']
                        if e_r == 0:
                            df_curr_ejec.loc[idx_row, 'Estado'] = "🔴 Pendiente"
                        elif cump >= 99.0:
                            df_curr_ejec.loc[idx_row, 'Estado'] = "🟢 Completo"
                        else:
                            df_curr_ejec.loc[idx_row, 'Estado'] = f"🟡 Parcial ({cump:.0f}%)"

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
                        st.session_state["cerrar_edicion_ejec"] = True
                        st.success(res_aprob.get("mensaje", "Semana aprobada y descontada de cuarto frío exitosamente."))
                        st.toast("✅ Semana aprobada y descontada exitosamente.")
                        st.rerun()
                    else:
                        st.warning(res_aprob.get("mensaje", "No se pudo completar la aprobación."))

            # PESTAÑA 4: HISTÓRICO Y AUDITORÍA DE ENRAIZAMIENTO
    # -------------------------------------------------------------------------
    with tab_historico:
        st.subheader("📊 Historial de Enraizamiento y Auditoría de Cierres")
        st.caption("Consulta histórica de semanas pasadas, trazabilidad completa del cultivo y corrección segura sin duplicación de registros.")

        # 1. Cargar dataset histórico según el tipo de registro seleccionado
        tipo_registro_actual = st.session_state.get("hist_tipo_registro", "📋 Cierres Semanales Consolidados (Aprobados)")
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
                tot_ban_hist = int(pd.to_numeric(df_hist_filtered.get('Bandejas_Reales', 0), errors='coerce').fillna(0).sum())
            elif "Esquejes_Clavados_Reales" in df_hist_filtered.columns:
                tot_esq_hist = int(pd.to_numeric(df_hist_filtered['Esquejes_Clavados_Reales'], errors='coerce').fillna(0).sum())
                tot_ban_hist = int(round(tot_esq_hist / 112.0))
            elif "Esquejes_Recepcion" in df_hist_filtered.columns:
                tot_esq_hist = int(pd.to_numeric(df_hist_filtered['Esquejes_Recepcion'], errors='coerce').fillna(0).sum())
                tot_ban_hist = int(pd.to_numeric(df_hist_filtered.get('Bandejas_112_Disponibles', 0), errors='coerce').fillna(0).sum())
            elif "Total_Disponible" in df_hist_filtered.columns:
                tot_esq_hist = int(pd.to_numeric(df_hist_filtered['Total_Disponible'], errors='coerce').fillna(0).sum())
                tot_ban_hist = int(round(tot_esq_hist / 112.0))

        num_sems_hist = df_hist_filtered['Semana_Enraizamiento'].nunique() if not df_hist_filtered.empty and 'Semana_Enraizamiento' in df_hist_filtered.columns else 0
        num_reg_hist = len(df_hist_filtered)

        cump_avg = 100.0
        if not df_hist_filtered.empty and 'Cumplimiento_Pct' in df_hist_filtered.columns:
            cump_series = pd.to_numeric(df_hist_filtered['Cumplimiento_Pct'], errors='coerce').dropna()
            if not cump_series.empty:
                cump_avg = round(float(cump_series.mean()), 1)

        # =========================================================================
        # 1. 4 TARJETAS TOP KPI HORIZON (ESTÁNDAR EJECUTIVO FIORI HORIZON 122px)
        # =========================================================================
        h_kpi1, h_kpi2, h_kpi3, h_kpi4 = st.columns(4)
        with h_kpi1:
            with st.container(border=True):
                st.markdown(f"""
                <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                    <div style="display: flex; justify-content: space-between; align-items: center;">
                        <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">📊 Esquejes Auditados</span>
                        <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #ECFDF5; color: #047857;">Histórico</span>
                    </div>
                    <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                        {tot_esq_hist:,d} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">esq.</small>
                    </div>
                    <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                        <div style="width: 100%; height: 100%; background-color: #047857; border-radius: 3px;"></div>
                    </div>
                    <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                        Registros: <b>{num_reg_hist} filas</b> filtradas
                    </div>
                </div>
                """, unsafe_allow_html=True)

        with h_kpi2:
            with st.container(border=True):
                st.markdown(f"""
                <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                    <div style="display: flex; justify-content: space-between; align-items: center;">
                        <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">📥 Bandejas Equivalentes</span>
                        <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #E8F4FD; color: #0057D2;">112 Cav</span>
                    </div>
                    <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                        {tot_ban_hist:,d} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">bandejas</small>
                    </div>
                    <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                        <div style="width: 100%; height: 100%; background-color: #0057D2; border-radius: 3px;"></div>
                    </div>
                    <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                        Equivalente: <b>{int(round(tot_esq_hist / 5200.0)):,d} camas</b>
                    </div>
                </div>
                """, unsafe_allow_html=True)

        with h_kpi3:
            with st.container(border=True):
                num_vars_hist = df_hist_filtered['Variedad'].nunique() if not df_hist_filtered.empty and 'Variedad' in df_hist_filtered.columns else 0
                st.markdown(f"""
                <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                    <div style="display: flex; justify-content: space-between; align-items: center;">
                        <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🌸 Variedades Distintas</span>
                        <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #F1F5F9; color: #475569;">Genética</span>
                    </div>
                    <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                        {num_vars_hist} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">variedades</small>
                    </div>
                    <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                        <div style="width: 100%; height: 100%; background-color: #64748B; border-radius: 3px;"></div>
                    </div>
                    <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                        Semanas activas: <b>{', '.join([str(s) for s in df_hist_filtered['Semana_Enraizamiento'].unique()[:3]]) if num_sems_hist > 0 else 'N/A'}</b>
                    </div>
                </div>
                """, unsafe_allow_html=True)

        with h_kpi4:
            with st.container(border=True):
                col_cump = "#047857" if cump_avg >= 98 else ("#D97706" if cump_avg >= 90 else "#DC2626")
                st.markdown(f"""
                <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                    <div style="display: flex; justify-content: space-between; align-items: center;">
                        <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🎯 Cumplimiento Promedio</span>
                        <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #FEF3C7; color: #B45309;">Ejecución</span>
                    </div>
                    <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                        {cump_avg:.1f}%
                    </div>
                    <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                        <div style="width: {min(100.0, cump_avg)}%; height: 100%; background-color: {col_cump}; border-radius: 3px;"></div>
                    </div>
                    <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                        Estado: <b>{'🟢 Excelente' if cump_avg >= 98 else ('🟡 Aceptable' if cump_avg >= 90 else '🔴 Requiere Revisión')}</b>
                    </div>
                </div>
                """, unsafe_allow_html=True)

        # =========================================================================
        # 2. FILTROS DIRECTAMENTE DEBAJO DE LAS TARJETAS
        # =========================================================================
        with st.container(border=True):
            col_t_reg, col_f_sem, col_f_var = st.columns([1.5, 1.3, 1.2])
            with col_t_reg:
                tipo_registro = st.selectbox(
                    "Tipo de Registro Histórico:",
                    [
                        "📋 Cierres Semanales Consolidados (Aprobados)",
                        "✅ Ejecución Real de Clavado (Día a Día)",
                        "📦 Control de Inventario y Recepciones Cuarto Frío"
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
            st.info("ℹ️ No se registran datos históricos en el repositorio seleccionado.")
        else:
            # Control de Edición / Corrección Retroactiva
            col_tgl_hist, col_exp_hist = st.columns([2.5, 1.5], vertical_alignment="center")
            with col_tgl_hist:
                toggle_corr_hist = st.toggle(
                    "✏️ Habilitar Modo Corrección Retroactiva",
                    key="toggle_corr_hist",
                    help="Permite ajustar o corregir valores de semanas pasadas de forma directa y segura sin duplicar registros."
                )
            with col_exp_hist:
                # Botón de Descarga Excel
                buf_hist = io.BytesIO()
                with pd.ExcelWriter(buf_hist, engine='openpyxl') as writer:
                    df_hist_filtered.to_excel(writer, index=False, sheet_name="Historico_Enraizamiento")
                st.download_button(
                    label="📥 Descargar Dataset en Excel",
                    data=buf_hist.getvalue(),
                    file_name=f"Historico_Enraizamiento_{tipo_clave}_{date.today()}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    key="btn_descarga_hist_excel",
                    width='stretch'
                )

            if not toggle_corr_hist:
                # Resumen Consolidado por Semana si se filtran 2 o más semanas
                if num_sems_hist > 1:
                    st.markdown("##### 📊 Resumen Consolidado por Grupo de Semanas")
                    
                    agg_dict = {}
                    if 'Esquejes_Reales' in df_hist_filtered.columns:
                        agg_dict['Esquejes_Reales'] = ('Esquejes_Reales', 'sum')
                    elif 'Total_Disponible' in df_hist_filtered.columns:
                        agg_dict['Total_Disponible'] = ('Total_Disponible', 'sum')
                    elif 'Esquejes_Recepcion' in df_hist_filtered.columns:
                        agg_dict['Esquejes_Recepcion'] = ('Esquejes_Recepcion', 'sum')

                    if 'Bandejas_Reales' in df_hist_filtered.columns:
                        agg_dict['Bandejas_Reales'] = ('Bandejas_Reales', 'sum')
                    
                    agg_dict['Variedades'] = ('Variedad', 'nunique')
                    
                    df_grp_sem = df_hist_filtered.groupby('Semana_Enraizamiento').agg(**agg_dict).reset_index()
                    
                    # Formato amigable de columnas
                    ren_map = {
                        'Semana_Enraizamiento': 'Semana',
                        'Esquejes_Reales': 'Esquejes Reales',
                        'Total_Disponible': 'Esquejes Disponibles',
                        'Esquejes_Recepcion': 'Esquejes Recepción',
                        'Bandejas_Reales': 'Bandejas (112)',
                        'Variedades': 'N° Variedades'
                    }
                    df_grp_ren = df_grp_sem.rename(columns=ren_map)
                    
                    # Fila de Total Grupo
                    row_tot_grp = {'Semana': 'TOTAL GRUPO'}
                    for c in df_grp_ren.columns:
                        if c != 'Semana':
                            row_tot_grp[c] = df_grp_ren[c].sum()
                    df_grp_final = pd.concat([df_grp_ren, pd.DataFrame([row_tot_grp])], ignore_index=True)
                    render_fiori_table_html(df_grp_final, max_height="220px")
                    st.divider()

                st.caption("🔒 **Modo Protegido (Solo Lectura):** Tabla Fiori Horizon auditada. Active el interruptor superior para realizar correcciones retroactivas.")
                df_hist_display = df_hist_filtered.copy()
                render_fiori_table_html(df_hist_display, max_height="520px")
            else:
                st.info("✍️ **Modo Corrección Activo:** Modifique los datos necesarios y presione 'Guardar Corrección Histórica'. El registro se actualizará de forma directa sin duplicar datos.")
                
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
                        hide_index=True
                    )

                    col_save_corr, col_cancel_corr = st.columns([1.5, 3.5])
                    with col_save_corr:
                        btn_save_corr_hist = st.form_submit_button(f"💾 Guardar Corrección Histórica (Semana {sem_target})", type="primary", width='stretch')

                if btn_save_corr_hist:
                    exito_corr = guardar_correccion_historica(
                        tipo_registro=tipo_registro,
                        df_corregido=df_corregido,
                        semana=sem_target
                    )
                    if exito_corr:
                        st.toast(f"✅ Semana {sem_target} corregida exitosamente sin duplicación.")
                        st.success(f"✅ Los cambios de la semana {sem_target} han sido guardados de forma segura en el registro histórico.")
                        st.rerun()
                    else:
                        st.error("Error al guardar la corrección histórica.")
