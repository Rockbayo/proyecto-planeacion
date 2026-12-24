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
        tt = res["totales_temporadas"]
        assert int(tt["diff"]) == int(tt["oferta"]) - int(tt["plan"])

        t0 = time.perf_counter()
        res2 = get_corte_diario(semana=None, modo="biologico", festivos=None, db=db)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        json.dumps(res2, allow_nan=False)
        assert elapsed_ms < 25.0

        # Prueba negativa: semana fuera de horizonte devuelve JSON válido sin NaN
        res_neg = get_corte_diario(semana="S209999", modo="biologico", festivos=None, db=db)
        json.dumps(res_neg, allow_nan=False)
        assert "semana_target" in res_neg
    finally:
        invalidate_all_sop_caches()
        db.close()
