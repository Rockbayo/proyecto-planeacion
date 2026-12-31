# SEC-AUTH-01 — Variables de entorno de autenticación y arranque

Blindaje de autenticación y aislamiento por sede (SEC-AUTH-01). Resume las variables de
entorno que gobiernan el arranque de usuarios y qué ocurre si faltan.

## Variables

| Variable | Obligatoria | Default | Efecto |
|---|---|---|---|
| `SOP_BOOTSTRAP_ADMIN_PASSWORD` | Solo para el primer arranque con BD de usuarios (CH) **vacía** | — (sin default) | Contraseña del administrador inicial que se crea **una única vez** cuando la tabla `usuarios` de CH está vacía. Debe cumplir los requisitos de fortaleza (se valida). |
| `SOP_BOOTSTRAP_ADMIN_USERNAME` | No | `admin` | Nombre de usuario del administrador inicial. |
| `SOP_DATA_DIR` | No | `<repo>/data` (dev) · `%LOCALAPPDATA%/PlaneacionSOP/data` (ejecutable) | Directorio escribible para las BD SQLite por finca, uploads y salidas. Útil para pruebas aisladas y despliegues. |

## Qué pasa si faltan

- **`SOP_BOOTSTRAP_ADMIN_PASSWORD` ausente y BD de usuarios (CH) vacía:** NO se crea ningún
  usuario y se registra un error en el log. El sistema queda sin administrador hasta que se
  defina la variable y se reinicie, o se siembre un usuario por otro medio. **Ya no existen
  las credenciales por defecto** (`admin2026*`, `plan2026*`, `campo2026*`): fueron eliminadas.
- **`SOP_BOOTSTRAP_ADMIN_PASSWORD` presente pero débil:** NO se crea el administrador y se
  registra el motivo en el log.
- **BD de usuarios (CH) ya poblada:** el bootstrap no hace nada (no reescribe ni duplica
  usuarios), independientemente de las variables.

## Notas de seguridad (SEC-AUTH-01)

- La **autenticación es siempre contra CH** (`login`, `login-pin`, `movil-pin`): se ignora
  `X-Sede-Id`/`?sede_id` para credenciales y **no se crea** la BD de una sede inexistente.
- Una petición tiene **una sola sede efectiva**: si `X-Sede-Id` y `?sede_id` difieren → `400`.
- Una finca distinta de CH no registrada o inactiva → `404` (antes de crear engine/carpeta).
- Un token cuyo usuario no existe o está inactivo en CH → `401` (ya no se asume sede `ALL`).
- El **respaldo/restore de CH requiere Super Admin** (`403` para Admin no-super). El restore de
  otra sede no altera la BD de CH.
