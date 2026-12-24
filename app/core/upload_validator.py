import io
import os
from pathlib import Path
from typing import Tuple

import pandas as pd
from fastapi import HTTPException, UploadFile
from sqlalchemy import text
from sqlalchemy.orm import Session


async def validar_y_leer_upload(
    file: UploadFile,
    allowed_exts: Tuple[str, ...] = (".xlsx", ".xls"),
    max_mb: int = 25,
) -> bytes:
    """Valida extensión, contenido no vacío y tamaño máximo de un archivo subido."""
    fname = str(getattr(file, "filename", "") or "").strip()
    ext = Path(fname).suffix.lower()
    if not ext or ext not in allowed_exts:
        permitidas = ", ".join(allowed_exts)
        raise HTTPException(
            status_code=400,
            detail=f"Formato no permitido ({ext or 'sin extensión'}). Extensiones válidas: {permitidas}.",
        )
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail=f"El archivo '{fname}' está vacío.")
    max_bytes = max(1, int(max_mb)) * 1024 * 1024
    if len(content) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"El archivo '{fname}' excede el límite permitido de {max_mb} MB.",
        )
    return content


def previsualizar_excel(content: bytes, filename: str) -> dict:
    """Inspecciona hojas, filas y columnas en memoria sin mutar la base de datos."""
    buf = io.BytesIO(content)
    hojas = []
    df = None
    try:
        xl = pd.ExcelFile(buf)
        hojas = list(xl.sheet_names)
        if hojas:
            df = xl.parse(hojas[0])
    except Exception:
        try:
            buf.seek(0)
            dfs = pd.read_html(buf)
            if dfs:
                df = dfs[0]
                hojas = ["HTML_Table_1"]
        except Exception as exc:
            raise ValueError(f"No se pudo leer '{filename}' como Excel/tabla válida: {exc}")

    cols = [str(c) for c in (df.columns.tolist() if df is not None else [])][:25]
    filas = int(len(df)) if df is not None else 0
    return {
        "ok": True,
        "archivo": filename,
        "tamano_kb": round(len(content) / 1024.0, 1),
        "hojas": hojas[:10],
        "filas": filas,
        "columnas": cols,
    }


def obtener_estado_ingestas(db: Session) -> list[dict]:
    """Retorna resumen consolidado de frescura de fuentes SSOT desde SQLite y manifiesto."""
    manifest_map: dict[str, dict] = {}
    try:
        rows = db.execute(
            text(
                """
                SELECT modulo, filename, filas_procesadas, uploaded_at
                FROM ingestas_manifest
                ORDER BY id DESC
                """
            )
        ).fetchall()
        for tipo, nom, filas, fc in rows:
            k = str(tipo or "").strip().lower()
            if k and k not in manifest_map:
                manifest_map[k] = {
                    "archivo": str(nom or "-"),
                    "filas": int(filas or 0),
                    "fecha_carga": str(fc or "-"),
                }
    except Exception:
        pass

    def _query_stat(sql: str):
        try:
            r = db.execute(text(sql)).fetchone()
            return (int(r[0] or 0), str(r[1] or "-")) if r else (0, "-")
        except Exception:
            return (0, "-")

    cnt_siem, max_siem = _query_stat("SELECT COUNT(*), COALESCE(MAX(fecha_siembra), '-') FROM siembras")
    cnt_rec_cama, max_rec_cama = _query_stat("SELECT COUNT(*), COALESCE(MAX(fecha), '-') FROM recepcion_diaria_cama")
    cnt_rec_pos, max_rec_pos = _query_stat("SELECT COUNT(*), COALESCE(MAX(fecha), '-') FROM recepcion_diaria_poscosecha")
    cnt_pil, max_pil = _query_stat("SELECT COUNT(*), COALESCE(MAX(fecha_siembra), '-') FROM ciclos_piloto")
    cnt_ped, max_ped = _query_stat("SELECT COUNT(*), COALESCE(MAX(semana_pedido), '-') FROM pedidos_consolidados")
    cnt_pres, max_pres = _query_stat("SELECT COUNT(*), COALESCE(MAX(anio), '-') FROM presupuesto_produccion")
    _, pres_updated = _query_stat("SELECT COUNT(*), COALESCE(MAX(updated_at), '-') FROM presupuesto_produccion")

    m_siem = manifest_map.get("siembra_activa", {})
    m_rec = manifest_map.get("recepcion_diaria", {})
    m_pil = manifest_map.get("camas_piloto", {})
    m_ped = manifest_map.get("pedido_consolidado", {})
    m_pres = manifest_map.get("presupuesto", {})

    return [
        {
            "fuente": "Siembra Actual",
            "clave": "siembra_activa",
            "archivo": m_siem.get("archivo", "siembra_activa.xlsx"),
            "fecha_carga": m_siem.get("fecha_carga", "-"),
            "ultimo_dato": max_siem,
            "registros": cnt_siem,
            "ruta_ui": "/capacidad-ocupacion",
        },
        {
            "fuente": "Recepción Diaria",
            "clave": "recepcion_diaria",
            "archivo": m_rec.get("archivo", "recepcion_diaria"),
            "fecha_carga": m_rec.get("fecha_carga", "-"),
            "ultimo_dato": max_rec_cama if max_rec_cama != "-" else max_rec_pos,
            "registros": cnt_rec_cama or cnt_rec_pos,
            "ruta_ui": "/corte-diario",
        },
        {
            "fuente": "Camas Piloto",
            "clave": "camas_piloto",
            "archivo": m_pil.get("archivo", "-"),
            "fecha_carga": m_pil.get("fecha_carga", "-"),
            "ultimo_dato": max_pil,
            "registros": cnt_pil or m_pil.get("filas", 0),
            "ruta_ui": "/precision-calibracion",
        },
        {
            "fuente": "Pedido Consolidado MVA",
            "clave": "pedido_consolidado",
            "archivo": m_ped.get("archivo", "SQLite SSOT"),
            "fecha_carga": m_ped.get("fecha_carga", "-"),
            "ultimo_dato": max_ped,
            "registros": cnt_ped,
            "ruta_ui": "/pedido-mva",
        },
        {
            "fuente": "Presupuesto Comercial",
            "clave": "presupuesto",
            "archivo": m_pres.get("archivo", "SQLite SSOT"),
            "fecha_carga": m_pres.get("fecha_carga") or pres_updated or "-",
            "ultimo_dato": max_pres,
            "registros": cnt_pres,
            "ruta_ui": "/dashboard-sop",
        },
    ]
