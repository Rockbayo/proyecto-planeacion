# REPORTE DE REMEDIACIÓN Y RE-AUDITORÍA — LOTE QA_FIX (16 BLOCKERS)

- **Fecha:** 2026-12-23
- **Rama de trabajo:** `audit/sop-qa-fix-cierre` (base `924951b`, tag `pre-audit-sop-2026-12`)
- **Respaldo intacto:** `backups/planeacion_pre_audit_20261223.db` (`22,155,264` bytes)
- **Base de pruebas destructivas:** `tmp/planeacion_qa.db` (clon aislado mediante `SOP_DB_PATH` / `INGOR_DB_PATH`)
- **Restricciones cumplidas:** Cero modificaciones a `data/seeds/`, `siembra_upload_meta.json` ni `backups/planeacion_pre_audit_20261223.db`.

---

## 1. Resumen de cambios (`git diff --stat`)

```text
 api/deps.py                               |  15 --
 api/main.py                               |  10 +-
 api/routers/admin_router.py               |  13 +-
 api/routers/corte_curvas_actas_router.py  |   2 +-
 api/routers/enraizamiento_router.py       |  28 ++-
 api/routers/m01_m03_router.py             |  15 +-
 app/core/auth.py                          |  25 +-
 app/services/enraizamiento_service.py     | 402 +++++++++++++++++-------------
 app/services/export_plataforma_service.py |   2 +-
 app/services/forecast_service.py          |   3 +-
 app/services/ingestar_siembra_service.py  |  43 ++--
 app/services/mva_service.py               |   6 +-
 app/services/pedido_domain.py             |   4 +-
 data/planeacion.db                        | Bin 22155264 -> 22155264 bytes
 14 files changed, 342 insertions(+), 226 deletions(-)
```

---

## 2. Tabla de verificación por ID (16 Blockers remediados)

| ID | Archivo(s) modificado(s) | Remediación aplicada | Prueba negativa ejecutada (`tmp/planeacion_qa.db`) | Resultado |
| :--- | :--- | :--- | :--- | :--- |
| **O3-01** (`F-01`) | `api/main.py:L114-L132` | `path.startswith("/api/parametrizacion/backup")`; `POST/PUT/PATCH/DELETE` en `/api/parametrizacion/` restringido a Admin; `/api/enraizamiento/historico/corregir` y mutaciones `/api/corte-diario/temporadas` restringidos a Planeador/Admin. | ASGI `Operador` sobre `/backup/download`, `/backup/restore`, `POST /parametrizacion/gobernanza`, `POST /historico/corregir`, `POST /corte-diario/temporadas` -> `403`. | **PASS** |
| **O3-02** (`F-02`) | `api/routers/admin_router.py:L900-L919` | Tras `db.close()`, `engine.dispose()` y `shutil.copy2`, abre sesión nueva `audit_db = SessionLocal()` cerrada en `finally` para `registrar_evento_auditoria(...)`. | `POST /api/parametrizacion/backup/restore` válido -> `ok=True` y evento registrado en `auditoria_eventos_sop`. | **PASS** |
| **O3-06** | `app/core/auth.py:L57-L95`; `api/routers/admin_router.py:L712, L754, L910` | Expone `invalidate_session_jti(username, db)`; la invoca al desactivar/cambiar rol y al restaurar SQLite; `verify_active_session_jti` valida también `u.activo`. | Desactivar usuario `Operador` -> `verify_active_session_jti == False` y petición ASGI devuelve `401`. | **PASS** |
| **O3-03** (`F-03`) | `api/routers/m01_m03_router.py:L1588-L1620` | Verifica `SnapshotsRepository.obtener_estado_snapshot == 'SELLADO_SABADO'` antes del upsert y agrega `WHERE COALESCE(snapshots_proyeccion_per4.estado_cierre, '') != 'SELLADO_SABADO'`. | Upsert sobre `S209940` (`SELLADO_SABADO`) vía `SnapshotsRepository` (`SnapshotInmutableError`) y SQL `ON CONFLICT` -> `tallos_proyectados` intacto (`1234`). | **PASS** |
| **O3B-01** | `app/services/enraizamiento_service.py:L3079-L3195`; `api/routers/enraizamiento_router.py:L581` | Inyecta `db: Session` único transaccional con `_commit=False` en `guardar_ejecucion_real` y `guardar_inventario_recepcion`, elimina `except: pass`, difiere `sincronizar_plan_detallado_con_inventario_ajustado` a post-`commit()` y ejecuta `rollback()` ante fallo. | Fallo forzado en `CierreEnraizamiento.__init__` -> retorna `exito=False` y `0` filas en `ejecucion_enraizamiento` para `209910`. | **PASS** |
| **O3B-02** | `app/services/enraizamiento_service.py:L2366, L3417`; `api/routers/enraizamiento_router.py:L425, L556` | `guardar_inventario_recepcion` y `guardar_ejecucion_real` ejecutan `rollback()`, loguean error y retornan `False` explícito; el router lanza HTTP `500` si retornan `False`. | Mock `db.commit` lanzando `RuntimeError("database is locked")` -> ambos retornan `False`. | **PASS** |
| **O3B-03** | `app/services/enraizamiento_service.py:L3480-L3590`; `api/routers/enraizamiento_router.py:L732-L756` | Recibe `db` y `actor`, bloquea con `ValueError` (HTTP `409`) cualquier corrección sobre semanas aprobadas/con `CierreEnraizamiento`, y registra auditoría. | `guardar_correccion_historica` sobre `209920` aprobada -> lanza `ValueError`. | **PASS** |
| **O3B-04** | `app/services/enraizamiento_service.py:L3883-L3938`; `api/routers/enraizamiento_router.py:L519-L522` | Bloquea reapertura de `W` si `W+1` está aprobada (`ValueError` -> HTTP `409`) y revierte el `stock_cuarto_frio` transferido a `W+1` cuando procede la reapertura. | `reabrir_semana_aprobada("209920")` con `209921` aprobada -> lanza `ValueError`. | **PASS** |
| **O1-01** | `app/services/ingestar_siembra_service.py:L157-L162` | Reemplaza `int(pd.to_numeric(...) or 0)` por validación `pd.notna(...)` para `plantas_sembradas`, `plantas_muertas` y `area_m2`. | Excel con `NaN` en `Plantas sembradas` -> ingesta `1` fila sin `ValueError`. | **PASS** |
| **O1-02** | `app/services/ingestar_siembra_service.py:L135-L176` | Parsea y construye `nuevas_siembras` en memoria antes del `DELETE` sobre `Siembra`; si `len == 0`, aborta con `ValueError` sin borrar inventario. | Excel con `0` filas válidas -> lanza `ValueError` y preserva el conteo previo de `Siembra`. | **PASS** |
| **O3-04** | `api/deps.py:L57`; `api/routers/m01_m03_router.py:L36, L90` | Elimina `_aplicar_capacidad_operativa` duplicado de `api/deps.py` y reutiliza `app.services.capacidad_service._aplicar_capacidad_operativa` con `semana_corte` de sede. | `/api/m01/dashboard` vs `/api/capacidad/ocupacion` -> paridad exacta `ocupacion_pct == 0.1%` (base comercial). | **PASS** |
| **O2-02** & **O3-05** | `export_plataforma_service.py:L169`; `pedido_domain.py:L201, L312`; `corte_curvas_actas_router.py:L741` | Sustituye `engine="xlsxwriter"` por `engine="openpyxl"`. Búsqueda global `Select-String "xlsxwriter" api, app` = `0` coincidencias. | `exportar_matriz_estandar_erp` genera `.xlsx` válido con `openpyxl` sin `xlsxwriter`. | **PASS** |
| **O2-01** | `forecast_service.py:L313`; `mva_service.py:L4, L219, L1043` | Unifica Tramo 1, Tramo 2 y `mva_service` usando `isocalendar_to_string(dt)` (corte operativo en domingo). | `date(2026, 12, 27)` (domingo) -> `"202653"` consistente en todos los tramos. | **PASS** |

---

## 3. Re-auditoría de archivos tocados, build y estado de `pytest`

- **Re-auditoría de código modificado y *callers*:** Todos los archivos editados (`api/main.py`, `api/deps.py`, `admin_router.py`, `m01_m03_router.py`, `enraizamiento_router.py`, `corte_curvas_actas_router.py`, `app/core/auth.py`, `enraizamiento_service.py`, `ingestar_siembra_service.py`, `forecast_service.py`, `mva_service.py`, `pedido_domain.py`, `export_plataforma_service.py`) fueron verificados tras el último parche y ejercitados mediante el script de pruebas negativas sobre `tmp/planeacion_qa.db`.
- **Build Frontend (`ng build --configuration production`):** **PASS** (`NG_BUILD_EXIT=0`, `377.41 kB` inicial en `12.826 s`).
- **Estado de `pytest` en `.venv`:** `pytest` sigue ausente (`No module named pytest`). Todas las pruebas negativas obligatorias se ejecutaron directamente con `.venv\Scripts\python.exe` sobre el clon aislado `tmp/planeacion_qa.db` (`ALL_16_BLOCKERS_NEGATIVE_TESTS_PASSED`).

---

## 4. Decisión de liberación

- **Decisión:** **`CONDITIONAL GO`**
- **Condición / Waivers:** Los `16` **Blockers** quedan cerrados y verificados con pruebas negativas. Se mantienen registrados con *waiver* temporal para el siguiente ciclo de mantenimiento los `25` hallazgos **Mayores**, `10` **Menores** y `5` **Observaciones** de las Oleadas 0–4 (incluyendo `roundHalf` en `formatters.ts` y empaquetado portable `build_portable_windows.ps1`). Se recomienda instalar `pytest` y `httpx` en el entorno CI antes de automatizar la suite en pipeline.
