"""Router HTTP de la Suite Autónoma de Campo, Plano de Siembras Vivo y Poscosecha Operativa."""
from typing import Optional
from fastapi import APIRouter, Body, Depends, File, HTTPException, Query, Response, UploadFile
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
from app.services.piloto_service import (
    crear_ciclo_piloto_movil,
    editar_ciclo_piloto_movil,
    eliminar_ciclo_piloto_movil,
    eliminar_perdida_ciclo_movil,
    finalizar_ciclo_piloto_movil,
    listar_ciclos_piloto_movil,
    registrar_corte_ciclo_movil,
    registrar_perdida_ciclo_movil,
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
from app.services.mipe_pro_service import (
    crear_mezcla_tanque_mipe,
    eliminar_producto_catalogo,
    exportar_almacen_mipe_excel,
    generar_orden_almacen_mipe,
    guardar_producto_catalogo,
    importar_catalogo_archivo,
    importar_rotacion_excel,
    listar_catalogo_mipe,
    listar_monitoreo_mipe,
    listar_rotacion_mipe,
    listar_tanques_mipe,
    registrar_monitoreo_mipe,
    sugerir_rotacion_lru,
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
# Gestión Operativa de Ciclos Piloto (/movil & APK)
# ---------------------------------------------------------------------------

@router.get("/api/campo/piloto/ciclos")
def get_campo_piloto_ciclos(
    estado: str = Query("Activo"),
    q: str = Query(""),
    origen: str = Query(""),
    db: Session = Depends(get_db),
):
    return _clean_val(listar_ciclos_piloto_movil(db, sede_id=get_active_sede_id(), estado=estado, q=q, origen=origen))


@router.post("/api/campo/piloto/ciclos")
def post_campo_piloto_ciclo(payload: dict = Body(...), db: Session = Depends(get_db)):
    try:
        ciclo = crear_ciclo_piloto_movil(db, payload, sede_id=get_active_sede_id())
        registrar_evento_auditoria(db, *_current_actor(), f"Nuevo ciclo piloto B{ciclo['bloque']} C{ciclo['cama']} ({ciclo['variedad']})")
        return _clean_val({"ok": True, "ciclo": ciclo})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.patch("/api/campo/piloto/ciclos/{ciclo_id}")
def patch_campo_piloto_ciclo(ciclo_id: int, payload: dict = Body(...), db: Session = Depends(get_db)):
    try:
        ciclo = editar_ciclo_piloto_movil(db, ciclo_id, payload, sede_id=get_active_sede_id())
        if ciclo is None:
            raise HTTPException(status_code=404, detail="Ciclo piloto no encontrado")
        registrar_evento_auditoria(db, *_current_actor(), f"Edición ciclo piloto #{ciclo_id} ({ciclo['variedad']})")
        return _clean_val({"ok": True, "ciclo": ciclo})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/api/campo/piloto/ciclos/{ciclo_id}/finalizar")
def post_campo_piloto_finalizar(ciclo_id: int, db: Session = Depends(get_db)):
    ciclo = finalizar_ciclo_piloto_movil(db, ciclo_id, sede_id=get_active_sede_id())
    if ciclo is None:
        raise HTTPException(status_code=404, detail="Ciclo piloto no encontrado")
    registrar_evento_auditoria(db, *_current_actor(), f"Finalizó ciclo piloto #{ciclo_id} ({ciclo['variedad']})")
    return _clean_val({"ok": True, "ciclo": ciclo})


@router.delete("/api/campo/piloto/ciclos/{ciclo_id}")
def delete_campo_piloto_ciclo(ciclo_id: int, db: Session = Depends(get_db)):
    ok = eliminar_ciclo_piloto_movil(db, ciclo_id, sede_id=get_active_sede_id())
    if not ok:
        raise HTTPException(status_code=404, detail="Ciclo piloto no encontrado")
    registrar_evento_auditoria(db, *_current_actor(), f"Eliminó ciclo piloto #{ciclo_id} en cascada")
    return _clean_val({"ok": True})


@router.post("/api/campo/piloto/ciclos/{ciclo_id}/cortes")
def post_campo_piloto_corte(ciclo_id: int, payload: dict = Body(...), db: Session = Depends(get_db)):
    try:
        ciclo = registrar_corte_ciclo_movil(db, ciclo_id, payload, sede_id=get_active_sede_id())
        if ciclo is None:
            raise HTTPException(status_code=404, detail="Ciclo piloto no encontrado")
        registrar_evento_auditoria(db, *_current_actor(), f"Corte #{payload.get('numero_corte')} ciclo piloto #{ciclo_id}")
        return _clean_val({"ok": True, "ciclo": ciclo})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/api/campo/piloto/ciclos/{ciclo_id}/perdidas")
def post_campo_piloto_perdida(ciclo_id: int, payload: dict = Body(...), db: Session = Depends(get_db)):
    try:
        ciclo = registrar_perdida_ciclo_movil(db, ciclo_id, payload, sede_id=get_active_sede_id())
        if ciclo is None:
            raise HTTPException(status_code=404, detail="Ciclo piloto no encontrado")
        registrar_evento_auditoria(db, *_current_actor(), f"Pérdida '{payload.get('causal')}' ciclo piloto #{ciclo_id}")
        return _clean_val({"ok": True, "ciclo": ciclo})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.delete("/api/campo/piloto/ciclos/{ciclo_id}/perdidas")
def delete_campo_piloto_perdida(ciclo_id: int, causal: str = Query(...), db: Session = Depends(get_db)):
    ciclo = eliminar_perdida_ciclo_movil(db, ciclo_id, causal, sede_id=get_active_sede_id())
    if ciclo is None:
        raise HTTPException(status_code=404, detail="Ciclo piloto no encontrado")
    return _clean_val({"ok": True, "ciclo": ciclo})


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


# ---------------------------------------------------------------------------
# MIPE Pro: Catálogo ICA, Matriz de Rotación, LRU, Monitoreo, Tanques, Almacén
# ---------------------------------------------------------------------------

@router.get("/api/campo/mipe/catalogo")
def get_campo_mipe_catalogo(q: str = Query(""), tipo: str = Query(""), db: Session = Depends(get_db)):
    return _clean_val(listar_catalogo_mipe(db, sede_id=get_active_sede_id(), q=q, tipo=tipo))


@router.post("/api/campo/mipe/catalogo")
def post_campo_mipe_catalogo(payload: dict = Body(...), db: Session = Depends(get_db)):
    try:
        pid = guardar_producto_catalogo(db, payload, sede_id=get_active_sede_id())
        return _clean_val({"ok": True, "id": pid})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.delete("/api/campo/mipe/catalogo/{prod_id}")
def delete_campo_mipe_catalogo(prod_id: int, db: Session = Depends(get_db)):
    if not eliminar_producto_catalogo(db, prod_id, sede_id=get_active_sede_id()):
        raise HTTPException(status_code=404, detail="Producto no encontrado")
    return _clean_val({"ok": True})


@router.post("/api/campo/mipe/catalogo/importar")
async def post_campo_mipe_catalogo_importar(file: UploadFile = File(...), db: Session = Depends(get_db)):
    from app.core.upload_validator import validar_y_leer_upload

    content = await validar_y_leer_upload(file, (".xlsx", ".xls", ".json"))
    try:
        res = importar_catalogo_archivo(db, file.filename or "catalogo.xlsx", content, sede_id=get_active_sede_id())
        registrar_evento_auditoria(db, *_current_actor(), f"Importación catálogo MIPE ({res.get('importados')} productos)")
        return _clean_val(res)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/api/campo/mipe/rotacion")
def get_campo_mipe_rotacion(
    blanco: str = Query(""),
    semana_cultivo: Optional[int] = Query(None),
    db: Session = Depends(get_db),
):
    return _clean_val(listar_rotacion_mipe(db, sede_id=get_active_sede_id(), blanco=blanco, semana_cultivo=semana_cultivo))


@router.post("/api/campo/mipe/rotacion/importar")
async def post_campo_mipe_rotacion_importar(file: UploadFile = File(...), db: Session = Depends(get_db)):
    from app.core.upload_validator import validar_y_leer_upload

    content = await validar_y_leer_upload(file, (".xlsx", ".xls"))
    try:
        res = importar_rotacion_excel(db, content, sede_id=get_active_sede_id())
        registrar_evento_auditoria(db, *_current_actor(), f"Importación matriz rotación MIPE ({res.get('importados')} reglas)")
        return _clean_val(res)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/api/campo/mipe/sugerir")
def get_campo_mipe_sugerir(
    bloque: str = Query("01"),
    edad_sem: Optional[int] = Query(None),
    blanco: str = Query(""),
    frac_check: str = Query(""),
    db: Session = Depends(get_db),
):
    return _clean_val(sugerir_rotacion_lru(
        db, sede_id=get_active_sede_id(), bloque=bloque, edad_sem=edad_sem, blanco=blanco, frac_check=frac_check,
    ))


@router.get("/api/campo/mipe/monitoreo")
def get_campo_mipe_monitoreo(db: Session = Depends(get_db)):
    return _clean_val(listar_monitoreo_mipe(db, sede_id=get_active_sede_id()))


@router.post("/api/campo/mipe/monitoreo")
def post_campo_mipe_monitoreo(payload: dict = Body(...), db: Session = Depends(get_db)):
    try:
        actor = _current_actor()
        rid = registrar_monitoreo_mipe(db, payload, sede_id=get_active_sede_id(), actor=actor[0])
        return _clean_val({"ok": True, "id": rid})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/api/campo/mipe/tanques")
def get_campo_mipe_tanques(db: Session = Depends(get_db)):
    return _clean_val(listar_tanques_mipe(db, sede_id=get_active_sede_id()))


@router.post("/api/campo/mipe/mezcla")
def post_campo_mipe_mezcla(payload: dict = Body(...), db: Session = Depends(get_db)):
    try:
        res = crear_mezcla_tanque_mipe(db, payload, sede_id=get_active_sede_id())
        registrar_evento_auditoria(db, *_current_actor(), f"Tanque MIPE {res.get('mezcla_id')} Bloque {payload.get('bloque')}")
        return _clean_val(res)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/api/campo/mipe/almacen")
def get_campo_mipe_almacen(semana: str = Query(""), db: Session = Depends(get_db)):
    return _clean_val(generar_orden_almacen_mipe(db, sede_id=get_active_sede_id(), semana=semana))


@router.get("/api/campo/mipe/almacen/export")
def get_campo_mipe_almacen_export(semana: str = Query(""), db: Session = Depends(get_db)):
    xlsx_bytes, fname = exportar_almacen_mipe_excel(db, sede_id=get_active_sede_id(), semana=semana)
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={fname}"},
    )
