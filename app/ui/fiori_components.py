"""
Componentes Visuales Limpios de la Plataforma de Planeación (En Lenguaje Ciudadano).
Diseñados para ofrecer una interfaz despejada, directa al grano y sin elementos repetidos:
1. Navegación única en el menú lateral izquierdo con nombres claros.
2. Cabecera compacta de sección (título, descripción de una línea y estado).
3. Tarjetas de resumen del cultivo actual en el Tablero General (gráfica por flor, Top 5 variedades y tabla consolidada).
"""

import os
from datetime import date
import streamlit as st
import pandas as pd


PAGE_FRIENDLY_LABELS = {
    "Dashboard General": "🏠 Tablero General",
    "ForeCast y Exportación": "📈 Proyección de Cosecha y Descargas",
    "Programación Diaria y Temporadas": "📅 Corte Diario y Temporadas",
    "Plan de Producción (MVA)": "📋 Plan Maestro de Producción",
    "Ocupación de Área y Capacidad": "🏗️ Ocupación",
    "Pedido Material Vegetal": "🌱 Pedido de Esquejes",
    "Plan de Enraizamiento": "🌿 Plan de Enraizamiento y Entrega a Campo",
    "Curvas e Índices (Campo)": "📊 Rendimiento e Histórico en Campo",
    "Calibración de Curvas": "🎯 Ajuste y Precisión de Curvas"
}

ALL_MODULES = list(PAGE_FRIENDLY_LABELS.keys())


def init_fiori_state():
    """Inicializa el módulo activo por defecto en el Tablero General."""
    if "fiori_active_module" not in st.session_state or st.session_state["fiori_active_module"] not in ALL_MODULES:
        st.session_state["fiori_active_module"] = "Dashboard General"


def navigate_to_module(module_name: str):
    """Cambia a la sección seleccionada."""
    if module_name not in ALL_MODULES:
        module_name = "Dashboard General"
    st.session_state["fiori_active_module"] = module_name


# ==============================================================================
# 1. NAVEGACIÓN ÚNICA Y LIMPIA EN EL MENÚ LATERAL
# ==============================================================================
def render_fiori_shellbar_and_navigation(db, engine, alertas_sop: dict = None) -> str:
    """
    Renderiza únicamente el menú lateral izquierdo limpio y organizado,
    eliminando las barras superiores repetidas y controles innecesarios.
    Retorna el nombre del módulo activo.
    """
    init_fiori_state()
    active_mod = st.session_state["fiori_active_module"]
    today = date.today()
    iso_year, iso_week, _ = today.isocalendar()

    with st.sidebar:
        st.markdown("### 🌸 Planeación Agrícola")
        st.caption("Gestión de Cultivo, Enraizamiento y Cosecha")
        st.markdown(
            f'<div style="background: #E8F4FD; color: #0057D2; padding: 5px 10px; border-radius: 6px; font-weight: 600; font-size: 0.80rem; text-align: center; border: 1px solid #B8D6F5; margin: 4px 0 10px 0;">📅 Semana {iso_week} • {iso_year}</div>',
            unsafe_allow_html=True
        )
        st.divider()

        st.session_state["fiori_sidebar_radio_sync"] = active_mod

        def _on_sidebar_nav():
            sel = st.session_state.get("fiori_sidebar_radio_sync")
            if sel:
                navigate_to_module(sel)

        st.radio(
            "Secciones de trabajo:",
            ALL_MODULES,
            format_func=lambda x: PAGE_FRIENDLY_LABELS.get(x, x),
            key="fiori_sidebar_radio_sync",
            on_change=_on_sidebar_nav
        )

    return st.session_state["fiori_active_module"]


# ==============================================================================
# 2. CABECERA COMPACTA DE SECCIÓN (SIN BOTONES DE RELLENO)
# ==============================================================================
def render_fiori_app_header(
    breadcrumb: str,
    title: str,
    subtitle: str,
    floorplan_badge: str = "",
    status_badge: str = "Activo",
    status_type: str = "ok",
    module_key: str = "default",
    export_df: pd.DataFrame = None,
    export_filename: str = "Reporte_Planeacion.csv"
) -> str:
    """
    Renderiza la información del módulo directamente en la Barra Superior Shellbar (azul corporativa fija),
    evitando que se oculte al hacer scroll y aprovechando el espacio al 100%.
    """
    today = date.today()
    iso_year, iso_week, _ = today.isocalendar()
    week_str = f"📅 S{iso_week} • {iso_year}"

    badge_cls = {
        "ok": "sap-badge-ok",
        "info": "sap-badge-info",
        "warn": "sap-badge-warn",
        "err": "sap-badge-err"
    }.get(status_type, "sap-badge-info")

    # Inyectar el contenido dinámico del módulo dentro de la barra superior fija (stHeader)
    # y mostrar un banner sticky integrado de alto contraste
    header_html = f"""
    <div class="fiori-unified-shell-banner">
        <div class="fiori-shell-content-left">
            <span class="fiori-shell-breadcrumb">{breadcrumb}</span>
            <div class="fiori-shell-title-row">
                <span class="fiori-shell-page-title">{title}</span>
                <span class="fiori-shell-subtitle-sep">•</span>
                <span class="fiori-shell-subtitle-text">{subtitle}</span>
            </div>
        </div>
        <div class="fiori-shell-content-right">
            <span class="sap-badge sap-badge-info fiori-shell-week-badge">{week_str}</span>
            <span class="sap-badge {badge_cls} fiori-shell-status-badge">{status_badge}</span>
        </div>
    </div>
    """
    st.markdown(header_html, unsafe_allow_html=True)
    return "Default"


# ==============================================================================
# 3. TARJETAS EJECUTIVAS ENRIQUECIDAS DEL CULTIVO (TABLERO GENERAL)
# ==============================================================================
def render_dashboard_kpi_cards(engine, db):
    """
    Renderiza las 4 Tarjetas Ejecutivas Enriquecidas del Tablero General en una sola fila:
    1. Variedades en Campo (% sobre catálogo y desglose por flor).
    2. Área Ocupada (% ocupación sobre 64,878 m² y área libre disponible).
    3. Lotes Sembrados (% capacidad sobre 1,120 camas y plantas promedio/lote).
    4. Plantas Vivas en Suelo (barra segmentada por flor y densidad plantas/m²).
    Incluye un desplegable discreto con el resumen tabular por tipo de flor.
    """
    df_metrics = pd.read_sql(
        """
        SELECT 
            count(distinct s.variedad_id) as vars_activas,
            count(s.id) as camas, 
            sum(s.plantas_sembradas) as plantas, 
            sum(s.area_m2) as area_ocupada 
        FROM siembras s
        """,
        engine
    )

    df_flor = pd.read_sql(
        """
        SELECT v.flor as "Flor",
               count(distinct v.id) as "Variedades",
               count(s.id) as "Lotes",
               sum(s.plantas_sembradas) as "Plantas",
               round(sum(s.area_m2), 1) as "Area_m2"
        FROM siembras s
        JOIN variedades v ON s.variedad_id = v.id
        GROUP BY v.flor
        ORDER BY "Plantas" DESC
        """,
        engine
    )

    vars_activas = int(df_metrics['vars_activas'].iloc[0]) if not df_metrics.empty and pd.notnull(df_metrics['vars_activas'].iloc[0]) else 0
    total_camas = int(df_metrics['camas'].iloc[0]) if not df_metrics.empty and pd.notnull(df_metrics['camas'].iloc[0]) else 0
    total_plantas = int(df_metrics['plantas'].iloc[0]) if not df_metrics.empty and pd.notnull(df_metrics['plantas'].iloc[0]) else 0
    area_ocupada = float(df_metrics['area_ocupada'].iloc[0]) if not df_metrics.empty and pd.notnull(df_metrics['area_ocupada'].iloc[0]) else 0.0

    # Constantes operativas de capacidad
    AREA_TOTAL_M2 = 64878.0
    CAMAS_CAPACIDAD_TOTAL = 1120

    pct_area = (area_ocupada / AREA_TOTAL_M2 * 100) if AREA_TOTAL_M2 > 0 else 0.0
    area_libre = max(0.0, AREA_TOTAL_M2 - area_ocupada)
    pct_camas = (total_camas / CAMAS_CAPACIDAD_TOTAL * 100) if CAMAS_CAPACIDAD_TOTAL > 0 else 0.0
    prom_plantas_lote = (total_plantas / total_camas) if total_camas > 0 else 0.0
    densidad_campo = (total_plantas / area_ocupada) if area_ocupada > 0 else 0.0

    # Desglose de flores para pie de tarjeta 1 y barra por especie
    flower_parts = []
    for _, rf in df_flor.iterrows():
        flower_parts.append(f"{rf['Flor']}: {int(rf['Variedades'])}")
    footer_t1 = " • ".join(flower_parts) if flower_parts else "Sin datos de flores"

    # Paleta de colores para barras segmentadas
    flower_palette = ["#0057D2", "#106333", "#D97706", "#7C3AED", "#0284C7", "#475569"]

    # Barra segmentada de variedades para tarjeta 1
    seg_vars_list = []
    for i, rf in df_flor.iterrows():
        v_pct = (rf["Variedades"] / vars_activas * 100) if vars_activas > 0 else 0
        c_color = flower_palette[i % len(flower_palette)]
        seg_vars_list.append(f'<div style="width: {v_pct:.1f}%; height: 100%; background-color: {c_color};" title="{rf["Flor"]}: {int(rf["Variedades"])} vars ({v_pct:.1f}%)"></div>')
    seg_vars_html = "".join(seg_vars_list) if seg_vars_list else '<div style="width: 100%; height: 100%; background-color: #0057D2;"></div>'

    # Segmentos para la barra multicolor de tarjeta 4 (plantas)
    seg_html_list = []
    tot_p_fl = df_flor["Plantas"].sum() if not df_flor.empty and df_flor["Plantas"].sum() > 0 else total_plantas
    for i, rf in df_flor.iterrows():
        f_pct = (rf["Plantas"] / tot_p_fl * 100) if tot_p_fl > 0 else 0
        c_color = flower_palette[i % len(flower_palette)]
        seg_html_list.append(f'<div style="width: {f_pct:.1f}%; height: 100%; background-color: {c_color};" title="{rf["Flor"]}: {f_pct:.1f}%"></div>')
    seg_html = "".join(seg_html_list) if seg_html_list else '<div style="width: 100%; height: 100%; background-color: #0057D2;"></div>'

    # 0. Cálculo de esquejes en tránsito en bancos (SSOT: SQLite vía database_sync_service)
    total_esquejes_bancos = 0
    total_bandejas_bancos = 0
    camas_proyectadas_bancos = 0.0
    semanas_bancos_str = "3 semanas"
    try:
        from app.services.database_sync_service import obtener_ejecucion_enraizamiento_df
        from app.services.enraizamiento_service import normalizar_codigo_semana
        df_ej = obtener_ejecucion_enraizamiento_df(db)
        if df_ej.empty and os.path.exists("Ejecucion_Real_Enraizamiento.csv"):
            df_ej = pd.read_csv("Ejecucion_Real_Enraizamiento.csv", encoding="utf-8")
        if not df_ej.empty and "Esquejes_Reales" in df_ej.columns:
            df_ej["Semana_Enraizamiento"] = df_ej["Semana_Enraizamiento"].astype(str).apply(normalizar_codigo_semana)
            df_ej = df_ej[df_ej["Semana_Enraizamiento"].str.len() >= 6]
            df_ej = df_ej.drop_duplicates(subset=["Semana_Enraizamiento", "Variedad"], keep="last")
            df_ej["Esquejes_Reales"] = pd.to_numeric(df_ej["Esquejes_Reales"], errors="coerce").fillna(0).astype(int)
            if "Bandejas_Reales" not in df_ej.columns:
                df_ej["Bandejas_Reales"] = (df_ej["Esquejes_Reales"] / 112.0).round().astype(int)
            else:
                df_ej["Bandejas_Reales"] = pd.to_numeric(df_ej["Bandejas_Reales"], errors="coerce").fillna(df_ej["Esquejes_Reales"] / 112.0).astype(int)
            if "Camas_Reales" not in df_ej.columns:
                df_ej["Camas_Reales"] = (df_ej["Esquejes_Reales"] / 4478.0).round(1)
            else:
                df_ej["Camas_Reales"] = pd.to_numeric(df_ej["Camas_Reales"], errors="coerce").fillna(df_ej["Esquejes_Reales"] / 4478.0).astype(float)
            df_con_datos = df_ej[df_ej["Esquejes_Reales"] > 0].groupby("Semana_Enraizamiento")[["Esquejes_Reales", "Bandejas_Reales", "Camas_Reales"]].sum().reset_index()
            if not df_con_datos.empty:
                ultimas_3 = df_con_datos.tail(3)
                total_esquejes_bancos = int(ultimas_3["Esquejes_Reales"].sum())
                total_bandejas_bancos = int(ultimas_3["Bandejas_Reales"].sum())
                camas_proyectadas_bancos = float(ultimas_3["Camas_Reales"].sum())
                semanas_bancos_str = " - ".join([f"S{str(s)[-2:]}" for s in ultimas_3["Semana_Enraizamiento"]])
    except Exception:
        pass

    # RENDERIZADO DE LAS 5 TARJETAS EN UNA SOLA FILA CON ALTURA HOMOGÉNEA
    col0, col1, col2, col3, col4 = st.columns(5)

    # TARJETA 0: ENRAIZAMIENTO (Esquejes en tránsito en bancos de propagación)
    with col0:
        with st.container(border=True):
            st.markdown(
                f"""
                <div style="min-height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                    <div style="display: flex; justify-content: space-between; align-items: center;">
                        <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🌿 Enraizamiento</span>
                        <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 5px; border-radius: 4px; background: #ECFDF5; color: #047857;">{semanas_bancos_str}</span>
                    </div>
                    <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                        {total_esquejes_bancos:,} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">esquejes</small>
                    </div>
                    <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                        <div style="width: 100%; height: 100%; background-color: #059669; border-radius: 3px;"></div>
                    </div>
                    <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;" title="{total_bandejas_bancos:,} bandejas de 112 cavidades • Proyección a campo: ~{camas_proyectadas_bancos:,.0f} camas">
                        <b>{total_bandejas_bancos:,}</b> bds • ~<b>{camas_proyectadas_bancos:,.0f}</b> camas proyect.
                    </div>
                </div>
                """,
                unsafe_allow_html=True
            )

    # TARJETA 1: VARIEDADES EN CAMPO (Exclusiva del cultivo activo, sin referencia al catálogo total)
    with col1:
        with st.container(border=True):
            st.markdown(
                f"""
                <div style="min-height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                    <div style="display: flex; justify-content: space-between; align-items: center;">
                        <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🌸 Variedades en Campo</span>
                        <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 5px; border-radius: 4px; background: #EBF5ED; color: #106333;">{len(df_flor)} especies</span>
                    </div>
                    <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                        {vars_activas:,} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">variedades</small>
                    </div>
                    <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden; display: flex;">
                        {seg_vars_html}
                    </div>
                    <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;" title="{footer_t1}">
                        {footer_t1}
                    </div>
                </div>
                """,
                unsafe_allow_html=True
            )

    # TARJETA 2: ÁREA OCUPADA
    with col2:
        with st.container(border=True):
            st.markdown(
                f"""
                <div style="min-height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                    <div style="display: flex; justify-content: space-between; align-items: center;">
                        <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">📐 Área Sembrada</span>
                        <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 5px; border-radius: 4px; background: #E8F4FD; color: #0057D2;">{pct_area:.1f}% uso</span>
                    </div>
                    <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                        {area_ocupada:,.0f} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">m² en suelo</small>
                    </div>
                    <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                        <div style="width: {min(100.0, pct_area):.1f}%; height: 100%; background-color: #106333; border-radius: 3px;"></div>
                    </div>
                    <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;" title="Espacio libre: {area_libre:,.0f} m² disponibles de {AREA_TOTAL_M2:,.0f} m² comerciales">
                        🟢 <b>{area_libre:,.0f} m²</b> libres ({100 - pct_area:.1f}%)
                    </div>
                </div>
                """,
                unsafe_allow_html=True
            )

    # TARJETA 3: PLANO DE SIEMBRAS (Camas activas en suelo)
    with col3:
        with st.container(border=True):
            st.markdown(
                f"""
                <div style="min-height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                    <div style="display: flex; justify-content: space-between; align-items: center;">
                        <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🚜 Plano de Siembras</span>
                        <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 5px; border-radius: 4px; background: #FFF4E5; color: #D97706;">{pct_camas:.1f}% techo</span>
                    </div>
                    <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                        {total_camas:,} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">camas activas</small>
                    </div>
                    <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                        <div style="width: {min(100.0, pct_camas):.1f}%; height: 100%; background-color: #D97706; border-radius: 3px;"></div>
                    </div>
                    <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                        Promedio: <b>{prom_plantas_lote:,.0f}</b> pl/cama
                    </div>
                </div>
                """,
                unsafe_allow_html=True
            )

    # TARJETA 4: PLANTAS VIVAS EN SUELO
    with col4:
        with st.container(border=True):
            st.markdown(
                f"""
                <div style="min-height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                    <div style="display: flex; justify-content: space-between; align-items: center;">
                        <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🌱 Plantas Sembradas</span>
                        <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 5px; border-radius: 4px; background: #F1F5F9; color: #475569;">{densidad_campo:.1f} pl/m²</span>
                    </div>
                    <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                        {total_plantas:,} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">plantas vivas</small>
                    </div>
                    <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden; display: flex;">
                        {seg_html}
                    </div>
                    <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                        Densidad real: <b>{densidad_campo:.1f}</b> plantas/m²
                    </div>
                </div>
                """,
                unsafe_allow_html=True
            )

    # DESPLEGABLE DISCRETO CON LA TABLA RESUMEN POR TIPO DE FLOR
    with st.expander("📋 Ver tabla resumen por Tipo de Flor", expanded=False):
        if not df_flor.empty:
            df_table = df_flor.copy()
            df_table.rename(columns={
                "Flor": "Tipo de Flor",
                "Variedades": "Variedades en Campo",
                "Lotes": "Lotes Sembrados",
                "Plantas": "Plantas Sembradas",
                "Area_m2": "Área Ocupada (m²)"
            }, inplace=True)
            df_table["% del Cultivo"] = (df_table["Plantas Sembradas"] / total_plantas * 100) if total_plantas > 0 else 0.0

            # Fila de totales consolidados
            tot_row = pd.DataFrame([{
                "Tipo de Flor": "TOTAL GENERAL",
                "Variedades en Campo": vars_activas,
                "Lotes Sembrados": total_camas,
                "Plantas Sembradas": total_plantas,
                "Área Ocupada (m²)": area_ocupada,
                "% del Cultivo": 100.0
            }])
            df_table = pd.concat([df_table, tot_row], ignore_index=True)

            from app.ui.styles import render_fiori_table_html
            render_fiori_table_html(
                df_table,
                total_col=None,
                total_row_val="TOTAL GENERAL",
                total_row_col="Tipo de Flor",
                format_dict={
                    "Variedades en Campo": "{:,.0f}",
                    "Lotes Sembrados": "{:,.0f}",
                    "Plantas Sembradas": "{:,.0f}",
                    "Área Ocupada (m²)": "{:,.1f} m²",
                    "% del Cultivo": "{:,.1f}%"
                },
                max_height="400px"
            )
        else:
            st.info("No hay datos de siembras registradas en el plano actual.")


# Mantener función anterior como alias para compatibilidad
def render_fiori_ovp_cards(engine, db, key_suffix: str = "ovp"):
    pass


# Funciones de compatibilidad sin renderizado adicional
def render_fiori_launchpad_home(*args, **kwargs):
    pass

def render_fiori_worklist_alertas(*args, **kwargs):
    pass

def render_fiori_visual_filter_bar(*args, **kwargs) -> dict:
    return {"flores": [], "tramo": "Todas las Etapas", "alp_mode": "📊 Híbrida"}

def render_fiori_ibp_planning_grid(*args, **kwargs):
    pass

def render_fiori_supply_chain_canvas(*args, **kwargs):
    pass

def render_fiori_footer_toolbar(*args, **kwargs):
    return False, False, False
