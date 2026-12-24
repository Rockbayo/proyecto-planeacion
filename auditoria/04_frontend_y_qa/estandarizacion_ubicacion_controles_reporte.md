# Reporte de Estandarización de Ubicación de Controles y Visor PDF

- **Fecha:** 2026-12-24
- **Rama de trabajo:** `audit/prod-review-sop` (desde `main` `84490d0`)
- **Tag de resguardo:** `pre-audit-sop-2026-12` (intacto)
- **Respaldo congelado:** `backups/planeacion_pre_audit_20261223.db` (`SHA-256: 44EB28CA2FE66F5656AD113AEF74BA7D8C715B32794961EE0FFD4E1118010289`, intacto)

---

## 1. Estandarizaciones aplicadas

| Cambio | Archivo(s) | Detalle |
| :--- | :--- | :--- |
| Visor PDF compartido | `shared/pdf-preview-modal/pdf-preview-modal.component.ts`, `capacidad-ocupacion.component.ts`, `enraizamiento.component.ts` | Unificado el modal de vista previa/impresión/descarga PDF (con cierre por `Esc`) para cédulas de cama y planos de enraizamiento/siembra. |
| Carga visible de `Siembra Actual` | `capacidad-ocupacion.component.ts` | `<app-excel-upload-btn>` (`↑ Cargar Siembra Actual`) siempre visible en `.tab-tools` sin depender de abrir la 3.ª pestaña. |
| Orden estándar de acciones y etiquetas | `balance-sop.component.ts`, `curvas.component.ts` | `.header-actions` unificado a `.head-tools`, `Exportar Excel/CSV` unificado a `Exportar CSV`, y acción primaria (`Guardar Corte Luz`) movida al extremo derecho. |
| Enlaces directos en tabla de estado | `parametrizacion.component.ts` | Columna `Módulo` (`Ir →` vía `RouterLink` a `ruta_ui`) en `Estado de Carga de Archivos y Fuentes`. |

---

## 2. Verificación

- `.\.venv\Scripts\python.exe scripts\check_ui_consistency.py`: **`UI Consistency Check OK`**.
- `.\.venv\Scripts\python.exe -m pytest tests\test_mejoras_cierre_sop.py` sobre clon aislado (`tmp/planeacion_ia.db`, eliminado al cerrar): **`4 passed`** (`4.51 s`).
- `npx ng build --configuration production` (`frontend-angular/`): **`0` errores y `0` warnings** (`11.682 s`).
- **CI remoto:** Pendiente de ejecución en PR #34 hacia `main`.
