"""
Servicio Oficial de Dominio para Camas Piloto y Auditoría Agronómica de Pérdidas.
Lógica de negocio pura (Clean Architecture - sin dependencias de streamlit).
API-Ready para reutilización directa en endpoints REST FastAPI y App Móvil de Campo.
"""

import io
import logging
from typing import Dict, Any, Optional, Union
from datetime import datetime, date
import pandas as pd
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.core.cache_manager import invalidate_all_sop_caches
from app.repositories.piloto_repository import PilotoRepository, CAUSALES_OFICIALES

logger = logging.getLogger(__name__)


def _parse_date_str(val: Any) -> Optional[str]:
    """Convierte cualquier objeto o string de fecha a formato estándar YYYY-MM-DD."""
    if val is None or pd.isna(val):
        return None
    if isinstance(val, (datetime, date)):
        return val.strftime("%Y-%m-%d")
    s = str(val).strip()
    if not s or s.lower() in ("nan", "none", "nat", ""):
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%d/%m/%Y", "%Y/%m/%d", "%m/%d/%Y"):
        try:
            return datetime.strptime(s.split()[0], fmt).strftime("%Y-%m-%d")
        except Exception:
            continue
    try:
        dt = pd.to_datetime(s, errors="coerce")
        if pd.notnull(dt):
            return dt.strftime("%Y-%m-%d")
    except Exception:
        pass
    return None


def _format_bloque(b_val: Any) -> str:
    """Normaliza el número de bloque a formato de 2 dígitos ('02'..'06')."""
    if b_val is None or pd.isna(b_val):
        return "01"
    b_str = str(b_val).strip()
    # Si viene como 'Bloque 4' o 'B04'
    digits = "".join(ch for ch in b_str if ch.isdigit())
    if digits:
        return f"{int(digits):02d}"
    return b_str.upper()


def _safe_int(val, default: int = 0) -> int:
    num = pd.to_numeric(val, errors="coerce")
    return int(round(float(num))) if pd.notna(num) else default


def _safe_float(val, default: float = 0.0) -> float:
    num = pd.to_numeric(val, errors="coerce")
    return float(num) if pd.notna(num) else default


def parsear_y_guardar_reporte_piloto(
    archivo_o_bytes: Union[bytes, io.BytesIO, pd.DataFrame, str],
    filename: str = "Reporte_Camas_Piloto.xlsx",
    sede_id: str = "CH",
    db: Optional[Session] = None
) -> Dict[str, Any]:
    """
    Ingesta, valida y persiste un reporte de Camas Piloto (Excel o DataFrame).
    Lee la hoja 'CapturaCiclos2' (y valida con cortes y pérdidas), calcula métricas
    fenológicas reales e inserta con UPSERT transaccional en SQLite SSOT.
    """
    close_after = False
    if db is None:
        db = SessionLocal()
        close_after = True

    resultado = {
        "status": "success",
        "camas_procesadas": 0,
        "variedades_procesadas": 0,
        "total_comerciales": 0,
        "total_perdidos": 0,
        "total_brutos": 0,
        "tres_puntos_tallos": 0,
        "tres_puntos_pct": 0.0,
        "mensaje": ""
    }

    try:
        # 1. Cargar hoja principal
        if isinstance(archivo_o_bytes, pd.DataFrame):
            df_ciclos = archivo_o_bytes.copy()
        elif isinstance(archivo_o_bytes, (bytes, bytearray, io.BytesIO)):
            raw_b = archivo_o_bytes if isinstance(archivo_o_bytes, (bytes, bytearray)) else archivo_o_bytes.getvalue()
            excel_obj = pd.ExcelFile(io.BytesIO(raw_b))
            target_sheet = "CapturaCiclos2" if "CapturaCiclos2" in excel_obj.sheet_names else excel_obj.sheet_names[0]
            df_ciclos = pd.read_excel(excel_obj, sheet_name=target_sheet)
        elif isinstance(archivo_o_bytes, str):
            if archivo_o_bytes.endswith((".xlsx", ".xls", ".xlsm")):
                excel_obj = pd.ExcelFile(archivo_o_bytes)
                target_sheet = "CapturaCiclos2" if "CapturaCiclos2" in excel_obj.sheet_names else excel_obj.sheet_names[0]
                df_ciclos = pd.read_excel(excel_obj, sheet_name=target_sheet)
            else:
                df_ciclos = pd.read_csv(archivo_o_bytes)
        else:
            resultado["status"] = "error"
            resultado["mensaje"] = "Formato de archivo no soportado."
            return resultado

        if df_ciclos.empty:
            resultado["status"] = "error"
            resultado["mensaje"] = "El archivo cargado no contiene filas de datos."
            return resultado

        # 2. Normalizar nombres de columnas eliminando espacios accidentales
        df_ciclos.columns = [str(c).strip() for c in df_ciclos.columns]

        # Validar columnas mínimas
        col_bloque = next((c for c in df_ciclos.columns if c.lower() in ("bloque", "block")), None)
        col_cama = next((c for c in df_ciclos.columns if c.lower() in ("cama", "bed")), None)
        col_variedad = next((c for c in df_ciclos.columns if c.lower() in ("variedad", "variety")), None)
        col_siembra = next((c for c in df_ciclos.columns if c.lower() in ("fechasiembra", "fecha_siembra", "fecha siembra")), None)

        if not all([col_bloque, col_cama, col_variedad, col_siembra]):
            resultado["status"] = "error"
            resultado["mensaje"] = "El archivo no contiene las columnas clave: Bloque, Cama, Variedad, FechaSiembra."
            return resultado

        # 3. Procesar fila por fila en una transacción atómica ACID
        camas_set = set()
        variedades_set = set()
        tot_comerciales_acum = 0
        tot_perdidos_acum = 0
        tres_puntos_acum = 0

        for _, row in df_ciclos.iterrows():
            var_nom = str(row.get(col_variedad, "")).strip()
            if not var_nom or var_nom.lower() in ("nan", "none"):
                continue

            f_siem_str = _parse_date_str(row.get(col_siembra))
            if not f_siem_str:
                continue

            bloque_str = _format_bloque(row.get(col_bloque))
            lado_str = str(row.get("Lado", "A")).strip().upper()
            if lado_str not in ("A", "B"):
                lado_str = "A"

            cama_num = _safe_int(row.get(col_cama), 1)
            n_plantas = _safe_int(row.get("NumeroPlantas", row.get("Numero Plantas", 1000)), 1000)
            densidad = _safe_float(row.get("DensidadSiembra", row.get("Densidad", 0.0)), 0.0)

            f_desb_str = _parse_date_str(row.get("FechaDesbotone", row.get("Fecha Desbotone")))
            f_prod_str = _parse_date_str(row.get("FechaInicioProduccion", row.get("Fecha Inicio Produccion")))

            # Cálculo de días fenológicos
            d_desbotone = None
            if f_desb_str and f_siem_str:
                try:
                    dt_s = datetime.strptime(f_siem_str, "%Y-%m-%d")
                    dt_d = datetime.strptime(f_desb_str, "%Y-%m-%d")
                    d_desbotone = max(0, (dt_d - dt_s).days)
                except Exception:
                    pass

            d_corte = None
            if f_prod_str and f_siem_str:
                try:
                    dt_s = datetime.strptime(f_siem_str, "%Y-%m-%d")
                    dt_p = datetime.strptime(f_prod_str, "%Y-%m-%d")
                    d_corte = max(0, (dt_p - dt_s).days)
                except Exception:
                    pass

            estado_str = str(row.get("Estado", "Terminado")).strip()

            ciclo_dict = {
                "sede_id": sede_id,
                "bloque": bloque_str,
                "lado": lado_str,
                "cama": cama_num,
                "variedad": var_nom,
                "fecha_siembra": f_siem_str,
                "numero_plantas": n_plantas,
                "densidad_siembra": densidad if densidad > 0 else None,
                "fecha_desbotone": f_desb_str,
                "fecha_inicio_produccion": f_prod_str,
                "dias_a_desbotone": d_desbotone,
                "dias_a_inicio_corte": d_corte,
                "estado": estado_str,
                "origen_captura": "EXCEL_PILOTO"
            }

            # Cortes (1..15)
            cortes_dict = {}
            for i in range(1, 16):
                # Buscar variantes de nombres de corte
                col_c = next((c for c in df_ciclos.columns if c.lower() in (f"corte {i}", f"corte{i}", f"c{i}")), None)
                val_c = _safe_int(row.get(col_c), 0) if col_c else 0
                cortes_dict[i] = max(0, val_c)

            # Pérdidas (13 causales)
            perdidas_dict = {}
            for causal in CAUSALES_OFICIALES:
                # Buscar columna con nombre exacto o normalizado
                col_p = next((c for c in df_ciclos.columns if c.lower() == causal.lower()), None)
                val_p = _safe_int(row.get(col_p), 0) if col_p else 0
                perdidas_dict[causal] = max(0, val_p)

            # Persistir ciclo en SQLite SSOT
            PilotoRepository.upsert_ciclo(db, ciclo_dict, cortes_dict, perdidas_dict)

            camas_set.add((sede_id, bloque_str, lado_str, cama_num, f_siem_str))
            variedades_set.add(var_nom)
            tot_comerciales_acum += sum(cortes_dict.values())
            tot_perdidos_acum += sum(perdidas_dict.values())
            tres_puntos_acum += perdidas_dict.get("Tres Puntos", 0)

        db.commit()

        try:
            import hashlib
            from pathlib import Path
            from app.core.database import registrar_ingesta_manifest
            if isinstance(archivo_o_bytes, (bytes, bytearray)):
                sha_p = hashlib.sha256(bytes(archivo_o_bytes)).hexdigest()
            elif isinstance(archivo_o_bytes, str) and Path(archivo_o_bytes).is_file():
                sha_p = hashlib.sha256(Path(archivo_o_bytes).read_bytes()).hexdigest()
            elif hasattr(archivo_o_bytes, "getvalue"):
                sha_p = hashlib.sha256(archivo_o_bytes.getvalue()).hexdigest()
            else:
                sha_p = hashlib.sha256(f"{filename}:{len(camas_set)}:{tot_comerciales_acum}".encode("utf-8")).hexdigest()
            registrar_ingesta_manifest("camas_piloto", filename, sha_p, len(camas_set))
        except Exception as exc_man:
            logger.warning("No se pudo registrar ingestas_manifest (camas_piloto): %s", exc_man)

        # Invalidar cachés globales de forma reactiva
        try:
            invalidate_all_sop_caches()
        except Exception:
            pass

        tot_brutos = tot_comerciales_acum + tot_perdidos_acum
        tp_pct = (tres_puntos_acum / tot_perdidos_acum * 100.0) if tot_perdidos_acum > 0 else 0.0

        resultado["camas_procesadas"] = len(camas_set)
        resultado["variedades_procesadas"] = len(variedades_set)
        resultado["total_comerciales"] = tot_comerciales_acum
        resultado["total_perdidos"] = tot_perdidos_acum
        resultado["total_brutos"] = tot_brutos
        resultado["tres_puntos_tallos"] = tres_puntos_acum
        resultado["tres_puntos_pct"] = round(tp_pct, 1)
        resultado["mensaje"] = (
            f"Ingesta exitosa: {len(camas_set)} camas piloto y {len(variedades_set)} variedades procesadas. "
            f"Tallos comerciales: {tot_comerciales_acum:,} | Pérdidas: {tot_perdidos_acum:,} (Tres Puntos: {tres_puntos_acum:,} / {tp_pct:.1f}%)."
        )
        logger.info(resultado["mensaje"])
        return resultado

    except Exception as e:
        db.rollback()
        logger.error(f"Error procesando reporte de camas piloto: {e}", exc_info=True)
        resultado["status"] = "error"
        resultado["mensaje"] = f"Error al procesar archivo: {str(e)}"
        return resultado
    finally:
        if close_after:
            db.close()


def obtener_resumen_ejecutivo_piloto(sede_id: str = "CH", db: Optional[Session] = None) -> Dict[str, Any]:
    """Retorna los indicadores de nivel gerencial consolidados desde SQLite."""
    close_after = False
    if db is None:
        db = SessionLocal()
        close_after = True
    try:
        return PilotoRepository.obtener_resumen_ejecutivo(db, sede_id=sede_id)
    finally:
        if close_after:
            db.close()


def obtener_pareto_causales_perdida(
    sede_id: str = "CH",
    bloque: Optional[str] = None,
    variedad: Optional[str] = None,
    db: Optional[Session] = None
) -> pd.DataFrame:
    """Retorna el ranking Pareto de las 13 causales con descarte y acumulado."""
    close_after = False
    if db is None:
        db = SessionLocal()
        close_after = True
    try:
        return PilotoRepository.obtener_pareto_causales(db, sede_id=sede_id, bloque=bloque, variedad=variedad)
    finally:
        if close_after:
            db.close()


def obtener_desempeno_por_bloque_y_variedad(
    sede_id: str = "CH",
    db: Optional[Session] = None
) -> Dict[str, Any]:
    """Retorna comparativas de rendimiento por Bloque y por Variedad con alertas de Pureza."""
    close_after = False
    if db is None:
        db = SessionLocal()
        close_after = True
    try:
        df_bloques = PilotoRepository.obtener_desempeno_por_bloque(db, sede_id=sede_id)
        df_variedades = PilotoRepository.obtener_desempeno_por_variedad(db, sede_id=sede_id)
        return {
            "por_bloque": df_bloques,
            "por_variedad": df_variedades
        }
    finally:
        if close_after:
            db.close()


def obtener_perfil_merma_para_ml(
    sede_id: str = "CH",
    db: Optional[Session] = None
) -> Dict[str, Dict[str, float]]:
    """
    Retorna la merma histórica por variedad para inyección de features en el motor predictivo ML.
    Formato: { 'variedad_lower': { 'merma_historica_var_pct': float, 'aprov_bruto_var_pct': float } }
    """
    close_after = False
    if db is None:
        db = SessionLocal()
        close_after = True
    try:
        return PilotoRepository.obtener_perfil_merma_ml(db, sede_id=sede_id)
    finally:
        if close_after:
            db.close()

