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
    SEMANAS_ENRAIZAMIENTO,
    calcular_bandejas_redondeadas,
    calcular_dia_tentativo_enraizamiento,
    logger,
    normalizar_codigo_semana,
    restar_semanas_iso,
    sumar_semanas_iso,
    _safe_int,
    calcular_semana_siembra_desde_enraizamiento,
)


def asegurar_sincronizacion_pedido_y_plan_detallado(db: Session = None, archivo_pedido: str = "PedidoConsolidado_master.xlsx") -> None:
    """
    Verifica que la base de datos SQLite (tabla plan_aprobado_detallado) esté sincronizada
    con pedidos_consolidados de forma determinística sin depender de archivos estáticos.
    """
    from app.models.models import PlanAprobadoDetallado, PedidoConsolidado

    close_db = False
    if db is None:
        db = SessionLocal()
        close_db = True
    try:
        count_det = db.query(PlanAprobadoDetallado).count()
        count_ped = db.query(PedidoConsolidado).count()
        if count_det == 0 and count_ped > 0:
            sincronizar_plan_detallado_desde_pedido_master(db=db)
    except Exception as exc_sync_ped:
        db.rollback()
        logger.warning(f"Error en asegurar_sincronizacion_pedido_y_plan_detallado: {exc_sync_ped}")
    finally:
        if close_db:
            db.close()

def aplicar_corrimiento_fenologico_a_plan(df_det: pd.DataFrame, db: Session = None) -> pd.DataFrame:
    """
    Enriquece el plan aprobado con parámetros fenológicos y biológicos dinámicos:
    - Semana_Enraizamiento = restar_semanas_iso(Semana_Siembra, 3).
    - Semana_Pedido_MV = restar_semanas_iso(Semana_Siembra, 4).
    - Asigna dia_pico, dia_inicio y aprovechamiento biológico individual por variedad.
    - Semana_Cosecha biológica real = sumar_semanas_iso(Semana_Siembra, round(dia_pico / 7.0)).
    - Asigna el día tentativo de clavado (Lunes a Sábado) para que el pico de corte coincida
      con el JUEVES de la semana de cosecha objetivo (calcular_dia_tentativo_enraizamiento).
    - Proyecta los tallos comerciales esperados según el aprovechamiento biológico de cada variedad.
    """
    if df_det.empty:
        return df_det

    vars_db = {}
    curvas_dyn = {}
    if db is not None:
        try:
            vars_db = {v.nombre.strip().lower(): v for v in db.query(Variedad).all()}
            curvas_dyn = calcular_curvas_dinamicas(db=db)
        except Exception as exc_curv:
            logger.warning("Aviso cargando curvas dinámicas en corrimiento fenológico: %s", exc_curv)

    records = []
    for _, r in df_det.iterrows():
        v_name = str(r['Variedad']).strip()
        v_norm = v_name.lower()
        esq = _safe_int(r.get('Esquejes', 0))
        sem_s = normalizar_codigo_semana(r.get('Semana_Siembra', ''))
        sem_s_orig = int(sem_s) if sem_s.isdigit() else 0
        sem_e = restar_semanas_iso(sem_s, SEMANAS_ENRAIZAMIENTO)
        sem_p = restar_semanas_iso(sem_s, 4)

        dp = 77
        aprov = 0.806
        dia_ini = 70
        if v_name in curvas_dyn:
            dp = int(curvas_dyn[v_name].get('dia_pico', 77))
            aprov = float(curvas_dyn[v_name].get('aprov', 0.806))
            dia_ini = int(curvas_dyn[v_name].get('dia_inicio', 70))
        elif v_norm in vars_db:
            vo = vars_db[v_norm]
            dp = int(vo.dia_pico) if vo.dia_pico else 77
            aprov = float(vo.aprov_pp) if vo.aprov_pp else 0.806
            dia_ini = int(vo.dia_inicio) if vo.dia_inicio else 70

        # Semana de cosecha biológica esperada
        sem_c = sumar_semanas_iso(sem_s, int(round(dp / 7.0)))

        camas = round(esq / 5200.0, 1)
        bandejas = calcular_bandejas_redondeadas(esq)
        tallos_esp = int(round(esq * aprov))
        dia_tentativo = calcular_dia_tentativo_enraizamiento(dp)

        records.append({
            "Flor": r.get('Flor', 'Standard'),
            "Color": r.get('Color', 'Mix'),
            "Variedad": v_name,
            "Esquejes": esq,
            "Camas": camas,
            "Bandejas_112": bandejas,
            "Dia_Inicio": dia_ini,
            "Dia_Pico": dp,
            "Dia_Tentativo": dia_tentativo,
            "Aprov_PP": aprov,
            "Tallos_Esperados": tallos_esp,
            "Semana_Siembra_Original": sem_s_orig,
            "Semana_Siembra": sem_s,
            "Semana_Enraizamiento": sem_e,
            "Semana_Pedido_MV": sem_p,
            "Semana_Cosecha": sem_c,
            "Es_Corrimiento": False
        })

    return pd.DataFrame(records)

def sincronizar_plan_detallado_con_inventario_ajustado(
    semana_enraizamiento: str,
    df_inventario: pd.DataFrame,
    detailed_file: str = "Plan_Aprobado_Detallado.csv",
    db = None
) -> bool:
    """
    Sincroniza Plan_Aprobado_Detallado.csv con los esquejes efectivos a clavar y camas
    resultantes del ajuste de inventario y absorción de excedentes para esa semana.
    Asegura que los módulos de Siembras, ForeCast a 52 semanas y Ocupación operen
    con la información 100% viva y unificada.
    """
    if df_inventario is None or df_inventario.empty:
        return False
    try:
        sem_e = normalizar_codigo_semana(semana_enraizamiento)
        from app.services.database_sync_service import obtener_plan_aprobado_detallado_df, sincronizar_plan_aprobado_detallado
        df_det = obtener_plan_aprobado_detallado_df(db=db)
        if df_det.empty or 'Variedad' not in df_det.columns:
            return False

        if 'Semana_Enraizamiento' not in df_det.columns:
            df_det['Semana_Enraizamiento'] = df_det['Semana_Siembra'].apply(lambda s: restar_semanas_iso(normalizar_codigo_semana(s), SEMANAS_ENRAIZAMIENTO))

        # Sanitizar Sem_Enr_Clean convirtiendo floats '202643.0' a '202643'
        df_det['Sem_Enr_Clean'] = df_det['Semana_Enraizamiento'].apply(normalizar_codigo_semana)
        # Fallback a Sem_Siembra - 3 si Sem_Enr_Clean está vacío
        mask_empty_enr = (df_det['Sem_Enr_Clean'] == "") & ('Semana_Siembra' in df_det.columns)
        if mask_empty_enr.any():
            df_det.loc[mask_empty_enr, 'Sem_Enr_Clean'] = df_det.loc[mask_empty_enr, 'Semana_Siembra'].apply(
                lambda s: restar_semanas_iso(normalizar_codigo_semana(s), SEMANAS_ENRAIZAMIENTO)
            )

        df_det['Var_Norm'] = df_det['Variedad'].astype(str).str.strip().str.lower()

        new_rows = []
        for _, row in df_inventario.iterrows():
            v_name = str(row['Variedad']).strip()
            var_norm = v_name.lower()
            esq_efect = _safe_int(row.get('Esquejes_Efectivos_Clavar', 0))
            if esq_efect <= 0:
                continue

            camas_calc = round(esq_efect / 5200.0, 1)
            mask = (df_det['Sem_Enr_Clean'] == sem_e) & (df_det['Var_Norm'] == var_norm)
            if mask.any():
                idx = df_det[mask].index[0]
                aprov = float(df_det.at[idx, 'Aprov_PP']) if 'Aprov_PP' in df_det.columns and pd.notna(df_det.at[idx, 'Aprov_PP']) else 0.835
                df_det.at[idx, 'Esquejes'] = esq_efect
                df_det.at[idx, 'Camas'] = camas_calc
                if 'Tallos_Esperados' in df_det.columns:
                    df_det.at[idx, 'Tallos_Esperados'] = int(round(esq_efect * aprov))
            else:
                # Variedad extemporánea o adicional del inventario
                sem_s_calc = sumar_semanas_iso(sem_e, SEMANAS_ENRAIZAMIENTO)
                sem_c_calc = sumar_semanas_iso(sem_s_calc, 11)
                new_rows.append({
                    'Flor': str(row.get('Flor', 'Standard')),
                    'Color': str(row.get('Color', 'Mix')),
                    'Variedad': v_name,
                    'Semana_Cosecha': sem_c_calc,
                    'Semana_Siembra': sem_s_calc,
                    'Semana_Enraizamiento': sem_e,
                    'Semana_Pedido_MV': restar_semanas_iso(sem_s_calc, 4),
                    'Esquejes': esq_efect,
                    'Camas': camas_calc,
                    'Aprov_PP': 0.835,
                    'Tallos_Esperados': int(round(esq_efect * 0.835)),
                    'Dia_Pico': 77,
                    'Dia_Inicio': 70
                })

        if new_rows:
            df_new = pd.DataFrame(new_rows)
            df_det = pd.concat([df_det, df_new], ignore_index=True)

        df_det = df_det.drop(columns=['Sem_Enr_Clean', 'Var_Norm'], errors='ignore')

        # Sincronizar atómicamente SQLite plan_aprobado_detallado (SSOT)
        try:
            sincronizar_plan_aprobado_detallado(db=db, forzar=True, df=df_det)
        except Exception as e_sql:
            logger.warning(f"Aviso sync SQLite plan_aprobado_detallado tras inventario: {e_sql}")

        return True
    except Exception as e:
        logger.error(f"Error sincronizando Plan_Aprobado_Detallado con inventario: {e}")
        return False

