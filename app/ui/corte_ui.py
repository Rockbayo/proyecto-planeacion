"""
Módulo Visual: Programación Diaria de Corte y Gestión de Temporadas
==================================================================
Capa de presentación visual pura (Streamlit / SAP Fiori Horizon).
Desacoplada 100% de la lógica de negocio, consumiendo `corte_service`.
"""

import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from datetime import date

from app.models.models import Variedad
from app.services.forecast_service import isocalendar_to_string
from app.ui.styles import (
    render_fiori_kpi_cards,
    render_fiori_table_html,
    estilizar_figura_plotly
)
from app.services.corte_service import (
    DIAS_SEMANA_NOMBRES,
    TOTAL_HORAS_SEMANA_ESTANDAR,
    TOTAL_HORAS_SEMANA_TEMPORADA,
    cargar_config_temporadas,
    guardar_config_temporadas,
    restaurar_config_temporadas_estandar,
    detectar_festivos_semana,
    obtener_info_temporada,
    calcular_capacidad_laboral,
    calcular_distribucion_diaria_porcentual,
    generar_matriz_corte_diario,
    calcular_metricas_corte_diario,
    consolidar_balance_temporadas
)


def render_corte_diario_y_temporadas(db, df_forecast_52: pd.DataFrame = None):
    """
    Renderiza la vista completa de Programación Diaria de Corte y Balance de Temporadas.
    """
    if df_forecast_52 is None:
        from app.ui.main_ui import obtener_forecast_3_tramos_cached
        with st.spinner("Cargando balance oficial de cosecha en 3 tramos (52 semanas)..."):
            df_forecast_52 = obtener_forecast_3_tramos_cached(horizonte_semanas=52)

    semanas_cols = sorted([col for col in df_forecast_52.columns if str(col).startswith('202')])
    semana_actual = isocalendar_to_string(date.today())
    semanas_disponibles = [s for s in semanas_cols if s >= semana_actual]
    if not semanas_disponibles:
        semanas_disponibles = semanas_cols

    saved_seasons = cargar_config_temporadas()

    tab1, tab2 = st.tabs([
        "📅 Distribución de Corte Diario",
        "🏆 Seguimiento y Balance de Temporadas"
    ])

    # =========================================================================
    # PESTAÑA 1: DISTRIBUCIÓN DE CORTE DIARIO
    # =========================================================================
    with tab1:
        col_sel1, col_sel2 = st.columns([1.4, 2.6], vertical_alignment="bottom")
        with col_sel1:
            def_idx = semanas_disponibles.index(semana_actual) if semana_actual in semanas_disponibles else 0
            semana_target = st.selectbox(
                "📅 Semana Operativa:",
                semanas_disponibles,
                index=def_idx,
                key="sel_semana_corte_diario"
            )

        festivos_detectados = detectar_festivos_semana(semana_target)
        dias_sugeridos = [f[0] for f in festivos_detectados]

        with col_sel2:
            dias_festivos = st.multiselect(
                "🗓️ Festivos / No Laborables en la Semana:",
                options=DIAS_SEMANA_NOMBRES,
                default=dias_sugeridos,
                key=f"festivos_multisel_{semana_target}"
            )

        if festivos_detectados:
            nombres_fest = ", ".join([f"{f[0]} ({f[1]})" for f in festivos_detectados])
            st.caption(f"ℹ️ **Festivos oficiales detectados en Colombia para esta semana:** {nombres_fest}.")

        # Invocar la lógica de corte a través del servicio
        info_temp = obtener_info_temporada(semana_target, saved_seasons)
        horas, total_horas, lbl_jornada = calcular_capacidad_laboral(info_temp, dias_festivos)

        flores_db = sorted(list(set([v.flor for v in db.query(Variedad).all() if v.flor])))
        config_diario, df_config = calcular_distribucion_diaria_porcentual(info_temp, horas, total_horas, flores_db)

        # Generar matriz de tallos diarios por variedad
        df_diario = generar_matriz_corte_diario(df_forecast_52, semana_target, config_diario)
        metricas = calcular_metricas_corte_diario(df_diario, total_horas)

        es_pico = info_temp.get("es_temporada_domingo", False) or bool(info_temp.get("s_pre"))
        bg_jornada = "#FFFBEB" if es_pico else ("#F1F5F9" if dias_festivos else "#ECFDF5")
        col_jornada = "#D97706" if es_pico else ("#475569" if dias_festivos else "#047857")

        # 4 Mini-Tarjetas Ejecutivas Fiori Horizon
        cards_diario = [
            {
                "title": "🌾 Volumen Semanal",
                "value": f"{metricas['tot_vol_sem']:,.0f}",
                "subvalue": "tallos",
                "badge": f"Semana {semana_target}",
                "badge_bg": "#ECFDF5",
                "badge_color": "#047857",
                "subtext": f"{metricas['num_vars_act']} variedades con cosecha activa"
            },
            {
                "title": "✂️ Ritmo Promedio Diario",
                "value": f"~{metricas['ritmo_prom']:,.0f}",
                "subvalue": "tallos/día",
                "badge": f"{metricas['dias_con_actividad']} días de corte",
                "badge_bg": "#E8F4FD",
                "badge_color": "#0057D2",
                "subtext": "Exigencia media para personal de campo"
            },
            {
                "title": "⚡ Día Pico de Cosecha",
                "value": f'<span style="color: #B45309; font-weight: 700;">{metricas["dia_pico"]}</span>',
                "subvalue": f"({metricas['vol_pico']:,.0f} tll)",
                "badge": f"{metricas['pct_pico']:.1f}% semanal",
                "badge_bg": "#FEF3C7",
                "badge_color": "#B45309",
                "subtext": "Máxima concentración de labor"
            },
            {
                "title": "⏱️ Capacidad y Jornada",
                "value": f"{total_horas:.1f}",
                "subvalue": "horas efectivas",
                "badge": lbl_jornada,
                "badge_bg": bg_jornada,
                "badge_color": col_jornada,
                "subtext": f"Req. estimado: ~{metricas['operarios_req']:.1f} operarios poscosecha"
            }
        ]
        render_fiori_kpi_cards(cards_diario, margin="4px 0 10px 0")

        # TABLA 1: DISTRIBUCIÓN PORCENTUAL
        st.markdown("#### 📊 Distribución Porcentual del Corte Diario")
        st.caption("Distribución porcentual por tipo de flor basada en la capacidad horaria reglamentaria efectiva y días hábiles.")

        col_cfg1, col_cfg2 = st.columns([2.2, 1.2])
        with col_cfg1:
            dias_cols = DIAS_SEMANA_NOMBRES + ["Total"]
            cols_cfg_order = ["Flor"] + dias_cols
            format_config = {d: "{:.0f}%" for d in dias_cols}
            render_fiori_table_html(
                df_config,
                cols_order=cols_cfg_order,
                numeric_cols=dias_cols,
                format_dict=format_config,
                total_col="Total",
                max_height="220px"
            )

        with col_cfg2:
            st.markdown(f"""
            <div style="background: #FFFFFF; border: 1px solid #CBD5E1; border-left: 4px solid #0057D2; border-radius: 8px; padding: 12px 16px; box-shadow: 0 1px 3px rgba(0,0,0,0.05); min-height: 140px;">
                <div style="font-weight: 700; color: #1E293B; margin-bottom: 6px; font-size: 0.88rem;">⚖️ Capacidad Laboral Reglamentaria</div>
                <div style="color: #475569; font-size: 0.80rem; line-height: 1.5;">
                    • <b>Semana Operativa:</b> Domingo a Sábado (7 días de ciclo).<br/>
                    • <b>Jornada Estándar:</b> {TOTAL_HORAS_SEMANA_ESTANDAR:.1f}h efectivas/sem (Dom 0.0h; L-J 7.5h, V 7.0h; Sáb 5.0h).<br/>
                    • <b>Temporadas Pico (SV / Madres):</b> {TOTAL_HORAS_SEMANA_TEMPORADA:.1f}h efectivas (+5.0h Domingo activo).<br/>
                    • <b>Pre-Temporada (Aguante y Apriete):</b> Sábado sin corte (0h). Flor transferida al Viernes (Daisy 50%, Cushion 30%, Novelty 35%) y resto aguantado al Domingo de apertura.
                </div>
            </div>
            """, unsafe_allow_html=True)

        s_pre = info_temp.get("s_pre")
        s_ini = info_temp.get("s_ini")
        if s_pre:
            st.info(f"🌿 **Semana Pre-Temporada ({s_pre.get('Temporada', 'Alta')}):** El Sábado no se realiza corte. "
                    f"Se aplicó el apriete de corte al Viernes (Daisy: 50%, Cushion: 30%, Novelty: 35%) "
                    f"y la flor restante se aguantará en cama para cosecharse el Domingo de apertura de temporada.")
        elif s_ini:
            st.success(f"🏆 **Semana de Apertura de Temporada ({s_ini.get('Temporada', 'Alta')}):** "
                       f"El Domingo percibe la flor adicional retenida en cama desde el Sábado pre-temporada.")

        st.markdown("---")

        # TABLA 2: MATRIZ DE TALLOS DIARIOS POR VARIEDAD
        if not df_diario.empty:
            st.markdown(f"#### 📋 Matriz de Tallos Diarios por Variedad (Semana {semana_target})")
            st.caption("Asignación entera exacta de tallos por día (sin pérdida ni decimales), totalizando el 100% del volumen semanal.")

            cols_diario_num = ["Vol. Semanal"] + DIAS_SEMANA_NOMBRES + ["Total Tallos"]
            tot_diario_row = pd.DataFrame(df_diario[cols_diario_num].sum()).T
            for mc in ["Flor", "Color", "Variedad"]:
                tot_diario_row[mc] = "TOTAL GENERAL"
            df_diario_display = pd.concat([df_diario, tot_diario_row], ignore_index=True)
            cols_diario_order = ["Flor", "Color", "Variedad"] + cols_diario_num
            format_diario = {c: "{:,.0f}" for c in cols_diario_num}

            render_fiori_table_html(
                df_diario_display[cols_diario_order],
                cols_order=cols_diario_order,
                numeric_cols=cols_diario_num,
                format_dict=format_diario,
                total_col="Total Tallos",
                highlight_dif=False,
                highlight_pct=False,
                max_height="480px"
            )

            # Exportar CSV de corte diario
            csv_diario = df_diario_display[cols_diario_order].to_csv(index=False).encode('utf-8')
            st.download_button(
                label=f"📥 Descargar Programación Diaria Semana {semana_target} (CSV)",
                data=csv_diario,
                file_name=f"Corte_Diario_Semana_{semana_target}.csv",
                mime="text/csv",
                key="btn_csv_corte_diario"
            )
        else:
            st.info(f"ℹ️ No se registran tallos proyectados para corte en la semana {semana_target}.")

    # =========================================================================
    # PESTAÑA 2: SEGUIMIENTO Y BALANCE DE TEMPORADAS
    # =========================================================================
    with tab2:
        st.markdown("#### 🏆 Balance de Oferta Biológica vs. Plan de Producción por Temporada")
        st.caption("Consolidación sobre el horizonte anual oficial de 52 semanas en 3 tramos.")

        from app.services.database_sync_service import obtener_plan_aprobado_df
        try:
            df_plan_app = obtener_plan_aprobado_df(db)
        except Exception:
            df_plan_app = pd.DataFrame()

        # Invocar la lógica de balance de temporadas del servicio
        df_res_seasons, kpis_t = consolidar_balance_temporadas(df_forecast_52, df_plan_app, saved_seasons)

        if not df_res_seasons.empty:
            bg_scov = "#ECFDF5" if kpis_t['tot_cob_all'] >= 95 else ("#FFFBEB" if kpis_t['tot_cob_all'] >= 85 else "#FEF2F2")
            col_scov = "#047857" if kpis_t['tot_cob_all'] >= 95 else ("#D97706" if kpis_t['tot_cob_all'] >= 85 else "#DC2626")
            lbl_scov = "En Meta" if kpis_t['tot_cob_all'] >= 95 else ("Atención" if kpis_t['tot_cob_all'] >= 85 else "Déficit")

            bg_crit = "#FEF2F2" if kpis_t['dif_critica'] < 0 else "#ECFDF5"
            col_crit = "#DC2626" if kpis_t['dif_critica'] < 0 else "#047857"
            lbl_crit = "Mayor Déficit" if kpis_t['dif_critica'] < 0 else "Equilibrada"

            cards_temporadas = [
                {
                    "title": "🎯 Demanda Planificada",
                    "value": f"{kpis_t['tot_plan_all']:,.0f}",
                    "subvalue": "tallos",
                    "badge": "52 Semanas",
                    "badge_bg": "#E8F4FD",
                    "badge_color": "#0057D2",
                    "subtext": "Plan de Producción acordado"
                },
                {
                    "title": "🌾 Oferta Biológica",
                    "value": f"{kpis_t['tot_proj_all']:,.0f}",
                    "subvalue": "tallos",
                    "badge": "3 Tramos",
                    "badge_bg": "#ECFDF5",
                    "badge_color": "#047857",
                    "subtext": "Cosecha viva + enraizamiento"
                },
                {
                    "title": "📈 Cobertura Global",
                    "value": f'<span style="color: {col_scov}; font-weight: 700;">{kpis_t["tot_cob_all"]:.1f}%</span>',
                    "subvalue": "cobertura",
                    "badge": lbl_scov,
                    "badge_bg": bg_scov,
                    "badge_color": col_scov,
                    "subtext": f"Diferencia neta: {kpis_t['tot_dif_all']:+,.0f} tallos"
                },
                {
                    "title": "⚡ Temporada Neurálgica",
                    "value": f'<span style="color: {col_crit}; font-weight: 700;">{kpis_t["temp_critica"]}</span>',
                    "subvalue": "",
                    "badge": lbl_crit,
                    "badge_bg": bg_crit,
                    "badge_color": col_crit,
                    "subtext": f"Brecha: {kpis_t['dif_critica']:+,.0f} tll ({kpis_t['pct_critica']:.1f}%)"
                }
            ]
            render_fiori_kpi_cards(cards_temporadas, margin="4px 0 10px 0")

            col_t_tab, col_t_chart = st.columns([1.6, 1.4])
            with col_t_tab:
                cols_season_num = ["Plan de Producción", "Oferta Biológica", "Diferencia", "Cobertura %"]
                tot_s_row = {
                    "Temporada": "TOTAL HORIZONTE",
                    "Semanas": f"{len(semanas_cols)} sems",
                    "Num Sem": len(semanas_cols),
                    "Plan de Producción": kpis_t['tot_plan_all'],
                    "Oferta Biológica": kpis_t['tot_proj_all'],
                    "Diferencia": kpis_t['tot_dif_all'],
                    "Cobertura %": kpis_t['tot_cob_all']
                }
                df_res_seasons_display = pd.concat([df_res_seasons, pd.DataFrame([tot_s_row])], ignore_index=True)
                cols_season_order = ["Temporada", "Semanas", "Plan de Producción", "Oferta Biológica", "Diferencia", "Cobertura %"]
                format_season = {
                    "Plan de Producción": "{:,.0f}",
                    "Oferta Biológica": "{:,.0f}",
                    "Diferencia": "{:+,.0f}",
                    "Cobertura %": "{:.1f}%"
                }

                render_fiori_table_html(
                    df_res_seasons_display[cols_season_order],
                    cols_order=cols_season_order,
                    numeric_cols=cols_season_num,
                    format_dict=format_season,
                    total_col="Diferencia",
                    highlight_dif=True,
                    highlight_pct=True,
                    max_height="380px"
                )

            with col_t_chart:
                fig_seasons = go.Figure()
                fig_seasons.add_trace(go.Bar(
                    name="Plan de Producción",
                    x=df_res_seasons["Temporada"],
                    y=df_res_seasons["Plan de Producción"],
                    marker_color="#0057D2",
                    hovertemplate="<b>%{x}</b><br>🎯 Plan: %{y:,.0f} tallos<extra></extra>"
                ))
                fig_seasons.add_trace(go.Bar(
                    name="Oferta Biológica",
                    x=df_res_seasons["Temporada"],
                    y=df_res_seasons["Oferta Biológica"],
                    marker_color="#047857",
                    hovertemplate="<b>%{x}</b><br>🌾 Oferta: %{y:,.0f} tallos<extra></extra>"
                ))
                fig_seasons.update_layout(
                    title="Demanda Comercial vs. Oferta por Temporada",
                    barmode="group",
                    height=380,
                    margin=dict(l=20, r=20, t=50, b=30),
                    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1.0)
                )
                estilizar_figura_plotly(fig_seasons)
                st.plotly_chart(fig_seasons, use_container_width=True)

            st.caption(
                f"ℹ️ **Horizonte de Evaluación:** Balance calculado sobre las **{len(semanas_cols)} semanas operativas vigentes** "
                f"({kpis_t['tot_plan_all']:,.0f} tallos Plan de Producción vs {kpis_t['tot_proj_all']:,.0f} tallos Oferta Biológica, cobertura {kpis_t['tot_cob_all']:.1f}%)."
            )
        else:
            st.info("ℹ️ No hay temporadas configuradas o datos suficientes para consolidar el balance estacional.")

        st.markdown("")
        st.markdown("#### ⚙️ Parámetros y Calendario de Temporadas de la Finca")
        st.caption(
            "Ventanas operativas oficiales que delimitan cada temporada comercial en la finca. "
            "Define las semanas de inicio, fin y si aplica régimen especial dominical."
        )

        df_params_list = []
        for s in saved_seasons:
            s_name = s.get("Temporada", "Sin nombre")
            s_ini = int(float(s.get("Semana Inicio", 0)))
            s_fin = int(float(s.get("Semana Fin", 0)))
            dom = bool(s.get("Domingo Activo", False)) or ("valentin" in str(s_name).lower() or "madres" in str(s_name).lower())

            if s_ini > 0 and s_fin >= s_ini:
                if s_fin // 100 == s_ini // 100:
                    num_w = (s_fin % 100) - (s_ini % 100) + 1
                else:
                    num_w = (52 - (s_ini % 100) + 1) + (s_fin % 100)
            else:
                num_w = 0

            regimen = "Temporada Pico (48h • Domingo Activo)" if dom else "Jornada Estándar (44h)"
            df_params_list.append({
                "Temporada": s_name,
                "Semana Inicio": s_ini,
                "Semana Fin": s_fin,
                "Duración": num_w,
                "Régimen Laboral": regimen
            })

        df_params_fiori = pd.DataFrame(df_params_list)

        render_fiori_table_html(
            df_params_fiori,
            cols_order=["Temporada", "Semana Inicio", "Semana Fin", "Duración", "Régimen Laboral"],
            numeric_cols=["Semana Inicio", "Semana Fin", "Duración"],
            format_dict={
                "Semana Inicio": "{:d}",
                "Semana Fin": "{:d}",
                "Duración": "{:d} sem"
            },
            total_col=None,
            max_height="280px"
        )

        col_tog, col_rst = st.columns([2.5, 1.5], vertical_alignment="bottom")
        with col_tog:
            habilitar_edicion = st.toggle("✏️ Habilitar Ajuste Manual de Parámetros de Temporada", value=False, key="tog_edit_seasons_corte")
        with col_rst:
            if st.button("🔄 Restaurar Temporadas Estándar", key="btn_reset_seasons_corte"):
                restaurar_config_temporadas_estandar()
                st.success("✅ Temporadas estándar restauradas.")
                st.rerun()

        if habilitar_edicion:
            st.info("💡 Edita los valores en la tabla inferior y presiona 'Guardar Calendario' para recalcular el balance S&OP de la plataforma:")
            df_edit_base = pd.DataFrame(saved_seasons)
            if "Domingo Activo" not in df_edit_base.columns:
                df_edit_base["Domingo Activo"] = df_edit_base["Temporada"].astype(str).str.lower().apply(
                    lambda x: "valentin" in x or "madres" in x
                )

            cols_edit_order = ["Temporada", "Semana Inicio", "Semana Fin", "Domingo Activo"]
            for col in cols_edit_order:
                if col not in df_edit_base.columns:
                    df_edit_base[col] = False if col == "Domingo Activo" else 0

            df_seasons_edited = st.data_editor(
                df_edit_base[cols_edit_order],
                num_rows="dynamic",
                width="stretch",
                column_config={
                    "Temporada": st.column_config.TextColumn("Nombre Temporada", required=True),
                    "Semana Inicio": st.column_config.NumberColumn("Semana Inicio (YYYYWW)", format="%d", required=True),
                    "Semana Fin": st.column_config.NumberColumn("Semana Fin (YYYYWW)", format="%d", required=True),
                    "Domingo Activo": st.column_config.CheckboxColumn("Domingo Activo (48h)", default=False)
                },
                key="editor_temporadas_corte_ui"
            )

            if st.button("💾 Guardar y Aplicar Calendario de Temporadas", key="btn_save_seasons_corte", type="primary"):
                try:
                    records_to_save = []
                    for _, r in df_seasons_edited.iterrows():
                        if pd.notna(r["Temporada"]) and str(r["Temporada"]).strip():
                            # Preservar split de sábado previo si ya existía
                            existing_split = None
                            for orig in saved_seasons:
                                if orig.get("Temporada") == str(r["Temporada"]).strip() and "Distribucion Sabado Previo" in orig:
                                    existing_split = orig["Distribucion Sabado Previo"]
                                    break
                            rec = {
                                "Temporada": str(r["Temporada"]).strip(),
                                "Semana Inicio": int(r["Semana Inicio"]),
                                "Semana Fin": int(r["Semana Fin"]),
                                "Domingo Activo": bool(r.get("Domingo Activo", False))
                            }
                            if existing_split:
                                rec["Distribucion Sabado Previo"] = existing_split
                            records_to_save.append(rec)
                    guardar_config_temporadas(records_to_save)
                    st.success("✅ Calendario de temporadas guardado exitosamente.")
                    st.rerun()
                except Exception as e:
                    st.error(f"Error al guardar temporadas: {e}")
