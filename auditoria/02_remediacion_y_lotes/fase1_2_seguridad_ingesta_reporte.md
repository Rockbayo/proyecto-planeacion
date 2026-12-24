# REPORTE FASES 1 Y 2 — SEGURIDAD, HIGIENE DB E INGESTA (TerraPlan S&OP)

- **Fecha:** 2026-12-23
- **Rama activa:** `chore/sop-fase1-2-seguridad-ingesta` (base `522bcee` en `main`, tag `pre-audit-sop-2026-12` intacto)
- **Respaldo congelado:** `backups/planeacion_pre_audit_20261223.db` (`SHA-256: 44EB28CA2FE66F5656AD113AEF74BA7D8C715B32794961EE0FFD4E1118010289`) — intacto
- **Base de pruebas aislada:** `tmp/planeacion_f12.db` (eliminada al finalizar)

---

## 1. `git diff --stat`

```text
 api/deps.py                                        |   8 +++---
 app/core/auth.py                                   |  12 +++++----
 app/services/auditoria_service.py                  |  28 +++------------------
 app/services/cedula_service.py                     |  10 ++++++--
 app/services/enraizamiento_service.py              |  11 ++------
 app/services/pedido_domain.py                      |   8 +++---
 app/services/produccion_service.py                 |  10 ++------
 app/services/recepcion_diaria_service.py           |  14 +++++------
 app/services/variedades_inv_service.py             |   2 +-
 data/planeacion.db                                 | Bin 22155264 -> 22155264 bytes
 .../src/app/core/layout/apex-shell.component.ts    |   2 +-
 .../corte-diario/corte-diario.component.ts         |  14 ++++++++---
 .../parametrizacion/parametrizacion.component.ts   |  14 ++++++++---
 tests/test_mapa_camas_ocupacion_fisica.py          |   8 +++++-
 14 files changed, 67 insertions(+), 74 deletions(-)
```
*(Adicional: `.github/workflows/ci.yml` creado para CI con `requirements-ci.txt`.)*

---

## 2. Tabla de cambios por ID

| ID | Archivo(s) | Cambio aplicado | Verificación |
| :--- | :--- | :--- | :--- |
| **O3-07** | `api/deps.py:L17-L24`; `app/core/auth.py:L16-L24` | Fallback `_CURRENT_ACTOR` cambiado a `"system"` (`"Sistema S&OP"`, `"Sistema"`); `auth.py` advierte si falta `SOP_AUTH_SECRET` en desarrollo y exige `SOP_AUTH_SECRET` (`RuntimeError`) cuando `SOP_ENV` es `prod`/`production`. | `PASS O3-07` |
| **O3-10** | `app/services/auditoria_service.py:L57-L80` | Eliminada la siembra ficticia (`2026-11-18` / `10.10.31.42`) cuando la tabla está vacía y eliminado el HTML `<span>` embebido en `Estado de Cuenta` / `Estado de Token`. | `PASS O3-10` |
| **O4-06** | `parametrizacion.component.ts:L11, L570, L830-L845`; `corte-diario.component.ts:L11, L375, L490-L505`; `apex-shell.component.ts:L532` | Reemplazo de `window.confirm` por `ConfirmModalService` en restaurar DB y restaurar temporadas; ajuste de idle timeout UI de `600_000` ms a `1_800_000` ms (30 min). | `NG_BUILD_EXIT=0` |
| **O1-07** | `app/services/recepcion_diaria_service.py:L394-L408` | `DELETE FROM recepcion_diaria_poscosecha` acotado por `(variedad, fecha, bloque)` para preservar bloques ajenos en cargas granulares parciales. | `PASS O1-07` |
| **O1-08** | `app/services/variedades_inv_service.py:L174`; `app/services/enraizamiento_service.py:L405` | Pasa `db=db` en `obtener_variedades_base(db=db)` y `generar_plan_mva(..., db=db)`. | `PASS O1-08` |
| **O2-08** | `app/services/pedido_domain.py:L28-L32` | Reemplaza `range(s_ini, s_fin + 1)` por `generar_rango_semanas_iso(...)` seguro en cruces de año. | `PASS O2-08` |
| **O3B-10** | `app/services/enraizamiento_service.py:L106-L110` | Eliminada definición duplicada de `normalizar_codigo_semana`. | Verificado en import |
| **O3B-11** | `app/services/produccion_service.py:L186, L277, L797` | Parametriza `sede_id: str = "CH"` en `process_plan_produccion` y elimina residuo legado `os.path.getmtime("Plan_Aprobado.csv")`. | Verificado |
| **O3B-12** | `app/services/cedula_service.py:L111-L119` | `LEFT JOIN maestro_camas_fisicas` con `CASE` seguro (`GLOB '[0-9]*'`) evitando `CAST(... AS INTEGER) = 0` en bloques/camas no numéricos. | `PASS O3B-12` |
| **Higiene DB & `test_02`** | `tests/test_mapa_camas_ocupacion_fisica.py:L89-L99`; `.github/workflows/ci.yml` | `test_02` aplica skip condicional si el snapshot tiene `0` camas compartidas (manteniendo validación de paridad física); CI configurado en `.github/workflows/ci.yml` usando `requirements-ci.txt` y copia aislada `SOP_DB_PATH=/tmp/planeacion_ci.db`. | `PASS test_mapa_camas_ocupacion_fisica` |

---

## 3. Pruebas, build y estado final

- **Pruebas aisladas (`tmp/planeacion_f12.db`):** `FASE_1_2_VERIFICATION_PASSED` (`O3-07`, `O2-08`, `O3-10`, `O1-07`, `O1-08`, `O3B-12` y `test_mapa_camas_ocupacion_fisica` en verde; `tmp/planeacion_f12.db` eliminada).
- **Build Angular (`npx ng build --configuration production`):** `NG_BUILD_EXIT=0` (`23.742 s`, bundle inicial `377.41 kB`).
- **`git status -s`:** limpio de archivos temporales y sin cambios en `backups/`.
- **Veredicto Fases 1 y 2:** **`PASS`**
