"""Generador de plantillas oficiales TerraPlan e importador de estructura física (Bloques/Camas)."""
import io
from datetime import date
from typing import Literal

import pandas as pd
from sqlalchemy.orm import Session

PlantillaTipo = Literal["bloques_camas", "variedades", "siembra_actual", "presupuesto"]

PLANTILLAS_META: dict[str, dict] = {
    "bloques_camas": {
        "filename": "Plantilla_TerraPlan_Bloques_Camas.xlsx",
        "sheet": "Estructura",
    },
    "variedades": {
        "filename": "Plantilla_TerraPlan_Variedades.xlsx",
        "sheet": "Variedades",
    },
    "siembra_actual": {
        "filename": "Plantilla_TerraPlan_Siembra_Actual.xlsx",
        "sheet": "Export",
    },
    "presupuesto": {
        "filename": "Plantilla_TerraPlan_Presupuesto.xlsx",
        "sheet": "Presupuesto",
    },
}


def generar_plantilla_excel(tipo: str, sede_codigo: str = "CH") -> tuple[bytes, str]:
    """Genera un archivo .xlsx limpio con columnas oficiales e instrucciones para el tipo solicitado."""
    key = str(tipo or "").strip().lower()
    if key not in PLANTILLAS_META:
        raise ValueError(f"Tipo de plantilla no soportado: '{tipo}'. Válidos: {', '.join(PLANTILLAS_META)}")

    sede_norm = (sede_codigo or "CH").strip().upper() or "CH"
    meta = PLANTILLAS_META[key]
    buf = io.BytesIO()

    if key == "bloques_camas":
        df = pd.DataFrame([
            {"Bloque": "01", "Nave": "01", "Lado": "A", "Cama": "001", "Area_m2": 36.0, "Es_Comercial": "SI", "Activa": "SI", "Observaciones": "Nave comercial estándar"},
            {"Bloque": "01", "Nave": "01", "Lado": "B", "Cama": "001", "Area_m2": 36.0, "Es_Comercial": "SI", "Activa": "SI", "Observaciones": "Nave comercial estándar"},
            {"Bloque": "INV", "Nave": "01", "Lado": "A", "Cama": "001", "Area_m2": 36.0, "Es_Comercial": "NO", "Activa": "SI", "Observaciones": "Bloque investigación"},
        ])
        guia = [
            ("Bloque", "Código de bloque (ej. 01, 02, INV)"),
            ("Nave", "Número o código de nave dentro del bloque"),
            ("Lado", "Lado de la cama: A o B"),
            ("Cama", "Identificador de cama (ej. 001, 002)"),
            ("Area_m2", "Área neta productiva de la cama en m² (> 0)"),
            ("Es_Comercial", "SI para camas comerciales, NO para I+D / piloto"),
            ("Activa", "SI para camas operativas, NO para camas dadas de baja"),
        ]
    elif key == "variedades":
        df = pd.DataFrame([
            {"Variedad": "Ejemplo White", "Flor": "Daisy", "Color": "Blanco", "Estado": "Activa", "TiempoDeCiclo": 12},
            {"Variedad": "Ejemplo Rose", "Flor": "Cushion", "Color": "Rosado", "Estado": "Activa", "TiempoDeCiclo": 11},
        ])
        guia = [
            ("Variedad", "Nombre único de la variedad"),
            ("Flor", "Especie o tipo de flor (ej. Daisy, Cushion, Rosa, Clavel)"),
            ("Color", "Color comercial (Blanco, Amarillo, Rosado, Rojo, etc.)"),
            ("Estado", "Activa o Inactiva"),
            ("TiempoDeCiclo", "Duración promedio del ciclo en semanas (entero)"),
        ]
    elif key == "siembra_actual":
        hoy = date.today().isoformat()
        df = pd.DataFrame([
            {
                "Sede": sede_norm,
                "Bloque": "01",
                "Nave": "01",
                "Lado": "A",
                "Cama": "001",
                "Área (m2)": 36.0,
                "Variedad": "Ejemplo White",
                "Flor": "Daisy",
                "Color": "Blanco",
                "Fecha de siembra": hoy,
                "Plantas sembradas": 4600,
                "Plantas muertas": 0,
            },
        ])
        guia = [
            ("Sede", f"Código de la finca destino (actual: {sede_norm})"),
            ("Bloque / Nave / Lado / Cama", "Ubicación física exacta de la siembra"),
            ("Área (m2)", "Área sembrada en la cama"),
            ("Variedad / Flor / Color", "Nombre de variedad, especie y color"),
            ("Fecha de siembra", "Formato YYYY-MM-DD"),
            ("Plantas sembradas / muertas", "Conteo entero de plantas"),
        ]
    else:  # presupuesto
        anio = date.today().year
        df = pd.DataFrame([
            {"Año": anio, "Semana": f"{anio}01", "Mes": "Ene", "Holiday": "Everyday", "Unids Semana": 250000},
            {"Año": anio, "Semana": f"{anio}06", "Mes": "Feb", "Holiday": "Valentín", "Unids Semana": 420000},
        ])
        guia = [
            ("Año", "Año fiscal de planeación (ej. 2026)"),
            ("Semana", "Código YYYYWW (ej. 202601)"),
            ("Mes", "Mes abreviado (Ene, Feb, ...)"),
            ("Holiday", "Temporada comercial (Everyday, Valentín, Madres, etc.)"),
            ("Unids Semana", "Meta semanal en unidades de producción (tallos/kg/ramos)"),
        ]

    df_guia = pd.DataFrame(guia, columns=["Columna", "Descripción"])
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name=meta["sheet"])
        df_guia.to_excel(writer, index=False, sheet_name="Instrucciones")

    return buf.getvalue(), meta["filename"]


def _norm_bool_si_no(val: object, default: bool = True) -> bool:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return default
    s = str(val).strip().lower()
    if s in ("no", "0", "false", "f", "n", "inactiva", "baja"):
        return False
    if s in ("si", "sí", "1", "true", "t", "s", "y", "yes", "activa"):
        return True
    return default


def _norm_code_part(val: object, zfill_len: int = 2) -> str:
    s = str(val or "").strip()
    if s.endswith(".0"):
        s = s[:-2]
    if s.isdigit() and zfill_len > 0:
        return s.zfill(zfill_len)
    return s.upper()


def importar_estructura_excel(content: bytes, db: Session, sede_codigo: str = "CH") -> dict:
    """Importa Bloques, Naves, Camas y Áreas hacia `maestro_camas_fisicas`, `capacidad_bloques` y `SedeConfig`."""
    from app.models.config_models import SedeConfig
    from app.models.models import CapacidadBloque, MaestroCamaFisica

    xl = pd.ExcelFile(io.BytesIO(content))
    sheet = "Estructura" if "Estructura" in xl.sheet_names else xl.sheet_names[0]
    df = xl.parse(sheet)
    if df.empty:
        raise ValueError("La hoja de estructura está vacía.")

    col_map: dict[str, str] = {}
    for c in df.columns:
        cl = str(c).strip().lower().replace("á", "a").replace("é", "e").replace("í", "i")
        if "bloque" in cl:
            col_map[c] = "bloque"
        elif "nave" in cl:
            col_map[c] = "nave"
        elif "lado" in cl:
            col_map[c] = "lado"
        elif "cama" in cl:
            col_map[c] = "cama"
        elif "area" in cl:
            col_map[c] = "area_m2"
        elif "comercial" in cl:
            col_map[c] = "es_comercial"
        elif "activa" in cl or "estado" in cl:
            col_map[c] = "activa"
        elif "obs" in cl:
            col_map[c] = "observaciones"
    df = df.rename(columns=col_map)

    requeridas = {"bloque", "nave", "lado", "cama", "area_m2"}
    faltantes = requeridas - set(df.columns)
    if faltantes:
        raise ValueError(f"Faltan columnas requeridas en la plantilla: {', '.join(sorted(faltantes))}")

    sede_norm = (sede_codigo or "CH").strip().upper() or "CH"
    MaestroCamaFisica.__table__.create(bind=db.get_bind(), checkfirst=True)
    CapacidadBloque.__table__.create(bind=db.get_bind(), checkfirst=True)

    camas_rows: list[MaestroCamaFisica] = []
    bloques_acc: dict[str, dict] = {}
    vistos: set[tuple[str, str, str, str]] = set()

    for _, row in df.iterrows():
        if pd.isna(row["bloque"]) or pd.isna(row["cama"]):
            continue
        bloque = _norm_code_part(row["bloque"], 2)
        nave = _norm_code_part(row["nave"], 2) or "01"
        lado = str(row["lado"] or "A").strip().upper()[:1] or "A"
        cama = _norm_code_part(row["cama"], 3)
        if not bloque or not cama:
            continue
        key = (bloque, nave, lado, cama)
        if key in vistos:
            continue
        vistos.add(key)

        area_val = pd.to_numeric(row["area_m2"], errors="coerce")
        area_m2 = round(float(area_val), 3) if pd.notna(area_val) and float(area_val) > 0 else 36.0
        es_com = _norm_bool_si_no(row.get("es_comercial"), default=(bloque != "INV"))
        activa = _norm_bool_si_no(row.get("activa"), default=True)
        obs = str(row.get("observaciones") or "").strip() if "observaciones" in df.columns and pd.notna(row.get("observaciones")) else ""

        camas_rows.append(MaestroCamaFisica(
            sede=sede_norm,
            bloque=bloque,
            nave=nave,
            lado=lado,
            cama=cama,
            cama_id=f"{bloque}-{nave}-{lado}-{cama}",
            area_m2=area_m2,
            activa=1 if activa else 0,
            semana_baja=None if activa else "MANUAL",
        ))

        b_acc = bloques_acc.setdefault(bloque, {
            "naves": set(),
            "camas": 0,
            "area_m2": 0.0,
            "es_comercial": es_com,
            "obs": obs or ("Comercial" if es_com else "Investigación / I+D"),
        })
        b_acc["naves"].add(nave)
        b_acc["camas"] += 1
        b_acc["area_m2"] += area_m2

    if not camas_rows:
        raise ValueError("No se encontraron camas válidas para importar.")

    db.query(MaestroCamaFisica).delete()
    db.query(CapacidadBloque).delete()
    db.bulk_save_objects(camas_rows)

    for blq, info in sorted(bloques_acc.items()):
        area_r = round(float(info["area_m2"]), 3)
        db.add(CapacidadBloque(
            bloque=blq,
            naves=len(info["naves"]),
            camas=int(info["camas"]),
            area_bruta_m2=area_r,
            area_productiva_m2=area_r,
            es_comercial=bool(info["es_comercial"]),
            observaciones=info["obs"],
        ))

    camas_com = sum(1 for c in camas_rows if c.activa and bloques_acc[c.bloque]["es_comercial"])
    camas_inv = sum(1 for c in camas_rows if c.activa and not bloques_acc[c.bloque]["es_comercial"])
    area_com = round(sum(c.area_m2 for c in camas_rows if c.activa and bloques_acc[c.bloque]["es_comercial"]), 2)

    sede_row = db.query(SedeConfig).filter(SedeConfig.codigo == sede_norm).first() or db.query(SedeConfig).first()
    if sede_row:
        sede_row.camas_comerciales_actual = float(camas_com)
        sede_row.camas_comerciales_reducida = float(camas_com)
        sede_row.camas_inv = float(camas_inv)
        sede_row.area_productiva_actual_m2 = float(area_com)
        sede_row.area_productiva_reducida_m2 = float(area_com)

    db.commit()
    return {
        "ok": True,
        "sede": sede_norm,
        "bloques": len(bloques_acc),
        "camas_totales": len(camas_rows),
        "camas_comerciales": camas_com,
        "camas_inv": camas_inv,
        "area_comercial_m2": area_com,
    }


def obtener_salud_onboarding(db: Session, sede_codigo: str = "CH") -> dict:
    """Evalúa el nivel de preparación de una finca para ejecutar su primer Balance S&OP."""
    from app.models.config_models import EspecieCultivoConfig, SedeConfig, TemporadaFlorConfig
    from app.models.models import (
        CapacidadBloque,
        DistribucionMVA,
        MaestroCamaFisica,
        PresupuestoProduccion,
        Siembra,
        Variedad,
    )

    sede_norm = (sede_codigo or "CH").strip().upper() or "CH"
    sede = db.query(SedeConfig).filter(SedeConfig.codigo == sede_norm).first() or db.query(SedeConfig).first()

    cultivos = db.query(EspecieCultivoConfig).filter(EspecieCultivoConfig.activa == True).all()
    bloques_cnt = db.query(CapacidadBloque).count()
    camas_cnt = db.query(MaestroCamaFisica).count()
    vars_cnt = db.query(Variedad).count()
    siembras_cnt = db.query(Siembra).count()
    presupuesto_cnt = db.query(PresupuestoProduccion).count()
    TemporadaFlorConfig.__table__.create(bind=db.get_bind(), checkfirst=True)
    temps_flor = sorted({
        str(r[0]).strip()
        for r in db.query(TemporadaFlorConfig.temporada).filter(TemporadaFlorConfig.activa == True).distinct().all()
        if r[0] and str(r[0]).strip()
    })
    temporadas = sorted(set(temps_flor) | {
        str(r[0]).strip()
        for r in db.query(DistribucionMVA.temporada).distinct().all()
        if r[0] and str(r[0]).strip()
    })

    lat = getattr(sede, "latitud", None) if sede else None
    lon = getattr(sede, "longitud", None) if sede else None
    clima_ok = (lat is not None and lon is not None and float(lat) != 0.0 and float(lon) != 0.0)
    metas_ok = bool(
        sede
        and getattr(sede, "meta_tallos_m2_anual", None) is not None
        and getattr(sede, "ocupacion_min_optima_pct", None) is not None
        and getattr(sede, "ocupacion_max_optima_pct", None) is not None
    )

    checks = [
        {
            "key": "identidad",
            "label": "Identidad & Clima Satelital (Open-Meteo)",
            "ok": bool(sede and clima_ok),
            "detalle": f"{sede.codigo} · {sede.municipio_ciudad} ({float(lat):.2f}, {float(lon):.2f})" if (sede and clima_ok) else "Coordenadas climáticas pendientes",
        },
        {
            "key": "metas",
            "label": "Metas de Productividad & Rangos de Ocupación",
            "ok": metas_ok,
            "detalle": f"Meta {sede.meta_tallos_m2_anual} t/m² · Ocupación {sede.ocupacion_min_optima_pct}-{sede.ocupacion_max_optima_pct}%" if metas_ok else "Pendiente parametrizar metas y rangos óptimos",
        },
        {
            "key": "temporadas",
            "label": "Temporadas Comerciales por Flor Padre",
            "ok": len(temps_flor) > 0,
            "detalle": f"{len(temps_flor)} temporada(s) configurada(s)" if temps_flor else "Sin temporadas configuradas",
        },
        {
            "key": "cultivos",
            "label": "Especies & Ciclos Fenológicos",
            "ok": len(cultivos) > 0,
            "detalle": f"{len(cultivos)} especie(s) activa(s)" if cultivos else "Sin especies activas",
        },
        {
            "key": "estructura",
            "label": "Estructura de Bloques y Camas",
            "ok": camas_cnt > 0,
            "detalle": f"{bloques_cnt} bloque(s) · {camas_cnt} cama(s)",
        },
        {
            "key": "variedades",
            "label": "Catálogo de Variedades",
            "ok": vars_cnt > 0,
            "detalle": f"{vars_cnt} variedad(es) registrada(s)",
        },
        {
            "key": "siembras",
            "label": "Inventario de Siembra Actual",
            "ok": siembras_cnt > 0,
            "detalle": f"{siembras_cnt} lote(s) en suelo",
        },
        {
            "key": "presupuesto",
            "label": "Plan / Presupuesto de Producción",
            "ok": presupuesto_cnt > 0,
            "detalle": f"{presupuesto_cnt} semana(s) presupuestada(s)",
        },
    ]

    return {
        "sede": {
            "codigo": sede.codigo if sede else sede_norm,
            "nombre": sede.nombre if sede else sede_norm,
            "tipo_cultivo": getattr(sede, "tipo_cultivo", "ciclo_corto") if sede else "ciclo_corto",
            "municipio_ciudad": getattr(sede, "municipio_ciudad", "") if sede else "",
            "latitud": lat,
            "longitud": lon,
            "camas_comerciales_actual": float(getattr(sede, "camas_comerciales_actual", 0) or 0) if sede else 0.0,
            "area_productiva_actual_m2": float(getattr(sede, "area_productiva_actual_m2", 0) or 0) if sede else 0.0,
        },
        "clima_conectado": clima_ok,
        "cultivos_activos": len(cultivos),
        "bloques_count": bloques_cnt,
        "camas_maestro_count": camas_cnt,
        "variedades_count": vars_cnt,
        "siembras_count": siembras_cnt,
        "presupuesto_count": presupuesto_cnt,
        "temporadas": temporadas,
        "checks": checks,
        "listo_para_sop": len(cultivos) > 0 and camas_cnt > 0 and vars_cnt > 0,
    }
