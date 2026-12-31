import json
import time
from unittest.mock import patch

from app.core.cache_manager import invalidate_all_sop_caches
from app.core.database import SessionLocal
from api.routers.admin_router import get_usuarios_rbac

# SEC-AUTH-01b: el CRUD de usuarios exige un actor con alcance. Al invocar la función directamente
# (sin middleware) se simula un Super Admin; el actor por defecto ("Sistema") ya no se asume ALL.
_ACTOR_SUPER = ("super", "Super", "Super Administrador")


def test_usuarios_rbac_kpis_y_cache():
    db = SessionLocal()
    try:
        invalidate_all_sop_caches()
        with patch("api.routers.admin_router._current_actor", return_value=_ACTOR_SUPER):
            res = get_usuarios_rbac(db)
            json.dumps(res, allow_nan=False)

            assert "kpis" in res
            assert res["kpis"]["total_cuentas"] == len(res["usuarios"])
            assert res["kpis"]["cuentas_activas"] <= res["kpis"]["total_cuentas"]
            assert res["kpis"]["roles_count"] == len(res["roles"])
            assert "roles_asignables" in res

            t0 = time.perf_counter()
            res2 = get_usuarios_rbac(db)
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            json.dumps(res2, allow_nan=False)
            assert elapsed_ms < 25.0

            # Prueba negativa: actualizar usuario inexistente debe lanzar 404
            from fastapi import HTTPException
            from api.routers.admin_router import patch_parametrizacion_usuario
            not_found = False
            try:
                patch_parametrizacion_usuario(999999, {"activo": False}, db=db)
            except HTTPException as exc:
                not_found = exc.status_code == 404
            assert not_found is True
    finally:
        invalidate_all_sop_caches()
        db.close()
