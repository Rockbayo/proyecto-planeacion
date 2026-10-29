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
            st.subheader(f"🚜 Registro Diario de Siembras Cama a Cama — Siembra {res_siembra['semana_siembra_label']}")
            st.caption("Registre las camas físicas trasplantadas por día seleccionando camas y parámetros desde **listas desplegables verificadas**. "
                       "El sistema restringe las opciones a las camas libres reales en campo (excluyendo camas ya sembradas), autocompleta la especie floral "
                       "y calcula automáticamente las plantas para emitir el archivo oficial a WebFlowers RPA.")

            # Consultar disponibilidad física real de camas en campo (Siembra Actual + Catálogo)
            df_camas_disp, camas_ocupadas, df_disp_bloques = obtener_disponibilidad_camas_campo(df_camas_global)

            session_key_det = f"df_siem_det_{cod_sem_siembra}"

            # Fecha por defecto
            fecha_def_val = date.today()
            last_fecha_key = f"last_fecha_labor_{cod_sem_siembra}"
            fecha_labor_str = st.session_state.get(last_fecha_key, fecha_def_val.isoformat())

            # Inicializar con 30 registros si la sesión está vacía
            if session_key_det not in st.session_state:
                b_def = "03" if (not df_disp_bloques.empty and df_disp_bloques.loc[df_disp_bloques.index == '03', 'Libres'].sum() > 0) else "06"
                filas_30 = []
                for _ in range(30):
                    filas_30.append({
                        'Bloque': b_def,
                        'Lado': 'A',
                        'Cama': '',
                        'Variedad': '',
                        'Flor': '',
                        'Fecha_Siembra': fecha_labor_str,
                        'Cama_Completa': 'Si',
                        'Plantas_Linea': 24,
                        'Cortinas': 10.0,
                        'Lineas_Cortina': 0.0,
                        'Plantas': 0,
                        'Verificacion': '',
                        'Observaciones': ''
                    })
                st.session_state[session_key_det] = pd.DataFrame(filas_30)

            df_det_actual = st.session_state[session_key_det].copy().reset_index(drop=True)

            # Auto-completar y verificar información física contra el plano y siembras activas
            df_det_actual, metrics_actual = verificar_y_completar_detalle_siembra(
                df_det_actual, df_camas_global, map_var_flor, fecha_labor_str, dict_ocupadas=camas_ocupadas
            )

            # -----------------------------------------------------------------
            # 1. TARJETAS DE ESTADO FIORI HORIZON (122px) AL TOPE DE LA VISTA
            # -----------------------------------------------------------------
            filas_validas = df_det_actual[df_det_actual['Cama'].astype(str).str.strip().ne('') & df_det_actual['Variedad'].astype(str).str.strip().ne('')]
            tot_camas_rpa = len(filas_validas)
            tot_plantas_rpa = int(pd.to_numeric(filas_validas['Plantas'], errors='coerce').fillna(0).sum()) if tot_camas_rpa > 0 else 0
            camas_ok_count = metrics_actual.get('camas_ok', 0)
            camas_inexistentes = metrics_actual.get('camas_inexistentes', 0)

            det_k1, det_k2, det_k3 = st.columns(3)
            with det_k1:
                with st.container(border=True):
                    st.markdown(f"""
                    <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                        <div style="display: flex; justify-content: space-between; align-items: center;">
                            <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🚜 Camas en Lote</span>
                            <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #E8F4FD; color: #0070F2;">Labor {fecha_labor_str[5:]}</span>
                        </div>
                        <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                            {tot_camas_rpa} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">camas digitadas</small>
                        </div>
                        <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                            <div style="width: {min(100.0, (tot_camas_rpa / 30.0 * 100.0)):.1f}%; height: 100%; background-color: #0070F2; border-radius: 3px;"></div>
                        </div>
                        <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                            Casillas disponibles: <b>{len(df_det_actual)} filas</b>
                        </div>
                    </div>
                    """, unsafe_allow_html=True)

            with det_k2:
                with st.container(border=True):
                    st.markdown(f"""
                    <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                        <div style="display: flex; justify-content: space-between; align-items: center;">
                            <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🌱 Plántulas Calculadas</span>
                            <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #ECFDF5; color: #047857;">Geometría</span>
                        </div>
                        <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                            {tot_plantas_rpa:,d} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">plántulas</small>
                        </div>
                        <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                            <div style="width: 100%; height: 100%; background-color: #047857; border-radius: 3px;"></div>
                        </div>
                        <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                            Fórmula: <b>Lín/cort × Cortinas × Densidad</b>
                        </div>
                    </div>
                    """, unsafe_allow_html=True)

            with det_k3:
                col_ver = "#10B981" if camas_inexistentes == 0 else "#DC2626"
                with st.container(border=True):
                    st.markdown(f"""
                    <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                        <div style="display: flex; justify-content: space-between; align-items: center;">
                            <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🟢 Verificadas 100% OK</span>
                            <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #ECFDF5; color: #047857;">Aseguramiento</span>
                        </div>
                        <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                            {camas_ok_count} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">de {tot_camas_rpa} camas</small>
                        </div>
                        <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                            <div style="width: {(camas_ok_count / tot_camas_rpa * 100.0) if tot_camas_rpa > 0 else 100.0:.1f}%; height: 100%; background-color: {col_ver}; border-radius: 3px;"></div>
                        </div>
                        <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                            Novedades: <b>{"0 alertas" if len(metrics_actual.get('alertas', [])) == 0 else f"{len(metrics_actual.get('alertas', []))} por revisar"}</b>
                        </div>
                    </div>
                    """, unsafe_allow_html=True)

            # -----------------------------------------------------------------
            # 2. SELECTORES Y PARÁMETROS DE SIEMBRA (UBICADOS DEBAJO DE LAS TARJETAS)
            # -----------------------------------------------------------------
            with st.container(border=True):
                st.markdown("<span style='font-size: 0.88rem; font-weight: 700; color: #1E293B;'>⚙️ Parámetros de Labor y Disponibilidad Real de Camas</span>", unsafe_allow_html=True)
                c_sel1, c_sel2, c_sel3, c_sel4 = st.columns([1.5, 2.0, 1.3, 1.2], vertical_alignment="center")

                with c_sel1:
                    fecha_labor_dia = st.date_input(
                        "📅 Fecha de Labor:",
                        value=date.today(),
                        help="Seleccione la fecha en que la cuadrilla ejecutó físicamente el trasplante.",
                        key=f"date_labor_{cod_sem_siembra}"
                    )
                    fecha_labor_str = fecha_labor_dia.isoformat()
                    if st.session_state.get(last_fecha_key) != fecha_labor_str:
                        st.session_state[last_fecha_key] = fecha_labor_str
                        if session_key_det in st.session_state and isinstance(st.session_state[session_key_det], pd.DataFrame) and not st.session_state[session_key_det].empty:
                            st.session_state[session_key_det]['Fecha_Siembra'] = fecha_labor_str
                            if f"editor_rpa_detalle_{cod_sem_siembra}" in st.session_state:
                                del st.session_state[f"editor_rpa_detalle_{cod_sem_siembra}"]

                with c_sel2:
                    bloques_libres_opts = [
                        f"{b} — {row['Libres']} camas libres ({row['Pct_Libre']}% disp.)"
                        for b, row in df_disp_bloques.sort_values(by="Libres", ascending=False).iterrows()
                        if row['Libres'] > 0
                    ]
                    if not bloques_libres_opts:
                        bloques_libres_opts = ["03 — 164 camas libres (97.6% disp.)", "06 — 167 camas libres (87.0% disp.)"]
                    bloques_libres_opts.append("Todos los Bloques (Disponibles)")

                    sel_bloque_str = st.selectbox(
                        "🏢 Bloque Disponible:",
                        options=bloques_libres_opts,
                        index=0,
                        key=f"sel_block_disp_{cod_sem_siembra}",
                        help="Filtra la lista desplegable de camas a aquellas libres en este bloque."
                    )
                    bloque_disp_sel = sel_bloque_str.split(" — ")[0].strip()

                with c_sel3:
                    if st.button("📥 Cargar Libres (30)", key=f"btn_load_free_{cod_sem_siembra}", type="primary", width="stretch",
                                 help="Carga en la grilla los números de camas libres verificadas en este bloque."):
                        if bloque_disp_sel.startswith("Todos"):
                            sub_lib = df_camas_disp[df_camas_disp['Estado_Campo'] == 'Libre']
                        else:
                            sub_lib = df_camas_disp[(df_camas_disp['b_str'] == bloque_disp_sel) & (df_camas_disp['Estado_Campo'] == 'Libre')]
                        
                        filas_lib = []
                        for _, r_lib in sub_lib.head(30).iterrows():
                            lin_c_val = float(r_lib.get('Lineas_Cortina', 21.3)) if pd.notnull(r_lib.get('Lineas_Cortina')) else 21.3
                            cama_lbl = f"{r_lib['c_str']}-{r_lib['l_str']}" if not bloque_disp_sel.startswith("Todos") else f"{r_lib['b_str']}-{r_lib['c_str']}-{r_lib['l_str']}"
                            filas_lib.append({
                                'Bloque': r_lib['b_str'],
                                'Lado': r_lib['l_str'],
                                'Cama': cama_lbl,
                                'Variedad': '',
                                'Flor': '',
                                'Fecha_Siembra': fecha_labor_str,
                                'Cama_Completa': 'Si',
                                'Plantas_Linea': 24,
                                'Cortinas': float(r_lib.get('Cortinas', 10.0)),
                                'Lineas_Cortina': lin_c_val,
                                'Plantas': 0,
                                'Verificacion': '🟢 Cama Libre',
                                'Observaciones': ''
                            })
                        while len(filas_lib) < 30:
                            filas_lib.append({
                                'Bloque': bloque_disp_sel if not bloque_disp_sel.startswith("Todos") else "03",
                                'Lado': 'A',
                                'Cama': '',
                                'Variedad': '',
                                'Flor': '',
                                'Fecha_Siembra': fecha_labor_str,
                                'Cama_Completa': 'Si',
                                'Plantas_Linea': 24,
                                'Cortinas': 10.0,
                                'Lineas_Cortina': 0.0,
                                'Plantas': 0,
                                'Verificacion': '',
                                'Observaciones': ''
                            })
                        st.session_state[session_key_det] = pd.DataFrame(filas_lib)
                        if f"editor_rpa_detalle_{cod_sem_siembra}" in st.session_state:
                            del st.session_state[f"editor_rpa_detalle_{cod_sem_siembra}"]
                        st.success(f"✅ Se precargaron {min(30, len(sub_lib))} camas libres en la grilla.")
                        st.rerun()

                with c_sel4:
                    if st.button("🔄 Nueva Planilla", key=f"btn_clear_30_{cod_sem_siembra}", width="stretch",
                                 help="Limpia la grilla y prepara 30 casillas vacías con listas desplegables."):
                        b_limpia = bloque_disp_sel if not bloque_disp_sel.startswith("Todos") else "03"
                        filas_30 = []
                        for _ in range(30):
                            filas_30.append({
                                'Bloque': b_limpia,
                                'Lado': 'A',
                                'Cama': '',
                                'Variedad': '',
                                'Flor': '',
                                'Fecha_Siembra': fecha_labor_str,
                                'Cama_Completa': 'Si',
                                'Plantas_Linea': 24,
                                'Cortinas': 10.0,
                                'Lineas_Cortina': 0.0,
                                'Plantas': 0,
                                'Verificacion': '',
                                'Observaciones': ''
                            })
                        st.session_state[session_key_det] = pd.DataFrame(filas_30)
                        if f"editor_rpa_detalle_{cod_sem_siembra}" in st.session_state:
                            del st.session_state[f"editor_rpa_detalle_{cod_sem_siembra}"]
                        st.rerun()

            # Reporte de Verificación Técnica Expandible (si hay novedades)
            if metrics_actual.get('alertas'):
                with st.expander(f"⚠️ Reporte de Verificación Técnica ({len(metrics_actual['alertas'])} novedades detectadas)", expanded=True):
                    for alt in metrics_actual['alertas']:
                        if "No existe" in alt:
                            st.error(f"🔴 **{alt}**")
                        elif "Ocupada" in alt:
                            st.warning(f"🟠 **{alt}**")
                        else:
                            st.warning(f"🟡 **{alt}**")

            # -----------------------------------------------------------------
            # 3. CONSTRUCCIÓN DE OPCIONES PARA LISTAS DESPLEGABLES (SELECTBOX)
            # -----------------------------------------------------------------
            # Filtrar opciones de camas libres según el bloque seleccionado
            if bloque_disp_sel.startswith("Todos"):
                sub_libres_scope = df_camas_disp[df_camas_disp['Estado_Campo'] == 'Libre']
                camas_libres_opts = [''] + sorted((sub_libres_scope['b_str'] + '-' + sub_libres_scope['c_str'] + '-' + sub_libres_scope['l_str']).unique().tolist())
            else:
                sub_libres_scope = df_camas_disp[(df_camas_disp['b_str'] == bloque_disp_sel) & (df_camas_disp['Estado_Campo'] == 'Libre')]
                camas_libres_opts = [''] + sorted((sub_libres_scope['c_str'] + '-' + sub_libres_scope['l_str']).unique().tolist())

            # Asegurar que las camas actualmente en la sesión existan en las opciones del SelectboxColumn
            for c_exist in df_det_actual['Cama'].dropna().unique():
                c_clean_exist = str(c_exist).strip()
                if c_clean_exist and c_clean_exist not in camas_libres_opts:
                    camas_libres_opts.append(c_clean_exist)
            camas_libres_opts = sorted(list(set(camas_libres_opts)))

            # Opciones de variedades
            variedades_dropdown = [''] + sorted([str(v) for v in variedades_opts if v])

            # Opciones de cortinas y densidad
            cortinas_dropdown = [10.0, 9.5, 9.0, 8.5, 8.0, 7.5, 7.0, 6.5, 6.0, 5.0, 4.0, 3.0, 2.0, 1.0]
            densidad_dropdown = [16, 17, 18, 20, 22, 24, 25, 26, 28, 30]

            # -----------------------------------------------------------------
            # 4. GRILLA DE DIGITACIÓN 100% POR LISTAS DESPLEGABLES (DATA EDITOR)
            # -----------------------------------------------------------------
            df_edit_rpa = st.data_editor(
                df_det_actual,
                column_config={
                    "Bloque": st.column_config.TextColumn("Bloque", disabled=True, help="Bloque asignado por el selector superior"),
                    "Lado": st.column_config.TextColumn("Lado", disabled=True, help="Lado físico determinado por la cama"),
                    "Cama": st.column_config.SelectboxColumn("Cama (Lado)", options=camas_libres_opts, required=True, help="Seleccione una cama libre disponible (las ocupadas quedan excluidas)"),
                    "Variedad": st.column_config.SelectboxColumn("Variedad", options=variedades_dropdown, required=True),
                    "Flor": st.column_config.TextColumn("Flor", disabled=True, help="Autocompletada automáticamente por la variedad seleccionada"),
                    "Fecha_Siembra": st.column_config.TextColumn("Fecha Siembra", disabled=True, help="Asignada automáticamente por el selector de fecha superior"),
                    "Cama_Completa": st.column_config.SelectboxColumn("Cama Completa", options=["Si", "No"], required=True),
                    "Plantas_Linea": st.column_config.SelectboxColumn("Pl / Línea", options=densidad_dropdown, required=True),
                    "Cortinas": st.column_config.SelectboxColumn("Cortinas", options=cortinas_dropdown, required=True),
                    "Lineas_Cortina": st.column_config.NumberColumn("Lín/Cortina", format="%.2f", disabled=True, help="Ratio de líneas por cortina según el plano físico"),
                    "Plantas": st.column_config.NumberColumn("Plantas", format="%d", disabled=True, help="Calculadas automáticamente: Lín/Cort × Cortinas × Pl/Línea"),
                    "Verificacion": st.column_config.TextColumn("Estado Verificación", disabled=True, help="Validación técnica contra el catálogo físico y siembras activas"),
                    "Observaciones": st.column_config.TextColumn("Observaciones de Campo")
                },
                column_order=[
                    "Bloque", "Lado", "Cama", "Variedad", "Flor", "Fecha_Siembra",
                    "Cama_Completa", "Plantas_Linea", "Cortinas", "Lineas_Cortina",
                    "Plantas", "Verificacion", "Observaciones"
                ],
                num_rows="dynamic",
                hide_index=True,
                width="stretch",
                key=f"editor_rpa_detalle_{cod_sem_siembra}"
            )

            # Auto-sincronización proactiva: Si se seleccionó Cama y Variedad, autocompletar Flor y cálculos
            if df_edit_rpa is not None and not df_edit_rpa.empty:
                necesita_sync = False
                for _, r_chk in df_edit_rpa.iterrows():
                    v_chk = str(r_chk.get('Variedad', '')).strip()
                    c_chk_val = str(r_chk.get('Cama', '')).strip()
                    f_chk = str(r_chk.get('Flor', '')).strip()
                    p_chk = r_chk.get('Plantas', 0)
                    if v_chk and c_chk_val:
                        var_flor_esperada = map_var_flor.get(v_chk, 'Estándar') if map_var_flor else 'Estándar'
                        if not f_chk or f_chk != var_flor_esperada or p_chk == 0 or pd.isna(p_chk):
                            necesita_sync = True
                            break
                if necesita_sync:
                    df_calc_sync, _ = verificar_y_completar_detalle_siembra(
                        df_edit_rpa, df_camas_global, map_var_flor, fecha_labor_str, dict_ocupadas=camas_ocupadas
                    )
                    st.session_state[session_key_det] = df_calc_sync
                    if f"editor_rpa_detalle_{cod_sem_siembra}" in st.session_state:
                        del st.session_state[f"editor_rpa_detalle_{cod_sem_siembra}"]
                    st.rerun()

            # -----------------------------------------------------------------
            # 5. BOTÓN DE CÁLCULO Y VERIFICACIÓN EN VIVO TRAS DIGITAR
            # -----------------------------------------------------------------
            c_calc1, c_calc2 = st.columns([2.2, 2.8], vertical_alignment="center")
            with c_calc1:
                if st.button("⚡ Verificar y Calcular Lote (Flor, Líneas y Plantas)", type="primary", key=f"btn_calc_beds_{cod_sem_siembra}", width="stretch",
                             help="Calcula las plantas según la geometría de cada cama, autocompleta la especie floral y valida la existencia física en el plano."):
                    df_calc, m_calc = verificar_y_completar_detalle_siembra(
                        df_edit_rpa, df_camas_global, map_var_flor, fecha_labor_str, dict_ocupadas=camas_ocupadas
                    )
                    st.session_state[session_key_det] = df_calc
                    if f"editor_rpa_detalle_{cod_sem_siembra}" in st.session_state:
                        del st.session_state[f"editor_rpa_detalle_{cod_sem_siembra}"]
                    st.rerun()

            with c_calc2:
                st.caption("Presione este botón para autocompletar la Flor, calcular las plantas exactas y verificar contra el plano físico y camas libres.")

            # -----------------------------------------------------------------
            # 6. RESTRICCIÓN DE IDEMPOTENCIA Y BOTONERA DE GUARDADO / RPA
            # -----------------------------------------------------------------
            st.markdown("")
            c_chk, c_btnsav = st.columns([2.5, 1.5], vertical_alignment="center")
            with c_chk:
                confirma_guardado = st.checkbox(
                    "🔒 **Confirmación de Idempotencia:** He verificado los datos seleccionados para esta fecha y autorizo la fusión segura sin duplicados.",
                    value=False,
                    key=f"chk_confirma_siem_{cod_sem_siembra}",
                    help="Habilita el guardado asegurando que las camas no se dupliquen ni sobreescriban días previos de la semana."
                )

            with c_btnsav:
                if st.button("💾 Guardar Ejecución Diaria", type="primary" if confirma_guardado else "secondary",
                             disabled=not confirma_guardado, width="stretch", key=f"btn_save_beds_{cod_sem_siembra}"):
                    # Ejecutar verificación técnica integral antes de guardar
                    df_proc, m_proc = verificar_y_completar_detalle_siembra(
                        df_edit_rpa, df_camas_global, map_var_flor, fecha_labor_str, dict_ocupadas=camas_ocupadas
                    )
                    filas_a_guardar = df_proc[
                        df_proc['Cama'].astype(str).str.strip().ne('') &
                        df_proc['Cama'].astype(str).str.strip().ne('000') &
                        df_proc['Variedad'].astype(str).str.strip().ne('')
                    ].copy()

                    if filas_a_guardar.empty:
                        st.warning("⚠️ No se encontraron camas con información completa (Cama y Variedad requeridas) para guardar.")
                    elif m_proc.get('camas_inexistentes', 0) > 0:
                        camas_bad = [alt for alt in m_proc['alertas'] if "No existe" in alt]
                        st.error(f"⛔ No se puede guardar: Se detectaron camas inexistentes en el plano físico ({', '.join(camas_bad)}). Corrija el número de bloque o cama antes de guardar.")
                    else:
                        res_det = guardar_detalle_ejecucion_siembra(cod_sem_siembra, filas_a_guardar)
                        if res_det.get("status") == "success":
                            st.session_state[session_key_det] = df_proc
                            if f"editor_rpa_detalle_{cod_sem_siembra}" in st.session_state:
                                del st.session_state[f"editor_rpa_detalle_{cod_sem_siembra}"]
                            st.success(f"✅ {res_det['message']}")
                            st.rerun()
                        else:
                            st.error(f"❌ Error al guardar: {res_det.get('message', 'Error desconocido')}")

            c_rpa_box, c_rpa_btn = st.columns([2.5, 1.5], vertical_alignment="center")
            with c_rpa_btn:
                if st.button("🚀 Generar y Enviar Archivo para Robot RPA (WebFlowers)", type="primary", width="stretch", key=f"btn_gen_rpa_main_{cod_sem_siembra}"):
                    df_proc, m_proc = verificar_y_completar_detalle_siembra(
                        df_edit_rpa, df_camas_global, map_var_flor, fecha_labor_str, dict_ocupadas=camas_ocupadas
                    )
                    filas_a_exportar = df_proc[
                        df_proc['Cama'].astype(str).str.strip().ne('') &
                        df_proc['Cama'].astype(str).str.strip().ne('000') &
                        df_proc['Variedad'].astype(str).str.strip().ne('')
                    ].copy()

                    if filas_a_exportar.empty:
                        st.error("⛔ No hay filas de camas digitadas con datos válidos para generar el archivo del robot.")
                    elif m_proc.get('camas_inexistentes', 0) > 0:
                        st.error("⛔ Corrija las camas inexistentes en el plano antes de generar el archivo oficial para el robot RPA.")
                    else:
                        res_rpa = generar_archivo_rpa_siembras(filas_a_exportar)
                        if res_rpa.get("status") == "success":
                            guardar_detalle_ejecucion_siembra(cod_sem_siembra, filas_a_exportar)
                            st.session_state[session_key_det] = df_proc
                            if f"editor_rpa_detalle_{cod_sem_siembra}" in st.session_state:
                                del st.session_state[f"editor_rpa_detalle_{cod_sem_siembra}"]

                            st.success(f"🎉 **¡Archivo oficial RPA generado exitosamente!** ({res_rpa['num_registros']} camas procesadas)")
                            if res_rpa.get("ruta_guardada"):
                                st.info(f"📂 **Depositado en SharePoint:** `{res_rpa.get('ruta_guardada') or RUTA_SHAREPOINT_SIEMBRAS}`. El robot RPA tomará automáticamente este archivo para la ingesta en WebFlowers.")
                            else:
                                st.warning("⚠️ No se pudo escribir directamente en la carpeta local de SharePoint (verifique sincronización de OneDrive). Puede descargar el archivo a continuación.")

                            st.download_button(
                                label=f"⬇️ Descargar Copia en Navegador ({res_rpa['nombre_archivo']})",
                                data=res_rpa['bytes'],
                                file_name=res_rpa['nombre_archivo'],
                                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                key=f"btn_down_rpa_{cod_sem_siembra}",
                                type="primary"
                            )
                        else:
                            st.error(f"❌ Error al generar archivo RPA: {res_rpa.get('message', 'Error desconocido')}")

            # Desplegable de Camas Acumuladas en la Semana
            df_hist_sem = cargar_detalle_ejecucion_siembra(cod_sem_siembra)
            if not df_hist_sem.empty:
                tot_camas_acum = len(df_hist_sem)
                tot_pl_acum = int(pd.to_numeric(df_hist_sem['Plantas'], errors='coerce').fillna(0).sum())
                with st.expander(f"📜 Historial Acumulado de la Semana S{cod_sem_siembra[2:]} — Total: {tot_camas_acum} camas ({tot_pl_acum:,d} plantas)", expanded=False):
                    st.caption("Consulte todas las camas registradas a lo largo de los días para esta semana de siembra.")
                    cols_show = ['Fecha_Siembra', 'Bloque', 'Lado', 'Cama', 'Flor', 'Variedad', 'Cama_Completa', 'Plantas_Linea', 'Cortinas', 'Lineas_Cortina', 'Plantas', 'Observaciones']
                    cols_show = [c for c in cols_show if c in df_hist_sem.columns]
                    st.dataframe(df_hist_sem[cols_show], hide_index=True, width="stretch")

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
