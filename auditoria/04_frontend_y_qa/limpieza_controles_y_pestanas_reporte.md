# Reporte de Limpieza de Controles y Etiquetas de Pestañas

- **Fecha:** 2026-12-24
- **Rama de trabajo:** `audit/prod-review-sop` (desde `main` `e9df5bf`)
- **Tag de resguardo:** `pre-audit-sop-2026-12` (intacto)
- **Respaldo congelado:** `backups/planeacion_pre_audit_20261223.db` (`SHA-256: 44EB28CA2FE66F5656AD113AEF74BA7D8C715B32794961EE0FFD4E1118010289`, intacto)

---

## 1. Ajustes aplicados

| Módulo | Cambio aplicado |
| :--- | :--- |
| `usuarios.component.ts` | Eliminado el botón redundante `Actualizar` en `Bitácora de Auditoría` (la pestaña ya recarga al entrar/editar) y migrado `style="margin-bottom: 8px;"` a `.u-mb-8`. |
| `precision-calibracion.component.ts` | Renombrado `Calibrar ML (2.000 iter.)` → `Recalibrar Modelo` (`Recalibrando...`), quitando el detalle interno de iteraciones. |
| `balance-sop.component.ts` | Acortadas las 4 pestañas a `Balance 3 Tramos`, `Matriz Variedades`, `Brechas (SKU)` y `Plantillas PER13/52`. |

---

## 2. Verificación

- `.\.venv\Scripts\python.exe scripts\check_ui_consistency.py`: **`UI Consistency Check OK`**.
- `.\.venv\Scripts\python.exe -m pytest tests\test_mejoras_cierre_sop.py` sobre clon aislado (`tmp/planeacion_ctrl.db`, eliminado al cerrar): **`4 passed`** (`3.48 s`).
- `npx ng build --configuration production` (`frontend-angular/`): **`0` errores y `0` warnings** (`11.346 s`).
- **CI remoto:** Pendiente de ejecución en PR #39 hacia `main`.
