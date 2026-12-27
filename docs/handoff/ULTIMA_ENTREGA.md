# Informe de Entrega — Fase T3 (Simulador What-If & Auditoría PER 4 / PER 1)

- **Rama:** `feat/terraplan-premium`
- **Commit de implementación:** `46f4f13`
- **Fase / Alcance:** **Fase T3 — Simulador "What-If" + `PER 4 / PER 1` (`Banda 95–110%`)** (según `docs/BLUEPRINT_TERRAPLAN_PREMIUM.md`), sin mutar tablas de producción ni tocar `main` o `deploy/regional-planning`.

---

## 1. Resumen de Cambios Implementados

1. **Motor de Simulación What-If en Memoria & Auditoría PER (`app/services/whatif_service.py`, `api/routers/m01_m03_router.py`):**
   - `POST /api/m03/what-if/simular`: clona en memoria la proyección vigente de `_obtener_m03_base` y `obtener_serie_plan_maestro_52w` y simula en tiempo real el impacto de:
     - **Anomalía térmica (`delta_temp_c` de `-5.0` a `+5.0 °C`):** desplazamiento fenológico de curvas y ajuste marginal.
     - **Ajuste de camas (`ajuste_camas_pct` de `-50%` a `+50%`):** escalado de capacidad en Tramo 2 y Tramo 3 (y 25% en Tramo 1).
     - **Cambio de mezcla por flor (`mix_flor_deltas`):** variación porcentual sobre `Daisy`, `Cushion`, `Novelty`.
     - Retorna KPIs comparativos (*Oferta Base vs. Simulada*, *Cobertura Global*, *Semanas en Banda 95–110%*, *Brecha Neta*) y serie semanal completa sin escribir en SQLite.
   - `GET /api/m03/per-auditoria`: consolida por `semana_objetivo` los snapshots `PER 4` (corte W+4) y `PER 1` (corte más reciente) frente a la recepción real (`recepcion_diaria_poscosecha`), evaluando la **Banda 95–110%** y el estado de cierre (`SELLADO_SABADO` / `PROVISIONAL`).
2. **Componente Standalone `SimuladorWhatIfComponent` (`frontend-angular/src/app/features/simulador-whatif/simulador-whatif.component.ts`):**
   - Construido 100% con variables CSS semánticas (`--bg-surface`, `--bg-subtle`, `--tp-brand-primary`, `--tp-series-primary`, `--tp-series-secondary`, `--tp-state-warn`, `.apex-card`, `.apex-btn`).
   - **Sub-vista 1 (Simulador What-If):** panel de sliders (`±°C`, `% camas`, mezcla por flor, horizonte `13/24/36/52` sem), 4 KPIs comparativos, gráfica ECharts (`Oferta Simulada` vs `Oferta Base` vs `Plan Maestro`) y tabla semanal con semáforo de banda `95–110%`.
   - **Sub-vista 2 (Auditoría PER 4 / PER 1):** KPIs de precisión semanal, acceso directo a *Negociación P–C–A* (`/actas`) y tabla semanal de cumplimiento `PER 4` vs `PER 1` vs `Real`.
3. **Integración (`sop-api.service.ts`, `app.routes.ts`, `apex-shell.component.ts`):**
   - Ruta `/simulador-whatif` bajo permiso `Balance de Oferta y Demanda S&OP`, visible en `Planeación S&OP` y en `Ctrl+K` Command Palette.

---

## 2. Archivos Modificados / Creados

- `app/services/whatif_service.py` *(creado)*
- `api/routers/m01_m03_router.py` *(modificado)*
- `frontend-angular/src/app/core/services/sop-api.service.ts` *(modificado)*
- `frontend-angular/src/app/features/simulador-whatif/simulador-whatif.component.ts` *(creado)*
- `frontend-angular/src/app/app.routes.ts` *(modificado)*
- `frontend-angular/src/app/core/layout/apex-shell.component.ts` *(modificado)*
- `tests/test_whatif_per_auditoria.py` *(creado)*

---

## 3. Resultados de Verificación

| Verificación | Comando | Resultado |
|---|---|---|
| Build Producción Angular | `npx ng build --configuration production` | **OK** (exit code `0`; `simulador-whatif-component` sin warnings; persisten únicamente los 2 warnings previos de Fase T1 en `apex-shell` y `login`) |
| Consistencia UI | `..\proyecto-planeacion\.venv\Scripts\python.exe scripts/check_ui_consistency.py` | **OK** (`0 duplicados base ni estilos inline prohibidos`) |
| Pruebas Backend (aisladas en `tmp/`) | `pytest tests/test_whatif_per_auditoria.py tests/test_onboarding_plantillas.py tests/test_racama_v2_contracts.py -q` | **9 passed** in `6.87s` |

---

## 4. Qué debe inspeccionar / validar el Auditor

1. **Portabilidad hacia RP (`cherry-pick` selectivo):**
   - **Portables a RP (si se desea):** `app/services/whatif_service.py`, los endpoints en `api/routers/m01_m03_router.py`, `sop-api.service.ts`, `simulador-whatif.component.ts` y `app.routes.ts`.
   - **Exclusivo de TerraPlan (NO portar):** los cambios de shell en `apex-shell.component.ts`.
2. **Validación visual y funcional en navegador:**
   - Abrir `/simulador-whatif` (desde `Planeación S&OP` o `Ctrl+K`), mover los sliders de temperatura (`±°C`), ajuste de camas (`%`) y mezcla por flor, y comprobar actualización inmediata de KPIs, gráfica ECharts y tabla semanal sin alterar el Balance oficial.
   - Cambiar a la pestaña **Auditoría PER 4 / PER 1 · Banda 95–110%** y verificar la tabla de snapshots y el enlace a `/actas`.
