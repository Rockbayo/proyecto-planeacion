# Informe de Entrega — `RP-SYNC-01` en `deploy/regional-planning`

- **Rama:** `deploy/regional-planning`
- **Commit de sincronización local:** `a78c7fe` (merge funcional desde `origin/staging/terraplan` @ `d2ae606`)
- **Alcance:** Integración de todas las mejoras funcionales de `origin/staging/terraplan` hacia `deploy/regional-planning`, preservando al 100% la marca, paleta y archivos protegidos de **Regional Planning** (`docs/FLUJO_RAMAS_Y_MARCA.md`).

---

## 1. Resumen Funcional Integrado (`RP-SYNC-01`)

1. **Backend (`api/` + `app/` + `tests/`):**
   - **MIPE Pro:** `app/services/mipe_pro_service.py`, `api/routers/campo_router.py` (`+20 L`, `I.A.`, `Cat. Tox`, `Orden del Día`, `Etiquetas 100×50`, `Calendario`, `BNINE`, `LIMIT 2500`, ICA flexible, alerta FRAC/IRAC).
   - **Plano & Poscosecha, Onboarding, Cluster Regional (`REG-DAT-01`), Simulador What-If (2 vs 3 tramos + modos 2/3/4), Temporadas por Flor Padre (`TemporadaFlorConfig` y cero fallbacks), RBAC 22 módulos (`app/core/auth.py`), 2 sesiones web+apk y LAN QR (`system/lan-info`).**
   - Preservado todo lo propio de `deploy/regional-planning` (Fase 5 multi-finca: `granularidad_curva`, `temp_base_gdd`, `pct_fase_vegetativa`, eventos de capacidad, `data/seeds/Pronosticador_AL.xlsx`, `iniciar_servidor.bat`).
2. **Frontend (`frontend-angular/`):**
   - Arquitectura `UI-SHELL-01` & `UI-SHELL-02` (`gapPx = 12px`, `.global-err-banner` compacto) en `apex-shell.component.ts`, `styles.scss` y vistas.
   - Módulos nuevos/mejorados: `mipe-pro-panel`, `campo-suite`, `plano-poscosecha` (`CAM-POS-01`), `onboarding-wizard`, `cluster-regional` (`REG-DAT-01`), `simulador-whatif`, `movil-campo` (`MOV-UX-01/02`), `actas`, `balance-sop`, `capacidad-ocupacion`, `curvas`, `enraizamiento` (`CAM-ENR-01`), `mano-obra`, `pedido-mva`, `precision-calibracion`, `usuarios` (`USR-UI-01`), `command-palette`, `sprout-loader`, `more-menu`, `offline-campo-queue.service.ts`, `api-base.interceptor.ts`, `capacitor.config.ts`.

---

## 2. Blindaje de Marca Regional Planning

- **Intactos de `deploy/regional-planning` (`HEAD`):**
  - `frontend-angular/src/styles/_tokens-apex-ibcs.scss` (paleta Navy-Cobalto).
  - `frontend-angular/src/app/shared/rp-logo/rp-logo.component.ts`.
  - `frontend-angular/src/app/features/login/login.component.ts` y `frontend-angular/src/assets/brand/regional-planning/login-bg.jpg`.
  - `frontend-angular/src/index.html`, `iniciar_servidor.bat` y `data/seeds/Pronosticador_AL.xlsx`.
- **Excluidos / eliminados:** `assets/brand/terraplan/*`, `assets/brand/ingor/*`, `assets/ui/og-covers/terraplan-og.svg`, `shared/terraplan-logo/*` y franja editorial en `parametrizacion.component.ts`.
- **Textos adaptados a Regional Planning:**
  - `apex-shell.component.ts`: `RpLogoComponent`, footer `Regional Planning · Sistema S&OP` (sin marca INGOR).
  - `movil-campo.component.ts`: `Regional Planning Móvil`.
  - `mipe-pro-panel.component.ts`: `REGIONAL PLANNING · ${this.api.sedeId()}` en etiquetas `100×50`.
  - `onboarding-wizard.component.ts`: `Plantilla_RP_*.xlsx` y `Plantillas Oficiales Regional Planning`.
  - `capacitor.config.ts`: `appName: 'Regional Planning Campo'`.
  - `sop-api.service.ts`: fallback `Regional Planning`.

---

## 3. Resultados de Verificación

| Verificación | Comando | Resultado |
|---|---|---|
| Consistencia UI | `..\proyecto-planeacion\.venv\Scripts\python.exe scripts/check_ui_consistency.py` | **OK** (`0 duplicados base ni estilos inline prohibidos`) |
| Build Producción Angular | `npx ng build --configuration production` | **OK** (exit code `0`, **0 errores, 0 warnings**, `15.608 s`) |
| Suite Pytest Completa | `..\proyecto-planeacion\.venv\Scripts\python.exe -m pytest -q` | **102 passed, 7 failed** (`9m 20s`). Todas las baterías nuevas/aisladas pasaron (`test_mipe_pro`, `test_multifinca_isolation`, `test_plano_poscosecha`, `test_rbac_movil_apk`, `test_temporadas_flor_y_cerofallbacks`, `test_whatif_*`, `test_actas_contrapropuesta_staging`, `test_blindaje_e2e_chaos`). Los 7 fallos son preexistentes heredados de `staging/terraplan` (`test_dashboard_m01` por parámetro posicional `especie_padre`, `test_campo_suite` por permiso RBAC nuevo, `test_onboarding_plantillas` por `8` checks vs `6`, `test_capacidad_ocupacion`/`test_mapa_camas` por `1144` camas en BD local vs `1168/1176`). |

---

## 4. Qué debe inspeccionar / validar el Auditor

1. Verificar en UI de `deploy/regional-planning` que la cabecera, login, paleta Navy-Cobalto y footer corresponden 100% a **Regional Planning** (cero referencias visibles a `TerraPlan` o `INGOR`).
2. Confirmar que los módulos integrados (`MIPE Pro`, `Plano & Poscosecha`, `Vista Regional`, `Onboarding`, `Simulador What-If`, `/movil`) operan normalmente con `gapPx === 12px` y `docHasVScroll === false`. *(Commits locales en `deploy/regional-planning`, sin `git push`).*
