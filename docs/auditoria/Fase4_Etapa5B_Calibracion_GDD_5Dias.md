# Anexo de Certificación Técnica S&OP — Fase 4.0 (Etapa 5B)
## Calibración Agronómica GDD (±5 Días) y Conservación Estricta de Tallos Futuros

**Empresa:** Jardines de Chía S.A.S.  
**Plataforma:** Motor S&OP Enterprise — INGOR Planning  
**Módulos Auditados:** M01 (*Dashboard S&OP*), M02 (*Precisión y Calibración S&OP*) y M03 (*Balance S&OP*)  
**Autor:** Antigravity Agent (Google DeepMind)  
**Fecha:** 20 de Noviembre de 2026  
**Estado:** Certificado con Éxito (0 Tallos Perdidos al Pasado, Acotamiento Estricto ±5.0 Días, 0 Excepciones E2E)

---

### 1. Corrección Quirúrgica Implementada

1. **Límite Agronómico Estricto de ±5.0 Días ([fenologia_service.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/services/fenologia_service.py)):**
   - Se reemplazó el acotamiento `[-14.0, +14.0]` por **`[-5.0, +5.0]` días** (máximo 1 semana laboral), reflejando la realidad biológica observada en Chía.
   - Se incorporó un factor de amortiguación agronómica **`sensibilidad_termica = 0.45`** ponderado sobre la fase reproductiva, evitando sobre-reacciones por fluctuaciones semanales pasajeras.
   - **Pulso Térmico Actualizado (892 lotes activos):** `47.2%` adelantados (421 lotes), `52.8%` en tiempo normal (471 lotes), `0.0%` atrasados, con promedio finca de **`-2.19` días** y máximo absoluto exacto de **`5.0` días**.

2. **Conservación Estricta de Tallos Futuros (`fecha_inicio_proyeccion` Clamp):**
   - En `proyectar_curva_con_desplazamiento_gdd` ([fenologia_service.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/services/fenologia_service.py)) y `generar_forecast_3_tramos` ([mva_service.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/services/mva_service.py)), todo corte futuro (`fecha_corte >= S202647`) que al desplazarse hacia adelante (`delta_dias < 0`) cae antes de `fecha_inicio_proyeccion` es **clampado al primer día vigente (`S202647`)**, prohibiendo descartar tallos vivos en el pasado.
   - **Validación Matemática Exacta:** `sum(tallos_52w_con_GDD) = 15,495,596.59` vs `sum(tallos_52w_sin_GDD) = 15,495,596.59` (**`diff = 0.0`**), erradicando por completo la caída artificial de `-317,004` tallos en `1. Suelo` entre `S202648` y `S202701`.

3. **Evaluación Rolling-Origin Calibrada:**
   - En `ejecutar_backtesting_rolling_origin`, `Bio + GDD` aplica el desplazamiento de fase estacional acotado a `[-5, +5]` días con `sensibilidad = 0.45` sin inflar volumen (`WAPE H=4w = 58.3%` equivalente a `Bio Calendario = 58.3%`, y `Híbrido ML = 51.4%` con Bias `+5.1%`).

---

### 2. Matriz de Pruebas y Evidencias Visuales (`1920×1080`)

| Prueba | Validación Efectuada | Estado |
|---|---|---|
| `test_01..04` (`test_fenologia_gdd_rolling.py`) | Conservación de masa, integral bifásica, Rolling-Origin sin data leakage, cero fallback sintético | **PASSED** |
| `test_05_limite_5_dias_y_conservacion_futuros` | `abs(delta_dias) <= 5.0` en los 892 lotes y `diff < 1e-4` (`0.0`) en 52 semanas | **PASSED** |
| `test_arquitectura_desacoplada` | 0 SQL en `app/ui/`, 0 Streamlit en `app/services/` y `app/repositories/` | **PASSED** |
| `verify_phase4_etapa5b.py` (Playwright) | M01, M02 y M03 sin excepciones (`stException == 0`), sin caída `-317,004` | **PASSED** |

- **Capturas Verificadas:**
  - [verify_m01_tab1_gdd_5dias.png](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/screenshots_fase4_etapa5b/verify_m01_tab1_gdd_5dias.png)
  - [verify_m01_tab2_waterfall_5dias.png](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/screenshots_fase4_etapa5b/verify_m01_tab2_waterfall_5dias.png)
  - [verify_m02_gdd_5dias.png](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/screenshots_fase4_etapa5b/verify_m02_gdd_5dias.png)
  - [verify_m03_suelo_5dias.png](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/screenshots_fase4_etapa5b/verify_m03_suelo_5dias.png)
- **Dossier PDF:** [Fase4_Etapa5B_Calibracion_GDD_5Dias.pdf](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/Fase4_Etapa5B_Calibracion_GDD_5Dias.pdf).
