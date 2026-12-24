# Reporte P3 — Pruebas de Borde y Rendimiento (TerraPlan S&OP)

- **Fecha:** 2026-12-23
- **Rama activa:** `audit/p3-edge-perf` (creada desde `main` `d8a2d46`, tag `pre-audit-sop-2026-12` intacto)
- **Respaldo congelado:** `backups/planeacion_pre_audit_20261223.db`
  - **SHA-256:** `44EB28CA2FE66F5656AD113AEF74BA7D8C715B32794961EE0FFD4E1118010289` (intacto)
- **Higiene Git y `tmp/`:** `data/planeacion.db` revertida (`git checkout -- data/planeacion.db`), `data/seeds/` sin tocar, clon temporal `tmp/planeacion_p3_edge_perf.db` eliminado al cerrar (`tmp/` vacío).

---

## 1. Casos de borde verificados (sobre clon aislado `tmp/`)

| Categoría | Casos probados | Resultado |
| :--- | :--- | :--- |
| Formatos mixtos y `NaN`/`None` | `normalizar_codigo_semana("S202643" / "202643.0" / "S2643" / None / NaN)` y `_safe_int(NaN / None)` | `PASSED` |
| Cruces de año ISO | `sumar_semanas_iso("202652", 2) == "202701"`, `restar_semanas_iso("202701", 3) == "202651"`, clamping `202653` | `PASSED` |
| `lead time = 0`, EOL y SKU nuevo | `sumar/restar_semanas_iso("202643", 0)`, `semanas_ocupadas_por_ciclo(..., 0, 1, 0) == ["202648"]`, `calcular_bandejas_redondeadas(0)==0`, SKU extemporáneo (`req=0`, `disp=5200`) | `PASSED` |
| What-if y plan congelado | `generar_plano_enraizamiento_semanal(..., factor_expansion=1.15, correr_variedades=False)` + `guardar_plano_congelado` / `obtener_plano_congelado` / `eliminar_plano_congelado` | `PASSED` |

---

## 2. Latencia y concurrencia SQLite (WAL)

| Operación / Prueba | Métrica observada (`n=10` sin caché para latencia) | Resultado |
| :--- | :--- | :--- |
| `generar_plano_enraizamiento_semanal` (caché invalidada por iteración) | `p50 = 1,240.83 ms`, `p95 = 1,425.40 ms`, `max = 1,425.40 ms` | `OK` |
| `obtener_signos_vitales_plataforma` | `p50 = 4.49 ms`, `p95 = 19.24 ms`, `max = 19.24 ms` | `OK` |
| Concurrencia WAL (`ThreadPoolExecutor`, `8` workers, `12` lecturas + `4` escrituras simultáneas) | `12,914.89 ms` totales, **`0` errores / `0` `database is locked`** | `PASS` |
| Integridad post-concurrencia | `PRAGMA integrity_check = ok`, `PRAGMA foreign_key_check = 0` | `PASS` |

---

## 3. Verificación final

- **Build Angular:** `npx ng build --configuration production` -> `NG_BUILD_EXIT=0`.
- **Suite P3 (`PY_EXIT=0`):** `ALL_P3_CHECKS_PASSED`.

## 4. Dictamen

**`PASS` — Pruebas de borde, latencia y concurrencia WAL verificadas sin errores.**
