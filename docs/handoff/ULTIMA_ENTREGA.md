# Informe de Entrega — Ticket `MOV-PIL-01` (`GestionPilotos` en `/movil` y APK Android)

- **Rama:** `feat/terraplan-premium`
- **Commit local:** `e5a4440`
- **Alcance:** Replicación completa del flujo operativo PowerApps `GestionPilotos` dentro de `/movil` (`Camas Piloto`) y backend `piloto_service.py` / `campo_router.py`, con cola offline-first, sincronización a `historico_curvas`, login por PIN numérico y validación Capacitor Android.

---

## 1. Resumen de Cambios Implementados (`e5a4440`)

1. **Backend (`app/services/piloto_service.py`, `api/routers/campo_router.py`, `api/routers/auth_router.py`, `api/main.py`):**
   - CRUD completo de ciclos piloto (`GET/POST /api/campo/piloto/ciclos`, `PATCH /api/campo/piloto/ciclos/{id}`, `POST .../finalizar`, `DELETE .../{id}`): densidad por defecto `87`, edición de `fecha_desbotone` y `fecha_inicio_produccion`, finalización a `'Terminado'` con integración automática a `historico_curvas` e invalidación de cachés S&OP/fenología, y borrado en cascada (`CicloPilotoPerdida` + `CicloPilotoCorte` + `CicloPiloto`).
   - Cortes (`POST /api/campo/piloto/ciclos/{id}/cortes`): soporta `numero_corte` (`1..15`), acumulador `Baldes × Ramos × Tallos` (`conteos`) y bloqueo anti-duplicado por corte dentro del ciclo.
   - Pérdidas (`POST/DELETE /api/campo/piloto/ciclos/{id}/perdidas`) con las 13 causales oficiales (`CAUSALES_OFICIALES`).
   - Autenticación ágil por PIN numérico corto (`POST /api/campo/movil-pin` / `/api/auth/login-pin`) manteniendo RBAC y JWT (`canal="apk"`).
2. **Frontend `/movil` y Cola Offline (`movil-campo.component.ts`, `offline-campo-queue.service.ts`, `sop-api.service.ts`):**
   - Pestaña **Camas Piloto**: buscador por `Bloque / Cama / Variedad`, filtro `Activos / Terminados / Todos`, escáner QR, sub-vistas `Crear`, `Editar` (con `Fecha Desbotone` y `Fecha Inicio Prod.`), `Registro de Cortes` (acumulador temporal `colConteosCama` Baldes × Ramos × Tallos, selector anti-duplicado y `Último Corte Registrado`), `Registro de Pérdidas`, y modales de confirmación para **Finalizar** y **Eliminar** en cascada.
   - `OfflineCampoQueueService`: soporte offline-first para creación, edición, finalización, cortes y pérdidas con auto-sincronización al reconectar.
3. **Capacitor Android:**
   - Verificado `npx cap add android` + `npx cap sync android` (`Sync finished in 0.164s`, sin versionar `android/` ya que se genera en `.github/workflows/android-apk.yml`).

---

## 2. Archivos Modificados (`e5a4440`)

- `api/main.py`
- `api/routers/auth_router.py`
- `api/routers/campo_router.py`
- `app/services/piloto_service.py`
- `frontend-angular/src/app/core/services/offline-campo-queue.service.ts`
- `frontend-angular/src/app/core/services/sop-api.service.ts`
- `frontend-angular/src/app/features/movil-campo/movil-campo.component.ts`
- `tests/test_movil_pilotos_crud.py`

---

## 3. Resultados de Verificación

| Verificación | Comando | Resultado |
|---|---|---|
| Pruebas Backend | `..\proyecto-planeacion\.venv\Scripts\python.exe -m pytest tests/test_movil_pilotos_crud.py tests/test_rbac_movil_apk.py tests/test_mipe_pro.py tests/test_plano_poscosecha.py -q` | **10 passed** in `7.97s` |
| Consistencia UI | `..\proyecto-planeacion\.venv\Scripts\python.exe scripts/check_ui_consistency.py` | **OK** (`0 duplicados base ni estilos inline prohibidos`) |
| Build Producción Angular | `npx ng build --configuration production` | **OK** (exit code `0`, **0 errores, 0 warnings**, `21.465 s`) |
| Capacitor Android Sync | `npx cap add android && npx cap sync android` | **OK** (`Sync finished in 0.164s`) |

---

## 4. Qué debe inspeccionar / validar el Auditor

1. En `/movil` → **Camas Piloto**: probar creación de ciclo (densidad `87`), edición de `Fecha Desbotone` / `Fecha Inicio Prod.`, registro de corte con acumulador `Baldes × Ramos × Tallos` (sin duplicar corte), registro/borrado de pérdida por causa, finalización (`Terminado` → `historico_curvas`) y eliminación en cascada. *(Commits locales en `feat/terraplan-premium`, sin `git push`).*
