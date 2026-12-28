# Informe de Entrega — Temporadas por Flor Padre y Cero Fallbacks de CH

- **Rama:** `feat/terraplan-premium`
- **Commit de implementación:** `870b245`
- **Alcance:** Gestión de **Temporadas Comerciales por Flor Padre (`especie_padre`)** en Administración/Parametrización + resolución dinámica en Dashboard S&OP/Balance, y **eliminación de fallbacks quemados de Chía (`CH`)** cuando una sede o especie aún no ha sido parametrizada.

---

## 1. Resumen de Cambios Implementados

1. **Temporadas por Flor Padre (`especie_padre`) en BD, ConfigProvider y Administración:**
   - `app/models/config_models.py`: Nuevo modelo `TemporadaFlorConfig` (`temporadas_flor_config`) con `sede_codigo`, `especie_padre` (ej. `Pompón`, `Rosa`, `Clavel`, `*`), `temporada`, `semana_inicio`, `semana_fin`, `domingo_activo`, `color_hex`, `activa`.
   - `api/routers/admin_router.py`: Endpoints `GET/POST /api/parametrizacion/temporadas` y `DELETE /api/parametrizacion/temporadas/{temp_id}` para CRUD por sede y `especie_padre`, e inclusión de `temporadas_flor` y `pendientes_parametrizacion` en `GET /api/parametrizacion`.
   - `frontend-angular/src/app/features/parametrizacion/parametrizacion.component.ts` y `sop-api.service.ts`: Sección CRUD de **Temporadas Comerciales por Flor Padre** en la pestaña Gobernanza / Parametrización y visualización de parámetros pendientes.
2. **Resolución en Dashboard S&OP y Helpers:**
   - `api/routers/m01_m03_router.py`: `GET /api/m01/dashboard` acepta `especie_padre` (o resuelve por especie activa), clasifica semanas con `clasificar_temporada_semana(..., especie_padre=...)`, deja `holiday=""` cuando no hay temporadas configuradas y expone `especie_padre`, `especies_disponibles` y `temporadas_pendientes` en `filtros`.
   - `frontend-angular/src/app/features/dashboard-sop/dashboard-sop.component.ts`: Selector de **Flor Padre** conectado a `getM01Dashboard`.
3. **Eliminación de Fallbacks Quemados de `CH`:**
   - `app/services/enraizamiento/helpers.py` (`cargar_temporadas_config`, `clasificar_temporada_semana`) y `app/services/corte_service.py` (`cargar_config_temporadas`): Sin temporadas configuradas en BD devuelven `[]` / `""` (eliminado el fallback quemado `Fall`, `Navidad`, `San valentin`, `Madres`, `Summer`).
   - `app/models/config_models.py`, `app/core/config_provider.py`, `api/routers/admin_router.py`, `app/services/plantillas_service.py`: Campos de metas, rangos de ocupación y coordenadas en `SedeConfig` ahora son `nullable` (`None` / pendiente en sedes nuevas `codigo != "CH"`), `post_parametrizacion_sede` no copia coordenadas/metas de `CH`, `get_capacidad_bloques` limita el fallback de 6 bloques únicamente a `CH`, y `obtener_salud_onboarding` reporta estado pendiente si faltan temporadas o metas.

---

## 2. Archivos Modificados / Creados

- `app/models/config_models.py` *(modificado)*
- `app/core/config_provider.py` *(modificado)*
- `app/services/enraizamiento/helpers.py` *(modificado)*
- `app/services/corte_service.py` *(modificado)*
- `app/services/plantillas_service.py` *(modificado)*
- `api/routers/admin_router.py` *(modificado)*
- `api/routers/m01_m03_router.py` *(modificado)*
- `frontend-angular/src/app/core/services/sop-api.service.ts` *(modificado)*
- `frontend-angular/src/app/features/dashboard-sop/dashboard-sop.component.ts` *(modificado)*
- `frontend-angular/src/app/features/parametrizacion/parametrizacion.component.ts` *(modificado)*
- `tests/test_temporadas_flor_y_cerofallbacks.py` *(creado)*

---

## 3. Resultados de Verificación

| Verificación | Comando | Resultado |
|---|---|---|
| Build Producción Angular | `npx ng build --configuration production` | **OK** (exit code `0`, **0 errores, 0 warnings**) |
| Consistencia UI | `..\proyecto-planeacion\.venv\Scripts\python.exe scripts/check_ui_consistency.py` | **OK** (`0 duplicados base ni estilos inline prohibidos`) |
| Pruebas Backend (aisladas en `tmp_path`) | `..\proyecto-planeacion\.venv\Scripts\python.exe -m pytest tests/test_temporadas_flor_y_cerofallbacks.py tests/test_mipe_pro.py tests/test_plano_poscosecha.py -q` | **7 passed** in `7.11s` |

---

## 4. Qué debe inspeccionar / validar el Auditor

1. **Temporadas por Flor Padre:** Crear ventanas distintas de *San Valentín* para `Pompón` vs `Rosa` en `/api/parametrizacion/temporadas` y verificar en `/api/m01/dashboard?especie_padre=...` que cada especie refleja su propia banda comercial.
2. **Cero Fallbacks de CH:** Verificar que una sede nueva (`codigo != "CH"`) sin temporadas ni metas configuradas retorna `[]` en temporadas, `holiday=""` en serie semanal y `null` en metas/rangos/coordenadas sin heredar valores de `CH`.
3. **Portabilidad a RP:** Los cambios de UI usan exclusivamente variables CSS semánticas existentes y `check_ui_consistency.py` pasa en `0`.
