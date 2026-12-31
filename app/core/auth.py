import base64
import hashlib
import hmac
import json
import logging
import os
import re
import threading
import time
from datetime import datetime
import bcrypt
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.models.models import Usuario, RolUsuario, RolPermiso

logger = logging.getLogger(__name__)
_RAW_SECRET = os.environ.get("SOP_AUTH_SECRET") or os.environ.get("INGOR_AUTH_SECRET")
if not _RAW_SECRET:
    if os.environ.get("SOP_ENV", "").strip().lower() in ("prod", "production"):
        raise RuntimeError("SOP_AUTH_SECRET es obligatorio en entornos de producción.")
    logger.warning("SOP_AUTH_SECRET no configurado; usando clave de desarrollo local.")
    _RAW_SECRET = "planning-sop-v2-enterprise-secret-2026"
_TOKEN_SECRET = _RAW_SECRET.encode("utf-8")

_SESSION_LOCK = threading.Lock()
_SESSION_JTI_CACHE: dict[str, dict[str, str]] = {}
_SCHEMA_CHECKED = False


def _parse_jtis(raw: str | None) -> dict[str, str]:
    txt = str(raw or "").strip()
    if not txt:
        return {}
    if txt.startswith("{"):
        try:
            obj = json.loads(txt)
            if isinstance(obj, dict):
                return {
                    k: str(v).strip()
                    for k, v in obj.items()
                    if k in ("web", "apk") and str(v or "").strip()
                }
        except Exception:
            pass
    return {"web": txt}


def _dump_jtis(sessions: dict[str, str]) -> str | None:
    clean = {k: str(v).strip() for k, v in sessions.items() if k in ("web", "apk") and str(v or "").strip()}
    if not clean:
        return None
    return json.dumps(clean)


def ensure_session_jti_column(db: Session) -> None:
    """Agrega la columna session_jti a usuarios si la BD existente aún no la tiene."""
    global _SCHEMA_CHECKED
    if _SCHEMA_CHECKED:
        return
    try:
        cols = [r[1] for r in db.execute(text("PRAGMA table_info(usuarios);")).fetchall()]
        if "session_jti" not in cols:
            db.execute(text("ALTER TABLE usuarios ADD COLUMN session_jti VARCHAR(64);"))
            db.commit()
        _SCHEMA_CHECKED = True
    except Exception as exc:
        logger.warning(f"No se pudo verificar columna session_jti: {exc}")


def set_active_session_jti(
    db: Session,
    username: str,
    jti: str | None,
    remove_jti: str | None = None,
    canal: str = "web",
) -> None:
    """Registra máx. 2 sesiones por usuario: 1 canal 'web' (PC) + 1 canal 'apk' (Móvil)."""
    uname = str(username or "").strip().lower()
    if not uname:
        return
    ch = "apk" if str(canal or "").strip().lower() == "apk" else "web"
    ensure_session_jti_column(db)
    u = db.query(Usuario).filter(Usuario.username == uname).first()
    current = _parse_jtis(getattr(u, "session_jti", None)) if u is not None else dict(_SESSION_JTI_CACHE.get(uname, {}))

    if jti:
        next_sessions = dict(current)
        next_sessions[ch] = jti
    elif remove_jti:
        next_sessions = {k: v for k, v in current.items() if not hmac.compare_digest(v, remove_jti)}
    else:
        next_sessions = {}

    if u is not None:
        u.session_jti = _dump_jtis(next_sessions)
        db.commit()
    with _SESSION_LOCK:
        _SESSION_JTI_CACHE[uname] = next_sessions


def invalidate_session_jti(username: str | None = None, db: Session | None = None) -> None:
    """Invalida todas las sesiones activas en caché (y opcionalmente en SQLite) para un usuario o para todos."""
    if username is None:
        with _SESSION_LOCK:
            _SESSION_JTI_CACHE.clear()
        return
    uname = str(username or "").strip().lower()
    if not uname:
        return
    with _SESSION_LOCK:
        _SESSION_JTI_CACHE.pop(uname, None)
    if db is not None:
        try:
            ensure_session_jti_column(db)
            u = db.query(Usuario).filter(Usuario.username == uname).first()
            if u is not None:
                u.session_jti = None
                db.commit()
        except Exception as exc:
            logger.warning(f"No se pudo limpiar session_jti en DB para '{uname}': {exc}")


def verify_active_session_jti(username: str, token_jti: str) -> bool:
    """Valida que el jti del token coincida con la sesión activa 'web' o 'apk' del usuario."""
    uname = str(username or "").strip().lower()
    if not uname or not token_jti:
        return False
    with _SESSION_LOCK:
        if uname in _SESSION_JTI_CACHE:
            sessions = _SESSION_JTI_CACHE[uname]
            return any(hmac.compare_digest(v, token_jti) for v in sessions.values())

    from app.core.database import _CH_SESSION_LOCAL
    db = _CH_SESSION_LOCAL()
    try:
        ensure_session_jti_column(db)
        u = db.query(Usuario).filter(Usuario.username == uname).first()
        is_active = bool(getattr(u, "activo", True)) if u is not None else False
        sessions = _parse_jtis(getattr(u, "session_jti", None)) if (u is not None and is_active) else {}
        with _SESSION_LOCK:
            _SESSION_JTI_CACHE[uname] = sessions
        return any(hmac.compare_digest(v, token_jti) for v in sessions.values())
    finally:
        db.close()


def create_access_token(user_info: dict, ttl_seconds: int = 43200) -> str:
    """Genera un token firmado HMAC-SHA256 para la sesión REST V2."""
    payload = {
        "id": user_info.get("id"),
        "sub": str(user_info.get("username") or ""),
        "nombre": str(user_info.get("nombre") or ""),
        "rol": str(user_info.get("rol") or "Operador"),
        "jti": str(user_info.get("jti") or ""),
        "exp": int(time.time()) + int(ttl_seconds),
    }
    raw = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8")).decode("ascii").rstrip("=")
    sig = base64.urlsafe_b64encode(hmac.new(_TOKEN_SECRET, raw.encode("ascii"), hashlib.sha256).digest()).decode("ascii").rstrip("=")
    return f"{raw}.{sig}"


def decode_access_token(token: str) -> dict | None:
    """Valida firma y expiración del token REST V2."""
    try:
        parts = str(token or "").strip().split(".")
        if len(parts) != 2:
            return None
        raw, sig = parts
        expected = base64.urlsafe_b64encode(hmac.new(_TOKEN_SECRET, raw.encode("ascii"), hashlib.sha256).digest()).decode("ascii").rstrip("=")
        if not hmac.compare_digest(sig, expected):
            return None
        padded = raw + "=" * (-len(raw) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded).decode("utf-8"))
        if int(data.get("exp", 0)) < int(time.time()):
            return None
        return data
    except Exception:
        return None

# ==============================================================================
# 1. HASHING Y VERIFICACIÓN CRIPTOGRÁFICA (BCRYPT)
# ==============================================================================
def hash_password(password: str) -> str:
    """Genera un hash seguro bcrypt con salt aleatorio."""
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(password: str, hashed_password: str) -> bool:
    """Valida la contraseña en texto plano contra el hash bcrypt."""
    try:
        return bcrypt.checkpw(password.encode("utf-8"), hashed_password.encode("utf-8"))
    except Exception as e:
        logger.error(f"Error verificando password bcrypt: {e}")
        return False


def validate_username(username: str) -> tuple[bool, str]:
    """Valida sintaxis y previene inyecciones en el nombre de usuario."""
    clean = str(username).strip()
    if len(clean) < 3 or len(clean) > 30:
        return False, "El nombre de usuario debe tener entre 3 y 30 caracteres."
    if not re.match(r"^[a-zA-Z0-9_.-]+$", clean):
        return False, "El usuario solo puede contener letras, números, puntos y guiones."
    return True, clean


def validate_password_strength(password: str) -> tuple[bool, str]:
    """Verifica requisitos mínimos de seguridad en la contraseña."""
    if len(password) < 6:
        return False, "La contraseña debe tener mínimo 6 caracteres."
    return True, password


# ==============================================================================
# 2. CONTROL DE ACCESO BASADO EN ROLES (RBAC)
# ==============================================================================
# Matriz de Permisos por Rol: Principio de Mínimo Privilegio
ALL_SOP_MODULES = [
    "Vista Regional",
    "Inicio / Dashboard S&OP",
    "Balance de Oferta y Demanda S&OP",
    "Simulador de Escenarios",
    "Plan Maestro y Distribución MVA",
    "Abastecimiento de Esquejes",
    "Capacidad y Ocupación",
    "Programación de Enraizamiento",
    "Siembras & Poscosecha",
    "Programación y Corte Diario",
    "Aspersión & MIPE",
    "Mano de Obra (MO)",
    "App Móvil / Captura en Campo (APK)",
    "App Móvil: Camas Piloto",
    "App Móvil: Órdenes MIPE",
    "App Móvil: Poscosecha WF",
    "App Móvil: Alerta Fito",
    "Precisión y Calibración S&OP",
    "Curvas e Índices (Campo)",
    "Parametrización y Gobernanza",
    "Alta de Nueva Finca",
    "Gestión de Usuarios",
]

ROLE_PERMISSIONS = {
    RolUsuario.ADMINISTRADOR.value: list(ALL_SOP_MODULES),
    RolUsuario.PLANEADOR.value: [m for m in ALL_SOP_MODULES if not m.startswith("App Móvil")],
    RolUsuario.OPERADOR.value: [
        "Inicio / Dashboard S&OP",
        "Capacidad y Ocupación",
        "Programación de Enraizamiento",
        "Siembras & Poscosecha",
        "Abastecimiento de Esquejes",
        "Programación y Corte Diario",
        "Aspersión & MIPE",
        "Mano de Obra (MO)",
        "Curvas e Índices (Campo)",
        "App Móvil / Captura en Campo (APK)",
        "App Móvil: Camas Piloto",
        "App Móvil: Órdenes MIPE",
        "App Móvil: Poscosecha WF",
        "App Móvil: Alerta Fito",
    ],
    "Operador Móvil (APK)": [
        "App Móvil / Captura en Campo (APK)",
        "App Móvil: Camas Piloto",
        "App Móvil: Órdenes MIPE",
        "App Móvil: Poscosecha WF",
        "App Móvil: Alerta Fito",
    ],
    "Capturador Piloto (APK)": [
        "App Móvil / Captura en Campo (APK)",
        "App Móvil: Camas Piloto",
    ],
}


DEFAULT_ROLE_DESCRIPTIONS = {
    RolUsuario.ADMINISTRADOR.value: "Control absoluto sobre los módulos S&OP, usuarios, roles y gobernanza.",
    RolUsuario.PLANEADOR.value: "Planeación táctica S&OP, balances, abastecimiento, programación y curvas.",
    RolUsuario.OPERADOR.value: "Captura operativa en campo, enraizamiento, abastecimiento y corte diario.",
    "Operador Móvil (APK)": "Acceso completo a la App Móvil (/movil) para camas piloto, MIPE, poscosecha y alertas.",
    "Capturador Piloto (APK)": "Acceso exclusivo en App Móvil (/movil) a captura de camas piloto.",
}


def _ensure_roles_table(db: Session) -> None:
    """Crea la tabla roles_permisos si aún no existe y siembra los roles base."""
    try:
        bind = db.get_bind()
        if bind is not None:
            RolPermiso.__table__.create(bind=bind, checkfirst=True)
    except Exception as e:
        logger.debug(f"Check roles_permisos table: {e}")


def asegurar_roles_base(db: Session = None) -> None:
    """Siembra los roles base en SQLite de forma idempotente (sin sobrescribir roles ya editados)."""
    from app.core.database import SessionLocal
    close_sess = db is None
    session = db if db is not None else SessionLocal()
    try:
        _ensure_roles_table(session)
        existentes = {str(r[0]).strip().lower() for r in session.query(RolPermiso.nombre).all() if r[0]}
        ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        added = False
        for rol_name, modulos in ROLE_PERMISSIONS.items():
            if rol_name.strip().lower() not in existentes:
                session.add(RolPermiso(
                    nombre=rol_name,
                    descripcion=DEFAULT_ROLE_DESCRIPTIONS.get(rol_name, ""),
                    modulos_json=json.dumps(modulos, ensure_ascii=False),
                    es_sistema=True,
                    creado_en=ahora,
                ))
                added = True
        if added:
            session.commit()
    except Exception as e:
        session.rollback()
        logger.error(f"Error sembrando roles base RBAC: {e}")
    finally:
        if close_sess:
            session.close()


def guardar_rol_rbac(db: Session, nombre: str, modulos: list[str], descripcion: str = "", es_nuevo: bool = False) -> tuple[bool, str]:
    """Crea o actualiza un rol RBAC y sus módulos permitidos en SQLite."""
    nombre_clean = str(nombre or "").strip()
    if len(nombre_clean) < 3 or len(nombre_clean) > 40:
        return False, "El nombre del rol debe tener entre 3 y 40 caracteres."

    mods_clean = [m for m in ALL_SOP_MODULES if m in set(modulos or [])]
    if not mods_clean:
        return False, "Debes asignar al menos un módulo permitido para el rol."

    if nombre_clean.lower() == RolUsuario.ADMINISTRADOR.value.lower():
        if "Gestión de Usuarios" not in mods_clean:
            mods_clean.append("Gestión de Usuarios")
        if "Parametrización y Gobernanza" not in mods_clean:
            mods_clean.append("Parametrización y Gobernanza")

    try:
        asegurar_roles_base(db)
        existente = db.query(RolPermiso).filter(RolPermiso.nombre.ilike(nombre_clean)).first()
        if es_nuevo and existente is not None:
            return False, f"Ya existe un rol llamado '{existente.nombre}'."

        if existente is not None:
            existente.modulos_json = json.dumps(mods_clean, ensure_ascii=False)
            if descripcion is not None and str(descripcion).strip():
                existente.descripcion = str(descripcion).strip()
            db.commit()
            return True, f"Permisos del rol '{existente.nombre}' actualizados ({len(mods_clean)} módulos)."
        else:
            nuevo = RolPermiso(
                nombre=nombre_clean,
                descripcion=str(descripcion or "").strip() or "Rol personalizado S&OP",
                modulos_json=json.dumps(mods_clean, ensure_ascii=False),
                es_sistema=False,
                creado_en=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            )
            db.add(nuevo)
            db.commit()
            return True, f"Rol '{nombre_clean}' creado exitosamente con {len(mods_clean)} módulos."
    except Exception as e:
        db.rollback()
        return False, f"Error guardando rol RBAC: {e}"


def eliminar_rol_rbac(db: Session, nombre: str) -> tuple[bool, str]:
    """Elimina un rol personalizado si no es de sistema ni tiene usuarios asignados."""
    nombre_clean = str(nombre or "").strip()
    try:
        rol_obj = db.query(RolPermiso).filter(RolPermiso.nombre == nombre_clean).first()
        if not rol_obj:
            return False, "Rol no encontrado."
        if rol_obj.es_sistema:
            return False, "Los roles base del sistema no pueden eliminarse."
        en_uso = db.query(Usuario).filter(Usuario.rol == rol_obj.nombre).count()
        if en_uso > 0:
            return False, f"No se puede eliminar '{rol_obj.nombre}' porque tiene {en_uso} usuario(s) asignado(s)."
        db.delete(rol_obj)
        db.commit()
        return True, f"Rol '{nombre_clean}' eliminado correctamente."
    except Exception as e:
        db.rollback()
        return False, f"Error eliminando rol: {e}"


def get_allowed_modules(role: str, db: Session = None) -> list[str]:
    """Retorna la lista de módulos accesibles según el rol del usuario leyendo desde SQLite RBAC."""
    if not role:
        return []
    r_clean = str(role).lower().strip()
    if not r_clean:
        return []
    if r_clean in ["admin", "administrador", "administrator", "root"]:
        return list(ALL_SOP_MODULES)

    from app.core.database import SessionLocal
    close_sess = db is None
    session = db if db is not None else SessionLocal()
    try:
        asegurar_roles_base(session)
        rol_row = session.query(RolPermiso).filter(RolPermiso.nombre.ilike(str(role).strip())).first()
        if rol_row:
            mods = json.loads(rol_row.modulos_json or "[]")
            mods_validos = [m for m in ALL_SOP_MODULES if m in set(mods)]
            if mods_validos:
                return mods_validos
    except Exception as exc:
        logger.warning(f"Error consultando permisos RBAC de rol '{role}': {exc}")
    finally:
        if close_sess:
            session.close()

    for r_key, modules in ROLE_PERMISSIONS.items():
        if r_key.lower() == r_clean:
            return list(modules)
    return ["Inicio / Dashboard S&OP"]


# ==============================================================================
# 3. SEMILLADO DE USUARIOS BASE (INITIAL SEEDING)
# ==============================================================================
def inicializar_usuarios_base(db: Session) -> None:
    """SEC-AUTH-01 (punto 5): crea SOLO el Administrador inicial, y solo si la tabla de usuarios está
    vacía, con la contraseña tomada de la variable de entorno SOP_BOOTSTRAP_ADMIN_PASSWORD (usuario
    opcional en SOP_BOOTSTRAP_ADMIN_USERNAME, por defecto 'admin'). Sin esa variable NO se siembra y
    se registra un error. No se siembran claves de fábrica ni los usuarios planeador/operador."""
    try:
        if db.query(Usuario).count() != 0:
            return
        import os
        bootstrap_pwd = str(os.environ.get("SOP_BOOTSTRAP_ADMIN_PASSWORD") or "")
        if not bootstrap_pwd:
            logger.error(
                "BD de usuarios (CH) vacía y SOP_BOOTSTRAP_ADMIN_PASSWORD no definida: NO se crea el "
                "administrador inicial. Defina esa variable de entorno para el primer arranque."
            )
            return
        ok, msg = validate_password_strength(bootstrap_pwd)
        if not ok:
            logger.error(
                f"SOP_BOOTSTRAP_ADMIN_PASSWORD no cumple los requisitos ({msg}); NO se crea el "
                "administrador inicial."
            )
            return
        admin_user = str(os.environ.get("SOP_BOOTSTRAP_ADMIN_USERNAME") or "admin").strip().lower() or "admin"
        ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        db.add(Usuario(
            username=admin_user,
            nombre_completo="Administrador de Sistema S&OP",
            email="admin@flores.com",
            password_hash=hash_password(bootstrap_pwd),
            rol=RolUsuario.ADMINISTRADOR.value,
            activo=True,
            creado_en=ahora,
        ))
        db.commit()
        logger.info("Administrador inicial creado desde SOP_BOOTSTRAP_ADMIN_PASSWORD.")
    except Exception as e:
        db.rollback()
        logger.error(f"Error inicializando usuario administrador base: {e}")


def validar_credenciales(db: Session, username: str, password: str) -> tuple[bool, str, Usuario | None]:
    """
    Valida las credenciales de un usuario contra la base de datos.
    Retorna (es_valido, mensaje_error, usuario_obj).
    """
    if not username or not password:
        return False, "Usuario y contraseña requeridos.", None
    usuario = db.query(Usuario).filter(Usuario.username == username.lower().strip()).first()
    if not usuario:
        return False, "Usuario o contraseña incorrectos.", None
    if not usuario.activo:
        return False, "Esta cuenta ha sido deshabilitada por el Administrador.", None
    if not verify_password(password, usuario.password_hash):
        return False, "Usuario o contraseña incorrectos.", None
    return True, "", usuario


