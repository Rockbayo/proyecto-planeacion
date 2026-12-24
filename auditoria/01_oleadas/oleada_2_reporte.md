# INFORME DE AUDITORÍA — OLEADA 2: NÚCLEO MATEMÁTICO S&OP (TerraPlan S&OP)

- **Fecha:** 2026-12-23
- **Rama de auditoría:** `audit/sop-qa-fix-cierre` (tag `pre-audit-sop-2026-12`)
- **Respaldo base:** `backups/planeacion_pre_audit_20261223.db`
- **Restricción cumplida:** Cero modificaciones a código productivo, `data/seeds/` y `data/planeacion.db`.

---

## 1. Reconciliación numérica cruzada (Camas `S202648`, 13 semanas, Área `m²`, `plan_header`)

### 1.1 SSOT en `planeacion.db` (`sedes_config` y `capacidad_bloques`)
- **`sedes_config` (`CH`):**
  - `camas_comerciales_actual = 1168.0`
  - `camas_comerciales_reducida = 1128.0`
  - `camas_inv = 48.0`
  - `semana_corte_reduccion = 202648`
  - `camas_reducidas = 48.0` (`1168 - 48 = 1120`, pero `1128` incluye `+8` camas del Bloque `07`)
  - `area_productiva_actual_m2 = 64878.0`, `area_productiva_reducida_m2 = 62212.0`
- **`capacidad_bloques` (`7` filas):**
  - Bloques comerciales `01..06`: `240 + 160 + 184 + 232 + 160 + 192 = 1,168` camas nominales; suma `area_productiva_m2 = 62,211.99 m² ≈ 62,212.0 m²`.
  - Bloque `INV`: `48` camas (`2,835.02 m²`, `es_comercial = False`).
  - Bloque `07`: **no existe** en `capacidad_bloques` ni en `maestro_camas_fisicas` (`1,176` filas), pero se inyecta dinámicamente en `capacidad_service.py:L157-L197` (`8` camas).

### 1.2 Divergencia cruzada detectada (`1,120` vs `1,128` camas y `61,878` vs `62,212 m²`)
1. **Camas post-S202648:**
   - `capacidad_service.py:L66` (`_aplicar_capacidad_operativa`) calcula `cap_op = resumen_maestro["post_transicion"]` desde `maestro_camas_fisicas` = **`1,120`** camas (excluye Bloque 07).
   - `capacidad_service.py:L201` (`censo_totales`) suma `df_com["Camas_Capacidad"]` incluyendo la fila inyectada de Bloque `07` = **`1,128`** camas.
   - `capacidad_finita_service.py:L33` (`TECHO_DESDE_S202648`) y `mva_service.py:L852` usan **`1,128`** camas (mientras los docstrings en ambos archivos declaran `1,120`).
   - `ocupacion_service.py:L139-L143` declara `CAMAS_COMERCIALES_REDUCIDAS = 1128.0`, pero `CAPACIDAD_BLOQUES_REDUCIDA` (`L162`) suma `1,120` camas (`224+144+168+232+160+192`).
2. **Área productiva (`61,878` vs `62,212 m²`):**
   - `ocupacion_service.py:L145-L146` y `produccion_service.py:L528` usan `62,212.0 m²` (desde `SedeConfig`).
   - `presupuesto_service.py:L122` usa fallback rígido `61878.0`, y `m01_m03_router.py:L205` usa fallback `61878.0` si `presupuesto_map` no tiene el dato.
3. **Regla de 13 semanas y ocupación de ciclo:**
   - `capacidad_finita_service.py:L160-L179` (`semanas_ocupadas_por_ciclo`) avanza en pasos de `7` días (`w_idx * 7` con `ceil(total_dias / 7.0)`). Cuando `total_dias % 7 != 0` y la siembra cae en mitad de semana (ej. jueves), puede omitir la última semana ISO parcial de ocupación.

---

## 2. Hallazgos línea a línea (Oleada 2)

| ID | Archivo:Líneas | Severidad | Condición de disparo | Causa raíz literal (máx. 10 líneas) | Efecto observable | Cobertura de prueba | Remediación mínima |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **O2-01** | `app/services/forecast_service.py:L9-L14, L202, L274-L276`, `app/services/mva_service.py:L199-L200, L1042, L1084` | **Blocker** | Cortes proyectados que caen en día **Domingo** entre Tramo 1 y Tramo 2/3. | `isocalendar_to_string(dt)` (`forecast_service.py:L12`) suma `+1 día` para que el Domingo inicie la semana `W+1`. Tramo 1 usa `isocalendar_to_string`, pero Tramo 2 (`forecast_service.py:L275`), `proyectar_cosecha_desde_mva` (`mva_service.py:L199`) y `generar_forecast_3_tramos` sin GDD (`mva_service.py:L1084`) usan `dt.isocalendar()` sin `+1 día`. | Desfase de 1 semana completa en cortes dominicales (especialmente temporadas Pico San Valentín/Madres con Domingo activo) entre Tramo 1 y Tramos 2/3. | Ausente. | Estandarizar todas las proyecciones de cosecha a una única función canónica de semana operativa (`isocalendar_to_string` o ISO lunes-domingo). |
| **O2-02** | `app/services/export_plataforma_service.py:L166`, `app/services/pedido_domain.py:L187, L298` | **Blocker** | Exportar matriz estándar ERP en `pedido_domain.exportar_matriz_estandar_erp` o activar el fallback pandas de `procesar_plantillas_plataforma`. | `pd.ExcelWriter(..., engine="xlsxwriter")`, pero `xlsxwriter` **no** figura en `requirements.txt` ni está instalado en `.venv`. | `ModuleNotFoundError: No module named 'xlsxwriter'` en tiempo de ejecución al exportar matrices ERP (`pedido_domain.py`). | Ausente (`test_plan_header_contracts.py` prueba `/api/pedido-mva/export?tipo=mensual`, que usa otra ruta con `openpyxl`). | Cambiar `engine="xlsxwriter"` a `engine="openpyxl"` (o agregar `xlsxwriter` a `requirements.txt`). |
| **O2-03** | `app/services/mva_service.py:L833, L853, L888, L915` | **Mayor** | Nivelación y descarte del Tramo 3 (`_aplicar_nivelacion_y_descarte_tramo3`) cuando una semana supera `plan * factor_max`. | Usa `tallos_cama = float(ESQUEJES_POR_CAMA_ESTANDAR)` (`5,200`) para convertir camas libres a holgura de **tallos** (`(max_camas - camas) * 5200`), sin multiplicar por aprovechamiento (`~0.82–0.85`). | Sobreestima la holgura física en tallos de `w+1` en ~`18%` (`5,200` en lugar de `~4,420` tallos/cama) y subestima `camas_map` al descontar descartes. | Ausente. | Multiplicar `tallos_cama` por el aprovechamiento promedio de la finca/flor (`5200 * aprov`). |
| **O2-04** | `app/services/capacidad_finita_service.py:L160-L179` | **Mayor** | Lotes sembrados a mitad de semana (miércoles–domingo) cuyo `total_dias` no es múltiplo de 7. | `semanas_ocupadas_por_ciclo` muestrea únicamente `fecha_siembra + timedelta(days=w_idx * 7)` para `w_idx in range(ceil(total_dias / 7.0))`. | Si `fecha_siembra` es viernes y `total_dias = 83` (`ceil = 12`), el día 82 cae en miércoles de una semana ISO posterior a `w_idx=11` (`día 77`), omitiendo la semana final de ocupación física. | Parcial (`test_02` en `test_capacidad_finita_mva.py` usa lunes). | Incluir explícitamente la semana ISO de `fecha_siembra + timedelta(days=total_dias - 1)` al final de la lista. |
| **O2-05** | `app/services/forecast_service.py:L213, L285` | **Mayor** | Proyección diaria en `generar_forecast_13wk` con valores fraccionales de tallos. | Trunca con `int(tallos_esperados)` e `int(tallos_est)` en lugar de `int(round(...))`, mientras `mva_service`, `corte_service` y `normalizers` usan `round()`. | Sesgo sistemático a la baja (~`0.5` tallos por registro diario) en `generar_forecast_13wk`. | Ausente. | Usar `int(round(tallos_esperados))` o sumar `float` antes de redondear tras el `pivot_table`. |
| **O2-06** | `app/services/capacidad_service.py:L66, L201`, `app/services/capacidad_finita_service.py:L33`, `app/services/ocupacion_service.py:L140, L162` | **Mayor** | Consultas de capacidad operativa y techo post-S202648 entre módulos. | `capacidad_service._aplicar_capacidad_operativa` usa `1,120` camas (`maestro_camas_fisicas`), mientras `censo_totales` y `capacidad_finita_service` usan `1,128` (+8 de Bloque 07) y `ocupacion_service` mezcla `1,128` con bloques que suman `1,120`. | Inconsistencia de 8 camas entre KPI de tarjeta superior (`1,120`) y censo/techo MVA (`1,128`). | Débil (`test_capacidad_finita_mva.py` tiene docstring `1,120` y assert `1128`). | Definir en `SedeConfig` un único campo oficial post-S202648 incluyendo/excluyendo Bloque 07 de forma uniforme. |
| **O2-07** | `app/services/calibracion_service.py:L218, L403-L405` | **Mayor** | Ejecutar `ejecutar_iteraciones_segmentadas_por_flor` con `df_wf` vacío o `alpha` calibrado fuera de `1.0`. | `L218` accede a `df_wf['Semana_Estimada'].iloc[0]` sin verificar `df_wf.empty`; `L403` busca `alpha == 1.0` en `df_iter_total` cuando la grilla está acotada a `[0.05..0.85]`. | `IndexError` con `df_wf` vacío; y `wape_anterior_global` cae al `max()` de toda la grilla inflando artificialmente `reduccion_error_%`. | Ausente. | Validar `if df_wf.empty` y evaluar explícitamente `(1.0, 9)` como punto base antes de calcular `wape_anterior_global`. |
| **O2-08** | `app/services/mva_service.py:L730`, `app/services/pedido_domain.py:L24` | **Menor** | `sincronizar_plan_detallado_desde_pedido_master` y `obtener_semanas_temporada_alta`. | `mva_service.py:L730` llama `generar_plan_mva()` sin pasar `db=db` (abre segunda sesión); `pedido_domain.py:L24` itera `range(s_ini, s_fin + 1)` entero (si cruza cambio de año `202652..202703` genera `202654..202699`). | Doble sesión SQLite en sincronización y claves imposibles si una temporada cruzara fin de año. | Ausente. | Pasar `db=db` en `L730` y usar `generar_rango_semanas_iso` en `pedido_domain.py:L24`. |
| **O2-09** | `app/services/forecast_service.py:L18, L26`, `app/services/dashboard_service.py:L113-L124` | **Observación** | Lectura de `_CACHE_HISTORICO_MTIME` y KPIs de `dashboard_service`. | `_CACHE_HISTORICO_MTIME` nunca se lee; `dashboard_service.py:L113-L124` capa `cob_pct = min(98.4, ...)` y usa fallback `98.4` / `28` camas si falta dato. | Variable muerta en `forecast_service`; tope cosmético `98.4%` en `obtener_signos_vitales_plataforma`. | N/A. | Eliminar `_CACHE_HISTORICO_MTIME` y revisar si `98.4%` debe ser real sin tope artificial. |

---

## 3. Auditoría de `tests/test_*.py` vinculados (Reglas anti-omisión)

| Archivo de test | Veredicto | Mocks / Fixtures | Hallazgo de calidad y prueba negativa faltante |
| :--- | :--- | :--- | :--- |
| `tests/test_balance_precision.py` (L1–62) | **Débil** | Usa `planeacion.db` real (`SessionLocal()`). | Valida estructura JSON, ausencia de `NaN` y latencia `< 250ms`, pero **no** verifica conservación de masa ni paridad numérica (`oferta_total == sum(tramos)` o `M01 == M03`); sin pruebas negativas (BD vacía / horizonte inválido). |
| `tests/test_capacidad_finita_mva.py` (L1–270) | **Engañoso** | `MockVar`, `MockUbi`, `MockSiembra` + `SessionLocal()` real. | `test_01` y `test_03` declaran `1,120` camas en docstrings pero asertan `1128`. `test_05_blindaje_dinamico_temporadas` (`L263-L270`) promete validar `camas_faltantes_temporada == 0.0` pero solo aserta `len(sems_prot) > 0`. Faltan pruebas negativas con fechas en mitad de semana y `total_dias % 7 != 0`. |
| `tests/test_corte_diario.py` (L1–28) | **Débil** | `SessionLocal()` real. | Solo verifica presencia de claves y `elapsed_ms < 25ms`, pero **no** verifica la invariante Hamilton/Hare (`sum(dias) == Total Tallos` / diferencia `0` tallos) ni semanas con festivos Emiliani. |
| `tests/test_plan_header_contracts.py` (L1–108) | **Sólido** (con vacío negativo) | `patch` de JWT/JTI (`_auth_patches`). | Verifica contratos `meta`, `plan_header`, `cap_cama`, hojas `_meta` en `.xlsx` y `ingestas_manifest` aislado en `tmp_path`. Falta prueba negativa de rol no autorizado (`403`) y exportación ERP `pedido_domain`. |
| `tests/test_racama_v2_contracts.py` (L1–149) | **Sólido** | `patch` de JWT/JTI y `_theme_prefs_path`. | Valida vocabulario IBCS V2, `goal_lines`, `inv_policy`, fallback de tema inválido y limpieza de cachés. Faltan pruebas negativas de `fmtPct` con `roundHalf`. |
| Resto de `tests/test_*.py` (`15` archivos: `test_abastecimiento_mva`, `test_actas_plan_maestro`, `test_arquitectura_desacoplada`, `test_backup_endpoints`, `test_capacidad_ocupacion`, `test_curvas`, `test_dashboard_m01`, `test_enraizamiento`, `test_fase3_etapa2_ml_clima`, `test_fase4_etapa3_signos_vitales`, `test_fenologia_gdd_rolling`, `test_ingesta_recepcion_granular`, `test_mapa_camas_ocupacion_fisica`, `test_parametrizacion`, `test_usuarios_rbac`) | **NO AUDITADO** | — | Pendientes por límite de alcance; `test_backup_endpoints.py` ya fue auditado en Oleada 0 (`Débil` por ausencia de test 403 y restore válido). |

---

## 4. Declaración de cierre por archivo y Handoff

| Archivo | Líneas totales / leídas | SQL / mutaciones DB | Redondeos / nulos | Hallazgos (IDs) | Estado |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `app/services/mva_service.py` | 1308 / L1–L1308 | `DELETE` + `bulk_save_objects` `PedidoConsolidado`, `PlanAprobadoDetallado` | `_safe_float`, `_safe_int`, `fillna(0.0)` | `O2-01`, `O2-03`, `O2-08` | `Con hallazgos` |
| `app/services/forecast_service.py` | 376 / L1–L376 | Solo lectura ORM (`Variedad`, `Siembra`) | `int(tallos)` (trunca), `fillna(0)` | `O2-01`, `O2-05`, `O2-09` | `Con hallazgos` |
| `app/services/balance_service.py` | 115 / L1–L115 | Solo lectura vía `database_sync_service` | `round(cob, 2)` | — | `OK` |
| `app/services/ocupacion_service.py` | 1148 / L1–L1148 (Oleada 0 + re-verificado) | `CapacidadBloque`, `SedeConfig`, `MaestroCamaFisica` | `round(..., 1/2)`, `fillna(0.0)` | `F-04` / `O2-06` | `Con hallazgos` |
| `app/services/capacidad_service.py` | 589 / L1–L589 | `Ubicacion`, `Siembra`, `AuditoriaEventoSOP` | `round(..., 1/2)`, `fillna(0)` | `O2-06` | `Con hallazgos` |
| `app/services/capacidad_finita_service.py` | 611 / L1–L611 | Lectura `datalake_ejecuciones` | `math.ceil`, `round(..., 1/4)` | `O2-04`, `O2-06` | `Con hallazgos` |
| `app/services/calibracion_service.py` | 633 / L1–L633 | Lee `DatalakeEjecucion`; escribe `EspecieCultivoConfig`, `OperacionGobernanzaConfig` | `round(..., 1/2/3)` | `O2-07` | `Con hallazgos` |
| `app/services/fenologia_service.py` | 785 / L1–L785 | Lee `clima_diario_sede`, `historico_curvas`; actualiza `ml_modelo_metadata` | `math.floor`, `round(..., 1/2)`, `fillna(0)` | — | `OK` |
| `app/services/curvas_service.py` | 358 / L1–L358 | Lee/inserta `HistoricoCurva` | `_to_float`, `_to_int` | — | `OK` |
| `app/services/corte_service.py` | 533 / L1–L533 | Lee/actualiza `OperacionGobernanzaConfig.temporadas_json` | Hamilton/Hare (`math.floor`), `int(round(...))` | — | `OK` |
| `app/services/clima_service.py` | 366 / L1–L366 | UPSERT `clima_diario_sede` | `round(..., 1/2)` | — | `OK` |
| `app/services/ml_forecast_service.py` | 632 / L1–L632 | UPSERT `ml_predicciones_hibridas`, `INSERT` `ml_modelo_metadata` | `int(round(...))`, `fillna(0)` | — | `OK` |
| `app/services/dashboard_service.py` | 278 / L1–L278 | Solo lectura agregada | `min(98.4, ...)`, `round(..., 1/2)` | `O2-09` | `Con hallazgos` |
| `app/services/export_plataforma_service.py` | 176 / L1–L176 | Ninguna | `int(round(...))`, `engine="xlsxwriter"` | `O2-02` | `Con hallazgos` |
| `app/services/pedido_domain.py` | 343 / L1–L343 | Lectura `Variedad`, `PedidoConsolidado` | `fillna(0)`, `engine="xlsxwriter"` | `O2-02`, `O2-08` | `Con hallazgos` |
| `app/services/enraizamiento_service.py` | 4036 / 0 | — | — | — | `NO AUDITADO (excede ventana de lectura en Oleada 2; arrastrado a cierre/Oleada 3)` |
| `app/services/produccion_service.py` | 838 / 0 | — | — | — | `NO AUDITADO (arrastrado por alcance en Oleada 2)` |
| `app/services/siembra_service.py` | 839 / 0 | — | — | — | `NO AUDITADO (arrastrado por alcance en Oleada 2)` |
| `app/services/cedula_service.py` | 451 / 0 | — | — | — | `NO AUDITADO (arrastrado por alcance en Oleada 2)` |
| `api/pedido_mva_service.py` | 885 / 0 | — | — | — | `NO AUDITADO (arrastrado a Oleada 3 junto con routers API)` |

### Veredicto de Oleada 2
- **Conteo final (Oleada 2):** `Blockers: 2 | Mayores: 5 | Menores: 1 | Observaciones: 1`
- **Decisión:** **`HOLD`** (`O2-01` desfase Domingo entre Tramo 1 y Tramos 2/3; `O2-02` dependencia faltante `xlsxwriter` en exportación ERP/fallback).
- **Arrastres a Oleada 3:**
  - Auditar `api/pedido_mva_service.py` y los `except Exception: pass` en `api/deps.py`, `app/core/config_provider.py` y `enraizamiento_service.py`.
  - Resolver en fase de remediación los Blockers acumulados (`F-01`, `F-02`, `F-03`, `O1-01`, `O1-02`, `O2-01`, `O2-02`).
