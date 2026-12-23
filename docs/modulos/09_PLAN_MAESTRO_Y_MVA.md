# 09 · Plan Maestro & MVA (`actas`)

---

## 1. Propósito Operativo en S&OP
Gobierna el **Plan Maestro de Producción** y la **Matriz de Mezclas Varietales (MVA)**: permite cargar un nuevo borrador de Plan Semanal, generar la contrapropuesta ajustada por capacidad finita, descargarla en Excel (`Contrapropuesta_*.xlsx`), aprobar y persistir el plan vigente en SQLite, y editar la distribución porcentual de variedades por `(Temporada, Flor, Color)`.

---

## 2. Mapa de Archivos y Dependencias

| Capa | Archivo / Símbolo | Rol |
|---|---|---|
| **Frontend Component** | `frontend-angular/src/app/features/actas/actas.component.ts` | Standalone `OnPush`, 8 `<app-kpi-card>`, sub-tabs (`plan`, `mva`), validación `!Number.isFinite(v.tot)` antes de guardar MVA, descarga vía `downloadBlob()` / `downloadCsv(..., true)` y lectura de `meta.semana_corte` / `goal_lines`. |
| **Router FastAPI** | `api/routers/corte_curvas_actas_router.py` → `get_actas`, `post_actas_plan_upload`, `get_actas_plan_contrapropuesta_export`, `post_actas_plan_guardar`, `post_actas_mva_guardar`, `post_actas_variedad_crear`, `post_actas_temporada_crear` | Flujo completo de Actas/Plan Maestro y CRUD de matriz MVA, con `_ACTAS_PLAN_CACHE` aislado por actor. |
| **Servicios Python** | `app/services/produccion_service.py` (`obtener_resumen_plan_vigente`, `process_plan_produccion`, `generar_contrapropuesta_formato_plan`, `aplicar_meta_productividad_plan`, `sincronizar_plan_maestro_y_detallado`)<br>`app/services/database_sync_service.py` (`obtener_plan_aprobado_df`)<br>`app/services/enraizamiento_service.py` (`clasificar_temporada_semana`) | Procesamiento del plan subido, contrapropuesta por capacidad finita, meta de productividad y sincronización de `plan_aprobado`. |
| **Tablas SQLite** | `plan_aprobado`, `distribucion_mva`, `variedades`, `config_sede` | Plan Maestro vigente, matriz MVA y catálogo de variedades activas. |

---

## 3. Contratos de API (`api/routers/corte_curvas_actas_router.py`)

### Consultas y Exportación (`GET`)
- `GET /api/actas`:
  - `sem_actual_num`, `sv_semanas` (semanas clasificadas como `San Valentín`)
  - `kpis`: `{ activo, num_semanas, semana_min, semana_max, fecha_actualizacion, total_pedidos, total_capacidad, variacion, sv_capacidad, cumplimiento_pct }`
  - `grafica` (`[{ semana, pedidos, capacidad }]`), `semanas`, `flores`, `muestra_plan`
  - `mva`: `{ kpis: { tipos_activos, variedades_mva, desbalances, temporadas_count }, temporadas, distribucion, catalogo_variedades }`
  - **V2 aditivo:** `goal_lines` (2), `inv_policy`, `meta`, `vocabulary`, `plan_header`.
- `GET /api/actas/plan/contrapropuesta/export`: genera y descarga `Contrapropuesta_<fecha>.xlsx` (hoja `CH`) a partir de `_get_actas_plan_cache()`.

### Mutaciones (`POST`)
- `POST /api/actas/plan/upload`: recibe archivo Excel, ejecuta `process_plan_produccion(content, db)` y guarda `{ df_prod, df_contra, df_backwards, filename }` en `_ACTAS_PLAN_CACHE` aislado por actor; devuelve vista previa `contrapropuesta`, `tallos_solicitados` y `tallos_contrapropuesta`.
- `POST /api/actas/plan/guardar`: toma `_get_actas_plan_cache()`, aplica opcionalmente `aplicar_meta_productividad_plan` (`pct_extra`, default `0.10`), ejecuta `sincronizar_plan_maestro_y_detallado(..., actualizar_detallado=False)`, limpia el borrador (`_pop_actas_plan_cache()`) e invalida cachés (`invalidate_all_sop_caches()`).
- `POST /api/actas/mva/guardar`: valida y persiste cambios de porcentajes en `distribucion_mva` + `invalidate_all_sop_caches()`.
- `POST /api/actas/variedad/crear`: crea nueva `Variedad` (default `dia_inicio=77`, `dia_pico=84`, `dias_desb=45`, `aprov_pp=0.85`, `c1=0.40`, `c2=0.60`, `activo=True`) + `invalidate_all_sop_caches()`.
- `POST /api/actas/temporada/crear`: clona registros de `DistribucionMVA` desde una temporada `base` hacia `nueva` + `invalidate_all_sop_caches()`.

---

## 4. Lógica Matemática y Reglas de Negocio

1. **Regla del `100%` en Matriz MVA (`post_actas_mva_guardar`):**
   - Cada grupo `(Temporada, Flor, Color)` con filas activas debe sumar exactamente **`100.0%`** con tolerancia **`±0.1%`** (`abs(tot - 100.0) > 0.1` rechaza el guardado con HTTP `400`).
   - En Angular, `guardarMva()` valida adicionalmente `!Number.isFinite(v.tot)` para bloquear envíos con `NaN`.
   - Si una fila existente se guarda con `participacion_pct <= 0`, se elimina de `distribucion_mva`.
2. **Aislamiento de Borrador en Actas (`_ACTAS_PLAN_CACHE`):**
   - Clave por actor (`_actas_actor_key()` desde `_current_actor()`), TTL de `1800.0s` (`30 min`) y exclusión mutua `_CCA_LOCK`.
   - Nota de arquitectura documentada en router: para escalar a `uvicorn --workers > 1`, migrar a almacenamiento compartido por `(actor, session_id)` en `data/tmp_actas/` o tabla `actas_plan_staging`.
3. **`goal_lines` generadas (2):**
   - `cumplimiento_mva_meta`: `100.0%` (`kind="base"`, `scope="actas"`).
   - `cumplimiento_mva_piso`: `95.0%` (`kind="min"`, `scope="actas"`).

---

## 5. Lógica Frontend (`actas.component.ts`)
- **Sub-tab `plan`:** flujo en 3 pasos (*Subir archivo* → *Revisar contrapropuesta / descargar Excel* → *Confirmar y guardar en SSOT*), gráfica comparativa `Pedidos vs Capacidad` (`chartOpt()` con `yAxisFormatCompact` y `crispTooltip(dark, 'axis')`) y exportación CSV.
- **Sub-tab `mva`:** edición porcentual por temporada/flor/color, validación en vivo de suma `100%` (`.ok-tot`), alta rápida de variedad y clonación de temporada.

---

## 6. Caché, Concurrencia y Restricciones
- **Cachés:** `_ACTAS_DATA_CACHE["summary"]` (`120.0s`) y `_ACTAS_PLAN_CACHE[actor]` (`1800.0s`), ambos protegidos por `_CCA_LOCK`.
- **Restricción crítica ("No romper"):** conservar intacto el flujo activo `upload` → `contrapropuesta/export` → `guardar` y el aislamiento por actor en `_ACTAS_PLAN_CACHE`.

---

## 7. Pruebas Asociadas
- `tests/test_actas_plan_maestro.py::test_actas_integridad_sv_y_cache`: valida `sv_semanas`, `kpis`, `mva.kpis.desbalances >= 0`, `allow_nan=False` y hit de caché `< 25 ms`.
- `tests/test_plan_header_contracts.py` y `tests/test_arquitectura_desacoplada.py`: validan `plan_header`, `goal_lines`, `inv_policy` y aislamiento `_ACTAS_PLAN_CACHE`.
