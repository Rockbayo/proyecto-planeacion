# Última Entrega — `[PIL-SYNC-02]`

## Alcance Implementado
- **Ticket:** `[PIL-SYNC-02]` — Sincronizar a `historico_curvas` únicamente ciclos piloto con `estado == 'Terminado'` y saneamiento idempotente de registros parciales de ciclos activos ya insertados.
- **Ramas actualizadas y subidas a `origin`:**
  - `staging/terraplan` (`feat/terraplan-premium`): commit `eb32fdc`
  - `deploy/regional-planning`: commit `136cc02`

## Archivos Modificados
1. `app/services/piloto_service.py`:
   - Guardia al inicio de `_sync_ciclo_to_historico_curvas(db, ciclo)`: retorna inmediatamente si `str(getattr(ciclo, "estado", "") or "").strip() != "Terminado"`.
   - `editar_ciclo_piloto_movil` y `registrar_corte_ciclo_movil`: llaman `_sync_ciclo_to_historico_curvas(db, ciclo)` únicamente cuando `estado == "Terminado"`.
2. `app/core/database.py`:
   - Saneamiento idempotente en `init_phase4_tables(target_engine=None)`: elimina de `historico_curvas` las filas correspondientes a `ciclos_piloto` con `estado NOT IN ('Terminado', 'Cosechado')` (y sin par `Terminado`/`Cosechado`), además de las filas parciales de prueba (`Zippo` `2026-11-20` `5064`/`525` y `Zippo` `2026-12-29` `1000`/`300`), limpiando caché de fenología y S&OP si hubo eliminaciones.
3. `tests/test_movil_pilotos_crud.py`:
   - Actualizado `test_corte1_autollenado_fecha_inicio_produccion_y_validacion` para verificar que Corte 1 en estado `Activo` no inserta en `historico_curvas` hasta ejecutar `/finalizar`.
   - Agregado `test_pil_sync_02_saneamiento_activos_y_guardia` cubriendo la guardia de `_sync_ciclo_to_historico_curvas` y la limpieza idempotente al arrancar.

## Resultados de Verificación
- **En `staging/terraplan` (`eb32fdc`):**
  - `pytest tests/test_movil_pilotos_crud.py tests/test_pil_sync_plano_oficial.py -q`: `7 passed, 29 warnings in 7.92s`
  - `scripts/check_ui_consistency.py`: `UI Consistency Check OK (0 duplicados base ni estilos inline prohibidos).`
- **En `deploy/regional-planning` (`136cc02`):**
  - `pytest tests/test_movil_pilotos_crud.py tests/test_pil_sync_plano_oficial.py -q`: `7 passed, 29 warnings in 14.92s`
  - `scripts/check_ui_consistency.py`: `UI Consistency Check OK (0 duplicados base ni estilos inline prohibidos).`
