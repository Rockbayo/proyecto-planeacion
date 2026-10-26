import streamlit as st
import pandas as pd
import os
import altair as alt
from datetime import date
from app.services.ocupacion_service import (
    inicializar_o_cargar_capacidad,
    obtener_estado_ocupacion_actual,
    calcular_ocupacion_semanal_52w,
    calcular_balanceo_estacional,
    aplicar_nivelacion_quirurgica_picos,
    exportar_pedido_nivelado_excel,
    SEMANA_CORTE_REDUCCION_AREA,
    AREA_PRODUCTIVA_ACTUAL_M2,
    AREA_PRODUCTIVA_REDUCIDA_M2,
    AREA_PRODUCTIVA_TOTAL_M2,
    AREA_PRODUCTIVA_ANTERIOR_M2,
    FACTOR_AJUSTE_AREA,
    CAMAS_COMERCIALES_TOTALES,
    CAMAS_COMERCIALES_REDUCIDAS,
    CAMAS_REDUCIDAS_TOTALES,
    NAVES_REDUCIDAS_TOTALES,
    CAMAS_POR_BLOQUE_REDUCIDAS,
    NAVES_POR_BLOQUE_REDUCIDAS,
    CAPACIDAD_BLOQUES_ACTUAL,
    CAPACIDAD_BLOQUES_REDUCIDA,
    CAMAS_INV_TOTALES,
    CAMAS_TOTALES_INSTALADAS,
    CAPACIDAD_BLOQUES,
    META_TALLOS_M2_ANUAL,
    CICLOS_ANUALES_PROMEDIO,
    ANCHO_CAMA_M,
    LARGO_CAMA_M,
    AREA_NETA_CAMA_M2
)
from app.ui.styles import render_fiori_table_html


def render_ocupacion_module(db):
    """
    Módulo Ejecutivo de Ocupación de Camas y Espacio en Invernaderos (SAP Fiori Horizon).
    Modela la capacidad física instalada y la ocupación temporal de la finca a 52 semanas,
    integrando el plano de naves y camas contra el inventario vivo actual y el pedido consolidado.
    """
    # 1. Cargar o Inicializar Datos de Capacidad
    inicializar_o_cargar_capacidad(db)
    df_estado_actual = obtener_estado_ocupacion_actual(db)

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

    # =========================================================================
    # 4 TARJETAS EJECUTIVAS HOMOGÉNEAS (122PX) DE CAPACIDAD FÍSICA
    # =========================================================================
    c1, c2, c3, c4 = st.columns(4)

    with c1:
        with st.container(border=True):
            st.markdown(f"""
            <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                <div style="display: flex; justify-content: space-between; align-items: center;">
                    <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">📐 Área Productiva Finca</span>
                    <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 5px; border-radius: 4px; background: #E8F4FD; color: #0070F2;">Vigente</span>
                </div>
                <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                    {AREA_PRODUCTIVA_ACTUAL_M2:,.0f} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">m²</small>
                </div>
                <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                    <div style="width: 100%; height: 100%; background-color: #0070F2; border-radius: 3px;"></div>
                </div>
                <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                    Comercial: <b>{area_com_tot:,.0f} m²</b> | Reducción S2648
                </div>
            </div>
            """, unsafe_allow_html=True)

    with c2:
        with st.container(border=True):
            pct_camas_post = (CAMAS_COMERCIALES_REDUCIDAS / CAMAS_COMERCIALES_TOTALES * 100.0) if CAMAS_COMERCIALES_TOTALES > 0 else 100.0
            st.markdown(f"""
            <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                <div style="display: flex; justify-content: space-between; align-items: center;">
                    <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🛏️ Capacidad de Camas</span>
                    <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 5px; border-radius: 4px; background: #F1F5F9; color: #475569;">Instalada</span>
                </div>
                <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                    {camas_com_tot:,} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">camas</small>
                </div>
                <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                    <div style="width: {pct_camas_post:.1f}%; height: 100%; background-color: #64748B; border-radius: 3px;"></div>
                </div>
                <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                    Post-reducción: <b>{CAMAS_COMERCIALES_REDUCIDAS:,.0f} camas</b> (-48)
                </div>
            </div>
            """, unsafe_allow_html=True)

    with c3:
        with st.container(border=True):
            col_occ = "#0070F2" if pct_com_occ < 85 else ("#047857" if pct_com_occ <= 95 else "#D97706")
            st.markdown(f"""
            <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                <div style="display: flex; justify-content: space-between; align-items: center;">
                    <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">📊 Ocupación Factual Hoy</span>
                    <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 5px; border-radius: 4px; background: #EFF6FF; color: #1D4ED8;">{pct_com_occ:.1f}% Ocupado</span>
                </div>
                <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                    {camas_com_occ:,} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">/ {camas_com_tot:,} camas</small>
                </div>
                <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                    <div style="width: {min(100.0, pct_com_occ):.1f}%; height: 100%; background-color: {col_occ}; border-radius: 3px;"></div>
                </div>
                <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                    Disponibles hoy: <b>{camas_com_lib:,} camas libres</b>
                </div>
            </div>
            """, unsafe_allow_html=True)

    with c4:
        with st.container(border=True):
            st.markdown(f"""
            <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                <div style="display: flex; justify-content: space-between; align-items: center;">
                    <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🔄 Rotación y Productividad</span>
                    <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 5px; border-radius: 4px; background: #ECFDF5; color: #047857;">{META_TALLOS_M2_ANUAL:.0f} tallos/m²</span>
                </div>
                <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                    {CICLOS_ANUALES_PROMEDIO:.1f} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">ciclos/año</small>
                </div>
                <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                    <div style="width: 100%; height: 100%; background-color: #047857; border-radius: 3px;"></div>
                </div>
                <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                    Duración media: <b>~14.9 sem</b> / ciclo completo
                </div>
            </div>
            """, unsafe_allow_html=True)

    st.markdown("")

    # =========================================================================
    # PESTAÑAS DEL MÓDULO (INMEDIATAMENTE DEBAJO DE LAS 4 TARJETAS)
    # =========================================================================
    tab1, tab2, tab3, tab4 = st.tabs([
        "🔍 Diagnóstico Físico Actual de Bloques",
        "📈 Curva de Ocupación 52 Semanas (Cruzada con Pedido)",
        "⚖️ Balanceo Estacional & Plan de Transición",
        "🗺️ Heatmap Espacial de Finca"
    ])

    # =========================================================================
    # TAB 1: DIAGNÓSTICO ACTUAL DE BLOQUES
    # =========================================================================
    with tab1:
        st.markdown("#### 🏢 Estado Físico Actual de la Finca")
        st.caption(
            "Auditoría de camas físicas reales y área productiva ocupada en campo por el inventario vivo actual "
            "frente al plano estructural de naves y bloques (`Planos sección.csv`)."
        )

        # Identificar bloques comerciales con camas libres en tiempo real
        bloques_con_libres = df_comercial[df_comercial['Camas_Libres_Hoy'] > 0]
        if not bloques_con_libres.empty:
            desglose_k4 = "En " + ", ".join([f"B{r['Bloque']}" for _, r in bloques_con_libres.iterrows()])
            desglose_tooltip = ", ".join([f"Bloque {r['Bloque']} ({int(r['Camas_Libres_Hoy'])} camas libres)" for _, r in bloques_con_libres.iterrows()])
        else:
            desglose_k4 = "0 bloques libres"
            desglose_tooltip = "Todos los bloques comerciales al 100% de ocupación"

        # 4 Sub-tarjetas de diagnóstico
        k1, k2, k3, k4 = st.columns(4)
        with k1:
            with st.container(border=True):
                st.markdown(f"""
                <div style="min-height: 88px; height: 88px; display: flex; flex-direction: column; justify-content: space-between;">
                    <div style="font-size: 0.78rem; font-weight: 600; color: #475569;">Camas Físicas Ocupadas</div>
                    <div style="font-size: 1.35rem; font-weight: 700; color: #131E29;">{camas_com_occ:,} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">camas</small></div>
                    <div style="font-size: 0.72rem; color: #0070F2; font-weight: 600; border-top: 1px solid #EDF0F2; padding-top: 3px;">{pct_com_occ:.1f}% Ocupación Global</div>
                </div>
                """, unsafe_allow_html=True)

        with k2:
            with st.container(border=True):
                pct_lib = (camas_com_lib / camas_com_tot * 100.0) if camas_com_tot > 0 else 0.0
                st.markdown(f"""
                <div style="min-height: 88px; height: 88px; display: flex; flex-direction: column; justify-content: space-between;">
                    <div style="font-size: 0.78rem; font-weight: 600; color: #475569;">Camas Libres Disponibles</div>
                    <div style="font-size: 1.35rem; font-weight: 700; color: #047857;">{camas_com_lib:,} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">camas</small></div>
                    <div style="font-size: 0.72rem; color: #047857; font-weight: 600; border-top: 1px solid #EDF0F2; padding-top: 3px;">{pct_lib:.1f}% Disponibilidad Inmediata</div>
                </div>
                """, unsafe_allow_html=True)

        with k3:
            with st.container(border=True):
                st.markdown(f"""
                <div style="min-height: 88px; height: 88px; display: flex; flex-direction: column; justify-content: space-between;">
                    <div style="font-size: 0.78rem; font-weight: 600; color: #475569;">Lotes Sembrados en Campo</div>
                    <div style="font-size: 1.35rem; font-weight: 700; color: #131E29;">{lotes_com_tot:,} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">lotes</small></div>
                    <div style="font-size: 0.72rem; color: #64748B; border-top: 1px solid #EDF0F2; padding-top: 3px;">{camas_compartidas_tot} camas multivariedad</div>
                </div>
                """, unsafe_allow_html=True)

        with k4:
            with st.container(border=True):
                st.markdown(f"""
                <div style="min-height: 88px; height: 88px; display: flex; flex-direction: column; justify-content: space-between;">
                    <div style="font-size: 0.78rem; font-weight: 600; color: #475569;">Área Disponible Inmediata</div>
                    <div style="font-size: 1.35rem; font-weight: 700; color: #131E29;">{area_com_lib:,.0f} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">m²</small></div>
                    <div style="font-size: 0.72rem; color: #0070F2; font-weight: 600; border-top: 1px solid #EDF0F2; padding-top: 3px;">{desglose_k4}</div>
                </div>
                """, unsafe_allow_html=True)

        st.markdown("")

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

        col_d_csv1, col_d_csv2 = st.columns([3, 1], vertical_alignment="bottom")
        with col_d_csv1:
            st.markdown("##### 📋 Desglose Físico por Bloque (Planos Sección vs. Inventario Vivo)")
        with col_d_csv2:
            st.download_button(
                "📥 Descargar Censo Bloques (CSV)",
                df_display_diag.to_csv(index=False).encode('utf-8'),
                file_name=f"Estado_Fisico_Bloques_{date.today()}.csv",
                mime="text/csv",
                width="stretch"
            )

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

        cols_diag_order = list(col_map_diag.values())
        cols_diag_num = [
            'Naves', 'Capacidad (Camas)', 'Camas Ocupadas', 'Camas Libres',
            'Ocupación (%)', 'Lotes Sembrados', 'Camas Multivariedad',
            'Área Productiva (m²)', 'Área Ocupada (m²)', 'Área Libre (m²)'
        ]

        format_diag = {
            'Naves': '{:,.0f}',
            'Capacidad (Camas)': '{:,.0f}',
            'Camas Ocupadas': '{:,.0f}',
            'Camas Libres': '{:,.0f}',
            'Ocupación (%)': '{:.1f}%',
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
            total_col="Camas Ocupadas",
            max_height="420px"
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

        st.info(f"""
        💡 **Capacidad Física y Disponibilidad Operativa:**
        1. **Distribución de Ocupación por Bloque:** {b_llenos_str}
        2. **Camas Multivariedad:** Existen **{camas_compartidas_tot} camas** compartidas que albergan 2 o más variedades sembradas simultáneamente.
        3. **Variabilidad de Eras:** El área promedio de cama varía entre **{m2_min:.2f} m²** (Bloque {b_min}) y **{m2_max:.2f} m²** (Bloque {b_max}).
        4. **Disponibilidad Inmediata:** La finca cuenta hoy con **{camas_com_lib:,} camas libres** ({area_com_lib:,.0f} m²) para recepcionar nuevas siembras sin generar sobreocupación.
        """)

    # =========================================================================
    # TAB 2: CURVA DE OCUPACIÓN 52 SEMANAS (CRUZADA CON PEDIDO)
    # =========================================================================
    with tab2:
        st.markdown("#### 📈 Proyección Dinámica de Ocupación a 52 Semanas")
        st.caption(
            "Esta curva proyecta la ocupación temporal de camas semana a semana cruzando el **inventario vivo en campo** "
            "(cosecha según curvas dinámicas + 1 semana de descanso post-corte) contra el **Pedido Consolidado de Material Vegetal**."
        )

        df_52w, df_bloques_52w = calcular_ocupacion_semanal_52w(db)
        res_op_b = aplicar_nivelacion_quirurgica_picos(db, df_52w=df_52w)
        df_niv = res_op_b.get("df_semanal_nivelado", pd.DataFrame())
        kpis_niv = res_op_b.get("kpis_nivelacion", {})

        col_c1, col_c2 = st.columns([1.6, 1.4], vertical_alignment="bottom")
        with col_c1:
            modo_vista = st.radio(
                "Seleccionar Escenario de Proyección:",
                [
                    "Plan Operativo Vigente",
                    "Plan Base (Referencia)",
                    "Comparativa de Planes"
                ],
                horizontal=True
            )

        with col_c2:
            bloques_disponibles = sorted([b for b in df_bloques_52w['Bloque'].unique() if b != 'INV'])
            bloques_opciones = ["Todos los Bloques Comerciales (01-06)"] + bloques_disponibles + ["INV"]
            sel_bloque = st.selectbox("Filtrar por Bloque:", bloques_opciones)

        # Preparación de datos para visualización
        es_todos = sel_bloque.startswith("Todos")

        if es_todos:
            techo_camas = CAMAS_COMERCIALES_TOTALES
            techo_reducido = CAMAS_COMERCIALES_REDUCIDAS
            bloque_subtitulo = "Toda la Finca (1,168 Camas Vigentes / 1,120 Camas Post-Reducción)"

            if not df_niv.empty:
                df_plot = pd.merge(df_52w, df_niv[['Semana', 'Camas_Niveladas_OpB', 'Ocupacion_Nivelada_%']], on='Semana', how='left')
                df_plot['Camas_Niveladas_OpB'] = df_plot['Camas_Niveladas_OpB'].fillna(df_plot['Camas_Ocupadas'])
                df_plot['Camas_Niveladas_OpB'] = df_plot[['Camas_Ocupadas', 'Camas_Niveladas_OpB']].max(axis=1)

                sem_ints = df_plot['Semana'].astype(str).str.replace('S', '').apply(lambda x: int(x) if x.isdigit() else 0)
                techo_sems = sem_ints.apply(lambda s: CAMAS_COMERCIALES_REDUCIDAS if s >= SEMANA_CORTE_REDUCCION_AREA else CAMAS_COMERCIALES_TOTALES)
                df_plot['Ocupacion_Nivelada_%'] = ((df_plot['Camas_Niveladas_OpB'] / techo_sems) * 100.0).round(1)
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
                bloque_subtitulo = f"Bloque {sel_bloque} (Capacidad: {int(techo_camas)} Camas hoy / {int(techo_reducido)} Camas post-reducción)"
            else:
                bloque_subtitulo = f"Bloque {sel_bloque} (Capacidad: {int(techo_camas)} Camas - Sin Afectación de Reducción)"

            df_plot = df_bloques_52w[df_bloques_52w['Bloque'] == sel_bloque].copy()

        if 'Semana_Label' not in df_plot.columns:
            df_plot['Semana_Label'] = df_plot['Semana'].apply(lambda s: f"S{str(s)[2:]}")

        orden_cronologico = list(df_plot['Semana_Label'].unique())

        # 1. Techo Físico Instalado (Línea Roja Discontinua)
        df_rule_inst = pd.DataFrame([{'Techo_Instalado': techo_camas}])
        rule_techo_inst = alt.Chart(df_rule_inst).mark_rule(
            color='#DC2626',
            strokeDash=[6, 4],
            strokeWidth=2.2
        ).encode(
            y='Techo_Instalado:Q',
            tooltip=[alt.Tooltip('Techo_Instalado:Q', title=f'Capacidad Instalada ({int(techo_camas)} Camas)')]
        )

        # 2. Techo Post-Reducción de Área (Línea Naranja Discontinua)
        df_rule_red = pd.DataFrame([{'Techo_Reducido': techo_reducido}])
        rule_techo_red = alt.Chart(df_rule_red).mark_rule(
            color='#EA580C',
            strokeDash=[4, 4],
            strokeWidth=2
        ).encode(
            y='Techo_Reducido:Q',
            tooltip=[alt.Tooltip('Techo_Reducido:Q', title=f'Capacidad Post-Reducción ({techo_reducido:.1f} Camas)')]
        )

        # 3. Franja Óptima (85% a 95% - Verde Esmeralda)
        df_band = pd.DataFrame([{
            'min_opt': techo_camas * 0.85,
            'max_opt': techo_camas * 0.95
        }])
        band_opt = alt.Chart(df_band).mark_rect(opacity=0.15, color='#059669').encode(
            y='min_opt:Q',
            y2='max_opt:Q'
        )

        base_chart = alt.Chart(df_plot).encode(
            x=alt.X('Semana_Label:N', sort=orden_cronologico, title='Semana Operativa (Cronológica)', axis=alt.Axis(labelAngle=-45))
        )

        if modo_vista == "Plan Operativo Vigente":
            mostrar_total = st.checkbox("Mostrar además curva de Ocupación Total en Suelo (Vivo + Siembras)", value=True)

            lineas_a_graficar = ['Camas_Inventario_Vivo', 'Camas_Siembras_Futuras']
            mapa_nombres = {
                'Camas_Inventario_Vivo': '1. Inventario Vivo en Suelo (Lotes Actuales)',
                'Camas_Siembras_Futuras': '2. Siembras Proyectadas (Enraizamiento / Pedido)'
            }
            mapa_colores = {
                '1. Inventario Vivo en Suelo (Lotes Actuales)': '#059669',
                '2. Siembras Proyectadas (Enraizamiento / Pedido)': '#0070F2'
            }

            if mostrar_total:
                lineas_a_graficar.append('Camas_Niveladas_OpB')
                mapa_nombres['Camas_Niveladas_OpB'] = '3. Ocupación Total en Suelo (Vivo + Siembras)'
                mapa_colores['3. Ocupación Total en Suelo (Vivo + Siembras)'] = '#7C3AED'

            cols_id = ['Semana', 'Semana_Label', 'Temporada', 'Camas_Siembra', 'Esquejes_Siembra', 'Ocupacion_Nivelada_%']
            cols_id_limpias = [c for c in cols_id if c in df_plot.columns and c not in lineas_a_graficar]

            df_melt = pd.melt(
                df_plot,
                id_vars=cols_id_limpias,
                value_vars=lineas_a_graficar,
                var_name='Tipo_Curva',
                value_name='Camas'
            )
            df_melt['Tipo_Curva'] = df_melt['Tipo_Curva'].map(mapa_nombres)

            domain_colores = list(mapa_colores.keys())
            range_colores = [mapa_colores[k] for k in domain_colores]

            line_chart = alt.Chart(df_melt).mark_line(point=True, strokeWidth=2.6).encode(
                x=alt.X('Semana_Label:N', sort=orden_cronologico, title='Semana Operativa (Cronológica)', axis=alt.Axis(labelAngle=-45)),
                y=alt.Y('Camas:Q', title='Camas Ocupadas en Suelo', scale=alt.Scale(domain=[0, techo_camas * 1.15])),
                color=alt.Color(
                    'Tipo_Curva:N',
                    scale=alt.Scale(domain=domain_colores, range=range_colores),
                    legend=alt.Legend(title='Curvas de Capacidad', orient='top', labelFontSize=12, symbolSize=100)
                ),
                tooltip=[
                    'Semana_Label:N', 'Semana:N', 'Temporada:N', 'Tipo_Curva:N',
                    alt.Tooltip('Camas:Q', title='Camas en Curva', format='.1f'),
                    alt.Tooltip('Camas_Siembra:Q', title='Siembras Semanales (Camas)', format='.1f'),
                    alt.Tooltip('Esquejes_Siembra:Q', title='Siembras Semanales (Esquejes)', format=',d'),
                    alt.Tooltip('Ocupacion_Nivelada_%:Q', title='Ocupación Total (%)', format='.1f')
                ]
            )
            titulo_grafico = f"Curvas de Ocupación: Inventario Vivo vs. Siembras de Enraizamiento [{bloque_subtitulo}]"
            chart_final = band_opt + line_chart + rule_techo_inst + rule_techo_red

        elif modo_vista == "Plan Base (Referencia)":
            line_chart = base_chart.mark_line(point=True, color='#94A3B8', strokeWidth=2.5).encode(
                y=alt.Y('Camas_Plan_Original:Q', title='Camas Requeridas (Plan Base)', scale=alt.Scale(domain=[0, techo_camas * 1.15])),
                tooltip=[
                    'Semana_Label:N', 'Semana:N', 'Temporada:N',
                    alt.Tooltip('Camas_Siembra:Q', title='Siembras Semanales (Camas)', format='.1f'),
                    alt.Tooltip('Esquejes_Siembra:Q', title='Siembras Semanales (Esquejes)', format=',d'),
                    alt.Tooltip('Camas_Plan_Original:Q', title='Camas Requeridas (Base)', format='.1f'),
                    alt.Tooltip('Ocupacion_Original_%:Q', title='Ocupación Base (%)', format='.1f'),
                    'Estado_Capacidad:N'
                ]
            )
            titulo_grafico = f"Curva de Ocupación - Plan Base (Referencia) [{bloque_subtitulo}]"
            chart_final = band_opt + line_chart + rule_techo_inst + rule_techo_red

        else: # Comparativa de Planes
            line_orig = base_chart.mark_line(point=False, color='#94A3B8', strokeDash=[4, 3], strokeWidth=2.0).encode(
                y=alt.Y('Camas_Plan_Original:Q', title='Camas Requeridas', scale=alt.Scale(domain=[0, techo_camas * 1.15])),
                tooltip=['Semana_Label:N', 'Semana:N', 'Temporada:N', alt.Tooltip('Camas_Plan_Original:Q', title='Plan Base (Camas)', format='.1f')]
            )
            line_adj = base_chart.mark_line(point=True, color='#0070F2', strokeWidth=2.8).encode(
                y='Camas_Niveladas_OpB:Q',
                tooltip=['Semana_Label:N', 'Semana:N', 'Temporada:N', alt.Tooltip('Camas_Niveladas_OpB:Q', title='Plan Vigente (Camas)', format='.1f')]
            )
            titulo_grafico = f"Comparativa: Plan Base (Gris Pizarra) vs. Plan Vigente (Azul SAP Fiori) [{bloque_subtitulo}]"
            chart_final = band_opt + line_orig + line_adj + rule_techo_inst + rule_techo_red

        chart_render = chart_final.properties(height=380, title=titulo_grafico)
        st.altair_chart(chart_render, width="stretch")

        st.caption(f"📌 **Línea Roja Discontinua:** Capacidad física instalada ({int(techo_camas)} camas). | **Línea Naranja:** Capacidad post-reducción ({techo_reducido:.0f} camas). | **Franja Verde:** Rango operativo óptimo (85%-95%).")

        st.info("""
        💡 **Distinción Clave entre Inventario Vivo, Siembras de Enraizamiento y Cosecha San Valentín:**
        * 🟢 **Línea Verde (Inventario Vivo en Suelo):** Muestra el decaimiento natural del cultivo actual a medida que se cosechan los lotes en tierra.
        * 🔵 **Línea Azul (Siembras Proyectadas de Enraizamiento):** Demuestra cómo el material vegetal ingresa ordenadamente a campo sin saturar las camas.
        * 🟣 **Coexistencia y Relevo:** Durante las semanas de siembra de San Valentín (S2643-S2647), las nuevas eradas relevan exactamente las camas liberadas por la flor cortada.
        """)

        # Tabla Semanal Detallada
        with st.expander(f"📊 Ver Detalle Semana a Semana (52 Semanas) - {bloque_subtitulo}", expanded=False):
            df_plot_tbl = df_plot.copy()
            df_plot_tbl['Diferencia_Camas'] = (df_plot_tbl['Camas_Plan_Original'] - df_plot_tbl['Camas_Niveladas_OpB']).round(1)
            df_plot_tbl['Ahorro_Esquejes'] = (df_plot_tbl['Diferencia_Camas'] * 5200).round().astype(int)

            col_map_tbl = {
                "Semana_Label": "Semana Ops",
                "Temporada": "Temporada / Etapa",
                "Camas_Siembra": "Siembra (Camas)",
                "Esquejes_Siembra": "Siembra (Esquejes)",
                "Camas_Inventario_Vivo": "Camas Vivo en Suelo",
                "Camas_Siembras_Futuras": "Camas Siembras Proy.",
                "Camas_Niveladas_OpB": "Camas Total en Suelo",
                "Ocupacion_Nivelada_%": "Ocup. Vigente (%)",
                "Camas_Plan_Original": "Camas Plan Base",
                "Diferencia_Camas": "Diferencia Camas",
                "Ahorro_Esquejes": "Diferencia Esquejes"
            }
            cols_avail = [c for c in col_map_tbl.keys() if c in df_plot_tbl.columns]
            df_tbl_display = df_plot_tbl[cols_avail].rename(columns={c: col_map_tbl[c] for c in cols_avail}).copy()

            col_t_csv1, col_t_csv2 = st.columns([3, 1], vertical_alignment="bottom")
            with col_t_csv1:
                st.caption("Detalle cronológico de ocupación temporal, siembras proyectadas y balance de capacidad.")
            with col_t_csv2:
                st.download_button(
                    "📥 Descargar Detalle 52 Semanas (CSV)",
                    df_tbl_display.to_csv(index=False).encode('utf-8'),
                    file_name=f"Ocupacion_52_Semanas_{date.today()}.csv",
                    mime="text/csv",
                    width="stretch"
                )

            cols_order_52 = [col_map_tbl[c] for c in cols_avail]
            num_cols_52 = [c for c in cols_order_52 if c not in ["Semana Ops", "Temporada / Etapa"]]

            format_52 = {
                "Siembra (Camas)": "{:,.1f}",
                "Siembra (Esquejes)": "{:,.0f}",
                "Camas Vivo en Suelo": "{:,.1f}",
                "Camas Siembras Proy.": "{:,.1f}",
                "Camas Total en Suelo": "{:,.1f}",
                "Ocup. Vigente (%)": "{:.1f}%",
                "Camas Plan Base": "{:,.1f}",
                "Diferencia Camas": "{:+,.1f}",
                "Diferencia Esquejes": "{:+,.0f}"
            }

            render_fiori_table_html(
                df_tbl_display,
                cols_order=cols_order_52,
                numeric_cols=num_cols_52,
                format_dict=format_52,
                total_col="Diferencia Camas",
                highlight_dif=True,
                max_height="400px"
            )

    # =========================================================================
    # TAB 3: BALANCEO ESTACIONAL & PLAN DE TRANSICIÓN
    # =========================================================================
    with tab3:
        st.markdown("#### ⚖️ Balance Operativo Estacional y Transición de Capacidad")
        st.caption(
            f"Parámetros operativos de balance estacional, cronograma de reducción de área física "
            f"(**64,878 m² ➔ {AREA_PRODUCTIVA_REDUCIDA_M2:,.0f} m²**) y programación de paradas y descansos de bloques."
        )

        bal_info = calcular_balanceo_estacional(df_52w)
        kpis = bal_info['kpis_maestros']

        # 4 TARJETAS EJECUTIVAS DE PARÁMETROS ESTACIONALES (122PX)
        cb1, cb2, cb3, cb4 = st.columns(4)

        with cb1:
            with st.container(border=True):
                st.markdown(f"""
                <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                    <div style="display: flex; justify-content: space-between; align-items: center;">
                        <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">Capacidad Máxima Vigente</span>
                        <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 5px; border-radius: 4px; background: #E8F4FD; color: #0070F2;">Vigente</span>
                    </div>
                    <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                        {CAMAS_COMERCIALES_TOTALES:.0f} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">camas</small>
                    </div>
                    <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                        <div style="width: 100%; height: 100%; background-color: #0070F2; border-radius: 3px;"></div>
                    </div>
                    <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                        1,168 camas comerciales disponibles
                    </div>
                </div>
                """, unsafe_allow_html=True)

        with cb2:
            with st.container(border=True):
                pico_camas = kpis_niv.get('max_camas_nivelado', 1168)
                st.markdown(f"""
                <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                    <div style="display: flex; justify-content: space-between; align-items: center;">
                        <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">Pico Máximo Proyectado</span>
                        <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 5px; border-radius: 4px; background: #ECFDF5; color: #047857;">100% Utilización</span>
                    </div>
                    <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                        {pico_camas:.0f} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">camas</small>
                    </div>
                    <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                        <div style="width: 100%; height: 100%; background-color: #047857; border-radius: 3px;"></div>
                    </div>
                    <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                        Tope estricto de seguridad agronómica
                    </div>
                </div>
                """, unsafe_allow_html=True)

        with cb3:
            with st.container(border=True):
                sems_plenas = kpis_niv.get('semanas_intactas_100pct', 42)
                st.markdown(f"""
                <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                    <div style="display: flex; justify-content: space-between; align-items: center;">
                        <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">Semanas con Ocupación Plena</span>
                        <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 5px; border-radius: 4px; background: #EFF6FF; color: #1D4ED8;">Alta Eficiencia</span>
                    </div>
                    <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                        {sems_plenas} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">semanas</small>
                    </div>
                    <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                        <div style="width: {(sems_plenas/52.0*100.0):.1f}%; height: 100%; background-color: #1D4ED8; border-radius: 3px;"></div>
                    </div>
                    <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                        81% del año con utilización sobre 85%
                    </div>
                </div>
                """, unsafe_allow_html=True)

        with cb4:
            with st.container(border=True):
                st.markdown(f"""
                <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                    <div style="display: flex; justify-content: space-between; align-items: center;">
                        <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">Capacidad Post-Reducción</span>
                        <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 5px; border-radius: 4px; background: #FEF3C7; color: #B45309;">S2648</span>
                    </div>
                    <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                        {CAMAS_COMERCIALES_REDUCIDAS:.0f} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">camas</small>
                    </div>
                    <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                        <div style="width: 95.9%; height: 100%; background-color: #B45309; border-radius: 3px;"></div>
                    </div>
                    <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                        -48 camas (6 naves B01, B04 y B06)
                    </div>
                </div>
                """, unsafe_allow_html=True)

        st.markdown("")

        # Gobernanza S&OP: Cronograma y Ventana Congelada (24 Semanas)
        with st.container(border=True):
            st.markdown("##### 🏛️ Gobernanza S&OP: Cronograma de Transición y Ventana Congelada (24 Semanas)")
            st.markdown(f"""
            * **Cronograma de Transición de Área Física:**
              - **Vigente Hoy (hasta S2647):** Área comercial de **64,878 m²** (1,168 camas comerciales).
              - **A partir de Semana 2648:** Reducción física a **{AREA_PRODUCTIVA_REDUCIDA_M2:,.0f} m²** ($-2,666$ m², equivalentes a 48 camas en 6 naves distribuidas en Bloques 01, 04 y 06).
            * **Alcance del Módulo de Ocupación:** Este módulo establece los techos físicos de capacidad (**1,168 camas** hoy / **1,120 camas** post-reducción),
              monitorea la ocupación en picos estacionales (San Valentín y Madres) y programa descansos y paradas de bloques en temporadas valle (Summer).
            * **Regla Inmutable de Ventana Congelada (24 Semanas):** Los pedidos regulares en firme aplican a partir de la semana actual $+24$,
              totalmente calibrados bajo el régimen de capacidad física y dimensionados por bloque de destino.
            """)

        st.markdown("")
        st.markdown("##### 🛠️ Simulación de Parada Programada de Bloques en Summer (Ahorro Operativo)")
        st.caption(
            "Durante las 17 semanas de Summer, la demanda requiere solo **~750 a 790 camas ocupadas** de las 1,168 disponibles. "
            "En vez de operar con camas vacías salpicadas en los 6 bloques, la configuración óptima agrupa la producción en bloques continuos:"
        )

        c_s1, c_s2 = st.columns(2)
        with c_s1:
            st.success("""
            **Bloques Activos al 100% en Summer (752 Camas):**
            * Bloque 01: 240 camas
            * Bloque 02: 160 camas
            * Bloque 05: 160 camas
            * Bloque 06: 192 camas
            * **Total Activo:** 752 camas (cubre el 95% del plan de verano con máxima eficiencia operativa).
            """)
        with c_s2:
            st.info("""
            **Bloques en Parada y Mantenimiento Mayor (416 Camas):**
            * Bloque 03: 184 camas (11,155 m²)
            * Bloque 04: 232 camas (12,744 m²)
            * **Total en Descanso:** 416 camas (~23,899 m²).
            * **Ahorro:** Apagado de iluminación fotoperíodo, ahorro de agua y ventana para solarización profunda de suelos.
            """)

    # =========================================================================
    # TAB 4: HEATMAP ESPACIAL DE FINCA
    # =========================================================================
    with tab4:
        st.markdown("#### 🗺️ Mapa Espacial de Ocupación por Bloque (Matriz Gantt de Finca)")
        st.caption(
            "Visualiza el nivel de ocupación de cada bloque a lo largo de las semanas para programar exactamente "
            "en qué bloque y nave se ubicará cada ciclo de siembra."
        )

        df_heat = df_bloques_52w.copy()
        cap_dict = {r['Bloque']: r['Camas_Capacidad'] for _, r in df_estado_actual.iterrows()}
        df_heat['Capacidad'] = df_heat['Bloque'].map(cap_dict).fillna(1)
        df_heat['Ocupacion_%'] = (df_heat['Camas_Ocupadas'] / df_heat['Capacidad'] * 100.0).round(1)

        heat_chart = alt.Chart(df_heat).mark_rect().encode(
            x=alt.X('Semana_Label:N', title='Semana Operativa', axis=alt.Axis(labelAngle=-45)),
            y=alt.Y('Bloque:N', title='Bloque de la Finca', sort=['INV', '01', '02', '03', '04', '05', '06']),
            color=alt.Color('Ocupacion_%:Q', title='Ocupación (%)', scale=alt.Scale(
                scheme='greens',
                domain=[0, 100]
            )),
            tooltip=['Bloque:N', 'Semana_Label:N', 'Semana:N', 'Camas_Ocupadas:Q', 'Ocupacion_%:Q']
        ).properties(
            height=320,
            title="Matriz de Ocupación Espacial: Bloques vs. Semanas"
        )

        st.altair_chart(heat_chart, width="stretch")
        st.caption("🟢 **Escala de Color:** Verde oscuro = Bloque con alta ocupación (85-100%). Verde claro = Bloque con camas libres disponibles para nuevas siembras.")
