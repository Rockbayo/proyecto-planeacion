# Radiografía Funcional: Módulo 5 — Plan de Enraizamiento
## Diagnóstico Técnico, Lógica Operativa y Auditoría de Interfaz (100% Solo Lectura)

**Fecha:** 13 de Noviembre de 2026  
**Auditor:** Antigravity (Google DeepMind Team)  
**Módulo Auditado:** Módulo 5 — "Plan de Enraizamiento"  
**Archivos Inspeccionados:**
- [app/ui/enraizamiento_ui.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/ui/enraizamiento_ui.py) (~1,337 líneas)
- [app/services/enraizamiento_service.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/services/enraizamiento_service.py) (~3,502 líneas)
- [app/services/siembra_service.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/services/siembra_service.py) (~480 líneas)
- [app/core/config_provider.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/core/config_provider.py)

---

## 1. Propósito de Negocio y Evaluación de Nombre Ejecutivo

### 1.1 ¿Qué problema operativo del S&OP resuelve este módulo?
En la industria florícola de exportación, el proceso de propagación vegetal es el cuello de botella inicial y más sensible de la cadena de suministro. El módulo de **Enraizamiento** resuelve 4 desafíos táctico-operativos críticos:

1. **El Desfase Fenológico de 3 Semanas ($W+3$):**
   - El material vegetal no puede sembrarse directamente en suelo de campo el día que llega. Requiere un período de enraizamiento en bancos de propagación bajo nebulización controlada durante exactamente **21 días (3 semanas ISO)**.
   - Toda orden de cosecha para la semana $W_c$ exige siembra en campo en $W_s$ ($W_c - \text{días ciclo}$) y clavado en banco de enraizamiento en $W_e = W_s - 3$.
   - Este módulo traduce los pedidos comerciales en órdenes de clavado sincronizadas con 3 semanas de anticipación.

2. **Conversión Industrial a Unidades de Propagación (Bandejas de 112 cavidades):**
   - En el plan comercial y agronómico, las unidades son tallos/esquejes y camas.
   - En las salas de propagación, la unidad logística indivisible es la **bandeja plástica de 112 cavidades**.
   - El sistema convierte los esquejes teóricos a bandejas enteras ($112\text{ esq/bandeja}$) aplicando redondeo agronómico para evitar la rotura de bandejas en banco.

3. **Balance Comercial y Control de Recepción (Lunes AM):**
   - El lunes en la mañana arriba el material vegetal desde fincas madres externas o bancos propios. El módulo concilia:
     $$\text{Total Disponible} = \text{Stock Cuarto Frío} + \text{Recepción Lunes} - \text{Bajas/Descartes Sanitarios}$$
   - Ante faltantes o excesos, el **Motor Autónomo S&OP** ejecuta compensaciones inteligentes en múltiplos exactos de camas completas ($5,200\text{ esquejes}$) manteniendo la coherencia de flor y color.

4. **Dimensionamiento y Nivelación de Cuadrilla Laboral:**
   - Balancea la carga diaria de clavado de lunes a sábado según rendimientos estándar por tipo de operario (Fijo: $2,016\text{ esq/h}$, Refuerzo: $1,700\text{ esq/h}$, Aprendizaje: $1,000\text{ esq/h}$) dentro de una jornada efectiva semanal de $42.0\text{ h}$ (estándar) o $47.0\text{ h}$ (temporada alta).

### 1.2 Evaluación de Nombre Ejecutivo
- **Nombre actual:** `"Plan de Enraizamiento"`.
- **Diagnóstico:** El término "Plan" sugiere un reporte estático. Sin embargo, este módulo es una herramienta de **gestión operativa completa de ciclo cerrado**: programa la semana, recibe y concilia inventario, registra la ejecución real de clavado, genera la hoja de ruta de trasplante a campo ($W+3$) y audita el histórico.
- **Alternativas Ejecutivas:**
  1. `Programación de Enraizamiento` *(Recomendada por concisión y claridad táctica).*
  2. `Programación de Enraizamiento y Propagación` *(Muy precisa agronómicamente, pero extensa).*
  3. `Gestión de Enraizamiento y Siembra W+3`.

---

## 2. Inventario Completo de Pestañas, Filtros y Controles Interactivos

El módulo está estructurado como un **Flujo Operativo Guiado de 5 Pasos**:

```
[ Selector Global de Semana de Enraizamiento ] -> Banner de Ruta Biológica (W -> W+3 -> Cosecha)
  ├── 1. Recepción e Inventario
  ├── 2. Plano Operativo Semanal
  │     ├── Sub-tab 1: Plano Detallado por Variedad
  │     ├── Sub-tab 2: Doble Verificación S&OP (Pedido vs Plan)
  │     └── Sub-tab 3: ⏱️ Jornada Diaria y Cuadrilla
  ├── 3. Registro de Ejecutado Real
  ├── 4. Trasplante a Campo (W+3)
  └── 5. Histórico y Trazabilidad
```

### Cabecera Global de Selección:
- **Selector de Semana:** `st.selectbox` con formato `Semana_Enraizamiento_Label — Temporada` (ej. `S202643 — San Valentín`). Se posiciona por defecto en la semana ISO actual o inmediata superior.
- **Banner de Ruta Biológica (HTML inline):** Muestra `Ruta: S202643 -> Siembra S202646 -> Cosecha S202704 | Estándar Fijo: 5,200 esq/cama (46 band. 112)`.

---

### Pestaña 1: "1. Recepción e Inventario"
- **Banda de Estado Fiori:** Meta Plano, Cuarto Frío, Recepción, Saldo Neto con porcentaje de cobertura.
- **Toggle de Modo:** `st.toggle("Habilitar Modo Edición / Registro")`.
- **Vista Protegida (Modo Lectura):**
  - Banner informativo si la compensación automática está activa.
  - Tabla SAP Fiori (`render_fiori_table_html`) con desglose de Flor, Color, Variedad, Programado, Stock Frío, Recibido, Bajas, Disponible, Saldo, Compensación, Reprogramado (+1w) y Estado.
  - Botón: `"Exportar Inventario a Excel"`.
- **Vista Edición (Captura Activa):**
  - Botón superior: `"Recargar Valores del Plano"`.
  - Formulario `st.form(key=f"form_inv_{cod_sem}")` con `st.data_editor` editable en `Stock_Cuarto_Frio`, `Esquejes_Recepcion` y `Bajas_Descartes`.
  - Botón Submit: `"Guardar Recepción e Inventario (Compensación Automática)"` (tipo `primary`).

---

### Pestaña 2: "2. Plano Operativo Semanal"
- **Banda de Estado Fiori:** Programa total de esquejes, Bandejas (112), Camas (std 5,200), Horas y Operarios de cuadrilla.
- **Banner Autónomo S&OP:** Indica si hay adelantos Fast-Track (Madres) o pospuestos (+1w buffer frío).
- **Sub-pestañas Internas (Anidadas):**
  1. *Plano Detallado por Variedad:*
     - Toolbar: Botones `"Plano en PDF"` (vectorial descargable) y `"Plano en Excel"`.
     - Filtros: `st.multiselect` de Flor y Día.
     - Tabla Fiori Horizon con Día de Clavado, Flor, Color, Variedad, Esquejes, Bandejas 112, Camas, Destino y Decisión S&OP, con fila de TOTAL GENERAL.
  2. *Doble Verificación S&OP (Pedido vs Plan):*
     - 4 Tarjetas KPI (`st.container(border=True)`): Esquejes Pedido vs Meta, Cumplimiento Plan Global (verde/naranja/rojo), Adelantos Automáticos Fast-Track, Pospuestos Buffer Frío.
     - Tabla Fiori de decisiones autónomas y alertas.
     - Acordeón `st.expander`: Protocolo de gobernanza del motor autónomo S&OP.
  3. *⏱️ Jornada Diaria y Cuadrilla:*
     - Acordeón `st.expander`: Configuración de rendimientos (Fijo, Refuerzo, Aprendizaje) y número de operarios.
     - Tabla Fiori: Distribución diaria (Lunes a Sábado), horas de jornada, esquejes día, bandejas, porcentaje semanal, horas requeridas, operarios requeridos y estado de capacidad.

---

### Pestaña 3: "3. Registro de Ejecutado Real"
- **Banda de Estado Fiori:** Meta Plano, Clavado Real, Diferencia, Cumplimiento % con badge de estado.
- **Toggle de Modo:** `st.toggle("Habilitar Modo Edición / Captura")`.
- **Vista Protegida:**
  - Mensaje si la semana ya fue conciliada/aprobada.
  - Tabla Fiori con Bandejas Programadas vs. Bandejas Clavadas y Cumplimiento %.
  - Botón: `"Aprobar Semana y Descontar Inventario"` (o `"Volver a Conciliar"` si ya fue aprobada).
  - Botón: `"Exportar Ejecución a Excel"`.
- **Vista Edición:**
  - Acordeón colapsado para carga masiva de Excel histórico (`st.file_uploader`).
  - Botón: `"Recargar desde Plano"`.
  - Formulario `st.form` con `st.data_editor` editable en `Bandejas_Reales` y `Esquejes_Reales`.
  - Botón Submit 1: `"Guardar Ejecución Real"`.
  - Botón Submit 2: `"Aprobar Semana y Descontar Inventario"`.

---

### Pestaña 4: "4. Trasplante a Campo (W+3)"
- **Condicional Operativo:** Si no hay clavado guardado en la Pestaña 3, muestra un `st.info` instructivo bloqueando la emisión.
- **Si hay datos de clavado:**
  - Calcula automáticamente la semana de trasplante $W+3$ (`sumar_semanas_iso(cod_sem, 3)`).
  - Banda de Estado Fiori: Camas a Sembrar, Plántulas, Bloques Destino, Cosecha Proyectada.
  - Toolbar: Filtros `st.multiselect` de Flor y Día, botón `"Descargar PDF Siembra (1 pág)"` y botón `"Descargar Excel"`.
  - Tabla Fiori de programación detallada de siembra por cama, nave y variedad.
  - Sub-sección en 2 columnas:
    - Columna 1: Tabla Fiori `"Camas por Bloque Receptor"`.
    - Columna 2: Tabla Fiori `"Distribución por Día"`.

---

### Pestaña 5: "5. Histórico y Trazabilidad"
- **Banda de Estado Fiori:** Esquejes Auditados, Bandejas (112 cav.), Camas totales, Variedades, Cumplimiento Promedio.
- **Filtros Superiores:**
  - Selector de Tipo de Registro: Cierres Semanales Consolidados, Ejecución Real Día a Día, Control de Inventario Cuarto Frío.
  - Multiselect de Semanas Históricas.
  - Selectbox de Variedad.
- **Controles de Auditoría:**
  - Toggle `"Habilitar Modo Corrección Retroactiva"`.
  - Botón `"Descargar Dataset en Excel"`.
  - En modo consulta: Sub-pestañas "Detalle de Registros Históricos" y "Resumen Consolidado por Semana".
  - En modo corrección: Formulario con `st.data_editor` y botón `"Guardar Corrección Histórica"`.

---

## 3. Radiografía de Tarjetas KPI y Fórmulas Matemáticas Exactas

### 3.1 Inventario de Tarjetas KPI
El módulo no utiliza tarjetas KPI aisladas tradicionales, sino **Bandas de Estado Horizontales Fiori** (`render_fiori_status_band`) en la cabecera de cada pestaña, complementadas con 4 mini-tarjetas en la sub-pestaña de Doble Verificación:

| Ubicación | KPI Principal | KPI Secundario / Badge | Propósito Operativo |
|---|---|---|---|
| **Pestaña 1** | Meta Plano (`base_req`) | Cuarto Frío, Recepción, Saldo Neto y % Cobertura | Balance de materia prima que ingresa el lunes temprano. |
| **Pestaña 2** | Programa (`base_req` esquejes) | Bandejas 112, Camas 5,200, Horas req / disp | Dimensionamiento industrial de la sala de clavado. |
| **Pestaña 2 (S&OP)** | Esquejes Pedido vs Meta | Cumplimiento Global, Lotes Fast-Track, Lotes Pospuestos | Alerta de desbalance oferta vs demanda comercial. |
| **Pestaña 3** | Meta Plano vs Clavado Real | Diferencia neta, Cumplimiento % (badge coloreado) | Control de adherencia y control de mermas de clavado. |
| **Pestaña 4** | Camas a Sembrar | Plántulas, Bloques Destino, Cosecha Proyectada | Entrega técnica a los supervisores de campo ($W+3$). |
| **Pestaña 5** | Esquejes Auditados | Bandejas 112, Camas equivalentes, Cumplimiento Promedio | Trazabilidad histórica consolidada plurianual. |

---

### 3.2 Fórmulas Matemáticas Exactas del Backend

#### A. Regla Fenológica del Desfase de Propagación (21 Días / 3 Semanas)
$$\text{Semana Siembra } (W_s) = \text{Semana Enraizamiento } (W_e) + 3$$
$$\text{Semana Cosecha Pico } (W_c) = W_s + \text{round}\left(\frac{\text{dia\_pico}}{7}\right)$$
- Implementada en `sumar_semanas_iso(sem_str, 3)` considerando años ISO de 52 o 53 semanas.

#### B. Conversión Estándar a Bandejas de 112 Cavidades
$$\text{Bandejas}_{112} = \begin{cases} 0 & \text{si } \text{esquejes} \le 0 \\ \max\left(1, \; \text{round}\left(\frac{\text{esquejes}}{112.0}\right)\right) & \text{si } \text{esquejes} > 0 \end{cases}$$
- **Constante:** `CAVIDADES_POR_BANDEJA = 112`.
- Si una variedad requiere 150 esquejes, el sistema asigna 1 o 2 bandejas enteras para no fraccionar material en banco.

#### C. Conversión a Camas Agronómicas en Suelo
$$\text{Camas} = \frac{\text{Esquejes}}{5,200.0}$$
$$\text{Bandejas por Cama} = \frac{5,200}{112} = 46.4285 \approx 46 \text{ bandejas completas de 112 cavidades}$$
- **Constante SSOT:** `ESTANDAR_ESQUEJES_POR_CAMA = 5,200`.

#### D. Balance de Inventario y Cobertura Lunes AM
$$\text{Total Disponible} = \text{Stock Cuarto Frío} + \text{Recepción Lunes} - \text{Bajas / Descartes}$$
$$\text{Diferencia Saldo} = \text{Total Disponible} - \text{Esquejes Requeridos}$$
$$\text{Cobertura } (\%) = \left(\frac{\text{Total Disponible}}{\text{Esquejes Requeridos}}\right) \times 100$$

#### E. Compensación en Módulos de Camas Completas
Ante una diferencia de inventario, el algoritmo agrupa por `(Flor, Color)` y reasigna excedentes o cubre faltantes obligando a que la transferencia sea múltiplo entero de una cama:
$$\Delta \text{Esquejes} = k \times 5,200 \quad (k \in \mathbb{Z})$$
Si el déficit de una variedad no alcanza a completar 5,200 esquejes, se pospone para acumular en la siguiente semana (`Reprogramado_Siguiente_Semana`).

#### F. Mano de Obra, Rendimientos y Jornada Diaria
$$\text{Rendimiento Ponderado de Cuadrilla } (R_p) = \frac{(N_f \times R_f) + (N_r \times R_r) + (N_a \times R_a)}{N_f + N_r + N_a}$$
- $R_f = 2,016\text{ esq/h}$ (18 bandejas/h por operario fijo).
- $R_r = 1,700\text{ esq/h}$ (15.2 bandejas/h por operario de refuerzo).
- $R_a = 1,000\text{ esq/h}$ (8.9 bandejas/h por operario en aprendizaje).
- **Horas Requeridas Día:** $H_{\text{req}} = \frac{\text{Esquejes Día}}{R_p}$.
- **Operarios Requeridos Día:** $O_{\text{req}} = \frac{H_{\text{req}}}{\text{Horas Jornada Día}}$.
- **Horas Efectivas Semanales:** $42.0\text{ h}$ estándar (L-V: 7.5h deduciendo 30 min de almuerzo; Sábado: 5.0h sin almuerzo). En temporada alta sube a $47.0\text{ h}$.

---

## 4. Radiografía de Gráficas y Tablas

### 4.1 Situación de Motores Gráficos
> [!IMPORTANT]
> **Hallazgo Crítico:** El Módulo 5 actualmente **NO tiene ninguna gráfica interactiva (0 gráficos Plotly y 0 gráficos Altair)**.
> Toda la información operativa, distribución diaria, capacidad de cuadrilla y avance de siembra se presenta de forma estrictamente alfanumérica mediante tablas y bandas de estado.

### 4.2 Inventario de Tablas del Módulo

| Pestaña | Nombre de la Tabla | Modo | Columnas Principales | Altura Forzada |
|---|---|---|---|---|
| **Tab 1** | Control de Recepción e Inventario | Fiori HTML / Data Editor | Flor, Color, Variedad, Programado, Cuarto Frío, Recibido, Bajas, Disponible, Saldo, Compensación, Estado | `280px` / `380px` |
| **Tab 2 (Sub 1)** | Plano Detallado por Variedad | Fiori HTML | Día Clavado, Flor, Color, Variedad, Esquejes a Clavar, Bandejas (112), Camas (5,200), Destino Efectivo, Decisión S&OP | `320px` |
| **Tab 2 (Sub 2)** | Doble Verificación S&OP | Fiori HTML | Día Clavado, Esq. Clavar, Camas, Siembra Orig, Siembra Efectiva, Pico Orig, Pico Efectivo, Decisión S&OP, Motivo, % Cumpl. | `480px` |
| **Tab 2 (Sub 3)** | Jornada Diaria y Cuadrilla | Fiori HTML | Día, Horas Efectivas, Esquejes Día, Bandejas Día, % del Total, Horas Req., Op. Requeridos, Capacidad | `280px` |
| **Tab 3** | Registro de Ejecutado Real | Fiori HTML / Data Editor | Día Clavado, Flor, Color, Variedad, Bandejas Prog., Bandejas Clavadas, Esquejes Reales, Cumplimiento %, Estado, Obs. | `280px` / `380px` |
| **Tab 4** | Plano de Siembra a Campo (W+3) | Fiori HTML | Día Programado, Flor, Color, Variedad, Bloque Destino, Camas a Sembrar, Plántulas, Bandejas 112, Ejecutado Real | `280px` |
| **Tab 4 (Sub 1)** | Camas por Bloque Receptor | Fiori HTML | Bloque, Camas, Plántulas, Bandejas, Lotes | `220px` |
| **Tab 4 (Sub 2)** | Distribución por Día (Siembra) | Fiori HTML | Día, Camas, Plantas/Esquejes, Bandejas 112, % de la Semana | `220px` |
| **Tab 5** | Detalle de Registros Históricos | Fiori HTML / Data Editor | Según tipo de dataset (Cierres, Ejecución o Recepción) | `280px` / `380px` |
| **Tab 5 (Grp)** | Resumen Consolidado por Semana | Fiori HTML | Semana, Esquejes Reales, Esquejes Disponibles, Bandejas (112), N° Variedades | `280px` |

### 4.3 Toolbars y Botones de Descarga
- En Tab 2, los botones `"Plano en PDF"` y `"Plano en Excel"` están en la misma fila con los multiselects de filtros (`c_btn1, c_btn2, c_f1, c_f2 = st.columns([1.2, 1.2, 1.3, 1.3])`).
- En Tab 4, los botones de descarga de PDF y Excel utilizan `st.markdown("<div style='height: 28px;'></div>")` como parche visual para emparejar alturas con los filtros `st.multiselect`.
- En Tab 1 y Tab 3, los botones de exportación a Excel están colocados en columnas inferiores después de la tabla, en lugar de integrarse en la cabecera superior estándar SAP Fiori Table Toolbar.

---

## 5. Diagnóstico de Ruido Visual, Redundancias o Inconsistencias

### 5.1 Jerarquía Visual y Navegación Fragmentada
1. **Sub-pestañas Anidadas en Pestaña 2:**
   - La Pestaña 2 ("Plano Operativo Semanal") contiene adentro 3 sub-pestañas (`st.tabs`):
     - `Plano Detallado por Variedad`
     - `Doble Verificación S&OP (Pedido vs Plan)`
     - `⏱️ Jornada Diaria y Cuadrilla`
   - Esto viola la directriz de ergonomía visual establecida en los módulos anteriores: oculta la jornada laboral y las decisiones S&OP detrás de pestañas secundarias en lugar de presentarlas con selectores de vista limpios o expanders desplegables.

2. **Doble Nivel de Toggles y Formularios:**
   - En Tab 1, Tab 3 y Tab 5 coexisten toggles de visualización ("Habilitar Modo Edición") que conmutan entre una tabla estática Fiori y un `st.data_editor` envuelto en `st.form`.
   - Si bien previene re-ejecuciones intermedias, los botones de "Guardar" y "Aprobar" aparecen repetidos en varios lugares con etiquetas variables (`"btn_aprob_ejec_locked"`, `"btn_aprob_ejec_edit"`).

### 5.2 Oportunidades de Visualización Ejecutiva (Plotly `sop_mineral`)
Dado que el módulo no cuenta con ninguna gráfica, existen 2 oportunidades de alto valor analítico:
1. **Curva / Barras de Carga de Cuadrilla (Pestaña 2):** Gráfico de barras apiladas de lunes a sábado que contraste **Horas Requeridas vs Horas Disponibles de Cuadrilla**, coloreando en ámbar/rojo los días con sobrecupo laboral.
2. **Embudo de Transformación Industrial:** Gráfico visual que muestre la transición de **Recepción -> Clavado en Banco -> Trasplante a Campo ($W+3$)**.

### 5.3 Código Frágil de Espaciado (CSS / HTML Inline)
- Presencia de separadores quemados:
  ```python
  st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
  ```
  en la barra de herramientas de la Pestaña 4 para alinear los botones de descarga con los filtros. Esto debe sustituirse por el parámetro nativo `st.columns(..., vertical_alignment="bottom")`.

### 5.4 Textos Estáticos Extensos
- En la sub-pestaña `Doble Verificación S&OP`, existe un bloque extenso de texto con fórmulas LaTeX explicativas dentro de un acordeón (`Gobernanza del Motor Autónomo S&OP`) que genera fatiga de lectura y puede sintetizarse en viñetas ejecutivas compactas.

### 5.5 Resumen de Hallazgos para la Estandarización (Control 1.5)

| Elemento | Estado Actual | Meta Estándar Control 1.5 |
|---|---|---|
| **Nombre del Módulo** | "Plan de Enraizamiento" | Evaluar cambio a "Programación de Enraizamiento" |
| **Navegación en Pestaña 2** | 3 sub-pestañas anidadas (`st.tabs`) | Aplanar estructura mediante radio buttons ejecutivos o expanders limpios |
| **Gráficas** | 0 gráficos interactivos | Incorporar gráfico Plotly `sop_mineral` para Carga Diaria de Cuadrilla |
| **Fiori Table Toolbars** | Botones de descarga dispersos abajo o alineados con divs `28px` | Toolbar unificado `st.columns([4, 1], vertical_alignment="bottom")` |
| **Textos Largos** | Bloques de gobernanza extensos con LaTeX | Síntesis ejecutiva en `st.expander(..., expanded=False)` |
| **Lógica Matemática** | Desfase 3 semanas, 112 cavidades, 5,200 esq/cama, balance inventario | **100% Intacta y Preservada** |

---
*Informe generado en modo 100% SOLO LECTURA sin alterar ningún archivo de código de la plataforma.*
