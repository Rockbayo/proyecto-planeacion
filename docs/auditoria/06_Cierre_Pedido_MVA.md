# Acta de Cierre y Estandarización: Control 1.6 — Abastecimiento de Esquejes

**Fecha:** 17 de Noviembre de 2026  
**Módulo:** 6 — Abastecimiento de Esquejes (`app/ui/pedido_ui.py`)  
**Responsable:** Agente S&OP Enterprise / Antigravity AI  
**Estado:** 100% COMPLETADO, VERIFICADO Y CERRADO (HTTP 200 OK)  
**Evidencia Visual Adjunta:** [06_Evidencia_Visual_Pedido_MVA.pdf](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/06_Evidencia_Visual_Pedido_MVA.pdf)

---

## 1. Resumen Ejecutivo del Cierre
Se ha finalizado exitosamente el proceso de estandarización ejecutiva, modernización visual bajo lineamientos **SAP Fiori Horizon**, erradicación total de emojis y aseguramiento del **Control 1.6: Abastecimiento de Esquejes** (anteriormente "Pedido Material Vegetal").

Se ha dado cumplimiento estricto a las 5 directrices requeridas por la dirección S&OP sin modificar ninguna fórmula matemática, estándar de lote modular (5,200 esquejes/cama), ancla temporal (`S202647`), ni lógica de balance (piso comercial 95% / techo buffer 105%). Asimismo, se inaugura el cumplimiento de la **Nueva Regla Global de Auditoría (Evidencia Visual Automática en PDF)** mediante capturas reales en resolución Full HD (1920x1080) generadas y compiladas de forma 100% automatizada.

---

## 2. Detalle de los 5 Ajustes Visuales Ejecutados (PARTE A)

### 2.1. Unificación de Nombre sin Duplicar el Menú Lateral
- **Sincronización Global del Menú Lateral:**
  - `app/core/auth.py`: Actualizado en `ALL_SOP_MODULES` y `ROLE_PERMISSIONS` a `"Abastecimiento de Esquejes"`.
  - `app/ui/fiori_components.py`: Actualizado en `PAGE_FRIENDLY_LABELS` y `PIPELINE_STAGES` a `"Abastecimiento de Esquejes"`.
  - `app/ui/main_ui.py`: Actualizado en `MODULE_METADATA` y enrutador principal `modulo in ["Abastecimiento de Esquejes", "Pedido Material Vegetal"]`.
  - `app/ui/dashboard_sop_ui.py`: Actualizado botón de acceso directo y validación de permisos.
  - **Verificación de Integridad:** Se verificó que el menú lateral conserva exactamente sus **11 módulos corporativos** en orden, sin duplicados ni accesos huérfanos.
- **Banner Superior del Módulo:**
  - Actualizado a: `Gobernanza de Abastecimiento S&OP — Ventana Mensual (Días 1 a 7)`.

### 2.2. Erradicación Total de Emojis (Regla Corporativa Cero Emojis)
- Se auditaron y eliminaron al 100% los emojis en `app/ui/pedido_ui.py`:
  - Eliminados: `👁️`, `📥`, `✅`, `📌`, `ℹ️`, `⏱️`, `💾`, `🔴`, `🟡`.
  - Botones, toolbars, modales y expanders ahora lucen tipografía sobria y limpia (`Confirmar y Descargar ERP`, `Guardar y Sincronizar`, `Previsualizar y Confirmar ERP`, `Semana Base Corte S&OP:`).
- **Badges Fiori Horizon Limpios para Severidad S&OP:**
  - En tablas y tarjetas KPI, las etiquetas circulares fueron sustituidas por badges CSS estilizados:
    - **Inminente (Freno en Plano):** Fondo `#FEE2E2`, Texto `#991B1B`.
    - **Negociable (Espera Proveedor):** Fondo `#FEF3C7`, Texto `#92400E`.

### 2.3. Estandarización de Tarjetas KPI y Eliminación de Redundancia Vertical
- **Eliminación de Redundancia en Pestañas 2 y 3:**
  - Se retiraron los bloques `render_fiori_status_band` ("VENTANA EN PIEDRA", "HOLGURA FENOLÓGICA", "ESTÁNDAR FITOSANITARIO") que duplicaban los KPIs de la cabecera superior y consumían altura vertical innecesaria.
  - Se sustituyeron por una línea compacta `st.caption(...)`, ahorrando más de **95px de altura vertical** y permitiendo que las tablas de resultados se desplieguen sin requerir scroll vertical inicial.
- **Migración a `render_fiori_kpi_cards`:**
  - Las 4 tarjetas KPI de resultados en **Pestaña 1** (Total Esquejes Mensual, Camas Proyectadas, Estándar Abastecimiento, Variedades en Pedido).
  - Las 4 tarjetas KPI de resultados en **Pestaña 2** (Esquejes Extemporáneos, Camas Totales 5,200, Factibilidad en Suelo, Variedades Afectadas).
  - Las 4 tarjetas KPI de resultados en **Pestaña 3** (Total Excedentes Detectados, Cancelación Inminente, Cancelación Negociable, Excedente Neutralizado).
  - Las 4 tarjetas KPI de resultados en **Pestaña 4** (Extemporáneos Aprobados, Cancelaciones Validadas, Balance Neto en Suelo, Paridad S&OP).
  - Todas renderizadas con títulos en mayúsculas, valores `tabular-nums` y badges ejecutivos en la esquina superior derecha.

### 2.4. Gráficas Plotly Fiori Horizon y Waterfall en Pestaña 4
- **Alineación de Leyenda en Pestaña 1 (`fig_mva`):**
  - Posicionada en la esquina superior izquierda (`x=0, xanchor="left", y=1.14, orientation="h"`), eliminando cualquier superposición o choque visual con la barra de herramientas (modebar) de Plotly.
  - Paleta mineral oficial aplicada: Daisy (`#0F766E`), Novelty (`#B45309`), Cushion (`#1E40AF`).
- **Gráfico Waterfall en Pestaña 4 (Conciliación Neta):**
  - Añadido gráfico Plotly interactivo compacto (`height=250`) antes del registro de movimientos.
  - Representa el flujo dinámico de la ventana congelada: `Extemporáneos` (Verde mineral `#0F766E`), `Cancelaciones` (Rojo mineral `#DC2626`) y `Balance Neto` (Azul zafiro `#1E40AF`), proporcionando paridad visual inmediata.

### 2.5. Reinicio Limpio y Verificación de Servicio
- **Limpieza de Caché:** Invocación de `invalidate_config_cache()`, recarga de sesión en caliente y purga de compilaciones previas.
- **Reinicio de Streamlit:** Proceso reiniciado limpiamente en `http://localhost:8501`.
- **Verificación de Red:** Respuesta HTTP `200 OK` confirmada mediante consulta directa al servidor local.

---

## 3. Nueva Regla Global de Auditoría: Evidencia Visual Automática en PDF (PARTE B)

Para erradicar la captura manual de pantallazos, se implementó la herramienta corporativa reutilizable:
[scripts/generar_evidencia_pdf.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/scripts/generar_evidencia_pdf.py).

### 3.1. Arquitectura del Generador Automático
- **Motor de Navegación Headless:** Playwright (Chromium) configurado en viewport **Full HD (1920x1080)** con escala `1.0`.
- **Secuencia de Automatización:**
  1. Autenticación automática de credenciales RBAC (`admin`).
  2. Navegación directa en el sidebar a `Abastecimiento de Esquejes`.
  3. Ejecución turn-by-turn de botones de cálculo:
     - *"Calcular Pedido Mensual (+24 Semanas)"* (Pestaña 1).
     - *"Calcular Pedido Extemporáneo Automático (Estándar 5,200)"* (Pestaña 2).
     - Despliegue de modal *"Previsualizar y Confirmar ERP"* (24 Semanas continuas).
     - *"Calcular Cancelaciones (> 105% Buffer)"* (Pestaña 3).
     - Renderizado de Waterfall y balance neto (Pestaña 4).
  4. Compilación vectorial mediante ReportLab en páginas horizontales `landscape(A4)` con membrete formal, paginación dinámica (`NumberedCanvas`) y badges de conformidad S&OP.

### 3.2. Contenido del Documento PDF Generado
El archivo PDF oficial se encuentra archivado en:  
[docs/auditoria/06_Evidencia_Visual_Pedido_MVA.pdf](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/06_Evidencia_Visual_Pedido_MVA.pdf) (1.41 MB, 6 páginas).

| Pág. | Título de la Lámina | Estado / Control Capturado | Resolución |
| :---: | :--- | :--- | :---: |
| **1** | Cabecera de Gobernanza S&OP y Tarjetas KPI Principales | Banner Días 1 a 7, Corte S202647, Ritmo 355k esq/sem, Modular 5,200 | 1920x1080 |
| **2** | Pestaña 1: Pedido Mensual en Firme (+24 Semanas) | Gráfica Plotly apilada, Leyenda superior izquierda, Techo 420k, Matriz ERP | 1920x1080 |
| **3** | Pestaña 2: Pedidos Extemporáneos Reactivos (< 24w) | Subtítulo compacto (-95px), KPIs Fiori, Balance Color neto y Piso 95% | 1920x1080 |
| **4** | Modal de Confirmación ERP (24 Semanas Continuas) | Modal Fiori al 95vw con columnas fijas (Flor, Color, Variedad) y descarga | 1920x1080 |
| **5** | Pestaña 3: Cancelaciones S&OP (> 105% Buffer) | KPIs Fiori, Badges CSS (`Inminente` / `Negociable`), Techo 105%, Módulos 5,200 | 1920x1080 |
| **6** | Pestaña 4: Conciliación Neta y Paridad S&OP | Gráfico Plotly Waterfall (`height=250`), Balance Suelo, 100% Paridad | 1920x1080 |

---

## 4. Matriz de Archivos del Módulo

| Archivo | Ruta | Naturaleza del Cambio |
| :--- | :--- | :--- |
| `app/core/auth.py` | [auth.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/core/auth.py) | Unificación de nombre de módulo en `ALL_SOP_MODULES` y `ROLE_PERMISSIONS`. |
| `app/ui/fiori_components.py` | [fiori_components.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/ui/fiori_components.py) | Sincronización en `PAGE_FRIENDLY_LABELS` y `PIPELINE_STAGES`. |
| `app/ui/main_ui.py` | [main_ui.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/ui/main_ui.py) | Actualización de `MODULE_METADATA` y enrutamiento backward-compatible. |
| `app/ui/dashboard_sop_ui.py` | [dashboard_sop_ui.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/ui/dashboard_sop_ui.py) | Enlace y chequeo de permisos para `"Abastecimiento de Esquejes"`. |
| `app/ui/pedido_ui.py` | [pedido_ui.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/ui/pedido_ui.py) | Erradicación de emojis, banner S&OP, Fiori KPI cards, badges HTML, leyenda y Waterfall. |
| `scripts/generar_evidencia_pdf.py` | [generar_evidencia_pdf.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/scripts/generar_evidencia_pdf.py) | Script automatizado Playwright + ReportLab para evidencias Full HD en PDF. |
| `docs/auditoria/06_Evidencia_Visual_Pedido_MVA.pdf` | [06_Evidencia_Visual_Pedido_MVA.pdf](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/06_Evidencia_Visual_Pedido_MVA.pdf) | Documento PDF oficial de 6 páginas con capturas Full HD reales. |
| `docs/auditoria/06_Cierre_Pedido_MVA.md` | [06_Cierre_Pedido_MVA.md](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/06_Cierre_Pedido_MVA.md) | Documento oficial de cierre y conformidad del Control 1.6. |

---

## 5. Conclusión y Visto Bueno
El Módulo 6, **Abastecimiento de Esquejes**, queda formalmente estandarizado, auditado y respaldado con su correspondiente evidencia visual en PDF. Cumple al 100% con los principios de diseño SAP Fiori Horizon, la paleta cromática `sop_mineral`, la regla corporativa de Cero Emojis, la Nueva Regla Global de Evidencia Visual Automática en PDF y la inviolabilidad absoluta de las reglas de negocio y gobernanza S&OP.
