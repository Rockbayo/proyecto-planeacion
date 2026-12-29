"""
Capa delgada REST API (FastAPI) para el frontend Angular Planning S&OP.
REGLA INVIOLABLE: 0 logica de negocio duplicada, 0 SQL directo.
Cada endpoint delega 100% a app/services/* y serializa los resultados a JSON.
"""
from contextlib import asynccontextmanager
import logging
import os
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse

from api.deps import _CURRENT_ACTOR
from api.routers import (
    admin_router,
    auth_router,
    campo_router,
    capacidad_router,
    corte_curvas_actas_router,
    enraizamiento_router,
    m01_m03_router,
    pedido_mva_router,
)

logger = logging.getLogger("sop.api")


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    import threading

    def _run():
        try:
            from app.core.database import SessionLocal
            from app.services.mva_service import generar_forecast_3_tramos
            from api.routers.m01_m03_router import (
                _obtener_dashboard_base,
                _obtener_m02_base,
                _obtener_m03_base,
            )
            from app.services.capacidad_service import obtener_capacidad_base

            with SessionLocal() as db:
                generar_forecast_3_tramos(db, horizonte_semanas=52)
                for fn in (
                    lambda: _obtener_dashboard_base(52, "CH", db),
                    lambda: _obtener_m03_base(db),
                    lambda: _obtener_m02_base("CH", db),
                    lambda: obtener_capacidad_base(db),
                ):
                    try:
                        fn()
                    except Exception as sub_exc:
                        logger.warning("Warmup parcial omitido: %s", sub_exc)
            logger.info("Warmup inicial de forecast_3_tramos y cachés base S&OP completado.")
        except Exception as exc:
            logger.warning("Warmup forecast_3_tramos omitido: %s", exc)

    threading.Thread(target=_run, name="sop-warmup", daemon=True).start()
    yield


app = FastAPI(
    title="Planning S&OP API",
    description="Capa REST delegada 100% a app/services/ sin alterar logica Fase 4.0.",
    version="4.0.0",
    lifespan=_lifespan,
)

app.add_middleware(GZipMiddleware, minimum_size=1000)

_default_origins = "http://localhost:4200,http://127.0.0.1:4200,http://localhost:8000,http://127.0.0.1:8000,https://localhost,http://localhost,capacitor://localhost"
_cors_origins = [
    o.strip()
    for o in os.environ.get("SOP_CORS_ORIGINS", _default_origins).split(",")
    if o.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def auth_rbac_middleware(request: Request, call_next):
    path = request.url.path
    if (
        request.method == "OPTIONS"
        or not path.startswith("/api")
        or path in ("/api/health", "/api/auth/login", "/api/brand")
        or (request.method == "GET" and path == "/api/parametrizacion/logo")
    ):
        return await call_next(request)

    from app.core.auth import decode_access_token, verify_active_session_jti

    auth_hdr = request.headers.get("Authorization", "")
    used_query_token = False
    if auth_hdr.startswith("Bearer "):
        token = auth_hdr[7:].strip()
    else:
        token = request.query_params.get("token") or ""
        used_query_token = bool(token)
        if used_query_token:
            logger.warning("Uso deprecado de ?token= en query string para %s; use cabecera Authorization: Bearer.", path)

    claims = decode_access_token(token)
    if not claims:
        return JSONResponse(status_code=401, content={"detail": "Sesión no autenticada o expirada"})
    if not verify_active_session_jti(str(claims.get("sub") or ""), str(claims.get("jti") or "")):
        return JSONResponse(status_code=401, content={"detail": "Sesión cerrada porque iniciaste sesión en otro equipo"})

    rol = str(claims.get("rol") or "")
    rol_low = rol.lower().strip()
    is_super_admin = rol_low in ("super admin", "superadmin", "super administrador")
    is_admin = is_super_admin or rol_low in ("admin", "administrador", "administrator", "root")
    is_planner_or_admin = is_admin or rol_low in ("planeador", "planner", "planificador")
    _planner_param_uploads = {
        "/api/parametrizacion/estructura/upload",
        "/api/parametrizacion/variedades/upload",
        "/api/parametrizacion/siembras-historicas/upload",
        "/api/parametrizacion/pedido/upload",
        "/api/parametrizacion/presupuesto/upload",
    }
    if path in _planner_param_uploads and not is_planner_or_admin:
        return JSONResponse(status_code=403, content={"detail": "Acceso restringido a rol Planeador o Administrador"})
    if (
        path.startswith("/api/usuarios")
        or path.startswith("/api/parametrizacion/usuarios")
        or path.startswith("/api/parametrizacion/backup")
        or (
            request.method in ("POST", "PUT", "PATCH", "DELETE")
            and path.startswith("/api/parametrizacion/")
            and path not in _planner_param_uploads
        )
    ) and not is_admin:
        return JSONResponse(status_code=403, content={"detail": "Acceso restringido a rol Administrador"})
    if (
        path.startswith("/api/enraizamiento/historico/corregir")
        or (request.method in ("POST", "PUT", "PATCH", "DELETE") and path.startswith("/api/corte-diario/temporadas"))
    ) and not is_planner_or_admin:
        return JSONResponse(status_code=403, content={"detail": "Acceso restringido a rol Planeador o Administrador"})
    if path.startswith("/api/parametrizacion/sedes") and not is_super_admin:
        return JSONResponse(status_code=403, content={"detail": "Solo Super Admin puede crear/administrar fincas globales"})
    if path.startswith("/api/campo/") and not is_admin:
        from app.core.auth import get_allowed_modules
        from app.core.database import unit_of_work as _uow_rbac
        mods = claims.get("modulos")
        if not isinstance(mods, list):
            with _uow_rbac("CH") as rbac_db:
                mods = get_allowed_modules(rol, db=rbac_db)
        mods_set = set(mods or [])
        has_movil_parent = "App Móvil / Captura en Campo (APK)" in mods_set
        has_granular_movil = any(m.startswith("App Móvil:") for m in mods_set)
        has_office_campo = bool(mods_set & {"Capacidad y Ocupación", "Curvas e Índices (Campo)"})

        def _allow_movil_sub(sub_mod: str) -> bool:
            if sub_mod in mods_set:
                return True
            return has_movil_parent and not has_granular_movil

        if path.startswith("/api/campo/captura-movil"):
            if request.method == "GET":
                if not (has_movil_parent or has_granular_movil):
                    return JSONResponse(status_code=403, content={"detail": "Permiso requerido: App Móvil / Captura en Campo (APK)"})
            elif not _allow_movil_sub("App Móvil: Camas Piloto"):
                return JSONResponse(status_code=403, content={"detail": "Permiso requerido: App Móvil: Camas Piloto"})
        elif not has_office_campo:
            if path.startswith("/api/campo/poscosecha") and not _allow_movil_sub("App Móvil: Poscosecha WF"):
                return JSONResponse(status_code=403, content={"detail": "Permiso requerido: App Móvil: Poscosecha WF"})
            if path.startswith("/api/campo/mipe/monitoreo") and not _allow_movil_sub("App Móvil: Alerta Fito"):
                return JSONResponse(status_code=403, content={"detail": "Permiso requerido: App Móvil: Alerta Fito"})
            if path.startswith("/api/campo/mipe") and not path.startswith("/api/campo/mipe/monitoreo") and not _allow_movil_sub("App Móvil: Órdenes MIPE"):
                return JSONResponse(status_code=403, content={"detail": "Permiso requerido: App Móvil: Órdenes MIPE"})

    from app.core.database import unit_of_work, set_active_sede_id, reset_active_sede_id
    from app.core.paths import normalize_sede_code
    from app.models.config_models import SedeConfig
    from app.models.models import Usuario

    raw_sede = request.headers.get("X-Sede-Id") or request.query_params.get("sede_id") or "CH"
    try:
        sede_req = normalize_sede_code(raw_sede)
    except ValueError:
        return JSONResponse(status_code=400, content={"detail": "Identificador de finca (X-Sede-Id) inválido"})

    if sede_req not in ("CH", "ALL") or not is_super_admin:
        with unit_of_work("CH") as cluster_db:
            if not is_super_admin:
                u = cluster_db.query(Usuario).filter(Usuario.username == claims.get("sub")).first()
                u_sede = str(getattr(u, "sede_codigo", "ALL") or "ALL").strip().upper() if u else "ALL"
                if u_sede != "ALL" and sede_req != u_sede:
                    return JSONResponse(status_code=403, content={"detail": f"Sin autorización para operar en la finca '{sede_req}'"})
            if sede_req not in ("CH", "ALL"):
                s_row = cluster_db.query(SedeConfig).filter(
                    SedeConfig.codigo == sede_req,
                    SedeConfig.activa == True,
                ).first()
                if not s_row:
                    return JSONResponse(status_code=404, content={"detail": f"Finca '{sede_req}' no registrada o inactiva"})

    from app.core.database import unit_of_work, set_active_sede_id, reset_active_sede_id
    from app.core.paths import normalize_sede_code
    from app.models.config_models import SedeConfig
    from app.models.models import Usuario

    raw_sede = request.headers.get("X-Sede-Id") or request.query_params.get("sede_id") or "CH"
    try:
        sede_req = normalize_sede_code(raw_sede)
    except ValueError:
        return JSONResponse(status_code=400, content={"detail": "Identificador de finca (X-Sede-Id) inválido"})

    if sede_req not in ("CH", "ALL") or not is_super_admin:
        with unit_of_work("CH") as cluster_db:
            if not is_super_admin:
                u = cluster_db.query(Usuario).filter(Usuario.username == claims.get("sub")).first()
                u_sede = str(getattr(u, "sede_codigo", "ALL") or "ALL").strip().upper() if u else "ALL"
                if u_sede != "ALL" and sede_req != u_sede:
                    return JSONResponse(status_code=403, content={"detail": f"Sin autorización para operar en la finca '{sede_req}'"})
            if sede_req not in ("CH", "ALL"):
                s_row = cluster_db.query(SedeConfig).filter(
                    SedeConfig.codigo == sede_req,
                    SedeConfig.activa == True,
                ).first()
                if not s_row:
                    return JSONResponse(status_code=404, content={"detail": f"Finca '{sede_req}' no registrada o inactiva"})

    tok_ctx = _CURRENT_ACTOR.set({"username": claims.get("sub"), "nombre": claims.get("nombre"), "rol": rol})
    tok_sede = set_active_sede_id("CH" if sede_req == "ALL" else sede_req)
    try:
        response = await call_next(request)
        if used_query_token:
            response.headers["Deprecation"] = "true"
            response.headers["X-Token-Deprecated"] = "Use Authorization: Bearer header instead of ?token= query parameter"
        return response
    finally:
        reset_active_sede_id(tok_sede)
        _CURRENT_ACTOR.reset(tok_ctx)


app.include_router(auth_router.router)
app.include_router(m01_m03_router.router)
app.include_router(capacidad_router.router)
app.include_router(enraizamiento_router.router)
app.include_router(pedido_mva_router.router)
app.include_router(corte_curvas_actas_router.router)
app.include_router(admin_router.router)
app.include_router(campo_router.router)

_DIST_BASE = Path(__file__).resolve().parent.parent / "frontend-angular" / "dist" / "frontend-angular"
_FRONTEND_DIST = (_DIST_BASE / "browser") if (_DIST_BASE / "browser" / "index.html").is_file() else _DIST_BASE

if (_FRONTEND_DIST / "index.html").is_file():
    _DIST_ROOT = _FRONTEND_DIST.resolve()

    @app.get("/{full_path:path}", include_in_schema=False)
    async def serve_spa(full_path: str):
        if full_path == "api" or full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not Found")
        if full_path:
            candidate = (_DIST_ROOT / full_path).resolve()
            if candidate.is_relative_to(_DIST_ROOT) and candidate.is_file():
                return FileResponse(candidate)
        return FileResponse(_DIST_ROOT / "index.html")
