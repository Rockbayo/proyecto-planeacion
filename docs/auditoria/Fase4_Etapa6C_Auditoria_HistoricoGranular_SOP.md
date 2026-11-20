# Auditoría Diagnóstica S&OP — Fase 4.0 (Etapa 6C)
## Conciliación del Historial Granular por Cama (`2025-04` a `2026-11`), Calibración Cohorte M02 e Impacto S&OP

**Empresa:** Jardines de Chía S.A.S.  
**Plataforma:** Motor S&OP Enterprise — INGOR Planning  
**Alcance:** Auditoría de solo lectura sobre `data/planeacion.db`, M01 (*Dashboard S&OP*), M02 (*Precisión y Calibración*) y M03 (*Balance S&OP*)  
**Autor:** Antigravity Agent (Google DeepMind)  
**Fecha:** 20 de Noviembre de 2026  
**Estado:** Conciliado 100% (`diferencia == 0` en 20 meses, `48,467` registros granulares, `0` alertas en `maestro_camas_fisicas`)

---

### 1. Resumen de Ingesta Histórica por Cama (`recepcion_diaria_cama` vs. `recepcion_diaria_poscosecha`)

- **Rango temporal cubierto:** `2025-04-01` a `2026-11-20` (20 meses operativos).
- **Registros granulares (`A`/`B`):** **48,467** registros | **28,487,694** tallos | **1,152** camas físicas distintas.
- **Cruce contra `maestro_camas_fisicas`:** **100.0%** (`48,467 / 48,467` con `cama_valida_maestro == 1`, **0 alertas**).
- **Consolidado recalculado (`recepcion_diaria_poscosecha`):** **18,438** registros | **28,487,694** tallos (**diferencia total = 0**).

| Mes | Reg. Granulares (`A`/`B`) | Tallos `recepcion_diaria_cama` | Tallos `recepcion_diaria_poscosecha` | Diferencia |
|---|---:|---:|---:|---:|
| `2025-04` | 4,090 | 2,411,124 | 2,411,124 | **0** |
| `2025-05` | 2,278 | 1,074,068 | 1,074,068 | **0** |
| `2025-06` | 1,872 | 916,243 | 916,243 | **0** |
| `2025-07` | 2,035 | 1,257,775 | 1,257,775 | **0** |
| `2025-08` | 2,449 | 1,407,718 | 1,407,718 | **0** |
| `2025-09` | 2,776 | 1,417,662 | 1,417,662 | **0** |
| `2025-10` | 2,942 | 1,675,384 | 1,675,384 | **0** |
| `2025-11` | 2,773 | 1,604,750 | 1,604,750 | **0** |
| `2025-12` | 2,081 | 1,335,718 | 1,335,718 | **0** |
| `2026-01` | 2,986 | 1,741,075 | 1,741,075 | **0** |
| `2026-02` | 2,238 | 1,404,155 | 1,404,155 | **0** |
| `2026-03` | 2,233 | 1,399,350 | 1,399,350 | **0** |
| `2026-04` | 3,813 | 2,203,599 | 2,203,599 | **0** |
| `2026-05` | 1,876 | 1,179,475 | 1,179,475 | **0** |
| `2026-06` | 1,766 | 1,073,011 | 1,073,011 | **0** |
| `2026-07` | 2,343 | 1,375,865 | 1,375,865 | **0** |
| `2026-08` | 1,823 | 1,238,281 | 1,238,281 | **0** |
| `2026-09` | 2,285 | 1,330,328 | 1,330,328 | **0** |
| `2026-10` | 2,717 | 1,729,728 | 1,729,728 | **0** |
| `2026-11` | 1,091 | 712,385 | 712,385 | **0** |
| **Total** | **48,467** | **28,487,694** | **28,487,694** | **0** |

---

### 2. Resultados de Recalibración Cohorte en M02

- **Cruce cohorte (`calibrar_cohorte_camas_granulares`):**
  - **230 camas activas abiertas** cruzadas (`0` ciclos cerrados reconstruidos en `siembras` porque la tabla `siembras` solo contiene los `892` lotes `EN_PRODUCCION` vigentes, sin historial de lotes `TERMINADO` de `2025-04` a `2026-08`).
  - **219 camas con avance `< 40%`:** `factor_ajuste == 1.000` (`0.0%` cambio, candado cumplido al 100%).
  - **11 camas con avance `>= 40%`:** ajuste suavizado estrictamente acotado a **`[0.90, 1.10]` (`±10%`)**.

| Segmento | Ciclos Hist. (`N`) / Ventana | `alpha` | Aprov. Catálogo (`aprov_pp`) | Aprov. Histórico (`historico_curvas`) | WAPE (%) | Bias (%) |
|---|---|---:|---:|---:|---:|---:|
| **Cushion** | 353 ciclos (`num_ciclos=2`) | 0.90 | 98.05% | 81.71% | **16.64%** | **+0.34%** |
| **Daisy** | 398 ciclos (`num_ciclos=9`) | 1.00 | 98.28% | 81.64% | **15.99%** | **+0.08%** |
| **Novelty** | 294 ciclos (`num_ciclos=6`) | 1.00 | 98.85% | 84.43% | **23.19%** | **+4.38%** |
| **General Finca** | 1,045 ciclos (`num_ciclos=9`) | 1.00 | — | — | **18.61%** | **+1.60%** |

#### Top 10 Variedades en Suelo Actual (Duración dentro del tope de 91 días)

| Flor | Variedad | Plantas en Suelo | Aprov. Catálogo | Día Inicio | Ciclo (días) | Ciclos Hist. (`N`) | Aprov. Hist. |
|---|---|---:|---:|---:|---:|---:|---:|
| Cushion | Skylie | 521,733 | 87.95% | 68 | 79 | 34 | 90.16% |
| Novelty | Botani | 439,578 | 84.22% | 67 | 80 | 37 | 87.44% |
| Daisy | Top Dollar | 338,116 | 83.14% | 71 | 84 | 29 | 83.35% |
| Daisy | Melrose Dark | 323,841 | 84.00% | 73 | 86 | 7 | 84.38% |
| Daisy | Rio | 216,415 | 80.73% | 70 | 82 | 31 | 83.01% |
| Daisy | Amor Fancy | 205,050 | 79.46% | 73 | 86 | 14 | 80.29% |
| Daisy | Alma | 197,722 | 80.09% | 71 | 84 | 35 | 82.05% |
| Novelty | Delirock | 184,576 | 89.77% | 73 | 84 | 23 | 89.07% |
| Novelty | Nivea | 182,317 | 84.54% | 64 | 75 | 22 | 84.80% |
| Novelty | Roselle | 143,155 | 88.03% | 78 | 91 | 21 | 87.76% |

---

### 3. Impacto Real en la Proyección S&OP (M01 y M03 — Antes vs. Ahora)

| Concepto S&OP | Antes (Etapa 5D) | Ahora (Post-Etapa 6A/6B) | Variación / Estado |
|---|---:|---:|---|
| **Ocupación Física en Suelo** | 892 lotes (`76.4%`) | **850.0 camas (`72.8%`)** | `-42.0` camas (`42` compartidas = `1.0`) |
| **Tramo 1 — Suelo (10w)** | 2,487,252 | **2,487,637** | +385 tallos |
| **Tramo 2 — Enraizamiento (4w)** | 1,794,897 | **1,795,291** | +394 tallos |
| **Tramo 3 — Pedido MVA (38w)** | 11,834,297 | **11,870,319** | +36,022 tallos |
| **Oferta Total 52 Semanas** | 16,116,446 | **16,153,248** | +36,802 tallos |
| **Plan Maestro Unificado (52w)** | 15,828,556 *(sin unificar)* | **15,529,445** *(M01 = M03)* | `diff = 0.0` \| Cobertura: **104.02%** |
| **Brecha Finita Total / Temporada** | 194.6 camas / `0.0` temp. | **186.4 camas (`804,035` t.) / `0.0` temp.** | `-8.2` camas \| **`0.0` pérdida temporada** |
| **San Valentín (`S202703`–`S202705`)** | 1,603,845 | **1,604,162** vs `1,388,652` | **115.5%** (`+215,510` tallos) |
| **Madres (`S202715`–`S202717`)** | 1,586,048 | **1,586,482** vs `1,596,235` | **99.4%** (`-9,753` tallos): Cushion `103.5%`, Novelty `106.0%`, Daisy `92.7%` (`-50,834`) |

### 4. Alertas y Hallazgos Diagnósticos Relevantes
1. **Ausencia de siembras históricas cerradas (`TERMINADO`) en `siembras`:** Los `48,467` registros por cama de `2025-04` a `2026-11` están 100% conciliados, pero `calibrar_cohorte_camas_granulares` reporta `0` ciclos cerrados porque `siembras` solo contiene los `892` lotes `EN_PRODUCCION`.
2. **Saturación fuera de temporada (`186.4` camas):** Ocurre en 7 semanas no protegidas (`S202702`: `8.1`, `S202703`: `44.4`, `S202704`: `2.0`, `S202801`: `38.1`, `S202802`: `77.5`, `S202803`: `15.2`, `S202804`: `1.0` camas), manteniendo **`0.0` camas faltantes en temporada**.
3. **Déficit residual de Daisy en Madres (`-50,834` tallos / `92.7%`):** Mientras `Cushion` (`103.5%`) y `Novelty` (`106.0%`) superan el plan en `S202715`–`S202717`, `Daisy` presenta `-50,834` tallos respecto a su meta.

- **Dossier PDF:** [Fase4_Etapa6C_Auditoria_HistoricoGranular_SOP.pdf](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/Fase4_Etapa6C_Auditoria_HistoricoGranular_SOP.pdf)
