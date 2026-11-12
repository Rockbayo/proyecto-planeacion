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

# Paleta Centralizada S&OP (Espejo de variables en styles.css)
THEME_COLORS = {
    "bg_canvas": "#F4F6F9",
    "bg_surface": "#FFFFFF",
    "bg_subtle": "#F8FAFC",
    "bg_hover": "#F1F5F9",
    "border_subtle": "#E2E8F0",
    "border_medium": "#CBD5E1",
    "border_strong": "#94A3B8",
    "text_primary": "#1E293B",
    "text_secondary": "#64748B",
    "text_muted": "#94A3B8",
    "accent_primary": "#2563EB",
    "accent_primary_hover": "#1D4ED8",
    "accent_primary_subtle": "#EFF6FF",
    "accent_success": "#059669",
    "accent_success_subtle": "#ECFDF5",
    "accent_warning": "#D97706",
    "accent_warning_subtle": "#FFFBEB",
    "accent_danger": "#DC2626",
    "accent_danger_subtle": "#FEF2F2",
    "accent_info": "#0284C7",
    "accent_info_subtle": "#F0F9FF",
    "accent_purple": "#7C3AED",
    "accent_purple_subtle": "#F5F3FF"
}

_CSS_CACHE = None


def get_global_css() -> str:
    """Carga y cachea la hoja de estilos global styles.css."""
    global _CSS_CACHE
    if _CSS_CACHE is not None:
        return _CSS_CACHE

    css_path = os.path.join(os.path.dirname(__file__), "styles.css")
    if os.path.exists(css_path):
        try:
            with open(css_path, "r", encoding="utf-8") as f:
                _CSS_CACHE = f.read()
                return _CSS_CACHE
        except Exception:
            pass
    return ""


def init_ui(
    page_title: str = "Sistema Integral de Planeación Agrícola (S&OP)",
    page_icon: str = "🌸"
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
    - Fondos neutros transparentes/blancos.
    - Gridlines sutiles (#E2E8F0).
    - Tipografía en gris carbón (#1E293B / #64748B).
    - Leyenda horizontal desaturada.
    """
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="#FFFFFF",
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
            y=1.02,
            xanchor="right",
            x=1.0,
            font=dict(size=11, color=THEME_COLORS["text_secondary"]),
            bgcolor="rgba(255,255,255,0.85)"
        )
    )
    fig.update_xaxes(
        showgrid=True,
        gridwidth=1,
        gridcolor=THEME_COLORS["border_subtle"],
        linecolor=THEME_COLORS["border_medium"],
        tickfont=dict(color=THEME_COLORS["text_secondary"], size=10.5)
    )
    fig.update_yaxes(
        showgrid=True,
        gridwidth=1,
        gridcolor=THEME_COLORS["border_subtle"],
        linecolor=THEME_COLORS["border_medium"],
        tickfont=dict(color=THEME_COLORS["text_secondary"], size=10.5)
    )
    return fig
