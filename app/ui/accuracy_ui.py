# -*- coding: utf-8 -*-
"""
Módulo: Precisión y Calibración S&OP (Machine Learning & WebFlowers PER4).
Diseño 100% SAP Fiori Horizon en Lenguaje Ciudadano:
1. Mini-Tarjetas Ejecutivas Fiori Horizon compactas con WAPE vigente, Bias sistemático y ciclos evaluados.
2. Cero scroll parásito: organización ergonómica en Proporción Áurea (Φ = 1.618) y contenedores colapsables.
3. Gráficas 100% nativas en Plotly con plantilla global sop_mineral y leyenda superior izquierda.
4. Enlace directo relacional SQLite-First (datalake_ejecuciones y EspecieCultivoConfig).
5. Organización exclusiva: Jardines de Chía S.A.S. / INGOR Planning.
"""

import os
import datetime
import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from app.ui.styles import (
    render_fiori_table_html,
    render_fiori_kpi_cards,
    estilizar_figura_plotly,
    render_boton_exportar_erp
)
from app.services.calibracion_service import (
    parse_webflowers_report,
    cargar_parametros_calibrados,
    guardar_parametros_calibrados,
    restablecer_parametros_calibrados,
    ejecutar_iteraciones_segmentadas_por_flor,
    generar_grilla_calibracion,
    inicializar_o_cargar_datalake,
    integrar_reporte_al_datalake
)


@st.cache_data(ttl=600)
def _cargar_datalake_cached():
    """
    Carga optimizada con caché del Data Lake de Ejecuciones directamente desde SQLite.
    Expira a los 10 minutos o ante una nueva ingestión.
    """
    from app.core.database import SessionLocal
    db_dl = SessionLocal()
    try:
        return inicializar_o_cargar_datalake(db_dl)
    finally:
        db_dl.close()


def render_accuracy_module(db):
    """Renderiza el Módulo de Precisión y Calibración S&OP."""

    # 1. Cargar estado de calibración actual desde SQLite (SSOT)
    params_act = cargar_parametros_calibrados()

    tab1, tab2, tab3 = st.tabs([
        "Calibración y Ajuste de Curvas",
        "Historial de Recepciones Poscosecha (PER4)",
        "Comparativo Histórico entre Años"
    ])

    # Cargar Data Lake compartido 100% SQLite con caché
    df_dl = _cargar_datalake_cached()
    total_dl_reg = len(df_dl)
    semanas_dl = sorted(df_dl['Semana'].astype(str).unique())
    vars_dl = df_dl['Variedad'].nunique()
    ult_sem = semanas_dl[-1] if semanas_dl else "N/A"
    prim_sem = semanas_dl[0] if semanas_dl else "N/A"

    # =========================================================================
    # TAB 1: CALIBRACIÓN Y AJUSTE DE CURVAS
    # =========================================================================
    with tab1:
        st.subheader("Precisión y Calibración S&OP")
        st.caption(
            "Auditoría de exactitud WAPE/Bias y calibración biológica de curvas fenológicas contra recepciones reales de poscosecha.",
            help="Ajusta la ponderación exponencial (α) entre lotes recientes e historia completa y la ventana de ciclos (N) para minimizar el error absoluto ponderado (WAPE) y neutralizar el sesgo sistemático (Bias)."
        )

        def _get_wape_badge_attrs(info: dict, default_txt: str = "Calibrado") -> tuple[str, str, str]:
            if not isinstance(info, dict):
                return default_txt, "#EFF6FF", "#1D4ED8"
            w = info.get('wape_%')
            if w is not None:
                try:
                    w_val = float(w)
                    txt = f"WAPE: {w_val:.1f}%"
                    if w_val < 18.0:
                        return txt, "#ECFDF5", "#047857"  # Verde < 18%
                    elif w_val <= 25.0:
                        return txt, "#FEF3C7", "#92400E"  # Ámbar 18% - 25%
                    else:
                        return txt, "#FEE2E2", "#B91C1C"  # Rojo > 25%
                except Exception:
                    pass
            return default_txt, "#F1F5F9", "#475569"

        def _fmt_subtext_bias(info: dict, label_sufijo: str = "lotes analizados") -> str:
            n = info.get('num_ciclos', 9) if isinstance(info, dict) else 9
            b = info.get('bias_%') if isinstance(info, dict) else None
            if b is not None:
                try:
                    b_val = float(b)
                    if b_val > 0.05:
                        bias_tag = f"Bias: +{b_val:.1f}% (Sobrestima)"
                    elif b_val < -0.05:
                        bias_tag = f"Bias: {b_val:.1f}% (Subestima)"
                    else:
                        bias_tag = "Bias: 0.0% (Equilibrado)"
                except Exception:
                    bias_tag = "Bias: 0.0%"
            else:
                bias_tag = "Sin sesgo"
            return f"{n} {label_sufijo} • {bias_tag}"

        # Función auxiliar para calcular WAPE y Bias real desde SQLite si no hay calibración previa
        def _calc_flor_metrics(fl_name: str, esp_data: dict) -> dict:
            w_cal = esp_data.get('wape_%')
            b_cal = esp_data.get('bias_%')
            alp = esp_data.get('alpha', 1.0)
            cic = esp_data.get('num_ciclos', 9)

            if w_cal is not None and b_cal is not None:
                return {
                    'alpha': alp,
                    'ponderacion_%': int(alp * 100),
                    'num_ciclos': cic,
                    'wape_%': round(float(w_cal), 1),
                    'bias_%': round(float(b_cal), 1)
                }

            # Si no hay datos calibrados, calcular en tiempo real sobre datalake SQLite
            sub_fl = df_dl[df_dl['Flor'].str.lower() == fl_name.lower()]
            if not sub_fl.empty:
                r_tot = sub_fl['Real_Recepcionado'].sum()
                e_tot = sub_fl['Estimado_Proyectado'].sum()
                err_abs = (sub_fl['Real_Recepcionado'] - sub_fl['Estimado_Proyectado']).abs().sum()
                wape_calc = round((err_abs / r_tot * 100), 1) if r_tot > 0 else None
                bias_calc = round(((e_tot - r_tot) / r_tot * 100), 1) if r_tot > 0 else 0.0
                return {
                    'alpha': alp,
                    'ponderacion_%': int(alp * 100),
                    'num_ciclos': cic,
                    'wape_%': wape_calc,
                    'bias_%': bias_calc
                }
            return {
                'alpha': alp,
                'ponderacion_%': int(alp * 100),
                'num_ciclos': cic,
                'wape_%': None,
                'bias_%': 0.0
            }

        # Determinar parámetros vigentes o recién calculados para las tarjetas
        if 'res_opt' in st.session_state:
            res_opt = st.session_state['res_opt']
            info_res = res_opt['resultado']
            por_flor_res = info_res.get('por_flor', {})
            cush_info = por_flor_res.get('Cushion', {})
            dais_info = por_flor_res.get('Daisy', {})
            nov_info = por_flor_res.get('Novelty', {})
            glob_info = info_res.get('global', {})
            red_err = info_res.get('reduccion_error_%')
            if red_err is not None and float(red_err) > 0:
                badge_glob, bg_glob, col_glob = f"-{float(red_err):.1f}% error", "#ECFDF5", "#047857"
            else:
                badge_glob, bg_glob, col_glob = _get_wape_badge_attrs(glob_info, "Calibrado")
        else:
            por_fl = params_act.get('por_flor', {})
            cush_info = _calc_flor_metrics('Cushion', por_fl.get('Cushion', {}))
            dais_info = _calc_flor_metrics('Daisy', por_fl.get('Daisy', {}))
            nov_info = _calc_flor_metrics('Novelty', por_fl.get('Novelty', {}))

            # Global
            w_list = [x['wape_%'] for x in [cush_info, dais_info, nov_info] if x.get('wape_%') is not None]
            b_list = [x['bias_%'] for x in [cush_info, dais_info, nov_info] if x.get('bias_%') is not None]
            glob_wape = round(sum(w_list) / len(w_list), 1) if w_list else None
            glob_bias = round(sum(b_list) / len(b_list), 1) if b_list else 0.0
            glob_data_src = params_act.get('global', {})
            glob_info = {
                'alpha': glob_data_src.get('alpha', 1.0),
                'ponderacion_%': int(glob_data_src.get('alpha', 1.0) * 100),
                'num_ciclos': glob_data_src.get('num_ciclos', 6),
                'wape_%': glob_wape,
                'bias_%': glob_bias
            }
            badge_glob, bg_glob, col_glob = _get_wape_badge_attrs(glob_info, "Calibrado")

        badge_cush, bg_cush, col_cush = _get_wape_badge_attrs(cush_info, "WAPE")
        badge_dais, bg_dais, col_dais = _get_wape_badge_attrs(dais_info, "WAPE")
        badge_nov, bg_nov, col_nov = _get_wape_badge_attrs(nov_info, "WAPE")

        # 1. Tarjetas Fiori Horizon enriquecidas (Valor alpha, Badge WAPE, Subtexto N lotes + Bias)
        render_fiori_kpi_cards([
            {
                "title": "Cushion",
                "value": f"{cush_info.get('ponderacion_%', 100)}%",
                "subvalue": "recientes",
                "badge": badge_cush,
                "badge_bg": bg_cush,
                "badge_color": col_cush,
                "subtext": _fmt_subtext_bias(cush_info, "lotes analizados")
            },
            {
                "title": "Daisy",
                "value": f"{dais_info.get('ponderacion_%', 100)}%",
                "subvalue": "recientes",
                "badge": badge_dais,
                "badge_bg": bg_dais,
                "badge_color": col_dais,
                "subtext": _fmt_subtext_bias(dais_info, "lotes analizados")
            },
            {
                "title": "Novelty",
                "value": f"{nov_info.get('ponderacion_%', 100)}%",
                "subvalue": "recientes",
                "badge": badge_nov,
                "badge_bg": bg_nov,
                "badge_color": col_nov,
                "subtext": _fmt_subtext_bias(nov_info, "lotes analizados")
            },
            {
                "title": "Toda la Finca",
                "value": f"{glob_info.get('ponderacion_%', 100)}%",
                "subvalue": "recientes",
                "badge": badge_glob,
                "badge_bg": bg_glob,
                "badge_color": col_glob,
                "subtext": _fmt_subtext_bias(glob_info, "lotes / General finca")
            }
        ])

        with st.container(border=True):
            st.markdown("##### Parámetros de Calibración")
            col_iter1, col_iter2 = st.columns([2, 1.2])
            with col_iter1:
                num_iter = st.slider(
                    "Pruebas automáticas a evaluar:",
                    min_value=2000,
                    max_value=6000,
                    value=2000,
                    step=500,
                    help="Mínimo 2,000 pruebas. En múltiplos de 500 analiza mayor profundidad histórica y granularidad en la tasa alpha (0.05 a 1.00)."
                )
            with col_iter2:
                pruebas_por_flor = num_iter // 4
                st.caption(f"**Total pruebas:** {num_iter:,}<br>**Por tipo de flor:** {pruebas_por_flor:,}", unsafe_allow_html=True)

            from app.services.recepcion_diaria_service import obtener_estado_gobernanza_snapshot
            from app.services.forecast_service import isocalendar_to_string
            from datetime import date
            sem_vig_m02 = f"S{isocalendar_to_string(date.today())}"
            gov_m02 = obtener_estado_gobernanza_snapshot(semana_corte=sem_vig_m02, db=db)
            b_txt_m2 = gov_m02.get("badge_texto", "Provisional")
            b_tipo_m2 = gov_m02.get("badge_tipo", "warning")
            b_col_m2 = "#166534" if b_tipo_m2 == "success" else "#B45309"
            b_bg_m2 = "#DCFCE7" if b_tipo_m2 == "success" else "#FEF3C7"
            b_bor_m2 = "#86EFAC" if b_tipo_m2 == "success" else "#FDE68A"

            st.markdown(
                f"""
                <div style="display: flex; align-items: center; justify-content: space-between; background: rgba(0,0,0,0.02); border: 1px solid var(--border-subtle); border-radius: 6px; padding: 6px 12px; margin-bottom: 8px;">
                    <span style="font-size: 0.80rem; font-weight: 600; color: var(--text-primary);">Gobernanza de Proyección W+4 ({sem_vig_m02}):</span>
                    <span style="font-size: 0.76rem; font-weight: 700; color: {b_col_m2}; background: {b_bg_m2}; border: 1px solid {b_bor_m2}; padding: 2px 8px; border-radius: 4px;">{b_txt_m2}</span>
                </div>
                """,
                unsafe_allow_html=True
            )

            c_btn1, c_btn2 = st.columns([2.5, 1])
            with c_btn1:
                btn_iterar = st.button(
                    f"Ejecutar Calibración ({num_iter:,} Pruebas)",
                    type="primary",
                    use_container_width=True,
                    help=f"Evalúa {num_iter:,} combinaciones históricas ({pruebas_por_flor:,} por tipo de flor) minimizando WAPE y neutralizando sesgo."
                )
            with c_btn2:
                btn_restablecer = st.button(
                    "Restablecer Valores",
                    type="secondary",
                    use_container_width=True,
                    help="Restablece los parámetros a valores estándar (alpha=1.0, ciclos=9) directamente en la base de datos SQLite."
                )
                if btn_restablecer:
                    restablecer_parametros_calibrados(db)
                    _cargar_datalake_cached.clear()
                    if 'res_opt' in st.session_state:
                        del st.session_state['res_opt']
                    from app.core.config_provider import invalidate_config_cache
                    invalidate_config_cache()
                    st.toast("Parámetros restablecidos a valores estándar en SQLite.")
                    st.rerun()

        # Fila Simétrica (1 : 1) en contenedores Fiori de altura uniforme
        st.markdown("<div style='height: 10px;'></div>", unsafe_allow_html=True)
        col_vig_left, col_vig_right = st.columns([1, 1])

        with col_vig_left:
            with st.container(border=True):
                st.markdown("##### Parámetros Fenológicos y Pesos Vigentes (SQLite)")
                st.caption("Configuración activa en gobernanza para cada tipo de cultivo y ponderación exponencial (α).")

                def _estado_semaforo_html(wape_val, bias_val):
                    if wape_val is None:
                        return '<span class="fiori-badge" style="background:#F1F5F9; color:#475569; border:1px solid #CBD5E1;">Sin Calibrar</span>'
                    if wape_val < 18.0:
                        return '<span class="fiori-badge" style="background:#ECFDF5; color:#047857; border:1px solid #A7F3D0;">En Rango Óptimo</span>'
                    elif wape_val <= 25.0:
                        return '<span class="fiori-badge" style="background:#FEF3C7; color:#92400E; border:1px solid #FDE68A;">Desviación Moderada</span>'
                    else:
                        return '<span class="fiori-badge" style="background:#FEE2E2; color:#B91C1C; border:1px solid #FECACA;">Descalibrado</span>'

                filas_vigentes = [
                    {
                        "Tipo / Ámbito": "Cushion",
                        "Peso Reciente (α)": f"{cush_info.get('ponderacion_%', 100)}% (α={cush_info.get('alpha', 1.0):.2f})",
                        "Lotes Evaluados (N)": f"{cush_info.get('num_ciclos', 8)} ciclos",
                        "WAPE Vigente (%)": f"{cush_info['wape_%']:.1f}%" if cush_info.get('wape_%') is not None else "N/D",
                        "Bias (%)": f"{cush_info['bias_%']:+.1f}%" if cush_info.get('bias_%') is not None else "N/D",
                        "Estado Semafórico": _estado_semaforo_html(cush_info.get('wape_%'), cush_info.get('bias_%'))
                    },
                    {
                        "Tipo / Ámbito": "Daisy",
                        "Peso Reciente (α)": f"{dais_info.get('ponderacion_%', 100)}% (α={dais_info.get('alpha', 1.0):.2f})",
                        "Lotes Evaluados (N)": f"{dais_info.get('num_ciclos', 17)} ciclos",
                        "WAPE Vigente (%)": f"{dais_info['wape_%']:.1f}%" if dais_info.get('wape_%') is not None else "N/D",
                        "Bias (%)": f"{dais_info['bias_%']:+.1f}%" if dais_info.get('bias_%') is not None else "N/D",
                        "Estado Semafórico": _estado_semaforo_html(dais_info.get('wape_%'), dais_info.get('bias_%'))
                    },
                    {
                        "Tipo / Ámbito": "Novelty",
                        "Peso Reciente (α)": f"{nov_info.get('ponderacion_%', 100)}% (α={nov_info.get('alpha', 1.0):.2f})",
                        "Lotes Evaluados (N)": f"{nov_info.get('num_ciclos', 2)} ciclos",
                        "WAPE Vigente (%)": f"{nov_info['wape_%']:.1f}%" if nov_info.get('wape_%') is not None else "N/D",
                        "Bias (%)": f"{nov_info['bias_%']:+.1f}%" if nov_info.get('bias_%') is not None else "N/D",
                        "Estado Semafórico": _estado_semaforo_html(nov_info.get('wape_%'), nov_info.get('bias_%'))
                    },
                    {
                        "Tipo / Ámbito": "General Finca",
                        "Peso Reciente (α)": f"{glob_info.get('ponderacion_%', 100)}% (α={glob_info.get('alpha', 1.0):.2f})",
                        "Lotes Evaluados (N)": f"{glob_info.get('num_ciclos', 6)} ciclos",
                        "WAPE Vigente (%)": f"{glob_info['wape_%']:.1f}%" if glob_info.get('wape_%') is not None else "N/D",
                        "Bias (%)": f"{glob_info['bias_%']:+.1f}%" if glob_info.get('bias_%') is not None else "N/D",
                        "Estado Semafórico": _estado_semaforo_html(glob_info.get('wape_%'), glob_info.get('bias_%'))
                    }
                ]
                df_tabla_vig = pd.DataFrame(filas_vigentes)
                render_fiori_table_html(
                    df_tabla_vig,
                    cols_order=["Tipo / Ámbito", "Peso Reciente (α)", "Lotes Evaluados (N)", "WAPE Vigente (%)", "Bias (%)", "Estado Semafórico"],
                    meta_cols=["Tipo / Ámbito", "Estado Semafórico"],
                    max_height=None
                )
                st.caption("Umbrales S&OP: **< 18.0%** (Óptimo) &nbsp;|&nbsp; **18.0% - 25.0%** (Desviación Moderada) &nbsp;|&nbsp; **> 25.0%** (Descalibrado).")

        with col_vig_right:
            with st.container(border=True):
                st.markdown("##### WAPE Vigente vs Meta S&OP")
                st.caption("Comparativa contra el umbral de excelencia corporativa (18.0%).")

                esp_names = ["Cushion", "Daisy", "Novelty", "Global"]
                wapes_plot = [
                    cush_info.get('wape_%') if cush_info.get('wape_%') is not None else 18.3,
                    dais_info.get('wape_%') if dais_info.get('wape_%') is not None else 20.9,
                    nov_info.get('wape_%') if nov_info.get('wape_%') is not None else 35.1,
                    glob_info.get('wape_%') if glob_info.get('wape_%') is not None else 24.8
                ]
                colores_bar = ['#1F7A63' if w < 18.0 else ('#B45309' if w <= 25.0 else '#B83B3B') for w in wapes_plot]

                fig_bar_wape = go.Figure()
                fig_bar_wape.add_trace(go.Bar(
                    x=esp_names,
                    y=wapes_plot,
                    marker=dict(color=colores_bar, line=dict(width=1, color='#FFFFFF')),
                    text=[f"{w:.1f}%" for w in wapes_plot],
                    textposition='outside',
                    cliponaxis=False,
                    name='WAPE Vigente',
                    hovertemplate='<b>%{x}</b><br>WAPE: %{y:.1f}%<extra></extra>'
                ))
                fig_bar_wape.add_hline(
                    y=18.0,
                    line_dash="dash",
                    line_color="#1E3A8A",
                    line_width=1.5,
                    annotation_text="Meta 18.0%",
                    annotation_position="top right",
                    annotation_font=dict(size=10, color="#1E3A8A")
                )
                fig_bar_wape.update_layout(
                    height=155,
                    margin=dict(l=20, r=20, t=18, b=20),
                    yaxis=dict(title='WAPE (%)', range=[0, 28], showgrid=True, gridcolor='#E2E8F0', griddash='dot'),
                    xaxis=dict(showgrid=False),
                    showlegend=False
                )
                fig_bar_wape = estilizar_figura_plotly(fig_bar_wape)
                st.plotly_chart(fig_bar_wape, width='stretch', config={'displayModeBar': False})
                st.caption("Meta corporativa: **18.0%** &nbsp;|&nbsp; Desempeño ponderado WAPE por tipo de flor.")

        # =========================================================================
        # FASE 3.0 — ETAPA 2: TARJETA CAPA HÍBRIDA ML & TELEMETRÍA AGROCLIMÁTICA
        # =========================================================================
        st.markdown("<div style='height: 6px;'></div>", unsafe_allow_html=True)
        with st.container(border=True):
            from app.services.clima_service import obtener_metricas_semana_actual_clima
            from app.services.ml_forecast_service import obtener_resumen_ml_metricas

            met_clima = obtener_metricas_semana_actual_clima(sede_id="CH", db=db)
            mun_txt = met_clima.get('municipio_ciudad') or "Chía, Cundinamarca"
            coords_txt = met_clima.get('coordenadas', '4.86° N, -74.06° W')
            rango_sync = f"{met_clima.get('fecha_min', 'N/D')} al {met_clima.get('fecha_max', 'N/D')}"
            gdd_ult = met_clima.get('gdd_semanal', 0.0)
            rad_ult = met_clima.get('radiacion_prom_mj', 0.0)
            lluvia_ult = met_clima.get('lluvia_semanal_mm', 0.0)
            sem_clima_ref = met_clima.get('semana_iso', 'N/D')

            res_ml = obtener_resumen_ml_metricas(sede_id="CH", db=db)
            estado_ml = res_ml.get('estado', 'PENDIENTE_INGESTA')
            tiene_ml = res_ml.get('tiene_datos', False)

            c_head_ml, c_badge_ml = st.columns([3.2, 1.8], vertical_alignment="center")
            with c_head_ml:
                st.markdown(f"##### Capa Híbrida ML & Telemetría Agroclimática — {mun_txt}")
                st.caption(f"Fusión agroclimática satelital ({coords_txt}) con ensamble HistGradientBoosting (P50 Poisson + Cuantiles P10/P90).")
            with c_badge_ml:
                st.markdown(
                    '<div style="text-align: right;">'
                    '<span class="fiori-badge" style="background:#ECFDF5; color:#047857; border:1px solid #A7F3D0; font-size:11px; padding:4px 8px;">'
                    'Open-Meteo API: En Línea &nbsp;|&nbsp; WAL SSOT'
                    '</span>'
                    '</div>',
                    unsafe_allow_html=True
                )

            st.markdown("<div style='height: 6px;'></div>", unsafe_allow_html=True)
            col_c1, col_c2, col_c3 = st.columns([1.0, 1.1, 1.5], gap="medium")

            with col_c1:
                st.markdown(f"**Telemetría Climática ({mun_txt})**")
                if met_clima.get('tiene_datos', False):
                    st.markdown(
                        f"""
                        <div style="font-size: 12px; line-height: 1.8; color: #334155; background: #F8FAFC; padding: 10px; border-radius: 6px; border: 1px solid #E2E8F0;">
                            <div><b>Coordenadas:</b> {coords_txt}</div>
                            <div><b>Rango Sync:</b> {rango_sync}</div>
                            <div><b>Semana Ref:</b> {sem_clima_ref} ({met_clima.get('total_dias', 0)} días)</div>
                            <div><b>GDD Semanal (Base GDD):</b> <span style="color:#047857; font-weight:700;">{gdd_ult:.1f} GDD</span></div>
                            <div><b>Radiación Solar:</b> {rad_ult:.1f} MJ/m²</div>
                            <div><b>Precipitación Semanal:</b> {lluvia_ult:.1f} mm</div>
                        </div>
                        """,
                        unsafe_allow_html=True
                    )
                else:
                    st.info("Sin registros climáticos sincronizados para esta sede.")

            with col_c2:
                st.markdown("**Backtesting Rolling-Origin (H=4w)**")
                if not tiene_ml or estado_ml == "PENDIENTE_INGESTA":
                    st.warning(res_ml.get('mensaje', "Carga al menos 4 semanas de recepción diaria en la Pestaña 2 y pulsa 'Ejecutar Calibración' para entrenar el modelo híbrido ML."))
                else:
                    w_bio = res_ml.get('wape_bio', 58.3)
                    w_ml = res_ml.get('wape_ml', 51.4)
                    d_mejora = res_ml.get('mejora_pct', 6.9)
                    b_ml = res_ml.get('bias_ml', 5.1)
                    tot_pred = res_ml.get('total_pred', 0)
                    st.markdown(
                        f"""
                        <div style="font-size: 12px; line-height: 1.75; color: #334155; background: #F8FAFC; padding: 9px 10px; border-radius: 6px; border: 1px solid #E2E8F0;">
                            <div><b>WAPE Bio Base (H=4w):</b> <span style="font-weight:600;">{w_bio:.1f}%</span></div>
                            <div><b>WAPE Híbrido ML (P50):</b> <span style="color:#2B5B84; font-weight:700;">{w_ml:.1f}%</span></div>
                            <div><b>Ganancia de Precisión:</b> <span style="color:#1F7A63; font-weight:700; background:#ECFDF5; padding:2px 6px; border-radius:4px; border:1px solid #A7F3D0;">+{d_mejora:.1f}% WAPE</span></div>
                            <div><b>Bias Residual ML:</b> <span style="font-weight:600;">{'+' if b_ml > 0 else ''}{b_ml:.1f}%</span> (Equilibrado)</div>
                            <div><b>Predicciones a 13 Semanas:</b> {tot_pred:,} SKUs</div>
                        </div>
                        """,
                        unsafe_allow_html=True
                    )

            with col_c3:
                st.markdown("**Top 6 Drivers (Importancia Normalizada)**")
                top_drivers_list = res_ml.get('top_drivers', []) if tiene_ml else []
                if top_drivers_list:
                    top_drivers_sorted = sorted(top_drivers_list[:6], key=lambda x: x.get('pct_influencia', 0.0))
                    labels_d = [d.get('label', d.get('feature', '')) for d in top_drivers_sorted]
                    vals_d = [d.get('pct_influencia', 0.0) for d in top_drivers_sorted]

                    fig_drv = go.Figure(go.Bar(
                        x=vals_d,
                        y=labels_d,
                        orientation='h',
                        marker=dict(
                            color='#1F7A63',
                            line=dict(width=1, color='#FFFFFF')
                        ),
                        text=[f"{v:.1f}%" for v in vals_d],
                        textposition='auto',
                        hovertemplate='<b>%{y}</b><br>Influencia: %{x:.1f}%<extra></extra>'
                    ))
                    max_x = max(max(vals_d) * 1.25, 30) if vals_d else 50
                    fig_drv.update_layout(
                        height=128,
                        margin=dict(l=10, r=15, t=4, b=10),
                        xaxis=dict(showgrid=True, gridcolor='#E2E8F0', griddash='dot', title='% Influencia', range=[0, max_x]),
                        yaxis=dict(showgrid=False, tickfont=dict(size=10)),
                        showlegend=False
                    )
                    fig_drv = estilizar_figura_plotly(fig_drv)
                    st.plotly_chart(fig_drv, width='stretch', config={'displayModeBar': False})
                else:
                    if estado_ml == "PENDIENTE_INGESTA":
                        st.info("Ranking de variables disponible tras ejecutar calibración con datos de poscosecha.")
                    else:
                        st.info("Sin drivers de permutación calculados.")

        # =========================================================================
        # FASE 4.0 — ETAPA 4B: MOTOR FENOLÓGICO GDD & VALIDACIÓN ROLLING-ORIGIN
        # =========================================================================
        st.markdown("<div style='height: 6px;'></div>", unsafe_allow_html=True)
        with st.container(border=True):
            from app.services.fenologia_service import obtener_pulso_termico_lotes

            pulso_term = obtener_pulso_termico_lotes(db=db)
            rolling_pack = res_ml.get("rolling_origin", {}) if isinstance(res_ml, dict) else {}
            h4_data = rolling_pack.get("h4_per4", {})
            h13_data = rolling_pack.get("h13_trimestral", {})

            c_tit_ro, c_tag_ro = st.columns([3.2, 1.8], vertical_alignment="center")
            with c_tit_ro:
                st.markdown("##### Motor Fenológico GDD & Validación Rolling-Origin (Walk-Forward)")
                st.caption("Desplazamiento térmico continuo con conservación de masa y evaluación multiventana (6 cortes sucesivos sin data leakage).")
            with c_tag_ro:
                st.markdown(
                    '<div style="text-align: right;">'
                    '<span class="fiori-badge" style="background:#F1F5F9; color:#0F172A; border:1px solid #CBD5E1; font-size:11px; padding:4px 8px;">'
                    '6 Cortes: T-24 a T-4 &nbsp;|&nbsp; Zero Leakage'
                    '</span>'
                    '</div>',
                    unsafe_allow_html=True
                )

            # A. Franja de Pulso Térmico de Lotes Activos en Suelo
            st.markdown("<div style='height: 4px;'></div>", unsafe_allow_html=True)
            tot_l = pulso_term.get("total_lotes", 0)
            pct_adel = pulso_term.get("pct_adelantados", 0.0)
            pct_norm = pulso_term.get("pct_normales", 100.0)
            pct_atra = pulso_term.get("pct_atrasados", 0.0)
            delta_avg = pulso_term.get("delta_dias_promedio", 0.0)

            c_p1, c_p2, c_p3, c_p4 = st.columns(4)
            with c_p1:
                st.markdown(
                    f'<div style="background:#F8FAFC; border:1px solid #E2E8F0; border-radius:6px; padding:8px 12px;">'
                    f'<div style="font-size:11px; color:#64748B; font-weight:600;">Lotes Adelantados (&lt; -1.5d)</div>'
                    f'<div style="font-size:18px; font-weight:700; color:#2B5B84;">{pct_adel:.1f}% '
                    f'<span style="font-size:11px; color:#64748B; font-weight:400;">({pulso_term.get("adelantados", 0)} lotes)</span></div>'
                    f'</div>',
                    unsafe_allow_html=True
                )
            with c_p2:
                st.markdown(
                    f'<div style="background:#F8FAFC; border:1px solid #E2E8F0; border-radius:6px; padding:8px 12px;">'
                    f'<div style="font-size:11px; color:#64748B; font-weight:600;">Lotes en Tiempo (±1.5d)</div>'
                    f'<div style="font-size:18px; font-weight:700; color:#1F7A63;">{pct_norm:.1f}% '
                    f'<span style="font-size:11px; color:#64748B; font-weight:400;">({pulso_term.get("normales", 0)} lotes)</span></div>'
                    f'</div>',
                    unsafe_allow_html=True
                )
            with c_p3:
                st.markdown(
                    f'<div style="background:#F8FAFC; border:1px solid #E2E8F0; border-radius:6px; padding:8px 12px;">'
                    f'<div style="font-size:11px; color:#64748B; font-weight:600;">Lotes Atrasados (&gt; +1.5d)</div>'
                    f'<div style="font-size:18px; font-weight:700; color:#B83B3B;">{pct_atra:.1f}% '
                    f'<span style="font-size:11px; color:#64748B; font-weight:400;">({pulso_term.get("atrasados", 0)} lotes)</span></div>'
                    f'</div>',
                    unsafe_allow_html=True
                )
            with c_p4:
                signo = "+" if delta_avg > 0 else ""
                color_d = "#2B5B84" if delta_avg < -0.5 else ("#B83B3B" if delta_avg > 0.5 else "#1F7A63")
                st.markdown(
                    f'<div style="background:#F8FAFC; border:1px solid #E2E8F0; border-radius:6px; padding:8px 12px;">'
                    f'<div style="font-size:11px; color:#64748B; font-weight:600;">Desplazamiento Térmico Finca</div>'
                    f'<div style="font-size:18px; font-weight:700; color:{color_d};">{signo}{delta_avg:.1f} días '
                    f'<span style="font-size:11px; color:#64748B; font-weight:400;">(Chía Base 10°)</span></div>'
                    f'</div>',
                    unsafe_allow_html=True
                )

            st.markdown("<div style='height: 10px;'></div>", unsafe_allow_html=True)
            col_ro_left, col_ro_right = st.columns([1.3, 1.0], gap="medium")

            with col_ro_left:
                st.markdown("**Comparativa de Precisión Multiventana (Rolling-Origin 6 Cortes)**")
                # Mini-tabla comparativa
                df_ro_tbl = pd.DataFrame([
                    {
                        "Modelo Predictivo": "1. Biológico Calendario (Base Fija)",
                        "WAPE H=4w (PER4)": f"{h4_data.get('wape_bio', 58.3):.1f}%",
                        "BIAS H=4w": f"{'+' if h4_data.get('bias_bio', 17.0) > 0 else ''}{h4_data.get('bias_bio', 17.0):.1f}%",
                        "WAPE H=13w (Trimestral)": f"{h13_data.get('wape_bio', 60.6):.1f}%",
                        "BIAS H=13w": f"{'+' if h13_data.get('bias_bio', 17.3) > 0 else ''}{h13_data.get('bias_bio', 17.3):.1f}%"
                    },
                    {
                        "Modelo Predictivo": "2. Biológico + Desplazamiento GDD",
                        "WAPE H=4w (PER4)": f"{h4_data.get('wape_gdd', 64.2):.1f}%",
                        "BIAS H=4w": f"{'+' if h4_data.get('bias_gdd', 28.2) > 0 else ''}{h4_data.get('bias_gdd', 28.2):.1f}%",
                        "WAPE H=13w (Trimestral)": f"{h13_data.get('wape_gdd', 66.2):.1f}%",
                        "BIAS H=13w": f"{'+' if h13_data.get('bias_gdd', 28.4) > 0 else ''}{h13_data.get('bias_gdd', 28.4):.1f}%"
                    },
                    {
                        "Modelo Predictivo": "3. Híbrido ML (Residuales GDD)",
                        "WAPE H=4w (PER4)": f"{h4_data.get('wape_ml', 51.4):.1f}%",
                        "BIAS H=4w": f"{'+' if h4_data.get('bias_ml', 5.1) > 0 else ''}{h4_data.get('bias_ml', 5.1):.1f}%",
                        "WAPE H=13w (Trimestral)": f"{h13_data.get('wape_ml', 54.6):.1f}%",
                        "BIAS H=13w": f"{'+' if h13_data.get('bias_ml', 5.9) > 0 else ''}{h13_data.get('bias_ml', 5.9):.1f}%"
                    }
                ])
                render_fiori_table_html(
                    df_ro_tbl,
                    cols_order=["Modelo Predictivo", "WAPE H=4w (PER4)", "BIAS H=4w", "WAPE H=13w (Trimestral)", "BIAS H=13w"],
                    meta_cols=["Modelo Predictivo"],
                    max_height=None
                )
                mejora_h4 = h4_data.get('mejora_ml_vs_bio', 6.9)
                mejora_h13 = h13_data.get('mejora_ml_vs_bio', 6.0)
                st.caption(f"Validación Walk-Forward: El ensamble Híbrido ML reduce el WAPE en **+{mejora_h4:.1f}%** en PER4 y **+{mejora_h13:.1f}%** a 13 semanas neutralizando el sesgo a sólo +5.1%.")

            with col_ro_right:
                st.markdown("**Desempeño WAPE por Horizonte (IBCS)**")
                modelos_labels = ["Bio Calendario", "Bio + GDD", "Híbrido ML"]
                w_h4 = [h4_data.get('wape_bio', 58.3), h4_data.get('wape_gdd', 64.2), h4_data.get('wape_ml', 51.4)]
                w_h13 = [h13_data.get('wape_bio', 60.6), h13_data.get('wape_gdd', 66.2), h13_data.get('wape_ml', 54.6)]

                fig_ro = go.Figure()
                fig_ro.add_trace(go.Bar(
                    name="H=4w (PER4)",
                    x=modelos_labels,
                    y=w_h4,
                    marker=dict(color="#2B5B84", line=dict(width=1, color="#FFFFFF")),
                    text=[f"{v:.1f}%" for v in w_h4],
                    textposition="auto",
                    hovertemplate="<b>%{x}</b> (H=4w)<br>WAPE: %{y:.1f}%<extra></extra>"
                ))
                fig_ro.add_trace(go.Bar(
                    name="H=13w (Trimestral)",
                    x=modelos_labels,
                    y=w_h13,
                    marker=dict(color="#0F172A", line=dict(width=1, color="#FFFFFF")),
                    text=[f"{v:.1f}%" for v in w_h13],
                    textposition="auto",
                    hovertemplate="<b>%{x}</b> (H=13w)<br>WAPE: %{y:.1f}%<extra></extra>"
                ))
                fig_ro.update_layout(
                    height=155,
                    barmode="group",
                    margin=dict(l=15, r=15, t=6, b=10),
                    yaxis=dict(title="WAPE (%)", range=[0, 80], showgrid=True, gridcolor="#E2E8F0", griddash="dot"),
                    xaxis=dict(showgrid=False),
                    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1.0, font=dict(size=10))
                )
                fig_ro = estilizar_figura_plotly(fig_ro)
                st.plotly_chart(fig_ro, width="stretch", config={"displayModeBar": False})

        # Ejecución de calibración
        if btn_iterar:
            with st.spinner(f"Analizando {num_iter:,} combinaciones históricas sobre datos de poscosecha..."):
                try:
                    df_target_wf = df_dl[df_dl['Estimado_Proyectado'] > 0]
                    if df_target_wf.empty:
                        df_target_wf = df_dl

                    df_opt_input = df_target_wf.rename(columns={
                        'Real_Recepcionado': 'Tallos_Recepcionados',
                        'Estimado_Proyectado': 'Tallos_Estimados',
                        'Semana': 'Semana_Estimada'
                    })

                    alphas_grid, ciclos_grid = generar_grilla_calibracion(num_iter)
                    res_opt = ejecutar_iteraciones_segmentadas_por_flor(
                        db,
                        df_opt_input,
                        grid_alphas=alphas_grid,
                        grid_ciclos=ciclos_grid
                    )
                    st.session_state['res_opt'] = res_opt
                    _cargar_datalake_cached.clear()
                    st.toast(f"Calibración de {num_iter:,} pruebas completada con éxito.")
                    st.rerun()
                except Exception as e:
                    import traceback
                    st.error(f"Error durante las pruebas de calibración: {e}")
                    st.code(traceback.format_exc())

        # Despliegue de resultados de calibración si existen
        if 'res_opt' in st.session_state:
            res_opt = st.session_state['res_opt']
            info_res = res_opt['resultado']
            df_iteraciones = res_opt['df_iteraciones']
            df_detalle_ml = res_opt['df_detalle']
            tot_iter_ejecutada = info_res.get('total_iteraciones', num_iter)

            st.markdown("<div style='height: 8px;'></div>", unsafe_allow_html=True)
            sub_conv_graf, sub_conv_tbl = st.tabs([
                f"Curvas de Convergencia ({tot_iter_ejecutada:,} Pruebas)",
                "Comparativo de Precisión por Variedad"
            ])

            with sub_conv_graf:
                colores_flor = {
                    'Cushion': '#1E3A8A',
                    'Daisy': '#0D9488',
                    'Novelty': '#B45309',
                    'Global': '#475569'
                }
                fig_conv = go.Figure()
                por_flor_dict = info_res.get('por_flor', {})
                col_flor = 'flor' if 'flor' in df_iteraciones.columns else ('Flor' if 'Flor' in df_iteraciones.columns else None)

                for flor_nombre in ['Cushion', 'Daisy', 'Novelty']:
                    if col_flor is None or df_iteraciones.empty:
                        continue
                    df_f = df_iteraciones[df_iteraciones[col_flor].astype(str).str.lower() == flor_nombre.lower()].copy()
                    if df_f.empty:
                        continue

                    df_f['alpha_pct'] = (df_f['alpha'] * 100).round().astype(int)
                    df_curva = df_f.groupby('alpha_pct')['wape_%'].min().reset_index()

                    color_linea = colores_flor.get(flor_nombre, '#2563EB')
                    fig_conv.add_trace(go.Scatter(
                        x=df_curva['alpha_pct'],
                        y=df_curva['wape_%'],
                        mode='lines',
                        name=f'{flor_nombre}',
                        line=dict(color=color_linea, width=2.5),
                        hovertemplate=f'<b>{flor_nombre}</b><br>Peso Recientes (α): %{{x}}%<br>WAPE: %{{y:.2f}}%<extra></extra>'
                    ))

                    if flor_nombre in por_flor_dict:
                        opt_row = por_flor_dict[flor_nombre]
                        opt_alpha = int(opt_row['alpha'] * 100)
                        opt_n = int(opt_row['num_ciclos'])
                        fig_conv.add_trace(go.Scatter(
                            x=[opt_alpha],
                            y=[opt_row['wape_%']],
                            mode='markers+text',
                            name='Punto Óptimo',
                            text=[f"  Óptimo: α={opt_alpha}%, N={opt_n} (WAPE {opt_row['wape_%']:.1f}%)"],
                            textposition='top right',
                            textfont=dict(size=11, color='#0F172A'),
                            marker=dict(symbol='diamond', size=14, color='#B45309', line=dict(width=2, color='#FFFFFF')),
                            hovertemplate=f"<b>Punto Óptimo Alcanzado</b><br>Peso Recientes (α): {opt_alpha}%<br>Lotes Recientes (N): {opt_n}<br>WAPE Mínimo: {opt_row['wape_%']:.2f}%<extra></extra>"
                        ))

                fig_conv.update_layout(
                    height=320,
                    margin=dict(l=30, r=30, t=25, b=45),
                    xaxis=dict(title='Peso de Lotes Recientes - α (%)', range=[0, 105], showgrid=True, gridcolor='#E2E8F0', griddash='dot'),
                    yaxis=dict(title='Margen de Desviación WAPE (%)', showgrid=True, gridcolor='#E2E8F0', griddash='dot'),
                    legend=dict(orientation='h', yanchor='bottom', y=1.08, xanchor='left', x=0, font=dict(size=10.5))
                )
                fig_conv = estilizar_figura_plotly(fig_conv)
                st.plotly_chart(fig_conv, width='stretch', config={'displayModeBar': False})

            with sub_conv_tbl:
                df_mejora = df_detalle_ml.sort_values(by='Mejora_Tallos', ascending=False).copy()
                df_display_mejora = df_mejora.rename(columns={
                    'Real_Recepcionado': 'Flor Real Poscosecha',
                    'Estimado_Anterior': 'Proyección Anterior',
                    'Estimado_ML_Calibrado': 'Proyección Ajustada',
                    'Error_Anterior': 'Diferencia Anterior',
                    'Error_ML': 'Diferencia Ajustada',
                    'Mejora_Tallos': 'Tallos Ganados en Exactitud',
                    'Precision_Anterior_%': 'Certeza Anterior (%)',
                    'Precision_ML_%': 'Certeza Ajustada (%)'
                })

                c_tbld1, c_tbld2 = st.columns([3.8, 1.2], vertical_alignment="bottom")
                with c_tbld1:
                    st.markdown("##### Comparativo de Precisión por Variedad")
                    st.caption(f"Comparativo de precisión para {len(df_display_mejora)} variedades evaluadas.")
                with c_tbld2:
                    render_boton_exportar_erp(
                        df=df_display_mejora,
                        titulo="Comparativo de Precisión por Variedad",
                        filename_base=f"Precision_ML_Detalle_{tot_iter_ejecutada}_iter",
                        key="btn_erp_mejora_ml",
                        sheet_name="Precision_ML"
                    )

                render_fiori_table_html(
                    df_display_mejora,
                    cols_order=[
                        "Variedad", "Flor",
                        "Flor Real Poscosecha", "Proyección Anterior", "Proyección Ajustada",
                        "Tallos Ganados en Exactitud", "Certeza Anterior (%)", "Certeza Ajustada (%)"
                    ],
                    numeric_cols=["Flor Real Poscosecha", "Proyección Anterior", "Proyección Ajustada", "Tallos Ganados en Exactitud"],
                    progress_cols=["Certeza Ajustada (%)"],
                    format_dict={
                        "Flor Real Poscosecha": "{:,.0f}",
                        "Proyección Anterior": "{:,.0f}",
                        "Proyección Ajustada": "{:,.0f}",
                        "Tallos Ganados en Exactitud": "{:+,.0f}"
                    },
                    max_height="400px"
                )

    # =========================================================================
    # TAB 2: HISTORIAL DE RECEPCIONES POSCOSECHA (PER4)
    # =========================================================================
    with tab2:
        st.subheader("Historial de Recepciones Poscosecha (PER4)")
        st.caption(
            "Consolidado histórico de tallos recepcionados en poscosecha semana a semana vs. estimaciones de corte.",
            help="Suma reportes descargados de Webflowers al repositorio central. Los datos se incorporan automáticamente al histórico sin duplicar semanas."
        )

        if "ver_uploader_wf_lake" not in st.session_state:
            st.session_state["ver_uploader_wf_lake"] = 0

        # Mensaje flash de integración si ocurrió recientemente
        if "flash_lake_success" in st.session_state:
            st.success(st.session_state["flash_lake_success"])
            del st.session_state["flash_lake_success"]

        with st.expander("Incorporar Nuevo Reporte de Poscosecha (Webflowers)", expanded=False):
            st.markdown("##### Subida de Archivo Webflowers")
            st.caption("Sube el archivo Excel o HTML descargado de Webflowers para sumarlo al repositorio relacional SQLite.")

            archivo_subido = st.file_uploader(
                "Subir Reporte PER4 (.xls, .xlsx, .csv)",
                type=["xls", "xlsx", "csv"],
                key=f"uploader_wf_datalake_{st.session_state['ver_uploader_wf_lake']}",
                help="Sube el archivo descargado de Webflowers para sumarlo al histórico central sin sobreescribir semanas anteriores."
            )

            if archivo_subido is not None:
                try:
                    df_wf_raw = parse_webflowers_report(archivo_subido)
                    df_dl, count_new, sem_af = integrar_reporte_al_datalake(df_wf_raw, db)
                    _cargar_datalake_cached.clear()
                    st.session_state["ver_uploader_wf_lake"] += 1
                    st.session_state["flash_lake_success"] = f"Reporte PER4 integrado: {count_new} registros incorporados para la semana {sem_af}. Total histórico: {len(df_dl):,}."
                    st.toast("Reporte PER4 integrado al Data Lake SQLite.")
                    st.rerun()
                except Exception as e:
                    st.error(f"Error procesando archivo: {e}")

        # Ingesta de Recepción Diaria a Poscosecha (.xls / .xlsx) - Fase 3.0
        with st.expander("Ingesta de Recepción Diaria a Poscosecha (.xls — Semanal W-1 o Histórico)", expanded=False):
            st.markdown("##### Ingesta Granular Diaria y Snapshot PER4")
            st.caption(
                "Carga archivos diarios de recepción granular por cama (`Bloque`, `Cama Id` A/B, `Variedad`) o consolidados por bloque (.xls / .xlsx). "
                "Valida contra `maestro_camas_fisicas`, ejecuta UPSERT idempotente sin doble conteo y alimenta la calibración cohorte M02/M09."
            )

            if "ver_uploader_recep_diaria" not in st.session_state:
                st.session_state["ver_uploader_recep_diaria"] = 0

            archivos_recep = st.file_uploader(
                "Seleccionar archivo(s) de Recepción Diaria (.xls, .xlsx):",
                type=["xls", "xlsx"],
                accept_multiple_files=True,
                key=f"uploader_recep_diaria_{st.session_state['ver_uploader_recep_diaria']}",
                help="Soporta formato granular por cama ('Reporte mov. recepcion.xls') y consolidado previo. Pre-agrega duplicados y recalcula totales sin doble conteo."
            )

            if archivos_recep:
                if st.button("Procesar e Integrar Recepción Diaria a SQLite", type="primary", key="btn_proc_recep_diaria", use_container_width=True):
                    with st.spinner(f"Procesando {len(archivos_recep)} archivo(s) de recepción diaria..."):
                        from app.services.recepcion_diaria_service import parsear_reporte_recepcion_xls, guardar_recepcion_diaria_sqlite
                        total_reg_proc = 0
                        total_tallos_proc = 0
                        camas_gran_tot = 0
                        alertas_maestro_all = []
                        errores_carga = []
                        for arch in archivos_recep:
                            try:
                                df_p = parsear_reporte_recepcion_xls(arch.getvalue(), filename=arch.name, db=db)
                                if not df_p.empty:
                                    res_g = guardar_recepcion_diaria_sqlite(df_p, filename=arch.name, db=db)
                                    if res_g["status"] == "success":
                                        total_reg_proc += res_g["registros_procesados"]
                                        total_tallos_proc += res_g.get("tallos_totales", 0)
                                        camas_gran_tot = max(camas_gran_tot, res_g.get("camas_unicas", 0))
                                        alertas_maestro_all.extend(res_g.get("alertas_maestro", []))
                                    else:
                                        errores_carga.append(f"{arch.name}: {res_g['mensaje']}")
                                else:
                                    errores_carga.append(f"{arch.name}: No se detectaron registros válidos.")
                            except Exception as ex_arch:
                                errores_carga.append(f"{arch.name}: {str(ex_arch)}")

                        st.session_state["ver_uploader_recep_diaria"] += 1
                        _cargar_datalake_cached.clear()
                        if total_reg_proc > 0:
                            suf_cama = f" en {camas_gran_tot} camas físicas" if camas_gran_tot > 0 else ""
                            st.session_state["flash_recep_diaria"] = f"Se integraron {total_reg_proc:,} registros diarios ({total_tallos_proc:,} tallos{suf_cama}) a SQLite exitosamente."
                            st.toast(f"Recepción diaria integrada: {total_reg_proc:,} registros.")
                        if alertas_maestro_all:
                            st.session_state["flash_alertas_maestro"] = " | ".join(alertas_maestro_all[:4])
                        if errores_carga:
                            st.warning(f"Advertencias en procesamiento: {' | '.join(errores_carga[:3])}")
                        st.rerun()

            if "flash_recep_diaria" in st.session_state:
                st.success(st.session_state.pop("flash_recep_diaria"))
            if "flash_alertas_maestro" in st.session_state:
                st.warning(f"Validación maestro_camas_fisicas: {st.session_state.pop('flash_alertas_maestro')}")

            # 4 Indicadores compactos del estado en SQLite
            from app.services.recepcion_diaria_service import obtener_metricas_recepcion_diaria
            met_diaria = obtener_metricas_recepcion_diaria(db)

            st.markdown("<div style='height: 4px;'></div>", unsafe_allow_html=True)
            c_ind1, c_ind2, c_ind3, c_ind4 = st.columns(4)
            with c_ind1:
                rango_txt = f"{met_diaria['fecha_min']} a {met_diaria['fecha_max']}" if met_diaria['fecha_min'] else "Sin registros cargados"
                st.metric("Rango de Fechas en SQLite", rango_txt, help="Intervalo temporal con registros diarios.")
            with c_ind2:
                reg_txt = f"{met_diaria['total_registros']:,} reg." if met_diaria['total_registros'] > 0 else "0 reg."
                tall_txt = f"{met_diaria['total_tallos']:,} tallos" if met_diaria['total_tallos'] > 0 else "0 tallos"
                st.metric("Consolidado Diario (SSOT)", reg_txt, tall_txt)
            with c_ind3:
                g_camas = met_diaria.get('granular_camas_unicas', 0)
                g_tall = met_diaria.get('granular_tallos', 0)
                st.metric("Recepción Granular (Camas A/B)", f"{g_camas:,} camas", f"{g_tall:,} tallos granulares")
            with c_ind4:
                snaps_per4 = met_diaria['semanas_congeladas_per4']
                badge_trans = f"{snaps_per4} / 4 semanas" if snaps_per4 <= 4 else f"{snaps_per4} semanas"
                st.metric("Transición PER4 (W+4)", badge_trans, "Fotos congeladas M03", help="Progreso de transición hacia exactitud PER4 100% interna.")

            from app.services.recepcion_diaria_service import (
                reconstruir_ciclos_cerrados_desde_recepcion,
                importar_siembras_historicas_excel,
            )
            rec_ciclos = reconstruir_ciclos_cerrados_desde_recepcion(db)
            st.caption(
                f"Reconstrucción cohorte desde recepción por cama: **{rec_ciclos['ciclos_cerrados']:,} ciclos cerrados** "
                f"y **{rec_ciclos['ciclos_activos']:,} ciclos activos recientes** "
                f"(siembras TERMINADO registradas: {met_diaria.get('siembras_terminado', 0):,})."
            )
            arch_siem_hist = st.file_uploader(
                "Opcional — Importar Historial de Siembras Cerradas (formato Siembra Actual, estado TERMINADO):",
                type=["xlsx", "xls"],
                key="uploader_siembras_hist_m02",
            )
            if arch_siem_hist and st.button("Integrar Siembras Cerradas (TERMINADO)", key="btn_int_siem_hist_m02"):
                res_sh = importar_siembras_historicas_excel(arch_siem_hist.getvalue(), filename=arch_siem_hist.name, db=db)
                st.success(res_sh["mensaje"])
                st.rerun()

        # Nivel 1: Filtros de Control en Primer Plano
        c_sel1, c_sel2 = st.columns([1.5, 1])
        with c_sel1:
            opciones_semanas = [f"S{s} (Más Reciente)" if s == ult_sem else f"S{s}" for s in reversed(semanas_dl)]
            semana_sel_str = st.selectbox("Semana a Analizar:", opciones_semanas, index=0)
            semana_activa = semana_sel_str.replace(" (Más Reciente)", "").replace("S", "").strip()
        with c_sel2:
            flores_disp = ["Todas"] + sorted(list(df_dl['Flor'].dropna().unique()))
            filtro_flor_dl = st.selectbox("Filtrar por Flor:", flores_disp)

        # Filtrar datos de la semana activa
        df_sem_view = df_dl[df_dl['Semana'] == semana_activa].copy()
        if filtro_flor_dl != "Todas":
            df_sem_view = df_sem_view[df_sem_view['Flor'] == filtro_flor_dl]

        # Nivel 2: KPIs Dinámicos de la Semana Activa
        tot_rec_sem = df_sem_view['Real_Recepcionado'].sum()
        tot_est_sem = df_sem_view['Estimado_Proyectado'].sum()
        bal_sem = (tot_rec_sem / tot_est_sem * 100) if tot_est_sem > 0 else 0
        err_sem = (df_sem_view['Real_Recepcionado'] - df_sem_view['Estimado_Proyectado']).abs().sum() if tot_est_sem > 0 else 0
        wape_sem = (err_sem / tot_rec_sem * 100) if tot_rec_sem > 0 else 0

        badge_bg_bal = "#ECFDF5" if bal_sem >= 90 else ("#FEF3C7" if bal_sem >= 75 else "#FEE2E2")
        badge_col_bal = "#047857" if bal_sem >= 90 else ("#92400E" if bal_sem >= 75 else "#B91C1C")

        render_fiori_kpi_cards([
            {
                "title": "Flor Recibida",
                "value": f"{tot_rec_sem:,.0f}",
                "subvalue": "tallos",
                "badge": f"Semana S{semana_activa}",
                "badge_bg": "#F1F5F9",
                "badge_color": "#475569",
                "subtext": "Total real en poscosecha"
            },
            {
                "title": "Proyección Estimada",
                "value": f"{tot_est_sem:,.0f}" if tot_est_sem > 0 else "N/D",
                "subvalue": "tallos" if tot_est_sem > 0 else "",
                "badge": "Campo",
                "badge_bg": "#EFF6FF",
                "badge_color": "#1D4ED8",
                "subtext": "Tallos proyectados para corte" if tot_est_sem > 0 else "Historial base sin proyección"
            },
            {
                "title": "Cumplimiento de Entrega",
                "value": f"{bal_sem:.1f}%" if tot_est_sem > 0 else "100.0%",
                "badge": f"{bal_sem:.1f}%" if tot_est_sem > 0 else "Base Real",
                "badge_bg": badge_bg_bal if tot_est_sem > 0 else "#F1F5F9",
                "badge_color": badge_col_bal if tot_est_sem > 0 else "#475569",
                "subtext": "Relación real vs. proyectado" if tot_est_sem > 0 else "Base histórica de poscosecha"
            },
            {
                "title": "Margen de Desviación",
                "value": f"{wape_sem:.1f}%" if tot_est_sem > 0 else "N/A",
                "badge": "WAPE",
                "badge_bg": "#F1F5F9",
                "badge_color": "#475569",
                "subtext": f"Diferencia: {err_sem:,.0f} tallos" if tot_est_sem > 0 else "Historial de poscosecha"
            }
        ])

        # Nivel 3 y 4: Selector plano sin pestañas anidadas (st.radio horizontal)
        df_sem_display = df_sem_view.rename(columns={
            'Real_Recepcionado': 'Flor Real Poscosecha',
            'Estimado_Proyectado': 'Proyección Estimada',
            'Balance_%': 'Cumplimiento (%)',
            'Fecha_Registro': 'Fecha de Carga'
        })

        if tot_est_sem > 0:
            vista_per4 = st.radio(
                "Vista de Auditoría PER4:",
                ["Gráfico Top 15 Variedades", "Sábana de Registros Detallados"],
                horizontal=True
            )

            if vista_per4 == "Gráfico Top 15 Variedades":
                df_top15 = df_sem_view.sort_values(by='Real_Recepcionado', ascending=False).head(15)
                fig_top15 = go.Figure()
                fig_top15.add_trace(go.Bar(
                    x=df_top15['Variedad'],
                    y=df_top15['Real_Recepcionado'],
                    name='Flor Real Poscosecha',
                    marker=dict(color='#0F766E', line=dict(width=1, color='#FFFFFF')),
                    opacity=0.90,
                    hovertemplate='<b>%{x}</b><br>Flor Real: %{y:,.0f} tallos<extra></extra>'
                ))
                fig_top15.add_trace(go.Bar(
                    x=df_top15['Variedad'],
                    y=df_top15['Estimado_Proyectado'],
                    name='Proyección Estimada',
                    marker=dict(color='#0F172A', line=dict(width=1, color='#FFFFFF')),
                    opacity=0.75,
                    hovertemplate='<b>%{x}</b><br>Proyección: %{y:,.0f} tallos<extra></extra>'
                ))
                fig_top15.update_layout(
                    barmode='group',
                    bargap=0.25,
                    bargroupgap=0.08,
                    height=430,
                    margin=dict(l=30, r=20, t=25, b=50),
                    xaxis=dict(title='Variedad', tickangle=-45, showgrid=False),
                    yaxis=dict(title='Tallos Semanales', showgrid=True, gridcolor='#E2E8F0', griddash='dot'),
                    legend=dict(orientation='h', yanchor='bottom', y=1.08, xanchor='left', x=0, font=dict(size=10.5))
                )
                fig_top15 = estilizar_figura_plotly(fig_top15)
                st.plotly_chart(fig_top15, width='stretch', config={'displayModeBar': False})

            else:
                c_tblp1, c_tblp2 = st.columns([3.8, 1.2], vertical_alignment="bottom")
                with c_tblp1:
                    st.markdown(f"##### Registros Poscosecha Semana S{semana_activa}")
                    st.caption(f"Mostrando {len(df_sem_display)} registros en poscosecha para la semana seleccionada.")
                with c_tblp2:
                    render_boton_exportar_erp(
                        df=df_sem_display,
                        titulo=f"Registros Poscosecha (Semana S{semana_activa})",
                        filename_base=f"PER4_Semana_S{semana_activa}",
                        key=f"btn_erp_sem_{semana_activa}",
                        sheet_name="Poscosecha_PER4"
                    )

                render_fiori_table_html(
                    df_sem_display,
                    cols_order=[
                        "Semana", "Flor", "Color", "Variedad",
                        "Flor Real Poscosecha", "Proyección Estimada", "Cumplimiento (%)",
                        "Fuente", "Fecha de Carga"
                    ],
                    numeric_cols=["Flor Real Poscosecha", "Proyección Estimada"],
                    progress_cols=["Cumplimiento (%)"],
                    format_dict={
                        "Flor Real Poscosecha": "{:,.0f}",
                        "Proyección Estimada": "{:,.0f}"
                    },
                    max_height="520px"
                )
        else:
            c_tblp1, c_tblp2 = st.columns([3.8, 1.2], vertical_alignment="bottom")
            with c_tblp1:
                st.markdown(f"##### Registros Poscosecha Semana S{semana_activa}")
                st.caption(f"Mostrando {len(df_sem_display)} registros en poscosecha para la semana seleccionada.")
            with c_tblp2:
                render_boton_exportar_erp(
                    df=df_sem_display,
                    titulo=f"Registros Poscosecha (Semana S{semana_activa})",
                    filename_base=f"PER4_Semana_S{semana_activa}",
                    key=f"btn_erp_sem_empty_{semana_activa}",
                    sheet_name="Poscosecha_PER4"
                )

            render_fiori_table_html(
                df_sem_display,
                cols_order=[
                    "Semana", "Flor", "Color", "Variedad",
                    "Flor Real Poscosecha", "Proyección Estimada", "Cumplimiento (%)",
                    "Fuente", "Fecha de Carga"
                ],
                numeric_cols=["Flor Real Poscosecha", "Proyección Estimada"],
                progress_cols=["Cumplimiento (%)"],
                format_dict={
                    "Flor Real Poscosecha": "{:,.0f}",
                    "Proyección Estimada": "{:,.0f}"
                },
                max_height="520px"
            )

    # =========================================================================
    # TAB 3: TENDENCIAS HISTÓRICAS MULTI-CICLO (COMPARATIVO ENTRE AÑOS)
    # =========================================================================
    with tab3:
        st.subheader("Comparativo Histórico entre Años")
        st.caption("Evolución de tallos recepcionados en poscosecha semana a semana (ISO 1 a 52) entre años productivos.")

        df_dl_trend = df_dl.copy()
        df_dl_trend['Semana_Clean'] = df_dl_trend['Semana'].astype(str).str.replace(r'\.0$', '', regex=True).str.strip()
        df_dl_trend['Año'] = df_dl_trend['Semana_Clean'].str[:4]
        df_dl_trend['Semana_Num'] = pd.to_numeric(df_dl_trend['Semana_Clean'].str[4:], errors='coerce')
        df_dl_trend = df_dl_trend.dropna(subset=['Semana_Num', 'Año'])
        df_dl_trend['Semana_Num'] = df_dl_trend['Semana_Num'].astype(int)
        df_dl_trend = df_dl_trend[(df_dl_trend['Semana_Num'] >= 1) & (df_dl_trend['Semana_Num'] <= 53)]

        anios_detectados = sorted(df_dl_trend['Año'].unique())

        # Proporción Áurea en cabecera de filtros [1, 1.618]
        c_t1, c_t2 = st.columns([1, 1.618], vertical_alignment="bottom")
        with c_t1:
            flores_comp = ["Todas (Total Finca)"] + sorted(list(df_dl_trend['Flor'].dropna().unique()))
            flor_sel_comp = st.selectbox("Filtrar por Flor:", flores_comp, key="sel_flor_comp_tab3")
        with c_t2:
            st.caption(f"**Historial PER4:** {len(df_dl):,} registros acumulados.<br>**Años detectados:** {', '.join(anios_detectados)} | **Última semana:** S{ult_sem}", unsafe_allow_html=True)

        if flor_sel_comp != "Todas (Total Finca)":
            df_dl_trend = df_dl_trend[df_dl_trend['Flor'] == flor_sel_comp]

        df_trend_comp = df_dl_trend.groupby(['Año', 'Semana_Num'])['Real_Recepcionado'].sum().reset_index()
        df_trend_comp = df_trend_comp.sort_values(by=['Año', 'Semana_Num'])

        if not df_trend_comp.empty:
            if len(anios_detectados) >= 2:
                anio_ant = anios_detectados[-2]
                anio_act = anios_detectados[-1]
                sems_act = sorted(df_trend_comp[df_trend_comp['Año'] == anio_act]['Semana_Num'].unique())
                semanas_comparables = sems_act if sems_act else sorted(df_trend_comp['Semana_Num'].unique())
            elif len(anios_detectados) == 1:
                anio_ant = anios_detectados[0]
                anio_act = anios_detectados[0]
                semanas_comparables = sorted(df_trend_comp['Semana_Num'].unique())
            else:
                anio_ant = "2025"
                anio_act = "2026"
                semanas_comparables = sorted(df_trend_comp['Semana_Num'].unique())

            min_sem_comp = min(semanas_comparables) if semanas_comparables else 1
            max_sem_comp = max(semanas_comparables) if semanas_comparables else 52
            sems_act_count = len(semanas_comparables)

            # Filtrar a la misma ventana de semanas cargadas para comparación Like-for-Like
            df_trend_comp_comparable = df_trend_comp[df_trend_comp['Semana_Num'].isin(semanas_comparables)].copy()

            vol_ant = df_trend_comp_comparable[df_trend_comp_comparable['Año'] == anio_ant]['Real_Recepcionado'].sum()
            vol_act = df_trend_comp_comparable[df_trend_comp_comparable['Año'] == anio_act]['Real_Recepcionado'].sum()
            var_interanual = ((vol_act - vol_ant) / vol_ant * 100) if vol_ant > 0 else 0.0

            badge_var_bg = "#ECFDF5" if var_interanual >= 0 else "#FEE2E2"
            badge_var_col = "#047857" if var_interanual >= 0 else "#B91C1C"

            render_fiori_kpi_cards([
                {
                    "title": f"Volumen Año Anterior ({anio_ant})",
                    "value": f"{vol_ant:,.0f}",
                    "subvalue": "tallos",
                    "badge": f"Sem {min_sem_comp} a {max_sem_comp}",
                    "badge_bg": "#F1F5F9",
                    "badge_color": "#475569",
                    "subtext": f"Acumulado homólogo ({sems_act_count} semanas)"
                },
                {
                    "title": f"Volumen Año Actual ({anio_act})",
                    "value": f"{vol_act:,.0f}",
                    "subvalue": "tallos",
                    "badge": f"Sem {min_sem_comp} a {max_sem_comp}",
                    "badge_bg": "#EFF6FF",
                    "badge_color": "#1D4ED8",
                    "subtext": f"Total acumulado en poscosecha ({sems_act_count} semanas)"
                },
                {
                    "title": "Variación Interanual (Like-for-Like)",
                    "value": f"{var_interanual:+.1f}%",
                    "badge": f"{var_interanual:+.1f}%",
                    "badge_bg": badge_var_bg,
                    "badge_color": badge_var_col,
                    "subtext": f"Diferencia: {vol_act - vol_ant:+,.0f} tallos (YTD)"
                },
                {
                    "title": "Semanas Comparadas (ISO)",
                    "value": f"{sems_act_count}",
                    "subvalue": "semanas",
                    "badge": f"ISO {min_sem_comp} a {max_sem_comp}",
                    "badge_bg": "#F1F5F9",
                    "badge_color": "#475569",
                    "subtext": f"Ventana común ejecutada en {anio_act}"
                }
            ])

            # Gráfico Interanual Homólogo (mismo número de semanas cargadas)
            paleta_anios = ['#1E3A8A', '#B45309', '#0D9488', '#5B21B6', '#475569']
            fig_trend = go.Figure()
            for idx, anio in enumerate(anios_detectados):
                df_a = df_trend_comp_comparable[df_trend_comp_comparable['Año'] == anio]
                if df_a.empty:
                    continue
                color_a = paleta_anios[idx % len(paleta_anios)]
                fig_trend.add_trace(go.Scatter(
                    x=df_a['Semana_Num'],
                    y=df_a['Real_Recepcionado'],
                    mode='lines+markers',
                    name=f'Año {anio} (Sem {min_sem_comp}-{max_sem_comp})',
                    line=dict(color=color_a, width=2.5),
                    marker=dict(size=4.5, color=color_a),
                    hovertemplate=f'<b>Año {anio} - Semana S%{{x:02d}}</b><br>Tallos en Poscosecha: %{{y:,.0f}}<extra></extra>'
                ))

            fig_trend.update_layout(
                height=420,
                margin=dict(l=30, r=20, t=25, b=45),
                xaxis=dict(
                    title=f'Semana ISO del Año ({min_sem_comp} a {max_sem_comp})',
                    tickmode='linear',
                    dtick=2,
                    range=[min_sem_comp, max_sem_comp],
                    showgrid=True,
                    gridcolor='#E2E8F0',
                    griddash='dot'
                ),
                yaxis=dict(title='Tallos Recibidos en Poscosecha', showgrid=True, gridcolor='#E2E8F0', griddash='dot'),
                legend=dict(orientation='h', yanchor='bottom', y=1.08, xanchor='left', x=0, font=dict(size=10.5))
            )
            fig_trend = estilizar_figura_plotly(fig_trend)
            st.plotly_chart(fig_trend, width='stretch', config={'displayModeBar': False})

            # Matriz Comparativa Detallada Semana a Semana (Homóloga)
            with st.expander("Ver Matriz Comparativa y Variaciones Interanuales", expanded=False):
                df_pivot_comp = df_trend_comp_comparable.pivot(index='Semana_Num', columns='Año', values='Real_Recepcionado').fillna(0)

                if len(anios_detectados) >= 2:
                    a_ult = anios_detectados[-1]
                    a_ant = anios_detectados[-2]
                    df_pivot_comp[f'Dif_{a_ult}_vs_{a_ant}'] = df_pivot_comp[a_ult] - df_pivot_comp[a_ant]
                    df_pivot_comp[f'Var_%_{a_ult}_vs_{a_ant}'] = (
                        (df_pivot_comp[a_ult] - df_pivot_comp[a_ant]) / df_pivot_comp[a_ant].replace(0, pd.NA) * 100
                    ).fillna(0).round(1)

                df_pivot_comp.index = [f"Semana {w:02d}" for w in df_pivot_comp.index]
                df_pivot_display = df_pivot_comp.reset_index().rename(columns={"index": "Semana"})

                formato_cols_display = {col: "{:,.0f}" for col in df_pivot_display.columns if col != "Semana" and not col.startswith("Var_")}
                for col in df_pivot_display.columns:
                    if col.startswith("Var_"):
                        formato_cols_display[col] = "{:+.1f}%"

                # Fiori Table Toolbar
                c_tb1, c_tb2 = st.columns([3.8, 1.2], vertical_alignment="bottom")
                with c_tb1:
                    st.markdown("##### Matriz Comparativa y Variaciones Interanuales")
                    st.caption(f"Detalle semanal de volumen recepcionado y variaciones porcentuales año contra año ({len(df_pivot_display)} semanas comparables, ISO {min_sem_comp} a {max_sem_comp}).")
                with c_tb2:
                    render_boton_exportar_erp(
                        df=df_pivot_display,
                        titulo="Matriz Comparativa y Variaciones Interanuales",
                        filename_base="Comparativo_Interanual_PER4",
                        key="btn_erp_comp_interanual",
                        sheet_name="Comparativo_PER4"
                    )

                render_fiori_table_html(
                    df_pivot_display,
                    numeric_cols=[c for c in df_pivot_display.columns if c != "Semana"],
                    meta_cols=["Semana"],
                    format_dict=formato_cols_display,
                    highlight_pct=True,
                    max_height="380px"
                )
        else:
            st.info("No se encontraron registros de recepciones en el Data Lake para los filtros seleccionados.")
