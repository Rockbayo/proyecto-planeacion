# Auditoría Técnica — Fase 1 Arquitectura Multi-Finca (`3fe13d2`)

**Fecha:** 2026-12-26  
**Rama auditada:** `deploy/regional-planning` (commit `3fe13d2`)  
**Alcance:** Aislamiento Multi-BD SQLite por finca, endpoint `/api/sedes`, enrutamiento por cabecera `X-Sede-Id` y selector de finca en topbar Angular.

---

## 1. Hallazgos Críticos Detectados y Corregidos

1. **Bug bloqueante en `GET /api/sedes` (`AttributeError`):**
   - [`admin_router.py`](file:///c:/Users/ingor/TerraPlan/proyecto-planeacion/api/routers/admin_router.py) consultaba `SedeConfig.activo == True`, pero el modelo [`SedeConfig`](file:///c:/Users/ingor/TerraPlan/proyecto-planeacion/app/models/config_models.py#L42) define el campo `activa`.
   - **Corrección:** Actualizado a `SedeConfig.activa == True` y cubierto por test HTTP real en [`test_multifinca_isolation.py`](file:///c:/Users/ingor/TerraPlan/proyecto-planeacion/tests/test_multifinca_isolation.py).

2. **Prevención de Path Traversal y creación arbitraria de BDs vía `X-Sede-Id`:**
   - [`get_sede_db_path`](file:///c:/Users/ingor/TerraPlan/proyecto-planeacion/app/core/paths.py) concatenaba `sede_id` directamente al sistema de archivos y creaba carpetas/archivos SQLite ante cualquier cabecera `X-Sede-Id` arbitraria.
   - **Corrección:** Se agregó `normalize_sede_code()` con validación estricta `^[A-Z0-9_-]{1,20}$` en [`paths.py`](file:///c:/Users/ingor/TerraPlan/proyecto-planeacion/app/core/paths.py) y [`admin_router.py`](file:///c:/Users/ingor/TerraPlan/proyecto-planeacion/api/routers/admin_router.py) (rechaza códigos inválidos con HTTP `400` y reserva `ALL`).

3. **Control RBAC y existencia de finca en middleware (`api/main.py`):**
   - Faltaba validar en el middleware que la finca solicitada en `X-Sede-Id` exista activa en `SedeConfig` de `CH` (`404` si no existe) y que el usuario no-SuperAdmin esté autorizado (`sede_codigo == "ALL"` o coincidente, `403` si no).
   - **Corrección:** Implementada la validación en [`main.py`](file:///c:/Users/ingor/TerraPlan/proyecto-planeacion/api/main.py) junto con `ContextVar` `_ACTIVE_SEDE_ID` en [`database.py`](file:///c:/Users/ingor/TerraPlan/proyecto-planeacion/app/core/database.py).

4. **Particionamiento por sede en `config_provider.py`:**
   - [`config_provider.py`](file:///c:/Users/ingor/TerraPlan/proyecto-planeacion/app/core/config_provider.py) usaba un `_CONFIG_CACHE` singleton global y `SessionLocal()` (fijo en `CH`), por lo que cambiar de finca devolvía la configuración cacheada de `CH`.
   - **Corrección:** `_CONFIG_CACHE` particionado por `get_active_sede_id()` y consultas enlazadas a `get_engine_for_sede(sede_key)`.

---

## 2. Deuda Técnica Identificada para Fase 2 (No bloqueante para Fase 1)

- **Cachés TTL en servicios/routers:** Los diccionarios globales de [`ocupacion_service.py`](file:///c:/Users/ingor/TerraPlan/proyecto-planeacion/app/services/ocupacion_service.py), [`fenologia_service.py`](file:///c:/Users/ingor/TerraPlan/proyecto-planeacion/app/services/fenologia_service.py), [`capacidad_service.py`](file:///c:/Users/ingor/TerraPlan/proyecto-planeacion/app/services/capacidad_service.py) y routers S&OP deben particionarse por `get_active_sede_id()` antes de operar múltiples fincas activas simultáneas en producción.
- **Archivos de ingesta en disco:** `siembra_activa.xlsx` y `siembra_upload_meta.json` aún se escriben en la raíz `get_data_dir()`; en Fase 2 conviene resolverlos bajo `data/fincas/<SEDE>/` (manteniendo `CH` en `data/`).
- **Autenticación en fincas nuevas:** `post_parametrizacion_sede` inicializa usuarios base en la BD de la nueva finca, pero la autenticación y validación de sesión ocurre contra `CH`; conviene documentar que la tabla `usuarios` corporativa vive únicamente en `CH`.

---

## 3. Validación Post-Corrección

- **`tests/test_multifinca_isolation.py`:** `3 passed` (aislamiento SQLite `CH` vs `F2_TEST`, rechazo path traversal `ValueError`/`400`, `GET /api/sedes` `200`, finca inexistente `404`).
- **Suite `pytest` completa:** ejecutada sobre clon aislado `tmp/planeacion_mf.db`.
- **`check_ui_consistency.py` & `ng build --configuration production`:** verificados sin errores.
