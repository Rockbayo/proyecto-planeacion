# Reporte de Optimizaciones de Cierre en `main` — TerraPlan S&OP

- **Rama base / PR:** `chore/opt-cierre-sop` → **PR #3** → mergeado a `main` (`6e2bcd6`)
- **Tag de rollback:** `pre-audit-sop-2026-12` (intacto)
- **Respaldo congelado:** `backups/planeacion_pre_audit_20261223.db` (`SHA-256: 44EB28CA2FE66F5656AD113AEF74BA7D8C715B32794961EE0FFD4E1118010289`)

---

## 1. Resumen de cambios aplicados

| Ítem | Archivo | Detalle |
| :--- | :--- | :--- |
| Fixture sintético `test_01`/`test_02` | `tests/test_ingesta_recepcion_granular.py` | Se agregó `_crear_fixture_sintetico_mov` y la fixture `ruta_mov_recepcion(tmp_path)` (33 filas anonimizadas en bloques `01` y `05`, `19,784` tallos en fecha aislada `2099-11-20` con limpieza en `finally` cuando no existe el `.xls` real), eliminando los `@pytest.mark.skipif`. |
| Deuda menor P4 (`ocupacion_service`) | `app/services/ocupacion_service.py` | Se actualizaron los docstrings en `L174` y `L792` de `61,878 m2` a `62,212.0 m2` (`AREA_PRODUCTIVA_TOTAL_M2` desde `SedeConfig`). |
| Deuda menor P4 (`mva_service`) | `app/services/mva_service.py` | Se eliminó el bucle duplicado de normalización de columnas `Semana_*` en `generar_plan_mva`. |
| Deuda menor P4 (`fenologia_service`) | `app/services/fenologia_service.py` | Se agregó `db: Optional[Session] = None` en `calcular_desplazamiento_gdd_lote` y se propagó `db=db` a `calcular_requerimiento_gdd_variedades(db=db)` y `obtener_serie_clima_gdd(db=db)`. |
| Caché CI | `.github/workflows/ci.yml` | Se habilitó `cache: 'pip'` (`cache-dependency-path: requirements-ci.txt`) en `actions/setup-python@v5` y `cache: 'npm'` (`cache-dependency-path: frontend-angular/package-lock.json`) en `actions/setup-node@v4`. |

---

## 2. Candidatos de extracción futura (sin refactorizar en este PR)
1. **`app/services/recepcion_diaria_service.py`:** separar el parser/normalizador Excel (`parsear_reporte_recepcion_xls`, `_normalizar_*`) de la persistencia/conciliación SQLite (`guardar_recepcion_diaria_sqlite`, `conciliar_per4_con_recepcion_diaria`) y la calibración de cohorte (`calibrar_cohorte_camas_granulares`).
2. **`app/services/mva_service.py` y `app/services/ocupacion_service.py`:** extraer los constructores de series/resúmenes UI y exportación (`obtener_resumen_*`, `generar_excel_*`) hacia módulos de proyección/reporte, dejando en el núcleo únicamente el motor de cálculo 52s/13s.
3. **`api/routers/m01_m03_router.py`:** dividir por dominio funcional en sub-routers (`m01_dashboard_router.py`, `m02_calibracion_router.py`, `m03_balance_router.py`) cuando se incorporen nuevos endpoints.

---

## 3. Verificación local aislada (`tmp/`, eliminado al cerrar)
- `tests/test_ingesta_recepcion_granular.py`: `test_01` a `test_05` → **5/5 PASS** (`33 reg, 19,784 tallos`, `0 duplicados`).
- `tests/test_fenologia_gdd_rolling.py`: `test_01` a `test_06` → **6/6 PASS**.
- Integridad SQLite sobre el clon temporal: `PRAGMA integrity_check = [('ok',)]` y `PRAGMA foreign_key_check = 0`.

---

## 4. Verificación CI remoto (GitHub Actions) y estado final
- **PR #3 (`chore/opt-cierre-sop`, Run `51492029067`):**
  - `pytest` en `backend-tests`: **`65 passed, 8 warnings in 37.63s`** (**0 failed, 0 skipped**; `tests/test_ingesta_recepcion_granular.py .....`).
  - Tiempos: `backend-tests` `1m10s` (`pass`), `frontend-build` `47s` (`pass`).
- **Run final en `main` (`51492310601`):**
  - URL: https://github.com/Rockbayo/proyecto-planeacion/actions/runs/51492310601
  - Estado: `completed / success` (`backend-tests` `1m37s`, `frontend-build` `54s`).
- **Higiene Git y respaldo:**
  - `git status -s`: limpio (sin cambios sin commitear ni residuos en `tmp/`).
  - Rama `chore/opt-cierre-sop`: eliminada tras merge a `main`.
  - Tag `pre-audit-sop-2026-12`: intacto.
  - `SHA-256` de `backups/planeacion_pre_audit_20261223.db`: `44EB28CA2FE66F5656AD113AEF74BA7D8C715B32794961EE0FFD4E1118010289`.
