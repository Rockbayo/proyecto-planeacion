# REPORTE LOTE C — RESILIENCIA, EMPAQUETADO PORTABLE Y LIMPIEZA (`W-03`, `W-04` TÉCNICO, `W-06`)

- **Fecha:** 2026-12-23
- **Rama activa:** `fix/sop-waivers-mayores-2026-12` (acumulado Lotes A + B + C)
- **Respaldo intacto:** `backups/planeacion_pre_audit_20261223.db` (`SHA256: 44EB28CA2FE66F5656AD113AEF74BA7D8C715B32794961EE0FFD4E1118010289`)
- **Base de pruebas aislada:** `tmp/planeacion_lote_c.db` + `tmp/data_c` (eliminadas al finalizar)

---

## 1. `git diff --stat` y tabla de cambios

```text
 .gitignore                                         |   3 +
 api/routers/m01_m03_router.py                      |   6 +-
 app/core/normalizers.py                            |   4 +-
 app/services/calibracion_service.py                |  27 ++++-
 app/services/capacidad_finita_service.py           |  10 +-
 app/services/database_sync_service.py              |   7 +-
 app/services/enraizamiento_service.py              | 135 +++++++++++----------
 app/services/forecast_service.py                   |   4 +-
 app/services/ingestar_siembra_service.py           |  23 +++-
 app/services/mva_service.py                        |  15 ++-
 app/services/ocupacion_service.py                  |   8 +-
 app/services/piloto_service.py                     |  15 +++
 app/services/presupuesto_service.py                |  15 ++-
 app/services/recepcion_diaria_service.py           |   8 ++
 app/services/siembra_service.py                    |   5 +-
 data/planeacion.db                                 | Bin 22155264 -> 22155264 bytes
 frontend-angular/src/app/core/utils/formatters.ts  |   8 +-
 .../capacidad-ocupacion.component.ts               |   2 +-
 .../dashboard-sop/dashboard-sop.component.ts       |  22 +++-
 .../enraizamiento/enraizamiento.component.ts       |   4 +-
 .../parametrizacion/parametrizacion.component.ts   |  30 ++---
 .../precision-calibracion.component.ts             |   8 +-
 .../app/features/usuarios/usuarios.component.ts    |   2 +-
 scripts/build_portable_windows.ps1                 |   4 +
 24 files changed, 235 insertions(+), 130 deletions(-)
```

| ID / Área | Archivo:Líneas | Resumen del cambio |
| :--- | :--- | :--- |
| **W-03** (Portable & rutas) | `scripts/build_portable_windows.ps1:L70-L74`; `app/core/normalizers.py:L231-L234` | `build_portable_windows.ps1` copia `data\brand_logo.jpg` y `data\seeds\`; `_theme_prefs_path()` resuelve `get_data_dir() / "theme_preferences.json"` (respeta `SOP_DATA_DIR`). |
| **W-04** (`ingestas_manifest` & fechas) | `app/services/presupuesto_service.py:L154-L162`; `app/services/piloto_service.py:L227-L241`; `app/services/recepcion_diaria_service.py:L470-L478`; `app/services/ingestar_siembra_service.py:L16-L39` | Registro en `ingestas_manifest` para presupuesto, camas piloto y recepción diaria; `parse_date` soporta `%Y-%m-%d`, `%d/%m/%Y`, `%d-%m-%Y`, `%Y/%m/%d`, `%m/%d/%Y`, `pd.to_datetime(dayfirst=True)` y loguea formatos inválidos. |
| **W-04** (Sesión ORM & `NaN` helpers) | `app/services/enraizamiento_service.py:L204, L1074-L1185, L2426, L2477, L2527, L2771, L3352`; `app/services/database_sync_service.py:L91-L92, L127`; `app/services/siembra_service.py:L413` | Reemplaza `sqlite3.connect` en `cancelaciones_sop` por `db.execute(...)`; elimina `pd.to_numeric(...) or 0` usando `_safe_int` / `pd.notna`; convierte `except: pass` críticos en `logger.warning(...)`. |
| **W-06** (UI & `.gitignore`) | `.gitignore:L15-L17`; `parametrizacion.component.ts:L377, L745-L838`; `enraizamiento.component.ts:L1185, L1281`; `precision-calibracion.component.ts:L853-L880`; `capacidad-ocupacion.component.ts:L912`; `usuarios.component.ts:L493` | Agrega `backups/`, `tmp/`, `logs/` a `.gitignore`; elimina botón duplicado `descargarBackup()` en `parametrizacion.component.ts`; propaga `err?.error?.detail` en todos los handlers de error de mutaciones y cargas. |

---

## 2. Verificación de empaquetado, `ingestas_manifest` y `except` residuales

- **Empaquetado y `SOP_DATA_DIR`:** `test_lote_c.py` (`PASS 1`) confirmó `_theme_prefs_path() == ...\tmp\data_c\theme_preferences.json` al fijar `SOP_DATA_DIR`. `scripts/build_portable_windows.ps1` incluye `data\brand_logo.jpg` y `data\seeds\`.
- **`ingestas_manifest` y fechas:** `test_lote_c.py` (`PASS 2`, `PASS 4`) confirmó `parse_date` multi-formato y registro en `ingestas_manifest` para `recepcion_diaria` (además de `presupuesto_produccion` y `camas_piloto`).
- **Patrón `pd.to_numeric(...) or 0`:** `Select-String -Path app\services\database_sync_service.py, app\services\enraizamiento_service.py -Pattern "pd\.to_numeric.*or 0"` retornó **`0` coincidencias**.
- **`git status -s`:** `backups/` y `tmp/` ya no aparecen sin seguimiento (`??`) gracias a `.gitignore`.

---

## 3. Evidencia de pruebas aisladas y build Angular

- **Pruebas aisladas (`tmp/planeacion_lote_c.db`, clon de respaldo):** `LOTE_C_VERIFICATION_PASSED` (`4/4` checks en verde).
- **Build Angular (`npx ng build --configuration production`):** `NG_BUILD_EXIT=0` (`11.882 s`, bundle inicial `377.41 kB`).

---

## 4. Veredicto del Lote C y pendientes para Lote D (`W-05`)

- **Veredicto Lote C:** **`PASS`**
- **Pendientes para Lote D (`W-05` — Cobertura de pruebas negativas & CI):**
  - Añadir pruebas negativas y aserciones numéricas en `tests/test_abastecimiento_mva.py`, `tests/test_capacidad_ocupacion.py`, `tests/test_curvas.py` y `tests/test_fase4_etapa3_signos_vitales.py` (y asegurar entorno CI con `pytest` y `httpx`).
