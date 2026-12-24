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
            from api.routers.capacidad_router import _obtener_capacidad_base

            with SessionLocal() as db:
                generar_forecast_3_tramos(db, horizonte_semanas=52)
                for fn in (
                    lambda: _obtener_dashboard_base(52, "CH", db),
                    lambda: _obtener_m03_base(db),
                    lambda: _obtener_m02_base("CH", db),
                    lambda: _obtener_capacidad_base(db),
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

_default_origins = "http://localhost:4200,http://127.0.0.1:4200,http://localhost:8000,http://127.0.0.1:8000"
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
    if path == "/api/parametrizacion/sedes" and not is_super_admin:
        return JSONResponse(status_code=403, content={"detail": "Solo Super Admin puede crear/administrar fincas globales"})

    tok_ctx = _CURRENT_ACTOR.set({"username": claims.get("sub"), "nombre": claims.get("nombre"), "rol": rol})
    try:
        response = await call_next(request)
        if used_query_token:
            response.headers["Deprecation"] = "true"
            response.headers["X-Token-Deprecated"] = "Use Authorization: Bearer header instead of ?token= query parameter"
        return response
    finally:
        _CURRENT_ACTOR.reset(tok_ctx)


app.include_router(auth_router.router)
app.include_router(m01_m03_router.router)
app.include_router(capacidad_router.router)
app.include_router(enraizamiento_router.router)
app.include_router(pedido_mva_router.router)
app.include_router(corte_curvas_actas_router.router)
app.include_router(admin_router.router)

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
