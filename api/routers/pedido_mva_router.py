from fastapi import APIRouter
import logging
import threading
import time
from typing import Optional
from fastapi import Body, Depends, HTTPException, Query, Response
import pandas as pd
from sqlalchemy.orm import Session
from app.core.database import get_db

logger = logging.getLogger("sop.api")
from api.deps import _clean_val

router = APIRouter()

_MVA_RESUMEN_CACHE: dict[str, tuple[float, dict]] = {}
_MVA_CACHE_LOCK = threading.Lock()
_MVA_CACHE_TTL_SEC = 120.0


def limpiar_cache_mva() -> None:
    """Invalida el caché del resumen de Abastecimiento MVA."""
    with _MVA_CACHE_LOCK:
        _MVA_RESUMEN_CACHE.clear()


@router.get("/api/pedido-mva")
def get_pedido_mva(corte_base: Optional[str] = Query(None), db: Session = Depends(get_db)):
    from api.pedido_mva_service import get_pedido_mva_resumen
    from app.core.database import db_sede_key

    corte_clean = str(corte_base or "").strip()
    key = f"{db_sede_key(db)}:{corte_clean}"
    now = time.monotonic()
    with _MVA_CACHE_LOCK:
        hit = _MVA_RESUMEN_CACHE.get(key)
        if hit and (now - hit[0]) < _MVA_CACHE_TTL_SEC:
            return hit[1]

    payload = _clean_val(get_pedido_mva_resumen(db, corte_base=corte_clean))
    with _MVA_CACHE_LOCK:
        _MVA_RESUMEN_CACHE[key] = (time.monotonic(), payload)
    return payload


@router.post("/api/pedido-mva/mensual")
def post_pedido_mva_mensual(payload: dict = Body(default={}), db: Session = Depends(get_db)):
    from api.pedido_mva_service import calcular_pedido_mensual

    corte_base = str(payload.get("corte_base") or "")
    sem_ini = payload.get("sem_inicio_firme")
    return _clean_val(calcular_pedido_mensual(db, corte_base=corte_base, sem_inicio_firme=sem_ini))


@router.post("/api/pedido-mva/extemporaneo")
def post_pedido_mva_extemporaneo(payload: dict = Body(default={}), db: Session = Depends(get_db)):
    from api.pedido_mva_service import build_conciliacion, _read_cancelacion_sql, calcular_pedido_extemporaneo

    corte_base = str(payload.get("corte_base") or "")
    filtro_flor = str(payload.get("filtro_flor") or "Todas")
    res = calcular_pedido_extemporaneo(db, corte_base=corte_base, filtro_flor=filtro_flor)
    res["conciliacion"] = build_conciliacion(res["rows"], _read_cancelacion_sql(db))
    from app.core.cache_manager import invalidate_all_sop_caches
    invalidate_all_sop_caches()
    return _clean_val(res)


@router.post("/api/pedido-mva/cancelacion")
def post_pedido_mva_cancelacion(payload: dict = Body(default={}), db: Session = Depends(get_db)):
    from api.pedido_mva_service import build_conciliacion, _read_extemporaneo_sql, calcular_cancelaciones

    corte_base = str(payload.get("corte_base") or "")
    filtro_flor = str(payload.get("filtro_flor") or "Todas")
    preaviso = int(payload.get("preaviso_semanas") or 4)
    res = calcular_cancelaciones(db, corte_base=corte_base, filtro_flor=filtro_flor, preaviso_semanas=preaviso)
    res["conciliacion"] = build_conciliacion(_read_extemporaneo_sql(db), res["rows"])
    from app.core.cache_manager import invalidate_all_sop_caches
    invalidate_all_sop_caches()
    return _clean_val(res)


@router.get("/api/pedido-mva/erp-preview")
def get_pedido_mva_erp_preview(
    tipo: str = Query("extemporaneo"),
    corte_base: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    from api.pedido_mva_service import _load_plan_context, _read_cancelacion_sql, _read_extemporaneo_sql
    from app.services.pedido_domain import exportar_matriz_estandar_erp

    try:
        ctx = _load_plan_context(db, corte_base=corte_base or "")
        if tipo == "cancelacion":
            df = pd.DataFrame(_read_cancelacion_sql(db))
            _, df_mat = exportar_matriz_estandar_erp(
                df,
                col_semana="Semana_Cancelacion",
                col_valor="Esquejes_a_Cancelar",
                preservar_historico_master=False,
                semana_inicio=ctx["sem_siguiente"],
                semana_fin=ctx["sem_firme_default"],
                return_df=True,
            )
        else:
            df = pd.DataFrame(_read_extemporaneo_sql(db))
            _, df_mat = exportar_matriz_estandar_erp(
                df,
                col_semana="Semana_Pedido",
                col_valor="Esquejes",
                preservar_historico_master=False,
                semana_inicio=ctx["sem_siguiente"],
                semana_fin=ctx["sem_firme_default"],
                return_df=True,
            )
        return _clean_val({"columns": list(df_mat.columns), "rows": df_mat})
    except Exception as exc:
        logger.warning("Error generando preview ERP (%s): %s", tipo, exc)
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/api/pedido-mva/export")
def get_pedido_mva_export(
    tipo: str = Query("mensual"),
    corte_base: Optional[str] = Query(None),
    sem_inicio_firme: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    from api.pedido_mva_service import exportar_pedido_excel

    xlsx_bytes, fname = exportar_pedido_excel(db, tipo=tipo, corte_base=corte_base or "", sem_inicio_firme=sem_inicio_firme)
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={fname}"},
    )


