# Última Entrega — `[APK-UX-08]`

## Alcance Implementado
- **Ticket:** `[APK-UX-08]` (6 camas por pantalla, cabecera compacta, barra `[Buscar] [QR] [+ Nuevo]` unificada y tope de 30 camas piloto activas por defecto).
- **Ramas actualizadas y subidas a `origin`:**
  - `staging/terraplan` (`feat/terraplan-premium`): commit `90d71a0`
  - `deploy/regional-planning`: commit `8313cb1` (respetando identidad Regional Planning sin menciones visibles a TerraPlan ni INGOR)

## Archivos Modificados
1. `app/models/config_models.py`: valor por defecto de `piloto_max_camas_activas` actualizado de `24` a `30`.
2. `app/core/database.py`: migración idempotente `DEFAULT 30` y actualización de `operacion_gobernanza_config` (`24 -> 30`).
3. `app/services/piloto_service.py`: fallback `or 30` en los 3 lookups de `max_act`.
4. `api/routers/m01_m03_router.py`: fallback `or 30` en `_generar_plano_camas_piloto`.
5. `frontend-angular/src/app/features/precision-calibracion/precision-calibracion.component.ts`: contadores actualizados con fallback `|| 30`.
6. `frontend-angular/src/styles.scss`: `.mv-act-btn` ajustado a `40px` y `.mv-page` con `gap: 5px`.
7. `frontend-angular/src/app/features/movil-campo/movil-campo.component.ts`:
   - Cabecera compacta con título dinámico (`TerraPlan Campo ({{ activeTabTitle() }})` en `staging/terraplan` y `Regional Planning Campo ({{ activeTabTitle() }})` en `deploy/regional-planning`).
   - Eliminación de la fila redundante `CAPTURA DE CAMAS PILOTO` + `N asignadas`.
   - Barra única `[Buscar] [QR] [+ Nuevo]`.
   - Carrusel horizontal de 6 camas por pantalla (`ciclosPaginas6`, indicador `1–6 de N`).
   - En `deploy/regional-planning`: uso exclusivo de `RpLogoComponent` y footer `Regional Planning · Ejecución de Campo`.

## Resultados de Verificación
- **En `staging/terraplan` (`90d71a0`):**
  - `pytest tests/test_pil_sync_plano_oficial.py tests/test_movil_pilotos_crud.py tests/test_rbac_movil_apk.py -q`: `10 passed`
  - `scripts/check_ui_consistency.py`: `UI Consistency Check OK`
  - `npx ng build --configuration production`: 0 errores, 0 warnings
  - `npx cap sync android`: `Sync finished in 0.143s` (`@capacitor-mlkit/barcode-scanning@9.0.0`)
- **En `deploy/regional-planning` (`8313cb1`):**
  - `pytest tests/test_pil_sync_plano_oficial.py tests/test_movil_pilotos_crud.py tests/test_rbac_movil_apk.py -q`: `10 passed, 33 warnings in 10.85s`
  - `scripts/check_ui_consistency.py`: `UI Consistency Check OK (0 duplicados base ni estilos inline prohibidos).`
  - `npx ng build --configuration production`: 0 errores, 0 warnings
  - `npx cap sync android`: `Sync finished in 0.354s` (`@capacitor-mlkit/barcode-scanning@9.0.0`)
