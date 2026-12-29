# Última Entrega — `[RP-SYNC-02]` Sincronización Cierre CH & `/movil` hacia `deploy/regional-planning`

- **Rama:** `deploy/regional-planning` (commit de implementación: `5494106`)
- **Alcance:** Ticket `[RP-SYNC-02]` (`CH-FEN-01`, `CH-CAL-01`, `MOV-PIL-01`, `PIL-SYNC-01`, `PIL-AUTO-01`, `MOV-BOR-01`, `MOV-UX-03`, `MOV-UX-04`, `MOV-UX-05`, `PIL-FIL-01`) sincronizado desde `origin/staging/terraplan` sin pisar `data/planeacion.db` ni activos de marca de Regional Planning (sin push a remoto; pendiente de auditoría).

## Archivos sincronizados y adaptados
- **Backend & Modelos (`api/*`, `app/*`):** `api/main.py`, `api/routers/auth_router.py`, `api/routers/campo_router.py`, `api/routers/m01_m03_router.py`, `app/core/database.py`, `app/core/normalizers.py`, `app/models/config_models.py`, `app/models/models.py`, `app/services/clima_service.py`, `app/services/fenologia_service.py`, `app/services/mva_service.py`, `app/services/piloto_service.py`.
- **Frontend & Marca RP (`frontend-angular/src/app/*`):**
  - `core/models/sop.model.ts`, `core/services/auth.service.ts`, `core/services/offline-campo-queue.service.ts`, `core/services/sop-api.service.ts` (fallback de marca adaptado a `'Regional Planning'`).
  - `features/login/login.component.ts`: agregado tab `Ingreso Operario (PIN)` y redirección automática `isMovilOnly() ? '/movil' : '/dashboard-sop'` conservando `rp-logo` y `login-bg.jpg`.
  - `features/movil-campo/movil-campo.component.ts`: adaptado título `Regional Planning Móvil` y placeholder `QR: regionalplanning://cama?b=...`, manteniendo íconos SVG, Desbotone 1-toque, lenguaje simple, borradores persistentes y Poka-Yoke.
  - `features/precision-calibracion/precision-calibracion.component.ts`: indicadores DLI/DIF y Plano de Camas Piloto (Neyman + dispersión + publicación a `/movil`).
  - Conservados intactos `_tokens-apex-ibcs.scss`, `apex-shell.component.ts`, `onboarding-wizard.component.ts`, `parametrizacion.component.ts`, `capacitor.config.ts` (`Regional Planning Campo`), `iniciar_servidor.bat` y `data/planeacion.db`.
- **Pruebas:** `tests/test_ch_fenologia_calidad.py`, `tests/test_movil_pilotos_crud.py`, `tests/test_pil_sync_plano_oficial.py`, `tests/test_capacidad_finita_mva.py`, `tests/test_mejoras_cierre_sop.py`, `tests/test_racama_v2_contracts.py`.

## Verificación ejecutada
1. **Pytest (aislado en `tmp_path`):**
   - Comando: `..\proyecto-planeacion\.venv\Scripts\python.exe -m pytest tests/test_ch_fenologia_calidad.py tests/test_movil_pilotos_crud.py tests/test_pil_sync_plano_oficial.py tests/test_rbac_movil_apk.py tests/test_capacidad_finita_mva.py tests/test_mejoras_cierre_sop.py tests/test_racama_v2_contracts.py -q`
   - Resultado: `36 passed, 33 warnings in 19.68s`.
2. **Consistencia UI:**
   - Comando: `..\proyecto-planeacion\.venv\Scripts\python.exe scripts/check_ui_consistency.py`
   - Resultado: `UI Consistency Check OK (0 duplicados base ni estilos inline prohibidos).`
3. **Build Angular Producción:**
   - Comando: `npx ng build --configuration production`
   - Resultado: 0 errores y 0 advertencias (`Application bundle generation complete.`).
4. **Capacitor Android Sync & APK:**
   - Comando: `npx cap add android` + `npx cap sync android` (limpiando `frontend-angular/android/` al finalizar).
   - Resultado: `Sync finished in 0.141s`. *(Nota: no hay Android SDK instalado localmente en este equipo para ejecutar `.\gradlew.bat assembleDebug`, por lo que la compilación `.apk` queda validada por `.github/workflows/android-apk.yml`.)*

## Qué debe validar el Auditor
1. Confirmar identidad 100% Regional Planning (paleta Navy-Cobalto, `rp-logo`, `login-bg.jpg`, `Regional Planning Móvil`, `QR: regionalplanning://cama?b=...`) y cero textos visibles a `TerraPlan` o `INGOR`.
2. Validar en `deploy/regional-planning` los flujos de CH (fenología, DLI/DIF, Plano Oficial) y `/movil` (login PIN, Desbotone 1-toque, Cortes, Pérdidas, borradores offline).
