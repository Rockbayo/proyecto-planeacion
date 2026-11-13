# -*- coding: utf-8 -*-
"""
Módulo 9: Calibración y Aprobación de Curvas Fenológicas (Machine Learning & WebFlowers PER4).
Diseño 100% SAP Fiori Horizon en Lenguaje Ciudadano:
1. Mini-Tarjetas Ejecutivas Fiori Horizon compactas (~72px / ~56px) con micro-badges y tipografía jerárquica.
2. Cero scroll parásito: organización en sub-pestañas para gráficos y tablas comparativas.
3. Tablas corporativas interactivas con render_fiori_table_html calibradas a 280px.
4. Enlace directo relacional SQLite-First con el Data Lake de recepciones reales (datalake_ejecuciones).
"""

import os
import datetime
import streamlit as st
import pandas as pd
import altair as alt
from app.ui.styles import render_fiori_table_html, render_fiori_kpi_cards
from app.services.calibracion_service import (
    parse_webflowers_report,
    cargar_parametros_calibrados,
    ejecutar_iteraciones_segmentadas_por_flor,
    generar_grilla_calibracion,
    inicializar_o_cargar_datalake,
    integrar_reporte_al_datalake
)


def render_accuracy_module(db):
    """Renderiza el Módulo de Calibración y Aprobación de Curvas Fenológicas."""

    # 1. Cargar estado de calibración actual
    params_act = cargar_parametros_calibrados()

    tab1, tab2, tab3 = st.tabs([
        "Calibración y Ajuste de Curvas",
        "Historial de Recepciones Poscosecha (PER4)",
        "Comparativo Histórico entre Años"
    ])

    # Cargar Data Lake compartido (SQLite First con fallback a CSV)
    df_dl = inicializar_o_cargar_datalake(db)
    total_dl_reg = len(df_dl)
    semanas_dl = sorted(df_dl['Semana'].astype(str).unique())
    vars_dl = df_dl['Variedad'].nunique()
    ult_sem = semanas_dl[-1] if semanas_dl else "N/A"
    prim_sem = semanas_dl[0] if semanas_dl else "N/A"

    # =========================================================================
    # TAB 1: CALIBRACIÓN Y AJUSTE DE CURVAS
    # =========================================================================
    with tab1:
        st.subheader("Calibración y Ajuste de Curvas de Floración")
        st.caption("Ajusta la ponderación entre lotes recientes e historia para minimizar la diferencia entre la flor proyectada en campo y la recibida en poscosecha.")

        def _fmt_wape_badge(info: dict, default_txt: str = "Calibrado") -> str:
            if not isinstance(info, dict):
                return default_txt
            w = info.get('wape_%')
            if w is not None:
                try:
                    return f"WAPE: {float(w):.1f}%"
                except Exception:
                    pass
            return default_txt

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
                badge_glob = f"-{float(red_err):.1f}% error"
            else:
                badge_glob = _fmt_wape_badge(glob_info, "Calibrado")
        elif params_act.get('fecha_calibracion'):
            por_fl = params_act.get('por_flor', {})
            cush_info = por_fl.get('Cushion', {})
            dais_info = por_fl.get('Daisy', {})
            nov_info = por_fl.get('Novelty', {})
            glob_info = params_act.get('global', {})
            badge_glob = _fmt_wape_badge(glob_info, "Calibrado")
        else:
            from app.core.config_provider import get_config
            cfg = get_config()
            e_cush = cfg.get_especie("Cushion")
            e_dais = cfg.get_especie("Daisy")
            e_nov = cfg.get_especie("Novelty")
            cush_info = {'wape_%': getattr(e_cush, 'wape_pct', 15.9) or 15.9, 'ponderacion_%': int(getattr(e_cush, 'alpha_calibrado', 1.0) * 100), 'num_ciclos': getattr(e_cush, 'num_ciclos_calibrado', 9)} if e_cush else {'wape_%': 15.9, 'ponderacion_%': 100, 'num_ciclos': 9}
            dais_info = {'wape_%': getattr(e_dais, 'wape_pct', 11.1) or 11.1, 'ponderacion_%': int(getattr(e_dais, 'alpha_calibrado', 1.0) * 100), 'num_ciclos': getattr(e_dais, 'num_ciclos_calibrado', 9)} if e_dais else {'wape_%': 11.1, 'ponderacion_%': 100, 'num_ciclos': 9}
            nov_info = {'wape_%': getattr(e_nov, 'wape_pct', 21.0) or 21.0, 'ponderacion_%': int(getattr(e_nov, 'alpha_calibrado', 1.0) * 100), 'num_ciclos': getattr(e_nov, 'num_ciclos_calibrado', 9)} if e_nov else {'wape_%': 21.0, 'ponderacion_%': 100, 'num_ciclos': 9}
            glob_info = {'wape_%': 16.0, 'ponderacion_%': int(getattr(cfg.gobernanza, 'alpha_global_default', 1.0) * 100), 'num_ciclos': getattr(cfg.gobernanza, 'num_ciclos_global_default', 9)}
            badge_glob = _fmt_wape_badge(glob_info, "Calibrado")

        badge_cush = _fmt_wape_badge(cush_info, "WAPE: 15.9%")
        badge_dais = _fmt_wape_badge(dais_info, "WAPE: 11.1%")
        badge_nov = _fmt_wape_badge(nov_info, "WAPE: 21.0%")

        # 1. Tarjetas Fiori Horizon de estado (SE MUESTRAN UNA SOLA VEZ AL INICIO DE TAB 1)
        render_fiori_kpi_cards([
            {
                "title": "Cushion",
                "value": f"{cush_info.get('ponderacion_%', 100)}%",
                "subvalue": "recientes",
                "badge": badge_cush,
                "badge_bg": "#ECFDF5",
                "badge_color": "#047857",
                "subtext": f"{cush_info.get('num_ciclos', 9)} lotes analizados"
            },
            {
                "title": "Daisy",
                "value": f"{dais_info.get('ponderacion_%', 100)}%",
                "subvalue": "recientes",
                "badge": badge_dais,
                "badge_bg": "#ECFDF5",
                "badge_color": "#047857",
                "subtext": f"{dais_info.get('num_ciclos', 9)} lotes analizados"
            },
            {
                "title": "Novelty",
                "value": f"{nov_info.get('ponderacion_%', 100)}%",
                "subvalue": "recientes",
                "badge": badge_nov,
                "badge_bg": "#ECFDF5",
                "badge_color": "#047857",
                "subtext": f"{nov_info.get('num_ciclos', 9)} lotes analizados"
            },
            {
                "title": "Toda la Finca",
                "value": f"{glob_info.get('ponderacion_%', 100)}%",
                "subvalue": "recientes",
                "badge": badge_glob,
                "badge_bg": "#EFF6FF",
                "badge_color": "#1D4ED8",
                "subtext": f"{glob_info.get('num_ciclos', 9)} lotes / General finca"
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
                    help="Mínimo 2,000 pruebas. En múltiplos de 500 analiza mayor profundidad histórica."
                )
            with col_iter2:
                pruebas_por_flor = num_iter // 4
                st.caption(f"**Total pruebas:** {num_iter:,}<br>**Por tipo de flor:** {pruebas_por_flor:,}", unsafe_allow_html=True)

            c_btn1, c_btn2 = st.columns([2.5, 1])
            with c_btn1:
                btn_iterar = st.button(
                    f"Ejecutar Calibración ({num_iter:,} Pruebas)",
                    type="primary",
                    width="stretch",
                    help=f"Evalúa {num_iter:,} combinaciones históricas ({pruebas_por_flor:,} por tipo de flor)."
                )
            with c_btn2:
                if st.button("Restablecer Valores", width="stretch"):
                    if os.path.exists("parametros_calibrados.json"):
                        os.remove("parametros_calibrados.json")
                    if 'res_opt' in st.session_state:
                        del st.session_state['res_opt']
                    st.toast("Parámetros restablecidos a valores estándar.")
                    st.rerun()

        # Ejecución de calibración
        if btn_iterar:
            with st.spinner(f"Analizando {num_iter:,} combinaciones históricas sobre datos de poscosecha..."):
                try:
                    df_target_wf = df_dl[df_dl['Estimado_Proyectado'] > 0]
                    if df_target_wf.empty:
                        df_target_wf = df_dl
                    else:
                        ult_sem_wf = df_target_wf['Semana'].max()
                        df_target_wf = df_target_wf[df_target_wf['Semana'] == ult_sem_wf]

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

            st.markdown("---")
            # Sub-Pestañas para evitar scroll parásito entre gráfico y tabla
            sub_conv_graf, sub_conv_tbl = st.tabs([
                f"Curvas de Convergencia ({tot_iter_ejecutada:,} Pruebas)",
                "Comparativo de Precisión por Variedad"
            ])

            with sub_conv_graf:
                flor_chart_sel = st.radio(
                    "Tipo de flor a visualizar:",
                    ["Todas las Flores (Comparativa)", "Cushion", "Daisy", "Novelty", "Toda la Finca"],
                    horizontal=True,
                    key="radio_flor_conv"
                )

                df_chart_source = df_iteraciones.copy()
                if flor_chart_sel != "Todas las Flores (Comparativa)":
                    fl_filter_name = "Global" if flor_chart_sel == "Toda la Finca" else flor_chart_sel
                    df_chart_source = df_chart_source[df_chart_source['Flor'] == fl_filter_name]

                chart_iter = alt.Chart(df_chart_source).mark_circle(size=70).encode(
                    x=alt.X('ponderacion_%:Q', title='Peso de Lotes Recientes (%)'),
                    y=alt.Y('wape_%:Q', title='Margen de Desviación WAPE (%)', scale=alt.Scale(zero=False)),
                    color=alt.Color('Flor:N', title='Tipo de Flor', scale=alt.Scale(
                        domain=['Cushion', 'Daisy', 'Novelty', 'Global'],
                        range=['#1E3A8A', '#3B82F6', '#0F766E', '#475569']
                    )),
                    tooltip=['Flor', 'iteracion', 'num_ciclos', 'ponderacion_%', 'wape_%', 'error_tallos']
                ).properties(height=320, title=f"Búsqueda del Menor Margen de Desviación ({flor_chart_sel})")

                st.altair_chart(chart_iter, width='stretch')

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

                c_tbld1, c_tbld2 = st.columns([3, 1], vertical_alignment="bottom")
                with c_tbld1:
                    st.markdown("##### Comparativo de Precisión por Variedad")
                    st.caption(f"Comparativo de precisión para {len(df_display_mejora)} variedades evaluadas.")
                with c_tbld2:
                    csv_mejora = df_display_mejora.to_csv(index=False).encode('utf-8-sig')
                    st.download_button(
                        "Descargar CSV",
                        data=csv_mejora,
                        file_name=f"Precision_Variedades_{datetime.date.today().strftime('%Y%m%d')}.csv",
                        mime="text/csv",
                        key="btn_dl_precision_ml"
                    )

                render_fiori_table_html(
                    df_display_mejora,
                    cols_order=[
                        "Flor", "Color", "Variedad", "Flor Real Poscosecha",
                        "Proyección Anterior", "Proyección Ajustada",
                        "Diferencia Anterior", "Diferencia Ajustada", "Tallos Ganados en Exactitud",
                        "Certeza Anterior (%)", "Certeza Ajustada (%)"
                    ],
                    numeric_cols=[
                        "Flor Real Poscosecha", "Proyección Anterior", "Proyección Ajustada",
                        "Diferencia Anterior", "Diferencia Ajustada", "Tallos Ganados en Exactitud"
                    ],
                    progress_cols=["Certeza Anterior (%)", "Certeza Ajustada (%)"],
                    format_dict={
                        "Flor Real Poscosecha": "{:,.0f}",
                        "Proyección Anterior": "{:,.0f}",
                        "Proyección Ajustada": "{:,.0f}",
                        "Diferencia Anterior": "{:+,.0f}",
                        "Diferencia Ajustada": "{:+,.0f}",
                        "Tallos Ganados en Exactitud": "{:+,.0f}"
                    },
                    highlight_dif=True,
                    max_height="280px"
                )

    # =========================================================================
    # TAB 2: DATA LAKE DE EJECUCIONES (WEBFLOWERS PER4)
    # =========================================================================
    with tab2:
        st.subheader("Historial de Recepciones Poscosecha (PER4 - Webflowers)")
        st.caption("Consolidado acumulativo de recepciones reales en poscosecha para seguimiento de cumplimiento y calibración continua.")

        render_fiori_kpi_cards([
            {
                "title": "Historial PER4",
                "value": f"{total_dl_reg:,}",
                "subvalue": "registros",
                "badge": "Data Lake",
                "badge_bg": "#F1F5F9",
                "badge_color": "#475569",
                "subtext": "Recepciones acumuladas en poscosecha"
            },
            {
                "title": "Semanas Acumuladas",
                "value": f"{len(semanas_dl)}",
                "subvalue": "semanas",
                "badge": f"S{ult_sem[-2:]}" if ult_sem != "N/A" else "N/A",
                "badge_bg": "#EFF6FF",
                "badge_color": "#1D4ED8",
                "subtext": f"Rango: {prim_sem} a {ult_sem}"
            },
            {
                "title": "Variedades Monitoreadas",
                "value": f"{vars_dl:,}",
                "subvalue": "variedades",
                "badge": "Catálogo",
                "badge_bg": "#ECFDF5",
                "badge_color": "#047857",
                "subtext": "En seguimiento de poscosecha"
            },
            {
                "title": "Última Actualización",
                "value": f"Semana S{ult_sem}",
                "badge": "Vigente",
                "badge_bg": "#FEF3C7",
                "badge_color": "#92400E",
                "subtext": "Reporte más reciente cargado"
            }
        ])

        # Zona de Carga e Integración Continua al Data Lake
        st.divider()
        st.markdown("##### Sincronización de Reportes PER4")
        st.caption("Carga un nuevo reporte PER4 de Webflowers para incorporar historial sin modificar semanas previas.")

        file_default = "ReporteEstimadosVSRecepcion.xls"
        if "ver_uploader_wf_lake" not in st.session_state:
            st.session_state["ver_uploader_wf_lake"] = 0
        if "flash_lake_success" in st.session_state:
            st.success(st.session_state.pop("flash_lake_success"))

        col_up1, col_up2 = st.columns([1.5, 1])
        with col_up1:
            archivo_subido = st.file_uploader(
                "Subir Reporte PER4 (.xls, .xlsx, .csv)",
                type=["xls", "xlsx", "csv"],
                key=f"uploader_wf_datalake_{st.session_state['ver_uploader_wf_lake']}",
                help="Sube el archivo descargado de Webflowers para sumarlo al histórico central."
            )
        with col_up2:
            st.markdown("**O sincronizar archivo local detectado:**")
            if os.path.exists(file_default):
                st.caption(f"Detectado: `{file_default}`")
                if st.button("Sincronizar archivo local ('ReporteEstimadosVSRecepcion.xls')", type="secondary", width="stretch"):
                    try:
                        df_wf_raw = parse_webflowers_report(file_default)
                        df_dl, count_new, sem_af = integrar_reporte_al_datalake(df_wf_raw, db)
                        st.session_state["flash_lake_success"] = f"Historial PER4 actualizado: {count_new} registros incorporados para la semana {sem_af}. Total: {len(df_dl):,}."
                        st.toast("Reporte PER4 integrado con éxito.")
                        st.rerun()
                    except Exception as e:
                        st.error(f"Error sincronizando archivo: {e}")

        if archivo_subido is not None:
            try:
                df_wf_raw = parse_webflowers_report(archivo_subido)
                df_dl, count_new, sem_af = integrar_reporte_al_datalake(df_wf_raw, db)
                st.session_state["ver_uploader_wf_lake"] += 1
                st.session_state["flash_lake_success"] = f"Reporte PER4 integrado: {count_new} registros incorporados para la semana {sem_af}. Total histórico: {len(df_dl):,}."
                st.toast("Reporte PER4 integrado al Data Lake.")
                st.rerun()
            except Exception as e:
                st.error(f"Error procesando archivo: {e}")

        # Selector de Semana y Nivel de Análisis
        st.divider()
        st.markdown("##### Cumplimiento Semanal")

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

        # KPIs de la semana activa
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

        # Detalle Semanal organizado en Sub-Pestañas para evitar scroll
        df_sem_display = df_sem_view.rename(columns={
            'Real_Recepcionado': 'Flor Real Poscosecha',
            'Estimado_Proyectado': 'Proyección Estimada',
            'Balance_%': 'Cumplimiento (%)',
            'Fecha_Registro': 'Fecha de Carga'
        })

        if tot_est_sem > 0:
            sub_per_graf, sub_per_tbl = st.tabs([
                f"Top 15 Variedades (Semana S{semana_activa})",
                f"Registros Detallados ({len(df_sem_display)} filas)"
            ])

            with sub_per_graf:
                df_chart_sem = df_sem_view.head(15).melt(
                    id_vars=['Variedad'],
                    value_vars=['Real_Recepcionado', 'Estimado_Proyectado'],
                    var_name='Tipo',
                    value_name='Tallos'
                )
                df_chart_sem['Tipo_Label'] = df_chart_sem['Tipo'].map({
                    'Real_Recepcionado': 'Flor Real Poscosecha',
                    'Estimado_Proyectado': 'Proyección Estimada'
                })

                chart_sem = alt.Chart(df_chart_sem).mark_bar().encode(
                    x=alt.X('Variedad:N', sort='-y', title='Variedad'),
                    y=alt.Y('Tallos:Q', title='Tallos'),
                    color=alt.Color('Tipo_Label:N', title='Categoría', scale=alt.Scale(
                        domain=['Flor Real Poscosecha', 'Proyección Estimada'],
                        range=['#3B82F6', '#1E293B']
                    )),
                    xOffset='Tipo_Label:N',
                    tooltip=['Variedad', 'Tipo_Label', 'Tallos']
                ).properties(height=320, title=f"Top 15 Variedades Semana S{semana_activa}: Real vs. Estimado")

                st.altair_chart(chart_sem, width='stretch')

            with sub_per_tbl:
                c_tblp1, c_tblp2 = st.columns([3, 1], vertical_alignment="bottom")
                with c_tblp1:
                    st.markdown(f"##### Registros Poscosecha Semana S{semana_activa}")
                    st.caption(f"Mostrando {len(df_sem_display)} registros en poscosecha para la semana seleccionada.")
                with c_tblp2:
                    csv_per_sem = df_sem_display.to_csv(index=False).encode('utf-8-sig')
                    st.download_button(
                        "Descargar CSV",
                        data=csv_per_sem,
                        file_name=f"PER4_Semana_S{semana_activa}.csv",
                        mime="text/csv",
                        key=f"btn_dl_sem_{semana_activa}"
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
                    max_height="280px"
                )
        else:
            c_tblp1, c_tblp2 = st.columns([3, 1], vertical_alignment="bottom")
            with c_tblp1:
                st.markdown(f"##### Registros Poscosecha Semana S{semana_activa}")
                st.caption(f"Mostrando {len(df_sem_display)} registros en poscosecha para la semana seleccionada.")
            with c_tblp2:
                csv_per_sem = df_sem_display.to_csv(index=False).encode('utf-8-sig')
                st.download_button(
                    "Descargar CSV",
                    data=csv_per_sem,
                    file_name=f"PER4_Semana_S{semana_activa}.csv",
                    mime="text/csv",
                    key=f"btn_dl_sem_{semana_activa}"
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
                max_height="280px"
            )

    # =========================================================================
    # TAB 3: TENDENCIAS HISTÓRICAS MULTI-CICLO (COMPARATIVO ENTRE AÑOS)
    # =========================================================================
    with tab3:
        st.subheader("Comparativo Histórico entre Años")
        st.caption("Evolución de tallos recepcionados en poscosecha semana a semana (ISO 1 a 52) entre años productivos.")

        # Preparación de datos interanuales desde el Data Lake actualizado
        df_dl_trend = df_dl.copy()
        df_dl_trend['Semana_Clean'] = df_dl_trend['Semana'].astype(str).str.replace(r'\.0$', '', regex=True).str.strip()
        df_dl_trend['Año'] = df_dl_trend['Semana_Clean'].str[:4]
        df_dl_trend['Semana_Num'] = pd.to_numeric(df_dl_trend['Semana_Clean'].str[4:], errors='coerce')
        df_dl_trend = df_dl_trend.dropna(subset=['Semana_Num', 'Año'])
        df_dl_trend['Semana_Num'] = df_dl_trend['Semana_Num'].astype(int)
        df_dl_trend = df_dl_trend[(df_dl_trend['Semana_Num'] >= 1) & (df_dl_trend['Semana_Num'] <= 53)]

        anios_detectados = sorted(df_dl_trend['Año'].unique())

        c_t1, c_t2 = st.columns([1.5, 1])
        with c_t1:
            flores_comp = ["Todas (Total Finca)"] + sorted(list(df_dl_trend['Flor'].dropna().unique()))
            flor_sel_comp = st.selectbox("Filtrar por Flor:", flores_comp, key="sel_flor_comp_tab3")
        with c_t2:
            st.caption(f"**Historial PER4:** {len(df_dl):,} registros acumulados.<br>**Años:** {', '.join(anios_detectados)} | **Última semana:** S{ult_sem}", unsafe_allow_html=True)

        if flor_sel_comp != "Todas (Total Finca)":
            df_dl_trend = df_dl_trend[df_dl_trend['Flor'] == flor_sel_comp]

        df_trend_comp = df_dl_trend.groupby(['Año', 'Semana_Num'])['Real_Recepcionado'].sum().reset_index()
        df_trend_comp = df_trend_comp.sort_values(by=['Año', 'Semana_Num'])
        df_trend_comp['Semana_Label'] = df_trend_comp['Semana_Num'].apply(lambda w: f"S{w:02d}")

        if not df_trend_comp.empty:
            paleta_anios = ['#1E3A8A', '#3B82F6', '#334155', '#0F766E', '#64748B']
            chart_trend = alt.Chart(df_trend_comp).mark_line(point=True).encode(
                x=alt.X(
                    'Semana_Num:Q',
                    title='Semana del Año (1 a 52)',
                    scale=alt.Scale(domain=[1, 52]),
                    axis=alt.Axis(tickCount=26, format='d')
                ),
                y=alt.Y(
                    'Real_Recepcionado:Q',
                    title='Tallos Recibidos en Poscosecha',
                    scale=alt.Scale(zero=False)
                ),
                color=alt.Color(
                    'Año:N',
                    title='Año',
                    scale=alt.Scale(range=paleta_anios[:len(anios_detectados)])
                ),
                tooltip=[
                    alt.Tooltip('Año:N', title='Año'),
                    alt.Tooltip('Semana_Label:N', title='Semana'),
                    alt.Tooltip('Real_Recepcionado:Q', title='Tallos en Poscosecha', format=',.0f')
                ]
            ).properties(
                height=360,
                title=f"Recepciones por Año: {', '.join(anios_detectados)} ({flor_sel_comp})"
            )

            st.altair_chart(chart_trend, width='stretch')

            # Matriz Comparativa Detallada Semana a Semana
            with st.expander("Ver Matriz Comparativa y Variaciones Interanuales", expanded=False):
                df_pivot_comp = df_trend_comp.pivot(index='Semana_Num', columns='Año', values='Real_Recepcionado').fillna(0)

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

                render_fiori_table_html(
                    df_pivot_display,
                    numeric_cols=[c for c in df_pivot_display.columns if c != "Semana"],
                    meta_cols=["Semana"],
                    format_dict=formato_cols_display,
                    highlight_pct=True,
                    max_height="280px"
                )
        else:
            st.info("No se encontraron registros de recepciones en el Data Lake para los filtros seleccionados.")
