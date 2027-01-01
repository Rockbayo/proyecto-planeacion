import logging
import math
import os
import tempfile
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Tuple

import pandas as pd
from sqlalchemy import text
from sqlalchemy.orm import Session, joinedload

from app.core.database import SessionLocal
from app.models.models import Variedad, Siembra, EstadoSiembra, InventarioEsquejes, EjecucionEnraizamiento
from app.services.forecast_service import isocalendar_to_string, calcular_curvas_dinamicas
from app.services.mva_service import (
    generar_plan_mva,
    sincronizar_plan_detallado_desde_pedido_master,
)
from app.services.ocupacion_service import (
    resolver_bloque_tentativo,
    calcular_ocupacion_semanal_52w,
    consultar_camas_disponibles_campo,
    obtener_dimensiones_camas_bloques,
)

from app.services.enraizamiento.helpers import (
    logger,
    normalizar_codigo_semana,
    restar_semanas_iso,
    sumar_semanas_iso,
)


_PLANO_CONGELADO_TABLE_READY = False

def ensure_plano_congelado_table(db: Session) -> None:
    """Crea de forma idempotente la tabla plano_enraizamiento_congelado si no existe."""
    try:
        from app.models.models import PlanoEnraizamientoCongelado
        PlanoEnraizamientoCongelado.__table__.create(bind=db.get_bind(), checkfirst=True)
    except Exception as exc:
        logger.warning(f"No se pudo verificar tabla plano_enraizamiento_congelado: {exc}")

def obtener_plano_congelado(semana: str, db: Session) -> dict | None:
    """Retorna el snapshot congelado del Plano Operativo para la semana si existe."""
    import json
    from app.models.models import PlanoEnraizamientoCongelado
    ensure_plano_congelado_table(db)
    sem_norm = normalizar_codigo_semana(semana)
    row = db.query(PlanoEnraizamientoCongelado).filter(
        PlanoEnraizamientoCongelado.semana_enraizamiento == sem_norm
    ).first()
    if not row:
        return None
    det = json.loads(row.plano_json or "[]")
    res_d = json.loads(row.resumen_diario_json or "[]")
    _se = str(row.semana_enraizamiento or "").strip()
    return {
        "semana_enraizamiento": row.semana_enraizamiento,
        "semana_enraizamiento_label": (f"S{_se[2:]}" if len(_se) >= 4 else ""),
        "semana_siembra_label": row.semana_siembra_label or "",
        "semana_cosecha_label": row.semana_cosecha_label or "",
        "temporada": row.temporada or "Regular",
        "kpis": json.loads(row.kpis_json or "{}"),
        "df_plano_detallado": pd.DataFrame(det),
        "df_resumen_diario": pd.DataFrame(res_d),
        "resumen_mano_obra": json.loads(row.resumen_mano_obra_json or "{}"),
        "congelado_por": row.congelado_por or "",
        "fecha_congelado": row.fecha_congelado or "",
    }

def guardar_plano_congelado(semana: str, plano: dict, actor: str, db: Session) -> dict:
    """Guarda o actualiza el snapshot inmutable del Plano Operativo para la semana."""
    import json
    from app.models.models import PlanoEnraizamientoCongelado
    ensure_plano_congelado_table(db)
    sem_norm = normalizar_codigo_semana(semana)

    def _to_records(val):
        if isinstance(val, pd.DataFrame):
            return val.where(pd.notnull(val), None).to_dict(orient="records")
        return list(val or [])

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    row = db.query(PlanoEnraizamientoCongelado).filter(
        PlanoEnraizamientoCongelado.semana_enraizamiento == sem_norm
    ).first()
    if not row:
        row = PlanoEnraizamientoCongelado(semana_enraizamiento=sem_norm)
        db.add(row)
    row.semana_siembra_label = str(plano.get("semana_siembra_label") or "")
    row.semana_cosecha_label = str(plano.get("semana_cosecha_label") or "")
    row.temporada = str(plano.get("temporada") or "Regular")
    row.kpis_json = json.dumps(plano.get("kpis") or {}, default=str)
    row.plano_json = json.dumps(_to_records(plano.get("df_plano_detallado")), default=str)
    row.resumen_diario_json = json.dumps(_to_records(plano.get("df_resumen_diario")), default=str)
    row.resumen_mano_obra_json = json.dumps(plano.get("resumen_mano_obra") or {}, default=str)
    row.congelado_por = actor
    row.fecha_congelado = now_str
    db.commit()
    return {"semana": sem_norm, "fecha_congelado": now_str, "congelado_por": actor}

def eliminar_plano_congelado(semana: str, db: Session) -> bool:
    """Elimina el snapshot congelado (solo para reapertura autorizada)."""
    from app.models.models import PlanoEnraizamientoCongelado
    ensure_plano_congelado_table(db)
    sem_norm = normalizar_codigo_semana(semana)
    deleted = db.query(PlanoEnraizamientoCongelado).filter(
        PlanoEnraizamientoCongelado.semana_enraizamiento == sem_norm
    ).delete(synchronize_session=False)
    db.commit()
    return bool(deleted)

def es_semana_aprobada(semana: str, df_inv: pd.DataFrame, db: Session) -> bool:
    """
    Determina si la semana ya fue cerrada/aprobada Y cuenta con ejecución real (>0 esquejes)
    en ejecucion_enraizamiento.
    """
    marcada_aprobada = False
    if isinstance(df_inv, pd.DataFrame) and not df_inv.empty and "Estado_Aprobacion" in df_inv.columns:
        if df_inv["Estado_Aprobacion"].astype(str).str.contains("Aprobado", case=False, na=False).any():
            marcada_aprobada = True
    try:
        from sqlalchemy import func
        from app.models.models import CierreEnraizamiento, EjecucionEnraizamiento
        sem_norm = normalizar_codigo_semana(semana)
        sem_int = int(sem_norm)
        if not marcada_aprobada:
            marcada_aprobada = db.query(CierreEnraizamiento).filter(CierreEnraizamiento.semana_enraizamiento == sem_int).first() is not None
        if not marcada_aprobada:
            return False
        tot_real = (
            db.query(func.coalesce(func.sum(EjecucionEnraizamiento.esquejes_reales), 0))
            .filter(EjecucionEnraizamiento.semana_enraizamiento == sem_norm)
            .scalar()
        ) or 0
        return int(tot_real) > 0
    except Exception as exc_aprob:
        logger.warning(f"Error verificando semana aprobada {semana}: {exc_aprob}")
        return False

def reabrir_semana_aprobada(semana: str, db: Session) -> dict:
    """
    Revierte el estado de cierre/aprobación de una semana de Enraizamiento sin borrar
    los conteos ni las ejecuciones ya registradas, verificando que W+1 no esté aprobada
    y revirtiendo el rollover de Stock_Cuarto_Frio transferido a W+1.
    """
    from app.models.models import CierreEnraizamiento, EjecucionEnraizamiento, InventarioEsquejes

    sem_norm = normalizar_codigo_semana(semana)
    sem_int = int(sem_norm)
    sem_sig = normalizar_codigo_semana(sumar_semanas_iso(sem_norm, 1))
    if sem_sig and es_semana_aprobada(sem_sig, None, db):
        raise ValueError(f"No se puede reabrir S{sem_norm} porque la semana siguiente S{sem_sig} ya está aprobada.")

    # Calcular remanente transferido previamente a W+1 para revertirlo
    cierres = db.query(CierreEnraizamiento).filter(CierreEnraizamiento.semana_enraizamiento == sem_int).all()
    ejec_rows = db.query(EjecucionEnraizamiento).filter(EjecucionEnraizamiento.semana_enraizamiento == sem_norm).all()
    clavados_map: dict[str, int] = {}
    for er in ejec_rows:
        vk = str(er.variedad or "").strip().lower()
        clavados_map[vk] = clavados_map.get(vk, 0) + int(er.esquejes_reales or 0)
    rem_revertido: dict[str, int] = {}
    for cr in cierres:
        vn = str(cr.variedad or "").strip().lower()
        rem_val = max(0, int(cr.total_disponible or 0) - int(clavados_map.get(vn, 0)))
        if rem_val > 0:
            rem_revertido[vn] = rem_val

    if sem_sig and rem_revertido:
        inv_sig = db.query(InventarioEsquejes).filter(
            InventarioEsquejes.semana_enraizamiento == str(sem_sig)
        ).all()
        for item_sig in inv_sig:
            v_s = str(item_sig.variedad or "").strip().lower()
            if v_s in rem_revertido:
                item_sig.stock_cuarto_frio = max(0, int(item_sig.stock_cuarto_frio or 0) - rem_revertido[v_s])
                item_sig.total_disponible = int(item_sig.stock_cuarto_frio) + int(item_sig.esquejes_recepcion or 0) - int(item_sig.bajas_descartes or 0)

    c_del = (
        db.query(CierreEnraizamiento)
        .filter(CierreEnraizamiento.semana_enraizamiento == sem_int)
        .delete(synchronize_session=False)
    )
    inv_upd = (
        db.query(InventarioEsquejes)
        .filter(
            InventarioEsquejes.semana_enraizamiento == sem_norm,
            InventarioEsquejes.estado_aprobacion.ilike("%aprobado%"),
        )
        .update({"estado_aprobacion": "Pendiente (Reabierto)"}, synchronize_session=False)
    )
    ej_upd = (
        db.query(EjecucionEnraizamiento)
        .filter(EjecucionEnraizamiento.semana_enraizamiento == sem_norm)
        .update({"estado": "Borrador"}, synchronize_session=False)
    )
    db.commit()
    return {
        "semana": sem_norm,
        "cierre_eliminado": int(c_del or 0),
        "inv_reabiertos": int(inv_upd or 0),
        "ejec_reabiertas": int(ej_upd or 0),
    }

def verificar_bloqueo_semana_anterior(semana: str, db: Session) -> tuple[bool, str]:
    """
    Verifica que no existan semanas abiertas sin aprobar entre la última semana
    aprobada y la semana consultada (evita saltarse semanas, ej. 202653 -> 202701).
    Retorna (bloqueado, primera_semana_pendiente).
    """
    sem_norm = normalizar_codigo_semana(semana)
    if not sem_norm:
        return False, ""

    # Determinar la última semana aprobada en SQLite (CierreEnraizamiento o InventarioEsquejes)
    max_aprobada = ""
    try:
        from app.models.models import CierreEnraizamiento, InventarioEsquejes
        c_max = db.query(CierreEnraizamiento.semana_enraizamiento).order_by(CierreEnraizamiento.semana_enraizamiento.desc()).first()
        if c_max and c_max[0]:
            max_aprobada = normalizar_codigo_semana(str(c_max[0]))
        inv_aprob = (
            db.query(InventarioEsquejes.semana_enraizamiento)
            .filter(InventarioEsquejes.estado_aprobacion.ilike("%aprobado%"))
            .order_by(InventarioEsquejes.semana_enraizamiento.desc())
            .first()
        )
        if inv_aprob and inv_aprob[0]:
            s_inv = normalizar_codigo_semana(str(inv_aprob[0]))
            if s_inv > max_aprobada:
                max_aprobada = s_inv
    except Exception as exc_bloq:
        logger.warning(f"Error consultando bloqueo de semana anterior: {exc_bloq}")
        max_aprobada = ""

    if max_aprobada:
        from app.services.enraizamiento.recepcion_repo import cargar_inventario_recepcion
        if sem_norm <= max_aprobada:
            return False, ""
        cursor = sumar_semanas_iso(max_aprobada, 1)
        guard = 0
        while cursor < sem_norm and guard < 60:
            df_inv_c = cargar_inventario_recepcion(semana_enraizamiento=cursor, db=db)
            if not es_semana_aprobada(cursor, df_inv_c, db):
                return True, cursor
            cursor = sumar_semanas_iso(cursor, 1)
            guard += 1
        return False, ""

    # Fallback si aún no hay ninguna semana aprobada en el sistema
    sem_ant = normalizar_codigo_semana(restar_semanas_iso(sem_norm, 1))
    if not sem_ant or sem_ant == sem_norm:
        return False, ""
    from app.services.enraizamiento.recepcion_repo import cargar_inventario_recepcion
    df_inv_ant = cargar_inventario_recepcion(semana_enraizamiento=sem_ant, db=db)
    tiene_inv_ant = isinstance(df_inv_ant, pd.DataFrame) and not df_inv_ant.empty
    tiene_cong_ant = obtener_plano_congelado(sem_ant, db) is not None
    if not tiene_inv_ant and not tiene_cong_ant:
        return False, sem_ant
    return (not es_semana_aprobada(sem_ant, df_inv_ant, db)), sem_ant

