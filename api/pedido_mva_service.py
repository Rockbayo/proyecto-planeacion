"""
Servicio del módulo Pedido MVA (API V2).
"""
import io
import logging
import math
from datetime import date, timedelta
from typing import Optional

import pandas as pd
from sqlalchemy.orm import Session

logger = logging.getLogger("sop.pedido_mva")


def _load_plan_context(db: Session, corte_base: str = ""):
    from app.models.models import PlanAprobado, PlanAprobadoDetallado, Variedad
    from app.services.calibracion_service import cargar_parametros_calibrados
    from app.services.database_sync_service import obtener_plan_aprobado_df
    from app.services.ocupacion_service import calcular_ocupacion_semanal_52w
    from app.services.pedido_domain import (
        cargar_parametros_capacidad_general,
        get_iso_week_string,
        obtener_stats_jerarquicos,
        sumar_semanas_iso,
    )

    df_plan = obtener_plan_aprobado_df(db=db)
    if df_plan.empty:
        rows_pa = db.query(PlanAprobado).all()
        if rows_pa:
            df_plan = pd.DataFrame([{
                "Semana": r.semana,
                "Flor": r.flor,
                "Color": r.color,
                "Variedad": r.variedad,
                "Tallos Pedidos (Plan)": r.tallos_pedidos,
                "Tallos a Producir (Capacidad)": r.tallos_producir,
                "Diferencia": r.diferencia,
            } for r in rows_pa])

    col_flor = "Flor" if "Flor" in df_plan.columns else "Flower"
    col_capacidad = (
        "Tallos a Producir (Capacidad)"
        if "Tallos a Producir (Capacidad)" in df_plan.columns
        else "Suma de Tallos"
    )

    hoy = date.today()
    sem_calc_actual = get_iso_week_string(hoy)
    sem_calc_next = get_iso_week_string(hoy + timedelta(weeks=1))
    sem_siguiente = ((corte_base or "").strip().split() or [sem_calc_actual])[0]
    if not sem_siguiente.startswith("S"):
        sem_siguiente = f"S{sem_siguiente}"

    from app.core.config_provider import get_config
    gob_cfg = getattr(get_config(db), "gobernanza", None)
    semanas_ventana = max(20, int(getattr(gob_cfg, "semanas_piedra", 24) or 24))
    sem_firme_default = sumar_semanas_iso(sem_siguiente, semanas_ventana)
    sem_firme_ant = sumar_semanas_iso(sem_siguiente, semanas_ventana - 1)
    semanas_inicio_opciones = [
        {"sem": sumar_semanas_iso(sem_siguiente, w), "offset": w}
        for w in range(20, semanas_ventana + 1)
    ]

    params_cal = cargar_parametros_calibrados(db=db)
    dyn_curves, dyn_lower, fc_stats, f_stats, global_stats = obtener_stats_jerarquicos(
        db,
        alpha=params_cal.get("alpha", 1.0),
        num_ciclos=params_cal.get("num_ciclos", 9),
    )

    vars_db = db.query(Variedad).all()
    v_map = {(v.nombre or "").strip().lower(): ((v.flor or "").strip(), (v.color or "").strip()) for v in vars_db}
    v_ciclo_map = {
        (v.nombre or "").strip().lower(): (v.dias_ciclo if v.dias_ciclo and v.dias_ciclo > 0 else 84)
        for v in vars_db
    }

    libres_map, occ_map = {}, {}
    try:
        res_occ = calcular_ocupacion_semanal_52w(db)
        if res_occ and isinstance(res_occ[0], pd.DataFrame):
            df_occ = res_occ[0]
            libres_map = dict(zip(df_occ["Semana"].astype(str), df_occ["Camas_Libres"]))
            occ_map = dict(zip(df_occ["Semana"].astype(str), df_occ["Camas_Ocupadas"]))
    except Exception:
        pass

    from app.core.config_provider import get_config
    sede_cfg = get_config(db).get_sede()
    sede_cod = str(getattr(sede_cfg, "codigo", "CH") or "CH").strip().upper()
    cfg_cap = cargar_parametros_capacidad_general()
    meta_finca = cfg_cap.get("meta_finca", {})
    ciclos_anuales = float(
        getattr(sede_cfg, "rotacion_promedio_anual", None)
        or meta_finca.get("ciclos_anuales_promedio", 3.5)
    )
    if sede_cod != "CH":
        camas_instaladas_total = int(
            round(
                float(
                    getattr(sede_cfg, "camas_comerciales_reducida", None)
                    or getattr(sede_cfg, "camas_comerciales_actual", 0)
                    or 0
                )
            )
        )
    else:
        nom_blocks = cfg_cap.get("capacidad_nominal", {})
        camas_instaladas_total = sum(
            v.get("camas", 0) for v in nom_blocks.values() if v.get("uso") == "Comercial"
        ) or 1128

    ritmo_esq_sem, ritmo_camas_sem = 0.0, 0.0
    try:
        rows_det = db.query(
            PlanAprobadoDetallado.semana_siembra,
            PlanAprobadoDetallado.esquejes,
            PlanAprobadoDetallado.camas,
        ).all()
        if rows_det:
            df_det_top = pd.DataFrame(rows_det, columns=["Semana_Siembra", "Esquejes", "Camas"])
            ritmo_esq_sem = float(df_det_top.groupby("Semana_Siembra")["Esquejes"].sum().mean())
            ritmo_camas_sem = float(df_det_top.groupby("Semana_Siembra")["Camas"].sum().mean())
    except Exception:
        pass

    flores_disp = (
        sorted(list(df_plan[col_flor].dropna().astype(str).unique()))
        if not df_plan.empty and col_flor in df_plan.columns
        else []
    )

    return {
        "df_plan": df_plan,
        "col_flor": col_flor,
        "col_capacidad": col_capacidad,
        "sem_calc_actual": sem_calc_actual,
        "sem_calc_next": sem_calc_next,
        "sem_siguiente": sem_siguiente,
        "sem_firme_default": sem_firme_default,
        "sem_firme_ant": sem_firme_ant,
        "semanas_inicio_opciones": semanas_inicio_opciones,
        "dyn_lower": dyn_lower,
        "fc_stats": fc_stats,
        "f_stats": f_stats,
        "global_stats": global_stats,
        "v_map": v_map,
        "v_ciclo_map": v_ciclo_map,
        "libres_map": libres_map,
        "occ_map": occ_map,
        "camas_instaladas_total": camas_instaladas_total,
        "ciclos_anuales": ciclos_anuales,
        "ritmo_esq_sem": ritmo_esq_sem,
        "ritmo_camas_sem": ritmo_camas_sem,
        "flores_disp": flores_disp,
    }


def _read_extemporaneo_sql(db: Session) -> list[dict]:
    from app.models.models import PedidoExtemporaneoSOP

    rows = db.query(PedidoExtemporaneoSOP).filter(PedidoExtemporaneoSOP.estado == "VIGENTE").all()
    return [{
        "Flor": r.flor,
        "Color": r.color,
        "Variedad": r.variedad,
        "Semana_Cosecha": r.semana_cosecha,
        "Semana_Siembra": r.semana_siembra,
        "Semana_Clavado": r.semana_clavado,
        "Semana_Recepcion_Frio": r.semana_recepcion_frio,
        "Semana_Pedido": r.semana_pedido,
        "Ciclo_Dias": r.ciclo_dias,
        "Ciclo_Max_Dias": r.ciclo_max_dias,
        "Camas_5200": r.camas_5200,
        "Esquejes": r.esquejes,
        "Camas_Libres_Suelo": r.camas_libres_suelo,
        "Camas_Ocupadas_Suelo": r.camas_ocupadas_suelo,
        "Gobernanza_Capacidad": r.gobernanza_capacidad,
        "Requiere_Sustitucion": r.requiere_sustitucion,
        "FastTrack_Hombro": r.fasttrack_hombro,
        "Tallos_Plan": r.tallos_plan,
        "Plan_Piso_95%": r.plan_piso_95,
        "Tallos_ForeCast": r.tallos_forecast,
        "Balance_Color_Neto": r.balance_color_neto,
        "Deficit_Tallos": r.deficit_tallos,
        "Deficit_Bruto": r.deficit_bruto,
        "Excedente_Hombro_Absorbido": r.excedente_hombro_absorbido,
        "Aprovechamiento_%": r.aprovechamiento_pct,
        "Plantas_Teoricas": r.plantas_teoricas,
        "Estandar_Cama": r.estandar_cama,
        "Metodo_Curva": r.metodo_curva,
        "Motivo": r.motivo,
    } for r in rows]


def _read_cancelacion_sql(db: Session) -> list[dict]:
    from app.models.models import CancelacionSOP

    rows = db.query(CancelacionSOP).filter(CancelacionSOP.estado == "VIGENTE").all()
    return [{
        "Flor": r.flor,
        "Color": r.color,
        "Variedad": r.variedad,
        "Semana_Cosecha": r.semana_cosecha,
        "Semana_Siembra": r.semana_siembra,
        "Semana_Clavado": r.semana_clavado,
        "Semana_Recepcion_Frio": r.semana_recepcion_frio,
        "Semana_Cancelacion": r.semana_cancelacion,
        "Ciclo_Dias": r.ciclo_dias,
        "Ciclo_Max_Dias": r.ciclo_max_dias,
        "Severidad_SOP": r.severidad_sop,
        "Accion_Operativa": r.accion_operativa,
        "Motivo_Gobernanza": r.motivo_gobernanza,
        "Descontar_Plano": r.descontar_plano,
        "Camas_Libres_Campo": r.camas_libres_campo,
        "Cumplimiento_FC_%": r.cumplimiento_fc_pct,
        "FastTrack_Hombro": r.fasttrack_hombro,
        "Esquejes_Confirmados": r.esquejes_confirmados,
        "Camas_a_Cancelar": r.camas_a_cancelar,
        "Esquejes_a_Cancelar": r.esquejes_a_cancelar,
        "Esquejes_Restantes": r.esquejes_restantes,
        "Tallos_Plan": r.tallos_plan,
        "Plan_Piso_95%": r.plan_piso_95,
        "Plan_con_Buffer_105%": r.plan_con_buffer_105,
        "Tallos_ForeCast": r.tallos_forecast,
        "Excedente_Color_Neto": r.excedente_color_neto,
        "Excedente_Tallos": r.excedente_tallos,
        "Excedente_Bruto": r.excedente_bruto,
        "Deficit_Hombro_Protegido": r.deficit_hombro_protegido,
        "Aprovechamiento_%": r.aprovechamiento_pct,
        "Finca_Cumplimiento_%": r.finca_cumplimiento_pct,
        "Finca_Margen_Tallos": r.finca_margen_tallos,
        "Gobernanza_Riesgo": r.gobernanza_riesgo,
        "Es_Segura": r.es_segura,
        "Motivo": r.motivo,
    } for r in rows]


def build_conciliacion(ext_rows: list[dict], canc_rows: list[dict]) -> dict:
    tot_ext_esq = sum(int(r.get("Esquejes", 0) or 0) for r in ext_rows)
    tot_ext_cam = sum(int(r.get("Camas_5200", 0) or 0) for r in ext_rows)
    tot_canc_esq = sum(int(r.get("Esquejes_a_Cancelar", 0) or 0) for r in canc_rows)
    tot_canc_cam = sum(int(r.get("Camas_a_Cancelar", 0) or 0) for r in canc_rows)
    net_esq = tot_ext_esq - tot_canc_esq
    net_cam = tot_ext_cam - tot_canc_cam

    diff_records = []
    ext_keys, canc_keys = set(), set()
    for r in ext_rows:
        sem = str(r.get("Semana_Pedido", ""))
        var = str(r.get("Variedad", ""))
        ext_keys.add((var.strip().lower(), sem.strip()))
        diff_records.append({
            "Semana": sem,
            "Flor": r.get("Flor", ""),
            "Color": r.get("Color", ""),
            "Variedad": var,
            "Tipo": "Extemporáneo",
            "Esquejes": int(r.get("Esquejes", 0) or 0),
            "Camas": int(r.get("Camas_5200", 0) or 0),
            "Regla": str(r.get("Motivo", "Adición extemporánea aprobada")),
            "Estado": "En Firme Piedra",
        })
    for r in canc_rows:
        sem = str(r.get("Semana_Cancelacion", ""))
        var = str(r.get("Variedad", ""))
        canc_keys.add((var.strip().lower(), sem.strip()))
        diff_records.append({
            "Semana": sem,
            "Flor": r.get("Flor", ""),
            "Color": r.get("Color", ""),
            "Variedad": var,
            "Tipo": "Cancelación",
            "Esquejes": -int(r.get("Esquejes_a_Cancelar", 0) or 0),
            "Camas": -int(r.get("Camas_a_Cancelar", 0) or 0),
            "Regla": str(r.get("Motivo", "Cancelación aprobada")),
            "Estado": "Validado en Piedra",
        })

    conflictos = len(ext_keys.intersection(canc_keys))
    return {
        "kpis": {
            "ext_esq": tot_ext_esq,
            "ext_cam": tot_ext_cam,
            "ext_cnt": len(ext_rows),
            "canc_esq": tot_canc_esq,
            "canc_cam": tot_canc_cam,
            "canc_cnt": len(canc_rows),
            "net_esq": net_esq,
            "net_cam": net_cam,
            "conflictos": conflictos,
        },
        "registros": diff_records,
    }


def _get_estandar_cama(db: Session) -> int:
    """Obtiene cap_cama desde ConfigProvider con fallback seguro a 5200."""
    try:
        from app.core.config_provider import get_config
        val = int((get_config(db).get_constantes_enraizamiento() or {}).get("cap_cama", 5200) or 5200)
        return val if val > 0 else 5200
    except Exception:
        return 5200


def get_pedido_mva_resumen(db: Session, corte_base: str = "") -> dict:
    from app.core.normalizers import build_goal_line, build_inv_policy, build_plan_header

    ctx = _load_plan_context(db, corte_base=corte_base)
    ext_rows = _read_extemporaneo_sql(db)
    canc_rows = _read_cancelacion_sql(db)
    conciliacion = build_conciliacion(ext_rows, canc_rows)
    mensual = calcular_pedido_mensual(db, corte_base=corte_base, ctx=ctx)
    cap_cama = _get_estandar_cama(db)
    inv_pol = build_inv_policy(db=db)
    goal_lines = [
        build_goal_line("estandar_cama_mva", "Estándar Fitosanitario por Cama", float(cap_cama), "esquejes", "cap", "pedido_mva"),
        build_goal_line("cancelacion_umbral", "Umbral Cancelación S&OP", 105.0, "%", "cap", "cancelacion"),
        build_goal_line("piso_plan_95", "Piso Protección Plan", 95.0, "%", "min", "cancelacion"),
    ]
    plan_header = build_plan_header(
        module="mva",
        db=db,
        sede_id="CH",
        semana_corte=str(ctx["sem_firme_default"]),
        horizonte_semanas=int((mensual.get("kpis") or {}).get("semanas") or 24),
        goal_lines=goal_lines,
        inv_policy=inv_pol,
    )

    return {
        "semanas_inicio_opciones": ctx["semanas_inicio_opciones"],
        "kpis": {
            "ventana_congelada": ctx["sem_firme_default"],
            "sem_siguiente": ctx["sem_siguiente"],
            "sem_firme_ant": ctx["sem_firme_ant"],
            "ritmo_esq_sem": int(round(ctx["ritmo_esq_sem"])),
            "ritmo_anual_m": round((ctx["ritmo_esq_sem"] * 52) / 1_000_000, 1),
            "ritmo_camas_sem": int(round(ctx["ritmo_camas_sem"])),
            "camas_instaladas": int(round(ctx["camas_instaladas_total"])),
            "ciclos_anuales": round(ctx["ciclos_anuales"], 1),
            "estandar_cama": cap_cama,
        },
        "cortes_disponibles": list(dict.fromkeys([
            f"{ctx['sem_calc_actual']} (Semana Actual)",
            f"{ctx['sem_calc_next']} (Semana Siguiente)",
        ])),
        "flores_disponibles": ctx["flores_disp"],
        "mensual": mensual,
        "conciliacion": conciliacion,
        "inv_policy": inv_pol,
        "goal_lines": goal_lines,
        "meta": plan_header["meta"],
        "vocabulary": plan_header["vocabulary"],
        "plan_header": plan_header,
    }


def _kpis_ext(rows: list[dict]) -> dict:
    tot_esq = sum(int(r.get("Esquejes", 0) or 0) for r in rows)
    tot_cam = sum(int(r.get("Camas_5200", 0) or 0) for r in rows)
    cam_dir = sum(int(r.get("Camas_5200", 0) or 0) for r in rows if not r.get("Requiere_Sustitucion"))
    cam_sust = sum(int(r.get("Camas_5200", 0) or 0) for r in rows if r.get("Requiere_Sustitucion"))
    return {
        "total_esquejes": tot_esq,
        "total_camas": tot_cam,
        "camas_directas": cam_dir,
        "camas_sustitucion": cam_sust,
        "lotes": len(rows),
    }


def _kpis_canc(rows: list[dict]) -> dict:
    tot_esq = sum(int(r.get("Esquejes_a_Cancelar", 0) or 0) for r in rows)
    tot_cam = sum(int(r.get("Camas_a_Cancelar", 0) or 0) for r in rows)
    inm = sum(1 for r in rows if r.get("Severidad_SOP") == "Inminente")
    neg = sum(1 for r in rows if r.get("Severidad_SOP") == "Negociable")
    return {
        "total_esquejes": tot_esq,
        "total_camas": tot_cam,
        "inminentes": inm,
        "negociables": neg,
        "lotes": len(rows),
    }


def calcular_pedido_mensual(
    db: Session,
    corte_base: str = "",
    sem_inicio_firme: Optional[str] = None,
    ctx: Optional[dict] = None,
) -> dict:
    from app.services.forecast_service import isocalendar_to_string
    from app.services.pedido_domain import get_iso_week_string, resolver_curva_variedad

    ctx = ctx or _load_plan_context(db, corte_base=corte_base)
    df_plan = ctx["df_plan"]
    if df_plan.empty:
        return {"kpis": {}, "semanas_cols": [], "pivot": [], "audit": []}

    sem_ini = (sem_inicio_firme or "").strip() or ctx["sem_firme_default"]
    if not sem_ini.startswith("S"):
        sem_ini = f"S{sem_ini}"

    cap_cama = float(_get_estandar_cama(db))
    records_firme, records_audit = [], []
    for _, row in df_plan.iterrows():
        variedad = str(row["Variedad"]).strip()
        flor_orig = str(row[ctx["col_flor"]]).strip()
        color_orig = str(row["Color"]).strip()
        flor, color = ctx["v_map"].get(variedad.lower(), (flor_orig, color_orig))
        capacidad = pd.to_numeric(row[ctx["col_capacidad"]], errors="coerce")
        if pd.isna(capacidad) or capacidad <= 0:
            continue

        aprov, dia_pico, metodo = resolver_curva_variedad(
            variedad, flor, color, ctx["dyn_lower"], ctx["fc_stats"], ctx["f_stats"], ctx["global_stats"]
        )
        try:
            sem_clean = str(row["Semana"]).strip().split(".")[0].strip()
            fecha_pico = date.fromisocalendar(int(sem_clean[:4]), int(sem_clean[4:]), 4)
            fecha_siembra = fecha_pico - timedelta(days=dia_pico)
            sem_siembra = isocalendar_to_string(fecha_siembra)
            sem_pedido = get_iso_week_string(fecha_siembra - timedelta(weeks=4))
        except Exception:
            continue

        aprov_safe = float(aprov) if aprov is not None and not math.isnan(float(aprov)) and float(aprov) > 0 else 0.90
        aprov_safe = max(0.20, aprov_safe)
        plantas_teoricas = float(capacidad) / aprov_safe
        camas = round(plantas_teoricas / cap_cama) or (1 if plantas_teoricas > 0 else 0)
        esquejes_pedir = int(camas * cap_cama)
        if esquejes_pedir == 0:
            continue

        records_audit.append({
            "Flor": flor,
            "Color": color,
            "Variedad": variedad,
            "Semana_Cosecha": f"S{sem_clean}",
            "Semana_Siembra": f"S{sem_siembra}",
            "Semana_Pedido": sem_pedido,
            "Tallos_Plan": int(round(float(capacidad))),
            "Aprovechamiento_%": round(aprov * 100.0, 1),
            "Dia_Pico": int(dia_pico),
            "Metodo_Curva": metodo,
            "Camas": int(camas),
            "Esquejes_Pedir": esquejes_pedir,
        })
        if sem_pedido >= sem_ini:
            records_firme.append({
                "Flor": flor,
                "Color": color,
                "Variedad": variedad,
                "Semana_Pedido": sem_pedido,
                "Esquejes": esquejes_pedir,
            })

    if not records_firme:
        return {"kpis": {"total_esquejes": 0, "total_camas": 0, "variedades": 0, "semanas": 0, "sem_inicio": sem_ini}, "semanas_cols": [], "pivot": [], "audit": records_audit}

    df_raw = pd.DataFrame(records_firme)
    df_piv = df_raw.groupby(["Flor", "Color", "Variedad", "Semana_Pedido"])["Esquejes"].sum().unstack(fill_value=0).reset_index()
    semanas_cols = sorted([c for c in df_piv.columns if str(c).startswith("S")])
    df_piv = df_piv[["Flor", "Color", "Variedad"] + semanas_cols]
    df_piv["Total"] = df_piv[semanas_cols].sum(axis=1)
    tot_esq = int(df_piv["Total"].sum())
    return {
        "semanas_inicio_opciones": ctx["semanas_inicio_opciones"],
        "kpis": {
            "total_esquejes": tot_esq,
            "total_camas": int(round(tot_esq / cap_cama)),
            "variedades": len(df_piv),
            "semanas": len(semanas_cols),
            "sem_inicio": sem_ini,
        },
        "semanas_cols": semanas_cols,
        "pivot": df_piv.to_dict(orient="records"),
        "audit": records_audit,
    }


def calcular_pedido_extemporaneo(db: Session, corte_base: str = "", filtro_flor: str = "Todas") -> dict:
    from app.models.models import PedidoExtemporaneoSOP
    from app.services.pedido_domain import (
        get_iso_week_string,
        obtener_forecast_52w_completo,
        obtener_semanas_temporada_alta,
        resolver_curva_variedad,
    )

    cap_cama = float(_get_estandar_cama(db))
    ctx = _load_plan_context(db, corte_base=corte_base)
    df_plan = ctx["df_plan"]
    col_flor, col_cap = ctx["col_flor"], ctx["col_capacidad"]
    v_map = ctx["v_map"]

    df_fc = obtener_forecast_52w_completo(db)
    sems_fc = [c for c in df_fc.columns if str(c).startswith("202")]
    fc_melt = df_fc.melt(id_vars=["Flor", "Color", "Variedad"], value_vars=sems_fc, var_name="Semana", value_name="Tallos_Forecast")
    fc_melt["Variedad_Norm"] = fc_melt["Variedad"].astype(str).str.strip().str.lower()
    fc_melt["Flor"] = fc_melt["Variedad_Norm"].map(lambda vn: v_map.get(vn, (None, None))[0]).fillna(fc_melt["Flor"])
    fc_melt["Color"] = fc_melt["Variedad_Norm"].map(lambda vn: v_map.get(vn, (None, None))[1]).fillna(fc_melt["Color"])
    fc_melt["Semana_Clean"] = fc_melt["Semana"].astype(str)

    df_eval_p = df_plan.dropna(subset=[col_cap]).copy()
    df_eval_p = df_eval_p[df_eval_p[col_cap] > 0]
    df_eval_p["Semana_Clean"] = df_eval_p["Semana"].astype(str).str.split(".").str[0].str.strip()
    df_eval_p["Variedad_Norm"] = df_eval_p["Variedad"].astype(str).str.strip().str.lower()
    df_eval_p[col_flor] = df_eval_p["Variedad_Norm"].map(lambda vn: v_map.get(vn, (None, None))[0]).fillna(df_eval_p[col_flor])
    df_eval_p["Color"] = df_eval_p["Variedad_Norm"].map(lambda vn: v_map.get(vn, (None, None))[1]).fillna(df_eval_p["Color"])

    if filtro_flor and filtro_flor != "Todas":
        df_eval_p = df_eval_p[df_eval_p[col_flor] == filtro_flor]
        fc_melt = fc_melt[fc_melt["Flor"] == filtro_flor]

    var_plan = df_eval_p.groupby(["Variedad_Norm", col_flor, "Color", "Variedad", "Semana_Clean"])[col_cap].sum().reset_index()
    var_fc = fc_melt.groupby(["Variedad_Norm", "Semana_Clean"])["Tallos_Forecast"].sum().reset_index()
    var_m = pd.merge(var_plan, var_fc, on=["Variedad_Norm", "Semana_Clean"], how="left")
    var_m["Tallos_Forecast"] = var_m["Tallos_Forecast"].fillna(0)
    var_m["Flor_Norm"] = var_m[col_flor].str.strip().str.lower()
    var_m["Color_Norm"] = var_m["Color"].str.strip().str.lower()
    var_m["Plan_95"] = var_m[col_cap] * 0.95
    var_m["Raw_Deficit"] = (var_m["Plan_95"] - var_m["Tallos_Forecast"]).clip(lower=0)

    gc_plan = var_m.groupby(["Flor_Norm", "Color_Norm", "Semana_Clean"])["Plan_95"].sum().reset_index().rename(columns={"Plan_95": "GC_Plan_95"})
    gc_fc = var_m.groupby(["Flor_Norm", "Color_Norm", "Semana_Clean"])["Tallos_Forecast"].sum().reset_index().rename(columns={"Tallos_Forecast": "GC_FC"})
    gc_raw = var_m.groupby(["Flor_Norm", "Color_Norm", "Semana_Clean"])["Raw_Deficit"].sum().reset_index().rename(columns={"Raw_Deficit": "GC_Raw_Def_Sum"})
    gc_info = gc_plan.merge(gc_fc, on=["Flor_Norm", "Color_Norm", "Semana_Clean"]).merge(gc_raw, on=["Flor_Norm", "Color_Norm", "Semana_Clean"])
    gc_info["GC_Net_Deficit"] = (gc_info["GC_Plan_95"] - gc_info["GC_FC"]).clip(lower=0)

    df_eval = var_m.merge(gc_info, on=["Flor_Norm", "Color_Norm", "Semana_Clean"], how="left")
    mapa_altas = obtener_semanas_temporada_alta()
    is_alta = df_eval["Semana_Clean"].isin(mapa_altas.keys())
    df_eval["Net_Deficit_Var"] = 0.0
    m_std = (~is_alta) & (df_eval["GC_Net_Deficit"] > 50) & (df_eval["GC_Raw_Def_Sum"] > 0) & (df_eval["Raw_Deficit"] > 0)
    df_eval.loc[m_std, "Net_Deficit_Var"] = df_eval.loc[m_std, "GC_Net_Deficit"] * (df_eval.loc[m_std, "Raw_Deficit"] / df_eval.loc[m_std, "GC_Raw_Def_Sum"])
    m_tmp = is_alta & (df_eval["Raw_Deficit"] > 50)
    df_eval.loc[m_tmp, "Net_Deficit_Var"] = df_eval.loc[m_tmp, "Raw_Deficit"]

    canc_activas = {
        (str(c["Variedad"]).strip().lower(), str(c["Semana_Cancelacion"]).strip())
        for c in _read_cancelacion_sql(db)
    }
    eval_adj_map = {
        (str(rw["Variedad_Norm"]), str(rw["Semana_Clean"])): (float(rw["Tallos_Forecast"]), float(rw["Plan_95"]))
        for _, rw in df_eval.iterrows()
    }

    ext_records = []
    for _, r in df_eval[df_eval["Net_Deficit_Var"] > 50].iterrows():
        v = r["Variedad"]
        v_norm = str(v).strip().lower()
        fl, col, sem_cos = r[col_flor], r["Color"], r["Semana_Clean"]
        net_def = float(r["Net_Deficit_Var"])

        aprov, dia_pico, metodo = resolver_curva_variedad(
            v, fl, col, ctx["dyn_lower"], ctx["fc_stats"], ctx["f_stats"], ctx["global_stats"]
        )
        ciclo_total = ctx["v_ciclo_map"].get(v_norm, (dia_pico if dia_pico > 0 else 84))
        try:
            y, w = int(sem_cos[:4]), int(sem_cos[4:])
            f_siem = date.fromisocalendar(y, w, 4) - timedelta(days=ciclo_total)
            sem_siem = get_iso_week_string(f_siem)
            sem_clav = get_iso_week_string(f_siem - timedelta(weeks=3))
            sem_recep = get_iso_week_string(f_siem - timedelta(weeks=4))
        except Exception:
            continue

        if not (ctx["sem_siguiente"] <= sem_recep < ctx["sem_firme_default"]):
            continue
        if (v_norm, sem_recep) in canc_activas:
            continue

        surplus_hombro = 0.0
        for offset in [-1, 1]:
            try:
                dt_adj = date.fromisocalendar(y, w, 4) + timedelta(weeks=offset)
                sem_adj = f"{dt_adj.isocalendar()[0]}{dt_adj.isocalendar()[1]:02d}"
                adj_pair = eval_adj_map.get((v_norm, sem_adj))
                if adj_pair is not None:
                    fc_adj, pl_adj = adj_pair
                    if fc_adj > pl_adj:
                        surplus_hombro += (fc_adj - pl_adj)
            except Exception:
                pass

        net_def_ef = max(0.0, net_def - surplus_hombro)
        if net_def_ef <= 50:
            continue

        aprov_ef = max(0.20, float(aprov)) if (aprov and not pd.isna(aprov) and aprov > 0) else 0.85
        plantas_t = net_def_ef / aprov_ef
        camas = int(round(plantas_t / cap_cama))
        if camas < 1 and plantas_t >= (cap_cama / 2.0):
            camas = 1
        if camas < 1:
            continue

        s_siem_clean = sem_siem.replace("S", "").strip()
        camas_libres = float(ctx["libres_map"].get(s_siem_clean, 0.0))
        ocup_suelo = float(ctx["occ_map"].get(s_siem_clean, ctx.get("camas_instaladas_total", 0)))
        req_sust = bool(camas_libres < camas)
        motivo_reg = f"Alta Temporada ({mapa_altas[sem_cos]}): Cobertura de pico comercial" if sem_cos in mapa_altas else "Déficit biológico neto del Grupo Color (Piso 95%)"

        ext_records.append({
            "Flor": fl, "Color": col, "Variedad": v, "Semana_Cosecha": f"S{sem_cos}",
            "Semana_Siembra": sem_siem, "Semana_Clavado": sem_clav, "Semana_Recepcion_Frio": sem_recep, "Semana_Pedido": sem_recep,
            "Ciclo_Dias": ciclo_total, "Ciclo_Max_Dias": ciclo_total + 3, "Camas_5200": camas, "Esquejes": camas * int(cap_cama),
            "Camas_Libres_Suelo": int(round(camas_libres)), "Camas_Ocupadas_Suelo": int(round(ocup_suelo)),
            "Gobernanza_Capacidad": "Siembra Directa (Camas Libres)" if not req_sust else "Requiere Sustitución Quirúrgica (Suelo 100%)",
            "Requiere_Sustitucion": req_sust,
            "FastTrack_Hombro": f"Absorbe {int(round(surplus_hombro)):,} tll hombro" if surplus_hombro > 1000 else "Estándar",
            "Tallos_Plan": int(round(float(r[col_cap]))), "Plan_Piso_95%": int(round(float(r["Plan_95"]))),
            "Tallos_ForeCast": int(round(float(r["Tallos_Forecast"]))),
            "Balance_Color_Neto": f"Pico {mapa_altas[sem_cos]}" if sem_cos in mapa_altas else f"Déficit Color: {int(round(r['GC_Net_Deficit'])):,} tll",
            "Deficit_Tallos": int(round(net_def_ef)), "Deficit_Bruto": int(round(net_def)),
            "Excedente_Hombro_Absorbido": int(round(surplus_hombro)),
            "Aprovechamiento_%": round(aprov * 100.0, 1), "Plantas_Teoricas": int(round(plantas_t)),
            "Estandar_Cama": "5,200", "Metodo_Curva": metodo, "Motivo": motivo_reg,
        })

    try:
        db.query(PedidoExtemporaneoSOP).filter(PedidoExtemporaneoSOP.estado == "VIGENTE").delete()
        if ext_records:
            db.bulk_save_objects([
                PedidoExtemporaneoSOP(
                    flor=str(x["Flor"]), color=str(x["Color"]), variedad=str(x["Variedad"]),
                    semana_cosecha=str(x["Semana_Cosecha"]), semana_siembra=str(x["Semana_Siembra"]),
                    semana_clavado=str(x["Semana_Clavado"]), semana_recepcion_frio=str(x["Semana_Recepcion_Frio"]),
                    semana_pedido=str(x["Semana_Pedido"]), ciclo_dias=int(x["Ciclo_Dias"]),
                    ciclo_max_dias=int(x["Ciclo_Max_Dias"]), camas_5200=int(x["Camas_5200"]),
                    esquejes=int(x["Esquejes"]), camas_libres_suelo=float(x["Camas_Libres_Suelo"]),
                    camas_ocupadas_suelo=float(x["Camas_Ocupadas_Suelo"]), gobernanza_capacidad=str(x["Gobernanza_Capacidad"]),
                    requiere_sustitucion=bool(x["Requiere_Sustitucion"]), fasttrack_hombro=str(x["FastTrack_Hombro"]),
                    tallos_plan=float(x["Tallos_Plan"]), plan_piso_95=float(x["Plan_Piso_95%"]),
                    tallos_forecast=float(x["Tallos_ForeCast"]), balance_color_neto=str(x["Balance_Color_Neto"]),
                    deficit_tallos=float(x["Deficit_Tallos"]), deficit_bruto=float(x["Deficit_Bruto"]),
                    excedente_hombro_absorbido=float(x["Excedente_Hombro_Absorbido"]),
                    aprovechamiento_pct=float(x["Aprovechamiento_%"]), plantas_teoricas=int(x["Plantas_Teoricas"]),
                    estandar_cama="5,200", metodo_curva=str(x["Metodo_Curva"]), motivo=str(x["Motivo"]), estado="VIGENTE",
                ) for x in ext_records
            ])
        db.commit()
    except Exception as exc:
        logger.error("Error persistiendo PedidoExtemporaneoSOP: %s", exc, exc_info=True)
        db.rollback()
        raise

    return {"rows": ext_records, "kpis": _kpis_ext(ext_records)}


def calcular_cancelaciones(
    db: Session,
    corte_base: str = "",
    filtro_flor: str = "Todas",
    preaviso_semanas: int = 4,
) -> dict:
    from app.models.models import CancelacionSOP
    from app.services.database_sync_service import obtener_pedidos_consolidados_df
    from app.services.pedido_domain import (
        get_iso_week_string,
        obtener_forecast_52w_completo,
        resolver_curva_variedad,
        sumar_semanas_iso,
    )

    cap_cama = float(_get_estandar_cama(db))
    ctx = _load_plan_context(db, corte_base=corte_base)
    df_plan = ctx["df_plan"]
    col_flor, col_cap = ctx["col_flor"], ctx["col_capacidad"]
    v_map = ctx["v_map"]
    sem_min_canc = sumar_semanas_iso(ctx["sem_siguiente"], max(0, int(preaviso_semanas) - 1))

    df_fc = obtener_forecast_52w_completo(db)
    sems_fc = [c for c in df_fc.columns if str(c).startswith("202")]
    fc_melt = df_fc.melt(id_vars=["Flor", "Color", "Variedad"], value_vars=sems_fc, var_name="Semana", value_name="Tallos_Forecast")
    fc_melt["Variedad_Norm"] = fc_melt["Variedad"].astype(str).str.strip().str.lower()
    fc_melt["Flor"] = fc_melt["Variedad_Norm"].map(lambda vn: v_map.get(vn, (None, None))[0]).fillna(fc_melt["Flor"])
    fc_melt["Color"] = fc_melt["Variedad_Norm"].map(lambda vn: v_map.get(vn, (None, None))[1]).fillna(fc_melt["Color"])
    fc_melt["Semana_Clean"] = fc_melt["Semana"].astype(str)

    df_eval_p = df_plan.dropna(subset=[col_cap]).copy()
    df_eval_p = df_eval_p[df_eval_p[col_cap] > 0]
    df_eval_p["Semana_Clean"] = df_eval_p["Semana"].astype(str).str.split(".").str[0].str.strip()
    df_eval_p["Variedad_Norm"] = df_eval_p["Variedad"].astype(str).str.strip().str.lower()
    df_eval_p[col_flor] = df_eval_p["Variedad_Norm"].map(lambda vn: v_map.get(vn, (None, None))[0]).fillna(df_eval_p[col_flor])
    df_eval_p["Color"] = df_eval_p["Variedad_Norm"].map(lambda vn: v_map.get(vn, (None, None))[1]).fillna(df_eval_p["Color"])

    if filtro_flor and filtro_flor != "Todas":
        df_eval_p = df_eval_p[df_eval_p[col_flor] == filtro_flor]
        fc_melt = fc_melt[fc_melt["Flor"] == filtro_flor]

    var_plan = df_eval_p.groupby(["Variedad_Norm", col_flor, "Color", "Variedad", "Semana_Clean"])[col_cap].sum().reset_index()
    var_fc = fc_melt.groupby(["Variedad_Norm", "Semana_Clean"])["Tallos_Forecast"].sum().reset_index()
    var_m = pd.merge(var_plan, var_fc, on=["Variedad_Norm", "Semana_Clean"], how="left")
    var_m["Tallos_Forecast"] = var_m["Tallos_Forecast"].fillna(0)
    var_m["Flor_Norm"] = var_m[col_flor].str.strip().str.lower()
    var_m["Color_Norm"] = var_m["Color"].str.strip().str.lower()
    var_m["Plan_95"] = var_m[col_cap] * 0.95
    var_m["Raw_Surplus"] = (var_m["Tallos_Forecast"] - var_m[col_cap] * 1.05).clip(lower=0)

    gc_plan = var_m.groupby(["Flor_Norm", "Color_Norm", "Semana_Clean"])[col_cap].sum().reset_index().rename(columns={col_cap: "GC_Plan"})
    gc_fc = var_m.groupby(["Flor_Norm", "Color_Norm", "Semana_Clean"])["Tallos_Forecast"].sum().reset_index().rename(columns={"Tallos_Forecast": "GC_FC"})
    gc_raw = var_m.groupby(["Flor_Norm", "Color_Norm", "Semana_Clean"])["Raw_Surplus"].sum().reset_index().rename(columns={"Raw_Surplus": "GC_Raw_Sur_Sum"})
    gc_info = gc_plan.merge(gc_fc, on=["Flor_Norm", "Color_Norm", "Semana_Clean"]).merge(gc_raw, on=["Flor_Norm", "Color_Norm", "Semana_Clean"])
    gc_info["GC_Net_Surplus"] = (gc_info["GC_FC"] - gc_info["GC_Plan"] * 1.05).clip(lower=0)

    df_eval = var_m.merge(gc_info, on=["Flor_Norm", "Color_Norm", "Semana_Clean"], how="left")
    df_eval["Net_Surplus_Var"] = 0.0
    m_sur = (df_eval["GC_Net_Surplus"] > 50) & (df_eval["GC_Raw_Sur_Sum"] > 0) & (df_eval["Raw_Surplus"] > 0)
    df_eval.loc[m_sur, "Net_Surplus_Var"] = df_eval.loc[m_sur, "GC_Net_Surplus"] * (df_eval.loc[m_sur, "Raw_Surplus"] / df_eval.loc[m_sur, "GC_Raw_Sur_Sum"])

    ped_confirmado_map = {}
    df_pm_sql = obtener_pedidos_consolidados_df(db=db)
    if isinstance(df_pm_sql, pd.DataFrame) and not df_pm_sql.empty:
        df_pm_sql["Var_Norm"] = df_pm_sql["Variedad"].astype(str).str.strip().str.lower()
        df_pm_sql["Sem_Clean"] = df_pm_sql["Semana_Pedido"].astype(str).apply(lambda s: s if s.startswith("S") else f"S{s}")
        ped_confirmado_map = df_pm_sql.groupby(["Var_Norm", "Sem_Clean"])["Esquejes"].sum().to_dict()
    ped_disp_map = ped_confirmado_map.copy()
    eval_adj_map = {
        (str(rw["Variedad_Norm"]), str(rw["Semana_Clean"])): (float(rw["Tallos_Forecast"]), float(rw["Plan_95"]))
        for _, rw in df_eval.iterrows()
    }

    ext_activos = {
        (str(e["Variedad"]).strip().lower(), str(e["Semana_Pedido"]).strip())
        for e in _read_extemporaneo_sql(db)
    }

    canc_records = []
    for _, r in df_eval[df_eval["Net_Surplus_Var"] > 50].iterrows():
        v = r["Variedad"]
        v_norm = str(v).strip().lower()
        fl, col, sem_cos = r[col_flor], r["Color"], r["Semana_Clean"]
        net_surplus = float(r["Net_Surplus_Var"])

        aprov, dia_pico, _ = resolver_curva_variedad(
            v, fl, col, ctx["dyn_lower"], ctx["fc_stats"], ctx["f_stats"], ctx["global_stats"]
        )
        ciclo_total = ctx["v_ciclo_map"].get(v_norm, (dia_pico if dia_pico > 0 else 84))
        try:
            y, w = int(sem_cos[:4]), int(sem_cos[4:])
            f_siem = date.fromisocalendar(y, w, 4) - timedelta(days=ciclo_total)
            sem_siem = get_iso_week_string(f_siem)
            sem_clav = get_iso_week_string(f_siem - timedelta(weeks=3))
            sem_canc = get_iso_week_string(f_siem - timedelta(weeks=4))
        except Exception:
            continue

        deficit_hombro = 0.0
        for offset in [-1, 1]:
            try:
                dt_adj = date.fromisocalendar(y, w, 4) + timedelta(weeks=offset)
                sem_adj = f"{dt_adj.isocalendar()[0]}{dt_adj.isocalendar()[1]:02d}"
                adj_pair = eval_adj_map.get((v_norm, sem_adj))
                if adj_pair is not None:
                    fc_adj, pl_adj = adj_pair
                    if fc_adj < pl_adj:
                        deficit_hombro += (pl_adj - fc_adj)
            except Exception:
                pass

        net_sur_ef = max(0.0, net_surplus - deficit_hombro)
        if net_sur_ef <= 50 or not (sem_min_canc <= sem_canc <= ctx["sem_firme_ant"]):
            continue
        if (v_norm, sem_canc) in ext_activos:
            continue

        esq_conf = ped_confirmado_map.get((v_norm, sem_canc), 0)
        esq_disp = ped_disp_map.get((v_norm, sem_canc), 0)
        if esq_disp <= 0:
            continue

        aprov_safe = float(aprov) if aprov is not None and not math.isnan(float(aprov)) and float(aprov) > 0 else 0.90
        aprov_safe = max(0.20, aprov_safe)
        camas_canc = int((net_sur_ef / aprov_safe) // cap_cama)
        if camas_canc < 1:
            continue

        tallos_canc = camas_canc * cap_cama * aprov_safe
        plan_piso_95 = float(r[col_cap]) * 0.95
        if (float(r["Tallos_Forecast"]) - tallos_canc) < plan_piso_95:
            camas_canc = int(max(0, (float(r["Tallos_Forecast"]) - plan_piso_95) // (cap_cama * aprov_safe)))
        esquejes_canc = camas_canc * int(cap_cama)
        if esquejes_canc > esq_disp:
            camas_canc = int(esq_disp // cap_cama)
            esquejes_canc = camas_canc * int(cap_cama)
        if camas_canc < 1:
            continue

        tallos_canc = camas_canc * cap_cama * aprov_safe
        ped_disp_map[(v_norm, sem_canc)] -= esquejes_canc
        esq_rest = ped_disp_map[(v_norm, sem_canc)]
        restante_fc = float(r["Tallos_Forecast"]) - tallos_canc
        cump_rest = round((restante_fc / float(r[col_cap])) * 100.0, 1) if float(r[col_cap]) > 0 else 100.0
        sem_siem_clean = sem_siem.replace("S", "").strip()
        camas_libres = float(ctx["libres_map"].get(sem_siem_clean, 0.0))
        cump_fc = round((float(r["Tallos_Forecast"]) / float(r[col_cap])) * 100.0, 1) if float(r[col_cap]) > 0 else 100.0
        es_cuello = camas_libres < camas_canc or camas_libres <= 0
        es_110 = cump_fc > 110.0

        if es_110 or es_cuello:
            sev = "Inminente"
            motivo = f"Suelo Saturado ({camas_libres:.0f} cam) y Sobrecupo {cump_fc:.1f}%" if (es_110 and es_cuello) else (
                f"Sobrecupo Crítico {cump_fc:.1f}% (>110% Plan)" if es_110 else f"Cuello de Botella en Suelo ({camas_libres:.0f} cam)"
            )
            desc_plano, accion = True, "Frenar Clavado en Plano"
        else:
            sev = "Negociable"
            motivo = f"Holgura en Suelo ({camas_libres:.0f} cam) y Plan tolerable ({cump_fc:.1f}% <= 110%)"
            desc_plano, accion = False, "Espera Proveedor (Se clava si llega)"

        canc_records.append({
            "Flor": fl, "Color": col, "Variedad": v, "Semana_Cosecha": f"S{sem_cos}",
            "Semana_Siembra": sem_siem, "Semana_Clavado": sem_clav, "Semana_Recepcion_Frio": sem_canc, "Semana_Cancelacion": sem_canc,
            "Ciclo_Dias": ciclo_total, "Ciclo_Max_Dias": ciclo_total + 3, "Severidad_SOP": sev,
            "Accion_Operativa": accion, "Motivo_Gobernanza": motivo, "Descontar_Plano": desc_plano,
            "Camas_Libres_Campo": camas_libres, "Cumplimiento_FC_%": cump_fc,
            "FastTrack_Hombro": f"Protege {int(round(deficit_hombro)):,} tll hombro" if deficit_hombro > 1000 else "Estándar",
            "Esquejes_Confirmados": int(round(esq_conf)), "Camas_a_Cancelar": camas_canc,
            "Esquejes_a_Cancelar": esquejes_canc, "Esquejes_Restantes": int(round(esq_rest)),
            "Tallos_Plan": int(round(float(r[col_cap]))), "Plan_Piso_95%": int(round(plan_piso_95)),
            "Plan_con_Buffer_105%": int(round(float(r[col_cap]) * 1.05)), "Tallos_ForeCast": int(round(float(r["Tallos_Forecast"]))),
            "Excedente_Color_Neto": f"Exceso Color >5%: {int(round(r['GC_Net_Surplus'])):,} tll",
            "Excedente_Tallos": int(round(net_sur_ef)), "Excedente_Bruto": int(round(net_surplus)),
            "Deficit_Hombro_Protegido": int(round(deficit_hombro)), "Aprovechamiento_%": round(aprov * 100.0, 1),
            "Finca_Cumplimiento_%": cump_rest, "Finca_Margen_Tallos": int(round(restante_fc - float(r[col_cap]))),
            "Gobernanza_Riesgo": sev, "Es_Segura": True, "Motivo": motivo,
        })

    try:
        db.query(CancelacionSOP).filter(CancelacionSOP.estado == "VIGENTE").delete()
        if canc_records:
            db.bulk_save_objects([
                CancelacionSOP(
                    flor=str(x["Flor"]), color=str(x["Color"]), variedad=str(x["Variedad"]),
                    semana_cosecha=str(x["Semana_Cosecha"]), semana_siembra=str(x["Semana_Siembra"]),
                    semana_clavado=str(x["Semana_Clavado"]), semana_recepcion_frio=str(x["Semana_Recepcion_Frio"]),
                    semana_cancelacion=str(x["Semana_Cancelacion"]), ciclo_dias=int(x["Ciclo_Dias"]),
                    ciclo_max_dias=int(x["Ciclo_Max_Dias"]), severidad_sop=str(x["Severidad_SOP"]),
                    accion_operativa=str(x["Accion_Operativa"]), motivo_gobernanza=str(x["Motivo_Gobernanza"]),
                    descontar_plano=bool(x["Descontar_Plano"]), camas_libres_campo=float(x["Camas_Libres_Campo"]),
                    cumplimiento_fc_pct=float(x["Cumplimiento_FC_%"]), fasttrack_hombro=str(x["FastTrack_Hombro"]),
                    esquejes_confirmados=int(x["Esquejes_Confirmados"]), camas_a_cancelar=int(x["Camas_a_Cancelar"]),
                    esquejes_a_cancelar=int(x["Esquejes_a_Cancelar"]), esquejes_restantes=int(x["Esquejes_Restantes"]),
                    tallos_plan=float(x["Tallos_Plan"]), plan_piso_95=float(x["Plan_Piso_95%"]),
                    plan_con_buffer_105=float(x["Plan_con_Buffer_105%"]), tallos_forecast=float(x["Tallos_ForeCast"]),
                    excedente_color_neto=str(x["Excedente_Color_Neto"]), excedente_tallos=float(x["Excedente_Tallos"]),
                    excedente_bruto=float(x["Excedente_Bruto"]), deficit_hombro_protegido=float(x["Deficit_Hombro_Protegido"]),
                    aprovechamiento_pct=float(x["Aprovechamiento_%"]), finca_cumplimiento_pct=float(x["Finca_Cumplimiento_%"]),
                    finca_margen_tallos=float(x["Finca_Margen_Tallos"]), gobernanza_riesgo=str(x["Gobernanza_Riesgo"]),
                    es_segura=True, motivo=str(x["Motivo"]), estado="VIGENTE",
                ) for x in canc_records
            ])
        db.commit()
    except Exception as exc:
        logger.error("Error persistiendo PedidoExtemporaneoSOP: %s", exc, exc_info=True)
        db.rollback()
        raise

    return {"rows": canc_records, "kpis": _kpis_canc(canc_records)}


def exportar_pedido_excel(db: Session, tipo: str, corte_base: str = "", sem_inicio_firme: Optional[str] = None) -> tuple[bytes, str]:
    from app.services.pedido_domain import exportar_matriz_estandar_erp

    ctx = _load_plan_context(db, corte_base=corte_base)
    if tipo == "extemporaneo":
        df = pd.DataFrame(_read_extemporaneo_sql(db))
        b_bytes = exportar_matriz_estandar_erp(
            df,
            col_semana="Semana_Pedido",
            col_valor="Esquejes",
            preservar_historico_master=False,
            semana_inicio=ctx["sem_siguiente"],
            semana_fin=ctx["sem_firme_default"],
            return_df=False,
        )
        return b_bytes, f"Pedido_Extemporaneo_ERP_{date.today()}.xlsx"
    if tipo == "cancelacion":
        df = pd.DataFrame(_read_cancelacion_sql(db))
        b_bytes = exportar_matriz_estandar_erp(
            df,
            col_semana="Semana_Cancelacion",
            col_valor="Esquejes_a_Cancelar",
            preservar_historico_master=False,
            semana_inicio=ctx["sem_siguiente"],
            semana_fin=ctx["sem_firme_default"],
            return_df=False,
        )
        return b_bytes, f"Cancelaciones_ERP_{date.today()}.xlsx"
    if tipo == "mensual":
        from app.core.normalizers import append_xlsx_meta_sheet, build_inv_policy, build_plan_meta
        res = calcular_pedido_mensual(db, corte_base=corte_base, sem_inicio_firme=sem_inicio_firme)
        df = pd.DataFrame(res.get("pivot", []))
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine="openpyxl") as wr:
            df.to_excel(wr, index=False, sheet_name="Pedido_Mensual")
            pd.DataFrame(res.get("audit", [])).to_excel(wr, index=False, sheet_name="Auditoria_5200")
            append_xlsx_meta_sheet(wr, build_plan_meta("mva", "CH", ctx["sem_firme_default"], len(res.get("semanas_cols", []))), build_inv_policy(db=db))
        return buf.getvalue(), f"Pedido_Mensual_MVA_{date.today()}.xlsx"
    from app.core.normalizers import append_xlsx_meta_sheet, build_inv_policy, build_plan_meta
    conc = build_conciliacion(_read_extemporaneo_sql(db), _read_cancelacion_sql(db))
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as wr:
        pd.DataFrame(conc.get("registros", [])).to_excel(wr, index=False, sheet_name="Conciliacion_Neta")
        append_xlsx_meta_sheet(wr, build_plan_meta("mva_conciliacion", "CH", ctx["sem_firme_default"], 0), build_inv_policy(db=db))
    return buf.getvalue(), f"Conciliacion_Neta_SOP_{date.today()}.xlsx"
