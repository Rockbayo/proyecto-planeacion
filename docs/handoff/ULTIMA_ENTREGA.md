# Informe de Entrega — Fase T5 (Pulido Ejecutivo & Exportación)

- **Rama:** `feat/terraplan-premium`
- **Commit de implementación:** `26e258b`
- **Fase / Alcance:** **Fase T5 — Pulido Ejecutivo & Exportación** (0 warnings `anyComponentStyle`, sparklines de 12 semanas en `KpiCardComponent` + `DashboardSopComponent`, y exportación `.xlsx` en Auditoría `PER 4 / PER 1` y Suite Autónoma de Campo), sin tocar `main` ni `deploy/regional-planning`.

---

## 1. Resumen de Cambios Implementados

1. **0 Warnings `anyComponentStyle` en Build Producción (`apex-shell.component.ts`, `login.component.ts`, `styles.scss`):**
   - Movidas reglas secundarias de shell (`.tp-context-bar`, `.tp-subnav`, `.tp-footer`, `.tp-mobile-drawer`, `.tp-domain-dropdown`, `.tp-drop-item`) a `styles.scss` y compactadas las reglas de `apex-shell.component.ts` y `login.component.ts` por debajo del presupuesto de `5.00 kB`.
   - `npx ng build --configuration production` compila con **0 errores y 0 warnings**.
2. **Sparklines SVG de 12 Semanas (`kpi-card.component.ts`, `dashboard-sop.component.ts`):**
   - Añadido `@Input() sparkLabel` en `KpiCardComponent` para el `<svg class="kpi-spark">` cuando `sparkData.length >= 2`.
   - Conectadas las series de 12 semanas (`sparkOferta12w` y `sparkCobertura12w` desde `serieFiltrada().slice(0, 12)`) en las tarjetas *Oferta vs. Presupuesto*, *Oferta vs. Plan* y *Cumplimiento Plan S&OP* de `DashboardSopComponent`.
3. **Exportación `.xlsx` en Auditoría PER 4 / PER 1 y Suite Autónoma de Campo:**
   - `GET /api/m03/per-auditoria/export` (`exportar_per_auditoria_excel` en `app/services/whatif_service.py`) + botón **Exportar .xlsx** en `simulador-whatif.component.ts`.
   - `GET /api/campo/export?modulo=movil|mo|mipe` (`exportar_campo_suite_excel` en `app/services/campo_suite_service.py`) + botón **Exportar .xlsx** en `campo-suite.component.ts`.

---

## 2. Archivos Modificados

- `frontend-angular/src/styles.scss`
- `frontend-angular/src/app/core/layout/apex-shell.component.ts`
- `frontend-angular/src/app/features/login/login.component.ts`
- `frontend-angular/src/app/shared/kpi-card/kpi-card.component.ts`
- `frontend-angular/src/app/features/dashboard-sop/dashboard-sop.component.ts`
- `frontend-angular/src/app/core/services/sop-api.service.ts`
- `frontend-angular/src/app/features/simulador-whatif/simulador-whatif.component.ts`
- `frontend-angular/src/app/features/campo-suite/campo-suite.component.ts`
- `app/services/whatif_service.py`
- `api/routers/m01_m03_router.py`
- `app/services/campo_suite_service.py`
- `api/routers/campo_router.py`
- `tests/test_whatif_per_auditoria.py`
- `tests/test_campo_suite.py`

---

## 3. Resultados de Verificación

| Verificación | Comando | Resultado |
|---|---|---|
| Build Producción Angular | `npx ng build --configuration production` | **OK** (exit code `0`, **0 errores, 0 warnings**) |
| Consistencia UI | `..\proyecto-planeacion\.venv\Scripts\python.exe scripts/check_ui_consistency.py` | **OK** (`0 duplicados base ni estilos inline prohibidos`) |
| Pruebas Backend (aisladas en `tmp/`) | `pytest tests/test_campo_suite.py tests/test_whatif_per_auditoria.py tests/test_onboarding_plantillas.py tests/test_racama_v2_contracts.py -q` | **11 passed** in `7.25s` |

---

## 4. Qué debe inspeccionar / validar el Auditor

1. **Portabilidad hacia RP (`cherry-pick` selectivo):**
   - **Portables a RP:** `kpi-card.component.ts`, `dashboard-sop.component.ts`, `whatif_service.py` + `m01_m03_router.py` (`/api/m03/per-auditoria/export`), `simulador-whatif.component.ts`.
   - **Exclusivo de TerraPlan (NO portar):** `apex-shell.component.ts`, `login.component.ts` y reglas `.tp-*` de shell en `styles.scss`.
2. **Validación visual y descargas:**
   - Verificar en `/dashboard-sop` los sparklines SVG de 12 semanas en las tarjetas de *Oferta vs. Presupuesto* y *Oferta vs. Plan*.
   - Probar descarga **Exportar .xlsx** en `/simulador-whatif` (pestaña `Auditoría PER 4 / PER 1`) y en `/campo-suite` (en las 3 pestañas: `movil`, `mo`, `mipe`).
