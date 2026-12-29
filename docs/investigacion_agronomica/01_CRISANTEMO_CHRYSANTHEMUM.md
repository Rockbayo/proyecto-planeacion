# Investigación Agronómica: Crisantemo (*Chrysanthemum × morifolium*)

> **Aplicación en TerraPlan:** Sede `CH` (*Jardines de Chía* — Pompón: Daisy, Novelty, Cushion) y calibración del motor `ciclo_corto` (`fenologia_service.py`, `mva_service.py`, `precision-calibracion`).

---

## 1. Control Fotoperiódico y Fases del Ciclo
- **Planta de día corto (cualitativa/cuantitativa):** la iniciación floral se dispara cuando la oscuridad continua supera **11 a 12 horas** (fotoperiodo efectivo `< ~13 h`), según cultivar (*HortScience*; *ISHS*; *MSU Extension*).
- **Tres fases fisiológicas diferenciadas:**
  1. **Fase Vegetativa (Día Largo, LD):** elongación de tallo y área foliar bajo luz suplementaria (noches interrumpidas).
  2. **Iniciación de Botón Floral (RBI):** primeras **2 a 4 semanas** desde el inicio de días cortos (SD). Es la ventana de mayor sensibilidad térmica.
  3. **Desarrollo de Botón a Antesis:** desde botón visible hasta apertura comercial; gobernado principalmente por acumulación térmica (**GDD**).

---

## 2. Tiempo Térmico (GDD), Temperaturas Cardinales y *Heat Delay*
Estudios publicados en *Scientia Horticulturae*, *Horticulture Research* y *SciELO Brazil*:
- **Temperaturas cardinales:**
  - **$T_{base}$ ($T_{min}$):** `0 °C` a `7 °C` según cultivar y ventana fenológica.
  - **$T_{opt}$:** **`18 °C` a `22 °C`** (máxima tasa de progreso hacia floración $1/d$).
  - **$T_{max}$:** `30 °C` a `35 °C`.
- **No linealidad térmica:** las funciones **beta o polinomiales** superan en precisión al modelo lineal simple de GDD cuando ocurren extremos térmicos diurnos bajo plástico.
- **Fenómeno *Heat Delay* (Retraso por Calor):** temperaturas sostenidas **`> 28–30 °C`** durante las primeras `2–4` semanas de día corto retrasan o bloquean la iniciación floral (*MSU Extension*), desplazando la fecha de corte sin que un modelo GDD lineal simple lo detecte (de hecho, el GDD lineal predice *adelanto* cuando en realidad ocurre *retraso*).
- **Control de altura (`DIF`):** la diferencia térmica día–noche ($T_{día} - T_{noche}$) regula la elongación de entrenudos sin alterar sustancialmente el ritmo de desarrollo floral (*NIH/PMC*).

---

## 3. Oportunidades de Optimización para TerraPlan (`CH` y Motores `ciclo_corto`)
1. **Detector de *Heat Delay*:** cruzar `clima_diario_sede` (`Tmax > 28 °C`) específicamente durante las **semanas 1–4 de día corto** de cada lote para emitir alerta temprana de retraso (en lugar de asumir adelanto lineal por calor).
2. **Curva térmica no lineal (Beta / Capada):** limitar o penalizar la acumulación de GDD por encima de $T_{opt}$ (`22 °C`) hasta $T_{max}$ (`32 °C`) en `fenologia_service.py` para reducir el `WAPE` en semanas cálidas.
3. **Separación de sensibilidad por fase:** calibrar `alpha` diferenciando sensibilidad térmica en iniciación vs. llenado/antesis.

---

## 4. Fuentes de Referencia
- *Horticulture Research* — Integrated photo-thermal modeling of chrysanthemum flowering rate ($1/d$ vs DLI, photoperiod, temperature).
- *Scientia Horticulturae* / *SciELO Brazil* — Cardinal temperatures ($T_{base}, T_{opt}, T_{max}$) and nonlinear beta models in chrysanthemum.
- *Michigan State University (MSU) Extension* & *NC State Extension* — Photoperiodic control, short-day initiation (2–4 weeks), and Heat Delay (`>28–30 °C`).
- *ISHS (Acta Horticulturae)* & *PubMed/NIH* — DIF (day/night temperature differential) and stem elongation management.
