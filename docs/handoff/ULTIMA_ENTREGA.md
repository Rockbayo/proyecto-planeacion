# Informe de Entrega — Ticket `[MIPE-CAL-01]` Calendario Mensual MIPE

- **Rama:** `feat/terraplan-premium`
- **Commit de implementación:** `3e0ba00`
- **Alcance:** Resolución del ticket `[MIPE-CAL-01]` de `docs/TICKETS_DESARROLLO.md` (solapamiento de tarjetas y alineación semanal Lunes–Domingo en vista Mensual del Calendario MIPE).

---

## 1. Resumen de Cambios Implementados

1. **Alineación Lunes–Domingo (`calendarioDias` + `.cal-weekdays`):**
   - En modo `mes`, se calculan celdas iniciales de desfase (`offset` Lunes=0 .. Domingo=6) con `isPad: true` para alinear el día 1 del mes en su columna real, acompañadas de cabecera semanal fija `Lun`–`Dom` (`.cal-weekdays`) y soporte en `imprimirCalendario()`.
2. **Cero Solapamiento de Tarjetas (`.cal-grid.cal-month`):**
   - Configurado `align-content: start; grid-auto-rows: 138px; height: calc(100dvh - 302px);` en `.cal-grid.cal-month`, `height: 138px; overflow: hidden;` en `.cal-day` y `flex: 1; min-height: 0; overflow-y: auto;` en `.cal-items`, preservando la vista Semanal intacta (`height: calc(100dvh - 275px); overflow: auto;`).
   - Optimizado SCSS de `mipe-pro-panel.component.ts` para cumplir el presupuesto `≤ 5.00 kB`.

---

## 2. Archivos Modificados

- `frontend-angular/src/app/features/campo-suite/mipe-pro-panel.component.ts` *(modificado)*

---

## 3. Resultados de Verificación

| Verificación | Comando | Resultado |
|---|---|---|
| Build Producción Angular | `npx ng build --configuration production` | **OK** (exit code `0`, **0 errores, 0 warnings**) |
| Consistencia UI | `..\proyecto-planeacion\.venv\Scripts\python.exe scripts/check_ui_consistency.py` | **OK** (`0 duplicados base ni estilos inline prohibidos`) |

---

## 4. Qué debe inspeccionar / validar el Auditor

1. **Vista Mensual (`Calendario`):** Verificar alineación del día 1 en su columna `Lun`–`Dom` y que días con ≥2 aplicaciones no se superponen con la fila inferior (scroll interno en `.cal-items`).
2. **Vista Semanal:** Confirmar que mantiene altura `calc(100dvh - 275px)` sin espacio muerto inferior ni doble scroll.
3. **Presupuesto SCSS:** `ng build --configuration production` en `0` errores y `0` warnings.
