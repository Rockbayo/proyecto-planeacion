# -*- coding: utf-8 -*-
"""
Servicio de Gestión de Ficha Técnica de Variedades Evaluadas y Programación Semanal de Labores (Comités INV).
Permite:
1. Cargar y persistir datos fenológicos de variedades evaluadas para informes de Comités INV,
   incluyendo Aprovechamiento comercial esperado y Corte de Luz.
2. Actualizar el parámetro agronómico 'Corte de Luz' de acuerdo a su comportamiento fenológico.
3. Generar reporte en formato Excel (.xlsx) con estilo profesional SAP Fiori Horizon.
4. Generar y exportar las dos sábanas operativas de labores de cultivo por semana:
   - Sábana 1: Programación Semanal de Desbotone (variedades y camas a desbotonar en la semana).
   - Sábana 2: Programación Semanal de Arranques (camas que se van a arrancar en la semana por bloque, cama, lado).
"""

import os
import io
import datetime
from datetime import timedelta
import pandas as pd
import numpy as np
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

from app.models.models import Siembra, Ubicacion, Variedad

CSV_VARIEDADES_INV_PATH = os.path.join("data", "datos_variedades_inv.csv")
EXCEL_ANALITICA_PATH = os.path.join("archive", "Analitica_Planeacion_2.0.xlsm")

COLS_FICHA_INV = [
    "Flor", "Color", "Variedad", "Aprovechamiento", "Dia_Inicio", "Dia_Pico", 
    "Dias_Ciclo", "Span_Dias", "Dias_Desb", "Desb_Corte", 
    "Corte de Luz", "Dia_Siembra"
]


def inicializar_datos_variedades_inv() -> pd.DataFrame:
    """
    Carga el dataset de variedades INV desde el CSV persistente.
    Si no existe, lo extrae directamente de archive/Analitica_Planeacion_2.0.xlsm.
    """
    if os.path.exists(CSV_VARIEDADES_INV_PATH):
        try:
            df = pd.read_csv(CSV_VARIEDADES_INV_PATH, encoding="utf-8-sig")
            return _normalizar_dataframe_inv(df)
        except Exception:
            pass

    if os.path.exists(EXCEL_ANALITICA_PATH):
        try:
            df_raw = pd.read_excel(EXCEL_ANALITICA_PATH, sheet_name="Datos_Variedades", header=2)
            cols_map = {
                "Flor": "Flor",
                "Color": "Color",
                "Variedad": "Variedad",
                "Aprov_PP": "Aprovechamiento",
                "Dia_Inicio": "Dia_Inicio",
                "Dia_Pico": "Dia_Pico",
                "Dias_Ciclo": "Dias_Ciclo",
                "Span_Dias": "Span_Dias",
                "Dias_Desb": "Dias_Desb",
                "Desb_Corte": "Desb_Corte",
                "Corte de Luz": "Corte de Luz",
                "Dia_Siembra": "Dia_Siembra"
            }
            cols_disponibles = [k for k in cols_map.keys() if k in df_raw.columns]
            df = df_raw[cols_disponibles].rename(columns=cols_map)
            df = _normalizar_dataframe_inv(df)
            os.makedirs(os.path.dirname(CSV_VARIEDADES_INV_PATH), exist_ok=True)
            df.to_csv(CSV_VARIEDADES_INV_PATH, index=False, encoding="utf-8-sig")
            return df
        except Exception as e:
            print(f"Error extrayendo Datos_Variedades: {e}")

    return pd.DataFrame(columns=COLS_FICHA_INV)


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


def obtener_variedades_base() -> pd.DataFrame:
    """Retorna únicamente las variedades individuales (excluyendo la fila Total/Promedio)."""
    df = inicializar_datos_variedades_inv()
    if df.empty:
        return df

    mask_variedad = df["Variedad"].notna() & (df["Flor"].astype(str).str.strip().str.lower() != "total")
    return df[mask_variedad].copy()


def calcular_fila_total(df_variedades: pd.DataFrame) -> dict:
    """Calcula la fila de Total / Promedios ponderados/aritméticos idéntica al archivo maestro."""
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


def actualizar_parametro_corte_luz(variedad_nombre: str, nuevo_corte_luz: float) -> tuple[bool, str]:
    """
    Actualiza el parámetro agronómico 'Corte de Luz' para una variedad dada y persiste los cambios.
    """
    try:
        df_base = obtener_variedades_base()
        if df_base.empty:
            return False, "No se encontraron registros de variedades para actualizar."

        mask = df_base["Variedad"].astype(str).str.strip().str.lower() == variedad_nombre.strip().lower()
        if not mask.any():
            return False, f"La variedad '{variedad_nombre}' no fue encontrada en la Ficha Técnica INV."

        df_base.loc[mask, "Corte de Luz"] = float(nuevo_corte_luz)

        total_dict = calcular_fila_total(df_base)
        df_total = pd.DataFrame([total_dict])
        df_completo = pd.concat([df_base, df_total], ignore_index=True)

        os.makedirs(os.path.dirname(CSV_VARIEDADES_INV_PATH), exist_ok=True)
        df_completo.to_csv(CSV_VARIEDADES_INV_PATH, index=False, encoding="utf-8-sig")
        return True, f"Parámetro 'Corte de Luz' actualizado a {nuevo_corte_luz:.0f} días para la variedad '{variedad_nombre}'."
    except Exception as e:
        return False, f"Error al actualizar parámetro fenológico: {str(e)}"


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
# =========================================================================

def obtener_sabanas_labores_semanales(db, semana_target: int, anio_target: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Genera las dos sábanas operativas de labores de cultivo para la semana y año indicados:
    1. Sábana de Desbotone: camas y variedades a desbotonar en la semana.
    2. Sábana de Arranques: camas que inician cosecha en la semana por bloque, cama, lado.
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

        aprov = inv_info.get("Aprovechamiento", s.variedad.aprov_pp if (s.variedad and s.variedad.aprov_pp) else 0.807)
        if pd.isna(aprov) or aprov == 0:
            aprov = 0.807

        f_desb = s.fecha_siembra + timedelta(days=int(dias_desb))
        f_arr = s.fecha_siembra + timedelta(days=int(dia_inicio))

        iso_desb = f_desb.isocalendar()
        iso_arr = f_arr.isocalendar()

        b_str = str(s.ubicacion.bloque).replace(".0", "").zfill(2)
        c_str = str(s.ubicacion.cama).replace(".0", "").zfill(3)
        l_str = str(s.ubicacion.lado).strip().upper()
        pos = f"{b_str}-{c_str}-{l_str}"

        # Sábana de Desbotone
        if iso_desb[0] == anio_target and iso_desb[1] == semana_target:
            records_desb.append({
                "Semana": f"S{semana_target}",
                "Fecha Desbotone": f_desb.strftime("%Y-%m-%d"),
                "Día": _dia_semana_es(f_desb.weekday()),
                "Bloque": b_str,
                "Cama": c_str,
                "Lado": l_str,
                "Posición": pos,
                "Variedad": var_name,
                "Flor": s.variedad.flor if s.variedad else "",
                "Color": s.variedad.color if s.variedad else "",
                "Fecha Siembra": s.fecha_siembra.strftime("%Y-%m-%d"),
                "Días a Desbotone": int(dias_desb),
                "Plantas en Cama": int(s.plantas_sembradas),
                "Ventana a Corte (Días)": max(0, int(dia_inicio) - int(dias_desb))
            })

        # Sábana de Arranques (Cosecha Comercial)
        if iso_arr[0] == anio_target and iso_arr[1] == semana_target:
            tallos_est = int(round(s.plantas_sembradas * float(aprov)))
            records_arr.append({
                "Semana": f"S{semana_target}",
                "Fecha Arranque": f_arr.strftime("%Y-%m-%d"),
                "Día": _dia_semana_es(f_arr.weekday()),
                "Bloque": b_str,
                "Cama": c_str,
                "Lado": l_str,
                "Posición": pos,
                "Variedad": var_name,
                "Flor": s.variedad.flor if s.variedad else "",
                "Color": s.variedad.color if s.variedad else "",
                "Fecha Siembra": s.fecha_siembra.strftime("%Y-%m-%d"),
                "Días a Inicio Corte": int(dia_inicio),
                "Día Pico Proyectado": int(dia_pico),
                "Días Ciclo Cierre": int(dias_ciclo),
                "Plantas Sembradas": int(s.plantas_sembradas),
                "Aprovechamiento": round(float(aprov), 4),
                "Tallos Proyectados": tallos_est
            })

    df_desb = pd.DataFrame(records_desb)
    df_arr = pd.DataFrame(records_arr)

    if not df_desb.empty:
        df_desb = df_desb.sort_values(["Fecha Desbotone", "Bloque", "Cama", "Lado"])
    if not df_arr.empty:
        df_arr = df_arr.sort_values(["Fecha Arranque", "Bloque", "Cama", "Lado"])

    return df_desb, df_arr


def exportar_excel_sabana_desbotone(df_desb: pd.DataFrame, semana: int, anio: int) -> bytes:
    """Genera la sábana de programación de Desbotone de la semana en formato Excel (.xlsx)."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = f"Desbotone_S{semana}_{anio}"

    headers = [
        "Semana", "Fecha Desbotone", "Día", "Bloque", "Cama", "Lado", 
        "Posición", "Variedad", "Flor", "Color", "Fecha Siembra", 
        "Días a Desbotone", "Plantas en Cama", "Ventana a Corte (Días)"
    ]
    ws.append(headers)

    font_header = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    fill_header = PatternFill(start_color="047857", end_color="047857", fill_type="solid") # Verde Fiori
    align_header = Alignment(horizontal="center", vertical="center", wrap_text=True)

    font_data = Font(name="Calibri", size=10, bold=False, color="131E29")
    thin_border_side = Side(style="thin", color="CBD5E1")
    border_cell = Border(left=thin_border_side, right=thin_border_side, top=thin_border_side, bottom=thin_border_side)

    ws.row_dimensions[1].height = 25
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.font = font_header
        cell.fill = fill_header
        cell.alignment = align_header
        cell.border = border_cell

    tot_plantas = 0
    for row_idx, r in enumerate(df_desb.itertuples(index=False), start=2):
        ws.row_dimensions[row_idx].height = 19
        p_val = getattr(r, "Plantas_en_Cama", getattr(r, "Plantas", 0))
        tot_plantas += p_val
        row_vals = [
            getattr(r, "Semana", ""),
            getattr(r, "Fecha_Desbotone", ""),
            getattr(r, "Día", getattr(r, "Dia", "")),
            getattr(r, "Bloque", ""),
            getattr(r, "Cama", ""),
            getattr(r, "Lado", ""),
            getattr(r, "Posición", getattr(r, "Posicion", "")),
            getattr(r, "Variedad", ""),
            getattr(r, "Flor", ""),
            getattr(r, "Color", ""),
            getattr(r, "Fecha_Siembra", ""),
            getattr(r, "Días_a_Desbotone", getattr(r, "Dias_a_Desb", 0)),
            p_val,
            getattr(r, "Ventana_a_Corte__Días_", getattr(r, "Ventana_a_Corte", 0))
        ]
        ws.append(row_vals)

        for col_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=row_idx, column=col_idx)
            cell.font = font_data
            cell.border = border_cell
            if col_idx in [12, 13, 14]:
                cell.alignment = Alignment(horizontal="right", vertical="center")
                if col_idx == 13:
                    cell.number_format = "#,##0"
            elif col_idx in [1, 2, 3, 4, 5, 6, 7]:
                cell.alignment = Alignment(horizontal="center", vertical="center")
            else:
                cell.alignment = Alignment(horizontal="left", vertical="center")

    # Fila de Totales
    tot_row = ws.max_row + 1
    ws.row_dimensions[tot_row].height = 22
    font_tot = Font(name="Calibri", size=11, bold=True, color="047857")
    fill_tot = PatternFill(start_color="ECFDF5", end_color="ECFDF5", fill_type="solid")

    tot_vals = ["TOTAL CAMAS:", len(df_desb), "", "", "", "", "", "", "", "", "", "", tot_plantas, ""]
    ws.append(tot_vals)

    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=tot_row, column=col_idx)
        cell.font = font_tot
        cell.fill = fill_tot
        cell.border = border_cell
        if col_idx == 13:
            cell.number_format = "#,##0"
            cell.alignment = Alignment(horizontal="right", vertical="center")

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


def exportar_excel_sabana_arranques(df_arr: pd.DataFrame, semana: int, anio: int) -> bytes:
    """Genera la sábana de programación de Arranques (Cosecha Comercial) en formato Excel (.xlsx)."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = f"Arranques_S{semana}_{anio}"

    headers = [
        "Semana", "Fecha Arranque", "Día", "Bloque", "Cama", "Lado", 
        "Posición", "Variedad", "Flor", "Color", "Fecha Siembra", 
        "Días a Inicio Corte", "Día Pico Proyectado", "Días Ciclo Cierre", 
        "Plantas Sembradas", "Aprovechamiento", "Tallos Proyectados"
    ]
    ws.append(headers)

    font_header = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    fill_header = PatternFill(start_color="0057D2", end_color="0057D2", fill_type="solid") # Azul Fiori
    align_header = Alignment(horizontal="center", vertical="center", wrap_text=True)

    font_data = Font(name="Calibri", size=10, bold=False, color="131E29")
    thin_border_side = Side(style="thin", color="CBD5E1")
    border_cell = Border(left=thin_border_side, right=thin_border_side, top=thin_border_side, bottom=thin_border_side)

    ws.row_dimensions[1].height = 25
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.font = font_header
        cell.fill = fill_header
        cell.alignment = align_header
        cell.border = border_cell

    tot_plantas = 0
    tot_tallos = 0
    for row_idx, r in enumerate(df_arr.itertuples(index=False), start=2):
        ws.row_dimensions[row_idx].height = 19
        p_val = getattr(r, "Plantas_Sembradas", getattr(r, "Plantas", 0))
        t_val = getattr(r, "Tallos_Proyectados", getattr(r, "Tallos", 0))
        tot_plantas += p_val
        tot_tallos += t_val

        aprov_val = getattr(r, "Aprovechamiento", 0.0)
        row_vals = [
            getattr(r, "Semana", ""),
            getattr(r, "Fecha_Arranque", ""),
            getattr(r, "Día", getattr(r, "Dia", "")),
            getattr(r, "Bloque", ""),
            getattr(r, "Cama", ""),
            getattr(r, "Lado", ""),
            getattr(r, "Posición", getattr(r, "Posicion", "")),
            getattr(r, "Variedad", ""),
            getattr(r, "Flor", ""),
            getattr(r, "Color", ""),
            getattr(r, "Fecha_Siembra", ""),
            getattr(r, "Días_a_Inicio_Corte", getattr(r, "Dias_a_Inicio", 0)),
            getattr(r, "Día_Pico_Proyectado", getattr(r, "Dia_Pico", 0)),
            getattr(r, "Días_Ciclo_Cierre", getattr(r, "Dias_Ciclo", 0)),
            p_val,
            float(aprov_val) if pd.notna(aprov_val) else 0.0,
            t_val
        ]
        ws.append(row_vals)

        for col_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=row_idx, column=col_idx)
            cell.font = font_data
            cell.border = border_cell
            if col_idx in [12, 13, 14, 15, 17]:
                cell.alignment = Alignment(horizontal="right", vertical="center")
                if col_idx in [15, 17]:
                    cell.number_format = "#,##0"
            elif col_idx == 16:
                cell.alignment = Alignment(horizontal="right", vertical="center")
                cell.number_format = "0.0%"
            elif col_idx in [1, 2, 3, 4, 5, 6, 7]:
                cell.alignment = Alignment(horizontal="center", vertical="center")
            else:
                cell.alignment = Alignment(horizontal="left", vertical="center")

    # Fila de Totales
    tot_row = ws.max_row + 1
    ws.row_dimensions[tot_row].height = 22
    font_tot = Font(name="Calibri", size=11, bold=True, color="003A8C")
    fill_tot = PatternFill(start_color="BAE6FD", end_color="BAE6FD", fill_type="solid")

    tot_vals = ["TOTAL CAMAS:", len(df_arr), "", "", "", "", "", "", "", "", "", "", "", "", tot_plantas, "", tot_tallos]
    ws.append(tot_vals)

    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=tot_row, column=col_idx)
        cell.font = font_tot
        cell.fill = fill_tot
        cell.border = border_cell
        if col_idx in [15, 17]:
            cell.number_format = "#,##0"
            cell.alignment = Alignment(horizontal="right", vertical="center")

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
