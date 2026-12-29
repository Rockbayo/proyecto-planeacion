# Informe de Entrega — Corrección `INT-SHELL-01`, `USR-RBAC-01`, `REG-DAT-01` y Nuevo Ticket `UI-SHELL-02`

- **Rama:** `feat/terraplan-premium`
- **Commits locales:** `0ca7b98` (`USR-UI-01`, `USR-RBAC-01`, `ONB-UX-01`, `PILOTO-UNIF-01`), `3f12f8c` (`INT-SHELL-01`, `REG-DAT-01`), `465f84b` (handoff anterior) y `e058d3e` (`UI-SHELL-02`)
- **Alcance:** Corrección de rechazos de auditoría en `INT-SHELL-01` (`/onboarding` Paso 1 y `/curvas` Tab 1), `USR-RBAC-01`, ejecución completa de `REG-DAT-01` (`/cluster-regional`) y corrección de `UI-SHELL-02` (`.global-err-banner` en `apex-shell`).

---

## 1. Resumen de Cambios Implementados

1. **`[UI-SHELL-02]` Evitar estiramiento de `.global-err-banner` en Flex Shell (`styles.scss`, `apex-shell.component.ts`):**
   - En `frontend-angular/src/styles.scss` (`@media (min-width: 1120px)`): excluido `.global-err-banner` de la regla flex de página mediante `.apex-canvas > *:not(router-outlet):not(.global-err-banner)`.
   - En `frontend-angular/src/app/core/layout/apex-shell.component.ts`: configurado `.global-err-banner { flex: 0 0 auto; display: flex; flex-direction: row; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 10px; }` para que el banner mantenga su altura compacta sin estirarse verticalmente ni empujar el contenido de la ruta.
2. **`[INT-SHELL-01]` Propagación Flex Global sin ViewEncapsulation (`styles.scss`, `apex-shell.component.ts`, `onboarding-wizard.component.ts`, `curvas.component.ts`):**
   - Movida la regla `@media (min-width: 1120px)` de `.apex-canvas > *` a `styles.scss` para que aplique a todos los `:host` de rutas sin bloqueo por `ViewEncapsulation.Emulated`.
   - En `onboarding-wizard.component.ts`: corregido selector `.onb-page` (antes `.onb-wrap`) + `:host` + `.onb-header-card { flex-shrink: 0; }` + `.onb-actions { margin-top: auto; }`.
   - En `curvas.component.ts`: eliminada restricción `min-height: clamp(260px, 40dvh, 520px)` en `.full-card` desktop, reemplazada por `flex: 1 1 0%; min-height: 0;`.
3. **`[REG-DAT-01]` Datos reales en `/cluster-regional` (`api/routers/admin_router.py`, `cluster-regional.component.ts`):**
   - `cumplimiento_presupuesto_pct`: cuando `PresupuestoProduccion` y `recepcion_diaria_poscosecha` no se traslapan en semanas (ej. `202701–202752` vs `202514–202650`), se calcula frente a la proyección de oferta `generar_forecast_3_tramos(f_db)` (igual que `/dashboard-sop`: `100.2%` en `CH`).
   - `per1_cumplimiento_pct`: alineado con `obtener_auditoria_per_banda` usando `MAX(semana_corte)` conciliado contra `recepcion_diaria_poscosecha` (`97.7%` en `CH`).
   - `cluster-regional.component.ts`: singularización `"1 grupo · 1 flor padre"` cuando el conteo es `1`.
4. **`[USR-RBAC-01]` (`app/core/auth.py`, `usuarios.component.ts`, `apex-shell.component.ts`, `app.routes.ts`):**
   - Matriz RBAC sincronizada con los 22 módulos y nombres exactos de `NAV_DOMAINS` (incluidos en `0ca7b98`).

---

## 2. Archivos Modificados

### Commit `e058d3e` (`UI-SHELL-02`)
- `frontend-angular/src/styles.scss`
- `frontend-angular/src/app/core/layout/apex-shell.component.ts`

### Commit `3f12f8c` (`INT-SHELL-01`, `REG-DAT-01`)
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
| Pruebas Backend (`3f12f8c`) | `..\proyecto-planeacion\.venv\Scripts\python.exe -m pytest tests/test_multifinca_isolation.py tests/test_rbac_movil_apk.py -q` | **14 passed** in `11.04s` |

---

## 4. Qué debe inspeccionar / validar el Auditor

1. **`UI-SHELL-02` (`.global-err-banner`):** Simular o disparar un error en `api.globalError` en desktop (`>= 1120px`) y verificar que `.global-err-banner` conserva su altura compacta (`flex: 0 0 auto`) con sus elementos en fila sin estirarse verticalmente.
2. **`REG-DAT-01` (`/cluster-regional`):** Verificar `Cumpl. Presupuesto & Plan` (`100,2%`), `PER 1 %` (`97,7%`) y singularización `"1 grupo · 1 flor padre"`.
3. **`INT-SHELL-01`:** Confirmar `gapPx === 12px` y `docHasVScroll === false` en `/onboarding` Paso 1, `/curvas` Tab 1 y `/precision-calibracion` Tab 3.
4. **`USR-RBAC-01`:** Confirmar la lista completa de módulos con nombres exactos del menú en `Usuarios & Roles`.
