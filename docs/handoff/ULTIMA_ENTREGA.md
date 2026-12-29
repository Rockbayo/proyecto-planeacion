# Última Entrega — `[APK-UX-06]` Rediseño Móvil Didáctico (3-en-3), Candado `Salir` / `Desbotone` e Íconos Agro

- **Ramas actualizadas (sin `git push`):**
  - `feat/terraplan-premium`: commit `d101b92`
  - `deploy/regional-planning`: commit `4c3611a`
- **Alcance:** Ticket `[APK-UX-06]` de `docs/TICKETS_DESARROLLO.md` en ambas ramas.

## Archivos modificados
1. `frontend-angular/src/app/features/movil-campo/movil-campo.component.ts`
   - **Candado en `Salir`:** `salirBloqueado()` (`!offlineQueue.online() || offlineQueue.pendingCount() > 0`) deshabilita el botón con ícono de candado y tooltip/mensaje en `intentarSalir()`.
   - **Regla obligatoria de `Desbotone`:** si `!c.fecha_desbotone`, **`1. Desbotone`** se resalta como botón principal verde (`.primary`), **`2. Cortes`** y **`Cerrar`** (`Finalizar`) quedan deshabilitados con candado y nota *"Registra primero el Desbotone para habilitar Cortes y Cierre"* (con guarda en `abrirCortesCiclo`). Al registrar `fecha_desbotone`, **`2. Cortes`** pasa a botón principal verde y se habilita **`Cerrar`**.
   - **Vista 3-en-3 didáctica:** paginación de 3 en 3 (`pilotoPage`, `ciclosPilotoPaginados`, `pilotoRangoLabel`) con barra táctil (`◀ 3 anteriores · 1–3 de N · 3 siguientes ▶`), `scroll-snap-type: y mandatory`, tarjetas amplias (`min-height: 170px`, título `16px`, metadatos `13px`) y botones `>= 46px` (`.mv-act-btn`) con íconos SVG agro + texto corto (`1. Desbotone`, `2. Cortes`, `Pérdidas`, `Cerrar`), manteniendo ocultos `Editar`/`Borrar` al operario en camas `PLANO_OFICIAL`.
   - Marca conservada por rama (`TerraPlan Móvil` / `terraplan://` en `feat/terraplan-premium`, `Regional Planning Móvil` / `regionalplanning://` en `deploy/regional-planning`).
2. `frontend-angular/src/styles.scss`
   - Clases compartidas `.mv-list-snap`, `.mv-act-btn`, `.mv-locked`, `.mv-lock-note`, `.mv-pager`, `.mv-pg-btn`, `.mv-pg-info` manteniendo `movil-campo.component.ts` bajo `5.00 kB`.

## Verificación ejecutada (ambas ramas)
- `feat/terraplan-premium` (`d101b92`):
  - `scripts/check_ui_consistency.py`: `UI Consistency Check OK (0 duplicados base ni estilos inline prohibidos).`
  - `npx ng build --configuration production`: 0 errores y 0 advertencias.
- `deploy/regional-planning` (`4c3611a`):
  - `scripts/check_ui_consistency.py`: `UI Consistency Check OK (0 duplicados base ni estilos inline prohibidos).`
  - `npx ng build --configuration production`: 0 errores y 0 advertencias.
