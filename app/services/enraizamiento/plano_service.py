import logging
import math
import os
import tempfile
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Tuple

import pandas as pd
from sqlalchemy import text
from sqlalchemy.orm import Session, joinedload

from app.core.database import SessionLocal
from app.models.models import Variedad, Siembra, EstadoSiembra, InventarioEsquejes, EjecucionEnraizamiento
from app.services.forecast_service import isocalendar_to_string, calcular_curvas_dinamicas
from app.services.mva_service import (
    generar_plan_mva,
    sincronizar_plan_detallado_desde_pedido_master,
)
from app.services.ocupacion_service import (
    resolver_bloque_tentativo,
    calcular_ocupacion_semanal_52w,
    consultar_camas_disponibles_campo,
    obtener_dimensiones_camas_bloques,
)

from app.services.enraizamiento.helpers import (
    logger,
    CAVIDADES_POR_BANDEJA,
    DIAS_PERMANENCIA_BANCO,
    SEMANAS_ENRAIZAMIENTO,
    HORAS_JORNADA,
    HORAS_JORNADA_TEMPORADA,
    ESQUEJES_POR_CAMA_ESTANDAR,
    BANDEJAS_POR_CAMA_ESTANDAR,
    RENDIMIENTO_NORMAL,
    RENDIMIENTO_REFUERZO,
    RENDIMIENTO_APRENDIZAJE,
    TOTAL_HORAS_SEMANA_ESTANDAR,
    calcular_bandejas_redondeadas,
    modular_esquejes_cama_completa,
    obtener_tolerancia_sobrecupo_sop,
    normalizar_codigo_semana,
    restar_semanas_iso,
    sumar_semanas_iso,
    cargar_temporadas_config,
    clasificar_temporada_semana,
    calcular_dia_tentativo_enraizamiento,
    _safe_int,
)
from app.services.enraizamiento.sync_plan import (
    asegurar_sincronizacion_pedido_y_plan_detallado,
    aplicar_corrimiento_fenologico_a_plan,
)
from app.services.enraizamiento.cierre_policy import (
    obtener_plano_congelado,
    guardar_plano_congelado,
)


def obtener_semanas_enraizamiento_disponibles(
    archivo_pedido: str = "PedidoConsolidado_master.xlsx",
    modo_plan: str = "aprobado",
    factor_expansion: float = 1.0,
    correr_variedades: bool = True,
    db: Session = None
) -> list[dict]:
    """
    Retorna la lista de todas las semanas de enraizamiento disponibles en el Pedido Aprobado,
    con su volumen total de esquejes, tallos esperados a cosecha, bandejas de 112, número de variedades y temporada objetivo.
    Soporta los modos:
    - 'aprobado': Lee desde Plan_Aprobado_Detallado.csv sincronizado con PedidoConsolidado_master.xlsx.
      Si correr_variedades=True, aplica corrimiento biológico dinámico según dia_pico de cada variedad.
    - 'plataforma_base': Lee desde PedidoConsolidado_master.xlsx (plan base histórico sin curvas dinámicas).
    """
    asegurar_sincronizacion_pedido_y_plan_detallado(db=db, archivo_pedido=archivo_pedido)

    if modo_plan in ["aprobado", "max_capacidad"]:
        df_det = pd.DataFrame()
        try:
            from app.services.database_sync_service import obtener_plan_aprobado_detallado_df
            df_det = obtener_plan_aprobado_detallado_df(db=db)
        except Exception as exc_det:
            logger.warning(f"Error leyendo plan_aprobado_detallado en obtener_semanas_enraizamiento_disponibles: {exc_det}")
            df_det = pd.DataFrame()

        if not df_det.empty:
            try:
                if correr_variedades:
                    df_det = aplicar_corrimiento_fenologico_a_plan(df_det, db=db)
                    grouped = df_det.groupby('Semana_Enraizamiento').agg(
                        total_esquejes=('Esquejes', 'sum'),
                        total_tallos=('Tallos_Esperados', 'sum') if 'Tallos_Esperados' in df_det.columns else ('Esquejes', 'sum'),
                        total_camas=('Camas', 'sum'),
                        num_variedades=('Variedad', 'nunique'),
                        sem_siembra=('Semana_Siembra', 'first'),
                        sem_cosecha=('Semana_Cosecha', 'first')
                    ).reset_index()

                    res = []
                    for _, row in grouped.iterrows():
                        sem_e = str(row['Semana_Enraizamiento'])
                        sem_s = str(row['sem_siembra'])
                        sem_c = str(row['sem_cosecha'])
                        base_esq = int(row['total_esquejes'])
                        esq = int(round(base_esq * factor_expansion))
                        base_tallos = int(row.get('total_tallos', esq * 0.835))
                        tallos = int(round(base_tallos * factor_expansion))
                        bandejas = calcular_bandejas_redondeadas(esq)
                        camas = round(esq / 5200.0, 1)
                        temp = clasificar_temporada_semana(int(sem_c) if str(sem_c).isdigit() else 202704)

                        res.append({
                            "Semana_Enraizamiento": sem_e,
                            "Semana_Enraizamiento_Label": f"S{sem_e[2:]}",
                            "Semana_Siembra": sem_s,
                            "Semana_Siembra_Label": f"S{sem_s[2:]}",
                            "Semana_Cosecha": sem_c,
                            "Semana_Cosecha_Label": f"S{sem_c[2:]}",
                            "Temporada": temp,
                            "Total_Esquejes": esq,
                            "Total_Tallos": tallos,
                            "Total_Bandejas_112": bandejas,
                            "Total_Camas": camas,
                            "Num_Variedades": int(row['num_variedades'])
                        })

                    res = sorted(res, key=lambda x: x['Semana_Enraizamiento'])
                    return res
                else:
                    grouped = df_det.groupby('Semana_Siembra').agg(
                        total_esquejes=('Esquejes', 'sum'),
                        total_tallos=('Tallos_Esperados', 'sum') if 'Tallos_Esperados' in df_det.columns else ('Esquejes', 'sum'),
                        num_variedades=('Variedad', 'nunique')
                    ).reset_index()

                    res = []
                    for _, row in grouped.iterrows():
                        sem_s = str(int(float(row['Semana_Siembra'])))
                        sem_e = restar_semanas_iso(sem_s, SEMANAS_ENRAIZAMIENTO)
                        base_esq = int(row['total_esquejes'])
                        esq = int(round(base_esq * factor_expansion))
                        base_tallos = int(row.get('total_tallos', esq * 0.835))
                        tallos = int(round(base_tallos * factor_expansion))
                        bandejas = calcular_bandejas_redondeadas(esq)
                        camas = round(esq / 5200.0, 1)

                        sem_c = sumar_semanas_iso(sem_s, 11)
                        sem_c_int = int(sem_c) if sem_c.isdigit() else 202704
                        temp = clasificar_temporada_semana(sem_c_int)

                        res.append({
                            "Semana_Enraizamiento": sem_e,
                            "Semana_Enraizamiento_Label": f"S{sem_e[2:]}",
                            "Semana_Siembra": sem_s,
                            "Semana_Siembra_Label": f"S{sem_s[2:]}",
                            "Semana_Cosecha": sem_c,
                            "Semana_Cosecha_Label": f"S{sem_c[2:]}",
                            "Temporada": temp,
                            "Total_Esquejes": esq,
                            "Total_Tallos": tallos,
                            "Total_Bandejas_112": bandejas,
                            "Total_Camas": camas,
                            "Num_Variedades": int(row['num_variedades'])
                        })

                    res = sorted(res, key=lambda x: x['Semana_Enraizamiento'])
                    return res
            except Exception as exc_grp:
                logger.warning(f"Error agrupando semanas enraizamiento disponibles: {exc_grp}")

    # Modo plataforma base o fallback consultando SQLite directamente
    try:
        df_mrp = generar_plan_mva(filepath=None, week_is="Pedido", db=db)
        if df_mrp.empty or 'Semana_Siembra' not in df_mrp.columns:
            return []

        grouped = df_mrp.groupby('Semana_Siembra').agg(
            total_esquejes=('Esquejes_Para_Siembra (Final)', 'sum'),
            num_variedades=('Variedad', 'nunique')
        ).reset_index()

        res = []
        for _, row in grouped.iterrows():
            sem_s = str(row['Semana_Siembra'])
            sem_e = restar_semanas_iso(sem_s, SEMANAS_ENRAIZAMIENTO)
            esq = int(round(row['total_esquejes']))
            bandejas = calcular_bandejas_redondeadas(esq)
            camas = round(esq / 5200.0, 1)

            sem_c = sumar_semanas_iso(sem_s, 11)
            sem_c_int = int(sem_c) if sem_c.isdigit() else 202704
            temp = clasificar_temporada_semana(sem_c_int)

            res.append({
                "Semana_Enraizamiento": sem_e,
                "Semana_Enraizamiento_Label": f"S{sem_e[2:]}",
                "Semana_Siembra": sem_s,
                "Semana_Siembra_Label": f"S{sem_s[2:]}",
                "Semana_Cosecha": sem_c,
                "Semana_Cosecha_Label": f"S{sem_c[2:]}",
                "Temporada": temp,
                "Total_Esquejes": esq,
                "Total_Bandejas_112": bandejas,
                "Total_Camas": camas,
                "Num_Variedades": int(row['num_variedades'])
            })

        res = sorted(res, key=lambda x: x['Semana_Enraizamiento'])
        return res
    except Exception as exc_fb:
        logger.warning(f"Error en fallback plataforma_base de obtener_semanas_enraizamiento_disponibles: {exc_fb}")
        return []

def nivelar_distribucion_diaria(lotes: list[dict], horas_jornada: dict = None) -> list[dict]:
    """
    Nivela los lotes de enraizamiento a lo largo de la semana (Lunes a Sábado).
    Prioriza lotes críticos de alta temporada o aceleración de ciclo (ej. Skylie, Madres)
    en los primeros días de la semana (Lunes y Martes) para ganar 3-5 días fenológicos.
    Si un día está sobrecargado respecto a sus horas disponibles, redistribuye lotes completos
    hacia los días con capacidad disponible, manteniendo la integridad del lote de variedad.
    """
    if not horas_jornada:
        horas_jornada = HORAS_JORNADA.copy()

    total_horas = sum(horas_jornada.values()) or TOTAL_HORAS_SEMANA_ESTANDAR
    total_esquejes = sum(l.get('Esquejes', 0) for l in lotes)
    
    if total_esquejes == 0:
        for l in lotes:
            l['Dia_Programado'] = l.get('Dia_Tentativo', 'Lunes')
            l['Es_Nivelado'] = False
        return lotes

    # Capacidad objetivo en esquejes por día según su jornada laboral
    target_por_dia = {
        d: (h / total_horas) * total_esquejes for d, h in horas_jornada.items() if h > 0
    }
    
    # Capacidad máxima con 20% de tolerancia antes de forzar desborde
    max_por_dia = {d: target_por_dia[d] * 1.20 for d in target_por_dia}
    carga_actual = {d: 0 for d in target_por_dia}

    # Ordenar lotes:
    # 1. Primero los lotes con Prioridad_Clavado_Temprano (Lunes / Martes)
    # 2. Luego por volumen de esquejes descendente
    lotes_ordenados = sorted(
        lotes, 
        key=lambda x: (
            0 if x.get('Prioridad_Clavado_Temprano', False) else 1,
            -x.get('Esquejes', 0)
        )
    )
    dias_activos = [d for d in ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado"] if d in target_por_dia]
    if not dias_activos:
        return lotes

    for lote in lotes_ordenados:
        es_temprano = lote.get('Prioridad_Clavado_Temprano', False)
        default_dia = dias_activos[0] if es_temprano else dias_activos[min(3, len(dias_activos) - 1)]
        dia_tentativo = lote.get('Dia_Tentativo', default_dia)
        if dia_tentativo not in carga_actual or dia_tentativo == 'Domingo':
            dia_tentativo = default_dia

        # Si el lote tiene prioridad de clavado temprano, intentar Lunes primero, luego Martes (si laborables)
        if es_temprano:
            if 'Lunes' in carga_actual and (carga_actual['Lunes'] + lote['Esquejes']) <= max_por_dia['Lunes']:
                lote['Dia_Programado'] = 'Lunes'
                carga_actual['Lunes'] += lote['Esquejes']
            elif 'Martes' in carga_actual and (carga_actual['Martes'] + lote['Esquejes']) <= max_por_dia['Martes']:
                lote['Dia_Programado'] = 'Martes'
                carga_actual['Martes'] += lote['Esquejes']
            elif (carga_actual[dia_tentativo] + lote['Esquejes']) <= max_por_dia[dia_tentativo]:
                lote['Dia_Programado'] = dia_tentativo
                carga_actual[dia_tentativo] += lote['Esquejes']
            else:
                dias_candidatos = sorted(
                    dias_activos,
                    key=lambda d: (carga_actual[d] / target_por_dia[d]) if target_por_dia[d] > 0 else 999
                )
                dia_elegido = dias_candidatos[0]
                lote['Dia_Programado'] = dia_elegido
                carga_actual[dia_elegido] += lote['Esquejes']
        else:
            # Lotes regulares
            if (carga_actual[dia_tentativo] + lote['Esquejes']) <= max_por_dia[dia_tentativo]:
                lote['Dia_Programado'] = dia_tentativo
                carga_actual[dia_tentativo] += lote['Esquejes']
            else:
                # Buscar el día con mayor holgura relativa (Menor % de ocupación vs target)
                dias_candidatos = sorted(
                    dias_activos,
                    key=lambda d: (carga_actual[d] / target_por_dia[d]) if target_por_dia[d] > 0 else 999
                )
                dia_elegido = dias_candidatos[0]
                lote['Dia_Programado'] = dia_elegido
                carga_actual[dia_elegido] += lote['Esquejes']

        lote['Es_Nivelado'] = (lote['Dia_Programado'] != lote.get('Dia_Tentativo', 'Lunes'))

    for lote in lotes:
        if 'Dia_Programado' not in lote or not lote['Dia_Programado']:
            lote['Dia_Programado'] = lote.get('Dia_Tentativo', 'Lunes')
        if 'Es_Nivelado' not in lote:
            lote['Es_Nivelado'] = False

    return lotes

def aplicar_nivelacion_autonoma_sop(
    lotes: list[dict],
    plan_comercial_map: dict,
    harvest_forecast_map: dict
) -> tuple[list[dict], dict]:
    """
    Motor Autónomo de Nivelación S&OP (Adelanto Fast-Track y Desplazamiento de Siembra):
    Toma decisiones autónomas e inteligentes sobre cada lote para nivelar cosechas:
    
    1. ADELANTO AUTÓNOMO (Fast-Track por Déficit):
       Si la semana anterior de cosecha (w_c - 1) presenta un déficit de tallos vs el Plan Comercial,
       y este lote tiene programada su cosecha en w_c, el sistema decide AUTOMÁTICAMENTE adelantar
       el clavado a la semana de recepción (omitiendo el búfer de frío estándar de 1 semana).
       -> Gana 7 días de calendario (1 semana fenológica completa).
       -> Siembra efectiva = w_s - 1. Cosecha efectiva = w_c - 1.
       -> Prioridad de clavado: LUNES o MARTES garantizado.
       -> Rescata tallos para cubrir la meta comercial sin favores a propagación.
       
    2. DESPLAZAMIENTO AUTÓNOMO (Buffer Frío +1 sem por Sobrecupo):
       Si en la semana actual (w_c) la variedad presenta sobreproducción (>115% de la meta del Plan)
       y la semana siguiente (w_c + 1) tiene déficit o holgura de capacidad disponible,
       el sistema decide AUTOMÁTICAMENTE correr la siembra 1 semana reteniendo el esqueje en frío controlado.
       -> Siembra efectiva = w_s + 1. Cosecha efectiva = w_c + 1.
       -> Descongestiona poscosecha y evita sobreoferta devaluada.
       
    3. CALENDARIO ESTÁNDAR:
       Si el lote se encuentra en meta equilibrada (85% a 115%), mantiene el calendario estándar.
    """
    h_map = dict(harvest_forecast_map)
    tot_adel = 0
    tot_posp = 0
    tallos_resc = 0.0
    tallos_desc = 0.0

    for lote in lotes:
        # Respetar decisiones previas de Gobernanza S&OP (Freno Inminente o Sobrecupo Negociable)
        if lote.get('Es_Cancelado_SOP') or any(kw in str(lote.get('Decision_SOP', '')) for kw in ['Inminente', 'Freno', 'Negociable']):
            continue

        v_low = str(lote.get('Variedad', '')).strip().lower()
        sem_c = str(lote.get('Semana_Cosecha', '')).replace('S', '').split('.')[0].strip()
        sem_s = str(lote.get('Semana_Siembra', '')).replace('S', '').split('.')[0].strip()
        sem_e = str(lote.get('Semana_Enraizamiento', '')).replace('S', '').split('.')[0].strip()
        sem_c_prev = restar_semanas_iso(sem_c, 1)
        sem_c_next = sumar_semanas_iso(sem_c, 1)
        sem_s_prev = restar_semanas_iso(sem_s, 1)
        sem_s_next = sumar_semanas_iso(sem_s, 1)
        tallos = lote.get('Tallos_Esperados', 0)

        # 1. Evaluar Déficit en semana anterior (w_c - 1) -> Adelanto Fast-Track
        meta_prev = plan_comercial_map.get((v_low, sem_c_prev), 0)
        fc_prev = h_map.get((v_low, sem_c_prev), 0)
        def_prev = meta_prev - fc_prev

        if def_prev >= 2500:
            decision = "⚡ Adelantado Automático (Fast-Track)"
            tipo = "Adelanto"
            lote['Semana_Siembra_Original'] = sem_s
            lote['Semana_Cosecha_Original'] = sem_c
            lote['Semana_Siembra'] = sem_s_prev
            lote['Semana_Cosecha'] = sem_c_prev
            lote['Semana_Siembra_Efectiva'] = sem_s_prev
            lote['Semana_Cosecha_Efectiva'] = sem_c_prev
            lote['Semana_Enraizamiento_Efectiva'] = restar_semanas_iso(sem_e, 1)
            lote['Decision_SOP'] = decision
            lote['Tipo_Maniobra'] = tipo
            lote['Prioridad_Clavado_Temprano'] = True
            lote['Dia_Tentativo'] = 'Lunes'
            lote['Etiqueta_Prioridad'] = "⚡ Fast-Track Automático (Lunes/Martes)"
            resc = min(tallos, int(round(def_prev)))
            lote['Tallos_Rescatados_Deficit'] = resc
            lote['Tallos_Descongestionados'] = 0
            lote['Motivo_SOP'] = f"Déficit en S{sem_c_prev[-2:]} ({int(round(def_prev)):,} tll): Clavado Inmediato rescata {resc:,} tll"
            h_map[(v_low, sem_c_prev)] = fc_prev + tallos
            h_map[(v_low, sem_c)] = h_map.get((v_low, sem_c), tallos) - tallos
            tot_adel += 1
            tallos_resc += resc
            continue

        # 2. Evaluar Sobrecupo en semana actual (w_c) -> Desplazamiento Siembra +1 sem o Recorte al Techo
        # Regla global S&OP: tolerancia parametrizable (default 1.15 = +15%), incluyendo empuje hasta 115% hacia temporada.
        _, factor_max_sop, pct_max_sop = obtener_tolerancia_sobrecupo_sop()
        tol_sobrecupo = factor_max_sop

        meta_curr = plan_comercial_map.get((v_low, sem_c), 0)
        fc_curr = h_map.get((v_low, sem_c), tallos)
        sobrecupo_curr = fc_curr - (meta_curr * tol_sobrecupo)
        meta_next = plan_comercial_map.get((v_low, sem_c_next), 0)
        fc_next = h_map.get((v_low, sem_c_next), 0)

        if sobrecupo_curr >= 2500 and (fc_next < (meta_next * tol_sobrecupo) or meta_next > fc_next):
            decision = "⏳ Pospuesto Automático (Buffer Frío +1 sem)"
            tipo = "Pospuesto"
            lote['Semana_Siembra_Original'] = sem_s
            lote['Semana_Cosecha_Original'] = sem_c
            lote['Semana_Siembra'] = sem_s_next
            lote['Semana_Cosecha'] = sem_c_next
            lote['Semana_Siembra_Efectiva'] = sem_s_next
            lote['Semana_Cosecha_Efectiva'] = sem_c_next
            lote['Semana_Enraizamiento_Efectiva'] = sumar_semanas_iso(sem_e, 1)
            lote['Decision_SOP'] = decision
            lote['Tipo_Maniobra'] = tipo
            lote['Prioridad_Clavado_Temprano'] = False
            lote['Etiqueta_Prioridad'] = "⏳ Desplazamiento Siembra +1 Sem"
            desc = min(tallos, int(round(sobrecupo_curr)))
            lote['Tallos_Descongestionados'] = desc
            lote['Tallos_Rescatados_Deficit'] = 0
            lote['Motivo_SOP'] = f"Sobrecupo en S{sem_c[-2:]} (+{int(round(sobrecupo_curr)):,} tll): Desplaza siembra a S{sem_s_next[-2:]} para nivelar S{sem_c_next[-2:]}"
            h_map[(v_low, sem_c)] = fc_curr - tallos
            h_map[(v_low, sem_c_next)] = fc_next + tallos
            tot_posp += 1
            tallos_desc += desc
            continue

        if sobrecupo_curr >= 2500 and tallos > 0:
            cupo_restante = max(0.0, (meta_curr * tol_sobrecupo) - (fc_curr - tallos))
            if cupo_restante < tallos:
                factor_rec = max(0.0, cupo_restante / tallos)
                cap_cama_lote = int(lote.get('Capacidad_Cama_Bloque') or 5200)
                esq_orig = float(lote.get('Esquejes', 0))
                esq_techo_raw = int(round(esq_orig * factor_rec)) if cupo_restante > 0 else 0
                nuevo_esq = modular_esquejes_cama_completa(esq_techo_raw, cap_cama_lote, min_camas=1 if esq_techo_raw >= 2600 else 0)
                aprov_lote = float(lote.get('Aprov_PP') or (tallos / esq_orig if esq_orig > 0 else 0.806))
                nuevos_tallos = int(round(nuevo_esq * aprov_lote)) if nuevo_esq > 0 else 0
                recorte_tll = max(0.0, tallos - nuevos_tallos)

                lote['Semana_Siembra_Original'] = sem_s
                lote['Semana_Cosecha_Original'] = sem_c
                lote['Semana_Siembra_Efectiva'] = sem_s
                lote['Semana_Cosecha_Efectiva'] = sem_c
                lote['Semana_Enraizamiento_Efectiva'] = sem_e
                lote['Tallos_Esperados'] = nuevos_tallos
                if 'Esquejes' in lote:
                    lote['Esquejes'] = nuevo_esq
                if 'Bandejas_112' in lote:
                    lote['Bandejas_112'] = calcular_bandejas_redondeadas(nuevo_esq)
                    lote['Esquejes_Bandejas'] = lote['Bandejas_112'] * CAVIDADES_POR_BANDEJA
                if 'Camas_Campo' in lote:
                    lote['Camas_Campo'] = round(nuevo_esq / 5200.0, 1)
                if 'Bandejas' in lote:
                    lote['Bandejas'] = calcular_bandejas_redondeadas(nuevo_esq)
                if 'Camas' in lote:
                    lote['Camas'] = round(nuevo_esq / 5200.0, 1)
                if nuevo_esq <= 0:
                    lote['Es_Cancelado_SOP'] = True
                    lote['Decision_SOP'] = f"🛑 Descartado por Techo S&OP ({pct_max_sop:.0f}%)"
                    lote['Tipo_Maniobra'] = "Descarte S&OP"
                else:
                    lote['Decision_SOP'] = f"✂️ Ajustado a Techo S&OP ({pct_max_sop:.0f}%)"
                    lote['Tipo_Maniobra'] = "Ajuste Techo"
                lote['Tallos_Rescatados_Deficit'] = 0
                lote['Tallos_Descongestionados'] = int(round(recorte_tll))
                lote['Motivo_SOP'] = f"Sin cupo en S{sem_c_next[-2:]}: programa {nuevos_tallos:,} tll ({nuevo_esq:,} esq) dentro del {pct_max_sop:.0f}%"
                h_map[(v_low, sem_c)] = fc_curr - recorte_tll
                tallos_desc += recorte_tll
                continue

        # 3. Calendario Estándar
        lote['Semana_Siembra_Original'] = sem_s
        lote['Semana_Cosecha_Original'] = sem_c
        lote['Semana_Siembra_Efectiva'] = sem_s
        lote['Semana_Cosecha_Efectiva'] = sem_c
        lote['Semana_Enraizamiento_Efectiva'] = sem_e
        lote['Decision_SOP'] = "🟢 Calendario Estándar"
        lote['Tipo_Maniobra'] = "Estándar"
        lote['Tallos_Rescatados_Deficit'] = 0
        lote['Tallos_Descongestionados'] = 0
        lote['Motivo_SOP'] = "En meta de plan comercial (flujo óptimo)"

    c_inm_sop = sum(1 for l in lotes if 'Inminente' in str(l.get('Decision_SOP', '')) or 'Freno' in str(l.get('Decision_SOP', '')))
    c_neg_sop = sum(1 for l in lotes if 'Negociable' in str(l.get('Decision_SOP', '')))
    summary = {
        'lotes_adelantados_sop': tot_adel,
        'lotes_pospuestos_sop': tot_posp,
        'lotes_freno_inminente_sop': c_inm_sop,
        'lotes_negociable_sop': c_neg_sop,
        'lotes_estandar_sop': max(0, len(lotes) - tot_adel - tot_posp - c_inm_sop - c_neg_sop),
        'tallos_rescatados_deficit': int(round(tallos_resc)),
        'tallos_descongestionados': int(round(tallos_desc))
    }
    return lotes, summary

def calcular_mano_obra_enraizamiento(esquejes_por_dia: dict, config_cuadrilla: dict = None) -> dict:
    """
    Calcula las horas-hombre y operarios requeridos por día y por semana,
    según la composición de la cuadrilla y sus rendimientos estándar.
    """
    if not config_cuadrilla:
        config_cuadrilla = {
            "num_normal": 6,
            "num_refuerzo": 0,
            "num_aprendizaje": 0,
            "rend_normal": RENDIMIENTO_NORMAL,
            "rend_refuerzo": RENDIMIENTO_REFUERZO,
            "rend_aprendizaje": RENDIMIENTO_APRENDIZAJE
        }

    n_norm = int(config_cuadrilla.get("num_normal", 6))
    n_ref = int(config_cuadrilla.get("num_refuerzo", 0))
    n_apr = int(config_cuadrilla.get("num_aprendizaje", 0))
    total_operarios_fijos = n_norm + n_ref + n_apr

    r_norm = float(config_cuadrilla.get("rend_normal", RENDIMIENTO_NORMAL))
    r_ref = float(config_cuadrilla.get("rend_refuerzo", RENDIMIENTO_REFUERZO))
    r_apr = float(config_cuadrilla.get("rend_aprendizaje", RENDIMIENTO_APRENDIZAJE))

    if total_operarios_fijos > 0:
        rendimiento_ponderado = (
            (n_norm * r_norm) + (n_ref * r_ref) + (n_apr * r_apr)
        ) / total_operarios_fijos
    else:
        rendimiento_ponderado = r_norm

    horas_requeridas_por_dia = {}
    operarios_requeridos_por_dia = {}
    balance_operarios_por_dia = {}
    bandejas_por_dia = {}
    estados_por_dia = {}

    dias = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado"]

    for d in dias:
        esq_d = esquejes_por_dia.get(d, 0)
        h_jornada = HORAS_JORNADA.get(d, 7.5)
        bandejas_por_dia[d] = calcular_bandejas_redondeadas(esq_d)

        h_req = round(esq_d / rendimiento_ponderado, 2) if rendimiento_ponderado > 0 else 0.0
        horas_requeridas_por_dia[d] = h_req

        # Operarios requeridos para cumplir la meta en la jornada legal del día
        op_req = round(h_req / h_jornada, 1) if h_jornada > 0 else 0.0
        operarios_requeridos_por_dia[d] = op_req

        # Balance vs cuadrilla disponible
        balance = round(total_operarios_fijos - op_req, 1)
        balance_operarios_por_dia[d] = balance

        if op_req == 0:
            estados_por_dia[d] = "⚪ SIN CLAVADO"
        elif balance >= 0:
            estados_por_dia[d] = "🟢 CAPACIDAD CUBIERTA"
        elif balance >= -1.0:
            estados_por_dia[d] = "🟡 AJUSTADO (Posible H. Extra)"
        else:
            estados_por_dia[d] = f"🔴 SOBRECARGA (+{abs(balance):.0f} refuerzos necesarios)"

    total_esquejes_sem = sum(esquejes_por_dia.get(d, 0) for d in dias)
    total_horas_req_sem = sum(horas_requeridas_por_dia.values())
    total_bandejas_sem = sum(bandejas_por_dia.values())
    prom_operarios_req = (
        round(total_horas_req_sem / TOTAL_HORAS_SEMANA_ESTANDAR, 1)
        if TOTAL_HORAS_SEMANA_ESTANDAR > 0 else 0.0
    )

    return {
        "rendimiento_ponderado": round(rendimiento_ponderado, 1),
        "total_operarios_fijos": total_operarios_fijos,
        "total_esquejes": total_esquejes_sem,
        "total_bandejas": total_bandejas_sem,
        "total_horas_requeridas": round(total_horas_req_sem, 1),
        "promedio_operarios_requeridos": prom_operarios_req,
        "balance_semanal_operarios": round(total_operarios_fijos - prom_operarios_req, 1),
        "horas_requeridas_por_dia": horas_requeridas_por_dia,
        "operarios_requeridos_por_dia": operarios_requeridos_por_dia,
        "balance_operarios_por_dia": balance_operarios_por_dia,
        "bandejas_por_dia": bandejas_por_dia,
        "estados_por_dia": estados_por_dia
    }

def generar_plano_enraizamiento_semanal(
    db: Session, 
    semana_enraizamiento: str, 
    archivo_pedido: str = "PedidoConsolidado_master.xlsx",
    config_cuadrilla: dict = None,
    modo_plan: str = "aprobado",
    factor_expansion: float = 1.0,
    correr_variedades: bool = True,
    base_capacidad: str = "std_5200",
    df_inventario_ajustado: pd.DataFrame = None
) -> dict:
    """
    Genera el Plano Operativo de Enraizamiento para la semana especificada:
    - Cruza el Pedido Aprobado (desfasado fenológicamente a siembra y cosecha jueves).
    - Desagrega por Variedad, Color, Flor y Bandejas de 112 cavidades (redondeadas al entero más cercano).
    - Si se pasa df_inventario_ajustado (o existe inventario/compensación registrada), sincroniza los
      esquejes efectivos a clavar, compensaciones de volumen, reprogramaciones y variedades extemporáneas,
      asegurando que el plano físico y el PDF descargado reflejen la realidad operativa ajustada.
    - Asigna día tentativo (pico jueves) y nivela la jornada semanal (Lunes a Sábado).
    - Asigna bloque de campo estimado de destino (01 a 06).
    - Modela el cálculo de mano de obra y horas-hombre requeridas.
    """
    sem_siembra = sumar_semanas_iso(semana_enraizamiento, SEMANAS_ENRAIZAMIENTO)
    asegurar_sincronizacion_pedido_y_plan_detallado(db=db, archivo_pedido=archivo_pedido)
    df_sem = pd.DataFrame()

    if modo_plan in ["aprobado", "max_capacidad"]:
        df_all = pd.DataFrame()
        try:
            from app.services.database_sync_service import obtener_plan_aprobado_detallado_df
            df_all = obtener_plan_aprobado_detallado_df(db=db)
        except Exception as exc_all:
            logger.warning(f"Error leyendo plan_aprobado_detallado en generar_plano_enraizamiento_semanal: {exc_all}")
            df_all = pd.DataFrame()

        if not df_all.empty:
            try:
                for c_sem in ['Semana_Siembra', 'Semana_Enraizamiento', 'Semana_Cosecha']:
                    if c_sem in df_all.columns:
                        df_all[c_sem] = df_all[c_sem].astype(str).str.replace(r'\.0$', '', regex=True).str.strip()
                mask_bad = df_all['Semana_Enraizamiento'].isin(['nan', 'None', '', 'NaN'])
                if mask_bad.any():
                    df_all.loc[mask_bad, 'Semana_Enraizamiento'] = df_all.loc[mask_bad, 'Semana_Siembra'].apply(
                        lambda s: restar_semanas_iso(s, SEMANAS_ENRAIZAMIENTO)
                    )
                cod_e_norm = normalizar_codigo_semana(semana_enraizamiento)

                if correr_variedades:
                    df_all_sh = aplicar_corrimiento_fenologico_a_plan(df_all, db=db)
                    df_all_sh['Semana_Enraizamiento'] = df_all_sh['Semana_Enraizamiento'].astype(str).str.replace(r'\.0$', '', regex=True).str.strip()
                    df_sem = df_all_sh[df_all_sh['Semana_Enraizamiento'].apply(normalizar_codigo_semana) == cod_e_norm].copy()
                    if not df_sem.empty:
                        df_sem['Esquejes_Para_Siembra (Final)'] = (df_sem['Esquejes'] * factor_expansion).round().astype(int)
                else:
                    _iso_fb = date.today().isocalendar()
                    sem_s_int = int(float(sem_siembra)) if str(sem_siembra).isdigit() else int(f"{_iso_fb[0]}{_iso_fb[1]:02d}")
                    df_sem = df_all[df_all['Semana_Siembra'].astype(str) == str(sem_s_int)].copy()
                    if not df_sem.empty:
                        df_sem['Esquejes_Para_Siembra (Final)'] = (df_sem['Esquejes'] * factor_expansion).round().astype(int)
            except Exception as exc_cor:
                logger.warning(f"Error aplicando corrimiento en generar_plano_enraizamiento_semanal: {exc_cor}")

    if df_sem.empty:
        df_mrp = generar_plan_mva(filepath=None, week_is="Pedido", db=db)
        if df_mrp.empty or 'Semana_Siembra' not in df_mrp.columns:
            return {"error": "El pedido consolidado no contiene órdenes de siembra válidas en SQLite."}

        df_sem = df_mrp[df_mrp['Semana_Siembra'] == str(sem_siembra)].copy()

    if df_sem.empty:
        return {
            "error": f"No hay órdenes de siembra para la semana {sem_siembra} (Enraizamiento: {semana_enraizamiento}).",
            "semana_enraizamiento": semana_enraizamiento,
            "semana_siembra": sem_siembra
        }

    # Cargar catálogo de variedades desde la base de datos
    variedades_db = {v.nombre.lower().strip(): v for v in db.query(Variedad).all()}
    
    # Cargar dimensionamiento físico de camas por bloque
    try:
        dict_dimensiones = obtener_dimensiones_camas_bloques(db=db)
    except Exception:
        dict_dimensiones = {}

    # Cargar proyección de bloques para asignación espacial tentativa
    try:
        _, df_bloques_52w = calcular_ocupacion_semanal_52w(db)
    except Exception:
        df_bloques_52w = pd.DataFrame()

    lotes_raw = []
    camas_asignadas_por_bloque = {}
    # Cosecha comercial estimada (~11 semanas post-siembra como default)
    sem_c_global = sumar_semanas_iso(sem_siembra, 11)
    temporada_cosecha = clasificar_temporada_semana(int(sem_c_global) if sem_c_global.isdigit() else 202704)

    # Cargar Plan Aprobado Comercial directamente desde SQLite para Doble Verificación S&OP (Pedido vs Plan)
    plan_comercial_map = {}
    try:
        from app.services.database_sync_service import obtener_plan_aprobado_df, obtener_plan_aprobado_detallado_df
        df_plan_com = obtener_plan_aprobado_df(db=db)
        if not df_plan_com.empty:
            col_cap_nom = "Tallos a Producir (Capacidad)" if "Tallos a Producir (Capacidad)" in df_plan_com.columns else "Tallos Pedidos (Plan)"
            df_plan_com['Var_Norm'] = df_plan_com['Variedad'].astype(str).str.strip().str.lower()
            df_plan_com['Sem_Norm'] = df_plan_com['Semana'].astype(str).str.split('.').str[0].str.strip()
            plan_comercial_map = df_plan_com.groupby(['Var_Norm', 'Sem_Norm'])[col_cap_nom].sum().to_dict()
    except Exception:
        plan_comercial_map = {}

    # Cargar proyección global de cosecha directamente desde SQLite
    harvest_forecast_map = {}
    try:
        df_p_det = obtener_plan_aprobado_detallado_df(db=db)
        if not df_p_det.empty:
            df_p_det['V_Norm'] = df_p_det['Variedad'].astype(str).str.strip().str.lower()
            df_p_det['Sem_C_Norm'] = df_p_det['Semana_Cosecha'].astype(str).str.replace('S', '').str.split('.').str[0].str.strip()
            if 'Tallos_Esperados' in df_p_det.columns:
                harvest_forecast_map = df_p_det.groupby(['V_Norm', 'Sem_C_Norm'])['Tallos_Esperados'].sum().to_dict()
            else:
                harvest_forecast_map = df_p_det.groupby(['V_Norm', 'Sem_C_Norm'])['Esquejes'].sum().to_dict()
    except Exception:
        harvest_forecast_map = {}

    for _, row in df_sem.iterrows():
        v_nom = str(row['Variedad']).strip()
        v_obj = variedades_db.get(v_nom.lower())
        
        flor = row.get('Flor') or (v_obj.flor if v_obj else 'Desconocida')
        color = row.get('Color') or (v_obj.color if v_obj else 'N/A')
        
        # Pedido comercial base modulado a camas completas (1 cama = 5,200 esquejes estándar)
        esq_pedido = int(round(row['Esquejes_Para_Siembra (Final)']))
        camas_campo = float(max(1, int(round(esq_pedido / 5200.0)))) if esq_pedido > 0 else 0.0
        
        dia_inicio = int(row.get('Dia_Inicio') or (v_obj.dia_inicio if (v_obj and v_obj.dia_inicio) else 84))
        dia_pico = int(row.get('Dia_Pico') or (v_obj.dia_pico if (v_obj and v_obj.dia_pico) else 77))
        aprov_pp = float(row.get('Aprov_PP') or (v_obj.aprov_pp if (v_obj and v_obj.aprov_pp and v_obj.aprov_pp > 0) else 0.806))

        # Semanas de siembra y cosecha específicas del lote
        sem_siembra_row = str(row.get('Semana_Siembra') or sem_siembra)
        sem_cosecha_var = str(row.get('Semana_Cosecha') or sumar_semanas_iso(sem_siembra_row, int(round(dia_pico / 7.0))))
        temp_cosecha_var = clasificar_temporada_semana(int(sem_cosecha_var) if sem_cosecha_var.isdigit() else 202704)

        # Bloque de destino tentativo en campo (por camas libres reales y descontando lo asignado en la semana)
        bloque_dest_res = resolver_bloque_tentativo(
            sem_siembra_row,
            df_bloques_52w=df_bloques_52w,
            dict_dimensiones=dict_dimensiones,
            camas_asignadas_por_bloque=camas_asignadas_por_bloque,
            camas_lote=camas_campo,
        )
        if isinstance(bloque_dest_res, tuple):
            b_code = str(bloque_dest_res[0])
            b_info = bloque_dest_res[1]
        else:
            b_code = str(bloque_dest_res)
            b_info = dict_dimensiones.get(b_code, {})

        bloque_dest = f"Bloque {b_code}" if not b_code.startswith("Bloque") else b_code

        # Determinar capacidad física instalada de la cama según base_capacidad
        if base_capacidad == "bloque" and b_info:
            esq_cama_instalada = int(b_info.get('esquejes_cama', 5200))
            m2_cama = float(b_info.get('m2_cama', 52.98))
        elif base_capacidad == "finca":
            finca_info = dict_dimensiones.get('FINCA', {})
            esq_cama_instalada = int(finca_info.get('esquejes_cama', 4867))
            m2_cama = float(finca_info.get('m2_cama', 52.98))
        else: # std_5200
            esq_cama_instalada = 5200
            m2_cama = 56.71

        # Requerimiento de esquejes para enraizamiento basado en la capacidad física real de las camas
        if esq_cama_instalada > 0 and camas_campo > 0:
            esq_enraizamiento = int(round(camas_campo * esq_cama_instalada))
        else:
            esq_enraizamiento = esq_pedido

        # Bandejas estándar 112 cavidades redondeadas al entero más cercano (ej. 46.4 -> 46)
        bandejas = calcular_bandejas_redondeadas(esq_enraizamiento)
        esq_bandejas = bandejas * CAVIDADES_POR_BANDEJA

        # Proyección de tallos esperados a cosecha
        tallos_esperados = int(round(esq_enraizamiento * aprov_pp))

        # Día tentativo fenológico (Pico Jueves)
        dia_tentativo = calcular_dia_tentativo_enraizamiento(dia_pico)

        # -------------------------------------------------------------
        # DOBLE VERIFICACIÓN: PEDIDO VS PLAN DE PRODUCCIÓN COMERCIAL
        # -------------------------------------------------------------
        sem_c_clean = str(sem_cosecha_var).replace('S', '').split('.')[0].strip()
        tallos_plan_meta = plan_comercial_map.get((v_nom.lower(), sem_c_clean), 0)
        esq_plan_meta = int(round(tallos_plan_meta / aprov_pp)) if (aprov_pp > 0 and tallos_plan_meta > 0) else esq_enraizamiento
        camas_plan_meta = round(esq_plan_meta / 5200.0, 1)

        if tallos_plan_meta > 0:
            cump_plan_pct = round((tallos_esperados / tallos_plan_meta) * 100.0, 1)
            dif_esq_plan = esq_enraizamiento - esq_plan_meta
            _, _, pct_max_sop = obtener_tolerancia_sobrecupo_sop()
            if cump_plan_pct > pct_max_sop and dif_esq_plan >= 5200:
                camas_exc = int(dif_esq_plan // 5200)
                alerta_plan = f"⚠️ Sobrecupo Plan ({cump_plan_pct}%): +{camas_exc} cam exc"
                estado_plan = "🟡 Sobrecupo Plan"
            elif cump_plan_pct < 85.0:
                alerta_plan = f"🟡 Déficit vs Plan ({cump_plan_pct}%)"
                estado_plan = "🔴 Déficit Plan"
            else:
                alerta_plan = f"🟢 En Meta ({cump_plan_pct}%)"
                estado_plan = "🟢 En Meta"
        else:
            cump_plan_pct = 100.0
            dif_esq_plan = 0
            alerta_plan = "⚪ Fuera de Plan / Sin Meta"
            estado_plan = "⚪ Sin Meta"

        # Prioridad de Clavado Temprano (Días 1 y 2: Lunes y Martes):
        # - Variedades con desfase de hombro para aceleración (Skylie)
        # - Lotes cuya cosecha entra en Madres, San Valentín o pico comercial
        es_alta_temp = any(t in temp_cosecha_var.lower() for t in ["madre", "valentin", "navidad", "pico"])
        es_acelerable = bool(v_nom.lower() in ['skylie'] or es_alta_temp or 'madre' in temporada_cosecha.lower())
        etiqueta_prioridad = "🚀 Clavado Temprano (Lunes/Martes)" if es_acelerable else "Clavado Regular"

        lotes_raw.append({
            "Flor": flor,
            "Color": color,
            "Variedad": v_nom,
            "Esquejes_Pedido": esq_pedido,
            "Esquejes": esq_enraizamiento,
            "Bandejas_112": bandejas,
            "Esquejes_Bandejas": esq_bandejas,
            "Camas_Campo": camas_campo,
            "Bloque_Destino": bloque_dest,
            "Capacidad_Cama_Bloque": esq_cama_instalada,
            "M2_Cama_Bloque": m2_cama,
            "Dia_Tentativo": dia_tentativo,
            "Dia_Inicio": dia_inicio,
            "Dia_Pico": dia_pico,
            "Aprov_PP": aprov_pp,
            "Tallos_Esperados": tallos_esperados,
            "Semana_Siembra": sem_siembra_row,
            "Semana_Enraizamiento": semana_enraizamiento,
            "Semana_Cosecha": sem_cosecha_var,
            "Temporada": temp_cosecha_var,
            "Es_Extemporaneo": False,
            "Observaciones": "",
            "Esquejes_Meta_Plan": esq_plan_meta,
            "Tallos_Plan_Meta": int(round(tallos_plan_meta)),
            "Camas_Meta_Plan": camas_plan_meta,
            "Cumplimiento_Plan_%": cump_plan_pct,
            "Diferencia_Esquejes_Plan": dif_esq_plan,
            "Alerta_Doble_Verif": alerta_plan,
            "Estado_Doble_Verif": estado_plan,
            "Prioridad_Clavado_Temprano": es_acelerable,
            "Etiqueta_Prioridad": etiqueta_prioridad
        })

    # Sincronización dinámica con Ajustes de Inventario y Compensaciones (si existen)
    es_ajustado = False
    if df_inventario_ajustado is None or df_inventario_ajustado.empty:
        try:
            from app.services.enraizamiento.recepcion_repo import cargar_inventario_recepcion
            df_inv_disco = cargar_inventario_recepcion(semana_enraizamiento, db=db)
            if df_inv_disco is not None and not df_inv_disco.empty:
                df_inventario_ajustado = df_inv_disco
        except Exception as exc_inv_d:
            logger.warning(f"No se pudo cargar inventario recepción para {semana_enraizamiento}: {exc_inv_d}")

    if df_inventario_ajustado is not None and not df_inventario_ajustado.empty:
        df_inv_sem = df_inventario_ajustado.copy()
        if 'Semana_Enraizamiento' in df_inv_sem.columns:
            df_match = df_inv_sem[df_inv_sem['Semana_Enraizamiento'].astype(str) == str(semana_enraizamiento)]
            if not df_match.empty:
                df_inv_sem = df_match

        if not df_inv_sem.empty and 'Variedad' in df_inv_sem.columns:
            mapa_inv = {str(r['Variedad']).strip().lower(): r for _, r in df_inv_sem.iterrows()}
            variedades_procesadas = set()

            for lote in lotes_raw:
                v_low = lote['Variedad'].strip().lower()
                if v_low in mapa_inv:
                    r_inv = mapa_inv[v_low]
                    variedades_procesadas.add(v_low)
                    esq_efect_raw = _safe_int(r_inv.get('Esquejes_Efectivos_Clavar', lote['Esquejes']), lote['Esquejes'])
                    cap_cama_lote = int(lote.get('Capacidad_Cama_Bloque') or 5200)
                    esq_efect = modular_esquejes_cama_completa(esq_efect_raw, cap_cama_lote, min_camas=1 if esq_efect_raw >= 2600 else 0)
                    comp = _safe_int(r_inv.get('Compensacion_Volumen', 0))
                    reprog = _safe_int(r_inv.get('Reprogramado_Siguiente_Semana', 0))

                    hubo_cambio = (comp != 0) or (reprog != 0) or (esq_efect != lote['Esquejes'])
                    lote['Esquejes_Originales'] = lote['Esquejes']
                    lote['Esquejes'] = esq_efect
                    lote['Bandejas_112'] = calcular_bandejas_redondeadas(esq_efect)
                    lote['Esquejes_Bandejas'] = lote['Bandejas_112'] * CAVIDADES_POR_BANDEJA
                    lote['Camas_Campo'] = round(esq_efect / 5200.0, 1)
                    lote['Tallos_Esperados'] = int(round(esq_efect * lote['Aprov_PP']))
                    lote['Compensacion_Volumen'] = comp
                    lote['Reprogramado_Siguiente_Semana'] = reprog
                    lote['Estado_Disponibilidad'] = str(r_inv.get('Estado_Disponibilidad', ''))
                    lote['Es_Ajustado_Inventario'] = hubo_cambio
                    lote['Es_Extemporaneo'] = False
                    lote['Observaciones'] = ""
                    
                    if hubo_cambio:
                        es_ajustado = True

            # Incorporar variedades extemporáneas con volumen efectivo > 0
            for v_low, r_inv in mapa_inv.items():
                if v_low not in variedades_procesadas:
                    esq_efect_raw = _safe_int(r_inv.get('Esquejes_Efectivos_Clavar', 0))
                    if esq_efect_raw <= 0:
                        # Si no se calculó previamente, los extemporáneos clavan su total disponible físico
                        esq_efect_raw = _safe_int(r_inv.get('Total_Disponible', 0))
                    esq_efect = modular_esquejes_cama_completa(esq_efect_raw, 5200, min_camas=1 if esq_efect_raw >= 2600 else 0)

                    if esq_efect > 0:
                        v_obj = variedades_db.get(v_low)
                        dp = int(v_obj.dia_pico if (v_obj and v_obj.dia_pico) else 77)
                        di = int(v_obj.dia_inicio if (v_obj and v_obj.dia_inicio) else 70)
                        aprov = float(v_obj.aprov_pp if (v_obj and v_obj.aprov_pp) else 0.806)
                        band = calcular_bandejas_redondeadas(esq_efect)
                        bloque_dest_ext = resolver_bloque_tentativo(sem_siembra, df_bloques_52w=df_bloques_52w, dict_dimensiones=dict_dimensiones)
                        b_code_ext = str(bloque_dest_ext[0] if isinstance(bloque_dest_ext, tuple) else bloque_dest_ext)
                        b_str_ext = f"Bloque {b_code_ext}" if not b_code_ext.startswith("Bloque") else b_code_ext

                        nom_real = str(r_inv.get('Variedad') or (v_obj.nombre if v_obj else v_low.capitalize())).strip()
                        comp_ext = _safe_int(r_inv.get('Compensacion_Volumen', 0))

                        lotes_raw.append({
                            "Flor": str(r_inv.get('Flor') or (v_obj.flor if v_obj else 'Estándar')),
                            "Color": str(r_inv.get('Color') or (v_obj.color if v_obj else 'Mix')),
                            "Variedad": nom_real,
                            "Esquejes_Pedido": 0,
                            "Esquejes_Originales": 0,
                            "Esquejes": esq_efect,
                            "Bandejas_112": band,
                            "Esquejes_Bandejas": band * CAVIDADES_POR_BANDEJA,
                            "Camas_Campo": round(esq_efect / 5200.0, 1),
                            "Bloque_Destino": b_str_ext,
                            "Capacidad_Cama_Bloque": 5200,
                            "M2_Cama_Bloque": 56.71,
                            "Dia_Tentativo": calcular_dia_tentativo_enraizamiento(dp),
                            "Dia_Inicio": di,
                            "Dia_Pico": dp,
                            "Aprov_PP": aprov,
                            "Tallos_Esperados": int(round(esq_efect * aprov)),
                            "Semana_Siembra": sem_siembra,
                            "Semana_Enraizamiento": semana_enraizamiento,
                            "Semana_Cosecha": sem_c_global,
                            "Temporada": temporada_cosecha,
                            "Compensacion_Volumen": comp_ext,
                            "Reprogramado_Siguiente_Semana": 0,
                            "Estado_Disponibilidad": str(r_inv.get('Estado_Disponibilidad', f"🟣 Extemporáneo ({esq_efect:,d} a clavar)")),
                            "Es_Ajustado_Inventario": True,
                            "Es_Extemporaneo": True,
                            "Observaciones": ""
                        })
                        es_ajustado = True

    # Sincronización con Solicitudes y Cancelaciones S&OP Vigentes (Regla Inminente vs Negociable)
    cargas_canceladas = 0
    esquejes_cancelados_total = 0
    try:
        from sqlalchemy import text as _sqlt_canc
        _canc_rows = db.execute(_sqlt_canc(
            "SELECT variedad as Variedad, semana_clavado as Semana_Clavado, semana_cancelacion as Semana_Cancelacion, "
            "semana_siembra as Semana_Siembra, esquejes_a_cancelar as Esquejes_a_Cancelar, severidad_sop as Severidad_SOP, "
            "accion_operativa as Accion_Operativa, motivo_gobernanza as Motivo_Gobernanza, descontar_plano as Descontar_Plano "
            "FROM cancelaciones_sop WHERE estado = 'VIGENTE'"
        )).mappings().all()
        df_canc_vig = pd.DataFrame([dict(r) for r in _canc_rows])
        if not df_canc_vig.empty:
                sem_e_norm = normalizar_codigo_semana(semana_enraizamiento)
                
                df_canc_vig['Var_Norm'] = df_canc_vig['Variedad'].astype(str).str.strip().str.lower()
                df_canc_vig['Sem_Clav_Norm'] = df_canc_vig['Semana_Clavado'].fillna(df_canc_vig.get('Semana_Cancelacion', '')).astype(str).apply(normalizar_codigo_semana)
                df_canc_vig['Sem_Siem_Norm'] = df_canc_vig['Semana_Siembra'].fillna('').astype(str).apply(normalizar_codigo_semana)
                
                for lote in lotes_raw:
                    v_lote = str(lote.get('Variedad', '')).strip().lower()
                    sem_s_lote = normalizar_codigo_semana(lote.get('Semana_Siembra', ''))
                    
                    match_canc = df_canc_vig[
                        (df_canc_vig['Var_Norm'] == v_lote) &
                        ((df_canc_vig['Sem_Clav_Norm'] == sem_e_norm) | (df_canc_vig['Sem_Siem_Norm'] == sem_s_lote))
                    ]
                    
                    if not match_canc.empty:
                        r_canc = match_canc.iloc[0]
                        esq_canc = _safe_int(r_canc.get('Esquejes_a_Cancelar', 0))
                        descontar = bool(r_canc.get('Descontar_Plano', False)) or ("Inminente" in str(r_canc.get('Severidad_SOP', '')))
                        motivo_gob = str(r_canc.get('Motivo_Gobernanza', 'Gobernanza S&OP'))
                        
                        if descontar and esq_canc > 0:
                            # Freno de Mano en Plano Operativo: Descontar de inmediato manteniendo múltiplos de cama completa
                            esq_prev = lote['Esquejes']
                            cap_cama_lote = int(lote.get('Capacidad_Cama_Bloque') or 5200)
                            esq_a_descontar = min(esq_prev, esq_canc)
                            nuevo_esq = modular_esquejes_cama_completa(max(0, esq_prev - esq_a_descontar), cap_cama_lote, min_camas=0)
                            
                            lote['Esquejes_Originales'] = lote.get('Esquejes_Originales', esq_prev)
                            lote['Esquejes'] = nuevo_esq
                            lote['Bandejas_112'] = calcular_bandejas_redondeadas(nuevo_esq)
                            lote['Esquejes_Bandejas'] = lote['Bandejas_112'] * CAVIDADES_POR_BANDEJA
                            lote['Camas_Campo'] = round(nuevo_esq / 5200.0, 1)
                            lote['Tallos_Esperados'] = int(round(nuevo_esq * lote.get('Aprov_PP', 0.82)))
                            lote['Decision_SOP'] = '🛑 Freno S&OP: Cancelación Inminente'
                            lote['Tipo_Maniobra'] = 'Freno Inminente'
                            lote['Motivo_SOP'] = f"Freno Operativo en Plano: -{esq_a_descontar:,} esq descontados. {motivo_gob}"
                            lote['Alerta_Doble_Verif'] = '🛑 Cancelado en Plano'
                            lote['Es_Cancelado_SOP'] = True
                            lote['Esquejes_Cancelados_SOP'] = esq_a_descontar
                            lote['Observaciones'] = f"Freno S&OP (-{esq_a_descontar:,} esq). {motivo_gob}"
                            
                            cargas_canceladas += 1
                            esquejes_cancelados_total += esq_a_descontar
                        else:
                            # Sobrecupo Negociable: Holgura en campo y plan <= 110%. Se mantiene en plano esperando proveedor
                            lote['Decision_SOP'] = '🟡 Sobrecupo Negociable (Espera Proveedor)'
                            lote['Tipo_Maniobra'] = 'Negociable'
                            lote['Motivo_SOP'] = f"Excedente tolerable ({esq_canc:,} esq): Suelo con holgura. Se clava salvo que proveedor confirme cancelación. {motivo_gob}"
                            lote['Es_Cancelado_SOP'] = False
                            lote['Esquejes_Cancelados_SOP'] = 0
                            lote['Observaciones'] = "Sobrecupo negociable (espera confirmación proveedor)"
    except Exception as e:
        logger.error(f"Error sincronizando cancelaciones S&OP en plano de enraizamiento: {e}")

    # Aplicar Motor Autónomo de Nivelación S&OP (Adelanto Fast-Track por Déficit y Desplazamiento por Sobrecupo)
    lotes_raw, resumen_sop = aplicar_nivelacion_autonoma_sop(lotes_raw, plan_comercial_map, harvest_forecast_map)

    # Nivelar distribución a lo largo de la semana (Lunes a Sábado)
    lotes_nivelados = nivelar_distribucion_diaria(lotes_raw)

    # Agrupar esquejes por día definitivo de programación
    dias_orden = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado"]
    esquejes_por_dia = {d: 0 for d in dias_orden}
    for l in lotes_nivelados:
        d_prog = l.get('Dia_Programado', 'Jueves')
        if d_prog in esquejes_por_dia:
            esquejes_por_dia[d_prog] += l['Esquejes']

    # Cálculo de Mano de Obra
    res_mano_obra = calcular_mano_obra_enraizamiento(esquejes_por_dia, config_cuadrilla=config_cuadrilla)

    # Construir DataFrame de Resumen Diario
    resumen_diario_rows = []
    tot_esq_sem = res_mano_obra['total_esquejes']
    
    for d in dias_orden:
        esq_d = esquejes_por_dia[d]
        pct_sem = (esq_d / tot_esq_sem * 100.0) if tot_esq_sem > 0 else 0.0
        resumen_diario_rows.append({
            "Día": d,
            "Jornada (Horas)": HORAS_JORNADA.get(d, 7.5),
            "Esquejes": esq_d,
            "Bandejas (112)": res_mano_obra['bandejas_por_dia'][d],
            "% Semana": round(pct_sem, 1),
            "Horas Requeridas": res_mano_obra['horas_requeridas_por_dia'][d],
            "Operarios Requeridos": res_mano_obra['operarios_requeridos_por_dia'][d],
            "Operarios Asignados": res_mano_obra['total_operarios_fijos'],
            "Balance Operarios": res_mano_obra['balance_operarios_por_dia'][d],
            "Estado": res_mano_obra['estados_por_dia'][d]
        })
    df_resumen_diario = pd.DataFrame(resumen_diario_rows)

    # Proyección Biológica de Cosecha Semanal a partir de este plano
    try:
        curvas_dyn = calcular_curvas_dinamicas(db=db)
    except Exception:
        curvas_dyn = {}

    recs_cosecha = []
    for l in lotes_nivelados:
        v_nom = l['Variedad']
        v_norm = v_nom.lower().strip()
        esq = l['Esquejes']
        sem_s_lote = str(l['Semana_Siembra'])

        if v_nom in curvas_dyn:
            dyn = curvas_dyn[v_nom]
            dp = int(dyn['dia_pico'])
            di = int(dyn['dia_inicio'])
            c_p = [dyn[f'c{i}'] for i in range(1, 16)]
        elif v_norm in variedades_db:
            vo = variedades_db[v_norm]
            dp = int(vo.dia_pico) if vo.dia_pico else 77
            di = int(vo.dia_inicio) if vo.dia_inicio else 70
            c_p = [getattr(vo, f'c{i}') or 0.0 for i in range(1, 16)]
        else:
            dp, di, c_p = 77, 70, [0.806] + [0.0] * 14

        y_s, w_s = int(sem_s_lote[:4]), int(sem_s_lote[4:])
        dt_s = date.fromisocalendar(y_s, w_s, 1)
        for d in range(1, 8):
            dt_test = date.fromisocalendar(y_s, w_s, d)
            if (dt_test + timedelta(days=dp)).isoweekday() == 4:
                dt_s = dt_test
                break

        dt_ini = dt_s + timedelta(days=di)
        for i_dia, pct in enumerate(c_p):
            if pct and pct > 0:
                dt_c = dt_ini + timedelta(days=i_dia)
                sem_c = isocalendar_to_string(dt_c)
                recs_cosecha.append({
                    "Flor": l['Flor'],
                    "Color": l['Color'],
                    "Variedad": v_nom,
                    "Semana_Cosecha": sem_c,
                    "Semana_Cosecha_Label": f"S{sem_c[2:]}",
                    "Tallos": esq * pct
                })

    df_proyeccion_cosecha = pd.DataFrame()
    if recs_cosecha:
        df_rc = pd.DataFrame(recs_cosecha)
        grp_c = df_rc.groupby(['Semana_Cosecha', 'Semana_Cosecha_Label'])['Tallos'].sum().reset_index()
        grp_c['Tallos_Proyectados'] = grp_c['Tallos'].round().astype(int)
        tot_tallos_c = grp_c['Tallos_Proyectados'].sum()
        grp_c['% del Total Lote'] = ((grp_c['Tallos_Proyectados'] / tot_tallos_c) * 100.0).round(1) if tot_tallos_c > 0 else 0.0
        grp_c['Temporada'] = grp_c['Semana_Cosecha'].apply(lambda x: clasificar_temporada_semana(int(x) if str(x).isdigit() else 202704))
        df_proyeccion_cosecha = grp_c.sort_values('Semana_Cosecha')

    # Ordenar lotes detallados por Día de Programación y luego por Variedad
    dia_order_map = {d: i for i, d in enumerate(dias_orden)}
    lotes_nivelados = sorted(
        lotes_nivelados, 
        key=lambda x: (dia_order_map.get(x.get('Dia_Programado', 'Lunes'), 9), str(x.get('Flor', '')), str(x.get('Variedad', '')))
    )
    df_plano_detallado = pd.DataFrame(lotes_nivelados)
    if not df_plano_detallado.empty:
        if 'Es_Extemporaneo' in df_plano_detallado.columns:
            df_plano_detallado['Es_Extemporaneo'] = df_plano_detallado['Es_Extemporaneo'].fillna(False).astype(bool)
        else:
            df_plano_detallado['Es_Extemporaneo'] = False
        if 'Observaciones' in df_plano_detallado.columns:
            df_plano_detallado['Observaciones'] = df_plano_detallado['Observaciones'].fillna("").astype(str)
        else:
            df_plano_detallado['Observaciones'] = ""

    return {
        "semana_enraizamiento": semana_enraizamiento,
        "semana_enraizamiento_label": f"S{semana_enraizamiento[2:]}",
        "semana_siembra": sem_siembra,
        "semana_siembra_label": f"S{sem_siembra[2:]}",
        "semana_cosecha": sem_c_global,
        "semana_cosecha_label": f"S{sem_c_global[2:]}",
        "temporada": temporada_cosecha,
        "df_plano_detallado": df_plano_detallado,
        "df_resumen_diario": df_resumen_diario,
        "df_proyeccion_cosecha": df_proyeccion_cosecha,
        "resumen_mano_obra": res_mano_obra,
        "kpis": {
            "total_esquejes": tot_esq_sem,
            "total_esquejes_pedido": sum(l.get('Esquejes_Pedido', l['Esquejes']) for l in lotes_nivelados),
            "total_esquejes_plan": sum(l.get('Esquejes_Meta_Plan', l['Esquejes']) for l in lotes_nivelados),
            "total_bandejas": res_mano_obra['total_bandejas'],
            "total_camas": round(sum(l['Camas_Campo'] for l in lotes_nivelados), 1),
            "total_camas_plan": round(sum(l.get('Camas_Meta_Plan', l['Camas_Campo']) for l in lotes_nivelados), 1),
            "num_lotes": len(lotes_nivelados),
            "horas_requeridas": res_mano_obra['total_horas_requeridas'],
            "operarios_promedio": res_mano_obra['promedio_operarios_requeridos'],
            "rendimiento_ponderado": res_mano_obra['rendimiento_ponderado'],
            "tallos_esperados": sum(l['Tallos_Esperados'] for l in lotes_nivelados),
            "tallos_plan_meta": sum(l.get('Tallos_Plan_Meta', 0) for l in lotes_nivelados),
            "lotes_sobrecupo_plan": sum(1 for l in lotes_nivelados if "Sobrecupo" in l.get('Estado_Doble_Verif', '')),
            "lotes_deficit_plan": sum(1 for l in lotes_nivelados if "Déficit" in l.get('Estado_Doble_Verif', '')),
            "lotes_en_meta_plan": sum(1 for l in lotes_nivelados if "En Meta" in l.get('Estado_Doble_Verif', '')),
            "lotes_clavado_temprano": sum(1 for l in lotes_nivelados if l.get('Prioridad_Clavado_Temprano', False)),
            "lotes_adelantados_sop": resumen_sop.get('lotes_adelantados_sop', 0),
            "lotes_pospuestos_sop": resumen_sop.get('lotes_pospuestos_sop', 0),
            "lotes_freno_inminente": cargas_canceladas,
            "esquejes_cancelados_inminente": esquejes_cancelados_total,
            "lotes_negociable_sop": resumen_sop.get('lotes_negociable_sop', 0),
            "lotes_estandar_sop": resumen_sop.get('lotes_estandar_sop', len(lotes_nivelados)),
            "tallos_rescatados_deficit": resumen_sop.get('tallos_rescatados_deficit', 0),
            "tallos_descongestionados": resumen_sop.get('tallos_descongestionados', 0),
            "base_capacidad": base_capacidad
        },
        "es_ajustado_inventario": es_ajustado
    }

def generar_pdf_plano_enraizamiento(res_plano: dict) -> bytes:
    """
    Genera un documento PDF profesional en orientación Horizontal (Landscape)
    garantizado en UNA SOLA HOJA con máxima legibilidad y espacio para diligenciamiento:
    - Diseñado para consolidarse 100% en UNA SOLA HOJA física (formato carta horizontal).
    - Escala tipográfica calibrada (7.4 pt a 8.8 pt según cantidad de lotes) para evitar fuentes diminutas.
    - Casilla clara '[       ]' en 'Ejecutado Real' para que el operario anote con esfero.
    - Columna de 'Observaciones en Campo' amplia (208 pt) para registrar novedades.
    - Encabezado, tabla de mano de obra y pie de firmas optimizados milimétricamente.
    """
    from reportlab.lib.pagesizes import letter, landscape
    from reportlab.platypus import (
        SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image
    )
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib import colors
    import io

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=landscape(letter),
        leftMargin=14,
        rightMargin=14,
        topMargin=10,
        bottomMargin=54
    )

    styles = getSampleStyleSheet()
    
    df_det = res_plano.get("df_plano_detallado", pd.DataFrame())
    n_rows = len(df_det)
    
    # Calibración dinámica precisa para garantizar 1 SOLA HOJA sin sacrificar legibilidad
    if n_rows > 26:
        fs = 7.4
        ld = 8.8
        pad = 1.6
    elif n_rows > 20:
        fs = 7.8
        ld = 9.4
        pad = 2.0
    elif n_rows > 15:
        fs = 8.2
        ld = 10.0
        pad = 2.4
    else:
        fs = 8.8
        ld = 10.8
        pad = 3.0

    title_style = ParagraphStyle(
        'DocTitle',
        parent=styles['Heading1'],
        fontName='Helvetica-Bold',
        fontSize=11.0,
        leading=12.5,
        textColor=colors.HexColor('#1b5e20')
    )
    
    subtitle_style = ParagraphStyle(
        'DocSubTitle',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=8.0,
        leading=9.5,
        textColor=colors.HexColor('#333333'),
        alignment=2
    )

    meta_style = ParagraphStyle(
        'MetaStyle',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=7.8,
        leading=9.2,
        textColor=colors.HexColor('#222222')
    )

    meta_style_right = ParagraphStyle(
        'MetaStyleRight',
        parent=meta_style,
        alignment=2
    )

    th_style = ParagraphStyle(
        'THeader',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=fs,
        leading=ld,
        textColor=colors.white,
        alignment=1
    )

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

    tc_box_input = ParagraphStyle(
        'TCellBoxInput',
        parent=tc_style,
        fontName='Helvetica',
        fontSize=fs,
        alignment=1,
        textColor=colors.HexColor('#555555')
    )

    elements = []

    _iso_now = date.today().isocalendar()
    _sem_now = f"{_iso_now[0]}{_iso_now[1]:02d}"
    sem_e = res_plano.get("semana_enraizamiento_label", f"S{_sem_now[2:]}")
    sem_s = res_plano.get("semana_siembra_label", f"S{sumar_semanas_iso(_sem_now, SEMANAS_ENRAIZAMIENTO)[2:]}")
    sem_c = res_plano.get("semana_cosecha_label", f"S{sumar_semanas_iso(_sem_now, 15)[2:]}")
    temp = res_plano.get("temporada", "Regular")
    kpis = res_plano.get("kpis", {})
    mano = res_plano.get("resumen_mano_obra", {})
    tot_esq = kpis.get("total_esquejes", 0)
    tot_band = kpis.get("total_bandejas", 0)
    today_str = date.today().strftime('%d/%m/%Y')

    _logo_path = ""
    try:
        from app.core.config_provider import get_config
        from api.deps import _resolve_logo_path
        _brand = get_config().brand
        _razon_title = (_brand.razon_social or "Empresa S.A.S.").upper()
        _razon_nombre = _brand.razon_social or "Empresa S.A.S."
        _app_label = f"{_brand.app_title} {_brand.app_version}".strip()
        _logo_path = _resolve_logo_path(_brand.logo_path) or ""
    except Exception:
        _razon_title = "EMPRESA S.A.S."
        _razon_nombre = "Empresa S.A.S."
        _app_label = "Planning S&OP Enterprise"

    # 1. Encabezado Institucional Compacto
    if _logo_path and os.path.exists(_logo_path):
        logo_cell = Image(_logo_path, width=28, height=28, kind='proportional')
        header_data = [
            [
                logo_cell,
                Paragraph(f"<b>{_razon_title} — PLANO OPERATIVO DE ENRAIZAMIENTO</b>", title_style),
                Paragraph(f"<b>EMISIÓN OFICIAL S&amp;OP</b> | Fecha: {today_str}", subtitle_style)
            ],
            [
                "",
                Paragraph(
                    f"<b>Semana Enraizamiento:</b> {sem_e} &nbsp;|&nbsp; "
                    f"<b>Siembra (+3 sem):</b> {sem_s} &nbsp;|&nbsp; "
                    f"<b>Cosecha (+11 sem):</b> {sem_c} &nbsp;|&nbsp; "
                    f"<b>Temporada:</b> {temp}",
                    meta_style
                ),
                Paragraph(
                    f"<b>Total Esquejes:</b> {tot_esq:,d} &nbsp;|&nbsp; "
                    f"<b>Bandejas (112):</b> {tot_band:,d}",
                    meta_style_right
                )
            ]
        ]
        t_header = Table(header_data, colWidths=[34, 496, 234])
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
                Paragraph(f"<b>{_razon_title} — PLANO OPERATIVO DE ENRAIZAMIENTO</b>", title_style),
                Paragraph(f"<b>EMISIÓN OFICIAL S&amp;OP</b> | Fecha: {today_str}", subtitle_style)
            ],
            [
                Paragraph(
                    f"<b>Semana Enraizamiento:</b> {sem_e} &nbsp;|&nbsp; "
                    f"<b>Siembra (+3 sem):</b> {sem_s} &nbsp;|&nbsp; "
                    f"<b>Cosecha (+11 sem):</b> {sem_c} &nbsp;|&nbsp; "
                    f"<b>Temporada:</b> {temp}",
                    meta_style
                ),
                Paragraph(
                    f"<b>Total Esquejes:</b> {tot_esq:,d} &nbsp;|&nbsp; "
                    f"<b>Bandejas (112):</b> {tot_band:,d}",
                    meta_style_right
                )
            ]
        ]
        t_header = Table(header_data, colWidths=[530, 234])
        t_header.setStyle(TableStyle([
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 1),
            ('TOPPADDING', (0, 0), (-1, -1), 1),
        ]))
    elements.append(t_header)
    elements.append(Spacer(1, 5))

    # 2. Resumen de Mano de Obra Consolidado por SEMANA (jerarquía slate para distinguir de tabla principal)
    bal = mano.get("balance_semanal_operarios", 0)
    if bal >= 0:
        estado_sem = "<font color='#15803d'><b>CUBIERTA</b></font>"
    elif bal >= -1.0:
        estado_sem = "<font color='#b45309'><b>AJUSTADA</b></font>"
    else:
        estado_sem = f"<font color='#b91c1c'><b>SOBRECARGA (+{abs(bal):.0f} ref.)</b></font>"

    labor_headers = [
        "Semana", "Jornada", "Total Esquejes", "Bandejas 112",
        "Rend. Pond.", "Horas Req.", "Op. Req.", "Cuadrilla", "Balance", "Capacidad"
    ]
    labor_data = [
        [Paragraph(f"<b>{h}</b>", th_style) for h in labor_headers],
        [
            Paragraph(sem_e, tc_center_bold),
            Paragraph(f"{TOTAL_HORAS_SEMANA_ESTANDAR:.1f} h", tc_center),
            Paragraph(f"{tot_esq:,d}", tc_center_bold),
            Paragraph(f"{tot_band:,d}", tc_center),
            Paragraph(f"{kpis.get('rendimiento_ponderado', 2016):,.0f} esq/h", tc_center),
            Paragraph(f"{kpis.get('horas_requeridas', 0):.1f} h", tc_center),
            Paragraph(f"{kpis.get('operarios_promedio', 0):.1f}", tc_center),
            Paragraph(f"{mano.get('total_operarios_fijos', 6)}", tc_center),
            Paragraph(f"{bal:+.1f} op.", tc_center_bold),
            Paragraph(estado_sem, tc_center),
        ]
    ]
    t_labor = Table(labor_data, colWidths=[54, 62, 78, 70, 88, 66, 64, 66, 72, 144])
    t_labor.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1e293b')),
        ('BACKGROUND', (0, 1), (-1, 1), colors.HexColor('#f1f5f9')),
        ('BOX', (0, 0), (-1, -1), 0.6, colors.HexColor('#cbd5e1')),
        ('LINEBELOW', (0, 0), (-1, 0), 0.6, colors.HexColor('#cbd5e1')),
        ('INNERGRID', (0, 1), (-1, 1), 0.4, colors.HexColor('#e2e8f0')),
        ('TOPPADDING', (0, 0), (-1, -1), 2.2),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 2.2),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]))
    elements.append(t_labor)
    elements.append(Spacer(1, 5))

    # 3. Plano Detallado de Enraizamiento con Bloque, Ejecutado Real y Observaciones
    if not df_det.empty:
        det_cols = [
            "Día", "Flor", "Color", "Variedad", "Bloque",
            "Esquejes", "Band.", "Siembra", "Pico", "Ejecutado Real", "Observaciones en Propagación"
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

            esq_val = int(r['Esquejes'])
            ban_val = int(r['Bandejas_112'])
            blk_txt = str(r.get('Bloque_Destino', 'Bloque 01') or 'Bloque 01').replace('Bloque ', 'Blq. ')

            if esq_val == 0:
                est_raw = str(r.get('Estado_Disponibilidad', 'REPROGRAMADO'))
                if 'REPROG' in est_raw.upper():
                    ejec_box = Paragraph("<font color='#b91c1c'><b>REPROG. +1W</b></font>", tc_center)
                else:
                    ejec_box = Paragraph("<font color='#15803d'><b>COMPENSADO</b></font>", tc_center)
            else:
                ejec_box = Paragraph("", tc_box_input)

            var_txt = str(r['Variedad']).strip()
            sem_s_raw = str(r.get('Semana_Siembra', '')).replace('S', '').replace('s', '').strip()
            sem_s_txt = f"S{sem_s_raw[-4:]}" if len(sem_s_raw) >= 4 else (f"S{sem_s_raw}" if sem_s_raw else "-")
            sem_p_raw = str(r.get('Semana_Cosecha', '')).replace('S', '').replace('s', '').strip()
            sem_p_txt = f"S{sem_p_raw[-4:]}" if len(sem_p_raw) >= 4 else (f"S{sem_p_raw}" if sem_p_raw else "-")

            table_data.append([
                Paragraph(f"<b>{dia_txt}</b>", tc_style),
                Paragraph(str(r['Flor']), tc_style),
                Paragraph(str(r['Color']), tc_style),
                Paragraph(f"<b>{var_txt}</b>", tc_bold),
                Paragraph(blk_txt, tc_center),
                Paragraph(f"<b>{esq_val:,d}</b>" if esq_val > 0 else "0", tc_center_bold if esq_val > 0 else tc_center),
                Paragraph(f"{ban_val:,d}", tc_center),
                Paragraph(sem_s_txt, tc_center),
                Paragraph(sem_p_txt, tc_center_bold),
                ejec_box,
                Paragraph("", tc_style),
            ])

        tot_esq_det = int(df_det['Esquejes'].sum())
        tot_ban_det = int(df_det['Bandejas_112'].sum())
        tot_cam_det = int(round(tot_esq_det / 5200.0))
        table_data.append([
            Paragraph("<b>TOTAL GENERAL</b>", tc_bold),
            Paragraph("", tc_center),
            Paragraph("", tc_center),
            Paragraph(f"<b>{len(df_det)} Variedades ({tot_cam_det} camas)</b>", tc_bold),
            Paragraph("-", tc_center),
            Paragraph(f"<b>{tot_esq_det:,d}</b>", tc_center_bold),
            Paragraph(f"<b>{tot_ban_det:,d}</b>", tc_center_bold),
            Paragraph("-", tc_center),
            Paragraph("-", tc_center),
            Paragraph("", tc_center),
            Paragraph("", tc_center),
        ])

        # Ancho total: 764 pt (anchos holgados para evitar saltos de texto a 2 renglones)
        t_det = Table(table_data, colWidths=[56, 46, 62, 128, 46, 52, 40, 46, 46, 74, 168], repeatRows=1)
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
        'NotaAjust',
        parent=meta_style,
        fontName='Helvetica-Oblique',
        fontSize=6.8,
        leading=8.0,
        textColor=colors.HexColor('#334155')
    )
    nota_txt = (
        "<b>* NOTA OPERATIVA:</b> Estándar institucional único de 5,200 esquejes/cama (46 bandejas de 112 cavidades). "
        "Verificar sanidad de material vegetal recibido y condiciones de microclima en banco de propagación."
    )
    elements.append(Paragraph(nota_txt, nota_style))

    def _draw_fixed_footer(c, d):
        c.saveState()
        pw = landscape(letter)[0]
        lm, rm = 14, 14
        # 3 columnas de firmas fijas en la parte inferior
        col_w = 210
        gap = (pw - lm - rm - 3 * col_w) / 2.0
        labels = [
            ("Elaboró", " (Planeación S&OP)"),
            ("Recibió", " (Líder Propagación)"),
            ("Validó", " (Jefatura Producción)"),
        ]
        c.setStrokeColor(colors.HexColor('#64748b'))
        c.setLineWidth(0.6)
        for i, (bold_t, norm_t) in enumerate(labels):
            x0 = lm + i * (col_w + gap)
            x1 = x0 + col_w
            cx = (x0 + x1) / 2.0
            c.line(x0, 34, x1, 34)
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

        # Pie institucional fijo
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

    doc.build(elements, onFirstPage=_draw_fixed_footer, onLaterPages=_draw_fixed_footer)
    return buffer.getvalue()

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
                        except Exception:
                            pass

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

def listar_meses_proyeccion_mo(semana_base: str, horizonte: int = 52) -> tuple[list[dict], list[tuple[str, str, str]]]:
    """Retorna en <1ms los meses disponibles y la lista (sem_i, mes_key, mes_label) sin calcular planos."""
    from datetime import date as _date
    _MESES_ES = ("", "Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic")
    sem_base_norm = normalizar_codigo_semana(semana_base)
    n_sems = max(1, min(int(horizonte or 52), 52))
    meses_disp: list[dict] = []
    vistos: set[str] = set()
    semanas_meta: list[tuple[str, str, str]] = []
    for offset in range(1, n_sems + 1):
        sem_i = normalizar_codigo_semana(sumar_semanas_iso(sem_base_norm, offset))
        try:
            d_lun = _date.fromisocalendar(int(sem_i[:4]), int(sem_i[4:6]), 1)
            mes_key = f"{d_lun.year:04d}-{d_lun.month:02d}"
            mes_label = f"{_MESES_ES[d_lun.month]} {d_lun.year}"
        except Exception:
            mes_key = ""
            mes_label = ""
        semanas_meta.append((sem_i, mes_key, mes_label))
        if mes_key and mes_key not in vistos:
            vistos.add(mes_key)
            meses_disp.append({"key": mes_key, "label": mes_label})
    return meses_disp, semanas_meta

def proyectar_mano_obra_semanal(
    db: Session,
    semana_base: str,
    horizonte: int = 52,
    config_cuadrilla: dict = None,
    meses_filtro: list[str] | None = None,
) -> list[dict]:
    """
    Genera la proyección de mano de obra en totales semanales únicamente para las
    semanas de los meses solicitados en `meses_filtro` (o todas si `meses_filtro` es None).
    """
    _, semanas_meta = listar_meses_proyeccion_mo(semana_base, horizonte)
    filtro_set = {m.strip() for m in (meses_filtro or []) if m.strip()}
    filas = []
    for sem_i, mes_key, mes_label in semanas_meta:
        if meses_filtro is not None and mes_key not in filtro_set:
            continue
        plano_i = generar_plano_enraizamiento_semanal(
            db=db,
            semana_enraizamiento=sem_i,
            config_cuadrilla=config_cuadrilla,
            base_capacidad="std_5200",
        )
        kpis_i = plano_i.get("kpis", {}) if isinstance(plano_i, dict) else {}
        mo_i = plano_i.get("resumen_mano_obra", {}) if isinstance(plano_i, dict) else {}
        tot_esq = int(round(float(kpis_i.get("total_esquejes", 0) or 0)))
        tot_ban = int(round(float(kpis_i.get("total_bandejas", 0) or 0)))
        tot_cam = round(float(kpis_i.get("total_camas", 0) or 0), 1)
        h_req = round(float(mo_i.get("total_horas_requeridas", kpis_i.get("horas_requeridas", 0)) or 0), 1)
        h_disp = round(float(mo_i.get("total_horas_disponibles", kpis_i.get("horas_disponibles", 0)) or 0), 1)
        ops_fijos = int(mo_i.get("total_operarios_fijos", 4) or 4)
        h_std_sem = TOTAL_HORAS_SEMANA_ESTANDAR if TOTAL_HORAS_SEMANA_ESTANDAR > 0 else 42.0
        ops_req = round(h_req / h_std_sem, 1) if h_req > 0 else 0.0
        brecha_ops = round(ops_fijos - ops_req, 1)
        if tot_esq == 0:
            estado = "Sin Demanda"
        elif brecha_ops >= 0:
            estado = "Capacidad Cubierta"
        elif brecha_ops >= -1.5:
            estado = "Ajustado / Refuerzo Leve"
        else:
            estado = "Requiere Refuerzo"
        filas.append({
            "semana": sem_i,
            "semana_label": f"S{sem_i[2:]}" if len(sem_i) >= 6 else sem_i,
            "mes_key": mes_key,
            "mes_label": mes_label,
            "temporada": str(plano_i.get("temporada") or "Regular"),
            "total_esquejes": tot_esq,
            "total_bandejas": tot_ban,
            "total_camas": tot_cam,
            "horas_requeridas": h_req,
            "horas_disponibles": h_disp,
            "operarios_fijos": ops_fijos,
            "operarios_requeridos": ops_req,
            "brecha_operarios": brecha_ops,
            "estado": estado,
        })
    return filas

def generar_pdf_proyeccion_mano_obra(
    semana_base: str,
    meses_labels: list[str],
    filas: list[dict],
    actor_nombre: str = "Planeación S&OP",
    actor_rol: str = "S&OP",
) -> bytes:
    """
    Genera el PDF oficial de Proyección Semanal de Mano de Obra usando la
    plantilla institucional de los planes operativos en UNA SOLA PÁGINA.
    """
    from datetime import datetime as _dt
    from reportlab.lib.pagesizes import letter, landscape
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib import colors
    import io

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=landscape(letter),
        leftMargin=14,
        rightMargin=14,
        topMargin=10,
        bottomMargin=48,
    )
    styles = getSampleStyleSheet()
    n_rows = len(filas)
    if n_rows > 38:
        fs, ld, pad = 6.2, 7.2, 1.0
    elif n_rows > 26:
        fs, ld, pad = 7.0, 8.2, 1.4
    elif n_rows > 16:
        fs, ld, pad = 7.8, 9.2, 2.0
    else:
        fs, ld, pad = 8.6, 10.4, 2.8

    title_style = ParagraphStyle('MoTitle', parent=styles['Heading1'], fontName='Helvetica-Bold', fontSize=11.0, leading=12.5, textColor=colors.HexColor('#1b5e20'))
    subtitle_style = ParagraphStyle('MoSubTitle', parent=styles['Normal'], fontName='Helvetica-Bold', fontSize=8.0, leading=9.5, textColor=colors.HexColor('#333333'), alignment=2)
    meta_style = ParagraphStyle('MoMeta', parent=styles['Normal'], fontName='Helvetica', fontSize=7.8, leading=9.2, textColor=colors.HexColor('#222222'))
    meta_right = ParagraphStyle('MoMetaR', parent=meta_style, alignment=2)
    th_style = ParagraphStyle('MoTH', parent=styles['Normal'], fontName='Helvetica-Bold', fontSize=fs, leading=ld, textColor=colors.white, alignment=1)
    tc_style = ParagraphStyle('MoTC', parent=styles['Normal'], fontName='Helvetica', fontSize=fs, leading=ld, textColor=colors.HexColor('#222222'))
    tc_bold = ParagraphStyle('MoTCB', parent=tc_style, fontName='Helvetica-Bold', textColor=colors.HexColor('#111111'))
    tc_right = ParagraphStyle('MoTCR', parent=tc_style, alignment=2)
    tc_right_bold = ParagraphStyle('MoTCRB', parent=tc_bold, alignment=2)
    tc_center = ParagraphStyle('MoTCC', parent=tc_style, alignment=1)

    _logo_path = ""
    try:
        from app.core.config_provider import get_config
        from api.deps import _resolve_logo_path
        _brand = get_config().brand
        _razon_title = (_brand.razon_social or "Empresa S.A.S.").upper()
        _app_label = f"{_brand.app_title} {_brand.app_version}".strip()
        _logo_path = _resolve_logo_path(_brand.logo_path) or ""
    except Exception:
        _razon_title = "EMPRESA S.A.S."
        _app_label = "TerraPlan S&OP"

    now_str = _dt.now().strftime("%d/%m/%Y %H:%M")
    sem_lbl = f"S{str(semana_base)[2:]}" if len(str(semana_base)) >= 6 else str(semana_base)
    meses_txt = ", ".join(meses_labels) if meses_labels else "Todos los meses"

    tot_esq = sum(int(r.get("total_esquejes") or 0) for r in filas)
    tot_ban = sum(int(r.get("total_bandejas") or 0) for r in filas)
    tot_cam = sum(float(r.get("total_camas") or 0) for r in filas)
    tot_hreq = sum(float(r.get("horas_requeridas") or 0) for r in filas)
    tot_hdisp = sum(float(r.get("horas_disponibles") or 0) for r in filas)
    n_f = max(1, len(filas))
    ops_prom = sum(float(r.get("operarios_requeridos") or 0) for r in filas) / n_f
    brecha_prom = sum(float(r.get("brecha_operarios") or 0) for r in filas) / n_f

    elements = []
    if _logo_path and os.path.exists(_logo_path):
        logo_cell = Image(_logo_path, width=28, height=28, kind='proportional')
        header_data = [
            [logo_cell, Paragraph(f"<b>{_razon_title} — PROYECCIÓN SEMANAL DE MANO DE OBRA</b>", title_style), Paragraph(f"<b>EMISIÓN OFICIAL S&amp;OP</b> | {now_str}", subtitle_style)],
            ["", Paragraph(f"<b>Semana Base:</b> {sem_lbl} &nbsp;|&nbsp; <b>Meses:</b> {meses_txt} &nbsp;|&nbsp; <b>Semanas:</b> {len(filas)}", meta_style), Paragraph(f"<b>Total Esquejes:</b> {tot_esq:,d} &nbsp;|&nbsp; <b>Horas Req.:</b> {tot_hreq:,.1f} h", meta_right)],
        ]
        t_header = Table(header_data, colWidths=[34, 496, 234])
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
            [Paragraph(f"<b>{_razon_title} — PROYECCIÓN SEMANAL DE MANO DE OBRA</b>", title_style), Paragraph(f"<b>EMISIÓN OFICIAL S&amp;OP</b> | {now_str}", subtitle_style)],
            [Paragraph(f"<b>Semana Base:</b> {sem_lbl} &nbsp;|&nbsp; <b>Meses:</b> {meses_txt} &nbsp;|&nbsp; <b>Semanas:</b> {len(filas)}", meta_style), Paragraph(f"<b>Total Esquejes:</b> {tot_esq:,d} &nbsp;|&nbsp; <b>Horas Req.:</b> {tot_hreq:,.1f} h", meta_right)],
        ]
        t_header = Table(header_data, colWidths=[530, 234])
        t_header.setStyle(TableStyle([('VALIGN', (0, 0), (-1, -1), 'MIDDLE'), ('BOTTOMPADDING', (0, 0), (-1, -1), 1), ('TOPPADDING', (0, 0), (-1, -1), 1)]))
    elements.append(t_header)
    elements.append(Spacer(1, 5))

    headers = ["Mes", "Semana", "Temporada", "Esquejes", "Bandejas", "Camas", "Horas Req.", "Horas Disp.", "Ops. Req.", "Cuadrilla", "Brecha", "Estado"]
    table_rows = [[Paragraph(h, th_style) for h in headers]]
    for r in filas:
        br = float(r.get("brecha_operarios") or 0)
        br_txt = f"{'+' if br > 0 else ''}{br:.1f}"
        table_rows.append([
            Paragraph(str(r.get("mes_label") or "-"), tc_style),
            Paragraph(str(r.get("semana_label") or r.get("semana") or "-"), tc_bold),
            Paragraph(str(r.get("temporada") or "-"), tc_style),
            Paragraph(f"{int(r.get('total_esquejes') or 0):,d}", tc_right),
            Paragraph(f"{int(r.get('total_bandejas') or 0):,d}", tc_right),
            Paragraph(f"{float(r.get('total_camas') or 0):,.1f}", tc_right),
            Paragraph(f"{float(r.get('horas_requeridas') or 0):,.1f}", tc_right),
            Paragraph(f"{float(r.get('horas_disponibles') or 0):,.1f}", tc_right),
            Paragraph(f"{float(r.get('operarios_requeridos') or 0):.1f}", tc_right),
            Paragraph(f"{int(r.get('operarios_fijos') or 0)}", tc_right),
            Paragraph(br_txt, tc_right_bold),
            Paragraph(str(r.get("estado") or "-"), tc_center),
        ])
    table_rows.append([
        Paragraph(f"Total ({len(filas)} sem.)", tc_bold),
        Paragraph("-", tc_center),
        Paragraph("-", tc_center),
        Paragraph(f"{tot_esq:,d}", tc_right_bold),
        Paragraph(f"{tot_ban:,d}", tc_right_bold),
        Paragraph(f"{tot_cam:,.1f}", tc_right_bold),
        Paragraph(f"{tot_hreq:,.1f}", tc_right_bold),
        Paragraph(f"{tot_hdisp:,.1f}", tc_right_bold),
        Paragraph(f"{ops_prom:.1f} prom.", tc_right_bold),
        Paragraph("-", tc_center),
        Paragraph(f"{'+' if brecha_prom > 0 else ''}{brecha_prom:.1f} prom.", tc_right_bold),
        Paragraph("", tc_center),
    ])

    col_w = [56, 48, 92, 58, 52, 44, 54, 54, 52, 48, 54, 152]
    t_body = Table(table_rows, colWidths=col_w, repeatRows=1)
    t_body.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1b5e20')),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('GRID', (0, 0), (-1, -1), 0.4, colors.HexColor('#cbd5e1')),
        ('ROWBACKGROUNDS', (0, 1), (-1, -2), [colors.white, colors.HexColor('#f8fafc')]),
        ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor('#ecfdf5')),
        ('LINEABOVE', (0, -1), (-1, -1), 1.2, colors.HexColor('#1b5e20')),
        ('TOPPADDING', (0, 0), (-1, -1), pad),
        ('BOTTOMPADDING', (0, 0), (-1, -1), pad),
        ('LEFTPADDING', (0, 0), (-1, -1), 4),
        ('RIGHTPADDING', (0, 0), (-1, -1), 4),
    ]))
    elements.append(t_body)

    def _draw_footer(canvas, _doc):
        canvas.saveState()
        canvas.setStrokeColor(colors.HexColor('#94a3b8'))
        canvas.setLineWidth(0.6)
        for x0, x1, lbl in [(20, 210, "Elaboró / Planeación S&OP"), (285, 475, "Revisó / Propagación"), (550, 740, "Aprobó / Gerencia")]:
            canvas.line(x0, 26, x1, 26)
            canvas.setFont("Helvetica", 7.2)
            canvas.setFillColor(colors.HexColor('#334155'))
            canvas.drawCentredString((x0 + x1) / 2, 16, lbl)
        canvas.setFont("Helvetica", 6.8)
        canvas.setFillColor(colors.HexColor('#64748b'))
        canvas.drawString(14, 6, f"Trazabilidad SSOT · Generado por: {actor_nombre} ({actor_rol}) · {now_str} · {_app_label}")
        canvas.drawRightString(778, 6, "Página 1 de 1")
        canvas.restoreState()

    doc.build(elements, onFirstPage=_draw_footer, onLaterPages=_draw_footer)
    return buffer.getvalue()

