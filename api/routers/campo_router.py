"""Router HTTP de la Suite Autónoma de Campo: Mano de Obra (MO), MIPE/Aspersión y Captura Móvil."""
from fastapi import APIRouter, Body, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from api.deps import _clean_val, _current_actor
from app.core.cache_manager import invalidate_all_sop_caches
from app.core.database import get_active_sede_id, get_db
from app.services.auditoria_service import registrar_evento_auditoria
from app.services.campo_suite_service import (
    actualizar_estado_mipe,
    crear_orden_mipe,
    eliminar_mano_obra_campo,
    exportar_campo_suite_excel,
    guardar_mano_obra_campo,
    listar_capturas_movil,
    listar_mano_obra_campo,
    listar_mipe_campo,
    registrar_captura_movil,
)
from app.services.plano_poscosecha_service import (
    cerrar_siembra_plano_vivo,
    crear_siembra_plano_vivo,
    editar_siembra_plano_vivo,
    exportar_poscosecha_excel,
    listar_plano_vivo,
    listar_poscosecha_operativa,
    registrar_poscosecha_diaria,
)

router = APIRouter()


@router.get("/api/campo/export")
def get_campo_export(modulo: str = Query("movil"), db: Session = Depends(get_db)):
    xlsx_bytes, fname = exportar_campo_suite_excel(db, modulo=modulo, sede_id=get_active_sede_id())
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={fname}"},
    )


@router.get("/api/campo/mano-obra")
def get_campo_mano_obra(db: Session = Depends(get_db)):
    return _clean_val(listar_mano_obra_campo(db, sede_id=get_active_sede_id()))


@router.post("/api/campo/mano-obra")
def post_campo_mano_obra(payload: dict = Body(...), db: Session = Depends(get_db)):
    try:
        item_id = guardar_mano_obra_campo(db, payload, sede_id=get_active_sede_id())
        registrar_evento_auditoria(db, *_current_actor(), f"Registro MO campo ({payload.get('semana')} · {payload.get('labor')})")
        return _clean_val({"ok": True, "id": item_id})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


# ---------------------------------------------------------------------------
# Plano de Siembras Vivo (CRUD cama a cama) & Poscosecha Operativa
# ---------------------------------------------------------------------------

@router.get("/api/campo/plano-vivo")
def get_campo_plano_vivo(
    bloque: str = Query(""),
    q: str = Query(""),
    solo_activas: bool = Query(True),
    db: Session = Depends(get_db),
):
    return _clean_val(listar_plano_vivo(
        db,
        sede_id=get_active_sede_id(),
        bloque=bloque,
        q=q,
        solo_activas=solo_activas,
    ))


@router.post("/api/campo/plano-vivo")
def post_campo_plano_vivo(payload: dict = Body(...), db: Session = Depends(get_db)):
    try:
        sid = crear_siembra_plano_vivo(db, payload, sede_id=get_active_sede_id())
        invalidate_all_sop_caches()
        registrar_evento_auditoria(db, *_current_actor(), f"Alta siembra cama {payload.get('bloque')}-{payload.get('cama')} ({payload.get('variedad')})")
        return _clean_val({"ok": True, "id": sid})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.patch("/api/campo/plano-vivo/{siembra_id}")
def patch_campo_plano_vivo(siembra_id: int, payload: dict = Body(...), db: Session = Depends(get_db)):
    ok = editar_siembra_plano_vivo(db, siembra_id, payload)
    if not ok:
        raise HTTPException(status_code=404, detail="Siembra no encontrada")
    invalidate_all_sop_caches()
    registrar_evento_auditoria(db, *_current_actor(), f"Edición siembra #{siembra_id} (Plano Vivo)")
    return _clean_val({"ok": True})


@router.post("/api/campo/plano-vivo/{siembra_id}/cerrar")
def post_campo_plano_vivo_cerrar(siembra_id: int, db: Session = Depends(get_db)):
    ok = cerrar_siembra_plano_vivo(db, siembra_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Siembra no encontrada")
    invalidate_all_sop_caches()
    registrar_evento_auditoria(db, *_current_actor(), f"Erradicación/Cierre siembra #{siembra_id} (Plano Vivo)")
    return _clean_val({"ok": True})


@router.get("/api/campo/poscosecha")
def get_campo_poscosecha(db: Session = Depends(get_db)):
    return _clean_val(listar_poscosecha_operativa(db, sede_id=get_active_sede_id()))


@router.post("/api/campo/poscosecha")
def post_campo_poscosecha(payload: dict = Body(...), db: Session = Depends(get_db)):
    try:
        actor = _current_actor()
        rid = registrar_poscosecha_diaria(db, payload, sede_id=get_active_sede_id(), actor=actor[0])
        registrar_evento_auditoria(db, *actor, f"Poscosecha {payload.get('fecha')} · Bloque {payload.get('bloque')} ({payload.get('variedad')})")
        return _clean_val({"ok": True, "id": rid})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/api/campo/poscosecha/export")
def get_campo_poscosecha_export(db: Session = Depends(get_db)):
    xlsx_bytes, fname = exportar_poscosecha_excel(db, sede_id=get_active_sede_id())
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={fname}"},
    )


@router.delete("/api/campo/mano-obra/{item_id}")
def delete_campo_mano_obra(item_id: int, db: Session = Depends(get_db)):
    ok = eliminar_mano_obra_campo(db, item_id, sede_id=get_active_sede_id())
    if not ok:
        raise HTTPException(status_code=404, detail="Registro de MO no encontrado")
    return _clean_val({"ok": True})


@router.get("/api/campo/mipe")
def get_campo_mipe(db: Session = Depends(get_db)):
    return _clean_val(listar_mipe_campo(db, sede_id=get_active_sede_id()))


@router.post("/api/campo/mipe")
def post_campo_mipe(payload: dict = Body(...), db: Session = Depends(get_db)):
    try:
        orden_id = crear_orden_mipe(db, payload, sede_id=get_active_sede_id())
        registrar_evento_auditoria(db, *_current_actor(), f"Orden MIPE Bloque {payload.get('bloque')} ({payload.get('producto_ingrediente')})")
        return _clean_val({"ok": True, "id": orden_id})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


# ---------------------------------------------------------------------------
# Plano de Siembras Vivo (CRUD cama a cama) & Poscosecha Operativa
# ---------------------------------------------------------------------------

@router.get("/api/campo/plano-vivo")
def get_campo_plano_vivo(
    bloque: str = Query(""),
    q: str = Query(""),
    solo_activas: bool = Query(True),
    db: Session = Depends(get_db),
):
    return _clean_val(listar_plano_vivo(
        db,
        sede_id=get_active_sede_id(),
        bloque=bloque,
        q=q,
        solo_activas=solo_activas,
    ))


@router.post("/api/campo/plano-vivo")
def post_campo_plano_vivo(payload: dict = Body(...), db: Session = Depends(get_db)):
    try:
        sid = crear_siembra_plano_vivo(db, payload, sede_id=get_active_sede_id())
        invalidate_all_sop_caches()
        registrar_evento_auditoria(db, *_current_actor(), f"Alta siembra cama {payload.get('bloque')}-{payload.get('cama')} ({payload.get('variedad')})")
        return _clean_val({"ok": True, "id": sid})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.patch("/api/campo/plano-vivo/{siembra_id}")
def patch_campo_plano_vivo(siembra_id: int, payload: dict = Body(...), db: Session = Depends(get_db)):
    ok = editar_siembra_plano_vivo(db, siembra_id, payload)
    if not ok:
        raise HTTPException(status_code=404, detail="Siembra no encontrada")
    invalidate_all_sop_caches()
    registrar_evento_auditoria(db, *_current_actor(), f"Edición siembra #{siembra_id} (Plano Vivo)")
    return _clean_val({"ok": True})


@router.post("/api/campo/plano-vivo/{siembra_id}/cerrar")
def post_campo_plano_vivo_cerrar(siembra_id: int, db: Session = Depends(get_db)):
    ok = cerrar_siembra_plano_vivo(db, siembra_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Siembra no encontrada")
    invalidate_all_sop_caches()
    registrar_evento_auditoria(db, *_current_actor(), f"Erradicación/Cierre siembra #{siembra_id} (Plano Vivo)")
    return _clean_val({"ok": True})


@router.get("/api/campo/poscosecha")
def get_campo_poscosecha(db: Session = Depends(get_db)):
    return _clean_val(listar_poscosecha_operativa(db, sede_id=get_active_sede_id()))


@router.post("/api/campo/poscosecha")
def post_campo_poscosecha(payload: dict = Body(...), db: Session = Depends(get_db)):
    try:
        actor = _current_actor()
        rid = registrar_poscosecha_diaria(db, payload, sede_id=get_active_sede_id(), actor=actor[0])
        registrar_evento_auditoria(db, *actor, f"Poscosecha {payload.get('fecha')} · Bloque {payload.get('bloque')} ({payload.get('variedad')})")
        return _clean_val({"ok": True, "id": rid})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/api/campo/poscosecha/export")
def get_campo_poscosecha_export(db: Session = Depends(get_db)):
    xlsx_bytes, fname = exportar_poscosecha_excel(db, sede_id=get_active_sede_id())
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={fname}"},
    )


@router.patch("/api/campo/mipe/{orden_id}/estado")
def patch_campo_mipe_estado(orden_id: int, payload: dict = Body(...), db: Session = Depends(get_db)):
    try:
        ok = actualizar_estado_mipe(db, orden_id, str(payload.get("estado") or ""), sede_id=get_active_sede_id())
        if not ok:
            raise HTTPException(status_code=404, detail="Orden MIPE no encontrada")
        registrar_evento_auditoria(db, *_current_actor(), f"Estado MIPE #{orden_id} -> {payload.get('estado')}")
        return _clean_val({"ok": True})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


# ---------------------------------------------------------------------------
# Plano de Siembras Vivo (CRUD cama a cama) & Poscosecha Operativa
# ---------------------------------------------------------------------------

@router.get("/api/campo/plano-vivo")
def get_campo_plano_vivo(
    bloque: str = Query(""),
    q: str = Query(""),
    solo_activas: bool = Query(True),
    db: Session = Depends(get_db),
):
    return _clean_val(listar_plano_vivo(
        db,
        sede_id=get_active_sede_id(),
        bloque=bloque,
        q=q,
        solo_activas=solo_activas,
    ))


@router.post("/api/campo/plano-vivo")
def post_campo_plano_vivo(payload: dict = Body(...), db: Session = Depends(get_db)):
    try:
        sid = crear_siembra_plano_vivo(db, payload, sede_id=get_active_sede_id())
        invalidate_all_sop_caches()
        registrar_evento_auditoria(db, *_current_actor(), f"Alta siembra cama {payload.get('bloque')}-{payload.get('cama')} ({payload.get('variedad')})")
        return _clean_val({"ok": True, "id": sid})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.patch("/api/campo/plano-vivo/{siembra_id}")
def patch_campo_plano_vivo(siembra_id: int, payload: dict = Body(...), db: Session = Depends(get_db)):
    ok = editar_siembra_plano_vivo(db, siembra_id, payload)
    if not ok:
        raise HTTPException(status_code=404, detail="Siembra no encontrada")
    invalidate_all_sop_caches()
    registrar_evento_auditoria(db, *_current_actor(), f"Edición siembra #{siembra_id} (Plano Vivo)")
    return _clean_val({"ok": True})


@router.post("/api/campo/plano-vivo/{siembra_id}/cerrar")
def post_campo_plano_vivo_cerrar(siembra_id: int, db: Session = Depends(get_db)):
    ok = cerrar_siembra_plano_vivo(db, siembra_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Siembra no encontrada")
    invalidate_all_sop_caches()
    registrar_evento_auditoria(db, *_current_actor(), f"Erradicación/Cierre siembra #{siembra_id} (Plano Vivo)")
    return _clean_val({"ok": True})


@router.get("/api/campo/poscosecha")
def get_campo_poscosecha(db: Session = Depends(get_db)):
    return _clean_val(listar_poscosecha_operativa(db, sede_id=get_active_sede_id()))


@router.post("/api/campo/poscosecha")
def post_campo_poscosecha(payload: dict = Body(...), db: Session = Depends(get_db)):
    try:
        actor = _current_actor()
        rid = registrar_poscosecha_diaria(db, payload, sede_id=get_active_sede_id(), actor=actor[0])
        registrar_evento_auditoria(db, *actor, f"Poscosecha {payload.get('fecha')} · Bloque {payload.get('bloque')} ({payload.get('variedad')})")
        return _clean_val({"ok": True, "id": rid})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/api/campo/poscosecha/export")
def get_campo_poscosecha_export(db: Session = Depends(get_db)):
    xlsx_bytes, fname = exportar_poscosecha_excel(db, sede_id=get_active_sede_id())
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={fname}"},
    )


@router.get("/api/campo/captura-movil")
def get_campo_captura_movil(db: Session = Depends(get_db)):
    return _clean_val(listar_capturas_movil(db, sede_id=get_active_sede_id()))


@router.post("/api/campo/captura-movil")
def post_campo_captura_movil(payload: dict = Body(...), db: Session = Depends(get_db)):
    try:
        actor = _current_actor()
        cap_id = registrar_captura_movil(db, payload, sede_id=get_active_sede_id(), actor=actor[0])
        registrar_evento_auditoria(
            db,
            *actor,
            f"Captura móvil {payload.get('tipo', 'CORTE_DIARIO')} · Bloque {payload.get('bloque')} ({payload.get('variedad')})",
        )
        return _clean_val({"ok": True, "id": cap_id})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


# ---------------------------------------------------------------------------
# Plano de Siembras Vivo (CRUD cama a cama) & Poscosecha Operativa
# ---------------------------------------------------------------------------

@router.get("/api/campo/plano-vivo")
def get_campo_plano_vivo(
    bloque: str = Query(""),
    q: str = Query(""),
    solo_activas: bool = Query(True),
    db: Session = Depends(get_db),
):
    return _clean_val(listar_plano_vivo(
        db,
        sede_id=get_active_sede_id(),
        bloque=bloque,
        q=q,
        solo_activas=solo_activas,
    ))


@router.post("/api/campo/plano-vivo")
def post_campo_plano_vivo(payload: dict = Body(...), db: Session = Depends(get_db)):
    try:
        sid = crear_siembra_plano_vivo(db, payload, sede_id=get_active_sede_id())
        invalidate_all_sop_caches()
        registrar_evento_auditoria(db, *_current_actor(), f"Alta siembra cama {payload.get('bloque')}-{payload.get('cama')} ({payload.get('variedad')})")
        return _clean_val({"ok": True, "id": sid})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.patch("/api/campo/plano-vivo/{siembra_id}")
def patch_campo_plano_vivo(siembra_id: int, payload: dict = Body(...), db: Session = Depends(get_db)):
    ok = editar_siembra_plano_vivo(db, siembra_id, payload)
    if not ok:
        raise HTTPException(status_code=404, detail="Siembra no encontrada")
    invalidate_all_sop_caches()
    registrar_evento_auditoria(db, *_current_actor(), f"Edición siembra #{siembra_id} (Plano Vivo)")
    return _clean_val({"ok": True})


@router.post("/api/campo/plano-vivo/{siembra_id}/cerrar")
def post_campo_plano_vivo_cerrar(siembra_id: int, db: Session = Depends(get_db)):
    ok = cerrar_siembra_plano_vivo(db, siembra_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Siembra no encontrada")
    invalidate_all_sop_caches()
    registrar_evento_auditoria(db, *_current_actor(), f"Erradicación/Cierre siembra #{siembra_id} (Plano Vivo)")
    return _clean_val({"ok": True})


@router.get("/api/campo/poscosecha")
def get_campo_poscosecha(db: Session = Depends(get_db)):
    return _clean_val(listar_poscosecha_operativa(db, sede_id=get_active_sede_id()))


@router.post("/api/campo/poscosecha")
def post_campo_poscosecha(payload: dict = Body(...), db: Session = Depends(get_db)):
    try:
        actor = _current_actor()
        rid = registrar_poscosecha_diaria(db, payload, sede_id=get_active_sede_id(), actor=actor[0])
        registrar_evento_auditoria(db, *actor, f"Poscosecha {payload.get('fecha')} · Bloque {payload.get('bloque')} ({payload.get('variedad')})")
        return _clean_val({"ok": True, "id": rid})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/api/campo/poscosecha/export")
def get_campo_poscosecha_export(db: Session = Depends(get_db)):
    xlsx_bytes, fname = exportar_poscosecha_excel(db, sede_id=get_active_sede_id())
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={fname}"},
    )
