# Informe de Entrega — Ticket `FD-OFE-01` (Oferta Continua Perenne en `FD`)

- **Rama:** `feat/terraplan-premium`
- **Commit local:** `2d60954`
- **Alcance:** Proyección continua semanal para especies `perenne` (`Alstroemeria` en `FD`) dentro de `generar_forecast_3_tramos` (`app/services/mva_service.py`) y corrección del `KeyError 'flor'` en `calcular_requerimiento_gdd_variedades` (`app/services/fenologia_service.py`), sin afectar fincas de ciclo corto (`CH`).

---

## 1. Resumen de Cambios Implementados (`2d60954`)

1. **`app/services/mva_service.py` (`generar_forecast_3_tramos`):**
   - Detecta `tipo_ciclo == "perenne"` desde `EspecieCultivoConfig` / `SedeConfig`.
   - Para lotes activos `perenne`, proyecta oferta continua semanal a lo largo de todo el horizonte vigente (`sems_t1 + sems_t2 + sems_t3`, 52+ semanas), calculando la tasa semanal por variedad a partir de su promedio histórico reciente en `RecepcionDiariaPoscosecha` (bloques activos, proporcional a `area_m2` de cada cama), con respaldo en `meta_tallos_m2_anual / 52.0` o `curvas`.
   - Incluye `g3_suelo_per` en `sems_t3` exclusivamente para `perennial_vars`, manteniendo intacta la lógica de 3 tramos de ciclo corto en `CH`.
2. **`app/services/fenologia_service.py` (`calcular_requerimiento_gdd_variedades`):**
   - Protegidos `df_rec.groupby("flor")` y `df_rec.groupby("variedad")` con `if not df_rec.empty:` cuando la sede aún no tiene registros en `historico_curvas`, eliminando el `KeyError: 'flor'` y el warning en `mva_service`.
3. **`tests/test_seed_finca_fd.py`:**
   - Agregada verificación de `generar_forecast_3_tramos(fd_db, horizonte_semanas=52)` comprobando oferta `> 0` en todo el horizonte vigente.

---

## 2. Archivos Modificados (`2d60954`)

- `app/services/mva_service.py`
- `app/services/fenologia_service.py`
- `tests/test_seed_finca_fd.py`

---

## 3. Resultados de Verificación

| Verificación | Comando | Resultado |
|---|---|---|
| Pruebas Aisladas | `..\proyecto-planeacion\.venv\Scripts\python.exe -m pytest tests/test_seed_finca_fd.py tests/test_whatif_3_modos.py tests/test_multifinca_isolation.py tests/test_temporadas_flor_y_cerofallbacks.py -q` | **20 passed** in `23.24s` |
| Consistencia UI | `..\proyecto-planeacion\.venv\Scripts\python.exe scripts/check_ui_consistency.py` | **OK** (`0 duplicados base ni estilos inline prohibidos`) |
| Build Producción Angular | `npx ng build --configuration production` | **OK** (exit code `0`, **0 errores, 0 warnings**, `21.867 s`) |

---

## 4. Qué debe inspeccionar / validar el Auditor

1. Seleccionar `FD` en `/dashboard-sop` y `/balance-sop` y verificar **Oferta de Cosecha > 0** en todo el horizonte vigente (`52` semanas) y `Oferta vs. Plan` calculado.
2. Confirmar que `CH` mantiene intacta su proyección en 3 tramos de ciclo corto y que no aparece el warning `Aviso inicializando fenología GDD en mva_service: 'flor'`. *(Commits locales en `feat/terraplan-premium`, sin `git push`).*
