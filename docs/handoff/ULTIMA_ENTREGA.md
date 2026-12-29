# Última Entrega — `[MOV-UX-05]` Íconos SVG, Densidad Real (`Plantas / Área`) y Lenguaje Simple en `/movil`

- **Rama:** `feat/terraplan-premium` (commits de implementación: `b1a441c`, `891061d`)
- **Alcance:** Ticket `[MOV-UX-05]` actualizado de `docs/TICKETS_DESARROLLO.md` (sin push a remoto; pendiente de auditoría).

## Archivos modificados
1. `app/services/piloto_service.py`
   - Agregado `_calcular_densidad_cama_piloto` y conectado en `publicar_plano_piloto_a_movil` para calcular `densidad_siembra = round(plantas / area_m2, 1)` usando `area_m2` del ítem, `ubicaciones.area_m2` o `sedes_config.area_neta_cama_m2` (default `36.0 m²` y fallback `87.0` solo si `plantas <= 0` o `area <= 0`).
2. `frontend-angular/src/app/features/movil-campo/movil-campo.component.ts`
   - **Botones SVG (`38×38px`):** reemplazo de los 5 botones de acción en tarjetas de `Camas Piloto` por íconos SVG (`Cortes`, `Pérdidas`, `Editar ciclo`, `Finalizar ciclo`, `Eliminar ciclo`) con `title` y `aria-label`.
   - **Lenguaje simple de campo:** `etapaCiclo()` actualizado a `Crecimiento`, `Por Desbotonar`, `Lista para Corte`, `En Cosecha`; badges actualizados a `Asignada` (antes `Oficial`) y `Con Observación` (antes `Con novedad`).
   - **Sugerencia automática de densidad:** `onPlantasChange()` recalcula `densidad_siembra` (`round(plantas / 36.0, 1)`) al modificar plantas si el usuario no editó manualmente el campo `Densidad`.
3. `tests/test_movil_pilotos_crud.py`
   - Agregada prueba `test_publicar_plano_piloto_calcula_densidad_real` validando `5088 / 36.0 -> 141.3` (desde `Ubicacion.area_m2`) y `3600 / 36.0 -> 100.0` (desde `SedeConfig.area_neta_cama_m2`).

## Verificación ejecutada
1. **Pytest (aislado en `tmp_path`):**
   - Comando: `..\proyecto-planeacion\.venv\Scripts\python.exe -m pytest tests/test_movil_pilotos_crud.py tests/test_pil_sync_plano_oficial.py tests/test_rbac_movil_apk.py -q`
   - Resultado: `9 passed, 28 warnings in 7.66s`.
2. **Consistencia UI:**
   - Comando: `..\proyecto-planeacion\.venv\Scripts\python.exe scripts/check_ui_consistency.py`
   - Resultado: `UI Consistency Check OK (0 duplicados base ni estilos inline prohibidos).`
3. **Build Angular Producción:**
   - Comando: `npx ng build --configuration production`
   - Resultado: 0 errores y 0 advertencias (`Application bundle generation complete.`).
4. **Capacitor Android Sync:**
   - Comando: `npx cap add android` + `npx cap sync android` (limpiando `frontend-angular/android/` al finalizar).
   - Resultado: `Sync finished in 0.138s` sin errores.

## Qué debe validar el Auditor
1. En `/movil` -> `Camas Piloto`: confirmar los 5 botones SVG (`38×38px`), etiquetas simples (`Crecimiento`, `Por Desbotonar`, `Lista para Corte`, `En Cosecha`, `Asignada`, `Con Observación`) y recálculo automático de densidad al cambiar plantas en `Crear`/`Editar`.
2. Al publicar camas del Plano Oficial (`PLANO_OFICIAL`), confirmar que `densidad_siembra` refleja `plantas / area_m2` (ej. `5088 / 36 = 141.3`) en lugar de `87.0` fijo.
