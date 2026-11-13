# Radiografía Funcional (100% Solo Lectura)
## Módulo 4: Capacidad y Ocupación

**Fecha de Auditoría:** 13 de Noviembre de 2026  
**Entorno de Inspección:** `c:\Users\oscar.robayo\Proyecto_planeacion`  
**Archivos Analizados:**
- `app/ui/ocupacion_ui.py` (845 líneas)
- `app/services/ocupacion_service.py` (1,373 líneas)
- `app/core/config_provider.py` (SSOT de configuración)
- `app/services/cedula_service.py` (Emisión física de cédulas térmicas)
**Modo:** 100% SOLO LECTURA (Sin modificaciones de código)

---

## 1. Propósito de Negocio y Evaluación de Nombre Ejecutivo

### A. Problema de Negocio S&OP que Resuelve
En la cadena florícola, el **Balance de Oferta y Demanda (Control 1.3)** proyecta cuántos tallos se venderán o cosecharán, pero el cultivo tiene una restricción física ineludible: **el suelo de los invernaderos**.

El módulo de **Capacidad y Ocupación** es el puente entre la demanda comercial y la factibilidad física agronómica:
1. **Modelado de Capacidad Física Instalada vs. Operativa:** Monitorea las **1,168 camas comerciales** ($64,878\text{ m}^2$) distribuidas en 6 bloques productivos, aislando las 48 camas del Bloque INV reservadas exclusivamente para Investigación y Desarrollo (I+D).
2. **Reconciliación Temporal (52 Semanas):** Cruza dinámicamente dos fuerzas biológicas:
   - *Decaimiento del Inventario Vivo:* Lotes sembrados actualmente en campo que van desocupando camas a medida que se cosechan (duración fenológica + 1 semana de descanso post-corte).
   - *Entrada de Nuevas Siembras:* Material vegetal programado desde el Plan de Enraizamiento y el Pedido MVA (+24 semanas) que reclama camas físicas en campo.
3. **Control de Picos de Saturación (Madres y San Valentín):** Identifica semanas de sobrecupo (donde el requerimiento superaría el 100% de la finca) y modela la nivelación quirúrgica para mantener la ocupación en la franja agronómica óptima (**85% a 95%**).
4. **Gestión de la Transición Física de Capacidad (Semana 202648):** Aplica la gobernanza de reducción programada de **48 camas** (6 naves en Bloques 01, 02 y 03: 16 camas / 2 naves por bloque), pasando de 1,168 a **1,120 camas comerciales** ($62,212\text{ m}^2$).
5. **Simulación de Paradas Programadas en Temporada Valle (Summer):** Durante las 17 semanas de verano, la demanda solo requiere ~750 a 790 camas. El módulo permite simular la concentración en bloques continuos (01, 02, 05, 06) y el apagado total de los Bloques 03 y 04 (416 camas / $23,899\text{ m}^2$) para mantenimiento profundo, ahorro de energía en fotoperíodo y solarización de suelos.
6. **Trazabilidad Física en Campo (Cédulas de Cama):** Genera e imprime las tarjetas físicas en rollo térmico continuo ($100 \times 55\text{ mm}$, 203 DPI) para identificar cada era en los bloques.

### B. Evaluación del Nombre Actual y Propuesta Ejecutiva
- **Nombre Actual:** `"Capacidad y Ocupación"`
- **Diagnóstico:** Es sobrio y directo, pero en el contexto florícola puede generar ambigüedad respecto a si se refiere a la capacidad de poscosecha, cuartos fríos o camas en campo. Además, en la navegación lateral del menú S&OP se beneficia de una mayor precisión ejecutiva.
- **Propuestas Ejecutivas:**
  1. **"Capacidad y Ocupación en Suelo S&OP"** *(Recomendado)*: Delimita con exactitud que el recurso analizado son las camas de cultivo en suelo, diferenciándolo del enraizamiento en bandejas y de la poscosecha.
  2. **"Capacidad y Ocupación de Finca"**: Alternativa concisa en lenguaje ciudadano.

---

## 2. Inventario de Pestañas, Filtros y Controles Interactivos

El módulo está estructurado actualmente en **5 pestañas principales (`st.tabs`)**:

```
[ Capacidad y Ocupación ]
  ├── 4 Tarjetas KPI Globales Fijas en Cabecera
  ├── Tab 1: Diagnóstico Físico Actual de Bloques
  ├── Tab 2: Curva de Ocupación 52 Semanas (Cruzada con Pedido)
  ├── Tab 3: Balanceo Estacional & Plan de Transición
  ├── Tab 4: Heatmap Espacial de Finca
  └── Tab 5: Cédulas de Cama (100×55 mm)
```

| Componente / Control | Tipo de Control UI | Parámetro que Modifica | Función de Backend que Invoca |
|---|---|---|---|
| **Carga de Datos Inicial** | Automático al abrir | Inicializa tablas relacionales y lee configuración | `inicializar_o_cargar_capacidad(db)`, `obtener_estado_ocupacion_actual(db)`, `get_config(db)` |
| **Tab 1: Botón Descargar Censo** | `st.download_button` | Exporta CSV del estado físico de los 6 bloques comerciales + INV | Lectura de `df_estado_actual` |
| **Tab 2: Escenario de Proyección** | `st.radio` (horizontal) | Modifica `modo_vista`: `"Plan Operativo Vigente"`, `"Plan Base (Referencia)"`, `"Comparativa de Planes"` | Filtra y mapea series en `df_52w` y `df_niv` provenientes de `calcular_ocupacion_semanal_52w(db)` y `aplicar_nivelacion_quirurgica_picos(db)` |
| **Tab 2: Selector de Bloque** | `st.selectbox` | Filtra por `"Todos los Bloques Comerciales (01-06)"`, bloques individuales (`01` a `06`) o `INV` | Segmenta `df_bloques_52w` y ajusta techos nominales/reducidos |
| **Tab 2: Checkbox Ocupación Total** | `st.checkbox` | Muestra/oculta la serie consolidada `"3. Ocupación Total en Suelo"` en Altair | Agrega `'Camas_Niveladas_OpB'` a `lineas_a_graficar` |
| **Tab 2: Expander Detalle 52w** | `st.expander` | Despliega tabla semana a semana con 11 columnas | Renderiza tabla detallada con `render_fiori_table_html` |
| **Tab 2: Botón Descargar Detalle** | `st.download_button` | Exporta CSV del detalle de 52 semanas | Exporta `df_tbl_display.to_csv()` |
| **Tab 3: Parámetros Estacionales** | Tarjetas informativas y bloques de texto | Informativo / Simulación estática de Summer (752 activas vs 416 descanso) | Consulta `kpis_nivelacion` de `aplicar_nivelacion_quirurgica_picos` |
| **Tab 4: Heatmap Espacial** | Gráfico Altair `mark_rect()` | Visualización estática Bloques vs. Semanas | Consume `df_bloques_52w` |
| **Tab 5: Filtro Bloque Cédulas** | `st.selectbox` | Filtra camas por bloque (`Todos`, `01`..`06`) | Filtra lista `todas_cedulas` |
| **Tab 5: Filtro Nave Cédulas** | `st.selectbox` | Filtra por nave específica | Filtra lista `todas_cedulas` |
| **Tab 5: Filtro Variedad Cédulas** | `st.selectbox` | Filtra por variedad cultivada | Filtra lista `todas_cedulas` |
| **Tab 5: Búsqueda Cama** | `st.text_input` | Búsqueda por texto (código concat o número de cama) | Búsqueda `in c['concat']` |
| **Tab 5: Modo Fecha Siembra** | `st.radio` | Modifica `modo_fecha`: `"Todas las Fechas"`, `"Última Siembra (Reciente)"`, `"Rango Personalizado"` | Delimita fechas `f_desde` y `f_hasta` |
| **Tab 5: Rango Fecha Siembra** | `st.date_input` | Define intervalo exacto de fechas | Ajusta `f_desde`, `f_hasta` |
| **Tab 5: Botón Impresión Directa** | Componente HTML / JS | Envía comando de impresión térmica directo al navegador | `render_boton_impresion_directa(cedulas_filtradas)` |
| **Tab 5: Botón Guardar PDF** | `st.download_button` | Genera archivo PDF vectorial 100x55 mm a 203 DPI | `generar_pdf_cedulas_rollo(cedulas_filtradas)` |
| **Tab 5: Botón Excel Cédulas** | `st.download_button` | Exporta relación completa de camas e hitos fenológicos en XLSX | `openpyxl` sobre `df_exp_ced` |
| **Tab 5: Selector Cama Previa** | `st.selectbox` | Selecciona qué cama visualizar en el mockup visual | Alimenta `generar_cedula_html_card(cedula)` |

---

## 3. Radiografía de Tarjetas KPI y Fórmulas Matemáticas Exactas

El módulo calcula y presenta dos niveles de tarjetas KPI:

### A. 4 Tarjetas KPI Globales de Cabecera (Fijas sobre las pestañas)

```
┌─────────────────────────┬─────────────────────────┬─────────────────────────┬─────────────────────────┐
│     ÁREA PRODUCTIVA     │   CAPACIDAD Y LIBRES    │   OCUPACIÓN EN SUELO    │   ROTACIÓN Y CICLOS     │
│       64,878 m²         │       1,168 camas       │        838 camas        │       3.5 ciclos        │
│    Badge: 71.8% uso     │   Badge: 1,168 Camas    │  Badge: 71.8% Ocupado   │   Badge: Meta 265 t/m²  │
│  Libres: 18,290 m²      │    Disponibles: 330     │   1,093 lotes (255 MV)  │   Duración: ~14.9 sem   │
└─────────────────────────┴─────────────────────────┴─────────────────────────┴─────────────────────────┘
```

1. **Área Productiva:**
   - **Valor:** $\text{Área Comercial Total (m}^2\text{)} = \sum_{b \in \text{Comerciales}} \text{Area\_Productiva\_m2}(b) = 64,878.0\text{ m}^2$ (antes de W48) o $62,212.0\text{ m}^2$ (post W48).
   - **Badge:** $\text{\% Uso de Área} = \frac{\sum \text{Area\_Ocupada\_m2}}{\sum \text{Area\_Productiva\_m2}} \times 100$.
   - **Subtexto:** $\text{Área Libre} = \text{Área Comercial Total} - \text{Área Ocupada}$.
   - **Fuente:** `obtener_estado_ocupacion_actual(db)` cruzado con `Planos sección.csv`.

2. **Capacidad y Libres:**
   - **Valor:** $\text{Camas Comerciales Totales} = \sum_{b \in \text{Comerciales}} \text{Camas\_Capacidad}(b) = 1,168\text{ camas}$.
   - **Badge:** $1,168\text{ Camas}$.
   - **Subtexto:** $\text{Camas Libres Hoy} = \sum \text{Camas\_Libres\_Hoy}$ + Desglose de bloques con disponibilidad (ej. `B01 (15), B04 (28)...`).
   - **Regla:** Excluye formalmente las 48 camas del Bloque INV.

3. **Ocupación en Suelo:**
   - **Valor:** $\text{Camas Ocupadas Hoy} = \sum_{b \in \text{Comerciales}} \text{Camas\_Ocupadas\_Hoy}$.
   - **Badge:** $\text{Ocupación (\%) } = \frac{\text{Camas Ocupadas Hoy}}{\text{Camas Comerciales Totales}} \times 100$.
   - **Semáforo:** 
     - $< 85.0\%$: Azul corporativo (`#0057D2`) — Subocupación.
     - $85.0\% - 95.0\%$: Verde esmeralda (`#047857`) — Rango Óptimo S&OP.
     - $> 95.0\%$: Ámbar alerta (`#D97706`) — Riesgo de saturación.
   - **Subtexto:** Lotes sembrados activos y camas multivariedad (compartidas por 2+ variedades).

4. **Rotación y Ciclos:**
   - **Valor:** `sede_info.ciclos_anuales_promedio` $= 3.5\text{ ciclos/año}$.
   - **Badge:** $\text{Meta: } 265\text{ tallos/m}^2/\text{año}$.
   - **Subtexto:** $\text{Duración Media} = \frac{52.14}{3.5} \approx 14.9\text{ semanas/ciclo}$.

---

### B. 4 Tarjetas KPI en Pestaña 3 (Balanceo Estacional)

1. **Capacidad Nominal:** $1,168\text{ camas}$ comerciales instaladas.
2. **Pico Máximo Proyectado:** $\max(\text{Camas Niveladas OpB})$ a 52 semanas (tope de seguridad agronómica $= 1,168$).
3. **Ocupación Plena:** Conteo de semanas con utilización $> 85\%$ (ej. 42 semanas, $81\%$ del año).
4. **Capacidad Programada:** $1,120\text{ camas}$ post-transición (Semana 202648).

---

### C. Fórmulas Matemáticas de la Reducción en Semana 202648

| Variable | Valor Previo (Nominal) | Ajuste de Transición (W202648) | Valor Post-Transición |
|---|---|---|---|
| **Camas Comerciales** | $1,168.0\text{ camas}$ | $-48.0\text{ camas}$ | $1,120.0\text{ camas}$ |
| **Área Comercial (m²)** | $64,878.0\text{ m}^2$ | $-2,666.0\text{ m}^2$ | $62,212.0\text{ m}^2$ |
| **Bloque 01** | $240\text{ camas}$ (30 naves) | $-16\text{ camas}$ ($-2$ naves) | $224\text{ camas}$ (28 naves) |
| **Bloque 02** | $160\text{ camas}$ (27 naves) | $-16\text{ camas}$ ($-2$ naves) | $144\text{ camas}$ (25 naves) |
| **Bloque 03** | $184\text{ camas}$ (25 naves) | $-16\text{ camas}$ ($-2$ naves) | $168\text{ camas}$ (23 naves) |
| **Bloques 04, 05, 06** | $584\text{ camas}$ | $0$ (Sin afectación) | $584\text{ camas}$ |
| **Bloque INV (I+D)** | $48\text{ camas}$ (8 naves) | $0$ (Exclusivo I+D) | $48\text{ camas}$ (No comercial) |
| **Total Finca (con INV)**| $1,216.0\text{ camas}$ | $-48.0\text{ camas}$ | $1,168.0\text{ camas}$ |

- **Factor de Escala:** $\text{Factor} = \frac{1,120}{1,168} \approx 0.9589$.
- **Permanencia en Cama de Nuevas Siembras:**
  $$\text{Permanencia en Suelo} = \text{Semanas Fenológicas de Variedad} + 1\text{ semana de descanso post-corte}$$
  *(En promedio 14 a 15 semanas por lote siembra)*.
- **Densidad de Siembra:** $5,200\text{ esquejes por cama comercial standard}$ ($36\text{ m}^2$ netos $\rightarrow 144.4\text{ plantas/m}^2$ netos o $\sim 87.1\text{ plantas/m}^2$ brutos).

---

## 4. Radiografía de Gráficas y Tablas

### A. Gráficas

#### 1. Curva de Ocupación a 52 Semanas (Pestaña 2)
- **Motor Gráfico:** **Altair** (`alt.Chart`).
- **Ejes:**
  - Eje X: `Semana_Label` (S2646 a S2745, cronológico a 52 semanas).
  - Eje Y: `Camas Ocupadas en Suelo` (Escala 0 a $1,168 \times 1.15 \approx 1,343$ camas).
- **Series:**
  - *Inventario Vivo en Suelo (Lotes Actuales):* Línea gris grafito `#334155` con puntos.
  - *Siembras Proyectadas (Enraizamiento/Pedido):* Línea azul `#3B82F6` con puntos.
  - *Ocupación Total en Suelo (Vivo + Siembras Niveladas):* Línea púrpura `#7C3AED` con puntos.
- **Líneas de Referencia Fijas:**
  - *Techo Capacidad Nominal (1,168 camas):* Línea discontinua roja `#DC2626` (strokeDash=[6, 4]).
  - *Techo Capacidad Programada (1,120 camas):* Línea discontinua naranja `#EA580C` (strokeDash=[4, 4]).
  - *Franja Óptima (85% a 95%):* Rectángulo translúcido verde esmeralda `#059669` (opacidad 0.15).

#### 2. Heatmap Espacial de Finca (Pestaña 4)
- **Motor Gráfico:** **Altair** (`alt.Chart.mark_rect()`).
- **Ejes:**
  - Eje X: `Semana_Label` (52 semanas).
  - Eje Y: Bloque (`INV`, `01`, `02`, `03`, `04`, `05`, `06`).
- **Codificación de Color:**
  - Escala continua `greens` $[0, 100\%]$.
  - Verde oscuro = Bloque lleno (85%-100%).
  - Verde claro/blanco = Camas libres para programar siembras.

---

### B. Tablas

| Tabla | Ubicación | Columnas Clave | Semáforos / Estilos |
|---|---|---|---|
| **Censo Físico por Bloque** | Pestaña 1 | Bloque, Uso, Naves, Capacidad (Camas), Camas Ocupadas, Camas Libres, Ocupación (%), Lotes Sembrados, Camas Multivariedad, Área Productiva, Área Ocupada, Área Libre | Barra de progreso en `Ocupación (%)`. Fila `TOTAL GENERAL` al pie. Altura: `max-height="440px"`. |
| **Detalle Semana a Semana (52w)** | Pestaña 2 (Expander) | Semana Ops, Temporada/Etapa, Siembra (Camas), Siembra (Esquejes), Camas Vivo en Suelo, Camas Siembras Proy., Camas Total en Suelo, Ocup. Vigente (%), Camas Plan Base, Diferencia Camas, Diferencia Esquejes | Resaltado semafórico en Diferencia Camas (`highlight_dif=True`). Altura: `max-height="400px"`. |
| **Listado de Camas Filtradas** | Pestaña 5 | Concat, Bloque, Nave, Lado, Cama, Variedad, F. Siembra, Sem. Siembra, Sem. Pico, Temporada | Tabla Fiori interactiva (`max_height="320px"`). |
| **Cédula Térmica 100×55 mm** | Pestaña 5 (Mockup) | Código Concat, Variedad, Bloque/Nave/Cama, Plantas, Fecha Siembra, Sem. Pico, Temporada | Renderizado HTML fiel monocromático en relación 1:1 vectorial para rollo térmico. |

---

## 5. Diagnóstico de Ruido Visual, Redundancias o Inconsistencias

Al auditar la interfaz y su lógica frente a las reglas de negocio y los estándares consolidados en los Controles 1.1, 1.2 y 1.3, se detectan **6 oportunidades críticas de mejora**:

### 1. Disparidad de Motor Gráfico (Altair vs. Plotly)
- **Problema:** Los Módulos 1, 2 y 3 utilizan Plotly con la plantilla corporativa `sop_mineral`, leyenda interactiva superior izquierda y renderizado vectorial de alta fidelidad. El Módulo 4 utiliza **Altair**, lo cual genera:
  - Tooltips con tipografía diferente a la de SAP Fiori.
  - Leyendas estáticas en la parte superior sin capacidad de encender/apagar series interactivamente al hacer clic.
  - Incompatibilidad con los estándares de control de zoom y exportación SVG/PNG de Plotly.
- **Acción requerida en optimización:** Migrar las gráficas de Pestaña 2 (Curva de Ocupación 52 semanas) y Pestaña 4 (Heatmap) a **Plotly nativo** con plantilla `sop_mineral`.

### 2. Paleta Cromática Saturada y Fuera de Estándar
- **Problema:** La curva de Altair usa púrpura brillante (`#7C3AED`) para la ocupación total, azul eléctrico (`#3B82F6`) para siembras y rojo chillón (`#DC2626`).
- **Acción requerida:** Adoptar la paleta oficial S&OP:
  - *Inventario Vivo en Suelo:* `#0F766E` (Verde mineral oscuro S&OP, coherente con Tramo 1).
  - *Siembras Proyectadas:* `#B45309` (Cobre ámbar, coherente con Tramo 2 Enraizamiento).
  - *Ocupación Total en Suelo:* `#1E40AF` (Azul zafiro corporativo).
  - *Techo Físico (1,168 camas):* `#0F172A` (Grafito profundo con línea punteada).
  - *Techo Reducido (1,120 camas):* `#D97706` (Ámbar suave con guiones).

### 3. Asimetría en la Ubicación de Botones de Descarga CSV (Toolbar Fiori)
- **Problema:** En Pestaña 1 y Pestaña 2 los botones de descarga CSV están en filas separadas (`col_d_csv1, col_d_csv2 = st.columns([3, 1])`), consumiendo entre 45px y 55px verticales.
- **Acción requerida:** Alinear al estándar SAP Fiori Table Toolbar: colocar el título a la izquierda y el botón de descarga `"Descargar CSV"` a la derecha en la misma fila superior (`st.columns([4, 1])`), reduciendo el scroll vertical.

### 4. Tabla Clave Enterrada en un Expander (Pestaña 2)
- **Problema:** En la Pestaña 2, la tabla `"Detalle Semana a Semana (52 Semanas)"` está colapsada dentro de un `st.expander` debajo de la gráfica. Esto obliga al planeador a abrir el expander y luego navegar una tabla pesada mientras la gráfica se desplaza fuera de vista.
- **Acción requerida:** Reestructurar en una pestaña dedicada o en una vista integrada con la curva para análisis directo.

### 5. Bloques de Texto Didácticos Masivos (Sobrecarga de Scroll)
- **Problema:** En Pestaña 1, Pestaña 2 y Pestaña 3 existen bloques informativos extensos (`st.info(...)`, `st.container(border=True)`) con explicaciones de 15 a 20 líneas de texto estático que roban más de 300px verticales.
- **Acción requerida:** Trasladar las explicaciones metodológicas (cadena agronómica, regla de Summer y ventana congelada) a los parámetros `help="..."` de los títulos y tarjetas KPI, o compactarlos en un formato colapsable discreto.

### 6. Ubicación de la Herramienta de Cédulas de Cama (Pestaña 5)
- **Problema:** La Pestaña 5 ("Cédulas de Cama") no es una vista analítica de capacidad S&OP, sino una utilidad operativa física de impresión de etiquetas para poscosecha/campo. Ocupa 230 líneas de interfaz en el módulo táctico.
- **Acción requerida:** Mantenerla funcional pero con interfaz compacta, o evaluar su unificación con herramientas operativas de campo.

---

## 6. Conclusión y Recomendación para la Optimización del Control 1.4

El backend de `ocupacion_service.py` es **robusto, preciso y matemáticamente consistente** con respecto a las 1,168 camas nominales, las 1,120 camas post-reducción, la exclusión de las 48 camas de I+D y la simulación de verano.

La intervención del **Control 1.4** debe focalizarse en la **capa visual (`ocupacion_ui.py`)**:
1. Migrar la Curva de 52 Semanas y el Heatmap de Altair a **Plotly nativo `sop_mineral`**.
2. Estandarizar la cabecera de tablas con el **SAP Fiori Table Toolbar** (`st.columns([4, 1])`).
3. Limpiar los bloques de texto estáticos para lograr **Zero-Scroll** en las pestañas principales.
4. Aplicar el estándar **IBCS** en las tablas semanales fijando la primera columna de Bloque/Semana y la columna de Totales.
