# 02 · Balance Oferta vs Plan de Producción (`balance-sop` / M03)

---

## 1. Propósito Operativo en S&OP
Analiza el equilibrio entre la **oferta biológica proyectada en 3 tramos** (T1 Inventario en Campo, T2 Enraizamiento, T3 Pedido MVA) y el **Plan de Producción** (tanto ajustado por capacidad como original), permitiendo diagnosticar brechas por semana (IBCS) o por SKU (`Flor / Color / Variedad`) y generar las plantillas oficiales **PER13 / PER52** para Webflowers congelando el snapshot **PER4**.

---

## 2. Mapa de Archivos y Dependencias

| Capa | Archivo / Símbolo | Rol |
|---|---|---|
| **Frontend Component** | `frontend-angular/src/app/features/balance-sop/balance-sop.component.ts` | Standalone `OnPush`, 4 KPIs, 4 sub-tabs (`balance`, `matriz`, `brechas`, `plantillas`), tabla transpuesta (`TransposedBalanceTableComponent`) y exportación CSV RFC-4180. |
| **Shared Table** | `frontend-angular/src/app/shared/transposed-balance-table/transposed-balance-table.component.ts` | Tabla transpuesta semanal (semanas como columnas, métricas como filas) con tokens IBCS. |
| **Router FastAPI** | `api/routers/m01_m03_router.py` → `_obtener_m03_base`, `get_m03_balance`, `get_m03_brechas`, `post_m03_plantillas_procesar` | Balance semanal, matriz de variedades, diagnóstico de brechas SKU y generación/sellado de plantillas Webflowers. |
| **Servicios Python** | `app/services/balance_service.py` (`obtener_serie_plan_maestro_52w`, `obtener_resumen_temporadas_plan_maestro`, `_normalizar_semana_plan`)<br>`app/services/mva_service.py` (`generar_forecast_3_tramos`)<br>`app/services/database_sync_service.py` (`obtener_plan_aprobado_df`)<br>`app/services/recepcion_diaria_service.py` (`obtener_estado_gobernanza_snapshot`)<br>`app/services/export_plataforma_service.py` (`procesar_plantillas_plataforma`) | Proyección 3 tramos, serie oficial del plan maestro, gobernanza PER4 y procesamiento de plantillas Excel. |
| **Tablas SQLite** | Lectura: `plan_aprobado`, `camas_fisicas`, `siembras`, `pedidos_consolidados`, `ejecucion_enraizamiento`, `snapshots_proyeccion_per4`<br>Escritura: `snapshots_proyeccion_per4` (en `POST /api/m03/plantillas/procesar`) | Lectura de forecast/plan y sellado `SELLADO_SABADO` en `snapshots_proyeccion_per4` al exportar plantillas. |

---

## 3. Contratos de API

### `GET /api/m03/balance`
- **Query params:** `horizonte` (`int`, `4..52`, default `52`), `sem_inicio` (`Optional[str]`), `sem_fin` (`Optional[str]`).
- **Respuesta JSON:**
  - `horizonte`, `semanas` (`SYYYYWW`), `semanas_disponibles`
  - `kpis`: `{ oferta_cosecha, plan_maestro, diferencia_neta, cobertura_pct }`
  - `gobernanza`: `{ semana_corte, sellado, es_sellado, semana_objetivo, tallos_per4 }`
  - `serie_semanal`: `{ semana, semana_num, tramo_1_campo, tramo_2_pedidos, tramo_3_plan, oferta_daisy, oferta_cushion, oferta_novelty, oferta_total, plan_maestro, plan_original, brecha, cobertura_pct, color_ibcs, semantic_role, ibcs_tier }`
  - `matriz_variedades`: filas por `Flor`, `Color`, `Variedad` con columnas semanales enteras (`int`) + `Total`
  - **V2 aditivo:** `goal_lines` (4), `inv_policy` (`beds_physical`, `beds_commercial`, `beds_inv`, `included_in_supply_forecast`, `excluded_from_commercial_cap`), `meta`, `vocabulary`, `plan_header`.

### `GET /api/m03/brechas`
- **Query params:** `horizonte` (`4..52`, default `14`), `sem_inicio`, `sem_fin`, `semana` (`"Consolidado"` o `"SYYYYWW"`), `flor` (`"Todas"`), `color` (`"Todos"`), `granularidad` (`"flor"` | `"flor_color"` | `"variedad"`).
- **Respuesta JSON:**
  - `kpis`: `{ deficit, ajustado, en_meta, superavit, total }`
  - `totales`: `{ oferta, plan, diferencia, cobertura_pct, diagnostico, status, semantic_role, ibcs_tier }`
  - `flores`, `colores`, `rows` (ordenadas ascendentemente por `Diferencia`)
  - **V2 aditivo:** `meta`, `vocabulary`, `plan_header`.

### `POST /api/m03/plantillas/procesar`
- **Entrada:** `multipart/form-data` con `files` (`.xlsx` de Webflowers) y `formato="zip"`.
- **Efecto:** rellena las plantillas con `df_fc` y `df_plan`, y ejecuta `INSERT ... ON CONFLICT DO UPDATE` en `snapshots_proyeccion_per4` para `semana_objetivo = hoy + 4 semanas` con `origen='M03_WF_EXPORT'` y `estado_cierre='SELLADO_SABADO'`.

---

## 4. Lógica Matemática y Reglas de Negocio

1. **Conciliación Plan Ajustado vs. Plan Original (`balance_service.py` y `m01_m03_router.py`):**
   - `obtener_serie_plan_maestro_52w` prioriza `Tallos a Producir (Capacidad)` (y usa `Tallos Pedidos (Plan)` cuando `preferir_plan_original=True`).
   - **Tope de tolerancia de sobrecupo (`1.15` = +15%):** tanto `obtener_serie_plan_maestro_52w` como `get_m03_brechas` aplican `factor_max = 1.0 + max(0.0, float(cfg.get_tolerancia_sobrecupo_pct())) / 100.0` sobre `Tallos Pedidos (Plan)` por semana, garantizando `diff == 0` entre Balance Semanal y Diagnóstico de Brechas.
2. **Clasificación IBCS (`clasificar_cobertura_ibcs_meta`):**
   - `< 90.0%`: `Déficit (<90%)` · `status="critical"` · `semantic_role="deficit"` · `ibcs_tier="danger"` · `#ef4444`
   - `90.0% – 94.9%`: `Ajustado (90-94%)` · `status="warning"` · `semantic_role="tight"` · `ibcs_tier="warn"` · `#f59e0b`
   - `95.0% – 110.0%`: `En Meta (95-110%)` · `status="optimal"` · `semantic_role="target"` · `ibcs_tier="ok"` · `#10b981`
   - `> 110.0%`: `Superávit (>110%)` · `status="optimal"` · `semantic_role="surplus"` · `ibcs_tier="ok"` · `#3b82f6`
3. **Normalización de colores en Brechas:**
   - Tanto `df_fc["Color"]` como `df_pf["Color"]` pasan por `normalizar_color()` antes del `merge` outer, evitando duplicados como `Dark Bronze` vs. `Dark bronze`.
4. **Cobertura segura ante `plan == 0`:**
   - En backend: `100.0` si `plan_v == 0`. En frontend (`balance-sop.component.ts`), cuando `brechasData()` es `null` o `Plan === 0`, se evita reportar un falso `100% En Meta`.
5. **`goal_lines` generadas en `/api/m03/balance`:**
   - `cobertura_min_optima` (`umb_cob`, `%`, `min`)
   - `cobertura_objetivo` (`100.0`, `%`, `base`)
   - `cobertura_techo_sobrecupo` (`100.0 + tolerancia_sobrecupo_pct`, `%`, `cap`)
   - `brecha_cero` (`0`, `tallos`, `base`, `scope="brecha_semanal"`)

---

## 5. Lógica Frontend (`balance-sop.component.ts`)
- **Modos de horizonte:** `PER13 + Actual (14s)`, `52 Semanas` y `Personalizado` (`semDesde` / `semHasta`).
- **Gráficas:**
  - `tramosAreaChart`: proyección apilada por tramo (T1/T2/T3) + líneas `GOAL_LINE_STYLES.cap` (Plan Ajustado) y `GOAL_LINE_STYLES.stretch` (Plan Original) + divisor de año.
  - `ibcsBrechaChart`: barras IBCS coloreadas vía `resolveIbcsColor(x, theme)` + pines de las 4 mayores brechas absolutas + línea de referencia `goal_lines['brecha_cero']`.
- **Cinta `inv_policy`:** muestra en `tabular-nums` las camas físicas (`beds_physical`), comerciales (`beds_commercial`) e `INV` (`beds_inv`, excluido de techo comercial).
- **Exportación CSV:** usa `toCsvRow()` + `downloadCsv(..., true)` con BOM UTF-8 (`bom = true`).

---

## 6. Caché, Concurrencia y Restricciones
- **Caché TTL en router:** `_M03_BASE_CACHE["default"]` (`120.0s`, protegido por `_M02_M03_CACHE_LOCK`), invalidado por `limpiar_cache_m02_m03()` desde `invalidate_all_sop_caches()`.
- **Restricción crítica:** nunca eliminar el tope `factor_max` en `get_m03_brechas` ni en `obtener_serie_plan_maestro_52w` (mantiene conciliación exacta de totales entre pestañas).

---

## 7. Pruebas Asociadas
- `tests/test_balance_precision.py::test_m03_balance_y_brechas_integridad_y_cache`: valida 52 semanas, `allow_nan=False`, presencia de `color_ibcs`, hit de caché `< 250 ms` y semáforos válidos.
- `tests/test_racama_v2_contracts.py` y `tests/test_plan_header_contracts.py`: validan `semantic_role`, `ibcs_tier`, `goal_lines`, `inv_policy` y `plan_header` en `/api/m03/balance` y `/api/m03/brechas`.
