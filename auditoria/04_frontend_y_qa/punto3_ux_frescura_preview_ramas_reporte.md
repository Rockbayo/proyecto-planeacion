# Reporte Punto 3 — Alerta de Frescura en M01, Vista Previa Excel y Limpieza de Ramas

- **Fecha:** 2026-12-24
- **Rama de trabajo:** `audit/prod-review-sop` (desde `main` `84a59f5`)
- **Tag de resguardo:** `pre-audit-sop-2026-12` (intacto)
- **Respaldo congelado:** `backups/planeacion_pre_audit_20261223.db` (`SHA-256: 44EB28CA2FE66F5656AD113AEF74BA7D8C715B32794961EE0FFD4E1118010289`, intacto)

---

## 1. Cambios implementados en Frontend Angular

| Mejora | Archivo | Detalle |
| :--- | :--- | :--- |
| Aviso de actualización de datos en Resumen Ejecutivo | `frontend-angular/src/app/features/dashboard-sop/dashboard-sop.component.ts`, `app/core/upload_validator.py`, `frontend-angular/src/app/features/parametrizacion/parametrizacion.component.ts` | Consulta `getEstadoIngestas()` al iniciar y muestra un banner compacto descartable solo cuando faltan registros o vencen las fuentes operativas (`siembra_activa`/`recepcion_diaria` > 7 días, `camas_piloto` > 14 días). `Presupuesto Comercial` (anual Oct–Dic) y `Pedido Consolidado MVA` (post-aprobación propagación) solo alertan si no tienen datos; se elimina jerga técnica (`M02`, `frescura`, `SSOT`). |
| Vista previa previa a carga en `Capacidad & Ocupación` | `frontend-angular/src/app/features/capacidad-ocupacion/capacidad-ocupacion.component.ts` | Integra `previewExcelUpload(file)` + `ConfirmModalService` antes de `uploadSiembraActual(file)` (mostrando nombre, tamaño KB, filas y hojas). |
| Vista previa previa a carga en `Plan Maestro & MVA (Actas)` | `frontend-angular/src/app/features/actas/actas.component.ts` | Integra `previewExcelUpload(file)` + `ConfirmModalService` antes de `uploadActasPlan(file)` (mostrando nombre, tamaño KB, filas y hojas). |

---

## 2. Limpieza de ramas remotas

- **Referencias obsoletas depuradas (`git remote prune origin`):** `chore/opt-cierre-sop`, `chore/pendientes-cierre-sop`, `docs/manual-pdf-ilustrado`, `docs/manual-pdf-ilustrado-v4`, `feat/admin-brand-profile-toggle`, `feat/whitelabel-regional-planning-ui`, `fix/recepcion-batch-count`, `fix/sop-empalme-t1-t2`.
- **Rama remota eliminada:** `fix/ci-pythonpath` (ya mergeada en `main`).
- **Ramas activas conservadas:** `main`, `audit/prod-review-sop` y `lab/prod-sop`.

---

## 3. Verificación

- `npx ng build --configuration production` en `frontend-angular/`: **`0` errores** (`10.307 s`).
- **CI remoto:** Pendiente de ejecución en PR #22 hacia `main` (`backend-tests` + `frontend-build`).
