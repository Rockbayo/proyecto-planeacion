# 03 · Calibración & Precisión (`precision-calibracion` / M02)

---

## 1. Propósito Operativo en S&OP
Monitorea la precisión estadística del motor predictivo (**WAPE** y **Bias** por tipo de flor y global), el pulso térmico fenológico en campo (`Adelantada`, `En Tiempo`, `Atrasada` por acumulación **GDD**), el comparativo interanual (`YoY`) de recepción real y la selección inteligente de **Camas Piloto** por variedad/bloque. Además centraliza la ingesta de **Recepción Diaria** (con auto-conciliación PER4) y **Camas Piloto** junto con la ejecución del calibrador ML.

---

## 2. Mapa de Archivos y Dependencias

| Capa | Archivo / Símbolo | Rol |
|---|---|---|
| **Frontend Component** | `frontend-angular/src/app/features/precision-calibracion/precision-calibracion.component.ts` | Standalone `OnPush`, 4 KPIs, sub-tabs (`calibracion`, `foco`), botones de carga (`Camas Piloto`, `Recepción Diaria`), botón `Calibrar ML` y exportación `.xlsx`. |
| **Router FastAPI** | `api/routers/m01_m03_router.py` → `_obtener_m02_base`, `get_m02_precision`, `get_m02_plano_piloto`, `export_m02_plano_piloto`, `post_m02_recepcion_upload`, `post_m02_piloto_upload`, `post_m02_calibrar`, `_calcular_foco_piloto_variedades`, `_generar_plano_camas_piloto` | Endpoints de telemetría, foco de camas piloto, export `.xlsx` con hoja `_meta`, uploads y calibración ML. |
| **Servicios Python** | `app/services/calibracion_service.py` (`cargar_parametros_calibrados`, `inicializar_o_cargar_datalake`, ejecución ML)<br>`app/services/fenologia_service.py` (`obtener_pulso_termico_lotes`)<br>`app/services/clima_service.py` (`obtener_metricas_semana_actual_clima`)<br>`app/services/recepcion_diaria_service.py` (`parsear_reporte_recepcion_xls`, `guardar_recepcion_diaria_sqlite`, `obtener_metricas_recepcion_diaria`, `conciliar_per4_con_recepcion_diaria`)<br>`app/services/piloto_service.py` (`parsear_y_guardar_reporte_piloto`)<br>`app/services/curvas_service.py` (`integrar_lotes_camas_piloto`) | Datalake, calibración alpha/WAPE/Bias, pulso térmico, recepción diaria, conciliación PER4 y ciclos piloto. |
| **Tablas SQLite** | Lectura: `datalake_ejecuciones`, `recepcion_diaria_poscosecha`, `snapshots_proyeccion_per4`, `ciclos_piloto`, `historico_curvas`, `ubicaciones`, `siembras`, `variedades`, `operacion_gobernanza_config`<br>Escritura: `recepcion_diaria_poscosecha`, `ciclos_piloto*`, `historico_curvas`, parámetros calibrados | Almacena recepciones reales, ciclos piloto y parámetros calibrados. |

---

## 3. Contratos de API

### `GET /api/m02/precision`
- **Query params:** `sede_id` (`"CH"`), `flor` (`Optional[str]`).
- **Respuesta JSON:**
  - `calibracion`: `{ global: { alpha, wape_%, bias_%, ponderacion_%, num_ciclos }, por_flor: { ... } }`
  - `recepcion_diaria`: resumen de registros de recepción diaria
  - `clima`: métricas semanales enriquecidas (`gdd_semanal`, `gdd_acum_hoy`, `lluvia_semanal_mm`, etc.)
  - `pulso_termico`: `{ delta_dias_promedio, pct_adelantados, adelantados, pct_normales, normales, pct_atrasados, atrasados }`
  - `pulso_estado`: `"Adelantada"` | `"Atrasada"` | `"En Tiempo"`
  - `status_wape`: `"optimal"` | `"warning"`
  - `flores_disponibles`: lista ordenada de flores
  - `comparativo_yoy`: `{ anio_prev, anio_curr, vol_prev, vol_curr, delta_pct, semanas, serie_prev, serie_curr }`
  - `foco_piloto_variedades`, `foco_resumen`: `{ prioritarias, estables }`
  - `wape_tabla`: lista por flor + fila `"Global"` con `status` (`optimal` / `warning`) y `estado_label`
  - `meta_wape_pct`: meta vigente (default `<= 20.0%`).

### `GET /api/m02/plano-piloto` y `GET /api/m02/plano-piloto/export`
- **Query params:** `incluir_vigilancia` (`bool=True`), `incluir_estables` (`bool=False`), `seed_offset` (`int>=0`), `bloque` (`Optional[str]`).
- **Export `.xlsx`:** hoja principal `Plano_Camas_Piloto` + hoja auxiliar `_meta` (`append_xlsx_meta_sheet`).

### Endpoints de Mutación (`POST`)
- `POST /api/m02/recepcion/upload`: parsea `.xls`/`.xlsx`, guarda en `recepcion_diaria_poscosecha`, llama `invalidate_all_sop_caches()`, concilia `PER4` por cada semana detectada (`conciliar_per4_con_recepcion_diaria`) y dispara `_registrar_carga_y_autocalibrar("recepcion", db)`.
- `POST /api/m02/piloto/upload`: guarda ciclos piloto + integra en `historico_curvas`, llama `invalidate_all_sop_caches()` y dispara `_registrar_carga_y_autocalibrar("piloto", db)`.
- `POST /api/m02/calibrar`: body `{ iteraciones? }`, ejecuta `_ejecutar_calibracion_ml(db, iteraciones)`.

---

## 4. Lógica Matemática y Reglas de Negocio

1. **Estado del Pulso Térmico:**
   - `delta_dias < -0.5` → `"Adelantada"`
   - `delta_dias > 0.5` → `"Atrasada"`
   - `-0.5 <= delta_dias <= 0.5` → `"En Tiempo"`
2. **Evaluación WAPE:**
   - `status_wape = "optimal"` si `wape <= meta_wape_pct`, si no `"warning"`.
3. **Clasificación Foco de Camas Piloto (`_calcular_foco_piloto_variedades`):**
   - Evalúa las últimas `12` semanas por `(Variedad, Flor)` en `inicializar_o_cargar_datalake` donde `Estimado_Proyectado > 0` y `Real_Recepcionado > 0`:
     - `wape_v = err_abs_sum / real_sum * 100.0`
     - `ult_desv = (ult_real - ult_est) / ult_est * 100.0`
     - `umbral_vig = min(12.0, round(meta_wape * 0.67, 1))`
   - Regla de `nivel` y `accion`:
     - **PRIORITARIA:** si cumple cualquiera de: `wape_v > meta_wape`, `n_sems < 4`, o `abs(ult_desv) > 15.0`. Expone el motivo exacto en `accion` (`"Tomar cama piloto (...)"`).
     - **VIGILANCIA:** si no tiene motivos prioritarios pero `wape_v > umbral_vig` (`"Alternar ciclo"`).
     - **ESTABLE:** en otro caso (`"Omitible este ciclo"`).
4. **Filtro de Bloques Aptos para Plano Piloto (`_generar_plano_camas_piloto`):**
   - Solo son elegibles bloques con ocupación sembrada `>= 90.0%` (`bloques_aptos`), excluyendo `bloque` vacío / `'nan'` / `'none'`.
   - Los días de inicio de producción por variedad se consultan desde `historico_curvas` (fallback: `especies_cultivo_config`).

---

## 5. Lógica Frontend (`precision-calibracion.component.ts`)
- **Pestaña `calibracion`:** tarjetas de pulso térmico, WAPE global, tabla WAPE por flor y gráfica YoY (`comparativo_yoy`).
- **Pestaña `foco`:** KPIs de `foco_resumen`, tabla de prioridades por variedad, plano de camas piloto filtrable por bloque/vigilancia/estables y descarga `.xlsx` vía `downloadBlob()`.
- **Flujo guiado de calibración:** habilita el botón `Calibrar ML` al cargar archivos (o muestra estado de carga) y bloquea doble clic con `calLoading()`.

---

## 6. Caché, Concurrencia y Restricciones
- **Caché TTL:** `_M02_BASE_CACHE[sede_id]` (`120.0s`, `_M02_M03_CACHE_LOCK`), invalidado por `limpiar_cache_m02_m03()` / `invalidate_all_sop_caches()`.
- **Auto-calibración coordinada:** `_M02_AUTO_CAL_PENDING` y `_M02_LAST_CAL_FINGERPRINT` evitan re-calibraciones redundantes tras uploads.
- **Restricción crítica:** nunca alterar `bloques_aptos` (`>= 90%`) ni omitir la conciliación automática de `PER4` al subir recepción diaria.

---

## 7. Pruebas Asociadas
- `tests/test_balance_precision.py::test_m02_precision_integridad_y_cache`: valida `pulso_estado`, `status_wape`, `wape_tabla`, `foco_resumen`, `get_m02_plano_piloto`, `allow_nan=False` y hit de caché `< 250 ms`.
- `tests/test_plan_header_contracts.py::test_03_exportaciones_xlsx_conservan_hojas_principales_y_agregan_meta`: valida hojas `Plano_Camas_Piloto` y `_meta` en `/api/m02/plano-piloto/export`.
- `tests/test_fase3_etapa2_ml_clima.py` y `tests/test_ingesta_recepcion_granular.py`: validan calibración ML y recepción diaria.
