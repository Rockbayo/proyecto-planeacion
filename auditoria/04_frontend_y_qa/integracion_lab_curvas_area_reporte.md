# Reporte de Integración Lab → Main (`Curvas`, `Área 52s` y Verificación de Layout)

- **Fecha:** 2026-12-24
- **Rama origen:** `origin/lab/prod-sop` (`8613e1e` / feature `8e16698`)
- **Rama destino:** `audit/prod-review-sop` → `main` (desde `5c1eb93`)
- **Tag de resguardo:** `pre-audit-sop-2026-12` (intacto)
- **Respaldo congelado:** `backups/planeacion_pre_audit_20261223.db` (`SHA-256: 44EB28CA2FE66F5656AD113AEF74BA7D8C715B32794961EE0FFD4E1118010289`, intacto)

---

## 1. Cambios integrados desde `lab/prod-sop` (`8e16698`)

- `api/routers/corte_curvas_actas_router.py`: cálculo por flor de `area_m2`, `prod_real_tm2`, `ciclo_exacto_sem` (`(dia_inicio + 14) / 7`) y `ciclo_trabajado_sem` (`Variedad.dias_ciclo / 7`) con guardas ante división por cero (`_dens > 0`, `area_m2 > 0`).
- `frontend-angular/src/app/features/curvas/curvas.component.ts`: columnas de ciclo/productividad/gabela (`0–15%`, default `3.0%`), totales ponderados y botón `Copiar para Excel`.
- `frontend-angular/src/app/features/capacidad-ocupacion/capacidad-ocupacion.component.ts`: botón `Copiar Área 52s` en la barra de subtabs de `resumen`.

---

## 2. Pulidos aplicados en la integración y verificación de espacios

1. **Portapapeles resiliente (`copyTextToClipboard` en `formatters.ts`):** fallback con `textarea` + `document.execCommand('copy')` y manejo de errores para contextos HTTP LAN sin permisos de `navigator.clipboard`, usado en `copiarArea52s()` y `copiarPlanParaExcel()`.
2. **Tabla de 11 columnas en `Curvas` sin scroll horizontal:** `min-width` de `Aprovechamiento` reducido (`140px → 110px`) y encabezados compactos (`Prod. Real`, `c/ Gabela (-%)`) con `title` descriptivo.
3. **Compatibilidad multi-cultivo en `copiarPlanParaExcel()`:** conserva `CU / DA / NV` para crisantemo y genera columnas dinámicas si aparecen otras flores.
4. **Auditoría de márgenes y huecos en los 11 módulos:** verificado que todos los módulos declaran `:host { display: flex; flex-direction: column; flex: 1; min-height: 0; }` dentro de `.apex-canvas` y márgenes inferiores consistentes (`10px–12px`), sin espacios muertos.

---

## 3. Verificación

- `npx ng build --configuration production` (`frontend-angular/`): **`0` errores** (`11.640 s`).
- `.\.venv\Scripts\python.exe -m pytest tests\test_mejoras_cierre_sop.py tests\test_balance_precision.py` sobre clon aislado (`tmp/planeacion_lab_merge.db`, eliminado al cerrar): **`6 passed`** (`7.12 s`).
- **CI remoto:** Pendiente de ejecución en PR #25 hacia `main`.
