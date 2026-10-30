with open('app/ui/fiori_components.py', 'r', encoding='utf-8') as f:
    fc_text = f.read()

# Let's inspect render_fiori_app_header in fiori_components.py
target_func = '''def render_fiori_app_header(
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
    Muestra únicamente la cabecera limpia y directa de la sección activa:
    ruta, título claro, descripción de una línea, semana operativa y medalla de estado.
    """
    today = date.today()
    iso_year, iso_week, _ = today.isocalendar()
    week_str = f"📅 Semana {iso_week} • {iso_year}"

    badge_cls = {
        "ok": "sap-badge-ok",
        "info": "sap-badge-info",
        "warn": "sap-badge-warn",
        "err": "sap-badge-err"
    }.get(status_type, "sap-badge-info")

    header_html = f"""
    <div class="fiori-app-header-box" style="margin-bottom: 14px; padding: 14px 20px;">
        <div class="fiori-app-header-top">
            <div>
                <div class="fiori-app-breadcrumb">{breadcrumb}</div>
                <h1 class="fiori-app-title" style="margin: 2px 0 4px 0; font-size: 1.45rem;">{title}</h1>
                <p class="fiori-app-subtitle" style="margin: 0;">{subtitle}</p>
            </div>
            <div class="fiori-app-badges" style="display: flex; gap: 8px; align-items: center;">
                <span class="sap-badge sap-badge-info" style="font-weight: 600; font-size: 0.78rem; border: 1px solid #B8D6F5; background-color: #E8F4FD; color: #0057D2;">{week_str}</span>
                <span class="sap-badge {badge_cls}">{status_badge}</span>
            </div>
        </div>
    </div>
    """
    st.markdown(header_html, unsafe_allow_html=True)
    return "Default"'''

new_func = '''def render_fiori_app_header(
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
    Renderiza la información del módulo directamente en la Barra Superior Shellbar (azul corporativa fija),
    evitando que se oculte al hacer scroll y aprovechando el espacio al 100%.
    """
    today = date.today()
    iso_year, iso_week, _ = today.isocalendar()
    week_str = f"📅 S{iso_week} • {iso_year}"

    badge_cls = {
        "ok": "sap-badge-ok",
        "info": "sap-badge-info",
        "warn": "sap-badge-warn",
        "err": "sap-badge-err"
    }.get(status_type, "sap-badge-info")

    # Inyectar el contenido dinámico del módulo dentro de la barra superior fija (stHeader)
    # y mostrar un banner sticky integrado de alto contraste
    header_html = f"""
    <div class="fiori-unified-shell-banner">
        <div class="fiori-shell-content-left">
            <span class="fiori-shell-breadcrumb">{breadcrumb}</span>
            <div class="fiori-shell-title-row">
                <span class="fiori-shell-page-title">{title}</span>
                <span class="fiori-shell-subtitle-sep">•</span>
                <span class="fiori-shell-subtitle-text">{subtitle}</span>
            </div>
        </div>
        <div class="fiori-shell-content-right">
            <span class="sap-badge sap-badge-info fiori-shell-week-badge">{week_str}</span>
            <span class="sap-badge {badge_cls} fiori-shell-status-badge">{status_badge}</span>
        </div>
    </div>
    """
    st.markdown(header_html, unsafe_allow_html=True)
    return "Default"'''

assert target_func in fc_text, "target_func not found in fiori_components.py"
fc_text = fc_text.replace(target_func, new_func, 1)

with open('app/ui/fiori_components.py', 'w', encoding='utf-8') as f:
    f.write(fc_text)

print("fiori_components.py updated with unified shell header!")

