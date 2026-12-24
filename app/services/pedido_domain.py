"""
Lógica pura de dominio y exportación ERP para Pedido MVA (Clean Architecture — sin Streamlit ni app.ui).
"""
import io
import json
from datetime import date, timedelta

import pandas as pd

from app.models.models import Variedad
from app.services.forecast_service import calcular_curvas_dinamicas


def obtener_semanas_temporada_alta() -> dict[str, str]:
    """
    Obtiene dinámicamente las semanas de alta temporada desde config_provider (100% SQLite SSOT).
    Permite operar en cualquier año de forma atemporal y configurable.
    Retorna un diccionario { '202715': 'Madres', '202703': 'San Valentín', ... }
    """
    mapa_temporadas = {}
    try:
        from app.core.config_provider import get_config
        temps = get_config().get_temporadas()
        for t in temps:
            nombre = t.get("Temporada", "").strip()
            domingo = t.get("Domingo Activo", False)
            if domingo or any(p in nombre.lower() for p in ["madre", "valentin", "navidad", "fall"]):
                s_ini = str(t.get("Semana Inicio")).replace(".0", "").strip()
                s_fin = str(t.get("Semana Fin")).replace(".0", "").strip()
                for s_lbl in generar_rango_semanas_iso(f"S{s_ini}", f"S{s_fin}"):
                    mapa_temporadas[s_lbl.lstrip("S")] = nombre
    except Exception:
        pass
    return mapa_temporadas


def cargar_parametros_capacidad_general() -> dict:
    """Carga parámetros de capacidad desde config_provider (100% SQLite SSOT)."""
    try:
        from app.core.config_provider import get_config
        cfg = get_config()
        sede = cfg.get_sede()
        if sede and getattr(sede, "capacidad_bloques_json", None):
            return json.loads(sede.capacidad_bloques_json)
    except Exception:
        pass
    return {}


def get_iso_week_string(dt: date) -> str:
    y, w, _ = dt.isocalendar()
    return f"S{y}{w:02d}"


def sumar_semanas_iso(sem_str: str, n_semanas: int = 4) -> str:
    """Suma n semanas a un código ISO (ej. 'S202640' -> 'S202644' o '202640' -> '202644')."""
    s = str(sem_str).replace("S", "").replace("s", "").strip()
    try:
        y = int(s[:4])
        w = int(s[4:])
        dt = date.fromisocalendar(y, w, 1) + timedelta(weeks=n_semanas)
        iso = dt.isocalendar()
        prefix = "S" if str(sem_str).strip().startswith(("S", "s")) else ""
        return f"{prefix}{iso.year}{iso.week:02d}"
    except Exception:
        return str(sem_str)


def generar_rango_semanas_iso(sem_desde: str, sem_hasta: str) -> list:
    """Genera lista de semanas ISO consecutivas 'SYYYYWW' desde sem_desde hasta sem_hasta inclusive."""
    s_d = str(sem_desde).replace("S", "").replace("s", "").strip()
    s_h = str(sem_hasta).replace("S", "").replace("s", "").strip()
    try:
        y_d, w_d = int(s_d[:4]), int(s_d[4:])
        y_h, w_h = int(s_h[:4]), int(s_h[4:])
        dt_cur = date.fromisocalendar(y_d, w_d, 4)
        dt_end = date.fromisocalendar(y_h, w_h, 4)
        if dt_cur > dt_end:
            dt_cur, dt_end = dt_end, dt_cur
    except Exception:
        return [f"S{s_d}"]

    res = []
    while dt_cur <= dt_end:
        y, w, _ = dt_cur.isocalendar()
        res.append(f"S{y}{w:02d}")
        dt_cur += timedelta(weeks=1)
    return res


def obtener_stats_jerarquicos(db, alpha: float = None, num_ciclos: int = None):
    """
    Construye las estadísticas jerárquicas biológicas para el pedido de esquejes:
    1. Curva específica de la variedad
    2. Promedio ponderado por [Flor, Color]
    3. Promedio por [Flor]
    4. Promedio Global de la Finca
    """
    dyn_curves = calcular_curvas_dinamicas(alpha=alpha, num_ciclos=num_ciclos, db=db)
    vars_db = db.query(Variedad).all()
    v_map = {(v.nombre or "").strip().lower(): ((v.flor or "").strip(), (v.color or "").strip()) for v in vars_db}

    curve_records = []
    for var_name, stats in dyn_curves.items():
        sc = sum(stats.get(f"c{i}", 0) for i in range(1, 16))
        if sc <= 0:
            sc = stats.get("aprov", 0)
        dia_pico = stats.get("dia_pico", 90)
        flor, color = v_map.get(var_name.strip().lower(), ("Unknown", "Unknown"))

        curve_records.append({
            "var_norm": var_name.strip().lower(),
            "flor": flor,
            "flor_norm": flor.strip().lower(),
            "color": color,
            "color_norm": color.strip().lower(),
            "aprov": sc,
            "dia_pico": dia_pico,
        })

    df_c = pd.DataFrame(curve_records)

    fc_stats = {}
    if not df_c.empty and "flor_norm" in df_c.columns:
        fc_stats = df_c.groupby(["flor_norm", "color_norm"]).agg(
            aprov=("aprov", "mean"),
            dia_pico=("dia_pico", lambda x: int(round(x.mean()))),
        ).to_dict("index")

    f_stats = {}
    if not df_c.empty and "flor_norm" in df_c.columns:
        f_stats = df_c.groupby("flor_norm").agg(
            aprov=("aprov", "mean"),
            dia_pico=("dia_pico", lambda x: int(round(x.mean()))),
        ).to_dict("index")

    global_aprov = df_c["aprov"].mean() if not df_c.empty else 0.808
    global_dia_pico = int(round(df_c["dia_pico"].mean())) if not df_c.empty else 93
    global_stats = {"aprov": global_aprov, "dia_pico": global_dia_pico}

    dyn_lower = {k.strip().lower(): v for k, v in dyn_curves.items()}
    return dyn_curves, dyn_lower, fc_stats, f_stats, global_stats


def resolver_curva_variedad(
    variedad: str,
    flor: str,
    color: str,
    dyn_lower: dict,
    fc_stats: dict,
    f_stats: dict,
    global_stats: dict,
):
    v_norm = str(variedad).strip().lower()
    fl_norm = str(flor).strip().lower()
    col_norm = str(color).strip().lower()

    if v_norm in dyn_lower:
        v_data = dyn_lower[v_norm]
        sc = sum(v_data.get(f"c{i}", 0) for i in range(1, 16))
        if sc <= 0:
            sc = v_data.get("aprov", 0)
        if sc > 0:
            dp = v_data.get("dia_pico", 90)
            return sc, dp, "Curva Histórica Real"

    if (fl_norm, col_norm) in fc_stats:
        s = fc_stats[(fl_norm, col_norm)]
        return s["aprov"], s["dia_pico"], f"Promedio Flor-Color ({flor} - {color})"

    if fl_norm in f_stats:
        s = f_stats[fl_norm]
        return s["aprov"], s["dia_pico"], f"Promedio Tipo de Flor ({flor})"

    return global_stats["aprov"], global_stats["dia_pico"], "Promedio Global Finca"


def exportar_matriz_estandar_erp(
    df_records: pd.DataFrame,
    col_semana: str = "Semana_Pedido",
    col_valor: str = "Esquejes",
    preservar_historico_master: bool = False,
    master_file: str = "PedidoConsolidado_master.xlsx",
    semana_inicio: str = None,
    semana_fin: str = None,
    return_df: bool = False,
):
    """
    Genera un archivo Excel exactamente con la estructura estándar requerida por la plataforma ERP:
    - Hoja única: 'Hoja1'
    - Columnas: 'Flor', 'Color', 'Variedad', seguidas de las semanas 'S{YYYYWW}'
    """
    if df_records.empty and not preservar_historico_master:
        if semana_inicio:
            s_ini = semana_inicio if semana_inicio.startswith("S") else f"S{semana_inicio}"
            s_end = semana_fin if semana_fin else s_ini
            rango_cols = generar_rango_semanas_iso(s_ini, s_end)
            df_empty = pd.DataFrame(columns=["Flor", "Color", "Variedad"] + rango_cols)
        else:
            df_empty = pd.DataFrame(columns=["Flor", "Color", "Variedad"])
        out = io.BytesIO()
        with pd.ExcelWriter(out, engine="openpyxl") as writer:
            df_empty.to_excel(writer, sheet_name="Hoja1", index=False)
        if return_df:
            return out.getvalue(), df_empty
        return out.getvalue()

    df_rec = df_records.copy()
    if not df_rec.empty:
        df_rec[col_semana] = df_rec[col_semana].astype(str).str.strip().str.replace(r"\.0$", "", regex=True)
        df_rec[col_semana] = df_rec[col_semana].apply(lambda x: x if x.startswith("S") else f"S{x}")
        df_pivot = df_rec.groupby(["Flor", "Color", "Variedad", col_semana])[col_valor].sum().unstack(fill_value=0).reset_index()
        semanas_nuevas = sorted([c for c in df_pivot.columns if str(c).startswith("S")])
        df_pivot.columns.name = None
    else:
        df_pivot = pd.DataFrame(columns=["Flor", "Color", "Variedad"])
        semanas_nuevas = []

    if semana_inicio:
        s_ini = semana_inicio if semana_inicio.startswith("S") else f"S{semana_inicio}"
        if semana_fin:
            s_end = semana_fin if semana_fin.startswith("S") else f"S{semana_fin}"
        else:
            s_end = max(semanas_nuevas) if semanas_nuevas else s_ini

        if s_end < s_ini:
            s_end = s_ini

        rango_cols = generar_rango_semanas_iso(s_ini, s_end)
        for c_sem in rango_cols:
            if c_sem not in df_pivot.columns:
                df_pivot[c_sem] = 0
        semanas_nuevas = rango_cols
        df_pivot = df_pivot[["Flor", "Color", "Variedad"] + semanas_nuevas]

    if preservar_historico_master:
        df_m = pd.DataFrame()
        try:
            from app.services.database_sync_service import obtener_pedidos_consolidados_df
            df_sql_p = obtener_pedidos_consolidados_df(db=None)
            if not df_sql_p.empty:
                df_sql_p["Semana_Pedido"] = df_sql_p["Semana_Pedido"].astype(str).apply(lambda s: s if s.startswith("S") else f"S{s}")
                df_m = df_sql_p.pivot_table(
                    index=["Flor", "Color", "Variedad"],
                    columns="Semana_Pedido",
                    values="Esquejes",
                    aggfunc="sum",
                    fill_value=0,
                ).reset_index()
                df_m.columns.name = None
        except Exception:
            df_m = pd.DataFrame()

        if not df_m.empty:
            try:
                if "Variedad" in df_m.columns:
                    df_m = df_m.dropna(subset=["Variedad"])
                    df_m = df_m[~df_m["Variedad"].astype(str).str.strip().str.lower().isin(["nan", "total", "none", "", "null", "0"])]
                ren_m = {c: f"S{str(c).replace('.0', '')}" for c in df_m.columns if str(c).startswith("202") and len(str(c).replace(".0", "")) == 6}
                if ren_m:
                    df_m = df_m.rename(columns=ren_m)

                semanas_m = sorted([c for c in df_m.columns if str(c).startswith("S202")])
                semanas_hist = [s for s in semanas_m if s not in semanas_nuevas]

                if semanas_hist:
                    df_m_sub = df_m[["Flor", "Color", "Variedad"] + semanas_hist].copy()
                    for c in ["Flor", "Color", "Variedad"]:
                        df_m_sub[c] = df_m_sub[c].astype(str).str.strip()
                        if c in df_pivot.columns:
                            df_pivot[c] = df_pivot[c].astype(str).str.strip()

                    df_merged = pd.merge(df_m_sub, df_pivot, on=["Flor", "Color", "Variedad"], how="outer")
                    all_semanas = sorted(list(set(semanas_hist + semanas_nuevas)))
                    for s in all_semanas:
                        if s not in df_merged.columns:
                            df_merged[s] = 0.0
                        else:
                            df_merged[s] = pd.to_numeric(df_merged[s], errors="coerce").fillna(0)

                    df_pivot = df_merged[["Flor", "Color", "Variedad"] + all_semanas].sort_values(["Flor", "Color", "Variedad"]).reset_index(drop=True)
            except Exception:
                if semanas_nuevas:
                    df_pivot = df_pivot[["Flor", "Color", "Variedad"] + semanas_nuevas]
    else:
        if semanas_nuevas:
            df_pivot = df_pivot[["Flor", "Color", "Variedad"] + semanas_nuevas]

    if "cancel" in str(col_valor).lower():
        try:
            from app.core.database import SessionLocal
            from app.models.models import PedidoConsolidado
            _db_chk = SessionLocal()
            try:
                rows_ped = _db_chk.query(PedidoConsolidado.variedad, PedidoConsolidado.semana_pedido, PedidoConsolidado.esquejes).all()
                conf_map_chk = {}
                for v_c, s_c, e_c in rows_ped:
                    s_str = f"S{str(s_c).replace('S','')}"
                    conf_map_chk[(str(v_c).strip().lower(), s_str)] = float(e_c or 0)
            finally:
                _db_chk.close()

            semanas_chk = [c for c in df_pivot.columns if str(c).startswith("S202")]
            for sem_col in semanas_chk:
                for idx_row in df_pivot.index:
                    v_n = str(df_pivot.at[idx_row, "Variedad"]).strip().lower()
                    c_val_curr = df_pivot.at[idx_row, sem_col]
                    if pd.notna(c_val_curr) and c_val_curr > 0:
                        max_conf = conf_map_chk.get((v_n, sem_col), 0)
                        if c_val_curr > max_conf:
                            df_pivot.at[idx_row, sem_col] = max_conf
        except Exception:
            pass

    out = io.BytesIO()
    with pd.ExcelWriter(out, engine="openpyxl") as writer:
        df_pivot.to_excel(writer, sheet_name="Hoja1", index=False)
    if return_df:
        return out.getvalue(), df_pivot
    return out.getvalue()


def obtener_forecast_52w_completo(db):
    """
    Obtiene la matriz de pronóstico consolidada de cosecha para las 52 semanas:
    Inventario Vivo en Campo + Proyección MVA (desde tabla pedidos_consolidados en SQLite).
    """
    from app.services.calibracion_service import cargar_parametros_calibrados
    from app.services.forecast_service import generar_forecast_13wk
    from app.services.mva_service import combinar_proyecciones_52_semanas, generar_plan_mva, proyectar_cosecha_desde_mva

    params_cal = cargar_parametros_calibrados()
    alpha_cal = params_cal.get("alpha", 1.0)
    ciclos_cal = params_cal.get("num_ciclos", 9)
    df_fc_vivo = generar_forecast_13wk(db, alpha=alpha_cal, num_ciclos=ciclos_cal)
    try:
        df_mrp = generar_plan_mva(db=db)
        if df_mrp is not None and not df_mrp.empty:
            df_proy_mva = proyectar_cosecha_desde_mva(df_mrp, db)
            return combinar_proyecciones_52_semanas(df_fc_vivo, df_proy_mva)
    except Exception:
        pass
    return df_fc_vivo
