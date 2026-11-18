# Radiografía Funcional Actualizada: Módulo 6 — Abastecimiento de Esquejes (Pedido Material Vegetal)
**Fecha de Auditoría:** 17 de Noviembre de 2026  
**Auditor:** Agente S&OP Enterprise / Antigravity AI  
**Modo:** 100% SOLO LECTURA (Inspección exhaustiva sin modificación de código fuente de la aplicación)  
**Archivos e Infraestructura Inspeccionados:**
- [app/ui/pedido_ui.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/ui/pedido_ui.py) (2,020 líneas)
- [app/services/mva_service.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/services/mva_service.py) (1,030 líneas)
- [app/services/ocupacion_service.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/services/ocupacion_service.py)
- [app/services/database_sync_service.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/services/database_sync_service.py)
- [app/ui/styles.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/ui/styles.py)
- Base de Datos SQLite: `planeacion.db` (Tablas: `pedidos_consolidados`, `planes_produccion`, `planes_aprobados_detallados`, `variedades`)

---

## 1. Estado Actual y Cambios Recientes Detectados

En comparación con una vista tradicional de compras o un simple generador de órdenes estáticas, el Módulo 6 se ha consolidado como un **Motor S&OP Bidireccional de Abastecimiento Fenológico y Blindaje de Capacidad**.

```mermaid
flowchart TD
    subgraph PlanMaestro["1. Demanda y Plan Comercial"]
        PA["Plan Aprobado MVA<br>(SQLite / Plan_Aprobado.csv)"]
    end

    subgraph Modulo6["2. Motor S&OP Abastecimiento (Módulo 6)"]
        H["Ancla Temporal S&OP<br>📌 S202647 (Línea Base)"]
        T1["Tab 1: Pedido Firme Mensual<br>Horizonte W ≥ 24<br>Estándar 5,200 esq/cama"]
        T2["Tab 2: Extemporáneos Reactivos<br>Ventana Cerrada W &lt; 24<br>Filtro Grupo Color + Hombros ±1W"]
        T3["Tab 3: Cancelaciones S&OP<br>Excedentes &gt; 105%<br>Regla Inminente vs Negociable"]
        T4["Tab 4: Conciliación Neta Delta<br>Blindaje de Proceso Anti-Conflicto"]
    end

    subgraph SalidasERP["3. Auditoría y Salidas al ERP"]
        MODAL["Previsualizador Modal 24 Semanas<br>(Inmovilizar Paneles + Scroll Fluido)"]
        XLS["Matriz Estándar ERP (Excel)<br>Descarga Verificada"]
        SQL["Persistencia SQLite<br>(pedidos_consolidados)"]
    end

    PA --> H
    H --> T1
    H --> T2
    H --> T3
    T1 & T2 & T3 --> T4
    T1 --> XLS
    T2 & T3 --> MODAL --> XLS
    T1 --> SQL
```

### 1.1. Mejoras Estructurales y Lógicas Recientemente Implementadas

1. **Horizonte Temporal S&OP Estable y Atemporal:**
   * Se incorporó el control maestro `📌 Semana Base Corte S&OP` (`sel_sem_corte_sop_base`). Permite alternar entre **`S202647 (Línea Base S&OP)`** (fija el horizonte de auditoría sin que ruede con el reloj del sistema) y la **Semana Calendario Siguiente**, garantizando idempotencia en pruebas y auditorías institucionales.
2. **Regla Decisional S&OP: Cancelaciones Inminentes vs. Negociables:**
   * **🔴 Inminente (Freno Operativo en Plano):** Se activa si la siembra proyectada satura el suelo (`Camas_Libres < Camas_Canc`) **O** si el pronóstico supera el 110% del plan comercial. Este material se descuenta de inmediato del Plano de Enraizamiento para prevenir cuellos de botella físicos en finca.
   * **🟡 Negociable (Espera Proveedor):** Si la finca tiene holgura física en suelo y el excedente no supera el 110%, no se frena en plano abruptamente; se mantiene en espera de confirmación del proveedor para no descartar material recibido que puede colocarse sin sobrecupo.
3. **Flujo Blindado de Descarga con Previsualizador Modal Obligatorio:**
   * Se retiraron los botones directos de descarga externa (`Descargar ERP`). Ahora la confirmación y descarga ocurren exclusivamente dentro del diálogo `@st.dialog("👁️ Vista Previa: Matriz ERP (24 Semanas)", width="large")`.
   * **Inmovilización de Paneles (Freeze Panes):** Las columnas `Flor` (0px), `Color` (90px) y `Variedad` (180px) se mantienen fijas a la izquierda con una línea divisoria vertical sombreada (`border-right: 2px solid #CBD5E1`), mientras la fila superior de semanas (`S...`) permanece anclada al tope (`top: 0px`).
   * **Scroll Horizontal Completo:** Migración del renderizador a DOM HTML5 nativo (`render_fiori_table_html`) con `width: max-content`, eliminando el truncamiento del lienzo virtual de `st.dataframe` que cortaba la vista en la semana 12–13.
   * **Cierre Automático y Toast:** Al confirmar la descarga, la ventana modal se cierra automáticamente (`st.rerun()`) y emite una confirmación flotante, habilitando además un botón explícito de **Cerrar**.
4. **Blindaje de Consistencia Anti-Conflicto:**
   * El sistema mapea activamente cancelaciones y adiciones (`canc_activas_map` y `ext_activos_map`). Si una variedad cuenta con una adición extemporánea activa en una semana de recepción, se bloquea la emisión de una cancelación contradictoria para esa misma semana.

---

## 2. Inventario Exacto de Pestañas, Filtros y Controles Interactivos

### 2.1. Encabezado, Gobernanza y Controles Globales

* **Banda de Gobernanza S&OP:**
  * Lee `obtener_alertas_sop()` -> evalúa si la ventana de compras está abierta (ej. 1ª semana del mes).
  * Botón: `Descargar Distribución Flor/Color (Excel)` (`Distribucion_Produccion_Flor_Color.xlsx`).
* **Carga de Plan Aprobado:**
  * Lee desde SQLite vía `obtener_plan_aprobado_df(db)` con fallback seguro a `Plan_Aprobado.csv`.
* **Control de Horizonte Temporal:**
  * `st.selectbox` (`sel_sem_corte_sop_base`): `["S202647 (Línea Base S&OP)", f"{sem_calc_next} (Semana Calendario)"]`.
  * Genera dinámicamente `sem_siguiente`, `sem_firme_ant` ($W+23$) y `sem_firme_default` ($W+24$).
* **Tarjeta de 4 KPIs Fiori Horizon (~56px):**
  1. *Ventana Congelada (S&OP):* `sem_firme_default` `(+24 sem)`.
  2. *Ritmo de Material Vegetal:* Esquejes/semana promedio del plan anual (~400,000 esq/sem).
  3. *Ritmo de Siembra Semanal:* Camas/semana promedio (~77 camas/sem sobre 1,120 comerciales).
  4. *Estándar Fitosanitario:* Constante fija de `5,200` esq/cama (46 bandejas de 112 cavidades).

---

### 2.2. Pestaña 1: `Pedido Mensual (+24 Semanas)`

* **Propósito:** Programación firme contractual para proveedores externos a partir de la semana 24.
* **Filtros y Controles:**
  * `st.text_input` (`sem_inicio_firme`): Semana de inicio (valida que sea $\ge W+24$).
  * `st.text_input` (deshabilitado): Muestra el estándar institucional de 5,200 esquejes/cama.
  * Botón Primario: `Calcular Pedido Mensual (+24 Semanas)` (`btn_gen_pedido_firme`).
* **KPIs Internos Generados:**
  * `Total Esquejes Mensual`, `Total Camas Proyectadas`, `Estándar de Abastecimiento` (5,200), `Variedades en Pedido`.
* **Gráfica Plotly:**
  * Gráfico de barras apiladas (`fig_mva`, altura 300px) con colores minerales por especie (`Cushion`: `#1E3A8A`, `Daisy`: `#0D9488`, `Novelty`: `#B45309`) y línea punteada de referencia a 420k esq/sem (*Techo Recepción Cuarto Frío*).
* **Fiori Table Toolbar:**
  * `📥 Descargar Pedido ERP` (descarga `PedidoMensual_*.xlsx`).
  * `💾 Guardar y Sincronizar` (persiste en SQLite y actualiza `PedidoConsolidado_master.xlsx`).
* **Tabla Principal:**
  * `render_fiori_table_html`: Matriz pivot `Flor`, `Color`, `Variedad` y semanas ISO con fila `TOTAL GENERAL` (`max_height="520px"`).
* **Expander de Auditoría:**
  * `render_fiori_table_html`: Detalle fila por fila (`Flor`, `Color`, `Variedad`, `Semana_Cosecha`, `Semana_Siembra`, `Semana_Pedido`, `Aprovechamiento_%`, `Dia_Pico`, `Metodo_Curva`, etc.) y botón `📥 Descargar Archivo Maestro Acumulado`.

---

### 2.3. Pestaña 2: `Extemporáneos Reactivos (< 24w)`

* **Propósito:** Detección de baches de oferta y adiciones de material en la ventana cerrada ($W_{t+1}$ a $W_{t+23}$).
* **Banda de Estado:** Muestra Ventana en Piedra, Holgura Fenológica (±1W) y Estándar (5,200).
* **Selector de Modo (`radio_modo_ext`):**
  * **Modo A: Detección Automática con Compensación de Grupo Color (Plan vs. ForeCast):**
    * `st.selectbox` (`filtro_flor_ext`): Filtro por flor (`Todas`, `Cushion`, `Daisy`, `Novelty`).
    * Botón Primario: `Calcular Pedido Extemporáneo Automático (Estándar 5,200)` (`btn_calc_ext`).
  * **Modo B: Solicitud Reactiva Ad-Hoc por Lote/Variedad:**
    * Formulario reactivo: Selectores de Flor, Variedad, Color, Semana de Siembra Objetivo, Camas requeridas y Motivo.
* **KPIs Internos Generados:**
  * `Esquejes Extemporáneos (Piso 95%)`, `Camas Totales (5,200)`, `Factibilidad Suelo` (*Directas vs. Sustitución*), `Variedades Afectadas`.
* **Fiori Table Toolbar:**
  * Botón Primario: `👁️ Previsualizar y Confirmar ERP` (despliega modal con matriz continua de 24 semanas).
  * Botón Secundario: `Limpiar Vista` (`btn_limpiar_ext`).
* **Tabla de Requerimientos:**
  * `render_fiori_table_html` (`max_height="480px"`) con 23 columnas técnicas (Ciclo, Camas 5,200, Camas Libres Suelo, Gobernanza Capacidad, FastTrack Hombro, Motivo, etc.).

---

### 2.4. Pestaña 3: `Cancelaciones S&OP (> 105%)`

* **Propósito:** Identificación de sobreproducción y frenos de compra protegiendo el piso del 95%.
* **Banda de Estado:** Ventana en Piedra, Techo Buffer (> 105%), Piso Inviolable (95%).
* **Selector de Modo (`radio_modo_canc`):**
  * **Modo A: Detección Rigurosa de Excedentes S&OP:**
    * `st.selectbox` (`filtro_flor_canc`): Filtro por flor.
    * `st.selectbox` (`sel_preaviso`): `Inmediata desde Semana Siguiente`, `2 Semanas`, `4 Semanas`, `6 Semanas`.
    * Botón Primario: `Calcular Cancelación Idempotente (> 5%)` (`btn_calc_canc`).
  * **Modo B: Solicitud de Cancelación Directa por Lote / Variedad:**
    * Formulario manual de cancelación controlada.
* **KPIs Internos Generados:**
  * `Total Excedentes Detectados` (esq y camas), `🔴 Inminente (Freno en Plano)` (cuello de suelo o >110%), `🟡 Negociable (Espera Prov.)` (holgura suelo $\le$110%), `Excedente Neutralizado` (tallos y variedades).
* **Fiori Table Toolbar:**
  * Botón Primario: `👁️ Previsualizar y Confirmar ERP` (despliega modal de 24 semanas para cancelaciones).
  * Botón Secundario: `Limpiar Vista` (`btn_limpiar_canc`).
* **Tabla de Cancelaciones:**
  * `render_fiori_table_html` (`max_height="480px"`) con desglose de severidad, acción operativa, motivo de gobernanza, saldo confirmado, saldo a cancelar y saldo remanente.

---

### 2.5. Pestaña 4: `Conciliación Neta`

* **Propósito:** Auditoría matemática de paridad e integridad de la ventana congelada.
* **4 Tarjetas KPI de Impacto Neto:**
  1. *Extemporáneos Aprobados:* $+X$ esquejes, $+Y$ camas comerciales.
  2. *Cancelaciones Validadas:* $-X$ esquejes, $-Y$ camas liberadas.
  3. *Balance Neto en Suelo:* $\Delta$ esquejes netos y $\Delta$ camas netas a sembrar.
  4. *Paridad S&OP:* `100% Paridad` (si $\Delta = 0$) o `Ajuste Activo`.
* **Auditoría de Conflictos Operativos:**
  * Cruza las llaves `(Variedad, Semana)`. Si detecta solapamiento contradictorio emite alerta roja; de lo contrario confirma `Blindaje de Proceso Verificado (100% Consistencia)`.
* **Filtros Dinámicos:**
  * `Filtrar por Variedad o Semana` (`q_var`).
  * `Filtrar por Tipo` (`tipo_filtro`: `Todos`, `Extemporáneo`, `Cancelación`).
* **Tabla de Movimientos:**
  * `render_fiori_table_html` (`max_height="460px"`) con columnas numéricas formateadas (`Esquejes`, `Camas`).

---

## 3. Radiografía de Tarjetas KPI y Lógica Matemática Vigente

### 3.1. Estándar Modular Fitosanitario (5,200 Esquejes / Cama)
La conversión matemática elimina discrepancias de redondeo y garantiza densidad de campo:
$$\text{Plantas Teóricas} = \frac{\text{Tallos Proyectados}}{\text{Aprovechamiento Histórico Real (\%)}}$$
$$\text{Camas Enteras} = \text{round}\left(\frac{\text{Plantas Teóricas}}{5200}\right) \quad (\text{si Camas} = 0 \text{ y Plantas} > 0 \implies \text{Camas} = 1)$$
$$\text{Esquejes a Pedir} = \text{Camas Enteras} \times 5200$$

### 3.2. Cronología Biológica Inversa (Ruta de 4 Semanas Pre-Siembra)
Para un pico de cosecha fijado en la semana $W_{\text{cosecha}}$:
1. **Fecha Pico de Cosecha:** $f_{\text{pico}} = \text{ISO\_to\_date}(W_{\text{cosecha}}, \text{jueves})$.
2. **Fecha de Siembra en Suelo:** $f_{\text{siembra}} = f_{\text{pico}} - \text{días de ciclo agronómico real}$.
3. **Fecha de Clavado en Propagación:** $f_{\text{clavado}} = f_{\text{siembra}} - 21\text{ días (3 semanas en nebulización)}$.
4. **Fecha de Recepción en Frío:** $f_{\text{recepción}} = f_{\text{siembra}} - 28\text{ días (4 semanas exactas pre-siembra)}$.
5. **Semana de Pedido / Arribo:** $W_{\text{pedido}} = W_{\text{siembra}} - 4\text{ semanas}$.

### 3.3. Lógica de Compensación de Grupo Color con Piso del 95% (Extemporáneos)
1. **Piso Varietal:** $\text{Plan}_{95}(v) = \text{Plan}(v) \times 0.95$.
2. **Déficit Bruto:** $\text{Raw\_Deficit}(v) = \max\left(0, \text{Plan}_{95}(v) - \text{Forecast}(v)\right)$.
3. **Balance de Grupo Color ($GC = [\text{Flor}, \text{Color}, \text{Semana}]$):**
   $$\text{GC\_Net\_Deficit} = \max\left(0, \sum_{v \in GC} \text{Plan}_{95}(v) - \sum_{v \in GC} \text{Forecast}(v)\right)$$
4. **Regla Estacional:**
   * **Temporada Alta (San Valentín, Madres):** Demanda pura por variedad $\implies \text{Net\_Deficit\_Var} = \text{Raw\_Deficit}$.
   * **Semanas Regulares:** Se prorratea el déficit solo si el grupo color en conjunto está desabastecido:
     $$\text{Net\_Deficit\_Var}(v) = \text{GC\_Net\_Deficit} \times \left(\frac{\text{Raw\_Deficit}(v)}{\sum \text{Raw\_Deficit}}\right)$$

### 3.4. Compensación Bidireccional de Hombros ($\pm 1$ Semana / 7 Días)
$$\text{Surplus\_Hombros} = \sum_{\delta \in \{-1, +1\}} \max\left(0, \text{Forecast}(W+\delta) - \text{Plan}_{95}(W+\delta)\right)$$
$$\text{Déficit Efectivo} = \max\left(0, \text{Net\_Deficit\_Var} - \text{Surplus\_Hombros}\right)$$
Si el déficit es absorbido por el hombro contiguo ($\le 50$ tallos), la orden extemporánea se descarta.

### 3.5. Algoritmo de Cancelaciones por Sobrecupo (> 105%) y Piso 95%
1. **Disparador:** $\text{Raw\_Surplus} = \max\left(0, \text{Forecast} - (\text{Plan} \times 1.05)\right)$.
2. **Cálculo de Camas:** $\text{Camas\_Canc} = \lfloor (\text{Surplus} / \text{aprov}) / 5200 \rfloor$.
3. **Piso Inviolable:** Si la cancelación deprime la cosecha por debajo de $\text{Plan} \times 0.95$, se reduce $\text{Camas\_Canc}$ hasta satisfacer exactamente el 95%.
4. **Acotamiento Contractual:** $\text{Esquejes a Cancelar} = \min(\text{Camas\_Canc} \times 5200, \text{Confirmados en SQLite/Maestro})$.
5. **Criterio de Severidad:**
   * `🔴 Inminente:` Si $\text{Camas\_Libres\_Suelo} < \text{Camas\_Canc}$ (cuello de botella) **O** $\text{Cumplimiento} > 110\%$.
   * `🟡 Negociable:` Si $\text{Camas\_Libres\_Suelo} \ge \text{Camas\_Canc}$ **Y** $\text{Cumplimiento} \le 110\%$.

### 3.6. Persistencia y Single Source of Truth
* **Lectura:** SQLite (`pedidos_consolidados`, `planes_aprobados_detallados`).
* **Sincronización:** Función `sincronizar_pedido_consolidado_master` en `mva_service.py` actualiza la tabla SQLite y regenera `PedidoConsolidado_master.xlsx`, preservando intactas las semanas históricas previas mediante validación de cabeceras.

---

## 4. Radiografía de Gráficas y Tablas

### 4.1. Inventario de Gráficas
| Ubicación | Tipo de Gráfico | Motor | Paleta / Estilo | Estado / Diagnóstico |
| :--- | :--- | :--- | :--- | :--- |
| **Pestaña 1 (Pedido Mensual)** | Barras Apiladas por Flor | Plotly (`go.Bar`) | `sop_mineral` (`#1E3A8A`, `#0D9488`, `#B45309`) + Línea Techo 420k | **Activo y estilizado** (`estilizar_figura_plotly`, altura 300px). |
| **Pestaña 2 (Extemporáneos)** | N/A | — | — | **Pendiente:** Se beneficiaría de un gráfico de camas extemporáneas vs. disponibilidad de suelo. |
| **Pestaña 3 (Cancelaciones)** | N/A | — | — | **Pendiente:** Oportunidad para gráfico de barras Inminente vs. Negociable por especie. |
| **Pestaña 4 (Conciliación)** | N/A | — | — | **Pendiente:** Oportunidad para gráfico Cascada (Waterfall) $Base + Ext - Canc = Neto$. |

### 4.2. Inventario de Tablas
| Ubicación | Componente | Altura / Scroll | Paneles Inmovilizados | Formato Numérico |
| :--- | :--- | :--- | :--- | :--- |
| **Pestaña 1 (Matriz Firme)** | `render_fiori_table_html` | `max_height="520px"` | Encabezados sticky (`top: 0px`) | Tabular nums, total general resaltado. |
| **Pestaña 1 (Auditoría Expander)** | `render_fiori_table_html` | `max_height="400px"` | Encabezados sticky (`top: 0px`) | Tabular nums con porcentajes y días pico. |
| **Pestaña 2 (Detalle Extemporáneos)** | `render_fiori_table_html` | `max_height="480px"` | Encabezados sticky (`top: 0px`) | 23 columnas técnicas alineadas. |
| **Pestaña 2 Modal (Vista Previa ERP)** | `render_fiori_table_html` | `max_height="430px"` | `Flor`, `Color`, `Variedad` sticky izquierda + semanas sticky top | 24 semanas continuas, scroll horizontal completo (`width: max-content`). |
| **Pestaña 3 (Detalle Cancelaciones)** | `render_fiori_table_html` | `max_height="480px"` | Encabezados sticky (`top: 0px`) | Badges de severidad y justificación agronómica. |
| **Pestaña 3 Modal (Vista Previa ERP)** | `render_fiori_table_html` | `max_height="430px"` | `Flor`, `Color`, `Variedad` sticky izquierda + semanas sticky top | 24 semanas continuas, scroll horizontal completo (`width: max-content`). |
| **Pestaña 4 (Conciliación Delta)** | `render_fiori_table_html` | `max_height="460px"` | Encabezados sticky (`top: 0px`) | Tabular nums (`Esquejes`, `Camas`). |

> [!NOTE]
> **100% de Adopción Fiori:** En este momento no queda ninguna tabla en `st.dataframe` ni `st.data_editor` en el Módulo 6. Todas las vistas operan bajo el estándar HTML5 `render_fiori_table_html`.

---

## 5. Diagnóstico de Pendientes frente al Estándar Corporativo S&OP

### 5.1. Cumplimiento de las 3 Reglas Globales de UI/CSS
1. **Regla 1 (Zero-Scroll Parásito y Cero Alturas Forzadas):**  
   * **CUMPLIDO.** Todas las tablas cuentan con confinamiento de altura (`max_height` de 400px a 520px) y `overscroll-behavior: contain`. Los modales tienen ancho adaptativo `95vw` que previene barras de scroll dobles en la ventana principal.
2. **Regla 2 (Fiori Table Toolbar Unificado):**  
   * **CUMPLIDO.** Las Pestañas 1, 2 y 3 poseen toolbars con columnas alineadas `vertical_alignment="bottom"` que integran títulos, subtítulos descriptivos y botones de acción primarios.
3. **Regla 3 (Paleta S&OP Mineral y Consistencia Visual):**  
   * **CUMPLIDO EN UN 90%.** La gráfica Plotly de la Pestaña 1 y las tablas Fiori aplican estrictamente la paleta zafiro/teal/cobre.

### 5.2. Hallazgos y Pendientes Puntuales por Pulir

1. **Limpieza de Emojis en Toolbars y Mensajes (Regla Corporativa Sin Emojis):**
   * Persisten emojis decorativos en botones y etiquetas:
     * `👁️ Previsualizar y Confirmar ERP`
     * `📥 Descargar Pedido ERP` / `📥 Descargar Archivo Maestro`
     * `💾 Guardar y Sincronizar`
     * `📌 Semana Base Corte S&OP`
     * `⏱️ Inicio de Cancelación S&OP`
     * Badges de severidad `🔴 Inminente` y `🟡 Negociable` (se sugiere reemplazar por badges Fiori Horizon en HTML/CSS sobrio sin emojis).
2. **Encapsulamiento de Tarjetas KPI en Pestaña 4 (Conciliación Neta):**
   * Las 4 tarjetas de impacto neto en la Pestaña 4 están renderizadas con bloques `div style='font-size:1.45rem...'` construidos a mano dentro de `st.markdown`. Deben migrarse a `render_fiori_kpi_cards` para garantizar la misma altura (~56px), tipografía `tabular-nums` y badges nativos de las tarjetas superiores.
3. **Oportunidad de Gráfica Cascada (Waterfall) en Pestaña 4:**
   * La conciliación neta es el escenario perfecto para un gráfico Plotly Waterfall que visualice:  
     $$\text{Pedido Base Firme} \longrightarrow (+\text{Extemporáneos}) \longrightarrow (-\text{Cancelaciones}) \longrightarrow \text{Suministro Neto Final}$$  
     Aportaría alto valor ejecutivo para reuniones de gerencia y comités de S&OP.
4. **Consolidación de Nomenclatura del Módulo:**
   * En el menú lateral se titula `"3. Pedido Material Vegetal"`. Se recomienda evaluar si institucionalmente conviene renombrarlo a **`"Abastecimiento de Esquejes"`** para reflejar con mayor precisión su alcance de suministro agronómico.

---
*Fin del Informe de Radiografía Funcional — Módulo 6 (17 de Noviembre de 2026).*
