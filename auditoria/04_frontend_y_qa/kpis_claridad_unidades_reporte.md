# Reporte de Claridad y Unidades en Tarjetas KPI

- **Fecha:** 2026-12-24
- **Rama de trabajo:** `audit/prod-review-sop` (desde `main` `60d8d09`)
- **Tag de resguardo:** `pre-audit-sop-2026-12` (intacto)
- **Respaldo congelado:** `backups/planeacion_pre_audit_20261223.db` (`SHA-256: 44EB28CA2FE66F5656AD113AEF74BA7D8C715B32794961EE0FFD4E1118010289`, intacto)

---

## 1. Ajustes aplicados

| Módulo | Cambio aplicado |
| :--- | :--- |
| `precision-calibracion.component.ts` | `Bias` → `Sesgo`, `α=` → `Peso hist. α=`, `recep.` → `registros`. |
| `pedido-mva.component.ts` | `46 band. 112` → `46 bandejas × 112 alvéolos`. |
| `dashboard-sop.component.ts` | Unidad `tallos` añadida en subtítulos de `Meta:` y `Plan:`. |
| `actas.component.ts` | Unidad `tallos` añadida en subtítulos de `Prom/sem:` y `San Valentín:`. |
| `usuarios.component.ts` | Reemplazada tarjeta redundante `Total de Cuentas` por `Eventos de Auditoría` (conservando `Cuentas Activas` `activas / total`). |

---

## 2. Verificación

- `.\.venv\Scripts\python.exe scripts\check_ui_consistency.py`: **`UI Consistency Check OK`**.
- `.\.venv\Scripts\python.exe -m pytest tests\test_mejoras_cierre_sop.py` sobre clon aislado (`tmp/planeacion_kpi.db`, eliminado al cerrar): **`4 passed`** (`3.62 s`).
- `npx ng build --configuration production` (`frontend-angular/`): **`0` errores y `0` warnings** (`11.655 s`).
- **CI remoto:** Pendiente de ejecución en PR #36 hacia `main`.
