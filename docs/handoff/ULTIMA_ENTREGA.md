# Última Entrega — `[SOP-VAR-01]`

## Alcance Implementado
- **Ticket:** `[SOP-VAR-01]` — Variedad Espejo (*Cold-Start Proxy*) para variedades sin curva histórica (`Top Dollar Pink` → `Top Dollar`), con herencia y *shrinkage* en curvas/fenología y selector en Maestros → Variedades.
- **Ramas actualizadas y subidas a `origin`:**
  - `staging/terraplan` (`feat/terraplan-premium`): commit `988e62d`
  - `deploy/regional-planning`: commit `402a74c`

## Archivos Modificados / Creados
1. `app/models/models.py` y `app/core/database.py`:
   - Agregado `variedad_espejo` en `Variedad` + migración idempotente `ALTER TABLE variedades ADD COLUMN variedad_espejo VARCHAR(120);` en `_ensure_sede_schema`.
   - Inicialización automática idempotente: `'Top Dollar Pink' -> 'Top Dollar'` cuando exista `'Top Dollar'` y `variedad_espejo` esté vacío.
2. `app/services/curvas_service.py` y `app/services/forecast_service.py`:
   - Implementada `resolver_curva_variedad_con_espejo(...)` para heredar 100% la curva normalizada cuando `n == 0` y aplicar *shrinkage* (`w = n / 5.0`) cuando `1 <= n < 5`, respetando `dias_ciclo` y `corte_luz` propios de la variedad hija.
   - Integrada en `calcular_curvas_dinamicas(...)`.
3. `app/services/fenologia_service.py`:
   - `calcular_requerimiento_gdd_variedades(...)` hereda `gdd_veg_req` / `gdd_rep_req` de `variedad_espejo` cuando `n == 0` (conservando `dias_ciclo` y `corte_luz` propios) y aplica *shrinkage* contra `variedad_espejo` cuando `1 <= n < 5`.
4. `api/routers/admin_router.py`, `frontend-angular/src/app/core/services/sop-api.service.ts` y `frontend-angular/src/app/features/parametrizacion/parametrizacion.component.ts`:
   - `GET /api/parametrizacion` expone `variedades_maestro` y `PATCH /api/parametrizacion/variedades/{variedad_id}/espejo` permite asignar o limpiar `variedad_espejo`.
   - Selector `Maestros · Variedad Espejo (Cold-Start Proxy)` agregado en Gobernanza S&OP y Maestros.
5. `tests/test_sop_var_01.py`:
   - Pruebas aisladas cubriendo migración automática `'Top Dollar Pink' -> 'Top Dollar'`, `calcular_curvas_dinamicas`, *shrinkage* (`n=2`), `calcular_requerimiento_gdd_variedades` y `PATCH /api/parametrizacion/variedades/{id}/espejo`.

## Resultados de Verificación
- **En `staging/terraplan` (`988e62d`):**
  - `pytest tests/test_sop_var_01.py tests/test_sop_ml_04.py tests/test_movil_pilotos_crud.py -v`: `7 passed, 14 warnings in 6.59s`
  - `scripts/check_ui_consistency.py`: `UI Consistency Check OK (0 duplicados base ni estilos inline prohibidos).`
  - `npx ng build --configuration production`: 0 errores, 0 warnings
- **En `deploy/regional-planning` (`402a74c`):**
  - `pytest tests/test_sop_var_01.py tests/test_sop_ml_04.py tests/test_movil_pilotos_crud.py -v`: `7 passed, 14 warnings in 7.22s`
  - `scripts/check_ui_consistency.py`: `UI Consistency Check OK (0 duplicados base ni estilos inline prohibidos).`
  - `npx ng build --configuration production`: 0 errores, 0 warnings
