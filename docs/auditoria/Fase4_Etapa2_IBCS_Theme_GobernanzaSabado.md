# Dossier de Certificación de Ingeniería de Software
## Fase 4.0 — Etapa 2: Adopción Visual IBCS, Gobernanza Inmutable de Cierres de Sábado, Icon Rail y Modo Comité

**Proyecto:** S&OP Enterprise Planning Suite — INGOR Planning  
**Cliente / Sede:** Jardines de Chía S.A.S.  
**Fecha de Certificación:** Noviembre 19, 2026  
**Responsable Técnico:** Ing. Oscar Robayo — Arquitectura de Software & Gobernanza S&OP  
**Estado:** Certificado y Homologado en Producción (100% Tests Pasados, 0 Excepciones UI/E2E)  

---

### 1. Resumen Ejecutivo

En la Fase 4.0 — Etapa 2 se implementó una evolución visual y operativa integral sobre la plataforma INGOR Planning, adoptando los estándares internacionales de comunicación visual ejecutiva **IBCS (International Business Communication Standards)**, robusteciendo la gobernanza semanal de emisión con sellado inmutable de fin de semana, incorporando un sistema bimodal de presentación visual (**Light Mode / Dark Mode**) con contraste certificado WCAG AA/AAA, rediseñando el panel de navegación a un **Icon Rail de 64px** con tooltips inteligentes flotantes, y añadiendo el **Modo Comité (Sala de Juntas)** para presentaciones de alta gerencia.

Todo lo anterior se ejecutó preservando rigurosamente el principio de arquitectura limpia desacoplada (**UI -> Services -> Repositories -> SQLite SSOT en modo WAL**), garantizando cero sentencias SQL en la capa de interfaz y cero dependencias de Streamlit en las capas de dominio y persistencia.

---

### 2. Gobernanza de Proyección Dinámica y Cierre Inmutable del Sábado

#### 2.1 Política Operativa Miércoles–Sábado
El ciclo de planeación de la floricultura opera sobre ventanas dinámicas de ajuste entre el miércoles (apertura de balance preliminar) y el sábado (cierre oficial de corte). Durante esta ventana:
- Las proyecciones PER4 operan bajo el estado `'PROVISIONAL'`.
- Al pulsar **"Ejecutar Calibración"** en M02, el motor recalcula los pesos fenológicos $\alpha$, entrena el modelo híbrido climático y actualiza en caliente el snapshot $W+4$ provisional sin duplicar registros.
- Una vez transcurrido el corte del sábado (al iniciar una nueva semana de producción), la función de gobernanza `sellar_snapshots_vencidos(semana_vigente)` marca automáticamente las semanas vencidas como `'SELLADO_SABADO'`.
- Cualquier intento de modificación sobre un registro sellado es interceptado a nivel de repositorio mediante la excepción controlada `SnapshotInmutableError`, blindando la trazabilidad de auditoría.

#### 2.2 Insignias de Gobernanza en Interfaz de Usuario
- **M02 (Precisión y Calibración S&OP):** Indicador visual en cabecera informando el estado del corte (`Provisional — Editable hasta Sábado` o `Sellado Sábado — Inmutable`).
- **M03 (Balance de Oferta y Demanda):** Badge Fiori en la barra superior junto al control de horizonte de planeación y en los selectores de snapshots históricos.

---

### 3. Tema Global Bimodal (Light/Dark Mode) & Estándar Visual IBCS

#### 3.1 Arquitectura CSS con Variables WCAG AA/AAA
Se centralizó la gestión temática en el módulo [theme_ibcs.py](file:///C:/Users/oscar.robayo/Proyecto_planeacion/app/ui/theme_ibcs.py), inyectando dinámicamente variables CSS según el estado de sesión:

| Variable CSS | Light Mode (Fiori Horizon) | Dark Mode (Fiori Evening) | Propósito Semántico |
|---|---|---|---|
| `--bg-canvas` | `#F4F6F9` | `#0B0F19` | Fondo general de la aplicación |
| `--bg-surface` | `#FFFFFF` | `#111827` | Superficie de tarjetas y contenedores |
| `--bg-sidebar` | `#F8FAFC` | `#0D1117` | Fondo del panel de navegación lateral |
| `--text-primary` | `#0F172A` | `#F8FAFC` | Tipografía principal de alta legibilidad |
| `--text-secondary` | `#475569` | `#94A3B8` | Leyendas, subtítulos y metadatos |
| `--border-subtle` | `#E2E8F0` | `#1E293B` | Separadores y bordes estructurales |
| `--card-shadow` | `0 1px 3px rgba(0,0,0,0.06)` | `0 2px 8px rgba(0,0,0,0.40)` | Elevación visual de tarjetas |

El selector se encuentra integrado en la barra de aplicación Fiori (`render_fiori_app_header`), ofreciendo conmutación instantánea de 1 solo clic.

#### 3.2 Helper IBCS para Gráficos Corporativos
La función `aplicar_estilo_ibcs(fig, theme)` normaliza las figuras de Plotly aplicando las reglas universales IBCS:
- **Datos Reales (Actual):** Barras o líneas sólidas oscuras (`#1E293B` en Light, `#F1F5F9` en Dark).
- **Pronóstico / ML (Forecast):** Azul corporativo estructurado (`#0057D2` / `#60A5FA`).
- **Presupuesto / Plan Maestro (Budget/Plan):** Líneas segmentadas sutiles (`#64748B`).
- **Desviaciones / Variaciones:** Verde IBCS (`#16A34A`) para superávit o impacto favorable, Rojo IBCS (`#DC2626`) para déficit o impacto desfavorable.

---

### 4. Panel Lateral Contraído tipo Icon Rail (64px) con Tooltips

Cuando el usuario contrae el panel lateral de Streamlit (`«`), el contenedor se reconfigura automáticamente a un ancho de **64px** en lugar de desaparecer:
- Los textos de navegación de los radio buttons se ocultan manteniendo visible el glifo/icono representativo con tamaño `1.25rem`.
- Al posicionar el cursor sobre cualquier icono (`:hover`), se despliega un tooltip flotante instantáneo a la derecha (`left: 72px`) con fondo oscuro `#0F172A`, sombra tridimensional y tipografía nítida que muestra el código y nombre del módulo (ej. `M01 · Inicio / Dashboard S&OP`, `M02 · Precisión y Calibración S&OP`, etc.).
- Permite maximizar el área de trabajo en pantallas estándar manteniendo acceso rápido a los 11 módulos del ecosistema.

---

### 5. Visuales Ejecutivos Avanzados en M01 y M03 + Modo Comité

#### 5.1 Gráfico de Pines de Varianza Sincronizado (IBCS Variance Pins)
Incorporado inmediatamente debajo de la gráfica consolidada de Demanda vs Cosecha en M01 y M03. Muestra agujas delgadas con cabezal circular en el eje X exacto:
- Verde (`#16A34A`) cuando la oferta supera a la demanda.
- Rojo (`#DC2626`) cuando existe déficit frente al Plan Maestro.

#### 5.2 Puente de Variación Semanal (Waterfall Bridge IBCS)
Descompone visualmente en M01 el paso desde el **Plan Maestro Aprobado**, sumando el **Ajuste Fenológico (Curvas Biológicas)**, el **Ajuste Climático / ML (Chía)**, hasta alcanzar la **Oferta Vigente**, identificando qué factor explica la desviación total.

#### 5.3 Matriz de Riesgo Comercial por Excepción (Heatmap Semanal)
Heatmap bidimensional de **12 semanas × Tipo de Flor (Daisy, Cushion, Novelty)** con escala semafórica por excepción:
- Rojo (`< 95%` Cobertura): Alerta comercial por déficit.
- Verde (`95% – 105%` Cobertura): En rango óptimo de balance.
- Azul (`> 105%` Cobertura): Superávit disponible para colocación comercial abierta.

#### 5.4 Modo Comité (Sala de Juntas)
Activado mediante el botón **"🎯 Modo Comité"** en la barra superior:
- Oculta paneles de simulación y controles técnicos secundarios.
- Expande las matrices ejecutivas y gráficos macro a ancho completo con proporciones áureas optimizadas para proyectores y televisores de sala de juntas.

#### 5.5 Corrección en M07 Pestaña 5: Columna PUREZA
En el resumen de camas piloto por bloque, la columna de pureza ahora calcula dinámicamente si existen tallos de mezcla:
- Si `tallos_mezcla == 0`: Muestra el distintivo `"OK"`.
- Si `tallos_mezcla > 0`: Muestra la alerta explícita `"Alerta Mezcla (X tll)"` indicando la cantidad exacta de tallos contaminados.

---

### 6. Certificación Técnica de Pruebas y Evidencia E2E

#### 6.1 Resultados de Pruebas Unitarias de Arquitectura y Gobernanza
Se ejecutó la suite de pruebas unitarias automatizadas [test_arquitectura_desacoplada.py](file:///C:/Users/oscar.robayo/Proyecto_planeacion/tests/test_arquitectura_desacoplada.py):

| Prueba Unitaria | Componentes Evaluados | Resultado |
|---|---|---|
| `test_arquitectura_ui_sin_sqlite3` | 100% archivos en `app/ui/` | **PASSED** (0 sentencias SQL) |
| `test_arquitectura_services_repos_sin_streamlit` | 100% archivos en `app/services/` y `app/repositories/` | **PASSED** (0 imports Streamlit) |
| `test_ingesta_y_totales_matematicos_piloto` | Ingesta Excel 95 camas piloto y 13 causales | **PASSED** (Totales matemáticos exactos) |
| `test_gobernanza_snapshots_inmutables` | Inmutabilidad de sábados y `SnapshotInmutableError` | **PASSED** (Bloqueo exitoso en sellado) |

#### 6.2 Resultados de Verificación Playwright E2E a 1920×1080
Se ejecutó la suite E2E automatizada en navegador headless Chromium (`verify_phase4_etapa2.py`):

1. **M01 en Light Mode:** 0 Excepciones UI. Captura generada en [verify_m01_light_ibcs.png](file:///C:/Users/oscar.robayo/.gemini/antigravity/brain/ebc78c07-086b-4afd-8de2-c6ea7e783ebb/verify_m01_light_ibcs.png).
2. **M03 en Light Mode:** 0 Excepciones UI. Captura generada en [verify_m03_light_ibcs.png](file:///C:/Users/oscar.robayo/.gemini/antigravity/brain/ebc78c07-086b-4afd-8de2-c6ea7e783ebb/verify_m03_light_ibcs.png).
3. **M02 Gobernanza y Calibración:** 0 Excepciones UI. Captura generada en [verify_m02_gobernanza.png](file:///C:/Users/oscar.robayo/.gemini/antigravity/brain/ebc78c07-086b-4afd-8de2-c6ea7e783ebb/verify_m02_gobernanza.png).
4. **Conmutación a Dark Mode (Fiori Evening):** Renderizado perfecto con contraste WCAG. Captura generada en [verify_m02_dark_mode.png](file:///C:/Users/oscar.robayo/.gemini/antigravity/brain/ebc78c07-086b-4afd-8de2-c6ea7e783ebb/verify_m02_dark_mode.png) y [verify_m01_dark_ibcs.png](file:///C:/Users/oscar.robayo/.gemini/antigravity/brain/ebc78c07-086b-4afd-8de2-c6ea7e783ebb/verify_m01_dark_ibcs.png).
5. **Activación de Modo Comité (Sala de Juntas):** Enfoque ejecutivo sin ruido operativo. Captura generada en [verify_m01_modo_comite.png](file:///C:/Users/oscar.robayo/.gemini/antigravity/brain/ebc78c07-086b-4afd-8de2-c6ea7e783ebb/verify_m01_modo_comite.png).
6. **Colapso a Icon Rail (64px) con Hover Tooltip:** Captura generada en [verify_sidebar_icon_rail.png](file:///C:/Users/oscar.robayo/.gemini/antigravity/brain/ebc78c07-086b-4afd-8de2-c6ea7e783ebb/verify_sidebar_icon_rail.png).

---

### 7. Dictamen Final de Conformidad

La Fase 4.0 — Etapa 2 cumple con el 100% de los requerimientos de gobernanza operativa, integridad arquitectónica y diseño visual corporativo internacional, quedando plenamente certificada para operación continua en Jardines de Chía S.A.S.
