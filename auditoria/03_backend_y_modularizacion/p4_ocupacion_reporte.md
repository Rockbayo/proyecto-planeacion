# Reporte P4 (Paso 2) — Auditoría de `ocupacion_service.py` (TerraPlan S&OP)

- **Fecha:** 2026-12-23
- **Rama activa:** `audit/p4-ocupacion` (creada desde `main` `54a7c66`, tag `pre-audit-sop-2026-12` intacto)
- **Respaldo congelado:** `backups/planeacion_pre_audit_20261223.db`
  - **SHA-256:** `44EB28CA2FE66F5656AD113AEF74BA7D8C715B32794961EE0FFD4E1118010289` (intacto)
- **Higiene Git y `tmp/`:** `data/planeacion.db` sin cambios rastreados, `data/seeds/` sin tocar, clon temporal `tmp/planeacion_p4_ocupacion.db` eliminado al cerrar (`tmp/` vacío).

---

## 1. Cobertura de lectura

| Archivo | Bloques leídos | `sqlite3.connect` | Estado |
| :--- | :--- | :---: | :--- |
| `app/services/ocupacion_service.py` | `L1–L600`, `L601–L1148` (100%) | `0` | Con hallazgos (`OCU-01`, `OCU-02`, `OCU-03`) |

---

## 2. Hallazgos reales y fixes mínimos aplicados

| ID | Archivo:Líneas | Severidad | Causa raíz literal | Fix aplicado | Verificación |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `OCU-01` | `ocupacion_service.py:L79-L106` | **Mayor** | En `guardar_config_capacidad`, `should_close = False` se definía dentro del `try:` después del import, arriesgando `UnboundLocalError` en `finally` y `db.rollback()` sobre `None` si fallaba antes de abrir sesión. | Inicializado `should_close = False` antes del `try:`, validado `if db is not None:` en `rollback()` y `close()`, y añadido `limpiar_cache_ocupacion()`. | Revisión estática + suite aislada `tmp/`. |
| `OCU-02` | `ocupacion_service.py:L170, L454-L463, L981` | **Mayor** | `inicializar_o_cargar_capacidad` y `inicializar_o_generar_maestro_camas` creaban tablas con `bind=engine` global en vez de `db.get_bind()`; `calcular_ocupacion_semanal_52w` consultaba `plan_aprobado_detallado` con `engine.connect()` directo (saltándose la sesión `db` inyectada) y llamaba `generar_plan_mva(...)` sin `db=db`. | Migrados `bind=db.get_bind()`, consulta directa sobre `db.execute(...)` con `logger.warning`, y `db=db` en `generar_plan_mva`. | `test_mapa_camas_ocupacion_fisica` (`3/3`), `test_capacidad_ocupacion` (`2/2`), `test_capacidad_finita_mva` (`13/13`) `PASSED`. |
| `OCU-03` | `ocupacion_service.py:L1107-L1146` | **Mayor** | `actualizar_cama_maestro` y `marcar_nave_baja_maestro` persistían cambios en `maestro_camas_fisicas` sin invalidar `_CACHE_OCUPACION_DICT` ni `invalidate_all_sop_caches()`. | Invocados `limpiar_cache_ocupacion()` e `invalidate_all_sop_caches()` tras `db.commit()` en ambas funciones. | `test_capacidad_ocupacion_integridad_semaforo_y_cache` `PASSED`. |

### Reglas S&OP y falsos positivos verificados
- **Regla física de camas y tope de 13 semanas:** `obtener_estado_ocupacion_actual` deduplica camas compartidas por `(Nave, Lado, Cama)` y acota al 100%; `calcular_ocupacion_semanal_52w` usa `semanas_ocupadas_por_ciclo(..., DIAS_PREPARACION_CAMA)` (máx. 91 días / 13 semanas) y transición `1,168 -> 1,128` camas (incl. Bloque 07) en `S202648`.
- **Deuda menor documentada:** los docstrings en `L165` y `L748` aún mencionan `61,878 m2` en texto aunque el cálculo real usa `AREA_PRODUCTIVA_TOTAL_M2` (`62,212.0` desde `SedeConfig`).

---

## 3. Verificación final (`tmp/` eliminado al cerrar, `PY_EXIT=0`)

- `test_mapa_camas_ocupacion_fisica` (`3/3` incl. `test_02`): `PASSED`
- `test_capacidad_ocupacion` (`2/2`): `PASSED`
- `test_capacidad_finita_mva` (`13/13`): `PASSED`
- `PRAGMA integrity_check = ok`, `PRAGMA foreign_key_check = 0`

## 4. Dictamen

**`PASS` — `ocupacion_service.py` auditado al 100% y verificado sin regresiones.**
