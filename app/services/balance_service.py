"""
app/services/balance_service.py
Servicio desacoplado de Balance S&OP (0 imports de Streamlit).
Provee la Única Fuente de Verdad (SSOT) para la serie oficial del Plan Maestro a 52 semanas,
garantizando concordancia exacta (diff == 0) entre M01 (Dashboard S&OP) y M03 (Balance S&OP).
"""

from typing import Dict, Any, List, Optional
import pandas as pd
from sqlalchemy.orm import Session


def _normalizar_semana_plan(val: Any) -> str:
    from app.core.normalizers import normalizar_codigo_semana
    return normalizar_codigo_semana(val)


def obtener_serie_plan_maestro_52w(
    db: Session,
    semanas_objetivo: List[str],
    df_plan: Optional[pd.DataFrame] = None,
    preferir_plan_original: bool = False,
) -> Dict[str, Any]:
    """
    Calcula la serie semanal oficial del Plan Maestro para el horizonte solicitado
    (ej. 52 semanas en M01 y vista PER52 en M03) usando exactamente la misma columna
    y normalización de semanas.
    """
    from app.services.database_sync_service import obtener_plan_aprobado_df

    df_raw = df_plan.copy() if df_plan is not None else obtener_plan_aprobado_df(db)
    sems_norm = [_normalizar_semana_plan(s) for s in (semanas_objetivo or [])]
    serie_plan = pd.Series(0.0, index=semanas_objetivo, dtype=float)

    if df_raw is None or df_raw.empty or "Semana" not in df_raw.columns or not semanas_objetivo:
        return {
            "serie_plan": serie_plan,
            "total_plan": 0.0,
            "columna_fuente": "Tallos a Producir (Capacidad)",
            "df_plan_clean": pd.DataFrame(),
        }

    cols_prioridad = (
        ["Tallos Pedidos (Plan)", "Tallos a Producir (Capacidad)", "Suma de Tallos"]
        if preferir_plan_original
        else ["Tallos a Producir (Capacidad)", "Tallos Pedidos (Plan)", "Suma de Tallos"]
    )
    col_cap = next((c for c in cols_prioridad if c in df_raw.columns), "Suma de Tallos")

    df_clean = df_raw.copy()
    if col_cap not in df_clean.columns:
        return {
            "serie_plan": serie_plan,
            "total_plan": float(serie_plan.sum()),
        }
    df_clean["Semana_str"] = df_clean["Semana"].apply(_normalizar_semana_plan)
    grp = df_clean.groupby("Semana_str")[col_cap].sum()

    if not preferir_plan_original and col_cap == "Tallos a Producir (Capacidad)" and "Tallos Pedidos (Plan)" in df_clean.columns:
        from app.core.config_provider import get_config
        factor_max = 1.0 + max(0.0, float(get_config().get_tolerancia_sobrecupo_pct())) / 100.0
        grp_orig = df_clean.groupby("Semana_str")["Tallos Pedidos (Plan)"].sum()
        for s_idx in grp.index:
            orig_v = float(grp_orig.get(s_idx, 0.0))
            if orig_v > 0:
                grp[s_idx] = min(float(grp[s_idx]), orig_v * factor_max)

    for orig_s, norm_s in zip(semanas_objetivo, sems_norm):
        if norm_s in grp.index:
            serie_plan[orig_s] = float(grp[norm_s])

    return {
        "serie_plan": serie_plan,
        "total_plan": float(serie_plan.sum()),
        "columna_fuente": col_cap,
        "df_plan_clean": df_clean,
    }


def obtener_resumen_temporadas_plan_maestro(
    db: Session,
    df_fc: pd.DataFrame,
    df_plan: Optional[pd.DataFrame] = None
) -> Dict[str, Any]:
    """
    Fuente oficial única para cobertura de temporadas clave (San Valentín y Madres)
    contra la serie unificada del Plan Maestro (`Tallos a Producir (Capacidad)`).
    """
    ventanas = {
        "San Valentin": ["202703", "202704", "202705"],
        "Madres": ["202715", "202716", "202717"],
    }
    todas_sems = [s for lst in ventanas.values() for s in lst]
    plan_res = obtener_serie_plan_maestro_52w(db, todas_sems, df_plan=df_plan)
    serie_p = plan_res["serie_plan"]

    from app.core.normalizers import clasificar_cobertura_ibcs_meta

    out = {}
    for nombre, sems in ventanas.items():
        cols_ok = [s for s in sems if df_fc is not None and not df_fc.empty and s in df_fc.columns]
        oferta = float(df_fc[cols_ok].sum().sum()) if cols_ok else 0.0
        plan = float(sum(serie_p.get(s, 0.0) for s in sems))
        cob = (oferta / plan * 100.0) if plan > 0 else 100.0
        meta_ibcs = clasificar_cobertura_ibcs_meta(cob)
        out[nombre] = {
            "semanas": sems,
            "oferta": oferta,
            "plan": plan,
            "cobertura_pct": round(cob, 2),
            "diferencia": oferta - plan,
            "semantic_role": meta_ibcs["semantic_role"],
            "ibcs_tier": meta_ibcs["ibcs_tier"],
        }
    return out
