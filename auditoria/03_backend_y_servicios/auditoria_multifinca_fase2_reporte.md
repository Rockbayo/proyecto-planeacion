# Auditoría Técnica — Fase 2 Arquitectura Multi-Finca (`83a31f3`)

**Fecha:** 2026-12-26  
**Rama origen auditada:** `deploy/regional-planning` (`83a31f3`)  
**Integración y validación:** `staging/terraplan`

---

## 1. Evaluación de Fase 2 (`83a31f3`)

- **Aciertos:**
  - Creación de `db_sede_key(db)` en [`database.py`](file:///c:/Users/ingor/TerraPlan/proyecto-planeacion/app/core/database.py) para identificar de forma unívoca cada BD SQLite por su URL.
  - Particionamiento de todas las cachés TTL en routers y servicios (`admin_router`, `corte_curvas_actas_router`, `enraizamiento_router`, `m01_m03_router`, `pedido_mva_router`, `capacidad_service`, `ocupacion_service`, `forecast_service`, `mva_service`, `config_provider`).
  - Pruebas de aislamiento simultáneo de `get_config()` y `get_curvas()` entre `CH` y `F2_TEST`.

---

## 2. Correcciones Aplicadas en Auditoría

1. **`SessionLocal()` dinámico por sede activa (`app/core/database.py`):**
   - Más de 60 llamadas internas en ~15 servicios usan `SessionLocal()` sin parámetro `db`. Antes apuntaba fijo a `CH`.
   - **Corrección:** `SessionLocal()` ahora resuelve dinámicamente `get_engine_for_sede(get_active_sede_id())`, manteniendo `_CH_SESSION_LOCAL` como sesión base de `CH`.
2. **Aislamiento de archivos de ingesta en disco (`siembra_activa.xlsx` y `siembra_upload_meta.json`):**
   - Agregado `get_sede_data_dir()` en [`paths.py`](file:///c:/Users/ingor/TerraPlan/proyecto-planeacion/app/core/paths.py) (`data/` para `CH`, `data/fincas/<SEDE>/` para otras fincas).
   - Actualizados [`deps.py`](file:///c:/Users/ingor/TerraPlan/proyecto-planeacion/api/deps.py), [`capacidad_service.py`](file:///c:/Users/ingor/TerraPlan/proyecto-planeacion/app/services/capacidad_service.py) e [`ingestar_siembra_service.py`](file:///c:/Users/ingor/TerraPlan/proyecto-planeacion/app/services/ingestar_siembra_service.py).
3. **`config_provider.py` unificado:**
   - Mantiene la clave `db_sede_key(db)` para sesiones explícitas, usa `SessionLocal()` dinámico cuando `db is None`, y soporta `invalidate_config_cache(sede_id=...)`.

---

## 3. Validación Post-Corrección

- **Suite `pytest` completa (clon aislado):** **`73 passed`** (`0` fallos).
- **Consistencia UI (`check_ui_consistency.py`) y `ng build --configuration production`:** **OK** (`0` errores, `0` warnings).

---

## 4. Camino Siguiente para Oficina (Fase 3)

1. Hacer `git pull origin deploy/regional-planning` para recibir Fase 2 auditada, `SessionLocal()` dinámico, archivos por sede, catálogo DIVIPOLA Colombia y Modo Lectura en Configuración.
2. Implementar en Fase 3:
   - **Fincas multi-producto y mixtas:** agregar `tipo_ciclo` (`ciclo_corto` | `perenne`) por producto en `EspecieCultivoConfig` y soporte `mixto` en `SedeConfig.tipo_cultivo`.
   - **Fincas con más de una sede:** agregar `finca_nombre` (agrupador padre) en `SedeConfig` conservando una `.db` aislada por sede.
   - **Motor `perenne` + Consolidado gerencial (`ALL`)** en solo lectura.
