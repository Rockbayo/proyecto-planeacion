# Reporte de Eliminación de Globos y Notificaciones Redundantes

- **Fecha:** 2026-12-24
- **Rama de trabajo:** `audit/prod-review-sop` (desde `main` `5051e04`)
- **Tag de resguardo:** `pre-audit-sop-2026-12` (intacto)
- **Respaldo congelado:** `backups/planeacion_pre_audit_20261223.db` (`SHA-256: 44EB28CA2FE66F5656AD113AEF74BA7D8C715B32794961EE0FFD4E1118010289`, intacto)

---

## 1. Redundancias eliminadas

| Módulo | Cambio aplicado |
| :--- | :--- |
| `actas.component.ts` | Eliminado el globo superior `@if (msg())` (cubierto por `ToastService`) y el globo duplicado `100% Equilibrado / X desbalance(s)` en `Validador de Mezclas` (ya mostrado en el KPI #3 `Integridad de Mezclas`). |
| `parametrizacion.component.ts` | Eliminado el globo superior `@if (msg())` (cubierto por `ToastService`). |
| `usuarios.component.ts` | Eliminado el globo superior `@if (msg())` (cubierto por `ToastService`). |
| `corte-diario.component.ts` | Eliminado el globo duplicado `@if (msg())` en `Configuración de Temporadas` y conectado `setStatus()` a `ToastService`. |
| `curvas.component.ts` | Eliminado el globo duplicado `@if (saveMsg())` en catálogo (cubierto por `ToastService`). |
| `precision-calibracion.component.ts` | Limitado el globo `uploadMsg()` únicamente al estado activo de carga/calibración (`calLoading() \|\| uploadingPiloto() \|\| uploadingRecep()`), evitando duplicar el `ToastService` final. |

---

## 2. Verificación

- `.\.venv\Scripts\python.exe scripts\check_ui_consistency.py`: **`UI Consistency Check OK`**.
- `.\.venv\Scripts\python.exe -m pytest tests\test_mejoras_cierre_sop.py` sobre clon aislado (`tmp/planeacion_red.db`, eliminado al cerrar): **`4 passed`** (`7.21 s`).
- `npx ng build --configuration production` (`frontend-angular/`): **`0` errores y `0` warnings** (`22.977 s`).
- **CI remoto:** Pendiente de ejecución en PR #38 hacia `main`.
