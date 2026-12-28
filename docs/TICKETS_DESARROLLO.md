# Tickets de Auditoría para Desarrollo

> Generados bajo la regla de trabajo definida en [REGLA_AUDITORIA_Y_TICKETS.md](./REGLA_AUDITORIA_Y_TICKETS.md).

---

## `[MIPE-CAL-01]` Solapamiento de tarjetas en vista Mensual del Calendario MIPE

- **Estado:** `Abierto`
- **Prioridad:** `Alta`
- **Módulo:** `Operación & Campo → Aspersión, MIPE & MO → Calendario`
- **Archivo principal:** `frontend-angular/src/app/features/campo-suite/mipe-pro-panel.component.ts`

### Problema observado
Al seleccionar la vista **Mensual** (`calModo() === 'mes'`), las tarjetas de días con 2 o más aplicaciones se desbordan verticalmente sobre la fila inferior y tapan los encabezados de los días siguientes (`Mar 12-08`, `Mié 12-09`, `Mar 12-15`, `Mié 12-16`, etc.). Adicionalmente, el día 1 del mes no está alineado con su día real de la semana (`Lunes`–`Domingo`).

### Causa raíz técnica
- `.cal-grid` tiene altura fija (`height: calc(100dvh - 275px); overflow: auto;`), por lo que CSS Grid reparte esa altura entre las 5 filas del mes (`~140px` por fila).
- Al no definir `align-content: start` / `grid-auto-rows` ni scroll interno por celda (`.cal-items`), el contenido excedente se superpone visualmente sobre la fila siguiente.
- `calendarioDias()` en modo `'mes'` inicia en el día `1` sin celdas de desfase previas, desalineando las columnas respecto a `Lun`–`Dom`.

### Solución esperada
1. En `.cal-grid.cal-month`, aplicar `align-content: start; grid-auto-rows: minmax(135px, auto);` (o altura fija por celda con `overflow-y: auto` en `.cal-items` y `overflow: hidden` en `.cal-day`) para eliminar cualquier solapamiento.
2. En `calendarioDias()` (modo `'mes'`), agregar las celdas vacías iniciales (`offset` Lunes–Domingo) y cabecera semanal fija `Lun`–`Dom`.
3. Mantener el estándar de viewport ([ESTANDAR_UI_VIEWPORT.md](./ESTANDAR_UI_VIEWPORT.md)): `height: calc(100dvh - 275px); overflow: auto;` en `.cal-grid` y `docHasVScroll: false`.

### Criterios de aceptación
- [ ] En vista **Mensual**, ninguna tarjeta se superpone con la fila siguiente sin importar cuántas aplicaciones tenga el día.
- [ ] Los días del mes quedan alineados en columnas fijas de **Lunes a Domingo**.
- [ ] La vista **Semanal** mantiene el alto estándar sin espacio muerto inferior ni doble scroll.
- [ ] `ng build --configuration production` termina con **0 errores y 0 advertencias** (presupuesto SCSS ≤ `5.00 kB`).
