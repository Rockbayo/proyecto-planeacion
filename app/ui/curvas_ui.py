# -*- coding: utf-8 -*-
"""
Módulo 9: Rendimiento e Histórico en Campo (Curvas e Índices).
Diseño 100% SAP Fiori Horizon en Lenguaje Ciudadano:
1. Tarjetas Ejecutivas Fiori Horizon al inicio de la pestaña (Ciclos, Plantas, Tallos, Aprovechamiento %, Ciclo Fenológico).
2. Filtros e interacción directamente debajo de las tarjetas (Rango de fechas, Tipo de flor, Variedades).
3. Tablas de datos formateadas con botón de exportación CSV.
4. Gráficas interactivas Plotly con paleta sobria Fiori Horizon.
5. Pestaña de Ingreso de Datos y Motor de Suavización Estadística de Curvas.
"""

import os
import datetime
import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
from app.models.models import Variedad
from app.services.curvas_service import (
    obtener_historico_curvas_df,
    integrar_lotes_camas_piloto
)
from app.ui.styles import (
    estilizar_figura_plotly,
    render_fiori_table_html,
    render_fiori_kpi_cards,
    PALETA_CATEGORICA_MINERAL,
    render_boton_exportar_erp
)
from app.services.variedades_inv_service import (
    obtener_variedades_base,
    calcular_fila_total,
    calcular_fila_total_desbotone,
    calcular_fila_total_arranques,
    actualizar_parametro_corte_luz,
    exportar_excel_comite_inv,
    obtener_sabanas_labores_semanales,
    exportar_excel_sabana_desbotone,
    exportar_excel_sabana_arranques
)


def obtener_rango_fechas_semana_iso(anio: int, semana: int) -> tuple[datetime.date, datetime.date]:
    """Retorna las fechas de inicio (lunes) y fin (domingo) para una semana ISO dada."""
    primer_dia_anio = datetime.date(anio, 1, 4)
    primer_lunes = primer_dia_anio - datetime.timedelta(days=primer_dia_anio.isocalendar()[2] - 1)
    lunes_semana = primer_lunes + datetime.timedelta(weeks=semana - 1)
    domingo_semana = lunes_semana + datetime.timedelta(days=6)
    return lunes_semana, domingo_semana


def obtener_historico_curvas_normalizado(db) -> pd.DataFrame:
    """
    Carga y normaliza el histórico de curvas fenológicas 100% desde SQLite SSOT (tabla historico_curvas).
    """
    df = pd.DataFrame()
    if db is not None:
        try:
            df = obtener_historico_curvas_df(db)
        except Exception:
            df = pd.DataFrame()

    if df.empty:
        return pd.DataFrame()

    for f in ['FechaSiembra', 'FechaDesbotone', 'FechaInicioProduccion']:
        if f in df.columns:
            df[f] = pd.to_datetime(df[f], errors='coerce').dt.normalize()

    cortes_cols = [f'Corte {i}' for i in range(1, 16)]
    for c in cortes_cols:
        if c not in df.columns:
            df[c] = 0.0
        else:
            df[c] = pd.to_numeric(df[c], errors='coerce').fillna(0.0)

    if 'NumeroPlantas' in df.columns:
        df['NumeroPlantas'] = pd.to_numeric(df['NumeroPlantas'], errors='coerce').fillna(0.0)

    return df


def obtener_mapeo_variedades(db) -> tuple[dict, dict]:
    """Retorna diccionarios de Variedad -> Flor y Variedad -> Color de la base de datos."""
    try:
        variedades_db = db.query(Variedad).all()
        var_to_flor = {v.nombre.strip().lower(): v.flor.strip() for v in variedades_db if v.nombre and v.flor}
        var_to_color = {v.nombre.strip().lower(): v.color.strip() for v in variedades_db if v.nombre and v.color}
        return var_to_flor, var_to_color
    except Exception:
        return {}, {}


def render_curvas_kpi_cards(tot_ciclos: int, tot_plantas: float, tot_tallos: float,
                           aprov_ponderado: float, prom_dia_inicio: int, prom_dia_pico: int):
    """Renderiza las Mini-Tarjetas Ejecutivas Fiori Horizon compactas."""
    col_aprov_bg = "#ECFDF5" if aprov_ponderado >= 0.80 else "#FEF3C7"
    col_aprov_txt = "#047857" if aprov_ponderado >= 0.80 else "#B45309"
    aprov_badge = "Óptimo" if aprov_ponderado >= 0.80 else "Atención"

    cards = [
        {
            "title": "CICLOS TOTALES",
            "value": f"{tot_ciclos:,}",
            "subvalue": "lotes",
            "badge": "Histórico",
            "subtext": "Lotes cosechados evaluados"
        },
        {
            "title": "PLANTAS SEMBRADAS",
            "value": f"{tot_plantas:,.0f}",
            "subvalue": "plantas",
            "badge": "Población",
            "subtext": "Total plantas en suelo"
        },
        {
            "title": "TALLOS COSECHADOS",
            "value": f"{tot_tallos:,.0f}",
            "subvalue": "tallos",
            "badge": "Corte Real",
            "subtext": "Producción comercial efectiva"
        },
        {
            "title": "APROVECHAMIENTO",
            "value": f"{aprov_ponderado*100:.1f}%",
            "subvalue": "tallos/pl.",
            "badge": aprov_badge,
            "badge_bg": col_aprov_bg,
            "badge_color": col_aprov_txt,
            "subtext": "Rendimiento agronómico ponderado"
        },
        {
            "title": "CICLO FENOLÓGICO",
            "value": f"{prom_dia_inicio} d",
            "subvalue": f"Pico {prom_dia_pico} d",
            "badge": "Curva",
            "subtext": f"Ventana floración {prom_dia_pico - prom_dia_inicio} días"
        }
    ]
    render_fiori_kpi_cards(cards, margin="4px 0 12px 0")


def render_ficha_inv_kpi_cards(tot_vars: int, prom_aprov: float, prom_corte_luz: float, prom_desb: float,
                               prom_inicio: float, prom_pico: float, prom_ciclo: float):
    """Renderiza las Mini-Tarjetas Ejecutivas Fiori Horizon al inicio de la Ficha INV."""
    col_aprov_bg = "#ECFDF5" if prom_aprov >= 0.80 else "#FEF3C7"
    col_aprov_txt = "#047857" if prom_aprov >= 0.80 else "#B45309"
    aprov_badge = "Óptimo" if prom_aprov >= 0.80 else "Atención"

    cards = [
        {
            "title": "VARIEDADES INV",
            "value": f"{tot_vars}",
            "subvalue": "variedades",
            "badge": "Catálogo",
            "subtext": "Evaluación agronómica"
        },
        {
            "title": "APROVECHAMIENTO",
            "value": f"{prom_aprov*100:.1f}%",
            "subvalue": "comercial",
            "badge": aprov_badge,
            "badge_bg": col_aprov_bg,
            "badge_color": col_aprov_txt,
            "subtext": "Expectativa promedio comités"
        },
        {
            "title": "CORTE DE LUZ",
            "value": f"{prom_corte_luz:.0f}",
            "subvalue": "días",
            "badge": "Fotoperiodo",
            "subtext": "Inducción floral controlada"
        },
        {
            "title": "DESBOTONE",
            "value": f"{prom_desb:.0f}",
            "subvalue": "días",
            "badge": "Labor",
            "subtext": "Tiempo a poda de botones"
        },
        {
            "title": "CICLO VEGETATIVO",
            "value": f"{prom_ciclo:.0f}",
            "subvalue": f"Pico {prom_pico:.0f} d",
            "badge": "Fenología",
            "subtext": f"Inicio floración {prom_inicio:.0f} d"
        }
    ]
    render_fiori_kpi_cards(cards, margin="4px 0 12px 0")


def render_labores_kpi_cards(tot_camas_desb: int, horas_desb: float, ops_desb: float,
                             camas_inician_arr: int, camas_liberadas: int):
    """Renderiza las Mini-Tarjetas Ejecutivas Fiori Horizon al inicio de Labores."""
    cards = [
        {
            "title": "DESBOTONE SEMANAL",
            "value": f"{tot_camas_desb:,}",
            "subvalue": "camas",
            "badge": "Programado",
            "subtext": "Labor de campo en la semana"
        },
        {
            "title": "HORAS REQUERIDAS",
            "value": f"{horas_desb:,.0f}",
            "subvalue": "horas",
            "badge": "1 c/h",
            "subtext": "Capacidad estándar calculada"
        },
        {
            "title": "PERSONAL DESBOTONE",
            "value": f"{ops_desb:.1f}",
            "subvalue": "operarios",
            "badge": "Jornada 42h",
            "subtext": "Lun-Vie 7.5h, Sáb 5h"
        },
        {
            "title": "INICIO ARRANQUES",
            "value": f"{camas_inician_arr:,}",
            "subvalue": "camas",
            "badge": "Erradicación",
            "subtext": "Camas en proceso de corte final"
        },
        {
            "title": "CAMAS LIBERADAS",
            "value": f"{camas_liberadas:,}",
            "subvalue": "camas",
            "badge": "Disponibles",
            "badge_bg": "#ECFDF5",
            "badge_color": "#047857",
            "subtext": "Listas para nuevo ciclo"
        }
    ]
    render_fiori_kpi_cards(cards, margin="4px 0 12px 0")


def render_curvas_module(db):
    """Renderiza el Módulo de Rendimiento e Histórico en Campo (Curvas e Índices)."""

    tab1, tab2, tab3, tab4, tab5 = st.tabs([
        "Análisis por Flor y Periodo",
        "Ficha Técnica INV",
        "Programación de Labores en Cultivo",
        "Ingreso y Simulación de Datos",
        "Calidad y Pérdidas (Camas Piloto)"
    ])

    # =========================================================================
    # PESTAÑA 1: ANÁLISIS POR FLOR Y PERIODO
    # REGLA ARQUITECTURAL: 1. Tarjetas al inicio | 2. Filtros debajo
    # =========================================================================
    with tab1:
        st.subheader("Análisis de Aprovechamiento y Curvas Reales de Campo")
        st.caption("Comportamiento y rendimiento fenológico real obtenido por tipo de flor o variedad en ciclos cosechados.")

        df_hist = obtener_historico_curvas_normalizado(db).copy()

        if df_hist.empty:
            st.warning("No hay datos históricos disponibles en la base de datos relacional (`historico_curvas`). Por favor, cargue un reporte en la pestaña de Ingreso de Datos.")
            return

        # Cargar información de Flor y Color de la BD maestra
        var_to_flor, var_to_color = obtener_mapeo_variedades(db)

        df_hist['Flor'] = df_hist['Variedad'].astype(str).str.strip().str.lower().map(var_to_flor).fillna('Desconocida')
        df_hist['Color'] = df_hist['Variedad'].astype(str).str.strip().str.lower().map(var_to_color).fillna('Desconocido')

        min_date = df_hist['FechaInicioProduccion'].min()
        max_date = df_hist['FechaInicioProduccion'].max()

        if pd.isna(min_date) or pd.isna(max_date):
            st.warning("Las fechas de inicio de producción en el histórico no son válidas.")
            return

        # Nivel 1 (Filtros): Controles principales al inicio
        col_f1, col_f2, col_f3 = st.columns([1.5, 1.5, 2.0], vertical_alignment="bottom")
        with col_f1:
            start_date = st.date_input(
                "Fecha Inicio Cosecha:",
                value=min_date.date() if hasattr(min_date, 'date') else min_date,
                key="curvas_flt_start_date"
            )
        with col_f2:
            end_date = st.date_input(
                "Fecha Fin Cosecha:",
                value=max_date.date() if hasattr(max_date, 'date') else max_date,
                key="curvas_flt_end_date"
            )
        with col_f3:
            modo_vista = st.radio(
                "¿Cómo deseas ver el análisis?",
                ["Por Tipo de Flor", "Por Variedad"],
                horizontal=True,
                key="curvas_flt_modo_vista"
            )

        # Nivel 2 (KPIs): Banda horizontal satinada inmediatamente debajo de filtros
        tarjetas_placeholder = st.container()
        st.markdown("")

        start_ts = pd.to_datetime(start_date)
        end_ts = pd.to_datetime(end_date)

        mask = (df_hist['FechaInicioProduccion'] >= start_ts) & (df_hist['FechaInicioProduccion'] <= end_ts)
        df_filtered = df_hist.loc[mask].copy()

        if df_filtered.empty:
            # Si no hay datos, renderizar tarjetas en cero
            with tarjetas_placeholder:
                render_curvas_kpi_cards(0, 0.0, 0.0, 0.0, 0, 0)
            st.info("No hay ciclos cosechados en el periodo seleccionado. Intente ampliar el rango de fechas.")
            return

        cortes_cols = [f'Corte {i}' for i in range(1, 16)]
        df_filtered['DiasInicio'] = (df_filtered['FechaInicioProduccion'] - df_filtered['FechaSiembra']).dt.days

        # -----------------------------------------------------------------
        # VISTA 1: POR TIPO DE FLOR
        # -----------------------------------------------------------------
        if modo_vista == "Por Tipo de Flor":
            resultados = []
            records_plot = []

            df_grouped = df_filtered.groupby('Flor')
            for flor, group in df_grouped:
                plantas = float(group['NumeroPlantas'].sum())
                sum_cortes = group[cortes_cols].sum()
                tallos = float(sum_cortes.sum())
                aprov = (tallos / plantas) if plantas > 0 else 0.0

                dias_ini_series = group['DiasInicio'].dropna()
                dia_inicio = int(round(dias_ini_series.mean())) if not dias_ini_series.empty else 70

                corte_max_idx = int(sum_cortes.values.argmax()) if tallos > 0 else 0
                dia_pico = dia_inicio + corte_max_idx

                resultados.append({
                    'Flor': flor,
                    'Ciclos Evaluados': len(group),
                    'Total Plantas': plantas,
                    'Total Tallos': tallos,
                    'Aprovechamiento': aprov,
                    'Día Inicio (Promedio)': dia_inicio,
                    'Día Pico (Promedio)': dia_pico
                })

                for i in range(1, 16):
                    dia_vida = dia_inicio + (i - 1)
                    pct = (sum_cortes[f'Corte {i}'] / tallos * 100.0) if tallos > 0 else 0.0
                    records_plot.append({
                        'Serie': flor,
                        'Día de Vida': dia_vida,
                        '% de Producción': pct,
                        'Corte': f"Corte {i}"
                    })

            if resultados:
                df_res = pd.DataFrame(resultados)

                tot_ciclos = int(df_res['Ciclos Evaluados'].sum())
                tot_plantas = float(df_res['Total Plantas'].sum())
                tot_tallos = float(df_res['Total Tallos'].sum())
                aprov_ponderado = (tot_tallos / tot_plantas) if tot_plantas > 0 else 0.0
                prom_dia_inicio = int(round((df_res['Día Inicio (Promedio)'] * df_res['Total Tallos']).sum() / tot_tallos)) if tot_tallos > 0 else 0
                prom_dia_pico = int(round((df_res['Día Pico (Promedio)'] * df_res['Total Tallos']).sum() / tot_tallos)) if tot_tallos > 0 else 0

                # INYECTAR LAS TARJETAS ARRIBA DE TODO EN tarjetas_placeholder
                with tarjetas_placeholder:
                    render_curvas_kpi_cards(tot_ciclos, tot_plantas, tot_tallos, aprov_ponderado, prom_dia_inicio, prom_dia_pico)

                df_base = df_res[['Flor', 'Ciclos Evaluados', 'Total Plantas', 'Total Tallos', 'Aprovechamiento', 'Día Inicio (Promedio)', 'Día Pico (Promedio)']].copy()
                row_total = pd.DataFrame([{
                    'Flor': 'TOTAL / PROMEDIO',
                    'Ciclos Evaluados': tot_ciclos,
                    'Total Plantas': tot_plantas,
                    'Total Tallos': tot_tallos,
                    'Aprovechamiento': aprov_ponderado,
                    'Día Inicio (Promedio)': prom_dia_inicio,
                    'Día Pico (Promedio)': prom_dia_pico
                }])

                df_final = pd.concat([df_base, row_total], ignore_index=True)

                # Nivel 3 (Gráficos Core): Debajo de los KPIs
                st.markdown("#### Comportamiento Fenológico por Días de Vida")
                df_plot = pd.DataFrame(records_plot).sort_values(['Serie', 'Día de Vida'])

                fig = px.line(
                    df_plot,
                    x='Día de Vida',
                    y='% de Producción',
                    color='Serie',
                    color_discrete_sequence=PALETA_CATEGORICA_MINERAL,
                    markers=True,
                    labels={'% de Producción': '% de Producción', 'Día de Vida': 'Días de Vida (desde siembra)', 'Serie': ''},
                    hover_data={'Corte': True, 'Día de Vida': True, '% de Producción': ':.1f%'}
                )
                fig.update_layout(
                    xaxis=dict(title="Días de Vida (Días desde siembra)", tickmode='linear', dtick=2),
                    yaxis=dict(title="% de Producción Semanal/Corte", ticksuffix="%"),
                    hovermode="x unified",
                    legend=dict(orientation="h", yanchor="bottom", y=1.14, xanchor="left", x=0, title=dict(text="")),
                    legend_title_text=""
                )
                estilizar_figura_plotly(fig)
                st.plotly_chart(fig, width='stretch')

                # Nivel 4 (Tablas de Detalle): Al 100% de ancho debajo de la gráfica
                st.markdown("#### Resumen Consolidado por Tipo de Flor")
                st.caption(f"Detalle consolidado para {tot_ciclos} lotes cosechados entre {start_date} y {end_date}.")

                df_fiori_flor = df_final.copy()
                df_fiori_flor['Aprovechamiento'] = df_fiori_flor['Aprovechamiento'] * 100.0
                render_fiori_table_html(
                    df_fiori_flor,
                    cols_order=['Flor', 'Ciclos Evaluados', 'Total Plantas', 'Total Tallos', 'Aprovechamiento', 'Día Inicio (Promedio)', 'Día Pico (Promedio)'],
                    numeric_cols=['Ciclos Evaluados', 'Total Plantas', 'Total Tallos', 'Día Inicio (Promedio)', 'Día Pico (Promedio)'],
                    progress_cols=['Aprovechamiento'],
                    total_row_val="TOTAL / PROMEDIO",
                    total_row_col="Flor",
                    format_dict={
                        'Ciclos Evaluados': '{:,.0f}',
                        'Total Plantas': '{:,.0f}',
                        'Total Tallos': '{:,.0f}',
                        'Día Inicio (Promedio)': '{:.0f} d',
                        'Día Pico (Promedio)': '{:.0f} d'
                    },
                    max_height=None
                )

                # Nivel 5 (Acciones): Exportación ordenada al cierre
                csv_export = df_final.to_csv(index=False).encode('utf-8')
                st.download_button(
                    "Descargar Resumen (CSV)",
                    data=csv_export,
                    file_name=f"Resumen_Curvas_Por_Flor_{start_date}_{end_date}.csv",
                    mime="text/csv",
                    key="btn_descarga_curvas_flor"
                )

        # -----------------------------------------------------------------
        # VISTA 2: POR VARIEDAD
        # -----------------------------------------------------------------
        else:
            flores_disponibles = sorted([f for f in df_filtered['Flor'].unique() if f and f != 'Desconocida'])
            col_var1, col_var2 = st.columns([1.2, 2.8], vertical_alignment="bottom")
            with col_var1:
                flor_sel = st.selectbox(
                    "Filtrar por Flor:",
                    ["Todas"] + flores_disponibles,
                    key="curvas_flt_flor_sel"
                )

            df_var_filter = df_filtered if flor_sel == "Todas" else df_filtered[df_filtered['Flor'] == flor_sel]
            top_vars_vol = df_var_filter.groupby('Variedad')['NumeroPlantas'].sum().sort_values(ascending=False).index.tolist()

            with col_var2:
                vars_selected = st.multiselect(
                    "Variedades a comparar:",
                    options=top_vars_vol,
                    default=top_vars_vol[:5] if len(top_vars_vol) >= 5 else top_vars_vol,
                    help="Seleccione las variedades que desea comparar en la curva fenológica de días de vida.",
                    key="curvas_flt_vars_selected"
                )

            if not vars_selected:
                with tarjetas_placeholder:
                    render_curvas_kpi_cards(0, 0.0, 0.0, 0.0, 0, 0)
                st.warning("Seleccione al menos una variedad para graficar y analizar.")
            else:
                resultados_var = []
                records_plot_var = []

                for var_name in vars_selected:
                    group = df_var_filter[df_var_filter['Variedad'] == var_name]
                    plantas = float(group['NumeroPlantas'].sum())
                    sum_cortes = group[cortes_cols].sum()
                    tallos = float(sum_cortes.sum())
                    aprov = (tallos / plantas) if plantas > 0 else 0.0

                    dias_ini_series = group['DiasInicio'].dropna()
                    dia_inicio = int(round(dias_ini_series.mean())) if not dias_ini_series.empty else 70

                    corte_max_idx = int(sum_cortes.values.argmax()) if tallos > 0 else 0
                    dia_pico = dia_inicio + corte_max_idx
                    flor_v = group['Flor'].iloc[0] if (not group.empty and 'Flor' in group.columns) else ''
                    color_v = group['Color'].iloc[0] if (not group.empty and 'Color' in group.columns) else ''
                    if not color_v or color_v in ('Desconocido', '-'):
                        color_v = var_to_color.get(var_name.strip().lower(), '-')

                    resultados_var.append({
                        'Variedad': var_name,
                        'Flor': flor_v,
                        'Color': color_v,
                        'Ciclos Evaluados': len(group),
                        'Total Plantas': plantas,
                        'Total Tallos': tallos,
                        'Aprovechamiento': aprov,
                        'Día Inicio (Promedio)': dia_inicio,
                        'Día Pico (Promedio)': dia_pico
                    })

                    for i in range(1, 16):
                        dia_vida = dia_inicio + (i - 1)
                        pct = (sum_cortes[f'Corte {i}'] / tallos * 100.0) if tallos > 0 else 0.0
                        records_plot_var.append({
                            'Serie': var_name,
                            'Día de Vida': dia_vida,
                            '% de Producción': pct,
                            'Corte': f"Corte {i}"
                        })

                if resultados_var:
                    df_res_var = pd.DataFrame(resultados_var)

                    tot_ciclos_v = int(df_res_var['Ciclos Evaluados'].sum())
                    tot_plantas_v = float(df_res_var['Total Plantas'].sum())
                    tot_tallos_v = float(df_res_var['Total Tallos'].sum())
                    aprov_ponderado_v = (tot_tallos_v / tot_plantas_v) if tot_plantas_v > 0 else 0.0
                    prom_dia_inicio_v = int(round((df_res_var['Día Inicio (Promedio)'] * df_res_var['Total Tallos']).sum() / tot_tallos_v)) if tot_tallos_v > 0 else 0
                    prom_dia_pico_v = int(round((df_res_var['Día Pico (Promedio)'] * df_res_var['Total Tallos']).sum() / tot_tallos_v)) if tot_tallos_v > 0 else 0

                    # INYECTAR LAS TARJETAS ARRIBA DE TODO EN tarjetas_placeholder
                    with tarjetas_placeholder:
                        render_curvas_kpi_cards(tot_ciclos_v, tot_plantas_v, tot_tallos_v, aprov_ponderado_v, prom_dia_inicio_v, prom_dia_pico_v)

                    df_base_v = df_res_var[['Variedad', 'Flor', 'Color', 'Ciclos Evaluados', 'Total Plantas', 'Total Tallos', 'Aprovechamiento', 'Día Inicio (Promedio)', 'Día Pico (Promedio)']].copy()
                    row_total_v = pd.DataFrame([{
                        'Variedad': 'TOTAL / PROMEDIO',
                        'Flor': '-',
                        'Color': '-',
                        'Ciclos Evaluados': tot_ciclos_v,
                        'Total Plantas': tot_plantas_v,
                        'Total Tallos': tot_tallos_v,
                        'Aprovechamiento': aprov_ponderado_v,
                        'Día Inicio (Promedio)': prom_dia_inicio_v,
                        'Día Pico (Promedio)': prom_dia_pico_v
                    }])

                    df_final_v = pd.concat([df_base_v, row_total_v], ignore_index=True)

                    # Nivel 3 (Gráficos Core): Debajo de los KPIs
                    st.markdown("#### Comportamiento Fenológico por Días de Vida")
                    df_plot_v = pd.DataFrame(records_plot_var).sort_values(['Serie', 'Día de Vida'])

                    fig = px.line(
                        df_plot_v,
                        x='Día de Vida',
                        y='% de Producción',
                        color='Serie',
                        color_discrete_sequence=PALETA_CATEGORICA_MINERAL,
                        markers=True,
                        labels={'% de Producción': '% de Producción', 'Día de Vida': 'Días de Vida (desde siembra)', 'Serie': ''},
                        hover_data={'Corte': True, 'Día de Vida': True, '% de Producción': ':.1f%'}
                    )
                    fig.update_layout(
                        xaxis=dict(title="Días de Vida (Días desde siembra)", tickmode='linear', dtick=2),
                        yaxis=dict(title="% de Producción Semanal/Corte", ticksuffix="%"),
                        hovermode="x unified",
                        legend=dict(orientation="h", yanchor="bottom", y=1.14, xanchor="left", x=0, title=dict(text="")),
                        legend_title_text=""
                    )
                    estilizar_figura_plotly(fig)
                    st.plotly_chart(fig, width='stretch')

                    # Nivel 4 (Tablas de Detalle): Fiori Table Toolbar en cabecera
                    c_tit_v, c_btn_v = st.columns([4, 1], vertical_alignment="bottom")
                    with c_tit_v:
                        st.markdown("#### Resumen Comparativo de Variedades")
                        st.caption(f"Comparativa de {len(vars_selected)} variedades seleccionadas ({tot_ciclos_v} lotes evaluados).")
                    with c_btn_v:
                        csv_export_v = df_final_v.to_csv(index=False).encode('utf-8')
                        st.download_button(
                            "Descargar Comparativa (CSV)",
                            data=csv_export_v,
                            file_name=f"Resumen_Comparativo_Variedades_{start_date}_{end_date}.csv",
                            mime="text/csv",
                            key="btn_descarga_curvas_var",
                            use_container_width=True
                        )

                    df_fiori_var = df_final_v.copy()
                    df_fiori_var['Aprovechamiento'] = df_fiori_var['Aprovechamiento'] * 100.0
                    render_fiori_table_html(
                        df_fiori_var,
                        cols_order=['Variedad', 'Flor', 'Color', 'Ciclos Evaluados', 'Total Plantas', 'Total Tallos', 'Aprovechamiento', 'Día Inicio (Promedio)', 'Día Pico (Promedio)'],
                        numeric_cols=['Ciclos Evaluados', 'Total Plantas', 'Total Tallos', 'Día Inicio (Promedio)', 'Día Pico (Promedio)'],
                        progress_cols=['Aprovechamiento'],
                        total_row_val="TOTAL / PROMEDIO",
                        total_row_col="Variedad",
                        format_dict={
                            'Ciclos Evaluados': '{:,.0f}',
                            'Total Plantas': '{:,.0f}',
                            'Total Tallos': '{:,.0f}',
                            'Día Inicio (Promedio)': '{:.0f} d',
                            'Día Pico (Promedio)': '{:.0f} d'
                        },
                        max_height="480px"
                    )

    # =========================================================================
    # PESTAÑA 2: FICHA TÉCNICA DE VARIEDADES (COMITÉS INV)
    # REGLA ARQUITECTURAL: 1. Tarjetas al inicio | 2. Filtros e interacción debajo
    # =========================================================================
    with tab2:
        st.subheader("Ficha Técnica de Variedades Evaluadas (Comités INV)")
        st.caption("Parámetros fenológicos oficiales para comités técnicos INV, aprovechamiento comercial esperado y calibración agronómica de fotoperiodo (Corte de Luz).")

        df_inv_base = obtener_variedades_base(db)

        if df_inv_base.empty:
            st.warning("No se encontraron registros de variedades evaluadas para Comités INV en la base de datos relacional (tabla 'variedades_inv').")
        else:
            # Nivel 1 (Filtros): Controles principales al inicio
            c_flt1, c_flt2 = st.columns([1.5, 2.5], vertical_alignment="bottom")

            with c_flt1:
                flores_disp = ["Todas"] + sorted([str(f) for f in df_inv_base["Flor"].dropna().unique() if str(f).strip().lower() != "total"])
                flor_sel = st.selectbox("Filtrar por Tipo de Flor:", flores_disp, key="inv_flt_flor")

            with c_flt2:
                busq_var = st.text_input("Buscar Variedad:", placeholder="Ej. Copper, Lovato...", key="inv_flt_busq_var")

            # Nivel 2 (KPIs): Banda horizontal satinada inmediatamente debajo de filtros
            tarjetas_inv_placeholder = st.container()
            st.markdown("")

            # Aplicar filtros
            df_filtrado = df_inv_base.copy()
            if flor_sel != "Todas":
                df_filtrado = df_filtrado[df_filtrado["Flor"] == flor_sel]
            if busq_var.strip():
                df_filtrado = df_filtrado[df_filtrado["Variedad"].astype(str).str.contains(busq_var.strip(), case=False, na=False)]

            # INYECTAR LAS TARJETAS ARRIBA DE TODO EN tarjetas_inv_placeholder
            tot_vars = len(df_filtrado)
            prom_aprov = float(df_filtrado["Aprovechamiento"].mean()) if ("Aprovechamiento" in df_filtrado.columns and tot_vars > 0) else 0.807
            prom_corte_luz = float(df_filtrado["Corte de Luz"].mean()) if tot_vars > 0 else 0.0
            prom_desb = float(df_filtrado["Dias_Desb"].mean()) if tot_vars > 0 else 0.0
            prom_inicio = float(df_filtrado["Dia_Inicio"].mean()) if tot_vars > 0 else 0.0
            prom_pico = float(df_filtrado["Dia_Pico"].mean()) if tot_vars > 0 else 0.0
            prom_ciclo = float(df_filtrado["Dias_Ciclo"].mean()) if tot_vars > 0 else 0.0

            with tarjetas_inv_placeholder:
                render_ficha_inv_kpi_cards(tot_vars, prom_aprov, prom_corte_luz, prom_desb, prom_inicio, prom_pico, prom_ciclo)

            # 3. TABLA DE DATOS IDÉNTICA A LA HOJA 'DATOS_VARIEDADES' CON ESTILO SAP FIORI Y TOOLBAR
            c_title, c_btn1, c_btn2 = st.columns([3, 1, 1], vertical_alignment="bottom")
            with c_title:
                st.markdown("#### Ficha Técnica de Variedades Evaluadas")
                st.caption(f"Mostrando {tot_vars} variedades evaluadas con rendimiento fenológico de campo (Aprovechamiento) y días de fotoperiodo vegetativo (Corte de Luz).")
            with c_btn1:
                excel_inv_bytes = exportar_excel_comite_inv(df_filtrado)
                st.download_button(
                    "Descargar INV (.xlsx)",
                    data=excel_inv_bytes,
                    file_name=f"Ficha_Tecnica_Variedades_INV_{datetime.date.today().strftime('%Y%m%d')}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    key="btn_descarga_excel_inv",
                    help="Descargar archivo Excel con formato corporativo Fiori, cabecera azul, columna verde de Aprovechamiento, amarilla de Corte de Luz y fila de totales/promedios.",
                    use_container_width=True
                )
            with c_btn2:
                render_boton_exportar_erp(
                    df=df_filtrado,
                    titulo="Ficha Técnica de Variedades Evaluadas (INV)",
                    filename_base=f"Ficha_Tecnica_Variedades_ERP_{datetime.date.today().strftime('%Y%m%d')}",
                    key="btn_descarga_erp_inv",
                    sheet_name="Variedades_INV"
                )

            fila_tot = calcular_fila_total(df_filtrado)
            df_display = pd.concat([df_filtrado, pd.DataFrame([fila_tot])], ignore_index=True)

            df_tabla_fiori = df_display.copy()
            if "Aprovechamiento" in df_tabla_fiori.columns:
                df_tabla_fiori["Aprovechamiento"] = df_tabla_fiori["Aprovechamiento"] * 100.0

            render_fiori_table_html(
                df_tabla_fiori,
                cols_order=[
                    "Flor", "Color", "Variedad", "Aprovechamiento", "Dia_Inicio", "Dia_Pico",
                    "Dias_Ciclo", "Span_Dias", "Dias_Desb", "Desb_Corte", "Corte de Luz", "Dia_Siembra"
                ],
                numeric_cols=["Dia_Inicio", "Dia_Pico", "Dias_Ciclo", "Span_Dias", "Dias_Desb", "Desb_Corte", "Corte de Luz"],
                progress_cols=["Aprovechamiento"],
                total_row_val="TOTAL / PROMEDIO",
                total_row_col="Flor",
                format_dict={
                    "Dia_Inicio": "{:.0f} d",
                    "Dia_Pico": "{:.0f} d",
                    "Dias_Ciclo": "{:.0f} d",
                    "Span_Dias": "{:.0f} d",
                    "Dias_Desb": "{:.0f} d",
                    "Desb_Corte": "{:.0f} d",
                    "Corte de Luz": "{:.0f} d",
                },
                column_styles={
                    "Corte de Luz": {
                        "th": "background-color: #FEF08A !important; color: #854D0E !important; font-weight: 800 !important; text-align: center;",
                        "td": "background-color: #FEF9C3 !important; color: #854D0E !important; font-weight: 700 !important; text-align: center;"
                    }
                },
                max_height="560px"
            )

            # 4. EXPANDER: EDICIÓN DEL PARÁMETRO AGRONÓMICO 'CORTE DE LUZ'
            with st.expander("Ajustar Parámetro Agronómico 'Corte de Luz' por Variedad", expanded=False):
                st.info("**Parámetro Fenológico**: El Corte de Luz determina cuántos días de iluminación artificial vegetativa requiere la variedad antes de suspender la luz para inducir floración. Modifíquelo cuando observe respuestas fenológicas específicas en campo.")

                col_e1, col_e2, col_e3 = st.columns([2, 1.5, 1.5], vertical_alignment="bottom")
                vars_disponibles = sorted(df_inv_base["Variedad"].dropna().unique().tolist())

                with col_e1:
                    var_a_editar = st.selectbox("Seleccione Variedad a calibrar:", vars_disponibles, key="sel_var_edit_luz")

                # Obtener valor actual
                val_actual = 17
                row_edit = df_inv_base[df_inv_base["Variedad"] == var_a_editar]
                if not row_edit.empty and pd.notna(row_edit.iloc[0]["Corte de Luz"]):
                    val_actual = int(round(row_edit.iloc[0]["Corte de Luz"]))

                with col_e2:
                    nuevo_valor_luz = st.number_input(
                        f"Corte de Luz (Días) para '{var_a_editar}':",
                        min_value=1,
                        max_value=45,
                        value=val_actual,
                        step=1,
                        key="input_nuevo_corte_luz",
                        help="Días de iluminación antes de inducir fotoperiodo corto."
                    )
                with col_e3:
                    if st.button("Guardar Parámetro", type="primary", key="btn_guardar_corte_luz"):
                        ok, msg = actualizar_parametro_corte_luz(var_a_editar, nuevo_valor_luz)
                        if ok:
                            st.success(f"{msg}")
                            st.rerun()
                        else:
                            st.error(f"{msg}")

    # =========================================================================
    # PESTAÑA 3: PROGRAMACIÓN SEMANAL DE LABORES EN CULTIVO
    # REGLA ARQUITECTURAL: 1. Tarjetas al inicio | 2. Filtros e interacción debajo
    # =========================================================================
    with tab3:
        st.subheader("Programación Semanal de Labores en Cultivo")
        st.caption("Planificación operativa semanal de desbotone (con matriz de verificación y cálculo de mano de obra a 1 cama/hora) y sábanas de arranques con proyección de camas que se liberan.")

        # Determinamos semana actual de la finca (ej. S44 · 2026)
        hoy = datetime.date.today()
        sem_actual = int(hoy.isocalendar()[1])
        anio_actual = int(hoy.isocalendar()[0])

        # Nivel 1 (Filtros): Controles principales al inicio
        col_sem1, col_sem2, col_sem3 = st.columns([1.5, 1.5, 3.0], vertical_alignment="bottom")

        # Nivel 2 (KPIs): Banda horizontal satinada inmediatamente debajo de filtros
        tarjetas_labores_placeholder = st.container()
        st.markdown("")
        with col_sem1:
            semana_sel = st.number_input(
                "Semana de Programación:",
                min_value=1,
                max_value=53,
                value=sem_actual,
                step=1,
                key="lab_sel_semana_prog"
            )
        with col_sem2:
            anios_disp = [anio_actual - 1, anio_actual, anio_actual + 1]
            idx_def_anio = 1 if anio_actual in anios_disp else 0
            anio_sel = st.selectbox(
                "Año:",
                anios_disp,
                index=idx_def_anio,
                key="lab_sel_anio_prog"
            )
        with col_sem3:
            lunes_sem, domingo_sem = obtener_rango_fechas_semana_iso(int(anio_sel), int(semana_sel))
            st.markdown(f"""
            <div style="padding: 8px 12px; background: #F1F5F9; border-radius: 6px; border: 1px solid #CBD5E1; font-size: 0.85rem; color: #1E293B;">
                <strong>Semana S{semana_sel}</strong>: {lunes_sem.strftime('%d-%b-%Y')} al {domingo_sem.strftime('%d-%b-%Y')}
            </div>
            """, unsafe_allow_html=True)

        df_desb_sem, df_arr_sem = obtener_sabanas_labores_semanales(db, int(semana_sel), int(anio_sel))

        # Métricas para tarjetas
        tot_camas_desb = len(df_desb_sem)
        horas_desb = float(tot_camas_desb) # 1 cama / hora
        ops_desb = round(horas_desb / 42.0, 1)

        camas_inician_arr = len(df_arr_sem[df_arr_sem["Inicia Arranque Esta Semana"] == "Sí"]) if (not df_arr_sem.empty and "Inicia Arranque Esta Semana" in df_arr_sem.columns) else 0
        camas_liberadas = len(df_arr_sem[df_arr_sem["Se Libera Esta Semana"] == "Sí"]) if (not df_arr_sem.empty and "Se Libera Esta Semana" in df_arr_sem.columns) else 0

        # INYECTAR LAS TARJETAS ARRIBA DE TODO EN tarjetas_labores_placeholder
        with tarjetas_labores_placeholder:
            render_labores_kpi_cards(tot_camas_desb, horas_desb, ops_desb, camas_inician_arr, camas_liberadas)

        # 3. SELECTOR HORIZONTAL DE SÁBANAS OPERATIVAS (NIVEL ÚNICO SIN SUB-PESTAÑAS ANIDADAS)
        sub_labor = st.radio(
            "Seleccione Sábana Operativa:",
            [f"Sábana de Desbotone (S{semana_sel})", f"Sábana de Arranques de Camas (S{semana_sel})"],
            horizontal=True,
            key=f"radio_sub_labor_s{semana_sel}"
        )

        from app.core.config_provider import get_config
        cfg = get_config()
        nom_finca = cfg.brand.nombre_comercial

        # -------------------------------------------------------------
        # SECCIÓN 1: PROGRAMA DESBOTONE SEMANAL JARDINES DE CHÍA
        # -------------------------------------------------------------
        if sub_labor.startswith("Sábana de Desbotone"):
            c_head_d, c_btn_d = st.columns([3.0, 2.0], vertical_alignment="bottom")

            with c_head_d:
                st.markdown(f'''
                <div style="display: flex; align-items: center; gap: 10px; margin-bottom: 4px;">
                    <h4 style="margin: 0; color: #0F172A; font-weight: 700;">Programa Desbotone Semanal {nom_finca}</h4>
                    <span style="background-color: #D9EAD3; color: #145A32; font-weight: 800; font-size: 0.82rem; padding: 3px 10px; border-radius: 4px; border: 1px solid #82E0AA;">
                        Sem_Desb: {anio_sel}{int(semana_sel):02d}
                    </span>
                </div>
                ''', unsafe_allow_html=True)
                st.caption(f"Camas a desbotonar: **{tot_camas_desb} camas** | Mano de obra: **{horas_desb:.0f} horas** (~{ops_desb} operarios a 1 cama/h) | Jornada: 42h (Lun-Vie 7.5h, Sáb 5h, Dom 0h).")
            with c_btn_d:
                col_b1, col_b2 = st.columns(2)
                with col_b1:
                    excel_desb_bytes = exportar_excel_sabana_desbotone(df_desb_sem, int(semana_sel), int(anio_sel))
                    st.download_button(
                        "Desbotone (.xlsx)",
                        data=excel_desb_bytes,
                        file_name=f"Programa_Desbotone_Semanal_{anio_sel}{int(semana_sel):02d}.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        key=f"btn_dl_desb_xlsx_s{semana_sel}",
                        disabled=tot_camas_desb == 0,
                        help="Descargar archivo Excel oficial con la plantilla 'Programa Desbotone Semanal Jardines de Chía' y matriz de días de ejecución.",
                        use_container_width=True
                    )
                with col_b2:
                    render_boton_exportar_erp(
                        df=df_desb_sem,
                        titulo=f"Programa Desbotone Semanal (Semana S{semana_sel})",
                        filename_base=f"Programa_Desbotone_Semanal_ERP_{anio_sel}{int(semana_sel):02d}",
                        key=f"btn_dl_desb_erp_s{semana_sel}",
                        sheet_name="Desbotone_Semanal"
                    )

            if tot_camas_desb == 0:
                st.info(f"No hay camas programadas para labor de desbotone en la Semana S{semana_sel}.")
            else:
                fila_tot_desb = calcular_fila_total_desbotone(df_desb_sem)
                df_desb_display = pd.concat([df_desb_sem, pd.DataFrame([fila_tot_desb])], ignore_index=True)

                render_fiori_table_html(
                    df_desb_display,
                    cols_order=[
                        "Bloque", "Cama", "Lado", "Variedad", "Día_Desb", "CAMAS",
                        "lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "Observaciones"
                    ],
                    numeric_cols=["CAMAS"],
                    meta_cols=["Bloque", "Cama", "Lado", "Variedad", "Día_Desb", "lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "Observaciones"],
                    total_row_val="Total",
                    total_row_col="Bloque",
                    column_styles={
                        "Bloque": {"th": "text-align: center; width: 60px;", "td": "text-align: center; font-weight: 600; width: 60px;"},
                        "Cama": {"th": "text-align: center; width: 60px;", "td": "text-align: center; font-weight: 700; width: 60px;"},
                        "Lado": {"th": "text-align: center; width: 50px;", "td": "text-align: center; font-weight: 700; width: 50px;"},
                        "Variedad": {"th": "text-align: left; min-width: 140px;", "td": "text-align: left; font-weight: 600; min-width: 140px;"},
                        "Día_Desb": {"th": "text-align: center; width: 90px;", "td": "text-align: center; font-weight: 600; color: #0057D2; width: 90px;"},
                        "CAMAS": {"th": "text-align: center; width: 65px;", "td": "text-align: center; font-weight: 700; width: 65px;"},
                        "lunes": {"th": "text-align: center; width: 60px;", "td": "text-align: center; width: 60px;"},
                        "martes": {"th": "text-align: center; width: 60px;", "td": "text-align: center; width: 60px;"},
                        "miércoles": {"th": "text-align: center; width: 65px;", "td": "text-align: center; width: 65px;"},
                        "jueves": {"th": "text-align: center; width: 60px;", "td": "text-align: center; width: 60px;"},
                        "viernes": {"th": "text-align: center; width: 60px;", "td": "text-align: center; width: 60px;"},
                        "sábado": {"th": "text-align: center; width: 60px;", "td": "text-align: center; width: 60px;"},
                        "Observaciones": {"th": "text-align: left; min-width: 180px;", "td": "text-align: left; min-width: 180px;"},
                    },
                    max_height="540px"
                )

        # -------------------------------------------------------------
        # SECCIÓN 2: PROGRAMA ARRANQUES SEMANAL JARDINES DE CHÍA
        # -------------------------------------------------------------
        else:
            c_head_a, c_btn_a = st.columns([3.0, 2.0], vertical_alignment="bottom")
            with c_head_a:
                st.markdown(f'''
                <div style="display: flex; align-items: center; gap: 10px; margin-bottom: 4px;">
                    <h4 style="margin: 0; color: #0F172A; font-weight: 700;">Programa Arranques Semanal {nom_finca}</h4>
                    <span style="background-color: #D9EAD3; color: #145A32; font-weight: 800; font-size: 0.82rem; padding: 3px 10px; border-radius: 4px; border: 1px solid #82E0AA;">
                        Sem_Arranque: {anio_sel}{int(semana_sel):02d}
                    </span>
                </div>
                ''', unsafe_allow_html=True)
                st.caption(f"Total: **{len(df_arr_sem)} camas en gestión** ({camas_inician_arr} en inicio de arranque + {camas_liberadas} liberadas listas para nuevo ciclo) | Espacio habilitado para registrar la fecha real de erradicación en campo.")
            with c_btn_a:
                col_ba1, col_ba2 = st.columns(2)
                with col_ba1:
                    excel_arr_bytes = exportar_excel_sabana_arranques(df_arr_sem, int(semana_sel), int(anio_sel))
                    st.download_button(
                        "Arranques (.xlsx)",
                        data=excel_arr_bytes,
                        file_name=f"Programa_Arranques_Semanal_{anio_sel}{int(semana_sel):02d}.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        key=f"btn_dl_arr_xlsx_s{semana_sel}",
                        disabled=len(df_arr_sem) == 0,
                        help="Descargar archivo Excel oficial con la plantilla 'Programa Arranques Semanal Jardines de Chía' y columna para Fecha Erradicación.",
                        use_container_width=True
                    )
                with col_ba2:
                    render_boton_exportar_erp(
                        df=df_arr_sem,
                        titulo=f"Programa Arranques Semanal (Semana S{semana_sel})",
                        filename_base=f"Programa_Arranques_Semanal_ERP_{anio_sel}{int(semana_sel):02d}",
                        key=f"btn_dl_arr_erp_s{semana_sel}",
                        sheet_name="Arranques_Semanal"
                    )

            if df_arr_sem.empty:
                st.info(f"No hay camas programadas para arranque en la Semana S{semana_sel}.")
            else:
                fila_tot_arr = calcular_fila_total_arranques(df_arr_sem)
                df_arr_display = pd.concat([df_arr_sem, pd.DataFrame([fila_tot_arr])], ignore_index=True)

                render_fiori_table_html(
                    df_arr_display,
                    cols_order=[
                        "Bloque", "Cama", "Lado", "Variedad", "CAMAS", "Fecha Erradicación"
                    ],
                    numeric_cols=["CAMAS"],
                    meta_cols=["Bloque", "Cama", "Lado", "Variedad", "Fecha Erradicación"],
                    total_row_val="Total",
                    total_row_col="Bloque",
                    column_styles={
                        "Bloque": {"th": "text-align: center; width: 70px;", "td": "text-align: center; font-weight: 600; width: 70px;"},
                        "Cama": {"th": "text-align: center; width: 70px;", "td": "text-align: center; font-weight: 700; width: 70px;"},
                        "Lado": {"th": "text-align: center; width: 60px;", "td": "text-align: center; font-weight: 700; width: 60px;"},
                        "Variedad": {"th": "text-align: left; min-width: 160px;", "td": "text-align: left; font-weight: 600; min-width: 160px;"},
                        "CAMAS": {"th": "text-align: center; width: 65px;", "td": "text-align: center; font-weight: 700; width: 65px;"},
                        "Fecha Erradicación": {"th": "text-align: center; min-width: 180px;", "td": "border: 1px dashed #CBD5E1 !important; background-color: #FFFFFF !important; text-align: center; min-width: 180px;"}
                    },
                    max_height="540px"
                )

    # =========================================================================
    # PESTAÑA 4: INGRESO DE DATOS Y MOTOR DE SUAVIZACIÓN
    # =========================================================================
    with tab4:
        st.subheader("Ingreso de Datos y Motor de Suavización de Curvas")
        st.caption("Cargue el Reporte de Camas Piloto (Excel) para integrar lotes a SQLite, o use el simulador interactivo para calibrar curvas fenológicas en vivo.")

        if "ver_uploader_camas_piloto" not in st.session_state:
            st.session_state["ver_uploader_camas_piloto"] = 0

        if "flash_curvas_success" in st.session_state:
            st.success(st.session_state.pop("flash_curvas_success"))

        with st.expander("Integrar Nuevas Camas Piloto (Carga de Archivo Excel)", expanded=False):
            archivo = st.file_uploader(
                "Seleccionar archivo de Camas Piloto (.xlsx, .xls):",
                type=["xlsx", "xls"],
                key=f"uploader_camas_piloto_{st.session_state['ver_uploader_camas_piloto']}"
            )
            if archivo is not None:
                if st.button("Procesar e Integrar Camas Piloto a SQLite", type="primary"):
                    with st.spinner("Validando catálogo maestro e integrando lotes a la base de datos relacional..."):
                        try:
                            from app.services.piloto_service import parsear_y_guardar_reporte_piloto
                            from app.services.curvas_service import integrar_lotes_camas_piloto
                            from app.core.cache_manager import invalidate_all_sop_caches
                            
                            res_piloto = parsear_y_guardar_reporte_piloto(archivo.getvalue(), archivo.name, db=db)
                            res_hist = integrar_lotes_camas_piloto(archivo.getvalue(), db)
                            
                            invalidate_all_sop_caches()
                            st.session_state['ver_uploader_camas_piloto'] += 1
                            msg = f"{res_piloto.get('mensaje', '')} | {res_hist.get('mensaje', '')}"
                            st.session_state['flash_curvas_success'] = msg
                            st.toast("Camas Piloto integradas con éxito")
                            st.rerun()
                        except Exception as e:
                            import traceback
                            st.error(f"Error al procesar el archivo: {e}")
                            st.text(traceback.format_exc())

        st.markdown("#### Simulador Interactivo de Suavización de Curvas Fenológicas")
        st.caption("Pondere los últimos K ciclos cosechados de la tabla SQLite `historico_curvas` para proyectar curvas suavizadas y calibrar el catálogo maestro.")

        df_hist_sim = obtener_historico_curvas_df(db)
        if df_hist_sim.empty:
            st.warning("No hay registros en la tabla 'historico_curvas' de SQLite para simular.")
        else:
            cortes_cols = [f'Corte {i}' for i in range(1, 16)]
            for c in cortes_cols:
                if c not in df_hist_sim.columns:
                    df_hist_sim[c] = 0.0
                else:
                    df_hist_sim[c] = pd.to_numeric(df_hist_sim[c], errors='coerce').fillna(0.0)

            for f in ['FechaSiembra', 'FechaDesbotone', 'FechaInicioProduccion']:
                if f in df_hist_sim.columns:
                    df_hist_sim[f] = pd.to_datetime(df_hist_sim[f], errors='coerce')

            vars_disponibles = sorted([str(v) for v in df_hist_sim['Variedad'].dropna().unique() if str(v).strip()])
            if not vars_disponibles:
                st.info("No se encontraron variedades en los registros históricos.")
            else:
                col_sim_izq, col_sim_der = st.columns([1.618, 1.0])

                with col_sim_izq:
                    c_sel1, c_sel2, c_sel3 = st.columns([2.0, 1.3, 1.3])
                    with c_sel1:
                        def_var_idx = 0
                        if "Celebrate" in vars_disponibles:
                            def_var_idx = vars_disponibles.index("Celebrate")
                        elif "Alma" in vars_disponibles:
                            def_var_idx = vars_disponibles.index("Alma")
                        var_seleccionada = st.selectbox(
                            "Variedad a Calibrar:",
                            vars_disponibles,
                            index=def_var_idx,
                            key="sim_sel_var_izq"
                        )
                    with c_sel2:
                        k_ciclos = st.slider(
                            "Ciclos Recientes (K):",
                            min_value=3,
                            max_value=15,
                            value=9,
                            step=1,
                            key="sim_k_ciclos_slider",
                            help="Toma los últimos K lotes cosechados de la variedad."
                        )
                    with c_sel3:
                        alpha_suav = st.slider(
                            "Factor Suavizado:",
                            min_value=0.50,
                            max_value=1.00,
                            value=0.85,
                            step=0.05,
                            key="sim_alpha_slider",
                            help="Peso asignado a los K ciclos recientes vs. histórico completo."
                        )

                    # Cálculo de curvas para var_seleccionada
                    df_var_all = df_hist_sim[df_hist_sim['Variedad'] == var_seleccionada].copy()
                    if 'FechaSiembra' in df_var_all.columns:
                        df_var_all = df_var_all.sort_values('FechaSiembra')

                    n_lotes_total = len(df_var_all)
                    df_var_k = df_var_all.tail(k_ciclos)
                    n_lotes_k = len(df_var_k)

                    sum_cortes_all = df_var_all[cortes_cols].sum()
                    tot_all = sum_cortes_all.sum()
                    sum_cortes_k = df_var_k[cortes_cols].sum()
                    tot_k = sum_cortes_k.sum()

                    # Fenología
                    dias_desb_series = (df_var_k['FechaDesbotone'] - df_var_k['FechaSiembra']).dt.days.dropna()
                    dias_inicio_series = (df_var_k['FechaInicioProduccion'] - df_var_k['FechaSiembra']).dt.days.dropna()
                    dia_inicio_calc = int(round(dias_inicio_series.mean())) if not dias_inicio_series.empty else 74
                    dias_desb_calc = int(round(dias_desb_series.mean())) if not dias_desb_series.empty else 61

                    pesos_real_k = []
                    pesos_suav = []
                    pesos_dict_save = {}

                    for i in range(1, 16):
                        c_col = f'Corte {i}'
                        p_k = (sum_cortes_k[c_col] / tot_k) if tot_k > 0 else (1.0 / 15.0)
                        p_all = (sum_cortes_all[c_col] / tot_all) if tot_all > 0 else (1.0 / 15.0)
                        p_prop = (p_k * alpha_suav) + (p_all * (1.0 - alpha_suav))
                        pesos_real_k.append(p_k)
                        pesos_suav.append(p_prop)

                    # Normalizar propuesta a 1.0000 (100.0%)
                    sum_suav = sum(pesos_suav)
                    if sum_suav > 0:
                        pesos_suav = [p / sum_suav for p in pesos_suav]

                    # Día pico propuesto
                    corte_pico_idx = int(np.argmax(pesos_suav)) + 1
                    dia_pico_calc = dia_inicio_calc + (corte_pico_idx - 1)

                    for i in range(1, 16):
                        pesos_dict_save[f'c{i}'] = pesos_suav[i-1]

                    # Gráfica Plotly comparativa
                    plot_data = []
                    for i in range(1, 16):
                        c_nom = f"Corte {i}"
                        plot_data.append({
                            "Corte": c_nom,
                            "Semana": i,
                            "% Producción": pesos_real_k[i-1] * 100.0,
                            "Curva": f"Curva Real Promedio (K={n_lotes_k})"
                        })
                        plot_data.append({
                            "Corte": c_nom,
                            "Semana": i,
                            "% Producción": pesos_suav[i-1] * 100.0,
                            "Curva": "Curva Suavizada Propuesta"
                        })

                    df_plot_sim = pd.DataFrame(plot_data)
                    fig_sim = px.line(
                        df_plot_sim,
                        x="Semana",
                        y="% Producción",
                        color="Curva",
                        color_discrete_map={
                            f"Curva Real Promedio (K={n_lotes_k})": "#0057D2",
                            "Curva Suavizada Propuesta": "#059669"
                        },
                        markers=True,
                        hover_data={"Corte": True, "% Producción": ":.2f%"}
                    )
                    fig_sim.update_layout(
                        height=340,
                        margin=dict(l=10, r=10, t=25, b=10),
                        xaxis=dict(title="Semana de Corte (C1 a C15)", dtick=1),
                        yaxis=dict(title="% de Producción Semanal", ticksuffix="%"),
                        legend=dict(orientation="h", yanchor="bottom", y=1.05, xanchor="left", x=0, title=dict(text="")),
                        hovermode="x unified"
                    )
                    estilizar_figura_plotly(fig_sim)
                    st.plotly_chart(fig_sim, use_container_width=True)

                    st.markdown(f"""
                    <div style="background: #F8FAFC; border: 1px solid #CBD5E1; border-radius: 6px; padding: 6px 12px; font-size: 0.82rem; color: #334155; margin-top: -10px;">
                        <strong>Métricas Calibradas:</strong> Inicio: <strong>{dia_inicio_calc} días</strong> | Pico: <strong>Corte {corte_pico_idx} ({dia_pico_calc} días)</strong> | Desbotone: <strong>{dias_desb_calc} días</strong> | Lotes Analizados: <strong>{n_lotes_k} de {n_lotes_total}</strong>
                    </div>
                    """, unsafe_allow_html=True)

                with col_sim_der:
                    st.markdown(f"**Pesos por Semana de Corte — {var_seleccionada}**")
                    filas_tabla = []
                    for i in range(1, 16):
                        filas_tabla.append({
                            "Corte": f"Corte {i}",
                            "Real_K": round(pesos_real_k[i-1] * 100.0, 2),
                            "Suavizada": round(pesos_suav[i-1] * 100.0, 2)
                        })
                    filas_tabla.append({
                        "Corte": "TOTAL",
                        "Real_K": 100.00,
                        "Suavizada": 100.00
                    })
                    df_pesos_fiori = pd.DataFrame(filas_tabla)

                    render_fiori_table_html(
                        df_pesos_fiori,
                        cols_order=["Corte", "Real_K", "Suavizada"],
                        numeric_cols=["Real_K", "Suavizada"],
                        total_row_val="TOTAL",
                        total_row_col="Corte",
                        format_dict={
                            "Real_K": "{:.2f}%",
                            "Suavizada": "{:.2f}%"
                        },
                        column_styles={
                            "Corte": {"th": "text-align: left; width: 85px;", "td": "text-align: left; font-weight: 600; width: 85px;"},
                            "Real_K": {"th": "text-align: right; width: 100px;", "td": "text-align: right; width: 100px; color: #0057D2;"},
                            "Suavizada": {"th": "text-align: right; width: 110px;", "td": "text-align: right; font-weight: 700; width: 110px; color: #059669;"}
                        },
                        max_height="380px"
                    )

                    c_btn_save, c_btn_csv = st.columns([1.3, 1.0])
                    with c_btn_save:
                        if st.button("Guardar Curva Calibrada en SQLite", type="primary", key="btn_save_curva_calibrada", use_container_width=True):
                            from app.services.curvas_service import guardar_curva_calibrada_en_db
                            ok_s, msg_s = guardar_curva_calibrada_en_db(
                                db,
                                variedad_nombre=var_seleccionada,
                                pesos_cortes=pesos_dict_save,
                                dia_inicio=dia_inicio_calc,
                                dia_pico=dia_pico_calc,
                                dias_desb=dias_desb_calc
                            )
                            if ok_s:
                                st.success(msg_s)
                                st.toast(msg_s)
                            else:
                                st.error(msg_s)

                    with c_btn_csv:
                        csv_pesos = df_pesos_fiori.to_csv(index=False).encode('utf-8')
                        st.download_button(
                            "Descargar Pesos (CSV)",
                            data=csv_pesos,
                            file_name=f"Pesos_Curva_{var_seleccionada}_K{k_ciclos}.csv",
                            mime="text/csv",
                            key="btn_dl_pesos_sim",
                            use_container_width=True
                        )

    # =========================================================================
    # PESTAÑA 5: CALIDAD Y PÉRDIDAS (CAMAS PILOTO)
    # Arquitectura Estricta: 0 SQL en UI, delega 100% a app.services.piloto_service
    # =========================================================================
    with tab5:
        st.subheader("Calidad y Pérdidas de Campo (Camas Piloto)")
        st.caption("Auditoría agronómica de rendimiento comercial, fenología y análisis Pareto de las 13 causales de descarte en ciclos piloto.")

        from app.services.piloto_service import (
            parsear_y_guardar_reporte_piloto,
            obtener_resumen_ejecutivo_piloto,
            obtener_pareto_causales_perdida,
            obtener_desempeno_por_bloque_y_variedad
        )

        # 1. Carga de Archivo Excel
        with st.expander("Ingestar Nuevo Reporte de Camas Piloto (Excel .xlsx)", expanded=False):
            c_up1, c_up2 = st.columns([3, 1])
            with c_up1:
                archivo_piloto = st.file_uploader(
                    "Seleccione el archivo oficial de Camas Piloto (.xlsx):",
                    type=["xlsx", "xls"],
                    key="uploader_piloto_tab5"
                )
            with c_up2:
                st.write("")
                st.write("")
                if archivo_piloto is not None:
                    if st.button("Procesar Reporte", type="primary", use_container_width=True, key="btn_proc_piloto_tab5"):
                        with st.spinner("Procesando ciclos, cortes y 13 causales de pérdida..."):
                            res_ing = parsear_y_guardar_reporte_piloto(archivo_piloto.getvalue(), archivo_piloto.name, db=db)
                            if res_ing.get("status") == "success":
                                st.success(res_ing.get("mensaje"))
                                st.toast("Reporte procesado exitosamente")
                                st.rerun()
                            else:
                                st.error(res_ing.get("mensaje", "Error procesando reporte."))

        # 2. Resumen Ejecutivo (4 Fiori KPI Cards)
        resumen = obtener_resumen_ejecutivo_piloto(db=db)
        if not resumen.get("tiene_datos", False):
            st.info("No hay ciclos de camas piloto registrados en SQLite SSOT. Cargue un archivo Excel para habilitar los diagnósticos.")
        else:
            rb_val = resumen.get("rendimiento_bruto_pct", 0.0)
            rn_val = resumen.get("rendimiento_neto_pct", 0.0)
            mc_val = resumen.get("merma_campo_pct", 0.0)
            d_desb = resumen.get("dias_promedio_desbotone", 0.0)
            d_corte = resumen.get("dias_promedio_inicio_corte", 0.0)

            rn_badge = "Óptimo" if rn_val >= 80.0 else "Atención"
            rn_bg = "#ECFDF5" if rn_val >= 80.0 else "#FEF3C7"
            rn_color = "#047857" if rn_val >= 80.0 else "#B45309"

            mc_badge = "Bajo Control" if mc_val <= 10.0 else "Crítico"
            mc_bg = "#ECFDF5" if mc_val <= 10.0 else "#FEE2E2"
            mc_color = "#047857" if mc_val <= 10.0 else "#DC2626"

            cards_piloto = [
                {
                    "title": "RENDIMIENTO BRUTO",
                    "value": f"{rb_val:.1f}%",
                    "subvalue": f"{resumen.get('total_brutos', 0):,} tallos",
                    "badge": f"{resumen.get('total_camas', 0)} Camas",
                    "subtext": "Producción total biológica en campo"
                },
                {
                    "title": "RENDIMIENTO NETO",
                    "value": f"{rn_val:.1f}%",
                    "subvalue": f"{resumen.get('total_comerciales', 0):,} tallos",
                    "badge": rn_badge,
                    "badge_bg": rn_bg,
                    "badge_color": rn_color,
                    "subtext": "Tallos comerciales aprovechables"
                },
                {
                    "title": "MERMA EN CAMPO",
                    "value": f"{mc_val:.1f}%",
                    "subvalue": f"{resumen.get('total_perdidos', 0):,} tallos",
                    "badge": mc_badge,
                    "badge_bg": mc_bg,
                    "badge_color": mc_color,
                    "subtext": "Descarte fitosanitario y mecánico"
                },
                {
                    "title": "CICLO FENOLÓGICO",
                    "value": f"{d_desb:.0f} d",
                    "subvalue": f"1er Corte {d_corte:.0f} d",
                    "badge": "Días Siembra",
                    "subtext": f"Ventana a corte: {max(0, d_corte - d_desb):.0f} días"
                }
            ]
            render_fiori_kpi_cards(cards_piloto, margin="6px 0 16px 0")

            # 3. Gráfico de Pareto de las 13 Causales con Filtros
            st.markdown("#### Análisis de Pérdidas por Causal (Ley de Pareto 80/20)")
            col_f1, col_f2, col_f3 = st.columns([1.5, 2.5, 2.0])
            with col_f1:
                filtro_bloque = st.selectbox("Filtrar por Bloque:", ["Todos", "02", "03", "04", "05", "06"], key="sel_pareto_bloque")
            with col_f2:
                desempeno = obtener_desempeno_por_bloque_y_variedad(db=db)
                df_vars = desempeno.get("por_variedad", pd.DataFrame())
                lista_vars = ["Todas"] + sorted(df_vars['variedad'].dropna().unique().tolist()) if not df_vars.empty else ["Todas"]
                filtro_variedad = st.selectbox("Filtrar por Variedad:", lista_vars, key="sel_pareto_var")
            with col_f3:
                st.write("")
                st.caption("Filtros dinámicos procesados en SQLite SSOT.")

            b_arg = None if filtro_bloque == "Todos" else filtro_bloque
            v_arg = None if filtro_variedad == "Todas" else filtro_variedad
            df_pareto = obtener_pareto_causales_perdida(bloque=b_arg, variedad=v_arg, db=db)

            if df_pareto.empty or df_pareto['tallos_perdidos'].sum() == 0:
                st.warning("No hay registros de pérdidas para la combinación de filtros seleccionada.")
            else:
                import plotly.graph_objects as go
                fig_pareto = go.Figure()
                fig_pareto.add_trace(go.Bar(
                    x=df_pareto['causal'],
                    y=df_pareto['tallos_perdidos'],
                    name="Tallos Perdidos",
                    marker_color="#DC2626",
                    yaxis="y1"
                ))
                fig_pareto.add_trace(go.Scatter(
                    x=df_pareto['causal'],
                    y=df_pareto['pct_acumulado'],
                    name="% Acumulado (Pareto)",
                    mode="lines+markers",
                    line=dict(color="#2563EB", width=2.5),
                    marker=dict(size=6, color="#1D4ED8"),
                    yaxis="y2"
                ))
                fig_pareto.add_shape(
                    type="line",
                    x0=-0.5, x1=len(df_pareto)-0.5,
                    y0=80, y1=80,
                    yref="y2",
                    line=dict(color="#D97706", width=1.5, dash="dash")
                )
                fig_pareto.update_layout(
                    height=380,
                    margin=dict(l=10, r=10, t=30, b=50),
                    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
                    yaxis=dict(title="Tallos Perdidos", showgrid=True, gridcolor="#E2E8F0"),
                    yaxis2=dict(
                        title="% Acumulado",
                        overlaying="y",
                        side="right",
                        range=[0, 105],
                        ticksuffix="%",
                        showgrid=False
                    ),
                    xaxis=dict(tickangle=-30),
                    paper_bgcolor="rgba(0,0,0,0)",
                    plot_bgcolor="rgba(0,0,0,0)"
                )
                st.plotly_chart(fig_pareto, use_container_width=True)

            # 4. Desempeño Comparativo: Bruto vs Comercial por Bloque
            st.markdown("#### Desempeño Agronómico por Bloque y Variedad")
            df_bloques = desempeno.get("por_bloque", pd.DataFrame())
            if not df_bloques.empty:
                col_g1, col_g2 = st.columns([1.5, 1.0])
                with col_g1:
                    import plotly.graph_objects as go
                    fig_b = go.Figure()
                    fig_b.add_trace(go.Bar(
                        x=df_bloques['bloque'].astype(str),
                        y=df_bloques['tallos_brutos'],
                        name="Tallos Brutos",
                        marker_color="#93C5FD"
                    ))
                    fig_b.add_trace(go.Bar(
                        x=df_bloques['bloque'].astype(str),
                        y=df_bloques['tallos_comerciales'],
                        name="Tallos Comerciales",
                        marker_color="#10B981"
                    ))
                    fig_b.update_layout(
                        barmode="group",
                        height=320,
                        title="Producción Bruta vs Comercial por Bloque",
                        margin=dict(l=10, r=10, t=35, b=30),
                        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
                        yaxis=dict(title="Tallos", showgrid=True, gridcolor="#E2E8F0"),
                        xaxis=dict(title="Bloque"),
                        paper_bgcolor="rgba(0,0,0,0)",
                        plot_bgcolor="rgba(0,0,0,0)"
                    )
                    st.plotly_chart(fig_b, use_container_width=True)

                with col_g2:
                    st.markdown("##### Resumen de Merma por Bloque")
                    df_b_table = df_bloques[['bloque', 'rendimiento_neto_pct', 'merma_campo_pct', 'alerta_mezcla']].copy()
                    df_b_table.columns = ['Bloque', 'Neto (%)', 'Merma (%)', 'Pureza']
                    render_fiori_table_html(
                        df_b_table,
                        cols_order=['Bloque', 'Neto (%)', 'Merma (%)', 'Pureza'],
                        format_dict={'Neto (%)': '{:.1f}%', 'Merma (%)': '{:.1f}%'},
                        max_height="320px"
                    )

            # 5. Alertas de Pureza Varietal (Mezcla) y Diagnóstico por Variedad
            df_vars = desempeno.get("por_variedad", pd.DataFrame())
            if not df_vars.empty:
                mezcla_total = df_vars['tallos_mezcla'].sum()
                if mezcla_total > 0:
                    vars_mezcla = df_vars[df_vars['tallos_mezcla'] > 0]
                    st.warning(
                        f"ALERTA FITOSANITARIA DE PUREZA VARIETAL: Se detectaron {mezcla_total:,} tallos clasificados con la causal 'Mezcla' "
                        f"en {len(vars_mezcla)} variedades ({', '.join(vars_mezcla['variedad'].tolist()[:5])}). "
                        f"Verifique la trazabilidad del material vegetal y el saneamiento de camas."
                    )
                else:
                    st.success("Trazabilidad y pureza varietal 100% bajo control: 0 tallos por causal 'Mezcla'.")

                st.markdown("##### Matriz de Rendimiento y Pérdidas por Variedad")
                df_v_show = df_vars[['variedad', 'camas', 'tallos_comerciales', 'tallos_perdidos', 'rendimiento_neto_pct', 'merma_campo_pct', 'alerta_mezcla']].copy()
                df_v_show.columns = ['Variedad', 'Camas', 'Comerciales', 'Perdidos', 'Neto (%)', 'Merma (%)', 'Estado Pureza']
                render_fiori_table_html(
                    df_v_show,
                    cols_order=['Variedad', 'Camas', 'Comerciales', 'Perdidos', 'Neto (%)', 'Merma (%)', 'Estado Pureza'],
                    numeric_cols=['Camas', 'Comerciales', 'Perdidos', 'Neto (%)', 'Merma (%)'],
                    format_dict={'Comerciales': '{:,.0f}', 'Perdidos': '{:,.0f}', 'Neto (%)': '{:.1f}%', 'Merma (%)': '{:.1f}%'},
                    max_height="400px"
                )
