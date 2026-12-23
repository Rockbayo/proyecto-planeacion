# 10 · Configuración Finca (`parametrizacion`)

---

## 1. Propósito Operativo en S&OP
Centraliza la configuración maestra de la finca y del sistema: **Identidad y Marca** (White-Label + selector de paleta `salvia`/`oliva`/`botanica` y tema `light`/`dark`), **Cultivos y Fenología** (`EspecieCultivoConfig`), **Infraestructura** por sede (`SedeConfig`), **Mano de Obra y Calendario** (`OperacionGobernanzaConfig` + `JornadaLaboral` + festivos), **Gobernanza S&OP**, **Cargas Masivas de Maestros** (variedades, siembras históricas, pedido consolidado, presupuesto) y **Backup SQLite**.

---

## 2. Mapa de Archivos y Dependencias

| Capa | Archivo / Símbolo | Rol |
|---|---|---|
| **Frontend Component** | `frontend-angular/src/app/features/parametrizacion/parametrizacion.component.ts` | Standalone `OnPush`, 4 KPIs, selector **Apariencia y Paleta de Gráficas**, franja editorial TerraPlan/INGOR (`brand_accent_locked`), normalización `Array.isArray(...)`, redondeo IEEE-754 en inputs numéricos y descarga de backup vía `HttpClient` + `downloadBlob()`. |
| **Router FastAPI** | `api/routers/admin_router.py` → `get_parametrizacion`, `get_public_brand`, `post_parametrizacion_identidad`, `post_parametrizacion_tema`, `get_parametrizacion_logo`, `post_parametrizacion_logo`, `post_parametrizacion_cultivo`, `delete_parametrizacion_cultivo`, `post_parametrizacion_sede`, `post_parametrizacion_infraestructura`, `post_parametrizacion_mano_obra`, `post_parametrizacion_gobernanza`, `get_parametrizacion_backup`, uploads (`variedades`, `siembras-historicas`, `pedido`, `presupuesto`) | Orquestación HTTP, validación numérica estricta (`_parse_num`) e invalidación global de cachés (`invalidate_all_sop_caches()`). |
| **Servicios y Core** | `app/core/config_provider.py` (`get_config`)<br>`app/core/normalizers.py` (`obtener_preferencias_tema`, `guardar_preferencias_tema`, `resolver_semantic_role_especie`, `CANONICAL_V2_VOCABULARY`)<br>`app/services/ocupacion_service.py` (`obtener_config_capacidad`)<br>`app/services/auditoria_service.py` (`registrar_evento_auditoria`)<br>`app/services/variedad_service.py`, `recepcion_diaria_service.py`, `mva_service.py`, `presupuesto_service.py` | Lectura de configuración unificada, persistencia atómica de tema, bitácora de auditoría y parsers ETL. |
| **Tablas SQLite** | `tenant_brand_config`, `sede_config`, `especie_cultivo_config`, `operacion_gobernanza_config`, `jornadas_laborales`, `auditoria_eventos_sop` (+ maestras en uploads) | Persistencia SSOT de configuración y bitácora de cambios. |

---

## 3. Contratos de API (`api/routers/admin_router.py`)

### Lectura y Marca Pública (`GET`)
- `GET /api/brand` *(público)*: devuelve `razon_social`, `nombre_comercial`, `app_title`, `app_subtitle`, `monogram`, `logo_disponible`, `logo_url` (`/api/parametrizacion/logo?v=<mtime>`), `sedes_map` y preferencias de tema (`theme_mode`, `palette`, `brand_accent_locked: true`).
- `GET /api/parametrizacion/logo` *(público)*: `FileResponse` del logotipo corporativo (`_resolve_logo_path`).
- `GET /api/parametrizacion?sede=...`: devuelve `brand` (incluyendo `theme_mode`, `palette`, `brand_accent_locked`), `cultivos` (con `semantic_role` e `ibcs_tier`), `cultivos_resumen`, `sede`, `gobernanza`, `jornadas_laborales`, `festivos`, `tablas_ssot`, `auditoria` y `vocabulary`.
- `GET /api/parametrizacion/backup` *(requiere `is_admin`)*: descarga `planeacion_backup.db` (`application/octet-stream`).

### Mutaciones y Cargas (`POST` / `DELETE`)
- `POST /api/parametrizacion/identidad`: actualiza `TenantBrandConfig` y opcionalmente `theme_preferences.json`.
- `POST /api/parametrizacion/tema`: valida y persiste `theme_mode` (`light`|`dark`) y `palette` (`salvia`|`oliva`|`botanica`) con fallback seguro a `light` / `salvia`.
- `POST /api/parametrizacion/logo` *(requiere `is_admin`)*: valida extensión (`.png`, `.jpg`, `.jpeg`, `.webp`, `.svg`) y tamaño `<= 2 MB`, guarda `data/brand_logo.<ext>` eliminando extensiones previas.
- `POST /api/parametrizacion/cultivo` y `DELETE /api/parametrizacion/cultivo/{cultivo_id}`: bloquea eliminación si tiene variedades asociadas en `Variedad`.
- `POST /api/parametrizacion/sedes` *(requiere `is_super_admin`)*: crea nueva finca en `SedeConfig`.
- `POST /api/parametrizacion/infraestructura`, `mano-obra`, `gobernanza`: actualizan parámetros numéricos validados con `_parse_num()` (rechaza `NaN`/`Inf`).
- `POST /api/parametrizacion/{variedades,siembras-historicas,pedido,presupuesto}/upload`: ingestas maestras con `invalidate_all_sop_caches()`.

---

## 4. Lógica y Reglas de Negocio

1. **Identidad de Marca y Bloqueo de Acento:**
   - `brand_accent_locked` es siempre `True` (`#EA580C` reservado para el isotipo INGOR y acento de precisión).
   - `theme_preferences.json` se escribe atómicamente (`.json.tmp` + `os.replace`) y está ignorado en `.gitignore`.
2. **Semántica V2 de Especies (`resolver_semantic_role_especie`):**
   - Inactiva → `("inactive", "neutral")`
   - Investigación (`inv`) → `("research", "inv")`
   - `Cushion` → `("species_secondary", "ok")`
   - `Novelty` → `("species_warn", "warn")`
   - Resto activas → `("species_primary", "ok")`
3. **Integridad de Seguridad en Backup y Logo:**
   - `POST /api/parametrizacion/logo` exige rol `is_admin` en `auth_rbac_middleware`.
   - `GET /api/parametrizacion/backup` usa descarga autenticada vía `HttpClient` + `Authorization: Bearer` desde Angular (sin exponer JWT en URL).

---

## 5. Lógica Frontend (`parametrizacion.component.ts`)
- Selector interactivo de las 3 paletas agro (*Salvia & Piedra*, *Oliva & Arena*, *Botánica Mineral*) + modo claro/oscuro sincronizado con `/api/parametrizacion/tema`.
- Franja de marca mostrando `logo-primary.svg` (TerraPlan) y `logo-engineering-light.svg` (INGOR) sobre fondo claro fijo.
- Guardas `Array.isArray(...)` en colecciones de `@for` (`jornadas_laborales`, `festivos`, `tablas_ssot`) y badges `critical` en errores de upload.

---

## 6. Caché, Concurrencia y Restricciones
- **Caché TTL:** `_PARAMETRIZACION_CACHE[(sede_key, actor_name)]` (`120.0s`, `_ADMIN_LOCK`), invalidado por `limpiar_cache_admin()` / `invalidate_all_sop_caches()`.
- **Restricción crítica:** toda mutación en `admin_router.py` debe ejecutar `invalidate_all_sop_caches()` y registrar evento en `auditoria_eventos_sop`.

---

## 7. Pruebas Asociadas
- `tests/test_parametrizacion.py::test_parametrizacion_integridad_resumen_y_cache`: valida `cultivos_resumen`, `sede`, `gobernanza`, `get_public_brand`, `allow_nan=False` y hit de caché `< 25 ms`.
- `tests/test_racama_v2_contracts.py`: valida `brand_accent_locked`, `theme_mode`, `palette`, `CANONICAL_V2_VOCABULARY` y fallback seguro a `light` / `salvia`.
