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


def exportar_excel_comite_inv(df_variedades: pd.DataFrame) -> bytes:
    """
    Genera un archivo Excel (.xlsx) estilizado 100% SAP Fiori Horizon para Comités INV:
    - Cabecera azul corporativo Fiori (#0057D2) con texto blanco.
    - Columna 'Aprovechamiento' con formato porcentual y fondo verde suave Fiori (#ECFDF5).
    - Columna 'Corte de Luz' resaltada en amarillo suave (#FEF9C3) con texto ámbar.
    - Fila inferior de 'Total / Promedio' con fondo azul cielo (#BAE6FD) y negrita.
    """
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Ficha_Tecnica_INV"

    headers = [
        "Flor", "Color", "Variedad", "Aprovechamiento", "Dia_Inicio", "Dia_Pico", 
        "Dias_Ciclo", "Span_Dias", "Dias_Desb", "Desb_Corte", 
        "Corte de Luz", "Dia_Siembra"
    ]
    ws.append(headers)

    font_header = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    fill_header = PatternFill(start_color="0057D2", end_color="0057D2", fill_type="solid")
    align_header = Alignment(horizontal="center", vertical="center", wrap_text=True)

    font_data = Font(name="Calibri", size=10, bold=False, color="131E29")
    fill_aprov = PatternFill(start_color="ECFDF5", end_color="ECFDF5", fill_type="solid")
    font_aprov = Font(name="Calibri", size=10, bold=True, color="047857")

    fill_corte_luz = PatternFill(start_color="FEF9C3", end_color="FEF9C3", fill_type="solid")
    font_corte_luz = Font(name="Calibri", size=10, bold=True, color="854D0E")

    font_total = Font(name="Calibri", size=11, bold=True, color="003A8C")
    fill_total = PatternFill(start_color="BAE6FD", end_color="BAE6FD", fill_type="solid")

    thin_border_side = Side(style="thin", color="CBD5E1")
    border_cell = Border(left=thin_border_side, right=thin_border_side, top=thin_border_side, bottom=thin_border_side)

    ws.row_dimensions[1].height = 25
    for col_idx, col_name in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.font = font_header
        cell.fill = fill_header
        cell.alignment = align_header
        cell.border = border_cell

    df_limpio = df_variedades.copy()
    if "Variedad" in df_limpio.columns:
        df_limpio = df_limpio[df_limpio["Flor"].astype(str).str.strip().str.lower() != "total"]

    for row_idx, r in enumerate(df_limpio.itertuples(index=False), start=2):
        ws.row_dimensions[row_idx].height = 19
        aprov_val = getattr(r, "Aprovechamiento", None)
        aprov_num = float(aprov_val) if (pd.notna(aprov_val) and aprov_val != "") else None

        row_vals = [
            getattr(r, "Flor", ""),
            getattr(r, "Color", ""),
            getattr(r, "Variedad", ""),
            aprov_num if aprov_num is not None else "",
            _int_or_empty(getattr(r, "Dia_Inicio", "")),
            _int_or_empty(getattr(r, "Dia_Pico", "")),
            _int_or_empty(getattr(r, "Dias_Ciclo", "")),
            _int_or_empty(getattr(r, "Span_Dias", "")),
            _int_or_empty(getattr(r, "Dias_Desb", "")),
            _int_or_empty(getattr(r, "Desb_Corte", "")),
            _int_or_empty(getattr(r, "Corte_de_Luz", getattr(r, "Corte de Luz", ""))),
            getattr(r, "Dia_Siembra", "")
        ]
        ws.append(row_vals)

        for col_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=row_idx, column=col_idx)
            cell.font = font_data
            cell.border = border_cell

            # Alineación y formatos
            if col_idx == 4: # Aprovechamiento
                cell.fill = fill_aprov
                cell.font = font_aprov
                cell.number_format = "0.0%"
                cell.alignment = Alignment(horizontal="right", vertical="center")
            elif col_idx in [5, 6, 7, 8, 9, 10]: # Fenología
                cell.alignment = Alignment(horizontal="right", vertical="center")
            elif col_idx == 11: # Corte de Luz
                cell.fill = fill_corte_luz
                cell.font = font_corte_luz
                cell.alignment = Alignment(horizontal="center", vertical="center")
            else:
                cell.alignment = Alignment(horizontal="left", vertical="center")

    # Fila de Total / Promedios
    total_dict = calcular_fila_total(df_limpio)
    total_row_idx = ws.max_row + 1
    ws.row_dimensions[total_row_idx].height = 22

    total_vals = [
        "Total",
        "",
        "",
        total_dict["Aprovechamiento"],
        total_dict["Dia_Inicio"],
        total_dict["Dia_Pico"],
        total_dict["Dias_Ciclo"],
        "",
        total_dict["Dias_Desb"],
        "",
        total_dict["Corte de Luz"],
        ""
    ]
    ws.append(total_vals)

    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=total_row_idx, column=col_idx)
        cell.font = font_total
        cell.fill = fill_total
        cell.border = border_cell
        if col_idx == 4:
            cell.number_format = "0.0%"
            cell.alignment = Alignment(horizontal="right", vertical="center")
        elif col_idx in [5, 6, 7, 9, 11]:
            cell.alignment = Alignment(horizontal="right" if col_idx != 11 else "center", vertical="center")
        else:
            cell.alignment = Alignment(horizontal="left", vertical="center")

    for col in ws.columns:
        max_len = 0
        col_letter = get_column_letter(col[0].column)
        for cell in col:
            val_str = str(cell.value or "")
            if len(val_str) > max_len:
                max_len = len(val_str)
        ws.column_dimensions[col_letter].width = max(max_len + 4, 12)

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    return output.getvalue()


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

def calcular_fila_total_desbotone(df_desb: pd.DataFrame) -> dict:
    """Calcula la fila de totales consolidada para el Programa Desbotone Semanal Jardines de Chía."""
    tot_camas = len(df_desb) if df_desb is not None else 0
    ops = round(tot_camas / 42.0, 1)

    return {
        "Bloque": "Total",
        "Cama": "",
        "Lado": "",
        "Variedad": f"{tot_camas} Camas",
        "Día_Desb": "",
        "CAMAS": tot_camas,
        ".": tot_camas,
        "lunes": "",
        "martes": "",
        "miércoles": "",
        "jueves": "",
        "viernes": "",
        "sábado": "",
        "Observaciones": f"Total: {tot_camas} Camas (~{tot_camas} h MO | ~{ops} operarios)",
        # Campos de compatibilidad interna para vistas previas
        "Ubicación": "TOTAL",
        "Fecha Siembra": "",
        "Fecha Proyectada Desbotone": f"{tot_camas} Horas MO",
        "Día Proyectado": f"~{ops} Op.",
        "Fuera de Semana": ""
    }


def calcular_fila_total_arranques(df_arr: pd.DataFrame) -> dict:
    """Calcula la fila de totales consolidada para el Programa Arranques Semanal Jardines de Chía."""
    tot_camas = len(df_arr) if df_arr is not None else 0
    tot_plantas = int(df_arr["Plantas en Cama"].sum()) if (df_arr is not None and "Plantas en Cama" in df_arr.columns) else 0

    return {
        "Bloque": "Total",
        "Cama": "",
        "Lado": "",
        "Variedad": f"{tot_camas} Camas",
        "CAMAS": tot_camas,
        ".": tot_camas,
        "Fecha Erradicación": f"Total: {tot_camas} Camas a erradicar",
        # Campos de compatibilidad interna para vistas previas
        "Semana Consulta": "TOTAL",
        "Ubicación": f"{tot_camas} Camas",
        "Fecha Siembra": "",
        "Plantas en Cama": tot_plantas,
        "Fecha de Arranque": "",
        "Observaciones": f"Total camas: {tot_camas}",
        "Inicia Arranque Esta Semana": "",
        "Se Libera Esta Semana": ""
    }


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


def exportar_excel_sabana_desbotone(df_desb: pd.DataFrame, semana: int, anio: int) -> bytes:
    """
    Genera el archivo Excel idéntico al 'Programa Desbotone Semanal Jardines de Chía':
    - Título superior centrado en fila 1.
    - Indicador de filtro 'Sem_Desb' con formato YYYYWW en celda verde suave.
    - Encabezado agrupado: Bloque, Cama, Lado, Variedad, Día_Desb, . y 'Día de Ejecución' (lunes a sábado + Observaciones).
    - Celdas con cuadrícula completa para verificación en campo y fila totalizadora al final.
    """
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = f"Desbotone_S{semana}_{anio}"
    ws.views.sheetView[0].showGridLines = True

    # 1. TÍTULO EN FILA 1
    ws.merge_cells("A1:M1")
    cell_title = ws["A1"]
    try:
        from app.core.config_provider import get_config
        nom_finca = get_config().brand.nombre_comercial
    except Exception:
        nom_finca = "Jardines de Chía"
    cell_title.value = f"Programa Desbotone Semanal {nom_finca}"
    cell_title.font = Font(name="Segoe UI", size=13, bold=True, color="000000")
    cell_title.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 28

    # 2. FILTRO SEM_DESB EN FILA 2 (ej. 202652)
    ws["A2"] = "Sem_Desb"
    ws["B2"] = f"{anio}{semana:02d}"
    fill_filter = PatternFill(start_color="D9EAD3", end_color="D9EAD3", fill_type="solid")
    font_filter = Font(name="Segoe UI", size=10, bold=True, color="145A32")
    thin_green = Border(
        left=Side(style="thin", color="82E0AA"),
        right=Side(style="thin", color="82E0AA"),
        top=Side(style="thin", color="82E0AA"),
        bottom=Side(style="thin", color="82E0AA")
    )
    for col in ["A2", "B2"]:
        ws[col].fill = fill_filter
        ws[col].font = font_filter
        ws[col].border = thin_green
        ws[col].alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[2].height = 22

    # 3. ENCABEZADOS FILA 3 Y 4
    fill_hdr = PatternFill(start_color="D9EAD3", end_color="D9EAD3", fill_type="solid")
    font_hdr = Font(name="Segoe UI", size=9, bold=True, color="000000")
    thin_black = Border(
        left=Side(style="thin", color="000000"),
        right=Side(style="thin", color="000000"),
        top=Side(style="thin", color="000000"),
        bottom=Side(style="thin", color="000000")
    )

    headers_base = [("A", "Bloque"), ("B", "Cama"), ("C", "Lado"), ("D", "Variedad"), ("E", "Día_Desb"), ("F", "CAMAS")]
    for col_letter, text in headers_base:
        ws.merge_cells(f"{col_letter}3:{col_letter}4")
        c3 = ws[f"{col_letter}3"]
        c3.value = text
        c3.font = font_hdr
        c3.fill = fill_hdr
        c3.alignment = Alignment(horizontal="center", vertical="center")
        c3.border = thin_black
        ws[f"{col_letter}4"].border = thin_black

    # Grupo: Día de Ejecución (G3:L3)
    ws.merge_cells("G3:L3")
    c_ejec = ws["G3"]
    c_ejec.value = "Día de Ejecución"
    c_ejec.font = font_hdr
    c_ejec.fill = fill_hdr
    c_ejec.alignment = Alignment(horizontal="center", vertical="center")
    for cl in ["G", "H", "I", "J", "K", "L"]:
        ws[f"{cl}3"].border = thin_black
        ws[f"{cl}3"].fill = fill_hdr

    sub_dias = [("G", "lunes"), ("H", "martes"), ("I", "miércoles"), ("J", "jueves"), ("K", "viernes"), ("L", "sábado")]
    for cl, dia_text in sub_dias:
        cd = ws[f"{cl}4"]
        cd.value = dia_text
        cd.font = font_hdr
        cd.fill = fill_hdr
        cd.alignment = Alignment(horizontal="center", vertical="center")
        cd.border = thin_black

    # Observaciones M3:M4
    ws.merge_cells("M3:M4")
    c_obs = ws["M3"]
    c_obs.value = "Observaciones"
    c_obs.font = font_hdr
    c_obs.fill = fill_hdr
    c_obs.alignment = Alignment(horizontal="center", vertical="center")
    c_obs.border = thin_black
    ws["M4"].border = thin_black

    ws.row_dimensions[3].height = 20
    ws.row_dimensions[4].height = 20

    # 4. FILAS DE DATOS (DESDE FILA 5)
    font_data = Font(name="Segoe UI", size=9, bold=False, color="000000")
    font_cama = Font(name="Segoe UI", size=9, bold=True, color="000000")
    fill_zebra = PatternFill(start_color="F2F2F2", end_color="F2F2F2", fill_type="solid")

    current_row = 5
    for r_idx, r in enumerate(df_desb.itertuples(index=False), start=5):
        current_row = r_idx
        ws.row_dimensions[r_idx].height = 19
        row_vals = [
            getattr(r, "Bloque", ""),
            getattr(r, "Cama", ""),
            getattr(r, "Lado", ""),
            getattr(r, "Variedad", ""),
            getattr(r, "Día_Desb", getattr(r, "Dia_Desb", "")),
            1,  # Conteo columna .
            "", "", "", "", "", "",  # lunes, martes, miércoles, jueves, viernes, sábado
            getattr(r, "Observaciones", "")
        ]
        ws.append(row_vals)

        for col_idx in range(1, 14):
            cell = ws.cell(row=r_idx, column=col_idx)
            cell.font = font_cama if col_idx == 2 else font_data
            cell.border = thin_black
            if r_idx % 2 == 0:
                cell.fill = fill_zebra

            if col_idx in [1, 2, 3, 5, 6]:
                cell.alignment = Alignment(horizontal="center", vertical="center")
            elif col_idx == 4:
                cell.alignment = Alignment(horizontal="left", vertical="center")
            else:
                cell.alignment = Alignment(horizontal="left", vertical="center")

    # 5. FILA TOTALIZADORA
    tot_row = current_row + 1 if not df_desb.empty else 5
    ws.row_dimensions[tot_row].height = 22
    ws.cell(row=tot_row, column=1, value="Total")
    ws.cell(row=tot_row, column=6, value=f"=SUM(F5:F{tot_row-1})" if not df_desb.empty else 0)
    ws.cell(row=tot_row, column=13, value=f"Total: {len(df_desb)} Camas")

    fill_tot = PatternFill(start_color="D9EAD3", end_color="D9EAD3", fill_type="solid")
    font_tot = Font(name="Segoe UI", size=9, bold=True, color="000000")
    for col_idx in range(1, 14):
        c = ws.cell(row=tot_row, column=col_idx)
        c.font = font_tot
        c.fill = fill_tot
        c.border = thin_black
        if col_idx in [1, 6]:
            c.alignment = Alignment(horizontal="center", vertical="center")

    # Ajuste de ancho de columnas
    col_widths = {1: 10, 2: 10, 3: 8, 4: 22, 5: 14, 6: 6, 7: 11, 8: 11, 9: 12, 10: 11, 11: 11, 12: 11, 13: 32}
    for col_idx, width in col_widths.items():
        ws.column_dimensions[get_column_letter(col_idx)].width = width

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    return output.getvalue()


def exportar_excel_sabana_arranques(df_arr: pd.DataFrame, semana: int, anio: int) -> bytes:
    """
    Genera el archivo Excel idéntico al 'Programa Arranques Semanal Jardines de Chía':
    - Título superior centrado en fila 1.
    - Indicador de filtro 'Sem_Arranque' con formato YYYYWW en celda verde suave.
    - Encabezados: Bloque, Cama, Lado, Variedad, ., Fecha Erradicación (en blanco para registro en campo).
    - Celdas con cuadrícula completa y fila totalizadora al final.
    """
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = f"Arranques_S{semana}_{anio}"
    ws.views.sheetView[0].showGridLines = True

    # 1. TÍTULO EN FILA 1
    ws.merge_cells("A1:F1")
    cell_title = ws["A1"]
    try:
        from app.core.config_provider import get_config
        nom_finca = get_config().brand.nombre_comercial
    except Exception:
        nom_finca = "Jardines de Chía"
    cell_title.value = f"Programa Arranques Semanal {nom_finca}"
    cell_title.font = Font(name="Segoe UI", size=13, bold=True, color="000000")
    cell_title.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 28

    # 2. FILTRO SEM_ARRANQUE EN FILA 2 (ej. 202645)
    ws["A2"] = "Sem_Arranque"
    ws["B2"] = f"{anio}{semana:02d}"
    fill_filter = PatternFill(start_color="D9EAD3", end_color="D9EAD3", fill_type="solid")
    font_filter = Font(name="Segoe UI", size=10, bold=True, color="145A32")
    thin_green = Border(
        left=Side(style="thin", color="82E0AA"),
        right=Side(style="thin", color="82E0AA"),
        top=Side(style="thin", color="82E0AA"),
        bottom=Side(style="thin", color="82E0AA")
    )
    for col in ["A2", "B2"]:
        ws[col].fill = fill_filter
        ws[col].font = font_filter
        ws[col].border = thin_green
        ws[col].alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[2].height = 22

    # 3. ENCABEZADOS FILA 3
    fill_hdr = PatternFill(start_color="BDD7EE", end_color="BDD7EE", fill_type="solid")
    font_hdr = Font(name="Segoe UI", size=9, bold=True, color="000000")
    thin_black = Border(
        left=Side(style="thin", color="000000"),
        right=Side(style="thin", color="000000"),
        top=Side(style="thin", color="000000"),
        bottom=Side(style="thin", color="000000")
    )

    headers = ["Bloque", "Cama", "Lado", "Variedad", "CAMAS", "Fecha Erradicación"]
    ws.append(headers)
    ws.row_dimensions[3].height = 22
    for col_idx in range(1, 7):
        c = ws.cell(row=3, column=col_idx)
        c.font = font_hdr
        c.fill = fill_hdr
        c.border = thin_black
        c.alignment = Alignment(horizontal="center", vertical="center")

    # 4. FILAS DE DATOS (DESDE FILA 4)
    font_data = Font(name="Segoe UI", size=9, bold=False, color="000000")
    font_cama = Font(name="Segoe UI", size=9, bold=True, color="000000")
    fill_zebra = PatternFill(start_color="F2F2F2", end_color="F2F2F2", fill_type="solid")

    current_row = 4
    for r_idx, r in enumerate(df_arr.itertuples(index=False), start=4):
        current_row = r_idx
        ws.row_dimensions[r_idx].height = 19
        row_vals = [
            getattr(r, "Bloque", ""),
            getattr(r, "Cama", ""),
            getattr(r, "Lado", ""),
            getattr(r, "Variedad", ""),
            1,  # Conteo columna .
            ""  # Fecha Erradicación (en blanco para registro en campo)
        ]
        ws.append(row_vals)

        for col_idx in range(1, 7):
            cell = ws.cell(row=r_idx, column=col_idx)
            cell.font = font_cama if col_idx == 2 else font_data
            cell.border = thin_black
            if r_idx % 2 == 1:
                cell.fill = fill_zebra

            if col_idx in [1, 2, 3, 5]:
                cell.alignment = Alignment(horizontal="center", vertical="center")
            elif col_idx == 4:
                cell.alignment = Alignment(horizontal="left", vertical="center")
            else:
                cell.alignment = Alignment(horizontal="center", vertical="center")

    # 5. FILA TOTALIZADORA
    tot_row = current_row + 1 if not df_arr.empty else 4
    ws.row_dimensions[tot_row].height = 22
    ws.cell(row=tot_row, column=1, value="Total")
    ws.cell(row=tot_row, column=5, value=f"=SUM(E4:E{tot_row-1})" if not df_arr.empty else 0)
    ws.cell(row=tot_row, column=6, value=f"Total: {len(df_arr)} Camas")

    fill_tot = PatternFill(start_color="BDD7EE", end_color="BDD7EE", fill_type="solid")
    font_tot = Font(name="Segoe UI", size=9, bold=True, color="000000")
    for col_idx in range(1, 7):
        c = ws.cell(row=tot_row, column=col_idx)
        c.font = font_tot
        c.fill = fill_tot
        c.border = thin_black
        if col_idx in [1, 5]:
            c.alignment = Alignment(horizontal="center", vertical="center")

    # Ajuste de ancho de columnas
    col_widths = {1: 10, 2: 10, 3: 8, 4: 24, 5: 6, 6: 22}
    for col_idx, width in col_widths.items():
        ws.column_dimensions[get_column_letter(col_idx)].width = width

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    return output.getvalue()
