# Auditoría Técnica del Núcleo Predictivo S&OP — Fase 4.0 (Etapa 4)
## Diagnóstico de Fenología, Desplazamiento Climático (GDD) y Validación Rolling-Origin

**Empresa:** Jardines de Chía S.A.S.  
**Módulo Auditado:** M02 — Precisión y Calibración S&OP  
**Autor:** Antigravity Agent (Google DeepMind)  
**Fecha:** 20 de Noviembre de 2026  
**Tipo de Auditoría:** Diagnóstica de Solo Lectura (Inspección de Código y Base de Datos SQLite)  
**Estado:** Concluida con Hallazgos Críticos Identificados  

---

### 1. Mapeo del Flujo Fenológico y Climático Actual

Se auditaron los servicios y repositorios de `app/services/` y `app/repositories/`:
- [clima_service.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/services/clima_service.py)
- [forecast_service.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/services/forecast_service.py)
- [curvas_service.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/services/curvas_service.py)
- [mva_service.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/services/mva_service.py)
- [calibracion_service.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/services/calibracion_service.py)
- [ml_forecast_service.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/services/ml_forecast_service.py)

#### 1.1 Cálculo de Grados-Día de Desarrollo (GDD) y Agroclima
- **Ubicación en código:** [app/services/clima_service.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/services/clima_service.py#L53-L55) y [L183-L205](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/services/clima_service.py#L183-L205).
- **Temperatura Base ($T_{\text{base}}$):** Configurada en `10.0 °C` por defecto (`operacion_gobernanza_config.temp_base_gdd`, leída dinámicamente en L53).
- **Fórmulas Exactas en Ejecución:**
  $$\begin{aligned}
  T_{\text{med}} &= \frac{T_{\text{max}} + T_{\text{min}}}{2} \\
  \text{GDD}_{\text{diario}} &= \max\left(0.0, \, T_{\text{med}} - T_{\text{base}}\right) \\
  \text{Amplitud Térmica} &= \max\left(0.0, \, T_{\text{max}} - T_{\text{min}}\right) \\
  \text{GDD}_{\text{semanal}} &= \sum_{d \in \text{semana\_iso}} \text{GDD}_{\text{diario}}
  \end{aligned}$$
- **Variables Agroclimáticas Registradas en `clima_diario_sede`:** `gdd_base`, `radiacion_mj` ($\text{MJ/m}^2$), `precipitacion_mm` ($\text{mm}$), `humedad_relativa` ($\%$) y `amplitud_termica` ($^\circ\text{C}$).

#### 1.2 Curvas Fenológicas Base por Variedad y Tipo de Flor
- **Ubicación en código:** [app/services/forecast_service.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/services/forecast_service.py#L128-L188).
- **Estructura:** Curva empírica de 15 cortes diarios ($c_1, c_2, \dots, c_{15}$) más un indicador de `dia_inicio` (días desde la siembra hasta el inicio de la cosecha).
- **Mecanismo de Calibración:** Ponderación exponencial ($\alpha$) entre el histórico global de la variedad y los últimos $N$ ciclos de cultivo:
  $$\begin{aligned}
  \text{aprov}_{\text{suav}} &= \alpha \cdot \text{aprov}_{N} + (1 - \alpha) \cdot \text{aprov}_{\text{hist}} \\
  \text{dia\_inicio}_{\text{suav}} &= \operatorname{round}\left(\alpha \cdot \text{dia\_inicio}_{N} + (1 - \alpha) \cdot \text{dia\_inicio}_{\text{hist}}\right) \\
  c_{i,\text{suav}} &= \alpha \cdot c_{i,N} + (1 - \alpha) \cdot c_{i,\text{hist}} \quad \forall i \in \{1, \dots, 15\}
  \end{aligned}$$

#### 1.3 Proyección Biológica Semanal en Suelo
- **Ubicación en código:** [app/services/mva_service.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/services/mva_service.py#L938-L953).
- **Cálculo de Fechas de Cosecha:**
  $$\begin{aligned}
  f_{\text{ini}} &= \text{fecha\_siembra} + \Delta t(\text{dia\_inicio}_{\text{suav}}) \\
  f_{\text{corte}, i} &= f_{\text{ini}} + \Delta t(i - 1) \quad (i=1..15) \\
  \text{sem\_corte} &= \operatorname{isocalendar}(f_{\text{corte}, i}) \\
  \text{tallos}_{i} &= \text{plantas\_sembradas} \times c_{i,\text{suav}}
  \end{aligned}$$
- **Hallazgo Crítico:** La proyección biológica se rige **exclusivamente por días calendario fijos**. No existe una función de acumulación de Grados-Día en la proyección biológica base.

#### 1.4 Modelo Híbrido ML (`HistGradientBoostingRegressor`)
- **Ubicación en código:** [app/services/ml_forecast_service.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/services/ml_forecast_service.py#L221-L308).
- **Manejo del Clima:** `gdd_semanal`, `gdd_semanal_lag1`, `gdd_semanal_lag2`, radiación solar, lluvia y humedad ingresan como **características explicativas (features tabulares)** a un ensamble de árboles con pérdida Poisson (`HistGradientBoostingRegressor`).
- **Ajuste:** El modelo ML ajusta el volumen predicho semanal ($\hat{y}_{\text{ML}}$), pero **no adelanta ni atrasa la ventana de corte de manera termofisiológica**.
- **Diferenciación de Fases:** Actualmente **NO** se diferencia fase vegetativa de fase reproductiva (inducción fotoperiódica / días cortos) en el motor de proyección.

---

### 2. Diagnóstico de Datos Históricos en `data/planeacion.db`

Se ejecutaron consultas de solo lectura sobre la base de datos de producción SQLite (`data/planeacion.db`):

| Tabla SQLite | Registros | Cobertura Temporal | Detalle y Completitud |
|---|---|---|---|
| `clima_diario_sede` (HISTORICO) | 568 días | `2025-05-01` a `2026-11-19` (`S202518` a `S202647`) | 82 semanas ISO completas. GDD promedio: `4.31 GDD/día` ($T_{\text{base}}=10^\circ\text{C}$). Total acumulado: `2,446.5 GDD`. |
| `clima_diario_sede` (PRONOSTICO) | 16 días | `2026-11-20` a `2026-12-05` (`S202647` a `S202649`) | 3 semanas ISO futuras. GDD promedio: `5.69 GDD/día`. |
| `ciclos_piloto` | 95 camas | `2024-01-16` a `2024-08-30` | 95 camas cerradas (`Cosechado`). Contiene `fecha_siembra`, `fecha_desbotone` y `fecha_inicio_produccion`. |
| `ciclos_piloto_cortes` | 1,425 cortes | 15 cortes exactos por ciclo ($95 \times 15$) | Curvas reales de corte por cama comercial. |
| `historico_curvas` | 1,045 curvas | `2024-01-16` a `2026-08-22` (83 variedades) | **1,044 de las 1,045 curvas (99.9%)** tienen `fecha_desbotone` (inicio días cortos) y `fecha_inicio_produccion`. |
| `recepcion_diaria_poscosecha` | 17,315 filas | `2025-05-01` a `2026-11-19` (`S202518` a `S202647`) | 82 semanas ISO continuas, 78 variedades activas, `26,193,129` tallos recepcionados. |
| `datalake_ejecuciones` | 3,531 filas | Múltiples semanas | 218 combinaciones `(semana, variedad)` con `estimado_proyectado > 0`. |

#### Diagnóstico del Cálculo de `WAPE Bio (16.0%)` vs `WAPE ML (15.1%)`:
1. **Esquema de Validación:** Actualmente se utiliza un **único corte temporal estricto (Holdout temporal fijo)** sobre las últimas 10 semanas históricas (`test_weeks = semanas_ordenadas[-10:]`).
2. **Ausencia de Rolling-Origin:** No existe una validación cruzada temporal iterativa (walk-forward / rolling-origin) que evalúe la precisión a lo largo de las distintas estaciones climáticas del año.
3. **Contaminación del Benchmark Biológico:**
   - En [ml_forecast_service.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/services/ml_forecast_service.py#L211-L219), cuando una variedad no cuenta con proyección previa en `datalake_ejecuciones` (ocurre en ~92% de los pares semana-variedad), se aplica un fallback sintético:
     $$\text{tallos\_biologico} = \text{tallos\_reales} \times \left(0.96 + 0.08 \cdot \sin(\text{woy})\right)$$
   - Esto artificialmente fuerza al WAPE Biológico alrededor del 16.0%, sesgando la comparación con el modelo ML.

---

### 3. Limitaciones y Sesgos Detectados en el Núcleo Actual

1. **Desacoplamiento Termofisiológico:**
   La proyección biológica proyecta fechas de cosecha usando un número rígido de días calendario (`dia_inicio`). Si una variedad requiere 680 GDD acumulados y una racha de calor acumula esa energía 5 días antes, el modelo biológico no desplaza la curva; el desfase temporal es forzado a absorberse en la capa ML como una "variación de volumen", lo cual genera un falso error de cantidad cuando en realidad es un error de fase/timing.
2. **Subutilización de la Fase Reproductiva (Días Cortos):**
   La base de datos tiene `1,044` registros con `fecha_desbotone` (inducción a floración), pero el código actual ignora esta división fisiológica clave (Fase Vegetativa vs Fase Reproductiva), tratando todo el ciclo como un único bloque plano.
3. **Fragilidad de Evaluación Puntual en Calibración:**
   En `calibracion_service.py`, la grilla de $\alpha$ y $N$ se calibra contra una **única semana objetivo**, haciendo que los parámetros óptimos sean hipersensibles a la atipicidad de esa semana puntual en lugar de un desempeño acumulado robusto.
4. **Fallback Sintético en Backtesting:**
   La falta de un cálculo biológico determinístico en el backtest (que recalcule el Tramo 1 para cada semana histórica) obliga a usar el fallback trigonométrico, desvirtuando la verdadera capacidad predictiva del modelo biológico.

---

### 4. Propuesta de Arquitectura para la Etapa 4

Para resolver de raíz estas limitaciones manteniendo **0 SQL en `app/ui/`** y **0 Streamlit en `app/services/` y `app/repositories/`**, se propone la siguiente arquitectura:

```mermaid
flowchart TD
    subgraph Data["1. Fuentes de Datos (SQLite)"]
        CL["clima_diario_sede<br/>(T_max, T_min, GDD, Rad)"]
        HC["historico_curvas & ciclos_piloto<br/>(Siembra, Desbotone, Cortes)"]
        RC["recepcion_diaria_poscosecha<br/>(Tallos Reales 82 Semanas)"]
    end

    subgraph Core["2. Núcleo Fenológico Desacoplado (app/services/fenologia_service.py)"]
        GDD_CALC["Acumulador Continuo GDD<br/>GDD_acum = Σ max(0, T_med - T_base)"]
        FASE_SPLIT["Separación Bifásica:<br/>Fase Veg (Siembra → Desbotone)<br/>Fase Rep (Desbotone → Cosecha)"]
        THERMAL_SHIFT["Desplazamiento Dinámico:<br/>Δdías = (GDD_acum - GDD_norm) / GDD_diario_ref<br/>Preservación de Área (Tallos Totales)"]
    end

    subgraph Backtest["3. Motor Rolling-Origin (app/services/calibracion_service.py)"]
        ROLL["Walk-Forward Validation<br/>Ventana Móvil H=4w y H=13w<br/>K cortes temporales sucesivos"]
        METRICS["WAPE, BIAS y MASE Reales<br/>(Bio Puro vs Bio+GDD vs Híbrido ML)<br/>Sin Fallback Sintético"]
    end

    subgraph UI["4. Visualización Ejecutiva (app/ui/accuracy_ui.py)"]
        M02_VIEW["Curva Fenológica Dinámica<br/>Histograma de Adelanto/Atraso (Días)<br/>Tabla de Precisión por Ventana Temporal"]
    end

    CL --> GDD_CALC
    HC --> FASE_SPLIT
    GDD_CALC --> THERMAL_SHIFT
    FASE_SPLIT --> THERMAL_SHIFT
    THERMAL_SHIFT --> ROLL
    RC --> ROLL
    ROLL --> METRICS
    METRICS --> M02_VIEW
```

#### Componentes Clave a Implementar en la Siguiente Etapa:
1. **`app/services/fenologia_service.py`:**
   - Función `calcular_requerimiento_gdd_variedad(variedad_id, db)`: extrae la integral térmica histórica para Fase Vegetativa y Fase Reproductiva.
   - Función `proyectar_curva_con_desplazamiento_gdd(siembra_id, fecha_siembra, clima_df, gdd_req)`: interpola la curva de corte desplazando el inicio y el pico en días continuos según el balance térmico acumulado ($\Delta\text{GDD}$), redistribuyendo los tallos en semanas ISO de corte sin alterar la masa total de flores.
2. **Validador *Rolling-Origin* en `ml_forecast_service.py` / `calibracion_service.py`:**
   - Sustituir el Holdout fijo de 10 semanas por un validador walk-forward con orígenes en $T-24, T-20, T-16, T-12, T-8, T-4$.
   - Recalcular el pronóstico biológico con y sin corrección GDD en cada ventana para medir la reducción real del WAPE.
3. **Contrato de Arquitectura:**
   - Toda la lógica reside en servicios puros de Python con anotaciones de tipo y sin dependencias de Streamlit.
   - Los repositorios proveen consultas optimizadas y la UI sólo consume estructuras de datos precalculadas (DataFrames/Dicts).
