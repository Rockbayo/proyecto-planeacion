"""Servicio de Suite Autónoma de Campo: Mano de Obra (MO), Aspersión/MIPE y Captura Móvil."""
from datetime import date
from typing import Any, Optional

from sqlalchemy import text
from sqlalchemy.orm import Session


def ensure_campo_suite_tables(db: Session) -> None:
    """Crea de forma idempotente las tablas de la Suite Autónoma de Campo en la sede activa."""
    db.execute(text("""
        CREATE TABLE IF NOT EXISTS campo_mano_obra_plan (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sede_id VARCHAR(20) NOT NULL DEFAULT 'CH',
            semana VARCHAR(16) NOT NULL,
            labor VARCHAR(60) NOT NULL,
            operarios_requeridos INTEGER NOT NULL DEFAULT 0,
            operarios_asignados INTEGER NOT NULL DEFAULT 0,
            horas_totales REAL NOT NULL DEFAULT 0.0,
            costo_hora REAL NOT NULL DEFAULT 0.0,
            observaciones TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """))
    db.execute(text("""
        CREATE TABLE IF NOT EXISTS campo_aspersion_mipe (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sede_id VARCHAR(20) NOT NULL DEFAULT 'CH',
            fecha_programada VARCHAR(20) NOT NULL,
            bloque VARCHAR(20) NOT NULL,
            objetivo_plaga VARCHAR(120) NOT NULL,
            producto_ingrediente VARCHAR(160) NOT NULL,
            dosis_ha VARCHAR(60) DEFAULT '',
            volumen_agua_l REAL NOT NULL DEFAULT 0.0,
            responsable VARCHAR(100) DEFAULT '',
            estado VARCHAR(24) NOT NULL DEFAULT 'PROGRAMADA',
            fecha_ejecucion VARCHAR(20) DEFAULT '',
            observaciones TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """))
    db.execute(text("""
        CREATE TABLE IF NOT EXISTS campo_captura_movil (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sede_id VARCHAR(20) NOT NULL DEFAULT 'CH',
            tipo VARCHAR(24) NOT NULL DEFAULT 'CORTE_DIARIO',
            fecha VARCHAR(20) NOT NULL,
            bloque VARCHAR(20) NOT NULL,
            nave VARCHAR(20) DEFAULT '',
            lado VARCHAR(10) DEFAULT '',
            cama VARCHAR(20) DEFAULT '',
            variedad VARCHAR(120) NOT NULL,
            tallos_cosechados INTEGER NOT NULL DEFAULT 0,
            tallos_descarte INTEGER NOT NULL DEFAULT 0,
            causal_merma VARCHAR(80) DEFAULT '',
            registrado_por VARCHAR(80) DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """))
    db.commit()


# ---------------------------------------------------------------------------
# 1. Mano de Obra (MO)
# ---------------------------------------------------------------------------

def listar_mano_obra_campo(db: Session, sede_id: str = "CH") -> dict[str, Any]:
    ensure_campo_suite_tables(db)
    sede = (sede_id or "CH").strip().upper()
    rows = db.execute(text("""
        SELECT id, semana, labor, operarios_requeridos, operarios_asignados, horas_totales, costo_hora, observaciones
        FROM campo_mano_obra_plan
        WHERE sede_id = :sede
        ORDER BY semana DESC, id DESC
        LIMIT 100
    """), {"sede": sede}).fetchall()

    items = []
    tot_horas = 0.0
    tot_req = 0
    tot_asig = 0
    tot_costo = 0.0
    for rid, sem, lab, op_req, op_asig, hrs, ch, obs in rows:
        h = float(hrs or 0.0)
        c = float(ch or 0.0)
        req = int(op_req or 0)
        asig = int(op_asig or 0)
        tot_horas += h
        tot_req += req
        tot_asig += asig
        tot_costo += h * c
        items.append({
            "id": rid,
            "semana": sem,
            "labor": lab,
            "operarios_requeridos": req,
            "operarios_asignados": asig,
            "brecha_operarios": asig - req,
            "horas_totales": round(h, 1),
            "costo_hora": round(c, 2),
            "costo_estimado": round(h * c, 0),
            "observaciones": obs or "",
        })

    return {
        "kpis": {
            "registros": len(items),
            "horas_totales": round(tot_horas, 1),
            "operarios_requeridos": tot_req,
            "operarios_asignados": tot_asig,
            "brecha_operarios": tot_asig - tot_req,
            "costo_estimado": round(tot_costo, 0),
        },
        "items": items,
    }


def guardar_mano_obra_campo(db: Session, payload: dict[str, Any], sede_id: str = "CH") -> int:
    ensure_campo_suite_tables(db)
    sede = (sede_id or "CH").strip().upper()
    semana = str(payload.get("semana") or "").strip().upper()
    labor = str(payload.get("labor") or "").strip()
    if not semana or not labor:
        raise ValueError("Semana y labor son requeridos.")

    op_req = max(0, int(payload.get("operarios_requeridos") or 0))
    op_asig = max(0, int(payload.get("operarios_asignados") or 0))
    horas = max(0.0, float(payload.get("horas_totales") or 0.0))
    costo_h = max(0.0, float(payload.get("costo_hora") or 0.0))
    obs = str(payload.get("observaciones") or "").strip()

    res = db.execute(text("""
        INSERT INTO campo_mano_obra_plan (
            sede_id, semana, labor, operarios_requeridos, operarios_asignados, horas_totales, costo_hora, observaciones
        ) VALUES (:sede, :sem, :lab, :req, :asig, :hrs, :ch, :obs)
    """), {
        "sede": sede, "sem": semana, "lab": labor,
        "req": op_req, "asig": op_asig, "hrs": horas, "ch": costo_h, "obs": obs,
    })
    db.commit()
    return int(res.lastrowid or 0)


def eliminar_mano_obra_campo(db: Session, item_id: int, sede_id: str = "CH") -> bool:
    ensure_campo_suite_tables(db)
    sede = (sede_id or "CH").strip().upper()
    res = db.execute(
        text("DELETE FROM campo_mano_obra_plan WHERE id = :id AND sede_id = :sede"),
        {"id": int(item_id), "sede": sede},
    )
    db.commit()
    return (res.rowcount or 0) > 0


# ---------------------------------------------------------------------------
# 2. Planes de Aspersión / MIPE
# ---------------------------------------------------------------------------

def listar_mipe_campo(db: Session, sede_id: str = "CH") -> dict[str, Any]:
    ensure_campo_suite_tables(db)
    sede = (sede_id or "CH").strip().upper()
    rows = db.execute(text("""
        SELECT id, fecha_programada, bloque, objetivo_plaga, producto_ingrediente,
               dosis_ha, volumen_agua_l, responsable, estado, fecha_ejecucion, observaciones
        FROM campo_aspersion_mipe
        WHERE sede_id = :sede
        ORDER BY fecha_programada DESC, id DESC
        LIMIT 120
    """), {"sede": sede}).fetchall()

    items = []
    prog = apl = canc = 0
    for rid, fp, blq, plaga, prod, dosis, vol, resp, est, fe, obs in rows:
        est_u = str(est or "PROGRAMADA").upper()
        if est_u == "APLICADA":
            apl += 1
        elif est_u == "CANCELADA":
            canc += 1
        else:
            prog += 1
        items.append({
            "id": rid,
            "fecha_programada": fp,
            "bloque": blq,
            "objetivo_plaga": plaga,
            "producto_ingrediente": prod,
            "dosis_ha": dosis or "",
            "volumen_agua_l": float(vol or 0.0),
            "responsable": resp or "",
            "estado": est_u,
            "fecha_ejecucion": fe or "",
            "observaciones": obs or "",
        })

    activas = prog + apl
    cumpl = round((apl * 100.0 / activas), 1) if activas > 0 else 100.0
    bloques = _listar_bloques_sede(db)
    bloques_info = _resumen_bloques_siembra(db, sede, bloques)

    return {
        "kpis": {
            "total": len(items),
            "programadas": prog,
            "aplicadas": apl,
            "canceladas": canc,
            "cumplimiento_pct": cumpl,
        },
        "bloques": bloques,
        "bloques_info": bloques_info,
        "items": items,
    }


def _resumen_bloques_siembra(db: Session, sede: str, bloques: list[str]) -> dict[str, dict[str, Any]]:
    """Conecta el Plano de Siembras Vivo (siembras + ubicaciones) y capacidad_bloques con MIPE."""
    import logging
    from datetime import datetime as _dt
    out: dict[str, dict[str, Any]] = {b: {"camas_sembradas": 0, "edad_sem": 4} for b in bloques}
    try:
        for b_row in db.execute(text("SELECT bloque, camas FROM capacidad_bloques")).fetchall():
            b_k = str(b_row[0] or "").strip().upper()
            if b_k in out and b_row[1]:
                out[b_k]["camas_totales"] = int(b_row[1])

        sql = """
            SELECT u.bloque, u.nave, u.lado, u.cama, s.fecha_siembra
            FROM siembras s
            JOIN ubicaciones u ON s.ubicacion_id = u.id
            WHERE UPPER(COALESCE(s.estado, '')) != 'ERRADICADA'
        """
        params: dict[str, Any] = {}
        if sede and sede != "ALL":
            sql += " AND UPPER(COALESCE(u.sede, 'CH')) = :sede"
            params["sede"] = sede

        hoy = date.today()
        por_blq: dict[str, dict[str, Any]] = {}
        for blq, nav, lad, cam, fs in db.execute(text(sql), params).fetchall():
            raw_b = str(blq or "").strip().upper()
            if not raw_b or raw_b == "NAN":
                continue
            if raw_b.endswith(".0") and raw_b[:-2].isdigit():
                raw_b = raw_b[:-2]
            bk = raw_b.zfill(2) if raw_b.isdigit() else raw_b
            acc = por_blq.setdefault(bk, {"camas": set(), "dias": []})
            acc["camas"].add(f"{nav}-{lad}-{cam}")
            if fs:
                fs_d = fs if isinstance(fs, date) else _dt.strptime(str(fs)[:10], "%Y-%m-%d").date()
                delta = (hoy - fs_d).days
                if 0 <= delta <= 365:
                    acc["dias"].append(delta)

        for bk, acc in por_blq.items():
            info = out.setdefault(bk, {"camas_sembradas": 0, "edad_sem": 4})
            info["camas_sembradas"] = len(acc["camas"])
            if acc["dias"]:
                avg_d = sum(acc["dias"]) / len(acc["dias"])
                info["edad_sem"] = max(1, int(round(avg_d / 7.0)))
    except Exception as exc:
        logging.getLogger("sop.api").debug(f"Resumen bloques siembra MIPE fallback: {exc}")
    return out


def crear_orden_mipe(db: Session, payload: dict[str, Any], sede_id: str = "CH") -> int:
    ensure_campo_suite_tables(db)
    sede = (sede_id or "CH").strip().upper()
    fecha_prog = str(payload.get("fecha_programada") or date.today().isoformat()).strip()
    bloque = str(payload.get("bloque") or "").strip().upper()
    plaga = str(payload.get("objetivo_plaga") or "").strip()
    producto = str(payload.get("producto_ingrediente") or "").strip()
    if not bloque or not plaga or not producto:
        raise ValueError("Bloque, objetivo/plaga y producto son requeridos.")

    dosis = str(payload.get("dosis_ha") or "").strip()
    vol = max(0.0, float(payload.get("volumen_agua_l") or 0.0))
    resp = str(payload.get("responsable") or "").strip()
    obs = str(payload.get("observaciones") or "").strip()

    res = db.execute(text("""
        INSERT INTO campo_aspersion_mipe (
            sede_id, fecha_programada, bloque, objetivo_plaga, producto_ingrediente,
            dosis_ha, volumen_agua_l, responsable, estado, observaciones
        ) VALUES (:sede, :fp, :blq, :plaga, :prod, :dosis, :vol, :resp, 'PROGRAMADA', :obs)
    """), {
        "sede": sede, "fp": fecha_prog, "blq": bloque, "plaga": plaga,
        "prod": producto, "dosis": dosis, "vol": vol, "resp": resp, "obs": obs,
    })
    db.commit()
    return int(res.lastrowid or 0)


def actualizar_estado_mipe(db: Session, orden_id: int, estado: str, sede_id: str = "CH") -> bool:
    ensure_campo_suite_tables(db)
    sede = (sede_id or "CH").strip().upper()
    est_u = str(estado or "").strip().upper()
    if est_u not in ("PROGRAMADA", "APLICADA", "CANCELADA"):
        raise ValueError("Estado MIPE inválido.")
    fe = date.today().isoformat() if est_u == "APLICADA" else ""
    res = db.execute(text("""
        UPDATE campo_aspersion_mipe
        SET estado = :est, fecha_ejecucion = :fe
        WHERE id = :id AND sede_id = :sede
    """), {"est": est_u, "fe": fe, "id": int(orden_id), "sede": sede})
    db.commit()
    return (res.rowcount or 0) > 0


# ---------------------------------------------------------------------------
# 3. Captura Móvil (Camas Piloto & Corte Diario)
# ---------------------------------------------------------------------------

def listar_capturas_movil(db: Session, sede_id: str = "CH") -> dict[str, Any]:
    from app.models.models import Variedad
    from app.repositories.piloto_repository import CAUSALES_OFICIALES

    ensure_campo_suite_tables(db)
    sede = (sede_id or "CH").strip().upper()
    rows = db.execute(text("""
        SELECT id, tipo, fecha, bloque, nave, lado, cama, variedad,
               tallos_cosechados, tallos_descarte, causal_merma, registrado_por
        FROM campo_captura_movil
        WHERE sede_id = :sede
        ORDER BY fecha DESC, id DESC
        LIMIT 100
    """), {"sede": sede}).fetchall()

    items = []
    tot_cos = 0
    tot_desc = 0
    for rid, tp, fch, blq, nav, lad, cam, var, cos, desc, caus, usr in rows:
        c_int = int(cos or 0)
        d_int = int(desc or 0)
        tot_cos += c_int
        tot_desc += d_int
        items.append({
            "id": rid,
            "tipo": tp,
            "fecha": fch,
            "bloque": blq,
            "nave": nav or "",
            "lado": lad or "",
            "cama": cam or "",
            "variedad": var,
            "tallos_cosechados": c_int,
            "tallos_descarte": d_int,
            "causal_merma": caus or "",
            "registrado_por": usr or "",
        })

    from app.services.variedad_service import obtener_nombres_variedades_operativas_sede

    tot_bruto = tot_cos + tot_desc
    merma_pct = round((tot_desc * 100.0 / tot_bruto), 1) if tot_bruto > 0 else 0.0
    variedades = obtener_nombres_variedades_operativas_sede(db, sede)

    return {
        "kpis": {
            "capturas": len(items),
            "tallos_cosechados": tot_cos,
            "tallos_descarte": tot_desc,
            "merma_pct": merma_pct,
        },
        "bloques": _listar_bloques_sede(db),
        "variedades": variedades,
        "causales": CAUSALES_OFICIALES,
        "items": items,
    }


def registrar_captura_movil(db: Session, payload: dict[str, Any], sede_id: str = "CH", actor: str = "") -> int:
    ensure_campo_suite_tables(db)
    sede = (sede_id or "CH").strip().upper()
    tipo = str(payload.get("tipo") or "CORTE_DIARIO").strip().upper()
    if tipo not in ("CORTE_DIARIO", "PILOTO_CORTE"):
        tipo = "CORTE_DIARIO"
    fecha_str = str(payload.get("fecha") or date.today().isoformat()).strip()
    bloque = str(payload.get("bloque") or "").strip().upper()
    variedad = str(payload.get("variedad") or "").strip()
    if not bloque or not variedad:
        raise ValueError("Bloque y variedad son requeridos.")

    nave = str(payload.get("nave") or "").strip()
    lado = str(payload.get("lado") or "").strip().upper()
    cama = str(payload.get("cama") or "").strip()
    tallos_cos = max(0, int(payload.get("tallos_cosechados") or 0))
    tallos_desc = max(0, int(payload.get("tallos_descarte") or 0))
    causal = str(payload.get("causal_merma") or "").strip()

    res = db.execute(text("""
        INSERT INTO campo_captura_movil (
            sede_id, tipo, fecha, bloque, nave, lado, cama, variedad,
            tallos_cosechados, tallos_descarte, causal_merma, registrado_por
        ) VALUES (:sede, :tp, :fch, :blq, :nav, :lad, :cam, :var, :cos, :desc, :caus, :usr)
    """), {
        "sede": sede, "tp": tipo, "fch": fecha_str, "blq": bloque,
        "nav": nave, "lad": lado, "cam": cama, "var": variedad,
        "cos": tallos_cos, "desc": tallos_desc, "caus": causal, "usr": actor or "Campo",
    })
    db.commit()
    return int(res.lastrowid or 0)


def _listar_bloques_sede(db: Session) -> list[str]:
    from app.models.models import CapacidadBloque
    try:
        rows = db.query(CapacidadBloque.bloque).order_by(CapacidadBloque.bloque.asc()).all()
        blqs = [str(r[0]).strip() for r in rows if r[0]]
        return blqs or ["01"]
    except Exception:
        return ["01"]


def exportar_campo_suite_excel(db: Session, modulo: str = "movil", sede_id: str = "CH") -> tuple[bytes, str]:
    """Exporta a .xlsx los registros de Captura Móvil, Mano de Obra o MIPE de la sede activa."""
    import io
    import pandas as pd

    mod = str(modulo or "movil").strip().lower()
    sede = (sede_id or "CH").strip().upper()
    if mod == "mo":
        data = listar_mano_obra_campo(db, sede_id=sede)
        sheet = "Mano_de_Obra"
        fname = f"Suite_Campo_MO_{sede}.xlsx"
        cols = ["semana", "labor", "operarios_requeridos", "operarios_asignados", "brecha_operarios", "horas_totales", "costo_hora", "costo_estimado", "observaciones"]
    elif mod == "mipe":
        data = listar_mipe_campo(db, sede_id=sede)
        sheet = "Aspersion_MIPE"
        fname = f"Suite_Campo_MIPE_{sede}.xlsx"
        cols = ["fecha_programada", "bloque", "objetivo_plaga", "producto_ingrediente", "dosis_ha", "volumen_agua_l", "responsable", "estado", "fecha_ejecucion"]
    else:
        data = listar_capturas_movil(db, sede_id=sede)
        sheet = "Captura_Movil"
        fname = f"Suite_Campo_Captura_{sede}.xlsx"
        cols = ["fecha", "tipo", "bloque", "nave", "lado", "cama", "variedad", "tallos_cosechados", "tallos_descarte", "causal_merma", "registrado_por"]

    df_items = pd.DataFrame(data.get("items") or [], columns=cols)
    df_kpis = pd.DataFrame([data.get("kpis") or {}])
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df_items.to_excel(writer, index=False, sheet_name=sheet)
        df_kpis.to_excel(writer, index=False, sheet_name="Resumen_KPIs")
    return buf.getvalue(), fname
