# Auditoría UX: Botones, Iconografía, Agrupación de Filtros y Fricciones de Navegación

**Fecha:** 2026-12-30  
**Alcance:** Barrido general de `frontend-angular/src/app/features/` y `frontend-angular/src/app/shared/` (solo diagnóstico y recomendaciones; **sin cambios de código aplicados**).

---

## 1. Diagnóstico del Menú `⋮` (`app-more-menu`)

Hoy `app-more-menu` (`frontend-angular/src/app/shared/more-menu/more-menu.component.ts`) se utiliza en **9 módulos (12 instancias)**:
- `actas.component.ts` (x2: Plan Aprobado y Matriz MVA)
- `balance-sop.component.ts` (x2: Balance general y Matriz de Variedades)
- `capacidad-ocupacion.component.ts`
- `corte-diario.component.ts`
- `curvas.component.ts` (x2: Catálogo y Labores)
- `mano-obra.component.ts`
- `plano-poscosecha.component.ts`
- `precision-calibracion.component.ts`
- `usuarios.component.ts`

### Por qué causa fricción hoy
1. **Un menú `⋮` para una sola acción:** en todas las instancias, el popover de `app-more-menu` tiene **un único ítem** (`Exportar .xlsx`). Un menú *kebab* (`⋮`) está pensado para agrupar **2 o más acciones secundarias**. Usarlo para una sola acción:
   - Duplica la interacción (**2 clics** en lugar de 1).
   - Oculta una función de uso frecuente detrás de un ícono genérico.
2. **Doble barra apilada en `Balance S&OP`:** en la pestaña `Matriz Variedades` (y `Brechas`), quedan apilados en la misma esquina derecha dos bloques idénticos `[Filtros ▾] [⋮]`:
   - El superior pertenece a la barra global (horizonte + `exportCsv()`).
   - El inferior pertenece a la tarjeta (filtros de variedad/flor + `exportMatrizCsv()`).
   - Al ser visualmente idénticos, el usuario no distingue cuál `⋮` exporta el balance y cuál la matriz.
3. **Inconsistencia entre módulos:** mientras 9 pantallas esconden exportar en `⋮`, otras muestran botón directo (`Exportar .xlsx` en `pedido-mva` y `campo-suite`; `Descargar Excel` en `precision-calibracion`; `Descargar .xlsx` en `onboarding`).

### Recomendación
- **Reemplazar `app-more-menu` por un botón directo de exportación** cuando sea la única acción disponible:
  - En barras con espacio o doble exportación (como `Balance S&OP`): ícono de descarga + etiqueta corta (`Exportar` / `Exportar matriz`).
  - En tarjetas compactas donde solo hay una tabla evidente: botón **solo-ícono** de descarga (`32×32 px`, mismo tamaño que `mm-trigger`) con `title="Exportar .xlsx"` y `aria-label`. Mantiene el ahorro de espacio de `⋮` pero en **1 solo clic** y con significado inmediato.
- Reservar `⋮` únicamente para pantallas donde realmente existan **2+ acciones secundarias** (ej. *Exportar .xlsx + Imprimir + Configurar columnas*).

---

## 2. Evaluación de la Agrupación de Filtros (`Filtros ▾`)

Actualmente existen **dos patrones distintos** en la aplicación:
- **Popover `Filtros ▾`:** `actas`, `balance-sop` (x3), `cluster-regional`, `dashboard-sop`.
- **Filtros inline:** `curvas`, `pedido-mva`, `plano-poscosecha`, `capacidad-ocupacion`.

### Cuándo sí funciona bien el popover `Filtros ▾`
- Funciona muy bien cuando la tarjeta tiene **3 o más filtros combinados** que no se cambian en cada interacción:
  - `actas.component.ts` (Plan Aprobado: texto + semana + flor).
  - `balance-sop.component.ts` (Matriz Variedades: texto + flor + checkbox inactivas; Brechas SKU).
  - `dashboard-sop.component.ts` (Vista + horizonte + rango + flor).

### Dónde la agrupación en `Filtros ▾` genera fricción
1. **`cluster-regional.component.ts` (sobre-agrupación):** mete **un único `<select>`** (*Criterio de comparación*) dentro de `Filtros ▾`. Obliga a **3 clics** (abrir popover → abrir select → elegir + cerrar) para algo que cabe directo como `<select>` o *segmented control* en la barra.
2. **`balance-sop.component.ts` (doble `Filtros ▾` + ocultamiento de estado):**
   - El selector global de **Horizonte** (`14 sem. / 52 sem. / Rango`) está oculto dentro de `Filtros ▾` en la barra de subtabs. Al estar cerrado, el usuario no ve a simple vista si está mirando 14 semanas, 52 o un rango personalizado (solo aparece un contador `1`).
   - En `Matriz Variedades` y `Brechas`, ese `Filtros ▾` global queda justo encima del `Filtros ▾` propio de la tarjeta.
3. **Falta de lectura rápida de filtros activos:** cuando cualquier `filter-popover` se cierra, solo muestra un número (`1`, `2`), obligando a reabrirlo para recordar qué flor o semana está filtrada.

### Regla recomendada para toda la app
- **1 control de vista/criterio** (ej. Horizonte `14 / 52 / Rango` o Criterio en `cluster-regional`): **siempre visible inline** (*segmented control* o `<select>` compacto), nunca dentro de `Filtros ▾`.
- **2+ filtros de tabla** (búsqueda + selects): inline si la barra tiene espacio; **popover `Filtros ▾` solo a partir de 3+ controles**.
- **Chips de resumen:** cuando haya filtros aplicados dentro de un popover cerrado, mostrar etiquetas cortas removibles (`Flor: Cushion ×`, `Desde S2701 ×`) junto al botón limpiar.

---

## 3. Botones Candidatos a Íconos vs Botones que Deben Mantener Texto

| Categoría / Acción | Ubicación observada | Recomendación UX |
|---|---|---|
| **Exportar `.xlsx`** | `app-more-menu` (9 vistas), `pedido-mva`, `campo-suite`, `precision-calibracion` | **Botón directo con ícono de descarga** (solo ícono con tooltip en toolbars compactas, o ícono + texto corto donde conviven 2 exportaciones). |
| **Actualizar / Refrescar** | `cluster-regional` (`Actualizar`), `movil-campo` (`Actualizar`) | **Solo ícono** (`↻`) con tooltip `"Actualizar datos"`. Patrón universal que ahorra espacio. |
| **Imprimir** | `enraizamiento`, `precision-calibracion`, `plano-poscosecha` | **Solo ícono** de impresora cuando comparte barra con Exportar; mantener texto solo si hay dos impresiones distintas (`Imprimir QR Lote` vs `Imprimir QR Piloto` en `plano-poscosecha`). |
| **Editar fila** | `parametrizacion` (x5), `plano-poscosecha`, `movil-campo` | **Solo ícono** de lápiz (`✎`) en tablas y cabeceras de tarjeta de configuración. Reduce ruido visual repetitivo. |
| **Eliminar fila / evento** | `parametrizacion`, `mano-obra`, `corte-diario` (`✕`), `movil-campo` | **Solo ícono** de papelera roja con `title="Eliminar"` (en `corte-diario` unificar `✕` por papelera para no confundir con "cerrar"). |
| **Limpiar filtros** | `filter-clear-pill` en varios módulos | **Mantener solo ícono** (ya usa embudo tachado); unificar los `Limpiar` de texto suelto (`movil-campo`, `simulador-whatif`) al mismo estilo donde aplique. |
| **Acciones críticas / de flujo** | `Guardar Corte Luz`, `Actualizar Cama`, `Eliminar Rol`, `Procesar y Descargar`, `Confirmar y Descargar Excel` | **Mantener texto claro** (nunca solo ícono en acciones destructivas de bloque o de guardado/confirmación). |

---

## 4. Otras Fricciones Detectadas en el Barrido General

1. **Terminología mezclada para la misma acción:** `Exportar .xlsx`, `Descargar Excel`, `Descargar .xlsx`, `Exportar`, y el botón oculto en `⋮`. Unificar a **un solo verbo e ícono** en toda la aplicación (recomendado: ícono descarga + `Exportar .xlsx`).
2. **Acciones destructivas sin jerarquía homogénea:** en `mano-obra` y `usuarios` (`Eliminar Rol`) el botón eliminar usa `.apex-btn` neutro, mientras en `parametrizacion` usa `.apex-btn.danger` y en `movil-campo` usa `.mv-btn-danger`. Unificar todo borrado bajo la variante `.danger` (o ícono papelera en rojo).
3. **Encabezados sticky con fondo semitransparente (detectado en `Balance S&OP → Matriz Variedades`):** al usar `color-mix(..., transparent)` sobre `th` fijo, las filas numéricas se transparentan detrás del encabezado de semana actual al hacer scroll. Toda celda sticky (`th`, columnas congeladas) debe usar color de mezcla **opaco** (`var(--bg-subtle)` o `var(--bg-surface)`).
4. **Doble contexto de controles en vistas con subtabs:** cuando una pantalla tiene subtabs (`Balance 3 Tramos | Matriz Variedades | Brechas | Plantillas`), evitar colocar controles que solo aplican a una pestaña en la barra global de subtabs o repetir el mismo layout `[Filtros ▾] [⋮]` en la tarjeta hija.

---

## 5. Propuesta de Estándar Visual Único (Resumen para Diseño)

1. **Barra superior / subtabs:** solo navegación de pestañas + controles globales **visibles** (ej. Horizonte `14 / 52 / Rango` como selector segmentado, no escondido).
2. **Cabecera de tarjeta / tabla:**
   - **0–2 filtros:** controles inline.
   - **3+ filtros:** botón `Filtros ▾` + contador + botón limpiar (`filter-clear-pill`) + chips de filtros activos si aplica.
   - **Acciones de salida:** botón directo de **Exportar** (ícono descarga) y, si existe, botón directo de **Imprimir** (ícono impresora).
   - **Menú `⋮`:** eliminar donde solo tenga 1 opción; usar únicamente si hay 2+ acciones secundarias reales.
3. **Tablas operativas:** acciones por fila (`Editar`, `Eliminar`) como botones de ícono uniformes (`lápiz` / `papelera .danger`).
