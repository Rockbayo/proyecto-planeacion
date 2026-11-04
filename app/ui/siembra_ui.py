# -*- coding: utf-8 -*-
import io
import os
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
    Estructura simplificada e intuitiva en 3 pestañas:
    - Pestaña 1: Plano Operativo y Capacidad (Hoja de ruta diaria, balance de cuadrilla y descargas PDF/Excel).
    - Pestaña 2: Registro de Ejecución y Emisión RPA (Modo protegido de lectura oficial + Modo edición / captura).
    - Pestaña 3: Histórico y Auditoría (Consulta multisemanal, cumplimiento acumulado y trazabilidad de mermas).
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

    # =========================================================================
    # ESTRUCTURA SIMPLIFICADA EN 3 PESTAÑAS 100% SAP FIORI HORIZON
    # =========================================================================
    tab_plano, tab_ejecutado, tab_historico = st.tabs([
        "📋 1. Plano Operativo y Capacidad",
        "🚜 2. Registro de Ejecución y Emisión RPA",
        "📜 3. Histórico y Auditoría"
    ])

    # =========================================================================
    # PESTAÑA 1: PLANO OPERATIVO Y CAPACIDAD DE CUADRILLA
    # =========================================================================
    with tab_plano:
        # 4 TARJETAS EJECUTIVAS INTEGRIVAS SAP FIORI HORIZON (122px)
        k1, k2, k3, k4 = st.columns(4)

        # 1. Camas a Sembrar vs Camas Disponibles en Finca
        camas_prog = kpis['total_camas']
        camas_disp = kpis.get('camas_libres_finca', 0.0)
        if camas_disp <= 0:
            camas_disp = 207.8  # Fallback seguro de rotación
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

        # 2. Plántulas a Sembrar y Bloques Receptores Asignados
        with k2:
            with st.container(border=True):
                st.markdown(f"""
                <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                    <div style="display: flex; justify-content: space-between; align-items: center;">
                        <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🌿 Plántulas a Sembrar</span>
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
        op_prom_req = round(tot_h_req / 42.0, 1)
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

        # Filtros rápidos y Botonera de Descargas en una sola línea Fiori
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

        # Columnas del Plano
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

        # Tabla Principal Fiori Horizon del Plano Operativo
        render_fiori_table_html(
            df_plano_fiori,
            numeric_cols=["Camas a Sembrar", "Plántulas a Sembrar", "Bandejas (112)"],
            format_dict={"Camas a Sembrar": "{:,.1f}", "Plántulas a Sembrar": "{:,.0f}", "Bandejas (112)": "{:,.0f}"},
            total_row_val="TOTAL GENERAL",
            total_row_col="Día Programado",
            max_height="440px"
        )

        st.caption(
            "💡 **Cálculo Técnico de Siembra:** Cada cama estándar aloja ~5,200 plántulas enraizadas "
            "(aproximadamente 46 bandejas de 112 cavidades). La siembra se distribuye a lo largo de la semana para "
            "sincronizar la cosecha con la curva fenológica y pico de floración proyectado según cada variedad."
        )

        # Sección Coordinada: Bloques y Capacidad de Cuadrilla (Integrada en la misma vista)
        st.markdown("---")
        c_b1, c_b2 = st.columns([1.1, 1.9])

        with c_b1:
            st.markdown("##### 🏢 Camas por Bloque Receptor")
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
                max_height="280px"
            )

            with st.container(border=True):
                st.markdown("###### 🏗️ Validación de Ocupación Finca")
                st.caption(f"Total Camas Programadas en Semana: **{kpis['total_camas']:.1f} camas**")
                st.caption(f"Capacidad Disponible en Finca: **{camas_disp:.1f} camas libres**")
                st.progress(min(1.0, pct_cobertura_camas / 100.0))
                st.caption(f"Utiliza el **{pct_cobertura_camas:.1f}%** de las camas disponibles para rotación.")

        with c_b2:
            st.markdown("##### 📅 Distribución Diaria y Balance de Cuadrilla")
            st.caption(f"⚡ Rendimiento: **{rendimiento_siembra:,d} pl/h** | Cuadrilla: **{cuadrilla_siembra} operarios**")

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
                max_height="280px"
            )

            # Semáforo global de la semana
            if bal_horas_tot >= 0:
                st.success(f"🟢 **Capacidad de Cuadrilla Suficiente:** La cuadrilla de {cuadrilla_siembra} operarios cubre las labores (+{bal_horas_tot:.1f} horas de reserva).")
            elif bal_horas_tot >= -35:
                st.warning(f"🟡 **Déficit Moderado de Jornada:** Déficit de {abs(bal_horas_tot):.1f} horas-hombre en la semana. Puede cubrirse con horas extras o nivelación de días.")
            else:
                st.error(f"🔴 **Déficit Crítico de Cuadrilla:** Déficit de {abs(bal_horas_tot):.1f} horas-hombre ({abs(bal_horas_tot)/7.5:.1f} días-operario). Se requiere cuadrilla de refuerzo.")


    # =========================================================================
    # PESTAÑA 2: REGISTRO DE EJECUCIÓN Y EMISIÓN RPA (DISEÑO FIORI CON MODO EDICIÓN)
    # =========================================================================
    with tab_ejecutado:
        # Encabezado con Interruptor Fiori de Modo Edición
        col_ej_head1, col_ej_head2 = st.columns([2.5, 1.5], vertical_alignment="bottom")
        with col_ej_head1:
            st.subheader("✅ Registro y Cumplimiento de Siembra Real en Campo")
        with col_ej_head2:
            if st.session_state.pop("cerrar_edicion_siem", False):
                st.session_state[f"toggle_edit_siem_{cod_sem_siembra}"] = False
            modo_edicion_siem = st.toggle("✏️ Habilitar Modo Edición / Registro", value=False, key=f"toggle_edit_siem_{cod_sem_siembra}")

        # 1. Obtener disponibilidad física base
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

        # 2. Inicializar DataFrame de ejecución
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

        # 3. Calcular saldos reales de camas considerando lo registrado
        df_saldos_camas, camas_disponibles = calcular_disponibilidad_camas_con_saldos(
            df_camas_global, camas_ocupadas, df_ejec_actual
        )

        # 4. Obtener variedades programadas y calcular saldos dinámicos
        variedades_prog = obtener_variedades_programa_semanal(res_siembra)
        if not variedades_prog:
            variedades_prog = [{
                'variedad': v, 'flor': map_var_flor.get(v, 'Estándar'), 'color': 'Mix',
                'plantas_programadas': 0, 'camas_programadas': 0.0, 'bandejas_programadas': 0, 'bloque_sugerido': '01'
            } for v in variedades_opts]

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
            col_bar_pl = "#047857" if pct_avance_pl >= 90 else ("#0057D2" if pct_avance_pl >= 40 else "#D97706")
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
                        <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #E8F4FD; color: #0057D2;">Semana S{cod_sem_siembra[2:]}</span>
                    </div>
                    <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                        {tot_camas_ejec} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">camas asignadas</small>
                    </div>
                    <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                        <div style="width: {min(100.0, (tot_camas_ejec / tot_camas_prog * 100.0) if tot_camas_prog > 0 else 100.0):.1f}%; height: 100%; background-color: #0057D2; border-radius: 3px;"></div>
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

        # ---------------------------------------------------------------------
        # VISTA A: MODO PROTEGIDO (LECTURA OFICIAL SAP FIORI HORIZON)
        # ---------------------------------------------------------------------
        if not modo_edicion_siem:
            if tot_camas_ejec > 0:
                st.success("🔒 **Modo Protegido (Lectura Oficial):** Siembra registrada para la semana. Las camas se encuentran listas para el robot RPA o reporte oficial. Active el interruptor superior para registrar o modificar camas.")
            else:
                st.info("💡 **Aún no hay camas registradas para esta semana:** Active el interruptor superior **'✏️ Habilitar Modo Edición / Registro'** para asignar camas por lote o variedad.")

            if not df_ejec_actual.empty and tot_camas_ejec > 0:
                # Preparar tabla Fiori Horizon de camas registradas
                cols_fiori_view = ['Fecha_Siembra', 'Bloque', 'Lado', 'Cama', 'Flor', 'Variedad', 'Cama_Completa', 'Plantas_Linea', 'Cortinas', 'Lineas_Cortina', 'Plantas']
                cols_fiori_avail = [c for c in cols_fiori_view if c in df_ejec_actual.columns]

                df_fiori_show = df_ejec_actual[cols_fiori_avail].copy()
                df_fiori_show['Plantas'] = pd.to_numeric(df_fiori_show['Plantas'], errors='coerce').fillna(0).astype(int)
                df_fiori_show['Cortinas'] = pd.to_numeric(df_fiori_show['Cortinas'], errors='coerce').fillna(0.0).round(1)
                df_fiori_show['Lineas_Cortina'] = pd.to_numeric(df_fiori_show['Lineas_Cortina'], errors='coerce').fillna(0.0).round(2)

                row_tot_fiori = {
                    'Fecha_Siembra': 'TOTAL GENERAL',
                    'Bloque': f"{df_fiori_show['Bloque'].nunique()} Bloques",
                    'Lado': '-',
                    'Cama': f"{len(df_fiori_show)} Camas",
                    'Flor': '-',
                    'Variedad': f"{df_fiori_show['Variedad'].nunique()} Variedades",
                    'Cama_Completa': '-',
                    'Plantas_Linea': int(df_fiori_show['Plantas_Linea'].mean()) if 'Plantas_Linea' in df_fiori_show.columns else 24,
                    'Cortinas': round(float(df_fiori_show['Cortinas'].sum()), 1),
                    'Lineas_Cortina': round(float(df_fiori_show['Lineas_Cortina'].mean()), 2) if 'Lineas_Cortina' in df_fiori_show.columns else 0.0,
                    'Plantas': int(df_fiori_show['Plantas'].sum())
                }
                df_fiori_con_tot = pd.concat([df_fiori_show, pd.DataFrame([row_tot_fiori])], ignore_index=True)

                df_fiori_ren = df_fiori_con_tot.rename(columns={
                    'Fecha_Siembra': 'Fecha Siembra',
                    'Bloque': 'Bloque',
                    'Lado': 'Lado',
                    'Cama': 'Cama',
                    'Flor': 'Flor',
                    'Variedad': 'Variedad',
                    'Cama_Completa': 'Completa',
                    'Plantas_Linea': 'Pl / Línea',
                    'Cortinas': 'Cortinas',
                    'Lineas_Cortina': 'Lín / Cortina',
                    'Plantas': 'Plántulas Sembradas'
                })

                render_fiori_table_html(
                    df_fiori_ren,
                    numeric_cols=["Pl / Línea", "Cortinas", "Lín / Cortina", "Plántulas Sembradas"],
                    format_dict={
                        "Pl / Línea": "{:,.0f}",
                        "Cortinas": "{:,.1f}",
                        "Lín / Cortina": "{:,.2f}",
                        "Plántulas Sembradas": "{:,.0f}"
                    },
                    total_row_val="TOTAL GENERAL",
                    total_row_col="Fecha Siembra",
                    max_height="440px"
                )

                # Barra de Acciones Oficiales en Modo Protegido
                col_acc1, col_acc2 = st.columns([2.0, 1.2])
                with col_acc1:
                    btn_gen_rpa = st.button("🚀 Emitir y Generar Archivo RPA para WebFlowers", type="primary", key="btn_gen_rpa_prot", width="stretch")
                with col_acc2:
                    excel_siem_bytes = io.BytesIO()
                    with pd.ExcelWriter(excel_siem_bytes, engine='openpyxl') as wr:
                        df_ejec_actual.to_excel(wr, index=False, sheet_name='Ejecucion_Siembra')
                    st.download_button(
                        label="📥 Exportar Ejecución a Excel",
                        data=excel_siem_bytes.getvalue(),
                        file_name=f"Ejecucion_Siembra_{cod_sem_siembra}.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        width="stretch"
                    )

                if btn_gen_rpa:
                    filas_rpa = df_ejec_actual[
                        df_ejec_actual['Cama'].astype(str).str.strip().ne('') &
                        df_ejec_actual['Variedad'].astype(str).str.strip().ne('')
                    ].copy()

                    fecha_hoy_str = date.today().isoformat()
                    df_proc, m_proc = verificar_y_completar_detalle_siembra(
                        filas_rpa, df_camas_global, {v['variedad']: v['flor'] for v in variedades_prog},
                        fecha_hoy_str, dict_ocupadas=camas_ocupadas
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
                            key=f"btn_down_rpa_prot_{cod_sem_siembra}",
                            type="primary",
                            width="stretch"
                        )
                    else:
                        st.error(f"❌ Error al generar archivo RPA: {res_rpa.get('message', 'Error desconocido')}")

        # ---------------------------------------------------------------------
        # VISTA B: MODO EDICIÓN / CAPTURA ACTIVA (ASIGNACIÓN FLUIDA Y DATA EDITOR)
        # ---------------------------------------------------------------------
        else:
            st.caption("✏️ **Modo Edición Activo:** Seleccione la variedad y asigne camas en bloque, o ajuste directamente las celdas en el editor inferior. Al finalizar, pulse **Guardar Ejecución Real**.")

            # SECCIÓN 1: ASIGNACIÓN RÁPIDA DE CAMAS POR LOTE
            with st.container(border=True):
                st.markdown("<span style='font-size: 0.92rem; font-weight: 700; color: #1E293B;'>🌿 1. Selección de Variedad Programada y Saldo Disponible</span>", unsafe_allow_html=True)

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
                <div style="background-color: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 6px; padding: 10px 14px; margin-top: 6px; display: flex; flex-wrap: wrap; gap: 16px; align-items: center; justify-content: space-between;">
                    <div>
                        <span style="font-size: 0.85rem; color: #64748B;">Especie Floral:</span>
                        <b style="font-size: 0.95rem; color: #047857; margin-left: 4px;">🌼 {flor_activa}</b>
                        <span style="margin-left: 12px; font-size: 0.85rem; color: #64748B;">Color:</span>
                        <b style="font-size: 0.90rem; color: #1E293B; margin-left: 4px;">🎨 {color_activo}</b>
                        <span style="margin-left: 12px; font-size: 0.85rem; color: #64748B;">Bloque Sugerido:</span>
                        <b style="font-size: 0.90rem; color: #0057D2; margin-left: 4px;">🏢 {var_info_activa.get('bloque_sugerido', '01')}</b>
                    </div>
                    <div style="display: flex; gap: 16px; align-items: center;">
                        <div>
                            <span style="font-size: 0.80rem; color: #64748B;">Enraizado:</span><br/>
                            <b style="font-size: 0.95rem; color: #1E293B;">{meta_pl_var:,d} pl.</b>
                        </div>
                        <div>
                            <span style="font-size: 0.80rem; color: #64748B;">Sembrado:</span><br/>
                            <b style="font-size: 0.95rem; color: #0057D2;">{pl_ejec_var:,d} pl. ({pct_var_cumpl:.1f}%)</b>
                        </div>
                        <div style="background-color: {'#ECFDF5' if saldo_var_activo > 0 else '#F1F5F9'}; padding: 4px 12px; border-radius: 6px; border: 1px solid {'#A7F3D0' if saldo_var_activo > 0 else '#CBD5E1'}; text-align: right;">
                            <span style="font-size: 0.74rem; font-weight: 600; color: {'#065F46' if saldo_var_activo > 0 else '#64748B'};">SALDO PENDIENTE:</span><br/>
                            <b style="font-size: 1.10rem; color: {'#047857' if saldo_var_activo > 0 else '#475569'};">{saldo_var_activo:,d} pl.</b>
                        </div>
                    </div>
                </div>
                """, unsafe_allow_html=True)

                st.markdown("<div style='height: 8px;'></div>", unsafe_allow_html=True)
                st.markdown(f"<span style='font-size: 0.92rem; font-weight: 700; color: #1E293B;'>🚜 2. Asignación de Camas para {var_nombre_activo}</span>", unsafe_allow_html=True)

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

                with col_sel_camas:
                    if not camas_candidatas:
                        st.warning("⚠️ No hay camas libres o parciales con saldo disponible para los filtros aplicados.")
                        camas_elegidas = []
                    else:
                        camas_elegidas = st.multiselect(
                            "Seleccione una o varias Camas Disponibles:",
                            options=camas_candidatas,
                            default=[camas_candidatas[0]] if camas_candidatas else [],
                            format_func=lambda c: c['label'],
                            key=f"sel_camas_multi_{cod_sem_siembra}_{var_nombre_activo}_{filtro_b_sel}_{filtro_l_sel}"
                        )

                if camas_elegidas:
                    c_in1, c_in2, c_in3, c_in4 = st.columns([1.2, 1.2, 1.2, 1.4], vertical_alignment="bottom")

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
                            help="Dato real de densidad sembrada en campo. Para camas con más de 250 líneas se recomienda 16 o 17 pl/línea."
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

                    variedad_completada = (saldo_var_activo <= 0 and meta_pl_var > 0)
                    excede_enraizado = (total_plantas_lote > saldo_var_activo and saldo_var_activo > 0)

                    permitir_excedente = False
                    if excede_enraizado or variedad_completada:
                        if variedad_completada:
                            st.warning(f"⛔ **Variedad 100% Completada:** Ya se sembraron las {meta_pl_var:,d} plántulas enraizadas para {var_nombre_activo}.")
                        else:
                            st.warning(f"⚠️ **Exceso sobre lo Enraizado:** El lote calcula **{total_plantas_lote:,d} plántulas**, superando el saldo disponible (**{saldo_var_activo:,d} pl.**).")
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

                    if camas_con_sobredensidad:
                        st.info(f"💡 **Recomendación Agronómica:** Camas con más de 5,400 plántulas: **{', '.join(camas_con_sobredensidad)}**. Use 16 o 17 pl/línea para mantener la densidad estándar.")

                    prom_cama = total_plantas_lote // len(camas_elegidas) if camas_elegidas else 0
                    st.caption(f"🧮 **Resumen del Lote:** **{len(camas_elegidas)} camas** = **{total_plantas_lote:,d} plántulas** (Promedio: {prom_cama:,d} pl/cama) | Fórmula RPA: INT( Lín/cort × Cortinas × Pl/Línea )")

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
                        guardar_detalle_ejecucion_siembra(cod_sem_siembra, df_nueva_lista)
                        if "df_camas_disp" in st.session_state:
                            del st.session_state["df_camas_disp"]
                        st.toast(f"✅ Se asignaron {len(camas_elegidas)} camas a {var_nombre_activo}.")
                        st.rerun()

            # SECCIÓN 2: EDITOR EN LOTE DE TODAS LAS CAMAS REGISTRADAS
            st.markdown("")
            st.markdown("<span style='font-size: 0.92rem; font-weight: 700; color: #1E293B;'>📋 3. Matriz Editable de Camas Sembradas en la Semana</span>", unsafe_allow_html=True)
            st.caption("Modifique directamente cualquier valor o elimine camas seleccionando la fila y presionando la tecla Supr / Delete.")

            cols_edit_order = [
                'Fecha_Siembra', 'Bloque', 'Lado', 'Cama', 'Flor', 'Variedad',
                'Cama_Completa', 'Plantas_Linea', 'Cortinas', 'Lineas_Cortina', 'Plantas', 'Observaciones'
            ]
            cols_edit_avail = [c for c in cols_edit_order if c in df_ejec_actual.columns]

            # Sanitizar tipos de datos para compatibilidad estricta con st.data_editor
            df_for_editor = df_ejec_actual[cols_edit_avail].copy()
            for c_str in ['Fecha_Siembra', 'Bloque', 'Lado', 'Cama', 'Flor', 'Variedad', 'Cama_Completa', 'Observaciones']:
                if c_str in df_for_editor.columns:
                    df_for_editor[c_str] = df_for_editor[c_str].fillna('').astype(str)
            for c_num in ['Plantas_Linea', 'Cortinas', 'Lineas_Cortina', 'Plantas']:
                if c_num in df_for_editor.columns:
                    df_for_editor[c_num] = pd.to_numeric(df_for_editor[c_num], errors='coerce').fillna(0)

            with st.form(key=f"form_siem_editor_{cod_sem_siembra}", clear_on_submit=False):
                df_ejec_editado = st.data_editor(
                    df_for_editor,
                    column_order=cols_edit_avail,
                    num_rows="dynamic",
                    width="stretch",
                    hide_index=True,
                    column_config={
                        "Fecha_Siembra": st.column_config.TextColumn("Fecha Siembra", max_chars=10, help="Formato AAAA-MM-DD"),
                        "Bloque": st.column_config.SelectboxColumn("Bloque", options=["01", "02", "03", "04", "05", "06"], required=True),
                        "Lado": st.column_config.SelectboxColumn("Lado", options=["A", "B"], required=True),
                        "Cama": st.column_config.TextColumn("Cama", required=True),
                        "Flor": st.column_config.TextColumn("Flor", disabled=True),
                        "Variedad": st.column_config.SelectboxColumn("Variedad", options=variedades_opts, required=True),
                        "Cama_Completa": st.column_config.SelectboxColumn("Completa", options=["Si", "No"]),
                        "Plantas_Linea": st.column_config.NumberColumn("Pl / Línea", format="%d", min_value=10, max_value=40, step=1),
                        "Cortinas": st.column_config.NumberColumn("Cortinas", format="%.1f", min_value=0.5, max_value=20.0, step=0.5),
                        "Lineas_Cortina": st.column_config.NumberColumn("Lín / Cortina", format="%.2f", disabled=True),
                        "Plantas": st.column_config.NumberColumn("Plántulas Sembradas", format="%d", min_value=0, step=50),
                        "Observaciones": st.column_config.TextColumn("Observaciones")
                    },
                    key=f"editor_siem_grid_{cod_sem_siembra}"
                )

                st.caption("ℹ️ *Al presionar Guardar Ejecución Real, el sistema consolidará de forma transaccional los cambios y actualizará la base de datos.*")
                col_sbtn1, col_sbtn2 = st.columns([2.0, 1.2])
                with col_sbtn1:
                    btn_save_editado = st.form_submit_button("💾 Guardar Ejecución Real", type="primary", width="stretch")
                with col_sbtn2:
                    btn_limpiar_sem = st.form_submit_button("🧹 Reiniciar / Limpiar Todo", type="secondary", width="stretch")

            if btn_save_editado:
                if df_ejec_editado is not None:
                    filas_validas = df_ejec_editado[
                        df_ejec_editado['Cama'].astype(str).str.strip().ne('') &
                        df_ejec_editado['Variedad'].astype(str).str.strip().ne('')
                    ].copy()

                    # Recalcular plántulas automáticamente si se ajustaron cortinas o densidad
                    for idx_row in filas_validas.index:
                        lin_c = float(filas_validas.at[idx_row, 'Lineas_Cortina'] or 21.3)
                        cort_c = float(filas_validas.at[idx_row, 'Cortinas'] or 10.0)
                        pl_lin = int(filas_validas.at[idx_row, 'Plantas_Linea'] or 24)
                        pl_calc = int(lin_c * cort_c * pl_lin)
                        if pl_calc > 0:
                            filas_validas.at[idx_row, 'Plantas'] = pl_calc

                    res_det = guardar_detalle_ejecucion_siembra(cod_sem_siembra, filas_validas)
                    if res_det.get("status") == "success":
                        st.session_state[session_key_det] = filas_validas
                        if "df_camas_disp" in st.session_state:
                            del st.session_state["df_camas_disp"]
                        st.session_state["cerrar_edicion_siem"] = True
                        st.toast("✅ Ejecución real de siembra guardada exitosamente.")
                        st.rerun()
                    else:
                        st.error(f"❌ Error al guardar: {res_det.get('message', 'Error desconocido')}")

            if btn_limpiar_sem:
                cols_vacias = [
                    'Bloque', 'Lado', 'Cama', 'Flor', 'Variedad', 'Fecha_Siembra',
                    'Cama_Completa', 'Plantas_Linea', 'Cortinas', 'Lineas_Cortina',
                    'Plantas', 'Observaciones'
                ]
                df_vacio = pd.DataFrame(columns=cols_vacias)
                st.session_state[session_key_det] = df_vacio
                guardar_detalle_ejecucion_siembra(cod_sem_siembra, df_vacio)
                if "df_camas_disp" in st.session_state:
                    del st.session_state["df_camas_disp"]
                st.session_state["cerrar_edicion_siem"] = True
                st.toast("🧹 Registro de la semana reiniciado.")
                st.rerun()

        # ---------------------------------------------------------------------
        # SECCIÓN COLAPSABLE: CATÁLOGO FÍSICO DE CAMAS (CALIBRACIÓN MAESTRA DE FINCA)
        # ---------------------------------------------------------------------
        st.markdown("")
        with st.expander("⚙️ Catálogo Físico de Camas — Calibración Maestra de Líneas y Cortinas (Finca)", expanded=False):
            st.caption("Consulte y actualice los parámetros geométricos de las camas de la finca. "
                       "El operario registra aquí las **Cortinas** y el total de **Líneas** por cama. "
                       "El ratio técnico **Líneas/Cortina** se recalcula automáticamente.")

            c_pf1, c_pf2, c_pf3 = st.columns([1.5, 1.5, 2.0])
            with c_pf1:
                filtro_blq_plano = st.selectbox(
                    "Filtrar por Bloque:",
                    options=["Todos", "01", "02", "03", "04", "05", "06"],
                    key="plano_filtro_blq_exp"
                )
            with c_pf2:
                filtro_lado_plano = st.selectbox(
                    "Filtrar por Lado:",
                    options=["Todos", "A", "B"],
                    key="plano_filtro_lado_exp"
                )
            with c_pf3:
                filtro_est_plano = st.selectbox(
                    "Estado de Calibración de Líneas:",
                    options=["Todas las camas", "⚠️ Solo pendientes sin líneas", "✅ Solo camas calibradas"],
                    key="plano_filtro_estado_exp"
                )

            df_camas_view = df_camas_global.copy()
            if filtro_blq_plano != "Todos":
                df_camas_view = df_camas_view[df_camas_view['Bloque'] == filtro_blq_plano]
            if filtro_lado_plano != "Todos":
                df_camas_view = df_camas_view[df_camas_view['Lado'] == filtro_lado_plano]
            if filtro_est_plano == "⚠️ Solo pendientes sin líneas":
                df_camas_view = df_camas_view[df_camas_view['Lineas'].isnull()]
            elif filtro_est_plano == "✅ Solo camas calibradas":
                df_camas_view = df_camas_view[df_camas_view['Lineas'].notnull()]

            cols_plano_editor = ['Concat', 'Bloque', 'Lado', 'Nave', 'Cama', 'Area', 'Cortinas', 'Lineas', 'Lineas_Cortina']
            df_camas_for_ed = df_camas_view[cols_plano_editor].copy()
            for c_str in ['Concat', 'Bloque', 'Lado', 'Nave', 'Cama']:
                if c_str in df_camas_for_ed.columns:
                    df_camas_for_ed[c_str] = df_camas_for_ed[c_str].fillna('').astype(str)
            for c_num in ['Area', 'Cortinas', 'Lineas', 'Lineas_Cortina']:
                if c_num in df_camas_for_ed.columns:
                    df_camas_for_ed[c_num] = pd.to_numeric(df_camas_for_ed[c_num], errors='coerce').fillna(0.0)

            df_camas_editado = st.data_editor(
                df_camas_for_ed,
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
                key="editor_plano_camas_exp"
            )

            if st.button("💾 Guardar Calibración de Camas en Catálogo Maestro", type="primary", key="btn_save_plano_camas_exp"):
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


    # =========================================================================
    # PESTAÑA 3: HISTÓRICO Y AUDITORÍA DE SIEMBRA (DISEÑO SAP FIORI HORIZON)
    # =========================================================================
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
                        <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #E8F4FD; color: #0057D2;">Histórico</span>
                    </div>
                    <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                        {k_hist['total_semanas']} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">semanas</small>
                    </div>
                    <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                        <div style="width: 100%; height: 100%; background-color: #0057D2; border-radius: 3px;"></div>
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
