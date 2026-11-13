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
from app.ui.balance_sop_ui import (
    obtener_forecast_3_tramos_cached,
    render_balance_sop_module
)

db = SessionLocal()

# Control de Autenticación y Cierre de Sesión (Triada CIA: Confidencialidad e Integridad)
try:
    from app.core.auth import (
        is_authenticated,
        render_login_screen,
        has_permission,
        get_current_user,
        inject_inactivity_autologout
    )
except ImportError:
    import importlib
    import app.core.auth
    importlib.reload(app.core.auth)
    from app.core.auth import (
        is_authenticated,
        render_login_screen,
        has_permission,
        get_current_user,
        inject_inactivity_autologout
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

# Política de Seguridad y Optimización de Servidor: Auto-Logout por Inactividad (10 minutos)
inject_inactivity_autologout(timeout_ms=600000)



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
    "Inicio / Dashboard S&OP": {
        "breadcrumb": "INICIO Y RESUMEN > DASHBOARD S&OP",
        "title": "Inicio / Dashboard S&OP",
        "subtitle": "Panorama ejecutivo S&OP, ocupación en suelo, proyección de cosecha consolidada y distribución biológica.",
        "floorplan": "Vista: Resumen General S&OP",
        "badge": "Sistema al Día",
        "badge_type": "ok"
    },
    "Precisión y Calibración S&OP": {
        "breadcrumb": "DATOS DE CAMPO > PRECISIÓN Y CALIBRACIÓN S&OP",
        "title": "Precisión y Calibración S&OP",
        "subtitle": "Auditoría de exactitud WAPE/Bias y calibración biológica de curvas fenológicas contra recepciones reales de poscosecha.",
        "floorplan": "Vista: Calibración y Convergencia ML",
        "badge": "Cálculo Calibrado",
        "badge_type": "info"
    },
    "Calibración de Curvas": {
        "breadcrumb": "DATOS DE CAMPO > PRECISIÓN Y CALIBRACIÓN S&OP",
        "title": "Precisión y Calibración S&OP",
        "subtitle": "Auditoría de exactitud WAPE/Bias y calibración biológica de curvas fenológicas contra recepciones reales de poscosecha.",
        "floorplan": "Vista: Calibración y Convergencia ML",
        "badge": "Cálculo Calibrado",
        "badge_type": "info"
    },
    "Balance de Oferta y Demanda S&OP": {
        "breadcrumb": "VENTAS Y COSECHA > BALANCE S&OP",
        "title": "Balance de Oferta y Demanda S&OP",
        "subtitle": "Proyección biológica de cosecha en 3 tramos (Suelo, Enraizamiento, MVA) frente a la meta comercial de producción.",
        "floorplan": "Vista: Balance S&OP y Exportación",
        "badge": "Arquitectura 3 Tramos",
        "badge_type": "ok"
    },
    "ForeCast y Exportación": {
        "breadcrumb": "VENTAS Y COSECHA > BALANCE S&OP",
        "title": "Balance de Oferta y Demanda S&OP",
        "subtitle": "Proyección biológica de cosecha en 3 tramos (Suelo, Enraizamiento, MVA) frente a la meta comercial de producción.",
        "floorplan": "Vista: Balance S&OP y Exportación",
        "badge": "Arquitectura 3 Tramos",
        "badge_type": "ok"
    },
    "Capacidad y Ocupación": {
        "breadcrumb": "CAPACIDAD Y CULTIVO > OCUPACIÓN FÍSICA",
        "title": "Capacidad y Ocupación",
        "subtitle": "Control dinámico de camas activas, densidad por metro cuadrado y límites de saturación por bloque e invernadero.",
        "floorplan": "Vista: Ocupación y Capacidad de Cultivo",
        "badge": "Capacidad S&OP",
        "badge_type": "info"
    },
    "Programación de Enraizamiento": {
        "breadcrumb": "PROPAGACIÓN Y CAMPO > PROGRAMACIÓN DE ENRAIZAMIENTO",
        "title": "Programación de Enraizamiento",
        "subtitle": "Gestión de clavado semanal (W+3), balance de cámaras de frío y plano operativo de trasplante a camas de campo.",
        "floorplan": "Vista: Propagación y Entrega a Campo",
        "badge": "Semana Activa",
        "badge_type": "ok"
    },
    "Plan de Enraizamiento": {
        "breadcrumb": "PROPAGACIÓN Y CAMPO > PROGRAMACIÓN DE ENRAIZAMIENTO",
        "title": "Programación de Enraizamiento",
        "subtitle": "Gestión de clavado semanal (W+3), balance de cámaras de frío y plano operativo de trasplante a camas de campo.",
        "floorplan": "Vista: Propagación y Entrega a Campo",
        "badge": "Semana Activa",
        "badge_type": "ok"
    },
    "Pedido Material Vegetal": {
        "breadcrumb": "MATERIAL VEGETAL > PEDIDO DE ESQUEJES",
        "title": "Pedido Material Vegetal",
        "subtitle": "Control de pedidos regulares en firme (+24 sem), extemporáneos reactivos y cancelaciones controladas de excedentes.",
        "floorplan": "Vista: Control de Pedidos MVA",
        "badge": "Pedido al Día",
        "badge_type": "ok"
    },
    "Curvas e Índices (Campo)": {
        "breadcrumb": "DATOS DE CAMPO > RENDIMIENTO E HISTÓRICO",
        "title": "Curvas e Índices (Campo)",
        "subtitle": "Comportamiento fenológico por variedad, días al pico, desbotone, curvas acumuladas y aprovechamiento por planta.",
        "floorplan": "Vista: Curvas Fenológicas en Campo",
        "badge": "Catálogo Agronómico",
        "badge_type": "info"
    },
    "Comité y Actas S&OP": {
        "breadcrumb": "GOBERNANZA > COMITÉ Y ACTAS S&OP",
        "title": "Comité y Actas S&OP",
        "subtitle": "Acuerdos del Plan Maestro de Producción, matriz de distribución MVA, validación Fast Track y actas de comités.",
        "floorplan": "Vista: Acuerdos y Distribución S&OP",
        "badge": "Plan Aprobado",
        "badge_type": "ok"
    },
    "Programación y Corte Diario": {
        "breadcrumb": "VENTAS Y COSECHA > CORTE DIARIO Y TEMPORADAS",
        "title": "Programación y Corte Diario",
        "subtitle": "Reparto de corte semanal de lunes a sábado, balance de cuadrillas y curvas de preparación para temporadas punta.",
        "floorplan": "Vista: Corte Diario y Temporadas",
        "badge": "Operación de Cosecha",
        "badge_type": "warn"
    },
    "Parametrización y Gobernanza": {
        "breadcrumb": "SISTEMA Y GOBERNANZA > CONFIGURACIÓN GLOBAL",
        "title": "Parametrización y Gobernanza",
        "subtitle": "Administración centralizada de identidad, catálogo dinámico de cultivos, capacidad física, mano de obra y sincronización.",
        "floorplan": "Vista: Gobernanza y Configuración Central",
        "badge": "Control Maestro",
        "badge_type": "warn"
    },
    "Gestión de Usuarios": {
        "breadcrumb": "ADMINISTRACIÓN > GESTIÓN DE USUARIOS Y SEGURIDAD",
        "title": "Gestión de Usuarios",
        "subtitle": "Administración centralizada de credenciales, roles corporativos (RBAC) y control de acceso seguro.",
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

sop_tooltip = ""
if modulo in ["Inicio / Dashboard S&OP", "Dashboard General"]:
    ds_name = "Siembra Actual (16).xlsx"
    if os.path.exists("last_dataset_name.txt"):
        try:
            with open("last_dataset_name.txt", "r") as f:
                c = f.read().strip()
                if c:
                    ds_name = c
        except Exception:
            pass
    try:
        cnt_vars = db.query(Variedad).filter(Variedad.activo == True).count()
    except Exception:
        cnt_vars = 515
    sop_tooltip = f"{cnt_vars:,} variedades registradas | Archivo: {ds_name} | Pedido Vigente"

# Nivel 2: Cabecera Limpia de Sección
render_fiori_app_header(
    breadcrumb=meta["breadcrumb"],
    title=meta["title"],
    subtitle=meta["subtitle"],
    status_badge=meta["badge"],
    status_type=meta["badge_type"],
    module_key=modulo.replace(" ", "_").lower(),
    status_tooltip=sop_tooltip
)

from app.ui.curvas_ui import render_curvas_module
from app.ui.accuracy_ui import render_accuracy_module
from app.ui.actas_ui import render_actas_module
from app.ui.ocupacion_ui import render_ocupacion_module

if modulo in ["Inicio / Dashboard S&OP", "Dashboard General"]:
    from app.ui.dashboard_sop_ui import render_dashboard_sop_home
    render_dashboard_sop_home(db, engine)

elif modulo == "Curvas e Índices (Campo)":

    render_curvas_module(db)


elif modulo in ["Precisión y Calibración S&OP", "Calibración de Curvas"]:

    render_accuracy_module(db)


elif modulo in ["Balance de Oferta y Demanda S&OP", "ForeCast y Exportación"]:

    render_balance_sop_module(db)


elif modulo in ["Programación y Corte Diario", "Programación Diaria y Temporadas"]:
    from app.ui.corte_ui import render_corte_diario_y_temporadas
    render_corte_diario_y_temporadas(db, df_forecast_52=obtener_forecast_3_tramos_cached(horizonte_semanas=52))

elif modulo in ["Comité y Actas S&OP", "Plan de Producción (MVA)"]:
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


elif modulo in ["Capacidad y Ocupación", "Ocupación de Área y Capacidad"]:
    render_ocupacion_module(db)

elif modulo == "Pedido Material Vegetal":
    from app.ui.pedido_ui import render_pedido_module
    render_pedido_module(db)

elif modulo in ["Programación de Enraizamiento", "Plan de Enraizamiento"]:
    from app.ui.enraizamiento_ui import render_enraizamiento_module
    render_enraizamiento_module(db)

elif modulo in ["Parametrización y Gobernanza", "Parametrización"]:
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
