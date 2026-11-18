"""
Generador Automatizado de Dossier Visual en PDF para los Módulos Restantes (M7 a M11)
Sistema S&OP Enterprise — Resolución Full HD (1920x1080)
"""

import os
import sys
import time
from datetime import datetime
from PIL import Image
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image as RLImage, Table, TableStyle, PageBreak
from reportlab.pdfgen import canvas
from playwright.sync_api import sync_playwright

BASE_URL = os.environ.get("STREAMLIT_URL", "http://localhost:8501")
OUTPUT_PDF = os.path.join("docs", "auditoria", "07_11_Evidencia_Visual_Restantes.pdf")
CAPTURES_DIR = os.path.join("docs", "auditoria", "capturas_restantes")

os.makedirs(CAPTURES_DIR, exist_ok=True)
os.makedirs(os.path.dirname(OUTPUT_PDF), exist_ok=True)

class NumberedCanvas(canvas.Canvas):
    """Canvas de ReportLab con paginación profesional para Dossier Ejecutivo."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states = []

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self.draw_page_decorations(num_pages)
            super().showPage()
        super().save()

    def draw_page_decorations(self, page_count):
        self.saveState()
        self.setFont("Helvetica-Bold", 8)
        self.setFillColor(colors.HexColor("#0F766E"))
        self.drawString(30, 570, "S&OP ENTERPRISE SUITE — AUDITORÍA TÉCNICA Y RADIOGRAFÍA VISUAL FULL HD (1920x1080)")
        
        self.setFont("Helvetica", 8)
        self.setFillColor(colors.HexColor("#64748B"))
        self.drawRightString(812, 570, f"Generado: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
        
        # Línea superior
        self.setStrokeColor(colors.HexColor("#CBD5E1"))
        self.setLineWidth(0.6)
        self.line(30, 564, 812, 564)
        
        # Línea inferior
        self.line(30, 28, 812, 28)
        self.drawString(30, 18, "Sistema Integrado S&OP — Radiografía Consolidada de Módulos Operativos y Gobernanza (M7 - M11)")
        self.drawRightString(812, 18, f"Página {self._pageNumber} de {page_count}")
        self.restoreState()

def capturar_pantallas_restantes():
    capturas = []

    plan_capturas = [
        {
            "modulo": "Curvas e Índices (Campo)",
            "codigo": "M07",
            "tabs": [
                ("Análisis por Flor y Periodo", "Calibración de Curvas Sigmoideas y Comportamiento Histórico"),
                ("Ficha Técnica INV", "Curvas Fenológicas Varietales y Parámetros Agronómicos"),
                ("Programación de Labores en Cultivo", "Programación de Desbotone y Arranques de Camas"),
                ("Ingreso y Simulación de Datos", "Datalake de Siembras, Curvas Reales y Simulación"),
            ]
        },
        {
            "modulo": "Comité y Actas S&OP",
            "codigo": "M08",
            "tabs": [
                ("Planificación y Contrapropuesta", "Gobernanza de Cierre Mensual S&OP y Balance de Demanda vs Capacidad"),
                ("Gestión de Distribución MVA", "Distribución de Cuotas Comerciales por Variedad y Temporada"),
            ]
        },
        {
            "modulo": "Programación y Corte Diario",
            "codigo": "M09",
            "tabs": [
                ("Distribución de Corte Diario", "Programación Operativa Diaria de Cosecha por Bloque y Cuadrilla"),
                ("Seguimiento y Balance de Temporadas", "Balance de Rendimiento de Corte y Seguimiento de Cumplimiento"),
            ]
        },
        {
            "modulo": "Parametrización y Gobernanza",
            "codigo": "M10",
            "tabs": [
                ("Identidad y Marca", "Configuración Corporativa White-Label, Razón Social y Unidades"),
                ("Cultivos y Fenología", "Catálogo Dinámico de Cultivos, Densidades y Ciclos Vegetativos"),
                ("Capacidad e Infraestructura", "Inventario Físico de Camas, Áreas y Metas de Producción"),
                ("Mano de Obra y Calendario", "Rendimientos de Cuadrilla, Jornadas Laborales y Festivos"),
                ("Gobernanza S&OP y Datos Maestros", "Horizontes de Planeación y Sincronización Centralizada SQLite"),
            ]
        },
        {
            "modulo": "Gestión de Usuarios",
            "codigo": "M11",
            "tabs": [
                ("Directorio de Usuarios", "Control de Acceso Basado en Roles (RBAC) y Directorio Activo"),
                ("Registrar Nuevo Usuario", "Alta de Cuentas y Políticas de Seguridad Criptográfica"),
                ("Modificar Rol y Credenciales", "Mantenimiento de Perfiles, Reseteo Forzoso de Claves y Bloqueo"),
            ]
        }
    ]

    print("Iniciando navegador Playwright para captura de evidencias...")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1920, "height": 1080})
        
        # 1. Login
        print("Accediendo a login...")
        page.goto(BASE_URL)
        page.wait_for_selector('button[kind="primaryFormSubmit"]', timeout=15000)
        page.click('button[kind="primaryFormSubmit"]')
        time.sleep(3)

        # 2. Recorrer módulos
        for mod_cfg in plan_capturas:
            mod_nom = mod_cfg["modulo"]
            mod_cod = mod_cfg["codigo"]
            print(f"\n[Auditoría] Navegando a módulo {mod_cod}: {mod_nom}...")

            # Click en radio del sidebar
            radio_opt = page.locator(f'[data-testid="stSidebar"] [data-testid="stRadio"] label:has-text("{mod_nom}")')
            if radio_opt.count() > 0:
                radio_opt.first.click()
                time.sleep(2.5)
            else:
                print(f"Error: no se encontró radio para {mod_nom}")
                continue

            # Recorrer pestañas del módulo
            for tab_titulo, tab_desc in mod_cfg["tabs"]:
                print(f"  -> Pestaña: {tab_titulo}...")
                tab_locator = page.locator(f'div[data-testid="stTab"]:has-text("{tab_titulo}")')
                if tab_locator.count() > 0:
                    tab_locator.first.click()
                    time.sleep(2.0)
                else:
                    print(f"     Aviso: selector exacto no encontrado para '{tab_titulo}', buscando coincidencia parcial...")
                    tab_parcial = page.locator(f'div[data-testid="stTab"]').filter(has_text=tab_titulo[:12])
                    if tab_parcial.count() > 0:
                        tab_parcial.first.click()
                        time.sleep(2.0)

                # Tomar captura Full HD
                sanitized_tab = "".join(c if c.isalnum() else "_" for c in tab_titulo)[:25]
                filename = f"{mod_cod}_{sanitized_tab}.png"
                img_path = os.path.join(CAPTURES_DIR, filename)
                page.screenshot(path=img_path, full_page=False)

                capturas.append({
                    "control": f"{mod_cod} — {mod_nom}",
                    "titulo": f"Pestaña: {tab_titulo}",
                    "subtitulo": f"{tab_desc} | S&OP Enterprise Suite 2026",
                    "path": img_path
                })
                print(f"     Captura guardada: {filename}")

        browser.close()

    return capturas

def compilar_pdf(capturas: list, output_path: str):
    print(f"\nCompilando PDF institucional con {len(capturas)} evidencias...")
    doc = SimpleDocTemplate(
        output_path,
        pagesize=landscape(A4),
        leftMargin=30,
        rightMargin=30,
        topMargin=36,
        bottomMargin=34
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        'SlideTitle',
        parent=styles['Heading1'],
        fontName='Helvetica-Bold',
        fontSize=13,
        leading=16,
        textColor=colors.HexColor('#0F172A')
    )
    subtitle_style = ParagraphStyle(
        'SlideSubtitle',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=8.5,
        leading=11,
        textColor=colors.HexColor('#475569')
    )
    badge_style = ParagraphStyle(
        'Badge',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=8.5,
        leading=11,
        textColor=colors.HexColor('#047857')
    )

    elements = []

    for idx, item in enumerate(capturas):
        titulo = item.get("titulo", f"Evidencia Visual {idx + 1}")
        subtitulo = item.get("subtitulo", "")
        img_path = item.get("path")
        control = item.get("control", "Módulo S&OP")
        
        header_data = [
            [
                Paragraph(f"<b>[{control}]</b> {titulo}", title_style),
                Paragraph("<b>AUDITORÍA TÉCNICA: ESTADO REAL EN VIVO</b>", badge_style)
            ],
            [
                Paragraph(subtitulo, subtitle_style),
                Paragraph("<b>Resolución: Full HD (1920x1080)</b>", subtitle_style)
            ]
        ]
        t_header = Table(header_data, colWidths=[610, 172])
        t_header.setStyle(TableStyle([
            ('VALIGN', (0,0), (-1,-1), 'TOP'),
            ('ALIGN', (1,0), (1,-1), 'RIGHT'),
            ('BOTTOMPADDING', (0,0), (-1,-1), 1),
            ('TOPPADDING', (0,0), (-1,-1), 0),
        ]))
        elements.append(t_header)
        elements.append(Spacer(1, 6))

        if os.path.exists(img_path):
            with Image.open(img_path) as im:
                orig_w, orig_h = im.size
            aspect = orig_h / orig_w
            target_w = 782
            target_h = target_w * aspect
            if target_h > 475:
                target_h = 475
                target_w = target_h / aspect
            
            rl_img = RLImage(img_path, width=target_w, height=target_h)
            elements.append(rl_img)
        
        if idx < len(capturas) - 1:
            elements.append(PageBreak())

    doc.build(elements, canvasmaker=NumberedCanvas)
    print(f"[OK] Dossier PDF generado exitosamente en: {output_path}")

if __name__ == "__main__":
    capturas = capturar_pantallas_restantes()
    compilar_pdf(capturas, OUTPUT_PDF)
