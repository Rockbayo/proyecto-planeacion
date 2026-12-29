# Informe de Entrega — Cierre de `REG-DAT-01` (junto con `INT-SHELL-01`, `USR-RBAC-01` y `UI-SHELL-02` aprobados)

- **Rama:** `feat/terraplan-premium`
- **Commits locales:** `0ca7b98` (`USR-UI-01`, `USR-RBAC-01`, `ONB-UX-01`, `PILOTO-UNIF-01`), `3f12f8c` (`INT-SHELL-01`, `REG-DAT-01`), `e058d3e` (`UI-SHELL-02`) y `74ded62` (`REG-DAT-01` en `por_producto`)
- **Alcance:** Cierre de `REG-DAT-01` en `api/routers/admin_router.py` verificando `get_cluster_resumen(refresh=True)` directamente sobre la BD de `CH` (tanto `por_sede` como `por_producto`).

---

## 1. Resumen de Cambios Implementados (`REG-DAT-01`)

1. **`api/routers/admin_router.py` (`74ded62` + `3f12f8c`):**
   - `cumplimiento_presupuesto_pct`: cuando `PresupuestoProduccion` (`202701–202752`) y `recepcion_diaria_poscosecha` (`S202514–S202650`) no se traslapan en semanas, se calcula frente a la proyección `generar_forecast_3_tramos(f_db)` (`100.2%` en `CH`).
   - `per4_cumplimiento_pct` y `per1_cumplimiento_pct`: alineados con `obtener_auditoria_per_banda` usando `MIN(semana_corte)` y `MAX(semana_corte)` conciliados contra `recepcion_diaria_poscosecha` (`97.7%` en `CH`).
   - Propagado `cumplimiento_presupuesto_pct` también dentro de `por_producto[].sedes[]` (antes estaba fijo en `None`) y limpiado import no usado en `get_cluster_resumen`.

---

## 2. Archivos Modificados (`74ded62`)

- `api/routers/admin_router.py`

---

## 3. Resultados de Verificación

| Verificación | Comando | Resultado |
|---|---|---|
| `get_cluster_resumen(refresh=True)` en `CH` | `..\proyecto-planeacion\.venv\Scripts\python.exe -c "from api.routers.admin_router import get_cluster_resumen; ..."` | `POR_SEDE CH`: `cumplimiento_presupuesto_pct=100.2`, `per4_cumplimiento_pct=97.7`, `per1_cumplimiento_pct=97.7`, `plan_cumplimiento_pct=98.3` · `POR_PRODUCTO CH`: `cumplimiento_presupuesto_pct=100.2`, `per4_cumplimiento_pct=97.7`, `per1_cumplimiento_pct=97.7`, `plan_cumplimiento_pct=97.9` |
| Pruebas Backend | `..\proyecto-planeacion\.venv\Scripts\python.exe -m pytest tests/test_multifinca_isolation.py tests/test_rbac_movil_apk.py -q` | **14 passed** in `10.04s` |
| Consistencia UI | `..\proyecto-planeacion\.venv\Scripts\python.exe scripts/check_ui_consistency.py` | **OK** (`0 duplicados base ni estilos inline prohibidos`) |
| Build Producción Angular (`e058d3e`) | `npx ng build --configuration production` | **OK** (exit code `0`, **0 errores, 0 warnings**) |

---

## 4. Qué debe inspeccionar / validar el Auditor

1. **`REG-DAT-01` (`get_cluster_resumen(refresh=True)` y `/cluster-regional`):** Verificar que en `CH` retorna `cumplimiento_presupuesto_pct: 100.2`, `per4_cumplimiento_pct: 97.7` y `per1_cumplimiento_pct: 97.7` tanto en `por_sede` como en `por_producto`. *(Nota: los commits `3f12f8c`, `e058d3e` y `74ded62` están locales en `feat/terraplan-premium` esperando autorización para `git push`).*
