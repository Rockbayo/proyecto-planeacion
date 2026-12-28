"""Servicio de Simulación What-If (clonación en memoria) y Auditoría PER 4 / PER 1 (Banda 95-110%)."""
from typing import Any, Optional

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.normalizers import clasificar_cobertura_ibcs_meta


def _clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, float(val)))


def _obtener_contexto_sede_whatif(db: Session) -> dict[str, Any]:
    """Obtiene tipo_cultivo, regla de 2 vs 3 tramos y especies activas reales de la sede."""
    from app.core.config_provider import get_config
    from app.core.database import get_active_sede_id
    from app.models.config_models import EspecieCultivoConfig, SedeConfig

    cfg = get_config(db)
    sede_act = get_active_sede_id()
    sede_obj = (
        (cfg.sedes.get(sede_act) if cfg.sedes else None)
        or db.query(SedeConfig).filter(SedeConfig.codigo == sede_act).first()
        or db.query(SedeConfig).first()
    )

    tipo_cultivo = str(getattr(sede_obj, "tipo_cultivo", "ciclo_corto") or "ciclo_corto").strip().lower()
    especies_rows = (
        db.query(EspecieCultivoConfig)
        .filter(EspecieCultivoConfig.activa == True)
        .order_by(EspecieCultivoConfig.id.asc())
        .all()
    )
    especies_activas = [
        {
            "nombre": str(e.nombre).strip(),
            "tipo_ciclo": str(getattr(e, "tipo_ciclo", tipo_cultivo) or tipo_cultivo).strip().lower(),
            "unidad_produccion": str(getattr(e, "unidad_produccion", "tallos") or "tallos"),
            "densidad_estandar": float(getattr(e, "densidad_estandar", 5200.0) or 5200.0),
            "densidad_ponderada_esquejes": float(getattr(e, "densidad_ponderada_esquejes", 4871.0) or 4871.0),
            "dias_ciclo": int(getattr(e, "dias_ciclo", 84) or 84),
        }
        for e in especies_rows
        if str(getattr(e, "nombre", "") or "").strip()
    ]
    es_perenne = (tipo_cultivo == "perenne") or (
        bool(especies_activas) and all(e["tipo_ciclo"] == "perenne" for e in especies_activas)
    )
    tramos_disp = (
        ["T1 Campo / Siembras", "T2 Pedidos / Plan"]
        if es_perenne
        else ["T1 Campo", "T2 Enraizamiento / Pedidos", "T3 Plan"]
    )
    return {
        "tipo_cultivo": tipo_cultivo,
        "es_perenne": es_perenne,
        "num_tramos": 2 if es_perenne else 3,
        "tramos_disponibles": tramos_disp,
        "especies_activas": especies_activas,
        "capacidad_instalada_camas": float(
            getattr(sede_obj, "camas_comerciales_reducida", None)
            or getattr(sede_obj, "camas_comerciales_actual", None)
            or 0.0
        ),
    }


def obtener_siembras_activas_whatif(
    db: Session,
    *,
    bloque: Optional[str] = None,
    semana_siembra: Optional[str] = None,
) -> list[dict[str, Any]]:
    """Lista camas reales con siembra activa en la sede actual para Arranque / Fito granular."""
    from app.models.models import EstadoSiembra, Siembra, Ubicacion, Variedad

    q = (
        db.query(Siembra, Ubicacion, Variedad)
        .join(Ubicacion, Siembra.ubicacion_id == Ubicacion.id)
        .join(Variedad, Siembra.variedad_id == Variedad.id)
        .filter(Siembra.estado == EstadoSiembra.EN_PRODUCCION)
    )
    if bloque:
        q = q.filter(Ubicacion.bloque == str(bloque).strip())
    rows = q.order_by(Ubicacion.bloque.asc(), Ubicacion.nave.asc(), Ubicacion.cama.asc()).all()
    sem_flt = str(semana_siembra or "").strip().upper().lstrip("S")
    out: list[dict[str, Any]] = []
    for s, u, v in rows:
        iso = s.fecha_siembra.isocalendar()
        sem_iso = f"{iso[0]}{iso[1]:02d}"
        if sem_flt and sem_iso != sem_flt:
            continue
        aprov = float(v.aprov_pp or 0.9)
        tallos_est = int(round(float(s.plantas_sembradas or 0) * aprov))
        nave_str = str(u.nave or "").strip().removesuffix(".0")
        lado_str = str(u.lado or "").strip()
        cama_raw = str(u.cama or "").strip()
        try:
            cama_num = int(float(cama_raw))
            cama_str = str(cama_num)
        except Exception:
            cama_num = 0
            cama_str = cama_raw.removesuffix(".0")
        cama_fisica = f"Cama {cama_str}" + (f" · Lado {lado_str}" if lado_str else "")
        out.append({
            "siembra_id": int(s.id),
            "bloque": str(u.bloque),
            "nave": nave_str,
            "lado": lado_str,
            "cama": cama_str,
            "cama_num": cama_num,
            "cama_label": cama_fisica,
            "variedad": str(v.nombre),
            "flor": str(v.flor or ""),
            "fecha_siembra": str(s.fecha_siembra),
            "semana_siembra": sem_iso,
            "plantas_sembradas": int(s.plantas_sembradas or 0),
            "tallos_estimados": tallos_est,
            "dias_ciclo": int(v.dias_ciclo or 84),
        })
    out.sort(key=lambda x: (str(x["bloque"]), str(x["lado"]), int(x.get("cama_num") or 0), str(x["cama"])))
    return out


def obtener_opciones_whatif(db: Session) -> dict[str, Any]:
    """Retorna opciones dinámicas de la sede activa para los 4 modos del Simulador What-If."""
    from app.models.models import CapacidadBloque, DistribucionMVA, VariedadINV
    from app.services.variedad_service import obtener_variedades_operativas_sede

    ctx = _obtener_contexto_sede_whatif(db)
    vars_rows = obtener_variedades_operativas_sede(db)
    inv_map = {
        str(v.variedad).strip().lower(): v
        for v in db.query(VariedadINV).all()
        if str(getattr(v, "variedad", "") or "").strip()
    }
    variedades = []
    grupos_set: set[str] = set()
    for v in vars_rows:
        fl = str(v.flor or "").strip()
        col = str(v.color or "").strip()
        if fl and col:
            grupos_set.add(f"{fl} · {col}")
        inv = inv_map.get(str(v.nombre or "").strip().lower())
        variedades.append({
            "nombre": str(v.nombre),
            "flor": fl,
            "color": col,
            "dias_ciclo": int(v.dias_ciclo or (inv.dias_ciclo if inv else 84) or 84),
            "corte_luz": int(v.corte_luz or (inv.corte_luz if inv else 16) or 16),
            "aprov_pct": round(float(v.aprov_pp or (inv.aprovechamiento if inv else 0.9) or 0.9) * 100.0, 1),
            "status": "Comercial" if bool(v.activo) else "BackUp",
        })

    mva_rows = db.query(
        DistribucionMVA.temporada,
        DistribucionMVA.flor,
        DistribucionMVA.color,
        DistribucionMVA.variedad_nombre,
        DistribucionMVA.porcentaje,
    ).all()
    temporadas = sorted({str(r[0]).strip() for r in mva_rows if r[0]}) or ["EVERYDAY"]
    mva_participaciones = []
    for t, fl, col, v_nom, pct in mva_rows:
        if fl and col:
            gc = f"{str(fl).strip()} · {str(col).strip()}"
            grupos_set.add(gc)
            val_pct = float(pct or 0.0)
            if v_nom and val_pct > 0:
                pct_norm = round(val_pct * 100.0 if val_pct <= 1.0 else val_pct, 1)
                mva_participaciones.append({
                    "temporada": str(t or "EVERYDAY").strip().upper(),
                    "grupo_color": gc,
                    "variedad": str(v_nom).strip(),
                    "participacion_pct": pct_norm,
                })

    bloques = [
        str(b.bloque).strip()
        for b in db.query(CapacidadBloque).filter(CapacidadBloque.es_comercial == True).order_by(CapacidadBloque.bloque.asc()).all()
        if str(b.bloque or "").strip()
    ]

    siembras_activas = []
    try:
        from app.models.models import Siembra, Ubicacion, EstadoSiembra
        s_rows = (
            db.query(Ubicacion.bloque, Variedad.nombre, Siembra.fecha_siembra, Siembra.ubicacion_id)
            .join(Ubicacion, Ubicacion.id == Siembra.ubicacion_id)
            .join(Variedad, Variedad.id == Siembra.variedad_id)
            .filter(Siembra.estado == EstadoSiembra.EN_PRODUCCION)
            .all()
        )
        s_acc: dict[tuple[str, str, str], set] = {}
        for blq, v_nom, f_siem, u_id in s_rows:
            if not f_siem:
                continue
            iso = f_siem.isocalendar()
            sem_s = f"{iso.year}{iso.week:02d}"
            key = (str(blq or "").strip(), str(v_nom or "").strip(), sem_s)
            s_acc.setdefault(key, set()).add(u_id)
        for (blq, v_nom, sem_s), u_set in sorted(s_acc.items(), key=lambda x: (x[0][2], x[0][0], x[0][1])):
            siembras_activas.append({
                "bloque": blq,
                "variedad": v_nom,
                "semana_siembra": sem_s,
                "camas": len(u_set),
            })
    except Exception:
        pass

    from datetime import date, timedelta
    hoy = date.today()
    sems_hz: list[str] = []
    for w in range(0, 26):
        iso_w = (hoy + timedelta(weeks=w)).isocalendar()
        s_w = f"{iso_w[0]}{iso_w[1]:02d}"
        if s_w not in sems_hz:
            sems_hz.append(s_w)

    # Variedades activas en Pedido / MVA / Producción (para No Siembra T2)
    ped_vars_set: set[str] = {
        str(mp["variedad"]).strip().lower()
        for mp in mva_participaciones
        if str(mp.get("variedad") or "").strip()
    }
    try:
        from app.models.models import EstadoSiembra, Siembra
        act_names = (
            db.query(Variedad.nombre)
            .join(Siembra, Siembra.variedad_id == Variedad.id)
            .filter(Siembra.estado == EstadoSiembra.EN_PRODUCCION)
            .distinct()
            .all()
        )
        for (vn,) in act_names:
            if vn and str(vn).strip():
                ped_vars_set.add(str(vn).strip().lower())
    except Exception:
        pass
    variedades_pedido = [v for v in variedades if str(v.get("nombre") or "").strip().lower() in ped_vars_set]

    return {
        "contexto_sede": {
            "tipo_cultivo": ctx["tipo_cultivo"],
            "es_perenne": ctx["es_perenne"],
            "num_tramos": ctx["num_tramos"],
            "tramos_disponibles": ctx["tramos_disponibles"],
            "especies_activas": [e["nombre"] for e in ctx["especies_activas"]],
            "capacidad_instalada_camas": ctx["capacidad_instalada_camas"],
        },
        "temporadas": temporadas,
        "grupos_color": sorted(grupos_set),
        "variedades": variedades,
        "variedades_pedido": variedades_pedido or variedades,
        "mva_participaciones": mva_participaciones,
        "bloques": bloques,
        "semanas_horizonte": sems_hz,
        "siembras_activas": obtener_siembras_activas_whatif(db),
    }


def _lookup_variedad_fenologia(db: Session, nombre: str, especies_activas: list[dict[str, Any]]) -> dict[str, Any]:
    """Obtiene parámetros fenológicos reales desde Variedad / VariedadINV / EspecieCultivoConfig."""
    from app.models.models import Variedad, VariedadINV

    nom_clean = str(nombre or "").strip()
    v = db.query(Variedad).filter(Variedad.nombre.ilike(nom_clean)).first() if nom_clean else None
    inv = db.query(VariedadINV).filter(VariedadINV.variedad.ilike(nom_clean)).first() if nom_clean else None
    esp_def = especies_activas[0] if especies_activas else {"densidad_estandar": 5200.0, "densidad_ponderada_esquejes": 4871.0, "dias_ciclo": 84}

    dias_ciclo = float(
        (v.dias_ciclo if v and v.dias_ciclo else None)
        or (inv.dias_ciclo if inv and inv.dias_ciclo else None)
        or esp_def.get("dias_ciclo", 84)
    )
    aprov_pp = float(
        (v.aprov_pp if v and v.aprov_pp else None)
        or (inv.aprovechamiento if inv and inv.aprovechamiento else None)
        or 0.90
    )
    if aprov_pp > 1.5:
        aprov_pp = aprov_pp / 100.0
    corte_luz = int(
        (v.corte_luz if v and v.corte_luz is not None else None)
        or (inv.corte_luz if inv and inv.corte_luz is not None else None)
        or 16
    )
    densidad = float(esp_def.get("densidad_estandar", 5200.0) or 5200.0)
    dens_esq = float(esp_def.get("densidad_ponderada_esquejes", 4871.0) or 4871.0)
    area_cama = 36.0
    prod_m2 = round((densidad * aprov_pp) / area_cama, 2)
    status = "Comercial" if (v and bool(v.activo)) else "BackUp"
    return {
        "nombre": v.nombre if v else (inv.variedad if inv else nom_clean),
        "flor": str((v.flor if v else (inv.flor if inv else "")) or ""),
        "color": str((v.color if v else (inv.color if inv else "")) or ""),
        "dias_ciclo": dias_ciclo,
        "aprov_pp": aprov_pp,
        "aprov_pct": round(aprov_pp * 100.0, 1),
        "corte_luz": corte_luz,
        "prod_m2": prod_m2,
        "tallos_cama": densidad * aprov_pp,
        "esquejes_cama": dens_esq,
        "status": status,
    }


def ejecutar_simulacion_whatif(
    db: Session,
    *,
    tipo_escenario: str = "clima_capacidad",
    horizonte: int = 24,
    delta_temp_c: float = 0.0,
    variacion_demanda_pct: float = 0.0,
    ajuste_camas_pct: float = 0.0,
    mix_flor_deltas: Optional[dict[str, float]] = None,
    # Modo 2: Contingencia de Variedad / MVA
    temporada: str = "EVERYDAY",
    grupo_color: str = "",
    variedad_saliente: str = "",
    variedad_entrante: str = "",
    pct_reemplazo: float = 100.0,
    # Modo 3: Arranque Anticipado / Fitosanitario (granular por camas reales)
    bloque: str = "",
    variedad: str = "",
    semana_siembra: str = "",
    camas_arranque: float = 0.0,
    semana_arranque: str = "",
    semana_resiembra: str = "",
    variedad_resiembra: str = "",
    siembra_ids: Optional[list[int]] = None,
    # Modo 4: No Siembra / Descarte de Material Pedido (Tramo 2)
    semana_pedido: str = "",
    semana_pedido_hasta: str = "",
    camas_descarte: float = 0.0,
    esquejes_descarte: int = 0,
) -> dict[str, Any]:
    """
    Clona en memoria la proyección vigente de Balance M03 y simula 4 tipos de escenario:
    1) clima_capacidad: Anomalía térmica (±°C), variación de demanda/meta (-30%..+50%) vs capacidad instalada y mezcla dinámica.
    2) contingencia_mva: Reemplazo de variedad saliente -> entrante con impacto fenológico y S&OP.
    3) arranque_fitosanitario: Arranque granular por bloque/camas específicas en T1 Campo y resiembra opcional.
    4) no_siembra_tramo2: Descarte de material pedido/en enraizamiento (Tramo 2) y camas liberadas.
    """
    from datetime import timedelta
    from api.routers.m01_m03_router import (
        _extraer_semanas_horizonte,
        _obtener_m03_base,
        obtener_serie_plan_maestro_52w,
    )

    modo = str(tipo_escenario or "clima_capacidad").strip().lower()
    h = int(_clamp(horizonte, 4, 52))
    d_temp = _clamp(delta_temp_c, -5.0, 5.0)
    var_dem_raw = variacion_demanda_pct if variacion_demanda_pct != 0.0 else ajuste_camas_pct
    d_demanda = _clamp(var_dem_raw, -30.0, 50.0)
    mix = {str(k).strip().lower(): _clamp(float(v or 0.0), -50.0, 50.0) for k, v in (mix_flor_deltas or {}).items()}

    ctx_sede = _obtener_contexto_sede_whatif(db)
    es_perenne = ctx_sede["es_perenne"]
    cap_camas_inst = float(ctx_sede.get("capacidad_instalada_camas") or 0.0)
    especies_activas = ctx_sede["especies_activas"]
    especies_nombres = [e["nombre"] for e in especies_activas]
    especies_lower = {e["nombre"].lower(): e["nombre"] for e in especies_activas}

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
        sems_t2 = set(cols_ok[10:14]) if not es_perenne else set()

    col_flor = next((c for c in ["Flor", "Tipo_Flor", "Tipo", "tipo_flor"] if c in df_fc.columns), None)
    by_flor_cols: dict[str, dict[str, float]] = {}
    if col_flor and cols_ok:
        df_tmp = df_fc[[col_flor] + cols_ok].copy()
        df_tmp["_flor_norm"] = df_tmp[col_flor].astype(str).str.strip().str.lower()
        by_flor_cols = df_tmp.groupby("_flor_norm")[cols_ok].sum().to_dict()

    # Inicializar acumuladores dinámicos según especies activas de la sede
    flor_keys_order = [e.lower() for e in especies_nombres]
    for fl_k in by_flor_cols.values():
        for k in fl_k:
            if k not in especies_lower and "otros" not in flor_keys_order:
                flor_keys_order.append("otros")
    if not flor_keys_order:
        flor_keys_order = ["otros"]
    flor_tot_base: dict[str, float] = {k: 0.0 for k in flor_keys_order}
    flor_tot_sim: dict[str, float] = {k: 0.0 for k in flor_keys_order}

    base_ofertas: list[float] = [float(df_fc[sem].sum()) if (not df_fc.empty and sem in df_fc.columns) else 0.0 for sem in cols_ok]
    n = len(cols_ok)
    sim_ofertas: list[float] = list(base_ofertas)
    shift_semanas = 0
    comparativo_tecnico: Optional[dict[str, Any]] = None
    impacto_sop: Optional[dict[str, Any]] = None
    mva_propuesta: Optional[dict[str, Any]] = None
    arranque_resumen: Optional[dict[str, Any]] = None
    no_siembra_resumen: Optional[dict[str, Any]] = None

    if modo == "contingencia_mva":
        pct_reemp = _clamp(pct_reemplazo, 0.0, 100.0) / 100.0
        f_out = _lookup_variedad_fenologia(db, variedad_saliente, especies_activas)
        f_in = _lookup_variedad_fenologia(db, variedad_entrante, especies_activas)
        delta_ciclo = round(f_in["dias_ciclo"] - f_out["dias_ciclo"], 1)
        shift_semanas = int(round(delta_ciclo / 7.0))
        ratio_aprov = (f_in["aprov_pp"] / f_out["aprov_pp"]) if f_out["aprov_pp"] > 0 else 1.0
        delta_prod = round(f_in["prod_m2"] - f_out["prod_m2"], 2)
        delta_aprov = round(f_in["aprov_pct"] - f_out["aprov_pct"], 1)
        delta_luces = int(f_in["corte_luz"] - f_out["corte_luz"])

        comparativo_tecnico = {
            "variedad_saliente": f_out["nombre"] or variedad_saliente,
            "variedad_entrante": f_in["nombre"] or variedad_entrante,
            "status_entrante": f_in["status"],
            "dias_ciclo_saliente": f_out["dias_ciclo"],
            "dias_ciclo_entrante": f_in["dias_ciclo"],
            "delta_dias_ciclo": delta_ciclo,
            "productividad_m2_saliente": f_out["prod_m2"],
            "productividad_m2_entrante": f_in["prod_m2"],
            "delta_productividad_m2": delta_prod,
            "aprovechamiento_saliente_pct": f_out["aprov_pct"],
            "aprovechamiento_entrante_pct": f_in["aprov_pct"],
            "delta_aprovechamiento_pct": delta_aprov,
            "dias_luces_saliente": f_out["corte_luz"],
            "dias_luces_entrante": f_in["corte_luz"],
            "delta_dias_luces": delta_luces,
            "distribucion_grados": {
                "Select_pct": round(_clamp(55.0 + delta_aprov * 0.6, 20.0, 85.0), 1),
                "Fancy_pct": round(_clamp(30.0 - delta_aprov * 0.2, 10.0, 60.0), 1),
                "Standard_pct": round(_clamp(15.0 - delta_aprov * 0.4, 5.0, 40.0), 1),
            },
        }

        # Serie específica de la variedad saliente (o fracción del grupo/flor)
        col_var = next((c for c in ["Variedad", "variedad"] if c in df_fc.columns), None)
        var_serie = [0.0] * n
        if col_var and variedad_saliente and not df_fc.empty:
            mask_v = df_fc[col_var].astype(str).str.strip().str.lower() == variedad_saliente.strip().lower()
            if mask_v.any():
                var_serie = [float(df_fc.loc[mask_v, sem].sum()) for sem in cols_ok]
        if sum(var_serie) == 0.0:
            # Si no viene desagregada por variedad en df_fc, usar peso MVA o 20% de la flor objetivo
            flor_obj = (grupo_color.split("·")[0].strip().lower() if "·" in grupo_color else f_out["flor"].lower())
            frac = 0.25
            for i, sem in enumerate(cols_ok):
                if col_flor and flor_obj and flor_obj in by_flor_cols.get(sem, {}):
                    var_serie[i] = float(by_flor_cols[sem][flor_obj]) * frac
                else:
                    var_serie[i] = base_ofertas[i] * frac

        sim_ofertas = [0.0] * n
        for i in range(n):
            v_reemp = var_serie[i] * pct_reemp
            keep = base_ofertas[i] - v_reemp
            sim_ofertas[i] += max(0.0, keep)
            dst_idx = i + shift_semanas
            if 0 <= dst_idx < n:
                sim_ofertas[dst_idx] += v_reemp * ratio_aprov

        tot_var_reemp = sum(var_serie) * pct_reemp
        delta_tallos_mva = round(sum(sim_ofertas) - sum(base_ofertas), 0)
        camas_base_reemp = (tot_var_reemp / f_out["tallos_cama"]) if f_out["tallos_cama"] > 0 else 0.0
        camas_req_in = (tot_var_reemp / f_in["tallos_cama"]) if f_in["tallos_cama"] > 0 else camas_base_reemp
        delta_camas_req = round(camas_req_in - camas_base_reemp, 1)
        delta_esquejes = 0 if es_perenne else int(round(delta_camas_req * f_in["esquejes_cama"]))
        impacto_sop = {
            "delta_tallos": delta_tallos_mva,
            "delta_camas_requeridas": delta_camas_req,
            "delta_esquejes_propagacion": delta_esquejes,
            "pct_reemplazo": round(pct_reemp * 100.0, 1),
        }
        mva_propuesta = {
            "temporada": temporada or "EVERYDAY",
            "grupo_color": grupo_color or f"{f_out['flor']} · {f_out['color']}".strip(" ·"),
            "variedad_saliente": comparativo_tecnico["variedad_saliente"],
            "variedad_entrante": comparativo_tecnico["variedad_entrante"],
            "pct_reemplazo": round(pct_reemp * 100.0, 1),
        }

    elif modo == "arranque_fitosanitario":
        from app.models.models import EstadoSiembra, Siembra, Ubicacion, Variedad

        c_arr = max(0.0, float(camas_arranque or 0.0))
        sem_arr_norm = str(semana_arranque or "").strip().upper().lstrip("S")
        sem_siem_norm = str(semana_siembra or "").strip().upper().lstrip("S")
        sem_res_norm = str(semana_resiembra or "").strip().upper().lstrip("S")
        f_orig = _lookup_variedad_fenologia(db, variedad, especies_activas)
        f_res = _lookup_variedad_fenologia(db, variedad_resiembra or variedad, especies_activas)
        tallos_cama_orig = f_orig["tallos_cama"]
        tallos_cama = f_res["tallos_cama"]
        sel_ids = [int(x) for x in (siembra_ids or []) if x is not None]
        recorte_t1_tot = 0.0
        camas_detalle: list[str] = []
        arr_idx = next((i for i, s in enumerate(cols_ok) if str(s) >= sem_arr_norm), 0) if sem_arr_norm else 0

        sem_cosecha_afectada = ""
        if sem_siem_norm and len(sem_siem_norm) == 6 and sem_siem_norm.isdigit():
            try:
                from app.services.enraizamiento.helpers import sumar_semanas_iso as _sum_sem_w
                ciclo_orig_sem = max(4, int(round(f_orig["dias_ciclo"] / 7.0)))
                sem_cosecha_afectada = _sum_sem_w(sem_siem_norm, ciclo_orig_sem)
            except Exception:
                sem_cosecha_afectada = ""

        cos_idx_siem = next((i for i, s in enumerate(cols_ok) if str(s) >= sem_cosecha_afectada), None) if sem_cosecha_afectada else None

        if sel_ids:
            q_sel = (
                db.query(Siembra, Ubicacion, Variedad)
                .join(Ubicacion, Siembra.ubicacion_id == Ubicacion.id)
                .join(Variedad, Siembra.variedad_id == Variedad.id)
                .filter(Siembra.id.in_(sel_ids), Siembra.estado == EstadoSiembra.EN_PRODUCCION)
                .all()
            )
            c_arr = float(len(q_sel))
            for s, u, v in q_sel:
                camas_detalle.append(f"B{u.bloque}-N{u.nave}{u.lado}-C{u.cama}")
                d_ciclo = int(v.dias_ciclo or 84)
                fecha_cos = s.fecha_siembra + timedelta(days=d_ciclo)
                iso_c = fecha_cos.isocalendar()
                sem_cos = f"{iso_c[0]}{iso_c[1]:02d}"
                cos_idx = next((i for i, sc in enumerate(cols_ok) if str(sc) >= sem_cos), arr_idx)
                t_bed = float(s.plantas_sembradas or 0) * float(v.aprov_pp or 0.9)
                for offset, w in ((-1, 0.25), (0, 0.50), (1, 0.25)):
                    j = cos_idx + offset
                    if 0 <= j < n:
                        cut = min(sim_ofertas[j], t_bed * w)
                        sim_ofertas[j] = max(0.0, sim_ofertas[j] - cut)
                        recorte_t1_tot += cut
        elif cos_idx_siem is not None and c_arr > 0:
            tot_cut = c_arr * tallos_cama_orig
            for offset, w in ((-1, 0.25), (0, 0.50), (1, 0.25)):
                j = cos_idx_siem + offset
                if 0 <= j < n and (not sem_arr_norm or j >= arr_idx):
                    cut = min(sim_ofertas[j], tot_cut * w)
                    sim_ofertas[j] = max(0.0, sim_ofertas[j] - cut)
                    recorte_t1_tot += cut
        else:
            recorte_semanal = c_arr * (tallos_cama / 3.0) if c_arr > 0 else 0.0
            for i in range(arr_idx, min(n, arr_idx + 3)):
                if cols_ok[i] in sems_t1 or arr_idx == i:
                    cut = min(sim_ofertas[i], recorte_semanal)
                    sim_ofertas[i] = max(0.0, sim_ofertas[i] - cut)
                    recorte_t1_tot += cut

        recup_tot = 0.0
        sem_pico_recup = None
        if sem_res_norm and c_arr > 0:
            res_idx = next((i for i, s in enumerate(cols_ok) if str(s) >= sem_res_norm), None)
            if res_idx is not None:
                ciclo_sem = max(4, int(round(f_res["dias_ciclo"] / 7.0)))
                pico_idx = res_idx + ciclo_sem
                if 0 <= pico_idx < n:
                    sem_pico_recup = f"S{cols_ok[pico_idx]}"
                tot_res_tallos = c_arr * tallos_cama
                for offset, w in ((-1, 0.25), (0, 0.50), (1, 0.25)):
                    j = pico_idx + offset
                    if 0 <= j < n:
                        add_v = tot_res_tallos * w
                        sim_ofertas[j] += add_v
                        recup_tot += add_v

        arranque_resumen = {
            "bloque": bloque or "TODOS",
            "variedad": variedad or "TODAS",
            "semana_siembra": f"S{sem_siem_norm}" if sem_siem_norm else None,
            "semana_cosecha_afectada": f"S{sem_cosecha_afectada}" if sem_cosecha_afectada else None,
            "camas_arranque": round(c_arr, 1),
            "camas_liberadas": round(c_arr, 1),
            "camas_detalle": camas_detalle,
            "semana_arranque": f"S{cols_ok[arr_idx]}" if cols_ok else "",
            "recorte_t1_tallos": round(recorte_t1_tot, 0),
            "semana_resiembra": f"S{sem_res_norm}" if sem_res_norm else None,
            "variedad_resiembra": f_res["nombre"] or variedad_resiembra or None,
            "semana_pico_recuperacion": sem_pico_recup,
            "recuperacion_tallos": round(recup_tot, 0),
        }

    elif modo == "no_siembra_tramo2":
        if es_perenne:
            raise ValueError("El escenario No Siembra / Descarte de Material Pedido aplica únicamente a sedes con Tramo 2.")
        f_ns = _lookup_variedad_fenologia(db, variedad, especies_activas)
        c_desc = max(0.0, float(camas_descarte or 0.0))
        esq_desc = int(esquejes_descarte or 0)
        if c_desc <= 0.0 and esq_desc > 0 and f_ns["esquejes_cama"] > 0:
            c_desc = esq_desc / f_ns["esquejes_cama"]
        elif esq_desc <= 0 and c_desc > 0:
            esq_desc = int(round(c_desc * f_ns["esquejes_cama"]))

        auto_var = False
        if c_desc <= 0.0 and esq_desc <= 0 and str(variedad or "").strip():
            auto_var = True
            from app.models.models import EstadoSiembra, Siembra, Variedad
            tot_act = db.query(Siembra).filter(Siembra.estado == EstadoSiembra.EN_PRODUCCION).count()
            var_act = (
                db.query(Siembra)
                .join(Variedad, Siembra.variedad_id == Variedad.id)
                .filter(Siembra.estado == EstadoSiembra.EN_PRODUCCION, Variedad.nombre.ilike(f"%{str(variedad).strip()}%"))
                .count()
            )
            share = (var_act / tot_act) if tot_act > 0 and var_act > 0 else 0.05
            ciclo_sem_est = max(4, int(round(f_ns["dias_ciclo"] / 7.0)))
            camas_finca = sum(1 for _ in db.query(Siembra.id).filter(Siembra.estado == EstadoSiembra.EN_PRODUCCION).all()) or 200
            c_desc = max(1.0, round((camas_finca * share) / ciclo_sem_est, 1))
            esq_desc = int(round(c_desc * f_ns["esquejes_cama"]))

        sem_ped_norm = str(semana_pedido or "").strip().upper().lstrip("S")
        sem_hasta_norm = str(semana_pedido_hasta or "").strip().upper().lstrip("S")
        if sem_ped_norm and sem_hasta_norm and sem_hasta_norm >= sem_ped_norm:
            ped_indices = [i for i, s in enumerate(cols_ok) if sem_ped_norm <= str(s) <= sem_hasta_norm]
            if not ped_indices:
                ped_indices = [next((i for i, s in enumerate(cols_ok) if str(s) >= sem_ped_norm), 0)]
        else:
            ped_indices = [next((i for i, s in enumerate(cols_ok) if str(s) >= sem_ped_norm), 0) if sem_ped_norm else 0]

        ciclo_sem = max(4, int(round(f_ns["dias_ciclo"] / 7.0)))
        tot_desc_tallos_sem = c_desc * f_ns["tallos_cama"]
        recorte_ns = 0.0
        cos_indices: list[int] = []
        for p_idx in ped_indices:
            c_idx = p_idx + ciclo_sem
            cos_indices.append(c_idx)
            for offset, w in ((-1, 0.25), (0, 0.50), (1, 0.25)):
                j = c_idx + offset
                if 0 <= j < n:
                    cut = min(sim_ofertas[j], tot_desc_tallos_sem * w)
                    sim_ofertas[j] = max(0.0, sim_ofertas[j] - cut)
                    recorte_ns += cut

        num_sems_ns = max(1, len(ped_indices))
        first_cos = min(cos_indices) if cos_indices else None
        last_cos = max(cos_indices) if cos_indices else None
        if first_cos is not None and 0 <= first_cos < n:
            if last_cos is not None and last_cos != first_cos and 0 <= last_cos < n:
                sem_cos_lbl = f"S{cols_ok[first_cos]}–S{cols_ok[last_cos]}"
            else:
                sem_cos_lbl = f"S{cols_ok[first_cos]}"
        else:
            sem_cos_lbl = None

        sem_ped_lbl = f"S{cols_ok[ped_indices[0]]}" if cols_ok else (f"S{sem_ped_norm}" if sem_ped_norm else "")
        if len(ped_indices) > 1 and cols_ok:
            sem_ped_lbl = f"S{cols_ok[ped_indices[0]]}–S{cols_ok[ped_indices[-1]]}"

        no_siembra_resumen = {
            "semana_pedido": sem_ped_lbl,
            "variedad": f_ns["nombre"] or variedad or "TODAS",
            "camas_liberadas": round(c_desc * num_sems_ns, 1),
            "esquejes_descartados": esq_desc * num_sems_ns,
            "auto_estimado_variedad": auto_var,
            "semanas_afectadas": num_sems_ns,
            "semana_cosecha_impactada": sem_cos_lbl,
            "impacto_tallos": round(recorte_ns, 0),
        }

    else:
        # Modo 1: Clima & Capacidad con Variación Demanda / Meta (-30%..+50%) y mezcla dinámica
        shift_semanas = int(round(-d_temp * 0.4))
        factor_termico = 1.0 + (d_temp * 0.012)
        raw_sim_ofertas: list[float] = []

        for idx_s, sem in enumerate(cols_ok):
            of_base = base_ofertas[idx_s]
            if col_flor:
                by_f = by_flor_cols.get(sem, {})
                of_sim_sem = 0.0
                for fl_key, fl_val in by_f.items():
                    v = float(fl_val or 0.0)
                    bucket = fl_key if fl_key in especies_lower else "otros"
                    if bucket not in flor_tot_base:
                        flor_tot_base[bucket] = 0.0
                        flor_tot_sim[bucket] = 0.0
                    flor_tot_base[bucket] += v
                    fl_mult = 1.0 + (mix.get(fl_key, mix.get(bucket, 0.0)) / 100.0)
                    v_sim = v * factor_termico * fl_mult
                    flor_tot_sim[bucket] += v_sim
                    of_sim_sem += v_sim
            else:
                flor_tot_base[flor_keys_order[0]] += of_base
                of_sim_sem = of_base * factor_termico
                flor_tot_sim[flor_keys_order[0]] += of_sim_sem
            raw_sim_ofertas.append(max(0.0, of_sim_sem))

        sim_ofertas = [0.0] * n
        for i in range(n):
            src_idx = i - shift_semanas
            if 0 <= src_idx < n:
                sim_ofertas[i] = raw_sim_ofertas[src_idx]

    # Ocupación real semanal desde motor de ocupación (52w) + fallback a camas activas
    occ_semanal_map: dict[str, float] = {}
    try:
        from app.services.ocupacion_service import calcular_ocupacion_semanal_52w
        res_occ = calcular_ocupacion_semanal_52w(db)
        if res_occ and hasattr(res_occ[0], "iterrows"):
            df_occ = res_occ[0]
            for _, row_o in df_occ.iterrows():
                s_o = str(row_o.get("Semana") or "").strip().lstrip("S")
                if s_o:
                    occ_semanal_map[s_o] = float(row_o.get("Camas_Ocupadas") or 0.0)
    except Exception:
        occ_semanal_map = {}

    camas_ocupadas_base = 0.0
    try:
        from app.models.models import EstadoSiembra, Siembra, Ubicacion
        camas_ocupadas_base = float(
            db.query(Siembra.ubicacion_id)
            .join(Ubicacion, Siembra.ubicacion_id == Ubicacion.id)
            .filter(Siembra.estado == EstadoSiembra.EN_PRODUCCION, Ubicacion.bloque != "INV")
            .distinct()
            .count()
        )
    except Exception:
        camas_ocupadas_base = 0.0
    if camas_ocupadas_base <= 0.0:
        camas_ocupadas_base = cap_camas_inst * 0.78 if cap_camas_inst > 0 else 0.0

    serie = []
    tot_base = 0.0
    tot_sim = 0.0
    tot_plan = 0.0
    en_banda_base = 0
    en_banda_sim = 0
    camas_req_pico = 0.0
    occ_req_pico_pct = 0.0
    sems_sobrecap = 0

    for idx, sem in enumerate(cols_ok):
        of_b = round(base_ofertas[idx], 0)
        of_s = round(sim_ofertas[idx], 0)
        pl_base = float(plan_map.get(sem, 0.0))
        pl_v = round(pl_base * (1.0 + (d_demanda / 100.0)) if modo == "clima_capacidad" else pl_base, 0)
        factor_dem = (pl_v / pl_base) if pl_base > 0 else (1.0 + (d_demanda / 100.0))
        camas_base_sem = occ_semanal_map.get(str(sem).lstrip("S"), camas_ocupadas_base)
        if camas_base_sem <= 0.0:
            camas_base_sem = camas_ocupadas_base
        camas_req = round(camas_base_sem * factor_dem, 1) if (camas_base_sem > 0 and pl_v > 0) else 0.0
        occ_req = round((camas_req * 100.0 / cap_camas_inst), 1) if (cap_camas_inst > 0 and camas_req > 0) else None
        sobrecap = bool(occ_req is not None and occ_req > 100.0)
        if camas_req > camas_req_pico:
            camas_req_pico = camas_req
        if occ_req is not None and occ_req > occ_req_pico_pct:
            occ_req_pico_pct = occ_req
        if sobrecap:
            sems_sobrecap += 1

        br_b = round(of_b - pl_base, 0)
        br_s = round(of_s - pl_v, 0)
        cob_b = round((of_b * 100.0 / pl_base) if pl_base > 0 else 100.0, 1)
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

        if es_perenne:
            tramo_lbl = "T1 Campo / Siembras" if sem in sems_t1 else "T2 Pedidos / Plan"
        else:
            tramo_lbl = "T1 Campo" if sem in sems_t1 else ("T2 Enraizamiento / Pedidos" if sem in sems_t2 else "T3 Plan")

        meta_sim = clasificar_cobertura_ibcs_meta(cob_s)
        serie.append({
            "semana": f"S{sem}",
            "semana_num": sem,
            "tramo": tramo_lbl,
            "oferta_base": of_b,
            "oferta_simulada": of_s,
            "plan_maestro": pl_v,
            "camas_requeridas": camas_req,
            "ocupacion_requerida_pct": occ_req,
            "sobrecapacidad": sobrecap,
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
        "tipo_escenario": modo,
        "contexto_sede": {
            "tipo_cultivo": ctx_sede["tipo_cultivo"],
            "es_perenne": es_perenne,
            "num_tramos": ctx_sede["num_tramos"],
            "tramos_disponibles": ctx_sede["tramos_disponibles"],
            "especies_activas": especies_nombres,
            "capacidad_instalada_camas": round(cap_camas_inst, 1),
        },
        "parametros": {
            "horizonte": h,
            "delta_temp_c": round(d_temp, 1),
            "variacion_demanda_pct": round(d_demanda, 1),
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
            "capacidad_instalada_camas": round(cap_camas_inst, 1),
            "camas_requeridas_pico": round(camas_req_pico, 1),
            "ocupacion_requerida_pico_pct": round(occ_req_pico_pct, 1),
            "semanas_sobrecapacidad": sems_sobrecap,
            "alerta_sobrecapacidad": bool(sems_sobrecap > 0),
        },
        "por_flor": [
            {
                "flor": especies_lower.get(k, k.capitalize()),
                "base": round(flor_tot_base[k], 0),
                "simulada": round(flor_tot_sim[k], 0),
                "delta": round(flor_tot_sim[k] - flor_tot_base[k], 0),
            }
            for k in flor_keys_order
            if flor_tot_base.get(k, 0.0) > 0 or flor_tot_sim.get(k, 0.0) > 0
        ],
        "comparativo_tecnico": comparativo_tecnico,
        "impacto_sop": impacto_sop,
        "mva_propuesta": mva_propuesta,
        "arranque_resumen": arranque_resumen,
        "no_siembra_resumen": no_siembra_resumen,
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
        ratio_per1 = round((real_v * 100.0 / p1), 1) if (p1 > 0 and real_v > 0) else None
        var_per_pp = round(ratio_per1 - ratio_per4, 1) if (ratio_per1 is not None and ratio_per4 is not None) else None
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
            "cumplimiento_per1_pct": ratio_per1,
            "variacion_per_pp": var_per_pp,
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
        "tallos_reales", "cumplimiento_per4_pct", "cumplimiento_per1_pct", "variacion_per_pp",
        "en_banda_95_110", "diagnostico", "estado_cierre",
    ])
    df_kpi = pd.DataFrame([data.get("kpis") or {}])
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df_reg.to_excel(writer, index=False, sheet_name="Auditoria_PER4_PER1")
        df_kpi.to_excel(writer, index=False, sheet_name="Resumen_KPIs")
    return buf.getvalue()
