import sys

import os

import json

import streamlit as st

import pandas as pd

from datetime import date

import plotly.graph_objects as go



# Añadir el directorio raíz al path

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))



from app.core.database import SessionLocal, engine

from app.models.models import Variedad

from app.services.forecast_service import generar_forecast_13wk, isocalendar_to_string

from app.services.alertas_service import render_panel_alertas_sop, obtener_alertas_sop

from app.ui.styles import (

    aplicar_tema_invernadero_industrial,

    estilizar_figura_plotly,

)



st.set_page_config(page_title="Flores Corporativas S&OP | Planeación Integrada", layout="wide", page_icon="🌸")

aplicar_tema_invernadero_industrial()



# Obtener sesión limpia para el render del script

@st.cache_data(ttl=600, show_spinner=False)
def obtener_forecast_3_tramos_cached(alpha=None, num_ciclos=None, params_json=None, horizonte_semanas=52):
    """Cache inteligente en memoria de alta velocidad (< 5ms) para el ForeCast de 3 Tramos."""
    import json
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

db = SessionLocal()



from app.ui.fiori_components import (
    render_fiori_shellbar_and_navigation,
    render_fiori_app_header,
    render_dashboard_kpi_cards
)

# Catálogo de secciones con títulos claros y en lenguaje ciudadano
MODULE_METADATA = {
    "Launchpad S&OP (Portada)": {
        "breadcrumb": "INICIO Y RESUMEN > PORTADA PRINCIPAL",
        "title": "Portada Principal de Planeación y Operaciones",
        "subtitle": "Tarjetas con el resumen al día de la finca, avisos importantes y acceso directo a todas las secciones.",
        "floorplan": "Vista: Portada de Accesos Rápidos",
        "badge": "10 Secciones Activas",
        "badge_type": "ok"
    },
    "Dashboard General": {
        "breadcrumb": "INICIO Y RESUMEN > TABLERO GENERAL",
        "title": "Tablero General de la Finca",
        "subtitle": "Resumen de plantas sembradas hoy en campo, gráficas por tipo de flor, avisos pendientes y carga de archivos base.",
        "floorplan": "Vista: Resumen General y Avisos",
        "badge": "Sistema al Día",
        "badge_type": "ok"
    },
    "Curvas e Índices (Campo)": {
        "breadcrumb": "DATOS DE CAMPO > RENDIMIENTO E HISTÓRICO",
        "title": "Curvas de Cosecha y Rendimiento en Campo",
        "subtitle": "Consulta cuántos días tarda en producir cada variedad, cuándo alcanza su pico y cuántos tallos da por planta.",
        "floorplan": "Vista: Consulta y Detalle por Variedad",
        "badge": "83 Curvas Validadas",
        "badge_type": "info"
    },
    "Calibración de Curvas": {
        "breadcrumb": "DATOS DE CAMPO > AJUSTE Y PRECISIÓN",
        "title": "Ajuste y Calibración de Cosechas",
        "subtitle": "Compara la flor que habíamos proyectado contra lo que realmente se cosechó para afinar los próximos cálculos.",
        "floorplan": "Vista: Comparativo Proyectado vs. Real",
        "badge": "Cálculo Ajustado",
        "badge_type": "info"
    },
    "ForeCast y Exportación": {
        "breadcrumb": "VENTAS Y COSECHA > PROYECCIÓN Y DESCARGAS",
        "title": "Proyección de Cosecha y Descarga de Formatos",
        "subtitle": "Unión clara de lo sembrado en tierra, lo que está en enraizamiento y los pedidos futuros, comparada contra la meta de ventas.",
        "floorplan": "Vista: Análisis de Cosecha y Tabla Dinámica",
        "badge": "Cumplimiento 102.7%",
        "badge_type": "ok"
    },
    "Programación Diaria y Temporadas": {
        "breadcrumb": "VENTAS Y COSECHA > CORTE DIARIO Y TEMPORADAS",
        "title": "Programación Diaria de Corte y Temporadas Clave",
        "subtitle": "Reparto de tallos a cortar de lunes a sábado según las horas de trabajo y preparación para San Valentín y Madres.",
        "floorplan": "Vista: Reparto Diario y Temporadas",
        "badge": "San Valentín 2027",
        "badge_type": "warn"
    },
    "Plan de Producción (MVA)": {
        "breadcrumb": "PLANEACIÓN DE PRODUCCIÓN > PLAN MAESTRO",
        "title": "Plan Maestro de Producción y Acuerdos con Planeación",
        "subtitle": "Consolidación de acuerdos de producción en tallos frente a la capacidad técnica y agronómica de la finca.",
        "floorplan": "Vista: Acuerdos y Mezcla de Variedades",
        "badge": "Plan Aprobado",
        "badge_type": "ok"
    },
    "Ocupación de Área y Capacidad": {
        "breadcrumb": "CAPACIDAD Y CULTIVO > OCUPACIÓN",
        "title": "Ocupación de Camas e Invernaderos",
        "subtitle": "Control del espacio usado y libre en cada bloque para no sobrepasar las 1,120 camas disponibles.",
        "floorplan": "Vista: Capacidad Física y Ocupación del Cultivo",
        "badge": "Máximo 1,120 Camas",
        "badge_type": "info"
    },
    "Pedido Material Vegetal": {
        "breadcrumb": "MATERIAL VEGETAL > PEDIDO DE ESQUEJES",
        "title": "Solicitud y Seguimiento de Pedido de Esquejes",
        "subtitle": "Control de órdenes regulares en firme (+24 sem), pedidos extemporáneos reactivos y cancelaciones de excedentes.",
        "floorplan": "Vista: Control de Pedidos de Material Vegetal",
        "badge": "Pedido al Día",
        "badge_type": "ok"
    },
    "Plan de Enraizamiento": {
        "breadcrumb": "ENRAIZAMIENTO Y SIEMBRA > PLAN DE ENRAIZAMIENTO",
        "title": "Plan Semanal de Enraizamiento",
        "subtitle": "Organización diaria de bandejas de 112 cavidades, días de permanencia y registro de lo clavado.",
        "floorplan": "Vista: Trabajo Semanal de Enraizamiento",
        "badge": "Semana 42: 466k",
        "badge_type": "ok"
    },
    "Plan de Siembra": {
        "breadcrumb": "ENRAIZAMIENTO Y SIEMBRA > PLAN DE SIEMBRA EN CAMPO",
        "title": "Plan Semanal de Siembra en Campo",
        "subtitle": "Programación de trasplante a camas definitivas usando únicamente las bandejas que ya completaron su enraizamiento.",
        "floorplan": "Vista: Trabajo Semanal en Campo",
        "badge": "Operación Activa",
        "badge_type": "info"
    }
}

alertas_sop_global = obtener_alertas_sop()

# Nivel 1: Barra Superior Global y Navegación por Áreas de Trabajo
modulo = render_fiori_shellbar_and_navigation(db, engine, alertas_sop_global)

meta = MODULE_METADATA.get(modulo, {
    "breadcrumb": f"PLANEACIÓN > {modulo.upper()}",
    "title": modulo,
    "subtitle": "Sección operativa de planeación agrícola.",
    "floorplan": "Vista Operativa",
    "badge": "Activo",
    "badge_type": "info"
})

# Nivel 2: Cabecera Limpia de Sección
render_fiori_app_header(
    breadcrumb=meta["breadcrumb"],
    title=meta["title"],
    subtitle=meta["subtitle"],
    status_badge=meta["badge"],
    status_type=meta["badge_type"],
    module_key=modulo.replace(" ", "_").lower()
)

from app.ui.curvas_ui import render_curvas_module
from app.ui.accuracy_ui import render_accuracy_module
from app.ui.actas_ui import render_actas_module
from app.ui.ocupacion_ui import render_ocupacion_module

if modulo == "Dashboard General":
    # 1. Tarjetas Ejecutivas Enriquecidas del Inventario Vivo en Campo + Resumen por Tipo de Flor
    render_dashboard_kpi_cards(engine, db)

    # 2. Panel Único de Avisos y Fechas Clave
    st.markdown("")
    render_panel_alertas_sop()

    

    st.divider()

    

    st.subheader("Carga de Insumos Maestros")

    st.caption("Archivos base y catálogos de sincronización institucional para toda la plataforma.")

    

    col_ins1, col_ins2, col_ins3 = st.columns(3)

    

    with col_ins1:

        with st.container(border=True):

            st.markdown("#### 📖 Catálogo de Variedades")

            st.caption("Maestro oficial de especies, colores y variedades.")

            total_catalog = db.query(Variedad).count()

            flores_count = pd.read_sql("SELECT flor, count(*) as cant FROM variedades GROUP BY flor", engine)

            flores_str = ", ".join([f"{r['flor']}: {r['cant']}" for _, r in flores_count.iterrows()]) if not flores_count.empty else "Ninguna"

            

            if total_catalog > 0:

                st.info(f"**Registradas:** {total_catalog:,} variedades\n\n*{flores_str}*")

            else:

                st.warning("⚠️ No hay catálogo de variedades registrado.")

                

            if "ver_upload_vars" not in st.session_state:

                st.session_state["ver_upload_vars"] = 0

            if "flash_vars_success" in st.session_state:

                st.success(st.session_state.pop("flash_vars_success"))

                

            uploaded_vars = st.file_uploader(

                "Cargar Listado(s) de Variedades", 

                type=["xlsx", "xls"], 

                accept_multiple_files=True, 

                key=f"upload_vars_{st.session_state['ver_upload_vars']}"

            )

            if uploaded_vars:

                if st.button("Procesar Catálogo de Variedades", width="stretch", key="btn_proc_vars"):

                    with st.spinner("Procesando listados de variedades..."):

                        from app.services.variedad_service import procesar_archivos_variedades

                        res = procesar_archivos_variedades(uploaded_vars, db)

                        st.session_state["ver_upload_vars"] += 1

                        st.session_state["flash_vars_success"] = f"✅ Catálogo actualizado con éxito: {res.get('total_en_db', 0)} variedades en total ({res.get('insertadas', 0)} nuevas, {res.get('actualizadas', 0)} actualizadas)."

                        st.toast("✅ Catálogo de Variedades actualizado exitosamente.")

                        st.rerun()

                    

    with col_ins2:

        with st.container(border=True):

            st.markdown("#### 🚜 Plano de Siembra")

            st.caption("Inventario vivo actual en camas de cultivo.")

            if os.path.exists("last_dataset_name.txt"):

                with open("last_dataset_name.txt", "r") as f:

                    last_file = f.read().strip()

            else:

                last_file = "Ninguno"

                

            st.info(f"**Archivo en Uso:** {last_file}\n\n*Base oficial de camas sembradas*")

            

            if "ver_upload_siembras" not in st.session_state:

                st.session_state["ver_upload_siembras"] = 0

            if "flash_siembras_success" in st.session_state:

                st.success(st.session_state.pop("flash_siembras_success"))

                

            uploaded_file = st.file_uploader(

                "Cargar nuevo archivo de Siembras", 

                type=["xlsx", "xls"], 

                key=f"upload_siembras_{st.session_state['ver_upload_siembras']}"

            )

            if uploaded_file is not None:

                if st.button("Procesar Siembras", width="stretch", key="btn_proc_siembras"):

                    with st.spinner("Procesando archivo de siembras..."):

                        file_path = "Siembra Actual (16).xlsx"

                        with open(file_path, "wb") as f:

                            f.write(uploaded_file.getbuffer())

                        

                        with open("last_dataset_name.txt", "w") as f:

                            f.write(uploaded_file.name)

                        

                        from scripts.ingestar_siembra import ingestar_siembra_actual

                        ingestar_siembra_actual()

                        

                        st.session_state["ver_upload_siembras"] += 1

                        st.session_state["flash_siembras_success"] = f"✅ Datos de siembra actualizados desde '{uploaded_file.name}'."

                        st.toast("✅ Archivo de siembras actualizado exitosamente.")

                        st.rerun()

                    

    with col_ins3:

        with st.container(border=True):

            st.markdown("#### 📦 Pedido Consolidado")

            st.caption("Compromisos de entrega y horizonte MVA.")

            if os.path.exists("PedidoConsolidado_master.xlsx"):

                st.info("✅ **Pedido Vigente:** Disponible en plataforma.\n\n*Horizonte comercial S&OP*")

            else:

                st.warning("⚠️ No hay Pedido Consolidado cargado.")

                

            if "ver_upload_pedido" not in st.session_state:

                st.session_state["ver_upload_pedido"] = 0

            if "flash_pedido_success" in st.session_state:

                st.success(st.session_state.pop("flash_pedido_success"))

                

            uploaded_pedido = st.file_uploader(

                "Cargar nuevo Pedido Consolidado", 

                type=["xlsx", "xls"], 

                key=f"upload_pedido_{st.session_state['ver_upload_pedido']}"

            )

            if uploaded_pedido is not None:

                st.caption("ℹ️ **Lógica S&OP:** Actualiza semanas y conserva histórico.")

                if st.button("Procesar y Sincronizar Pedido", type="primary", width="stretch", key="btn_proc_pedido"):

                    with st.spinner("Sincronizando pedido y preservando semanas históricas..."):

                        from app.services.mva_service import sincronizar_pedido_consolidado_master

                        res_sync = sincronizar_pedido_consolidado_master(uploaded_pedido)

                        if res_sync.get("status") == "success":

                            n_act = len(res_sync['semanas_actualizadas'])

                            n_hist = len(res_sync['semanas_historicas_preservadas'])

                            s_min = res_sync['semana_min']

                            s_max = res_sync['semana_max']

                            st.session_state["ver_upload_pedido"] += 1

                            st.session_state["flash_pedido_success"] = f"✅ Pedido sincronizado: {n_act} semanas actualizadas y {n_hist} semanas históricas conservadas (Total: {s_min} a {s_max}, {res_sync['total_variedades']} variedades)."

                            st.toast("✅ Pedido Consolidado sincronizado con éxito.")

                            st.rerun()

                        else:

                            st.error(f"Error procesando pedido: {res_sync.get('message', 'Desconocido')}")

                

    st.divider()



elif modulo == "Curvas e Índices (Campo)":

    render_curvas_module(db)



elif modulo == "Calibración de Curvas":

    render_accuracy_module(db)



elif modulo == "ForeCast y Exportación":
    
    # Selector de horizonte (13 Semanas PER13, 52 Semanas PER52, Personalizado)
    from app.services.enraizamiento_service import sumar_semanas_iso

    semana_actual = isocalendar_to_string(date.today())
    semanas_disponibles = [sumar_semanas_iso(semana_actual, i) for i in range(53)]

    col_hzt1, col_hzt2 = st.columns([2, 2])
    with col_hzt1:
        vista = st.radio(
            "Selecciona el horizonte de proyección:", 
            ["13 Semanas (PER13)", "52 Semanas (PER52)", "Personalizado"], 
            index=0,
            horizontal=True,
            key="fc_vista_horizonte"
        )
    
    sem_desde = semana_actual
    if "13" in vista or "PER13" in vista:
        sem_hasta = sumar_semanas_iso(semana_actual, 13)
        lim_hz = 14
    elif "52" in vista or "PER52" in vista:
        sem_hasta = sumar_semanas_iso(semana_actual, 51)
        lim_hz = 52
    else: # Personalizado
        with col_hzt2:
            col_p1, col_p2 = st.columns(2)
            sem_desde = col_p1.selectbox("Semana Desde:", semanas_disponibles, index=0)
            opciones_hasta = [s for s in semanas_disponibles if s >= sem_desde]
            idx_default = min(13, len(opciones_hasta) - 1)
            sem_hasta = col_p2.selectbox("Semana Hasta:", opciones_hasta, index=idx_default)
        lim_hz = 52
    
    # Alertas y Contexto S&OP por horizonte
    alertas_sop = obtener_alertas_sop()
    if "13" in vista or "PER13" in vista:
        a13 = alertas_sop.get("regla_13wk", {})
        st.caption(f"{a13.get('icono', '⏰')} **Regla 1 S&OP (13 Semanas / Webflowers PER13):** Cierre los Miércoles antes de las 12:00 m. {a13.get('mensaje', '')}")
    elif "52" in vista or "PER52" in vista:
        a52 = alertas_sop.get("regla_52wk", {})
        st.caption(f"{a52.get('icono', '📅')} **Regla 2 S&OP (52 Semanas / Anual PER52):** Carga los 4º Jueves de cada mes. {a52.get('mensaje', '')}")
    else:
        st.caption(f"🎯 **Horizonte Personalizado:** Visualizando rango operativo desde la semana **{sem_desde}** hasta la semana **{sem_hasta}**.")
    
    # Cargar parámetros biológicos calculados automáticamente
    from app.services.calibracion_service import cargar_parametros_calibrados
    params_cal = cargar_parametros_calibrados()
    params_flor_fc = params_cal.get('por_flor') if params_cal.get('fecha_calibracion') else None
    alpha_fc = None
    ciclos_fc = None
    
    with st.spinner(f"Construyendo balance S&OP en 3 tramos ({vista})..."):
        from app.services.mva_service import generar_forecast_3_tramos, llenar_plantilla_52_semanas
        
        
        import json
        p_json = json.dumps(params_flor_fc, sort_keys=True) if params_flor_fc else None
        df_forecast = obtener_forecast_3_tramos_cached(
            alpha=alpha_fc, 
            num_ciclos=ciclos_fc, 
            params_json=p_json, 
            horizonte_semanas=lim_hz
        )

        tramos_info = getattr(df_forecast, 'attrs', {}).get('tramos', {})
        t1_list = tramos_info.get('sems_t1', [])
        t2_list = tramos_info.get('sems_t2', [])
        t3_list = tramos_info.get('sems_t3', [])
        t1_lbl = f"({t1_list[0]} a {t1_list[-1]})" if t1_list else "(Suelo)"
        t2_lbl = f"({t2_list[0]} a {t2_list[-1]})" if t2_list else "(Enraizamiento)"
        t3_lbl = f"({t3_list[0]}+)" if t3_list else "(MVA)"

        st.info(f"💡 **Arquitectura S&OP Oficial en 3 Tramos:** "
                f"🟢 **Tramo 1 {t1_lbl}:** Inventario Vivo en Suelo (plano actual). | "
                f"🟠 **Tramo 2 {t2_lbl}:** Proyección del Enraizamiento Ejecutado en Plataforma. | "
                f"🟣 **Tramo 3 {t3_lbl}:** Proyección del Enraizamiento del Material Vegetal Planificado (MVA).")
        
    if df_forecast.empty:
        st.warning("No hay datos suficientes para generar el forecast.")
    else:
        semanas_cols = sorted([col for col in df_forecast.columns if str(col).startswith('202')])
        
        if "13" in vista or "PER13" in vista:
            semanas_futuras = [s for s in semanas_cols if s >= semana_actual][:14]
        elif "52" in vista or "PER52" in vista:
            semanas_futuras = [s for s in semanas_cols if s >= semana_actual][:52]
        else: # Personalizado
            semanas_futuras = [s for s in semanas_cols if sem_desde <= s <= sem_hasta]
            
        # Cargar Plan de Producción Aprobado (Demanda Comercial)
        plan_aprobado_path = "Plan_Aprobado.csv"
        plan_series_cap = pd.Series(0.0, index=semanas_futuras)
        df_plan_app = pd.DataFrame()
        
        if os.path.exists(plan_aprobado_path):
            try:
                df_plan_app = pd.read_csv(plan_aprobado_path)
                col_capacidad = 'Tallos a Producir (Capacidad)' if 'Tallos a Producir (Capacidad)' in df_plan_app.columns else 'Suma de Tallos'
                
                if 'Semana' in df_plan_app.columns:
                    def clean_semana(val):
                        if pd.isna(val): return ""
                        try: return str(int(float(val)))
                        except: return str(val).strip()
                            
                    df_plan_app['Semana'] = df_plan_app['Semana'].apply(clean_semana)
                    
                    if col_capacidad in df_plan_app.columns:
                        df_plan_grp_cap = df_plan_app.groupby('Semana')[col_capacidad].sum()
                        for sem_fut in semanas_futuras:
                            sem_clean = sem_fut.split(" ")[0]
                            if sem_clean in df_plan_grp_cap.index:
                                plan_series_cap[sem_fut] = df_plan_grp_cap[sem_clean]
            except Exception as e:
                st.warning(f"No se pudo leer el Plan Aprobado: {e}")

        # RESUMEN EJECUTIVO PREVIO A LAS PESTAÑAS
        fc_agrupado = pd.Series(0.0, index=semanas_futuras)
        tot_fc = 0.0
        tot_plan = 0.0
        brecha_tot = 0.0
        cumpl_global = 100.0

        if semanas_futuras:
            fc_agrupado = df_forecast[semanas_futuras].sum()
            tot_fc = float(fc_agrupado.sum())
            tot_plan = float(plan_series_cap.sum())
            brecha_tot = tot_fc - tot_plan
            cumpl_global = (tot_fc / tot_plan * 100) if tot_plan > 0 else 100.0

        if semanas_futuras:
            # 4 Tarjetas Ejecutivas Enriquecidas con altura homogénea
            col_k1, col_k2, col_k3, col_k4 = st.columns(4)

            with col_k1:
                with st.container(border=True):
                    st.markdown(
                        f"""
                        <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                            <div style="display: flex; justify-content: space-between; align-items: center;">
                                <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🌾 Oferta de Cosecha</span>
                                <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 5px; border-radius: 4px; background: #ECFDF5; color: #047857;">{len(semanas_futuras)} semanas</span>
                            </div>
                            <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                                {tot_fc:,.0f} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">tallos</small>
                            </div>
                            <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                                <div style="width: 100%; height: 100%; background-color: #059669; border-radius: 3px;"></div>
                            </div>
                            <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                                Proyección biológica en 3 tramos
                            </div>
                        </div>
                        """,
                        unsafe_allow_html=True
                    )

            with col_k2:
                with st.container(border=True):
                    st.markdown(
                        f"""
                        <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                            <div style="display: flex; justify-content: space-between; align-items: center;">
                                <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🎯 Plan de Producción</span>
                                <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 5px; border-radius: 4px; background: #E8F4FD; color: #0057D2;">Plan Aprobado</span>
                            </div>
                            <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                                {tot_plan:,.0f} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">tallos</small>
                            </div>
                            <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                                <div style="width: 100%; height: 100%; background-color: #0057D2; border-radius: 3px;"></div>
                            </div>
                            <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                                Meta acordada en Plan de Producción
                            </div>
                        </div>
                        """,
                        unsafe_allow_html=True
                    )

            with col_k3:
                with st.container(border=True):
                    bg_dif = "#ECFDF5" if brecha_tot >= 0 else "#FEF2F2"
                    col_dif = "#047857" if brecha_tot >= 0 else "#DC2626"
                    lbl_dif = "Superávit (+)" if brecha_tot >= 0 else "Déficit (-)"
                    txt_foot_dif = "Excedente vs Plan de Producción" if brecha_tot >= 0 else "Faltante vs Plan de Producción"
                    st.markdown(
                        f"""
                        <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                            <div style="display: flex; justify-content: space-between; align-items: center;">
                                <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">⚖️ Diferencia Neta</span>
                                <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 5px; border-radius: 4px; background: {bg_dif}; color: {col_dif};">{lbl_dif}</span>
                            </div>
                            <div style="font-size: 1.45rem; font-weight: 700; color: {col_dif}; line-height: 1.2;">
                                {brecha_tot:+,.0f} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">tallos</small>
                            </div>
                            <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                                <div style="width: 100%; height: 100%; background-color: {col_dif}; border-radius: 3px;"></div>
                            </div>
                            <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                                {txt_foot_dif}
                            </div>
                        </div>
                        """,
                        unsafe_allow_html=True
                    )

            with col_k4:
                with st.container(border=True):
                    bg_cov = "#ECFDF5" if cumpl_global >= 95 else ("#FFFBEB" if cumpl_global >= 85 else "#FEF2F2")
                    col_cov = "#047857" if cumpl_global >= 95 else ("#D97706" if cumpl_global >= 85 else "#DC2626")
                    lbl_cov = "En Meta" if cumpl_global >= 95 else ("Atención" if cumpl_global >= 85 else "Crítico")
                    st.markdown(
                        f"""
                        <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                            <div style="display: flex; justify-content: space-between; align-items: center;">
                                <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">📈 Nivel de Cobertura</span>
                                <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 5px; border-radius: 4px; background: {bg_cov}; color: {col_cov};">{lbl_cov}</span>
                            </div>
                            <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                                {cumpl_global:.1f}% <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">cobertura</small>
                            </div>
                            <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                                <div style="width: {min(100.0, cumpl_global):.1f}%; height: 100%; background-color: {col_cov}; border-radius: 3px;"></div>
                            </div>
                            <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                                Alineación Oferta vs Plan de Producción
                            </div>
                        </div>
                        """,
                        unsafe_allow_html=True
                    )


        # 3 PESTAÑAS ESTRUCTURALES Y DESPEJADAS
        tab_balance, tab_matriz, tab_export = st.tabs([
            "📈 Balance de Cosecha (Oferta vs. Plan de Producción)",
            "📋 Matriz de Cosecha y Brechas por Variedad",
            "📤 Diligenciar Plantillas (Webflowers y Anual)"
        ])

        # =====================================================================
        # PESTAÑA 1: BALANCE DE COSECHA (OFERTA VS. PLAN DE PRODUCCIÓN)
        # =====================================================================
        with tab_balance:
            # Estilos globales para tablas y dataframes con encabezados y totales en negrita
            st.markdown("""
            <style>
            div[data-testid="stDataFrame"] th,
            div[data-testid="stDataFrame"] div[role="columnheader"],
            div[data-testid="stDataFrame"] div[role="columnheader"] span {
                font-weight: 700 !important;
                color: #0F172A !important;
                background-color: #F1F5F9 !important;
            }
            </style>
            """, unsafe_allow_html=True)

            if semanas_futuras:
                st.markdown("")

                # Gráfica de Balance S&OP en 3 Tramos continuos sin duplicaciones
                fig_fc = go.Figure()
                y_fc = [fc_agrupado.get(s, 0) for s in semanas_futuras]

                tramos_meta = getattr(df_forecast, 'attrs', {}).get('tramos', {})
                all_t1 = tramos_meta.get('sems_t1', [])
                all_t2 = tramos_meta.get('sems_t2', [])
                all_t3 = tramos_meta.get('sems_t3', [])

                cfg_t1 = [s for s in all_t1 if s in semanas_futuras]
                cfg_t2 = [s for s in all_t2 if s in semanas_futuras]
                cfg_t3 = [s for s in all_t3 if s in semanas_futuras]

                # Fallback seguro: solo si la metadata de tramos no fue generada en lo absoluto
                if not all_t1 and not all_t2 and not all_t3:
                    lim1 = min(10, len(semanas_futuras))
                    cfg_t1 = semanas_futuras[:lim1]
                    lim2 = min(13, len(semanas_futuras)) if len(semanas_futuras) > 10 else lim1
                    cfg_t2 = semanas_futuras[lim1:lim2]
                    cfg_t3 = semanas_futuras[lim2:]

                # Tramo 1: Inventario Vivo en Suelo
                if cfg_t1:
                    y_t1 = [fc_agrupado.get(s, 0) for s in cfg_t1]
                    t1_name = f"1. Inventario Vivo en Suelo ({cfg_t1[0]} a {cfg_t1[-1]})"
                    fig_fc.add_trace(go.Scatter(
                        x=cfg_t1,
                        y=y_t1,
                        mode='lines+markers',
                        name=t1_name,
                        line=dict(color='#059669', width=3.2),
                        marker=dict(size=7, symbol='circle'),
                        hovertemplate="<b>Semana %{x}</b><br>🟢 Inventario Vivo (Suelo): %{y:,.0f} tallos<extra></extra>"
                    ))

                # Tramo 2: Enraizamiento Ejecutado en Plataforma (conecta con el último punto de T1 para continuidad)
                if cfg_t2:
                    plot_x_t2 = ([cfg_t1[-1]] if cfg_t1 else []) + cfg_t2
                    plot_y_t2 = [fc_agrupado.get(s, 0) for s in plot_x_t2]
                    t2_name = f"2. Enraizamiento Ejecutado ({cfg_t2[0]} a {cfg_t2[-1]})"
                    fig_fc.add_trace(go.Scatter(
                        x=plot_x_t2,
                        y=plot_y_t2,
                        mode='lines+markers',
                        name=t2_name,
                        line=dict(color='#D97706', width=3.2),
                        marker=dict(size=7, symbol='square'),
                        hovertemplate="<b>Semana %{x}</b><br>🟠 Enraizamiento Ejecutado: %{y:,.0f} tallos<extra></extra>"
                    ))

                # Tramo 3: Material Vegetal Planificado MVA (conecta con el último punto de T2 para continuidad)
                if cfg_t3:
                    last_pt = cfg_t2[-1] if cfg_t2 else (cfg_t1[-1] if cfg_t1 else None)
                    plot_x_t3 = ([last_pt] if last_pt else []) + cfg_t3
                    plot_y_t3 = [fc_agrupado.get(s, 0) for s in plot_x_t3]
                    t3_name = f"3. Material Vegetal Planificado MVA ({cfg_t3[0]}+)"
                    fig_fc.add_trace(go.Scatter(
                        x=plot_x_t3,
                        y=plot_y_t3,
                        mode='lines+markers',
                        name=t3_name,
                        line=dict(color='#7C3AED', width=3.2, dash='solid'),
                        marker=dict(size=7, symbol='diamond'),
                        hovertemplate="<b>Semana %{x}</b><br>🟣 Material Vegetal Pedido (MVA): %{y:,.0f} tallos<extra></extra>"
                    ))

                # Trazo 4: Plan de Producción Aprobado (Azul SAP Fiori #0057D2 dash)
                fig_fc.add_trace(go.Scatter(
                    x=semanas_futuras,
                    y=plan_series_cap,
                    mode='lines+markers',
                    name="Plan de Producción Aprobado",
                    line=dict(color='#0057D2', width=2.8, dash='dash'),
                    marker=dict(size=6, symbol='triangle-up'),
                    hovertemplate="<b>Semana %{x}</b><br>🟦 Plan de Producción Aprobado: %{y:,.0f} tallos<extra></extra>"
                ))

                fig_fc.update_layout(
                    title=f"Balance S&OP: Oferta de Cosecha vs. Plan de Producción ({vista})",
                    hovermode="x unified",
                    height=440,
                    margin=dict(l=20, r=20, t=50, b=20),
                    legend=dict(
                        orientation="h",
                        yanchor="bottom",
                        y=1.02,
                        xanchor="right",
                        x=1,
                        bgcolor="rgba(255,255,255,0.85)"
                    )
                )
                fig_fc = estilizar_figura_plotly(fig_fc)
                fig_fc.update_xaxes(
                    type='category', 
                    categoryorder='array', 
                    categoryarray=semanas_futuras,
                    title="Semana Operativa",
                    tickangle=-45
                )
                fig_fc.update_yaxes(title="Volumen de Tallos Proyectados")
                st.plotly_chart(fig_fc, width='stretch')

                # =============================================================
                # MATRIZ DE BALANCE SEMANAL TRANSPUESTA (S&OP EJECUTIVO)
                # =============================================================
                st.markdown("#### 📋 Matriz de Balance Semanal (Transpuesta)")
                st.caption("Comparativa semanal en filas con totales consolidados y brechas resaltadas.")

                fila_oferta = [fc_agrupado.get(s, 0) for s in semanas_futuras]
                fila_demanda = [plan_series_cap.get(s, 0) for s in semanas_futuras]
                fila_dif = [o - d for o, d in zip(fila_oferta, fila_demanda)]
                fila_cumpl = [(o / d * 100) if d > 0 else (100.0 if o > 0 else 0.0) for o, d in zip(fila_oferta, fila_demanda)]

                tot_o = sum(fila_oferta)
                tot_d = sum(fila_demanda)
                tot_dif = tot_o - tot_d
                tot_c = (tot_o / tot_d * 100) if tot_d > 0 else 100.0

                # Renderizado HTML Estético de Alta Fidelidad (SAP Fiori Horizon)
                html_bal = []
                html_bal.append('''
                <div style="overflow-x: auto; border: 1px solid #D5DADD; border-radius: 8px; margin-bottom: 12px; background: #FFFFFF; box-shadow: 0 1px 3px rgba(0,0,0,0.05);">
                  <table style="width: 100%; border-collapse: collapse; font-family: '72', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; font-size: 0.84rem;">
                    <thead>
                      <tr style="background: #F1F5F9; border-bottom: 2px solid #CBD5E1;">
                        <th style="padding: 10px 14px; text-align: left; font-weight: 700; color: #0F172A; white-space: nowrap; border-right: 1px solid #E2E8F0;">Concepto</th>
                ''')
                for sem in semanas_futuras:
                    html_bal.append(f'<th style="padding: 10px 12px; text-align: right; font-weight: 700; color: #0F172A; white-space: nowrap; border-right: 1px solid #E2E8F0;">{sem}</th>')
                html_bal.append('<th style="padding: 10px 14px; text-align: right; font-weight: 800; color: #0F172A; background-color: #E2E8F0; white-space: nowrap;">TOTAL</th>')
                html_bal.append('</tr></thead><tbody>')

                # Fila 1: Oferta de Cosecha
                html_bal.append('<tr style="background: #FFFFFF; border-bottom: 1px solid #E2E8F0;">')
                html_bal.append('<td style="padding: 9px 14px; font-weight: 700; color: #131E29; white-space: nowrap; border-right: 1px solid #E2E8F0;">🌾 Oferta de Cosecha (Tallos)</td>')
                for val in fila_oferta:
                    html_bal.append(f'<td style="padding: 9px 12px; text-align: right; color: #059669; font-weight: 600; font-family: Consolas, monospace; border-right: 1px solid #E2E8F0; white-space: nowrap;">{val:,.0f}</td>')
                html_bal.append(f'<td style="padding: 9px 14px; text-align: right; color: #059669; font-weight: 800; background-color: #F8FAFC; font-family: Consolas, monospace; font-size: 0.88rem; white-space: nowrap;">{tot_o:,.0f}</td>')
                html_bal.append('</tr>')

                # Fila 2: Plan de Producción
                html_bal.append('<tr style="background: #F8FAFC; border-bottom: 1px solid #E2E8F0;">')
                html_bal.append('<td style="padding: 9px 14px; font-weight: 700; color: #131E29; white-space: nowrap; border-right: 1px solid #E2E8F0;">🎯 Plan de Producción (Tallos)</td>')
                for val in fila_demanda:
                    html_bal.append(f'<td style="padding: 9px 12px; text-align: right; color: #0057D2; font-weight: 600; font-family: Consolas, monospace; border-right: 1px solid #E2E8F0; white-space: nowrap;">{val:,.0f}</td>')
                html_bal.append(f'<td style="padding: 9px 14px; text-align: right; color: #0057D2; font-weight: 800; background-color: #F1F5F9; font-family: Consolas, monospace; font-size: 0.88rem; white-space: nowrap;">{tot_d:,.0f}</td>')
                html_bal.append('</tr>')

                # Fila 3: Diferencia / Brecha
                html_bal.append('<tr style="background: #FFFFFF; border-bottom: 1px solid #E2E8F0;">')
                html_bal.append('<td style="padding: 9px 14px; font-weight: 700; color: #131E29; white-space: nowrap; border-right: 1px solid #E2E8F0;">⚖️ Diferencia / Brecha (Tallos)</td>')
                for val in fila_dif:
                    if val < 0:
                        c_dif = "#DC2626"
                        bg_c = "background-color: #FEF2F2;"
                    elif val > 0:
                        c_dif = "#059669"
                        bg_c = "background-color: #ECFDF5;"
                    else:
                        c_dif = "#64748B"
                        bg_c = ""
                    html_bal.append(f'<td style="padding: 9px 12px; text-align: right; color: {c_dif}; {bg_c} font-weight: 700; font-family: Consolas, monospace; border-right: 1px solid #E2E8F0; white-space: nowrap;">{val:+,.0f}</td>')
                tot_c_dif = "#DC2626" if tot_dif < 0 else ("#059669" if tot_dif > 0 else "#64748B")
                tot_bg_dif = "#FEF2F2" if tot_dif < 0 else ("#ECFDF5" if tot_dif > 0 else "#F8FAFC")
                html_bal.append(f'<td style="padding: 9px 14px; text-align: right; color: {tot_c_dif}; background-color: {tot_bg_dif}; font-weight: 800; font-family: Consolas, monospace; font-size: 0.88rem; white-space: nowrap;">{tot_dif:+,.0f}</td>')
                html_bal.append('</tr>')

                # Fila 4: % Cumplimiento
                html_bal.append('<tr style="background: #F8FAFC; border-bottom: 1px solid #CBD5E1;">')
                html_bal.append('<td style="padding: 9px 14px; font-weight: 700; color: #131E29; white-space: nowrap; border-right: 1px solid #E2E8F0;">📈 % Cumplimiento</td>')
                for val in fila_cumpl:
                    col_p = "#047857" if val >= 95 else ("#D97706" if val >= 85 else "#DC2626")
                    html_bal.append(f'<td style="padding: 9px 12px; text-align: right; color: {col_p}; font-weight: 700; font-family: Consolas, monospace; border-right: 1px solid #E2E8F0; white-space: nowrap;">{val:.1f}%</td>')
                tot_col_p = "#047857" if tot_c >= 95 else ("#D97706" if tot_c >= 85 else "#DC2626")
                html_bal.append(f'<td style="padding: 9px 14px; text-align: right; color: {tot_col_p}; font-weight: 800; background-color: #F1F5F9; font-family: Consolas, monospace; font-size: 0.88rem; white-space: nowrap;">{tot_c:.1f}%</td>')
                html_bal.append('</tr>')

                html_bal.append('</tbody></table></div>')
                st.markdown("".join(html_bal), unsafe_allow_html=True)

                # Botón de descarga CSV visible de inmediato
                df_export_bal = pd.DataFrame({
                    "Semana": semanas_futuras,
                    "Oferta Biológica (ForeCast)": fila_oferta,
                    "Plan de Producción": fila_demanda,
                    "Diferencia (Tallos)": fila_dif,
                    "% Cumplimiento": fila_cumpl
                })
                csv_bal = df_export_bal.to_csv(index=False).encode('utf-8-sig')
                st.download_button(
                    label="⬇️ Descargar Balance Semanal (CSV)",
                    data=csv_bal,
                    file_name=f"Balance_Semanal_SOP_{vista.replace(' ', '_')}.csv",
                    mime="text/csv",
                    key="dl_balance_semanal_csv"
                )

        # =====================================================================
        # PESTAÑA 2: MATRIZ DE COSECHA Y BRECHAS POR VARIEDAD
        # =====================================================================
        with tab_matriz:
            st.markdown("#### 🌸 Resumen Total por Tipo de Flor")

            df_fc_matrix = df_forecast.copy()
            df_fc_matrix['TOTAL'] = df_fc_matrix[semanas_futuras].sum(axis=1) if semanas_futuras else 0
            df_fc_matrix = df_fc_matrix[df_fc_matrix['TOTAL'] > 0]

            if semanas_futuras:
                resumen_flor = df_fc_matrix.groupby('Flor')[semanas_futuras + ['TOTAL']].sum()
                total_row_flor = pd.DataFrame(resumen_flor.sum()).T
                total_row_flor.index = ['TOTAL GENERAL']
                resumen_flor_display = pd.concat([resumen_flor, total_row_flor])

                # Renderizado HTML Fiori Horizon con encabezados y totales en negrita
                html_flor = []
                html_flor.append('''
                <div style="overflow-x: auto; border: 1px solid #D5DADD; border-radius: 8px; margin-bottom: 12px; background: #FFFFFF; box-shadow: 0 1px 3px rgba(0,0,0,0.05);">
                  <table style="width: 100%; border-collapse: collapse; font-family: '72', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; font-size: 0.84rem;">
                    <thead>
                      <tr style="background: #F1F5F9; border-bottom: 2px solid #CBD5E1;">
                        <th style="padding: 10px 14px; text-align: left; font-weight: 700; color: #0F172A; white-space: nowrap; border-right: 1px solid #E2E8F0;">Tipo de Flor</th>
                ''')
                for sem in semanas_futuras:
                    html_flor.append(f'<th style="padding: 10px 12px; text-align: right; font-weight: 700; color: #0F172A; white-space: nowrap; border-right: 1px solid #E2E8F0;">{sem}</th>')
                html_flor.append('<th style="padding: 10px 14px; text-align: right; font-weight: 800; color: #0F172A; background-color: #E2E8F0; white-space: nowrap;">TOTAL</th>')
                html_flor.append('</tr></thead><tbody>')

                for r_idx, (flor_name, row) in enumerate(resumen_flor_display.iterrows()):
                    is_tot_row = (flor_name == 'TOTAL GENERAL')
                    if is_tot_row:
                        r_bg = "background: #EEF2F6; border-top: 2px solid #CBD5E1; color: #0F172A;"
                        c_name = "font-weight: 800; color: #0F172A;"
                        num_s = "font-weight: 800; color: #0F172A;"
                        tot_s = "background: #E2E8F0; font-weight: 900; color: #0F172A;"
                    else:
                        bg_c = "#F8FAFC" if r_idx % 2 == 1 else "#FFFFFF"
                        r_bg = f"background: {bg_c}; border-bottom: 1px solid #E2E8F0;"
                        c_name = "font-weight: 700; color: #1E293B;"
                        num_s = "font-weight: 500; color: #1E293B;"
                        tot_s = "background: #F8FAFC; font-weight: 800; color: #0F172A;"

                    html_flor.append(f'<tr style="{r_bg}">')
                    html_flor.append(f'<td style="padding: 9px 14px; {c_name} white-space: nowrap; border-right: 1px solid #E2E8F0;">{flor_name}</td>')
                    for sem in semanas_futuras:
                        v = row.get(sem, 0)
                        html_flor.append(f'<td style="padding: 9px 12px; text-align: right; {num_s} font-family: Consolas, monospace; border-right: 1px solid #E2E8F0; white-space: nowrap;">{v:,.0f}</td>')
                    v_tot = row.get('TOTAL', 0)
                    html_flor.append(f'<td style="padding: 9px 14px; text-align: right; {tot_s} font-family: Consolas, monospace; font-size: 0.88rem; white-space: nowrap;">{v_tot:,.0f}</td>')
                    html_flor.append('</tr>')

                html_flor.append('</tbody></table></div>')
                st.markdown("".join(html_flor), unsafe_allow_html=True)

            st.markdown("---")
            st.markdown("#### 🌾 Matriz ForeCast Detallada por Variedad")
            st.caption("Proyección de tallos semana a semana para cada variedad activa.")

            if semanas_futuras:
                cols_num = semanas_futuras + ['TOTAL']
                total_row = pd.DataFrame(df_fc_matrix[cols_num].sum()).T
                for col in ['Sede', 'Flor', 'Color', 'Variedad']:
                    if col in df_fc_matrix.columns:
                        total_row[col] = 'TOTAL GENERAL'

                df_fc_display = pd.concat([df_fc_matrix, total_row], ignore_index=True)
                cols_order = [c for c in ['Flor', 'Color', 'Variedad'] if c in df_fc_display.columns] + cols_num

                from app.ui.styles import render_fiori_table_html
                format_dict = {col: "{:,.0f}" for col in cols_num}
                render_fiori_table_html(
                    df_fc_display[cols_order],
                    cols_order=cols_order,
                    numeric_cols=cols_num,
                    format_dict=format_dict,
                    total_col="TOTAL",
                    total_row_val="TOTAL GENERAL",
                    total_row_col="Variedad",
                    max_height="520px"
                )

                csv_matriz = df_fc_display[cols_order].to_csv(index=False).encode('utf-8-sig')
                st.download_button(
                    label="⬇️ Descargar Matriz ForeCast Completa (CSV)",
                    data=csv_matriz,
                    file_name=f"Matriz_ForeCast_{vista.replace(' ', '_')}.csv",
                    mime="text/csv",
                    key="dl_matriz_fc_csv"
                )

            st.markdown("---")
            st.subheader("🔍 Diagnóstico Detallado de Brechas por Flor, Color y Variedad")
            st.markdown("Auditoría jerárquica (de lo macro a lo micro) para identificar desviaciones y balance de producción por flor, color y variedad.")

            # Filtros combinados: Semana, Flor y Color
            col_g1, col_g2, col_g3 = st.columns([1.5, 1.2, 1.2])
            with col_g1:
                opc_sem_gap = ["Consolidado Horizonte Completo"] + semanas_futuras
                sel_sem_gap = st.selectbox("Semana Operativa:", opc_sem_gap, key="sel_sem_gap")
            
            flores_disp_gap = sorted(list(df_forecast['Flor'].dropna().unique()))
            with col_g2:
                sel_flores = st.multiselect("Filtrar por Flor (Macro):", flores_disp_gap, default=[], placeholder="Todas las flores", key="sel_flores_gap_multi")
            
            if sel_flores:
                df_for_colores = df_forecast[df_forecast['Flor'].isin(sel_flores)]
            else:
                df_for_colores = df_forecast
            colores_disp_gap = sorted(list(df_for_colores['Color'].dropna().unique()))
            
            with col_g3:
                sel_colores = st.multiselect("Filtrar por Color:", colores_disp_gap, default=[], placeholder="Todos los colores", key="sel_colores_gap_multi")

            # Construir tabla de brechas base por SKU
            meta_cols = [c for c in ['Flor', 'Color', 'Variedad'] if c in df_forecast.columns]
            
            if sel_sem_gap == "Consolidado Horizonte Completo":
                sems_evaluar = semanas_futuras
                df_fc_sku = df_forecast.groupby(meta_cols)[sems_evaluar].sum().sum(axis=1).reset_index(name='ForeCast Biológico (Oferta)')
            else:
                sems_evaluar = [sel_sem_gap]
                df_fc_sku = df_forecast.groupby(meta_cols)[sel_sem_gap].sum().reset_index(name='ForeCast Biológico (Oferta)')

            # Plan comercial por SKU
            if not df_plan_app.empty and 'Variedad' in df_plan_app.columns:
                col_cap = 'Tallos a Producir (Capacidad)' if 'Tallos a Producir (Capacidad)' in df_plan_app.columns else 'Suma de Tallos'
                sems_clean_set = set([s.split(' ')[0] for s in sems_evaluar])
                df_plan_filtrado = df_plan_app[df_plan_app['Semana'].isin(sems_clean_set)].copy()
                df_plan_sku = df_plan_filtrado.groupby(['Flor', 'Color', 'Variedad'])[col_cap].sum().reset_index(name='Plan de Producción')
            else:
                df_plan_sku = pd.DataFrame(columns=['Flor', 'Color', 'Variedad', 'Plan de Producción'])

            df_gap_base = pd.merge(df_fc_sku, df_plan_sku, on=['Flor', 'Color', 'Variedad'], how='outer').fillna(0.0)

            # Aplicar filtros seleccionados
            if sel_flores:
                df_gap_base = df_gap_base[df_gap_base['Flor'].isin(sel_flores)]
            if sel_colores:
                df_gap_base = df_gap_base[df_gap_base['Color'].isin(sel_colores)]

            df_gap_base = df_gap_base[(df_gap_base['ForeCast Biológico (Oferta)'] > 0) | (df_gap_base['Plan de Producción'] > 0)].copy()

            # Granularidad adaptativa de lo macro a lo micro
            c_gran1, c_gran2 = st.columns([2.2, 1])
            with c_gran1:
                nivel_gran = st.radio(
                    "Nivel de Granularidad (Macro ➔ Micro):",
                    ["Por Flor (Macro)", "Por Flor y Color (Intermedio)", "Por Variedad / SKU (Micro)"],
                    index=0 if (not sel_flores and not sel_colores) else (1 if not sel_colores else 2),
                    horizontal=True,
                    key="radio_gran_gap"
                )

            if nivel_gran == "Por Flor (Macro)":
                df_gap_sku = df_gap_base.groupby('Flor')[['ForeCast Biológico (Oferta)', 'Plan de Producción']].sum().reset_index()
            elif nivel_gran == "Por Flor y Color (Intermedio)":
                df_gap_sku = df_gap_base.groupby(['Flor', 'Color'])[['ForeCast Biológico (Oferta)', 'Plan de Producción']].sum().reset_index()
            else:
                df_gap_sku = df_gap_base.groupby(['Flor', 'Color', 'Variedad'])[['ForeCast Biológico (Oferta)', 'Plan de Producción']].sum().reset_index()

            df_gap_sku['Brecha / Gap (Tallos)'] = df_gap_sku['ForeCast Biológico (Oferta)'] - df_gap_sku['Plan de Producción']
            df_gap_sku['% Cumplimiento'] = df_gap_sku.apply(
                lambda r: (r['ForeCast Biológico (Oferta)'] / r['Plan de Producción'] * 100) if r['Plan de Producción'] > 0 else (100.0 if r['ForeCast Biológico (Oferta)'] > 0 else 0.0),
                axis=1
            )

            def _diag_sku(r):
                p = r['Plan de Producción']
                fc = r['ForeCast Biológico (Oferta)']
                if p == 0:
                    return '🔵 Solo Oferta'
                if fc == 0:
                    return '🔴 Sin Oferta (Déficit Total)'
                pct = (fc / p) * 100
                if pct < 85:
                    return '🔴 Déficit Crítico'
                elif pct < 95:
                    return '🟡 Déficit Menor'
                elif pct <= 105:
                    return '🟢 Balanceado'
                else:
                    return '🔵 Superávit'

            df_gap_sku['Diagnóstico S&OP'] = df_gap_sku.apply(_diag_sku, axis=1)
            sort_cols = [c for c in ['Brecha / Gap (Tallos)', 'Flor', 'Color', 'Variedad'] if c in df_gap_sku.columns]
            df_gap_sku = df_gap_sku.sort_values(by=sort_cols, ascending=[True] + [True]*(len(sort_cols)-1))

            tot_skus = len(df_gap_sku)
            skus_def = (df_gap_sku['Brecha / Gap (Tallos)'] < -500).sum()
            skus_bal = ((df_gap_sku['Brecha / Gap (Tallos)'] >= -500) & (df_gap_sku['Brecha / Gap (Tallos)'] <= 500)).sum()
            skus_sup = (df_gap_sku['Brecha / Gap (Tallos)'] > 500).sum()

            cd1, cd2, cd3, cd4 = st.columns(4)
            cd1.metric("Segmentos Evaluados", f"{tot_skus:,}", f"{nivel_gran.split(' ')[1]}")
            cd2.metric("En Déficit Crítico", f"{skus_def:,}", f"{(skus_def/tot_skus*100 if tot_skus>0 else 0):.1f}% del mix", delta_color="inverse")
            cd3.metric("Balanceados / En Meta", f"{skus_bal:,}", f"{(skus_bal/tot_skus*100 if tot_skus>0 else 0):.1f}% del mix")
            cd4.metric("En Superávit", f"{skus_sup:,}", f"{(skus_sup/tot_skus*100 if tot_skus>0 else 0):.1f}% del mix")

            st.markdown("")

            from app.ui.styles import render_fiori_table_html
            render_fiori_table_html(
                df_gap_sku,
                total_col=None,
                total_row_val=None,
                highlight_dif=True,
                highlight_pct=True,
                format_dict={
                    'ForeCast Biológico (Oferta)': '{:,.0f}',
                    'Plan de Producción': '{:,.0f}',
                    'Brecha / Gap (Tallos)': '{:+,.0f}',
                    '% Cumplimiento': '{:.1f}%'
                },
                max_height="480px"
            )

            col_dl_gap, _ = st.columns([1, 2])
            with col_dl_gap:
                csv_gap = df_gap_sku.to_csv(index=False).encode('utf-8-sig')
                st.download_button(
                    label="⬇️ Descargar Diagnóstico de Brechas (CSV)",
                    data=csv_gap,
                    file_name=f"Diagnostico_Brechas_{sel_sem_gap.replace(' ', '_')}.csv",
                    mime="text/csv",
                    key="dl_gap_sku_csv"
                )

        # =====================================================================
        # PESTAÑA 3: DILIGENCIAR PLANTILLAS (WEBFLOWERS Y ANUAL)
        # =====================================================================
        with tab_export:
            st.markdown("#### 📤 Diligenciamiento Oficial de Plantillas")
            st.caption("Carga y diligenciamiento oficial de plantillas para Webflowers (PER13) y Proyecciones Anuales (PER52).")

            sub_exp1, sub_exp2 = st.tabs([
                "Exportación Webflowers (13 Semanas - PER13)", 
                "Exportación Anual (52 Semanas - PER52)"
            ])
            
            with sub_exp1:
                st.markdown("##### Exportación Webflowers (13 Semanas - PER13)")
                
                if "ver_uploader_wf_13" not in st.session_state:
                    st.session_state["ver_uploader_wf_13"] = 0
                if "res_wf13_data" not in st.session_state:
                    st.session_state["res_wf13_data"] = None

                col_up1, col_up2 = st.columns([1.5, 1])
                with col_up1:
                    uploaded_templates = st.file_uploader(
                        "📥 Subir Plantillas Webflowers Vacías (Excel)", 
                        type=["xlsx", "xls"], 
                        accept_multiple_files=True, 
                        key=f"uploader_wf_13_{st.session_state['ver_uploader_wf_13']}"
                    )
                with col_up2:
                    st.caption("Carga los archivos base descargados de Webflowers. El sistema conservará la estructura y formatos originales inyectando los valores calculados.")

                if uploaded_templates:
                    if st.button("Procesar y Llenar Plantillas 13 Wk", type="primary", key="btn_procesar_wf13"):
                        with st.spinner("Generando proyecciones e inyectando datos en las plantillas..."):
                            df_plan = None
                            if os.path.exists("Plan_Aprobado.csv"):
                                try:
                                    df_p_raw = pd.read_csv("Plan_Aprobado.csv")
                                    col_t = 'Tallos a Producir (Capacidad)' if 'Tallos a Producir (Capacidad)' in df_p_raw.columns else 'Suma de Tallos'
                                    df_p_raw['Semana'] = df_p_raw['Semana'].apply(lambda v: str(int(float(v))) if pd.notna(v) and str(v).replace('.','',1).isdigit() else str(v).strip())
                                    df_plan = df_p_raw.pivot_table(index='Variedad', columns='Semana', values=col_t, aggfunc='sum', fill_value=0)
                                    df_plan.index = df_plan.index.astype(str).str.strip().str.lower()
                                except Exception:
                                    df_plan = None
                                    
                            from scripts.export_plataforma import procesar_plantillas_plataforma
                            
                            templates_dict = {f.name: f.getvalue() for f in uploaded_templates}
                            resultados = procesar_plantillas_plataforma(templates_dict, df_forecast, df_plan)
                            
                            st.session_state["res_wf13_data"] = resultados
                            st.session_state["ver_uploader_wf_13"] += 1
                            st.rerun()

                if st.session_state.get("res_wf13_data"):
                    resultados = st.session_state["res_wf13_data"]
                    st.success(f"✅ Se procesaron {len(resultados)} plantillas exitosamente.")
                    
                    c_btn_dl, c_btn_rst = st.columns([3, 1])
                    with c_btn_rst:
                        if st.button("🔄 Nueva Plantilla / Limpiar", key="btn_reset_wf13"):
                            st.session_state["res_wf13_data"] = None
                            st.rerun()

                    for filename, filebytes in resultados.items():
                        st.download_button(
                            label=f"⬇️ Descargar {filename} (Diligenciada)",
                            data=filebytes,
                            file_name=filename,
                            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                            type="primary",
                            key=f"dl_13_{filename}"
                        )

            with sub_exp2:
                st.markdown("##### Exportación Anual (52 Semanas - PER52)")
                st.caption("📌 **Cadena Agronómica S&OP:** Recepción en Frío (Semana S-4) ➔ Enclavado en Enraizamiento (Semana S-3, 21 días) ➔ Trasplante a Suelo (Semana S).")
                
                if "ver_uploader_wf_52" not in st.session_state:
                    st.session_state["ver_uploader_wf_52"] = 0
                if "res_wf52_data" not in st.session_state:
                    st.session_state["res_wf52_data"] = None
                if "res_wf52_mrp" not in st.session_state:
                    st.session_state["res_wf52_mrp"] = None

                uploaded_templates_52 = st.file_uploader(
                    "📋 Cargar Plantilla(s) Vacía(s) 52 Semanas (Excel)", 
                    type=["xlsx", "xls"], 
                    accept_multiple_files=True, 
                    key=f"uploader_wf_52_{st.session_state['ver_uploader_wf_52']}"
                )
                
                if uploaded_templates_52:
                    if st.button("Procesar y Llenar Plantilla(s) 52 Semanas", type="primary", key="btn_procesar_wf52"):
                        with st.spinner("Procesando archivos para proyección 52 semanas..."):
                            resultados_52 = {}
                            errores_52 = {}
                            for f in uploaded_templates_52:
                                try:
                                    filled_template_bytes = llenar_plantilla_52_semanas(f.getvalue(), df_forecast)
                                    resultados_52[f.name] = filled_template_bytes
                                except Exception as e:
                                    errores_52[f.name] = str(e)
                            
                            st.session_state["res_wf52_data"] = resultados_52
                            st.session_state["ver_uploader_wf_52"] += 1
                            st.rerun()

                if st.session_state.get("res_wf52_data"):
                    resultados_52 = st.session_state["res_wf52_data"]
                    st.success(f"✅ Se procesaron {len(resultados_52)} plantillas anuales exitosamente.")
                    
                    c_btn_dl52, c_btn_rst52 = st.columns([3, 1])
                    with c_btn_rst52:
                        if st.button("🔄 Nueva Plantilla / Limpiar", key="btn_reset_wf52"):
                            st.session_state["res_wf52_data"] = None
                            st.rerun()

                    for fname, fbytes in resultados_52.items():
                        st.download_button(
                            label=f"⬇️ Descargar {fname} (Diligenciada)",
                            data=fbytes,
                            file_name=fname,
                            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                            type="primary",
                            key=f"dl_52_{fname}"
                        )


elif modulo == "Programación Diaria y Temporadas":
    import math
    from datetime import date, timedelta
    from app.services.forecast_service import isocalendar_to_string
    from app.services.mva_service import generar_forecast_3_tramos
    from app.ui.styles import render_fiori_table_html, estilizar_figura_plotly
    from app.services.enraizamiento_service import (
        HORAS_JORNADA, 
        TOTAL_HORAS_SEMANA_ESTANDAR,
        HORAS_JORNADA_TEMPORADA,
        TOTAL_HORAS_SEMANA_TEMPORADA
    )

    # Catálogo oficial de festivos en Colombia (2026 - 2027)
    FESTIVOS_COLOMBIA = {
        # 2026
        "2026-01-01": "Año Nuevo",
        "2026-01-12": "Reyes Magos",
        "2026-03-23": "Día de San José",
        "2026-04-02": "Jueves Santo",
        "2026-04-03": "Viernes Santo",
        "2026-05-01": "Día del Trabajo",
        "2026-05-18": "Ascensión del Señor",
        "2026-06-08": "Corpus Christi",
        "2026-06-15": "Sagrado Corazón de Jesús",
        "2026-06-29": "San Pedro y San Pablo",
        "2026-07-20": "Día de la Independencia",
        "2026-08-07": "Batalla de Boyacá",
        "2026-08-17": "Asunción de la Virgen",
        "2026-10-12": "Día de la Raza",
        "2026-11-02": "Todos los Santos",
        "2026-11-16": "Independencia de Cartagena",
        "2026-12-08": "Inmaculada Concepción",
        "2026-12-25": "Navidad",
        # 2027
        "2027-01-01": "Año Nuevo",
        "2027-01-11": "Reyes Magos",
        "2027-03-22": "Día de San José",
        "2027-03-25": "Jueves Santo",
        "2027-03-26": "Viernes Santo",
        "2027-05-01": "Día del Trabajo",
        "2027-05-10": "Ascensión del Señor",
        "2027-05-31": "Corpus Christi",
        "2027-06-07": "Sagrado Corazón de Jesús",
        "2027-07-05": "San Pedro y San Pablo",
        "2027-07-20": "Día de la Independencia",
        "2027-08-07": "Batalla de Boyacá",
        "2027-08-16": "Asunción de la Virgen",
        "2027-10-18": "Día de la Raza",
        "2027-11-01": "Todos los Santos",
        "2027-11-15": "Independencia de Cartagena",
        "2027-12-08": "Inmaculada Concepción",
        "2027-12-25": "Navidad"
    }

    DIAS_SEMANA_NOMBRES = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]

    def detectar_festivos_semana(sem_str):
        festivos = []
        try:
            s_clean = str(sem_str).split('.')[0].strip()
            y = int(s_clean[:4])
            w = int(s_clean[4:])
            lunes = date.fromisocalendar(y, w, 1)
            for i in range(7):
                curr = lunes + timedelta(days=i)
                curr_str = curr.strftime("%Y-%m-%d")
                if curr_str in FESTIVOS_COLOMBIA:
                    festivos.append((DIAS_SEMANA_NOMBRES[i], FESTIVOS_COLOMBIA[curr_str], curr_str))
        except Exception:
            pass
        return festivos

    def ajustar_porcentajes_enteros(pct_dict):
        """
        Ajusta una distribución de porcentajes a números enteros de modo que
        la suma sea EXACTAMENTE 100%, utilizando el método del residuo mayor (Hamilton/Hare).
        """
        dias_activos = [d for d, v in pct_dict.items() if v > 0]
        if not dias_activos:
            return {d: 0 for d in pct_dict}
        floors = {d: int(math.floor(pct_dict[d])) for d in dias_activos}
        remainders = {d: pct_dict[d] - floors[d] for d in dias_activos}
        suma_floors = sum(floors.values())
        faltante = 100 - suma_floors
        dias_ordenados = sorted(dias_activos, key=lambda d: remainders[d], reverse=True)
        resultado = {d: 0 for d in pct_dict}
        for d in dias_activos:
            resultado[d] = floors[d]
        for i in range(faltante):
            d = dias_ordenados[i % len(dias_ordenados)]
            resultado[d] += 1
        return resultado

    # 1. Cargar proyección oficial en 3 tramos (52 semanas)
    with st.spinner("Cargando balance oficial de cosecha en 3 tramos (52 semanas)..."):
        df_52 = obtener_forecast_3_tramos_cached(horizonte_semanas=52)

    semanas_cols = sorted([col for col in df_52.columns if str(col).startswith('202')])
    semana_actual = isocalendar_to_string(date.today())
    semanas_disponibles = [s for s in semanas_cols if s >= semana_actual]
    if not semanas_disponibles:
        semanas_disponibles = semanas_cols

    # Cargar temporadas comerciales oficiales
    seasons_file = "config_temporadas.json"
    if os.path.exists(seasons_file):
        try:
            with open(seasons_file, "r", encoding="utf-8") as f:
                saved_seasons = json.load(f)
        except Exception:
            saved_seasons = []
    else:
        saved_seasons = [
            {"Temporada": "Fall", "Semana Inicio": 202632, "Semana Fin": 202646},
            {"Temporada": "Navidad", "Semana Inicio": 202647, "Semana Fin": 202650},
            {"Temporada": "San valentin", "Semana Inicio": 202703, "Semana Fin": 202705},
            {"Temporada": "Madres", "Semana Inicio": 202715, "Semana Fin": 202717},
            {"Temporada": "Summer", "Semana Inicio": 202719, "Semana Fin": 202731}
        ]

    # PESTAÑAS ESTRUCTURALES INMEDIATAMENTE DEBAJO DEL HEADER
    tab1, tab2 = st.tabs([
        "📅 Distribución de Corte Diario", 
        "🏆 Seguimiento y Balance de Temporadas"
    ])

    # =========================================================================
    # PESTAÑA 1: DISTRIBUCIÓN DE CORTE DIARIO
    # =========================================================================
    with tab1:
        # 1. Controles específicos de la semana operativa y festivos perfectamente alineados
        col_sel1, col_sel2 = st.columns([1.4, 2.6], vertical_alignment="bottom")
        with col_sel1:
            def_idx = semanas_disponibles.index(semana_actual) if semana_actual in semanas_disponibles else 0
            semana_target = st.selectbox(
                "📅 Semana Operativa:",
                semanas_disponibles,
                index=def_idx,
                key="sel_semana_corte_diario"
            )

        # Detección inteligente de festivos oficiales colombianos para la semana seleccionada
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

        # 2. Configurar capacidad laboral horaria según temporada y festivos
        es_temporada_domingo = False
        try:
            sem_tgt_int = int(str(semana_target).split('.')[0].strip())
            for s in saved_seasons:
                ini = int(float(s.get("Semana Inicio", 0)))
                fin = int(float(s.get("Semana Fin", 0)))
                if ini <= sem_tgt_int <= fin:
                    if s.get("Domingo Activo", False) or "valentin" in str(s.get("Temporada", "")).lower() or "madres" in str(s.get("Temporada", "")).lower():
                        es_temporada_domingo = True
                        break
        except Exception:
            pass

        horas = HORAS_JORNADA_TEMPORADA.copy() if es_temporada_domingo else HORAS_JORNADA.copy()

        # Anular horas en días festivos / no laborables
        for d_fest in dias_festivos:
            if d_fest in horas:
                horas[d_fest] = 0.0

        total_horas_efectivas = sum(horas.values())

        # Porcentajes base
        pct_base_raw = {dia: (h / total_horas_efectivas) * 100.0 if total_horas_efectivas > 0 else 0.0 for dia, h in horas.items()}
        pct_base_int = ajustar_porcentajes_enteros(pct_base_raw)

        flores_db = sorted(list(set([v.flor for v in db.query(Variedad).all() if v.flor])))
        config_diario = {}
        for flor in flores_db:
            c = pct_base_int.copy()
            c["Total"] = sum(pct_base_int.values())
            config_diario[flor] = c

        df_config = pd.DataFrame(config_diario).T.reset_index().rename(columns={"index": "Flor"})
        dias_cols = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo", "Total"]
        cols_cfg_order = ["Flor"] + dias_cols
        format_config = {d: "{:.0f}%" for d in dias_cols}

        # 3. Desagregación matemática de tallos por variedad
        df_diario = pd.DataFrame()
        tot_vol_sem = 0
        num_vars_act = 0
        ritmo_prom = 0
        dia_pico = "N/A"
        vol_pico = 0
        pct_pico = 0.0
        dias_con_actividad = len([d for d, h in horas.items() if h > 0])
        operarios_req = 0.0

        lbl_jornada = "Temporada Pico (Domingo Activo)" if es_temporada_domingo else "Jornada Estándar"
        if dias_festivos:
            lbl_jornada += f" ({len(dias_festivos)} festivo{'s' if len(dias_festivos) > 1 else ''})"
        bg_jornada = "#FFFBEB" if es_temporada_domingo else ("#F1F5F9" if dias_festivos else "#ECFDF5")
        col_jornada = "#D97706" if es_temporada_domingo else ("#475569" if dias_festivos else "#047857")

        if semana_target in df_52.columns:
            df_week = df_52[['Flor', 'Color', 'Variedad', semana_target]].copy()
            df_week = df_week[df_week[semana_target] > 0].reset_index(drop=True)

            records_diarios = []
            records_pcts = []

            for _, row in df_week.iterrows():
                flor = row['Flor']
                pcts_enteros = config_diario.get(flor, pct_base_int)
                vol_semanal = int(round(row[semana_target]))

                tallos_floors = {d: int(math.floor(vol_semanal * (pcts_enteros[d] / 100.0))) for d in DIAS_SEMANA_NOMBRES}
                remainders = {d: (vol_semanal * (pcts_enteros[d] / 100.0)) - tallos_floors[d] for d in DIAS_SEMANA_NOMBRES}
                faltante = vol_semanal - sum(tallos_floors.values())
                dias_ord = sorted(DIAS_SEMANA_NOMBRES, key=lambda d: remainders[d], reverse=True)
                tallos_diarios = tallos_floors.copy()
                for i in range(faltante):
                    tallos_diarios[dias_ord[i % len(dias_ord)]] += 1

                rec = {
                    "Flor": flor,
                    "Color": row['Color'],
                    "Variedad": row['Variedad'],
                    "Vol. Semanal": vol_semanal
                }
                rec.update(tallos_diarios)
                rec["Total Tallos"] = sum(tallos_diarios.values())
                records_diarios.append(rec)

            if records_diarios:
                df_diario = pd.DataFrame(records_diarios)
                tot_vol_sem = int(df_diario['Vol. Semanal'].sum())
                num_vars_act = len(df_diario)
                sumas_dias = {d: int(df_diario[d].sum()) for d in DIAS_SEMANA_NOMBRES}
                dias_con_corte = [d for d, v in sumas_dias.items() if v > 0]
                dias_con_actividad = len(dias_con_corte)
                ritmo_prom = int(round(tot_vol_sem / dias_con_actividad)) if dias_con_actividad > 0 else 0
                dia_pico = max(sumas_dias, key=sumas_dias.get) if dias_con_corte else "N/A"
                vol_pico = sumas_dias[dia_pico] if dia_pico != "N/A" else 0
                pct_pico = (vol_pico / tot_vol_sem * 100.0) if tot_vol_sem > 0 else 0.0
                rendimiento_std = 250.0  # tallos/hora estándar en poscosecha
                operarios_req = (tot_vol_sem / (total_horas_efectivas * rendimiento_std)) if total_horas_efectivas > 0 else 0.0

        # 4. 4 TARJETAS EJECUTIVAS DE CORTE DIARIO (HOMOGÉNEAS 122PX)
        c_k1, c_k2, c_k3, c_k4 = st.columns(4)
        with c_k1:
            with st.container(border=True):
                st.markdown(f"""
                <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                    <div style="display: flex; justify-content: space-between; align-items: center;">
                        <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🌾 Volumen Semanal</span>
                        <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 5px; border-radius: 4px; background: #ECFDF5; color: #047857;">Semana {semana_target}</span>
                    </div>
                    <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                        {tot_vol_sem:,.0f} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">tallos</small>
                    </div>
                    <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                        <div style="width: 100%; height: 100%; background-color: #059669; border-radius: 3px;"></div>
                    </div>
                    <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                        <b>{num_vars_act}</b> variedades con cosecha activa
                    </div>
                </div>
                """, unsafe_allow_html=True)

        with c_k2:
            with st.container(border=True):
                st.markdown(f"""
                <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                    <div style="display: flex; justify-content: space-between; align-items: center;">
                        <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">✂️ Ritmo Promedio Diario</span>
                        <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 5px; border-radius: 4px; background: #E8F4FD; color: #0057D2;">{dias_con_actividad} días de corte</span>
                    </div>
                    <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                        ~{ritmo_prom:,.0f} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">tallos/día</small>
                    </div>
                    <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                        <div style="width: 100%; height: 100%; background-color: #0057D2; border-radius: 3px;"></div>
                    </div>
                    <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                        Exigencia media para personal de campo
                    </div>
                </div>
                """, unsafe_allow_html=True)

        with c_k3:
            with st.container(border=True):
                st.markdown(f"""
                <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                    <div style="display: flex; justify-content: space-between; align-items: center;">
                        <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">⚡ Día Pico de Cosecha</span>
                        <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 5px; border-radius: 4px; background: #FEF3C7; color: #B45309;">{pct_pico:.1f}% semanal</span>
                    </div>
                    <div style="font-size: 1.45rem; font-weight: 700; color: #B45309; line-height: 1.2;">
                        {dia_pico} <small style="font-size: 0.74rem; font-weight: 500; color: #64748B;">({vol_pico:,.0f} tll)</small>
                    </div>
                    <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                        <div style="width: {pct_pico:.0f}%; height: 100%; background-color: #D97706; border-radius: 3px;"></div>
                    </div>
                    <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                        Máxima concentración de labor y poscosecha
                    </div>
                </div>
                """, unsafe_allow_html=True)

        with c_k4:
            with st.container(border=True):
                st.markdown(f"""
                <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                    <div style="display: flex; justify-content: space-between; align-items: center;">
                        <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">⏱️ Capacidad y Jornada</span>
                        <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 5px; border-radius: 4px; background: {bg_jornada}; color: {col_jornada};">{lbl_jornada}</span>
                    </div>
                    <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                        {total_horas_efectivas:.1f} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">horas efectivas</small>
                    </div>
                    <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                        <div style="width: 100%; height: 100%; background-color: {col_jornada}; border-radius: 3px;"></div>
                    </div>
                    <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                        Req. estimado: ~<b>{operarios_req:.1f}</b> operarios poscosecha
                    </div>
                </div>
                """, unsafe_allow_html=True)

        st.markdown("")

        # 5. TABLA 1: DISTRIBUCIÓN PORCENTUAL DE CORTE DIARIO (PRIMERO)
        st.markdown("#### 📊 Distribución Porcentual del Corte Diario")
        st.caption("Distribución porcentual por tipo de flor basada en la capacidad horaria reglamentaria efectiva y días hábiles.")

        col_cfg1, col_cfg2 = st.columns([2.2, 1.2])
        with col_cfg1:
            render_fiori_table_html(
                df_config[cols_cfg_order],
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
                    • <b>Jornada Estándar:</b> {TOTAL_HORAS_SEMANA_ESTANDAR:.1f}h efectivas/sem (L-J 7.5h, V 7.0h con deducción de 30 min almuerzo; Sábado 5.0h).<br/>
                    • <b>Temporadas Pico (SV / Madres):</b> {TOTAL_HORAS_SEMANA_TEMPORADA:.1f}h efectivas (+5.0h Domingo activo).<br/>
                    • <b>Festivos Aplicados:</b> {len(dias_festivos)} día(s) no laborable(s) con 0 horas.
                </div>
            </div>
            """, unsafe_allow_html=True)

        st.markdown("---")

        # 6. TABLA 2: MATRIZ DE TALLOS DIARIOS POR VARIEDAD (DEBAJO DE LA PORCENTUAL)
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

        # Cargar Plan Aprobado
        df_plan_app_s = pd.DataFrame()
        plan_path = "Plan_Aprobado.csv"
        if os.path.exists(plan_path):
            try:
                df_plan_app_s = pd.read_csv(plan_path)
            except Exception:
                df_plan_app_s = pd.DataFrame()

        # Construir series semanales de demanda y oferta
        cols_hz = [col for col in df_52.columns if str(col).startswith('202')]
        df_proj_tot = df_52[cols_hz].sum()

        plan_series_s = pd.Series(0.0, index=cols_hz)
        if not df_plan_app_s.empty and 'Semana' in df_plan_app_s.columns:
            col_cap_s = 'Tallos a Producir (Capacidad)' if 'Tallos a Producir (Capacidad)' in df_plan_app_s.columns else 'Suma de Tallos'
            if col_cap_s in df_plan_app_s.columns:
                df_plan_app_s['Sem_Clean'] = df_plan_app_s['Semana'].astype(str).str.split('.').str[0].str.strip()
                grp_plan = df_plan_app_s.groupby('Sem_Clean')[col_cap_s].sum()
                for c in cols_hz:
                    c_clean = str(c).split('.')[0].strip()
                    if c_clean in grp_plan.index:
                        plan_series_s[c] = grp_plan[c_clean]

        # Consolidar por temporada
        season_records = []
        semanas_cubiertas = set()

        for s in saved_seasons:
            s_name = s.get("Temporada", "Sin nombre")
            s_ini = int(float(s.get("Semana Inicio", 0)))
            s_fin = int(float(s.get("Semana Fin", 0)))

            sems_in_s = [
                c for c in cols_hz 
                if s_ini <= int(float(str(c).split('.')[0].strip())) <= s_fin
            ]
            semanas_cubiertas.update(sems_in_s)

            demanda_t = float(plan_series_s[sems_in_s].sum()) if sems_in_s else 0.0
            oferta_t = float(df_proj_tot[sems_in_s].sum()) if sems_in_s else 0.0
            dif_t = oferta_t - demanda_t
            pct_t = (oferta_t / demanda_t * 100.0) if demanda_t > 0 else (100.0 if oferta_t > 0 else 0.0)

            season_records.append({
                "Temporada": s_name,
                "Semanas": f"{s_ini} - {s_fin}" if s_ini > 0 else "N/A",
                "Num Sem": len(sems_in_s),
                "Plan de Producción": demanda_t,
                "Oferta Biológica": oferta_t,
                "Diferencia": dif_t,
                "Cobertura %": pct_t
            })

        # Temporada Every Day (resto del año)
        sems_resto = [c for c in cols_hz if c not in semanas_cubiertas]
        if sems_resto:
            demanda_r = float(plan_series_s[sems_resto].sum())
            oferta_r = float(df_proj_tot[sems_resto].sum())
            dif_r = oferta_r - demanda_r
            pct_r = (oferta_r / demanda_r * 100.0) if demanda_r > 0 else (100.0 if oferta_r > 0 else 0.0)
            season_records.append({
                "Temporada": "Every Day (Resto del año)",
                "Semanas": f"{len(sems_resto)} semanas",
                "Num Sem": len(sems_resto),
                "Plan de Producción": demanda_r,
                "Oferta Biológica": oferta_r,
                "Diferencia": dif_r,
                "Cobertura %": pct_r
            })

        if season_records:
            df_res_seasons = pd.DataFrame(season_records)

            tot_plan_all = float(df_res_seasons["Plan de Producción"].sum())
            tot_proj_all = float(df_res_seasons["Oferta Biológica"].sum())
            tot_dif_all = tot_proj_all - tot_plan_all
            tot_cob_all = (tot_proj_all / tot_plan_all * 100.0) if tot_plan_all > 0 else 100.0

            df_criticas = df_res_seasons[df_res_seasons["Temporada"] != "Every Day (Resto del año)"]
            if not df_criticas.empty:
                min_row = df_criticas.sort_values(by="Diferencia").iloc[0]
                temp_critica = min_row["Temporada"]
                dif_critica = min_row["Diferencia"]
                pct_critica = min_row["Cobertura %"]
            else:
                temp_critica = "Ninguna"
                dif_critica = 0.0
                pct_critica = 100.0

            # 4 TARJETAS EJECUTIVAS DE TEMPORADAS (HOMOGÉNEAS 122PX)
            col_st1, col_st2, col_st3, col_st4 = st.columns(4)

            with col_st1:
                with st.container(border=True):
                    st.markdown(f"""
                    <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                        <div style="display: flex; justify-content: space-between; align-items: center;">
                            <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🎯 Demanda Planificada</span>
                            <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 5px; border-radius: 4px; background: #E8F4FD; color: #0057D2;">52 Semanas</span>
                        </div>
                        <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                            {tot_plan_all:,.0f} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">tallos</small>
                        </div>
                        <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                            <div style="width: 100%; height: 100%; background-color: #0057D2; border-radius: 3px;"></div>
                        </div>
                        <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                            Plan de Producción acordado
                        </div>
                    </div>
                    """, unsafe_allow_html=True)

            with col_st2:
                with st.container(border=True):
                    st.markdown(f"""
                    <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                        <div style="display: flex; justify-content: space-between; align-items: center;">
                            <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🌾 Oferta Biológica</span>
                            <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 5px; border-radius: 4px; background: #ECFDF5; color: #047857;">3 Tramos</span>
                        </div>
                        <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                            {tot_proj_all:,.0f} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">tallos</small>
                        </div>
                        <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                            <div style="width: 100%; height: 100%; background-color: #059669; border-radius: 3px;"></div>
                        </div>
                        <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                            Cosecha viva + enraizamiento
                        </div>
                    </div>
                    """, unsafe_allow_html=True)

            with col_st3:
                with st.container(border=True):
                    bg_scov = "#ECFDF5" if tot_cob_all >= 95 else ("#FFFBEB" if tot_cob_all >= 85 else "#FEF2F2")
                    col_scov = "#047857" if tot_cob_all >= 95 else ("#D97706" if tot_cob_all >= 85 else "#DC2626")
                    lbl_scov = "En Meta" if tot_cob_all >= 95 else ("Atención" if tot_cob_all >= 85 else "Déficit")
                    st.markdown(f"""
                    <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                        <div style="display: flex; justify-content: space-between; align-items: center;">
                            <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">📈 Cobertura Global</span>
                            <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 5px; border-radius: 4px; background: {bg_scov}; color: {col_scov};">{lbl_scov}</span>
                        </div>
                        <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                            {tot_cob_all:.1f}% <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">cobertura</small>
                        </div>
                        <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                            <div style="width: {min(100.0, tot_cob_all):.1f}%; height: 100%; background-color: {col_scov}; border-radius: 3px;"></div>
                        </div>
                        <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                            Diferencia neta: <b>{tot_dif_all:+,.0f}</b> tallos
                        </div>
                    </div>
                    """, unsafe_allow_html=True)

            with col_st4:
                with st.container(border=True):
                    bg_crit = "#FEF2F2" if dif_critica < 0 else "#ECFDF5"
                    col_crit = "#DC2626" if dif_critica < 0 else "#047857"
                    lbl_crit = "Mayor Déficit" if dif_critica < 0 else "Equilibrada"
                    st.markdown(f"""
                    <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                        <div style="display: flex; justify-content: space-between; align-items: center;">
                            <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">⚡ Temporada Neurálgica</span>
                            <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 5px; border-radius: 4px; background: {bg_crit}; color: {col_crit};">{lbl_crit}</span>
                        </div>
                        <div style="font-size: 1.25rem; font-weight: 700; color: {col_crit}; line-height: 1.2;">
                            {temp_critica}
                        </div>
                        <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                            <div style="width: {min(100.0, pct_critica):.1f}%; height: 100%; background-color: {col_crit}; border-radius: 3px;"></div>
                        </div>
                        <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                            Brecha: <b>{dif_critica:+,.0f}</b> tll ({pct_critica:.1f}%)
                        </div>
                    </div>
                    """, unsafe_allow_html=True)

            st.markdown("")

            # TABLA COMPARATIVA CON FORMATO FIORI HORIZON Y GRÁFICO
            col_t_tab, col_t_chart = st.columns([1.6, 1.4])

            with col_t_tab:
                cols_season_num = ["Plan de Producción", "Oferta Biológica", "Diferencia", "Cobertura %"]
                tot_s_row = {
                    "Temporada": "TOTAL HORIZONTE",
                    "Semanas": f"{len(cols_hz)} sems",
                    "Num Sem": len(cols_hz),
                    "Plan de Producción": tot_plan_all,
                    "Oferta Biológica": tot_proj_all,
                    "Diferencia": tot_dif_all,
                    "Cobertura %": tot_cob_all
                }
                df_res_seasons_display = pd.concat([df_res_seasons, pd.DataFrame([tot_s_row])], ignore_index=True)
                cols_season_order = ["Temporada", "Semanas", "Plan de Producción", "Oferta Biológica", "Diferencia", "Cobertura %"]

                render_fiori_table_html(
                    df_res_seasons_display[cols_season_order],
                    cols_order=cols_season_order,
                    numeric_cols=cols_season_num,
                    format_dict={
                        "Plan de Producción": "{:,.0f}",
                        "Oferta Biológica": "{:,.0f}",
                        "Diferencia": "{:+,.0f}",
                        "Cobertura %": "{:.1f}%"
                    },
                    total_col="Diferencia",
                    highlight_dif=True,
                    highlight_pct=True,
                    max_height="400px"
                )

            with col_t_chart:
                fig_seasons = go.Figure()
                fig_seasons.add_trace(go.Bar(
                    x=df_res_seasons["Temporada"],
                    y=df_res_seasons["Plan de Producción"],
                    name="🎯 Plan de Producción",
                    marker_color="#0057D2"
                ))
                fig_seasons.add_trace(go.Bar(
                    x=df_res_seasons["Temporada"],
                    y=df_res_seasons["Oferta Biológica"],
                    name="🌾 Oferta Biológica",
                    marker_color="#059669"
                ))
                fig_seasons.update_layout(
                    barmode="group",
                    title="Balance S&OP por Temporada Comercial",
                    hovermode="x unified",
                    height=390,
                    margin=dict(l=10, r=10, t=40, b=10),
                    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1)
                )
                fig_seasons = estilizar_figura_plotly(fig_seasons)
                st.plotly_chart(fig_seasons, width='stretch')

            st.caption(
                f"ℹ️ **Horizonte de Evaluación:** Balance calculado sobre las **52 semanas operativas vigentes** (de S{cols_hz[0]} a S{cols_hz[-1]}: {tot_plan_all:,.0f} tallos Plan de Producción vs {tot_proj_all:,.0f} tallos Oferta Biológica, cobertura {tot_cob_all:.1f}%)."
            )
        else:
            st.info("No se dispone de datos de temporadas configuradas.")

        st.markdown("")
        st.markdown("#### ⚙️ Parámetros y Calendario de Temporadas de la Finca")
        st.caption(
            "Ventanas operativas oficiales que delimitan cada temporada comercial en la finca. "
            "Define las semanas de inicio, fin y si aplica régimen especial dominical."
        )

        # Preparar datos de parámetros con formato oficial Fiori
        df_params_list = []
        for s in saved_seasons:
            s_name = s.get("Temporada", "Sin nombre")
            s_ini = int(float(s.get("Semana Inicio", 0)))
            s_fin = int(float(s.get("Semana Fin", 0)))
            dom = bool(s.get("Domingo Activo", False)) or ("valentin" in str(s_name).lower() or "madres" in str(s_name).lower())
            
            # Duración en semanas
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

        # TABLA DE PARÁMETROS CON EL ESTILO ESTÁNDAR FIORI HORIZON DE TODA LA PLATAFORMA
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

        # Sección para ajustar o editar temporadas si el usuario lo requiere
        col_tog, col_rst = st.columns([2.5, 1.5], vertical_alignment="bottom")
        with col_tog:
            habilitar_edicion = st.toggle("✏️ Habilitar Ajuste Manual de Parámetros de Temporada", value=False, key="tog_edit_seasons")
        with col_rst:
            if st.button("🔄 Restaurar Temporadas Estándar", key="btn_reset_seasons"):
                default_seasons = [
                    {"Temporada": "Fall", "Semana Inicio": 202632, "Semana Fin": 202646, "Domingo Activo": False},
                    {"Temporada": "Navidad", "Semana Inicio": 202647, "Semana Fin": 202650, "Domingo Activo": False},
                    {"Temporada": "San valentin", "Semana Inicio": 202703, "Semana Fin": 202705, "Domingo Activo": True},
                    {"Temporada": "Madres", "Semana Inicio": 202715, "Semana Fin": 202717, "Domingo Activo": True},
                    {"Temporada": "Summer", "Semana Inicio": 202719, "Semana Fin": 202731, "Domingo Activo": False}
                ]
                with open(seasons_file, "w", encoding="utf-8") as f:
                    json.dump(default_seasons, f, indent=4)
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
                key="editor_temporadas_finca"
            )

            if st.button("💾 Guardar y Aplicar Calendario de Temporadas", key="btn_save_seasons", type="primary"):
                try:
                    records_to_save = []
                    for _, r in df_seasons_edited.iterrows():
                        if pd.notna(r["Temporada"]) and str(r["Temporada"]).strip():
                            records_to_save.append({
                                "Temporada": str(r["Temporada"]).strip(),
                                "Semana Inicio": int(r["Semana Inicio"]),
                                "Semana Fin": int(r["Semana Fin"]),
                                "Domingo Activo": bool(r.get("Domingo Activo", False))
                            })
                    with open(seasons_file, "w", encoding="utf-8") as f:
                        json.dump(records_to_save, f, indent=4)
                    st.success("✅ Calendario de temporadas guardado exitosamente.")
                    st.rerun()
                except Exception as e:
                    st.error(f"Error al guardar temporadas: {e}")


elif modulo == "Plan de Producción (MVA)":
    tab_plan, tab_actas = st.tabs(["📋 Planificación y Contrapropuesta", "📄 Gestión de Distribución MVA"])

    with tab_actas:
        render_actas_module(db)

    with tab_plan:
        from app.services.produccion_service import obtener_resumen_plan_vigente, sincronizar_plan_maestro_y_detallado
        from app.ui.styles import render_fiori_table_html
        resumen_vigente = obtener_resumen_plan_vigente(db=db)

        # 1. Visor Permanente del Plan Maestro Aprobado Vigente
        if resumen_vigente.get("activo"):
            st.markdown("#### 📋 Plan Maestro de Producción Vigente")
            st.caption(
                f"Plan oficial consolidado y guardado en la plataforma. "
                f"Última actualización: **{resumen_vigente['fecha_actualizacion']}** | "
                f"Horizonte: **{resumen_vigente['num_semanas']} semanas** ({resumen_vigente['semana_min']} a {resumen_vigente['semana_max']})."
            )

            total_pedidos = resumen_vigente['total_pedidos']
            total_capacidad = resumen_vigente['total_capacidad']
            variacion = resumen_vigente['variacion']
            cumpl_plan = (total_capacidad / total_pedidos * 100.0) if total_pedidos > 0 else 100.0

            # 4 TARJETAS EJECUTIVAS HOMOGÉNEAS (122PX)
            c_p1, c_p2, c_p3, c_p4 = st.columns(4)

            with c_p1:
                with st.container(border=True):
                    st.markdown(f"""
                    <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                        <div style="display: flex; justify-content: space-between; align-items: center;">
                            <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">📅 Semanas en Plan</span>
                            <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 5px; border-radius: 4px; background: #E8F4FD; color: #0057D2;">Oficial</span>
                        </div>
                        <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                            {resumen_vigente['num_semanas']} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">semanas</small>
                        </div>
                        <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                            <div style="width: 100%; height: 100%; background-color: #0057D2; border-radius: 3px;"></div>
                        </div>
                        <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                            Rango: <b>{resumen_vigente['semana_min']}</b> a <b>{resumen_vigente['semana_max']}</b>
                        </div>
                    </div>
                    """, unsafe_allow_html=True)

            with c_p2:
                with st.container(border=True):
                    st.markdown(f"""
                    <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                        <div style="display: flex; justify-content: space-between; align-items: center;">
                            <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🎯 Demanda Pedidos</span>
                            <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 5px; border-radius: 4px; background: #F1F5F9; color: #475569;">Solicitado</span>
                        </div>
                        <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                            {total_pedidos:,.0f} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">tallos</small>
                        </div>
                        <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                            <div style="width: 100%; height: 100%; background-color: #64748B; border-radius: 3px;"></div>
                        </div>
                        <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                            Requerimiento comercial de clientes
                        </div>
                    </div>
                    """, unsafe_allow_html=True)

            with c_p3:
                with st.container(border=True):
                    st.markdown(f"""
                    <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                        <div style="display: flex; justify-content: space-between; align-items: center;">
                            <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🚜 Capacidad Aprobada</span>
                            <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 5px; border-radius: 4px; background: #ECFDF5; color: #047857;">Finca Viable</span>
                        </div>
                        <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                            {total_capacidad:,.0f} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">tallos</small>
                        </div>
                        <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                            <div style="width: 100%; height: 100%; background-color: #059669; border-radius: 3px;"></div>
                        </div>
                        <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                            San Valentín: <b>{resumen_vigente['sv_capacidad']:,.0f}</b> tallos
                        </div>
                    </div>
                    """, unsafe_allow_html=True)

            with c_p4:
                bg_var = "#ECFDF5" if variacion >= 0 else "#FEF2F2"
                col_var = "#047857" if variacion >= 0 else "#DC2626"
                lbl_var = "Superávit (+)" if variacion >= 0 else "Déficit (-)"
                with st.container(border=True):
                    st.markdown(f"""
                    <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                        <div style="display: flex; justify-content: space-between; align-items: center;">
                            <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">⚖️ Variación vs Pedido</span>
                            <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 5px; border-radius: 4px; background: {bg_var}; color: {col_var};">{lbl_var}</span>
                        </div>
                        <div style="font-size: 1.45rem; font-weight: 700; color: {col_var}; line-height: 1.2;">
                            {variacion:+,.0f} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">tallos</small>
                        </div>
                        <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                            <div style="width: {min(100.0, cumpl_plan):.1f}%; height: 100%; background-color: {col_var}; border-radius: 3px;"></div>
                        </div>
                        <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                            Alineación comercial: <b>{cumpl_plan:.1f}%</b>
                        </div>
                    </div>
                    """, unsafe_allow_html=True)

            st.markdown("")

            with st.expander("🔍 Explorar Plan Maestro Vigente por Semana y Variedad", expanded=False):
                df_vig_disp = resumen_vigente['df_plan'].copy()
                sems_disp = ["Todas las Semanas"] + resumen_vigente['semanas']

                col_f1, col_f2 = st.columns([1.5, 2.5], vertical_alignment="bottom")
                with col_f1:
                    sem_filter = st.selectbox("📅 Semana de Cosecha:", sems_disp, index=0)
                with col_f2:
                    flores_disp = ["Todas las Flores"] + sorted(df_vig_disp['Flor'].dropna().unique().tolist()) if 'Flor' in df_vig_disp.columns else []
                    flor_filter = st.selectbox("🌸 Tipo de Flor:", flores_disp, index=0)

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
                    # Fila de totales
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
                        max_height="400px"
                    )
                else:
                    st.info("No se encontraron registros para los filtros seleccionados.")

                st.markdown("")
                col_dla, col_dlb = st.columns(2)
                with col_dla:
                    with open("Plan_Aprobado.csv", "rb") as f_a:
                        st.download_button(
                            "📥 Descargar Plan_Aprobado.csv (Maestro)", 
                            f_a.read(), 
                            file_name="Plan_Aprobado.csv", 
                            mime="text/csv", 
                            width="stretch"
                        )
                with col_dlb:
                    if os.path.exists("Plan_Aprobado_Detallado.csv"):
                        with open("Plan_Aprobado_Detallado.csv", "rb") as f_b:
                            st.download_button(
                                "📥 Descargar Plan_Aprobado_Detallado.csv (Siembra / Enraizamiento)", 
                                f_b.read(), 
                                file_name="Plan_Aprobado_Detallado.csv", 
                                mime="text/csv", 
                                width="stretch"
                            )

            st.markdown("")
            with st.container(border=True):
                col_red1, col_red2 = st.columns([2.5, 1.5], vertical_alignment="center")
                with col_red1:
                    st.markdown("##### 🔄 Redistribución Directa con Matriz MVA Vigente")
                    st.caption("Protege intacta la ventana de 24 semanas del **Pedido en Piedra** (mantiene el MVA anterior) y redistribuye la nueva mezcla varietal únicamente a los **Pedidos en Firme futuros** (>= 24 semanas) sin requerir un nuevo archivo de demanda.")
                with col_red2:
                    if st.button("⚡ Redistribuir Plan y Pedidos Ahora", type="secondary", width="stretch", key="btn_redistribuir_mva_directo"):
                        with st.spinner("Redistribuyendo Plan Aprobado y sincronizando pedidos futuros con MVA vigente..."):
                            from app.services.produccion_service import redistribuir_plan_produccion_con_mva
                            res_red_mva = redistribuir_plan_produccion_con_mva(db)
                            for k in ['df_pedido_firme_raw', 'df_pedido_firme_audit', 'df_extemporaneo_raw', 'df_cancelacion_raw']:
                                st.session_state.pop(k, None)
                            if res_red_mva.get("status") == "success":
                                n_s = res_red_mva.get("num_semanas", 0)
                                s_min = res_red_mva.get("semana_min", "")
                                s_max = res_red_mva.get("semana_max", "")
                                st.session_state["flash_plan_save_success"] = f"✅ Plan Aprobado redistribuido exitosamente ({n_s} semanas: {s_min} a {s_max}). Los pedidos futuros quedaron sincronizados con la nueva distribución."
                                st.rerun()
                            else:
                                st.error(f"Error redistribuyendo plan: {res_red_mva.get('message', 'Desconocido')}")

            st.divider()
        else:
            st.info("💡 Aún no hay un Plan Maestro de Producción consolidado. Sube el primer archivo de plan a continuación.")

        # 2. Sección de Cargue y Actualización de Planes
        st.markdown("#### 📤 Cargar o Consolidar Nuevo Archivo de Plan Semanal")
        st.caption(
            "Sube el archivo de plan semanal (Ej: `CH-ValentinesDay-Easter...xlsx`). "
            "El sistema aplica la distribución MVA, la regla de 2,000 tallos mínimos, el cálculo de camas completas según rendimiento, "
            "y calcula automáticamente hacia atrás las fechas exactas de siembra y enraizamiento."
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

        if plan_file is not None:
            # Si cambiamos de archivo, limpiamos el estado
            if "plan_file_name" in st.session_state and st.session_state["plan_file_name"] != plan_file.name:
                if "df_contra" in st.session_state: del st.session_state["df_contra"]
                if "df_prod" in st.session_state: del st.session_state["df_prod"]
                if "df_backwards" in st.session_state: del st.session_state["df_backwards"]

            if "df_contra" not in st.session_state:
                if st.button("Procesar Plan", type="primary"):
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
                st.markdown("#### 📋 Contrapropuesta (Ajuste a Capacidad y Aprovechamiento)")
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
                    if st.button("💾 Guardar Contrapropuesta como Plan Aprobado", type="primary", width="stretch"):
                        with st.spinner("Consolidando y sincronizando plan maestro y detallado..."):
                            try:
                                obtener_forecast_3_tramos_cached.clear()
                                res_sync = sincronizar_plan_maestro_y_detallado(
                                    df_produccion, 
                                    df_backwards=df_backwards, 
                                    db=db
                                )
                                num_nuevas = len(res_sync['nuevas_semanas'])
                                s_min = min(res_sync['nuevas_semanas']) if num_nuevas > 0 else "-"
                                s_max = max(res_sync['nuevas_semanas']) if num_nuevas > 0 else "-"
                                st.success(f"✅ ¡Plan consolidado y guardado permanentemente! Se actualizaron {num_nuevas} semanas ({s_min} a {s_max}).")
                                st.info("🔄 Sincronización completa: 'Plan_Aprobado.csv' y 'Plan_Aprobado_Detallado.csv' quedaron 100% alineados. Los módulos de ForeCast, Pedido y Enraizamiento se actualizaron automáticamente.")

                                # Limpiar estado temporal y refrescar
                                if "df_contra" in st.session_state: del st.session_state["df_contra"]
                                if "df_prod" in st.session_state: del st.session_state["df_prod"]
                                if "df_backwards" in st.session_state: del st.session_state["df_backwards"]

                                st.session_state["ver_uploader_plan"] = st.session_state.get("ver_uploader_plan", 0) + 1
                                st.session_state["flash_plan_save_success"] = f"✅ ¡Plan consolidado y guardado permanentemente! Se actualizaron {num_nuevas} semanas ({s_min} a {s_max})."
                                st.toast("✅ Plan Maestro consolidado y guardado permanentemente.")
                                st.rerun()
                            except Exception as e:
                                st.error(f"Error al sincronizar el plan maestro: {e}")

                import io
                # Generar Excel para Contrapropuesta
                output_contra = io.BytesIO()
                with pd.ExcelWriter(output_contra, engine='xlsxwriter') as writer:
                    df_contrapropuesta.to_excel(writer, index=False, sheet_name='Contrapropuesta')
                output_contra.seek(0)

                with col_dl1:
                    st.download_button(
                        label="📥 Descargar Contrapropuesta",
                        data=output_contra.getvalue(),
                        file_name=f"Contrapropuesta_{date.today()}.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        width="stretch"
                    )

                # Generar Excel para Descargar Plan Detallado
                output_plan = io.BytesIO()
                with pd.ExcelWriter(output_plan, engine='xlsxwriter') as writer:
                    df_produccion.to_excel(writer, index=False, sheet_name='Plan_Detallado')
                output_plan.seek(0)

                with col_dl2:
                    st.download_button(
                        label="📥 Descargar Plan Detallado",
                        data=output_plan.getvalue(),
                        file_name=f"Plan_Detallado_MVA_{date.today()}.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        width="stretch"
                    )


elif modulo == "Ocupación de Área y Capacidad":
    render_ocupacion_module(db)

elif modulo == "Pedido Material Vegetal":
    from app.ui.pedido_ui import render_pedido_module
    render_pedido_module(db)

elif modulo == "Plan de Enraizamiento":
    from app.ui.enraizamiento_ui import render_enraizamiento_module
    render_enraizamiento_module(db)

elif modulo == "Plan de Siembra":
    from app.ui.siembra_ui import render_siembra_module
    render_siembra_module(db)

# Asegurar cierre limpio de sesión al finalizar cada ciclo de render
try:
    db.close()
except Exception:
    pass
