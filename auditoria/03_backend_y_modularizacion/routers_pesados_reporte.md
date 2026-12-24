# Reporte de Auditoría — Routers Pesados (`m01_m03_router.py` y `corte_curvas_actas_router.py`)

- **Fecha:** 2026-12-24
- **Rama de trabajo:** `audit/prod-review-sop` (desde `main` `d66627d`)
- **Tag de resguardo:** `pre-audit-sop-2026-12` (intacto)
- **Respaldo congelado:** `backups/planeacion_pre_audit_20261223.db` (`SHA-256: 44EB28CA2FE66F5656AD113AEF74BA7D8C715B32794961EE0FFD4E1118010289`, intacto)

---

## 1. Alcance y chequeos estructurales

| Archivo | Líneas | `sqlite3.connect` | `.bind` | `print(` | `SessionLocal` | Estado |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| `api/routers/m01_m03_router.py` | 1,670 | `0` | `0` | `0` | `0` | Endurecido (`RTR-01`–`RTR-04`) |
| `api/routers/corte_curvas_actas_router.py` | 928 | `0` | `0` | `0` | `0` | `PASS` sin cambios requeridos |

- **RBAC y Autenticación:** Verificado en `api/main.py` (`auth_rbac_middleware`, `L89-L156`) que todas las rutas `/api/*` (salvo `/api/health`, `/api/auth/login`, `/api/brand` y `GET /api/parametrizacion/logo`) pasan por validación de JWT y RBAC centralizada.

---

## 2. Hallazgos y fixes aplicados en `api/routers/m01_m03_router.py`

| ID | Ubicación | Severidad | Causa raíz | Fix aplicado |
| :--- | :--- | :--- | :--- | :--- |
| `RTR-01` | `_calcular_foco_piloto` (`L682`) | Baja | `except Exception: pass` silenciaba errores al calcular foco piloto en M02. | Reemplazado por `logger.warning(...)`. |
| `RTR-02` | `_registrar_carga_y_autocalibrar` (`L1175`) | Media | En fallo de autocalibración ML, no ejecutaba `db.rollback()` ni registraba warning. | Añadido `db.rollback()` y `logger.warning(...)`. |
| `RTR-03` | `post_m02_recepcion_upload` (`L1201`) | Media | Si `conciliar_per4_con_recepcion_diaria` fallaba, la sesión `db` podía quedar sucia antes de `_registrar_carga_y_autocalibrar("recepcion", db)`. | Añadido `db.rollback()` y `logger.warning(...)`. |
| `RTR-04` | `post_m03_plantillas_procesar` (`L1633`) | Media | El bloque `except Exception as exc_per4:` al congelar `snapshots_proyeccion_per4` no hacía `db.rollback()`. | Añadido `db.rollback()` antes de `logger.warning(...)`. |

### Notas de `api/routers/corte_curvas_actas_router.py`
- Cachés con `threading.Lock()` y TTL explícito (`_CCA_TTL_SEC = 120.0`, `_ACTAS_PLAN_TTL_SEC = 1800.0`), aisladas por actor (`_actas_actor_key()`).
- Todos los endpoints mutantes (`/api/corte-diario/temporadas*`, `/api/curvas/corte-luz`, `/api/actas/*`) validan payloads, invocan `invalidate_all_sop_caches()` cuando modifican estado persistido y usan `db: Session = Depends(get_db)`.

---

## 3. Verificación

- **Pruebas locales en clon aislado (`tmp/planeacion_rtr.db`, eliminado al cerrar):**
  - `.\.venv\Scripts\python.exe -m pytest tests\test_mejoras_cierre_sop.py tests\test_balance_precision.py`: **`6 passed`** (`4.76s`).
- **CI remoto:** Pendiente de ejecución en PR #21 hacia `main` (`backend-tests` + `frontend-build`).
