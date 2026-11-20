# Auditoría Matemática y Certificación S&OP — Fase 4.0 (Etapa 5C)
## Coherencia entre Curvas Fenológicas, Aprovechamiento, Eliminación del Embudo S47 y Cero Doble Conteo GDD

**Empresa:** Jardines de Chía S.A.S.  
**Plataforma:** Motor S&OP Enterprise — INGOR Planning  
**Módulos Auditados:** M01 (*Dashboard S&OP*) y M03 (*Balance S&OP*)  
**Autor:** Antigravity Agent (Google DeepMind)  
**Fecha:** 20 de Noviembre de 2026  
**Estado:** Certificado con Éxito (Diff Potencial = 0.0, Diff GDD = 0.0, Cero Embudo S202647, 0 Excepciones E2E)

---

### 1. Solución Agronómica Implementada

1. **Cero Desconexión Plantas Sembradas × Aprovechamiento ([mva_service.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/services/mva_service.py)):**
   - Se auditó que `sum(c1 .. c15) == aprov` con precisión de punto flotante (`2.22e-16`). Todo lote en suelo calcula su potencial productivo estrictamente como `plantas_sembradas * aprovechamiento_variedad`, y para los 46 lotes que ya iniciaron cosecha, los tallos futuros equivalen exactamente al saldo pendiente (`potencial_ciclo - tallos_ya_cortados`).

2. **Eliminación del "Embudo de la Semana 47" y Cero Doble Conteo ([fenologia_service.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/services/fenologia_service.py)):**
   - **Lotes que ya iniciaron cosecha (`fecha_inicio_base <= S202647`):** Se mantiene intacta su secuencia de pases en curso (`delta efectivo = 0.0`), evitando empujar cortes activos hacia atrás.
   - **Lotes aún no iniciados (`fecha_inicio_base > S202647`):** Se acota el desplazamiento térmico dentro de `[-5.0, +5.0]` días impidiendo cruzar hacia atrás de `S202647` (`fecha_inicio_ajustada = max(fecha_corte_actual, fecha_inicio_base + delta_dias)`), desplazando los 15 cortes de forma uniforme sin amontonarlos en un solo día.
   - **Cero Doble Conteo Térmico:** Se integra únicamente la desviación térmica de la **fase reproductiva** y se amortigua por `(1 - alpha_calibracion)` (donde `Daisy` y `Novelty` ya tienen `alpha = 1.0`, evitando sobre-ajustar curvas calibradas al clima reciente).

---

### 2. Tabla de Auditoría Matemática Exacta (892 Lotes Activos en Suelo)

#### 2.1 Coherencia por Tipo de Flor
| Tipo de Flor | Plantas Sembradas | Potencial Ciclo (Plantas × Aprov.) | Tallos Ya Cortados (`< S47`) | Tallos Futuros (Sin GDD) | Tallos Futuros (Con GDD) | Diff Potencial | Diff GDD |
|---|---|---|---|---|---|---|---|
| **Cushion** | 1,051,329 | 873,136.7 | 23,943.9 | 849,192.9 | 849,192.9 | **0.0** | **0.0** |
| **Daisy** | 1,788,062 | 1,457,377.0 | 15,824.2 | 1,441,552.8 | 1,441,552.8 | **0.0** | **0.0** |
| **Novelty** | 1,194,527 | 1,020,919.6 | 22,389.8 | 998,529.8 | 998,529.8 | **0.0** | **0.0** |

#### 2.2 Top 5 Variedades por Volumen en Suelo
| Flor / Variedad | Plantas Sembradas | Potencial Ciclo | Ya Cortados | Futuros (Sin GDD) | Futuros (Con GDD) | Diff Potencial | Diff GDD |
|---|---|---|---|---|---|---|---|
| **Cushion — Skylie** | 521,733 | 457,460.2 | 7,466.2 | 449,994.0 | 449,994.0 | **0.0** | **0.0** |
| **Novelty — Botani** | 439,578 | 378,830.2 | 0.0 | 378,830.2 | 378,830.2 | **0.0** | **0.0** |
| **Daisy — Top Dollar** | 338,116 | 281,664.8 | 1,888.6 | 279,776.2 | 279,776.2 | **0.0** | **0.0** |
| **Daisy — Melrose Dark** | 323,841 | 273,426.1 | 0.0 | 273,426.1 | 273,426.1 | **0.0** | **0.0** |
| **Daisy — Rio** | 216,415 | 178,513.4 | 0.0 | 178,513.4 | 178,513.4 | **0.0** | **0.0** |

#### 2.3 Comparativa de Distribución Semanal en Suelo (`S202647` – `S202703`)
| Semana ISO | Sin GDD (Calendario) | Con GDD (Anterior — Embudo) | Con GDD (Corregido) | Variación Neta (Corregido vs Base) |
|---|---|---|---|---|
| `S202647` | 221,666 | 446,190 *(+224,524)* | **224,832** | **+3,166** |
| `S202648` | 336,724 | 317,633 *(-19,091)* | **335,408** | **-1,316** |
| `S202649` | 281,576 | 194,376 *(-87,200)* | **281,771** | **+195** |
| `S202650` | 230,707 | 207,423 *(-23,284)* | **229,005** | **-1,701** |
| `S202651` | 213,503 | 170,742 *(-42,761)* | **213,159** | **-344** |
| `S202652` | 181,130 | 166,795 *(-14,334)* | **181,130** | **0** |
| `S202653` | 166,841 | 155,983 *(-10,858)* | **166,841** | **0** |
| `S202701` | 201,296 | 202,296 *(+1,000)* | **201,296** | **0** |
| `S202702` | 286,645 | 279,653 *(-6,992)* | **286,645** | **0** |
| `S202703` | 367,166 | 381,469 *(+14,303)* | **367,166** | **0** |

---

### 3. Pruebas y Evidencias Visuales (`1920×1080`)

- `tests/test_fenologia_gdd_rolling.py` (6/6 tests PASSED, incluyendo `test_06_coherencia_aprovechamiento_y_cero_embudo_s47`).
- `tests/test_arquitectura_desacoplada.py` (0 SQL en UI, 0 Streamlit en Services/Repositories).
- `scripts/verify_phase4_etapa5c.py` (M01 y M03 renderizan limpios con `stException == 0`).
- **Capturas:**
  - [verify_m01_tab1_sin_embudo.png](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/screenshots_fase4_etapa5c/verify_m01_tab1_sin_embudo.png)
  - [verify_m03_sin_embudo.png](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/screenshots_fase4_etapa5c/verify_m03_sin_embudo.png)
- **Dossier PDF:** [Fase4_Etapa5C_Coherencia_Curvas_GDD.pdf](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/Fase4_Etapa5C_Coherencia_Curvas_GDD.pdf).
