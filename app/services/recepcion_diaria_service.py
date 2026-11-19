# -*- coding: utf-8 -*-
"""
Servicio de Ingesta de Recepción Diaria a Poscosecha, Snapshot PER4 y Perfil Biológico M09
========================================================================================
Fase 3.0 — Etapa 1:
1. Ingesta idempotente de reportes .xls / .xlsx de recepción diaria a SQLite.
2. Aprendizaje empírico del perfil biológico de corte diario (Normal 6D vs Lunes Festivo 5D).
3. Fotografía / Snapshot congelado de proyecciones PER4 (W+4) para calibración de exactitud.
"""

import io
import re
import math
import logging
from datetime import datetime, date, timedelta
from typing import Dict, Any, List, Optional, Tuple, Union

import pandas as pd
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.database import SessionLocal, unit_of_work
from app.models.models import Variedad, RecepcionDiariaPoscosecha, SnapshotProyeccionPER4, PerfilBiologicoCorteDiario
from app.services.enraizamiento_service import sumar_semanas_iso

logger = logging.getLogger(__name__)

DIAS_SEMANA_NOMBRES = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]


def parsear_reporte_recepcion_xls(
    file_or_bytes: Union[bytes, io.BytesIO, str],
    filename: str = "recepcion_poscosecha.xls",
    db: Optional[Session] = None
) -> pd.DataFrame:
    """
    Parsea de forma robusta el archivo .xls / .xlsx de recepción diaria en poscosecha.
    Formato: OLE2 / tabla dinámica con Bloque, Variedad y columnas de fecha YYYY/MM/DD.
    """
    # 1. Obtener bytes limpios
    if hasattr(file_or_bytes, 'read'):
        raw_bytes = file_or_bytes.read()
        if hasattr(file_or_bytes, 'seek'):
            file_or_bytes.seek(0)
    elif isinstance(file_or_bytes, (bytes, bytearray)):
        raw_bytes = bytes(file_or_bytes)
    elif isinstance(file_or_bytes, str):
        with open(file_or_bytes, 'rb') as f:
            raw_bytes = f.read()
    else:
        raise ValueError("Tipo de archivo o buffer no soportado.")

    if not raw_bytes:
        return pd.DataFrame()

    # 2. Cargar con pandas usando xlrd para .xls y fallback a openpyxl
    df_raw = None
    errores_lectura = []
    
    # Intentar con xlrd primero (para .xls clásico de Webflowers/Excel 97-2003)
    try:
        df_raw = pd.read_excel(io.BytesIO(raw_bytes), header=None, engine='xlrd')
    except Exception as e1:
        errores_lectura.append(f"xlrd: {e1}")
        try:
            df_raw = pd.read_excel(io.BytesIO(raw_bytes), header=None)
        except Exception as e2:
            errores_lectura.append(f"default/openpyxl: {e2}")
            # Si contiene HTML con extensión .xls
            try:
                dfs_html = pd.read_html(io.BytesIO(raw_bytes))
                if dfs_html:
                    df_raw = dfs_html[0]
            except Exception as e3:
                errores_lectura.append(f"html: {e3}")

    if df_raw is None or df_raw.empty:
        logger.error(f"No fue posible leer el archivo {filename}: {' | '.join(errores_lectura)}")
        raise ValueError(f"No se pudo decodificar el archivo {filename}. Verifique el formato.")

    # 3. Localizar dinámicamente la fila de encabezado buscando 'Bloque' y 'Variedad'
    header_idx = None
    idx_bloque = None
    idx_variedad = None

    for r_idx in range(min(15, len(df_raw))):
        row_vals = [str(x).strip().lower() for x in df_raw.iloc[r_idx]]
        has_bloque = any('bloque' in x for x in row_vals)
        has_var = any('variedad' in x or 'variety' in x for x in row_vals)

        if has_bloque and has_var:
            header_idx = r_idx
            for c_idx, val in enumerate(row_vals):
                if 'bloque' in val and idx_bloque is None:
                    idx_bloque = c_idx
                elif ('variedad' in val or 'variety' in val) and idx_variedad is None:
                    idx_variedad = c_idx
            break

    if header_idx is None or idx_bloque is None or idx_variedad is None:
        raise ValueError(
            f"El archivo {filename} no contiene la fila de encabezado obligatoria con las columnas 'Bloque' y 'Variedad'."
        )

    # 4. Identificar columnas de fecha en la fila de encabezado
    header_row = df_raw.iloc[header_idx]
    date_cols: Dict[int, str] = {}  # col_idx -> 'YYYY-MM-DD'

    date_regex = re.compile(r'(\d{4})[/-](\d{1,2})[/-](\d{1,2})')

    for col_idx in range(len(header_row)):
        if col_idx in (idx_bloque, idx_variedad):
            continue
        cell_val = header_row[col_idx]
        if pd.isna(cell_val):
            continue

        fecha_str = None
        if isinstance(cell_val, (datetime, date, pd.Timestamp)):
            fecha_str = cell_val.strftime("%Y-%m-%d")
        else:
            s_val = str(cell_val).strip()
            m = date_regex.search(s_val)
            if m:
                y, m_val, d_val = int(m.group(1)), int(m.group(2)), int(m.group(3))
                try:
                    fecha_str = f"{y:04d}-{m_val:02d}-{d_val:02d}"
                except Exception:
                    pass

        if fecha_str:
            date_cols[col_idx] = fecha_str

    if not date_cols:
        raise ValueError(f"No se detectaron columnas de fecha en formato YYYY/MM/DD en el encabezado de {filename}.")

    # 5. Cargar catálogo de variedades activas en SQLite para homologación
    close_db_after = False
    if db is None:
        db = SessionLocal()
        close_db_after = True

    try:
        variedades_db = db.query(Variedad).all()
        catalog_map = {v.nombre.strip().lower(): v.nombre for v in variedades_db}
    finally:
        if close_db_after:
            db.close()

    # 6. Recorrer filas de datos haciendo forward-fill del Bloque y filtrando totales
    records = []
    current_bloque = None

    for row_idx in range(header_idx + 1, len(df_raw)):
        row = df_raw.iloc[row_idx]

        # Validar y normalizar bloque
        raw_b = row[idx_bloque]
        if pd.notna(raw_b):
            str_b = str(raw_b).strip()
            if str_b and not any(k in str_b.lower() for k in ('total', 'grand total', 'subtotal')):
                # Normalizar número de bloque: e.g. "1" -> "01", "Bloque 01" -> "01"
                m_b = re.search(r'\d+', str_b)
                if m_b:
                    current_bloque = f"{int(m_b.group(0)):02d}"
                else:
                    current_bloque = str_b.upper()

        if not current_bloque:
            continue

        # Validar variedad
        raw_var = row[idx_variedad]
        if pd.isna(raw_var):
            continue
        str_var = str(raw_var).strip()
        if not str_var or any(k in str_var.lower() for k in ('total', 'grand total', 'subtotal', 'promedio')):
            continue

        # Homologar nombre de variedad contra catálogo
        var_norm = catalog_map.get(str_var.lower(), str_var)

        # Extraer tallos para cada columna de fecha
        for col_idx, fecha_iso in date_cols.items():
            cell_tallos = row[col_idx]
            if pd.isna(cell_tallos):
                continue

            try:
                tallos_num = float(cell_tallos)
            except (ValueError, TypeError):
                continue

            if tallos_num <= 0:
                continue

            tallos_int = int(round(tallos_num))

            # Calcular semana_iso y dia_semana (0=Lun .. 6=Dom)
            try:
                dt_obj = datetime.strptime(fecha_iso, "%Y-%m-%d").date()
                iso_y, iso_w, _ = dt_obj.isocalendar()
                semana_iso_str = f"S{iso_y}{iso_w:02d}"
                dia_sem = dt_obj.weekday()
            except Exception:
                continue

            records.append({
                "fecha": fecha_iso,
                "semana_iso": semana_iso_str,
                "dia_semana": dia_sem,
                "bloque": current_bloque,
                "variedad": var_norm,
                "tallos": tallos_int,
                "fuente_archivo": filename
            })

    df_out = pd.DataFrame(records)
    if not df_out.empty:
        # Asegurar orden y tipos de datos
        df_out = df_out.sort_values(by=["fecha", "bloque", "variedad"]).reset_index(drop=True)
    return df_out


def guardar_recepcion_diaria_sqlite(
    df: pd.DataFrame,
    filename: str = "recepcion_diaria.xls",
    db: Optional[Session] = None
) -> Dict[str, Any]:
    """
    Persiste en SQLite la recepción diaria de poscosecha mediante UPSERT idempotente:
    ON CONFLICT(fecha, bloque, variedad) DO UPDATE SET tallos=excluded.tallos, ...
    Dispara automáticamente recalcular_perfil_biologico_m09().
    """
    if df.empty:
        return {
            "status": "warning",
            "registros_procesados": 0,
            "mensaje": f"El archivo {filename} no contenía registros válidos de recepción."
        }

    close_after = False
    if db is None:
        db = SessionLocal()
        close_after = True

    try:
        upsert_sql = text("""
        INSERT INTO recepcion_diaria_poscosecha 
        (fecha, semana_iso, dia_semana, bloque, variedad, tallos, fuente_archivo, fecha_carga)
        VALUES (:fecha, :semana_iso, :dia_semana, :bloque, :variedad, :tallos, :fuente_archivo, CURRENT_TIMESTAMP)
        ON CONFLICT(fecha, bloque, variedad) DO UPDATE SET
            tallos = excluded.tallos,
            fuente_archivo = excluded.fuente_archivo,
            fecha_carga = CURRENT_TIMESTAMP;
        """)

        # Ejecución por lotes
        batch = []
        for _, r in df.iterrows():
            batch.append({
                "fecha": str(r["fecha"]),
                "semana_iso": str(r["semana_iso"]),
                "dia_semana": int(r["dia_semana"]),
                "bloque": str(r["bloque"]),
                "variedad": str(r["variedad"]),
                "tallos": int(r["tallos"]),
                "fuente_archivo": str(filename)
            })

        db.execute(upsert_sql, batch)
        db.commit()

        # Recalcular automáticamente el perfil biológico de corte diario
        res_perfil = recalcular_perfil_biologico_m09(db)

        # Invalidar cachés S&OP de Streamlit
        try:
            import streamlit as st
            st.cache_data.clear()
        except Exception:
            pass

        return {
            "status": "success",
            "registros_procesados": len(batch),
            "semanas_detectadas": sorted(list(df["semana_iso"].unique())),
            "tallos_totales": int(df["tallos"].sum()),
            "perfil_biologico": res_perfil,
            "mensaje": f"Se procesaron {len(batch):,} registros diarios ({int(df['tallos'].sum()):,} tallos) exitosamente."
        }

    except Exception as e:
        db.rollback()
        logger.error(f"Error al guardar recepción diaria en SQLite: {e}", exc_info=True)
        return {
            "status": "error",
            "registros_procesados": 0,
            "mensaje": f"Error transaccional al guardar en SQLite: {str(e)}"
        }
    finally:
        if close_after:
            db.close()


def recalcular_perfil_biologico_m09(db: Optional[Session] = None) -> Dict[str, Any]:
    """
    Aprende y actualiza en `perfil_biologico_corte_diario` la distribución porcentual
    empírica de corte diario a partir de las recepciones históricas en SQLite.
    Distingue:
    - NORMAL_6D: semanas completas con cosecha de Lunes a Sábado ({0,1,2,3,4,5}).
    - LUNES_FESTIVO_5D: semanas con Lunes Festivo ({1,2,3,4,5}).
    Garantiza que la suma de porcentajes sea exactamente 100.0%.
    """
    close_after = False
    if db is None:
        db = SessionLocal()
        close_after = True

    try:
        query_sql = text("""
        SELECT semana_iso, dia_semana, SUM(tallos) as total_dia
        FROM recepcion_diaria_poscosecha
        GROUP BY semana_iso, dia_semana
        ORDER BY semana_iso, dia_semana;
        """)

        rows = db.execute(query_sql).fetchall()
        if not rows:
            # Si no hay datos, inicializar con perfil estándar reglamentario
            _inicializar_perfil_biologico_default(db)
            return {"status": "default_initialized", "mensaje": "Se inicializó el perfil estándar por defecto."}

        # Agrupar por semana
        df_sem_dias = pd.DataFrame([{"semana_iso": r[0], "dia_semana": r[1], "tallos": r[2]} for r in rows])

        semanas_normales = []
        semanas_festivos = []

        for sem, g in df_sem_dias.groupby("semana_iso"):
            dias_set = set(g["dia_semana"])
            tot_sem = g["tallos"].sum()
            if tot_sem <= 0:
                continue

            # Calcular participación de cada día en esta semana
            g_dict = {row["dia_semana"]: row["tallos"] / tot_sem for _, row in g.iterrows()}

            # Identificar régimen
            if {0, 1, 2, 3, 4, 5}.issubset(dias_set) or dias_set == {0, 1, 2, 3, 4, 5}:
                semanas_normales.append(g_dict)
            elif 0 not in dias_set and {1, 2, 3, 4, 5}.issubset(dias_set):
                semanas_festivos.append(g_dict)

        upsert_perfil = text("""
        INSERT INTO perfil_biologico_corte_diario (regimen, dia_semana, peso_pct, n_semanas, fecha_actualizacion)
        VALUES (:regimen, :dia_semana, :peso_pct, :n_semanas, CURRENT_TIMESTAMP)
        ON CONFLICT(regimen, dia_semana) DO UPDATE SET
            peso_pct = excluded.peso_pct,
            n_semanas = excluded.n_semanas,
            fecha_actualizacion = CURRENT_TIMESTAMP;
        """)

        resultado_pesos = {}

        # 1. Régimen NORMAL_6D
        if semanas_normales:
            n_norm = len(semanas_normales)
            promedios = {}
            for d in range(6):  # 0 a 5
                vals = [sem_dict.get(d, 0.0) for sem_dict in semanas_normales]
                promedios[d] = sum(vals) / n_norm if vals else 0.0

            tot_prom = sum(promedios.values())
            # Normalizar a 100.0%
            pesos_pct = {d: (val / tot_prom * 100.0) if tot_prom > 0 else 0.0 for d, val in promedios.items()}
            # Ajuste de redondeo para suma exacta de 100.0
            pesos_ajustados = _ajustar_suma_cien(pesos_pct, dia_pico=3)  # Jueves = 3

            for d in range(7):
                p_val = pesos_ajustados.get(d, 0.0)
                db.execute(upsert_perfil, {
                    "regimen": "NORMAL_6D",
                    "dia_semana": d,
                    "peso_pct": round(float(p_val), 4),
                    "n_semanas": n_norm
                })
            resultado_pesos["NORMAL_6D"] = {"n_semanas": n_norm, "pesos": pesos_ajustados}
        else:
            _sembrar_regimen_default(db, "NORMAL_6D", {
                0: 16.0, 1: 17.5, 2: 18.0, 3: 18.0, 4: 18.0, 5: 12.5, 6: 0.0
            })

        # 2. Régimen LUNES_FESTIVO_5D
        if semanas_festivos:
            n_fest = len(semanas_festivos)
            promedios_fest = {0: 0.0}
            for d in range(1, 6):  # 1 a 5
                vals = [sem_dict.get(d, 0.0) for sem_dict in semanas_festivos]
                promedios_fest[d] = sum(vals) / n_fest if vals else 0.0

            tot_prom_fest = sum(promedios_fest.values())
            pesos_pct_fest = {d: (val / tot_prom_fest * 100.0) if tot_prom_fest > 0 else 0.0 for d, val in promedios_fest.items()}
            pesos_pct_fest[0] = 0.0
            pesos_ajustados_fest = _ajustar_suma_cien(pesos_pct_fest, dia_pico=3)

            for d in range(7):
                p_val = pesos_ajustados_fest.get(d, 0.0)
                db.execute(upsert_perfil, {
                    "regimen": "LUNES_FESTIVO_5D",
                    "dia_semana": d,
                    "peso_pct": round(float(p_val), 4),
                    "n_semanas": n_fest
                })
            resultado_pesos["LUNES_FESTIVO_5D"] = {"n_semanas": n_fest, "pesos": pesos_ajustados_fest}
        else:
            _sembrar_regimen_default(db, "LUNES_FESTIVO_5D", {
                0: 0.0, 1: 21.0, 2: 21.5, 3: 21.5, 4: 21.5, 5: 14.5, 6: 0.0
            })

        db.commit()
        return {"status": "success", "regimenes_actualizados": resultado_pesos}

    except Exception as e:
        db.rollback()
        logger.error(f"Error al recalcular perfil biológico de corte: {e}", exc_info=True)
        return {"status": "error", "mensaje": str(e)}
    finally:
        if close_after:
            db.close()


def _ajustar_suma_cien(pesos_dict: Dict[int, float], dia_pico: int = 3) -> Dict[int, float]:
    """Ajusta redondeos de porcentajes para que la suma total sea exactamente 100.0%."""
    rounded = {d: round(v, 2) for d, v in pesos_dict.items()}
    dif = round(100.0 - sum(rounded.values()), 2)
    if dif != 0.0:
        # Absorber diferencia en el día de mayor carga
        best_day = max(rounded.keys(), key=lambda k: rounded[k]) if dia_pico not in rounded else dia_pico
        rounded[best_day] = round(rounded[best_day] + dif, 2)
    return rounded


def _sembrar_regimen_default(db: Session, regimen: str, pesos_map: Dict[int, float]):
    """Siembra valores base estándar para un régimen si aún no hay historia suficiente."""
    upsert_sql = text("""
    INSERT INTO perfil_biologico_corte_diario (regimen, dia_semana, peso_pct, n_semanas, fecha_actualizacion)
    VALUES (:regimen, :dia_semana, :peso_pct, :n_semanas, CURRENT_TIMESTAMP)
    ON CONFLICT(regimen, dia_semana) DO UPDATE SET
        peso_pct = excluded.peso_pct,
        n_semanas = excluded.n_semanas,
        fecha_actualizacion = CURRENT_TIMESTAMP;
    """)
    for d in range(7):
        p_val = pesos_map.get(d, 0.0)
        db.execute(upsert_sql, {
            "regimen": regimen,
            "dia_semana": d,
            "peso_pct": float(p_val),
            "n_semanas": 0
        })


def _inicializar_perfil_biologico_default(db: Session):
    """Inicializa ambos regímenes con las horas reglamentarias efectivas (41.5h)."""
    _sembrar_regimen_default(db, "NORMAL_6D", {
        0: 16.0, 1: 17.5, 2: 18.0, 3: 18.0, 4: 18.0, 5: 12.5, 6: 0.0
    })
    _sembrar_regimen_default(db, "LUNES_FESTIVO_5D", {
        0: 0.0, 1: 21.0, 2: 21.5, 3: 21.5, 4: 21.5, 5: 14.5, 6: 0.0
    })
    db.commit()


def obtener_perfil_biologico_corte(db: Optional[Session] = None) -> Dict[str, Dict[str, float]]:
    """
    Retorna la configuración activa de pesos aprendidos en `perfil_biologico_corte_diario`.
    Formato: { 'NORMAL_6D': {'Lunes': 16.2, ...}, 'LUNES_FESTIVO_5D': {...} }
    """
    close_after = False
    if db is None:
        db = SessionLocal()
        close_after = True

    try:
        rows = db.query(PerfilBiologicoCorteDiario).all()
        if not rows:
            recalcular_perfil_biologico_m09(db)
            rows = db.query(PerfilBiologicoCorteDiario).all()

        perfiles: Dict[str, Dict[str, float]] = {"NORMAL_6D": {}, "LUNES_FESTIVO_5D": {}}
        for r in rows:
            if 0 <= r.dia_semana < len(DIAS_SEMANA_NOMBRES):
                nombre_dia = DIAS_SEMANA_NOMBRES[r.dia_semana]
                if r.regimen not in perfiles:
                    perfiles[r.regimen] = {}
                perfiles[r.regimen][nombre_dia] = round(float(r.peso_pct), 2)

        return perfiles
    finally:
        if close_after:
            db.close()


def obtener_metricas_recepcion_diaria(db: Optional[Session] = None) -> Dict[str, Any]:
    """
    Retorna indicadores compactos del estado de recepción diaria y snapshots PER4 en SQLite.
    """
    close_after = False
    if db is None:
        db = SessionLocal()
        close_after = True

    try:
        sql = text("""
        SELECT 
            MIN(fecha) as f_min,
            MAX(fecha) as f_max,
            COUNT(*) as total_registros,
            COALESCE(SUM(tallos), 0) as total_tallos,
            COUNT(DISTINCT semana_iso) as semanas_unicas
        FROM recepcion_diaria_poscosecha;
        """)
        row = db.execute(sql).fetchone()

        sql_snaps = text("SELECT COUNT(DISTINCT semana_corte) FROM snapshots_proyeccion_per4;")
        snaps_count = db.execute(sql_snaps).scalar() or 0

        sql_perf = text("SELECT COUNT(*) FROM perfil_biologico_corte_diario WHERE n_semanas > 0;")
        perfil_activo = (db.execute(sql_perf).scalar() or 0) > 0

        return {
            "fecha_min": row[0] if row and row[0] else None,
            "fecha_max": row[1] if row and row[1] else None,
            "total_registros": int(row[2]) if row and row[2] else 0,
            "total_tallos": int(row[3]) if row and row[3] else 0,
            "semanas_unicas": int(row[4]) if row and row[4] else 0,
            "semanas_congeladas_per4": int(snaps_count),
            "perfil_biologico_activo": perfil_activo
        }
    finally:
        if close_after:
            db.close()


def registrar_snapshot_per4(
    semana_corte: str,
    df_forecast: pd.DataFrame,
    origen: str = "M03_AUTO",
    db: Optional[Session] = None
) -> Dict[str, Any]:
    """
    Extrae las proyecciones para la semana objetivo (semana_corte + 4 semanas)
    y congela la fotografía oficial en la tabla relacional `snapshots_proyeccion_per4`.
    Aplica UPSERT idempotente ON CONFLICT(semana_corte, semana_objetivo, variedad).
    """
    if df_forecast.empty:
        return {"status": "warning", "registros_guardados": 0, "mensaje": "Forecast vacío."}

    # Normalizar formato de semana_corte con prefijo 'S'
    sem_corte_clean = str(semana_corte).strip().upper()
    if not sem_corte_clean.startswith('S'):
        sem_corte_clean = f"S{sem_corte_clean}"

    # Calcular semana objetivo a 4 semanas (W+4)
    sem_obj_clean = sumar_semanas_iso(sem_corte_clean, 4)
    if not sem_obj_clean.startswith('S'):
        sem_obj_clean = f"S{sem_obj_clean}"

    # Encontrar la columna correspondiente en df_forecast
    sem_obj_num = sem_obj_clean.replace('S', '')
    target_col = None
    if sem_obj_clean in df_forecast.columns:
        target_col = sem_obj_clean
    elif sem_obj_num in df_forecast.columns:
        target_col = sem_obj_num

    if not target_col:
        logger.warning(f"La semana objetivo {sem_obj_clean} ({sem_obj_num}) no existe en las columnas de df_forecast.")
        return {
            "status": "warning",
            "registros_guardados": 0,
            "semana_corte": sem_corte_clean,
            "semana_objetivo": sem_obj_clean,
            "mensaje": f"La semana objetivo {sem_obj_clean} no se encuentra en el horizonte proyectado."
        }

    # Agrupar por variedad y sumar tallos
    df_obj = df_forecast.groupby('Variedad')[target_col].sum().reset_index()

    close_after = False
    if db is None:
        db = SessionLocal()
        close_after = True

    try:
        upsert_sql = text("""
        INSERT INTO snapshots_proyeccion_per4 
        (semana_corte, semana_objetivo, variedad, tallos_proyectados, origen, fecha_snapshot)
        VALUES (:semana_corte, :semana_objetivo, :variedad, :tallos_proyectados, :origen, CURRENT_TIMESTAMP)
        ON CONFLICT(semana_corte, semana_objetivo, variedad) DO UPDATE SET
            tallos_proyectados = excluded.tallos_proyectados,
            origen = excluded.origen,
            fecha_snapshot = CURRENT_TIMESTAMP;
        """)

        batch = []
        for _, row in df_obj.iterrows():
            var_name = str(row['Variedad']).strip()
            val_tallos = float(row[target_col])
            if pd.isna(val_tallos) or val_tallos <= 0:
                continue
            batch.append({
                "semana_corte": sem_corte_clean,
                "semana_objetivo": sem_obj_clean,
                "variedad": var_name,
                "tallos_proyectados": int(round(val_tallos)),
                "origen": origen
            })

        if batch:
            db.execute(upsert_sql, batch)
            db.commit()

        return {
            "status": "success",
            "semana_corte": sem_corte_clean,
            "semana_objetivo": sem_obj_clean,
            "registros_guardados": len(batch),
            "tallos_congelados": sum(b["tallos_proyectados"] for b in batch),
            "mensaje": f"Foto oficial congelada exitosamente: {len(batch)} variedades proyectadas para {sem_obj_clean}."
        }

    except Exception as e:
        db.rollback()
        logger.error(f"Error al registrar snapshot PER4 en SQLite: {e}", exc_info=True)
        return {
            "status": "error",
            "registros_guardados": 0,
            "mensaje": f"Error registrando snapshot PER4: {str(e)}"
        }
    finally:
        if close_after:
            db.close()
