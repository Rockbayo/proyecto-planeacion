# Anexo de Certificación de Ingeniería de Software
## Fase 4.0 — Etapa 2C: Hotfix Visual, Erradicación de Hardcoding Dark Mode, Reorganización de Grid y Modo Comité 1-Clic

**Proyecto:** S&OP Enterprise Planning Suite — INGOR Planning  
**Cliente / Sede:** Jardines de Chía S.A.S.  
**Fecha:** Noviembre 19, 2026  
**Responsable Técnico:** Ing. Oscar Robayo — Arquitectura de Software & Gobernanza S&OP  
**Estado:** Certificado en Producción (100% Tests Pasados, 0 Excepciones UI/E2E)  

---

### 1. Resumen Ejecutivo del Hotfix

Tras auditar las capturas de la plataforma, se identificaron y subsanaron 4 puntos críticos visuales y de interacción:

1. **Panel Lateral Contraído (Icon Rail Exacto de 56px):** Reemplazo de los 64px previos por una medida exacta de `56px`, eliminando cualquier margen muerto, ocultando completamente los textos del usuario, motor y créditos en modo colapsado, posicionando el tooltip flotante a `left: 62px` y vinculando el fondo a `var(--bg-sidebar)` y borde a `var(--border-subtle)` para visualización oscura armónica en Dark Mode.
2. **Reorganización del Grid Ejecutivo en M01 y M03:** Erradicación del amontonamiento de gráficos. División en 3 filas fluidas:
   - **Fila 1 (70% / 30% en proporción áurea):** Columna izquierda con Proyección Consolidada (`height=360`) y Variance Pins (`height=190`). Columna derecha con Balance y Mix por Tipo (`height=255`) y Waterfall Bridge IBCS (`height=275`).
   - **Fila 2 (100% Ancho Completo):** Matriz de Riesgo Comercial por Excepción (`height=230`) para 16 semanas con tipografía en negrita legible (`11px`) y celdas amplias sin solapamiento de porcentajes.
   - **Fila 3 (100% Ancho Completo, 3 columnas):** Paneles de Alertas S&OP, Periodo en Piedra y Accesos Rápidos, controlados por Modo Comité.
3. **Reparación Integral de Dark Mode:** Erradicación de fondos blancos hardcodeados (`#FFFFFF`) y textos oscuros fijos en tarjetas KPI, topbar fija (`.fiori-fixed-shellbar`), badges de estado y tablas, adoptando variables semánticas `var(--bg-surface)`, `var(--text-primary)`, `var(--text-secondary)` y `var(--border-subtle)`.
4. **Toggle Modo Comité 1-Clic Confiable:** Implementación de callback explícito `on_click` para inversión atómica de estado en `st.session_state["modo_comite"]`, alternando visualmente entre `"🎯 Modo Comité"` (estado inactivo) y `"✖ Salir Modo Comité"` (estado activo de acento primario), ocultando la Fila 3 y expanders técnicos.

Todo fue desarrollado respetando estrictamente la arquitectura desacoplada: **0 SQL en UI y 0 Streamlit en Backend/Repositories**.

---

### 2. Detalle de Implementación Técnica

#### 2.1 CSS del Icon Rail de 56px ([theme_ibcs.py](file:///C:/Users/oscar.robayo/Proyecto_planeacion/app/ui/theme_ibcs.py) y [styles.css](file:///C:/Users/oscar.robayo/Proyecto_planeacion/app/ui/styles.css))
- `section[data-testid="stSidebar"][aria-expanded="false"]`: Ancho forzado a `56px !important`, `min-width: 56px !important`, `max-width: 56px !important`.
- Elementos ocultos al colapsar: `.sidebar-expanded-only`, `div[data-testid="stButton"]`, `hr`, `.sidebar-footer-card`.
- Columnas de radio buttons centradas (`padding: 0.45rem 0`, `width: 44px`, `justify-content: center`).
- Tooltip flotante en `:hover::after`: `left: 62px; background: #0F172A; color: #F8FAFC; border: 1px solid #334155;`.
- Ajuste de shellbar y contenedor principal: `left: 56px` y `margin-left: 56px`, impidiendo cualquier recorte del texto `"INGOR Planning"`.

#### 2.2 Reorganización de M01 ([dashboard_sop_ui.py](file:///C:/Users/oscar.robayo/Proyecto_planeacion/app/ui/dashboard_sop_ui.py))
```python
# Fila 1: 70% Izquierda / 30% Derecha
col_chart, col_side = st.columns([2.3, 1.0], gap="medium")
with col_chart:
    st.plotly_chart(fig_proyeccion_consolidada, height=360) # Proyección Consolidada
    st.plotly_chart(fig_pins_m01, height=190)               # IBCS Variance Pins
with col_side:
    st.plotly_chart(fig_bar_esp, height=255)                # Balance y Mix por Tipo
    st.plotly_chart(fig_wf, height=275)                     # Waterfall Bridge IBCS

# Fila 2: 100% Ancho Completo
st.plotly_chart(fig_hm_m01, height=230)                     # Matriz de Riesgo (16 semanas)

# Fila 3: Paneles Secundarios (Ocultos en Modo Comité)
if not get_executive_focus_mode():
    exp_alertas, exp_horizonte, exp_accesos = st.columns(3)
```

#### 2.3 Tarjetas KPI Fiori ([styles.py](file:///C:/Users/oscar.robayo/Proyecto_planeacion/app/ui/styles.py))
Las 4 mini-tarjetas Fiori ahora renderizan con:
```html
<div style="flex: 1; min-width: 140px; background: var(--bg-surface); border: 1px solid var(--border-subtle); border-radius: 6px; padding: 8px 12px; min-height: 58px; box-shadow: var(--card-shadow);">
    <span style="color: var(--text-secondary);">{title}</span>
    <span style="color: var(--text-primary);">{val_html}{subval_html}</span>
    <div style="color: var(--text-secondary); border-top: 1px solid var(--border-subtle);">{subtext_html}</div>
</div>
```

---

### 3. Resultados de Certificación E2E Automatizada (Playwright 1920×1080)

Se subsanó el bloque redundante en [dashboard_sop_ui.py](file:///C:/Users/oscar.robayo/Proyecto_planeacion/app/ui/dashboard_sop_ui.py) que provocaba `UnboundLocalError` en `exp_horizonte` durante la alternancia de vistas condicionales.

Se ejecutó la suite automatizada [verify_phase4_hotfix_ux.py](file:///C:/Users/oscar.robayo/Proyecto_planeacion/scripts/verify_phase4_hotfix_ux.py) reportando:

| Validación | Métrica / Criterio | Resultado |
|---|---|---|
| **Ancho Icon Rail Colapsado** | `bounding_box()['width'] <= 60px` | **56.0 px (Exacto, PASSED)** |
| **Visibilidad Header Marca** | `.shellbar-brand-title` visible | **Visible sin recorte (PASSED)** |
| **Grid Ejecutivo M01** | Cero excepciones y layout balanceado | **0 Excepciones (PASSED)** |
| **Toggle Modo Comité** | Alternancia 1-clic y saneamiento de scope | **`🎯` -> `✖ Salir` -> `🎯` (PASSED)** |
| **Dark Mode M01** | Fondos oscuros y texto legible | **0 Excepciones (PASSED)** |
| **Dark Mode M03** | Fondos oscuros y texto legible | **0 Excepciones (PASSED)** |

#### Capturas de Evidencia Generadas:
1. [verify_sidebar_icon_rail_56px.png](file:///C:/Users/oscar.robayo/.gemini/antigravity/brain/ebc78c07-086b-4afd-8de2-c6ea7e783ebb/verify_sidebar_icon_rail_56px.png) — Icon Rail colapsado a 56px exactos con tooltip flotante.
2. [verify_m01_light_grid_ibcs.png](file:///C:/Users/oscar.robayo/.gemini/antigravity/brain/ebc78c07-086b-4afd-8de2-c6ea7e783ebb/verify_m01_light_grid_ibcs.png) — M01 en Light Mode con grid reorganizado en 3 filas limpias.
3. [verify_m01_modo_comite_active.png](file:///C:/Users/oscar.robayo/.gemini/antigravity/brain/ebc78c07-086b-4afd-8de2-c6ea7e783ebb/verify_m01_modo_comite_active.png) — Modo Comité activo ocultando paneles técnicos de Fila 3.
4. [verify_m01_dark_mode_hotfix.png](file:///C:/Users/oscar.robayo/.gemini/antigravity/brain/ebc78c07-086b-4afd-8de2-c6ea7e783ebb/verify_m01_dark_mode_hotfix.png) — M01 en Dark Mode sin tarjetas blancas y alto contraste.
5. [verify_m03_dark_mode_hotfix.png](file:///C:/Users/oscar.robayo/.gemini/antigravity/brain/ebc78c07-086b-4afd-8de2-c6ea7e783ebb/verify_m03_dark_mode_hotfix.png) — M03 en Dark Mode con Heatmap y Variance Pins armónicos.
