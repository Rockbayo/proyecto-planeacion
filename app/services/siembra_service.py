# -*- coding: utf-8 -*-
"""
Servicio del Plano Operativo de Trasplante y Siembra a Campo (W+3).
Calcula la programación de siembra y mano de obra a partir de las bandejas
efectivamente enraizadas (ejecución real en propagación) y emite el plano oficial en PDF de 1 página.
"""

import os
import io
import logging
import pandas as pd
from datetime import date, timedelta
from sqlalchemy.orm import Session
from app.models.models import Variedad, EjecucionEnraizamiento
from app.services.enraizamiento_service import (
    SEMANAS_ENRAIZAMIENTO,
    CAVIDADES_POR_BANDEJA,
    HORAS_JORNADA,
    TOTAL_HORAS_SEMANA_ESTANDAR,
    _safe_int,
    normalizar_codigo_semana,
    sumar_semanas_iso,
    restar_semanas_iso,
    clasificar_temporada_semana,
    obtener_dimensiones_camas_bloques,
)

logger = logging.getLogger(__name__)
RENDIMIENTO_SIEMBRA_ESTANDAR = 1700


def calcular_mano_obra_siembra(
    plantas_por_dia: dict,
    rendimiento_hora: float = RENDIMIENTO_SIEMBRA_ESTANDAR,
    total_operarios_fijos: int = 6
) -> dict:
    """
    Calcula las horas-hombre y operarios requeridos por día y por semana para la siembra en campo.
    - Rendimiento estándar parametrizable (por defecto 1,700 esquejes/plantas por hora).
    - Jornada legal diaria: Lunes a Viernes 7.5h, Sábado 4.5h (42h semana).
    """
    rend = float(rendimiento_hora) if rendimiento_hora and rendimiento_hora > 0 else 1700.0
    n_ops = int(total_operarios_fijos) if total_operarios_fijos is not None and total_operarios_fijos >= 0 else 6

    dias = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado"]
    horas_req_dia = {}
    ops_req_dia = {}
    balance_ops_dia = {}
    estados_dia = {}

    tot_plantas = sum(plantas_por_dia.values()) if plantas_por_dia else 0
    tot_horas_req = 0.0

    for d in dias:
        p_d = plantas_por_dia.get(d, 0)
        h_jornada = HORAS_JORNADA.get(d, 7.5)

        h_req = round(p_d / rend, 1)
        tot_horas_req += h_req
        horas_req_dia[d] = h_req

        # Operarios necesarios para cubrir la labor en la jornada
        op_req = round(h_req / h_jornada, 1) if h_jornada > 0 else 0.0
        ops_req_dia[d] = op_req

        # Balance vs cuadrilla fija
        bal = round(n_ops - op_req, 1)
        balance_ops_dia[d] = bal

        if p_d == 0:
            estados_dia[d] = "⚪ SIN SIEMBRA"
        elif bal >= 0:
            estados_dia[d] = "🟢 CAPACIDAD CUBIERTA"
        elif bal >= -2.0:
            estados_dia[d] = "🟡 DÉFICIT MODERADO"
        else:
            estados_dia[d] = "🔴 DÉFICIT CRÍTICO"

    tot_horas_disp_sem = round(n_ops * TOTAL_HORAS_SEMANA_ESTANDAR, 1)
    tot_horas_req = round(tot_horas_req, 1)
    balance_horas_sem = round(tot_horas_disp_sem - tot_horas_req, 1)

    return {
        "rendimiento_hora": rend,
        "total_operarios_fijos": n_ops,
        "total_plantas": tot_plantas,
        "total_horas_requeridas": tot_horas_req,
        "total_horas_disponibles": tot_horas_disp_sem,
        "balance_horas_semanal": balance_horas_sem,
        "horas_requeridas_por_dia": horas_req_dia,
        "operarios_requeridos_por_dia": ops_req_dia,
        "balance_operarios_por_dia": balance_ops_dia,
        "estados_por_dia": estados_dia
    }


def generar_plano_siembra_semanal(
    db: Session,
    semana_siembra: str,
    base_capacidad: str = "bloque",
    rendimiento_hora: float = RENDIMIENTO_SIEMBRA_ESTANDAR,
    num_operarios: int = 6
) -> dict:
    """
    Genera el Plano Operativo de Siembra Semanal EXCLUSIVAMENTE a partir de los
    lotes que cuentan con EJECUCIÓN REAL de clavado en propagación (3 semanas antes).
    Prioriza la consulta relacional en SQLite (ejecucion_enraizamiento) con fallback a CSV.
    """
    sem_siembra = str(semana_siembra).strip()
    sem_enraizamiento = restar_semanas_iso(sem_siembra, SEMANAS_ENRAIZAMIENTO)

    # 1. Consultar registros de Ejecución Real (priorizando SQLite)
    df_ejec_all = pd.DataFrame()
    if db is not None:
        try:
            query = db.query(EjecucionEnraizamiento).all()
            if query:
                data = [{
                    'Semana_Enraizamiento': str(e.semana_enraizamiento),
                    'Dia_Clavado': e.dia_clavado,
                    'Fecha_Clavado': str(e.fecha_clavado) if e.fecha_clavado else None,
                    'Flor': e.flor,
                    'Color': e.color,
                    'Variedad': e.variedad,
                    'Bloque_Destino': e.bloque_destino,
                    'Bandejas_Programadas': e.bandejas_programadas,
                    'Esquejes_Programados': e.esquejes_programados,
                    'Bandejas_Reales': e.bandejas_reales,
                    'Esquejes_Reales': e.esquejes_reales,
                    'Camas_Reales': e.camas_reales,
                    'Cumplimiento_Pct': e.cumplimiento_pct,
                    'Semana_Siembra_Proyectada': str(e.semana_siembra_proyectada) if e.semana_siembra_proyectada else None,
                    'Estado': e.estado,
                    'Observaciones': e.observaciones
                } for e in query]
                df_ejec_all = pd.DataFrame(data)
        except Exception as exc_ej:
            logger.warning(f"Error consultando EjecucionEnraizamiento en generar_plano_siembra_semanal: {exc_ej}")
            df_ejec_all = pd.DataFrame()

    if df_ejec_all.empty or 'Semana_Enraizamiento' not in df_ejec_all.columns:
        return {
            "error": "sin_ejecucion_real",
            "mensaje": (
                f"⛔ La semana de siembra {sem_siembra} no puede cargarse porque no existen registros de ejecución real de propagación."
            ),
            "semana_siembra": sem_siembra,
            "semana_enraizamiento": sem_enraizamiento
        }

    df_ejec_all['Semana_Enraizamiento'] = df_ejec_all['Semana_Enraizamiento'].astype(str).apply(normalizar_codigo_semana)
    sem_enr_norm = normalizar_codigo_semana(sem_enraizamiento)
    # Regla agronómica estricta: 3 semanas exactas de enraizamiento (sem_enraizamiento = sem_siembra - 3)
    df_sem_ejec = df_ejec_all[df_ejec_all['Semana_Enraizamiento'] == sem_enr_norm].copy()

    if df_sem_ejec.empty:
        return {
            "error": "sin_ejecucion_real",
            "mensaje": (
                f"⛔ **Semana {sem_siembra} sin Ejecución Real:**\n\n"
                f"La semana de enraizamiento origen (**S{sem_enraizamiento[2:]}**) aún no tiene registrada la Ejecución Real de clavado en propagación.\n\n"
                "El sistema **no simula cumplimiento teórico al 100%** para evitar programar en campo plántulas no producidas. "
                f"Por favor ingrese y guarde la ejecución real en **Plan de Enraizamiento (Pestaña 3: Ejecución Real)** para habilitar esta siembra."
            ),
            "semana_siembra": sem_siembra,
            "semana_enraizamiento": sem_enraizamiento
        }

    if 'Bandejas_Reales' in df_sem_ejec.columns:
        df_sem_ejec['Bandejas_Reales'] = pd.to_numeric(df_sem_ejec['Bandejas_Reales'], errors='coerce').fillna(0).astype(int)
    else:
        df_sem_ejec['Bandejas_Reales'] = 0
    tot_band_ejec = int(df_sem_ejec['Bandejas_Reales'].sum())

    if tot_band_ejec <= 0:
        return {
            "error": "sin_ejecucion_real",
            "mensaje": (
                f"⛔ **Semana {sem_siembra} sin Clavado Real:**\n\n"
                f"La planilla de la semana de enraizamiento **S{sem_enraizamiento[2:]}** figura con **0 bandejas reales clavadas** (estado Pendiente).\n\n"
                "Para emitir el Plano Operativo de Siembra en campo, el líder de propagación debe ingresar las bandejas efectivamente clavadas en **Plan de Enraizamiento (Pestaña 3)**."
            ),
            "semana_siembra": sem_siembra,
            "semana_enraizamiento": sem_enraizamiento
        }

    # 2. Catálogo maestro de BD para enriquecer fenología
    try:
        variedades_db = {v.nombre.strip().lower(): v for v in db.query(Variedad).all()}
    except Exception as exc_var:
        logger.warning(f"Error consultando catálogo Variedad en generar_plano_siembra_semanal: {exc_var}")
        variedades_db = {}

    # 3. Construir lotes de siembra EXCLUSIVAMENTE a partir de los registros ejecutados reales (> 0)
    # Sin consolidar variedades: si existen lotes pendientes/rezagados o de otra semana de enraizamiento,
    # se conservan con su día y cantidad y se etiquetan claramente en Observaciones.
    lotes_raw = []
    df_ejec_positivas = df_sem_ejec[df_sem_ejec['Bandejas_Reales'] > 0].copy()

    for _, r in df_ejec_positivas.iterrows():
        v_nom = str(r['Variedad']).strip()
        v_low = v_nom.lower()
        v_obj = variedades_db.get(v_low)

        flor = str(r.get('Flor') or (v_obj.flor if v_obj else 'Estándar'))
        color = str(r.get('Color') or (v_obj.color if v_obj else 'Mix'))

        ban_real = _safe_int(r.get('Bandejas_Reales', 0))
        esq_real = _safe_int(r.get('Esquejes_Reales', 0))
        if esq_real <= 0:
            esq_real = ban_real * CAVIDADES_POR_BANDEJA

        camas_real = round(esq_real / 5200.0, 1)

        dp = int(v_obj.dia_pico if (v_obj and v_obj.dia_pico) else 77)
        di = int(v_obj.dia_inicio if (v_obj and v_obj.dia_inicio) else 70)
        aprov = float(v_obj.aprov_pp if (v_obj and v_obj.aprov_pp) else 0.806)

        # Bloque de campo destino (fallback inicial)
        bloque_dest_orig = str(r.get('Bloque_Destino', '')).strip()
        if not bloque_dest_orig or bloque_dest_orig.lower() in ['nan', 'none', '']:
            bloque_dest_orig = "Bloque 01"

        # Día de la semana asignado
        dia_clav = str(r.get('Dia_Clavado', 'Lunes')).strip()
        if dia_clav not in ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado"]:
            dia_clav = "Lunes"

        sem_c_var = sumar_semanas_iso(sem_siembra, int(round(dp / 7.0)))
        temp_var = clasificar_temporada_semana(int(sem_c_var) if sem_c_var.isdigit() else 202704)

        sem_enr_lote = str(r.get('Semana_Enraizamiento', sem_enraizamiento)).strip()
        obs_notas = []
        if sem_enr_lote and sem_enr_lote != sem_enraizamiento:
            sem_siem_ant = restar_semanas_iso(sem_siembra, 1)
            sem_siem_ant_lbl = f"S{sem_siem_ant[2:]}" if len(sem_siem_ant) >= 6 else sem_siem_ant
            obs_notas.append(f"Pendiente siembra {sem_siem_ant_lbl}")
        es_extemp = bool(str(r.get('Observaciones', '')).lower().find('extemp') >= 0)
        if es_extemp:
            obs_notas.append("Extemporáneo")

        lotes_raw.append({
            "Flor": flor,
            "Color": color,
            "Variedad": v_nom,
            "Camas_Campo": camas_real,
            "Esquejes": esq_real,
            "Plantas_Sembradas": esq_real,
            "Bandejas_112": ban_real,
            "Bloque_Destino": bloque_dest_orig,
            "Dia_Tentativo": dia_clav,
            "Dia_Programado": dia_clav,
            "Es_Nivelado": False,
            "Dia_Pico": dp,
            "Dia_Inicio": di,
            "Aprov_PP": aprov,
            "Tallos_Esperados": int(round(esq_real * aprov)),
            "Semana_Siembra": sem_siembra,
            "Semana_Enraizamiento": sem_enr_lote,
            "Semana_Cosecha": sem_c_var,
            "Temporada": temp_var,
            "Es_Extemporaneo": es_extemp,
            "Observaciones": " · ".join(obs_notas),
            "Ejecutado_Real": ""
        })

    if not lotes_raw:
        return {
            "error": "sin_lotes_ejecutados",
            "mensaje": f"No se encontraron lotes con bandejas reales clavadas para la semana de siembra {sem_siembra}."
        }

    # 4. Nivelación y ordenamiento
    dias_orden = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado"]
    dia_order_map = {d: i for i, d in enumerate(dias_orden)}
    lotes_nivelados = sorted(
        lotes_raw,
        key=lambda x: (dia_order_map.get(x.get('Dia_Programado', 'Lunes'), 9), x['Flor'], x['Variedad'])
    )

    df_plano_detallado = pd.DataFrame(lotes_nivelados)
    tot_camas_sem = float(df_plano_detallado['Camas_Campo'].sum())
    tot_plantas_sem = int(df_plano_detallado['Plantas_Sembradas'].sum())
    tot_bandejas_sem = int(df_plano_detallado['Bandejas_112'].sum())

    # 5. Cálculo de Mano de Obra y Resumen Diario de Siembra
    plantas_por_dia = {d: int(df_plano_detallado[df_plano_detallado['Dia_Programado'] == d]['Plantas_Sembradas'].sum()) for d in dias_orden}
    res_mo = calcular_mano_obra_siembra(
        plantas_por_dia,
        rendimiento_hora=rendimiento_hora,
        total_operarios_fijos=num_operarios
    )

    res_diario = []
    for d in dias_orden:
        df_d = df_plano_detallado[df_plano_detallado['Dia_Programado'] == d]
        c_d = round(float(df_d['Camas_Campo'].sum()), 1) if not df_d.empty else 0.0
        p_d = int(df_d['Plantas_Sembradas'].sum()) if not df_d.empty else 0
        b_d = int(df_d['Bandejas_112'].sum()) if not df_d.empty else 0
        pct_c = (c_d / tot_camas_sem * 100.0) if tot_camas_sem > 0 else 0.0

        res_diario.append({
            "Día": d,
            "Jornada (Horas)": HORAS_JORNADA.get(d, 7.5),
            "Camas": c_d,
            "Plantas / Esquejes": p_d,
            "Bandejas (112)": b_d,
            "% de la Semana": round(pct_c, 1),
            "Horas Requeridas": res_mo['horas_requeridas_por_dia'][d],
            "Operarios Requeridos": res_mo['operarios_requeridos_por_dia'][d],
            "Operarios Asignados": num_operarios,
            "Balance Operarios": res_mo['balance_operarios_por_dia'][d],
            "Estado Cuadrilla": res_mo['estados_por_dia'][d],
            "Variedades a Sembrar": len(df_d)
        })
    df_resumen_diario = pd.DataFrame(res_diario)

    # 6. Asignación Secuencial Real de Camas Físicas (Bloque -> Nave -> Cama -> Lado A/B)
    # Continúa el orden físico del frente de siembra activa usando maestro_camas_fisicas + siembras activas
    camas_libres_finca = 0.0
    try:
        from app.models.models import MaestroCamaFisica, Siembra, EstadoSiembra
        from app.services.capacidad_finita_service import lunes_de_semana_iso
        from sqlalchemy.orm import joinedload

        f_sem_lunes = lunes_de_semana_iso(sem_siembra)
        f_sem_sabado = f_sem_lunes + timedelta(days=5)
        sem_tag_baja = f"S{sem_siembra}" if not str(sem_siembra).startswith("S") else str(sem_siembra)

        # Camas activas según maestro_camas_fisicas (excluyendo bajas <= sem_siembra)
        maestro_camas = db.query(MaestroCamaFisica).filter(MaestroCamaFisica.activa == 1).all()
        camas_activas_set = {}
        for mc in maestro_camas:
            if mc.semana_baja and str(mc.semana_baja).strip() <= sem_tag_baja:
                continue
            key = (mc.bloque, mc.cama_id)
            camas_activas_set[key] = (int(mc.bloque), int(mc.nave), int(mc.cama), mc.lado, mc.cama_id)

        # Camas ocupadas por siembras activas cuya liberación (ciclo + 3d prep, máx 91d) > sábado de sem_siembra
        siembras_act = (
            db.query(Siembra)
            .options(joinedload(Siembra.ubicacion), joinedload(Siembra.variedad))
            .filter(Siembra.estado == EstadoSiembra.EN_PRODUCCION)
            .all()
        )
        ocupadas_keys = set()
        frente_bloques = []
        for s in siembras_act:
            if not s.ubicacion or not s.fecha_siembra:
                continue
            b_raw = str(s.ubicacion.bloque or "").replace(".0", "").strip()
            b_norm = b_raw.zfill(2) if b_raw.isdigit() else b_raw.upper()
            c_raw = str(s.ubicacion.cama or "").replace(".0", "").strip()
            l_norm = str(s.ubicacion.lado or "").strip().upper()
            cid = f"{int(c_raw):03d} {l_norm}" if c_raw.isdigit() else f"{c_raw} {l_norm}"
            ciclo_d = min(88, int(s.variedad.dias_ciclo or 84)) if s.variedad else 84
            f_lib = s.fecha_siembra + timedelta(days=min(91, ciclo_d + 3))
            if f_lib > f_sem_sabado:
                ocupadas_keys.add((b_norm, cid))
            frente_bloques.append((s.fecha_siembra, int(b_norm) if b_norm.isdigit() else 99, int(float(s.ubicacion.nave or 1)), int(c_raw) if c_raw.isdigit() else 1))

        # Frente actual de siembra (bloque/nave más reciente)
        bloque_inicio = 1
        nave_inicio = 1
        if frente_bloques:
            frente_bloques.sort(reverse=True)
            bloque_inicio = frente_bloques[0][1]
            # Buscar la mayor nave de ese último día en ese bloque
            ult_fecha = frente_bloques[0][0]
            naves_ult = [x[2] for x in frente_bloques if x[0] == ult_fecha and x[1] == bloque_inicio]
            nave_inicio = max(naves_ult) if naves_ult else frente_bloques[0][2]

        # Ordenar camas libres en recorrido secuencial continuo desde bloque_inicio -> nave_inicio
        libres_list = [v for k, v in camas_activas_set.items() if k not in ocupadas_keys]
        camas_libres_finca = float(len(libres_list))

        def _orden_frente(item):
            b_i, n_i, c_i, l_s, _ = item
            b_dist = (b_i - bloque_inicio) % 10
            if b_i == bloque_inicio and n_i < nave_inicio:
                # Naves anteriores del bloque actual pasan después de completar las naves siguientes
                b_dist = 10
            return (b_dist, b_i, n_i, c_i, 0 if l_s == "A" else 1)

        libres_ordenadas = sorted(libres_list, key=_orden_frente)

        # Descontar camas ya comprometidas por semanas de siembra previas aún no cargadas a campo [sem_actual .. sem_siembra)
        hoy_ref = date.today()
        sem_actual_iso = f"{hoy_ref.isocalendar().year}{hoy_ref.isocalendar().week:02d}"
        ptr = 0
        if sem_siembra > sem_actual_iso and not df_ejec_all.empty:
            w_cursor = sem_actual_iso
            guard = 0
            while w_cursor < sem_siembra and guard < 12:
                sem_enr_w = restar_semanas_iso(w_cursor, SEMANAS_ENRAIZAMIENTO)
                df_w = df_ejec_all[df_ejec_all['Semana_Enraizamiento'] == str(sem_enr_w)]
                if not df_w.empty and 'Bandejas_Reales' in df_w.columns:
                    ban_w = pd.to_numeric(df_w['Bandejas_Reales'], errors='coerce').fillna(0)
                    esq_w = pd.to_numeric(df_w.get('Esquejes_Reales', ban_w * CAVIDADES_POR_BANDEJA), errors='coerce').fillna(0)
                    for b_val, e_val in zip(ban_w, esq_w):
                        if b_val > 0:
                            e_eff = e_val if e_val > 0 else b_val * CAVIDADES_POR_BANDEJA
                            c_w = round(float(e_eff) / 5200.0, 1)
                            ptr += max(1, int(round(c_w))) if c_w >= 0.6 else 1
                w_cursor = sumar_semanas_iso(w_cursor, 1)
                guard += 1

        # Asignar camas contiguas respetando el bloque elegido por el operario si ya existe
        for idx_l in df_plano_detallado.index:
            c_req = float(df_plano_detallado.at[idx_l, 'Camas_Campo'])
            n_cam = max(1, int(round(c_req))) if c_req >= 0.6 else 1
            blk_actual = str(df_plano_detallado.at[idx_l, 'Bloque_Destino']).strip()
            tiene_blk_explicito = blk_actual.startswith("Bloque ") and blk_actual.replace("Bloque ", "").strip().isdigit()
            if ptr < len(libres_ordenadas):
                chunk = libres_ordenadas[ptr: min(ptr + n_cam, len(libres_ordenadas))]
                ptr += len(chunk)
                if not tiene_blk_explicito:
                    b0 = chunk[0][0]
                    df_plano_detallado.at[idx_l, 'Bloque_Destino'] = f"Bloque {b0:02d}"
    except Exception as exc_asig:
        logger.warning("Aviso en asignación secuencial de camas de siembra S%s: %s", sem_siembra, exc_asig)

    # Calcular equivalencia en camas físicas reales según el bloque destino elegido
    try:
        dict_dim_siembra = obtener_dimensiones_camas_bloques(db=db)
    except Exception as exc_dim:
        logger.warning(f"Error consultando dimensiones de camas en siembra S{sem_siembra}: {exc_dim}")
        dict_dim_siembra = {}

    def _calc_camas_fisicas(row):
        blk_str = str(row.get('Bloque_Destino', '')).replace('Bloque', '').strip().zfill(2)
        esq_cama = float(dict_dim_siembra.get(blk_str, {}).get('esquejes_cama', 5200) or 5200)
        esq_val = float(row.get('Plantas_Sembradas', row.get('Esquejes', 0)) or 0)
        return round(esq_val / esq_cama, 2) if esq_cama > 0 else float(row.get('Camas_Campo', 0) or 0)

    def _get_esq_cama_blk(row):
        blk_str = str(row.get('Bloque_Destino', '')).replace('Bloque', '').strip().zfill(2)
        return int(dict_dim_siembra.get(blk_str, {}).get('esquejes_cama', 5200) or 5200)

    df_plano_detallado['Camas_Fisicas'] = df_plano_detallado.apply(_calc_camas_fisicas, axis=1)
    df_plano_detallado['Esquejes_Cama_Bloque'] = df_plano_detallado.apply(_get_esq_cama_blk, axis=1)

    # 7. Resumen por Bloque de Campo
    grp_b = df_plano_detallado.groupby('Bloque_Destino').agg(
        Camas=('Camas_Campo', 'sum'),
        Plantas=('Plantas_Sembradas', 'sum'),
        Bandejas=('Bandejas_112', 'sum'),
        Variedades=('Variedad', 'count')
    ).reset_index()
    grp_b['Camas'] = grp_b['Camas'].round(1)
    df_resumen_bloques = grp_b.sort_values(by='Camas', ascending=False)

    sem_cosecha_default = sumar_semanas_iso(sem_siembra, 11)
    temporada_default = clasificar_temporada_semana(int(sem_cosecha_default) if sem_cosecha_default.isdigit() else 202704)

    return {
        "semana_siembra": sem_siembra,
        "semana_siembra_label": f"S{sem_siembra[2:]}",
        "semana_enraizamiento": sem_enraizamiento,
        "semana_enraizamiento_label": f"S{sem_enraizamiento[2:]}",
        "semana_cosecha": sem_cosecha_default,
        "semana_cosecha_label": f"S{sem_cosecha_default[2:]}",
        "temporada": temporada_default,
        "df_plano_detallado": df_plano_detallado,
        "df_resumen_diario": df_resumen_diario,
        "df_resumen_bloques": df_resumen_bloques,
        "kpis": {
            "total_camas": round(tot_camas_sem, 1),
            "camas_libres_finca": round(camas_libres_finca, 1),
            "total_plantas": tot_plantas_sem,
            "total_bandejas": tot_bandejas_sem,
            "num_lotes": len(df_plano_detallado),
            "tallos_esperados": int(df_plano_detallado['Tallos_Esperados'].sum()),
            "bloques_asignados": ", ".join(sorted(df_plano_detallado['Bloque_Destino'].unique().tolist())),
            "horas_requeridas": res_mo['total_horas_requeridas'],
            "horas_disponibles": res_mo['total_horas_disponibles'],
            "balance_horas": res_mo['balance_horas_semanal'],
            "rendimiento_hora": rendimiento_hora,
            "num_operarios": num_operarios
        },
        "mano_obra": res_mo,
        "tiene_ejecucion_real": True
    }


def generar_pdf_plano_siembra(res_siembra: dict, generado_por: str = "") -> bytes:
    """
    Genera el documento PDF oficial en orientación Horizontal (Landscape)
    con el Plano Operativo de Siembra Semanal para entrega al equipo de campo.
    Garantizado en UNA SOLA HOJA:
    - Encabezado con metadatos reales de Siembra y Enraizamiento certificado.
    - Resumen consolidado de Siembra por Día y Bloque.
    - Tabla detallada de siembra con casillas limpias.
    - Casilla de Ejecutado Real limpia para anotación manual de camas reales sembradas.
    - Firmas de Aprobación reglamentarias.
    """
    from reportlab.lib.pagesizes import letter, landscape
    from reportlab.platypus import (
        SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image
    )
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib import colors

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=landscape(letter),
        leftMargin=20,
        rightMargin=20,
        topMargin=15,
        bottomMargin=54
    )

    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        'DocTitle',
        parent=styles['Heading1'],
        fontName='Helvetica-Bold',
        fontSize=10.5,
        leading=12.5,
        textColor=colors.HexColor('#1b5e20')
    )

    subtitle_style = ParagraphStyle(
        'DocSubTitle',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=7.5,
        leading=9.5,
        textColor=colors.HexColor('#37474f'),
        alignment=2
    )

    meta_style = ParagraphStyle(
        'DocMeta',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=7.2,
        leading=8.8,
        textColor=colors.HexColor('#263238')
    )

    meta_style_right = ParagraphStyle(
        'DocMetaRight',
        parent=meta_style,
        alignment=2
    )

    th_style = ParagraphStyle(
        'THeader',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=6.8,
        leading=8.2,
        textColor=colors.white,
        alignment=1
    )

    n_rows = len(res_siembra.get('df_plano_detallado', []))
    fs = 6.0 if n_rows > 26 else 6.8
    ld = 7.2 if n_rows > 26 else 8.2
    pad = 0.8 if n_rows > 26 else 1.3

    tc_style = ParagraphStyle(
        'TCell',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=fs,
        leading=ld,
        textColor=colors.HexColor('#222222')
    )

    tc_bold = ParagraphStyle(
        'TCellBold',
        parent=tc_style,
        fontName='Helvetica-Bold',
        textColor=colors.HexColor('#111111')
    )

    tc_center = ParagraphStyle(
        'TCellCenter',
        parent=tc_style,
        alignment=1
    )

    tc_center_bold = ParagraphStyle(
        'TCellCenterBold',
        parent=tc_bold,
        alignment=1
    )

    elements = []

    sem_s = res_siembra.get("semana_siembra_label", "S2646")
    sem_e = res_siembra.get("semana_enraizamiento_label", "S2643")
    sem_c = res_siembra.get("semana_cosecha_label", "S2704")
    temp = res_siembra.get("temporada", "San Valentín")
    kpis = res_siembra.get("kpis", {})
    tot_camas = kpis.get("total_camas", 0.0)
    tot_plantas = kpis.get("total_plantas", 0)
    tot_band = kpis.get("total_bandejas", 0)
    today_str = date.today().strftime('%d/%m/%Y')

    _logo_path = ""
    _razon_nombre = "Empresa S.A.S."
    _app_label = "Planning S&OP"
    try:
        from app.core.config_provider import get_config
        from api.deps import _resolve_logo_path
        _brand = get_config().brand
        razon_title = _brand.razon_social.upper()
        _razon_nombre = _brand.razon_social or "Empresa S.A.S."
        _app_label = f"{_brand.app_title} {_brand.app_version}".strip()
        _logo_path = _resolve_logo_path(_brand.logo_path) or ""
    except Exception:
        razon_title = "EMPRESA S.A.S."

    # 1. Encabezado Institucional
    if _logo_path and os.path.exists(_logo_path):
        logo_cell = Image(_logo_path, width=28, height=28, kind='proportional')
        header_data = [
            [
                logo_cell,
                Paragraph(f"<b>{razon_title} — PLANO OPERATIVO DE SIEMBRA SEMANAL (CAMPO)</b>", title_style),
                Paragraph(f"<b>EMISIÓN OFICIAL S&amp;OP</b> | Fecha: {today_str}", subtitle_style)
            ],
            [
                "",
                Paragraph(
                    f"<b>Siembra:</b> {sem_s} &nbsp;|&nbsp; "
                    f"<b>Enraiz.:</b> {sem_e} &nbsp;|&nbsp; "
                    f"<b>Cosecha:</b> {sem_c} &nbsp;|&nbsp; "
                    f"<b>Temporada:</b> {temp}",
                    meta_style
                ),
                Paragraph(
                    f"<b>Camas:</b> {tot_camas:.1f} &nbsp;|&nbsp; "
                    f"<b>Plántulas:</b> {tot_plantas:,d} &nbsp;|&nbsp; "
                    f"<b>Bandejas:</b> {tot_band:,d}",
                    meta_style_right
                )
            ]
        ]
        t_header = Table(header_data, colWidths=[34, 486, 232])
        t_header.setStyle(TableStyle([
            ('SPAN', (0, 0), (0, 1)),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('ALIGN', (0, 0), (0, 1), 'CENTER'),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 1),
            ('TOPPADDING', (0, 0), (-1, -1), 1),
            ('LEFTPADDING', (0, 0), (0, 1), 0),
        ]))
    else:
        header_data = [
            [
                Paragraph(f"<b>{razon_title} — PLANO OPERATIVO DE SIEMBRA SEMANAL (CAMPO)</b>", title_style),
                Paragraph(f"<b>EMISIÓN OFICIAL S&amp;OP</b> | Fecha: {today_str}", subtitle_style)
            ],
            [
                Paragraph(
                    f"<b>Siembra:</b> {sem_s} &nbsp;|&nbsp; "
                    f"<b>Enraiz.:</b> {sem_e} &nbsp;|&nbsp; "
                    f"<b>Cosecha:</b> {sem_c} &nbsp;|&nbsp; "
                    f"<b>Temporada:</b> {temp}",
                    meta_style
                ),
                Paragraph(
                    f"<b>Camas:</b> {tot_camas:.1f} &nbsp;|&nbsp; "
                    f"<b>Plántulas:</b> {tot_plantas:,d} &nbsp;|&nbsp; "
                    f"<b>Bandejas:</b> {tot_band:,d}",
                    meta_style_right
                )
            ]
        ]
        t_header = Table(header_data, colWidths=[520, 232])
        t_header.setStyle(TableStyle([
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 1),
            ('TOPPADDING', (0, 0), (-1, -1), 1),
        ]))
    elements.append(t_header)
    elements.append(Spacer(1, 5))

    # 2. Resumen Consolidado de Siembra por Día (Lunes a Sábado, sin cuadrilla)
    df_res_dia = res_siembra.get('df_resumen_diario', pd.DataFrame())
    if not df_res_dia.empty:
        dia_headers = ["Resumen / Día"] + df_res_dia['Día'].tolist() + ["TOTAL SEMANA"]
        row_camas = ["Camas Campo"] + [f"{c:.1f}" for c in df_res_dia['Camas']] + [f"{tot_camas:.1f}"]
        row_plantas = ["Plántulas"] + [f"{p:,d}" for p in df_res_dia['Plantas / Esquejes']] + [f"{tot_plantas:,d}"]
        row_bandejas = ["Bandejas (112)"] + [f"{b:,d}" for b in df_res_dia['Bandejas (112)']] + [f"{tot_band:,d}"]

        summary_table_data = [
            [Paragraph(f"<b>{h}</b>", th_style) for h in dia_headers],
            [Paragraph(f"<b>{c}</b>" if idx in [0, 7] else c, tc_center_bold if idx in [0, 7] else tc_center) for idx, c in enumerate(row_camas)],
            [Paragraph(f"<b>{c}</b>" if idx in [0, 7] else c, tc_center_bold if idx in [0, 7] else tc_center) for idx, c in enumerate(row_plantas)],
            [Paragraph(f"<b>{c}</b>" if idx in [0, 7] else c, tc_center_bold if idx in [0, 7] else tc_center) for idx, c in enumerate(row_bandejas)],
        ]
        t_summary = Table(summary_table_data, colWidths=[92, 80, 80, 80, 80, 80, 80, 80])
        t_summary.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1e293b')),
            ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#f8fafc')),
            ('BACKGROUND', (-1, 1), (-1, -1), colors.HexColor('#e2e8f0')),
            ('BOX', (0, 0), (-1, -1), 0.6, colors.HexColor('#cbd5e1')),
            ('LINEBELOW', (0, 1), (-1, -2), 0.35, colors.HexColor('#e2e8f0')),
            ('LINEBEFORE', (-1, 1), (-1, -1), 0.5, colors.HexColor('#cbd5e1')),
            ('TOPPADDING', (0, 0), (-1, -1), 1.5),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 1.5),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ]))
        elements.append(t_summary)
        elements.append(Spacer(1, 5))

    # 3. Plano Detallado de Siembra
    df_det = res_siembra.get("df_plano_detallado", pd.DataFrame())
    if not df_det.empty:
        det_cols = [
            "Día", "Flor", "Color", "Variedad",
            "Camas", "Plántulas", "Band.", "Bloque",
            "Cosecha", "Ejecutado Real", "Observaciones"
        ]
        table_data = [[Paragraph(f"<b>{c}</b>", th_style) for c in det_cols]]

        day_break_rows = []
        prev_dia = None
        for row_i, (_, r) in enumerate(df_det.iterrows(), start=1):
            dia_base = str(r.get('Dia_Programado', 'Lunes')).strip()
            dia_txt = dia_base + (" *" if r.get('Es_Nivelado', False) else "")
            if prev_dia is not None and dia_base != prev_dia:
                day_break_rows.append(row_i)
            prev_dia = dia_base

            var_txt = str(r['Variedad'])
            if r.get('Es_Extemporaneo', False):
                var_txt += " <i>(Extemp.)</i>"

            cam_val = float(r['Camas_Campo'])
            pla_val = int(r['Plantas_Sembradas'])
            ban_val = int(r['Bandejas_112'])

            table_data.append([
                Paragraph(f"<b>{dia_txt}</b>", tc_style),
                Paragraph(str(r['Flor']), tc_style),
                Paragraph(str(r['Color']), tc_style),
                Paragraph(f"<b>{var_txt}</b>", tc_bold),
                Paragraph(f"{cam_val:.1f}", tc_center),
                Paragraph(f"{pla_val:,d}", tc_center),
                Paragraph(f"{ban_val:,d}", tc_center),
                Paragraph(str(r.get('Bloque_Destino', 'Bloque 01')).replace('Bloque ', 'Blq. '), tc_center),
                Paragraph(f"S{str(r['Semana_Cosecha'])[2:]}", tc_center),
                Paragraph("", tc_center),
                Paragraph(str(r.get('Observaciones', '') or ''), tc_style),
            ])

        table_data.append([
            Paragraph("<b>TOTAL GENERAL</b>", tc_bold),
            Paragraph("", tc_center),
            Paragraph("", tc_center),
            Paragraph(f"<b>{len(df_det)} Variedades</b>", tc_bold),
            Paragraph(f"<b>{tot_camas:.1f}</b>", tc_center_bold),
            Paragraph(f"<b>{tot_plantas:,d}</b>", tc_center_bold),
            Paragraph(f"<b>{tot_band:,d}</b>", tc_center_bold),
            Paragraph("-", tc_center),
            Paragraph("-", tc_center),
            Paragraph("", tc_center),
            Paragraph("", tc_center),
        ])

        t_det = Table(table_data, colWidths=[56, 46, 62, 128, 42, 54, 40, 46, 46, 72, 160], repeatRows=1)
        det_styles = [
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#14532d')),
            ('BOX', (0, 0), (-1, -1), 0.6, colors.HexColor('#cbd5e1')),
            ('LINEBELOW', (0, 1), (-1, -2), 0.35, colors.HexColor('#e2e8f0')),
            ('LINEBEFORE', (9, 1), (10, -2), 0.4, colors.HexColor('#cbd5e1')),
            ('TOPPADDING', (0, 0), (-1, -1), pad),
            ('BOTTOMPADDING', (0, 0), (-1, -1), pad),
            ('ROWBACKGROUNDS', (0, 1), (-1, -2), [colors.white, colors.HexColor('#f8fafc')]),
            ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor('#ecfdf5')),
            ('LINEABOVE', (0, -1), (-1, -1), 1.0, colors.HexColor('#14532d')),
            ('SPAN', (0, -1), (2, -1)),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ]
        for br_row in day_break_rows:
            det_styles.append(('LINEABOVE', (0, br_row), (-1, br_row), 0.75, colors.HexColor('#94a3b8')))
        t_det.setStyle(TableStyle(det_styles))
        elements.append(t_det)
        elements.append(Spacer(1, 3))

    # Nota Operativa
    nota_style = ParagraphStyle(
        'NotaSiembra',
        parent=meta_style,
        fontName='Helvetica-Oblique',
        fontSize=6.5,
        leading=8.0,
        textColor=colors.HexColor('#334155')
    )
    elements.append(Paragraph(
        "<b>* NOTA OPERATIVA:</b> Este plano de siembra se genera a partir de las plántulas enraizadas "
        f"en la semana {sem_e}. Las casillas 'Ejecutado Real' y 'Observaciones' deben ser diligenciadas a mano por el líder de siembra.",
        nota_style
    ))

    def _draw_fixed_footer_siembra(c, d):
        c.saveState()
        pw = landscape(letter)[0]
        lm, rm = 20, 20
        col_w = 206
        gap = (pw - lm - rm - 3 * col_w) / 2.0
        labels = [
            ("Elaboró", " (Planeación S&OP)"),
            ("Recibió", " (Líder Siembra Campo)"),
            ("Validó", " (Jefatura Producción)"),
        ]
        c.setStrokeColor(colors.HexColor('#64748b'))
        c.setLineWidth(0.6)
        for i, (bold_t, norm_t) in enumerate(labels):
            x0 = lm + i * (col_w + gap)
            x1 = x0 + col_w
            cx = (x0 + x1) / 2.0
            c.line(x0, 34, x1, 34)
            if i == 0 and generado_por:
                c.setFillColor(colors.HexColor('#0f172a'))
                c.setFont('Helvetica-Bold', 7.2)
                c.drawCentredString(cx, 37, str(generado_por).strip())
            c.setFillColor(colors.HexColor('#334155'))
            c.setFont('Helvetica-Bold', 7.0)
            w_b = c.stringWidth(bold_t, 'Helvetica-Bold', 7.0)
            c.setFont('Helvetica', 7.0)
            w_n = c.stringWidth(norm_t, 'Helvetica', 7.0)
            start_x = cx - (w_b + w_n) / 2.0
            c.setFont('Helvetica-Bold', 7.0)
            c.drawString(start_x, 24.5, bold_t)
            c.setFont('Helvetica', 7.0)
            c.drawString(start_x + w_b, 24.5, norm_t)

        c.setStrokeColor(colors.HexColor('#cbd5e1'))
        c.setLineWidth(0.4)
        c.line(lm, 19, pw - rm, 19)
        c.setFillColor(colors.HexColor('#64748b'))
        c.setFont('Helvetica-Bold', 6.8)
        c.drawString(lm, 10.5, _razon_nombre)
        w_r = c.stringWidth(_razon_nombre, 'Helvetica-Bold', 6.8)
        c.setFont('Helvetica', 6.8)
        c.drawString(lm + w_r, 10.5, " • Operación S&OP")
        c.setFont('Helvetica-Bold', 6.8)
        c.drawRightString(pw - rm, 10.5, _app_label)
        c.restoreState()

    doc.build(elements, onFirstPage=_draw_fixed_footer_siembra, onLaterPages=_draw_fixed_footer_siembra)
    return buffer.getvalue()
