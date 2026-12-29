# Última Entrega — `[PIL-FIL-01]` Filtro Estricto de Ventana Accionable en Plano Piloto

- **Rama:** `feat/terraplan-premium` (commit de implementación: `c92719a`)
- **Alcance:** Ticket `[PIL-FIL-01]` de `docs/TICKETS_DESARROLLO.md` (sin push a remoto; pendiente de auditoría).

## Archivos modificados
1. `api/routers/m01_m03_router.py` (`_generar_plano_camas_piloto`)
   - **Sanidad de `dias_desb`:** exige `dias_desb >= 28` (si `dias_desb_var` es `< 28` o nulo, usa `max(28, int(round(dias_corte * 0.62)))`).
   - **Edad mínima y ventana accionable estricta:** solo clasifica en `PRE_COSECHA` (`dt_corte - 7d <= hoy`) o `POR_DESBOTONAR` (`dt_desb - 7d <= hoy`) si `dias_sembrada >= 28`; eliminado el fallback al pool completo cuando `pool_ventana` (`prioridad_ventana <= 1`) está vacío, evitando rellenar cupos con camas en `PROXIMA` (`Crecimiento`).
2. `app/services/piloto_service.py`
   - `publicar_plano_piloto_a_movil`: omite camas con `< 28` días desde `fecha_siembra`.
   - `auto_cerrar_ciclos_piloto_vencidos`: limpia ciclos `PLANO_OFICIAL` prematuros (`< 28` días desde `fecha_siembra` sin desbotone, inicio, cortes ni pérdidas).
3. `tests/test_pil_sync_plano_oficial.py`
   - Agregada prueba `test_filtro_estricto_sin_camas_en_crecimiento` validando que camas de `11` días (incluso con `dias_desb = 5` anómalo) no entran al Plano Oficial ni a `publicar_plano_piloto_a_movil`, y que ciclos `PLANO_OFICIAL` prematuros sin capturas se limpian automáticamente.
   - Ajustada la ventana de siembras en `test_neyman_topes_dispersion_y_publicacion_movil` (`42 + ...` días) y el reenvío de `items` en `r_pub2` para probar deduplicación bajo la regla estricta de ventana accionable.

## Verificación ejecutada
1. **Pytest (aislado en `tmp_path`):**
   - Comando: `..\proyecto-planeacion\.venv\Scripts\python.exe -m pytest tests/test_pil_sync_plano_oficial.py tests/test_movil_pilotos_crud.py -q`
   - Resultado: `6 passed, 25 warnings in 5.67s`.
2. **Consistencia UI:**
   - Comando: `..\proyecto-planeacion\.venv\Scripts\python.exe scripts/check_ui_consistency.py`
   - Resultado: `UI Consistency Check OK (0 duplicados base ni estilos inline prohibidos).`
3. **Build Angular Producción:**
   - Comando: `npx ng build --configuration production`
   - Resultado: 0 errores y 0 advertencias (`Application bundle generation complete.`).

## Qué debe validar el Auditor
1. En **Precisión & Calibración** -> `Plano de Camas Piloto` (y tras `Re-sortear` / `Publicar a /movil`): verificar que todas las camas seleccionadas están en `POR_DESBOTONAR` o `PRE_COSECHA` (`>= 28` días desde siembra) y que ninguna cama recién sembrada (`Crecimiento`, ej. `11` días) entra como relleno.
2. En `/movil` -> `Camas Piloto` -> `Asignadas (Plano Oficial)`: confirmar que las camas prematuras sin capturas fueron depuradas y solo aparecen camas en ventana accionable.
