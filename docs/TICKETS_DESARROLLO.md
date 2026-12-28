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

---

## `[UI-SHELL-01]` Margen inferior uniforme (regla sagrada) entre contenedores y barra inferior (footer) en toda la plataforma

- **Estado:** `Abierto`
- **Prioridad:** `Crítica (Regla de Diseño Global)`
- **Módulo:** Shell global (`apex-shell.component.ts` / `styles.scss`) y todas las vistas de la plataforma (iniciando por `campo-suite` / `mipe-pro-panel.component.ts` y extendido a todos los módulos con tarjetas/tablas).

### Problema observado
La distancia vertical entre el borde inferior de las tarjetas (`.apex-card`) y la barra inferior (`TerraPlan S&OP · Powered by INGOR`) varía de una pestaña a otra (ej. `Programación & Tanques`, `Orden de Almacén`, `Calendario`, `Monitoreo Semanal`, `Catálogo ICA & Rotación` muestran huecos desiguales de ~30px a ~55px).

### Causa raíz técnica
Cada módulo intenta calcular manualmente la altura de sus tablas/grillas con fórmulas fijas (`calc(100dvh - 275px)`, `calc(100dvh - 395px)`, etc.) en lugar de heredar el alto disponible mediante Flexbox desde el shell principal. Cualquier diferencia en encabezados, KPIs o barras de filtros altera el margen inferior resultante.

### Solución esperada (Arquitectura Flex Viewport-Locked)
1. **Regla sagrada de margen inferior:** El espacio entre el borde inferior de cualquier contenedor principal (`.apex-card` / `.mp-split`) y el footer debe ser **idéntico en toda la plataforma** (ej. `padding-bottom: 12px` uniforme del contenedor principal del shell).
2. **Estructura Flex en lugar de `calc(100dvh - Xpx)`:**
   - En el shell principal (`apex-shell`): fijar `height: 100dvh; display: flex; flex-direction: column; overflow: hidden;` en escritorio (`>= 1120px`), con `<main>` en `flex: 1; min-height: 0; display: flex; flex-direction: column; padding: 12px 16px;`.
   - Los componentes de página (`.cs-page`, `.mp-wrap`, `.mp-split`, `.apex-card` con tabla/calendario) deben propagar `flex: 1; min-height: 0; display: flex; flex-direction: column;` hasta el contenedor desplazable (`.apex-table-wrap`, `.cal-grid`), que usará `flex: 1; min-height: 0; overflow: auto;` sin alturas mágicas `calc(100dvh - ...)`.
3. **Actualizar `docs/ESTANDAR_UI_VIEWPORT.md`** reemplazando las fórmulas manuales por esta arquitectura Flex uniforme.

### Criterios de aceptación
- [ ] Al cambiar entre `Programación & Tanques`, `Orden de Almacén`, `Calendario`, `Monitoreo Semanal`, `Catálogo ICA & Rotación` y el resto de módulos de la suite, la distancia entre el borde inferior de las tarjetas y el footer es **exactamente igual al píxel** (`12px`).
- [ ] `docHasVScroll === false` en escritorio (`>= 1120px`) sin doble barra de scroll.
- [ ] En pantallas `< 1120px` / móvil se mantiene el scroll natural responsivo sin cortar contenido.
- [ ] `python scripts/check_ui_consistency.py` en `OK` y `ng build --configuration production` con **0 errores y 0 advertencias**.
