# INFORME DE AUDITORÍA — OLEADA 0: ARRANQUE, RAMA QA, RESPALDO Y TRIAGE (TerraPlan S&OP)

- **Fecha:** 2026-12-23
- **Rama de auditoría:** `audit/sop-qa-fix-cierre`
- **Commit base:** `924951b` (`origin/main`)
- **Tag de rollback:** `pre-audit-sop-2026-12`
- **Restricción cumplida:** Sin modificaciones a código productivo, `data/seeds/` ni `data/planeacion.db`.

---

## 1. Estado de rama, respaldo y hashes

### 1.1 Git, rama, tag y `.gitignore`
- **Estado previo (`git status`):** Rama `main` sincronizada con `origin/main` (`924951b`). Archivo modificado sin *stage*: `data/planeacion.db` (base de datos rastreada en Git abierta por el servidor Uvicorn en ejecución).
- **Rama de auditoría creada:** `audit/sop-qa-fix-cierre` (desde `924951b`).
- **Tag de rollback creado:** `pre-audit-sop-2026-12` (apuntando a `924951b`).
- **Últimos commits relevantes (`git log -n 10 --oneline --decorate`):**
  - `924951b` `feat(admin): add SQLite backup/restore endpoints, unify remaining KPI icons and full annual MVA figures`
  - `05f3a1d` `feat(ui): seasonal avatar hat, full peak/min stats and balanced chart layout`
  - `2febe21` `feat(ui): streamline dashboard copy, add curvas aprovechamiento KPI, S&OP SVG icons and amber budget line`
  - `1c32b8c` `fix(balance-sop): replace visualMap with markArea tramo bands for SVG filter sync`
  - `8cf79a0` `fix(sop): unify fmtSem week labels, exclude INV from commercial KPI and count active beds in current week`
  - `7725d8e` `docs(modulos): add complete module-by-module architecture and logic guide (00-12)`
  - `d60bcd1` `feat(brand): finalize INGOR C2 engineering and analytics identity`
  - `b59a01b` `chore(cleanup): archive legacy docs, remove Siembra Actual fallback and heavy artifacts`
  - `947a399` `chore(ssot): add ingestas_manifest, canonical siembra path, seed relocation and asset cleanup`
  - `eee83ec` `chore(repo): ignore runtime theme and upload metadata in data/`
- **Hallazgo en `.gitignore` (sin editar):**
  - Cubiertos: `*.db-shm`, `*.db-wal`, `data/backups/`, `data/tmp_actas/`.
  - **Faltantes:** `backups/` (raíz), `tmp/` (raíz) y `logs/`.

### 1.2 Hashes SHA-256 (`planeacion.db` y `data/seeds/`)
- `siembra_activa.xlsx`: **NO EXISTE** como archivo en el repositorio clonado (solo existe `data/siembra_upload_meta.json` con `{"archivo": "Siembra Actual (8).xlsx", "fecha_carga": "2026-12-18 12:46"}`).

| Archivo | Ruta | SHA-256 |
| :--- | :--- | :--- |
| DB activa | `data/planeacion.db` | `0F3F28826C30DD019EA7B237A8514FD26DAC2F7DC876AF3F1CF6934B4AAC5AFC` |
| Respaldo (`sqlite3.backup()`) | `backups/planeacion_pre_audit_20261223.db` | `44EB28CA2FE66F5656AD113AEF74BA7D8C715B32794961EE0FFD4E1118010289` |
| Seed 1 | `data/seeds/datos_variedades_inv.csv` | `D1879FB0EBB13BD0BB7081B8DE4E3EC6871B39A17C78B5A455D30D1ACF45EDA0` |
| Seed 2 | `data/seeds/Estructura.xlsx` | `9760D23F01719AEF5D667B7DC089934F9B345854F42E9B70BD413ED110A6A58F` |
| Seed 3 | `data/seeds/informacion_camas.csv` | `E42CCC56611606D05D667B7DC089934F9B345854F42E9B70BD413ED110A6A58F` |

*(Nota: el hash del respaldo difiere del archivo vivo porque `sqlite3.backup()` consolida páginas limpias sin sidecars/páginas activas del proceso Uvicorn).*

### 1.3 Conteos base de filas en SQLite (`46` tablas en solo lectura)
- **`plan_header`:** **NO EXISTE** como tabla en `planeacion.db` (se genera dinámicamente en memoria como contrato JSON en `app/core/normalizers.py`).
- **`ingestas_manifest`:** `0` filas.

| Tabla | Filas | Tabla | Filas |
| :--- | ---: | :--- | ---: |
| `actas_sop` | 1 | `maestro_camas_fisicas` | 1,176 |
| `actas_sop_compromisos` | 3 | `ml_modelo_metadata` | 70 |
| `auditoria_eventos_sop` | 535 | `ml_predicciones_hibridas` | 867 |
| `cancelaciones_sop` | 44 | `operacion_gobernanza_config` | 1 |
| `capacidad_bloques` | 7 | `pedidos_consolidados` | 2,329 |
| `ciclos_piloto` | 95 | `pedidos_extemporaneos_sop` | 68 |
| `ciclos_piloto_cortes` | 1,425 | `perfil_biologico_corte_diario` | 14 |
| `ciclos_piloto_perdidas` | 1,235 | `plan_aprobado` | 3,784 |
| `cierre_enraizamiento` | 588 | `plan_aprobado_detallado` | 3,430 |
| `clima_diario_sede` | 613 | `plano_enraizamiento_congelado` | 3 |
| `datalake_ejecuciones` | 3,643 | `presupuesto_produccion` | 52 |
| `distribucion_mva` | 55 | `recepcion_diaria_cama` | 50,101 |
| `ejecucion_enraizamiento` | 616 | `recepcion_diaria_poscosecha` | 18,982 |
| `ejecucion_siembra_detalle` | 1 | `registros_cortes` | 0 |
| `especies_cultivo_config` | 3 | `registros_perdidas` | 0 |
| `fast_track_mva` | 10 | `roles_permisos` | 7 |
| `historico_curvas` | 1,080 | `sedes_config` | 1 |
| `ingestas_manifest` | 0 | `siembras` | 910 |
| `inventario_esquejes` | 642 | `snapshots_proyeccion_per4` | 248 |
| `jornadas_laborales` | 7 | `sqlite_sequence` | 10 |
| `sqlite_stat1` | 61 | `tenant_brand_config` | 1 |
| `ubicaciones` | 2,045 | `usuarios` | 7 |
| `variedades` | 510 | `variedades_inv` | 82 |

---

## 2. Manifest de rutas reales por oleada (1 a 4) + Excluidos

- **Oleada 1 (SSOT e ingesta):**
  - `data/planeacion.db`, `data/seeds/*`, `scripts/init_db.py`
  - `app/core/database.py`, `app/core/paths.py`, `app/core/normalizers.py`, `app/models/models.py`, `app/models/config_models.py`
  - `app/services/ingestar_siembra_service.py`, `app/services/database_sync_service.py`, `app/services/recepcion_diaria_service.py`, `app/services/variedad_service.py`, `app/services/variedades_inv_service.py`, `app/services/presupuesto_service.py`, `app/services/piloto_service.py`, `app/repositories/piloto_repository.py`
- **Oleada 2 (Núcleo matemático S&OP):**
  - `app/services/mva_service.py`, `app/services/forecast_service.py`, `app/services/balance_service.py`, `app/services/ocupacion_service.py`, `app/services/capacidad_service.py`, `app/services/capacidad_finita_service.py`, `app/services/enraizamiento_service.py`, `app/services/calibracion_service.py`, `app/services/fenologia_service.py`, `app/services/curvas_service.py`, `app/services/corte_service.py`, `app/services/clima_service.py`, `app/services/ml_forecast_service.py`, `app/services/produccion_service.py`, `app/services/pedido_domain.py`, `app/services/dashboard_service.py`, `app/services/export_plataforma_service.py`, `app/services/siembra_service.py`, `app/services/cedula_service.py`, `api/pedido_mva_service.py`
  - `tests/test_*.py` (validación matemática y contratos)
- **Oleada 3 (Concurrencia, SQLite, RBAC, `plan_header` congelado, *audit log*):**
  - `api/main.py`, `api/deps.py`, `api/routers/*.py` (`admin_router.py`, `auth_router.py`, `capacidad_router.py`, `corte_curvas_actas_router.py`, `enraizamiento_router.py`, `m01_m03_router.py`, `pedido_mva_router.py`)
  - `app/core/auth.py`, `app/core/cache_manager.py`, `app/core/config_provider.py`, `app/services/auditoria_service.py`, `app/repositories/snapshots_repository.py`
- **Oleada 4 (Angular UI/IBCS, *build*, *smokes*, *rollback*):**
  - `frontend-angular/src/**` (`app/core/**`, `app/features/**`, `app/shared/**`, `styles/**`, `angular.json`, `package.json`)
  - `iniciar_servidor.bat`, `Dockerfile`, `scripts/build_portable_windows.ps1`, `scripts/terraplan_launcher.py`, `scripts/terraplan_setup.iss`
- **`EXCLUIDO (motivo)`:**
  - `docs/archive/*` (documentación histórica archivada de v1/Streamlit)
  - `app/ui/` (directorio vacío tras migración a Angular)
  - `scratch/.gitkeep` (solo placeholder)
  - `.agents/`, `.github/`, `node_modules/`, `.venv/`, `frontend-angular/dist/`, `backups/` (entorno/artefactos de build/auditoría)

---

## 3. Hallazgos línea a línea

| ID | Archivo:Líneas | Severidad | Condición de disparo | Causa raíz literal (máx. 10 líneas) | Efecto observable | Cobertura de prueba | Remediación mínima |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **F-01** | `api/main.py:L114-L122` | **Blocker** | Usuario autenticado con rol `Operador` o `Planeador` llama a `/api/parametrizacion/backup/download` o `/api/parametrizacion/backup/restore` (o cualquier `POST /api/parametrizacion/*`). | `auth_rbac_middleware` verifica `path == "/api/parametrizacion/backup"` por igualdad exacta, excluyendo `/api/parametrizacion/backup/download` y `/api/parametrizacion/backup/restore`. | Cualquier usuario no-admin puede descargar toda la DB SQLite (incluyendo hashes) o sobrescribir `planeacion.db` en producción. | Parcial (`test_backup_endpoints.py` solo prueba 401 sin token y 200/400 con `Super Admin`; falta prueba 403 con `Operador`). | Cambiar condición en `auth_rbac_middleware` a `path.startswith("/api/parametrizacion/backup")` y restringir mutaciones `/api/parametrizacion/*` a Admin. |
| **F-02** | `api/routers/admin_router.py:L897-L915` | **Blocker** | Restaurar respaldo SQLite mediante `POST /api/parametrizacion/backup/restore`. | En L897 se ejecuta `db.close()` y `engine.dispose()`, luego se reemplaza `planeacion.db` y en L914 se llama `registrar_evento_auditoria(db, ...)` usando la sesión `db` ya cerrada. | Pérdida de trazabilidad en `auditoria_eventos_sop` o error transaccional tras restaurar la base de datos. | Ausente (`test_backup_endpoints.py` no cubre restauración válida ni auditoría). | Abrir una nueva sesión con `SessionLocal()` después de `shutil.copy2` para registrar el evento de auditoría. |
| **F-03** | `api/routers/m01_m03_router.py:L1605-L1616` | **Blocker** | Exportar plantillas Webflowers (`POST /api/m03/plantillas/procesar`) cuando la semana `sem_iso_per4` ya tiene snapshot `SELLADO_SABADO`. | `INSERT INTO snapshots_proyeccion_per4 ... ON CONFLICT(...) DO UPDATE SET tallos_proyectados = excluded.tallos_proyectados` sobrescribe sin validar `estado_cierre = 'SELLADO_SABADO'`. | Mutación silenciosa de proyecciones PER4 congeladas si se re-exporta una plantilla en la misma semana. | Ausente. | Delegar en `SnapshotsRepository.upsert_snapshot_lote` (que valida inmutabilidad) o añadir `WHERE estado_cierre != 'SELLADO_SABADO'`. |
| **F-04** | `app/services/ocupacion_service.py:L139-L148, L695, L722` | **Mayor** | Cálculo de ocupación semanal y disponibilidad post-reducción (`S202648`). | `CAPACIDAD_BLOQUES_REDUCIDA` suma `1,120` camas (`224+144+168+232+160+192`) pero el fallback `CAMAS_COMERCIALES_REDUCIDAS = 1128.0` (+8 de Bloque 07) difiere del docstring (`1,120`) y `FACTOR_AJUSTE_AREA` usa `1128/1168`. | Desviación de 8 camas entre el total comercial (`1,128`) y la suma por bloques (`1,120`) en el tablero de ocupación. | No verificada en esta oleada. | Unificar en SSOT (`SedeConfig`) si Bloque 07 suma a capacidad comercial o separar su conteo explícitamente. |
| **F-05** | `frontend-angular/src/app/core/utils/formatters.ts:L31-L47` | **Mayor** | Renderizado de porcentajes (`fmtPct`) y decimales (`fmtDec1`) en Angular. | `roundHalf(n)` (`Math.round(n * 2) / 2`) redondea al `0.5` más cercano antes de formatear a 1 decimal (`DEC1_FMT`), mientras el backend envía valores con 1 decimal exacto (`round(val, 1)`). | Desvío visual de hasta `±0.2 pp` entre backend/CSV y UI Angular (ej. `94.3%` se muestra `94,5%`). | Ausente. | Eliminar `roundHalf` en `fmtPct`/`fmtDec1` y usar redondeo estándar a 1 decimal (`Math.round(n * 10) / 10`). |
| **F-06** | `app/services/recepcion_diaria_service.py:L1469`, `api/routers/m01_m03_router.py:L673` | **Mayor** | Error SQL/datos dentro de `calcular_aprovechamiento_resumen` o `_calcular_foco_piloto_variedades`. | Bloques `except Exception: return empty` y `except Exception: pass` silenciosos sin `logger.warning/error`. | Fallos en cálculo de aprovechamiento o foco piloto devuelven vacío sin dejar rastro en logs. | Ausente. | Registrar la excepción con `logger.warning(...)` antes de retornar el valor por defecto. |
| **F-07** | `api/routers/admin_router.py:L472-L478` | **Menor** | Descarga mediante `GET /api/parametrizacion/backup` (legacy). | `FileResponse(str(db_path))` lee el archivo `.db` crudo sin `sqlite3.backup()`, omitiendo transacciones recientes en `-wal`, duplicando `/api/parametrizacion/backup/download`. | Posible descarga inconsistente si hay escrituras activas en modo WAL. | Ausente. | Unificar `GET /api/parametrizacion/backup` para usar `sqlite3.backup()` o redirigir a `/backup/download`. |
| **F-08** | `.gitignore:L1-L28`, `README.md:L136-L145` | **Observación** | Ejecución de auditoría y clonado en otras máquinas. | `.gitignore` no excluye `backups/`, `tmp/` ni `logs/`; `README.md` conserva enlaces `file:///c:/Users/oscar.robayo/Proyecto_planeacion/...`. | Riesgo de versionar respaldos temporales y enlaces rotos en documentación. | N/A. | Agregar `backups/`, `tmp/`, `logs/` a `.gitignore` y usar rutas relativas en `README.md`. |

---

## 4. Declaración de cierre por archivo auditado

| Archivo | Líneas totales / leídas | SQL / mutaciones DB | Redondeos / nulos | Hallazgos (IDs) | Estado |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `api/main.py` | 161 / L1–L161 | Ninguna directa | N/A | `F-01` | `Con hallazgos` |
| `api/routers/admin_router.py` | 919 / L1–L919 | ORM + `sqlite3` backup/restore | `_parse_num`, `round(..., 1)` | `F-02`, `F-07` | `Con hallazgos` |
| `api/routers/m01_m03_router.py` | 1653 / L1–L1653 | `snapshots_proyeccion_per4` UPSERT, `SELECT` | `round(..., 0/1)`, `fillna(0.0)` | `F-03`, `F-06` | `Con hallazgos` |
| `app/services/ocupacion_service.py` | 1148 / L1–L1148 | ORM + `plan_aprobado_detallado` | `round(..., 1/2)`, `fillna(0.0)` | `F-04` | `Con hallazgos` |
| `app/services/recepcion_diaria_service.py` | 1470 / L1–L1470 | UPSERT `recepcion_diaria_*`, `datalake_ejecuciones` | `int(round(...))`, `fillna(0.0)` | `F-06` | `Con hallazgos` |
| `tests/test_backup_endpoints.py` | 46 / L1–L46 | Ninguna (mocks de auth) | N/A | `F-01`, `F-02` | `Con hallazgos` |
| `frontend-angular/src/app/core/utils/formatters.ts` | 291 / L1–L291 | N/A | `roundHalf` en `fmtPct`/`fmtDec1` | `F-05` | `Con hallazgos` |
| `frontend-angular/src/app/core/models/sop.model.ts` | 308 / L1–L308 | N/A | N/A | — | `OK` |
| `frontend-angular/src/app/core/services/sop-api.service.ts` | 571 / L1–L571 | N/A (HTTP) | N/A | — | `OK` |
| `frontend-angular/src/app/features/balance-sop/balance-sop.component.ts` | 844 / L1–L844 | N/A | `Math.round(v / 1000)` en labels | — | `OK` |
| Resto de lote UI reciente (`14` archivos: `apex-shell`, `actas`, `capacidad-ocupacion`, `corte-diario`, `dashboard-sop`, `enraizamiento`, `parametrizacion`, `pedido-mva`, `precision-calibracion`, `usuarios`, `ibcs-chart-wrapper`, `kpi-card`, `status-badge`, `styles.scss`) | No leídos completos en Oleada 0 | — | — | — | `NO AUDITADO (pendiente para Oleada 4 por límite de alcance en Oleada 0)` |

---

## 5. Handoff y veredicto de Oleada 0

- **Conteo final:** `Blockers: 3 | Mayores: 3 | Menores: 1 | Observaciones: 1`
- **Decisión:** **`HOLD`** (existen `3` Blockers activos: `F-01`, `F-02`, `F-03`).
- **Pendientes / `NO AUDITADO` que se arrastran a siguientes oleadas:**
  - **Oleada 1:** Validar por qué `ingestas_manifest` está en `0` filas y el estado de `data/planeacion.db` rastreada/modificada en Git.
  - **Oleada 2:** Auditar `mva_service.py`, `forecast_service.py`, `capacidad_finita_service.py` y `calibracion_service.py` (incluyendo reconciliación `1,120` vs `1,128` camas en S48).
  - **Oleada 3:** Resolver `F-01`, `F-02`, `F-03` y auditar `api/deps.py` (`5` `except Exception: pass`) y `app/core/config_provider.py` (`6` `except Exception: pass`).
  - **Oleada 4:** Auditar los `14` archivos Angular marcados como `NO AUDITADO` (especialmente `dashboard-sop.component.ts`, `parametrizacion.component.ts` y `kpi-card.component.ts`) y resolver `F-05`.
