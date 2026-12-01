"""
Componentes Visuales Limpios de la Plataforma de Planeación (En Lenguaje Ciudadano).
Diseñados para ofrecer una interfaz despejada, directa al grano y sin elementos repetidos:
1. Navegación única en el menú lateral izquierdo con nombres claros.
2. Cabecera compacta de sección (título, descripción de una línea y estado).
3. Tarjetas de resumen del cultivo actual en el Tablero General (gráfica por flor, Top 5 variedades y tabla consolidada).
"""

import os
import html
from datetime import date
import streamlit as st
import pandas as pd
from app.core.auth import get_current_user, get_allowed_modules, logout_user
from app.ui.styles import generar_archivo_erp_xls, modal_previsualizacion_erp, render_boton_exportar_erp


PAGE_FRIENDLY_LABELS = {
    "Inicio / Dashboard S&OP": ":material/dashboard: Inicio / Dashboard S&OP",
    "Precisión y Calibración S&OP": ":material/target: Precisión y Calibración S&OP",
    "Balance de Oferta y Demanda S&OP": ":material/balance: Balance de Oferta y Demanda S&OP",
    "Capacidad y Ocupación": ":material/grid_view: Capacidad y Ocupación",
    "Programación de Enraizamiento": ":material/spa: Programación de Enraizamiento",
    "Abastecimiento de Esquejes": ":material/inventory_2: Abastecimiento de Esquejes",
    "Curvas e Índices (Campo)": ":material/trending_up: Curvas e Índices (Campo)",
    "Plan Maestro y Distribución MVA": ":material/assignment: Plan Maestro y Distribución MVA",
    "Programación y Corte Diario": ":material/content_cut: Programación y Corte Diario",
    "Parametrización y Gobernanza": ":material/tune: Parametrización y Gobernanza",
    "Gestión de Usuarios": ":material/shield: Gestión de Usuarios"
}

ALL_MODULES = list(PAGE_FRIENDLY_LABELS.keys())


def init_fiori_state(allowed_modules=None):
    """Inicializa el módulo activo por defecto según los permisos del usuario."""
    valid_modules = allowed_modules if allowed_modules else ALL_MODULES
    if "fiori_active_module" not in st.session_state or st.session_state["fiori_active_module"] not in valid_modules:
        st.session_state["fiori_active_module"] = valid_modules[0] if valid_modules else "Inicio / Dashboard S&OP"


def get_ingor_logo_svg(variant: str = "horizontal", height: int = 26, uid: str = "") -> str:
    """
    Retorna el código vectorial SVG inline oficial de la marca INGOR (Ing. Oscar Robayo).
    Diseño Oficial: 'El Hexágono de Equilibrio Neuronal'.
    - Hexágono grafito #0F172A con red neuronal de 5 nodos + curvas predictivas de Oferta (#EA580C) y Demanda (#0F172A).
    - 'horizontal': Hexágono neuronal + wordmark 'INGOR' (fondo 100% transparente).
    - 'isotipo': Hexágono neuronal autónomo (viewBox="0 0 140 140").
    Se retorna minificado sin saltos de línea para total compatibilidad con Streamlit.
    """
    import re
    if variant == "isotipo":
        width = int(height)
        raw_svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 140 140" width="{width}" height="{height}" fill="none" style="vertical-align: middle; display: block; margin: 0 auto;">
<polygon points="70,10 124,40 124,100 70,130 16,100 16,40" fill="none" stroke="#0F172A" stroke-width="6" stroke-linejoin="round"/>
<g stroke="#0F172A" stroke-width="3.2" stroke-linecap="round">
<line x1="38" y1="52" x2="66" y2="34"/>
<line x1="38" y1="52" x2="38" y2="88"/>
<line x1="38" y1="52" x2="62" y2="66"/>
<line x1="38" y1="52" x2="66" y2="106"/>
<line x1="66" y1="34" x2="62" y2="66"/>
<line x1="66" y1="34" x2="83" y2="75"/>
<line x1="38" y1="88" x2="62" y2="66"/>
<line x1="38" y1="88" x2="66" y2="106"/>
<line x1="62" y1="66" x2="66" y2="106"/>
</g>
<path d="M 58,28 Q 76,72 110,94" fill="none" stroke="#0F172A" stroke-width="4.2" stroke-linecap="round"/>
<path d="M 48,92 Q 82,84 104,40" fill="none" stroke="#EA580C" stroke-width="5" stroke-linecap="round"/>
<g fill="#EA580C" stroke="#0F172A" stroke-width="3">
<circle cx="66" cy="34" r="6.5"/>
<circle cx="38" cy="52" r="6.5"/>
<circle cx="62" cy="66" r="6.5"/>
<circle cx="38" cy="88" r="6.5"/>
<circle cx="66" cy="106" r="6.5"/>
</g>
<circle cx="83" cy="75" r="6.5" fill="#EA580C" stroke="#0F172A" stroke-width="3"/>
</svg>"""
    else:
        width = int(height * (460 / 140))
        raw_svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 460 140" width="{width}" height="{height}" fill="none" style="vertical-align: middle; display: inline-block;">
<polygon points="70,10 124,40 124,100 70,130 16,100 16,40" fill="none" stroke="#0F172A" stroke-width="6" stroke-linejoin="round"/>
<g stroke="#0F172A" stroke-width="3.2" stroke-linecap="round">
<line x1="38" y1="52" x2="66" y2="34"/>
<line x1="38" y1="52" x2="38" y2="88"/>
<line x1="38" y1="52" x2="62" y2="66"/>
<line x1="38" y1="52" x2="66" y2="106"/>
<line x1="66" y1="34" x2="62" y2="66"/>
<line x1="66" y1="34" x2="83" y2="75"/>
<line x1="38" y1="88" x2="62" y2="66"/>
<line x1="38" y1="88" x2="66" y2="106"/>
<line x1="62" y1="66" x2="66" y2="106"/>
</g>
<path d="M 58,28 Q 76,72 110,94" fill="none" stroke="#0F172A" stroke-width="4.2" stroke-linecap="round"/>
<path d="M 48,92 Q 82,84 104,40" fill="none" stroke="#EA580C" stroke-width="5" stroke-linecap="round"/>
<g fill="#EA580C" stroke="#0F172A" stroke-width="3">
<circle cx="66" cy="34" r="6.5"/>
<circle cx="38" cy="52" r="6.5"/>
<circle cx="62" cy="66" r="6.5"/>
<circle cx="38" cy="88" r="6.5"/>
<circle cx="66" cy="106" r="6.5"/>
</g>
<circle cx="83" cy="75" r="6.5" fill="#EA580C" stroke="#0F172A" stroke-width="3"/>
<text x="165" y="94" font-family="'Inter', 'Segoe UI', -apple-system, sans-serif" font-weight="900" font-size="76" letter-spacing="0.08em" fill="#0F172A">INGOR</text>
<circle cx="438" cy="50" r="7.5" fill="#EA580C"/>
</svg>"""
    return re.sub(r'\s+', ' ', raw_svg).strip()


def navigate_to_module(module_name: str, allowed_modules=None):
    """Cambia a la sección seleccionada respetando RBAC."""
    valid_modules = allowed_modules if allowed_modules else ALL_MODULES
    if module_name not in valid_modules:
        module_name = valid_modules[0] if valid_modules else "Inicio / Dashboard S&OP"
    st.session_state["fiori_active_module"] = module_name


# ==============================================================================
# 1. NAVEGACIÓN ÚNICA Y LIMPIA EN EL MENÚ LATERAL
# ==============================================================================
def render_fiori_shellbar_and_navigation(db, engine, alertas_sop: dict = None) -> str:
    """
    Renderiza únicamente el menú lateral izquierdo limpio y organizado,
    filtrando las secciones por el rol autenticado (RBAC) y mostrando perfil de usuario.
    Retorna el nombre del módulo activo.
    """
    user = get_current_user()
    user_role = user.get("rol")
    allowed = get_allowed_modules(user_role)
    if not allowed:
        allowed = ["Inicio / Dashboard S&OP"]

    init_fiori_state(allowed)
    active_mod = st.session_state["fiori_active_module"]
    if active_mod not in allowed:
        active_mod = allowed[0]
        st.session_state["fiori_active_module"] = active_mod

    today = date.today()
    iso_year, iso_week, _ = today.isocalendar()

    from app.core.config_provider import get_config
    cfg = get_config()

    with st.sidebar:
        # 1. Isotipo oficial de marca exclusivo para modo riel (56px)
        logo_rail = get_ingor_logo_svg("isotipo", height=30, uid="rail")
        st.markdown(f'<div class="sidebar-rail-brand">{logo_rail}</div>', unsafe_allow_html=True)

        # 2. Encabezado completo visible únicamente en modo expandido (240px)
        logo_sidebar = get_ingor_logo_svg("isotipo", height=24, uid="sidebar")
        sidebar_header_html = f"""
        <div class="sidebar-expanded-only">
            <div style="display: flex; align-items: center; gap: 8px; margin-bottom: 2px;">
                {logo_sidebar}
                <span style="font-weight: 700; font-size: 1.05rem; color: var(--text-primary); letter-spacing: -0.01em;">{cfg.brand.app_title}</span>
            </div>
            <div style="font-size: 0.74rem; color: var(--text-secondary); margin-bottom: 6px;">{cfg.brand.app_subtitle}</div>
            <div class="fiori-sidebar-week-pill">Semana {iso_week} • {iso_year}</div>
        </div>
        """
        st.markdown(sidebar_header_html, unsafe_allow_html=True)

        # Tarjeta de Usuario Corporativo y Logout (Solo en modo expandido)
        if user and user.get("username"):
            st.markdown(
                f"""
                <div class="sidebar-expanded-only" style="background: var(--bg-surface); border: 1px solid var(--border-subtle); border-radius: 6px; padding: 10px 12px; margin-top: 8px; margin-bottom: 8px; box-shadow: var(--card-shadow);">
                    <div style="font-size: 0.86rem; font-weight: 600; color: var(--text-primary); white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">{user.get('nombre', user.get('username'))}</div>
                    <div style="display: flex; justify-content: space-between; align-items: center; margin-top: 6px;">
                        <span style="font-size: 0.72rem; padding: 2px 7px; background: rgba(0, 87, 210, 0.12); color: var(--accent-primary, #0057D2); border: 1px solid var(--border-subtle); border-radius: 4px; font-weight: 600;">{user.get('rol', 'Operador')}</span>
                        <span style="font-size: 0.72rem; color: var(--text-secondary);">@{user.get('username')}</span>
                    </div>
                </div>
                """,
                unsafe_allow_html=True
            )
            if st.button("Cerrar Sesión", key="btn_logout_sidebar", use_container_width=True):
                logout_user()
                st.rerun()

        st.markdown('<div class="sidebar-expanded-only"><hr style="margin: 8px 0; border: none; border-top: 1px solid var(--border-subtle);" /></div>', unsafe_allow_html=True)

        st.session_state["fiori_sidebar_radio_sync"] = active_mod

        def _on_sidebar_nav():
            sel = st.session_state.get("fiori_sidebar_radio_sync")
            if sel and sel in allowed:
                navigate_to_module(sel, allowed)

        st.radio(
            "Secciones de trabajo:",
            allowed,
            format_func=lambda x: PAGE_FRIENDLY_LABELS.get(x, x),
            key="fiori_sidebar_radio_sync",
            on_change=_on_sidebar_nav
        )

        # Tarjeta Fiori: Estado del Motor S&OP (Fiori Horizon Enterprise - 2 Líneas)
        from datetime import date as _date
        _iso = _date.today().isocalendar()
        _sem_actual_hdr = f"S{_iso.year}{_iso.week:02d}"
        engine_card_html = f"""
        <div class="sidebar-expanded-only" style="background: var(--bg-surface); border: 1px solid var(--border-subtle); border-radius: 6px; padding: 6px 10px; margin-top: 4px; margin-bottom: 4px; box-shadow: var(--card-shadow);">
            <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 2px;">
                <span style="font-size: 0.67rem; font-weight: 800; color: var(--text-secondary); letter-spacing: 0.03em;">MOTOR S&OP ENTERPRISE</span>
                <span style="width: 6px; height: 6px; border-radius: 50%; background: #16A34A; display: inline-block;"></span>
            </div>
            <div style="font-size: 0.70rem; color: var(--text-primary); margin-bottom: 1px; display: flex; justify-content: space-between;">
                <span>Corte: <b>{_sem_actual_hdr} · Piedra 24w</b></span>
            </div>
            <div style="font-size: 0.67rem; color: var(--text-secondary); display: flex; justify-content: space-between;">
                <span>Capacidad: <b>1,120 camas</b></span>
                <span style="color: #16A34A; font-weight: 600;">SQLite SSOT</span>
            </div>
        </div>
        """
        st.markdown(engine_card_html, unsafe_allow_html=True)

        # Footer Institucional Ejecutivo al Fondo del Panel Lateral (SAP Fiori Horizon)
        logo_foot = get_ingor_logo_svg("horizontal", height=18)
        credits_html = f"""
        <div class="sidebar-footer-card sidebar-expanded-only">
            <div class="sidebar-credits-card" style="background: var(--bg-surface); border: 1px solid var(--border-subtle); border-radius: 6px; padding: 6px 10px;">
                <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 2px; line-height: 1;">
                    <div style="display: flex; align-items: center;">
                        {logo_foot}
                    </div>
                    <div style="display: flex; align-items: center; gap: 3px;">
                        <span style="font-size: 0.62rem; font-weight: 700; color: #2563EB; background: rgba(0, 87, 210, 0.12); border: 1px solid var(--border-subtle); border-radius: 3px; padding: 0px 4px; letter-spacing: 0.02em;">v2.6 Enterprise</span>
                        <span style="width: 5px; height: 5px; border-radius: 50%; background: #16A34A; display: inline-block;" title="SQLite SSOT"></span>
                    </div>
                </div>
                <div style="font-size: 0.68rem; color: var(--text-secondary); margin-bottom: 1px; line-height: 1.2; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                    Arquitectura e Ingenier&iacute;a: <b style="color: var(--text-primary); font-weight: 700;">Ing. Oscar Robayo</b>
                </div>
                <div style="font-size: 0.66rem; color: var(--text-secondary); line-height: 1.2; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                    Licencia Corporativa: Jardines de Ch&iacute;a S.A.S.
                </div>
            </div>
        </div>
        """
        st.markdown(credits_html, unsafe_allow_html=True)

    return st.session_state["fiori_active_module"]


# ==============================================================================
# 2. CABECERA COMPACTA DE SECCIÓN (SIN BOTONES DE RELLENO)
# ==============================================================================
def render_fiori_app_header(
    breadcrumb: str,
    title: str,
    subtitle: str,
    floorplan_badge: str = "",
    status_badge: str = "Activo",
    status_type: str = "ok",
    module_key: str = "default",
    export_df: pd.DataFrame = None,
    export_filename: str = "Reporte_Planeacion.csv",
    status_tooltip: str = ""
) -> str:
    """
    Renderiza la Top Bar Ejecutiva Fija (Shellbar 48px) de alta densidad.
    Muestra título de plataforma, módulo activo e indicadores de contexto sin ocupar espacio extra.
    """
    import html
    user = get_current_user()
    user_role = user.get("rol", "Operador")
    today = date.today()
    iso_year, iso_week, _ = today.isocalendar()
    week_str = f"S{iso_week} • {iso_year}"

    badge_styles = {
        "ok": "background: rgba(22, 163, 74, 0.15); color: #16A34A; border: 1px solid rgba(22, 163, 74, 0.35); font-weight: 700;",
        "info": "background: rgba(37, 99, 235, 0.15); color: #2563EB; border: 1px solid rgba(37, 99, 235, 0.35); font-weight: 700;",
        "warn": "background: rgba(217, 119, 6, 0.15); color: #D97706; border: 1px solid rgba(217, 119, 6, 0.35); font-weight: 700;",
        "err": "background: rgba(220, 38, 38, 0.15); color: #DC2626; border: 1px solid rgba(220, 38, 38, 0.35); font-weight: 700;"
    }
    badge_style = badge_styles.get(status_type, badge_styles["info"])
    title_attr = f'title="{html.escape(status_tooltip)}"' if status_tooltip else f'title="{html.escape(status_badge)}"'

    logo_iso = get_ingor_logo_svg("isotipo", height=24)

    shellbar_html = f"""
    <div class="fiori-fixed-shellbar">
        <div class="shellbar-left" style="display: flex; align-items: center; gap: 8px;">
            {logo_iso}
            <span class="shellbar-brand-title" style="color: var(--text-primary); font-weight: 700; font-size: 0.95rem;">INGOR Planning</span>
            <span class="shellbar-sep" style="color: var(--text-secondary);">/</span>
            <span class="shellbar-module-badge" style="background: rgba(0, 87, 210, 0.12); color: var(--accent-primary, #0057D2); border: 1px solid var(--border-subtle);">{title}</span>
        </div>
        <div class="shellbar-right">
            <span class="shellbar-pill-week" style="background: var(--bg-surface); color: var(--text-primary); border: 1px solid var(--border-subtle);">{week_str}</span>
            <span class="shellbar-pill-role" style="background: var(--bg-surface); color: var(--text-secondary); border: 1px solid var(--border-subtle);">{user_role}</span>
            <span class="shellbar-pill-status" style="{badge_style}" {title_attr}>{status_badge}</span>
        </div>
    </div>
    """

    if "modo_comite" not in st.session_state:
        st.session_state["modo_comite"] = False
    if "executive_focus_mode" not in st.session_state:
        st.session_state["executive_focus_mode"] = False

    st.markdown(shellbar_html, unsafe_allow_html=True)
    return "Default"


# ==============================================================================
# 2.1 PIPELINE AGRONÓMICO S&OP (STEPPER DE CICLO DE VIDA)
# ==============================================================================
PIPELINE_STAGES = [
    {
        "fase": "1",
        "modulo": "Abastecimiento de Esquejes",
        "titulo": "1. Pedido en Piedra",
        "ventana": "+24w Congelada",
        "icono": "01"
    },
    {
        "fase": "2",
        "modulo": "Programación de Enraizamiento",
        "titulo": "2. Enraizamiento",
        "ventana": "W+3 Clavado/Frío",
        "icono": "02"
    },
    {
        "fase": "3",
        "modulo": "Capacidad y Ocupación",
        "titulo": "3. Trasplante a Suelo",
        "ventana": "1,120 Camas",
        "icono": "03"
    },
    {
        "fase": "4",
        "modulo": "Curvas e Índices (Campo)",
        "titulo": "4. Rendimiento",
        "ventana": "Curvas y Pilotos",
        "icono": "04"
    },
    {
        "fase": "5",
        "modulo": "Programación y Corte Diario",
        "titulo": "5. Corte y Madres",
        "ventana": "San Valentín/Madres",
        "icono": "05"
    }
]


def render_sop_pipeline_stepper(current_module: str):
    """
    Renderiza el Stepper Interactivo del Ciclo de Vida Agronómico S&OP.
    Permite visualizar la secuencia operativa natural y cambiar de fase con un solo clic.
    """
    with st.container():
        cols = st.columns(len(PIPELINE_STAGES))
        for idx, stage in enumerate(PIPELINE_STAGES):
            is_active = (current_module == stage["modulo"])
            border_col = "var(--accent-primary)" if is_active else "var(--border-subtle)"
            bg_col = "var(--accent-primary-subtle)" if is_active else "var(--bg-surface)"
            title_col = "var(--accent-primary)" if is_active else "var(--text-primary)"
            badge_icon = "▶" if is_active else stage["icono"]

            with cols[idx]:
                card_html = f"""
                <div style="background: {bg_col}; border: 1.5px solid {border_col}; border-radius: 6px; padding: 6px 10px; margin-bottom: 6px; box-shadow: var(--shadow-sm);">
                    <div style="display: flex; justify-content: space-between; align-items: center;">
                        <span style="font-size: 0.72rem; font-weight: 700; color: {title_col};">{stage['titulo']}</span>
                        <span style="font-size: 0.70rem;">{badge_icon}</span>
                    </div>
                    <div style="font-size: 0.68rem; color: var(--text-secondary); margin-top: 2px;">{stage['ventana']}</div>
                </div>
                """
                st.markdown(card_html, unsafe_allow_html=True)
                btn_type = "primary" if is_active else "secondary"
                if st.button(f"{stage['icono']} Fase {stage['fase']}", key=f"btn_step_stage_{idx}", type=btn_type, use_container_width=True):
                    st.session_state["fiori_active_module"] = stage["modulo"]
                    st.rerun()


# ==============================================================================
# 3. TARJETAS EJECUTIVAS ENRIQUECIDAS DEL CULTIVO (TABLERO GENERAL)
# ==============================================================================
def render_dashboard_kpi_cards(engine, db):
    """
    Renderiza las 4 Tarjetas Ejecutivas Enriquecidas del Tablero General en una sola fila:
    1. Variedades en Campo (% sobre catálogo y desglose por flor).
    2. Área Ocupada (% ocupación sobre 64,878 m² y área libre disponible).
    3. Lotes Sembrados (% capacidad sobre 1,120 camas y plantas promedio/lote).
    4. Plantas Vivas en Suelo (barra segmentada por flor y densidad plantas/m²).
    Incluye un desplegable discreto con el resumen tabular por tipo de flor.
    """
    from app.repositories.siembra_repository import SiembraRepository
    df_metrics, df_flor = SiembraRepository.obtener_resumen_ocupacion_suelo(engine)

    vars_activas = int(df_metrics['vars_activas'].iloc[0]) if not df_metrics.empty and pd.notnull(df_metrics['vars_activas'].iloc[0]) else 0
    total_camas = int(df_metrics['camas'].iloc[0]) if not df_metrics.empty and pd.notnull(df_metrics['camas'].iloc[0]) else 0
    total_plantas = int(df_metrics['plantas'].iloc[0]) if not df_metrics.empty and pd.notnull(df_metrics['plantas'].iloc[0]) else 0
    area_ocupada = float(df_metrics['area_ocupada'].iloc[0]) if not df_metrics.empty and pd.notnull(df_metrics['area_ocupada'].iloc[0]) else 0.0

    # Constantes operativas de capacidad dinámicas (desde config_provider)
    from app.core.config_provider import get_config
    cfg = get_config()
    AREA_TOTAL_M2 = cfg.get_area_m2()
    CAMAS_CAPACIDAD_TOTAL = cfg.get_capacidad_camas()

    pct_area = (area_ocupada / AREA_TOTAL_M2 * 100) if AREA_TOTAL_M2 > 0 else 0.0
    area_libre = max(0.0, AREA_TOTAL_M2 - area_ocupada)
    pct_camas = (total_camas / CAMAS_CAPACIDAD_TOTAL * 100) if CAMAS_CAPACIDAD_TOTAL > 0 else 0.0
    prom_plantas_lote = (total_plantas / total_camas) if total_camas > 0 else 0.0
    densidad_campo = (total_plantas / area_ocupada) if area_ocupada > 0 else 0.0

    # Desglose de flores para pie de tarjeta 1 y barra por tipo
    flower_parts = []
    for _, rf in df_flor.iterrows():
        flower_parts.append(f"{rf['Flor']}: {int(rf['Variedades'])}")
    footer_t1 = " • ".join(flower_parts) if flower_parts else "Sin datos de flores"

    # 0. Cálculo de esquejes en tránsito en bancos (SSOT: SQLite vía database_sync_service)
    total_esquejes_bancos = 0
    total_bandejas_bancos = 0
    camas_proyectadas_bancos = 0.0
    semanas_bancos_str = "3 semanas"
    try:
        from app.services.database_sync_service import obtener_ejecucion_enraizamiento_df
        from app.services.enraizamiento_service import normalizar_codigo_semana
        df_ej = obtener_ejecucion_enraizamiento_df(db)
        if not df_ej.empty and "Esquejes_Reales" in df_ej.columns:
            df_ej["Semana_Enraizamiento"] = df_ej["Semana_Enraizamiento"].astype(str).apply(normalizar_codigo_semana)
            df_ej = df_ej[df_ej["Semana_Enraizamiento"].str.len() >= 6]
            df_ej = df_ej.drop_duplicates(subset=["Semana_Enraizamiento", "Variedad"], keep="last")
            df_ej["Esquejes_Reales"] = pd.to_numeric(df_ej["Esquejes_Reales"], errors="coerce").fillna(0).astype(int)
            if "Bandejas_Reales" not in df_ej.columns:
                df_ej["Bandejas_Reales"] = (df_ej["Esquejes_Reales"] / 112.0).round().astype(int)
            else:
                df_ej["Bandejas_Reales"] = pd.to_numeric(df_ej["Bandejas_Reales"], errors="coerce").fillna(df_ej["Esquejes_Reales"] / 112.0).astype(int)
            if "Camas_Reales" not in df_ej.columns:
                df_ej["Camas_Reales"] = (df_ej["Esquejes_Reales"] / 4478.0).round(1)
            else:
                df_ej["Camas_Reales"] = pd.to_numeric(df_ej["Camas_Reales"], errors="coerce").fillna(df_ej["Esquejes_Reales"] / 4478.0).astype(float)
            df_con_datos = df_ej[df_ej["Esquejes_Reales"] > 0].groupby("Semana_Enraizamiento")[["Esquejes_Reales", "Bandejas_Reales", "Camas_Reales"]].sum().reset_index()
            if not df_con_datos.empty:
                ultimas_3 = df_con_datos.tail(3)
                total_esquejes_bancos = int(ultimas_3["Esquejes_Reales"].sum())
                total_bandejas_bancos = int(ultimas_3["Bandejas_Reales"].sum())
                camas_proyectadas_bancos = float(ultimas_3["Camas_Reales"].sum())
                semanas_bancos_str = " - ".join([f"S{str(s)[-2:]}" for s in ultimas_3["Semana_Enraizamiento"]])
    except Exception:
        pass

    # RENDERIZADO DE LAS 5 MINI-TARJETAS FIORI HORIZON (ESTÁNDAR COMPACTO UNIFICADO)
    from app.ui.styles import render_fiori_kpi_cards
    cards = [
        {
            "title": "Enraizamiento",
            "value": f"{total_esquejes_bancos:,}",
            "subvalue": "esquejes",
            "badge": semanas_bancos_str,
            "badge_bg": "#ECFDF5",
            "badge_color": "#047857",
            "subtext": f"{total_bandejas_bancos:,} bds • ~{camas_proyectadas_bancos:,.0f} camas proyectadas"
        },
        {
            "title": "Variedades Activas",
            "value": f"{vars_activas:,}",
            "subvalue": "variedades",
            "badge": f"{len(df_flor)} tipos",
            "badge_bg": "#EBF5ED",
            "badge_color": "#106333",
            "subtext": footer_t1
        },
        {
            "title": "Área Sembrada",
            "value": f"{area_ocupada:,.0f}",
            "subvalue": "m² en suelo",
            "badge": f"{pct_area:.1f}% uso",
            "badge_bg": "#E8F4FD",
            "badge_color": "#0057D2",
            "subtext": f"{area_libre:,.0f} m² libres ({100 - pct_area:.1f}%)"
        },
        {
            "title": "Camas Sembradas",
            "value": f"{total_camas:,}",
            "subvalue": "camas",
            "badge": f"{pct_camas:.1f}% techo",
            "badge_bg": "#FFF4E5",
            "badge_color": "#D97706",
            "subtext": f"Promedio: {prom_plantas_lote:,.0f} plantas/cama"
        },
        {
            "title": "Plantas en Suelo",
            "value": f"{total_plantas:,}",
            "subvalue": "plantas vivas",
            "badge": f"{densidad_campo:.1f} pl/m²",
            "badge_bg": "#F1F5F9",
            "badge_color": "#475569",
            "subtext": f"Densidad real: {densidad_campo:.1f} plantas/m²"
        }
    ]
    render_fiori_kpi_cards(cards, margin="4px 0 12px 0")

    # DESPLEGABLE DISCRETO CON LA TABLA RESUMEN POR TIPO DE FLOR
    with st.expander("Ver tabla resumen por Tipo de Flor", expanded=False):
        if not df_flor.empty:
            df_table = df_flor.copy()
            df_table.rename(columns={
                "Flor": "Tipo de Flor",
                "Variedades": "Variedades en Campo",
                "Lotes": "Lotes Sembrados",
                "Plantas": "Plantas Sembradas",
                "Area_m2": "Área Ocupada (m²)"
            }, inplace=True)
            df_table["% del Cultivo"] = (df_table["Plantas Sembradas"] / total_plantas * 100) if total_plantas > 0 else 0.0

            # Fila de totales consolidados
            tot_row = pd.DataFrame([{
                "Tipo de Flor": "TOTAL GENERAL",
                "Variedades en Campo": vars_activas,
                "Lotes Sembrados": total_camas,
                "Plantas Sembradas": total_plantas,
                "Área Ocupada (m²)": area_ocupada,
                "% del Cultivo": 100.0
            }])
            df_table = pd.concat([df_table, tot_row], ignore_index=True)

            from app.ui.styles import render_fiori_table_html
            render_fiori_table_html(
                df_table,
                total_col=None,
                total_row_val="TOTAL GENERAL",
                total_row_col="Tipo de Flor",
                format_dict={
                    "Variedades en Campo": "{:,.0f}",
                    "Lotes Sembrados": "{:,.0f}",
                    "Plantas Sembradas": "{:,.0f}",
                    "Área Ocupada (m²)": "{:,.1f} m²",
                    "% del Cultivo": "{:,.1f}%"
                },
                max_height="520px"
            )
        else:
            st.info("No hay datos de siembras registradas en el plano actual.")


def render_boton_impresion_directa(cedulas: list, disabled: bool = False, disabled_reason: str = None) -> None:
    """Renderiza el botón de impresión directa JS en el navegador vía Streamlit."""
    import streamlit.components.v1 as components
    from app.services.cedula_service import generar_html_boton_impresion_directa
    html_str = generar_html_boton_impresion_directa(cedulas, disabled, disabled_reason)
    if html_str:
        components.html(html_str, height=44)




