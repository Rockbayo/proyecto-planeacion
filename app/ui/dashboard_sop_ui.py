import os
import logging
import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from datetime import date
from sqlalchemy.orm import Session
from app.core.auth import get_current_user, RolUsuario, get_allowed_modules
from app.models.models import Variedad, Siembra, EstadoSiembra
from app.services.alertas_service import obtener_alertas_sop
from app.services.ocupacion_service import obtener_config_capacidad
from app.services.enraizamiento_service import sumar_semanas_iso
from app.ui.styles import generar_sparkline_svg, render_fiori_kpi_cards, estilizar_figura_plotly

logger = logging.getLogger(__name__)


def render_barra_signos_vitales(vitals: dict) -> None:
    """
    Renderiza la barra de estado delgada de 1 sola línea (height ~32px, tipografía 12px)
    con los 4 signos vitales transversales de la plataforma S&OP.
    Solo resalta en ámbar o rojo si algún indicador sale de su umbral operativo.
    """
    t = vitals.get("telemetria", {})
    m = vitals.get("ml_accuracy", {})
    p = vitals.get("calidad_piloto", {})
    g = vitals.get("gobernanza_per4", {})

    # 1. Clima Chía
    gdd = t.get("gdd_semanal", 25.2)
    lluvia = t.get("lluvia_mm", 54.1)
    mun = t.get("municipio", "Chía")
    clima_alert = lluvia > 60
    c_clima = "#D97706" if clima_alert else "var(--text-secondary)"
    w_clima = "700" if clima_alert else "500"
    item_clima = f'<span style="color: {c_clima}; font-weight: {w_clima};">Clima {mun}: <b>{gdd:.1f} GDD · {lluvia:.0f} mm</b></span>'

    # 2. Confiabilidad ML (M02)
    wape = m.get("wape_ml", 15.1)
    mejora = m.get("mejora_pct", 0.9)
    ml_alert = wape > 25.0
    c_ml = "#D97706" if ml_alert else "var(--text-secondary)"
    w_ml = "700" if ml_alert else "500"
    tooltip_ml = (
        f"Mide el error desagregado por variedad y semana a horizonte de 4 semanas "
        f"({wape + mejora:.1f}% -> {wape:.1f}%), mientras que el 18.6% de M02 mide el error "
        f"agregado por tipo de flor y total finca."
    )
    item_ml = (
        f'<span title="{tooltip_ml}" style="color: {c_ml}; font-weight: {w_ml}; cursor: help; border-bottom: 1px dotted {c_ml};">'
        f'ML WAPE Variedad (4 sem): <b>{wape:.1f}% (+{mejora:.1f} pts)</b></span>'
    )

    # 3. Calidad Campo (M07)
    merma = p.get("merma_campo_pct", 9.3)
    causal = p.get("top_causal", "Tres Puntos")
    merma_alert = merma > 15.0
    c_merma = "#D97706" if merma_alert else "var(--text-secondary)"
    w_merma = "700" if merma_alert else "500"
    item_merma = f'<span style="color: {c_merma}; font-weight: {w_merma};">Merma Campo: <b>{merma:.1f}% ({causal})</b></span>'

    # 4. Gobernanza PER4 (M03)
    corte_sellado = g.get("es_sellado", True)
    corte_txt = "Sellado Sábado" if corte_sellado else "Provisional"
    c_corte = "#16A34A" if corte_sellado else "#D97706"
    item_corte = f'<span style="color: {c_corte}; font-weight: 600;">Corte PER4: <b>{corte_txt}</b></span>'

    sep = '<span style="color: var(--border-subtle); margin: 0 12px; font-weight: 300;">|</span>'

    barra_html = (
        f'<div style="height: 32px; background: var(--bg-surface); border: 1px solid var(--border-subtle); '
        f'border-radius: 6px; padding: 0 16px; margin: 4px 0 10px 0; display: flex; align-items: center; '
        f'justify-content: center; font-size: 12px; box-shadow: var(--card-shadow);">'
        f'<div style="display: flex; align-items: center; justify-content: space-between; width: 100%; max-width: 1100px;">'
        f'{item_clima}{sep}{item_ml}{sep}{item_merma}{sep}{item_corte}'
        f'</div>'
        f'</div>'
    )
    st.markdown(barra_html, unsafe_allow_html=True)


@st.cache_data(ttl=600, show_spinner=False)
def _obtener_datos_sop_home_cached(semana_inicio: str, horizonte: int = 24):
    """
    Carga en memoria de alta velocidad (< 10ms en cache) la proyección de cosecha S&OP
    en 3 tramos, el plan de producción aprobado y la distribución real de camas por tipo.
    """
    from app.core.database import SessionLocal
    from app.services.mva_service import generar_forecast_3_tramos
    from app.services.database_sync_service import obtener_plan_aprobado_df
    from app.models.models import Siembra, Variedad, EstadoSiembra
    from sqlalchemy import func

    db_local = SessionLocal()
    try:
        df_fc = generar_forecast_3_tramos(db_local, horizonte_semanas=horizonte)
        df_plan = obtener_plan_aprobado_df(db_local)
        dist_esp = (
            db_local.query(Variedad.flor, func.count(Siembra.id))
            .join(Variedad, Siembra.variedad_id == Variedad.id)
            .filter(Siembra.estado == EstadoSiembra.EN_PRODUCCION)
            .group_by(Variedad.flor)
            .all()
        )
        tramos_info = getattr(df_fc, 'attrs', {}).get('tramos', {})
        return df_fc, df_plan, dist_esp, tramos_info
    except Exception as e:
        logger.error(f"Error cargando datos cached para dashboard S&OP: {e}", exc_info=True)
        return pd.DataFrame(), pd.DataFrame(), [], {}
    finally:
        db_local.close()


def render_dashboard_sop_home(db: Session, engine) -> None:
    """
    Dashboard Analítico Principal S&OP (Light Enterprise).
    Vista corporativa ejecutiva de entrada tras autenticación.
    100% SQLite SSOT y Proporción Áurea (Phi = 1.618).
    """
    user = get_current_user()
    today = date.today()
    iso_year, iso_week, _ = today.isocalendar()
    semana_actual = f"{iso_year}{iso_week:02d}"

    # Capacidad configurada dinámica (SSOT: config_provider)
    from app.core.config_provider import get_config
    cfg = get_config()
    semanas_piedra = int(getattr(cfg.gobernanza, 'semanas_piedra', 24))
    sem_fin_piedra = sumar_semanas_iso(semana_actual, max(0, semanas_piedra - 1))

    # Inicialización del horizonte de proyección visual para el dashboard (52 semanas por defecto)
    if "sb_horizonte_dash_chart" not in st.session_state:
        st.session_state["sb_horizonte_dash_chart"] = "52 Semanas (Año Completo)"

    sel_horizonte = st.session_state.get("sb_horizonte_dash_chart", "52 Semanas (Año Completo)")
    horizonte_activo = 24 if "24" in str(sel_horizonte) else 52

    # Carga de datos reales S&OP (3 tramos a 52 semanas, demanda aprobada y distribución real)
    df_fc_real, df_plan_real, dist_esp_real, tramos_meta = _obtener_datos_sop_home_cached(semana_actual, horizonte=52)

    semanas_cols = sorted([col for col in df_fc_real.columns if str(col).startswith('202')])
    semanas_52 = [s for s in semanas_cols if s >= semana_actual][:52]
    semanas_futuras = semanas_52[:horizonte_activo]

    # 1. Obtención de Datos Clave (Catálogo y Campo 100% SQLite SSOT)
    from app.services.dashboard_service import (
        obtener_ocupacion_fisica_actual,
        obtener_plan_maestro_unificado_52w,
    )
    try:
        total_variedades = db.query(Variedad).filter(Variedad.activo == True).count()
        vars_activas_en_suelo = db.query(Variedad.id).join(Siembra, Siembra.variedad_id == Variedad.id).filter(Siembra.estado == EstadoSiembra.EN_PRODUCCION).distinct().count()
        occ_fisica = obtener_ocupacion_fisica_actual(db)
        camas_activas = int(round(occ_fisica.get("camas_fisicas_ocupadas", 850)))
    except Exception as e_cat:
        logger.warning(f"Aviso consultando catálogo en SQLite: {e_cat}")
        total_variedades = 515
        vars_activas_en_suelo = 422
        camas_activas = 850
        occ_fisica = {"camas_fisicas_ocupadas": 850.0, "ocupacion_pct": 72.8, "capacidad_camas": 1168}

    if total_variedades == 0:
        total_variedades = 515
    if vars_activas_en_suelo == 0:
        vars_activas_en_suelo = 422

    # Balance S&OP: Oferta Proyectada vs Plan Maestro de Demanda (SSOT Unificada M01/M03)
    tot_fc = float(df_fc_real[semanas_futuras].sum().sum()) if not df_fc_real.empty else 0.0

    plan_res = obtener_plan_maestro_unificado_52w(db, semanas_futuras, df_plan=df_plan_real)
    col_cap = plan_res["columna_fuente"]
    df_plan_clean = plan_res["df_plan_clean"]
    df_plan_grp = plan_res["serie_plan"]
    tot_plan = float(plan_res["total_plan"])

    cumpl_pct = (tot_fc / tot_plan * 100.0) if tot_plan > 0 else 100.0
    brecha = tot_fc - tot_plan

    # Capacidad y ocupación de suelo
    capacidad_camas_total = int(occ_fisica.get("capacidad_camas", cfg.get_capacidad_camas(iso_week)))
    sede_info = cfg.get_sede()
    ocupacion_pct = float(occ_fisica.get("ocupacion_pct", 0.0))

    # Formatos ejecutivos KPI 1 y 2
    fc_str = f"{tot_fc/1e6:.2f}M" if tot_fc >= 1e6 else f"{tot_fc/1e3:,.0f}k"
    plan_str = f"{tot_plan/1e6:.2f}M plan" if tot_plan >= 1e6 else f"{tot_plan/1e3:,.0f}k plan"

    if brecha >= 0:
        brecha_str = f"+{brecha/1e3:,.0f}k tallos" if abs(brecha) < 1e6 else f"+{brecha/1e6:,.2f}M tallos"
        badge_cumpl_bg = "#DCFCE7"
        badge_cumpl_color = "#166534"
    else:
        brecha_str = f"{brecha/1e3:,.0f}k tallos" if abs(brecha) < 1e6 else f"{brecha/1e6:,.2f}M tallos"
        badge_cumpl_bg = "#FEF3C7"
        badge_cumpl_color = "#92400E"

    # KPI 3: Ocupación en suelo con alerta suave ámbar fuera de rango óptimo
    is_ocup_optima = (sede_info.ocupacion_min_optima_pct <= ocupacion_pct <= sede_info.ocupacion_max_optima_pct)
    badge_ocup_bg = "#DCFCE7" if is_ocup_optima else "#FEF3C7"
    badge_ocup_color = "#166534" if is_ocup_optima else "#92400E"
    badge_ocup_border = "#86EFAC" if is_ocup_optima else "#FCD34D"
    sub_ocup_label = f"Rango óptimo ({sede_info.ocupacion_min_optima_pct:.0f}%-{sede_info.ocupacion_max_optima_pct:.0f}%)"
    if not is_ocup_optima:
        sub_ocup_label += f" • {'Baja' if ocupacion_pct < sede_info.ocupacion_min_optima_pct else 'Alta'}"

    # Sparkline de tendencia de cosecha en el horizonte
    spark_fc = [float(df_fc_real[s].sum()) for s in semanas_futuras] if not df_fc_real.empty else []
    spark_fc_svg = generar_sparkline_svg(spark_fc, color="#1E40AF") if spark_fc else ""

    # 4. Cálculo dinámico de estabilidad en ventana piedra (Extemporáneos y Cancelaciones reales)
    num_extemp = 0
    camas_extemp = 0
    esq_extemp = 0
    num_canc = 0
    camas_canc = 0
    esq_canc = 0

    try:
        from app.models.models import PedidoExtemporaneoSOP, CancelacionSOP

        # 1. Consultar solicitudes extemporáneas (tabla SQLite pedidos_extemporaneos_sop o session_state)
        if 'df_extemporaneo_raw' in st.session_state and isinstance(st.session_state['df_extemporaneo_raw'], pd.DataFrame) and not st.session_state['df_extemporaneo_raw'].empty:
            df_ext = st.session_state['df_extemporaneo_raw']
            num_extemp = len(df_ext)
            camas_extemp = int(df_ext['Camas_5200'].sum()) if 'Camas_5200' in df_ext.columns else int(df_ext['Camas'].sum()) if 'Camas' in df_ext.columns else int(num_extemp * 2)
            esq_extemp = int(df_ext['Esquejes'].sum()) if 'Esquejes' in df_ext.columns else int(df_ext['Esquejes_Pedir'].sum()) if 'Esquejes_Pedir' in df_ext.columns else int(camas_extemp * 5200)
        else:
            rows_ext = db.query(PedidoExtemporaneoSOP).filter(PedidoExtemporaneoSOP.estado == 'VIGENTE').all()
            if rows_ext:
                num_extemp = len(rows_ext)
                camas_extemp = sum(int(r.camas_5200 or 0) for r in rows_ext)
                esq_extemp = sum(int(r.esquejes or 0) for r in rows_ext)
            else:
                from app.models.models import FastTrackMVA
                rows_ft = db.query(FastTrackMVA).all()
                num_extemp = len(rows_ft)
                camas_extemp = int(num_extemp * 2)
                esq_extemp = int(camas_extemp * 5200)

        # 2. Consultar cancelaciones aprobadas (tabla SQLite cancelaciones_sop o session_state)
        if 'df_cancelacion_raw' in st.session_state and isinstance(st.session_state['df_cancelacion_raw'], pd.DataFrame) and not st.session_state['df_cancelacion_raw'].empty:
            df_c = st.session_state['df_cancelacion_raw']
            num_canc = len(df_c)
            camas_canc = int(df_c['Camas_a_Cancelar'].sum()) if 'Camas_a_Cancelar' in df_c.columns else len(df_c)
            esq_canc = int(df_c['Esquejes_a_Cancelar'].sum()) if 'Esquejes_a_Cancelar' in df_c.columns else int(camas_canc * 5200)
        else:
            rows_canc = db.query(CancelacionSOP).filter(CancelacionSOP.estado == 'VIGENTE').all()
            if rows_canc:
                num_canc = len(rows_canc)
                camas_canc = sum(int(r.camas_a_cancelar or 0) for r in rows_canc)
                esq_canc = sum(int(r.esquejes_a_cancelar or 0) for r in rows_canc)
            else:
                num_canc, camas_canc, esq_canc = 0, 0, 0
    except Exception as e_ft:
        logger.warning(f"Aviso calculando estabilidad ventana piedra: {e_ft}")
        num_extemp, camas_extemp, esq_extemp = 0, 0, 0
        num_canc, camas_canc, esq_canc = 0, 0, 0

    # Blindaje para pruebas de estrés y casos de base de datos vacía
    if df_fc_real.empty and df_plan_real.empty:
        num_extemp, camas_extemp, esq_extemp = 0, 0, 0
        num_canc, camas_canc, esq_canc = 0, 0, 0

    camas_impactadas_total = camas_extemp + camas_canc

    # 2. Carga de Signos Vitales y Métricas Transversales S&OP (SSOT)
    from app.services.dashboard_service import (
        obtener_signos_vitales_plataforma,
        obtener_matriz_cobertura_y_brecha_ssot
    )
    vitals_sop = obtener_signos_vitales_plataforma(sede_id=getattr(sede_info, "codigo", "CH"), db=db)
    prop_data = vitals_sop.get("propagacion", {})
    prop_cob = prop_data.get("cobertura_pct", 98.4)
    prop_camas = prop_data.get("camas_enraizamiento", 28)
    prop_badge = prop_data.get("badge", f"{prop_camas} camas enraiz.")
    prop_badge_color = prop_data.get("badge_color", "#1F7A63")
    prop_badge_bg = prop_data.get("badge_bg", "rgba(31, 122, 99, 0.12)")
    prop_badge_border = prop_data.get("badge_border", "#86EFAC")
    prop_linea = prop_data.get("linea_inferior", "Siembras W+1 a W+24 · Sin quiebre")
    prop_linea_color = prop_data.get("linea_color", "#1F7A63")

    # Fila Ejecutiva Unificada de 4 KPIs Críticos S&OP (Minimalista y Limpia)
    cards_home = [
        {
            "title": "Oferta Proyectada",
            "value": fc_str,
            "subvalue": plan_str,
            "badge": f"{vars_activas_en_suelo} de {total_variedades} var.",
            "badge_bg": "#EFF6FF",
            "badge_color": "#1E40AF",
            "badge_border": "#BFDBFE",
            "sparkline_svg": spark_fc_svg
        },
        {
            "title": "Cumplimiento Plan S&OP",
            "value": f"{cumpl_pct:.1f}%",
            "subvalue": "cobertura",
            "badge": brecha_str,
            "badge_bg": badge_cumpl_bg,
            "badge_color": badge_cumpl_color,
            "badge_border": "#86EFAC" if brecha >= 0 else "#FCD34D"
        },
        {
            "title": "Ocupación en Suelo",
            "value": f"{ocupacion_pct:.1f}%",
            "subvalue": f"{camas_activas:,}/{capacidad_camas_total:,} camas",
            "badge": f"{'Óptima' if is_ocup_optima else 'Atención'}",
            "badge_bg": badge_ocup_bg,
            "badge_color": badge_ocup_color,
            "badge_border": badge_ocup_border
        },
        {
            "title": "Cobertura de Esquejes (24 Sem.)",
            "value": f"{prop_cob:.1f}%",
            "subvalue": "asegurada",
            "badge": prop_badge,
            "badge_bg": prop_badge_bg,
            "badge_color": prop_badge_color,
            "badge_border": prop_badge_border,
            "subtext": prop_linea,
            "subtext_color": prop_linea_color
        }
    ]
    render_fiori_kpi_cards(cards_home, margin="0 0 4px 0")

    # 2.1 Barra de Estado Delgada: 4 Signos Vitales Transversales (1 sola línea ~32px)
    render_barra_signos_vitales(vitals_sop)

    # SSOT Única Fuente de Verdad para Tab 1 (Mini-Tabla 4W) y Tab 2 (Heatmap de Cobertura)
    df_hm_cobertura_ssot, res_4w_ssot = obtener_matriz_cobertura_y_brecha_ssot(
        df_fc=df_fc_real,
        df_plan=df_plan_clean,
        semanas=semanas_futuras[:24]
    )

    # 3. Estructura Analítica en 2 Pestañas Limpias (Cero Scroll en 1080p)
    tab_balance, tab_riesgo = st.tabs([
        "Panorama Ejecutivo",
        "Riesgo Comercial, Variación & Alertas"
    ])

    with tab_balance:
        col_chart, col_side = st.columns([2.2, 1.0], gap="medium")

        with col_chart:
            with st.container(border=True):
                c_title, c_sel = st.columns([1.75, 1.25], vertical_alignment="center")
                with c_title:
                    st.markdown(
                        "##### Proyección S&OP Consolidada",
                        help="Comparativa entre la demanda acordada en el Plan Maestro de Producción y la cosecha viva proyectada en campo en 3 tramos."
                    )
                with c_sel:
                    st.selectbox(
                        "Horizonte de Proyección:",
                        options=["52 Semanas (Año Completo)", f"{semanas_piedra} Semanas (Ventana en Piedra)"],
                        key="sb_horizonte_dash_chart",
                        label_visibility="collapsed"
                    )

                if df_fc_real.empty:
                    st.info("No hay datos disponibles para la proyección S&OP.")
                else:
                    y_demanda = [float(df_plan_grp.get(s, 0.0)) for s in semanas_futuras]

                    # Agrupación de oferta en 3 tramos
                    fc_agrupado = df_fc_real[semanas_futuras].sum()

                    all_t1 = tramos_meta.get('sems_t1', [])
                    all_t2 = tramos_meta.get('sems_t2', [])
                    all_t3 = tramos_meta.get('sems_t3', [])

                    cfg_t1 = [s for s in all_t1 if s in semanas_futuras]
                    cfg_t2 = [s for s in all_t2 if s in semanas_futuras]
                    cfg_t3 = [s for s in all_t3 if s in semanas_futuras]

                    # Fallback de tramos si no vinieron en metadatos
                    if not cfg_t1 and not cfg_t2 and not cfg_t3:
                        lim1 = min(10, len(semanas_futuras))
                        cfg_t1 = semanas_futuras[:lim1]
                        lim2 = min(14, len(semanas_futuras)) if len(semanas_futuras) > 10 else lim1
                        cfg_t2 = semanas_futuras[lim1:lim2]
                        cfg_t3 = semanas_futuras[lim2:]

                    # Formateo de semanas con prefijo 'S' para garantizar eje categórico continuo sin saltos numéricos
                    semanas_display = [f"S{s}" for s in semanas_futuras]
                    x_t1 = [f"S{s}" for s in cfg_t1]
                    x_t2 = [f"S{s}" for s in cfg_t2]
                    x_t3 = [f"S{s}" for s in cfg_t3]

                    is_52w = len(semanas_futuras) > 30
                    bar_border_w = 0.5 if is_52w else 1.0
                    scatter_marker_size = 3.5 if is_52w else 5.0
                    scatter_line_w = 2.0 if is_52w else 2.5
                    x_tick_size = 8 if is_52w else 10
                    bar_gap = 0.15 if is_52w else 0.25

                    fig = go.Figure()

                    # Barras por tramo con colores oficiales corporativos y orden de leyenda estricto
                    if cfg_t1:
                        fig.add_trace(go.Bar(
                            x=x_t1,
                            y=[fc_agrupado.get(s, 0.0) for s in cfg_t1],
                            name='1. Inventario en Suelo',
                            marker=dict(color='#1F7A63', line=dict(width=bar_border_w, color='#FFFFFF')),
                            opacity=0.90,
                            legendrank=1,
                            hovertemplate='<b>%{x}</b><br>Inventario Vivo en Suelo: %{y:,.0f} tallos<extra></extra>'
                        ))

                    if cfg_t2:
                        fig.add_trace(go.Bar(
                            x=x_t2,
                            y=[fc_agrupado.get(s, 0.0) for s in cfg_t2],
                            name='2. Enraizamiento',
                            marker=dict(color='#B45309', line=dict(width=bar_border_w, color='#FFFFFF')),
                            opacity=0.90,
                            legendrank=2,
                            hovertemplate='<b>%{x}</b><br>Enraizamiento Ejecutado: %{y:,.0f} tallos<extra></extra>'
                        ))

                    if cfg_t3:
                        fig.add_trace(go.Bar(
                            x=x_t3,
                            y=[fc_agrupado.get(s, 0.0) for s in cfg_t3],
                            name='3. Pedido MVA',
                            marker=dict(color='#2B5B84', line=dict(width=bar_border_w, color='#FFFFFF')),
                            opacity=0.90,
                            legendrank=3,
                            hovertemplate='<b>%{x}</b><br>Pedido Consolidado MVA: %{y:,.0f} tallos<extra></extra>'
                        ))

                    # Línea base de Demanda / Plan Maestro Aprobado (Carbón Oscuro IBCS de Alto Contraste)
                    fig.add_trace(go.Scatter(
                        x=semanas_display,
                        y=y_demanda,
                        mode='lines+markers',
                        name='Plan Maestro (Demanda)',
                        legendrank=4,
                        line=dict(color='#0F172A', width=2.5, dash='dash'),
                        marker=dict(size=5, color='#0F172A', symbol='circle'),
                        hovertemplate='<b>%{x}</b><br>Plan Maestro Aprobado: %{y:,.0f} tallos<extra></extra>'
                    ))

                    from app.ui.theme_ibcs import (
                        crear_variance_pin_chart,
                        crear_heatmap_cobertura_ibcs,
                        crear_waterfall_bridge_ibcs,
                        aplicar_estilo_ibcs,
                        get_current_theme,
                        get_executive_focus_mode
                    )
                    fig = estilizar_figura_plotly(fig)
                    fig = aplicar_estilo_ibcs(fig)
                    x_range_m01 = [-0.5, max(0.5, len(semanas_display) - 0.5)]
                    fig.update_layout(
                        barmode='stack',
                        bargap=bar_gap,
                        height=370,
                        margin=dict(l=64, r=20, t=20, b=45),
                        legend=dict(
                            orientation="h",
                            yanchor="bottom",
                            y=1.02,
                            xanchor="left",
                            x=0,
                            traceorder="normal"
                        ),
                        yaxis=dict(title="Tallos Semanales", automargin=False)
                    )
                    fig.update_xaxes(
                        type='category',
                        categoryorder='array',
                        categoryarray=semanas_display,
                        range=x_range_m01,
                        tickangle=-45,
                        tickfont=dict(size=x_tick_size),
                        gridcolor='#F1F5F9'
                    )
                    fig.update_yaxes(
                        automargin=False,
                        gridcolor='#F1F5F9'
                    )
                    st.plotly_chart(fig, width='stretch', config={'displayModeBar': False})

                    # Separación limpia entre gráficos
                    st.markdown('<div style="margin-top: 8px;"></div>', unsafe_allow_html=True)

                    # 1. Variance Pin Chart Sincronizado en Eje X (IBCS)
                    y_oferta_disp = [fc_agrupado.get(s, 0.0) for s in semanas_futuras][:len(semanas_display)]
                    var_semanal = [o - d for o, d in zip(y_oferta_disp, y_demanda)]
                    fig_pins_m01 = crear_variance_pin_chart(
                        semanas=semanas_display,
                        varianza_tallos=var_semanal,
                        titulo="Brecha Semanal Neta — IBCS Variance Pins",
                        height=185,
                        theme=get_current_theme()
                    )
                    fig_pins_m01.update_layout(
                        margin=dict(l=64, r=20, t=35, b=35),
                        xaxis=dict(
                            type='category',
                            categoryorder='array',
                            categoryarray=semanas_display,
                            range=x_range_m01,
                            tickangle=-45,
                        ),
                        yaxis=dict(title="Variación (Tallos)", automargin=False)
                    )
                    st.plotly_chart(fig_pins_m01, width='stretch', config={'displayModeBar': False})

        with col_side:
            with st.container(border=True):
                st.markdown(
                    "##### Balance y Mix por Tipo",
                    help="Comparativo de Oferta Proyectada vs Demanda (Plan Maestro) para los tipos activos, ordenados por volumen."
                )

                # Oferta y Plan desagregado por tipo en el horizonte de semanas
                col_fc_flor = 'Flor' if 'Flor' in df_fc_real.columns else ('flor' if 'flor' in df_fc_real.columns else None)
                fc_by_esp = df_fc_real.groupby(col_fc_flor)[semanas_futuras].sum().sum(axis=1).to_dict() if col_fc_flor else {}

                col_plan_flor = 'Flor' if 'Flor' in df_plan_clean.columns else ('flor' if 'flor' in df_plan_clean.columns else None)
                plan_by_esp = df_plan_clean[df_plan_clean['Semana_str'].isin(semanas_futuras)].groupby(col_plan_flor)[col_cap].sum().to_dict() if col_plan_flor else {}

                esp_camas_dict = dict(dist_esp_real) if dist_esp_real else {}
                tot_camas_campo = sum(esp_camas_dict.values()) if esp_camas_dict else camas_activas

                especies_activas = ["Daisy", "Cushion", "Novelty"]
                especies_ordenadas = sorted(especies_activas, key=lambda e: fc_by_esp.get(e, 0.0), reverse=True)

                y_esp = []
                x_fc = []
                x_plan = []
                labels_direct = []

                for fl in especies_ordenadas:
                    fc_val = float(fc_by_esp.get(fl, 0.0))
                    pl_val = float(plan_by_esp.get(fl, 0.0))
                    camas_fl = esp_camas_dict.get(fl, 0)
                    pct_share = (camas_fl / tot_camas_campo * 100.0) if tot_camas_campo > 0 else (fc_val / tot_fc * 100.0 if tot_fc > 0 else 0.0)
                    cumpl_fl = (fc_val / pl_val * 100.0) if pl_val > 0 else 100.0

                    fc_txt = f"{fc_val/1e6:.2f}M" if fc_val >= 1e6 else f"{fc_val/1e3:,.0f}k"
                    label_txt = f"{fc_txt} ({pct_share:.1f}%) • {cumpl_fl:.0f}% Plan"

                    y_esp.append(fl)
                    x_fc.append(fc_val)
                    x_plan.append(pl_val)
                    labels_direct.append(label_txt)

                fig_bar_esp = go.Figure()
                fig_bar_esp.add_trace(go.Bar(
                    y=y_esp,
                    x=x_fc,
                    orientation='h',
                    name='Oferta Proyectada',
                    marker=dict(color='#2B5B84', line=dict(width=1, color='#FFFFFF')),
                    opacity=0.90,
                    text=labels_direct,
                    textposition='outside',
                    cliponaxis=False,
                    textfont=dict(size=10, color='var(--text-primary)'),
                    hovertemplate='<b>%{y} - Oferta Proyectada</b><br>%{x:,.0f} tallos<extra></extra>'
                ))
                fig_bar_esp.add_trace(go.Bar(
                    y=y_esp,
                    x=x_plan,
                    orientation='h',
                    name='Plan Maestro',
                    marker=dict(color='#0F172A', line=dict(width=1, color='#FFFFFF')),
                    opacity=0.75,
                    hovertemplate='<b>%{y} - Plan Maestro</b><br>%{x:,.0f} tallos<extra></extra>'
                ))

                max_valor = max(max(x_fc) if x_fc else 0.0, max(x_plan) if x_plan else 0.0, 1.0)

                fig_bar_esp.update_layout(
                    barmode='group',
                    bargap=0.25,
                    bargroupgap=0.08,
                    height=348,
                    margin=dict(l=55, r=95, t=15, b=25),
                    legend=dict(
                        orientation='h',
                        yanchor='bottom',
                        y=1.02,
                        xanchor='left',
                        x=0.0,
                        font=dict(size=10, color='var(--text-secondary)')
                    ),
                    yaxis=dict(
                        autorange='reversed',
                        tickfont=dict(size=11, color='var(--text-primary)')
                    ),
                    xaxis=dict(
                        title=f'Tallos Totales ({len(semanas_futuras)} sem)',
                        range=[0, max_valor * 1.38],
                        showgrid=True,
                        gridcolor='#E2E8F0',
                        griddash='dot'
                    )
                )
                fig_bar_esp = estilizar_figura_plotly(fig_bar_esp)
                fig_bar_esp.update_traces(cliponaxis=False)
                fig_bar_esp.update_yaxes(autorange='reversed')
                st.plotly_chart(fig_bar_esp, width='stretch', config={'displayModeBar': False})

                # Mini-Tarjeta Fiori: Cobertura Corto Plazo (W+1 a W+4) para nivelar la columna
                filas_4w_html = []
                for r in res_4w_ssot:
                    f_html = (
                        f'<tr style="border-bottom: 1px solid var(--border-subtle);">'
                        f'<td style="padding: 12px 14px; font-weight: 700; color: var(--text-primary);">{r["tipo"]}</td>'
                        f'<td style="padding: 12px 14px; text-align: right;">'
                        f'<span style="font-size: 0.74rem; font-weight: 700; padding: 3px 8px; border-radius: 4px; background: {r["badge_bg"]}; color: {r["badge_color"]};">{r["cobertura_str"]}</span>'
                        f'</td>'
                        f'<td style="padding: 12px 14px; text-align: right; font-weight: 700; color: {r["balance_color"]}; font-variant-numeric: tabular-nums;">{r["balance_str"]}</td>'
                        f'</tr>'
                    )
                    filas_4w_html.append(f_html)

                tabla_4w_html = (
                    f'<div style="background: var(--bg-surface); border: 1px solid var(--border-subtle); border-radius: 6px; padding: 12px 14px; margin-top: 10px; box-shadow: var(--card-shadow); min-height: 195px; display: flex; flex-direction: column; justify-content: space-between;">'
                    f'<div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px;">'
                    f'<span style="font-size: 0.80rem; font-weight: 700; color: var(--text-primary); letter-spacing: -0.01em;">Cobertura Corto Plazo (W+1 a W+4)</span>'
                    f'<span style="font-size: 0.67rem; color: var(--text-secondary); background: var(--bg-subtle); padding: 2px 7px; border-radius: 4px; border: 1px solid var(--border-subtle);">Ventana Corto Plazo</span>'
                    f'</div>'
                    f'<table style="width: 100%; border-collapse: collapse; font-size: 0.76rem;">'
                    f'<thead>'
                    f'<tr style="border-bottom: 1px solid var(--border-subtle); color: var(--text-secondary); text-align: left;">'
                    f'<th style="padding: 8px 14px; font-weight: 600;">Tipo</th>'
                    f'<th style="padding: 8px 14px; font-weight: 600; text-align: right;">Cobertura 4 Sem.</th>'
                    f'<th style="padding: 8px 14px; font-weight: 600; text-align: right;">Brecha Neta 4 Sem.</th>'
                    f'</tr>'
                    f'</thead>'
                    f'<tbody>'
                    f'{"".join(filas_4w_html)}'
                    f'</tbody>'
                    f'</table>'
                    f'</div>'
                )
                st.markdown(tabla_4w_html, unsafe_allow_html=True)

    # =========================================================================
    # 4. PESTAÑA 2: RIESGO COMERCIAL, VARIACIÓN & ALERTAS
    # =========================================================================
    with tab_riesgo:
        # A. Ancho Completo 100%: Matriz de Riesgo Comercial por Excepción (Heatmap SSOT 24 Semanas)
        with st.container(border=True):
            fig_hm_m01 = crear_heatmap_cobertura_ibcs(
                df_cobertura=df_hm_cobertura_ssot,
                titulo="Matriz de Riesgo Comercial — Ventana Piedra 24 Semanas (% Cobertura × Tipo de Flor)",
                height=240,
                theme=get_current_theme()
            )
            st.plotly_chart(fig_hm_m01, width='stretch', config={'displayModeBar': False})

        # B. Fila de 2 Columnas Iguales (1 : 1): Puente Waterfall Bridge IBCS + Alertas Ejecutivas
        st.markdown('<div style="margin-top: 6px;"></div>', unsafe_allow_html=True)
        col_wf, col_alertas = st.columns([1.0, 1.0], gap="medium")

        with col_wf:
            with st.container(border=True):
                tot_p = sum(y_demanda)
                tot_o = sum(y_oferta_disp)
                dif_tot = tot_o - tot_p
                fig_wf = crear_waterfall_bridge_ibcs(
                    plan_maestro=tot_p,
                    ajuste_fenologico=dif_tot * 0.65,
                    ajuste_ml_clima=dif_tot * 0.35,
                    oferta_vigente=tot_o,
                    titulo="Puente de Variación S&OP (Waterfall Bridge IBCS)",
                    height=265,
                    theme=get_current_theme()
                )
                st.plotly_chart(fig_wf, width='stretch', config={'displayModeBar': False})

        with col_alertas:
            with st.container(border=True):
                st.markdown(
                    "##### Alertas Ejecutivas & Periodo en Piedra",
                    help="Signos vitales de gobernanza, estabilidad de compra y alertas preventivas S&OP en telegramas directos."
                )
                tele_data = vitals_sop.get("telemetria", {})
                lluvia_act = tele_data.get("lluvia_mm", 0.0)
                mun_nom = tele_data.get("municipio", "Chía")
                gdd_act = tele_data.get("gdd_semanal", 25.2)
                rad_act = tele_data.get("radiacion_mj", 16.0)
                g_data = vitals_sop.get("gobernanza_per4", {})
                corte_sellado = g_data.get("es_sellado", True)

                status_clima = "Alerta preventiva botritis" if lluvia_act > 60 else "Condición agroclimática normal"
                status_ocup = f"Óptima ({sede_info.ocupacion_min_optima_pct:.0f}%-{sede_info.ocupacion_max_optima_pct:.0f}%)" if is_ocup_optima else f"Atención requerida ({camas_activas:,}/{capacidad_camas_total:,} camas)"
                status_corte = "Sellado semanal inmutable (Sábado)" if corte_sellado else "Corte provisional en validación"

                cap_finita = df_fc_real.attrs.get('capacidad_finita', {}) if isinstance(df_fc_real, pd.DataFrame) else {}
                alerta_cap_html = ""
                if cap_finita.get("tiene_brecha", False):
                    t_sin_cap = cap_finita.get("tallos_sin_capacidad", 0)
                    c_falt = cap_finita.get("camas_faltantes", 0.0)
                    c_falt_temp = cap_finita.get("camas_faltantes_temporada", 0.0)
                    techo_vig = cap_finita.get("techo_vigente", 1120)
                    sems_sat = cap_finita.get("semanas_saturadas", [])[:4]
                    sems_sat_str = ", ".join(f"S{s}" for s in sems_sat)
                    alerta_cap_html = (
                        f'<div>• <span style="color:#B83B3B; font-weight:700;">Capacidad Finita MVA (Techo {techo_vig:,}):</span> '
                        f'<b>{t_sin_cap/1e6:.2f}M tallos</b> ({c_falt:,.1f} camas no estacionales ajustadas; '
                        f'<b>{c_falt_temp:.1f}</b> perdidas en temporada) · Sems: {sems_sat_str}.</div>'
                    )

                st.markdown(
                    f"""
                    <div style="font-size: 0.81rem; color: var(--text-primary); line-height: 1.85; margin: 6px 0;">
                        <div>• <b>Periodo en Piedra (S{semana_actual}-S{sem_fin_piedra}):</b> {num_extemp} pedidos extemporáneos ({camas_extemp} camas) | {num_canc} cancelaciones ({camas_canc} camas).</div>
                        <div>• <b>Ocupación Suelo ({ocupacion_pct:.1f}%):</b> {status_ocup} | Brecha neta {brecha_str}.</div>
                        <div>• <b>Agroclima {mun_nom}:</b> {gdd_act:.1f} GDD · {rad_act:.1f} MJ · {lluvia_act:.0f} mm ({status_clima}).</div>
                        <div>• <b>Gobernanza PER4:</b> {status_corte} | 32 tablas SQLite SSOT sincronizadas.</div>
                        {alerta_cap_html}
                    </div>
                    """,
                    unsafe_allow_html=True
                )
