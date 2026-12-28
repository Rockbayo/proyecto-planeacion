# Informe de Entrega — Tickets `[MIPE-CAL-01]` y `[UI-SHELL-01]`

- **Rama:** `feat/terraplan-premium`
- **Commits de implementación:** `3e0ba00` (`MIPE-CAL-01`) y `4d2b6b3` (`UI-SHELL-01`)
- **Alcance:** Resolución de `[MIPE-CAL-01]` (Calendario Mensual MIPE sin solapamiento y alineado `Lun`–`Dom`) y `[UI-SHELL-01]` (Arquitectura Flex Viewport-Locked con margen inferior uniforme de `12px` hasta el footer en toda la plataforma).

---

## 1. Resumen de Cambios Implementados

1. **`[MIPE-CAL-01]` Calendario Mensual MIPE (`mipe-pro-panel.component.ts`):**
   - `calendarioDias()` agrega celdas iniciales `isPad` según el día de la semana del día 1 (`Lun`–`Dom`) y cabecera fija `.cal-weekdays`.
   - `.cal-grid.cal-month` usa `align-content: start; grid-auto-rows: 138px;` con `.cal-day` en `height: 138px; overflow: hidden;` y scroll interno en `.cal-items` (`flex: 1; min-height: 0; overflow-y: auto;`), eliminando todo solapamiento.
2. **`[UI-SHELL-01]` Arquitectura Flex Viewport-Locked (`apex-shell.component.ts`, `styles.scss`, `campo-suite.component.ts`, `mipe-pro-panel.component.ts`, `mano-obra.component.ts`, `plano-poscosecha.component.ts`, `docs/ESTANDAR_UI_VIEWPORT.md`):**
   - En `apex-shell.component.ts` (`>= 1120px`), `.apex-canvas` fija `padding: 12px 16px; overflow: hidden;` y propaga `display: flex; flex-direction: column; flex: 1 1 0%; min-height: 0;` a cada componente de ruta (`.apex-canvas > *:not(router-outlet)`).
   - Eliminadas todas las fórmulas manuales `calc(100dvh - ...)` en `mipe-pro-panel`, `mano-obra` y `plano-poscosecha`, reemplazadas por propagación flex (`flex: 1 1 0%; min-height: 0; overflow: auto;`) y `flex-shrink: 0` en `.subtabs-wrap` (`styles.scss`).
   - En `< 1120px`, se mantiene scroll natural responsivo sin cortar contenido.
   - Actualizado `docs/ESTANDAR_UI_VIEWPORT.md` con la nueva arquitectura Flex Viewport-Locked.

---

## 2. Archivos Modificados

- `frontend-angular/src/app/core/layout/apex-shell.component.ts`
- `frontend-angular/src/styles.scss`
- `frontend-angular/src/app/features/campo-suite/campo-suite.component.ts`
- `frontend-angular/src/app/features/campo-suite/mipe-pro-panel.component.ts`
- `frontend-angular/src/app/features/mano-obra/mano-obra.component.ts`
- `frontend-angular/src/app/features/plano-poscosecha/plano-poscosecha.component.ts`
- `docs/ESTANDAR_UI_VIEWPORT.md`

---

## 3. Resultados de Verificación

| Verificación | Comando | Resultado |
|---|---|---|
| Build Producción Angular | `npx ng build --configuration production` | **OK** (exit code `0`, **0 errores, 0 warnings**) |
| Consistencia UI | `..\proyecto-planeacion\.venv\Scripts\python.exe scripts/check_ui_consistency.py` | **OK** (`0 duplicados base ni estilos inline prohibidos`) |

---

## 4. Qué debe inspeccionar / validar el Auditor

1. **`[UI-SHELL-01]`:** Navegar entre `Programación & Tanques`, `Orden de Almacén`, `Calendario`, `Monitoreo Semanal`, `Catálogo ICA & Rotación`, `Mano de Obra` y `Plano Vivo & Poscosecha` en escritorio (`>= 1120px`) y comprobar margen inferior uniforme de `12px` hasta el footer y `docHasVScroll === false`.
2. **`[MIPE-CAL-01]`:** En `Calendario -> Mensual`, comprobar alineación `Lun`–`Dom` y cero solapamiento en días con múltiples aplicaciones.
