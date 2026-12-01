"""
Servicio Oficial de Emisión de Cédulas de Cama (Etiquetas Térmicas 100x55 mm).
Genera las cédulas de identificación física a partir del Inventario Vivo (Plano de Siembra Real)
para su impresión en rollos de etiquetas en impresoras térmicas de 203 DPI (Zebra, TSC, Honeywell).
"""

import io
import base64
import textwrap
from datetime import datetime, date, timedelta
import pandas as pd
from sqlalchemy.orm import Session
from sqlalchemy import text

from reportlab.lib.units import inch, mm
from reportlab.pdfgen import canvas
from reportlab.lib.colors import black, white

from app.services.enraizamiento_service import clasificar_temporada_semana

MESES_ESP = {
    1: "ene", 2: "feb", 3: "mar", 4: "abr", 5: "may", 6: "jun",
    7: "jul", 8: "ago", 9: "sep", 10: "oct", 11: "nov", 12: "dic"
}


def formatear_fecha_corta(dt) -> str:
    """Convierte un datetime o date a formato corto en español: DD-mes.-AA (ej. 23-oct.-26)."""
    if dt is None or pd.isna(dt):
        return ""
    if isinstance(dt, str):
        try:
            dt = datetime.strptime(str(dt).split()[0].strip(), "%Y-%m-%d")
        except Exception:
            return str(dt)
    try:
        mes = MESES_ESP.get(dt.month, "")
        return f"{dt.day}-{mes}.-{str(dt.year)[2:]}"
    except Exception:
        return str(dt)


def parsear_fecha_segura(val):
    """Parsea una fecha a objeto datetime.date o None con soporte dinámico ISO y dayfirst=True."""
    if val is None or pd.isna(val):
        return None
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    if isinstance(val, pd.Timestamp):
        return val.date()
    if isinstance(val, str):
        val_clean = str(val).split()[0].strip()
        # 1. Probar ISO directo YYYY-MM-DD
        try:
            return datetime.strptime(val_clean, "%Y-%m-%d").date()
        except ValueError:
            pass
        # 2. Escaneo dinámico con dayfirst=True
        try:
            dt = pd.to_datetime(val_clean, dayfirst=True)
            if pd.notnull(dt):
                return dt.date()
        except Exception:
            pass
        # 3. Formatos tradicionales
        for fmt in ("%d/%m/%Y", "%Y/%m/%d", "%d-%m-%Y"):
            try:
                return datetime.strptime(val_clean, fmt).date()
            except ValueError:
                continue
    return None


def obtener_cedulas_inventario_vivo(
    db: Session,
    bloque: str = None,
    nave: int = None,
    variedad: str = None,
    fecha_siembra_desde = None,
    fecha_siembra_hasta = None,
    busqueda_cama: str = None
) -> list[dict]:
    """
    Consulta las camas del Inventario Vivo oficial (`siembras` con estado `EN_PRODUCCION`),
    las geolocaliza con `ubicaciones` / `maestro_camas_fisicas` y calcula todos los hitos
    fenológicos cruzando con la tabla `variedades`.
    """
    sql = text("""
        SELECT
            s.id,
            COALESCE(u.sede, 'CH') AS sede,
            COALESCE(u.bloque, '') AS bloque,
            COALESCE(u.nave, mc.nave, 0) AS nave,
            COALESCE(u.lado, '') AS lado,
            COALESCE(u.cama, '') AS cama,
            COALESCE(v.flor, '') AS flor,
            COALESCE(v.color, '') AS color,
            COALESCE(v.nombre, '') AS variedad,
            s.fecha_siembra,
            COALESCE(s.plantas_sembradas, 0) AS plantas,
            COALESCE(NULLIF(s.area_m2, 0), NULLIF(u.area_m2, 0), mc.area_m2, 0.0) AS area_m2,
            COALESCE(v.dia_inicio, 72) AS dia_inicio,
            COALESCE(v.dia_pico, 76) AS dia_pico,
            COALESCE(v.dias_desb, 60) AS dias_desb,
            COALESCE(v.corte_luz, 16) AS corte_luz,
            COALESCE(v.dias_ciclo, 84) AS dias_ciclo
        FROM siembras s
        JOIN ubicaciones u ON s.ubicacion_id = u.id
        JOIN variedades v ON s.variedad_id = v.id
        LEFT JOIN maestro_camas_fisicas mc
          ON mc.bloque = PRINTF('%02d', CAST(REPLACE(u.bloque, '.0', '') AS INTEGER))
         AND mc.cama = CAST(REPLACE(u.cama, '.0', '') AS INTEGER)
         AND UPPER(TRIM(mc.lado)) = UPPER(TRIM(u.lado))
        WHERE s.estado = 'EN_PRODUCCION'
        ORDER BY u.bloque, nave, u.lado, u.cama
    """)

    df = pd.read_sql_query(sql, db.bind)
    if df.empty:
        return []

    # Normalizar columnas
    df['bloque'] = df['bloque'].astype(str).str.replace('.0', '', regex=False).str.strip().str.zfill(2)
    df['nave'] = pd.to_numeric(df['nave'], errors='coerce').fillna(0).astype(int)
    df['lado'] = df['lado'].astype(str).str.strip().str.upper()
    df['cama'] = df['cama'].astype(str).str.replace('.0', '', regex=False).str.strip().str.zfill(3)
    df['variedad'] = df['variedad'].astype(str).str.strip()
    df['concat'] = df['sede'].astype(str).str.strip() + '-' + df['bloque'] + '-' + df['lado'] + '-' + df['cama']

    # Filtros opcionales
    if bloque and bloque != "Todos":
        df = df[df['bloque'] == str(bloque).zfill(2)]
    if nave and nave > 0:
        df = df[df['nave'] == int(nave)]
    if variedad and variedad != "Todas":
        df = df[df['variedad'].str.lower() == variedad.strip().lower()]
    if busqueda_cama and busqueda_cama.strip():
        term = busqueda_cama.strip().upper()
        df = df[df['concat'].str.upper().str.contains(term) | df['cama'].str.contains(term)]

    # Cálculo dinámico de fecha escaneando columna de siembra (con prioridad estricta a formato ISO YYYY-MM-DD)
    col_fs = 'fecha_siembra' if 'fecha_siembra' in df.columns else ('F_SIEMBRA' if 'F_SIEMBRA' in df.columns else None)
    if col_fs:
        s_dt = pd.to_datetime(df[col_fs], format='%Y-%m-%d', errors='coerce')
        if s_dt.isna().any():
            s_fallback = pd.to_datetime(df[col_fs], dayfirst=True, errors='coerce')
            s_dt = s_dt.fillna(s_fallback)
        df['fecha_siembra_dt'] = s_dt
    else:
        df['fecha_siembra_dt'] = pd.NaT

    cedulas = []
    for _, r in df.iterrows():
        dt_pre = r.get('fecha_siembra_dt')
        if pd.notnull(dt_pre):
            fs_date = dt_pre.date()
        else:
            fs_date = parsear_fecha_segura(r.get('fecha_siembra'))
        if not fs_date:
            continue

        if fecha_siembra_desde and fs_date < fecha_siembra_desde:
            continue
        if fecha_siembra_hasta and fs_date > fecha_siembra_hasta:
            continue

        iso_yr, iso_wk, _ = fs_date.isocalendar()
        sem_siembra = f"{iso_yr}{iso_wk:02d}"

        c_luz_dias = int(r['corte_luz'])
        desb_dias = int(r['dias_desb'])
        ini_dias = int(r['dia_inicio'])
        pico_dias = int(r['dia_pico'])
        ciclo_dias = int(r['dias_ciclo'])

        f_corte_luz = fs_date + timedelta(days=c_luz_dias)
        f_desb = fs_date + timedelta(days=desb_dias)
        f_inicio = fs_date + timedelta(days=ini_dias)
        f_pico = fs_date + timedelta(days=pico_dias)
        f_arranque = fs_date + timedelta(days=ciclo_dias)

        pico_yr, pico_wk, _ = f_pico.isocalendar()
        sem_pico = f"{pico_yr}{pico_wk:02d}"
        temp_nom = clasificar_temporada_semana(int(sem_pico) if str(sem_pico).isdigit() else 202704)

        cedulas.append({
            "id": int(r['id']),
            "concat": str(r['concat']),
            "sede": str(r['sede']),
            "bloque": str(r['bloque']),
            "nave": int(r['nave']),
            "lado": str(r['lado']),
            "cama": str(r['cama']),
            "flor": str(r['flor']),
            "color": str(r['color']),
            "variedad": str(r['variedad']),
            "plantas": int(r['plantas']),
            "area_m2": float(r['area_m2']),
            "fecha_siembra": fs_date,
            "fecha_siembra_str": formatear_fecha_corta(fs_date),
            "semana_siembra_str": sem_siembra,
            "corte_luz_dias": c_luz_dias,
            "fecha_corte_luz": f_corte_luz,
            "corte_luz_str": formatear_fecha_corta(f_corte_luz),
            "desb_dias": desb_dias,
            "fecha_desb": f_desb,
            "desb_str": formatear_fecha_corta(f_desb),
            "inicio_dias": ini_dias,
            "fecha_inicio": f_inicio,
            "inicio_str": formatear_fecha_corta(f_inicio),
            "pico_dias": pico_dias,
            "fecha_pico": f_pico,
            "dia_pico_str": formatear_fecha_corta(f_pico),
            "semana_pico_str": sem_pico,
            "temporada": temp_nom,
            "ciclo_dias": ciclo_dias,
            "fecha_arranque": f_arranque,
            "arranque_str": formatear_fecha_corta(f_arranque)
        })

    return cedulas


def _dibujar_etiqueta_canvas(c: canvas.Canvas, data: dict, w_pt: float, h_pt: float):
    """
    Dibuja una etiqueta individual de 100x55 mm en el canvas de ReportLab con:
    - Franja negra superior de 4.5 mm (área de grapado).
    - Bloques invertidos en negro sólido y texto blanco.
    - Tipografía optimizada para resolución de 203 DPI.
    """
    staple_h = 4.5 * mm
    c.setFillColor(black)
    # Franja de grapado superior
    c.rect(0, h_pt - staple_h, w_pt, staple_h, fill=1, stroke=0)

    mx = 1.2 * mm
    my = 1.0 * mm
    uw = w_pt - 2 * mx
    top_y = h_pt - staple_h - my

    # 7 filas proporcionales que suman el alto útil (47.5 mm)
    r_heights = [5.8 * mm, 5.0 * mm, 8.5 * mm, 6.8 * mm, 6.0 * mm, 9.4 * mm, 6.0 * mm]

    y_tops = [top_y]
    for rh in r_heights[:-1]:
        y_tops.append(y_tops[-1] - rh)

    def draw_box(x, y, cw, ch, text="", bg_black=False, font="Helvetica-Bold", font_size=8, align="center", is_italic=False):
        if bg_black:
            c.setFillColor(black)
            c.rect(x, y, cw, ch, fill=1, stroke=1)
            c.setFillColor(white)
        else:
            c.setFillColor(white)
            c.rect(x, y, cw, ch, fill=1, stroke=1)
            c.setFillColor(black)

        if text:
            actual_font = font
            if is_italic:
                actual_font = "Helvetica-BoldOblique"
            c.setFont(actual_font, font_size)
            text_y = y + (ch - font_size) / 2.0 + 1.0
            if align == "center":
                c.drawCentredString(x + cw / 2.0, text_y, str(text))
            elif align == "left":
                c.drawString(x + 2.5, text_y, str(text))
            elif align == "right":
                c.drawRightString(x + cw - 2.5, text_y, str(text))

    c.setLineWidth(0.6)
    c.setStrokeColor(black)

    # 1. Cabezal Geográfico
    r1_y = y_tops[0] - r_heights[0]
    r1_h = r_heights[0]
    cols_r1 = [13.5 * mm, 10.0 * mm, 12.0 * mm, 10.0 * mm, 12.0 * mm, 8.0 * mm, 14.0 * mm, uw - (13.5 + 10.0 + 12.0 + 10.0 + 12.0 + 8.0 + 14.0) * mm]
    labels_r1 = [
        ("Bloque", 8), (str(data.get('bloque', '')), 10),
        ("Nave", 8), (str(data.get('nave', '')), 10),
        ("Lado", 8), (str(data.get('lado', '')), 10),
        ("Cama", 8), (str(data.get('cama', '')), 10)
    ]
    cur_x = mx
    for w_col, (txt, fsz) in zip(cols_r1, labels_r1):
        draw_box(cur_x, r1_y, w_col, r1_h, txt, bg_black=False, font_size=fsz)
        cur_x += w_col

    # 2. Temporada Comercial
    r2_y = y_tops[1] - r_heights[1]
    r2_h = r_heights[1]
    draw_box(mx, r2_y, uw, r2_h, data.get('temporada', 'Every Day'), bg_black=False, font_size=9, align="center")

    # 3. Variedad y Fecha de Siembra
    r3_y = y_tops[2] - r_heights[2]
    r3_h = r_heights[2]
    w_vlbl = 17.0 * mm
    w_fslbl = 21.0 * mm
    w_fsval = 26.0 * mm
    w_vval = uw - w_vlbl - w_fslbl - w_fsval
    draw_box(mx, r3_y, w_vlbl, r3_h, "Variedad", bg_black=False, font_size=8)
    draw_box(mx + w_vlbl, r3_y, w_vval, r3_h, data.get('variedad', ''), bg_black=True, font_size=12.5)
    draw_box(mx + w_vlbl + w_vval, r3_y, w_fslbl, r3_h, "Fecha Siembra", bg_black=False, font_size=7)
    draw_box(mx + w_vlbl + w_vval + w_fslbl, r3_y, w_fsval, r3_h, data.get('fecha_siembra_str', ''), bg_black=True, font_size=9.5)

    # 4. Corte de Luz y Semana de Siembra
    r4_y = y_tops[3] - r_heights[3]
    r4_h = r_heights[3]
    w_cllbl = 20.0 * mm
    w_clval = 26.0 * mm
    w_sslbl = 27.0 * mm
    w_ssval = uw - w_cllbl - w_clval - w_sslbl
    draw_box(mx, r4_y, w_cllbl, r4_h, "Corte de Luz", bg_black=False, font_size=7.5)
    draw_box(mx + w_cllbl, r4_y, w_clval, r4_h, data.get('corte_luz_str', ''), bg_black=False, font_size=10)
    draw_box(mx + w_cllbl + w_clval, r4_y, w_sslbl, r4_h, "Semana de Siembra", bg_black=False, font_size=7.5)
    draw_box(mx + w_cllbl + w_clval + w_sslbl, r4_y, w_ssval, r4_h, str(data.get('semana_siembra_str', '')), bg_black=False, font_size=11)

    # 5. Desbotone e Inicio de Cosecha
    r5_y = y_tops[4] - r_heights[4]
    r5_h = r_heights[4]
    w_dlbl = 15.0 * mm
    w_dval = 31.0 * mm
    w_inlbl = 18.0 * mm
    w_inval = uw - w_dlbl - w_dval - w_inlbl
    draw_box(mx, r5_y, w_dlbl, r5_h, "Desb.", bg_black=False, font_size=8)
    draw_box(mx + w_dlbl, r5_y, w_dval, r5_h, data.get('desb_str', ''), bg_black=True, font_size=9.5)
    draw_box(mx + w_dlbl + w_dval, r5_y, w_inlbl, r5_h, "Inicio", bg_black=False, font_size=8)
    draw_box(mx + w_dlbl + w_dval + w_inlbl, r5_y, w_inval, r5_h, data.get('inicio_str', ''), bg_black=True, font_size=9.5)

    # 6. Semana Pico (Elemento Principal)
    r6_y = y_tops[5] - r_heights[5]
    r6_h = r_heights[5]
    w_splbl = 18.0 * mm
    w_spval = uw - w_splbl
    draw_box(mx, r6_y, w_splbl, r6_h, "Sem Pico", bg_black=False, font_size=8)
    draw_box(mx + w_splbl, r6_y, w_spval, r6_h, str(data.get('semana_pico_str', '')), bg_black=False, font_size=21, is_italic=True)

    # 7. Día Pico y Arranque
    r7_y = y_tops[6] - r_heights[6]
    r7_h = r_heights[6]
    w_dplbl = 16.0 * mm
    w_dpval = 30.0 * mm
    w_arlbl = 18.0 * mm
    w_arval = uw - w_dplbl - w_dpval - w_arlbl
    draw_box(mx, r7_y, w_dplbl, r7_h, "Día Pico", bg_black=False, font_size=8)
    draw_box(mx + w_dplbl, r7_y, w_dpval, r7_h, data.get('dia_pico_str', ''), bg_black=True, font_size=9.5)
    draw_box(mx + w_dplbl + w_dpval, r7_y, w_arlbl, r7_h, "Arranque", bg_black=False, font_size=8)
    draw_box(mx + w_dplbl + w_dpval + w_arlbl, r7_y, w_arval, r7_h, data.get('arranque_str', ''), bg_black=True, font_size=9.5)


def generar_pdf_cedulas_rollo(cedulas: list[dict]) -> bytes:
    """
    Genera un archivo PDF vectorial donde cada página es exactamente una etiqueta
    física de 100 x 55 mm para envío directo a la impresora térmica.
    """
    if not cedulas:
        return b""

    buf = io.BytesIO()
    # Dimensiones exactas calibradas al material Seagull 'Cedulas' (3.94 x 2.19 in)
    w_pt = 3.94 * inch
    h_pt = 2.19 * inch

    c = canvas.Canvas(buf, pagesize=(w_pt, h_pt))
    for data in cedulas:
        _dibujar_etiqueta_canvas(c, data, w_pt, h_pt)
        c.showPage()

    c.save()
    return buf.getvalue()


def generar_cedula_html_card(cedula: dict) -> str:
    """
    Genera una tarjeta HTML interactiva que replica exactamente la etiqueta de 100x55 mm
    con su franja de grapa superior, contraste monocromático y proporciones de campo.
    """
    raw_html = f"""<div style="width: 100%; max-width: 440px; background: #ffffff; border: 2px solid #000000; border-radius: 4px; box-shadow: 0 4px 12px rgba(0,0,0,0.15); font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; color: #000000; margin: 8px auto; overflow: hidden; user-select: none;">
<div style="background: #000000; color: #ffffff; height: 18px; line-height: 18px; text-align: center; font-size: 0.65rem; font-weight: 700; letter-spacing: 2px;">
::: ZONA DE GRAPADO (CABEZAL) :::
</div>
<div style="padding: 6px 8px 8px 8px;">
<table style="width: 100%; border-collapse: collapse; margin-bottom: 3px; text-align: center; font-size: 0.72rem; border: 1px solid #000;">
<tr style="background: #fff; font-weight: 700;">
<td style="border: 1px solid #000; padding: 2px 4px; width: 14%;">Bloque</td>
<td style="border: 1px solid #000; padding: 2px 4px; width: 11%; font-size: 0.85rem;">{cedula.get('bloque', '')}</td>
<td style="border: 1px solid #000; padding: 2px 4px; width: 13%;">Nave</td>
<td style="border: 1px solid #000; padding: 2px 4px; width: 11%; font-size: 0.85rem;">{cedula.get('nave', '')}</td>
<td style="border: 1px solid #000; padding: 2px 4px; width: 13%;">Lado</td>
<td style="border: 1px solid #000; padding: 2px 4px; width: 10%; font-size: 0.85rem;">{cedula.get('lado', '')}</td>
<td style="border: 1px solid #000; padding: 2px 4px; width: 14%;">Cama</td>
<td style="border: 1px solid #000; padding: 2px 4px; width: 14%; font-size: 0.85rem;">{cedula.get('cama', '')}</td>
</tr>
</table>
<div style="border: 1px solid #000; text-align: center; font-weight: 700; font-size: 0.78rem; padding: 2px 0; margin-bottom: 3px; background: #fff;">
{cedula.get('temporada', 'Every Day')}
</div>
<table style="width: 100%; border-collapse: collapse; margin-bottom: 3px; text-align: center; font-size: 0.70rem; border: 1px solid #000;">
<tr>
<td style="border: 1px solid #000; width: 18%; font-weight: 700; background: #fff;">Variedad</td>
<td style="border: 1px solid #000; width: 38%; font-weight: 900; font-size: 0.95rem; background: #000; color: #fff; padding: 4px 2px;">
{cedula.get('variedad', '')}
</td>
<td style="border: 1px solid #000; width: 22%; font-weight: 700; background: #fff; line-height: 1.1;">Fecha<br>Siembra</td>
<td style="border: 1px solid #000; width: 22%; font-weight: 800; font-size: 0.75rem; background: #000; color: #fff; padding: 4px 2px;">
{cedula.get('fecha_siembra_str', '')}
</td>
</tr>
</table>
<table style="width: 100%; border-collapse: collapse; margin-bottom: 3px; text-align: center; font-size: 0.70rem; border: 1px solid #000;">
<tr style="font-weight: 700;">
<td style="border: 1px solid #000; width: 22%; background: #fff;">Corte de Luz</td>
<td style="border: 1px solid #000; width: 28%; font-size: 0.82rem; background: #fff; padding: 2px;">{cedula.get('corte_luz_str', '')}</td>
<td style="border: 1px solid #000; width: 30%; background: #fff;">Semana de Siembra</td>
<td style="border: 1px solid #000; width: 20%; font-size: 0.85rem; background: #fff; padding: 2px;">{cedula.get('semana_siembra_str', '')}</td>
</tr>
</table>
<table style="width: 100%; border-collapse: collapse; margin-bottom: 3px; text-align: center; font-size: 0.70rem; border: 1px solid #000;">
<tr>
<td style="border: 1px solid #000; width: 16%; font-weight: 700; background: #fff;">Desb.</td>
<td style="border: 1px solid #000; width: 34%; font-weight: 800; font-size: 0.75rem; background: #000; color: #fff; padding: 2px;">{cedula.get('desb_str', '')}</td>
<td style="border: 1px solid #000; width: 16%; font-weight: 700; background: #fff;">Inicio</td>
<td style="border: 1px solid #000; width: 34%; font-weight: 800; font-size: 0.75rem; background: #000; color: #fff; padding: 2px;">{cedula.get('inicio_str', '')}</td>
</tr>
</table>
<table style="width: 100%; border-collapse: collapse; margin-bottom: 3px; text-align: center; border: 1px solid #000;">
<tr>
<td style="border: 1px solid #000; width: 20%; font-weight: 700; font-size: 0.75rem; background: #fff;">Sem Pico</td>
<td style="border: 1px solid #000; width: 80%; font-weight: 900; font-style: italic; font-size: 1.45rem; letter-spacing: 2px; padding: 2px; background: #fff;">
{cedula.get('semana_pico_str', '')}
</td>
</tr>
</table>
<table style="width: 100%; border-collapse: collapse; text-align: center; font-size: 0.70rem; border: 1px solid #000;">
<tr>
<td style="border: 1px solid #000; width: 18%; font-weight: 700; background: #fff;">Día Pico</td>
<td style="border: 1px solid #000; width: 32%; font-weight: 800; font-size: 0.75rem; background: #000; color: #fff; padding: 2px;">{cedula.get('dia_pico_str', '')}</td>
<td style="border: 1px solid #000; width: 18%; font-weight: 700; background: #fff;">Arranque</td>
<td style="border: 1px solid #000; width: 32%; font-weight: 800; font-size: 0.75rem; background: #000; color: #fff; padding: 2px;">{cedula.get('arranque_str', '')}</td>
</tr>
</table>
</div>
</div>"""
    return textwrap.dedent(raw_html).strip()


def generar_html_para_impresion_directa(cedulas: list[dict]) -> str:
    """
    Genera un documento HTML completo optimizado para impresión directa del navegador
    a una impresora térmica con rollo de 100x55 mm (sin descargar archivos).
    Cada etiqueta tiene exactamente 100mm de ancho y 55mm de alto con salto de página estricto.
    """
    labels_html = []
    for c in cedulas:
        l_html = f"""
        <div class="page-label">
            <div class="staple-strip">::: ZONA DE GRAPADO (CABEZAL) :::</div>
            <div class="label-body">
                <!-- Fila 1: Ubicacion -->
                <table class="grid" style="font-size: 7.5pt; font-weight: 700;">
                    <tr>
                        <td style="width: 14%;">Bloque</td>
                        <td style="width: 11%; font-size: 9pt;">{c.get('bloque', '')}</td>
                        <td style="width: 13%;">Nave</td>
                        <td style="width: 11%; font-size: 9pt;">{c.get('nave', '')}</td>
                        <td style="width: 13%;">Lado</td>
                        <td style="width: 10%; font-size: 9pt;">{c.get('lado', '')}</td>
                        <td style="width: 14%;">Cama</td>
                        <td style="width: 14%; font-size: 9pt;">{c.get('cama', '')}</td>
                    </tr>
                </table>
                <!-- Fila 2: Temporada -->
                <div style="border: 1px solid #000; text-align: center; font-weight: 700; font-size: 8pt; padding: 1.5px 0; margin-bottom: 0.8mm; background: #fff;">
                    {c.get('temporada', 'Every Day')}
                </div>
                <!-- Fila 3: Variedad y Fecha Siembra -->
                <table class="grid" style="font-size: 7pt;">
                    <tr>
                        <td style="width: 18%; font-weight: 700; background: #fff;">Variedad</td>
                        <td style="width: 38%; font-weight: 900; font-size: 9.5pt; background: #000; color: #fff; padding: 2px;">
                            {c.get('variedad', '')}
                        </td>
                        <td style="width: 22%; font-weight: 700; background: #fff; line-height: 1.1;">Fecha<br>Siembra</td>
                        <td style="width: 22%; font-weight: 800; font-size: 7.5pt; background: #000; color: #fff; padding: 2px;">
                            {c.get('fecha_siembra_str', '')}
                        </td>
                    </tr>
                </table>
                <!-- Fila 4: Corte Luz y Semana Siembra -->
                <table class="grid" style="font-size: 7pt; font-weight: 700;">
                    <tr>
                        <td style="width: 22%; background: #fff;">Corte de Luz</td>
                        <td style="width: 28%; font-size: 8.5pt; background: #fff;">{c.get('corte_luz_str', '')}</td>
                        <td style="width: 30%; background: #fff;">Semana de Siembra</td>
                        <td style="width: 20%; font-size: 9pt; background: #fff;">{c.get('semana_siembra_str', '')}</td>
                    </tr>
                </table>
                <!-- Fila 5: Desbotone e Inicio -->
                <table class="grid" style="font-size: 7pt;">
                    <tr>
                        <td style="width: 16%; font-weight: 700; background: #fff;">Desb.</td>
                        <td style="width: 34%; font-weight: 800; font-size: 7.5pt; background: #000; color: #fff; padding: 1px;">{c.get('desb_str', '')}</td>
                        <td style="width: 16%; font-weight: 700; background: #fff;">Inicio</td>
                        <td style="width: 34%; font-weight: 800; font-size: 7.5pt; background: #000; color: #fff; padding: 1px;">{c.get('inicio_str', '')}</td>
                    </tr>
                </table>
                <!-- Fila 6: Semana Pico -->
                <table class="grid" style="margin-bottom: 0.8mm;">
                    <tr>
                        <td style="width: 20%; font-weight: 700; font-size: 7.5pt; background: #fff;">Sem Pico</td>
                        <td style="width: 80%; font-weight: 900; font-style: italic; font-size: 15pt; letter-spacing: 2px; padding: 1px; background: #fff;">
                            {c.get('semana_pico_str', '')}
                        </td>
                    </tr>
                </table>
                <!-- Fila 7: Dia Pico y Arranque -->
                <table class="grid" style="font-size: 7pt;">
                    <tr>
                        <td style="width: 18%; font-weight: 700; background: #fff;">Día Pico</td>
                        <td style="width: 32%; font-weight: 800; font-size: 7.5pt; background: #000; color: #fff; padding: 1px;">{c.get('dia_pico_str', '')}</td>
                        <td style="width: 18%; font-weight: 700; background: #fff;">Arranque</td>
                        <td style="width: 32%; font-weight: 800; font-size: 7.5pt; background: #000; color: #fff; padding: 1px;">{c.get('arranque_str', '')}</td>
                    </tr>
                </table>
            </div>
        </div>
        """
        labels_html.append(l_html)

    body_content = "\n".join(labels_html)

    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<title></title>
<style>
@page {{
    size: 3.94in 2.19in;
    margin: 0mm !important;
}}
@media print {{
    html, body {{
        width: 3.94in !important;
        height: 2.19in !important;
        margin: 0 !important;
        padding: 0 !important;
        -webkit-print-color-adjust: exact !important;
        print-color-adjust: exact !important;
    }}
    .page-label {{
        width: 3.94in !important;
        height: 2.19in !important;
        page-break-after: always;
        page-break-inside: avoid;
        box-sizing: border-box;
        overflow: hidden;
        margin: 0;
        padding: 0;
        background: #fff;
    }}
}}
@media screen {{
    body {{
        background: #e2e8f0;
        margin: 0;
        padding: 10px;
        font-family: Arial, sans-serif;
    }}
    .page-label {{
        width: 100mm;
        height: 55mm;
        margin: 10px auto;
        box-shadow: 0 2px 8px rgba(0,0,0,0.15);
        background: #fff;
        box-sizing: border-box;
        overflow: hidden;
        border: 1px solid #000;
    }}
}}
.staple-strip {{
    background: #000000;
    color: #ffffff;
    height: 4.5mm;
    line-height: 4.5mm;
    text-align: center;
    font-size: 6pt;
    font-weight: 700;
    letter-spacing: 1.5px;
}}
.label-body {{
    padding: 0.8mm 1.2mm;
    box-sizing: border-box;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Arial, sans-serif;
    color: #000000;
}}
table.grid {{
    width: 100%;
    border-collapse: collapse;
    margin-bottom: 0.6mm;
    text-align: center;
    border: 1px solid #000000;
}}
table.grid td {{
    border: 1px solid #000000;
    padding: 1px 2px;
}}
</style>
</head>
<body>
{body_content}
</body>
</html>"""


def generar_html_boton_impresion_directa(cedulas: list[dict], disabled: bool = False, disabled_reason: str = None) -> str:
    """
    Genera el HTML con JavaScript para apertura e impresión directa del PDF
    vectorial en horizontal (100x55 mm) en el navegador. Función pura de dominio (sin streamlit).
    """
    if not cedulas:
        return ""

    n_etiquetas = len(cedulas)

    if disabled:
        comp_html = f"""
        <div style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; width: 100%; margin: 0; padding: 0;">
            <button id="btnDirectPrint" disabled title="{disabled_reason or 'Impresión bloqueada por seguridad'}" style="
                width: 100%;
                height: 38px;
                background: #F1F5F9;
                color: #94A3B8;
                border: 1px solid #CBD5E1;
                border-radius: 6px;
                font-size: 0.88rem;
                font-weight: 700;
                cursor: not-allowed;
                display: inline-flex;
                align-items: center;
                justify-content: center;
                gap: 6px;
                opacity: 0.85;
            ">
                🔒 Impresión Bloqueada ({n_etiquetas} etiquetas)
            </button>
        </div>
        """
        return comp_html

    pdf_bytes = generar_pdf_cedulas_rollo(cedulas)
    pdf_b64 = base64.b64encode(pdf_bytes).decode('utf-8')
    n_etiquetas = len(cedulas)

    comp_html = f"""
    <div style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; width: 100%; margin: 0; padding: 0;">
        <button id="btnDirectPrint" onclick="abrirEImprimirPDF()" style="
            width: 100%;
            height: 38px;
            background: #0854a0;
            color: #ffffff;
            border: 1px solid #0854a0;
            border-radius: 6px;
            font-size: 0.88rem;
            font-weight: 700;
            cursor: pointer;
            display: inline-flex;
            align-items: center;
            justify-content: center;
            gap: 6px;
            box-shadow: 0 1px 3px rgba(0,0,0,0.12);
            transition: all 0.15s ease-in-out;
        " onmouseover="this.style.background='#0a6ed1'" onmouseout="this.style.background='#0854a0'">
            🖨️ Mandar a Imprimir ({n_etiquetas} etiquetas)
        </button>
    </div>
    <script>
    var base64Data = "{pdf_b64}";
    function abrirEImprimirPDF() {{
        var btn = document.getElementById('btnDirectPrint');
        var originalText = btn.innerHTML;
        btn.innerHTML = '⏳ Abriendo visor horizontal 100×55 mm...';
        btn.disabled = true;

        try {{
            var binary = atob(base64Data);
            var len = binary.length;
            var bytes = new Uint8Array(len);
            for (var i = 0; i < len; i++) {{
                bytes[i] = binary.charCodeAt(i);
            }}
            var blob = new Blob([bytes], {{ type: 'application/pdf' }});
            var blobUrl = URL.createObjectURL(blob);

            // Intentar impresion directa en iframe oculto primero
            var iframe = document.getElementById('pdf_direct_frame');
            if (iframe) {{
                iframe.remove();
            }}
            iframe = document.createElement('iframe');
            iframe.id = 'pdf_direct_frame';
            iframe.style.position = 'fixed';
            iframe.style.right = '0';
            iframe.style.bottom = '0';
            iframe.style.width = '0';
            iframe.style.height = '0';
            iframe.style.border = '0';
            iframe.src = blobUrl;
            document.body.appendChild(iframe);

            iframe.onload = function() {{
                setTimeout(function() {{
                    try {{
                        iframe.contentWindow.focus();
                        iframe.contentWindow.print();
                        btn.innerHTML = originalText;
                        btn.disabled = false;
                    }} catch(e) {{
                        // Si el navegador bloquea print() en iframe por politica de seguridad,
                        // abrir el PDF directamente en pestana limpia con orientacion horizontal
                        window.open(blobUrl, '_blank');
                        btn.innerHTML = originalText;
                        btn.disabled = false;
                    }}
                }}, 350);
            }};

            // Si no carga el iframe en 1.5s, abrir pestana
            setTimeout(function() {{
                if (btn.disabled) {{
                    window.open(blobUrl, '_blank');
                    btn.innerHTML = originalText;
                    btn.disabled = false;
                }}
            }}, 1500);

        }} catch(err) {{
            alert('Error al generar la vista de impresion: ' + err);
            btn.innerHTML = originalText;
            btn.disabled = false;
        }}
    }}
    </script>
    """
    return comp_html


