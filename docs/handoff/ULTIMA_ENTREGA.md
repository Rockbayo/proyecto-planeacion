# Última Entrega — `[MOV-UX-05]` Íconos SVG, Desbotone 1-Toque, Densidad Real y Lenguaje Simple en `/movil`

- **Rama:** `feat/terraplan-premium` (commits de implementación: `b1a441c`, `891061d`, `3e2e415`)
- **Alcance:** Ticket `[MOV-UX-05]` completo de `docs/TICKETS_DESARROLLO.md` (sin push a remoto; pendiente de auditoría).

## Archivos modificados
1. `app/services/piloto_service.py`
   - `_calcular_densidad_cama_piloto` en `publicar_plano_piloto_a_movil` calcula `densidad_siembra = round(plantas / area_m2, 1)` desde `area_m2` del ítem, `ubicaciones.area_m2` o `sedes_config.area_neta_cama_m2` (default `36.0 m²`, fallback `87.0` solo si `plantas <= 0` o `area <= 0`).
2. `frontend-angular/src/app/features/movil-campo/movil-campo.component.ts`
   - **Botones SVG (`38×38px`, `title` y `aria-label`):**
     - **Desbotone** (brote/flor): abre modal rápido de 1 paso (`desbotoneModal`) para capturar `Fecha de Desbotone` (default hoy, acotado entre `fecha_siembra` y hoy) y `Observaciones / Novedades` (chips rápidos + texto libre), con soporte offline.
     - **Cortes** (tijeras verde), **Pérdidas** (alerta), **Editar / Corregir** (lápiz, visible solo para `Super Admin` / `Planner` o camas manuales), **Finalizar** (check) y **Eliminar** (papelera rojo).
   - **Lenguaje simple de campo:** `Crecimiento`, `Por Desbotonar`, `Lista para Corte`, `En Cosecha`, `Asignada` y `Con Observación`.
   - **Sugerencia automática de densidad:** `onPlantasChange()` recalcula `densidad_siembra` al cambiar plantas si no fue editada manualmente.
3. `tests/test_movil_pilotos_crud.py`
   - `test_publicar_plano_piloto_calcula_densidad_real` validando `5088 / 36.0 = 141.3` y `3600 / 36.0 = 100.0`.

## Verificación ejecutada
1. **Pytest (aislado en `tmp_path`):**
   - Comando: `..\proyecto-planeacion\.venv\Scripts\python.exe -m pytest tests/test_movil_pilotos_crud.py tests/test_pil_sync_plano_oficial.py tests/test_rbac_movil_apk.py -q`
   - Resultado: `9 passed, 28 warnings in 9.37s`.
2. **Consistencia UI:**
   - Comando: `..\proyecto-planeacion\.venv\Scripts\python.exe scripts/check_ui_consistency.py`
   - Resultado: `UI Consistency Check OK (0 duplicados base ni estilos inline prohibidos).`
3. **Build Angular Producción:**
   - Comando: `npx ng build --configuration production`
   - Resultado: 0 errores y 0 advertencias (`Application bundle generation complete.`).
4. **Capacitor Android Sync:**
   - Comando: `npx cap add android` + `npx cap sync android` (limpiando `frontend-angular/android/` al finalizar).
   - Resultado: `Sync finished in 0.13s` sin errores.

## Qué debe validar el Auditor
1. En `/movil` -> `Camas Piloto` con operario: verificar que no ve el botón `Editar / Corregir` en camas `Asignada` (`PLANO_OFICIAL`), puede registrar Desbotone en 1 toque con el ícono de brote/flor y ve los badges en lenguaje simple (`Crecimiento`, `Por Desbotonar`, `Lista para Corte`, `En Cosecha`, `Asignada`, `Con Observación`).
2. Con `Super Admin` / `Planner` (o cama manual): verificar que sí ve `Editar / Corregir` y que la densidad se recalcula automáticamente al cambiar plantas.
3. Verificar que las camas `PLANO_OFICIAL` publicadas tienen `densidad_siembra = round(plantas / area_m2, 1)`.
