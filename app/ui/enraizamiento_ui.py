import streamlit as st
import pandas as pd
import io
import math
from datetime import date, timedelta

from app.models.models import Variedad
from app.services.enraizamiento_service import (
    obtener_semanas_enraizamiento_disponibles,
    generar_plano_enraizamiento_semanal,
    generar_pdf_plano_enraizamiento,
    cargar_inventario_recepcion,
    guardar_inventario_recepcion,
    cargar_inventario_lunes,
    guardar_inventario_lunes,
    precargar_inventario_desde_plano,
    ejecutar_compensacion_inventario,
    aprobar_ejecucion_y_descontar_inventario,
    cargar_ejecucion_real,
    guardar_ejecucion_real,
    precargar_ejecucion_desde_plano,
    procesar_carga_masiva_ejecucion,
    normalizar_codigo_semana,
    CAVIDADES_POR_BANDEJA,
    DIAS_PERMANENCIA_BANCO,
    SEMANAS_ENRAIZAMIENTO,
    TOTAL_HORAS_SEMANA_ESTANDAR,
    ESQUEJES_POR_CAMA_ESTANDAR,
    calcular_esquejes_efectivos_clavar,
    calcular_estado_disponibilidad,
)
from app.ui.styles import render_fiori_table_html, render_sap_badge

def render_enraizamiento_module(db):
    # Cargar catálogo de variedades para mapeos canónicos
    catalogo_vars_db = []
    mapa_variedad_db = {}
    if db is not None:
        try:
            catalogo_vars_db = db.query(Variedad).order_by(Variedad.nombre).all()
            for v in catalogo_vars_db:
                if v.nombre and str(v.nombre).strip():
                    nom = str(v.nombre).strip()
                    mapa_variedad_db[nom.lower()] = (
                        str(v.flor).strip() if v.flor else "Estándar",
                        str(v.color).strip() if v.color else "Mix"
                    )
        except Exception as e:
            print(f"Error al consultar catálogo de variedades: {e}")

    # 1. Semanas disponibles en el Pedido Aprobado
    modo_plan = "aprobado"
    factor_expansion = 1.0
    correr_variedades = True

    semanas_disp = obtener_semanas_enraizamiento_disponibles(
        modo_plan=modo_plan,
        factor_expansion=factor_expansion,
        correr_variedades=correr_variedades,
        db=db
    )

    if not semanas_disp:
        st.warning("⚠️ No se encontraron órdenes de siembra en el archivo de pedidos consolidado maestro.")
        return

    # Resolución atemporal y dinámica de la semana por defecto
    hoy = date.today()
    sem_actual_iso = f"{hoy.isocalendar().year}{hoy.isocalendar().week:02d}"
    default_idx = 0
    for idx, s in enumerate(semanas_disp):
        s_enr = str(s.get("Semana_Enraizamiento", "")).replace("S", "").replace("s", "").strip()
        if s_enr >= sem_actual_iso:
            default_idx = idx
            break

    # Selector de Semana y Parámetros Operativos
    with st.container(border=True):
        def format_semana(opt):
            cam_txt = f" | {opt.get('Total_Camas', 0):.0f} cam." if opt.get('Total_Camas') else ""
            tot_tll = opt.get('Total_Tallos', 0)
            tll_txt = f" ➔ {tot_tll:,d} tallos" if tot_tll > 0 else ""
            return (
                f"{opt['Semana_Enraizamiento_Label']} "
                f"(Siembra {opt['Semana_Siembra_Label']} ➔ Cosecha {opt.get('Semana_Cosecha_Label', '')} | {opt['Temporada']}) — "
                f"{opt['Total_Esquejes']:,d} esq.{tll_txt} ({opt['Total_Bandejas_112']:,d} band.{cam_txt})"
            )

        col_sem, col_mod, col_cap = st.columns([2.0, 1.0, 1.0])
        with col_sem:
            semana_sel = st.selectbox(
                "Semana de enraizamiento a programar:",
                options=semanas_disp,
                index=default_idx,
                format_func=format_semana,
                help="Semana en la que ingresa el material vegetal a las camas de nebulización en propagación."
            )
        with col_mod:
            modelo_sel = st.selectbox(
                "Modelo operativo:",
                options=["⭐ Plan Operativo Aprobado S&OP", "📋 Base Histórica Plataforma"],
                index=0,
                help="El Plan Operativo Aprobado sincroniza directamente con el pedido aprobado de S&OP."
            )
            if "Base Histórica" in modelo_sel:
                modo_plan = "plataforma_base"

        with col_cap:
            base_cap_sel = st.selectbox(
                "Capacidad Camas:",
                options=[
                    "🏗️ Capacidad Física por Bloque",
                    "🚜 Promedio Ponderado Finca",
                    "📦 Estándar Fijo (5,200 esq/cama)"
                ],
                index=0,
                help="Ajusta el enraizamiento respetando las dimensiones agronómicas del bloque de destino."
            )
            if "Capacidad Física" in base_cap_sel:
                base_capacidad = "bloque"
            elif "Promedio Ponderado" in base_cap_sel:
                base_capacidad = "finca"
            else:
                base_capacidad = "std_5200"

        # Caption limpio y atemporal (sin banners azules saturantes)
        if semana_sel:
            st.caption(
                f"🌱 **Programa Operativo Semana {semana_sel['Semana_Enraizamiento_Label']}:** "
                f"Siembra en campo: **{semana_sel['Semana_Siembra_Label']}** (3 sem en banco) • "
                f"Cosecha estimada: **{semana_sel.get('Semana_Cosecha_Label', '')}** (Temporada: **{semana_sel['Temporada']}**) • "
                f"Total programado: **{semana_sel['Total_Esquejes']:,d} esquejes** ({semana_sel['Total_Bandejas_112']:,d} bandejas 112, {int(round(semana_sel['Total_Camas'])):,d} camas completas)."
            )

    # Configuración de Cuadrilla (en expander discreto)
    with st.expander("👥 Configuración de Cuadrilla y Rendimientos de Clavado", expanded=False):
        c_rend1, c_rend2, c_rend3 = st.columns(3)
        with c_rend1:
            rend_fijo = st.number_input("Rendimiento Operario Normal (esq/h):", min_value=300, max_value=1200, value=700, step=25)
        with c_rend2:
            rend_refuerzo = st.number_input("Rendimiento Refuerzo (esq/h):", min_value=200, max_value=800, value=500, step=25)
        with c_rend3:
            rend_aprendizaje = st.number_input("Rendimiento Aprendizaje (esq/h):", min_value=100, max_value=600, value=350, step=25)

        c_op1, c_op2, c_op3 = st.columns(3)
        with c_op1:
            num_fijos = st.number_input("Operarios Fijos:", min_value=1, max_value=20, value=4, step=1)
        with c_op2:
            num_refuerzo = st.number_input("Operarios Refuerzo:", min_value=0, max_value=10, value=0, step=1)
        with c_op3:
            num_aprendizaje = st.number_input("Operarios Aprendizaje:", min_value=0, max_value=10, value=0, step=1)

    config_cuadrilla = {
        "operarios_fijos": num_fijos,
        "operarios_refuerzo": num_refuerzo,
        "operarios_aprendizaje": num_aprendizaje,
        "rendimiento_fijo": rend_fijo,
        "rendimiento_refuerzo": rend_refuerzo,
        "rendimiento_aprendizaje": rend_aprendizaje
    }

    cod_sem = semana_sel['Semana_Enraizamiento'] if semana_sel else "202643"

    # Verificar si existe inventario compensado
    df_inv_guardado = cargar_inventario_recepcion(cod_sem)

    # Generar Plano Operativo
    res_plano = generar_plano_enraizamiento_semanal(
        db=db,
        semana_enraizamiento=cod_sem,
        config_cuadrilla=config_cuadrilla,
        modo_plan=modo_plan,
        factor_expansion=factor_expansion,
        correr_variedades=correr_variedades,
        base_capacidad=base_capacidad,
        df_inventario_ajustado=df_inv_guardado
    )

    kpis = res_plano.get('kpis', {})
    mano_obra = res_plano.get('resumen_mano_obra', {})
    df_detallado = res_plano.get('df_plano_detallado', pd.DataFrame())
    df_res_dia = res_plano.get('df_resumen_diario', pd.DataFrame())

    tot_esq = kpis.get('total_esquejes', 0)
    tot_ban = kpis.get('total_bandejas', 0)
    tot_cam = kpis.get('total_camas', 0)
    tot_op_fijos = mano_obra.get('total_operarios_fijos', 4)
    bal_sem = mano_obra.get('balance_semanal_operarios', 0)
    estado_sem = "🟢 Cubierta" if bal_sem >= 0 else ("🟡 Ajustada" if bal_sem >= -1.0 else f"🔴 Sobrecarga (+{abs(bal_sem):.0f})")

    # =========================================================================
    # 4 TARJETAS TOP KPI HORIZON (ESTÁNDAR EJECUTIVO UNIFICADO 122px)
    # =========================================================================
    kpi_col1, kpi_col2, kpi_col3, kpi_col4 = st.columns(4)
    with kpi_col1:
        with st.container(border=True):
            st.caption("TOTAL ESQUEJES PROGRAMADOS")
            st.markdown(f"**{tot_esq:,d} esq**")
            st.caption(f"{kpis.get('num_lotes', 0)} lotes • {semana_sel['Temporada']}")
    with kpi_col2:
        with st.container(border=True):
            st.caption("BANDEJAS ESTANDARIZADAS")
            st.markdown(f"**{tot_ban:,d} bandejas**")
            st.caption(f"112 cavidades • {kpis.get('rendimiento_ponderado', 700):,.0f} esq/h")
    with kpi_col3:
        with st.container(border=True):
            st.caption("CAMAS EQUIVALENTES")
            st.markdown(f"**{int(round(tot_cam)):,d} camas**")
            st.caption(f"Estándar 5,200 esq/cama • Siembra {semana_sel['Semana_Siembra_Label']}")
    with kpi_col4:
        with st.container(border=True):
            st.caption("CUADRILLA & CAPACIDAD")
            st.markdown(f"**{tot_op_fijos} Op. ({estado_sem})**")
            st.caption(f"{kpis.get('horas_requeridas', 0):.1f}h req / {kpis.get('horas_disponibles', 0):.1f}h disp")

    # =========================================================================
    # CONSOLIDACIÓN EN 3 PESTAÑAS OPERATIVAS LIMPIAS
    # =========================================================================
    tab_plano, tab_inventario, tab_ejecutado = st.tabs([
        "📋 Plano Operativo Semanal",
        "📦 Control de Inventario y Recepción",
        "✅ Registro de Ejecutado Real"
    ])

    # -------------------------------------------------------------------------
    # PESTAÑA 1: PLANO OPERATIVO SEMANAL
    # -------------------------------------------------------------------------
    with tab_plano:
        st.subheader("📄 Hoja de Ruta de Clavado por Lote y Variedad")

        es_plano_ajustado = res_plano.get('es_ajustado_inventario', False)
        if es_plano_ajustado:
            st.caption("⚡ **Plano sincronizado con Inventario Real:** Incluye compensaciones en camas completas (5,200).")

        # Botones de Descarga en barra superior
        col_btn1, col_btn2, col_spacer = st.columns([1.5, 1.5, 3])
        pdf_bytes = generar_pdf_plano_enraizamiento(res_plano)
        label_pdf = "📥 Descargar Plano en PDF"

        with col_btn1:
            st.download_button(
                label=label_pdf,
                data=pdf_bytes,
                file_name=f"Plano_Enraizamiento_{res_plano['semana_enraizamiento_label']}.pdf",
                mime="application/pdf",
                type="primary",
                help="Descarga el plano en formato horizontal con firmas y casillas de control para entregar a propagación."
            )

        excel_buffer = io.BytesIO()
        with pd.ExcelWriter(excel_buffer, engine='openpyxl') as writer:
            df_detallado.to_excel(writer, index=False, sheet_name='Plano_Enraizamiento')
            df_res_dia.to_excel(writer, index=False, sheet_name='Resumen_Diario')
        with col_btn2:
            st.download_button(
                label="📊 Descargar Plano en Excel",
                data=excel_buffer.getvalue(),
                file_name=f"Plano_Enraizamiento_{res_plano['semana_enraizamiento_label']}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                type="secondary",
                help="Descarga la data detallada y resumen diario en formato Excel."
            )

        # Filtros rápidos
        c_f1, c_f2 = st.columns(2)
        with c_f1:
            flores_disp = sorted(df_detallado['Flor'].unique()) if not df_detallado.empty else []
            filtro_flor = st.multiselect("Filtrar por tipo de flor:", options=flores_disp, default=[], placeholder="Todas las flores")
        with c_f2:
            dias_disp = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado"]
            filtro_dias = st.multiselect("Filtrar por día programado:", options=dias_disp, default=[], placeholder="Todos los días")

        df_display = df_detallado.copy()
        if filtro_flor and not df_display.empty:
            df_display = df_display[df_display['Flor'].isin(filtro_flor)]
        if filtro_dias and not df_display.empty:
            df_display = df_display[df_display['Dia_Programado'].isin(filtro_dias)]

        if not df_display.empty:
            # Construir columna limpia Destino: Siembra ➔ Cosecha
            df_display['Destino'] = df_display.apply(
                lambda r: f"S{str(r.get('Semana_Siembra','')).replace('S','')} ➔ S{str(r.get('Semana_Cosecha','')).replace('S','')}", axis=1
            )
            df_display['Camas_Enteras'] = df_display['Camas_Campo'].apply(lambda x: int(round(x)) if pd.notnull(x) else 0)

            # TABLA EJECUTIVA DE 8 COLUMNAS ESENCIALES (CERO SATURACIÓN)
            cols_tabla_8 = [
                "Dia_Programado", "Flor", "Color", "Variedad",
                "Esquejes", "Bandejas_112", "Camas_Enteras", "Destino"
            ]

            # Fila de Totales
            row_tot = {
                "Dia_Programado": "TOTAL GENERAL",
                "Flor": "-",
                "Color": "-",
                "Variedad": f"{len(df_display)} Variedades",
                "Esquejes": int(df_display['Esquejes'].sum()),
                "Bandejas_112": int(df_display['Bandejas_112'].sum()),
                "Camas_Enteras": int(df_display['Camas_Enteras'].sum()),
                "Destino": f"{semana_sel['Temporada']}"
            }
            df_tabla_final = pd.concat([df_display[cols_tabla_8], pd.DataFrame([row_tot])], ignore_index=True)

            df_tabla_ren = df_tabla_final.rename(columns={
                "Dia_Programado": "Día Clavado",
                "Flor": "Flor",
                "Color": "Color",
                "Variedad": "Variedad",
                "Esquejes": "Esquejes a Clavar",
                "Bandejas_112": "Bandejas (112)",
                "Camas_Enteras": "Camas (5,200)",
                "Destino": "Destino (Siembra ➔ Cosecha)"
            })
            render_fiori_table_html(df_tabla_ren, max_height="480px")

        # SUB-RESUMEN INTEGRADO: DISTRIBUCIÓN DIARIA Y CUADRILLA (MISMA VISTA)
        st.divider()
        st.markdown("#### ⏱️ Distribución Diaria de Clavado y Cuadrilla Semanal")
        st.caption("Nivelación de jornadas efectivas (46.5h semanales, deduciendo 30 min de almuerzo L-V). Concentra el pico de corte los jueves.")

        if not df_res_dia.empty:
            cols_dia_disp = [
                "Dia", "Horas_Jornada", "Total_Esquejes", "Bandejas (112)",
                "% Semana", "Horas Requeridas", "Operarios Requeridos", "Estado"
            ]
            cols_dia_avail = [c for c in cols_dia_disp if c in df_res_dia.columns]
            df_dia_ren = df_res_dia[cols_dia_avail].rename(columns={
                "Dia": "Día",
                "Horas_Jornada": "Horas Efectivas",
                "Total_Esquejes": "Esquejes Día",
                "Bandejas (112)": "Bandejas Día",
                "% Semana": "% del Total",
                "Horas Requeridas": "Horas Req.",
                "Operarios Requeridos": "Op. Requeridos",
                "Estado": "Capacidad"
            })
            render_fiori_table_html(df_dia_ren, max_height="300px")

    # -------------------------------------------------------------------------
    # PESTAÑA 2: CONTROL DE INVENTARIO Y RECEPCIÓN (LUNES)
    # -------------------------------------------------------------------------
    with tab_inventario:
        st.subheader("📦 Control de Recepción de Material Vegetal y Cuarto Frío")
        st.caption("Cruce del plano contra el material vegetal recibido de propagación. Modula compensaciones estrictamente en camas completas (5,200).")

        session_key_inv = f"df_inv_recepcion_{cod_sem}"
        if session_key_inv not in st.session_state:
            df_g = cargar_inventario_recepcion(cod_sem)
            if df_g is not None and not df_g.empty:
                st.session_state[session_key_inv] = df_g
            else:
                st.session_state[session_key_inv] = precargar_inventario_desde_plano(res_plano)

        df_inv = st.session_state[session_key_inv]

        # Barra de acciones
        c_inv_a1, c_inv_a2, c_inv_a3, c_inv_a4 = st.columns([1.5, 1.8, 1.2, 1.2])
        with c_inv_a1:
            btn_guardar_inv = st.button("💾 Guardar Recepción", type="primary", key="btn_save_inv", width="stretch")
        with c_inv_a2:
            btn_comp_auto = st.button("⚡ Aplicar Compensación Automática (Camas 5,200)", type="secondary", key="btn_comp_auto", width="stretch")
        with c_inv_a3:
            btn_reset_inv = st.button("🔄 Recargar Plano", key="btn_reset_inv", width="stretch")
        with c_inv_a4:
            excel_inv_bytes = io.BytesIO()
            with pd.ExcelWriter(excel_inv_bytes, engine='openpyxl') as wr:
                df_inv.to_excel(wr, index=False, sheet_name='Inventario_Recepcion')
            st.download_button(
                label="📥 Exportar Excel",
                data=excel_inv_bytes.getvalue(),
                file_name=f"Inventario_Recepcion_{cod_sem}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                width="stretch"
            )

        if btn_reset_inv:
            st.session_state[session_key_inv] = precargar_inventario_desde_plano(res_plano)
            st.rerun()

        if btn_comp_auto:
            df_comp_res, advs = ejecutar_compensacion_inventario(
                df_inv,
                absorber_excedentes_a_campo=True,
                db=db
            )
            st.session_state[session_key_inv] = df_comp_res
            guardar_inventario_recepcion(cod_sem, df_comp_res)
            st.toast("✅ Compensación modular de camas completas aplicada.")
            st.rerun()

        if btn_guardar_inv:
            guardar_inventario_recepcion(cod_sem, df_inv)
            st.toast("✅ Inventario guardado exitosamente.")

        # Columnas limpias para la tabla de inventario
        cols_inv_show = [
            'Flor', 'Color', 'Variedad', 'Esquejes_Requeridos',
            'Stock_Cuarto_Frio', 'Esquejes_Recepcion', 'Total_Disponible',
            'Compensacion_Volumen', 'Reprogramado_Siguiente_Semana', 'Estado_Disponibilidad'
        ]
        cols_inv_avail = [c for c in cols_inv_show if c in df_inv.columns]

        df_inv_ren = df_inv[cols_inv_avail].rename(columns={
            'Flor': 'Flor',
            'Color': 'Color',
            'Variedad': 'Variedad',
            'Esquejes_Requeridos': 'Programado Plano',
            'Stock_Cuarto_Frio': 'Stock Cuarto Frío',
            'Esquejes_Recepcion': 'Recibido Lunes',
            'Total_Disponible': 'Total Físico',
            'Compensacion_Volumen': 'Compensación (+/-)',
            'Reprogramado_Siguiente_Semana': 'Reprogramado (+1w)',
            'Estado_Disponibilidad': 'Estado Disponibilidad'
        })
        render_fiori_table_html(df_inv_ren, max_height="450px")

    # -------------------------------------------------------------------------
    # PESTAÑA 3: REGISTRO DE EJECUTADO REAL
    # -------------------------------------------------------------------------
    with tab_ejecutado:
        st.subheader("✅ Registro y Cumplimiento de Clavado Real")
        st.caption("Captura de bandejas y esquejes efectivamente clavados en banco. Al aprobar, descuenta de cuarto frío.")

        session_key_ejec = f"df_ejec_real_{cod_sem}"
        if session_key_ejec not in st.session_state:
            df_ej = cargar_ejecucion_real(cod_sem)
            if df_ej is not None and not df_ej.empty:
                st.session_state[session_key_ejec] = df_ej
            else:
                st.session_state[session_key_ejec] = precargar_ejecucion_desde_plano(res_plano)

        df_ejec = st.session_state[session_key_ejec]

        # Carga masiva rápida por Excel
        with st.expander("📤 Carga Masiva de Ejecución Real desde Excel", expanded=False):
            up_ejec_file = st.file_uploader("Seleccionar Excel de ejecución:", type=["xlsx", "xls"], key="up_ejec_rapido")
            if up_ejec_file is not None:
                if st.button("Procesar Archivo Masivo", type="primary", key="btn_proc_up_ejec"):
                    df_up = pd.read_excel(up_ejec_file)
                    res_c = procesar_carga_masiva_ejecucion(df_up, db)
                    if res_c.get("exito"):
                        st.session_state.pop(session_key_ejec, None)
                        st.toast("✅ Ejecución masiva incorporada exitosamente.")
                        st.rerun()

        # Botones de Guardar y Aprobar
        col_ej1, col_ej2, col_ej3 = st.columns([1.5, 2.0, 2.0])
        with col_ej1:
            if st.button("💾 Guardar Ejecución", type="primary", key="btn_save_ejec", width="stretch"):
                guardar_ejecucion_real(cod_sem, df_ejec)
                st.toast("✅ Ejecución guardada exitosamente.")
        with col_ej2:
            if st.button("🔒 Aprobar Semana y Descontar Inventario", type="secondary", key="btn_aprob_ejec", width="stretch"):
                res_aprob = aprobar_ejecucion_y_descontar_inventario(cod_sem, df_ejec)
                st.toast(res_aprob.get("mensaje", "Semana aprobada."))
        with col_ej3:
            if st.button("🔄 Recargar Valores del Plano", key="btn_reload_ejec", width="stretch"):
                st.session_state[session_key_ejec] = precargar_ejecucion_desde_plano(res_plano)
                st.rerun()

        # Tabla Ejecutiva de Cumplimiento
        cols_ej_show = [
            'Flor', 'Color', 'Variedad', 'Bandejas_Programadas', 'Bandejas_Reales',
            'Esquejes_Reales', 'Cumplimiento_%', 'Observaciones'
        ]
        cols_ej_avail = [c for c in cols_ej_show if c in df_ejec.columns]

        df_ejec_ren = df_ejec[cols_ej_avail].rename(columns={
            'Flor': 'Flor',
            'Color': 'Color',
            'Variedad': 'Variedad',
            'Bandejas_Programadas': 'Bandejas Prog.',
            'Bandejas_Reales': 'Bandejas Clavadas',
            'Esquejes_Reales': 'Esquejes Reales',
            'Cumplimiento_%': 'Cumplimiento %',
            'Observaciones': 'Observaciones'
        })
        render_fiori_table_html(df_ejec_ren, max_height="450px")
