# Última Entrega — `[SOP-CAL-02]`

## Alcance Implementado
- **Ticket:** `[SOP-CAL-02]` — Penalización de Sesgo (`0.15 * abs(bias_v)` en `score_v`), `Dias_Inicio.median()` y mezcla estacional `±6` semanas en `aprov_hist` dentro de `calibracion_service.py`.
- **Ramas actualizadas y subidas a `origin`:**
  - `staging/terraplan` (`feat/terraplan-premium`): commit `61f5239`
  - `deploy/regional-planning`: commit `0795522`

## Archivos Modificados / Creados
1. `app/services/calibracion_service.py`:
   - Agregada función `calcular_score_con_bias(wape_compuesto, bias_v)` (`wape_compuesto + 0.15 * abs(bias_v)`) e integrada en `_evaluar_punto` conservando `wape_%` y `bias_%` reportados.
   - Reemplazado `.mean()` por `.median()` en `d_ini_hist` y `d_n` sobre `Dias_Inicio`.
   - Aplicada mezcla estacional `±6` semanas (`20%` sobre el bloque histórico `aprov_hist`) alineada con `[SOP-CURV-01]` cuando `FechaSiembra` está disponible y `len(df_v) > N`.
2. `tests/test_sop_cal_02.py`:
   - Prueba unitaria validando desempate de `score_v` por `|bias|` y ejecución integrada del calibrador con outlier extremo en `Dias_Inicio` y mezcla estacional.

## Resultados de Verificación
- **En `staging/terraplan` (`61f5239`):**
  - `pytest tests/test_sop_cal_02.py tests/test_sop_curv_01.py tests/test_sop_var_01.py tests/test_sop_ml_04.py tests/test_movil_pilotos_crud.py -v`: `9 passed, 14 warnings in 10.47s`
- **En `deploy/regional-planning` (`0795522`):**
  - `pytest tests/test_sop_cal_02.py tests/test_sop_curv_01.py tests/test_sop_var_01.py tests/test_sop_ml_04.py tests/test_movil_pilotos_crud.py -v`: `9 passed, 14 warnings in 10.01s`
