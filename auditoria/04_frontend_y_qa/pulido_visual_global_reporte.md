# Reporte de Pulido Visual Global por Módulo

- **Fecha:** 2026-12-24
- **Rama de trabajo:** `audit/prod-review-sop` (desde `main` `b24e727`)
- **Tag de resguardo:** `pre-audit-sop-2026-12` (intacto)
- **Respaldo congelado:** `backups/planeacion_pre_audit_20261223.db` (`SHA-256: 44EB28CA2FE66F5656AD113AEF74BA7D8C715B32794961EE0FFD4E1118010289`, intacto)

---

## 1. Ajustes aplicados por módulo

- `precision-calibracion.component.ts`: migradas las cargas de *Camas Piloto* y *Recepción Diaria* a `<app-excel-upload-btn>` (con vista previa y modal de confirmación) + `ToastService` en cargas y calibración ML.
- `parametrizacion.component.ts`: reemplazado el modal artesanal `confirm-backdrop` por `ConfirmModalService` en eliminación de cultivos + conectado `ToastService` en `toast()`.
- `curvas.component.ts`: campo `Gabela riesgo (%)` unificado con `.apex-input`, cabecera compacta `.u-mb-6` + `.u-flex-row`, y `ToastService` al guardar *Corte Luz*.
- `enraizamiento.component.ts`: conectado `ToastService` en `setMsg()` y unificado el `tfoot` del modal MO con `.u-tot-row`.
- `usuarios.component.ts`: conectado `ToastService` en `toast()`.
- `capacidad-ocupacion.component.ts`: limpiados los `style=""` repetidos en los campos del modal Bloque 07 hacia `.b07-fld`.
- `pedido-mva.component.ts`: reemplazados los `style="color: var(--ibcs-critical)"` por `.u-text-danger` en `styles.scss`.
- `login.component.ts` + `styles.scss`: consolidados los estilos del monograma white-label en `.wl-badge` / `.wl-badge-lg` y `.wl-card-*` sin exceder el presupuesto SCSS del componente.

---

## 2. Verificación

- `.\.venv\Scripts\python.exe scripts\check_ui_consistency.py`: **`UI Consistency Check OK`**.
- `.\.venv\Scripts\python.exe -m pytest tests\test_mejoras_cierre_sop.py` sobre clon aislado (`tmp/planeacion_vis.db`, eliminado al cerrar): **`4 passed`** (`7.46 s`).
- `npx ng build --configuration production` (`frontend-angular/`): **`0` errores y `0` warnings** (`29.259 s`).
- **CI remoto:** Pendiente de ejecución en PR #33 hacia `main`.
