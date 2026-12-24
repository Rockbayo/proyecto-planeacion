# Reporte P4 — Auditoría de `calibracion_service.py` y `ml_forecast_service.py`

- **Fecha:** 2026-12-24
- **Rama de trabajo:** `audit/prod-review-sop` (PR #19, commit `aa13629` → merge `0daa209` en `main`)
- **Tag de resguardo:** `pre-audit-sop-2026-12` (intacto)
- **Respaldo congelado:** `backups/planeacion_pre_audit_20261223.db` (`SHA-256: 44EB28CA2FE66F5656AD113AEF74BA7D8C715B32794961EE0FFD4E1118010289`, intacto)
- **Higiene Git y `tmp/`:** `data/planeacion.db`, `data/siembra_upload_meta.json` y `data/siembra_activa.xlsx` sin incluir en el commit; clon temporal `tmp/planeacion_pt2.db` eliminado al cerrar (`tmp/` vacío).

---

## 1. Alcance auditado

| Archivo | Líneas totales | Hallazgos atendidos | Estado |
| :--- | :---: | :---: | :--- |
| `app/services/calibracion_service.py` | 654 | 3 (`CAL-01`, `CAL-02`, `CAL-03`) | Endurecido |
| `app/services/ml_forecast_service.py` | 632 | 3 (`ML-01`, `ML-02`, `ML-03`) | Endurecido |

---

## 2. Hallazgos y fixes mínimos aplicados

| ID | Archivo | Causa raíz | Fix aplicado |
| :--- | :--- | :--- | :--- |
| `CAL-01` | `app/services/calibracion_service.py` | Tres llamadas `print(f"Error ...")` (`L51`, `L107`, `L168`) sin trazabilidad estructurada. | Reemplazadas por `logger.warning(...)`. |
| `CAL-02` | `app/services/calibracion_service.py` | `cargar_parametros_calibrados()` no recibía `db` opcional y `guardar_parametros_calibrados(resultado)` abría un `SessionLocal()` redundante sin reutilizar la sesión inyectada. | Añadido `db=None` opcional en ambas funciones (pasando `get_config(db)` y reutilizando la sesión cuando se provee); eliminado `from datetime import datetime` local redundante. |
| `CAL-03` | `app/services/calibracion_service.py` | `guardar_parametros_calibrados` solo llamaba a `invalidate_config_cache()`. | Agregada llamada a `invalidate_all_sop_caches()` junto con `invalidate_config_cache()`. |
| `ML-01` | `app/services/ml_forecast_service.py` | Cinco accesos a `db.bind` (`L88`, `L110`, `L204`, `L502`, `L509`) en lugar de `db.get_bind()`. | Reemplazados por `db.get_bind()` para compatibilidad SQLAlchemy 2.x. |
| `ML-02` | `app/services/ml_forecast_service.py` | Llamada `get_config()` (`L154`) sin propagar la sesión `db`. | Actualizada a `get_config(db)`. |
| `ML-03` | `app/services/ml_forecast_service.py` | Fallback hardcodeado `5.1` en `bias_ml_ssot = float(h4_ro.get("bias_ml", 5.1))` (`L609`). | Reemplazado por `float(h4_ro.get("bias_ml", 0.0) or 0.0)`. |

---

## 3. Verificación

- **Pruebas locales sobre clon aislado (`tmp/planeacion_pt2.db`, eliminado al cerrar):**
  - `.\.venv\Scripts\python.exe -m pytest tests\test_fase3_etapa2_ml_clima.py tests\test_balance_precision.py tests\test_mejoras_cierre_sop.py`: **`9 passed`** (`23.92s`).
- **CI remoto en PR #19 (Run `51607470687`):**
  - `backend-tests`: **`pass`** (`1m7s`)
  - `frontend-build`: **`pass`** (`35s`)

## 4. Dictamen

**`PASS` — `calibracion_service.py` y `ml_forecast_service.py` endurecidos y mergeados a `main` (`0daa209`).**
