# Última Entrega — `[TECH-CLEAN-01]`

## Alcance Implementado
- **Ticket:** `[TECH-CLEAN-01]` — Limpieza de código muerto y funciones triplicadas en `piloto_service.py` y `auth.service.ts`.
- **Ramas actualizadas y subidas a `origin`:**
  - `staging/terraplan` (`feat/terraplan-premium`): commit `1ac8674`
  - `deploy/regional-planning`: commit `8e35a04`

## Archivos Modificados
1. `app/services/piloto_service.py`:
   - Eliminadas las 2 copias duplicadas de las 5 funciones (`_calcular_densidad_cama_piloto`, `publicar_plano_piloto_a_movil`, `auto_cerrar_ciclos_piloto_vencidos`, `obtener_cumplimiento_plano_piloto`, `asegurar_plano_oficial_semana_actual`), conservando únicamente la versión vigente (`1727 -> 1095` líneas, `26` funciones únicas, `0` duplicados verificados con `ast`).
2. `frontend-angular/src/app/core/services/auth.service.ts`:
   - Eliminado el método obsoleto `loginPin(...)` (sin referencias en `frontend-angular/src`).

## Resultados de Verificación
- **En `staging/terraplan` (`1ac8674`):**
  - `pytest tests/test_movil_pilotos_crud.py -v`: `4 passed, 11 warnings in 5.00s`
  - `scripts/check_ui_consistency.py`: `UI Consistency Check OK (0 duplicados base ni estilos inline prohibidos).`
  - `npx ng build --configuration production`: 0 errores, 0 warnings
- **En `deploy/regional-planning` (`8e35a04`):**
  - `pytest tests/test_movil_pilotos_crud.py -v`: `4 passed, 11 warnings in 8.71s`
  - `scripts/check_ui_consistency.py`: `UI Consistency Check OK (0 duplicados base ni estilos inline prohibidos).`
  - `npx ng build --configuration production`: 0 errores, 0 warnings
