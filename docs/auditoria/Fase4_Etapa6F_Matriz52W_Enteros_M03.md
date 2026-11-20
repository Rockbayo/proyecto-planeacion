# Certificación S&OP — Fase 4.0 (Etapa 6F)
## Matriz de Riesgo Comercial a 52 Semanas Completas y Etiquetas Enteras en M03

**Empresa:** Jardines de Chía S.A.S.  
**Plataforma:** Motor S&OP Enterprise — INGOR Planning  
**Módulos Auditados:** M03 (*Balance de Oferta y Demanda S&OP*)  
**Autor:** Antigravity Agent (Google DeepMind)  
**Fecha:** 20 de Noviembre de 2026  
**Estado:** Certificado con Éxito (`156/156` celdas `S202647..S202745` en enteros, `4/4` Arquitectura PASSED, `stException == 0`)

---

### 1. Cambios Implementados (`0 SQL en app/ui/`, `0 Streamlit en app/services/`)
- **Horizonte completo en `Matriz de Riesgo Comercial` ([dashboard_service.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/services/dashboard_service.py), [balance_sop_ui.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/ui/balance_sop_ui.py)):**
  - Agregado parámetro opcional `max_semanas: Optional[int] = 24` a `obtener_matriz_cobertura_y_brecha_ssot()`, manteniendo `24` semanas por defecto para M01 y pasando `max_semanas=None` desde M03 para renderizar el **100% de las semanas activas** (`52` columnas `S202647..S202745` en `PER52`, `14` en `PER13` y `N` en `Personalizado`), eliminando las celdas en blanco de `S202718..S202745`.
- **Etiquetas en Enteros (`0` decimales) y Tipografía Legible ([theme_ibcs.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/ui/theme_ibcs.py)):**
  - Celdas formateadas como entero redondeado (`f"{round(float(val)):.0f}%"`, ej. `152%`, `119%`, `72%`, `107%`), manteniendo el detalle con `1` decimal (`%{customdata:.1f}%`) en el `hovertemplate`.
  - Tamaño de fuente responsivo: **`9px`** en `PER52` (`> 24` semanas) y **`11px`** en `PER13`.

---

### 2. Verificación E2E (`1920×1080`) y Arquitectura
- **Playwright `M03 PER52` ([verify_phase4_alineacion_m03.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/scripts/verify_phase4_alineacion_m03.py)):**
  - **`156` celdas** renderizadas (`3` tipos de flor × `52` semanas `S202647..S202745`) con formato entero sin decimales, **`stException == 0`**.
- [test_arquitectura_desacoplada.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/tests/test_arquitectura_desacoplada.py): **4 / 4 PASSED**.
- **Captura E2E (`1920×1080`):** [verify_m03_per52_matriz_enteros.png](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/screenshots_fase4_etapa6d/verify_m03_per52_matriz_enteros.png)
- **Dossier PDF:** [Fase4_Etapa6F_Matriz52W_Enteros_M03.pdf](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/Fase4_Etapa6F_Matriz52W_Enteros_M03.pdf)
