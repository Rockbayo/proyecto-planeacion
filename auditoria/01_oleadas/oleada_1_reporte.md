# INFORME DE AUDITORÍA — OLEADA 1: SSOT, INGESTA, MANIFIESTO Y CORTES (TerraPlan S&OP)

- **Fecha:** 2026-12-23
- **Rama de auditoría:** `audit/sop-qa-fix-cierre` (tag `pre-audit-sop-2026-12`)
- **Respaldo base:** `backups/planeacion_pre_audit_20261223.db`
- **Restricción cumplida:** Cero modificaciones a código productivo, `data/seeds/` y `data/planeacion.db`.

---

## 1. Verificación de integridad DB (`PRAGMA`), `git status` y diagnóstico SSOT

### 1.1 Integridad SQLite (solo lectura sobre `backups/planeacion_pre_audit_20261223.db`) y `git status`
- **`PRAGMA integrity_check`:** `[('ok',)]` (estructura B-Tree e índices íntegros).
- **`PRAGMA foreign_key_check`:** `0` violaciones (`[]`).
- **`git status -s`:**
  - `M data/planeacion.db` (sigue modificada respecto a `924951b` porque está rastreada en Git y abierta por el servidor Uvicorn en modo WAL).
  - `?? auditoria/`
  - `?? backups/`

### 1.2 Diagnóstico de `plan_header`, `ingestas_manifest` y `siembra_activa.xlsx`
1. **Materialización de `plan_header`:**
   - No existe como tabla en `data/planeacion.db`. Se construye dinámicamente en memoria como contrato JSON en `app/core/normalizers.py:L295-L313` (`build_plan_header`), ensamblando `meta` (`build_plan_meta`), `inv_policy` (`build_inv_policy`), `goal_lines` (`build_goal_line`) y `vocabulary` (`CANONICAL_V2_VOCABULARY`). En exportaciones `.xlsx` se escribe en la hoja auxiliar `_meta` mediante `append_xlsx_meta_sheet` (`L316-L324`).
2. **Por qué `ingestas_manifest` tiene `0` filas:**
   - La tabla y sus helpers (`init_ingestas_manifest_table`, `existe_ingesta_sha256`, `registrar_ingesta_manifest`, `obtener_ultima_ingesta_manifest`) fueron introducidos en `app/core/database.py:L250-L351` (commit `947a399`).
   - Solo `persistir_siembra_actual_upload` (`app/services/ingestar_siembra_service.py:L191-L236`) invoca `registrar_ingesta_manifest("siembra_activa", ...)`. Ninguno de los otros servicios de ingesta (`variedad_service.py`, `presupuesto_service.py`, `recepcion_diaria_service.py`, `piloto_service.py`) registra sus cargas en `ingestas_manifest`, y no se ha ejecutado ninguna nueva carga de siembra desde ese commit.
3. **Resolución de `siembra_activa.xlsx` vs `Siembra Actual (8).xlsx` y residuos:**
   - `data/siembra_activa.xlsx` **no existe** en el clon porque `ingestar_siembra_service.py` solo la escribe en disco cuando el usuario sube un archivo vía `persistir_siembra_actual_upload()`. La tabla `siembras` (`910` filas) ya viene pre-poblada en `data/planeacion.db`.
   - `data/siembra_upload_meta.json` contiene `{"archivo": "Siembra Actual (8).xlsx", "fecha_carga": "2026-12-18 12:46"}` (metadato legado previo a `ingestas_manifest` que refleja el nombre original del archivo subido el 18-dic).
   - **Búsqueda global de `Siembra Actual (16).xlsx`:** `0` coincidencias en todo el código activo (`.py`, `.ts`, `.html`, `.json`, excluyendo `docs/archive/`).

### 1.3 Reconciliación de recepción, cortes, zonas horarias y *outliers*
- **Reconciliación `recepcion_diaria_cama` vs `recepcion_diaria_poscosecha`:**
  - `recepcion_diaria_cama`: `50,101` filas, `29,584,681` tallos (`2025-04-01` a `2026-12-12`).
  - `recepcion_diaria_poscosecha`: `18,982` filas, `29,584,681` tallos (`2025-04-01` a `2026-12-12`).
  - Diferencia en fechas compartidas: `0` tallos.
- **Duplicados en `ubicaciones`:** `0` duplicados sobre `(sede, bloque, nave, lado, cama)`.
- **Tablas `registros_cortes` (`0` filas) y `registros_perdidas` (`0` filas):** Modelos ORM v1 en `app/models/models.py:L113-L137` sin uso activo; fueron reemplazados operativamente por `ciclos_piloto_cortes` (`1,425` filas) y `ciclos_piloto_perdidas` (`1,235` filas).
- **Zonas horarias:** Mezcla de `datetime.utcnow` en `models.py` / `config_models.py` (campos `fecha_carga`, `fecha_actualizacion`, `updated_at`) vs `datetime.now()` local (`America/Bogota`) en `AuditoriaEventoSOP` y `registrar_ingesta_manifest`.
- **Outliers / stockouts:** En `recepcion_diaria_service.py` se descartan valores `<= 0` (`L248-L250`), impidiendo capturar días de *stockout* explícitos como `0`, y en `calibrar_cohorte_camas_granulares` (`L770-L810`) se acota `factor_ajuste` a `[0.90, 1.10]` con bloqueo si `progreso_ventana < 0.40`.

---

## 2. Hallazgos línea a línea (Oleada 1)

| ID | Archivo:Líneas | Severidad | Condición de disparo | Causa raíz literal (máx. 10 líneas) | Efecto observable | Cobertura de prueba | Remediación mínima |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **O1-01** | `app/services/ingestar_siembra_service.py:L157-L159` | **Blocker** | Subir Excel de siembra activa con una celda vacía o no numérica en `Plantas sembradas` o `Plantas muertas`. | `int(pd.to_numeric(row.get('Plantas sembradas', 0), errors='coerce') or 0)`: en Python `bool(float('nan'))` es `True`, por lo que `NaN or 0` retorna `NaN` y `int(NaN)` lanza `ValueError`. | Falla toda la transacción de ingesta de siembra con `ValueError: cannot convert float NaN to integer`. | Ausente. | Usar helper `_safe_int` con `pd.notna(val)` antes de convertir a `int` (igual que en `piloto_service.py:L55`). |
| **O1-02** | `app/services/ingestar_siembra_service.py:L135-L139` | **Blocker** | Llamar `ingestar_siembra_actual` con un Excel válido en columnas pero con fechas inválidas o 0 filas procesables. | Se ejecuta `db.query(Siembra).filter(...).delete()` (L136/L138) antes de iterar y validar si `siembras_agregadas > 0`. | Borra las 910 siembras activas comerciales en `planeacion.db` y deja el inventario vivo en `0` filas sin error. | Ausente. | Parsear y validar los lotes primero en memoria; abortar si `len(nuevas_siembras) == 0` antes de borrar `Siembra`. |
| **O1-03** | `app/services/ingestar_siembra_service.py:L16-L26` | **Mayor** | Excel con fechas en texto formato `DD/MM/YYYY` o `YYYY/MM/DD`. | `parse_date` solo intenta `'%Y-%m-%d'` y usa `except: pass` (L24-L25) silencioso, retornando `None`. | Descarta silenciosamente filas válidas de siembra en `L153` sin reportar rechazo al usuario. | Ausente. | Soportar múltiples formatos / `pd.to_datetime(..., errors='coerce')` y registrar conteo de filas omitidas. |
| **O1-04** | `app/services/database_sync_service.py:L67-L92, L104-L129` | **Mayor** | Ejecutar `sincronizar_plan_aprobado_detallado` o `sincronizar_pedidos_consolidados` desde un CWD distinto o con celdas `NaN`. | Rutas relativas al CWD (`"Plan_Aprobado.csv"`, `"PedidoConsolidado_master.xlsx"`) sin `get_data_dir()`, y patrón `pd.to_numeric(..., errors='coerce') or 0.0` (que retorna `NaN` si el resultado es `NaN`). | `NaN` propagado a `esquejes`/`camas` o fallo de archivo no encontrado si CWD cambia. | Ausente. | Usar `get_resource_path()`/`get_data_dir()` y reemplazar `or 0.0` por `pd.isna(v)`. |
| **O1-05** | `app/core/normalizers.py:L242-L244` | **Mayor** | Despliegue empaquetado (`is_frozen()`) o con `SOP_DATA_DIR` configurado. | `_theme_prefs_path()` retorna `pathlib.Path("data") / "theme_preferences.json"` relativo al CWD en vez de `get_data_dir()`. | Lee/escribe fuera de `%LOCALAPPDATA%/PlaneacionSOP/data` (posible `PermissionError` en `Program Files`). | Ausente. | Usar `get_data_dir() / "theme_preferences.json"`. |
| **O1-06** | `app/core/database.py:L250-L351`, `app/services/{variedad,presupuesto,recepcion_diaria,piloto}_service.py` | **Mayor** | Ingesta de variedades, presupuesto, recepción diaria o camas piloto. | `registrar_ingesta_manifest` solo se invoca en `ingestar_siembra_service.py`; los demás servicios de ingesta no registran SHA-256 en `ingestas_manifest`. | `ingestas_manifest` permanece en `0` filas y sin trazabilidad/deduplicación global de cargas. | Ausente. | Integrar `existe_ingesta_sha256` / `registrar_ingesta_manifest` en las ingestas de Excel restantes. |
| **O1-07** | `app/services/recepcion_diaria_service.py:L391-L418` | **Mayor** | Carga granular (`es_granular=True`) parcial de un solo bloque para una `(variedad, fecha)` que tenía otros bloques en consolidado. | `DELETE FROM recepcion_diaria_poscosecha WHERE variedad = :v AND fecha = :f` elimina todos los bloques de esa pareja antes de re-agregar solo desde `recepcion_diaria_cama`. | Si existían datos consolidados previos sin detalle de cama para otros bloques en esa fecha/variedad, se pierden. | Parcial (`test_ingesta_recepcion_granular.py`). | Restringir el `DELETE` por `(variedad, fecha, bloque)` o exigir carga completa por fecha. |
| **O1-08** | `app/services/variedades_inv_service.py:L170` | **Menor** | Llamar `obtener_sabanas_labores_semanales(db, ...)`. | Invoca `obtener_variedades_base()` sin pasar `db=db`, abriendo una segunda sesión `SessionLocal()` innecesaria. | Doble conexión SQLite simultánea por petición en M07. | Ausente. | Pasar `obtener_variedades_base(db=db)`. |
| **O1-09** | `app/services/presupuesto_service.py:L122` | **Menor** | Importar presupuesto sin columna `Área Productiva`. | Fallback rígido `61878.0` en lugar de consultar `SedeConfig.area_productiva_reducida_m2` (`62212.0`). | Cálculo `unids_m2p` desalineado contra el área configurada en SSOT. | Ausente. | Consultar `get_config(db).get_sede("CH").area_productiva_reducida_m2`. |
| **O1-10** | `app/models/models.py:L113-L137`, `app/core/database.py:L197` | **Observación** | Arranque del módulo `database.py` y auditoría de esquema v1/v2. | `registros_cortes` y `registros_perdidas` tienen `0` filas (reemplazadas por `ciclos_piloto_*`); `init_phase3_tables()` ejecuta `DELETE` de limpieza en cada import; mezcla `datetime.utcnow` vs `datetime.now()`. | Ruido de esquema heredado y timestamps mixtos UTC/local en auditoría vs cargas. | N/A. | Planificar deprecación de tablas v1 sin uso y estandarizar timestamps con zona horaria. |

---

## 3. Declaración de cierre por archivo auditado

| Archivo | Líneas totales / leídas | SQL / mutaciones DB | Redondeos / nulos | Hallazgos (IDs) | Estado |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `scripts/init_db.py` | 17 / L1–L17 | `Base.metadata.create_all` | N/A | — | `OK` |
| `app/core/database.py` | 358 / L1–L358 | DDL Fase 3/4, `ingestas_manifest`, `DELETE` saneamiento | `int(row[5] or 0)` | `O1-06`, `O1-10` | `Con hallazgos` |
| `app/core/paths.py` | 58 / L1–L58 | Copia seed `planeacion.db` si falta | N/A | — | `OK` |
| `app/core/normalizers.py` | 324 / L1–L324 | Lee `capacidad_service` en `build_inv_policy` | `int(round(...))` | `O1-05` | `Con hallazgos` |
| `app/models/models.py` | 875 / L1–L875 | Definición ORM (`46` tablas) | `datetime.utcnow` vs `datetime.now()` | `O1-10` | `Con hallazgos` |
| `app/models/config_models.py` | 166 / L1–L166 | Definición ORM configuración SSOT | `datetime.utcnow` | `O1-10` | `Con hallazgos` |
| `app/services/ingestar_siembra_service.py` | 236 / L1–L236 | `DELETE` + `INSERT` `siembras`, `Variedad`, `Ubicacion`, `ingestas_manifest` | `int(pd.to_numeric(...) or 0)` (riesgo `NaN`), `except: pass` | `O1-01`, `O1-02`, `O1-03` | `Con hallazgos` |
| `app/services/database_sync_service.py` | 333 / L1–L333 | `DELETE` + `bulk_save_objects` en `PlanAprobado*`, `PedidoConsolidado` | `pd.to_numeric(...) or 0.0` | `O1-04` | `Con hallazgos` |
| `app/services/recepcion_diaria_service.py` | 1470 / L1–L1470 (leído en Oleada 0 y verificado en Oleada 1) | UPSERT `recepcion_diaria_*`, `snapshots_proyeccion_per4`, `datalake_ejecuciones` | `int(round(...))`, `except: pass` (`L1469`) | `O1-06`, `O1-07` | `Con hallazgos` |
| `app/services/variedad_service.py` | 132 / L1–L132 | `INSERT`/`UPDATE` `variedades` + `ListaDeVariedad_master.xlsx` | `int(row['tiempodeciclo'])` | `O1-06` | `Con hallazgos` |
| `app/services/variedades_inv_service.py` | 296 / L1–L296 | `UPDATE` `variedades_inv.corte_luz` y `variedades.corte_luz` | `int(round(...))`, `pd.isna(...)` | `O1-08` | `Con hallazgos` |
| `app/services/presupuesto_service.py` | 194 / L1–L194 | `DELETE` + `INSERT` `presupuesto_produccion` por año | `round(..., 2/4)`, fallback `61878.0` | `O1-06`, `O1-09` | `Con hallazgos` |
| `app/services/piloto_service.py` | 330 / L1–L330 | Delegado a `PilotoRepository.upsert_ciclo` | `_safe_int`, `_safe_float`, `round(..., 1)` | `O1-06` | `Con hallazgos` |
| `app/repositories/piloto_repository.py` | 364 / L1–L364 | UPSERT `ciclos_piloto`, `ciclos_piloto_cortes`, `ciclos_piloto_perdidas` | `fillna(0)`, `replace(0, 1)`, `round(..., 1/2)` | — | `OK` |
| `data/siembra_upload_meta.json` y `data/seeds/*` | Inspección solo lectura | N/A | N/A | — | `OK` |

---

## 4. Handoff y veredicto de Oleada 1

- **Conteo final (Oleada 1):** `Blockers: 2 | Mayores: 5 | Menores: 2 | Observaciones: 1`
- **Decisión:** **`HOLD`** (existen `2` Blockers activos en ingesta de siembra: `O1-01` y `O1-02`).
- **Arrastres a Oleada 2 (Núcleo matemático S&OP):**
  - Verificar si `mva_service.py`, `forecast_service.py`, `capacidad_finita_service.py` y `calibracion_service.py` tienen el mismo patrón inseguro `pd.to_numeric(..., errors='coerce') or 0` (`NaN` truthy en Python).
  - Auditar la reconciliación de capacidad `1,120` vs `1,128` camas en `S202648` y el uso de `61,878` vs `62,212 m²` entre `ocupacion_service.py`, `presupuesto_service.py` y `mva_service.py`.
