# Reporte P4 (Paso 3) — Auditoría de `fenologia_service.py` (TerraPlan S&OP)

- **Fecha:** 2026-12-23
- **Rama activa:** `audit/p4-fenologia` (creada desde `main` `811c218`, tag `pre-audit-sop-2026-12` intacto)
- **Respaldo congelado:** `backups/planeacion_pre_audit_20261223.db`
  - **SHA-256:** `44EB28CA2FE66F5656AD113AEF74BA7D8C715B32794961EE0FFD4E1118010289` (intacto)
- **Higiene Git y `tmp/`:** `data/planeacion.db` sin cambios rastreados, `data/seeds/` sin tocar, clon temporal `tmp/planeacion_p4_fen.db` eliminado al cerrar (`tmp/` vacío).

---

## 1. Cobertura de lectura

| Archivo | Rango leído | `sqlite3.connect` | Estado |
| :--- | :--- | :---: | :--- |
| `app/services/fenologia_service.py` | `L1–L785` (100%) | `0` | Con hallazgo (`FEN-01`) |

---

## 2. Hallazgos reales y fixes mínimos aplicados

| ID | Archivo:Líneas | Severidad | Causa raíz literal | Fix aplicado | Verificación |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `FEN-01` | `fenologia_service.py:L778-L781` | **Mayor** | En `ejecutar_backtesting_rolling_origin`, el `except Exception as e_pers:` al persistir `rolling_metrics_json` hacía `logger.warning(...)` sin `db.rollback()`, arriesgando `PendingRollbackError` sobre la sesión `db` inyectada ante fallos de escritura. | Añadido `db.rollback()` antes de `logger.warning(...)`. | `test_fenologia_gdd_rolling` (`6/6`) `PASSED`. |

### Verificaciones de reglas, cachés y falsos positivos
- **Consistencia ISO / GDD:** `proyectar_curva_con_desplazamiento_gdd` (`L449-L454`) usa `d_left.isocalendar()`, alineado con `mva_service.py`; `calcular_desplazamiento_gdd_lote` (`L330`, `L353`) protege divisiones con `max(2.5, ...)` y `max(1, dias_ciclo_ref)`; `ejecutar_backtesting_rolling_origin` (`L696`) protege `tot_r > 0`.
- **Cachés:** `limpiar_cache_fenologia()` está conectada a `invalidate_all_sop_caches()` en `app/core/cache_manager.py`.
- **Deuda menor (sin inflar diff):** `calcular_desplazamiento_gdd_lote` (`L299-L302`) llama sin `db` a `calcular_requerimiento_gdd_variedades()` / `obtener_serie_clima_gdd()` solo cuando se invoca sin catálogo/clima precalculados (todos los callers de producción los precalculan pasando `db`).

---

## 3. Verificación final (`tmp/` eliminado al cerrar, `PY_EXIT=0`)

- `test_fenologia_gdd_rolling` (`test_01` a `test_06`, `6/6`): `PASSED`
- `PRAGMA integrity_check = [('ok',)]`, `PRAGMA foreign_key_check = []`

## 4. Dictamen

**`PASS` — `fenologia_service.py` auditado al 100% y verificado sin regresiones.**
