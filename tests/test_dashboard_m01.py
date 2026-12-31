import json
import time
from unittest.mock import patch

from app.core.cache_manager import invalidate_all_sop_caches
from app.core.database import SessionLocal
from api.routers.m01_m03_router import get_m01_dashboard

# El "año en curso" del dashboard sale de date.today() (via _semana_actual_num). Para que las
# aserciones de año/meta sean deterministas y no fallen al cambiar de año, se congela a una semana
# fija de 2026 (fecha controlada). No debilita nada: anio==2026, es_ytd y meta==265.0 siguen exactos.
_SEMANA_ACTUAL_FIJA_2026 = "202650"
_PATCH_ANIO = lambda: patch(
    "api.routers.m01_m03_router._semana_actual_num",
    return_value=_SEMANA_ACTUAL_FIJA_2026,
)


def test_dashboard_52w_integridad_json_y_semaforos():
    db = SessionLocal()
    try:
        with _PATCH_ANIO():
            res = get_m01_dashboard(52, "CH", None, None, especie_padre=None, db=db)
        # Cero NaN / Infinity en serialización JSON estricta
        json.dumps(res, allow_nan=False)

        assert res["sede_id"] == "CH"
        assert len(res["serie_semanal"]) == 52
        kpis = res["kpis"]
        assert "productividad_ytd" not in kpis
        assert kpis["status_presupuesto"] in {"optimal", "warning", "critical"}
        assert kpis["status_plan"] in {"optimal", "warning", "critical"}
        assert kpis["status_ocupacion"] in {"optimal", "warning", "critical"}
        assert kpis["umbral_cumplimiento_pct"] == 95.0

        prod = kpis["productividad_resumen"]
        assert prod["anio"] == "2026"
        assert prod["es_ytd"] is True
        assert prod["meta_anio_m2"] == 265.0
        assert prod["semanas"] > 0
        expected_status = (
            "optimal"
            if prod["brecha_m2"] >= 0
            else ("warning" if prod["avance_pct"] >= 95.0 else "critical")
        )
        assert prod["status"] == expected_status
    finally:
        db.close()


def test_dashboard_filtros_cascada_2027_y_temporada():
    db = SessionLocal()
    try:
        # Con año en curso fijado en 2026, pedir 2027 es un año futuro: es_ytd False y meta 267.0.
        # Blinda también este test de romperse cuando el reloj real llegue a 2027.
        with _PATCH_ANIO():
            r_2027 = get_m01_dashboard(55, "CH", "2027", None, especie_padre=None, db=db)
        json.dumps(r_2027, allow_nan=False)
        prod_27 = r_2027["kpis"]["productividad_resumen"]
        assert prod_27["anio"] == "2027"
        assert prod_27["es_ytd"] is False
        assert prod_27["meta_anio_m2"] == 267.0
        assert all(str(x["semana_num"]).startswith("2027") for x in r_2027["serie_semanal"])

        with _PATCH_ANIO():
            r_sv = get_m01_dashboard(52, "CH", None, "San Valentín", especie_padre=None, db=db)
        json.dumps(r_sv, allow_nan=False)
        assert len(r_sv["serie_semanal"]) > 0
        assert all(x["holiday"] == "San Valentín" for x in r_sv["serie_semanal"])
    finally:
        db.close()


def test_dashboard_cache_hit_e_invalidacion():
    db = SessionLocal()
    try:
        invalidate_all_sop_caches()
        with _PATCH_ANIO():
            _ = get_m01_dashboard(55, "CH", "2026", None, especie_padre=None, db=db)
            t0 = time.perf_counter()
            _ = get_m01_dashboard(55, "CH", "2027", None, especie_padre=None, db=db)
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
        assert elapsed_ms < 200.0
        invalidate_all_sop_caches()
    finally:
        db.close()
