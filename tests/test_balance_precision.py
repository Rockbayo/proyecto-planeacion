import json
import time

from app.core.cache_manager import invalidate_all_sop_caches
from app.core.database import SessionLocal
from api.routers.m01_m03_router import (
    get_m02_plano_piloto,
    get_m02_precision,
    get_m03_balance,
    get_m03_brechas,
)


def test_m03_balance_y_brechas_integridad_y_cache():
    db = SessionLocal()
    try:
        invalidate_all_sop_caches()
        bal = get_m03_balance(52, None, None, db)
        json.dumps(bal, allow_nan=False)
        assert bal["horizonte"] == 52
        assert len(bal["serie_semanal"]) == 52
        assert "color_ibcs" in bal["serie_semanal"][0]

        t0 = time.perf_counter()
        br = get_m03_brechas(14, None, None, "Consolidado", "Todas", "Todos", "flor", db)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        json.dumps(br, allow_nan=False)
        assert elapsed_ms < 250.0
        assert "totales" in br
        assert br["totales"]["status"] in {"optimal", "warning", "critical"}
        if br["rows"]:
            assert br["rows"][0]["status"] in {"optimal", "warning", "critical"}

        # Prueba negativa: flor inexistente retorna filas vacías sin NaN
        br_neg = get_m03_brechas(14, None, None, "Consolidado", "__INEXISTENTE__", "Todos", "flor", db)
        json.dumps(br_neg, allow_nan=False)
        assert br_neg["rows"] == []
    finally:
        invalidate_all_sop_caches()
        db.close()


def test_m02_precision_integridad_y_cache():
    db = SessionLocal()
    try:
        invalidate_all_sop_caches()
        p_all = get_m02_precision("CH", None, db)
        json.dumps(p_all, allow_nan=False)
        assert p_all["pulso_estado"] in {"Adelantada", "Atrasada", "En Tiempo"}
        assert p_all["status_wape"] in {"optimal", "warning"}
        assert isinstance(p_all["flores_disponibles"], list)
        assert isinstance(p_all["wape_tabla"], list) and len(p_all["wape_tabla"]) >= 1
        assert all(row["status"] in {"optimal", "warning"} for row in p_all["wape_tabla"])
        assert "prioritarias" in p_all["foco_resumen"] and "estables" in p_all["foco_resumen"]

        plano = get_m02_plano_piloto(True, False, 0, None, db)
        json.dumps(plano, allow_nan=False)
        assert "items" in plano

        t0 = time.perf_counter()
        p_flor = get_m02_precision("CH", p_all["flores_disponibles"][0] if p_all["flores_disponibles"] else None, db)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        json.dumps(p_flor, allow_nan=False)
        assert elapsed_ms < 250.0
    finally:
        invalidate_all_sop_caches()
        db.close()
