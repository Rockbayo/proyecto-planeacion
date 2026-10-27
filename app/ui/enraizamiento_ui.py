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
    # Cargar catálogo de variedades para mapeos y listas desplegables
    catalogo_vars_db = []
    mapa_variedad_db = {}
    lista_nombres_db = []
    if db is not None:
        try:
            catalogo_vars_db = db.query(Variedad).order_by(Variedad.nombre).all()
            for v in catalogo_vars_db:
                if v.nombre and str(v.nombre).strip():
                    nom = str(v.nombre).strip()
                    lista_nombres_db.append(nom)
                    mapa_variedad_db[nom.lower()] = (
                        str(v.flor).strip() if v.flor else "Estándar",
                        str(v.color).strip() if v.color else "Mix"
                    )
            lista_nombres_db = sorted(list(set(lista_nombres_db)))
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
            df_display['Destino'] = df_display.apply(
                lambda r: f"S{str(r.get('Semana_Siembra','')).replace('S','')} ➔ S{str(r.get('Semana_Cosecha','')).replace('S','')}", axis=1
            )
            df_display['Camas_Enteras'] = df_display['Camas_Campo'].apply(lambda x: int(round(x)) if pd.notnull(x) else 0)

            # TABLA EJECUTIVA DE 8 COLUMNAS ESENCIALES
            cols_tabla_8 = [
                "Dia_Programado", "Flor", "Color", "Variedad",
                "Esquejes", "Bandejas_112", "Camas_Enteras", "Destino"
            ]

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

        # SUB-RESUMEN INTEGRADO: DISTRIBUCIÓN DIARIA Y CUADRILLA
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
        st.caption("Edita directamente en la tabla las existencias en **Cuarto Frío**, los esquejes de **Recepción Lunes** y las **Pérdidas/Bajas**. Modula compensaciones en camas completas (5,200).")

        session_key_inv = f"df_inv_recepcion_{cod_sem}"
        if session_key_inv not in st.session_state:
            df_g = cargar_inventario_recepcion(cod_sem)
            if df_g is not None and not df_g.empty:
                st.session_state[session_key_inv] = df_g
            else:
                st.session_state[session_key_inv] = precargar_inventario_desde_plano(res_plano)

        df_inv = st.session_state[session_key_inv].copy().reset_index(drop=True)

        # Sanitizar columnas numéricas requeridas
        for col_req in ['Stock_Cuarto_Frio', 'Esquejes_Recepcion', 'Bajas_Descartes']:
            if col_req not in df_inv.columns:
                df_inv[col_req] = 0
            df_inv[col_req] = pd.to_numeric(df_inv[col_req], errors='coerce').fillna(0).astype(int)

        if 'Esquejes_Requeridos' not in df_inv.columns:
            df_inv['Esquejes_Requeridos'] = 0
        df_inv['Esquejes_Requeridos'] = pd.to_numeric(df_inv['Esquejes_Requeridos'], errors='coerce').fillna(0).astype(int)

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

        nombres_existentes_inv = set(df_inv['Variedad'].dropna().astype(str).str.strip())
        lista_opciones_inv = sorted(list(set(lista_nombres_db) | {n for n in nombres_existentes_inv if n}))

        # Editor Interactivo de Inventario (Permite ingresar Stock Frío, Recepción y Bajas)
        cols_orden_editor_inv = [
            "Flor", "Color", "Variedad", "Esquejes_Requeridos",
            "Stock_Cuarto_Frio", "Esquejes_Recepcion", "Bajas_Descartes",
            "Total_Disponible", "Diferencia_Saldo", "Compensacion_Volumen",
            "Reprogramado_Siguiente_Semana", "Estado_Disponibilidad", "Observaciones"
        ]
        cols_orden_editor_inv = [c for c in cols_orden_editor_inv if c in df_inv.columns]

        df_inv_editado = st.data_editor(
            df_inv,
            key=f"editor_inv_{cod_sem}",
            column_order=cols_orden_editor_inv,
            num_rows="dynamic",
            width="stretch",
            hide_index=True,
            column_config={
                "Flor": st.column_config.TextColumn("Flor", disabled=True),
                "Color": st.column_config.TextColumn("Color", disabled=True),
                "Variedad": st.column_config.SelectboxColumn("Variedad", options=lista_opciones_inv, required=True),
                "Esquejes_Requeridos": st.column_config.NumberColumn("Programado (Plano)", disabled=True, format="%d"),
                "Stock_Cuarto_Frio": st.column_config.NumberColumn("Stock Cuarto Frío", min_value=0, step=100, format="%d", help="Existencias en cuarto frío"),
                "Esquejes_Recepcion": st.column_config.NumberColumn("Recepción Lunes", min_value=0, step=100, format="%d", help="Material recibido de propagación"),
                "Bajas_Descartes": st.column_config.NumberColumn("Pérdidas / Bajas", min_value=0, step=50, format="%d", help="Mermas sanitarias o daño en transporte"),
                "Total_Disponible": st.column_config.NumberColumn("Total Disponible", disabled=True, format="%d"),
                "Diferencia_Saldo": st.column_config.NumberColumn("Diferencia (+/-)", disabled=True, format="%+d"),
                "Compensacion_Volumen": st.column_config.NumberColumn("Compensación", disabled=True, format="%+d"),
                "Reprogramado_Siguiente_Semana": st.column_config.NumberColumn("Reprog. (+1w)", disabled=True, format="%d"),
                "Estado_Disponibilidad": st.column_config.TextColumn("Estado", disabled=True),
                "Observaciones": st.column_config.TextColumn("Observaciones")
            }
        )

        # Actualizar cálculos dinámicos del editor
        if df_inv_editado is not None and not df_inv_editado.empty:
            df_inv_editado['Total_Disponible'] = (
                pd.to_numeric(df_inv_editado['Stock_Cuarto_Frio'], errors='coerce').fillna(0).astype(int) +
                pd.to_numeric(df_inv_editado['Esquejes_Recepcion'], errors='coerce').fillna(0).astype(int) -
                pd.to_numeric(df_inv_editado['Bajas_Descartes'], errors='coerce').fillna(0).astype(int)
            )
            df_inv_editado['Diferencia_Saldo'] = (
                df_inv_editado['Total_Disponible'] -
                pd.to_numeric(df_inv_editado['Esquejes_Requeridos'], errors='coerce').fillna(0).astype(int)
            )
            # Autocompletar flor y color para filas nuevas
            for idx_row in df_inv_editado.index:
                var_name = str(df_inv_editado.loc[idx_row, 'Variedad']).strip().lower()
                if var_name in mapa_variedad_db:
                    df_inv_editado.loc[idx_row, 'Flor'] = mapa_variedad_db[var_name][0]
                    df_inv_editado.loc[idx_row, 'Color'] = mapa_variedad_db[var_name][1]
                df_inv_editado.loc[idx_row, 'Estado_Disponibilidad'] = calcular_estado_disponibilidad(df_inv_editado.loc[idx_row])

            st.session_state[session_key_inv] = df_inv_editado

        # Manejo de acciones
        if btn_reset_inv:
            st.session_state[session_key_inv] = precargar_inventario_desde_plano(res_plano)
            st.rerun()

        if btn_guardar_inv:
            df_to_save = st.session_state[session_key_inv]
            exito_save = guardar_inventario_recepcion(df_to_save, semana_enraizamiento=cod_sem)
            if exito_save:
                st.toast("✅ Inventario, recepción y bajas guardados exitosamente.")
                st.success(f"✅ Recepción e inventario guardados para la semana {cod_sem}.")
            else:
                st.error("Error al guardar inventario de recepción.")

        if btn_comp_auto:
            df_current_comp = st.session_state[session_key_inv]
            df_comp_res, advs = ejecutar_compensacion_inventario(
                df_current_comp,
                absorber_excedentes_a_campo=True,
                db=db
            )
            st.session_state[session_key_inv] = df_comp_res
            guardar_inventario_recepcion(df_comp_res, semana_enraizamiento=cod_sem)
            st.toast("✅ Compensación modular de camas completas aplicada.")
            st.success("✅ Compensación de camas completas calculada y guardada.")
            st.rerun()

    # -------------------------------------------------------------------------
    # PESTAÑA 3: REGISTRO DE EJECUTADO REAL
    # -------------------------------------------------------------------------
    with tab_ejecutado:
        st.subheader("✅ Registro y Cumplimiento de Clavado Real")
        st.caption("Ingresa directamente en la tabla las **Bandejas Clavadas Reales** por variedad. Al aprobar, se descuentan del inventario y se transfiere el remanente a la siguiente semana.")

        session_key_ejec = f"df_ejec_real_{cod_sem}"
        if session_key_ejec not in st.session_state:
            df_ej = cargar_ejecucion_real(cod_sem)
            if df_ej is not None and not df_ej.empty:
                st.session_state[session_key_ejec] = df_ej
            else:
                st.session_state[session_key_ejec] = precargar_ejecucion_desde_plano(res_plano)

        df_ejec = st.session_state[session_key_ejec].copy().reset_index(drop=True)

        # Sanitizar columnas numéricas requeridas
        for col_req in ['Bandejas_Programadas', 'Esquejes_Programados', 'Bandejas_Reales', 'Esquejes_Reales']:
            if col_req not in df_ejec.columns:
                df_ejec[col_req] = 0
            df_ejec[col_req] = pd.to_numeric(df_ejec[col_req], errors='coerce').fillna(0).astype(int)

        # Carga masiva opcional desde Excel (para migración de archivos previos)
        with st.expander("📤 Carga Masiva de Ejecución Real desde Excel (Archivo Histórico)", expanded=False):
            up_ejec_file = st.file_uploader("Seleccionar Excel de ejecución:", type=["xlsx", "xls"], key="up_ejec_rapido")
            if up_ejec_file is not None:
                if st.button("Procesar Archivo Masivo", type="primary", key="btn_proc_up_ejec"):
                    df_up = pd.read_excel(up_ejec_file)
                    res_c = procesar_carga_masiva_ejecucion(df_up, db)
                    if res_c.get("exito"):
                        st.session_state.pop(session_key_ejec, None)
                        st.toast("✅ Ejecución masiva incorporada exitosamente.")
                        st.rerun()

        # Barra de acciones
        col_ej1, col_ej2, col_ej3 = st.columns([1.5, 2.0, 1.5])
        with col_ej1:
            btn_guardar_ejec = st.button("💾 Guardar Ejecución", type="primary", key="btn_save_ejec", width="stretch")
        with col_ej2:
            btn_aprob_ejec = st.button("🔒 Aprobar Semana y Descontar Inventario", type="secondary", key="btn_aprob_ejec", width="stretch")
        with col_ej3:
            btn_reload_ejec = st.button("🔄 Recargar desde Plano", key="btn_reload_ejec", width="stretch")

        nombres_existentes_ejec = set(df_ejec['Variedad'].dropna().astype(str).str.strip())
        lista_opciones_ejec = sorted(list(set(lista_nombres_db) | {n for n in nombres_existentes_ejec if n}))

        # Editor Interactivo de Ejecutado Real (Permite ingresar Bandejas Clavadas y Observaciones)
        cols_orden_editor_ejec = [
            "Dia_Clavado", "Flor", "Color", "Variedad",
            "Bandejas_Programadas", "Esquejes_Programados",
            "Bandejas_Reales", "Esquejes_Reales", "Cumplimiento_Pct",
            "Estado", "Observaciones"
        ]
        cols_orden_editor_ejec = [c for c in cols_orden_editor_ejec if c in df_ejec.columns]

        df_ejec_editado = st.data_editor(
            df_ejec,
            key=f"editor_ejec_{cod_sem}",
            column_order=cols_orden_editor_ejec,
            num_rows="dynamic",
            width="stretch",
            hide_index=True,
            column_config={
                "Dia_Clavado": st.column_config.SelectboxColumn("Día Clavado", options=["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado"], required=True),
                "Flor": st.column_config.TextColumn("Flor", disabled=True),
                "Color": st.column_config.TextColumn("Color", disabled=True),
                "Variedad": st.column_config.SelectboxColumn("Variedad", options=lista_opciones_ejec, required=True),
                "Bandejas_Programadas": st.column_config.NumberColumn("Bandejas Prog.", disabled=True, format="%d"),
                "Esquejes_Programados": st.column_config.NumberColumn("Esquejes Prog.", disabled=True, format="%d"),
                "Bandejas_Reales": st.column_config.NumberColumn("Bandejas Clavadas (Real)", min_value=0, step=1, format="%d", help="Bandejas de 112 cavidades clavadas realmente"),
                "Esquejes_Reales": st.column_config.NumberColumn("Esquejes Clavados (Real)", min_value=0, step=112, format="%d", help="Esquejes clavados (se recalcula de bandejas)"),
                "Cumplimiento_Pct": st.column_config.NumberColumn("Cumplimiento %", disabled=True, format="%.1f%%"),
                "Estado": st.column_config.TextColumn("Estado", disabled=True),
                "Observaciones": st.column_config.TextColumn("Observaciones")
            }
        )

        # Actualizar cálculos dinámicos de ejecución
        if df_ejec_editado is not None and not df_ejec_editado.empty:
            df_ejec_editado['Bandejas_Reales'] = pd.to_numeric(df_ejec_editado['Bandejas_Reales'], errors='coerce').fillna(0).astype(int)
            df_ejec_editado['Esquejes_Reales'] = df_ejec_editado['Bandejas_Reales'] * 112
            esq_prog = pd.to_numeric(df_ejec_editado['Esquejes_Programados'], errors='coerce').fillna(0).astype(int).replace(0, 1)
            df_ejec_editado['Cumplimiento_Pct'] = ((df_ejec_editado['Esquejes_Reales'] / esq_prog) * 100.0).round(1)

            for idx_row in df_ejec_editado.index:
                var_name = str(df_ejec_editado.loc[idx_row, 'Variedad']).strip().lower()
                if var_name in mapa_variedad_db:
                    df_ejec_editado.loc[idx_row, 'Flor'] = mapa_variedad_db[var_name][0]
                    df_ejec_editado.loc[idx_row, 'Color'] = mapa_variedad_db[var_name][1]
                cump = df_ejec_editado.loc[idx_row, 'Cumplimiento_Pct']
                if cump >= 100.0:
                    df_ejec_editado.loc[idx_row, 'Estado'] = "🟢 Completo"
                elif cump > 0:
                    df_ejec_editado.loc[idx_row, 'Estado'] = f"🟡 Parcial ({cump:.0f}%)"
                else:
                    df_ejec_editado.loc[idx_row, 'Estado'] = "🔴 Pendiente"

            st.session_state[session_key_ejec] = df_ejec_editado

        # Manejo de acciones
        if btn_reload_ejec:
            st.session_state[session_key_ejec] = precargar_ejecucion_desde_plano(res_plano)
            st.rerun()

        if btn_guardar_ejec:
            df_to_save_ej = st.session_state[session_key_ejec]
            exito_ej = guardar_ejecucion_real(df_to_save_ej, semana_enraizamiento=cod_sem)
            if exito_ej:
                st.toast("✅ Ejecución real de clavado guardada exitosamente.")
                st.success(f"✅ Ejecución de clavado guardada para la semana {cod_sem}.")
            else:
                st.error("Error al guardar ejecución real.")

        if btn_aprob_ejec:
            df_curr_ejec = st.session_state[session_key_ejec]
            df_curr_inv = st.session_state.get(session_key_inv, df_inv)
            res_aprob = aprobar_ejecucion_y_descontar_inventario(
                semana_enraizamiento=cod_sem,
                df_ejecucion_semana=df_curr_ejec,
                df_inventario_semana=df_curr_inv
            )
            if res_aprob.get("exito"):
                st.success(res_aprob.get("mensaje", "Semana aprobada y descontada de cuarto frío exitosamente."))
                st.toast("🔒 Semana aprobada y descontada.")
            else:
                st.warning(res_aprob.get("mensaje", "No se pudo completar la aprobación."))
