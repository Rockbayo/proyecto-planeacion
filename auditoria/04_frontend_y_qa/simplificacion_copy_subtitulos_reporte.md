# Reporte de Simplificación de Textos y Subtítulos UI

- **Fecha:** 2026-12-24
- **Rama de trabajo:** `audit/prod-review-sop` (desde `main` `5b8b0cc`)
- **Tag de resguardo:** `pre-audit-sop-2026-12` (intacto)
- **Respaldo congelado:** `backups/planeacion_pre_audit_20261223.db` (`SHA-256: 44EB28CA2FE66F5656AD113AEF74BA7D8C715B32794961EE0FFD4E1118010289`, intacto)

---

## 1. Simplificaciones aplicadas

| Módulo | Cambio aplicado |
| :--- | :--- |
| `apex-shell.component.ts` | Subtítulo de `Usuarios & Roles` simplificado (eliminada sigla `SSOT`). |
| `usuarios.component.ts` | Eliminada jerga técnica (`hash bcrypt`, `SQLite SSOT`) y migrados `style="margin-bottom: 0;"` a `.u-mb-0`. |
| `corte-diario.component.ts` | `"Perfil biológico empírico aprendido de poscosecha (SQLite)"` → `"Distribución diaria aprendida del histórico"`. |
| `parametrizacion.component.ts` | Eliminadas coletillas técnicas (`persistido en servidor`, `sincronizada con el servidor`) y migrados `style="margin-bottom: 0;"` a `.u-mb-0`. |
| `balance-sop.component.ts` | Acortado subtítulo de plantillas PER13/PER52. |
| `enraizamiento.component.ts` | Simplificado subtítulo de trasplante programado. |
| `curvas.component.ts` | `"(fijo, independiente del filtro)"` → `"(ventana fija)"`. |
| `precision-calibracion.component.ts` | Migrados 3 `style="margin-bottom: 0;"` residuales en `card-sub` a `.u-mb-0`. |

---

## 2. Verificación

- `.\.venv\Scripts\python.exe scripts\check_ui_consistency.py`: **`UI Consistency Check OK`**.
- `.\.venv\Scripts\python.exe -m pytest tests\test_mejoras_cierre_sop.py` sobre clon aislado (`tmp/planeacion_copy.db`, eliminado al cerrar): **`4 passed`** (`3.36 s`).
- `npx ng build --configuration production` (`frontend-angular/`): **`0` errores y `0` warnings** (`11.196 s`).
- **CI remoto:** Pendiente de ejecución en PR #37 hacia `main`.
