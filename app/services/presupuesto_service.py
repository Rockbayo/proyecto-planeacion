# -*- coding: utf-8 -*-
"""
Servicio maestro para importar y consultar el Presupuesto de Producción (Cp_IngresoSemana)
en SQLite como Fuente Única de Verdad (SSOT).
"""
import io
import re
from datetime import date
import pandas as pd
from sqlalchemy.orm import Session

from app.core.database import engine
from app.models.models import PresupuestoProduccion

MESES_ES = {
    1: "Ene", 2: "Feb", 3: "Mar", 4: "Abr", 5: "May", 6: "Jun",
    7: "Jul", 8: "Ago", 9: "Sep", 10: "Oct", 11: "Nov", 12: "Dic",
}

HOLIDAY_LABELS_ES = {
    "valentin": "Valentín",
    "valentín": "Valentín",
    "mothers": "Madres",
    "easter": "Pascua",
    "thanks giving": "Thanksgiving",
    "thanksgiving": "Thanksgiving",
    "christmas": "Navidad",
    "all saints": "Todos los Santos",
    "everyday": "Everyday",
}


def normalizar_holiday(raw: str) -> str:
    txt = str(raw or "").strip()
    if not txt or txt.lower() in ("nan", "none"):
        return "Everyday"
    return HOLIDAY_LABELS_ES.get(txt.lower(), txt)


def ensure_presupuesto_table(db: Session = None) -> None:
    PresupuestoProduccion.__table__.create(bind=engine, checkfirst=True)


def _detectar_anio(xl: pd.ExcelFile, filename: str = "", anio_override: int = None) -> int:
    if anio_override and int(anio_override) >= 2020:
        return int(anio_override)
    m_fn = re.search(r"20\d{2}", filename or "")
    if m_fn:
        return int(m_fn.group(0))
    m_fn2 = re.search(r"(\d{2})\.xlsx?$", filename or "", re.IGNORECASE)
    if m_fn2:
        return 2000 + int(m_fn2.group(1))
    for sh in xl.sheet_names:
        df_top = pd.read_excel(xl, sheet_name=sh, header=None, nrows=4)
        txt = " ".join(str(v) for v in df_top.values.ravel() if pd.notna(v))
        m_yr = re.search(r"PRESUPUESTO\s+DE\s+INGRESOS\s+(20\d{2})", txt, re.IGNORECASE)
        if m_yr:
            return int(m_yr.group(1))
    return 2027


def _leer_bytes_excel_seguro(path: str) -> bytes:
    with open(path, "rb") as f:
        return f.read()


def importar_presupuesto_excel(
    source,
    db: Session,
    filename: str = "",
    anio: int = None,
) -> dict:
    """
    Importa Cp_IngresoSemana_XX.xlsx (o bytes subidos) a la tabla `presupuesto_produccion`.
    Usa la columna `Unids Semana` como presupuesto oficial de producción semanal.
    """
    ensure_presupuesto_table(db)
    raw_bytes = source if isinstance(source, (bytes, bytearray)) else _leer_bytes_excel_seguro(str(source))
    xl = pd.ExcelFile(io.BytesIO(raw_bytes))
    anio_det = _detectar_anio(xl, filename=filename or (str(source) if not isinstance(source, (bytes, bytearray)) else ""), anio_override=anio)

    df_target = None
    for sh in xl.sheet_names:
        df_raw = pd.read_excel(xl, sheet_name=sh, header=None)
        for r_idx in range(min(15, len(df_raw))):
            row_vals = [str(v).strip() for v in df_raw.iloc[r_idx].tolist()]
            if "Semana" in row_vals and "Unids Semana" in row_vals:
                df_target = pd.read_excel(xl, sheet_name=sh, header=r_idx)
                break
        if df_target is not None:
            break

    if df_target is None or df_target.empty:
        raise ValueError("No se encontró una hoja con columnas 'Semana' y 'Unids Semana' en el archivo.")

    df_target = df_target[pd.to_numeric(df_target["Semana"], errors="coerce").notna()].copy()
    if df_target.empty:
        raise ValueError("El archivo no contiene filas semanales válidas.")

    def _num(val, default: float = 0.0) -> float:
        v = pd.to_numeric(val, errors="coerce")
        return float(default) if pd.isna(v) else float(v)

    from app.core.config_provider import get_config
    from app.core.normalizers import max_semanas_iso_anio
    area_default = float(getattr(get_config(db).get_sede(), "area_productiva_reducida_m2", 62212.0) or 62212.0)
    max_sem_anio = max_semanas_iso_anio(anio_det)
    registros = []
    for _, r in df_target.iterrows():
        sem_num = int(float(r["Semana"]))
        if sem_num < 1 or sem_num > max_sem_anio:
            continue
        sem_iso = f"{anio_det}{sem_num:02d}"
        unids = _num(r.get("Unids Semana"), 0.0)
        area_p = _num(r.get("Área Productiva"), area_default) or area_default
        unids_m2p = _num(r.get("UnidsM2P"), unids / area_p if area_p > 0 else 0.0)
        dumps_v = _num(r.get("Dumps"), 0.0)
        holiday = normalizar_holiday(r.get("Holiday", "Everyday"))
        fechas = str(r.get("Fechas", "") or "").strip()
        if fechas.lower() in ("nan", "none"):
            fechas = ""
        try:
            mes_num = date.fromisocalendar(anio_det, min(sem_num, 52 if sem_num > 52 and date(anio_det, 12, 28).isocalendar()[1] == 52 else sem_num), 4).month
        except Exception:
            mes_num = min(12, max(1, (sem_num - 1) // 4 + 1))
        mes_lbl = MESES_ES.get(mes_num, "Ene")

        registros.append({
            "anio": anio_det,
            "semana_num": sem_num,
            "semana_iso": sem_iso,
            "fechas": fechas,
            "holiday": holiday,
            "area_productiva_m2": area_p,
            "unidades_semana": round(unids, 2),
            "unids_m2p": round(unids_m2p, 4),
            "dumps_presupuesto": round(dumps_v, 2),
            "mes": mes_lbl,
        })

    if not registros:
        raise ValueError("No se pudieron extraer semanas válidas del presupuesto.")

    try:
        db.query(PresupuestoProduccion).filter(PresupuestoProduccion.anio == anio_det).delete(synchronize_session=False)
        for rec in registros:
            db.add(PresupuestoProduccion(**rec))
        db.commit()
    except Exception:
        db.rollback()
        raise

    tot_unids = round(sum(x["unidades_semana"] for x in registros), 0)
    try:
        import hashlib
        from app.core.database import registrar_ingesta_manifest
        sha256 = hashlib.sha256(bytes(raw_bytes)).hexdigest()
        registrar_ingesta_manifest("presupuesto_produccion", filename or f"presupuesto_{anio_det}.xlsx", sha256, len(registros))
    except Exception as exc_man:
        logger.warning("No se pudo registrar ingestas_manifest (presupuesto): %s", exc_man)
    return {"anio": anio_det, "semanas": len(registros), "total_unidades": tot_unids}


def obtener_presupuesto_df(db: Session, anio: int = None) -> pd.DataFrame:
    ensure_presupuesto_table(db)
    q = db.query(PresupuestoProduccion)
    if anio is not None:
        q = q.filter(PresupuestoProduccion.anio == int(anio))
    rows = q.order_by(PresupuestoProduccion.semana_iso.asc()).all()
    if not rows:
        return pd.DataFrame()
    from app.core.config_provider import get_config
    area_default = float(getattr(get_config(db).get_sede(), "area_productiva_reducida_m2", 62212.0) or 62212.0)
    return pd.DataFrame([{
        "anio": r.anio,
        "semana_num": r.semana_num,
        "semana_iso": r.semana_iso,
        "fechas": r.fechas or "",
        "holiday": r.holiday or "Everyday",
        "area_productiva_m2": float(r.area_productiva_m2 or area_default),
        "unidades_semana": float(r.unidades_semana or 0.0),
        "unids_m2p": float(r.unids_m2p or 0.0),
        "dumps_presupuesto": float(r.dumps_presupuesto or 0.0),
        "mes": r.mes or "",
    } for r in rows])


def obtener_mapa_presupuesto(db: Session) -> dict[str, dict]:
    df = obtener_presupuesto_df(db)
    if df.empty:
        return {}
    return {
        str(r["semana_iso"]): {
            "anio": int(r["anio"]),
            "semana_num": int(r["semana_num"]),
            "fechas": r["fechas"],
            "holiday": r["holiday"],
            "area_productiva_m2": float(r["area_productiva_m2"]),
            "unidades_semana": float(r["unidades_semana"]),
            "unids_m2p": float(r["unids_m2p"]),
            "dumps_presupuesto": float(r["dumps_presupuesto"]),
            "mes": r["mes"],
        }
        for _, r in df.iterrows()
    }
