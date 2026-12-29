# Última Entrega — `[PIL-FIL-01]` Filtro Estricto de Ventana Accionable en Plano Piloto (Ajustes Finales)

- **Rama:** `feat/terraplan-premium` (commits de implementación: `c92719a`, `398823e`)
- **Alcance:** Ticket `[PIL-FIL-01]` + ajustes de depuración de `PLANO_OFICIAL` obsoleto sin capturas al publicar y umbral `>= 35` días para `Por Desbotonar` (sin push a remoto; pendiente de auditoría).

## Archivos modificados
1. `api/routers/m01_m03_router.py` (`_generar_plano_camas_piloto`)
   - Sanidad `dias_desb >= 28` y filtro estricto de ventana accionable (`prioridad_ventana <= 1`, `dias_sembrada >= 28`) sin relleno de camas en `PROXIMA` (`Crecimiento`).
2. `app/services/piloto_service.py`
   - `publicar_plano_piloto_a_movil`: omite camas `< 28` días y depura ciclos `PLANO_OFICIAL` activos anteriores que ya no estén en `claves_nuevas` del plano publicado cuando **no** tengan capturas (`fecha_desbotone`, `fecha_inicio_produccion`, cortes ni pérdidas).
   - `auto_cerrar_ciclos_piloto_vencidos`: limpia ciclos `PLANO_OFICIAL` prematuros (`< 28` días sin capturas).
3. `frontend-angular/src/app/features/movil-campo/movil-campo.component.ts` (`etapaCiclo`)
   - Respeta `c?.etapa` (`PRE_COSECHA` -> `Lista para Corte`, `POR_DESBOTONAR` -> `Por Desbotonar`) y usa el umbral `dias >= 35` para mostrar `Por Desbotonar` en lugar de `Crecimiento`.
4. `tests/test_pil_sync_plano_oficial.py`
   - Ampliado `test_filtro_estricto_sin_camas_en_crecimiento` para verificar que al publicar un plano nuevo se eliminan los ciclos `PLANO_OFICIAL` anteriores sin capturas que salieron del plano.

## Verificación ejecutada
1. **Pytest (aislado en `tmp_path`):**
   - Comando: `..\proyecto-planeacion\.venv\Scripts\python.exe -m pytest tests/test_pil_sync_plano_oficial.py tests/test_movil_pilotos_crud.py -q`
   - Resultado: `6 passed, 27 warnings in 5.91s`.
2. **Consistencia UI:**
   - Comando: `..\proyecto-planeacion\.venv\Scripts\python.exe scripts/check_ui_consistency.py`
   - Resultado: `UI Consistency Check OK (0 duplicados base ni estilos inline prohibidos).`
3. **Build Angular Producción:**
   - Comando: `npx ng build --configuration production`
   - Resultado: 0 errores y 0 advertencias (`Application bundle generation complete.`).

## Qué debe validar el Auditor
1. Re-sortear y `Publicar a /movil` desde **Precisión & Calibración**: confirmar que `/movil` -> `Asignadas (Plano Oficial)` muestra exactamente las camas vigentes del plano (sin arrastrar camas viejas sin capturas ni camas `< 28` días).
2. Verificar que camas con `35–41` días (ej. Zippo `39` días) muestran la píldora `Por Desbotonar`.
