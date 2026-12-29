# Última Entrega — `[APK-UX-07]` Barra Única `Buscar + QR` sin Desplegables Redundantes en `/movil`

- **Ramas actualizadas (sin `git push`):**
  - `feat/terraplan-premium`: commit `c6dcf82`
  - `deploy/regional-planning`: commit `2d5b97a`
- **Alcance:** Ticket `[APK-UX-07]` de `docs/TICKETS_DESARROLLO.md` en ambas ramas.

## Archivos modificados
1. `frontend-angular/src/app/features/movil-campo/movil-campo.component.ts`
   - **Eliminados los 2 desplegables (`Asignadas (Plano Oficial)` y `Activos`):** la consulta queda fija en `origen = 'PLANO_OFICIAL'` y `estado = 'Activo'`.
   - **Barra única `Buscar + QR` (`.mv-qr-row`):** reemplaza la grilla de filtros y la segunda caja `QR: ...` por un solo input **`Buscar Bloque, Cama o Variedad...`** junto al botón **`QR`**. Si el operario pega o escanea un código QR (`terraplan://cama?...`, `regionalplanning://cama?...` o `B|C|L`) en esa barra (`onPilotoSearchOrQr`), abre la cama directamente.
   - Marca conservada por rama (`TerraPlan Móvil` en `feat/terraplan-premium`, `Regional Planning Móvil` en `deploy/regional-planning`).

## Verificación ejecutada (ambas ramas)
- `feat/terraplan-premium` (`c6dcf82`):
  - `scripts/check_ui_consistency.py`: `UI Consistency Check OK (0 duplicados base ni estilos inline prohibidos).`
  - `npx ng build --configuration production`: 0 errores y 0 advertencias.
- `deploy/regional-planning` (`2d5b97a`):
  - `scripts/check_ui_consistency.py`: `UI Consistency Check OK (0 duplicados base ni estilos inline prohibidos).`
  - `npx ng build --configuration production`: 0 errores y 0 advertencias.
