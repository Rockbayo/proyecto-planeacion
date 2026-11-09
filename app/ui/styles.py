"""

Sistema de Diseño Corporativo e Institucional: SAP Fiori Horizon (Enterprise High-Contrast UI)

Directrices:

- Accesibilidad WCAG AAA, objetivos táctiles mínimos de 44px.

- Arquitectura de Layout en 3 niveles (.sap-shellbar, .sap-page-header, .sap-container).

- Componentes: Tarjetas .cs-card, Botones .cs-btn y .sap-btn-secondary, Pestañas .auth-tabs/.gov-tabs,

  Alertas semánticas y Badges .sap-badge.

- Lenguaje 100% ciudadano e institucional (sin tecnicismos de ingeniería en interfaz).

"""



import streamlit as st
import html
import re

import altair as alt



CSS_SOP_PROFESIONAL = """

<style>

/* ====================================================================

   1. VARIABLES CSS GLOBALES (:root) - SAP FIORI HORIZON HIGH-CONTRAST

   ==================================================================== */

:root {

    --sap-shell-bg: #1D2D3E;          /* Barra superior oscura (Shellbar) */

    --sap-shell-text: #FFFFFF;        /* Texto en barra superior */

    --sap-bg-canvas: #F5F6F7;         /* Fondo general de la aplicación */

    --sap-bg-surface: #FFFFFF;        /* Fondo de tarjetas y encabezados */

    --sap-bg-subtle: #EDF0F2;         /* Fondo secundario / hover suave */

    --sap-text-primary: #131E29;      /* Texto principal de alto contraste */

    --sap-text-secondary: #475569;    /* Subtítulos y metadatos */

    --sap-brand-primary: #0057D2;     /* Azul corporativo primario */

    --sap-brand-hover: #00409C;       /* Azul corporativo en hover */

    --sap-accent-rural: #106333;      /* Verde acento / confirmación */

    --sap-border-strong: #5B738B;     /* Bordes de inputs y botones secundarios */

    --sap-border-subtle: #D5DADD;     /* Bordes de tarjetas y divisores */

    --sap-status-ok-bg: #EBF5ED;

    --sap-status-ok-text: #106333;

    --sap-status-ok-border: #256F3A;

    --sap-status-warn-bg: #FFF8E6;

    --sap-status-warn-text: #7A4100;

    --sap-status-warn-border: #E76500;

    --sap-status-err-bg: #FFEBEB;

    --sap-status-err-text: #A61C1C;

    --sap-status-err-border: #AA0808;

    --sap-focus-ring: #0057D2;

    --sap-shadow-card: 0 1px 4px rgba(19, 30, 41, 0.12), 0 0 1px rgba(19, 30, 41, 0.18);

}



/* ====================================================================

   2. TIPOGRAFÍA Y BASE (WCAG AAA)

   ==================================================================== */

html, body, [data-testid="stAppViewContainer"], .main, .stApp {

    background-color: var(--sap-bg-canvas) !important;

    color: var(--sap-text-primary) !important;

    font-family: '72', 'Segoe UI', -apple-system, BlinkMacSystemFont, Roboto, Helvetica, Arial, sans-serif !important;

    font-size: 15px !important;

    line-height: 1.5 !important;

    -webkit-font-smoothing: antialiased !important;

}



/* Cabezote Superior Fijo Institucional SAP Shellbar (Siempre en la parte superior) */
header[data-testid="stHeader"] {
    background-color: #1D2D3E !important;
    background: linear-gradient(180deg, #1D2D3E 0%, #15222E 100%) !important;
    border-bottom: 2px solid #0057D2 !important;
    box-shadow: 0 2px 8px rgba(0, 0, 0, 0.28) !important;
    height: 3.6rem !important;
    min-height: 3.6rem !important;
    z-index: 99990 !important;
    position: fixed !important;
    top: 0 !important;
    left: 0 !important;
    right: 0 !important;
}



/* Accesibilidad de foco */

:focus-visible, button:focus-visible, input:focus-visible, select:focus-visible, [tabindex]:focus-visible {

    outline: 2px solid var(--sap-focus-ring) !important;

    outline-offset: 2px !important;

}



/* Encabezados y Jerarquía */

h1, h2, h3, h4, h5, h6, .stHeading, [data-testid="stHeading"] {

    color: var(--sap-text-primary) !important;

    font-family: '72', 'Segoe UI', -apple-system, BlinkMacSystemFont, Roboto, sans-serif !important;

    font-weight: 700 !important;

    letter-spacing: -0.015em !important;

}



p, span, label, [data-testid="stMarkdownContainer"] p, [data-testid="stText"] {

    color: var(--sap-text-primary) !important;

    font-size: 15px !important;

    line-height: 1.5 !important;

}



.stCaption, small, [data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p, [data-testid="stWidgetLabel"] small {

    color: var(--sap-text-secondary) !important;

    font-size: 0.85rem !important;

    font-weight: 500 !important;

}



/* ====================================================================

   3. ARQUITECTURA DE LAYOUT (3 NIVELES)

   ==================================================================== */



/* Nivel 1: Barra Superior Fija (.sap-shellbar) */

.sap-shellbar {

    background-color: var(--sap-shell-bg) !important;

    color: var(--sap-shell-text) !important;

    position: sticky !important;

    top: 0 !important;

    z-index: 1000 !important;

    display: flex !important;

    align-items: center !important;

    justify-content: space-between !important;

    padding: 0.75rem 1.75rem !important;

    box-shadow: 0 2px 4px rgba(0, 0, 0, 0.15) !important;

    border-bottom: 1px solid rgba(255, 255, 255, 0.1) !important;

    margin-bottom: 0 !important;

    width: 100% !important;

}



.sap-shellbar-left {

    display: flex !important;

    align-items: center !important;

    gap: 12px !important;

}



.sap-shellbar-logo {

    width: 34px !important;

    height: 34px !important;

    background-color: var(--sap-brand-primary) !important;

    border-radius: 6px !important;

    display: flex !important;

    align-items: center !important;

    justify-content: center !important;

    color: #FFFFFF !important;

    font-weight: 800 !important;

    font-size: 1.15rem !important;

    box-shadow: 0 1px 3px rgba(0, 0, 0, 0.25) !important;

}



.sap-shellbar-brand {

    display: flex !important;

    flex-direction: column !important;

}



.sap-shellbar-title {

    font-weight: 700 !important;

    font-size: 1.05rem !important;

    color: #FFFFFF !important;

    line-height: 1.2 !important;

    letter-spacing: -0.01em !important;

}



.sap-shellbar-subtitle {

    font-size: 0.80rem !important;

    color: #CBD5E1 !important;

    font-weight: 400 !important;

    line-height: 1.2 !important;

}



.sap-shellbar-center {

    display: flex !important;

    align-items: center !important;

    gap: 8px !important;

}



.sap-nav-item {

    color: #CBD5E1 !important;

    font-size: 0.88rem !important;

    font-weight: 600 !important;

    padding: 0.5rem 1rem !important;

    border-radius: 4px !important;

    text-decoration: none !important;

    min-height: 44px !important;

    display: inline-flex !important;

    align-items: center !important;

    transition: background 0.15s ease, color 0.15s ease !important;

}



.sap-nav-item:hover {

    background-color: rgba(255, 255, 255, 0.08) !important;

    color: #FFFFFF !important;

}



.sap-nav-item.active {

    background-color: rgba(255, 255, 255, 0.14) !important;

    color: #FFFFFF !important;

    border-bottom: 2px solid #60A5FA !important;

}



.sap-shellbar-right {

    display: flex !important;

    align-items: center !important;

    gap: 16px !important;

}



.sap-user-badge {

    display: flex !important;

    flex-direction: column !important;

    align-items: flex-end !important;

}



.sap-user-name {

    font-size: 0.84rem !important;

    font-weight: 700 !important;

    color: #FFFFFF !important;

}



.sap-user-role {

    font-size: 0.72rem !important;

    font-weight: 700 !important;

    color: #93C5FD !important;

    text-transform: uppercase !important;

    letter-spacing: 0.05em !important;

}



.sap-session-btn {

    background: rgba(255, 255, 255, 0.08) !important;

    border: 1px solid rgba(255, 255, 255, 0.2) !important;

    border-radius: 6px !important;

    color: #FFFFFF !important;

    font-size: 0.82rem !important;

    font-weight: 600 !important;

    padding: 0.4rem 0.9rem !important;

    min-height: 44px !important;

    display: inline-flex !important;

    align-items: center !important;

    cursor: pointer !important;

}



/* Nivel 2: Encabezado de Vista (.sap-page-header) */

.sap-page-header {

    background-color: var(--sap-bg-surface) !important;

    border-bottom: 1px solid var(--sap-border-subtle) !important;

    padding: 1.25rem 2rem !important;

    margin-bottom: 1.5rem !important;

    width: 100% !important;

    box-shadow: 0 1px 3px rgba(19, 30, 41, 0.05) !important;

}



.sap-page-header-inner {

    max-width: 1240px !important;

    margin: 0 auto !important;

    display: flex !important;

    justify-content: space-between !important;

    align-items: center !important;

    gap: 1.5rem !important;

}



.sap-page-header-left {

    display: flex !important;

    flex-direction: column !important;

    gap: 2px !important;

}



.sap-breadcrumb {

    font-size: 0.78rem !important;

    font-weight: 700 !important;

    text-transform: uppercase !important;

    color: var(--sap-brand-primary) !important;

    letter-spacing: 0.06em !important;

    margin-bottom: 2px !important;

}



.sap-page-header h1 {

    font-size: 1.50rem !important;

    font-weight: 700 !important;

    color: var(--sap-text-primary) !important;

    margin: 0 !important;

    padding: 0 !important;

    line-height: 1.25 !important;

}



.sap-page-header-subtitle {

    font-size: 0.92rem !important;

    color: var(--sap-text-secondary) !important;

    margin: 4px 0 0 0 !important;

    line-height: 1.4 !important;

}



.sap-page-header-right {

    display: flex !important;

    align-items: center !important;

    gap: 10px !important;

}



/* Nivel 3: Contenedor Principal (.sap-container) */

.sap-container {

    max-width: 1240px !important;

    margin: 0 auto 2.5rem auto !important;

    padding: 0 2rem !important;

}



.sap-grid {

    display: grid !important;

    grid-template-columns: repeat(auto-fit, minmax(380px, 1fr)) !important;

    gap: 1.5rem !important;

}



/* ====================================================================

   4. PATRONES DE COMPONENTES

   ==================================================================== */



/* A. Tarjetas (.cs-card) */

.cs-card {

    background-color: var(--sap-bg-surface) !important;

    border: 1px solid var(--sap-border-subtle) !important;

    border-top: 3px solid var(--sap-brand-primary) !important;

    border-radius: 8px !important;

    padding: 1.5rem !important;

    box-shadow: var(--sap-shadow-card) !important;

    margin-bottom: 1.5rem !important;

}



.panel-head, .card-head {

    display: flex !important;

    justify-content: space-between !important;

    align-items: center !important;

    border-bottom: 1px solid var(--sap-border-subtle) !important;

    padding-bottom: 0.75rem !important;

    margin-bottom: 1rem !important;

}



.panel-head h2, .card-head h2 {

    font-size: 1.12rem !important;

    font-weight: 700 !important;

    color: var(--sap-text-primary) !important;

    margin: 0 !important;

    padding: 0 !important;

}



/* ====================================================================

   SIMETRÍA Y ESTANDARIZACIÓN VISUAL DE TARJETAS (SAP FIORI HORIZON)

   ==================================================================== */



/* Estandarización de filas horizontales para igualar altura en todas las columnas */

div[data-testid="stHorizontalBlock"] {

    display: flex !important;

    align-items: stretch !important;

    gap: 1.25rem !important;

}



div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"] {

    display: flex !important;

    flex-direction: column !important;

    flex: 1 1 0% !important;

    height: 100% !important;

    min-width: 0 !important;

}



div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"] > div[data-testid="stVerticalBlock"] {

    display: flex !important;

    flex-direction: column !important;

    flex: 1 1 auto !important;

    height: 100% !important;

}



/* Tarjetas de Contenedores con Borde (st.container(border=True) / .cs-card) */

div[data-testid="stVerticalBlockBorderWrapper"] {

    background: var(--sap-bg-surface) !important;

    border: 1px solid var(--sap-border-subtle) !important;

    border-top: 3px solid var(--sap-brand-primary) !important;

    border-radius: 8px !important;

    box-shadow: var(--sap-shadow-card) !important;

    padding: 1.25rem !important;

    margin-bottom: 1rem !important;

    box-sizing: border-box !important;

}



div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"] div[data-testid="stVerticalBlockBorderWrapper"] {

    display: flex !important;

    flex-direction: column !important;

    flex: 1 1 auto !important;

    height: 100% !important;

    min-height: 100% !important;

    box-sizing: border-box !important;

    justify-content: space-between !important;

}



div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"] div[data-testid="stVerticalBlockBorderWrapper"] > div[data-testid="stVerticalBlock"] {

    display: flex !important;

    flex-direction: column !important;

    flex: 1 1 auto !important;

    justify-content: space-between !important;

    height: 100% !important;

}



/* Tarjetas de Métricas / KPI Cards (Medidas 100% Estandarizadas y Simétricas) */

div[data-testid="stMetric"] {

    background: var(--sap-bg-surface) !important;

    border: 1px solid var(--sap-border-subtle) !important;

    border-top: 3px solid var(--sap-brand-primary) !important;

    border-radius: 8px !important;

    padding: 1.25rem 1.5rem !important;

    box-shadow: var(--sap-shadow-card) !important;

    transition: box-shadow 0.15s ease, border-color 0.15s ease !important;

    min-height: 125px !important;

    height: 100% !important;

    display: flex !important;

    flex-direction: column !important;

    justify-content: space-between !important;

    box-sizing: border-box !important;

}



div[data-testid="stMetric"]:hover {

    border-color: var(--sap-brand-primary) !important;

    box-shadow: 0 4px 8px rgba(19, 30, 41, 0.12) !important;

}



div[data-testid="stMetricLabel"] {

    min-height: 24px !important;

    display: flex !important;

    align-items: center !important;

    margin-bottom: 6px !important;

}



div[data-testid="stMetricLabel"] p {

    color: var(--sap-text-secondary) !important;

    font-size: 0.82rem !important;

    font-weight: 700 !important;

    text-transform: uppercase !important;

    letter-spacing: 0.05em !important;

    margin: 0 !important;

    line-height: 1.2 !important;

}



div[data-testid="stMetricValue"] {

    color: var(--sap-text-primary) !important;

    font-weight: 700 !important;

    font-size: 1.85rem !important;

    letter-spacing: -0.02em !important;

    line-height: 1.2 !important;

}



/* B. Botones (min-height: 44px - WCAG AAA) */

.cs-btn,

button[kind="primary"], 

.stButton > button[kind="primary"],

button[data-testid="baseButton-primary"],

div[data-testid="stDownloadButton"] > button[kind="primary"],

div[data-testid="stDownloadButton"] > button[data-testid="baseButton-primary"] {

    background-color: var(--sap-brand-primary) !important;

    color: #FFFFFF !important;

    font-weight: 700 !important;

    font-size: 0.90rem !important;

    border: 1px solid var(--sap-brand-primary) !important;

    border-radius: 6px !important;

    padding: 0.55rem 1.25rem !important;

    min-height: 44px !important;

    display: inline-flex !important;

    align-items: center !important;

    justify-content: center !important;

    box-shadow: 0 1px 3px rgba(0, 87, 210, 0.25) !important;

    cursor: pointer !important;

    transition: all 0.15s ease !important;

}



.cs-btn:hover,

button[kind="primary"]:hover, 

.stButton > button[kind="primary"]:hover,

button[data-testid="baseButton-primary"]:hover {

    background-color: var(--sap-brand-hover) !important;

    border-color: var(--sap-brand-hover) !important;

    box-shadow: 0 2px 5px rgba(0, 64, 156, 0.35) !important;

}



.cs-btn *,

button[kind="primary"] *,

.stButton > button[kind="primary"] *,

div[data-testid="stDownloadButton"] > button[kind="primary"] *,

div[data-testid="stDownloadButton"] > button[data-testid="baseButton-primary"] * {

    color: #FFFFFF !important;

    font-weight: 700 !important;

}



/* Botón Secundario (.sap-btn-secondary) */

.sap-btn-secondary,

button[kind="secondary"], 
.stButton > button:not([kind="primary"]),
button[data-testid="baseButton-secondary"],
div[data-testid="stDownloadButton"] > button:not([kind="primary"]) {
    background-color: var(--sap-bg-surface) !important;
    color: var(--sap-text-primary) !important;
    border: 1px solid var(--sap-border-strong) !important;
    border-radius: 6px !important;
    font-weight: 700 !important;
    font-size: 0.90rem !important;
    padding: 0.55rem 1.25rem !important;
    min-height: 44px !important;
    display: inline-flex !important;
    align-items: center !important;
    justify-content: center !important;
    box-shadow: 0 1px 2px rgba(0, 0, 0, 0.04) !important;
    cursor: pointer !important;
    transition: all 0.15s ease !important;
}

/* Excluir explícitamente utilidades internas de Streamlit de estilos de botón genéricos */
div[data-testid="stTooltipIcon"] button,
div[data-testid="stTooltipHoverTarget"] button,
div[data-baseweb="select"] button,
div[data-baseweb="tag"] button,
button[aria-label="Clear all"],
button[aria-label="Remove"] {
    min-height: unset !important;
    height: auto !important;
    width: auto !important;
    border: none !important;
    background: transparent !important;
    box-shadow: none !important;
    padding: 0 !important;
    margin: 0 !important;
}



.sap-btn-secondary:hover,

button[kind="secondary"]:hover, 

.stButton > button:not([kind="primary"]):hover,

button[data-testid="baseButton-secondary"]:hover,

div[data-testid="stDownloadButton"] > button:hover {

    background-color: var(--sap-bg-subtle) !important;

    border-color: var(--sap-brand-primary) !important;

    color: var(--sap-brand-primary) !important;

}



.sap-btn-secondary *,

button[kind="secondary"] *,

.stButton > button:not([kind="primary"]) *,

div[data-testid="stDownloadButton"] > button:not([kind="primary"]):not([data-testid="baseButton-primary"]) * {

    color: var(--sap-text-primary) !important;

    font-weight: 700 !important;

}



.sap-btn-secondary:hover *,

button[kind="secondary"]:hover *,

.stButton > button:not([kind="primary"]):hover * {

    color: var(--sap-brand-primary) !important;

}



/* C. Formularios y Filtros Ejecutivos (SAP Fiori Horizon UI) */
.sap-form-label,
div[data-testid="stWidgetLabel"] label,
div[data-testid="stWidgetLabel"] p {
    color: #475569 !important;
    font-size: 0.80rem !important;
    font-weight: 600 !important;
    text-transform: uppercase !important;
    letter-spacing: 0.03em !important;
    margin-bottom: 4px !important;
}

/* Inputs de texto, números y fechas */
.sap-input,
div[data-testid="stTextInput"] input, 
div[data-testid="stNumberInput"] input, 
div[data-testid="stDateInput"] input,
textarea {
    min-height: 40px !important;
    border: 1px solid #CBD5E1 !important;
    border-radius: 8px !important;
    padding: 0.45rem 0.80rem !important;
    background-color: #FFFFFF !important;
    color: var(--sap-text-primary) !important;
    font-size: 0.88rem !important;
    box-shadow: 0 1px 2px rgba(0, 0, 0, 0.04) !important;
    transition: all 0.15s ease !important;
}

div[data-testid="stTextInput"] input:hover, 
div[data-testid="stNumberInput"] input:hover, 
div[data-testid="stDateInput"] input:hover,
textarea:hover {
    border-color: #94A3B8 !important;
}

div[data-testid="stTextInput"] input:focus, 
div[data-testid="stNumberInput"] input:focus, 
div[data-testid="stDateInput"] input:focus,
textarea:focus {
    border-color: #0057D2 !important;
    outline: none !important;
    box-shadow: 0 0 0 3px rgba(0, 87, 210, 0.15) !important;
}

/* Selectbox y MultiSelect: Contenedor Principal Fiori */
div[data-baseweb="select"] {
    border: none !important;
    background: transparent !important;
}

div[data-baseweb="select"] > div:first-child {
    min-height: 40px !important;
    border: 1px solid #CBD5E1 !important;
    border-radius: 8px !important;
    background-color: #FFFFFF !important;
    padding: 2px 8px !important;
    box-shadow: 0 1px 2px rgba(0, 0, 0, 0.04) !important;
    transition: all 0.15s ease !important;
}

div[data-baseweb="select"] > div:first-child:hover {
    border-color: #94A3B8 !important;
    box-shadow: 0 1px 4px rgba(0, 0, 0, 0.06) !important;
}

div[data-baseweb="select"] > div:first-child:focus-within {
    border-color: #0057D2 !important;
    box-shadow: 0 0 0 3px rgba(0, 87, 210, 0.15) !important;
    outline: none !important;
}

/* Eliminar bordes espurios en iconos internos del select */
div[data-baseweb="select"] div:not(:first-child) {
    border: none !important;
    box-shadow: none !important;
}

div[data-baseweb="select"] button,
div[data-baseweb="select"] svg {
    border: none !important;
    background: transparent !important;
    box-shadow: none !important;
}

/* Pastillas / Chips de MultiSelect estilo Fiori Horizon Sobrio (Sin saturación)
   Soporte universal: Streamlit moderno (span[data-tag], [data-testid="stMultiSelectTagsContainer"])
   y BaseWeb heredado (div[data-baseweb="tag"]) */
span[data-tag],
span[data-tag-index],
[data-testid="stMultiSelectTagsContainer"] span,
[data-testid="stMultiSelect"] span[data-tag],
[data-testid="stMultiSelect"] span[class*="e1kig3hy"],
[data-testid="stMultiSelect"] [class*="e1kig3hy3"],
div[data-baseweb="select"] [data-baseweb="tag"],
div[data-baseweb="tag"],
span[data-baseweb="tag"],
[data-testid="stMultiSelect"] [data-baseweb="tag"],
[data-testid="stMultiSelect"] span[data-baseweb="tag"] {
    background-color: #F1F5F9 !important;
    background: #F1F5F9 !important;
    color: #1E293B !important;
    border: 1px solid #CBD5E1 !important;
    border-radius: 6px !important;
    padding: 2px 8px !important;
    margin: 2px 4px 2px 0 !important;
    box-shadow: none !important;
    height: auto !important;
    min-height: 26px !important;
    display: inline-flex !important;
    align-items: center !important;
}

/* Texto del chip / pastilla */
span[data-tag] span,
span[data-tag] div,
span[data-tag] *,
span[data-tag-index] *,
span[class*="e1kig3hy"] *,
[data-testid="stMultiSelectTagsContainer"] span *,
[data-testid="stMultiSelect"] span[data-tag] *,
[data-testid="stMultiSelect"] [class*="e1kig3hy3"] *,
div[data-baseweb="tag"] span,
span[data-baseweb="tag"] span,
[data-testid="stMultiSelect"] [data-baseweb="tag"] span {
    color: #1E293B !important;
    font-size: 0.82rem !important;
    font-weight: 600 !important;
    line-height: 1.2 !important;
}

/* Botón cerrar / eliminar (X) del chip */
span[data-tag] button,
span[data-tag] svg,
[data-testid="stMultiSelectTagsContainer"] button,
div[data-baseweb="tag"] [role="button"],
div[data-baseweb="tag"] button,
div[data-baseweb="tag"] svg,
span[data-baseweb="tag"] [role="button"],
span[data-baseweb="tag"] button,
span[data-baseweb="tag"] svg {
    color: #64748B !important;
    fill: #64748B !important;
    margin-left: 6px !important;
    border: none !important;
    background: transparent !important;
    border-radius: 4px !important;
    padding: 1px !important;
    width: 14px !important;
    height: 14px !important;
    cursor: pointer !important;
    transition: all 0.15s ease !important;
}

span[data-tag] button:hover,
span[data-tag] button:hover svg,
span[data-tag-index] button:hover,
span[class*="e1kig3hy"] button:hover,
[data-testid="stMultiSelectTagsContainer"] button:hover,
div[data-baseweb="tag"] [role="button"]:hover,
div[data-baseweb="tag"] button:hover,
span[data-baseweb="tag"] [role="button"]:hover,
span[data-baseweb="tag"] button:hover {
    color: #DC2626 !important;
    fill: #DC2626 !important;
    background-color: #FEE2E2 !important;
}

/* Menú desplegable flotante (Popover de opciones) */
div[data-baseweb="popover"],
div[data-baseweb="menu"],
ul[role="listbox"] {
    border-radius: 8px !important;
    border: 1px solid #E2E8F0 !important;
    box-shadow: 0 10px 25px -5px rgba(0, 0, 0, 0.1), 0 8px 10px -6px rgba(0, 0, 0, 0.06) !important;
    background-color: #FFFFFF !important;
    padding: 4px !important;
}

li[role="option"] {
    border-radius: 6px !important;
    padding: 8px 12px !important;
    font-size: 0.86rem !important;
    color: #1E293B !important;
    margin: 2px 0 !important;
}

li[role="option"]:hover,
li[role="option"][aria-selected="true"] {
    background-color: #F1F5F9 !important;
    color: #0057D2 !important;
    font-weight: 600 !important;
}

/* Botón de ayuda/tooltip discreto */
div[data-testid="stTooltipIcon"] button {
    border: none !important;
    background: transparent !important;
    padding: 0 !important;
    margin: 0 !important;
    min-height: unset !important;
    height: auto !important;
    width: auto !important;
    box-shadow: none !important;
    color: #94A3B8 !important;
}

div[data-testid="stTooltipIcon"] button:hover {
    color: #0057D2 !important;
    background: transparent !important;
    border: none !important;
}

div[data-testid="stTooltipIcon"] svg {
    width: 15px !important;
    height: 15px !important;
}



/* D. Insignias / Badges (.sap-badge) */

.sap-badge {

    display: inline-flex !important;

    align-items: center !important;

    padding: 0.2rem 0.65rem !important;

    border-radius: 4px !important;

    font-size: 0.78rem !important;

    font-weight: 700 !important;

    text-transform: uppercase !important;

    letter-spacing: 0.03em !important;

    line-height: 1.25 !important;

}



.sap-badge-info {

    background-color: #E8F1FF !important;

    color: var(--sap-brand-primary) !important;

    border: 1px solid #BFDBFE !important;

}



.sap-badge-ok {

    background-color: var(--sap-status-ok-bg) !important;

    color: var(--sap-status-ok-text) !important;

    border: 1px solid var(--sap-status-ok-border) !important;

}



.sap-badge-warn {

    background-color: var(--sap-status-warn-bg) !important;

    color: var(--sap-status-warn-text) !important;

    border: 1px solid var(--sap-status-warn-border) !important;

}



.sap-badge-err {

    background-color: var(--sap-status-err-bg) !important;

    color: var(--sap-status-err-text) !important;

    border: 1px solid var(--sap-status-err-border) !important;

}



/* E. Pestañas (.auth-tabs / .gov-tabs y st.tabs) */

div[data-testid="stTabs"] {

    background: transparent !important;

    margin-top: 14px !important;

    margin-bottom: 22px !important;

}



div[data-baseweb="tab-list"],

.auth-tabs,

.gov-tabs {

    background: var(--sap-bg-surface) !important;

    border: 1px solid var(--sap-border-subtle) !important;

    border-radius: 8px !important;

    padding: 4px 6px !important;

    box-shadow: var(--sap-shadow-card) !important;

    gap: 6px !important;

    display: flex !important;

    align-items: center !important;

    overflow-x: auto !important;

}



button[data-baseweb="tab"],

.auth-tabs button,

.gov-tabs button {

    min-height: 44px !important;

    background-color: var(--sap-bg-surface) !important;

    border: 1px solid var(--sap-border-subtle) !important;

    border-bottom: 3px solid transparent !important;

    border-radius: 6px !important;

    padding: 0.55rem 1.25rem !important;

    font-size: 0.90rem !important;

    font-weight: 600 !important;

    color: var(--sap-text-primary) !important;

    cursor: pointer !important;

    transition: all 0.15s ease-in-out !important;

    white-space: nowrap !important;

    display: inline-flex !important;

    align-items: center !important;

}



button[data-baseweb="tab"] p,

button[data-baseweb="tab"] span,

button[data-baseweb="tab"] div {

    color: var(--sap-text-primary) !important;

    font-weight: 600 !important;

}



button[data-baseweb="tab"]:hover,

.auth-tabs button:hover,

.gov-tabs button:hover {

    background-color: var(--sap-bg-subtle) !important;

    border-color: var(--sap-border-strong) !important;

    color: var(--sap-brand-primary) !important;

}



button[data-baseweb="tab"][aria-selected="true"],

button[data-baseweb="tab"].active,

.auth-tabs button.active,

.gov-tabs button.active {

    background-color: #F8FAFC !important;

    color: var(--sap-brand-primary) !important;

    border: 1px solid var(--sap-border-subtle) !important;

    border-bottom: 3px solid var(--sap-brand-primary) !important;

    box-shadow: 0 1px 3px rgba(0, 87, 210, 0.12) !important;

}



button[data-baseweb="tab"][aria-selected="true"] p,

button[data-baseweb="tab"][aria-selected="true"] span,

button[data-baseweb="tab"][aria-selected="true"] div,

button[data-baseweb="tab"][aria-selected="true"] * {

    color: var(--sap-brand-primary) !important;

    font-weight: 700 !important;

}



div[data-baseweb="tab-highlight"],

div[data-baseweb="tab-border"] {

    display: none !important;

}



/* F. Alertas Semánticas Accesibles */

/* Éxito (Verde) */

.sap-alert-success,

div[data-testid="stAlert"][kind="success"],

div[data-testid="stAlert"]:has(svg[data-testid="stAlertSuccessIcon"]),

div[data-testid="stAlert"]:has([data-testid="stAlertContentSuccess"]) {

    border-left: 5px solid #15803D !important;

    background-color: #DCFCE7 !important;

    color: #14532D !important;

    padding: 0.9rem 1.2rem !important;

    border-radius: 6px !important;

    font-weight: 700 !important;

    box-shadow: 0 1px 2px rgba(0, 0, 0, 0.04) !important;

    border-top: 1px solid #BBF7D0 !important;

    border-right: 1px solid #BBF7D0 !important;

    border-bottom: 1px solid #BBF7D0 !important;

}



.sap-alert-success *,

div[data-testid="stAlert"]:has(svg[data-testid="stAlertSuccessIcon"]) * {

    color: #14532D !important;

    font-weight: 600 !important;

}



/* Error (Rojo) */

.sap-alert-error,

div[data-testid="stAlert"][kind="error"],

div[data-testid="stAlert"]:has(svg[data-testid="stAlertErrorIcon"]),

div[data-testid="stAlert"]:has([data-testid="stAlertContentError"]) {

    border-left: 5px solid #B91C1C !important;

    background-color: #FEE2E2 !important;

    color: #7F1D1D !important;

    padding: 0.9rem 1.2rem !important;

    border-radius: 6px !important;

    font-weight: 700 !important;

    box-shadow: 0 1px 2px rgba(0, 0, 0, 0.04) !important;

    border-top: 1px solid #FECACA !important;

    border-right: 1px solid #FECACA !important;

    border-bottom: 1px solid #FECACA !important;

}



.sap-alert-error *,

div[data-testid="stAlert"]:has(svg[data-testid="stAlertErrorIcon"]) * {

    color: #7F1D1D !important;

    font-weight: 600 !important;

}



/* Aviso / Offline (Ámbar) */

.sap-alert-warning,

div[data-testid="stAlert"][kind="warning"],

div[data-testid="stAlert"]:has(svg[data-testid="stAlertWarningIcon"]),

div[data-testid="stAlert"]:has([data-testid="stAlertContentWarning"]) {

    border-left: 4px solid #E76500 !important;

    background-color: #FFF8E6 !important;

    color: #7A4100 !important;

    padding: 0.9rem 1.2rem !important;

    border-radius: 6px !important;

    font-weight: 600 !important;

    box-shadow: 0 1px 2px rgba(0, 0, 0, 0.04) !important;

    border-top: 1px solid #FED7AA !important;

    border-right: 1px solid #FED7AA !important;

    border-bottom: 1px solid #FED7AA !important;

}



.sap-alert-warning *,

div[data-testid="stAlert"]:has(svg[data-testid="stAlertWarningIcon"]) * {

    color: #7A4100 !important;

    font-weight: 600 !important;

}



/* Informativo (Azul) */

.sap-alert-info,

div[data-testid="stAlert"][kind="info"],

div[data-testid="stAlert"]:has(svg[data-testid="stAlertInfoIcon"]),

div[data-testid="stAlert"]:has([data-testid="stAlertContentInfo"]) {

    border-left: 4px solid var(--sap-brand-primary) !important;

    background-color: #E8F1FF !important;

    color: var(--sap-text-primary) !important;

    padding: 0.9rem 1.2rem !important;

    border-radius: 6px !important;

    font-weight: 600 !important;

    box-shadow: 0 1px 2px rgba(0, 0, 0, 0.04) !important;

    border-top: 1px solid #BFDBFE !important;

    border-right: 1px solid #BFDBFE !important;

    border-bottom: 1px solid #BFDBFE !important;

}



.sap-alert-info *,

div[data-testid="stAlert"]:has(svg[data-testid="stAlertInfoIcon"]) * {

    color: var(--sap-text-primary) !important;

}



/* G. Barra Lateral / Sidebar (Limpio, Sobrio, Accesible 44px) */

section[data-testid="stSidebar"],

section[data-testid="stSidebar"] > div {

    background-color: var(--sap-shell-bg) !important;

    border-right: 1px solid rgba(255, 255, 255, 0.1) !important;

}



section[data-testid="stSidebar"] h1, 

section[data-testid="stSidebar"] h2, 

section[data-testid="stSidebar"] h3 {

    color: #FFFFFF !important;

    font-size: 1.05rem !important;

    font-weight: 700 !important;

    letter-spacing: 0.04em !important;

    text-transform: uppercase !important;

    border-bottom: 1px solid rgba(255, 255, 255, 0.15) !important;

    padding-bottom: 8px !important;

    margin-bottom: 14px !important;

}



section[data-testid="stSidebar"] p,

section[data-testid="stSidebar"] span {

    color: #CBD5E1 !important;

}



section[data-testid="stSidebar"] div[data-testid="stRadio"] label {

    min-height: 44px !important;

    color: #CBD5E1 !important;

    padding: 10px 14px !important;

    border-radius: 6px !important;

    font-size: 0.90rem !important;

    font-weight: 500 !important;

    transition: all 0.15s ease !important;

    margin-bottom: 3px !important;

    cursor: pointer !important;

    display: flex !important;

    align-items: center !important;

}



section[data-testid="stSidebar"] div[data-testid="stRadio"] label:hover {

    background-color: rgba(255, 255, 255, 0.08) !important;

    color: #FFFFFF !important;

}



section[data-testid="stSidebar"] div[data-testid="stRadio"] label:has([aria-checked="true"]) {

    background-color: #23374D !important;

    border-left: 4px solid var(--sap-brand-primary) !important;

}



section[data-testid="stSidebar"] div[data-testid="stRadio"] label:has([aria-checked="true"]) p,

section[data-testid="stSidebar"] div[data-testid="stRadio"] label:has([aria-checked="true"]) span {

    color: #FFFFFF !important;

    font-weight: 700 !important;

}



/* H. Tablas, DataFrames y Editores (Unificado SAP Fiori Horizon) */

div[data-testid="stDataFrame"], 
div[data-testid="stDataEditor"], 
div[data-testid="stTable"] {
    background: #FFFFFF !important;
    border: 1px solid #D5DADD !important;
    border-radius: 8px !important;
    box-shadow: 0 1px 3px rgba(0,0,0,0.05) !important;
    overflow: hidden !important;
    margin-bottom: 14px !important;
}

div[data-testid="stDataFrame"] th,
div[data-testid="stDataEditor"] th,
div[data-testid="stDataFrame"] div[role="columnheader"],
div[data-testid="stDataEditor"] div[role="columnheader"],
div[data-testid="stDataFrame"] div[role="columnheader"] span,
div[data-testid="stDataEditor"] div[role="columnheader"] span {
    font-weight: 700 !important;
    color: #0F172A !important;
    background-color: #F1F5F9 !important;
}

div[data-testid="stTable"] table {
    width: 100% !important;
    border-collapse: collapse !important;
}

div[data-testid="stTable"] th {
    background: #F1F5F9 !important;
    color: #0F172A !important;
    font-weight: 700 !important;
    border-bottom: 2px solid #CBD5E1 !important;
    padding: 10px 14px !important;
    font-size: 0.85rem !important;
}

div[data-testid="stTable"] td {
    padding: 8px 12px !important;
    border-bottom: 1px solid #E2E8F0 !important;
    font-size: 0.84rem !important;
}

/* ====================================================================
   SISTEMA DE TABLAS EJECUTIVAS CORPORATIVAS (SAP FIORI HORIZON)
   ==================================================================== */
.fiori-table-container {
    overflow: auto;
    overscroll-behavior: contain;
    border: 1px solid #D5DADD;
    border-radius: 8px;
    background: #FFFFFF;
    box-shadow: 0 1px 3px rgba(0,0,0,0.05);
    margin-bottom: 14px;
}

.fiori-table {
    width: 100%;
    border-collapse: collapse;
    font-family: '72', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
    font-size: 0.84rem;
}

.fiori-table thead tr {
    background: #F1F5F9;
    border-bottom: 2px solid #CBD5E1;
    position: sticky;
    top: 0;
    z-index: 10;
}

.fiori-table th {
    padding: 10px 12px;
    font-weight: 700;
    color: #0F172A;
    white-space: nowrap;
    border-right: 1px solid #E2E8F0;
    background: #F1F5F9;
}

.fiori-table th.th-total {
    background-color: #E2E8F0 !important;
    font-weight: 800 !important;
    color: #0F172A !important;
}

.fiori-table tbody tr {
    border-bottom: 1px solid #E2E8F0;
}

.fiori-table tbody tr:nth-child(even) {
    background-color: #F8FAFC;
}

.fiori-table tbody tr:hover {
    background-color: #EDF2F7;
}

.fiori-table td {
    padding: 8px 12px;
    white-space: nowrap;
    border-right: 1px solid #E2E8F0;
}

.fiori-table td.td-num {
    text-align: right;
    font-family: Consolas, 'Liberation Mono', Menlo, Courier, monospace;
}

.fiori-table td.td-meta {
    font-weight: 600;
    color: #1E293B;
}

.fiori-table td.td-total-col {
    background-color: #F8FAFC;
    font-weight: 800;
    color: #0F172A;
    text-align: right;
    font-family: Consolas, 'Liberation Mono', Menlo, Courier, monospace;
}

.fiori-table tr.tr-total-general {
    background: #EEF2F6 !important;
    border-top: 2px solid #CBD5E1 !important;
    position: sticky;
    bottom: 0;
    z-index: 8;
}

.fiori-table tr.tr-total-general td {
    font-weight: 800 !important;
    color: #0F172A !important;
}

.fiori-table tr.tr-total-general td.td-total-col {
    background-color: #E2E8F0 !important;
    font-weight: 900 !important;
}


/* ====================================================================
   SAP FIORI LAUNCHPAD, SPACES, TILES & FLOORPLANS (IBP S&OP)
   ==================================================================== */
.fiori-shellbar {
    background: linear-gradient(90deg, #162330 0%, #1D2D3E 100%) !important;
    color: #FFFFFF !important;
    display: flex !important;
    align-items: center !important;
    justify-content: space-between !important;
    padding: 0.65rem 1.4rem !important;
    border-radius: 6px !important;
    box-shadow: 0 2px 6px rgba(19, 30, 41, 0.22) !important;
    margin-bottom: 0.55rem !important;
    border-bottom: 2px solid #0057D2 !important;
}

.fiori-shell-left {
    display: flex !important;
    align-items: center !important;
    gap: 10px !important;
}

.fiori-logo-box {
    background: #0057D2 !important;
    color: #FFFFFF !important;
    font-weight: 800 !important;
    font-size: 0.85rem !important;
    padding: 4px 9px !important;
    border-radius: 4px !important;
    letter-spacing: 0.05em !important;
}

.fiori-brand-divider {
    width: 1px !important;
    height: 24px !important;
    background: rgba(255, 255, 255, 0.24) !important;
}

.fiori-brand-titles {
    display: flex !important;
    flex-direction: column !important;
}

.fiori-brand-main {
    color: #FFFFFF !important;
    font-weight: 700 !important;
    font-size: 0.98rem !important;
    line-height: 1.15 !important;
}

.fiori-brand-sub {
    color: #93C5FD !important;
    font-size: 0.76rem !important;
    font-weight: 600 !important;
}

.fiori-shell-center {
    display: flex !important;
    align-items: center !important;
    gap: 10px !important;
}

.fiori-env-pill {
    background: rgba(255, 255, 255, 0.12) !important;
    color: #F8FAFC !important;
    font-size: 0.78rem !important;
    font-weight: 600 !important;
    padding: 4px 10px !important;
    border-radius: 999px !important;
    border: 1px solid rgba(255, 255, 255, 0.18) !important;
}

.fiori-shell-right {
    display: flex !important;
    align-items: center !important;
    gap: 12px !important;
}

.fiori-me-area {
    display: flex !important;
    align-items: center !important;
    gap: 8px !important;
}

.fiori-avatar {
    width: 30px !important;
    height: 30px !important;
    border-radius: 50% !important;
    background: #106333 !important;
    color: #FFFFFF !important;
    font-size: 0.75rem !important;
    font-weight: 800 !important;
    display: flex !important;
    align-items: center !important;
    justify-content: center !important;
    border: 1.5px solid #FFFFFF !important;
}

.fiori-me-text {
    display: flex !important;
    flex-direction: column !important;
}

.fiori-me-name {
    color: #FFFFFF !important;
    font-size: 0.80rem !important;
    font-weight: 700 !important;
    line-height: 1.1 !important;
}

.fiori-me-role {
    color: #CBD5E1 !important;
    font-size: 0.70rem !important;
}

/* App Header & Variant Management */
.fiori-app-header-box {
    background: #FFFFFF !important;
    border: 1px solid var(--sap-border-subtle) !important;
    border-left: 4px solid #0057D2 !important;
    border-radius: 6px !important;
    padding: 0.85rem 1.25rem !important;
    margin: 0.35rem 0 0.55rem 0 !important;
    box-shadow: var(--sap-shadow-card) !important;
}

.fiori-app-header-top {
    display: flex !important;
    align-items: flex-start !important;
    justify-content: space-between !important;
    gap: 12px !important;
}

.fiori-app-breadcrumb {
    font-size: 0.74rem !important;
    font-weight: 700 !important;
    text-transform: uppercase !important;
    letter-spacing: 0.04em !important;
    color: #475569 !important;
    margin-bottom: 2px !important;
}

.fiori-fp-tag {
    color: #0057D2 !important;
    background: #EFF6FF !important;
    padding: 2px 7px !important;
    border-radius: 4px !important;
    border: 1px solid #BFDBFE !important;
}

.fiori-app-title {
    font-size: 1.32rem !important;
    font-weight: 800 !important;
    color: #131E29 !important;
    margin: 0 0 2px 0 !important;
}

.fiori-app-subtitle {
    font-size: 0.86rem !important;
    color: #475569 !important;
    margin: 0 !important;
}

/* Launchpad Hero & KPI/Microchart Tiles */
.fiori-launchpad-hero {
    background: linear-gradient(135deg, #FFFFFF 0%, #EFF6FF 100%) !important;
    border: 1px solid #BFDBFE !important;
    border-left: 5px solid #0057D2 !important;
    border-radius: 8px !important;
    padding: 1rem 1.35rem !important;
    margin-bottom: 0.85rem !important;
}

.fiori-hero-kicker {
    font-size: 0.73rem !important;
    font-weight: 800 !important;
    color: #0057D2 !important;
    letter-spacing: 0.05em !important;
}

.fiori-hero-title {
    font-size: 1.25rem !important;
    font-weight: 800 !important;
    color: #131E29 !important;
    margin: 2px 0 4px 0 !important;
}

.fiori-hero-desc {
    font-size: 0.85rem !important;
    color: #475569 !important;
    margin: 0 !important;
}

.fiori-kpi-tile {
    background: #FFFFFF !important;
    border: 1px solid #D5DADD !important;
    border-top: 3px solid #0057D2 !important;
    border-radius: 8px !important;
    padding: 0.75rem 0.85rem !important;
    min-height: 162px !important;
    display: flex !important;
    flex-direction: column !important;
    justify-content: space-between !important;
    box-shadow: 0 1px 3px rgba(19, 30, 41, 0.08) !important;
    margin-bottom: 0.3rem !important;
    transition: transform 0.15s ease, box-shadow 0.15s ease !important;
}

.fiori-kpi-tile:hover {
    transform: translateY(-2px) !important;
    box-shadow: 0 4px 10px rgba(0, 87, 210, 0.15) !important;
    border-color: #0057D2 !important;
}

.fiori-tile-title {
    font-size: 0.88rem !important;
    font-weight: 700 !important;
    color: #131E29 !important;
    line-height: 1.2 !important;
}

.fiori-tile-subtitle {
    font-size: 0.72rem !important;
    font-weight: 600 !important;
    color: #0057D2 !important;
    margin-top: 2px !important;
}

.fiori-tile-kpi-row {
    display: flex !important;
    align-items: baseline !important;
    gap: 5px !important;
    margin: 6px 0 2px 0 !important;
}

.fiori-tile-kpi-val {
    font-size: 1.38rem !important;
    font-weight: 800 !important;
    color: #131E29 !important;
}

.fiori-tile-kpi-unit {
    font-size: 0.72rem !important;
    font-weight: 600 !important;
    color: #475569 !important;
}

.fiori-tile-microchart {
    margin: 2px 0 !important;
}

.fiori-tile-footer {
    font-size: 0.71rem !important;
    color: #475569 !important;
    border-top: 1px solid #EDF0F2 !important;
    padding-top: 4px !important;
}

/* OVP Cards & List Card */
.fiori-card-hdr {
    border-bottom: 1px solid #EDF0F2 !important;
    padding-bottom: 6px !important;
    margin-bottom: 8px !important;
}

.fiori-card-tag {
    font-size: 0.68rem !important;
    font-weight: 800 !important;
    color: #0057D2 !important;
    background: #EFF6FF !important;
    padding: 2px 6px !important;
    border-radius: 4px !important;
}

.fiori-card-title {
    font-size: 0.96rem !important;
    font-weight: 700 !important;
    color: #131E29 !important;
    margin-top: 3px !important;
}

.fiori-card-sub {
    font-size: 0.76rem !important;
    color: #475569 !important;
}

.fiori-list-item {
    padding: 5px 0 !important;
    border-bottom: 1px dashed #E2E8F0 !important;
}

.fiori-list-row-top {
    display: flex !important;
    justify-content: space-between !important;
    font-size: 0.80rem !important;
    margin-bottom: 3px !important;
}

.fiori-list-sku {
    font-weight: 700 !important;
    color: #131E29 !important;
}

.fiori-list-val {
    font-weight: 700 !important;
    color: #0057D2 !important;
}

.fiori-list-bar-bg {
    width: 100% !important;
    height: 6px !important;
    background: #E2E8F0 !important;
    border-radius: 999px !important;
    overflow: hidden !important;
}

.fiori-list-bar-fill {
    height: 100% !important;
    background: linear-gradient(90deg, #0057D2 0%, #106333 100%) !important;
    border-radius: 999px !important;
}

/* Floating Footer Toolbar */
.fiori-footer-banner {
    background: #1D2D3E !important;
    color: #FFFFFF !important;
    padding: 0.5rem 1rem !important;
    border-radius: 6px !important;
    display: flex !important;
    justify-content: space-between !important;
    align-items: center !important;
    margin: 0.75rem 0 0.35rem 0 !important;
    font-size: 0.82rem !important;
}

.fiori-footer-status {
    color: #F8FAFC !important;
}

.fiori-footer-hint {
    color: #93C5FD !important;
    font-size: 0.74rem !important;
    font-weight: 600 !important;
}
\n
   CABEZOTE SUPERIOR INTEGRADO Y FIJO AL HACER SCROLL (UNIFIED SHELLBAR)
   Aprovecha el cabezote azul corporativo y mantiene visible el header
   ==================================================================== */

/* Contenedor principal: dejar espacio exacto para el cabezote fijo superior */
.main .block-container,
[data-testid="stAppViewContainer"] .block-container,
.stMainBlockContainer {
    padding-top: 3.6rem !important;
    padding-bottom: 0.1rem !important;
    max-width: 100% !important;
}

/* Optimización de pestañas sin espacio muerto ni scroll parásito */
div[data-testid="stTabs"] {
    margin-top: 2px !important;
}

div[data-testid="stTabs"] [data-baseweb="tab-list"] {
    gap: 6px !important;
    margin-bottom: 4px !important;
    padding-bottom: 2px !important;
}

div[data-testid="stTabs"] [data-baseweb="tab-panel"] {
    padding-top: 4px !important;
    padding-bottom: 0px !important;
}

.stMainBlockContainer div[data-testid="stVerticalBlock"] > div.element-container {
    margin-bottom: 0.35rem !important;
}

footer {
    display: none !important;
    visibility: hidden !important;
    height: 0px !important;
    padding: 0 !important;
    margin: 0 !important;
}

/* Cabezote Fijo Superior: Se posiciona exactamente dentro del cabezote azul superior (top: 0)
   permanece 100% fijo cuando la página se desplaza (scroll) */
.fiori-unified-shell-banner {
    position: fixed !important;
    top: 0 !important;
    left: 0 !important;
    right: 0 !important;
    width: 100% !important;
    height: 3.6rem !important;
    z-index: 999999 !important;
    background: transparent !important;
    padding: 0 4.5rem 0 3.8rem !important;
    margin: 0 !important;
    display: flex !important;
    justify-content: space-between !important;
    align-items: center !important;
    gap: 16px !important;
    box-sizing: border-box !important;
    pointer-events: none !important;
}

.fiori-unified-shell-banner * {
    pointer-events: auto !important;
}

/* Cuando el sidebar de Streamlit está expandido (ancho ~21rem / 336px) */
[data-testid="stSidebar"][aria-expanded="true"] ~ [data-testid="stMain"] .fiori-unified-shell-banner,
[data-testid="stAppViewContainer"]:has([data-testid="stSidebar"][aria-expanded="true"]) .fiori-unified-shell-banner {
    left: 21rem !important;
    width: calc(100% - 21rem) !important;
    padding-left: 1.5rem !important;
}

.fiori-shell-content-left {
    display: flex !important;
    flex-direction: column !important;
    gap: 2px !important;
    min-width: 0 !important;
    flex: 1 1 auto !important;
}

.fiori-shell-breadcrumb {
    font-size: 0.68rem !important;
    font-weight: 700 !important;
    text-transform: uppercase !important;
    letter-spacing: 0.06em !important;
    color: #94A3B8 !important;
    line-height: 1 !important;
}

.fiori-shell-title-row {
    display: flex !important;
    align-items: center !important;
    gap: 8px !important;
    flex-wrap: wrap !important;
}

.fiori-shell-page-title {
    font-size: 1.22rem !important;
    font-weight: 800 !important;
    color: #FFFFFF !important;
    letter-spacing: -0.01em !important;
    line-height: 1.2 !important;
}

.fiori-shell-subtitle-sep {
    color: #64748B !important;
    font-size: 0.90rem !important;
}

.fiori-shell-subtitle-text {
    font-size: 0.82rem !important;
    color: #CBD5E1 !important;
    line-height: 1.2 !important;
    white-space: nowrap !important;
    overflow: hidden !important;
    text-overflow: ellipsis !important;
    max-width: 600px !important;
}

.fiori-shell-content-right {
    display: flex !important;
    align-items: center !important;
    gap: 8px !important;
    flex-shrink: 0 !important;
}

.fiori-shell-week-badge {
    background-color: rgba(0, 87, 210, 0.25) !important;
    color: #93C5FD !important;
    border: 1px solid rgba(147, 197, 253, 0.4) !important;
    font-weight: 600 !important;
    font-size: 0.76rem !important;
    padding: 3px 9px !important;
    border-radius: 4px !important;
}

.fiori-shell-status-badge {
    font-weight: 600 !important;
    font-size: 0.76rem !important;
    padding: 3px 9px !important;
    border-radius: 4px !important;
}

/* ====================================================================
   RESPONSIVIDAD Y BREAKPOINTS (MÓVIL, TABLET, ESCRITORIO)
   ==================================================================== */

/* Dispositivos Móviles (≤ 640px) */
@media screen and (max-width: 640px) {
    div[data-testid="stHorizontalBlock"] {
        flex-direction: column !important;
        gap: 0.75rem !important;
    }
    div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"] {
        width: 100% !important;
        flex: 1 1 100% !important;
        min-width: 100% !important;
    }
    .fiori-unified-shell-banner {
        padding: 0 0.85rem !important;
        height: auto !important;
        min-height: 3.6rem !important;
    }
    .fiori-shell-subtitle-text, .fiori-shell-subtitle-sep {
        display: none !important;
    }
    .fiori-shell-page-title {
        font-size: 0.95rem !important;
    }
    .fiori-shell-content-right {
        gap: 4px !important;
    }
    .fiori-shell-week-badge, .fiori-shell-status-badge {
        font-size: 0.68rem !important;
        padding: 2px 6px !important;
    }
    div[data-testid="stVerticalBlockBorderWrapper"] {
        padding: 0.85rem !important;
    }
    /* El sidebar en móvil es un drawer sobrepuesto; no desplazar el shellbar */
    [data-testid="stSidebar"][aria-expanded="true"] ~ [data-testid="stMain"] .fiori-unified-shell-banner,
    [data-testid="stAppViewContainer"]:has([data-testid="stSidebar"][aria-expanded="true"]) .fiori-unified-shell-banner {
        left: 0 !important;
        width: 100% !important;
        padding-left: 0.85rem !important;
    }
}

/* Tablets e iPads (641px a 1024px) */
@media screen and (min-width: 641px) and (max-width: 1024px) {
    div[data-testid="stHorizontalBlock"] {
        flex-wrap: wrap !important;
        gap: 1rem !important;
    }
    div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"] {
        flex: 1 1 calc(50% - 0.75rem) !important;
        min-width: calc(50% - 0.75rem) !important;
    }
    .fiori-unified-shell-banner {
        padding: 0 1.5rem !important;
    }
    .fiori-shell-page-title {
        font-size: 1.05rem !important;
    }
    .fiori-shell-subtitle-text {
        max-width: 280px !important;
    }
}

/* Escritorio (≥ 1025px) */
@media screen and (min-width: 1025px) {
    div[data-testid="stHorizontalBlock"] {
        flex-wrap: nowrap !important;
    }
}

\n</style>


"""



# Configurar Tema Oficial SAP Fiori Horizon en Altair

try:

    @alt.theme.register('sap_horizon', enable=True)

    def _tema_altair_sap_horizon():

        return alt.theme.ThemeConfig({

            'config': {

                'background': '#FFFFFF',

                'view': {

                    'stroke': 'transparent',

                    'fill': '#FFFFFF'

                },

                'title': {

                    'color': '#131E29',

                    'fontSize': 14,

                    'fontWeight': 700,

                    'font': "'72', 'Segoe UI', sans-serif"

                },

                'axis': {

                    'domainColor': '#D5DADD',

                    'gridColor': '#EDF0F2',

                    'labelColor': '#475569',

                    'titleColor': '#131E29',

                    'tickColor': '#D5DADD'

                },

                'legend': {

                    'labelColor': '#131E29',

                    'titleColor': '#131E29'

                },

                'range': {

                    'category': [

                        '#0057D2',  # Demanda / Plan Maestro (Azul SAP)

                        '#106333',  # Oferta de Cosecha / Campo (Verde Acento)

                        '#7A4100',  # Enraizamiento (Ámbar)

                        '#7C3AED',  # Siembras (Púrpura)

                        '#0284C7',  # Capacidad (Celeste)

                        '#A61C1C',  # Techo Físico (Rojo Alerta)

                        '#475569'   # Línea Base Neutra (Gris)

                    ]

                }

            }

        })

except Exception:

    pass



def aplicar_tema_invernadero_industrial():

    """Inyecta el Sistema de Diseño SAP Fiori Horizon en la aplicación Streamlit."""

    st.html(CSS_SOP_PROFESIONAL)



# Alias de compatibilidad

aplicar_tema_sop_ejecutivo = aplicar_tema_invernadero_industrial



def estilizar_figura_plotly(fig):

    """

    Aplica el estándar visual SAP Fiori Horizon a figuras de Plotly:

    alto contraste WCAG AAA, lienzo blanco y paleta oficial.

    """

    fig.update_layout(

        paper_bgcolor='#FFFFFF',

        plot_bgcolor='#FFFFFF',

        font=dict(color='#131E29', family="'72', 'Segoe UI', -apple-system, BlinkMacSystemFont, Roboto, sans-serif"),

        colorway=[

            '#0057D2',  # Plan Maestro / Demanda (Azul SAP Horizon)

            '#106333',  # ForeCast / Cosecha Viva (Verde Acento)

            '#7A4100',  # Propagación / Enraizamiento (Ámbar)

            '#7C3AED',  # Siembras en Campo (Púrpura)

            '#0284C7',  # Capacidad (Celeste)

            '#A61C1C',  # Capacidad Máxima / Techo (Rojo)

            '#475569'   # Línea Base Histórica (Gris Pizarra)

        ],

        xaxis=dict(

            gridcolor='#EDF0F2',

            zerolinecolor='#D5DADD',

            tickfont=dict(color='#475569', size=11),

            title_font=dict(color='#131E29', size=12, family="'72', 'Segoe UI', sans-serif")

        ),

        yaxis=dict(

            gridcolor='#EDF0F2',

            zerolinecolor='#D5DADD',

            tickfont=dict(color='#475569', size=11),

            title_font=dict(color='#131E29', size=12, family="'72', 'Segoe UI', sans-serif")

        ),

        legend=dict(

            font=dict(color='#131E29', size=12),

            bgcolor='rgba(255, 255, 255, 0.95)',

            bordercolor='#D5DADD',

            borderwidth=1

        )

    )

    return fig



# Paleta oficial S&OP Profesional SAP Fiori Horizon

PALETA_INVERNADERO = {

    "fondo_app": "#F5F6F7",

    "fondo_panel": "#FFFFFF",

    "borde_metalico": "#D5DADD",

    "plan_demanda": "#0057D2",

    "forecast_oferta": "#106333",

    "enraizamiento": "#7A4100",

    "alerta_techo": "#A61C1C",

    "neutro": "#475569",

    "texto_titulos": "#131E29",

    "texto_cuerpo": "#131E29"

}



PALETA_EJECUTIVA = PALETA_INVERNADERO

PALETA_SAP = PALETA_INVERNADERO



def render_sap_shellbar(active_module: str = "Dashboard General", user_name: str = "Planificador Maestro", user_role: str = "Operaciones"):
    safe_module = sanitize_html(active_module)
    safe_name = sanitize_html(user_name)
    safe_role = sanitize_html(user_role)

    """

    Renderiza la Barra Superior Fija Institucional (Nivel 1: .sap-shellbar).

    """

    html = f"""

    <div class="sap-shellbar">

        <div class="sap-shellbar-left">

            <div class="sap-shellbar-logo">🌸</div>

            <div class="sap-shellbar-brand">

                <div class="sap-shellbar-title">Flores Corporativas S&OP</div>

                <div class="sap-shellbar-subtitle">Planeación Integrada de Suministros</div>

            </div>

        </div>

        <div class="sap-shellbar-center">

            <span class="sap-nav-item active">{safe_module}</span>

        </div>

        <div class="sap-shellbar-right">

            <div class="sap-user-badge">

                <span class="sap-user-name">{safe_name}</span>

                <span class="sap-user-role">{safe_role}</span>

            </div>

            <span class="sap-session-btn">● En Línea</span>

        </div>

    </div>

    """

    st.markdown(html, unsafe_allow_html=True)




def sanitize_html(text: str) -> str:
    """Sanitiza cadenas de texto para prevenir inyecciones HTML / XSS."""
    if text is None:
        return ""
    return html.escape(str(text))

def render_sap_page_header(breadcrumb: str, title: str, subtitle: str, actions_html: str = ""):

    """

    Renderiza el Encabezado de Vista Institucional (Nivel 2: .sap-page-header).

    """
    safe_bc = sanitize_html(breadcrumb)
    safe_tit = sanitize_html(title)
    safe_sub = sanitize_html(subtitle)

    actions_markup = f'<div class="sap-page-header-right">{actions_html}</div>' if actions_html else ''

    html = f"""

    <div class="sap-page-header">

        <div class="sap-page-header-inner">

            <div class="sap-page-header-left">

                <div class="sap-breadcrumb">{safe_bc}</div>

                <h1>{safe_tit}</h1>

                <p class="sap-page-header-subtitle">{safe_sub}</p>

            </div>

            {actions_markup}

        </div>

    </div>

    """

    st.markdown(html, unsafe_allow_html=True)



def render_sap_badge(texto: str, tipo: str = "info") -> str:

    """

    Genera el HTML para una insignia institucional (.sap-badge).

    Tipos: 'info' (azul), 'ok' (verde), 'warn' (ámbar), 'err' (rojo).

    """

    t = tipo.lower()

    clases = {

        "info": "sap-badge-info",

        "azul": "sap-badge-info",

        "ok": "sap-badge-ok",

        "verde": "sap-badge-ok",

        "warn": "sap-badge-warn",

        "amarillo": "sap-badge-warn",

        "ambar": "sap-badge-warn",

        "err": "sap-badge-err",

        "rojo": "sap-badge-err"

    }

    cls = clases.get(t, "sap-badge-info")

    return f'<span class="sap-badge {cls}">{sanitize_html(texto)}</span>'



# Alias de compatibilidad

badge_variedad = lambda nombre, tipo_color="azul": render_sap_badge(nombre, tipo_color)



def render_sap_alert(tipo: str, mensaje: str):

    """

    Renderiza una alerta semántica accesible institucional.

    Tipos: 'success' / 'ok', 'warning' / 'warn', 'error' / 'err', 'info'.

    """

    t = tipo.lower()

    if t in ["success", "ok", "verde"]:

        cls = "sap-alert-success"

        icon = "✓"

    elif t in ["error", "err", "rojo"]:

        cls = "sap-alert-error"

        icon = "✕"

    elif t in ["warning", "warn", "ambar", "amarillo"]:

        cls = "sap-alert-warning"

        icon = "⚠"

    else:

        cls = "sap-alert-info"

        icon = "ℹ"



    html = f"""

    <div class="{cls}" style="margin: 12px 0;">

        <span style="font-weight: 800; margin-right: 6px;">{icon}</span> {sanitize_html(mensaje)}

    </div>

    """

    st.markdown(html, unsafe_allow_html=True)


def render_fiori_table_html(
    df, 
    cols_order=None, 
    numeric_cols=None, 
    format_dict=None, 
    total_col="TOTAL", 
    total_row_val="TOTAL GENERAL", 
    total_row_col="Variedad", 
    max_height="520px", 
    meta_cols=None,
    highlight_dif=False,
    highlight_pct=False,
    progress_cols=None,
    column_styles=None,
    empty_msg="No hay datos para mostrar."
):
    """
    Renderiza una tabla ejecutiva de alta estética basada en SAP Fiori Horizon.
    - Encabezados fijados (sticky) con fondo #F1F5F9 y fuente en negrita (700).
    - Fila de TOTAL GENERAL fijada al fondo con estilo reforzado (800) y borde contrastante.
    - Columna de TOTAL destacada con fondo sutil (#F8FAFC) y negrita (800).
    - Números formateados con coma de miles y tipografía monospace alineada a la derecha.
    - Metadatos (Flor, Color, Variedad, etc.) en negrita suave (600) alineados a la izquierda.
    - Soporte para column_styles (estilos personalizados por columna, ej. Corte de Luz en amarillo).
    - Soporte para etiquetas visuales Fiori en badges (ej. 🎯 Prog).
    """
    import pandas as pd
    if df is None or df.empty:
        st.info(empty_msg)
        return

    cols = list(cols_order) if cols_order else list(df.columns)
    
    if numeric_cols is None:
        numeric_cols = [c for c in cols if pd.api.types.is_numeric_dtype(df[c]) or c == total_col or str(c).startswith('202')]

    if meta_cols is None:
        meta_cols = [c for c in cols if c not in numeric_cols]

    html = []
    style_container = f'max-height: {max_height}; overscroll-behavior: contain;' if max_height else 'overscroll-behavior: contain;'
    html.append(f'<div class="fiori-table-container" style="{style_container}">')
    html.append('<table class="fiori-table">')
    
    # thead
    html.append('<thead><tr>')
    for c in cols:
        th_cls = "th-total" if c == total_col else ""
        th_extra = ""
        if column_styles and c in column_styles:
            cs = column_styles[c]
            th_extra = cs.get("th", cs) if isinstance(cs, dict) else cs

        if progress_cols and c in progress_cols:
            align = "text-align: center; min-width: 140px;"
        else:
            align = "text-align: right;" if c in numeric_cols else "text-align: left;"
        
        final_style = f"{align} {th_extra}".strip()
        html.append(f'<th class="{th_cls}" style="{final_style}">{c}</th>')
    html.append('</tr></thead><tbody>')

    # tbody
    for r_idx, (_, row) in enumerate(df.iterrows()):
        is_tot_row = False
        if total_row_col and total_row_col in row.index:
            row_col_str = str(row[total_row_col]).strip().upper()
            target_str = str(total_row_val).strip().upper() if total_row_val else "TOTAL"
            if row_col_str == target_str or row_col_str.startswith("TOTAL"):
                is_tot_row = True
        elif total_row_val:
            for val in row.values:
                val_str = str(val).strip().upper()
                if val_str == str(total_row_val).strip().upper() or val_str.startswith("TOTAL"):
                    is_tot_row = True
                    break

        tr_cls = "tr-total-general" if is_tot_row else ""
        html.append(f'<tr class="{tr_cls}">')
        
        for c in cols:
            val = row.get(c, "")
            is_tot_c = (c == total_col)
            
            td_extra = ""
            if column_styles and c in column_styles:
                cs = column_styles[c]
                td_extra = cs.get("td", cs) if isinstance(cs, dict) else cs
            
            if progress_cols and c in progress_cols:
                try:
                    pct = float(val) if pd.notna(val) else 0.0
                except Exception:
                    pct = 0.0
                pct_clamp = max(0.0, min(100.0, pct))
                if pct_clamp >= 99.5:
                    bar_col = '#DC2626'  # Rojo (Saturado / 100%)
                elif pct_clamp >= 95.0:
                    bar_col = '#EA580C'  # Naranja (Casi lleno)
                elif pct_clamp >= 80.0:
                    bar_col = '#047857'  # Verde (Rango optimo)
                elif pct_clamp > 0.0:
                    bar_col = '#0057D2'  # Azul (Holgura)
                else:
                    bar_col = '#94A3B8'  # Gris (0% / Libre)

                bar_html = (
                    f'<div style="display: flex; align-items: center; gap: 8px; width: 100%; min-width: 120px;">'
                    f'<div style="flex: 1; background-color: #EDF0F2; height: 8px; border-radius: 4px; overflow: hidden;">'
                    f'<div style="width: {pct_clamp:.1f}%; height: 100%; background-color: {bar_col}; border-radius: 4px;"></div>'
                    f'</div>'
                    f'<span style="font-weight: 700; font-size: 0.82rem; min-width: 44px; text-align: right; color: #1E293B;">{pct:.1f}%</span>'
                    f'</div>'
                )
                html.append(f'<td class="td-progress" style="min-width: 140px; {td_extra}">{bar_html}</td>')
            elif c in numeric_cols:
                td_cls = "td-total-col" if is_tot_c else "td-num"
                
                try:
                    num_v = float(val) if pd.notna(val) else 0.0
                    fmt = format_dict.get(c, "{:,.0f}") if format_dict else "{:,.0f}"
                    val_str = fmt.format(num_v)
                except Exception:
                    val_str = str(val)

                inline_style = td_extra
                if highlight_dif and ("Brecha" in c or "Diferencia" in c):
                    try:
                        n = float(val)
                        if n < -500:
                            inline_style += " color: #DC2626; font-weight: 700; background-color: #FEF2F2;"
                        elif n > 500:
                            inline_style += " color: #059669; font-weight: 700; background-color: #ECFDF5;"
                        else:
                            inline_style += " color: #64748B; font-weight: 600;"
                    except Exception:
                        pass
                elif highlight_pct and "%" in c:
                    try:
                        n = float(val)
                        col_c = '#047857' if n >= 95 else ('#D97706' if n >= 85 else '#DC2626')
                        inline_style += f" color: {col_c}; font-weight: 700;"
                    except Exception:
                        pass

                html.append(f'<td class="{td_cls}" style="{inline_style.strip()}">{val_str}</td>')
            else:
                td_cls = "td-meta"
                val_disp = str(val) if pd.notna(val) else ""
                if "🎯" in val_disp or "Prog" in val_disp:
                    badge_html = f'<span style="background-color: #EBF3FB; color: #0057D2; padding: 2px 8px; border-radius: 4px; font-weight: 700; font-size: 0.8rem; border: 1px solid #BFDBFE;">{val_disp}</span>'
                    html.append(f'<td class="{td_cls}" style="text-align: center; {td_extra}">{badge_html}</td>')
                else:
                    html.append(f'<td class="{td_cls}" style="{td_extra}">{val_disp}</td>')

        html.append('</tr>')

    html.append('</tbody></table></div>')
    st.markdown("".join(html), unsafe_allow_html=True)


def render_fiori_status_band(items: list, margin: str = "4px 0 10px 0"):
    """
    Renderiza una fila de mini-tarjetas ejecutivas Fiori Horizon compactas
    (estilo tarjeta individual) a partir de la lista de indicadores.
    Convierte automáticamente cadenas estructuradas con '<b>Label:</b> Valor'
    al estándar corporativo unificado de mini-tarjetas KPI Fiori Horizon,
    separando métricas principales de subtítulos/porcentajes y eliminando textos recortados.
    """
    if not items:
        return

    cards = []
    for item in items:
        item_str = str(item).strip()
        if "</b>" in item_str:
            parts = item_str.split("</b>", 1)
            raw_label = parts[0].replace("<b>", "").strip()
            title = raw_label.rstrip(":").strip()
            val_raw = parts[1].strip()

            # 1. Extraer subtexto en <small> primero si existe
            subtext = ""
            small_match = re.search(r"<small[^>]*>(.*?)</small>", val_raw, re.IGNORECASE)
            if small_match:
                subtext = small_match.group(1).strip("() ")
                val_raw = val_raw[:small_match.start()] + val_raw[small_match.end():]

            # 2. Extraer estilo/color del valor principal
            color_match = re.search(r"color:\s*([#A-Za-z0-9]+)", val_raw)
            custom_color = color_match.group(1) if color_match else None

            # 3. Limpiar tags html para valor de texto
            text_clean = re.sub(r"<[^>]+>", "", val_raw).strip()

            # 4. Paréntesis al final si no había subtext previo
            paren_match = re.search(r"\(([^)]+)\)\s*$", text_clean)
            if paren_match and not subtext:
                subtext = paren_match.group(1).strip()
                text_clean = text_clean[:paren_match.start()].strip()

            val_display = text_clean
            if custom_color:
                val_display = f'<span style="color: {custom_color}; font-weight: 700;">{html.escape(text_clean)}</span>'

            card = {
                "title": title,
                "value": val_display
            }
            if subtext:
                card["subtext"] = subtext
            cards.append(card)
        else:
            cards.append({
                "title": item_str,
                "value": ""
            })

    render_fiori_kpi_cards(cards, margin=margin)


def render_fiori_kpi_cards(cards: list, cols_count: int = None, margin: str = "4px 0 10px 0"):
    """
    Renderiza una fila de Mini-Tarjetas Ejecutivas Fiori Horizon compactas (~56px - 64px).
    Proporciona modularidad ordenada y limpia a modo de tarjetas individuales en un contenedor flexbox,
    con tipografía corporativa de alto impacto, micro-badges de estado y métricas directas,
    eliminando la saturación visual, las barras de progreso excesivas y los textos recortados.
    """
    if not cards:
        return

    cards_html = []
    for card in cards:
        title = html.escape(str(card.get('title', '')))
        raw_val = str(card.get('value', ''))
        # Preservar tags HTML seguros como <small> o <span> si ya vienen formateados
        val_html = raw_val if ("<" in raw_val and ">" in raw_val) else html.escape(raw_val)

        subval = card.get('subvalue', '')
        subval_html = f' <small style="font-size: 0.74rem; font-weight: 500; color: #64748B;">{html.escape(str(subval))}</small>' if subval else ''

        badge = card.get('badge')
        badge_html = ""
        if badge:
            b_color = card.get('badge_color', '#047857')
            b_bg = card.get('badge_bg', '#ECFDF5')
            badge_html = f'<span style="font-size: 0.68rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: {b_bg}; color: {b_color}; white-space: nowrap;">{html.escape(str(badge))}</span>'

        subtext = card.get('subtext', '')
        subtext_html = f'<div style="font-size: 0.70rem; color: #64748B; margin-top: 3px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; border-top: 1px solid #F1F5F9; padding-top: 2px; line-height: 1.2;">{html.escape(str(subtext))}</div>' if subtext else ''

        card_item = (
            f'<div style="flex: 1; min-width: 140px; background: #FFFFFF; border: 1px solid #CBD5E1; border-radius: 8px; padding: 7px 11px; min-height: 56px; box-sizing: border-box; display: flex; flex-direction: column; justify-content: center; box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);">'
            f'<div style="display: flex; justify-content: space-between; align-items: center; gap: 4px; margin-bottom: 2px;">'
            f'<span style="font-size: 0.74rem; font-weight: 600; color: #475569; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">{title}</span>'
            f'{badge_html}'
            f'</div>'
            f'<div style="font-size: 1.15rem; font-weight: 700; color: #0F172A; line-height: 1.2; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">'
            f'{val_html}{subval_html}'
            f'</div>'
            f'{subtext_html}'
            f'</div>'
        )
        cards_html.append(card_item)

    full_html = f'<div style="display: flex; gap: 10px; margin: {margin}; width: 100%; box-sizing: border-box; align-items: stretch; overflow-x: auto;">{"".join(cards_html)}</div>'
    st.markdown(full_html, unsafe_allow_html=True)

