import json
import time

from app.core.cache_manager import invalidate_all_sop_caches
from app.core.database import SessionLocal
from api.routers.corte_curvas_actas_router import get_actas


def test_actas_integridad_sv_y_cache():
    db = SessionLocal()
    try:
        invalidate_all_sop_caches()
        res = get_actas(db)
        json.dumps(res, allow_nan=False)

        assert "sv_semanas" in res and isinstance(res["sv_semanas"], list)
        assert "kpis" in res and "mva" in res
        assert res["mva"]["kpis"]["desbalances"] >= 0

        t0 = time.perf_counter()
        res2 = get_actas(db)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        json.dumps(res2, allow_nan=False)
        assert elapsed_ms < 25.0
    finally:
        invalidate_all_sop_caches()
        db.close()
