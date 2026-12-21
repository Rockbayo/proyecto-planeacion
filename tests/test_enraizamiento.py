import json
import time

from app.core.cache_manager import invalidate_all_sop_caches
from app.core.database import SessionLocal
from api.routers.enraizamiento_router import (
    get_enraizamiento,
    get_enraizamiento_plano,
    get_enraizamiento_trasplante,
)


def test_enraizamiento_resumen_cache_e_integridad():
    db = SessionLocal()
    try:
        invalidate_all_sop_caches()
        res = get_enraizamiento(db)
        json.dumps(res, allow_nan=False)
        assert "kpis" in res

        t0 = time.perf_counter()
        res2 = get_enraizamiento(db)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        json.dumps(res2, allow_nan=False)
        assert elapsed_ms < 25.0
    finally:
        invalidate_all_sop_caches()
        db.close()


def test_enraizamiento_plano_y_semaforos():
    db = SessionLocal()
    try:
        plano = get_enraizamiento_plano(
            semana=None,
            op_fijos=None,
            op_refuerzo=None,
            op_aprendizaje=None,
            rend_fijo=None,
            rend_refuerzo=None,
            rend_aprendizaje=None,
            modo_plan="Normal (Según Plan Semanal)",
            factor_expansion=1.0,
            correr_variedades=True,
            base_capacidad="std_5200",
            recargar_inv=False,
            recargar_ejec=False,
            db=db,
        )
        json.dumps(plano, allow_nan=False)

        assert plano["constantes"]["esquejes_por_bandeja"] == 112
        assert plano["constantes"]["esquejes_por_cama"] == 5200
        assert plano["kpis_tab1"]["saldo_status"] in {"optimal", "critical"}
        assert plano["kpis_tab3"]["cumplimiento_status"] in {"optimal", "warning"}
        assert "plano_totales" in plano
        assert len(plano.get("catalogo_variedades", [])) > 10
        assert "Variedad" in plano["catalogo_variedades"][0] and "Flor" in plano["catalogo_variedades"][0]

        from app.services.enraizamiento_service import (
            generar_plano_enraizamiento_semanal,
            modular_esquejes_cama_completa,
        )
        p_gen = generar_plano_enraizamiento_semanal(
            db=db,
            semana_enraizamiento=plano["semana"],
            base_capacidad="std_5200",
        )
        for r in p_gen["df_plano_detallado"].to_dict("records"):
            esq_val = int(round(float(r.get("Esquejes") or 0)))
            assert esq_val % 5200 == 0, f"Esquejes no multiplo de 5200: {r.get('Variedad')}={esq_val}"

        for r in plano.get("inventario", []):
            req_val = int(round(float(r.get("Esquejes_Requeridos") or 0)))
            ef_val = int(round(float(r.get("Esquejes_Efectivos_Clavar") or 0)))
            assert req_val % 5200 == 0, f"Esquejes_Requeridos no multiplo de 5200: {r.get('Variedad')}={req_val}"
            assert ef_val % 5200 == 0, f"Esquejes_Efectivos_Clavar no multiplo de 5200: {r.get('Variedad')}={ef_val}"

        for r in plano.get("ejecucion", []):
            prog_val = int(round(float(r.get("Esquejes_Programados") or 0)))
            assert prog_val % 5200 == 0, f"Esquejes_Programados no multiplo de 5200: {r.get('Variedad')}={prog_val}"

        assert modular_esquejes_cama_completa(4600, 5200, min_camas=1) == 5200
        assert modular_esquejes_cama_completa(11668, 5200) == 10400
        assert modular_esquejes_cama_completa(16631, 5200) == 15600

        tr = get_enraizamiento_trasplante(semana=plano["semana"], db=db)
        json.dumps(tr, allow_nan=False)
    finally:
        invalidate_all_sop_caches()
        db.close()
