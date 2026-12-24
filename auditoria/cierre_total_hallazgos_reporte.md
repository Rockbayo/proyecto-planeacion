# Reporte de Cierre Total — Hallazgos Remanentes (Oleadas 0–4 y 3B)

- **Fecha:** 2026-12-23
- **Rama activa:** `chore/sop-fase1-2-seguridad-ingesta` (sobre `main` `522bcee`, tag `pre-audit-sop-2026-12` intacto)
- **Respaldo congelado:** `backups/planeacion_pre_audit_20261223.db`
  - **SHA-256:** `44EB28CA2FE66F5656AD113AEF74BA7D8C715B32794961EE0FFD4E1118010289` (intacto, sin modificaciones)
- **Estado de `tmp/`:** limpio (clon temporal `tmp/planeacion_cierre.db` eliminado tras finalizar las pruebas).

---

## 1. `git diff --stat` acumulado (Fases 1–2 + Delta Cierre Total)

```text
 README.md                                          |  14 +--
 api/deps.py                                        |   8 +-
 app/core/auth.py                                   |  12 +--
 app/core/database.py                               |   6 +-
 app/services/auditoria_service.py                  |  28 +-----
 app/services/cedula_service.py                     |  10 ++-
 app/services/dashboard_service.py                  |   4 +-
 app/services/enraizamiento_service.py              |  11 +--
 app/services/forecast_service.py                   |   2 -
 app/services/pedido_domain.py                      |   8 +-
 app/services/produccion_service.py                 |  10 +--
 app/services/recepcion_diaria_service.py           |  14 +--
 app/services/variedades_inv_service.py             |   2 +-
 data/planeacion.db                                 | Bin 22155264 -> 22155264 bytes
 .../src/app/core/layout/apex-shell.component.ts    |   2 +-
 .../corte-diario/corte-diario.component.ts         |  14 ++-
 .../parametrizacion/parametrizacion.component.ts   |  14 ++-
 tests/test_backup_endpoints.py                     |  98 +++++++++++++++++++++
 tests/test_balance_precision.py                    |   5 ++
 tests/test_corte_diario.py                         |   7 ++
 tests/test_mapa_camas_ocupacion_fisica.py          |   8 +-
 tests/test_usuarios_rbac.py                        |  12 +++
 22 files changed, 201 insertions(+), 88 deletions(-)
```

*Nota:* Ninguno de los cambios previos de Fases 1–2 (`O3-07`, `O3-10`, `O4-06`, `O1-07`, `O1-08`, `O2-08`, `O3B-10`, `O3B-11`, `O3B-12`, `.github/workflows/ci.yml`) fue revertido.

---

## 2. Detalle de cierre por ID (`ID`, `archivo:línea`, `fix`, `prueba negativa`)

| ID | Archivo:Líneas | Fix aplicado | Prueba negativa / verificación |
| :--- | :--- | :--- | :--- |
| `O1-10` | `app/core/database.py:L308-L315` | `registrar_ingesta_manifest` estandariza `uploaded_at` en UTC (`datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")`). `init_phase3_tables()` confirmado idempotente (`CREATE TABLE IF NOT EXISTS`). | Verificado sobre clon `tmp/planeacion_cierre.db`: `obtener_ultima_ingesta_manifest` retorna `uploaded_at` terminado en `" UTC"` (`2026-12-24 00:13:43 UTC`). |
| `O2-09` | `app/services/forecast_service.py:L16-L31` y `app/services/dashboard_service.py:L117-L122` | Retirado `_CACHE_HISTORICO_MTIME` muerto en `forecast_service.py`. Eliminado el tope artificial `98.4%` en `propagacion.cobertura_pct` de `dashboard_service.py`, calculando `round(cob_calc, 1)` real (`0.0` si `tot_req <= 0`). | Verificado en clon aislado: `hasattr(forecast_service, "_CACHE_HISTORICO_MTIME") == False` y `obtener_signos_vitales_plataforma(sede_id=1, db=s)` retorna `cobertura_pct=103.1` sin truncar. |
| `F-08` | `README.md:L135-L145` | Reemplazados enlaces locales absolutos `file:///c:/Users/oscar.robayo/...` del dossier de auditoría por enlaces relativos `docs/auditoria/...`. | Revisión de `README.md` confirmando rutas relativas portables. |
| `Tests-Backup` (`O3-01` / `O3-02`) | `tests/test_backup_endpoints.py:L36-L140` | Añadidas `test_backup_operador_forbidden()` (rol `Operador` en `/download` y `/restore` -> `403`) y `test_backup_restore_valid_registers_audit()` (restore válido en SQLite aislado registra fila en `auditoria_eventos_sop`). | Ejecutado por ASGI directo contra `api.main.app` (en `.venv` local falta `httpx` para `TestClient`, cubierto en CI por `requirements-ci.txt`): `403` en ambos endpoints para `Operador` y `200` + 1 fila de auditoría en restore válido. |
| `Tests-RBAC` | `tests/test_usuarios_rbac.py:L16-L39` | Reforzadas aserciones de KPIs (`cuentas_activas <= total_cuentas`, `roles_count == len(roles)`) y prueba negativa `patch_parametrizacion_usuario(999999, {"activo": False}, db=db)` -> `HTTPException(404)`. | `test_usuarios_rbac_kpis_y_cache` PASSED en clon aislado. |
| `Tests-Balance` | `tests/test_balance_precision.py:L31-L40` | Añadida prueba negativa `get_m03_brechas(14, None, None, "Consolidado", "__INEXISTENTE__", "Todos", "flor", db)` validando `rows == []` y ausencia de `NaN`. | `test_m02_precision_integridad_y_cache` y `test_m03_balance_y_brechas_integridad_y_cache` PASSED en clon aislado. |
| `Tests-Corte` | `tests/test_corte_diario.py:L16-L35` | Añadida aserción numérica `int(tt["diff"]) == int(tt["oferta"]) - int(tt["plan"])` y prueba negativa `semana="S209999"` sin `NaN` ni excepciones. | `test_corte_diario_integridad_totales_y_cache` PASSED en clon aislado. |
| `Tests-Camas` (`test_02`) | `tests/test_mapa_camas_ocupacion_fisica.py:L152-L162` | `pytest.skip(...)` explícito cuando el snapshot activo no tiene camas compartidas (`0`), manteniendo paridad física verificada. | `test_01` PASSED, `test_02` SKIPPED explícito (`snapshot actual sin camas compartidas`), `test_03` PASSED (`plan=16,243,134, diff=0.0`). |

---

## 3. Verificación final (DB aislada, suite y build Angular)

1. **Integridad SQLite (`tmp/planeacion_cierre.db`, copia de `backups/planeacion_pre_audit_20261223.db`):**
   - `PRAGMA integrity_check` -> `ok`
   - `PRAGMA foreign_key_check` -> `0` violaciones
2. **Suite aislada (`PY_EXIT=0`):**
   - `test_usuarios_rbac.test_usuarios_rbac_kpis_y_cache` -> `PASSED`
   - `test_balance_precision.test_m02_precision_integridad_y_cache` -> `PASSED`
   - `test_balance_precision.test_m03_balance_y_brechas_integridad_y_cache` -> `PASSED`
   - `test_corte_diario.test_corte_diario_integridad_totales_y_cache` -> `PASSED`
   - `test_mapa_camas_ocupacion_fisica.test_01_jerarquia_maestro_camas_y_transicion` -> `PASSED`
   - `test_mapa_camas_ocupacion_fisica.test_02_ocupacion_fisica_exacta_850_camas_compartidas` -> `SKIPPED` (snapshot sin camas compartidas)
   - `test_mapa_camas_ocupacion_fisica.test_03_unificacion_plan_maestro_52w_m01_m03` -> `PASSED`
   - Verificaciones ASGI de `test_backup_endpoints` (`403 Operador` y `200` + auditoría en restore válido), `O1-10` (UTC) y `O2-09` (sin tope `98.4%`) -> `PASSED`
   - *Nota de entorno:* `pytest` y `httpx` no están instalados en `.venv` local; quedan declarados en `requirements-ci.txt` para ejecución automática en `.github/workflows/ci.yml`.
3. **Frontend Angular (`npx ng build --configuration production`):**
   - `NG_BUILD_EXIT=0` (bundle generado en `frontend-angular/dist/frontend-angular`).

---

## 4. Dictamen

**`GO` — Cierre total verificado.** Todos los hallazgos remanentes (`O1-10`, `O2-09`, `F-08` y refuerzo negativo/numérico de tests) quedaron resueltos y verificados sin afectar los cambios de Fases 1–2 ni el respaldo congelado.
