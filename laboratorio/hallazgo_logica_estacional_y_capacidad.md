# Hallazgos y Propuesta de Manejo — Lógica de Proyección y Capacidad (Para Auditoría)

**Fecha:** 2026-12-30  
**Contexto:** Revisión posterior a `SOP-CURV-01` (`2d5395f`), `SOP-ML-05` (`f52292d`) y banner de `Capacidad Finita`.

---

## 1. Mezcla estacional `±6 semanas` anclada a `date.today()` (`SOP-CURV-01`)

- **Archivo:** `app/services/forecast_service.py` (`calcular_curvas_dinamicas`, líneas 131–167).
- **Situación actual:**
  - Calcula `woy_ref = date.today().isocalendar()[1]` y filtra ciclos históricos cuya `FechaSiembra` esté dentro de `±6` semanas de **la semana de hoy**.
  - Aplica esa única curva (`80% histórico + 20% estacional`) a **todo el horizonte de 52 semanas** (Tramo 1, Tramo 2 y Tramo 3 completo).
- **Impacto lógico:**
  - Si se consulta en semana 53 (diciembre), pedidos proyectados para siembras de mitad de año (junio–agosto) heredan el comportamiento estacional de diciembre.
  - Cada cambio de semana ISO (lunes) recalcula el `woy_ref`, moviendo ligeramente incluso semanas lejanas del horizonte.
- **Cómo manejarlo (propuesta para Desarrollo):**
  1. **Opción recomendada (por `FechaSiembra` del lote/pedido):** parametrizar `calcular_curvas_dinamicas` (o una función auxiliar `obtener_curva_estacional(variedad, woy_siembra)`) usando la **semana ISO de `FechaSiembra` de cada lote en campo o pedido futuro**, con un caché interno por `(variedad, woy_siembra)` para no recalcular 52 veces por variedad.
  2. **Opción mínima de corto plazo:** aplicar la mezcla con `woy_ref = today` únicamente a **Tramo 1 y Tramo 2** (siembras cercanas al corte actual), y usar la **curva histórica pura (sin sesgo de hoy)** o la **estacionalidad de la semana objetivo de siembra** en **Tramo 3** (`Pedido MVA`).

---

## 2. Reabsorción en Capacidad Finita vs Ventana Comercial / Fiesta

- **Archivo:** `app/services/capacidad_finita_service.py` (`aplicar_capacidad_finita_pedido_mva`, líneas 676–695) y banner en `balance-sop.component.ts`.
- **Situación actual:**
  - `semanas_sugeridas_reabsorcion` toma las primeras 6 semanas futuras en orden cronológico con `camas_libres >= 1.0` (`techo - occ_sim >= 1.0`).
- **Impacto lógico:**
  - La sugerencia refleja únicamente **holgura física de espacio en suelo**, sin distinguir si mover una siembra a esas semanas saca la cosecha de la fiesta o ventana comercial objetivo (ej. San Valentín / Madres), ni si la holgura ocurre antes o después de la semana saturada.
- **Cómo manejarlo (propuesta para Desarrollo):**
  1. **Filtro de proximidad y ventana:** priorizar semanas con holgura **cercanas a la semana saturada** (ej. `±1` a `±2` semanas antes que saltos lejanos) y marcar en el payload si la sugerencia es **adelanto** (`< semana_pico`) o **atraso** (`> semana_pico`).
  2. **Claridad en UI:** ajustar el texto del banner en `Balance S&OP` para indicar explícitamente que son **"semanas con holgura física en suelo (validar impacto en fecha de cosecha/fiesta)"**, evitando que Planeación asuma automáticamente que cualquier semana listada sirve para la misma fiesta.

---

## 3. Banda Conformal en Balance (`SOP-ML-05`) — Lectura e Interpretación

- **Archivo:** `app/services/ml_forecast_service.py` (`obtener_bandas_conformal_balance`, líneas 731–812).
- **Estado:** la reconciliación de varianza agregada ($\sqrt{\sum \sigma_i^2}$) corrigió la saturación en T1 y el escalón invertido en `W+13`.
- **Observaciones menores para mantener consistencia:**
  1. **Lectura de negocio:** como mezcla `0.55 * h_margin + 0.45 * rel_ml` con crecimiento monótono (`max(prev_lo, rel_lo)`), se comporta como una **envolvente monótona de riesgo por horizonte** (`~8.5%` en T1 → `~15%` en T2 → `~25%` en T3). Conviene reflejar en el tooltip de la gráfica que representa *"Rango de incertidumbre creciente por horizonte (P10–P90)"*.
  2. **Aislamiento por sede (preventivo):** en la consulta SQL a `ml_predicciones_hibridas` (líneas 745–752), validar/agregar filtro por `sede_id` cuando la tabla conviva con múltiples sedes en una misma base.
