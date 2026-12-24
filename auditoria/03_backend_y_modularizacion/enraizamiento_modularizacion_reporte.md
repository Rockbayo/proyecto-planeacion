# Reporte de Modularización — `enraizamiento_service.py` (TerraPlan S&OP)

- **Fecha:** 2026-12-23
- **Rama de trabajo:** `refactor/enraizamiento-modularizacion` (creada desde `main` `112f609`, tag `pre-audit-sop-2026-12` intacto)
- **Respaldo congelado:** `backups/planeacion_pre_audit_20261223.db`
  - **SHA-256:** `44EB28CA2FE66F5656AD113AEF74BA7D8C715B32794961EE0FFD4E1118010289` (intacto)
- **Higiene Git:** `data/planeacion.db` revertida (`git checkout -- data/planeacion.db`) sin cambios accidentales; `data/seeds/` sin tocar; clon temporal `tmp/planeacion_enr_mod.db` eliminado al finalizar.

---

## 1. Estructura del paquete `app/services/enraizamiento/`

| Archivo | Líneas | Responsabilidad principal |
| :--- | :---: | :--- |
| `app/services/enraizamiento/helpers.py` | 369 | Constantes S&OP, calendario ISO, bandejas, camas estándar, `_safe_int`, tolerancias y catálogo. |
| `app/services/enraizamiento/cierre_policy.py` | 264 | Snapshots congelados (`PlanoEnraizamientoCongelado`), `es_semana_aprobada`, `reabrir_semana_aprobada`, `verificar_bloqueo_semana_anterior`. |
| `app/services/enraizamiento/sync_plan.py` | 234 | `asegurar_sincronizacion_pedido_y_plan_detallado`, `aplicar_corrimiento_fenologico_a_plan`, `sincronizar_plan_detallado_con_inventario_ajustado`. |
| `app/services/enraizamiento/plano_service.py` | 2,065 | Generación de plano semanal, nivelación autónoma, mano de obra, PDF y comparativos de camas. |
| `app/services/enraizamiento/recepcion_repo.py` | 773 | Carga/guardado de inventario recepción, precarga, absorción de excedentes y compensación. |
| `app/services/enraizamiento/ejecucion_tx.py` | 606 | `aprobar_ejecucion_y_descontar_inventario`, ejecución real, histórico y corrección histórica. |
| `app/services/enraizamiento/__init__.py` | 7 | Re-exportación unificada del paquete. |
| `app/services/enraizamiento_service.py` | 83 | Fachada de compatibilidad (re-exporta toda la API pública y constantes para `enraizamiento_router.py`, `mva_service.py`, `siembra_service.py` y `tests/`). |

---

## 2. Hardening de sesiones y excepciones

- **Sesiones (`db: Session`) y `sqlite3.connect`:** Verificado estáticamente que no existe ninguna llamada `sqlite3.connect` en `app/services/enraizamiento/*.py` (`STATIC_OK: zero sqlite3.connect`). Los flujos transaccionales (`cierre_policy.py`, `ejecucion_tx.py`, `recepcion_repo.py`, `sync_plan.py`) operan con `Session` inyectada (`db`).
- **Excepciones silenciosas reemplazadas por `rollback()` / `logger.warning`:**
  - `sync_plan.py` (`asegurar_sincronizacion_pedido_y_plan_detallado`): `db.rollback()` + `logger.warning(...)`.
  - `cierre_policy.py` (`es_semana_aprobada`, `verificar_bloqueo_semana_anterior`): `logger.warning(...)`.
  - `recepcion_repo.py` (`cargar_inventario_recepcion`, `guardar_inventario_recepcion`): `logger.warning(...)`.
  - `ejecucion_tx.py` (`aprobar_ejecucion_y_descontar_inventario`, `cargar_ejecucion_real`): `logger.warning(...)` (manteniendo `session.rollback()` + `logger.error(...)` en el bloque principal).

---

## 3. Verificación (clon aislado `tmp/` + build Angular)

1. **Importaciones de callers (`ALL_IMPORTS_OK`):**
   - Verificada compatibilidad sin cambios en `api/routers/enraizamiento_router.py`, `app/services/mva_service.py`, `app/services/siembra_service.py`, `app/services/capacidad_finita_service.py`, `app/services/corte_service.py`, `app/services/forecast_service.py`, `app/services/cedula_service.py`, `app/services/recepcion_diaria_service.py`.
2. **Pruebas aisladas sobre clon de respaldo (`PY_EXIT=0`):**
   - `test_enraizamiento.test_enraizamiento_plano_y_semaforos` -> `PASSED`
   - `test_enraizamiento.test_enraizamiento_resumen_cache_e_integridad` -> `PASSED`
   - `test_capacidad_finita_mva` (`test_01` a `test_11`, 13 funciones) -> `PASSED`
3. **Build Angular (`npx ng build --configuration production`):**
   - `NG_BUILD_EXIT=0` (bundle generado en `frontend-angular/dist/frontend-angular`).

---

## 4. Dictamen

**`PASS` — Modularización completada** sin regresiones funcionales ni ruptura de contratos públicos.
