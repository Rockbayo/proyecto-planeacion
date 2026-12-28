# Informe de Entrega — Simulador What-If Operativo (Demanda vs. Capacidad, Arranque Granular y No Siembra T2)

- **Rama:** `feat/terraplan-premium`
- **Commit de implementación:** `93cd9c6`
- **Alcance:** Reemplazo de *Ajuste de Camas %* por **Variación Demanda / Meta (-30%..+50%)** con alerta de sobrecapacidad (>100%), **Arranque / Fito granular por bloque y camas específicas reales**, y **No Siembra / Descarte de Material Pedido (Tramo 2)**, manteniendo intacta la regla de 2 vs. 3 tramos y `Contingencia MVA`.

---

## 1. Resumen de Cambios Implementados

1. **Variación de Demanda / Meta vs. Capacidad Instalada (`whatif_service.py`, `simulador-whatif.component.ts`):**
   - Slider `Variación Demanda / Meta (%)` (`-30%` a `+50%`) sin inflar oferta por encima de la capacidad física.
   - Cálculo semanal de `camas_requeridas`, `ocupacion_requerida_pct` y `sobrecapacidad` vs. `capacidad_instalada_camas`, con KPI `Ocupación Pico Requerida` y banner de alerta cuando supera `100%`.
2. **Arranque / Fito Granular por Bloque y Camas Específicas:**
   - Endpoint `GET /api/m03/what-if/siembras-activas` (y `/api/simulador/whatif/siembras-activas`) filtrado por `bloque` y `semana_siembra` en la sede activa.
   - Selección múltiple de camas activas reales (`siembra_ids`) en `simulador-whatif.component.ts` calculando la caída exacta en su semana futura de cosecha, `camas_liberadas` y recuperación opcional con `semana_resiembra` + `variedad_resiembra`.
3. **Escenario "No Siembra / Descarte de Material Pedido" (`no_siembra_tramo2`):**
   - Visible únicamente en sedes con Tramo 2 (`!es_perenne`; bloqueado con HTTP `400` en `perenne`).
   - Simula descarte por camas o esquejes en `semana_pedido`, mostrando `camas_liberadas`, `esquejes_descartados`, `semana_cosecha_impactada` e `impacto_tallos`.
   - Limpieza de terminología en `simulador-whatif.component.ts` (`Plan Maestro & MVA`).

---

## 2. Archivos Modificados

- `app/services/whatif_service.py` *(modificado)*
- `api/routers/m01_m03_router.py` *(modificado)*
- `frontend-angular/src/app/core/services/sop-api.service.ts` *(modificado)*
- `frontend-angular/src/app/features/simulador-whatif/simulador-whatif.component.ts` *(modificado)*
- `tests/test_whatif_3_modos.py` *(modificado)*

---

## 3. Resultados de Verificación

| Verificación | Comando | Resultado |
|---|---|---|
| Build Producción Angular | `npx ng build --configuration production` | **OK** (exit code `0`, **0 errores, 0 warnings**) |
| Consistencia UI | `..\proyecto-planeacion\.venv\Scripts\python.exe scripts/check_ui_consistency.py` | **OK** (`0 duplicados base ni estilos inline prohibidos`) |
| Pruebas Backend (aisladas en `tmp_path`) | `..\proyecto-planeacion\.venv\Scripts\python.exe -m pytest tests/test_whatif_3_modos.py -q` | **6 passed** in `5.71s` |

---

## 4. Qué debe inspeccionar / validar el Auditor

1. **Demanda vs. Capacidad:** Subir `Variación Demanda / Meta (%)` a `+50%` y verificar que `oferta_simulada` no se infla artificialmente, mientras `camas_requeridas`, `% Ocup.` y la alerta de sobrecapacidad (>100%) reflejan el déficit de capacidad instalada.
2. **Arranque Granular:** Seleccionar un bloque y camas reales en `Arranque / Fito`, comprobar el recorte exacto en cosecha y la recuperación con resiembra.
3. **No Siembra T2:** Verificar que aparece solo en sedes con Tramo 2 (`ciclo_corto` / `mixto`) y calcula el impacto futuro y camas liberadas.
4. **Portabilidad a RP:** 100% variables CSS semánticas y `check_ui_consistency.py` en `0`.
