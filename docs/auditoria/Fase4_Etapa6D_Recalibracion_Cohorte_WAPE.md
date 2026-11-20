# Certificación S&OP — Fase 4.0 (Etapa 6D)
## Recalibración Cohorte M02 (7,917 Ciclos Cerrados) y Etiqueta WAPE Granular en M01

**Empresa:** Jardines de Chía S.A.S.  
**Plataforma:** Motor S&OP Enterprise — INGOR Planning  
**Módulos Auditados:** M01 (*Dashboard S&OP*), M02 (*Precisión y Calibración S&OP*) y M03 (*Balance S&OP*)  
**Autor:** Antigravity Agent (Google DeepMind)  
**Fecha:** 20 de Noviembre de 2026  
**Estado:** Certificado con Éxito (`WAPE Global: 18.61% -> 14.31%`, `24/24` Tests PASSED, `stException == 0`)

---

### 1. Etiqueta Clarificada de WAPE Granular en M01 ([dashboard_sop_ui.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/ui/dashboard_sop_ui.py))
- Se actualizó la cinta ejecutiva de signos vitales de **M01** a **`ML WAPE Variedad (4 sem): 50.5% (+10.4 pts)`** con tooltip explicativo diferenciando el error desagregado por variedad y semana a horizonte de 4 semanas (`60.9% -> 50.5%`) frente al WAPE agregado por tipo de flor y total finca en **M02** (`14.31%`).

---

### 2. Recalibración Persistida en M02 con Ciclos Cerrados Reconstruidos ([calibracion_service.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/services/calibracion_service.py))
- Se ejecutó y persistió en SQLite (modo WAL) la recalibración segmentada por tipo de flor integrando **`7,917` ciclos cerrados** y **`247` ciclos activos** reconstruidos desde los `48,467` registros de `recepcion_diaria_cama` (`2025-04` a `2026-11`), cumpliendo los candados anti sobre-ajuste (`219` camas `< 40%` en `0.0%` ajuste; `11` camas `>= 40%` acotadas a `±10%`) y tope físico de rotación de `91` días (`13` semanas).

| Segmento / Métrica | Antes (`alpha` / `ciclos` / WAPE / Bias) | Ahora (`alpha` / `ciclos` / WAPE / Bias) | Variación WAPE |
|---|---|---|---|
| **Cushion** | `0.90` / `2` / `16.64%` / `+0.34%` | **`1.00` / `14` / `12.59%` / `+7.59%`** | **-4.05 pts** |
| **Daisy** | `1.00` / `9` / `15.99%` / `+0.08%` | **`0.95` / `4` / `12.46%` / `-4.45%`** | **-3.53 pts** |
| **Novelty** | `1.00` / `6` / `23.19%` / `+4.38%` | **`1.00` / `6` / `17.42%` / `-5.79%`** | **-5.77 pts** |
| **General Finca** | `1.00` / `9` / `18.61%` / `+1.60%` | **`1.00` / `14` / `14.31%` / `-0.70%`** | **-4.30 pts** |

#### Impacto Neto en Proyección S&OP (M01 y M03)
| Indicador S&OP | Antes | Ahora (Post-Recalibración) | Diferencia |
|---|---:|---:|---:|
| **Oferta Total 52 Semanas** | `16,153,248` | **`16,175,523`** | `+22,275` tallos |
| **Plan Maestro Unificado (52w)** | `15,529,445` | **`15,529,445`** | `0` (`104.16%` cobertura) |
| **San Valentín (`S202703`–`S202705`)** | `1,604,162` | **`1,585,078`** vs `1,388,652` | **`114.15%`** (`+196,426` tallos) |
| **Madres (`S202715`–`S202717`)** | `1,586,482` | **`1,583,944`** vs `1,596,235` | **`99.23%`** (`-12,291` tallos) |

---

### 3. Pruebas y Evidencias Visuales (`1920×1080`)
- **24 / 24 Tests PASSED** (`test_arquitectura_desacoplada.py`, `test_mapa_camas_ocupacion_fisica.py`, `test_capacidad_finita_mva.py`, `test_fenologia_gdd_rolling.py`, `test_ingesta_recepcion_granular.py`).
- **Capturas E2E (`stException == 0`):**
  - [verify_m01_wape_variedad_etapa6d.png](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/screenshots_fase4_etapa6d/verify_m01_wape_variedad_etapa6d.png)
  - [verify_m02_recalibrado_etapa6d.png](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/screenshots_fase4_etapa6d/verify_m02_recalibrado_etapa6d.png)
  - [verify_m03_balance_etapa6d.png](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/screenshots_fase4_etapa6d/verify_m03_balance_etapa6d.png)
- **Dossier PDF:** [Fase4_Etapa6D_Recalibracion_Cohorte_WAPE.pdf](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/Fase4_Etapa6D_Recalibracion_Cohorte_WAPE.pdf)
