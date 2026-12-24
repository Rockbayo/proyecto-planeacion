# Reporte de Cierre de Pendientes en `main` — TerraPlan S&OP

- **Rama de trabajo:** `chore/pendientes-cierre-sop` (base `main` `6e2bcd6` / `d08436f`)
- **Tag de rollback:** `pre-audit-sop-2026-12` (intacto)
- **Respaldo congelado:** `backups/planeacion_pre_audit_20261223.db` (`SHA-256: 44EB28CA2FE66F5656AD113AEF74BA7D8C715B32794961EE0FFD4E1118010289`)

---

## 1. Clasificación y resolución de las 8 advertencias de `pytest` (Run `51492310601`)

| # | Origen | Advertencia | Clasificación | Estado / Acción |
| :-: | :--- | :--- | :--- | :--- |
| 1 | `api/main.py:51` | `DeprecationWarning: on_event is deprecated, use lifespan event handlers instead.` | Código del repositorio | **Corregida:** migrado `@app.on_event("startup")` a `lifespan=_lifespan` (`asynccontextmanager`). |
| 2 | `fastapi/applications.py:4744` (disparada por `api/main.py:51`) | `DeprecationWarning: on_event is deprecated...` | Código del repositorio (caller) | **Corregida:** eliminada al migrar `api/main.py` a `lifespan`. |
| 3 | `app/services/calibracion_service.py:152` | `DeprecationWarning: datetime.datetime.utcnow() is deprecated...` (`esp_row.updated_at`) | Código del repositorio | **Corregida:** reemplazada por `datetime.now(timezone.utc).replace(tzinfo=None)`. |
| 4 | `app/services/calibracion_service.py:162` | `DeprecationWarning: datetime.datetime.utcnow() is deprecated...` (`gob_row.updated_at`) | Código del repositorio | **Corregida:** reemplazada por `datetime.now(timezone.utc).replace(tzinfo=None)`. |
| 5–6 | `fastapi/telemetry/_api.py:10` | `DeprecationWarning: The opentelemetry._logs module is deprecated since version 1.46.0...` | Dependencia externa (`fastapi` / `opentelemetry`) | **Documentada:** proviene del paquete `fastapi` upstream, sin uso directo en el código del repo. |
| 7–8 | `fastapi/testclient.py:1` | `StarletteDeprecationWarning: Using httpx with starlette.testclient is deprecated; install httpx2 instead.` | Dependencia externa (`fastapi` / `starlette` / `httpx`) | **Documentada:** proviene del wrapper `TestClient` de `fastapi`/`starlette` en CI (`requirements-ci.txt`). |

---

## 2. Identidad white-label del clúster (6 fincas, multi-cultivo)
- **`app/core/normalizers.py`:** agregada la paleta `'cluster-agro'` a `VALID_PALETTES` y el helper `obtener_perfil_whitelabel()` gobernado por variables de entorno (`SOP_BRAND_PROFILE`, `SOP_BRAND_NAME`, `SOP_APP_TITLE`, `SOP_APP_SUBTITLE`, `SOP_BRAND_MONOGRAM`, `SOP_BRAND_PALETTE`, `SOP_CLUSTER_FINCAS=6`, `SOP_CLUSTER_CULTIVOS=Rosa,Clavel,Statice,Gypsophila,Crisantemo`).
- **`api/routers/admin_router.py`:** `brand_dict` aplica el perfil white-label cuando está activo y deshabilita logos propietarios (`logo_disponible = False`, `logo_path = ""`), manteniendo intacto el comportamiento por defecto de **TerraPlan** cuando `SOP_BRAND_PROFILE` no se define.
- **`frontend-angular/src/styles/_tokens-apex-ibcs.scss`:** agregados tokens `[data-palette='cluster-agro']` (modos `light` y `dark`).

---

## 3. Auditoría de datos en `tests/` y `auditoria/`
- **`tests/`:** 0 correos reales, 0 IPs productivas, 0 rutas locales absolutas sensibles y 0 nombres reales de fincas; `test_ingesta_recepcion_granular.py` utiliza fixture sintético anonimizado (`VarSinteticaA/B/C`, fecha aislada `2099-11-20`).
- **`auditoria/`:** sin credenciales ni datos reales de fincas; únicamente se citan referencias históricas ya remediadas (`O3-10` sobre `10.10.31.42` eliminada de `auditoria_service.py`) y rutas de referencia documentales.

---

## 4. Manual operativo base
- Creado `docs/manual_usuario_sop.md` con estructura lista para exportar a PDF cubriendo RBAC (`Operador`/`Planeador`/`Admin`), Planeación S&OP (52/13 semanas, MVA, `SELLADO_SABADO`), Recepción Diaria y Enraizamiento, Conciliación PER4, Respaldo/Restauración/Rollback y configuración white-label del clúster.

---

## 5. Verificación local aislada
- **`-W default` sobre clon temporal (`tmp/planeacion_ci_test.db`, eliminado al cerrar):**
  - `PASS white-label profile checks`
  - `REPO_DEPRECATION_WARNINGS: 0`
  - `PRAGMA integrity_check`: `[('ok',)]`
  - `PRAGMA foreign_key_check`: `0`
- **Frontend Angular:** `npx ng build --configuration production` → `NG_BUILD_EXIT=0` (`23.301 s`).
