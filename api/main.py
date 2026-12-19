"""
Capa delgada REST API (FastAPI) para el frontend Angular Planning S&OP.
REGLA INVIOLABLE: 0 logica de negocio duplicada, 0 SQL directo.
Cada endpoint delega 100% a app/services/* y serializa los resultados a JSON.
"""
import logging
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse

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

app = FastAPI(
    title="Planning S&OP API",
    description="Capa REST delegada 100% a app/services/ sin alterar logica Fase 4.0.",
    version="4.0.0",
)

app.add_middleware(GZipMiddleware, minimum_size=1000)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:4200", "http://127.0.0.1:4200"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def _warmup_forecast_cache():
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
    token = auth_hdr[7:].strip() if auth_hdr.startswith("Bearer ") else (request.query_params.get("token") or "")
    claims = decode_access_token(token)
    if not claims:
        return JSONResponse(status_code=401, content={"detail": "Sesión no autenticada o expirada"})
    if not verify_active_session_jti(str(claims.get("sub") or ""), str(claims.get("jti") or "")):
        return JSONResponse(status_code=401, content={"detail": "Sesión cerrada porque iniciaste sesión en otro equipo"})

    rol = str(claims.get("rol") or "")
    rol_low = rol.lower().strip()
    is_super_admin = rol_low in ("super admin", "superadmin", "super administrador")
    is_admin = is_super_admin or rol_low in ("admin", "administrador", "administrator", "root")
    if (path.startswith("/api/usuarios") or path.startswith("/api/parametrizacion/usuarios") or path == "/api/parametrizacion/backup") and not is_admin:
        return JSONResponse(status_code=403, content={"detail": "Acceso restringido a rol Administrador"})
    if path == "/api/parametrizacion/sedes" and not is_super_admin:
        return JSONResponse(status_code=403, content={"detail": "Solo Super Admin puede crear/administrar fincas globales"})

    tok_ctx = _CURRENT_ACTOR.set({"username": claims.get("sub"), "nombre": claims.get("nombre"), "rol": rol})
    try:
        return await call_next(request)
    finally:
        _CURRENT_ACTOR.reset(tok_ctx)


app.include_router(auth_router.router)
app.include_router(m01_m03_router.router)
app.include_router(capacidad_router.router)
app.include_router(enraizamiento_router.router)
app.include_router(pedido_mva_router.router)
app.include_router(corte_curvas_actas_router.router)
app.include_router(admin_router.router)
