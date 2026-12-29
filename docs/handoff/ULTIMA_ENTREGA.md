# Informe de Entrega — Cierre `PIL-SYNC-01` (Tarjeta Visible `Plano de Camas Piloto` en `Foco`)

- **Rama:** `feat/terraplan-premium`
- **Commits locales:** `19f087d` (backend Neyman + publicación `/movil`) y `931deea` (tarjeta visible en `tab() === 'foco'`)
- **Alcance:** Renderizado visible de la tarjeta **Plano de Camas Piloto (Neyman + Dispersión)** dentro de `Foco de Camas Piloto (WAPE)` en `precision-calibracion.component.ts` junto a la tabla de Foco por Variedad, con resumen de camas vs. tope, tabla con scroll interno y botones visibles **Previsualizar**, **Re-sortear** y **Publicar a `/movil`**.

---

## 1. Resumen de Cambios Implementados (`931deea`)

- **`frontend-angular/src/app/features/precision-calibracion/precision-calibracion.component.ts`:**
  - `.foco-grid` en `grid-template-columns: 1fr 1fr; gap: 12px; flex: 1 1 0%; min-height: 0;` (1 columna en `<= 1100px`), `.foco-card` con `flex: 1 1 0%; min-height: 0; overflow: hidden;` y `.foco-scroll` con scroll interno.
  - Tarjeta visible **Plano de Camas Piloto (Neyman + Dispersión)** mostrando `total_camas / max_camas_activas`, `max_camas_bloque`, cantidad de bloques, botones **Previsualizar**, **Re-sortear** y **Publicar a `/movil`**, y tabla de las camas seleccionadas.
  - Agregado signal `planoLoading` para estado de carga durante `Re-sortear`.

---

## 2. Archivos Modificados (`931deea`)

- `frontend-angular/src/app/features/precision-calibracion/precision-calibracion.component.ts`

---

## 3. Resultados de Verificación

| Verificación | Comando | Resultado |
|---|---|---|
| Consistencia UI | `..\proyecto-planeacion\.venv\Scripts\python.exe scripts/check_ui_consistency.py` | **OK** (`0 duplicados base ni estilos inline prohibidos`) |
| Build Producción Angular | `npx ng build --configuration production` | **OK** (exit code `0`, **0 errores, 0 warnings**, `17.681 s`) |
| Pruebas Backend (`19f087d`) | `..\proyecto-planeacion\.venv\Scripts\python.exe -m pytest tests/test_pil_sync_plano_oficial.py tests/test_movil_pilotos_crud.py tests/test_rbac_movil_apk.py -q` | **6 passed** in `6.12s` |

---

## 4. Qué debe inspeccionar / validar el Auditor

1. En `/precision-calibracion` → pestaña **Foco de Camas Piloto (WAPE)**, confirmar que aparecen lado a lado el Foco por Variedad y la tarjeta **Plano de Camas Piloto** con botones **Previsualizar**, **Re-sortear** y **Publicar a `/movil`**, manteniendo `gapPx === 12px` y `docHasVScroll === false`. *(Commits locales en `feat/terraplan-premium`, sin `git push`).*
