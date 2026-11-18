"""
Módulo Centralizado de Tema y Experiencia Visual S&OP
=====================================================
Implementa el Sistema de Diseño Visual Corporativo (Light Enterprise):
- Paleta descansada sin saturación de contraste.
- Inyección centralizada de CSS (styles.css).
- Estandarización de controles, botones y tipografía fluida clamp().
- Integración perfecta con SAP Fiori Horizon y Plotly.
"""

import os
import streamlit as st
import plotly.graph_objects as go

# Paleta Centralizada S&OP (Espejo de variables en styles.css - Acero y Titanio Metálico)
THEME_COLORS = {
    "bg_canvas": "#E8EDF2",
    "bg_surface": "#FFFFFF",
    "bg_subtle": "#F1F5F9",
    "bg_hover": "#E2E8F0",
    "border_subtle": "#CBD5E1",
    "border_medium": "#94A3B8",
    "border_strong": "#64748B",
    "text_primary": "#0F172A",
    "text_secondary": "#334155",
    "text_muted": "#475569",
    "accent_primary": "#1D4ED8",
    "accent_primary_hover": "#1E40AF",
    "accent_primary_subtle": "#EFF6FF",
    "accent_success": "#166534",
    "accent_success_subtle": "#DCFCE7",
    "accent_warning": "#92400E",
    "accent_warning_subtle": "#FEF3C7",
    "accent_danger": "#991B1B",
    "accent_danger_subtle": "#FEE2E2",
    "accent_info": "#1E40AF",
    "accent_info_subtle": "#EFF6FF",
    "accent_purple": "#5B21B6",
    "accent_purple_subtle": "#F5F3FF"
}

def get_global_css() -> str:
    """Carga la hoja de estilos global styles.css."""
    css_path = os.path.join(os.path.dirname(__file__), "styles.css")
    if os.path.exists(css_path):
        try:
            with open(css_path, "r", encoding="utf-8") as f:
                return f.read()
        except Exception:
            pass
    return ""


FAVICON_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "assets", "favicon.png"))


def init_ui(
    page_title: str = "INGOR Planning | S&OP Platform",
    page_icon: str = FAVICON_PATH
) -> None:
    """
    Inicializa el entorno visual corporativo S&OP:
    1. Asegura layout='wide' en st.set_page_config.
    2. Inyecta la hoja de estilos styles.css con variables :root y tipografía clamp().
    """
    try:
        st.set_page_config(
            page_title=page_title,
            page_icon=page_icon,
            layout="wide",
            initial_sidebar_state="expanded"
        )
    except Exception:
        # st.set_page_config ya fue invocado en el ciclo de vida actual
        pass

    css = get_global_css()
    if css:
        st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)


def estilizar_plotly_sobrio(fig: go.Figure) -> go.Figure:
    """
    Aplica el tema visual descansado y sobrio a cualquier gráfica Plotly:
    - Fondos 100% transparentes (sin marcos blancos duros).
    - Cuadrícula horizontal tenue (#E2E8F0, griddash='dot') sin líneas verticales pesadas.
    - Acabado satinado en go.Bar (opacity=0.90, borde blanco 1px).
    - Acabado en go.Pie (borde blanco 2px, textinfo='label+percent').
    - Tipografía en grafito (#0F172A / #334155).
    """
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(
            family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif",
            color=THEME_COLORS["text_primary"],
            size=11.5
        ),
        margin=dict(l=20, r=20, t=35, b=25),
        hoverlabel=dict(
            bgcolor="#FFFFFF",
            font_size=12,
            font_family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif",
            bordercolor=THEME_COLORS["border_medium"]
        ),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.12,
            xanchor="left",
            x=0,
            title_text="",
            font=dict(size=11, color=THEME_COLORS["text_secondary"]),
            bgcolor="rgba(255,255,255,0.85)"
        )
    )
    fig.update_xaxes(
        showgrid=False,
        linecolor=THEME_COLORS["border_subtle"],
        tickfont=dict(color=THEME_COLORS["text_secondary"], size=10.5)
    )
    fig.update_yaxes(
        showgrid=True,
        gridwidth=1,
        gridcolor="#E2E8F0",
        griddash="dot",
        linecolor=THEME_COLORS["border_subtle"],
        tickfont=dict(color=THEME_COLORS["text_secondary"], size=10.5)
    )

    # Regla 2: Acabado Satinado en Barras y Donas
    for trace in fig.data:
        if trace.type == "bar":
            trace.opacity = 0.90
            if trace.marker is None:
                trace.marker = dict(line=dict(width=1, color="#FFFFFF"))
            elif not getattr(trace.marker, "line", None) or getattr(trace.marker.line, "width", None) is None:
                trace.marker.line = dict(width=1, color="#FFFFFF")
        elif trace.type == "pie":
            if trace.marker is None:
                trace.marker = dict(line=dict(width=2, color="#FFFFFF"))
            else:
                trace.marker.line = dict(width=2, color="#FFFFFF")
            if not getattr(trace, "textinfo", None):
                trace.textinfo = "label+percent"

    return fig
