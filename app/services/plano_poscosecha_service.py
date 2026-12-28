"""Servicio de Plano de Siembras Vivo (CRUD cama a cama) y Poscosecha Operativa (Exportable vs. Nacional)."""
from datetime import date, datetime
import io
from typing import Any, Optional

import pandas as pd
from sqlalchemy import text
from sqlalchemy.orm import Session


def ensure_plano_poscosecha_tables(db: Session) -> None:
    """Crea de forma idempotente las tablas auxiliares de manejo por cama y poscosecha diaria."""
    db.execute(text("""
        CREATE TABLE IF NOT EXISTS siembra_manejo_cama (
            siembra_id INTEGER PRIMARY KEY,
            pinch VARCHAR(40) DEFAULT '',
            noches_luz INTEGER DEFAULT 0,
            observaciones TEXT DEFAULT '',
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """))
    db.execute(text("""
        CREATE TABLE IF NOT EXISTS poscosecha_clasificacion_diaria (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sede_id VARCHAR(20) NOT NULL DEFAULT 'CH',
            fecha VARCHAR(20) NOT NULL,
            bloque VARCHAR(20) NOT NULL,
            variedad VARCHAR(120) NOT NULL,
            tallos_recepcion INTEGER NOT NULL DEFAULT 0,
            tallos_exportables INTEGER NOT NULL DEFAULT 0,
            tallos_nacional INTEGER NOT NULL DEFAULT 0,
            pct_nacional REAL NOT NULL DEFAULT 0.0,
            observaciones TEXT DEFAULT '',
            registrado_por VARCHAR(80) DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """))
    db.commit()


def _parse_iso_date(val: Any) -> date:
    if isinstance(val, date) and not isinstance(val, datetime):
        return val
    s = str(val or "").strip()[:10]
    if not s:
        return date.today()
    return date.fromisoformat(s)


# ---------------------------------------------------------------------------
# 1. Plano de Siembras Vivo (CRUD cama a cama sobre `siembras`)
# ---------------------------------------------------------------------------

def listar_plano_vivo(
    db: Session,
    *,
    sede_id: str = "CH",
    bloque: Optional[str] = None,
    q: Optional[str] = None,
    solo_activas: bool = True,
) -> dict[str, Any]:
    from app.models.models import CapacidadBloque, EstadoSiembra, Siembra, Ubicacion, Variedad

    ensure_plano_poscosecha_tables(db)
    sede = (sede_id or "CH").strip().upper()

    manejo_rows = db.execute(text("SELECT siembra_id, pinch, noches_luz, observaciones FROM siembra_manejo_cama")).fetchall()
    manejo_map = {
        int(r[0]): {"pinch": r[1] or "", "noches_luz": int(r[2] or 0), "observaciones": r[3] or ""}
        for r in manejo_rows
    }

    query = (
        db.query(Siembra, Ubicacion, Variedad)
        .join(Ubicacion, Siembra.ubicacion_id == Ubicacion.id)
        .join(Variedad, Siembra.variedad_id == Variedad.id)
    )
    if sede != "ALL":
        query = query.filter(Ubicacion.sede == sede)
    if solo_activas:
        query = query.filter(Siembra.estado != EstadoSiembra.TERMINADO)
    if bloque and bloque.strip().upper() not in ("", "TODOS", "TODAS"):
        query = query.filter(Ubicacion.bloque == bloque.strip().upper())

    rows = query.order_by(Ubicacion.bloque.asc(), Ubicacion.nave.asc(), Ubicacion.cama.asc(), Siembra.id.desc()).limit(300).all()

    q_low = (q or "").strip().lower()
    items = []
    camas_set = set()
    tot_plantas = 0
    tot_area = 0.0

    for s, u, v in rows:
        if q_low and (
            q_low not in str(v.nombre or "").lower()
            and q_low not in str(u.cama or "").lower()
            and q_low not in str(u.bloque or "").lower()
        ):
            continue
        m_info = manejo_map.get(int(s.id), {"pinch": "", "noches_luz": 0, "observaciones": ""})
        vivas = max(0, int(s.plantas_sembradas or 0) - int(s.plantas_muertas or 0))
        if s.estado != EstadoSiembra.TERMINADO:
            camas_set.add(f"{u.bloque}-{u.nave}-{u.lado}-{u.cama}")
            tot_plantas += vivas
            tot_area += float(s.area_m2 or u.area_m2 or 0.0)
        items.append({
            "id": int(s.id),
            "sede": u.sede,
            "bloque": u.bloque,
            "nave": u.nave,
            "lado": u.lado,
            "cama": u.cama,
            "variedad": v.nombre,
            "flor": v.flor,
            "color": v.color,
            "fecha_siembra": s.fecha_siembra.isoformat() if s.fecha_siembra else "",
            "area_m2": round(float(s.area_m2 or u.area_m2 or 0.0), 2),
            "plantas_sembradas": int(s.plantas_sembradas or 0),
            "plantas_muertas": int(s.plantas_muertas or 0),
            "plantas_vivas": vivas,
            "estado": s.estado.value if hasattr(s.estado, "value") else str(s.estado),
            "pinch": m_info["pinch"],
            "noches_luz": m_info["noches_luz"],
            "observaciones": m_info["observaciones"],
        })

    from app.services.variedad_service import obtener_nombres_variedades_operativas_sede

    bloques = [str(r[0]) for r in db.query(CapacidadBloque.bloque).order_by(CapacidadBloque.bloque.asc()).all() if r[0]]
    if not bloques:
        bloques = sorted({str(u.bloque) for _, u, _ in rows if u.bloque}) or ["01"]
    variedades = obtener_nombres_variedades_operativas_sede(db, sede)

    return {
        "kpis": {
            "siembras_listadas": len(items),
            "camas_ocupadas": len(camas_set),
            "plantas_vivas": tot_plantas,
            "area_sembrada_m2": round(tot_area, 1),
        },
        "sede": sede,
        "bloques": bloques,
        "variedades": variedades,
        "items": items,
    }


def crear_siembra_plano_vivo(db: Session, payload: dict[str, Any], sede_id: str = "CH") -> int:
    from app.models.models import EstadoSiembra, Siembra, Ubicacion, Variedad

    ensure_plano_poscosecha_tables(db)
    sede = (sede_id or "CH").strip().upper()
    bloque = str(payload.get("bloque") or "").strip().upper()
    nave = str(payload.get("nave") or "01").strip().zfill(2)
    lado = str(payload.get("lado") or "A").strip().upper()[:1] or "A"
    cama = str(payload.get("cama") or "").strip()
    variedad_nom = str(payload.get("variedad") or "").strip()
    if not bloque or not cama or not variedad_nom:
        raise ValueError("Bloque, cama y variedad son requeridos.")

    fecha_s = _parse_iso_date(payload.get("fecha_siembra"))
    plantas = max(0, int(payload.get("plantas_sembradas") or 0))
    area_m2 = max(0.0, float(payload.get("area_m2") or 36.0))
    pinch = str(payload.get("pinch") or "").strip()
    noches_luz = max(0, int(payload.get("noches_luz") or 0))
    obs = str(payload.get("observaciones") or "").strip()

    ubi = db.query(Ubicacion).filter(
        Ubicacion.sede == sede,
        Ubicacion.bloque == bloque,
        Ubicacion.nave == nave,
        Ubicacion.lado == lado,
        Ubicacion.cama == cama,
    ).first()
    if not ubi:
        ubi = Ubicacion(
            sede=sede, bloque=bloque, nave=nave, lado=lado, cama=cama,
            area_m2=area_m2, capacidad_plantas=max(plantas, int(area_m2 * 87)),
        )
        db.add(ubi)
        db.flush()

    var = db.query(Variedad).filter(Variedad.nombre.ilike(variedad_nom)).first()
    if not var:
        var = Variedad(nombre=variedad_nom, flor="Otro", color="Genérico", aprov_pp=1.0, activo=True)
        db.add(var)
        db.flush()

    siembra = Siembra(
        ubicacion_id=ubi.id,
        variedad_id=var.id,
        fecha_siembra=fecha_s,
        area_m2=area_m2,
        plantas_sembradas=plantas,
        plantas_muertas=0,
        estado=EstadoSiembra.EN_PRODUCCION,
    )
    db.add(siembra)
    db.flush()

    db.execute(text("""
        INSERT INTO siembra_manejo_cama (siembra_id, pinch, noches_luz, observaciones)
        VALUES (:sid, :pinch, :nl, :obs)
        ON CONFLICT(siembra_id) DO UPDATE SET
            pinch = excluded.pinch,
            noches_luz = excluded.noches_luz,
            observaciones = excluded.observaciones,
            updated_at = CURRENT_TIMESTAMP
    """), {"sid": int(siembra.id), "pinch": pinch, "nl": noches_luz, "obs": obs})
    db.commit()
    return int(siembra.id)


def editar_siembra_plano_vivo(db: Session, siembra_id: int, payload: dict[str, Any]) -> bool:
    from app.models.models import Siembra, Variedad

    ensure_plano_poscosecha_tables(db)
    s = db.query(Siembra).filter(Siembra.id == int(siembra_id)).first()
    if not s:
        return False

    if payload.get("variedad"):
        v_nom = str(payload["variedad"]).strip()
        var = db.query(Variedad).filter(Variedad.nombre.ilike(v_nom)).first()
        if not var:
            var = Variedad(nombre=v_nom, flor="Otro", color="Genérico", aprov_pp=1.0, activo=True)
            db.add(var)
            db.flush()
        s.variedad_id = var.id
    if payload.get("fecha_siembra"):
        s.fecha_siembra = _parse_iso_date(payload["fecha_siembra"])
    if "plantas_sembradas" in payload and payload["plantas_sembradas"] is not None:
        s.plantas_sembradas = max(0, int(payload["plantas_sembradas"]))
    if "plantas_muertas" in payload and payload["plantas_muertas"] is not None:
        s.plantas_muertas = max(0, int(payload["plantas_muertas"]))
    if "area_m2" in payload and payload["area_m2"] is not None:
        s.area_m2 = max(0.0, float(payload["area_m2"]))

    cur_m = db.execute(
        text("SELECT pinch, noches_luz, observaciones FROM siembra_manejo_cama WHERE siembra_id = :sid"),
        {"sid": int(siembra_id)},
    ).fetchone()
    pinch = str(payload.get("pinch") if "pinch" in payload else (cur_m[0] if cur_m else "") or "").strip()
    noches_luz = int(payload.get("noches_luz") if "noches_luz" in payload and payload["noches_luz"] is not None else (cur_m[1] if cur_m else 0))
    obs = str(payload.get("observaciones") if "observaciones" in payload else (cur_m[2] if cur_m else "") or "").strip()

    db.execute(text("""
        INSERT INTO siembra_manejo_cama (siembra_id, pinch, noches_luz, observaciones)
        VALUES (:sid, :pinch, :nl, :obs)
        ON CONFLICT(siembra_id) DO UPDATE SET
            pinch = excluded.pinch,
            noches_luz = excluded.noches_luz,
            observaciones = excluded.observaciones,
            updated_at = CURRENT_TIMESTAMP
    """), {"sid": int(siembra_id), "pinch": pinch, "nl": max(0, noches_luz), "obs": obs})
    db.commit()
    return True


def cerrar_siembra_plano_vivo(db: Session, siembra_id: int) -> bool:
    from app.models.models import EstadoSiembra, Siembra

    s = db.query(Siembra).filter(Siembra.id == int(siembra_id)).first()
    if not s:
        return False
    s.estado = EstadoSiembra.TERMINADO
    db.commit()
    return True


# ---------------------------------------------------------------------------
# 2. Poscosecha Operativa (Exportable vs. Nacional + Productividad/m²)
# ---------------------------------------------------------------------------

def listar_poscosecha_operativa(db: Session, sede_id: str = "CH") -> dict[str, Any]:
    from app.models.config_models import SedeConfig
    from app.models.models import CapacidadBloque, Variedad

    ensure_plano_poscosecha_tables(db)
    sede = (sede_id or "CH").strip().upper()
    rows = db.execute(text("""
        SELECT id, fecha, bloque, variedad, tallos_recepcion, tallos_exportables,
               tallos_nacional, pct_nacional, observaciones, registrado_por
        FROM poscosecha_clasificacion_diaria
        WHERE sede_id = :sede
        ORDER BY fecha DESC, id DESC
        LIMIT 150
    """), {"sede": sede}).fetchall()

    items = []
    tot_rec = 0
    tot_exp = 0
    tot_nac = 0
    fechas = set()
    for rid, fch, blq, var, rec, exp, nac, pct_n, obs, usr in rows:
        r_i = int(rec or 0)
        e_i = int(exp or 0)
        n_i = int(nac or 0)
        tot_rec += r_i
        tot_exp += e_i
        tot_nac += n_i
        if fch:
            fechas.add(fch)
        items.append({
            "id": rid,
            "fecha": fch,
            "bloque": blq,
            "variedad": var,
            "tallos_recepcion": r_i,
            "tallos_exportables": e_i,
            "tallos_nacional": n_i,
            "pct_nacional": round(float(pct_n or 0.0), 1),
            "observaciones": obs or "",
            "registrado_por": usr or "",
        })

    pct_nac_global = round((tot_nac * 100.0 / tot_rec), 1) if tot_rec > 0 else 0.0
    pct_exp_global = round((tot_exp * 100.0 / tot_rec), 1) if tot_rec > 0 else 0.0

    sede_cfg = db.query(SedeConfig).filter(SedeConfig.codigo == sede).first() or db.query(SedeConfig).first()
    area_m2 = float(getattr(sede_cfg, "area_productiva_actual_m2", 0.0) or 0.0) if sede_cfg else 0.0
    if area_m2 <= 0:
        area_m2 = sum(float(r[0] or 0.0) for r in db.query(CapacidadBloque.area_productiva_m2).all())

    dias_unicos = max(1, len(fechas))
    prod_exp_anual = round(((tot_exp / dias_unicos) * 365.0 / area_m2), 1) if (area_m2 > 0 and tot_exp > 0) else 0.0

    from app.services.variedad_service import obtener_nombres_variedades_operativas_sede

    bloques = [str(r[0]) for r in db.query(CapacidadBloque.bloque).order_by(CapacidadBloque.bloque.asc()).all() if r[0]] or ["01"]
    variedades = obtener_nombres_variedades_operativas_sede(db, sede)

    return {
        "kpis": {
            "registros": len(items),
            "tallos_recepcion": tot_rec,
            "tallos_exportables": tot_exp,
            "tallos_nacional": tot_nac,
            "pct_nacional": pct_nac_global,
            "pct_exportable": pct_exp_global,
            "area_productiva_m2": round(area_m2, 1),
            "productividad_exportable_m2_anual": prod_exp_anual,
        },
        "bloques": bloques,
        "variedades": variedades,
        "items": items,
    }


def registrar_poscosecha_diaria(db: Session, payload: dict[str, Any], sede_id: str = "CH", actor: str = "") -> int:
    ensure_plano_poscosecha_tables(db)
    sede = (sede_id or "CH").strip().upper()
    fecha_str = str(payload.get("fecha") or date.today().isoformat()).strip()
    bloque = str(payload.get("bloque") or "").strip().upper()
    variedad = str(payload.get("variedad") or "").strip()
    if not bloque or not variedad:
        raise ValueError("Bloque y variedad son requeridos.")

    rec = max(0, int(payload.get("tallos_recepcion") or 0))
    exp = max(0, int(payload.get("tallos_exportables") or 0))
    if "tallos_nacional" in payload and payload["tallos_nacional"] is not None:
        nac = max(0, int(payload["tallos_nacional"]))
    else:
        nac = max(0, rec - exp)
    if rec == 0 and (exp + nac) > 0:
        rec = exp + nac
    pct_nac = round((nac * 100.0 / rec), 1) if rec > 0 else 0.0
    obs = str(payload.get("observaciones") or "").strip()

    res = db.execute(text("""
        INSERT INTO poscosecha_clasificacion_diaria (
            sede_id, fecha, bloque, variedad, tallos_recepcion, tallos_exportables,
            tallos_nacional, pct_nacional, observaciones, registrado_por
        ) VALUES (:sede, :fch, :blq, :var, :rec, :exp, :nac, :pct, :obs, :usr)
    """), {
        "sede": sede, "fch": fecha_str, "blq": bloque, "var": variedad,
        "rec": rec, "exp": exp, "nac": nac, "pct": pct_nac,
        "obs": obs, "usr": actor or "Poscosecha",
    })
    db.commit()
    return int(res.lastrowid or 0)


def exportar_poscosecha_excel(db: Session, sede_id: str = "CH") -> tuple[bytes, str]:
    sede = (sede_id or "CH").strip().upper()
    data = listar_poscosecha_operativa(db, sede_id=sede)
    cols = [
        "fecha", "bloque", "variedad", "tallos_recepcion", "tallos_exportables",
        "tallos_nacional", "pct_nacional", "observaciones", "registrado_por",
    ]
    df_items = pd.DataFrame(data.get("items") or [], columns=cols)
    df_kpis = pd.DataFrame([data.get("kpis") or {}])
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df_items.to_excel(writer, index=False, sheet_name="Poscosecha_Diaria")
        df_kpis.to_excel(writer, index=False, sheet_name="Productividad_KPIs")
    return buf.getvalue(), f"Poscosecha_Operativa_{sede}.xlsx"
