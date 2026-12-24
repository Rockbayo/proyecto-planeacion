# INFORME DE AUDITORÍA — OLEADA 3: CONCURRENCIA, SQLITE, RBAC Y GOBIERNO (TerraPlan S&OP)

- **Fecha:** 2026-12-23
- **Rama de auditoría:** `audit/sop-qa-fix-cierre` (tag `pre-audit-sop-2026-12`)
- **Respaldo base:** `backups/planeacion_pre_audit_20261223.db`
- **Restricción cumplida:** Cero modificaciones a código productivo, `data/seeds/` y `data/planeacion.db`.

---

## 1. Hallazgos línea a línea (Oleada 3)

| ID | Archivo:Líneas | Severidad | Condición de disparo | Causa raíz literal (máx. 10 líneas) | Efecto observable | Cobertura de prueba | Remediación mínima |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **O3-01** (`F-01` ampliado) | `api/main.py:L114-L122` | **Blocker** | Usuario autenticado con rol `Operador` o `Planeador` llama a `/api/parametrizacion/backup/download`, `/api/parametrizacion/backup/restore`, o cualquier `POST/DELETE /api/parametrizacion/*` (excepto `/logo`). | `auth_rbac_middleware` usa igualdad exacta `path == "/api/parametrizacion/backup"` y no restringe el prefijo `/api/parametrizacion/backup/` ni las rutas mutantes de `/api/parametrizacion/*` ni `/api/enraizamiento/historico/corregir` ni `/api/corte-diario/temporadas`. | Exfiltración completa de `planeacion.db` (incluyendo hashes bcrypt y `session_jti`) y sobrescritura arbitraria de la BD por usuarios no administradores. | Parcial (`test_backup_endpoints.py` no prueba `403` con `Operador`). | Cambiar a `path.startswith("/api/parametrizacion/backup")` y exigir rol Admin en mutaciones de parametrización y Planeador/Admin en configuración operativa. |
| **O3-02** (`F-02` re-verificado) | `api/routers/admin_router.py:L897-L915` | **Blocker** | Restauración de respaldo mediante `POST /api/parametrizacion/backup/restore`. | En `L897` se ejecuta `db.close()` y `engine.dispose()`; tras reemplazar `planeacion.db` con `shutil.copy2`, en `L914` se invoca `registrar_evento_auditoria(db, ...)` sobre la sesión `db` cerrada. | Falla o se pierde el registro de auditoría en `auditoria_eventos_sop` tras una restauración crítica de la BD. | Ausente. | Abrir una sesión nueva con `SessionLocal()` tras reemplazar el archivo y cerrar en `finally`. |
| **O3-03** (`F-03` re-verificado) | `api/routers/m01_m03_router.py:L1605-L1616` | **Blocker** | Exportar plantillas Webflowers (`POST /api/m03/plantillas/procesar`) en una semana que ya tiene snapshot `SELLADO_SABADO`. | Ejecuta `INSERT INTO snapshots_proyeccion_per4 ... ON CONFLICT(...) DO UPDATE SET tallos_proyectados = excluded.tallos_proyectados` sin verificar `estado_cierre = 'SELLADO_SABADO'`. | Permite sobrescribir silenciosamente proyecciones PER4 inmutables saltándose `SnapshotsRepository.upsert_snapshot_lote`. | Ausente. | Delegar en `SnapshotsRepository.upsert_snapshot_lote(...)` o condicionar `WHERE estado_cierre != 'SELLADO_SABADO'`. |
| **O3-04** | `api/deps.py:L57-L69`, `api/routers/m01_m03_router.py:L36, L101` | **Blocker** | Consulta de ocupación física en M01 Dashboard (`/api/m01/dashboard`). | `api/deps.py:L65` (`_aplicar_capacidad_operativa`) calcula `camas_occ = float(ocupacion_fisica.get("camas_fisicas_ocupadas") or 0)` (incluyendo `INV`) y compara contra `202648` fijo, mientras `capacidad_service.py:L68` usa `camas_comerciales_ocupadas` (sin `INV`). | M01 Dashboard divide camas físicas totales (con `INV`) entre capacidad comercial (`1,120`), inflando el `%` de ocupación respecto a M04 Capacidad. | Débil (`test_capacidad_finita_mva.py:test_11` prueba solo `capacidad_service`, no `api.deps`). | Unificar importando `_aplicar_capacidad_operativa` desde `app.services.capacidad_service` y eliminar el duplicado en `api/deps.py`. |
| **O3-05** | `api/routers/corte_curvas_actas_router.py:L712`, `api/pedido_mva_service.py:L842, L854`, `api/routers/pedido_mva_router.py:L80-L120` | **Blocker** | Descargar contrapropuesta (`/api/actas/plan/contrapropuesta/export`), preview ERP (`/api/pedido-mva/erp-preview`) o export ERP (`tipo=extemporaneo` / `cancelacion`). | `corte_curvas_actas_router.py:L712` usa `pd.ExcelWriter(buf, engine="xlsxwriter")`, y `pedido_mva_service.py:L842, L854` llaman a `pedido_domain.exportar_matriz_estandar_erp` (que usa `engine="xlsxwriter"`), paquete ausente en `requirements.txt`. | Error 500 `ModuleNotFoundError: No module named 'xlsxwriter'` en 4 endpoints de exportación/preview. | Ausente. | Reemplazar `engine="xlsxwriter"` por `engine="openpyxl"`. |
| **O3-06** | `app/core/auth.py:L21-L72`, `api/routers/admin_router.py:L690-L756` | **Mayor** | Deshabilitar usuario (`PATCH /api/parametrizacion/usuarios/{id}` con `activo=false`), cambiar rol o restaurar backup SQLite. | `_SESSION_JTI_CACHE` cachea en memoria el `jti` por `username`; ni `patch_parametrizacion_usuario` ni `post_parametrizacion_backup_restore` invalidan `_SESSION_JTI_CACHE` ni limpian `u.session_jti`. | Un usuario deshabilitado o degradado de rol conserva sesión activa hasta 12 horas (`ttl_seconds=43200`), y tras `restore` quedan sesiones fantasma en RAM. | Ausente. | Exponer `invalidate_session_jti(username=None)` en `auth.py` y llamarla al desactivar/cambiar rol o restaurar BD. |
| **O3-07** | `api/deps.py:L17`, `app/core/auth.py:L14-L18` | **Mayor** | Invocar `_current_actor()` fuera de request autenticado o desplegar sin `SOP_AUTH_SECRET`. | `_CURRENT_ACTOR` tiene default `"admin"` (`Rol Administrador`), y `_TOKEN_SECRET` tiene secreto literal fijo `"planning-sop-v2-enterprise-secret-2026"`. | Atribución errónea de auditoría a `"admin"` en tareas internas y tokens forjables si no se configura `SOP_AUTH_SECRET` en producción. | Ausente. | Usar default `"system"` en `_CURRENT_ACTOR` y advertir/exigir `SOP_AUTH_SECRET` en entorno productivo. |
| **O3-08** | `api/routers/enraizamiento_router.py:L492` | **Mayor** | Aprobar ejecución de enraizamiento (`POST /api/enraizamiento/ejecucion/aprobar`). | Llama `aprobar_ejecucion_y_descontar_inventario(sem, df_ejec, df_inv)` sin pasar `db=db`, abriendo una segunda sesión `SessionLocal()` concurrente mientras la sesión del request está abierta. | Riesgo de bloqueo SQLite (`database is locked`) bajo WAL si hay escrituras previas en la misma petición. | Ausente. | Pasar `db=db` o cerrar transacción previa antes de invocar la función. |
| **O3-09** | `api/deps.py:L102,113,139,168,206`, `api/pedido_mva_service.py:L80,102,561,737`, `app/core/config_provider.py:L79,92,123,170,179,243`, `admin_router.py:L308,364` | **Mayor** | Errores en lectura de clima, capacidad, JSON de configuración o limpieza de archivos. | Múltiples bloques `except Exception: pass` sin logging (`5` en `deps.py`, `4` en `pedido_mva_service.py`, `6` en `config_provider.py`, `2` en `admin_router.py`, `19` detectados por escaneo en `enraizamiento_service.py`). | Degradación silenciosa a fallbacks (`1128`, `0.0`, `{}`) sin trazabilidad en logs de servidor. | Ausente. | Reemplazar `pass` por `logger.warning(...)` con contexto del fallo. |
| **O3-10** | `app/services/auditoria_service.py:L55-L70` | **Menor** | Consultar `obtener_historial_auditoria` cuando `auditoria_eventos_sop` tiene 0 filas. | Siembra 7 eventos ficticios fechados `2026-11-18` con IPs `10.10.31.42` y genera HTML inline con estilos embebidos en el DataFrame retornado. | Datos semilla sintéticos en bitácora si la tabla se vacía y acoplamiento HTML en servicio de dominio. | Ausente. | Eliminar siembra ficticia o marcarla explícitamente como inicialización de sistema. |

---

## 2. Auditoría de tests de seguridad, RBAC y concurrencia

| Archivo de test | Veredicto | Mocks / Fixtures | Hallazgo de calidad y prueba negativa faltante |
| :--- | :--- | :--- | :--- |
| `tests/test_usuarios_rbac.py` (L1–27) | **Débil** | `SessionLocal()` real sin `TestClient`. | Solo valida que `get_usuarios_rbac(db)` devuelve claves `kpis` y cachea `< 25ms`. **No** prueba login, JWT/JTI, revocación de sesión, creación/edición de usuarios ni rechazo `403` para `Operador`/`Planeador`. |
| `tests/test_backup_endpoints.py` (L1–46) | **Débil** | `patch` de `decode_access_token` y `verify_active_session_jti` como `Super Admin`. | Solo prueba `401` sin header, `200` en `/backup/download` y `400` con archivo inválido en `/backup/restore`. **No** prueba `403` con rol `Operador` (por eso dejó pasar `F-01`), ni restauración válida + verificación de `auditoria_eventos_sop` (`F-02`). |
| `tests/test_actas_plan_maestro.py` (L1–27) | **Débil** | `SessionLocal()` real. | Solo prueba `get_actas(db)` y latencia `< 25ms`. **No** prueba `upload`, `contrapropuesta/export` (donde falla `xlsxwriter`), ni validación `100% ± 0.1%` de `post_actas_mva_guardar`. |
| `tests/test_parametrizacion.py` (L1–31) | **Débil** | `SessionLocal()` real. | Solo prueba lectura de `get_parametrizacion` y `get_public_brand`. **No** prueba mutaciones RBAC ni validación de entrada (`_parse_num`). |

---

## 3. Declaración de cierre por archivo (Oleada 3)

| Archivo | Líneas totales / leídas | SQL / mutaciones DB | Redondeos / nulos / `except: pass` | Hallazgos (IDs) | Estado |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `api/main.py` | 161 / L1–L161 | Ninguna directa | Warmup en thread daemon | `O3-01` (`F-01`) | `Con hallazgos` |
| `api/deps.py` | 212 / L1–L212 | Lee `SedeConfig` | `_clean_val` (`NaN -> 0.0`), `5` `except: pass` | `O3-04`, `O3-07`, `O3-09` | `Con hallazgos` |
| `api/pedido_mva_service.py` | 885 / L1–L885 | `DELETE`+`INSERT` `PedidoExtemporaneoSOP`, `CancelacionSOP` | `4` `except: pass`, `engine="xlsxwriter"` | `O3-05`, `O3-09` | `Con hallazgos` |
| `api/routers/admin_router.py` | 919 / L1–L919 | ORM + `sqlite3` backup/restore | `2` `except: pass`, sesión cerrada en `L914` | `O3-02` (`F-02`), `F-07`, `O3-09` | `Con hallazgos` |
| `api/routers/auth_router.py` | 87 / L1–L87 | `session_jti`, `AuditoriaEventoSOP` | Login/logout con try/except logueado | — | `OK` |
| `api/routers/capacidad_router.py` | 144 / L1–L144 | Delegado a `capacidad_service` / `ocupacion_service` | `_clean_val` | — | `OK` |
| `api/routers/corte_curvas_actas_router.py` | 910 / L1–L910 | `DistribucionMVA`, `Variedad` | `engine="xlsxwriter"` (`L712`) | `O3-05`, `O3-01` | `Con hallazgos` |
| `api/routers/enraizamiento_router.py` | 804 / L1–L804 | Delegado a `enraizamiento_service` + `AuditoriaEventoSOP` | `SessionLocal` implícita en `L492` | `O3-08`, `O3-01` | `Con hallazgos` |
| `api/routers/m01_m03_router.py` | 1653 / L1–L1653 | `snapshots_proyeccion_per4` UPSERT | `1` `except: pass` (`L673`) | `O3-03` (`F-03`), `O3-04`, `O3-09` | `Con hallazgos` |
| `api/routers/pedido_mva_router.py` | 135 / L1–L135 | Delegado a `api/pedido_mva_service.py` | `_clean_val` | `O3-05` | `Con hallazgos` |
| `app/core/auth.py` | 382 / L1–L382 | `Usuario`, `RolPermiso`, `session_jti` | `_SESSION_JTI_CACHE` sin invalidación | `O3-06`, `O3-07` | `Con hallazgos` |
| `app/core/cache_manager.py` | 61 / L1–L61 | Ninguna | No invalida `_SESSION_JTI_CACHE` | `O3-06` | `Con hallazgos` |
| `app/core/config_provider.py` | 534 / L1–L534 | `TenantBrandConfig`, `SedeConfig`, `EspecieCultivoConfig`, `OperacionGobernanzaConfig` | `6` `except: pass` | `O3-09` | `Con hallazgos` |
| `app/services/auditoria_service.py` | 101 / L1–L101 | `INSERT`/`SELECT` `AuditoriaEventoSOP` | Semilla ficticia + HTML | `O3-10` | `Con hallazgos` |
| `app/repositories/snapshots_repository.py` | 205 / L1–L205 | `snapshots_proyeccion_per4` con `SnapshotInmutableError` | `COALESCE` | — | `OK` |
| `app/services/enraizamiento_service.py` | 4036 / Escaneo automatizado (sin lectura integral L1–L4036) | Múltiples tablas de enraizamiento | Escaneo: `19` `except: pass` (`L38,154,204,367,849,1055,1855,2005,2026,2231,2303,2426,2432,2471,2521,3118,3181,3303,3341`), `9` `SessionLocal()` (`L31,2188,2333,3079,3147,3263,3386,3514,3554`) | — | `NO AUDITADO (lectura integral pendiente por volumen de 4,036L)` |
| `app/services/produccion_service.py` | 838 / Escaneo automatizado | — | Escaneo: `1` `except: pass` (`L806`), `0` `SessionLocal()` | — | `NO AUDITADO (pendiente por límite de alcance)` |
| `app/services/siembra_service.py` | 839 / Escaneo automatizado | — | Escaneo: `1` `except: pass` (`L413`), `0` `SessionLocal()` | — | `NO AUDITADO (pendiente por límite de alcance)` |
| `app/services/cedula_service.py` | 451 / Escaneo automatizado | — | Escaneo: `1` `except: pass` (`L64`), `0` `SessionLocal()` | — | `NO AUDITADO (pendiente por límite de alcance)` |

---

## 4. Handoff y veredicto de Oleada 3

- **Conteo final (Oleada 3):** `Blockers: 5 | Mayores: 4 | Menores: 1 | Observaciones: 0`
- **Decisión:** **`HOLD`** (`O3-01` RBAC bypass en backup/restore y parametrización, `O3-02` auditoría con sesión cerrada, `O3-03` sobrescritura de `SELLADO_SABADO`, `O3-04` discrepancia ocupación `INV` en M01 vs M04, `O3-05` `xlsxwriter` faltante en 4 endpoints).
- **Arrastres a Oleada 4 (Angular UI/IBCS, *build*, *smokes*, *rollback*):**
  - Auditar los `14` archivos Angular pendientes de Oleada 0 + configuración de build/empaquetado (`iniciar_servidor.bat`, `Dockerfile`, `scripts/*`), y verificar el impacto visual de `O3-04` y `F-05` (`roundHalf`).
  - Mantener en lista de cierre los `4` servicios pesados no leídos íntegramente (`enraizamiento_service.py`, `produccion_service.py`, `siembra_service.py`, `cedula_service.py`).
