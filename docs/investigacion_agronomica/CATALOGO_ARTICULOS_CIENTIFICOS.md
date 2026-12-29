# Catálogo de Artículos Científicos de Referencia (Peer-Reviewed)

> Referencias verificadas con autores, año, revista, DOI/PMCID y su **aplicación matemática/operativa directa** en los motores de TerraPlan S&OP.

---

## 1. Crisantemo (*Chrysanthemum × morifolium*)

| # | Referencia (Autor, Año, Revista, DOI) | Hallazgo Cuantitativo / Ecuación | Aplicación en TerraPlan |
|---|---|---|---|
| **C1** | **Streck, N. A. (2004).** *A temperature response function for development of the chrysanthemum.* **Ciência Rural.** DOI: [`10.1590/S0103-84782004000100008`](https://doi.org/10.1590/S0103-84782004000100008) | Función no lineal (beta) de temperatura para tasa de desarrollo: $T_{min} \approx 0\text{–}5\,^\circ\text{C}$, $T_{opt} \approx 18\text{–}22\,^\circ\text{C}$, $T_{max} \approx 30\text{–}35\,^\circ\text{C}$. | Sustituir o acotar el GDD lineal en `fenologia_service.py` cuando $T > T_{opt}$. |
| **C2** | **Lee, J. H., & Heuvelink, E. (2003).** *Simulation of leaf area development based on dry matter partitioning and specific leaf area for cut chrysanthemum.* **Annals of Botany.** DOI: [`10.1093/aob/mcg039`](https://doi.org/10.1093/aob/mcg039) | Simulación de área foliar, partición de materia seca y tasa de desarrollo en tiempo térmico bajo cubierta. | Base para calibrar peso/calidad y densidad óptima (`esq/cama`). |
| **C3** | **Cockshull, K. E., & Kofranek, A. M. (1994).** *High night temperatures delay flowering, produce abnormal flowers and retard stem growth of cut-flower chrysanthemums.* **Scientia Horticulturae.** DOI: [`10.1016/0304-4238(94)90004-3`](https://doi.org/10.1016/0304-4238(94)90004-3) | Altas temperaturas nocturnas retrasan floración (*Heat Delay*), generan flores anormales y frenan elongación. | Alerta en `clima_diario_sede` cuando $T_{min}/T_{max}$ exceden umbrales en semanas SD 1–4. |
| **C4** | **Wang, C. H., Yeh, D. M., & Sheu, C. S. (2008).** *Heat tolerance and flowering-heat-delay sensitivity in relation to cell membrane thermostability in chrysanthemum.* **JASHS**, 133(6), 754. DOI: [`10.21273/JASHS.133.6.754`](https://doi.org/10.21273/JASHS.133.6.754) | Sensibilidad varietal diferencial al *Heat Delay* asociada a termoestabilidad de membrana celular. | Calibrar parámetro `alpha` / sensibilidad térmica por variedad en `CH`. |
| **C5** | **Yamada, K., et al. (2015).** *Delay of flowering by high temperature in chrysanthemum: heat-sensitive time-of-day and heat effects on CsFTL3 and CsAFT gene expression.* **Scientia Horticulturae.** DOI: [`10.1016/j.scienta.2015.09.006`](https://doi.org/10.1016/j.scienta.2015.09.006) | Mecanismo molecular de inhibición floral por calor en la ventana sensible de día corto (`>28–30 °C`). | Justifica penalización térmica en lugar de adelanto lineal durante olas de calor. |

---

## 2. Alstroemeria (*Alstroemeria hybrida*)

| # | Referencia (Autor, Año, Revista, DOI) | Hallazgo Cuantitativo / Ecuación | Aplicación en TerraPlan |
|---|---|---|---|
| **A1** | **Blom, T. J., & Piott, B. D. (1990).** *Constant Soil Temperature Influences Flowering of Alstroemerias.* **HortScience**, 25(2), 189–191. | Temperatura constante de suelo **`15–16 °C`** maximiza floración y evita brotes ciegos/dormancia (`>20–22 °C`). | Umbral de alerta térmica y pérdida de tallos productivos en `FD`. |
| **A2** | **Van Gorsel, R., Verlind, A., van de Wiel, A., & van Leeuwen, G. (1992).** *Postharvest Quality of Alstroemeria Cut Flowers Affected by Preharvest Soil and Air Temperature.* **HortScience**, 27(6), 617c–617. DOI: [`10.21273/HORTSCI.27.6.617c`](https://doi.org/10.21273/HORTSCI.27.6.617c) | Temperatura pre-cosecha de suelo y aire determina vida en florero y calidad exportable (`Fancy` / `Select`). | Relaciona clima con porcentaje exportable vs `%Nacional` (`FD`). |
| **A3** | **Kumar, A., Kashyap, B., Dhiman, S. R., et al. (2024).** *Impact of planting density and shoot thinning on alstroemeria flowering, soil attributes and cost economics.* **Heliyon**, 10(18), e38158. DOI: [`10.1016/j.heliyon.2024.e38158`](https://doi.org/10.1016/j.heliyon.2024.e38158) | Densidad de siembra + **entresaque (*shoot thinning / pulling*)** incrementan calibre, rendimiento exportable y rentabilidad. | Modela la labor de **activación/entresaque** en `MO` y su impacto en picos de oferta. |

---

## 3. Vainilla (*Vanilla planifolia*) y Aromáticas

| # | Referencia (Autor, Año, Revista, DOI/PMCID) | Hallazgo Cuantitativo / Ecuación | Aplicación en TerraPlan |
|---|---|---|---|
| **V1** | **Diez, M. C., Moreno, F., & Gantiva, E. (2017).** *Effects of relative illumination on CAM photosynthesis, morphology, and growth of Vanilla planifolia.* **Rev. Fac. Nac. Agron. Medellín (SciELO).** DOI: [`10.15446/rfna.v70n1.61736`](https://doi.org/10.15446/rfna.v70n1.61736) | Iluminación relativa **`17%–31%` RI** optimiza biomasa CAM; **`67%` RI** causa fotoinhibición severa ($F_v/F_m$). | Parámetro de diseño de polisombra y alerta de estrés lumínico. |
| **V2** | **Andrade-Andrade, G., et al. (2023).** *Relative humidity and photosynthetically active radiation influence the Vanilla planifolia fruit yield.* **Trop. Subtrop. Agroecosyst.** DOI: [`10.56369/tsaes.4177`](https://doi.org/10.56369/tsaes.4177) | HR y PAR durante floración/cuajado explican variación interanual de rendimiento en vainas. | Variables climáticas clave para sedes de Vainilla. |
| **V3** | **Houston, L., et al. (2024).** *Pollination biology and hand-pollination constraints in Vanilla planifolia.* **PeerJ / PMC.** PMCID: [`PMC11513362`](https://pmc.ncbi.nlm.nih.gov/articles/PMC11513362/) | 100% dependencia de polinización manual matutina en ventana floral estrecha. | Dimensionamiento de picos estacionales de **Mano de Obra (MO)** en Vainilla. |
| **H1** | **Cela, F., Bibbiani, C., et al. (2021–2023)** & **AGROSAVIA (Colombia).** *Greenhouse yield & multi-cut schedules in Ocimum basilicum, Mentha, Salvia rosmarinus, Thymus vulgaris.* | Ciclos multicorte (`15–20 d` albahaca, `3–4 sem` menta, `6–8 sem` romero/tomillo); rendimientos `6–20 t/ha/año`. | Parametrización base para sedes futuras de aromáticas bajo cubierta. |
