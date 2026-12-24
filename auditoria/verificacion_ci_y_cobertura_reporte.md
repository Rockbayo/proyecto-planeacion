# Verificación CI (`57b44f4`) e Inventario de Cobertura — TerraPlan S&OP

- **Fecha:** 2026-12-23
- **Rama y commit base:** `main` en `57b44f439d468496c09cb80ba3b524db30df5bda`
- **Tag de rollback:** `pre-audit-sop-2026-12` (presente)
- **Respaldo congelado:** `backups/planeacion_pre_audit_20261223.db`
  - **SHA-256:** `44EB28CA2FE66F5656AD113AEF74BA7D8C715B32794961EE0FFD4E1118010289` (intacto)
- **Higiene:** `git status -s` limpio, `tmp/` vacío, sin modificaciones en `app/`, `api/`, `frontend-angular/`, `data/seeds/` ni `data/planeacion.db`.

---

## 1. Estado del CI para `57b44f4`

- **`gh` CLI local:** `False` (no existe `gh` autenticado en el entorno local; la descarga de logs por API REST requiere autenticación).
- **Run en GitHub Actions (`Rockbayo/proyecto-planeacion`):**
  - **Run ID:** `51481431558`
  - **URL directa:** https://github.com/Rockbayo/proyecto-planeacion/actions/runs/51481431558
  - **Estado global:** `completed` — **`failure`**
- **Desglose por job:**
  - `frontend-build` (Job `159094690555`): `completed` -> **`success`** (`npm ci` + `npx ng build --configuration production`).
  - `backend-tests` (Job `159094691110`): `completed` -> **`failure`** en **Step 5: `Run pytest against isolated DB clone`** (`SOP_DB_PATH=/tmp/planeacion_ci.db INGOR_DB_PATH=/tmp/planeacion_ci.db pytest tests/`).
- **Pasos exactos para ver el primer `FAILED` / `ERROR`:**
  1. Abrir https://github.com/Rockbayo/proyecto-planeacion/actions/runs/51481431558 en el navegador (sesión GitHub autenticada) -> seleccionar el job **`backend-tests`** -> expandir **Step 5 (`Run pytest against isolated DB clone`)**.
  2. O desde terminal con GitHub CLI autenticado (`gh auth login`):
     `gh run view 51481431558 --log-failed`

---

## 2. Inventario de archivos no revisados línea a línea en el ciclo actual

*(Excluidos explícitamente: `app/services/enraizamiento/`, `app/services/enraizamiento_service.py`, `siembra_service.py`, `produccion_service.py`, `cedula_service.py`, y los 4 archivos core `auth.interceptor.ts`, `auth.guard.ts`, `auth.service.ts`, `sop-api.service.ts`.)*

### 2.1 `app/services/` (ordenado de mayor a menor)

| Líneas | Archivo |
| :---: | :--- |
| 1,478 | `app/services/recepcion_diaria_service.py` |
| 1,320 | `app/services/mva_service.py` |
| 1,148 | `app/services/ocupacion_service.py` |
| 785 | `app/services/fenologia_service.py` |
| 654 | `app/services/calibracion_service.py` |
| 632 | `app/services/ml_forecast_service.py` |
| 617 | `app/services/capacidad_finita_service.py` |
| 589 | `app/services/capacidad_service.py` |
| 533 | `app/services/corte_service.py` |
| 373 | `app/services/forecast_service.py` |
| 366 | `app/services/clima_service.py` |
| 358 | `app/services/curvas_service.py` |
| 346 | `app/services/piloto_service.py` |
| 343 | `app/services/pedido_domain.py` |
| 334 | `app/services/database_sync_service.py` |
| 296 | `app/services/variedades_inv_service.py` |
| 278 | `app/services/dashboard_service.py` |
| 256 | `app/services/ingestar_siembra_service.py` |
| 205 | `app/services/presupuesto_service.py` |
| 176 | `app/services/export_plataforma_service.py` |
| 132 | `app/services/variedad_service.py` |
| 115 | `app/services/balance_service.py` |
| 81 | `app/services/auditoria_service.py` |
| 0 | `app/services/__init__.py` |

### 2.2 `api/routers/` (ordenado de mayor a menor)

| Líneas | Archivo |
| :---: | :--- |
| 1,666 | `api/routers/m01_m03_router.py` |
| 928 | `api/routers/admin_router.py` |
| 910 | `api/routers/corte_curvas_actas_router.py` |
| 822 | `api/routers/enraizamiento_router.py` |
| 144 | `api/routers/capacidad_router.py` |
| 135 | `api/routers/pedido_mva_router.py` |
| 87 | `api/routers/auth_router.py` |
| 1 | `api/routers/__init__.py` |

### 2.3 `frontend-angular/src/app/features/` (ordenado de mayor a menor)

| Líneas | Archivo |
| :---: | :--- |
| 1,494 | `frontend-angular/src/app/features/enraizamiento/enraizamiento.component.ts` |
| 1,109 | `frontend-angular/src/app/features/capacidad-ocupacion/capacidad-ocupacion.component.ts` |
| 899 | `frontend-angular/src/app/features/dashboard-sop/dashboard-sop.component.ts` |
| 879 | `frontend-angular/src/app/features/precision-calibracion/precision-calibracion.component.ts` |
| 866 | `frontend-angular/src/app/features/curvas/curvas.component.ts` |
| 861 | `frontend-angular/src/app/features/parametrizacion/parametrizacion.component.ts` |
| 844 | `frontend-angular/src/app/features/balance-sop/balance-sop.component.ts` |
| 831 | `frontend-angular/src/app/features/actas/actas.component.ts` |
| 788 | `frontend-angular/src/app/features/pedido-mva/pedido-mva.component.ts` |
| 578 | `frontend-angular/src/app/features/usuarios/usuarios.component.ts` |
| 532 | `frontend-angular/src/app/features/corte-diario/corte-diario.component.ts` |
| 306 | `frontend-angular/src/app/features/login/login.component.ts` |

### 2.4 Scripts en `scripts/` y `data/seeds/`

- **`scripts/` (`4` archivos):**
  - `scripts/build_portable_windows.ps1` (`122` líneas, `6,290` B)
  - `scripts/terraplan_launcher.py` (`115` líneas, `3,530` B)
  - `scripts/terraplan_setup.iss` (`39` líneas, `1,539` B)
  - `scripts/init_db.py` (`17` líneas, `519` B)
- **`data/seeds/` (`3` archivos):**
  - `data/seeds/datos_variedades_inv.csv` (`6,974` B)
  - `data/seeds/Estructura.xlsx` (`36,629` B)
  - `data/seeds/informacion_camas.csv` (`49,206` B)
