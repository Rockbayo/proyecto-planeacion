import json
import time

from app.core.cache_manager import invalidate_all_sop_caches
from app.core.database import SessionLocal
from api.routers.corte_curvas_actas_router import get_curvas


def test_curvas_integridad_pareto_y_cache():
    db = SessionLocal()
    try:
        invalidate_all_sop_caches()
        res = get_curvas(flor=None, q=None, sem_desde=None, sem_hasta=None, db=db)
        json.dumps(res, allow_nan=False)

        assert res["total_catalogo"] >= res["total_variedades"]
        assert "analisis" in res and "labores" in res and "perdidas" in res
        if res["perdidas"]["causas"]:
            assert "acum_pct" in res["perdidas"]["causas"][0]

        t0 = time.perf_counter()
        res2 = get_curvas(flor=None, q=None, sem_desde=None, sem_hasta=None, db=db)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        json.dumps(res2, allow_nan=False)
        assert elapsed_ms < 25.0
    finally:
        invalidate_all_sop_caches()
        db.close()
