"""
Script reproducible e idempotente para dar de alta la finca FD (Alstroemeria, cultivo perenne)
a partir de data/seeds/Pronosticador_AL.xlsx, sin modificar CH ni versionar datos locales.

Uso:
    python scripts/seed_finca_fd.py
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime
from pathlib import Path

import openpyxl
from sqlalchemy import text

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.core.database import Base, unit_of_work
from app.models.config_models import EspecieCultivoConfig, SedeConfig, TemporadaFlorConfig
from app.models.models import (
    CapacidadBloque,
    DistribucionMVA,
    EstadoSiembra,
    MaestroCamaFisica,
    PlanAprobado,
    PresupuestoProduccion,
    RecepcionDiariaPoscosecha,
    Siembra,
    Ubicacion,
    Variedad,
)
from app.services.plano_poscosecha_service import ensure_plano_poscosecha_tables

DEFAULT_EXCEL = ROOT_DIR / "data" / "seeds" / "Pronosticador_AL.xlsx"

COLOR_NAME_TO_CODE = {
    "darkpink": "DP",
    "green": "GR",
    "lavender": "LV",
    "orange": "OR",
    "pink": "PK",
    "purple": "PU",
    "red": "RD",
    "white": "WH",
    "yellow": "YW",
}


def _iso_monday(semana_digits: str) -> date:
    anio = int(semana_digits[:4])
    sem = max(1, min(53, int(semana_digits[4:6])))
    try:
        return date.fromisocalendar(anio, sem, 1)
    except ValueError:
        return date.fromisocalendar(anio, 52, 1)


def _norm_color(raw: object) -> str:
    txt = str(raw or "").strip()
    if not txt:
        return "PK"
    if len(txt) <= 3:
        return txt.upper()
    return COLOR_NAME_TO_CODE.get(txt.lower().replace(" ", ""), txt[:2].upper())


def parse_pronosticador_al(excel_path: Path) -> dict:
    """Extrae estructura, variedades, histórico semanal y plan de Pronosticador_AL.xlsx."""
    wb = openpyxl.load_workbook(excel_path, read_only=True, data_only=True)

    # 1. 52 SEM INFORME: 61 combinaciones Bloque + Variedad = 698 camas
    ws_inf = wb["52 SEM INFORME"]
    censo_camas: list[tuple[str, str, int]] = []
    for r in list(ws_inf.iter_rows(values_only=True))[3:]:
        b = r[2] if len(r) > 2 else None
        v = r[3] if len(r) > 3 else None
        c = r[6] if len(r) > 6 else None
        if b is not None and str(b).strip().lower() == "total":
            break
        if b and v and isinstance(c, (int, float)) and c > 0:
            censo_camas.append((str(b).strip(), str(v).strip(), int(round(c))))

    # 2. Areas (semana S202601 como referencia de área neta por Bloque+Variedad)
    ws_area = wb["Areas"]
    arows = list(ws_area.iter_rows(values_only=True))
    ahdr = [str(c).strip() if c is not None else "" for c in arows[0]]
    col_area = ahdr.index("S202601") if "S202601" in ahdr else (ahdr.index("S202536") if "S202536" in ahdr else 4)
    areas_bv: dict[tuple[str, str], float] = {}
    for r in arows[1:]:
        if r[1] and r[3] and len(r) > col_area and isinstance(r[col_area], (int, float)) and r[col_area] > 0:
            areas_bv[(str(r[1]).strip(), str(r[3]).strip())] = float(r[col_area])

    # 3. Produccion: histórico maestro S202001 -> S202652 y catálogo limpio de variedades/colores
    ws_prod = wb["Produccion"]
    prows = list(ws_prod.iter_rows(values_only=True))
    phdr = prows[0]
    sem_cols: list[tuple[int, str]] = []
    for j in range(5, len(phdr)):
        lbl = str(phdr[j] or "").strip().upper()
        if lbl.startswith("S") and len(lbl) == 7 and lbl[1:].isdigit():
            sem_cols.append((j, lbl))

    variedades_color: dict[str, str] = {}
    bloques_set: set[str] = {b for b, _, _ in censo_camas}
    recepcion_rows: list[dict] = []

    for r in prows[1:]:
        bv, blq, col, var = r[0], r[1], r[2], r[3]
        if not (bv and blq and col and var and isinstance(blq, str)):
            continue
        blq_s = blq.strip()
        col_s = _norm_color(col)
        var_s = str(var).strip()
        if blq_s.lower().startswith("total") or len(col_s) > 4:
            continue
        bloques_set.add(blq_s)
        variedades_color.setdefault(var_s, col_s)

        for j, sem_lbl in sem_cols:
            val = r[j] if len(r) > j else None
            if isinstance(val, (int, float)) and val > 0:
                tallos_i = int(round(val))
                if tallos_i <= 0:
                    continue
                dt = _iso_monday(sem_lbl[1:])
                recepcion_rows.append({
                    "fecha": dt.isoformat(),
                    "semana_iso": sem_lbl,
                    "dia_semana": 0,
                    "bloque": blq_s,
                    "variedad": var_s,
                    "tallos": tallos_i,
                    "fuente_archivo": "Pronosticador_AL.xlsx#Produccion",
                })

    # 4. Plantilla 52: 91 semanas (202640 -> 202825) sumando grados
    ws_plan = wb["Plantilla 52"]
    pl_rows = list(ws_plan.iter_rows(values_only=True))
    pl_sems: list[tuple[int, int]] = []
    for j in range(5, len(pl_rows[0])):
        v = pl_rows[0][j]
        if isinstance(v, (int, float)) and int(v) >= 202001:
            pl_sems.append((j, int(v)))

    plan_agg: dict[tuple[int, str], float] = {}
    var_tot_plan: dict[str, float] = {}
    for r in pl_rows[2:]:
        tipo, col, var = r[0], r[1], r[2]
        if not (tipo and var and str(tipo).strip().lower() == "alstroemeria"):
            continue
        var_s = str(var).strip()
        variedades_color.setdefault(var_s, _norm_color(col))
        for j, sem_int in pl_sems:
            val = r[j] if len(r) > j else None
            if isinstance(val, (int, float)) and val > 0:
                plan_agg[(sem_int, var_s)] = plan_agg.get((sem_int, var_s), 0.0) + float(val)
                var_tot_plan[var_s] = var_tot_plan.get(var_s, 0.0) + float(val)

    wb.close()
    return {
        "censo_camas": censo_camas,
        "areas_bv": areas_bv,
        "bloques": sorted(bloques_set),
        "variedades_color": variedades_color,
        "recepcion_rows": recepcion_rows,
        "plan_agg": plan_agg,
        "var_tot_plan": var_tot_plan,
    }


def _upsert_sede_fd(db, total_camas: int, total_area_m2: float, bloques_json: str) -> None:
    sede = db.query(SedeConfig).filter(SedeConfig.codigo == "FD").first()
    if sede is None:
        sede = SedeConfig(codigo="FD", nombre="Finca Flores del Día (FD)")
        db.add(sede)
    sede.nombre = "Finca Flores del Día (FD)"
    sede.finca_grupo = "Alstroemeria"
    sede.tipo_cultivo = "perenne"
    sede.activa = True
    sede.camas_comerciales_actual = float(total_camas)
    sede.camas_comerciales_reducida = float(total_camas)
    sede.camas_inv = 0.0
    sede.camas_reducidas = 0.0
    sede.naves_reducidas = 0
    sede.area_productiva_actual_m2 = round(total_area_m2, 2)
    sede.area_productiva_reducida_m2 = round(total_area_m2, 2)
    sede.ancho_cama_m = 1.2
    sede.largo_cama_m = 48.0
    sede.area_neta_cama_m2 = round(total_area_m2 / max(1, total_camas), 2)
    sede.meta_tallos_m2_anual = 350.0
    sede.ciclos_anuales_promedio = 1.0
    sede.ocupacion_min_optima_pct = 85.0
    sede.ocupacion_max_optima_pct = 98.0
    sede.capacidad_techo_pct = 105.0
    sede.capacidad_bloques_json = bloques_json
    sede.pais = "Colombia"
    sede.departamento = "Antioquia"
    sede.municipio_ciudad = "La Ceja"
    sede.latitud = 6.03
    sede.longitud = -75.43
    sede.timezone = "America/Bogota"


def seed_finca_fd_in_sessions(ch_db, fd_db, excel_path: Path = DEFAULT_EXCEL) -> dict:
    """Puebla FD sobre las sesiones dadas (permite ejecución aislada en tests y CLI)."""
    parsed = parse_pronosticador_al(excel_path)
    censo = parsed["censo_camas"]
    areas_bv = parsed["areas_bv"]
    total_camas = sum(c for _, _, c in censo)

    # Área total real (fallback 57.5 m2/cama si alguna combinación no figura en Areas)
    area_por_bloque: dict[str, float] = {}
    camas_por_bloque: dict[str, int] = {b: 0 for b in parsed["bloques"]}
    for b, v, c in censo:
        camas_por_bloque[b] = camas_por_bloque.get(b, 0) + c
        a_bv = areas_bv.get((b, v), round(c * 57.5, 2))
        area_por_bloque[b] = area_por_bloque.get(b, 0.0) + a_bv

    total_area_m2 = sum(area_por_bloque.values())
    bloques_json = json.dumps(
        [{"bloque": b, "camas": camas_por_bloque.get(b, 0), "area_m2": round(area_por_bloque.get(b, 0.0), 1)} for b in parsed["bloques"]],
        ensure_ascii=False,
    )

    # 1. Registrar sede FD en CH (catálogo maestro) y en FD
    _upsert_sede_fd(ch_db, total_camas, total_area_m2, bloques_json)
    _upsert_sede_fd(fd_db, total_camas, total_area_m2, bloques_json)

    # 2. EspecieCultivoConfig + TemporadaFlorConfig en FD
    esp = fd_db.query(EspecieCultivoConfig).filter(EspecieCultivoConfig.nombre == "Alstroemeria").first()
    if esp is None:
        esp = EspecieCultivoConfig(nombre="Alstroemeria")
        fd_db.add(esp)
    esp.especie_padre = "Alstroemeria"
    esp.tipo_ciclo = "perenne"
    esp.unidad_produccion = "tallos"
    esp.granularidad_curva = "semanal"
    esp.dias_preparacion_cama = 0
    esp.temp_base_gdd = 6.0
    esp.pct_fase_vegetativa = 0.25
    esp.dias_ciclo = 365
    esp.semanas_a_cosecha = 1
    esp.semanas_enraizamiento = 0
    esp.alpha_calibrado = 0.50
    esp.wape_pct = 14.5
    esp.activa = True

    fd_db.query(TemporadaFlorConfig).filter(TemporadaFlorConfig.sede_codigo == "FD").delete()
    for nom_t, s_ini, s_fin in [
        ("San Valentín", 5, 7),
        ("Madres", 17, 19),
        ("Fall", 36, 40),
        ("Navidad", 49, 51),
    ]:
        fd_db.add(TemporadaFlorConfig(
            sede_codigo="FD",
            especie_padre="Alstroemeria",
            temporada=nom_t,
            semana_inicio=s_ini,
            semana_fin=s_fin,
            domingo_activo=False,
            activa=True,
        ))

    # 3. Variedades limpias de Alstroemeria
    var_map: dict[str, Variedad] = {}
    curve_flat = round(1.0 / 15.0, 4)
    for v_nom, col_code in sorted(parsed["variedades_color"].items()):
        v_obj = fd_db.query(Variedad).filter(Variedad.nombre == v_nom).first()
        if v_obj is None:
            v_obj = Variedad(nombre=v_nom, flor="Alstroemeria", color=col_code)
            fd_db.add(v_obj)
        v_obj.flor = "Alstroemeria"
        v_obj.color = col_code
        v_obj.dias_ciclo = 365
        v_obj.dia_inicio = 7
        v_obj.dia_pico = 42
        v_obj.aprov_pp = 0.92
        v_obj.activo = True
        for i in range(1, 16):
            setattr(v_obj, f"c{i}", curve_flat)
        var_map[v_nom] = v_obj
    fd_db.flush()

    # 4. CapacidadBloque (11 bloques) + Ubicacion + MaestroCamaFisica + Siembra (698 camas activas)
    fd_db.query(Siembra).delete()
    fd_db.query(MaestroCamaFisica).delete()
    fd_db.query(Ubicacion).delete()
    fd_db.query(CapacidadBloque).delete()
    for b in parsed["bloques"]:
        cm_b = camas_por_bloque.get(b, 0)
        ar_b = round(area_por_bloque.get(b, 0.0), 2)
        fd_db.add(CapacidadBloque(
            sede="FD",
            bloque=b,
            naves=max(1, (cm_b + 19) // 20) if cm_b > 0 else 0,
            camas=cm_b,
            area_bruta_m2=round(ar_b * 1.12, 2),
            area_productiva_m2=ar_b,
            es_comercial=True,
        ))

    cama_seq_by_bloque: dict[str, int] = {}
    fecha_base = date(2025, 1, 6)
    for b, v_nom, n_camas in censo:
        v_obj = var_map[v_nom]
        area_total_bv = areas_bv.get((b, v_nom), round(n_camas * 57.5, 2))
        area_cama = round(area_total_bv / max(1, n_camas), 2)
        plantas_cama = max(100, int(round(area_cama * 7.5)))
        for _ in range(n_camas):
            seq = cama_seq_by_bloque.get(b, 0) + 1
            cama_seq_by_bloque[b] = seq
            nave_s = f"{((seq - 1) // 20) + 1:02d}"
            cama_s = f"{seq:03d}"
            ub = Ubicacion(
                sede="FD",
                bloque=b,
                nave=nave_s,
                lado="A",
                cama=cama_s,
                area_m2=area_cama,
                capacidad_plantas=plantas_cama,
            )
            fd_db.add(ub)
            fd_db.flush()
            fd_db.add(MaestroCamaFisica(
                sede="FD",
                bloque=b,
                nave=nave_s,
                lado="A",
                cama=cama_s,
                cama_id=f"{b}-{nave_s}-A-{cama_s}",
                area_m2=area_cama,
                activa=1,
                semana_baja=None,
            ))
            fd_db.add(Siembra(
                ubicacion_id=ub.id,
                variedad_id=v_obj.id,
                fecha_siembra=fecha_base,
                area_m2=area_cama,
                plantas_sembradas=plantas_cama,
                plantas_muertas=0,
                estado=EstadoSiembra.EN_PRODUCCION,
            ))

    # 5. Histórico semanal de recepción (Produccion) — consolidado por (fecha, bloque, variedad)
    fd_db.query(RecepcionDiariaPoscosecha).delete()
    dedup_rec: dict[tuple[str, str, str], dict] = {}
    for row in parsed["recepcion_rows"]:
        k = (row["fecha"], row["bloque"], row["variedad"])
        if k in dedup_rec:
            dedup_rec[k]["tallos"] += row["tallos"]
        else:
            dedup_rec[k] = dict(row)
    fd_db.bulk_insert_mappings(RecepcionDiariaPoscosecha, list(dedup_rec.values()))

    # 6. PlanAprobado + PresupuestoProduccion + DistribucionMVA (Plantilla 52)
    fd_db.query(PlanAprobado).delete()
    fd_db.query(PresupuestoProduccion).delete()
    fd_db.query(DistribucionMVA).delete()

    plan_mappings = []
    presup_sem: dict[int, float] = {}
    for (sem_int, v_nom), tallos in sorted(parsed["plan_agg"].items()):
        t_round = round(tallos, 1)
        plan_mappings.append({
            "semana": sem_int,
            "flor": "Alstroemeria",
            "color": parsed["variedades_color"].get(v_nom, "PK"),
            "variedad": v_nom,
            "tallos_pedidos": t_round,
            "tallos_producir": t_round,
            "diferencia": 0.0,
        })
        presup_sem[sem_int] = presup_sem.get(sem_int, 0.0) + t_round
    fd_db.bulk_insert_mappings(PlanAprobado, plan_mappings)

    presup_mappings = []
    for sem_int, tot_t in sorted(presup_sem.items()):
        s_str = str(sem_int)
        presup_mappings.append({
            "anio": int(s_str[:4]),
            "semana_num": int(s_str[4:6]),
            "semana_iso": f"S{s_str}",
            "area_productiva_m2": round(total_area_m2, 2),
            "unidades_semana": round(tot_t, 1),
            "unids_m2p": round(tot_t / max(1.0, total_area_m2), 2),
        })
    fd_db.bulk_insert_mappings(PresupuestoProduccion, presup_mappings)

    tot_plan_global = sum(parsed["var_tot_plan"].values()) or 1.0
    mva_mappings = []
    for v_nom, tot_v in sorted(parsed["var_tot_plan"].items()):
        pct = round(tot_v * 100.0 / tot_plan_global, 3)
        if pct > 0:
            mva_mappings.append({
                "finca": "FD",
                "temporada": "Every Day",
                "flor": "Alstroemeria",
                "color": parsed["variedades_color"].get(v_nom, "PK"),
                "variedad_nombre": v_nom,
                "porcentaje": pct,
            })
    fd_db.bulk_insert_mappings(DistribucionMVA, mva_mappings)

    ensure_plano_poscosecha_tables(fd_db)
    ch_db.flush()
    ch_db.commit()
    fd_db.flush()
    fd_db.commit()

    ch_codigos = [
        str(r[0]).upper()
        for r in ch_db.query(SedeConfig.codigo).filter(SedeConfig.activa == True).order_by(SedeConfig.id.asc()).all()
    ]

    return {
        "sede": "FD",
        "bloques": len(parsed["bloques"]),
        "camas_activas": total_camas,
        "variedades": len(var_map),
        "recepcion_rows": len(dedup_rec),
        "plan_rows": len(plan_mappings),
        "presupuesto_semanas": len(presup_mappings),
        "area_m2": round(total_area_m2, 2),
        "ch_sedes_activas": ch_codigos,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed reproducible para finca FD (Alstroemeria)")
    parser.add_argument("--excel", type=Path, default=DEFAULT_EXCEL, help="Ruta a Pronosticador_AL.xlsx")
    args = parser.parse_args()
    if not args.excel.exists():
        raise FileNotFoundError(f"No se encontró el archivo fuente: {args.excel}")

    with unit_of_work("CH") as ch_db, unit_of_work("FD") as fd_db:
        Base.metadata.create_all(bind=ch_db.get_bind())
        Base.metadata.create_all(bind=fd_db.get_bind())
        res = seed_finca_fd_in_sessions(ch_db, fd_db, args.excel)
        print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
