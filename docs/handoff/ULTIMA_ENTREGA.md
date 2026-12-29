# Informe de Entrega — Corrección `INT-SHELL-01`, `USR-RBAC-01` y Nuevo Ticket `REG-DAT-01`

- **Rama:** `feat/terraplan-premium`
- **Commits locales:** `0ca7b98` (`USR-UI-01`, `USR-RBAC-01`, `ONB-UX-01`, `PILOTO-UNIF-01`) y `3f12f8c` (`INT-SHELL-01` y `REG-DAT-01`)
- **Alcance:** Corrección de rechazos de auditoría en `INT-SHELL-01` (`/onboarding` Paso 1 y `/curvas` Tab 1), `USR-RBAC-01` y ejecución completa de `REG-DAT-01` (`/cluster-regional`).

---

## 1. Resumen de Cambios Implementados

1. **`[INT-SHELL-01]` Propagación Flex Global sin ViewEncapsulation (`styles.scss`, `apex-shell.component.ts`, `onboarding-wizard.component.ts`, `curvas.component.ts`):**
   - Movida la regla `@media (min-width: 1120px) { .apex-canvas > *:not(router-outlet) { display: flex; flex-direction: column; flex: 1 1 0%; min-height: 0; } }` a `styles.scss` para que aplique a todos los `:host` de rutas sin bloqueo por `ViewEncapsulation.Emulated`.
   - En `onboarding-wizard.component.ts`: corregido selector `.onb-page` (antes `.onb-wrap`) + `:host` + `.onb-header-card { flex-shrink: 0; }` + `.onb-actions { margin-top: auto; }`.
   - En `curvas.component.ts`: eliminada restricción `min-height: clamp(260px, 40dvh, 520px)` en `.full-card` desktop, reemplazada por `flex: 1 1 0%; min-height: 0;`.
2. **`[REG-DAT-01]` Datos reales en `/cluster-regional` (`api/routers/admin_router.py`, `cluster-regional.component.ts`):**
   - `cumplimiento_presupuesto_pct`: cuando `PresupuestoProduccion` y `recepcion_diaria_poscosecha` no se traslapan en semanas (ej. `202701–202752` vs `202514–202650`), se calcula frente a la proyección de oferta `generar_forecast_3_tramos(f_db)` (igual que `/dashboard-sop`: `100.2%` en `CH`).
   - `per1_cumplimiento_pct`: alineado con `obtener_auditoria_per_banda` usando `MAX(semana_corte)` conciliado contra `recepcion_diaria_poscosecha` (`97.7%` en `CH`).
   - `cluster-regional.component.ts`: singularización `"1 grupo · 1 flor padre"` cuando el conteo es `1`.
3. **`[USR-RBAC-01]` (`app/core/auth.py`, `usuarios.component.ts`, `apex-shell.component.ts`, `app.routes.ts`):**
   - Matriz RBAC sincronizada con los 22 módulos y nombres exactos de `NAV_DOMAINS` (incluidos en `0ca7b98`).

---

## 2. Archivos Modificados (`3f12f8c`)

- `api/routers/admin_router.py`
- `frontend-angular/src/styles.scss`
- `frontend-angular/src/app/core/layout/apex-shell.component.ts`
- `frontend-angular/src/app/features/cluster-regional/cluster-regional.component.ts`
- `frontend-angular/src/app/features/curvas/curvas.component.ts`
- `frontend-angular/src/app/features/onboarding/onboarding-wizard.component.ts`

---

## 3. Resultados de Verificación

| Verificación | Comando | Resultado |
|---|---|---|
| Build Producción Angular | `npx ng build --configuration production` | **OK** (exit code `0`, **0 errores, 0 warnings**) |
| Consistencia UI | `..\proyecto-planeacion\.venv\Scripts\python.exe scripts/check_ui_consistency.py` | **OK** (`0 duplicados base ni estilos inline prohibidos`) |
| Pruebas Backend | `..\proyecto-planeacion\.venv\Scripts\python.exe -m pytest tests/test_multifinca_isolation.py tests/test_rbac_movil_apk.py -q` | **14 passed** in `11.04s` |

---

## 4. Qué debe inspeccionar / validar el Auditor

1. **`REG-DAT-01` (`/cluster-regional`):** Verificar `Cumpl. Presupuesto & Plan` (`100,2%`), `PER 1 %` (`97,7%`) y singularización `"1 grupo · 1 flor padre"`.
2. **`INT-SHELL-01`:** Confirmar `gapPx === 12px` y `docHasVScroll === false` en `/onboarding` Paso 1, `/curvas` Tab 1 y `/precision-calibracion` Tab 3.
3. **`USR-RBAC-01`:** Confirmar la lista completa de módulos con nombres exactos del menú en `Usuarios & Roles`.
