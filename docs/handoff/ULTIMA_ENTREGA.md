# Informe de Entrega — Vista Regional del Clúster (`/cluster-regional`)

- **Rama:** `feat/terraplan-premium`
- **Commit de implementación:** `c653266`
- **Alcance:** Separación de la vista del Gerente Regional (Clúster) respecto al Resumen Ejecutivo por finca individual, con métricas comparables normalizadas en `/api/cluster/resumen`, nueva vista `/cluster-regional` con drill-down a finca y limpieza de `/dashboard-sop`.

---

## 1. Resumen de Cambios Implementados

1. **Backend `/api/cluster/resumen` (`api/routers/admin_router.py`, `app/core/database.py`):**
   - En cada entrada de `por_sede` y `por_producto` (agrupado por `especie_padre`), se calculan e incluyen métricas normalizadas comparables (retornando `null` cuando una sede aún no tiene datos cargados, sin inventar valores):
     - `cumplimiento_presupuesto_pct`, `per4_cumplimiento_pct`, `per1_cumplimiento_pct` (banda referencia 95–110%), `productividad_pct` (vs. `meta_tallos_m2_anual`), `aprovechamiento_pct` (desde `poscosecha_clasificacion_diaria`), manteniendo `ocupacion_pct`, `wape_pct`, `camas_ocupadas`, `capacidad_camas`, `area_m2` y `cultivos`.
   - En `totales`, se consolidan KPIs regionales comparables: `cumplimiento_presupuesto_pct`, `per4_cumplimiento_pct`, `per1_cumplimiento_pct`, `productividad_pct`, `aprovechamiento_pct`, `wape_promedio_pct`, `sedes_en_banda_per` y `sedes_con_per`.
   - `app/core/database.py`: Migración SQLite idempotente para convertir columnas de `sedes_config` a `nullable` en bases existentes preservando índices y datos.
2. **Frontend — Nueva Vista Regional (`/cluster-regional`):**
   - `frontend-angular/src/app/features/cluster-regional/cluster-regional.component.ts`: Componente standalone con KPIs regionales, gráfica ECharts comparativa de cumplimientos (%) por finca (con banda PER 95–110%), toggle `Por Sede` / `Por Flor Padre`, layout `100dvh` con scroll interno de tabla y drill-down (`api.setSedeId(...)` + navegación a `/dashboard-sop`).
   - Registrada en `NAV_DOMAINS` bajo `Clúster & Dirección` (`apex-shell.component.ts`) y en `app.routes.ts`.
3. **Frontend — Limpieza de Resumen Ejecutivo (`/dashboard-sop`):**
   - Retirada la tarjeta inferior `Comparativa Clúster & Fincas` y la llamada a `getClusterResumen()` de `dashboard-sop.component.ts`.

---

## 2. Archivos Modificados / Creados

- `api/routers/admin_router.py` *(modificado)*
- `app/core/database.py` *(modificado)*
- `frontend-angular/src/app/features/cluster-regional/cluster-regional.component.ts` *(creado)*
- `frontend-angular/src/app/app.routes.ts` *(modificado)*
- `frontend-angular/src/app/core/layout/apex-shell.component.ts` *(modificado)*
- `frontend-angular/src/app/features/dashboard-sop/dashboard-sop.component.ts` *(modificado)*
- `tests/test_multifinca_isolation.py` *(modificado)*

---

## 3. Resultados de Verificación

| Verificación | Comando | Resultado |
|---|---|---|
| Build Producción Angular | `npx ng build --configuration production` | **OK** (exit code `0`, **0 errores, 0 warnings**) |
| Consistencia UI | `..\proyecto-planeacion\.venv\Scripts\python.exe scripts/check_ui_consistency.py` | **OK** (`0 duplicados base ni estilos inline prohibidos`) |
| Pruebas Backend (aisladas en `tmp_path`) | `..\proyecto-planeacion\.venv\Scripts\python.exe -m pytest tests/test_multifinca_isolation.py tests/test_temporadas_flor_y_cerofallbacks.py -q` | **11 passed** in `8.08s` |

---

## 4. Qué debe inspeccionar / validar el Auditor

1. **Vista Regional (`/cluster-regional`):** Verificar KPIs regionales, gráfica comparativa por finca, toggle `Por Sede` / `Por Flor Padre`, valores `—` en sedes sin datos y drill-down al hacer clic en una finca hacia `/dashboard-sop`.
2. **Resumen Ejecutivo (`/dashboard-sop`):** Confirmar que no muestra la tarjeta inferior de clúster y usa la altura para la finca activa.
3. **Portabilidad a RP:** `ClusterRegionalComponent` usa 100% variables CSS semánticas y `check_ui_consistency.py` pasa en `0`.
