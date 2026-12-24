# Reporte P1 — Auditoría Línea a Línea (`siembra`, `produccion`, `cedula`)

- **Fecha:** 2026-12-23
- **Rama activa:** `audit/p1-servicios-pesados` (creada desde `main` `63ef012`, tag `pre-audit-sop-2026-12` intacto)
- **Respaldo congelado:** `backups/planeacion_pre_audit_20261223.db`
  - **SHA-256:** `44EB28CA2FE66F5656AD113AEF74BA7D8C715B32794961EE0FFD4E1118010289` (intacto)
- **Higiene Git y `tmp/`:** `data/planeacion.db` revertida (`git checkout -- data/planeacion.db`), `data/seeds/` sin tocar, clon temporal `tmp/planeacion_p1_audit.db` eliminado al cerrar (`tmp/` vacío).

---

## 1. Cobertura por rango de líneas

| Archivo | Bloques leídos | `sqlite3.connect` | Estado |
| :--- | :--- | :---: | :--- |
| `app/services/siembra_service.py` | `L1–L450`, `L451–L840` (100%) | `0` | Con hallazgos (`P1-S01`, `P1-S02`, `P1-S03`) |
| `app/services/produccion_service.py` | `L1–L450`, `L451–L832` (100%) | `0` | Con hallazgos (`P1-P01`, `P1-P02`, `P1-P03`) |
| `app/services/cedula_service.py` | `L1–L457` (100%) | `0` | Con hallazgos (`P1-C01`) |

---

## 2. Hallazgos y remediación aplicada

| ID | Archivo:Líneas | Severidad | Causa raíz literal | Fix aplicado | Prueba / Verificación |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `P1-S01` | `siembra_service.py:L138-L140` | **Mayor** | `generar_plano_siembra_semanal` comparaba `Semana_Enraizamiento` como `astype(str)` directo contra `str(sem_enraizamiento)`, exponiendo desajuste si llegaban formatos `'S202643'` o `'202643.0'`. | Normalizadas ambas partes con `normalizar_codigo_semana(...)`. | `SIEMBRA_OK` en clon `tmp/` (`df_plano_detallado` generado). |
| `P1-S02` | `siembra_service.py:L200-L202` | **Mayor** | `int(r['Bandejas_Reales'])` e `int(r.get('Esquejes_Reales', ...))` sin guarda ante `NaN`/`None` en fila. | Reemplazados por `_safe_int(...)` de `enraizamiento_service`. | `SIEMBRA_OK` + `test_enraizamiento` + `test_capacidad_finita_mva`. |
| `P1-S03` | `siembra_service.py:L125, L177, L421` | **Menor** | `except Exception:` silenciosos en consultas de `EjecucionEnraizamiento`, `Variedad` y `obtener_dimensiones_camas_bloques`. | Añadido `logger` a nivel de módulo y `logger.warning(...)` con contexto. | Revisión estática y ejecución en `tmp/`. |
| `P1-P01` | `produccion_service.py:L765-L771` | **Mayor** | `sincronizar_plan_maestro_y_detallado` capturaba excepción de `sincronizar_plan_aprobado` / `sincronizar_plan_aprobado_detallado` sin hacer `db.rollback()`, arriesgando `PendingRollbackError` en la sesión inyectada. | Añadido `if db is not None: db.rollback()` antes de `logger.warning(...)`. | `PRODUCCION_OK: total_filas=3784` en clon `tmp/`. |
| `P1-P02` | `produccion_service.py:L17, L196, L829` | **Menor** | Fallbacks de `get_config()`, temporadas y `obtener_resumen_plan_vigente` sin `logger.warning(...)`. | Añadido `logger.warning(...)` con contexto en los 3 puntos. | `PRODUCCION_OK` en clon `tmp/`. |
| `P1-C01` | `cedula_service.py:L36` | **Menor** | `formatear_fecha_corta` retornaba `str(dt)` ante excepción sin dejar traza en log. | Añadido `logger` de módulo y `logger.warning(...)`. | `CEDULA_OK: cedulas=910` en clon `tmp/`. |

---

## 3. Verificación final

- **Estática SQLite:** `STATIC_OK: zero sqlite3.connect in siembra, produccion, cedula`.
- **Clon aislado (`tmp/planeacion_p1_audit.db`, eliminado al cerrar, `PY_EXIT=0`):**
  - `PRODUCCION_OK: total_filas=3784`
  - `CEDULA_OK: cedulas=910`
  - `SIEMBRA_OK: keys=['df_plano_detallado', 'df_resumen_bloques', 'df_resumen_diario', 'kpis', 'mano_obra']`
  - `test_enraizamiento` (`2/2`): `PASSED`
  - `test_capacidad_finita_mva` (`13/13`): `PASSED`
- **Build Angular:** `npx ng build --configuration production` -> `NG_BUILD_EXIT=0`.

## 4. Dictamen

**`PASS` — P1 (`siembra_service.py`, `produccion_service.py`, `cedula_service.py`) auditado al 100% y sin pendientes bloqueantes.**
