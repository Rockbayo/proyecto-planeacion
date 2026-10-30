import os
import io
import openpyxl
import pandas as pd
from datetime import date, datetime, timedelta
from sqlalchemy.orm import Session
from app.models.models import Variedad
from app.services.enraizamiento_service import (
    SEMANAS_ENRAIZAMIENTO,
    CAVIDADES_POR_BANDEJA,
    HORAS_JORNADA,
    TOTAL_HORAS_SEMANA_ESTANDAR,
    ARCHIVO_EJECUCION_REAL,
    sumar_semanas_iso,
    restar_semanas_iso,
    clasificar_temporada_semana,
    resolver_bloque_tentativo,
    obtener_dimensiones_camas_bloques,
)

RENDIMIENTO_SIEMBRA_ESTANDAR = 1700
DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data")
ARCHIVO_INFORMACION_CAMAS = os.path.join(DATA_DIR, "informacion_camas.csv")
if not os.path.exists(ARCHIVO_INFORMACION_CAMAS):
    ARCHIVO_INFORMACION_CAMAS = "informacion_camas.csv"

ARCHIVO_EJECUCION_REAL_SIEMBRA = "Ejecucion_Real_Siembra.csv"
ARCHIVO_EJECUCION_REAL_SIEMBRA_DETALLE = "Ejecucion_Real_Siembra_Detalle.csv"
RUTA_SHAREPOINT_SIEMBRAS = r"C:\Users\oscar.robayo\OneDrive - GR Chia S.A.S\Planos de Siembra - CH"
ARCHIVO_ESTRUCTURA_LOCAL = os.path.join(DATA_DIR, "Estructura.xlsx")
ARCHIVO_ESTRUCTURA_SHAREPOINT = os.path.join(RUTA_SHAREPOINT_SIEMBRAS, "Estructura", "Estructura.xlsx")

def calcular_mano_obra_siembra(
    plantas_por_dia: dict,
    rendimiento_hora: float = RENDIMIENTO_SIEMBRA_ESTANDAR,
    total_operarios_fijos: int = 6
) -> dict:
    """
    Calcula las horas-hombre y operarios requeridos por día y por semana para la siembra en campo.
    - Rendimiento estándar parametrizable (por defecto 1,700 esquejes/plantas por hora).
    - Jornada legal diaria: Lunes a Viernes 7.5h, Sábado 4.5h (42h semana).
    """
    rend = float(rendimiento_hora) if rendimiento_hora and rendimiento_hora > 0 else 1700.0
    n_ops = int(total_operarios_fijos) if total_operarios_fijos is not None and total_operarios_fijos >= 0 else 6

    dias = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado"]
    horas_req_dia = {}
    ops_req_dia = {}
    balance_ops_dia = {}
    estados_dia = {}

    tot_plantas = sum(plantas_por_dia.values()) if plantas_por_dia else 0
    tot_horas_req = 0.0

    for d in dias:
        p_d = plantas_por_dia.get(d, 0)
        h_jornada = HORAS_JORNADA.get(d, 7.5)

        h_req = round(p_d / rend, 1)
        tot_horas_req += h_req
        horas_req_dia[d] = h_req

        # Operarios necesarios para cubrir la labor en la jornada
        op_req = round(h_req / h_jornada, 1) if h_jornada > 0 else 0.0
        ops_req_dia[d] = op_req

        # Balance vs cuadrilla fija
        bal = round(n_ops - op_req, 1)
        balance_ops_dia[d] = bal

        if p_d == 0:
            estados_dia[d] = "⚪ SIN SIEMBRA"
        elif bal >= 0:
            estados_dia[d] = "🟢 CAPACIDAD CUBIERTA"
        elif bal >= -2.0:
            estados_dia[d] = "🟡 DÉFICIT MODERADO"
        else:
            estados_dia[d] = "🔴 DÉFICIT CRÍTICO"

    tot_horas_disp_sem = round(n_ops * TOTAL_HORAS_SEMANA_ESTANDAR, 1)
    tot_horas_req = round(tot_horas_req, 1)
    balance_horas_sem = round(tot_horas_disp_sem - tot_horas_req, 1)

    return {
        "rendimiento_hora": rend,
        "total_operarios_fijos": n_ops,
        "total_plantas": tot_plantas,
        "total_horas_requeridas": tot_horas_req,
        "total_horas_disponibles": tot_horas_disp_sem,
        "balance_horas_semanal": balance_horas_sem,
        "horas_requeridas_por_dia": horas_req_dia,
        "operarios_requeridos_por_dia": ops_req_dia,
        "balance_operarios_por_dia": balance_ops_dia,
        "estados_por_dia": estados_dia
    }

def cargar_ejecucion_real_siembra(semana_siembra: str = None) -> pd.DataFrame:
    """
    Carga el histórico o los registros de ejecución real de siembra en campo.
    Si se especifica semana_siembra, filtra por dicha semana.
    """
    if not os.path.exists(ARCHIVO_EJECUCION_REAL_SIEMBRA):
        return pd.DataFrame()
    try:
        df = pd.read_csv(ARCHIVO_EJECUCION_REAL_SIEMBRA)
        if df.empty or 'Semana_Siembra' not in df.columns:
            return pd.DataFrame()
        df['Semana_Siembra'] = df['Semana_Siembra'].astype(str).str.replace(r'\.0$', '', regex=True).str.strip()
        if semana_siembra:
            s_clean = str(semana_siembra).replace('.0', '').strip()
            return df[df['Semana_Siembra'] == s_clean].copy()
        return df
    except Exception as e:
        print(f"Error cargando ejecución real de siembra: {e}")
        return pd.DataFrame()

def guardar_ejecucion_real_siembra(semana_siembra: str, df_ejecucion: pd.DataFrame) -> dict:
    """
    Guarda o actualiza atómicamente la ejecución real de siembra en campo
    en el archivo maestro 'Ejecucion_Real_Siembra.csv'.
    Garantiza que la semana se actualice de forma directa y segura sin duplicar datos.
    """
    s_clean = str(semana_siembra).replace('.0', '').strip()
    if df_ejecucion is None or df_ejecucion.empty:
        return {"status": "error", "message": "No hay datos de ejecución para guardar."}

    df_nuevo = df_ejecucion.copy()
    df_nuevo['Semana_Siembra'] = s_clean
    df_nuevo['Fecha_Registro'] = date.today().isoformat()

    cols_requeridas = [
        'Semana_Siembra', 'Semana_Enraizamiento', 'Flor', 'Color', 'Variedad',
        'Bloque_Destino', 'Dia_Programado', 'Camas_Campo', 'Plantas_Sembradas',
        'Bandejas_112', 'Camas_Reales', 'Plantas_Reales', 'Bloque_Real', 'Dia_Real',
        'Merma_Trasplante_%', 'Cumplimiento_%', 'Observaciones', 'Fecha_Registro'
    ]
    for c in cols_requeridas:
        if c not in df_nuevo.columns:
            df_nuevo[c] = ""

    df_existente = pd.DataFrame()
    if os.path.exists(ARCHIVO_EJECUCION_REAL_SIEMBRA):
        try:
            df_existente = pd.read_csv(ARCHIVO_EJECUCION_REAL_SIEMBRA)
            if not df_existente.empty and 'Semana_Siembra' in df_existente.columns:
                df_existente['Semana_Siembra'] = df_existente['Semana_Siembra'].astype(str).str.replace(r'\.0$', '', regex=True).str.strip()
                df_existente = df_existente[df_existente['Semana_Siembra'] != s_clean].copy()
        except Exception:
            df_existente = pd.DataFrame()

    df_final = pd.concat([df_existente, df_nuevo[cols_requeridas]], ignore_index=True)
    df_final.to_csv(ARCHIVO_EJECUCION_REAL_SIEMBRA, index=False)

    return {
        "status": "success",
        "message": f"Ejecución real de la semana S{s_clean[2:]} guardada exitosamente ({len(df_nuevo)} registros).",
        "total_registros": len(df_final)
    }

# =============================================================================
# GESTIÓN FÍSICA DE CAMAS (PLANO DE CAMAS) Y DETALLE DE SIEMBRA PARA RPA
# =============================================================================

def cargar_informacion_camas() -> pd.DataFrame:
    """
    Carga el censo y plano físico de camas de la finca ('informacion_camas.csv')
    con parámetros de Bloque, Lado, Nave, Cama, Área, Cortinas, Líneas y Líneas/Cortina.
    """
    if os.path.exists(ARCHIVO_INFORMACION_CAMAS):
        try:
            df = pd.read_csv(ARCHIVO_INFORMACION_CAMAS, dtype={
                'Bloque': str, 'Lado': str, 'Nave': str, 'Cama': str, 'Concat': str
            })
            df['Bloque'] = df['Bloque'].astype(str).str.zfill(2)
            df['Lado'] = df['Lado'].astype(str).str.upper()
            df['Cama'] = df['Cama'].astype(str).str.zfill(3)
            df['Nave'] = df['Nave'].astype(str).str.zfill(2)
            df['Concat'] = df['Bloque'] + df['Lado'] + df['Cama']
            if 'Cortinas' in df.columns:
                df['Cortinas'] = pd.to_numeric(df['Cortinas'], errors='coerce').fillna(10.0)
            if 'Lineas' in df.columns:
                df['Lineas'] = pd.to_numeric(df['Lineas'], errors='coerce')
            if 'Area' in df.columns:
                df['Area'] = pd.to_numeric(df['Area'], errors='coerce').fillna(58.625)
            # Recalcular Lineas_Cortina dinámicamente
            df['Lineas_Cortina'] = df.apply(
                lambda r: round(r['Lineas'] / r['Cortinas'], 2) if pd.notnull(r['Lineas']) and r['Cortinas'] > 0 else None,
                axis=1
            )
            return df
        except Exception as e:
            print(f"Error cargando informacion_camas: {e}")
    return pd.DataFrame()

def guardar_informacion_camas(df_camas: pd.DataFrame) -> dict:
    """
    Actualiza y persiste el plano físico de camas ('informacion_camas.csv').
    Recalcula automáticamente la métrica técnica Líneas/Cortina.
    """
    if df_camas is None or df_camas.empty:
        return {"status": "error", "message": "No hay datos de camas para guardar."}
    try:
        df_save = df_camas.copy()
        df_save['Bloque'] = df_save['Bloque'].astype(str).str.zfill(2)
        df_save['Lado'] = df_save['Lado'].astype(str).str.upper()
        df_save['Cama'] = df_save['Cama'].astype(str).str.zfill(3)
        df_save['Nave'] = df_save['Nave'].astype(str).str.zfill(2)
        df_save['Concat'] = df_save['Bloque'] + df_save['Lado'] + df_save['Cama']
        df_save['Cortinas'] = pd.to_numeric(df_save['Cortinas'], errors='coerce').fillna(10.0)
        df_save['Lineas'] = pd.to_numeric(df_save['Lineas'], errors='coerce')
        df_save['Lineas_Cortina'] = df_save.apply(
            lambda r: round(r['Lineas'] / r['Cortinas'], 2) if pd.notnull(r['Lineas']) and r['Cortinas'] > 0 else None,
            axis=1
        )
        df_save.to_csv(ARCHIVO_INFORMACION_CAMAS, index=False, encoding='utf-8')
        return {
            "status": "success",
            "message": f"Plano de camas actualizado exitosamente ({len(df_save)} camas calibradas).",
            "total_camas": len(df_save)
        }
    except Exception as e:
        return {"status": "error", "message": f"Error al guardar plano de camas: {str(e)}"}

def obtener_parametros_cama(bloque: str, lado: str, cama: str, df_camas: pd.DataFrame = None) -> dict:
    """
    Consulta la geometría de una cama en el plano físico (Cortinas, Líneas, Líneas/Cortina).
    Si la cama no tiene líneas calibradas, retorna pendiente=True para alertar al operario.
    """
    if df_camas is None or df_camas.empty:
        df_camas = cargar_informacion_camas()

    b_str = str(bloque).strip().zfill(2)
    l_str = str(lado).strip().upper()
    c_int = int(cama) if str(cama).strip().isdigit() else 1
    c_str = f"{c_int:03d}"
    concat = f"{b_str}{l_str}{c_str}"

    if not df_camas.empty and 'Concat' in df_camas.columns:
        match = df_camas[df_camas['Concat'] == concat]
        if not match.empty:
            r = match.iloc[0]
            cort = float(r.get('Cortinas', 10.0)) if pd.notnull(r.get('Cortinas')) else 10.0
            lin = float(r.get('Lineas')) if pd.notnull(r.get('Lineas')) else None
            lin_cort = float(r.get('Lineas_Cortina')) if pd.notnull(r.get('Lineas_Cortina')) else (round(lin / cort, 2) if lin and cort > 0 else None)
            return {
                "concat": concat,
                "bloque": b_str,
                "lado": l_str,
                "cama": c_str,
                "encontrada": True,
                "pendiente": lin is None,
                "cortinas": cort,
                "lineas": lin,
                "lineas_cortina": lin_cort,
                "area": float(r.get('Area', 58.625)) if pd.notnull(r.get('Area')) else 58.625
            }

    # Fallback predeterminado si no se encuentra
    return {
        "concat": concat,
        "bloque": b_str,
        "lado": l_str,
        "cama": c_str,
        "encontrada": False,
        "pendiente": True,
        "cortinas": 10.0,
        "lineas": None,
        "lineas_cortina": 21.3,
        "area": 58.625
    }



def obtener_disponibilidad_camas_campo(df_camas: pd.DataFrame = None) -> tuple[pd.DataFrame, dict, pd.DataFrame]:
    """
    Determina con exactitud el estado físico real de ocupación y disponibilidad de las camas de la finca.
    Prioriza la consulta directa e indexada en SQLite (< 5ms) con fallback transparente a archivo plano.
    """
    try:
        from app.services.database_sync_service import obtener_disponibilidad_camas_desde_db
        return obtener_disponibilidad_camas_desde_db()
    except Exception:
        pass

    import glob
    if df_camas is None or df_camas.empty:
        df_camas = cargar_informacion_camas()

    df_camas = df_camas.copy()
    df_camas['b_str'] = df_camas['Bloque'].apply(lambda x: f"{int(float(x)):02d}" if pd.notnull(x) and str(x).replace('.','').isdigit() else str(x).zfill(2))
    df_camas['l_str'] = df_camas['Lado'].astype(str).str.strip().str.upper()
    df_camas['c_str'] = df_camas['Cama'].apply(lambda x: f"{int(float(x)):03d}" if pd.notnull(x) and str(x).replace('.','').isdigit() else str(x).zfill(3))
    df_camas['Concat'] = df_camas['b_str'] + df_camas['l_str'] + df_camas['c_str']

    camas_ocupadas = {}

    # 1. Leer Siembra Actual de la finca
    candidatos_act = glob.glob("Siembra Actual*.xlsx") + glob.glob("data/Siembra Actual*.xlsx")
    if candidatos_act:
        try:
            df_act = pd.read_excel(candidatos_act[0])
            for _, r in df_act.iterrows():
                b = f"{int(float(r['Bloque'])):02d}" if pd.notnull(r.get('Bloque')) and str(r.get('Bloque')).replace('.','').isdigit() else ''
                l = str(r.get('Lado', '')).strip().upper()
                c = f"{int(float(r['Cama'])):03d}" if pd.notnull(r.get('Cama')) and str(r.get('Cama')).replace('.','').isdigit() else ''
                if b and l and c:
                    concat = f"{b}{l}{c}"
                    camas_ocupadas[concat] = {
                        'variedad': str(r.get('Variedad', '')).strip(),
                        'flor': str(r.get('Flor', '')).strip(),
                        'fecha_siembra': str(r.get('Fecha de siembra', ''))[:10],
                        'plantas': int(float(r.get('Total plantas', 0))) if pd.notnull(r.get('Total plantas')) and str(r.get('Total plantas')).replace('.','').isdigit() else 0
                    }
        except Exception as e:
            print("Aviso al leer Siembra Actual:", e)

    # 2. Sumar ejecuciones registradas en plataforma
    if os.path.exists(ARCHIVO_EJECUCION_REAL_SIEMBRA_DETALLE):
        try:
            df_ej = pd.read_csv(ARCHIVO_EJECUCION_REAL_SIEMBRA_DETALLE, dtype=str)
            for _, r in df_ej.iterrows():
                b = str(r.get('Bloque', '')).strip().zfill(2)
                l = str(r.get('Lado', '')).strip().upper()
                c = f"{int(r['Cama']):03d}" if str(r.get('Cama', '')).strip().isdigit() else str(r.get('Cama', '')).strip().zfill(3)
                if b and l and c:
                    concat = f"{b}{l}{c}"
                    if concat not in camas_ocupadas:
                        camas_ocupadas[concat] = {
                            'variedad': str(r.get('Variedad', '')).strip(),
                            'flor': str(r.get('Flor', '')).strip(),
                            'fecha_siembra': str(r.get('Fecha_Siembra', ''))[:10],
                            'plantas': int(float(r.get('Plantas', 0))) if str(r.get('Plantas', '')).replace('.','').isdigit() else 0
                        }
        except Exception as e:
            print("Aviso al leer detalle existente:", e)

    df_camas['Estado_Campo'] = df_camas['Concat'].apply(lambda x: 'Ocupada' if x in camas_ocupadas else 'Libre')
    df_camas['Variedad_Activa'] = df_camas['Concat'].apply(lambda x: camas_ocupadas[x]['variedad'] if x in camas_ocupadas else '')
    df_camas['Fecha_Siembra_Activa'] = df_camas['Concat'].apply(lambda x: camas_ocupadas[x]['fecha_siembra'] if x in camas_ocupadas else '')

    resumen = df_camas.groupby('b_str')['Estado_Campo'].value_counts().unstack(fill_value=0)
    for col in ['Libre', 'Ocupada']:
        if col not in resumen.columns:
            resumen[col] = 0
    resumen['Total'] = resumen['Libre'] + resumen['Ocupada']
    resumen['Libres'] = resumen['Libre']
    resumen['Ocupadas'] = resumen['Ocupada']
    resumen['Pct_Libre'] = (resumen['Libre'] / resumen['Total'] * 100).round(1)

    return df_camas, camas_ocupadas, resumen


def obtener_variedades_programa_semanal(res_siembra: dict) -> list[dict]:
    """
    Extrae las variedades programadas para la semana actual a partir del plano operativo
    generado desde el enraizamiento (res_siembra['df_plano_detallado']).
    Retorna lista de diccionarios con:
    'variedad', 'flor', 'color', 'plantas_programadas', 'camas_programadas', 'bandejas_programadas', 'bloque_sugerido'
    """
    if not res_siembra or 'df_plano_detallado' not in res_siembra:
        return []
    df_p = res_siembra['df_plano_detallado']
    if df_p is None or df_p.empty:
        return []

    variedades = []
    grp = df_p.groupby(['Variedad', 'Flor'], as_index=False).agg({
        'Color': 'first',
        'Plantas_Sembradas': 'sum',
        'Camas_Campo': 'sum',
        'Bandejas_112': 'sum',
        'Bloque_Destino': lambda x: ', '.join(sorted(set(str(v) for v in x if str(v).strip())))
    })

    for _, r in grp.iterrows():
        variedades.append({
            'variedad': str(r['Variedad']).strip(),
            'flor': str(r['Flor']).strip(),
            'color': str(r['Color']).strip(),
            'plantas_programadas': int(r['Plantas_Sembradas']),
            'camas_programadas': round(float(r['Camas_Campo']), 1),
            'bandejas_programadas': int(r['Bandejas_112']),
            'bloque_sugerido': str(r['Bloque_Destino']).strip()
        })

    variedades.sort(key=lambda x: x['plantas_programadas'], reverse=True)
    return variedades


def calcular_disponibilidad_camas_con_saldos(
    df_camas_global: pd.DataFrame,
    camas_ocupadas_previas: dict,
    df_ejecucion_semana: pd.DataFrame = None
) -> tuple[pd.DataFrame, list[dict]]:
    """
    Calcula la disponibilidad real y precisa de camas considerando:
    1. Ocupación histórica previa (Siembras Activas).
    2. Ejecuciones de siembra registradas en la semana (tanto completas como parciales).
    3. Saldos reales de cortinas disponibles por cama.
    4. Cierre y bloqueo automático cuando una cama queda 100% llena (saldo == 0).
    """
    import re
    if df_camas_global is None or df_camas_global.empty:
        df_camas_global = cargar_informacion_camas()

    df_camas = df_camas_global.copy()
    if 'b_str' not in df_camas.columns:
        df_camas['b_str'] = df_camas['Bloque'].apply(lambda x: f"{int(float(x)):02d}" if pd.notnull(x) and str(x).replace('.','').isdigit() else str(x).zfill(2))
    if 'l_str' not in df_camas.columns:
        df_camas['l_str'] = df_camas['Lado'].astype(str).str.strip().str.upper()
    if 'c_str' not in df_camas.columns:
        df_camas['c_str'] = df_camas['Cama'].apply(lambda x: f"{int(float(x)):03d}" if pd.notnull(x) and str(x).replace('.','').isdigit() else str(x).zfill(3))
    if 'Concat' not in df_camas.columns:
        df_camas['Concat'] = df_camas['b_str'] + df_camas['l_str'] + df_camas['c_str']

    dict_ocup = camas_ocupadas_previas or {}

    # Mapear ejecuciones acumuladas en la semana
    ej_map = {}
    if df_ejecucion_semana is not None and not df_ejecucion_semana.empty:
        for _, r in df_ejecucion_semana.iterrows():
            b = str(r.get('Bloque', '')).replace('Bloque', '').strip().zfill(2)
            l = str(r.get('Lado', '')).strip().upper()
            c = str(r.get('Cama', '')).strip()
            m_full = re.match(r'^(\d+)[-_](\d+)[-_]?([a-zA-Z])$', c)
            if m_full:
                b = f"{int(m_full.group(1)):02d}"
                c = f"{int(m_full.group(2)):03d}"
                l = m_full.group(3).upper()
            elif re.match(r'^\d+$', c):
                c = f"{int(c):03d}"

            concat_k = f"{b}{l}{c}"
            if concat_k not in ej_map:
                ej_map[concat_k] = []
            ej_map[concat_k].append(r)

    registros = []
    disponibles = []

    for _, c in df_camas.iterrows():
        concat = str(c['Concat']).strip()
        b_str = str(c['b_str']).strip()
        l_str = str(c['l_str']).strip()
        c_str = str(c['c_str']).strip()
        fallbacks_lin_cort = {
            '01': 20.91, '02': 21.35, '03': 22.67, '04': 21.43, '05': 20.50, '06': 21.30
        }
        fallbacks_cortinas = {
            '01': 10.0, '02': 10.0, '03': 10.0, '04': 9.0, '05': 9.0, '06': 10.0
        }
        cap_def = fallbacks_cortinas.get(b_str, 10.0)
        lin_def = fallbacks_lin_cort.get(b_str, 21.30)

        cap_cort = float(c.get('Cortinas', cap_def)) if pd.notnull(c.get('Cortinas')) and float(c.get('Cortinas', 0)) > 0 else cap_def
        lin_cort = float(c.get('Lineas_Cortina', lin_def)) if pd.notnull(c.get('Lineas_Cortina')) and float(c.get('Lineas_Cortina', 0)) > 0 else lin_def
        val_lin = c.get('Lineas')
        tot_lineas = float(val_lin) if pd.notnull(val_lin) and float(val_lin) > 0 else round(cap_cort * lin_cort, 1)

        ocup_prev = cap_cort if concat in dict_ocup else 0.0

        cort_ej = 0.0
        filas_ej = ej_map.get(concat, [])
        for r_ej in filas_ej:
            comp = str(r_ej.get('Cama_Completa', 'Si')).strip().lower() == 'si'
            if comp:
                cort_ej = max(0.0, cap_cort - ocup_prev)
                break
            else:
                try:
                    cort_ej += float(r_ej.get('Cortinas', 0.0))
                except (ValueError, TypeError):
                    cort_ej += 0.0

        tot_ocup = ocup_prev + cort_ej
        saldo_cort = max(0.0, cap_cort - tot_ocup)

        if saldo_cort <= 0.001 or tot_ocup >= cap_cort:
            estado = 'Ocupada'
        elif tot_ocup > 0.001:
            estado = 'Parcial'
        else:
            estado = 'Libre'

        item = {
            'Concat': concat,
            'Bloque': b_str,
            'Lado': l_str,
            'Cama': c_str,
            'Capacidad_Cortinas': cap_cort,
            'Cortinas_Ocupadas': round(tot_ocup, 2),
            'Saldo_Cortinas': round(saldo_cort, 2),
            'Lineas_Cortina': lin_cort,
            'Lineas': tot_lineas,
            'Nave': str(c.get('Nave', '')).strip(),
            'Estado': estado,
            'Variedad_Activa': dict_ocup.get(concat, {}).get('variedad', '') if concat in dict_ocup else ''
        }
        registros.append(item)

        if estado in ['Libre', 'Parcial'] and saldo_cort > 0.001:
            estado_txt = "Libre" if estado == "Libre" else f"Parcial ({saldo_cort:.1f}/{cap_cort:.1f} cort.)"
            item_disp = dict(item)
            item_disp['label'] = f"{b_str}-{c_str}-{l_str} ({estado_txt})"
            item_disp['cod_cama'] = f"{b_str}-{c_str}-{l_str}"
            disponibles.append(item_disp)

    df_saldos = pd.DataFrame(registros)
    return df_saldos, disponibles


def actualizar_geometria_cama_en_db(concat: str, cortinas: float, lineas_cortina: float, lineas: float = None) -> dict:
    """
    Actualiza en caliente la geometría física (cortinas y ratio líneas/cortina)
    de una cama en la tabla SQLite CamaFisica y sincroniza el archivo en memoria.
    """
    import re
    from app.core.database import SessionLocal
    from app.models.models import CamaFisica
    db_sess = SessionLocal()
    try:
        cama = db_sess.query(CamaFisica).filter(CamaFisica.concat == concat).first()
        if not cama:
            m = re.match(r'^(\d{2})([A-Z])(\d{3})$', concat)
            b = m.group(1) if m else "01"
            l = m.group(2) if m else "A"
            c = m.group(3) if m else "001"
            cama = CamaFisica(
                concat=concat,
                sede="CH",
                bloque=b,
                lado=l,
                cama=c,
                nave=1,
                area_m2=58.625,
                cortinas=cortinas,
                lineas=lineas if lineas is not None else (cortinas * lineas_cortina),
                lineas_cortina=lineas_cortina
            )
            db_sess.add(cama)
        else:
            cama.cortinas = float(cortinas)
            if lineas is not None:
                cama.lineas = float(lineas)
            cama.lineas_cortina = float(lineas_cortina)

        db_sess.commit()
        # Sincronizar también el archivo CSV de camas si existe
        try:
            if os.path.exists(ARCHIVO_INFORMACION_CAMAS):
                df_csv = pd.read_csv(ARCHIVO_INFORMACION_CAMAS, dtype=str)
                m_c = df_csv['Concat'].str.strip() == concat.strip()
                if m_c.any():
                    df_csv.loc[m_c, 'Cortinas'] = f"{cortinas:.1f}"
                    if lineas is not None:
                        df_csv.loc[m_c, 'Lineas'] = f"{lineas:.1f}"
                    df_csv.loc[m_c, 'Lineas_Cortina'] = f"{lineas_cortina:.2f}"
                    df_csv.to_csv(ARCHIVO_INFORMACION_CAMAS, index=False, encoding='utf-8')
        except Exception:
            pass
        return {"status": "success", "message": f"Geometría de cama {concat} calibrada a {cortinas:.1f} cortinas y {lineas_cortina:.2f} lín/cort."}
    except Exception as e:
        db_sess.rollback()
        return {"status": "error", "message": f"Error actualizando geometría de cama: {str(e)}"}
    finally:
        db_sess.close()


def verificar_y_completar_detalle_siembra(
    df_detalle: pd.DataFrame,
    df_camas: pd.DataFrame = None,
    map_var_flor: dict = None,
    fecha_labor_defecto: str = None,
    dict_ocupadas: dict = None
) -> tuple[pd.DataFrame, dict]:
    """
    Verifica y completa integralmente la grilla de siembra diaria:
    1. Asigna automáticamente 'Flor' según la variedad (desde map_var_flor o base de datos).
    2. Enlaza con el plano físico de camas ('Informacion_Camas'):
       - Valida existencia física de la cama (Bloque + Lado + Cama).
       - Obtiene cortinas estándar, líneas y calcula líneas/cortina reales.
       - Si faltan líneas en el plano físico, alerta al operario y usa el promedio estándar (21.3).
    3. Asegura coherencia de 'Cama Completa' vs número de cortinas registradas.
    4. Calcula automáticamente las plantas: int(round(Líneas/Cortina * Cortinas * Plantas/Línea)).
    5. Protege la fecha de labor para que no se corrompa por digitación manual.
    6. Emite un dict de métricas y alertas de aseguramiento de calidad.
    """
    if df_detalle is None or df_detalle.empty:
        return pd.DataFrame(), {
            'total_camas_validas': 0, 'camas_ok': 0, 'camas_sin_lineas': 0,
            'camas_discrepancia_cortinas': 0, 'camas_inexistentes': 0, 'alertas': []
        }

    if df_camas is None or df_camas.empty:
        df_camas = cargar_informacion_camas()

    fecha_uso = str(fecha_labor_defecto or date.today().isoformat())[:10]
    df_res = df_detalle.copy()

    cols_requeridas = [
        'Bloque', 'Lado', 'Cama', 'Flor', 'Variedad', 'Fecha_Siembra',
        'Cama_Completa', 'Plantas_Linea', 'Cortinas', 'Lineas_Cortina',
        'Plantas', 'Verificacion', 'Observaciones'
    ]
    for col in cols_requeridas:
        if col not in df_res.columns:
            df_res[col] = ''

    alertas = []
    ok_count = 0
    pend_lines_count = 0
    curt_mismatch_count = 0
    not_found_count = 0

    for idx in df_res.index:
        c_str = str(df_res.at[idx, 'Cama'] or '').strip()
        v_str = str(df_res.at[idx, 'Variedad'] or '').strip()

        # Proteger siempre la fecha con la fecha de la labor activa
        df_res.at[idx, 'Fecha_Siembra'] = fecha_uso

        if not c_str and not v_str:
            df_res.at[idx, 'Verificacion'] = ''
            continue

        if not c_str or not v_str:
            df_res.at[idx, 'Verificacion'] = '⚪ Incompleta (Cama o Variedad pendiente)'
            continue

        b_str = str(df_res.at[idx, 'Bloque'] or '01').replace('Bloque', '').strip().zfill(2)
        l_str = str(df_res.at[idx, 'Lado'] or 'A').strip().upper()
        
        # Reconocimiento flexible y robusto de formatos de cama ('03-021-A', '021-A', '101a', '101')
        import re
        m_full = re.match(r'^(\d+)[-_](\d+)[-_]?([a-zA-Z])$', c_str)
        m_dash = re.match(r'^(\d+)[-_]([a-zA-Z])$', c_str)
        m_nodash = re.match(r'^(\d+)([a-zA-Z])$', c_str)
        m_num = re.match(r'^(\d+)$', c_str)

        if m_full:
            b_str = f"{int(m_full.group(1)):02d}"
            c_clean = f"{int(m_full.group(2)):03d}"
            l_str = m_full.group(3).upper()
        elif m_dash:
            c_clean = f"{int(m_dash.group(1)):03d}"
            l_str = m_dash.group(2).upper()
            concat_curr = f"{b_str}{l_str}{c_clean}"
            if df_camas is not None and not df_camas.empty and concat_curr not in df_camas['Concat'].values:
                cand_beds = df_camas[(df_camas['Cama'].astype(str).str.zfill(3) == c_clean) & (df_camas['Lado'].astype(str).str.upper() == l_str)]
                if not cand_beds.empty:
                    b_elegido = None
                    for _, r_cand in cand_beds.iterrows():
                        b_cand = f"{int(float(r_cand['Bloque'])):02d}" if str(r_cand['Bloque']).replace('.','').isdigit() else str(r_cand['Bloque']).zfill(2)
                        concat_cand = f"{b_cand}{l_str}{c_clean}"
                        if dict_ocupadas is None or concat_cand not in dict_ocupadas:
                            b_elegido = b_cand
                            break
                    if not b_elegido:
                        b_cand_raw = cand_beds.iloc[0]['Bloque']
                        b_elegido = f"{int(float(b_cand_raw)):02d}" if str(b_cand_raw).replace('.','').isdigit() else str(b_cand_raw).zfill(2)
                    b_str = b_elegido
        elif m_nodash:
            c_clean = f"{int(m_nodash.group(1)):03d}"
            l_str = m_nodash.group(2).upper()
            concat_curr = f"{b_str}{l_str}{c_clean}"
            if df_camas is not None and not df_camas.empty and concat_curr not in df_camas['Concat'].values:
                cand_beds = df_camas[(df_camas['Cama'].astype(str).str.zfill(3) == c_clean) & (df_camas['Lado'].astype(str).str.upper() == l_str)]
                if not cand_beds.empty:
                    b_cand_raw = cand_beds.iloc[0]['Bloque']
                    b_str = f"{int(float(b_cand_raw)):02d}" if str(b_cand_raw).replace('.','').isdigit() else str(b_cand_raw).zfill(2)
        elif m_num:
            c_clean = f"{int(m_num.group(1)):03d}"
        else:
            c_clean = c_str.zfill(3)

        df_res.at[idx, 'Bloque'] = b_str
        df_res.at[idx, 'Lado'] = l_str
        df_res.at[idx, 'Cama'] = c_str
        df_res.at[idx, 'Variedad'] = v_str

        # 1. Asignar automáticamente Flor según la variedad
        flor_auto = map_var_flor.get(v_str, '') if map_var_flor else ''
        if not flor_auto:
            flor_auto = str(df_res.at[idx, 'Flor'] or 'Estándar').strip()
            if flor_auto in ['', 'nan', 'None']:
                flor_auto = 'Estándar'
        df_res.at[idx, 'Flor'] = flor_auto

        # 2. Consultar plano físico de camas
        p_cama = obtener_parametros_cama(b_str, l_str, c_clean, df_camas)
        encontrada = p_cama.get('encontrada', False)
        cort_plano = float(p_cama.get('cortinas', 10.0))
        ratio_plano = p_cama.get('lineas_cortina')

        # 3. Cortinas y densidad
        cort_actual = df_res.at[idx, 'Cortinas']
        try:
            cort_val = float(cort_actual) if pd.notnull(cort_actual) and float(cort_actual) > 0 else cort_plano
        except Exception:
            cort_val = cort_plano
        df_res.at[idx, 'Cortinas'] = round(cort_val, 1)

        pl_lin_actual = df_res.at[idx, 'Plantas_Linea']
        try:
            pl_lin_val = int(pl_lin_actual) if pd.notnull(pl_lin_actual) and int(pl_lin_actual) > 0 else 24
        except Exception:
            pl_lin_val = 24
        df_res.at[idx, 'Plantas_Linea'] = pl_lin_val

        cama_comp_raw = str(df_res.at[idx, 'Cama_Completa'] or 'Si').strip().lower()
        es_cama_completa = cama_comp_raw in ['si', 's', 'true', '1', 'cama completa']
        df_res.at[idx, 'Cama_Completa'] = 'Si' if es_cama_completa else 'No'

        # 4. Cálculo de líneas y plantas
        if ratio_plano is not None and float(ratio_plano) > 0:
            ratio_uso = float(ratio_plano)
            tiene_lineas = True
        else:
            ratio_uso = 21.3
            tiene_lineas = False

        df_res.at[idx, 'Lineas_Cortina'] = round(ratio_uso, 2)
        plantas_calc = int(float(ratio_uso) * float(cort_val) * int(pl_lin_val))
        df_res.at[idx, 'Plantas'] = plantas_calc

        # 5. Estado de Aseguramiento y Verificación
        concat_cama = f"{b_str}{l_str}{c_clean}"
        if not encontrada:
            not_found_count += 1
            st_text = '🔴 Cama no existe en plano'
            alertas.append(f'Cama {b_str}{l_str}{c_clean}: No existe en el plano físico (verifique bloque y cama).')
        elif dict_ocupadas and concat_cama in dict_ocupadas:
            info_oc = dict_ocupadas[concat_cama]
            st_text = f"⚠️ Ocupada ({info_oc['variedad']})"
            alertas.append(f"Cama {b_str}{l_str}{c_clean}: Ocupada en campo por {info_oc['variedad']} (sembrada {info_oc['fecha_siembra']}). Verifique rotación.")
            ok_count += 1
        elif not tiene_lineas:
            pend_lines_count += 1
            st_text = '🟡 Faltan líneas en plano'
            alertas.append(f'Cama {b_str}{l_str}{c_clean}: No tiene líneas registradas en plano. Usando promedio estándar 21.3 lín/cort ({plantas_calc:,d} plantas).')
        elif es_cama_completa and abs(cort_val - cort_plano) > 0.01:
            curt_mismatch_count += 1
            st_text = f'🟡 Revisar cortinas ({cort_val:.1f} vs {cort_plano:.1f})'
            alertas.append(f'Cama {b_str}{l_str}{c_clean}: Marcada como Completa pero cortinas digitadas ({cort_val:.1f}) difieren del plano ({cort_plano:.1f}).')
        else:
            ok_count += 1
            st_text = '🟢 OK Verificada (Libre)'

        df_res.at[idx, 'Verificacion'] = st_text

    total_validas = ok_count + pend_lines_count + curt_mismatch_count + not_found_count
    metrics = {
        'total_camas_validas': total_validas,
        'camas_ok': ok_count,
        'camas_sin_lineas': pend_lines_count,
        'camas_discrepancia_cortinas': curt_mismatch_count,
        'camas_inexistentes': not_found_count,
        'alertas': alertas
    }
    return df_res, metrics

def cargar_detalle_ejecucion_siembra(semana_siembra: str = None) -> pd.DataFrame:
    """
    Carga el registro detallado cama a cama de la siembra real en campo ('Ejecucion_Real_Siembra_Detalle.csv').
    """
    if not os.path.exists(ARCHIVO_EJECUCION_REAL_SIEMBRA_DETALLE):
        return pd.DataFrame()
    try:
        df = pd.read_csv(ARCHIVO_EJECUCION_REAL_SIEMBRA_DETALLE)
        if df.empty or 'Semana_Siembra' not in df.columns:
            return pd.DataFrame()
        df['Semana_Siembra'] = df['Semana_Siembra'].astype(str).str.replace(r'\.0$', '', regex=True).str.strip()
        if semana_siembra:
            s_clean = str(semana_siembra).replace('.0', '').strip()
            return df[df['Semana_Siembra'] == s_clean].copy()
        return df
    except Exception as e:
        print(f"Error cargando detalle de siembra: {e}")
        return pd.DataFrame()

def guardar_detalle_ejecucion_siembra(semana_siembra: str, df_detalle: pd.DataFrame) -> dict:
    """
    Guarda de forma estrictamente IDEMPOTENTE el registro diario de camas sembradas
    en 'Ejecucion_Real_Siembra_Detalle.csv' sin sobreescribir ni duplicar registros de días anteriores.
    Clave de unicidad: (Semana_Siembra, Bloque, Lado, Cama, Fecha_Siembra).
    """
    s_clean = str(semana_siembra).replace('.0', '').strip()
    if df_detalle is None or df_detalle.empty:
        return {"status": "error", "message": "No hay datos de detalle para guardar."}

    df_nuevo = df_detalle.copy()
    
    # 1. Filtrar únicamente filas con Cama y Variedad válidas (ignorar plantillas vacías)
    df_nuevo = df_nuevo[
        df_nuevo['Cama'].astype(str).str.strip().ne('') &
        df_nuevo['Cama'].astype(str).str.strip().ne('000') &
        df_nuevo['Variedad'].astype(str).str.strip().ne('')
    ].copy()

    if df_nuevo.empty:
        return {"status": "warning", "message": "No se encontraron camas con información completa (Cama y Variedad requeridas)."}

    df_nuevo['Semana_Siembra'] = s_clean
    df_nuevo['Fecha_Registro'] = date.today().isoformat()

    cols_detalle = [
        'Semana_Siembra', 'Fecha_Siembra', 'Bloque', 'Lado', 'Cama', 'Flor', 'Variedad',
        'Cama_Completa', 'Plantas_Linea', 'Cortinas', 'Lineas_Cortina', 'Plantas',
        'Observaciones', 'Fecha_Registro'
    ]
    for c in cols_detalle:
        if c not in df_nuevo.columns:
            df_nuevo[c] = ""

    # Normalizar formatos para unicidad exacta
    df_nuevo['Bloque'] = df_nuevo['Bloque'].astype(str).str.zfill(2)
    df_nuevo['Lado'] = df_nuevo['Lado'].astype(str).str.upper()
    df_nuevo['Cama'] = df_nuevo['Cama'].apply(lambda x: f"{int(x):03d}" if str(x).strip().isdigit() else str(x).strip().zfill(3))
    df_nuevo['Fecha_Siembra'] = df_nuevo['Fecha_Siembra'].astype(str).str[:10]
    df_nuevo['Plantas'] = pd.to_numeric(df_nuevo['Plantas'], errors='coerce').fillna(0).astype(int)

    # Clave de idempotencia
    df_nuevo['Key_Idemp'] = (
        df_nuevo['Semana_Siembra'] + "_" +
        df_nuevo['Bloque'] + df_nuevo['Lado'] + df_nuevo['Cama'] + "_" +
        df_nuevo['Fecha_Siembra']
    )

    # Si hay duplicados dentro del mismo lote que se envía hoy, conservar la última versión
    df_nuevo = df_nuevo.drop_duplicates(subset=['Key_Idemp'], keep='last')

    # Cargar archivo existente
    df_existente = pd.DataFrame()
    if os.path.exists(ARCHIVO_EJECUCION_REAL_SIEMBRA_DETALLE):
        try:
            df_existente = pd.read_csv(ARCHIVO_EJECUCION_REAL_SIEMBRA_DETALLE, dtype=str)
            if not df_existente.empty and 'Semana_Siembra' in df_existente.columns:
                df_existente['Semana_Siembra'] = df_existente['Semana_Siembra'].astype(str).str.replace(r'\.0$', '', regex=True).str.strip()
                df_existente['Bloque'] = df_existente['Bloque'].astype(str).str.zfill(2)
                df_existente['Lado'] = df_existente['Lado'].astype(str).str.upper()
                df_existente['Cama'] = df_existente['Cama'].apply(lambda x: f"{int(x):03d}" if str(x).strip().isdigit() else str(x).strip().zfill(3))
                df_existente['Fecha_Siembra'] = df_existente['Fecha_Siembra'].astype(str).str[:10]
                df_existente['Key_Idemp'] = (
                    df_existente['Semana_Siembra'] + "_" +
                    df_existente['Bloque'] + df_existente['Lado'] + df_existente['Cama'] + "_" +
                    df_existente['Fecha_Siembra']
                )
        except Exception as e:
            print(f"Error leyendo detalle existente: {e}")
            df_existente = pd.DataFrame()

    # Fusión Idempotente (Upsert): Retirar del existente las camas que coincidan con la nueva entrega y agregar las nuevas
    if not df_existente.empty and 'Key_Idemp' in df_existente.columns:
        keys_a_actualizar = set(df_nuevo['Key_Idemp'])
        df_conservar = df_existente[~df_existente['Key_Idemp'].isin(keys_a_actualizar)].copy()
        df_final = pd.concat([df_conservar, df_nuevo], ignore_index=True)
    else:
        df_final = df_nuevo.copy()

    # Guardar archivo maestro detallado y sincronizar en SQLite
    df_final_guardar = df_final[cols_detalle].copy()
    df_final_guardar.to_csv(ARCHIVO_EJECUCION_REAL_SIEMBRA_DETALLE, index=False, encoding='utf-8')
    try:
        from app.services.database_sync_service import sincronizar_ejecucion_siembra
        sincronizar_ejecucion_siembra(forzar=True)
    except Exception:
        pass

    # Total acumulado para la semana en curso
    total_semana = len(df_final_guardar[df_final_guardar['Semana_Siembra'] == s_clean])
    total_plantas_semana = int(pd.to_numeric(df_final_guardar[df_final_guardar['Semana_Siembra'] == s_clean]['Plantas'], errors='coerce').fillna(0).sum())

    return {
        "status": "success",
        "message": f"Se registraron exitosamente {len(df_nuevo)} camas para la labor. Total acumulado en la semana: {total_semana} camas ({total_plantas_semana:,d} plantas).",
        "camas_guardadas_lote": len(df_nuevo),
        "total_acumulado_semana": total_semana,
        "total_plantas_semana": total_plantas_semana
    }

def calcular_fiesta_anio(fecha_siembra_str: str) -> str:
    """
    Calcula la temporada de exportación y año objetivo (Fiesta|Año) para WebFlowers a +13 semanas.
    """
    try:
        dt = pd.to_datetime(fecha_siembra_str)
        fecha_cosecha = dt + timedelta(days=13*7)
        mes_num = fecha_cosecha.month
        anio = fecha_cosecha.year
        meses_map = {
            1: "VAL-San Valentin",
            2: "VAL-San Valentin",
            3: "Post-Valentino",
            4: "EAS-Easter",
            5: "MOT-Mothers",
            6: "POS-Mothers",
            7: "Julio",
            8: "Agosto",
            9: "Septiembre",
            10: "Octubre",
            11: "Noviembre",
            12: "Diciembre"
        }
        return f"{meses_map.get(mes_num, 'Mes')}|{anio}"
    except Exception:
        return "VAL-San Valentin|2027"

def formatear_posicion(bloque, lado, cama) -> str:
    """
    Genera la posición estándar Bloque:Nave:Lado:Cama requerida por WebFlowers (ej: 04:24:B:095).
    Nave = Roundup(Cama / 4). Soporta camas con sufijo de lado ('021-A', '03-021-A', '101a', '101').
    """
    import re
    b_digits = ''.join(ch for ch in str(bloque) if ch.isdigit())
    b_str = f"{int(b_digits):02d}" if b_digits else str(bloque).zfill(2)

    l_str = str(lado).strip().upper()
    c_str_raw = str(cama).strip()

    m_full = re.match(r'^(\d+)[-_](\d+)[-_]?([a-zA-Z])$', c_str_raw)
    m_dash = re.match(r'^(\d+)[-_]([a-zA-Z])$', c_str_raw)
    m_nodash = re.match(r'^(\d+)([a-zA-Z])$', c_str_raw)

    if m_full:
        b_str = f"{int(m_full.group(1)):02d}"
        c_int = int(m_full.group(2))
        l_str = m_full.group(3).upper()
    elif m_dash:
        c_int = int(m_dash.group(1))
        l_str = m_dash.group(2).upper()
    elif m_nodash:
        c_int = int(m_nodash.group(1))
        l_str = m_nodash.group(2).upper()
    else:
        c_digits = ''.join(ch for ch in c_str_raw.split('-')[0] if ch.isdigit())
        c_int = int(c_digits) if c_digits else 1

    c_str = f"{c_int:03d}"
    nave = (c_int + 3) // 4
    n_str = f"{nave:02d}"
    return f"{b_str}:{n_str}:{l_str}:{c_str}"

def generar_archivo_rpa_siembras(df_siembras_detalle: pd.DataFrame, ruta_destino_carpeta: str = None) -> dict:
    """
    Genera el archivo oficial de ingesta para el robot RPA de WebFlowers ('Siembras_CH_DD-MM-YYYY_HH-MM-SS.xlsx')
    basado en la plantilla maestra 'Estructura.xlsx' y con las 14 columnas requeridas.
    Deposita el archivo en la carpeta sincronizada de SharePoint y entrega los bytes para descarga en el navegador.
    """
    if df_siembras_detalle is None or df_siembras_detalle.empty:
        return {"status": "error", "message": "No hay registros de siembra para transferir al robot RPA."}

    ruta_plantilla = ARCHIVO_ESTRUCTURA_SHAREPOINT if os.path.exists(ARCHIVO_ESTRUCTURA_SHAREPOINT) else ARCHIVO_ESTRUCTURA_LOCAL
    if not os.path.exists(ruta_plantilla):
        return {"status": "error", "message": f"No se encontró la plantilla Estructura.xlsx en {ruta_plantilla}."}

    filas_rpa = []
    for _, r in df_siembras_detalle.iterrows():
        b = str(r.get('Bloque', '01')).strip()
        l = str(r.get('Lado', 'A')).strip()
        c = str(r.get('Cama', '001')).strip()
        pos = formatear_posicion(b, l, c)
        flor = str(r.get('Flor', '')).strip()
        var = str(r.get('Variedad', '')).strip()
        plantas = int(float(r.get('Plantas', 0)))
        fecha_s = str(r.get('Fecha_Siembra', date.today().isoformat())).strip()
        if len(fecha_s) > 10:
            fecha_s = fecha_s[:10]
        cama_comp = str(r.get('Cama_Completa', 'Si')).strip().lower()
        parcial = "0" if cama_comp in ['si', 's', 'true', '1', 'cama completa'] else "1"
        tipo_siembra = "Produccion"
        fiesta_anio = calcular_fiesta_anio(fecha_s)

        filas_rpa.append([
            pos, flor, var, plantas, fecha_s, parcial, tipo_siembra, fiesta_anio,
            None, None, "Vegetativo", "No", "Suelo", None
        ])

    wb = openpyxl.load_workbook(ruta_plantilla)
    if "Siembra" not in wb.sheetnames:
        return {"status": "error", "message": "La plantilla no contiene la hoja 'Siembra'."}

    ws_siem = wb["Siembra"]

    # Limpiar datos previos conservando fila 1 (encabezados)
    if ws_siem.max_row > 1:
        ws_siem.delete_rows(2, ws_siem.max_row)

    # Insertar filas transformadas
    for row_data in filas_rpa:
        ws_siem.append(row_data)

    fecha_hora_actual = datetime.now().strftime("%d-%m-%Y_%H-%M-%S")
    nombre_archivo = f"Siembras_CH_{fecha_hora_actual}.xlsx"

    carpeta_guardado = ruta_destino_carpeta or RUTA_SHAREPOINT_SIEMBRAS
    ruta_guardada = None
    if os.path.exists(carpeta_guardado) and os.path.isdir(carpeta_guardado):
        try:
            ruta_guardada = os.path.join(carpeta_guardado, nombre_archivo)
            wb.save(ruta_guardada)
        except Exception as e:
            print("No se pudo guardar directamente en SharePoint:", e)
            ruta_guardada = None

    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    wb.close()

    return {
        "status": "success",
        "nombre_archivo": nombre_archivo,
        "ruta_guardada": ruta_guardada,
        "bytes": buffer.getvalue(),
        "num_registros": len(filas_rpa)
    }

def obtener_historico_siembras(filtro_semanas: list = None, filtro_variedad: str = None) -> dict:
    """
    Obtiene el consolidado histórico y trazabilidad de siembras en campo.
    Soporta filtros multisemana y por variedad.
    """
    df_hist = cargar_ejecucion_real_siembra()
    if df_hist.empty:
        return {
            "df_historico": pd.DataFrame(),
            "kpis": {
                "total_semanas": 0,
                "total_camas_programadas": 0.0,
                "total_camas_reales": 0.0,
                "total_plantas_reales": 0,
                "cumplimiento_promedio": 0.0,
                "merma_promedio": 0.0
            }
        }

    df_f = df_hist.copy()
    if filtro_semanas:
        sems_str = [str(s).strip() for s in filtro_semanas]
        df_f = df_f[df_f['Semana_Siembra'].isin(sems_str)]

    if filtro_variedad and filtro_variedad.strip():
        v_low = filtro_variedad.strip().lower()
        df_f = df_f[df_f['Variedad'].astype(str).str.lower().str.contains(v_low)]

    if df_f.empty:
        return {
            "df_historico": pd.DataFrame(),
            "kpis": {
                "total_semanas": 0,
                "total_camas_programadas": 0.0,
                "total_camas_reales": 0.0,
                "total_plantas_reales": 0,
                "cumplimiento_promedio": 0.0,
                "merma_promedio": 0.0
            }
        }

    for col_num in ['Camas_Campo', 'Camas_Reales', 'Plantas_Sembradas', 'Plantas_Reales', 'Merma_Trasplante_%', 'Cumplimiento_%']:
        if col_num in df_f.columns:
            df_f[col_num] = pd.to_numeric(df_f[col_num], errors='coerce').fillna(0.0)

    tot_sems = df_f['Semana_Siembra'].nunique()
    tot_camas_prog = float(df_f['Camas_Campo'].sum())
    tot_camas_real = float(df_f['Camas_Reales'].sum())
    tot_plantas_real = int(df_f['Plantas_Reales'].sum())
    cumpl_glob = (tot_camas_real / tot_camas_prog * 100.0) if tot_camas_prog > 0 else 100.0
    merma_prom = float(df_f['Merma_Trasplante_%'].mean()) if 'Merma_Trasplante_%' in df_f.columns else 0.0

    return {
        "df_historico": df_f,
        "kpis": {
            "total_semanas": tot_sems,
            "total_camas_programadas": round(tot_camas_prog, 1),
            "total_camas_reales": round(tot_camas_real, 1),
            "total_plantas_reales": tot_plantas_real,
            "cumplimiento_promedio": round(cumpl_glob, 1),
            "merma_promedio": round(merma_prom, 1)
        }
    }


def obtener_catalogo_semanas_siembra(db: Session = None) -> list[dict]:
    """
    Retorna el catálogo completo de semanas de siembra del horizonte productivo,
    identificando de manera estricta cuáles cuentan con EJECUCIÓN REAL de clavado
    en propagación (3 semanas antes) y cuáles se encuentran PENDIENTES / BLOQUEADAS.
    Evita cualquier simulación teórica al 100%.
    """
    semanas_set = set()

    # 1. Semanas del plan maestro detallado
    if os.path.exists("Plan_Aprobado_Detallado.csv"):
        try:
            df_det = pd.read_csv("Plan_Aprobado_Detallado.csv")
            if 'Semana_Siembra' in df_det.columns:
                for s in df_det['Semana_Siembra'].dropna().unique():
                    s_str = str(int(float(s)))
                    if len(s_str) == 6 and s_str.startswith('202'):
                        semanas_set.add(s_str)
        except Exception:
            pass

    # 2. Semanas registradas en el archivo de ejecución real de propagación
    df_ejec = pd.DataFrame()
    if os.path.exists(ARCHIVO_EJECUCION_REAL):
        try:
            df_ejec = pd.read_csv(ARCHIVO_EJECUCION_REAL)
            if not df_ejec.empty and 'Semana_Enraizamiento' in df_ejec.columns:
                df_ejec['Semana_Enraizamiento'] = df_ejec['Semana_Enraizamiento'].astype(str)
                df_ejec['Bandejas_Reales'] = pd.to_numeric(df_ejec.get('Bandejas_Reales', 0), errors='coerce').fillna(0).astype(int)
                df_ejec['Esquejes_Reales'] = pd.to_numeric(df_ejec.get('Esquejes_Reales', 0), errors='coerce').fillna(0).astype(int)
                df_ejec['Camas_Reales'] = pd.to_numeric(df_ejec.get('Camas_Reales', 0.0), errors='coerce').fillna(0.0).astype(float)
                for s_enr in df_ejec['Semana_Enraizamiento'].unique():
                    s_siem = sumar_semanas_iso(str(s_enr), SEMANAS_ENRAIZAMIENTO)
                    semanas_set.add(s_siem)
        except Exception:
            pass

    if not semanas_set:
        semanas_set.add("202646")

    catalogo = []
    for sem_s in sorted(list(semanas_set)):
        sem_e = restar_semanas_iso(sem_s, SEMANAS_ENRAIZAMIENTO)
        sem_c = sumar_semanas_iso(sem_s, 11)
        temp = clasificar_temporada_semana(int(sem_c) if str(sem_c).isdigit() else 202704)

        tiene_ejec = False
        tot_band = 0
        tot_esq = 0
        tot_camas = 0.0
        num_vars = 0

        if not df_ejec.empty:
            if 'Semana_Siembra_Proyectada' in df_ejec.columns:
                grp = df_ejec[df_ejec['Semana_Siembra_Proyectada'].astype(str) == str(sem_s)]
                if grp.empty:
                    grp = df_ejec[df_ejec['Semana_Enraizamiento'] == str(sem_e)]
            else:
                grp = df_ejec[df_ejec['Semana_Enraizamiento'] == str(sem_e)]

            if not grp.empty:
                tot_band = int(grp['Bandejas_Reales'].sum())
                tot_esq = int(grp['Esquejes_Reales'].sum())
                tot_camas = round(float(grp['Camas_Reales'].sum()), 1)
                num_vars = int((grp['Bandejas_Reales'] > 0).sum())
                if tot_band > 0:
                    tiene_ejec = True

        if tiene_ejec:
            label = f"Semana S{sem_s[2:]} ({sem_s}) — 🟢 Con Ejecución Real ({tot_camas:.1f} cam., {tot_band:,d} band., {num_vars} vars)"
            estado = "🟢 Con Ejecución Real"
        else:
            label = f"Semana S{sem_s[2:]} ({sem_s}) — 🔴 Sin Ejecución Real en Propagación (Bloqueada)"
            estado = "🔴 Sin Ejecución Real (Bloqueada)"

        catalogo.append({
            "Semana_Siembra": sem_s,
            "Semana_Siembra_Label": f"S{sem_s[2:]}",
            "Semana_Enraizamiento": sem_e,
            "Semana_Enraizamiento_Label": f"S{sem_e[2:]}",
            "Semana_Cosecha": sem_c,
            "Semana_Cosecha_Label": f"S{sem_c[2:]}",
            "Temporada": temp,
            "Tiene_Ejecucion_Real": tiene_ejec,
            "Total_Bandejas_112": tot_band,
            "Total_Esquejes": tot_esq,
            "Total_Camas": tot_camas,
            "Num_Variedades": num_vars,
            "Estado": estado,
            "Label": label
        })

    return catalogo

def obtener_semanas_siembra_disponibles(db: Session = None) -> list[dict]:
    """
    Retorna ÚNICAMENTE las semanas de siembra que cuentan con EJECUCIÓN REAL
    de clavado ingresada y registrada en el módulo de enraizamiento (3 semanas antes).
    No simula semanas teóricas al 100%.
    """
    catalogo = obtener_catalogo_semanas_siembra(db)
    return [s for s in catalogo if s.get('Tiene_Ejecucion_Real', False)]



def generar_plano_siembra_semanal(
    db: Session,
    semana_siembra: str,
    base_capacidad: str = "bloque",
    rendimiento_hora: float = RENDIMIENTO_SIEMBRA_ESTANDAR,
    num_operarios: int = 6
) -> dict:
    """
    Genera el Plano Operativo de Siembra Semanal EXCLUSIVAMENTE a partir de los
    lotes que cuentan con EJECUCIÓN REAL de clavado en propagación (3 semanas antes).
    Si la semana de enraizamiento no tiene ejecución real ingresada (Bandejas_Reales == 0),
    bloquea la generación y retorna un error explícito.
    """
    sem_siembra = str(semana_siembra).strip()
    sem_enraizamiento = restar_semanas_iso(sem_siembra, SEMANAS_ENRAIZAMIENTO)

    # 1. Verificar existencia de Ejecución Real en el archivo maestro
    if not os.path.exists(ARCHIVO_EJECUCION_REAL):
        return {
            "error": "sin_ejecucion_real",
            "mensaje": (
                f"⛔ La semana de siembra {sem_siembra} no puede cargarse porque no existe el archivo de ejecución real de propagación. "
                "El plano de siembra en campo no puede simular un cumplimiento del 100% teórico."
            ),
            "semana_siembra": sem_siembra,
            "semana_enraizamiento": sem_enraizamiento
        }

    df_ejec_all = pd.read_csv(ARCHIVO_EJECUCION_REAL)
    if df_ejec_all.empty or 'Semana_Enraizamiento' not in df_ejec_all.columns:
        return {
            "error": "sin_ejecucion_real",
            "mensaje": (
                f"⛔ La semana de siembra {sem_siembra} no cuenta con registros de ejecución real en propagación."
            ),
            "semana_siembra": sem_siembra,
            "semana_enraizamiento": sem_enraizamiento
        }

    df_ejec_all['Semana_Enraizamiento'] = df_ejec_all['Semana_Enraizamiento'].astype(str)
    if 'Semana_Siembra_Proyectada' in df_ejec_all.columns:
        df_sem_ejec = df_ejec_all[df_ejec_all['Semana_Siembra_Proyectada'].astype(str) == str(sem_siembra)].copy()
        if df_sem_ejec.empty:
            df_sem_ejec = df_ejec_all[df_ejec_all['Semana_Enraizamiento'] == str(sem_enraizamiento)].copy()
    else:
        df_sem_ejec = df_ejec_all[df_ejec_all['Semana_Enraizamiento'] == str(sem_enraizamiento)].copy()

    if df_sem_ejec.empty:
        return {
            "error": "sin_ejecucion_real",
            "mensaje": (
                f"⛔ **Semana {sem_siembra} sin Ejecución Real:**\n\n"
                f"La semana de enraizamiento origen (**S{sem_enraizamiento[2:]}**) aún no tiene registrada la Ejecución Real de clavado en propagación.\n\n"
                "El sistema **no simula cumplimiento teórico al 100%** para evitar programar en campo plántulas no producidas. "
                f"Por favor ingrese y guarde la ejecución real en **Plan de Enraizamiento (Pestaña 3: Ejecución Real)** para habilitar esta siembra."
            ),
            "semana_siembra": sem_siembra,
            "semana_enraizamiento": sem_enraizamiento
        }

    df_sem_ejec['Bandejas_Reales'] = pd.to_numeric(df_sem_ejec.get('Bandejas_Reales', 0), errors='coerce').fillna(0).astype(int)
    tot_band_ejec = int(df_sem_ejec['Bandejas_Reales'].sum())

    if tot_band_ejec <= 0:
        return {
            "error": "sin_ejecucion_real",
            "mensaje": (
                f"⛔ **Semana {sem_siembra} sin Clavado Real:**\n\n"
                f"La planilla de la semana de enraizamiento **S{sem_enraizamiento[2:]}** figura con **0 bandejas reales clavadas** (estado Pendiente).\n\n"
                "Para emitir el Plano Operativo de Siembra en campo, el líder de propagación debe ingresar las bandejas efectivamente clavadas en **Plan de Enraizamiento (Pestaña 3)**."
            ),
            "semana_siembra": sem_siembra,
            "semana_enraizamiento": sem_enraizamiento
        }

    # 2. Catálogo maestro de BD para enriquecer fenología
    try:
        variedades_db = {v.nombre.strip().lower(): v for v in db.query(Variedad).all()}
    except Exception:
        variedades_db = {}

    dict_dimensiones = obtener_dimensiones_camas_bloques(db)

    # 3. Construir lotes de siembra EXCLUSIVAMENTE a partir de los registros ejecutados reales (> 0)
    lotes_raw = []
    df_ejec_positivas = df_sem_ejec[df_sem_ejec['Bandejas_Reales'] > 0].copy()

    for _, r in df_ejec_positivas.iterrows():
        v_nom = str(r['Variedad']).strip()
        v_low = v_nom.lower()
        v_obj = variedades_db.get(v_low)

        flor = str(r.get('Flor') or (v_obj.flor if v_obj else 'Estándar'))
        color = str(r.get('Color') or (v_obj.color if v_obj else 'Mix'))

        ban_real = int(r['Bandejas_Reales'])
        esq_real = int(r.get('Esquejes_Reales', ban_real * CAVIDADES_POR_BANDEJA))
        if esq_real <= 0:
            esq_real = ban_real * CAVIDADES_POR_BANDEJA

        # Camas reales equivalentes calculadas sobre los esquejes efectivamente disponibles
        camas_real = round(esq_real / 5200.0, 1)

        dp = int(v_obj.dia_pico if (v_obj and v_obj.dia_pico) else 77)
        di = int(v_obj.dia_inicio if (v_obj and v_obj.dia_inicio) else 70)
        aprov = float(v_obj.aprov_pp if (v_obj and v_obj.aprov_pp) else 0.806)

        # Bloque de campo destino
        bloque_dest_orig = str(r.get('Bloque_Destino', '')).strip()
        if not bloque_dest_orig or bloque_dest_orig.lower() in ['nan', 'none', '']:
            bloque_dest_res = resolver_bloque_tentativo(sem_siembra, dict_dimensiones=dict_dimensiones)
            b_code = str(bloque_dest_res[0] if isinstance(bloque_dest_res, tuple) else bloque_dest_res)
            bloque_dest_orig = f"Bloque {b_code}" if not b_code.startswith("Bloque") else b_code

        # Día de la semana asignado
        dia_clav = str(r.get('Dia_Clavado', 'Lunes')).strip()
        if dia_clav not in ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado"]:
            dia_clav = "Lunes"

        sem_c_var = sumar_semanas_iso(sem_siembra, int(round(dp / 7.0)))
        temp_var = clasificar_temporada_semana(int(sem_c_var) if sem_c_var.isdigit() else 202704)

        lotes_raw.append({
            "Flor": flor,
            "Color": color,
            "Variedad": v_nom,
            "Camas_Campo": camas_real,
            "Esquejes": esq_real,
            "Plantas_Sembradas": esq_real,
            "Bandejas_112": ban_real,
            "Bloque_Destino": bloque_dest_orig,
            "Dia_Tentativo": dia_clav,
            "Dia_Programado": dia_clav,
            "Es_Nivelado": False,
            "Dia_Pico": dp,
            "Dia_Inicio": di,
            "Aprov_PP": aprov,
            "Tallos_Esperados": int(round(esq_real * aprov)),
            "Semana_Siembra": sem_siembra,
            "Semana_Enraizamiento": sem_enraizamiento,
            "Semana_Cosecha": sem_c_var,
            "Temporada": temp_var,
            "Es_Extemporaneo": bool(str(r.get('Observaciones', '')).lower().find('extemp') >= 0),
            "Observaciones": "",
            "Ejecutado_Real": ""
        })

    if not lotes_raw:
        return {
            "error": "sin_lotes_ejecutados",
            "mensaje": f"No se encontraron lotes con bandejas reales clavadas para la semana de siembra {sem_siembra}."
        }

    # 4. Nivelación y ordenamiento
    dias_orden = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado"]
    dia_order_map = {d: i for i, d in enumerate(dias_orden)}
    lotes_nivelados = sorted(
        lotes_raw,
        key=lambda x: (dia_order_map.get(x.get('Dia_Programado', 'Lunes'), 9), x['Flor'], x['Variedad'])
    )

    df_plano_detallado = pd.DataFrame(lotes_nivelados)
    tot_camas_sem = float(df_plano_detallado['Camas_Campo'].sum())
    tot_plantas_sem = int(df_plano_detallado['Plantas_Sembradas'].sum())
    tot_bandejas_sem = int(df_plano_detallado['Bandejas_112'].sum())

    # 5. Cálculo de Mano de Obra y Resumen Diario de Siembra
    plantas_por_dia = {d: int(df_plano_detallado[df_plano_detallado['Dia_Programado'] == d]['Plantas_Sembradas'].sum()) for d in dias_orden}
    res_mo = calcular_mano_obra_siembra(
        plantas_por_dia,
        rendimiento_hora=rendimiento_hora,
        total_operarios_fijos=num_operarios
    )

    res_diario = []
    for d in dias_orden:
        df_d = df_plano_detallado[df_plano_detallado['Dia_Programado'] == d]
        c_d = round(float(df_d['Camas_Campo'].sum()), 1) if not df_d.empty else 0.0
        p_d = int(df_d['Plantas_Sembradas'].sum()) if not df_d.empty else 0
        b_d = int(df_d['Bandejas_112'].sum()) if not df_d.empty else 0
        pct_c = (c_d / tot_camas_sem * 100.0) if tot_camas_sem > 0 else 0.0

        res_diario.append({
            "Día": d,
            "Jornada (Horas)": HORAS_JORNADA.get(d, 7.5),
            "Camas": c_d,
            "Plantas / Esquejes": p_d,
            "Bandejas (112)": b_d,
            "% de la Semana": round(pct_c, 1),
            "Horas Requeridas": res_mo['horas_requeridas_por_dia'][d],
            "Operarios Requeridos": res_mo['operarios_requeridos_por_dia'][d],
            "Operarios Asignados": num_operarios,
            "Balance Operarios": res_mo['balance_operarios_por_dia'][d],
            "Estado Cuadrilla": res_mo['estados_por_dia'][d],
            "Variedades a Sembrar": len(df_d)
        })
    df_resumen_diario = pd.DataFrame(res_diario)

    # 6. Asignación Dinámica de Bloques Receptores basada en Ocupación y Camas Libres
    camas_libres_finca = 0.0
    bloques_disp = []
    try:
        from app.services.ocupacion_service import calcular_ocupacion_semanal_52w
        df_sem_occ, df_blq_occ = calcular_ocupacion_semanal_52w(db)
        if not df_sem_occ.empty:
            s_match = df_sem_occ[df_sem_occ['Semana'].astype(str) == sem_siembra]
            if not s_match.empty and 'Camas_Libres' in s_match.columns:
                camas_libres_finca = float(s_match.iloc[0]['Camas_Libres'])
        if not df_blq_occ.empty:
            sub_blq = df_blq_occ[(df_blq_occ['Semana'].astype(str) == sem_siembra) & (df_blq_occ['Bloque'] != 'INV')].copy()
            sub_blq = sub_blq.sort_values(by='Camas_Libres', ascending=False)
            for _, r in sub_blq.iterrows():
                lib = float(r['Camas_Libres'])
                if lib > 0.1:
                    bloques_disp.append({
                        "bloque": f"Bloque {r['Bloque']}",
                        "libres": lib
                    })
    except Exception as e_occ:
        print(f"Aviso calculando ocupacion para siembra: {e_occ}")

    # Reasignar cada lote al bloque que realmente cuenta con camas libres
    if bloques_disp:
        for idx_l in df_plano_detallado.index:
            c_req = float(df_plano_detallado.at[idx_l, 'Camas_Campo'])
            b_elegido = None
            for b in bloques_disp:
                if b['libres'] >= c_req:
                    b_elegido = b
                    break
            if not b_elegido and bloques_disp:
                bloques_disp.sort(key=lambda x: x['libres'], reverse=True)
                b_elegido = bloques_disp[0]
            if b_elegido:
                df_plano_detallado.at[idx_l, 'Bloque_Destino'] = b_elegido['bloque']
                b_elegido['libres'] -= c_req

    # 7. Resumen por Bloque de Campo
    grp_b = df_plano_detallado.groupby('Bloque_Destino').agg(
        Camas=('Camas_Campo', 'sum'),
        Plantas=('Plantas_Sembradas', 'sum'),
        Bandejas=('Bandejas_112', 'sum'),
        Variedades=('Variedad', 'count')
    ).reset_index()
    grp_b['Camas'] = grp_b['Camas'].round(1)
    df_resumen_bloques = grp_b.sort_values(by='Camas', ascending=False)

    sem_cosecha_default = sumar_semanas_iso(sem_siembra, 11)
    temporada_default = clasificar_temporada_semana(int(sem_cosecha_default) if sem_cosecha_default.isdigit() else 202704)

    return {
        "semana_siembra": sem_siembra,
        "semana_siembra_label": f"S{sem_siembra[2:]}",
        "semana_enraizamiento": sem_enraizamiento,
        "semana_enraizamiento_label": f"S{sem_enraizamiento[2:]}",
        "semana_cosecha": sem_cosecha_default,
        "semana_cosecha_label": f"S{sem_cosecha_default[2:]}",
        "temporada": temporada_default,
        "df_plano_detallado": df_plano_detallado,
        "df_resumen_diario": df_resumen_diario,
        "df_resumen_bloques": df_resumen_bloques,
        "kpis": {
            "total_camas": round(tot_camas_sem, 1),
            "camas_libres_finca": round(camas_libres_finca, 1),
            "total_plantas": tot_plantas_sem,
            "total_bandejas": tot_bandejas_sem,
            "num_lotes": len(df_plano_detallado),
            "tallos_esperados": int(df_plano_detallado['Tallos_Esperados'].sum()),
            "bloques_asignados": ", ".join(sorted(df_plano_detallado['Bloque_Destino'].unique().tolist())),
            "horas_requeridas": res_mo['total_horas_requeridas'],
            "horas_disponibles": res_mo['total_horas_disponibles'],
            "balance_horas": res_mo['balance_horas_semanal'],
            "rendimiento_hora": rendimiento_hora,
            "num_operarios": num_operarios
        },
        "mano_obra": res_mo,
        "tiene_ejecucion_real": True
    }


def generar_pdf_plano_siembra(res_siembra: dict) -> bytes:
    """
    Genera el documento PDF oficial en orientación Horizontal (Landscape)
    con el Plano Operativo de Siembra Semanal para entrega al equipo de campo.
    Garantizado en UNA SOLA HOJA:
    - Encabezado con metadatos reales de Siembra y Enraizamiento certificado.
    - Resumen consolidado de Siembra por Día y Bloque.
    - Tabla detallada de siembra con casillas limpias (sin corchetes ni texto precargado).
    - Casilla de Ejecutado Real limpia para anotación manual de camas reales sembradas.
    - Columna de Observaciones limpia para novedades físicas de campo.
    - Firmas de Aprobación reglamentarias.
    """
    from reportlab.lib.pagesizes import letter, landscape
    from reportlab.platypus import (
        SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    )
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib import colors
    import io

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=landscape(letter),
        leftMargin=20,
        rightMargin=20,
        topMargin=15,
        bottomMargin=15
    )

    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        'DocTitle',
        parent=styles['Heading1'],
        fontName='Helvetica-Bold',
        fontSize=10.5,
        leading=12.5,
        textColor=colors.HexColor('#1b5e20')
    )

    subtitle_style = ParagraphStyle(
        'DocSubTitle',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=7.5,
        leading=9.5,
        textColor=colors.HexColor('#37474f'),
        alignment=2
    )

    meta_style = ParagraphStyle(
        'DocMeta',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=7.2,
        leading=8.8,
        textColor=colors.HexColor('#263238')
    )

    meta_style_right = ParagraphStyle(
        'DocMetaRight',
        parent=meta_style,
        alignment=2
    )

    th_style = ParagraphStyle(
        'THeader',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=6.8,
        leading=8.2,
        textColor=colors.white,
        alignment=1
    )

    n_rows = len(res_siembra.get('df_plano_detallado', []))
    fs = 6.0 if n_rows > 26 else 6.8
    ld = 7.2 if n_rows > 26 else 8.2
    pad = 0.8 if n_rows > 26 else 1.3

    tc_style = ParagraphStyle(
        'TCell',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=fs,
        leading=ld,
        textColor=colors.HexColor('#222222')
    )

    tc_bold = ParagraphStyle(
        'TCellBold',
        parent=tc_style,
        fontName='Helvetica-Bold',
        textColor=colors.HexColor('#111111')
    )

    tc_center = ParagraphStyle(
        'TCellCenter',
        parent=tc_style,
        alignment=1
    )

    tc_center_bold = ParagraphStyle(
        'TCellCenterBold',
        parent=tc_bold,
        alignment=1
    )

    elements = []

    sem_s = res_siembra.get("semana_siembra_label", "S2646")
    sem_e = res_siembra.get("semana_enraizamiento_label", "S2643")
    sem_c = res_siembra.get("semana_cosecha_label", "S2704")
    temp = res_siembra.get("temporada", "San Valentín")
    kpis = res_siembra.get("kpis", {})
    tot_camas = kpis.get("total_camas", 0.0)
    tot_plantas = kpis.get("total_plantas", 0)
    tot_band = kpis.get("total_bandejas", 0)
    today_str = date.today().strftime('%d/%m/%Y')

    # 1. Encabezado Institucional
    header_data = [
        [
            Paragraph("<b>JARDINES DE CHÍA S.A.S. — PLANO OPERATIVO DE SIEMBRA SEMANAL (CAMPO)</b>", title_style),
            Paragraph(f"<b>EMISIÓN REAL CERTIFICADA</b> | Fecha: {today_str}", subtitle_style)
        ],
        [
            Paragraph(
                f"<b>Semana Siembra (Campo):</b> {sem_s} &nbsp;|&nbsp; "
                f"<b>Enraizamiento Real Certificado (-3 sem):</b> {sem_e} &nbsp;|&nbsp; "
                f"<b>Cosecha (+8 sem):</b> {sem_c} &nbsp;|&nbsp; "
                f"<b>Temporada:</b> {temp}",
                meta_style
            ),
            Paragraph(
                f"<b>Total Camas Campo:</b> {tot_camas:.1f} &nbsp;|&nbsp; "
                f"<b>Plantas Reales a Sembrar:</b> {tot_plantas:,d} &nbsp;|&nbsp; "
                f"<b>Bandejas Reales (112):</b> {tot_band:,d}",
                meta_style_right
            )
        ]
    ]
    t_header = Table(header_data, colWidths=[520, 232])
    t_header.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 1),
        ('TOPPADDING', (0, 0), (-1, -1), 1),
    ]))
    elements.append(t_header)
    elements.append(Spacer(1, 3))

    # 2. Resumen Consolidado de Siembra por Día (Lunes a Sábado)
    df_res_dia = res_siembra.get('df_resumen_diario', pd.DataFrame())
    if not df_res_dia.empty:
        dia_headers = ["Labor / Día"] + df_res_dia['Día'].tolist() + ["TOTAL SEMANA"]
        row_camas = ["Camas Campo"] + [f"{c:.1f}" for c in df_res_dia['Camas']] + [f"{tot_camas:.1f}"]
        row_plantas = ["Plantas / Esq."] + [f"{p:,d}" for p in df_res_dia['Plantas / Esquejes']] + [f"{tot_plantas:,d}"]
        row_bandejas = ["Bandejas (112)"] + [f"{b:,d}" for b in df_res_dia['Bandejas (112)']] + [f"{tot_band:,d}"]

        row_horas = ["Horas Req. (1,700/h)"] + [f"{h:.1f}h" for h in df_res_dia.get('Horas Requeridas', [0]*len(df_res_dia))] + [f"{res_siembra.get('kpis', {}).get('horas_requeridas', 0.0):.1f}h"]
        row_operarios = ["Operarios Req."] + [f"{op:.1f}" for op in df_res_dia.get('Operarios Requeridos', [0]*len(df_res_dia))] + [f"Cuadrilla: {res_siembra.get('kpis', {}).get('num_operarios', 6)}"]

        summary_table_data = [
            [Paragraph(f"<b>{h}</b>", th_style) for h in dia_headers],
            [Paragraph(f"<b>{c}</b>" if idx in [0, 7] else c, tc_center_bold if idx in [0, 7] else tc_center) for idx, c in enumerate(row_camas)],
            [Paragraph(f"<b>{c}</b>" if idx in [0, 7] else c, tc_center_bold if idx in [0, 7] else tc_center) for idx, c in enumerate(row_plantas)],
            [Paragraph(f"<b>{c}</b>" if idx in [0, 7] else c, tc_center_bold if idx in [0, 7] else tc_center) for idx, c in enumerate(row_bandejas)],
            [Paragraph(f"<b>{c}</b>" if idx in [0, 7] else c, tc_center_bold if idx in [0, 7] else tc_center) for idx, c in enumerate(row_horas)],
            [Paragraph(f"<b>{c}</b>" if idx in [0, 7] else c, tc_center_bold if idx in [0, 7] else tc_center) for idx, c in enumerate(row_operarios)],
        ]
        t_summary = Table(summary_table_data, colWidths=[92, 80, 80, 80, 80, 80, 80, 80])
        t_summary.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#2e7d32')),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#b0bec5')),
            ('TOPPADDING', (0, 0), (-1, -1), 1.2),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 1.2),
            ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#f1f8e9')),
            ('BACKGROUND', (-1, 1), (-1, -1), colors.HexColor('#e8f5e9')),
        ]))
        elements.append(t_summary)
        elements.append(Spacer(1, 3))

    # 3. Plano Detallado de Siembra
    df_det = res_siembra.get("df_plano_detallado", pd.DataFrame())
    if not df_det.empty:
        det_cols = [
            "Día Prog.", "Flor", "Color", "Variedad", 
            "Camas", "Plantas / Esq.", "Bandejas", "Bloque Campo", 
            "Sem. Cosecha", "Ejecutado Real", "Observaciones"
        ]
        table_data = [[Paragraph(f"<b>{c}</b>", th_style) for c in det_cols]]

        for _, r in df_det.iterrows():
            dia_txt = str(r['Dia_Programado'])
            if r.get('Es_Nivelado', False):
                dia_txt += " *"

            var_txt = str(r['Variedad'])
            es_ext = r.get('Es_Extemporaneo', False)
            if es_ext:
                var_txt += " <i>(Extemp.)</i>"

            cam_val = float(r['Camas_Campo'])
            pla_val = int(r['Plantas_Sembradas'])
            ban_val = int(r['Bandejas_112'])

            table_data.append([
                Paragraph(dia_txt, tc_style),
                Paragraph(str(r['Flor']), tc_style),
                Paragraph(str(r['Color']), tc_style),
                Paragraph(f"<b>{var_txt}</b>", tc_bold),
                Paragraph(f"{cam_val:.1f}", tc_center),
                Paragraph(f"{pla_val:,d}", tc_center),
                Paragraph(f"{ban_val:,d}", tc_center),
                Paragraph(str(r.get('Bloque_Destino', 'Bloque 01')), tc_center),
                Paragraph(f"S{str(r['Semana_Cosecha'])[2:]}", tc_center),
                Paragraph("", tc_center),  # Casilla limpia para anotación manual de camas reales
                Paragraph("", tc_style),   # Observaciones limpias para novedades físicas de campo
            ])

        # Fila de Totales
        table_data.append([
            Paragraph("<b>TOTAL GENERAL</b>", tc_bold),
            Paragraph("-", tc_center),
            Paragraph("-", tc_center),
            Paragraph(f"<b>{len(df_det)} Variedades</b>", tc_bold),
            Paragraph(f"<b>{tot_camas:.1f}</b>", tc_center_bold),
            Paragraph(f"<b>{tot_plantas:,d}</b>", tc_center_bold),
            Paragraph(f"<b>{tot_band:,d}</b>", tc_center_bold),
            Paragraph("-", tc_center),
            Paragraph("-", tc_center),
            Paragraph("", tc_center),
            Paragraph("", tc_center),
        ])

        # Anchos de columna (total: 752 pt)
        t_det = Table(table_data, colWidths=[48, 44, 44, 134, 44, 56, 48, 56, 48, 70, 160], repeatRows=1)
        t_det.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1b5e20')),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#cfd8dc')),
            ('TOPPADDING', (0, 0), (-1, -1), pad),
            ('BOTTOMPADDING', (0, 0), (-1, -1), pad),
            ('ROWBACKGROUNDS', (0, 1), (-1, -2), [colors.white, colors.HexColor('#f9fbe7')]),
            ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor('#e8f5e9')),
            ('LINEABOVE', (0, -1), (-1, -1), 1.0, colors.HexColor('#1b5e20')),
        ]))
        elements.append(t_det)
        elements.append(Spacer(1, 3))

    # Nota Operativa
    nota_style = ParagraphStyle(
        'NotaSiembra',
        parent=meta_style,
        fontName='Helvetica-Oblique',
        fontSize=6.5,
        leading=8.0,
        textColor=colors.HexColor('#1b5e20')
    )
    elements.append(Paragraph(
        "<b>* NOTA OPERATIVA:</b> Este plano de siembra se genera exclusivamente a partir de las plántulas efectivamente enraizadas "
        f"y certificadas en la semana {sem_e}. Las casillas 'Ejecutado Real' y 'Observaciones' deben ser diligenciadas a mano por el líder de siembra.",
        nota_style
    ))
    elements.append(Spacer(1, 2))

    # 4. Pie de Control y Firmas
    sig_data = [
        [
            Paragraph("<b>Elaboró (Planeación S&OP):</b> ______________________ Firma", meta_style),
            Paragraph("<b>Recibió (Líder Siembra Campo):</b> ______________________ Firma", meta_style),
            Paragraph("<b>Validó (Jefatura Producción):</b> ______________________ Firma", meta_style),
        ]
    ]
    t_sig = Table(sig_data, colWidths=[250, 250, 252])
    t_sig.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 1),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 1),
    ]))
    elements.append(t_sig)

    doc.build(elements)
    return buffer.getvalue()
