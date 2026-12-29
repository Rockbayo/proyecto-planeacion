# Estándar UI de Viewport, Márgenes Inferiores y Scroll Interno (Arquitectura Flex Viewport-Locked)

Este documento define las reglas obligatorias de diseño y aprovechamiento vertical en la suite **TerraPlan S&OP** para garantizar un **margen inferior idéntico al píxel (`12px`)** entre los contenedores principales y el footer, evitando scrolls externos parásitos y fórmulas manuales de altura.

## 1. Regla Sagrada de Margen Inferior Uniforme
- En escritorio (`>= 1120px`), el shell principal (`.tp-shell` en `apex-shell.component.ts`) bloquea el viewport a `height: 100dvh; display: flex; flex-direction: column; overflow: hidden;`.
- El contenedor central `.apex-canvas` define el margen uniforme (`padding: 12px 16px; flex: 1 1 0%; min-height: 0; display: flex; flex-direction: column; overflow: hidden;`) y propaga automáticamente `display: flex; flex-direction: column; flex: 1 1 0%; min-height: 0;` a cada componente de ruta (`.apex-canvas > *:not(router-outlet)`).
- Como resultado, la distancia entre el borde inferior de cualquier tarjeta principal (`.apex-card` / `.mp-split`) y la barra inferior (`footer`) es **siempre `12px`** en toda la plataforma.

## 2. Regla de Propagación Flex (Cero `calc(100dvh - Xpx)`)
- **Prohibido** usar fórmulas mágicas `calc(100dvh - 275px)`, `calc(100dvh - 395px)`, etc. para calcular alturas de tablas o grillas.
- Toda jerarquía con tabla o grilla desplazable debe propagar `flex: 1 1 0%; min-height: 0; display: flex; flex-direction: column;` hasta el contenedor desplazable (`.apex-table-wrap`, `.cal-grid`), el cual utiliza `flex: 1 1 0%; min-height: 0; overflow: auto;`.
- Las barras superiores (`.subtabs-wrap`, `.apex-kpi-grid`, `.sec-head`, `.act-end`) mantienen `flex-shrink: 0;`.
- Los layouts divididos (`.mp-split`, `.mo-split`, `.pp-split`) usan `align-items: stretch; flex: 1 1 0%; min-height: 0;`.

## 3. Responsividad (`< 1120px`)
- Por debajo de `1120px`, `.tp-shell` pasa a `height: auto; min-height: 100dvh; overflow: visible;` y `.apex-canvas` a `overflow: visible; flex: 1 1 auto;` para permitir el scroll natural del documento sin cortar contenido.

## 4. Validación Obligatoria
- `..\proyecto-planeacion\.venv\Scripts\python.exe scripts/check_ui_consistency.py` → **OK**
- `npx ng build --configuration production` → **0 errores y 0 advertencias** (presupuesto SCSS `≤ 5.00 kB`).
