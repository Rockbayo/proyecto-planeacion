# Última Entrega — `[SOP-ML-04]`

## Alcance Implementado
- **Ticket:** `[SOP-ML-04]` — Mejoras Científicas de Proyección (PTQ + Señal Temprana de Desbotone, Reconciliación Jerárquica MinT, Bandas Conformal P10/P90 en Balance Oferta vs. Plan y Contraste de Aprovechamiento Real de Finca vs. Muestra Piloto). *(Sin modelos de supervivencia y manteniendo la regla semanal de `[PIL-SYNC-02]`.)*
- **Ramas actualizadas y subidas a `origin`:**
  - `staging/terraplan` (`feat/terraplan-premium`): commit `5c2afee`
  - `deploy/regional-planning`: commit `f47fdec`

## Archivos Modificados / Creados
1. `app/services/ml_forecast_service.py`:
   - Agregado Cociente Fototermal `ptq_semanal = radiacion_prom_mj / max(1.0, gdd_semanal)` junto con rezagos `ptq_semanal_lag1` y `ptq_semanal_lag2` en `LABELS_DRIVERS`, entrenamiento e inferencia.
   - Agregada calibración Conformal out-of-sample (cuantil 80% sobre residuales relativos de backtest) para `tallos_ml_p10` y `tallos_ml_p90`.
   - Implementada `reconciliar_jerarquico_mint(...)` (MinT / variance-weighted 3 niveles: Finca -> Flor -> Variedad) garantizando suma entera exacta sin discrepancias de redondeo.
   - Implementada `obtener_bandas_conformal_balance(...)` para exponer `oferta_p10` y `oferta_p90` en Balance Oferta vs. Plan.
2. `app/services/fenologia_service.py`:
   - Implementada `calcular_desplazamiento_desbotone_piloto(...)` (`delta_dias_desbotone` acotado a `[-7, +7]` días sin escribir en `historico_curvas`) integrada en `obtener_pulso_termico_lotes` (`desbotone_temprano`).
3. `app/services/recepcion_diaria_service.py`:
   - Extendido `calcular_aprovechamiento_resumen(db)` manteniendo el ponderado real de `historico_curvas` y agregando `aprovechamiento_poscosecha_real_pct`, `tallos_recepcion_recientes`, `plantas_cosecha_recientes` y `brecha_aprov_piloto_vs_finca_pp` cruzando `recepcion_diaria_poscosecha` vs `siembras`.
4. `api/routers/m01_m03_router.py`:
   - `GET /api/m03/balance` ahora incluye `oferta_p10` y `oferta_p90` en cada semana de `serie_semanal`.
5. `frontend-angular/src/app/features/balance-sop/balance-sop.component.ts`:
   - Renderizada la banda sombreada `Rango Conformal P10–P90` en la gráfica de `Balance 3 Tramos` con tooltip legible y ajuste automático de `yMax`.
6. `tests/test_sop_ml_04.py`:
   - Pruebas unitarias aisladas cubriendo PTQ, reconciliación MinT, bandas conformal P10/P90, desplazamiento de desbotone y contraste de aprovechamiento real.

## Resultados de Verificación
- **En `staging/terraplan` (`5c2afee`):**
  - `pytest tests/test_sop_ml_04.py tests/test_movil_pilotos_crud.py -v`: `6 passed, 13 warnings in 5.44s`
  - `scripts/check_ui_consistency.py`: `UI Consistency Check OK (0 duplicados base ni estilos inline prohibidos).`
  - `npx ng build --configuration production`: 0 errores, 0 warnings
- **En `deploy/regional-planning` (`f47fdec`):**
  - `pytest tests/test_sop_ml_04.py tests/test_movil_pilotos_crud.py -v`: `6 passed, 13 warnings in 6.28s`
  - `scripts/check_ui_consistency.py`: `UI Consistency Check OK (0 duplicados base ni estilos inline prohibidos).`
  - `npx ng build --configuration production`: 0 errores, 0 warnings
