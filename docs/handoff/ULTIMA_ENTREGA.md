# Informe de Entrega — Tickets `CAM-POS-01`, `CAM-ENR-01`, `MOV-UX-01` y `MOV-UX-02`

- **Rama:** `feat/terraplan-premium`
- **Commits locales:** `ebf0f53` (`CAM-POS-01`, `CAM-ENR-01`, `MOV-UX-01`), `1e91c22` (handoff anterior) y `e266508` (`MOV-UX-02`)
- **Alcance:** Scroll interno en `Plano de Siembras Vivo` (`/plano-poscosecha`) y `Enraizamiento → Histórico y Trazabilidad` (`/enraizamiento`), filtro rápido en `/movil → Órdenes MIPE`, layout viewport-locked en `/movil` con cabecera/filtros fijos y limpieza de `DESCONOCIDO`.

---

## 1. Resumen de Cambios Implementados

1. **`[MOV-UX-02]` Cabecera y filtros fijos con scroll exclusivo en la lista de `/movil` (`movil-campo.component.ts` — `e266508`):**
   - `:host` y `.mv-shell` fijados a `height: 100dvh; overflow: hidden;` con `padding: 12px;` y `flex-shrink: 0` en `.mv-header`, `.mv-sync-bar` y `.mv-tabs`.
   - `.mv-body` y `.mv-card` configurados con `flex: 1 1 0%; min-height: 0; overflow-y: auto;` para las 4 pestañas, y `.mv-card.mv-card-fixed` (`overflow: hidden`) en `Órdenes MIPE` para fijar `.mv-card-head` + `.mv-mipe-filters` arriba y dejar el scroll exclusivo en `.mv-list`.
   - Agregados `plagaOrdenMipe(o)` (reemplaza `DESCONOCIDO` o vacío por `Preventivo / General`) y `fracOrdenMipe(o)` (reemplaza `DESCONOCIDO` por `—`).
2. **`[CAM-POS-01]` Scroll interno en `Plano de Siembras Vivo (Cama a Cama)` (`plano-poscosecha.component.ts` — `ebf0f53`):**
   - Aplicada la clase `.pp-fill-card` a la tarjeta `Inventario Vivo por Cama` y `flex-shrink: 0` a `.pp-toolbar` y `.pp-page > .apex-kpi-grid`.
3. **`[CAM-ENR-01]` Ajuste flex en `Enraizamiento → Histórico y Trazabilidad` (`enraizamiento.component.ts` — `ebf0f53`):**
   - Reemplazado `min-height: clamp(280px, 44dvh, 540px)` en `.full-card` (desktop) por `display: flex; flex-direction: column; flex: 1 1 0%; min-height: 0;` y añadido `flex: 1 1 0%; min-height: 0; overflow: auto;` a `.scroll-body`.
4. **`[MOV-UX-01]` Filtro rápido y título limpio en `/movil → Órdenes MIPE` (`movil-campo.component.ts` — `ebf0f53`):**
   - Filtro instantáneo por Bloque, Fecha y texto compatible con caché offline, más `tituloOrdenMipe(o)`.

---

## 2. Archivos Modificados

### Commit `e266508` (`MOV-UX-02`)
- `frontend-angular/src/app/features/movil-campo/movil-campo.component.ts`

### Commit `ebf0f53` (`CAM-POS-01`, `CAM-ENR-01`, `MOV-UX-01`)
- `frontend-angular/src/app/features/plano-poscosecha/plano-poscosecha.component.ts`
- `frontend-angular/src/app/features/enraizamiento/enraizamiento.component.ts`
- `frontend-angular/src/app/features/movil-campo/movil-campo.component.ts`

---

## 3. Resultados de Verificación

| Verificación | Comando | Resultado |
|---|---|---|
| Consistencia UI | `..\proyecto-planeacion\.venv\Scripts\python.exe scripts/check_ui_consistency.py` | **OK** (`0 duplicados base ni estilos inline prohibidos`) |
| Build Producción Angular | `npx ng build --configuration production` | **OK** (exit code `0`, **0 errores, 0 warnings**, `19.068 s`) |

---

## 4. Qué debe inspeccionar / validar el Auditor

1. **`MOV-UX-02` (`/movil`):** Al scrollear en `Órdenes MIPE` (móvil y escritorio), confirmar que `.mv-header`, `.mv-tabs` y `.mv-mipe-filters` permanecen fijos arriba, `docHasVScroll === false`, margen inferior de `12px` y ninguna tarjeta muestra `DESCONOCIDO`.
2. **`CAM-POS-01` (`/plano-poscosecha`):** Confirmar scroll interno en `Plano de Siembras Vivo` y `gapPx === 12px` / `docHasVScroll === false`.
3. **`CAM-ENR-01` (`/enraizamiento`):** Confirmar `gapPx === 12px`, `docHasVScroll === false` y `canvas.scrollHeight === canvas.clientHeight` en `Histórico y Trazabilidad`.
4. **`MOV-UX-01` (`/movil`):** Confirmar filtrado instantáneo por bloque/fecha/texto en `Órdenes MIPE`. *(Commits locales en `feat/terraplan-premium`, sin `git push`).*
