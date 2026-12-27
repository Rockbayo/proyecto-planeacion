# Informe de Entrega — Fase T4 (Suite Autónoma de Campo)

- **Rama:** `feat/terraplan-premium`
- **Commit de implementación:** `ef52820`
- **Fase / Alcance:** **Fase T4 — Suite Autónoma de Campo** (Mano de Obra, Planes de Aspersión/MIPE y Captura Móvil de Camas Piloto y Corte), según `docs/BLUEPRINT_TERRAPLAN_PREMIUM.md`, sin tocar `main` ni `deploy/regional-planning`.

---

## 1. Resumen de Cambios Implementados

1. **Persistencia & Servicios de Campo (`app/services/campo_suite_service.py`, `api/routers/campo_router.py`, `api/main.py`):**
   - Tablas SQLite idempotentes por sede (`campo_mano_obra_plan`, `campo_aspersion_mipe`, `campo_captura_movil`):
   - **Mano de Obra (MO):** `GET /api/campo/mano-obra`, `POST /api/campo/mano-obra`, `DELETE /api/campo/mano-obra/{item_id}` (control semanal por labor, brecha de operarios y presupuesto estimado).
   - **Aspersión & MIPE:** `GET /api/campo/mipe`, `POST /api/campo/mipe`, `PATCH /api/campo/mipe/{orden_id}/estado` (programación fitosanitaria por bloque, producto, dosis, responsable y cierre `APLICADA`/`CANCELADA`).
   - **Captura Móvil (Piloto & Corte):** `GET /api/campo/captura-movil`, `POST /api/campo/captura-movil` (registro rápido en invernadero por bloque/nave/lado/cama, variedad, tallos cosechados, descarte y causal oficial de merma).
2. **Componente Standalone `CampoSuiteComponent` (`frontend-angular/src/app/features/campo-suite/campo-suite.component.ts`):**
   - Construido 100% con variables CSS semánticas (`--bg-surface`, `--bg-subtle`, `--border-subtle`, `--text-primary`, `--tp-brand-primary`, `.apex-card`, `.apex-btn`) y diseño responsive/táctil para móviles en invernadero.
   - 3 sub-vistas: **Captura Móvil (Piloto & Corte)**, **Mano de Obra (MO)** y **Planes Aspersión & MIPE**.
3. **Integración (`sop-api.service.ts`, `app.routes.ts`, `apex-shell.component.ts`):**
   - Ruta `/campo-suite` bajo permiso `Capacidad y Ocupación`, visible en `Operación & Campo` y en `Ctrl+K` Command Palette.

---

## 2. Archivos Modificados / Creados

- `app/services/campo_suite_service.py` *(creado)*
- `api/routers/campo_router.py` *(creado)*
- `api/main.py` *(modificado)*
- `frontend-angular/src/app/core/services/sop-api.service.ts` *(modificado)*
- `frontend-angular/src/app/features/campo-suite/campo-suite.component.ts` *(creado)*
- `frontend-angular/src/app/app.routes.ts` *(modificado)*
- `frontend-angular/src/app/core/layout/apex-shell.component.ts` *(modificado)*
- `tests/test_campo_suite.py` *(creado)*

---

## 3. Resultados de Verificación

| Verificación | Comando | Resultado |
|---|---|---|
| Build Producción Angular | `npx ng build --configuration production` | **OK** (exit code `0`; `campo-suite-component` sin warnings; persisten únicamente los 2 warnings previos de Fase T1 en `apex-shell` y `login`) |
| Consistencia UI | `..\proyecto-planeacion\.venv\Scripts\python.exe scripts/check_ui_consistency.py` | **OK** (`0 duplicados base ni estilos inline prohibidos`) |
| Pruebas Backend (aisladas en `tmp/`) | `pytest tests/test_campo_suite.py tests/test_whatif_per_auditoria.py tests/test_onboarding_plantillas.py tests/test_racama_v2_contracts.py -q` | **11 passed** in `7.58s` |

---

## 4. Qué debe inspeccionar / validar el Auditor

1. **Exclusividad vs. Portabilidad:**
   - Según `docs/BLUEPRINT_TERRAPLAN_PREMIUM.md`, la Suite Autónoma de Campo (MO, MIPE y Captura Móvil) es un diferenciador comercial de **TerraPlan** (no requerido en RP, aunque el componente `campo-suite.component.ts` cumple 100% con variables CSS semánticas por si se decidiera portar en el futuro).
   - `apex-shell.component.ts` es **exclusivo de TerraPlan (NO portar a RP)**.
2. **Validación visual y funcional en navegador / vista móvil:**
   - Abrir `/campo-suite` desde `Operación & Campo` o `Ctrl+K`.
   - Probar en viewport móvil (`~390px`) la pestaña **Captura Móvil** (botones táctiles, autocompletado de variedades y causales, registro y tabla).
   - Probar creación/eliminación en **Mano de Obra (MO)** y programación/cierre (`Aplicada`) en **Planes Aspersión & MIPE**.
