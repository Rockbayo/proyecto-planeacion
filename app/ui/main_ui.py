import sys
import os
import json
from datetime import date
import streamlit as st
import pandas as pd
import plotly.graph_objects as go

# Añadir el directorio raíz al path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

from app.core.database import SessionLocal, engine
from app.models.models import Variedad
from app.services.forecast_service import isocalendar_to_string
from app.services.alertas_service import obtener_alertas_sop
from app.ui.styles import (
    aplicar_tema_invernadero_industrial,
    estilizar_figura_plotly,
)


st.set_page_config(
    page_title="INGOR Planning | S&OP Platform",
    layout="wide",
    page_icon=":material/analytics:",
    initial_sidebar_state="expanded"
)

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

# Control de Autenticación y Cierre de Sesión (Triada CIA: Confidencialidad e Integridad)
from app.core.auth import (
    is_authenticated,
    render_login_screen,
    has_permission,
    get_current_user
)

if not is_authenticated():
    # Ocultar completamente barra lateral y botón de control en la pantalla de autenticación
    st.markdown(
        """
        <style>
        /* Ocultar barra lateral y botón de control mientras no haya sesión activa */
        [data-testid="stSidebar"],
        section[data-testid="stSidebar"],
        [data-testid="collapsedControl"],
        [data-testid="stSidebarCollapsedControl"],
        button[data-testid="stSidebarCollapseButton"],
        header[data-testid="stHeader"] [data-testid="collapsedControl"],
        header[data-testid="stHeader"] [data-testid="stSidebarCollapsedControl"],
        header[data-testid="stHeader"] button,
        div[data-testid="stSidebarUserContent"] {
            display: none !important;
            visibility: hidden !important;
            width: 0 !important;
            height: 0 !important;
            opacity: 0 !important;
            pointer-events: none !important;
        }

        /* Pantalla completa para login sin desfase lateral */
        [data-testid="stAppViewContainer"],
        [data-testid="stAppViewContainer"]:has(section[data-testid="stSidebar"]) {
            margin-left: 0 !important;
            padding-left: 0 !important;
        }

        div[data-testid="stMain"] {
            margin-left: 0 !important;
            width: 100% !important;
            max-width: 100% !important;
        }

        .main .block-container {
            max-width: 100% !important;
            padding-top: 2rem !important;
            padding-bottom: 2rem !important;
            padding-left: 1rem !important;
            padding-right: 1rem !important;
        }
        </style>
        """,
        unsafe_allow_html=True
    )

    render_login_screen(db)
    try:
        db.close()
    except Exception:
        pass
    st.stop()



from app.ui.fiori_components import (
    render_fiori_shellbar_and_navigation,
    render_fiori_app_header,
    render_sop_pipeline_stepper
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
        "breadcrumb": "PROPAGACIÓN Y CAMPO > PLAN DE ENRAIZAMIENTO Y ENTREGA A CAMPO",
        "title": "Plan de Enraizamiento y Entrega a Campo (W+3)",
        "subtitle": "Gestión operativa de recepción, inventario en frío, clavado semanal y emisión del plano de trasplante a camas de campo.",
        "floorplan": "Vista: Enraizamiento y Trasplante a Campo",
        "badge": "Semana Activa",
        "badge_type": "ok"
    },
    "Parametrización": {
        "breadcrumb": "SISTEMA Y GOBERNANZA > CONFIGURACIÓN GLOBAL",
        "title": "Centro de Parametrización y Gobernanza S&OP",
        "subtitle": "Gestión unificada de identidad corporativa, catálogo dinámico de cultivos, capacidad física, mano de obra y sincronización maestra.",
        "floorplan": "Vista: Gobernanza y Configuración Central",
        "badge": "Control Maestro",
        "badge_type": "warn"
    },
    "Gestión de Usuarios": {
        "breadcrumb": "ADMINISTRACIÓN > GESTIÓN DE USUARIOS Y SEGURIDAD",
        "title": "Gestión de Usuarios y Control de Acceso (RBAC)",
        "subtitle": "Administración centralizada de cuentas, asignación de roles corporativos y reseteo de contraseñas.",
        "floorplan": "Vista: Administración y Seguridad",
        "badge": "Módulo Admin",
        "badge_type": "warn"
    }
}

alertas_sop_global = obtener_alertas_sop()

# Nivel 1: Barra Superior Global y Navegación por Áreas de Trabajo
modulo = render_fiori_shellbar_and_navigation(db, engine, alertas_sop_global)

# Control de Acceso Basado en Roles (RBAC) - Mínimo Privilegio
current_user = get_current_user()
if not has_permission(modulo, current_user.get("rol")):
    st.error(f"**Acceso Restringido:** El perfil '{current_user.get('rol')}' no dispone de autorización para acceder al módulo '{modulo}'.")
    st.info("Consulte con el Administrador del Sistema si requiere elevar sus privilegios operativos.")
    st.stop()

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
    from app.ui.dashboard_sop_ui import render_dashboard_sop_home
    render_dashboard_sop_home(db, engine)

    st.divider()
    st.subheader("Carga de Insumos Maestros", help="Archivos base y catálogos de sincronización institucional para toda la plataforma.")

    col_ins1, col_ins2, col_ins3 = st.columns(3)

    with col_ins1:
        with st.container(border=True):
            st.markdown("#### Catálogo de Variedades", help="Maestro oficial de especies, colores y variedades.")

            total_catalog = db.query(Variedad).count()

            flores_count = pd.read_sql("SELECT flor, count(*) as cant FROM variedades GROUP BY flor", engine)

            flores_str = ", ".join([f"{r['flor']}: {r['cant']}" for _, r in flores_count.iterrows()]) if not flores_count.empty else "Ninguna"


            if total_catalog > 0:

                st.info(f"**Registradas:** {total_catalog:,} variedades\n\n*{flores_str}*")

            else:

                st.warning("No hay catálogo de variedades registrado.")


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

                        st.session_state["flash_vars_success"] = f"Catálogo actualizado con éxito: {res.get('total_en_db', 0)} variedades en total ({res.get('insertadas', 0)} nuevas, {res.get('actualizadas', 0)} actualizadas)."

                        st.toast("Catálogo de Variedades actualizado exitosamente.")

                        st.rerun()


    with col_ins2:
        with st.container(border=True):
            st.markdown("#### Plano de Siembra", help="Inventario vivo actual en camas de cultivo.")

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
                    with st.spinner("Validando y procesando archivo de siembras..."):
                        sheets_chk = []
                        try:
                            import openpyxl
                            uploaded_file.seek(0)
                            wb_chk = openpyxl.load_workbook(uploaded_file, read_only=True)
                            sheets_chk = wb_chk.sheetnames
                            wb_chk.close()
                        except Exception:
                            sheets_chk = []

                        if "Export" not in sheets_chk:
                            st.error(f"El archivo '{uploaded_file.name}' no corresponde al formato de Siembras en Suelo (falta la hoja 'Export'). Si es un Pedido Consolidado de Esquejes, cárgalo en la tarjeta contigua 'Pedido Consolidado'.")
                        else:
                            file_path = "Siembra Actual (16).xlsx"
                            uploaded_file.seek(0)
                            with open(file_path, "wb") as f:
                                f.write(uploaded_file.getbuffer())

                            with open("last_dataset_name.txt", "w") as f:
                                f.write(uploaded_file.name)

                            from scripts.ingestar_siembra import ingestar_siembra_actual
                            ingestar_siembra_actual()

                            st.session_state["ver_upload_siembras"] += 1
                            st.session_state["flash_siembras_success"] = f"Datos de siembra actualizados desde '{uploaded_file.name}'."
                            st.toast("Archivo de siembras actualizado exitosamente.")
                            st.rerun()


    with col_ins3:
        with st.container(border=True):
            st.markdown("#### Pedido Consolidado", help="Compromisos de entrega y horizonte MVA.")

            from app.models.models import PedidoConsolidado
            has_pedidos = (db.query(PedidoConsolidado).count() > 0) if db else os.path.exists("PedidoConsolidado_master.xlsx")
            if has_pedidos:
                st.info("**Pedido Vigente:** Disponible en plataforma.\n\n*Horizonte comercial S&OP*")
            else:
                st.warning("No hay Pedido Consolidado cargado.")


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
                st.caption(f"ℹ️ **Archivo:** `{uploaded_pedido.name}` (Sincroniza semanas y conserva histórico).")
                if st.button("Procesar y Sincronizar Pedido", type="primary", width="stretch", key="btn_proc_pedido"):
                    with st.spinner("Sincronizando pedido y preservando semanas históricas..."):
                        from app.services.mva_service import sincronizar_pedido_consolidado_master
                        res_sync = sincronizar_pedido_consolidado_master(uploaded_pedido)
                        if res_sync.get("status") == "success":
                            obtener_forecast_3_tramos_cached.clear()
                            st.cache_data.clear()
                            n_act = len(res_sync['semanas_actualizadas'])
                            n_hist = len(res_sync['semanas_historicas_preservadas'])
                            s_min = res_sync['semana_min']
                            s_max = res_sync['semana_max']
                            st.session_state["ver_upload_pedido"] += 1
                            st.session_state["flash_pedido_success"] = f"Pedido sincronizado: {n_act} semanas actualizadas y {n_hist} semanas históricas conservadas (Total: {s_min} a {s_max}, {res_sync['total_variedades']} variedades)."
                            st.toast("Pedido Consolidado sincronizado con éxito.")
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
        st.caption(f"**Regla 2 S&OP (52 Semanas / Anual PER52):** Carga los 4º Jueves de cada mes. {a52.get('mensaje', '')}")
    else:
        st.caption(f"**Horizonte Personalizado:** Visualizando rango operativo desde la semana **{sem_desde}** hasta la semana **{sem_hasta}**.")

    # Cargar parámetros biológicos calculados automáticamente
    from app.services.calibracion_service import cargar_parametros_calibrados
    params_cal = cargar_parametros_calibrados()
    params_flor_fc = params_cal.get('por_flor') if params_cal.get('fecha_calibracion') else None
    alpha_fc = None
    ciclos_fc = None

    with st.spinner(f"Construyendo balance S&OP en 3 tramos ({vista})..."):
        from app.services.mva_service import llenar_plantilla_52_semanas


        # json already imported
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

        desc_tramos = f"Tramo 1 {t1_lbl}: Inventario en Suelo | Tramo 2 {t2_lbl}: Enraizamiento Ejecutado | Tramo 3 {t3_lbl}: Pedido Consolidado MVA"
        st.markdown("#### Balance de Cosecha (3 Tramos) vs. Plan de Producción", help=f"Arquitectura S&OP Oficial: {desc_tramos}")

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

        # Cargar Plan de Producción Aprobado (Demanda Comercial) directamente de SQLite
        from app.services.database_sync_service import obtener_plan_aprobado_df
        plan_series_cap = pd.Series(0.0, index=semanas_futuras)
        df_plan_app = pd.DataFrame()

        try:
            df_plan_app = obtener_plan_aprobado_df(db)
            if not df_plan_app.empty and 'Semana' in df_plan_app.columns:
                col_capacidad = 'Tallos a Producir (Capacidad)' if 'Tallos a Producir (Capacidad)' in df_plan_app.columns else 'Suma de Tallos'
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
            st.warning(f"No se pudo leer el Plan Aprobado desde SQLite: {e}")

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
            # 4 Mini-Tarjetas Ejecutivas Fiori Horizon (Estándar Unificado ~56px)
            from app.ui.styles import render_fiori_kpi_cards
            bg_dif = "#ECFDF5" if brecha_tot >= 0 else "#FEF2F2"
            col_dif = "#047857" if brecha_tot >= 0 else "#DC2626"
            lbl_dif = "Superávit (+)" if brecha_tot >= 0 else "Déficit (-)"
            txt_foot_dif = "Excedente vs Plan" if brecha_tot >= 0 else "Faltante vs Plan"

            bg_cov = "#ECFDF5" if cumpl_global >= 95 else ("#FFFBEB" if cumpl_global >= 85 else "#FEF2F2")
            col_cov = "#047857" if cumpl_global >= 95 else ("#D97706" if cumpl_global >= 85 else "#DC2626")
            lbl_cov = "En Meta" if cumpl_global >= 95 else ("Atención" if cumpl_global >= 85 else "Crítico")

            cards_fc = [
                {
                    "title": "Oferta de Cosecha",
                    "value": f"{tot_fc:,.0f}",
                    "subvalue": "tallos",
                    "badge": f"{len(semanas_futuras)} semanas",
                    "badge_bg": "#ECFDF5",
                    "badge_color": "#047857",
                    "subtext": "Proyección biológica en 3 tramos"
                },
                {
                    "title": "Plan de Producción",
                    "value": f"{tot_plan:,.0f}",
                    "subvalue": "tallos",
                    "badge": "Plan Aprobado",
                    "badge_bg": "#E8F4FD",
                    "badge_color": "#0057D2",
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
            ]
            render_fiori_kpi_cards(cards_fc, margin="4px 0 12px 0")


        # 3 PESTAÑAS ESTRUCTURALES Y DESPEJADAS
        tab_balance, tab_matriz, tab_export = st.tabs([
            "Balance de Cosecha (Oferta vs. Plan de Producción)",
            "Matriz de Cosecha y Brechas por Variedad",
            "Diligenciar Plantillas (Webflowers y Anual)"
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

                # Trazo de Referencia: Plan de Producción Aprobado (Línea grafito base con sombreado sutil de fondo)
                y_plan_vals = [plan_series_cap.get(s, 0.0) for s in semanas_futuras]
                fig_fc.add_trace(go.Scatter(
                    x=semanas_futuras,
                    y=y_plan_vals,
                    mode='lines',
                    name="Plan de Producción Aprobado",
                    legendrank=4,
                    line=dict(color='#0F172A', width=2, dash='dash'),
                    fill='tozeroy',
                    fillcolor='rgba(15, 23, 42, 0.04)',
                    hovertemplate="<b>Semana %{x}</b><br>Plan de Producción Aprobado: %{y:,.0f} tallos<extra></extra>"
                ))

                # Tramo 1: Inventario Vivo en Suelo (Verde esmeralda corporativo)
                if cfg_t1:
                    y_t1 = [fc_agrupado.get(s, 0) for s in cfg_t1]
                    t1_name = f"1. Inventario Vivo en Suelo ({cfg_t1[0]} a {cfg_t1[-1]})"
                    fig_fc.add_trace(go.Scatter(
                        x=cfg_t1,
                        y=y_t1,
                        mode='lines+markers',
                        name=t1_name,
                        legendrank=1,
                        line=dict(color='#059669', width=2.5),
                        marker=dict(size=6, symbol='circle'),
                        hovertemplate="<b>Semana %{x}</b><br>Inventario Vivo (Suelo): %{y:,.0f} tallos<extra></extra>"
                    ))

                # Tramo 2: Enraizamiento Ejecutado en Plataforma (Ámbar / ocre ejecutivo con diamantes)
                if cfg_t2:
                    plot_x_t2 = ([cfg_t1[-1]] if cfg_t1 else []) + cfg_t2
                    plot_y_t2 = [fc_agrupado.get(s, 0) for s in plot_x_t2]
                    t2_name = f"2. Enraizamiento Ejecutado ({cfg_t2[0]} a {cfg_t2[-1]})"
                    fig_fc.add_trace(go.Scatter(
                        x=plot_x_t2,
                        y=plot_y_t2,
                        mode='lines+markers',
                        name=t2_name,
                        legendrank=2,
                        line=dict(color='#D97706', width=2.5),
                        marker=dict(size=7, symbol='diamond'),
                        hovertemplate="<b>Semana %{x}</b><br>Enraizamiento Ejecutado: %{y:,.0f} tallos<extra></extra>"
                    ))

                # Tramo 3: Material Vegetal Planificado MVA (Azul cobalto)
                if cfg_t3:
                    last_pt = cfg_t2[-1] if cfg_t2 else (cfg_t1[-1] if cfg_t1 else None)
                    plot_x_t3 = ([last_pt] if last_pt else []) + cfg_t3
                    plot_y_t3 = [fc_agrupado.get(s, 0) for s in plot_x_t3]
                    t3_name = f"3. Pedido Consolidado MVA ({cfg_t3[0]}+)"
                    fig_fc.add_trace(go.Scatter(
                        x=plot_x_t3,
                        y=plot_y_t3,
                        mode='lines+markers',
                        name=t3_name,
                        legendrank=3,
                        line=dict(color='#2563EB', width=2.5),
                        marker=dict(size=6, symbol='circle'),
                        hovertemplate="<b>Semana %{x}</b><br>Pedido Consolidado (MVA): %{y:,.0f} tallos<extra></extra>"
                    ))

                # Líneas verticales sutiles en los puntos de cambio de tramo (coordenada de índice en eje categórico)
                if cfg_t1 and (cfg_t2 or cfg_t3) and cfg_t1[-1] in semanas_futuras:
                    idx_t1 = semanas_futuras.index(cfg_t1[-1])
                    fig_fc.add_vline(
                        x=idx_t1,
                        line_dash='dot',
                        line_color='#94A3B8',
                        opacity=0.5
                    )

                if cfg_t2 and cfg_t3 and cfg_t2[-1] in semanas_futuras:
                    idx_t2 = semanas_futuras.index(cfg_t2[-1])
                    fig_fc.add_vline(
                        x=idx_t2,
                        line_dash='dot',
                        line_color='#94A3B8',
                        opacity=0.5
                    )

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
                    tickangle=-45,
                    gridcolor='#F1F5F9'
                )
                fig_fc.update_yaxes(
                    title="Volumen de Tallos Proyectados",
                    gridcolor='#F1F5F9'
                )
                st.plotly_chart(fig_fc, width='stretch')

                # =============================================================
                # MATRIZ DE BALANCE SEMANAL TRANSPUESTA (S&OP EJECUTIVO)
                # =============================================================
                st.markdown("#### Matriz de Balance Semanal (Transpuesta)", help="Comparativa semanal en filas con totales consolidados y brechas resaltadas.")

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
                <div class="fiori-table-container">
                  <table class="fiori-table">
                    <thead>
                      <tr>
                        <th style="padding: 10px 14px; text-align: left; font-weight: 600; white-space: nowrap; border-top: 3px solid transparent;">Concepto</th>
                ''')
                for sem in semanas_futuras:
                    if sem in cfg_t1:
                        th_border = "border-top: 3px solid #059669;"
                    elif sem in cfg_t2:
                        th_border = "border-top: 3px solid #D97706;"
                    else:
                        th_border = "border-top: 3px solid #2563EB;"
                    html_bal.append(f'<th style="padding: 10px 12px; text-align: right; font-weight: 600; white-space: nowrap; {th_border}">{sem}</th>')
                html_bal.append('<th class="th-total" style="padding: 10px 14px; text-align: right; font-weight: 700; white-space: nowrap; border-top: 3px solid var(--border-medium);">TOTAL</th>')
                html_bal.append('</tr></thead><tbody>')

                # Fila 1: Oferta de Cosecha (Texto neutro oscuro #1E293B para no competir con los semáforos)
                html_bal.append('<tr style="background: var(--bg-surface); border-bottom: 1px solid var(--border-subtle);">'
                                '<td style="padding: 9px 14px; font-weight: 600; color: var(--text-primary); white-space: nowrap;">Oferta de Cosecha (Tallos)</td>')
                for val in fila_oferta:
                    html_bal.append(f'<td style="padding: 9px 12px; text-align: right; color: #1E293B; font-weight: 600; font-variant-numeric: tabular-nums; white-space: nowrap;">{val:,.0f}</td>')
                html_bal.append(f'<td style="padding: 9px 14px; text-align: right; color: #1E293B; font-weight: 700; background-color: var(--bg-subtle); font-variant-numeric: tabular-nums; white-space: nowrap;">{tot_o:,.0f}</td></tr>')

                # Fila 2: Plan de Producción (Grafito oscuro #0F172A coordinado con la curva de referencia)
                html_bal.append('<tr style="background: var(--bg-subtle); border-bottom: 1px solid var(--border-subtle);">'
                                '<td style="padding: 9px 14px; font-weight: 600; color: var(--text-primary); white-space: nowrap;">Plan de Producción (Tallos)</td>')
                for val in fila_demanda:
                    html_bal.append(f'<td style="padding: 9px 12px; text-align: right; color: #0F172A; font-weight: 600; font-variant-numeric: tabular-nums; white-space: nowrap;">{val:,.0f}</td>')
                html_bal.append(f'<td style="padding: 9px 14px; text-align: right; color: #0F172A; font-weight: 700; background-color: var(--bg-subtle); font-variant-numeric: tabular-nums; white-space: nowrap;">{tot_d:,.0f}</td></tr>')

                # Fila 3: Diferencia / Brecha
                html_bal.append('<tr style="background: var(--bg-surface); border-bottom: 1px solid var(--border-subtle);">'
                                '<td style="padding: 9px 14px; font-weight: 600; color: var(--text-primary); white-space: nowrap;">Diferencia / Brecha (Tallos)</td>')
                for val in fila_dif:
                    c_dif = "#DC2626" if val < 0 else ("#059669" if val > 0 else "#64748B")
                    bg_c = "background-color: #FEF2F2;" if val < 0 else ("background-color: #ECFDF5;" if val > 0 else "")
                    html_bal.append(f'<td style="padding: 9px 12px; text-align: right; color: {c_dif}; {bg_c} font-weight: 600; font-variant-numeric: tabular-nums; white-space: nowrap;">{val:+,.0f}</td>')
                tot_c_dif = "#DC2626" if tot_dif < 0 else ("#059669" if tot_dif > 0 else "#64748B")
                tot_bg_dif = "#FEF2F2" if tot_dif < 0 else ("#ECFDF5" if tot_dif > 0 else "var(--bg-subtle)")
                html_bal.append(f'<td style="padding: 9px 14px; text-align: right; color: {tot_c_dif}; background-color: {tot_bg_dif}; font-weight: 700; font-variant-numeric: tabular-nums; white-space: nowrap;">{tot_dif:+,.0f}</td></tr>')

                # Fila 4: % Cumplimiento
                html_bal.append('<tr style="background: var(--bg-subtle); border-bottom: 2px solid var(--border-medium);">'
                                '<td style="padding: 9px 14px; font-weight: 600; color: var(--text-primary); white-space: nowrap;">% Cumplimiento</td>')
                for val in fila_cumpl:
                    col_p = "#059669" if val >= 95 else ("#D97706" if val >= 85 else "#DC2626")
                    html_bal.append(f'<td style="padding: 9px 12px; text-align: right; color: {col_p}; font-weight: 600; font-variant-numeric: tabular-nums; white-space: nowrap;">{val:.1f}%</td>')
                tot_col_p = "#059669" if tot_c >= 95 else ("#D97706" if tot_c >= 85 else "#DC2626")
                html_bal.append(f'<td style="padding: 9px 14px; text-align: right; color: {tot_col_p}; font-weight: 700; background-color: #EFF6FF; font-variant-numeric: tabular-nums; white-space: nowrap;">{tot_c:.1f}%</td></tr>')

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
            st.markdown("#### Resumen Total por Tipo de Flor")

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
                  <table style="width: 100%; border-collapse: collapse; font-family: var(--font-sans); font-size: 0.84rem;">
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
            st.markdown("#### Matriz ForeCast Detallada por Variedad")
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
            st.subheader("Diagnóstico Detallado de Brechas", help="Auditoría jerárquica (de lo macro a lo micro) para identificar desviaciones y balance de producción por flor, color y variedad.")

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
                    "Nivel de Granularidad (Macro -> Micro):",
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
                    return 'Solo Oferta'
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
            df_gap_sku = df_gap_sku.sort_values(by=sort_cols, ascending=[True] + [True]*(len(sort_cols)-1))

            tot_skus = len(df_gap_sku)
            skus_def = (df_gap_sku['Brecha / Gap (Tallos)'] < -500).sum()
            skus_bal = ((df_gap_sku['Brecha / Gap (Tallos)'] >= -500) & (df_gap_sku['Brecha / Gap (Tallos)'] <= 500)).sum()
            skus_sup = (df_gap_sku['Brecha / Gap (Tallos)'] > 500).sum()

            from app.ui.styles import render_fiori_kpi_cards
            cards_gap = [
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
                    "title": "En Déficit Crítico",
                    "value": f"{skus_def:,}",
                    "subvalue": "grupos",
                    "badge": f"{(skus_def/tot_skus*100 if tot_skus>0 else 0):.1f}%",
                    "badge_bg": "#FEF2F2",
                    "badge_color": "#DC2626",
                    "subtext": "Brecha negativa > 500 tallos"
                },
                {
                    "title": "Balanceados / En Meta",
                    "value": f"{skus_bal:,}",
                    "subvalue": "grupos",
                    "badge": f"{(skus_bal/tot_skus*100 if tot_skus>0 else 0):.1f}%",
                    "badge_bg": "#ECFDF5",
                    "badge_color": "#047857",
                    "subtext": "Desviación dentro de ±500 tallos"
                },
                {
                    "title": "En Superávit",
                    "value": f"{skus_sup:,}",
                    "subvalue": "grupos",
                    "badge": f"{(skus_sup/tot_skus*100 if tot_skus>0 else 0):.1f}%",
                    "badge_bg": "#EFF6FF",
                    "badge_color": "#1D4ED8",
                    "subtext": "Excedente > 500 tallos"
                }
            ]
            render_fiori_kpi_cards(cards_gap, margin="4px 0 10px 0")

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
                max_height="280px"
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
            st.markdown("#### Diligenciamiento Oficial de Plantillas")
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
                        "Subir Plantillas Webflowers Vacías (Excel)",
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
                            try:
                                from app.services.database_sync_service import obtener_plan_aprobado_df
                                df_p_raw = obtener_plan_aprobado_df(db=db)
                                if df_p_raw.empty and os.path.exists("Plan_Aprobado.csv"):
                                    df_p_raw = pd.read_csv("Plan_Aprobado.csv")
                                if not df_p_raw.empty:
                                    col_t = 'Tallos a Producir (Capacidad)' if 'Tallos a Producir (Capacidad)' in df_p_raw.columns else 'Tallos Pedidos (Plan)'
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
                    st.success(f"Se procesaron {len(resultados)} plantillas exitosamente.")

                    c_btn_dl, c_btn_rst = st.columns([3, 1])
                    with c_btn_rst:
                        if st.button("Nueva Plantilla / Limpiar", key="btn_reset_wf13"):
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
                st.caption("**Cadena Agronómica S&OP:** Recepción en Frío (Semana S-4) -> Enclavado en Enraizamiento (Semana S-3, 21 días) -> Trasplante a Suelo (Semana S).")

                if "ver_uploader_wf_52" not in st.session_state:
                    st.session_state["ver_uploader_wf_52"] = 0
                if "res_wf52_data" not in st.session_state:
                    st.session_state["res_wf52_data"] = None
                if "res_wf52_mrp" not in st.session_state:
                    st.session_state["res_wf52_mrp"] = None

                uploaded_templates_52 = st.file_uploader(
                    "Cargar Plantilla(s) Vacía(s) 52 Semanas (Excel)",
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
                    st.success(f"Se procesaron {len(resultados_52)} plantillas anuales exitosamente.")

                    c_btn_dl52, c_btn_rst52 = st.columns([3, 1])
                    with c_btn_rst52:
                        if st.button("Nueva Plantilla / Limpiar", key="btn_reset_wf52"):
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
    from app.ui.corte_ui import render_corte_diario_y_temporadas
    render_corte_diario_y_temporadas(db, df_forecast_52=obtener_forecast_3_tramos_cached(horizonte_semanas=52))

elif modulo == "Plan de Producción (MVA)":
    tab_plan, tab_actas = st.tabs(["Planificación y Contrapropuesta", "Gestión de Distribución MVA"])

    with tab_actas:
        render_actas_module(db)

    with tab_plan:
        from app.services.produccion_service import obtener_resumen_plan_vigente, sincronizar_plan_maestro_y_detallado
        from app.ui.styles import render_fiori_table_html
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

            # 4 MINI-TARJETAS EJECUTIVAS DEL PLAN MAESTRO VIGENTE (ESTÁNDAR FIORI HORIZON ~56PX)
            from app.ui.styles import render_fiori_kpi_cards
            bg_var = "#ECFDF5" if variacion >= 0 else "#FEF2F2"
            col_var = "#047857" if variacion >= 0 else "#DC2626"
            lbl_var = "Superávit (+)" if variacion >= 0 else "Déficit (-)"

            cards_plan = [
                {
                    "title": "Semanas en Plan",
                    "value": f"{resumen_vigente['num_semanas']}",
                    "subvalue": "semanas",
                    "badge": "Oficial",
                    "badge_bg": "#E8F4FD",
                    "badge_color": "#0057D2",
                    "subtext": f"Rango: {resumen_vigente['semana_min']} a {resumen_vigente['semana_max']}"
                },
                {
                    "title": "Demanda Pedidos",
                    "value": f"{total_pedidos:,.0f}",
                    "subvalue": "tallos",
                    "badge": "Solicitado",
                    "badge_bg": "#F1F5F9",
                    "badge_color": "#475569",
                    "subtext": "Requerimiento comercial de clientes"
                },
                {
                    "title": "Capacidad Aprobada",
                    "value": f"{total_capacidad:,.0f}",
                    "subvalue": "tallos",
                    "badge": "Finca Viable",
                    "badge_bg": "#ECFDF5",
                    "badge_color": "#047857",
                    "subtext": f"San Valentín: {resumen_vigente['sv_capacidad']:,.0f} tallos"
                },
                {
                    "title": "Variación vs Pedido",
                    "value": f'<span style="color: {col_var}; font-weight: 700;">{variacion:+,.0f}</span>',
                    "subvalue": "tallos",
                    "badge": lbl_var,
                    "badge_bg": bg_var,
                    "badge_color": col_var,
                    "subtext": f"Alineación comercial: {cumpl_plan:.1f}%"
                }
            ]
            render_fiori_kpi_cards(cards_plan, margin="4px 0 10px 0")

            with st.expander("Explorar Plan Maestro Vigente por Semana y Variedad", expanded=False):
                df_vig_disp = resumen_vigente['df_plan'].copy()
                sems_disp = ["Todas las Semanas"] + resumen_vigente['semanas']

                col_f1, col_f2 = st.columns([1.5, 2.5], vertical_alignment="bottom")
                with col_f1:
                    sem_filter = st.selectbox("Semana de Cosecha:", sems_disp, index=0)
                with col_f2:
                    flores_disp = ["Todas las Flores"] + sorted(df_vig_disp['Flor'].dropna().unique().tolist()) if 'Flor' in df_vig_disp.columns else []
                    flor_filter = st.selectbox("Tipo de Flor:", flores_disp, index=0)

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
                    csv_bytes_a = None
                    try:
                        from app.services.database_sync_service import obtener_plan_aprobado_df
                        df_pla_sql = obtener_plan_aprobado_df(db=db)
                        if not df_pla_sql.empty:
                            csv_bytes_a = df_pla_sql.to_csv(index=False).encode('utf-8')
                    except Exception:
                        pass
                    if not csv_bytes_a and os.path.exists("Plan_Aprobado.csv"):
                        try:
                            with open("Plan_Aprobado.csv", "rb") as f_a:
                                csv_bytes_a = f_a.read()
                        except Exception:
                            pass
                    if csv_bytes_a:
                        st.download_button(
                            "Descargar Plan_Aprobado.csv (Maestro)",
                            csv_bytes_a,
                            file_name="Plan_Aprobado.csv",
                            mime="text/csv",
                            width="stretch"
                        )
                with col_dlb:
                    csv_bytes_b = None
                    try:
                        from app.services.database_sync_service import obtener_plan_aprobado_detallado_df
                        df_pld_sql = obtener_plan_aprobado_detallado_df(db=db)
                        if not df_pld_sql.empty:
                            csv_bytes_b = df_pld_sql.to_csv(index=False).encode('utf-8')
                    except Exception:
                        pass
                    if not csv_bytes_b and os.path.exists("Plan_Aprobado_Detallado.csv"):
                        try:
                            with open("Plan_Aprobado_Detallado.csv", "rb") as f_b:
                                csv_bytes_b = f_b.read()
                        except Exception:
                            pass
                    if csv_bytes_b:
                        st.download_button(
                            "Descargar Plan_Aprobado_Detallado.csv (Siembra / Enraizamiento)",
                            csv_bytes_b,
                            file_name="Plan_Aprobado_Detallado.csv",
                            mime="text/csv",
                            width="stretch"
                        )

            st.markdown("")
            with st.container(border=True):
                col_red1, col_red2 = st.columns([2.5, 1.5], vertical_alignment="center")
                with col_red1:
                    st.markdown("##### Redistribución Directa con Matriz MVA Vigente")
                    st.caption("Protege intacta la ventana de 24 semanas del **Pedido en Piedra** (mantiene el MVA anterior) y redistribuye la nueva mezcla varietal únicamente a los **Pedidos en Firme futuros** (>= 24 semanas) sin requerir un nuevo archivo de demanda.")
                with col_red2:
                    if st.button("Redistribuir Plan y Pedidos Ahora", type="secondary", width="stretch", key="btn_redistribuir_mva_directo"):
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

            st.divider()
        else:
            st.info("Aún no hay un Plan Maestro de Producción consolidado. Sube el primer archivo de plan a continuación.")

        # 2. Sección de Cargue y Actualización de Planes
        st.markdown("#### Cargar o Consolidar Nuevo Archivo de Plan Semanal")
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
                    if st.button("Guardar Contrapropuesta como Plan Aprobado", type="primary", width="stretch"):
                        with st.spinner("Consolidando y sincronizando plan maestro y detallado..."):
                            try:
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
                                st.info("Sincronización completa: 'Plan_Aprobado.csv' actualizado con el Plan de Producción acordado. La Oferta de Cosecha (Tramo 3) se mantiene fiel al Pedido Consolidado de Material Vegetal aprobado.")

                                # Limpiar estado temporal y refrescar
                                if "df_contra" in st.session_state: del st.session_state["df_contra"]
                                if "df_prod" in st.session_state: del st.session_state["df_prod"]
                                if "df_backwards" in st.session_state: del st.session_state["df_backwards"]

                                st.session_state["ver_uploader_plan"] = st.session_state.get("ver_uploader_plan", 0) + 1
                                st.session_state["flash_plan_save_success"] = f"¡Plan consolidado y guardado permanentemente! Se actualizaron {num_nuevas} semanas ({s_min} a {s_max})."
                                st.toast("Plan Maestro consolidado y guardado permanentemente.")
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
                        label="Descargar Contrapropuesta",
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
                        label="Descargar Plan Detallado",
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

elif modulo == "Parametrización":
    from app.ui.parametrizacion_ui import render_parametrizacion_module
    render_parametrizacion_module(db)

elif modulo == "Gestión de Usuarios":
    from app.ui.usuarios_ui import render_usuarios_module
    render_usuarios_module(db)

# Asegurar cierre limpio de sesión al finalizar cada ciclo de render
try:
    db.close()
except Exception:
    pass
