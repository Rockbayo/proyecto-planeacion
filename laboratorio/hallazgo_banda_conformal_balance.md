# Hallazgo Técnico — Desfase en Banda Conformal P10–P90 (Balance 3 Tramos)

- **Fecha:** 2026-12-30
- **Rama:** `deploy/regional-planning` (commit base `829eefb`)
- **Alcance:** `app/services/ml_forecast_service.py` (`obtener_bandas_conformal_balance`) y `frontend-angular/src/app/features/balance-sop/balance-sop.component.ts`
- **Destinatario:** Auditoría → Desarrollo

---

## 1. Síntoma Observado en Producción (`S202653`–`S202719`)

Al consultar `/api/m03/balance?horizonte=52` sobre la sede `CH`, la banda conformal (`oferta_p10`, `oferta_p90`) presenta dos anomalías visibles en la gráfica de **Balance Oferta vs. Plan**:

| Semana | Tramo | Oferta (`oferta_total`) | `oferta_p10` | `oferta_p90` | Amplitud Relativa |
| :--- | :---: | ---: | ---: | ---: | :---: |
| `S202653` | T1 | `164.907` | `90.699` | `247.360` | **`-45% / +50%`** |
| `S202704` | T1 | `658.438` | `362.141` | `987.657` | **`-45% / +50%`** |
| `S202712` | T2 | `251.609` | `138.385` | `377.414` | **`-45% / +50%`** |
| `S202713` | T2 | `201.549` | `147.355` | `255.743` | **`±27%`** *(salto abrupto)* |
| `S202715` | T3 | `640.545` | `465.109` | `815.981` | **`±27%`** |

1. **Incertidumbre invertida entre corto y largo plazo:** de `S202653` a `S202712` (cultivos ya sembrados en campo y enraizamiento), el rango está pegado al tope **`-45% / +50%`**, mientras que en **`S202713`** (horizonte más lejano) se contrae súbitamente a **`±27%`**.
2. **Achatamiento de la gráfica principal:** en `S202704`, `oferta_p90 = 987.657` obliga a `balance-sop.component.ts` (`yMax = Math.ceil((maxVal * 1.24) / 50000) * 50000`) a escalar el eje Y hasta **`1.250k`**, comprimiendo verticalmente la curva real de oferta (`200k–658k`).

---

## 2. Causa Raíz en Código

En `app/services/ml_forecast_service.py` (`obtener_bandas_conformal_balance`, líneas 740–773):
- Para las primeras 13 semanas presentes en `ml_predicciones_hibridas` (`S202653`–`S202712`), se agregan los cuantiles por suma directa variedad por variedad (`SUM(tallos_ml_p10)` y `SUM(tallos_ml_p90)`).
- Al sumar los extremos `P10` y `P90` individuales de ~30 variedades sin reconciliación de varianza agregada (asumiendo correlación perfecta `+1` entre todas las variedades), la razón `p10_ml / p50_ml` y `p90_ml / p50_ml` satura los clamps `0.55` y `1.50`.
- A partir de `S202713` (fuera de `ml_predicciones_hibridas`), cambia al fallback basado en `wape_ml_backtest` (`base_rel_margin + 0.0025 * idx`), generando el escalón inverso de `±50%` → `±27%`.

---

## 3. Recomendación para Auditoría / Desarrollo

1. **Conformalización progresiva y calibrada a nivel agregado semanal:**
   - Calcular la banda conformal semanal usando el error/WAPE agregado out-of-sample (o varianza reconciliada $\sqrt{\sum \sigma_i^2}$ en lugar de suma lineal $\sum \sigma_i$), de forma que el ancho crezca monótonamente con el horizonte (`Tramo 1 < Tramo 2 < Tramo 3`, ej. `±8–12%` en T1, `±12–18%` en T2, `±18–25%` en T3).
2. **Proteger la escala visual en `balance-sop.component.ts`:**
   - Evitar que un pico extremo de `oferta_p90` duplique el eje Y por encima de `1.24 × max(oferta, plan)` (o acotar la banda agregada T1 para que `P90` no supere `~1.15–1.20x` de la oferta real en campo).
