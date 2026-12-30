# Última Entrega — `[SOP-ML-05]`

## Alcance Implementado
- **Ticket:** `[SOP-ML-05]` — Reconciliación de Varianza Agregada en Banda Conformal `P10–P90` (`T1 < T2 < T3`) y protección de escala Y en Balance Oferta vs. Plan.
- **Ramas actualizadas y subidas a `origin`:**
  - `staging/terraplan` (`feat/terraplan-premium`): commit `cbe3396`
  - `deploy/regional-planning`: commit `f52292d`

## Archivos Modificados
1. `app/services/ml_forecast_service.py`:
   - `obtener_bandas_conformal_balance(...)`:
     - Reemplazada la suma lineal de extremos (`SUM(p10)` / `SUM(p90)`) por reconciliación de varianza agregada ($\sqrt{\sum \sigma_i^2}$ por semana sobre `ml_predicciones_hibridas`) combinada con progresión monótona por horizonte (`T1 < T2 < T3`), eliminando la saturación `-45%/+50%` en T1 y el escalón invertido en `S202713`.
2. `frontend-angular/src/app/features/balance-sop/balance-sop.component.ts`:
   - Protegido `yMax` en `tramosAreaChart()` acotando la contribución de `oferta_p90` a `maxMain * 1.18` para no achatar las curvas principales de oferta y plan.
3. `tests/test_sop_ml_04.py`:
   - Agregada aserción verificando progresión monótona `T1 < T2 < T3`, ausencia de salto negativo en semana 13 y tope saludable (`<= 14%`) en T1.

## Resultados de Verificación
- **En `staging/terraplan` (`cbe3396`):**
  - `pytest tests/test_sop_ml_04.py tests/test_sop_curv_01.py tests/test_sop_var_01.py tests/test_movil_pilotos_crud.py -v`: `8 passed, 14 warnings in 6.81s`
  - `scripts/check_ui_consistency.py`: `UI Consistency Check OK (0 duplicados base ni estilos inline prohibidos).`
  - `npx ng build --configuration production`: 0 errores, 0 warnings
- **En `deploy/regional-planning` (`f52292d`):**
  - `pytest tests/test_sop_ml_04.py tests/test_sop_curv_01.py tests/test_sop_var_01.py tests/test_movil_pilotos_crud.py -v`: `8 passed, 14 warnings in 9.05s`
  - `scripts/check_ui_consistency.py`: `UI Consistency Check OK (0 duplicados base ni estilos inline prohibidos).`
  - `npx ng build --configuration production`: 0 errores, 0 warnings
