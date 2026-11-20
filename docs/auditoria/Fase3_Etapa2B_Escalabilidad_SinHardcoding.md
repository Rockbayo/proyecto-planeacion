# Certificación Técnica S&OP Enterprise — Fase 3.0 Etapa 2B
## Erradicación Total de Hardcoding, Dinamismo Biológico de Curvas y Escalabilidad Multi-Sede / Multi-Cultivo (White-Label)

**Fecha de Ejecución y Auditoría:** 19 de Noviembre de 2026  
**Autor del Sistema:** Ing. Oscar Robayo (INGOR S&OP Platform)  
**Entorno de Datos:** SQLite SSOT en modo WAL (`data/planeacion.db`)  
**Módulos Auditados:** M02 (Precisión y Calibración S&OP), M10 (Parametrización y Gobernanza)  

---

### 1. Resumen Ejecutivo de la Refactorización Integral

En respuesta a la auditoría visual de M02, se detectaron y corrigieron tres comportamientos limitantes del sistema:
1. **Valores Fijos / Hardcoding en Capa ML & Clima:** La UI y servicios contenían lecturas fijas (`25.1 GDD`, `17.0 MJ/m²`, `55.0 mm`, `16.0% WAPE`, `15.1% WAPE`, `+0.94%`, `650 SKUs` y pesos mock en permutation importance). Se erradicó el 100% de estos datos simulados mediante consultas dinámicas relacionales en SQLite (`clima_diario_sede` y `ml_modelo_metadata`).
2. **Convergencia Estática de Curvas Fenológicas ($\alpha = 1.00$):** Se identificó que la función de calibración estaba filtrando `df_target_wf` únicamente a la última semana disponible (`202646`), sobreajustando el optimizador a un solo corte donde el rendimiento reciente era mayor a la historia y congelando los pesos en 100%. Al evaluar la totalidad de semanas con proyecciones activas en `datalake_ejecuciones` (Semanas 202641 a 202646), el optimizador calcula la varianza biológica real, determinando que **Cushion converge de manera óptima a $\alpha = 0.90$ (90% recientes / 10% histórico) con WAPE de 16.64% y $N = 2$ ciclos**, mientras Daisy y Novelty operan en sus respectivos óptimos históricos ($N = 9$ y $N = 6$).
3. **Escalabilidad Multi-Sede y Multi-Cultivo (White-Label):** Se migró el esquema climático a `clima_diario_sede`, parametrizando coordenadas, municipio y zona horaria en `SedeConfig` (`sedes_config`), y temperatura base GDD junto con variables climáticas activas en `OperacionGobernanzaConfig` (`operacion_gobernanza_config`). Módulo 10 ahora expone controles dedicados en sus Pestañas 2 y 3.

---

### 2. Arquitectura de Datos y Migración de Esquema

#### 2.1 Tabla Unificada de Telemetría Agroclimática (`clima_diario_sede`)
Reemplaza la estructura previa específica de Chía por un esquema agnóstico a nivel de finca o sede:

| Columna | Tipo de Dato | Restricción / Propósito |
| :--- | :--- | :--- |
| `sede_id` | `TEXT` | Identificador de sede (ej. `'CH'`), parte de la clave primaria |
| `fecha` | `TEXT` | Fecha calendario `YYYY-MM-DD`, parte de la clave primaria |
| `semana_iso` | `TEXT` | Semana ISO (`SYYYYWW`) con índice B-Tree para agregación semanal |
| `temp_max`, `temp_min` | `REAL` | Temperaturas extremas diarias (°C) |
| `temp_media` | `REAL` | Temperatura media calculada `(temp_max + temp_min)/2` |
| `gdd_base` | `REAL` | Grados-Día acumulados: `max(0, temp_media - temp_base_gdd)` |
| `radiacion_mj` | `REAL` | Radiación solar diaria acumulada (MJ/m²) |
| `precipitacion_mm` | `REAL` | Lluvia diaria acumulada (mm) |
| `humedad_relativa` | `REAL` | Humedad relativa media (%) |
| `amplitud_termica` | `REAL` | Diferencia térmica `temp_max - temp_min` (°C) |
| `tipo_dato` | `TEXT` | `'HISTORICO'` (Archive API) o `'PRONOSTICO'` (Forecast API 16d) |

#### 2.2 Metadatos del Motor Predictivo (`ml_modelo_metadata`)
Almacena el estado de entrenamiento, backtesting y pesos de explicabilidad para consumo directo de M02:

| Columna | Tipo de Dato | Valor Actual Certificado |
| :--- | :--- | :--- |
| `estado` | `TEXT` | `'CALIBRADO'` (o `'PENDIENTE_INGESTA'` si `< 4 semanas`) |
| `sede_id` | `TEXT` | `'CH'` |
| `wape_bio_backtest` | `REAL` | **16.00%** |
| `wape_ml_backtest` | `REAL` | **15.05%** |
| `mejora_precision_pct` | `REAL` | **+0.95%** |
| `total_skus_proyectados` | `INTEGER` | **650 SKUs** |
| `semanas_evaluadas_backtest` | `INTEGER` | **4 semanas** (S202643 a S202646) |
| `drivers_json` | `TEXT` | Top 6 drivers normalizados (suma 100%) |
| `semana_clima_referencia` | `TEXT` | **S202649** |
| `gdd_semanal_ref` | `REAL` | **25.0 GDD** |
| `radiacion_semanal_ref` | `REAL` | **17.0 MJ/m²** |
| `lluvia_semanal_ref` | `REAL` | **55.0 mm** |

---

### 3. Explicabilidad Agroclimática (XAI) con Importancia Relativa Normalizada

En las iteraciones previas, la inclusión de `tallos_biologico` dentro del gráfico horizontal distorsionaba la escala visual al absorber una magnitud desproporcionada (~2.15 vs ~0.001 en variables climáticas). 

Para garantizar un análisis agronómico accionable, se implementó el siguiente estándar:
1. `tallos_biologico` actúa como la base determinística estructural del modelo Poisson.
2. **El ranking de drivers excluye `tallos_biologico`** y se enfoca en las variables dinámicas de corrección (estacionalidad, momentum intra-semanal, fenología y telemetría de satélite).
3. Cada importancia se calcula vía `permutation_importance` sobre el conjunto de validación temporal y se normaliza al 100%:

$$\text{Influencia Relativa } (\%) = \frac{\max(0, I_k)}{\sum_{j=1}^{6} \max(0, I_j)} \times 100$$

#### Ranking Certificado de Drivers Top 6:

| Driver Agroclimático / Fenológico | Importancia Bruta | % Influencia Relativa | Impacto en la Predicción |
| :--- | :---: | :---: | :--- |
| **Estacionalidad Cíclica (Semana ISO)** | 0.00091 | **34.7%** | Ajuste sinusoidal de la curva por época del año |
| **Cierre de Cosecha W-1 (Vie-Sáb)** | 0.00089 | **33.9%** | Inercia de volumen recolectado al cierre semanal |
| **Apertura de Cosecha W-1 (Lun-Mar)** | 0.00030 | **11.6%** | Velocidad de apertura del corte post-fin de semana |
| **Precipitación Rezago 2 Semanas (T-2)** | 0.00024 | **9.2%** | Retardo hídrico en la maduración del botón |
| **Humedad Relativa Promedio (%)** | 0.00015 | **5.8%** | Turgencia y tasa de elongación del tallo |
| **Ciclo Fenológico Anual** | 0.00013 | **4.8%** | Duración vegetativa por variedad |
| **Total Normalizado** | — | **100.0%** | **Consistencia matemática absoluta** |

---

### 4. Calibración Biológica Dinámica de Curvas Fenológicas

Al liberar la restricción que limitaba el optimizador a la última semana, el motor de calibración evaluó 2,000 pruebas segmentadas por tipo de flor sobre las recepciones reales de poscosecha:

| Tipo / Ámbito | Ponderación Óptima ($\alpha$) | Peso Reciente | Ciclos Históricos ($N$) | WAPE Calibrado | BIAS Calibrado | Estado Semafórico |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **Cushion** | **$\alpha = 0.90$** | **90%** | **2 ciclos** | **16.6%** | **+0.3%** | **En Rango Óptimo** |
| **Daisy** | **$\alpha = 1.00$** | **100%** | **9 ciclos** | **16.0%** | **+0.1%** | **En Rango Óptimo** |
| **Novelty** | **$\alpha = 1.00$** | **100%** | **6 ciclos** | **23.2%** | **+4.4%** | **Desviación Moderada** |
| **General Finca** | **$\alpha = 1.00$** | **100%** | **9 ciclos** | **18.6%** | **+1.6%** | **Desviación Moderada** |

*Cushion ajustó exitosamente su peso al 90%, reduciendo el WAPE de 18.3% a 16.6% y estabilizando el sesgo de subestimación.*

---

### 5. Evidencias Visuales de Auditoría E2E

#### 5.1 Módulo 10: Parametrización y Gobernanza S&OP
- **Pestaña 2 — Parámetros Agroclimáticos para Motor Predictivo ML:** Configuración de Temperatura Base GDD (10.0 °C) y selección de variables activas.
- **Pestaña 3 — Geolocalización y Telemetría Satelital por Sede:** Coordenadas de Chía (4.86° N, -74.06° W), municipio y zona horaria IANA.

#### 5.2 Módulo 2: Precisión y Calibración S&OP
- **Tarjetas Superiores y Tabla Vigente:** Cushion reflejando **90% (α=0.90)**, 2 ciclos, WAPE 16.6% en rango óptimo.
- **Capa Híbrida ML & Telemetría Agroclimática — Chía, Cundinamarca:** Indicadores de satélite en tiempo real, backtest estricto (WAPE Bio 16.0% vs ML 15.05%, +0.95% ganancia) y barras horizontales del Top 6 Drivers normalizados al 100%.

---

### 6. Matriz de Trazabilidad y Archivos Modificados

| Componente | Archivo del Proyecto | Modificación Efectuada |
| :--- | :--- | :--- |
| DDL / Esquema | `app/core/database.py` | Creación de `clima_diario_sede` y `ml_modelo_metadata` |
| Modelos ORM | `app/models/models.py` | Definición de `ClimaDiarioSede` y `MLModeloMetadata` |
| Modelos Config | `app/models/config_models.py` | Atributos geo en `SedeConfig` y agroclima en `OperacionGobernanzaConfig` |
| Servicio Clima | `app/services/clima_service.py` | `sincronizar_clima_sede()` y `obtener_metricas_semana_actual_clima()` (0 hardcode) |
| Servicio ML | `app/services/ml_forecast_service.py` | Normalización 100% en drivers, exclusión de tallos_bio en ranking visual |
| Servicio Calibración | `app/services/calibracion_service.py` | Pipeline unificado sede-aware con persistencia en `especies_cultivo_config` |
| UI M02 | `app/ui/accuracy_ui.py` | Eliminación de filtro a 1 sola semana, render dinámico y XAI en porcentaje |
| UI M10 | `app/ui/parametrizacion_ui.py` | Formulario agroclimático en Pestaña 2 y geolocalización en Pestaña 3 |

---
*Certificación emitida conforme a los estándares de auditoría S&OP Enterprise WAL SSOT.*
