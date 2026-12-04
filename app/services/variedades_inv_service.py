# -*- coding: utf-8 -*-
"""
Servicio de Gestión de Ficha Técnica de Variedades Evaluadas y Programación Semanal de Labores (Comités INV).
Permite:
1. Cargar y persistir datos fenológicos de variedades evaluadas para informes de Comités INV,
   incluyendo Aprovechamiento comercial esperado y Corte de Luz.
2. Actualizar el parámetro agronómico 'Corte de Luz' de acuerdo a su comportamiento fenológico.
3. Generar reporte en formato Excel (.xlsx) con estilo profesional SAP Fiori Horizon.
4. Generar y exportar las dos sábanas operativas de labores de cultivo por semana:
   - Sábana 1: Programación Semanal de Desbotone (Posición Bloque-Nave-Lado-Cama, variedad, fecha siembra, fecha proyectada y matriz de días de ejecución).
   - Sábana 2: Programación Semanal de Arranques (por semana: programación de corte y camas liberadas para desmonte/rotación).
"""

import os
import io
import logging
from datetime import timedelta
from typing import Optional, Tuple
import pandas as pd
import numpy as np
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models.models import Siembra, Ubicacion, Variedad, VariedadINV

logger = logging.getLogger(__name__)

COLS_FICHA_INV = [
    "Flor", "Color", "Variedad", "Aprovechamiento", "Dia_Inicio", "Dia_Pico", 
    "Dias_Ciclo", "Span_Dias", "Dias_Desb", "Desb_Corte", 
    "Corte de Luz", "Dia_Siembra"
]


def inicializar_datos_variedades_inv(db: Optional[Session] = None) -> pd.DataFrame:
    """
    Carga el dataset de variedades INV exclusivamente desde la base de datos relacional SQLite SSOT (tabla variedades_inv).
    """
    close_db = False
    if db is None:
        db = SessionLocal()
        close_db = True
    try:
        registros = db.query(VariedadINV).order_by(VariedadINV.flor, VariedadINV.color, VariedadINV.variedad).all()
        if not registros:
            return pd.DataFrame(columns=COLS_FICHA_INV)
        data = []
        for r in registros:
            data.append({
                "Flor": r.flor,
                "Color": r.color,
                "Variedad": r.variedad,
                "Aprovechamiento": r.aprovechamiento,
                "Dia_Inicio": r.dia_inicio,
                "Dia_Pico": r.dia_pico,
                "Dias_Ciclo": r.dias_ciclo,
                "Span_Dias": r.span_dias,
                "Dias_Desb": r.dias_desb,
                "Desb_Corte": r.desb_corte,
                "Corte de Luz": r.corte_luz,
                "Dia_Siembra": r.dia_siembra
            })
        df = pd.DataFrame(data)
        return _normalizar_dataframe_inv(df)
    except Exception as e:
        logger.error(f"Error consultando variedades_inv en SQLite: {e}")
        return pd.DataFrame(columns=COLS_FICHA_INV)
    finally:
        if close_db:
            db.close()


def _normalizar_dataframe_inv(df: pd.DataFrame) -> pd.DataFrame:
    """Limpia caracteres, formatos numéricos y tipos de datos del DataFrame de Variedades INV."""
    df = df.copy()

    def _limpiar_texto(val):
        if not isinstance(val, str) or pd.isna(val):
            return val
        return val.strip()

    for col in ["Flor", "Color", "Variedad", "Dia_Siembra"]:
        if col in df.columns:
            df[col] = df[col].apply(_limpiar_texto)

    # Reemplazo de texto y tildes
    if "Variedad" in df.columns:
        df["Variedad"] = df["Variedad"].replace({"Pia Colada": "Piña Colada"})
    if "Dia_Siembra" in df.columns:
        df["Dia_Siembra"] = df["Dia_Siembra"].replace({"mircoles": "miércoles", "sbado": "sábado"})

    num_cols = ["Aprovechamiento", "Dia_Inicio", "Dia_Pico", "Dias_Ciclo", "Span_Dias", "Dias_Desb", "Desb_Corte", "Corte de Luz"]
    for col in num_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    return df


def obtener_variedades_base(db: Optional[Session] = None) -> pd.DataFrame:
    """Retorna únicamente las variedades individuales (excluyendo la fila Total/Promedio) desde SQLite."""
    df = inicializar_datos_variedades_inv(db=db)
    if df.empty:
        return df

    mask_variedad = df["Variedad"].notna() & (df["Flor"].astype(str).str.strip().str.lower() != "total")
    return df[mask_variedad].copy()


def calcular_fila_total(df_variedades: pd.DataFrame) -> dict:
    """Calcula la fila de Total / Promedios ponderados/aritméticos idéntica al estándar Fiori."""
    if df_variedades.empty:
        return {
            "Flor": "Total", "Color": None, "Variedad": None,
            "Aprovechamiento": 0.0,
            "Dia_Inicio": 0, "Dia_Pico": 0, "Dias_Ciclo": 0,
            "Span_Dias": np.nan, "Dias_Desb": 0, "Desb_Corte": np.nan,
            "Corte de Luz": 0, "Dia_Siembra": None
        }

    aprov_medio = df_variedades["Aprovechamiento"].mean() if "Aprovechamiento" in df_variedades.columns else 0.807
    dia_ini = df_variedades["Dia_Inicio"].mean()
    dia_pico = df_variedades["Dia_Pico"].mean()
    dias_ciclo = df_variedades["Dias_Ciclo"].mean()
    dias_desb = df_variedades["Dias_Desb"].mean()
    corte_luz = df_variedades["Corte de Luz"].mean()

    return {
        "Flor": "Total",
        "Color": None,
        "Variedad": None,
        "Aprovechamiento": round(float(aprov_medio), 4) if pd.notna(aprov_medio) else 0.807,
        "Dia_Inicio": int(round(dia_ini)) if pd.notna(dia_ini) else 0,
        "Dia_Pico": int(round(dia_pico)) if pd.notna(dia_pico) else 0,
        "Dias_Ciclo": int(round(dias_ciclo)) if pd.notna(dias_ciclo) else 0,
        "Span_Dias": np.nan,
        "Dias_Desb": int(round(dias_desb)) if pd.notna(dias_desb) else 0,
        "Desb_Corte": np.nan,
        "Corte de Luz": int(round(corte_luz)) if pd.notna(corte_luz) else 0,
        "Dia_Siembra": None
    }


def actualizar_parametro_corte_luz(variedad_nombre: str, nuevo_corte_luz: float, db: Optional[Session] = None) -> tuple[bool, str]:
    """
    Actualiza el parámetro agronómico 'Corte de Luz' para una variedad dada de forma atómica en SQLite:
    actualiza tanto variedades_inv.corte_luz como variedades.corte_luz en data/planeacion.db,
    e invalida la caché de Streamlit para impactar en tiempo real a toda la suite S&OP.
    """
    close_db = False
    if db is None:
        db = SessionLocal()
        close_db = True
    try:
        nombre_clean = variedad_nombre.strip()
        v_inv = db.query(VariedadINV).filter(VariedadINV.variedad.ilike(nombre_clean)).first()
        if not v_inv:
            return False, f"La variedad '{variedad_nombre}' no fue encontrada en la Ficha Técnica INV (variedades_inv)."

        v_inv.corte_luz = float(nuevo_corte_luz)

        # Sincronizar en catálogo maestro de variedades
        v_maestro = db.query(Variedad).filter(Variedad.nombre.ilike(nombre_clean)).first()
        if v_maestro:
            v_maestro.corte_luz = int(round(nuevo_corte_luz))

        db.commit()

        # Invalidar cachés S&OP de forma reactiva
        try:
            from app.core.cache_manager import invalidate_all_sop_caches
            invalidate_all_sop_caches()
        except Exception:
            pass

        return True, f"Parámetro 'Corte de Luz' actualizado a {nuevo_corte_luz:.0f} días para la variedad '{variedad_nombre}' en SQLite SSOT."
    except Exception as e:
        db.rollback()
        return False, f"Error al actualizar parámetro fenológico en SQLite: {str(e)}"
    finally:
        if close_db:
            db.close()


def _dia_semana_es(weekday_idx: int) -> str:
    dias = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]
    return dias[weekday_idx] if 0 <= weekday_idx < len(dias) else ""




def _int_or_empty(val):
    if pd.isna(val) or val == "":
        return ""
    try:
        return int(round(float(val)))
    except Exception:
        return val


# =========================================================================
# PROGRAMACIÓN SEMANAL DE LABORES: SÁBANA DE DESBOTONE Y ARRANQUES
# PLANTILLAS OFICIALES OPERATIVAS JARDINES DE CHÍA
# =========================================================================





def obtener_sabanas_labores_semanales(db, semana_target: int, anio_target: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Genera las dos sábanas operativas de labores de cultivo según las plantillas oficiales de Jardines de Chía:
    1. Programa Desbotone Semanal Jardines de Chía:
       - Columnas: Bloque, Cama, Lado, Variedad, Día_Desb, . (conteo 1), y matriz en blanco
         Día de Ejecución (lunes, martes, miércoles, jueves, viernes, sábado, Observaciones).
       - Alineada a jornadas laborales (domingos 0h -> sábado).
    2. Programa Arranques Semanal Jardines de Chía:
       - Columnas: Bloque, Cama, Lado, Variedad, . (conteo 1), Fecha Erradicación (en blanco para registro en campo).
    """
    df_inv = obtener_variedades_base()
    inv_dict = {}
    if not df_inv.empty and "Variedad" in df_inv.columns:
        inv_dict = df_inv.set_index(df_inv["Variedad"].astype(str).str.strip().str.lower()).to_dict("index")

    siembras = db.query(Siembra).join(Ubicacion).join(Variedad).all()

    records_desb = []
    records_arr = []

    for s in siembras:
        var_name = s.variedad.nombre.strip() if s.variedad else "Desconocida"
        v_key = var_name.lower()
        inv_info = inv_dict.get(v_key, {})

        dias_desb = inv_info.get("Dias_Desb", s.variedad.dias_desb if s.variedad else 61)
        if pd.isna(dias_desb) or dias_desb == 0:
            dias_desb = s.variedad.dias_desb if (s.variedad and s.variedad.dias_desb) else 61

        dia_inicio = inv_info.get("Dia_Inicio", s.variedad.dia_inicio if s.variedad else 74)
        if pd.isna(dia_inicio) or dia_inicio == 0:
            dia_inicio = s.variedad.dia_inicio if (s.variedad and s.variedad.dia_inicio) else 74

        dia_pico = inv_info.get("Dia_Pico", s.variedad.dia_pico if s.variedad else 76)
        if pd.isna(dia_pico) or dia_pico == 0:
            dia_pico = s.variedad.dia_pico if (s.variedad and s.variedad.dia_pico) else 76

        dias_ciclo = inv_info.get("Dias_Ciclo", 84)
        if pd.isna(dias_ciclo) or dias_ciclo == 0:
            dias_ciclo = int(dia_inicio) + 10

        f_siembra = s.fecha_siembra
        f_desb = f_siembra + timedelta(days=int(dias_desb))
        f_arr = f_siembra + timedelta(days=int(dia_inicio))
        f_cierre = f_siembra + timedelta(days=int(dias_ciclo))

        # Alineación a jornadas laborales en desbotone (domingos no laborables: 0h)
        obs_desb = ""
        if f_desb.weekday() == 6:
            f_desb_laboral = f_desb - timedelta(days=1)
            dia_prog = "Sábado"
            obs_desb = "Alineado a Sábado (domingo no laborable)"
        else:
            f_desb_laboral = f_desb
            dia_prog = _dia_semana_es(f_desb.weekday())

        iso_desb = f_desb_laboral.isocalendar()
        iso_arr = f_arr.isocalendar()
        iso_cierre = f_cierre.isocalendar()

        b_str = str(s.ubicacion.bloque).replace(".0", "").zfill(2)
        n_str = str(s.ubicacion.nave).replace(".0", "").zfill(2)
        l_str = str(s.ubicacion.lado).strip().upper()
        c_str = str(s.ubicacion.cama).replace(".0", "").zfill(3)
        pos = f"{b_str}-{n_str}-{l_str}-{c_str}"

        # 1. SÁBANA DE DESBOTONE
        if iso_desb[0] == anio_target and iso_desb[1] == semana_target:
            records_desb.append({
                "Bloque": b_str,
                "Cama": c_str,
                "Lado": l_str,
                "Variedad": var_name,
                "Día_Desb": dia_prog.lower(),
                "CAMAS": 1,
                ".": 1,
                "lunes": "",
                "martes": "",
                "miércoles": "",
                "jueves": "",
                "viernes": "",
                "sábado": "",
                "Observaciones": obs_desb,
                # Metadatos auxiliares
                "Ubicación": pos,
                "Nave": n_str,
                "Fecha Siembra": f_siembra.strftime("%Y-%m-%d"),
                "Fecha Proyectada Desbotone": f_desb_laboral.strftime("%Y-%m-%d"),
                "Día Proyectado": dia_prog
            })

        # 2. SÁBANA DE ARRANQUES
        es_semana_arranque = (iso_arr[0] == anio_target and iso_arr[1] == semana_target)
        es_semana_liberacion = (iso_cierre[0] == anio_target and iso_cierre[1] == semana_target)

        if es_semana_arranque or es_semana_liberacion:
            records_arr.append({
                "Bloque": b_str,
                "Cama": c_str,
                "Lado": l_str,
                "Variedad": var_name,
                "CAMAS": 1,
                ".": 1,
                "Fecha Erradicación": "",
                # Metadatos auxiliares para KPIs
                "Semana Consulta": f"S{semana_target}",
                "Ubicación": pos,
                "Nave": n_str,
                "Fecha Siembra": f_siembra.strftime("%Y-%m-%d"),
                "Plantas en Cama": int(s.plantas_sembradas),
                "Inicia Arranque Esta Semana": "Sí" if es_semana_arranque else "No",
                "Se Libera Esta Semana": "Sí" if es_semana_liberacion else "No"
            })

    df_desb = pd.DataFrame(records_desb)
    df_arr = pd.DataFrame(records_arr)

    if not df_desb.empty:
        df_desb = df_desb.sort_values(["Bloque", "Cama", "Lado"])
    if not df_arr.empty:
        df_arr = df_arr.sort_values(["Bloque", "Cama", "Lado"])

    return df_desb, df_arr




