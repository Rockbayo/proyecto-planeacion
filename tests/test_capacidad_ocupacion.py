import json
import time

from app.core.cache_manager import invalidate_all_sop_caches
from app.core.database import SessionLocal
from api.routers.capacidad_router import (
    get_capacidad_bloque07,
    get_capacidad_cedulas,
    get_capacidad_ocupacion,
)


def test_capacidad_ocupacion_integridad_semaforo_y_cache():
    db = SessionLocal()
    try:
        invalidate_all_sop_caches()
        res = get_capacidad_ocupacion(None, db)
        json.dumps(res, allow_nan=False)

        assert res["semana_actual"].startswith("S")
        assert res["ocupacion_fisica"]["status_ocupacion"] in {"optimal", "warning", "critical"}
        assert "censo_totales" in res
        assert res["censo_totales"]["capacidad"] > 0
        assert res["rotacion"]["duracion_media_sem"] > 0
        # Baja parcial en S202648: bajas programadas = ejecutadas (inactivas) + pendientes por ciclo
        # (sembradas, siguen activas hasta erradicar). Se validan las RELACIONES por semana_baja/activa,
        # no totales fijos ni qué camas son, para que sigan pasando cuando se erradiquen las pendientes.
        rm = res["resumen_maestro"]
        assert rm["bajas_programadas"] == 48
        assert rm["post_transicion"] == 1128
        assert rm["bajas_programadas"] == rm["bajas_ejecutadas"] + rm["bajas_pendientes_por_ciclo"]
        assert rm["total_activas"] == rm["post_transicion"] + rm["bajas_pendientes_por_ciclo"]
        occ_f = res["ocupacion_fisica"]
        expected_pct = round((float(occ_f["camas_comerciales_ocupadas"]) / float(occ_f["capacidad_camas"])) * 100.0, 1)
        assert occ_f["ocupacion_pct"] == expected_pct

        t0 = time.perf_counter()
        res_blq = get_capacidad_ocupacion("01", db)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        json.dumps(res_blq, allow_nan=False)
        assert elapsed_ms < 500.0

        # Prueba negativa: bloque inexistente no debe romper y devuelve catálogo vacío
        res_neg = get_capacidad_ocupacion("99", db)
        json.dumps(res_neg, allow_nan=False)
        assert len(res_neg.get("catalogo_camas", [])) == 0
    finally:
        invalidate_all_sop_caches()
        db.close()


def test_capacidad_cedulas_y_bloque07():
    db = SessionLocal()
    try:
        invalidate_all_sop_caches()
        ced = get_capacidad_cedulas(None, None, None, None, None, True, db)
        json.dumps(ced, allow_nan=False)
        assert "totales" in ced
        assert ced["totales"]["lotes"] == ced["total"]

        t0 = time.perf_counter()
        ced2 = get_capacidad_cedulas(None, None, None, None, None, False, db)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        json.dumps(ced2, allow_nan=False)
        assert elapsed_ms < 500.0

        b07 = get_capacidad_bloque07(db)
        json.dumps(b07, allow_nan=False)
        assert b07["total_camas"] == 8
    finally:
        invalidate_all_sop_caches()
        db.close()
