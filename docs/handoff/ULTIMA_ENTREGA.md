# Informe de Entrega — Ticket `FD-ALTA-01` (Alta Finca `FD` / Alstroemeria)

- **Rama:** `feat/terraplan-premium`
- **Commit local:** `5c0d3f1`
- **Alcance:** Alta reproducible e idempotente de la nueva finca `FD` (`Alstroemeria`, `tipo_cultivo="perenne"`) desde `Pronosticador_AL.xlsx`, con estructura física de `11` bloques y `698` camas activas, catálogo limpio de variedades/colores, histórico semanal (`S202001`→`S202652`) y plan (`Plantilla 52`, `202640`→`202825`).

---

## 1. Resumen de Cambios Implementados

1. **`scripts/seed_finca_fd.py`:**
   - Parametriza `SedeConfig` (`codigo="FD"`, `tipo_cultivo="perenne"`, `camas_comerciales_actual=698`, `area_productiva_actual_m2=40526.9`, `meta_tallos_m2_anual=350.0`, coordenadas Antioquia/La Ceja) tanto en el registro maestro (`CH`) como en la BD aislada de `FD`.
   - Configura `EspecieCultivoConfig` (`Alstroemeria`, `perenne`, `granularidad_curva="semanal"`, `dias_preparacion_cama=0`, `semanas_enraizamiento=0`) y `TemporadaFlorConfig` propias de `Alstroemeria`.
   - Importa los `11` bloques (`01, 02, 03, 04, 05, 06, 07, 08, 10, 11, 7B`), `698` camas activas en `Ubicacion`, `MaestroCamaFisica` y `Siembra` (`61` combinaciones `Bloque + Variedad` de `52 SEM INFORME`).
   - Limpia filas totales/numéricas de `Produccion` e inserta `32` variedades reales de `Alstroemeria` con sus `9` códigos de color (`DP, GR, LV, OR, PK, PU, RD, WH, YW`).
   - Ingesta `21.262` registros históricos en `RecepcionDiariaPoscosecha`, `1.746` registros en `PlanAprobado`, `66` semanas con demanda > 0 en `PresupuestoProduccion` y `DistribucionMVA`.
   - Ejecutado en local dejando `data/fincas/FD/planeacion.db` lista para auditoría en vivo (sin versionar `data/planeacion.db`, `data/fincas/FD/` ni `data/seeds/` en Git).
2. **`tests/test_seed_finca_fd.py`:**
   - Prueba aislada con `tmp_path` validando los `11` bloques, `698` camas, `32` variedades, cero contaminación en `CH` y `obtener_capacidad_base(fd_db)["censo_totales"]["capacidad"] == 698`.

---

## 2. Archivos Versionados (`5c0d3f1`)

- `scripts/seed_finca_fd.py`
- `tests/test_seed_finca_fd.py`

---

## 3. Resultados de Verificación

| Verificación | Comando | Resultado |
|---|---|---|
| Seed CLI local | `..\proyecto-planeacion\.venv\Scripts\python.exe scripts/seed_finca_fd.py` | **OK** (`bloques=11`, `camas_activas=698`, `variedades=32`, `recepcion_rows=21262`, `plan_rows=1746`, `presupuesto_semanas=66`, `area_m2=40526.9`) |
| Capacidad `FD` | `obtener_capacidad_base(fd_db)` | `capacidad=698`, `ocupadas=698`, `ocupacion_pct=100.0%` |
| Pruebas Aisladas | `..\proyecto-planeacion\.venv\Scripts\python.exe -m pytest tests/test_multifinca_isolation.py tests/test_temporadas_flor_y_cerofallbacks.py tests/test_seed_finca_fd.py -q` | **13 passed** in `16.23s` |
| Consistencia UI | `..\proyecto-planeacion\.venv\Scripts\python.exe scripts/check_ui_consistency.py` | **OK** (`0 duplicados base ni estilos inline prohibidos`) |
| Build Producción Angular | `npx ng build --configuration production` | **OK** (exit code `0`, **0 errores, 0 warnings**, `17.048 s`) |

---

## 4. Qué debe inspeccionar / validar el Auditor

1. Seleccionar `FD` en el selector de fincas y validar **Resumen Ejecutivo**, **Capacidad & Ocupación** (`698` camas), **Balance**, **Curvas Fenológicas**, **Precisión & Calibración** y **Vista Regional** sin errores `4xx`/`5xx` ni fallbacks de `CH`.
2. Confirmar que `CH` mantiene intactas sus `1.128` camas y datos propios. *(Commits locales en `feat/terraplan-premium`, sin `git push`).*
