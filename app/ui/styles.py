"""
Sistema de Diseño Visual Corporativo S&OP (Light Enterprise)
============================================================
Componentes y utilidades de presentación para la plataforma de planeación:
- Sistema de variables CSS unificadas (:root).
- Tablas ejecutivas HTML (.fiori-table) con encabezados sticky y tabular-nums.
- Tarjetas KPI Fiori Horizon compactas, limpias y descansadas a la vista.
- Compatibilidad total con figuras Plotly y componentes nativos de Streamlit.
"""

import html
import re
import pandas as pd
import streamlit as st
import plotly.graph_objects as go
import plotly.io as pio
from app.ui.ui_theme import get_global_css, init_ui, THEME_COLORS, estilizar_plotly_sobrio

CSS_SOP_PROFESIONAL = f"<style>{get_global_css()}</style>"

# =============================================================================
# 1. DICCIONARIO MAESTRO DE PALETA CROMÁTICA CORPORATIVA S&OP (MINERAL / ANODIZADA)
# =============================================================================
COLORES_TRAMOS_SOP = {
    "inventario": "#0F766E",       # Inventario en Suelo / Real (Verde Petróleo)
    "enraizamiento": "#B45309",    # Enraizamiento / En Proceso (Cobre Tostado)
    "pedido": "#1E40AF",           # Pedido MVA / Proyección (Azul Cobalto Acero)
    "plan_maestro": "#0F172A",     # Plan Maestro / Meta / Capacidad (Grafito Profundo)
    "1. Inventario en Suelo": "#0F766E",
    "2. Enraizamiento": "#B45309",
    "3. Pedido MVA": "#1E40AF",
    "Plan Maestro (Demanda)": "#0F172A",
    "Suelo": "#0F766E",
    "MVA": "#1E40AF",
    "Capacidad": "#0F172A",
    "Meta": "#0F172A",
    "Real": "#0F766E"
}

PALETA_CATEGORICA_MINERAL = [
    "#1E3A8A",  # Azul Marino Intenso
    "#B45309",  # Cobre Tostado
    "#0D9488",  # Verde Petróleo / Teal
    "#5B21B6",  # Púrpura Imperial
    "#475569",  # Acero Pizarra
    "#9F1239",  # Carmesí Mineral
    "#0369A1",  # Azul Océano
    "#78350F"   # Bronce Profundo
]

COLORES_ESPECIES_DEFAULT = {
    "Cushion": "#1E3A8A",
    "Novelty": "#B45309",
    "Daisy": "#0D9488"
}

SEMAFORO_SOP = {
    "ok_bg": "#DCFCE7",
    "ok_text": "#166534",
    "ok_border": "#86EFAC",
    "warn_bg": "#FEF3C7",
    "warn_text": "#92400E",
    "warn_border": "#FDE68A",
    "err_bg": "#FEE2E2",
    "err_text": "#991B1B",
    "err_border": "#FCA5A5",
    "info_bg": "#EFF6FF",
    "info_text": "#1E40AF",
    "info_border": "#BFDBFE"
}


def registrar_template_plotly_sop():
    """Registra y activa el template global 'sop_mineral' en Plotly."""
    template_sop = go.layout.Template(
        layout=go.Layout(
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            colorway=PALETA_CATEGORICA_MINERAL,
            font=dict(
                family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif",
                color="#0F172A",
                size=11.5
            ),
            xaxis=dict(
                showgrid=False,
                linecolor="#CBD5E1",
                tickfont=dict(color="#334155", size=10.5)
            ),
            yaxis=dict(
                showgrid=True,
                gridwidth=1,
                gridcolor="#E2E8F0",
                griddash="dot",
                linecolor="#CBD5E1",
                tickfont=dict(color="#334155", size=10.5)
            ),
            legend=dict(
                orientation="h",
                yanchor="bottom",
                y=1.12,
                xanchor="left",
                x=0,
                title_text="",
                font=dict(size=11, color="#334155"),
                bgcolor="rgba(255,255,255,0.85)"
            ),
            hoverlabel=dict(
                bgcolor="#FFFFFF",
                font_size=12,
                font_family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif",
                bordercolor="#94A3B8"
            )
        ),
        data=dict(
            bar=[go.Bar(opacity=0.90, marker_line_color="#FFFFFF", marker_line_width=1)],
            pie=[go.Pie(marker_line_color="#FFFFFF", marker_line_width=2)]
        )
    )
    pio.templates["sop_mineral"] = template_sop
    pio.templates.default = "sop_mineral"

registrar_template_plotly_sop()


def aplicar_tema_invernadero_industrial():
    """Inyecta el sistema visual centralizado S&OP en Streamlit."""
    init_ui()


aplicar_tema_sop_ejecutivo = aplicar_tema_invernadero_industrial

PALETA_INVERNADERO = THEME_COLORS
PALETA_EJECUTIVA = THEME_COLORS
PALETA_SAP = THEME_COLORS


def estilizar_figura_plotly(fig: go.Figure) -> go.Figure:
    """Aplica la paleta sobria mineral, plantilla global y acabado satinado a figuras Plotly."""
    fig.update_layout(
        template="sop_mineral",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        colorway=PALETA_CATEGORICA_MINERAL
    )
    estilizar_plotly_sobrio(fig)
    fig.update_layout(
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.12,
            xanchor="left",
            x=0,
            title_text="",
            font=dict(size=11, color="#334155"),
            bgcolor="rgba(255,255,255,0.85)"
        )
    )
    return fig


def generar_sparkline_svg(valores: list[float], color: str = "#2563EB", height: int = 28, width: int = 95) -> str:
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
        f'<path d="{area_path}" fill="{color}" fill-opacity="0.12" />'
        f'<polyline fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" points="{polyline_pts}" />'
        f'<circle cx="{last_x}" cy="{last_y}" r="3.5" fill="{color}" stroke="#FFFFFF" stroke-width="1.5" />'
        f'</svg>'
    )


def sanitize_html(text: str) -> str:
    """Sanitiza cadenas de texto para prevenir inyecciones HTML / XSS."""
    if text is None:
        return ""
    return html.escape(str(text))


def render_sap_shellbar(active_module: str = "Dashboard General", user_name: str = "Planificador Maestro", user_role: str = "Operaciones"):
    """Compatibilidad: Barra superior renderizada limpiamente."""
    pass


def render_sap_page_header(breadcrumb: str, title: str, subtitle: str, actions_html: str = ""):
    """Renderiza encabezado institucional responsive en paleta descansada."""
    safe_bc = sanitize_html(breadcrumb)
    safe_tit = sanitize_html(title)
    safe_sub = sanitize_html(subtitle)
    html_str = f"""
    <div style="background: var(--bg-surface); border: 1px solid var(--border-subtle); border-radius: var(--radius-lg); padding: 14px 18px; margin-bottom: 16px; box-shadow: var(--shadow-card);">
        <div style="font-size: 0.72rem; font-weight: 700; color: var(--accent-primary); text-transform: uppercase; letter-spacing: 0.04em; margin-bottom: 3px;">{safe_bc}</div>
        <h2 style="margin: 0; font-size: 1.30rem; color: var(--text-primary); font-weight: 700; letter-spacing: -0.015em;">{safe_tit}</h2>
        <div style="font-size: 0.82rem; color: var(--text-secondary); margin-top: 3px; line-height: 1.3;">{safe_sub}</div>
    </div>
    """
    st.markdown(html_str, unsafe_allow_html=True)


def render_sap_badge(texto: str, tipo: str = "info") -> str:
    """Genera el HTML para una insignia institucional (.sap-badge) sobria con semáforos pastel."""
    t = str(tipo).lower()
    styles_map = {
        "info": "background: #EFF6FF; color: #1E40AF; border: 1px solid #BFDBFE;",
        "azul": "background: #EFF6FF; color: #1E40AF; border: 1px solid #BFDBFE;",
        "ok": "background: #DCFCE7; color: #166534; border: 1px solid #86EFAC;",
        "verde": "background: #DCFCE7; color: #166534; border: 1px solid #86EFAC;",
        "success": "background: #DCFCE7; color: #166534; border: 1px solid #86EFAC;",
        "warn": "background: #FEF3C7; color: #92400E; border: 1px solid #FDE68A;",
        "ambar": "background: #FEF3C7; color: #92400E; border: 1px solid #FDE68A;",
        "amarillo": "background: #FEF3C7; color: #92400E; border: 1px solid #FDE68A;",
        "warning": "background: #FEF3C7; color: #92400E; border: 1px solid #FDE68A;",
        "err": "background: #FEE2E2; color: #991B1B; border: 1px solid #FCA5A5;",
        "rojo": "background: #FEE2E2; color: #991B1B; border: 1px solid #FCA5A5;",
        "error": "background: #FEE2E2; color: #991B1B; border: 1px solid #FCA5A5;"
    }
    st_val = styles_map.get(t, styles_map["info"])
    return f'<span style="display: inline-flex; align-items: center; padding: 2px 8px; border-radius: 4px; font-size: 0.74rem; font-weight: 600; {st_val}">{sanitize_html(texto)}</span>'


badge_variedad = lambda nombre, tipo_color="azul": render_sap_badge(nombre, tipo_color)


def render_sap_alert(tipo: str, mensaje: str):
    """Renderiza una alerta semántica accesible institucional."""
    t = str(tipo).lower()
    if t in ["success", "ok", "verde"]:
        st.success(mensaje)
    elif t in ["error", "err", "rojo"]:
        st.error(mensaje)
    elif t in ["warning", "warn", "ambar", "amarillo"]:
        st.warning(mensaje)
    else:
        st.info(mensaje)


def render_fiori_table_html(
    df: pd.DataFrame,
    cols_order=None,
    numeric_cols=None,
    format_dict=None,
    total_col="TOTAL",
    total_row_val="TOTAL GENERAL",
    total_row_col="Variedad",
    max_height="580px",
    meta_cols=None,
    highlight_dif=False,
    highlight_pct=False,
    progress_cols=None,
    column_styles=None,
    empty_msg="No hay datos para mostrar.",
    freeze_first_col=False,
    freeze_last_col=False
):
    """
    Renderiza una tabla ejecutiva de alta estética basada en SAP Fiori Horizon Light:
    - Encabezados sticky con fondo #F8FAFC y tipografía limpia (12px, semibold).
    - Filas con hover sutil (#F1F5F9).
    - Bordes horizontales finos (#E2E8F0) sin líneas verticales pesadas.
    - font-variant-numeric: tabular-nums en todas las celdas numéricas.
    - Fila de TOTAL GENERAL fijada con estilo sobrio (#F8FAFC y borde #CBD5E1).
    - Soporte IBCS de congelación de primera columna (Concepto) y última columna (Total).
    - Responsive 100% con scroll horizontal y vertical suave, overscroll-behavior: contain.
    """
    if df is None or df.empty:
        st.info(empty_msg)
        return

    cols = list(cols_order) if cols_order else list(df.columns)

    if numeric_cols is None:
        numeric_cols = [c for c in cols if pd.api.types.is_numeric_dtype(df[c]) or c == total_col or str(c).startswith('202')]

    if meta_cols is None:
        meta_cols = [c for c in cols if c not in numeric_cols]

    html_parts = []
    # REGLA GLOBAL 1 & 2: Tablas cortas (<= 10 filas) abrazan contenido (max-height: none); tablas masivas confinan scroll (max-height: 480px)
    num_rows = len(df)
    is_explicit_short = not max_height or str(max_height).strip().lower() in ["none", "auto", "0"]
    is_short = (num_rows <= 10) or is_explicit_short

    if is_short:
        style_container = (
            "width: 100% !important; "
            "max-width: 100% !important; "
            "min-width: 0 !important; "
            "box-sizing: border-box !important; "
            "height: auto !important; "
            "max-height: none !important; "
            "min-height: 0 !important; "
            "overflow-y: visible !important; "
            "overflow-x: auto !important; "
            "padding: 0 !important; "
            "margin: 0 0 1rem 0 !important; "
            "position: relative !important; "
            "overscroll-behavior: contain !important;"
        )
        container_cls = "fiori-table-container fiori-table-wrapper fiori-table-short"
    else:
        lim_height = "480px" if (not max_height or max_height in ["560px", "580px"]) else max_height
        style_container = (
            f"width: 100% !important; "
            f"max-width: 100% !important; "
            f"min-width: 0 !important; "
            f"box-sizing: border-box !important; "
            f"height: auto !important; "
            f"max-height: {lim_height} !important; "
            f"min-height: 0 !important; "
            f"overflow-y: auto !important; "
            f"overflow-x: auto !important; "
            f"padding: 0 !important; "
            f"margin: 0 0 1rem 0 !important; "
            f"position: relative !important; "
            f"overscroll-behavior: contain !important;"
        )
        container_cls = "fiori-table-container fiori-table-wrapper"

    html_parts.append(f'<div class="{container_cls}" style="{style_container}">')
    html_parts.append('<table class="fiori-table" style="width: max-content !important; min-width: 100% !important; box-sizing: border-box !important; border-collapse: separate !important; border-spacing: 0 !important; height: auto !important; min-height: 0 !important; margin: 0 !important; padding: 0 !important;">')

    # thead sticky sellado
    html_parts.append('<thead><tr>')
    for c_idx, c in enumerate(cols):
        th_cls = "th-total" if c == total_col else ""
        th_extra = ""
        if column_styles and c in column_styles:
            cs = column_styles[c]
            th_extra = cs.get("th", cs) if isinstance(cs, dict) else cs

        if progress_cols and c in progress_cols:
            align = "text-align: center; min-width: 140px;"
        else:
            align = "text-align: right;" if c in numeric_cols else "text-align: left;"

        # Sellado de Sticky Header para evitar que los números asomen por encima
        sticky_th = "position: sticky; top: 0px !important; z-index: 20 !important; background-color: #F8FAFC !important; box-shadow: inset 0 1px 0 #CBD5E1, 0 2px 0 #CBD5E1 !important;"
        if freeze_first_col and c_idx == 0:
            sticky_th = "position: sticky; left: 0; top: 0px !important; z-index: 30 !important; background-color: #F8FAFC !important; box-shadow: inset 0 1px 0 #CBD5E1, 1px 2px 0 #CBD5E1 !important;"
        elif freeze_last_col and (c == total_col or c_idx == len(cols) - 1):
            sticky_th = "position: sticky; right: 0; top: 0px !important; z-index: 30 !important; background-color: #E2E8F0 !important; border-left: 2px solid #CBD5E1; box-shadow: inset 0 1px 0 #CBD5E1, -1px 2px 0 #CBD5E1 !important;"

        final_style = f"{align} {sticky_th} {th_extra}".strip()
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

        tr_zebra = "tr-zebra-odd" if (r_idx % 2 == 1) else "tr-zebra-even"
        tr_cls = "tr-total-general" if is_tot_row else tr_zebra
        html_parts.append(f'<tr class="{tr_cls}">')

        for c_idx, c in enumerate(cols):
            val = row.get(c, "")
            is_tot_c = (c == total_col)

            td_extra = ""
            if column_styles and c in column_styles:
                cs = column_styles[c]
                td_extra = cs.get("td", cs) if isinstance(cs, dict) else cs

            sticky_td = ""
            row_stripe_bg = "#F4F6F9" if (r_idx % 2 == 1) else "#FFFFFF"
            if freeze_first_col and c_idx == 0:
                bg_c0 = "#F1F5F9" if is_tot_row else row_stripe_bg
                sticky_td = f"position: sticky; left: 0; z-index: 5; background: {bg_c0} !important; box-shadow: 1px 0 0 #CBD5E1;"
            elif freeze_last_col and (c == total_col or c_idx == len(cols) - 1):
                bg_cn = "#EFF6FF" if is_tot_row else ("#F1F5F9" if (r_idx % 2 == 1) else "#F8FAFC")
                sticky_td = f"position: sticky; right: 0; z-index: 5; background: {bg_cn} !important; border-left: 2px solid #CBD5E1; box-shadow: -1px 0 0 #CBD5E1;"

            if progress_cols and c in progress_cols:
                try:
                    pct = float(val) if pd.notna(val) else 0.0
                except Exception:
                    pct = 0.0
                pct_clamp = max(0.0, min(100.0, pct))
                if pct_clamp >= 99.5:
                    bar_col = '#DC2626'
                elif pct_clamp >= 95.0:
                    bar_col = '#D97706'
                elif pct_clamp >= 80.0:
                    bar_col = '#059669'
                elif pct_clamp > 0.0:
                    bar_col = '#2563EB'
                else:
                    bar_col = '#94A3B8'

                bar_html = (
                    f'<div style="display: flex; align-items: center; gap: 8px; width: 100%; min-width: 120px;">'
                    f'<div style="flex: 1; background-color: #E2E8F0; height: 7px; border-radius: 4px; overflow: hidden;">'
                    f'<div style="width: {pct_clamp:.1f}%; height: 100%; background-color: {bar_col}; border-radius: 4px;"></div>'
                    f'</div>'
                    f'<span style="font-weight: 600; font-size: 0.80rem; min-width: 44px; text-align: right; color: var(--text-primary); font-variant-numeric: tabular-nums;">{pct:.1f}%</span>'
                    f'</div>'
                )
                html_parts.append(f'<td style="min-width: 140px; {td_extra} {sticky_td}">{bar_html}</td>')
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
                            inline_style += " color: #991B1B; font-weight: 700; background-color: #FEE2E2;"
                        elif n > 500:
                            inline_style += " color: #166534; font-weight: 700; background-color: #DCFCE7;"
                        else:
                            inline_style += " color: #475569; font-weight: 500;"
                    except Exception:
                        pass
                elif highlight_pct and "%" in c:
                    try:
                        n = float(val)
                        c_upper = c.upper()
                        if "VAR" in c_upper or "DIF" in c_upper or "DELTA" in c_upper:
                            if n > 0.05:
                                col_c = '#166534'
                            elif n < -0.05:
                                col_c = '#991B1B'
                            else:
                                col_c = '#475569'
                        else:
                            col_c = '#166534' if n >= 95 else ('#92400E' if n >= 85 else '#991B1B')
                        inline_style += f" color: {col_c}; font-weight: 700;"
                    except Exception:
                        pass

                final_td_style = f"{inline_style.strip()} {sticky_td}".strip()
                html_parts.append(f'<td class="{td_cls}" style="{final_td_style}">{val_str}</td>')
            else:
                td_cls = "td-meta"
                val_disp = str(val) if pd.notna(val) else ""
                final_meta_style = f"{td_extra} {sticky_td}".strip()
                if "Prog" in val_disp or "Meta" in val_disp:
                    badge_html = f'<span style="background-color: #EFF6FF; color: #2563EB; padding: 2px 8px; border-radius: 4px; font-weight: 600; font-size: 0.78rem; border: 1px solid #BFDBFE;">{val_disp}</span>'
                    html_parts.append(f'<td class="{td_cls}" style="text-align: center; {final_meta_style}">{badge_html}</td>')
                else:
                    html_parts.append(f'<td class="{td_cls}" style="{final_meta_style}">{val_disp}</td>')

        html_parts.append('</tr>')

    html_parts.append('</tbody></table></div>')
    try:
        st.html("".join(html_parts))
    except Exception:
        st.markdown("".join(html_parts), unsafe_allow_html=True)


def render_fiori_status_band(items, margin: str = "4px 0 10px 0", status: str = None, **kwargs):
    """Renderiza una fila de mini-tarjetas ejecutivas Fiori compactas a partir de strings con formato."""
    if not items:
        return
    if isinstance(items, str):
        items = [items]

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
    Renderiza una fila de Mini-Tarjetas Ejecutivas Fiori Horizon compactas (~58px - 66px):
    - Fondo blanco puro (var(--bg-surface)).
    - Borde neutro sutil (var(--border-subtle)) y sombra de tarjeta (var(--shadow-card)).
    - Tipografía fluida y tabular-nums para alineación de cifras.
    - Micro-badges de estado sobrios y legibilidad impecable.
    """
    if not cards:
        return

    cards_html = []
    for card in cards:
        title = html.escape(str(card.get('title', '')))
        raw_val = str(card.get('value', ''))
        val_html = raw_val if ("<" in raw_val and ">" in raw_val) else html.escape(raw_val)

        subval = card.get('subvalue', '')
        subval_html = f' <small style="font-size: 0.76rem; font-weight: 600; color: var(--text-secondary);">{html.escape(str(subval))}</small>' if subval else ''

        badge = card.get('badge')
        badge_html = ""
        if badge:
            badge_bg = card.get('badge_bg')
            badge_color = card.get('badge_color')
            badge_border = card.get('badge_border')
            if badge_bg or badge_color or badge_border:
                bg_css = f"background: {badge_bg};" if badge_bg else "background: rgba(148, 163, 184, 0.15);"
                col_css = f"color: {badge_color};" if badge_color else "color: var(--text-primary);"
                bor_css = f"border: 1px solid {badge_border};" if badge_border else "border: 1px solid var(--border-subtle);"
                custom_style = f"{bg_css} {col_css} {bor_css}"
            else:
                custom_style = "background: rgba(148, 163, 184, 0.15); border: 1px solid var(--border-subtle); color: var(--text-primary);"

            badge_html = f'<span style="{custom_style} border-radius: 999px; padding: 2px 10px; font-size: 11px; font-weight: 700; white-space: nowrap;">{html.escape(str(badge))}</span>'

        subtext = card.get('subtext', '')
        subtext_color = card.get('subtext_color', 'var(--text-secondary)')
        subtext_html = f'<div style="font-size: 0.74rem; font-weight: 600; color: {subtext_color}; margin-top: 3px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; border-top: 1px solid var(--border-subtle); padding-top: 2px; line-height: 1.25;">{html.escape(str(subtext))}</div>' if subtext else ''

        card_item = (
            f'<div style="flex: 1; min-width: 140px; background: var(--bg-surface); border: 1px solid var(--border-subtle); border-radius: 6px; padding: 8px 12px; min-height: 58px; box-sizing: border-box; display: flex; flex-direction: column; justify-content: center; box-shadow: var(--card-shadow);">'
            f'<div style="display: flex; justify-content: space-between; align-items: center; gap: 4px; margin-bottom: 2px;">'
            f'<span style="font-size: 0.74rem; font-weight: 700; color: var(--text-secondary); text-transform: uppercase; letter-spacing: 0.02em; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">{title}</span>'
            f'{badge_html}'
            f'</div>'
            f'<div style="font-size: clamp(1.15rem, 1.4vw + 0.2rem, 1.45rem); font-weight: 800; color: var(--text-primary); font-variant-numeric: tabular-nums; line-height: 1.2; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">'
            f'{val_html}{subval_html}'
            f'</div>'
            f'{subtext_html}'
            f'</div>'
        )
        cards_html.append(card_item)

    full_html = f'<div style="display: flex; gap: 10px; margin: {margin}; width: 100%; box-sizing: border-box; align-items: stretch; overflow-x: auto;">{"".join(cards_html)}</div>'
    st.markdown(full_html, unsafe_allow_html=True)


# =============================================================================
# 4. COMPONENTE GLOBAL: EXPORTACIÓN ERP (.xls) CON PREVISUALIZACIÓN MODAL
# =============================================================================

def generar_archivo_erp_xls(df: pd.DataFrame, sheet_name: str = "Hoja1") -> bytes:
    """
    Genera un archivo con formato ERP (.xls) 100% compatible con Webflowers, SAP y Excel.
    Usa el estándar oficial MSO XML/HTML Spreadsheet con codificación UTF-8,
    reconocido por los importadores y cargadores de ERP florícolas y administrativos.
    """
    if df is None or df.empty:
        return b""
    df_clean = df.copy()
    html_parts = [
        '<html xmlns:o="urn:schemas-microsoft-com:office:office" '
        'xmlns:x="urn:schemas-microsoft-com:office:excel" '
        'xmlns="http://www.w3.org/TR/REC-html40">',
        '<head>',
        '<meta http-equiv="Content-Type" content="text/html; charset=utf-8">',
        '<!--[if gte mso 9]><xml><x:ExcelWorkbook><x:ExcelWorksheets>'
        f'<x:ExcelWorksheet><x:Name>{html.escape(sheet_name)}</x:Name>'
        '<x:WorksheetOptions><x:DisplayGridlines/></x:WorksheetOptions>'
        '</x:ExcelWorksheet></x:ExcelWorksheets></x:ExcelWorkbook></xml><![endif]-->',
        '<style>',
        'table { border-collapse: collapse; font-family: Calibri, Arial, sans-serif; font-size: 11pt; }',
        'th { background-color: #0F172A; color: #FFFFFF; font-weight: bold; border: 1px solid #CBD5E1; padding: 6px 10px; text-align: center; }',
        'td { border: 1px solid #CBD5E1; padding: 5px 8px; }',
        '.num { mso-number-format:"\\#\\,\\#\\#0"; text-align: right; }',
        '.dec { mso-number-format:"\\#\\,\\#\\#0\\.00"; text-align: right; }',
        '.txt { mso-number-format:"\\@"; text-align: left; }',
        '</style>',
        '</head>',
        '<body>',
        '<table border="1">',
        '<thead><tr>'
    ]
    for col in df_clean.columns:
        html_parts.append(f'<th>{html.escape(str(col))}</th>')
    html_parts.append('</tr></thead><tbody>')
    for _, row in df_clean.iterrows():
        html_parts.append('<tr>')
        for col in df_clean.columns:
            val = row[col]
            if pd.isna(val):
                html_parts.append('<td class="txt"></td>')
            elif isinstance(val, (int, float)):
                if isinstance(val, int) or (isinstance(val, float) and val.is_integer()):
                    html_parts.append(f'<td class="num">{int(val)}</td>')
                else:
                    html_parts.append(f'<td class="dec">{val:.2f}</td>')
            else:
                s_val = str(val).strip()
                html_parts.append(f'<td class="txt">{html.escape(s_val)}</td>')
        html_parts.append('</tr>')
    html_parts.append('</tbody></table></body></html>')
    return '\n'.join(html_parts).encode('utf-8')


@st.dialog("Previsualización y Descarga ERP (.xls)", width="large")
def modal_previsualizacion_erp(
    df: pd.DataFrame,
    titulo: str,
    filename_base: str,
    sheet_name: str = "Hoja1",
    numeric_cols: list = None,
    cols_order: list = None,
    total_col: str = None,
    total_row_val: str = None,
    total_row_col: str = None
):
    """
    Diálogo modal corporativo Fiori Horizon para auditar y confirmar la descarga
    en formato ERP (.xls) compatible con Webflowers y SAP.
    """
    st.markdown("""
        <style>
        div[data-testid="stDialog"] div[role="dialog"],
        div.stDialog div[role="dialog"],
        [data-testid="stDialog"] > div {
            width: 95vw !important;
            max-width: 96vw !important;
        }
        div[data-testid="stDialog"] div[role="dialog"] > div:nth-child(2) {
            padding: 1.2rem 1.6rem !important;
            overflow-x: hidden !important;
        }
        .fiori-table-wrapper {
            width: 100% !important;
            overflow-x: auto !important;
            border: 1px solid #CBD5E1 !important;
            border-radius: 8px !important;
            background: #FFFFFF !important;
        }
        .fiori-table {
            width: max-content !important;
            min-width: 100% !important;
        }
        </style>
    """, unsafe_allow_html=True)

    st.markdown(f"##### {titulo}")
    st.caption("Verifica las columnas, tipos de datos y registros antes de confirmar la descarga en formato ERP (.xls) para carga directa a los aplicativos.")

    # Generar bytes de ERP .xls
    xls_bytes = generar_archivo_erp_xls(df, sheet_name=sheet_name)
    fname = f"{filename_base}.xls" if not filename_base.endswith('.xls') else filename_base
    csv_bytes = df.to_csv(index=False).encode('utf-8-sig')
    csv_fname = fname.replace('.xls', '.csv')

    # Columnas numéricas
    cols = list(cols_order) if cols_order else list(df.columns)
    if numeric_cols is None:
        numeric_cols = [c for c in cols if pd.api.types.is_numeric_dtype(df[c]) or str(c).startswith('S202') or str(c).startswith('202')]

    # Mostrar la tabla Fiori
    render_fiori_table_html(
        df,
        cols_order=cols_order,
        numeric_cols=numeric_cols,
        total_col=total_col,
        total_row_val=total_row_val,
        total_row_col=total_row_col,
        max_height="420px"
    )

    st.markdown("<div style='margin-top: 14px; border-top: 1px solid #E2E8F0; padding-top: 12px;'></div>", unsafe_allow_html=True)

    c_dl1, c_dl2, c_dl3, c_dl4 = st.columns([1.8, 1.4, 0.9, 0.6], vertical_alignment="center")
    with c_dl1:
        tot_sum = 0
        if numeric_cols:
            for nc in numeric_cols:
                if nc in df.columns:
                    tot_sum += pd.to_numeric(df[nc], errors='coerce').fillna(0).sum()
        sum_str = f" &nbsp;|&nbsp; **Suma Total:** `{tot_sum:,.0f}`" if tot_sum > 0 else ""
        st.markdown(f"**Registros:** `{len(df):,}` &nbsp;|&nbsp; **Columnas:** `{len(df.columns)}`{sum_str}")
        
    with c_dl2:
        st.download_button(
            label="Confirmar y Descargar ERP (.xls)",
            data=xls_bytes,
            file_name=fname,
            mime="application/vnd.ms-excel",
            type="primary",
            use_container_width=True,
            help="Descarga el archivo oficial en formato ERP (.xls) para carga directa en Webflowers / SAP."
        )
    with c_dl3:
        st.download_button(
            label="Descargar CSV",
            data=csv_bytes,
            file_name=csv_fname,
            mime="text/csv",
            use_container_width=True,
            help="Descarga auxiliar en formato plano CSV."
        )
    with c_dl4:
        if st.button("Cerrar", key=f"btn_close_erp_modal_{filename_base}", use_container_width=True):
            st.rerun()


def render_boton_exportar_erp(
    df: pd.DataFrame,
    titulo: str,
    filename_base: str,
    key: str,
    label: str = "Exportar ERP (.xls)",
    sheet_name: str = "Hoja1",
    numeric_cols: list = None,
    cols_order: list = None,
    total_col: str = None,
    total_row_val: str = None,
    total_row_col: str = None,
    button_type: str = "secondary",
    help_text: str = "Previsualiza los datos y descarga en formato ERP (.xls) para Webflowers / SAP",
    width: str = "stretch"
) -> bool:
    """
    Renderiza un botón corporativo Fiori que abre el diálogo modal de previsualización
    y descarga directa en formato ERP (.xls).
    """
    if df is None or df.empty:
        st.button(label, key=key, disabled=True, help="No hay datos para exportar.", use_container_width=(width == "stretch"))
        return False
        
    if st.button(label, key=key, type=button_type, help=help_text, use_container_width=(width == "stretch")):
        modal_previsualizacion_erp(
            df=df,
            titulo=titulo,
            filename_base=filename_base,
            sheet_name=sheet_name,
            numeric_cols=numeric_cols,
            cols_order=cols_order,
            total_col=total_col,
            total_row_val=total_row_val,
            total_row_col=total_row_col
        )
        return True
    return False
