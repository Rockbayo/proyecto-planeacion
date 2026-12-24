# Informe de Auditoría — Lote 1 (`plano_service.py` + Adyacentes)

- **Fecha:** 2026-12-23
- **Rama activa:** `refactor/enraizamiento-modularizacion` (base `main` `112f609`, tag `pre-audit-sop-2026-12` intacto)
- **Respaldo congelado:** `backups/planeacion_pre_audit_20261223.db`
  - **SHA-256:** `44EB28CA2FE66F5656AD113AEF74BA7D8C715B32794961EE0FFD4E1118010289` (intacto)

---

## 1. Cobertura por rango de líneas

| Archivo / Bloque | Rango leído | `sqlite3.connect` | Estado |
| :--- | :--- | :---: | :--- |
| `app/services/enraizamiento/plano_service.py` (Bloque 1) | `L1–L700` | `0` | Con hallazgos (`L1-P01`, `L1-P02`) |
| `app/services/enraizamiento/plano_service.py` (Bloque 2) | `L701–L1400` | `0` | Con hallazgos (`L1-P03`) |
| `app/services/enraizamiento/plano_service.py` (Bloque 3) | `L1401–L2065` | `0` | Con hallazgos (`L1-P04`, `L1-P05`) |
| `api/routers/enraizamiento_router.py` (touchpoints `plano_service`, `es_semana_aprobada`, `plano_congelado`) | `L173–L814` (call sites) | `0` | `OK` (`db=db` y guardas de congelado/aprobado consistentes) |
| `app/services/mva_service.py`, `siembra_service.py`, `capacidad_finita_service.py` (touchpoints `sumar/restar_semanas_iso`) | Call sites verificados | `0` | `OK` |

---

## 2. Tabla de hallazgos y remediación aplicada

| ID | Archivo:Líneas | Severidad | Causa raíz literal | Fix aplicado | Prueba / Verificación |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `L1-P03` | `plano_service.py:L828-L835` | **Mayor** | `cargar_inventario_recepcion(semana_enraizamiento)` no reenviaba `db=db`, abriendo una segunda sesión `SessionLocal()` sobre SQLite mientras `generar_plano_enraizamiento_semanal` ya tenía sesión inyectada; además silenciaba fallos con `except Exception: pass`. | Propagado `db=db` en `cargar_inventario_recepcion(semana_enraizamiento, db=db)` y registrado `logger.warning(...)` ante excepción. | `test_enraizamiento` (2/2) + `test_capacidad_finita_mva` (13/13) `PASSED` en clon `tmp/`. |
| `L1-P04` | `plano_service.py:L1629` | **Mayor** | `obtener_datos_comparativos_enraizamiento_y_camas` llamaba `obtener_semanas_enraizamiento_disponibles(modo_plan="plataforma_base")` sin `db=db`, abriendo sesión duplicada. | Propagado `db=db` en `obtener_semanas_enraizamiento_disponibles(modo_plan="plataforma_base", db=db)`. | Verificado en suite aislada `tmp/`. |
| `L1-P05` | `plano_service.py:L1868` | **Menor** | `proyectar_mano_obra_semanal` dividía `h_req / 42.0` fijo en lugar de usar la constante `TOTAL_HORAS_SEMANA_ESTANDAR` configurada en `config_provider`. | Reemplazado por `h_std_sem = TOTAL_HORAS_SEMANA_ESTANDAR if TOTAL_HORAS_SEMANA_ESTANDAR > 0 else 42.0`. | Verificado cálculo en suite aislada `tmp/`. |
| `L1-P01` | `plano_service.py:L79, L164, L210` | **Menor** | `except Exception:` silenciosos en `obtener_semanas_enraizamiento_disponibles` retornando `[]` o `DataFrame()` vacío sin traza. | Añadido `logger.warning(...)` con contexto en los 3 bloques. | Revisión estática y ejecución en `tmp/`. |
| `L1-P02` | `plano_service.py:L607, L633, L1639, L1672, L1809` | **Menor** | `except Exception:` silenciosos en carga/agrupación de `plan_aprobado_detallado` y `df_cosecha_vs_plan`. | Añadido `logger.warning(...)` con contexto en los 5 bloques. | Revisión estática y ejecución en `tmp/`. |

---

## 3. Verificación final

- **Clon aislado (`tmp/planeacion_enr_mod.db`, eliminado al cerrar):**
  - `STATIC_OK: zero sqlite3.connect in app/services/enraizamiento/`
  - `test_enraizamiento` (`2/2`): `PASSED`
  - `test_capacidad_finita_mva` (`13/13`): `PASSED`
  - `PY_EXIT=0`
- **Build Angular:** `npx ng build --configuration production` -> `NG_BUILD_EXIT=0`.
- **Higiene Git y respaldo:** `data/planeacion.db` sin cambios rastreados (`git checkout -- data/planeacion.db`); `backups/planeacion_pre_audit_20261223.db` intacto (`SHA-256` verificado).

## 4. Dictamen

**`PASS` — Lote 1 (`plano_service.py` + adyacentes) auditado al 100% y sin pendientes bloqueantes.**
