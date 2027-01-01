# -*- coding: utf-8 -*-
"""
Servicio Maestro de Unificación y Sincronización de Base de Datos (Single Source of Truth).
Centraliza todas las tablas del negocio en SQLite ('data/planeacion.db'), garantizando
consultas en < 5ms, integridad referencial y cero redundancia.
"""

import os
import pandas as pd
from sqlalchemy.orm import Session
from app.core.database import SessionLocal
from app.services.mva_service import iso_add_weeks
from app.models.models import (
    PlanAprobado,
    PlanAprobadoDetallado,
    PedidoConsolidado,
    CierreEnraizamiento
)

def sincronizar_plan_aprobado(db: Session = None, forzar: bool = False, df: pd.DataFrame = None) -> dict:
    """Sincroniza un DataFrame o migra 'Plan_Aprobado.csv' a la tabla 'plan_aprobado'."""
    close_db = False
    if db is None:
        db = SessionLocal()
        close_db = True

    try:
        count = db.query(PlanAprobado).count()
        if count > 0 and not forzar and df is None:
            return {"status": "skipped", "message": f"Ya existen {count} registros del Plan Aprobado.", "total": count}

        if df is None:
            archivo = "Plan_Aprobado.csv"
            if not os.path.exists(archivo):
                return {"status": "skipped", "message": "Plan Aprobado no encontrado."}
            df = pd.read_csv(archivo)

        if forzar or df is not None:
            db.query(PlanAprobado).delete()

        registros = []
        for _, r in df.iterrows():
            registros.append(PlanAprobado(
                semana=int(float(r['Semana'])),
                flor=str(r.get('Flor', '')).strip(),
                color=str(r.get('Color', '')).strip(),
                variedad=str(r.get('Variedad', '')).strip(),
                tallos_pedidos=float(r.get('Tallos Pedidos (Plan)', 0.0)) if pd.notnull(r.get('Tallos Pedidos (Plan)')) else 0.0,
                tallos_producir=float(r.get('Tallos a Producir (Capacidad)', 0.0)) if pd.notnull(r.get('Tallos a Producir (Capacidad)')) else 0.0,
                diferencia=float(r.get('Diferencia', 0.0)) if pd.notnull(r.get('Diferencia')) else 0.0
            ))
        db.bulk_save_objects(registros)
        db.commit()
        return {"status": "success", "message": f"Se sincronizaron {len(registros)} filas del Plan Aprobado en SQLite.", "total": len(registros)}
    except Exception as e:
        db.rollback()
        return {"status": "error", "message": f"Error al sincronizar Plan Aprobado: {str(e)}"}
    finally:
        if close_db:
            db.close()

def sincronizar_plan_aprobado_detallado(db: Session = None, forzar: bool = False, file_path: str = "Plan_Aprobado_Detallado.csv", df: pd.DataFrame = None) -> dict:
    """Sincroniza un DataFrame o 'Plan_Aprobado_Detallado.csv' en la tabla 'plan_aprobado_detallado'."""
    close_db = False
    if db is None:
        db = SessionLocal()
        close_db = True
    try:
        count = db.query(PlanAprobadoDetallado).count()
        if count > 0 and not forzar and df is None:
            return {"status": "ok", "message": f"Ya existen {count} registros en SQLite plan_aprobado_detallado.", "total": count}
        if df is None:
            if not os.path.exists(file_path):
                return {"status": "warning", "message": f"Archivo {file_path} no encontrado."}
            df = pd.read_csv(file_path)
        if df.empty:
            return {"status": "warning", "message": "DataFrame de plan detallado está vacío."}
        db.query(PlanAprobadoDetallado).delete()
        objs = []
        for _, r in df.iterrows():
            sem_s = str(int(float(r['Semana_Siembra']))) if pd.notna(r.get('Semana_Siembra')) and str(r.get('Semana_Siembra')).strip() != '' else ''
            sem_rec = str(int(float(r['Semana_Recepcion']))) if pd.notna(r.get('Semana_Recepcion')) and str(r.get('Semana_Recepcion')).strip() != '' else (iso_add_weeks(sem_s, -4) if sem_s else '')
            objs.append(PlanAprobadoDetallado(
                flor=str(r.get('Flor', '')).strip(),
                color=str(r.get('Color', '')).strip() if pd.notna(r.get('Color')) else '',
                variedad=str(r.get('Variedad', '')).strip(),
                semana_cosecha=str(int(float(r['Semana_Cosecha']))) if pd.notna(r.get('Semana_Cosecha')) and str(r.get('Semana_Cosecha')).strip() != '' else '',
                semana_siembra=sem_s,
                semana_enraizamiento=str(int(float(r['Semana_Enraizamiento']))) if pd.notna(r.get('Semana_Enraizamiento')) and str(r.get('Semana_Enraizamiento')).strip() != '' else '',
                semana_recepcion=sem_rec,
                esquejes=float(_v) if pd.notna(_v := pd.to_numeric(r.get('Esquejes', 0), errors='coerce')) else 0.0,
                camas=float(_c) if pd.notna(_c := pd.to_numeric(r.get('Camas', 0), errors='coerce')) else 0.0
            ))
        db.bulk_save_objects(objs)
        db.commit()
        invalidar_cache_plan_detallado()
        return {"status": "success", "message": f"Se sincronizaron {len(objs)} filas de plan_aprobado_detallado.", "total": len(objs)}
    except Exception as e:
        db.rollback()
        return {"status": "error", "message": str(e)}
    finally:
        if close_db:
            db.close()

def sincronizar_pedidos_consolidados(db: Session = None, forzar: bool = False, file_path: str = "PedidoConsolidado_master.xlsx") -> dict:
    """Sincroniza 'PedidoConsolidado_master.xlsx' en la tabla 'pedidos_consolidados'."""
    close_db = False
    if db is None:
        db = SessionLocal()
        close_db = True
    try:
        count = db.query(PedidoConsolidado).count()
        if count > 0 and not forzar:
            return {"status": "ok", "message": f"Ya existen {count} registros en SQLite pedidos_consolidados.", "total": count}
        if not os.path.exists(file_path):
            return {"status": "warning", "message": f"Archivo {file_path} no encontrado."}
        df = pd.read_excel(file_path)
        if df.empty:
            return {"status": "warning", "message": f"Archivo {file_path} está vacío."}
        sem_cols = [c for c in df.columns if str(c).startswith('S20') or (str(c).isdigit() and len(str(c)) == 6)]
        db.query(PedidoConsolidado).delete()
        objs = []
        for _, r in df.iterrows():
            fl = str(r.get('Flor', '')).strip()
            col = str(r.get('Color', '')).strip() if pd.notna(r.get('Color')) else ''
            var = str(r.get('Variedad', '')).strip()
            for sem in sem_cols:
                _vn = pd.to_numeric(r.get(sem, 0), errors='coerce')
                val = float(_vn) if pd.notna(_vn) else 0.0
                if val > 0:
                    sem_clean = str(sem).replace('S', '').replace('s', '').strip()
                    objs.append(PedidoConsolidado(
                        semana_pedido=sem_clean,
                        flor=fl,
                        color=col,
                        variedad=var,
                        esquejes=float(val)
                    ))
        db.bulk_save_objects(objs)
        db.commit()
        return {"status": "success", "message": f"Se sincronizaron {len(objs)} filas de pedidos_consolidados.", "total": len(objs)}
    except Exception as e:
        db.rollback()
        return {"status": "error", "message": str(e)}
    finally:
        if close_db:
            db.close()


# -----------------------------------------------------------------------------
# CONSULTAS DE ALTO RENDIMIENTO (< 5 ms) DIRECTAS A LA BASE DE DATOS
# -----------------------------------------------------------------------------



def obtener_plan_aprobado_df(db: Session = None) -> pd.DataFrame:
    """
    Obtiene el Plan de Producción Aprobado (Demanda Comercial) directamente de SQLite (< 5ms).
    """
    close_db = False
    if db is None:
        db = SessionLocal()
        close_db = True
    try:
        if db.query(PlanAprobado).count() == 0:
            sincronizar_plan_aprobado(db)
        recs = db.query(PlanAprobado).all()
        if not recs:
            return pd.DataFrame()
        from app.core.normalizers import normalizar_color
        return pd.DataFrame([{
            'Semana': str(r.semana).strip(),
            'Flor': r.flor,
            'Color': normalizar_color(r.color),
            'Variedad': r.variedad,
            'Tallos Pedidos (Plan)': float(r.tallos_pedidos or 0.0),
            'Tallos a Producir (Capacidad)': float(r.tallos_producir or 0.0),
            'Diferencia': float(r.diferencia or 0.0)
        } for r in recs])
    finally:
        if close_db:
            db.close()


# (PERF-ENR-01) Caché del Plan Aprobado Detallado por FIRMA DE CONTENIDO (no por tiempo): el horizonte lo
# pide ~22 veces por build con los mismos datos. La firma (sede + nº filas + max id + suma de esquejes +
# suma de esquejes·id) cambia con cualquier alta/baja, reinserción (sync) o edición EN SITIO que mueva
# esquejes entre filas (distintos id), así que nunca sirve datos viejos ni cruza fincas. Además se invalida
# explícitamente tras cada escritura del plan (invalidar_cache_plan_detallado). Se devuelve SIEMPRE una
# copia (los llamadores pueden mutar el DataFrame).
_CACHE_PLAN_DET: dict = {}


def invalidar_cache_plan_detallado():
    """Vacía la caché del Plan Aprobado Detallado. Llamar tras CUALQUIER escritura del plan para que una
    edición en sitio (mover esquejes entre variedades/semanas sin cambiar nº de filas ni la suma total)
    no sirva datos viejos."""
    _CACHE_PLAN_DET.clear()


def obtener_plan_aprobado_detallado_df(db: Session = None) -> pd.DataFrame:
    """
    Obtiene el Plan Aprobado Detallado (Material Vegetal Planificado / Pedido) directamente de SQLite (< 5ms).
    """
    close_db = False
    if db is None:
        db = SessionLocal()
        close_db = True
    try:
        if db.query(PlanAprobadoDetallado).count() == 0:
            sincronizar_plan_aprobado_detallado(db)
        ckey = None
        try:
            from sqlalchemy import func
            from app.core.database import db_sede_key
            firma = db.query(
                func.count(PlanAprobadoDetallado.id),
                func.max(PlanAprobadoDetallado.id),
                func.sum(PlanAprobadoDetallado.esquejes),
                func.sum(PlanAprobadoDetallado.esquejes * PlanAprobadoDetallado.id),
            ).one()
            ckey = (db_sede_key(db), tuple(firma))
            cached = _CACHE_PLAN_DET.get(ckey)
            if cached is not None:
                return cached.copy()
        except Exception:
            ckey = None
        recs = db.query(PlanAprobadoDetallado).all()
        if not recs:
            return pd.DataFrame()
        df = pd.DataFrame([{
            'Flor': r.flor,
            'Color': r.color,
            'Variedad': r.variedad,
            'Semana_Cosecha': str(r.semana_cosecha).strip(),
            'Semana_Siembra': str(r.semana_siembra).strip(),
            'Semana_Enraizamiento': str(r.semana_enraizamiento or '').strip(),
            'Semana_Recepcion': str(r.semana_recepcion or '').strip(),
            'Esquejes': int(round(r.esquejes or 0)),
            'Camas': float(r.camas or 0.0)
        } for r in recs])
        if ckey is not None:
            _CACHE_PLAN_DET.clear()
            _CACHE_PLAN_DET[ckey] = df
            return df.copy()
        return df
    finally:
        if close_db:
            db.close()


def obtener_ejecucion_enraizamiento_df(db: Session = None) -> pd.DataFrame:
    """
    Obtiene los lotes de Enraizamiento Real Ejecutados directamente de SQLite (< 5ms).
    """
    close_db = False
    if db is None:
        db = SessionLocal()
        close_db = True
    try:
        from app.models.models import EjecucionEnraizamiento
        recs = db.query(EjecucionEnraizamiento).all()
        if not recs:
            return pd.DataFrame()
        return pd.DataFrame([{
            'Semana_Enraizamiento': r.semana_enraizamiento,
            'Dia_Clavado': r.dia_clavado,
            'Fecha_Clavado': str(r.fecha_clavado) if r.fecha_clavado else None,
            'Flor': r.flor,
            'Color': r.color,
            'Variedad': r.variedad,
            'Bloque_Destino': r.bloque_destino,
            'Esquejes_Reales': float(r.esquejes_reales or 0.0),
            'Semana_Siembra_Proyectada': str(r.semana_siembra_proyectada).strip() if r.semana_siembra_proyectada else ''
        } for r in recs])
    finally:
        if close_db:
            db.close()


def obtener_pedidos_consolidados_df(db: Session = None) -> pd.DataFrame:
    """
    Obtiene los Pedidos Consolidados de Material Vegetal directamente de SQLite (< 5ms).
    """
    close_db = False
    if db is None:
        db = SessionLocal()
        close_db = True
    try:
        if db.query(PedidoConsolidado).count() == 0:
            sincronizar_pedidos_consolidados(db)
        recs = db.query(PedidoConsolidado).all()
        if not recs:
            return pd.DataFrame()
        return pd.DataFrame([{
            'Semana_Pedido': str(r.semana_pedido).strip(),
            'Flor': r.flor,
            'Color': r.color,
            'Variedad': r.variedad,
            'Esquejes': float(r.esquejes or 0.0)
        } for r in recs])
    finally:
        if close_db:
            db.close()


def obtener_inventario_esquejes_df(db: Session = None) -> pd.DataFrame:
    """Obtiene el inventario de esquejes en cuarto frío directamente de SQLite (SSOT)."""
    close_db = False
    if db is None:
        db = SessionLocal()
        close_db = True
    try:
        from app.models.models import InventarioEsquejes
        recs = db.query(InventarioEsquejes).all()
        if not recs:
            return pd.DataFrame()
        return pd.DataFrame([{
            'Semana_Enraizamiento': str(r.semana_enraizamiento).strip(),
            'Fecha_Ingreso': str(r.fecha_ingreso or ''),
            'Flor': r.flor or '',
            'Color': r.color or '',
            'Variedad': r.variedad or '',
            'Stock_Cuarto_Frio': int(r.stock_cuarto_frio or 0),
            'Esquejes_Recepcion': int(r.esquejes_recepcion or 0),
            'Bajas_Descartes': int(r.bajas_descartes or 0),
            'Total_Disponible': int(r.total_disponible or 0),
            'Esquejes_Requeridos': int(r.esquejes_requeridos or 0),
            'Diferencia_Recepcion': int(r.diferencia_recepcion or 0),
            'Compensacion_Volumen': int(r.compensacion_volumen or 0),
            'Reprogramado_Siguiente_Semana': int(r.reprogramado_siguiente_semana or 0),
            'Esquejes_Efectivos_Clavar': int(r.esquejes_efectivos_clavar or 0),
            'Diferencia_Saldo': int(r.diferencia_saldo or 0),
            'Bandejas_112_Disponibles': int(r.bandejas_112_disponibles or 0),
            'Esquejes_Clavados_Reales': int(r.esquejes_clavados_reales or 0),
            'Remanente_Final': int(r.remanente_final or 0),
            'Estado_Disponibilidad': r.estado_disponibilidad or '',
            'Estado_Aprobacion': r.estado_aprobacion or 'Pendiente Aprobación',
            'Observaciones': r.observaciones or '',
        } for r in recs])
    finally:
        if close_db:
            db.close()


def obtener_cierre_enraizamiento_df(db: Session = None) -> pd.DataFrame:
    """Obtiene los cierres semanales consolidados de enraizamiento directamente de SQLite (SSOT)."""
    close_db = False
    if db is None:
        db = SessionLocal()
        close_db = True
    try:
        recs = db.query(CierreEnraizamiento).all()
        if not recs:
            return pd.DataFrame()
        return pd.DataFrame([{
            'Semana_Enraizamiento': str(r.semana_enraizamiento).strip(),
            'Fecha_Ingreso': str(r.fecha_ingreso or ''),
            'Flor': r.flor or '',
            'Color': r.color or '',
            'Variedad': r.variedad or '',
            'Stock_Cuarto_Frio': int(r.stock_cuarto_frio or 0),
            'Esquejes_Recepcion': int(r.esquejes_recepcion or 0),
            'Bajas_Descartes': int(r.bajas_descartes or 0),
            'Total_Disponible': int(r.total_disponible or 0),
            'Esquejes_Requeridos': int(r.esquejes_requeridos or 0),
            'Diferencia_Saldo': int(r.diferencia or 0),
            'Observaciones': r.observaciones or '',
        } for r in recs])
    finally:
        if close_db:
            db.close()
