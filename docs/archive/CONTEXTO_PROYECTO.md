# Contexto, Arquitectura y Estado Integral: Plataforma S&OP Florícola

> **Memoria Institucional y Documentación Maestra del Proyecto**  
> *Plataforma Integrada de Planeación de Demanda, Capacidad, Propagación y Campo*  
> **Última Actualización:** 2026-11-05 | **Estándar Visual:** SAP Fiori Horizon UI  
> **Estado Técnico:** 9 Módulos Operativos Esbeltos (0 Runtime Exceptions, 0 Pyflakes Warnings)

---

## 1. Resumen y Propósito Estratégico

La plataforma automatiza el ciclo integral de **Sales & Operations Planning (S&OP)** para la operación florícola, sustituyendo sistemas heterogéneos y macros pesadas de Excel (`Analitica_Planeacion_2.0.xlsm`) por un ecosistema web centralizado, modular y robusto desarrollado en **Python con Streamlit** (`app/ui/main_ui.py`), respaldado por **SQLAlchemy / SQLite** (`data/planeacion.db`) y archivos de sincronización atómica.

El sistema garantiza:
1. **Coherencia Matemática Plurianual:** Unificación entre inventario vivo en suelo, ejecución real en propagación y pedidos comerciales de material vegetal sin vacíos de proyección.
2. **Experiencia de Usuario Institucional:** Adopción total del **Sistema de Diseño SAP Fiori Horizon**, con bandas de estado ejecutivas Fiori de ancho completo (`render_fiori_status_band`), lenguaje 100% ciudadano y tablas corporativas interactivas (`render_fiori_table_html`).
3. **Flujo Esbelto y Trazabilidad Biológica:** Integración natural del flujo de propagación y campo: Enraizamiento ($W$) entrega directamente el Plano Oficial de Trasplante a Campo ($W+3$) con descargas PDF/Excel en un solo módulo, evitando digitación manual duplicada de camas que ya gestiona el ERP central (WebFlowers).

---

## 2. Mapa Arquitectónico de los 9 Módulos

```mermaid
flowchart TD
    M1["1. 🏠 Tablero General<br/>(Dashboard Ejecutivo)"] --> M2["2. 📈 Proyección Cosecha<br/>(ForeCast 3 Tramos)"]
    M1 --> M5["5. 🏗️ Ocupación<br/>(Censo y 52 Semanas)"]
    
    M4["4. 📋 Plan Maestro (MVA)<br/>(Actas INV y Mix Comercial)"] --> M6["6. 🌱 Pedido Esquejes<br/>(Abastecimiento Propagación)"]
    M6 --> M7["7. 🌿 Plan Enraizamiento y Entrega a Campo<br/>(Recepción, Clavado y Plano Trasplante W+3)"]
    
    M2 --> M3["3. 📅 Corte Diario<br/>(Calendario y Jornadas)"]
    M7 --> M8["8. 📊 Rendimiento e Histórico en Campo<br/>(Fenología y Rendimientos)"]
    M8 --> M9["9. 🎯 Ajuste y Precisión de Curvas<br/>(Optimización ML Segmentada)"]
    
    M1 -.->|Ingesta WebFlowers / Excel| M2
```

| # | Módulo | Archivo UI | Servicio Principal | Función Clave |
| :-: | :--- | :--- | :--- | :--- |
| **1** | **🏠 Tablero General** | `app/ui/main_ui.py` | `alertas_service.py` | KPIs consolidados, semáforo S&OP, ingesta directa de siembras reales de WebFlowers (`Siembra Actual (16).xlsx`) y sincronización atómica. |
| **2** | **📈 Proyección de Cosecha** | `app/ui/main_ui.py` | `mva_service.py`<br/>`forecast_service.py` | Curva S&OP continua en 3 tramos (Suelo + Ejecutado Real + Pedido Aprobado), sin baches en San Valentín. Descarga de plantillas de 13 y 52 semanas. |
| **3** | **📅 Corte Diario y Temporadas** | `app/ui/main_ui.py` | `produccion_service.py` | Distribución porcentual y asignación entera de tallos por día de la semana, respetando jornadas efectivas (46.5h) y festivos de Colombia. |
| **4** | **📋 Plan Maestro de Producción** | `app/ui/actas_ui.py` | `mva_service.py` | Configuración del mix comercial por flor/color según Actas del Comité INV y portafolio de variedades de prueba (Fast Track). |
| **5** | **🏗️ Ocupación** | `app/ui/ocupacion_ui.py` | `ocupacion_service.py` | Auditoría física de bloques (B01-B06 e INV) frente a `Planos sección.csv` (61,878 m²), balance estacional 52w y nivelación quirúrgica de picos. |
| **6** | **🌱 Pedido de Esquejes** | `app/ui/pedido_ui.py` | `mva_service.py`<br/>`ocupacion_service.py` | Generación y exportación de requerimientos de esquejes a proveedores externos a +24 semanas con estándar institucional único de 5,200 esquejes/cama y consulta directa a SQLite. |
| **7** | **🌿 Plan de Enraizamiento y Entrega a Campo** | `app/ui/enraizamiento_ui.py` | `enraizamiento_service.py`<br/>`siembra_service.py` | Flujo guiado en 5 pasos: 1. Recepción e inventario en frío, 2. Plano de clavado, 3. Registro de ejecutado real, 4. **Plano de Trasplante a Campo ($W+3$)** con emisión de PDF 1 pág y Excel, 5. Histórico y auditoría. |
| **8** | **📊 Rendimiento e Histórico** | `app/ui/curvas_ui.py` | `forecast_service.py` | Análisis de curvas de extracción real ($C_1$ a $C_{15}$), porcentajes de aprovechamiento histórico y simulación por tipo de flor. |
| **9** | **🎯 Ajuste y Precisión** | `app/ui/accuracy_ui.py` | `calibracion_service.py` | Ingesta de reportes PER4 de Webflowers (`ReporteEstimadosVSRecepcion.xls`), grilla de 2,000 simulaciones y optimización segmentada por flor ($\alpha$ y ciclos). |

---

## 3. Principios de Diseño y Reglas Técnicas Invariables

### A. Estándar Visual SAP Fiori Horizon UI
- **Tarjetas Superiores Ejecutivas:** Altura fija obligatoria de **122px** (`min-height: 122px; height: 122px`), diseño flex vertical en 3 niveles (Título + Badge, Métrica Principal Grande con unidad atenuada, Barra de progreso institucional y footer descriptivo).
- **Tablas Ejecutivas (`render_fiori_table_html`):** Encabezados fijados (sticky) con fondo gris suave (`#F1F5F9`), alineación monospace a la derecha para valores numéricos, filas `TOTAL GENERAL` reforzadas en negrita `800`/`900` al pie de la tabla.
- **Lenguaje 100% Ciudadano:** Eliminación estricta de tecnicismos informáticos en títulos, alertas y botones (`Dataframe`, `NaN`, `Null`, `Pipeline`, `Array`, etc.).

### B. Consistencia Matemática y Agronómica
1. **Curva Continua de 3 Tramos (Anti-Baches):**
   - Tramo 1 ($\le \text{Semana Actual}$): Inventario vivo en suelo registrado en base de datos.
   - Tramo 2 ($> \text{Semana Actual}$ hasta límite de propagación $\le \text{W}43$): Lotes efectivamente clavados en enraizamiento.
   - Tramo 3 ($> \text{W}43$): Pedido maestro de material vegetal aprobado (`Plan_Aprobado_Detallado.csv`).
   - Esta continuidad elimina el agujero artificial del 50% en las semanas de San Valentín 202701 a 202705.
2. **Capacidad y Arquitectura de Camas en Campo (2 Niveles):**
   - **Nivel 1 (Macro S&OP y Contrapropuesta):** Utiliza el **Promedio Ponderado Físico Real de la Finca** ($53.26\text{ m}^2 \times 87.1\text{ pl/m}^2 = \mathbf{4,639\text{ plantas útiles por cama}}$ / $\mathbf{4,871\text{ esquejes}}$ con 5.0% buffer de propagación), eliminando distorsiones y manteniendo la proyección en el centro de la banda de cumplimiento ($95\% - 110\%$).
   - **Nivel 2 (Micro Operativo en Campo - Módulo 8):** Al asignar el bloque libre para trasplante, se aplica la capacidad geométrica instalada de cada sección (desde $4,296\text{ pl/cama}$ en los Bloques 05 y 06 con camas de $49\text{ m}^2$, hasta $5,004\text{ pl/cama}$ en el Bloque 03 con camas de $57.5\text{ m}^2$).
   - El rendimiento estándar de mano de obra en trasplante a campo es de **1,700 plántulas por hora-hombre** (parametrizable por el usuario).
3. **Asignación Dinámica de Bloques:**
   - La asignación de camas a sembrar no es teórica ni estática; consulta en vivo `calcular_ocupacion_semanal_52w(db)` para dirigir los lotes a los bloques con camas libres reales de rotación (ej. Bloque 06 y Bloque 03).
4. **Trazabilidad y Bloqueo Operativo (W-3):**
   - El plano de siembra de una semana $S$ requiere obligatoriamente que la semana de enraizamiento origen $S - 3$ cuente con su registro de **Ejecución Real de Clavado**. No se simula ejecución al 100% si no hubo clavado físico.
5. **Cadena Logística y Fenológica del Material Vegetal (Cronología 3 Hitos):**
   - **Hito 1 — Recepción física en finca (Cuarto Frío):** Semana $\mathbf{S_{\text{recepción}} = S_{\text{siembra}} - 4\text{ semanas}}$. El esqueje arriba del proveedor y permanece **1 semana** en cámara de frío aclimatando. Utilizado directamente por Compras para emitir órdenes a breeders.
   - **Hito 2 — Enraizamiento en bancos (Propagación):** Semana $\mathbf{S_{\text{enraizamiento}} = S_{\text{siembra}} - 3\text{ semanas}}$. Permanece **3 semanas exactas (21 días)** en bandejas de 112 cavidades bajo nebulización. Utilizado por la nave de propagación.
   - **Hito 3 — Trasplante a campo (Operación Agrícola):** Semana $\mathbf{S_{\text{siembra}}}$. Plántula enraizada sembrada en suelo. Utilizado por agronomía y cuadrillas.
   - **Permanencia total en finca antes de campo:** **4 semanas exactas** (1 sem cuarto frío + 3 sem banco). El Plan Detallado (`plan_aprobado_detallado` y `Plan_Aprobado_Detallado.csv`) registra de forma explícita las 3 semanas de la cadena para eliminar ambigüedades operativas.
   - **Gobernanza de Abastecimiento de Esquejes (Estándar Fijo Único e Idempotencia):**
     * **Estándar Único de Abastecimiento:** **5,200 esquejes por cama** en todas las ventanas de pedido (Regular en Firme, Extemporáneos y Cancelaciones). Este estándar cubre de forma garantizada las pérdidas fitosanitarias, descarte de propagación, mermas de transporte y asegura que ninguna cama en campo quede corta de plántulas.
     * **Fuente Única de Verdad (SQLite First):** El módulo de Pedido consulta directamente las tablas SQLite `plan_aprobado` y `plan_aprobado_detallado`, eliminando bloqueos de archivos CSV.
     * **Piso Mínimo Garantizado:** 100% del Plan Comercial Aprobado (cubierto mediante Pedidos Extemporáneos).
     * **Techo Máximo Permitido:** 115% del Plan Comercial Aprobado ($Plan \times 1.15$). Todo excedente neto que supere el 115% a nivel de Grupo Color se cancela oportunamente protegiendo siempre el 100% del Plan.
     * **Mapeo de Sincronización:** La sincronización de `plan_aprobado_detallado` mapea atómicamente la columna `semana_recepcion`.
   - **Gobernanza del Plan de Enraizamiento (Módulo 7 - SQLite First y Aislamiento):**
     * **Fuente Primaria Relacional (SQLite First):** Las funciones `obtener_semanas_enraizamiento_disponibles`, `generar_plano_enraizamiento_semanal` y `obtener_datos_comparativos_enraizamiento_y_camas` leen directamente de SQLite (`plan_aprobado_detallado`) a través de `obtener_plan_aprobado_detallado_df(db)` en memoria WAL (<5 ms), manteniendo al CSV como fallback secundario.
     * **Regla Agronómica de Cama Completa:** Toda compensación en cuarto frío se modula en múltiplos de media cama ($\ge 2,600$ esquejes) o cama completa ($5,200$ esquejes). Déficits inferiores a media cama devuelven $0$ esquejes transferidos porque se absorben con la densidad en campo, impidiendo fraccionar camas con micro-lotes de variedades mezcladas.
     * **Aislamiento Cromático Absoluto:** Las transferencias de compensación están herméticamente restringidas al mismo Grupo Color. Faltantes de colores no cubiertos se reprograman ($+1w$) sin violar la barrera de color.
     * **Bloqueo Operativo Invulnerable $W-3 \rightarrow W$:** El módulo de siembra en campo (`siembra_service.py`) valida físicamente que la semana $S-3$ tenga registros reales de clavado en propagación con bandejas reales $> 0$; en caso contrario, bloquea la emisión del plano impidiendo programar en suelo material vegetal no producido.
6. **Redistribución Automática del Plan y Pedidos por Cambio de MVA:**
   - Los cambios en la matriz de participación varietal (`distribucion_mva`) no requieren un nuevo archivo de demanda comercial externa.
   - El sistema ejecuta `redistribuir_plan_produccion_con_mva(db)` preservando el histórico pasado previo (< semana actual) y redistribuyendo el volumen acordado de cada Flor/Color entre las variedades según los nuevos porcentajes.
   - Actualiza atómicamente `Plan_Aprobado.csv` y `Plan_Aprobado_Detallado.csv`, y sincroniza los pedidos en firme ($\ge 24$ semanas) en `PedidoConsolidado_master.xlsx`.
   - **Blindaje de Idempotencia y Calidad de Datos en MVA:**
     * Restricción única relacional `UniqueConstraint('finca', 'temporada', 'flor', 'color', 'variedad_nombre')` en SQLite para prevenir registros duplicados.
     * Redondeo estricto a 4 decimales (`round(p, 4)`) eliminando residuos de coma flotante.
     * Creador de nuevas temporadas MVA en interfaz (`actas_ui.py`) con clonación de estructura base.
     * Inicialización biológica obligatoria (`dia_inicio=77`, `dia_pico=84`, curvas $C_1=0.40, C_2=0.60$) para cualquier nueva variedad creada desde Actas.

---

## 4. Estructura de Datos y Persistencia

- **Base de Datos Local:** `data/planeacion.db` (SQLite)
  - `variedades`: Catálogo maestro fenológico (514 variedades, días a inicio, días a pico, curvas $C_1..C_{15}$).
  - `ubicaciones`: Censo físico de bloques, naves, lados y camas (1,085 ubicaciones).
  - `siembras`: Inventario vivo de lotes en suelo (885 ciclos registrados).
  - `capacidad_bloques`: Dimensionamiento físico de bloques (B01 a B06 e Invernadero) conforme a `Planos sección.csv`.
  - `distribucion_mva` y `fast_track_mva`: Matrices de mezcla comercial aprobadas.
- **Archivos de Sincronización y Configuración:**
  - `Plan_Aprobado.csv`: Meta comercial aprobada de la empresa (protegida contra alteraciones).
  - `Plan_Aprobado_Detallado.csv`: Requerimiento desglosado a nivel de lote/variedad derivado de `PedidoConsolidado_master.xlsx`.
  - `Ejecucion_Real_Enraizamiento.csv`: Bitácora histórica y vigente de bandejas clavadas en propagación.
  - `Ejecucion_Real_Siembra.csv`: Bitácora de trasplantes reales en campo, bloques receptores y porcentaje de merma.
  - `Ejecucion_Real_Siembra_Detalle.csv`: Bitácora detallada cama por cama con parámetros físicos para WebFlowers.
  - `informacion_camas.csv`: Catálogo físico y geométrico de las 1,152 camas de la finca (cortinas, líneas totales y ratio líneas/cortina).
  - `Estructura.xlsx`: Plantilla oficial de WebFlowers RPA para la emisión automática de archivos `Siembras_CH_*.xlsx`.
  - `config_temporadas.json` y `config_capacidad.json`: Parámetros atemporales configurables por el usuario.
  - `parametros_calibrados.json`: Parámetros biológicos calibrados ($\alpha$, número de ciclos) segmentados por tipo de flor.

---

## 5. Calidad de Código y Validación Continua

- **Verificación Estática:** `python -m pyflakes app/` ejecuta con **0 advertencias** (código 100% limpio).
- **Suite de Integración Automatizada:** `python scratch/run_apptest_all_modules.py` verifica los 10 módulos en entorno headless con `streamlit.testing.v1.AppTest`, certificando **0 excepciones en tiempo de ejecución**.
- **Suite de Regresión Lógica:** `python scratch/test_auditoria_completa.py` valida la coherencia matemática y fenológica de extremo a extremo.

---

## Instrucción para el Asistente en Próximas Sesiones:
Al retomar el proyecto el lunes:
1. Revisa este documento y verifica que el servidor Streamlit esté activo en el puerto 8501 (`python -m streamlit run app/ui/main_ui.py --server.port 8501 --server.headless true`).
2. Mantén intactos los principios de lenguaje 100% ciudadano, las mini-tarjetas Fiori Horizon de ~56px en módulos esbeltos y el estándar de tablas `render_fiori_table_html`.
3. El próximo módulo en la hoja de ruta de modernización y auditoría es **Módulo 9: 🎯 Ajuste y Precisión de Curvas (Calibración Fenológica y Aprobación)** (`app/ui/accuracy_ui.py` y `app/services/calibracion_service.py`).
