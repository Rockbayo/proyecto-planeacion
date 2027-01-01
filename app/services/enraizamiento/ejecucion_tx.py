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
    CAVIDADES_POR_BANDEJA,
    SEMANAS_ENRAIZAMIENTO,
    calcular_bandejas_redondeadas,
    logger,
    normalizar_codigo_semana,
    restar_semanas_iso,
    sumar_semanas_iso,
    _safe_int,
    calcular_esquejes_efectivos_clavar,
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
from app.services.enraizamiento.recepcion_repo import (
    cargar_inventario_recepcion,
    guardar_inventario_recepcion,
    _obtener_reprogramados_semana_anterior,
)


def aprobar_ejecucion_y_descontar_inventario(
    semana_enraizamiento: str,
    df_ejecucion_semana: pd.DataFrame,
    df_inventario_semana: pd.DataFrame,
    db: Session = None,
) -> dict:
    """
    Aprueba la ejecución real de clavado y descuenta automáticamente los esquejes reales
    del inventario disponible de la semana en una única transacción ACID. Guarda el
    Remanente_Final y lo transfiere automáticamente como Stock_Cuarto_Frio de la siguiente semana (+1w).
    """
    if df_inventario_semana is None or df_inventario_semana.empty:
        return {"exito": False, "mensaje": "Inventario vacío"}

    session = db if db is not None else SessionLocal()
    close_sess = db is None
    try:
        from app.models.models import CierreEnraizamiento

        sem = str(semana_enraizamiento)
        sem_sig = sumar_semanas_iso(sem, 1)

        df_inv = df_inventario_semana.copy()
        df_ej = df_ejecucion_semana.copy() if df_ejecucion_semana is not None else pd.DataFrame()

        # 1. Persistir ejecución real dentro de la misma transacción
        if not df_ej.empty:
            ok_ej = guardar_ejecucion_real(df_ej, semana_enraizamiento=sem, db=session, _commit=False)
            if not ok_ej:
                raise RuntimeError("No se pudo persistir la ejecución real de enraizamiento.")

        # 2. Calcular esquejes reales clavados por variedad
        ejec_por_var = {}
        if not df_ej.empty and 'Variedad' in df_ej.columns and 'Esquejes_Reales' in df_ej.columns:
            ejec_por_var = {
                str(k).strip().lower(): int(v)
                for k, v in df_ej.groupby('Variedad')['Esquejes_Reales'].sum().items()
            }

        for idx in df_inv.index:
            var = str(df_inv.loc[idx, 'Variedad']).strip()
            var_k = var.lower()
            if var_k in ejec_por_var:
                clavados = int(ejec_por_var[var_k])
            else:
                clavados = _safe_int(df_inv.loc[idx, 'Esquejes_Efectivos_Clavar'])
            tot_disp = _safe_int(df_inv.loc[idx, 'Total_Disponible'])
            rem_final = max(0, tot_disp - clavados)
            df_inv.loc[idx, 'Esquejes_Clavados_Reales'] = clavados
            df_inv.loc[idx, 'Remanente_Final'] = rem_final
            df_inv.loc[idx, 'Estado_Aprobacion'] = "✅ Aprobado y Descontado"

        # 3. Guardar inventario dentro de la misma transacción
        ok_inv = guardar_inventario_recepcion(df_inv, semana_enraizamiento=sem, db=session, _commit=False)
        if not ok_inv:
            raise RuntimeError("No se pudo persistir el inventario de enraizamiento.")

        sem_norm = normalizar_codigo_semana(sem)
        df_inv['Semana_Enraizamiento'] = sem_norm
        if 'Variedad' in df_inv.columns:
            df_inv = df_inv.drop_duplicates(subset=['Semana_Enraizamiento', 'Variedad'], keep='last')

        # 4. Persistencia atómica en cierre_enraizamiento + rollover a siguiente semana en inventario_esquejes
        sem_int = int(sem_norm)
        session.query(CierreEnraizamiento).filter(CierreEnraizamiento.semana_enraizamiento == sem_int).delete(synchronize_session=False)
        for _, r_cierre in df_inv.iterrows():
            c_obj = CierreEnraizamiento(
                semana_enraizamiento=sem_int,
                fecha_ingreso=str(r_cierre.get('Fecha_Ingreso', date.today().strftime('%Y-%m-%d'))),
                flor=str(r_cierre.get('Flor', '')),
                color=str(r_cierre.get('Color', '')),
                variedad=str(r_cierre.get('Variedad', '')),
                stock_cuarto_frio=_safe_int(r_cierre.get('Stock_Cuarto_Frio', 0)),
                esquejes_recepcion=_safe_int(r_cierre.get('Esquejes_Recepcion', 0)),
                bajas_descartes=_safe_int(r_cierre.get('Bajas_Descartes', 0)),
                total_disponible=_safe_int(r_cierre.get('Total_Disponible', 0)),
                esquejes_requeridos=_safe_int(r_cierre.get('Esquejes_Requeridos', 0)),
                diferencia=_safe_int(r_cierre.get('Diferencia_Saldo', 0)),
                observaciones=str(r_cierre.get('Observaciones', ''))
            )
            session.add(c_obj)

        sem_sig_norm = normalizar_codigo_semana(sem_sig)
        remanentes_dict = (
            {str(k).strip().lower(): int(v) for k, v in df_inv.set_index('Variedad')['Remanente_Final'].to_dict().items()}
            if 'Variedad' in df_inv.columns else {}
        )
        inv_sig = session.query(InventarioEsquejes).filter(
            InventarioEsquejes.semana_enraizamiento == str(sem_sig_norm)
        ).all()
        for item_sig in inv_sig:
            v_s = str(item_sig.variedad or "").strip().lower()
            if v_s in remanentes_dict:
                item_sig.stock_cuarto_frio = int(remanentes_dict[v_s])
                item_sig.total_disponible = int(item_sig.stock_cuarto_frio) + int(item_sig.esquejes_recepcion or 0) - int(item_sig.bajas_descartes or 0)

        session.commit()
        try:
            sincronizar_plan_detallado_con_inventario_ajustado(sem_norm, df_inv, db=session)
        except Exception as exc_sync_aprob:
            logger.warning(f"No se pudo sincronizar plan detallado tras aprobación {sem_norm}: {exc_sync_aprob}")

        tot_clav = int(df_inv['Esquejes_Clavados_Reales'].sum())
        tot_rem = int(df_inv['Remanente_Final'].sum())
        return {
            "exito": True,
            "total_clavado": tot_clav,
            "total_remanente": tot_rem,
            "semana_siguiente": sem_sig,
            "df_inv_actualizado": df_inv
        }
    except Exception as e:
        session.rollback()
        logger.error(f"Error en aprobar_ejecucion_y_descontar_inventario: {e}")
        return {"exito": False, "mensaje": str(e)}
    finally:
        if close_sess:
            session.close()

def cargar_ejecucion_real(semana_enraizamiento: str = None, db: Session = None) -> pd.DataFrame:
    """
    Carga los registros de ejecución real de clavado/enraizamiento desde SQLite (Fuente Única de Verdad: tabla ejecucion_enraizamiento)
    con fallback a Ejecucion_Real_Enraizamiento.csv.
    """
    cols_ejec_order = [
        "Semana_Enraizamiento", "Dia_Clavado", "Fecha_Clavado", "Fecha_Siembra", "Flor", "Color",
        "Variedad", "Bloque_Destino", "Bandejas_Programadas", "Esquejes_Programados",
        "Bandejas_Reales", "Esquejes_Reales", "Camas_Reales",
        "Cumplimiento_Pct", "Semana_Siembra_Proyectada", "Estado", "Observaciones"
    ]

    try:
        session = db if db is not None else SessionLocal()
        close_sess = db is None
        try:
            q = session.query(EjecucionEnraizamiento)
            if semana_enraizamiento:
                sem_norm = normalizar_codigo_semana(semana_enraizamiento)
                q = q.filter(EjecucionEnraizamiento.semana_enraizamiento.in_([sem_norm, str(semana_enraizamiento)]))
            records = q.all()
            if records:
                rows = []
                for r in records:
                    rows.append({
                        "Semana_Enraizamiento": str(r.semana_enraizamiento),
                        "Dia_Clavado": str(r.dia_clavado or "Lunes"),
                        "Fecha_Clavado": str(r.fecha_clavado or ""),
                        "Fecha_Siembra": str(getattr(r, "fecha_siembra", "") or ""),
                        "Flor": str(r.flor or ""),
                        "Color": str(r.color or ""),
                        "Variedad": str(r.variedad or ""),
                        "Bloque_Destino": str(r.bloque_destino or "Bloque 01"),
                        "Bandejas_Programadas": int(r.bandejas_programadas or 0),
                        "Esquejes_Programados": int(r.esquejes_programados or 0),
                        "Bandejas_Reales": int(r.bandejas_reales or 0),
                        "Esquejes_Reales": int(r.esquejes_reales or 0),
                        "Camas_Reales": float(r.camas_reales or 0.0),
                        "Cumplimiento_Pct": float(r.cumplimiento_pct or 0.0),
                        "Semana_Siembra_Proyectada": str(r.semana_siembra_proyectada or ""),
                        "Estado": str(r.estado or "🔴 Pendiente"),
                        "Observaciones": str(r.observaciones or "")
                    })
                df_db = pd.DataFrame(rows)
                return df_db[[c for c in cols_ejec_order if c in df_db.columns]]
        finally:
            if close_sess:
                session.close()
    except Exception as exc_ej:
        logger.warning(f"Error en cargar_ejecucion_real: {exc_ej}")
    return pd.DataFrame(columns=[
        "Semana_Enraizamiento", "Dia_Clavado", "Fecha_Clavado", "Fecha_Siembra", "Flor", "Color",
        "Variedad", "Bloque_Destino", "Bandejas_Programadas", "Esquejes_Programados",
        "Bandejas_Reales", "Esquejes_Reales", "Camas_Reales",
        "Cumplimiento_Pct", "Semana_Siembra_Proyectada", "Estado", "Observaciones"
    ])

def guardar_ejecucion_real(df_ejecucion_semana: pd.DataFrame, semana_enraizamiento: str = None, db: Session = None, _commit: bool = True) -> bool:
    """
    Guarda o actualiza la ejecución real de enraizamiento en SQLite (tabla ejecucion_enraizamiento) de forma transaccional ACID
    y sincroniza Ejecucion_Real_Enraizamiento.csv como espejo downstream.
    Normaliza y calcula todas las métricas operativas (Bandejas, Esquejes, Cumplimiento %, Camas y Estado)
    antes de la persistencia para garantizar consistencia absoluta.
    """
    if df_ejecucion_semana is None or df_ejecucion_semana.empty:
        return False
    try:
        df_copy = df_ejecucion_semana.copy()
        sem = normalizar_codigo_semana(semana_enraizamiento if semana_enraizamiento else df_copy['Semana_Enraizamiento'].iloc[0])
        df_copy['Semana_Enraizamiento'] = sem

        # 1. Normalización y sincronización bidireccional inteligente de métricas operativas
        b_series = pd.to_numeric(df_copy['Bandejas_Reales'], errors='coerce').fillna(0).astype(int) if 'Bandejas_Reales' in df_copy.columns else pd.Series(0, index=df_copy.index)
        e_series = pd.to_numeric(df_copy['Esquejes_Reales'], errors='coerce').fillna(0).astype(int) if 'Esquejes_Reales' in df_copy.columns else pd.Series(0, index=df_copy.index)

        # Si el usuario ingresó esquejes reales directamente y bandejas es 0, inferir bandejas
        mask_e_only = (e_series > 0) & (b_series == 0)
        b_series[mask_e_only] = (e_series[mask_e_only] / float(CAVIDADES_POR_BANDEJA)).round().astype(int).clip(lower=1)

        # Si el usuario ingresó bandejas reales y esquejes es 0, calcular esquejes
        mask_b_only = (b_series > 0) & (e_series == 0)
        e_series[mask_b_only] = b_series[mask_b_only] * CAVIDADES_POR_BANDEJA

        df_copy['Bandejas_Reales'] = b_series
        df_copy['Esquejes_Reales'] = e_series
        df_copy['Camas_Reales'] = (df_copy['Esquejes_Reales'] / 5200.0).round(2)

        if 'Bandejas_Programadas' in df_copy.columns:
            df_copy['Bandejas_Programadas'] = pd.to_numeric(df_copy['Bandejas_Programadas'], errors='coerce').fillna(0).astype(int)
        else:
            df_copy['Bandejas_Programadas'] = 0

        if 'Esquejes_Programados' in df_copy.columns:
            df_copy['Esquejes_Programados'] = pd.to_numeric(df_copy['Esquejes_Programados'], errors='coerce').fillna(0).astype(int)
        else:
            df_copy['Esquejes_Programados'] = df_copy['Bandejas_Programadas'] * CAVIDADES_POR_BANDEJA

        def calc_cumpl(row):
            prog = int(row.get('Esquejes_Programados', 0))
            real = int(row.get('Esquejes_Reales', 0))
            if prog > 0:
                return round((real / prog * 100.0), 1)
            return 100.0 if real > 0 else 0.0

        df_copy['Cumplimiento_Pct'] = df_copy.apply(calc_cumpl, axis=1)

        def calc_estado(row):
            b_real = int(row.get('Bandejas_Reales', 0))
            e_real = int(row.get('Esquejes_Reales', 0))
            cump = float(row.get('Cumplimiento_Pct', 0.0))
            if b_real == 0 and e_real == 0:
                return "🔴 Pendiente"
            elif cump >= 99.0:
                return "🟢 Completo"
            else:
                return f"🟡 Parcial ({cump:.0f}%)"

        df_copy['Estado'] = df_copy.apply(calc_estado, axis=1)

        if 'Semana_Siembra_Proyectada' not in df_copy.columns or df_copy['Semana_Siembra_Proyectada'].isna().any():
            if 'Semana_Siembra' in df_copy.columns and df_copy['Semana_Siembra'].notna().all():
                df_copy['Semana_Siembra_Proyectada'] = df_copy['Semana_Siembra'].apply(normalizar_codigo_semana)
            else:
                df_copy['Semana_Siembra_Proyectada'] = sumar_semanas_iso(sem, SEMANAS_ENRAIZAMIENTO)
        else:
            df_copy['Semana_Siembra_Proyectada'] = df_copy['Semana_Siembra_Proyectada'].apply(normalizar_codigo_semana)

        # SOP-LOGIC-07b A4: fecha_clavado nunca vacía en la base. Si el tramo no trajo fecha (semana en
        # curso / fuera del horizonte), se deriva de la semana de enraizamiento + el día de clavado.
        from app.services.enraizamiento.ocupacion_banco import fecha_desde_semana_dia as _fsd
        def _deriv_fc(row):
            fc = str(row.get('Fecha_Clavado', '') or '').strip()
            if fc and fc.lower() not in ('nan', 'none', 'nat', '0', '0.0'):
                return fc[:10]
            dia = str(row.get('Dia_Clavado', 'Lunes') or 'Lunes')
            try:
                return _fsd(f"S{sem}", dia).isoformat()
            except Exception:
                return ''
        df_copy['Fecha_Clavado'] = df_copy.apply(_deriv_fc, axis=1)

        # 2. Persistencia Transaccional en SQLite (Fuente Única de Verdad)
        session = db if db is not None else SessionLocal()
        close_sess = db is None
        try:
            session.query(EjecucionEnraizamiento).filter(
                EjecucionEnraizamiento.semana_enraizamiento.in_([str(sem), normalizar_codigo_semana(sem)])
            ).delete(synchronize_session=False)

            for _, row in df_copy.iterrows():
                ej_obj = EjecucionEnraizamiento(
                    semana_enraizamiento=str(sem),
                    dia_clavado=str(row.get('Dia_Clavado', 'Lunes')),
                    fecha_clavado=str(row.get('Fecha_Clavado', '') or ''),
                    fecha_siembra=str(row.get('Fecha_Siembra', '') or ''),
                    flor=str(row.get('Flor', '')),
                    color=str(row.get('Color', '')),
                    variedad=str(row.get('Variedad', '')),
                    bloque_destino=str(row.get('Bloque_Destino', 'Bloque 01')),
                    bandejas_programadas=int(row.get('Bandejas_Programadas', 0)),
                    esquejes_programados=int(row.get('Esquejes_Programados', 0)),
                    bandejas_reales=int(row.get('Bandejas_Reales', 0)),
                    esquejes_reales=int(row.get('Esquejes_Reales', 0)),
                    camas_reales=float(row.get('Camas_Reales', 0.0)),
                    cumplimiento_pct=float(row.get('Cumplimiento_Pct', 0.0)),
                    semana_siembra_proyectada=str(row.get('Semana_Siembra_Proyectada', '')),
                    estado=str(row.get('Estado', '🔴 Pendiente')),
                    observaciones=str(row.get('Observaciones', ''))
                )
                session.add(ej_obj)
            if _commit:
                session.commit()
            else:
                session.flush()
        except Exception as e_sqlej:
            session.rollback()
            logger.error(f"Error SQLite ejecucion_enraizamiento: {e_sqlej}")
            raise
        finally:
            if close_sess:
                session.close()

        try:
            from app.core.cache_manager import invalidate_all_sop_caches
            invalidate_all_sop_caches()
        except Exception as exc_cache:
            logger.warning(f"No se pudo invalidar caché tras guardar_ejecucion_real: {exc_cache}")
        return True
    except Exception as e:
        logger.error(f"Error al guardar ejecucion real: {e}")
        return False

def precargar_ejecucion_desde_plano(res_plano: dict) -> pd.DataFrame:
    """
    Genera la planilla base para captura del ejecutado real,
    precargando los lotes programados desde el plano operativo semanal.
    """
    df_det = res_plano.get('df_plano_detallado', pd.DataFrame())
    if df_det.empty:
        return pd.DataFrame()

    _iso_now = date.today().isocalendar()
    sem_e = str(res_plano.get('semana_enraizamiento') or f"{_iso_now[0]}{_iso_now[1]:02d}")
    sem_s = str(res_plano.get('semana_siembra', sumar_semanas_iso(sem_e, SEMANAS_ENRAIZAMIENTO)))
    today_str = date.today().strftime('%Y-%m-%d')

    # Arrastrar reprogramaciones previas de la semana anterior desde SQLite (SSOT)
    sem_ant = normalizar_codigo_semana(restar_semanas_iso(sem_e, 1))
    reprogramados_previos = {}
    try:
        from app.services.database_sync_service import obtener_inventario_esquejes_df, obtener_cierre_enraizamiento_df
        for df_hist in [obtener_inventario_esquejes_df(), obtener_cierre_enraizamiento_df()]:
            if df_hist is not None and not df_hist.empty and 'Semana_Enraizamiento' in df_hist.columns:
                df_hist['Semana_Enraizamiento'] = df_hist['Semana_Enraizamiento'].astype(str).apply(normalizar_codigo_semana)
                df_ant = df_hist[df_hist['Semana_Enraizamiento'] == str(sem_ant)]
                if not df_ant.empty:
                    for _, r_a in df_ant.iterrows():
                        v = str(r_a.get('Variedad', '')).strip()
                        rep = _safe_int(r_a.get('Reprogramado_Siguiente_Semana', 0))
                        if rep > 0:
                            reprogramados_previos[v] = max(reprogramados_previos.get(v, 0), rep)
                    break
    except Exception as exc_rep:
        logger.warning("Aviso leyendo reprogramados semana anterior: %s", exc_rep)

    rows = []
    reprog_asignadas = set()
    for _, r in df_det.iterrows():
        var_name = str(r.get('Variedad', '')).strip()
        e_prog = int(r.get('Esquejes', 0))
        if var_name in reprogramados_previos and var_name not in reprog_asignadas:
            extra_rep = reprogramados_previos[var_name]
            e_prog += extra_rep
            reprog_asignadas.add(var_name)
        b_prog = int(r.get('Bandejas_112', 0))
        if var_name in reprogramados_previos:
            b_prog = calcular_bandejas_redondeadas(e_prog)
        
        # Fechas del TRAMO (del plano 07b); si no hay dato, vacío (NO la fecha de hoy).
        def _fecha(col):
            val = str(r.get(col, '') or '').strip()
            return '' if val.lower() in ('', 'nan', 'none', '0', '0.0') else val
        _fc = _fecha('Fecha_Clavado')
        _fs = _fecha('Fecha_Siembra')
        # Día definitivo: nunca 'nan' (una partida de 0 esquejes podía traer Dia_Clavado NaN).
        _dia = str(r.get('Dia_Clavado') or '').strip()
        if _dia.lower() in ('', 'nan', 'none'):
            _dia = str(r.get('Dia_Programado') or 'Lunes').strip() or 'Lunes'
        rows.append({
            "Semana_Enraizamiento": sem_e,
            "Dia_Clavado": _dia,
            "Fecha_Clavado": _fc,
            "Fecha_Siembra": _fs,
            "Flor": str(r.get('Flor', 'Standard')),
            "Color": str(r.get('Color', 'Mix')),
            "Variedad": var_name,
            "Bloque_Destino": str(r.get('Bloque_Destino', 'Bloque 01')),
            "Bandejas_Programadas": b_prog,
            "Esquejes_Programados": e_prog,
            "Bandejas_Reales": 0,
            "Esquejes_Reales": 0,
            "Camas_Reales": 0.0,
            "Cumplimiento_Pct": 0.0,
            "Semana_Siembra_Proyectada": str(r.get('Semana_Siembra', sem_s)),
            "Estado": "Pendiente",
            "Observaciones": ""
        })
    return pd.DataFrame(rows)

def cargar_historico_enraizamiento(tipo_registro: str = "cierres", db: Session = None) -> pd.DataFrame:
    """
    Carga el histórico unificado directamente desde SQLite (Fuente Única de Verdad: tablas
    'ejecucion_enraizamiento', 'inventario_esquejes' o 'cierre_enraizamiento').
    100% Relacional SQLite SSOT.
    """
    try:
        from app.core.database import SessionLocal
        from app.models.models import CierreEnraizamiento
        session = db if db is not None else SessionLocal()
        close_sess = db is None
        try:
            if "ejecuci" in tipo_registro.lower():
                df_db = cargar_ejecucion_real(semana_enraizamiento=None, db=session)
                if df_db is not None and not df_db.empty:
                    return df_db
            elif "inventario" in tipo_registro.lower() or "recepci" in tipo_registro.lower():
                df_db = cargar_inventario_recepcion(semana_enraizamiento=None, db=session)
                if df_db is not None and not df_db.empty:
                    return df_db
            else:
                # Cierres consolidados: cruzar CierreEnraizamiento (inventario) con EjecucionEnraizamiento (programado vs real)
                cierres_db = session.query(CierreEnraizamiento).all()
                df_ej_all = cargar_ejecucion_real(semana_enraizamiento=None, db=session)

                ej_agg = {}
                if df_ej_all is not None and not df_ej_all.empty:
                    df_ej_tmp = df_ej_all.copy()
                    df_ej_tmp['Semana_Enraizamiento'] = df_ej_tmp['Semana_Enraizamiento'].apply(normalizar_codigo_semana)
                    df_ej_tmp['var_key'] = df_ej_tmp['Variedad'].astype(str).str.strip().str.lower()
                    for col_n in ['Bandejas_Programadas', 'Esquejes_Programados', 'Bandejas_Reales', 'Esquejes_Reales']:
                        if col_n not in df_ej_tmp.columns:
                            df_ej_tmp[col_n] = 0
                        df_ej_tmp[col_n] = pd.to_numeric(df_ej_tmp[col_n], errors='coerce').fillna(0).astype(int)
                    grp_ej = df_ej_tmp.groupby(['Semana_Enraizamiento', 'var_key'], as_index=False).agg({
                        'Bandejas_Programadas': 'sum',
                        'Esquejes_Programados': 'sum',
                        'Bandejas_Reales': 'sum',
                        'Esquejes_Reales': 'sum'
                    })
                    for _, re in grp_ej.iterrows():
                        ej_agg[(str(re['Semana_Enraizamiento']), str(re['var_key']))] = {
                            'Bandejas_Programadas': int(re['Bandejas_Programadas']),
                            'Esquejes_Programados': int(re['Esquejes_Programados']),
                            'Bandejas_Reales': int(re['Bandejas_Reales']),
                            'Esquejes_Reales': int(re['Esquejes_Reales']),
                        }

                if cierres_db:
                    rows = []
                    for c in cierres_db:
                        sem_k = normalizar_codigo_semana(c.semana_enraizamiento)
                        var_s = str(c.variedad or '').strip()
                        ej_info = ej_agg.get((sem_k, var_s.lower()), {})
                        esq_prog = ej_info.get('Esquejes_Programados', int(c.esquejes_requeridos or 0))
                        ban_prog = ej_info.get('Bandejas_Programadas', calcular_bandejas_redondeadas(esq_prog))
                        esq_real = ej_info.get('Esquejes_Reales', 0)
                        ban_real = ej_info.get('Bandejas_Reales', calcular_bandejas_redondeadas(esq_real))
                        tot_disp = int(c.total_disponible or 0)
                        dif_ej = esq_real - esq_prog
                        cump_pct = round((esq_real / esq_prog) * 100.0, 1) if esq_prog > 0 else (100.0 if esq_real > 0 else 0.0)
                        rows.append({
                            "Semana_Enraizamiento": sem_k,
                            "Fecha_Ingreso": str(c.fecha_ingreso or ''),
                            "Flor": str(c.flor or ''),
                            "Color": str(c.color or ''),
                            "Variedad": var_s,
                            "Bandejas_Programadas": ban_prog,
                            "Esquejes_Programados": esq_prog,
                            "Bandejas_Reales": ban_real,
                            "Esquejes_Reales": esq_real,
                            "Diferencia_Ejecucion": dif_ej,
                            "Cumplimiento_Pct": cump_pct,
                            "Stock_Cuarto_Frio": int(c.stock_cuarto_frio or 0),
                            "Esquejes_Recepcion": int(c.esquejes_recepcion or 0),
                            "Bajas_Descartes": int(c.bajas_descartes or 0),
                            "Total_Disponible": tot_disp,
                            "Esquejes_Requeridos": int(c.esquejes_requeridos or 0),
                            "Diferencia_Saldo": int(c.diferencia or 0),
                            "Remanente_Final": max(0, tot_disp - esq_real),
                            "Observaciones": str(c.observaciones or '')
                        })
                    df_res = pd.DataFrame(rows)
                    if not df_res.empty:
                        return df_res
        finally:
            if close_sess:
                session.close()
    except Exception as e_sql:
        logger.warning(f"Error consultando histórico en SQLite: {e_sql}")

    # Fallback downstream si aún no existen registros
    try:
        from app.services.database_sync_service import (
            obtener_ejecucion_enraizamiento_df,
            obtener_inventario_esquejes_df,
            obtener_cierre_enraizamiento_df,
        )
        if "ejecuci" in tipo_registro.lower():
            df = obtener_ejecucion_enraizamiento_df(db=db)
        elif "inventario" in tipo_registro.lower() or "recepci" in tipo_registro.lower():
            df = obtener_inventario_esquejes_df(db=db)
        else:
            df = obtener_cierre_enraizamiento_df(db=db)
        if df is not None and not df.empty and 'Semana_Enraizamiento' in df.columns:
            df['Semana_Enraizamiento'] = df['Semana_Enraizamiento'].apply(normalizar_codigo_semana)
        return df if df is not None else pd.DataFrame()
    except Exception as e:
        logger.error(f"Error al cargar historico ({tipo_registro}): {e}")
        return pd.DataFrame()

def guardar_correccion_historica(
    tipo_registro: str,
    df_corregido: pd.DataFrame,
    semana: str = None,
    db: Session = None,
    actor: tuple[str, str, str] | None = None,
) -> bool:
    """
    Guarda o actualiza registros históricos directamente en SQLite (SSOT) aplicando idempotencia estricta,
    bloqueo sobre semanas aprobadas/cerradas sin reapertura formal y trazabilidad en bitácora de auditoría.
    """
    if df_corregido is None or df_corregido.empty:
        return False
    session = db if db is not None else SessionLocal()
    close_sess = db is None
    try:
        from app.models.models import CierreEnraizamiento
        from app.services.auditoria_service import registrar_evento_auditoria

        df_copy = df_corregido.copy()
        if 'Semana_Enraizamiento' in df_copy.columns:
            df_copy['Semana_Enraizamiento'] = df_copy['Semana_Enraizamiento'].apply(normalizar_codigo_semana)

        sems_target = [normalizar_codigo_semana(s) for s in df_copy['Semana_Enraizamiento'].dropna().unique()] if 'Semana_Enraizamiento' in df_copy.columns else []
        if not sems_target and semana and str(semana).strip() not in ['(Todas las Semanas)', '']:
            sems_target = [normalizar_codigo_semana(semana)]

        for s in sems_target:
            if not str(s).strip().isdigit():
                continue
            tiene_cierre = session.query(CierreEnraizamiento).filter(
                CierreEnraizamiento.semana_enraizamiento == int(s)
            ).first() is not None
            if tiene_cierre or es_semana_aprobada(s, None, session):
                raise ValueError(f"La semana S{s} está aprobada y cerrada; requiere reapertura formal antes de corregir.")

        if "ejecuci" in tipo_registro.lower():
            for s in sems_target:
                sub = df_copy[df_copy['Semana_Enraizamiento'] == s] if 'Semana_Enraizamiento' in df_copy.columns else df_copy
                if not guardar_ejecucion_real(sub, semana_enraizamiento=s, db=session, _commit=False):
                    raise RuntimeError(f"No se pudo corregir ejecución histórica para S{s}")
        elif "inventario" in tipo_registro.lower() or "recepci" in tipo_registro.lower():
            for s in sems_target:
                sub = df_copy[df_copy['Semana_Enraizamiento'] == s] if 'Semana_Enraizamiento' in df_copy.columns else df_copy
                if not guardar_inventario_recepcion(sub, semana_enraizamiento=s, db=session, _commit=False):
                    raise RuntimeError(f"No se pudo corregir inventario histórico para S{s}")
        else:
            for s in sems_target:
                if not str(s).strip().isdigit():
                    continue
                sub = df_copy[df_copy['Semana_Enraizamiento'] == s] if 'Semana_Enraizamiento' in df_copy.columns else df_copy
                session.query(CierreEnraizamiento).filter(CierreEnraizamiento.semana_enraizamiento == int(s)).delete(synchronize_session=False)
                for _, r_c in sub.iterrows():
                    session.add(CierreEnraizamiento(
                        semana_enraizamiento=int(s),
                        fecha_ingreso=str(r_c.get('Fecha_Ingreso', date.today().strftime('%Y-%m-%d'))),
                        flor=str(r_c.get('Flor', '')),
                        color=str(r_c.get('Color', '')),
                        variedad=str(r_c.get('Variedad', '')),
                        stock_cuarto_frio=_safe_int(r_c.get('Stock_Cuarto_Frio', 0)),
                        esquejes_recepcion=_safe_int(r_c.get('Esquejes_Recepcion', 0)),
                        bajas_descartes=_safe_int(r_c.get('Bajas_Descartes', 0)),
                        total_disponible=_safe_int(r_c.get('Total_Disponible', 0)),
                        esquejes_requeridos=_safe_int(r_c.get('Esquejes_Requeridos', 0)),
                        diferencia=_safe_int(r_c.get('Diferencia_Saldo', 0)),
                        observaciones=str(r_c.get('Observaciones', ''))
                    ))
        session.commit()
        registrar_evento_auditoria(
            session,
            *(actor or ("sistema", "Sistema", "Sistema")),
            f"Corrección histórica Enraizamiento ({tipo_registro}) S{','.join(sems_target)}",
        )
        return True
    except ValueError:
        session.rollback()
        raise
    except Exception as e:
        session.rollback()
        logger.error(f"Error en guardar_correccion_historica: {e}")
        return False
    finally:
        if close_sess:
            session.close()

