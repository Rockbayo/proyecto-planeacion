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
        causas = res["perdidas"]["causas"]
        if causas:
            assert "acum_pct" in causas[0]
            acums = [float(c["acum_pct"]) for c in causas]
            assert all(acums[i] <= acums[i + 1] + 1e-6 for i in range(len(acums) - 1))
            assert 99.0 <= acums[-1] <= 100.5

        t0 = time.perf_counter()
        res2 = get_curvas(flor=None, q=None, sem_desde=None, sem_hasta=None, db=db)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        json.dumps(res2, allow_nan=False)
        assert elapsed_ms < 25.0

        # Prueba negativa: filtro sin coincidencias devuelve catálogo vacío y 0 ciclos sin NaN
        res_neg = get_curvas(flor="__INEXISTENTE__", q="__NO_MATCH__", sem_desde="209901", sem_hasta="209902", db=db)
        json.dumps(res_neg, allow_nan=False)
        assert len(res_neg.get("catalogo", [])) == 0
        assert res_neg["analisis"]["kpis"]["ciclos"] == 0
    finally:
        invalidate_all_sop_caches()
        db.close()
