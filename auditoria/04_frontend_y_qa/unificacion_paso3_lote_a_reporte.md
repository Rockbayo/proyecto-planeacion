# Reporte de Unificación UI — Paso 3 (Lote A: `dashboard-sop`, `balance-sop`, `actas`)

- **Fecha:** 2026-12-24
- **Rama de trabajo:** `audit/prod-review-sop` (desde `main` `0483691`)
- **Tag de resguardo:** `pre-audit-sop-2026-12` (intacto)
- **Respaldo congelado:** `backups/planeacion_pre_audit_20261223.db` (`SHA-256: 44EB28CA2FE66F5656AD113AEF74BA7D8C715B32794961EE0FFD4E1118010289`, intacto)

---

## 1. Utilidades globales añadidas en `styles.scss`

- `.u-m-0`, `.u-mb-0`, `.u-mb-6`, `.u-mb-8`, `.u-mb-10`, `.u-mb-12`, `.u-err-msg`
- `.u-flex-end`, `.u-flex-row`, `.u-pointer`, `.u-hidden`
- `.u-muted-lbl`, `.u-link-primary`, `.u-empty-cell`, `.u-tot-row`, `.u-card-compact`, `.u-scroll-padded`

---

## 2. Módulos migrados (Lote A)

- `dashboard-sop.component.ts`: eliminados 4 `style="..."` estáticos inline por `.u-link-primary`, `.u-muted-lbl`, `.u-flex-row`, `.u-err-msg`.
- `balance-sop.component.ts`: eliminados 11 `style="..."` estáticos inline e integrado `ToastService` en `procesarPlantillas()`.
- `actas.component.ts`: eliminados 12 `style="..."` estáticos inline e integrado `ToastService` en `setStatus()` para todas las acciones de Plan Maestro y MVA.

---

## 3. Verificación

- `npx ng build --configuration production` (`frontend-angular/`): **`0` errores** (`10.807 s`).
- **CI remoto:** Pendiente de ejecución en PR #29 hacia `main`.
