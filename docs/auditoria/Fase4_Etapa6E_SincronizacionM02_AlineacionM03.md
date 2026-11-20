# Certificación S&OP — Fase 4.0 (Etapa 6E)
## Sincronización WAPE Recalibrado en M02 y Alineación Vertical Píxel a Píxel en M03 / M01

**Empresa:** Jardines de Chía S.A.S.  
**Plataforma:** Motor S&OP Enterprise — INGOR Planning  
**Módulos Auditados:** M01 (*Dashboard S&OP*), M02 (*Precisión y Calibración S&OP*) y M03 (*Balance S&OP*)  
**Autor:** Antigravity Agent (Google DeepMind)  
**Fecha:** 20 de Noviembre de 2026  
**Estado:** Certificado con Éxito (`24/24` Tests PASSED, `0.0px` Delta en Gráficas, `1.0px` Delta en Tabla M03, `stException == 0`)

---

### 1. Sincronización de WAPE Recalibrado en M02 ([calibracion_service.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/services/calibracion_service.py) y [accuracy_ui.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/ui/accuracy_ui.py))
- Se persistieron en SQLite los parámetros recalibrados y se actualizó `cargar_parametros_calibrados()` invalidando caché para que las 4 tarjetas, la tabla `Parámetros Fenológicos y Pesos Vigentes (SQLite)` y la gráfica `WAPE Vigente vs Meta S&OP` muestren exactamente los valores vigentes (**todos en verde `< 18.0%`**):
  - **Cushion:** **`12.6%`** (`12.59%`, `alpha = 1.00`, `N = 14`, `Bias = +7.59%`)
  - **Daisy:** **`12.5%`** (`12.46%`, `alpha = 0.95`, `N = 4`, `Bias = -4.45%`)
  - **Novelty:** **`17.4%`** (`17.42%`, `alpha = 1.00`, `N = 6`, `Bias = -5.79%`)
  - **Global:** **`14.2%`** (`14.16%`, `alpha = 1.00`, `N = 14`, `Bias = -0.88%`)
- En la gráfica `WAPE Vigente vs Meta S&OP` se configuró `textposition="outside"`, `cliponaxis=False`, `height=155` y rango Y `[0, 28]`, evitando que la línea `Meta 18.0%` pise las etiquetas numéricas.

---

### 2. Alineación Vertical Píxel a Píxel en M03 y M01 ([balance_sop_ui.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/ui/balance_sop_ui.py), [theme_ibcs.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/ui/theme_ibcs.py), [dashboard_sop_ui.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/ui/dashboard_sop_ui.py))
- **M03 (`PER13` 14 semanas `S202647..S202707` y `PER52` 52 semanas):**
  - `Matriz de Riesgo Comercial` sincronizada con el vector completo `semanas_futuras` y leyenda `% Cobertura` horizontal superior (`showscale=False`).
  - Aplicado `aplicar_estilo_ibcs` antes de fijar márgenes idénticos (`l=92, r=78`), `yaxis(automargin=False)` y `xaxis(categoryorder='array', categoryarray=semanas_display, range=[-0.5, n-0.5])` en las 3 gráficas apiladas.
  - `Matriz de Balance Semanal Transpuesta` con `CONCEPTO = 92px`, `TOTAL = 78px` y `table-layout: fixed` en PER13.

| Verificación `bounding_box` (`1920×1080`) | Coordenada X (izq.) | Ancho (`width`) | Delta vs. Referencia |
|---|---:|---:|---|
| **M01 — `Plot 0` y `Plot 1`** | `379.1 px` | `974.0 px` | **`0.0 px`** |
| **M03 PER13 — `Plot 1`, `Plot 2` y `Plot 3`** | `180.6 px` | `1,629.0 px` | **`0.0 px`** |
| **M03 PER13 — Tabla Transpuesta (`14` cols)** | `181.6 px` | `1,626.8 px` | **`1.0 px` (X) / `2.2 px` (W)** |
| **M03 PER52 — Tabla Transpuesta (`52` cols)** | — | — | `52` columnas, **`stException == 0`** |

---

### 3. Pruebas (`24/24 PASSED`) y Evidencias Visuales
- **24 / 24 Tests PASSED** (`test_arquitectura_desacoplada.py`, `test_mapa_camas_ocupacion_fisica.py`, `test_capacidad_finita_mva.py`, `test_fenologia_gdd_rolling.py`, `test_ingesta_recepcion_granular.py`).
- **Capturas E2E (`1920×1080`, `stException == 0`):**
  - [verify_m02_wape_sincronizado.png](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/screenshots_fase4_etapa6d/verify_m02_wape_sincronizado.png)
  - [verify_m03_alineacion_vertical.png](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/screenshots_fase4_etapa6d/verify_m03_alineacion_vertical.png)
- **Dossier PDF:** [Fase4_Etapa6E_SincronizacionM02_AlineacionM03.pdf](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/Fase4_Etapa6E_SincronizacionM02_AlineacionM03.pdf)
