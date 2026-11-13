# Radiografía Funcional: Módulo 6 — Abastecimiento de Esquejes (Pedido Material Vegetal)
**Fecha de Auditoría:** 13 de Noviembre de 2026  
**Auditor:** Agente S&OP Enterprise / Antigravity AI  
**Modo:** 100% SOLO LECTURA (Análisis Estructural y de Negocio)  
**Archivos Inspeccionados:**
- [app/ui/pedido_ui.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/ui/pedido_ui.py)
- [app/services/mva_service.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/services/mva_service.py)
- [app/services/database_sync_service.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/services/database_sync_service.py)

---

## 1. Propósito de Negocio y Evaluación de Nombre Ejecutivo

### 1.1. Propósito Operativo y Estratégico en el S&OP
El Módulo 6 constituye el puente neurálgico entre la **Estrategia Comercial de Exportación** (Plan de Producción / MVA consolidado en el Módulo 3) y la **Cadena de Suministro Biológica de Campo**.

Resuelve cuatro desafíos críticos del proceso S&OP florícola:
1. **Horizonte Firme Contractual (+24 Semanas / Periodo en Piedra):**  
   Los proveedores de esquejes (propagadores comerciales e injertadores) exigen un tiempo de preaviso de 24 semanas para garantizar la disponibilidad de variedades exclusivas, programar sus plantas madre y respetar contratos de royalties. El módulo traduce la demanda de tallos de exportación proyectada a 52 semanas en una matriz de pedidos firmes a partir de $W \ge 24$.
2. **Ventana Congelada Reactiva (< 24 Semanas):**  
   Dentro de las 24 semanas previas a la siembra, la programación regular en el ERP está cerrada ("en piedra"). Sin embargo, la variabilidad climática, desfases en siembras reales o desviaciones fenológicas generan brechas. El módulo detecta automáticamente estas desviaciones y permite emitir **Pedidos Extemporáneos Reactivos**, evaluando la factibilidad física en suelo (capacidad libre en camas o sustitución quirúrgica).
3. **Control Anti-Desperdicio y Techo Buffer 105% (Cancelaciones S&OP):**  
   Evita la sobrecompra de material vegetal. Si la proyección combinada de cosecha (Inventario Vivo en Suelo + Material Pedido) excede el Plan Aprobado en más de un 5% (techo de seguridad 105%), el sistema activa un motor de cancelación idempotente que calcula cuántas camas completas pueden cancelarse sin comprometer el piso comercial del 95%, sujeto a los tiempos contractuales de preaviso del proveedor (2, 4 o 6 semanas).
4. **Matriz Neta de Impacto (Conciliación Delta S&OP):**  
   Consolida la ecuación maestra:
   $$\text{Suministro Neto} = \text{Pedido Base Maestro} + \text{Extemporáneos} - \text{Cancelaciones}$$
   Blindando el proceso contra órdenes contradictorias (prohibiendo adiciones y cancelaciones simultáneas para la misma variedad y semana de recepción).

### 1.2. Evaluación de Nombre Ejecutivo
- **Nombre Actual:** `"Pedido Material Vegetal"`
- **Diagnóstico:** El término "Material Vegetal" es ambiguo en la jerga de compras corporativas (puede confundirse con insumos de jardinería, sustratos o agroquímicos). Además, "Pedido" connota un simple formulario de compra transaccional, ignorando que el módulo ejecuta planificación biológica inversa, compensaciones de hombros, análisis de suelo y cancelaciones por sobrecupo.
- **Alternativa Ejecutiva Recomendada:** **`"Abastecimiento de Esquejes"`** o **`"Abastecimiento y Pedido de Esquejes"`**.
  - Comunica con precisión el objeto del suministro (*esquejes* para enraizamiento y campo).
  - Eleva el módulo al estándar de *Supply Chain & Procurement S&OP*.

---

## 2. Inventario Completo de Pestañas, Filtros y Controles Interactivos

### 2.1. Banda de Gobernanza y KPIs Ejecutivos Superiores
Antes de las pestañas, el módulo renderiza:
1. **Banda de Gobernanza S&OP:** Indica si la ventana mensual de compras está activa (ej. "1ª Semana de cada mes") y provee botón de descarga de la distribución histórica `Distribucion_Produccion_Flor_Color.xlsx`.
2. **4 Tarjetas KPI Fiori Horizon (~56px):**
   - *Ventana Congelada (S&OP):* Semana $W+24$ (Horizonte regular firme).
   - *Ritmo de Material Vegetal:* Esquejes/semana promedio del plan anual (~400k esq/sem, base anual ~20.8M esq).
   - *Ritmo de Siembra Semanal:* Camas/semana objetivo (~77 camas/sem, ~1,120 camas instaladas a 3.5 ciclos/año).
   - *Estándar Fitosanitario:* Constante institucional fija de **5,200 esquejes/cama** (46 bandejas de 112 cavidades).

### 2.2. Pestaña 1: Pedido Mensual (+24 Semanas)
- **Propósito:** Generación del plan firme de compras para el horizonte $W \ge 24$.
- **Filtros y Controles:**
  - `Semana Inicio (≥ 24 sem)`: Entrada de texto protegida; valida que la semana ingresada sea estrictamente $\ge W+24$.
  - Botón Primario: `"Calcular Pedido Mensual (+24 Semanas)"`.
- **Salidas y Acciones:**
  - Matriz pivot de compras por `Flor`, `Color`, `Variedad` y semanas ISO.
  - Botón: `"Descargar Pedido Mensual ERP (Excel)"` (formato matricial estándar para carga en SAP/S4HANA).
  - Botón: `"Descargar Archivo Maestro Acumulado (Histórico Pasado + Firme)"`.
  - Botón de Acción S&OP: `"💾 Guardar y Sincronizar PedidoConsolidado_master.xlsx"` (persiste en la tabla SQLite `pedidos_consolidados` y actualiza el archivo maestro).

### 2.3. Pestaña 2: Pedidos Extemporáneos (< 24 Semanas)
- **Propósito:** Gestión de requerimientos reactivos dentro de la ventana congelada ($W_{t+1}$ a $W_{t+23}$).
- **Selector de Modo (st.radio horizontal):**
  - **Modo A: Detección Automática con Compensación de Grupo Color (Plan vs. ForeCast):**
    - Selector: `Filtrar por Flor` (Todas, Cushion, Daisy, Novelty).
    - Botón Primario: `"Calcular Pedido Extemporáneo Automático (Estándar 5,200)"`.
    - Lógica de Compensación: Evalúa si el déficit de una variedad puede compensarse con el superávit de otra variedad del mismo Grupo Color (en semanas regulares). En temporada alta (San Valentín, Madres), desactiva la compensación grupal y prioriza la variedad pura.
    - Compensación de Hombros ($\pm 1$ semana / 7 días): Verifica si semanas adyacentes tienen excedente para cubrir el bache biológico sin comprar esquejes.
    - Validación de Capacidad de Suelo: Cruza con `calcular_ocupacion_semanal_52w` para determinar si hay camas libres (Vía Directa) o si requiere "Sustitución Quirúrgica".
    - Botón de Acción: `"Aprobar y Registrar Pedidos Extemporáneos"`.
  - **Modo B: Solicitud Reactiva Ad-Hoc por Lote/Variedad:**
    - Formulario estructurado: Flor, Variedad, Color, Semana de Siembra Objetivo, Camas Requeridas, Motivo Operativo.
    - Calcula automáticamente la Semana de Pedido en Frío ($W-4$) y semanas fenológicas.

### 2.4. Pestaña 3: Cancelación de Material Vegetal (Excedentes > 5% / Techo Buffer 105%)
- **Propósito:** Neutralizar sobreproducción y evitar sobrecostos cancelando esquejes con preaviso al proveedor.
- **Selector de Modo (st.radio horizontal):**
  - **Modo A: Detección Rigurosa de Excedentes S&OP (Proyección vs Plan):**
    - Selector: `Filtrar por Flor`.
    - Selector: `⏱️ Preaviso Mínimo Lead Time` (2, 4 o 6 semanas). Protege las semanas inmediatas que ya están en propagación avanzada.
    - Botón Primario: `"Calcular Cancelación Idempotente (> 5%)"`.
    - Regla de Piso: La cancelación nunca puede deprimir la cosecha por debajo del 95% del plan.
    - Regla de Módulo: Solo cancela camas enteras ($\ge 5,200$ esquejes).
    - Blindaje de Existencia: Solo cancela esquejes que figuren como confirmados en `PedidoConsolidado_master.xlsx` o SQLite.
    - Botón de Acción: `"Aprobar y Ejecutar Cancelaciones S&OP"`.
  - **Modo B: Solicitud de Cancelación Directa por Lote / Variedad:**
    - Formulario de cancelación manual controlada por semana y variedad.

### 2.5. Pestaña 4: Conciliación S&OP (Matriz Neta de Impacto)
- **Propósito:** Auditoría y verificación de congruencia operativa.
- **4 Tarjetas KPI de Balance:**
  - *Extemporáneos Aprobados:* $+X$ esquejes, $+Y$ camas.
  - *Cancelaciones Validadas:* $-X$ esquejes, $-Y$ camas liberadas.
  - *Balance Neto en Suelo:* $\Delta$ esquejes y camas netas.
  - *Paridad S&OP:* "100% Paridad" o "Ajuste Activo".
- **Auditoría de Conflictos:**
  - Detecta solicitudes contradictorias (ej. orden extemporánea y cancelación sobre la misma variedad y semana de recepción).
  - Tabla detallada de movimientos con filtro por Variedad, Semana y Tipo.

---

## 3. Radiografía de Tarjetas KPI y Fórmulas Matemáticas Exactas

### 3.1. Estándar Fitosanitario y Conversión Modular a Camas
- **Esquejes por Cama Fija:**
  $$\text{Esquejes por Cama} = 5,200\text{ esquejes}$$
  Corresponde exactamente a $46.43 \to 46\text{ bandejas de 112 cavidades}$ ($46 \times 112 = 5,152$ esquejes $+ 48$ esquejes de tolerancia/merma).
- **Conversión de Tallos Requeridos a Esquejes:**
  Dado un requerimiento de cosecha en tallos ($T_{\text{plan}}$) y el factor de aprovechamiento histórico real de la variedad ($\text{aprov} \in [0.70, 0.95]$):
  $$\text{Plantas Teóricas} = \frac{T_{\text{plan}}}{\text{aprov}}$$
  $$\text{Camas Enteras} = \text{round}\left(\frac{\text{Plantas Teóricas}}{5200}\right)$$
  $$\text{Esquejes a Pedir} = \text{Camas Enteras} \times 5200$$

### 3.2. Cronología Biológica Inversa (Ruta de 4 Semanas de Pre-Siembra)
A partir de la semana de pico de cosecha ($W_{\text{cosecha}}$) y el ciclo agronómico de la variedad ($\text{ciclo\_dias} \approx 76 \text{ a } 90\text{ días}$):
1. **Fecha Pico de Cosecha:**
   $$f_{\text{pico}} = \text{ISO\_to\_date}(W_{\text{cosecha}}, \text{jueves})$$
2. **Fecha de Siembra en Suelo:**
   $$f_{\text{siembra}} = f_{\text{pico}} - \text{ciclo\_total}$$
3. **Fecha de Clavado en Enraizamiento:**
   $$f_{\text{clavado}} = f_{\text{siembra}} - 21\text{ días (3 semanas en banco bajo nebulización)}$$
4. **Fecha de Recepción y Pedido en Cuarto Frío:**
   $$f_{\text{recepcion}} = f_{\text{clavado}} - 7\text{ días (1 semana de aclimatación en frío)}$$
5. **Lead Time Pre-Siembra Total:**
   $$W_{\text{pedido}} = W_{\text{siembra}} - 4\text{ semanas exactas}$$

### 3.3. Algoritmo de Compensación de Grupo Color con Piso del 95% (Extemporáneos)
1. **Piso de Cumplimiento por Variedad:**
   $$\text{Plan}_{95}(v) = \text{Plan}(v) \times 0.95$$
   $$\text{Raw\_Deficit}(v) = \max\left(0, \text{Plan}_{95}(v) - \text{Forecast}(v)\right)$$
2. **Balance a Nivel de Grupo Color ($GC = [\text{Flor}, \text{Color}, \text{Semana}]$):**
   $$\text{GC\_Plan}_{95} = \sum_{v \in GC} \text{Plan}_{95}(v), \quad \text{GC\_FC} = \sum_{v \in GC} \text{Forecast}(v)$$
   $$\text{GC\_Net\_Deficit} = \max\left(0, \text{GC\_Plan}_{95} - \text{GC\_FC}\right)$$
3. **Regla de Asignación S&OP:**
   - **En Alta Temporada (San Valentín, Madres):** No hay compensación grupal. El mercado exige colores y variedades puras:
     $$\text{Net\_Deficit\_Var}(v) = \text{Raw\_Deficit}(v)$$
   - **En Semanas Regulares:** El déficit se prorratea solo si el Grupo Color en su conjunto está desabastecido:
     $$\text{Net\_Deficit\_Var}(v) = \text{GC\_Net\_Deficit} \times \left(\frac{\text{Raw\_Deficit}(v)}{\sum \text{Raw\_Deficit}}\right)$$

### 3.4. Compensación Bidireccional de Hombros ($\pm 1$ Semana / 7 Días)
Si la semana $W$ presenta un déficit o superávit, el sistema examina las semanas adyacentes $W-1$ y $W+1$:
$$\text{Surplus\_Hombros} = \sum_{\delta \in \{-1, +1\}} \max\left(0, \text{Forecast}(W+\delta) - \text{Plan}_{95}(W+\delta)\right)$$
$$\text{Déficit Efectivo} = \max\left(0, \text{Net\_Deficit\_Var} - \text{Surplus\_Hombros}\right)$$
Si el déficit puede ser amortiguado por el adelanto o retraso de 7 días en floración, se descarta el pedido extemporáneo, ahorrando compras innecesarias.

### 3.5. Algoritmo de Cancelación con Techo Buffer 105%
1. **Techo Buffer Máximo Permitido:**
   $$\text{Techo}_{105} = \text{Plan} \times 1.05$$
   $$\text{Raw\_Surplus} = \max\left(0, \text{Forecast} - \text{Techo}_{105}\right)$$
2. **Cálculo de Camas Cancelables:**
   $$\text{Plantas\_Exc} = \frac{\text{Net\_Surplus\_Efectivo}}{\text{aprov}}$$
   $$\text{Camas\_Canc} = \left\lfloor \frac{\text{Plantas\_Exc}}{5200} \right\rfloor \quad (\text{condición: } \text{Camas\_Canc} \ge 1)$$
3. **Piso Inviolable de Seguridad:**
   La cancelación nunca puede dejar la proyección por debajo de $\text{Plan} \times 0.95$:
   $$\text{Si } (\text{Forecast} - \text{Camas\_Canc} \times 5200 \times \text{aprov}) < \text{Plan}_{95} \implies \text{Camas\_Canc} = \left\lfloor \frac{\text{Forecast} - \text{Plan}_{95}}{5200 \times \text{aprov}} \right\rfloor$$
4. **Acotamiento Contractual a Saldo Confirmado:**
   $$\text{Esquejes a Cancelar} = \min\left(\text{Camas\_Canc} \times 5200, \text{Esquejes Confirmados en Maestro}\right)$$

---

## 4. Radiografía de Gráficas y Tablas

### 4.1. Diagnóstico de Motores Gráficos
- **Estado Actual:** El módulo **NO contiene gráficos Plotly ni Altair**. Toda la información se despliega exclusivamente mediante tablas y tarjetas de métricas.
- **Oportunidad Gráfica S&OP (Valor Agregado):**
  1. En **Pestaña 1 (Pedido Mensual):** Falta un gráfico Plotly interactivo (`sop_mineral`) que muestre la curva semanal de esquejes solicitados vs. la capacidad máxima de recepción en cuarto frío (~450k esq/sem).
  2. En **Pestaña 4 (Conciliación):** Falta un gráfico en cascada (Waterfall Chart) o barras agrupadas que visualice: $\text{Base} \to +\text{Extemporáneos} \to -\text{Cancelaciones} \to \text{Neto Final}$.

### 4.2. Estado de Tablas
1. **Pestaña 1 (Matriz Pivot Pedido Mensual):**  
   Usa `render_fiori_table_html` con scroll horizontal limpio, columnas numéricas tabulares y freeze de variedad.
2. **Pestaña 2 (Sugerencia de Extemporáneos):**  
   Renderiza tabla Fiori con columnas de Flor, Color, Variedad, Semana Cosecha, Semana Recepción Frío, Déficit Tallos, Camas (5,200) y Factibilidad Suelo.
3. **Pestaña 3 (Cancelaciones Sugeridas):**  
   Tabla Fiori con desglose de excedentes, camas a cancelar y saldo confirmado remanente.
4. **Pestaña 4 (Registro Detallado Delta Diff):**  
   Actualmente usa `st.dataframe` nativo con `column_config`. Debe migrarse a `render_fiori_table_html` para mantener la sobriedad ejecutiva SAP Fiori Horizon.

---

## 5. Diagnóstico de Ruido Visual, Redundancias o Inconsistencias

### 5.1. Puntos Críticos Detectados
1. **Ausencia de Visualización Gráfica:**  
   Al ser un módulo puramente matricial, la toma de decisiones ejecutiva se ralentiza por la falta de un gráfico Plotly que resuma la estacionalidad de las compras frente al techo de la finca.
2. **Contenedores y Mensajes Informativos Extensos:**  
   En las Pestañas 2 y 3 hay textos descriptivos largos en `st.info` ("Periodo en Piedra (Ventana Cerrada de 24 Semanas S&OP)..."). Deben compactarse en `render_fiori_status_band` para ganar densidad visual vertical.
3. **Dispersión de Botones de Descarga:**  
   En la Pestaña 1, los botones de descarga de Excel ERP y Maestro Acumulado están dentro de un expander o apilados verticalmente, en lugar de integrarse en un Fiori Table Toolbar unificado.
4. **Persistencia Híbrida (SQLite vs Archivo Excel):**  
   Aunque el módulo ya lee de SQLite con fallback a `PedidoConsolidado_master.xlsx`, algunos mensajes siguen haciendo referencia exclusiva a archivos Excel. Debe consolidarse el vocabulario hacia "Base de Datos S&OP / ERP".

---

## 6. Recomendaciones para el Cierre y Estandarización
1. **Renombrar el módulo** en la navegación y header a **"Abastecimiento de Esquejes"** (o mantener "Pedido Material Vegetal" con subtítulo corporativo claro).
2. **Incorporar Gráfica Plotly `sop_mineral` en Pestaña 1:** Curva de Pedido Semanal (Barras Azul Acero) con línea punteada de ritmo contractual base.
3. **Estandarizar Fiori Table Toolbar:** Alinear botones de descarga y filtros en una sola línea horizontal compacta.
4. **Migrar la tabla de Conciliación en Pestaña 4** de `st.dataframe` a `render_fiori_table_html`.
5. **Reemplazar bloques `st.info` largos** por `render_fiori_status_band`.

---
*Fin del Informe de Radiografía Funcional — Módulo 6.*
