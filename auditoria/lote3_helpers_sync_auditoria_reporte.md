# Informe de Auditoría — Lote 3 (`helpers`, `sync_plan`, `__init__` + Cierre de Rama)

- **Fecha:** 2026-12-23
- **Rama activa:** `refactor/enraizamiento-modularizacion` (base `main` `112f609`, tag `pre-audit-sop-2026-12` intacto)
- **Respaldo congelado:** `backups/planeacion_pre_audit_20261223.db`
  - **SHA-256:** `44EB28CA2FE66F5656AD113AEF74BA7D8C715B32794961EE0FFD4E1118010289` (intacto)

---

## 1. Cobertura por rango de líneas

| Archivo | Rango leído | `sqlite3.connect` | Estado |
| :--- | :--- | :---: | :--- |
| `app/services/enraizamiento/helpers.py` | `L1–L369` (100%) | `0` | Con hallazgos (`L3-01`, `L3-02`, `L3-03`) |
| `app/services/enraizamiento/sync_plan.py` | `L1–L234` (100%) | `0` | Con hallazgos (`L3-04`, `L3-05`) |
| `app/services/enraizamiento/__init__.py` | `L1–L7` (100%) | `0` | `OK` |
| `app/services/enraizamiento_service.py` (fachada) | `L1–L83` (100%) | `0` | `OK` (re-exporta toda la API pública y constantes) |

---

## 2. Tabla de hallazgos y remediación aplicada

| ID | Archivo:Líneas | Severidad | Causa raíz literal | Fix aplicado | Prueba / Verificación |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `L3-01` | `helpers.py:L200-L202` | **Menor** | Definición duplicada de `ESQUEJES_POR_CAMA_ESTANDAR = 5200` y `BANDEJAS_POR_CAMA_ESTANDAR = 46` (ya definidas en `L65–L66`). | Eliminado el bloque duplicado. | Revisión estática + suite aislada `tmp/`. |
| `L3-02` | `helpers.py:L313-L327` | **Menor** | `calcular_semana_siembra_desde_enraizamiento` duplicaba aritmética `date.fromisocalendar(...) + timedelta(weeks=3)` con `except Exception:` silencioso en lugar de delegar a `sumar_semanas_iso`. | Delegado a `sumar_semanas_iso(str(sem_enraizamiento_str), SEMANAS_ENRAIZAMIENTO)` con `logger.warning(...)` si falla. | Suite aislada `tmp/` (`PY_EXIT=0`). |
| `L3-03` | `helpers.py:L140-L150, L330-L343` | **Menor** | `cargar_temporadas_config` y `obtener_tolerancia_sobrecupo_sop` silenciaban excepciones de `get_config()` sin logging. | Añadido `logger.warning(...)` con contexto. | Revisión estática. |
| `L3-04` | `sync_plan.py:L148-L156` | **Mayor** | `sincronizar_plan_detallado_con_inventario_ajustado` definía `clean_sem_str()` local duplicando `normalizar_codigo_semana()`, sin normalizar formatos cortos/mixtos como `'S2640'` o `'S202640.0'`. | Reemplazado `clean_sem_str` por `normalizar_codigo_semana` de `helpers.py`. | Suite aislada `tmp/` (`PY_EXIT=0`). |
| `L3-05` | `sync_plan.py:L88-L89` | **Mayor** | `aplicar_corrimiento_fenologico_a_plan` hacía `int(r['Esquejes'])` e `int(r['Semana_Siembra'])` directo sin guarda ante `NaN`/`None` o prefijo `'S'`. | Reemplazado por `_safe_int(r.get('Esquejes', 0))` y `normalizar_codigo_semana(r.get('Semana_Siembra', ''))`. | Suite aislada `tmp/` (`PY_EXIT=0`). |

---

## 3. Verificación final y cierre de rama

- **Cero `sqlite3.connect`:** `STATIC_OK: zero sqlite3.connect in app/services/enraizamiento/`.
- **Pruebas aisladas sobre clon `tmp/` (eliminado al cerrar):**
  - `test_enraizamiento` (`2/2`): `PASSED`
  - `test_capacidad_finita_mva` (`13/13`): `PASSED`
  - `PY_EXIT=0`
- **Build Angular:** `npx ng build --configuration production` -> `NG_BUILD_EXIT=0`.
- **Higiene Git:** `data/planeacion.db` revertida (`git checkout -- data/planeacion.db`); `backups/` y `tmp/` excluidos del commit; `backups/planeacion_pre_audit_20261223.db` intacto (`SHA-256` verificado).

## 4. Dictamen

**`PASS` — Lotes 1, 2 y 3 de la modularización de `enraizamiento_service.py` auditados al 100% y listos para cierre/merge.**
