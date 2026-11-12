"""
Componentes Visuales Limpios de la Plataforma de Planeación (En Lenguaje Ciudadano).
Diseñados para ofrecer una interfaz despejada, directa al grano y sin elementos repetidos:
1. Navegación única en el menú lateral izquierdo con nombres claros.
2. Cabecera compacta de sección (título, descripción de una línea y estado).
3. Tarjetas de resumen del cultivo actual en el Tablero General (gráfica por flor, Top 5 variedades y tabla consolidada).
"""

import os
from datetime import date
import streamlit as st
import pandas as pd
from app.core.auth import get_current_user, get_allowed_modules, logout_user


PAGE_FRIENDLY_LABELS = {
    "Dashboard General": ":material/dashboard: Tablero General",
    "ForeCast y Exportación": ":material/trending_up: Proyección de Cosecha",
    "Programación Diaria y Temporadas": ":material/event_available: Corte y Temporadas",
    "Plan de Producción (MVA)": ":material/inventory_2: Plan Maestro de Producción",
    "Ocupación de Área y Capacidad": ":material/grid_view: Ocupación",
    "Pedido Material Vegetal": ":material/eco: Pedido de Esquejes",
    "Plan de Enraizamiento": ":material/category: Plan de Enraizamiento",
    "Curvas e Índices (Campo)": ":material/timeline: Rendimiento en Campo",
    "Calibración de Curvas": ":material/tune: Ajuste y Precisión",
    "Gestión de Usuarios": ":material/admin_panel_settings: Gestión de Usuarios"
}

ALL_MODULES = list(PAGE_FRIENDLY_LABELS.keys())


def init_fiori_state(allowed_modules=None):
    """Inicializa el módulo activo por defecto según los permisos del usuario."""
    valid_modules = allowed_modules if allowed_modules else ALL_MODULES
    if "fiori_active_module" not in st.session_state or st.session_state["fiori_active_module"] not in valid_modules:
        st.session_state["fiori_active_module"] = valid_modules[0] if valid_modules else "Dashboard General"


def navigate_to_module(module_name: str, allowed_modules=None):
    """Cambia a la sección seleccionada respetando RBAC."""
    valid_modules = allowed_modules if allowed_modules else ALL_MODULES
    if module_name not in valid_modules:
        module_name = valid_modules[0] if valid_modules else "Dashboard General"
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
        allowed = ["Dashboard General"]

    init_fiori_state(allowed)
    active_mod = st.session_state["fiori_active_module"]
    if active_mod not in allowed:
        active_mod = allowed[0]
        st.session_state["fiori_active_module"] = active_mod

    today = date.today()
    iso_year, iso_week, _ = today.isocalendar()

    with st.sidebar:
        # 1. Monograma de marca exclusivo para modo riel (64px)
        st.markdown('<div class="sidebar-rail-brand"><span class="monogram-sop-shellbar" style="width: 28px; height: 28px; font-size: 10px; margin-right: 0;">S&OP</span></div>', unsafe_allow_html=True)

        # 2. Encabezado completo visible únicamente en modo expandido (240px)
        sidebar_header_html = f"""
        <div class="sidebar-expanded-only">
            <div style="display: flex; align-items: center; gap: 8px; margin-bottom: 2px;">
                <span class="monogram-sop-shellbar" style="width: 24px; height: 24px; font-size: 9px; margin-right: 0;">S&OP</span>
                <span style="font-weight: 700; font-size: 1.05rem; color: var(--text-primary); letter-spacing: -0.01em;">INGOR Planning</span>
            </div>
            <div style="font-size: 0.74rem; color: var(--text-secondary); margin-bottom: 6px;">Integrated S&OP Platform</div>
            <div class="fiori-sidebar-week-pill">Semana {iso_week} • {iso_year}</div>
        </div>
        """
        st.markdown(sidebar_header_html, unsafe_allow_html=True)

        # Tarjeta de Usuario Corporativo y Logout (Solo en modo expandido)
        if user and user.get("username"):
            st.markdown(
                f"""
                <div class="sidebar-expanded-only" style="background: linear-gradient(180deg, #FFFFFF 0%, #F1F5F9 100%); border: 1px solid #CBD5E1; border-radius: 6px; padding: 10px 12px; margin-top: 8px; margin-bottom: 8px; box-shadow: inset 0 1px 0 #FFFFFF, 0 1px 3px rgba(15, 23, 42, 0.05);">
                    <div style="font-size: 0.86rem; font-weight: 600; color: var(--text-primary); white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">{user.get('nombre', user.get('username'))}</div>
                    <div style="display: flex; justify-content: space-between; align-items: center; margin-top: 6px;">
                        <span style="font-size: 0.72rem; padding: 2px 7px; background: #EFF6FF; color: #1D4ED8; border: 1px solid #BFDBFE; border-radius: 4px; font-weight: 600;">{user.get('rol', 'Operador')}</span>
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

        # Ficha técnica de autoría y créditos empresariales (Solo modo expandido)
        credits_html = """
        <div class="sidebar-expanded-only sidebar-credits-card">
            <div style="font-weight: 700; font-size: 0.80rem; color: var(--text-primary); letter-spacing: -0.01em;">INGOR Planning</div>
            <div style="font-size: 0.70rem; color: var(--text-secondary); margin-top: 2px;">Diseño y Desarrollo de Plataforma:</div>
            <div style="font-size: 0.78rem; font-weight: 700; color: var(--accent-primary); margin-top: 1px;">Ing. Oscar Robayo</div>
            <div style="font-size: 0.67rem; color: var(--text-muted); margin-top: 4px; border-top: 1px solid var(--border-subtle); padding-top: 4px;">
                v2.6 Enterprise • © 2026 INGOR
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
    export_filename: str = "Reporte_Planeacion.csv"
) -> str:
    """
    Renderiza la Top Bar Ejecutiva Fija (Shellbar 48px) de alta densidad.
    Muestra título de plataforma, módulo activo e indicadores de contexto sin ocupar espacio extra.
    """
    user = get_current_user()
    user_role = user.get("rol", "Operador")
    today = date.today()
    iso_year, iso_week, _ = today.isocalendar()
    week_str = f"S{iso_week} • {iso_year}"

    badge_styles = {
        "ok": "background: #ECFDF5; color: #047857; border: 1px solid #6EE7B7; font-weight: 700;",
        "info": "background: #EFF6FF; color: #1D4ED8; border: 1px solid #93C5FD; font-weight: 700;",
        "warn": "background: #FFFBEB; color: #B45309; border: 1px solid #FCD34D; font-weight: 700;",
        "err": "background: #FEF2F2; color: #B91C1C; border: 1px solid #FCA5A5; font-weight: 700;"
    }
    badge_style = badge_styles.get(status_type, badge_styles["info"])

    shellbar_html = f"""
    <div class="fiori-fixed-shellbar">
        <div class="shellbar-left">
            <span class="monogram-sop-shellbar">S&OP</span>
            <span class="shellbar-brand-title">INGOR Planning</span>
            <span class="shellbar-sep">/</span>
            <span class="shellbar-module-badge">{title}</span>
        </div>
        <div class="shellbar-right">
            <span class="shellbar-pill-week">{week_str}</span>
            <span class="shellbar-pill-role">{user_role}</span>
            <span class="shellbar-pill-status" style="{badge_style}">{status_badge}</span>
        </div>
    </div>
    """
    st.markdown(shellbar_html, unsafe_allow_html=True)
    return "Default"


# ==============================================================================
# 2.1 PIPELINE AGRONÓMICO S&OP (STEPPER DE CICLO DE VIDA)
# ==============================================================================
PIPELINE_STAGES = [
    {
        "fase": "1",
        "modulo": "Pedido Material Vegetal",
        "titulo": "1. Pedido en Piedra",
        "ventana": "+24w Congelada",
        "icono": "01"
    },
    {
        "fase": "2",
        "modulo": "Plan de Enraizamiento",
        "titulo": "2. Enraizamiento",
        "ventana": "W+3 Clavado/Frío",
        "icono": "02"
    },
    {
        "fase": "3",
        "modulo": "Ocupación de Área y Capacidad",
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
        "modulo": "Programación Diaria y Temporadas",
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
# 2.2 BARRA DE FILTRO GLOBAL INTELIGENTE (SMART GLOBAL SCOPE BAR)
# ==============================================================================
def render_global_scope_bar():
    """
    Barra persistente y sutil de ámbito global con Streamlit Pills:
    Filtro por especie de flor y horizonte temporal S&OP sincronizado en st.session_state.
    """
    with st.container(border=True):
        col_scope1, col_scope2 = st.columns([1.2, 1.8])
        with col_scope1:
            sel_flor = st.pills(
                "Especie / Flor:",
                options=["Todas", "Cushion", "Daisy", "Novelty"],
                default=st.session_state.get("global_scope_flor", "Todas"),
                key="pills_global_flor"
            )
            st.session_state["global_scope_flor"] = sel_flor or "Todas"

        with col_scope2:
            sel_horiz = st.pills(
                "Horizonte S&OP:",
                options=["13 Semanas (Cierre)", "24 Semanas (Piedra)", "52 Semanas (Anual)"],
                default=st.session_state.get("global_scope_horizonte", "24 Semanas (Piedra)"),
                key="pills_global_horizonte"
            )
            st.session_state["global_scope_horizonte"] = sel_horiz or "24 Semanas (Piedra)"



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
    df_metrics = pd.read_sql(
        """
        SELECT 
            count(distinct s.variedad_id) as vars_activas,
            count(s.id) as camas, 
            sum(s.plantas_sembradas) as plantas, 
            sum(s.area_m2) as area_ocupada 
        FROM siembras s
        """,
        engine
    )

    df_flor = pd.read_sql(
        """
        SELECT v.flor as "Flor",
               count(distinct v.id) as "Variedades",
               count(s.id) as "Lotes",
               sum(s.plantas_sembradas) as "Plantas",
               round(sum(s.area_m2), 1) as "Area_m2"
        FROM siembras s
        JOIN variedades v ON s.variedad_id = v.id
        GROUP BY v.flor
        ORDER BY "Plantas" DESC
        """,
        engine
    )

    vars_activas = int(df_metrics['vars_activas'].iloc[0]) if not df_metrics.empty and pd.notnull(df_metrics['vars_activas'].iloc[0]) else 0
    total_camas = int(df_metrics['camas'].iloc[0]) if not df_metrics.empty and pd.notnull(df_metrics['camas'].iloc[0]) else 0
    total_plantas = int(df_metrics['plantas'].iloc[0]) if not df_metrics.empty and pd.notnull(df_metrics['plantas'].iloc[0]) else 0
    area_ocupada = float(df_metrics['area_ocupada'].iloc[0]) if not df_metrics.empty and pd.notnull(df_metrics['area_ocupada'].iloc[0]) else 0.0

    # Constantes operativas de capacidad
    AREA_TOTAL_M2 = 64878.0
    CAMAS_CAPACIDAD_TOTAL = 1120

    pct_area = (area_ocupada / AREA_TOTAL_M2 * 100) if AREA_TOTAL_M2 > 0 else 0.0
    area_libre = max(0.0, AREA_TOTAL_M2 - area_ocupada)
    pct_camas = (total_camas / CAMAS_CAPACIDAD_TOTAL * 100) if CAMAS_CAPACIDAD_TOTAL > 0 else 0.0
    prom_plantas_lote = (total_plantas / total_camas) if total_camas > 0 else 0.0
    densidad_campo = (total_plantas / area_ocupada) if area_ocupada > 0 else 0.0

    # Desglose de flores para pie de tarjeta 1 y barra por especie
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
        if df_ej.empty and os.path.exists("Ejecucion_Real_Enraizamiento.csv"):
            df_ej = pd.read_csv("Ejecucion_Real_Enraizamiento.csv", encoding="utf-8")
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
            "badge": f"{len(df_flor)} especies",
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
                max_height="280px"
            )
        else:
            st.info("No hay datos de siembras registradas en el plano actual.")



