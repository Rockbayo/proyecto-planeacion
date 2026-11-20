# -*- coding: utf-8 -*-
"""
Módulo: Balance de Oferta y Demanda S&OP (Arquitectura de 3 Tramos).
Diseño 100% SAP Fiori Horizon en Lenguaje Ciudadano:
1. Vista ejecutiva sin scroll parásito organizada en 4 pestañas de primer nivel:
   - Tab 1: Balance Semanal (3 Tramos)
   - Tab 2: Matriz por Tipo y Variedad
   - Tab 3: Diagnóstico de Brechas (SKU)
   - Tab 4: Plantillas Oficiales (PER13 / PER52)
2. Gráficas 100% nativas en Plotly con plantilla sop_mineral y paleta cromática de tramos S&OP.
3. Lectura SQLite-First para el Plan Maestro de Producción y plantillas oficiales.
"""

import os
import io
import json
import datetime
from datetime import date
import pandas as pd
import streamlit as st
import plotly.graph_objects as go
from sqlalchemy.orm import Session

from app.ui.styles import (
    render_fiori_table_html,
    render_fiori_kpi_cards,
    estilizar_figura_plotly,
    render_boton_exportar_erp
)
from app.services.forecast_service import isocalendar_to_string
from app.services.enraizamiento_service import sumar_semanas_iso
from app.services.calibracion_service import cargar_parametros_calibrados
from app.services.database_sync_service import obtener_plan_aprobado_df


@st.cache_data(ttl=600, show_spinner=False)
def obtener_forecast_3_tramos_cached(alpha=None, num_ciclos=None, params_json=None, horizonte_semanas=52):
    """Cache inteligente en memoria de alta velocidad (< 5ms) para el ForeCast de 3 Tramos."""
    from app.core.database import SessionLocal
    from app.services.mva_service import generar_forecast_3_tramos
    db_c = SessionLocal()
    try:
        params_dict = json.loads(params_json) if params_json else None
        return generar_forecast_3_tramos(
            db_c,
            alpha=alpha,
            num_ciclos=num_ciclos,
            params_por_flor=params_dict,
            horizonte_semanas=horizonte_semanas
        )
    finally:
        db_c.close()


def render_descarga_secuencial_js(archivos_dict: dict[str, bytes], key_prefix: str):
    """
    Descarga unificada en 1 solo botón principal con retraso escalonado (650 ms)
    anti-bloqueo de navegador, más expander para descarga individual de respaldo.
    """
    import base64
    import json
    import streamlit.components.v1 as components

    n_archivos = len(archivos_dict)
    c_btn_dl, c_btn_rst = st.columns([3, 1])

    with c_btn_rst:
        if st.button("Nueva Plantilla / Limpiar", key=f"btn_reset_{key_prefix}"):
            st.session_state[f"res_{key_prefix}_data"] = None
            st.session_state.pop(f"trigger_dl_{key_prefix}", None)
            st.rerun()

    with c_btn_dl:
        if st.button(
            f"Descargar Todas las Plantillas Diligenciadas ({n_archivos} archivos)",
            type="primary",
            key=f"btn_dl_all_{key_prefix}"
        ):
            st.session_state[f"trigger_dl_{key_prefix}"] = True

    if st.session_state.get(f"trigger_dl_{key_prefix}"):
        files_payload = []
        for fname, fbytes in archivos_dict.items():
            b64_str = base64.b64encode(fbytes).decode('utf-8')
            files_payload.append({"name": fname, "base64": b64_str})

        payload_json = json.dumps(files_payload)
        js_code = f"""
        <script>
            (function() {{
                const files = {payload_json};
                function b64toBlob(b64Data, contentType) {{
                    const byteCharacters = atob(b64Data);
                    const byteArrays = [];
                    for (let offset = 0; offset < byteCharacters.length; offset += 512) {{
                        const slice = byteCharacters.slice(offset, offset + 512);
                        const byteNumbers = new Array(slice.length);
                        for (let i = 0; i < slice.length; i++) {{
                            byteNumbers[i] = slice.charCodeAt(i);
                        }}
                        byteArrays.push(new Uint8Array(byteNumbers));
                    }}
                    return new Blob(byteArrays, {{type: contentType}});
                }}

                files.forEach((file, index) => {{
                    setTimeout(() => {{
                        try {{
                            const blob = b64toBlob(file.base64, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet');
                            const url = window.URL.createObjectURL(blob);
                            const a = document.createElement('a');
                            a.style.display = 'none';
                            a.href = url;
                            a.download = file.name;
                            document.body.appendChild(a);
                            a.click();
                            setTimeout(() => {{
                                document.body.removeChild(a);
                                window.URL.revokeObjectURL(url);
                            }}, 1500);
                        }} catch (err) {{
                            console.error("Error descargando " + file.name, err);
                        }}
                    }}, index * 650);
                }});
            }})();
        </script>
        """
        components.html(js_code, height=0)
        st.toast(f"Descargando {n_archivos} archivos secuencialmente (650 ms)...", icon=":material/download:")
        st.session_state[f"trigger_dl_{key_prefix}"] = False

    with st.expander("Descarga individual por archivo (Respaldo)", expanded=False):
        for fname, fbytes in archivos_dict.items():
            st.download_button(
                label=f"Descargar {fname} (Diligenciada)",
                data=fbytes,
                file_name=fname,
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                key=f"dl_ind_{key_prefix}_{fname}"
            )


def render_balance_sop_module(db: Session):
    """Renderiza el Módulo de Balance de Oferta y Demanda S&OP."""

    # 1. Selector de Horizonte S&OP
    semana_actual = isocalendar_to_string(date.today())
    semanas_disponibles = [sumar_semanas_iso(semana_actual, i) for i in range(53)]

    col_hzt1, col_hzt2 = st.columns([2, 2])
    with col_hzt1:
        vista = st.radio(
            "Selecciona el horizonte de proyección:",
            ["13 Semanas (PER13)", "52 Semanas (PER52)", "Personalizado"],
            index=0,
            horizontal=True,
            key="fc_vista_horizonte",
            help="Regla 1 S&OP (13 Semanas / Webflowers PER13): Cierre los Miércoles antes de las 12:00 m. Regla 2 S&OP (52 Semanas / Anual PER52): Carga los 4º Jueves de cada mes."
        )

    sem_desde = semana_actual
    if "13" in vista or "PER13" in vista:
        sem_hasta = sumar_semanas_iso(semana_actual, 13)
        lim_hz = 14
    elif "52" in vista or "PER52" in vista:
        sem_hasta = sumar_semanas_iso(semana_actual, 51)
        lim_hz = 52
    else:  # Personalizado
        with col_hzt2:
            col_p1, col_p2 = st.columns(2)
            sem_desde = col_p1.selectbox("Semana Desde:", semanas_disponibles, index=0)
            opciones_hasta = [s for s in semanas_disponibles if s >= sem_desde]
            idx_default = min(13, len(opciones_hasta) - 1)
            sem_hasta = col_p2.selectbox("Semana Hasta:", opciones_hasta, index=idx_default)
        lim_hz = 52

    # 2. Cargar parámetros biológicos y calcular Forecast de 3 Tramos
    params_cal = cargar_parametros_calibrados()
    params_flor_fc = params_cal.get('por_flor') if params_cal.get('fecha_calibracion') else None
    p_json = json.dumps(params_flor_fc, sort_keys=True) if params_flor_fc else None

    with st.spinner(f"Construyendo balance S&OP en 3 tramos ({vista})..."):
        df_forecast = obtener_forecast_3_tramos_cached(
            params_json=p_json,
            horizonte_semanas=lim_hz
        )

    if df_forecast.empty:
        st.warning("No hay datos suficientes para generar el balance de oferta.")
        return

    if "flash_snap_per4" in st.session_state:
        st.success(st.session_state.pop("flash_snap_per4"))

    # Barra discreta de herramientas S&OP: Congelar Foto PER4 (W+4) y Gobernanza S&OP
    from app.services.recepcion_diaria_service import obtener_estado_gobernanza_snapshot
    gov_snap = obtener_estado_gobernanza_snapshot(semana_corte=semana_actual, db=db)
    b_txt_m3 = gov_snap.get("badge_texto", "Provisional")
    b_tipo_m3 = gov_snap.get("badge_tipo", "warning")
    b_col_m3 = "#166534" if b_tipo_m3 == "success" else "#B45309"
    b_bg_m3 = "#DCFCE7" if b_tipo_m3 == "success" else "#FEF3C7"
    b_bor_m3 = "#86EFAC" if b_tipo_m3 == "success" else "#FDE68A"

    c_tool_left, c_tool_right = st.columns([3.5, 1.5], vertical_alignment="center")
    with c_tool_left:
        st.markdown(
            f"""
            <div style="display: flex; align-items: center; gap: 8px;">
                <span style="font-size: 0.80rem; font-weight: 600; color: var(--text-primary);">Gobernanza W+4 ({semana_actual}):</span>
                <span style="font-size: 0.76rem; font-weight: 700; color: {b_col_m3}; background: {b_bg_m3}; border: 1px solid {b_bor_m3}; padding: 2px 7px; border-radius: 4px;">{b_txt_m3}</span>
                <span style="font-size: 0.72rem; color: var(--text-secondary);">{gov_snap.get('descripcion', '')}</span>
            </div>
            """,
            unsafe_allow_html=True
        )

    with c_tool_right:
        if st.button(
            "Congelar Foto PER4 (W+4)",
            type="secondary",
            use_container_width=True,
            key="btn_congelar_foto_per4_m03",
            help="Congela la foto oficial de la proyección a 4 semanas (W+4) en SQLite para auditoría de exactitud PER4."
        ):
            from app.services.recepcion_diaria_service import registrar_snapshot_per4
            try:
                res_snap = registrar_snapshot_per4(semana_corte=semana_actual, df_forecast=df_forecast, origen="M03_BOTON_MANUAL", db=db)
                if res_snap["status"] == "success":
                    st.session_state["flash_snap_per4"] = res_snap["mensaje"]
                    st.toast(res_snap["mensaje"])
                    st.rerun()
                else:
                    st.warning(res_snap["mensaje"])
            except Exception as e_snap:
                st.error(f"Bloqueo de Gobernanza: {e_snap}")

    # Definir semanas operativas a evaluar en el horizonte
    semanas_cols = sorted([col for col in df_forecast.columns if str(col).startswith('202')])
    if "13" in vista or "PER13" in vista:
        semanas_futuras = [s for s in semanas_cols if s >= semana_actual][:14]
    elif "52" in vista or "PER52" in vista:
        semanas_futuras = [s for s in semanas_cols if s >= semana_actual][:52]
    else:
        semanas_futuras = [s for s in semanas_cols if sem_desde <= s <= sem_hasta]

    if not semanas_futuras:
        st.info("No se encontraron semanas proyectadas dentro del rango seleccionado.")
        return

    # 3. Cargar Plan Maestro de Producción Aprobado (Demanda Comercial) - SSOT Unificada M01/M03
    from app.services.balance_service import obtener_serie_plan_maestro_52w
    plan_series_cap = pd.Series(0.0, index=semanas_futuras)
    df_plan_app = pd.DataFrame()

    try:
        df_plan_app = obtener_plan_aprobado_df(db)
        plan_res = obtener_serie_plan_maestro_52w(db, semanas_futuras, df_plan=df_plan_app)
        plan_series_cap = plan_res["serie_plan"]
        if not plan_res["df_plan_clean"].empty:
            df_plan_app = plan_res["df_plan_clean"]
            df_plan_app["Semana"] = df_plan_app["Semana_str"]
    except Exception as e:
        st.warning(f"No se pudo leer el Plan Aprobado desde SQLite: {e}")

    # 4. Totales Consolidados y KPIs
    fc_agrupado = df_forecast[semanas_futuras].sum()
    tot_fc = float(fc_agrupado.sum())
    tot_plan = float(plan_series_cap.sum())
    brecha_tot = tot_fc - tot_plan
    cumpl_global = (tot_fc / tot_plan * 100.0) if tot_plan > 0 else 100.0

    bg_dif = "#ECFDF5" if brecha_tot >= 0 else "#FEF2F2"
    col_dif = "#047857" if brecha_tot >= 0 else "#DC2626"
    lbl_dif = "Superávit (+)" if brecha_tot >= 0 else "Déficit (-)"
    txt_foot_dif = "Excedente vs Plan" if brecha_tot >= 0 else "Faltante vs Plan"

    bg_cov = "#ECFDF5" if cumpl_global >= 95 else ("#FFFBEB" if cumpl_global >= 85 else "#FEF2F2")
    col_cov = "#047857" if cumpl_global >= 95 else ("#D97706" if cumpl_global >= 85 else "#DC2626")
    lbl_cov = "En Meta" if cumpl_global >= 95 else ("Atención" if cumpl_global >= 85 else "Crítico")

    # Aclaración exacta del badge de semanas en KPI 1
    if "13" in vista or "PER13" in vista:
        badge_kpi1 = f"14 Semanas (S{semanas_futuras[0]} a S{semanas_futuras[-1]})"
    elif "52" in vista or "PER52" in vista:
        badge_kpi1 = f"52 Semanas (S{semanas_futuras[0]} a S{semanas_futuras[-1]})"
    else:
        badge_kpi1 = f"{len(semanas_futuras)} Semanas (S{semanas_futuras[0]} a S{semanas_futuras[-1]})"

    render_fiori_kpi_cards([
        {
            "title": "Oferta de Cosecha",
            "value": f"{tot_fc:,.0f}",
            "subvalue": "tallos",
            "badge": badge_kpi1,
            "badge_bg": "#ECFDF5",
            "badge_color": "#047857",
            "subtext": "Proyección biológica en 3 tramos"
        },
        {
            "title": "Plan Maestro de Producción",
            "value": f"{tot_plan:,.0f}",
            "subvalue": "tallos",
            "badge": "Plan Aprobado",
            "badge_bg": "#EFF6FF",
            "badge_color": "#1D4ED8",
            "subtext": "Meta acordada en Plan de Producción"
        },
        {
            "title": "Diferencia Neta",
            "value": f'<span style="color: {col_dif}; font-weight: 700;">{brecha_tot:+,.0f}</span>',
            "subvalue": "tallos",
            "badge": lbl_dif,
            "badge_bg": bg_dif,
            "badge_color": col_dif,
            "subtext": txt_foot_dif
        },
        {
            "title": "Nivel de Cobertura",
            "value": f'<span style="color: {col_cov}; font-weight: 700;">{cumpl_global:.1f}%</span>',
            "subvalue": "cobertura",
            "badge": lbl_cov,
            "badge_bg": bg_cov,
            "badge_color": col_cov,
            "subtext": "Alineación Oferta vs Plan de Producción"
        }
    ], margin="2px 0 6px 0")

    # Identificación de tramos
    tramos_meta = getattr(df_forecast, 'attrs', {}).get('tramos', {})
    all_t1 = tramos_meta.get('sems_t1', [])
    all_t2 = tramos_meta.get('sems_t2', [])
    all_t3 = tramos_meta.get('sems_t3', [])

    cfg_t1 = [s for s in all_t1 if s in semanas_futuras]
    cfg_t2 = [s for s in all_t2 if s in semanas_futuras]
    cfg_t3 = [s for s in all_t3 if s in semanas_futuras]

    if not all_t1 and not all_t2 and not all_t3:
        lim1 = min(10, len(semanas_futuras))
        cfg_t1 = semanas_futuras[:lim1]
        lim2 = min(14, len(semanas_futuras)) if len(semanas_futuras) > 10 else lim1
        cfg_t2 = semanas_futuras[lim1:lim2]
        cfg_t3 = semanas_futuras[lim2:]

    # Eje X con prefijo 'S' estandarizado
    semanas_display = [f"S{s}" if not str(s).startswith("S") else str(s) for s in semanas_futuras]
    sem_to_display = {s: f"S{s}" if not str(s).startswith("S") else str(s) for s in semanas_futuras}

    # 5. ESTRUCTURA EN 4 PESTAÑAS PRINCIPALES DE PRIMER NIVEL
    tab_balance, tab_matriz, tab_brechas, tab_plantillas = st.tabs([
        "Balance Semanal (3 Tramos)",
        "Matriz por Tipo y Variedad",
        "Diagnóstico de Brechas (SKU)",
        "Plantillas Oficiales (PER13 / PER52)"
    ])

    # =========================================================================
    # PESTAÑA 1: BALANCE SEMANAL (3 TRAMOS)
    # =========================================================================
    with tab_balance:
        c_title_bal, c_chk_ml = st.columns([2.2, 1.8], vertical_alignment="center")
        with c_title_bal:
            st.markdown("##### Proyección S&OP Consolidada (3 Tramos)")
        with c_chk_ml:
            mostrar_ml_overlay = st.checkbox(
                "Superponer Proyección Híbrida ML y Banda de Riesgo (P10–P90)",
                value=False,
                key="chk_ml_overlay_sop",
                help="Superpone el pronóstico central ML (P50) y el intervalo de confianza agroclimático P10–P90 sobre las 13 semanas proyectadas."
            )

        # Gráfica Plotly en Paleta Mineral sop_mineral con leyenda superior izquierda
        fig_fc = go.Figure()

        # Referencia: Plan Maestro Aprobado (Grafito Profundo #0F172A)
        y_plan_vals = [plan_series_cap.get(s, 0.0) for s in semanas_futuras]
        fig_fc.add_trace(go.Scatter(
            x=semanas_display,
            y=y_plan_vals,
            mode='lines+markers',
            name="Plan Maestro (Demanda)",
            legendrank=4,
            line=dict(color='#0F172A', width=2.5, dash='dash'),
            marker=dict(size=5, color='#0F172A', symbol='circle'),
            fill='tozeroy',
            fillcolor='rgba(15, 23, 42, 0.04)',
            hovertemplate="<b>%{x}</b><br>Plan Maestro Aprobado: %{y:,.0f} tallos<extra></extra>"
        ))

        # Tramo 1: Inventario Vivo en Suelo (Verde Esmeralda Agronómico #1F7A63)
        if cfg_t1:
            x_t1_disp = [sem_to_display[s] for s in cfg_t1]
            y_t1 = [fc_agrupado.get(s, 0) for s in cfg_t1]
            t1_name = f"1. Suelo ({x_t1_disp[0]} a {x_t1_disp[-1]})"
            fig_fc.add_trace(go.Scatter(
                x=x_t1_disp,
                y=y_t1,
                mode='lines+markers',
                name=t1_name,
                legendrank=1,
                line=dict(color='#1F7A63', width=2.5),
                marker=dict(size=6, symbol='circle', color='#1F7A63', line=dict(width=1, color='#FFFFFF')),
                hovertemplate="<b>%{x}</b><br>Inventario Vivo en Suelo: %{y:,.0f} tallos<extra></extra>"
            ))

        # Tramo 2: Enraizamiento Ejecutado (Cobre Tostado #B45309)
        if cfg_t2:
            pts_t2 = ([cfg_t1[-1]] if cfg_t1 else []) + cfg_t2
            x_t2_disp = [sem_to_display[s] for s in pts_t2]
            y_t2 = [fc_agrupado.get(s, 0) for s in pts_t2]
            t2_name = f"2. Enraizamiento ({sem_to_display[cfg_t2[0]]} a {sem_to_display[cfg_t2[-1]]})"
            fig_fc.add_trace(go.Scatter(
                x=x_t2_disp,
                y=y_t2,
                mode='lines+markers',
                name=t2_name,
                legendrank=2,
                line=dict(color='#B45309', width=2.5),
                marker=dict(size=7, symbol='diamond', color='#B45309', line=dict(width=1, color='#FFFFFF')),
                hovertemplate="<b>%{x}</b><br>Enraizamiento Ejecutado: %{y:,.0f} tallos<extra></extra>"
            ))

        # Tramo 3: Pedido Consolidado MVA (Azul Acero Corporativo #2B5B84)
        if cfg_t3:
            last_pt = cfg_t2[-1] if cfg_t2 else (cfg_t1[-1] if cfg_t1 else None)
            pts_t3 = ([last_pt] if last_pt else []) + cfg_t3
            x_t3_disp = [sem_to_display[s] for s in pts_t3]
            y_t3 = [fc_agrupado.get(s, 0) for s in pts_t3]
            t3_name = f"3. Pedido MVA ({sem_to_display[cfg_t3[0]]}+)"
            fig_fc.add_trace(go.Scatter(
                x=x_t3_disp,
                y=y_t3,
                mode='lines+markers',
                name=t3_name,
                legendrank=3,
                line=dict(color='#2B5B84', width=2.5),
                marker=dict(size=6, symbol='circle', color='#2B5B84', line=dict(width=1, color='#FFFFFF')),
                hovertemplate="<b>%{x}</b><br>Pedido Consolidado MVA: %{y:,.0f} tallos<extra></extra>"
            ))

        # Líneas verticales sutiles en los empalmes
        if cfg_t1 and (cfg_t2 or cfg_t3) and cfg_t1[-1] in semanas_futuras:
            idx_t1 = semanas_futuras.index(cfg_t1[-1])
            fig_fc.add_vline(x=idx_t1, line_dash='dot', line_color='#94A3B8', opacity=0.5)

        if cfg_t2 and cfg_t3 and cfg_t2[-1] in semanas_futuras:
            idx_t2 = semanas_futuras.index(cfg_t2[-1])
            fig_fc.add_vline(x=idx_t2, line_dash='dot', line_color='#94A3B8', opacity=0.5)

        # Superposición de Proyección Híbrida ML y Banda de Riesgo P10-P90 (Fase 3.0 — Etapa 2)
        if mostrar_ml_overlay:
            try:
                from app.services.ml_forecast_service import obtener_predicciones_hibridas_ml
                df_ml_pred = obtener_predicciones_hibridas_ml(db)
                if not df_ml_pred.empty:
                    ml_grp = df_ml_pred.groupby('semana_iso').agg({
                        'tallos_ml_p50': 'sum',
                        'tallos_ml_p10': 'sum',
                        'tallos_ml_p90': 'sum'
                    }).reset_index()

                    ml_map_p50 = {r['semana_iso']: r['tallos_ml_p50'] for r in ml_grp.to_dict(orient='records')}
                    ml_map_p10 = {r['semana_iso']: r['tallos_ml_p10'] for r in ml_grp.to_dict(orient='records')}
                    ml_map_p90 = {r['semana_iso']: r['tallos_ml_p90'] for r in ml_grp.to_dict(orient='records')}

                    sems_ml_target = [s for s in semanas_futuras if (f"S{s}" in ml_map_p50 or str(s) in ml_map_p50)][:13]
                    if sems_ml_target:
                        x_ml_disp = [sem_to_display[s] for s in sems_ml_target]
                        y_p50 = [ml_map_p50.get(f"S{s}", ml_map_p50.get(str(s), 0)) for s in sems_ml_target]
                        y_p10 = [ml_map_p10.get(f"S{s}", ml_map_p10.get(str(s), 0)) for s in sems_ml_target]
                        y_p90 = [ml_map_p90.get(f"S{s}", ml_map_p90.get(str(s), 0)) for s in sems_ml_target]

                        # Banda superior P90 (línea invisible de referencia)
                        fig_fc.add_trace(go.Scatter(
                            x=x_ml_disp,
                            y=y_p90,
                            mode='lines',
                            line=dict(width=0),
                            showlegend=False,
                            hoverinfo='skip'
                        ))
                        # Banda inferior P10 sombreada con fill='tonexty'
                        fig_fc.add_trace(go.Scatter(
                            x=x_ml_disp,
                            y=y_p10,
                            mode='lines',
                            line=dict(width=0),
                            fill='tonexty',
                            fillcolor='rgba(99, 102, 241, 0.15)',
                            name="Banda de Riesgo ML (P10–P90)",
                            legendrank=5,
                            hovertemplate="<b>%{x}</b><br>Banda Riesgo P10–P90: %{y:,.0f} tallos<extra></extra>"
                        ))
                        # Línea punteada central P50
                        fig_fc.add_trace(go.Scatter(
                            x=x_ml_disp,
                            y=y_p50,
                            mode='lines+markers',
                            name="ML Híbrido (P50)",
                            legendrank=6,
                            line=dict(color='#6366F1', width=2.5, dash='dot'),
                            marker=dict(size=6, symbol='diamond', color='#6366F1', line=dict(width=1, color='#FFFFFF')),
                            hovertemplate="<b>%{x}</b><br>ML Híbrido Central (P50): %{y:,.0f} tallos<extra></extra>"
                        ))
            except Exception as e_ml_plot:
                logger.warning(f"Error superponiendo ML en gráfico M03: {e_ml_plot}")

        # Aplicar plantilla mineral sop_mineral + estilo IBCS ANTES de fijar márgenes exactos (l=92, r=78)
        from app.ui.theme_ibcs import (
            crear_variance_pin_chart,
            crear_heatmap_cobertura_ibcs,
            aplicar_estilo_ibcs,
            get_current_theme
        )
        fig_fc = estilizar_figura_plotly(fig_fc)
        fig_fc = aplicar_estilo_ibcs(fig_fc)
        x_range_m03 = [-0.5, max(0.5, len(semanas_display) - 0.5)]
        fig_fc.update_layout(
            hovermode="x unified",
            height=415,
            margin=dict(l=92, r=78, t=42, b=35),
            legend=dict(
                orientation="h",
                yanchor="bottom",
                y=1.10,
                xanchor="left",
                x=0,
                bgcolor="rgba(255,255,255,0.85)",
                font=dict(size=10.5, color='#334155')
            ),
            xaxis=dict(
                type='category',
                categoryorder='array',
                categoryarray=semanas_display,
                range=x_range_m03,
                title="Semana Operativa",
                tickangle=-45,
                showgrid=True,
                gridcolor='#E2E8F0',
                griddash='dot'
            ),
            yaxis=dict(
                title="Tallos Proyectados",
                automargin=False,
                showgrid=True,
                gridcolor='#E2E8F0',
                griddash='dot'
            )
        )
        st.plotly_chart(fig_fc, width='stretch', config={'displayModeBar': 'hover', 'displaylogo': False})

        # Matriz de Balance Semanal Transpuesta con Toolbar Fiori y congelación IBCS
        fila_oferta = [fc_agrupado.get(s, 0) for s in semanas_futuras]
        fila_demanda = [plan_series_cap.get(s, 0) for s in semanas_futuras]
        fila_dif = [o - d for o, d in zip(fila_oferta, fila_demanda)]
        fila_cumpl = [(o / d * 100) if d > 0 else (100.0 if o > 0 else 0.0) for o, d in zip(fila_oferta, fila_demanda)]

        # 1. Subgráfico Sincronizado de Alfileres de Varianza (IBCS Variance Pins)
        fig_pins_m03 = crear_variance_pin_chart(
            semanas=semanas_display,
            varianza_tallos=fila_dif,
            titulo="Brecha Semanal Neta vs. Plan Maestro (IBCS Variance Pins)",
            height=190,
            theme=get_current_theme()
        )
        fig_pins_m03.update_layout(
            margin=dict(l=92, r=78, t=35, b=35),
            xaxis=dict(
                type='category',
                categoryorder='array',
                categoryarray=semanas_display,
                range=x_range_m03,
                title="Semana ISO",
                tickangle=-45,
            ),
            yaxis=dict(title="Variación", automargin=False)
        )
        st.plotly_chart(fig_pins_m03, width='stretch', config={'displayModeBar': False})

        # Separación limpia entre visuales
        st.markdown('<div style="margin-top: 12px;"></div>', unsafe_allow_html=True)

        # 2. Heatmap de Riesgo Comercial por Excepción (Semana x Tipo de Flor) — Mismo vector exacto de semanas
        from app.services.dashboard_service import obtener_matriz_cobertura_y_brecha_ssot
        sems_eval_heat = semanas_futuras
        titulo_heat = f"Matriz de Riesgo Comercial — {len(semanas_futuras)} Semanas (S{semanas_futuras[0]}–S{semanas_futuras[-1]}) (% Cobertura × Tipo de Flor)"

        df_heat_data, _ = obtener_matriz_cobertura_y_brecha_ssot(
            df_fc=df_forecast,
            df_plan=df_plan_app,
            semanas=sems_eval_heat,
            max_semanas=None
        )

        fig_heat_m03 = crear_heatmap_cobertura_ibcs(
            df_cobertura=df_heat_data,
            titulo=titulo_heat,
            height=240,
            theme=get_current_theme()
        )
        fig_heat_m03.update_layout(
            margin=dict(l=92, r=78, t=54, b=35),
            xaxis=dict(
                type='category',
                categoryorder='array',
                categoryarray=semanas_display,
                range=x_range_m03,
                tickangle=-45,
                dtick=1,
            ),
            yaxis=dict(autorange="reversed", automargin=False)
        )
        st.plotly_chart(fig_heat_m03, width='stretch', config={'displayModeBar': False})

        tot_o = sum(fila_oferta)
        tot_d = sum(fila_demanda)
        tot_dif = tot_o - tot_d
        tot_c = (tot_o / tot_d * 100) if tot_d > 0 else 100.0

        c_tb1_title, c_tb1_btn = st.columns([3.8, 1.2])
        with c_tb1_title:
            st.markdown("##### Matriz de Balance Semanal Transpuesta", help="Comparativa semanal en filas con totales consolidados y brechas resaltadas.")
        with c_tb1_btn:
            df_export_bal = pd.DataFrame({
                "Semana": [sem_to_display[s] for s in semanas_futuras],
                "Oferta Biológica (Tallos)": fila_oferta,
                "Plan Maestro (Tallos)": fila_demanda,
                "Diferencia (Tallos)": fila_dif,
                "% Cumplimiento": fila_cumpl
            })
            render_boton_exportar_erp(
                df=df_export_bal,
                titulo=f"Matriz de Balance Semanal Transpuesta ({vista})",
                filename_base=f"Balance_Semanal_SOP_{vista.replace(' ', '_')}",
                key="btn_erp_bal_sem",
                sheet_name="Balance_SOP"
            )

        # Renderizado HTML Fiori con columnas Concepto (92px) y TOTAL (78px) alineadas a las gráficas
        tbl_layout = "table-layout: fixed; width: 100%;" if len(semanas_futuras) <= 20 else "width: 100%;"
        w_col_sem = "box-sizing: border-box;" if len(semanas_futuras) <= 20 else "min-width: 68px; box-sizing: border-box;"
        html_bal = []
        html_bal.append(
            '<div class="fiori-table-container fiori-table-wrapper fiori-table-short" '
            'style="height: auto !important; max-height: 480px !important; min-height: 0 !important; '
            'overflow-y: visible !important; overflow-x: auto !important; padding: 0 !important; '
            'margin: 0 0 0.25rem 0 !important; position: relative !important; overscroll-behavior: contain !important;">'
            f'<table class="fiori-table fiori-table-aligned" style="{tbl_layout} border-collapse: separate !important; border-spacing: 0 !important; '
            'height: auto !important; min-height: 0 !important; margin: 0 !important; padding: 0 !important;">'
            '<thead><tr>'
            '<th style="width: 92px; min-width: 92px; max-width: 92px; box-sizing: border-box; padding: 7px 6px; text-align: left; font-weight: 700; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; '
            'border-top: 3px solid transparent; position: sticky; left: 0; top: 0px !important; z-index: 30 !important; '
            'background-color: #F8FAFC !important; box-shadow: inset 0 1px 0 #CBD5E1, 1px 2px 0 #CBD5E1 !important;">CONCEPTO</th>'
        )
        for sem in semanas_futuras:
            sem_lbl = sem_to_display[sem]
            if sem in cfg_t1:
                th_border = "border-top: 3px solid #0F766E;"
            elif sem in cfg_t2:
                th_border = "border-top: 3px solid #B45309;"
            else:
                th_border = "border-top: 3px solid #1E40AF;"
            html_bal.append(f'<th class="th-sem-aligned" style="{w_col_sem} padding: 7px 4px; text-align: center; font-weight: 700; font-size: 11px; white-space: nowrap; {th_border} position: sticky; top: 0px !important; z-index: 20 !important; background-color: #F8FAFC !important; box-shadow: inset 0 1px 0 #CBD5E1, 0 2px 0 #CBD5E1 !important;">{sem_lbl}</th>')
        html_bal.append('<th class="th-total" style="width: 78px; min-width: 78px; max-width: 78px; box-sizing: border-box; padding: 7px 6px; text-align: right; font-weight: 800; white-space: nowrap; border-top: 3px solid var(--border-medium); position: sticky; right: 0; top: 0px !important; z-index: 30 !important; background-color: #E2E8F0 !important; border-left: 2px solid #CBD5E1; box-shadow: inset 0 1px 0 #CBD5E1, -1px 2px 0 #CBD5E1 !important;">TOTAL</th>')
        html_bal.append('</tr></thead><tbody>')

        # Fila 1: Oferta
        html_bal.append('<tr style="background: var(--bg-surface); border-bottom: 1px solid var(--border-subtle);">'
                        '<td title="Oferta de Cosecha (Tallos)" style="width: 92px; min-width: 92px; max-width: 92px; box-sizing: border-box; overflow: hidden; text-overflow: ellipsis; position: sticky; left: 0; z-index: 5; background: var(--bg-surface) !important; box-shadow: 1px 0 0 #CBD5E1; padding: 6px 6px; font-weight: 600; font-size: 11px; color: var(--text-primary); white-space: nowrap;">Oferta</td>')
        for val in fila_oferta:
            html_bal.append(f'<td style="{w_col_sem} padding: 6px 4px; text-align: center; font-size: 11px; color: #1E293B; font-weight: 600; font-variant-numeric: tabular-nums; white-space: nowrap;">{val:,.0f}</td>')
        html_bal.append(f'<td style="width: 78px; min-width: 78px; max-width: 78px; box-sizing: border-box; position: sticky; right: 0; z-index: 5; background: #F8FAFC !important; border-left: 2px solid #CBD5E1; box-shadow: -1px 0 0 #CBD5E1; padding: 6px 6px; text-align: right; font-size: 11px; color: #1E293B; font-weight: 700; font-variant-numeric: tabular-nums; white-space: nowrap;">{tot_o:,.0f}</td></tr>')

        # Fila 2: Plan
        html_bal.append('<tr style="background: var(--bg-subtle); border-bottom: 1px solid var(--border-subtle);">'
                        '<td title="Plan Maestro de Producción (Tallos)" style="width: 92px; min-width: 92px; max-width: 92px; box-sizing: border-box; overflow: hidden; text-overflow: ellipsis; position: sticky; left: 0; z-index: 5; background: var(--bg-subtle) !important; box-shadow: 1px 0 0 #CBD5E1; padding: 6px 6px; font-weight: 600; font-size: 11px; color: var(--text-primary); white-space: nowrap;">Plan Maestro</td>')
        for val in fila_demanda:
            html_bal.append(f'<td style="{w_col_sem} padding: 6px 4px; text-align: center; font-size: 11px; color: #0F172A; font-weight: 600; font-variant-numeric: tabular-nums; white-space: nowrap;">{val:,.0f}</td>')
        html_bal.append(f'<td style="width: 78px; min-width: 78px; max-width: 78px; box-sizing: border-box; position: sticky; right: 0; z-index: 5; background: #F8FAFC !important; border-left: 2px solid #CBD5E1; box-shadow: -1px 0 0 #CBD5E1; padding: 6px 6px; text-align: right; font-size: 11px; color: #0F172A; font-weight: 700; font-variant-numeric: tabular-nums; white-space: nowrap;">{tot_d:,.0f}</td></tr>')

        # Fila 3: Diferencia
        html_bal.append('<tr style="background: var(--bg-surface); border-bottom: 1px solid var(--border-subtle);">'
                        '<td title="Diferencia / Brecha (Tallos)" style="width: 92px; min-width: 92px; max-width: 92px; box-sizing: border-box; overflow: hidden; text-overflow: ellipsis; position: sticky; left: 0; z-index: 5; background: var(--bg-surface) !important; box-shadow: 1px 0 0 #CBD5E1; padding: 6px 6px; font-weight: 600; font-size: 11px; color: var(--text-primary); white-space: nowrap;">Brecha (Tallos)</td>')
        for val in fila_dif:
            c_dif = "#DC2626" if val < 0 else ("#047857" if val > 0 else "#64748B")
            bg_c = "background-color: #FEF2F2;" if val < 0 else ("background-color: #ECFDF5;" if val > 0 else "")
            html_bal.append(f'<td style="{w_col_sem} padding: 6px 4px; text-align: center; font-size: 11px; color: {c_dif}; {bg_c} font-weight: 600; font-variant-numeric: tabular-nums; white-space: nowrap;">{val:+,.0f}</td>')
        tot_c_dif = "#DC2626" if tot_dif < 0 else ("#047857" if tot_dif > 0 else "#64748B")
        tot_bg_dif = "#FEF2F2" if tot_dif < 0 else ("#ECFDF5" if tot_dif > 0 else "var(--bg-subtle)")
        html_bal.append(f'<td style="width: 78px; min-width: 78px; max-width: 78px; box-sizing: border-box; position: sticky; right: 0; z-index: 5; background: {tot_bg_dif} !important; border-left: 2px solid #CBD5E1; box-shadow: -1px 0 0 #CBD5E1; padding: 6px 6px; text-align: right; font-size: 11px; color: {tot_c_dif}; font-weight: 700; font-variant-numeric: tabular-nums; white-space: nowrap;">{tot_dif:+,.0f}</td></tr>')

        # Fila 4: % Cumplimiento
        html_bal.append('<tr style="background: var(--bg-subtle); border-bottom: 2px solid var(--border-medium);">'
                        '<td title="% Cumplimiento" style="width: 92px; min-width: 92px; max-width: 92px; box-sizing: border-box; overflow: hidden; text-overflow: ellipsis; position: sticky; left: 0; z-index: 5; background: var(--bg-subtle) !important; box-shadow: 1px 0 0 #CBD5E1; padding: 6px 6px; font-weight: 600; font-size: 11px; color: var(--text-primary); white-space: nowrap;">% Cumpl.</td>')
        for val in fila_cumpl:
            col_p = "#047857" if val >= 95 else ("#D97706" if val >= 85 else "#DC2626")
            html_bal.append(f'<td style="{w_col_sem} padding: 6px 4px; text-align: center; font-size: 11px; color: {col_p}; font-weight: 600; font-variant-numeric: tabular-nums; white-space: nowrap;">{val:.1f}%</td>')
        tot_col_p = "#047857" if tot_c >= 95 else ("#D97706" if tot_c >= 85 else "#DC2626")
        html_bal.append(f'<td style="width: 78px; min-width: 78px; max-width: 78px; box-sizing: border-box; position: sticky; right: 0; z-index: 5; background: #EFF6FF !important; border-left: 2px solid #CBD5E1; box-shadow: -1px 0 0 #CBD5E1; padding: 6px 6px; text-align: right; font-size: 11px; color: {tot_col_p}; font-weight: 700; font-variant-numeric: tabular-nums; white-space: nowrap;">{tot_c:.1f}%</td></tr>')

        html_bal.append('</tbody></table></div>')
        st.html("".join(html_bal))

    # =========================================================================
    # PESTAÑA 2: MATRIZ POR TIPO Y VARIEDAD
    # =========================================================================
    with tab_matriz:
        is_52 = ("52" in vista or "PER52" in vista)

        df_fc_matrix = df_forecast.copy()
        df_fc_matrix['TOTAL'] = df_fc_matrix[semanas_futuras].sum(axis=1) if semanas_futuras else 0
        df_fc_matrix = df_fc_matrix[df_fc_matrix['TOTAL'] > 0]

        # Renombrar columnas con prefijo 'S'
        col_rename_dict = {s: sem_to_display[s] for s in semanas_futuras}
        semanas_display_cols = [sem_to_display[s] for s in semanas_futuras]

        resumen_flor = df_fc_matrix.groupby('Flor')[semanas_futuras + ['TOTAL']].sum().reset_index()
        resumen_flor_display = resumen_flor.rename(columns=col_rename_dict)

        total_row_flor = pd.DataFrame(resumen_flor_display[semanas_display_cols + ['TOTAL']].sum()).T
        total_row_flor['Flor'] = 'TOTAL GENERAL'
        resumen_flor_final = pd.concat([resumen_flor_display, total_row_flor], ignore_index=True)

        c_tb1_title, c_tb1_btn = st.columns([3.8, 1.2], vertical_alignment="bottom")
        with c_tb1_title:
            st.markdown("##### Resumen Total por Tipo de Flor", help="Consolidado macro de oferta proyectada por tipo de flor.")
        with c_tb1_btn:
            render_boton_exportar_erp(
                df=resumen_flor_final,
                titulo=f"Resumen Total por Tipo de Flor ({vista})",
                filename_base=f"Resumen_Flor_SOP_{vista.replace(' ', '_')}",
                key="btn_erp_resumen_flor",
                sheet_name="Resumen_Flor"
            )

        render_fiori_table_html(
            resumen_flor_final,
            cols_order=['Flor'] + semanas_display_cols + ['TOTAL'],
            numeric_cols=semanas_display_cols + ['TOTAL'],
            total_col="TOTAL",
            total_row_val="TOTAL GENERAL",
            total_row_col="Flor",
            max_height=None,
            freeze_first_col=is_52,
            freeze_last_col=is_52
        )

        cols_num = semanas_futuras + ['TOTAL']
        total_row_var = pd.DataFrame(df_fc_matrix[cols_num].sum()).T
        for col in ['Sede', 'Flor', 'Color', 'Variedad']:
            if col in df_fc_matrix.columns:
                total_row_var[col] = 'TOTAL GENERAL'

        df_fc_display = pd.concat([df_fc_matrix, total_row_var], ignore_index=True)
        df_fc_display = df_fc_display.rename(columns=col_rename_dict)
        cols_display_num = semanas_display_cols + ['TOTAL']
        cols_order_var = [c for c in ['Flor', 'Color', 'Variedad'] if c in df_fc_display.columns] + cols_display_num

        c_tb2_title, c_tb2_btn = st.columns([3.8, 1.2], vertical_alignment="bottom")
        with c_tb2_title:
            st.markdown("##### Matriz ForeCast Detallada por Variedad", help="Proyección de tallos semana a semana para cada variedad activa.")
        with c_tb2_btn:
            render_boton_exportar_erp(
                df=df_fc_display[cols_order_var],
                titulo=f"Matriz ForeCast Detallada por Variedad ({vista})",
                filename_base=f"Matriz_ForeCast_{vista.replace(' ', '_')}",
                key="btn_erp_matriz_fc",
                sheet_name="ForeCast_Variedad"
            )

        format_dict_var = {col: "{:,.0f}" for col in cols_display_num}
        render_fiori_table_html(
            df_fc_display[cols_order_var],
            cols_order=cols_order_var,
            numeric_cols=cols_display_num,
            format_dict=format_dict_var,
            total_col="TOTAL",
            total_row_val="TOTAL GENERAL",
            total_row_col="Variedad",
            max_height="580px",
            freeze_first_col=is_52,
            freeze_last_col=is_52
        )

    # =========================================================================
    # PESTAÑA 3: DIAGNÓSTICO DE BRECHAS (SKU)
    # =========================================================================
    with tab_brechas:
        st.markdown("##### Diagnóstico Detallado de Brechas por SKU", help="Auditoría jerárquica de desviaciones entre la oferta biológica y el Plan de Producción por flor, color y variedad.")

        # Filtros: Semana, Flor y Color
        col_g1, col_g2, col_g3 = st.columns([1.5, 1.2, 1.2])
        with col_g1:
            opc_sem_gap = ["Consolidado Horizonte Completo"] + [sem_to_display[s] for s in semanas_futuras]
            sel_sem_gap_lbl = st.selectbox("Semana Operativa:", opc_sem_gap, key="sel_sem_gap")
            sel_sem_gap = sel_sem_gap_lbl.replace("S", "").strip() if sel_sem_gap_lbl != "Consolidado Horizonte Completo" else sel_sem_gap_lbl

        flores_disp_gap = sorted(list(df_forecast['Flor'].dropna().unique()))
        with col_g2:
            sel_flores = st.multiselect("Filtrar por Flor (Macro):", flores_disp_gap, default=[], placeholder="Todas las flores", key="sel_flores_gap_multi")

        df_for_colores = df_forecast[df_forecast['Flor'].isin(sel_flores)] if sel_flores else df_forecast
        colores_disp_gap = sorted(list(df_for_colores['Color'].dropna().unique()))
        with col_g3:
            sel_colores = st.multiselect("Filtrar por Color:", colores_disp_gap, default=[], placeholder="Todos los colores", key="sel_colores_gap_multi")

        meta_cols = [c for c in ['Flor', 'Color', 'Variedad'] if c in df_forecast.columns]

        if sel_sem_gap == "Consolidado Horizonte Completo":
            sems_evaluar = semanas_futuras
            df_fc_sku = df_forecast.groupby(meta_cols)[sems_evaluar].sum().sum(axis=1).reset_index(name='Oferta Biológica')
        else:
            sems_evaluar = [sel_sem_gap]
            df_fc_sku = df_forecast.groupby(meta_cols)[sel_sem_gap].sum().reset_index(name='Oferta Biológica')

        if not df_plan_app.empty and 'Variedad' in df_plan_app.columns:
            col_cap = 'Tallos a Producir (Capacidad)' if 'Tallos a Producir (Capacidad)' in df_plan_app.columns else 'Tallos Pedidos (Plan)'
            sems_clean_set = set([s.split(' ')[0] for s in sems_evaluar])
            df_plan_filtrado = df_plan_app[df_plan_app['Semana'].isin(sems_clean_set)].copy()
            df_plan_sku = df_plan_filtrado.groupby(['Flor', 'Color', 'Variedad'])[col_cap].sum().reset_index(name='Plan Maestro')
        else:
            df_plan_sku = pd.DataFrame(columns=['Flor', 'Color', 'Variedad', 'Plan Maestro'])

        df_gap_base = pd.merge(df_fc_sku, df_plan_sku, on=['Flor', 'Color', 'Variedad'], how='outer').fillna(0.0)

        if sel_flores:
            df_gap_base = df_gap_base[df_gap_base['Flor'].isin(sel_flores)]
        if sel_colores:
            df_gap_base = df_gap_base[df_gap_base['Color'].isin(sel_colores)]

        df_gap_base = df_gap_base[(df_gap_base['Oferta Biológica'] > 0) | (df_gap_base['Plan Maestro'] > 0)].copy()

        c_gran1, _ = st.columns([2.2, 1])
        with c_gran1:
            nivel_gran = st.radio(
                "Nivel de Granularidad (Macro -> Micro):",
                ["Por Flor (Macro)", "Por Flor y Color (Intermedio)", "Por Variedad / SKU (Micro)"],
                index=0 if (not sel_flores and not sel_colores) else (1 if not sel_colores else 2),
                horizontal=True,
                key="radio_gran_gap"
            )

        if nivel_gran == "Por Flor (Macro)":
            df_gap_sku = df_gap_base.groupby('Flor')[['Oferta Biológica', 'Plan Maestro']].sum().reset_index()
        elif nivel_gran == "Por Flor y Color (Intermedio)":
            df_gap_sku = df_gap_base.groupby(['Flor', 'Color'])[['Oferta Biológica', 'Plan Maestro']].sum().reset_index()
        else:
            df_gap_sku = df_gap_base.groupby(['Flor', 'Color', 'Variedad'])[['Oferta Biológica', 'Plan Maestro']].sum().reset_index()

        df_gap_sku['Brecha / Gap (Tallos)'] = df_gap_sku['Oferta Biológica'] - df_gap_sku['Plan Maestro']
        df_gap_sku['% Cumplimiento'] = df_gap_sku.apply(
            lambda r: (r['Oferta Biológica'] / r['Plan Maestro'] * 100) if r['Plan Maestro'] > 0 else (100.0 if r['Oferta Biológica'] > 0 else 0.0),
            axis=1
        )

        def _diag_sku(r):
            p = r['Plan Maestro']
            fc = r['Oferta Biológica']
            if p == 0:
                return 'Solo Oferta (Superávit)'
            if fc == 0:
                return 'Sin Oferta (Déficit Total)'
            pct = (fc / p) * 100
            if pct < 85:
                return 'Déficit Crítico'
            elif pct < 95:
                return 'Déficit Menor'
            elif pct <= 105:
                return 'Balanceado'
            else:
                return 'Superávit'

        df_gap_sku['Diagnóstico S&OP'] = df_gap_sku.apply(_diag_sku, axis=1)
        sort_cols = [c for c in ['Brecha / Gap (Tallos)', 'Flor', 'Color', 'Variedad'] if c in df_gap_sku.columns]
        df_gap_sku = df_gap_sku.sort_values(by=sort_cols, ascending=[True] + [True] * (len(sort_cols) - 1))

        # Coherencia matemática 100% entre Tarjetas KPI y la columna 'Diagnóstico S&OP'
        tot_skus = len(df_gap_sku)
        skus_def = int(df_gap_sku['Diagnóstico S&OP'].str.contains('Déficit', na=False).sum())
        skus_bal = int((df_gap_sku['Diagnóstico S&OP'] == 'Balanceado').sum())
        skus_sup = int(df_gap_sku['Diagnóstico S&OP'].str.contains('Superávit', na=False).sum())

        render_fiori_kpi_cards([
            {
                "title": "Segmentos Evaluados",
                "value": f"{tot_skus:,}",
                "subvalue": "grupos",
                "badge": nivel_gran.split(' ')[1] if len(nivel_gran.split(' ')) > 1 else nivel_gran,
                "badge_bg": "#F1F5F9",
                "badge_color": "#475569",
                "subtext": "Total agrupaciones analizadas"
            },
            {
                "title": "En Déficit",
                "value": f"{skus_def:,}",
                "subvalue": "grupos",
                "badge": f"{(skus_def/tot_skus*100 if tot_skus>0 else 0):.1f}%",
                "badge_bg": "#FEF2F2",
                "badge_color": "#DC2626",
                "subtext": "Cumplimiento < 95% del Plan"
            },
            {
                "title": "Balanceados / En Meta",
                "value": f"{skus_bal:,}",
                "subvalue": "grupos",
                "badge": f"{(skus_bal/tot_skus*100 if tot_skus>0 else 0):.1f}%",
                "badge_bg": "#ECFDF5",
                "badge_color": "#047857",
                "subtext": "Cumplimiento entre 95% y 105%"
            },
            {
                "title": "En Superávit",
                "value": f"{skus_sup:,}",
                "subvalue": "grupos",
                "badge": f"{(skus_sup/tot_skus*100 if tot_skus>0 else 0):.1f}%",
                "badge_bg": "#EFF6FF",
                "badge_color": "#1D4ED8",
                "subtext": "Cumplimiento > 105% del Plan"
            }
        ], margin="4px 0 10px 0")

        c_tb3_title, c_tb3_btn = st.columns([3.8, 1.2])
        with c_tb3_title:
            st.markdown("##### Matriz de Brechas y Diagnóstico S&OP", help="Auditoría detallada por SKU frente al Plan Maestro de Producción.")
        with c_tb3_btn:
            render_boton_exportar_erp(
                df=df_gap_sku,
                titulo=f"Matriz de Brechas y Diagnóstico S&OP ({sel_sem_gap_lbl})",
                filename_base=f"Diagnostico_Brechas_{sel_sem_gap_lbl.replace(' ', '_')}",
                key="btn_erp_brechas_sku",
                sheet_name="Brechas_SOP"
            )

        max_h_gap = None if len(df_gap_sku) <= 12 else "580px"
        render_fiori_table_html(
            df_gap_sku,
            total_col=None,
            total_row_val=None,
            highlight_dif=True,
            highlight_pct=True,
            format_dict={
                'Oferta Biológica': '{:,.0f}',
                'Plan Maestro': '{:,.0f}',
                'Brecha / Gap (Tallos)': '{:+,.0f}',
                '% Cumplimiento': '{:.1f}%'
            },
            max_height=max_h_gap
        )

    # =========================================================================
    # PESTAÑA 4: PLANTILLAS OFICIALES (PER13 / PER52)
    # =========================================================================
    with tab_plantillas:
        st.markdown("##### Diligenciamiento Oficial de Plantillas (Webflowers y Anual)")
        st.caption("Carga y diligenciamiento oficial de plantillas para Webflowers (PER13) y Proyecciones Anuales (PER52).")

        col_p4_left, col_p4_right = st.columns([1.618, 1])

        with col_p4_left:
            tipo_plantilla = st.radio(
                "Tipo de Plantilla Oficial a Diligenciar:",
                ["Webflowers (13 Semanas - PER13)", "Anual (52 Semanas - PER52)"],
                horizontal=True,
                key="radio_tipo_plantilla_sop"
            )

            if "Webflowers" in tipo_plantilla:
                st.markdown("###### Exportación Webflowers (13 Semanas - PER13)")

                if "ver_uploader_wf_13" not in st.session_state:
                    st.session_state["ver_uploader_wf_13"] = 0
                if "res_wf13_data" not in st.session_state:
                    st.session_state["res_wf13_data"] = None

                uploaded_templates = st.file_uploader(
                    "Subir Plantillas Webflowers Vacías (Excel)",
                    type=["xlsx", "xls"],
                    accept_multiple_files=True,
                    key=f"uploader_wf_13_{st.session_state['ver_uploader_wf_13']}",
                    help="Carga los archivos base descargados de Webflowers. El sistema conservará la estructura y formatos originales inyectando los valores calculados."
                )

                if uploaded_templates:
                    if st.button("Procesar y Llenar Plantillas 13 Semanas", type="primary", key="btn_procesar_wf13", width="stretch"):
                        with st.spinner("Generando proyecciones e inyectando datos en las plantillas..."):
                            df_plan = None
                            try:
                                df_p_raw = obtener_plan_aprobado_df(db=db)
                                if not df_p_raw.empty:
                                    col_t = 'Tallos a Producir (Capacidad)' if 'Tallos a Producir (Capacidad)' in df_p_raw.columns else 'Tallos Pedidos (Plan)'
                                    df_p_raw['Semana'] = df_p_raw['Semana'].apply(lambda v: str(int(float(v))) if pd.notna(v) and str(v).replace('.', '', 1).isdigit() else str(v).strip())
                                    df_plan = df_p_raw.pivot_table(index='Variedad', columns='Semana', values=col_t, aggfunc='sum', fill_value=0)
                                    df_plan.index = df_plan.index.astype(str).str.strip().str.lower()
                            except Exception:
                                df_plan = None

                            from scripts.export_plataforma import procesar_plantillas_plataforma

                            templates_dict = {f.name: f.getvalue() for f in uploaded_templates}
                            resultados = procesar_plantillas_plataforma(templates_dict, df_forecast, df_plan)

                            # Snapshot silencioso y automático de PER4 (W+4) para gobernanza S&OP
                            try:
                                from app.services.recepcion_diaria_service import registrar_snapshot_per4
                                registrar_snapshot_per4(semana_corte=semana_actual, df_forecast=df_forecast, origen="M03_PER13_AUTO", db=db)
                            except Exception as ex_snap:
                                logger.warning(f"No se pudo registrar snapshot silencioso PER4: {ex_snap}")

                            st.session_state["res_wf13_data"] = resultados
                            st.session_state["ver_uploader_wf_13"] += 1
                            st.rerun()

                if st.session_state.get("res_wf13_data"):
                    resultados = st.session_state["res_wf13_data"]
                    st.success(f"Se procesaron {len(resultados)} plantillas exitosamente.")
                    render_descarga_secuencial_js(resultados, "wf13")

            else:
                st.markdown("###### Exportación Anual (52 Semanas - PER52)")
                st.caption("Cadena Agronómica S&OP: Recepción en Frío (Semana S-4) -> Enclavado en Enraizamiento (Semana S-3, 21 días) -> Trasplante a Suelo (Semana S).")

                if "ver_uploader_wf_52" not in st.session_state:
                    st.session_state["ver_uploader_wf_52"] = 0
                if "res_wf52_data" not in st.session_state:
                    st.session_state["res_wf52_data"] = None

                uploaded_templates_52 = st.file_uploader(
                    "Cargar Plantilla(s) Vacía(s) 52 Semanas (Excel)",
                    type=["xlsx", "xls"],
                    accept_multiple_files=True,
                    key=f"uploader_wf_52_{st.session_state['ver_uploader_wf_52']}"
                )

                if uploaded_templates_52:
                    if st.button("Procesar y Llenar Plantilla(s) 52 Semanas", type="primary", key="btn_procesar_wf52", width="stretch"):
                        with st.spinner("Procesando archivos para proyección 52 semanas..."):
                            from app.services.mva_service import llenar_plantilla_52_semanas
                            resultados_52 = {}
                            for f in uploaded_templates_52:
                                try:
                                    filled_template_bytes = llenar_plantilla_52_semanas(f.getvalue(), df_forecast)
                                    resultados_52[f.name] = filled_template_bytes
                                except Exception as e:
                                    st.error(f"Error procesando {f.name}: {e}")

                            st.session_state["res_wf52_data"] = resultados_52
                            st.session_state["ver_uploader_wf_52"] += 1
                            st.rerun()

                if st.session_state.get("res_wf52_data"):
                    resultados_52 = st.session_state["res_wf52_data"]
                    st.success(f"Se procesaron {len(resultados_52)} plantillas anuales exitosamente.")
                    render_descarga_secuencial_js(resultados_52, "wf52")

        with col_p4_right:
            st.markdown("###### Resumen de Validación S&OP")
            hz_label = "14 Semanas (Corto Plazo - PER13)" if "Webflowers" in tipo_plantilla else "52 Semanas (Anual - PER52)"
            rango_label = f"S{semanas_futuras[0]} a S{semanas_futuras[-1]}" if semanas_futuras else "N/D"
            vars_cnt = df_forecast['Variedad'].nunique() if 'Variedad' in df_forecast.columns else len(df_forecast)
            
            st.markdown(
                f"""
                <div style="background: var(--bg-surface); border: 1px solid var(--border-subtle); border-radius: var(--radius-lg); padding: 16px; box-shadow: var(--shadow-card);">
                    <div style="font-size: 0.75rem; font-weight: 700; color: var(--accent-primary); text-transform: uppercase; margin-bottom: 8px;">
                        Gobernanza de Inyección
                    </div>
                    <div style="font-size: 0.85rem; color: var(--text-primary); line-height: 1.6;">
                        • <b>Horizonte S&OP:</b> {hz_label}<br>
                        • <b>Rango Semanal:</b> {rango_label}<br>
                        • <b>Tallos Proyectados:</b> {tot_fc:,.0f}<br>
                        • <b>Variedades Activas:</b> {vars_cnt:,}<br>
                        • <b>Estado RAM:</b> 100% en memoria (BytesIO)<br>
                        • <b>Persistencia en Disco:</b> Cero archivos temporales<br>
                        • <b>Organización:</b> Jardines de Chía S.A.S. (INGOR Planning)
                    </div>
                </div>
                """,
                unsafe_allow_html=True
            )
