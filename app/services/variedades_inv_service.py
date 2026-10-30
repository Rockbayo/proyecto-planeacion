# -*- coding: utf-8 -*-
"""
Servicio de Gestión de Ficha Técnica de Variedades Evaluadas y Labores Culturales (Comités INV).
Permite:
1. Cargar y persistir datos fenológicos de variedades evaluadas para informes de Comités INV.
2. Actualizar el parámetro agronómico 'Corte de Luz' de acuerdo a su comportamiento fenológico.
3. Generar reporte en formato Excel (.xlsx) con estilo profesional idéntico al estándar institucional.
4. Programar y calcular las fechas exactas de labores culturales en campo:
   - Corte de Luz (Fotoperiodo artificial)
   - Desbotone (Poda)
   - Arranques (Inicio de corte)
   - Pico de cosecha
   - Desmonte final (Cierre de cama)
"""

import os
import io
import datetime
import pandas as pd
import numpy as np
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

CSV_VARIEDADES_INV_PATH = os.path.join("data", "datos_variedades_inv.csv")
EXCEL_ANALITICA_PATH = os.path.join("archive", "Analitica_Planeacion_2.0.xlsm")

COLS_FICHA_INV = [
    "Flor", "Color", "Variedad", "Dia_Inicio", "Dia_Pico", 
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

    # Si no existe o falló la lectura, extraer del Excel maestro
    if os.path.exists(EXCEL_ANALITICA_PATH):
        try:
            df_raw = pd.read_excel(EXCEL_ANALITICA_PATH, sheet_name="Datos_Variedades", header=2)
            cols_disponibles = [c for c in COLS_FICHA_INV if c in df_raw.columns]
            df = df_raw[cols_disponibles].copy()
            df = _normalizar_dataframe_inv(df)
            os.makedirs(os.path.dirname(CSV_VARIEDADES_INV_PATH), exist_ok=True)
            df.to_csv(CSV_VARIEDADES_INV_PATH, index=False, encoding="utf-8-sig")
            return df
        except Exception as e:
            print(f"Error extrayendo Datos_Variedades: {e}")

    # Fallback si no hay archivos
    return pd.DataFrame(columns=COLS_FICHA_INV)


def _normalizar_dataframe_inv(df: pd.DataFrame) -> pd.DataFrame:
    """Limpia caracteres, formatos numéricos y tipos de datos del DataFrame de Variedades INV."""
    df = df.copy()

    # Corrección de textos y acentos comunes
    def _limpiar_texto(val):
        if not isinstance(val, str) or pd.isna(val):
            return val
        return val.strip()

    for col in ["Flor", "Color", "Variedad", "Dia_Siembra"]:
        if col in df.columns:
            df[col] = df[col].apply(_limpiar_texto)

    # Asegurar nombres canónicos de columnas numéricas
    num_cols = ["Dia_Inicio", "Dia_Pico", "Dias_Ciclo", "Span_Dias", "Dias_Desb", "Desb_Corte", "Corte de Luz"]
    for col in num_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    return df


def obtener_variedades_base() -> pd.DataFrame:
    """Retorna únicamente las variedades individuales (excluyendo la fila Total/Promedio)."""
    df = inicializar_datos_variedades_inv()
    if df.empty:
        return df

    # Excluir fila de total si existe
    mask_variedad = df["Variedad"].notna() & (df["Flor"].astype(str).str.strip().str.lower() != "total")
    return df[mask_variedad].copy()


def calcular_fila_total(df_variedades: pd.DataFrame) -> dict:
    """Calcula la fila de Total / Promedios ponderados/aritméticos idéntica al archivo maestro."""
    if df_variedades.empty:
        return {
            "Flor": "Total", "Color": "", "Variedad": "",
            "Dia_Inicio": 0, "Dia_Pico": 0, "Dias_Ciclo": 0,
            "Span_Dias": "", "Dias_Desb": 0, "Desb_Corte": "",
            "Corte de Luz": 0, "Dia_Siembra": ""
        }

    dia_ini = df_variedades["Dia_Inicio"].mean()
    dia_pico = df_variedades["Dia_Pico"].mean()
    dias_ciclo = df_variedades["Dias_Ciclo"].mean()
    dias_desb = df_variedades["Dias_Desb"].mean()
    corte_luz = df_variedades["Corte de Luz"].mean()

    return {
        "Flor": "Total",
        "Color": "",
        "Variedad": "",
        "Dia_Inicio": int(round(dia_ini)) if pd.notna(dia_ini) else 0,
        "Dia_Pico": int(round(dia_pico)) if pd.notna(dia_pico) else 0,
        "Dias_Ciclo": int(round(dias_ciclo)) if pd.notna(dias_ciclo) else 0,
        "Span_Dias": "",
        "Dias_Desb": int(round(dias_desb)) if pd.notna(dias_desb) else 0,
        "Desb_Corte": "",
        "Corte de Luz": int(round(corte_luz)) if pd.notna(corte_luz) else 0,
        "Dia_Siembra": ""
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

        # Actualizar valor
        df_base.loc[mask, "Corte de Luz"] = float(nuevo_corte_luz)

        # Recalcular fila de total
        total_dict = calcular_fila_total(df_base)
        df_total = pd.DataFrame([total_dict])
        df_completo = pd.concat([df_base, df_total], ignore_index=True)

        os.makedirs(os.path.dirname(CSV_VARIEDADES_INV_PATH), exist_ok=True)
        df_completo.to_csv(CSV_VARIEDADES_INV_PATH, index=False, encoding="utf-8-sig")
        return True, f"Parámetro 'Corte de Luz' actualizado a {nuevo_corte_luz:.0f} días para la variedad '{variedad_nombre}'."
    except Exception as e:
        return False, f"Error al actualizar parámetro fenológico: {str(e)}"


def calcular_cronograma_labores(variedad_nombre: str, fecha_siembra: datetime.date) -> dict:
    """
    Calcula el cronograma exacto de labores culturales para un lote sembrado.
    Labores programadas:
    1. Corte de Luz (Fotoperiodo vegetativo)
    2. Desbotone en Campo (Poda de botones)
    3. Arranques / Inicio de Corte (Cosecha comercial)
    4. Pico de Cosecha
    5. Cierre de Cama / Desmonte
    """
    df_base = obtener_variedades_base()
    var_clean = variedad_nombre.strip().lower()
    fila_var = df_base[df_base["Variedad"].astype(str).str.strip().str.lower() == var_clean]

    if fila_var.empty:
        # Usar promedios estándar si no se encuentra
        corte_luz_dias = 17
        dias_desb = 61
        desb_corte = 13
        dia_inicio = 74
        dia_pico = 76
        dias_ciclo = 84
        flor = "Desconocida"
        color = "Desconocido"
    else:
        r = fila_var.iloc[0]
        corte_luz_dias = int(r["Corte de Luz"]) if pd.notna(r["Corte de Luz"]) else 17
        dias_desb = int(r["Dias_Desb"]) if pd.notna(r["Dias_Desb"]) else 61
        desb_corte = int(r["Desb_Corte"]) if pd.notna(r["Desb_Corte"]) else 13
        dia_inicio = int(r["Dia_Inicio"]) if pd.notna(r["Dia_Inicio"]) else 74
        dia_pico = int(r["Dia_Pico"]) if pd.notna(r["Dia_Pico"]) else 76
        dias_ciclo = int(r["Dias_Ciclo"]) if pd.notna(r["Dias_Ciclo"]) else 84
        flor = str(r.get("Flor", "N/A"))
        color = str(r.get("Color", "N/A"))

    fecha_corte_luz = fecha_siembra + datetime.timedelta(days=corte_luz_dias)
    fecha_desbotone = fecha_siembra + datetime.timedelta(days=dias_desb)
    fecha_arranques = fecha_siembra + datetime.timedelta(days=dia_inicio)
    fecha_pico = fecha_siembra + datetime.timedelta(days=dia_pico)
    fecha_cierre = fecha_siembra + datetime.timedelta(days=dias_ciclo)

    labores = [
        {
            "Orden": 1,
            "Labor": "💡 Corte de Luz",
            "Fase": "Inducción Floral",
            "Días desde Siembra": f"{corte_luz_dias} días",
            "Fecha Programada": fecha_corte_luz.strftime("%Y-%m-%d"),
            "Día Semana": _dia_semana_es(fecha_corte_luz.weekday()),
            "Objetivo Técnico": "Cese de iluminación artificial suplementaria para inducir días cortos e iniciar desarrollo floral.",
            "Semana": f"S{fecha_corte_luz.isocalendar()[1]}"
        },
        {
            "Orden": 2,
            "Labor": "✂️ Desbotone",
            "Fase": "Manejo Vegetativo",
            "Días desde Siembra": f"{dias_desb} días",
            "Fecha Programada": fecha_desbotone.strftime("%Y-%m-%d"),
            "Día Semana": _dia_semana_es(fecha_desbotone.weekday()),
            "Objetivo Técnico": f"Eliminación de botones laterales/secundarios para canalizar energía al tallo principal ({desb_corte} d antes de corte).",
            "Semana": f"S{fecha_desbotone.isocalendar()[1]}"
        },
        {
            "Orden": 3,
            "Labor": "🌾 Arranques (Inicio Corte)",
            "Fase": "Cosecha Comercial",
            "Días desde Siembra": f"{dia_inicio} días",
            "Fecha Programada": fecha_arranques.strftime("%Y-%m-%d"),
            "Día Semana": _dia_semana_es(fecha_arranques.weekday()),
            "Objetivo Técnico": "Corte de los primeros tallos con apertura comercial estandarizada.",
            "Semana": f"S{fecha_arranques.isocalendar()[1]}"
        },
        {
            "Orden": 4,
            "Labor": "📈 Pico de Producción",
            "Fase": "Pico de Cosecha",
            "Días desde Siembra": f"{dia_pico} días",
            "Fecha Programada": fecha_pico.strftime("%Y-%m-%d"),
            "Día Semana": _dia_semana_es(fecha_pico.weekday()),
            "Objetivo Técnico": "Máxima concentración semanal de tallos cosechados en el ciclo.",
            "Semana": f"S{fecha_pico.isocalendar()[1]}"
        },
        {
            "Orden": 5,
            "Labor": "🏁 Cierre de Cama",
            "Fase": "Desmonte y Rotación",
            "Días desde Siembra": f"{dias_ciclo} días",
            "Fecha Programada": fecha_cierre.strftime("%Y-%m-%d"),
            "Día Semana": _dia_semana_es(fecha_cierre.weekday()),
            "Objetivo Técnico": "Erradicación y desinfección de cama para preparación del siguiente ciclo de siembra.",
            "Semana": f"S{fecha_cierre.isocalendar()[1]}"
        }
    ]

    return {
        "Variedad": variedad_nombre,
        "Flor": flor,
        "Color": color,
        "FechaSiembra": fecha_siembra.strftime("%Y-%m-%d"),
        "CorteLuzDias": corte_luz_dias,
        "DiasDesbotone": dias_desb,
        "DiasInicio": dia_inicio,
        "DiasPico": dia_pico,
        "DiasCiclo": dias_ciclo,
        "Labores": labores
    }


def _dia_semana_es(weekday_idx: int) -> str:
    dias = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
    return dias[weekday_idx] if 0 <= weekday_idx < len(dias) else ""


def exportar_excel_comite_inv(df_variedades: pd.DataFrame) -> bytes:
    """
    Genera un archivo Excel (.xlsx) estilizado idéntico a la plantilla institucional
    solicitada para los informes de Comités INV:
    - Cabecera azul corporativo (#0057D2) con texto blanco y negrita.
    - Columna 'Corte de Luz' resaltada en amarillo (#FEF08A o #FFFF00) con texto oscuro.
    - Fila inferior de 'Total / Promedio' con fondo azul cielo suave (#BAE6FD) y negrita.
    - Formato de bordes limpios y autoajuste de columnas.
    """
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Datos_Variedades"

    # Encabezados
    headers = [
        "Flor", "Color", "Variedad", "Dia_Inicio", "Dia_Pico", 
        "Dias_Ciclo", "Span_Dias", "Dias_Desb", "Desb_Corte", 
        "Corte de Luz", "Dia_Siembra"
    ]
    ws.append(headers)

    # Estilos
    font_header = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    fill_header = PatternFill(start_color="0057D2", end_color="0057D2", fill_type="solid")
    align_header = Alignment(horizontal="center", vertical="center", wrap_text=True)

    font_data = Font(name="Calibri", size=10, bold=False, color="131E29")
    fill_corte_luz = PatternFill(start_color="FEF08A", end_color="FEF08A", fill_type="solid") # Amarillo Fiori
    font_corte_luz = Font(name="Calibri", size=10, bold=True, color="854D0E")

    font_total = Font(name="Calibri", size=11, bold=True, color="003A8C")
    fill_total = PatternFill(start_color="BAE6FD", end_color="BAE6FD", fill_type="solid") # Cyan suave

    thin_border_side = Side(style="thin", color="CBD5E1")
    border_cell = Border(left=thin_border_side, right=thin_border_side, top=thin_border_side, bottom=thin_border_side)

    # Aplicar estilos a la fila de cabecera
    ws.row_dimensions[1].height = 24
    for col_idx, col_name in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.font = font_header
        cell.fill = fill_header
        cell.alignment = align_header
        cell.border = border_cell

    # Insertar filas de datos
    df_limpio = df_variedades.copy()
    if "Variedad" in df_limpio.columns:
        # Filtrar fila total si viniera duplicada
        df_limpio = df_limpio[df_limpio["Flor"].astype(str).str.strip().str.lower() != "total"]

    for row_idx, r in enumerate(df_limpio.itertuples(index=False), start=2):
        ws.row_dimensions[row_idx].height = 19
        row_vals = [
            getattr(r, "Flor", ""),
            getattr(r, "Color", ""),
            getattr(r, "Variedad", ""),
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

            # Alineación numérica o centrada
            if col_idx in [4, 5, 6, 7, 8, 9, 10]:
                cell.alignment = Alignment(horizontal="right", vertical="center")
            elif col_idx in [1, 2, 11]:
                cell.alignment = Alignment(horizontal="left", vertical="center")
            else:
                cell.alignment = Alignment(horizontal="left", vertical="center")

            # Columna 'Corte de Luz' es la columna 10
            if col_idx == 10:
                cell.fill = fill_corte_luz
                cell.font = font_corte_luz
                cell.alignment = Alignment(horizontal="center", vertical="center")

    # Fila de Total / Promedios
    total_dict = calcular_fila_total(df_limpio)
    total_row_idx = ws.max_row + 1
    ws.row_dimensions[total_row_idx].height = 22

    total_vals = [
        "Total",
        "",
        "",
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
        if col_idx in [4, 5, 6, 8, 10]:
            cell.alignment = Alignment(horizontal="right" if col_idx != 10 else "center", vertical="center")
        else:
            cell.alignment = Alignment(horizontal="left", vertical="center")

    # Ajuste automático de ancho de columnas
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
