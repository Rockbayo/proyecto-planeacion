# 06 · Abastecimiento MVA (`pedido-mva`)

---

## 1. Propósito Operativo en S&OP
Gestiona la cadena de abastecimiento de esquejes (**MVA**) en horizonte de pedidos firmes (+24 semanas): consolida el **Pedido Mensual** por variedad y color ajustado a capacidad finita de suelo, calcula **Pedidos Extemporáneos** (cuando la proyección cae bajo el piso de plan), gestiona **Cancelaciones** por preaviso y presenta la **Conciliación Neta** junto con la matriz estándar de carga ERP (`.xlsx`).

---

## 2. Mapa de Archivos y Dependencias

| Capa | Archivo / Símbolo | Rol |
|---|---|---|
| **Frontend Component** | `frontend-angular/src/app/features/pedido-mva/pedido-mva.component.ts` | Standalone `OnPush`, selector `corte_base`, 4 sub-tabs (`mensual`, `extemporaneo`, `cancelacion`, `conciliacion`), gráfica waterfall de Conciliación Neta, tira `inv_policy`, preview ERP y descarga `.xlsx`. |
| **Router FastAPI** | `api/routers/pedido_mva_router.py` | 6 endpoints (`/api/pedido-mva*`), caché `_MVA_RESUMEN_CACHE` e invalidación reactiva tras cálculos extemporáneos/cancelaciones. |
| **Servicio Orquestador** | `api/pedido_mva_service.py` (`_load_plan_context`, `_get_estandar_cama`, `get_pedido_mva_resumen`, `calcular_pedido_mensual`, `calcular_pedido_extemporaneo`, `calcular_cancelaciones`, `build_conciliacion`, `exportar_pedido_excel`) | Contexto de corte/ventana congelada, lectura SSOT de `cap_cama`, cálculos de pedido/extemporáneo/cancelaciones y export `.xlsx` con `_meta`. |
| **Motor de Dominio** | `app/services/mva_service.py` (`generar_forecast_3_tramos`, `proyectar_cosecha_desde_mva`)<br>`app/services/capacidad_finita_service.py` (`aplicar_capacidad_finita_pedido_mva`, `calcular_ocupacion_suelo_y_bancos`)<br>`app/services/pedido_domain.py` (`exportar_matriz_estandar_erp`) | Proyección 3 tramos, techo comercial de capacidad finita y matriz ERP estándar. |
| **Tablas SQLite** | `pedidos_consolidados`, `plan_aprobado_detallado`, `distribucion_mva`, `fast_track_mva`, `pedidos_extemporaneos_sop`, `variedades`, `ubicaciones`, `siembras`, `config_sede` | Lectura y persistencia transaccional de pedidos consolidados, extemporáneos y cancelaciones. |

---

## 3. Contratos de API (`api/routers/pedido_mva_router.py`)

### Consultas y Exportación (`GET`)
- `GET /api/pedido-mva?corte_base=...`:
  - `kpis`: `ventana_congelada`, `sem_siguiente`, `sem_firme_ant`, `ritmo_esq_sem` (`int`), `ritmo_anual_m`, `ritmo_camas_sem` (`int`), `camas_instaladas` (`int`), `ciclos_anuales`, `estandar_cama` (SSOT desde `get_config(db).get_constantes_enraizamiento()["cap_cama"]`, fallback `5200`).
  - `cortes_disponibles`, `flores_disponibles`, `mensual`, `conciliacion`
  - **V2 aditivo:** `inv_policy`, `goal_lines` (3), `meta`, `vocabulary`, `plan_header`.
- `GET /api/pedido-mva/erp-preview?tipo=extemporaneo|cancelacion&corte_base=...`: devuelve `{ columns, rows }` de la matriz ERP sin descargar archivo.
- `GET /api/pedido-mva/export?tipo=mensual|extemporaneo|cancelacion|conciliacion`:
  - `mensual`: `.xlsx` con hojas `["Pedido_Mensual", "Auditoria_5200", "_meta"]`.
  - `conciliacion`: `.xlsx` con hojas `["Conciliacion_Neta", "_meta"]`.
  - `extemporaneo` / `cancelacion`: matriz estándar ERP (`exportar_matriz_estandar_erp`).

### Cálculos y Mutaciones (`POST`)
- `POST /api/pedido-mva/mensual`: `{ corte_base, sem_inicio_firme }` → calcula pedido mensual ajustado.
- `POST /api/pedido-mva/extemporaneo`: `{ corte_base, filtro_flor }` → calcula/persiste extemporáneos, actualiza `conciliacion` y llama `invalidate_all_sop_caches()`.
- `POST /api/pedido-mva/cancelacion`: `{ corte_base, filtro_flor, preaviso_semanas=4 }` → calcula/persiste cancelaciones, actualiza `conciliacion` y llama `invalidate_all_sop_caches()`.

---

## 4. Lógica Matemática y Reglas de Negocio

1. **SSOT de Estándar por Cama (`_get_estandar_cama`):**
   - Lee `cap_cama` desde `get_config(db).get_constantes_enraizamiento()` (fallback seguro `5200`), eliminando literales hardcodeados.
2. **Techo Comercial de Capacidad Finita en Tramo 3 (`capacidad_finita_service.py`):**
   - Al evaluar `aplicar_capacidad_finita_pedido_mva`, **excluye `bloque == 'INV'`** de `camas_occ_base` para que las camas de investigación no consuman techo comercial de siembra.
3. **Cruce de Variedades y Guardas `NaN` (`mva_service.py`):**
   - En `proyectar_cosecha_desde_mva`, usa coerción segura `pd.to_numeric(..., errors="coerce")` y omite filas con `NaN` o `<= 0`.
   - En `_aplicar_nivelacion_y_descarte_tramo3`, cruza `plan_var_map` con `normalizar_nombre_variedad()` y normaliza `sem_next` a entero `YYYYWW`.
4. **Normalización de Color y Semanas ISO:**
   - `normalizar_color()` unifica variantes de color en pedidos/MVA (`Dark Bronze`, `Light Bronze`) y `iso_add_weeks` usa validación ISO real de semana 53 (`max_semanas_iso_anio`).
5. **Conteos Enteros y `goal_lines`:**
   - `ritmo_esq_sem`, `ritmo_camas_sem`, `camas_instaladas`, `Camas_Libres_Suelo`, `Camas_Ocupadas_Suelo` y `estandar_cama` se serializan como enteros.
   - `goal_lines` (3): `estandar_cama_mva` (`esquejes`, `cap`), `cancelacion_umbral` (`105.0%`, `cap`), `piso_plan_95` (`95.0%`, `min`).

---

## 5. Lógica Frontend (`pedido-mva.component.ts`)
- Estados de carga independientes por pestaña y manejo explícito de errores en `abrirErpPreview` y `descargarExcel` sin ocultar datos previos (`.retry-banner`).
- Deduplica categorías de color con `normalizeColorLabel()`.
- Muestra `meta.semana_corte` desde `plan_header`, `inv_policy` (`tabular-nums`) y waterfall de `Conciliación Neta`.

---

## 6. Caché, Concurrencia y Restricciones
- **Caché TTL:** `_MVA_RESUMEN_CACHE[corte_base]` (`120.0s`, `_MVA_CACHE_LOCK`), invalidado por `limpiar_cache_mva()` / `invalidate_all_sop_caches()`.
- **Restricción crítica:** nunca sumar `INV` al techo comercial de Tramo 3 ni alterar el formato de columnas de las matrices ERP (`exportar_matriz_estandar_erp`).

---

## 7. Pruebas Asociadas
- `tests/test_abastecimiento_mva.py`: valida resumen, caché `< 25 ms`, `mensual`, `extemporaneo` y `cancelacion` (`allow_nan=False`).
- `tests/test_capacidad_finita_mva.py`: valida capacidad finita, protección de semanas y exclusión `INV` en Tramo 3.
- `tests/test_plan_header_contracts.py`: valida coherencia `estandar_cama == cap_cama`, `goal_lines['estandar_cama_mva']` y hoja `_meta` en `/api/pedido-mva/export?tipo=mensual`.
