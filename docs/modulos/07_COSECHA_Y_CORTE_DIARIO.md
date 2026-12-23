# 07 · Cosecha & Corte Diario (`corte-diario`)

---

## 1. Propósito Operativo en S&OP
Desagrega el volumen semanal proyectado de cosecha en programación **día a día** (`Lunes` a `Domingo`) considerando el perfil biológico real de corte, la jornada laboral, festivos colombianos y reglas especiales de temporada; adicionalmente consolida el balance de oferta biológica vs. Plan de Producción por **Temporada** y permite editar/restaurar las ventanas de temporadas.

---

## 2. Mapa de Archivos y Dependencias

| Capa | Archivo / Símbolo | Rol |
|---|---|---|
| **Frontend Component** | `frontend-angular/src/app/features/corte-diario/corte-diario.component.ts` | Standalone `OnPush`, 4 KPIs, selector de semana, 2 sub-tabs (`matrices`, `temporadas`), checkboxes de festivos/modo, confirmación antes de restaurar temporadas, guarda anti-doble clic en guardado, feedback `critical` en error y exportación CSV. |
| **Router FastAPI** | `api/routers/corte_curvas_actas_router.py` → `get_corte_diario`, `post_corte_diario_temporadas`, `post_corte_diario_temporadas_restaurar` | Cálculo diario con caché por `(semana, modo, festivos)` y mutaciones de temporadas con `invalidate_all_sop_caches()`. |
| **Servicios Python** | `app/services/corte_service.py` (`DIAS_SEMANA_NOMBRES`, `cargar_config_temporadas`, `guardar_config_temporadas`, `restaurar_config_temporadas_estandar`, `detectar_festivos_semana`, `obtener_info_temporada`, `calcular_capacidad_laboral`, `calcular_distribucion_diaria_porcentual`, `ajustar_porcentajes_enteros`, `generar_matriz_corte_diario`, `calcular_metricas_corte_diario`, `consolidar_balance_temporadas`, `obtener_flores_activas_corte`)<br>`app/services/recepcion_diaria_service.py` (`obtener_perfil_biologico_corte`)<br>`app/services/mva_service.py` (`generar_forecast_3_tramos`) | Perfiles biológicos (`NORMAL_6D` / `LUNES_FESTIVO_5D`), detección de festivos, capacidad laboral, matriz diaria y balance por temporadas. |
| **Tablas SQLite** | `recepcion_diaria_poscosecha`, `plan_aprobado`, `variedades`, configuración de temporadas y festivos | Lectura de forecast/recepción y persistencia de ventanas de temporadas. |

---

## 3. Contratos de API

### `GET /api/corte-diario`
- **Query params:** `semana` (`Optional[str]`), `modo` (`"biologico"` | operativo), `festivos` (`Optional[str]`, lista separada por comas; si es `None`, usa `detectar_festivos_semana`).
- **Respuesta JSON:**
  - `semana_target`, `semanas` (`sems_h[:24]`), `modo`, `dias_nombres`
  - `festivos_detectados`, `festivos_detalle`, `dias_festivos`
  - `kpis`: `{ tot_vol_sem, num_vars_act, ritmo_prom, dias_con_actividad, dia_pico, vol_pico, pct_pico, operarios_req, total_horas, lbl_jornada }`
  - `distribucion_pct`, `matriz_diaria`, `totales_diario`
  - `balance_temporadas`, `totales_temporadas` (`{ plan, oferta, diff, cobertura }`), `kpis_temporadas`, `temporadas`.

### Mutaciones (`POST`)
- `POST /api/corte-diario/temporadas`: `{ temporadas: [...] }` → `guardar_config_temporadas` + `invalidate_all_sop_caches()`.
- `POST /api/corte-diario/temporadas/restaurar`: restaura configuración estándar de temporadas (`restaurar_config_temporadas_estandar`) + `invalidate_all_sop_caches()`.

---

## 4. Lógica Matemática y Reglas de Negocio

1. **Régimen Biológico vs. Regla de Temporada:**
   - Si `modo == "biologico"` y la semana **no** es temporada especial (`es_temporada_domingo`, `s_pre`, `s_ini`), consulta `obtener_perfil_biologico_corte()` según régimen (`LUNES_FESTIVO_5D` si `"Lunes"` está en `dias_festivos`, o `NORMAL_6D` en caso contrario).
   - Pone en `0.0` los días festivos seleccionados, renormaliza los porcentajes a `100%` y ajusta a enteros exactos mediante `ajustar_porcentajes_enteros()`.
   - En semanas de temporada especial o modo estándar, delega en `calcular_distribucion_diaria_porcentual(info_temp, horas, total_horas, flores_db)`.
2. **Balance por Temporadas (`consolidar_balance_temporadas`):**
   - Cruza `df_fc` contra `obtener_plan_aprobado_df(db)` por cada ventana configurada en `temporadas`, redondeando `Plan de Producción`, `Oferta Biológica` y `Diferencia` a enteros (`round(..., 0)`).

---

## 5. Lógica Frontend (`corte-diario.component.ts`)
- **Pestaña `matrices`:** tabla de distribución porcentual diaria, gráfica de corte diario y matriz detallada por variedad con `totales_diario`.
- **Pestaña `temporadas`:** tabla comparativa de balance por temporada (`totales_temporadas`), edición de rangos de semanas y botón `Restaurar Estándar` protegido con confirmación explícita antes de ejecutar.

---

## 6. Caché, Concurrencia y Restricciones
- **Caché TTL:** `_CORTE_DIARIO_CACHE[(semana, modo, festivos_key)]` (`120.0s`, `_CCA_LOCK`), invalidado por `limpiar_cache_corte_curvas_actas()` / `invalidate_all_sop_caches()`.
- **Restricción crítica:** guardar o restaurar temporadas impacta las bandas estacionales de *Resumen Ejecutivo* y el balance de temporadas; siempre debe disparar `invalidate_all_sop_caches()`.

---

## 7. Pruebas Asociadas
- `tests/test_corte_diario.py::test_corte_diario_integridad_totales_y_cache`: valida `semana_target`, `totales_diario`, las 4 claves de `totales_temporadas` (`plan`, `oferta`, `diff`, `cobertura`), `allow_nan=False` y hit de caché `< 25 ms`.
