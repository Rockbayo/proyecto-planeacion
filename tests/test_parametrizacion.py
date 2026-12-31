import json
import time
from unittest.mock import patch

from app.core.cache_manager import invalidate_all_sop_caches
from app.core.database import SessionLocal
from api.routers.admin_router import get_parametrizacion, get_public_brand

# SEC-AUTH-01b: la lista de usuarios de /api/parametrizacion exige un actor con alcance. Al invocar la
# función directamente (sin middleware) se simula un Super Admin para no recibir 403 por el actor
# por defecto ("Sistema"), que ya no se trata como ALL.
_ACTOR_SUPER = ("super", "Super", "Super Administrador")


def test_parametrizacion_integridad_resumen_y_cache():
    db = SessionLocal()
    try:
        invalidate_all_sop_caches()
        with patch("api.routers.admin_router._current_actor", return_value=_ACTOR_SUPER):
            res = get_parametrizacion(sede=None, db=db)
            json.dumps(res, allow_nan=False)

            assert "cultivos_resumen" in res
            assert "activos" in res["cultivos_resumen"] and "nombres" in res["cultivos_resumen"]
            assert "sede" in res and "gobernanza" in res

            t0 = time.perf_counter()
            res2 = get_parametrizacion(sede=None, db=db)
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            json.dumps(res2, allow_nan=False)
            assert elapsed_ms < 25.0

        brand = get_public_brand(db)
        json.dumps(brand, allow_nan=False)
        assert "nombre_comercial" in brand
    finally:
        invalidate_all_sop_caches()
        db.close()
