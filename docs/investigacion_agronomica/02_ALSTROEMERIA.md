# Investigación Agronómica: Alstroemeria (*Alstroemeria hybrida*)

> **Aplicación en TerraPlan:** Sede `FD` (*Finca Flores del Día* — La Ceja, Antioquia, `698` camas, `40.527 m²`) y calibración del motor `perenne` (`mva_service.py`, `forecast_service.py`, `mano_obra`).

---

## 1. Dinámica Biológica: Ondas de Brotación (*Flushing Cycles*)
Estudios de *Wageningen UR (`wur.nl`)*, *Wülfinghoff*, *PubMed/NIH* y guías técnicas de *Asocolflores* / *Metroflor Colombia*:
- **Planta rizomatosa perenne:** los brotes emergen de rizomas subterráneos en ondas sucesivas (**flushing cycles**) con duración de **6 a 8 semanas** bajo condiciones no sincronizadas, y vida útil comercial típica de **2 a 3 años** (hasta varios años según manejo y renovación).
- **Disparadores ambientales:**
  - **Temperatura de suelo (factor crítico):** rango óptimo radicular **`15 °C` a `18 °C`**. Temperaturas de suelo **`> 20–22 °C`** inducen dormancia del rizoma o brotación masiva de **tallos ciegos** (sin botón floral).
  - **Fotoperiodo e intensidad lumínica:** planta de día largo cuantitativa (duración crítica **`12–14 h`**); alta radiación acelera la inducción floral junto con temperaturas frescas de raíz.

---

## 2. Manejo Cultural: Entresaque / Raleo y Activación de Picos (*Shoot Thinning / Pulling*)
Práctica agronómica central en Colombia (*Metroflor Colombia*, *UNAD*, *ICAR*, *Wülfinghoff*):
- **Proporción óptima de cama:** mantener aproximadamente **75% tallos comerciales (florales)** y **25% tallos vegetativos/de reserva** para sostener fotosíntesis y alimentar el siguiente brote.
- **Técnica — Arrancado (*Pulling*) vs. Corte:**
  - En camas establecidas se **arranca** (*pulling*) el tallo desde la zona de abscisión en el rizoma (evita pudriciones de tocones). En cultivos jóvenes o híbridos frágiles se corta.
- **Intensidad y propósito:** eliminar **20–30%** de masa no productiva (tallos ciegos, delgados `<7–8 mm`, torcidos o enfermos) mejora ventilación (*Botrytis*) y redirige fotoasimilados hacia tallos exportables.
- **Activación / "Pelado" de camas para picos de temporada:**
  - Al ejecutar un raleo/poda profunda de limpieza **12 a 16 semanas** antes en zonas más templadas/luminosas (ej. La Ceja ~2.140 msnm) — o **16 a 20 semanas** en Sabana más fría — se rompe la dominancia apical y se sincroniza el rebrote para concentrar cosecha en **San Valentín (`W05–W06`)** o **Día de la Madre (`W16–W18`)**, generando un **valle previo corto** seguido de un **pico pronunciado**.

---

## 3. Validación Empírica con Datos Reales de `FD` (`2025`)
Al analizar el año estable **2025** en `FD` (`40.526,9 m²`, `S202501–S202552`):
- **Producción anual:** `13.060.564` tallos → promedio **`251.165` tallos/sem** (**`6,20 tallos/m²/sem`**), alineado con el reto de `6,73 T/M2 Exportable` en `Pronosticador_AL.xlsx`.
- **Picos estacionales comprobados:** `S202506` (`1,14x` · `7,04 t/m²/sem`) y `S202516–S202521` (`1,24x` · `7,66 t/m²/sem`).
- **Firma de activación/valle:** el mínimo de 2025 (`S202515`: `0,85x`) ocurre justo antes del pico de Madres (`S202516`: `1,24x`), y el valle post-Madres (`W24–W29`: `0,81x`) reduce el corte ~19%.
- **Periodicidad de picos:** la autocorrelación semanal (`2023–2026`) muestra rebote positivo en **`lag 12–13` semanas** (`+0,237`), coincidiendo con la distancia San Valentín (`W05`) → Madres (`W17`), y un backtest con **Base estable × Índice Estacional `W01..W52`** reduce el `WAPE` de `22,6%` (plano) a **`17,3%`**.

---

## 4. Oportunidades de Optimización para TerraPlan (`FD` y Módulo `MO`)
1. **Calibración sobre año base estable (`2025`):** usar `tallos/m²/sem` reciente (`~6,20 t/m²/sem` bruto / exportable neto tras `%Nacional`) modulado por índice estacional `W01..W52`.
2. **Registro de eventos de Activación / Raleo:** vincular el registro de *entresaque/activación* en `MO` como disparador de valle corto + pico programado a `+12..16` semanas.
3. **Alerta por temperatura:** monitorear olas cálidas (`>20–22 °C` sostenidos) como riesgo de tallos ciegos.

---

## 5. Fuentes de Referencia
- *Wageningen UR (`wur.nl`)* — Photoperiod, daily light integral, and flower induction in *Alstroemeria*.
- *Wülfinghoff Alstroemeria* (`wulfinghoff.nl`) — Soil cooling (`15–18 °C`), pulling technique, and shoot thinning guidelines.
- *PubMed / NIH* & *ICAR* — Shoot thinning intensity (`20–30%`), stem grade quality, and yield response.
- *Metroflor Colombia* & *UNAD* — Manejo de entresaque (75/25), nutrición K/Ca/B y activación de picos en Colombia.
