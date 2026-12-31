from fastapi import APIRouter
from datetime import datetime
import logging
import uuid
from fastapi import Body, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from app.core.database import get_db_ch

logger = logging.getLogger("sop.api")
from api.deps import (
    _CURRENT_ACTOR,
    _current_actor,
)

router = APIRouter()


@router.post("/api/auth/login")
def post_auth_login(payload: dict = Body(...), db: Session = Depends(get_db_ch)):
    # SEC-AUTH-01: autenticación SIEMPRE contra CH (get_db_ch ignora X-Sede-Id/?sede_id y no crea BD).
    from app.core.auth import (
        create_access_token,
        ensure_session_jti_column,
        get_allowed_modules,
        inicializar_usuarios_base,
        set_active_session_jti,
        validar_credenciales,
    )
    from app.services.auditoria_service import registrar_evento_auditoria

    ensure_session_jti_column(db)
    inicializar_usuarios_base(db)
    username = str(payload.get("username") or "").strip().lower()
    password = str(payload.get("password") or "").strip()
    ok, msg, user_obj = validar_credenciales(db, username, password)
    if not ok or user_obj is None:
        raise HTTPException(status_code=401, detail=msg)

    jti = uuid.uuid4().hex[:24]
    modulos = get_allowed_modules(user_obj.rol, db=db)
    user_info = {
        "id": user_obj.id,
        "username": user_obj.username,
        "nombre": user_obj.nombre_completo or user_obj.username,
        "rol": user_obj.rol,
        "sede_codigo": str(getattr(user_obj, "sede_codigo", "ALL") or "ALL"),
        "modulos": modulos,
    }
    canal = "apk" if str(payload.get("canal") or "").strip().lower() == "apk" else "web"
    remember_me = bool(payload.get("remember_me"))
    ttl_seconds = (30 * 86400) if canal == "apk" else ((7 * 86400) if remember_me else 43200)
    token = create_access_token({**user_info, "jti": jti}, ttl_seconds=ttl_seconds)
    try:
        user_obj.ultimo_login = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        set_active_session_jti(db, user_obj.username, jti, canal=canal)
        registrar_evento_auditoria(db, user_info["username"], user_info["nombre"], user_info["rol"], "Inicio de Sesión V2", origen="APK Móvil" if canal == "apk" else "Angular V2")
    except Exception as exc:
        logger.warning(f"Error registrando sesión/auditoría en login: {exc}")
    return {"access_token": token, "token_type": "bearer", "user": user_info}


@router.post("/api/campo/movil-pin")
@router.post("/api/auth/login-pin")
def post_auth_login_pin(payload: dict = Body(...), db: Session = Depends(get_db_ch)):
    """Autenticación ágil de campo con Usuario + PIN numérico corto (compatible con RBAC y JWT)."""
    pin = str(payload.get("pin") or payload.get("password") or "").strip()
    if not pin.isdigit() or len(pin) < 4:
        raise HTTPException(status_code=400, detail="El PIN debe ser numérico (mínimo 4 dígitos).")
    return post_auth_login({
        "username": payload.get("username"),
        "password": pin,
        "canal": "apk",
    }, db=db)


@router.get("/api/auth/me")
def get_auth_me(db: Session = Depends(get_db_ch)):
    from app.core.auth import get_allowed_modules
    u = _CURRENT_ACTOR.get()
    return {
        "username": u.get("username"),
        "nombre": u.get("nombre"),
        "rol": u.get("rol"),
        "modulos": get_allowed_modules(str(u.get("rol") or ""), db=db),
    }


@router.post("/api/auth/logout")
def post_auth_logout(request: Request, db: Session = Depends(get_db_ch)):
    from app.core.auth import decode_access_token, set_active_session_jti
    from app.services.auditoria_service import registrar_evento_auditoria
    un, nom, rol = _current_actor()
    token_jti = None
    auth_hdr = request.headers.get("Authorization") or ""
    if auth_hdr.lower().startswith("bearer "):
        claims = decode_access_token(auth_hdr.split(" ", 1)[1].strip())
        if claims:
            token_jti = claims.get("jti")
    try:
        set_active_session_jti(db, un, None, remove_jti=token_jti)
        registrar_evento_auditoria(db, un, nom, rol, "Cierre de Sesión V2", estado_token="Sesión Cerrada", origen="Angular V2")
    except Exception as exc:
        logger.warning(f"Error registrando cierre de sesión/auditoría: {exc}")
    return {"ok": True}


@router.get("/api/health")
def health():
    return {"status": "ok", "fase": "4.0", "logica_intacta": True}


