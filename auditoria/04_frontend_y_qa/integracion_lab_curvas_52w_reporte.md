# Reporte de Integración Lab → Main (`Curvas 52w`, `+3d` Preparación de Cama y Depuración UI)

- **Fecha:** 2026-12-24
- **Rama origen:** `origin/lab/prod-sop` (`cd1a9b4` / feature `6415268`)
- **Rama destino:** `audit/prod-review-sop` → `main` (desde `b7be0bd`)
- **Tag de resguardo:** `pre-audit-sop-2026-12` (intacto)
- **Respaldo congelado:** `backups/planeacion_pre_audit_20261223.db` (`SHA-256: 44EB28CA2FE66F5656AD113AEF74BA7D8C715B32794961EE0FFD4E1118010289`, intacto)

---

## 1. Cambios integrados desde `lab/prod-sop` (`6415268`)

- `api/routers/corte_curvas_actas_router.py`:
  - Separación entre `resumen_flor` del período seleccionado (`7` columnas limpias) y `sop_planeacion_52w` sobre ventana fija de últimas `52` semanas.
  - Inclusión de `DIAS_PREPARACION_CAMA` (`+3d`) en `ciclo_exacto_sem` y cálculo de `prod_real_tm2` restringido a lotes con `_area_m2 > 0`.
- `frontend-angular/src/app/features/curvas/curvas.component.ts`:
  - Distribución lado a lado (`.apex-grid-2`) con la tabla `Resumen por Tipo de Flor` a la izquierda y `Parámetros S&OP para Planeación (Últimas 52 sem.)` a la derecha (`CU / DA / NV` + `Copiar para Excel`).

---

## 2. Depuración aplicada en la integración

- Conservados `copyTextToClipboard()` (con fallback para HTTP LAN y columnas dinámicas multi-cultivo) y `ToastService` en `curvas.component.ts`.
- Eliminado `style="align-items: stretch;"` redundante en `.apex-grid-2` y removida la clase `.u-flex-row` de `.cat-head` para mantener `justify-content: space-between` con el botón `Copiar para Excel` alineado a la derecha.

---

## 3. Verificación

- `.\.venv\Scripts\python.exe scripts\check_ui_consistency.py`: **`UI Consistency Check OK`**.
- `.\.venv\Scripts\python.exe -m pytest tests\test_mejoras_cierre_sop.py tests\test_balance_precision.py` sobre clon aislado (`tmp/planeacion_lab2.db`, eliminado al cerrar): **`6 passed`** (`6.56 s`).
- `npx ng build --configuration production` (`frontend-angular/`): **`0` errores y `0` warnings** (`11.568 s`).
- **CI remoto:** Pendiente de ejecución en PR #35 hacia `main`.
