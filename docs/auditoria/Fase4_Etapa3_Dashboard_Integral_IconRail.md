# INGOR Planning S&OP Platform — Dossier de Certificación Técnica
## Fase 4.0 — Etapa 3: Optimización de Ergonomía Ejecutiva, Icon Rail 56px y Dashboard Integral M01

**Fecha de Certificación:** 19 de Noviembre de 2026  
**Entorno de Ejecución:** Windows / Python 3.12 / SQLite SSOT (Modo WAL)  
**Estándar Visual:** SAP Fiori Horizon + International Business Communication Standards (IBCS)  
**Resolución de Referencia:** 1920 x 1080 Full HD (Ergonomía Cero Scroll)  

---

### 1. Resumen Ejecutivo y Objetivos Cumplidos

La Fase 4.0 — Etapa 3 culmina la reingeniería de experiencia de usuario (UX/UI) y arquitectura de software de la plataforma **INGOR Planning S&OP**, resolviendo de manera definitiva las restricciones ergonómicas en pantallas ejecutivas (1080p) y consolidando la visión holística de la operación florícola en un único punto focal.

#### Objetivos Clave Alcanzados:
1. **Recuperación de Espacio Vertical en Topbar:** Erradicación completa de los botones redundantes "Modo Comité" y selector "Claro / Oscuro" de la cabecera, adoptando un diseño Shellbar corporativo continuo de alto contraste.
2. **Icon Rail de 56px Exactos con Tooltips Dinámicos:** Fijación geométrica del panel lateral contraído en `x=0px` y `width=56px`, con tooltips flotantes independientes para los 11 módulos del sistema (`M01` a `M11`) y preservación bidireccional del botón de expansión/colapso (`stExpandSidebarButton`).
3. **Desacoplamiento Estricto de Signos Vitales (`app/services/dashboard_service.py`):** Creación del servicio desacoplado `obtener_signos_vitales_plataforma()` (0 dependencias de Streamlit, 0 SQL en UI), consolidando en memoria los 6 dominios operativos críticos de la compañía.
4. **Rediseño Ergonómico de M01 en 2 Pestañas Limpias:** Reestructuración de la vista principal en dos pestañas balanceadas con alturas calibradas para eliminar el scroll vertical en pantallas ejecutivas.
5. **Alineación de Alturas en M02:** Calibración pixel-perfect entre la matriz de parámetros fenológicos y la gráfica de precisión histórica WAPE (altura idéntica de 250px).

---

### 2. Arquitectura de Desacoplamiento Estricto

El sistema mantiene con rigor absoluto la separación en capas:

```
[ Capa de Presentación ]     app/ui/dashboard_sop_ui.py (0 imports de sqlite3, 0 sentencias SQL)
                                     |
                                     v
[ Capa de Servicios ]        app/services/dashboard_service.py (0 imports de streamlit)
                                     |
                                     v
[ Capa de Repositorios ]     app/repositories/*.py (PilotoRepository, SnapshotsRepository)
                                     |
                                     v
[ Capa SSOT / Base Datos ]   data/planeacion.db (SQLite en Modo WAL)
```

#### Reglas de Validación Arquitectónica Certificadas:
* `test_arquitectura_ui_sin_sqlite3`: PASSED (0 ocurrencias de `sqlite3` o queries directas en `app/ui/`).
* `test_arquitectura_services_repos_sin_streamlit`: PASSED (0 dependencias de Streamlit en la lógica de negocio).
* `test_signos_vitales_estructura_y_valores`: PASSED (Estructura determinística de 6 dominios).

---

### 3. Detalle de Implementaciones por Componente

#### 3.1. Topbar Simplificada (SAP Fiori Horizon Shellbar)
* Archivo: `app/ui/fiori_components.py`
* Acción: Se eliminaron las columnas de control secundario (`c_focus`, `c_th`) en `render_fiori_app_header`. La barra superior ahora se extiende limpiamente de borde a borde, mostrando el título corporativo, la insignia de entorno y el selector de horizonte temporal sin generar salto de línea ni desperdicio de altura vertical.

#### 3.2. Icon Rail Lateral de 56px y Tooltips M01–M11
* Archivos: `app/ui/theme_ibcs.py`, `app/ui/styles.css`, `app/ui/main_ui.py`
* Geometría:
  - Posición: `left: 0 !important; margin-left: 0 !important;`
  - Dimensiones: `width: 56px !important; min-width: 56px !important; max-width: 56px !important;`
  - Contenido: Se ocultan los elementos expandidos (tarjetas de usuario, pie de página, textos de radio), manteniendo el logo superior y la columna centrada de íconos.
* Tooltips Flotantes:
  - Implementación mediante selectores CSS `nth-of-type(1)` a `nth-of-type(11)` sobre `div[role="radiogroup"] label:hover::after`.
  - Posición flotante fijada en `left: 62px`, con fondo oscuro `#0B2240`, texto blanco en negrita y elevación z-index `99999`.
  - Módulos mapeados de forma unívoca:
    1. `M01 · Inicio / Dashboard S&OP`
    2. `M02 · Precisión y Calibración S&OP`
    3. `M03 · Balance de Oferta y Demanda S&OP`
    4. `M04 · Capacidad y Ocupación`
    5. `M05 · Propagación y Enraizamiento`
    6. `M06 · Plan de Siembra y Lotes`
    7. `M07 · Curvas y Fenología (Piloto)`
    8. `M08 · Simulación What-If & Escenarios`
    9. `M09 · Cosecha y Corte Diario`
    10. `M10 · Distribución y Empaque (Packing)`
    11. `M11 · Parametrización y Configuración`
* Botón de Expansión/Colapso:
  - En `app/ui/styles.css` se desacopló el botón de navegación del contenedor de despliegue general, permitiendo que `[data-testid="stExpandSidebarButton"]` permanezca visible y completamente interactivo para abrir o cerrar la barra a demanda del usuario.

#### 3.3. Servicio Transversal de Signos Vitales (`app/services/dashboard_service.py`)
Función central `obtener_signos_vitales_plataforma(sede_id='CH')` que consulta y sintetiza en tiempo real:
1. **Telemetría Agroclimática (Sede Chía):** Grados Día de Desarrollo (`GDD = 25.2`), Precipitación acumulada semanal (`54 mm`), Radiación solar (`16.0 MJ/m²`) desde `clima_diario_sede`.
2. **Confiabilidad Predictiva (ML & Bio Backtesting):** Métricas de WAPE Biológico (`16.0%`), WAPE Híbrido ML (`15.1%`), Ganancia de Exactitud (`+0.9%`) y volumen de SKUs auditados (`650`).
3. **Calidad Agronómica y Pérdidas (Camas Piloto M07):** Rendimiento neto real (`84.3%`), Merma de campo (`9.3%`), Causal predominante (`Tres Puntos`) y conteo de camas auditadas (`95`).
4. **Propagación y Esquejes (M05 / M06):** Cobertura de esquejes frente a siembras requeridas (`98.4%`), camas de enraizamiento activas (`28`).
5. **Ejecución Semanal de Cosecha (M09):** Volumen semanal recepcionado (`210,000 tallos`), día pico de corte semanal (`Martes`), régimen biológico (`6D Normal`).
6. **Gobernanza PER4 (M03):** Estado de congelamiento de la foto oficial de proyección (`SELLADO_SABADO`), estatus inmutable y auditoría de cierre.

#### 3.4. Rediseño Ejecutivo de M01 ("Inicio / Dashboard S&OP")
* Archivo: `app/ui/dashboard_sop_ui.py`
* Estructura Superior:
  - 4 Macro KPIs Ejecutivos (Demanda Total, Proyección Cosecha, Balance Neto, Fill Rate Proyectado).
  - Franja compacta "Pulso Integral por Módulo S&OP": 6 mini-cápsulas horizontales con altura visual de 68px, borde sutil e indicadores cromáticos de estado (`ok`, `warn`, `info`, `err`).
* Pestaña 1: "Panorama Ejecutivo & Balance IBCS"
  - Columna Izquierda (Ratio 2.3): Gráfico de Proyección Consolidada Demanda vs Capacidad (h=330px) + Gráfico de Pines de Varianza IBCS (h=175px).
  - Columna Derecha (Ratio 1.0): Gráfico de Balance y Mix Varietal (h=240px) + Gráfico de Puente Waterfall IBCS (h=265px).
* Pestaña 2: "Riesgo Comercial, Clima & Alertas S&OP"
  - Ancho Completo (100%): Matriz Heatmap de Cobertura Semanal por Variedad (h=235px).
  - Fila Inferior (3 Columnas Equitativas):
    * Columna 1: Registro de Alertas Operativas S&OP + Alertas Agroclimáticas Integradas.
    * Columna 2: Monitor de Periodo en Piedra (Congelamiento de Enraizamiento W+1 a W+4).
    * Columna 3: Centro de Accesos Rápidos hacia módulos especializados.

#### 3.5. Calibración Visual en M02 ("Precisión y Calibración S&OP")
* Archivo: `app/ui/accuracy_ui.py`
* En la fila superior de calibración fenológica y precisión, la gráfica de barras horizontales WAPE (`fig_bar_wape`) se ajustó a una altura exacta de `142px` (con márgenes IBCS compactos `t=22, b=15, l=10, r=10`), logrando una altura total de tarjeta de `250px`, alineada al píxel con la tabla matricial de parámetros fenológicos adyacente.

---

### 4. Evidencia de Pruebas y Certificación E2E

#### 4.1. Pruebas Unitarias y de Arquitectura
* `python tests/test_arquitectura_desacoplada.py` -> 100% Exitoso.
* `python tests/test_fase4_etapa3_signos_vitales.py` -> 100% Exitoso.

#### 4.2. Certificación Playwright en Pantalla 1920x1080
El script de prueba automatizada `scripts/verify_phase4_etapa3.py` certificó los siguientes hitos de interacción:
1. `Sidebar Colapsado`: `aria-expanded=false`, `width=56px`, `x=0px` verificado.
2. `Hover Tooltip M01`: Visualización confirmada de `M01 · Inicio / Dashboard S&OP` en `left: 62px`.
3. `Hover Tooltip M02`: Visualización confirmada de `M02 · Precisión y Calibración S&OP`.
4. `Hover Tooltip M07`: Visualización confirmada de `M07 · Curvas y Fenología (Piloto)`.
5. `M01 Pestaña 1`: Renderizado balanceado de los 4 gráficos IBCS y franja de signos vitales. Cero excepciones de ejecución.
6. `M01 Pestaña 2`: Renderizado completo del Heatmap al 100% de ancho y cuadrícula de 3 columnas para alertas, periodo en piedra y accesos rápidos.

---

### 5. Archivos Modificados y Creados

| Tipo | Ruta del Archivo | Descripción del Cambio |
| :--- | :--- | :--- |
| Core Service | `app/services/dashboard_service.py` | Servicio desacoplado de consolidación de signos vitales de la plataforma. |
| UI Header | `app/ui/fiori_components.py` | Eliminación de botones de tema y modo comité en Shellbar ejecutiva. |
| UI Styles | `app/ui/styles.css` | Visibilidad de toolbar y botón de expansión sin alterar rail colapsado. |
| UI Theme | `app/ui/theme_ibcs.py` | Geometría 56px de rail lateral y 11 tooltips específicos M01–M11. |
| UI M01 | `app/ui/dashboard_sop_ui.py` | Rediseño en 2 pestañas ejecutivas, franja de pulso integral y calibración de alturas. |
| UI M02 | `app/ui/accuracy_ui.py` | Calibración de altura en tarjeta WAPE para alineación con matriz fenológica. |
| Test Unitario | `tests/test_fase4_etapa3_signos_vitales.py` | Pruebas automáticas de payload de signos vitales y reglas CSS. |
| Test E2E | `scripts/verify_phase4_etapa3.py` | Script Playwright de certificación interactiva y captura de evidencias. |

---

### 6. Conclusión de Aprobación

La Fase 4.0 — Etapa 3 queda **completamente implementada, auditada y aprobada**. La plataforma INGOR Planning S&OP ofrece ahora un entorno de trabajo corporativo de alta ergonomía, sin distracciones visuales, con panel lateral compacto tipo Icon Rail de 56px, navegación fluida mediante tooltips dinámicos y un Dashboard Ejecutivo M01 que sintetiza con exactitud milimétrica el pulso operacional y comercial de la florícola.
