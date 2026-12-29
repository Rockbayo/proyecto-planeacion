# Última Entrega — `[MOV-BOR-01]` Borradores Persistentes por Cama, Fecha de Corte y Blindaje Poka-Yoke en `/movil`

- **Rama:** `feat/terraplan-premium` (commits de implementación: `21cb0bf`, `fb53d33`)
- **Alcance:** Ticket `[MOV-BOR-01]` + ajustes finales de Fecha del Corte y autollenado de `fecha_inicio_produccion` en Corte 1 (sin push a remoto; pendiente de auditoría).

## Archivos modificados
1. `app/services/piloto_service.py`
   - `_validar_fechas_ciclo_piloto(fecha_siembra, fecha_desbotone, fecha_inicio)` aplicado en `crear_ciclo_piloto_movil` y `editar_ciclo_piloto_movil` para rechazar (`400` / `ValueError`) incoherencias fenológicas.
   - En `registrar_corte_ciclo_movil`: validación de `fecha_registro >= fecha_siembra`; al registrar `numero_corte == 1` con `ciclo.fecha_inicio_produccion` vacío, valida `>= fecha_siembra` y `>= fecha_desbotone` (si aplica), asigna automáticamente `ciclo.fecha_inicio_produccion = fecha_registro`, recalcula `ciclo.dias_a_inicio_corte` y sincroniza `historico_curvas` (`_sync_ciclo_to_historico_curvas`).
2. `frontend-angular/src/app/features/movil-campo/movil-campo.component.ts`
   - **Borradores persistentes por cama (`localStorage`):** clave `terraplan_piloto_borradores_corte` indexada por `ciclo_id` (`{ numero_corte, fecha_registro, conteos }`), badge `Borrador C# · X tallos` y advertencia al finalizar si existe borrador pendiente.
   - **Fecha del Corte:** campo visible `Fecha del Corte` (`<input type="date">`, default hoy, `[min]="ca.fecha_siembra || ''"` y `[max]="hoyIso"`), validación `>= fecha_siembra` y `<= hoyIso`, envío como `fecha_registro` en `registrarPilotoCorte`, cola offline y persistencia en borrador.
   - **Validaciones anti-dedazo (Poka-Yoke):** rechazo de valores `<= 0` o no enteros en `Baldes`, `Ramos`, `Tallos` y `Pérdidas`; modal `confirmarExtremo` para valores atípicos; validación de coherencia fenológica en `guardarCicloPiloto`; barra de cola offline con `Sincronizar ahora`.
3. `tests/test_movil_pilotos_crud.py`
   - Aserciones de rechazo `400` para fechas incoherentes al crear/editar ciclos y nueva prueba `test_corte1_autollenado_fecha_inicio_produccion_y_validacion` cubriendo rechazo de Corte 1 anterior a siembra/desbotone, autollenado de `fecha_inicio_produccion` y `dias_a_inicio_corte`, y sincronización hacia `historico_curvas`.

## Verificación ejecutada
1. **Pytest (aislado en `tmp_path`):**
   - Comando: `..\proyecto-planeacion\.venv\Scripts\python.exe -m pytest tests/test_movil_pilotos_crud.py tests/test_pil_sync_plano_oficial.py tests/test_rbac_movil_apk.py -q`
   - Resultado: `8 passed, 25 warnings in 6.73s`.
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
1. En `/movil` -> `Camas Piloto` -> `Cortes`: verificar el campo visible `Fecha del Corte` (default hoy, acotado entre `fecha_siembra` y hoy), su persistencia en el borrador y su envío como `fecha_registro` tanto en línea como en cola offline.
2. Registrar Corte 1 en un ciclo sin `fecha_inicio_produccion` y confirmar que el ciclo actualiza `fecha_inicio_produccion`, `dias_a_inicio_corte` y sincroniza `historico_curvas`.
3. Verificar borradores persistentes (`Borrador C# · X tallos`), advertencia al finalizar, bloqueos anti-dedazo (`<= 0` / no enteros / valores atípicos) y rechazo `400` en fechas fenológicas imposibles.
