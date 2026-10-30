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

def calcular_fila_total_desbotone(df_desb: pd.DataFrame) -> dict:
    """Calcula la fila de totales consolidada para la Sábana de Desbotone con estilo Fiori."""
    if df_desb.empty:
        return {
            "Ubicación": "TOTAL SEMANA",
            "Variedad": "0 Camas",
            "Fecha Siembra": "",
            "Fecha Proyectada Desbotone": "0 Horas MO",
            "Día Proyectado": "0 Op.",
            "Lunes": "0", "Martes": "0", "Miércoles": "0", "Jueves": "0", "Viernes": "0", "Sábado": "0",
            "Fuera de Semana": "0", "Observaciones": ""
        }

    tot_camas = len(df_desb)
    cnt_l = len(df_desb[df_desb["Lunes"] != ""])
    cnt_m = len(df_desb[df_desb["Martes"] != ""])
    cnt_mi = len(df_desb[df_desb["Miércoles"] != ""])
    cnt_j = len(df_desb[df_desb["Jueves"] != ""])
    cnt_v = len(df_desb[df_desb["Viernes"] != ""])
    cnt_s = len(df_desb[df_desb["Sábado"] != ""])
    cnt_f = len(df_desb[df_desb["Fuera de Semana"] != ""])
    ops = round(tot_camas / 42.0, 1)

    return {
        "Ubicación": "TOTAL SEMANA",
        "Variedad": f"{tot_camas} Camas",
        "Fecha Siembra": "",
        "Fecha Proyectada Desbotone": f"{tot_camas:.0f} Horas MO",
        "Día Proyectado": f"~{ops} Op.",
        "Lunes": str(cnt_l),
        "Martes": str(cnt_m),
        "Miércoles": str(cnt_mi),
        "Jueves": str(cnt_j),
        "Viernes": str(cnt_v),
        "Sábado": str(cnt_s),
        "Fuera de Semana": str(cnt_f),
        "Observaciones": f"Rendimiento: 1 c/h | Jornada 42h (Lun-Vie 7.5h, Sáb 5h)"
    }


def calcular_fila_total_arranques(df_arr: pd.DataFrame) -> dict:
    """Calcula la fila de totales consolidada para la Sábana de Arranques y Liberación de Camas."""
    if df_arr.empty:
        return {
            "Semana Consulta": "TOTAL",
            "Ubicación": "0 Camas",
            "Fecha Siembra": "",
            "Semana Siembra": "",
            "Días Ciclo": np.nan,
            "Semana Arranque": "",
            "Semana Liberación": "",
            "Estado en la Semana": "Inician: 0 | Se liberan: 0",
            "Plantas en Cama": 0
        }

    tot_camas = len(df_arr)
    inician = len(df_arr[df_arr.get("Inicia Arranque Esta Semana", "") == "Sí"]) if "Inicia Arranque Esta Semana" in df_arr.columns else 0
    liberan = len(df_arr[df_arr.get("Se Libera Esta Semana", "") == "Sí"]) if "Se Libera Esta Semana" in df_arr.columns else 0
    tot_plantas = int(df_arr["Plantas en Cama"].sum()) if "Plantas en Cama" in df_arr.columns else 0
    prom_ciclo = round(float(df_arr["Días Ciclo"].mean()), 1) if "Días Ciclo" in df_arr.columns else np.nan

    return {
        "Semana Consulta": "TOTAL",
        "Ubicación": f"{tot_camas} Camas",
        "Fecha Siembra": "",
        "Semana Siembra": "",
        "Días Ciclo": prom_ciclo,
        "Semana Arranque": "",
        "Semana Liberación": "",
        "Estado en la Semana": f"Inician: {inician} | Se liberan: {liberan}",
        "Plantas en Cama": tot_plantas
    }


def obtener_sabanas_labores_semanales(db, semana_target: int, anio_target: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Genera las dos sábanas operativas de labores de cultivo para la semana y año indicados:
    1. Sábana de Desbotone:
       - Alineada a jornadas laborales (no se labora en domingo: 0h).
         Si la fecha cae en domingo, se alinea a sábado para no sobrecrecer el botón y mantenerlo en semana.
       - Columnas requeridas: Bloque - Nave - Lado - Cama, Variedad, Fecha Siembra, Fecha Proyectada Desbotone,
         y matriz en blanco con los días (Lunes a Sábado, Fuera de Semana, Observaciones) para verificar ejecución.
    2. Sábana de Arranques (por semana):
       - Solo listado de camas que se deben arrancar o liberar esa semana (sin información de variedades).
       - Permite programar el personal de corte y conocer cuántas camas se liberan esa semana para rotación.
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
        # Si cae en domingo, se anticipa a sábado para no dejar sobrecrecer el botón floral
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
                "Ubicación": pos,
                "Bloque": b_str,
                "Nave": n_str,
                "Lado": l_str,
                "Cama": c_str,
                "Variedad": var_name,
                "Fecha Siembra": f_siembra.strftime("%Y-%m-%d"),
                "Fecha Proyectada Desbotone": f_desb_laboral.strftime("%Y-%m-%d"),
                "Día Proyectado": dia_prog,
                "Lunes": "🎯 Prog" if dia_prog == "Lunes" else "",
                "Martes": "🎯 Prog" if dia_prog == "Martes" else "",
                "Miércoles": "🎯 Prog" if dia_prog == "Miércoles" else "",
                "Jueves": "🎯 Prog" if dia_prog == "Jueves" else "",
                "Viernes": "🎯 Prog" if dia_prog == "Viernes" else "",
                "Sábado": "🎯 Prog" if dia_prog == "Sábado" else "",
                "Fuera de Semana": "",
                "Observaciones": obs_desb
            })

        # 2. SÁBANA DE ARRANQUES (POR SEMANA: SOLO LISTADO DE CAMAS QUE SE DEBEN ARRANCAR)
        # Sin información de variedad, puramente enfocado en la liberación y estado de las camas
        es_semana_arranque = (iso_arr[0] == anio_target and iso_arr[1] == semana_target)
        es_semana_liberacion = (iso_cierre[0] == anio_target and iso_cierre[1] == semana_target)

        if es_semana_arranque or es_semana_liberacion:
            if es_semana_liberacion and es_semana_arranque:
                estado_semana = "🟢 Inicia / 🏁 Se Libera"
            elif es_semana_liberacion:
                estado_semana = "🏁 Se Libera Cama (Desmonte)"
            else:
                estado_semana = "🟢 Inicia Arranque (Cosecha)"

            records_arr.append({
                "Semana Consulta": f"S{semana_target}",
                "Ubicación": pos,
                "Bloque": b_str,
                "Nave": n_str,
                "Lado": l_str,
                "Cama": c_str,
                "Fecha Siembra": f_siembra.strftime("%Y-%m-%d"),
                "Semana Siembra": f"S{f_siembra.isocalendar()[1]}",
                "Días Ciclo": int(dias_ciclo),
                "Semana Arranque": f"S{iso_arr[1]}",
                "Semana Liberación": f"S{iso_cierre[1]}",
                "Estado en la Semana": estado_semana,
                "Se Libera Esta Semana": "Sí" if es_semana_liberacion else "No",
                "Inicia Arranque Esta Semana": "Sí" if es_semana_arranque else "No",
                "Plantas en Cama": int(s.plantas_sembradas)
            })

    df_desb = pd.DataFrame(records_desb)
    df_arr = pd.DataFrame(records_arr)

    if not df_desb.empty:
        df_desb = df_desb.sort_values(["Fecha Proyectada Desbotone", "Bloque", "Nave", "Lado", "Cama"])
    if not df_arr.empty:
        df_arr = df_arr.sort_values(["Estado en la Semana", "Bloque", "Nave", "Lado", "Cama"])

    return df_desb, df_arr


def exportar_excel_sabana_desbotone(df_desb: pd.DataFrame, semana: int, anio: int) -> bytes:
    """
    Genera la sábana de programación de Desbotone de la semana con estilo SAP Fiori Horizon:
    - Cabecera azul Fiori #1B365D, celdas alineadas, días de matriz con destaque sutil.
    - Fila totalizadora al final con conteo de camas por día, total horas MO y operarios requeridos.
    """
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = f"Desbotone_S{semana}_{anio}"

    headers = [
        "Ubicación (Bloque-Nave-Lado-Cama)", "Variedad", "Fecha Siembra", 
        "Fecha Proyectada Desbotone", "Día Proyectado",
        "Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", 
        "Fuera de Semana", "Observaciones"
    ]
    ws.append(headers)

    font_header = Font(name="Segoe UI", size=10, bold=True, color="FFFFFF")
    fill_header = PatternFill(start_color="1B365D", end_color="1B365D", fill_type="solid") # Navy SAP Fiori
    align_header = Alignment(horizontal="center", vertical="center", wrap_text=True)

    font_data = Font(name="Segoe UI", size=9, bold=False, color="1E293B")
    font_prog = Font(name="Segoe UI", size=9, bold=True, color="047857")
    fill_prog = PatternFill(start_color="ECFDF5", end_color="ECFDF5", fill_type="solid")
    fill_zebra = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")

    thin_border_side = Side(style="thin", color="CBD5E1")
    border_cell = Border(left=thin_border_side, right=thin_border_side, top=thin_border_side, bottom=thin_border_side)

    ws.row_dimensions[1].height = 26
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.font = font_header
        cell.fill = fill_header
        cell.alignment = align_header
        cell.border = border_cell

    cnt_lunes = 0
    cnt_martes = 0
    cnt_miercoles = 0
    cnt_jueves = 0
    cnt_viernes = 0
    cnt_sabado = 0
    cnt_fuera = 0

    for row_idx, r in enumerate(df_desb.itertuples(index=False), start=2):
        ws.row_dimensions[row_idx].height = 20
        l_val = getattr(r, "Lunes", "")
        m_val = getattr(r, "Martes", "")
        mi_val = getattr(r, "Miércoles", getattr(r, "Miercoles", ""))
        j_val = getattr(r, "Jueves", "")
        v_val = getattr(r, "Viernes", "")
        s_val = getattr(r, "Sábado", getattr(r, "Sabado", ""))
        f_val = getattr(r, "Fuera_de_Semana", getattr(r, "Fuera de Semana", ""))

        if l_val: cnt_lunes += 1
        if m_val: cnt_martes += 1
        if mi_val: cnt_miercoles += 1
        if j_val: cnt_jueves += 1
        if v_val: cnt_viernes += 1
        if s_val: cnt_sabado += 1
        if f_val: cnt_fuera += 1

        row_vals = [
            getattr(r, "Ubicación", getattr(r, "Ubicacion", "")),
            getattr(r, "Variedad", ""),
            getattr(r, "Fecha_Siembra", getattr(r, "Fecha Siembra", "")),
            getattr(r, "Fecha_Proyectada_Desbotone", getattr(r, "Fecha Proyectada Desbotone", "")),
            getattr(r, "Día_Proyectado", getattr(r, "Dia_Proyectado", getattr(r, "Día Proyectado", ""))),
            l_val, m_val, mi_val, j_val, v_val, s_val, f_val,
            getattr(r, "Observaciones", "")
        ]
        ws.append(row_vals)

        for col_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=row_idx, column=col_idx)
            cell.font = font_data
            cell.border = border_cell
            if row_idx % 2 == 1:
                cell.fill = fill_zebra

            # Alineación
            if col_idx in [1, 3, 4, 5]:
                cell.alignment = Alignment(horizontal="center", vertical="center")
            elif col_idx in range(6, 13):
                cell.alignment = Alignment(horizontal="center", vertical="center")
                if cell.value and "Prog" in str(cell.value):
                    cell.font = font_prog
                    cell.fill = fill_prog
            else:
                cell.alignment = Alignment(horizontal="left", vertical="center")

    # Fila de Totales con estilo SAP Fiori Horizon (Doble línea inferior y fondo Ice Blue)
    tot_row = ws.max_row + 1
    ws.row_dimensions[tot_row].height = 24
    font_tot = Font(name="Segoe UI", size=10, bold=True, color="0057D2")
    fill_tot = PatternFill(start_color="EBF3FB", end_color="EBF3FB", fill_type="solid")
    border_total = Border(
        left=thin_border_side, right=thin_border_side,
        top=Side(style="thin", color="0057D2"),
        bottom=Side(style="double", color="0057D2")
    )

    tot_camas = len(df_desb)
    horas_req = float(tot_camas)
    ops_req = round(horas_req / 42.0, 1)

    tot_vals = [
        "TOTAL SEMANA",
        f"{tot_camas} Camas",
        "",
        f"{horas_req:.0f} Horas MO",
        f"~{ops_req} Op.",
        str(cnt_lunes),
        str(cnt_martes),
        str(cnt_miercoles),
        str(cnt_jueves),
        str(cnt_viernes),
        str(cnt_sabado),
        str(cnt_fuera),
        "Rendimiento: 1 c/h | Jornada 42h (Lun-Vie 7.5h, Sáb 5h)"
    ]
    ws.append(tot_vals)

    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=tot_row, column=col_idx)
        cell.font = font_tot
        cell.fill = fill_tot
        cell.border = border_total
        if col_idx in range(5, 13):
            cell.alignment = Alignment(horizontal="center", vertical="center")
        elif col_idx in [1, 2, 4]:
            cell.alignment = Alignment(horizontal="center", vertical="center")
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


def exportar_excel_sabana_arranques(df_arr: pd.DataFrame, semana: int, anio: int) -> bytes:
    """
    Genera la sábana de programación de Arranques y Camas a Liberar (por semana):
    - Sin información de variedades, únicamente el listado de camas a arrancar y liberar.
    - Estilo corporativo SAP Fiori Horizon con fila de totales.
    """
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = f"Arranques_Liberacion_S{semana}"

    headers = [
        "Semana Consulta", "Ubicación (Bloque-Nave-Lado-Cama)", "Bloque", "Nave", "Lado", "Cama",
        "Fecha Siembra", "Semana Siembra", "Días Ciclo", "Semana Arranque", "Semana Liberación", 
        "Estado en la Semana", "Plantas en Cama"
    ]
    ws.append(headers)

    font_header = Font(name="Segoe UI", size=10, bold=True, color="FFFFFF")
    fill_header = PatternFill(start_color="1B365D", end_color="1B365D", fill_type="solid") # SAP Fiori Navy
    align_header = Alignment(horizontal="center", vertical="center", wrap_text=True)

    font_data = Font(name="Segoe UI", size=9, bold=False, color="1E293B")
    fill_zebra = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")
    fill_libera = PatternFill(start_color="FEF3C7", end_color="FEF3C7", fill_type="solid") # Ámbar suave
    font_libera = Font(name="Segoe UI", size=9, bold=True, color="92400E")

    fill_arr = PatternFill(start_color="ECFDF5", end_color="ECFDF5", fill_type="solid") # Verde suave
    font_arr = Font(name="Segoe UI", size=9, bold=True, color="047857")

    thin_border_side = Side(style="thin", color="CBD5E1")
    border_cell = Border(left=thin_border_side, right=thin_border_side, top=thin_border_side, bottom=thin_border_side)

    ws.row_dimensions[1].height = 26
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.font = font_header
        cell.fill = fill_header
        cell.alignment = align_header
        cell.border = border_cell

    tot_plantas = 0
    camas_liberadas = 0
    camas_inician = 0

    for row_idx, r in enumerate(df_arr.itertuples(index=False), start=2):
        ws.row_dimensions[row_idx].height = 20
        p_val = int(getattr(r, "Plantas_en_Cama", getattr(r, "Plantas", 0)))
        tot_plantas += p_val

        estado = getattr(r, "Estado_en_la_Semana", getattr(r, "Estado", ""))
        if "Libera" in estado:
            camas_liberadas += 1
        if "Inicia" in estado:
            camas_inician += 1

        row_vals = [
            getattr(r, "Semana_Consulta", f"S{semana}"),
            getattr(r, "Ubicación", getattr(r, "Ubicacion", "")),
            getattr(r, "Bloque", ""),
            getattr(r, "Nave", ""),
            getattr(r, "Lado", ""),
            getattr(r, "Cama", ""),
            getattr(r, "Fecha_Siembra", getattr(r, "Fecha Siembra", "")),
            getattr(r, "Semana_Siembra", getattr(r, "Semana Siembra", "")),
            getattr(r, "Días_Ciclo", getattr(r, "Dias_Ciclo", 0)),
            getattr(r, "Semana_Arranque", getattr(r, "Semana Arranque", "")),
            getattr(r, "Semana_Liberación", getattr(r, "Semana_Liberacion", getattr(r, "Semana Liberación", ""))),
            estado,
            p_val
        ]
        ws.append(row_vals)

        for col_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=row_idx, column=col_idx)
            cell.font = font_data
            cell.border = border_cell
            if row_idx % 2 == 1:
                cell.fill = fill_zebra

            # Alineación y formato
            if col_idx in [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]:
                cell.alignment = Alignment(horizontal="center", vertical="center")
            elif col_idx == 12: # Estado
                cell.alignment = Alignment(horizontal="center", vertical="center")
                if "Libera" in estado:
                    cell.fill = fill_libera
                    cell.font = font_libera
                else:
                    cell.fill = fill_arr
                    cell.font = font_arr
            elif col_idx == 13: # Plantas
                cell.alignment = Alignment(horizontal="right", vertical="center")
                cell.number_format = "#,##0"

    # Fila de Totales SAP Fiori Horizon
    tot_row = ws.max_row + 1
    ws.row_dimensions[tot_row].height = 24
    font_tot = Font(name="Segoe UI", size=10, bold=True, color="0057D2")
    fill_tot = PatternFill(start_color="EBF3FB", end_color="EBF3FB", fill_type="solid")
    border_total = Border(
        left=thin_border_side, right=thin_border_side,
        top=Side(style="thin", color="0057D2"),
        bottom=Side(style="double", color="0057D2")
    )

    tot_vals = [
        "TOTAL",
        f"{len(df_arr)} Camas",
        "", "", "", "", "", "",
        round(float(df_arr["Días Ciclo"].mean()), 1) if ("Días Ciclo" in df_arr.columns and not df_arr.empty) else "",
        "", "",
        f"Inician: {camas_inician} | Se liberan: {camas_liberadas}",
        tot_plantas
    ]
    ws.append(tot_vals)

    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=tot_row, column=col_idx)
        cell.font = font_tot
        cell.fill = fill_tot
        cell.border = border_total
        if col_idx == 13:
            cell.number_format = "#,##0"
            cell.alignment = Alignment(horizontal="right", vertical="center")
        elif col_idx in [1, 2, 9, 12]:
            cell.alignment = Alignment(horizontal="center", vertical="center")
        else:
            cell.alignment = Alignment(horizontal="left", vertical="center")

    for col in ws.columns:
        max_len = 0
        col_letter = get_column_letter(col[0].column)
        for cell in col:
            val_str = str(cell.value or "")
            if len(val_str) > max_len:
                max_len = len(val_str)
        ws.column_dimensions[col_letter].width = max(max_len + 4, 13)

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    return output.getvalue()
