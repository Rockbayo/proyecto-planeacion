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
    ESQUEJES_POR_CAMA_ESTANDAR,
    BANDEJAS_POR_CAMA_ESTANDAR,
    MINIMO_COMPENSACION_ESQUEJES,
    UMBRAL_DIFERENCIA_DESPRECIABLE,
    normalizar_codigo_semana,
    restar_semanas_iso,
    sumar_semanas_iso,
    calcular_bandejas_redondeadas,
    calcular_semana_siembra_desde_enraizamiento,
    modular_esquejes_cama_completa,
    calcular_transferencia_compensacion,
    _safe_int,
    calcular_esquejes_efectivos_clavar,
    calcular_estado_disponibilidad,
    obtener_tolerancia_sobrecupo_sop,
)
from app.services.enraizamiento.cierre_policy import (
    es_semana_aprobada,
)
from app.services.enraizamiento.sync_plan import (
    sincronizar_plan_detallado_con_inventario_ajustado,
)
from app.services.enraizamiento.plano_service import (
    generar_plano_enraizamiento_semanal,
)


def cargar_inventario_recepcion(semana_enraizamiento: str = None, db: Session = None) -> pd.DataFrame:
    """
    Carga el inventario de esquejes disponible desde SQLite (Fuente Única de Verdad: tabla inventario_esquejes)
    con fallback a Recepcion_Inventario_Esquejes.csv.
    """
    cols_order = [
        "Semana_Enraizamiento", "Fecha_Ingreso", "Flor", "Color", "Variedad",
        "Stock_Cuarto_Frio", "Esquejes_Recepcion", "Bajas_Descartes",
        "Total_Disponible", "Esquejes_Requeridos", "Diferencia_Recepcion",
        "Compensacion_Volumen", "Reprogramado_Siguiente_Semana", "Esquejes_Efectivos_Clavar",
        "Diferencia_Saldo", "Bandejas_112_Disponibles", "Remanente_Final",
        "Estado_Disponibilidad", "Estado_Aprobacion", "Observaciones"
    ]

    # 1. Intentar lectura prioritaria desde SQLite
    try:
        session = db if db is not None else SessionLocal()
        close_sess = db is None
        try:
            q = session.query(InventarioEsquejes)
            if semana_enraizamiento:
                sem_clean = normalizar_codigo_semana(semana_enraizamiento)
                q = q.filter(InventarioEsquejes.semana_enraizamiento.in_([sem_clean, str(semana_enraizamiento)]))
            records = q.all()
            if records:
                rows = []
                for r in records:
                    tot_disp = int(r.stock_cuarto_frio or 0) + int(r.esquejes_recepcion or 0) - int(r.bajas_descartes or 0)
                    esq_efec = int(r.esquejes_efectivos_clavar or 0)
                    dif_saldo = tot_disp - esq_efec
                    rows.append({
                        "Semana_Enraizamiento": str(r.semana_enraizamiento),
                        "Fecha_Ingreso": str(r.fecha_ingreso or ""),
                        "Flor": str(r.flor or ""),
                        "Color": str(r.color or ""),
                        "Variedad": str(r.variedad or ""),
                        "Stock_Cuarto_Frio": int(r.stock_cuarto_frio or 0),
                        "Esquejes_Recepcion": int(r.esquejes_recepcion or 0),
                        "Esquejes_Recibidos": int(r.esquejes_recepcion or 0),
                        "Bajas_Descartes": int(r.bajas_descartes or 0),
                        "Total_Disponible": tot_disp,
                        "Esquejes_Requeridos": int(r.esquejes_requeridos or 0),
                        "Diferencia_Recepcion": int(r.diferencia_recepcion or (int(r.esquejes_recepcion or 0) - int(r.esquejes_requeridos or 0))),
                        "Compensacion_Volumen": int(r.compensacion_volumen or 0),
                        "Reprogramado_Siguiente_Semana": int(r.reprogramado_siguiente_semana or 0),
                        "Esquejes_Efectivos_Clavar": esq_efec,
                        "Diferencia_Saldo": dif_saldo,
                        "Bandejas_112_Disponibles": int(r.bandejas_112_disponibles or calcular_bandejas_redondeadas(esq_efec)),
                        "Remanente_Final": int(r.remanente_final or max(0, dif_saldo)),
                        "Estado_Disponibilidad": str(r.estado_disponibilidad or "Disponible"),
                        "Estado_Aprobacion": str(r.estado_aprobacion or "Pendiente Aprobación"),
                        "Observaciones": str(r.observaciones or "")
                    })
                df_db = pd.DataFrame(rows)
                cols_presentes = [c for c in cols_order if c in df_db.columns]
                return df_db[cols_presentes]
        finally:
            if close_sess:
                session.close()
    except Exception as exc_rec:
        logger.warning(f"Error leyendo inventario recepción {semana_enraizamiento}: {exc_rec}")
    cols_str = ["Semana_Enraizamiento", "Fecha_Ingreso", "Flor", "Color", "Variedad", "Estado_Disponibilidad", "Estado_Aprobacion", "Observaciones"]
    cols_int = [
        "Stock_Cuarto_Frio", "Esquejes_Recepcion", "Esquejes_Recibidos", "Bajas_Descartes",
        "Total_Disponible", "Esquejes_Requeridos", "Diferencia_Recepcion", "Compensacion_Volumen",
        "Reprogramado_Siguiente_Semana", "Esquejes_Efectivos_Clavar", "Diferencia_Saldo",
        "Bandejas_112_Disponibles", "Esquejes_Clavados_Reales", "Remanente_Final"
    ]

    try:
        from app.services.database_sync_service import obtener_inventario_esquejes_df
        df = obtener_inventario_esquejes_df(db=db)
        if df is not None and not df.empty:
            df['Semana_Enraizamiento'] = df['Semana_Enraizamiento'].astype(str).apply(normalizar_codigo_semana)
            if semana_enraizamiento:
                sem_target = normalizar_codigo_semana(semana_enraizamiento)
                df = df[df['Semana_Enraizamiento'] == sem_target].copy()

            if not df.empty:
                    # Sincronización de nombres Recepción / Recibidos
                    if 'Esquejes_Recepcion' not in df.columns and 'Esquejes_Recibidos' in df.columns:
                        df['Esquejes_Recepcion'] = df['Esquejes_Recibidos']
                    elif 'Esquejes_Recibidos' not in df.columns and 'Esquejes_Recepcion' in df.columns:
                        df['Esquejes_Recibidos'] = df['Esquejes_Recepcion']
                    elif 'Esquejes_Recepcion' not in df.columns and 'Esquejes_Recibidos' not in df.columns:
                        df['Esquejes_Recepcion'] = 0
                        df['Esquejes_Recibidos'] = 0

                    # Retrocompatibilidad de columnas
                    if 'Stock_Cuarto_Frio' not in df.columns:
                        df['Stock_Cuarto_Frio'] = 0
                    if 'Bajas_Descartes' not in df.columns:
                        df['Bajas_Descartes'] = 0
                    if 'Compensacion_Volumen' not in df.columns:
                        df['Compensacion_Volumen'] = 0
                    if 'Reprogramado_Siguiente_Semana' not in df.columns:
                        df['Reprogramado_Siguiente_Semana'] = 0
                    if 'Esquejes_Clavados_Reales' not in df.columns:
                        df['Esquejes_Clavados_Reales'] = 0
                    if 'Estado_Aprobacion' not in df.columns:
                        df['Estado_Aprobacion'] = "Pendiente Aprobación"

                    for c in cols_int:
                        if c not in df.columns:
                            df[c] = 0
                        df[c] = pd.to_numeric(df[c], errors='coerce').fillna(0).astype(int)

                    # Cálculos automáticos de diferencias y totales
                    df['Esquejes_Recibidos'] = df['Esquejes_Recepcion']
                    df['Total_Disponible'] = df['Stock_Cuarto_Frio'] + df['Esquejes_Recepcion'] - df['Bajas_Descartes']
                    df['Diferencia_Recepcion'] = df['Esquejes_Recepcion'] - df['Esquejes_Requeridos']
                    df['Esquejes_Efectivos_Clavar'] = df.apply(calcular_esquejes_efectivos_clavar, axis=1)
                    df['Diferencia_Saldo'] = df['Total_Disponible'] - df['Esquejes_Efectivos_Clavar']
                    df['Remanente_Final'] = df['Diferencia_Saldo'].apply(lambda x: max(0, x))
                    df['Bandejas_112_Disponibles'] = df['Esquejes_Efectivos_Clavar'].apply(calcular_bandejas_redondeadas)
                    df['Estado_Disponibilidad'] = df.apply(calcular_estado_disponibilidad, axis=1)

                    for c in cols_str:
                        if c in df.columns:
                            df[c] = df[c].fillna("").astype(str)

                    cols_order = [
                        "Semana_Enraizamiento", "Fecha_Ingreso", "Flor", "Color", "Variedad",
                        "Stock_Cuarto_Frio", "Esquejes_Recepcion", "Bajas_Descartes",
                        "Total_Disponible", "Esquejes_Requeridos", "Diferencia_Recepcion",
                        "Compensacion_Volumen", "Reprogramado_Siguiente_Semana", "Esquejes_Efectivos_Clavar",
                        "Diferencia_Saldo", "Bandejas_112_Disponibles", "Remanente_Final",
                        "Estado_Disponibilidad", "Estado_Aprobacion", "Observaciones"
                    ]
                    cols_final = [c for c in cols_order if c in df.columns]
                    return df[cols_final]
    except Exception as exc_rec_fb:
        logger.warning(f"Error en fallback de cargar_inventario_recepcion: {exc_rec_fb}")

    return pd.DataFrame(columns=[
        "Semana_Enraizamiento", "Fecha_Ingreso", "Flor", "Color", "Variedad",
        "Stock_Cuarto_Frio", "Esquejes_Recepcion", "Bajas_Descartes",
        "Total_Disponible", "Esquejes_Requeridos", "Diferencia_Recepcion",
        "Compensacion_Volumen", "Reprogramado_Siguiente_Semana", "Esquejes_Efectivos_Clavar",
        "Diferencia_Saldo", "Bandejas_112_Disponibles", "Remanente_Final",
        "Estado_Disponibilidad", "Estado_Aprobacion", "Observaciones"
    ])

cargar_inventario_lunes = cargar_inventario_recepcion

def guardar_inventario_recepcion(df_inventario_semana: pd.DataFrame, semana_enraizamiento: str = None, db: Session = None, _commit: bool = True) -> bool:
    """
    Guarda o actualiza los registros de inventario (Cuarto Frío + Recepción - Bajas + Compensación)
    en SQLite (tabla inventario_esquejes) de forma transaccional ACID y sincroniza Recepcion_Inventario_Esquejes.csv como espejo.
    """
    if df_inventario_semana is None or df_inventario_semana.empty:
        return False
    try:
        df_copy = df_inventario_semana.copy()
        sem = normalizar_codigo_semana(semana_enraizamiento if semana_enraizamiento else df_copy['Semana_Enraizamiento'].iloc[0])
        df_copy['Semana_Enraizamiento'] = sem

        # Normalizar nombres Recepción / Recibidos
        if 'Esquejes_Recepcion' not in df_copy.columns and 'Esquejes_Recibidos' in df_copy.columns:
            df_copy['Esquejes_Recepcion'] = df_copy['Esquejes_Recibidos']
        elif 'Esquejes_Recibidos' not in df_copy.columns and 'Esquejes_Recepcion' in df_copy.columns:
            df_copy['Esquejes_Recibidos'] = df_copy['Esquejes_Recepcion']

        # Conversión y recálculo de campos numéricos ANTES de persistir en SQLite
        cols_num = [
            "Stock_Cuarto_Frio", "Esquejes_Recepcion", "Esquejes_Recibidos", "Bajas_Descartes",
            "Total_Disponible", "Esquejes_Requeridos", "Diferencia_Recepcion", "Compensacion_Volumen",
            "Reprogramado_Siguiente_Semana", "Esquejes_Efectivos_Clavar", "Diferencia_Saldo",
            "Bandejas_112_Disponibles", "Esquejes_Clavados_Reales", "Remanente_Final"
        ]
        for cn in cols_num:
            if cn not in df_copy.columns:
                df_copy[cn] = 0
            df_copy[cn] = pd.to_numeric(df_copy[cn], errors='coerce').fillna(0).astype(int)

        df_copy['Esquejes_Recibidos'] = df_copy['Esquejes_Recepcion']
        df_copy['Total_Disponible'] = df_copy['Stock_Cuarto_Frio'] + df_copy['Esquejes_Recepcion'] - df_copy['Bajas_Descartes']
        df_copy['Diferencia_Recepcion'] = df_copy['Esquejes_Recepcion'] - df_copy['Esquejes_Requeridos']
        df_copy['Esquejes_Efectivos_Clavar'] = df_copy.apply(calcular_esquejes_efectivos_clavar, axis=1)
        df_copy['Diferencia_Saldo'] = df_copy['Total_Disponible'] - df_copy['Esquejes_Efectivos_Clavar']
        df_copy['Remanente_Final'] = df_copy.apply(
            lambda r: max(0, int(r['Total_Disponible']) - int(r['Esquejes_Clavados_Reales']))
            if int(r['Esquejes_Clavados_Reales']) > 0
            else max(0, int(r['Diferencia_Saldo'])),
            axis=1,
        )
        df_copy['Bandejas_112_Disponibles'] = df_copy['Esquejes_Efectivos_Clavar'].apply(calcular_bandejas_redondeadas)
        df_copy['Estado_Disponibilidad'] = df_copy.apply(calcular_estado_disponibilidad, axis=1)

        cols_str = ["Semana_Enraizamiento", "Fecha_Ingreso", "Flor", "Color", "Variedad", "Estado_Disponibilidad", "Estado_Aprobacion", "Observaciones"]
        for c in cols_str:
            if c in df_copy.columns:
                df_copy[c] = df_copy[c].fillna("").astype(str)

        if 'Variedad' in df_copy.columns:
            df_copy = df_copy.drop_duplicates(subset=['Semana_Enraizamiento', 'Variedad'], keep='last')

        # Persistencia Transaccional en SQLite (Fuente Única de Verdad)
        session = db if db is not None else SessionLocal()
        close_sess = db is None
        try:
            # Borrar registros anteriores de la semana para evitar duplicidad
            session.query(InventarioEsquejes).filter(
                InventarioEsquejes.semana_enraizamiento.in_([str(sem), normalizar_codigo_semana(sem)])
            ).delete(synchronize_session=False)

            for _, row in df_copy.iterrows():
                inv_rec = InventarioEsquejes(
                    semana_enraizamiento=str(sem),
                    fecha_ingreso=str(row.get('Fecha_Ingreso', '')),
                    flor=str(row.get('Flor', '')),
                    color=str(row.get('Color', '')),
                    variedad=str(row.get('Variedad', '')),
                    stock_cuarto_frio=_safe_int(row.get('Stock_Cuarto_Frio', 0)),
                    esquejes_recepcion=_safe_int(row.get('Esquejes_Recepcion', 0)),
                    diferencia_recepcion=_safe_int(row.get('Diferencia_Recepcion', 0)),
                    total_disponible=_safe_int(row.get('Total_Disponible', 0)),
                    esquejes_requeridos=_safe_int(row.get('Esquejes_Requeridos', 0)),
                    diferencia_saldo=_safe_int(row.get('Diferencia_Saldo', 0)),
                    bandejas_112_disponibles=_safe_int(row.get('Bandejas_112_Disponibles', 0)),
                    estado_disponibilidad=str(row.get('Estado_Disponibilidad', 'Disponible')),
                    observaciones=str(row.get('Observaciones', '')),
                    bajas_descartes=_safe_int(row.get('Bajas_Descartes', 0)),
                    compensacion_volumen=_safe_int(row.get('Compensacion_Volumen', 0)),
                    reprogramado_siguiente_semana=_safe_int(row.get('Reprogramado_Siguiente_Semana', 0)),
                    esquejes_efectivos_clavar=_safe_int(row.get('Esquejes_Efectivos_Clavar', 0)),
                    remanente_final=_safe_int(row.get('Remanente_Final', 0)),
                    estado_aprobacion=str(row.get('Estado_Aprobacion', 'Aprobado')),
                    bandejas_programadas=_safe_int(row.get('Bandejas_Programadas', 0)),
                    esquejes_clavados_reales=_safe_int(row.get('Esquejes_Clavados_Reales', 0))
                )
                session.add(inv_rec)
            if _commit:
                session.commit()
            else:
                session.flush()
        except Exception as e_sql:
            session.rollback()
            logger.error(f"Error SQLite inventario_esquejes: {e_sql}")
            raise
        finally:
            if close_sess:
                session.close()

        cols_order = [
            "Semana_Enraizamiento", "Fecha_Ingreso", "Flor", "Color", "Variedad",
            "Stock_Cuarto_Frio", "Esquejes_Recepcion", "Bajas_Descartes",
            "Total_Disponible", "Esquejes_Requeridos", "Diferencia_Recepcion",
            "Compensacion_Volumen", "Reprogramado_Siguiente_Semana", "Esquejes_Efectivos_Clavar",
            "Diferencia_Saldo", "Bandejas_112_Disponibles", "Remanente_Final",
            "Estado_Disponibilidad", "Estado_Aprobacion", "Observaciones"
        ]
        cols_final = [c for c in cols_order if c in df_copy.columns]
        df_to_save = df_copy[cols_final]

        if 'Variedad' in df_to_save.columns:
            df_to_save = df_to_save.drop_duplicates(subset=['Semana_Enraizamiento', 'Variedad'], keep='last')

        # Sincronizar automáticamente con plan_aprobado_detallado en SQLite solo si ya se hizo commit
        if _commit:
            try:
                sincronizar_plan_detallado_con_inventario_ajustado(sem, df_to_save, db=db)
            except Exception as exc_sync:
                logger.warning("Aviso sincronizando plan detallado tras guardar inventario S%s: %s", sem, exc_sync)

        try:
            from app.core.cache_manager import invalidate_all_sop_caches
            invalidate_all_sop_caches()
        except Exception as exc_cache:
            logger.warning(f"No se pudo invalidar caché tras guardar_inventario_recepcion: {exc_cache}")

        return True
    except Exception as e:
        logger.error(f"Error al guardar inventario recepción: {e}")
        return False

guardar_inventario_lunes = guardar_inventario_recepcion

def _obtener_reprogramados_semana_anterior(sem_actual: str, db: Session = None, solo_aprobada: bool = True) -> dict[str, int]:
    """Obtiene los esquejes reprogramados desde W-1 para evitar arrastrarlos más de +1 semana."""
    reprogramados_previos: dict[str, int] = {}
    if not sem_actual:
        return reprogramados_previos
    try:
        sem_ant = normalizar_codigo_semana(restar_semanas_iso(normalizar_codigo_semana(sem_actual), 1))
        from app.services.database_sync_service import obtener_inventario_esquejes_df, obtener_cierre_enraizamiento_df
        for df_hist in [obtener_inventario_esquejes_df(db=db), obtener_cierre_enraizamiento_df(db=db)]:
            if df_hist is not None and not df_hist.empty and 'Semana_Enraizamiento' in df_hist.columns:
                df_hist['Semana_Enraizamiento'] = df_hist['Semana_Enraizamiento'].astype(str).apply(normalizar_codigo_semana)
                df_ant = df_hist[df_hist['Semana_Enraizamiento'] == str(sem_ant)]
                if not df_ant.empty:
                    if solo_aprobada:
                        ant_aprobada = False
                        if "Estado_Aprobacion" in df_ant.columns:
                            ant_aprobada = bool(df_ant["Estado_Aprobacion"].astype(str).str.contains("Aprobado", case=False, na=False).any())
                        if not ant_aprobada and db is not None:
                            ant_aprobada = es_semana_aprobada(sem_ant, df_ant, db)
                        if not ant_aprobada:
                            break
                    for _, r_a in df_ant.iterrows():
                        v = str(r_a.get('Variedad', '')).strip()
                        rep = _safe_int(r_a.get('Reprogramado_Siguiente_Semana', 0))
                        if rep > 0:
                            reprogramados_previos[v] = max(reprogramados_previos.get(v, 0), rep)
                    break
    except Exception as exc_rep:
        logger.warning("Aviso leyendo reprogramados semana anterior: %s", exc_rep)
    return reprogramados_previos

def precargar_inventario_desde_plano(res_plano: dict, db: Session = None) -> pd.DataFrame:
    """
    Genera la plantilla base de inventario disponible (Cuarto Frío + Recepción - Bajas),
    a partir de las variedades y requerimientos calculados en el plano operativo de la semana.
    Arrastra automáticamente el saldo remanente de cuarto frío de la semana anterior si existe,
    e incorpora faltantes que hayan sido reprogramados de semanas anteriores.
    """
    df_det = res_plano.get('df_plano_detallado', pd.DataFrame())
    if df_det.empty:
        return pd.DataFrame()
    
    _iso_now = date.today().isocalendar()
    sem_e = str(res_plano.get('semana_enraizamiento') or f"{_iso_now[0]}{_iso_now[1]:02d}")
    today_str = date.today().strftime('%Y-%m-%d')

    grp = df_det.groupby(['Flor', 'Color', 'Variedad']).agg(
        Esquejes_Requeridos=('Esquejes', 'sum')
    ).reset_index()

    grp['Semana_Enraizamiento'] = sem_e
    grp['Fecha_Ingreso'] = today_str

    # Arrastrar remanente de la semana previa SOLO si W-1 ya fue aprobada/descontada
    sem_ant = normalizar_codigo_semana(restar_semanas_iso(sem_e, 1))
    remanentes_previos = {}
    reprogramados_previos = _obtener_reprogramados_semana_anterior(sem_e, db=db, solo_aprobada=True)
    try:
        from app.services.database_sync_service import obtener_inventario_esquejes_df, obtener_cierre_enraizamiento_df
        for df_hist in [obtener_inventario_esquejes_df(db=db), obtener_cierre_enraizamiento_df(db=db)]:
            if df_hist is not None and not df_hist.empty and 'Semana_Enraizamiento' in df_hist.columns:
                df_hist['Semana_Enraizamiento'] = df_hist['Semana_Enraizamiento'].astype(str).apply(normalizar_codigo_semana)
                df_ant = df_hist[df_hist['Semana_Enraizamiento'] == str(sem_ant)]
                if not df_ant.empty:
                    ant_aprobada = False
                    if "Estado_Aprobacion" in df_ant.columns:
                        ant_aprobada = bool(df_ant["Estado_Aprobacion"].astype(str).str.contains("Aprobado", case=False, na=False).any())
                    if not ant_aprobada and db is not None:
                        ant_aprobada = es_semana_aprobada(sem_ant, df_ant, db)
                    if ant_aprobada:
                        for _, r_a in df_ant.iterrows():
                            v = str(r_a.get('Variedad', '')).strip()
                            rem = _safe_int(r_a.get('Remanente_Final', r_a.get('Diferencia_Saldo', 0)))
                            if rem > 0:
                                remanentes_previos[v] = max(remanentes_previos.get(v, 0), rem)
                    break
    except Exception as exc_rem:
        logger.warning("Aviso arrastrando remanentes de cuarto frío: %s", exc_rem)

    grp['Stock_Cuarto_Frio'] = grp['Variedad'].apply(lambda v: remanentes_previos.get(str(v).strip(), 0))
    # Incorporar reprogramaciones de la semana anterior a la demanda
    reprog_prev = grp['Variedad'].apply(lambda v: reprogramados_previos.get(str(v).strip(), 0))
    grp['Esquejes_Requeridos'] = grp['Esquejes_Requeridos'] + reprog_prev

    grp['Esquejes_Recepcion'] = 0
    grp['Esquejes_Recibidos'] = 0
    grp['Bajas_Descartes'] = 0
    grp['Total_Disponible'] = grp['Stock_Cuarto_Frio'] + grp['Esquejes_Recepcion'] - grp['Bajas_Descartes']
    grp['Diferencia_Recepcion'] = 0
    grp['Compensacion_Volumen'] = 0
    grp['Reprogramado_Siguiente_Semana'] = 0
    grp['Esquejes_Efectivos_Clavar'] = grp['Esquejes_Requeridos']
    grp['Diferencia_Saldo'] = grp['Total_Disponible'] - grp['Esquejes_Efectivos_Clavar']
    grp['Remanente_Final'] = grp['Diferencia_Saldo'].apply(lambda x: max(0, x))
    grp['Bandejas_112_Disponibles'] = grp['Esquejes_Efectivos_Clavar'].apply(calcular_bandejas_redondeadas)
    grp['Esquejes_Clavados_Reales'] = 0
    grp['Estado_Disponibilidad'] = "🟢 Completo (100%)"
    grp['Estado_Aprobacion'] = "Pendiente Aprobación"
    grp['Observaciones'] = "Ingreso lote estándar"

    cols_order = [
        "Semana_Enraizamiento", "Fecha_Ingreso", "Flor", "Color", "Variedad",
        "Stock_Cuarto_Frio", "Esquejes_Recepcion", "Bajas_Descartes",
        "Total_Disponible", "Esquejes_Requeridos", "Diferencia_Recepcion",
        "Compensacion_Volumen", "Reprogramado_Siguiente_Semana", "Esquejes_Efectivos_Clavar",
        "Diferencia_Saldo", "Bandejas_112_Disponibles", "Remanente_Final",
        "Estado_Disponibilidad", "Estado_Aprobacion", "Observaciones"
    ]
    return grp[cols_order]

def absorber_excedentes_inventario_a_campo(
    df_inventario: pd.DataFrame,
    semana_enraizamiento: str,
    db: Session = None,
    max_exceso_pct: float = None
) -> tuple[pd.DataFrame, list[dict]]:
    """
    Evalúa los excedentes de inventario físico disponibles en cuarto frío / recepción:
    1. Hasta el margen parametrizable sobre el Plan de Producción (por defecto +15% = 115%)
       y dentro del techo físico de 1,120 camas en W+3: se incorpora para clavar en W.
    2. Excedente restante (>techo parametrizado o sin camas en W+3): se cruza contra la demanda de W+1
       para sugerir Retener en Cuarto Frío (+1W) o Descarte Sugerido en Cuarto Frío.
    """
    if df_inventario is None or df_inventario.empty:
        return df_inventario, []

    if max_exceso_pct is None:
        max_exceso_pct = obtener_tolerancia_sobrecupo_sop()[0]
    pct_techo_lbl = int(round((1.0 + max_exceso_pct) * 100))

    df = df_inventario.copy()
    df['Retener_Frio_1W'] = 0
    df['Descarte_Sugerido_Frio'] = 0
    advertencias = []

    sem_siembra = calcular_semana_siembra_desde_enraizamiento(semana_enraizamiento)
    disp_campo = consultar_camas_disponibles_campo(sem_siembra, db=db)
    camas_libres_disponibles = float(disp_campo.get('camas_libres', 0.0))
    es_pico_saturado = bool(disp_campo.get('es_pico_saturado', False))

    # Consultar demanda de W+1 y capacidad libre en W+4 para ruteo inteligente a Cuarto Frío
    sem_enr_w1 = sumar_semanas_iso(normalizar_codigo_semana(semana_enraizamiento), 1)
    sem_siem_w1 = calcular_semana_siembra_desde_enraizamiento(sem_enr_w1)
    disp_campo_w1 = consultar_camas_disponibles_campo(sem_siem_w1, db=db)
    camas_libres_w1 = float(disp_campo_w1.get('camas_libres', 0.0))
    demanda_w1_map = {}
    try:
        from app.services.database_sync_service import obtener_plan_aprobado_detallado_df
        df_det_w1 = obtener_plan_aprobado_detallado_df(db=db)
        if df_det_w1 is not None and not df_det_w1.empty and 'Semana_Enraizamiento' in df_det_w1.columns:
            df_det_w1['_sem_e'] = df_det_w1['Semana_Enraizamiento'].astype(str).apply(normalizar_codigo_semana)
            sub_w1 = df_det_w1[df_det_w1['_sem_e'] == sem_enr_w1]
            if not sub_w1.empty:
                demanda_w1_map = {
                    str(k).strip().lower(): int(v)
                    for k, v in sub_w1.groupby('Variedad')['Esquejes'].sum().items()
                }
    except Exception as exc_w1:
        logger.warning(f"Error consultando demanda W+1 en absorber_excedentes_inventario_a_campo: {exc_w1}")
        demanda_w1_map = {}

    for idx in df.index:
        var = str(df.loc[idx, 'Variedad']).strip()
        var_k = var.lower()
        disp = _safe_int(df.loc[idx, 'Total_Disponible'])
        efect = _safe_int(df.loc[idx, 'Esquejes_Efectivos_Clavar'])
        req = _safe_int(df.loc[idx, 'Esquejes_Requeridos'])

        saldo_remanente = disp - efect
        if saldo_remanente <= 0:
            continue

        # 1. Absorción en W hasta el techo global de 110% (+10%) y camas libres en W+3
        if saldo_remanente >= MINIMO_COMPENSACION_ESQUEJES and not es_pico_saturado and camas_libres_disponibles >= 0.5:
            tope_mercado = int(round(req * max_exceso_pct)) if req > 0 else 5200
            absorbible = min(saldo_remanente, tope_mercado)
            if absorbible >= 5200:
                absorbible = (absorbible // 5200) * 5200
            elif absorbible >= 2600:
                absorbible = 2600
            else:
                absorbible = 0

            if absorbible >= MINIMO_COMPENSACION_ESQUEJES:
                camas_add = round(absorbible / 5200.0, 1)
                if camas_add <= camas_libres_disponibles:
                    df.loc[idx, 'Compensacion_Volumen'] = int(df.loc[idx, 'Compensacion_Volumen']) + absorbible
                    df.loc[idx, 'Esquejes_Efectivos_Clavar'] = efect + absorbible
                    df.loc[idx, 'Bandejas_112_Disponibles'] = calcular_bandejas_redondeadas(df.loc[idx, 'Esquejes_Efectivos_Clavar'])
                    df.loc[idx, 'Diferencia_Saldo'] = df.loc[idx, 'Total_Disponible'] - df.loc[idx, 'Esquejes_Efectivos_Clavar']
                    df.loc[idx, 'Remanente_Final'] = max(0, df.loc[idx, 'Diferencia_Saldo'])
                    df.loc[idx, 'Estado_Disponibilidad'] = f"🟢 Excedente Aprovechado (+{absorbible:,d} esq / {camas_add:.1f} cam)"
                    camas_libres_disponibles = max(0.0, round(camas_libres_disponibles - camas_add, 1))
                    efect = int(df.loc[idx, 'Esquejes_Efectivos_Clavar'])
                    saldo_remanente = disp - efect
                    advertencias.append({
                        'Nivel': '🟢 Excedente Aprovechado',
                        'Tipo': 'success',
                        'Mensaje': (
                            f"Excedente de {absorbible:,d} esquejes ({camas_add:.1f} camas) en [{var}] agregado dentro del "
                            f"margen global {pct_techo_lbl}% para siembra en Sem {sem_siembra}."
                        )
                    })

        # 2. Ruteo inteligente del excedente por encima del 110% (o sin camas): Retener +1W vs Descarte Sugerido
        if saldo_remanente > 0:
            req_w1 = int(demanda_w1_map.get(var_k, 0))
            tope_w1 = int(round(req_w1 * (1.0 + max_exceso_pct))) if req_w1 > 0 else 0
            cap_w1_esq = int(max(0.0, camas_libres_w1) * 5200.0)
            retener_frio = min(saldo_remanente, tope_w1, cap_w1_esq)
            descarte_sug = max(0, saldo_remanente - retener_frio)

            df.loc[idx, 'Retener_Frio_1W'] = int(retener_frio)
            df.loc[idx, 'Descarte_Sugerido_Frio'] = int(descarte_sug)
            if retener_frio > 0 and camas_libres_w1 > 0:
                camas_libres_w1 = max(0.0, round(camas_libres_w1 - (retener_frio / 5200.0), 1))

            if descarte_sug > 0 and retener_frio > 0:
                df.loc[idx, 'Estado_Disponibilidad'] = f"🟡 Retener {retener_frio:,d} (+1W) · Descartar {descarte_sug:,d}"
            elif descarte_sug > 0:
                df.loc[idx, 'Estado_Disponibilidad'] = f"🔴 Descarte Sugerido en Frío ({descarte_sug:,d})"
            elif retener_frio > 0:
                df.loc[idx, 'Estado_Disponibilidad'] = f"🔵 Retener en Frío +1W ({retener_frio:,d})"

            if descarte_sug >= MINIMO_COMPENSACION_ESQUEJES:
                advertencias.append({
                    'Nivel': '🔴 Descarte Sugerido en Frío',
                    'Tipo': 'warning',
                    'Mensaje': (
                        f"[{var}] excede el tope global {pct_techo_lbl}% y la demanda/espacio de {sem_enr_w1}: "
                        f"sugerido descartar {descarte_sug:,d} esquejes en Cuarto Frío (retener {retener_frio:,d} para +1W)."
                    )
                })

    return df, advertencias

def ejecutar_compensacion_inventario(
    df_inventario: pd.DataFrame,
    semana_enraizamiento: str = None,
    absorber_excedentes_a_campo: bool = True,
    db: Session = None
) -> tuple[pd.DataFrame, list[dict]]:
    """
    Aplica la regla de compensación jerárquica agronómica de la empresa:
    1. Regla Agronómica de Mínimo Media Cama (≥0.5 camas / ≥2,500 esquejes / ≥23 bandejas):
       - Si la compensación entre dos variedades no es de al menos media cama (≥2,500 esquejes), NO SE COMPENSA.
       - No se permite fraccionar camas con micro-lotes ("llenar las camas de mil variedades").
       - El volumen transferido se modula en múltiplos de media cama (0.5 camas = 2,600 esquejes) o cama completa (1.0 cama = 5,200),
         evitando sobrepasar la capacidad de las camas o generar cantidades irreales de siembra en campo.
    2. Jerarquía de compensación:
       - Nivel 1 (Flor-Color): Buscar variedades donantes con excedente ≥ media cama que compartan MISMO TIPO DE FLOR y MISMO COLOR.
       - Nivel 2 (Color): Si aún queda déficit ≥ media cama, buscar variedades donantes con excedente ≥ media cama que compartan
         MISMO COLOR (independiente de la flor).
       - Nivel 3 (Reprogramación):
         * Si déficit > 500 esquejes pero < 2,500 esquejes: No alcanza media cama; se reprograma para el plan de la siguiente semana (+1w)
           sin partir camas.
         * Si déficit ≥ 2,500 esquejes y no hubo donante viable: Se reprograma para el plan de la siguiente semana (+1w).
         * Si déficit ≤ 500 esquejes: Es despreciable (absorbido por variación de densidad en campo y buffer).
    Retorna el DataFrame con compensaciones calculadas y una lista estructurada de advertencias operativas.
    """
    if df_inventario is None or df_inventario.empty:
        return df_inventario, []

    df = df_inventario.copy()

    # Asegurar tipos numéricos
    cols_num = ["Stock_Cuarto_Frio", "Esquejes_Recepcion", "Bajas_Descartes", "Esquejes_Requeridos"]
    for c in cols_num:
        if c not in df.columns:
            df[c] = 0
        df[c] = pd.to_numeric(df[c], errors='coerce').fillna(0).astype(int)

    df['Total_Disponible'] = df['Stock_Cuarto_Frio'] + df['Esquejes_Recepcion'] - df['Bajas_Descartes']
    df['Saldo_Preliminar'] = df['Total_Disponible'] - df['Esquejes_Requeridos']
    df['Compensacion_Volumen'] = 0
    df['Reprogramado_Siguiente_Semana'] = 0

    # Variedades con excedente disponible (incluye variedades programadas y extemporáneas con saldo > 0)
    surplus = {idx: int(val) for idx, val in df[df['Saldo_Preliminar'] > 0]['Saldo_Preliminar'].items()}
    # Variedades con déficit (Saldo_Preliminar < 0)
    deficits = {idx: abs(int(val)) for idx, val in df[df['Saldo_Preliminar'] < 0]['Saldo_Preliminar'].items()}

    advertencias = []

    # Nivel 1: Mismo Flor y Mismo Color (Solo si needed >= MINIMO_COMPENSACION_ESQUEJES)
    for d_idx, needed in list(deficits.items()):
        if needed < MINIMO_COMPENSACION_ESQUEJES:
            continue
        f_d = str(df.loc[d_idx, 'Flor']).strip()
        c_d = str(df.loc[d_idx, 'Color']).strip()
        var_d = str(df.loc[d_idx, 'Variedad']).strip()

        for s_idx, sur_val in list(surplus.items()):
            if sur_val < MINIMO_COMPENSACION_ESQUEJES or s_idx == d_idx:
                continue
            f_s = str(df.loc[s_idx, 'Flor']).strip()
            c_s = str(df.loc[s_idx, 'Color']).strip()

            if f_s.lower() == f_d.lower() and c_s.lower() == c_d.lower():
                var_s = str(df.loc[s_idx, 'Variedad']).strip()
                transfer = calcular_transferencia_compensacion(needed, sur_val)
                if transfer < MINIMO_COMPENSACION_ESQUEJES:
                    continue

                surplus[s_idx] -= transfer
                needed -= transfer
                df.loc[d_idx, 'Compensacion_Volumen'] -= transfer
                df.loc[s_idx, 'Compensacion_Volumen'] += transfer

                es_extemp = int(df.loc[s_idx, 'Esquejes_Requeridos']) == 0
                tag_extemp = " (Variedad Extemporánea / No Programada)" if es_extemp else ""
                camas_eq = transfer / float(ESQUEJES_POR_CAMA_ESTANDAR)
                ban_eq = calcular_bandejas_redondeadas(transfer)

                advertencias.append({
                    'Nivel': '🟢 Flor-Color',
                    'Tipo': 'success',
                    'Mensaje': (
                        f"Déficit de {transfer:,d} esquejes ({camas_eq:.1f} camas / {ban_eq:,d} bandejas) en [{var_d}] "
                        f"compensado aumentando volumen de [{var_s}]{tag_extemp} ({f_d} - {c_d}). "
                        f"Cumple regla de mínimo media cama."
                    )
                })
                if needed < MINIMO_COMPENSACION_ESQUEJES:
                    break
        deficits[d_idx] = needed

    # Nivel 2: Mismo Color (diferente flor si aún queda déficit >= MINIMO_COMPENSACION_ESQUEJES)
    for d_idx, needed in list(deficits.items()):
        if needed < MINIMO_COMPENSACION_ESQUEJES:
            continue
        c_d = str(df.loc[d_idx, 'Color']).strip()
        var_d = str(df.loc[d_idx, 'Variedad']).strip()

        for s_idx, sur_val in list(surplus.items()):
            if sur_val < MINIMO_COMPENSACION_ESQUEJES or s_idx == d_idx:
                continue
            c_s = str(df.loc[s_idx, 'Color']).strip()

            if c_s.lower() == c_d.lower():
                var_s = str(df.loc[s_idx, 'Variedad']).strip()
                f_s = str(df.loc[s_idx, 'Flor']).strip()
                transfer = calcular_transferencia_compensacion(needed, sur_val)
                if transfer < MINIMO_COMPENSACION_ESQUEJES:
                    continue

                surplus[s_idx] -= transfer
                needed -= transfer
                df.loc[d_idx, 'Compensacion_Volumen'] -= transfer
                df.loc[s_idx, 'Compensacion_Volumen'] += transfer

                es_extemp = int(df.loc[s_idx, 'Esquejes_Requeridos']) == 0
                tag_extemp = " (Variedad Extemporánea / Suple Color)" if es_extemp else ""
                camas_eq = transfer / float(ESQUEJES_POR_CAMA_ESTANDAR)
                ban_eq = calcular_bandejas_redondeadas(transfer)

                advertencias.append({
                    'Nivel': '🟡 Mismo Color',
                    'Tipo': 'warning',
                    'Mensaje': (
                        f"Déficit de {transfer:,d} esquejes ({camas_eq:.1f} camas / {ban_eq:,d} bandejas) en [{var_d}] "
                        f"compensado aumentando volumen de [{var_s}]{tag_extemp} (Mismo Color: {c_d}, Flor: {f_s}). "
                        f"Cumple regla de mínimo media cama."
                    )
                })
                if needed < MINIMO_COMPENSACION_ESQUEJES:
                    break
        deficits[d_idx] = needed

    # Nivel 3: Reprogramación para la siguiente semana (+1w máximo, sin re-reprogramar infinitamente)
    # REGLAS DEL NEGOCIO:
    # 1. Si needed > UMBRAL_DIFERENCIA_DESPRECIABLE (500):
    #    - Lo que ya venía reprogramado desde W-1 y tampoco llegó NO se vuelve a reprogramar (tope +1w).
    #    - Solo el faltante nuevo de esta semana se reprograma para W+1.
    # 2. Si 0 < needed <= 500: Es despreciable (absorbido por margen de densidad).
    sem_eff = semana_enraizamiento or (str(df['Semana_Enraizamiento'].iloc[0]) if 'Semana_Enraizamiento' in df.columns and not df.empty else "")
    reprog_prev_map = _obtener_reprogramados_semana_anterior(sem_eff, db=db, solo_aprobada=True)

    for d_idx, needed in list(deficits.items()):
        var_d = str(df.loc[d_idx, 'Variedad']).strip()
        ya_reprog = int(reprog_prev_map.get(var_d, 0) or 0)
        reprog_nuevo = max(0, needed - ya_reprog)

        if ya_reprog > 0 and reprog_nuevo < needed:
            descartado_reprog = needed - reprog_nuevo
            advertencias.append({
                'Nivel': '⛔ Reprogramación Vencida (Máx +1w)',
                'Tipo': 'warning',
                'Mensaje': (
                    f"[{var_d}]: {descartado_reprog:,d} esquejes provenientes de reprogramación previa (+1w) "
                    f"tampoco llegaron esta semana; no se vuelven a reprogramar (límite máximo +1 semana)."
                )
            })

        if reprog_nuevo > UMBRAL_DIFERENCIA_DESPRECIABLE:
            df.loc[d_idx, 'Reprogramado_Siguiente_Semana'] = reprog_nuevo
            camas_reprog = reprog_nuevo / float(ESQUEJES_POR_CAMA_ESTANDAR)
            ban_reprog = calcular_bandejas_redondeadas(reprog_nuevo)

            if reprog_nuevo < MINIMO_COMPENSACION_ESQUEJES:
                advertencias.append({
                    'Nivel': '🔴 Reprogramado (+1w)',
                    'Tipo': 'error',
                    'Mensaje': (
                        f"Faltante de {reprog_nuevo:,d} esquejes ({camas_reprog:.2f} camas / {ban_reprog:,d} bandejas) en [{var_d}] "
                        f"no alcanza el mínimo agronómico de media cama (≥2,500 esquejes). No se compensa para evitar fraccionar "
                        f"camas con micro-lotes ('llenar las camas de mil variedades'); se reprograma para el plan de la siguiente semana."
                    )
                })
            else:
                advertencias.append({
                    'Nivel': '🔴 Reprogramado (+1w)',
                    'Tipo': 'error',
                    'Mensaje': (
                        f"Faltante crítico de {reprog_nuevo:,d} esquejes ({camas_reprog:.1f} camas / {ban_reprog:,d} bandejas) en [{var_d}] "
                        f"(≥media cama) no encontró excedentes compatibles viables (≥2,500 esquejes). Se reprograma para el plan de la siguiente semana."
                    )
                })
        elif reprog_nuevo > 0:
            advertencias.append({
                'Nivel': '⚪ En Tolerancia (≤500)',
                'Tipo': 'info',
                'Mensaje': (
                    f"Diferencia de {reprog_nuevo:,d} esquejes en [{var_d}] (≤500 esquejes) es despreciable "
                    f"y se absorbe por el margen de densidad de siembra en campo."
                )
            })

    # Recalcular valores preliminares
    df['Esquejes_Efectivos_Clavar'] = df.apply(calcular_esquejes_efectivos_clavar, axis=1)
    df['Diferencia_Saldo'] = df['Total_Disponible'] - df['Esquejes_Efectivos_Clavar']
    df['Remanente_Final'] = df['Diferencia_Saldo'].apply(lambda x: max(0, x))
    df['Bandejas_112_Disponibles'] = df['Esquejes_Efectivos_Clavar'].apply(calcular_bandejas_redondeadas)
    df['Estado_Disponibilidad'] = df.apply(calcular_estado_disponibilidad, axis=1)

    # Nivel 4: Absorción Productiva de Excedentes Restantes a Campo si hay espacio físico (<1,120 camas)
    if absorber_excedentes_a_campo and semana_enraizamiento:
        df, adv_abs = absorber_excedentes_inventario_a_campo(df, semana_enraizamiento, db=db)
        advertencias.extend(adv_abs)

    return df, advertencias

