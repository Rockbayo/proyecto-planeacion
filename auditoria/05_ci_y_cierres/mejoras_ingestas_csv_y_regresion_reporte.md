# Reporte de Cierre — Endurecimiento CSV y Suite de Regresión (PRs #17 y #18)

- **Fecha:** 2026-12-24
- **Rama de trabajo:** `audit/prod-review-sop` → `main` (`763d551` y `126305c`)
- **Tag de resguardo:** `pre-audit-sop-2026-12` (intacto)
- **Respaldo congelado:** `backups/planeacion_pre_audit_20261223.db` (`SHA-256: 44EB28CA2FE66F5656AD113AEF74BA7D8C715B32794961EE0FFD4E1118010289`, intacto)

---

## 1. PR #17 — Endurecimiento de exportaciones CSV (`cfc5c9b` → `763d551`)

- **Objetivo:** Unificar la generación de CSV en Angular, proteger contra *CSV formula injection* y estandarizar nombres de descarga con fecha.
- **Archivos modificados:**
  - `frontend-angular/src/app/core/utils/formatters.ts`: protección contra *formula injection*, encabezado `sep=,`, nombres con estampa de fecha y helper unificado `toCsvRow`.
  - `frontend-angular/src/app/features/actas/actas.component.ts`
  - `frontend-angular/src/app/features/capacidad-ocupacion/capacidad-ocupacion.component.ts`
  - `frontend-angular/src/app/features/corte-diario/corte-diario.component.ts`
  - `frontend-angular/src/app/features/usuarios/usuarios.component.ts`
- **CI remoto en `main` (Run `51604896416`):** `completed / success`.

---

## 2. PR #18 — Suite de pruebas de regresión S&OP (`ddc1973` → `126305c`, Punto 1)

- **Objetivo:** Cubrir con pruebas automatizadas los flujos críticos agregados en la revisión de producción.
- **Archivo creado:** `tests/test_mejoras_cierre_sop.py` (`160` líneas, `4` tests):
  1. Validación de archivos en `upload_validator` (extensión, tamaño y firma/cabecera).
  2. Contratos de `/api/ingestas/estado` y `/api/ingestas/preview`.
  3. Reglas RBAC `Planeador` vs `Operador` sobre `/api/parametrizacion/*`.
  4. Solapamiento de tramos `T1/T2` y alternancia de perfil de marca (`terraplan` / `regional_planning`).
- **CI remoto en `main` (Run `51606620051`):** `completed / success`.

---

## 3. Dictamen

**`PASS` — Ambos lotes verificados en CI (`backend-tests` y `frontend-build` en verde) e integrados en `main`.**
