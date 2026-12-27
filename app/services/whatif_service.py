"""Servicio de Simulación What-If (clonación en memoria) y Auditoría PER 4 / PER 1 (Banda 95-110%)."""
from typing import Any, Optional

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.normalizers import clasificar_cobertura_ibcs_meta


def _clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, float(val)))


def ejecutar_simulacion_whatif(
    db: Session,
    *,
    horizonte: int = 24,
    delta_temp_c: float = 0.0,
    ajuste_camas_pct: float = 0.0,
    mix_flor_deltas: Optional[dict[str, float]] = None,
) -> dict[str, Any]:
    """
    Clona en memoria la proyección vigente de Balance M03 y simula el impacto de:
    - Anomalía térmica (±°C): desplaza el calendario fenológico ~0.35 semanas por °C
      y ajusta el rendimiento marginal (~1.5% por °C).
    - Ajuste de camas (%): escala capacidad futura (Tramo 2 y Tramo 3 al 100%, Tramo 1 al 25%).
    - Cambio de mezcla por flor (%): escala oferta por especie (Daisy, Cushion, Novelty, otras).
    """
    from api.routers.m01_m03_router import (
        _extraer_semanas_horizonte,
        _obtener_m03_base,
        obtener_serie_plan_maestro_52w,
    )

    h = int(_clamp(horizonte, 4, 52))
    d_temp = _clamp(delta_temp_c, -5.0, 5.0)
    d_camas = _clamp(ajuste_camas_pct, -50.0, 50.0)
    mix = {str(k).strip().lower(): _clamp(float(v or 0.0), -50.0, 50.0) for k, v in (mix_flor_deltas or {}).items()}

    base = _obtener_m03_base(db)
    df_fc = base["df_fc"]
    sems_h = _extraer_semanas_horizonte(df_fc, h, None)
    cols_ok = [c for c in sems_h if c in df_fc.columns]
    plan_serie = obtener_serie_plan_maestro_52w(db, sems_h)
    plan_map = dict(zip(sems_h, plan_serie.get("serie_plan", []))) if plan_serie else {}

    tramos_meta = getattr(df_fc, "attrs", {}).get("tramos", {})
    sems_t1 = set(str(s) for s in tramos_meta.get("sems_t1", []))
    sems_t2 = set(str(s) for s in tramos_meta.get("sems_t2", []))
    if not sems_t1 and not sems_t2:
        sems_t1 = set(cols_ok[:10])
        sems_t2 = set(cols_ok[10:14])

    col_flor = next((c for c in ["Flor", "Tipo_Flor", "Tipo", "tipo_flor"] if c in df_fc.columns), None)
    by_flor_cols: dict[str, dict[str, float]] = {}
    if col_flor and cols_ok:
        df_tmp = df_fc[[col_flor] + cols_ok].copy()
        df_tmp["_flor_norm"] = df_tmp[col_flor].astype(str).str.strip().str.lower()
        by_flor_cols = df_tmp.groupby("_flor_norm")[cols_ok].sum().to_dict()

    # Desplazamiento fenológico por anomalía térmica: +°C adelanta cosecha, -°C retrasa
    shift_semanas = int(round(-d_temp * 0.4))
    factor_termico = 1.0 + (d_temp * 0.012)

    base_ofertas: list[float] = []
    raw_sim_ofertas: list[float] = []
    flor_tot_base: dict[str, float] = {"daisy": 0.0, "cushion": 0.0, "novelty": 0.0, "otros": 0.0}
    flor_tot_sim: dict[str, float] = {"daisy": 0.0, "cushion": 0.0, "novelty": 0.0, "otros": 0.0}

    for sem in cols_ok:
        of_base = float(df_fc[sem].sum()) if not df_fc.empty else 0.0
        base_ofertas.append(of_base)

        camas_mult = 1.0 + (d_camas / 100.0) * (0.25 if sem in sems_t1 else 1.0)
        if col_flor:
            by_f = by_flor_cols.get(sem, {})
            of_sim_sem = 0.0
            for fl_key, fl_val in by_f.items():
                v = float(fl_val or 0.0)
                bucket = fl_key if fl_key in ("daisy", "cushion", "novelty") else "otros"
                flor_tot_base[bucket] += v
                fl_mult = 1.0 + (mix.get(fl_key, mix.get(bucket, 0.0)) / 100.0)
                v_sim = v * camas_mult * factor_termico * fl_mult
                flor_tot_sim[bucket] += v_sim
                of_sim_sem += v_sim
        else:
            flor_tot_base["otros"] += of_base
            of_sim_sem = of_base * camas_mult * factor_termico
            flor_tot_sim["otros"] += of_sim_sem
        raw_sim_ofertas.append(max(0.0, of_sim_sem))

    # Aplicar desplazamiento térmico entre semanas dentro de la ventana (sin duplicar bordes)
    n = len(cols_ok)
    sim_ofertas = [0.0] * n
    for i in range(n):
        src_idx = i - shift_semanas
        if 0 <= src_idx < n:
            sim_ofertas[i] = raw_sim_ofertas[src_idx]
        else:
            sim_ofertas[i] = 0.0

    serie = []
    tot_base = 0.0
    tot_sim = 0.0
    tot_plan = 0.0
    en_banda_base = 0
    en_banda_sim = 0

    for idx, sem in enumerate(cols_ok):
        of_b = round(base_ofertas[idx], 0)
        of_s = round(sim_ofertas[idx], 0)
        pl_v = round(float(plan_map.get(sem, 0.0)), 0)
        br_b = round(of_b - pl_v, 0)
        br_s = round(of_s - pl_v, 0)
        cob_b = round((of_b * 100.0 / pl_v) if pl_v > 0 else 100.0, 1)
        cob_s = round((of_s * 100.0 / pl_v) if pl_v > 0 else 100.0, 1)
        in_b = 95.0 <= cob_b <= 110.0
        in_s = 95.0 <= cob_s <= 110.0
        if in_b:
            en_banda_base += 1
        if in_s:
            en_banda_sim += 1
        tot_base += of_b
        tot_sim += of_s
        tot_plan += pl_v

        meta_sim = clasificar_cobertura_ibcs_meta(cob_s)
        serie.append({
            "semana": f"S{sem}",
            "semana_num": sem,
            "tramo": "T1 Campo" if sem in sems_t1 else ("T2 Pedidos" if sem in sems_t2 else "T3 Plan"),
            "oferta_base": of_b,
            "oferta_simulada": of_s,
            "plan_maestro": pl_v,
            "brecha_base": br_b,
            "brecha_simulada": br_s,
            "cobertura_base_pct": cob_b,
            "cobertura_simulada_pct": cob_s,
            "en_banda_base": in_b,
            "en_banda_simulada": in_s,
            "diagnostico": meta_sim["diagnostico"],
            "status": meta_sim["status"],
        })

    delta_tallos = round(tot_sim - tot_base, 0)
    delta_pct = round((delta_tallos * 100.0 / tot_base) if tot_base > 0 else 0.0, 1)
    cob_glob_base = round((tot_base * 100.0 / tot_plan) if tot_plan > 0 else 100.0, 1)
    cob_glob_sim = round((tot_sim * 100.0 / tot_plan) if tot_plan > 0 else 100.0, 1)

    return {
        "parametros": {
            "horizonte": h,
            "delta_temp_c": round(d_temp, 1),
            "ajuste_camas_pct": round(d_camas, 1),
            "shift_semanas": shift_semanas,
            "mix_flor_deltas": mix,
        },
        "kpis": {
            "oferta_total_base": round(tot_base, 0),
            "oferta_total_simulada": round(tot_sim, 0),
            "delta_tallos": delta_tallos,
            "delta_pct": delta_pct,
            "plan_total": round(tot_plan, 0),
            "brecha_base": round(tot_base - tot_plan, 0),
            "brecha_simulada": round(tot_sim - tot_plan, 0),
            "cobertura_base_pct": cob_glob_base,
            "cobertura_simulada_pct": cob_glob_sim,
            "semanas_totales": n,
            "semanas_en_banda_base": en_banda_base,
            "semanas_en_banda_simulada": en_banda_sim,
        },
        "por_flor": [
            {
                "flor": k.capitalize(),
                "base": round(flor_tot_base[k], 0),
                "simulada": round(flor_tot_sim[k], 0),
                "delta": round(flor_tot_sim[k] - flor_tot_base[k], 0),
            }
            for k in ("daisy", "cushion", "novelty", "otros")
            if flor_tot_base[k] > 0 or flor_tot_sim[k] > 0
        ],
        "serie": serie,
    }


def obtener_auditoria_per_banda(db: Session, limite: int = 24) -> dict[str, Any]:
    """
    Consolida la auditoría semanal PER 4 (foto congelada W+4) y PER 1 (corte más reciente)
    frente a la Recepción Real y la Banda objetivo 95–110%.
    """
    per_rows = []
    try:
        rows = db.execute(
            text(
                """
                SELECT
                    semana_objetivo,
                    MIN(semana_corte) AS corte_per4,
                    MAX(semana_corte) AS corte_per1,
                    SUM(CASE WHEN semana_corte = (
                        SELECT MIN(s2.semana_corte)
                        FROM snapshots_proyeccion_per4 s2
                        WHERE s2.semana_objetivo = snapshots_proyeccion_per4.semana_objetivo
                    ) THEN tallos_proyectados ELSE 0 END) AS tallos_per4,
                    SUM(CASE WHEN semana_corte = (
                        SELECT MAX(s3.semana_corte)
                        FROM snapshots_proyeccion_per4 s3
                        WHERE s3.semana_objetivo = snapshots_proyeccion_per4.semana_objetivo
                    ) THEN tallos_proyectados ELSE 0 END) AS tallos_per1,
                    MAX(COALESCE(estado_cierre, 'PROVISIONAL')) AS estado_cierre
                FROM snapshots_proyeccion_per4
                GROUP BY semana_objetivo
                ORDER BY semana_objetivo DESC
                LIMIT :lim
                """
            ),
            {"lim": int(limite)},
        ).fetchall()
    except Exception:
        rows = []

    reales_map: dict[str, float] = {}
    try:
        rec_rows = db.execute(
            text(
                """
                SELECT semana_iso, SUM(COALESCE(tallos, 0))
                FROM recepcion_diaria_poscosecha
                GROUP BY semana_iso
                """
            )
        ).fetchall()
        for sem_iso, tot in rec_rows:
            lbl = str(sem_iso or "").strip().upper()
            if lbl:
                if not lbl.startswith("S"):
                    lbl = f"S{lbl}"
                reales_map[lbl] = float(tot or 0.0)
    except Exception:
        pass

    en_banda = 0
    sellados = 0
    con_real = 0

    for sem_obj, c4, c1, t4, t1, est in rows:
        sem_lbl = str(sem_obj or "").strip().upper()
        if not sem_lbl.startswith("S"):
            sem_lbl = f"S{sem_lbl}"
        p4 = round(float(t4 or 0.0), 0)
        p1 = round(float(t1 or 0.0), 0)
        real_v = round(float(reales_map.get(sem_lbl, 0.0)), 0)
        ratio_per4 = round((real_v * 100.0 / p4), 1) if (p4 > 0 and real_v > 0) else None
        in_band = bool(ratio_per4 is not None and 95.0 <= ratio_per4 <= 110.0)
        if ratio_per4 is not None:
            con_real += 1
            if in_band:
                en_banda += 1
        est_norm = str(est or "PROVISIONAL").strip().upper()
        if est_norm == "SELLADO_SABADO":
            sellados += 1

        meta = clasificar_cobertura_ibcs_meta(ratio_per4 if ratio_per4 is not None else 100.0)
        per_rows.append({
            "semana_objetivo": sem_lbl,
            "corte_per4": str(c4 or "-"),
            "corte_per1": str(c1 or "-"),
            "tallos_per4": p4,
            "tallos_per1": p1,
            "tallos_reales": real_v,
            "cumplimiento_per4_pct": ratio_per4,
            "en_banda_95_110": in_band,
            "estado_cierre": est_norm,
            "diagnostico": meta["diagnostico"] if ratio_per4 is not None else "Pendiente cosecha",
            "status": meta["status"] if ratio_per4 is not None else "neutral",
        })

    return {
        "kpis": {
            "semanas_snapshot": len(per_rows),
            "semanas_con_real": con_real,
            "en_banda_95_110": en_banda,
            "pct_en_banda": round((en_banda * 100.0 / con_real), 1) if con_real > 0 else 0.0,
            "snapshots_sellados": sellados,
        },
        "registros": per_rows,
    }


def exportar_per_auditoria_excel(db: Session, limite: int = 24) -> bytes:
    """Genera un Excel .xlsx con la auditoría semanal PER 4 / PER 1 y resumen de Banda 95-110%."""
    import io
    import pandas as pd

    data = obtener_auditoria_per_banda(db, limite=limite)
    df_reg = pd.DataFrame(data.get("registros") or [], columns=[
        "semana_objetivo", "corte_per4", "tallos_per4", "corte_per1", "tallos_per1",
        "tallos_reales", "cumplimiento_per4_pct", "en_banda_95_110", "diagnostico", "estado_cierre",
    ])
    df_kpi = pd.DataFrame([data.get("kpis") or {}])
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df_reg.to_excel(writer, index=False, sheet_name="Auditoria_PER4_PER1")
        df_kpi.to_excel(writer, index=False, sheet_name="Resumen_KPIs")
    return buf.getvalue()
