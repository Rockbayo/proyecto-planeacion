# Última Entrega — `[MOV-UX-04]` Alineación de Tarjetas en `/movil` y Limpieza de `"Con novedad"` al Vaciar Observaciones

- **Rama:** `feat/terraplan-premium` (commit de implementación: `a8591c8`)
- **Alcance:** Ticket `[MOV-UX-04]` de `docs/TICKETS_DESARROLLO.md` (sin push a remoto; pendiente de auditoría).

## Archivos modificados
1. `frontend-angular/src/app/features/movil-campo/movil-campo.component.ts`
   - **Tarjetas alineadas al 100% sin espacios vacíos:** reordenado `.mv-ciclo-card` después de `.mv-order` con `align-items: stretch` en móvil (apilado al 100% del ancho) y regla `@media (min-width: 900px)` (`flex-direction: row; align-items: center; justify-content: space-between;`, `.mv-ciclo-info` a la izquierda y `.mv-ciclo-actions` a la derecha).
   - **QR a ancho completo:** añadido `.mv-qr-inline` a `grid-column: 1 / -1` con `width: 100%` dentro de `.mv-mipe-filters`.
   - Compactación de reglas CSS compartidas para mantener el componente bajo el presupuesto de `5.00 kB`.
2. `app/services/piloto_service.py` (verificado en `editar_ciclo_piloto_movil`)
   - Confirmado que al recibir `observaciones: ""`, asigna `ciclo.observaciones = str(payload.get("observaciones") or "").strip() or None` limpiando el campo en BD y eliminando el badge `"Con novedad"`.
3. `tests/test_movil_pilotos_crud.py`
   - Agregada aserción enviando `{"observaciones": ""}` sobre el ciclo editado y verificando que retorna `observaciones == ""` (limpiando el valor previo).

## Verificación ejecutada
1. **Pytest (aislado en `tmp_path`):**
   - Comando: `..\proyecto-planeacion\.venv\Scripts\python.exe -m pytest tests/test_movil_pilotos_crud.py tests/test_pil_sync_plano_oficial.py tests/test_rbac_movil_apk.py -q`
   - Resultado: `8 passed, 25 warnings in 6.69s`.
2. **Consistencia UI:**
   - Comando: `..\proyecto-planeacion\.venv\Scripts\python.exe scripts/check_ui_consistency.py`
   - Resultado: `UI Consistency Check OK (0 duplicados base ni estilos inline prohibidos).`
3. **Build Angular Producción:**
   - Comando: `npx ng build --configuration production`
   - Resultado: 0 errores y 0 advertencias (`Application bundle generation complete.`).
4. **Capacitor Android Sync:**
   - Comando: `npx cap add android` + `npx cap sync android` (limpiando `frontend-angular/android/` al finalizar).
   - Resultado: `Sync finished in 0.167s` sin errores.

## Qué debe validar el Auditor
1. En `/movil` -> `Camas Piloto`: validar en escritorio (`>= 900px`) que info/badges quedan a la izquierda y los botones a la derecha sin huecos laterales, en móvil apilado al 100%, y el input `QR: terraplan://cama?b=...` ocupa todo el ancho de su fila.
2. Editar una cama con `"Con novedad"`, borrar el texto de `Observaciones`, guardar y confirmar que el badge `"Con novedad"` desaparece inmediatamente.
