# S&OP ENTERPRISE SUITE — ACTA DE CIERRE GLOBAL DE AUDITORÍA Y ESTANDARIZACIÓN

**Fecha de Emisión:** 17 de Noviembre de 2026  
**Entorno Operativo:** Plataforma S&OP Enterprise — Resolución Nativa Full HD (1920x1080)  
**Alcance Técnico:** Cierre Definitivo de los Módulos M01 al M11 con Certificación SAP Fiori Horizon  
**Estado:** **100% AUDITADO, HOMOLOGADO Y APROBADO**

---

## 1. Declaración de Cumplimiento y Cierre Definitivo

Por medio de la presente acta se certifica formalmente la culminación exitosa del proceso de auditoría técnica, radiografía funcional, saneamiento arquitectónico y homologación visual corporativa sobre los **11 módulos del menú lateral** de la plataforma S&OP Enterprise Suite.

Todas las intervenciones fueron ejecutadas bajo el principio rector de **preservación matemática y criptográfica absoluta**, salvaguardando intactos:
1. Las fórmulas de dimensionamiento biológico, curvas de floración y aprovechamiento fitosanitario.
2. Los modelos relacionales en SQLite (`data/planeacion.db`) y esquemas ORM de SQLAlchemy.
3. El estándar de seguridad RBAC y encriptación irreversible Bcrypt (`app/core/auth.py`).
4. Las reglas de gobernanza transaccional de abastecimiento, fast-track MVA, desbotone y corte diario.

---

## 2. Matriz Consolidada de Certificación (Módulos M01 al M11)

| Módulo | Nombre Corporativo | Control S&OP | Brechas Detectadas | Intervenciones Aplicadas | Dictamen Final |
| :---: | :--- | :---: | :--- | :--- | :---: |
| **M01** | **Dashboard Ejecutivo S&OP** | Control 1.1 | KPIs desalineados, scrollbars internas forzadas. | Tarjetas Fiori Horizon satinadas, layout reactivo, cero emojis. | 🟢 **Aprobado** |
| **M02** | **Visor del Plan Aprobado** | Control 1.2 | Tablas comprimidas, toolbar ausente. | Fiori Table Toolbar con exportaciones XLSX/CSV, eliminación de scrollbars forzadas. | 🟢 **Aprobado** |
| **M03** | **Forecast y Curvas de Exportación** | Control 1.3 | Gráficas con doble título, leyendas laterales. | Estandarización Plotly `sop_mineral`, leyenda superior izquierda, paleta mineral. | 🟢 **Aprobado** |
| **M04** | **Ocupación Física de Camas** | Control 1.4 | Badges heterogéneos, riesgo de sobreocupación no destacado. | Alertas semánticas Fiori, barras de capacidad visuales, estándar 1,120 camas. | 🟢 **Aprobado** |
| **M05** | **Enraizamiento y Propagación** | Control 1.5 | Sub-pestañas anidadas, emojis en botones. | Selectores horizontales limpios, migración a `render_fiori_table_html`, cero emojis. | 🟢 **Aprobado** |
| **M06** | **Abastecimiento de Esquejes** | Control 1.6 | Título duplicado en menú, emojis decorativos, leyendas Plotly a la derecha. | Unificación a "Abastecimiento de Esquejes", banner institucional, badges CSS limpios, blindaje 5,200 esq/cama. | 🟢 **Aprobado** |
| **M07** | **Curvas e Índices (Campo)** | Control 1.7 | Sub-pestañas anidadas en labores, botones debajo de tabla INV, KPIs heterogéneos. | Tarjetas Fiori satinadas, Fiori Table Toolbar para INV (.xlsx/.csv), selector horizontal de labores, leyenda superior izquierda. | 🟢 **Aprobado** |
| **M08** | **Comité y Actas S&OP** | Control 1.8 | 344 líneas de UI acopladas en `main_ui.py`, KPIs mudos, selector vertical de temporadas. | Extracción arquitectónica a `app/ui/actas_ui.py`, 3 pestañas principales (Planificación, MVA, Actas y RACI), persistencia en SQLite (`actas_sop`). | 🟢 **Aprobado** |
| **M09** | **Programación y Corte Diario** | Control 1.9 | Tabla de capacidad expuesta verticalmente, tabla de temporadas en scroll forzado. | Capacidad encapsulada en expander técnico, Fiori Table Toolbar con descargas, tabla en `max_height=None`, leyenda superior izquierda. | 🟢 **Aprobado** |
| **M10** | **Parametrización y Gobernanza** | Control 1.10 | Catálogo sin descarga CSV, festivos en dataframe crudo, sincronización con falsas alarmas de archivos faltantes. | Fiori Table Toolbar en Catálogo de Especies, tabla de 36 festivos en `render_fiori_table_html`, sincronización integrada en toolbar con badge "En Base de Datos (SQLite)". | 🟢 **Aprobado** |
| **M11** | **Gestión de Usuarios** | Control 1.11 | 4 tarjetas KPI "mudas" (solo números sin títulos/subtítulos), tabla de directorio con `max_height="380px"`. | Migración a tarjetas Fiori sonoras (`title`, `value`, `subvalue`, `subtext`, `badge`), regla Zero-Scroll (`max_height=None`), Fiori Table Toolbar con descarga CSV. | 🟢 **Aprobado** |

---

## 3. Pilares Técnicos de la Homologación Corporativa

### A. Corrección Global del Sistema Gráfico Plotly (`app/ui/styles.py` y `app/ui/ui_theme.py`)
- **Problema previo:** En múltiples vistas, la función de estilización o la plantilla `sop_mineral` posicionaba las leyendas con `x=1.0, xanchor="right"`, invadiendo la gráfica o fragmentando la lectura visual ejecutiva.
- **Solución implementada:** Se actualizó tanto la plantilla `sop_mineral` (`registrar_template_plotly_sop`) como los decoradores globales `estilizar_figura_plotly` y `estilizar_plotly_sobrio`, forzando de manera estricta y predeterminada:
  ```python
  legend=dict(
      orientation="h",
      yanchor="bottom",
      y=1.12,
      xanchor="left",
      x=0.0,
      title_text=""
  )
  ```
- **Resultado:** Leyendas horizontales ejecutivas, alineadas a la esquina superior izquierda sobre el gráfico, despejando el área de trazado y unificando el lenguaje visual en toda la suite.

### B. Erradicación de Tarjetas KPI "Mudas" (`app/ui/usuarios_ui.py`)
- **Problema previo:** En el Módulo 11, las 4 tarjetas KPI superiores mostraban valores numéricos flotantes (`3`, `3`, `1`, `1 / 1`) sin contexto ni etiquetas debido al uso de claves obsoletas (`label`, `caption`).
- **Solución implementada:** Se estandarizaron las estructuras de datos al contrato nativo de `render_fiori_kpi_cards`:
  * Card 1: `TOTAL DE CUENTAS` — Valor: 3 | Subvalor: usuarios | Badge: Sistema | Subtexto: Usuarios registrados en sistema.
  * Card 2: `CUENTAS ACTIVAS` — Valor: 3 | Subvalor: de 3 | Badge: 100% activas | Subtexto: Con acceso habilitado.
  * Card 3: `ADMINISTRADORES` — Valor: 1 | Subvalor: cuentas | Badge: Seguridad | Subtexto: Privilegio de control total.
  * Card 4: `ROLES OPERATIVOS` — Valor: 1 / 1 | Subvalor: perfiles | Badge: S&OP | Subtexto: Planeadores / Operadores.

### C. Regla Zero-Scroll y Fiori Table Toolbars
- Se eliminaron todas las alturas artificiales (`max_height="380px"`, `max_height="400px"`) en favor de `max_height=None` (`height: auto`), permitiendo que las tablas de 4 a 20 filas abracen de forma natural su contenido sin dobles scrollbars ni cajas aprisionadas.
- Se implementaron cabeceras ejecutivas unificadas mediante el patrón Fiori Table Toolbar:
  ```python
  col_tit, col_btn = st.columns([4, 1], vertical_alignment="bottom")
  ```
  integrando títulos semánticos, subtítulos contextuales y botones directos de descarga en formatos CSV y Excel (.xlsx).

### D. Gobernanza S&OP y Limpieza de Falsas Alarmas
- En el Módulo 10, la tabla de archivos maestros sincroniza automáticamente contra SQLite (`data/planeacion.db`). Si un archivo físico no está presente en la carpeta raíz pero su dataset ya reside de forma íntegra en la base de datos relacional, el sistema lo califica con badge informativo `"En Base de Datos (SQLite)"` en lugar de `"Faltante / No encontrado"`, eliminando el pánico operativo en comités gerenciales.

---

## 4. Evidencia Visual y Expedientes Entregables

Toda la evidencia de la auditoría y cierre se encuentra consolidada en expedientes de alta resolución Full HD (1920x1080) generados automáticamente mediante Playwright y ReportLab:

1. **Control 1.6 (Abastecimiento de Esquejes):**
   - Informe Markdown: [06_Cierre_Pedido_MVA.md](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/06_Cierre_Pedido_MVA.md)
   - Evidencia en PDF: [06_Evidencia_Visual_Pedido_MVA.pdf](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/06_Evidencia_Visual_Pedido_MVA.pdf)
2. **Bloque 1 (Módulos M07, M08 y M09):**
   - Informe Markdown: [07_09_Cierre_Bloque1.md](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/07_09_Cierre_Bloque1.md)
   - Evidencia en PDF: [07_09_Evidencia_Cierre_Bloque1.pdf](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/07_09_Evidencia_Cierre_Bloque1.pdf)
3. **Bloque 2 Final (Módulos M10, M11 y Verificación Plotly):**
   - Informe Markdown: [10_11_Acta_Cierre_Global_SOP.md](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/10_11_Acta_Cierre_Global_SOP.md)
   - Evidencia en PDF: [10_11_Evidencia_Cierre_Final.pdf](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/10_11_Evidencia_Cierre_Final.pdf)

---

## 5. Conclusión y Dictamen de Auditoría

Con la finalización de los 4 requerimientos del Bloque 2, la plataforma **S&OP Enterprise Suite** alcanza un nivel de madurez **Nivel 5 (Institucional / Enterprise)**, cumpliendo a cabalidad con los estándares corporativos de SAP Fiori Horizon, consistencia visual, estabilidad matemática, seguridad transaccional e idempotencia operativa.
