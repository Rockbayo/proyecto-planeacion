"""Submódulo comparativo de Enraizamiento vs. liberación de camas y cosecha."""
from datetime import timedelta

import pandas as pd
from sqlalchemy.orm import Session, joinedload

from app.models.models import EstadoSiembra, Siembra
from app.services.forecast_service import isocalendar_to_string
from app.services.enraizamiento.helpers import (
    SEMANAS_ENRAIZAMIENTO,
    clasificar_temporada_semana,
    logger,
    restar_semanas_iso,
    sumar_semanas_iso,
)
from app.services.enraizamiento.sync_plan import (
    aplicar_corrimiento_fenologico_a_plan,
    asegurar_sincronizacion_pedido_y_plan_detallado,
)


def obtener_datos_comparativos_enraizamiento_y_camas(
    db: Session,
    modo_plan: str = "aprobado",
    factor_expansion: float = 1.0,
    correr_variedades: bool = True
) -> dict:
    """
    Calcula los datos para:
    1. Gráfico comparativo de la Proyección de Enraizamiento:
       - Proyección entregada por la plataforma base
       - Lógica de Proyección de Pedido Aprobado con o sin corrimiento fenológico dinámico
       - Objetivo de Tallos a Cosecha calculado con aprovechamientos biológicos reales de cada variedad
    2. Análisis de Liberación de Camas Vivas en Campo:
       - Rotación estándar con 7 días de descanso
       - Rotación acelerada con 3 días de descanso (ajuste de espacio requerido)
       - Demanda de camas de siembra de San Valentín
    """
    from app.services.enraizamiento.plano_service import obtener_semanas_enraizamiento_disponibles
    asegurar_sincronizacion_pedido_y_plan_detallado(db=db)

    # 1. Proyección de Enraizamiento Plataforma Base
    semanas_base = obtener_semanas_enraizamiento_disponibles(modo_plan="plataforma_base", db=db)
    dict_plat = {s['Semana_Enraizamiento']: s['Total_Esquejes'] for s in semanas_base}

    # Proyección Plan Aprobado / Dinámico
    dict_ana = {}
    dict_camas_siembra = {}
    dict_tallos_cosecha = {}

    df_det = pd.DataFrame()
    try:
        from app.services.database_sync_service import obtener_plan_aprobado_detallado_df
        df_det = obtener_plan_aprobado_detallado_df(db=db)
    except Exception as exc_comp_det:
        logger.warning(f"Error leyendo plan_aprobado_detallado en comparativos: {exc_comp_det}")
        df_det = pd.DataFrame()

    if not df_det.empty:
        try:
            if correr_variedades:
                df_det_calc = aplicar_corrimiento_fenologico_a_plan(df_det, db=db)
                grp_enr = df_det_calc.groupby('Semana_Enraizamiento').agg(
                    total_esq=('Esquejes', 'sum'),
                    total_tallos=('Tallos_Esperados', 'sum'),
                    total_camas=('Camas', 'sum')
                )
                for sem_k, r in grp_enr.iterrows():
                    dict_ana[str(sem_k)] = int(round(r['total_esq'] * factor_expansion))
                    dict_tallos_cosecha[str(sem_k)] = int(round(r['total_tallos'] * factor_expansion))
                    dict_camas_siembra[str(sem_k)] = round(r['total_camas'] * factor_expansion, 1)
            else:
                grp_siem = df_det.groupby('Semana_Siembra').agg(
                    total_esq=('Esquejes', 'sum'),
                    total_tallos=('Tallos_Esperados', 'sum') if 'Tallos_Esperados' in df_det.columns else ('Esquejes', 'sum'),
                    total_camas=('Camas', 'sum')
                )
                for sem_s_k, r in grp_siem.iterrows():
                    sem_e_k = restar_semanas_iso(str(int(float(sem_s_k))), SEMANAS_ENRAIZAMIENTO)
                    esq_k = int(round(r['total_esq'] * factor_expansion))
                    tall_k = int(round(r.get('total_tallos', esq_k * 0.835) * factor_expansion))
                    dict_ana[sem_e_k] = esq_k
                    dict_tallos_cosecha[sem_e_k] = tall_k
                    dict_camas_siembra[sem_e_k] = round(r['total_camas'] * factor_expansion, 1)
        except Exception as exc_comp_calc:
            logger.warning(f"Error calculando comparativo de enraizamiento: {exc_comp_calc}")

    # Ventana dinámica de todas las semanas presentes en el pedido
    semanas_all = sorted(list(set(list(dict_plat.keys()) + list(dict_ana.keys()))))
    semanas_foco = [s for s in semanas_all if str(s).isdigit() and len(str(s)) == 6]
    if not semanas_foco:
        semanas_foco = [f"2026{w:02d}" for w in range(35, 53)]

    rows_comp = []

    for sem_e in semanas_foco:
        sem_s = sumar_semanas_iso(sem_e, 3)
        sem_c = sumar_semanas_iso(sem_s, 11)
        val_plat = dict_plat.get(sem_e, 0)
        val_ana = dict_ana.get(sem_e, val_plat)
        tallos_cosecha = dict_tallos_cosecha.get(sem_e, int(round(val_ana * 0.835)))
        camas_siembra = dict_camas_siembra.get(sem_e, round(val_ana / 5200.0, 1))
        temp_foco = clasificar_temporada_semana(int(sem_c) if str(sem_c).isdigit() else 202704)

        rows_comp.append({
            "Semana_Enraizamiento": sem_e,
            "Semana_Enraizamiento_Label": f"S{sem_e[2:]}",
            "Semana_Siembra": sem_s,
            "Semana_Siembra_Label": f"S{sem_s[2:]}",
            "Semana_Cosecha": sem_c,
            "Semana_Cosecha_Label": f"S{sem_c[2:]}",
            "Enraizamiento_Plataforma": val_plat,
            "Enraizamiento_Analitica": val_ana,
            "Diferencia_Esquejes": val_ana - val_plat,
            "Camas_Siembra": camas_siembra,
            "Tallos_Esperados_Cosecha": tallos_cosecha,
            "Temporada": temp_foco
        })

    df_comp_enraizamiento = pd.DataFrame(rows_comp)

    # 2. Análisis de Liberación de Camas Vivas en Campo
    siembras = (
        db.query(Siembra)
        .options(joinedload(Siembra.variedad))
        .filter(Siembra.estado == EstadoSiembra.EN_PRODUCCION)
        .all()
        if db
        else []
    )
    records_7d = []
    records_3d = []

    for s in siembras:
        var = s.variedad
        dia_ini = var.dia_inicio if (var and var.dia_inicio and var.dia_inicio > 0) else 84
        
        # Fecha de liberación con 7 días de descanso
        f_lib_7d = s.fecha_siembra + timedelta(days=dia_ini + 14 + 7)
        sem_lib_7d = isocalendar_to_string(f_lib_7d)
        
        # Fecha de liberación con 3 días de descanso (ajuste de espacio)
        f_lib_3d = s.fecha_siembra + timedelta(days=dia_ini + 14 + 3)
        sem_lib_3d = isocalendar_to_string(f_lib_3d)
        
        records_7d.append(sem_lib_7d)
        records_3d.append(sem_lib_3d)

    # Evaluar la liberación semana a semana dinámicamente según lotes vivos en campo
    semanas_eval_cands = sorted(list(set(records_7d + records_3d)))
    semanas_eval = [s for s in semanas_eval_cands if str(s).isdigit() and len(str(s)) == 6]
    if not semanas_eval:
        semanas_eval = [f"2026{w:02d}" for w in range(40, 53)]
    rows_lib = []

    demanda_acum = 0.0

    for sem_s in semanas_eval:
        lib_7d = sum(1 for sem in records_7d if sem <= sem_s)
        lib_3d = sum(1 for sem in records_3d if sem <= sem_s)
        diff_ganancia = lib_3d - lib_7d
        
        # Encontrar demanda de camas correspondiente a esta semana de siembra
        sem_e_equiv = restar_semanas_iso(sem_s, 3)
        camas_req_sem = dict_camas_siembra.get(sem_e_equiv, round(dict_ana.get(sem_e_equiv, 0) / 5200.0, 1))
        demanda_acum += camas_req_sem

        rows_lib.append({
            "Semana_Siembra": sem_s,
            "Semana_Siembra_Label": f"S{sem_s[2:]}",
            "Camas_Liberadas_7d": lib_7d,
            "Camas_Liberadas_3d": lib_3d,
            "Ganancia_Camas_Anticipadas": diff_ganancia,
            "Camas_Requeridas_Semana": camas_req_sem,
            "Camas_Requeridas_Acumuladas": round(demanda_acum, 1),
            "Balance_Disponibilidad_3d": round(lib_3d - demanda_acum, 1)
        })

    df_liberacion_camas = pd.DataFrame(rows_lib)

    # 3. Proyección Biológica de Cosecha del Plan de Enraizamiento vs Plan de Producción (ForeCast)
    # Empalme Hibrido Continuo: Ejecutado Real (<= max_sem) + Plan Aprobado Futuro (> max_sem)
    df_cosecha_vs_plan = pd.DataFrame()
    if db is not None:
        try:
            from app.services.mva_service import proyectar_cosecha_desde_mva
            from app.services.database_sync_service import obtener_plan_aprobado_detallado_df, obtener_ejecucion_enraizamiento_df
            df_det_raw = obtener_plan_aprobado_detallado_df(db)
            df_enr_real = obtener_ejecucion_enraizamiento_df(db)
            df_enr_act = pd.DataFrame()
            max_sem_ej = 0
            if not df_enr_real.empty and 'Esquejes_Reales' in df_enr_real.columns:
                df_enr_real['Sem_Enr_Int'] = pd.to_numeric(df_enr_real['Semana_Enraizamiento'], errors='coerce').fillna(0).astype(int)
                sem_totals = df_enr_real.groupby('Sem_Enr_Int')['Esquejes_Reales'].sum()
                sems_consolidadas = sem_totals[sem_totals >= 100000].index.tolist()
                if sems_consolidadas:
                    max_sem_ej = max(sems_consolidadas)
                    df_enr_act = df_enr_real[df_enr_real['Sem_Enr_Int'].isin(sems_consolidadas) & (df_enr_real['Esquejes_Reales'] > 0)].copy()
                    df_enr_act['Esquejes_Para_Siembra (Final)'] = df_enr_act['Esquejes_Reales']
                    def _res_siem(r):
                        s_s = str(r.get('Semana_Siembra_Proyectada', '')).split('.')[0].strip()
                        if s_s and s_s != 'nan' and len(s_s) >= 6:
                            return s_s
                        s_e = str(r.get('Semana_Enraizamiento', '')).split('.')[0].strip()
                        if s_e and s_e != 'nan' and len(s_e) >= 6:
                            return sumar_semanas_iso(s_e, 3)
                        return ''
                    df_enr_act['Semana_Siembra'] = df_enr_act.apply(_res_siem, axis=1)
                    df_enr_act = df_enr_act[df_enr_act['Semana_Siembra'].str.len() >= 6]
            if not df_enr_act.empty and max_sem_ej > 0:
                df_det_raw['Sem_Enr_Int'] = pd.to_numeric(df_det_raw['Semana_Enraizamiento'], errors='coerce').fillna(0).astype(int)
                df_fut = df_det_raw[df_det_raw['Sem_Enr_Int'] > max_sem_ej].copy() if 'Semana_Enraizamiento' in df_det_raw.columns else df_det_raw.copy()
                df_fut['Esquejes_Para_Siembra (Final)'] = df_fut['Esquejes']
                cols_u = ['Flor', 'Color', 'Variedad', 'Semana_Siembra', 'Esquejes_Para_Siembra (Final)']
                b_proj = [df_enr_act[[c for c in cols_u if c in df_enr_act.columns]],
                          df_fut[[c for c in cols_u if c in df_fut.columns]]]
                df_det_all = pd.concat(b_proj, ignore_index=True)
            else:
                df_det_all = df_det_raw.copy()
                df_det_all['Esquejes_Para_Siembra (Final)'] = df_det_all['Esquejes']
            df_proj_all = proyectar_cosecha_desde_mva(df_det_all, db)
            cols_sem_c = sorted([c for c in df_proj_all.columns if str(c).startswith('202')])
            tot_cosecha_sem = df_proj_all[cols_sem_c].sum()

            plan_prod_dict = {}
            from app.services.database_sync_service import obtener_plan_aprobado_df
            df_pa = obtener_plan_aprobado_df(db=db)
            if not df_pa.empty:
                col_cap = 'Tallos a Producir (Capacidad)' if 'Tallos a Producir (Capacidad)' in df_pa.columns else 'Suma de Tallos'
                if 'Semana' in df_pa.columns:
                    for s_raw, val in df_pa.groupby('Semana')[col_cap].sum().items():
                        try:
                            s_clean = str(int(float(s_raw)))
                            plan_prod_dict[s_clean] = int(round(val))
                        except Exception as exc_s_raw:
                            logger.warning(f"Semana inválida '{s_raw}' en plan_prod_dict: {exc_s_raw}")

            rows_cvp = []
            for sc in cols_sem_c:
                tallos_enr = int(round(tot_cosecha_sem[sc]))
                tallos_plan = plan_prod_dict.get(sc, 0)
                diff = tallos_enr - tallos_plan
                cumpl = (tallos_enr / tallos_plan * 100.0) if tallos_plan > 0 else 0.0
                temp_c = clasificar_temporada_semana(int(sc) if sc.isdigit() else 202704)

                rows_cvp.append({
                    "Semana_Cosecha": sc,
                    "Semana_Cosecha_Label": f"S{sc[2:]}",
                    "Temporada": temp_c,
                    "Tallos_Enraizamiento": tallos_enr,
                    "Tallos_Plan_Produccion": tallos_plan,
                    "Diferencia": diff,
                    "Cumplimiento_%": round(cumpl, 1)
                })
            df_cosecha_vs_plan = pd.DataFrame(rows_cvp)
        except Exception as exc_cvp:
            logger.warning(f"Error calculando df_cosecha_vs_plan: {exc_cvp}")

    return {
        "df_comp_enraizamiento": df_comp_enraizamiento,
        "df_liberacion_camas": df_liberacion_camas,
        "df_cosecha_vs_plan": df_cosecha_vs_plan
    }
