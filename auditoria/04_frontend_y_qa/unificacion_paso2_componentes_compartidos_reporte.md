# Reporte de Unificación UI — Paso 2: Componentes Compartidos (`ToastService` y `ExcelUploadBtnComponent`)

- **Fecha:** 2026-12-24
- **Rama de trabajo:** `audit/prod-review-sop` (desde `main` `a3801bd`)
- **Tag de resguardo:** `pre-audit-sop-2026-12` (intacto)
- **Respaldo congelado:** `backups/planeacion_pre_audit_20261223.db` (`SHA-256: 44EB28CA2FE66F5656AD113AEF74BA7D8C715B32794961EE0FFD4E1118010289`, intacto)

---

## 1. Piezas compartidas creadas

| Pieza | Ruta | Responsabilidad |
| :--- | :--- | :--- |
| `ToastService` | `frontend-angular/src/app/shared/toast/toast.service.ts` | Cola reactiva (`success`, `warning`, `error`, `info`) con autocierre y cierre manual. |
| `ToastHostComponent` | `frontend-angular/src/app/shared/toast/toast-host.component.ts` | Contenedor flotante único montado en `apex-shell.component.ts`. |
| `ExcelUploadBtnComponent` | `frontend-angular/src/app/shared/excel-upload-btn/excel-upload-btn.component.ts` | Encapsula selección `.xlsx/.xls`, `previewExcelUpload()`, `ConfirmModalService`, estado de carga y feedback por `ToastService`. |

---

## 2. Módulos migrados

- `apex-shell.component.ts`: montaje global de `<app-toast-host />`.
- `corte-diario.component.ts`: reemplazo de carga manual de Recepción Diaria por `<app-excel-upload-btn>` + notificaciones `ToastService`.
- `capacidad-ocupacion.component.ts`: reemplazo de carga manual de Siembra Actual por `<app-excel-upload-btn>` + `ToastService`.
- `actas.component.ts`: reemplazo de carga manual de Plan Semanal por `<app-excel-upload-btn>` + `ToastService`.

---

## 3. Verificación

- `npx ng build --configuration production` (`frontend-angular/`): **`0` errores** (`10.898 s`).
- `.\.venv\Scripts\python.exe -m pytest tests\test_mejoras_cierre_sop.py` sobre clon aislado (`tmp/planeacion_paso2.db`, eliminado al cerrar): **`4 passed`** (`3.89 s`).
- **CI remoto:** Pendiente de ejecución en PR #28 hacia `main`.
