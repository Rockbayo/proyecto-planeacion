# Última Entrega — `[APK-NATIVE-01]` Rediseño Nativo APK, Carrusel Horizontal 5×5, Login Único y Fix Modal QR

- **Ramas actualizadas (sin `git push`):**
  - `feat/terraplan-premium`: commit `05b4519`
  - `deploy/regional-planning`: commit `bd0a719`
- **Alcance:** Ticket `[APK-NATIVE-01]` de `docs/TICKETS_DESARROLLO.md` en ambas ramas.

## Archivos modificados
1. `frontend-angular/src/app/features/movil-campo/movil-campo.component.ts` & `frontend-angular/src/styles.scss`
   - **Cabecera única edge-to-edge:** `<header class="mv-header">` unificada con `env(safe-area-inset-top)` sin doble marco/tarjeta externa (`.mv-pane` sin bordes en vista lista), conservando logo oficial (`TerraPlanLogoComponent` / `RpLogoComponent`), nombre completo de finca + semana ISO + fecha corta, estado `En línea`/`Offline` y `Salir`.
   - **Cero scroll parásito + Swipe horizontal 5×5:** eliminada la caja vertical fija de `.mv-list`; reemplazada por carrusel horizontal nativo (`.mv-carousel` con `scroll-snap-type: x mandatory`, páginas `.mv-page` de 5 camas) e indicador táctil de páginas con dots clicables (`.mv-dots` + `1–5 de N`), retirando los botones `◀ 5 ant.` / `5 sig. ▶`.
   - **Tarjetas limpias:** eliminada la línea repetitiva `"Registra primero el Desbotone para habilitar Cortes y Cierre"` dentro de cada tarjeta, manteniendo los candados y la fila de 4 botones agro (`>= 42px`), más el footer institucional (`Powered by INGOR` en TerraPlan vs `Regional Planning · Ejecución de Campo` en RP).
2. `frontend-angular/src/app/features/login/login.component.ts`
   - Eliminada la barra redundante `Contraseña` / `Ingreso Operario (PIN)`, dejando un único formulario estándar (`Usuario` + `Contraseña`).
3. `frontend-angular/src/app/core/layout/apex-shell.component.ts`
   - Convertido `qrApkUrl` a `signal('')`, precargando `window.location.origin` inmediatamente al abrir `abrirQrApk()` y actualizando los signals al responder `/api/system/lan-info`.

## Verificación ejecutada (ambas ramas)
- `feat/terraplan-premium` (`05b4519`):
  - `scripts/check_ui_consistency.py`: `UI Consistency Check OK (0 duplicados base ni estilos inline prohibidos).`
  - `npx ng build --configuration production`: 0 errores y 0 advertencias.
  - `npx cap sync android`: `Found 1 Capacitor plugin for android: @capacitor-mlkit/barcode-scanning@9.0.0`, `Sync finished in 0.174s`.
- `deploy/regional-planning` (`bd0a719`):
  - `scripts/check_ui_consistency.py`: `UI Consistency Check OK (0 duplicados base ni estilos inline prohibidos).`
  - `npx ng build --configuration production`: 0 errores y 0 advertencias.
  - `npx cap sync android`: `Found 1 Capacitor plugin for android: @capacitor-mlkit/barcode-scanning@9.0.0`, `Sync finished in 0.169s`.
