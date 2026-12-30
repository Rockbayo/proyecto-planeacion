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

---

## `[REG-DAT-01]` Poblar `Cumpl. Presupuesto & Plan` y `PER 1 %` en `Vista Regional` (`/cluster-regional`)

- **Estado:** `Aprobado`
- **Prioridad:** `Media`
- **Módulo:** `Clúster & Dirección → Vista Regional` (`cluster-regional` / endpoint regional).

### Problema observado
En `/cluster-regional`, el KPI/barra `Cumpl. Presupuesto & Plan` y la métrica `PER 1 %` (en KPI, gráfico y tabla) muestran `—` / `0`, mientras que `/dashboard-sop` sí reporta `Oferta vs. Presupuesto: 100,2%` y `/precision-calibracion` Tab 3 sí tiene semanas conciliadas de PER 1 (`99,6%`, `96,4%`). Adicionalmente, el subtítulo muestra `"1 grupos · 1 flores padre"` sin singularización.

### Criterios de aceptación
- [ ] `Cumpl. Presupuesto & Plan` y `PER 1 %` en `/cluster-regional` reflejan los datos reales de cada finca activa (consolidados desde las mismas fuentes que `/dashboard-sop` y `/precision-calibracion`).
- [ ] Singularizar `"1 grupo · 1 flor padre"` cuando el conteo es `1`.
- [ ] Mantener `gapPx === 12px` y `docHasVScroll === false`.

---

## `[INT-SHELL-01]` Cumplimiento de margen inferior uniforme (`12px`) en Inteligencia & Maestros

- **Estado:** `Aprobado`
- **Prioridad:** `Alta`
- **Módulos:** `/precision-calibracion` (Tab 3: `Auditoría PER 4 / PER 1`), `/onboarding` (Paso 1: `Identidad & Clima`), `/curvas` (Tab 1: `Análisis por Flor y Periodo`).

### Problema observado
Incumplimientos al estándar `UI-SHELL-01` (`gapPx = 12px` sobre el footer):
1. `/precision-calibracion` Tab 3 (`Auditoría PER 4 / PER 1`): `gapPx = 226.44px` (`.apex-card.u-mt-8` no estira al alto disponible).
2. `/onboarding` Paso 1 (`Identidad & Clima`): `gapPx = 419.7px` (`.apex-card.onb-body` no estira al alto disponible).
3. `/curvas` Tab 1 (`Análisis por Flor y Periodo`): `gapPx = 8.7px` (`3.3px` más pegado al footer que el estándar).

### Solución esperada
Propagar `flex: 1 1 0%; min-height: 0; display: flex; flex-direction: column;` en las tarjetas principales de estas 3 vistas siguiendo `docs/ESTANDAR_UI_VIEWPORT.md` para lograr `gapPx === 12px` exacto y `docHasVScroll === false`.

### Criterios de aceptación
- [ ] `gapPx === 12px` en las 3 vistas afectadas sin recortes ni doble scroll.
- [ ] `ng build --configuration production` con **0 errores y 0 advertencias**.

> **Hallazgo de Auditoría (2026-12-28):** `/precision-calibracion` Tab 3 ya cumple (`12px`). **Falta corregir:**
> 1. `/onboarding` Paso 1 sigue con ~350px+ de espacio muerto sobre el footer (`onb-body` no estira hasta `12px`).
> 2. `/curvas` Tab 1 (`Análisis por Flor y Periodo`) está **recortando filas verticalmente sin scroll** en las dos tarjetas inferiores (`Novelty` entre `Daisy` y `TOTAL / PROM.`, y `Productividad (t/m²/ciclo)` debajo de `Ciclo Trabajado (sem)`).

---

## `[USR-UI-01]` Ícono literal `"activity"` en KPI `Eventos de Auditoría` (`/usuarios`)

- **Estado:** `Aprobado`
- **Prioridad:** `Alta`
- **Módulo:** `Inteligencia & Maestros → Usuarios & Roles` (`usuarios.component.ts` / `kpi-card.component.ts`).

### Problema observado
La tarjeta KPI **Eventos de Auditoría** muestra el texto literal `"activity"` desbordando el recuadro de ícono superior derecho en lugar de un ícono SVG válido.

### Solución esperada
Mapear o reemplazar el nombre de ícono `"activity"` en `KpiCardComponent` / `usuarios.component.ts` por un ícono SVG válido del catálogo estándar de la app.

### Criterios de aceptación
- [ ] El KPI `Eventos de Auditoría` renderiza un ícono SVG alineado dentro de su recuadro sin texto literal ni desbordamiento.

---

## `[USR-RBAC-01]` Estandarización de módulos y nombres en matriz `Roles y Permisos RBAC`

- **Estado:** `Aprobado`
- **Prioridad:** `Media`
- **Módulo:** `Inteligencia & Maestros → Usuarios & Roles → Roles y Permisos RBAC` + `app/core/auth.py`.

### Problema observado
La matriz RBAC muestra nombres desactualizados frente al menú (`Abastecimiento MVA`, `Plan Maestro & MVA`, `Configuración Finca`, `Calibración & Precisión`) y omite módulos actuales (`Aspersión & MIPE`, `Mano de Obra (MO)`, `Siembras & Poscosecha`, `Simulador de Escenarios`, `Alta de Nueva Finca`, `Vista Regional`).

### Solución esperada
Sincronizar los nombres y la lista completa de `moduleKey` entre `NAV_DOMAINS` (`apex-shell.component.ts`) y la matriz RBAC (`auth.py` / `usuarios.component.ts`).

### Criterios de aceptación
- [ ] Todos los módulos visibles en el menú de navegación aparecen con su nombre exacto en la matriz RBAC sin romper permisos existentes.

> **Hallazgo de Auditoría (2026-12-28):** `app/core/auth.py` ya fue actualizado, pero **el frontend (`usuarios.component.ts`) sigue mostrando 16 módulos** y aún no lista: `Aspersión & MIPE`, `Mano de Obra (MO)`, `Siembras & Poscosecha`, `Simulador de Escenarios`, `Alta de Nueva Finca` ni `Vista Regional`.

---

## `[ONB-UX-01]` Botones de carga en español y precarga DIVIPOLA en `Alta de Nueva Finca` (`/onboarding`)

- **Estado:** `Aprobado`
- **Prioridad:** `Media`
- **Módulo:** `Inteligencia & Maestros → Alta de Nueva Finca` (`onboarding-wizard.component.ts`).

### Problema observado
1. Paso 3 (`Estructura & Datos`): los 4 `<input type="file">` nativos muestran texto en inglés (`"Choose File"` / `"No file chosen"`) en lugar de botones estilizados en español (`↑ Subir ...`).
2. Paso 1 (`Identidad & Clima`): para sedes con coordenadas ya cargadas (ej. `CH`: `4.86, -74.06`), `Departamento` aparece en `"Seleccionar..."` y `Municipio (DIVIPOLA)` deshabilitado.

### Solución esperada
1. Reemplazar los `<input type="file">` nativos visibles por botones estándar de la app en español (ocultando el `<input>` con `hidden` como en el resto de módulos).
2. Precargar `Departamento` / `Municipio` cuando la finca ya tenga ubicación/coordenadas registradas.

### Criterios de aceptación
- [ ] Cero textos `"Choose File"` / `"No file chosen"` en Paso 3.
- [ ] En Paso 1 se muestran departamento y municipio cuando la finca ya cuenta con datos previos.

---

## `[PILOTO-UNIF-01]` Unificar asignación/sorteo de Camas Piloto en `Siembras & Poscosecha`

- **Estado:** `Aprobado`
- **Prioridad:** `Media`
- **Módulos:** `Operación & Campo → Siembras & Poscosecha` (`plano-poscosecha.component.ts`) e `Inteligencia & Maestros → Precisión & Calibración` (`precision-calibracion.component.ts`).

### Problema observado
La gestión de camas piloto está dividida en dos módulos: `Precisión & Calibración → Foco de Camas Piloto` realiza el sorteo (`Plano de Camas Piloto` + `Re-sortear` por WAPE + `Previsualizar`), mientras que `Siembras & Poscosecha` realiza la operación e impresión de etiquetas QR por lote.

### Solución esperada
1. Mover/integrar el control de sorteo ponderado por WAPE (`Re-sortear` / `Plano de Camas Piloto`) dentro de **Siembras & Poscosecha**, unificando en un solo módulo la asignación de pilotos y la impresión de sus etiquetas QR.
2. Dejar en **Precisión & Calibración → Foco de Camas Piloto (WAPE)** únicamente la vista analítica de dispersión (**Foco de Camas Piloto por Variedad**) ocupando el ancho completo limpiamente.

### Criterios de aceptación
- [ ] Desde `Siembras & Poscosecha` se puede asignar/re-sortear camas piloto por WAPE e imprimir sus QR sin cambiar de módulo.
- [ ] `Precisión & Calibración → Foco de Camas Piloto (WAPE)` muestra `Foco de Camas Piloto por Variedad` sin duplicar la asignación operativa y manteniendo `gapPx === 12px`.
- [ ] `python scripts/check_ui_consistency.py` en `OK` y `ng build --configuration production` con **0 errores y 0 advertencias**.

---

## `[REG-DAT-01]` Poblar `Cumpl. Presupuesto & Plan` y `PER 1 %` en `Vista Regional` (`/cluster-regional`)

- **Estado:** `Aprobado`
- **Prioridad:** `Media`
- **Módulo:** `Clúster & Dirección → Vista Regional` (`cluster-regional` / endpoint regional).

### Problema observado
En `/cluster-regional`, el KPI/barra `Cumpl. Presupuesto & Plan` y la métrica `PER 1 %` (en KPI, gráfico y tabla) muestran `—` / `0`, mientras que `/dashboard-sop` sí reporta `Oferta vs. Presupuesto: 100,2%` y `/precision-calibracion` Tab 3 sí tiene semanas conciliadas de PER 1 (`99,6%`, `96,4%`). Adicionalmente, el subtítulo muestra `"1 grupos · 1 flores padre"` sin singularización.

### Criterios de aceptación
- [ ] `Cumpl. Presupuesto & Plan` y `PER 1 %` en `/cluster-regional` reflejan los datos reales de cada finca activa (consolidados desde las mismas fuentes que `/dashboard-sop` y `/precision-calibracion`).
- [ ] Singularizar `"1 grupo · 1 flor padre"` cuando el conteo es `1`.
- [ ] Mantener `gapPx === 12px` y `docHasVScroll === false`.

> **Hallazgo de Auditoría (2026-12-28):** La singularización (`"1 grupo · 1 flor padre"`) y el layout (`12px`) están OK, pero ejecutando `get_cluster_resumen(refresh=True)` directamente sobre `proyecto-planeacion-dev` con la BD de `CH` sigue devolviendo `{'cumpl_presup_pct': None, 'per1_pct': None, 'per4_pct': None}`. Revisar exactamente cómo calculan `Oferta vs. Presupuesto` (`/api/dashboard/...`) y `PER 1` (`/api/calibracion/auditoria-per` o Tab 3 de `precision-calibracion`) y verificar en Python que `get_cluster_resumen(refresh=True)` retorne valores numéricos reales antes de entregar.

---

## `[UI-SHELL-02]` Banner de error global (`.global-err-banner`) estirado a media pantalla por `flex: 1`

- **Estado:** `Aprobado`
- **Prioridad:** `Alta (Regresión de UI-SHELL-01)`
- **Archivo:** `frontend-angular/src/app/core/layout/apex-shell.component.ts`

### Problema observado
Cuando ocurre un error de conexión (`Error de conexión con el servidor S&OP. Reintenta en unos segundos.`), `.global-err-banner` se estira verticalmente ocupando media pantalla (~400px) y apila el texto y el botón `×` en columna.

### Causa raíz técnica
En `apex-shell.component.ts`, la regla de `UI-SHELL-01`:
`.apex-canvas > *:not(router-outlet) { display: flex; flex-direction: column; flex: 1 1 0%; min-height: 0; }`
está aplicando también a `<div class="global-err-banner" role="alert">`, hijo directo de `<main class="apex-canvas">`.

### Solución esperada
1. Excluir `.global-err-banner` de esa regla: `.apex-canvas > *:not(router-outlet):not(.global-err-banner)`.
2. Asegurar en `.global-err-banner` que mantenga `flex: 0 0 auto; flex-direction: row; align-items: center; justify-content: space-between;`.

### Criterios de aceptación
- [ ] Al disparar un error de red/servidor, `.global-err-banner` se muestra como una barra compacta de una sola línea (~38–44px) arriba del módulo, con texto y botón `×` alineados horizontalmente.
- [ ] `ng build --configuration production` con **0 errores y 0 advertencias**.


---

## `[CAM-POS-01]` Recorte total de tabla en `Plano de Siembras Vivo (Cama a Cama)` (`/plano-poscosecha`)

- **Estado:** `Aprobado`
- **Prioridad:** `Crítica (P1)`
- **Módulo:** `Operación & Campo → Siembras & Poscosecha` (`frontend-angular/src/app/features/plano-poscosecha/plano-poscosecha.component.ts`).

### Problema observado
En la pestaña `Plano de Siembras Vivo (Cama a Cama)`, la tarjeta `.apex-card` carece de scroll interno en su tabla, estirándose hasta `13.028px` dentro de `.apex-canvas` (`830px`, `overflow: hidden`; `gapPx = -12197.3px`). Las filas inferiores quedan completamente recortadas e inaccesibles.

### Solución esperada
Aplicar la misma estructura flex de `Camas Piloto (Sorteo WAPE)` (`.pp-fill-card` + `.pp-tbl-wrap` con `flex: 1 1 0%; min-height: 0; overflow: auto;`) al card y `.apex-table-wrap` de `Plano de Siembras Vivo (Cama a Cama)`.

### Criterios de aceptación
- [ ] La tabla tiene scroll vertical interno fluido y permite llegar hasta la última cama sembrada.
- [ ] `gapPx === 12px`, `docHasVScroll === false` y `canvas.scrollHeight === canvas.clientHeight`.
- [ ] `ng build --configuration production` con **0 errores y 0 advertencias**.

---

## `[CAM-ENR-01]` Desborde de `3px` sobre footer en `Enraizamiento → Histórico y Trazabilidad` (`/enraizamiento`)

- **Estado:** `Aprobado`
- **Prioridad:** `Media (P2)`
- **Módulo:** `Operación & Campo → Enraizamiento` (`frontend-angular/src/app/features/enraizamiento/enraizamiento.component.ts`).

### Problema observado
En la subpestaña `Histórico y Trazabilidad`, `.apex-card.full-card` alcanza `919.13px` frente a `footer.top = 916.96px` (`gapPx = -2.2px` vs estándar `12px`), generando `canvas.scrollHeight = 833px > clientHeight = 830px` (`clipped: true`).

### Solución esperada
Ajustar el contenedor flex de `Histórico y Trazabilidad` (`flex: 1 1 0%; min-height: 0;` en `.full-card` y su `.apex-table-wrap` / `.scroll-body`) para cumplir el estándar `UI-SHELL-01` (`gapPx === 12px`).

### Criterios de aceptación
- [ ] `gapPx === 12px`, `docHasVScroll === false` y `canvas.scrollHeight === canvas.clientHeight` en `Histórico y Trazabilidad`.
- [ ] `ng build --configuration production` con **0 errores y 0 advertencias**.

---

## `[MOV-UX-01]` Filtro rápido por bloque/fecha y limpieza de `DESCONOCIDO` en `/movil → Órdenes MIPE`

- **Estado:** `Aprobado`
- **Prioridad:** `Baja (P3)`
- **Módulo:** `Operación & Campo → App Móvil (Campo)` (`frontend-angular/src/app/features/movil-campo/movil-campo.component.ts`).

### Problema observado
En `/movil` → `Órdenes MIPE` se renderizan >40 tarjetas en scroll vertical sin filtro rápido por bloque o fecha, y algunos registros heredados muestran `DESCONOCIDO` como título de producto.

### Solución esperada
1. Agregar un filtro compacto por bloque / fecha (o buscador de texto) arriba de la lista de `Órdenes MIPE` en `/movil`.
2. Evitar mostrar `DESCONOCIDO` como único título cuando exista el nombre real del producto o mezcla en el registro.

### Criterios de aceptación
- [ ] Filtrado instantáneo por bloque/fecha/producto en `/movil → Órdenes MIPE` (compatible con modo offline).
- [ ] `ng build --configuration production` con **0 errores y 0 advertencias**.


---

## `[MOV-UX-02]` Cabecera y filtros fijos con scroll exclusivo en la lista de `/movil` (móvil y escritorio)

- **Estado:** `Aprobado`
- **Prioridad:** `Media (P2)`
- **Módulo:** `Operación & Campo → App Móvil (Campo)` (`frontend-angular/src/app/features/movil-campo/movil-campo.component.ts`).

### Problema observado
En `/movil → Órdenes MIPE`, toda la pantalla crece verticalmente (`~4251px`), provocando desbordamiento general y haciendo que al hacer scroll se pierdan de vista la cabecera (`TerraPlan Móvil`), las pestañas y los filtros (`Bloque`, `Fecha`, `Buscar`). Además, aparecen tarjetas con subtítulo `DESCONOCIDO` en registros sin plaga asignada.

### Solución esperada
1. **Layout Flex Viewport-Locked en `.mv-shell`:** fijar `height: 100dvh; display: flex; flex-direction: column; overflow: hidden;` (con `padding: 12px;`) manteniendo fijos arriba el header, las pestañas de la app móvil y los controles de filtro.
2. **Scroll exclusivo en la lista:** aplicar `flex: 1 1 0%; min-height: 0; overflow-y: auto;` al contenedor de tarjetas de resultados (`.mv-card` / lista de órdenes) en las 4 pestañas de `/movil`, logrando `docHasVScroll === false` y margen inferior uniforme de `12px`.
3. **Limpieza visual de `DESCONOCIDO`:** reemplazar `DESCONOCIDO` en el subtítulo de plaga por `Preventivo / General` cuando no haya plaga específica.

### Criterios de aceptación
- [ ] Al scrollear las órdenes MIPE (tanto en móvil como en escritorio), el header, las pestañas y los filtros permanecen siempre visibles arriba.
- [ ] `docHasVScroll === false` en `/movil` con margen inferior limpio de `12px`.
- [ ] Ninguna tarjeta muestra el literal `DESCONOCIDO`.
- [ ] `ng build --configuration production` con **0 errores y 0 advertencias**.


---

## Próxima Ronda (En el tintero — Enfoque Exclusivo en Crisantemo)

> **Decisión Estratégica (2026-12-29): PAUSA de nuevas sedes y otros tipos de flor.**  
> Se suspende temporalmente la creación/calibración de nuevas sedes (`FD` / Alstroemeria y otros cultivos) para concentrar el 100% del esfuerzo en **afinar, cerrar y estabilizar Crisantemo (`CH`)** de punta a punta sin dispersar el foco. El insumo de `FD` (`docs/ANALISIS_PRONOSTICADOR_AL_FD.md`, `scripts/seed_finca_fd.py`) y la biblioteca agronómica (`docs/investigacion_agronomica/`) quedan preservados como base lista para cuando se retome la expansión multi-cultivo.

### Orden de Prioridad Actual (Solo Crisantemo / `CH`)
1. **Afinación funcional y agronómica de Crisantemo (`CH`)**: cerrar cualquier ajuste pendiente en los módulos actuales (incluyendo mejoras derivadas de la investigación en `01_CRISANTEMO_CHRYSANTHEMUM.md`, ej. *Heat Delay* y tiempo térmico).
2. **Ajuste del APK (`/movil`) con la lógica de PowerApps**: relevar e integrar el flujo real de captura en campo y regenerar `app-debug.apk` desde GitHub Actions.
3. **Módulo completo de Mano de Obra (`MO`)**: auditoría, diseño funcional y tickets de `/mano-obra` para la operación de Crisantemo.


---

## `[RP-SYNC-01]` Sincronizar mejoras funcionales de `staging/terraplan` hacia `deploy/regional-planning` (preservando marca Regional Planning)

- **Estado:** `Aprobado`
- **Prioridad:** `Alta`
- **Rama destino:** `deploy/regional-planning` (origen funcional: `origin/staging/terraplan` @ `3670c98`)
- **Regla rectora:** `docs/FLUJO_RAMAS_Y_MARCA.md` (prohibido mezclar marca `TerraPlan`/`INGOR` en `deploy/regional-planning`).

### Alcance Funcional a Integrar
Traer desde `origin/staging/terraplan` (`5021462..3670c98`) toda la lógica funcional mejorada:
1. **Backend (`api/` + `app/` + `tests/`):**
   - `MIPE Pro` (`mipe_pro_service.py`, `campo_router.py`: `+20 L`, `I.A.`, `Cat. Tox`, `Orden del Día`, `Etiquetas 100×50`, `Calendario`, `BNINE`, `LIMIT 2500`, ICA flexible, alerta FRAC).
   - `Plano & Poscosecha`, `Onboarding`, `Cluster Regional` (`REG-DAT-01`), `Simulador What-If`, `Temporadas por flor`, `RBAC 22 módulos` (`auth.py`), `2 sesiones web+apk`, `LAN QR` (`system/lan-info`).
   - Suite de pruebas (`tests/test_mipe_pro.py`, `test_plano_poscosecha.py`, `test_onboarding_plantillas.py`, `test_rbac_movil_apk.py`, `test_whatif_*`, etc.).
2. **Frontend (`frontend-angular/`):**
   - Arquitectura `UI-SHELL-01` & `UI-SHELL-02` (`gapPx = 12px`, `.global-err-banner` compacto) en `apex-shell.component.ts`, `styles.scss` y módulos.
   - Módulos nuevos y mejorados: `mipe-pro-panel`, `campo-suite`, `plano-poscosecha`, `onboarding-wizard`, `cluster-regional`, `simulador-whatif`, `movil-campo` (`MOV-UX-01/02`), `actas`, `balance-sop`, `capacidad-ocupacion`, `curvas`, `enraizamiento`, `mano-obra`, `pedido-mva`, `precision-calibracion`, `usuarios` (`USR-UI-01`), `command-palette`, `sprout-loader`, `more-menu`, `offline-campo-queue.service.ts`, `api-base.interceptor.ts`, `capacitor.config.ts`.

### Restricciones Obligatorias de Marca (NO Sobrescribir en `deploy/regional-planning`)
1. **Conservar intactos de `deploy/regional-planning`:**
   - `frontend-angular/src/styles/_tokens-apex-ibcs.scss` (paleta Navy-Cobalto).
   - `frontend-angular/src/app/shared/rp-logo/rp-logo.component.ts`.
   - `frontend-angular/src/app/features/login/login.component.ts` y `frontend-angular/src/assets/brand/regional-planning/login-bg.jpg`.
   - Cabecera/logo/footer de `Regional Planning` en `apex-shell.component.ts` e `index.html`.
   - `iniciar_servidor.bat` (enforcement de `deploy/regional-planning`) y `data/seeds/Pronosticador_AL.xlsx`.
   - No tocar `data/planeacion.db`, `data/siembra_activa.xlsx` ni `data/siembra_upload_meta.json`.
2. **Excluir archivos de marca TerraPlan/INGOR:**
   - No traer `assets/brand/terraplan/*`, `assets/brand/ingor/*`, `assets/ui/og-covers/terraplan-og.svg` ni `shared/terraplan-logo/*`.
3. **Adaptar textos literales `"TerraPlan"` en módulos nuevos a `"Regional Planning"`:**
   - `movil-campo.component.ts` (`TerraPlan Móvil` → `Regional Planning Móvil`).
   - `mipe-pro-panel.component.ts` (`TERRAPLAN ·` en etiquetas `100×50` → `REGIONAL PLANNING ·`).
   - `onboarding-wizard.component.ts` (`Plantilla_TerraPlan_*` → `Plantilla_RP_*`).
   - `capacitor.config.ts` (`appName`: `Regional Planning Campo`).

### Criterios de aceptación
- [ ] `pytest` en verde (sin regresiones funcionales).
- [ ] `python scripts/check_ui_consistency.py` en `OK`.
- [ ] `ng build --configuration production` con **0 errores y 0 advertencias**.
- [ ] Cero referencias visibles a `TerraPlan` o `INGOR` en la UI de `deploy/regional-planning`.
- [ ] `gapPx === 12px` y `docHasVScroll === false` en las vistas principales.


---

## `[FD-ALTA-01]` Alta completa e ingesta de la nueva finca `FD` (`Alstroemeria`) desde `Pronosticador_AL.xlsx`

- **Estado:** `Aprobado`
- **Prioridad:** `Alta`
- **Referencia técnica:** `docs/ANALISIS_PRONOSTICADOR_AL_FD.md`
- **Insumo fuente:** `origin/deploy/regional-planning:data/seeds/Pronosticador_AL.xlsx`

### Alcance Funcional
1. **Crear y parametrizar sede `FD` (`SedeConfig`):**
   - Código: `FD`, cultivo principal: `Alstroemeria`, `tipo_cultivo = "perenne"` (cultivo continuo, sin arranque total a semana 12).
   - Configurar parámetros de finca (DIVIPOLA/clima, densidad/productividad base y temporadas de `Alstroemeria`).
2. **Importar estructura física desde `52 SEM INFORME`:**
   - `11` bloques (`01`, `02`, `03`, `04`, `05`, `06`, `07`, `08`, `10`, `11`, `7B`) y **`698` camas** activas distribuidas en las **`61` combinaciones** `Bloque + Variedad`.
3. **Importar catálogo limpio de Variedades y Colores:**
   - Filtrar filas de totales/porcentajes de la hoja `Produccion` y registrar únicamente las variedades reales de `Alstroemeria` con sus códigos de color (`DP`, `GR`, `LV`, `OR`, `PK`, `PU`, `RD`, `WH`, `YW`).
4. **Ingestar histórico de producción y productividad (`Produccion` + `Prod Exp`):**
   - Cargar la serie semanal (`S202001` → `S202652`) para habilitar **Resumen Ejecutivo**, **Balance**, **Curvas Fenológicas**, **Precisión & Calibración (WAPE)** y **Simulador**.
5. **Ingestar Plan / Presupuesto (`Plantilla 52`):**
   - Consolidar las 91 semanas (`202640` → `202825`) por variedad/semana (sumando grados `Fancy`, `Select`, `Super Select`, `Standard`).
6. **Script / Herramienta reproducible (sin subir datos locales a Git):**
   - Proveer un script CLI limpio (ej. `scripts/seed_finca_fd.py` o endpoint de importación) que permita poblar `FD` en la BD local sin versionar `data/planeacion.db`.

### Criterios de aceptación
- [ ] Al seleccionar `FD` en el selector de fincas, **Resumen Ejecutivo**, **Capacidad & Ocupación** (`698` camas), **Balance Oferta vs. Plan**, **Curvas Fenológicas**, **Precisión & Calibración** y **Vista Regional** muestran datos reales de `Alstroemeria` sin errores `4xx`/`5xx` ni fallbacks de `CH`.
- [ ] `CH` mantiene intactos todos sus datos (`1.128` camas, siembras, MIPE Pro) sin contaminación cruzada.
- [ ] `pytest tests/test_multifinca_isolation.py tests/test_temporadas_flor_y_cerofallbacks.py` en verde.
- [ ] `python scripts/check_ui_consistency.py` en `OK` y `ng build --configuration production` con **0 errores y 0 advertencias**.

> **Hallazgo de Auditoría (2026-12-29):** Al ejecutar `scripts/seed_finca_fd.py` en local, creó `data/fincas/FD/planeacion.db` (`698` camas), pero **no registró `FD` en la tabla maestra `sedes_config` de `CH` (`data/planeacion.db`)**. Por eso `/api/sedes` y `/api/cluster/resumen` siguen mostrando solo `CH` y no permiten seleccionar `FD` en la UI. Corregir `seed_finca_fd.py` para registrar `FD` (`tipo_cultivo = 'perenne'`, `especie = 'Alstroemeria'`, `activa = 1`) en `sedes_config` del maestro (`CH`) y validar en `test_seed_finca_fd.py` que `/api/sedes` (con `Super Admin`) devuelva `FD`.


---

## `[FD-OFE-01]` Habilitar proyección de oferta continua (`perenne`) en `generar_forecast_3_tramos` (`mva_service.py`) para `FD` (`Alstroemeria`)

- **Estado:** `Aprobado`
- **Prioridad:** `Alta`
- **Módulo:** Backend S&OP (`app/services/mva_service.py`, consumido por `/balance-sop`, `/dashboard-sop` y `/cluster-regional`).

### Problema observado
En `FD` (`Alstroemeria`, `698` camas `EN_PRODUCCION` sembradas en `2025-01-06`), `generar_forecast_3_tramos(db)` devuelve `0` filas en el horizonte vigente (`202653–202752`), mostrando `Oferta de Cosecha = 0` en `/balance-sop` y `Oferta vs. Plan = 0,0%` en `/dashboard-sop`.

### Causa raíz técnica
1. A diferencia de `forecast_service.py` (que ya soporta `tipo_ciclo == "perenne"`), `generar_forecast_3_tramos` en `app/services/mva_service.py` solo proyecta lotes con lógica de **ciclo corto** (`f_ini = s.fecha_siembra + dia_ini`), ubicando la cosecha de `FD` en enero de 2025 (`S202503`).
2. `obtener_serie_clima_gdd` / catálogo GDD lanza `Aviso inicializando fenología GDD en mva_service: 'flor'` al procesar `Alstroemeria`.

### Solución esperada
1. En `generar_forecast_3_tramos` (`app/services/mva_service.py`), cuando la especie/sede tenga `tipo_ciclo == "perenne"` (ej. `Alstroemeria` en `FD`), proyectar la **oferta continua semanal** a lo largo de todo el horizonte vigente (`sems_t1 + sems_t2 + sems_t3`, 52+ semanas), reutilizando la lógica perenne de `forecast_service.py` (avance de ciclos hasta la ventana vigente + productividad semanal por variedad/`m²`, coherente con `Prod Exp` / `Produccion` de `Pronosticador_AL.xlsx`) sin afectar las fincas de ciclo corto (`CH`).
2. Corregir el `KeyError 'flor'` en el bloque GDD para que no emita warning ni falle al procesar especies perennes.
3. Agregar prueba unitaria en `tests/test_seed_finca_fd.py` verificando que `generar_forecast_3_tramos(db)` en `FD` produzca oferta no-cero en el horizonte vigente (`> 0` tallos/semana) y que `CH` no sufra regresiones.

### Criterios de aceptación
- [ ] En `FD`, `/balance-sop` y `/dashboard-sop` muestran **Oferta de Cosecha > 0** (coherente con las `698` camas / `40.527 m²` y productividad de `Alstroemeria`) y `Oferta vs. Plan` calculado.
- [ ] `CH` mantiene intacta su proyección de ciclo corto en 3 tramos (`pytest` completo sin regresiones en `mva_service` / `test_whatif_*` / `test_seed_finca_fd.py`).
- [ ] `python scripts/check_ui_consistency.py` en `OK` y `ng build --configuration production` con **0 errores y 0 advertencias**.


---

## `[CH-FEN-01]` Motor Fenológico No Lineal, `corte_luz` Real y *Heat Delay* en Crisantemo (`CH`)

- **Estado:** `Aprobado`
- **Prioridad:** `Alta`
- **Módulo:** Backend Fenología & S&OP (`app/services/fenologia_service.py`, `app/services/mva_service.py`, `app/models/models.py`)
- **Base académica:** `docs/investigacion_agronomica/01_CRISANTEMO_CHRYSANTHEMUM.md` y `CATALOGO_ARTICULOS_CIENTIFICOS.md` (`C1` Streck 2004, `C3` Cockshull & Kofranek 1994, `C4` Wang et al. 2008, `C5` Yamada et al. 2015).

### Problema observado
1. `app/services/fenologia_service.py` solo consulta `gdd_base` (lineal Base `10 °C`, default `4.35`) de `clima_diario_sede` e ignora `temp_max`, `temp_min` y `temp_media`, aunque `ClimaDiarioSede` ya los almacena.
2. Ante olas de calor (`> 28–30 °C`), el modelo lineal suma más GDD y predice cosecha más temprana (hasta `-5.0` días en `calcular_desplazamiento_gdd_lote`), cuando fisiológicamente el calor en las primeras 2–4 semanas de Día Corto (SD) provoca **Heat Delay** (retraso de inducción floral).
3. Existe desfase entre la proporción vegetativa usada en `calcular_requerimiento_gdd_variedades` (`0.62`) y `calcular_desplazamiento_gdd_lote` (`0.72` cuando `solo_fase_reproductiva=True`), en lugar de usar el `corte_luz` real de la variedad/lote.

### Solución esperada
1. **Frontera LD/SD por `corte_luz` real:** Usar `variedades.corte_luz` (o fecha real de apagón del lote si existe) para separar fase vegetativa (LD) de fase reproductiva (SD), unificando el fallback proporcional entre calibración histórica y proyección en vivo.
2. **Modelo térmico no lineal por cardinales (`C1`):** Implementar cálculo diario de avance térmico con función beta/cardinal usando `temp_max` y `temp_min` de `clima_diario_sede` ($T_{base} \approx 0\text{–}7\,^\circ\text{C}$, $T_{opt} \approx 18\text{–}22\,^\circ\text{C}$, $T_{max} \approx 30\text{–}35\,^\circ\text{C}$), manteniendo respaldo seguro si alguna fecha solo tiene `gdd_base`.
3. **Regla de *Heat Delay* en inducción floral (`C3`, `C4`, `C5`):** Detectar días con `temp_max >= 28 °C` (o noches cálidas por `temp_min`) dentro de la ventana crítica de las primeras `14–28` días de SD (`corte_luz` + 2–4 sem); en esa ventana, penalizar con **atraso** térmico en lugar de adelanto y exponer bandera de alerta para Camas Piloto / Precisión.
4. **Validación WAPE (backtesting):** Agregar script/test que compare el WAPE en `CH` antes vs. después del ajuste y verificar que no haya regresiones.

### Criterios de aceptación
- [ ] `fenologia_service.py` consume `temp_max` y `temp_min` de `clima_diario_sede`, aplica curva no lineal por cardinales y respeta `corte_luz` real sin discrepancia `0.62` vs `0.72`.
- [ ] En semanas con `temp_max >= 28 °C` durante inducción SD, el lote no se adelanta falsamente y refleja penalización/alerta de *Heat Delay*.
- [ ] `pytest` completo en verde (incluyendo pruebas unitarias nuevas para curva cardinal, `corte_luz` y *Heat Delay*).


---

## `[CH-CAL-01]` Indicadores Agronómicos de Radiación (DLI) y Amplitud Térmica (DIF) para Calidad y Altura (`CH`)

- **Estado:** `Aprobado`
- **Prioridad:** `Media`
- **Módulo:** Backend Agroclimático & Inteligencia (`app/services/clima_service.py`, `app/services/fenologia_service.py`, `precision-calibracion` / `campo-suite`)
- **Base académica:** `docs/investigacion_agronomica/01_CRISANTEMO_CHRYSANTHEMUM.md` y `CATALOGO_ARTICULOS_CIENTIFICOS.md` (`C2` Lee & Heuvelink 2003).

### Problema observado
`ClimaDiarioSede` ya almacena `radiacion_mj` y `amplitud_termica`, pero la suite no los traduce en indicadores operativos de calidad de tallo, riesgo de bajo peso o control de elongación.

### Solución esperada
1. **Índice DLI / Relación Fototérmica (`C2`):** Calcular la radiación acumulada (`radiacion_mj` convertida a DLI estimado) por lote en las últimas 4–5 semanas previas a cosecha y cruzarla con temperatura media para generar un indicador de **riesgo de calibre / bajo peso de tallo** (sin alterar la oferta base salvo que se habilite ajuste explícito).
2. **Índice DIF (`temp_max - temp_min` / `amplitud_termica`):** Monitorear la amplitud térmica durante las primeras 3–4 semanas de SD (elongación rápida) y emitir alerta preventiva cuando supere el umbral configurado (guía para manejo de cortinas o reguladores de crecimiento).
3. **Visualización limpia:** Mostrar ambos indicadores en **Precisión & Calibración** (o pestaña de telemetría climática) y **Operación & Campo** respetando `gapPx === 12px` y `docHasVScroll === false`.

### Criterios de aceptación
- [ ] Endpoint/servicio calcula DLI acumulado y alerta DIF usando `radiacion_mj`, `temp_max`, `temp_min` y `amplitud_termica` reales de `clima_diario_sede`.
- [ ] La UI muestra los indicadores de riesgo de calibre (DLI) y elongación (DIF) sin desbordamientos ni scroll parásito (`gapPx === 12px`, `docHasVScroll === false`).
- [ ] `pytest` en verde, `python scripts/check_ui_consistency.py` en `OK` y `ng build --configuration production` con **0 errores y 0 advertencias**.


---

## `[MOV-PIL-01]` Replicar lógica operativa de PowerApps `GestionPilotos` en `/movil` y APK Android (`CH`)

- **Estado:** `Aprobado`
- **Prioridad:** `Alta`
- **Módulo:** Móvil / Campo (`frontend-angular/src/app/features/movil-campo/movil-campo.component.ts`, `offline-campo-queue.service.ts`, `api/routers/campo_router.py`, `app/services/piloto_service.py`, `app/services/curvas_service.py`)
- **Referencia fuente:** `docs/RELEVAMIENTO_POWERAPPS_GESTION_PILOTOS.md` y fuentes PowerFx YAML (`origin/deploy/regional-planning:laboratorio/powerapps_gestion_pilotos/Src/*.pa.yaml`, commit `792c6fe`).

### Problema observado
El módulo `/movil` actual (`Camas Piloto`) solo captura un conteo simple (`tallos_cosechados`, `tallos_descarte`), pero le faltan los flujos clave de campo validados en la app legada `GestionPilotos`:
1. Gestión completa del ciclo de cada cama piloto (crear, editar `FechaDesbotone` y `FechaInicioProduccion`, finalizar ciclo y eliminar con confirmación en cascada).
2. Captura de cosecha por **Número de Corte (`Corte 1..15`)** con acumulador de **Baldes × Ramos × Tallos** (`colConteosCama` → `TotalFila = Valdes * Ramos * Tallos`), bloqueo contra doble registro de un mismo número de corte y visualización del último corte registrado.
3. Registro inmediato de **Pérdidas por Causa** vinculadas al ciclo activo (`P_Causas`).
4. Autenticación ágil en campo con **Usuario + PIN numérico** (complementaria al login JWT actual).

### Solución esperada
1. **Backend (`api/routers/campo_router.py`, `app/models/models.py`, `app/services/piloto_service.py`):**
   - Habilitar CRUD de ciclos piloto activos/terminados para `/movil`:
     - Crear ciclo (`producto`, `bloque`, `cama`, `lado`, `variedad`, `fecha_siembra`, `numero_plantas`, `densidad_siembra` default `87`, `estado = 'Activo'`).
     - Editar ciclo (especialmente `fecha_desbotone` y `fecha_inicio_produccion`, además de bloque/cama/lado/variedad/plantas/densidad).
     - Finalizar ciclo (`estado = 'Terminado'`) e integrar automáticamente sus fechas fenológicas y `Corte 1..15` hacia `historico_curvas` / `ciclos_piloto` (invalidando cachés de curvas/fenología/M02).
     - Eliminar ciclo en cascada (cortes + pérdidas + ciclo).
   - Habilitar endpoints de **Cortes por ciclo** (`numero_corte` 1..15, detalle opcional de baldes/ramos/tallos, `total_corte`, validación anti-duplicado de `numero_corte` en el mismo ciclo) y **Pérdidas por causa** (`causa`, `cantidad`, eliminar registro), usando catálogos reales de causas/variedades/bloques de la sede.
   - Soportar validación opcional por **PIN numérico corto** de operario autorizado en `/api/auth/` o `/api/campo/movil-pin` (manteniendo RBAC estricto y compatibilidad con JWT).
2. **Frontend `/movil` y cola offline (`movil-campo.component.ts`, `offline-campo-queue.service.ts`):**
   - En la pestaña **Camas Piloto** de `/movil`:
     - Buscador instantáneo por `Bloque`, `Cama` o `Variedad` sobre ciclos `Activo`.
     - Tarjetas por ciclo con acciones claras: **Crear (`+`)**, **Editar** (incluyendo `Fecha Desbotone` y `Fecha Inicio Producción`), **Cortes**, **Pérdidas**, **Finalizar** (modal confirmación) y **Eliminar** (modal confirmación en cascada).
     - Pantalla/drawer de **Registro de Cortes** replicando `P_Cortes`: muestra contexto (`Bloque · Cama · Lado`), `Último Corte Registrado`, selector `Número de Corte` (excluyendo cortes ya guardados y bloqueado si hay conteo parcial iniciado), selectores `Baldes × Ramos × Tallos`, acumulador temporal (`V | R | T = subtotal` con opción de quitar fila) y botón **"Guardar Corte"** visible cuando el acumulado `> 0`.
     - Pantalla/drawer de **Registro de Pérdidas** replicando `P_Causas`: selector de causa + cantidad `> 0`, listado de pérdidas del ciclo y eliminar fila.
   - Mantener soporte offline-first (`offline-campo-queue.service.ts`) para guardar cortes/pérdidas sin conexión y sincronizar al reconectar.
3. **APK Android (`frontend-angular/android/`):**
   - Verificar que `npx cap sync android` y la compilación/configuración Android (`docs/ANDROID_APK_BUILD.md`) queden al día sin errores para empaquetar la nueva versión de `/movil`.

### Criterios de aceptación
- [ ] En `/movil` (`Camas Piloto`), un operario puede crear un ciclo (densidad default `87`), editar `Fecha Desbotone` y `Fecha Inicio Producción`, registrar cortes con acumulador `Baldes × Ramos × Tallos` (sin duplicar `NumeroCorte`), registrar pérdidas por causa, finalizar ciclo (`Terminado`) y eliminar en cascada con confirmación.
- [ ] Al finalizar o actualizar fechas/cortes de un ciclo piloto, `historico_curvas` / `ciclos_piloto` refleja la actualización para calibración fenológica y WAPE de `CH`.
- [ ] Funciona en cola offline y sincroniza al reconectar (`offline-campo-queue.service.ts`).
- [ ] `pytest` completo para campo/móvil/pilotos en verde, `python scripts/check_ui_consistency.py` en `OK` y `ng build --configuration production` con **0 errores y 0 advertencias** (y `npx cap sync android` exitoso).


---

## `[PIL-SYNC-01]` Selección Estadística Automática de Camas Piloto (Neyman + WAPE/Dispersión por Bloque) y Asignación Directa a `/movil` (`CH`)

- **Estado:** `Aprobado`
- **Prioridad:** `Alta`
- **Módulos:** `api/routers/m01_m03_router.py` (`_generar_plano_camas_piloto`), `app/models/config_models.py`, `app/services/piloto_service.py`, `api/routers/campo_router.py`, `frontend-angular/src/app/features/precision-calibracion/precision-calibracion.component.ts` y `frontend-angular/src/app/features/movil-campo/movil-campo.component.ts`

### Problema observado
1. `_generar_plano_camas_piloto` usa reglas fijas (`×2` Top 5 WAPE, `×1` resto) sin tope operativo (`~55` camas en `CH`) ni ponderación por impacto real en volumen (`WAPE × Volumen`), y ordena bloques solo por cantidad de candidatos sin considerar la dispersión histórica real por `(Variedad, Bloque)`.
2. El Plano de Camas Piloto en **Precisión & Calibración** está desconectado de `/movil`: en el celular aparecen los ciclos libres de `ciclos_piloto` (`230` registros) y queda a criterio del operario qué cama crear o evaluar.

### Solución esperada
1. **Parametrización de Capacidad de Muestreo (configurable en Precisión & Calibración / Gobernanza):**
   - `piloto_max_camas_activas` (default ej. `24` camas simultáneas).
   - `piloto_max_camas_bloque` (default ej. `8` camas por bloque).
   - `piloto_pct_ocupacion_min_bloque` (default `90.0%`) y `piloto_dias_separacion_bloques` (default `21` días).
2. **Algoritmo Estadístico Automático (Neyman Acotado + Dispersión por `(Variedad, Bloque)` + Rotación 80/20):**
   - **Peso por Variedad ($I_v$):** calcular impacto real `Volumen_v * WAPE_v * (1 + 0.15 * semanas_sin_piloto)` (y bono mínimo para variedades sin historia), usando un **80%** del cupo `piloto_max_camas_activas` para alto impacto y **20%** rotativo para refrescar variedades estables o con más semanas sin muestreo.
   - **Selección inteligente de Bloque por `(Variedad, Bloque)`:** dentro de cada variedad, puntuar los bloques aptos (`>= 90%` ocupación y sin cruce de `< 21` días) usando la **dispersión real en `historico_curvas` / `ciclos_piloto`** (`std(dias_a_inicio_corte)` y `std(aprov)` por `(variedad, bloque)` + tiempo sin piloto en ese bloque, con respaldo jerárquico a nivel variedad si el bloque tiene `< 2` ciclos).
   - **Respeto estricto de topes:** nunca exceder `piloto_max_camas_activas` ni `piloto_max_camas_bloque`.
3. **Sincronización directa Plano Oficial → `/movil` y APK:**
   - Agregar acción **"Asignar / Publicar a `/movil`"** en **Precisión & Calibración → Foco de Camas Piloto** (endpoint `POST /api/m02/plano-piloto/publicar`) que cree/active esas camas exactas en `ciclos_piloto` (marcando `origen_captura = 'PLANO_OFICIAL'`) sin duplicar ciclos ya activos para la misma ubicación/siembra.
   - En `/movil` (`Camas Piloto`), mostrar por defecto el filtro/sección **"Asignadas (Plano Oficial)"** ordenada por bloque/nave/cama para que el operario capture directamente Desbotone, Inicio, Cortes (`Baldes × Ramos × Tallos`) y Pérdidas sin criterio subjetivo. (Mantener `+ Nuevo` como excepción controlada.)

### Criterios de aceptación
- [ ] El Plano de Camas Piloto respeta estrictamente `piloto_max_camas_activas` y `piloto_max_camas_bloque`, priorizando por impacto `WAPE × Volumen` y dispersión histórica `(Variedad, Bloque)`.
- [ ] Al publicar el plano (`POST /api/m02/plano-piloto/publicar`), las camas asignadas aparecen automáticamente en `/movil` (`Camas Piloto`) listas para captura operativa.
- [ ] `pytest` (incluyendo pruebas nuevas para topes de capacidad, prioridad por bloque y publicación a `/movil`) en verde, `python scripts/check_ui_consistency.py` en `OK` y `ng build --configuration production` con **0 errores y 0 advertencias**.

> **Hallazgo de Auditoría en vivo (2026-12-29):** Backend (`GET /api/m02/plano-piloto` → `24` camas en `4` bloques, máx `8`/bloque) y filtro en `/movil` (`Asignadas (Plano Oficial)`) funcionan correctamente. **Falta corregir en UI (`precision-calibracion.component.ts`):** dentro de `@else if (tab() === 'foco')` (`Foco de Camas Piloto (WAPE)`), no está renderizada la tarjeta/controles de **Plano de Camas Piloto** ni los botones visibles **"Previsualizar"**, **"Re-sortear"** y **"Publicar a `/movil`"** (`Publicar a /movil` quedó únicamente dentro del modal `@if (planoPreview() && planoPiloto())` en la línea `335`, sin botón visible para abrirlo). Agregar la tarjeta/barra de acciones de **Plano de Camas Piloto** en la pestaña `foco` manteniendo `gapPx === 12px` y `docHasVScroll === false`.


---

## `[PIL-AUTO-01]` Automatización Semanal del Plano Piloto (`-7 días` pre-cosecha), Auto-Cierre de Cupos, Semáforo Web y Login PIN (`/movil`)

- **Estado:** `Aprobado`
- **Prioridad:** `Alta`
- **Módulos:** `api/routers/m01_m03_router.py`, `api/routers/campo_router.py`, `app/services/piloto_service.py`, `frontend-angular/src/app/features/precision-calibracion/precision-calibracion.component.ts`, `frontend-angular/src/app/features/movil-campo/movil-campo.component.ts`, `frontend-angular/src/app/features/login/login.component.ts`

### Problema observado
1. Actualmente la publicación del Plano Oficial a `/movil` requiere clic manual cada semana y no filtra por ventana de cercanía a cosecha (`-7 días`), pudiendo asignar camas recién sembradas a las que aún les faltan varias semanas para abrir corte.
2. Las camas piloto asignadas que ya completaron su cosecha siguen activas hasta que alguien las finalice manualmente, bloqueando los cupos (`24` camas) de las semanas siguientes.
3. Falta un indicador en web de cumplimiento de captura de la muestra asignada y falta el acceso visual por **PIN numérico** en `/login` (el endpoint backend en `auth_router.py` ya existe).

### Solución esperada
1. **Ventana `-7 días` Pre-Cosecha (y Desbotone) en `_generar_plano_camas_piloto`:**
   - Priorizar/filtrar candidatas que estén entrando a su ventana operativa: `fecha_inicio_produccion_est - 7 días <= hoy` (para capturar a tiempo incluso si el lote se adelanta) o en ventana de desbotone (`fecha_desbotone_est - 7 días <= hoy`), clasificando la etapa (`POR_DESBOTONAR` / `PRE_COSECHA`).
   - Si no hubiera suficientes candidatas en `-7 días` para cubrir el cupo configurado, completar ordenadamente con las más próximas a corte.
2. **Trigger Automático Semanal (Cero Clics):**
   - Auto-publicación idempotente por semana ISO: al consultar `GET /api/campo/piloto/ciclos?origen=PLANO_OFICIAL` (cuando el operario abre `/movil`), al cargar siembras o mediante verificación semanal en el servidor, si la semana ISO actual aún no tiene plano oficial publicado, ejecutar automáticamente `publicar_plano_piloto_a_movil` respetando los topes (`24` / `8` por bloque).
   - Mantener el botón manual **"Publicar a `/movil`"** para forzar actualización inmediata si el planner re-sortea.
3. **Auto-Cierre Inteligente y Reemplazo:**
   - En `piloto_service.py`, cerrar automáticamente (`estado = 'Terminado'`) ciclos `PLANO_OFICIAL` que ya superaron su ventana máxima post-inicio (ej. `>= 28 días` desde `fecha_inicio_produccion` o ciclos cuya siembra fue erradicada) para liberar cupo real de las `24` camas activas.
4. **Semáforo de Cumplimiento en Web (`/precision-calibracion`):**
   - Mostrar en la tarjeta **Plano de Camas Piloto** el avance real de captura de la muestra vigente (ej. `Capturadas: X / 24 (Y%)`) con detalle de cuántas tienen Desbotone, Inicio o Cortes registrados.
5. **Acceso Rápido por PIN en `/login` y Filtro de Etapa en `/movil`:**
   - En `login.component.ts`, agregar modo/pestaña **"Ingreso Operario (PIN)"** conectada al endpoint de PIN existente en `auth_router.py`.
   - En `movil-campo.component.ts`, mostrar la etiqueta de etapa (`Pre-Cosecha` / `Desbotone`) y soporte para abrir directamente una cama al escanear su QR (`BLOQUE|CAMA`).

### Criterios de aceptación
- [ ] Al abrir `/movil` en una semana ISO sin plano publicado, el backend publica automáticamente el plano vigente (`<= 24` camas, `<= 8`/bloque) priorizando camas a `-7 días` de inicio de producción.
- [ ] Ciclos `PLANO_OFICIAL` vencidos (`>= 28 días` post-inicio o erradicados) se cierran automáticamente liberando cupos.
- [ ] `/precision-calibracion` muestra el semáforo de cumplimiento (`X / 24`) sin romper `gapPx === 12px` ni `docHasVScroll === false`.
- [ ] `/login` incluye acceso visual con **Usuario + PIN** funcional para operarios.
- [ ] `pytest` en verde (con pruebas para auto-publicación semanal, ventana `-7 días` y auto-cierre), `python scripts/check_ui_consistency.py` en `OK`, `ng build --configuration production` con **0 errores y 0 advertencias** y `npx cap sync android` exitoso.


---

## `[MOV-BOR-01]` Borradores Persistentes por Cama y Blindaje "A Prueba de Errores" (Poka-Yoke) en `/movil` y APK

- **Estado:** `Aprobado`
- **Prioridad:** `Alta`
- **Módulos:** `frontend-angular/src/app/features/movil-campo/movil-campo.component.ts`, `app/services/piloto_service.py`

### Problema observado
En `movil-campo.component.ts` (`abrirCortesCiclo`), al cambiar de una cama a otra o salir sin pulsar `Guardar Corte`, se ejecuta `colConteosCama.set([])`, perdiendo los conteos parciales (`Baldes × Ramos × Tallos`) acumulados. Además, en operación de campo con guantes y poca señal, faltan candados preventivos contra errores humanos frecuentes.

### Solución esperada (Blindaje Poka-Yoke)
1. **Borradores persistentes por `ciclo_id` en `localStorage`:**
   - Persistir `{ numero_corte, conteos }` bajo clave por `ciclo_id` (ej. `terraplan_piloto_borradores_corte`).
   - Al salir a otra cama, cambiar de pestaña o reabrir la app, al volver a la cama se restauran automáticamente sus filas parciales y el `numero_corte` bloqueado.
   - Mostrar en la tarjeta de la cama un badge visible cuando tenga borrador pendiente (ej. `Borrador C1 · 200 tallos`). Solo se limpia el borrador de esa cama al guardar exitosamente (online u offline) o al vaciar manualmente sus filas.
2. **Candado al Finalizar con borrador pendiente:**
   - Si el usuario intenta **Finalizar** un ciclo que tiene un borrador de corte sin guardar, advertir explícitamente en el modal de confirmación para evitar perder ese último corte.
3. **Validación anti-dedazo en conteos y pérdidas:**
   - Rechazar valores `<= 0` o no enteros en `Baldes`, `Ramos`, `Tallos` y `Pérdidas`.
   - Pedir confirmación explícita (o advertencia clara antes de guardar) si una fila/corte supera umbrales atípicos (ej. `Baldes > 50`, `Ramos > 50`, `Tallos > 100`, o total del corte `> 2 × numero_plantas` del ciclo, o `perdida > numero_plantas`).
4. **Coherencia de fechas fenológicas (Frontend + Backend `piloto_service.py`):**
   - Impedir guardar `fecha_desbotone < fecha_siembra`, `fecha_inicio_produccion < fecha_siembra`, o `fecha_inicio_produccion < fecha_desbotone` cuando ambas existen, con mensaje claro en español.
5. **Visibilidad de cola Offline:**
   - Mostrar indicador claro cuando existan envíos en cola (`N pendientes por sincronizar`) y botón manual **"Sincronizar ahora"** al tener red.
6. **Auto-llenado de `Fecha Inicio Prod.` al registrar `Corte 1` (`piloto_service.py`):**
   - Al registrar `Corte 1` (`numero_corte == 1`), si `ciclo.fecha_inicio_produccion` está vacía, poblarla automáticamente con `fecha_registro` de ese primer corte, recalcular `dias_a_inicio_corte` y sincronizar con `historico_curvas` (manteniendo el campo editable en `Editar` si se requiere corregir manualmente).

### Criterios de aceptación
- [ ] Agregar conteos en Cama A sin guardar, abrir Cama B y volver a Cama A conserva intactos los conteos y `numero_corte` de Cama A (incluso tras recargar la página).
- [ ] Fechas imposibles (`inicio < siembra` o `inicio < desbotone`) son rechazadas tanto en UI como en backend (`400/422`).
- [ ] Intentar finalizar un ciclo con borrador pendiente muestra advertencia; valores extremos (`> 2 × plantas`) piden confirmación.
- [ ] `pytest` (incluyendo pruebas de fechas inválidas en `test_movil_pilotos_crud.py`), `python scripts/check_ui_consistency.py` en `OK`, `ng build --configuration production` con **0 errores y 0 advertencias** y `npx cap sync android` exitoso.

> **Hallazgo de Auditoría (2026-12-29):** Los puntos 1–5 (`21cb0bf`: borradores en `localStorage`, candado al finalizar, topes anti-dedazo, fechas fenológicas y cola offline; `7 passed`, `check_ui_consistency.py` `OK`) quedaron bien. **Falta agregar para cerrar el ticket:**
> 1. **Campo `Fecha del Corte` (`fecha_registro`)** en la vista de **Cortes** de `movil-campo.component.ts` (por defecto hoy, editable hacia atrás `>= fecha_siembra` y `<= hoy`, enviando `fecha_registro` en el payload — el backend `piloto_service.py` ya lo soporta) para poder digitar producción anotada de días o semanas pasadas.
> 2. **Auto-llenado de `fecha_inicio_produccion` al registrar `Corte 1`** (punto 6): cuando `numero_corte == 1` y `ciclo.fecha_inicio_produccion` esté vacía, poblarla automáticamente con `fecha_registro` de ese `Corte 1` (recalculando `dias_a_inicio_corte` y sincronizando `historico_curvas`).


---

## `[MOV-UX-03]` Bloqueo de Datos Base en Camas del Plano Oficial y Campo de Observaciones / Novedades de Campo (`/movil`)

- **Estado:** `Aprobado`
- **Prioridad:** `Alta`
- **Módulos:** `app/models/models.py`, `app/core/database.py`, `app/services/piloto_service.py`, `frontend-angular/src/app/features/movil-campo/movil-campo.component.ts`

### Problema observado
En `Editar Ciclo` de `/movil` (`movil-campo.component.ts`), cuando una cama proviene del **Plano Oficial** (`origen_captura === 'PLANO_OFICIAL'`), todos los campos maestros (`Bloque`, `Cama`, `Lado`, `Variedad`, `Fecha Siembra`, `Núm. Plantas`, `Densidad`) siguen siendo editables para cualquier operario, lo cual es redundante y riesgoso frente a errores de dedo. Además, no existe un espacio estructurado para que el operario reporte discrepancias reales en campo (ej. variedad mal reportada en plano, fecha de siembra no coincide, resiembra parcial).

### Solución esperada
1. **Solo lectura de datos maestros para camas `PLANO_OFICIAL`:**
   - En `Editar Ciclo` de `/movil`, si `origen_captura === 'PLANO_OFICIAL'` y el usuario no es `Super Admin` / `Planner`, mostrar `Bloque`, `Cama`, `Lado`, `Variedad`, `Fecha Siembra`, `Núm. Plantas` y `Densidad` como **resumen compacto de solo lectura** (bloqueados), dejando editables únicamente **`Fecha Desbotone`**, **`Fecha Inicio Prod.`** y **`Observaciones / Novedades`**.
   - Si el usuario es `Super Admin` / `Planner` (o es una cama creada manualmente), mantener opción de editar/corregir los datos maestros si hubo error en el plano.
2. **Campo `Observaciones / Novedades de Campo` (Backend + Frontend):**
   - Agregar columna `observaciones` (`TEXT`, nullable) a `ciclos_piloto` (`CicloPiloto` en `models.py` + migración `ALTER TABLE` idempotente en `database.py`), soportada en `editar_ciclo_piloto_movil`, `crear_ciclo_piloto_movil` y serializada en `_serialize_ciclo_piloto`.
   - En `/movil` (`Editar Ciclo` y opcionalmente acceso rápido desde `Cortes`), incluir selector de novedad rápida (chips/opciones sugeridas: *"Variedad no coincide"*, *"Fecha siembra no coincide"*, *"Plantas incompletas / resiembra"*, *"Otra novedad"*) + caja de texto libre `Observaciones`.
   - Mostrar un badge discreto `"Con novedad"` en la tarjeta del ciclo en `/movil` (y en el listado/cumplimiento de **Precisión & Calibración** si tiene observaciones) para que Oficina/Planeación corrija el plano maestro.

### Criterios de aceptación
- [ ] En una cama `PLANO_OFICIAL`, un operario ve los datos maestros bloqueados en solo lectura y puede capturar `Fecha Desbotone`, `Fecha Inicio Prod.` y `Observaciones / Novedades`.
- [ ] Las observaciones persisten en SQLite (`ciclos_piloto.observaciones`) y se muestran en la tarjeta del ciclo.
- [ ] `pytest` en verde (incluyendo prueba de `observaciones` en `test_movil_pilotos_crud.py`), `python scripts/check_ui_consistency.py` en `OK`, `ng build --configuration production` con **0 errores y 0 advertencias** y `npx cap sync android` exitoso.


---

## `[MOV-UX-04]` Alinear Tarjetas de `/movil` (Sin Espacios Vacíos) y Limpiar Badge `"Con novedad"` al Vaciar Observaciones

- **Estado:** `Aprobado`
- **Prioridad:** `Alta`
- **Módulos:** `frontend-angular/src/app/features/movil-campo/movil-campo.component.ts`, `app/services/piloto_service.py`

### Problema observado
1. En `/movil` (`Camas Piloto`), las tarjetas de cada cama (`B01 · C44 · Lado A — Allstar`, metadatos y fila de botones) aparecen centradas dejando grandes espacios vacíos a izquierda y derecha, y el campo `QR: terraplan://cama?b=...` queda a medio ancho.
2. En `editar_ciclo_piloto_movil` (`app/services/piloto_service.py`), cuando el usuario borra el texto de `observaciones` (`""`) y guarda, el backend no limpia `ciclo.observaciones = None`, dejando pegado el badge `"Con novedad"`.

### Solución esperada
1. **Layout limpio y sin huecos vacíos en `movil-campo.component.ts`:**
   - Alinear el contenido de las tarjetas de ciclo a la **izquierda** (en escritorio `>= 900px`: info y badges a la izquierda, grupo de botones `Cortes · Pérdidas · Editar · Finalizar · Eliminar` alineado a la derecha usando `justify-content: space-between; align-items: center;`; en móvil: apilado alineado a la izquierda al 100% del ancho).
   - Ajustar el input `QR: terraplan://cama?b=...` para que ocupe el ancho completo de su fila/columna sin quedar recortado a la mitad.
2. **Limpiar `observaciones` al guardar vacío (`app/services/piloto_service.py`):**
   - En `editar_ciclo_piloto_movil`, si `"observaciones" in payload`, asignar `ciclo.observaciones = str(payload.get("observaciones") or "").strip() or None` (y verificar en `test_movil_pilotos_crud.py` que al enviar `observaciones: ""` el campo vuelva a `None` y desaparezca el badge `"Con novedad"`).

### Criterios de aceptación
- [ ] En `/movil`, las tarjetas de cama aprovechan el ancho completo sin centrado ni huecos vacíos laterales, y el input QR ocupa el ancho completo de su fila.
- [ ] Al borrar el texto de `observaciones` y guardar, el badge `"Con novedad"` desaparece inmediatamente.
- [ ] `pytest` en verde, `python scripts/check_ui_consistency.py` en `OK`, `ng build --configuration production` con **0 errores y 0 advertencias** y `npx cap sync android` exitoso.


---

## `[MOV-UX-05]` Botones con Íconos SVG, Densidad Real (`Plantas / Área`) y Lenguaje Simple en `/movil`

- **Estado:** `Aprobado`
- **Prioridad:** `Alta`
- **Módulos:** `frontend-angular/src/app/features/movil-campo/movil-campo.component.ts`, `app/services/piloto_service.py`

### Problema observado
1. La fila de 5 botones de texto (`Cortes`, `Pérdidas`, `Editar`, `Finalizar`, `Eliminar`) ocupa demasiado ancho en cada tarjeta de `/movil`.
2. Al publicar camas del **Plano Oficial** (`piloto_service.py` líneas `768`, `1012`, `1243`), `densidad_siembra` está quemada en `87.0` en lugar de calcularse como **`plantas_sembradas / área_neta_cama_m²`** (ej. `5.088 / 36 = 141,3 pl/m²`).
3. Las píldoras de etapa y origen usan términos poco claros para campo (`"Desarrollo"`, `"Desbotone"`, `"Pre-Cosecha"`, `"Oficial"`).

### Solución esperada
1. **Botones de ícono SVG en tarjetas (`movil-campo.component.ts`):**
   - Reemplazar los botones de texto por íconos SVG limpios (tamaño táctil `>= 36×36px`, con `title` y `aria-label`):
     - **Desbotone** (ícono SVG de brote/flor, `title="Registrar Desbotone"`): abre una vista/modal rápido de **un solo paso** para registrar `Fecha de Desbotone` (default hoy, editable `>= fecha_siembra` y `<= hoy`) y opcionalmente `Observaciones`, de modo que aunque se deshabilite la edición completa (`Editar`) para operarios en camas `PLANO_OFICIAL`, el operario pueda capturar el desbotone directo con 1 toque.
     - **Cortes** (tijeras verde, `title="Cortes"`), **Pérdidas** (alerta, `title="Pérdidas"`), **Editar** (lápiz, visible solo para `Super Admin`/`Planner` o camas manuales, `title="Editar / Corregir"`), **Finalizar** (check, `title="Finalizar ciclo"`) y **Eliminar** (papelera rojo, `title="Eliminar ciclo"`).
2. **Cálculo real de `densidad_siembra = round(plantas / area_m2, 1)` (`app/services/piloto_service.py`):**
   - Al publicar o sincronizar camas del **Plano Oficial**, calcular la densidad real dividiendo `numero_plantas` entre el área neta de la cama (`ubicaciones.area_neta_m2` o `sedes_config.area_neta_cama_m2`, default `36.0 m²` y fallback `87.0` solo si `plantas <= 0` o `area <= 0`). En `Editar` / `Crear` manual, recalcular sugerencia de densidad automáticamente al cambiar plantas si no fue editada manualmente.
3. **Lenguaje simple de campo (`movil-campo.component.ts`):**
   - Etapas en `etapaCiclo()`: **`Crecimiento`** (antes `Desarrollo`), **`Por Desbotonar`** (antes `Desbotone`), **`Lista para Corte`** (antes `Pre-Cosecha`) y **`En Cosecha`**.
   - Badge de origen: **`Asignada`** (antes `Oficial`) y **`Con Observación`** (antes `Con novedad`).

### Criterios de aceptación
- [ ] Los 5 botones de acción en las tarjetas de `Camas Piloto` muestran íconos SVG nítidos y alineados (`>= 36px` táctiles) con `title` y `aria-label`.
- [ ] La densidad de las camas `PLANO_OFICIAL` refleja `plantas / area_m2` (verificado en prueba unitaria de `piloto_service.py`).
- [ ] La UI usa lenguaje simple (`Crecimiento`, `Por Desbotonar`, `Lista para Corte`, `En Cosecha`, `Asignada`, `Con Observación`).
- [ ] `pytest` en verde, `python scripts/check_ui_consistency.py` en `OK`, `ng build --configuration production` con **0 errores y 0 advertencias** y `npx cap sync android` exitoso.


---

## `[PIL-FIL-01]` Filtro Estricto de Ventana Accionable en Plano Piloto (Sin Relleno de Camas en `Crecimiento`)

- **Estado:** `Aprobado`
- **Prioridad:** `Alta`
- **Módulos:** `api/routers/m01_m03_router.py` (`_generar_plano_camas_piloto`), `tests/test_pil_sync_plano_oficial.py`

### Problema observado
En `_generar_plano_camas_piloto` (`api/routers/m01_m03_router.py` líneas `1026-1030`), cuando una variedad/bloque no tiene camas en ventana (`PRE_COSECHA` o `POR_DESBOTONAR`), el código hace fallback al pool completo e incluye camas recién sembradas (`PROXIMA`, ej. `11` días de sembrada, a `43–64` días de corte) solo para llenar el tope de `24`. Además, valores anómalos bajos en `dias_desb_var` pueden clasificar camas de `10` días como `POR_DESBOTONAR`.

### Solución esperada
1. **Sanidad de `dias_desb`:** exigir que `dias_desb >= 28` días (si el promedio histórico en `dias_desb_var` es `< 28` o nulo, usar `max(28, int(round(dias_corte * 0.62)))`).
2. **Filtro estricto de ventana accionable (`prioridad_ventana <= 1`):**
   - Solo seleccionar candidatas en **`PRE_COSECHA`** (`dt_corte - 7 días <= hoy`) o **`POR_DESBOTONAR`** (`dt_desb - 7 días <= hoy`, con `dias_desb >= 28`).
   - **Eliminar el fallback a camas `PROXIMA` (`Crecimiento`)**: si `pool_ventana` está vacío para una variedad/bloque, **no** incluir camas recién sembradas de `11` días. Si en la semana hay menos de `24` camas en ventana real, retornar únicamente esas (`<= 24`), nunca relleno temprano.
   - *(En `publicar_plano_piloto_a_movil` / `asegurar_plano_oficial_semana_actual`, limpiar/no arrastrar ciclos `PLANO_OFICIAL` recién creados sin capturas que no cumplan la ventana accionable, o actualizar la publicación vigente.)*

### Criterios de aceptación
- [ ] Ninguna cama con `< 28` días desde siembra (o en etapa `PROXIMA`/`Crecimiento`) aparece en el Plano Oficial ni en `Asignadas (Plano Oficial)` de `/movil`.
- [ ] `pytest tests/test_pil_sync_plano_oficial.py tests/test_movil_pilotos_crud.py` en verde (incluyendo test que verifique que camas con `11` días no entran al plano), `python scripts/check_ui_consistency.py` en `OK` y `ng build --configuration production` con **0 errores y 0 advertencias**.


---

## `[RP-SYNC-02]` Sincronización del Cierre de Crisantemo (`CH`) y `/movil` hacia `deploy/regional-planning` + Compilación `.apk` Android (Paso 3)

- **Estado:** `Aprobado`
- **Prioridad:** `Alta`
- **Rama destino:** `deploy/regional-planning` (desde `staging/terraplan`)
- **Referencia de marca:** `docs/FLUJO_RAMAS_Y_MARCA.md` y `docs/ANDROID_APK_BUILD.md`

### Alcance Funcional
1. **Sincronizar hacia `deploy/regional-planning` todas las mejoras aprobadas de `CH` y `/movil`:**
   - Motor fenológico cardinal no lineal, `corte_luz` real y *Heat Delay* (`CH-FEN-01`).
   - Indicadores DLI y DIF en Precisión & Calibración (`CH-CAL-01`).
   - Lógica operativa `GestionPilotos`, PIN móvil, cortes `Baldes × Ramos × Tallos` y pérdidas (`MOV-PIL-01`).
   - Muestra estadística Neyman + dispersión `(Variedad, Bloque)` y publicación directa a `/movil` (`PIL-SYNC-01`).
   - Auto-publicación semanal, auto-cierre de cupos, semáforo de cumplimiento y login PIN (`PIL-AUTO-01`).
   - Borradores persistentes por cama, `Fecha del Corte`, auto-llenado de `Fecha Inicio Prod.` en `Corte 1` y blindaje Poka-Yoke (`MOV-BOR-01`).
   - Bloqueo de datos maestros en `PLANO_OFICIAL`, observaciones de campo, botones SVG, densidad real `plantas / área`, lenguaje simple, modal rápido `Desbotone` y filtro estricto sin relleno de `Crecimiento` (`MOV-UX-03`, `MOV-UX-04`, `MOV-UX-05`, `PIL-FIL-01`).
2. **Restricciones obligatorias de marca en `deploy/regional-planning`:**
   - Conservar intactos tokens Navy-Cobalto (`_tokens-apex-ibcs.scss`), `rp-logo`, `login-bg.jpg`, `iniciar_servidor.bat` y `data/planeacion.db` de RP.
   - Adaptar textos visibles `"TerraPlan"` a `"Regional Planning"` (ej. `movil-campo.component.ts`, QR `regionalplanning://` o etiqueta `REGIONAL PLANNING`, `capacitor.config.ts` → `Regional Planning Campo`) y **cero** referencias visibles a `TerraPlan` o `INGOR`.
3. **Compilación `.apk` Android:**
   - Ejecutar `npx ng build --configuration production` (`0` errores, `0` advertencias), `npx cap sync android` y verificar compilación `.apk` (`.\gradlew assembleDebug` en `frontend-angular/android/` si hay Android SDK local configurado, o validar workflow `.github/workflows/android-apk.yml`).

### Criterios de aceptación
- [ ] `pytest` completo para `CH` / `/movil` / `piloto` en verde en `deploy/regional-planning`.
- [ ] `python scripts/check_ui_consistency.py` en `OK` y `ng build --configuration production` con **0 errores y 0 advertencias**.
- [ ] Cero referencias visibles a `TerraPlan` o `INGOR` en `deploy/regional-planning`.
- [ ] `.apk` generada (o `cap sync android` + verificación Gradle lista) y avisar para auditoría antes de `git push`.


---

## `[BAL-UX-01]` Rediseñar `Balance 3 Tramos` para dar Protagonismo Real a la Gráfica Principal (`balance-sop.component.ts`)

- **Estado:** `Aprobado`
- **Prioridad:** `Alta`
- **Módulo:** `Balance Oferta vs. Plan → Balance 3 Tramos` (`frontend-angular/src/app/features/balance-sop/balance-sop.component.ts`)

### Problema observado
En la vista `Balance 3 Tramos` (`balance-sop.component.ts`), apilar simultáneamente KPIs + banner de capacidad finita + Gráfica 3 Tramos + Gráfica Brecha IBCS + Tabla transpuesta de 52 semanas dentro de `100dvh` comprime verticalmente la gráfica protagonista (`Proyección Biológica 3 Tramos vs Plan de Producción`), reduciéndola a una franja muy baja donde cuesta leer las curvas, picos y tramos.

### Solución esperada (Vista Mixta Única sin Gráfica IBCS Redundante)
1. **Eliminar la gráfica `Brecha Semanal IBCS` de `Balance 3 Tramos`:**
   - Al quitar ese bloque intermedio (`~155px`), toda esa altura pasa directo a la gráfica protagonista sin necesidad de selector `Gráfica | Tabla 52 sem. | Mixta` (dejar únicamente la **vista Mixta** limpia: Gráfica Protagonista arriba + Tabla Transpuesta de 52 semanas abajo).
2. **Gráfica Protagonista (`Proyección Biológica 3 Tramos vs Plan de Producción`):**
   - `flex: 1 1 0%; min-height: 290px;` (~55–62% del área útil), con `dataZoom` cómodo, leyenda integrada sin robar alto y **etiquetas de los tramos (`T1 · Campo`, `T2 · Enraiz.`, `T3 · Pedido MVA`) ubicadas en la parte INFERIOR dentro de la gráfica (`position: 'insideBottomLeft'` / `'insideBottom'`)** para no tapar picos ni la línea de año `2027`.
   - Importar y registrar **`DataZoomComponent`** desde `'echarts/components'` en `echarts.use([...])` para eliminar el error de consola `[ECharts] Component dataZoom is used but not imported.`.
3. **Banner de Capacidad Finita compacto (1 línea)** + **`app-transposed-balance-table` abajo** manteniendo estrictamente `gapPx === 12px`, `docHasVScroll === false` en `1440×900`, y `ng build --configuration production` con **0 errores y 0 advertencias**.

### Criterios de aceptación
- [ ] En `/balance-sop` (`Balance 3 Tramos`), ya no aparece la gráfica `Brecha Semanal IBCS` ni selector redundante; se muestra únicamente la **vista Mixta** con la gráfica protagonista amplia (`>= 290px`) arriba y la tabla transpuesta de 52 semanas abajo.
- [ ] Etiquetas `T1 · Campo`, `T2 · Enraiz.` y `T3 · Pedido MVA` abajo dentro de la gráfica (`insideBottomLeft`), `gapPx === 12px`, `docHasVScroll === false` y **0 errores de consola** (`DataZoomComponent` registrado).
- [ ] `python scripts/check_ui_consistency.py` en `OK` y `ng build --configuration production` con **0 errores y 0 advertencias**.


---

## `[APK-CAM-01]` Habilitar "Vincular Servidor" en `login.component.ts` de RP y Lector Real de QR / Código de Barras en Android (`staging/terraplan` y `deploy/regional-planning`)

- **Estado:** `Aprobado`
- **Prioridad:** `Crítica`
- **Módulos:** `frontend-angular/src/app/features/login/login.component.ts` (en `deploy/regional-planning`), `frontend-angular/src/app/features/movil-campo/movil-campo.component.ts`, `frontend-angular/package.json`, `.github/workflows/android-apk.yml`

### Problema observado (en pruebas reales en celular)
1. En la APK de **Regional Planning (`deploy/regional-planning`)**, `login.component.ts` no tiene la sección **"Vincular Servidor (QR / Móvil)"** (`getApiBaseUrl` / `setApiBaseUrl` / `aplicarServidor()`), por lo que en el celular no hay dónde configurar la IP/URL del servidor ni escanear su QR.
2. En **ambas APKs (`staging/terraplan` y `deploy/regional-planning`)**, el lector de QR / código de barras usa únicamente `navigator.mediaDevices.getUserMedia` + `window.BarcodeDetector` (sin plugin nativo Capacitor ni permiso explícito `CAMERA` en `AndroidManifest.xml`), lo que falla o no abre la cámara en WebView Android.

### Solución esperada
1. **En `deploy/regional-planning:login.component.ts`:**
   - Incorporar el bloque **"Vincular Servidor (QR / URL)"** (`getApiBaseUrl`, `setApiBaseUrl`, input manual de URL/QR + botón de cámara) conservando intacto el diseño, logo (`rp-logo`) y fondo (`login-bg.jpg`) de Regional Planning.
2. **Lector real de QR y Código de Barras en Android (en ambas ramas):**
   - Asegurar permiso `<uses-permission android:name="android.permission.CAMERA" />` en `AndroidManifest.xml` (generado/parcheado en el workflow `.github/workflows/android-apk.yml` o `android/`).
   - Instalar y usar un lector compatible con Android WebView / Capacitor (ej. `@capacitor-mlkit/barcode-scanning` cuando corre en nativo `Capacitor.isNativePlatform()`, con fallback a `html5-qrcode` / `BarcodeDetector` en navegador web), conectado tanto en `/login` (Vincular Servidor) como en `/movil` (`Camas Piloto` QR y `Poscosecha WF` Código de Barras).
   - Mantener también el input manual (`Pega el QR o URL del servidor` / `BLOQUE|CAMA`) como respaldo.

### Criterios de aceptación
- [ ] En la APK de **Regional Planning**, `/login` muestra **"Vincular Servidor (QR / URL)"** y permite guardar la URL del servidor o escanear su QR.
- [ ] Al pulsar **"Escanear QR del Servidor"**, **"QR"** (Camas Piloto) o **"Escanear"** (Poscosecha WF Código de Barras) en el celular Android, se abre la cámara y decodifica QR y códigos de barras (`Code 128` / `EAN 13`).
- [ ] `check_ui_consistency.py` en `OK`, `ng build --configuration production` con **0 errores y 0 advertencias** en ambas ramas.


---

## `[APK-UX-06]` Rediseño Móvil Didáctico (Máx. 3 Camas por Pantalla), Candado `Salir` Offline, Candado `Desbotone` e Íconos Agro (`staging/terraplan` y `deploy/regional-planning`)

- **Estado:** `Aprobado`
- **Prioridad:** `Alta`
- **Módulos:** `frontend-angular/src/app/features/movil-campo/movil-campo.component.ts` (en `staging/terraplan` y `deploy/regional-planning`)

### Problema observado
En pruebas reales sobre el APK en celular:
1. La interfaz móvil muestra tarjetas pequeñas con botones diminutos (`36px`) sin texto guía, difíciles de leer y tocar en campo.
2. Si el operario pulsa **`Salir`** sin internet (o con capturas pendientes en cola), pierde acceso en campo al requerirse red para volver a loguearse.
3. Actualmente permite entrar a **`Cortes`** o **`Finalizar`** aunque la cama todavía no tenga registrada su **`Fecha de Desbotone`**.

### Solución esperada
1. **Candado en botón `Salir`:**
   - Si `!offlineQueue.online()` o `offlineQueue.pendingCount() > 0`, deshabilitar `Salir` (mostrando ícono de candado y mensaje claro si lo intenta/hover: *"Sincroniza tus capturas con internet antes de salir para no quedar bloqueado en campo"*).
2. **Regla obligatoria de `Desbotone` antes de `Cortes` y `Finalizar`:**
   - Si `!c.fecha_desbotone`, deshabilitar los botones **`Cortes`** y **`Finalizar`** (con candado visual y nota breve: *"Registra primero el Desbotone"*), resaltando **`1. Desbotone`** como botón principal verde.
   - Una vez registrada `fecha_desbotone`, habilitar **`Cortes`** (como botón principal verde **`2. Cortes`**) y **`Finalizar`**.
3. **Diseño móvil amigable, grande y de 3 en 3 (`< 768px` / APK):**
   - **Máximo 3 camas visibles por página/pantalla** con tarjetas amplias (`~170–190px` de alto, tipografía legible `16–17px` en título `Bloque · Cama — Variedad`, `13–14px` en metadatos) y **paginación táctil grande de 3 en 3** (**`◀ 3 anteriores` · `1–3 de N` · `3 siguientes ▶`**) combinada con `scroll-snap-type: y mandatory` en el contenedor.
   - **Botones grandes (`min-height: 46px`) con ícono SVG estilo agro-ejecutivo (`stroke="currentColor"`, `stroke-width="2"`) + etiqueta corta de 1–2 palabras:**
     - **Desbotone:** ícono SVG de brote/flor (`1. Desbotone`).
     - **Cortes:** ícono SVG de tijeras de cosecha (`2. Cortes`, o candado si falta Desbotone).
     - **Pérdidas:** ícono SVG de triángulo de alerta (`Pérdidas`).
     - **Finalizar:** ícono SVG de check en círculo (`Cerrar`).
     - **Editar / Eliminar:** ocultos al operario en camas `PLANO_OFICIAL` (solo `Super Admin` / `Planner`).
4. **Aplicar en ambas ramas (`staging/terraplan` y `deploy/regional-planning`)** respetando las reglas de marca de cada rama.

### Criterios de aceptación
- [ ] En móvil/APK se muestran máximo `3` camas grandes por vista con avance limpio de `3` en `3` y botones grandes (`>= 46px`) con ícono SVG agro + texto corto.
- [ ] Sin `fecha_desbotone`, `Cortes` y `Finalizar` están deshabilitados con candado y `Desbotone` es el botón principal.
- [ ] Sin internet o con pendientes (`pendingCount > 0`), el botón `Salir` está bloqueado con candado y aviso.
- [ ] `check_ui_consistency.py` en `OK` y `ng build --configuration production` con **0 errores y 0 advertencias** en ambas ramas.


---

## `[APK-UX-07]` Eliminar Desplegables Redundantes y Unificar Barra `Buscar + QR` en `/movil` (`staging/terraplan` y `deploy/regional-planning`)

- **Estado:** `Aprobado`
- **Prioridad:** `Media`
- **Módulo:** `frontend-angular/src/app/features/movil-campo/movil-campo.component.ts` (en `staging/terraplan` y `deploy/regional-planning`)

### Problema observado
Los dos desplegables (`Asignadas (Plano Oficial)` y `Activos`) y la segunda caja de texto (`QR: terraplan://cama?b=...`) consumen espacio vertical valioso en la pantalla del celular sin aportar valor operativo al operario en campo.

### Solución esperada
1. **Eliminar los 2 desplegables (`Asignadas (Plano Oficial)` y `Activos`):** fijar siempre la consulta en camas asignadas activas (`origen = 'PLANO_OFICIAL'`, `estado = 'Activo'`) para que el operario no se salga ni se pierda.
2. **Unificar búsqueda y QR en una sola barra compacta:** dejar únicamente el campo **`Buscar Bloque, Cama o Variedad...`** junto al botón de cámara **QR** (si se pega o escanea un QR en esa barra o con el botón de cámara, abre la cama directo), eliminando la segunda caja redundante `QR: ...` y ganando espacio vertical para visualizar cómodamente las **3 camas por pantalla** en el celular.
3. **Aplicar en ambas ramas (`staging/terraplan` y `deploy/regional-planning`)** manteniendo intacta la marca de cada rama.

### Criterios de aceptación
- [ ] En `/movil` (`Camas Piloto`) ya no aparecen los 2 desplegables ni la segunda caja `QR: ...`; solo queda la barra única `Buscar + QR`, liberando espacio vertical para las 3 tarjetas por pantalla.
- [ ] `check_ui_consistency.py` en `OK` y `ng build --configuration production` con **0 errores y 0 advertencias** en ambas ramas.


---

## `[APK-BRAND-01]` Presencia de Marca Profesional, Nombre Completo de Finca, Fecha/Hora en Vivo y Firma `INGOR` en `/movil` y APKs (`staging/terraplan` y `deploy/regional-planning`)

- **Estado:** `Aprobado`
- **Prioridad:** `Alta`
- **Módulos:** `frontend-angular/src/app/features/movil-campo/movil-campo.component.ts` (en `staging/terraplan` y `deploy/regional-planning`)

### Problema observado
En `/movil` y en las APKs compiladas, la cabecera muestra únicamente texto plano (`TerraPlan Móvil · Finca: CH`) sin isotipo/logo oficial, sin el nombre completo de la finca (`Jardines de Chía`), sin fecha/hora ni semana ISO operativa, y sin el footer institucional (`Powered by INGOR` en TerraPlan / `Regional Planning` en RP).

### Solución esperada (Rigor Profesional, 5 Camas por Vista y Marca Completa)
1. **Cabecera Ejecutiva de Marca y Contexto (`movil-campo.component.ts`):**
   - **Logo oficial:** renderizar `<app-terraplan-logo>` en `staging/terraplan` (y `<app-rp-logo>` en `deploy/regional-planning`) junto al título **`TerraPlan Campo`** / **`Regional Planning Campo`**.
   - **Información operativa relevante (SIN hora/reloj):**
     - **Nombre completo de la finca** (ej. **`Jardines de Chía (CH)`**, tomado dinámicamente de `/api/parametrizacion` o `sedes` y persistido en caché offline para funcionar sin red).
     - **Semana ISO vigente y fecha actual** (ej. `Jardines de Chía (CH) · S202653 · Mar 29 Dic`, sin hora).
     - Estado `En línea` / `Offline` y botón `Salir` (manteniendo su candado Offline).
2. **Título Directo de Módulo Único (`Captura de Camas Piloto`):**
   - Cuando el usuario tenga un solo módulo móvil autorizado (ej. `Capturador Piloto (APK)` o caso estándar), **ocultar la barra de 4 tabs redundante** y mostrar en su lugar un encabezado limpio: **`CAPTURA DE CAMAS PILOTO`** + pill **`N asignadas`**. (Si un usuario admin tuviera múltiples módulos móviles, mantener tabs compactos.)
3. **Distribución de 5 Camas por Pantalla (`movil-campo.component.ts`):**
   - Ajustar las tarjetas de cama a diseño compacto ejecutivo (`~128–136px` de alto) con **1 sola fila de 4 botones táctiles (`height: 42–44px`)** con ícono SVG agro + texto corto (**`Desbotone`**, **`Cortes`** con candado si falta Desbotone, **`Pérdidas`**, **`Cerrar`** con candado si falta Desbotone), ocultando `Editar`/`Borrar` al operario en camas asignadas.
   - Cambiar paginación móvil de `3` en `3` a **5 camas por pantalla** (**`◀ 5 ant. · 1–5 de N · 5 sig. ▶`**).
4. **Footer Institucional:**
   - En `staging/terraplan`: pie sutil idéntico al shell web (`TerraPlan S&OP · Campo` a la izquierda y **`Powered by INGOR`** con su ícono a la derecha).
   - En `deploy/regional-planning`: pie corporativo **`Regional Planning · Ejecución de Campo`** (cero referencias visibles a `TerraPlan` o `INGOR`).

### Criterios de aceptación
- [ ] `/movil` muestra **5 camas por pantalla** con paginación `5 ant. / 5 sig.`, `1` fila de `4` botones agro (`>= 42px`), cabecera con logo oficial + nombre completo de finca + semana ISO + fecha (sin hora), título `Captura de Camas Piloto` sin tabs redundantes para usuario piloto, y footer `Powered by INGOR` (en TerraPlan) / `Regional Planning` (en RP).
- [ ] `check_ui_consistency.py` en `OK` y `ng build --configuration production` con **0 errores y 0 advertencias** en ambas ramas.


---

## `[APK-NATIVE-01]` Rediseño Nativo APK (Cabecera Única, Cero Scroll Parásito, Swipe Horizontal 5×5) + Login Único + Fix Modal QR (`staging/terraplan` y `deploy/regional-planning`)

- **Estado:** `Aprobado`
- **Prioridad:** `Alta`
- **Módulos:**
  - `frontend-angular/src/app/features/movil-campo/movil-campo.component.ts`
  - `frontend-angular/src/app/features/login/login.component.ts`
  - `frontend-angular/src/app/core/layout/apex-shell.component.ts`
  - *(Aplicar en `staging/terraplan` y replicar en `deploy/regional-planning` manteniendo identidad RP sin menciones a TerraPlan/INGOR.)*

### Problema observado (verificado en APK física en Android)
1. **Doble cabecera y doble marco en `/movil`:** el `<header>` en tarjeta flotante sumado al contenedor externo `.panel` genera doble borde, desperdicia espacio bajo el status bar y recorta la primera cama (`B01 · C11`) en la parte superior.
2. **Scroll parásito interno:** `.list` tiene altura fija con `overflow-y: auto`, creando un scroll interno atrapado dentro de la tarjeta que corta el título de la primera cama y compite con el scroll de la página.
3. **Paginación con botones `5 ant.` / `5 sig.` y texto repetido:** los botones inferiores ocupan altura útil y cada tarjeta repite 2 líneas de `"Registra primero el Desbotone para habilitar Cortes y Cierre"`, saturando las 5 tarjetas.
4. **Pestaña redundante `"Ingreso Operario (PIN)"` en `/login`:** como el PIN valida contra la misma contraseña numérica del usuario, tener 2 pestañas confunde sin aportar diferencia funcional.
5. **Modal `"Vincular App Móvil (APK)"` en `apex-shell.component.ts`:** `qrApkUrl` no es `signal` bajo `ChangeDetectionStrategy.OnPush` y arranca vacío mientras responde `/api/system/lan-info`, por lo que al primer clic puede abrirse en blanco (`Payload: terraplan://connect?api=`).

### Solución esperada (Estándar Nativo Android / Capacitor sin perder identidad)
1. **Cabecera Única Edge-to-Edge y Layout Limpio (`movil-campo.component.ts`):**
   - Convertir el `<header>` en una barra superior unificada (`env(safe-area-inset-top)` para respetar la barra de estado de Android) sin doble tarjeta/marco externo alrededor de la lista.
   - Mantener identidad oficial: logo `<app-terraplan-logo>` / `<app-rp-logo>`, título `TerraPlan Campo` / `Regional Planning Campo`, `Finca (Código) · SYYYYWW · Día DD Mes` (sin reloj), estado `En línea`/`Offline` y `Salir`.
   - Debajo, barra compacta con `CAPTURA DE CAMAS PILOTO` + pill `N asignadas` + `+ Nuevo`, y barra única `Buscar Bloque, Cama o Variedad...` + botón `QR`.
2. **Cero Scroll Parásito + Swipe Horizontal 5×5 (`scroll-snap-type: x mandatory`):**
   - Eliminar `max-height` y `overflow-y: auto` vertical de `.list` (prohibido el scroll vertical anidado).
   - Agrupar las camas en páginas de **5 en 5** dentro de un carrusel horizontal nativo (`display: flex; overflow-x: auto; scroll-snap-type: x mandatory; -webkit-overflow-scrolling: touch;`), donde cada página tenga `min-width: 100%; scroll-snap-align: start;`.
   - Reemplazar los botones `◀ 5 ant.` / `5 sig. ▶` por un **indicador compacto de páginas** táctil (`● ○ ○ · 1–5 de N`, con dots clicables + evento `scroll` sincronizado con el índice de página actual).
3. **Tarjetas Limpias (5 visibles sin cortes):**
   - Quitar de cada tarjeta las 2 líneas repetitivas `"Registra primero el Desbotone para habilitar Cortes y Cierre"` (si está bloqueado `Cortes` o `Cerrar`, mostrar un toast/aviso claro al tocarlo o mantener el ícono de candado).
   - Mantener la fila única de 4 botones agro SVG (`height >= 42px`: `Desbotone`, `Cortes`, `Pérdidas`, `Cerrar`) y el footer institucional (`TerraPlan S&OP · Campo` + `Powered by INGOR` en TerraPlan; `Regional Planning · Ejecución de Campo` en RP).
4. **Login Único en `/login` (`login.component.ts`):**
   - Eliminar la barra de pestañas `Contraseña` / `Ingreso Operario (PIN)` y dejar **un único formulario estándar** (`Usuario` + `Contraseña`) que funciona tanto con claves alfanuméricas como con PIN numérico.
5. **Fix Reactivo Modal QR (`apex-shell.component.ts`):**
   - Convertir `qrApkUrl` en `signal('')`, precargar `window.location.origin` inmediatamente al abrir `abrirQrApk()` (para que el QR nunca se vea en blanco) y actualizar ambos `signal` (`qrApkUrl` y `qrApkImg`) cuando responda `GET /api/system/lan-info`.

### Criterios de aceptación
- [ ] En `/movil` (`412×915`) no existe doble marco/cabecera ni scroll vertical interno atrapado; las 5 camas de la página se ven completas sin recortar el título superior.
- [ ] El cambio entre bloques de 5 camas funciona deslizando horizontalmente (`scroll-snap-type: x mandatory`) con indicador de página (`● ○ ○ · 1–5 de N`) y sin botones `5 ant.` / `5 sig.`.
- [ ] `/login` muestra un solo formulario estándar sin pestaña `"Ingreso Operario (PIN)"`.
- [ ] El modal `QR Conexión APK Móvil` abre al primer clic mostrando inmediatamente la URL y el código QR renderizado (`220×220 px`).
- [ ] `check_ui_consistency.py` en `OK`, `ng build --configuration production` con **0 errores y 0 advertencias**, y `npx cap sync android` ejecutado en ambas ramas (`staging/terraplan` y `deploy/regional-planning`).


---

## `[APK-OFFLINE-02]` Detección Real de Conectividad al Servidor (WiFi LAN vs Datos 4G/5G) + Fallback Offline Automático en Errores de Red (`staging/terraplan` y `deploy/regional-planning`)

- **Estado:** `Aprobado`
- **Prioridad:** `Crítica`
- **Módulos:**
  - `frontend-angular/src/app/core/services/offline-campo-queue.service.ts`
  - `frontend-angular/src/app/features/movil-campo/movil-campo.component.ts`
  - *(Aplicar en `staging/terraplan` y replicar en `deploy/regional-planning`.)*

### Problema observado en campo (prueba real en APK Android)
Al apagar el WiFi del teléfono en campo, el dispositivo pasa a **datos móviles (4G/5G)**. Aunque el servidor local (`http://<IP-LAN>:8000`) ya no es alcanzable:
1. `navigator.onLine` sigue en `true`, por lo que la app sigue mostrando **`En línea`**.
2. Al registrar **Pérdidas** (u otros eventos), la petición HTTP falla por red inalcanzable (`status === 0` / timeout), pero `guardarPerdidaCiclo` no la encola offline ni marca desconexión, mostrando error sin guardar el registro.
3. Como `online()` sigue en `true` y `pendingCount()` en `0`, **`salirBloqueado()` queda en `false`** y permite cerrar sesión en campo sin aviso.

### Solución esperada
1. **Sonda real de alcanzabilidad del servidor (`offline-campo-queue.service.ts`):**
   - No confiar únicamente en `navigator.onLine`. Agregar un método `checkServerReachable()` que haga `GET /api/health` (con `timeout` corto de `2500 ms`) periódicamente en `/movil` (cada `15 s`), al volver a primer plano (`visibilitychange`), al cambiar red (`online`/`offline`) y cuando falle cualquier petición con `status === 0`.
   - Si `GET /api/health` falla o vence el timeout, marcar `online.set(false)` (`Sin servidor / Offline`) aunque el teléfono tenga datos móviles 4G/5G; cuando `GET /api/health` responda `200`, marcar `online.set(true)` y disparar `syncAll()`.
2. **Fallback offline automático ante error de red (`status === 0` / timeout / `502..504`):**
   - En `movil-campo.component.ts`, en **todas** las acciones de campo (`guardarPerdidaCiclo`, `guardarCorteCiclo`, `guardarDesbotone` / `editarCiclo`, `finalizarCiclo`, `crearCiclo`, `guardarMipe`, `guardarPoscosecha`, `guardarAlerta`), si la petición falla con `err.status === 0 || err.status >= 502` (o `TimeoutError`), marcar `offlineQueue.markOffline()`, encolar automáticamente el registro en `offlineQueue` y confirmar al usuario (`"Servidor inalcanzable: registro guardado offline para sincronizar"`).
3. **Candado real en `Salir`:**
   - Al marcar `online.set(false)` por sonda `/api/health` fallida o por error de red (`status === 0`), `salirBloqueado()` pasa automáticamente a `true` y bloquea `Salir` con el candado y el aviso de sincronización pendiente.
4. **Sesión Persistente & Autofill en `/login` (`login.component.ts` y `auth_router.py`):**
   - El checkbox `"Recordar usuario"` actualmente solo guarda el `username` en `terraplan_remember_user` y no evita re-digitar la contraseña ni habilita el gestor de contraseñas.
   - Renombrar/clarificar a **"Recordar usuario y mantener sesión"** (`remember_me`), enviarlo al login para emitir un token de larga duración en dispositivo de campo (`canal: "apk"` → 30 días; web con `remember_me` → 7 días) para no pedir credenciales al reabrir la APK, y agregar `id`, `name` y `autocomplete="username"` / `autocomplete="current-password"` estándar en `<form>` para que Android/Chrome Autofill guarde y rellene la clave automáticamente cuando corresponda.

### Criterios de aceptación
- [ ] Con WiFi apagado y datos móviles 4G/5G activos (servidor LAN inalcanzable), el indicador cambia a `Offline` / `Sin servidor`, el botón `Salir` queda bloqueado con candado y no permite cerrar sesión.
- [ ] Registrar **Pérdidas**, **Desbotone**, **Cortes** y **Cerrar** sin alcanzar el servidor los guarda automáticamente en la cola offline (con badge pendiente) y los sincroniza al volver a conectarse al servidor.
- [ ] `check_ui_consistency.py` en `OK` y `ng build --configuration production` con **0 errores y 0 advertencias** en ambas ramas.


---

## `[APK-UX-08]` 6 Camas por Pantalla, Cabecera Compacta `(Camas piloto)`, Barra `[Buscar + QR + Nuevo]` y Máximo 30 Pilotos (`staging/terraplan` y `deploy/regional-planning`)

- **Estado:** `Aprobado`
- **Prioridad:** `Alta`
- **Módulos:**
  - `frontend-angular/src/app/features/movil-campo/movil-campo.component.ts`
  - `app/models/config_models.py`, `app/core/database.py`, `app/services/piloto_service.py`, `api/routers/m01_m03_router.py`, `frontend-angular/src/app/features/parametrizacion/parametrizacion.component.ts`
  - *(Aplicar en `staging/terraplan` y replicar en `deploy/regional-planning` manteniendo identidad RP sin menciones visibles a TerraPlan ni INGOR.)*

### Solución esperada
1. **Cabecera con módulo entre paréntesis y sin fila redundante (`movil-campo.component.ts`):**
   - En el título de la cabecera única:
     - `staging/terraplan`: **`TerraPlan Campo (Camas piloto)`** (o dinámico según pestaña activa cuando un admin tenga múltiples módulos).
     - `deploy/regional-planning`: **`Regional Planning Campo (Camas piloto)`**.
   - **Eliminar** la fila/título debajo que decía `CAPTURA DE CAMAS PILOTO` y **eliminar** el pill `N asignadas` (`14 asignadas`).
2. **Barra única `[Buscar] [QR] [+ Nuevo]`:**
   - Mover el botón `+ Nuevo` a la derecha del botón `QR`, quedando en una sola línea compacta: `[Buscar Bloque, Cama o Variedad...] [QR] [+ Nuevo]`.
3. **6 Camas por Pantalla en Carrusel Horizontal:**
   - Cambiar el tamaño de página del carrusel horizontal de `5` a **`6` camas por pantalla** (`1–6 de N`, dots sincronizados).
   - Asegurar que las 6 tarjetas quepan cómodamente sin recortes ni scroll vertical parásito en `412×915`.
4. **Parámetro Máximo de Camas Piloto = `30` (5 pantallas de 6):**
   - Actualizar el valor por defecto de `piloto_max_camas_activas` de `24` a **`30`** en `app/models/config_models.py`, `app/core/database.py` (DEFAULT 30 y actualización si sigue en el valor anterior 24), `app/services/piloto_service.py`, `api/routers/m01_m03_router.py` y `parametrizacion.component.ts`. Así, al tener el tope de `30` camas piloto, el operador solo verá **5 pantallas horizontales** (`30 ÷ 6 = 5`).

### Criterios de aceptación
- [ ] En `/movil` (`412×915`) la cabecera dice `TerraPlan Campo (Camas piloto)` (o `Regional Planning Campo (Camas piloto)` en RP), no existe el título `CAPTURA DE CAMAS PILOTO` ni el pill `N asignadas`, y la barra superior tiene `[Buscar] [QR] [+ Nuevo]` en una sola fila.
- [ ] El carrusel horizontal muestra **6 camas por pantalla** (`1–6 de N`, cero scroll vertical parásito).
- [ ] El parámetro `piloto_max_camas_activas` queda en `30` por defecto en backend y UI de Parametrización.
- [ ] `check_ui_consistency.py` en `OK`, `ng build --configuration production` con **0 errores y 0 advertencias**, y `npx cap sync android` ejecutado en ambas ramas.


---

## `[PIL-SYNC-02]` Sincronizar a `historico_curvas` SOLO Ciclos Piloto `Terminado` (Evitar Caída de Aprovechamiento por Camas Activas) (`staging/terraplan` y `deploy/regional-planning`)

- **Estado:** `Aprobado`
- **Prioridad:** `Crítica`
- **Módulos:**
  - `app/services/piloto_service.py`
  - *(Aplicar en `staging/terraplan` y replicar en `deploy/regional-planning`.)*

### Problema observado (verificado en BD y código)
En `app/services/piloto_service.py`, `_sync_ciclo_to_historico_curvas(db, ciclo)` se está llamando cuando el ciclo sigue **`Activo`** (incompleto):
- Línea 631 (`editar_ciclo_piloto_movil`): `if ciclo.estado == "Terminado" or ciclo.fecha_desbotone or ciclo.fecha_inicio_produccion:`
- Línea 720 (`registrar_corte_ciclo_movil`): `if ciclo.estado == "Terminado" or auto_filled_inicio:`

Esto provoca que una cama piloto recién empezada (ej. `B01 · C11 · Zippo`, `id=1092` en `historico_curvas`, con solo Corte 1 = `525` tallos sobre `5,064` plantas = `10.3%`, o solo Desbotone = `0%`) entre inmediatamente a `historico_curvas`, **bajando artificialmente el aprovechamiento** de la variedad y contaminando las proyecciones S&OP.

### Solución esperada
1. **Regla estricta de sincronización semanal (`app/services/piloto_service.py` y `api/routers/m01_m03_router.py`):**
   - **Nunca** llamar `_sync_ciclo_to_historico_curvas(db, ciclo)` en caliente durante la semana (ni en `editar_ciclo_piloto_movil`, ni en `registrar_corte_ciclo_movil`, ni en `finalizar_ciclo_piloto_movil`, ni en `auto_cerrar_ciclos_finalizados`).
   - Dentro de `_sync_ciclo_to_historico_curvas(db, ciclo)`, mantener guardia: si `str(getattr(ciclo, "estado", "") or "").strip() != "Terminado"`, retornar inmediatamente.
   - Crear `sincronizar_ciclos_terminados_a_historico_curvas(db: Session)` en `piloto_service.py` que sincronice de forma idempotente únicamente los `CicloPiloto` con `estado == "Terminado"`.
   - Disparar `sincronizar_ciclos_terminados_a_historico_curvas(db)` **exclusivamente una vez por semana al cargar el reporte de Recepción** en `api/routers/m01_m03_router.py` (justo antes de `_registrar_carga_y_autocalibrar("recepcion", db)` en el endpoint de carga de recepción). Así las curvas y la calibración se actualizan en un solo lote semanal y nunca en medio de la semana.
2. **Saneamiento de registros parciales ya insertados:**
   - Al arrancar o en script/migración idempotente, eliminar de `historico_curvas` las filas que correspondan a `ciclos_piloto` cuyo `estado != 'Terminado'` (incluyendo el registro parcial `Zippo` `2026-11-20` `5064` / `525` tallos y `Zippo` `2026-12-29` `1000` / `300` tallos de prueba) y limpiar caché de fenología/curvas.

### Criterios de aceptación
- [ ] Registrar Desbotone, Cortes o Cerrar (`Terminado`) una cama piloto en `/movil` **no** modifica `historico_curvas` ni dispara calibración durante la semana.
- [ ] Solo al cargar el reporte semanal de **Recepción**, se sincronizan a `historico_curvas` los ciclos piloto con `estado == "Terminado"` (antes de `_registrar_carga_y_autocalibrar("recepcion", db)`).
- [ ] Los registros parciales de ciclos activos ya presentes en `historico_curvas` quedan eliminados y el aprovechamiento vuelve a su valor real.


---

## `[APK-OFFLINE-03]` Reflejo Visual Optimista Inmediato en Pantalla para Capturas Offline (Pérdidas, Cortes, Desbotone, Cerrar, Crear) (`staging/terraplan` y `deploy/regional-planning`)

- **Estado:** `Aprobado`
- **Prioridad:** `Crítica`
- **Módulos:**
  - `frontend-angular/src/app/features/movil-campo/movil-campo.component.ts`
  - `frontend-angular/src/app/core/services/offline-campo-queue.service.ts`
  - *(Aplicar en `staging/terraplan` y replicar en `deploy/regional-planning`.)*

### Problema observado (verificado en captura real de APK en campo)
En modo **Offline** (estado normal en campo), al presionar `+ Registrar Pérdida` (o registrar Cortes / Desbotone / Cerrar / Crear):
- El registro se encola en `offlineQueue` (`15 captura(s) pendientes por sincronizar`), **pero la pantalla no actualiza `cicloActivo()` ni la lista de `ciclosPiloto()`** ni la caché local.
- Como el operario no ve reflejada su pérdida (`Tres Puntos · 25 tallos`) en la lista ni ve cambiado `Total perdido`, cree que no se guardó y **presiona el botón repetidas veces**, duplicando registros en la cola.

### Solución esperada (Offline-First Optimistic UI)
1. **Actualización optimista inmediata al encolar offline (`movil-campo.component.ts`):**
   - **Pérdidas (`piloto_perdida`):** actualizar de inmediato `cicloActivo()` y la tarjeta en `ciclosPiloto()`, sumando/agregando `{ causal, tallos_perdidos, pendingSync: true }` a `perdidas` y recalculando `total_perdidas` (mostrando badge sutil `Pendiente` junto a la fila y limpiando/reseteando el input de cantidad para evitar doble toque accidental).
   - **Desbotone / Editar (`piloto_ciclo_editar`):** actualizar de inmediato `fecha_desbotone`, `observaciones`, etc. en `cicloActivo()` y `ciclosPiloto()`, desbloqueando los botones **`Cortes`** y **`Cerrar`** en la tarjeta aún estando offline.
   - **Cortes (`piloto_corte`):** agregar de inmediato el corte (`C1..C15`) a `cicloActivo().cortes`, actualizar `total_tallos`, `ultimo_corte` y `fecha_inicio_produccion` (si es C1) en la tarjeta, bloqueando volver a elegir ese mismo corte offline.
   - **Cerrar (`piloto_ciclo_finalizar`):** actualizar de inmediato la tarjeta como `Terminado` / `Pendiente sync` (o sacarla de activas) en `ciclosPiloto()`.
   - **Crear (`piloto_ciclo_crear`):** insertar de inmediato la nueva cama en `ciclosPiloto()` con badge `Pendiente`.
2. **Persistencia en caché local y anti-doble-tap:**
   - Persistir los ciclos actualizados en la caché offline (`offlineQueue.saveCatalogCache` / re-aplicar cola pendiente al recargar caché) para que al volver a la lista o reabrir la app offline sigan viéndose todos los cambios capturados.
   - Al sincronizar con éxito (`syncAll()`), recargar `cargarCiclosPiloto()` para reemplazar las marcas locales `Pendiente` por los datos confirmados del servidor.

### Criterios de aceptación
- [ ] En modo Offline, al registrar una pérdida (ej. `Tres Puntos · 25 tallos`), aparece **al instante** en la lista de pérdidas y suma en `Total perdido` con indicador `Pendiente`, evitando duplicados por toques repetidos.
- [ ] Lo mismo aplica en Offline para **Desbotone** (desbloquea `Cortes`/`Cerrar` al instante), **Cortes** (actualiza `Último corte` y total de tallos), **Cerrar** y **Crear**.
- [ ] Al volver a la lista de camas o reabrir `/movil` sin red, los cambios offline siguen visibles en las tarjetas hasta que se sincronicen.
- [ ] `check_ui_consistency.py` en `OK`, `ng build --configuration production` con **0 errores y 0 advertencias**, y `npx cap sync android` en ambas ramas.


---

## `[TECH-CLEAN-01]` Limpieza de Código Muerto y Funciones Triplicadas en `piloto_service.py` y `auth.service.ts` (`staging/terraplan` y `deploy/regional-planning`)

- **Estado:** `Aprobado`
- **Prioridad:** `Media`
- **Módulos:**
  - `app/services/piloto_service.py`
  - `frontend-angular/src/app/core/services/auth.service.ts`
  - *(Aplicar en `staging/terraplan` y replicar en `deploy/regional-planning`.)*

### Problema observado
1. En `app/services/piloto_service.py`, 5 funciones están **triplicadas 3 veces seguidas** (~950 líneas de código muerto sombreado donde Python solo ejecuta la última definición):
   - `_calcular_densidad_cama_piloto` (líneas `739`, `1081`, `1412`)
   - `publicar_plano_piloto_a_movil` (líneas `786`, `1128`, `1459`)
   - `auto_cerrar_ciclos_piloto_vencidos` (líneas `882`, `1224`, `1555`)
   - `obtener_cumplimiento_plano_piloto` (líneas `957`, `1299`, `1630`)
   - `asegurar_plano_oficial_semana_actual` (líneas `1010`, `1352`, `1683`)
2. En `frontend-angular/src/app/core/services/auth.service.ts` (línea `98`), `loginPin(...)` quedó sin uso tras unificar `/login` en `[APK-NATIVE-01]`. *(Mantener `/api/campo/movil-pin` en backend si los tests existentes lo ejercitan.)*

### Solución esperada
1. En `app/services/piloto_service.py`, conservar **únicamente la versión vigente** de cada una de las 5 funciones (verificando que no falte ningún ajuste de `APK-UX-08` o `PIL-SYNC-02`) y eliminar las 2 copias duplicadas anteriores.
2. En `frontend-angular/src/app/core/services/auth.service.ts`, eliminar el método obsoleto `loginPin(...)`.

### Criterios de aceptación
- [ ] `app/services/piloto_service.py` tiene `0` definiciones duplicadas (`ast` sin repetidos).
- [ ] `pytest tests/test_movil_pilotos_crud.py -v` pasa al 100%, `check_ui_consistency.py` en `OK` y `ng build --configuration production` con **0 errores y 0 advertencias** en ambas ramas.


---

## `[SOP-ML-04]` Mejoras Científicas de Proyección (PTQ + Desbotone, Reconciliación Jerárquica MinT, Bandas Conformal P10/P90) y Auditoría de Aprovechamiento Real (`staging/terraplan` y `deploy/regional-planning`)

- **Estado:** `Aprobado`
- **Prioridad:** `Alta`
- **Módulos:**
  - `app/services/ml_forecast_service.py`
  - `app/services/fenologia_service.py`
  - `app/services/recepcion_diaria_service.py`
  - `api/routers/m01_m03_router.py`
  - `frontend-angular/src/app/features/balance-sop/balance-sop.component.ts`
  - *(NO incluir modelos de supervivencia/censura; mantener la regla semanal de `[PIL-SYNC-02]` solo con ciclos `Terminado`.)*

### Alcance técnico
1. **Cociente Fototermal (PTQ) + Señal Temprana de Desbotone (`ml_forecast_service.py`, `fenologia_service.py`):**
   - Calcular `ptq_semanal = radiacion_prom_mj / max(1.0, gdd_semanal)` (y `ptq_semanal_lag1`, `ptq_semanal_lag2`) como variable climática derivada en el entrenamiento e inferencia ML.
   - Calcular en `fenologia_service.py` el desplazamiento promedio reciente de desbotone (`delta_dias_desbotone = promedio(dias_a_desbotone_real - dias_desbotone_historico)`) sobre camas piloto con `fecha_desbotone` registrada (acotado a `[-7, +7]` días) para anticipar adelantos/atrasos de pico de cosecha sin tocar `historico_curvas`.
2. **Reconciliación Jerárquica (*MinT / Variance-Weighted*):**
   - En la proyección semanal multi-variedad (Nivel 0: Finca, Nivel 1: Tipo de Flor `Cushion/Daisy/Novelty`, Nivel 2: Variedad), reconciliar las proyecciones por variedad contra la proyección agregada ponderada por inversa de varianza/WAPE histórico, garantizando coherencia exacta de suma (`sum(variedades) == tipo_flor == total_finca`).
3. **Bandas de Confianza Conformal (`P10` / `P90`) en Balance Oferta vs. Plan (`ml_forecast_service.py`, `balance-sop.component.ts`):**
   - Calibrar el cuantil de error absoluto *out-of-sample* (`q_hat`, cobertura 80%) sobre los residuales recientes por tipo de flor/finca para conformalizar `oferta_p10` y `oferta_p90`.
   - Exponer `oferta_p10` y `oferta_p90` en el endpoint de Balance Oferta vs. Plan y renderizar una banda sombreada sutil en la gráfica de 3 tramos (`Balance 3 Tramos`) con tooltip claro (`Rango Conformal P10–P90`).
4. **Aprovechamiento Real de Finca vs. Muestra Piloto (`recepcion_diaria_service.py`):**
   - Mantener `calcular_aprovechamiento_resumen` (ponderado real `sum(tallos) * 100 / sum(plantas)` sobre `historico_curvas`, hoy `85.3%` mensual / `81.7%` 12M) y agregar el indicador complementario **`aprovechamiento_poscosecha_real_pct`** cruzando los tallos reales ingresados en `recepcion_diaria` contra las plantas programadas en cosecha de esas mismas semanas, mostrando ambos en UI/resumen para detectar cualquier sesgo entre muestra piloto y finca completa.

### Criterios de aceptación
- [ ] `ml_forecast_service.py` incluye `ptq_semanal` (+ lags) y residuales conformal `P10/P90`, sin modelos de supervivencia.
- [ ] La proyección por variedad suma exactamente por tipo de flor y total finca (reconciliación jerárquica).
- [ ] `Balance Oferta vs. Plan` muestra la banda conformal `P10–P90` sin afectar la legibilidad de las curvas principales.
- [ ] `calcular_aprovechamiento_resumen` expone el ponderado de `historico_curvas` + contraste con `recepcion_diaria`.
- [ ] `pytest`, `check_ui_consistency.py` en `OK` y `ng build --configuration production` con **0 errores y 0 advertencias** en ambas ramas.


---

## `[SOP-VAR-01]` Variedad Espejo (*Cold-Start Proxy*) para Variedades sin Curva Histórica (`Top Dollar Pink` → `Top Dollar`) (`staging/terraplan` y `deploy/regional-planning`)

- **Estado:** `Aprobado`
- **Prioridad:** `Alta`
- **Módulos:**
  - `app/models/models.py`, `app/core/database.py`
  - `app/services/curvas_service.py`, `app/services/fenologia_service.py`
  - `api/routers/admin_router.py` (o router de Maestros/Variedades)
  - `frontend-angular/src/app/features/variedades/` (o componente de Maestros/Variedades)
  - *(Aplicar en `staging/terraplan` y replicar en `deploy/regional-planning`.)*

### Problema observado
`Top Dollar Pink` (`variedad_id=43`, `Daisy`, `84` días de ciclo, `16` corte de luz) tiene **`0` curvas históricas** en `historico_curvas`, mientras su variedad hermana `Top Dollar` (`id=12`) tiene **`31` curvas reales**. Hoy, sin variedad espejo, cae al respaldo genérico del tipo de flor o promedio global.

### Solución esperada
1. **Campo `variedad_espejo` en `Variedad` (`models.py` + `database.py`):**
   - Agregar columna `variedad_espejo = Column(String, nullable=True)` en `variedades` + `ALTER TABLE` idempotente en `_ensure_sede_schema`.
   - Inicialización automática idempotente: si existe `'Top Dollar Pink'` con `variedad_espejo IS NULL` y existe `'Top Dollar'`, asignar `variedad_espejo = 'Top Dollar'`.
2. **Herencia y *Shrinkage* en Curvas y Fenología (`curvas_service.py`, `fenologia_service.py`):**
   - Cuando una variedad tenga `0` ciclos propios en `historico_curvas` y posea `variedad_espejo`, usar la curva histórica normalizada y los requerimientos térmicos (`gdd_veg_req`, `gdd_rep_req`) de la `variedad_espejo` (respetando el `dias_ciclo` y `corte_luz` propios de la variedad hija).
   - Cuando tenga entre `1` y `4` ciclos propios (`n < 5`), mezclar gradualmente (*Shrinkage* `peso_propio = n / 5.0`) su curva real con la de `variedad_espejo` hasta alcanzar `n >= 5` ciclos propios.
3. **UI en Maestros → Variedades:**
   - Mostrar y permitir seleccionar opcionalmente `Variedad Espejo (sin curva)` en el formulario/tabla de Variedades.

### Criterios de aceptación
- [ ] `Top Dollar Pink` proyecta usando la curva de `Top Dollar` (`31` ciclos) mientras completa sus primeros ciclos propios en Camas Piloto.
- [ ] Desde Maestros → Variedades se puede asignar o cambiar `variedad_espejo` en cualquier variedad.
- [ ] `pytest`, `check_ui_consistency.py` en `OK` y `ng build --configuration production` con **0 errores y 0 advertencias** en ambas ramas.


---

## `[SOP-CURV-01]` Curvas Fenológicas Robustas: Mediana en Inicio, Descomposición Forma–Escala (*Shape–Scale*) y Ponderación Estacional (`staging/terraplan` y `deploy/regional-planning`)

- **Estado:** `Aprobado`
- **Prioridad:** `Alta`
- **Módulos:**
  - `app/services/forecast_service.py` (`calcular_curvas_dinamicas`)
  - *(Aplicar en `staging/terraplan` y replicar en `deploy/regional-planning`.)*

### Problema observado
En `app/services/forecast_service.py` (`calcular_curvas_dinamicas`):
1. `dia_inicio_nuevo` y `dia_inicio_hist` usan `.mean()`, siendo sensibles a lotes atípicos extremos.
2. `c1..c15` se promedian directamente como `tallos_corte_i / plantas`, mezclando la forma temporal de la campana de corte con caídas puntuales de aprovechamiento.
3. `df_var_all.tail(ciclos_var)` pondera únicamente los últimos `N` ciclos cronológicos sin considerar estacionalidad (misma época del año anterior).

### Solución esperada
1. **Mediana robusta para días a inicio (`dia_inicio`):**
   - Reemplazar `.mean()` por `.median()` (con respaldo a `round(median)`) tanto en `dia_inicio_hist` como en `dia_inicio_nuevo` para evitar que un lote atípico desplace el inicio de cosecha.
2. **Descomposición *Shape–Scale* (Forma normalizada × Aprovechamiento):**
   - Calcular la distribución porcentual de cortes (`shape_i = corte_i / sum(cortes)` por ciclo con `sum(cortes) > 0`, ponderada por tallos/plantas válidas) separada del aprovechamiento (`aprov_suav = sum(tallos) / sum(plantas)`).
   - Reconstruir `curva_suav['c{i}'] = shape_suav[i] * aprov_suav`, garantizando que `sum(c1..c15) == aprov_suav` y evitando que pérdidas sanitarias puntuales distorsionen la forma temporal de la curva.
3. **Ponderación estacional (*Seasonal EWMA*):**
   - Cuando exista histórico suficiente (`len(df_var_all) > ciclos_var`) con fecha de siembra, incluir una mezcla suave (ej. `20%` sobre el bloque histórico) de los ciclos del **mismo trimestre / ventana estacional** (`±6` semanas del año en `FechaSiembra`) al calcular `aprov_hist` y `shape_hist`, para no arrastrar sesgos de invierno a verano o viceversa.
4. **Backtesting / Verificación:**
   - Agregar prueba unitaria en `tests/test_sop_curv_01.py` validando: (a) inmunidad de `dia_inicio` ante un outlier, (b) invariante `sum(c1..c15) == aprov` (tolerancia `1e-6`), y (c) compatibilidad con `variedad_espejo` (`[SOP-VAR-01]`) y todos los módulos consumidores (`Enraizamiento`, `MVA`, `Balance`).

### Criterios de aceptación
- [ ] `calcular_curvas_dinamicas` usa mediana en `dia_inicio`, descomposición *Shape–Scale* (`sum(c1..c15) ≈ aprov`) y mezcla estacional cuando hay histórico suficiente.
- [ ] `pytest tests/test_sop_curv_01.py tests/test_sop_var_01.py tests/test_sop_ml_04.py tests/test_movil_pilotos_crud.py -v` pasa al 100% en ambas ramas.


---

## `[SOP-ML-05]` Reconciliación de Varianza Agregada en Banda Conformal `P10–P90` (`T1 < T2 < T3`) (`staging/terraplan` y `deploy/regional-planning`)

- **Estado:** `Aprobado`
- **Prioridad:** `Alta`
- **Origen:** Hallazgo de Oficina (`b3b9c26`, `laboratorio/hallazgo_banda_conformal_balance.md`)
- **Módulos:**
  - `app/services/ml_forecast_service.py` (`obtener_bandas_conformal_balance`)
  - `frontend-angular/src/app/features/balance-sop/balance-sop.component.ts`
  - *(Aplicar en `staging/terraplan` y replicar en `deploy/regional-planning`.)*

### Problema observado
En `app/services/ml_forecast_service.py` (`obtener_bandas_conformal_balance`), para las primeras 13 semanas en `ml_predicciones_hibridas` (`S202653`–`S202712`), se suman linealmente los extremos `SUM(tallos_ml_p10)` y `SUM(tallos_ml_p90)` de ~30 variedades (asumiendo correlación `+1`), saturando los topes `-45% / +50%` en **T1 (Campo)** y luego cayendo bruscamente a `±27%` en `S202713` (incertidumbre invertida). Además, `oferta_p90` alcanza `~987k` en `S202704` y aplana la escala del eje Y hasta `1,250k`.

### Solución esperada
1. **Conformalización progresiva agregada (`ml_forecast_service.py`):**
   - Calcular la banda conformal semanal a nivel agregado usando **varianza reconciliada** ($\sqrt{\sum \sigma_i^2}$ sobre los semianchos por variedad en lugar de suma lineal $\sum \sigma_i$) combinada con el error/WAPE histórico agregado *out-of-sample*, garantizando crecimiento monótono por horizonte: **`Tramo 1 (Campo) < Tramo 2 (Enraiz.) < Tramo 3 (Pedido MVA)`** (sin salto abrupto en la semana 13).
   - Referencia de amplitud saludable: ~`±8–12%` en `T1`, ~`±12–18%` en `T2`, ~`±18–25%` en `T3` (acotada para evitar picos irreales).
2. **Escala visual equilibrada (`balance-sop.component.ts`):**
   - Mantener `yMax` limpio (protegido para que `oferta_p90` no comprima verticalmente la curva principal de oferta/plan).
3. **Pruebas:**
   - Agregar aserción en `tests/test_sop_ml_04.py` (o `test_sop_ml_05.py`) verificando que el semiancho relativo promedio en `T1 <= T2 <= T3` y sin salto negativo al cruzar la semana 13.

### Criterios de aceptación
- [ ] En `/api/m03/balance?horizonte=52`, la amplitud relativa de `P10–P90` crece suavemente (`T1 < T2 < T3`) y desaparece el `-45% / +50%` en T1 y el escalón en `S202713`.
- [ ] La gráfica de **Balance Oferta vs. Plan** mantiene una escala Y cómoda sin achatar las curvas principales.
- [ ] `pytest`, `check_ui_consistency.py` en `OK` y `ng build --configuration production` con **0 errores y 0 advertencias** en ambas ramas.


---

## `[SOP-CAL-02]` Penalización de Sesgo (*Bias*) y Alineación Estacional/`median()` en Calibrador (`calibracion_service.py`) (`staging/terraplan` y `deploy/regional-planning`)

- **Estado:** `Aprobado`
- **Prioridad:** `Media`
- **Módulos:**
  - `app/services/calibracion_service.py` (`ejecutar_iteraciones_segmentadas_por_flor`)
  - *(Aplicar en `staging/terraplan` y replicar en `deploy/regional-planning`.)*

### Problema observado
En `app/services/calibracion_service.py`:
1. `_evaluar_punto` optimiza únicamente `score_v` basado en error absoluto (`WAPE` 70% holdout + 30% train), pudiendo elegir combinaciones con buen WAPE pero sesgo sistemático (`bias_v`) alto.
2. `hist_cache` usa todavía `Dias_Inicio.mean()` (líneas `272`, `286`) y no aplica la mezcla estacional `±6` semanas de `[SOP-CURV-01]` sobre `aprov_hist` al simular `aprov_suav`.

### Solución esperada
1. **Penalización suave de sesgo en `_evaluar_punto`:**
   - Calcular `score_v = wape_compuesto + 0.15 * abs(bias_v)` (conservando `wape_v` y `bias_v` reportados sin alterar su significado en UI/KPIs).
2. **Alineación exacta con `[SOP-CURV-01]` en `hist_cache`:**
   - Reemplazar `.mean()` por `.median()` en `d_ini_hist` y `d_n`.
   - Cuando `FechaSiembra` esté disponible y `len(df_v) > N`, aplicar la misma mezcla estacional `±6` semanas (`20%` sobre el bloque histórico `aprov_hist`) que usa `forecast_service.py`.
3. **Prueba unitaria:**
   - Agregar `tests/test_sop_cal_02.py` verificando que `score_v` penaliza un empate de WAPE con mayor `|bias|` y que `Dias_Inicio` usa mediana inmune a outliers.

### Criterios de aceptación
- [ ] `calibracion_service.py` usa `median()` en `Dias_Inicio`, mezcla estacional `±6` semanas en `aprov_hist` y `0.15 * abs(bias_v)` en `score_v`.
- [ ] `pytest tests/test_sop_cal_02.py tests/test_sop_curv_01.py tests/test_sop_var_01.py tests/test_sop_ml_04.py tests/test_movil_pilotos_crud.py -v` pasa al 100% en ambas ramas.


---

## `[SOP-LOGIC-06]` Estacionalidad por `woy_siembra`, Reabsorción Cercana en Capacidad Finita y Aislamiento `sede_id` Conformal (`staging/terraplan` y `deploy/regional-planning`)

- **Estado:** `Abierto`
- **Prioridad:** `Alta`
- **Origen:** Hallazgos de Oficina (`73dca7d`, `laboratorio/hallazgo_logica_estacional_y_capacidad.md`)
- **Módulos:**
  - `app/services/forecast_service.py`
  - `app/services/capacidad_finita_service.py`
  - `app/services/ml_forecast_service.py`
  - `frontend-angular/src/app/features/balance-sop/balance-sop.component.ts`
  - *(Aplicar en `staging/terraplan` y replicar en `deploy/regional-planning`.)*

### Solución esperada
1. **Estacionalidad por `woy_siembra` (`forecast_service.py`):**
   - Evitar aplicar la estacionalidad de `date.today()` (ej. diciembre) a pedidos futuros de mitad de año (Tramo 3). Crear `obtener_curva_estacional(variedad, woy_siembra)` (con caché por `(variedad, woy_siembra)`) usando la semana ISO de `FechaSiembra` del lote/pedido en lugar de `date.today()` para proyecciones de siembras futuras.
2. **Reabsorción en Capacidad Finita (`capacidad_finita_service.py` + `balance-sop.component.ts`):**
   - En `semanas_sugeridas_reabsorcion`, priorizar semanas con holgura **cercanas** a la semana saturada (`±1` a `±2` semanas primero) e indicar si es adelanto o atraso.
   - Aclarar en el banner de `Balance S&OP` que son *"semanas con holgura física en suelo (validar impacto en fecha de cosecha/fiesta)"*.
3. **Conformal `P10–P90` (`ml_forecast_service.py` + `balance-sop.component.ts`):**
   - Agregar filtro `sede_id` en la consulta SQL a `ml_predicciones_hibridas` dentro de `obtener_bandas_conformal_balance`.
   - Aclarar en el tooltip de la gráfica: *"Incertidumbre creciente por horizonte (P10–P90)"*.

### Criterios de aceptación
- [ ] Un pedido con `FechaSiembra` en mitad de año usa estacionalidad de esa época (`woy_siembra`) y no la de `date.today()`.
- [ ] `semanas_sugeridas_reabsorcion` prioriza proximidad a la semana saturada y el banner aclara que es holgura física en suelo.
- [ ] `pytest` completo pasa al 100% en ambas ramas.

---

## `[UX-AUDIT-01]` Corrección de Gráficos/Tablas, Botón Directo Exportar (Sin `⋮` Redundante) y Lenguaje Simple (`staging/terraplan` y `deploy/regional-planning`)

- **Estado:** `Abierto`
- **Prioridad:** `Alta`
- **Origen:** Auditoría Visual Chrome (`1440×900`) + Auditoría UX Oficina (`73dca7d`, `laboratorio/auditoria_ux_fricciones_y_botones.md`)
- **Módulos:** `curvas`, `capacidad-ocupacion`, `precision-calibracion`, `balance-sop`, `enraizamiento`, `pedido-mva`, `mipe`, `parametrizacion`, `cluster-regional`, `auth.service.ts`

### Solución esperada
1. **Bugs visuales en gráficos y tablas (🔴):**
   - **`/curvas`:** Mostrar todas las filas (`Cushion`, `Daisy`, `Novelty` y `TOTAL / PROM.`) sin ocultarlas tras un corte de altura; corregir el subtítulo cortado (`"Curva vigente por flor..."`) y dar margen al título del eje X (`Días de Vida`) para que no choque con `79`/`80`.
   - **`/capacidad-ocupacion`:** Alinear **Bloque 07** entre el gráfico y la tabla *Censo Real por Bloque*; resaltar la fila `Total Comercial`; alinear los colores de leyenda con las líneas en *Ocupación Semanal Proyectada*.
   - **`/precision-calibracion`:** Alinear colores de leyenda con líneas en *Comparativo 2025 vs 2026*; evitar superposición de `Meta 20,0%` sobre la barra `Global`; diferenciar texto de badge cuando el nivel/color difiere (`Cushion` vs `Novelty`).
   - **`/balance-sop`:** Eliminar el warning de ECharts por leyenda huérfana `Plan Inicial (Original)` cuando esa serie no existe y unificar el nombre (`Plan Ajustado` / `Plan Maestro`).
   - **`/enraizamiento`:** Corregir el cálculo de `Saldo Disponible` (`Superávit Cobertura: 13.712%` por denominador desfasado) y evitar que la columna `OBSERVACIONES` quede cortada a la derecha.
2. **Fricciones de botones y filtros (Oficina `73dca7d`):**
   - Reemplazar `app-more-menu` (`⋮`) por un **botón directo de Exportar** (1 clic, ícono descarga o texto corto) en las vistas donde es la única acción, eliminando la doble barra apilada `[Filtros ▾] [⋮]` en `Balance S&OP` y mostrando visible el horizonte activo (`14 sem. / 52 sem.`).
   - En `cluster-regional`, sacar el `<select>` único de dentro de `Filtros ▾` a la barra inline.
3. **Lenguaje simple, limpieza y red (🟡):**
   - Quitar jerga técnica/interna visible: `(SQLite)` en `/precision-calibracion`; `White-Label`, `Piedra S&OP` y la barra CSS `#EA580C · Paleta: salvia · light` en `/parametrizacion`; `Sugerencia LRU` y `BNINE` (usar nombre claro o tooltip) en `/mipe`; aclarar `WF` / `PER4`.
   - En `/pedido-mva`, ocultar la columna `VARIEDAD` cuando todas las filas sean `-` (agrupación por Flor + Color).
   - En `AuthService`, cachear/compartir `/api/auth/me` (`shareReplay(1)`) para evitar `4–7` llamadas repetidas por navegación.

### Criterios de aceptación
- [ ] `0` warnings de ECharts y `0` errores de consola en las 10 vistas.
- [ ] Todos los gráficos coinciden en colores de leyenda y series, y todas las tablas muestran sus filas completas (incluyendo Daisy/Novelty en `/curvas` y Bloque 07 en `/capacidad-ocupacion`).
- [ ] Ninguna pantalla usa `⋮` para una sola acción ni expone términos técnicos internos (`SQLite`, `White-Label`, `LRU`, `#EA580C`).
- [ ] `check_ui_consistency.py` en `OK` y `ng build --configuration production` con **0 errores y 0 advertencias** en ambas ramas.
