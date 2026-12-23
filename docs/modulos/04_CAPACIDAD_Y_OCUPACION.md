# 04 · Capacidad & Ocupación (`capacidad-ocupacion`)

---

## 1. Propósito Operativo en S&OP
Administra la capacidad física instalada de invernadero, la ocupación semanal a 52 semanas, el censo por bloque (separando universo **Comercial** del bloque de investigación **INV**), el catálogo maestro de camas (bajas por nave o cama individual), la gestión manual de las 8 camas del **Bloque 07**, la generación de **Cédulas de Campo** en PDF/HTML y la ingesta de `siembra_activa.xlsx`.

---

## 2. Mapa de Archivos y Dependencias

| Capa | Archivo / Símbolo | Rol |
|---|---|---|
| **Frontend Component** | `frontend-angular/src/app/features/capacidad-ocupacion/capacidad-ocupacion.component.ts` | Standalone `OnPush`, 4 KPIs, 3 sub-tabs (`resumen`, `catalogo`, `siembra`), modal **Bloque 07**, modal visor de cédula (cierre con `Escape`) y exportación CSV RFC-4180. |
| **Router FastAPI** | `api/routers/capacidad_router.py` | Capa HTTP delgada: `get_capacidad_ocupacion`, `post_capacidad_cama_estado`, `post_capacidad_nave_baja`, `get_capacidad_cedulas`, `post_capacidad_cedulas_pdf`, `post_capacidad_siembra_upload`, `get_capacidad_bloque07`, `post_capacidad_bloque07_registrar`, `post_capacidad_bloque07_finalizar`. |
| **Servicios Python** | `app/services/capacidad_service.py` (`obtener_capacidad_base`, `obtener_catalogo_capacidad`, `_aplicar_capacidad_operativa`, `_obtener_meta_siembra`, `filtrar_cedulas`, `obtener_cedulas_vista`, `validar_y_persistir_siembra_upload`, `obtener_estado_bloque07`, `registrar_siembra_bloque07`, `finalizar_siembra_bloque07`)<br>`app/services/ocupacion_service.py` (`actualizar_cama_maestro`, `marcar_nave_baja_maestro`, `AREA_ESTANDAR_POR_BLOQUE`)<br>`app/services/ingestar_siembra_service.py` (`persistir_siembra_actual_upload`)<br>`app/services/cedula_service.py` (`generar_pdf_cedulas_rollo`, `generar_cedula_html_card`) | Censo, proyección 52w, maestro de camas, cédulas PDF/HTML, ingesta de siembra con `ingestas_manifest` y Bloque 07. |
| **Tablas SQLite** | Lectura: `maestro_camas_fisicas`, `ubicaciones`, `siembras`, `variedades`, `config_sede`, `ingestas_manifest`<br>Escritura: `maestro_camas_fisicas`, `ubicaciones`, `siembras`, `ingestas_manifest` | Catálogo físico, siembras activas/Bloque 07 y auditoría de ingesta. |

---

## 3. Contratos de API

### Consultas (`GET`)
- `GET /api/capacidad/ocupacion?bloque=...`:
  - `semana_actual` (`SYYYYWW`), `ocupacion_fisica` (`camas_fisicas_ocupadas`, `camas_comerciales_ocupadas`, `camas_inv_ocupadas`, `capacidad_camas`, `capacidad_nominal_camas`, `ocupacion_pct`, `status_ocupacion`)
  - `resumen_maestro`, `area_resumen` (`area_total_m2`, `area_ocupada_m2`, `area_libre_m2`, `area_uso_pct`, `camas_libres_hoy`)
  - `rotacion`: `{ ciclos_anuales, meta_tallos_m2, duracion_media_sem }`
  - `censo_totales` (`ocupadas`, `libres`, `capacidad`, `ocupacion_pct`, `naves`, `lotes`, `compartidas`, `area_m2` — solo comercial)
  - `censo_bloques`, `ocupacion_52w`, `catalogo_camas`, `total_catalogo`
  - **V2 aditivo:** `goal_lines` (5) e `inv_policy` (`beds_physical`, `beds_commercial`, `beds_inv`, `included_in_supply_forecast: true`, `excluded_from_commercial_cap: true`).
- `GET /api/capacidad/cedulas`: filtros `bloque`, `variedad`, `q`, `fecha_desde`, `fecha_hasta`, `reciente_default`; devuelve `totales`, `ultima_carga_fecha`, `ultima_carga_archivo` (desde `ingestas_manifest` con fallback a `siembra_upload_meta.json`) y `cedulas` con `html_card`.
- `GET /api/capacidad/bloque07`: estado actual de las `8` camas del Bloque 07.

### Mutaciones y Exportaciones (`POST`)
- `POST /api/capacidad/cama/estado`: `{ cama_id, activa, semana_baja }` → actualiza cama en maestro + `invalidate_all_sop_caches()`.
- `POST /api/capacidad/nave/baja`: `{ bloque, nave, semana_baja="S202648" }` → marca nave de baja + `invalidate_all_sop_caches()`.
- `POST /api/capacidad/cedulas/pdf`: genera PDF en rollo (`Cedulas_Camas.pdf`) sobre cédulas filtradas.
- `POST /api/capacidad/siembra/upload`: valida hoja `"Export"` con `openpyxl`, persiste `data/siembra_activa.xlsx` atómicamente, controla duplicado SHA-256 vía `ingestas_manifest` e invalida cachés.
- `POST /api/capacidad/bloque07/registrar` y `POST /api/capacidad/bloque07/finalizar`: alta y cierre de siembras manuales en Bloque 07 con `_current_actor()` + `invalidate_all_sop_caches()`.

---

## 4. Lógica Matemática y Reglas de Negocio

1. **Política `INV` vs. Universo Comercial:**
   - `camas_fisicas_ocupadas = camas_comerciales_ocupadas + camas_inv_ocupadas` (`846 = 842 + 4` en el estado base).
   - `censo_totales`, `camas_libres_hoy` y `ocupacion_pct` comercial se calculan usando `camas_comerciales_ocupadas` contra `capacidad_camas` operativa (excluyendo `INV` del techo comercial, pero manteniendo `INV` visible en `inv_policy`, `ocupacion_fisica` y `goal_lines['camas_inv']`).
2. **Rotación y Duración Media (`capacidad_service.py`):**
   - `duracion_media_sem = round(52.14 / max(0.1, ciclos_anuales), 1)` (estimación teórica derivada de `ConfigSede.ciclos_anuales_promedio`, editable en *Configuración Finca*).
3. **Enteros en Conteos Físicos:**
   - `censo_totales.ocupadas`, `censo_totales.libres`, `goal_lines` de unidad `"camas"` y `inv_policy.beds_*` se serializan como enteros (`int(round(...))`).
   - En Angular, todas las columnas de camas usan `fmtInt()`, conservando `fmtDec1()` / `fmtPct()` únicamente para métricas técnicas (`Area_Productiva_m2`, `%`).
4. **`goal_lines` generadas (5):**
   - `cap_actual` (`camas`, `cap`), `cap_post_corte` (`camas`, `cap`), `occ_optima_min` (`%`, `min`), `occ_optima_max` (`%`, `cap`), `camas_inv` (`camas`, `inv`).

---

## 5. Lógica Frontend (`capacidad-ocupacion.component.ts`)
- **Sub-tab `resumen`:** gráfica de ocupación 52w con líneas `goal_lines` (`cap_actual`, `cap_post_corte`) + etiqueta de freno por bajas (`totalFrenado` entero) + tabla de censo por bloque con fila `Total Comercial` y tira `inv_policy`.
- **Sub-tab `catalogo`:** filtro por bloque, alternado individual de cama (`toggleCama`) y baja de nave (`darBajaNave`) con guardas contra doble clic y manejo de error.
- **Sub-tab `siembra`:** buscador/filtros de cédulas, visor modal HTML (`Escape` para cerrar), descarga PDF de cédulas filtradas y upload de `siembra_activa.xlsx`.

---

## 6. Caché, Concurrencia y Restricciones
- **Cachés TTL en `capacidad_service.py`:** `_CAPACIDAD_CACHE["base"]` y `_CEDULAS_CACHE["all"]` protegidas por `_CAPACIDAD_LOCK`, invalidadas por `limpiar_cache_capacidad()` desde `invalidate_all_sop_caches()`.
- **Restricción crítica:** nunca contar `INV` dentro de `camas_libres_hoy` comercial ni eliminar `camas_fisicas_ocupadas` por compatibilidad.

---

## 7. Pruebas Asociadas
- `tests/test_capacidad_ocupacion.py`: valida semáforo, `censo_totales`, `duracion_media_sem`, caché `< 100 ms` / `< 250 ms`, cédulas y `b07["total_camas"] == 8`.
- `tests/test_mapa_camas_ocupacion_fisica.py`: valida jerarquía maestro de camas, transición y censo físico.
- `tests/test_racama_v2_contracts.py`: valida `goal_lines` e `inv_policy` en `/api/capacidad/ocupacion`.
