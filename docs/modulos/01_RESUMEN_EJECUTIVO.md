# 01 · Resumen Ejecutivo (`dashboard-sop` / M01)

---

## 1. Propósito Operativo en S&OP
Vista gerencial de aterrizaje de **TerraPlan S&OP**. Consolida en un solo tablero el desempeño proyectado de la oferta biológica (52–104 semanas) frente al **Plan de Producción** y al **Presupuesto**, junto con la productividad real acumulada por m² (`tll/m²`), la ocupación física en suelo, la cinta agroclimática semanal (`GDD`, radiación, lluvia, temperatura), el indicador **PER4** y el mix por tipo de flor / temporada.

---

## 2. Mapa de Archivos y Dependencias

| Capa | Archivo / Símbolo | Rol |
|---|---|---|
| **Frontend Component** | `frontend-angular/src/app/features/dashboard-sop/dashboard-sop.component.ts` | Standalone `OnPush`, signals de filtros, 4 `<app-kpi-card>`, cinta agroclimática + PER4 y gráfica ECharts (`tramosChart`). |
| **API Service (TS)** | `SopApiService.getDashboardSop(...)` (`frontend-angular/src/app/core/services/sop-api.service.ts`) | Consumo REST con caché de cliente y reintento no destructivo (`.retry-banner`). |
| **Router FastAPI** | `api/routers/m01_m03_router.py` → `get_m01_dashboard`, `_obtener_dashboard_base` | Orquestación de respuesta, filtros en cascada (`anio`, `temporada`), `goal_lines` y `plan_header`. |
| **Servicios Python** | `app/services/mva_service.py` (`generar_forecast_3_tramos`)<br>`app/services/dashboard_service.py` (`obtener_ocupacion_fisica_actual`, `obtener_plan_maestro_unificado_52w`)<br>`app/services/presupuesto_service.py` (`obtener_mapa_presupuesto`)<br>`app/services/clima_service.py` (`obtener_metricas_semana_actual_clima`)<br>`app/services/enraizamiento_service.py` (`clasificar_temporada_semana`)<br>`api/deps.py` (`_aplicar_capacidad_operativa`, `_enriquecer_clima_semana_actual`) | Cálculo de oferta 3 tramos, ocupación, plan unificado, presupuesto, clima/GDD y temporadas. |
| **Tablas SQLite leídas** | `plan_aprobado`, `ejecucion_enraizamiento`, `snapshots_proyeccion_per4`, `recepcion_diaria_poscosecha`, `camas_fisicas` / `siembras` / `ubicaciones`, `presupuesto_*`, `config_sede`, `operacion_gobernanza_config` | Lectura pura (**solo lectura**, sin escrituras). |

---

## 3. Contrato de API (`GET /api/m01/dashboard`)

- **Query params:**
  - `horizonte`: `int` (`default=52`, rango `4..104`)
  - `sede_id`: `str` (`default="CH"`)
  - `anio`: `Optional[str]` (`"2026"`, `"2027"`, etc.)
  - `temporada`: `Optional[str]` (`"San Valentín"`, `"Madres"`, `"Summer"`, `"Fall"`, `"Navidad"`, `"Every Day"`)

- **Estructura JSON devuelta (`_clean_val(...)`, sin `NaN`/`Infinity`):**
  - `sede_id`, `horizonte`
  - `filtros`: `{ anio, temporada, anios_disponibles, temporadas_disponibles }`
  - `kpis`:
    - `oferta_total`, `plan_maestro_total`, `brecha_neta`, `cobertura_pct`
    - `tiene_presupuesto`, `presupuesto_total`, `oferta_en_presupuesto`, `plan_en_presupuesto`, `cumplimiento_presupuesto_pct`, `brecha_vs_presupuesto`, `cumplimiento_plan_vs_presup_pct`, `brecha_plan_vs_presupuesto`
    - `productividad_m2_real`, `productividad_m2_presup`, `meta_tallos_m2_anual`
    - `ocupacion_min_optima_pct`, `ocupacion_max_optima_pct`, `umbral_cumplimiento_pct`
    - `status_presupuesto`, `status_plan`, `status_ocupacion` (`"optimal"` | `"warning"` | `"critical"`)
    - `productividad_resumen`: `{ anio, es_ytd, semanas, acumulado_m2, meta_anio_m2, brecha_m2, avance_pct, ritmo_sem_m2, status, serie_acum }`
    - `ocupacion_camas`: objeto de ocupación física + capacidad operativa (`camas_fisicas_ocupadas`, `capacidad_camas`, `ocupacion_pct`, etc.)
    - `enraizamiento_3w`: `{ esquejes, camas (int), semanas }`
  - `estadisticas`: `{ promedio_semanal, semana_pico, semana_minima, semanas_en_meta }`
  - `clima`: métricas agroclimáticas semanales (`municipio_ciudad`, `semana_iso`, `gdd_semanal`, `gdd_acum_hoy`, `radiacion_prom_mj`, `lluvia_semanal_mm`, `humedad_prom_pct`, `temp_actual_c`, `temp_max_c`, `temp_min_c`)
  - `per4_actual`: `{ semana_objetivo, semana_corte, tallos, ultimo_corte, ultimo_objetivo, ultimo_tallos }`
  - `serie_semanal`: lista semanal con `tramo_1_campo`, `tramo_2_pedidos`, `tramo_3_plan`, `oferta_daisy/cushion/novelty`, `plan_daisy/cushion/novelty`, `oferta_total`, `plan_maestro`, `presupuesto`, `holiday`, `mes`, `area_productiva_m2`, `unids_m2p`, `brecha`, `cobertura_pct`
  - `resumen_mensual`, `resumen_holidays`, `mix_flores`, `cobertura_4w`
  - **Contratos V2 aditivos:** `goal_lines` (5 metas tipadas), `meta`, `vocabulary`, `plan_header`.

---

## 4. Lógica Matemática y Reglas de Negocio

1. **Cobertura y Brecha:**
   - `brecha_v = oferta_tot - plan_v`
   - `cob_v = (oferta_tot * 100.0 / plan_v)` si `plan_v > 0` else `100.0`
2. **Semáforos (`umbral_cumplimiento_pct`, default `95.0%` vía `cfg.get_umbral_cumplimiento_pct()`):**
   - `status_presupuesto`: `"optimal"` si `brecha_presup_val >= 0`, `"warning"` si `cumpl_presup_pct >= umb_cumpl`, si no `"critical"`.
   - `status_plan`: `"optimal"` si `brecha_total >= 0`, `"warning"` si `cob_global >= umb_cumpl`, si no `"critical"`.
   - `status_ocupacion`: `"optimal"` si `occ_min_opt <= occ_pct_val <= occ_max_opt` (default `85%–95%`), si no `"warning"`.
3. **Productividad Acumulada (`productividad_resumen`):**
   - **Año en curso (`usar_ytd = not anio_clean or anio_clean == anio_actual`):** suma real de `recepcion_diaria_poscosecha.tallos` del año dividido entre `area_productiva_actual_m2` (`es_ytd = True`, contra `meta_productividad_anio(anio_actual)` → `265.0` tll/m²).
   - **Año futuro (ej. `"2027"`):** suma acumulada proyectada `oferta_total / area_productiva_m2` sobre `serie_filtrada` (`es_ytd = False`, contra `meta_futuro_m2` → `267.0` tll/m²).
4. **Enraizamiento últimas 3 semanas (`enraizamiento_3w`):**
   - Toma las últimas 3 semanas distintas de `ejecucion_enraizamiento`, suma `coalesce(esquejes_reales, esquejes_programados, 0)` y `camas_reales`, serializando `camas` como entero `int(round(cam_3w))`.
5. **Mix de Flores (`mix_flores`) y Temporadas:**
   - Normaliza nombres con `normalizar_tipo_flor()` antes de agrupar `df_fc` y `df_plan_raw`.
   - Orden canónico de temporadas: `["San Valentín", "Madres", "Summer", "Fall", "Navidad", "Every Day"]`.
   - Filtros en cascada: `anios_disponibles` se calcula según `temporada`, y `temporadas_disponibles` según `anio`.
6. **`goal_lines` generadas (5):**
   - `plan_maestro_promedio` (`unit="tallos"`, `kind="base"`, `scope="serie_semanal"`)
   - `umbral_cumplimiento` (`unit="%"`, `kind="min"`, `scope="cobertura"`)
   - `meta_productividad_m2` (`unit="tallos/m2"`, `kind="stretch"`, `scope="productividad"`)
   - `ocupacion_optima_min` (`unit="%"`, `kind="min"`, `scope="ocupacion"`)
   - `ocupacion_optima_max` (`unit="%"`, `kind="cap"`, `scope="ocupacion"`)

---

## 5. Lógica Frontend (`dashboard-sop.component.ts`)
- **Tarjetas KPI (`<app-kpi-card>`):**
  - Si `d.kpis.tiene_presupuesto`: muestra *Oferta vs Presupuesto*, *Oferta vs Plan de Producción*, *Productividad Acum./Proy.* (con sparkline `serie_acum`) y *Ocupación en Suelo* (`fmtInt` para camas físicas y capacidad).
  - Si no hay presupuesto: muestra *Oferta vs Plan de Producción*, *Cumplimiento Plan S&OP*, *Esquejes en Enraizamiento* (`fmtInt` en `esquejes` y `camas`) y *Ocupación en Suelo*.
- **Gráfica Principal (`tramosChart`):**
  - Soporta vista **Semanal** (barras de oferta + líneas `GOAL_LINE_STYLES` para Plan y Presupuesto + bandas translúcidas `seasonBandItemStyle` `0.04–0.07` derivadas de `--tp-brand-primary`/`--tp-series-cap` + divisor de año `yrMarkLineStyle` + `goal_lines['plan_maestro_promedio']`) y vista **Mensual** (barras + líneas con `theme.yAxisFormatCompact`).
- **Resiliencia:** ante fallo en recarga de filtros, muestra `.retry-banner` sin borrar `data()` previa.

---

## 6. Caché, Concurrencia y Restricciones
- **Caché TTL en router:** `_DASHBOARD_BASE_CACHE[(sede_id, horizonte)]` con `_DASHBOARD_CACHE_TTL_SEC = 120.0` y `_DASHBOARD_CACHE_LOCK`.
- **Warmup:** precargado en background al iniciar FastAPI para `(52, "CH")`.
- **Invalidación:** `limpiar_cache_dashboard()` invocada por `invalidate_all_sop_caches()`.
- **Restricción crítica:** `json.dumps(res, allow_nan=False)` debe pasar siempre sin `NaN` ni `Infinity` (`_clean_val`).

---

## 7. Pruebas Asociadas
- `tests/test_dashboard_m01.py`:
  - `test_dashboard_52w_integridad_json_y_semaforos`: valida JSON estricto (`allow_nan=False`), 52 semanas, semáforos, `umbral_cumplimiento_pct == 95.0` y `productividad_resumen` (`2026` YTD vs `265.0`).
  - `test_dashboard_filtros_cascada_2027_y_temporada`: valida filtro `2027` (`es_ytd is False`, `meta_anio_m2 == 267.0`) y filtro `San Valentín`.
  - `test_dashboard_cache_hit_e_invalidacion`: valida hit en `< 200 ms` e invalidación completa.
- `tests/test_racama_v2_contracts.py` y `tests/test_plan_header_contracts.py`: validan `goal_lines`, `meta` y `plan_header` en `/api/m01/dashboard`.
