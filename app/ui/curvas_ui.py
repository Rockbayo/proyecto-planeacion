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
import io
import datetime
import streamlit as st
import pandas as pd
import plotly.express as px
from app.models.models import Variedad
from app.ui.styles import estilizar_figura_plotly
from app.services.variedades_inv_service import (
    inicializar_datos_variedades_inv,
    obtener_variedades_base,
    calcular_fila_total,
    actualizar_parametro_corte_luz,
    calcular_cronograma_labores,
    exportar_excel_comite_inv
)


@st.cache_data(ttl=600, show_spinner=False)
def cargar_historico_curvas_cache(mtime: float) -> pd.DataFrame:
    """
    Carga y normaliza el archivo Historico_Curvas.csv con caché eficiente en memoria.
    Se invalida automáticamente si la fecha de modificación del archivo cambia.
    """
    if not os.path.exists('Historico_Curvas.csv'):
        return pd.DataFrame()

    df = pd.read_csv('Historico_Curvas.csv')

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
    """Renderiza las 5 Tarjetas Ejecutivas Fiori Horizon siempre al inicio de la pestaña."""
    k1, k2, k3, k4, k5 = st.columns(5)

    col_aprov = "#047857" if aprov_ponderado >= 0.80 else "#D97706"
    badge_aprov_bg = "#ECFDF5" if aprov_ponderado >= 0.80 else "#FEF3C7"

    with k1:
        with st.container(border=True):
            st.markdown(f"""
            <div style="min-height: 110px; height: 110px; display: flex; flex-direction: column; justify-content: space-between;">
                <div style="display: flex; justify-content: space-between; align-items: center;">
                    <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🌾 Ciclos Totales</span>
                    <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #F1F5F9; color: #475569;">Histórico</span>
                </div>
                <div style="font-size: 1.40rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                    {tot_ciclos:,} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">lotes</small>
                </div>
                <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px;">
                    Lotes cosechados evaluados
                </div>
            </div>
            """, unsafe_allow_html=True)

    with k2:
        with st.container(border=True):
            st.markdown(f"""
            <div style="min-height: 110px; height: 110px; display: flex; flex-direction: column; justify-content: space-between;">
                <div style="display: flex; justify-content: space-between; align-items: center;">
                    <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🌱 Plantas Sembradas</span>
                    <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #ECFDF5; color: #047857;">Inicial</span>
                </div>
                <div style="font-size: 1.40rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                    {tot_plantas:,.0f}
                </div>
                <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px;">
                    Población vegetal inicial
                </div>
            </div>
            """, unsafe_allow_html=True)

    with k3:
        with st.container(border=True):
            st.markdown(f"""
            <div style="min-height: 110px; height: 110px; display: flex; flex-direction: column; justify-content: space-between;">
                <div style="display: flex; justify-content: space-between; align-items: center;">
                    <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🌸 Tallos Cosechados</span>
                    <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #E8F4FD; color: #0057D2;">Producción</span>
                </div>
                <div style="font-size: 1.40rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                    {tot_tallos:,.0f}
                </div>
                <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px;">
                    Corte comercial obtenido
                </div>
            </div>
            """, unsafe_allow_html=True)

    with k4:
        with st.container(border=True):
            st.markdown(f"""
            <div style="min-height: 110px; height: 110px; display: flex; flex-direction: column; justify-content: space-between;">
                <div style="display: flex; justify-content: space-between; align-items: center;">
                    <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">📈 Aprovechamiento</span>
                    <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: {badge_aprov_bg}; color: {col_aprov};">{aprov_ponderado*100:.1f}%</span>
                </div>
                <div style="font-size: 1.40rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                    {aprov_ponderado*100:.1f}% <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">tallos/pl.</small>
                </div>
                <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                    <div style="width: {min(100.0, aprov_ponderado*100):.1f}%; height: 100%; background-color: {col_aprov}; border-radius: 3px;"></div>
                </div>
                <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px;">
                    Rendimiento real ponderado
                </div>
            </div>
            """, unsafe_allow_html=True)

    with k5:
        with st.container(border=True):
            st.markdown(f"""
            <div style="min-height: 110px; height: 110px; display: flex; flex-direction: column; justify-content: space-between;">
                <div style="display: flex; justify-content: space-between; align-items: center;">
                    <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">⏱️ Ciclo Fenológico</span>
                    <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #E8F4FD; color: #0057D2;">Días</span>
                </div>
                <div style="font-size: 1.40rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                    {prom_dia_inicio} d <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">/ Pico {prom_dia_pico} d</small>
                </div>
                <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px;">
                    Días desde siembra a inicio/pico
                </div>
            </div>
            """, unsafe_allow_html=True)


def render_ficha_inv_kpi_cards(tot_vars: int, prom_corte_luz: float, prom_desb: float,
                               prom_inicio: float, prom_pico: float, prom_ciclo: float):
    """Renderiza las 5 Tarjetas Ejecutivas Fiori Horizon al inicio de la pestaña de Ficha INV."""
    k1, k2, k3, k4, k5 = st.columns(5)

    with k1:
        with st.container(border=True):
            st.markdown(f"""
            <div style="min-height: 110px; height: 110px; display: flex; flex-direction: column; justify-content: space-between;">
                <div style="display: flex; justify-content: space-between; align-items: center;">
                    <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🌾 Variedades</span>
                    <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #F1F5F9; color: #475569;">Comité INV</span>
                </div>
                <div style="font-size: 1.40rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                    {tot_vars} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">variedades</small>
                </div>
                <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px;">
                    Portafolio en evaluación activa
                </div>
            </div>
            """, unsafe_allow_html=True)

    with k2:
        with st.container(border=True):
            st.markdown(f"""
            <div style="min-height: 110px; height: 110px; display: flex; flex-direction: column; justify-content: space-between;">
                <div style="display: flex; justify-content: space-between; align-items: center;">
                    <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">💡 Corte de Luz</span>
                    <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #FEF9C3; color: #854D0E;">Fotoperiodo</span>
                </div>
                <div style="font-size: 1.40rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                    {prom_corte_luz:.0f} d <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">promedio</small>
                </div>
                <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px;">
                    Días con luz vegetativa artificial
                </div>
            </div>
            """, unsafe_allow_html=True)

    with k3:
        with st.container(border=True):
            st.markdown(f"""
            <div style="min-height: 110px; height: 110px; display: flex; flex-direction: column; justify-content: space-between;">
                <div style="display: flex; justify-content: space-between; align-items: center;">
                    <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">✂️ Desbotone</span>
                    <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #ECFDF5; color: #047857;">Manejo</span>
                </div>
                <div style="font-size: 1.40rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                    {prom_desb:.0f} d <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">siembra</small>
                </div>
                <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px;">
                    Días siembra a poda lateral
                </div>
            </div>
            """, unsafe_allow_html=True)

    with k4:
        with st.container(border=True):
            st.markdown(f"""
            <div style="min-height: 110px; height: 110px; display: flex; flex-direction: column; justify-content: space-between;">
                <div style="display: flex; justify-content: space-between; align-items: center;">
                    <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🌾 Arranques (Corte)</span>
                    <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #E8F4FD; color: #0057D2;">Cosecha</span>
                </div>
                <div style="font-size: 1.40rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                    {prom_inicio:.0f} d <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">/ Pico {prom_pico:.0f} d</small>
                </div>
                <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px;">
                    Días de siembra a corte comercial
                </div>
            </div>
            """, unsafe_allow_html=True)

    with k5:
        with st.container(border=True):
            st.markdown(f"""
            <div style="min-height: 110px; height: 110px; display: flex; flex-direction: column; justify-content: space-between;">
                <div style="display: flex; justify-content: space-between; align-items: center;">
                    <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">⏱️ Ciclo Total Finca</span>
                    <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #F1F5F9; color: #475569;">Cierre Cama</span>
                </div>
                <div style="font-size: 1.40rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                    {prom_ciclo:.0f} d <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">duración</small>
                </div>
                <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px;">
                    Días totales a desmonte de cama
                </div>
            </div>
            """, unsafe_allow_html=True)


def render_curvas_module(db):
    """Renderiza el Módulo de Rendimiento e Histórico en Campo (Curvas e Índices)."""

    tab1, tab2, tab3 = st.tabs([
        "📊 Análisis por Flor y Periodo",
        "📋 Ficha Técnica INV y Labores Culturales",
        "⚙️ Ingreso y Simulación de Datos"
    ])

    # =========================================================================
    # PESTAÑA 1: ANÁLISIS POR FLOR Y PERIODO
    # REGLA ARQUITECTURAL: 1. Tarjetas al inicio | 2. Filtros debajo
    # =========================================================================
    with tab1:
        st.subheader("Análisis de Aprovechamiento y Curvas Reales de Campo")
        st.caption("Comportamiento y rendimiento fenológico real obtenido por tipo de flor o variedad en ciclos cosechados.")

        if not os.path.exists('Historico_Curvas.csv'):
            st.warning("⚠️ No hay datos históricos disponibles (`Historico_Curvas.csv`). Por favor, cargue un reporte en la pestaña de Ingreso de Datos.")
            return

        mtime = os.path.getmtime('Historico_Curvas.csv')
        df_hist = cargar_historico_curvas_cache(mtime).copy()

        if df_hist.empty:
            st.warning("⚠️ El archivo histórico está vacío. Por favor cargue registros válidos.")
            return

        # Cargar información de Flor y Color de la BD maestra
        var_to_flor, var_to_color = obtener_mapeo_variedades(db)

        df_hist['Flor'] = df_hist['Variedad'].astype(str).str.strip().str.lower().map(var_to_flor).fillna('Desconocida')
        df_hist['Color'] = df_hist['Variedad'].astype(str).str.strip().str.lower().map(var_to_color).fillna('Desconocido')

        min_date = df_hist['FechaInicioProduccion'].min()
        max_date = df_hist['FechaInicioProduccion'].max()

        if pd.isna(min_date) or pd.isna(max_date):
            st.warning("⚠️ Las fechas de inicio de producción en el histórico no son válidas.")
            return

        # 1. CONTENEDOR DE TARJETAS AL INICIO DE LA PESTAÑA
        tarjetas_placeholder = st.container()

        # 2. FILTROS Y OBJETOS DE INTERACCIÓN DEBAJO DE LAS TARJETAS
        st.markdown("---")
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

        start_ts = pd.to_datetime(start_date)
        end_ts = pd.to_datetime(end_date)

        mask = (df_hist['FechaInicioProduccion'] >= start_ts) & (df_hist['FechaInicioProduccion'] <= end_ts)
        df_filtered = df_hist.loc[mask].copy()

        if df_filtered.empty:
            # Si no hay datos, renderizar tarjetas en cero
            with tarjetas_placeholder:
                render_curvas_kpi_cards(0, 0.0, 0.0, 0.0, 0, 0)
            st.info("ℹ️ No hay ciclos cosechados en el periodo seleccionado. Intente ampliar el rango de fechas.")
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
                df_show = df_final.copy()
                df_show['Ciclos Evaluados'] = df_show['Ciclos Evaluados'].map("{:,.0f}".format)
                df_show['Total Plantas'] = df_show['Total Plantas'].map("{:,.0f}".format)
                df_show['Total Tallos'] = df_show['Total Tallos'].map("{:,.0f}".format)
                df_show['Aprovechamiento'] = (df_show['Aprovechamiento'] * 100).map("{:.1f}%".format)
                df_show['Día Inicio (Promedio)'] = df_show['Día Inicio (Promedio)'].map("{:.0f}".format)
                df_show['Día Pico (Promedio)'] = df_show['Día Pico (Promedio)'].map("{:.0f}".format)

                st.markdown("")
                c_tbl_head, c_tbl_down = st.columns([3, 1], vertical_alignment="bottom")
                with c_tbl_head:
                    st.markdown("#### Resumen Consolidado por Tipo de Flor")
                    st.caption(f"Detalle consolidado para {tot_ciclos} lotes cosechados entre {start_date} y {end_date}.")
                with c_tbl_down:
                    csv_export = df_final.to_csv(index=False).encode('utf-8')
                    st.download_button(
                        "📥 Descargar Resumen (CSV)",
                        data=csv_export,
                        file_name=f"Resumen_Curvas_Por_Flor_{start_date}_{end_date}.csv",
                        mime="text/csv",
                        key="btn_descarga_curvas_flor"
                    )

                st.dataframe(df_show, hide_index=True, width='stretch')

                st.markdown("#### Comportamiento Fenológico por Días de Vida")
                df_plot = pd.DataFrame(records_plot).sort_values(['Serie', 'Día de Vida'])

                fig = px.line(
                    df_plot,
                    x='Día de Vida',
                    y='% de Producción',
                    color='Serie',
                    markers=True,
                    title=f"Curvas de Cosecha por Días de Vida ({start_date} a {end_date})",
                    labels={'% de Producción': '% de Producción', 'Día de Vida': 'Días de Vida (desde siembra)'},
                    hover_data={'Corte': True, 'Día de Vida': True, '% de Producción': ':.1f%'}
                )
                fig.update_layout(
                    xaxis=dict(title="Días de Vida (Días desde siembra)", tickmode='linear', dtick=2),
                    yaxis=dict(title="% de Producción Semanal/Corte", ticksuffix="%"),
                    hovermode="x unified",
                    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1)
                )
                estilizar_figura_plotly(fig)
                st.plotly_chart(fig, width='stretch')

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
                st.warning("⚠️ Seleccione al menos una variedad para graficar y analizar.")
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
                    flor_v = group['Flor'].iloc[0] if not group.empty else ''

                    resultados_var.append({
                        'Variedad': var_name,
                        'Flor': flor_v,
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

                    df_base_v = df_res_var[['Variedad', 'Flor', 'Ciclos Evaluados', 'Total Plantas', 'Total Tallos', 'Aprovechamiento', 'Día Inicio (Promedio)', 'Día Pico (Promedio)']].copy()
                    row_total_v = pd.DataFrame([{
                        'Variedad': 'TOTAL / PROMEDIO',
                        'Flor': '-',
                        'Ciclos Evaluados': tot_ciclos_v,
                        'Total Plantas': tot_plantas_v,
                        'Total Tallos': tot_tallos_v,
                        'Aprovechamiento': aprov_ponderado_v,
                        'Día Inicio (Promedio)': prom_dia_inicio_v,
                        'Día Pico (Promedio)': prom_dia_pico_v
                    }])

                    df_final_v = pd.concat([df_base_v, row_total_v], ignore_index=True)
                    df_show_v = df_final_v.copy()
                    df_show_v['Ciclos Evaluados'] = df_show_v['Ciclos Evaluados'].map("{:,.0f}".format)
                    df_show_v['Total Plantas'] = df_show_v['Total Plantas'].map("{:,.0f}".format)
                    df_show_v['Total Tallos'] = df_show_v['Total Tallos'].map("{:,.0f}".format)
                    df_show_v['Aprovechamiento'] = (df_show_v['Aprovechamiento'] * 100).map("{:.1f}%".format)
                    df_show_v['Día Inicio (Promedio)'] = df_show_v['Día Inicio (Promedio)'].map("{:.0f}".format)
                    df_show_v['Día Pico (Promedio)'] = df_show_v['Día Pico (Promedio)'].map("{:.0f}".format)

                    st.markdown("")
                    c_tbl_head2, c_tbl_down2 = st.columns([3, 1], vertical_alignment="bottom")
                    with c_tbl_head2:
                        st.markdown("#### Resumen Comparativo de Variedades")
                        st.caption(f"Comparativa de {len(vars_selected)} variedades seleccionadas ({tot_ciclos_v} lotes evaluados).")
                    with c_tbl_down2:
                        csv_export_v = df_final_v.to_csv(index=False).encode('utf-8')
                        st.download_button(
                            "📥 Descargar Resumen (CSV)",
                            data=csv_export_v,
                            file_name=f"Resumen_Curvas_Variedades_{start_date}_{end_date}.csv",
                            mime="text/csv",
                            key="btn_descarga_curvas_var"
                        )

                    st.dataframe(df_show_v, hide_index=True, width='stretch')

                    st.markdown("#### Comportamiento Fenológico por Días de Vida")
                    df_plot_v = pd.DataFrame(records_plot_var).sort_values(['Serie', 'Día de Vida'])

                    fig = px.line(
                        df_plot_v,
                        x='Día de Vida',
                        y='% de Producción',
                        color='Serie',
                        markers=True,
                        title=f"Curvas de Variedades por Días de Vida ({start_date} a {end_date})",
                        labels={'% de Producción': '% de Producción', 'Día de Vida': 'Días de Vida (desde siembra)'},
                        hover_data={'Corte': True, 'Día de Vida': True, '% de Producción': ':.1f%'}
                    )
                    fig.update_layout(
                        xaxis=dict(title="Días de Vida (Días desde siembra)", tickmode='linear', dtick=2),
                        yaxis=dict(title="% de Producción Semanal/Corte", ticksuffix="%"),
                        hovermode="x unified",
                        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1)
                    )
                    estilizar_figura_plotly(fig)
                    st.plotly_chart(fig, width='stretch')

    # =========================================================================
    # PESTAÑA 2: FICHA TÉCNICA INV Y LABORES CULTURALES
    # REGLA ARQUITECTURAL: 1. Tarjetas al inicio | 2. Filtros e interacción debajo
    # =========================================================================
    with tab2:
        st.subheader("Ficha Técnica de Variedades Evaluadas y Labores Culturales (Comités INV)")
        st.caption("Parámetros fenológicos oficiales para comités técnicos INV, inducción de fotoperiodo y calendario de labores culturales de campo.")

        df_inv_base = obtener_variedades_base()

        if df_inv_base.empty:
            st.warning("⚠️ No se encontraron registros de variedades evaluadas para Comités INV. Verifique la existencia de 'data/datos_variedades_inv.csv'.")
        else:
            # 1. TARJETAS EJECUTIVAS FIORI HORIZON SIEMPRE AL INICIO DE LA PESTAÑA
            tarjetas_inv_placeholder = st.container()

            # 2. FILTROS Y CONTROLES DE INTERACCIÓN DEBAJO DE LAS TARJETAS
            st.markdown("---")
            c_flt1, c_flt2, c_down = st.columns([1.5, 2.0, 2.5], vertical_alignment="bottom")

            with c_flt1:
                flores_disp = ["Todas"] + sorted([str(f) for f in df_inv_base["Flor"].dropna().unique() if str(f).strip().lower() != "total"])
                flor_sel = st.selectbox("Filtrar por Tipo de Flor:", flores_disp, key="inv_flt_flor")

            with c_flt2:
                busq_var = st.text_input("Buscar Variedad:", placeholder="Ej. Copper, Lovato...", key="inv_flt_busq_var")

            # Aplicar filtros
            df_filtrado = df_inv_base.copy()
            if flor_sel != "Todas":
                df_filtrado = df_filtrado[df_filtrado["Flor"] == flor_sel]
            if busq_var.strip():
                df_filtrado = df_filtrado[df_filtrado["Variedad"].astype(str).str.contains(busq_var.strip(), case=False, na=False)]

            with c_down:
                col_d1, col_d2 = st.columns(2)
                with col_d1:
                    excel_inv_bytes = exportar_excel_comite_inv(df_filtrado)
                    st.download_button(
                        "📥 Descargar INV (.xlsx)",
                        data=excel_inv_bytes,
                        file_name=f"Ficha_Tecnica_Variedades_INV_{datetime.date.today().strftime('%Y%m%d')}.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        key="btn_descarga_excel_inv",
                        help="Descargar archivo Excel con formato corporativo, cabecera azul, columna amarilla de Corte de Luz y fila de totales/promedios."
                    )
                with col_d2:
                    csv_inv_bytes = df_filtrado.to_csv(index=False).encode('utf-8-sig')
                    st.download_button(
                        "📥 Descargar CSV",
                        data=csv_inv_bytes,
                        file_name=f"Ficha_Tecnica_Variedades_INV_{datetime.date.today().strftime('%Y%m%d')}.csv",
                        mime="text/csv",
                        key="btn_descarga_csv_inv"
                    )

            # INYECTAR LAS TARJETAS ARRIBA DE TODO EN tarjetas_inv_placeholder
            tot_vars = len(df_filtrado)
            prom_corte_luz = float(df_filtrado["Corte de Luz"].mean()) if tot_vars > 0 else 0.0
            prom_desb = float(df_filtrado["Dias_Desb"].mean()) if tot_vars > 0 else 0.0
            prom_inicio = float(df_filtrado["Dia_Inicio"].mean()) if tot_vars > 0 else 0.0
            prom_pico = float(df_filtrado["Dia_Pico"].mean()) if tot_vars > 0 else 0.0
            prom_ciclo = float(df_filtrado["Dias_Ciclo"].mean()) if tot_vars > 0 else 0.0

            with tarjetas_inv_placeholder:
                render_ficha_inv_kpi_cards(tot_vars, prom_corte_luz, prom_desb, prom_inicio, prom_pico, prom_ciclo)

            # 3. TABLA DE DATOS IDÉNTICA A LA HOJA 'DATOS_VARIEDADES'
            st.markdown("#### Ficha Técnica de Variedades Evaluadas")
            st.caption(f"Mostrando {tot_vars} variedades evaluadas. La columna 'Corte de Luz' es el parámetro agronómico clave para inducción de floración.")

            fila_tot = calcular_fila_total(df_filtrado)
            df_display = pd.concat([df_filtrado, pd.DataFrame([fila_tot])], ignore_index=True)

            df_tabla_show = df_display.copy()
            for col_num in ["Dia_Inicio", "Dia_Pico", "Dias_Ciclo", "Span_Dias", "Dias_Desb", "Desb_Corte", "Corte de Luz"]:
                if col_num in df_tabla_show.columns:
                    df_tabla_show[col_num] = df_tabla_show[col_num].apply(
                        lambda x: f"{int(round(float(x)))}" if pd.notna(x) and str(x) != "" and str(x) != "nan" else "-"
                    )

            df_tabla_show = df_tabla_show.fillna("-")

            st.dataframe(
                df_tabla_show,
                hide_index=True,
                width='stretch',
                column_config={
                    "Flor": st.column_config.TextColumn("Flor", width="small"),
                    "Color": st.column_config.TextColumn("Color", width="small"),
                    "Variedad": st.column_config.TextColumn("Variedad", width="medium"),
                    "Dia_Inicio": st.column_config.TextColumn("Día Inicio", help="Días de siembra a inicio de corte comercial"),
                    "Dia_Pico": st.column_config.TextColumn("Día Pico", help="Días de siembra al pico de corte"),
                    "Dias_Ciclo": st.column_config.TextColumn("Días Ciclo", help="Días totales del ciclo de la cama"),
                    "Span_Dias": st.column_config.TextColumn("Span Días", help="Ventana de cosecha (Días Ciclo - Día Inicio)"),
                    "Dias_Desb": st.column_config.TextColumn("Días Desb", help="Días de siembra al desbotone en campo"),
                    "Desb_Corte": st.column_config.TextColumn("Desb Corte", help="Días entre desbotone e inicio de corte"),
                    "Corte de Luz": st.column_config.TextColumn("💡 Corte de Luz", help="Parámetro agronómico: días de iluminación vegetativa"),
                    "Dia_Siembra": st.column_config.TextColumn("Día Siembra", width="small", help="Día habitual de siembra programada"),
                }
            )

            # 4. EXPANDER: EDICIÓN DEL PARÁMETRO AGRONÓMICO 'CORTE DE LUZ'
            with st.expander("✏️ Ajustar Parámetro Agronómico 'Corte de Luz' por Variedad", expanded=False):
                st.info("💡 **Parámetro Fenológico**: El Corte de Luz determina cuántos días de iluminación artificial vegetativa requiere la variedad antes de suspender la luz para inducir floración. Modifíquelo cuando observe respuestas fenológicas específicas en campo.")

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
                    if st.button("💾 Guardar Parámetro", type="primary", key="btn_guardar_corte_luz"):
                        ok, msg = actualizar_parametro_corte_luz(var_a_editar, nuevo_valor_luz)
                        if ok:
                            st.success(f"✅ {msg}")
                            st.rerun()
                        else:
                            st.error(f"❌ {msg}")

            # 5. PROGRAMACIÓN Y PROYECCIÓN DE LABORES CULTURALES DE CULTIVO
            st.markdown("---")
            st.markdown("### 📅 Programación y Proyección de Labores Culturales de Cultivo")
            st.caption("A partir de la fecha de siembra y los parámetros fenológicos de la variedad, se calculan automáticamente las fechas exactas para Corte de Luz, Desbotone, Arranques, Pico de Cosecha y Cierre de Cama.")

            col_p1, col_p2, col_p3 = st.columns([2, 1.5, 1.5], vertical_alignment="bottom")
            with col_p1:
                var_prog = st.selectbox("Seleccione Variedad para Programación:", vars_disponibles, key="sel_var_prog_labores")
            with col_p2:
                fecha_siembra_prog = st.date_input(
                    "Fecha de Siembra (Lote/Cama):",
                    value=datetime.date.today(),
                    key="date_siembra_prog_labores"
                )
            with col_p3:
                cama_opcional = st.text_input("Identificador Cama / Lote (Opcional):", placeholder="Ej. 01-014-A", key="txt_cama_prog_labores")

            cronograma = calcular_cronograma_labores(var_prog, fecha_siembra_prog)
            labores = cronograma["Labores"]
            df_labores = pd.DataFrame(labores)

            # 4 tarjetas de resumen de fechas de labores culturales
            c_lb1, c_lb2, c_lb3, c_lb4 = st.columns(4)
            with c_lb1:
                with st.container(border=True):
                    st.markdown(f"""
                    <div style="min-height: 95px; display: flex; flex-direction: column; justify-content: space-between;">
                        <div style="display: flex; justify-content: space-between; align-items: center;">
                            <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">💡 Corte de Luz</span>
                            <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #FEF9C3; color: #854D0E;">{labores[0]['Días desde Siembra']}</span>
                        </div>
                        <div style="font-size: 1.25rem; font-weight: 700; color: #131E29;">
                            {labores[0]['Fecha Programada']}
                        </div>
                        <div style="font-size: 0.72rem; color: #64748B;">
                            {labores[0]['Día Semana'].capitalize()} ({labores[0]['Semana']})
                        </div>
                    </div>
                    """, unsafe_allow_html=True)

            with c_lb2:
                with st.container(border=True):
                    st.markdown(f"""
                    <div style="min-height: 95px; display: flex; flex-direction: column; justify-content: space-between;">
                        <div style="display: flex; justify-content: space-between; align-items: center;">
                            <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">✂️ Desbotone</span>
                            <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #ECFDF5; color: #047857;">{labores[1]['Días desde Siembra']}</span>
                        </div>
                        <div style="font-size: 1.25rem; font-weight: 700; color: #131E29;">
                            {labores[1]['Fecha Programada']}
                        </div>
                        <div style="font-size: 0.72rem; color: #64748B;">
                            {labores[1]['Día Semana'].capitalize()} ({labores[1]['Semana']})
                        </div>
                    </div>
                    """, unsafe_allow_html=True)

            with c_lb3:
                with st.container(border=True):
                    st.markdown(f"""
                    <div style="min-height: 95px; display: flex; flex-direction: column; justify-content: space-between;">
                        <div style="display: flex; justify-content: space-between; align-items: center;">
                            <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🌾 Arranques (Corte)</span>
                            <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #E8F4FD; color: #0057D2;">{labores[2]['Días desde Siembra']}</span>
                        </div>
                        <div style="font-size: 1.25rem; font-weight: 700; color: #131E29;">
                            {labores[2]['Fecha Programada']}
                        </div>
                        <div style="font-size: 0.72rem; color: #64748B;">
                            {labores[2]['Día Semana'].capitalize()} ({labores[2]['Semana']})
                        </div>
                    </div>
                    """, unsafe_allow_html=True)

            with c_lb4:
                with st.container(border=True):
                    st.markdown(f"""
                    <div style="min-height: 95px; display: flex; flex-direction: column; justify-content: space-between;">
                        <div style="display: flex; justify-content: space-between; align-items: center;">
                            <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🏁 Cierre de Cama</span>
                            <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #F1F5F9; color: #475569;">{labores[4]['Días desde Siembra']}</span>
                        </div>
                        <div style="font-size: 1.25rem; font-weight: 700; color: #131E29;">
                            {labores[4]['Fecha Programada']}
                        </div>
                        <div style="font-size: 0.72rem; color: #64748B;">
                            {labores[4]['Día Semana'].capitalize()} ({labores[4]['Semana']})
                        </div>
                    </div>
                    """, unsafe_allow_html=True)

            st.markdown("")
            col_tlab, col_dlab = st.columns([3, 1], vertical_alignment="bottom")
            with col_tlab:
                cama_str = f" | Cama: {cama_opcional}" if cama_opcional.strip() else ""
                st.markdown(f"##### Cronograma Detallado de Labores ({var_prog}{cama_str} | Siembra: {fecha_siembra_prog.strftime('%Y-%m-%d')})")
            with col_dlab:
                csv_labores = df_labores.to_csv(index=False).encode('utf-8-sig')
                st.download_button(
                    "📥 Exportar Cronograma (CSV)",
                    data=csv_labores,
                    file_name=f"Cronograma_Labores_{var_prog}_{fecha_siembra_prog.strftime('%Y%m%d')}.csv",
                    mime="text/csv",
                    key="btn_descarga_labores_csv"
                )

            st.dataframe(
                df_labores[["Labor", "Fase", "Días desde Siembra", "Fecha Programada", "Día Semana", "Semana", "Objetivo Técnico"]],
                hide_index=True,
                width='stretch'
            )

    # =========================================================================
    # PESTAÑA 3: INGRESO DE DATOS Y MOTOR DE SUAVIZACIÓN
    # =========================================================================
    with tab3:
        st.subheader("Ingreso de Datos y Motor de Suavización de Curvas")
        st.caption("Cargue el Reporte de Camas Piloto (Cosecha real y mermas) para actualizar estadísticamente el comportamiento fenológico.")

        if "ver_uploader_camas_piloto" not in st.session_state:
            st.session_state["ver_uploader_camas_piloto"] = 0

        if "flash_curvas_success" in st.session_state:
            st.success(st.session_state.pop("flash_curvas_success"))

        archivo = st.file_uploader(
            "📥 Subir Reporte Camas Piloto (Excel):",
            type=["xlsx", "xls"],
            key=f"uploader_camas_piloto_{st.session_state['ver_uploader_camas_piloto']}"
        )

        if archivo is not None:
            col1, col2 = st.columns(2)
            with col1:
                num_ciclos = st.slider(
                    "Cantidad de Ciclos a evaluar (# Periodos):",
                    min_value=1, max_value=50, value=9,
                    help="Toma los últimos N lotes/ciclos cosechados de la variedad para ponderar su comportamiento reciente."
                )
            with col2:
                alpha = st.slider(
                    "Porcentaje de Ponderación (Peso de los N ciclos recientes):",
                    min_value=0.0, max_value=1.0, value=1.00, step=0.05,
                    help="1.0 asigna 100% de peso a los N ciclos recientes (estadística pura de corto plazo). 0.0 mantiene el histórico completo."
                )

            if st.button("Procesar e Integrar Archivo", type="primary"):
                with st.spinner("Procesando e integrando lotes al histórico..."):
                    try:
                        excel_obj = pd.ExcelFile(archivo.getvalue())
                        hojas = excel_obj.sheet_names
                        hoja_target = 'CapturaCiclos2' if 'CapturaCiclos2' in hojas else hojas[0]
                        df_ciclos = pd.read_excel(excel_obj, sheet_name=hoja_target)

                        df_nuevo = df_ciclos.dropna(subset=['Variedad']).copy()
                        for f in ['FechaSiembra', 'FechaDesbotone', 'FechaInicioProduccion']:
                            if f in df_nuevo.columns:
                                df_nuevo[f] = pd.to_datetime(df_nuevo[f], errors='coerce').dt.normalize()

                        lotes_nuevos = 0
                        variedades_a_analizar = []

                        if os.path.exists('Historico_Curvas.csv'):
                            df_hist_local = pd.read_csv('Historico_Curvas.csv')
                            if not df_hist_local.empty:
                                for f in ['FechaSiembra', 'FechaDesbotone', 'FechaInicioProduccion']:
                                    if f in df_hist_local.columns:
                                        df_hist_local[f] = pd.to_datetime(df_hist_local[f], errors='coerce').dt.normalize()

                                merge_cols = ['Variedad', 'FechaSiembra', 'NumeroPlantas']
                                if all(c in df_nuevo.columns and c in df_hist_local.columns for c in merge_cols):
                                    df_merged = pd.merge(df_nuevo, df_hist_local[merge_cols], on=merge_cols, how='left', indicator=True)
                                    df_truly_new = df_nuevo[df_merged['_merge'] == 'left_only'].copy()
                                else:
                                    df_truly_new = df_nuevo

                                lotes_nuevos = len(df_truly_new)

                                if lotes_nuevos > 0:
                                    df_consolidado = pd.concat([df_hist_local, df_truly_new], ignore_index=True)
                                    df_consolidado.to_csv('Historico_Curvas.csv', index=False)
                                    variedades_a_analizar = df_truly_new['Variedad'].unique()
                                else:
                                    df_consolidado = df_hist_local
                            else:
                                df_nuevo.to_csv('Historico_Curvas.csv', index=False)
                                df_consolidado = df_nuevo
                                lotes_nuevos = len(df_nuevo)
                                variedades_a_analizar = df_nuevo['Variedad'].unique()
                        else:
                            df_nuevo.to_csv('Historico_Curvas.csv', index=False)
                            df_consolidado = df_nuevo
                            lotes_nuevos = len(df_nuevo)
                            variedades_a_analizar = df_nuevo['Variedad'].unique()

                        st.cache_data.clear()
                        st.session_state['df_hist_full'] = df_consolidado
                        st.session_state['variedades_a_analizar'] = variedades_a_analizar
                        st.session_state['lotes_nuevos'] = lotes_nuevos
                        st.session_state['ver_uploader_camas_piloto'] += 1

                        msg_curvas = f"✅ Archivo procesado con éxito: {lotes_nuevos} lotes nuevos integrados al histórico de curvas." if lotes_nuevos > 0 else "ℹ️ Archivo procesado: Todos los registros ya existían en el histórico de curvas."
                        st.session_state['flash_curvas_success'] = msg_curvas
                        st.toast(msg_curvas)
                        st.rerun()

                    except Exception as e:
                        import traceback
                        st.error(f"❌ Error al procesar el archivo: {e}")
                        st.text(traceback.format_exc())

            if 'df_hist_full' in st.session_state:
                lotes_nuevos = st.session_state.get('lotes_nuevos', 0)
                if lotes_nuevos == 0:
                    st.warning("⚠️ El archivo subido no contiene ciclos nuevos. Todos los registros ya existían en el histórico.")
                else:
                    st.success(f"✅ Se integraron {lotes_nuevos} lotes nuevos al histórico.")

                df_full = st.session_state['df_hist_full']
                cortes_cols = [f'Corte {i}' for i in range(1, 16)]
                for c in cortes_cols:
                    if c not in df_full.columns:
                        df_full[c] = 0.0

                for f in ['FechaSiembra', 'FechaDesbotone', 'FechaInicioProduccion']:
                    if f in df_full.columns:
                        df_full[f] = pd.to_datetime(df_full[f], errors='coerce')

                variedades_nombres = st.session_state.get('variedades_a_analizar', [])
                if len(variedades_nombres) == 0 and 'Variedad' in df_full.columns:
                    variedades_nombres = df_full['Variedad'].unique()[:10]

                if len(variedades_nombres) > 0:
                    resultados_sim = []
                    for var in variedades_nombres:
                        df_var_all = df_full[df_full['Variedad'] == var].copy()
                        if len(df_var_all) == 0:
                            continue

                        if 'FechaSiembra' in df_var_all.columns:
                            df_var_all = df_var_all.sort_values('FechaSiembra')

                        total_plantas_hist = df_var_all['NumeroPlantas'].sum() if 'NumeroPlantas' in df_var_all.columns else 0
                        sum_cortes_hist = df_var_all[cortes_cols].sum()
                        total_tallos_hist = sum_cortes_hist.sum()
                        aprov_hist = total_tallos_hist / total_plantas_hist if total_plantas_hist > 0 else 0.0

                        curva_hist = {}
                        for i in range(1, 16):
                            c_val = sum_cortes_hist[f'Corte {i}']
                            curva_hist[f'c{i}'] = c_val / total_tallos_hist if total_tallos_hist > 0 else 0.0

                        dias_desb_list_hist = (df_var_all['FechaDesbotone'] - df_var_all['FechaSiembra']).dt.days.dropna()
                        dias_inicio_list_hist = (df_var_all['FechaInicioProduccion'] - df_var_all['FechaSiembra']).dt.days.dropna()
                        dia_inicio_hist = int(dias_inicio_list_hist.mean()) if not dias_inicio_list_hist.empty else 0
                        dias_desb_hist = int(dias_desb_list_hist.mean()) if not dias_desb_list_hist.empty else 0

                        corte_max_hist = sum_cortes_hist.idxmax() if total_tallos_hist > 0 else "Corte 1"
                        try:
                            semana_pico_hist = int(corte_max_hist.replace("Corte ", ""))
                        except Exception:
                            semana_pico_hist = 1
                        dia_pico_hist = (semana_pico_hist - 1) * 7 + 3

                        df_var_n_ciclos = df_var_all.tail(num_ciclos)
                        total_plantas_nuevo = df_var_n_ciclos['NumeroPlantas'].sum() if 'NumeroPlantas' in df_var_n_ciclos.columns else 0
                        if total_plantas_nuevo == 0:
                            continue

                        sum_cortes_nuevo = df_var_n_ciclos[cortes_cols].sum()
                        total_tallos_nuevo = sum_cortes_nuevo.sum()
                        aprov_nuevo = total_tallos_nuevo / total_plantas_nuevo if total_plantas_nuevo > 0 else 0.0

                        curva_nueva = {}
                        for i in range(1, 16):
                            c_val = sum_cortes_nuevo[f'Corte {i}']
                            curva_nueva[f'c{i}'] = c_val / total_tallos_nuevo if total_tallos_nuevo > 0 else 0.0

                        dias_desb_list = (df_var_n_ciclos['FechaDesbotone'] - df_var_n_ciclos['FechaSiembra']).dt.days.dropna()
                        dias_inicio_list = (df_var_n_ciclos['FechaInicioProduccion'] - df_var_n_ciclos['FechaSiembra']).dt.days.dropna()
                        dias_desb_nuevo = int(dias_desb_list.mean()) if not dias_desb_list.empty else 0
                        dias_inicio_nuevo = int(dias_inicio_list.mean()) if not dias_inicio_list.empty else 0

                        corte_max = sum_cortes_nuevo.idxmax() if total_tallos_nuevo > 0 else "Corte 1"
                        try:
                            semana_pico = int(corte_max.replace("Corte ", ""))
                        except Exception:
                            semana_pico = 1
                        dia_pico_nuevo = (semana_pico - 1) * 7 + 3

                        aprov_suavizado = (aprov_nuevo * alpha) + (aprov_hist * (1 - alpha))
                        dia_inicio_suav = int((dias_inicio_nuevo * alpha) + (dia_inicio_hist * (1 - alpha)))
                        dias_desb_suav = int((dias_desb_nuevo * alpha) + (dias_desb_hist * (1 - alpha)))
                        dia_pico_suav = int((dia_pico_nuevo * alpha) + (dia_pico_hist * (1 - alpha)))

                        curva_suavizada = {}
                        for i in range(1, 16):
                            curva_suavizada[f'c{i}'] = (curva_nueva[f'c{i}'] * alpha) + (curva_hist[f'c{i}'] * (1 - alpha))

                        suma_curva = sum(curva_suavizada.values())
                        if suma_curva > 0:
                            curva_suavizada = {k: v / suma_curva for k, v in curva_suavizada.items()}

                        res = {
                            'Variedad': var,
                            'Lotes Evaluados': len(df_var_n_ciclos),
                            'Aprov. Histórico': f"{aprov_hist*100:.1f}%",
                            f'Aprov. Reciente (N={num_ciclos})': f"{aprov_nuevo*100:.1f}%",
                            'Aprov. Ponderado': f"{aprov_suavizado*100:.1f}%",
                            'Día Inicio': dia_inicio_suav,
                            'Día Pico': dia_pico_suav
                        }
                        for i in range(1, 16):
                            res[f'Corte {i}'] = f"{curva_suavizada[f'c{i}']*100:.1f}%"

                        resultados_sim.append(res)

                    if resultados_sim:
                        df_res_sim = pd.DataFrame(resultados_sim)
                        st.markdown("#### 📊 Previsualización Dinámica de Curvas Suavizadas")
                        st.dataframe(df_res_sim, hide_index=True, width='stretch')
                        st.info("💡 **Nota del Motor de Cálculo:** Las curvas suavizadas se calculan en memoria a partir de los datos históricos y parámetros del ForeCast. No sobrescriben datos maestros hasta su aprobación formal en el Módulo de Calibración.")

                        if st.button("Limpiar Simulador", type="secondary"):
                            st.session_state.pop('df_hist_full', None)
                            st.rerun()
