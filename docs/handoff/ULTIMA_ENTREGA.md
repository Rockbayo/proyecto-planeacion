# Informe de Entrega — Blindaje de Contrapropuesta `EN_REVISION` y Carga Directa de Plan Aprobado Final

- **Rama:** `feat/terraplan-premium`
- **Commit de implementación:** `91af540`
- **Alcance:** Persistencia en SQLite por sede del borrador de contrapropuesta `EN_REVISION` (`actas_contrapropuesta_staging`), recuperación en `GET /api/actas`, aprobación en firme sin recalcular curvas, carga directa de Plan Aprobado Final (`.xlsx`), exportación multi-sede (`sheet_name = sede_id`) y botones del modal en una sola fila sin salto de línea.

---

## 1. Resumen de Cambios Implementados

1. **Persistencia de Contrapropuesta `EN_REVISION` (`api/routers/corte_curvas_actas_router.py`):**
   - Tabla idempotente por sede `actas_contrapropuesta_staging` con `estado = 'EN_REVISION'`, `archivo`, `fecha_generacion`, `tallos_solicitados`, `tallos_contrapropuesta`, `registros_produccion` y `payload_json` congelado (`df_prod`, `df_contra`, `df_backwards`).
   - `GET /api/actas` expone `contrapropuesta_pendiente` si existe borrador `EN_REVISION`.
   - `POST /api/actas/plan/guardar` lee el borrador congelado desde SQLite sin recalcular curvas, sincroniza `plan_aprobado` y marca `estado = 'APROBADA'`.
   - `DELETE /api/actas/plan/contrapropuesta` (`POST /api/actas/plan/descartar`) permite descartar el borrador (`estado = 'DESCARTADA'`).
2. **Carga Directa de Plan Aprobado Final (`.xlsx`):**
   - `POST /api/actas/plan/aprobado/upload`: lee el Excel cerrado devuelto por Planeación y sincroniza directamente a `plan_aprobado` sin pasar por `process_plan_produccion`.
3. **Exportación Multi-Sede & Pulido UI (`corte_curvas_actas_router.py`, `actas.component.ts`, `sop-api.service.ts`):**
   - `GET /api/actas/plan/contrapropuesta/export` usa el código de la sede activa en `sheet_name` (sin `"CH"` fijo).
   - `actas.component.ts` restaura `contrapropuesta_pendiente` al cargar, añade botones **Ver Contrapropuesta (En Revisión)**, **Descartar Borrador** y **↑ Cargar Plan Aprobado Final**, y mantiene `Descargar Contrapropuesta (.xlsx)`, `Guardar Plan Aprobado` y `Cerrar` en una sola fila sin salto de línea (`.modal-head-actions`).

---

## 2. Archivos Modificados / Creados

- `api/routers/corte_curvas_actas_router.py` *(modificado)*
- `frontend-angular/src/app/core/services/sop-api.service.ts` *(modificado)*
- `frontend-angular/src/app/features/actas/actas.component.ts` *(modificado)*
- `tests/test_actas_contrapropuesta_staging.py` *(creado)*

---

## 3. Resultados de Verificación

| Verificación | Comando | Resultado |
|---|---|---|
| Build Producción Angular | `npx ng build --configuration production` | **OK** (exit code `0`, **0 errores, 0 warnings**) |
| Consistencia UI | `..\proyecto-planeacion\.venv\Scripts\python.exe scripts/check_ui_consistency.py` | **OK** (`0 duplicados base ni estilos inline prohibidos`) |
| Pruebas Backend (aisladas en `tmp_path`) | `..\proyecto-planeacion\.venv\Scripts\python.exe -m pytest tests/test_actas_contrapropuesta_staging.py tests/test_whatif_3_modos.py tests/test_multifinca_isolation.py tests/test_temporadas_flor_y_cerofallbacks.py -q` | **16 passed** in `11.02s` |

---

## 4. Qué debe inspeccionar / validar el Auditor

1. **Persistencia `EN_REVISION`:** Subir un plan en `/actas`, cerrar el modal o recargar la página y verificar que `contrapropuesta_pendiente` sigue disponible para descargar o aprobar sin recalcular.
2. **Exportación Multi-Sede:** Descargar `.xlsx` en una sede distinta de `CH` y verificar que la hoja lleva el código de la sede activa.
3. **Carga Directa de Plan Aprobado Final:** Probar **↑ Cargar Plan Aprobado Final** y verificar que carga directo a `plan_aprobado`.
4. **Portabilidad a RP:** 100% variables CSS semánticas y `check_ui_consistency.py` en `0`.
