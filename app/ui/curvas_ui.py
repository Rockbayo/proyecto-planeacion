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
from app.ui.styles import estilizar_figura_plotly, render_fiori_table_html
from app.services.variedades_inv_service import (
    inicializar_datos_variedades_inv,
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


def render_ficha_inv_kpi_cards(tot_vars: int, prom_aprov: float, prom_corte_luz: float, prom_desb: float,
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
            col_aprov = "#047857" if prom_aprov >= 0.80 else "#D97706"
            badge_aprov_bg = "#ECFDF5" if prom_aprov >= 0.80 else "#FEF3C7"
            st.markdown(f"""
            <div style="min-height: 110px; height: 110px; display: flex; flex-direction: column; justify-content: space-between;">
                <div style="display: flex; justify-content: space-between; align-items: center;">
                    <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">📈 Aprovechamiento</span>
                    <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: {badge_aprov_bg}; color: {col_aprov};">{prom_aprov*100:.1f}%</span>
                </div>
                <div style="font-size: 1.40rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                    {prom_aprov*100:.1f}% <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">tallos/pl.</small>
                </div>
                <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                    <div style="width: {min(100.0, prom_aprov*100):.1f}%; height: 100%; background-color: {col_aprov}; border-radius: 3px;"></div>
                </div>
                <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px;">
                    Rendimiento fenológico comercial
                </div>
            </div>
            """, unsafe_allow_html=True)

    with k3:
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

    with k4:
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

    with k5:
        with st.container(border=True):
            st.markdown(f"""
            <div style="min-height: 110px; height: 110px; display: flex; flex-direction: column; justify-content: space-between;">
                <div style="display: flex; justify-content: space-between; align-items: center;">
                    <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🌾 Arranques / Ciclo</span>
                    <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #E8F4FD; color: #0057D2;">Cosecha</span>
                </div>
                <div style="font-size: 1.40rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                    {prom_inicio:.0f} d <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">/ Ciclo {prom_ciclo:.0f} d</small>
                </div>
                <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px;">
                    Inicio de corte / Cierre de cama
                </div>
            </div>
            """, unsafe_allow_html=True)


def render_labores_kpi_cards(tot_camas_desb: int, horas_desb: float, ops_desb: float,
                             camas_inician_arr: int, camas_liberadas: int):
    """Renderiza las 5 Tarjetas Ejecutivas Fiori Horizon al inicio de la pestaña de Labores en Cultivo."""
    k1, k2, k3, k4, k5 = st.columns(5)

    with k1:
        with st.container(border=True):
            st.markdown(f"""
            <div style="min-height: 110px; height: 110px; display: flex; flex-direction: column; justify-content: space-between;">
                <div style="display: flex; justify-content: space-between; align-items: center;">
                    <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">✂️ Desbotone Semanal</span>
                    <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #ECFDF5; color: #047857;">Programación</span>
                </div>
                <div style="font-size: 1.40rem; font-weight: 700; color: #047857; line-height: 1.2;">
                    {tot_camas_desb:,} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">camas</small>
                </div>
                <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px;">
                    Camas a intervenir en la semana
                </div>
            </div>
            """, unsafe_allow_html=True)

    with k2:
        with st.container(border=True):
            st.markdown(f"""
            <div style="min-height: 110px; height: 110px; display: flex; flex-direction: column; justify-content: space-between;">
                <div style="display: flex; justify-content: space-between; align-items: center;">
                    <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">⏱️ Mano de Obra</span>
                    <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #F1F5F9; color: #475569;">1 c/h</span>
                </div>
                <div style="font-size: 1.40rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                    {horas_desb:,.0f} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">horas</small>
                </div>
                <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px;">
                    Rendimiento: 1 cama por hora
                </div>
            </div>
            """, unsafe_allow_html=True)

    with k3:
        with st.container(border=True):
            st.markdown(f"""
            <div style="min-height: 110px; height: 110px; display: flex; flex-direction: column; justify-content: space-between;">
                <div style="display: flex; justify-content: space-between; align-items: center;">
                    <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">👥 Personal Desbotone</span>
                    <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #ECFDF5; color: #047857;">42h/sem</span>
                </div>
                <div style="font-size: 1.40rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                    {ops_desb:.1f} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">operarios</small>
                </div>
                <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px;">
                    Jornada legal semanal completa
                </div>
            </div>
            """, unsafe_allow_html=True)

    with k4:
        with st.container(border=True):
            st.markdown(f"""
            <div style="min-height: 110px; height: 110px; display: flex; flex-direction: column; justify-content: space-between;">
                <div style="display: flex; justify-content: space-between; align-items: center;">
                    <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🌾 Inicio de Arranques</span>
                    <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #E8F4FD; color: #0057D2;">Cosecha</span>
                </div>
                <div style="font-size: 1.40rem; font-weight: 700; color: #0057D2; line-height: 1.2;">
                    {camas_inician_arr:,} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">camas</small>
                </div>
                <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px;">
                    Inician corte comercial esta semana
                </div>
            </div>
            """, unsafe_allow_html=True)

    with k5:
        with st.container(border=True):
            st.markdown(f"""
            <div style="min-height: 110px; height: 110px; display: flex; flex-direction: column; justify-content: space-between;">
                <div style="display: flex; justify-content: space-between; align-items: center;">
                    <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🏁 Camas que se Liberan</span>
                    <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #FEF9C3; color: #854D0E;">Rotación</span>
                </div>
                <div style="font-size: 1.40rem; font-weight: 700; color: #854D0E; line-height: 1.2;">
                    {camas_liberadas:,} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">camas</small>
                </div>
                <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px;">
                    Fin de ciclo / Disponibles para siembra
                </div>
            </div>
            """, unsafe_allow_html=True)


def render_curvas_module(db):
    """Renderiza el Módulo de Rendimiento e Histórico en Campo (Curvas e Índices)."""

    tab1, tab2, tab3, tab4 = st.tabs([
        "📊 Análisis por Flor y Periodo",
        "📋 Ficha Técnica INV",
        "📅 Programación de Labores en Cultivo",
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
    # PESTAÑA 2: FICHA TÉCNICA DE VARIEDADES (COMITÉS INV)
    # REGLA ARQUITECTURAL: 1. Tarjetas al inicio | 2. Filtros e interacción debajo
    # =========================================================================
    with tab2:
        st.subheader("Ficha Técnica de Variedades Evaluadas (Comités INV)")
        st.caption("Parámetros fenológicos oficiales para comités técnicos INV, aprovechamiento comercial esperado y calibración agronómica de fotoperiodo (Corte de Luz).")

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
                        help="Descargar archivo Excel con formato corporativo Fiori, cabecera azul, columna verde de Aprovechamiento, amarilla de Corte de Luz y fila de totales/promedios."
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
            prom_aprov = float(df_filtrado["Aprovechamiento"].mean()) if ("Aprovechamiento" in df_filtrado.columns and tot_vars > 0) else 0.807
            prom_corte_luz = float(df_filtrado["Corte de Luz"].mean()) if tot_vars > 0 else 0.0
            prom_desb = float(df_filtrado["Dias_Desb"].mean()) if tot_vars > 0 else 0.0
            prom_inicio = float(df_filtrado["Dia_Inicio"].mean()) if tot_vars > 0 else 0.0
            prom_pico = float(df_filtrado["Dia_Pico"].mean()) if tot_vars > 0 else 0.0
            prom_ciclo = float(df_filtrado["Dias_Ciclo"].mean()) if tot_vars > 0 else 0.0

            with tarjetas_inv_placeholder:
                render_ficha_inv_kpi_cards(tot_vars, prom_aprov, prom_corte_luz, prom_desb, prom_inicio, prom_pico, prom_ciclo)

            # 3. TABLA DE DATOS IDÉNTICA A LA HOJA 'DATOS_VARIEDADES' CON ESTILO SAP FIORI
            st.markdown("#### Ficha Técnica de Variedades Evaluadas")
            st.caption(f"Mostrando {tot_vars} variedades evaluadas con rendimiento fenológico de campo (Aprovechamiento) y días de fotoperiodo vegetativo (Corte de Luz).")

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

        # 1. CONTENEDOR DE TARJETAS AL INICIO DE LA PESTAÑA
        tarjetas_labores_placeholder = st.container()

        # 2. FILTROS Y CONTROLES DE INTERACCIÓN DEBAJO DE LAS TARJETAS
        st.markdown("---")
        col_sem1, col_sem2, col_sem3 = st.columns([1.5, 1.5, 3.0], vertical_alignment="bottom")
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
                📅 <strong>Semana S{semana_sel}</strong>: {lunes_sem.strftime('%d-%b-%Y')} al {domingo_sem.strftime('%d-%b-%Y')}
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

        # 3. SUBPESTAÑAS DE SÁBANAS OPERATIVAS
        tab_desb, tab_arr = st.tabs([
            f"✂️ Sábana de Desbotone (S{semana_sel})",
            f"🌾 Sábana de Arranques de Camas (S{semana_sel})"
        ])

        # -------------------------------------------------------------
        # SUBPESTAÑA 1: PROGRAMA DESBOTONE SEMANAL JARDINES DE CHÍA
        # -------------------------------------------------------------
        with tab_desb:
            c_head_d, c_btn_d = st.columns([3.0, 2.0], vertical_alignment="bottom")
            with c_head_d:
                st.markdown(f'''
                <div style="display: flex; align-items: center; gap: 10px; margin-bottom: 4px;">
                    <h4 style="margin: 0; color: #0F172A; font-weight: 700;">Programa Desbotone Semanal Jardines de Chía</h4>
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
                        "📥 Desbotone (.xlsx)",
                        data=excel_desb_bytes,
                        file_name=f"Programa_Desbotone_Semanal_{anio_sel}{int(semana_sel):02d}.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        key=f"btn_dl_desb_xlsx_s{semana_sel}",
                        disabled=tot_camas_desb == 0,
                        help="Descargar archivo Excel oficial con la plantilla 'Programa Desbotone Semanal Jardines de Chía' y matriz de días de ejecución."
                    )
                with col_b2:
                    csv_desb_bytes = df_desb_sem.to_csv(index=False).encode('utf-8-sig')
                    st.download_button(
                        "📥 Descargar CSV",
                        data=csv_desb_bytes,
                        file_name=f"Programa_Desbotone_Semanal_{anio_sel}{int(semana_sel):02d}.csv",
                        mime="text/csv",
                        key=f"btn_dl_desb_csv_s{semana_sel}",
                        disabled=tot_camas_desb == 0
                    )

            if tot_camas_desb == 0:
                st.info(f"ℹ️ No hay camas programadas para labor de desbotone en la Semana S{semana_sel}.")
            else:
                fila_tot_desb = calcular_fila_total_desbotone(df_desb_sem)
                df_desb_display = pd.concat([df_desb_sem, pd.DataFrame([fila_tot_desb])], ignore_index=True)

                render_fiori_table_html(
                    df_desb_display,
                    cols_order=[
                        "Bloque", "Cama", "Lado", "Variedad", "Día_Desb", ".",
                        "lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "Observaciones"
                    ],
                    numeric_cols=["."],
                    meta_cols=["Bloque", "Cama", "Lado", "Variedad", "Día_Desb", "lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "Observaciones"],
                    total_row_val="Total",
                    total_row_col="Bloque",
                    column_styles={
                        "Bloque": {"th": "text-align: center; width: 60px;", "td": "text-align: center; font-weight: 600; width: 60px;"},
                        "Cama": {"th": "text-align: center; width: 60px;", "td": "text-align: center; font-weight: 700; width: 60px;"},
                        "Lado": {"th": "text-align: center; width: 50px;", "td": "text-align: center; font-weight: 700; width: 50px;"},
                        "Variedad": {"th": "text-align: left; min-width: 140px;", "td": "text-align: left; font-weight: 600; min-width: 140px;"},
                        "Día_Desb": {"th": "text-align: center; width: 90px;", "td": "text-align: center; font-weight: 600; color: #0057D2; width: 90px;"},
                        ".": {"th": "text-align: center; width: 45px;", "td": "text-align: center; font-weight: 700; width: 45px;"},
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
        # SUBPESTAÑA 2: PROGRAMA ARRANQUES SEMANAL JARDINES DE CHÍA
        # -------------------------------------------------------------
        with tab_arr:
            c_head_a, c_btn_a = st.columns([3.0, 2.0], vertical_alignment="bottom")
            with c_head_a:
                st.markdown(f'''
                <div style="display: flex; align-items: center; gap: 10px; margin-bottom: 4px;">
                    <h4 style="margin: 0; color: #0F172A; font-weight: 700;">Programa Arranques Semanal Jardines de Chía</h4>
                    <span style="background-color: #D9EAD3; color: #145A32; font-weight: 800; font-size: 0.82rem; padding: 3px 10px; border-radius: 4px; border: 1px solid #82E0AA;">
                        Sem_Arranque: {anio_sel}{int(semana_sel):02d}
                    </span>
                </div>
                ''', unsafe_allow_html=True)
                st.caption(f"Camas a arrancar/erradicar en la semana: **{len(df_arr_sem)} camas** | Espacio habilitado para registrar la fecha real de erradicación en campo.")
            with c_btn_a:
                col_ba1, col_ba2 = st.columns(2)
                with col_ba1:
                    excel_arr_bytes = exportar_excel_sabana_arranques(df_arr_sem, int(semana_sel), int(anio_sel))
                    st.download_button(
                        "📥 Arranques (.xlsx)",
                        data=excel_arr_bytes,
                        file_name=f"Programa_Arranques_Semanal_{anio_sel}{int(semana_sel):02d}.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        key=f"btn_dl_arr_xlsx_s{semana_sel}",
                        disabled=len(df_arr_sem) == 0,
                        help="Descargar archivo Excel oficial con la plantilla 'Programa Arranques Semanal Jardines de Chía' y columna para Fecha Erradicación."
                    )
                with col_ba2:
                    csv_arr_bytes = df_arr_sem.to_csv(index=False).encode('utf-8-sig')
                    st.download_button(
                        "📥 Descargar CSV",
                        data=csv_arr_bytes,
                        file_name=f"Programa_Arranques_Semanal_{anio_sel}{int(semana_sel):02d}.csv",
                        mime="text/csv",
                        key=f"btn_dl_arr_csv_s{semana_sel}",
                        disabled=len(df_arr_sem) == 0
                    )

            if df_arr_sem.empty:
                st.info(f"ℹ️ No hay camas programadas para arranque en la Semana S{semana_sel}.")
            else:
                fila_tot_arr = calcular_fila_total_arranques(df_arr_sem)
                df_arr_display = pd.concat([df_arr_sem, pd.DataFrame([fila_tot_arr])], ignore_index=True)

                render_fiori_table_html(
                    df_arr_display,
                    cols_order=[
                        "Bloque", "Cama", "Lado", "Variedad", ".", "Fecha Erradicación"
                    ],
                    numeric_cols=["."],
                    meta_cols=["Bloque", "Cama", "Lado", "Variedad", "Fecha Erradicación"],
                    total_row_val="Total",
                    total_row_col="Bloque",
                    column_styles={
                        "Bloque": {"th": "text-align: center; width: 70px;", "td": "text-align: center; font-weight: 600; width: 70px;"},
                        "Cama": {"th": "text-align: center; width: 70px;", "td": "text-align: center; font-weight: 700; width: 70px;"},
                        "Lado": {"th": "text-align: center; width: 60px;", "td": "text-align: center; font-weight: 700; width: 60px;"},
                        "Variedad": {"th": "text-align: left; min-width: 160px;", "td": "text-align: left; font-weight: 600; min-width: 160px;"},
                        ".": {"th": "text-align: center; width: 50px;", "td": "text-align: center; font-weight: 700; width: 50px;"},
                        "Fecha Erradicación": {"th": "text-align: center; min-width: 180px;", "td": "border: 1px dashed #CBD5E1 !important; background-color: #FFFFFF !important; text-align: center; min-width: 180px;"}
                    },
                    max_height="540px"
                )

    # =========================================================================
    # PESTAÑA 4: INGRESO DE DATOS Y MOTOR DE SUAVIZACIÓN
    # =========================================================================
    with tab4:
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
                        render_fiori_table_html(
                            df_res_sim,
                            numeric_cols=['Día Inicio', 'Día Pico'],
                            max_height="400px"
                        )
                        st.info("💡 **Nota del Motor de Cálculo:** Las curvas suavizadas se calculan en memoria a partir de los datos históricos y parámetros del ForeCast. No sobrescriben datos maestros hasta su aprobación formal en el Módulo de Calibración.")

                        if st.button("Limpiar Simulador", type="secondary"):
                            st.session_state.pop('df_hist_full', None)
                            st.rerun()
