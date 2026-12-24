# Reporte de Cierre — CI Backend + Checklist S&OP (Ítems 1, 2, 3, 9)

- **Fecha:** 2026-12-23
- **Rama activa:** `fix/ci-y-sop-cierre` (creada desde `main` `6e67061`, tag `pre-audit-sop-2026-12` intacto)
- **Respaldo congelado:** `backups/planeacion_pre_audit_20261223.db`
  - **SHA-256:** `44EB28CA2FE66F5656AD113AEF74BA7D8C715B32794961EE0FFD4E1118010289` (intacto)
- **Higiene Git y `tmp/`:** `data/planeacion.db` sin cambios rastreados, `data/seeds/` sin tocar, clon temporal `tmp/planeacion_checklist_cierre.db` eliminado al cerrar (`tmp/` vacío).

---

## 1. Desbloqueo de `backend-tests` (Run `51475620303`, Step 5)

- **Causa raíz localizada:** Al ejecutar todos los módulos de `tests/` sobre una copia de `data/planeacion.db` en la semana `202652` (`2026-12-23`), **`tests/test_fenologia_gdd_rolling.py::test_05_limite_5_dias_y_conservacion_futuros`** fallaba con:
  `AssertionError: Fuga de tallos futuros detectada: GDD=16590097.68453403, CAL=16613017.12159021, diff=22919.43705618009`.
- **Motivo exacto:** En `app/services/mva_service.py:L1051` (rama `usar_ajuste_gdd=False` de `generar_forecast_3_tramos`), los cortes de domingo (`2026-12-20`) usaban `isocalendar_to_string(f_corte)` (que desplaza domingo a la semana siguiente `202652`), mientras que `proyectar_curva_con_desplazamiento_gdd` (`usar_ajuste_gdd=True`) usa `d_left.isocalendar()` (manteniendo domingo en `202651`), provocando la diferencia de `22,919.44` tallos en el horizonte vigente.
- **Fix aplicado (`app/services/mva_service.py:L1050-L1052`):** Alineada la rama `usar_ajuste_gdd=False` con `f_corte.isocalendar()` (`f"{_iso_c[0]}{_iso_c[1]:02d}"`).
- **Verificación:** Los `6/6` tests de `test_fenologia_gdd_rolling` pasaron (`GDD_PASS: test_01..test_06`, `diff < 1e-4`), junto con los demás módulos no-`TestClient` de `tests/`.

---

## 2. Checklist S&OP (Ítems 1, 2, 3 y 9) sobre clon aislado `tmp/`

| Ítem | Verificación realizada | Evidencia / Resultado |
| :--- | :--- | :--- |
| **Ítem 1 & 2 (Datos y ETL)** | Reconciliación ERP/staging (`pedidos_consolidados` vs `plan_aprobado_detallado`), duplicados en `siembras` activas, paridad `recepcion_diaria_cama` vs `recepcion_diaria_poscosecha` y manejo de outliers/stockouts (`calibracion_service` / `recepcion_diaria_service`). | `ETL_OK: pedidos=2329, plan_det=3430, dup_siembras_activas=0, sum_cama=29584681, sum_pos=29584681` (paridad exacta, `0` duplicados). |
| **Ítem 3 (Lógica S&OP)** | Verificación de estructura `WMAPE`/`Bias` en `get_m02_precision` (`wape_tabla`, `meta_wape_pct`, `status_wape`, `calibracion`) y trazabilidad de overrides manuales en `auditoria_eventos_sop`. | `M02_METRICS_OK` + `AUDIT_TRACE_OK: ('qa_sop', 'Admin', 'Override manual S&OP verificado (P3/Cierre)')`. |
| **Ítem 9 (Release & Rollback)** | Prueba de migración/escritura reversible (`ensure_plano_congelado_table` + `guardar_plano_congelado` -> `eliminar_plano_congelado`), `PRAGMA integrity_check` y `PRAGMA foreign_key_check` sobre clon `tmp/`, y build Angular de producción. | `ROLLBACK_MIGRATION_OK`, `PRAGMA_OK: integrity_check=ok, foreign_key_check=0`, `NG_BUILD_EXIT=0`. |

---

## 3. Dictamen final

**`GO` — `test_05` de GDD corregido (`mva_service.py`), checklist S&OP (1, 2, 3, 9) verificado en verde y listo para mergear `fix/ci-y-sop-cierre` a `main` y re-validar GitHub Actions.**
