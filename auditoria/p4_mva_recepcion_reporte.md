# Reporte P4 (Paso 1) — Segunda Pasada en `mva_service.py` y `recepcion_diaria_service.py`

- **Fecha:** 2026-12-23
- **Rama activa:** `audit/p4-mva-recepcion` (creada desde `main` `3caed20`, tag `pre-audit-sop-2026-12` intacto)
- **Respaldo congelado:** `backups/planeacion_pre_audit_20261223.db`
  - **SHA-256:** `44EB28CA2FE66F5656AD113AEF74BA7D8C715B32794961EE0FFD4E1118010289` (intacto)
- **Higiene Git y `tmp/`:** `data/planeacion.db` sin cambios rastreados, `data/seeds/` sin tocar, clon temporal `tmp/planeacion_p4_audit.db` eliminado al cerrar (`tmp/` vacío).

---

## 1. Cobertura de lectura

| Archivo | Bloques leídos | `sqlite3.connect` | Estado |
| :--- | :--- | :---: | :--- |
| `app/services/mva_service.py` | `L1–L700`, `L701–L1320` (100%) | `0` | Con hallazgos (`MVA-01`, `MVA-02`) |
| `app/services/recepcion_diaria_service.py` | `L1–L750`, `L751–L1478` (100%) | `0` | Con hallazgos (`REC-01`, `REC-02`) |

---

## 2. Hallazgos reales y fixes mínimos aplicados

| ID | Archivo:Líneas | Severidad | Causa raíz literal | Fix aplicado | Verificación |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `MVA-01` | `mva_service.py:L74-L82` | **Mayor** | `generar_plan_mva(db=db)` abría una segunda sesión `SessionLocal()` incondicional para consultar `Variedad` aun cuando `db` ya venía inyectada. | Reutilizado `_db = db if db is not None else SessionLocal()` y cierre condicional `if db is None`. | `MVA_PLAN_OK: rows=2329` en clon `tmp/`. |
| `MVA-02` | `mva_service.py:L620-L638, L725-L746` | **Mayor** | `sincronizar_pedido_consolidado_master` y `sincronizar_plan_detallado_desde_pedido_master` hacían `commit()` sin limpiar `_CACHE_FORECAST_3_TRAMOS`, dejando caché obsoleta tras actualizar pedidos/plan detallado. | Invocado `limpiar_cache_forecast_3_tramos()` tras el `commit()` en ambas funciones. | `test_abastecimiento_mva` + `test_fenologia_gdd_rolling` (`6/6`) `PASSED`. |
| `REC-01` | `recepcion_diaria_service.py:L290, L1196` | **Mayor** | `conciliar_per4_con_recepcion_diaria` hacía `commit()` sobre `datalake_ejecuciones` sin invalidar cachés S&OP; además `guardar_recepcion_diaria_sqlite` creaba tabla usando `bind=engine` global en lugar de `db.get_bind()`. | Añadido `invalidate_all_sop_caches()` tras `db.commit()` (con `logger.warning` ante fallo) y `bind=db.get_bind()`. | `test_balance_precision` + `test_corte_diario` `PASSED`. |
| `REC-02` | `recepcion_diaria_service.py:L1476` | **Menor** | `calcular_aprovechamiento_resumen` capturaba excepción con `except Exception: return empty` sin traza en log. | Añadido `logger.warning(...)` con contexto. | `APROV_RESUMEN_OK: tiene_datos=True, mensual_pct=80.0`. |

### Falsos positivos / deudas menores documentadas (sin inflar el diff)
- `mva_service.py:L712-L718`: bucle duplicado de normalización de columnas `Semana_*` (inocuo, sin impacto funcional).
- `recepcion_diaria_service.py:L1301-L1302`: aritmética `int(sh) - 100` en `calcular_aprovechamiento_resumen` funciona correctamente para filtros de rango `>=` en años ISO de 52 y 53 semanas.

---

## 3. Verificación final (`tmp/` eliminado al cerrar, `PY_EXIT=0`)

- `test_fenologia_gdd_rolling` (`6/6`): `PASSED`
- `test_corte_diario` (`1/1`): `PASSED`
- `test_balance_precision` (`2/2`): `PASSED`
- `test_abastecimiento_mva` (`2/2`): `PASSED`
- `PRAGMA integrity_check = ok`, `PRAGMA foreign_key_check = 0`

## 4. Dictamen

**`PASS` — `mva_service.py` y `recepcion_diaria_service.py` auditados al 100% y verificados sin regresiones.**
