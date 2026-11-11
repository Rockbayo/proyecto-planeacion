"""
Sistema de Diseño Corporativo: Invernadero Industrial (High-Contrast Responsive UI)
Especializado para Streamlit Enterprise:
- Alineado 100% con .streamlit/config.toml (Base Dark, Slate & Emerald).
- Accesibilidad WCAG AAA: Texto #F8FAFC de máxima legibilidad, fondos #0F172A / #1E293B.
- Cero superposiciones o hacks de encabezado fijo que tapen contenidos o rompan el scroll.
- Componentes altamente responsivos (Flexbox, CSS Grid y scroll horizontal limpio).
"""

import streamlit as st
import html
import re

CSS_SOP_PROFESIONAL = """
<style>
/* ====================================================================
   1. VARIABLES DE TEMA CORPORATIVO - INVERNADERO INDUSTRIAL (DARK SLATE)
   ==================================================================== */
:root {
    --app-bg-canvas: #0F172A;
    --app-bg-surface: #1E293B;
    --app-bg-elevated: #334155;
    --app-border: #334155;
    --app-border-subtle: #1E293B;
    --app-text-primary: #F8FAFC;
    --app-text-secondary: #94A3B8;
    --app-text-muted: #64748B;
    --app-accent-green: #10B981;
    --app-accent-blue: #38BDF8;
    --app-accent-amber: #F59E0B;
    --app-accent-red: #EF4444;
}

/* ====================================================================
   2. REGLAS BASE DE ALTO CONTRASTE Y TIPOGRAFÍA
   ==================================================================== */
html, body, .stApp {
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif !important;
    font-size: 15px !important;
    color: var(--app-text-primary) !important;
}

/* Eliminar hacks invasivos de posición fija en el header de Streamlit */
header[data-testid="stHeader"] {
    background: transparent !important;
    height: 2.75rem !important;
    z-index: 100 !important;
}

/* Encabezados de Alto Contraste */
h1, h2, h3, h4, h5, h6, .stHeading, [data-testid="stHeading"] {
    color: #F8FAFC !important;
    font-weight: 700 !important;
    letter-spacing: -0.015em !important;
}

p, span, label, [data-testid="stMarkdownContainer"] p, [data-testid="stText"] {
    color: #F8FAFC !important;
    line-height: 1.5 !important;
}

.stCaption, small, [data-testid="stCaptionContainer"] p, [data-testid="stWidgetLabel"] small {
    color: #94A3B8 !important;
    font-size: 0.82rem !important;
}

/* ====================================================================
   3. CONTENEDORES CON BORDE Y TARJETAS (st.container(border=True))
   ==================================================================== */
div[data-testid="stVerticalBlockBorderWrapper"] {
    background-color: #1E293B !important;
    border: 1px solid #334155 !important;
    border-radius: 8px !important;
    box-shadow: 0 2px 4px rgba(0, 0, 0, 0.25) !important;
    padding: 1.15rem !important;
    margin-bottom: 0.85rem !important;
}

.cs-card {
    background-color: #1E293B !important;
    border: 1px solid #334155 !important;
    border-left: 3px solid #10B981 !important;
    border-radius: 8px !important;
    padding: 1.25rem !important;
    margin-bottom: 1rem !important;
    box-shadow: 0 2px 4px rgba(0, 0, 0, 0.25) !important;
}

/* ====================================================================
   4. WIDGETS Y MÉTRICAS NATIVAS DE STREAMLIT (st.metric)
   ==================================================================== */
div[data-testid="stMetric"] {
    background-color: #1E293B !important;
    border: 1px solid #334155 !important;
    border-radius: 8px !important;
    padding: 12px 16px !important;
    box-shadow: 0 1px 3px rgba(0, 0, 0, 0.2) !important;
}

div[data-testid="stMetricLabel"] {
    color: #94A3B8 !important;
    font-size: 0.82rem !important;
    font-weight: 600 !important;
    text-transform: uppercase !important;
    letter-spacing: 0.03em !important;
}

div[data-testid="stMetricValue"] {
    color: #F8FAFC !important;
    font-size: 1.55rem !important;
    font-weight: 700 !important;
}

/* ====================================================================
   5. PESTAÑAS (st.tabs) Y EXPANDERS (st.expander)
   ==================================================================== */
div[data-baseweb="tab-list"] {
    border-bottom: 2px solid #334155 !important;
    gap: 8px !important;
}

div[data-baseweb="tab"] {
    color: #94A3B8 !important;
    font-weight: 600 !important;
    font-size: 0.90rem !important;
    padding: 8px 16px !important;
    border-radius: 6px 6px 0 0 !important;
}

div[data-baseweb="tab"][aria-selected="true"] {
    color: #10B981 !important;
    border-bottom: 2px solid #10B981 !important;
    background-color: rgba(16, 185, 129, 0.08) !important;
}

details[data-testid="stExpander"] {
    background-color: #1E293B !important;
    border: 1px solid #334155 !important;
    border-radius: 8px !important;
    margin-bottom: 0.75rem !important;
}

details[data-testid="stExpander"] summary {
    color: #F8FAFC !important;
    font-weight: 600 !important;
}

/* ====================================================================
   6. TABLAS DE DATOS EJECUTIVAS (.fiori-table)
   ==================================================================== */
.fiori-table-container {
    overflow: auto;
    overscroll-behavior: contain;
    border: 1px solid #334155;
    border-radius: 8px;
    background: #1E293B;
    box-shadow: 0 2px 6px rgba(0, 0, 0, 0.25);
    margin-bottom: 14px;
}

.fiori-table {
    width: 100%;
    border-collapse: collapse;
    font-size: 0.84rem;
    color: #F8FAFC;
    background-color: #1E293B;
}

.fiori-table thead tr {
    background: #0F172A;
    border-bottom: 2px solid #334155;
    position: sticky;
    top: 0;
    z-index: 10;
}

.fiori-table th {
    padding: 10px 12px;
    font-weight: 700;
    color: #F8FAFC;
    white-space: nowrap;
    border-right: 1px solid #334155;
    background: #0F172A;
    font-size: 0.82rem;
}

.fiori-table th.th-total {
    background-color: #10B981 !important;
    color: #0F172A !important;
    font-weight: 800 !important;
}

.fiori-table tbody tr {
    border-bottom: 1px solid #273549;
}

.fiori-table tbody tr:nth-child(even) {
    background-color: #1E293B;
}

.fiori-table tbody tr:nth-child(odd) {
    background-color: #172131;
}

.fiori-table tbody tr:hover {
    background-color: #2D3D52;
}

.fiori-table td {
    padding: 8px 12px;
    white-space: nowrap;
    border-right: 1px solid #273549;
    color: #F8FAFC;
}

.fiori-table td.td-num {
    text-align: right;
    font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
    font-weight: 500;
}

.fiori-table td.td-meta {
    font-weight: 600;
    color: #F8FAFC;
}

.fiori-table td.td-total-col {
    background-color: rgba(16, 185, 129, 0.08) !important;
    font-weight: 700 !important;
    color: #10B981 !important;
    text-align: right;
    font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
}

.fiori-table tr.tr-total-general {
    background-color: rgba(16, 185, 129, 0.15) !important;
    border-top: 2px solid #10B981 !important;
    border-bottom: 2px solid #10B981 !important;
    font-weight: 800 !important;
}

.fiori-table tr.tr-total-general td {
    color: #10B981 !important;
    font-weight: 800 !important;
}

/* ====================================================================
   7. BOTONES Y CONTROLES DE FORMULARIO
   ==================================================================== */
button[data-testid="stBaseButton-primary"] {
    background-color: #10B981 !important;
    color: #0F172A !important;
    border: none !important;
    font-weight: 700 !important;
    border-radius: 6px !important;
}

button[data-testid="stBaseButton-secondary"] {
    background-color: #1E293B !important;
    color: #F8FAFC !important;
    border: 1px solid #334155 !important;
    border-radius: 6px !important;
}

/* Insignias Semánticas (.sap-badge) */
.sap-badge {
    display: inline-flex;
    align-items: center;
    padding: 3px 8px;
    border-radius: 6px;
    font-size: 0.74rem;
    font-weight: 600;
}

.sap-badge-ok {
    background: rgba(16, 185, 129, 0.15);
    color: #10B981;
    border: 1px solid rgba(16, 185, 129, 0.35);
}

.sap-badge-info {
    background: rgba(56, 189, 248, 0.15);
    color: #38BDF8;
    border: 1px solid rgba(56, 189, 248, 0.35);
}

.sap-badge-warn {
    background: rgba(245, 158, 11, 0.15);
    color: #FBBF24;
    border: 1px solid rgba(245, 158, 11, 0.35);
}

.sap-badge-err {
    background: rgba(239, 68, 68, 0.15);
    color: #F87171;
    border: 1px solid rgba(239, 68, 68, 0.35);
}

/* Scrollbar Corporativa Sutil */
::-webkit-scrollbar {
    width: 7px;
    height: 7px;
}
::-webkit-scrollbar-track {
    background: #0F172A;
}
::-webkit-scrollbar-thumb {
    background: #334155;
    border-radius: 4px;
}
::-webkit-scrollbar-thumb:hover {
    background: #475569;
}
</style>
"""


def aplicar_tema_invernadero_industrial():
    """Inyecta el Sistema Visual Invernadero Industrial Dark en Streamlit."""
    st.markdown(CSS_SOP_PROFESIONAL, unsafe_allow_html=True)


aplicar_tema_sop_ejecutivo = aplicar_tema_invernadero_industrial


def estilizar_figura_plotly(fig):
    """
    Aplica el estándar visual Invernadero Industrial Dark a figuras Plotly:
    lienzo transparente, texto blanco (#F8FAFC), rejilla sutil (#334155) y paleta corporativa.
    """
    fig.update_layout(
        paper_bgcolor='rgba(0, 0, 0, 0)',
        plot_bgcolor='rgba(0, 0, 0, 0)',
        font=dict(color='#F8FAFC', family="system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif"),
        colorway=[
            '#10B981',  # Esmeralda / Brote Principal
            '#38BDF8',  # Celeste / Demanda S&OP
            '#FBBF24',  # Ámbar / Enraizamiento
            '#A78BFA',  # Púrpura / Variedades Especiales
            '#F472B6',  # Rosa / Flores
            '#EF4444',  # Rojo / Techo Capacidad
            '#94A3B8'   # Gris Pizarra / Referencia
        ],
        xaxis=dict(
            gridcolor='#334155',
            zerolinecolor='#475569',
            tickfont=dict(color='#94A3B8', size=11),
            title_font=dict(color='#F8FAFC', size=12)
        ),
        yaxis=dict(
            gridcolor='#334155',
            zerolinecolor='#475569',
            tickfont=dict(color='#94A3B8', size=11),
            title_font=dict(color='#F8FAFC', size=12)
        ),
        legend=dict(
            font=dict(color='#F8FAFC', size=11),
            bgcolor='rgba(30, 41, 59, 0.90)',
            bordercolor='#334155',
            borderwidth=1
        )
    )
    return fig


def generar_sparkline_svg(valores: list[float], color: str = "#10B981", height: int = 30, width: int = 110) -> str:
    """
    Genera un micro-gráfico de tendencia SVG ultraligero (<1ms, 0 latencia).
    Se incrusta directamente en tarjetas KPI sin scripts externos.
    """
    if not valores or len(valores) < 2:
        return ""
    min_v, max_v = min(valores), max(valores)
    rango = (max_v - min_v) if max_v != min_v else 1.0
    puntos = []
    dx = width / max(1, len(valores) - 1)
    for i, v in enumerate(valores):
        x = i * dx
        y = height - ((v - min_v) / rango * (height - 8)) - 4
        puntos.append(f"{x:.1f},{y:.1f}")
    polyline_pts = " ".join(puntos)
    last_pt = puntos[-1].split(",")
    last_x, last_y = last_pt[0], last_pt[1]
    area_path = f"M 0,{height} L {polyline_pts} L {width:.1f},{height} Z"
    return (
        f'<svg width="{width}" height="{height}" style="overflow: visible; display: inline-block; vertical-align: middle;">'
        f'<path d="{area_path}" fill="{color}" fill-opacity="0.18" />'
        f'<polyline fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" points="{polyline_pts}" />'
        f'<circle cx="{last_x}" cy="{last_y}" r="3.5" fill="{color}" stroke="#1E293B" stroke-width="1.5" />'
        f'</svg>'
    )


PALETA_INVERNADERO = {
    "fondo_app": "#0F172A",
    "fondo_panel": "#1E293B",
    "borde_metalico": "#334155",
    "plan_demanda": "#38BDF8",
    "forecast_oferta": "#10B981",
    "enraizamiento": "#FBBF24",
    "alerta_techo": "#EF4444",
    "neutro": "#94A3B8",
    "texto_titulos": "#F8FAFC",
    "texto_cuerpo": "#F8FAFC"
}

PALETA_EJECUTIVA = PALETA_INVERNADERO
PALETA_SAP = PALETA_INVERNADERO


def sanitize_html(text: str) -> str:
    """Sanitiza cadenas de texto para prevenir inyecciones HTML / XSS."""
    if text is None:
        return ""
    return html.escape(str(text))


def render_sap_shellbar(active_module: str = "Dashboard General", user_name: str = "Planificador Maestro", user_role: str = "Operaciones"):
    """Compatibilidad: Barra superior renderizada limpiamente."""
    pass


def render_sap_page_header(breadcrumb: str, title: str, subtitle: str, actions_html: str = ""):
    """Renderiza encabezado institucional responsive."""
    safe_bc = sanitize_html(breadcrumb)
    safe_tit = sanitize_html(title)
    safe_sub = sanitize_html(subtitle)
    html_str = f"""
    <div style="background: #1E293B; border: 1px solid #334155; border-radius: 8px; padding: 14px 18px; margin-bottom: 16px;">
        <div style="font-size: 0.72rem; font-weight: 700; color: #10B981; text-transform: uppercase; margin-bottom: 3px;">{safe_bc}</div>
        <h2 style="margin: 0; font-size: 1.30rem; color: #F8FAFC; font-weight: 700;">{safe_tit}</h2>
        <div style="font-size: 0.82rem; color: #94A3B8; margin-top: 3px;">{safe_sub}</div>
    </div>
    """
    st.markdown(html_str, unsafe_allow_html=True)


def render_sap_badge(texto: str, tipo: str = "info") -> str:
    """Genera el HTML para una insignia institucional (.sap-badge)."""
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


badge_variedad = lambda nombre, tipo_color="azul": render_sap_badge(nombre, tipo_color)


def render_sap_alert(tipo: str, mensaje: str):
    """Renderiza una alerta semántica accesible institucional."""
    t = tipo.lower()
    if t in ["success", "ok", "verde"]:
        st.success(mensaje)
    elif t in ["error", "err", "rojo"]:
        st.error(mensaje)
    elif t in ["warning", "warn", "ambar", "amarillo"]:
        st.warning(mensaje)
    else:
        st.info(mensaje)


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
    Renderiza una tabla ejecutiva de alta estética basada en Invernadero Industrial Dark.
    - Encabezados fijados (sticky) con fondo #0F172A y texto #F8FAFC.
    - Fila de TOTAL GENERAL fijada con estilo esmeralda (#10B981).
    - Columna de TOTAL destacada en negrita (800).
    - Números formateados con coma de miles y tipografía monospace.
    - Totalmente responsive con scroll horizontal y vertical suave.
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

    html_parts = []
    style_container = f'max-height: {max_height}; overscroll-behavior: contain;' if max_height else 'overscroll-behavior: contain;'
    html_parts.append(f'<div class="fiori-table-container" style="{style_container}">')
    html_parts.append('<table class="fiori-table">')

    # thead
    html_parts.append('<thead><tr>')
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
        html_parts.append(f'<th class="{th_cls}" style="{final_style}">{c}</th>')
    html_parts.append('</tr></thead><tbody>')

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
        html_parts.append(f'<tr class="{tr_cls}">')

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
                    bar_col = '#EF4444'  # Rojo
                elif pct_clamp >= 95.0:
                    bar_col = '#F97316'  # Naranja
                elif pct_clamp >= 80.0:
                    bar_col = '#10B981'  # Verde
                elif pct_clamp > 0.0:
                    bar_col = '#38BDF8'  # Celeste
                else:
                    bar_col = '#64748B'  # Gris

                bar_html = (
                    f'<div style="display: flex; align-items: center; gap: 8px; width: 100%; min-width: 120px;">'
                    f'<div style="flex: 1; background-color: #334155; height: 8px; border-radius: 4px; overflow: hidden;">'
                    f'<div style="width: {pct_clamp:.1f}%; height: 100%; background-color: {bar_col}; border-radius: 4px;"></div>'
                    f'</div>'
                    f'<span style="font-weight: 700; font-size: 0.80rem; min-width: 44px; text-align: right; color: #F8FAFC;">{pct:.1f}%</span>'
                    f'</div>'
                )
                html_parts.append(f'<td style="min-width: 140px; {td_extra}">{bar_html}</td>')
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
                            inline_style += " color: #F87171; font-weight: 700; background-color: rgba(239, 68, 68, 0.15);"
                        elif n > 500:
                            inline_style += " color: #10B981; font-weight: 700; background-color: rgba(16, 185, 129, 0.15);"
                        else:
                            inline_style += " color: #94A3B8; font-weight: 500;"
                    except Exception:
                        pass
                elif highlight_pct and "%" in c:
                    try:
                        n = float(val)
                        col_c = '#10B981' if n >= 95 else ('#FBBF24' if n >= 85 else '#F87171')
                        inline_style += f" color: {col_c}; font-weight: 700;"
                    except Exception:
                        pass

                html_parts.append(f'<td class="{td_cls}" style="{inline_style.strip()}">{val_str}</td>')
            else:
                td_cls = "td-meta"
                val_disp = str(val) if pd.notna(val) else ""
                if "🎯" in val_disp or "Prog" in val_disp:
                    badge_html = f'<span style="background-color: rgba(56, 189, 248, 0.15); color: #38BDF8; padding: 2px 8px; border-radius: 4px; font-weight: 700; font-size: 0.8rem; border: 1px solid rgba(56, 189, 248, 0.3);">{val_disp}</span>'
                    html_parts.append(f'<td class="{td_cls}" style="text-align: center; {td_extra}">{badge_html}</td>')
                else:
                    html_parts.append(f'<td class="{td_cls}" style="{td_extra}">{val_disp}</td>')

        html_parts.append('</tr>')

    html_parts.append('</tbody></table></div>')
    st.markdown("".join(html_parts), unsafe_allow_html=True)


def render_fiori_status_band(items: list, margin: str = "4px 0 10px 0"):
    """Renderiza una fila de mini-tarjetas ejecutivas dark compactas."""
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

            subtext = ""
            small_match = re.search(r"<small[^>]*>(.*?)</small>", val_raw, re.IGNORECASE)
            if small_match:
                subtext = small_match.group(1).strip("() ")
                val_raw = val_raw[:small_match.start()] + val_raw[small_match.end():]

            color_match = re.search(r"color:\s*([#A-Za-z0-9]+)", val_raw)
            custom_color = color_match.group(1) if color_match else None

            text_clean = re.sub(r"<[^>]+>", "", val_raw).strip()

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
    Renderiza una fila de Mini-Tarjetas Ejecutivas Dark Slate compactas (~56px - 64px).
    Tipografía de alto impacto, micro-badges de estado y métricas directas sin textos recortados.
    """
    if not cards:
        return

    cards_html = []
    for card in cards:
        title = html.escape(str(card.get('title', '')))
        raw_val = str(card.get('value', ''))
        val_html = raw_val if ("<" in raw_val and ">" in raw_val) else html.escape(raw_val)

        subval = card.get('subvalue', '')
        subval_html = f' <small style="font-size: 0.74rem; font-weight: 500; color: #94A3B8;">{html.escape(str(subval))}</small>' if subval else ''

        badge = card.get('badge')
        badge_html = ""
        if badge:
            b_color = card.get('badge_color', '#10B981')
            b_bg = card.get('badge_bg', 'rgba(16, 185, 129, 0.15)')
            badge_html = f'<span style="font-size: 0.68rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: {b_bg}; color: {b_color}; border: 1px solid rgba(16, 185, 129, 0.3); white-space: nowrap;">{html.escape(str(badge))}</span>'

        subtext = card.get('subtext', '')
        subtext_html = f'<div style="font-size: 0.70rem; color: #94A3B8; margin-top: 3px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; border-top: 1px solid #334155; padding-top: 2px; line-height: 1.2;">{html.escape(str(subtext))}</div>' if subtext else ''

        card_item = (
            f'<div style="flex: 1; min-width: 140px; background: #1E293B; border: 1px solid #334155; border-radius: 8px; padding: 7px 11px; min-height: 56px; box-sizing: border-box; display: flex; flex-direction: column; justify-content: center; box-shadow: 0 1px 3px rgba(0, 0, 0, 0.2);">'
            f'<div style="display: flex; justify-content: space-between; align-items: center; gap: 4px; margin-bottom: 2px;">'
            f'<span style="font-size: 0.74rem; font-weight: 600; color: #94A3B8; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">{title}</span>'
            f'{badge_html}'
            f'</div>'
            f'<div style="font-size: 1.15rem; font-weight: 700; color: #F8FAFC; line-height: 1.2; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">'
            f'{val_html}{subval_html}'
            f'</div>'
            f'{subtext_html}'
            f'</div>'
        )
        cards_html.append(card_item)

    full_html = f'<div style="display: flex; gap: 10px; margin: {margin}; width: 100%; box-sizing: border-box; align-items: stretch; overflow-x: auto;">{"".join(cards_html)}</div>'
    st.markdown(full_html, unsafe_allow_html=True)
