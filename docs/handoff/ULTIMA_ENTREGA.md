# Última Entrega — `[SOP-CURV-01]`

## Alcance Implementado
- **Ticket:** `[SOP-CURV-01]` — Curvas Fenológicas Robustas: mediana en `dia_inicio`, descomposición Forma–Escala (*Shape–Scale*) garantizando `sum(c1..c15) == aprov`, y mezcla estacional (`±6` semanas en `FechaSiembra`, `20%` sobre el histórico).
- **Ramas actualizadas y subidas a `origin`:**
  - `staging/terraplan` (`feat/terraplan-premium`): commit `61598f4`
  - `deploy/regional-planning`: commit `2d5395f`

## Archivos Modificados / Creados
1. `app/services/forecast_service.py`:
   - `calcular_curvas_dinamicas(...)`:
     - Reemplazado `.mean()` por `.median()` (con redondeo) para `dia_inicio_hist` y `dia_inicio_nuevo`, evitando desplazamiento por lotes atípicos extremos.
     - Implementada descomposición *Shape–Scale* (`_calc_shape_and_aprov`) separando la distribución porcentual de cortes (`shape_i`, ponderada por plantas válidas) del aprovechamiento (`aprov = tallos / plantas`), reconstruyendo `c1..c15 = shape_suav * aprov_suav` con invariante `sum(c1..c15) == aprov_suav`.
     - Incorporada mezcla estacional (`20%` sobre el bloque histórico cuando `len(df_var_all) > ciclos_var`) con ventana circular `±6` semanas en `FechaSiembra`.
     - Mantenida compatibilidad total con `variedad_espejo` (`[SOP-VAR-01]`).
2. `tests/test_sop_curv_01.py`:
   - Valida inmunidad de `dia_inicio` ante outlier extremo (`140` días), invariante `sum(c1..c15) == aprov` (tolerancia `1e-6`) y herencia con `variedad_espejo`.

## Resultados de Verificación
- **En `staging/terraplan` (`61598f4`):**
  - `pytest tests/test_sop_curv_01.py tests/test_sop_var_01.py tests/test_sop_ml_04.py tests/test_movil_pilotos_crud.py -v`: `8 passed, 14 warnings in 7.41s`
- **En `deploy/regional-planning` (`2d5395f`):**
  - `pytest tests/test_sop_curv_01.py tests/test_sop_var_01.py tests/test_sop_ml_04.py tests/test_movil_pilotos_crud.py -v`: `8 passed, 14 warnings in 7.09s`
