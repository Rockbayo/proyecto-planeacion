# -*- coding: utf-8 -*-
"""
Módulo Ejecutivo: Comité y Actas S&OP
=====================================
Gobernanza directiva del cierre mensual S&OP:
- Tab 1: Planificación y Contrapropuesta (Visor del Plan Maestro Vigente, Contrapropuestas y Redistribución MVA).
- Tab 2: Gestión de Distribución MVA (Matrices comerciales por temporada y variedades Fast Track).
- Tab 3: Actas y Compromisos RACI (Histórico de actas oficiales, formalización mensual y matriz RACI).
"""

import os
import io
import datetime
from datetime import date
import pandas as pd
import streamlit as st
import plotly.graph_objects as go
from sqlalchemy.orm import Session

from app.models.models import DistribucionMVA, Variedad, FastTrackMVA
from app.core.config_provider import get_config
from app.ui.styles import render_fiori_table_html, render_fiori_kpi_cards, estilizar_figura_plotly


def render_actas_sop_module(db: Session, cfg=None):
    """Punto de entrada principal para el Módulo 8: Comité y Actas S&OP."""
    if cfg is None:
        cfg = get_config(db)

    # -------------------------------------------------------------------------
    # 3 PESTAÑAS PRINCIPALES DE NIVEL ÚNICO
    # -------------------------------------------------------------------------
    tab_plan, tab_mva, tab_raci = st.tabs([
        "Planificación y Contrapropuesta",
        "Gestión de Distribución MVA",
        "Actas y Compromisos RACI"
    ])

    # =========================================================================
    # PESTAÑA 1: PLANIFICACIÓN Y CONTRAPROPUESTA
    # =========================================================================
    with tab_plan:
        from app.services.produccion_service import obtener_resumen_plan_vigente, sincronizar_plan_maestro_y_detallado
        resumen_vigente = obtener_resumen_plan_vigente(db=db)

        # 1. Visor Permanente del Plan Maestro Aprobado Vigente
        if resumen_vigente.get("activo"):
            st.markdown("#### Plan Maestro de Producción Vigente")
            st.caption(
                f"Plan oficial consolidado y guardado en la plataforma. "
                f"Última actualización: **{resumen_vigente['fecha_actualizacion']}** | "
                f"Horizonte: **{resumen_vigente['num_semanas']} semanas** ({resumen_vigente['semana_min']} a {resumen_vigente['semana_max']})."
            )

            total_pedidos = resumen_vigente['total_pedidos']
            total_capacidad = resumen_vigente['total_capacidad']
            variacion = resumen_vigente['variacion']
            cumpl_plan = (total_capacidad / total_pedidos * 100.0) if total_pedidos > 0 else 100.0

            bg_var = "#ECFDF5" if variacion >= 0 else "#FEF2F2"
            col_var = "#047857" if variacion >= 0 else "#DC2626"
            lbl_var = "Superávit (+)" if variacion >= 0 else "Déficit (-)"

            cards_plan = [
                {
                    "title": "SEMANAS EN PLAN",
                    "value": f"{resumen_vigente['num_semanas']}",
                    "subvalue": "semanas",
                    "badge": "Oficial",
                    "badge_bg": "#E8F4FD",
                    "badge_color": "#0057D2",
                    "subtext": f"Rango: {resumen_vigente['semana_min']} a {resumen_vigente['semana_max']}"
                },
                {
                    "title": "DEMANDA PEDIDOS",
                    "value": f"{total_pedidos:,.0f}",
                    "subvalue": "tallos",
                    "badge": "Solicitado",
                    "badge_bg": "#F1F5F9",
                    "badge_color": "#475569",
                    "subtext": "Requerimiento comercial de clientes"
                },
                {
                    "title": "CAPACIDAD APROBADA",
                    "value": f"{total_capacidad:,.0f}",
                    "subvalue": "tallos",
                    "badge": "Finca Viable",
                    "badge_bg": "#ECFDF5",
                    "badge_color": "#047857",
                    "subtext": f"San Valentín: {resumen_vigente['sv_capacidad']:,.0f} tallos"
                },
                {
                    "title": "VARIACIÓN VS PEDIDO",
                    "value": f'<span style="color: {col_var}; font-weight: 700;">{variacion:+,.0f}</span>',
                    "subvalue": "tallos",
                    "badge": lbl_var,
                    "badge_bg": bg_var,
                    "badge_color": col_var,
                    "subtext": f"Alineación comercial: {cumpl_plan:.1f}%"
                }
            ]
            render_fiori_kpi_cards(cards_plan, margin="4px 0 10px 0")

            # Estructura en Proporción Áurea (Phi = 1.618)
            col_plan_izq, col_plan_der = st.columns([1.618, 1.0])

            with col_plan_izq:
                # 1. Gráfica Plotly comparativa de las 90 semanas
                df_vig_plan = resumen_vigente['df_plan'].copy()
                df_grp_sem = df_vig_plan.groupby('Semana', as_index=False).agg({
                    'Tallos Pedidos (Plan)': 'sum',
                    'Tallos a Producir (Capacidad)': 'sum'
                }).sort_values('Semana')

                # Formatear semanas como categoría discreta para evitar prefijos SI ('k') y eliminar el hueco numérico entre años
                df_grp_sem['Semana_Label'] = df_grp_sem['Semana'].astype(str).apply(lambda s: f"S{s}" if not str(s).startswith('S') else str(s))

                fig_plan = go.Figure()
                fig_plan.add_trace(go.Scatter(
                    x=df_grp_sem['Semana_Label'],
                    y=df_grp_sem['Tallos Pedidos (Plan)'],
                    name='Demanda Pedidos (Comercial)',
                    line=dict(color='#0057D2', width=2.0, dash='dot'),
                    hovertemplate='<b>%{x}</b><br>Demanda Pedidos: %{y:,.0f} tallos<extra></extra>'
                ))
                fig_plan.add_trace(go.Scatter(
                    x=df_grp_sem['Semana_Label'],
                    y=df_grp_sem['Tallos a Producir (Capacidad)'],
                    name='Capacidad Aprobada (Producción)',
                    line=dict(color='#0D9488', width=2.5),
                    hovertemplate='<b>%{x}</b><br>Capacidad Aprobada: %{y:,.0f} tallos<extra></extra>'
                ))
                fig_plan.update_layout(
                    height=385,
                    margin=dict(l=20, r=20, t=25, b=25),
                    xaxis=dict(
                        title="Semana de Cosecha",
                        type="category",
                        showgrid=True,
                        gridcolor="#E2E8F0",
                        griddash="dot",
                        tickmode="auto",
                        nticks=18
                    ),
                    yaxis=dict(
                        title="Volumen (Tallos)",
                        showgrid=True,
                        gridcolor="#E2E8F0",
                        griddash="dot",
                        rangemode="tozero"
                    ),
                    legend=dict(
                        orientation="h",
                        yanchor="bottom",
                        y=1.02,
                        xanchor="left",
                        x=0,
                        font=dict(size=11, family="var(--font-sans)")
                    )
                )
                fig_plan = estilizar_figura_plotly(fig_plan)
                st.plotly_chart(fig_plan, use_container_width=True, config={'displayModeBar': False})

                # Expander: Explorar Plan Maestro Vigente por Semana y Variedad
                with st.expander("Explorar Plan Maestro Vigente por Semana y Variedad", expanded=True):
                    df_vig_disp = resumen_vigente['df_plan'].copy()
                    sems_disp = ["Todas las Semanas"] + resumen_vigente['semanas']

                    col_f1, col_f2 = st.columns([1.5, 2.5], vertical_alignment="bottom")
                    with col_f1:
                        sem_filter = st.selectbox("Semana de Cosecha:", sems_disp, index=0, key="actas_flt_sem_vig")
                    with col_f2:
                        flores_disp = ["Todas las Flores"] + sorted(df_vig_disp['Flor'].dropna().unique().tolist()) if 'Flor' in df_vig_disp.columns else []
                        flor_filter = st.selectbox("Tipo de Flor:", flores_disp, index=0, key="actas_flt_flor_vig")

                    df_filt = df_vig_disp.copy()
                    if sem_filter != "Todas las Semanas":
                        df_filt = df_filt[df_filt['Semana'] == sem_filter]
                    if flor_filter != "Todas las Flores":
                        df_filt = df_filt[df_filt['Flor'] == flor_filter]

                    cols_plan_order = ["Semana", "Flor", "Color", "Variedad", "Tallos Pedidos (Plan)", "Tallos a Producir (Capacidad)", "Diferencia"]
                    cols_plan_order = [c for c in cols_plan_order if c in df_filt.columns]
                    cols_num_plan = ["Tallos Pedidos (Plan)", "Tallos a Producir (Capacidad)", "Diferencia"]
                    cols_num_plan = [c for c in cols_num_plan if c in df_filt.columns]

                    if not df_filt.empty:
                        tot_dict = {c: df_filt[c].sum() for c in cols_num_plan}
                        tot_dict["Semana"] = "-"
                        tot_dict["Flor"] = "TOTAL GENERAL"
                        tot_dict["Color"] = "-"
                        tot_dict["Variedad"] = "-"
                        df_filt_display = pd.concat([df_filt, pd.DataFrame([tot_dict])], ignore_index=True)

                        render_fiori_table_html(
                            df_filt_display[cols_plan_order],
                            cols_order=cols_plan_order,
                            numeric_cols=cols_num_plan,
                            format_dict={
                                "Tallos Pedidos (Plan)": "{:,.0f}",
                                "Tallos a Producir (Capacidad)": "{:,.0f}",
                                "Diferencia": "{:+,.0f}"
                            },
                            total_col="Diferencia",
                            highlight_dif=True,
                            max_height="380px"
                        )
                    else:
                        st.info("No se encontraron registros para los filtros seleccionados.")

                    st.markdown("")
                    col_dla, col_dlb = st.columns(2)
                    with col_dla:
                        csv_bytes_a = None
                        try:
                            from app.services.database_sync_service import obtener_plan_aprobado_df
                            df_pla_sql = obtener_plan_aprobado_df(db=db)
                            if not df_pla_sql.empty:
                                csv_bytes_a = df_pla_sql.to_csv(index=False).encode('utf-8-sig')
                        except Exception:
                            pass
                        if csv_bytes_a:
                            st.download_button(
                                "Descargar Plan Maestro (CSV)",
                                csv_bytes_a,
                                file_name="Plan_Maestro_SOP.csv",
                                mime="text/csv",
                                use_container_width=True,
                                key="btn_dl_plan_maestro_csv"
                            )
                    with col_dlb:
                        csv_bytes_b = None
                        try:
                            from app.services.database_sync_service import obtener_plan_aprobado_detallado_df
                            df_pld_sql = obtener_plan_aprobado_detallado_df(db=db)
                            if not df_pld_sql.empty:
                                csv_bytes_b = df_pld_sql.to_csv(index=False).encode('utf-8-sig')
                        except Exception:
                            pass
                        if csv_bytes_b:
                            st.download_button(
                                "Descargar Plan Detallado (CSV)",
                                csv_bytes_b,
                                file_name="Plan_Detallado_SOP.csv",
                                mime="text/csv",
                                use_container_width=True,
                                key="btn_dl_plan_detallado_csv"
                            )

            with col_plan_der:
                with st.container(border=True):
                    st.markdown("##### Redistribución Directa con Matriz MVA Vigente")
                    st.caption("Protege intacta la ventana de 24 semanas del **Pedido en Piedra** (mantiene el MVA anterior) y redistribuye la nueva mezcla varietal únicamente a los **Pedidos en Firme futuros** (>= 24 semanas) sin requerir un nuevo archivo de demanda.")
                    if st.button("Redistribuir Plan y Pedidos Ahora", type="primary", use_container_width=True, key="btn_redistribuir_mva_directo"):
                        with st.spinner("Redistribuyendo Plan Aprobado y sincronizando pedidos futuros con MVA vigente..."):
                            from app.services.produccion_service import redistribuir_plan_produccion_con_mva
                            res_red_mva = redistribuir_plan_produccion_con_mva(db)
                            for k in ['df_pedido_firme_raw', 'df_pedido_firme_audit', 'df_extemporaneo_raw', 'df_cancelacion_raw']:
                                st.session_state.pop(k, None)
                            if res_red_mva.get("status") == "success":
                                n_s = res_red_mva.get("num_semanas", 0)
                                s_min = res_red_mva.get("semana_min", "")
                                s_max = res_red_mva.get("semana_max", "")
                                st.session_state["flash_plan_save_success"] = f"Plan Aprobado redistribuido exitosamente ({n_s} semanas: {s_min} a {s_max}). Los pedidos futuros quedaron sincronizados con la nueva distribución."
                                st.rerun()
                            else:
                                st.error(f"Error redistribuyendo plan: {res_red_mva.get('message', 'Desconocido')}")

                st.markdown("<div style='height: 8px;'></div>", unsafe_allow_html=True)
                with st.container(border=True):
                    st.markdown("##### Cargar o Consolidar Nuevo Archivo de Plan Semanal")
                    st.caption(
                        "Sube el archivo de plan semanal (Excel). "
                        "El sistema aplica la distribución MVA, regla de 2,000 tallos mínimos, camas completas y backward scheduling."
                    )

                    if "ver_uploader_plan" not in st.session_state:
                        st.session_state["ver_uploader_plan"] = 0
                    if "flash_plan_save_success" in st.session_state:
                        st.success(st.session_state.pop("flash_plan_save_success"))

                    plan_file = st.file_uploader(
                        "Subir Archivo de Plan Semanal (Excel)",
                        type=["xlsx", "xls"],
                        key=f"uploader_plan_produccion_{st.session_state['ver_uploader_plan']}"
                    )
        else:
            st.info("Aún no hay un Plan Maestro de Producción consolidado. Sube el primer archivo de plan a continuación.")
            plan_file = st.file_uploader(
                "Subir Archivo de Plan Semanal (Excel)",
                type=["xlsx", "xls"],
                key="uploader_plan_produccion_first"
            )

        if plan_file is not None:
            if "plan_file_name" in st.session_state and st.session_state["plan_file_name"] != plan_file.name:
                if "df_contra" in st.session_state: del st.session_state["df_contra"]
                if "df_prod" in st.session_state: del st.session_state["df_prod"]
                if "df_backwards" in st.session_state: del st.session_state["df_backwards"]

            if "df_contra" not in st.session_state:
                if st.button("Procesar Plan", type="primary", key="btn_proc_plan_file"):
                    with st.spinner("Procesando archivo y calculando fechas de siembra y enraizamiento..."):
                        try:
                            from app.services.produccion_service import process_plan_produccion
                            df_produccion, df_contrapropuesta, df_backwards = process_plan_produccion(plan_file.getvalue(), db)

                            if df_produccion.empty:
                                st.warning("No se generaron registros. Verifica que el archivo tenga datos válidos.")
                            else:
                                st.session_state["df_contra"] = df_contrapropuesta
                                st.session_state["df_prod"] = df_produccion
                                st.session_state["df_backwards"] = df_backwards
                                st.session_state["plan_file_name"] = plan_file.name
                                st.rerun()
                        except Exception as e:
                            import traceback
                            st.error(f"Error procesando el plan: {e}")
                            st.text(traceback.format_exc())

            if "df_contra" in st.session_state:
                df_contrapropuesta = st.session_state["df_contra"]
                df_produccion = st.session_state["df_prod"]
                df_backwards = st.session_state.get("df_backwards")

                st.success("¡Contrapropuesta generada exitosamente!")
                st.markdown("#### Contrapropuesta (Ajuste a Capacidad y Aprovechamiento)")
                st.caption("Consolidación por tipo de flor con redondeo a camas completas y validación de mínimos técnicos.")

                columnas_ui = list(df_contrapropuesta.columns)
                df_contra_display = df_contrapropuesta[columnas_ui].copy()
                cols_num_contra = [c for c in ['Tallos Solicitados (Plan)', 'Suma de Tallos', 'Variacion'] if c in df_contra_display.columns]

                if not df_contra_display.empty:
                    total_dict = {}
                    for col in columnas_ui:
                        if col in cols_num_contra:
                            total_dict[col] = df_contra_display[col].sum()
                        elif col in ['Flower', 'Flor']:
                            total_dict[col] = "TOTAL GENERAL"
                        else:
                            total_dict[col] = "-"

                    total_contra = pd.DataFrame([total_dict])
                    df_contra_display = pd.concat([df_contra_display, total_contra], ignore_index=True)

                format_contra = {
                    "Tallos Solicitados (Plan)": "{:,.0f}",
                    "Suma de Tallos": "{:,.0f}",
                    "Variacion": "{:+,.0f}"
                }

                render_fiori_table_html(
                    df_contra_display[columnas_ui],
                    cols_order=columnas_ui,
                    numeric_cols=cols_num_contra,
                    format_dict=format_contra,
                    total_col="Variacion" if "Variacion" in cols_num_contra else (cols_num_contra[-1] if cols_num_contra else None),
                    highlight_dif=True,
                    max_height="400px"
                )

                st.divider()
                col_save, col_dl1, col_dl2 = st.columns([2, 1, 1])
                with col_save:
                    if st.button("Guardar Contrapropuesta como Plan Aprobado", type="primary", use_container_width=True, key="btn_guardar_contra_oficial"):
                        with st.spinner("Consolidando y sincronizando plan maestro y detallado..."):
                            try:
                                from app.ui.balance_sop_ui import obtener_forecast_3_tramos_cached
                                obtener_forecast_3_tramos_cached.clear()
                                res_sync = sincronizar_plan_maestro_y_detallado(
                                    df_produccion,
                                    df_backwards=df_backwards,
                                    db=db,
                                    actualizar_detallado=False
                                )
                                num_nuevas = len(res_sync['nuevas_semanas'])
                                s_min = min(res_sync['nuevas_semanas']) if num_nuevas > 0 else "-"
                                s_max = max(res_sync['nuevas_semanas']) if num_nuevas > 0 else "-"
                                st.success(f"¡Plan consolidado y guardado permanentemente! Se actualizaron {num_nuevas} semanas ({s_min} a {s_max}).")

                                if "df_contra" in st.session_state: del st.session_state["df_contra"]
                                if "df_prod" in st.session_state: del st.session_state["df_prod"]
                                if "df_backwards" in st.session_state: del st.session_state["df_backwards"]

                                st.session_state["ver_uploader_plan"] = st.session_state.get("ver_uploader_plan", 0) + 1
                                st.session_state["flash_plan_save_success"] = f"¡Plan consolidado y guardado permanentemente! Se actualizaron {num_nuevas} semanas ({s_min} a {s_max})."
                                st.toast("Plan Maestro consolidado y guardado permanentemente.")
                                st.rerun()
                            except Exception as e:
                                st.error(f"Error al sincronizar el plan maestro: {e}")

                output_contra = io.BytesIO()
                with pd.ExcelWriter(output_contra, engine='xlsxwriter') as writer:
                    df_contrapropuesta.to_excel(writer, index=False, sheet_name='Contrapropuesta')
                output_contra.seek(0)

                with col_dl1:
                    st.download_button(
                        label="Descargar Contrapropuesta",
                        data=output_contra.getvalue(),
                        file_name=f"Contrapropuesta_{date.today()}.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        use_container_width=True,
                        key="btn_dl_contra_excel"
                    )

                output_plan = io.BytesIO()
                with pd.ExcelWriter(output_plan, engine='xlsxwriter') as writer:
                    df_produccion.to_excel(writer, index=False, sheet_name='Plan_Detallado')
                output_plan.seek(0)

                with col_dl2:
                    st.download_button(
                        label="Descargar Plan Detallado",
                        data=output_plan.getvalue(),
                        file_name=f"Plan_Detallado_MVA_{date.today()}.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        use_container_width=True,
                        key="btn_dl_plan_det_excel"
                    )

    # =========================================================================
    # PESTAÑA 2: GESTIÓN DE DISTRIBUCIÓN MVA
    # =========================================================================
    with tab_mva:
        render_mva_management(db, cfg)

    # =========================================================================
    # PESTAÑA 3: ACTAS Y COMPROMISOS RACI
    # =========================================================================
    with tab_raci:
        render_actas_raci_section(db, cfg)


def render_mva_management(db: Session, cfg):
    """Submódulo de Gobernanza de Mezclas MVA y Fast Track (100% SQLite SSOT)."""
    finca_global = cfg.get_sede().codigo

    dist_records = db.query(DistribucionMVA).filter(
        DistribucionMVA.finca.in_([finca_global, "ALL"]),
        DistribucionMVA.variedad_nombre.isnot(None),
        DistribucionMVA.variedad_nombre != ""
    ).all()
    # Corrección de Bug: Cargar los 10 registros reales de FastTrackMVA sin filtros de finca restrictivos
    ft_records = db.query(FastTrackMVA).all()
    todas_variedades = db.query(Variedad).all()

    temporadas = sorted(list(set([r.temporada for r in dist_records])))
    if not temporadas:
        temporadas = ["EVERYDAY"]

    flores_activas = set([r.flor for r in dist_records if r.flor])
    num_flores = len(flores_activas) if flores_activas else 3
    vars_mva_set = set([r.variedad_nombre for r in dist_records if r.variedad_nombre])
    num_vars_mva = len(vars_mva_set)
    num_fasttrack = len(ft_records)

    desbalances = 0
    if dist_records:
        df_audit = pd.DataFrame([{
            "temporada": r.temporada,
            "flor": r.flor,
            "color": r.color,
            "pct": (r.porcentaje or 0.0) * 100.0
        } for r in dist_records])
        if not df_audit.empty:
            grp_audit = df_audit.groupby(["temporada", "flor", "color"])["pct"].sum().reset_index()
            desbalances = len(grp_audit[abs(grp_audit["pct"] - 100.0) > 0.1])

    lbl_bal = "100% Equilibrado" if desbalances == 0 else f"{desbalances} desbalances"
    bg_bal = "#ECFDF5" if desbalances == 0 else "#FFFBEB"
    col_bal = "#047857" if desbalances == 0 else "#D97706"
    sub_bal = "Todas las mezclas suman 100%" if desbalances == 0 else "Revisar sumas por Flor/Color"

    st.markdown("#### Matriz de Distribución de Material Vegetal (MVA) y Fast Track")
    st.caption("Parametrización oficial de mezclas varietales y portafolio de novedades genéticas para proyección agronómica.")

    # 4 TARJETAS EJECUTIVAS FIORI HORIZON (CORREGIDAS: CON TITLE, SUBVALUE, SUBTEXT)
    mva_kpis = [
        {
            "title": "ESPECIES ACTIVAS",
            "value": f"{num_flores}",
            "subvalue": "especies",
            "badge": "Catálogo",
            "badge_bg": "#E8F4FD",
            "badge_color": "#0057D2",
            "subtext": f"{len(temporadas)} matrices configuradas"
        },
        {
            "title": "VARIEDADES EN PORTAFOLIO",
            "value": f"{num_vars_mva}",
            "subvalue": "variedades",
            "badge": "Portafolio",
            "badge_bg": "#F1F5F9",
            "badge_color": "#475569",
            "subtext": "Participación en mezclas comerciales"
        },
        {
            "title": "BALANCE DE MEZCLA",
            "value": "100.0%",
            "subvalue": "por Flor/Color",
            "badge": lbl_bal,
            "badge_bg": bg_bal,
            "badge_color": col_bal,
            "subtext": sub_bal
        },
        {
            "title": "VARIEDADES FAST TRACK",
            "value": f"{num_fasttrack}",
            "subvalue": "variedades",
            "badge": "10 en Evaluación",
            "badge_bg": "#FEF3C7" if num_fasttrack > 0 else "#F1F5F9",
            "badge_color": "#B45309" if num_fasttrack > 0 else "#475569",
            "subtext": "10 genéticas de breeders evaluadas"
        }
    ]
    render_fiori_kpi_cards(mva_kpis, margin="4px 0 10px 0")

    col_bar1, col_bar2 = st.columns([3, 1.2], vertical_alignment="bottom")
    with col_bar1:
        st.markdown("##### Mezcla Varietal por Temporada Comercial")
        st.caption("Distribución porcentual por Flor y Color (cada combinación suma 100.0%).")
    with col_bar2:
        modo_edicion = st.toggle("Habilitar Modo Edición", key="modo_edicion_toggle")

    if modo_edicion:
        with st.expander("Crear Nueva Variedad en el Catálogo Institucional", expanded=False):
            with st.form("form_nueva_variedad", clear_on_submit=True):
                col1, col2, col3 = st.columns(3)
                nv_nombre = col1.text_input("Nombre de Variedad")
                nv_flor = col2.text_input("Flor (Ej: Cushion, Daisy)")
                nv_color = col3.text_input("Color (Ej: White, Yellow)")
                if st.form_submit_button("Guardar Nueva Variedad", type="primary"):
                    if nv_nombre and nv_flor and nv_color:
                        existe = db.query(Variedad).filter(Variedad.nombre.ilike(nv_nombre)).first()
                        if existe:
                            st.warning("Esa variedad ya existe en el catálogo.")
                        else:
                            nueva = Variedad(
                                nombre=nv_nombre.strip(),
                                flor=nv_flor.strip(),
                                color=nv_color.strip(),
                                dia_inicio=77,
                                dia_pico=84,
                                dias_desb=45,
                                aprov_pp=0.85,
                                c1=0.40,
                                c2=0.60,
                                activo=True
                            )
                            db.add(nueva)
                            db.commit()
                            st.success(f"Variedad '{nv_nombre}' agregada con éxito.")
                            st.rerun()
                    else:
                        st.error("Por favor completa todos los campos.")

        with st.expander("Crear Nueva Temporada Comercial MVA", expanded=False):
            with st.form("form_nueva_temporada", clear_on_submit=True):
                c_t1, c_t2 = st.columns([2, 1])
                nueva_temp = c_t1.text_input("Nombre de la Nueva Temporada (ej. MADRES, VALENTINE'S DAY, SUMMER)")
                temp_base = c_t2.selectbox("Copiar estructura base desde:", options=temporadas)
                if st.form_submit_button("Crear Temporada MVA", type="primary"):
                    temp_clean = nueva_temp.strip().upper()
                    if temp_clean:
                        if temp_clean in [t.upper() for t in temporadas]:
                            st.warning(f"La temporada '{temp_clean}' ya existe.")
                        else:
                            base_recs = [r for r in dist_records if r.temporada == temp_base]
                            for br in base_recs:
                                db.add(DistribucionMVA(
                                    finca=finca_global,
                                    temporada=temp_clean,
                                    flor=br.flor,
                                    color=br.color,
                                    variedad_nombre=br.variedad_nombre,
                                    porcentaje=round(br.porcentaje, 4)
                                ))
                            db.commit()
                            st.success(f"Temporada '{temp_clean}' creada exitosamente.")
                            st.rerun()
                    else:
                        st.error("Por favor ingresa un nombre para la nueva temporada.")

    flores_list = sorted(list(set(
        [str(v.flor).strip() for v in todas_variedades if v.flor] + 
        [str(r.flor).strip() for r in dist_records if r.flor] + 
        [str(r.flor).strip() for r in ft_records if r.flor]
    )))
    colores_list = sorted(list(set(
        [str(v.color).strip() for v in todas_variedades if v.color] + 
        [str(r.color).strip() for r in dist_records if r.color] + 
        [str(r.color).strip() for r in ft_records if r.color]
    )))
    variedades_list = sorted(list(set(
        [str(v.nombre).strip() for v in todas_variedades if v.nombre] + 
        [str(r.variedad_nombre).strip() for r in dist_records if r.variedad_nombre] + 
        [str(r.variedad_nombre).strip() for r in ft_records if r.variedad_nombre]
    )))

    if "mva_edits" not in st.session_state:
        st.session_state["mva_edits"] = {}

    # CUERPO EN PROPORCIÓN ÁUREA (st.columns([1.618, 1.0]))
    col_mva_izq, col_mva_der = st.columns([1.618, 1.0])

    # COLUMNA IZQUIERDA (1.618): Mezcla Varietal por Temporada Comercial
    with col_mva_izq:
        temp_sel = st.radio(
            "Seleccione Temporada Comercial MVA:",
            temporadas,
            horizontal=True,
            key="radio_mva_temporada_sel"
        )

        temp_records = [r for r in dist_records if r.temporada == temp_sel]
        df_temp = pd.DataFrame([{
            "Flor": str(r.flor).strip() if r.flor else "",
            "Color": str(r.color).strip() if r.color else "",
            "Variedad": str(r.variedad_nombre).strip() if r.variedad_nombre else "",
            "Participación (%)": round(r.porcentaje * 100, 2),
            "Nuevo Porcentaje (%)": None
        } for r in temp_records])

        # Limpiar filas con campos vacíos o nulos
        df_temp = df_temp[(df_temp["Flor"] != "") & (df_temp["Color"] != "") & (df_temp["Variedad"] != "")]

        if df_temp.empty:
            df_temp = pd.DataFrame(columns=["Flor", "Color", "Variedad", "Participación (%)", "Nuevo Porcentaje (%)"])

        # Fiori Table Toolbar
        c_mva_tb1, c_mva_tb2 = st.columns([2.5, 1.5], vertical_alignment="bottom")
        with c_mva_tb1:
            st.markdown(f"##### Mezcla Varietal por Temporada Comercial ({temp_sel})")
            st.caption(f"{len(df_temp)} variedades participantes en la distribución MVA.")
        with c_mva_tb2:
            csv_mva = df_temp.drop(columns=["Nuevo Porcentaje (%)"], errors="ignore").to_csv(index=False).encode('utf-8-sig')
            st.download_button(
                "Descargar MVA (CSV)",
                csv_mva,
                file_name=f"Matriz_MVA_{temp_sel}.csv",
                mime="text/csv",
                use_container_width=True,
                key=f"btn_dl_mva_{temp_sel}"
            )

        if modo_edicion:
            st.markdown(f"**Editando Temporada: {temp_sel}**")
            st.caption("Ingresa los nuevos porcentajes. Si dejas el campo vacío, se conservará el valor actual.")
            df_edit_temp = df_temp.rename(columns={"Participación (%)": "Porcentaje Actual (%)"})
            edited_df = st.data_editor(
                df_edit_temp,
                num_rows="dynamic",
                key=f"editor_{temp_sel}",
                column_config={
                    "Flor": st.column_config.SelectboxColumn("Flor", options=flores_list, required=True),
                    "Color": st.column_config.SelectboxColumn("Color", options=colores_list, required=True),
                    "Variedad": st.column_config.SelectboxColumn("Variedad", options=variedades_list, required=True),
                    "Porcentaje Actual (%)": st.column_config.NumberColumn("Porcentaje Actual (%)", disabled=True),
                    "Nuevo Porcentaje (%)": st.column_config.NumberColumn("Nuevo Porcentaje (%)", min_value=0.0, max_value=100.0)
                },
                use_container_width=True
            )
            st.session_state["mva_edits"][temp_sel] = edited_df
        else:
            df_display_fiori = df_temp.drop(columns=["Nuevo Porcentaje (%)"], errors="ignore").copy()
            cols_mva = ["Flor", "Color", "Variedad", "Participación (%)"]
            render_fiori_table_html(
                df_display_fiori[cols_mva],
                cols_order=cols_mva,
                numeric_cols=["Participación (%)"],
                format_dict={"Participación (%)": "{:.2f}%"},
                total_col=None,
                max_height="520px"
            )

    # COLUMNA DERECHA (1.0): Variedades en Fast Track (10 genéticas de breeders)
    with col_mva_der:
        df_ft_original = pd.DataFrame([{
            "Flor": str(r.flor).strip() if r.flor else "",
            "Color": str(r.color).strip() if r.color else "",
            "Variedad": str(r.variedad_nombre).strip().replace("\n", " ") if r.variedad_nombre else "",
            "Breeder": str(r.breeder).strip().replace("\n", " ") if r.breeder else "",
            "Observaciones": str(r.observaciones).strip() if r.observaciones else ""
        } for r in ft_records])

        # Fiori Table Toolbar
        c_ft_tb1, c_ft_tb2 = st.columns([2.5, 1.5], vertical_alignment="bottom")
        with c_ft_tb1:
            st.markdown("##### Variedades en Fast Track (10 genéticas de breeders)")
            st.caption(f"{len(df_ft_original)} genéticas en evaluación agronómica y seguimiento con obtentores.")
        with c_ft_tb2:
            csv_ft = df_ft_original.to_csv(index=False).encode('utf-8-sig')
            st.download_button(
                "Descargar Fast Track (CSV)",
                csv_ft,
                file_name="Fast_Track_Variedades.csv",
                mime="text/csv",
                use_container_width=True,
                key="btn_dl_fast_track_csv"
            )

        if modo_edicion:
            edited_ft = st.data_editor(
                df_ft_original,
                num_rows="dynamic",
                key="editor_fasttrack",
                use_container_width=True,
                column_config={
                    "Flor": st.column_config.SelectboxColumn("Flor", options=flores_list),
                    "Color": st.column_config.SelectboxColumn("Color", options=colores_list),
                    "Variedad": st.column_config.SelectboxColumn("Variedad", options=variedades_list, required=True),
                    "Breeder": st.column_config.TextColumn("Breeder"),
                    "Observaciones": st.column_config.TextColumn("Observaciones"),
                }
            )
            st.session_state["ft_edits"] = edited_ft
        else:
            cols_ft = ["Flor", "Color", "Variedad", "Breeder"]
            render_fiori_table_html(
                df_ft_original[cols_ft],
                cols_order=cols_ft,
                numeric_cols=[],
                format_dict={},
                total_col=None,
                max_height="520px"
            )


def render_actas_raci_section(db: Session, cfg):
    """Submódulo de Gobernanza de Actas Oficiales y Matriz RACI."""
    st.markdown("#### Gobernanza del Comité S&OP y Matriz RACI")
    st.caption("Registro oficial de actas de comité, acuerdos ejecutivos de cierre mensual y seguimiento de compromisos transaccionales.")

    import sqlite3
    conn = sqlite3.connect('data/planeacion.db')

    # Cargar Actas
    df_actas = pd.read_sql_query("SELECT codigo, fecha, periodo, lider_comite, acuerdos, estado FROM actas_sop ORDER BY id DESC", conn)
    # Cargar Compromisos
    df_comp = pd.read_sql_query("SELECT codigo_acta, compromiso, responsable, aprobador, consultado, informado, fecha_limite, estado, avance_pct FROM actas_sop_compromisos ORDER BY id ASC", conn)
    conn.close()

    tot_actas = len(df_actas)
    tot_comp = len(df_comp)
    pend_comp = len(df_comp[df_comp["estado"] != "Completado"]) if tot_comp > 0 else 0
    comp_100 = len(df_comp[df_comp["avance_pct"] >= 100.0]) if tot_comp > 0 else 0
    avance_medio = float(df_comp["avance_pct"].mean()) if (tot_comp > 0 and "avance_pct" in df_comp.columns) else 0.0

    kpis_raci = [
        {
            "title": "ACTAS REGISTRADAS",
            "value": f"{tot_actas}",
            "subvalue": "comités",
            "badge": "Oficial S&OP",
            "badge_bg": "#E8F4FD",
            "badge_color": "#0057D2",
            "subtext": "Sesiones ejecutivas formalizadas"
        },
        {
            "title": "COMPROMISOS TOTALES",
            "value": f"{tot_comp}",
            "subvalue": "acciones",
            "badge": "Matriz RACI",
            "badge_bg": "#F1F5F9",
            "badge_color": "#475569",
            "subtext": "Asignaciones inter-áreas"
        },
        {
            "title": "PENDIENTES / EN CURSO",
            "value": f"{pend_comp}",
            "subvalue": f"de {tot_comp}",
            "badge": "En Seguimiento",
            "badge_bg": "#FEF3C7" if pend_comp > 0 else "#ECFDF5",
            "badge_color": "#B45309" if pend_comp > 0 else "#047857",
            "subtext": "Tareas activas por completar"
        },
        {
            "title": "CUMPLIMIENTO RACI",
            "value": f"{avance_medio:.1f}%",
            "subvalue": "avance medio",
            "badge": "En Progreso" if avance_medio < 100 else "Completado",
            "badge_bg": "#FFFBEB" if avance_medio < 100 else "#ECFDF5",
            "badge_color": "#D97706" if avance_medio < 100 else "#047857",
            "subtext": f"{comp_100} de {tot_comp} completados al 100%"
        }
    ]
    render_fiori_kpi_cards(kpis_raci, margin="4px 0 10px 0")

    # 1. Tabla de Compromisos RACI
    if not df_comp.empty:
        df_comp_disp = df_comp.rename(columns={
            "codigo_acta": "Acta",
            "compromiso": "Compromiso S&OP",
            "responsable": "Responsable (R)",
            "aprobador": "Aprobador (A)",
            "consultado": "Consultado (C)",
            "informado": "Informado (I)",
            "fecha_limite": "Fecha Límite",
            "estado": "Estado",
            "avance_pct": "Avance %"
        })

        # Fiori Table Toolbar
        c_comp_tb1, c_comp_tb2 = st.columns([4, 1], vertical_alignment="bottom")
        with c_comp_tb1:
            st.markdown("##### Matriz de Compromisos y Asignaciones RACI")
            st.caption("Definición de roles: **R** (Responsable), **A** (Aprobador), **C** (Consultado), **I** (Informado).")
        with c_comp_tb2:
            csv_comp = df_comp_disp.to_csv(index=False).encode('utf-8-sig')
            st.download_button(
                "Descargar RACI (CSV)",
                csv_comp,
                file_name="Compromisos_RACI_SOP.csv",
                mime="text/csv",
                use_container_width=True,
                key="btn_dl_raci_csv"
            )

        render_fiori_table_html(
            df_comp_disp,
            cols_order=["Acta", "Compromiso S&OP", "Responsable (R)", "Aprobador (A)", "Consultado (C)", "Informado (I)", "Fecha Límite", "Estado", "Avance %"],
            numeric_cols=["Avance %"],
            progress_cols=["Avance %"],
            format_dict={"Avance %": "{:.1f}%"},
            total_col=None,
            max_height="440px"
        )
    else:
        st.info("No se registran compromisos RACI pendientes en el sistema.")

    st.markdown("---")

    # 2. Histórico de Actas Formalizadas
    if not df_actas.empty:
        c_act_tb1, c_act_tb2 = st.columns([4, 1], vertical_alignment="bottom")
        with c_act_tb1:
            st.markdown("##### Histórico de Actas Oficiales de Cierre S&OP")
            st.caption("Listado de actas mensuales formalizadas y firmadas por la Dirección de Operaciones y Comercial.")
        with c_act_tb2:
            csv_actas = df_actas.to_csv(index=False).encode('utf-8-sig')
            st.download_button(
                "Descargar Actas (CSV)",
                csv_actas,
                file_name="Actas_Oficiales_SOP.csv",
                mime="text/csv",
                use_container_width=True,
                key="btn_dl_actas_csv"
            )

        render_fiori_table_html(
            df_actas,
            cols_order=["codigo", "fecha", "periodo", "lider_comite", "estado", "acuerdos"],
            numeric_cols=[],
            format_dict={},
            total_col=None,
            max_height="380px"
        )
    else:
        st.info("No hay actas históricas registradas.")

    # 3. Formulario para Formalizar Nueva Acta
    with st.expander("Formalizar / Registrar Nueva Acta Ejecutiva S&OP", expanded=True):
        with st.form("form_nueva_acta_sop", clear_on_submit=True):
            col_a1, col_a2 = st.columns(2)
            with col_a1:
                cod_acta = st.text_input("Código Oficial del Acta:", value=f"ACTA-SOP-{datetime.date.today().strftime('%Y-%m')}")
                fecha_acta = st.date_input("Fecha del Comité:", value=datetime.date.today())
                periodo_acta = st.text_input("Período Evaluado:", placeholder="Ej: Noviembre 2026 / Cierre Semana 47")
            with col_a2:
                lider_acta = st.text_input("Líder del Comité:", value="Gerencia de Operaciones y Planeación")
                asistentes_acta = st.text_input("Asistentes / Áreas Representadas:", value="Gerencia General, Operaciones, Ventas, Finanzas, Agronomía")
                estado_acta = st.selectbox("Estado del Acta:", ["Aprobada", "Borrador en Revisión", "Firmada"])

            acuerdos_acta = st.text_area("Acuerdos Principales y Decisiones de Congelamiento:")

            st.markdown("###### Primer Compromiso RACI Derivado del Acta")
            cr1, cr2, cr3, cr4 = st.columns(4)
            with cr1:
                comp_desc = st.text_input("Compromiso / Acción:", placeholder="Ej: Ajustar calibración desbotone")
            with cr2:
                comp_resp = st.text_input("Responsable (R):", placeholder="Líder Agronómico")
            with cr3:
                comp_aprob = st.text_input("Aprobador (A):", placeholder="Gerente Técnico")
            with cr4:
                comp_fecha = st.date_input("Fecha Límite:", value=datetime.date.today() + datetime.timedelta(days=14))

            btn_guardar_acta = st.form_submit_button("Formalizar y Guardar Acta S&OP", type="primary", use_container_width=True)

            if btn_guardar_acta:
                if not cod_acta or not acuerdos_acta.strip():
                    st.error("El código y los acuerdos principales son obligatorios.")
                else:
                    try:
                        conn_w = sqlite3.connect('data/planeacion.db')
                        cur_w = conn_w.cursor()
                        cur_w.execute("""
                            INSERT INTO actas_sop (codigo, fecha, periodo, lider_comite, asistentes, acuerdos, estado)
                            VALUES (?, ?, ?, ?, ?, ?, ?)
                        """, (cod_acta.strip(), str(fecha_acta), periodo_acta.strip(), lider_acta.strip(), asistentes_acta.strip(), acuerdos_acta.strip(), estado_acta))

                        if comp_desc.strip():
                            cur_w.execute("""
                                INSERT INTO actas_sop_compromisos (codigo_acta, compromiso, responsable, aprobador, consultado, informado, fecha_limite, estado, avance_pct)
                                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """, (cod_acta.strip(), comp_desc.strip(), comp_resp.strip(), comp_aprob.strip(), "Comité S&OP", "Planeación Central", str(comp_fecha), "Pendiente", 0.0))

                        conn_w.commit()
                        conn_w.close()
                        st.success(f"Acta '{cod_acta}' registrada exitosamente.")
                        st.rerun()
                    except Exception as err:
                        st.error(f"Error al registrar acta: {err}")


def render_actas_module(db: Session):
    """Alias retrocompatible para invocaciones legacy."""
    render_actas_sop_module(db)
