# Informe de Auditoría — Lote 2 (`ejecucion_tx`, `recepcion_repo`, `cierre_policy` + Routers)

- **Fecha:** 2026-12-23
- **Rama activa:** `refactor/enraizamiento-modularizacion` (base `main` `112f609`, tag `pre-audit-sop-2026-12` intacto)
- **Respaldo congelado:** `backups/planeacion_pre_audit_20261223.db`
  - **SHA-256:** `44EB28CA2FE66F5656AD113AEF74BA7D8C715B32794961EE0FFD4E1118010289` (intacto)

---

## 1. Cobertura por rango de líneas

| Archivo / Bloque | Rango leído | `sqlite3.connect` | Estado |
| :--- | :--- | :---: | :--- |
| `app/services/enraizamiento/ejecucion_tx.py` | `L1–L606` (100%) | `0` | Con hallazgos (`L2-01`, `L2-02`, `L2-03`) |
| `app/services/enraizamiento/recepcion_repo.py` | `L1–L773` (100%) | `0` | Con hallazgos (`L2-04`, `L2-05`, `L2-06`) |
| `app/services/enraizamiento/cierre_policy.py` | `L1–L264` (100%) | `0` | Con hallazgos (`L2-07`, `L2-08`) |
| `api/routers/m01_m03_router.py` (touchpoints `SELLADO_SABADO`, `EjecucionEnraizamiento`) | `L78–L1625` (call sites) | `0` | `OK` (`WHERE estado_cierre != 'SELLADO_SABADO'`) |
| `api/routers/admin_router.py` (touchpoints `auditoria_eventos_sop`, `restore`, `engine.dispose`) | `L114–L921` (call sites) | `2` (solo `.backup()` y `PRAGMA integrity_check` en archivo temporal de backup/restore) | `OK` (sesión nueva `SessionLocal()` tras `engine.dispose()` + `auditoria_eventos_sop`) |

---

## 2. Tabla de hallazgos y remediación aplicada

| ID | Archivo:Líneas | Severidad | Causa raíz literal | Fix aplicado | Prueba / Verificación |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `L2-01` | `ejecucion_tx.py:L122-L128` | **Mayor** | En `aprobar_ejecucion_y_descontar_inventario`, `remanentes_dict` usaba claves con mayúsculas/minúsculas originales (`Variedad`) mientras `ejec_por_var` usaba `.lower()`, arriesgando omisión silenciosa de rollover a `W+1` ante diferencias de casing. | Normalizadas claves de `remanentes_dict` y `v_s` con `.strip().lower()`. | Revisión estática + suite aislada `tmp/` (`PY_EXIT=0`). |
| `L2-08` | `cierre_policy.py:L187-L194` | **Mayor** | En `reabrir_semana_aprobada`, `rem_revertido` usaba claves case-sensitive mientras `clavados_map` usaba `.lower()`, desalineando la reversión de `Stock_Cuarto_Frio` en `W+1`. | Normalizadas claves de `rem_revertido` y `v_s` con `.strip().lower()`. | Revisión estática + suite aislada `tmp/`. |
| `L2-07` | `cierre_policy.py:L34-L45` | **Mayor** | `_PLANO_CONGELADO_TABLE_READY = True` en memoria omitía `checkfirst=True` después de un `backup/restore` o cambio de `SOP_DB_PATH` a una base sin `plano_enraizamiento_congelado`. | Eliminado el cortocircuito global para ejecutar siempre `checkfirst=True` idempotente sobre `db.get_bind()`. | Revisión estática + suite aislada `tmp/`. |
| `L2-04` | `recepcion_repo.py:L89, L396, L440` | **Mayor** | `cargar_inventario_recepcion`, `_obtener_reprogramados_semana_anterior` y `precargar_inventario_desde_plano` invocaban `obtener_inventario_esquejes_df()` / `obtener_cierre_enraizamiento_df()` sin propagar `db=db`, abriendo sesiones SQLite duplicadas. | Propagado `db=db` en todas las invocaciones. | Suite aislada `tmp/` (`PY_EXIT=0`). |
| `L2-03` | `ejecucion_tx.py:L504-L511` | **Menor** | Fallbacks de `cargar_historico_enraizamiento` no propagaban `db=db`. | Propagado `db=db` en los 3 fallbacks. | Suite aislada `tmp/`. |
| `L2-02` / `L2-05` / `L2-06` | `ejecucion_tx.py:L395-L398`, `recepcion_repo.py:L164, L380, L519` | **Menor** | `except Exception: pass` / fallback silencioso en invalidación de caché y consulta de demanda `W+1`. | Reemplazados por `logger.warning(...)` con contexto. | Revisión estática + suite aislada `tmp/`. |

---

## 3. Verificación final

- **Clon aislado (`tmp/planeacion_enr_mod.db`, eliminado al cerrar):**
  - `STATIC_OK: zero sqlite3.connect in app/services/enraizamiento/`
  - `test_enraizamiento` (`2/2`): `PASSED`
  - `test_capacidad_finita_mva` (`13/13`): `PASSED`
  - `PY_EXIT=0`
- **Build Angular:** `npx ng build --configuration production` -> `NG_BUILD_EXIT=0`.
- **Higiene Git y respaldo:** `data/planeacion.db` revertida (`git checkout -- data/planeacion.db`); `backups/planeacion_pre_audit_20261223.db` intacto (`SHA-256` verificado).

## 4. Dictamen

**`PASS` — Lote 2 (`ejecucion_tx`, `recepcion_repo`, `cierre_policy` + touchpoints en routers) auditado al 100% y sin pendientes bloqueantes.**
