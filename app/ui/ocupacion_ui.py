import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from datetime import date, timedelta
from app.services.ocupacion_service import (
    inicializar_o_cargar_capacidad,
    obtener_estado_ocupacion_actual,
    calcular_ocupacion_semanal_52w,
    aplicar_nivelacion_quirurgica_picos,
    calcular_balanceo_estacional,
    SEMANA_CORTE_REDUCCION_AREA,
    AREA_PRODUCTIVA_REDUCIDA_M2,
    CAMAS_COMERCIALES_TOTALES,
    CAMAS_COMERCIALES_REDUCIDAS,
    CAMAS_POR_BLOQUE_REDUCIDAS,
    CAPACIDAD_BLOQUES_ACTUAL,
    CAPACIDAD_BLOQUES_REDUCIDA,
    META_TALLOS_M2_ANUAL,
    CICLOS_ANUALES_PROMEDIO,
)
import io
from app.ui.styles import (
    render_fiori_table_html,
    render_fiori_status_band,
    estilizar_figura_plotly,
    render_boton_exportar_erp
)
from app.services.cedula_service import (
    obtener_cedulas_inventario_vivo,
    generar_pdf_cedulas_rollo,
    generar_cedula_html_card
)
from app.ui.fiori_components import render_boton_impresion_directa


def render_ocupacion_module(db):
    """
    Módulo Ejecutivo de Ocupación de Camas y Espacio en Invernaderos (SAP Fiori Horizon).
    Modela la capacidad física instalada y la ocupación temporal de la finca a 52 semanas,
    integrando el plano de naves y camas contra el inventario vivo actual y el pedido consolidado.
    """
    # 1. Cargar o Inicializar Datos de Capacidad
    inicializar_o_cargar_capacidad(db)
    df_estado_actual = obtener_estado_ocupacion_actual(db)
    from app.core.config_provider import get_config
    cfg = get_config(db)
    sede_info = cfg.get_sede()

    # Métricas Globales
    df_comercial = df_estado_actual[df_estado_actual['Uso'] == 'Comercial']
    camas_com_tot = int(df_comercial['Camas_Capacidad'].sum())
    camas_com_occ = int(df_comercial['Camas_Ocupadas_Hoy'].sum())
    camas_com_lib = int(df_comercial['Camas_Libres_Hoy'].sum())
    lotes_com_tot = int(df_comercial['Lotes_Sembrados'].sum())
    camas_compartidas_tot = int(df_comercial['Camas_Compartidas'].sum())
    pct_com_occ = (camas_com_occ / camas_com_tot * 100.0) if camas_com_tot > 0 else 0.0

    area_com_tot = df_comercial['Area_Productiva_m2'].sum()
    area_com_occ = df_comercial['Area_Ocupada_m2'].sum()
    area_com_lib = df_comercial['Area_Libre_m2'].sum()
    pct_area_occ = (area_com_occ / area_com_tot * 100.0) if area_com_tot > 0 else 0.0

    # Desglose de bloques con camas libres para pie de tarjeta
    bloques_libres_list = df_comercial[df_comercial['Camas_Libres_Hoy'] > 0]
    if not bloques_libres_list.empty:
        desglose_lib_str = ", ".join([f"B{r['Bloque']} ({int(r['Camas_Libres_Hoy'])})" for _, r in bloques_libres_list.iterrows()])
    else:
        desglose_lib_str = "0 camas libres"

    # =========================================================================
    # 4 MINI-TARJETAS EJECUTIVAS FIORI HORIZON (ESTÁNDAR UNIFICADO ~56PX)
    # =========================================================================
    from app.ui.styles import render_fiori_kpi_cards
    col_occ = "#0057D2" if pct_com_occ < 85 else ("#047857" if pct_com_occ <= 95 else "#D97706")

    cards_ocup = [
        {
            "title": "Área Productiva",
            "value": f"{area_com_tot:,.0f}",
            "subvalue": "m² comercial",
            "badge": f"{pct_area_occ:.1f}% uso",
            "badge_bg": "#E8F4FD",
            "badge_color": "#0057D2",
            "subtext": f"Disponibilidad: {area_com_lib:,.0f} m² libres"
        },
        {
            "title": "Capacidad y Libres",
            "value": f"{camas_com_tot:,}",
            "subvalue": "camas totales",
            "badge": f"{camas_com_tot:,} Camas",
            "badge_bg": "#F1F5F9",
            "badge_color": "#475569",
            "subtext": f"Disponibles: {camas_com_lib:,} libres ({desglose_lib_str})"
        },
        {
            "title": "Ocupación en Suelo",
            "value": f"{camas_com_occ:,}",
            "subvalue": f"/ {camas_com_tot:,} camas",
            "badge": f"{pct_com_occ:.1f}% Ocupado",
            "badge_bg": "#EFF6FF",
            "badge_color": col_occ,
            "subtext": f"{lotes_com_tot:,} lotes ({camas_compartidas_tot} multivariedad)"
        },
        {
            "title": "Rotación y Ciclos",
            "value": f"{sede_info.ciclos_anuales_promedio:.1f}",
            "subvalue": "ciclos/año",
            "badge": f"Meta: {sede_info.meta_tallos_m2_anual:.0f} t/m²",
            "badge_bg": "#ECFDF5",
            "badge_color": "#047857",
            "subtext": "Duración media: ~14.9 sem / ciclo"
        }
    ]
    render_fiori_kpi_cards(cards_ocup, margin="4px 0 10px 0")

    st.markdown("")

    # =========================================================================
    # PESTAÑAS DEL MÓDULO (INMEDIATAMENTE DEBAJO DE LAS 4 TARJETAS)
    # =========================================================================
    tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
        "Censo Físico de Bloques",
        "Curva de Ocupación (52w)",
        "Balance Estacional y Verano",
        "Mapa de Calor Finca",
        "Cédulas de Cama (100x55)",
        "Maestro de Camas (A/B)"
    ])

    # =========================================================================
    # TAB 1: CENSO FÍSICO DE BLOQUES
    # =========================================================================
    with tab1:
        with st.expander("Actualizar Plano de Siembra Actual (.xlsx — Inventario Vivo en Suelo)", expanded=False):
            st.caption("Carga el reporte actualizado de Siembra Actual (hoja `Export`) para refrescar las camas sembradas en SQLite y recalcular la ocupación y el frente de siembra.")
            if "ver_upload_siembras_ocup" not in st.session_state:
                st.session_state["ver_upload_siembras_ocup"] = 0
            if "flash_siembra_ocup" in st.session_state:
                st.success(st.session_state.pop("flash_siembra_ocup"))

            c_up_s1, c_up_s2 = st.columns([1.618, 1.0], vertical_alignment="bottom")
            with c_up_s1:
                uploaded_siembra_ocup = st.file_uploader(
                    "Seleccionar archivo de Siembra Actual (.xlsx, .xls):",
                    type=["xlsx", "xls"],
                    key=f"upload_siembras_ocup_{st.session_state['ver_upload_siembras_ocup']}"
                )
            with c_up_s2:
                if uploaded_siembra_ocup is not None:
                    if st.button("Procesar e Integrar Siembra Actual", type="primary", use_container_width=True, key="btn_proc_siembras_ocup"):
                        with st.spinner("Validando hoja 'Export' y actualizando camas en suelo..."):
                            import openpyxl
                            uploaded_siembra_ocup.seek(0)
                            wb_chk = openpyxl.load_workbook(uploaded_siembra_ocup, read_only=True)
                            sheets_chk = wb_chk.sheetnames
                            wb_chk.close()
                            if "Export" not in sheets_chk:
                                st.error(f"El archivo '{uploaded_siembra_ocup.name}' no tiene la hoja 'Export'.")
                            else:
                                file_path = "Siembra Actual (16).xlsx"
                                uploaded_siembra_ocup.seek(0)
                                with open(file_path, "wb") as f:
                                    f.write(uploaded_siembra_ocup.getbuffer())
                                from scripts.ingestar_siembra import ingestar_siembra_actual
                                from app.core.cache_manager import invalidate_all_sop_caches
                                ingestar_siembra_actual()
                                invalidate_all_sop_caches()
                                st.session_state["ver_upload_siembras_ocup"] += 1
                                st.session_state["flash_siembra_ocup"] = f"Plano de Siembra actualizado desde '{uploaded_siembra_ocup.name}'."
                                st.toast("Plano de Siembra actualizado exitosamente.")
                                st.rerun()

        st.markdown("#### Estado Físico Actual de Bloques en Campo")
        st.caption(
            "Auditoría física de camas reales, área productiva y nivel de ocupación por bloque frente al Catálogo Maestro de Infraestructura en SQLite (`maestro_camas_fisicas`)."
        )

        df_show_blocks = df_estado_actual.copy()

        col_map_diag = {
            'Bloque': 'Bloque',
            'Uso': 'Uso',
            'Naves': 'Naves',
            'Camas_Capacidad': 'Capacidad (Camas)',
            'Camas_Ocupadas_Hoy': 'Camas Ocupadas',
            'Camas_Libres_Hoy': 'Camas Libres',
            'Ocupacion_%': 'Ocupación (%)',
            'Lotes_Sembrados': 'Lotes Sembrados',
            'Camas_Compartidas': 'Camas Multivariedad',
            'Area_Productiva_m2': 'Área Productiva (m²)',
            'Area_Ocupada_m2': 'Área Ocupada (m²)',
            'Area_Libre_m2': 'Área Libre (m²)'
        }
        df_display_diag = df_show_blocks[list(col_map_diag.keys())].rename(columns=col_map_diag).copy()

        # Fila de totales
        tot_diag = {
            'Bloque': 'TOTAL GENERAL',
            'Uso': '-',
            'Naves': df_display_diag['Naves'].sum(),
            'Capacidad (Camas)': df_display_diag['Capacidad (Camas)'].sum(),
            'Camas Ocupadas': df_display_diag['Camas Ocupadas'].sum(),
            'Camas Libres': df_display_diag['Camas Libres'].sum(),
            'Lotes Sembrados': df_display_diag['Lotes Sembrados'].sum(),
            'Camas Multivariedad': df_display_diag['Camas Multivariedad'].sum(),
            'Área Productiva (m²)': df_display_diag['Área Productiva (m²)'].sum(),
            'Área Ocupada (m²)': df_display_diag['Área Ocupada (m²)'].sum(),
            'Área Libre (m²)': df_display_diag['Área Libre (m²)'].sum(),
        }
        tot_cap = tot_diag['Capacidad (Camas)']
        tot_diag['Ocupación (%)'] = (tot_diag['Camas Ocupadas'] / tot_cap * 100.0) if tot_cap > 0 else 0.0

        df_diag_final = pd.concat([df_display_diag, pd.DataFrame([tot_diag])], ignore_index=True)

        c_t1, c_b1 = st.columns([3.8, 1.2], vertical_alignment="bottom")
        with c_t1:
            st.markdown("##### Desglose Físico por Bloque (Infraestructura SQLite vs. Inventario Vivo)")
        with c_b1:
            render_boton_exportar_erp(
                df=df_diag_final,
                titulo="Censo Físico de Bloques e Infraestructura",
                filename_base=f"Censo_Fisico_Bloques_{date.today()}",
                key="btn_erp_censo_bloques",
                sheet_name="Censo_Bloques"
            )

        cols_diag_order = list(col_map_diag.values())
        cols_diag_num = [
            'Naves', 'Capacidad (Camas)', 'Camas Ocupadas', 'Camas Libres',
            'Lotes Sembrados', 'Camas Multivariedad',
            'Área Productiva (m²)', 'Área Ocupada (m²)', 'Área Libre (m²)'
        ]

        format_diag = {
            'Naves': '{:,.0f}',
            'Capacidad (Camas)': '{:,.0f}',
            'Camas Ocupadas': '{:,.0f}',
            'Camas Libres': '{:,.0f}',
            'Lotes Sembrados': '{:,.0f}',
            'Camas Multivariedad': '{:,.0f}',
            'Área Productiva (m²)': '{:,.1f}',
            'Área Ocupada (m²)': '{:,.1f}',
            'Área Libre (m²)': '{:,.1f}'
        }

        render_fiori_table_html(
            df_diag_final,
            cols_order=cols_diag_order,
            numeric_cols=cols_diag_num,
            format_dict=format_diag,
            progress_cols=["Ocupación (%)"],
            total_col="Camas Ocupadas",
            max_height="440px"
        )

        # Diagnóstico físico dinámico
        bloques_llenos = df_comercial[df_comercial['Ocupacion_%'] >= 99.0]['Bloque'].tolist()
        b_llenos_str = f"Los bloques **{', '.join(bloques_llenos)}** se encuentran al 100% de ocupación en suelo." if bloques_llenos else "Ningún bloque al 100%."

        m2_min = df_comercial['m2_Por_Cama_Planos'].min()
        m2_max = df_comercial['m2_Por_Cama_Planos'].max()
        idx_min = df_comercial['m2_Por_Cama_Planos'].idxmin()
        idx_max = df_comercial['m2_Por_Cama_Planos'].idxmax()
        b_min = df_comercial.loc[idx_min, 'Bloque'] if pd.notna(idx_min) else "06"
        b_max = df_comercial.loc[idx_max, 'Bloque'] if pd.notna(idx_max) else "03"

        st.markdown("<div style='height: 8px;'></div>", unsafe_allow_html=True)
        col_diag_chart, col_diag_panel = st.columns([1.618, 1])

        with col_diag_chart:
            fig_occ_bar = go.Figure()
            fig_occ_bar.add_trace(go.Bar(
                x=df_comercial['Bloque'].astype(str),
                y=df_comercial['Camas_Ocupadas_Hoy'],
                name='Camas Ocupadas',
                marker=dict(color='#0F766E', line=dict(width=1, color='#FFFFFF')),
                hovertemplate='<b>Bloque %{x}</b><br>Ocupadas: %{y:,} camas<extra></extra>'
            ))
            fig_occ_bar.add_trace(go.Bar(
                x=df_comercial['Bloque'].astype(str),
                y=df_comercial['Camas_Libres_Hoy'],
                name='Camas Libres',
                marker=dict(color='#94A3B8', line=dict(width=1, color='#FFFFFF')),
                hovertemplate='<b>Bloque %{x}</b><br>Libres: %{y:,} camas<extra></extra>'
            ))
            fig_occ_bar.update_layout(
                barmode='stack',
                height=250,
                margin=dict(l=25, r=15, t=15, b=35),
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
                xaxis=dict(title="Bloque", showgrid=False),
                yaxis=dict(title="Camas Físicas", showgrid=True, gridcolor='#E2E8F0', griddash='dot')
            )
            fig_occ_bar = estilizar_figura_plotly(fig_occ_bar)
            st.plotly_chart(fig_occ_bar, width='stretch', config={'displayModeBar': False})

        with col_diag_panel:
            with st.container(border=True):
                st.markdown("##### Auditoría de Capacidad Física y Disponibilidad")
                st.markdown(f"""
                <div style="font-size: 0.83rem; line-height: 1.55; color: #334155;">
                    • <b>Distribución:</b> {b_llenos_str}<br>
                    • <b>Camas Multivariedad:</b> <b>{camas_compartidas_tot} camas</b> compartidas con 2+ variedades.<br>
                    • <b>Variabilidad de Eras:</b> Área promedio entre <b>{m2_min:.2f} m²</b> (B{b_min}) y <b>{m2_max:.2f} m²</b> (B{b_max}).<br>
                    • <b>Disponibilidad Inmediata:</b> <b>{camas_com_lib:,} camas libres</b> ({area_com_lib:,.0f} m²) para nuevas siembras.
                </div>
                """, unsafe_allow_html=True)

    # =========================================================================
    # TAB 2: CURVA DE OCUPACIÓN 52 SEMANAS (CRUZADA CON PEDIDO)
    # =========================================================================
    with tab2:
        st.markdown("#### Proyección Dinámica de Ocupación a 52 Semanas")
        st.caption(
            "Esta curva proyecta la ocupación temporal de camas semana a semana cruzando el **inventario vivo en campo** "
            "(cosecha según curvas dinámicas + 1 semana de descanso post-corte) contra el **Pedido Consolidado de Material Vegetal**."
        )

        df_52w, df_bloques_52w = calcular_ocupacion_semanal_52w(db)
        res_op_b = aplicar_nivelacion_quirurgica_picos(db, df_52w=df_52w)
        df_niv = res_op_b.get("df_semanal_nivelado", pd.DataFrame())
        kpis_niv = res_op_b.get("kpis_nivelacion", {})

        col_c1, col_c2, col_c3 = st.columns([1.5, 1.2, 1.3], vertical_alignment="bottom")
        with col_c1:
            modo_horizonte = st.selectbox(
                "Horizonte Móvil de Proyección:",
                [
                    "Desde Semana Actual (52 Semanas a Futuro)",
                    "Próximas 13 Semanas (Horizonte Táctico / PER13)",
                    "Próximas 26 Semanas (Ventana en Piedra S&OP)",
                    "Ver Todo el Horizonte (+2 Semanas Históricas)"
                ],
                index=0
            )
        with col_c2:
            bloques_disponibles = sorted([b for b in df_bloques_52w['Bloque'].unique() if b != 'INV'])
            bloques_opciones = ["Todos los Bloques Comerciales (01-06)"] + bloques_disponibles + ["INV"]
            sel_bloque = st.selectbox("Filtrar por Bloque:", bloques_opciones)
        with col_c3:
            mostrar_total = st.checkbox("Mostrar Ocupación Total en Suelo (Vivo + Siembras)", value=True)

        modo_vista = "Plan Operativo Vigente"

        # Preparación de datos para visualización
        es_todos = sel_bloque.startswith("Todos")

        if es_todos:
            techo_camas = CAMAS_COMERCIALES_TOTALES
            techo_reducido = CAMAS_COMERCIALES_REDUCIDAS
            bloque_subtitulo = f"Toda la Finca ({int(techo_camas)} Camas Nominales / {int(techo_reducido)} Camas Programadas)"

            if not df_niv.empty:
                df_plot = pd.merge(df_52w, df_niv[['Semana', 'Camas_Niveladas_OpB', 'Ocupacion_Nivelada_%']], on='Semana', how='left')
                df_plot['Camas_Niveladas_OpB'] = df_plot['Camas_Niveladas_OpB'].fillna(df_plot['Camas_Ocupadas'])
                df_plot['Camas_Niveladas_OpB'] = df_plot[['Camas_Ocupadas', 'Camas_Niveladas_OpB']].max(axis=1)

                sem_ints = df_plot['Semana'].astype(str).str.replace('S', '').apply(lambda x: int(x) if x.isdigit() else 0)
                techo_sems = sem_ints.apply(lambda s: CAMAS_COMERCIALES_REDUCIDAS if s >= SEMANA_CORTE_REDUCCION_AREA else CAMAS_COMERCIALES_TOTALES)
                df_plot['Ocupacion_Nivelada_%'] = ((df_plot['Camas_Niveladas_OpB'] / techo_sems) * 100.0).round(1)
                # En el plan operativo nivelado, las siembras proyectadas en campo son exactamente el remanente de capacidad: Total - Vivo
                df_plot['Camas_Siembras_Futuras'] = (df_plot['Camas_Niveladas_OpB'] - df_plot['Camas_Inventario_Vivo']).clip(lower=0.0).round(1)
            else:
                df_plot = df_52w.copy()
                df_plot['Camas_Niveladas_OpB'] = df_plot['Camas_Ocupadas']
                df_plot['Ocupacion_Nivelada_%'] = df_plot['Ocupacion_%']
        else:
            cap_b = CAPACIDAD_BLOQUES_ACTUAL.get(sel_bloque, 240.0)
            cap_b_red = CAPACIDAD_BLOQUES_REDUCIDA.get(sel_bloque, cap_b)
            techo_camas = cap_b
            techo_reducido = cap_b_red
            camas_red_b = CAMAS_POR_BLOQUE_REDUCIDAS.get(sel_bloque, 0.0)
            if camas_red_b > 0:
                bloque_subtitulo = f"Bloque {sel_bloque} (Capacidad: {int(techo_camas)} Camas nominales / {int(techo_reducido)} Camas programadas)"
            else:
                bloque_subtitulo = f"Bloque {sel_bloque} (Capacidad: {int(techo_camas)} Camas - Sin Afectación de Transición)"

            df_plot = df_bloques_52w[df_bloques_52w['Bloque'] == sel_bloque].copy()
            if 'Camas_Niveladas_OpB' in df_plot.columns and 'Camas_Inventario_Vivo' in df_plot.columns:
                df_plot['Camas_Siembras_Futuras'] = (df_plot['Camas_Niveladas_OpB'] - df_plot['Camas_Inventario_Vivo']).clip(lower=0.0).round(1)

        # Identificación de la Semana Actual en Curso
        y_now, w_now, _ = date.today().isocalendar()
        sem_actual_str = f"{y_now}{w_now:02d}"
        label_actual = f"S{sem_actual_str[2:]}"

        # 4 Mini-Tarjetas Ejecutivas Fiori Horizon (Semana Actual en Suelo)
        row_act = df_plot[df_plot['Semana'].astype(str) == sem_actual_str]
        tiene_actual = not row_act.empty
        if tiene_actual:
            act_tot = float(row_act['Camas_Niveladas_OpB'].iloc[0])
            act_viv = float(row_act['Camas_Inventario_Vivo'].iloc[0])
            act_fut = float(row_act['Camas_Siembras_Futuras'].iloc[0])
            act_pct = float(row_act['Ocupacion_Nivelada_%'].iloc[0])
            cap_sem_act = techo_reducido if int(sem_actual_str) >= SEMANA_CORTE_REDUCCION_AREA else techo_camas
            act_lib = max(0.0, cap_sem_act - act_tot)

            col_badge = "#0057D2" if act_pct < 85 else ("#047857" if act_pct <= 95 else "#D97706")
            cards_semana_act = [
                {
                    "title": f"Ocupación ({label_actual})",
                    "value": f"{act_tot:,.0f}",
                    "subvalue": f"/ {cap_sem_act:,.0f} camas",
                    "badge": f"{act_pct:.1f}% Ocupado",
                    "badge_bg": "#EFF6FF",
                    "badge_color": col_badge,
                    "subtext": "Capacidad programada finca"
                },
                {
                    "title": "1. Inventario Vivo",
                    "value": f"{act_viv:,.0f}",
                    "subvalue": "camas",
                    "badge": "En Suelo",
                    "badge_bg": "#F0FDF4",
                    "badge_color": "#166534",
                    "subtext": "Cultivo en producción"
                },
                {
                    "title": "2. Siembras Nuevas",
                    "value": f"{act_fut:,.0f}",
                    "subvalue": "camas",
                    "badge": "W+3 Enraizamiento",
                    "badge_bg": "#FEF3C7",
                    "badge_color": "#B45309",
                    "subtext": "Nuevas eradas proyectadas"
                },
                {
                    "title": "Holgura Disponible",
                    "value": f"{act_lib:,.0f}",
                    "subvalue": "camas libres",
                    "badge": "Capacidad Libre",
                    "badge_bg": "#ECFDF5",
                    "badge_color": "#047857",
                    "subtext": f"Espacio libre para siembras"
                }
            ]
            render_fiori_kpi_cards(cards_semana_act, margin="6px 0 14px 0")

        # Aplicación del Recorte del Horizonte Móvil
        if modo_horizonte == "Desde Semana Actual (52 Semanas a Futuro)":
            df_plot = df_plot[df_plot['Semana'].astype(str) >= sem_actual_str].copy()
        elif modo_horizonte == "Próximas 13 Semanas (Horizonte Táctico / PER13)":
            df_plot = df_plot[df_plot['Semana'].astype(str) >= sem_actual_str].head(13).copy()
        elif modo_horizonte == "Próximas 26 Semanas (Ventana en Piedra S&OP)":
            df_plot = df_plot[df_plot['Semana'].astype(str) >= sem_actual_str].head(26).copy()
        else: # Ver Todo el Horizonte (+2 Semanas Históricas)
            df_plot = df_plot.copy()

        if 'Semana_Label' not in df_plot.columns:
            df_plot['Semana_Label'] = df_plot['Semana'].apply(lambda s: f"S{str(s)[2:]}")

        x_vals = df_plot['Semana_Label'].tolist()

        fig_curva = go.Figure()

        # Franja Óptima (85% a 95% - Verde Esmeralda Suave)
        y_opt_min = techo_camas * 0.85
        y_opt_max = techo_camas * 0.95
        fig_curva.add_hrect(
            y0=y_opt_min,
            y1=y_opt_max,
            fillcolor="rgba(5, 150, 105, 0.10)",
            line_width=0,
            layer="below",
            annotation_text="Rango Óptimo (85%-95%)",
            annotation_position="top left",
            annotation_font_size=10,
            annotation_font_color="#047857"
        )

        # 1. Inventario Vivo en Suelo (Verde Petróleo #0F766E)
        fig_curva.add_trace(go.Scatter(
            x=x_vals,
            y=df_plot['Camas_Inventario_Vivo'],
            name="1. Inventario Vivo en Suelo",
            mode="lines+markers",
            line=dict(color="#0F766E", width=2.4),
            marker=dict(size=4.5),
            customdata=df_plot[['Semana', 'Temporada', 'Camas_Siembra', 'Esquejes_Siembra', 'Ocupacion_Nivelada_%']],
            hovertemplate="<b>%{x}</b> (%{customdata[0]})<br>"
                          "Inventario Vivo: <b>%{y:.1f} camas</b><br>"
                          "Temporada: %{customdata[1]}<extra></extra>"
        ))

        # 2. Siembras Proyectadas (Cobre Tostado #B45309)
        fig_curva.add_trace(go.Scatter(
            x=x_vals,
            y=df_plot['Camas_Siembras_Futuras'],
            name="2. Siembras Proyectadas",
            mode="lines+markers",
            line=dict(color="#B45309", width=2.4),
            marker=dict(size=4.5),
            customdata=df_plot[['Semana', 'Temporada', 'Camas_Siembra', 'Esquejes_Siembra', 'Ocupacion_Nivelada_%']],
            hovertemplate="<b>%{x}</b> (%{customdata[0]})<br>"
                          "Siembras Proyectadas: <b>%{y:.1f} camas</b><br>"
                          "Siembra Semanal: %{customdata[2]:.1f} camas (%{customdata[3]:,d} esq)<extra></extra>"
        ))

        # 3. Ocupación Total en Suelo (Azul Zafiro #1E40AF)
        if mostrar_total:
            fig_curva.add_trace(go.Scatter(
                x=x_vals,
                y=df_plot['Camas_Niveladas_OpB'],
                name="3. Ocupación Total en Suelo",
                mode="lines+markers",
                line=dict(color="#1E40AF", width=2.8),
                marker=dict(size=5),
                customdata=df_plot[['Semana', 'Temporada', 'Ocupacion_Nivelada_%']],
                hovertemplate="<b>%{x}</b> (%{customdata[0]})<br>"
                              "Ocupación Total: <b>%{y:.1f} camas</b><br>"
                              "Nivel de Ocupación: <b>%{customdata[2]:.1f}%</b><extra></extra>"
            ))

        titulo_grafico = f"Curvas de Ocupación: Inventario Vivo vs. Siembras de Enraizamiento [{bloque_subtitulo}]"

        # Techo Nominal (Línea Grafito Punteada #0F172A)
        fig_curva.add_trace(go.Scatter(
            x=x_vals,
            y=[techo_camas] * len(x_vals),
            name=f"Capacidad Nominal ({int(techo_camas)} camas)",
            mode="lines",
            line=dict(color="#0F172A", width=1.8, dash="dot"),
            hoverinfo="skip"
        ))

        # Techo Programado (Línea Ámbar Discontinua #D97706)
        fig_curva.add_trace(go.Scatter(
            x=x_vals,
            y=[techo_reducido] * len(x_vals),
            name=f"Capacidad Programada ({int(techo_reducido)} camas)",
            mode="lines",
            line=dict(color="#D97706", width=1.8, dash="dash"),
            hoverinfo="skip"
        ))

        # Marcador Visual de la Semana Actual en Curso
        if label_actual in x_vals:
            fig_curva.add_shape(
                type="line",
                x0=label_actual,
                x1=label_actual,
                y0=0,
                y1=1,
                yref="paper",
                line=dict(color="#1D4ED8", width=2.0, dash="dot")
            )
            fig_curva.add_annotation(
                x=label_actual,
                y=1.02,
                yref="paper",
                text=f"Hoy ({label_actual})",
                showarrow=False,
                font=dict(color="#1E40AF", size=10, family="sans-serif"),
                bgcolor="rgba(239, 246, 255, 0.90)",
                bordercolor="#BFDBFE",
                borderwidth=1
            )

        fig_curva = estilizar_figura_plotly(fig_curva)
        fig_curva.update_layout(
            height=430,
            title=None,
            legend=dict(
                orientation="h",
                yanchor="bottom",
                y=1.12,
                xanchor="left",
                x=0.0,
                font=dict(size=10.5, color="#334155"),
                bgcolor="rgba(255,255,255,0.85)"
            ),
            margin=dict(l=20, r=20, t=45, b=25),
            yaxis=dict(
                title=dict(text="Camas Ocupadas en Suelo", font=dict(size=11, color="#334155")),
                range=[0, techo_camas * 1.15]
            ),
            xaxis=dict(
                title=dict(text="Semana Operativa (Cronológica)", font=dict(size=11, color="#334155")),
                tickangle=-45,
                rangeslider=dict(
                    visible=True,
                    thickness=0.08,
                    bgcolor="#F8FAFC",
                    bordercolor="#CBD5E1",
                    borderwidth=1
                )
            )
        )
        st.plotly_chart(fig_curva, use_container_width=True)

        st.caption(f"**Línea Grafito Punteada:** Capacidad nominal ({int(techo_camas)} camas). | **Línea Ámbar:** Capacidad operativa programada ({techo_reducido:.0f} camas). | **Franja Verde:** Rango operativo óptimo (85%-95%). | **Barra Deslizadora Móvil:** Deslice o ajuste los extremos de la barra inferior para hacer zoom interactivo y recorrer el horizonte futuro.")

        with st.expander("Criterios de Programación: Inventario Vivo vs. Siembras y San Valentín", expanded=False):
            st.markdown("""
            * **Línea Verde Petróleo (Inventario Vivo en Suelo):** Muestra el decaimiento natural del cultivo actual a medida que se cosechan los lotes en tierra.
            * **Línea Cobre Tostado (Siembras Proyectadas de Enraizamiento):** Demuestra cómo el material vegetal ingresa ordenadamente a campo sin saturar las camas.
            * **Coexistencia y Relevo:** Durante las semanas de siembra de San Valentín (S2643-S2647), las nuevas eradas relevan exactamente las camas liberadas por la flor cortada.
            """)

        # Tabla Semanal Detallada
        with st.expander(f"Ver Detalle Semana a Semana (52 Semanas) — {bloque_subtitulo}", expanded=True):
            df_plot_tbl = df_plot.copy()
            sem_ints = df_plot_tbl['Semana'].astype(str).str.replace('S', '').apply(lambda x: int(x) if x.isdigit() else 0)
            if es_todos:
                cap_techo_sems = sem_ints.apply(lambda s: CAMAS_COMERCIALES_REDUCIDAS if s >= SEMANA_CORTE_REDUCCION_AREA else CAMAS_COMERCIALES_TOTALES)
            else:
                cap_techo_sems = sem_ints.apply(lambda s: techo_reducido if s >= SEMANA_CORTE_REDUCCION_AREA else techo_camas)

            df_plot_tbl['Capacidad_Finca'] = cap_techo_sems
            df_plot_tbl['Camas_Libres'] = (df_plot_tbl['Capacidad_Finca'] - df_plot_tbl['Camas_Niveladas_OpB']).clip(lower=0.0).round(1)

            col_map_tbl = {
                "Semana_Label": "Semana Ops",
                "Temporada": "Temporada / Etapa",
                "Camas_Siembra": "Siembra (Camas)",
                "Esquejes_Siembra": "Siembra (Esquejes)",
                "Camas_Inventario_Vivo": "Camas Vivo en Suelo",
                "Camas_Siembras_Futuras": "Camas Siembras Proy.",
                "Camas_Niveladas_OpB": "Camas Total en Suelo",
                "Capacidad_Finca": "Capacidad Finca",
                "Ocupacion_Nivelada_%": "Ocupación (%)",
                "Camas_Libres": "Camas Libres"
            }
            cols_avail = [c for c in col_map_tbl.keys() if c in df_plot_tbl.columns]
            df_tbl_display = df_plot_tbl[cols_avail].rename(columns={c: col_map_tbl[c] for c in cols_avail}).copy()

            c_t2, c_b2 = st.columns([3.8, 1.2], vertical_alignment="bottom")
            with c_t2:
                st.markdown("##### Detalle Cronológico de Ocupación y Siembra")
            with c_b2:
                render_boton_exportar_erp(
                    df=df_tbl_display,
                    titulo="Detalle Cronológico de Ocupación y Siembra (52 Semanas)",
                    filename_base=f"Ocupacion_52_Semanas_{date.today()}",
                    key="btn_erp_ocupacion_52w",
                    sheet_name="Ocupacion_52_Semanas"
                )

            cols_order_52 = [col_map_tbl[c] for c in cols_avail]
            num_cols_52 = [c for c in cols_order_52 if c not in ["Semana Ops", "Temporada / Etapa"]]

            format_52 = {
                "Siembra (Camas)": "{:,.1f}",
                "Siembra (Esquejes)": "{:,.0f}",
                "Camas Vivo en Suelo": "{:,.1f}",
                "Camas Siembras Proy.": "{:,.1f}",
                "Camas Total en Suelo": "{:,.1f}",
                "Capacidad Finca": "{:,.0f}",
                "Ocupación (%)": "{:.1f}%",
                "Camas Libres": "{:,.1f}"
            }

            render_fiori_table_html(
                df_tbl_display,
                cols_order=cols_order_52,
                numeric_cols=num_cols_52,
                format_dict=format_52,
                total_col=None,
                highlight_dif=False,
                max_height="400px"
            )

    # =========================================================================
    # TAB 3: BALANCEO ESTACIONAL & PLAN DE TRANSICIÓN (PLURIANUAL)
    # =========================================================================
    with tab3:
        st.markdown("#### Balance Operativo Estacional y Transición de Capacidad")
        st.caption(
            "Parámetros operativos de balance estacional, capacidad nominal vs. operativa y programación de paradas y descansos de bloques."
        )


        # 4 MINI-TARJETAS EJECUTIVAS DE PARÁMETROS ESTACIONALES (ESTÁNDAR FIORI HORIZON ~56PX)
        from app.ui.styles import render_fiori_kpi_cards
        pico_camas = kpis_niv.get('max_camas_nivelado', 1168)
        sems_plenas = kpis_niv.get('semanas_intactas_100pct', 42)

        cards_estac = [
            {
                "title": "Capacidad Nominal",
                "value": f"{CAMAS_COMERCIALES_TOTALES:.0f}",
                "subvalue": "camas",
                "badge": "Nominal",
                "badge_bg": "#E8F4FD",
                "badge_color": "#0057D2",
                "subtext": "1,168 camas comerciales disponibles"
            },
            {
                "title": "Pico Máximo Proyectado",
                "value": f"{pico_camas:.0f}",
                "subvalue": "camas",
                "badge": "100% Utilización",
                "badge_bg": "#ECFDF5",
                "badge_color": "#047857",
                "subtext": "Tope estricto de seguridad agronómica"
            },
            {
                "title": "Ocupación Plena",
                "value": f"{sems_plenas}",
                "subvalue": "semanas",
                "badge": "Alta Eficiencia",
                "badge_bg": "#EFF6FF",
                "badge_color": "#1D4ED8",
                "subtext": "81% del año con utilización > 85%"
            },
            {
                "title": "Capacidad Programada",
                "value": f"{CAMAS_COMERCIALES_REDUCIDAS:.0f}",
                "subvalue": "camas",
                "badge": "Régimen Calibrado",
                "badge_bg": "#FEF3C7",
                "badge_color": "#B45309",
                "subtext": "-48 camas (Bloques 01, 02 y 03)"
            }
        ]
        render_fiori_kpi_cards(cards_estac, margin="4px 0 10px 0")

        # Proporción Áurea [1.618, 1]: Gráfica Plotly vs. Tabla Fiori por Temporada Comercial
        res_estac = calcular_balanceo_estacional(df_52w)
        df_temp_raw = res_estac.get("df_temporadas", pd.DataFrame()).copy()

        if not df_temp_raw.empty:
            order_temps = [
                'fall',
                'navidad',
                'san valentin',
                'madres',
                'summer',
                'every day'
            ]
            def get_order(t_name):
                t_low = str(t_name).lower()
                for idx, ot in enumerate(order_temps):
                    if ot in t_low:
                        return idx
                return 99

            df_temp_raw['order'] = df_temp_raw['Temporada'].apply(get_order)
            df_temp_sorted = df_temp_raw.sort_values('order').reset_index(drop=True)

            col_aurea_izq, col_aurea_der = st.columns([1.618, 1.0], vertical_alignment="top")

            with col_aurea_izq:
                fig_estac = go.Figure()

                # Capacidad Programada de Referencia (1,120 camas)
                fig_estac.add_trace(go.Scatter(
                    x=df_temp_sorted['Temporada'],
                    y=[CAMAS_COMERCIALES_REDUCIDAS] * len(df_temp_sorted),
                    name=f"Capacidad Programada ({CAMAS_COMERCIALES_REDUCIDAS:.0f} camas)",
                    mode="lines",
                    line=dict(color="#DC2626", width=2, dash="dash")
                ))

                # Ocupación Promedio de Camas por Temporada
                fig_estac.add_trace(go.Bar(
                    x=df_temp_sorted['Temporada'],
                    y=df_temp_sorted['Camas_Ocupadas_Prom'],
                    name="Camas Ocupadas (Promedio)",
                    marker=dict(
                        color="#0F766E",
                        line=dict(color="#0D5A54", width=1)
                    ),
                    customdata=df_temp_sorted[['Semanas_Duracion', 'Ocupacion_%', 'Camas_Libres_Prom']],
                    hovertemplate="<b>%{x}</b><br>"
                                  "Camas Ocupadas: <b>%{y:.1f}</b><br>"
                                  "Duración: <b>%{customdata[0]} semanas</b><br>"
                                  "Utilización: <b>%{customdata[1]:.1f}%</b><br>"
                                  "Camas Libres: <b>%{customdata[2]:.1f}</b><extra></extra>"
                ))

                fig_estac = estilizar_figura_plotly(fig_estac)
                fig_estac.update_layout(
                    height=360,
                    margin=dict(l=15, r=15, t=35, b=20),
                    xaxis=dict(
                        tickangle=-20,
                        tickfont=dict(size=9.5)
                    ),
                    yaxis=dict(
                        title=dict(text="Camas", font=dict(size=11, color="#334155")),
                        range=[0, max(CAMAS_COMERCIALES_TOTALES + 100, df_temp_sorted['Camas_Ocupadas_Prom'].max() + 80)]
                    ),
                    legend=dict(
                        orientation="h",
                        yanchor="bottom",
                        y=1.06,
                        xanchor="left",
                        x=0,
                        font=dict(size=10)
                    )
                )
                st.plotly_chart(fig_estac, use_container_width=True)

            with col_aurea_der:
                df_temp_tbl = df_temp_sorted[['Temporada', 'Semanas_Duracion', 'Camas_Ocupadas_Prom', 'Ocupacion_%', 'Camas_Libres_Prom']].copy()
                df_temp_tbl.columns = ['Temporada', 'Semanas', 'Camas Prom.', 'Utiliz. (%)', 'Holgura (Camas)']

                c_tt1, c_tb1 = st.columns([2.5, 1.5], vertical_alignment="bottom")
                with c_tt1:
                    st.markdown("##### Resumen por Temporada")
                with c_tb1:
                    render_boton_exportar_erp(
                        df=df_temp_tbl,
                        titulo="Resumen Estacional de Ocupación",
                        filename_base=f"Resumen_Temporadas_Ocupacion_{date.today()}",
                        key="btn_erp_resumen_temporadas",
                        sheet_name="Temporadas_Ocupacion"
                    )

                render_fiori_table_html(
                    df_temp_tbl,
                    cols_order=['Temporada', 'Semanas', 'Camas Prom.', 'Utiliz. (%)', 'Holgura (Camas)'],
                    numeric_cols=['Semanas', 'Camas Prom.', 'Utiliz. (%)', 'Holgura (Camas)'],
                    format_dict={
                        'Semanas': '{:,.0f}',
                        'Camas Prom.': '{:,.1f}',
                        'Utiliz. (%)': '{:.1f}%',
                        'Holgura (Camas)': '{:,.1f}'
                    },
                    progress_cols=['Utiliz. (%)'],
                    total_col=None,
                    max_height=None
                )

        st.markdown("")

        # Gobernanza S&OP: Cronograma y Ventana Congelada (24 Semanas)
        with st.expander("📋 Gobernanza S&OP: Régimen de Capacidad y Ventana Congelada (24 Semanas)", expanded=False):
            st.markdown(f"""
            * **Régimen de Capacidad Operativa y Transición Física:**
              - **Capacidad Nominal Instalada:** 1,168 camas comerciales (64,878 m²).
              - **Capacidad Operativa Programada:** **{CAMAS_COMERCIALES_REDUCIDAS:,.0f} camas** ({AREA_PRODUCTIVA_REDUCIDA_M2:,.0f} m²), optimizada mediante el ajuste de 48 camas (6 naves distribuidas en Bloques 01, 02 y 03: 2 naves / 16 camas por bloque).
            * **Alcance del Módulo de Ocupación:** Este módulo modela techos físicos de camas, monitorea la saturación en picos de alta demanda (San Valentín y Madres) y planifica paradas estratégicas de bloques en temporadas valle (Summer).
            * **Regla Inmutable de Ventana Congelada (24 Semanas):** Los pedidos de material vegetal están contratados y comprometidos en firme hasta la semana actual $+24$, calibrados bajo el régimen de capacidad física y dimensionados por bloque de destino.
            """)

        with st.expander("☀️ Simulación de Parada Programada de Bloques en Summer (Ahorro Operativo)", expanded=False):
            st.caption(
                "Durante las 17 semanas de Summer, la demanda requiere solo **~750 a 790 camas ocupadas** de las 1,168 disponibles. "
                "En vez de operar con camas vacías salpicadas en los 6 bloques, la configuración óptima agrupa la producción en bloques continuos:"
            )

            c_s1, c_s2 = st.columns(2)
            with c_s1:
                st.success("""
                **Bloques Activos al 100% en Summer (752 Camas):**
                * Bloque 01: 240 camas | Bloque 02: 160 camas
                * Bloque 05: 160 camas | Bloque 06: 192 camas
                * **Total Activo:** 752 camas (cubre el 95% del plan de verano con máxima eficiencia operativa).
                """)
            with c_s2:
                st.info("""
                **Bloques en Parada y Mantenimiento Mayor (416 Camas):**
                * Bloque 03: 184 camas (11,155 m²) | Bloque 04: 232 camas (12,744 m²)
                * **Total en Descanso:** 416 camas (~23,899 m²).
                * **Ahorro:** Apagado de iluminación fotoperíodo, ahorro de agua y solarización profunda de suelos.
                """)

    # =========================================================================
    # TAB 4: MAPA DE CALOR FINCA (HEATMAP ESPACIAL)
    # =========================================================================
    with tab4:
        st.markdown("#### Mapa Espacial de Ocupación por Bloque (Matriz Gantt de Finca)")
        st.caption(
            "Visualiza el nivel de ocupación de cada bloque a lo largo de las semanas para programar exactamente "
            "en qué bloque y nave se ubicará cada ciclo de siembra."
        )

        df_heat = df_bloques_52w.copy()
        cap_dict = {r['Bloque']: r['Camas_Capacidad'] for _, r in df_estado_actual.iterrows()}
        df_heat['Capacidad'] = df_heat['Bloque'].map(cap_dict).fillna(1)
        df_heat['Ocupacion_%'] = (df_heat['Camas_Ocupadas'] / df_heat['Capacidad'] * 100.0).round(1)

        bloques_disponibles = ['INV', '06', '05', '04', '03', '02', '01']
        bloques_presentes = [b for b in bloques_disponibles if b in df_heat['Bloque'].unique()]
        semanas_ordenadas = list(df_heat['Semana_Label'].unique())

        pivot_occ = df_heat.pivot(index='Bloque', columns='Semana_Label', values='Ocupacion_%').reindex(
            index=bloques_presentes, columns=semanas_ordenadas
        ).fillna(0)

        pivot_camas = df_heat.pivot(index='Bloque', columns='Semana_Label', values='Camas_Ocupadas').reindex(
            index=bloques_presentes, columns=semanas_ordenadas
        ).fillna(0)

        # Toolbar de exportación de la matriz completa (7 bloques x 52 semanas)
        c_heat1, c_heat2 = st.columns([3.5, 1.3], vertical_alignment="bottom")
        with c_heat1:
            st.caption(f"Matriz completa de distribución espacial y ocupación por bloque ({len(bloques_presentes)} bloques × {len(semanas_ordenadas)} semanas).")
        with c_heat2:
            df_pivot_bloques = pivot_camas.reset_index()
            render_boton_exportar_erp(
                df=df_pivot_bloques,
                titulo="Matriz de Ocupación por Bloques (52 Semanas)",
                filename_base=f"Matriz_Ocupacion_Bloques_52w_{date.today()}",
                key="btn_erp_matriz_bloques",
                sheet_name="Matriz_Bloques"
            )

        escalas_verdes = [
            [0.0, '#F8FAFC'],
            [0.2, '#DCFCE7'],
            [0.5, '#86EFAC'],
            [0.85, '#16A34A'],
            [1.0, '#14532D']
        ]

        fig_heat = go.Figure(data=go.Heatmap(
            z=pivot_occ.values,
            x=semanas_ordenadas,
            y=[f"Bloque {b}" if b != "INV" else "INV (Inv.)" for b in bloques_presentes],
            colorscale=escalas_verdes,
            zmin=0,
            zmax=100,
            colorbar=dict(
                title=dict(text="Ocupación (%)", font=dict(size=11, color="#334155")),
                ticksuffix="%",
                thickness=14,
                len=0.85
            ),
            customdata=pivot_camas.values,
            hovertemplate="<b>%{y}</b><br>Semana: <b>%{x}</b><br>Ocupación: <b>%{z:.1f}%</b><br>Camas Ocupadas: <b>%{customdata:.1f}</b><extra></extra>"
        ))

        fig_heat = estilizar_figura_plotly(fig_heat)
        fig_heat.update_layout(
            height=340,
            title=dict(
                text="Matriz de Ocupación Espacial: Bloques vs. Semanas (52w)",
                font=dict(size=13, color="#0F172A", family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif")
            ),
            xaxis=dict(
                title=dict(text="Semana Operativa", font=dict(size=11, color="#334155")),
                tickangle=-45
            ),
            yaxis=dict(
                title=dict(text="Bloque de Finca", font=dict(size=11, color="#334155"))
            ),
            margin=dict(l=20, r=20, t=45, b=30)
        )

        st.plotly_chart(fig_heat, use_container_width=True)
        st.caption("**Escala de Color:** Verde oscuro = Bloque con alta ocupación (85-100%). Verde claro = Bloque con camas libres disponibles para nuevas siembras.")

    # =========================================================================
    # TAB 5: CÉDULAS DE CAMA (100x55 mm) - INVENTARIO VIVO
    # =========================================================================
    with tab5:
        st.markdown("#### Emisión y Reimpresión de Cédulas de Cama (100×55 mm)")
        st.caption(
            "Generación oficial de tarjetas para impresora de etiquetas en rollo térmico continuo (203 DPI) "
            "a partir del **Inventario Vivo (Plano de Siembra Real)** actualmente sembrado en campo."
        )

        todas_cedulas = obtener_cedulas_inventario_vivo(db)

        if not todas_cedulas:
            st.info(
                "**No hay camas registradas en el Inventario Vivo:**\n\n"
                "Para emitir cédulas de identificación física, cargue el Plano de Siembra Actual "
                "en la pestaña **Censo Físico de Bloques**."
            )
        else:
            tot_camas = len(todas_cedulas)
            bloques_disponibles = sorted(list({c['bloque'] for c in todas_cedulas}))
            variedades_disponibles = sorted(list({c['variedad'] for c in todas_cedulas}))

            # Banda Fiori de Estado
            render_fiori_status_band([
                f"<b>Inventario Vivo:</b> {camas_com_occ} camas ocupadas",
                f"<b>Bloques en Suelo:</b> {len(bloques_disponibles)} bloques ({', '.join(bloques_disponibles)})",
                f"<b>Variedades Sembradas:</b> {len(variedades_disponibles)} variedades",
                "<b>Formato Etiqueta:</b> Rollo Térmico 100×55 mm (Zona de grapa 4.5 mm)"
            ])

            # Barra de Filtros - Fila 1: Ubicación y Variedad
            cf1, cf2, cf3, cf4 = st.columns([1.5, 1.2, 2.0, 2.3])
            with cf1:
                filtro_bl = st.selectbox(
                    "Filtrar por Bloque:",
                    options=["Todos"] + bloques_disponibles,
                    key="flt_ced_bloque"
                )
            with cf2:
                naves_del_bloque = sorted(list({
                    c['nave'] for c in todas_cedulas
                    if (filtro_bl == "Todos" or c['bloque'] == filtro_bl)
                }))
                filtro_nv = st.selectbox(
                    "Nave:",
                    options=["Todas"] + [f"Nave {n:02d}" for n in naves_del_bloque],
                    key="flt_ced_nave"
                )
                nv_sel_val = int(filtro_nv.replace("Nave ", "")) if filtro_nv != "Todas" else None
            with cf3:
                vars_del_bloque = sorted(list({
                    c['variedad'] for c in todas_cedulas
                    if (filtro_bl == "Todos" or c['bloque'] == filtro_bl)
                }))
                filtro_var = st.selectbox(
                    "Variedad:",
                    options=["Todas"] + vars_del_bloque,
                    key="flt_ced_var"
                )
            with cf4:
                busq_cama = st.text_input(
                    "Buscar por código / cama (ej. 01B002 o 015):",
                    value="",
                    placeholder="Escriba código de cama...",
                    key="flt_ced_busq"
                )

            # Barra de Filtros - Fila 2: Rango de Fechas de Siembra
            fechas_disp = [c['fecha_siembra'] for c in todas_cedulas if c.get('fecha_siembra')]
            if fechas_disp:
                min_fs = min(fechas_disp)
                max_fs = max(fechas_disp)
            else:
                min_fs = date.today()
                max_fs = date.today()

            c_fdate1, c_fdate2, c_fdate3 = st.columns([2.0, 2.8, 2.2], vertical_alignment="bottom")
            with c_fdate1:
                modo_fecha = st.radio(
                    "Filtro por Fecha de Siembra:",
                    options=["Última Siembra (Reciente)", "Rango Personalizado"],
                    index=0,
                    horizontal=False,
                    key="flt_modo_fecha_ced"
                )

            f_desde = None
            f_hasta = None

            if modo_fecha == "Última Siembra (Reciente)":
                # Ventana de los últimos 7 días con registro de siembra
                f_desde = max_fs - timedelta(days=6)
                f_hasta = max_fs
                with c_fdate2:
                    st.info(f"**Ventana Reciente:** {f_desde.strftime('%d/%m/%Y')} al {f_hasta.strftime('%d/%m/%Y')}")
            elif modo_fecha == "Rango Personalizado":
                with c_fdate2:
                    rango_input = st.date_input(
                        "Seleccione Rango (Desde - Hasta):",
                        value=(max_fs - timedelta(days=7), max_fs),
                        min_value=min_fs,
                        max_value=max_fs,
                        key="flt_rango_fechas_ced"
                    )
                    if isinstance(rango_input, (tuple, list)):
                        if len(rango_input) == 2:
                            f_desde, f_hasta = rango_input
                        elif len(rango_input) == 1:
                            f_desde, f_hasta = rango_input[0], rango_input[0]

            with c_fdate3:
                st.caption(
                    f"**Inventario Vivo en Suelo:**\n"
                    f"Siembras registradas desde **{min_fs.strftime('%d/%m/%Y')}** hasta **{max_fs.strftime('%d/%m/%Y')}**."
                )

            # Filtrar cédulas según selección
            cedulas_filtradas = [
                c for c in todas_cedulas
                if (filtro_bl == "Todos" or c['bloque'] == filtro_bl)
                and (nv_sel_val is None or c['nave'] == nv_sel_val)
                and (filtro_var == "Todas" or c['variedad'].lower() == filtro_var.lower())
                and (not busq_cama.strip() or busq_cama.strip().upper() in c['concat'].upper() or busq_cama.strip() in c['cama'])
                and (f_desde is None or (c.get('fecha_siembra') and f_desde <= c['fecha_siembra'] <= f_hasta))
            ]

            num_filt = len(cedulas_filtradas)

            # Barra de Acciones y Descarga
            c_act1, c_act2, c_act3, c_act4 = st.columns([2.2, 2.5, 1.8, 1.3])
            with c_act1:
                st.markdown(
                    f"<div style='padding-top: 10px; font-size: 0.88rem; color: var(--sap-text-base);'>"
                    f"Seleccionadas: <b>{num_filt:,d}</b> camas "
                    f"<span style='color: var(--sap-text-muted); font-size: 0.78rem;'>(de {camas_com_occ:,d} camas ocupadas)</span>"
                    f"</div>",
                    unsafe_allow_html=True
                )

            # Control preventivo de volumen de etiquetas en rollo térmico continuo
            if num_filt > 150:
                st.warning(
                    f"**Atención al Rollo Térmico ({num_filt:,d} etiquetas):** "
                    "Ha seleccionado un lote amplio de camas. Asegúrese de disponer de suficiente rollo continuo "
                    "en la impresora antes de enviar la orden de impresión directa."
                )

            if num_filt > 0:
                with c_act2:
                    render_boton_impresion_directa(cedulas_filtradas)

                pdf_ced_bytes = generar_pdf_cedulas_rollo(cedulas_filtradas)
                with c_act3:
                    nombre_archivo_pdf = f"Cedulas_Camas_B{filtro_bl if filtro_bl != 'Todos' else 'Completo'}_{num_filt}camas.pdf"
                    st.download_button(
                        label="Guardar PDF",
                        data=pdf_ced_bytes,
                        file_name=nombre_archivo_pdf,
                        mime="application/pdf",
                        help="Descarga el documento vectorial 100x55 mm como respaldo.",
                        width="stretch",
                        key="btn_down_ced_pdf"
                    )

                excel_ced_buf = io.BytesIO()
                df_exp_ced = pd.DataFrame([{
                    "Concat": c['concat'],
                    "Bloque": c['bloque'],
                    "Nave": c['nave'],
                    "Lado": c['lado'],
                    "Cama": c['cama'],
                    "Variedad": c['variedad'],
                    "Flor": c['flor'],
                    "Color": c['color'],
                    "Plantas": c['plantas'],
                    "Fecha Siembra": c['fecha_siembra_str'],
                    "Semana Siembra": c['semana_siembra_str'],
                    "Corte de Luz": c['corte_luz_str'],
                    "Desbotone": c['desb_str'],
                    "Inicio Cosecha": c['inicio_str'],
                    "Día Pico": c['dia_pico_str'],
                    "Semana Pico": c['semana_pico_str'],
                    "Temporada": c['temporada'],
                    "Arranque": c['arranque_str']
                } for c in cedulas_filtradas])

                with pd.ExcelWriter(excel_ced_buf, engine='openpyxl') as wr:
                    df_exp_ced.to_excel(wr, index=False, sheet_name='Cedulas_Camas')

                with c_act4:
                    st.download_button(
                        label="Excel",
                        data=excel_ced_buf.getvalue(),
                        file_name=f"Relacion_Cedulas_Camas_{num_filt}.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        help="Descarga la relación tabular de cédulas e hitos fenológicos en formato Excel.",
                        width="stretch",
                        key="btn_down_ced_excel"
                    )

                # Layout Dividido: Tabla interactiva a la izquierda, Vista Previa Fiel a la derecha
                c_tbl, c_prev = st.columns([1.65, 1.15])

                with c_tbl:
                    st.markdown("##### Listado de Camas Filtradas")
                    df_tbl_display = pd.DataFrame([{
                        "Concat": c['concat'],
                        "Bloque": c['bloque'],
                        "Nave": f"{c['nave']:02d}",
                        "Lado": c['lado'],
                        "Cama": c['cama'],
                        "Variedad": c['variedad'],
                        "F. Siembra": c['fecha_siembra_str'],
                        "Sem. Siembra": c['semana_siembra_str'],
                        "Sem. Pico": c['semana_pico_str'],
                        "Temporada": c['temporada']
                    } for c in cedulas_filtradas])

                    render_fiori_table_html(df_tbl_display, max_height="520px")

                    # Selector de cama para previsualizar
                    opciones_prev = [f"{c['concat']} — {c['variedad']} (Cama {c['cama']}, Bloque {c['bloque']})" for c in cedulas_filtradas]
                    sel_cama_prev = st.selectbox(
                        "Seleccionar Cama para Previsualizar:",
                        options=opciones_prev,
                        index=0,
                        key="sel_cama_preview_box"
                    )
                    idx_cama_sel = opciones_prev.index(sel_cama_prev) if sel_cama_prev in opciones_prev else 0
                    cedula_a_mostrar = cedulas_filtradas[idx_cama_sel]

                with c_prev:
                    st.markdown("##### Vista Previa Oficial (Etiqueta 100×55 mm)")
                    st.caption("Réplica monocromática exacta de cómo se imprimirá en el rollo:")
                    st.html(generar_cedula_html_card(cedula_a_mostrar))
                    st.info(
                        "**Especificaciones de Impresión:**\n"
                        "* **Dimensiones:** $100 \\times 55\\text{ mm}$ (Relación 1:1 vectorial).\n"
                        "* **Resolución:** 203 DPI (8 dots/mm) para cabezales Zebra / TSC / Honeywell.\n"
                        "* **Zona de Grapado:** Franja negra superior de $4.5\\text{ mm}$ para engrapar al cabezal de madera sin perforar datos."
                    )
            else:
                st.warning("No se encontraron camas que coincidan con los filtros seleccionados.")

    # =========================================================================
    # TAB 6: MAESTRO DE INFRAESTRUCTURA DE CAMAS (BLOQUE -> NAVE -> LADO -> CAMA)
    # =========================================================================
    with tab6:
        from app.services.ocupacion_service import (
            inicializar_o_generar_maestro_camas,
            obtener_maestro_camas_df,
            obtener_resumen_maestro_camas,
            actualizar_cama_maestro,
            marcar_nave_baja_maestro,
        )

        res_maestro = obtener_resumen_maestro_camas(db, semana_corte="S202648")
        st.markdown("#### Maestro Granular de Infraestructura Física (`maestro_camas_fisicas`)")
        st.caption(
            "Catálogo jerárquico Bloque -> Nave -> Lado (A/B) -> Cama (8 camas completas por nave: 4 en Lado A y 4 en Lado B) "
            f"con transición de {res_maestro['total_activas']:,} camas a {res_maestro['post_transicion']:,} camas desde S202648 "
            f"({res_maestro['bajas_programadas']} camas / 6 naves en baja programada)."
        )

        df_res_blq = res_maestro.get("por_bloque", pd.DataFrame())
        if not df_res_blq.empty:
            render_fiori_table_html(
                df_res_blq,
                cols_order=[
                    "Bloque", "Naves", "Camas_Activas", "Camas_Lado_A",
                    "Camas_Lado_B", "Bajas_S202648", "Camas_Post_S202648",
                    "Area_Estandar_m2", "Area_Total_m2"
                ],
                numeric_cols=[
                    "Naves", "Camas_Activas", "Camas_Lado_A", "Camas_Lado_B",
                    "Bajas_S202648", "Camas_Post_S202648", "Area_Estandar_m2", "Area_Total_m2"
                ],
                format_dict={
                    "Naves": "{:,.0f}",
                    "Camas_Activas": "{:,.0f}",
                    "Camas_Lado_A": "{:,.0f}",
                    "Camas_Lado_B": "{:,.0f}",
                    "Bajas_S202648": "{:,.0f}",
                    "Camas_Post_S202648": "{:,.0f}",
                    "Area_Estandar_m2": "{:,.3f}",
                    "Area_Total_m2": "{:,.1f}",
                },
                max_height="280px"
            )

        st.markdown("##### Administración de Bajas por Nave (S202648) y Excepciones Puntuales")
        c_f1, c_f2, c_f3 = st.columns([1.2, 1.2, 1.6])
        with c_f1:
            blq_sel = st.selectbox(
                "Filtrar Bloque",
                options=["Todos", "01", "02", "03", "04", "05", "06"],
                key="maestro_blq_sel"
            )
        df_maestro = obtener_maestro_camas_df(db, bloque=blq_sel)
        naves_disp = ["Todas"] + sorted(df_maestro["Nave"].unique().tolist()) if not df_maestro.empty else ["Todas"]
        with c_f2:
            nave_sel = st.selectbox("Filtrar Nave", options=naves_disp, key="maestro_nave_sel")
        with c_f3:
            lado_sel = st.selectbox("Filtrar Lado", options=["Todos", "A", "B"], key="maestro_lado_sel")

        df_m_filt = df_maestro.copy()
        if not df_m_filt.empty:
            if nave_sel != "Todas":
                df_m_filt = df_m_filt[df_m_filt["Nave"] == nave_sel]
            if lado_sel != "Todos":
                df_m_filt = df_m_filt[df_m_filt["Lado"] == lado_sel]
            render_fiori_table_html(
                df_m_filt[["Bloque", "Nave", "Lado", "Cama", "Cama_ID", "Area_m2", "Activa", "Semana_Baja"]].head(120),
                numeric_cols=["Area_m2", "Activa"],
                format_dict={"Area_m2": "{:,.3f}", "Activa": "{:.0f}"},
                max_height="320px"
            )

        col_adm1, col_adm2 = st.columns(2)
        with col_adm1:
            with st.container(border=True):
                st.markdown("**Programar / Revertir Baja de Nave (8 Camas)**")
                b_adm = st.selectbox("Bloque Nave", ["01", "02", "03", "04", "05", "06"], key="adm_b_nave")
                df_b_naves = obtener_maestro_camas_df(db, bloque=b_adm)
                n_opts = sorted(df_b_naves["Nave"].unique().tolist()) if not df_b_naves.empty else ["01"]
                n_adm = st.selectbox("Nave", n_opts, key="adm_n_nave")
                sb_adm = st.text_input("Semana de Baja (vacío para reactivar)", value="S202648", key="adm_sb_nave")
                if st.button("Aplicar Baja a Nave (8 camas)", key="btn_aplicar_baja_nave"):
                    res_n = marcar_nave_baja_maestro(db, b_adm, n_adm, semana_baja=sb_adm)
                    st.success(f"Nave {b_adm}-{n_adm} actualizada ({res_n['actualizadas']} camas).")
                    st.rerun()

        with col_adm2:
            with st.container(border=True):
                st.markdown("**Editar Excepción Puntual por Cama**")
                if not df_m_filt.empty:
                    c_opts = {f"B{r['Bloque']} · N{r['Nave']} · {r['Cama_ID']}": r for _, r in df_m_filt.head(80).iterrows()}
                    c_key = st.selectbox("Cama", list(c_opts.keys()), key="adm_cama_sel")
                    c_row = c_opts[c_key]
                    new_area = st.number_input("Área m²", min_value=5.0, max_value=120.0, value=float(c_row["Area_m2"]), step=0.1, key="adm_area_cama")
                    new_act = st.checkbox("Activa en operación", value=bool(c_row["Activa"] == 1), key="adm_act_cama")
                    new_sb = st.text_input("Semana Baja Cama", value=str(c_row["Semana_Baja"]), key="adm_sb_cama")
                    if st.button("Guardar Excepción de Cama", key="btn_guardar_cama_maestro"):
                        actualizar_cama_maestro(db, c_row["ID"], area_m2=new_area, activa=1 if new_act else 0, semana_baja=new_sb)
                        st.success(f"Cama {c_row['Cama_ID']} (Bloque {c_row['Bloque']}) actualizada.")
                        st.rerun()
                if st.button("Regenerar Malla Estándar (1,168 camas)", key="btn_regen_maestro_camas"):
                    res_g = inicializar_o_generar_maestro_camas(db, forzar=True)
                    st.success(f"Malla regenerada: {res_g['total']} camas.")
                    st.rerun()
