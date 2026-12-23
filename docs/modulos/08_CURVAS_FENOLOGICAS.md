# 08 · Curvas Fenológicas (`curvas`)

---

## 1. Propósito Operativo en S&OP
Analiza el comportamiento fenológico real e histórico de las variedades en campo: curvas de cosecha calibradas (`c1..c15`, en 15 días de corte), análisis por tipo de flor y ventana de semanas, programación semanal de **labores en cultivo** (desbotone y arranques), auditoría de **Calidad & Pérdidas (Pareto)** en camas piloto y ajuste del parámetro `corte_luz`.

---

## 2. Mapa de Archivos y Dependencias

| Capa | Archivo / Símbolo | Rol |
|---|---|---|
| **Frontend Component** | `frontend-angular/src/app/features/curvas/curvas.component.ts` | Standalone `OnPush`, 4 KPIs dinámicos por sub-tab (`analisis`, `catalogo`, `labores`, `perdidas`), gráficas ECharts (`analisisChart`, `perdidasChart`), filtro global de flor/color normalizado y exportación CSV RFC-4180 (`downloadCsv(..., true)`). |
| **Router FastAPI** | `api/routers/corte_curvas_actas_router.py` → `get_curvas`, `post_curvas_corte_luz` | Catálogo analizado, análisis por periodo, labores semanales, Pareto de pérdidas y actualización de `corte_luz`. |
| **Servicios Python** | `app/services/forecast_service.py` (`calcular_curvas_dinamicas`)<br>`app/services/curvas_service.py` (`obtener_historico_curvas_df`)<br>`app/services/variedades_inv_service.py` (`obtener_sabanas_labores_semanales`, `actualizar_parametro_corte_luz`) | Curvas calibradas dinámicas, histórico de cortes/pérdidas y sábanas de desbotone/erradicación. |
| **Tablas SQLite** | `variedades`, `historico_curvas`, `ciclos_piloto`, `ciclos_piloto_cortes`, `ciclos_piloto_perdidas`, `siembras`, `ubicaciones` | Lectura de curvas/lotes/labores y actualización de `Variedad.corte_luz`. |

---

## 3. Contratos de API

### `GET /api/curvas`
- **Query params:** `flor` (`Optional[str]`), `q` (`Optional[str]`), `sem_desde` (`Optional[str]`), `sem_hasta` (`Optional[str]`).
- **Respuesta JSON:**
  - `total_variedades`, `total_catalogo`, `total_filtradas`, `por_flor`
  - `catalogo`: lista por variedad (`id`, `nombre`, `flor`, `color`, `dia_inicio`, `dia_pico`, `dias_desb`, `corte_luz`, `dias_ciclo`, `aprov_pp_pct`, `ciclos_analizados`, `alpha_usado`, `activo`, `curva[15]`)
  - `analisis`:
    - `sem_desde`, `sem_hasta`, `semanas_disponibles` (por defecto últimas `4` semanas registradas)
    - `kpis`: `{ ciclos, plantas, tallos, aprov_pct, dia_inicio, dia_pico }`
    - `resumen_flor`, `resumen_variedad`, `dias_eje`, `curvas_flor`
  - `labores`: `{ semana, desbotone: [...], arranques: [...] }`
  - `perdidas`: `{ total_perdidas, pct_sobre_plantas, causas: [{ causa, tallos, pct_perdida, pct_plantas, acum_pct }], lotes }`.

### `POST /api/curvas/corte-luz`
- **Body:** `{ cambios: [{ nombre, corte_luz }] }` o `{ nombre, corte_luz }`.
- **Efecto:** actualiza `corte_luz` mediante `actualizar_parametro_corte_luz` (o fallback sobre `Variedad.corte_luz`) y ejecuta `invalidate_all_sop_caches()` si `updated > 0`.

---

## 4. Lógica Matemática y Reglas de Negocio

1. **Curvas Dinámicas vs. Estáticas:**
   - Prioriza `calcular_curvas_dinamicas(db=db)` (`c1..c15` multiplicados por `100.0`); si `sum(curva) == 0`, usa los coeficientes estáticos `Variedad.c1..c15`.
2. **Ventana Fenológica en `analisis`:**
   - Calcula `_d_ini = (FechaInicioProduccion - FechaSiembra).days` filtrando al rango válido `[40, 120]` días.
   - `dia_pico` por lote = `_d_ini + argmax(Corte 1..15)`.
   - `aprov_pct = (tallos / plantas) * 100.0`.
3. **Pareto de Pérdidas (`perdidas.causas`):**
   - Evalúa `13` causales (`Torcidos`, `Tres Puntos`, `Ramificado`, `Delgados`, `D. Mecanico`, `Vegetativo`, `Corto`, `Acaros`, `Trips`, `Pseudomonas`, `Flor Centro Amarillo`, `Mezcla`, `Flor Abierta`), ordenadas descendentemente por `tallos` con `acum_pct` acotado a `100.0%`.
4. **Labores en Cultivo (`obtener_sabanas_labores_semanales`):**
   - Calcula las camas en ventana de **Desbotone** y **Arranque/Erradicación** para la semana ISO en curso.

---

## 5. Lógica Frontend (`curvas.component.ts`)
- 4 sub-tabs (`analisis`, `catalogo`, `labores`, `perdidas`) con KPIs específicos para cada vista.
- Edición inline de `corte_luz` con feedback de error semántico (`status="critical"`).
- Deduplicación de colores con `normalizeColorLabel()` y exportaciones `exportCatalogoCsv()` / `exportLaboresCsv()` delegadas en `downloadCsv(..., true)` con `toCsvRow()`.

---

## 6. Caché, Concurrencia y Restricciones
- **Caché TTL:** `_CURVAS_CACHE[(flor, q, sem_desde, sem_hasta)]` (`120.0s`, `_CCA_LOCK`), invalidado por `limpiar_cache_corte_curvas_actas()` / `invalidate_all_sop_caches()`.
- **Restricción crítica:** nunca borrar el rango de validez `[40, 120]` días en `_d_ini` ni alterar las 13 causales de pérdidas sin alinear `piloto_service.py`.

---

## 7. Pruebas Asociadas
- `tests/test_curvas.py::test_curvas_integridad_pareto_y_cache`: valida `total_catalogo >= total_variedades`, presencia de `analisis`, `labores`, `perdidas` (con `acum_pct`), `allow_nan=False` y hit de caché `< 25 ms`.
- `tests/test_fenologia_gdd_rolling.py`: valida motor fenológico GDD y rolling.
