# 00 · Arquitectura General, SSOT y Contratos V2 — TerraPlan S&OP

Documento base de arquitectura transversal de **TerraPlan S&OP** (by **INGOR**). Sirve como punto de entrada para cualquier desarrollador o agente antes de consultar la documentación específica de los 11 módulos.

---

## 1. Stack y Capas del Sistema

| Capa | Tecnología | Ubicación | Regla arquitectónica |
|---|---|---|---|
| **Frontend** | Angular 19 Standalone (`OnPush`, Signals, ECharts) | `frontend-angular/src/app/` | Sin lógica de cálculo S&OP; consume contratos REST JSON y formatea conteos físicos con `fmtInt()` (`tabular-nums`). |
| **API REST** | FastAPI + `GZipMiddleware` + `CORSMiddleware` | `api/main.py`, `api/routers/` | **Capa delgada:** 0 SQL directo y 0 lógica de negocio duplicada; solo auth/RBAC, validación de parámetros y delegación a `app/services/*`. |
| **Servicios de Dominio** | Python 3.13 + Pandas + NumPy + OpenPyXL | `app/services/` | Toda la lógica S&OP, fenología GDD, 3 tramos MVA, capacidad finita y ETL de archivos planos. |
| **Persistencia SSOT** | SQLite en modo `WAL` + SQLAlchemy (`NullPool`) | `data/planeacion.db`, `app/core/database.py`, `app/models/` | Única fuente de verdad (**SSOT**). `PRAGMA foreign_keys = ON`, `journal_mode = WAL`, `synchronous = NORMAL`, `busy_timeout = 45000`. |

### Routers registrados en `api/main.py`
1. `auth_router` (`/api/auth/*`)
2. `m01_m03_router` (`/api/m01/*`, `/api/m02/*`, `/api/m03/*`)
3. `capacidad_router` (`/api/capacidad/*`)
4. `enraizamiento_router` (`/api/enraizamiento/*`)
5. `pedido_mva_router` (`/api/pedido-mva/*`)
6. `corte_curvas_actas_router` (`/api/corte-diario/*`, `/api/curvas/*`, `/api/actas/*`)
7. `admin_router` (`/api/brand`, `/api/parametrizacion/*`, `/api/usuarios/*`)

En producción, `api/main.py` también sirve el bundle compilado de Angular (`frontend-angular/dist/frontend-angular/browser`) mediante la ruta fallback `serve_spa`.

---

## 2. Resolución de Rutas y SSOT (`app/core/paths.py` y `database.py`)

- `get_data_dir()`:
  1. Si `SOP_DATA_DIR` está definida (tests o despliegues aislados), usa esa ruta.
  2. Si corre empaquetado (`sys.frozen` / PyInstaller), usa `%LOCALAPPDATA%/PlaneacionSOP/data`.
  3. En desarrollo, usa `<repo>/data`.
- `get_db_path()`: apunta a `get_data_dir() / "planeacion.db"`. Si no existe en `SOP_DATA_DIR` o modo empaquetado, copia la semilla desde `<bundle>/data/planeacion.db`.
- **Patrón transaccional (`unit_of_work()`):** todas las sesiones SQLAlchemy usan `commit()` al salir sin error, `rollback()` inmediato en excepción y `close()` garantizado en `finally`.
- **Tablas idempotentes al arranque (`app/core/database.py`):**
  - `init_phase3_tables()`: `recepcion_diaria_poscosecha`, `snapshots_proyeccion_per4`.
  - `init_phase4_tables()`: `ciclos_piloto`, `ciclos_piloto_cortes`, `ciclos_piloto_perdidas` + migración de columnas (`estado_cierre`, `ultima_actualizacion`, `iteraciones_calibracion`).
  - `init_ingestas_manifest_table()`: tabla `ingestas_manifest` (`id`, `modulo`, `filename`, `sha256`, `uploaded_at`, `filas_procesadas`).

### Control de ingestas y archivos planos
- Ningún router de consulta lee `.xlsx`/`.csv` directamente (`0` lecturas directas en `api/routers/`).
- Los archivos Excel/CSV entran únicamente por canales ETL/staging (`POST`) y exportan desde SQLite (`GET`).
- Para siembra activa (`app/services/ingestar_siembra_service.py`):
  - Archivo staging canónico: `data/siembra_activa.xlsx` (`SIEMBRA_ACTIVA_FILENAME`).
  - `persistir_siembra_actual_upload()` calcula `sha256`; si existe en `ingestas_manifest` para `modulo='siembra_activa'`, omite la re-ingesta duplicada y sincroniza metadata sin alterar `planeacion.db`.
  - Semillas históricas reubicadas fuera de lectura activa en `data/seeds/` (`Estructura.xlsx`, `informacion_camas.csv`, `datos_variedades_inv.csv`).

---

## 3. Seguridad, Sesiones y RBAC (`api/main.py` + `app/core/auth.py`)

- **Autenticación:** token firmado `HMAC-SHA256` (`base64url(payload).base64url(sig)`) con expiración (`ttl_seconds = 43200`, 12 h) y secreto configurable vía `SOP_AUTH_SECRET` / `INGOR_AUTH_SECRET`.
- **Sesión única activa (`session_jti`):** `verify_active_session_jti()` valida que el `jti` del token coincida con el registrado en `usuarios.session_jti` (en memoria `_SESSION_JTI_CACHE` + SQLite), cerrando sesiones previas al iniciar en otro equipo.
- **Rutas públicas:** `OPTIONS`, `/api/health`, `/api/auth/login`, `/api/brand` y `GET /api/parametrizacion/logo`.
- **Deprecación de `?token=`:** `auth_rbac_middleware` prioriza `Authorization: Bearer <token>`; si recibe `?token=` en query string, emite cabeceras `Deprecation: true` y `X-Token-Deprecated`.
- **Reglas RBAC en middleware:**
  - `is_admin` (`super admin`, `superadmin`, `super administrador`, `admin`, `administrador`, `administrator`, `root`): requerido para `/api/usuarios*`, `/api/parametrizacion/usuarios*`, `/api/parametrizacion/backup` y `POST /api/parametrizacion/logo`.
  - `is_super_admin`: requerido para `/api/parametrizacion/sedes`.
  - Contexto de auditoría: `_CURRENT_ACTOR` (`ContextVar`) propaga `username`, `nombre` y `rol` a los servicios.

---

## 4. Normalizadores Canónicos y Contratos V2 (`app/core/normalizers.py`)

### Normalización de datos
- `normalizar_nombre_variedad(nombre)`: elimina símbolos decorativos (`°`, `º`, `*`, `®`, `™`, `†`, `‡`), colapsa espacios y pasa a minúsculas.
- `normalizar_tipo_flor(flor)`: unifica contra `("Daisy", "Cushion", "Novelty", "Cremon")` tolerando plurales (`daisies` → `Daisy`, etc.) y distancia de edición `<= 1` o similitud `>= 0.84`.
- `normalizar_color(color)`: limpia símbolos/espacios y aplica `Title Case` canónico (`Dark bronze` → `Dark Bronze`, `Light bronze` → `Light Bronze`).
- `normalizar_codigo_semana(val, clamp_week=False)`: convierte `S2652`, `2652`, `202652.0` a `YYYYWW` ISO válido (`2000–2100`), validando semana `53` real con `date(year, 12, 28).isocalendar()[1]`.

### Contratos aditivos V2 (compatibles hacia atrás)
Todos los contratos V2 son **aditivos** (no eliminan campos legacy):

1. **Semántica de color e IBCS (`clasificar_cobertura_ibcs_meta` y `resolver_semantic_role_especie`):**
   - Añade `semantic_role` (`deficit`, `tight`, `target`, `surplus`, `species_primary`, `species_secondary`, `species_warn`, `research`, `inactive`) e `ibcs_tier` (`ok`, `warn`, `danger`, `neutral`, `inv`) junto a `color_hex` / `status` legacy.
2. **Metas tipadas (`build_goal_line`):**
   - Estructura: `{ "id", "label", "value", "unit", "kind", "scope" }`.
   - Si `unit` es `"camas"`, `"tallos"` o `"esquejes"`, `value` se serializa como entero `int(round(float(value)))`.
3. **Política INV (`build_inv_policy`):**
   - Estructura: `{ "beds_physical", "beds_commercial", "beds_inv", "included_in_supply_forecast": true, "excluded_from_commercial_cap": true }`.
   - Todos los conteos de camas en `inv_policy` son enteros (`846` físicas / `842` comerciales / `4` INV en el estado base verificado).
4. **Cabecera común de planes (`build_plan_meta` y `build_plan_header`):**
   - `meta`: `{ "schema_version": "2.1", "module", "sede_id", "semana_corte", "horizonte_semanas", "generated_at", "taxonomy_keys": ["flor", "color", "variedad"] }`.
   - `plan_header`: agrupa `meta`, `inv_policy`, `goal_lines` y `vocabulary` (`CANONICAL_V2_VOCABULARY`).
5. **Hoja auxiliar en `.xlsx` (`append_xlsx_meta_sheet`):**
   - Añade la hoja `_meta` al final de los libros `.xlsx` exportados sin alterar columnas ni orden de las hojas principales.
6. **Preferencias de tema y marca (`obtener_preferencias_tema` / `guardar_preferencias_tema`):**
   - `theme_mode`: `"light"` | `"dark"` (fallback `"light"`).
   - `palette`: `"salvia"` | `"oliva"` | `"botanica"` (fallback `"salvia"`).
   - `brand_accent_locked`: `true` (acento `#EA580C` bloqueado). Persistencia atómica (`.tmp` + `os.replace`) en `data/theme_preferences.json`.

---

## 5. Bus de Caché y Arranque (`app/core/cache_manager.py` y `api/main.py`)

- **Warmup al arranque (`_warmup_forecast_cache`):** hilo daemon en `startup` que pre-calcula `generar_forecast_3_tramos(db, 52)` y las bases de Dashboard (`M01`), Calibración (`M02`), Balance (`M03`) y Capacidad.
- **Invalidación reactiva (`invalidate_all_sop_caches()`):** limpia en un solo llamado:
  1. `invalidate_config_cache()` (TenantBrandConfig, SedeConfig, Gobernanza)
  2. Cachés de servicios: `curvas_dinamicas`, `forecast_3_tramos`, `ocupacion`, `fenologia`
  3. Cachés de routers: `dashboard`, `m02_m03`, `capacidad`, `enraizamiento`, `mva`, `corte_curvas_actas`
  4. `invalidate_admin_caches()` (usuarios y RBAC)

---

## 6. Nomenclatura Oficial de los 11 Módulos (`apex-shell.component.ts`)

1. `dashboard-sop` → **Resumen Ejecutivo**
2. `balance-sop` → **Balance Oferta vs Plan de Producción**
3. `precision-calibracion` → **Calibración & Precisión**
4. `capacidad-ocupacion` → **Capacidad & Ocupación**
5. `enraizamiento` → **Enraizamiento**
6. `pedido-mva` → **Abastecimiento MVA**
7. `corte-diario` → **Cosecha & Corte Diario**
8. `curvas` → **Curvas Fenológicas**
9. `actas` → **Plan Maestro & MVA**
10. `parametrizacion` → **Configuración Finca**
11. `usuarios` → **Usuarios & Roles**
