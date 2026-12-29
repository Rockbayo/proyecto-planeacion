# Última Entrega — `[BAL-UX-01]` Rediseño Protagonista de `Balance 3 Tramos` (`balance-sop.component.ts`)

- **Rama:** `feat/terraplan-premium` (commit de implementación: `34126cc`)
- **Alcance:** Ticket `[BAL-UX-01]` de `docs/TICKETS_DESARROLLO.md` (sin push a remoto; pendiente de auditoría).

## Archivos modificados
1. `frontend-angular/src/app/features/balance-sop/balance-sop.component.ts`
   - **Selector de sub-vista (`balanceVista`):** pill `.apex-segmented` junto a `Filtros` con opciones **`Gráfica`** (default), **`Tabla 52 sem.`** y **`Mixta`**.
     - `Gráfica`: muestra la gráfica protagonista (`bal-protagonista`, `flex: 2 1 0; min-height: 290px;`, `height: 290`) arriba y `Brecha Semanal IBCS` (`min-height: 150px`) debajo.
     - `Tabla 52 sem.`: muestra `app-transposed-balance-table` ocupando el alto completo (`.bal-table-full`).
     - `Mixta`: muestra la gráfica principal arriba + la tabla transpuesta de 52 semanas abajo.
   - **Etiquetas de tramos en la parte inferior:** `T1 · Campo`, `T2 · Enraiz.` y `T3 · Pedido MVA` / `T2 · Pedidos / Plan` movidas de `insideTopLeft` a `insideBottomLeft` (`distance: 6`) dentro de `tramoAreas` para no tapar picos ni la línea de año `2027`.
   - **Banner de Capacidad Finita compacto (1 línea):** reemplazo del estilo inline por `.bal-cap-alert` (`white-space: nowrap; overflow: hidden; text-overflow: ellipsis`) con `[title]` completo.

## Verificación ejecutada
1. **Consistencia UI:**
   - Comando: `..\proyecto-planeacion\.venv\Scripts\python.exe scripts/check_ui_consistency.py`
   - Resultado: `UI Consistency Check OK (0 duplicados base ni estilos inline prohibidos).`
2. **Build Angular Producción:**
   - Comando: `npx ng build --configuration production`
   - Resultado: 0 errores y 0 advertencias (`Application bundle generation complete.`).

## Qué debe validar el Auditor
1. En `/balance-sop` (`Balance 3 Tramos`) a `1440×900`: confirmar que la vista por defecto (`Gráfica`) da protagonismo a `Proyección Biológica 3 Tramos vs Plan de Producción` (`>= 290px` de alto) con las etiquetas `T1 · Campo`, `T2 · Enraiz.` y `T3 · Pedido MVA` en la parte inferior (`insideBottomLeft`), `gapPx === 12px` y `docHasVScroll === false`.
2. Cambiar entre `Gráfica`, `Tabla 52 sem.` y `Mixta` y confirmar transición limpia sin desbordamientos ni scroll vertical del documento.
