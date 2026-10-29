# -*- coding: utf-8 -*-
import io
from datetime import date
import pandas as pd
import streamlit as st
from sqlalchemy.orm import Session
from app.services.siembra_service import (
    obtener_catalogo_semanas_siembra,
    generar_plano_siembra_semanal,
    generar_pdf_plano_siembra,
    cargar_ejecucion_real_siembra,
    guardar_ejecucion_real_siembra,
    obtener_historico_siembras,
    RENDIMIENTO_SIEMBRA_ESTANDAR,
    cargar_informacion_camas,
    guardar_informacion_camas,
    cargar_detalle_ejecucion_siembra,
    guardar_detalle_ejecucion_siembra,
    generar_archivo_rpa_siembras,
    verificar_y_completar_detalle_siembra,
    obtener_disponibilidad_camas_campo,
    obtener_variedades_programa_semanal,
    calcular_disponibilidad_camas_con_saldos,
    actualizar_geometria_cama_en_db,
    ARCHIVO_EJECUCION_REAL_SIEMBRA_DETALLE,
    RUTA_SHAREPOINT_SIEMBRAS
)
from app.models.models import Variedad
from app.ui.styles import render_fiori_table_html

def render_siembra_module(db: Session):
    """
    Renderiza el Módulo Oficial del Plan de Siembra Semanal en Campo con diseño 100% SAP Fiori Horizon.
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

    # Si la semana seleccionada no cuenta con ejecución real previa en enraizamiento
    if not semana_sel.get('Tiene_Ejecucion_Real', False):
        st.info(
            f"📋 **Plan de Ejecución en Campo del Material Enraizado — Semana {semana_sel['Semana_Siembra_Label']} ({semana_sel['Semana_Siembra']})**\n\n"
            f"La programación operativa de siembra se habilita a partir de las plántulas efectivamente consolidadas en propagación "
            f"durante la semana de enraizamiento origen **{semana_sel['Semana_Enraizamiento_Label']}** (W-3)."
        )
        with st.container(border=True):
            st.markdown(
                f"#### 🌿 Estado de Enlace con Propagación — {semana_sel['Semana_Siembra_Label']}\n\n"
                f"- **Semana de Enraizamiento Origen (W-3):** `{semana_sel['Semana_Enraizamiento_Label']}` (`{semana_sel['Semana_Enraizamiento']}`)\n"
                f"- **Temporada Proyectada:** {semana_sel['Temporada']} (Ventana estimada de corte: {semana_sel['Semana_Cosecha_Label']})\n"
                f"- **Disponibilidad de Material:** `Pendiente de consolidación en enraizamiento`\n\n"
                "---\n\n"
                "##### 💡 Flujo de Habilitación de Siembra:\n"
                f"1. En el menú lateral, ingrese a **📋 Plan de Enraizamiento** y seleccione la semana **{semana_sel['Semana_Enraizamiento_Label']}**.\n"
                "2. En la pestaña **✅ Registro de Ejecutado Real**, confirme o guarde las bandejas clavadas.\n"
                f"3. Al volver a este módulo, el plano operativo de la semana **{semana_sel['Semana_Siembra_Label']}** se desplegará de inmediato con la asignación a bloques y cuadrilla de campo."
            )
        return

    # 2. Generar Plano Operativo de Siembra con Mano de Obra Parametrizable y Bloques Reales de Ocupación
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
    bal_horas_tot = res_mo.get('balance_horas_semanal', 0.0)

    # =========================================================================
    # ESTRUCTURA OFICIAL EN 4 PESTAÑAS OPERATIVAS CON TABLAS FIORI HORIZON
    # =========================================================================
    tab_plano, tab_bloques, tab_ejecutado, tab_historico = st.tabs([
        "📋 1. Plano Operativo Semanal",
        "🏢 2. Bloques y Capacidad de Cuadrilla",
        "✅ 3. Registro de Ejecutado Real",
        "📜 4. Histórico y Trazabilidad"
    ])

    # -------------------------------------------------------------------------
    # PESTAÑA 1: PLANO OPERATIVO SEMANAL (TABLA FIORI HORIZON)
    # -------------------------------------------------------------------------
    with tab_plano:

    # =========================================================================
        # 4 TARJETAS EJECUTIVAS INTEGRIVAS SAP FIORI HORIZON (122px)
        # =========================================================================
        st.markdown("")
        k1, k2, k3, k4 = st.columns(4)

        # 1. Camas a Sembrar vs Camas Disponibles en Finca
        camas_prog = kpis['total_camas']
        camas_disp = kpis.get('camas_libres_finca', 0.0)
        if camas_disp <= 0:
            camas_disp = 207.8 # Fallback seguro de rotación
        pct_cobertura_camas = (camas_prog / camas_disp * 100.0) if camas_disp > 0 else 0.0
        col_camas = "#047857" if camas_prog <= camas_disp else "#DC2626"
        badge_camas_bg = "#ECFDF5" if camas_prog <= camas_disp else "#FEF2F2"
        saldo_camas = camas_disp - camas_prog

        with k1:
            with st.container(border=True):
                st.markdown(f"""
                <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                    <div style="display: flex; justify-content: space-between; align-items: center;">
                        <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🌱 Camas a Sembrar</span>
                        <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: {badge_camas_bg}; color: {col_camas};">Demanda {pct_cobertura_camas:.1f}%</span>
                    </div>
                    <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                        {camas_prog:.1f} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">/ {camas_disp:.1f} disp.</small>
                    </div>
                    <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                        <div style="width: {min(100.0, pct_cobertura_camas):.1f}%; height: 100%; background-color: {col_camas}; border-radius: 3px;"></div>
                    </div>
                    <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                        Saldo restante en finca: <b>{saldo_camas:+.1f} camas libres</b>
                    </div>
                </div>
                """, unsafe_allow_html=True)

        # 2. Plántulas a Sembrar y Bloques Receptores Asignados (Unificada)
        with k2:
            with st.container(border=True):
                st.markdown(f"""
                <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                    <div style="display: flex; justify-content: space-between; align-items: center;">
                        <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🌱 Plántulas a Sembrar</span>
                        <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #ECFDF5; color: #047857;">Programadas (W-3)</span>
                    </div>
                    <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                        {kpis['total_plantas']:,d} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">plántulas ({kpis['total_bandejas']:,d} band.)</small>
                    </div>
                    <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                        <div style="width: 100%; height: 100%; background-color: #047857; border-radius: 3px;"></div>
                    </div>
                    <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                        Destino: <b>{kpis.get('bloques_asignados', '-')}</b> ({kpis['num_lotes']} lotes)
                    </div>
                </div>
                """, unsafe_allow_html=True)

        # 3. Mano de Obra Cuadrilla (En Personas y Horas-Hombre al Pie)
        tot_h_req = kpis.get('horas_requeridas', 0.0)
        op_prom_req = round(tot_h_req / 42.0, 1) # Basado en la jornada estándar de 42 horas semanales
        bal_ops = round(cuadrilla_siembra - op_prom_req, 1)
        col_mo = "#047857" if bal_ops >= 0 else ("#D97706" if bal_ops >= -1.5 else "#DC2626")
        badge_mo_txt = f"{cuadrilla_siembra} disponibles"
        pct_cobertura_mo = (cuadrilla_siembra / op_prom_req * 100.0) if op_prom_req > 0 else 100.0

        with k3:
            with st.container(border=True):
                st.markdown(f"""
                <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                    <div style="display: flex; justify-content: space-between; align-items: center;">
                        <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">👷 Mano de Obra Cuadrilla</span>
                        <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: {col_mo}20; color: {col_mo};">{badge_mo_txt}</span>
                    </div>
                    <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                        {op_prom_req:.1f} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">personas nec./día</small>
                    </div>
                    <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                        <div style="width: {min(100.0, pct_cobertura_mo):.1f}%; height: 100%; background-color: {col_mo}; border-radius: 3px;"></div>
                    </div>
                    <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                        Total: <b>{tot_h_req:.1f} horas-hombre</b> ({rendimiento_siembra:,d} pl/h)
                    </div>
                </div>
                """, unsafe_allow_html=True)

        # 4. Cosecha Proyectada
        with k4:
            with st.container(border=True):
                st.markdown(f"""
                <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                    <div style="display: flex; justify-content: space-between; align-items: center;">
                        <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🎯 Cosecha Proyectada</span>
                        <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #F3E8FF; color: #7C3AED;">{res_siembra['semana_cosecha_label']}</span>
                    </div>
                    <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                        {kpis['tallos_esperados']:,d} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">tallos comerciales</small>
                    </div>
                    <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                        <div style="width: 100%; height: 100%; background-color: #7C3AED; border-radius: 3px;"></div>
                    </div>
                    <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                        Temporada: <b>{res_siembra['temporada']}</b> (Curva varietal)
                    </div>
                </div>
                """, unsafe_allow_html=True)

        st.markdown("")

        c_f1, c_f2, c_btn1, c_btn2 = st.columns([2.0, 2.0, 1.8, 1.4])
        with c_f1:
            flores_disp = sorted(df_detallado['Flor'].unique())
            filtro_flor = st.multiselect(
                "Filtrar por tipo de flor:",
                options=flores_disp,
                default=[],
                placeholder="Todos los grupos (flores)"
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
                label="📥 Descargar PDF (1 pág)",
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

        # Matriz Depurada: Columnas esenciales para la operación en campo
        columnas_orden = [
            "Dia_Programado", "Flor", "Color", "Variedad", "Bloque_Destino",
            "Camas_Campo", "Plantas_Sembradas", "Bandejas_112",
            "Ejecutado_Real", "Observaciones"
        ]
        columnas_orden = [c for c in columnas_orden if c in df_display.columns]

        row_totales = {
            "Dia_Programado": "TOTAL GENERAL",
            "Flor": "-",
            "Color": "-",
            "Variedad": f"{len(df_display)} Variedades",
            "Bloque_Destino": f"{df_display['Bloque_Destino'].nunique()} Bloques",
            "Camas_Campo": round(float(df_display['Camas_Campo'].sum()), 1),
            "Plantas_Sembradas": int(df_display['Plantas_Sembradas'].sum()),
            "Bandejas_112": int(df_display['Bandejas_112'].sum()),
            "Ejecutado_Real": "",
            "Observaciones": ""
        }
        df_display_con_totales = pd.concat([df_display[columnas_orden], pd.DataFrame([row_totales])], ignore_index=True)

        df_plano_fiori = df_display_con_totales.rename(columns={
            "Dia_Programado": "Día Programado",
            "Flor": "Flor",
            "Color": "Color",
            "Variedad": "Variedad",
            "Bloque_Destino": "Bloque Destino",
            "Camas_Campo": "Camas a Sembrar",
            "Plantas_Sembradas": "Plántulas a Sembrar",
            "Bandejas_112": "Bandejas (112)",
            "Ejecutado_Real": "Ejecutado Real",
            "Observaciones": "Observaciones"
        })

        # Renderizar con el auténtico componente SAP Fiori Horizon
        render_fiori_table_html(
            df_plano_fiori,
            numeric_cols=["Camas a Sembrar", "Plántulas a Sembrar", "Bandejas (112)"],
            format_dict={"Camas a Sembrar": "{:,.1f}", "Plántulas a Sembrar": "{:,.0f}", "Bandejas (112)": "{:,.0f}"},
            total_row_val="TOTAL GENERAL",
            total_row_col="Día Programado",
            max_height="480px"
        )

        st.caption(
            "💡 **Cálculo Técnico de Siembra:** Cada cama estándar aloja ~5,200 plántulas enraizadas "
            "(aproximadamente 46 bandejas de 112 cavidades). La siembra se distribuye a lo largo de la semana para "
            "sincronizar la cosecha con la curva fenológica y pico de floración proyectado según cada variedad."
        )

    # -------------------------------------------------------------------------
    # PESTAÑA 2: ASIGNACIÓN DE BLOQUES Y CAPACIDAD DE CUADRILLA (TABLAS FIORI)
    # -------------------------------------------------------------------------
    with tab_bloques:
        st.subheader("🏢 Asignación por Bloques Receptores y Balance de Cuadrilla")
        c_b1, c_b2 = st.columns([1.1, 1.9])

        with c_b1:
            st.markdown("##### 📊 Camas por Bloque Receptor")
            df_bloques_ren = df_res_bloques.rename(columns={
                "Bloque_Destino": "Bloque Destino",
                "Camas": "Camas a Sembrar",
                "Plantas": "Plántulas / Esquejes",
                "Bandejas": "Bandejas (112)",
                "Variedades": "Lotes / Variedades"
            })
            row_tot_b = {
                "Bloque Destino": "TOTAL GENERAL",
                "Camas a Sembrar": round(float(df_res_bloques['Camas'].sum()), 1),
                "Plántulas / Esquejes": int(df_res_bloques['Plantas'].sum()),
                "Bandejas (112)": int(df_res_bloques['Bandejas'].sum()),
                "Lotes / Variedades": int(df_res_bloques['Variedades'].sum())
            }
            df_bloques_ren = pd.concat([df_bloques_ren, pd.DataFrame([row_tot_b])], ignore_index=True)

            render_fiori_table_html(
                df_bloques_ren,
                numeric_cols=["Camas a Sembrar", "Plántulas / Esquejes", "Bandejas (112)", "Lotes / Variedades"],
                format_dict={"Camas a Sembrar": "{:,.1f}", "Plántulas / Esquejes": "{:,.0f}", "Bandejas (112)": "{:,.0f}", "Lotes / Variedades": "{:,.0f}"},
                total_row_val="TOTAL GENERAL",
                total_row_col="Bloque Destino",
                max_height="320px"
            )

            # Control de Ocupación Global de Finca
            with st.container(border=True):
                st.markdown("###### 🏗️ Validación de Ocupación Finca")
                st.caption(f"Total Camas Programadas en Semana: **{kpis['total_camas']:.1f} camas**")
                st.caption(f"Capacidad Disponible en Finca: **{camas_disp:.1f} camas libres**")
                st.progress(min(1.0, pct_cobertura_camas / 100.0))
                st.caption(f"Utiliza el **{pct_cobertura_camas:.1f}%** de las camas disponibles para rotación.")

        with c_b2:
            st.markdown("##### 📅 Distribución Diaria y Requerimiento de Mano de Obra")
            st.caption(f"⚡ Modelo de Siembra: **{rendimiento_siembra:,d} plántulas/hora** | Cuadrilla Asignada: **{cuadrilla_siembra} operarios**")

            cols_dia_disp = [
                "Día", "Jornada (Horas)", "Camas", "Plantas / Esquejes", "Bandejas (112)",
                "% de la Semana", "Horas Requeridas", "Operarios Requeridos", "Operarios Asignados",
                "Balance Operarios", "Estado Cuadrilla"
            ]
            cols_dia_avail = [c for c in cols_dia_disp if c in df_res_dia.columns]
            df_dia_fiori = df_res_dia[cols_dia_avail].rename(columns={
                "Día": "Día",
                "Jornada (Horas)": "Jornada",
                "Camas": "Camas",
                "Plantas / Esquejes": "Plántulas",
                "Bandejas (112)": "Bandejas (112)",
                "% de la Semana": "% Semana",
                "Horas Requeridas": "Horas Req.",
                "Operarios Requeridos": "Op. Req.",
                "Operarios Asignados": "Cuadrilla",
                "Balance Operarios": "Balance",
                "Estado Cuadrilla": "Capacidad"
            })
            row_tot_d = {
                "Día": "TOTAL SEMANA",
                "Jornada": 42.0,
                "Camas": round(float(df_res_dia['Camas'].sum()), 1),
                "Plántulas": int(df_res_dia['Plantas / Esquejes'].sum()),
                "Bandejas (112)": int(df_res_dia['Bandejas (112)'].sum()),
                "% Semana": 100.0,
                "Horas Req.": round(float(df_res_dia['Horas Requeridas'].sum()), 1),
                "Op. Req.": op_prom_req,
                "Cuadrilla": cuadrilla_siembra,
                "Balance": round(cuadrilla_siembra - op_prom_req, 1),
                "Capacidad": "🟢 CUBIERTA" if bal_horas_tot >= 0 else "🔴 DÉFICIT"
            }
            df_dia_fiori = pd.concat([df_dia_fiori, pd.DataFrame([row_tot_d])], ignore_index=True)

            render_fiori_table_html(
                df_dia_fiori,
                numeric_cols=["Jornada", "Camas", "Plántulas", "Bandejas (112)", "% Semana", "Horas Req.", "Op. Req.", "Cuadrilla", "Balance"],
                format_dict={
                    "Jornada": "{:,.1f}h",
                    "Camas": "{:,.1f}",
                    "Plántulas": "{:,.0f}",
                    "Bandejas (112)": "{:,.0f}",
                    "% Semana": "{:,.1f}%",
                    "Horas Req.": "{:,.1f}h",
                    "Op. Req.": "{:,.1f}",
                    "Cuadrilla": "{:,.0f}",
                    "Balance": "{:+,.1f}"
                },
                total_row_val="TOTAL SEMANA",
                total_row_col="Día",
                max_height="340px"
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
    # PESTAÑA 3: REGISTRO DE EJECUTADO REAL EN CAMPO Y RPA (3 VISTAS INTEGRADAS)
    # -------------------------------------------------------------------------
    with tab_ejecutado:
        subtab_rpa, subtab_plano_camas, subtab_resumen_lotes = st.tabs([
            "🚜 3.1. Registro Cama a Cama y Emisión RPA",
            "📐 3.2. Plano Físico de Camas (Calibración)",
            "📊 3.3. Resumen Consolidado por Lote"
        ])

        # Catálogo maestro de variedades para autocompletado
        try:
            variedades_opts = [v[0] for v in db.query(Variedad.nombre).distinct().order_by(Variedad.nombre).all() if v[0]]
            map_var_flor = {v.nombre: v.flor for v in db.query(Variedad).all() if v.nombre}
        except Exception:
            variedades_opts = ["Spartak", "Amor Fancy", "Top Dollar", "Rio", "Celebrate", "Alma", "Delirock"]
            map_var_flor = {}

        # Cargar plano físico de camas
        if "df_informacion_camas" not in st.session_state:
            st.session_state["df_informacion_camas"] = cargar_informacion_camas()
        df_camas_global = st.session_state["df_informacion_camas"]

        # =====================================================================
        # SUBPESTAÑA 3.1: REGISTRO CAMA A CAMA Y GENERACIÓN PARA ROBOT RPA
        # =====================================================================
        with subtab_rpa:
            # 1. Obtener disponibilidad física base desde la BD / Excel
            if "df_camas_disp" not in st.session_state:
                df_camas_disp, camas_ocupadas, df_disp_bloques = obtener_disponibilidad_camas_campo(df_camas_global)
                st.session_state["df_camas_disp"] = df_camas_disp
                st.session_state["camas_ocupadas"] = camas_ocupadas
                st.session_state["df_disp_bloques"] = df_disp_bloques
            else:
                df_camas_disp = st.session_state["df_camas_disp"]
                camas_ocupadas = st.session_state["camas_ocupadas"]
                df_disp_bloques = st.session_state["df_disp_bloques"]

            session_key_det = f"df_siem_det_{cod_sem_siembra}"

            # 2. Inicializar DataFrame de ejecución limpio si no existe
            if session_key_det not in st.session_state:
                df_hist_ini = cargar_detalle_ejecucion_siembra(cod_sem_siembra)
                if not df_hist_ini.empty:
                    st.session_state[session_key_det] = df_hist_ini.copy()
                else:
                    st.session_state[session_key_det] = pd.DataFrame(columns=[
                        'Bloque', 'Lado', 'Cama', 'Flor', 'Variedad', 'Fecha_Siembra',
                        'Cama_Completa', 'Plantas_Linea', 'Cortinas', 'Lineas_Cortina',
                        'Plantas', 'Observaciones'
                    ])

            df_ejec_actual = st.session_state[session_key_det].copy().reset_index(drop=True)

            # 3. Calcular saldos reales de camas considerando lo registrado en la semana
            df_saldos_camas, camas_disponibles = calcular_disponibilidad_camas_con_saldos(
                df_camas_global, camas_ocupadas, df_ejec_actual
            )

            # 4. Obtener variedades programadas a partir del enraizamiento y calcular saldos dinámicos
            variedades_prog = obtener_variedades_programa_semanal(res_siembra)
            if not variedades_prog:
                variedades_prog = [{
                    'variedad': v, 'flor': map_var_flor.get(v, 'Estándar'), 'color': 'Mix',
                    'plantas_programadas': 0, 'camas_programadas': 0.0, 'bandejas_programadas': 0, 'bloque_sugerido': '01'
                } for v in variedades_opts]

            # Calcular balance decreciente de plántulas por variedad
            for v in variedades_prog:
                v_nom = v['variedad']
                v_meta = v['plantas_programadas']
                df_v = df_ejec_actual[df_ejec_actual['Variedad'] == v_nom]
                v_sem = int(pd.to_numeric(df_v['Plantas'], errors='coerce').fillna(0).sum()) if not df_v.empty else 0
                v['plantas_sembradas'] = v_sem
                v['camas_sembradas'] = len(df_v)
                v['saldo_pendiente'] = max(0, v_meta - v_sem)
                v['pct_cumplimiento'] = (v_sem / v_meta * 100.0) if v_meta > 0 else 0.0

            # 5. Tarjetas Fiori Horizon de Ejecución (122px)
            tot_pl_prog = kpis.get('total_plantas', 0)
            tot_camas_prog = kpis.get('total_camas', 0.0)

            tot_camas_ejec = len(df_ejec_actual[df_ejec_actual['Cama'].astype(str).str.strip().ne('')])
            tot_pl_ejec = int(pd.to_numeric(df_ejec_actual['Plantas'], errors='coerce').fillna(0).sum()) if tot_camas_ejec > 0 else 0
            pct_avance_pl = (tot_pl_ejec / tot_pl_prog * 100.0) if tot_pl_prog > 0 else 0.0

            camas_comp_count = len(df_ejec_actual[df_ejec_actual['Cama_Completa'].astype(str).str.lower().eq('si')])
            camas_parc_count = tot_camas_ejec - camas_comp_count

            vars_ejec_set = set(df_ejec_actual.loc[df_ejec_actual['Variedad'].astype(str).str.strip().ne(''), 'Variedad'].dropna().unique())
            vars_ejec_count = len(vars_ejec_set)
            vars_tot_prog = len(variedades_prog)

            k1_det, k2_det, k3_det = st.columns(3)
            with k1_det:
                col_bar_pl = "#047857" if pct_avance_pl >= 90 else ("#0070F2" if pct_avance_pl >= 40 else "#D97706")
                with st.container(border=True):
                    st.markdown(f"""
                    <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                        <div style="display: flex; justify-content: space-between; align-items: center;">
                            <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🌱 Plántulas Sembradas</span>
                            <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #ECFDF5; color: #047857;">Avance {pct_avance_pl:.1f}%</span>
                        </div>
                        <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                            {tot_pl_ejec:,d} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">/ {tot_pl_prog:,d} prog.</small>
                        </div>
                        <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                            <div style="width: {min(100.0, pct_avance_pl):.1f}%; height: 100%; background-color: {col_bar_pl}; border-radius: 3px;"></div>
                        </div>
                        <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                            Faltan por sembrar: <b>{max(0, tot_pl_prog - tot_pl_ejec):,d} plántulas</b>
                        </div>
                    </div>
                    """, unsafe_allow_html=True)

            with k2_det:
                with st.container(border=True):
                    st.markdown(f"""
                    <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                        <div style="display: flex; justify-content: space-between; align-items: center;">
                            <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🚜 Camas Registradas</span>
                            <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #E8F4FD; color: #0070F2;">Semana S{cod_sem_siembra[2:]}</span>
                        </div>
                        <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                            {tot_camas_ejec} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">camas asignadas</small>
                        </div>
                        <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                            <div style="width: {min(100.0, (tot_camas_ejec / tot_camas_prog * 100.0) if tot_camas_prog > 0 else 100.0):.1f}%; height: 100%; background-color: #0070F2; border-radius: 3px;"></div>
                        </div>
                        <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                            Desglose: <b>{camas_comp_count} completas</b> | <b>{camas_parc_count} parciales</b>
                        </div>
                    </div>
                    """, unsafe_allow_html=True)

            with k3_det:
                with st.container(border=True):
                    st.markdown(f"""
                    <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                        <div style="display: flex; justify-content: space-between; align-items: center;">
                            <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🏢 Variedades en Proceso</span>
                            <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #F3E8FF; color: #7C3AED;">Enraizamiento W-3</span>
                        </div>
                        <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                            {vars_ejec_count} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">de {vars_tot_prog} programadas</small>
                        </div>
                        <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                            <div style="width: {(vars_ejec_count / vars_tot_prog * 100.0) if vars_tot_prog > 0 else 0.0:.1f}%; height: 100%; background-color: #7C3AED; border-radius: 3px;"></div>
                        </div>
                        <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                            Camas disponibles en finca: <b>{len(camas_disponibles)} camas</b>
                        </div>
                    </div>
                    """, unsafe_allow_html=True)

            # -----------------------------------------------------------------
            # PASO 1: SELECCIONAR LA VARIEDAD PROGRAMADA (CON FILTRO POR GRUPO/FLOR Y SALDO DECRECIENTE)
            # -----------------------------------------------------------------
            st.markdown("")
            with st.container(border=True):
                st.markdown("<span style='font-size: 0.92rem; font-weight: 700; color: #1E293B;'>🌿 1. Seleccione la Variedad Programada para Registrar sus Camas</span>", unsafe_allow_html=True)

                c_v_fecha, c_v_grp, c_v_sel = st.columns([1.1, 1.2, 2.7], vertical_alignment="bottom")
                with c_v_fecha:
                    fecha_labor_dia = st.date_input(
                        "📅 Fecha de Labor:",
                        value=date.today(),
                        key=f"fecha_labor_val_{cod_sem_siembra}",
                        help="Fecha oficial en que la cuadrilla ejecutó el trasplante en campo."
                    )
                    fecha_labor_str = fecha_labor_dia.isoformat()

                with c_v_grp:
                    grupos_disp = ["Todos los Grupos"] + sorted(list(set([v.get('flor', 'Estándar') for v in variedades_prog if v.get('flor')])))
                    grupo_sel = st.selectbox(
                        "Filtrar por Grupo (Flor):",
                        options=grupos_disp,
                        index=0,
                        key=f"flt_grupo_var_{cod_sem_siembra}",
                        help="Filtre el catálogo de variedades por Grupo o Tipo de Flor (Cushion, Daisy, etc.)"
                    )

                # Filtrar variedades según el Grupo seleccionado
                if grupo_sel != "Todos los Grupos":
                    variedades_filtradas = [v for v in variedades_prog if v.get('flor') == grupo_sel]
                else:
                    variedades_filtradas = variedades_prog

                with c_v_sel:
                    opciones_var_labels = []
                    for v in variedades_filtradas:
                        if v['saldo_pendiente'] <= 0 and v['plantas_programadas'] > 0:
                            lbl = f"✅ {v['variedad']} — 100% COMPLETADA ({v['plantas_sembradas']:,d} pl. | 0 pendientes)"
                        elif v['plantas_sembradas'] > 0:
                            lbl = f"⏳ {v['variedad']} — Saldo: {v['saldo_pendiente']:,d} pl. ({v['plantas_sembradas']:,d} sembradas / {v['plantas_programadas']:,d} enraizadas)"
                        else:
                            lbl = f"🌱 {v['variedad']} — Saldo: {v['saldo_pendiente']:,d} pl. (0% sembradas | {v['flor']} - {v['color']})"
                        opciones_var_labels.append(lbl)

                    var_sel_idx = st.selectbox(
                        "Variedad a Sembrar (Plan Semanal de Enraizamiento):",
                        options=range(len(variedades_filtradas)),
                        format_func=lambda idx: opciones_var_labels[idx],
                        key=f"sel_var_prog_{cod_sem_siembra}_{grupo_sel}",
                        help="Seleccione la variedad programada. El saldo pendiente disminuye en tiempo real conforme se asignan camas."
                    )

                var_info_activa = variedades_filtradas[var_sel_idx]
                var_nombre_activo = var_info_activa['variedad']
                flor_activa = var_info_activa['flor']
                color_activo = var_info_activa['color']
                meta_pl_var = var_info_activa['plantas_programadas']
                meta_camas_var = var_info_activa['camas_programadas']
                pl_ejec_var = var_info_activa['plantas_sembradas']
                camas_ejec_var = var_info_activa['camas_sembradas']
                saldo_var_activo = var_info_activa['saldo_pendiente']
                pct_var_cumpl = var_info_activa['pct_cumplimiento']

                st.markdown(f"""
                <div style="background-color: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 6px; padding: 12px 16px; margin-top: 6px; display: flex; flex-wrap: wrap; gap: 16px; align-items: center; justify-content: space-between;">
                    <div>
                        <span style="font-size: 0.85rem; color: #64748B;">Especie Floral:</span>
                        <b style="font-size: 0.95rem; color: #047857; margin-left: 4px;">🌼 {flor_activa}</b>
                        <span style="margin-left: 12px; font-size: 0.85rem; color: #64748B;">Color:</span>
                        <b style="font-size: 0.90rem; color: #1E293B; margin-left: 4px;">🎨 {color_activo}</b>
                        <span style="margin-left: 12px; font-size: 0.85rem; color: #64748B;">Bloque Sugerido:</span>
                        <b style="font-size: 0.90rem; color: #0070F2; margin-left: 4px;">🏢 {var_info_activa.get('bloque_sugerido', '01')}</b>
                    </div>
                    <div style="display: flex; gap: 16px; align-items: center;">
                        <div>
                            <span style="font-size: 0.80rem; color: #64748B;">Total Enraizado:</span><br/>
                            <b style="font-size: 0.95rem; color: #1E293B;">{meta_pl_var:,d} pl. <small style="color: #64748B;">({meta_camas_var} c.)</small></b>
                        </div>
                        <div>
                            <span style="font-size: 0.80rem; color: #64748B;">Sembrado:</span><br/>
                            <b style="font-size: 0.95rem; color: #0070F2;">{pl_ejec_var:,d} pl. <small style="color: #64748B;">({camas_ejec_var} c. | {pct_var_cumpl:.1f}%)</small></b>
                        </div>
                        <div style="background-color: {'#ECFDF5' if saldo_var_activo > 0 else '#F1F5F9'}; padding: 4px 12px; border-radius: 6px; border: 1px solid {'#A7F3D0' if saldo_var_activo > 0 else '#CBD5E1'}; text-align: right;">
                            <span style="font-size: 0.76rem; font-weight: 600; color: {'#065F46' if saldo_var_activo > 0 else '#64748B'};">SALDO PENDIENTE:</span><br/>
                            <b style="font-size: 1.15rem; color: {'#047857' if saldo_var_activo > 0 else '#475569'};">{saldo_var_activo:,d} pl.</b>
                        </div>
                    </div>
                </div>
                """, unsafe_allow_html=True)

            # -----------------------------------------------------------------
            # PASO 2: ASIGNACIÓN DE CAMAS (INDIVIDUAL O EN BLOQUE / LOTE)
            # -----------------------------------------------------------------
            st.markdown("")
            with st.container(border=True):
                st.markdown(f"<span style='font-size: 0.92rem; font-weight: 700; color: #1E293B;'>🚜 2. Asignación de Camas para {var_nombre_activo} (Individual o Siembra en Bloque)</span>", unsafe_allow_html=True)

                col_flt_b, col_flt_l, col_sel_camas = st.columns([1.1, 1.1, 2.8], vertical_alignment="center")
                with col_flt_b:
                    bloques_unicos = ["Todos"] + sorted(list(set([c['Bloque'] for c in camas_disponibles])))
                    filtro_b_sel = st.selectbox(
                        "Filtrar Bloque:",
                        options=bloques_unicos,
                        index=0,
                        key=f"flt_blq_asig_{cod_sem_siembra}"
                    )
                with col_flt_l:
                    filtro_l_sel = st.selectbox(
                        "Filtrar Lado:",
                        options=["Todos", "A", "B"],
                        index=0,
                        key=f"flt_lado_asig_{cod_sem_siembra}"
                    )

                camas_candidatas = [
                    c for c in camas_disponibles
                    if (filtro_b_sel == "Todos" or c['Bloque'] == filtro_b_sel)
                    and (filtro_l_sel == "Todos" or c['Lado'] == filtro_l_sel)
                ]

                # Selector por Rango Rápido en Bloque
                rango_key_prefix = f"rng_{cod_sem_siembra}_{filtro_b_sel}"
                with st.expander(f"⚡ Asistente de Selección Rápida por Rango (Bloque {filtro_b_sel})", expanded=False):
                    st.caption("Seleccione automáticamente un grupo continuo de camas disponibles para sembrar en bloque.")
                    r_c1, r_c2, r_c3, r_c4 = st.columns([1.2, 1.2, 1.2, 1.4], vertical_alignment="bottom")
                    with r_c1:
                        c_desde = st.number_input("Desde Cama #:", min_value=1, max_value=120, value=1, step=1, key=f"{rango_key_prefix}_desde")
                    with r_c2:
                        c_hasta = st.number_input("Hasta Cama #:", min_value=1, max_value=120, value=10, step=1, key=f"{rango_key_prefix}_hasta")
                    with r_c3:
                        lado_rango = st.selectbox("Lado:", options=["Ambos (A y B)", "Solo A", "Solo B"], key=f"{rango_key_prefix}_lado")
                    with r_c4:
                        if st.button("🎯 Cargar Rango", key=f"{rango_key_prefix}_btn", width="stretch"):
                            camas_en_rango = []
                            for c in camas_candidatas:
                                try:
                                    num_c = int(c['Cama'])
                                    if c_desde <= num_c <= c_hasta:
                                        if lado_rango == "Ambos (A y B)" or (lado_rango == "Solo A" and c['Lado'] == "A") or (lado_rango == "Solo B" and c['Lado'] == "B"):
                                            camas_en_rango.append(c['cod_cama'])
                                except (ValueError, TypeError):
                                    pass
                            st.session_state[f"selected_camas_batch_{cod_sem_siembra}"] = camas_en_rango
                            st.rerun()

                # Obtener selección predeterminada de la sesión si viene de rango
                default_sel_camas = []
                stored_batch = st.session_state.get(f"selected_camas_batch_{cod_sem_siembra}", [])
                if stored_batch:
                    default_sel_camas = [c for c in camas_candidatas if c['cod_cama'] in stored_batch]

                with col_sel_camas:
                    if not camas_candidatas:
                        st.warning("⚠️ No hay camas libres o parciales con saldo disponible en el bloque seleccionado.")
                        camas_elegidas = []
                    else:
                        camas_elegidas = st.multiselect(
                            "Seleccione una o varias Camas Disponibles (Siembra en Bloque):",
                            options=camas_candidatas,
                            default=default_sel_camas if default_sel_camas else ([camas_candidatas[0]] if camas_candidatas else []),
                            format_func=lambda c: c['label'],
                            key=f"sel_camas_multi_{cod_sem_siembra}_{var_nombre_activo}_{filtro_b_sel}_{filtro_l_sel}"
                        )

                if camas_elegidas:
                    # Si solo se seleccionó una cama, habilitar el calibrador físico si se requiere
                    if len(camas_elegidas) == 1:
                        cama_unica = camas_elegidas[0]
                        concat_u = cama_unica['Concat']
                        with st.expander(f"📐 Parametrización y Calibración Física de la Cama {cama_unica['cod_cama']}", expanded=False):
                            st.caption("Ajuste las **Cortinas** y las **Líneas Totales** de la cama según la medición física de campo. El sistema calcula automáticamente el ratio **Líneas/Cortina**.")
                            p_col1, p_col2, p_col3, p_col4 = st.columns([1.2, 1.3, 1.4, 1.3], vertical_alignment="bottom")
                            with p_col1:
                                cort_calib = st.number_input(
                                    "Cortinas:",
                                    min_value=1.0, max_value=20.0,
                                    value=float(cama_unica.get('Capacidad_Cortinas', 10.0)),
                                    step=0.5, key=f"calib_cort_{concat_u}"
                                )
                            with p_col2:
                                val_lin_init = float(cama_unica.get('Lineas', cama_unica.get('Capacidad_Cortinas', 10.0) * cama_unica.get('Lineas_Cortina', 21.3)))
                                lineas_calib = st.number_input(
                                    "Líneas Totales:",
                                    min_value=10.0, max_value=800.0,
                                    value=val_lin_init,
                                    step=1.0, key=f"calib_lineas_{concat_u}"
                                )
                            lin_cort_calc = round((lineas_calib / cort_calib), 2) if cort_calib > 0 else 0.0
                            with p_col3:
                                st.metric(
                                    label="Lín / Cortina (Automático):",
                                    value=f"{lin_cort_calc:.2f}",
                                    help="Ratio técnico calculado automáticamente como Líneas Totales / Cortinas."
                                )
                            with p_col4:
                                if st.button("💾 Guardar Calibración", key=f"btn_calib_{concat_u}", width="stretch"):
                                    res_calib = actualizar_geometria_cama_en_db(concat_u, cort_calib, lin_cort_calc, lineas=lineas_calib)
                                    if res_calib.get("status") == "success":
                                        if "df_informacion_camas" in st.session_state:
                                            del st.session_state["df_informacion_camas"]
                                        if "df_camas_disp" in st.session_state:
                                            del st.session_state["df_camas_disp"]
                                        st.success(res_calib["message"])
                                        st.rerun()
                                    else:
                                        st.error(res_calib.get("message", "Error al calibrar"))

                    # Parámetros de labor aplicados al lote de camas
                    c_in1, c_in2, c_in3, c_in4 = st.columns([1.2, 1.2, 1.2, 1.4], vertical_alignment="bottom")

                    # Detección agronómica de densidad: si alguna cama tiene líneas altas (>250 líneas)
                    tiene_camas_altas = any(c['Lineas_Cortina'] > 26.0 for c in camas_elegidas)
                    densidad_sugerida = 17 if tiene_camas_altas else 24

                    with c_in1:
                        densidad_pl_linea = st.number_input(
                            "Pl / Línea (Campo):",
                            min_value=12,
                            max_value=36,
                            value=densidad_sugerida,
                            step=1,
                            key=f"pl_linea_in_batch_{cod_sem_siembra}_{var_nombre_activo}",
                            help="Dato real de densidad sembrada en campo. Para camas con más de 250 líneas se recomienda 16 o 17 pl/línea para no exceder ~4,600 plántulas."
                        )

                    with c_in2:
                        todas_libres = all(c['Estado'] == 'Libre' for c in camas_elegidas)
                        es_cama_completa = st.selectbox(
                            "¿Camas Completas?:",
                            options=["Si", "No"],
                            index=0 if todas_libres else 1,
                            key=f"cama_comp_in_batch_{cod_sem_siembra}_{var_nombre_activo}",
                            help="Si selecciona 'Si', cada cama toma todo su saldo restante disponible."
                        )

                    with c_in3:
                        if es_cama_completa == "Si":
                            st.text_input(
                                "Cortinas a Sembrar:",
                                value="Todo el saldo por cama",
                                disabled=True,
                                key=f"cort_disp_txt_batch_{cod_sem_siembra}"
                            )
                            cortinas_manual = None
                        else:
                            cortinas_manual = st.number_input(
                                "Cortinas por Cama:",
                                min_value=0.5,
                                max_value=10.0,
                                value=5.0,
                                step=0.5,
                                key=f"cort_parc_in_batch_{cod_sem_siembra}",
                                help="Ingrese las cortinas a sembrar por cama (se acota al saldo de cada una)."
                            )

                    # Cálculo en vivo para cada cama seleccionada
                    detalles_calculo = []
                    total_plantas_lote = 0
                    camas_con_sobredensidad = []

                    for c in camas_elegidas:
                        saldo_c = float(c['Saldo_Cortinas'])
                        lin_c = float(c['Lineas_Cortina'])
                        if es_cama_completa == "Si":
                            cort_c = saldo_c
                        else:
                            cort_c = min(float(cortinas_manual or 5.0), saldo_c)

                        pl_c = int(float(lin_c) * float(cort_c) * int(densidad_pl_linea))
                        total_plantas_lote += pl_c
                        llena_c = (cort_c >= (saldo_c - 0.001))

                        if pl_c > 5400:
                            camas_con_sobredensidad.append(f"{c['cod_cama']} ({pl_c:,d} pl.)")

                        detalles_calculo.append({
                            'cama_obj': c,
                            'cortinas': cort_c,
                            'lineas_cortina': lin_c,
                            'plantas': pl_c,
                            'llena': llena_c
                        })

                    # Control para no registrar más de lo enraizado
                    variedad_completada = (saldo_var_activo <= 0 and meta_pl_var > 0)
                    excede_enraizado = (total_plantas_lote > saldo_var_activo and saldo_var_activo > 0)

                    permitir_excedente = False
                    if excede_enraizado or variedad_completada:
                        if variedad_completada:
                            st.warning(f"⛔ **Variedad 100% Completada:** Ya se sembraron las {meta_pl_var:,d} plántulas enraizadas para {var_nombre_activo}.")
                        else:
                            st.warning(f"⚠️ **Exceso sobre lo Enraizado:** El lote calcula **{total_plantas_lote:,d} plántulas**, superando el saldo disponible (**{saldo_var_activo:,d} pl.**) en {total_plantas_lote - saldo_var_activo:,d} pl.")
                        permitir_excedente = st.checkbox("Autorizar registro de plántulas adicionales sobre el programa de enraizamiento", value=False, key=f"chk_exced_batch_{cod_sem_siembra}")

                    with c_in4:
                        btn_deshabilitado = (variedad_completada and not permitir_excedente) or (excede_enraizado and not permitir_excedente)
                        btn_asignar = st.button(
                            f"➕ Asignar Lote ({len(camas_elegidas)} camas)",
                            type="primary",
                            disabled=btn_deshabilitado,
                            width="stretch",
                            key=f"btn_asig_batch_{cod_sem_siembra}_{var_nombre_activo}",
                            help=f"Registra {len(camas_elegidas)} camas con un total de {total_plantas_lote:,d} plantas para {var_nombre_activo}."
                        )

                    # Advertencia agronómica si alguna cama excede la capacidad normal de ~5,200 pl.
                    if camas_con_sobredensidad:
                        st.info(f"💡 **Recomendación Agronómica de Campo:** Las siguientes camas calculan más de 5,400 plántulas: **{', '.join(camas_con_sobredensidad)}**. "
                                f"Debido a que cuentan con más de 250 líneas físicas, en campo se utiliza **16 o 17 pl/línea** para mantener la densidad estándar de ~4,600 a 4,900 plántulas.")

                    prom_cama = total_plantas_lote // len(camas_elegidas) if camas_elegidas else 0
                    st.markdown(f"""
                    <div style="font-size: 0.82rem; color: #334155; margin-top: 6px;">
                        🧮 <b>Resumen del Lote:</b> <b>{len(camas_elegidas)} camas seleccionadas</b> = <b style="color: #047857; font-size: 0.95rem;">{total_plantas_lote:,d} plántulas totales</b> (Promedio: {prom_cama:,d} pl/cama) | Fórmula Oficial RPA: INT( Lín/cort × Cortinas × Pl/Línea )
                    </div>
                    """, unsafe_allow_html=True)

                    if btn_asignar:
                        nuevas_filas = []
                        for d in detalles_calculo:
                            c_item = d['cama_obj']
                            nuevas_filas.append({
                                'Bloque': c_item['Bloque'],
                                'Lado': c_item['Lado'],
                                'Cama': c_item['Cama'],
                                'Flor': flor_activa,
                                'Variedad': var_nombre_activo,
                                'Fecha_Siembra': fecha_labor_str,
                                'Cama_Completa': "Si" if d['llena'] else "No",
                                'Plantas_Linea': int(densidad_pl_linea),
                                'Cortinas': float(d['cortinas']),
                                'Lineas_Cortina': float(d['lineas_cortina']),
                                'Plantas': int(d['plantas']),
                                'Observaciones': 'Siembra en bloque' if len(camas_elegidas) > 1 else ''
                            })
                        df_nueva_lista = pd.concat([df_ejec_actual, pd.DataFrame(nuevas_filas)], ignore_index=True)
                        st.session_state[session_key_det] = df_nueva_lista
                        if f"selected_camas_batch_{cod_sem_siembra}" in st.session_state:
                            del st.session_state[f"selected_camas_batch_{cod_sem_siembra}"]
                        st.success(f"✅ Se asignaron exitosamente {len(camas_elegidas)} camas a {var_nombre_activo} ({total_plantas_lote:,d} plantas). Saldo de variedad actualizado.")
                        st.rerun()

            # -----------------------------------------------------------------
            # PASO 3: TABLA DE CAMAS REGISTRADAS Y CONSOLIDADO DE LA SEMANA
            # -----------------------------------------------------------------
            st.markdown("")
            df_var_ejec_actual = df_ejec_actual[df_ejec_actual['Variedad'] == var_nombre_activo]
            tab_var_camas, tab_todo_plano = st.tabs([
                f"📋 Camas de {var_nombre_activo} ({len(df_var_ejec_actual)} camas | {pl_ejec_var:,d} pl.)",
                f"🌐 Plano Consolidado Semanal ({len(df_ejec_actual)} camas registradas)"
            ])

            with tab_var_camas:
                if df_var_ejec_actual.empty:
                    st.info(f"💡 Aún no se han asignado camas para **{var_nombre_activo}** en esta semana. Seleccione una o varias camas en el paso 2 y presione '➕ Asignar Lote'.")
                else:
                    cols_ver = ['Bloque', 'Lado', 'Cama', 'Fecha_Siembra', 'Cama_Completa', 'Plantas_Linea', 'Cortinas', 'Lineas_Cortina', 'Plantas']
                    cols_ver = [c for c in cols_ver if c in df_var_ejec_actual.columns]
                    st.dataframe(df_var_ejec_actual[cols_ver], hide_index=True, width="stretch")

                    c_del1, c_del2 = st.columns([3.0, 1.0])
                    with c_del2:
                        if st.button(f"🗑️ Limpiar Camas de {var_nombre_activo}", type="secondary", width="stretch", key=f"btn_clear_{var_nombre_activo}"):
                            df_restante = df_ejec_actual[df_ejec_actual['Variedad'] != var_nombre_activo].copy()
                            st.session_state[session_key_det] = df_restante
                            st.success(f"Camas de {var_nombre_activo} eliminadas.")
                            st.rerun()

            with tab_todo_plano:
                if df_ejec_actual.empty:
                    st.info("💡 No hay camas registradas para esta semana de siembra.")
                else:
                    c_f_pl1, c_f_pl2, c_f_pl3 = st.columns([1.3, 1.2, 1.5], vertical_alignment="bottom")
                    with c_f_pl1:
                        grps_plano = ["Todos los Grupos"] + sorted(list(df_ejec_actual['Flor'].dropna().unique()))
                        flt_grp_plano = st.selectbox("Filtrar por Grupo (Flor):", options=grps_plano, key=f"flt_pl_grp_{cod_sem_siembra}")
                    with c_f_pl2:
                        blqs_plano = ["Todos los Bloques"] + sorted(list(df_ejec_actual['Bloque'].dropna().unique()))
                        flt_blq_plano = st.selectbox("Filtrar por Bloque:", options=blqs_plano, key=f"flt_pl_blq_{cod_sem_siembra}")
                    with c_f_pl3:
                        vars_plano = ["Todas las Variedades"] + sorted(list(df_ejec_actual['Variedad'].dropna().unique()))
                        flt_var_plano = st.selectbox("Filtrar por Variedad:", options=vars_plano, key=f"flt_pl_var_{cod_sem_siembra}")

                    df_plano_view = df_ejec_actual.copy()
                    if flt_grp_plano != "Todos los Grupos":
                        df_plano_view = df_plano_view[df_plano_view['Flor'] == flt_grp_plano]
                    if flt_blq_plano != "Todos los Bloques":
                        df_plano_view = df_plano_view[df_plano_view['Bloque'] == flt_blq_plano]
                    if flt_var_plano != "Todas las Variedades":
                        df_plano_view = df_plano_view[df_plano_view['Variedad'] == flt_var_plano]

                    tot_pl_flt = int(pd.to_numeric(df_plano_view['Plantas'], errors='coerce').fillna(0).sum())
                    st.caption(f"Mostrando **{len(df_plano_view)} camas** ({tot_pl_flt:,d} plantas registradas)")

                    cols_todo = ['Fecha_Siembra', 'Bloque', 'Lado', 'Cama', 'Flor', 'Variedad', 'Cama_Completa', 'Plantas_Linea', 'Cortinas', 'Lineas_Cortina', 'Plantas']
                    cols_todo = [c for c in cols_todo if c in df_plano_view.columns]
                    st.dataframe(df_plano_view[cols_todo], hide_index=True, width="stretch")

            # -----------------------------------------------------------------
            # PASO 4: BOTONERA DE GUARDADO, LIMPIEZA Y EMISIÓN PARA ROBOT RPA
            # -----------------------------------------------------------------
            st.markdown("")
            c_chk_sav, c_btn_sav, c_btn_rpa, c_btn_clean = st.columns([1.8, 1.0, 1.2, 1.0], vertical_alignment="center")

            with c_chk_sav:
                confirma_guardado = st.checkbox(
                    "🔒 **Confirmación:** Autorizo la fusión segura de la ejecución en la base de datos.",
                    value=False,
                    key=f"chk_confirma_siem_{cod_sem_siembra}",
                    help="Habilita el guardado asegurando que las camas no se dupliquen ni sobreescriban días previos de la semana."
                )

            with c_btn_sav:
                btn_save_act = st.button(
                    "💾 Guardar",
                    type="primary" if confirma_guardado else "secondary",
                    disabled=not confirma_guardado,
                    width="stretch",
                    key=f"btn_save_beds_{cod_sem_siembra}"
                )

            with c_btn_rpa:
                btn_rpa_act = st.button(
                    "🚀 Emitir RPA",
                    type="primary",
                    width="stretch",
                    key=f"btn_gen_rpa_main_{cod_sem_siembra}",
                    help="Genera el archivo oficial de ingesta para el robot RPA."
                )

            with c_btn_clean:
                btn_clean_all = st.button(
                    "🧹 Limpiar Todo",
                    type="secondary",
                    width="stretch",
                    key=f"btn_clean_all_beds_{cod_sem_siembra}",
                    help="Borra las siembras de prueba registradas para reiniciar la semana limpia."
                )

            if btn_clean_all:
                st.session_state[session_key_det] = pd.DataFrame(columns=[
                    'Bloque', 'Lado', 'Cama', 'Flor', 'Variedad', 'Fecha_Siembra',
                    'Cama_Completa', 'Plantas_Linea', 'Cortinas', 'Lineas_Cortina',
                    'Plantas', 'Observaciones'
                ])
                cols_vacias = [
                    'Semana_Siembra', 'Fecha_Siembra', 'Bloque', 'Lado', 'Cama', 'Flor', 'Variedad',
                    'Cama_Completa', 'Plantas_Linea', 'Cortinas', 'Lineas_Cortina', 'Plantas',
                    'Observaciones', 'Fecha_Registro'
                ]
                pd.DataFrame(columns=cols_vacias).to_csv(ARCHIVO_EJECUCION_REAL_SIEMBRA_DETALLE, index=False, encoding='utf-8')
                try:
                    from app.core.database import SessionLocal
                    from app.models.models import EjecucionSiembraDetalle
                    db_cl = SessionLocal()
                    try:
                        db_cl.query(EjecucionSiembraDetalle).delete()
                        db_cl.commit()
                    finally:
                        db_cl.close()
                except Exception:
                    pass
                if "df_camas_disp" in st.session_state:
                    del st.session_state["df_camas_disp"]
                st.success("🧹 Registro de siembras de la semana limpiado por completo.")
                st.rerun()

            if btn_save_act:
                filas_guardar = df_ejec_actual[
                    df_ejec_actual['Cama'].astype(str).str.strip().ne('') &
                    df_ejec_actual['Variedad'].astype(str).str.strip().ne('')
                ].copy()

                if filas_guardar.empty:
                    st.warning("⚠️ No hay camas registradas para guardar.")
                else:
                    res_det = guardar_detalle_ejecucion_siembra(cod_sem_siembra, filas_guardar)
                    if res_det.get("status") == "success":
                        if "df_camas_disp" in st.session_state:
                            del st.session_state["df_camas_disp"]
                        st.success(f"✅ {res_det['message']}")
                        st.rerun()
                    else:
                        st.error(f"❌ Error al guardar: {res_det.get('message', 'Error desconocido')}")

            if btn_rpa_act:
                filas_rpa = df_ejec_actual[
                    df_ejec_actual['Cama'].astype(str).str.strip().ne('') &
                    df_ejec_actual['Variedad'].astype(str).str.strip().ne('')
                ].copy()

                if filas_rpa.empty:
                    st.error("⛔ No hay camas registradas para generar el archivo del robot.")
                else:
                    df_proc, m_proc = verificar_y_completar_detalle_siembra(
                        filas_rpa, df_camas_global, {v['variedad']: v['flor'] for v in variedades_prog},
                        fecha_labor_str, dict_ocupadas=camas_ocupadas
                    )
                    res_rpa = generar_archivo_rpa_siembras(df_proc)
                    if res_rpa.get("status") == "success":
                        guardar_detalle_ejecucion_siembra(cod_sem_siembra, df_proc)
                        st.success(f"🎉 **¡Archivo oficial RPA generado exitosamente!** ({res_rpa['num_registros']} camas procesadas)")
                        if res_rpa.get("ruta_guardada"):
                            st.info(f"📂 **Depositado en SharePoint:** `{res_rpa.get('ruta_guardada') or RUTA_SHAREPOINT_SIEMBRAS}`.")

                        st.download_button(
                            label=f"⬇️ Descargar Copia ({res_rpa['nombre_archivo']})",
                            data=res_rpa['bytes'],
                            file_name=res_rpa['nombre_archivo'],
                            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                            key=f"btn_down_rpa_{cod_sem_siembra}",
                            type="primary"
                        )
                    else:
                        st.error(f"❌ Error al generar archivo RPA: {res_rpa.get('message', 'Error desconocido')}")


        # SUBPESTAÑA 3.2: PLANO FÍSICO DE CAMAS (CALIBRACIÓN CORTINAS Y LÍNEAS)
        # =====================================================================
        with subtab_plano_camas:
            st.subheader("📐 Plano Físico de Camas — Calibración de Parámetros de Campo")
            st.caption("Consulte y actualice los parámetros geométricos de las camas de la finca. "
                       "El operario registra aquí las **Cortinas** y el total de **Líneas** por cama. "
                       "El sistema calcula automáticamente el ratio técnico **Líneas/Cortina** para determinar con precisión la densidad de siembra.")

            # Filtros superiores del plano
            c_pf1, c_pf2, c_pf3 = st.columns([1.5, 1.5, 2.0])
            with c_pf1:
                filtro_blq_plano = st.selectbox(
                    "Filtrar por Bloque:",
                    options=["Todos", "01", "02", "03", "04", "05", "06"],
                    key="plano_filtro_blq"
                )
            with c_pf2:
                filtro_lado_plano = st.selectbox(
                    "Filtrar por Lado:",
                    options=["Todos", "A", "B"],
                    key="plano_filtro_lado"
                )
            with c_pf3:
                filtro_est_plano = st.selectbox(
                    "Estado de Calibración de Líneas:",
                    options=["Todas las camas", "⚠️ Solo pendientes sin líneas", "✅ Solo camas calibradas"],
                    key="plano_filtro_estado"
                )

            # Aplicar filtros
            df_camas_view = df_camas_global.copy()
            if filtro_blq_plano != "Todos":
                df_camas_view = df_camas_view[df_camas_view['Bloque'] == filtro_blq_plano]
            if filtro_lado_plano != "Todos":
                df_camas_view = df_camas_view[df_camas_view['Lado'] == filtro_lado_plano]
            if filtro_est_plano == "⚠️ Solo pendientes sin líneas":
                df_camas_view = df_camas_view[df_camas_view['Lineas'].isnull()]
            elif filtro_est_plano == "✅ Solo camas calibradas":
                df_camas_view = df_camas_view[df_camas_view['Lineas'].notnull()]

            # 4 Tarjetas Métricas Fiori Horizon (122px) para el Plano
            tot_camas_censo = len(df_camas_global)
            tot_calibradas = int(df_camas_global['Lineas'].notnull().sum())
            tot_pendientes = tot_camas_censo - tot_calibradas
            prom_lin_cort = float(df_camas_global['Lineas_Cortina'].dropna().mean()) if tot_calibradas > 0 else 21.3

            pk1, pk2, pk3, pk4 = st.columns(4)
            with pk1:
                with st.container(border=True):
                    st.markdown(f"""
                    <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                        <div style="display: flex; justify-content: space-between; align-items: center;">
                            <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🏛️ Total Camas Finca</span>
                            <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #E8F4FD; color: #0070F2;">Censo 100%</span>
                        </div>
                        <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                            {tot_camas_censo} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">camas</small>
                        </div>
                        <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                            <div style="width: 100%; height: 100%; background-color: #0070F2; border-radius: 3px;"></div>
                        </div>
                        <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                            Bloques: <b>B01 a B06 (CH)</b>
                        </div>
                    </div>
                    """, unsafe_allow_html=True)

            with pk2:
                pct_calib = (tot_calibradas / tot_camas_censo * 100.0) if tot_camas_censo > 0 else 0.0
                with st.container(border=True):
                    st.markdown(f"""
                    <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                        <div style="display: flex; justify-content: space-between; align-items: center;">
                            <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">📏 Camas Calibradas</span>
                            <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #ECFDF5; color: #047857;">{pct_calib:.1f}%</span>
                        </div>
                        <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                            {tot_calibradas} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">con líneas</small>
                        </div>
                        <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                            <div style="width: {pct_calib:.1f}%; height: 100%; background-color: #047857; border-radius: 3px;"></div>
                        </div>
                        <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                            Camas con medición exacta en campo
                        </div>
                    </div>
                    """, unsafe_allow_html=True)

            with pk3:
                col_p_num = "#047857" if tot_pendientes == 0 else "#D97706"
                with st.container(border=True):
                    st.markdown(f"""
                    <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                        <div style="display: flex; justify-content: space-between; align-items: center;">
                            <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">⏳ Pendientes por Medir</span>
                            <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: {col_p_num}20; color: {col_p_num};">{tot_pendientes} camas</span>
                        </div>
                        <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                            {tot_pendientes} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">sin líneas</small>
                        </div>
                        <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                            <div style="width: {(tot_pendientes / tot_camas_censo * 100.0) if tot_camas_censo > 0 else 0:.1f}%; height: 100%; background-color: {col_p_num}; border-radius: 3px;"></div>
                        </div>
                        <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                            Requiere registro de líneas en campo
                        </div>
                    </div>
                    """, unsafe_allow_html=True)

            with pk4:
                with st.container(border=True):
                    st.markdown(f"""
                    <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                        <div style="display: flex; justify-content: space-between; align-items: center;">
                            <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">📊 Promedio Líneas/Cortina</span>
                            <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #F3E8FF; color: #7C3AED;">Finca CH</span>
                        </div>
                        <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                            {prom_lin_cort:.2f} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">lín/cort</small>
                        </div>
                        <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                            <div style="width: 100%; height: 100%; background-color: #7C3AED; border-radius: 3px;"></div>
                        </div>
                        <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                            Ratio técnico para cálculo de plantas
                        </div>
                    </div>
                    """, unsafe_allow_html=True)

            st.markdown("")
            st.info("💡 **Guía de Calibración:** Modifique el número de **Cortinas** o digite el total de **Líneas** de cualquier cama. "
                    "El ratio **Líneas/Cortina** se recalculará automáticamente. Al finalizar, presione **'Guardar Calibración de Camas'** para actualizar el plano.")

            cols_plano_editor = ['Concat', 'Bloque', 'Lado', 'Nave', 'Cama', 'Area', 'Cortinas', 'Lineas', 'Lineas_Cortina']
            df_camas_editado = st.data_editor(
                df_camas_view[cols_plano_editor],
                column_config={
                    "Concat": st.column_config.TextColumn("Código Cama", disabled=True),
                    "Bloque": st.column_config.TextColumn("Bloque", disabled=True),
                    "Lado": st.column_config.TextColumn("Lado", disabled=True),
                    "Nave": st.column_config.TextColumn("Nave", disabled=True),
                    "Cama": st.column_config.TextColumn("Cama", disabled=True),
                    "Area": st.column_config.NumberColumn("Área (m²)", format="%.2f", disabled=True),
                    "Cortinas": st.column_config.NumberColumn("Cortinas", format="%.1f", min_value=1.0, max_value=25.0, step=0.5, required=True),
                    "Lineas": st.column_config.NumberColumn("Líneas Totales", format="%.1f", min_value=0.0, max_value=800.0, step=1.0),
                    "Lineas_Cortina": st.column_config.NumberColumn("Líneas / Cortina", format="%.2f", disabled=True)
                },
                hide_index=True,
                width="stretch",
                key="editor_plano_camas"
            )

            if st.button("💾 Guardar Calibración de Camas en Plano Físico", type="primary", key="btn_save_plano_camas"):
                # Actualizar las filas editadas en el catálogo global
                for _, r_ed in df_camas_editado.iterrows():
                    c_id = r_ed['Concat']
                    m_idx = df_camas_global[df_camas_global['Concat'] == c_id].index
                    if not m_idx.empty:
                        df_camas_global.loc[m_idx, 'Cortinas'] = r_ed['Cortinas']
                        df_camas_global.loc[m_idx, 'Lineas'] = r_ed['Lineas']

                res_sc = guardar_informacion_camas(df_camas_global)
                if res_sc.get("status") == "success":
                    st.session_state["df_informacion_camas"] = cargar_informacion_camas()
                    st.success(f"✅ {res_sc['message']}")
                    st.rerun()
                else:
                    st.error(f"❌ Error al guardar plano de camas: {res_sc.get('message', 'Error desconocido')}")

        # =====================================================================
        # SUBPESTAÑA 3.3: RESUMEN CONSOLIDADO POR LOTE (COMPATIBILIDAD FIORI)
        # =====================================================================
        with subtab_resumen_lotes:
            c_head_ej1, c_head_ej2 = st.columns([2.5, 1.5], vertical_alignment="bottom")
            with c_head_ej1:
                st.subheader(f"📊 Resumen Consolidado por Lote — Siembra {res_siembra['semana_siembra_label']}")
                st.caption("Consulte y ajuste el cumplimiento por variedad y bloque receptor.")
            with c_head_ej2:
                modo_edicion_siembra = st.toggle("✏️ Habilitar Ajuste por Lote", value=False, key=f"toggle_edit_siem_{cod_sem_siembra}")

            session_key_siem = f"df_ejec_siembra_{cod_sem_siembra}"
            if session_key_siem not in st.session_state:
                df_guardado = cargar_ejecucion_real_siembra(cod_sem_siembra)
                if df_guardado is not None and not df_guardado.empty:
                    st.session_state[session_key_siem] = df_guardado
                else:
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

            cols_editor = [
                "Dia_Programado", "Flor", "Color", "Variedad",
                "Camas_Campo", "Camas_Reales",
                "Plantas_Sembradas", "Plantas_Reales",
                "Bloque_Destino", "Bloque_Real", "Dia_Real",
                "Merma_Trasplante_%", "Observaciones"
            ]
            cols_editor = [c for c in cols_editor if c in df_ej_actual.columns]

            if not modo_edicion_siembra:
                st.info("🔒 **Modo Protegido:** Consulta de cumplimiento consolidado por lote. Para modificar camas físicas para el RPA use la pestaña **3.1**.")
                df_ejec_fiori = df_ej_actual[cols_editor].rename(columns={
                    "Dia_Programado": "Día Prog.",
                    "Flor": "Flor",
                    "Color": "Color",
                    "Variedad": "Variedad",
                    "Camas_Campo": "Camas Prog.",
                    "Camas_Reales": "Camas Reales",
                    "Plantas_Sembradas": "Plántulas Prog.",
                    "Plantas_Reales": "Plántulas Reales",
                    "Bloque_Destino": "Bloque Prog.",
                    "Bloque_Real": "Bloque Real",
                    "Dia_Real": "Día Real",
                    "Merma_Trasplante_%": "Merma (%)",
                    "Observaciones": "Observaciones"
                })
                row_tot_ej = {
                    "Día Prog.": "TOTAL GENERAL",
                    "Flor": "-",
                    "Color": "-",
                    "Variedad": f"{len(df_ej_actual)} Variedades",
                    "Camas Prog.": round(float(df_ej_actual['Camas_Campo'].sum()), 1),
                    "Camas Reales": round(float(df_ej_actual['Camas_Reales'].sum()), 1),
                    "Plántulas Prog.": int(df_ej_actual['Plantas_Sembradas'].sum()),
                    "Plántulas Reales": int(df_ej_actual['Plantas_Reales'].sum()),
                    "Bloque Prog.": "-",
                    "Bloque Real": "-",
                    "Día Real": "-",
                    "Merma (%)": round(float(df_ej_actual['Merma_Trasplante_%'].mean()), 1) if 'Merma_Trasplante_%' in df_ej_actual.columns else 0.0,
                    "Observaciones": ""
                }
                df_ejec_fiori = pd.concat([df_ejec_fiori, pd.DataFrame([row_tot_ej])], ignore_index=True)

                render_fiori_table_html(
                    df_ejec_fiori,
                    numeric_cols=["Camas Prog.", "Camas Reales", "Plántulas Prog.", "Plántulas Reales", "Merma (%)"],
                    format_dict={
                        "Camas Prog.": "{:,.1f}",
                        "Camas Reales": "{:,.1f}",
                        "Plántulas Prog.": "{:,.0f}",
                        "Plántulas Reales": "{:,.0f}",
                        "Merma (%)": "{:,.1f}%"
                    },
                    total_row_val="TOTAL GENERAL",
                    total_row_col="Día Prog.",
                    max_height="420px"
                )
            else:
                opciones_bloques = ["Bloque 01", "Bloque 02", "Bloque 03", "Bloque 04", "Bloque 05", "Bloque 06", "Invernadero"]
                if 'Bloque_Real' in df_ej_actual.columns:
                    for b_exist in df_ej_actual['Bloque_Real'].dropna().unique():
                        b_str = str(b_exist).strip()
                        if b_str and b_str not in opciones_bloques:
                            opciones_bloques.append(b_str)

                df_editado = st.data_editor(
                    df_ej_actual[cols_editor],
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
                        "Bloque_Real": st.column_config.SelectboxColumn("Bloque Real", help="Seleccione el bloque definitivo donde se ejecutó la siembra", options=opciones_bloques, required=True),
                        "Dia_Real": st.column_config.SelectboxColumn("Día Real", options=["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado"]),
                        "Merma_Trasplante_%": st.column_config.NumberColumn("Merma Trasplante (%)", format="%.1f%%", min_value=0.0, max_value=50.0, step=0.1),
                        "Observaciones": st.column_config.TextColumn("Observaciones de Campo")
                    },
                    hide_index=True,
                    width="stretch",
                    key=f"editor_siembra_{cod_sem_siembra}"
                )

                if st.button("💾 Guardar Ajuste Consolidado", type="primary", key=f"btn_save_siem_cons_{cod_sem_siembra}"):
                    for idx_r in df_editado.index:
                        c_prog = float(df_editado.at[idx_r, 'Camas_Campo'])
                        c_real = float(df_editado.at[idx_r, 'Camas_Reales'])
                        df_editado.at[idx_r, 'Cumplimiento_%'] = round((c_real / c_prog * 100.0) if c_prog > 0 else 100.0, 1)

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
    # PESTAÑA 4: HISTÓRICO Y TRAZABILIDAD DE SIEMBRA (TABLAS FIORI)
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

                df_grp_fiori = df_grp_sem.rename(columns={
                    "Semana_Siembra": "Semana Siembra",
                    "Camas_Programadas": "Camas Prog.",
                    "Camas_Reales": "Camas Reales",
                    "Plantas_Reales": "Plántulas Reales",
                    "Cumplimiento_%": "Cumplimiento %",
                    "Merma_Promedio": "Merma Promedio",
                    "Variedades": "Lotes / Variedades"
                })
                row_tot_grp = {
                    "Semana Siembra": "TOTAL CONSOLIDADO",
                    "Camas Prog.": round(float(df_grp_sem['Camas_Programadas'].sum()), 1),
                    "Camas Reales": round(float(df_grp_sem['Camas_Reales'].sum()), 1),
                    "Plántulas Reales": int(df_grp_sem['Plantas_Reales'].sum()),
                    "Cumplimiento %": round(float(df_grp_sem['Camas_Reales'].sum()) / float(df_grp_sem['Camas_Programadas'].sum()) * 100.0, 1) if df_grp_sem['Camas_Programadas'].sum() > 0 else 100.0,
                    "Merma Promedio": round(float(df_grp_sem['Merma_Promedio'].mean()), 1),
                    "Lotes / Variedades": int(df_grp_sem['Variedades'].sum())
                }
                df_grp_fiori = pd.concat([df_grp_fiori, pd.DataFrame([row_tot_grp])], ignore_index=True)

                render_fiori_table_html(
                    df_grp_fiori,
                    numeric_cols=["Camas Prog.", "Camas Reales", "Plántulas Reales", "Cumplimiento %", "Merma Promedio", "Lotes / Variedades"],
                    format_dict={
                        "Camas Prog.": "{:,.1f}",
                        "Camas Reales": "{:,.1f}",
                        "Plántulas Reales": "{:,.0f}",
                        "Cumplimiento %": "{:,.1f}%",
                        "Merma Promedio": "{:,.1f}%",
                        "Lotes / Variedades": "{:,.0f}"
                    },
                    total_row_val="TOTAL CONSOLIDADO",
                    total_row_col="Semana Siembra",
                    max_height="260px"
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

            df_hist_fiori = df_h[cols_show_h].rename(columns={
                "Semana_Siembra": "Sem. Siembra",
                "Semana_Enraizamiento": "Sem. Enraizamiento",
                "Flor": "Flor",
                "Variedad": "Variedad",
                "Bloque_Destino": "Bloque Prog.",
                "Bloque_Real": "Bloque Real",
                "Dia_Programado": "Día Prog.",
                "Dia_Real": "Día Real",
                "Camas_Campo": "Camas Prog.",
                "Camas_Reales": "Camas Reales",
                "Plantas_Reales": "Plántulas Reales",
                "Cumplimiento_%": "Cumplimiento %",
                "Merma_Trasplante_%": "Merma (%)",
                "Observaciones": "Observaciones",
                "Fecha_Registro": "Fecha Registro"
            })
            render_fiori_table_html(
                df_hist_fiori,
                numeric_cols=["Camas Prog.", "Camas Reales", "Plántulas Reales", "Cumplimiento %", "Merma (%)"],
                format_dict={
                    "Camas Prog.": "{:,.1f}",
                    "Camas Reales": "{:,.1f}",
                    "Plántulas Reales": "{:,.0f}",
                    "Cumplimiento %": "{:,.1f}%",
                    "Merma (%)": "{:,.1f}%"
                },
                max_height="480px"
            )
