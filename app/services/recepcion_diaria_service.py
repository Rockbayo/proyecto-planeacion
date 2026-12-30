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
import logging
from datetime import datetime, date, timedelta
from typing import Dict, Any, List, Optional, Union

import pandas as pd
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.database import SessionLocal, engine
from app.models.models import (
    Variedad,
    RecepcionDiariaCama,
    MaestroCamaFisica,
    Siembra,
    Ubicacion,
    EstadoSiembra,
    PerfilBiologicoCorteDiario,
)
from app.services.enraizamiento_service import sumar_semanas_iso

logger = logging.getLogger(__name__)

DIAS_SEMANA_NOMBRES = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]


def _normalizar_bloque_recep(val: Any) -> str:
    s = str(val or "").strip()
    if "INV" in s.upper():
        return "INV"
    m = re.search(r"\d+", s)
    if m:
        return f"{int(m.group(0)):02d}"
    return s.upper()


def _normalizar_cama_id_recep(val: Any) -> str:
    """Normaliza cualquier variante ('63B', '063B', '63 B', '063 b') a '063 B'."""
    s = str(val or "").strip().upper()
    m = re.search(r"(\d+)\s*([A-Z])", s)
    if m:
        num = int(m.group(1))
        lado = m.group(2)
        return f"{num:03d} {lado}"
    return re.sub(r"\s+", " ", s)


def parsear_reporte_recepcion_xls(
    file_or_bytes: Union[bytes, io.BytesIO, str],
    filename: str = "recepcion_poscosecha.xls",
    db: Optional[Session] = None
) -> pd.DataFrame:
    """
    Parsea de forma robusta el archivo .xls / .xlsx de recepción diaria en poscosecha.
    Soporta tanto el formato granular por cama ('Bloque', 'Cama Id', 'Variedad', fechas YYYY/MM/DD)
    como el formato consolidado previo ('Bloque', 'Variedad', fechas YYYY/MM/DD).
    Incluye validación contra maestro_camas_fisicas y pre-agregación intra-archivo.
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

    # 3. Localizar dinámicamente la fila de encabezado buscando 'Bloque', 'Variedad' y opcionalmente 'Cama Id'
    header_idx = None
    idx_bloque = None
    idx_cama_id = None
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
                elif ('cama id' in val or 'cama_id' in val or val == 'cama') and idx_cama_id is None:
                    idx_cama_id = c_idx
                elif ('variedad' in val or 'variety' in val) and idx_variedad is None:
                    idx_variedad = c_idx
            break

    if header_idx is None or idx_bloque is None or idx_variedad is None:
        raise ValueError(
            f"El archivo {filename} no contiene la fila de encabezado obligatoria con las columnas 'Bloque' y 'Variedad'."
        )

    es_granular = idx_cama_id is not None

    # 4. Identificar columnas de fecha en la fila de encabezado
    header_row = df_raw.iloc[header_idx]
    date_cols: Dict[int, str] = {}  # col_idx -> 'YYYY-MM-DD'

    date_regex = re.compile(r'(\d{4})[/-](\d{1,2})[/-](\d{1,2})')

    for col_idx in range(len(header_row)):
        if col_idx in (idx_bloque, idx_cama_id, idx_variedad):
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
        maestro_camas_map = {}
        if es_granular:
            try:
                MaestroCamaFisica.__table__.create(bind=engine, checkfirst=True)
                for mc in db.query(MaestroCamaFisica).all():
                    maestro_camas_map[(mc.bloque, mc.cama_id)] = int(mc.activa)
            except Exception:
                maestro_camas_map = {}
    finally:
        if close_db_after:
            db.close()

    # 6. Recorrer filas de datos haciendo forward-fill del Bloque y filtrando totales
    records = []
    alertas_maestro = []
    alertas_seen = set()
    current_bloque = None

    for row_idx in range(header_idx + 1, len(df_raw)):
        row = df_raw.iloc[row_idx]

        # Validar y normalizar bloque
        raw_b = row[idx_bloque]
        if pd.notna(raw_b):
            str_b = str(raw_b).strip()
            if str_b and not any(k in str_b.lower() for k in ('total', 'grand total', 'subtotal')):
                current_bloque = _normalizar_bloque_recep(str_b)
            elif any(k in str_b.lower() for k in ('total', 'grand total', 'subtotal')):
                continue

        if not current_bloque:
            continue

        # Validar cama_id en formato granular
        cama_id_norm = None
        cama_valida = 1
        if es_granular:
            raw_cid = row[idx_cama_id]
            if pd.isna(raw_cid):
                continue
            str_cid = str(raw_cid).strip()
            if not str_cid or any(k in str_cid.lower() for k in ('total', 'grand total', 'subtotal')):
                continue
            cama_id_norm = _normalizar_cama_id_recep(str_cid)
            if maestro_camas_map:
                est_mc = maestro_camas_map.get((current_bloque, cama_id_norm))
                if est_mc is None:
                    cama_valida = 0
                    a_key = (current_bloque, cama_id_norm, "INEXISTENTE")
                    if a_key not in alertas_seen:
                        alertas_seen.add(a_key)
                        alertas_maestro.append(f"Bloque {current_bloque} Cama {cama_id_norm}: no existe en maestro_camas_fisicas")
                elif est_mc == 0:
                    cama_valida = 0
                    a_key = (current_bloque, cama_id_norm, "INACTIVA")
                    if a_key not in alertas_seen:
                        alertas_seen.add(a_key)
                        alertas_maestro.append(f"Bloque {current_bloque} Cama {cama_id_norm}: marcada inactiva en maestro_camas_fisicas")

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

            rec = {
                "fecha": fecha_iso,
                "semana_iso": semana_iso_str,
                "dia_semana": dia_sem,
                "bloque": current_bloque,
                "variedad": var_norm,
                "tallos": tallos_int,
                "fuente_archivo": filename
            }
            if es_granular:
                rec["cama_id"] = cama_id_norm
                rec["cama_valida_maestro"] = cama_valida
            records.append(rec)

    df_out = pd.DataFrame(records)
    if not df_out.empty:
        # Pre-agregación intra-archivo (suma duplicados de tiquetes dentro del mismo archivo)
        if es_granular:
            df_out = (
                df_out.groupby(
                    ["fecha", "semana_iso", "dia_semana", "bloque", "cama_id", "variedad", "cama_valida_maestro", "fuente_archivo"],
                    as_index=False
                )["tallos"]
                .sum()
                .sort_values(by=["fecha", "bloque", "cama_id", "variedad"])
                .reset_index(drop=True)
            )
        else:
            df_out = (
                df_out.groupby(
                    ["fecha", "semana_iso", "dia_semana", "bloque", "variedad", "fuente_archivo"],
                    as_index=False
                )["tallos"]
                .sum()
                .sort_values(by=["fecha", "bloque", "variedad"])
                .reset_index(drop=True)
            )

    df_out.attrs["es_granular"] = es_granular
    df_out.attrs["alertas_maestro"] = alertas_maestro
    return df_out


def guardar_recepcion_diaria_sqlite(
    df: pd.DataFrame,
    filename: str = "recepcion_diaria.xls",
    db: Optional[Session] = None
) -> Dict[str, Any]:
    """
    Persiste en SQLite la recepción diaria de poscosecha mediante UPSERT idempotente:
    - Si el archivo es granular por cama (cama_id presente):
      1) Pre-agrega por (bloque, cama_id, variedad, fecha).
      2) Ejecuta UPSERT en recepcion_diaria_cama sobre UNIQUE(bloque, cama_id, variedad, fecha).
      3) Recalcula limpiamente recepcion_diaria_poscosecha desde SUM(tallos) de recepcion_diaria_cama
         para cada (variedad, fecha) tocada, eliminando registros consolidados antiguos sin cama
         para esas parejas y evitando doble conteo sin afectar fechas históricas previas.
    - Si el archivo es consolidado sin cama:
      UPSERT idempotente ON CONFLICT(fecha, bloque, variedad).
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
        RecepcionDiariaCama.__table__.create(bind=db.get_bind(), checkfirst=True)
        es_granular = bool("cama_id" in df.columns and df["cama_id"].notna().any())
        alertas_maestro = list(getattr(df, "attrs", {}).get("alertas_maestro", []))
        batch_count = 0
        tallos_tot = 0
        camas_unicas = 0
        cohorte_res = {}

        if es_granular:
            df_work = df.copy()
            df_work["bloque"] = df_work["bloque"].apply(_normalizar_bloque_recep)
            df_work["cama_id"] = df_work["cama_id"].apply(_normalizar_cama_id_recep)
            df_work["variedad"] = df_work["variedad"].astype(str).str.strip()
            df_work["cama_valida_maestro"] = df_work.get("cama_valida_maestro", 1)

            df_agg = (
                df_work.groupby(
                    ["fecha", "semana_iso", "dia_semana", "bloque", "cama_id", "variedad"],
                    as_index=False
                )
                .agg({"tallos": "sum", "cama_valida_maestro": "min"})
            )

            upsert_cama_sql = text("""
            INSERT INTO recepcion_diaria_cama
            (fecha, semana_iso, dia_semana, bloque, cama_id, variedad, tallos, cama_valida_maestro, fuente_archivo, fecha_carga)
            VALUES (:fecha, :semana_iso, :dia_semana, :bloque, :cama_id, :variedad, :tallos, :cama_valida_maestro, :fuente_archivo, CURRENT_TIMESTAMP)
            ON CONFLICT(bloque, cama_id, variedad, fecha) DO UPDATE SET
                tallos = excluded.tallos,
                cama_valida_maestro = excluded.cama_valida_maestro,
                fuente_archivo = excluded.fuente_archivo,
                fecha_carga = CURRENT_TIMESTAMP;
            """)

            batch_cama = [
                {
                    "fecha": str(r["fecha"]),
                    "semana_iso": str(r["semana_iso"]),
                    "dia_semana": int(r["dia_semana"]),
                    "bloque": str(r["bloque"]),
                    "cama_id": str(r["cama_id"]),
                    "variedad": str(r["variedad"]),
                    "tallos": int(r["tallos"]),
                    "cama_valida_maestro": int(r["cama_valida_maestro"]),
                    "fuente_archivo": str(filename),
                }
                for _, r in df_agg.iterrows()
            ]
            db.execute(upsert_cama_sql, batch_cama)

            # Recalcular limpio el consolidado únicamente para cada (variedad, fecha, bloque) del cargue granular
            triples_vfb = sorted({(str(r["variedad"]), str(r["fecha"]), str(r["bloque"])) for _, r in df_agg.iterrows()})
            for var_p, fecha_p, blq_p in triples_vfb:
                db.execute(
                    text("DELETE FROM recepcion_diaria_poscosecha WHERE variedad = :v AND fecha = :f AND bloque = :b"),
                    {"v": var_p, "f": fecha_p, "b": blq_p}
                )
                rows_sum = db.execute(
                    text("""
                    SELECT fecha, semana_iso, dia_semana, bloque, variedad, SUM(tallos) as sum_tallos
                    FROM recepcion_diaria_cama
                    WHERE variedad = :v AND fecha = :f AND bloque = :b
                    GROUP BY fecha, semana_iso, dia_semana, bloque, variedad
                    """),
                    {"v": var_p, "f": fecha_p, "b": blq_p}
                ).fetchall()
                for rs in rows_sum:
                    db.execute(
                        text("""
                        INSERT INTO recepcion_diaria_poscosecha
                        (fecha, semana_iso, dia_semana, bloque, variedad, tallos, fuente_archivo, fecha_carga)
                        VALUES (:fecha, :semana_iso, :dia_semana, :bloque, :variedad, :tallos, :fuente_archivo, CURRENT_TIMESTAMP)
                        """),
                        {
                            "fecha": rs[0],
                            "semana_iso": rs[1],
                            "dia_semana": int(rs[2]),
                            "bloque": rs[3],
                            "variedad": rs[4],
                            "tallos": int(rs[5]),
                            "fuente_archivo": str(filename),
                        }
                    )

            db.commit()
            batch_count = len(batch_cama)
            tallos_tot = int(df_agg["tallos"].sum())
            camas_unicas = int(df_agg[["bloque", "cama_id"]].drop_duplicates().shape[0])
            cohorte_res = calibrar_cohorte_camas_granulares(db)
        else:
            df_agg = (
                df.groupby(["fecha", "semana_iso", "dia_semana", "bloque", "variedad"], as_index=False)["tallos"]
                .sum()
            )
            upsert_sql = text("""
            INSERT INTO recepcion_diaria_poscosecha 
            (fecha, semana_iso, dia_semana, bloque, variedad, tallos, fuente_archivo, fecha_carga)
            VALUES (:fecha, :semana_iso, :dia_semana, :bloque, :variedad, :tallos, :fuente_archivo, CURRENT_TIMESTAMP)
            ON CONFLICT(fecha, bloque, variedad) DO UPDATE SET
                tallos = excluded.tallos,
                fuente_archivo = excluded.fuente_archivo,
                fecha_carga = CURRENT_TIMESTAMP;
            """)

            batch = [
                {
                    "fecha": str(r["fecha"]),
                    "semana_iso": str(r["semana_iso"]),
                    "dia_semana": int(r["dia_semana"]),
                    "bloque": _normalizar_bloque_recep(r["bloque"]),
                    "variedad": str(r["variedad"]).strip(),
                    "tallos": int(r["tallos"]),
                    "fuente_archivo": str(filename)
                }
                for _, r in df_agg.iterrows()
            ]
            db.execute(upsert_sql, batch)
            db.commit()
            batch_count = len(batch)
            tallos_tot = int(df_agg["tallos"].sum())
            camas_unicas = 0
            cohorte_res = {}

        # Recalcular automáticamente el perfil biológico de corte diario
        res_perfil = recalcular_perfil_biologico_m09(db)

        try:
            import hashlib
            from app.core.database import registrar_ingesta_manifest
            sha_r = hashlib.sha256(f"{filename}:{batch_count}:{tallos_tot}".encode("utf-8")).hexdigest()
            registrar_ingesta_manifest("recepcion_diaria", filename or "recepcion_diaria.xls", sha_r, batch_count)
        except Exception as exc_man:
            logger.warning("No se pudo registrar ingestas_manifest (recepcion_diaria): %s", exc_man)

        # Invalidar cachés S&OP de forma reactiva
        try:
            from app.core.cache_manager import invalidate_all_sop_caches
            invalidate_all_sop_caches()
        except Exception as exc_cache_p4:
            logger.warning("No se pudo invalidar caché tras guardar_recepcion_diaria_sqlite: %s", exc_cache_p4)

        return {
            "status": "success",
            "es_granular": es_granular,
            "registros_procesados": batch_count,
            "camas_unicas": camas_unicas,
            "semanas_detectadas": sorted(list(df["semana_iso"].unique())),
            "tallos_totales": tallos_tot,
            "alertas_maestro": alertas_maestro,
            "cohorte_calibracion": cohorte_res,
            "perfil_biologico": res_perfil,
            "mensaje": f"Se procesaron {batch_count:,} registros diarios ({tallos_tot:,} tallos) exitosamente."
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
        try:
            from app.core.cache_manager import invalidate_all_sop_caches
            invalidate_all_sop_caches()
        except Exception as exc_cache_p4:
            logger.warning("No se pudo invalidar caché tras recalcular_perfil_biologico_m09: %s", exc_cache_p4)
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


def calibrar_cohorte_camas_granulares(
    db: Optional[Session] = None,
    registros_cohorte: Optional[List[Dict[str, Any]]] = None
) -> Dict[str, Any]:
    """
    Cruce cohorte (bloque, cama_id, variedad) contra lotes sembrados para calibración M02
    y liberación real de suelo bajo reglas estrictas anti sobre-ajuste:
    - Ciclos cerrados (progreso >= 1.0 o estado Terminado): alimenta aprovechamiento real,
      distribución real de pases y fecha real de desocupación (ultimo_corte + 3 días, máx. 13 sem / 91 días).
    - Camas activas abiertas:
      * Progreso < 40% de ventana esperada de cosecha -> PROHIBIDO ajustar (factor = 1.000, 0% cambio).
      * Progreso >= 40% -> ajuste suavizado acotado estrictamente a ±10% ([0.90, 1.10]).
    """
    from sqlalchemy.orm import joinedload

    close_after = False
    if db is None:
        db = SessionLocal()
        close_after = True

    try:
        RecepcionDiariaCama.__table__.create(bind=db.get_bind(), checkfirst=True)
        if registros_cohorte is None:
            sql_g = text("""
            SELECT bloque, cama_id, variedad, MIN(fecha) as f_min, MAX(fecha) as f_max, SUM(tallos) as tot_tallos
            FROM recepcion_diaria_cama
            GROUP BY bloque, cama_id, variedad
            """)
            rows_g = db.execute(sql_g).fetchall()
        else:
            rows_g = [
                (
                    _normalizar_bloque_recep(r["bloque"]),
                    _normalizar_cama_id_recep(r["cama_id"]),
                    str(r["variedad"]).strip(),
                    str(r["f_min"]),
                    str(r["f_max"]),
                    int(r["tot_tallos"]),
                )
                for r in registros_cohorte
            ]

        siembras = (
            db.query(Siembra)
            .options(joinedload(Siembra.variedad), joinedload(Siembra.ubicacion))
            .all()
        )
        lote_map = {}
        for s in siembras:
            if not s.ubicacion or not s.variedad:
                continue
            b_norm = _normalizar_bloque_recep(s.ubicacion.bloque)
            c_raw = str(s.ubicacion.cama or "").replace(".0", "").strip()
            c_num = int(c_raw) if c_raw.isdigit() else 0
            l_norm = str(s.ubicacion.lado or "").strip().upper()
            cid = f"{c_num:03d} {l_norm}" if c_num > 0 else _normalizar_cama_id_recep(f"{c_raw} {l_norm}")
            v_low = str(s.variedad.nombre or "").strip().lower()
            lote_map[(b_norm, cid, v_low)] = s

        evaluados = []
        cerrados = 0
        abiertos_bloqueados = 0
        abiertos_ajustados = 0

        for b_norm, cid, v_nom, f_min_str, f_max_str, tot_tallos in rows_g:
            lote = lote_map.get((b_norm, cid, str(v_nom).strip().lower()))
            if not lote or not lote.fecha_siembra:
                continue

            var = lote.variedad
            dia_ini = int(var.dia_inicio or 70)
            dias_ciclo_base = min(91, int(var.dias_ciclo or 88))
            ventana_cosecha = max(1, dias_ciclo_base - dia_ini)

            f_ini_cosecha = lote.fecha_siembra + timedelta(days=dia_ini)
            f_max_dt = datetime.strptime(f_max_str, "%Y-%m-%d").date()
            dias_transcurridos = max(0, (f_max_dt - f_ini_cosecha).days)
            progreso_ventana = dias_transcurridos / float(ventana_cosecha)

            plantas = max(1, int(lote.plantas_sembradas or 1))
            aprov_esp = float(getattr(var, "aprovechamiento", None) or getattr(var, "aprovechamiento_base", None) or 0.82)
            tallos_esp_ciclo = max(1.0, plantas * aprov_esp)
            tallos_esp_acum = max(1.0, tallos_esp_ciclo * min(1.0, max(0.05, progreso_ventana)))

            es_cerrado = (lote.estado == EstadoSiembra.TERMINADO) or (progreso_ventana >= 1.0)
            if es_cerrado:
                cerrados += 1
                aprov_real = min(1.0, float(tot_tallos) / float(plantas))
                f_desocup = min(f_max_dt + timedelta(days=3), lote.fecha_siembra + timedelta(days=91))
                factor_ajuste = max(0.90, min(1.10, aprov_real / max(0.01, aprov_esp)))
                regla = "CICLO_CERRADO"
            elif progreso_ventana < 0.40:
                abiertos_bloqueados += 1
                aprov_real = None
                f_desocup = min(lote.fecha_siembra + timedelta(days=dias_ciclo_base + 3), lote.fecha_siembra + timedelta(days=91))
                factor_ajuste = 1.0
                regla = "BLOQUEADO_MENOR_40PCT"
            else:
                abiertos_ajustados += 1
                ratio_obs = float(tot_tallos) / tallos_esp_acum
                factor_suave = 1.0 + 0.5 * (ratio_obs - 1.0)
                factor_ajuste = max(0.90, min(1.10, round(factor_suave, 4)))
                aprov_real = round(aprov_esp * factor_ajuste, 4)
                f_desocup = min(lote.fecha_siembra + timedelta(days=dias_ciclo_base + 3), lote.fecha_siembra + timedelta(days=91))
                regla = "AJUSTE_SUAVIZADO_10PCT"

            evaluados.append({
                "bloque": b_norm,
                "cama_id": cid,
                "variedad": v_nom,
                "progreso_ventana": round(progreso_ventana, 4),
                "factor_ajuste": round(factor_ajuste, 4),
                "aprovechamiento_real": aprov_real,
                "fecha_desocupacion": f_desocup.strftime("%Y-%m-%d"),
                "regla": regla,
            })

        return {
            "total_cruzados": len(evaluados),
            "ciclos_cerrados": cerrados,
            "abiertos_bloqueados_40pct": abiertos_bloqueados,
            "abiertos_ajustados_10pct": abiertos_ajustados,
            "detalle": evaluados,
        }
    finally:
        if close_after:
            db.close()


def obtener_metricas_recepcion_diaria(db: Optional[Session] = None) -> Dict[str, Any]:
    """
    Retorna indicadores compactos del estado de recepción diaria, granular por cama y snapshots PER4 en SQLite.
    """
    close_after = False
    if db is None:
        db = SessionLocal()
        close_after = True

    try:
        RecepcionDiariaCama.__table__.create(bind=db.get_bind(), checkfirst=True)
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

        sql_gran = text("""
        SELECT
            COUNT(*) as gran_reg,
            COALESCE(SUM(tallos), 0) as gran_tallos,
            COUNT(DISTINCT bloque || '-' || cama_id) as gran_camas
        FROM recepcion_diaria_cama;
        """)
        row_gran = db.execute(sql_gran).fetchone()

        sql_term = text("SELECT COUNT(*) FROM siembras WHERE estado = 'TERMINADO';")
        term_count = db.execute(sql_term).scalar() or 0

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
            "perfil_biologico_activo": perfil_activo,
            "granular_registros": int(row_gran[0]) if row_gran and row_gran[0] else 0,
            "granular_tallos": int(row_gran[1]) if row_gran and row_gran[1] else 0,
            "granular_camas_unicas": int(row_gran[2]) if row_gran and row_gran[2] else 0,
            "siembras_terminado": int(term_count),
        }
    finally:
        if close_after:
            db.close()


def reconstruir_ciclos_cerrados_desde_recepcion(
    db: Optional[Session] = None,
    gap_dias: int = 28,
    dias_cierre_inactivo: int = 14
) -> Dict[str, Any]:
    """
    Reconstruye ciclos históricos cerrados directamente desde `recepcion_diaria_cama`
    agrupando ráfagas de cosecha por (bloque, cama_id, variedad) separadas por > gap_dias,
    validando que la última cosecha tenga >= dias_cierre_inactivo respecto a la fecha más
    reciente de recepción y calculando la distribución empírica y fecha real de liberación
    (ultimo_corte + 3 días).
    """
    close_after = False
    if db is None:
        db = SessionLocal()
        close_after = True

    try:
        RecepcionDiariaCama.__table__.create(bind=db.get_bind(), checkfirst=True)
        rows = db.execute(
            text("""
            SELECT bloque, cama_id, variedad, fecha, tallos
            FROM recepcion_diaria_cama
            ORDER BY bloque, cama_id, variedad, fecha
            """)
        ).fetchall()

        if not rows:
            return {"total_rafagas": 0, "ciclos_cerrados": 0, "ciclos_activos": 0, "resumen_por_variedad": {}}

        max_fecha_global = max(datetime.strptime(r[3], "%Y-%m-%d").date() for r in rows)
        clusters = []
        cur_key = None
        cur_burst = []

        for b, cid, v, f_str, t in rows:
            dt = datetime.strptime(f_str, "%Y-%m-%d").date()
            key = (b, cid, v)
            if key != cur_key:
                if cur_burst:
                    clusters.append((cur_key, cur_burst))
                cur_key = key
                cur_burst = [(dt, int(t))]
            else:
                if (dt - cur_burst[-1][0]).days > gap_dias:
                    clusters.append((cur_key, cur_burst))
                    cur_burst = [(dt, int(t))]
                else:
                    cur_burst.append((dt, int(t)))
        if cur_burst:
            clusters.append((cur_key, cur_burst))

        cerrados = [c for c in clusters if (max_fecha_global - c[1][-1][0]).days >= dias_cierre_inactivo and len(c[1]) >= 2]
        activos = [c for c in clusters if (max_fecha_global - c[1][-1][0]).days < dias_cierre_inactivo]

        res_var: Dict[str, Dict[str, Any]] = {}
        for (b, cid, v), burst in cerrados:
            st = res_var.setdefault(v, {"ciclos": 0, "tallos": 0, "dur_sum": 0})
            st["ciclos"] += 1
            st["tallos"] += sum(x[1] for x in burst)
            st["dur_sum"] += (burst[-1][0] - burst[0][0]).days + 1

        for v, st in res_var.items():
            st["duracion_corte_prom_dias"] = round(st["dur_sum"] / max(1, st["ciclos"]), 1)

        return {
            "total_rafagas": len(clusters),
            "ciclos_cerrados": len(cerrados),
            "ciclos_activos": len(activos),
            "fecha_corte_global": max_fecha_global.strftime("%Y-%m-%d"),
            "resumen_por_variedad": res_var,
        }
    finally:
        if close_after:
            db.close()


def importar_siembras_historicas_excel(
    file_or_bytes: Union[bytes, io.BytesIO, str],
    filename: str = "siembras_historicas.xlsx",
    db: Optional[Session] = None
) -> Dict[str, Any]:
    """
    Importa historial de siembras cerradas (mismo formato canónico de siembra activa)
    marcándolas con estado=EstadoSiembra.TERMINADO sin modificar los 892 lotes EN_PRODUCCION.
    """
    if hasattr(file_or_bytes, "read"):
        raw_bytes = file_or_bytes.read()
    elif isinstance(file_or_bytes, (bytes, bytearray)):
        raw_bytes = bytes(file_or_bytes)
    else:
        with open(str(file_or_bytes), "rb") as f:
            raw_bytes = f.read()

    df = pd.read_excel(io.BytesIO(raw_bytes))
    if df.empty:
        return {"status": "warning", "insertadas": 0, "mensaje": f"{filename} está vacío."}

    close_after = False
    if db is None:
        db = SessionLocal()
        close_after = True

    try:
        var_map = {v.nombre.strip().lower(): v.id for v in db.query(Variedad).all()}
        ubi_map = {}
        for u in db.query(Ubicacion).all():
            b = _normalizar_bloque_recep(u.bloque)
            c_raw = str(u.cama or "").replace(".0", "").strip()
            l_norm = str(u.lado or "").strip().upper()
            cid = f"{int(c_raw):03d} {l_norm}" if c_raw.isdigit() else _normalizar_cama_id_recep(f"{c_raw} {l_norm}")
            ubi_map[(b, cid)] = u.id

        existentes = {
            (s.ubicacion_id, s.variedad_id, s.fecha_siembra)
            for s in db.query(Siembra.ubicacion_id, Siembra.variedad_id, Siembra.fecha_siembra).all()
        }

        nuevas = []
        for _, r in df.iterrows():
            b_norm = _normalizar_bloque_recep(r.get("Bloque"))
            c_val = str(r.get("Cama", "")).replace(".0", "").strip()
            l_val = str(r.get("Lado", "")).strip().upper()
            if not c_val or not l_val:
                continue
            cid = f"{int(c_val):03d} {l_val}" if c_val.isdigit() else _normalizar_cama_id_recep(f"{c_val} {l_val}")
            v_nom = str(r.get("Variedad", "")).strip().lower()
            u_id = ubi_map.get((b_norm, cid))
            v_id = var_map.get(v_nom)
            f_dt = pd.to_datetime(r.get("Fecha de siembra"), errors="coerce")
            if not u_id or not v_id or pd.isna(f_dt):
                continue
            f_date = f_dt.date()
            if (u_id, v_id, f_date) in existentes:
                continue
            p_raw = pd.to_numeric(r.get("Plantas sembradas", 0), errors="coerce")
            a_raw = pd.to_numeric(r.get("Área (m2)", 0.0), errors="coerce")
            plantas = 0 if pd.isna(p_raw) else int(round(float(p_raw)))
            area = 0.0 if pd.isna(a_raw) else float(a_raw)
            nuevas.append(
                Siembra(
                    ubicacion_id=u_id,
                    variedad_id=v_id,
                    fecha_siembra=f_date,
                    plantas_sembradas=plantas,
                    plantas_muertas=0,
                    estado=EstadoSiembra.TERMINADO,
                    area_m2=area,
                )
            )
            existentes.add((u_id, v_id, f_date))

        if nuevas:
            db.bulk_save_objects(nuevas)
            db.commit()
        try:
            from app.core.cache_manager import invalidate_all_sop_caches
            invalidate_all_sop_caches()
        except Exception as exc_cache_p4:
            logger.warning("No se pudo invalidar caché tras importar_siembras_historicas_excel: %s", exc_cache_p4)

        return {
            "status": "success",
            "insertadas": len(nuevas),
            "mensaje": f"Se importaron {len(nuevas):,} siembras históricas cerradas (TERMINADO).",
        }
    except Exception:
        db.rollback()
        raise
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

    from app.core.normalizers import normalizar_codigo_semana
    sem_norm = normalizar_codigo_semana(semana_corte, clamp_week=True)
    if not sem_norm:
        return {"status": "warning", "registros_guardados": 0, "mensaje": f"Semana de corte inválida: {semana_corte}"}
    sem_corte_clean = f"S{sem_norm}"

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
        from app.repositories.snapshots_repository import SnapshotsRepository, SnapshotInmutableError
        SnapshotsRepository.init_columns(db)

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

        return SnapshotsRepository.upsert_snapshot_lote(
            db=db,
            semana_corte=sem_corte_clean,
            semana_objetivo=sem_obj_clean,
            batch=batch,
            origen=origen
        )

    except Exception as e:
        db.rollback()
        from app.repositories.snapshots_repository import SnapshotInmutableError
        if isinstance(e, SnapshotInmutableError):
            logger.warning(f"Gobernanza S&OP bloqueó actualización: {e}")
            raise
        logger.error(f"Error al registrar snapshot PER4 en SQLite: {e}", exc_info=True)
        return {
            "status": "error",
            "registros_guardados": 0,
            "mensaje": f"Error registrando snapshot PER4: {str(e)}"
        }
    finally:
        if close_after:
            db.close()


def sellar_snapshots_vencidos(
    semana_vigente: Optional[str] = None,
    db: Optional[Session] = None
) -> int:
    """
    Función de gobernanza S&OP:
    Sella con estado 'SELLADO_SABADO' cualquier fotografía PER4 con semana_corte < semana_vigente.
    """
    if semana_vigente is None:
        from app.services.forecast_service import isocalendar_to_string
        from datetime import date
        semana_vigente = f"S{isocalendar_to_string(date.today())}"
    else:
        from app.core.normalizers import normalizar_codigo_semana
        sem_v_norm = normalizar_codigo_semana(semana_vigente, clamp_week=True)
        if sem_v_norm:
            semana_vigente = f"S{sem_v_norm}"

    close_after = False
    if db is None:
        db = SessionLocal()
        close_after = True

    try:
        from app.repositories.snapshots_repository import SnapshotsRepository
        SnapshotsRepository.init_columns(db)
        return SnapshotsRepository.sellar_snapshots_vencidos(db, semana_vigente=semana_vigente)
    finally:
        if close_after:
            db.close()


def obtener_estado_gobernanza_snapshot(
    semana_corte: str,
    db: Optional[Session] = None
) -> Dict[str, Any]:
    """Retorna el estado de gobernanza del snapshot para la semana de corte indicada."""
    close_after = False
    if db is None:
        db = SessionLocal()
        close_after = True

    try:
        from app.repositories.snapshots_repository import SnapshotsRepository
        SnapshotsRepository.init_columns(db)
        return SnapshotsRepository.obtener_resumen_gobernanza_semana(db, semana_corte=semana_corte)
    finally:
        if close_after:
            db.close()




def conciliar_per4_con_recepcion_diaria(
    semana_iso: str,
    db: Optional[Session] = None
) -> Dict[str, Any]:
    """
    Concilia `datalake_ejecuciones` (PER 4) para la semana indicada usando como fuente
    única de verdad los tallos reales de `recepcion_diaria_poscosecha`, preservando
    `estimado_proyectado` existente para el cálculo de WAPE/Bias al calibrar.
    """
    close_after = False
    if db is None:
        db = SessionLocal()
        close_after = True

    try:
        from app.core.normalizers import normalizar_codigo_semana
        sem_clean = normalizar_codigo_semana(semana_iso, clamp_week=True)
        if not sem_clean:
            return {"status": "warning", "mensaje": f"Semana inválida: {semana_iso}"}
        sem_tag = f"S{sem_clean}"

        rows_real = db.execute(text(
            "SELECT TRIM(variedad) AS var_nom, SUM(tallos) AS tallos "
            "FROM recepcion_diaria_poscosecha "
            "WHERE UPPER(REPLACE(semana_iso, 'S', '')) = :sem "
            "GROUP BY LOWER(TRIM(variedad))"
        ), {"sem": sem_clean}).fetchall()

        if not rows_real:
            return {"status": "warning", "mensaje": f"No hay registros de Recepción Diaria para {sem_tag}."}

        # Consultar snapshot PER4 congelado para semana_objetivo (corte más reciente disponible)
        per4_map: Dict[str, float] = {}
        try:
            corte_row = db.execute(text(
                "SELECT semana_corte FROM snapshots_proyeccion_per4 "
                "WHERE UPPER(semana_objetivo) = :sem_tag "
                "ORDER BY semana_corte DESC LIMIT 1"
            ), {"sem_tag": sem_tag}).fetchone()
            if corte_row and corte_row[0]:
                rows_snap = db.execute(text(
                    "SELECT LOWER(TRIM(variedad)) AS v_low, SUM(tallos_proyectados) AS est "
                    "FROM snapshots_proyeccion_per4 "
                    "WHERE UPPER(semana_objetivo) = :sem_tag AND semana_corte = :corte "
                    "GROUP BY LOWER(TRIM(variedad))"
                ), {"sem_tag": sem_tag, "corte": corte_row[0]}).fetchall()
                for v_l, est_s in rows_snap:
                    if v_l:
                        per4_map[str(v_l)] = float(est_s or 0.0)
        except Exception:
            pass

        # Catálogo maestro de variedades para enriquecer Flor/Color si falta en Data Lake
        from app.models.models import Variedad
        vars_cat = {
            v.nombre.strip().lower(): (v.nombre.strip(), v.flor or "Estándar", v.color or "Mix")
            for v in db.query(Variedad).all() if v.nombre
        }

        actualizados = 0
        insertados = 0
        total_reales = 0
        ahora_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        existing_rows = db.execute(text(
            "SELECT id, LOWER(TRIM(variedad)) AS v_low, estimado_proyectado "
            "FROM datalake_ejecuciones WHERE REPLACE(UPPER(semana), 'S', '') = :sem"
        ), {"sem": sem_clean}).fetchall()
        existing_map = {}
        for rid, v_low_db, est_db in existing_rows:
            if v_low_db and v_low_db not in existing_map:
                existing_map[v_low_db] = (rid, est_db)

        for var_nom, t_raw in rows_real:
            if not var_nom:
                continue
            t_val = float(int(round(float(t_raw or 0))))
            total_reales += int(t_val)
            v_low = str(var_nom).strip().lower()

            existing = existing_map.get(v_low)

            if existing:
                row_id, est_val = existing
                est_f = float(est_val or 0.0)
                if est_f <= 0 and v_low in per4_map:
                    est_f = per4_map[v_low]
                bal_pct = round((t_val / est_f * 100.0), 2) if est_f > 0 else 100.0
                db.execute(text(
                    "UPDATE datalake_ejecuciones "
                    "SET real_recepcionado = :real, estimado_proyectado = :est, balance_pct = :bal, fuente = 'CONCILIADO_RECEPCION_DIARIA', fecha_registro = :fec "
                    "WHERE id = :rid"
                ), {"real": t_val, "est": est_f, "bal": bal_pct, "fec": ahora_str, "rid": row_id})
                actualizados += 1
            else:
                v_can, fl_can, col_can = vars_cat.get(v_low, (str(var_nom).strip(), "Estándar", "Mix"))
                est_f = per4_map.get(v_low, 0.0)
                bal_pct = round((t_val / est_f * 100.0), 2) if est_f > 0 else 100.0
                db.execute(text(
                    "INSERT INTO datalake_ejecuciones "
                    "(semana, flor, color, variedad, real_recepcionado, estimado_proyectado, balance_pct, fuente, fecha_registro) "
                    "VALUES (:sem, :fl, :col, :var, :real, :est, :bal, 'CONCILIADO_RECEPCION_DIARIA', :fec)"
                ), {"sem": sem_clean, "fl": fl_can, "col": col_can, "var": v_can, "real": t_val, "est": est_f, "bal": bal_pct, "fec": ahora_str})
                insertados += 1

        db.commit()
        try:
            from app.core.cache_manager import invalidate_all_sop_caches
            invalidate_all_sop_caches()
        except Exception as exc_cache_p4:
            logger.warning("No se pudo invalidar caché tras conciliar_per4_con_recepcion_diaria: %s", exc_cache_p4)
        return {
            "status": "success",
            "semana": sem_tag,
            "total_tallos_reales": total_reales,
            "actualizados": actualizados,
            "insertados": insertados,
            "mensaje": f"Semana {sem_tag} conciliada con Recepción Diaria ({total_reales:,} tallos reales | {actualizados} actualizados, {insertados} incorporados)."
        }
    except Exception as e:
        db.rollback()
        return {"status": "error", "mensaje": f"Error conciliando {semana_iso}: {e}"}
    finally:
        if close_after:
            db.close()


def calcular_aprovechamiento_resumen(db: Session) -> Dict[str, Any]:
    """
    Calcula aprovechamiento ponderado usando exactamente la misma fuente y lógica
    de Curvas Fenológicas (`obtener_historico_curvas_df` + semanas ISO de `FechaInicioProduccion`):
    - Último mes operativo: últimas 4 semanas ISO registradas (`sems[-4:]`)
    - Año móvil (52 sem): últimas 52 semanas ISO (`>= int(sh) - 100`)
    - Año corrido (YTD): año ISO de `sh`
    - Mismo periodo año pasado: mismas 4 semanas ISO del año anterior (`[sd - 100 .. sh - 100]`)
    """
    from collections import defaultdict
    from app.services.curvas_service import obtener_historico_curvas_df

    empty = {
        "tiene_datos": False,
        "mes_codigo": "",
        "mes_label": "",
        "mensual_pct": 0.0,
        "movil_12m_pct": 0.0,
        "anio_corrido_pct": 0.0,
        "anio_pasado_mes_pct": None,
        "anio_pasado_mes_label": None,
        "delta_yoy_pp": None,
        "ciclos_mes": 0,
        "ciclos_12m": 0,
        "status": "neutral",
        "serie_12m": [],
        "aprovechamiento_poscosecha_real_pct": None,
        "tallos_recepcion_recientes": None,
        "plantas_cosecha_recientes": None,
        "brecha_aprov_piloto_vs_finca_pp": None,
    }
    try:
        df_hc = obtener_historico_curvas_df(db)
        if not isinstance(df_hc, pd.DataFrame) or df_hc.empty:
            return empty

        df_h = df_hc.copy()
        cortes_cols = [f"Corte {i}" for i in range(1, 16) if f"Corte {i}" in df_h.columns]
        if not cortes_cols or "NumeroPlantas" not in df_h.columns:
            return empty

        for cc in cortes_cols:
            df_h[cc] = pd.to_numeric(df_h[cc], errors="coerce").fillna(0.0)
        df_h["NumeroPlantas"] = pd.to_numeric(df_h["NumeroPlantas"], errors="coerce").fillna(0.0)
        df_h = df_h[df_h["NumeroPlantas"] > 0].copy()
        if df_h.empty:
            return empty

        df_h["_tallos"] = df_h[cortes_cols].sum(axis=1)
        fip = pd.to_datetime(df_h["FechaInicioProduccion"], errors="coerce").dt.normalize()
        iso = fip.dt.isocalendar()
        df_h["_sem"] = [
            f"{int(y)}{int(w):02d}" if pd.notna(y) and pd.notna(w) else None
            for y, w in zip(iso.year, iso.week)
        ]
        df_h = df_h[df_h["_sem"].notna()].copy()
        if df_h.empty:
            return empty

        by_sem: Dict[str, list] = defaultdict(lambda: [0.0, 0.0, 0])  # [tallos, plantas, ciclos]
        for sem, tl, pl in zip(df_h["_sem"], df_h["_tallos"], df_h["NumeroPlantas"]):
            acc = by_sem[str(sem)]
            acc[0] += float(tl)
            acc[1] += float(pl)
            acc[2] += 1

        sems = sorted(by_sem.keys())
        if not sems:
            return empty

        sh = sems[-1]
        sd = sems[-4] if len(sems) >= 4 else sems[0]
        sems_4w = [s for s in sems if sd <= s <= sh]
        tl_m = sum(by_sem[s][0] for s in sems_4w)
        pl_m = sum(by_sem[s][1] for s in sems_4w)
        n_m = sum(by_sem[s][2] for s in sems_4w)
        mensual_pct = round((tl_m * 100.0 / pl_m) if pl_m > 0 else 0.0, 1)

        # Año móvil (52 semanas ISO hasta sh)
        sem_52_ini = str(int(sh) - 100)
        sems_52w = [s for s in sems if sem_52_ini <= s <= sh]
        tl_12 = sum(by_sem[s][0] for s in sems_52w)
        pl_12 = sum(by_sem[s][1] for s in sems_52w)
        n_12 = sum(by_sem[s][2] for s in sems_52w)
        movil_12m_pct = round((tl_12 * 100.0 / pl_12) if pl_12 > 0 else mensual_pct, 1)

        # Año corrido (YTD del año de sh)
        anio_act = sh[:4]
        sems_ytd = [s for s in sems if s.startswith(anio_act)]
        tl_ytd = sum(by_sem[s][0] for s in sems_ytd)
        pl_ytd = sum(by_sem[s][1] for s in sems_ytd)
        anio_corrido_pct = round((tl_ytd * 100.0 / pl_ytd) if pl_ytd > 0 else movil_12m_pct, 1)

        # Mismo periodo año pasado (mismas 4 semanas ISO; si hay < 5 ciclos por fin de año, retrocede hasta 2 sem para muestra representativa)
        yoy_sd_i = int(sd) - 100
        yoy_sh_i = int(sh) - 100
        sems_yoy = []
        yoy_sd_used, yoy_sh_used = str(yoy_sd_i), str(yoy_sh_i)
        for shift in (0, 1, 2):
            cand_sd = str(yoy_sd_i - shift)
            cand_sh = str(yoy_sh_i - shift)
            cand_sems = [s for s in sems if cand_sd <= s <= cand_sh]
            cand_n = sum(by_sem[s][2] for s in cand_sems)
            if cand_n >= 5 or not sems_yoy:
                sems_yoy = cand_sems
                yoy_sd_used, yoy_sh_used = cand_sd, cand_sh
            if cand_n >= 5:
                break

        tl_yoy = sum(by_sem[s][0] for s in sems_yoy)
        pl_yoy = sum(by_sem[s][1] for s in sems_yoy)
        if sems_yoy and pl_yoy > 0:
            anio_pasado_mes_pct = round(tl_yoy * 100.0 / pl_yoy, 1)
            anio_pasado_mes_label = f"{yoy_sd_used[-4:]}–{yoy_sh_used[-4:]}"
            delta_yoy_pp = round(mensual_pct - anio_pasado_mes_pct, 1)
        else:
            anio_pasado_mes_pct = None
            anio_pasado_mes_label = None
            delta_yoy_pp = None

        if delta_yoy_pp is not None:
            status = "optimal" if delta_yoy_pp >= -0.5 else ("warning" if delta_yoy_pp >= -3.0 else "critical")
        else:
            status = "optimal" if mensual_pct >= 80.0 else ("warning" if mensual_pct >= 72.0 else "critical")

        # Serie para sparkline (últimas 12 semanas registradas)
        serie_12m = [
            round((by_sem[s][0] * 100.0 / by_sem[s][1]) if by_sem[s][1] > 0 else 0.0, 1)
            for s in sems[-12:]
        ]

        # Contraste complementario: Aprovechamiento Real de Finca (recepcion_diaria vs plantas programadas en cosecha)
        aprov_poscosecha_real_pct = None
        tallos_rec_rec = None
        plantas_cos_rec = None
        brecha_piloto_finca_pp = None
        try:
            rec_rows = db.execute(text("""
                SELECT REPLACE(semana_iso, 'S', '') AS sem_num, SUM(tallos) AS tallos
                FROM recepcion_diaria_poscosecha
                WHERE tallos > 0
                GROUP BY REPLACE(semana_iso, 'S', '')
                ORDER BY sem_num DESC
                LIMIT 4
            """)).fetchall()
            sems_rec = [str(r[0]).strip() for r in rec_rows if r[0]]
            tot_rec_tallos = sum(float(r[1] or 0.0) for r in rec_rows)
            if sems_rec and tot_rec_tallos > 0:
                tallos_rec_rec = int(round(tot_rec_tallos))
                sem_set = set(sems_rec)
                pl_prog = 0.0
                siem_rows = db.execute(text("""
                    SELECT s.fecha_siembra, s.plantas_sembradas, COALESCE(v.dias_ciclo, 84) AS dias_ciclo
                    FROM siembras s
                    LEFT JOIN variedades v ON v.id = s.variedad_id
                    WHERE s.plantas_sembradas > 0 AND s.fecha_siembra IS NOT NULL
                """)).fetchall()
                for fs_raw, pl_v, dc_v in siem_rows:
                    try:
                        dt_s = pd.to_datetime(fs_raw, errors="coerce")
                        if pd.isna(dt_s):
                            continue
                        dt_c = dt_s + pd.Timedelta(days=int(dc_v or 84))
                        iso_c = dt_c.isocalendar()
                        sem_c = f"{int(iso_c.year)}{int(iso_c.week):02d}"
                        if sem_c in sem_set:
                            pl_prog += float(pl_v or 0.0)
                    except Exception:
                        continue
                if pl_prog > 0:
                    cand_pct = round(tot_rec_tallos * 100.0 / pl_prog, 1)
                    if 20.0 <= cand_pct <= 120.0:
                        plantas_cos_rec = int(round(pl_prog))
                        aprov_poscosecha_real_pct = cand_pct
                        brecha_piloto_finca_pp = round(mensual_pct - aprov_poscosecha_real_pct, 1)
                if aprov_poscosecha_real_pct is None:
                    dl_rows = db.execute(text("""
                        SELECT REPLACE(semana, 'S', '') AS sem_num, SUM(estimado_proyectado) AS est
                        FROM datalake_ejecuciones
                        WHERE estimado_proyectado > 0
                        GROUP BY REPLACE(semana, 'S', '')
                    """)).fetchall()
                    est_prog = sum(float(r[1] or 0.0) for r in dl_rows if str(r[0]).strip() in sem_set)
                    if est_prog > 0:
                        cand_dl_pct = round(tot_rec_tallos * 100.0 / est_prog, 1)
                        if 20.0 <= cand_dl_pct <= 120.0:
                            plantas_cos_rec = int(round(est_prog))
                            aprov_poscosecha_real_pct = cand_dl_pct
                            brecha_piloto_finca_pp = round(mensual_pct - aprov_poscosecha_real_pct, 1)
        except Exception:
            pass

        return {
            "tiene_datos": True,
            "mes_codigo": f"{sd}-{sh}",
            "mes_label": f"{sd[-4:]}–{sh[-4:]}",
            "mensual_pct": mensual_pct,
            "movil_12m_pct": movil_12m_pct,
            "anio_corrido_pct": anio_corrido_pct,
            "anio_pasado_mes_pct": anio_pasado_mes_pct,
            "anio_pasado_mes_label": anio_pasado_mes_label,
            "delta_yoy_pp": delta_yoy_pp,
            "ciclos_mes": n_m,
            "ciclos_12m": n_12,
            "status": status,
            "serie_12m": serie_12m,
            "aprovechamiento_poscosecha_real_pct": aprov_poscosecha_real_pct,
            "tallos_recepcion_recientes": tallos_rec_rec,
            "plantas_cosecha_recientes": plantas_cos_rec,
            "brecha_aprov_piloto_vs_finca_pp": brecha_piloto_finca_pp,
        }
    except Exception as exc_aprov:
        logger.warning("Error calculando aprovechamiento resumen: %s", exc_aprov)
        return empty
