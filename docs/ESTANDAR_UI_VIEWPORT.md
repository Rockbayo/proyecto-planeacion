# Estándar UI de Viewport, Márgenes Inferiores y Scroll Interno

Este documento define las reglas obligatorias de diseño y aprovechamiento vertical en la suite **TerraPlan S&OP** para evitar tanto **scrolls externos parásitos** (doble barra vertical) como **espacios muertos inferiores** antes del footer.

## 1. Regla de Cero Scroll Parásito
- En pantallas de escritorio (`>= 1120px`), las vistas con tablas desplazables deben mantener su altura total dentro de `100dvh`, delegando el desplazamiento exclusivamente al contenedor interno de la tabla (`.apex-table-wrap`).
- `document.documentElement.scrollHeight <= window.innerHeight` (`docHasVScroll: false`) cuando la vista está en estado estándar.

## 2. Presupuestos de Altura por Tipo de Vista (`100dvh`)
La altura máxima del contenedor de tabla (`.apex-table-wrap`) debe calcularse según la cantidad de barras y KPIs superiores presentes en la vista:

| Tipo de vista | Elementos superiores | Altura máxima recomendada | Clase / Referencia |
| :--- | :--- | :--- | :--- |
| **Tabla directa bajo subpestañas** (sin fila de KPIs) | Header + Subheader + Subtabs + Card header + Footer | `calc(100dvh - 275px)` | `.mp-tbl-tall` (`Orden de Almacén`, `Catálogo ICA & Rotación`) |
| **Tabla debajo de fila de 4 KPIs** | Header + Subheader + Subtabs + KPIs + Card header + Footer | `calc(100dvh - 395px)` | `.mp-tbl-tanques` (`Programación & Tanques`, `Monitoreo Semanal`) |

## 3. Alineación de Contenedores Paralelos
- Los layouts divididos (`.mp-split`) deben usar `align-items: stretch` y `flex-direction: column` en sus tarjetas hijas (`.apex-card`) para mantener márgenes superiores e inferiores uniformes.
- Cualquier ajuste de altura debe validarse con:
  - `python scripts/check_ui_consistency.py` (`OK`)
  - `ng build --configuration production` (**0 errores, 0 advertencias**)
  - Verificación en navegador comprobando ausencia de doble scroll y de espacio muerto sobre el footer.
