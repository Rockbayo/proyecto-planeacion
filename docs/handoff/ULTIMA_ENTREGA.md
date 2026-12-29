# Última Entrega — `[BAL-UX-01]` Vista Mixta Única en `Balance 3 Tramos` + Registro `DataZoomComponent`

- **Rama:** `feat/terraplan-premium` (commits de implementación: `34126cc`, `56312d9`)
- **Alcance:** Ticket `[BAL-UX-01]` actualizado de `docs/TICKETS_DESARROLLO.md` (sin push a remoto; pendiente de auditoría).

## Archivos modificados
1. `frontend-angular/src/app/features/balance-sop/balance-sop.component.ts`
   - Eliminada la gráfica redundante `Brecha Semanal IBCS` (`ibcsBrechaChart`, `NgxEchartsDirective`, estilos `.ibcs-strip-card` / `.ibcs-chart`) y eliminado el selector `Gráfica | Tabla 52 sem. | Mixta`.
   - Dejada únicamente la **vista Mixta**: Gráfica Protagonista (`Proyección Biológica 3 Tramos vs Plan de Producción`, `flex: 1 1 0; min-height: 290px;`, `[height]="290"`) arriba + `app-transposed-balance-table` de 52 semanas abajo.
   - Mantenidas las etiquetas `T1 · Campo`, `T2 · Enraiz.` y `T3 · Pedido MVA` (`T2 · Pedidos / Plan` en perennes) en `insideBottomLeft` dentro de la gráfica y el banner de capacidad finita compacto en 1 línea (`.bal-cap-alert`).
2. `frontend-angular/src/app/echarts.config.ts`
   - Importado y registrado `DataZoomComponent` desde `'echarts/components'` en `echarts.use([...])` para eliminar el error de consola `[ECharts] Component dataZoom is used but not imported.`.

## Verificación ejecutada
1. **Consistencia UI:**
   - Comando: `..\proyecto-planeacion\.venv\Scripts\python.exe scripts/check_ui_consistency.py`
   - Resultado: `UI Consistency Check OK (0 duplicados base ni estilos inline prohibidos).`
2. **Build Angular Producción:**
   - Comando: `npx ng build --configuration production`
   - Resultado: 0 errores y 0 advertencias (`Application bundle generation complete.`).

## Qué debe validar el Auditor
1. En `/balance-sop` (`Balance 3 Tramos`) a `1440×900`: confirmar que ya no aparece `Brecha Semanal IBCS` ni el selector de sub-vista, que la gráfica protagonista arriba (`>= 290px`) y la tabla transpuesta de 52 semanas abajo mantienen `gapPx === 12px` y `docHasVScroll === false`, con las etiquetas `T1/T2/T3` en `insideBottomLeft`.
2. Abrir consola del navegador y confirmar **0 errores** de ECharts (`DataZoomComponent` registrado correctamente).
