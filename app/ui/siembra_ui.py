# -*- coding: utf-8 -*-
import io
import pandas as pd
import streamlit as st
from datetime import date
from sqlalchemy.orm import Session
from app.services.siembra_service import (
    obtener_catalogo_semanas_siembra,
    obtener_semanas_siembra_disponibles,
    generar_plano_siembra_semanal,
    generar_pdf_plano_siembra,
    cargar_ejecucion_real_siembra,
    guardar_ejecucion_real_siembra,
    obtener_historico_siembras,
    RENDIMIENTO_SIEMBRA_ESTANDAR
)

def render_siembra_module(db: Session):
    """
    Renderiza el Módulo Oficial del Plan de Siembra Semanal en Campo.
    - Pestaña 1: Plano Operativo Semanal (Hoja de ruta día a día, descargas en PDF 1 pág y Excel).
    - Pestaña 2: Asignación de Bloques y Capacidad de Cuadrilla (Mano de obra 1,700 plantas/h parametrizable).
    - Pestaña 3: Registro de Ejecutado Real en Campo (Modo protegido, camas reales, mermas de trasplante).
    - Pestaña 4: Histórico y Trazabilidad de Siembra (Auditoría multisemana y acumulados plurianuales).
    """

    # 1. Cargar catálogo de semanas de siembra programadas
    semanas_catalogo = obtener_catalogo_semanas_siembra(db)
    if not semanas_catalogo:
        st.warning("⚠️ No se encontraron semanas de siembra programadas en el sistema.")
        return

    # Priorizar la primera semana con ejecución real confirmada, o S2646 si ninguna tiene ejecución aún.
    default_idx = 0
    idx_s2646 = 0
    encontro_con_ejec = False
    for idx, s in enumerate(semanas_catalogo):
        if s['Semana_Siembra'] == '202646':
            idx_s2646 = idx
        if s.get('Tiene_Ejecucion_Real', False) and not encontro_con_ejec:
            default_idx = idx
            encontro_con_ejec = True

    if not encontro_con_ejec:
        default_idx = idx_s2646

    # Selectores Superiores y Parametrización de Labor
    c_sel1, c_sel2, c_sel3, c_sel4 = st.columns([2.2, 1.2, 1.2, 1.0])
    with c_sel1:
        semana_sel = st.selectbox(
            "Seleccione la Semana de Siembra a consultar:",
            options=semanas_catalogo,
            index=default_idx,
            format_func=lambda s: s['Label'],
            help="Seleccione la semana de siembra a consultar. Requiere ejecución real de clavado ingresada en enraizamiento (3 semanas antes)."
        )
    cod_sem_siembra = semana_sel['Semana_Siembra']

    with c_sel2:
        base_capacidad = st.selectbox(
            "Base Capacidad de Cama:",
            options=["bloque", "std_5200", "finca"],
            format_func=lambda x: "Física por Bloque" if x == "bloque" else ("Estándar (5,200)" if x == "std_5200" else "Promedio Finca"),
            index=0,
            help="Determina si los requerimientos de esquejes se calculan con el metraje exacto del bloque destino o el estándar comercial."
        )

    with c_sel3:
        rendimiento_siembra = st.number_input(
            "Rendimiento Siembra (pl/h):",
            min_value=500,
            max_value=4000,
            value=int(RENDIMIENTO_SIEMBRA_ESTANDAR),
            step=50,
            help="Rendimiento estándar de siembra en campo en plantas por hora-hombre. Base predeterminada: 1,700 esquejes/hora."
        )

    with c_sel4:
        cuadrilla_siembra = st.number_input(
            "Cuadrilla (Personas):",
            min_value=1,
            max_value=30,
            value=6,
            step=1,
            help="Número de operarios disponibles en la cuadrilla de siembra en campo."
        )

    # Si la semana seleccionada NO cuenta con ejecución real, bloquear y explicar didácticamente
    if not semana_sel.get('Tiene_Ejecucion_Real', False):
        st.error(
            f"⛔ **La Semana {semana_sel['Semana_Siembra_Label']} ({semana_sel['Semana_Siembra']}) no puede cargarse:**\n\n"
            f"Aún no tiene ingresada la **Ejecución Real de Clavado** en el módulo de enraizamiento para su semana origen (**{semana_sel['Semana_Enraizamiento_Label']}**).\n\n"
            "⚠️ **El sistema no simula que el plan se ejecutó al 100%**, ya que en campo únicamente es agronómicamente viable "
            "programar las plántulas que efectivamente fueron clavadas y enraizadas en propagación con 3 semanas de anticipación."
        )
        with st.container(border=True):
            st.markdown(
                f"#### 🔒 Bloqueo de Trazabilidad Agronómica — Siembra {semana_sel['Semana_Siembra_Label']}\n\n"
                f"- **Semana de Enraizamiento Requerida (W-3):** `{semana_sel['Semana_Enraizamiento_Label']}` (`{semana_sel['Semana_Enraizamiento']}`)\n"
                f"- **Temporada Proyectada:** {semana_sel['Temporada']} (Cosecha estimada: {semana_sel['Semana_Cosecha_Label']})\n"
                f"- **Estado en Propagación:** `🔴 0 bandejas reales registradas (Pendiente de Clavado)`\n\n"
                "---\n\n"
                "##### 🛠️ ¿Cómo habilitar y emitir este Plano de Siembra?\n"
                "1. En el menú de navegación lateral, ingrese a **📋 Plan de Enraizamiento**.\n"
                f"2. Seleccione la semana **{semana_sel['Semana_Enraizamiento_Label']}** en el selector superior.\n"
                "3. Abra la **Pestaña 3: ✅ Registro de Ejecutado Real**.\n"
                "4. Digite las bandejas efectivamente clavadas por variedad y presione **'💾 Guardar Ejecutado'** o **'✅ Aprobar y Descontar de Inventario'**.\n"
                f"5. Regrese a este módulo (**🌱 Plan de Siembra**): la semana **{semana_sel['Semana_Siembra_Label']}** se desbloqueará de inmediato reflejando exactamente las plántulas vivas disponibles para trasplante a campo."
            )
        return

    # 2. Generar Plano Operativo de Siembra con Mano de Obra Parametrizable
    res_siembra = generar_plano_siembra_semanal(
        db,
        cod_sem_siembra,
        base_capacidad=base_capacidad,
        rendimiento_hora=rendimiento_siembra,
        num_operarios=cuadrilla_siembra
    )

    if "error" in res_siembra:
        st.error(res_siembra.get('mensaje', res_siembra['error']))
        return

    kpis = res_siembra['kpis']
    df_detallado = res_siembra['df_plano_detallado']
    df_res_dia = res_siembra['df_resumen_diario']
    df_res_bloques = res_siembra['df_resumen_bloques']
    res_mo = res_siembra.get('mano_obra', {})

    # =========================================================================
    # TARJETAS EJECUTIVAS SUPERIORES SAP FIORI HORIZON (122px)
    # =========================================================================
    st.markdown("")
    k1, k2, k3, k4, k5, k6 = st.columns(6)

    with k1:
        with st.container(border=True):
            st.markdown(f"""
            <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                <div style="display: flex; justify-content: space-between; align-items: center;">
                    <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🌱 Camas Campo</span>
                    <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #E8F4FD; color: #0070F2;">{kpis['num_lotes']} Lotes</span>
                </div>
                <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                    {kpis['total_camas']:.1f} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">camas</small>
                </div>
                <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                    <div style="width: {min(100.0, (kpis['total_camas'] / 180.0 * 100.0)):.1f}%; height: 100%; background-color: #0070F2; border-radius: 3px;"></div>
                </div>
                <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                    Origen: <b>{res_siembra['semana_enraizamiento_label']}</b> (Enraizamiento)
                </div>
            </div>
            """, unsafe_allow_html=True)

    with k2:
        with st.container(border=True):
            st.markdown(f"""
            <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                <div style="display: flex; justify-content: space-between; align-items: center;">
                    <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🌿 Plántulas a Sembrar</span>
                    <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #ECFDF5; color: #047857;">Certificadas</span>
                </div>
                <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                    {kpis['total_plantas']:,d} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">esquejes</small>
                </div>
                <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                    <div style="width: 100%; height: 100%; background-color: #047857; border-radius: 3px;"></div>
                </div>
                <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                    Enraizadas en propagación
                </div>
            </div>
            """, unsafe_allow_html=True)

    with k3:
        with st.container(border=True):
            st.markdown(f"""
            <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                <div style="display: flex; justify-content: space-between; align-items: center;">
                    <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">📦 Bandejas (112)</span>
                    <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #F1F5F9; color: #475569;">Despacho</span>
                </div>
                <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                    {kpis['total_bandejas']:,d} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">bandejas</small>
                </div>
                <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                    <div style="width: 100%; height: 100%; background-color: #64748B; border-radius: 3px;"></div>
                </div>
                <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                    A trasladar a campo
                </div>
            </div>
            """, unsafe_allow_html=True)

    with k4:
        with st.container(border=True):
            st.markdown(f"""
            <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                <div style="display: flex; justify-content: space-between; align-items: center;">
                    <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🏢 Bloques Campo</span>
                    <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #FEF3C7; color: #D97706;">Receptores</span>
                </div>
                <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                    {len(df_res_bloques)} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">bloques</small>
                </div>
                <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                    <div style="width: 100%; height: 100%; background-color: #D97706; border-radius: 3px;"></div>
                </div>
                <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                    Asignados: <b>{kpis.get('bloques_asignados', '-')}</b>
                </div>
            </div>
            """, unsafe_allow_html=True)

    with k5:
        # Horas de Mano de Obra y Balance
        tot_h_req = kpis.get('horas_requeridas', 0.0)
        tot_h_disp = kpis.get('horas_disponibles', 0.0)
        bal_h = kpis.get('balance_horas', 0.0)
        col_mo = "#047857" if bal_h >= 0 else ("#D97706" if bal_h >= -30 else "#DC2626")
        tag_mo = "Cubierto" if bal_h >= 0 else f"{bal_h:.1f}h"
        with st.container(border=True):
            st.markdown(f"""
            <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                <div style="display: flex; justify-content: space-between; align-items: center;">
                    <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">👷 Mano de Obra</span>
                    <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: {col_mo}20; color: {col_mo};">{tag_mo}</span>
                </div>
                <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                    {tot_h_req:.1f} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">horas-hombre</small>
                </div>
                <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                    <div style="width: {min(100.0, (tot_h_disp / tot_h_req * 100.0) if tot_h_req > 0 else 100.0):.1f}%; height: 100%; background-color: {col_mo}; border-radius: 3px;"></div>
                </div>
                <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                    Rendimiento: <b>{rendimiento_siembra:,d} pl/h</b> ({cuadrilla_siembra} operarios)
                </div>
            </div>
            """, unsafe_allow_html=True)

    with k6:
        with st.container(border=True):
            st.markdown(f"""
            <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                <div style="display: flex; justify-content: space-between; align-items: center;">
                    <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🎯 Cosecha Proyectada</span>
                    <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #F3E8FF; color: #7C3AED;">{res_siembra['semana_cosecha_label']}</span>
                </div>
                <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                    {kpis['tallos_esperados']:,d} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">tallos esp.</small>
                </div>
                <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                    <div style="width: 100%; height: 100%; background-color: #7C3AED; border-radius: 3px;"></div>
                </div>
                <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                    Temporada: <b>{res_siembra['temporada']}</b>
                </div>
            </div>
            """, unsafe_allow_html=True)

    st.markdown("")

    # =========================================================================
    # ESTRUCTURA OFICIAL EN 4 PESTAÑAS OPERATIVAS
    # =========================================================================
    tab_plano, tab_bloques, tab_ejecutado, tab_historico = st.tabs([
        "📋 1. Plano Operativo Semanal",
        "🏢 2. Bloques y Capacidad de Cuadrilla",
        "✅ 3. Registro de Ejecutado Real",
        "📜 4. Histórico y Trazabilidad"
    ])

    # -------------------------------------------------------------------------
    # PESTAÑA 1: PLANO OPERATIVO SEMANAL (HOJA DE RUTA Y DESCARGAS)
    # -------------------------------------------------------------------------
    with tab_plano:
        c_f1, c_f2, c_btn1, c_btn2 = st.columns([2.0, 2.0, 1.8, 1.4])
        with c_f1:
            flores_disp = sorted(df_detallado['Flor'].unique())
            filtro_flor = st.multiselect(
                "Filtrar por tipo de flor:",
                options=flores_disp,
                default=[],
                placeholder="Todas las flores"
            )
        with c_f2:
            dias_disp = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado"]
            filtro_dias = st.multiselect(
                "Filtrar por día programado:",
                options=dias_disp,
                default=[],
                placeholder="Todos los días de la semana"
            )

        # Generar descargas
        pdf_bytes = generar_pdf_plano_siembra(res_siembra)
        with c_btn1:
            st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
            st.download_button(
                label=f"📥 Descargar PDF (1 pág)",
                data=pdf_bytes,
                file_name=f"Plano_Siembra_{res_siembra['semana_siembra_label']}.pdf",
                mime="application/pdf",
                help="Descarga el plano oficial de siembra en 1 sola hoja horizontal para entrega al equipo de campo.",
                width="stretch"
            )

        excel_buffer = io.BytesIO()
        with pd.ExcelWriter(excel_buffer, engine='openpyxl') as writer:
            df_detallado.to_excel(writer, index=False, sheet_name='Plano_Siembra_Detallado')
            df_res_dia.to_excel(writer, index=False, sheet_name='Resumen_Diario')
            df_res_bloques.to_excel(writer, index=False, sheet_name='Resumen_Bloques')
        with c_btn2:
            st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
            st.download_button(
                label="📊 Descargar Excel",
                data=excel_buffer.getvalue(),
                file_name=f"Plano_Siembra_{res_siembra['semana_siembra_label']}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                help="Descarga el plano detallado de siembra y resúmenes diarios en formato Excel.",
                width="stretch"
            )

        df_display = df_detallado.copy()
        if filtro_flor:
            df_display = df_display[df_display['Flor'].isin(filtro_flor)]
        if filtro_dias:
            df_display = df_display[df_display['Dia_Programado'].isin(filtro_dias)]

        df_display['Nivelado'] = df_display['Es_Nivelado'].apply(lambda x: "⚡ Nivelado" if x else "🎯 Tentativo")

        columnas_orden = [
            "Dia_Programado", "Flor", "Color", "Variedad", "Camas_Campo", "Plantas_Sembradas",
            "Bandejas_112", "Bloque_Destino", "Semana_Cosecha", "Tallos_Esperados",
            "Ejecutado_Real", "Observaciones", "Nivelado"
        ]
        columnas_orden = [c for c in columnas_orden if c in df_display.columns]

        row_totales = {
            "Dia_Programado": "TOTAL GENERAL",
            "Flor": "-",
            "Color": "-",
            "Variedad": f"{len(df_display)} Variedades",
            "Camas_Campo": round(float(df_display['Camas_Campo'].sum()), 1),
            "Plantas_Sembradas": int(df_display['Plantas_Sembradas'].sum()),
            "Bandejas_112": int(df_display['Bandejas_112'].sum()),
            "Bloque_Destino": f"{df_display['Bloque_Destino'].nunique()} Bloques",
            "Semana_Cosecha": "-",
            "Tallos_Esperados": int(df_display['Tallos_Esperados'].sum()),
            "Ejecutado_Real": "",
            "Observaciones": "",
            "Nivelado": "-"
        }
        df_display_con_totales = pd.concat([df_display[columnas_orden], pd.DataFrame([row_totales])], ignore_index=True)

        st.dataframe(
            df_display_con_totales,
            column_config={
                "Dia_Programado": st.column_config.TextColumn("Día Programado"),
                "Flor": st.column_config.TextColumn("Flor"),
                "Color": st.column_config.TextColumn("Color"),
                "Variedad": st.column_config.TextColumn("Variedad"),
                "Camas_Campo": st.column_config.NumberColumn("Camas Campo", format="%.1f", help="Camas de campo físicas a sembrar"),
                "Plantas_Sembradas": st.column_config.NumberColumn("Plantas a Sembrar", format="%d", help="Total plántulas enraizadas requeridas"),
                "Bandejas_112": st.column_config.NumberColumn("Bandejas (112)", format="%d", help="Bandejas de propagación a trasladar a campo"),
                "Bloque_Destino": st.column_config.TextColumn("Bloque Destino"),
                "Semana_Cosecha": st.column_config.TextColumn("Sem. Cosecha"),
                "Tallos_Esperados": st.column_config.NumberColumn("Tallos Proyectados", format="%d"),
                "Ejecutado_Real": st.column_config.TextColumn("Ejecutado Real", help="Casilla para anotación física de camas sembradas en campo"),
                "Observaciones": st.column_config.TextColumn("Observaciones", help="Espacio para registrar novedades físicas de campo por el operario"),
                "Nivelado": st.column_config.TextColumn("Estado Programación")
            },
            hide_index=True,
            width="stretch"
        )

        st.caption(
            "💡 **Cálculo Técnico de Siembra:** Cada cama estándar aloja ~5,200 plántulas enraizadas "
            "(aproximadamente 46 bandejas de 112 cavidades). La siembra se distribuye a lo largo de la semana para "
            "concentrar la cosecha en el pico de floración proyectado a las 11 semanas."
        )

    # -------------------------------------------------------------------------
    # PESTAÑA 2: ASIGNACIÓN DE BLOQUES Y CAPACIDAD DE CUADRILLA
    # -------------------------------------------------------------------------
    with tab_bloques:
        st.subheader("🏢 Asignación por Bloques Receptores y Balance de Cuadrilla")
        c_b1, c_b2 = st.columns([1.1, 1.9])

        with c_b1:
            st.markdown("##### 📊 Camas por Bloque Receptor")
            st.dataframe(
                df_res_bloques,
                column_config={
                    "Bloque_Destino": st.column_config.TextColumn("Bloque Destino"),
                    "Camas": st.column_config.NumberColumn("Camas a Sembrar", format="%.1f"),
                    "Plantas": st.column_config.NumberColumn("Plantas / Esquejes", format="%d"),
                    "Bandejas": st.column_config.NumberColumn("Bandejas (112)", format="%d"),
                    "Variedades": st.column_config.NumberColumn("Lotes / Variedades", format="%d")
                },
                hide_index=True,
                width="stretch"
            )

            # Control de Ocupación Global de Finca
            with st.container(border=True):
                st.markdown("###### 🏗️ Validación de Ocupación Finca")
                st.caption(f"Total Camas Programadas en Semana: **{kpis['total_camas']:.1f} camas**")
                st.caption(f"Capacidad Máxima Instalada Finca: **1,120 camas**")
                pct_ocup = (kpis['total_camas'] / 1120.0 * 100.0)
                st.progress(min(1.0, pct_ocup / 100.0))
                st.caption(f"Representa el **{pct_ocup:.1f}%** de la rotación semanal de la finca.")

        with c_b2:
            st.markdown("##### 📅 Distribución Diaria y Requerimiento de Mano de Obra")
            st.caption(f"⚡ Modelo de Siembra: **{rendimiento_siembra:,d} plántulas/hora** | Cuadrilla Asignada: **{cuadrilla_siembra} operarios**")

            st.dataframe(
                df_res_dia,
                column_config={
                    "Día": st.column_config.TextColumn("Día"),
                    "Jornada (Horas)": st.column_config.NumberColumn("Jornada", format="%.1fh"),
                    "Camas": st.column_config.NumberColumn("Camas", format="%.1f"),
                    "Plantas / Esquejes": st.column_config.NumberColumn("Plantas", format="%d"),
                    "Bandejas (112)": st.column_config.NumberColumn("Bandejas", format="%d"),
                    "% de la Semana": st.column_config.NumberColumn("% Sem.", format="%.1f%%"),
                    "Horas Requeridas": st.column_config.NumberColumn("Horas Req.", format="%.1fh"),
                    "Operarios Requeridos": st.column_config.NumberColumn("Op. Req.", format="%.1f"),
                    "Operarios Asignados": st.column_config.NumberColumn("Op. Disp.", format="%d"),
                    "Balance Operarios": st.column_config.NumberColumn("Balance", format="%+.1f"),
                    "Estado Cuadrilla": st.column_config.TextColumn("Estado")
                },
                hide_index=True,
                width="stretch"
            )

            # Semáforo global de la semana
            bal_horas_tot = res_mo.get('balance_horas_semanal', 0.0)
            if bal_horas_tot >= 0:
                st.success(f"🟢 **Capacidad de Cuadrilla Suficiente:** La cuadrilla de {cuadrilla_siembra} operarios cubre las labores con holgura (+{bal_horas_tot:.1f} horas disponibles de reserva).")
            elif bal_horas_tot >= -35:
                st.warning(f"🟡 **Déficit Moderado de Jornada:** Se proyecta un déficit de {abs(bal_horas_tot):.1f} horas-hombre en la semana. Puede cubrirse con horas extras o nivelando los días de mayor carga.")
            else:
                st.error(f"🔴 **Déficit Crítico de Cuadrilla:** Se proyecta un déficit de {abs(bal_horas_tot):.1f} horas-hombre ({abs(bal_horas_tot)/7.5:.1f} días-operario). Se requiere cuadrilla de refuerzo para no retrasar el trasplante.")

    # -------------------------------------------------------------------------
    # PESTAÑA 3: REGISTRO DE EJECUTADO REAL EN CAMPO
    # -------------------------------------------------------------------------
    with tab_ejecutado:
        c_head_ej1, c_head_ej2 = st.columns([2.5, 1.5], vertical_alignment="bottom")
        with c_head_ej1:
            st.subheader(f"✅ Registro de Trasplante Real en Campo — Siembra {res_siembra['semana_siembra_label']}")
            st.caption("Registre las camas y plántulas efectivamente trasplantadas en campo, el bloque real y mermas observadas.")
        with c_head_ej2:
            modo_edicion_siembra = st.toggle("✏️ Habilitar Modo Edición / Registro", value=False, key=f"toggle_edit_siem_{cod_sem_siembra}")

        # Cargar datos previos o precargar desde el plano
        session_key_siem = f"df_ejec_siembra_{cod_sem_siembra}"
        if session_key_siem not in st.session_state:
            df_guardado = cargar_ejecucion_real_siembra(cod_sem_siembra)
            if df_guardado is not None and not df_guardado.empty:
                st.session_state[session_key_siem] = df_guardado
            else:
                # Precargar desde el plano con valores sugeridos iguales a lo programado
                df_pre = df_detallado.copy()
                df_pre['Semana_Siembra'] = cod_sem_siembra
                df_pre['Semana_Enraizamiento'] = res_siembra['semana_enraizamiento']
                df_pre['Camas_Reales'] = df_pre['Camas_Campo']
                df_pre['Plantas_Reales'] = df_pre['Plantas_Sembradas']
                df_pre['Bloque_Real'] = df_pre['Bloque_Destino']
                df_pre['Dia_Real'] = df_pre['Dia_Programado']
                df_pre['Merma_Trasplante_%'] = 0.0
                df_pre['Cumplimiento_%'] = 100.0
                st.session_state[session_key_siem] = df_pre

        df_ej_actual = st.session_state[session_key_siem].copy().reset_index(drop=True)

        # Asegurar columnas numéricas
        for col_n in ['Camas_Campo', 'Camas_Reales', 'Plantas_Sembradas', 'Plantas_Reales', 'Merma_Trasplante_%', 'Cumplimiento_%']:
            if col_n in df_ej_actual.columns:
                df_ej_actual[col_n] = pd.to_numeric(df_ej_actual[col_n], errors='coerce').fillna(0.0)

        # 4 Tarjetas de Estado de la Siembra Real
        tot_c_prog = float(df_ej_actual['Camas_Campo'].sum())
        tot_c_real = float(df_ej_actual['Camas_Reales'].sum())
        tot_p_real = int(df_ej_actual['Plantas_Reales'].sum())
        cumpl_siem = (tot_c_real / tot_c_prog * 100.0) if tot_c_prog > 0 else 100.0
        merma_prom = float(df_ej_actual['Merma_Trasplante_%'].mean()) if 'Merma_Trasplante_%' in df_ej_actual.columns else 0.0

        col_cumpl = "#047857" if cumpl_siem >= 95 else ("#D97706" if cumpl_siem >= 85 else "#DC2626")

        ej_k1, ej_k2, ej_k3, ej_k4 = st.columns(4)
        with ej_k1:
            with st.container(border=True):
                st.markdown(f"""
                <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                    <div style="display: flex; justify-content: space-between; align-items: center;">
                        <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">📋 Camas Programadas</span>
                        <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #E8F4FD; color: #0070F2;">Meta Plano</span>
                    </div>
                    <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                        {tot_c_prog:.1f} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">camas</small>
                    </div>
                    <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                        <div style="width: 100%; height: 100%; background-color: #0070F2; border-radius: 3px;"></div>
                    </div>
                    <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                        Semana: <b>{res_siembra['semana_siembra_label']}</b>
                    </div>
                </div>
                """, unsafe_allow_html=True)

        with ej_k2:
            with st.container(border=True):
                st.markdown(f"""
                <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                    <div style="display: flex; justify-content: space-between; align-items: center;">
                        <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🚜 Camas Reales Sembradas</span>
                        <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #ECFDF5; color: #047857;">En Suelo</span>
                    </div>
                    <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                        {tot_c_real:.1f} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">camas reales</small>
                    </div>
                    <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                        <div style="width: {min(100.0, cumpl_siem):.1f}%; height: 100%; background-color: {col_cumpl}; border-radius: 3px;"></div>
                    </div>
                    <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                        Diferencia: <b>{tot_c_real - tot_c_prog:+.1f} camas</b>
                    </div>
                </div>
                """, unsafe_allow_html=True)

        with ej_k3:
            with st.container(border=True):
                st.markdown(f"""
                <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                    <div style="display: flex; justify-content: space-between; align-items: center;">
                        <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🌱 Plántulas Reales</span>
                        <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #F1F5F9; color: #475569;">Efectivas</span>
                    </div>
                    <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                        {tot_p_real:,d} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">plantas</small>
                    </div>
                    <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                        <div style="width: 100%; height: 100%; background-color: #64748B; border-radius: 3px;"></div>
                    </div>
                    <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                        Merma promedio: <b>{merma_prom:.1f}%</b>
                    </div>
                </div>
                """, unsafe_allow_html=True)

        with ej_k4:
            with st.container(border=True):
                st.markdown(f"""
                <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                    <div style="display: flex; justify-content: space-between; align-items: center;">
                        <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">⚖️ Cumplimiento de Siembra</span>
                        <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: {col_cumpl}20; color: {col_cumpl};">{cumpl_siem:.1f}%</span>
                    </div>
                    <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                        {cumpl_siem:.1f}% <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">efectividad</small>
                    </div>
                    <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                        <div style="width: {min(100.0, cumpl_siem):.1f}%; height: 100%; background-color: {col_cumpl}; border-radius: 3px;"></div>
                    </div>
                    <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                        Estado: <b>{"Óptimo" if cumpl_siem >= 95 else ("Aceptable" if cumpl_siem >= 85 else "Alerta")}</b>
                    </div>
                </div>
                """, unsafe_allow_html=True)

        st.markdown("")
        if not modo_edicion_siembra:
            st.info("🔒 **Modo Protegido (Solo Lectura):** Los datos de ejecución real están protegidos contra cambios accidentales. Active el interruptor superior para modificar los valores.")
        else:
            st.warning("✏️ **Modo Edición Activado:** Puede ajustar las camas y plantas reales sembradas, el bloque definitivo y registrar observaciones. Al finalizar, presione 'Guardar Ejecución Real'.")

        cols_editor = [
            "Dia_Programado", "Flor", "Color", "Variedad",
            "Camas_Campo", "Camas_Reales",
            "Plantas_Sembradas", "Plantas_Reales",
            "Bloque_Destino", "Bloque_Real", "Dia_Real",
            "Merma_Trasplante_%", "Observaciones"
        ]
        cols_editor = [c for c in cols_editor if c in df_ej_actual.columns]

        df_editado = st.data_editor(
            df_ej_actual[cols_editor],
            disabled=not modo_edicion_siembra,
            column_config={
                "Dia_Programado": st.column_config.TextColumn("Día Prog.", disabled=True),
                "Flor": st.column_config.TextColumn("Flor", disabled=True),
                "Color": st.column_config.TextColumn("Color", disabled=True),
                "Variedad": st.column_config.TextColumn("Variedad", disabled=True),
                "Camas_Campo": st.column_config.NumberColumn("Camas Prog.", format="%.1f", disabled=True),
                "Camas_Reales": st.column_config.NumberColumn("Camas Reales Sembradas", format="%.1f", min_value=0.0, max_value=200.0, step=0.1, required=True),
                "Plantas_Sembradas": st.column_config.NumberColumn("Plantas Prog.", format="%d", disabled=True),
                "Plantas_Reales": st.column_config.NumberColumn("Plantas Reales", format="%d", min_value=0, max_value=500000, step=100, required=True),
                "Bloque_Destino": st.column_config.TextColumn("Bloque Prog.", disabled=True),
                "Bloque_Real": st.column_config.TextColumn("Bloque Real"),
                "Dia_Real": st.column_config.SelectboxColumn("Día Real", options=["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado"]),
                "Merma_Trasplante_%": st.column_config.NumberColumn("Merma Trasplante (%)", format="%.1f%%", min_value=0.0, max_value=50.0, step=0.1),
                "Observaciones": st.column_config.TextColumn("Observaciones de Campo")
            },
            hide_index=True,
            width="stretch",
            key=f"editor_siembra_{cod_sem_siembra}"
        )

        # Actualizar recálculos de cumplimiento
        if modo_edicion_siembra:
            col_save1, col_save2 = st.columns([1.5, 3.5])
            with col_save1:
                if st.button("💾 Guardar Ejecución Real de Siembra", type="primary", width="stretch", key=f"btn_save_siem_{cod_sem_siembra}"):
                    # Calcular cumplimiento por fila
                    for idx_r in df_editado.index:
                        c_prog = float(df_editado.at[idx_r, 'Camas_Campo'])
                        c_real = float(df_editado.at[idx_r, 'Camas_Reales'])
                        df_editado.at[idx_r, 'Cumplimiento_%'] = round((c_real / c_prog * 100.0) if c_prog > 0 else 100.0, 1)

                    # Reintegrar metadatos
                    for col_meta in ['Semana_Siembra', 'Semana_Enraizamiento', 'Bandejas_112']:
                        if col_meta in df_ej_actual.columns:
                            df_editado[col_meta] = df_ej_actual[col_meta]

                    res_g = guardar_ejecucion_real_siembra(cod_sem_siembra, df_editado)
                    if res_g.get("status") == "success":
                        st.session_state[session_key_siem] = df_editado
                        st.success(f"✅ {res_g['message']}")
                        st.rerun()
                    else:
                        st.error(f"❌ Error al guardar: {res_g.get('message', 'Error desconocido')}")

    # -------------------------------------------------------------------------
    # PESTAÑA 4: HISTÓRICO Y TRAZABILIDAD DE SIEMBRA
    # -------------------------------------------------------------------------
    with tab_historico:
        st.subheader("📜 Consulta Histórica, Trazabilidad y Auditoría de Siembra")
        st.caption("Consulte semanas de siembra anteriores, analice el cumplimiento real vs programado y evalúe la merma de campo acumulada.")

        # Obtener catálogo de semanas con siembra real registrada
        df_hist_all = cargar_ejecucion_real_siembra()
        semanas_con_siembra = sorted(df_hist_all['Semana_Siembra'].unique().tolist()) if not df_hist_all.empty and 'Semana_Siembra' in df_hist_all.columns else []

        c_hf1, c_hf2 = st.columns([2.5, 1.5])
        with c_hf1:
            filtro_sems_hist = st.multiselect(
                "Filtrar por Semanas de Siembra:",
                options=semanas_con_siembra,
                default=semanas_con_siembra,
                placeholder="Todas las semanas registradas",
                key="hist_siem_filtro_semanas"
            )
        with c_hf2:
            filtro_var_hist = st.text_input(
                "Buscar por Variedad:",
                placeholder="Ej. Champagne, Impulse, Magik...",
                key="hist_siem_filtro_var"
            )

        res_hist = obtener_historico_siembras(filtro_semanas=filtro_sems_hist, filtro_variedad=filtro_var_hist)
        df_h = res_hist['df_historico']
        k_hist = res_hist['kpis']

        # 4 Tarjetas de Auditoría Fiori Horizon (122px)
        hk1, hk2, hk3, hk4 = st.columns(4)
        with hk1:
            with st.container(border=True):
                st.markdown(f"""
                <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                    <div style="display: flex; justify-content: space-between; align-items: center;">
                        <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">📅 Semanas Auditadas</span>
                        <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #E8F4FD; color: #0070F2;">Histórico</span>
                    </div>
                    <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                        {k_hist['total_semanas']} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">semanas</small>
                    </div>
                    <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                        <div style="width: 100%; height: 100%; background-color: #0070F2; border-radius: 3px;"></div>
                    </div>
                    <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                        Semanas con registro real
                    </div>
                </div>
                """, unsafe_allow_html=True)

        with hk2:
            with st.container(border=True):
                st.markdown(f"""
                <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                    <div style="display: flex; justify-content: space-between; align-items: center;">
                        <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🚜 Camas Reales Acumuladas</span>
                        <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #ECFDF5; color: #047857;">Trasplante</span>
                    </div>
                    <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                        {k_hist['total_camas_reales']:.1f} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">camas</small>
                    </div>
                    <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                        <div style="width: 100%; height: 100%; background-color: #047857; border-radius: 3px;"></div>
                    </div>
                    <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                        Plantas: <b>{k_hist['total_plantas_reales']:,d}</b>
                    </div>
                </div>
                """, unsafe_allow_html=True)

        with hk3:
            col_hcumpl = "#047857" if k_hist['cumplimiento_promedio'] >= 95 else ("#D97706" if k_hist['cumplimiento_promedio'] >= 85 else "#DC2626")
            with st.container(border=True):
                st.markdown(f"""
                <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                    <div style="display: flex; justify-content: space-between; align-items: center;">
                        <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">⚖️ Cumplimiento Promedio</span>
                        <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: {col_hcumpl}20; color: {col_hcumpl};">{k_hist['cumplimiento_promedio']:.1f}%</span>
                    </div>
                    <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                        {k_hist['cumplimiento_promedio']:.1f}% <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">real vs prog.</small>
                    </div>
                    <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                        <div style="width: {min(100.0, k_hist['cumplimiento_promedio']):.1f}%; height: 100%; background-color: {col_hcumpl}; border-radius: 3px;"></div>
                    </div>
                    <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                        Prog: <b>{k_hist['total_camas_programadas']:.1f} cam.</b>
                    </div>
                </div>
                """, unsafe_allow_html=True)

        with hk4:
            with st.container(border=True):
                st.markdown(f"""
                <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                    <div style="display: flex; justify-content: space-between; align-items: center;">
                        <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🍂 Merma Promedio</span>
                        <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #FEF3C7; color: #D97706;">Trasplante</span>
                    </div>
                    <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                        {k_hist['merma_promedio']:.1f}% <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">pérdida campo</small>
                    </div>
                    <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                        <div style="width: {min(100.0, k_hist['merma_promedio'] * 10):.1f}%; height: 100%; background-color: #D97706; border-radius: 3px;"></div>
                    </div>
                    <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                        Bajas físicas en trasplante
                    </div>
                </div>
                """, unsafe_allow_html=True)

        st.markdown("")
        if df_h.empty:
            st.info("ℹ️ No hay registros históricos de siembra para los filtros seleccionados.")
        else:
            # Resumen consolidado por semana si hay más de 1 semana
            if df_h['Semana_Siembra'].nunique() > 1:
                st.markdown("##### 📊 Resumen Consolidado por Semana")
                df_grp_sem = df_h.groupby('Semana_Siembra').agg(
                    Camas_Programadas=('Camas_Campo', 'sum'),
                    Camas_Reales=('Camas_Reales', 'sum'),
                    Plantas_Reales=('Plantas_Reales', 'sum'),
                    Merma_Promedio=('Merma_Trasplante_%', 'mean'),
                    Variedades=('Variedad', 'count')
                ).reset_index()
                df_grp_sem['Cumplimiento_%'] = (df_grp_sem['Camas_Reales'] / df_grp_sem['Camas_Programadas'] * 100.0).round(1)

                st.dataframe(
                    df_grp_sem,
                    column_config={
                        "Semana_Siembra": st.column_config.TextColumn("Semana Siembra"),
                        "Camas_Programadas": st.column_config.NumberColumn("Camas Prog.", format="%.1f"),
                        "Camas_Reales": st.column_config.NumberColumn("Camas Reales", format="%.1f"),
                        "Plantas_Reales": st.column_config.NumberColumn("Plantas Reales", format="%d"),
                        "Cumplimiento_%": st.column_config.NumberColumn("Cumplimiento", format="%.1f%%"),
                        "Merma_Promedio": st.column_config.NumberColumn("Merma Prom.", format="%.1f%%"),
                        "Variedades": st.column_config.NumberColumn("Variedades", format="%d")
                    },
                    hide_index=True,
                    width="stretch"
                )
                st.markdown("")

            st.markdown("##### 📋 Detalle de Registros Históricos de Siembra")
            cols_show_h = [
                'Semana_Siembra', 'Semana_Enraizamiento', 'Flor', 'Variedad',
                'Bloque_Destino', 'Bloque_Real', 'Dia_Programado', 'Dia_Real',
                'Camas_Campo', 'Camas_Reales', 'Plantas_Reales', 'Cumplimiento_%',
                'Merma_Trasplante_%', 'Observaciones', 'Fecha_Registro'
            ]
            cols_show_h = [c for c in cols_show_h if c in df_h.columns]

            st.dataframe(
                df_h[cols_show_h],
                column_config={
                    "Semana_Siembra": st.column_config.TextColumn("Sem. Siembra"),
                    "Semana_Enraizamiento": st.column_config.TextColumn("Sem. Enraizamiento"),
                    "Flor": st.column_config.TextColumn("Flor"),
                    "Variedad": st.column_config.TextColumn("Variedad"),
                    "Bloque_Destino": st.column_config.TextColumn("Bloque Prog."),
                    "Bloque_Real": st.column_config.TextColumn("Bloque Real"),
                    "Dia_Programado": st.column_config.TextColumn("Día Prog."),
                    "Dia_Real": st.column_config.TextColumn("Día Real"),
                    "Camas_Campo": st.column_config.NumberColumn("Camas Prog.", format="%.1f"),
                    "Camas_Reales": st.column_config.NumberColumn("Camas Reales", format="%.1f"),
                    "Plantas_Reales": st.column_config.NumberColumn("Plantas Reales", format="%d"),
                    "Cumplimiento_%": st.column_config.NumberColumn("Cumplimiento", format="%.1f%%"),
                    "Merma_Trasplante_%": st.column_config.NumberColumn("Merma", format="%.1f%%"),
                    "Observaciones": st.column_config.TextColumn("Observaciones"),
                    "Fecha_Registro": st.column_config.TextColumn("Fecha Registro")
                },
                hide_index=True,
                width="stretch"
            )
