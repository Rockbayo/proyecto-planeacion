# Reporte de Unificación UI — Paso 1: Fundación Visual Única (`styles.scss`)

- **Fecha:** 2026-12-24
- **Rama de trabajo:** `audit/prod-review-sop` (desde `main` `d524ba8`)
- **Tag de resguardo:** `pre-audit-sop-2026-12` (intacto)
- **Respaldo congelado:** `backups/planeacion_pre_audit_20261223.db` (`SHA-256: 44EB28CA2FE66F5656AD113AEF74BA7D8C715B32794961EE0FFD4E1118010289`, intacto)

---

## 1. Consolidación en `frontend-angular/src/styles.scss`

Se promovieron a hoja global única las definiciones base que estaban repetidas con variaciones en los módulos:
- **Contenedores y cabeceras:** `.full-card`, `.auto-card`, `.cat-head`, `.card-title`, `.card-sub`, `.tab-meta`.
- **Controles y variantes:** `.apex-input`, `.apex-btn.danger` / `.apex-btn-danger`, `.apex-btn.sm`, `.retry-banner.warn`.

---

## 2. Limpieza de CSS duplicado en módulos

Se eliminaron las definiciones locales redundantes de `.subtabs-wrap`, `.subtabs-bar`, `.tab-tools`, `.full-card`, `.auto-card`, `.scroll-body`, `.compact-tbl`, `.card-title`, `.card-sub`, `.cat-head`, `.head-tools` y `.loading-box` (conservando únicamente los overrides propios de cada pantalla) en:
- `actas.component.ts`
- `balance-sop.component.ts`
- `capacidad-ocupacion.component.ts`
- `corte-diario.component.ts`
- `curvas.component.ts`
- `dashboard-sop.component.ts` (adopta `.retry-banner.warn` sin estilo inline)
- `enraizamiento.component.ts`
- `parametrizacion.component.ts`
- `pedido-mva.component.ts`
- `precision-calibracion.component.ts`
- `usuarios.component.ts`

---

## 3. Verificación

- `npx ng build --configuration production` (`frontend-angular/`): **`0` errores** (`10.488 s`).
- **CI remoto:** Pendiente de ejecución en PR #27 hacia `main`.
