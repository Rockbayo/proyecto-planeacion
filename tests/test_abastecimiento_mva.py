import json
import time

from app.core.cache_manager import invalidate_all_sop_caches
from app.core.database import SessionLocal
from api.routers.pedido_mva_router import (
    get_pedido_mva,
    post_pedido_mva_cancelacion,
    post_pedido_mva_extemporaneo,
    post_pedido_mva_mensual,
)


def test_mva_resumen_cache_e_integridad():
    db = SessionLocal()
    try:
        invalidate_all_sop_caches()
        res = get_pedido_mva(None, db)
        json.dumps(res, allow_nan=False)
        assert "kpis" in res
        assert "flores_disponibles" in res

        t0 = time.perf_counter()
        res2 = get_pedido_mva(None, db)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        json.dumps(res2, allow_nan=False)
        assert elapsed_ms < 25.0
    finally:
        invalidate_all_sop_caches()
        db.close()


def test_mva_mensual_extemporaneo_y_cancelacion():
    db = SessionLocal()
    try:
        m = post_pedido_mva_mensual({}, db)
        json.dumps(m, allow_nan=False)
        assert "kpis" in m
        assert int(m["kpis"].get("total_esquejes", 0)) >= 0

        ext = post_pedido_mva_extemporaneo({"filtro_flor": "Todas"}, db)
        json.dumps(ext, allow_nan=False)
        assert "rows" in ext and "conciliacion" in ext

        canc = post_pedido_mva_cancelacion({"filtro_flor": "Todas", "preaviso_semanas": 4}, db)
        json.dumps(canc, allow_nan=False)
        assert "rows" in canc and "conciliacion" in canc
        ck = canc["conciliacion"].get("kpis", {})
        if ck:
            assert int(ck["net_esq"]) == int(ck["ext_esq"]) - int(ck["canc_esq"])

        # Prueba negativa: corte inexistente no debe romper ni emitir NaN
        neg = get_pedido_mva("S209999", db)
        json.dumps(neg, allow_nan=False)
        assert "kpis" in neg
    finally:
        invalidate_all_sop_caches()
        db.close()
