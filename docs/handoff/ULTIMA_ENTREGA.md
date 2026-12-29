# Última Entrega — `[MOV-UX-03]` Bloqueo de Datos Base en Camas del Plano Oficial y Observaciones de Campo (`/movil`)

- **Rama:** `feat/terraplan-premium` (commit de implementación: `6d4e903`)
- **Alcance:** Ticket `[MOV-UX-03]` de `docs/TICKETS_DESARROLLO.md` (sin push a remoto; pendiente de auditoría).

## Archivos modificados
1. `app/models/models.py` & `app/core/database.py`
   - Agregada columna `observaciones` (`TEXT`, nullable) en `CicloPiloto` y DDL `ciclos_piloto`, más migración idempotente `ALTER TABLE ciclos_piloto ADD COLUMN observaciones TEXT`.
2. `app/services/piloto_service.py`
   - Serialización de `observaciones` en `_serialize_ciclo_piloto`, soporte en `crear_ciclo_piloto_movil` y `editar_ciclo_piloto_movil`, y conteo `con_novedades` en el resumen de cumplimiento del Plano Oficial.
3. `frontend-angular/src/app/features/movil-campo/movil-campo.component.ts`
   - **Solo lectura en camas `PLANO_OFICIAL`:** para operarios sin rol `Super Admin` / `Planner` (o `Admin`), al editar una cama con `origen_captura === 'PLANO_OFICIAL'` se muestra un resumen compacto de solo lectura (`.mv-ro-box`) para Bloque, Cama, Lado, Variedad, Fecha Siembra, Núm. Plantas y Densidad, dejando editables únicamente `Fecha Desbotone`, `Fecha Inicio Prod.` y `Observaciones / Novedades`.
   - **Novedades rápidas y badge:** chips rápidos (`Variedad no coincide`, `Fecha siembra no coincide`, `Plantas incompletas / resiembra`, `Otra novedad`) + campo libre `Observaciones`, y badge `Con novedad` en la tarjeta del ciclo cuando `c.observaciones` tiene contenido.
   - Compactación de CSS para respetar el presupuesto de `5.00 kB`.
4. `frontend-angular/src/app/features/precision-calibracion/precision-calibracion.component.ts`
   - Badge `Con novedad: N` en la cabecera del Plano de Camas Piloto cuando `pl.cumplimiento.con_novedades > 0`.
5. `tests/test_movil_pilotos_crud.py`
   - Validación de persistencia y serialización de `observaciones` en `PATCH /api/campo/piloto/ciclos/{cid}`.

## Verificación ejecutada
1. **Pytest (aislado en `tmp_path`):**
   - Comando: `..\proyecto-planeacion\.venv\Scripts\python.exe -m pytest tests/test_movil_pilotos_crud.py tests/test_pil_sync_plano_oficial.py tests/test_rbac_movil_apk.py -q`
   - Resultado: `8 passed, 25 warnings in 6.61s`.
2. **Consistencia UI:**
   - Comando: `..\proyecto-planeacion\.venv\Scripts\python.exe scripts/check_ui_consistency.py`
   - Resultado: `UI Consistency Check OK (0 duplicados base ni estilos inline prohibidos).`
3. **Build Angular Producción:**
   - Comando: `npx ng build --configuration production`
   - Resultado: 0 errores y 0 advertencias (`Application bundle generation complete.`).
4. **Capacitor Android Sync:**
   - Comando: `npx cap add android` + `npx cap sync android` (limpiando `frontend-angular/android/` al finalizar).
   - Resultado: `Sync finished in 0.117s` sin errores.

## Qué debe validar el Auditor
1. En `/movil` -> `Camas Piloto` con usuario operario (no `Super Admin` / `Planner`): abrir `Editar` sobre una cama `PLANO_OFICIAL` y confirmar que los datos maestros se muestran en resumen de solo lectura, mientras `Fecha Desbotone`, `Fecha Inicio Prod.` y `Observaciones / Novedades` (chips + texto libre) son editables.
2. Con usuario `Super Admin` / `Planner` (o sobre una cama creada manualmente), verificar que los datos maestros siguen siendo editables.
3. Guardar una observación y confirmar que persiste en SQLite (`ciclos_piloto.observaciones`), aparece el badge `Con novedad` en `/movil` y se contabiliza en **Precisión & Calibración**.
