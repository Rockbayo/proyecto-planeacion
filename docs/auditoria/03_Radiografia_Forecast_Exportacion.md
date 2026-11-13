# Radiografía Funcional: Módulo "ForeCast y Exportación"
**Archivo auditado:** `app/ui/main_ui.py` (Líneas 302 a 1121)  
**Servicios de soporte:** `app/services/forecast_service.py`, `app/services/mva_service.py`, `scripts/export_plataforma.py`  
**Fecha de auditoría:** 13 de Noviembre de 2026  
**Modo:** 100% Solo Lectura (Auditoría Técnica y Diagnóstico)

---

## 1. Propósito de Negocio y Propuesta de Nombre Ejecutivo

### 1.1. Propósito de Negocio
Este módulo representa el **núcleo decisional de la planeación táctica de oferta y demanda (S&OP)**. Resuelve el desafío operativo de consolidar la oferta biológica futura de flor a través de tres tramos continuos y mutuamente excluyentes, contrastándola contra la demanda acordada (Plan Maestro de Producción Aprobado):

1. **Tramo 1 (Suelo):** Proyección biológica basada en las plantas vivas actualmente sembradas en las camas (horizonte móvil de ~10 semanas).
2. **Tramo 2 (Enraizamiento):** Proyección derivada de los esquejes reales clavados en bancos de propagación que transitarán a campo (semanas 11 a 14).
3. **Tramo 3 (Material Vegetal / MVA):** Proyección de siembras futuras programadas a partir de pedidos de material vegetal consolidado (semanas 15 a 52/91).

A partir de esta arquitectura en 3 tramos, el módulo permite a la gerencia de planeación y operaciones:
- Detectar oportunamente **superávits (excedentes vendibles)** o **déficits (brechas críticas que requieren ajuste comercial o siembras extraordinarias)**.
- Evaluar la cobertura porcentual por especie, color y variedad (SKU).
- Generar y descargar los archivos oficiales pre-diligenciados requeridos por la plataforma corporativa **Webflowers (PER13)** y el ciclo anual de producción **(PER52)**, preservando los formatos originales sin intervención manual propensa a errores.

---

### 1.2. Diagnóstico del Nombre Actual y Propuesta Ejecutiva

- **Problema del nombre actual ("ForeCast y Exportación"):**
  1. *Spanglish y tipografía irregular:* Mezcla inglés y español con camelCase ("ForeCast").
  2. *Ambigüedad de "Exportación":* En la industria floricultora, el término "Exportación" se asocia de forma natural con el envío físico de flores al exterior (aduanas, fletes aéreos, clientes internacionales). En este contexto, la función es la *exportación técnica y diligenciamiento de plantillas operativas* (Excel para Webflowers y planeación anual).
  3. *Falta de alineación S&OP:* No refleja el verdadero valor estratégico de la vista, que es el **Balance de Oferta vs. Demanda**.

- **Propuestas de Nombres Ejecutivos:**
  1. **Balance de Oferta y Demanda S&OP** *(Recomendado: comunica inmediatamente el ejercicio de contraste entre la capacidad proyectada y la meta comercial).*
  2. **Proyección de Cosecha y Balance S&OP** *(Alternativa orientada al flujo de producción vegetal).*

---

## 2. Inventario Completo de Pestañas, Filtros y Controles Interactivos

Actualmente, el módulo está implementado de forma monolítica en `app/ui/main_ui.py` (líneas 302 a 1121).

```
[Nivel 0: Selector de Horizonte y Reglas S&OP]
   ├── Radio: 13 Semanas (PER13) | 52 Semanas (PER52) | Personalizado
   └── Selectores (si Personalizado): Semana Desde | Semana Hasta
[Nivel 1: Banda Global de 4 Tarjetas KPI S&OP]
   └── Oferta de Cosecha | Plan de Producción | Diferencia Neta | Nivel de Cobertura
[Nivel 2: Pestañas Principales (st.tabs)]
   ├── [Pestaña 1: Balance de Cosecha (Oferta vs. Plan de Producción)]
   │      ├── Gráfico Plotly: Balance S&OP en 3 Tramos vs. Plan Maestro
   │      ├── Tabla HTML Fiori: Matriz de Balance Semanal Transpuesta
   │      └── Botón: Descargar Balance Semanal (CSV)
   ├── [Pestaña 2: Matriz de Cosecha y Brechas por Variedad]
   │      ├── Tabla HTML Fiori: Resumen Total por Tipo de Flor
   │      ├── Tabla HTML Fiori: Matriz ForeCast Detallada por Variedad (render_fiori_table_html)
   │      ├── Botón: Descargar Matriz ForeCast Completa (CSV)
   │      └── Sección: Diagnóstico Detallado de Brechas
   │             ├── Filtro: Semana Operativa (Consolidado o Semana específica)
   │             ├── Multiselect: Filtrar por Flor (Macro)
   │             ├── Multiselect: Filtrar por Color
   │             ├── Radio: Nivel de Granularidad (Flor / Flor-Color / SKU Variedad)
   │             ├── 4 Tarjetas KPI: Segmentos, Déficit, Balanceados, Superávit
   │             ├── Tabla HTML Fiori: Diagnóstico de Brechas por SKU
   │             └── Botón: Descargar Diagnóstico de Brechas (CSV)
   └── [Pestaña 3: Diligenciar Plantillas (Webflowers y Anual)]
          ├── [Sub-Pestaña 3.1: Exportación Webflowers (13 Semanas - PER13)]
          │      ├── File Uploader: Subir Plantillas Webflowers Vacías (.xlsx, .xls)
          │      ├── Botón: Procesar y Llenar Plantillas 13 Wk
          │      ├── Botón: Nueva Plantilla / Limpiar
          │      └── Botones Dinámicos: Descargar {archivo} (Diligenciada)
          └── [Sub-Pestaña 3.2: Exportación Anual (52 Semanas - PER52)]
                 ├── File Uploader: Cargar Plantilla(s) Vacía(s) 52 Semanas (.xlsx, .xls)
                 ├── Botón: Procesar y Llenar Plantilla(s) 52 Semanas
                 ├── Botón: Nueva Plantilla / Limpiar
                 └── Botones Dinámicos: Descargar {archivo} (Diligenciada)
```

### Detalle de Filtros y Funciones de Backend Asociadas

| Control / Filtro | Tipo de Componente | Parámetro Modificado | Función de Backend Invocada |
| :--- | :--- | :--- | :--- |
| **Horizonte S&OP** | `st.radio` | `vista` (`"13 Semanas"`, `"52 Semanas"`, `"Personalizado"`) | `obtener_forecast_3_tramos_cached(..., horizonte_semanas)` |
| **Rango Personalizado** | `st.selectbox` $\times 2$ | `sem_desde`, `sem_hasta` | Recorta `semanas_futuras` en memoria para el render |
| **Semana Diagnóstico** | `st.selectbox` | `sel_sem_gap` | Filtra el cálculo del GAP a nivel de semana o consolida horizonte |
| **Filtros Flor / Color** | `st.multiselect` $\times 2$ | `sel_flores`, `sel_colores` | Filtra DataFrame `df_gap_base` |
| **Nivel Granularidad** | `st.radio` | `nivel_gran` (Flor / Flor-Color / Variedad) | Agrupa dinámicamente `df_gap_base.groupby(...)` |
| **Llenar PER13** | `st.button` | Procesa plantillas Excel 13 semanas | `procesar_plantillas_plataforma()` (`scripts/export_plataforma.py`) |
| **Llenar PER52** | `st.button` | Procesa plantillas Excel 52 semanas | `llenar_plantilla_52_semanas()` (`app/services/mva_service.py`) |

---

## 3. Radiografía de Tarjetas KPI y Fórmulas Matemáticas Exactas

### 3.1. Banda Superior del Módulo (Balance S&OP Global)

1. **Oferta de Cosecha:**
   $$\text{Oferta} = \sum_{s \in \text{semanas}} \text{Forecast}_s = \sum_{s} \sum_{v} \text{TallosProyectados}_{v, s}$$
   - *Fuente:* Retornado por `generar_forecast_3_tramos()`.
   - *Subvalor:* "tallos".
   - *Badge:* "X semanas" (`#ECFDF5` / `#047857`).

2. **Plan de Producción:**
   $$\text{Plan} = \sum_{s \in \text{semanas}} \text{PlanCapacidad}_s$$
   - *Fuente:* Tabla relacional SQLite `planes_aprobados` (o fallback a `Plan_Aprobado.csv`), columna `Tallos a Producir (Capacidad)`.
   - *Badge:* "Plan Aprobado" (`#E8F4FD` / `#0057D2`).

3. **Diferencia Neta (Brecha Global):**
   $$\Delta_{\text{neta}} = \text{Oferta} - \text{Plan}$$
   - *Semáforo:* Verde (`#ECFDF5`/`#047857`) si $\Delta \ge 0$ (Superávit); Rojo suave (`#FEF2F2`/`#DC2626`) si $\Delta < 0$ (Déficit).
   - *Subtexto:* "Excedente vs Plan" o "Faltante vs Plan".

4. **Nivel de Cobertura:**
   $$\text{Cobertura } \% = \begin{cases} \left( \frac{\text{Oferta}}{\text{Plan}} \right) \times 100 & \text{si Plan} > 0 \\ 100.0\% & \text{si Plan} = 0 \end{cases}$$
   - *Semáforo:* 
     - $\ge 95\%$: "En Meta" (Verde `#ECFDF5`/`#047857`)
     - $85\% - 94.9\%$: "Atención" (Ámbar `#FFFBEB`/`#D97706`)
     - $< 85\%$: "Crítico" (Rojo `#FEF2F2`/`#DC2626`)

---

### 3.2. Tarjetas KPI de Diagnóstico de Brechas (Pestaña 2)

Calculadas sobre el segmento filtrado según el nivel de granularidad seleccionado:
1. **Segmentos Evaluados:** Conteo de agrupaciones activas ($N_{\text{grupos}}$).
2. **En Déficit Crítico:** Conteo donde $\Delta_{\text{SKU}} < -500\text{ tallos}$ y porcentaje sobre el total.
3. **Balanceados / En Meta:** Conteo donde $-500 \le \Delta_{\text{SKU}} \le +500\text{ tallos}$.
4. **En Superávit:** Conteo donde $\Delta_{\text{SKU}} > +500\text{ tallos}$.

---

### 3.3. Modelo Matemático de Interacción de los 3 Tramos y el Plan de Producción

El motor de proyección integra de forma secuencial y sin solapamiento las tres fuentes de oferta:

$$\text{Oferta}(v, s) = \text{Oferta}_{T1}(v, s) + \text{Oferta}_{T2}(v, s) + \text{Oferta}_{T3}(v, s)$$

#### A. Tramo 1: Suelo (Lotes Vivos en Campo, Semanas $S_0$ a $S_0 + 9$)
Calculado a partir de los lotes en estado `EN_PRODUCCION` en SQLite (`siembras`):
$$\text{Oferta}_{T1}(v, s) = \sum_{\text{lote} \in v} \text{Plantas}_{\text{lote}} \times c_{v, i}^{\text{suavizado}}$$
donde el día de corte $i \in [1, 15]$ cae dentro de la semana ISO $s$, a partir de $\text{FechaSiembra} + D_v^{\text{suavizado}}$.

#### B. Tramo 2: Propagación (Enraizamiento Real en Plataforma, Semanas $S_0 + 10$ a $S_0 + 13$)
Calculado a partir de los esquejes reales clavados en bancos (`ejecucion_enraizamiento`):
$$\text{SemanaSiembraEstimada} = \text{SemanaEnraizamiento} + 3\text{ semanas}$$
$$\text{Oferta}_{T2}(v, s) = \sum_{\text{banco} \in v} \text{EsquejesReales}_{\text{banco}} \times c_{v, i}^{\text{suavizado}}$$
*Condición de no solapamiento:* Se incluye **únicamente si la siembra estimada aún no ha sido registrada físicamente en las camas de suelo** ($\text{SemanaSiembraEstimada} \notin \text{SemanasEnSuelo}$).

#### C. Tramo 3: MVA (Material Vegetal Planificado, Semanas $S_0 + 14$ a $S_{52/91}$)
Calculado a partir del Pedido Consolidado Maestro (`pedidos_consolidados`):
$$\text{SemanaSiembraPlaneada} = \text{SemanaPedidoMVA} + 4\text{ semanas}$$
$$\text{Oferta}_{T3}(v, s) = \sum_{\text{pedido} \in v} \text{EsquejesMVA}_{\text{pedido}} \times c_{v, i}^{\text{suavizado}}$$
*Condición de frontera:* Aplica exclusivamente para semanas de cosecha posteriores a la ventana cubierta por los tramos 1 y 2, garantizando continuidad agronómica perfecta sin baches ni doble conteo.

#### D. Dinámica de Suavización Exponencial Aplicada
Para cada variedad $v$ perteneciente a una especie $F \in \{\text{Cushion, Daisy, Novelty}\}$:
$$A_v^{\text{suav}} = \alpha_F \cdot \overline{Y}_{v, N_F} + (1 - \alpha_F) \cdot \overline{Y}_{v, \text{hist}}$$
$$D_v^{\text{suav}} = \text{round}\left(\alpha_F \cdot D_{v, N_F} + (1 - \alpha_F) \cdot D_{v, \text{hist}}\right)$$
$$c_{v, i}^{\text{suav}} = \alpha_F \cdot c_{v, i, N_F} + (1 - \alpha_F) \cdot c_{v, i, \text{hist}}, \quad \forall i \in [1, 15]$$

---

## 4. Radiografía de Gráficas y Tablas

### 4.1. Gráfica Principal: Balance S&OP (Pestaña 1)

| Atributo | Implementación Actual | Diagnóstico vs. Estándar `sop_mineral` |
| :--- | :--- | :--- |
| **Motor Gráfico** | Plotly (`go.Figure`, `st.plotly_chart`) | Correcto, nativo Plotly. |
| **Eje X** | Categórico: Semanas ISO operativas (`semanas_futuras`). | Correcto, `categoryorder='array'`. |
| **Eje Y** | Cuantitativo: Volumen de Tallos Semanales. | Gridlines `#F1F5F9` (debe ser `#E2E8F0`, `griddash='dot'`). |
| **Serie Plan Maestro** | `go.Scatter` (modo líneas, ancho 2, dash, fill tozeroy). | `#0F172A` (Grafito Profundo). Excelente legibilidad. |
| **Serie Tramo 1 (Suelo)** | `go.Scatter` (línea + marcadores círculo). | **Inconsistencia:** Usa `#059669` (Esmeralda) en vez de `#0F766E` (Verde Petróleo oficial). |
| **Serie Tramo 2 (Enraizamiento)** | `go.Scatter` (línea + marcadores diamante). | **Inconsistencia:** Usa `#D97706` (Ámbar) en vez de `#B45309` (Cobre Tostado oficial). |
| **Serie Tramo 3 (MVA)** | `go.Scatter` (línea + marcadores círculo). | **Inconsistencia:** Usa `#2563EB` (Azul Eléctrico) en vez de `#1E40AF` (Cobalto Acero oficial). |
| **Líneas de Corte entre Tramos** | `fig.add_vline` punteadas sutiles en los empalmes. | Muy buen valor visual, aclara las fronteras operativas. |

---

### 4.2. Inventario de Tablas del Módulo

| Tabla | Tipo / Render | Columnas | Comportamiento / Semáforos |
| :--- | :--- | :--- | :--- |
| **Matriz de Balance Semanal** *(Pestaña 1)* | HTML Fiori artesanal en string | Concepto $\times$ Semanas + TOTAL | Borde superior de encabezado coloreado por tramo. Semáforos de diferencia y cumplimiento. |
| **Resumen por Tipo de Flor** *(Pestaña 2)* | HTML artesanal en string | Tipo de Flor $\times$ Semanas + TOTAL | Filas alternadas, fila `TOTAL GENERAL` destacada. |
| **Matriz ForeCast por Variedad** *(Pestaña 2)* | `render_fiori_table_html` | Flor, Color, Variedad $\times$ Semanas + TOTAL | Contenedor con scroll vertical calibrado (`max_height="520px"`). |
| **Diagnóstico de Brechas por SKU** *(Pestaña 2)* | `render_fiori_table_html` | Agrupación, Oferta, Plan, Brecha, % Cumplimiento, Diagnóstico | `highlight_dif=True` (verde > 500, rojo < -500), `highlight_pct=True`. Altura 280px. |

---

## 5. Diagnóstico de Ruido Visual, Redundancias e Inconsistencias

1. **Problema de Arquitectura Monolítica en `main_ui.py`:**
   - Todo el código de este módulo (~820 líneas) vive directamente embebido en el bloque `elif modulo == "ForeCast y Exportación":` de `app/ui/main_ui.py`.
   - **Riesgo:** Dificulta el mantenimiento, rompe la modularidad lograda en los otros módulos (`dashboard_sop_ui.py`, `accuracy_ui.py`, `corte_ui.py`, `curvas_ui.py`, `actas_ui.py`) y sobrecarga el tiempo de parsing del script principal.
   - **Solución requerida:** Extraer la lógica hacia un módulo limpio e independiente en `app/ui/balance_sop_ui.py` con una función de entrada `render_balance_sop_module(db)`.

2. **Ruptura de la Paleta Cromática Mineral Unificada:**
   - La gráfica principal de 3 tramos usa colores saturados (`#059669`, `#D97706`, `#2563EB`) que contrastan con los tonos satinados minerales aprobados en el Control 1.1 (`#0F766E`, `#B45309`, `#1E40AF`).
   - Las cuadrículas usan `#F1F5F9` en lugar del estándar `sop_mineral` con `#E2E8F0` y trazo punteado `dot`.

3. **Inversión de Pirámide y Scroll Parásito en Pestaña 2:**
   - La Pestaña 2 apila verticalmente tres componentes masivos:
     1. Tabla de Resumen por Tipo de Flor.
     2. Tabla de Matriz por Variedad (altura 520px con scroll horizontal y vertical).
     3. Diagnóstico Detallado de Brechas (con 3 selectores, radio button, 4 tarjetas KPI y otra tabla de 280px).
   - **Impacto:** Obliga al usuario a desplazarse por más de 1,200 píxeles verticales para llegar al diagnóstico de brechas.
   - **Solución:** Organizar la Pestaña 2 en dos sub-pestañas limpias:
     * *Sub-Pestaña 2.1:* Matriz y Resumen de Cosecha (Macro Flor + Detalle Variedades).
     * *Sub-Pestaña 2.2:* Auditoría y Diagnóstico de Brechas por SKU.

4. **Código HTML/CSS Artesanal Repetido:**
   - Las tablas de "Balance Semanal Transpuesta" y "Resumen Total por Tipo de Flor" construyen el marcado HTML mediante concatenación de strings con estilos `style="..."` quemados, ignorando `render_fiori_table_html`. Esto genera discrepancias en tipografía, bordes y paddings.

5. **Persistencia Dual (Fallback a Archivos Planos CSV):**
   - En la sección de exportación y carga del Plan Maestro, todavía existen bloques `if os.path.exists("Plan_Aprobado.csv"): df_p_raw = pd.read_csv("Plan_Aprobado.csv")`.
   - **Riesgo:** Si el archivo plano en disco no está sincronizado con la base de datos relacional SQLite (`planes_aprobados`), las plantillas diligenciadas pueden inyectar cifras obsoletas.
   - **Solución:** Asegurar lectura estricta SQLite-First con fallback controlado.

---

*Informe generado en modo 100% solo lectura como parte de la Auditoría Integral S&OP.*
