# Última Entrega — `[APK-BRAND-01]` Presencia de Marca, 5 Camas por Pantalla y 1 Fila de 4 Botones en `/movil`

- **Ramas actualizadas (sin `git push`):**
  - `feat/terraplan-premium`: commit `3a17e7c`
  - `deploy/regional-planning`: commit `74343ed`
- **Alcance:** Ticket `[APK-BRAND-01]` de `docs/TICKETS_DESARROLLO.md` en ambas ramas.

## Archivos modificados
1. `frontend-angular/src/app/features/movil-campo/movil-campo.component.ts`
   - **Cabecera ejecutiva de marca:** `<app-terraplan-logo variant="icon" [size]="28" />` + `TerraPlan Campo` en `feat/terraplan-premium` y `<app-rp-logo variant="icon" [size]="28" />` + `Regional Planning Campo` en `deploy/regional-planning`.
   - **Contexto operativo (sin hora):** nombre completo de finca (`sedeNombreCompleto`, cacheado en `localStorage` para modo offline) + semana ISO vigente + fecha corta (`S202653 · Mar 29 Dic`).
   - **Módulo único directo:** si `allowedTabs().length === 1`, oculta la barra de tabs redundante y muestra el encabezado `CAPTURA DE CAMAS PILOTO` + pill `N asignadas`.
   - **5 camas por pantalla:** tarjetas compactas (`min-height: 124px`) con **1 sola fila de 4 botones táctiles** (`42px`, `.mv-act-btn`: `Desbotone`, `Cortes` con candado si falta Desbotone, `Pérdidas`, `Cerrar` con candado si falta Desbotone) y paginación **`◀ 5 ant. · 1–5 de N · 5 sig. ▶`**.
   - **Footer institucional:** `TerraPlan S&OP · Campo` + `Powered by INGOR` en `feat/terraplan-premium`; `Regional Planning · Ejecución de Campo` (cero fugas `TerraPlan`/`INGOR`) en `deploy/regional-planning`.
2. `frontend-angular/src/styles.scss`
   - Clases `.mv-act-btn` (`42px`), `.mv-footer`, `.mv-footer-ingor`, `.mv-pager`, `.mv-pg-btn` (`42px`).

## Verificación ejecutada (ambas ramas)
- `feat/terraplan-premium` (`3a17e7c`):
  - `scripts/check_ui_consistency.py`: `UI Consistency Check OK (0 duplicados base ni estilos inline prohibidos).`
  - `npx ng build --configuration production`: 0 errores y 0 advertencias.
- `deploy/regional-planning` (`74343ed`):
  - `scripts/check_ui_consistency.py`: `UI Consistency Check OK (0 duplicados base ni estilos inline prohibidos).`
  - `npx ng build --configuration production`: 0 errores y 0 advertencias.
