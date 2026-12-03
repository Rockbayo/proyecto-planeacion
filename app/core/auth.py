import base64
import hashlib
import hmac
import json
import logging
import os
import re
import time
from datetime import datetime
import bcrypt
from sqlalchemy.orm import Session
from app.models.models import Usuario, RolUsuario, RolPermiso

logger = logging.getLogger(__name__)
_TOKEN_SECRET = os.environ.get("INGOR_AUTH_SECRET", "ingor-sop-v2-enterprise-secret-2026").encode("utf-8")


def create_access_token(user_info: dict, ttl_seconds: int = 43200) -> str:
    """Genera un token firmado HMAC-SHA256 para la sesión REST V2."""
    payload = {
        "id": user_info.get("id"),
        "sub": str(user_info.get("username") or ""),
        "nombre": str(user_info.get("nombre") or ""),
        "rol": str(user_info.get("rol") or "Operador"),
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
    "Inicio / Dashboard S&OP",
    "Precisión y Calibración S&OP",
    "Balance de Oferta y Demanda S&OP",
    "Capacidad y Ocupación",
    "Programación de Enraizamiento",
    "Abastecimiento de Esquejes",
    "Curvas e Índices (Campo)",
    "Plan Maestro y Distribución MVA",
    "Programación y Corte Diario",
    "Parametrización y Gobernanza",
    "Gestión de Usuarios"
]

ROLE_PERMISSIONS = {
    RolUsuario.ADMINISTRADOR.value: list(ALL_SOP_MODULES),
    RolUsuario.PLANEADOR.value: list(ALL_SOP_MODULES),
    RolUsuario.OPERADOR.value: [
        "Inicio / Dashboard S&OP",
        "Capacidad y Ocupación",
        "Programación de Enraizamiento",
        "Abastecimiento de Esquejes",
        "Programación y Corte Diario",
        "Curvas e Índices (Campo)"
    ]
}


DEFAULT_ROLE_DESCRIPTIONS = {
    RolUsuario.ADMINISTRADOR.value: "Control absoluto sobre los módulos S&OP, usuarios, roles y gobernanza.",
    RolUsuario.PLANEADOR.value: "Planeación táctica S&OP, balances, abastecimiento, programación y curvas.",
    RolUsuario.OPERADOR.value: "Captura operativa en campo, enraizamiento, abastecimiento y corte diario.",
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
    """Siembra los 3 roles base en SQLite si roles_permisos está vacía."""
    from app.core.database import SessionLocal
    close_sess = db is None
    session = db if db is not None else SessionLocal()
    try:
        _ensure_roles_table(session)
        if session.query(RolPermiso).count() == 0:
            ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            for rol_name, modulos in ROLE_PERMISSIONS.items():
                session.add(RolPermiso(
                    nombre=rol_name,
                    descripcion=DEFAULT_ROLE_DESCRIPTIONS.get(rol_name, ""),
                    modulos_json=json.dumps(modulos, ensure_ascii=False),
                    es_sistema=True,
                    creado_en=ahora,
                ))
            session.commit()
    except Exception as e:
        session.rollback()
        logger.error(f"Error sembrando roles base RBAC: {e}")
    finally:
        if close_sess:
            session.close()


def listar_roles_rbac(db: Session = None) -> list[dict]:
    """Retorna todos los roles RBAC registrados en SQLite ordenados por id."""
    from app.core.database import SessionLocal
    close_sess = db is None
    session = db if db is not None else SessionLocal()
    try:
        asegurar_roles_base(session)
        filas = session.query(RolPermiso).order_by(RolPermiso.id.asc()).all()
        res = []
        for r in filas:
            try:
                mods = json.loads(r.modulos_json or "[]")
            except Exception:
                mods = []
            mods_validos = [m for m in mods if m in ALL_SOP_MODULES]
            res.append({
                "id": r.id,
                "nombre": r.nombre,
                "descripcion": r.descripcion or "",
                "modulos": mods_validos,
                "es_sistema": bool(r.es_sistema),
                "creado_en": r.creado_en or "",
            })
        return res
    except Exception as e:
        logger.error(f"Error listando roles RBAC: {e}")
        return [
            {"id": i + 1, "nombre": k, "descripcion": DEFAULT_ROLE_DESCRIPTIONS.get(k, ""), "modulos": list(v), "es_sistema": True, "creado_en": ""}
            for i, (k, v) in enumerate(ROLE_PERMISSIONS.items())
        ]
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
    except Exception:
        pass
    finally:
        if close_sess:
            session.close()

    for r_key, modules in ROLE_PERMISSIONS.items():
        if r_key.lower() == r_clean:
            return list(modules)
    return ["Inicio / Dashboard S&OP"]


def has_permission(module_name: str, role: str, db: Session = None) -> bool:
    """Verifica si el rol actual tiene permiso para acceder a un módulo específico."""
    allowed = get_allowed_modules(role, db=db)
    return module_name in allowed


# ==============================================================================
# 3. SEMILLADO DE USUARIOS BASE (INITIAL SEEDING)
# ==============================================================================
def inicializar_usuarios_base(db: Session) -> None:
    """Crea los usuarios predeterminados si la tabla está vacía."""
    try:
        count = db.query(Usuario).count()
        if count == 0:
            ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            usuarios_semilla = [
                Usuario(
                    username="admin",
                    nombre_completo="Administrador de Sistema S&OP",
                    email="admin@flores.com",
                    password_hash=hash_password("admin2026*"),
                    rol=RolUsuario.ADMINISTRADOR.value,
                    activo=True,
                    creado_en=ahora
                ),
                Usuario(
                    username="planeador",
                    nombre_completo="Planeador Senior de Demanda",
                    email="planeador@flores.com",
                    password_hash=hash_password("plan2026*"),
                    rol=RolUsuario.PLANEADOR.value,
                    activo=True,
                    creado_en=ahora
                ),
                Usuario(
                    username="operador",
                    nombre_completo="Operador de Cultivo y Finca",
                    email="operador@flores.com",
                    password_hash=hash_password("campo2026*"),
                    rol=RolUsuario.OPERADOR.value,
                    activo=True,
                    creado_en=ahora
                )
            ]
            db.add_all(usuarios_semilla)
            db.commit()
            logger.info("Usuarios base inicializados con éxito.")
    except Exception as e:
        db.rollback()
        logger.error(f"Error inicializando usuarios base: {e}")


# ==============================================================================
# 4. GESTIÓN DE SESIÓN DE STREAMLIT
# ==============================================================================
def is_authenticated() -> bool:
    """Verifica si hay una sesión activa y válida en Streamlit."""
    import streamlit as st
    return st.session_state.get("auth_authenticated", False)


def get_current_user() -> dict:
    """Obtiene los datos del usuario en sesión activa."""
    if not is_authenticated():
        return {}
    import streamlit as st
    return {
        "id": st.session_state.get("auth_user_id"),
        "username": st.session_state.get("auth_username", "anon"),
        "nombre": st.session_state.get("auth_user_nombre", "Usuario"),
        "rol": st.session_state.get("auth_user_role", RolUsuario.OPERADOR.value)
    }


def login_user(usuario: Usuario, db: Session) -> None:
    """Registra la sesión del usuario en st.session_state, actualiza el último login y registra auditoría."""
    import streamlit as st
    st.session_state["auth_authenticated"] = True
    st.session_state["auth_user_id"] = usuario.id
    st.session_state["auth_username"] = usuario.username
    st.session_state["auth_user_nombre"] = usuario.nombre_completo
    st.session_state["auth_user_role"] = usuario.rol
    
    # Actualizar marca de tiempo de último acceso
    try:
        usuario.ultimo_login = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        db.commit()
    except Exception as e:
        db.rollback()
        logger.warning(f"No se pudo actualizar ultimo_login: {e}")

    try:
        from app.services.auditoria_service import registrar_evento_auditoria
        registrar_evento_auditoria(
            db=db,
            usuario=usuario.username,
            nombre=usuario.nombre_completo,
            rol=usuario.rol,
            evento="Inicio de Sesión Exitoso",
            estado_token="Token Activo"
        )
    except Exception as e:
        logger.warning(f"No se pudo registrar auditoria de login: {e}")


def logout_user(db: Session = None) -> None:
    """Cierra la sesión actual, registra el evento en auditoría y limpia las variables de estado."""
    import streamlit as st
    username = st.session_state.get("auth_username")
    nombre = st.session_state.get("auth_user_nombre")
    rol = st.session_state.get("auth_user_role")

    if username and db:
        try:
            from app.services.auditoria_service import registrar_evento_auditoria
            registrar_evento_auditoria(
                db=db,
                usuario=username,
                nombre=nombre or username,
                rol=rol or "Operador",
                evento="Cierre de Sesión Normal",
                estado_token="Sesión Cerrada"
            )
        except Exception as e:
            logger.warning(f"No se pudo registrar auditoria de logout: {e}")

    keys_to_clear = [
        "auth_authenticated", "auth_user_id", "auth_username",
        "auth_user_nombre", "auth_user_role", "fiori_active_module",
        "fiori_sidebar_radio_sync"
    ]
    for k in keys_to_clear:
        if k in st.session_state:
            del st.session_state[k]
    st.rerun()


def inject_inactivity_autologout(timeout_ms: int = 600000) -> None:
    """
    Inyecta un listener de JavaScript invisible (0px) que monitorea la actividad
    del usuario ('mousemove', 'keydown', 'click', 'scroll', 'touchstart') en window.parent.
    Si transcurren timeout_ms (10 min = 600,000 ms) sin interacción,
    fuerza una recarga limpia hacia la ruta raíz para destruir la sesión activa en memoria
    y liberar recursos de WebSocket en el servidor.
    """
    import streamlit.components.v1 as components
    js_code = f"""
    <script>
    (function() {{
        const TIMEOUT_MS = {timeout_ms};
        let timer = null;

        function resetTimer() {{
            if (timer) clearTimeout(timer);
            timer = setTimeout(autoLogout, TIMEOUT_MS);
        }}

        function autoLogout() {{
            console.warn("[S&OP Security] Sesión cerrada automáticamente tras " + (TIMEOUT_MS / 60000) + " minutos de inactividad.");
            try {{
                if (window.parent && window.parent.sessionStorage) {{
                    window.parent.sessionStorage.clear();
                }}
            }} catch (e) {{}}

            try {{
                if (window.parent && window.parent.location) {{
                    window.parent.location.href = window.parent.location.pathname;
                }} else {{
                    window.location.href = window.location.pathname;
                }}
            }} catch (e) {{
                try {{
                    window.parent.location.reload();
                }} catch (e2) {{
                    window.location.reload();
                }}
            }}
        }}

        try {{
            const targetDoc = (window.parent && window.parent.document) ? window.parent.document : document;
            const targetWin = window.parent || window;

            ['mousemove', 'keydown', 'click', 'scroll', 'touchstart'].forEach(function(evt) {{
                targetDoc.addEventListener(evt, resetTimer, {{ passive: true }});
                targetWin.addEventListener(evt, resetTimer, {{ passive: true }});
            }});

            resetTimer();
        }} catch (err) {{
            console.error("[S&OP Security] Error al inicializar auto-logout:", err);
        }}
    }})();
    </script>
    """
    components.html(js_code, height=0, width=0)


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


# ==============================================================================
# 5. PANTALLA DE INICIO DE SESIÓN (LOGIN CORPORATIVO)
# ==============================================================================
def render_login_screen(db: Session) -> bool:
    """
    Renderiza la tarjeta de login corporativo estilo Light Enterprise con la identidad oficial INGOR.
    Retorna True si el usuario acaba de autenticarse con éxito.
    """
    inicializar_usuarios_base(db)

    import streamlit as st
    # Contenedor centrado y sobrio
    col_izq, col_centro, col_der = st.columns([1, 1.35, 1])

    with col_centro:
        import textwrap
        from app.core.config_provider import get_config
        from app.ui.fiori_components import get_ingor_logo_svg
        cfg = get_config()

        logo_header = get_ingor_logo_svg("horizontal", height=44, uid="lgn-hdr")
        logo_footer = get_ingor_logo_svg("horizontal", height=20, uid="lgn-ftr")

        header_html = (
            '<style>div[data-testid="stExpander"] table { width: 100% !important; }</style>'
            '<div style="text-align: center; margin-top: 1.5rem; margin-bottom: 1.2rem;">'
            f'<div style="display: flex; justify-content: center; align-items: center; margin-bottom: 0.6rem;">{logo_header}</div>'
            '<div style="font-size: 1.15rem; color: #0F172A; font-weight: 700; letter-spacing: -0.01em;">S&OP Enterprise Planning Suite — Jardines de Chía S.A.S.</div>'
            f'<p style="color: #64748B; font-size: 0.85rem; margin-top: 3px; margin-bottom: 0;">{cfg.brand.app_subtitle}</p>'
            '<div style="height: 2px; background: linear-gradient(90deg, transparent, #CBD5E1, transparent); margin: 10px auto; width: 60%;"></div>'
            '</div>'
        )
        st.markdown(header_html, unsafe_allow_html=True)

        with st.container(border=True):
            st.markdown("#### Iniciar Sesión en la Plataforma")
            st.caption("Ingresa tus credenciales autorizadas con control de acceso basado en roles (RBAC).")

            with st.form("form_login_enterprise", clear_on_submit=False):
                usuario_input = st.text_input("Usuario:", value="admin", placeholder="Ej: admin, planeador, operador").strip()
                password_input = st.text_input("Contraseña:", value="admin2026*", type="password", placeholder="••••••••").strip()

                st.markdown("<div style='height: 8px;'></div>", unsafe_allow_html=True)
                btn_login = st.form_submit_button("Ingresar al Sistema S&OP", type="primary", use_container_width=True)

                if btn_login:
                    valido, error_msg, usuario_db = validar_credenciales(db, usuario_input, password_input)
                    if not valido:
                        try:
                            from app.services.auditoria_service import registrar_evento_auditoria
                            registrar_evento_auditoria(
                                db=db,
                                usuario=usuario_input or "Desconocido",
                                nombre="Intento No Autorizado",
                                rol="Desconocido",
                                evento="Intento de Inicio de Sesión Fallido",
                                estado_cuenta="Bloqueada/Inválida",
                                estado_token="Token Inválido"
                            )
                        except Exception as e_audit:
                            logger.warning(f"Error registrando auditoría de intento fallido: {e_audit}")
                        st.error(error_msg)
                    else:
                        login_user(usuario_db, db)
                        st.success(f"Bienvenido, {usuario_db.nombre_completo} ({usuario_db.rol}).")
                        st.rerun()

        with st.expander("Accesos Rápidos de Prueba (Entorno Seguro)", expanded=False):
            st.markdown(
                """
                | Rol | Usuario | Contraseña | Nivel de Acceso |
                | :--- | :--- | :--- | :--- |
                | **Administrador** | `admin` | `admin2026*` | Total (S&OP + Gestión de Usuarios) |
                | **Planeador** | `planeador` | `plan2026*` | Operativo Completo (Sin gestión usuarios) |
                | **Operador** | `operador` | `campo2026*` | Vista de Finca, Enraizamiento y Corte |
                """
            )

        footer_html = (
            '<div style="margin-top: 1.1rem; padding: 0.65rem 1rem; border-radius: 8px; background: #F8FAFC; border: 1px solid #E2E8F0; text-align: center; box-shadow: 0 1px 2px rgba(0,0,0,0.03);">'
            f'<div style="display: flex; align-items: center; justify-content: center; gap: 8px; margin-bottom: 4px;">{logo_footer}<span style="color: #CBD5E1; font-weight: 300;">|</span><span style="font-size: 0.76rem; font-weight: 700; color: #334155; letter-spacing: 0.02em;">Production Planning Suite Enterprise v2.6</span></div>'
            '<div style="font-size: 0.74rem; color: #475569; margin-bottom: 2px;">Arquitectura e Ingeniería de Software: <strong style="color: #0F172A; font-weight: 700;">Ing. Oscar Robayo</strong></div>'
            '<div style="font-size: 0.70rem; color: #64748B;">© 2026 INGOR Enterprise Systems • Licencia: Jardines de Chía S.A.S.</div>'
            '</div>'
        )
        st.markdown(footer_html, unsafe_allow_html=True)

    return is_authenticated()
