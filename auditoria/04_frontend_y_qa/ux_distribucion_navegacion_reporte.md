# Reporte UX — Orden Operativo del Menú, Etiquetas, Enlaces Directos y Ancho Útil

- **Fecha:** 2026-12-24
- **Rama de trabajo:** `audit/prod-review-sop` (desde `main` `756eebc`)
- **Tag de resguardo:** `pre-audit-sop-2026-12` (intacto)
- **Respaldo congelado:** `backups/planeacion_pre_audit_20261223.db` (`SHA-256: 44EB28CA2FE66F5656AD113AEF74BA7D8C715B32794961EE0FFD4E1118010289`, intacto)

---

## 1. Mejoras implementadas

| Mejora | Archivo | Detalle |
| :--- | :--- | :--- |
| Orden biológico/operativo del menú `OPERACIÓN & PRECISIÓN` | `frontend-angular/src/app/core/layout/apex-shell.component.ts` | Reordenado a `Abastecimiento MVA` → `Enraizamiento` → `Capacidad & Ocupación` → `Cosecha & Corte Diario` → `Calibración & Precisión`. |
| Etiqueta de 1 línea en sidebar | `frontend-angular/src/app/core/layout/apex-shell.component.ts` | Ítem lateral acortado a `Balance Oferta vs. Plan` (evita salto a 2 líneas), conservando el título completo en `MODULE_META`. |
| Mayor ancho útil en portátiles (`≤ 1180 px`) | `frontend-angular/src/app/core/layout/apex-shell.component.ts` | Umbral de colapso automático del sidebar elevado de `1024 px` a `1180 px`, liberando `~188 px` horizontales para tablas y gráficos. |
| Enlaces directos desde el aviso de actualización | `frontend-angular/src/app/features/dashboard-sop/dashboard-sop.component.ts` | Cada fuente pendiente en el banner de Resumen Ejecutivo enlaza directamente a su `ruta_ui` vía `RouterLink`. |

---

## 2. Verificación

- `npx ng build --configuration production` (`frontend-angular/`): **`0` errores** (`10.817 s`).
- `.\.venv\Scripts\python.exe -m pytest tests\test_mejoras_cierre_sop.py` sobre clon aislado (`tmp/planeacion_ux2.db`, eliminado al cerrar): **`4 passed`** (`3.51 s`).
- **CI remoto:** Pendiente de ejecución en PR #26 hacia `main`.
