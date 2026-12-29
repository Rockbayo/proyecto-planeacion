"""Router HTTP de Capacidad, Ocupación, Cédulas de Cama y Bloque 07."""
from typing import Optional

from fastapi import APIRouter, Body, Depends, File, HTTPException, Query, Response, UploadFile
from sqlalchemy.orm import Session

from api.deps import _clean_val, _current_actor
from app.core.cache_manager import invalidate_all_sop_caches
from app.core.database import get_db
from app.services.capacidad_service import (
    filtrar_cedulas,
    finalizar_siembra_bloque07,
    obtener_catalogo_capacidad,
    obtener_cedulas_vista,
    obtener_estado_bloque07,
    registrar_siembra_bloque07,
    validar_y_persistir_siembra_upload,
)
from app.services.ocupacion_service import actualizar_cama_maestro, marcar_nave_baja_maestro

router = APIRouter()


@router.get("/api/capacidad/ocupacion")
def get_capacidad_ocupacion(
    bloque: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    return _clean_val(obtener_catalogo_capacidad(db, bloque=bloque))


@router.post("/api/capacidad/cama/estado")
def post_capacidad_cama_estado(payload: dict = Body(...), db: Session = Depends(get_db)):
    cama_ref = str(payload.get("cama_id") or payload.get("id") or "").strip()
    activa = bool(payload.get("activa", True))
    semana_baja = str(payload.get("semana_baja", "") or "")
    if not cama_ref:
        raise HTTPException(status_code=400, detail="cama_id es requerido")
    res = actualizar_cama_maestro(db, cama_pk=cama_ref, activa=1 if activa else 0, semana_baja=semana_baja)
    if res.get("status") == "error":
        raise HTTPException(status_code=404, detail=res.get("message") or "Cama no encontrada")
    invalidate_all_sop_caches()
    return _clean_val({"ok": True, "resultado": res})


@router.post("/api/capacidad/nave/baja")
def post_capacidad_nave_baja(payload: dict = Body(...), db: Session = Depends(get_db)):
    bloque = str(payload.get("bloque", "")).strip()
    nave = str(payload.get("nave", "")).strip()
    semana_baja = str(payload.get("semana_baja", "") or "").strip() or None
    activa = int(payload.get("activa", 0))
    if not bloque or not nave:
        raise HTTPException(status_code=400, detail="bloque y nave son requeridos")
    res = marcar_nave_baja_maestro(db, bloque=bloque, nave=nave, semana_baja=semana_baja, activa=activa)
    if res.get("status") == "error":
        raise HTTPException(status_code=409, detail=res.get("message") or "No se pudo dar de baja la nave.")
    invalidate_all_sop_caches()
    return _clean_val({"ok": True, "resultado": res})


@router.get("/api/capacidad/cedulas")
def get_capacidad_cedulas(
    bloque: Optional[str] = Query(None),
    variedad: Optional[str] = Query(None),
    q: Optional[str] = Query(None),
    fecha_desde: Optional[str] = Query(None),
    fecha_hasta: Optional[str] = Query(None),
    reciente_default: bool = Query(False),
    db: Session = Depends(get_db),
):
    return _clean_val(
        obtener_cedulas_vista(
            db,
            bloque=bloque,
            variedad=variedad,
            q=q,
            fecha_desde=fecha_desde,
            fecha_hasta=fecha_hasta,
            reciente_default=reciente_default,
        )
    )


@router.post("/api/capacidad/cedulas/pdf")
def post_capacidad_cedulas_pdf(
    payload: dict = Body(default={}),
    db: Session = Depends(get_db),
):
    from app.services.cedula_service import generar_pdf_cedulas_rollo

    filtradas = filtrar_cedulas(
        db,
        bloque=payload.get("bloque") or None,
        variedad=payload.get("variedad") or None,
        q=payload.get("q") or None,
        fecha_desde=payload.get("fecha_desde") or None,
        fecha_hasta=payload.get("fecha_hasta") or None,
    )
    if not filtradas:
        raise HTTPException(status_code=400, detail="No hay cédulas para los filtros seleccionados.")
    ancho_mm = float(payload.get("ancho_mm", 95.0) or 95.0)
    alto_mm = float(payload.get("alto_mm", 55.0) or 55.0)
    pdf_bytes = generar_pdf_cedulas_rollo(filtradas, ancho_mm=ancho_mm, alto_mm=alto_mm)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": "attachment; filename=Cedulas_Camas.pdf"},
    )


@router.post("/api/capacidad/cedulas/excel")
def post_capacidad_cedulas_excel(
    payload: dict = Body(default={}),
    db: Session = Depends(get_db),
):
    from app.services.cedula_service import generar_excel_cedulas

    filtradas = filtrar_cedulas(
        db,
        bloque=payload.get("bloque"),
        variedad=payload.get("variedad"),
        q=payload.get("q"),
        fecha_desde=payload.get("fecha_desde"),
        fecha_hasta=payload.get("fecha_hasta"),
    )
    xlsx_bytes = generar_excel_cedulas(filtradas)
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=Cedulas_Camas_9.5x5.5cm.xlsx"},
    )


@router.post("/api/capacidad/siembra/upload")
async def post_capacidad_siembra_upload(file: UploadFile = File(...)):
    from app.core.upload_validator import validar_y_leer_upload

    content = await validar_y_leer_upload(file, (".xlsx", ".xls"))
    try:
        res = validar_y_persistir_siembra_upload(file.filename or "siembra_activa.xlsx", content)
        invalidate_all_sop_caches()
        return _clean_val({"ok": True, "archivo": file.filename, **(res or {})})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/api/capacidad/bloque07")
def get_capacidad_bloque07(db: Session = Depends(get_db)):
    return _clean_val(obtener_estado_bloque07(db))


@router.post("/api/capacidad/bloque07/registrar")
def post_capacidad_bloque07_registrar(payload: dict = Body(...), db: Session = Depends(get_db)):
    try:
        siembra_id = registrar_siembra_bloque07(db, payload, _current_actor())
        invalidate_all_sop_caches()
        return _clean_val({"ok": True, "siembra_id": siembra_id})
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/api/capacidad/bloque07/finalizar")
def post_capacidad_bloque07_finalizar(payload: dict = Body(...), db: Session = Depends(get_db)):
    siembra_id = int(payload.get("siembra_id") or 0)
    try:
        fin_id = finalizar_siembra_bloque07(db, siembra_id, _current_actor())
        invalidate_all_sop_caches()
        return _clean_val({"ok": True, "siembra_id": fin_id})
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
