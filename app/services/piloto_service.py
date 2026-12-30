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


# ---------------------------------------------------------------------------
# MOV-PIL-01: Gestión Operativa de Ciclos Piloto para App Móvil (/movil)
# ---------------------------------------------------------------------------

def _sync_ciclo_to_historico_curvas(db: Session, ciclo: Any) -> None:
    """Sincroniza fechas fenológicas y Corte 1..15 de un CicloPiloto hacia historico_curvas."""
    if str(getattr(ciclo, "estado", "") or "").strip() != "Terminado":
        return

    from app.models.models import CicloPilotoCorte, CicloPilotoPerdida, HistoricoCurva, Variedad
    from app.services.fenologia_service import limpiar_cache_fenologia

    var_nom = str(getattr(ciclo, "variedad", "") or "").strip()
    if not var_nom:
        return
    var_obj = db.query(Variedad).filter(Variedad.nombre.ilike(var_nom)).first()
    if var_obj is None:
        return

    f_siembra_dt = None
    f_desb_dt = None
    f_ini_dt = None
    for attr, target in [("fecha_siembra", "s"), ("fecha_desbotone", "d"), ("fecha_inicio_produccion", "i")]:
        raw = _parse_date_str(getattr(ciclo, attr, None))
        if raw:
            dt_v = datetime.strptime(raw, "%Y-%m-%d").date()
            if target == "s":
                f_siembra_dt = dt_v
            elif target == "d":
                f_desb_dt = dt_v
            else:
                f_ini_dt = dt_v

    if f_siembra_dt is None:
        return

    hc = (
        db.query(HistoricoCurva)
        .filter(
            HistoricoCurva.variedad_id == var_obj.id,
            HistoricoCurva.fecha_siembra == f_siembra_dt,
            HistoricoCurva.numero_plantas == int(ciclo.numero_plantas or 0),
        )
        .first()
    )
    if hc is None:
        hc = HistoricoCurva(
            variedad_id=var_obj.id,
            variedad_nombre=var_obj.nombre,
            fecha_siembra=f_siembra_dt,
            numero_plantas=int(ciclo.numero_plantas or 0),
        )
        db.add(hc)

    hc.fecha_desbotone = f_desb_dt
    hc.fecha_inicio_produccion = f_ini_dt

    cortes = db.query(CicloPilotoCorte).filter(CicloPilotoCorte.ciclo_id == ciclo.id).all()
    cortes_map = {int(c.numero_corte): float(c.tallos_comerciales or 0.0) for c in cortes}
    for i in range(1, 16):
        setattr(hc, f"corte_{i}", cortes_map.get(i, 0.0))

    perdidas = db.query(CicloPilotoPerdida).filter(CicloPilotoPerdida.ciclo_id == ciclo.id).all()
    for p in perdidas:
        cl = str(p.causal or "").strip().lower()
        if "torc" in cl:
            hc.torcidos = float(p.tallos_perdidos or 0.0)
        elif "3 puntos" in cl or "tres" in cl:
            hc.tres_puntos = float(p.tallos_perdidos or 0.0)
        elif "ramif" in cl:
            hc.ramificado = float(p.tallos_perdidos or 0.0)

    db.flush()
    invalidate_all_sop_caches()
    limpiar_cache_fenologia()


def sincronizar_ciclos_terminados_a_historico_curvas(db: Session, sede_id: Optional[str] = None) -> int:
    """Sincroniza en lote hacia historico_curvas todos los CicloPiloto con estado == 'Terminado'."""
    from app.models.models import CicloPiloto

    q = db.query(CicloPiloto).filter(CicloPiloto.estado == "Terminado")
    if sede_id:
        q = q.filter(CicloPiloto.sede_id == str(sede_id).strip().upper())
    ciclos = q.all()
    sincronizados = 0
    for c in ciclos:
        _sync_ciclo_to_historico_curvas(db, c)
        sincronizados += 1
    if sincronizados > 0:
        db.commit()
    return sincronizados


def _serialize_ciclo_piloto(db: Session, c: Any) -> Dict[str, Any]:
    from app.models.models import CicloPilotoCorte, CicloPilotoPerdida

    cortes = (
        db.query(CicloPilotoCorte)
        .filter(CicloPilotoCorte.ciclo_id == c.id)
        .order_by(CicloPilotoCorte.numero_corte.asc())
        .all()
    )
    perdidas = (
        db.query(CicloPilotoPerdida)
        .filter(CicloPilotoPerdida.ciclo_id == c.id)
        .order_by(CicloPilotoPerdida.causal.asc())
        .all()
    )
    cortes_list = [
        {
            "numero_corte": int(ct.numero_corte),
            "tallos_comerciales": int(ct.tallos_comerciales or 0),
            "fecha_registro": ct.fecha_registro or "",
        }
        for ct in cortes
    ]
    perdidas_list = [
        {
            "causal": str(pd_r.causal),
            "tallos_perdidos": int(pd_r.tallos_perdidos or 0),
        }
        for pd_r in perdidas
    ]
    ultimo_corte = max((ct["numero_corte"] for ct in cortes_list), default=0)
    return {
        "id": int(c.id),
        "sede_id": str(c.sede_id or "CH"),
        "bloque": str(c.bloque or ""),
        "lado": str(c.lado or "A"),
        "cama": int(c.cama or 0),
        "variedad": str(c.variedad or ""),
        "fecha_siembra": str(c.fecha_siembra or ""),
        "numero_plantas": int(c.numero_plantas or 0),
        "densidad_siembra": float(c.densidad_siembra if c.densidad_siembra is not None else 87.0),
        "fecha_desbotone": c.fecha_desbotone or "",
        "fecha_inicio_produccion": c.fecha_inicio_produccion or "",
        "dias_a_desbotone": c.dias_a_desbotone,
        "dias_a_inicio_corte": c.dias_a_inicio_corte,
        "estado": str(c.estado or "Activo"),
        "origen_captura": str(c.origen_captura or "MOVIL_PILOTO"),
        "observaciones": str(getattr(c, "observaciones", None) or ""),
        "ultimo_corte": ultimo_corte,
        "total_cortado": sum(ct["tallos_comerciales"] for ct in cortes_list),
        "total_perdido": sum(p["tallos_perdidos"] for p in perdidas_list),
        "cortes": cortes_list,
        "perdidas": perdidas_list,
    }


def listar_ciclos_piloto_movil(
    db: Session,
    sede_id: str = "CH",
    estado: Optional[str] = "Activo",
    q: str = "",
    origen: str = "",
) -> Dict[str, Any]:
    from app.models.models import CapacidadBloque, CicloPiloto, Variedad
    from app.services.variedad_service import obtener_nombres_variedades_operativas_sede

    sede = (sede_id or "CH").strip().upper()
    if (origen or "").strip().upper() == "PLANO_OFICIAL" and (estado or "").strip() == "Activo":
        asegurar_plano_oficial_semana_actual(db, sede_id=sede)
    query = db.query(CicloPiloto).filter(CicloPiloto.sede_id == sede)
    if estado and estado.strip().lower() != "todos":
        query = query.filter(CicloPiloto.estado == estado.strip())
    if origen and origen.strip():
        query = query.filter(CicloPiloto.origen_captura == origen.strip().upper())

    ciclos_raw = query.order_by(CicloPiloto.id.desc()).limit(250).all()
    q_low = (q or "").strip().lower()
    ciclos_out = []
    for c in ciclos_raw:
        if q_low:
            hay = f"{c.bloque} {c.cama} {c.variedad} {c.lado}".lower()
            if q_low not in hay:
                continue
        ciclos_out.append(_serialize_ciclo_piloto(db, c))
    ciclos_out.sort(key=lambda x: (0 if x.get("origen_captura") == "PLANO_OFICIAL" else 1, str(x.get("bloque") or ""), int(x.get("cama") or 0)))

    bloques = [
        str(b[0]).strip()
        for b in db.query(CapacidadBloque.bloque).filter(CapacidadBloque.bloque != "INV").order_by(CapacidadBloque.bloque.asc()).all()
        if b[0]
    ]
    if not bloques:
        bloques = ["01", "02", "03", "04", "05", "06"]
    variedades = obtener_nombres_variedades_operativas_sede(db, sede)
    productos = sorted({
        str(v[0]).strip()
        for v in db.query(Variedad.flor).filter(Variedad.activo == True).all()
        if v[0]
    }) or ["Pompón"]

    return {
        "ciclos": ciclos_out,
        "bloques": bloques,
        "variedades": variedades,
        "productos": productos,
        "causales": CAUSALES_OFICIALES,
    }


def _validar_fechas_ciclo_piloto(
    fecha_siembra: str,
    fecha_desbotone: Optional[str],
    fecha_inicio: Optional[str],
) -> None:
    if fecha_desbotone and fecha_desbotone < fecha_siembra:
        raise ValueError("La fecha de desbotone no puede ser anterior a la fecha de siembra.")
    if fecha_inicio and fecha_inicio < fecha_siembra:
        raise ValueError("La fecha de inicio de producción no puede ser anterior a la fecha de siembra.")
    if fecha_desbotone and fecha_inicio and fecha_inicio < fecha_desbotone:
        raise ValueError("La fecha de inicio de producción no puede ser anterior a la fecha de desbotone.")


def crear_ciclo_piloto_movil(db: Session, payload: Dict[str, Any], sede_id: str = "CH") -> Dict[str, Any]:
    from app.models.models import CicloPiloto

    sede = (sede_id or "CH").strip().upper()
    bloque = _format_bloque(payload.get("bloque"))
    lado = str(payload.get("lado") or "A").strip().upper()[:5] or "A"
    cama = _safe_int(payload.get("cama"), 0)
    variedad = str(payload.get("variedad") or "").strip()
    fecha_siembra = _parse_date_str(payload.get("fecha_siembra")) or date.today().isoformat()
    numero_plantas = _safe_int(payload.get("numero_plantas"), 0)
    densidad = _safe_float(payload.get("densidad_siembra"), 87.0)
    if densidad <= 0:
        densidad = 87.0

    if not variedad or cama <= 0 or numero_plantas <= 0:
        raise ValueError("Bloque, cama (> 0), variedad y número de plantas (> 0) son requeridos.")

    f_desb = _parse_date_str(payload.get("fecha_desbotone"))
    f_ini = _parse_date_str(payload.get("fecha_inicio_produccion"))
    _validar_fechas_ciclo_piloto(fecha_siembra, f_desb, f_ini)
    d_desb = None
    d_ini = None
    dt_s = datetime.strptime(fecha_siembra, "%Y-%m-%d").date()
    if f_desb:
        d_desb = (datetime.strptime(f_desb, "%Y-%m-%d").date() - dt_s).days
    if f_ini:
        d_ini = (datetime.strptime(f_ini, "%Y-%m-%d").date() - dt_s).days

    ciclo = CicloPiloto(
        sede_id=sede,
        bloque=bloque,
        lado=lado,
        cama=cama,
        variedad=variedad,
        fecha_siembra=fecha_siembra,
        numero_plantas=numero_plantas,
        densidad_siembra=densidad,
        fecha_desbotone=f_desb,
        fecha_inicio_produccion=f_ini,
        dias_a_desbotone=d_desb,
        dias_a_inicio_corte=d_ini,
        estado="Activo",
        origen_captura="MOVIL_PILOTO",
        observaciones=(str(payload.get("observaciones") or "").strip() or None),
    )
    db.add(ciclo)
    db.commit()
    db.refresh(ciclo)
    return _serialize_ciclo_piloto(db, ciclo)


def editar_ciclo_piloto_movil(db: Session, ciclo_id: int, payload: Dict[str, Any], sede_id: str = "CH") -> Optional[Dict[str, Any]]:
    from app.models.models import CicloPiloto

    sede = (sede_id or "CH").strip().upper()
    ciclo = db.query(CicloPiloto).filter(CicloPiloto.id == int(ciclo_id), CicloPiloto.sede_id == sede).first()
    if ciclo is None:
        return None

    if "bloque" in payload and payload["bloque"]:
        ciclo.bloque = _format_bloque(payload["bloque"])
    if "lado" in payload and payload["lado"]:
        ciclo.lado = str(payload["lado"]).strip().upper()[:5]
    if "cama" in payload and _safe_int(payload["cama"], 0) > 0:
        ciclo.cama = _safe_int(payload["cama"], ciclo.cama)
    if "variedad" in payload and str(payload["variedad"] or "").strip():
        ciclo.variedad = str(payload["variedad"]).strip()
    if "fecha_siembra" in payload:
        fs = _parse_date_str(payload["fecha_siembra"])
        if fs:
            ciclo.fecha_siembra = fs
    if "numero_plantas" in payload and _safe_int(payload["numero_plantas"], 0) > 0:
        ciclo.numero_plantas = _safe_int(payload["numero_plantas"], ciclo.numero_plantas)
    if "densidad_siembra" in payload and _safe_float(payload["densidad_siembra"], 0.0) > 0:
        ciclo.densidad_siembra = _safe_float(payload["densidad_siembra"], 87.0)
    if "fecha_desbotone" in payload:
        ciclo.fecha_desbotone = _parse_date_str(payload["fecha_desbotone"])
    if "fecha_inicio_produccion" in payload:
        ciclo.fecha_inicio_produccion = _parse_date_str(payload["fecha_inicio_produccion"])
    if "observaciones" in payload:
        ciclo.observaciones = str(payload.get("observaciones") or "").strip() or None

    _validar_fechas_ciclo_piloto(ciclo.fecha_siembra, ciclo.fecha_desbotone, ciclo.fecha_inicio_produccion)
    dt_s = datetime.strptime(ciclo.fecha_siembra, "%Y-%m-%d").date()
    ciclo.dias_a_desbotone = (datetime.strptime(ciclo.fecha_desbotone, "%Y-%m-%d").date() - dt_s).days if ciclo.fecha_desbotone else None
    ciclo.dias_a_inicio_corte = (datetime.strptime(ciclo.fecha_inicio_produccion, "%Y-%m-%d").date() - dt_s).days if ciclo.fecha_inicio_produccion else None

    db.commit()
    db.refresh(ciclo)
    return _serialize_ciclo_piloto(db, ciclo)


def finalizar_ciclo_piloto_movil(db: Session, ciclo_id: int, sede_id: str = "CH") -> Optional[Dict[str, Any]]:
    from app.models.models import CicloPiloto

    sede = (sede_id or "CH").strip().upper()
    ciclo = db.query(CicloPiloto).filter(CicloPiloto.id == int(ciclo_id), CicloPiloto.sede_id == sede).first()
    if ciclo is None:
        return None
    ciclo.estado = "Terminado"
    db.commit()
    db.refresh(ciclo)
    return _serialize_ciclo_piloto(db, ciclo)


def eliminar_ciclo_piloto_movil(db: Session, ciclo_id: int, sede_id: str = "CH") -> bool:
    from app.models.models import CicloPiloto

    sede = (sede_id or "CH").strip().upper()
    ciclo = db.query(CicloPiloto).filter(CicloPiloto.id == int(ciclo_id), CicloPiloto.sede_id == sede).first()
    if ciclo is None:
        return False
    db.delete(ciclo)
    db.commit()
    return True


def registrar_corte_ciclo_movil(db: Session, ciclo_id: int, payload: Dict[str, Any], sede_id: str = "CH") -> Optional[Dict[str, Any]]:
    from app.models.models import CicloPiloto, CicloPilotoCorte

    sede = (sede_id or "CH").strip().upper()
    ciclo = db.query(CicloPiloto).filter(CicloPiloto.id == int(ciclo_id), CicloPiloto.sede_id == sede).first()
    if ciclo is None:
        return None

    num_corte = _safe_int(payload.get("numero_corte"), 0)
    if num_corte < 1 or num_corte > 15:
        raise ValueError("El número de corte debe estar entre 1 y 15.")

    conteos = payload.get("conteos")
    if isinstance(conteos, list) and conteos:
        tot = sum(
            max(0, _safe_int(row.get("valdes"), 0))
            * max(0, _safe_int(row.get("ramos"), 0))
            * max(0, _safe_int(row.get("tallos"), 0))
            for row in conteos
            if isinstance(row, dict)
        )
    else:
        tot = _safe_int(payload.get("total_corte"), 0)
    if tot <= 0:
        raise ValueError("El total del corte debe ser mayor que 0.")

    existing = (
        db.query(CicloPilotoCorte)
        .filter(CicloPilotoCorte.ciclo_id == ciclo.id, CicloPilotoCorte.numero_corte == num_corte)
        .first()
    )
    if existing is not None:
        raise ValueError(f"El Corte {num_corte} ya fue registrado para este ciclo.")

    fecha_registro = _parse_date_str(payload.get("fecha_registro")) or date.today().isoformat()
    if ciclo.fecha_siembra and fecha_registro < ciclo.fecha_siembra:
        raise ValueError("La fecha del corte no puede ser anterior a la fecha de siembra.")
    auto_filled_inicio = False
    if num_corte == 1 and not _parse_date_str(ciclo.fecha_inicio_produccion):
        _validar_fechas_ciclo_piloto(ciclo.fecha_siembra, ciclo.fecha_desbotone, fecha_registro)
        ciclo.fecha_inicio_produccion = fecha_registro
        if ciclo.fecha_siembra:
            ciclo.dias_a_inicio_corte = (
                datetime.strptime(fecha_registro, "%Y-%m-%d").date()
                - datetime.strptime(ciclo.fecha_siembra, "%Y-%m-%d").date()
            ).days
        auto_filled_inicio = True

    db.add(CicloPilotoCorte(
        ciclo_id=ciclo.id,
        numero_corte=num_corte,
        tallos_comerciales=tot,
        fecha_registro=fecha_registro,
    ))
    db.commit()
    return _serialize_ciclo_piloto(db, ciclo)


def _calcular_densidad_cama_piloto(
    db: Session,
    sede: str,
    bloque: str,
    lado: str,
    cama: int,
    plantas: int,
    area_override: Any = None,
) -> float:
    from app.models.config_models import SedeConfig
    from app.models.models import Ubicacion

    if int(plantas or 0) <= 0:
        return 87.0
    area_m2 = _safe_float(area_override, 0.0)
    if area_m2 <= 0:
        ub = (
            db.query(Ubicacion)
            .filter(
                Ubicacion.sede == sede,
                Ubicacion.bloque == bloque,
                Ubicacion.lado == lado,
                Ubicacion.cama == str(cama),
            )
            .first()
        )
        if ub is None:
            ub = (
                db.query(Ubicacion)
                .filter(
                    Ubicacion.sede == sede,
                    Ubicacion.bloque == bloque,
                    Ubicacion.cama == str(cama),
                )
                .first()
            )
        if ub is not None and float(ub.area_m2 or 0.0) > 0:
            area_m2 = float(ub.area_m2)
    if area_m2 <= 0:
        sc = db.query(SedeConfig).filter(SedeConfig.codigo == sede).first()
        if sc is not None and float(getattr(sc, "area_neta_cama_m2", 0.0) or 0.0) > 0:
            area_m2 = float(sc.area_neta_cama_m2)
    if area_m2 <= 0:
        area_m2 = 36.0
    return round(float(plantas) / area_m2, 1)


def publicar_plano_piloto_a_movil(
    db: Session,
    items: list[Dict[str, Any]],
    sede_id: str = "CH",
) -> Dict[str, Any]:
    """Publica las camas seleccionadas del Plano Oficial de Camas Piloto hacia ciclos_piloto para /movil."""
    from app.models.models import CicloPiloto, CicloPilotoCorte, CicloPilotoPerdida

    sede = (sede_id or "CH").strip().upper()
    creados = 0
    omitidos = 0
    claves_nuevas: set[tuple[str, str, int]] = set()
    for it in items or []:
        bloque = _format_bloque(it.get("bloque"))
        lado = str(it.get("lado") or "A").strip().upper()[:5] or "A"
        cama = _safe_int(it.get("cama"), 0)
        variedad = str(it.get("variedad") or "").strip()
        f_siembra = _parse_date_str(it.get("fecha_siembra")) or date.today().isoformat()
        plantas = max(1, _safe_int(it.get("plantas"), 1000))
        if not variedad or cama <= 0:
            continue
        try:
            if (date.today() - datetime.strptime(f_siembra, "%Y-%m-%d").date()).days < 28:
                continue
        except Exception:
            pass
        claves_nuevas.add((bloque, lado, cama))
        existe = (
            db.query(CicloPiloto)
            .filter(
                CicloPiloto.sede_id == sede,
                CicloPiloto.bloque == bloque,
                CicloPiloto.cama == cama,
                CicloPiloto.lado == lado,
                CicloPiloto.estado == "Activo",
            )
            .first()
        )
        if existe is not None:
            omitidos += 1
            continue
        densidad_real = _calcular_densidad_cama_piloto(
            db,
            sede=sede,
            bloque=bloque,
            lado=lado,
            cama=cama,
            plantas=plantas,
            area_override=it.get("area_m2") or it.get("area_neta_m2"),
        )
        db.add(CicloPiloto(
            sede_id=sede,
            bloque=bloque,
            lado=lado,
            cama=cama,
            variedad=variedad,
            fecha_siembra=f_siembra,
            numero_plantas=plantas,
            densidad_siembra=densidad_real,
            estado="Activo",
            origen_captura="PLANO_OFICIAL",
        ))
        creados += 1

    # Depurar ciclos PLANO_OFICIAL anteriores sin capturas que ya no están en el plano vigente
    prev_oficiales = (
        db.query(CicloPiloto)
        .filter(
            CicloPiloto.sede_id == sede,
            CicloPiloto.estado == "Activo",
            CicloPiloto.origen_captura == "PLANO_OFICIAL",
        )
        .all()
    )
    for prev in prev_oficiales:
        clave = (_format_bloque(prev.bloque), str(prev.lado or "A").strip().upper()[:5] or "A", _safe_int(prev.cama, 0))
        if clave in claves_nuevas:
            continue
        if _parse_date_str(prev.fecha_desbotone) or _parse_date_str(prev.fecha_inicio_produccion):
            continue
        has_cap = (
            db.query(CicloPilotoCorte).filter(CicloPilotoCorte.ciclo_id == prev.id).count() > 0
            or db.query(CicloPilotoPerdida).filter(CicloPilotoPerdida.ciclo_id == prev.id).count() > 0
        )
        if not has_cap:
            db.delete(prev)

    db.commit()
    total_oficial = (
        db.query(CicloPiloto)
        .filter(CicloPiloto.sede_id == sede, CicloPiloto.estado == "Activo", CicloPiloto.origen_captura == "PLANO_OFICIAL")
        .count()
    )
    return {"ok": True, "creados": creados, "omitidos": omitidos, "total_oficial_activos": total_oficial}


def auto_cerrar_ciclos_piloto_vencidos(
    db: Session,
    sede_id: str = "CH",
    dias_post_inicio: int = 28,
) -> int:
    """
    Cierra automáticamente (estado='Terminado') los ciclos PLANO_OFICIAL que:
    1) Superaron >= 28 días desde fecha_inicio_produccion, o
    2) Cuya siembra física en esa ubicación ya fue marcada TERMINADO/ERRADICADA.
    """
    from app.models.models import CicloPiloto, EstadoSiembra, Siembra, Ubicacion

    sede = (sede_id or "CH").strip().upper()
    hoy = date.today()
    activos = (
        db.query(CicloPiloto)
        .filter(
            CicloPiloto.sede_id == sede,
            CicloPiloto.estado == "Activo",
            CicloPiloto.origen_captura == "PLANO_OFICIAL",
        )
        .all()
    )
    cerrados = 0
    for c in activos:
        f_s_str = _parse_date_str(c.fecha_siembra)
        if f_s_str and not _parse_date_str(c.fecha_desbotone) and not _parse_date_str(c.fecha_inicio_produccion):
            try:
                if (hoy - datetime.strptime(f_s_str, "%Y-%m-%d").date()).days < 28:
                    from app.models.models import CicloPilotoCorte, CicloPilotoPerdida
                    has_cap = (
                        db.query(CicloPilotoCorte).filter(CicloPilotoCorte.ciclo_id == c.id).count() > 0
                        or db.query(CicloPilotoPerdida).filter(CicloPilotoPerdida.ciclo_id == c.id).count() > 0
                    )
                    if not has_cap:
                        db.delete(c)
                        cerrados += 1
                        continue
            except Exception:
                pass
        debe_cerrar = False
        f_ini_s = _parse_date_str(c.fecha_inicio_produccion)
        if f_ini_s:
            try:
                if (hoy - datetime.strptime(f_ini_s, "%Y-%m-%d").date()).days >= dias_post_inicio:
                    debe_cerrar = True
            except Exception:
                pass

        if not debe_cerrar:
            ubis = (
                db.query(Ubicacion.id)
                .filter(
                    Ubicacion.bloque == str(c.bloque),
                    Ubicacion.lado == str(c.lado),
                )
                .all()
            )
            ubi_ids = [u[0] for u in ubis]
            if ubi_ids:
                siembras_loc = db.query(Siembra).filter(Siembra.ubicacion_id.in_(ubi_ids)).all()
                if siembras_loc:
                    tiene_activa = any(s.estado == EstadoSiembra.EN_PRODUCCION for s in siembras_loc)
                    if not tiene_activa:
                        debe_cerrar = True

        if debe_cerrar:
            c.estado = "Terminado"
            cerrados += 1

    if cerrados > 0:
        db.commit()
    return cerrados


def obtener_cumplimiento_plano_piloto(db: Session, sede_id: str = "CH") -> Dict[str, Any]:
    """Calcula el semáforo de cumplimiento de captura sobre ciclos activos del Plano Oficial."""
    from app.models.models import CicloPiloto, CicloPilotoCorte

    sede = (sede_id or "CH").strip().upper()
    activos = (
        db.query(CicloPiloto)
        .filter(
            CicloPiloto.sede_id == sede,
            CicloPiloto.estado == "Activo",
            CicloPiloto.origen_captura == "PLANO_OFICIAL",
        )
        .all()
    )
    asignadas = len(activos)
    if asignadas == 0:
        return {
            "asignadas": 0,
            "capturadas": 0,
            "con_desbotone": 0,
            "con_inicio": 0,
            "con_cortes": 0,
            "con_novedades": 0,
            "cumplimiento_pct": 0.0,
        }

    ids = [c.id for c in activos]
    cortes_ids = {
        r[0]
        for r in db.query(CicloPilotoCorte.ciclo_id)
        .filter(CicloPilotoCorte.ciclo_id.in_(ids))
        .distinct()
        .all()
    }
    con_desb = sum(1 for c in activos if bool(_parse_date_str(c.fecha_desbotone)))
    con_ini = sum(1 for c in activos if bool(_parse_date_str(c.fecha_inicio_produccion)))
    con_cor = sum(1 for c in activos if c.id in cortes_ids)
    con_nov = sum(1 for c in activos if bool(str(getattr(c, "observaciones", None) or "").strip()))
    capturadas = sum(
        1 for c in activos
        if bool(_parse_date_str(c.fecha_desbotone)) or bool(_parse_date_str(c.fecha_inicio_produccion)) or (c.id in cortes_ids)
    )
    return {
        "asignadas": asignadas,
        "capturadas": capturadas,
        "con_desbotone": con_desb,
        "con_inicio": con_ini,
        "con_cortes": con_cor,
        "con_novedades": con_nov,
        "cumplimiento_pct": round(capturadas * 100.0 / asignadas, 1),
    }


def asegurar_plano_oficial_semana_actual(db: Session, sede_id: str = "CH") -> Dict[str, Any]:
    """
    Auto-cierra ciclos vencidos (>=28 días post-inicio o erradicados) y, si la semana ISO
    actual aún no tiene Plano Oficial publicado, genera y publica automáticamente
    respetando los topes configurados.
    """
    from datetime import timedelta
    from app.models.config_models import OperacionGobernanzaConfig
    from app.models.models import CicloPiloto
    from api.routers.m01_m03_router import _generar_plano_camas_piloto

    sede = (sede_id or "CH").strip().upper()
    cerrados = auto_cerrar_ciclos_piloto_vencidos(db, sede_id=sede)

    hoy = date.today()
    lunes_sem = datetime.combine(hoy - timedelta(days=hoy.weekday()), datetime.min.time())
    ya_publicado_sem = (
        db.query(CicloPiloto)
        .filter(
            CicloPiloto.sede_id == sede,
            CicloPiloto.origen_captura == "PLANO_OFICIAL",
            CicloPiloto.fecha_carga >= lunes_sem,
        )
        .count()
    )
    if ya_publicado_sem > 0:
        return {"cerrados": cerrados, "creados": 0, "auto_publicado": False}

    gob = db.query(OperacionGobernanzaConfig).first()
    max_act = int(getattr(gob, "piloto_max_camas_activas", None) or 30)
    activos_hoy = (
        db.query(CicloPiloto)
        .filter(CicloPiloto.sede_id == sede, CicloPiloto.estado == "Activo", CicloPiloto.origen_captura == "PLANO_OFICIAL")
        .count()
    )
    cupo_disp = max(0, max_act - activos_hoy)
    if cupo_disp <= 0:
        return {"cerrados": cerrados, "creados": 0, "auto_publicado": False}

    plano = _generar_plano_camas_piloto(db)
    items = (plano.get("items") or [])[:cupo_disp]
    pub = publicar_plano_piloto_a_movil(db, items=items, sede_id=sede)
    return {"cerrados": cerrados, "creados": pub.get("creados", 0), "auto_publicado": True}


def registrar_perdida_ciclo_movil(db: Session, ciclo_id: int, payload: Dict[str, Any], sede_id: str = "CH") -> Optional[Dict[str, Any]]:
    from app.models.models import CicloPiloto, CicloPilotoPerdida

    sede = (sede_id or "CH").strip().upper()
    ciclo = db.query(CicloPiloto).filter(CicloPiloto.id == int(ciclo_id), CicloPiloto.sede_id == sede).first()
    if ciclo is None:
        return None

    causal = str(payload.get("causal") or "").strip()
    cantidad = _safe_int(payload.get("cantidad"), 0)
    if not causal or cantidad <= 0:
        raise ValueError("Causa y cantidad (> 0) son requeridas.")

    row = (
        db.query(CicloPilotoPerdida)
        .filter(CicloPilotoPerdida.ciclo_id == ciclo.id, CicloPilotoPerdida.causal == causal)
        .first()
    )
    if row is None:
        db.add(CicloPilotoPerdida(ciclo_id=ciclo.id, causal=causal, tallos_perdidos=cantidad))
    else:
        row.tallos_perdidos = int(row.tallos_perdidos or 0) + cantidad
    db.commit()
    return _serialize_ciclo_piloto(db, ciclo)


def _calcular_densidad_cama_piloto(
    db: Session,
    sede: str,
    bloque: str,
    lado: str,
    cama: int,
    plantas: int,
    area_override: Any = None,
) -> float:
    from app.models.config_models import SedeConfig
    from app.models.models import Ubicacion

    if int(plantas or 0) <= 0:
        return 87.0
    area_m2 = _safe_float(area_override, 0.0)
    if area_m2 <= 0:
        ub = (
            db.query(Ubicacion)
            .filter(
                Ubicacion.sede == sede,
                Ubicacion.bloque == bloque,
                Ubicacion.lado == lado,
                Ubicacion.cama == str(cama),
            )
            .first()
        )
        if ub is None:
            ub = (
                db.query(Ubicacion)
                .filter(
                    Ubicacion.sede == sede,
                    Ubicacion.bloque == bloque,
                    Ubicacion.cama == str(cama),
                )
                .first()
            )
        if ub is not None and float(ub.area_m2 or 0.0) > 0:
            area_m2 = float(ub.area_m2)
    if area_m2 <= 0:
        sc = db.query(SedeConfig).filter(SedeConfig.codigo == sede).first()
        if sc is not None and float(getattr(sc, "area_neta_cama_m2", 0.0) or 0.0) > 0:
            area_m2 = float(sc.area_neta_cama_m2)
    if area_m2 <= 0:
        area_m2 = 36.0
    return round(float(plantas) / area_m2, 1)


def publicar_plano_piloto_a_movil(
    db: Session,
    items: list[Dict[str, Any]],
    sede_id: str = "CH",
) -> Dict[str, Any]:
    """Publica las camas seleccionadas del Plano Oficial de Camas Piloto hacia ciclos_piloto para /movil."""
    from app.models.models import CicloPiloto, CicloPilotoCorte, CicloPilotoPerdida

    sede = (sede_id or "CH").strip().upper()
    creados = 0
    omitidos = 0
    claves_nuevas: set[tuple[str, str, int]] = set()
    for it in items or []:
        bloque = _format_bloque(it.get("bloque"))
        lado = str(it.get("lado") or "A").strip().upper()[:5] or "A"
        cama = _safe_int(it.get("cama"), 0)
        variedad = str(it.get("variedad") or "").strip()
        f_siembra = _parse_date_str(it.get("fecha_siembra")) or date.today().isoformat()
        plantas = max(1, _safe_int(it.get("plantas"), 1000))
        if not variedad or cama <= 0:
            continue
        try:
            if (date.today() - datetime.strptime(f_siembra, "%Y-%m-%d").date()).days < 28:
                continue
        except Exception:
            pass
        claves_nuevas.add((bloque, lado, cama))
        existe = (
            db.query(CicloPiloto)
            .filter(
                CicloPiloto.sede_id == sede,
                CicloPiloto.bloque == bloque,
                CicloPiloto.cama == cama,
                CicloPiloto.lado == lado,
                CicloPiloto.estado == "Activo",
            )
            .first()
        )
        if existe is not None:
            omitidos += 1
            continue
        densidad_real = _calcular_densidad_cama_piloto(
            db,
            sede=sede,
            bloque=bloque,
            lado=lado,
            cama=cama,
            plantas=plantas,
            area_override=it.get("area_m2") or it.get("area_neta_m2"),
        )
        db.add(CicloPiloto(
            sede_id=sede,
            bloque=bloque,
            lado=lado,
            cama=cama,
            variedad=variedad,
            fecha_siembra=f_siembra,
            numero_plantas=plantas,
            densidad_siembra=densidad_real,
            estado="Activo",
            origen_captura="PLANO_OFICIAL",
        ))
        creados += 1

    # Depurar ciclos PLANO_OFICIAL anteriores sin capturas que ya no están en el plano vigente
    prev_oficiales = (
        db.query(CicloPiloto)
        .filter(
            CicloPiloto.sede_id == sede,
            CicloPiloto.estado == "Activo",
            CicloPiloto.origen_captura == "PLANO_OFICIAL",
        )
        .all()
    )
    for prev in prev_oficiales:
        clave = (_format_bloque(prev.bloque), str(prev.lado or "A").strip().upper()[:5] or "A", _safe_int(prev.cama, 0))
        if clave in claves_nuevas:
            continue
        if _parse_date_str(prev.fecha_desbotone) or _parse_date_str(prev.fecha_inicio_produccion):
            continue
        has_cap = (
            db.query(CicloPilotoCorte).filter(CicloPilotoCorte.ciclo_id == prev.id).count() > 0
            or db.query(CicloPilotoPerdida).filter(CicloPilotoPerdida.ciclo_id == prev.id).count() > 0
        )
        if not has_cap:
            db.delete(prev)

    db.commit()
    total_oficial = (
        db.query(CicloPiloto)
        .filter(CicloPiloto.sede_id == sede, CicloPiloto.estado == "Activo", CicloPiloto.origen_captura == "PLANO_OFICIAL")
        .count()
    )
    return {"ok": True, "creados": creados, "omitidos": omitidos, "total_oficial_activos": total_oficial}


def auto_cerrar_ciclos_piloto_vencidos(
    db: Session,
    sede_id: str = "CH",
    dias_post_inicio: int = 28,
) -> int:
    """
    Cierra automáticamente (estado='Terminado') los ciclos PLANO_OFICIAL que:
    1) Superaron >= 28 días desde fecha_inicio_produccion, o
    2) Cuya siembra física en esa ubicación ya fue marcada TERMINADO/ERRADICADA.
    """
    from app.models.models import CicloPiloto, EstadoSiembra, Siembra, Ubicacion

    sede = (sede_id or "CH").strip().upper()
    hoy = date.today()
    activos = (
        db.query(CicloPiloto)
        .filter(
            CicloPiloto.sede_id == sede,
            CicloPiloto.estado == "Activo",
            CicloPiloto.origen_captura == "PLANO_OFICIAL",
        )
        .all()
    )
    cerrados = 0
    for c in activos:
        f_s_str = _parse_date_str(c.fecha_siembra)
        if f_s_str and not _parse_date_str(c.fecha_desbotone) and not _parse_date_str(c.fecha_inicio_produccion):
            try:
                if (hoy - datetime.strptime(f_s_str, "%Y-%m-%d").date()).days < 28:
                    from app.models.models import CicloPilotoCorte, CicloPilotoPerdida
                    has_cap = (
                        db.query(CicloPilotoCorte).filter(CicloPilotoCorte.ciclo_id == c.id).count() > 0
                        or db.query(CicloPilotoPerdida).filter(CicloPilotoPerdida.ciclo_id == c.id).count() > 0
                    )
                    if not has_cap:
                        db.delete(c)
                        cerrados += 1
                        continue
            except Exception:
                pass
        debe_cerrar = False
        f_ini_s = _parse_date_str(c.fecha_inicio_produccion)
        if f_ini_s:
            try:
                if (hoy - datetime.strptime(f_ini_s, "%Y-%m-%d").date()).days >= dias_post_inicio:
                    debe_cerrar = True
            except Exception:
                pass

        if not debe_cerrar:
            ubis = (
                db.query(Ubicacion.id)
                .filter(
                    Ubicacion.bloque == str(c.bloque),
                    Ubicacion.lado == str(c.lado),
                )
                .all()
            )
            ubi_ids = [u[0] for u in ubis]
            if ubi_ids:
                siembras_loc = db.query(Siembra).filter(Siembra.ubicacion_id.in_(ubi_ids)).all()
                if siembras_loc:
                    tiene_activa = any(s.estado == EstadoSiembra.EN_PRODUCCION for s in siembras_loc)
                    if not tiene_activa:
                        debe_cerrar = True

        if debe_cerrar:
            c.estado = "Terminado"
            cerrados += 1

    if cerrados > 0:
        db.commit()
    return cerrados


def obtener_cumplimiento_plano_piloto(db: Session, sede_id: str = "CH") -> Dict[str, Any]:
    """Calcula el semáforo de cumplimiento de captura sobre ciclos activos del Plano Oficial."""
    from app.models.models import CicloPiloto, CicloPilotoCorte

    sede = (sede_id or "CH").strip().upper()
    activos = (
        db.query(CicloPiloto)
        .filter(
            CicloPiloto.sede_id == sede,
            CicloPiloto.estado == "Activo",
            CicloPiloto.origen_captura == "PLANO_OFICIAL",
        )
        .all()
    )
    asignadas = len(activos)
    if asignadas == 0:
        return {
            "asignadas": 0,
            "capturadas": 0,
            "con_desbotone": 0,
            "con_inicio": 0,
            "con_cortes": 0,
            "con_novedades": 0,
            "cumplimiento_pct": 0.0,
        }

    ids = [c.id for c in activos]
    cortes_ids = {
        r[0]
        for r in db.query(CicloPilotoCorte.ciclo_id)
        .filter(CicloPilotoCorte.ciclo_id.in_(ids))
        .distinct()
        .all()
    }
    con_desb = sum(1 for c in activos if bool(_parse_date_str(c.fecha_desbotone)))
    con_ini = sum(1 for c in activos if bool(_parse_date_str(c.fecha_inicio_produccion)))
    con_cor = sum(1 for c in activos if c.id in cortes_ids)
    con_nov = sum(1 for c in activos if bool(str(getattr(c, "observaciones", None) or "").strip()))
    capturadas = sum(
        1 for c in activos
        if bool(_parse_date_str(c.fecha_desbotone)) or bool(_parse_date_str(c.fecha_inicio_produccion)) or (c.id in cortes_ids)
    )
    return {
        "asignadas": asignadas,
        "capturadas": capturadas,
        "con_desbotone": con_desb,
        "con_inicio": con_ini,
        "con_cortes": con_cor,
        "con_novedades": con_nov,
        "cumplimiento_pct": round(capturadas * 100.0 / asignadas, 1),
    }


def asegurar_plano_oficial_semana_actual(db: Session, sede_id: str = "CH") -> Dict[str, Any]:
    """
    Auto-cierra ciclos vencidos (>=28 días post-inicio o erradicados) y, si la semana ISO
    actual aún no tiene Plano Oficial publicado, genera y publica automáticamente
    respetando los topes configurados.
    """
    from datetime import timedelta
    from app.models.config_models import OperacionGobernanzaConfig
    from app.models.models import CicloPiloto
    from api.routers.m01_m03_router import _generar_plano_camas_piloto

    sede = (sede_id or "CH").strip().upper()
    cerrados = auto_cerrar_ciclos_piloto_vencidos(db, sede_id=sede)

    hoy = date.today()
    lunes_sem = datetime.combine(hoy - timedelta(days=hoy.weekday()), datetime.min.time())
    ya_publicado_sem = (
        db.query(CicloPiloto)
        .filter(
            CicloPiloto.sede_id == sede,
            CicloPiloto.origen_captura == "PLANO_OFICIAL",
            CicloPiloto.fecha_carga >= lunes_sem,
        )
        .count()
    )
    if ya_publicado_sem > 0:
        return {"cerrados": cerrados, "creados": 0, "auto_publicado": False}

    gob = db.query(OperacionGobernanzaConfig).first()
    max_act = int(getattr(gob, "piloto_max_camas_activas", None) or 30)
    activos_hoy = (
        db.query(CicloPiloto)
        .filter(CicloPiloto.sede_id == sede, CicloPiloto.estado == "Activo", CicloPiloto.origen_captura == "PLANO_OFICIAL")
        .count()
    )
    cupo_disp = max(0, max_act - activos_hoy)
    if cupo_disp <= 0:
        return {"cerrados": cerrados, "creados": 0, "auto_publicado": False}

    plano = _generar_plano_camas_piloto(db)
    items = (plano.get("items") or [])[:cupo_disp]
    pub = publicar_plano_piloto_a_movil(db, items=items, sede_id=sede)
    return {"cerrados": cerrados, "creados": pub.get("creados", 0), "auto_publicado": True}


def eliminar_perdida_ciclo_movil(db: Session, ciclo_id: int, causal: str, sede_id: str = "CH") -> Optional[Dict[str, Any]]:
    from app.models.models import CicloPiloto, CicloPilotoPerdida

    sede = (sede_id or "CH").strip().upper()
    ciclo = db.query(CicloPiloto).filter(CicloPiloto.id == int(ciclo_id), CicloPiloto.sede_id == sede).first()
    if ciclo is None:
        return None
    db.query(CicloPilotoPerdida).filter(
        CicloPilotoPerdida.ciclo_id == ciclo.id,
        CicloPilotoPerdida.causal == str(causal or "").strip(),
    ).delete()
    db.commit()
    return _serialize_ciclo_piloto(db, ciclo)


def _calcular_densidad_cama_piloto(
    db: Session,
    sede: str,
    bloque: str,
    lado: str,
    cama: int,
    plantas: int,
    area_override: Any = None,
) -> float:
    from app.models.config_models import SedeConfig
    from app.models.models import Ubicacion

    if int(plantas or 0) <= 0:
        return 87.0
    area_m2 = _safe_float(area_override, 0.0)
    if area_m2 <= 0:
        ub = (
            db.query(Ubicacion)
            .filter(
                Ubicacion.sede == sede,
                Ubicacion.bloque == bloque,
                Ubicacion.lado == lado,
                Ubicacion.cama == str(cama),
            )
            .first()
        )
        if ub is None:
            ub = (
                db.query(Ubicacion)
                .filter(
                    Ubicacion.sede == sede,
                    Ubicacion.bloque == bloque,
                    Ubicacion.cama == str(cama),
                )
                .first()
            )
        if ub is not None and float(ub.area_m2 or 0.0) > 0:
            area_m2 = float(ub.area_m2)
    if area_m2 <= 0:
        sc = db.query(SedeConfig).filter(SedeConfig.codigo == sede).first()
        if sc is not None and float(getattr(sc, "area_neta_cama_m2", 0.0) or 0.0) > 0:
            area_m2 = float(sc.area_neta_cama_m2)
    if area_m2 <= 0:
        area_m2 = 36.0
    return round(float(plantas) / area_m2, 1)


def publicar_plano_piloto_a_movil(
    db: Session,
    items: list[Dict[str, Any]],
    sede_id: str = "CH",
) -> Dict[str, Any]:
    """Publica las camas seleccionadas del Plano Oficial de Camas Piloto hacia ciclos_piloto para /movil."""
    from app.models.models import CicloPiloto, CicloPilotoCorte, CicloPilotoPerdida

    sede = (sede_id or "CH").strip().upper()
    creados = 0
    omitidos = 0
    claves_nuevas: set[tuple[str, str, int]] = set()
    for it in items or []:
        bloque = _format_bloque(it.get("bloque"))
        lado = str(it.get("lado") or "A").strip().upper()[:5] or "A"
        cama = _safe_int(it.get("cama"), 0)
        variedad = str(it.get("variedad") or "").strip()
        f_siembra = _parse_date_str(it.get("fecha_siembra")) or date.today().isoformat()
        plantas = max(1, _safe_int(it.get("plantas"), 1000))
        if not variedad or cama <= 0:
            continue
        try:
            if (date.today() - datetime.strptime(f_siembra, "%Y-%m-%d").date()).days < 28:
                continue
        except Exception:
            pass
        claves_nuevas.add((bloque, lado, cama))
        existe = (
            db.query(CicloPiloto)
            .filter(
                CicloPiloto.sede_id == sede,
                CicloPiloto.bloque == bloque,
                CicloPiloto.cama == cama,
                CicloPiloto.lado == lado,
                CicloPiloto.estado == "Activo",
            )
            .first()
        )
        if existe is not None:
            omitidos += 1
            continue
        densidad_real = _calcular_densidad_cama_piloto(
            db,
            sede=sede,
            bloque=bloque,
            lado=lado,
            cama=cama,
            plantas=plantas,
            area_override=it.get("area_m2") or it.get("area_neta_m2"),
        )
        db.add(CicloPiloto(
            sede_id=sede,
            bloque=bloque,
            lado=lado,
            cama=cama,
            variedad=variedad,
            fecha_siembra=f_siembra,
            numero_plantas=plantas,
            densidad_siembra=densidad_real,
            estado="Activo",
            origen_captura="PLANO_OFICIAL",
        ))
        creados += 1

    # Depurar ciclos PLANO_OFICIAL anteriores sin capturas que ya no están en el plano vigente
    prev_oficiales = (
        db.query(CicloPiloto)
        .filter(
            CicloPiloto.sede_id == sede,
            CicloPiloto.estado == "Activo",
            CicloPiloto.origen_captura == "PLANO_OFICIAL",
        )
        .all()
    )
    for prev in prev_oficiales:
        clave = (_format_bloque(prev.bloque), str(prev.lado or "A").strip().upper()[:5] or "A", _safe_int(prev.cama, 0))
        if clave in claves_nuevas:
            continue
        if _parse_date_str(prev.fecha_desbotone) or _parse_date_str(prev.fecha_inicio_produccion):
            continue
        has_cap = (
            db.query(CicloPilotoCorte).filter(CicloPilotoCorte.ciclo_id == prev.id).count() > 0
            or db.query(CicloPilotoPerdida).filter(CicloPilotoPerdida.ciclo_id == prev.id).count() > 0
        )
        if not has_cap:
            db.delete(prev)

    db.commit()
    total_oficial = (
        db.query(CicloPiloto)
        .filter(CicloPiloto.sede_id == sede, CicloPiloto.estado == "Activo", CicloPiloto.origen_captura == "PLANO_OFICIAL")
        .count()
    )
    return {"ok": True, "creados": creados, "omitidos": omitidos, "total_oficial_activos": total_oficial}


def auto_cerrar_ciclos_piloto_vencidos(
    db: Session,
    sede_id: str = "CH",
    dias_post_inicio: int = 28,
) -> int:
    """
    Cierra automáticamente (estado='Terminado') los ciclos PLANO_OFICIAL que:
    1) Superaron >= 28 días desde fecha_inicio_produccion, o
    2) Cuya siembra física en esa ubicación ya fue marcada TERMINADO/ERRADICADA.
    """
    from app.models.models import CicloPiloto, EstadoSiembra, Siembra, Ubicacion

    sede = (sede_id or "CH").strip().upper()
    hoy = date.today()
    activos = (
        db.query(CicloPiloto)
        .filter(
            CicloPiloto.sede_id == sede,
            CicloPiloto.estado == "Activo",
            CicloPiloto.origen_captura == "PLANO_OFICIAL",
        )
        .all()
    )
    cerrados = 0
    for c in activos:
        f_s_str = _parse_date_str(c.fecha_siembra)
        if f_s_str and not _parse_date_str(c.fecha_desbotone) and not _parse_date_str(c.fecha_inicio_produccion):
            try:
                if (hoy - datetime.strptime(f_s_str, "%Y-%m-%d").date()).days < 28:
                    from app.models.models import CicloPilotoCorte, CicloPilotoPerdida
                    has_cap = (
                        db.query(CicloPilotoCorte).filter(CicloPilotoCorte.ciclo_id == c.id).count() > 0
                        or db.query(CicloPilotoPerdida).filter(CicloPilotoPerdida.ciclo_id == c.id).count() > 0
                    )
                    if not has_cap:
                        db.delete(c)
                        cerrados += 1
                        continue
            except Exception:
                pass
        debe_cerrar = False
        f_ini_s = _parse_date_str(c.fecha_inicio_produccion)
        if f_ini_s:
            try:
                if (hoy - datetime.strptime(f_ini_s, "%Y-%m-%d").date()).days >= dias_post_inicio:
                    debe_cerrar = True
            except Exception:
                pass

        if not debe_cerrar:
            ubis = (
                db.query(Ubicacion.id)
                .filter(
                    Ubicacion.bloque == str(c.bloque),
                    Ubicacion.lado == str(c.lado),
                )
                .all()
            )
            ubi_ids = [u[0] for u in ubis]
            if ubi_ids:
                siembras_loc = db.query(Siembra).filter(Siembra.ubicacion_id.in_(ubi_ids)).all()
                if siembras_loc:
                    tiene_activa = any(s.estado == EstadoSiembra.EN_PRODUCCION for s in siembras_loc)
                    if not tiene_activa:
                        debe_cerrar = True

        if debe_cerrar:
            c.estado = "Terminado"
            cerrados += 1

    if cerrados > 0:
        db.commit()
    return cerrados


def obtener_cumplimiento_plano_piloto(db: Session, sede_id: str = "CH") -> Dict[str, Any]:
    """Calcula el semáforo de cumplimiento de captura sobre ciclos activos del Plano Oficial."""
    from app.models.models import CicloPiloto, CicloPilotoCorte

    sede = (sede_id or "CH").strip().upper()
    activos = (
        db.query(CicloPiloto)
        .filter(
            CicloPiloto.sede_id == sede,
            CicloPiloto.estado == "Activo",
            CicloPiloto.origen_captura == "PLANO_OFICIAL",
        )
        .all()
    )
    asignadas = len(activos)
    if asignadas == 0:
        return {
            "asignadas": 0,
            "capturadas": 0,
            "con_desbotone": 0,
            "con_inicio": 0,
            "con_cortes": 0,
            "con_novedades": 0,
            "cumplimiento_pct": 0.0,
        }

    ids = [c.id for c in activos]
    cortes_ids = {
        r[0]
        for r in db.query(CicloPilotoCorte.ciclo_id)
        .filter(CicloPilotoCorte.ciclo_id.in_(ids))
        .distinct()
        .all()
    }
    con_desb = sum(1 for c in activos if bool(_parse_date_str(c.fecha_desbotone)))
    con_ini = sum(1 for c in activos if bool(_parse_date_str(c.fecha_inicio_produccion)))
    con_cor = sum(1 for c in activos if c.id in cortes_ids)
    con_nov = sum(1 for c in activos if bool(str(getattr(c, "observaciones", None) or "").strip()))
    capturadas = sum(
        1 for c in activos
        if bool(_parse_date_str(c.fecha_desbotone)) or bool(_parse_date_str(c.fecha_inicio_produccion)) or (c.id in cortes_ids)
    )
    return {
        "asignadas": asignadas,
        "capturadas": capturadas,
        "con_desbotone": con_desb,
        "con_inicio": con_ini,
        "con_cortes": con_cor,
        "con_novedades": con_nov,
        "cumplimiento_pct": round(capturadas * 100.0 / asignadas, 1),
    }


def asegurar_plano_oficial_semana_actual(db: Session, sede_id: str = "CH") -> Dict[str, Any]:
    """
    Auto-cierra ciclos vencidos (>=28 días post-inicio o erradicados) y, si la semana ISO
    actual aún no tiene Plano Oficial publicado, genera y publica automáticamente
    respetando los topes configurados.
    """
    from datetime import timedelta
    from app.models.config_models import OperacionGobernanzaConfig
    from app.models.models import CicloPiloto
    from api.routers.m01_m03_router import _generar_plano_camas_piloto

    sede = (sede_id or "CH").strip().upper()
    cerrados = auto_cerrar_ciclos_piloto_vencidos(db, sede_id=sede)

    hoy = date.today()
    lunes_sem = datetime.combine(hoy - timedelta(days=hoy.weekday()), datetime.min.time())
    ya_publicado_sem = (
        db.query(CicloPiloto)
        .filter(
            CicloPiloto.sede_id == sede,
            CicloPiloto.origen_captura == "PLANO_OFICIAL",
            CicloPiloto.fecha_carga >= lunes_sem,
        )
        .count()
    )
    if ya_publicado_sem > 0:
        return {"cerrados": cerrados, "creados": 0, "auto_publicado": False}

    gob = db.query(OperacionGobernanzaConfig).first()
    max_act = int(getattr(gob, "piloto_max_camas_activas", None) or 30)
    activos_hoy = (
        db.query(CicloPiloto)
        .filter(CicloPiloto.sede_id == sede, CicloPiloto.estado == "Activo", CicloPiloto.origen_captura == "PLANO_OFICIAL")
        .count()
    )
    cupo_disp = max(0, max_act - activos_hoy)
    if cupo_disp <= 0:
        return {"cerrados": cerrados, "creados": 0, "auto_publicado": False}

    plano = _generar_plano_camas_piloto(db)
    items = (plano.get("items") or [])[:cupo_disp]
    pub = publicar_plano_piloto_a_movil(db, items=items, sede_id=sede)
    return {"cerrados": cerrados, "creados": pub.get("creados", 0), "auto_publicado": True}


