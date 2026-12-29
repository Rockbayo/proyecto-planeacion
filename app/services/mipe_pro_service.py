"""Servicio MIPE Pro & Programa de Aspersión (Fase T8)."""
from datetime import date, datetime, timedelta
import io
import json
import re
import threading
from typing import Any, Optional

import pandas as pd
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.services.campo_suite_service import ensure_campo_suite_tables


_CAMPOS_EXTRA_MIPE = {
    "mezcla_id": "VARCHAR(40) DEFAULT ''",
    "semana_aplicacion": "VARCHAR(16) DEFAULT ''",
    "edad_cultivo_sem": "INTEGER DEFAULT 0",
    "num_camas": "REAL DEFAULT 0.0",
    "vol_por_cama_l": "REAL DEFAULT 5.0",
    "cantidad_producto": "REAL DEFAULT 0.0",
    "frac_irac": "VARCHAR(40) DEFAULT ''",
    "periodo_reentrada_h": "REAL DEFAULT 4.0",
    "equipo": "VARCHAR(80) DEFAULT ''",
    "direccion": "VARCHAR(80) DEFAULT ''",
    "bombero": "VARCHAR(80) DEFAULT ''",
    "hora_programada": "VARCHAR(12) DEFAULT '06:00'",
}


_MIPE_DDL_LOCK = threading.Lock()
_MIPE_DDL_DONE: set[str] = set()


def ensure_mipe_pro_tables(db: Session) -> None:
    """Crea tablas MIPE Pro y amplía campo_aspersion_mipe de forma idempotente y thread-safe."""
    bind_key = str(getattr(db.get_bind(), "url", "default"))
    if bind_key in _MIPE_DDL_DONE:
        return
    with _MIPE_DDL_LOCK:
        if bind_key in _MIPE_DDL_DONE:
            return
        ensure_campo_suite_tables(db)
        cols = {
            r[1]
            for r in db.execute(text("PRAGMA table_info(campo_aspersion_mipe);")).fetchall()
        }
        for col_name, col_def in _CAMPOS_EXTRA_MIPE.items():
            if col_name not in cols:
                try:
                    db.execute(text(f"ALTER TABLE campo_aspersion_mipe ADD COLUMN {col_name} {col_def};"))
                except Exception:
                    pass

        db.execute(text("""
            CREATE TABLE IF NOT EXISTS mipe_productos_catalogo (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sede_id VARCHAR(20) NOT NULL DEFAULT 'CH',
                tipo_producto VARCHAR(40) NOT NULL DEFAULT 'INSECTICIDA',
                producto_comercial VARCHAR(160) NOT NULL,
                casa_comercial VARCHAR(120) DEFAULT '',
                ingrediente_activo VARCHAR(160) DEFAULT '',
                formulacion VARCHAR(60) DEFAULT '',
                densidad_g_cc REAL NOT NULL DEFAULT 1.0,
                dosis_litro REAL NOT NULL DEFAULT 0.0,
                dosis_cama REAL NOT NULL DEFAULT 0.0,
                unidad_dosis VARCHAR(20) DEFAULT 'cc/L',
                frac_irac VARCHAR(40) DEFAULT '',
                registro_ica VARCHAR(60) DEFAULT '',
                cultivos_registrados TEXT DEFAULT '',
                blancos_biologicos TEXT DEFAULT '',
                categoria_toxicologica VARCHAR(16) DEFAULT 'III',
                periodo_reentrada_horas REAL NOT NULL DEFAULT 4.0,
                activo INTEGER NOT NULL DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """))
        db.execute(text("""
            CREATE TABLE IF NOT EXISTS mipe_rotacion_matriz (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sede_id VARCHAR(20) NOT NULL DEFAULT 'CH',
                semana_cultivo INTEGER NOT NULL DEFAULT 1,
                blanco_plaga VARCHAR(100) NOT NULL,
                estadio VARCHAR(60) DEFAULT '',
                producto_sugerido VARCHAR(160) NOT NULL,
                producto_alternativo VARCHAR(160) DEFAULT '',
                frac_irac VARCHAR(40) DEFAULT '',
                metodo VARCHAR(60) DEFAULT 'Foliar',
                observaciones TEXT DEFAULT '',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """))
        db.execute(text("""
            CREATE TABLE IF NOT EXISTS mipe_monitoreo_incidencia (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sede_id VARCHAR(20) NOT NULL DEFAULT 'CH',
                fecha VARCHAR(20) NOT NULL,
                semana_monitoreo VARCHAR(16) NOT NULL,
                bloque VARCHAR(20) NOT NULL,
                semana_cultivo INTEGER NOT NULL DEFAULT 1,
                num_camas INTEGER NOT NULL DEFAULT 0,
                pct_trips REAL NOT NULL DEFAULT 0.0,
                pct_rb REAL NOT NULL DEFAULT 0.0,
                pct_bot REAL NOT NULL DEFAULT 0.0,
                estadio_predominante VARCHAR(60) DEFAULT '',
                observaciones TEXT DEFAULT '',
                registrado_por VARCHAR(80) DEFAULT '',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """))
        db.commit()
        _MIPE_DDL_DONE.add(bind_key)


def _to_float(val: Any, default: float = 0.0) -> float:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return default
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip().replace(",", ".")
    m = re.search(r"-?\d+(?:\.\d+)?", s)
    return float(m.group(0)) if m else default


def _calc_reentrada_hora(hora_str: str, horas_reentrada: float) -> str:
    base_h = (hora_str or "06:00").strip()[:5]
    try:
        dt = datetime.strptime(base_h, "%H:%M")
    except ValueError:
        dt = datetime.strptime("06:00", "%H:%M")
    dt_seg = dt + timedelta(hours=max(0.0, float(horas_reentrada or 0.0)))
    dias = (dt_seg.date() - dt.date()).days
    suf = f" (+{dias}d)" if dias > 0 else ""
    return f"{dt_seg.strftime('%H:%M')}{suf}"


# ---------------------------------------------------------------------------
# 1. Catálogo Oficial ICA & Seguridad
# ---------------------------------------------------------------------------

def listar_catalogo_mipe(
    db: Session,
    sede_id: str = "CH",
    q: str = "",
    tipo: str = "",
) -> dict[str, Any]:
    ensure_mipe_pro_tables(db)
    sede = (sede_id or "CH").strip().upper()
    rows = db.execute(text("""
        SELECT id, tipo_producto, producto_comercial, casa_comercial, ingrediente_activo,
               formulacion, densidad_g_cc, dosis_litro, dosis_cama, unidad_dosis,
               frac_irac, registro_ica, cultivos_registrados, blancos_biologicos,
               categoria_toxicologica, periodo_reentrada_horas, activo
        FROM mipe_productos_catalogo
        WHERE sede_id = :sede AND activo = 1
        ORDER BY tipo_producto ASC, producto_comercial ASC
    """), {"sede": sede}).fetchall()

    q_low = (q or "").strip().lower()
    tipo_up = (tipo or "").strip().upper()
    items = []
    for r in rows:
        tp = str(r[1] or "").upper()
        if tipo_up and tp != tipo_up:
            continue
        if q_low and not (
            q_low in str(r[2] or "").lower()
            or q_low in str(r[4] or "").lower()
            or q_low in str(r[10] or "").lower()
            or q_low in str(r[13] or "").lower()
        ):
            continue
        items.append({
            "id": int(r[0]),
            "tipo_producto": tp,
            "producto_comercial": r[2] or "",
            "casa_comercial": r[3] or "",
            "ingrediente_activo": r[4] or "",
            "formulacion": r[5] or "",
            "densidad_g_cc": float(r[6] or 1.0),
            "dosis_litro": float(r[7] or 0.0),
            "dosis_cama": float(r[8] or 0.0),
            "unidad_dosis": r[9] or "cc/L",
            "frac_irac": r[10] or "",
            "registro_ica": r[11] or "",
            "cultivos_registrados": r[12] or "",
            "blancos_biologicos": r[13] or "",
            "categoria_toxicologica": r[14] or "III",
            "periodo_reentrada_horas": float(r[15] or 4.0),
        })

    return {"total": len(items), "items": items}


def guardar_producto_catalogo(db: Session, payload: dict[str, Any], sede_id: str = "CH") -> int:
    ensure_mipe_pro_tables(db)
    sede = (sede_id or "CH").strip().upper()
    nombre = str(payload.get("producto_comercial") or "").strip()
    if not nombre:
        raise ValueError("El nombre comercial del producto es requerido.")

    params = {
        "sede": sede,
        "tipo": str(payload.get("tipo_producto") or "INSECTICIDA").strip().upper(),
        "prod": nombre,
        "casa": str(payload.get("casa_comercial") or "").strip(),
        "ia": str(payload.get("ingrediente_activo") or "").strip(),
        "form": str(payload.get("formulacion") or "").strip(),
        "dens": max(0.01, _to_float(payload.get("densidad_g_cc"), 1.0)),
        "dl": max(0.0, _to_float(payload.get("dosis_litro"), 0.0)),
        "dc": max(0.0, _to_float(payload.get("dosis_cama"), 0.0)),
        "ud": str(payload.get("unidad_dosis") or "cc/L").strip(),
        "frac": str(payload.get("frac_irac") or "").strip().upper(),
        "ica": str(payload.get("registro_ica") or "").strip(),
        "cult": str(payload.get("cultivos_registrados") or "").strip(),
        "blan": str(payload.get("blancos_biologicos") or "").strip(),
        "cat": str(payload.get("categoria_toxicologica") or "III").strip().upper(),
        "reent": max(0.0, _to_float(payload.get("periodo_reentrada_horas"), 4.0)),
    }

    pid = payload.get("id")
    if pid:
        db.execute(text("""
            UPDATE mipe_productos_catalogo
            SET tipo_producto=:tipo, producto_comercial=:prod, casa_comercial=:casa,
                ingrediente_activo=:ia, formulacion=:form, densidad_g_cc=:dens,
                dosis_litro=:dl, dosis_cama=:dc, unidad_dosis=:ud, frac_irac=:frac,
                registro_ica=:ica, cultivos_registrados=:cult, blancos_biologicos=:blan,
                categoria_toxicologica=:cat, periodo_reentrada_horas=:reent
            WHERE id=:pid AND sede_id=:sede
        """), {**params, "pid": int(pid)})
        db.commit()
        return int(pid)

    existing = db.execute(
        text("SELECT id FROM mipe_productos_catalogo WHERE sede_id=:sede AND UPPER(producto_comercial)=UPPER(:prod)"),
        {"sede": sede, "prod": nombre},
    ).fetchone()
    if existing:
        db.execute(text("""
            UPDATE mipe_productos_catalogo
            SET tipo_producto=:tipo, casa_comercial=:casa, ingrediente_activo=:ia,
                formulacion=:form, densidad_g_cc=:dens, dosis_litro=:dl, dosis_cama=:dc,
                unidad_dosis=:ud, frac_irac=:frac, registro_ica=:ica,
                cultivos_registrados=:cult, blancos_biologicos=:blan,
                categoria_toxicologica=:cat, periodo_reentrada_horas=:reent, activo=1
            WHERE id=:pid
        """), {**params, "pid": int(existing[0])})
        db.commit()
        return int(existing[0])

    res = db.execute(text("""
        INSERT INTO mipe_productos_catalogo (
            sede_id, tipo_producto, producto_comercial, casa_comercial, ingrediente_activo,
            formulacion, densidad_g_cc, dosis_litro, dosis_cama, unidad_dosis,
            frac_irac, registro_ica, cultivos_registrados, blancos_biologicos,
            categoria_toxicologica, periodo_reentrada_horas
        ) VALUES (
            :sede, :tipo, :prod, :casa, :ia, :form, :dens, :dl, :dc, :ud,
            :frac, :ica, :cult, :blan, :cat, :reent
        )
    """), params)
    db.commit()
    return int(res.lastrowid or 0)


def eliminar_producto_catalogo(db: Session, prod_id: int, sede_id: str = "CH") -> bool:
    ensure_mipe_pro_tables(db)
    sede = (sede_id or "CH").strip().upper()
    res = db.execute(
        text("UPDATE mipe_productos_catalogo SET activo=0 WHERE id=:pid AND sede_id=:sede"),
        {"pid": int(prod_id), "sede": sede},
    )
    db.commit()
    return (res.rowcount or 0) > 0


def importar_catalogo_archivo(db: Session, filename: str, content: bytes, sede_id: str = "CH") -> dict[str, Any]:
    """Importa catálogo ICA desde Excel (hoja Dosis) o JSON backup (excelDB)."""
    ensure_mipe_pro_tables(db)
    sede = (sede_id or "CH").strip().upper()
    low = (filename or "").lower()
    registros: list[dict[str, Any]] = []

    if low.endswith(".json"):
        raw = json.loads(content.decode("utf-8"))
        rows = raw.get("excelDB") if isinstance(raw, dict) else raw
        if not isinstance(rows, list):
            raise ValueError("El archivo JSON no contiene 'excelDB' o una lista válida de productos.")
        for r in rows:
            if not isinstance(r, dict):
                continue
            rn = {str(k).replace("\xa0", " ").strip().upper(): v for k, v in r.items()}
            prod = str(
                rn.get("PRODUCTO_COMERCIAL")
                or rn.get("PRODUCTO (NOMBRE COMERCIAL)")
                or rn.get("PRODUCTO")
                or rn.get("NOMBRE")
                or ""
            ).strip()
            if not prod:
                continue
            registros.append({
                "tipo_producto": rn.get("TIPO_PRODUCTO") or rn.get("TIPO DE AGROQUIMICO") or rn.get("TIPO") or "INSECTICIDA",
                "producto_comercial": prod,
                "casa_comercial": rn.get("CASA_COMERCIAL") or rn.get("CASA COMERCIAL") or rn.get("CASA") or "",
                "ingrediente_activo": rn.get("INGREDIENTE_ACTIVO") or rn.get("INGREDIENTE ACTIVO") or rn.get("INGREDIENTE") or "",
                "formulacion": rn.get("FORMULACION") or "",
                "densidad_g_cc": _to_float(rn.get("DENSIDAD_G_CC") or rn.get("DENSIDAD G/CC") or rn.get("DENSIDAD"), 1.0),
                "dosis_litro": _to_float(rn.get("DOSIS_LITRO") or rn.get("DOSIS / LITRO") or rn.get("DOSIS_L") or rn.get("DOSIS"), 0.0),
                "dosis_cama": _to_float(rn.get("DOSIS_CAMA"), 0.0),
                "unidad_dosis": rn.get("UNIDAD_DOSIS") or "cc/L",
                "frac_irac": rn.get("FRAC_IRAC") or rn.get("FRAC/IRAC") or rn.get("FRAC") or rn.get("IRAC") or "",
                "registro_ica": rn.get("REGISTRO_ICA") or rn.get("REGISTRO VENTA ICA O REGISTRO NACIONAL ICA") or rn.get("ICA") or "",
                "cultivos_registrados": rn.get("CULTIVOS_REGISTRADOS") or rn.get("CULTIVOS REGISTRADOS") or rn.get("CULTIVOS") or "",
                "blancos_biologicos": rn.get("BLANCOS_BIOLOGICOS") or rn.get("BLANCOS BIOLOGICOS DE REGISTRO") or rn.get("BLANCOS") or rn.get("PLAGA") or "",
                "categoria_toxicologica": rn.get("CATEGORIA_TOXICOLOGICA") or rn.get("CATEGORIA TOXICOLOGICA") or rn.get("CATEGORIA") or "III",
                "periodo_reentrada_horas": _to_float(rn.get("PERIODO_REENTRADA_HORAS") or rn.get("PERIODO DE RE-ENTRADA") or rn.get("REENTRADA"), 4.0),
            })
    else:
        xl = pd.ExcelFile(io.BytesIO(content))
        sheet = next((s for s in xl.sheet_names if "dosis" in s.lower()), xl.sheet_names[0])
        raw_df = xl.parse(sheet, header=None)
        if raw_df.empty:
            raise ValueError("La hoja de catálogo está vacía.")
        header_idx = 0
        for idx in range(min(12, len(raw_df))):
            row_txt = " ".join(str(x).upper() for x in raw_df.iloc[idx].tolist() if pd.notna(x))
            if "PRODUCTO" in row_txt and ("TIPO" in row_txt or "ING" in row_txt or "DOSIS" in row_txt):
                header_idx = idx
                break
        df = xl.parse(sheet, header=header_idx)
        if df.empty:
            raise ValueError("La hoja de catálogo está vacía.")
        col_map: dict[str, str] = {}
        for c in df.columns:
            cl = str(c).strip().lower().replace("á", "a").replace("é", "e").replace("í", "i").replace("ó", "o")
            if ("producto" in cl and "comercial" in cl) or cl in ("producto", "nombre"):
                col_map[c] = "producto_comercial"
            elif "tipo" in cl and "registrado" not in cl:
                col_map[c] = "tipo_producto"
            elif "casa" in cl:
                col_map[c] = "casa_comercial"
            elif "ingrediente" in cl or "ing activo" in cl:
                col_map[c] = "ingrediente_activo"
            elif "formul" in cl:
                col_map[c] = "formulacion"
            elif "densidad" in cl:
                col_map[c] = "densidad_g_cc"
            elif "dosis" in cl and "cama" in cl and "litro" not in cl:
                col_map[c] = "dosis_cama"
            elif "dosis" in cl:
                col_map[c] = "dosis_litro"
            elif "frac" in cl or "irac" in cl or "modo" in cl:
                col_map[c] = "frac_irac"
            elif "ica" in cl:
                col_map[c] = "registro_ica"
            elif "cultivo" in cl:
                col_map[c] = "cultivos_registrados"
            elif "blanco" in cl or "plaga" in cl:
                col_map[c] = "blancos_biologicos"
            elif "categor" in cl or "tox" in cl:
                col_map[c] = "categoria_toxicologica"
            elif "reentrada" in cl or "pr" == cl:
                col_map[c] = "periodo_reentrada_horas"
        df = df.rename(columns=col_map)
        if "producto_comercial" not in df.columns:
            raise ValueError("No se encontró columna de 'Producto Comercial' en la hoja Dosis.")
        for _, row in df.iterrows():
            if pd.isna(row["producto_comercial"]):
                continue
            prod = str(row["producto_comercial"]).strip()
            if not prod:
                continue
            registros.append({
                "tipo_producto": str(row.get("tipo_producto") or "INSECTICIDA") if pd.notna(row.get("tipo_producto")) else "INSECTICIDA",
                "producto_comercial": prod,
                "casa_comercial": str(row.get("casa_comercial") or "") if pd.notna(row.get("casa_comercial")) else "",
                "ingrediente_activo": str(row.get("ingrediente_activo") or "") if pd.notna(row.get("ingrediente_activo")) else "",
                "formulacion": str(row.get("formulacion") or "") if pd.notna(row.get("formulacion")) else "",
                "densidad_g_cc": _to_float(row.get("densidad_g_cc"), 1.0),
                "dosis_litro": _to_float(row.get("dosis_litro"), 0.0),
                "dosis_cama": _to_float(row.get("dosis_cama"), 0.0),
                "frac_irac": str(row.get("frac_irac") or "") if pd.notna(row.get("frac_irac")) else "",
                "registro_ica": str(row.get("registro_ica") or "") if pd.notna(row.get("registro_ica")) else "",
                "cultivos_registrados": str(row.get("cultivos_registrados") or "") if pd.notna(row.get("cultivos_registrados")) else "",
                "blancos_biologicos": str(row.get("blancos_biologicos") or "") if pd.notna(row.get("blancos_biologicos")) else "",
                "categoria_toxicologica": str(row.get("categoria_toxicologica") or "III") if pd.notna(row.get("categoria_toxicologica")) else "III",
                "periodo_reentrada_horas": _to_float(row.get("periodo_reentrada_horas"), 4.0),
            })

    if not registros:
        raise ValueError("No se encontraron productos válidos para importar.")

    for reg in registros:
        guardar_producto_catalogo(db, reg, sede_id=sede)

    return {"ok": True, "importados": len(registros)}


# ---------------------------------------------------------------------------
# 2. Matriz de Rotación & Sugerencia LRU / Alerta FRAC-IRAC
# ---------------------------------------------------------------------------

def listar_rotacion_mipe(
    db: Session,
    sede_id: str = "CH",
    blanco: str = "",
    semana_cultivo: Optional[int] = None,
) -> dict[str, Any]:
    ensure_mipe_pro_tables(db)
    sede = (sede_id or "CH").strip().upper()
    rows = db.execute(text("""
        SELECT id, semana_cultivo, blanco_plaga, estadio, producto_sugerido,
               producto_alternativo, frac_irac, metodo, observaciones
        FROM mipe_rotacion_matriz
        WHERE sede_id = :sede
        ORDER BY semana_cultivo ASC, blanco_plaga ASC
    """), {"sede": sede}).fetchall()

    bl_low = (blanco or "").strip().lower()
    items = []
    for r in rows:
        sem_c = int(r[1] or 1)
        if semana_cultivo is not None and sem_c != int(semana_cultivo):
            continue
        if bl_low and bl_low not in str(r[2] or "").lower():
            continue
        items.append({
            "id": int(r[0]),
            "semana_cultivo": sem_c,
            "blanco_plaga": r[2] or "",
            "estadio": r[3] or "",
            "producto_sugerido": r[4] or "",
            "producto_alternativo": r[5] or "",
            "frac_irac": r[6] or "",
            "metodo": r[7] or "Foliar",
            "observaciones": r[8] or "",
        })
    return {"total": len(items), "items": items}


def importar_rotacion_excel(db: Session, content: bytes, sede_id: str = "CH") -> dict[str, Any]:
    ensure_mipe_pro_tables(db)
    sede = (sede_id or "CH").strip().upper()
    xl = pd.ExcelFile(io.BytesIO(content))
    sheet = next((s for s in xl.sheet_names if "rotac" in s.lower()), xl.sheet_names[0])
    df = xl.parse(sheet)
    if df.empty:
        raise ValueError("La hoja de Rotación está vacía.")

    col_map: dict[str, str] = {}
    for c in df.columns:
        cl = str(c).strip().lower().replace("á", "a").replace("é", "e").replace("í", "i").replace("ó", "o")
        if "sem" in cl or "edad" in cl:
            col_map[c] = "semana_cultivo"
        elif "blanco" in cl or "plaga" in cl:
            col_map[c] = "blanco_plaga"
        elif "estadio" in cl:
            col_map[c] = "estadio"
        elif "alternat" in cl:
            col_map[c] = "producto_alternativo"
        elif "producto" in cl or "suger" in cl:
            col_map[c] = "producto_sugerido"
        elif "frac" in cl or "irac" in cl:
            col_map[c] = "frac_irac"
        elif "metodo" in cl:
            col_map[c] = "metodo"
    df_plan = df.rename(columns=col_map)

    if "blanco_plaga" in df_plan.columns and "producto_sugerido" in df_plan.columns:
        db.execute(text("DELETE FROM mipe_rotacion_matriz WHERE sede_id = :sede"), {"sede": sede})
        cnt = 0
        for _, row in df_plan.iterrows():
            if pd.isna(row["blanco_plaga"]) or pd.isna(row["producto_sugerido"]):
                continue
            sem_raw = str(row.get("semana_cultivo") or "1")
            m_sem = re.search(r"\d+", sem_raw)
            sem_num = int(m_sem.group(0)) if m_sem else 1
            db.execute(text("""
                INSERT INTO mipe_rotacion_matriz (
                    sede_id, semana_cultivo, blanco_plaga, estadio, producto_sugerido,
                    producto_alternativo, frac_irac, metodo
                ) VALUES (:sede, :sem, :bl, :est, :ps, :pa, :frac, :met)
            """), {
                "sede": sede,
                "sem": sem_num,
                "bl": str(row["blanco_plaga"]).strip(),
                "est": str(row.get("estadio") or "") if pd.notna(row.get("estadio")) else "",
                "ps": str(row["producto_sugerido"]).strip(),
                "pa": str(row.get("producto_alternativo") or "") if pd.notna(row.get("producto_alternativo")) else "",
                "frac": str(row.get("frac_irac") or "").strip().upper() if pd.notna(row.get("frac_irac")) else "",
                "met": str(row.get("metodo") or "Foliar") if pd.notna(row.get("metodo")) else "Foliar",
            })
            cnt += 1
        db.commit()
        return {"ok": True, "importados": cnt}

    # Formato matriz corporativa (ej. Rotación Crisantemo: fila 'SEM' + fila estadios)
    raw_mat = xl.parse(sheet, header=None)
    sem_row_idx = None
    sem_col_idx = 0
    for idx in range(min(15, len(raw_mat))):
        for c_idx, val in enumerate(raw_mat.iloc[idx].tolist()):
            if pd.notna(val) and str(val).strip().upper() in ("SEM", "SEMANA"):
                sem_row_idx = idx
                sem_col_idx = c_idx
                break
        if sem_row_idx is not None:
            break

    if sem_row_idx is None:
        raise ValueError("La hoja de Rotación requiere columnas 'Blanco/Plaga' y 'Producto Sugerido' o matriz 'SEM'.")

    plagas_row = raw_mat.iloc[sem_row_idx].tolist()
    est_row = raw_mat.iloc[sem_row_idx + 1].tolist() if sem_row_idx + 1 < len(raw_mat) else []
    col_headers: list[tuple[int, str, str]] = []
    last_plaga = ""
    for c_idx in range(sem_col_idx + 1, len(plagas_row)):
        p_val = str(plagas_row[c_idx]).strip() if pd.notna(plagas_row[c_idx]) else ""
        if p_val:
            last_plaga = re.sub(r"\s+", " ", p_val).strip()
        e_val = str(est_row[c_idx]).strip() if (c_idx < len(est_row) and pd.notna(est_row[c_idx])) else ""
        e_val = re.sub(r"\s+", " ", e_val).strip()
        if last_plaga:
            col_headers.append((c_idx, last_plaga, e_val))

    db.execute(text("DELETE FROM mipe_rotacion_matriz WHERE sede_id = :sede"), {"sede": sede})
    cnt = 0
    for r_idx in range(sem_row_idx + 2, len(raw_mat)):
        sem_cell = raw_mat.iloc[r_idx, sem_col_idx]
        if pd.isna(sem_cell):
            continue
        m_sem = re.search(r"\d+", str(sem_cell))
        if not m_sem:
            continue
        sem_num = int(m_sem.group(0))
        for c_idx, plaga_nom, est_nom in col_headers:
            cell = raw_mat.iloc[r_idx, c_idx]
            if pd.isna(cell):
                continue
            txt = re.sub(r"\s+", " ", str(cell)).strip()
            if not txt:
                continue
            partes = [p.strip() for p in re.split(r"\s+o\s+", txt, maxsplit=1, flags=re.IGNORECASE) if p.strip()]
            prod_sug = partes[0] if partes else txt
            prod_alt = partes[1] if len(partes) > 1 else ""
            m_frac = re.search(r"\(([A-Za-z0-9+/.-]{1,16})\)", prod_sug)
            frac_code = m_frac.group(1).upper() if m_frac else ""
            metodo = "Drench" if "drench" in est_nom.lower() else "Foliar"
            db.execute(text("""
                INSERT INTO mipe_rotacion_matriz (
                    sede_id, semana_cultivo, blanco_plaga, estadio, producto_sugerido,
                    producto_alternativo, frac_irac, metodo
                ) VALUES (:sede, :sem, :bl, :est, :ps, :pa, :frac, :met)
            """), {
                "sede": sede, "sem": sem_num, "bl": plaga_nom, "est": est_nom,
                "ps": prod_sug, "pa": prod_alt, "frac": frac_code, "met": metodo,
            })
            cnt += 1
    db.commit()
    return {"ok": True, "importados": cnt}


def sugerir_rotacion_lru(
    db: Session,
    *,
    sede_id: str = "CH",
    bloque: str = "01",
    edad_sem: Optional[int] = None,
    blanco: str = "",
    frac_check: str = "",
) -> dict[str, Any]:
    """Sugiere productos aprobados por LRU (últimas 3 semanas del bloque) y alerta si repite FRAC/IRAC."""
    ensure_mipe_pro_tables(db)
    sede = (sede_id or "CH").strip().upper()
    blq = (bloque or "01").strip().upper()
    hace_21d = (date.today() - timedelta(days=21)).isoformat()

    rec_rows = db.execute(text("""
        SELECT producto_ingrediente, COALESCE(frac_irac, ''), fecha_programada
        FROM campo_aspersion_mipe
        WHERE sede_id = :sede AND UPPER(bloque) = :blq
          AND estado != 'CANCELADA'
          AND fecha_programada >= :f_min
        ORDER BY fecha_programada DESC, id DESC
    """), {"sede": sede, "blq": blq, "f_min": hace_21d}).fetchall()

    prod_last: dict[str, str] = {}
    frac_last: dict[str, str] = {}
    for prod, frac, fch in rec_rows:
        p_up = str(prod or "").strip().upper()
        f_up = str(frac or "").strip().upper()
        if p_up and p_up not in prod_last:
            prod_last[p_up] = str(fch or "")
        if f_up and f_up not in frac_last:
            frac_last[f_up] = str(fch or "")

    bl_low = (blanco or "").strip().lower()
    candidatos: list[dict[str, Any]] = []
    vistos = set()

    rot_rows = db.execute(text("""
        SELECT semana_cultivo, blanco_plaga, estadio, producto_sugerido, producto_alternativo, frac_irac, metodo
        FROM mipe_rotacion_matriz
        WHERE sede_id = :sede
    """), {"sede": sede}).fetchall()

    for sem_c, bl_p, est, ps, pa, fr, met in rot_rows:
        if edad_sem is not None and int(sem_c) != int(edad_sem):
            continue
        if bl_low and bl_low not in str(bl_p or "").lower():
            continue
        for cand_nom in (ps, pa):
            nom = str(cand_nom or "").strip()
            if not nom or nom.upper() in vistos:
                continue
            vistos.add(nom.upper())
            f_up = str(fr or "").strip().upper()
            ultimo_uso = prod_last.get(nom.upper(), "")
            frac_rep = bool(f_up and f_up in frac_last)
            candidatos.append({
                "producto": nom,
                "fuente": "Matriz Rotación",
                "blanco": bl_p,
                "estadio": est or "",
                "frac_irac": f_up,
                "metodo": met or "Foliar",
                "ultimo_uso_bloque": ultimo_uso or None,
                "frac_repetido": frac_rep,
            })

    cat_rows = db.execute(text("""
        SELECT producto_comercial, tipo_producto, frac_irac, dosis_litro, dosis_cama,
               blancos_biologicos, periodo_reentrada_horas
        FROM mipe_productos_catalogo
        WHERE sede_id = :sede AND activo = 1
    """), {"sede": sede}).fetchall()

    for prod, tp, fr, dl, dc, bls, reent in cat_rows:
        nom = str(prod or "").strip()
        if not nom or nom.upper() in vistos:
            continue
        if bl_low and bl_low not in str(bls or "").lower() and bl_low not in str(tp or "").lower():
            continue
        vistos.add(nom.upper())
        f_up = str(fr or "").strip().upper()
        candidatos.append({
            "producto": nom,
            "fuente": "Catálogo ICA",
            "blanco": bls or tp,
            "estadio": "",
            "frac_irac": f_up,
            "dosis_litro": float(dl or 0.0),
            "dosis_cama": float(dc or 0.0),
            "periodo_reentrada_horas": float(reent or 4.0),
            "ultimo_uso_bloque": prod_last.get(nom.upper()) or None,
            "frac_repetido": bool(f_up and f_up in frac_last),
        })

    # Orden LRU: Matriz de Rotación primero, evitando FRAC repetido, nunca usado primero
    candidatos.sort(key=lambda c: (
        1 if c["frac_repetido"] else 0,
        0 if c.get("fuente") == "Matriz de Rotación" else 1,
        1 if c["ultimo_uso_bloque"] else 0,
        c["ultimo_uso_bloque"] or "",
        c["producto"],
    ))

    fc_up = (frac_check or "").strip().upper()
    alerta_frac = bool(fc_up and fc_up in frac_last)
    alerta_msg = (
        f"Riesgo de resistencia: FRAC/IRAC '{fc_up}' ya fue aplicado en Bloque {blq} el {frac_last[fc_up]}."
        if alerta_frac else ""
    )
    if not fc_up and candidatos and candidatos[0]["frac_repetido"]:
        f0 = candidatos[0]["frac_irac"]
        alerta_frac = True
        alerta_msg = f"Precaución: el candidato principal repite FRAC/IRAC '{f0}' usado recientemente en Bloque {blq}."

    return {
        "bloque": blq,
        "edad_sem": edad_sem,
        "blanco": blanco,
        "frac_recientes_bloque": frac_last,
        "alerta_frac": alerta_frac,
        "alerta_mensaje": alerta_msg,
        "sugerencias": candidatos[:10],
    }


# ---------------------------------------------------------------------------
# 3. Monitoreo Semanal (% Trips, % RB, % BOT)
# ---------------------------------------------------------------------------

def listar_monitoreo_mipe(db: Session, sede_id: str = "CH") -> dict[str, Any]:
    ensure_mipe_pro_tables(db)
    sede = (sede_id or "CH").strip().upper()
    rows = db.execute(text("""
        SELECT id, fecha, semana_monitoreo, bloque, semana_cultivo, num_camas,
               pct_trips, pct_rb, pct_bot, estadio_predominante, observaciones, registrado_por
        FROM mipe_monitoreo_incidencia
        WHERE sede_id = :sede
        ORDER BY fecha DESC, id DESC
        LIMIT 120
    """), {"sede": sede}).fetchall()

    items = []
    for r in rows:
        items.append({
            "id": int(r[0]),
            "fecha": r[1],
            "semana_monitoreo": r[2],
            "bloque": r[3],
            "semana_cultivo": int(r[4] or 1),
            "num_camas": int(r[5] or 0),
            "pct_trips": round(float(r[6] or 0.0), 1),
            "pct_rb": round(float(r[7] or 0.0), 1),
            "pct_bot": round(float(r[8] or 0.0), 1),
            "estadio_predominante": r[9] or "",
            "observaciones": r[10] or "",
            "registrado_por": r[11] or "",
        })

    n = len(items)
    return {
        "kpis": {
            "registros": n,
            "prom_trips_pct": round(sum(i["pct_trips"] for i in items) / n, 1) if n else 0.0,
            "prom_rb_pct": round(sum(i["pct_rb"] for i in items) / n, 1) if n else 0.0,
            "prom_bot_pct": round(sum(i["pct_bot"] for i in items) / n, 1) if n else 0.0,
        },
        "items": items,
    }


def registrar_monitoreo_mipe(db: Session, payload: dict[str, Any], sede_id: str = "CH", actor: str = "") -> int:
    ensure_mipe_pro_tables(db)
    sede = (sede_id or "CH").strip().upper()
    bloque = str(payload.get("bloque") or "").strip().upper()
    if not bloque:
        raise ValueError("El bloque es requerido para registrar monitoreo.")
    fecha_s = str(payload.get("fecha") or date.today().isoformat()).strip()
    iso = date.fromisoformat(fecha_s[:10]).isocalendar()
    sem_mon = str(payload.get("semana_monitoreo") or f"{iso[0]}{iso[1]:02d}").strip()

    res = db.execute(text("""
        INSERT INTO mipe_monitoreo_incidencia (
            sede_id, fecha, semana_monitoreo, bloque, semana_cultivo, num_camas,
            pct_trips, pct_rb, pct_bot, estadio_predominante, observaciones, registrado_por
        ) VALUES (:sede, :fch, :sem, :blq, :sc, :nc, :tr, :rb, :bt, :est, :obs, :usr)
    """), {
        "sede": sede,
        "fch": fecha_s,
        "sem": sem_mon,
        "blq": bloque,
        "sc": max(1, int(payload.get("semana_cultivo") or 1)),
        "nc": max(0, int(payload.get("num_camas") or 0)),
        "tr": max(0.0, _to_float(payload.get("pct_trips"), 0.0)),
        "rb": max(0.0, _to_float(payload.get("pct_rb"), 0.0)),
        "bt": max(0.0, _to_float(payload.get("pct_bot"), 0.0)),
        "est": str(payload.get("estadio_predominante") or "").strip(),
        "obs": str(payload.get("observaciones") or "").strip(),
        "usr": actor or "Monitoreo",
    })
    db.commit()
    return int(res.lastrowid or 0)


# ---------------------------------------------------------------------------
# 4. Mezclas / Tanques Multi-Producto & Orden de Almacén
# ---------------------------------------------------------------------------

def crear_mezcla_tanque_mipe(db: Session, payload: dict[str, Any], sede_id: str = "CH") -> dict[str, Any]:
    ensure_mipe_pro_tables(db)
    sede = (sede_id or "CH").strip().upper()
    bloque = str(payload.get("bloque") or "").strip().upper()
    productos = payload.get("productos") or []
    if not bloque or not isinstance(productos, list) or not productos:
        raise ValueError("Bloque y al menos un producto en la mezcla son requeridos.")

    fecha_prog = str(payload.get("fecha_programada") or date.today().isoformat()).strip()
    hora_prog = str(payload.get("hora_programada") or "06:00").strip()[:5]
    iso = date.fromisoformat(fecha_prog[:10]).isocalendar()
    sem_app = str(payload.get("semana_aplicacion") or f"{iso[0]}{iso[1]:02d}").strip()
    edad_sem = max(0, int(payload.get("edad_cultivo_sem") or 0))
    num_camas = max(0.0, _to_float(payload.get("num_camas"), 1.0))
    vol_cama = max(0.0, _to_float(payload.get("vol_por_cama_l"), 5.0))
    sobrante_l = max(0.0, _to_float(payload.get("sobrante_l"), 0.0))
    vol_agua = round(_to_float(payload.get("volumen_agua_l"), (num_camas * vol_cama) + sobrante_l), 2)
    if vol_agua <= 0 and num_camas > 0:
        vol_agua = round((num_camas * vol_cama) + sobrante_l, 2)

    mezcla_id = f"MX-{bloque}-{datetime.now().strftime('%y%m%d%H%M%S')}"
    equipo = str(payload.get("equipo") or "LANZA 3 SALIDAS").strip()
    direccion = str(payload.get("direccion") or "LANZA EN DUCHA").strip()
    bombero = str(payload.get("bombero") or "").strip()
    resp = str(payload.get("responsable") or "").strip()
    obs = str(payload.get("observaciones") or "").strip()

    max_reentrada = 0.0
    ids_creados = []
    alertas = []
    cat_meta = _load_cat_meta(db, sede)

    for item in productos:
        prod_nom = str(item.get("producto_ingrediente") or "").strip()
        if not prod_nom:
            continue
        ia_m, tox_m, frac_m, reent_m = _lookup_cat_meta(cat_meta, prod_nom)
        modo = str(item.get("modo_dosis") or "litro").strip().lower()
        dosis_l = max(0.0, _to_float(item.get("dosis_litro"), 0.0))
        dosis_c = max(0.0, _to_float(item.get("dosis_cama"), 0.0))
        cant = round(dosis_c * num_camas, 2) if modo == "cama" else round(dosis_l * vol_agua, 2)
        dosis_lbl = f"{dosis_c} /cama" if modo == "cama" else f"{dosis_l} /L"
        frac = str(item.get("frac_irac") or frac_m or "").strip().upper()
        reent = max(0.0, _to_float(item.get("periodo_reentrada_h"), reent_m or 4.0))
        max_reentrada = max(max_reentrada, reent)
        plaga = str(item.get("objetivo_plaga") or payload.get("objetivo_plaga") or "Preventivo").strip()

        if frac:
            chk = sugerir_rotacion_lru(db, sede_id=sede, bloque=bloque, frac_check=frac)
            if chk.get("alerta_frac"):
                alertas.append(chk["alerta_mensaje"])

        res = db.execute(text("""
            INSERT INTO campo_aspersion_mipe (
                sede_id, fecha_programada, bloque, objetivo_plaga, producto_ingrediente,
                dosis_ha, volumen_agua_l, responsable, estado, observaciones,
                mezcla_id, semana_aplicacion, edad_cultivo_sem, num_camas, vol_por_cama_l,
                cantidad_producto, frac_irac, periodo_reentrada_h, equipo, direccion,
                bombero, hora_programada
            ) VALUES (
                :sede, :fp, :blq, :plaga, :prod, :dosis, :vol, :resp, 'PROGRAMADA', :obs,
                :mid, :sem, :edad, :nc, :vc, :cant, :frac, :reent, :eq, :dir, :bomb, :hp
            )
        """), {
            "sede": sede, "fp": fecha_prog, "blq": bloque, "plaga": plaga,
            "prod": prod_nom, "dosis": dosis_lbl, "vol": vol_agua, "resp": resp, "obs": obs,
            "mid": mezcla_id, "sem": sem_app, "edad": edad_sem, "nc": num_camas,
            "vc": vol_cama, "cant": cant, "frac": frac, "reent": reent,
            "eq": equipo, "dir": direccion, "bomb": bombero, "hp": hora_prog,
        })
        ids_creados.append(int(res.lastrowid or 0))

    if not ids_creados:
        raise ValueError("Ningún producto válido en la mezcla.")
    db.commit()

    return {
        "ok": True,
        "mezcla_id": mezcla_id,
        "ids": ids_creados,
        "volumen_agua_l": vol_agua,
        "reentrada_segura_hora": _calc_reentrada_hora(hora_prog, max_reentrada),
        "alertas_frac": alertas,
    }


def _load_cat_meta(db: Session, sede: str) -> dict[str, tuple[str, str, str, float]]:
    cat_rows = db.execute(text("""
        SELECT UPPER(producto_comercial), COALESCE(ingrediente_activo, ''),
               COALESCE(categoria_toxicologica, ''), COALESCE(frac_irac, ''),
               COALESCE(periodo_reentrada_horas, 4.0)
        FROM mipe_productos_catalogo
        WHERE sede_id = :sede
    """), {"sede": sede}).fetchall()
    return {
        str(r[0] or "").strip(): (
            str(r[1] or "").strip(),
            str(r[2] or "").strip(),
            str(r[3] or "").strip().upper(),
            float(r[4] or 4.0),
        )
        for r in cat_rows if str(r[0] or "").strip()
    }


def _lookup_cat_meta(cat_meta: dict[str, tuple[str, str, str, float]], prod_name: str) -> tuple[str, str, str, float]:
    key = str(prod_name or "").strip().upper()
    if not key:
        return ("", "", "", 4.0)
    if key in cat_meta:
        return cat_meta[key]
    if len(key) >= 4:
        for cat_k, val in cat_meta.items():
            if cat_k.startswith(key + " ") or key.startswith(cat_k + " "):
                return val
        for cat_k, val in cat_meta.items():
            if key in cat_k:
                return val
    return ("", "", "", 4.0)


def listar_tanques_mipe(db: Session, sede_id: str = "CH") -> dict[str, Any]:
    ensure_mipe_pro_tables(db)
    sede = (sede_id or "CH").strip().upper()
    rows = db.execute(text("""
        SELECT id, fecha_programada, bloque, objetivo_plaga, producto_ingrediente,
               dosis_ha, volumen_agua_l, responsable, estado, fecha_ejecucion,
               COALESCE(mezcla_id, ''), COALESCE(semana_aplicacion, ''),
               COALESCE(edad_cultivo_sem, 0), COALESCE(num_camas, 0),
               COALESCE(cantidad_producto, 0), COALESCE(frac_irac, ''),
               COALESCE(periodo_reentrada_h, 4.0), COALESCE(equipo, ''),
               COALESCE(direccion, ''), COALESCE(bombero, ''),
               COALESCE(hora_programada, '06:00')
        FROM campo_aspersion_mipe
        WHERE sede_id = :sede
        ORDER BY fecha_programada DESC, id DESC
        LIMIT 2500
    """), {"sede": sede}).fetchall()

    cat_meta = _load_cat_meta(db, sede)

    grupos: dict[str, dict[str, Any]] = {}
    for r in rows:
        mid = str(r[10] or "").strip() or f"ORD-{r[0]}"
        g = grupos.setdefault(mid, {
            "mezcla_id": mid,
            "primary_id": int(r[0]),
            "ids": [],
            "fecha_programada": r[1],
            "hora_programada": r[20] or "06:00",
            "semana_aplicacion": r[11] or "",
            "bloque": r[2],
            "edad_cultivo_sem": int(r[12] or 0),
            "num_camas": float(r[13] or 0.0),
            "volumen_agua_l": float(r[6] or 0.0),
            "equipo": r[17] or "",
            "direccion": r[18] or "",
            "bombero": r[19] or "",
            "responsable": r[7] or "",
            "estado": str(r[8] or "PROGRAMADA").upper(),
            "fecha_ejecucion": r[9] or "",
            "max_reentrada_h": 0.0,
            "productos": [],
        })
        g["ids"].append(int(r[0]))
        reent = float(r[16] or 4.0)
        g["max_reentrada_h"] = max(g["max_reentrada_h"], reent)
        p_nom = str(r[4] or "").strip()
        ia_val, tox_val, frac_cat, _ = _lookup_cat_meta(cat_meta, p_nom)
        g["productos"].append({
            "id": int(r[0]),
            "objetivo_plaga": r[3],
            "producto": p_nom,
            "ingrediente_activo": ia_val,
            "categoria_toxicologica": tox_val,
            "dosis": r[5],
            "cantidad_producto": round(float(r[14] or 0.0), 2),
            "frac_irac": (r[15] or "").strip() or frac_cat,
            "periodo_reentrada_h": reent,
        })

    tanques = []
    for g in grupos.values():
        g["reentrada_segura_hora"] = _calc_reentrada_hora(g["hora_programada"], g["max_reentrada_h"])
        tanques.append(g)

    return {"total": len(tanques), "tanques": tanques}


def generar_orden_almacen_mipe(
    db: Session,
    sede_id: str = "CH",
    semana: str = "",
) -> dict[str, Any]:
    ensure_mipe_pro_tables(db)
    sede = (sede_id or "CH").strip().upper()
    sem_f = (semana or "").strip()

    sql = """
        SELECT producto_ingrediente, COALESCE(frac_irac, ''), bloque,
               COALESCE(cantidad_producto, 0), COALESCE(volumen_agua_l, 0),
               fecha_programada, COALESCE(semana_aplicacion, ''),
               COALESCE(objetivo_plaga, ''), COALESCE(periodo_reentrada_h, 4.0)
        FROM campo_aspersion_mipe
        WHERE sede_id = :sede AND estado = 'PROGRAMADA'
    """
    params: dict[str, Any] = {"sede": sede}
    if sem_f:
        sql += " AND semana_aplicacion = :sem"
        params["sem"] = sem_f
    sql += " ORDER BY producto_ingrediente ASC"

    rows = db.execute(text(sql), params).fetchall()
    cat_meta = _load_cat_meta(db, sede)
    acc: dict[str, dict[str, Any]] = {}
    for prod, frac, blq, cant, vol, fp, sem_a, plaga, reent in rows:
        key = str(prod or "").strip().upper()
        if not key:
            continue
        ia_val, tox_val, frac_cat, _ = _lookup_cat_meta(cat_meta, str(prod))
        cur = acc.setdefault(key, {
            "producto": str(prod).strip(),
            "frac_irac": str(frac or "").strip() or frac_cat,
            "ingrediente_activo": ia_val,
            "categoria_toxicologica": tox_val,
            "cantidad_total": 0.0,
            "ordenes": 0,
            "bloques": set(),
            "fechas": set(),
            "objetivos": set(),
            "reentrada_h": 0.0,
        })
        cur["cantidad_total"] += float(cant or 0.0)
        cur["ordenes"] += 1
        cur["reentrada_h"] = max(cur["reentrada_h"], float(reent or 4.0))
        if blq:
            cur["bloques"].add(str(blq))
        if fp:
            cur["fechas"].add(str(fp))
        if plaga:
            cur["objetivos"].add(str(plaga).strip())

    items = [
        {
            "producto": v["producto"],
            "frac_irac": v["frac_irac"],
            "ingrediente_activo": v["ingrediente_activo"],
            "categoria_toxicologica": v["categoria_toxicologica"],
            "cantidad_total": round(v["cantidad_total"], 2),
            "ordenes": v["ordenes"],
            "bloques": ", ".join(sorted(v["bloques"])),
            "fechas": ", ".join(sorted(v["fechas"])),
            "objetivos": ", ".join(sorted(v["objetivos"])),
            "reentrada_h": int(v["reentrada_h"]) if v["reentrada_h"] == int(v["reentrada_h"]) else round(v["reentrada_h"], 1),
        }
        for v in acc.values()
    ]
    return {"total_productos": len(items), "semana": sem_f, "items": items}


def exportar_almacen_mipe_excel(db: Session, sede_id: str = "CH", semana: str = "") -> tuple[bytes, str]:
    sede = (sede_id or "CH").strip().upper()
    alm = generar_orden_almacen_mipe(db, sede_id=sede, semana=semana)
    tanques = listar_tanques_mipe(db, sede_id=sede).get("tanques") or []
    df_alm = pd.DataFrame(alm.get("items") or [], columns=["producto", "frac_irac", "cantidad_total", "ordenes", "bloques", "fechas"])
    df_tan = pd.DataFrame([
        {
            "mezcla_id": t["mezcla_id"],
            "fecha": t["fecha_programada"],
            "hora": t["hora_programada"],
            "bloque": t["bloque"],
            "camas": t["num_camas"],
            "volumen_agua_l": t["volumen_agua_l"],
            "equipo": t["equipo"],
            "reentrada_segura": t["reentrada_segura_hora"],
            "estado": t["estado"],
            "productos": " + ".join(p["producto"] for p in t["productos"]),
        }
        for t in tanques if t["estado"] == "PROGRAMADA"
    ])
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df_alm.to_excel(writer, index=False, sheet_name="Orden_Almacen")
        df_tan.to_excel(writer, index=False, sheet_name="Detalle_Tanques")
    return buf.getvalue(), f"Orden_Almacen_MIPE_{sede}.xlsx"
