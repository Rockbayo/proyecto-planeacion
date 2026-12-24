# Reporte P2 — Auditoría Frontend Angular y Contratos API (TerraPlan S&OP)

- **Fecha:** 2026-12-23
- **Rama activa:** `audit/p2-frontend-contratos` (creada desde `main` `f0ce656`, tag `pre-audit-sop-2026-12` intacto)
- **Respaldo congelado:** `backups/planeacion_pre_audit_20261223.db`
  - **SHA-256:** `44EB28CA2FE66F5656AD113AEF74BA7D8C715B32794961EE0FFD4E1118010289` (intacto)
- **Higiene Git y `tmp/`:** `data/planeacion.db` sin cambios rastreados, `data/seeds/` sin tocar, clon temporal `tmp/planeacion_regresion_cierre.db` eliminado al cerrar (`tmp/` vacío).

---

## 1. Cobertura de auditoría

- **Servicios e interceptores (`frontend-angular/src/app/core/`):**
  - `auth.interceptor.ts` (`L1–L37`), `auth.guard.ts` (`L1–L16`), `auth.service.ts` (`L1–L88`), `sop-api.service.ts` (`L1–L571`).
- **Escaneo global en `frontend-angular/src/`:**
  - `0` ocurrencias de `window.confirm`, `window.alert` o `roundHalf`.
  - Validados los `80` endpoints de `api/routers/*.py` frente a las llamadas `this.http.*` de `sop-api.service.ts`: **`0` desajustes de ruta/método (`CONTRACT_SCAN_DONE`)**.
  - Revisión de manejo de errores RxJS en `features/` (ej. `enraizamiento.component.ts` usa `catchError` dentro de `switchMap`; `authInterceptor` centraliza `401` -> `logout(false)`, `0/5xx` y ahora `TimeoutError`).

---

## 2. Hallazgos y remediación aplicada

| ID | Archivo:Líneas | Severidad | Causa raíz literal | Fix aplicado | Verificación |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `P2-01` | `sop-api.service.ts:L499-L503` | **Mayor** | Método muerto `getBackupUrl()` construía `?token=<JWT>` en query string, exponiendo tokens de sesión si se invocaba en enlaces/navegación. | Eliminado `getBackupUrl()`; la descarga oficial usa `downloadDbBackup()` (`HttpClient` + header `Authorization: Bearer`). | `CONTRACT_SCAN_DONE` + `ng build` en verde. |
| `P2-02` | `auth.interceptor.ts:L22-L36` | **Mayor** | Las peticiones HTTP no tenían `timeout(...)` RxJS ni manejo de `TimeoutError`, dejando spinners colgados si un endpoint pesado se bloqueaba. | Añadido `timeout(120000)` en `authInterceptor` y manejo explícito de `err?.name === 'TimeoutError'` vía `cache.notifyError(...)`. | `ng build --configuration production` (`NG_BUILD_EXIT=0`). |

---

## 3. Verificación final

- **Build Angular (`npx ng build --configuration production`):** `NG_BUILD_EXIT=0`.
- **Pruebas focalizadas de backend en clon aislado (`tmp/planeacion_regresion_cierre.db`, eliminado al cerrar, `PY_EXIT=0`):**
  - `PRAGMA integrity_check = ok`, `PRAGMA foreign_key_check = 0`
  - `test_enraizamiento` (`2/2`), `test_capacidad_finita_mva` (`13/13`), `test_balance_precision` (`2/2`), `test_corte_diario` (`1/1`), `test_usuarios_rbac` (`1/1`), `test_mapa_camas_ocupacion_fisica` (`3/3`) y `test_backup_endpoints` (ASGI `403` Operador + restore auditado): **`ALL_REGRESION_CIERRE_PASSED`**.

## 4. Dictamen

**`PASS` — P2 (Frontend Angular y contratos API) auditado y verificado sin bloqueos.**
