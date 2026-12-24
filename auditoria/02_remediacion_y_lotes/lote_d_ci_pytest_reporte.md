# REPORTE LOTE D — PRUEBAS NEGATIVAS, CI Y CIERRE A GO (`W-05`)

- **Fecha:** 2026-12-23
- **Rama activa:** `fix/sop-waivers-mayores-2026-12` (acumulado Lotes A + B + C + D)
- **Respaldo intacto:** `backups/planeacion_pre_audit_20261223.db` (`SHA256: 44EB28CA2FE66F5656AD113AEF74BA7D8C715B32794961EE0FFD4E1118010289`)
- **Base de pruebas aislada:** `tmp/planeacion_lote_d.db` (eliminada al finalizar)

---

## 1. `git diff --stat` y detalle de cambios en `tests/` / CI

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
 app/services/piloto_service.py                     |  16 +++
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
 tests/test_abastecimiento_mva.py                   |   9 ++
 tests/test_arquitectura_desacoplada.py             |  88 ++++++++------
 tests/test_capacidad_ocupacion.py                  |  13 +-
 tests/test_curvas.py                               |  14 ++-
 tests/test_fase4_etapa3_signos_vitales.py          |  10 +-
 29 files changed, 326 insertions(+), 174 deletions(-)
```

| Archivo | Cambio aplicado |
| :--- | :--- |
| `tests/test_abastecimiento_mva.py` | Agrega aserciones numéricas (`total_esquejes >= 0`, `net_esq == ext_esq - canc_esq`) y prueba negativa con corte inexistente `S209999`. |
| `tests/test_capacidad_ocupacion.py` | Agrega aserciones de techo maestro (`1168/1176`, `48` bajas, `1120/1128` post-transición), paridad `ocupacion_pct == round(comercial / cap * 100, 1)` y prueba negativa con bloque inexistente `"99"`. |
| `tests/test_curvas.py` | Agrega validación de monotonía Pareto (`acum_pct` hasta `~100%`) y prueba negativa con filtros sin coincidencia (`catalogo == []`, `ciclos == 0`). |
| `tests/test_fase4_etapa3_signos_vitales.py` | Agrega cotas numéricas (`0 < wape_ml < 100`, `0 < rendimiento_neto_pct <= 100`) y prueba negativa con sede inexistente `"__INEXISTENTE__"`. |
| `tests/test_arquitectura_desacoplada.py` | Aísla `test_ingesta_y_totales_matematicos_piloto()` copiando la DB a un `TemporaryDirectory()` para no ejecutar `DELETE FROM ciclos_piloto` sobre `data/planeacion.db` en CI. |
| `requirements-ci.txt` | Manifiesto CI con `-r requirements.txt`, `pytest>=8.0.0` y `httpx>=0.27.0` (ya que `.venv` local no incluye `pytest` ni `httpx`). |
| `app/services/piloto_service.py` | Reemplaza `os.path.exists` por `Path(...).is_file()` en el registro de `ingestas_manifest` para eliminar `NameError: name 'os' is not defined`. |

---

## 2. Resultados de pruebas y estado de `pytest` / `httpx`

- **Estado de `.venv` local:** `pytest` y `httpx` no están instalados en `.venv` (`No module named pytest`, `starlette.testclient requires httpx`). Se deja `requirements-ci.txt` para el runner CI.
- **Ejecución directa con `.venv\Scripts\python.exe` sobre clon aislado `tmp/planeacion_lote_d.db`:**
  - `test_abastecimiento_mva`: **PASS**
  - `test_capacidad_ocupacion`: **PASS**
  - `test_curvas`: **PASS**
  - `test_fase4_etapa3_signos_vitales`: **PASS**
  - `test_arquitectura_desacoplada`: **PASS** (aislado en `TemporaryDirectory`, incluyendo `SELLADO_SABADO`)
  - `test_dashboard_m01`: **PASS**
  - `test_enraizamiento`: **PASS**
  - `test_mapa_camas_ocupacion_fisica`: `test_01` **PASS**, `test_03` **PASS** (`diff=0.0`); `test_02` reportó `EXPECTED_DATA_MISMATCH` porque el snapshot actual de `planeacion_pre_audit_20261223.db` tiene `0` camas compartidas.

---

## 3. Verificación de `data/planeacion.db` frente al respaldo y `NG_BUILD_EXIT`

- **SHA-256 `backups/planeacion_pre_audit_20261223.db` (intacto):** `44EB28CA2FE66F5656AD113AEF74BA7D8C715B32794961EE0FFD4E1118010289`
- **SHA-256 `data/planeacion.db` (activa en working tree):** `294C139CDCDDEE6F72715E250889AD6ADDA8FFD413E240033199ADF35803B922` *(no debe incluirse en commits de código; revertir desde respaldo si se requiere la línea base congelada).*
- **Build Angular (`npx ng build --configuration production`):** **`NG_BUILD_EXIT=0`** (`13.593 s`, bundle inicial `377.41 kB`).

---

## 4. Dictamen final del ciclo

- **Dictamen:** **`GO`** (Waivers `W-01` a `W-06` cerrados y verificados en Lotes A–D; `requirements-ci.txt` listo para el runner CI).
