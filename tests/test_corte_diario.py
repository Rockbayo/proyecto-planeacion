import json
import time

from app.core.cache_manager import invalidate_all_sop_caches
from app.core.database import SessionLocal
from api.routers.corte_curvas_actas_router import get_corte_diario


def test_corte_diario_integridad_totales_y_cache():
    db = SessionLocal()
    try:
        invalidate_all_sop_caches()
        res = get_corte_diario(semana=None, modo="biologico", festivos=None, db=db)
        json.dumps(res, allow_nan=False)

        assert res["semana_target"]
        assert "totales_diario" in res
        assert "totales_temporadas" in res
        assert set(res["totales_temporadas"].keys()) == {"plan", "oferta", "diff", "cobertura"}

        t0 = time.perf_counter()
        res2 = get_corte_diario(semana=None, modo="biologico", festivos=None, db=db)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        json.dumps(res2, allow_nan=False)
        assert elapsed_ms < 25.0
    finally:
        invalidate_all_sop_caches()
        db.close()
