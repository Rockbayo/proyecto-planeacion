"""
Módulo Central de Estilo IBCS (International Business Communication Standards) y Soporte Light/Dark Mode.
Provee variables CSS de alto contraste (WCAG AA/AAA), Icon Rail con tooltips flotantes,
Modo Sala de Juntas (Comité Ejecutivo) y estandarización semántica de gráficos Plotly.
"""

from typing import Optional, List, Dict, Any
import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go


# ==============================================================================
# 1. GESTIÓN DE ESTADO DE TEMA Y MODO SALA DE JUNTAS
# ==============================================================================

def get_current_theme() -> str:
    """Retorna 'light' o 'dark' según el tema activo en sesión."""
    return st.session_state.get("ui_theme", "light")


def is_dark_mode() -> bool:
    """Retorna True si el tema actual es Dark Mode."""
    return get_current_theme() == "dark"


def get_executive_focus_mode() -> bool:
    """Retorna True si el modo Comité / Sala de Juntas está activo."""
    return bool(st.session_state.get("modo_comite", False) or st.session_state.get("executive_focus_mode", False))


# Paleta Semántica IBCS Oficial
IBCS_COLORS = {
    "light": {
        "bg_canvas": "#F8FAFC",
        "bg_surface": "#FFFFFF",
        "bg_sidebar": "#FFFFFF",
        "text_primary": "#0F172A",
        "text_secondary": "#475569",
        "border_subtle": "#E2E8F0",
        "border_focus": "#0057D2",
        "card_shadow": "0 1px 3px rgba(15, 23, 42, 0.08)",
        "actual": "#2B5B84",        # Real / Oferta Vigente: Azul Acero Corporativo
        "plan": "#0F172A",          # Plan Maestro / Demanda: Carbón Grafito de alto contraste
        "forecast": "#2B5B84",      # Pronóstico / ML / Sobre-oferta: Azul Acero Corporativo
        "favorable": "#1F7A63",     # Óptimo (95%-105%) / Variación Favorable / Tramo 1: Verde Esmeralda Agronómico
        "unfavorable": "#B83B3B",   # Déficit (<95%) / Variación Desfavorable: Carmesí Ejecutivo Desaturado
        "sobreoferta": "#2B5B84",   # Sobre-oferta (>105%): Azul Acero Corporativo
        "tramo1": "#1F7A63",        # Tramo 1: Inventario Vivo en Suelo
        "tramo2": "#B45309",        # Tramo 2: Enraizamiento Ejecutado
        "tramo3": "#2B5B84",        # Tramo 3: Pedido Consolidado MVA
        "grid": "#E2E8F0",
        "neutral_bar": "#94A3B8"
    },
    "dark": {
        "bg_canvas": "#0B132B",
        "bg_surface": "#1C2541",
        "bg_sidebar": "#151E3F",
        "text_primary": "#F8FAFC",
        "text_secondary": "#94A3B8",
        "border_subtle": "#334155",
        "border_focus": "#60A5FA",
        "card_shadow": "0 2px 6px rgba(0, 0, 0, 0.40)",
        "actual": "#38BDF8",        # Real / Oferta Vigente
        "plan": "#94A3B8",          # Plan Maestro / Demanda
        "forecast": "#38BDF8",      # Pronóstico / ML
        "favorable": "#10B981",     # Variación Favorable (Verde sobrio Dark)
        "unfavorable": "#F43F5E",   # Variación Desfavorable (Carmesí Dark)
        "sobreoferta": "#38BDF8",   # Sobre-oferta
        "tramo1": "#10B981",
        "tramo2": "#F59E0B",
        "tramo3": "#38BDF8",
        "grid": "#1E293B",
        "neutral_bar": "#64748B"
    }
}


def get_ibcs_palette() -> Dict[str, str]:
    """Retorna el diccionario de colores IBCS para el tema activo."""
    theme = get_current_theme()
    return IBCS_COLORS.get(theme, IBCS_COLORS["light"])


# ==============================================================================
# 2. INYECCIÓN DE CSS GLOBAL (WCAG AA/AAA, ICON RAIL Y MODO COMITÉ)
# ==============================================================================

def inject_theme_and_ibcs_css():
    """Inyecta las variables CSS del tema activo y el comportamiento de Icon Rail con tooltips."""
    theme = get_current_theme()
    pal = IBCS_COLORS[theme]
    is_exec = get_executive_focus_mode()

    dark_overrides = ""
    if theme == "dark":
        dark_overrides = """
        /* OVERRIDES DARK MODE (ALTO CONTRASTE WCAG AAA) */
        .stApp, div[data-testid="stAppViewContainer"], div[data-testid="stMain"] {
            background-color: var(--bg-canvas) !important;
            color: var(--text-primary) !important;
        }
        div[data-testid="stSidebar"], section[data-testid="stSidebar"] {
            background-color: var(--bg-sidebar) !important;
            border-right: 1px solid var(--border-subtle) !important;
        }
        .fiori-card, .fiori-kpi-card, div[data-testid="stMetric"], .stTabs [data-baseweb="tab-panel"] {
            background-color: var(--bg-surface) !important;
            color: var(--text-primary) !important;
            border-color: var(--border-subtle) !important;
        }
        .fiori-fixed-shellbar {
            background: linear-gradient(180deg, #1C2541 0%, #151E3F 100%) !important;
            border-bottom: 1px solid var(--border-subtle) !important;
        }
        div[data-testid="stExpander"] {
            background-color: var(--bg-surface) !important;
            border-color: var(--border-subtle) !important;
            color: var(--text-primary) !important;
        }
        div[data-testid="stExpander"] details {
            color: var(--text-primary) !important;
        }
        """

    exec_overrides = ""
    if is_exec:
        exec_overrides = """
        /* MODO SALA DE JUNTAS (EXECUTIVE FOCUS MODE) */
        /* Oculta selectores técnicos y expanders secundarios para proyección limpia */
        div[data-testid="stExpander"]:has(span:contains("Ingestar")),
        div[data-testid="stExpander"]:has(span:contains("Integrar")),
        div[data-testid="stExpander"]:has(span:contains("Simulador")) {
            display: none !important;
        }
        .main .block-container {
            max-width: 98% !important;
            padding-left: 1.5rem !important;
            padding-right: 1.5rem !important;
        }
        """

    css = f"""
    <style>
    :root {{
        --bg-canvas: {pal['bg_canvas']};
        --bg-surface: {pal['bg_surface']};
        --bg-sidebar: {pal['bg_sidebar']};
        --text-primary: {pal['text_primary']};
        --text-secondary: {pal['text_secondary']};
        --border-subtle: {pal['border_subtle']};
        --border-focus: {pal['border_focus']};
        --card-shadow: {pal['card_shadow']};
        --ibcs-actual: {pal['actual']};
        --ibcs-plan: {pal['plan']};
        --ibcs-forecast: {pal['forecast']};
        --ibcs-favorable: {pal['favorable']};
        --ibcs-unfavorable: {pal['unfavorable']};
    }}

    {dark_overrides}
    {exec_overrides}

    /* =========================================================================
       ICON RAIL (BARRA ESTRECHA DE 56PX AL CONTRAER EL SIDEBAR - WCAG DARK/LIGHT)
       ========================================================================= */
    /* Transición instantánea (0 ms) del Panel Lateral sin desfase ni delay visual */
    section[data-testid="stSidebar"],
    section[data-testid="stSidebar"] *,
    section[data-testid="stMain"],
    [data-testid="stAppViewContainer"],
    .fiori-fixed-shellbar {{
        transition: none !important;
        animation: none !important;
    }}

    section[data-testid="stSidebar"] {{
        background-color: var(--bg-sidebar) !important;
        border-right: 1px solid var(--border-subtle) !important;
        overflow-x: hidden !important;
    }}

    section[data-testid="stSidebar"] div[role="radiogroup"] label {{
        white-space: nowrap !important;
    }}

    section[data-testid="stSidebar"] div[role="radiogroup"] label div[data-testid="stMarkdownContainer"] p {{
        white-space: nowrap !important;
    }}

    section[data-testid="stSidebar"][aria-expanded="false"] {{
        width: 56px !important;
        min-width: 56px !important;
        max-width: 56px !important;
        transform: none !important;
        margin-left: 0 !important;
        box-shadow: 1px 0 4px rgba(0, 0, 0, 0.08) !important;
        z-index: 9999 !important;
        overflow: visible !important;
        overflow-x: visible !important;
        overflow-y: hidden !important;
    }}

    /* Rotación de 180 grados del botón de colapso en estado contraído para indicar Expandir (») */
    section[data-testid="stSidebar"][aria-expanded="false"] [data-testid="stSidebarCollapseButton"] button,
    section[data-testid="stSidebar"][aria-expanded="false"] [data-testid="stSidebarCollapseButton"] button span {{
        transform: rotate(180deg) !important;
    }}

    section[data-testid="stSidebar"][aria-expanded="false"] div[data-testid="stSidebarContent"] {{
        width: 56px !important;
        min-width: 56px !important;
        max-width: 56px !important;
        padding: 0 !important;
        overflow: visible !important;
        overflow-x: visible !important;
        overflow-y: hidden !important;
        background-color: var(--bg-sidebar) !important;
    }}

    section[data-testid="stSidebar"][aria-expanded="false"] div[data-testid="stSidebarUserContent"] {{
        width: 56px !important;
        min-width: 56px !important;
        max-width: 56px !important;
        padding: 0 !important;
        margin-left: -10px !important;
        overflow: visible !important;
        overflow-x: visible !important;
        overflow-y: hidden !important;
        background-color: var(--bg-sidebar) !important;
    }}

    section[data-testid="stSidebar"][aria-expanded="true"] div[data-testid="stSidebarUserContent"] {{
        margin-left: 0 !important;
        overflow-x: hidden !important;
    }}

    /* Ocultar por completo bloques de texto y botones en modo contraído */
    section[data-testid="stSidebar"][aria-expanded="false"] .sidebar-expanded-only,
    section[data-testid="stSidebar"][aria-expanded="false"] div[data-testid="stButton"],
    section[data-testid="stSidebar"][aria-expanded="false"] hr,
    section[data-testid="stSidebar"][aria-expanded="false"] .sidebar-footer-card {{
        display: none !important;
        visibility: hidden !important;
        height: 0 !important;
        margin: 0 !important;
        padding: 0 !important;
    }}

    section[data-testid="stSidebar"][aria-expanded="false"] .sidebar-rail-brand {{
        width: 56px !important;
        padding: 0 !important;
        margin: 0 auto !important;
        display: flex !important;
        justify-content: center !important;
        align-items: center !important;
        height: 38px !important;
    }}

    section[data-testid="stSidebar"][aria-expanded="false"] .sidebar-rail-brand svg {{
        width: 30px !important;
        height: 30px !important;
        display: block !important;
        margin: 0 auto !important;
    }}

    section[data-testid="stSidebar"][aria-expanded="false"] div[data-testid="stRadio"],
    section[data-testid="stSidebar"][aria-expanded="false"] div[data-testid="stElementContainer"]:has(div[data-testid="stRadio"]),
    section[data-testid="stSidebar"][aria-expanded="false"] div[role="radiogroup"] {{
        width: 56px !important;
        max-width: 56px !important;
        min-width: 56px !important;
        margin: 0 auto !important;
        padding: 0 !important;
        display: flex !important;
        flex-direction: column !important;
        align-items: center !important;
        justify-content: center !important;
    }}

    section[data-testid="stSidebar"][aria-expanded="false"] div[role="radiogroup"] label,
    section[data-testid="stSidebar"][aria-expanded="false"] div[data-testid="stRadio"] [data-baseweb="radio"],
    section[data-testid="stSidebar"][aria-expanded="false"] div[data-testid="stRadio"] [data-testid="stRadioOption"] {{
        padding: 0.45rem 0 !important;
        margin: 2px auto !important;
        width: 44px !important;
        max-width: 44px !important;
        min-width: 44px !important;
        display: flex !important;
        justify-content: center !important;
        align-items: center !important;
        position: relative !important;
        border-radius: 6px !important;
        border-left: 3px solid transparent !important;
        border-right: 3px solid transparent !important;
        box-sizing: border-box !important;
        cursor: pointer !important;
    }}

    section[data-testid="stSidebar"][aria-expanded="false"] div[data-testid="stRadio"] div[data-testid="stMarkdownContainer"] {{
        width: 44px !important;
        margin: 0 auto !important;
        display: flex !important;
        align-items: center !important;
        justify-content: center !important;
    }}

    /* Ocultar el texto del radio button dejando visible el ícono */
    section[data-testid="stSidebar"][aria-expanded="false"] div[role="radiogroup"] label div[data-testid="stMarkdownContainer"] p {{
        font-size: 0 !important;
        margin: 0 !important;
        line-height: 0 !important;
    }}

    section[data-testid="stSidebar"][aria-expanded="false"] div[role="radiogroup"] label div[data-testid="stMarkdownContainer"] p span:first-child {{
        font-size: 1.25rem !important;
        display: inline-block !important;
        line-height: 1 !important;
    }}

    /* Tooltip instantáneo flotante al pasar el mouse por encima del ícono */
    section[data-testid="stSidebar"][aria-expanded="false"] div[role="radiogroup"] label:hover {{
        background: rgba(0, 87, 210, 0.15) !important;
    }}

    section[data-testid="stSidebar"][aria-expanded="false"] div[role="radiogroup"] label:hover::after {{
        position: fixed;
        left: 62px;
        background: #0F172A;
        color: #F8FAFC;
        padding: 6px 12px;
        border-radius: 6px;
        font-size: 11.5px;
        font-weight: 600;
        white-space: nowrap;
        z-index: 100000;
        box-shadow: 0 4px 14px rgba(0,0,0,0.35);
        border: 1px solid #334155;
        pointer-events: none;
    }}

    /* Asignación de Tooltips por Módulo (M01 a M11) */
    section[data-testid="stSidebar"][aria-expanded="false"] div[role="radiogroup"] > div:nth-child(1) label:hover::after,
    section[data-testid="stSidebar"][aria-expanded="false"] div[role="radiogroup"] label:nth-of-type(1):hover::after {{ content: "M01 · Inicio / Dashboard S&OP"; }}
    section[data-testid="stSidebar"][aria-expanded="false"] div[role="radiogroup"] > div:nth-child(2) label:hover::after,
    section[data-testid="stSidebar"][aria-expanded="false"] div[role="radiogroup"] label:nth-of-type(2):hover::after {{ content: "M02 · Precisión y Calibración S&OP"; }}
    section[data-testid="stSidebar"][aria-expanded="false"] div[role="radiogroup"] > div:nth-child(3) label:hover::after,
    section[data-testid="stSidebar"][aria-expanded="false"] div[role="radiogroup"] label:nth-of-type(3):hover::after {{ content: "M03 · Balance de Oferta y Demanda S&OP"; }}
    section[data-testid="stSidebar"][aria-expanded="false"] div[role="radiogroup"] > div:nth-child(4) label:hover::after,
    section[data-testid="stSidebar"][aria-expanded="false"] div[role="radiogroup"] label:nth-of-type(4):hover::after {{ content: "M04 · Capacidad y Ocupación"; }}
    section[data-testid="stSidebar"][aria-expanded="false"] div[role="radiogroup"] > div:nth-child(5) label:hover::after,
    section[data-testid="stSidebar"][aria-expanded="false"] div[role="radiogroup"] label:nth-of-type(5):hover::after {{ content: "M05 · Programación de Enraizamiento"; }}
    section[data-testid="stSidebar"][aria-expanded="false"] div[role="radiogroup"] > div:nth-child(6) label:hover::after,
    section[data-testid="stSidebar"][aria-expanded="false"] div[role="radiogroup"] label:nth-of-type(6):hover::after {{ content: "M06 · Abastecimiento de Esquejes"; }}
    section[data-testid="stSidebar"][aria-expanded="false"] div[role="radiogroup"] > div:nth-child(7) label:hover::after,
    section[data-testid="stSidebar"][aria-expanded="false"] div[role="radiogroup"] label:nth-of-type(7):hover::after {{ content: "M07 · Curvas e Índices (Campo)"; }}
    section[data-testid="stSidebar"][aria-expanded="false"] div[role="radiogroup"] > div:nth-child(8) label:hover::after,
    section[data-testid="stSidebar"][aria-expanded="false"] div[role="radiogroup"] label:nth-of-type(8):hover::after {{ content: "M08 · Plan Maestro y Distribución MVA"; }}
    section[data-testid="stSidebar"][aria-expanded="false"] div[role="radiogroup"] > div:nth-child(9) label:hover::after,
    section[data-testid="stSidebar"][aria-expanded="false"] div[role="radiogroup"] label:nth-of-type(9):hover::after {{ content: "M09 · Programación y Corte Diario"; }}
    section[data-testid="stSidebar"][aria-expanded="false"] div[role="radiogroup"] > div:nth-child(10) label:hover::after,
    section[data-testid="stSidebar"][aria-expanded="false"] div[role="radiogroup"] label:nth-of-type(10):hover::after {{ content: "M10 · Parametrización y Gobernanza"; }}
    section[data-testid="stSidebar"][aria-expanded="false"] div[role="radiogroup"] > div:nth-child(11) label:hover::after,
    section[data-testid="stSidebar"][aria-expanded="false"] div[role="radiogroup"] label:nth-of-type(11):hover::after {{ content: "M11 · Gestión de Usuarios"; }}

    /* Ajustar el desplazamiento del contenedor principal cuando el sidebar está en 56px para nunca recortar el texto */
    .stApp,
    [data-testid="stAppViewContainer"],
    [data-testid="stAppViewContainer"]:has(section[data-testid="stSidebar"][aria-expanded="false"]),
    .stApp:has(section[data-testid="stSidebar"][aria-expanded="false"]) {{
        margin-left: 0 !important;
        padding-left: 0 !important;
    }}

    section[data-testid="stSidebar"],
    section[data-testid="stSidebar"][aria-expanded="false"] {{
        left: 0 !important;
        margin-left: 0 !important;
    }}

    section[data-testid="stMain"]:has(~ section[data-testid="stSidebar"][aria-expanded="false"]),
    div[data-testid="stMain"]:has(~ section[data-testid="stSidebar"][aria-expanded="false"]),
    section[data-testid="stMain"] {{
        padding-left: 1rem !important;
        padding-right: 1rem !important;
    }}

    /* Ajuste de Topbar fija al contraerse a 56px */
    div[data-testid="stAppViewContainer"]:has(section[data-testid="stSidebar"][aria-expanded="false"]) .fiori-fixed-shellbar,
    .stApp:has(section[data-testid="stSidebar"][aria-expanded="false"]) .fiori-fixed-shellbar,
    body:has(section[data-testid="stSidebar"][aria-expanded="false"]) .fiori-fixed-shellbar {{
        left: 56px !important;
        width: calc(100% - 56px) !important;
        right: 0 !important;
    }}

    /* Nivelación exacta al píxel de contenedores con borde en stHorizontalBlock (M01 Tab 1) */
    div[data-testid="stHorizontalBlock"] {{
        align-items: stretch !important;
    }}
    div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"] {{
        display: flex !important;
        flex-direction: column !important;
    }}
    div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"] > div[data-testid="stVerticalBlock"] {{
        height: 100% !important;
        display: flex !important;
        flex-direction: column !important;
    }}
    div[data-testid="stVerticalBlockBorderWrapper"],
    div[data-testid="stColumn"] div.stVerticalBlockBorderWrapper {{
        height: 100% !important;
        display: flex !important;
        flex-direction: column !important;
        justify-content: space-between !important;
    }}
    </style>
    """
    st.markdown(css, unsafe_allow_html=True)


# ==============================================================================
# 3. HELPER CENTRALIZADO IBCS PARA PLOTLY
# ==============================================================================

def aplicar_estilo_ibcs(fig: go.Figure, theme: Optional[str] = None) -> go.Figure:
    """
    Estandariza una figura Plotly conforme a los lineamientos visuales IBCS:
    - Real (Actual): Sólido oscuro (#1E293B / #F1F5F9).
    - Plan Maestro (Budget): Neutro segmentado (#64748B).
    - Pronóstico (Forecast / ML): Azul corporativo (#2563EB / #60A5FA).
    - Varianzas: Verde IBCS (#16A34A / #22C55E) y Rojo IBCS (#DC2626 / #EF4444).
    - Fondos 100% transparentes, tipografía legible y rejillas de baja saturación.
    """
    if theme is None:
        theme = get_current_theme()
    pal = IBCS_COLORS.get(theme, IBCS_COLORS["light"])

    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(
            family="'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif",
            size=11,
            color=pal["text_primary"]
        ),
        margin=dict(l=15, r=15, t=35, b=35),
        xaxis=dict(
            showgrid=True,
            gridcolor=pal["grid"],
            gridwidth=1,
            linecolor=pal["border_subtle"],
            tickfont=dict(size=10, color=pal["text_secondary"]),
            title_font=dict(size=11, color=pal["text_primary"])
        ),
        yaxis=dict(
            showgrid=True,
            gridcolor=pal["grid"],
            gridwidth=1,
            linecolor=pal["border_subtle"],
            tickfont=dict(size=10, color=pal["text_secondary"]),
            title_font=dict(size=11, color=pal["text_primary"])
        ),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right",
            x=1,
            font=dict(size=10.5, color=pal["text_primary"]),
            bgcolor="rgba(0,0,0,0)"
        )
    )

    # Normalizar semántica de trazos según estándares IBCS
    for trace in fig.data:
        t_name = str(trace.name or "").lower()

        # Real / Actual
        if any(k in t_name for k in ["real", "actual", "corte real", "cosecha real"]):
            if hasattr(trace, "marker") and trace.marker:
                trace.marker.color = pal["actual"]
            if hasattr(trace, "line") and trace.line:
                trace.line.color = pal["actual"]
                trace.line.width = 2.5

        # Plan Maestro / Budget (Carbón oscuro de alto contraste #0F172A)
        elif any(k in t_name for k in ["plan", "presupuesto", "budget", "capacidad"]):
            if hasattr(trace, "line") and trace.line:
                trace.line.color = "#0F172A"
                trace.line.dash = "dash"
                trace.line.width = 2.5
            if hasattr(trace, "marker") and trace.marker:
                trace.marker.color = "#0F172A"
                trace.marker.size = 5
                trace.marker.symbol = "circle"

        # Pronóstico / Forecast / ML
        elif any(k in t_name for k in ["forecast", "proyeccion", "proyección", "hibrido", "híbrido", "ml", "oferta"]):
            if hasattr(trace, "line") and trace.line:
                trace.line.color = pal["forecast"]
                trace.line.width = 2.5
            if hasattr(trace, "marker") and trace.marker:
                trace.marker.color = pal["forecast"]

        # Varianzas favorables / desfavorables
        elif "favorable" in t_name or "superavit" in t_name or "superávit" in t_name:
            if hasattr(trace, "marker") and trace.marker:
                trace.marker.color = pal["favorable"]
        elif "desfavorable" in t_name or "deficit" in t_name or "déficit" in t_name or "merma" in t_name:
            if hasattr(trace, "marker") and trace.marker:
                trace.marker.color = pal["unfavorable"]

    return fig


# ==============================================================================
# 4. COMPONENTES VISUALES EJECUTIVOS IBCS
# ==============================================================================

def crear_variance_pin_chart(
    semanas: List[str],
    varianza_tallos: List[float],
    meta_ref: float = 0.0,
    titulo: str = "Variación Neta vs. Plan Maestro (IBCS Pin Chart)",
    height: int = 190,
    theme: Optional[str] = None
) -> go.Figure:
    """
    Construye un gráfico de alfileres de varianza sincronizado en el eje X:
    Barras/pines verdes hacia arriba para superávit y rojos hacia abajo para déficit.
    """
    if theme is None:
        theme = get_current_theme()
    pal = IBCS_COLORS.get(theme, IBCS_COLORS["light"])

    colores = [pal["favorable"] if v >= meta_ref else pal["unfavorable"] for v in varianza_tallos]

    fig = go.Figure()

    # Pines verticales delgados
    fig.add_trace(go.Bar(
        x=semanas,
        y=varianza_tallos,
        name="Brecha Semanal",
        marker_color=colores,
        width=0.25,
        hoverinfo="x+y"
    ))

    # Cabezas de alfiler (círculos)
    fig.add_trace(go.Scatter(
        x=semanas,
        y=varianza_tallos,
        mode="markers",
        name="Punto Variación",
        marker=dict(size=7, color=colores, symbol="circle"),
        hoverinfo="skip",
        showlegend=False
    ))

    # Línea base en 0
    fig.add_hline(y=0, line_width=1.2, line_color=pal["text_secondary"])

    fig.update_layout(
        title=dict(text=titulo, font=dict(size=12, color=pal["text_primary"])),
        height=height,
        margin=dict(l=64, r=20, t=35, b=35),
        yaxis=dict(title="Variación (Tallos)", zeroline=True, zerolinecolor=pal["text_secondary"], automargin=False),
        xaxis=dict(
            type="category",
            categoryorder="array",
            categoryarray=semanas,
            range=[-0.5, max(0.5, len(semanas) - 0.5)],
            title="Semana ISO",
            tickangle=-45,
        ),
        showlegend=False
    )
    return aplicar_estilo_ibcs(fig, theme)


def crear_heatmap_cobertura_ibcs(
    df_cobertura: pd.DataFrame,
    titulo: str = "Matriz de Riesgo Comercial — Ventana Piedra 24 Semanas (% Cobertura × Tipo de Flor)",
    height: int = 240,
    theme: Optional[str] = None
) -> go.Figure:
    """
    Heatmap ejecutivo categorizado por bandas de riesgo IBCS (Ventana Piedra 24 Semanas):
    - Rojo: < 95% (Déficit Crítico)
    - Verde: 95% - 105% (Banda Óptima / Equilibrio)
    - Azul: > 105% (Sobre-oferta / Presión Comercial)
    """
    if theme is None:
        theme = get_current_theme()
    pal = IBCS_COLORS.get(theme, IBCS_COLORS["light"])

    if df_cobertura.empty:
        fig = go.Figure()
        fig.update_layout(title="Sin datos para matriz de cobertura.", height=height)
        return aplicar_estilo_ibcs(fig, theme)

    semanas = list(df_cobertura.columns)
    flores = list(df_cobertura.index)
    z_raw = df_cobertura.to_numpy(dtype=float)

    # Escala sobria ejecutiva SAP Fiori + IBCS (cero colores neón)
    # Déficit (<95%): Carmesí Ejecutivo Desaturado (#B83B3B)
    # Óptimo (95%-105%): Verde Esmeralda Agronómico (#1F7A63)
    # Sobre-oferta (>105%): Azul Acero Corporativo (#2B5B84)
    color_deficit = "#B83B3B"
    color_optimo = "#1F7A63"
    color_sobre = "#2B5B84"

    # Mapeo discreto exacto a categorías para eliminar cualquier interpolación lineal:
    # 0 = Déficit (< 95.0%) -> #B83B3B
    # 1 = Óptimo (95.0% - 105.0%) -> #1F7A63
    # 2 = Sobre-oferta (> 105.0%) -> #2B5B84
    z_cat = np.zeros_like(z_raw, dtype=int)
    for r in range(z_raw.shape[0]):
        for c in range(z_raw.shape[1]):
            val = float(z_raw[r, c])
            if val < 95.0:
                z_cat[r, c] = 0
            elif val <= 105.0:
                z_cat[r, c] = 1
            else:
                z_cat[r, c] = 2

    # Escala discreta de 3 tramos exactos
    colorscale = [
        [0.0, color_deficit],
        [0.3333, color_deficit],
        [0.3333, color_optimo],
        [0.6666, color_optimo],
        [0.6666, color_sobre],
        [1.0, color_sobre]
    ]

    text_matrix = [[f"{round(float(val)):.0f}%" for val in row] for row in z_raw]
    cell_font_size = 9 if len(semanas) > 24 else 11

    fig = go.Figure(data=go.Heatmap(
        z=z_cat,
        x=semanas,
        y=flores,
        colorscale=colorscale,
        zmin=0,
        zmax=2,
        xgap=2,
        ygap=2,
        showscale=False,
        text=text_matrix,
        texttemplate="<b>%{text}</b>",
        textfont=dict(size=cell_font_size, family="'Inter', sans-serif", color="#FFFFFF"),
        customdata=z_raw,
        hovertemplate="<b>%{y} - %{x}</b><br>Cobertura: <b>%{customdata:.1f}%</b><extra></extra>"
    ))

    # Leyenda horizontal superior (% Cobertura) para no comprimir el ancho del área de trazado
    for lbl_leg, col_leg in [
        ("Déficit (<95%)", color_deficit),
        ("Óptimo (95-105%)", color_optimo),
        ("Sobre-oferta (>105%)", color_sobre),
    ]:
        fig.add_trace(go.Scatter(
            x=[None],
            y=[None],
            mode="markers",
            name=lbl_leg,
            marker=dict(size=10, symbol="square", color=col_leg),
            hoverinfo="skip",
            showlegend=True,
        ))

    fig.update_layout(
        title=dict(text=titulo, font=dict(size=12, color=pal["text_primary"])),
        height=height,
        margin=dict(l=64, r=20, t=54, b=35),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right",
            x=1.0,
            bgcolor="rgba(255,255,255,0.85)",
            font=dict(size=10, color=pal["text_secondary"]),
        ),
        xaxis=dict(
            type="category",
            categoryorder="array",
            categoryarray=semanas,
            range=[-0.5, max(0.5, len(semanas) - 0.5)],
            tickangle=-45,
            tickfont=dict(size=10, family="'Inter', sans-serif"),
            dtick=1,
        ),
        yaxis=dict(autorange="reversed", automargin=False),
    )
    return aplicar_estilo_ibcs(fig, theme)


def crear_waterfall_bridge_ibcs(
    plan_maestro: float,
    ajuste_fenologico: float,
    ajuste_ml_clima: float,
    oferta_vigente: float,
    titulo: str = "Puente de Variación Semanal S&OP (Waterfall Bridge)",
    height: int = 275,
    theme: Optional[str] = None
) -> go.Figure:
    """
    Gráfico de cascada IBCS que descompone la evolución de la oferta:
    Plan Maestro -> Ajuste Fenológico (Calibración) -> Ajuste ML / Clima -> Oferta Vigente.
    """
    if theme is None:
        theme = get_current_theme()
    pal = IBCS_COLORS.get(theme, IBCS_COLORS["light"])

    fig = go.Figure(go.Waterfall(
        name="Puente S&OP",
        orientation="v",
        measure=["absolute", "relative", "relative", "total"],
        x=["Plan Maestro", "Ajuste Fenológico", "Ajuste Híbrido ML", "Oferta Vigente"],
        textposition="outside",
        text=[f"{plan_maestro:,.0f}", f"{ajuste_fenologico:+,.0f}", f"{ajuste_ml_clima:+,.0f}", f"{oferta_vigente:,.0f}"],
        y=[plan_maestro, ajuste_fenologico, ajuste_ml_clima, 0],
        connector={"line": {"color": pal["text_secondary"], "width": 1.2}},
        decreasing={"marker": {"color": pal["unfavorable"]}},
        increasing={"marker": {"color": pal["favorable"]}},
        totals={"marker": {"color": pal["actual"]}}
    ))

    fig.update_layout(
        title=dict(text=titulo, font=dict(size=12, color=pal["text_primary"])),
        height=height,
        margin=dict(l=10, r=10, t=35, b=30),
        yaxis=dict(title="Tallos", showgrid=True, gridcolor=pal["grid"]),
        showlegend=False
    )
    return aplicar_estilo_ibcs(fig, theme)
