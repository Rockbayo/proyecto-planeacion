# 11 · Usuarios & Roles (`usuarios`)

---

## 1. Propósito Operativo en S&OP
Administra el directorio de cuentas de **TerraPlan S&OP**, la asignación de roles y fincas (`sede_codigo`), la matriz de permisos **RBAC** por módulo (`ALL_SOP_MODULES`), el restablecimiento seguro de contraseñas (`bcrypt`) y la consulta/exportación de la **Bitácora de Auditoría SSOT**.

---

## 2. Mapa de Archivos y Dependencias

| Capa | Archivo / Símbolo | Rol |
|---|---|---|
| **Frontend Component** | `frontend-angular/src/app/features/usuarios/usuarios.component.ts` | Standalone `OnPush`, 4 KPIs, 4 sub-tabs (`directorio`, `crear`, `editar`, `roles`), `moduleLabels` con los 11 nombres oficiales, controles RBAC (`auth.isSuperAdmin()`) y exportación `exportAuditoriaCsv()` vía `downloadCsv(..., true)` + `toCsvRow()`. |
| **Router FastAPI** | `api/routers/admin_router.py` → `get_usuarios_rbac`, `post_usuarios_rol`, `delete_usuarios_rol`, `post_parametrizacion_usuario`, `patch_parametrizacion_usuario` | Endpoints RBAC protegidos por middleware (`is_admin`) y reglas jerárquicas `Super Admin` vs. `Admin` de sede. |
| **Seguridad y Auditoría** | `app/core/auth.py` (`ALL_SOP_MODULES`, `hash_password`, `validate_username`, `validate_password_strength`, `guardar_rol_rbac`, `eliminar_rol_rbac`, `set_active_session_jti`, `verify_active_session_jti`)<br>`app/services/auditoria_service.py` (`obtener_historial_auditoria`, `registrar_evento_auditoria`)<br>`app/core/cache_manager.py` (`invalidate_admin_caches`) | Hashing bcrypt (`rounds=12`), validación de sintaxis, gestión de roles RBAC, bitácora SSOT e invalidación selectiva de caché admin. |
| **Tablas SQLite** | `usuarios`, `roles_permisos` (`RolPermiso`), `sede_config`, `auditoria_eventos_sop` | Cuentas, roles/permisos JSON, fincas y bitácora de eventos. |

---

## 3. Contratos de API (`api/routers/admin_router.py`)

### `GET /api/usuarios` *(requiere `is_admin`)*
- **Respuesta JSON:**
  - `kpis`: `{ total_cuentas, cuentas_activas, pct_activas, admins_count, roles_count }`
  - `usuarios`: cuentas visibles según jerarquía del actor (`id`, `username`, `nombre`, `email`, `rol`, `sede_codigo`, `activo`)
  - `roles`: lista completa de `RolPermiso` (`id`, `nombre`, `descripcion`, `modulos`, `es_sistema`)
  - `roles_asignables`: si el actor no es `Super Admin`, excluye roles que contengan `"super"`
  - `sedes`: lista de fincas (`codigo`, `nombre`)
  - `modulos_disponibles`: `ALL_SOP_MODULES`
  - `auditoria`: últimos `120` eventos de `auditoria_eventos_sop`.

### Mutaciones (`POST` / `PATCH` / `DELETE`, requieren `is_admin`)
- `POST /api/usuarios/rol`: `{ nombre, descripcion, modulos, es_nuevo }` → `guardar_rol_rbac` + auditoría + `invalidate_admin_caches()`.
- `DELETE /api/usuarios/rol/{nombre}`: `eliminar_rol_rbac` + auditoría + `invalidate_admin_caches()`.
- `POST /api/parametrizacion/usuarios`: crea usuario con `validate_username` (`3..30` chars `[a-zA-Z0-9_.-]+`), `validate_password_strength` (`>= 6` chars) y `hash_password` (bcrypt).
- `PATCH /api/parametrizacion/usuarios/{user_id}`: actualiza `rol`, `sede_codigo`, `activo`, `nombre_completo` o `password`.

---

## 4. Lógica y Reglas RBAC (Jerarquía y Mínimo Privilegio)

1. **Aislamiento por Rol y Sede (`get_usuarios_rbac` y mutaciones):**
   - Si el actor **no** es `Super Admin`:
     - No puede ver, crear ni modificar cuentas con rol `Super Admin` (HTTP `403`).
     - No puede asignar el rol `Super Admin` ni reasignar `sede_codigo` en `PATCH` (HTTP `403`).
     - Solo ve usuarios de su propia `sede_codigo` o `"ALL"`.
   - Si un usuario tiene rol `Super Admin`, su `sede_codigo` se fuerza a `"ALL"`.
2. **Sesión Única Activa:**
   - Cada login registra `usuarios.session_jti` y actualiza `_SESSION_JTI_CACHE`; `verify_active_session_jti()` invalida sesiones previas en otros equipos con HTTP `401`.

---

## 5. Lógica Frontend (`usuarios.component.ts`)
- 4 sub-tabs (`directorio`, `crear`, `editar`, `roles`).
- `visibleModCount`, `toggleNewMod`, `toggleEditMod`, `crearRol`, `guardarPermisosRol`, `eliminarRol` y `auth.isSuperAdmin()` controlan la matriz de módulos sin permitir escalación de privilegios.
- `exportAuditoriaCsv()` exporta la bitácora con BOM UTF-8 (`downloadCsv(..., true)` + `toCsvRow()`).

---

## 6. Caché, Concurrencia y Restricciones
- **Caché TTL:** `_USUARIOS_CACHE[actor_name]` (`_USUARIOS_TTL_SEC = 30.0s`, `_ADMIN_LOCK`), invalidado por `invalidate_admin_caches()` sin afectar cachés analíticos de S&OP.
- **Restricción crítica:** nunca exponer `password_hash` ni `session_jti` en las respuestas JSON y conservar todas las guardas `403` entre `Admin` de sede y `Super Admin`.

---

## 7. Pruebas Asociadas
- `tests/test_usuarios_rbac.py::test_usuarios_rbac_kpis_y_cache`: valida `total_cuentas == len(usuarios)`, `roles_asignables`, `allow_nan=False` y hit de caché `< 25 ms`.
