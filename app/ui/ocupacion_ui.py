import streamlit as st
import pandas as pd
import altair as alt
from datetime import date, timedelta
from app.services.ocupacion_service import (
    inicializar_o_cargar_capacidad,
    obtener_estado_ocupacion_actual,
    calcular_ocupacion_semanal_52w,
    aplicar_nivelacion_quirurgica_picos,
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
from app.ui.styles import render_fiori_table_html, render_fiori_status_band
from app.services.cedula_service import (
    obtener_cedulas_inventario_vivo,
    generar_pdf_cedulas_rollo,
    generar_cedula_html_card,
    render_boton_impresion_directa
)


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
    tab1, tab2, tab3, tab4, tab5 = st.tabs([
        "Diagnóstico Físico Actual de Bloques",
        "Curva de Ocupación 52 Semanas (Cruzada con Pedido)",
        "Balanceo Estacional & Plan de Transición",
        "Heatmap Espacial de Finca",
        "Cédulas de Cama (100×55 mm)"
    ])

    # =========================================================================
    # TAB 1: DIAGNÓSTICO ACTUAL DE BLOQUES (SIN TARJETAS REDUNDANTES)
    # =========================================================================
    with tab1:
        st.markdown("#### Estado Físico Actual de Bloques en Campo")
        st.caption(
            "Auditoría física de camas reales, área productiva y nivel de ocupación por bloque frente a planos de sección (`Planos sección.csv`)."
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

        col_d_csv1, col_d_csv2 = st.columns([3, 1], vertical_alignment="bottom")
        with col_d_csv1:
            st.markdown("##### Desglose Físico por Bloque (Planos Sección vs. Inventario Vivo)")
        with col_d_csv2:
            st.download_button(
                "Descargar Censo Bloques (CSV)",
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

        st.info(f"""
        **Capacidad Física y Disponibilidad Operativa:**
        1. **Distribución de Ocupación por Bloque:** {b_llenos_str}
        2. **Camas Multivariedad:** Existen **{camas_compartidas_tot} camas** compartidas que albergan 2 o más variedades sembradas simultáneamente.
        3. **Variabilidad de Eras:** El área promedio de cama varía entre **{m2_min:.2f} m²** (Bloque {b_min}) y **{m2_max:.2f} m²** (Bloque {b_max}).
        4. **Disponibilidad Inmediata:** La finca cuenta hoy con **{camas_com_lib:,} camas libres** ({area_com_lib:,.0f} m²) para recepcionar nuevas siembras sin generar sobreocupación.
        """)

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
            bloque_subtitulo = f"Toda la Finca ({int(techo_camas)} Camas Nominales / {int(techo_reducido)} Camas Programadas)"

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
                bloque_subtitulo = f"Bloque {sel_bloque} (Capacidad: {int(techo_camas)} Camas nominales / {int(techo_reducido)} Camas programadas)"
            else:
                bloque_subtitulo = f"Bloque {sel_bloque} (Capacidad: {int(techo_camas)} Camas - Sin Afectación de Transición)"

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
            tooltip=[alt.Tooltip('Techo_Instalado:Q', title=f'Capacidad Nominal ({int(techo_camas)} Camas)')]
        )

        # 2. Techo Operativo Programado (Línea Naranja Discontinua)
        df_rule_red = pd.DataFrame([{'Techo_Reducido': techo_reducido}])
        rule_techo_red = alt.Chart(df_rule_red).mark_rule(
            color='#EA580C',
            strokeDash=[4, 4],
            strokeWidth=2
        ).encode(
            y='Techo_Reducido:Q',
            tooltip=[alt.Tooltip('Techo_Reducido:Q', title=f'Capacidad Operativa Programada ({techo_reducido:.1f} Camas)')]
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
                '1. Inventario Vivo en Suelo (Lotes Actuales)': '#334155',
                '2. Siembras Proyectadas (Enraizamiento / Pedido)': '#3B82F6'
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
            line_adj = base_chart.mark_line(point=True, color='#1E3A8A', strokeWidth=2.8).encode(
                y='Camas_Niveladas_OpB:Q',
                tooltip=['Semana_Label:N', 'Semana:N', 'Temporada:N', alt.Tooltip('Camas_Niveladas_OpB:Q', title='Plan Vigente (Camas)', format='.1f')]
            )
            titulo_grafico = f"Comparativa: Plan Base (Gris Pizarra) vs. Plan Vigente (Azul Ejecutivo) [{bloque_subtitulo}]"
            chart_final = band_opt + line_orig + line_adj + rule_techo_inst + rule_techo_red

        chart_render = chart_final.properties(height=380, title=titulo_grafico)
        st.altair_chart(chart_render, width="stretch")

        st.caption(f"**Línea Roja Discontinua:** Capacidad nominal ({int(techo_camas)} camas). | **Línea Naranja:** Capacidad operativa programada ({techo_reducido:.0f} camas). | **Franja Verde:** Rango operativo óptimo (85%-95%).")

        st.info("""
        **Distinción Clave entre Inventario Vivo, Siembras de Enraizamiento y Cosecha San Valentín:**
        * **Línea Grafito (Inventario Vivo en Suelo):** Muestra el decaimiento natural del cultivo actual a medida que se cosechan los lotes en tierra.
        * **Línea Azul Acero (Siembras Proyectadas de Enraizamiento):** Demuestra cómo el material vegetal ingresa ordenadamente a campo sin saturar las camas.
        * **Coexistencia y Relevo:** Durante las semanas de siembra de San Valentín (S2643-S2647), las nuevas eradas relevan exactamente las camas liberadas por la flor cortada.
        """)

        # Tabla Semanal Detallada
        with st.expander(f"Ver Detalle Semana a Semana (52 Semanas) - {bloque_subtitulo}", expanded=False):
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
                    "Descargar Detalle 52 Semanas (CSV)",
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

        st.markdown("")

        # Gobernanza S&OP: Cronograma y Ventana Congelada (24 Semanas)
        with st.container(border=True):
            st.markdown("##### Gobernanza S&OP: Régimen de Capacidad y Ventana Congelada (24 Semanas)")
            st.markdown(f"""
            * **Régimen de Capacidad Operativa y Transición Física:**
              - **Capacidad Nominal Instalada:** 1,168 camas comerciales (64,878 m²).
              - **Capacidad Operativa Programada:** **{CAMAS_COMERCIALES_REDUCIDAS:,.0f} camas** ({AREA_PRODUCTIVA_REDUCIDA_M2:,.0f} m²), optimizada mediante el ajuste de 48 camas (6 naves distribuidas en Bloques 01, 02 y 03: 2 naves / 16 camas por bloque).
            * **Alcance del Módulo de Ocupación:** Este módulo modela techos físicos de camas, monitorea la saturación en picos de alta demanda (San Valentín y Madres) y planifica paradas estratégicas de bloques en temporadas valle (Summer).
            * **Regla Inmutable de Ventana Congelada (24 Semanas):** Los pedidos de material vegetal están contratados y comprometidos en firme hasta la semana actual $+24$, calibrados bajo el régimen de capacidad física y dimensionados por bloque de destino.
            """)

        st.markdown("")
        st.markdown("##### Simulación de Parada Programada de Bloques en Summer (Ahorro Operativo)")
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
        st.markdown("#### Mapa Espacial de Ocupación por Bloque (Matriz Gantt de Finca)")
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
                "Para emitir cédulas de identificación física, cargue el plano de siembras en el Dashboard "
                "o verifique la tabla `siembras_activas` en la base de datos."
            )
        else:
            tot_camas = len(todas_cedulas)
            bloques_disponibles = sorted(list({c['bloque'] for c in todas_cedulas}))
            variedades_disponibles = sorted(list({c['variedad'] for c in todas_cedulas}))

            # Banda Fiori de Estado
            render_fiori_status_band([
                f"<b>Inventario Vivo:</b> {tot_camas} camas activas",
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
            fechas_disp = sorted([c['fecha_siembra'] for c in todas_cedulas if c.get('fecha_siembra')])
            min_fs = fechas_disp[0] if fechas_disp else date.today()
            max_fs = fechas_disp[-1] if fechas_disp else date.today()

            c_fdate1, c_fdate2, c_fdate3 = st.columns([2.0, 2.8, 2.2])
            with c_fdate1:
                modo_fecha = st.radio(
                    "Filtro por Fecha de Siembra:",
                    options=["Todas las Fechas", "Última Siembra (Reciente)", "Rango Personalizado"],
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
                    st.markdown("<div style='height: 24px;'></div>", unsafe_allow_html=True)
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
                st.markdown("<div style='height: 24px;'></div>", unsafe_allow_html=True)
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
                    f"<span style='color: var(--sap-text-muted); font-size: 0.78rem;'>(de {tot_camas:,d} activas)</span>"
                    f"</div>",
                    unsafe_allow_html=True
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

                st.markdown("<div style='height: 10px;'></div>", unsafe_allow_html=True)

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

                    render_fiori_table_html(df_tbl_display, max_height="320px")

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
