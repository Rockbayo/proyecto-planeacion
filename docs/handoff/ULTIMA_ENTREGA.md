# Informe de Entrega — Tickets `CAM-POS-01`, `CAM-ENR-01` y `MOV-UX-01`

- **Rama:** `feat/terraplan-premium`
- **Commit local:** `ebf0f53`
- **Alcance:** Corrección de scroll interno en `Plano de Siembras Vivo` (`/plano-poscosecha`) y `Enraizamiento → Histórico y Trazabilidad` (`/enraizamiento`), más filtro rápido y limpieza de `DESCONOCIDO` en `/movil → Órdenes MIPE`.

---

## 1. Resumen de Cambios Implementados

1. **`[CAM-POS-01]` Scroll interno en `Plano de Siembras Vivo (Cama a Cama)` (`plano-poscosecha.component.ts`):**
   - Aplicada la clase `.pp-fill-card` a la tarjeta `Inventario Vivo por Cama` (para que `.pp-tbl-wrap` tome `flex: 1 1 0%; min-height: 0; overflow: auto;` igual que en `Camas Piloto`).
   - Añadido `flex-shrink: 0` en `.pp-toolbar` y `.pp-page > .apex-kpi-grid` para evitar recorte o desbordamiento vertical en `100dvh`.
2. **`[CAM-ENR-01]` Ajuste flex en `Enraizamiento → Histórico y Trazabilidad` (`enraizamiento.component.ts`):**
   - Reemplazado `min-height: clamp(280px, 44dvh, 540px)` en `.full-card` (desktop) por `display: flex; flex-direction: column; flex: 1 1 0%; min-height: 0;`, manteniendo el breakpoint `@media (max-width: 960px)`.
   - Añadido `flex: 1 1 0%; min-height: 0; overflow: auto;` a `.scroll-body` para eliminar el desborde de `3px` sobre el footer.
3. **`[MOV-UX-01]` Filtro rápido y título limpio en `/movil → Órdenes MIPE` (`movil-campo.component.ts`):**
   - Agregado filtro instantáneo compatible con caché offline por **Bloque**, **Fecha** y **búsqueda de texto** (producto, plaga, bloque o FRAC/IRAC) con botón `Limpiar` y contador dinámico en el título.
   - Agregado helper `tituloOrdenMipe(o)` que evita mostrar `DESCONOCIDO` como título de producto, usando el nombre real del producto/ingrediente, `objetivo_plaga` o `Mezcla #...`.

---

## 2. Archivos Modificados (`ebf0f53`)

- `frontend-angular/src/app/features/plano-poscosecha/plano-poscosecha.component.ts`
- `frontend-angular/src/app/features/enraizamiento/enraizamiento.component.ts`
- `frontend-angular/src/app/features/movil-campo/movil-campo.component.ts`

---

## 3. Resultados de Verificación

| Verificación | Comando | Resultado |
|---|---|---|
| Consistencia UI | `..\proyecto-planeacion\.venv\Scripts\python.exe scripts/check_ui_consistency.py` | **OK** (`0 duplicados base ni estilos inline prohibidos`) |
| Build Producción Angular | `npx ng build --configuration production` | **OK** (exit code `0`, **0 errores, 0 warnings**, `17.935 s`) |

---

## 4. Qué debe inspeccionar / validar el Auditor

1. **`CAM-POS-01` (`/plano-poscosecha`):** Verificar que en `Plano de Siembras Vivo (Cama a Cama)` la tabla tiene scroll interno hasta la última cama y `gapPx === 12px` / `docHasVScroll === false`.
2. **`CAM-ENR-01` (`/enraizamiento`):** En `Histórico y Trazabilidad`, confirmar `gapPx === 12px`, `docHasVScroll === false` y `canvas.scrollHeight === canvas.clientHeight`.
3. **`MOV-UX-01` (`/movil` → `Órdenes MIPE`):** Confirmar filtrado instantáneo por bloque/fecha/texto y ausencia de `DESCONOCIDO` como título principal. *(Commit local en `feat/terraplan-premium`, sin `git push`).*
