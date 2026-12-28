# Informe de Entrega — Simulador What-If Operativo (2 vs. 3 Tramos + 3 Modos)

- **Rama:** `feat/terraplan-premium`
- **Commit de implementación:** `30c5268`
- **Alcance:** Regla de 2 vs. 3 tramos según `tipo_cultivo` (`perenne` vs. `ciclo_corto` / `mixto`), mezcla dinámica por especies activas de la sede, **Modo 2 — Contingencia de Variedad / MVA** (ej. *Phoenix Eagle → Redbone*), **Modo 3 — Arranque Anticipado / Fitosanitario** con resiembra opcional, y selector de escenario en `simulador-whatif.component.ts`.

---

## 1. Resumen de Cambios Implementados

1. **Backend (`app/services/whatif_service.py`, `api/routers/m01_m03_router.py`):**
   - **Regla de 2 vs. 3 tramos:** `_obtener_contexto_sede_whatif` detecta `tipo_cultivo == "perenne"` (o todas las especies activas `perenne`) y clasifica únicamente en **2 tramos** (`T1 Campo / Siembras` y `T2 Pedidos / Plan`) sin calcular ni exponer `T2 Enraizamiento`. Mantiene 3 tramos para `ciclo_corto` / `mixto`.
   - **Opciones dinámicas (`/api/m03/what-if/opciones` y `/api/simulador/whatif/opciones`):** Expone `contexto_sede`, `especies_activas`, `temporadas`, `grupos_color`, `variedades` (`Comercial` / `BackUp`) y `bloques`.
   - **Modo 1 (`clima_capacidad`):** Mezcla dinámica de flores según las especies activas reales de la sede (`EspecieCultivoConfig`), eliminando buckets quemados cuando la finca cultiva otras especies.
   - **Modo 2 (`contingencia_mva`):** Calcula comparativo técnico (`delta_dias_ciclo`, `delta_productividad_m2`, `delta_aprovechamiento_pct`, `delta_dias_luces`, `distribucion_grados`) e impacto S&OP (`delta_tallos`, `delta_camas_requeridas`, `delta_esquejes_propagacion` en `ciclo_corto`), más `mva_propuesta` sin modificar la BD.
   - **Modo 3 (`arranque_fitosanitario`):** Recorte inmediato en `T1 Campo` desde `semana_arranque` según `camas_arranque`, más pico de recuperación en el horizonte si se programa `semana_resiembra` + `variedad_resiembra`.
2. **Frontend (`simulador-whatif.component.ts`, `sop-api.service.ts`):**
   - Selector limpio de **Tipo de Escenario** (`Clima & Capacidad | Contingencia MVA | Arranque / Fito`) en el panel izquierdo manteniendo `100dvh` sin desbordar.
   - Sliders dinámicos por especie activa, ficha técnica del comparativo MVA con botón **"Aplicar cambio al MVA / Acta"** (navega a `/actas` con `queryParams` sin tocar BD) y resumen de arranque/resiembra.

---

## 2. Archivos Modificados / Creados

- `app/services/whatif_service.py` *(modificado)*
- `api/routers/m01_m03_router.py` *(modificado)*
- `frontend-angular/src/app/core/services/sop-api.service.ts` *(modificado)*
- `frontend-angular/src/app/features/simulador-whatif/simulador-whatif.component.ts` *(modificado)*
- `tests/test_whatif_3_modos.py` *(creado)*

---

## 3. Resultados de Verificación

| Verificación | Comando | Resultado |
|---|---|---|
| Build Producción Angular | `npx ng build --configuration production` | **OK** (exit code `0`, **0 errores, 0 warnings**) |
| Consistencia UI | `..\proyecto-planeacion\.venv\Scripts\python.exe scripts/check_ui_consistency.py` | **OK** (`0 duplicados base ni estilos inline prohibidos`) |
| Pruebas Backend (aisladas en `tmp_path`) | `..\proyecto-planeacion\.venv\Scripts\python.exe -m pytest tests/test_whatif_3_modos.py tests/test_multifinca_isolation.py tests/test_temporadas_flor_y_cerofallbacks.py -q` | **14 passed** in `9.34s` |

---

## 4. Qué debe inspeccionar / validar el Auditor

1. **Regla 2 vs. 3 Tramos:** En una sede `perenne` (ej. Rosa / Alstroemeria), confirmar que `/api/simulador/whatif` devuelve `num_tramos: 2`, tramos `T1 Campo / Siembras` y `T2 Pedidos / Plan`, y sliders dinámicos de esas especies.
2. **Contingencia MVA:** Probar `Phoenix Eagle -> Redbone` en `Contingencia MVA`, validar deltas técnicos y S&OP y el botón **"Aplicar cambio al MVA / Acta"** hacia `/actas`.
3. **Arranque / Fitosanitario:** Probar arranque en `T1` con y sin resiembra y validar la curva Base vs. Simulada.
4. **Portabilidad a RP:** 100% variables CSS semánticas y `check_ui_consistency.py` en `0`.
