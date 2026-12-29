# Última Entrega — `[MOV-BOR-01]` Borradores Persistentes por Cama y Blindaje Poka-Yoke en `/movil`

- **Rama:** `feat/terraplan-premium` (commit de implementación: `21cb0bf`)
- **Alcance:** Ticket `[MOV-BOR-01]` de `docs/TICKETS_DESARROLLO.md` (sin push a remoto; pendiente de auditoría).

## Archivos modificados
1. `app/services/piloto_service.py`
   - Agregado `_validar_fechas_ciclo_piloto(fecha_siembra, fecha_desbotone, fecha_inicio)` e invocado en `crear_ciclo_piloto_movil` y `editar_ciclo_piloto_movil` para rechazar con HTTP `400` (`ValueError`) incoherencias fenológicas (`fecha_desbotone < fecha_siembra`, `fecha_inicio_produccion < fecha_siembra`, `fecha_inicio_produccion < fecha_desbotone`).
2. `frontend-angular/src/app/features/movil-campo/movil-campo.component.ts`
   - **Borradores persistentes por cama (`localStorage`):** clave `terraplan_piloto_borradores_corte` indexada por `ciclo_id` (`{ numero_corte, conteos }`). Se restaura al cambiar de cama/pestaña o recargar la página, muestra badge `Borrador C# · X tallos` en la tarjeta del ciclo y solo se limpia al guardar exitosamente o al limpiar manualmente.
   - **Advertencia al finalizar:** el modal de confirmación de `Finalizar` advierte si el ciclo tiene un borrador pendiente sin guardar.
   - **Validaciones anti-dedazo (Poka-Yoke):** rechazo de valores `<= 0` o no enteros en `Baldes`, `Ramos`, `Tallos` y `Pérdidas`; modal `confirmarExtremo` cuando `valdes > 50 || ramos > 50 || tallos > 100`, `totalConteos > 2 * numero_plantas` o `perdida > numero_plantas`.
   - **Coherencia fenológica en frontend:** validación en `guardarCicloPiloto` para fechas de siembra, desbotone e inicio de producción.
   - **Cola offline:** visibilidad de `N captura(s) pendientes por sincronizar` y botón `Sincronizar ahora`.
   - Ajuste mínimo de CSS compartido en `.mv-qr-row input, .mv-fld input, .mv-fld select` para mantener el presupuesto de estilos del componente bajo `5.00 kB`.
3. `tests/test_movil_pilotos_crud.py`
   - Agregadas aserciones (`r_bad1`, `r_bad2`, `r_bad3` -> HTTP `400`) en `test_movil_piloto_ciclo_completo_cortes_perdidas_y_pin` validando el rechazo de fechas incoherentes al crear y editar ciclos.

## Verificación ejecutada
1. **Pytest (aislado en `tmp_path`):**
   - Comando: `..\proyecto-planeacion\.venv\Scripts\python.exe -m pytest tests/test_movil_pilotos_crud.py tests/test_pil_sync_plano_oficial.py tests/test_rbac_movil_apk.py -q`
   - Resultado: `7 passed, 23 warnings in 7.01s`.
2. **Consistencia UI:**
   - Comando: `..\proyecto-planeacion\.venv\Scripts\python.exe scripts/check_ui_consistency.py`
   - Resultado: `UI Consistency Check OK (0 duplicados base ni estilos inline prohibidos).`
3. **Build Angular Producción:**
   - Comando: `npx ng build --configuration production`
   - Resultado: 0 errores y 0 advertencias (`Application bundle generation complete.`).
4. **Capacitor Android Sync:**
   - Comando: `npx cap add android` + `npx cap sync android` (limpiando `frontend-angular/android/` al finalizar, ya que el APK se compila en CI).
   - Resultado: `Sync finished in 0.142s` sin errores.

## Qué debe validar el Auditor
1. En `/movil` -> `Camas Piloto`: agregar conteos parciales en una cama, recargar o cambiar de cama/pestaña y verificar que el badge `Borrador C# · X tallos` y los conteos persisten; abrir `Finalizar` sobre esa cama y confirmar que muestra la advertencia de borrador pendiente.
2. Probar captura de conteos/pérdidas con `0`, negativos o decimales (bloqueados) y con valores atípicos (`> 50` baldes/ramos, `> 100` tallos o `> 2x` plantas) para verificar el modal de confirmación.
3. Intentar crear o editar un ciclo piloto con `fecha_desbotone < fecha_siembra` o `fecha_inicio_produccion < fecha_desbotone` tanto en UI como vía API y confirmar rechazo `400`.
4. Verificar barra de cola offline (`Sincronizar ahora`) ante desconexión/reconexión.
