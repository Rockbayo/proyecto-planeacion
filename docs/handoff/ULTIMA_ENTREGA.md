# Última Entrega — `[PIL-SYNC-02]` (Sincronización Semanal Batch)

## Alcance Implementado
- **Ticket:** `[PIL-SYNC-02]` (actualizado en `2051a46`) — Eliminar por completo la sincronización en caliente a `historico_curvas` durante la semana (incluyendo cierre/finalización, edición, cortes, pérdidas y autocierre) y ejecutar una sincronización batch semanal de ciclos `Terminado` únicamente al cargar el reporte de Recepción.
- **Ramas actualizadas y subidas a `origin`:**
  - `staging/terraplan` (`feat/terraplan-premium`): commit `ad1f1b9` (sobre `eb32fdc`)
  - `deploy/regional-planning`: commit `9cfdf37` (sobre `136cc02`)

## Archivos Modificados
1. `app/services/piloto_service.py`:
   - Creada `sincronizar_ciclos_terminados_a_historico_curvas(db, sede_id=None)` para sincronizar en lote únicamente los `CicloPiloto` con `estado == "Terminado"`.
   - Eliminadas todas las llamadas en caliente a `_sync_ciclo_to_historico_curvas` en `editar_ciclo_piloto_movil`, `finalizar_ciclo_piloto_movil`, `registrar_corte_ciclo_movil`, `registrar_perdida_ciclo_movil` y `auto_cerrar_ciclos_finalizados`.
   - Mantenida la guardia en `_sync_ciclo_to_historico_curvas(db, ciclo)` para ignorar cualquier ciclo cuyo `estado != "Terminado"`.
2. `api/routers/m01_m03_router.py`:
   - En `POST /api/m02/recepcion/upload`, invoca `sincronizar_ciclos_terminados_a_historico_curvas(db)` justo antes de `_registrar_carga_y_autocalibrar("recepcion", db)`.
3. `tests/test_movil_pilotos_crud.py`:
   - Actualizados `test_movil_piloto_ciclo_completo_cortes_perdidas_y_pin` y `test_corte1_autollenado_fecha_inicio_produccion_y_validacion` para verificar que `/finalizar` cambia a `Terminado` sin tocar `historico_curvas` y que `sincronizar_ciclos_terminados_a_historico_curvas(db)` ejecuta la sincronización batch.

## Resultados de Verificación
- **En `staging/terraplan` (`ad1f1b9`):**
  - `pytest tests/test_movil_pilotos_crud.py tests/test_pil_sync_plano_oficial.py -q`: `7 passed, 29 warnings in 6.09s`
  - `scripts/check_ui_consistency.py`: `UI Consistency Check OK (0 duplicados base ni estilos inline prohibidos).`
- **En `deploy/regional-planning` (`9cfdf37`):**
  - `pytest tests/test_movil_pilotos_crud.py tests/test_pil_sync_plano_oficial.py -q`: `7 passed, 29 warnings in 7.30s`
  - `scripts/check_ui_consistency.py`: `UI Consistency Check OK (0 duplicados base ni estilos inline prohibidos).`
