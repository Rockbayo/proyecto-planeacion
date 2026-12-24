# REPORTE LOTE B — SSOT, CAPACIDAD, ÁREA Y CONSISTENCIA MATEMÁTICA (`W-04`)

- **Fecha:** 2026-12-23
- **Rama activa:** `fix/sop-waivers-mayores-2026-12` (base `46686fe`, acumulado Lote A + Lote B)
- **Respaldo intacto:** `backups/planeacion_pre_audit_20261223.db` (`SHA256: 44EB28CA2FE66F5656AD113AEF74BA7D8C715B32794961EE0FFD4E1118010289`)
- **Base de pruebas aislada:** `tmp/planeacion_lote_b.db` (eliminada al finalizar la corrida)

---

## 1. `git diff --stat` y tabla de cambios

```text
 api/routers/m01_m03_router.py                      |   6 +-
 app/services/calibracion_service.py                |  27 +++++++-
 app/services/capacidad_finita_service.py           |  10 ++-
 app/services/enraizamiento_service.py              |  72 ++++++++++++---------
 app/services/forecast_service.py                   |   4 +-
 app/services/mva_service.py                        |  15 ++++-
 app/services/ocupacion_service.py                  |   8 +--
 app/services/presupuesto_service.py                |   8 ++-
 data/planeacion.db                                 | Bin 22155264 -> 22155264 bytes
 frontend-angular/src/app/core/utils/formatters.ts  |   8 +--
 .../dashboard-sop/dashboard-sop.component.ts       |  22 ++++++-
 11 files changed, 126 insertions(+), 54 deletions(-)
```

| ID / Área | Archivo:Líneas | Resumen del cambio |
| :--- | :--- | :--- |
| **W-04a** (Capacidad post-S202648) | `app/services/capacidad_finita_service.py:L7-L9`; `app/services/ocupacion_service.py:L400, L731, L974, L1063`; `app/services/mva_service.py:L1170` | Alineación de docstrings/comentarios con el SSOT `SedeConfig` (`1,128` camas comerciales = `1,120` en Bloques 01–06 + `8` en Bloque 07; `TECHO_DESDE_S202648 = 1128`, `CAMAS_COMERCIALES_REDUCIDAS = 1128.0`). |
| **W-04b** (Área `62,212 m²`) | `app/services/presupuesto_service.py:L104-L117, L163-L176`; `api/routers/m01_m03_router.py:L195-L199` | Eliminación de fallbacks rígidos `61878.0`; lectura directa desde `SedeConfig.area_productiva_reducida_m2` (`62,212.0`). |
| **W-04c** (Ciclo ISO completo) | `app/services/capacidad_finita_service.py:L165-L181` | `semanas_ocupadas_por_ciclo` agrega `fecha_fin = fecha_siembra + timedelta(days=total_dias)` si cae en una semana ISO adicional cuando `total_dias % 7 != 0` y la siembra es a mitad/fin de semana. |
| **W-04d** (Holgura Tramo 3) | `app/services/mva_service.py:L827-L840` | `_aplicar_nivelacion_y_descarte_tramo3` calcula `tallos_cama = ESQUEJES_POR_CAMA_ESTANDAR * aprov_global` (promedio de `Variedad.aprov_pp` en `[0.5, 1.0]`, fallback `0.806`). |
| **W-04e** (Redondeo 13w) | `app/services/forecast_service.py:L238, L327` | Reemplazo de truncación `int(...)` por `int(round(...))` en `generar_forecast_13wk`. |
| **W-04f** (`calibracion_service`) | `app/services/calibracion_service.py:L202-L216, L490-L500` | Guard de retorno estructurado cuando `df_wf` está vacío o sin `Semana_Estimada`; validación de `df_iter_total.empty` y base `cal_vigente` (`alpha`, `num_ciclos`) antes de `reduccion_error_%`. |
| **W-04g** (`guardar_inventario_recepcion`) | `app/services/enraizamiento_service.py:L2326-L2415` | Normalización y recálculo (`Total_Disponible`, `Esquejes_Efectivos_Clavar`, `Diferencia_Saldo`, `Remanente_Final`, `Estado_Disponibilidad`) ejecutados **antes** de insertar en SQLite `InventarioEsquejes`. |

---

## 2. Reconciliación numérica post-fix

- **Capacidad post-S202648:** `SedeConfig.camas_comerciales_reducida == 1128.0`, `TECHO_DESDE_S202648 == 1128`, `CAMAS_COMERCIALES_REDUCIDAS == 1128.0`, `obtener_resumen_maestro_camas(db, "S202648")["post_transicion"] == 1128` (`1,120` B01–06 + `8` B07).
- **Área productiva:** `SedeConfig.area_productiva_reducida_m2 == 62212.0` (`0` ocurrencias restantes de `61878.0` en `presupuesto_service.py` y `m01_m03_router.py`).
- **`semanas_ocupadas_por_ciclo`:** `semanas_ocupadas_por_ciclo(date(2026, 10, 3), 85, 12, 3)` (100 días desde sábado) incluye correctamente la semana final `202702` (`16` semanas).
- **`forecast_13wk`:** `generar_forecast_13wk(db)` ejecuta con redondeo entero `int(round(...))` sobre `510` variedades.
- **`calibracion_service`:** `ejecutar_iteraciones_segmentadas_por_flor(db, pd.DataFrame())` retorna `{"status": "empty", ...}` sin `IndexError`.

---

## 3. Evidencia de pruebas aisladas y build Angular

- **Pruebas aisladas (`tmp/planeacion_lote_b.db`, clon de respaldo):** `LOTE_B_VERIFICATION_PASSED` (`5/5` checks en verde).
- **Build Angular (`npx ng build --configuration production`):** `NG_BUILD_EXIT=0` (`25.563 s`, bundle inicial `377.41 kB`).

---

## 4. Veredicto del Lote B y arrastres a Lote C

- **Veredicto Lote B:** **`PASS`**
- **Arrastres a Lote C (portabilidad, limpieza y hardening):**
  - Empaquetado portable Windows (`scripts/build_portable_windows.ps1` + `_theme_prefs_path()` en `app/core/normalizers.py` usando `SOP_DATA_DIR`).
  - Limpieza `.gitignore` (`backups/`, `tmp/`, `logs/`), limpieza UI de botón duplicado en `parametrizacion.component.ts` y propagación de `err?.error?.detail` en handlers Angular (`O4-04`..`O4-06`).
  - Reemplazo de `int(pd.to_numeric(..., errors='coerce') or 0)` y `sqlite3.connect` en `enraizamiento_service.py` (`O3B-05`, `O3B-06`).
