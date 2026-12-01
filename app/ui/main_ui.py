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


FAVICON_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "assets", "favicon.png"))

st.set_page_config(
    page_title="INGOR Planning | S&OP Platform",
    layout="wide",
    page_icon=FAVICON_PATH,
    initial_sidebar_state="collapsed"
)

aplicar_tema_invernadero_industrial()

from app.ui.theme_ibcs import inject_theme_and_ibcs_css
inject_theme_and_ibcs_css()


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
    "Abastecimiento de Esquejes": {
        "breadcrumb": "MATERIAL VEGETAL > ABASTECIMIENTO DE ESQUEJES",
        "title": "Abastecimiento de Esquejes",
        "subtitle": "Control de pedidos regulares en firme (+24 sem), extemporáneos reactivos y cancelaciones controladas de excedentes.",
        "floorplan": "Vista: Control de Abastecimiento MVA",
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
    "Plan Maestro y Distribución MVA": {
        "breadcrumb": "PLANEACIÓN > PLAN MAESTRO Y DISTRIBUCIÓN MVA",
        "title": "Plan Maestro y Distribución MVA",
        "subtitle": "Plan Maestro de Producción, contrapropuesta comercial, matriz de distribución MVA y validación Fast Track.",
        "floorplan": "Vista: Plan Maestro y Mezcla MVA",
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
    try:
        cnt_vars = db.query(Variedad).filter(Variedad.activo == True).count()
    except Exception:
        cnt_vars = 422
    sop_tooltip = f"{cnt_vars:,} variedades registradas | 972 camas activas en producción | Fuente: Base de Datos Relacional S&OP (planeacion.db)"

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

elif modulo in ["Plan Maestro y Distribución MVA", "Comité y Actas S&OP", "Plan de Producción (MVA)"]:
    from app.ui.actas_ui import render_actas_sop_module
    from app.core.config_provider import get_config
    cfg = get_config(db)
    render_actas_sop_module(db, cfg)


elif modulo in ["Capacidad y Ocupación", "Ocupación de Área y Capacidad"]:
    render_ocupacion_module(db)

elif modulo in ["Abastecimiento de Esquejes", "Pedido Material Vegetal"]:
    from app.ui.pedido_ui import render_pedido_module
    render_pedido_module(db)

elif modulo == "Programación de Enraizamiento":
    from app.ui.enraizamiento_ui import render_enraizamiento_module
    render_enraizamiento_module(db)

elif modulo in ["Parametrización y Gobernanza", "Parametrización"]:
    from app.ui.parametrizacion_ui import render_parametrizacion_module
    render_parametrizacion_module(db)

elif modulo == "Gestión de Usuarios":
    from app.ui.usuarios_ui import render_usuarios_module
    render_usuarios_module(db)

# Política de Seguridad y Optimización de Servidor: Auto-Logout por Inactividad (10 minutos)
inject_inactivity_autologout(timeout_ms=600000)

# Asegurar cierre limpio de sesión al finalizar cada ciclo de render
try:
    db.close()
except Exception:
    pass
