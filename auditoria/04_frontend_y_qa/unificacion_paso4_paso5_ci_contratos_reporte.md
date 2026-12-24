# Reporte de Unificación UI — Pasos 4 y 5: Contratos Tipados y Candado CI

- **Fecha:** 2026-12-24
- **Rama de trabajo:** `audit/prod-review-sop` (desde `main` `e30e752`)
- **Tag de resguardo:** `pre-audit-sop-2026-12` (intacto)
- **Respaldo congelado:** `backups/planeacion_pre_audit_20261223.db` (`SHA-256: 44EB28CA2FE66F5656AD113AEF74BA7D8C715B32794961EE0FFD4E1118010289`, intacto)

---

## 1. Paso 4 — Contratos tipados en Frontend

- `frontend-angular/src/app/core/models/sop.model.ts`: añadidas las interfaces `IngestaFuenteEstado`, `EstadoIngestasResponse` y `ExcelPreviewResponse`.
- `frontend-angular/src/app/core/services/sop-api.service.ts`: tipados `getEstadoIngestas(): Observable<EstadoIngestasResponse>` y `previewExcelUpload(file): Observable<ExcelPreviewResponse>`.

---

## 2. Paso 5 — Candado automático de consistencia en CI

- `scripts/check_ui_consistency.py`: valida que ningún módulo de `frontend-angular/src/app/features/` vuelva a declarar clases base de `styles.scss` (`.subtabs-wrap`, `.cat-head`, `.card-title`, `.card-sub`, `.head-tools`, `.loading-box`) ni estilos inline prohibidos (`.u-empty-cell`, `.u-err-msg`).
- `.github/workflows/ci.yml`: integrado `python scripts/check_ui_consistency.py` antes de `pytest`.
- Limpieza de las **14** reglas CSS base residuales detectadas en `capacidad-ocupacion`, `curvas`, `enraizamiento`, `parametrizacion`, `pedido-mva`, `precision-calibracion` y `usuarios` (con `.u-mt-8` añadido en `styles.scss`).

---

## 3. Verificación

- `.\.venv\Scripts\python.exe scripts\check_ui_consistency.py`: **`UI Consistency Check OK`** (`0` duplicados base ni estilos inline prohibidos).
- `npx ng build --configuration production` (`frontend-angular/`): **`0` errores** (`10.927 s`).
- **CI remoto:** Pendiente de ejecución en PR #32 hacia `main`.
