import os
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image, PageBreak
)
from reportlab.pdfgen import canvas

class NumberedCanvas(canvas.Canvas):
    def __init__(self, *args, **kwargs):
        super(NumberedCanvas, self).__init__(*args, **kwargs)
        self._saved_page_states = []

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self.draw_page_decorations(num_pages)
            super(NumberedCanvas, self).showPage()
        super(NumberedCanvas, self).save()

    def draw_page_decorations(self, page_count):
        self.saveState()
        self.setFont("Helvetica-Bold", 8)
        self.setFillColor(colors.HexColor("#0F172A"))
        
        # Header line & text
        self.setStrokeColor(colors.HexColor("#E2E8F0"))
        self.setLineWidth(0.8)
        self.line(36, 580, 756, 580)
        
        self.drawString(36, 586, "INGOR PLANNING SUITE ENTERPRISE v2.6 — BLINDAJE ARQUITECTÓNICO Y CERTIFICACIÓN DE MARCA")
        self.setFont("Helvetica", 8)
        self.setFillColor(colors.HexColor("#64748B"))
        self.drawRightString(756, 586, "ARQUITECTURA DE SOFTWARE OEM • ING. OSCAR ROBAYO")

        # Footer line & text
        self.setStrokeColor(colors.HexColor("#CBD5E1"))
        self.line(36, 32, 756, 32)
        
        self.setFont("Helvetica-Bold", 8)
        self.setFillColor(colors.HexColor("#0F172A"))
        self.drawString(36, 20, "Licenciatario Exclusivo: Jardines de Chía S.A.S. • Entorno S&OP Florícola")
        
        self.setFont("Helvetica", 7.5)
        self.setFillColor(colors.HexColor("#475569"))
        self.drawRightString(756, 20, f"Página {self._pageNumber} de {page_count}  |  INGOR Enterprise Systems • SSOT Relacional SQLite (WAL Mode)")
        self.restoreState()


def generar_dossier_certificacion_ingor():
    pdf_path = "docs/auditoria/INGOR_Certificacion_Identidad_Marca.pdf"
    os.makedirs(os.path.dirname(pdf_path), exist_ok=True)
    
    doc = SimpleDocTemplate(
        pdf_path,
        pagesize=landscape(letter),
        leftMargin=36,
        rightMargin=36,
        topMargin=42,
        bottomMargin=42
    )

    styles = getSampleStyleSheet()
    
    title_style = ParagraphStyle(
        'DocTitle',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=12,
        leading=15,
        textColor=colors.HexColor('#0F172A')
    )

    desc_style = ParagraphStyle(
        'DocDesc',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=8,
        leading=10.5,
        textColor=colors.HexColor('#475569')
    )

    meta_hdr = ParagraphStyle(
        'MetaHdr',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=7.2,
        leading=8.5,
        textColor=colors.HexColor('#1E293B')
    )

    meta_val = ParagraphStyle(
        'MetaVal',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=7.2,
        leading=8.5,
        textColor=colors.HexColor('#334155')
    )

    story = []

    # ==========================================
    # PÁGINA 1: LOGIN CORPORATIVO
    # ==========================================
    story.append(Paragraph("1. CERTIFICACIÓN DE ACCESO Y AUTENTICACIÓN (LOGIN CORPORATIVO INGOR)", title_style))
    story.append(Spacer(1, 2))
    story.append(Paragraph(
        "<b>Componente Validado:</b> Logotipo Horizontal Vectorial INGOR (altura 44px) centrado con circuito en <code>#0F172A</code>, nodo bicolor <code>#0F172A/#EA580C</code> y texto bold. Expander colapsado (<code>expanded=False</code>) y tarjeta ejecutiva inferior a 644px de altura, 100% visible sin recortes (límite 980px).",
        desc_style
    ))
    story.append(Spacer(1, 5))

    img_login = Image("docs/auditoria/captura_ingor_01_login.png", width=710, height=399)
    story.append(img_login)
    story.append(Spacer(1, 5))

    meta_p1 = [
        [
            Paragraph("<b>Identidad Vendor / OEM:</b>", meta_hdr),
            Paragraph("INGOR Planning Suite Enterprise (Ing. Oscar Robayo)", meta_val),
            Paragraph("<b>Bounding Box Footer:</b>", meta_hdr),
            Paragraph("Bottom Y: 644.3px (Límite visual seguro: 980px)", meta_val)
        ],
        [
            Paragraph("<b>Organización Licenciataria:</b>", meta_hdr),
            Paragraph("Jardines de Chía S.A.S. (Tenant Industrial)", meta_val),
            Paragraph("<b>Estado de Componentes:</b>", meta_hdr),
            Paragraph("Logo Vectorial Activo • Expander Plegado • Tabla 100% Ancho", meta_val)
        ]
    ]
    t_p1 = Table(meta_p1, colWidths=[130, 225, 145, 210])
    t_p1.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#F8FAFC')),
        ('BOX', (0,0), (-1,-1), 0.6, colors.HexColor('#CBD5E1')),
        ('INNERGRID', (0,0), (-1,-1), 0.4, colors.HexColor('#E2E8F0')),
        ('TOPPADDING', (0,0), (-1,-1), 2.5),
        ('BOTTOMPADDING', (0,0), (-1,-1), 2.5),
        ('LEFTPADDING', (0,0), (-1,-1), 6),
        ('RIGHTPADDING', (0,0), (-1,-1), 6),
    ]))
    story.append(t_p1)

    story.append(PageBreak())

    # ==========================================
    # PÁGINA 2: DASHBOARD GENERAL S&OP (M01)
    # ==========================================
    story.append(Paragraph("2. CONSOLA EJECUTIVA Y PANEL LATERAL (DASHBOARD GENERAL S&OP — M01)", title_style))
    story.append(Spacer(1, 2))
    story.append(Paragraph(
        "<b>Componentes Validados:</b> Top ShellBar con Isotipo Cuadrado INGOR (32x32px) + Monograma <code>S&OP</code> + Título <code>INGOR Planning / Inicio / Dashboard S&OP</code>. Menú Lateral ergonómico con los 11 módulos en una sola línea y Footer Ejecutivo Corporativo anclado al fondo (Bottom Y: 1,067px <= 1,072px).",
        desc_style
    ))
    story.append(Spacer(1, 5))

    img_dash = Image("docs/auditoria/captura_ingor_02_dashboard.png", width=710, height=399)
    story.append(img_dash)
    story.append(Spacer(1, 5))

    meta_p2 = [
        [
            Paragraph("<b>Top ShellBar Corporativa:</b>", meta_hdr),
            Paragraph("Isotipo Vectorial INGOR + Monograma + Módulo Activo", meta_val),
            Paragraph("<b>Ergonomía Sidebar:</b>", meta_hdr),
            Paragraph("11 módulos en 1 línea • Altura máxima contenida en 1,067px", meta_val)
        ],
        [
            Paragraph("<b>Footer Panel Lateral:</b>", meta_hdr),
            Paragraph("Logo INGOR + Badge v2.6 Enterprise | SQLite SSOT", meta_val),
            Paragraph("<b>Firma de Autoría:</b>", meta_hdr),
            Paragraph("Arquitectura e Ingeniería: Ing. Oscar Robayo • Licencia: JCh", meta_val)
        ]
    ]
    t_p2 = Table(meta_p2, colWidths=[130, 225, 145, 210])
    t_p2.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#F8FAFC')),
        ('BOX', (0,0), (-1,-1), 0.6, colors.HexColor('#CBD5E1')),
        ('INNERGRID', (0,0), (-1,-1), 0.4, colors.HexColor('#E2E8F0')),
        ('TOPPADDING', (0,0), (-1,-1), 2.5),
        ('BOTTOMPADDING', (0,0), (-1,-1), 2.5),
        ('LEFTPADDING', (0,0), (-1,-1), 6),
        ('RIGHTPADDING', (0,0), (-1,-1), 6),
    ]))
    story.append(t_p2)

    story.append(PageBreak())

    # ==========================================
    # PÁGINA 3: GOBERNANZA Y MEMBRETE (M10 TAB 1)
    # ==========================================
    story.append(Paragraph("3. PARAMETRIZACIÓN, GOBERNANZA Y MEMBRETE INSTITUCIONAL (M10 - PESTAÑA 1)", title_style))
    story.append(Spacer(1, 2))
    story.append(Paragraph(
        "<b>Componentes Validados:</b> Previsualización en tiempo real del Membrete Institucional con el Logo Vectorial Horizontal INGOR y las 4 Unidades de Dominio Agronómico. Tarjeta oficial de Certificación de Arquitectura y Propiedad Intelectual con ribete lateral en Naranja Industrial <code>#EA580C</code>.",
        desc_style
    ))
    story.append(Spacer(1, 5))

    img_gob1 = Image("docs/auditoria/captura_ingor_03_gobernanza_t1.png", width=710, height=399)
    story.append(img_gob1)
    story.append(Spacer(1, 5))

    meta_p3 = [
        [
            Paragraph("<b>Membrete Institucional:</b>", meta_hdr),
            Paragraph("Logotipo Horizontal INGOR integrado al encabezado institucional", meta_val),
            Paragraph("<b>Unidades de Dominio:</b>", meta_hdr),
            Paragraph("Cama física, Esqueje, Tallo, Bandeja 112 alvéolos", meta_val)
        ],
        [
            Paragraph("<b>Certificación Intelectual:</b>", meta_hdr),
            Paragraph("INGOR • Ing. Oscar Robayo (Arquitectura y Software Vendor)", meta_val),
            Paragraph("<b>Régimen de Licencia:</b>", meta_hdr),
            Paragraph("Licenciatario Exclusivo: Jardines de Chía S.A.S. (100% SQLite SSOT)", meta_val)
        ]
    ]
    t_p3 = Table(meta_p3, colWidths=[130, 225, 145, 210])
    t_p3.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#F8FAFC')),
        ('BOX', (0,0), (-1,-1), 0.6, colors.HexColor('#CBD5E1')),
        ('INNERGRID', (0,0), (-1,-1), 0.4, colors.HexColor('#E2E8F0')),
        ('TOPPADDING', (0,0), (-1,-1), 2.5),
        ('BOTTOMPADDING', (0,0), (-1,-1), 2.5),
        ('LEFTPADDING', (0,0), (-1,-1), 6),
        ('RIGHTPADDING', (0,0), (-1,-1), 6),
    ]))
    story.append(t_p3)

    story.append(PageBreak())

    # ==========================================
    # PÁGINA 4: MONITOR DE INTEGRIDAD Y BACKUP SQLITE (M10 TAB 5)
    # ==========================================
    story.append(Paragraph("4. GOBERNANZA S&OP, MONITOR DE INTEGRIDAD Y RESPALDO SQLITE (M10 - PESTAÑA 5)", title_style))
    story.append(Spacer(1, 2))
    story.append(Paragraph(
        "<b>Componentes Validados:</b> Monitor de Integridad Referencial SQLite sobre <code>data/planeacion.db</code> (100% de tablas transaccionales en verde). Nuevo botón oficial de <b>Descargar Backup SQLite (.db)</b> con vaciado de páginas WAL en caliente (<code>PRAGMA wal_checkpoint(TRUNCATE)</code>) para respaldo antes de Comités.",
        desc_style
    ))
    story.append(Spacer(1, 5))

    img_gob5 = Image("docs/auditoria/captura_ingor_04_gobernanza_t5.png", width=710, height=399)
    story.append(img_gob5)
    story.append(Spacer(1, 5))

    meta_p4 = [
        [
            Paragraph("<b>Base de Datos Principal:</b>", meta_hdr),
            Paragraph("data/planeacion.db (Modo WAL, Timeout 10,000ms, Foreign Keys ON)", meta_val),
            Paragraph("<b>Respaldo Binario en RAM:</b>", meta_hdr),
            Paragraph("Botón 'Descargar Backup SQLite (.db)' activo en Toolbar Fiori", meta_val)
        ],
        [
            Paragraph("<b>Índices Compuestos de Rendimiento:</b>", meta_hdr),
            Paragraph("5 índices creados (plan_aprobado, detallado, pedidos, datalake, siembras)", meta_val),
            Paragraph("<b>Aislamiento de Archivos:</b>", meta_hdr),
            Paragraph("Archivos planos legacy aislados en archive/legacy_flatfiles/ (100% SSOT)", meta_val)
        ]
    ]
    t_p4 = Table(meta_p4, colWidths=[140, 215, 140, 215])
    t_p4.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#F8FAFC')),
        ('BOX', (0,0), (-1,-1), 0.6, colors.HexColor('#CBD5E1')),
        ('INNERGRID', (0,0), (-1,-1), 0.4, colors.HexColor('#E2E8F0')),
        ('TOPPADDING', (0,0), (-1,-1), 2.5),
        ('BOTTOMPADDING', (0,0), (-1,-1), 2.5),
        ('LEFTPADDING', (0,0), (-1,-1), 6),
        ('RIGHTPADDING', (0,0), (-1,-1), 6),
    ]))
    story.append(t_p4)

    doc.build(story, canvasmaker=NumberedCanvas)
    print(f"Dossier de 4 páginas generado exitosamente: {pdf_path}")

if __name__ == "__main__":
    generar_dossier_certificacion_ingor()
