"""Submódulo de generación de reportes PDF de Enraizamiento y Mano de Obra."""
import os
from datetime import date

import pandas as pd

_MESES_ABR = ("", "ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")


def _fmt_fecha_corta(s) -> str:
    """'2027-01-26' -> '26-ene'. Vacío si no hay fecha válida."""
    try:
        d = date.fromisoformat(str(s)[:10])
        return f"{d.day:02d}-{_MESES_ABR[d.month]}"
    except Exception:
        return ""

from app.services.enraizamiento.helpers import (
    SEMANAS_ENRAIZAMIENTO,
    TOTAL_HORAS_SEMANA_ESTANDAR,
    sumar_semanas_iso,
)


def generar_pdf_plano_enraizamiento(res_plano: dict, generado_por: str = "") -> bytes:
    """
    Genera un documento PDF profesional en orientación Horizontal (Landscape)
    garantizado en UNA SOLA HOJA con máxima legibilidad y espacio para diligenciamiento:
    - Diseñado para consolidarse 100% en UNA SOLA HOJA física (formato carta horizontal).
    - Escala tipográfica calibrada (7.4 pt a 8.8 pt según cantidad de lotes) para evitar fuentes diminutas.
    - Casilla clara '[       ]' en 'Ejecutado Real' para que el operario anote con esfero.
    - Columna de 'Observaciones en Campo' amplia (208 pt) para registrar novedades.
    - Encabezado, tabla de mano de obra y pie de firmas optimizados milimétricamente.
    """
    from reportlab.lib.pagesizes import letter, landscape
    from reportlab.platypus import (
        SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image
    )
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib import colors
    import io

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=landscape(letter),
        leftMargin=14,
        rightMargin=14,
        topMargin=10,
        bottomMargin=54
    )

    styles = getSampleStyleSheet()
    
    df_det = res_plano.get("df_plano_detallado", pd.DataFrame())
    n_rows = len(df_det)
    
    # Calibración dinámica precisa para garantizar 1 SOLA HOJA sin sacrificar legibilidad
    if n_rows > 26:
        fs = 7.4
        ld = 8.8
        pad = 1.6
    elif n_rows > 20:
        fs = 7.8
        ld = 9.4
        pad = 2.0
    elif n_rows > 15:
        fs = 8.2
        ld = 10.0
        pad = 2.4
    else:
        fs = 8.8
        ld = 10.8
        pad = 3.0

    title_style = ParagraphStyle(
        'DocTitle',
        parent=styles['Heading1'],
        fontName='Helvetica-Bold',
        fontSize=11.0,
        leading=12.5,
        textColor=colors.HexColor('#1b5e20')
    )
    
    subtitle_style = ParagraphStyle(
        'DocSubTitle',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=8.0,
        leading=9.5,
        textColor=colors.HexColor('#333333'),
        alignment=2
    )

    meta_style = ParagraphStyle(
        'MetaStyle',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=7.8,
        leading=9.2,
        textColor=colors.HexColor('#222222')
    )

    meta_style_right = ParagraphStyle(
        'MetaStyleRight',
        parent=meta_style,
        alignment=2
    )

    th_style = ParagraphStyle(
        'THeader',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=fs,
        leading=ld,
        textColor=colors.white,
        alignment=1
    )

    tc_style = ParagraphStyle(
        'TCell',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=fs,
        leading=ld,
        textColor=colors.HexColor('#222222')
    )

    tc_bold = ParagraphStyle(
        'TCellBold',
        parent=tc_style,
        fontName='Helvetica-Bold',
        textColor=colors.HexColor('#111111')
    )

    tc_center = ParagraphStyle(
        'TCellCenter',
        parent=tc_style,
        alignment=1
    )

    tc_center_bold = ParagraphStyle(
        'TCellCenterBold',
        parent=tc_bold,
        alignment=1
    )

    tc_box_input = ParagraphStyle(
        'TCellBoxInput',
        parent=tc_style,
        fontName='Helvetica',
        fontSize=fs,
        alignment=1,
        textColor=colors.HexColor('#555555')
    )

    elements = []

    _iso_now = date.today().isocalendar()
    _sem_now = f"{_iso_now[0]}{_iso_now[1]:02d}"
    # Las etiquetas salen de la semana REAL del plano (vivo o congelado), no de la semana de hoy. El
    # respaldo a la semana actual solo aplica si el plano no trae su propia semana_enraizamiento.
    _se_raw = str(res_plano.get("semana_enraizamiento", "") or "").strip()
    _base = _se_raw if len(_se_raw) >= 6 else _sem_now
    sem_e = res_plano.get("semana_enraizamiento_label") or f"S{_base[2:]}"
    sem_s = res_plano.get("semana_siembra_label") or f"S{sumar_semanas_iso(_base, SEMANAS_ENRAIZAMIENTO)[2:]}"
    sem_c = res_plano.get("semana_cosecha_label") or f"S{sumar_semanas_iso(_base, 15)[2:]}"
    temp = res_plano.get("temporada", "Regular")
    kpis = res_plano.get("kpis", {})
    mano = res_plano.get("resumen_mano_obra", {})
    tot_esq = kpis.get("total_esquejes", 0)
    tot_band = kpis.get("total_bandejas", 0)
    today_str = date.today().strftime('%d/%m/%Y')

    _logo_path = ""
    try:
        from app.core.config_provider import get_config
        from api.deps import _resolve_logo_path
        _brand = get_config().brand
        _razon_title = (_brand.razon_social or "Empresa S.A.S.").upper()
        _razon_nombre = _brand.razon_social or "Empresa S.A.S."
        _app_label = f"{_brand.app_title} {_brand.app_version}".strip()
        _logo_path = _resolve_logo_path(_brand.logo_path) or ""
    except Exception:
        _razon_title = "EMPRESA S.A.S."
        _razon_nombre = "Empresa S.A.S."
        _app_label = "Planning S&OP Enterprise"

    # 1. Encabezado Institucional Compacto
    if _logo_path and os.path.exists(_logo_path):
        logo_cell = Image(_logo_path, width=28, height=28, kind='proportional')
        header_data = [
            [
                logo_cell,
                Paragraph(f"<b>{_razon_title} — PLANO OPERATIVO DE ENRAIZAMIENTO</b>", title_style),
                Paragraph(f"<b>EMISIÓN OFICIAL S&amp;OP</b> | Fecha: {today_str}", subtitle_style)
            ],
            [
                "",
                Paragraph(
                    f"<b>Semana Enraizamiento:</b> {sem_e} &nbsp;|&nbsp; "
                    f"<b>Siembra (+3 sem):</b> {sem_s} &nbsp;|&nbsp; "
                    f"<b>Cosecha (+11 sem):</b> {sem_c} &nbsp;|&nbsp; "
                    f"<b>Temporada:</b> {temp}",
                    meta_style
                ),
                Paragraph(
                    f"<b>Total Esquejes:</b> {tot_esq:,d} &nbsp;|&nbsp; "
                    f"<b>Bandejas (112):</b> {tot_band:,d}",
                    meta_style_right
                )
            ]
        ]
        t_header = Table(header_data, colWidths=[34, 496, 234])
        t_header.setStyle(TableStyle([
            ('SPAN', (0, 0), (0, 1)),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('ALIGN', (0, 0), (0, 1), 'CENTER'),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 1),
            ('TOPPADDING', (0, 0), (-1, -1), 1),
            ('LEFTPADDING', (0, 0), (0, 1), 0),
        ]))
    else:
        header_data = [
            [
                Paragraph(f"<b>{_razon_title} — PLANO OPERATIVO DE ENRAIZAMIENTO</b>", title_style),
                Paragraph(f"<b>EMISIÓN OFICIAL S&amp;OP</b> | Fecha: {today_str}", subtitle_style)
            ],
            [
                Paragraph(
                    f"<b>Semana Enraizamiento:</b> {sem_e} &nbsp;|&nbsp; "
                    f"<b>Siembra (+3 sem):</b> {sem_s} &nbsp;|&nbsp; "
                    f"<b>Cosecha (+11 sem):</b> {sem_c} &nbsp;|&nbsp; "
                    f"<b>Temporada:</b> {temp}",
                    meta_style
                ),
                Paragraph(
                    f"<b>Total Esquejes:</b> {tot_esq:,d} &nbsp;|&nbsp; "
                    f"<b>Bandejas (112):</b> {tot_band:,d}",
                    meta_style_right
                )
            ]
        ]
        t_header = Table(header_data, colWidths=[530, 234])
        t_header.setStyle(TableStyle([
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 1),
            ('TOPPADDING', (0, 0), (-1, -1), 1),
        ]))
    elements.append(t_header)
    elements.append(Spacer(1, 5))

    # 2. Resumen de Mano de Obra Consolidado por SEMANA (jerarquía slate para distinguir de tabla principal)
    bal = mano.get("balance_semanal_operarios", 0)
    if bal >= 0:
        estado_sem = "<font color='#15803d'><b>CUBIERTA</b></font>"
    elif bal >= -1.0:
        estado_sem = "<font color='#b45309'><b>AJUSTADA</b></font>"
    else:
        estado_sem = f"<font color='#b91c1c'><b>SOBRECARGA (+{abs(bal):.0f} ref.)</b></font>"

    labor_headers = [
        "Semana", "Jornada", "Total Esquejes", "Bandejas 112",
        "Rend. Pond.", "Horas Req.", "Op. Req.", "Cuadrilla", "Balance", "Capacidad"
    ]
    labor_data = [
        [Paragraph(f"<b>{h}</b>", th_style) for h in labor_headers],
        [
            Paragraph(sem_e, tc_center_bold),
            Paragraph(f"{TOTAL_HORAS_SEMANA_ESTANDAR:.1f} h", tc_center),
            # Esta tabla es de MANO DE OBRA: muestra lo que se clava ESTA semana (coincide con las horas);
            # el clavado diferido a la próxima semana va en la nota de abajo. El total del plano (con el
            # diferido) está en los KPIs del encabezado.
            Paragraph(f"{int(mano.get('total_esquejes', tot_esq)):,d}", tc_center_bold),
            Paragraph(f"{int(mano.get('total_bandejas', tot_band)):,d}", tc_center),
            Paragraph(f"{kpis.get('rendimiento_ponderado', 2016):,.0f} esq/h", tc_center),
            Paragraph(f"{kpis.get('horas_requeridas', 0):.1f} h", tc_center),
            Paragraph(f"{kpis.get('operarios_promedio', 0):.1f}", tc_center),
            Paragraph(f"{mano.get('total_operarios_fijos', 6)}", tc_center),
            Paragraph(f"{bal:+.1f} op.", tc_center_bold),
            Paragraph(estado_sem, tc_center),
        ]
    ]
    t_labor = Table(labor_data, colWidths=[54, 62, 78, 70, 88, 66, 64, 66, 72, 144])
    t_labor.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1e293b')),
        ('BACKGROUND', (0, 1), (-1, 1), colors.HexColor('#f1f5f9')),
        ('BOX', (0, 0), (-1, -1), 0.6, colors.HexColor('#cbd5e1')),
        ('LINEBELOW', (0, 0), (-1, 0), 0.6, colors.HexColor('#cbd5e1')),
        ('INNERGRID', (0, 1), (-1, 1), 0.4, colors.HexColor('#e2e8f0')),
        ('TOPPADDING', (0, 0), (-1, -1), 2.2),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 2.2),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]))
    elements.append(t_labor)
    # Clavado que se EJECUTA la semana siguiente (tramo con frío que cruza de semana): su carga NO está en
    # las horas de arriba; se contará en el plano de esa semana. Se informa aquí con su total.
    _esq_prox = int(mano.get("esquejes_proxima_semana", 0) or 0)
    if _esq_prox > 0:
        _h_prox = float(mano.get("horas_proxima_semana", 0) or 0)
        _sem_prox = str(mano.get("semana_proxima_clavado", "") or "")
        _sem_prox_lbl = f"S{_sem_prox[2:]}" if len(_sem_prox) >= 6 else _sem_prox
        nota_prox = ParagraphStyle('notaProx', fontName='Helvetica-Oblique', fontSize=6.6,
                                   textColor=colors.HexColor('#92400e'), leading=8)
        elements.append(Spacer(1, 2))
        elements.append(Paragraph(
            f"▸ Clavado diferido a {_sem_prox_lbl}: <b>{_esq_prox:,d}</b> esquejes (~{_h_prox:.1f} h). "
            f"Se ejecuta y se cuenta en esa semana; no está incluido en las horas de arriba.", nota_prox))
    elements.append(Spacer(1, 5))

    # 3. Plano Detallado de Enraizamiento con Bloque, Ejecutado Real y Observaciones
    if not df_det.empty:
        det_cols = [
            "Día", "Flor", "Color", "Variedad", "Bloque",
            "Esquejes", "Band.", "Siembra", "Pico", "Ejecutado Real", "Observaciones en Propagación"
        ]
        table_data = [[Paragraph(f"<b>{c}</b>", th_style) for c in det_cols]]

        day_break_rows = []
        prev_dia = None
        for row_i, (_, r) in enumerate(df_det.iterrows(), start=1):
            dia_base = str(r.get('Dia_Programado', 'Lunes')).strip()
            # Fecha de clavado del tramo: desambigua el "Lunes" (sobre todo cuando el clavado cae la
            # semana siguiente). Se muestra "Lunes 26-ene" en vez de solo "Lunes".
            _fc_txt = _fmt_fecha_corta(r.get('Fecha_Clavado'))
            dia_txt = (f"{dia_base} {_fc_txt}" if _fc_txt else dia_base) + (" *" if r.get('Es_Nivelado', False) else "")
            if prev_dia is not None and dia_base != prev_dia:
                day_break_rows.append(row_i)
            prev_dia = dia_base

            esq_val = int(r['Esquejes'])
            ban_val = int(r['Bandejas_112'])
            blk_txt = str(r.get('Bloque_Destino', 'Bloque 01') or 'Bloque 01').replace('Bloque ', 'Blq. ')

            if esq_val == 0:
                est_raw = str(r.get('Estado_Disponibilidad', 'REPROGRAMADO'))
                if 'REPROG' in est_raw.upper():
                    ejec_box = Paragraph("<font color='#b91c1c'><b>REPROG. +1W</b></font>", tc_center)
                else:
                    ejec_box = Paragraph("<font color='#15803d'><b>COMPENSADO</b></font>", tc_center)
            else:
                ejec_box = Paragraph("", tc_box_input)

            var_txt = str(r['Variedad']).strip()
            # Siembra POR TRAMO: fecha real de siembra (dd-mmm) si el tramo la trae; si no, la semana ISO.
            _fs_txt = _fmt_fecha_corta(r.get('Fecha_Siembra'))
            sem_s_raw = str(r.get('Semana_Siembra', '')).replace('S', '').replace('s', '').strip()
            sem_s_txt = _fs_txt if _fs_txt else (f"S{sem_s_raw[-4:]}" if len(sem_s_raw) >= 4 else (f"S{sem_s_raw}" if sem_s_raw else "-"))
            sem_p_raw = str(r.get('Semana_Cosecha', '')).replace('S', '').replace('s', '').strip()
            sem_p_txt = f"S{sem_p_raw[-4:]}" if len(sem_p_raw) >= 4 else (f"S{sem_p_raw}" if sem_p_raw else "-")

            table_data.append([
                Paragraph(f"<b>{dia_txt}</b>", tc_style),
                Paragraph(str(r['Flor']), tc_style),
                Paragraph(str(r['Color']), tc_style),
                Paragraph(f"<b>{var_txt}</b>", tc_bold),
                Paragraph(blk_txt, tc_center),
                Paragraph(f"<b>{esq_val:,d}</b>" if esq_val > 0 else "0", tc_center_bold if esq_val > 0 else tc_center),
                Paragraph(f"{ban_val:,d}", tc_center),
                Paragraph(sem_s_txt, tc_center),
                Paragraph(sem_p_txt, tc_center_bold),
                ejec_box,
                Paragraph("", tc_style),
            ])

        tot_esq_det = int(df_det['Esquejes'].sum())
        tot_ban_det = int(df_det['Bandejas_112'].sum())
        tot_cam_det = int(round(tot_esq_det / 5200.0))
        table_data.append([
            Paragraph("<b>TOTAL GENERAL</b>", tc_bold),
            Paragraph("", tc_center),
            Paragraph("", tc_center),
            Paragraph(f"<b>{len(df_det)} partidas · {df_det['Variedad'].nunique()} variedades ({tot_cam_det} camas)</b>", tc_bold),
            Paragraph("-", tc_center),
            Paragraph(f"<b>{tot_esq_det:,d}</b>", tc_center_bold),
            Paragraph(f"<b>{tot_ban_det:,d}</b>", tc_center_bold),
            Paragraph("-", tc_center),
            Paragraph("-", tc_center),
            Paragraph("", tc_center),
            Paragraph("", tc_center),
        ])

        # Ancho total: 764 pt (anchos holgados para evitar saltos de texto a 2 renglones)
        t_det = Table(table_data, colWidths=[56, 46, 62, 128, 46, 52, 40, 46, 46, 74, 168], repeatRows=1)
        det_styles = [
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#14532d')),
            ('BOX', (0, 0), (-1, -1), 0.6, colors.HexColor('#cbd5e1')),
            ('LINEBELOW', (0, 1), (-1, -2), 0.35, colors.HexColor('#e2e8f0')),
            ('LINEBEFORE', (9, 1), (10, -2), 0.4, colors.HexColor('#cbd5e1')),
            ('TOPPADDING', (0, 0), (-1, -1), pad),
            ('BOTTOMPADDING', (0, 0), (-1, -1), pad),
            ('ROWBACKGROUNDS', (0, 1), (-1, -2), [colors.white, colors.HexColor('#f8fafc')]),
            ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor('#ecfdf5')),
            ('LINEABOVE', (0, -1), (-1, -1), 1.0, colors.HexColor('#14532d')),
            ('SPAN', (0, -1), (2, -1)),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ]
        for br_row in day_break_rows:
            det_styles.append(('LINEABOVE', (0, br_row), (-1, br_row), 0.75, colors.HexColor('#94a3b8')))
        t_det.setStyle(TableStyle(det_styles))
        elements.append(t_det)
        elements.append(Spacer(1, 3))

    # Nota Operativa
    nota_style = ParagraphStyle(
        'NotaAjust',
        parent=meta_style,
        fontName='Helvetica-Oblique',
        fontSize=6.8,
        leading=8.0,
        textColor=colors.HexColor('#334155')
    )
    nota_txt = (
        "<b>* NOTA OPERATIVA:</b> Estándar institucional único de 5,200 esquejes/cama (46 bandejas de 112 cavidades). "
        "Verificar sanidad de material vegetal recibido y condiciones de microclima en banco de propagación."
    )
    elements.append(Paragraph(nota_txt, nota_style))

    def _draw_fixed_footer(c, d):
        c.saveState()
        pw = landscape(letter)[0]
        lm, rm = 14, 14
        # 3 columnas de firmas fijas en la parte inferior
        col_w = 210
        gap = (pw - lm - rm - 3 * col_w) / 2.0
        labels = [
            ("Elaboró", " (Planeación S&OP)"),
            ("Recibió", " (Líder Propagación)"),
            ("Validó", " (Jefatura Producción)"),
        ]
        c.setStrokeColor(colors.HexColor('#64748b'))
        c.setLineWidth(0.6)
        for i, (bold_t, norm_t) in enumerate(labels):
            x0 = lm + i * (col_w + gap)
            x1 = x0 + col_w
            cx = (x0 + x1) / 2.0
            c.line(x0, 34, x1, 34)
            if i == 0 and generado_por:
                c.setFillColor(colors.HexColor('#0f172a'))
                c.setFont('Helvetica-Bold', 7.2)
                c.drawCentredString(cx, 37, str(generado_por).strip())
            c.setFillColor(colors.HexColor('#334155'))
            c.setFont('Helvetica-Bold', 7.0)
            w_b = c.stringWidth(bold_t, 'Helvetica-Bold', 7.0)
            c.setFont('Helvetica', 7.0)
            w_n = c.stringWidth(norm_t, 'Helvetica', 7.0)
            start_x = cx - (w_b + w_n) / 2.0
            c.setFont('Helvetica-Bold', 7.0)
            c.drawString(start_x, 24.5, bold_t)
            c.setFont('Helvetica', 7.0)
            c.drawString(start_x + w_b, 24.5, norm_t)

        # Pie institucional fijo
        c.setStrokeColor(colors.HexColor('#cbd5e1'))
        c.setLineWidth(0.4)
        c.line(lm, 19, pw - rm, 19)
        c.setFillColor(colors.HexColor('#64748b'))
        c.setFont('Helvetica-Bold', 6.8)
        c.drawString(lm, 10.5, _razon_nombre)
        w_r = c.stringWidth(_razon_nombre, 'Helvetica-Bold', 6.8)
        c.setFont('Helvetica', 6.8)
        c.drawString(lm + w_r, 10.5, " • Operación S&OP")
        c.setFont('Helvetica-Bold', 6.8)
        c.drawRightString(pw - rm, 10.5, _app_label)
        c.restoreState()

    doc.build(elements, onFirstPage=_draw_fixed_footer, onLaterPages=_draw_fixed_footer)
    return buffer.getvalue()

def generar_pdf_proyeccion_mano_obra(
    semana_base: str,
    meses_labels: list[str],
    filas: list[dict],
    actor_nombre: str = "Planeación S&OP",
    actor_rol: str = "S&OP",
) -> bytes:
    """
    Genera el PDF oficial de Proyección Semanal de Mano de Obra usando la
    plantilla institucional de los planes operativos en UNA SOLA PÁGINA.
    """
    from datetime import datetime as _dt
    from reportlab.lib.pagesizes import letter, landscape
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib import colors
    import io

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=landscape(letter),
        leftMargin=14,
        rightMargin=14,
        topMargin=10,
        bottomMargin=48,
    )
    styles = getSampleStyleSheet()
    n_rows = len(filas)
    if n_rows > 38:
        fs, ld, pad = 6.2, 7.2, 1.0
    elif n_rows > 26:
        fs, ld, pad = 7.0, 8.2, 1.4
    elif n_rows > 16:
        fs, ld, pad = 7.8, 9.2, 2.0
    else:
        fs, ld, pad = 8.6, 10.4, 2.8

    title_style = ParagraphStyle('MoTitle', parent=styles['Heading1'], fontName='Helvetica-Bold', fontSize=11.0, leading=12.5, textColor=colors.HexColor('#1b5e20'))
    subtitle_style = ParagraphStyle('MoSubTitle', parent=styles['Normal'], fontName='Helvetica-Bold', fontSize=8.0, leading=9.5, textColor=colors.HexColor('#333333'), alignment=2)
    meta_style = ParagraphStyle('MoMeta', parent=styles['Normal'], fontName='Helvetica', fontSize=7.8, leading=9.2, textColor=colors.HexColor('#222222'))
    meta_right = ParagraphStyle('MoMetaR', parent=meta_style, alignment=2)
    th_style = ParagraphStyle('MoTH', parent=styles['Normal'], fontName='Helvetica-Bold', fontSize=fs, leading=ld, textColor=colors.white, alignment=1)
    tc_style = ParagraphStyle('MoTC', parent=styles['Normal'], fontName='Helvetica', fontSize=fs, leading=ld, textColor=colors.HexColor('#222222'))
    tc_bold = ParagraphStyle('MoTCB', parent=tc_style, fontName='Helvetica-Bold', textColor=colors.HexColor('#111111'))
    tc_right = ParagraphStyle('MoTCR', parent=tc_style, alignment=2)
    tc_right_bold = ParagraphStyle('MoTCRB', parent=tc_bold, alignment=2)
    tc_center = ParagraphStyle('MoTCC', parent=tc_style, alignment=1)

    _logo_path = ""
    try:
        from app.core.config_provider import get_config
        from api.deps import _resolve_logo_path
        _brand = get_config().brand
        _razon_title = (_brand.razon_social or "Empresa S.A.S.").upper()
        _app_label = f"{_brand.app_title} {_brand.app_version}".strip()
        _logo_path = _resolve_logo_path(_brand.logo_path) or ""
    except Exception:
        _razon_title = "EMPRESA S.A.S."
        _app_label = "TerraPlan S&OP"

    now_str = _dt.now().strftime("%d/%m/%Y %H:%M")
    sem_lbl = f"S{str(semana_base)[2:]}" if len(str(semana_base)) >= 6 else str(semana_base)
    meses_txt = ", ".join(meses_labels) if meses_labels else "Todos los meses"

    tot_esq = sum(int(r.get("total_esquejes") or 0) for r in filas)
    tot_ban = sum(int(r.get("total_bandejas") or 0) for r in filas)
    tot_cam = sum(float(r.get("total_camas") or 0) for r in filas)
    tot_hreq = sum(float(r.get("horas_requeridas") or 0) for r in filas)
    tot_hdisp = sum(float(r.get("horas_disponibles") or 0) for r in filas)
    n_f = max(1, len(filas))
    ops_prom = sum(float(r.get("operarios_requeridos") or 0) for r in filas) / n_f
    brecha_prom = sum(float(r.get("brecha_operarios") or 0) for r in filas) / n_f

    elements = []
    if _logo_path and os.path.exists(_logo_path):
        logo_cell = Image(_logo_path, width=28, height=28, kind='proportional')
        header_data = [
            [logo_cell, Paragraph(f"<b>{_razon_title} — PROYECCIÓN SEMANAL DE MANO DE OBRA</b>", title_style), Paragraph(f"<b>EMISIÓN OFICIAL S&amp;OP</b> | {now_str}", subtitle_style)],
            ["", Paragraph(f"<b>Semana Base:</b> {sem_lbl} &nbsp;|&nbsp; <b>Meses:</b> {meses_txt} &nbsp;|&nbsp; <b>Semanas:</b> {len(filas)}", meta_style), Paragraph(f"<b>Total Esquejes:</b> {tot_esq:,d} &nbsp;|&nbsp; <b>Horas Req.:</b> {tot_hreq:,.1f} h", meta_right)],
        ]
        t_header = Table(header_data, colWidths=[34, 496, 234])
        t_header.setStyle(TableStyle([
            ('SPAN', (0, 0), (0, 1)),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('ALIGN', (0, 0), (0, 1), 'CENTER'),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 1),
            ('TOPPADDING', (0, 0), (-1, -1), 1),
            ('LEFTPADDING', (0, 0), (0, 1), 0),
        ]))
    else:
        header_data = [
            [Paragraph(f"<b>{_razon_title} — PROYECCIÓN SEMANAL DE MANO DE OBRA</b>", title_style), Paragraph(f"<b>EMISIÓN OFICIAL S&amp;OP</b> | {now_str}", subtitle_style)],
            [Paragraph(f"<b>Semana Base:</b> {sem_lbl} &nbsp;|&nbsp; <b>Meses:</b> {meses_txt} &nbsp;|&nbsp; <b>Semanas:</b> {len(filas)}", meta_style), Paragraph(f"<b>Total Esquejes:</b> {tot_esq:,d} &nbsp;|&nbsp; <b>Horas Req.:</b> {tot_hreq:,.1f} h", meta_right)],
        ]
        t_header = Table(header_data, colWidths=[530, 234])
        t_header.setStyle(TableStyle([('VALIGN', (0, 0), (-1, -1), 'MIDDLE'), ('BOTTOMPADDING', (0, 0), (-1, -1), 1), ('TOPPADDING', (0, 0), (-1, -1), 1)]))
    elements.append(t_header)
    elements.append(Spacer(1, 5))

    headers = ["Mes", "Semana", "Temporada", "Esquejes", "Bandejas", "Camas", "Horas Req.", "Horas Disp.", "Ops. Req.", "Cuadrilla", "Brecha", "Estado"]
    table_rows = [[Paragraph(h, th_style) for h in headers]]
    for r in filas:
        br = float(r.get("brecha_operarios") or 0)
        br_txt = f"{'+' if br > 0 else ''}{br:.1f}"
        table_rows.append([
            Paragraph(str(r.get("mes_label") or "-"), tc_style),
            Paragraph(str(r.get("semana_label") or r.get("semana") or "-"), tc_bold),
            Paragraph(str(r.get("temporada") or "-"), tc_style),
            Paragraph(f"{int(r.get('total_esquejes') or 0):,d}", tc_right),
            Paragraph(f"{int(r.get('total_bandejas') or 0):,d}", tc_right),
            Paragraph(f"{float(r.get('total_camas') or 0):,.1f}", tc_right),
            Paragraph(f"{float(r.get('horas_requeridas') or 0):,.1f}", tc_right),
            Paragraph(f"{float(r.get('horas_disponibles') or 0):,.1f}", tc_right),
            Paragraph(f"{float(r.get('operarios_requeridos') or 0):.1f}", tc_right),
            Paragraph(f"{int(r.get('operarios_fijos') or 0)}", tc_right),
            Paragraph(br_txt, tc_right_bold),
            Paragraph(str(r.get("estado") or "-"), tc_center),
        ])
    table_rows.append([
        Paragraph(f"Total ({len(filas)} sem.)", tc_bold),
        Paragraph("-", tc_center),
        Paragraph("-", tc_center),
        Paragraph(f"{tot_esq:,d}", tc_right_bold),
        Paragraph(f"{tot_ban:,d}", tc_right_bold),
        Paragraph(f"{tot_cam:,.1f}", tc_right_bold),
        Paragraph(f"{tot_hreq:,.1f}", tc_right_bold),
        Paragraph(f"{tot_hdisp:,.1f}", tc_right_bold),
        Paragraph(f"{ops_prom:.1f} prom.", tc_right_bold),
        Paragraph("-", tc_center),
        Paragraph(f"{'+' if brecha_prom > 0 else ''}{brecha_prom:.1f} prom.", tc_right_bold),
        Paragraph("", tc_center),
    ])

    col_w = [56, 48, 92, 58, 52, 44, 54, 54, 52, 48, 54, 152]
    t_body = Table(table_rows, colWidths=col_w, repeatRows=1)
    t_body.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1b5e20')),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('GRID', (0, 0), (-1, -1), 0.4, colors.HexColor('#cbd5e1')),
        ('ROWBACKGROUNDS', (0, 1), (-1, -2), [colors.white, colors.HexColor('#f8fafc')]),
        ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor('#ecfdf5')),
        ('LINEABOVE', (0, -1), (-1, -1), 1.2, colors.HexColor('#1b5e20')),
        ('TOPPADDING', (0, 0), (-1, -1), pad),
        ('BOTTOMPADDING', (0, 0), (-1, -1), pad),
        ('LEFTPADDING', (0, 0), (-1, -1), 4),
        ('RIGHTPADDING', (0, 0), (-1, -1), 4),
    ]))
    elements.append(t_body)

    def _draw_footer(canvas, _doc):
        canvas.saveState()
        canvas.setStrokeColor(colors.HexColor('#94a3b8'))
        canvas.setLineWidth(0.6)
        for x0, x1, lbl in [(20, 210, "Elaboró / Planeación S&OP"), (285, 475, "Revisó / Propagación"), (550, 740, "Aprobó / Gerencia")]:
            canvas.line(x0, 26, x1, 26)
            if x0 == 20 and actor_nombre:
                canvas.setFont("Helvetica-Bold", 7.2)
                canvas.setFillColor(colors.HexColor('#0f172a'))
                canvas.drawCentredString((x0 + x1) / 2, 29, str(actor_nombre).strip())
            canvas.setFont("Helvetica", 7.2)
            canvas.setFillColor(colors.HexColor('#334155'))
            canvas.drawCentredString((x0 + x1) / 2, 16, lbl)
        canvas.setFont("Helvetica", 6.8)
        canvas.setFillColor(colors.HexColor('#64748b'))
        canvas.drawString(14, 6, f"Trazabilidad SSOT · Generado por: {actor_nombre} ({actor_rol}) · {now_str} · {_app_label}")
        canvas.drawRightString(778, 6, "Página 1 de 1")
        canvas.restoreState()

    doc.build(elements, onFirstPage=_draw_footer, onLaterPages=_draw_footer)
    return buffer.getvalue()
