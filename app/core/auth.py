import re
import logging
from datetime import datetime
import bcrypt
import streamlit as st
from sqlalchemy.orm import Session
from app.models.models import Usuario, RolUsuario

logger = logging.getLogger(__name__)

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
ROLE_PERMISSIONS = {
    RolUsuario.ADMINISTRADOR.value: [
        "Inicio / Dashboard S&OP",
        "Precisión y Calibración S&OP",
        "Balance de Oferta y Demanda S&OP",
        "Capacidad y Ocupación",
        "Programación de Enraizamiento",
        "Pedido Material Vegetal",
        "Curvas e Índices (Campo)",
        "Comité y Actas S&OP",
        "Programación y Corte Diario",
        "Parametrización y Gobernanza",
        "Gestión de Usuarios"
    ],
    RolUsuario.PLANEADOR.value: [
        "Inicio / Dashboard S&OP",
        "Precisión y Calibración S&OP",
        "Balance de Oferta y Demanda S&OP",
        "Capacidad y Ocupación",
        "Pedido Material Vegetal",
        "Programación de Enraizamiento",
        "Curvas e Índices (Campo)",
        "Comité y Actas S&OP",
        "Programación y Corte Diario"
    ],
    RolUsuario.OPERADOR.value: [
        "Inicio / Dashboard S&OP",
        "Programación de Enraizamiento",
        "Programación y Corte Diario",
        "Curvas e Índices (Campo)"
    ]
}


def get_allowed_modules(role: str) -> list[str]:
    """Retorna la lista de módulos accesibles según el rol del usuario (insensible a mayúsculas)."""
    if not role:
        return ROLE_PERMISSIONS[RolUsuario.OPERADOR.value]
    for r_key, modules in ROLE_PERMISSIONS.items():
        if r_key.lower() == str(role).lower().strip():
            return modules
    return ROLE_PERMISSIONS[RolUsuario.OPERADOR.value]


def has_permission(module_name: str, role: str) -> bool:
    """Verifica si el rol actual tiene permiso para acceder a un módulo específico."""
    allowed = get_allowed_modules(role)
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
    return st.session_state.get("auth_authenticated", False)


def get_current_user() -> dict:
    """Obtiene los datos del usuario en sesión activa."""
    if not is_authenticated():
        return {}
    return {
        "id": st.session_state.get("auth_user_id"),
        "username": st.session_state.get("auth_username", "anon"),
        "nombre": st.session_state.get("auth_user_nombre", "Usuario"),
        "rol": st.session_state.get("auth_user_role", RolUsuario.OPERADOR.value)
    }


def login_user(usuario: Usuario, db: Session) -> None:
    """Registra la sesión del usuario en st.session_state y actualiza el último login."""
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


def logout_user() -> None:
    """Cierra la sesión actual y limpia las variables de estado."""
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
    Renderiza la tarjeta de login corporativo estilo Light Enterprise.
    Retorna True si el usuario acaba de autenticarse con éxito.
    """
    inicializar_usuarios_base(db)

    # Contenedor centrado y sobrio
    col_izq, col_centro, col_der = st.columns([1, 1.35, 1])

    with col_centro:
        from app.core.config_provider import get_config
        cfg = get_config()

        st.markdown(
            f"""
            <div style="text-align: center; margin-top: 2rem; margin-bottom: 1.5rem;">
                <h1 style="font-size: 2.1rem; margin-bottom: 0.2rem; color: #0F172A; font-weight: 800; letter-spacing: -0.02em; display: flex; align-items: center; justify-content: center; gap: 10px;">
                    <span class="monogram-sop-shellbar" style="white-space: nowrap; min-width: fit-content; padding: 4px 8px; font-size: 11px;">{cfg.brand.monogram}</span>
                    <span>{cfg.brand.app_title}</span>
                </h1>
                <p style="color: #64748B; font-size: 0.92rem; margin-top: 0;">{cfg.brand.app_subtitle}</p>
                <div style="height: 2px; background: linear-gradient(90deg, transparent, #334155, transparent); margin: 12px auto; width: 60%;"></div>
            </div>
            """,
            unsafe_allow_html=True
        )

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
                        st.error(error_msg)
                    else:
                        login_user(usuario_db, db)
                        st.success(f"Bienvenido, {usuario_db.nombre_completo} ({usuario_db.rol}).")
                        st.rerun()

        with st.expander("Accesos Rápidos de Prueba (Entorno Seguro)", expanded=True):
            st.markdown(
                """
                | Rol | Usuario | Contraseña | Nivel de Acceso |
                | :--- | :--- | :--- | :--- |
                | **Administrador** | `admin` | `admin2026*` | Total (S&OP + Gestión de Usuarios) |
                | **Planeador** | `planeador` | `plan2026*` | Operativo Completo (Sin gestión usuarios) |
                | **Operador** | `operador` | `campo2026*` | Vista de Finca, Enraizamiento y Corte |
                """
            )

        st.markdown(
            f"""
            <div style="text-align: center; margin-top: 1.5rem; color: #94A3B8; font-size: 0.75rem;">
                <div style="font-weight: 600; color: #64748B;">{cfg.brand.app_title} Suite Enterprise {cfg.brand.app_version}</div>
                <div>Diseñado y Desarrollado por: <span style="color: #2563EB; font-weight: 600;">Ing. Oscar Robayo</span></div>
                <div style="margin-top: 3px;">{cfg.brand.copyright_text}</div>
            </div>
            """,
            unsafe_allow_html=True
        )

    return is_authenticated()
