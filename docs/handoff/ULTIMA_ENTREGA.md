# Informe de Entrega — Tickets `CH-FEN-01`, `CH-CAL-01` y Pruebas Cuarto Frío `W+1`

- **Rama:** `feat/terraplan-premium`
- **Commit local:** `a82da68`
- **Alcance:** Motor fenológico no lineal por cardinales, frontera `corte_luz` real y detector *Heat Delay* (`CH-FEN-01`), indicadores agronómicos DLI / relación fototérmica y DIF (`CH-CAL-01`), y actualización de `tests/test_capacidad_finita_mva.py` para la regla de cuarto frío `+1` semana.

---

## 1. Resumen de Cambios Implementados (`a82da68`)

1. **`[CH-FEN-01]` Motor Fenológico No Lineal, `corte_luz` Real y *Heat Delay* (`app/services/fenologia_service.py`):**
   - `calcular_gdd_cardinal_diario`: curva beta no lineal de Wang & Engel ($T_{base}=4\,^\circ\text{C}$, $T_{opt}=20\,^\circ\text{C}$, $T_{max}=33\,^\circ\text{C}$) usando `temp_max`, `temp_min` y `temp_media` de `clima_diario_sede` (con respaldo en `gdd_base`).
   - `calcular_requerimiento_gdd_variedades` y `calcular_desplazamiento_gdd_lote`: frontera LD/SD unificada mediante `variedades.corte_luz` (o `fecha_corte_luz` del lote), eliminando el desfase `0.62` vs `0.72`.
   - Detector *Heat Delay*: identifica días con `temp_max >= 28 °C` (o noches cálidas con `temp_max >= 26.5 °C` y `temp_min >= 15 °C`) dentro de las primeras `28` días de Día Corto (SD), penalizando con atraso térmico (`delta_dias > 0`) y exponiendo `heat_delay_alerta`, `heat_delay_dias` y `heat_delay_lotes`.
2. **`[CH-CAL-01]` Indicadores DLI y DIF (`app/services/clima_service.py`, `sop.model.ts`, `precision-calibracion.component.ts`):**
   - `calcular_indicadores_calidad_clima`: calcula `dli_exterior_mol`, `dli_invernadero_mol`, `relacion_fototermica`, `riesgo_calibre` (ventana 35 días) y `dif_prom_c` / `alerta_dif` (ventana 28 días, umbral `12.0 °C`), integrados en `obtener_metricas_semana_actual_clima`.
   - `precision-calibracion.component.ts`: barra compacta `.agro-telemetry-bar` dentro del card de parámetros vigentes mostrando **DLI Inv.**, **DIF (3–4 sem)** y **Heat Delay** sin alterar la altura del layout.
3. **Pruebas (`tests/test_capacidad_finita_mva.py`, `tests/test_ch_fenologia_calidad.py`):**
   - Actualizado `test_03_tope_fisico_y_brecha_sin_capacidad` (bloqueando `202709` para validar brecha sin cupo en `W+1`) y agregado `test_05_cuarto_frio_maximo_1_semana` (reubicación a `W+1` y tope estricto sin cascada a `W+2`).
   - Creado `tests/test_ch_fenologia_calidad.py` cubriendo curva cardinal, `corte_luz`, *Heat Delay*, DLI y DIF.

---

## 2. Archivos Modificados (`a82da68`)

- `app/services/fenologia_service.py`
- `app/services/clima_service.py`
- `frontend-angular/src/app/core/models/sop.model.ts`
- `frontend-angular/src/app/features/precision-calibracion/precision-calibracion.component.ts`
- `tests/test_capacidad_finita_mva.py`
- `tests/test_ch_fenologia_calidad.py`

---

## 3. Resultados de Verificación

| Verificación | Comando | Resultado |
|---|---|---|
| Pruebas Backend | `..\proyecto-planeacion\.venv\Scripts\python.exe -m pytest tests/test_capacidad_finita_mva.py tests/test_ch_fenologia_calidad.py tests/test_whatif_3_modos.py tests/test_seed_finca_fd.py -q` | **25 passed** in `9.29s` |
| Consistencia UI | `..\proyecto-planeacion\.venv\Scripts\python.exe scripts/check_ui_consistency.py` | **OK** (`0 duplicados base ni estilos inline prohibidos`) |
| Build Producción Angular | `npx ng build --configuration production` | **OK** (exit code `0`, **0 errores, 0 warnings**, `13.593 s`) |

---

## 4. Qué debe inspeccionar / validar el Auditor

1. En `/precision-calibracion` (`Calibración ML y Telemetría`), verificar la barra de telemetría **DLI Inv.**, **DIF (3–4 sem)** y **Heat Delay**, manteniendo `gapPx === 12px` y `docHasVScroll === false`.
2. Validar que `test_capacidad_finita_mva.py` y `test_ch_fenologia_calidad.py` pasan al 100% sin regresiones. *(Commits locales en `feat/terraplan-premium`, sin `git push`).*
