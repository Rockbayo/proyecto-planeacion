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
    consultar_camas_libres_netas,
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
    UMBRAL_DIFERENCIA_DESPRECIABLE,
    calcular_bandejas_redondeadas,
    calcular_esquejes_efectivos_clavar,
    es_inventario_sin_calcular,
    tope_material_cama_completa,
    total_esquejes_plan_maestro,
    pedido_sin_plan_semana,
    construir_libro_plan_sin_cubrir,
    construir_fenologia_map,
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
from app.services.enraizamiento.mano_obra import calcular_mano_obra_enraizamiento
from app.services.enraizamiento.cierre_policy import (
    obtener_plano_congelado,
    guardar_plano_congelado,
    es_semana_aprobada,
)

# SOP-LOGIC-07a: caché en memoria del "programa supuesto" encadenado por semana.
# El GET NO escribe en BD; la caché se invalida con la firma de datos (inventario/ejecución/pedido/plan).
_CACHE_PROGRAMA_SUPUESTO: dict = {}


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

    modo_norm = str(modo_plan or "").strip().lower()
    if modo_norm in ("aprobado", "max_capacidad") or "normal" in modo_norm:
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

_CICLO_COLA_SEMANAS = 2  # semanas de corte tras la cosecha en que la cama comercial sigue ocupada


def _tramo_ciclo(siembra: str, cosecha: str) -> list:
    """Semanas (YYYYWW) que una partida ocupa en cama comercial: de la siembra a la cosecha más una
    cola de corte. Sirve para validar/descontar camas en TODO el tramo, no solo en la siembra."""
    s = str(siembra).replace('S', '').split('.')[0].strip()
    c = str(cosecha).replace('S', '').split('.')[0].strip()
    if not (s.isdigit() and c.isdigit()):
        return [s] if s.isdigit() else []
    fin = c
    for _ in range(_CICLO_COLA_SEMANAS):
        fin = normalizar_codigo_semana(sumar_semanas_iso(fin, 1))
    out, cur, guard = [], s, 0
    while guard < 120:
        guard += 1
        out.append(cur)
        if cur == fin:
            break
        cur = normalizar_codigo_semana(sumar_semanas_iso(cur, 1))
    return out


def _emitir_sublote(base: dict, cos: str, siembra: str, enraiz: str, esq: int, cap_cama: int,
                    aprov: float, shift: int, decision: str, tipo: str, motivo: str,
                    aviso_s2: bool = False, primero: bool = True) -> dict:
    """SOP-LOGIC-07a: crea un sublote (copia del lote base) para una cosecha/siembra con camas completas.
    Los campos de VOLUMEN de plan/pedido van SOLO en el primer sublote (resto 0) para no duplicar el
    plan ni el pedido al partir una variedad en varios sublotes."""
    s = dict(base)
    if not primero:
        for _k in ('Esquejes_Pedido', 'Esquejes_Meta_Plan', 'Esquejes_Plan_Real', 'Tallos_Plan_Meta',
                   'Camas_Meta_Plan', 'Diferencia_Esquejes_Plan', 'Esquejes_Originales'):
            if _k in s:
                s[_k] = 0
    tallos = int(round(esq * aprov)) if esq > 0 else 0
    s['Semana_Siembra_Original'] = str(base.get('Semana_Siembra', '')).replace('S', '').split('.')[0].strip()
    s['Semana_Cosecha_Original'] = str(base.get('Semana_Cosecha', '')).replace('S', '').split('.')[0].strip()
    s['Semana_Siembra'] = siembra
    s['Semana_Cosecha'] = cos
    s['Semana_Siembra_Efectiva'] = siembra
    s['Semana_Cosecha_Efectiva'] = cos
    s['Semana_Enraizamiento_Efectiva'] = enraiz
    s['Esquejes'] = esq
    s['Tallos_Esperados'] = tallos
    s['Bandejas_112'] = calcular_bandejas_redondeadas(esq)
    s['Esquejes_Bandejas'] = s['Bandejas_112'] * CAVIDADES_POR_BANDEJA
    s['Camas_Campo'] = round(esq / 5200.0, 1)
    if 'Bandejas' in s:
        s['Bandejas'] = calcular_bandejas_redondeadas(esq)
    if 'Camas' in s:
        s['Camas'] = round(esq / 5200.0, 1)
    s['Decision_SOP'] = decision
    s['Tipo_Maniobra'] = tipo
    s['Motivo_SOP'] = motivo
    s['Tallos_Rescatados_Deficit'] = tallos if shift == -1 else 0
    s['Tallos_Descongestionados'] = 0
    s['Es_Cancelado_SOP'] = False
    s['Esquejes_Cancelados_SOP'] = 0  # el sublote está programado, no cancelado
    s['Esquejes_Pendiente_Cama_SOP'] = 0
    s['Requiere_Revision_Camas_SOP'] = False  # bool explícito: evita NaN al armar el DataFrame
    if shift == -1:
        s['Prioridad_Clavado_Temprano'] = True
        s['Dia_Tentativo'] = 'Lunes'
        s['Etiqueta_Prioridad'] = "⚡ Fast-Track Automático (Lunes/Martes)"
    elif shift == +1:
        s['Prioridad_Clavado_Temprano'] = False
        s['Etiqueta_Prioridad'] = "⏳ Desplazamiento Siembra +1 Sem"
    if aviso_s2:
        s['Aviso_Adelanto_S2'] = True
    return s


def _aplicar_libro_con_sublotes(
    lotes: list, plan_comercial_map: dict, libro_plan: dict,
    material_disp_map: dict = None, camas_libres_map: dict = None, inventario_cargado: bool = False,
    ciclo_map: dict = None,
) -> tuple:
    """
    SOP-LOGIC-07a: El LIBRO manda, repartiendo en SUBLOTES por cosecha (c -> c+1 -> c-1), en camas
    completas, cada uno con su siembra/cosecha y su descuento del libro.
    Volumen por variedad = min(plan sin cubrir de la ventana, material disponible real en camas con
    tolerancia 500 [solo si inventario cargado; si no, el pedido], camas libres por semana de siembra).
    Las camas libres son un pool COMPARTIDO entre variedades, consumido por prioridad: c, luego c+1, luego c-1.
    """
    _, factor_max_sop, pct_max_sop = obtener_tolerancia_sobrecupo_sop()
    libro_rem = dict(libro_plan)
    camas_rem = {normalizar_codigo_semana(k): float(v) for k, v in (camas_libres_map or {}).items()}
    material_disp_map = material_disp_map or {}
    ciclo_map = ciclo_map or {}
    # Material disponible real por variedad (esquejes), que el reparto va consumiendo. Sirve para que
    # un lote frenado que vuelve por pedido no programe material inexistente: solo toma lo que quede
    # tras lo que ya tomaron los demás lotes de su misma variedad. Solo aplica con inventario cargado.
    material_rem_var = {str(k).strip().lower(): int(v or 0) for k, v in material_disp_map.items()} if inventario_cargado else {}

    def _footprint(variedad_low: str, siembra_n: str, cos_n: str) -> list:
        """Semanas de cama ocupada por la partida. Usa semanas_ocupadas_por_ciclo (día de inicio +
        duración de corte real + 3 días de preparación, regla firme) si hay ciclo; si no, cae a la
        aproximación siembra..cosecha+cola."""
        ci = ciclo_map.get(variedad_low)
        if ci and str(siembra_n).isdigit() and len(str(siembra_n)) >= 6:
            try:
                from app.services.capacidad_finita_service import semanas_ocupadas_por_ciclo
                dt_s = date.fromisocalendar(int(siembra_n[:4]), int(siembra_n[4:]), 1)
                return [normalizar_codigo_semana(w) for w in
                        semanas_ocupadas_por_ciclo(dt_s, int(ci[0]), int(ci[1]), 3)]
            except Exception:
                pass
        return _tramo_ciclo(siembra_n, cos_n)

    def _n(s):
        return str(s if s is not None else '').replace('S', '').split('.')[0].strip()

    out = []
    infos = []
    tot_sin_plan = tot_adel = tot_posp = tot_revision = 0
    tallos_sin_plan = tallos_resc = tallos_desc = 0.0

    for lote in lotes:
        _dec = str(lote.get('Decision_SOP', ''))
        _frenado = bool(lote.get('Es_Cancelado_SOP')) or any(kw in _dec for kw in ['Inminente', 'Freno', 'Negociable'])
        esq_now = int(round(float(lote.get('Esquejes', 0) or 0)))
        # Pedido original del lote frenado (para presupuestarlo contra el plan sin cubrir).
        pedido_esq = int(round(float(lote.get('Esquejes_Originales', 0) or 0)))
        if pedido_esq <= 0:
            pedido_esq = esq_now + int(round(float(lote.get('Esquejes_Cancelados_SOP', 0) or 0)))
        # Freno/cancelación que dejó el lote en 0 pero con pedido: el libro puede necesitar una parte.
        # Entra al libro con el PEDIDO ORIGINAL como presupuesto; se programa lo que falte del plan y el
        # resto queda como excedente cancelado. Un freno PARCIAL (residual > 0) o un negociable con
        # volumen se respetan tal cual (se mantiene el comportamiento vigente). No revive lotes sin plan.
        es_freno_vacio = _frenado and esq_now <= 0 and pedido_esq > 0
        if _frenado and not es_freno_vacio:
            out.append(lote)
            continue
        v = str(lote.get('Variedad', '')).strip().lower()
        sem_c = _n(lote.get('Semana_Cosecha'))
        sem_s = _n(lote.get('Semana_Siembra'))
        sem_e = _n(lote.get('Semana_Enraizamiento'))
        esq_orig = pedido_esq if es_freno_vacio else esq_now
        tallos = int(lote.get('Tallos_Esperados', 0) or 0)
        if esq_orig <= 0 and tallos <= 0:
            lote.setdefault('Decision_SOP', "🟢 Calendario Estándar")
            lote.setdefault('Tipo_Maniobra', 'Estándar')
            out.append(lote)
            continue
        cap_cama = int(lote.get('Capacidad_Cama_Bloque') or 5200)
        aprov = float(lote.get('Aprov_PP') or 0.806) or 0.806
        # Ventana de cosecha y siembra por shift (0=c, +1, -1).
        ventana = {
            0: (sem_c, sem_s, sem_e),
            +1: (sumar_semanas_iso(sem_c, 1), sumar_semanas_iso(sem_s, 1), sumar_semanas_iso(sem_e, 1)),
            -1: (restar_semanas_iso(sem_c, 1), restar_semanas_iso(sem_s, 1), restar_semanas_iso(sem_e, 1)),
        }
        rem = {sh: max(0.0, float(libro_rem.get((v, _n(ventana[sh][0])), 0.0))) for sh in (0, +1, -1)}
        need_window = rem[0] + rem[+1] + rem[-1]
        plan_window = sum(plan_comercial_map.get((v, _n(ventana[sh][0])), 0) for sh in (0, +1, -1))

        # Presupuesto de esquejes del lote (sube al plan sin cubrir solo con inventario cargado).
        techo_esq = int(math.ceil(need_window / aprov)) if aprov > 0 else 0
        if es_freno_vacio:
            budget_esq = min(techo_esq, pedido_esq)  # pedido original como presupuesto, cap al plan sin cubrir
        elif inventario_cargado:
            disp = int(material_disp_map.get(v, 0) or 0)
            material_esq = (int((disp + UMBRAL_DIFERENCIA_DESPRECIABLE) // cap_cama) * cap_cama) if disp > 0 else 0
            budget_esq = min(techo_esq, material_esq)
        else:
            budget_esq = min(techo_esq, esq_orig)  # sin inventario no se sube por encima del pedido
        infos.append({
            'lote': lote, 'v': v, 'sem_c': sem_c, 'sem_s': sem_s, 'sem_e': sem_e,
            'cap': cap_cama, 'aprov': aprov, 'esq_orig': esq_orig, 'tallos': tallos,
            'ventana': ventana, 'rem': rem, 'need_window': need_window, 'plan_window': plan_window,
            'budget_rem': budget_esq, 'sublotes': [],
            'es_freno_vacio': es_freno_vacio, 'pedido_esq': pedido_esq,
        })

    # Los lotes frenados que vuelven por pedido se reparten DESPUÉS de los vigentes: primero el plan lo
    # cubren los lotes normales y el frenado toma solo lo que quede del plan sin cubrir (orden estable).
    infos.sort(key=lambda i: 1 if i.get('es_freno_vacio') else 0)

    # Reparto global por prioridad: primero c (shift 0), luego c+1, luego c-1. Camas compartidas.
    for sh in (0, +1, -1):
        for info in infos:
            if info['budget_rem'] <= 0:
                continue
            cos, siembra, enraiz = info['ventana'][sh]
            cos_n, siembra_n = _n(cos), _n(siembra)
            need_tll = max(0.0, float(libro_rem.get((info['v'], cos_n), 0.0)))
            if need_tll <= 0:
                continue
            aprov = info['aprov']; cap = info['cap']
            need_esq = int(math.ceil(need_tll / aprov)) if aprov > 0 else 0
            want_esq = min(need_esq, info['budget_rem'])
            # Lote frenado que vuelve por pedido: con inventario cargado respeta además el material real
            # que queda de su variedad (en camas completas con tolerancia). Sin stock -> no programa.
            if info.get('es_freno_vacio') and inventario_cargado:
                disp_rem = int(material_rem_var.get(info['v'], 0))
                mat_esq = (int((disp_rem + UMBRAL_DIFERENCIA_DESPRECIABLE) // cap) * cap) if disp_rem > 0 else 0
                want_esq = min(want_esq, mat_esq)
                if want_esq <= 0:
                    continue
            want_camas = want_esq / float(cap)
            # Camas completas por necesidad+material (resto >= media cama -> una cama más).
            camas_asig = int(want_camas + 1e-9)
            if (want_camas - camas_asig) >= 0.5:
                camas_asig += 1
            if camas_asig <= 0:
                continue
            # Camas libres NETAS: pool COMPARTIDO por semana (prioridad c, c+1, c-1). BLOQUEANTE y por
            # TRAMO: una siembra ocupa su cama desde la siembra hasta liberar la cosecha, así que se
            # valida contra el MÍNIMO de camas libres de todas las semanas del ciclo y se descuenta en
            # todas ellas (igual que el freno físico de calcular_ocupacion_semanal_52w).
            freno_camas = False
            tramo = _footprint(info['v'], siembra_n, cos_n)
            libres_tramo = [camas_rem[w] for w in tramo if w in camas_rem]
            if libres_tramo:
                libres_disp = max(0, int(min(libres_tramo) + 1e-9))
                if camas_asig > libres_disp:
                    freno_camas = True
                    info['freno_camas_sop'] = True
                    camas_asig = libres_disp
                if camas_asig <= 0:
                    # Sin cama libre en algún punto del ciclo: que lo intente otro shift.
                    continue
            esq_asig = camas_asig * cap
            tll_asig = int(round(esq_asig * aprov))
            for w in tramo:
                if w in camas_rem:
                    camas_rem[w] -= camas_asig
            libro_rem[(info['v'], cos_n)] = max(0.0, need_tll - min(need_tll, tll_asig))
            info['budget_rem'] -= esq_asig
            if inventario_cargado:  # descuenta el material consumido para los lotes de la misma variedad
                material_rem_var[info['v']] = max(0, int(material_rem_var.get(info['v'], 0)) - esq_asig)
            if sh == +1:
                dec, tipo = "⏳ Pospuesto Automático (Buffer Frío +1 sem)", 'Pospuesto'
                mot = f"Plan sin cubrir en S{cos_n[-2:]} (+1 sem): {tll_asig:,} tll ({esq_asig:,} esq)"
                tot_posp += 1
            elif sh == -1:
                dec, tipo = "⚡ Adelantado Automático (Fast-Track)", 'Adelanto'
                mot = f"Déficit en S{cos_n[-2:]} (-1 sem): clavado inmediato cubre {tll_asig:,} tll"
                tot_adel += 1
                tallos_resc += tll_asig
                # Aviso si el Lunes (inicio) de la semana de enraizamiento adelantada ya pasó:
                # ese clavado no se puede ejecutar como "inmediato" y hay que reprogramarlo.
                try:
                    _en = _n(enraiz)
                    if _en.isdigit() and len(_en) >= 6:
                        _lunes = date.fromisocalendar(int(_en[:4]), int(_en[4:]), 1)
                        if _lunes < date.today():
                            mot += f" · ⚠ el Lunes de S{_en[-2:]} ya pasó: reprogramar el clavado"
                except Exception:
                    pass
            else:
                crecio = esq_asig > info['esq_orig']
                dec = "🟢 Ampliado a plan sin cubrir" if crecio else "🟢 Calendario Estándar"
                tipo = 'Ampliación Plan' if crecio else 'Estándar'
                mot = f"Cubre plan de S{cos_n[-2:]}: {tll_asig:,} tll ({esq_asig:,} esq)"
            if freno_camas:
                mot += f" · ⚠ limitado a {camas_asig} cama(s) libre(s) en la semana de siembra"
            _sub = _emitir_sublote(info['lote'], cos_n, siembra_n, _n(enraiz), esq_asig,
                                   cap, aprov, sh, dec, tipo, mot,
                                   primero=(len(info['sublotes']) == 0))
            if freno_camas:
                _sub['Freno_Camas_SOP'] = True
            info['sublotes'].append(_sub)

    # Emitir resultados: sublotes o cancelación con motivo real.
    for info in infos:
        if info['sublotes']:
            out.extend(info['sublotes'])
            if info.get('es_freno_vacio'):
                # Lo que el plan NO pedía queda como EXCEDENTE cancelado (no se clava), con su motivo.
                prog_esq = sum(int(s.get('Esquejes', 0) or 0) for s in info['sublotes'])
                exc = max(0, int(info['pedido_esq']) - prog_esq)
                if exc > 0:
                    _exc = dict(info['lote'])
                    _exc['Esquejes'] = 0
                    _exc['Tallos_Esperados'] = 0
                    for _k in ('Esquejes_Bandejas', 'Bandejas_112', 'Bandejas', 'Camas_Campo', 'Camas',
                               'Esquejes_Pedido', 'Esquejes_Meta_Plan', 'Esquejes_Plan_Real'):
                        if _k in _exc:
                            _exc[_k] = 0
                    _exc['Es_Cancelado_SOP'] = True
                    _exc['Esquejes_Cancelados_SOP'] = exc
                    _exc['Esquejes_Pendiente_Cama_SOP'] = 0
                    _exc['Requiere_Revision_Camas_SOP'] = False
                    _exc['Decision_SOP'] = '🛑 Freno S&OP: Cancelación Inminente'
                    _exc['Tipo_Maniobra'] = 'Freno Inminente'
                    _exc['Motivo_SOP'] = (
                        f"Freno S&OP: se programan {prog_esq:,} esq que pedía el plan sin cubrir; "
                        f"excedente cancelado {exc:,} esq"
                    )
                    _exc['Observaciones'] = _exc['Motivo_SOP']
                    out.append(_exc)
            continue
        lote = info['lote']
        if info.get('es_freno_vacio'):
            # No había plan por cubrir en la ventana: el freno se respeta tal cual (no se revive).
            out.append(lote)
            continue
        esq_cancelado = info['esq_orig']
        lote['Semana_Siembra_Original'] = info['sem_s']
        lote['Semana_Cosecha_Original'] = info['sem_c']
        lote['Tallos_Esperados'] = 0
        for _k in ('Esquejes', 'Esquejes_Bandejas', 'Bandejas_112', 'Bandejas', 'Camas_Campo', 'Camas'):
            if _k in lote:
                lote[_k] = 0
        lote['Es_Cancelado_SOP'] = True
        lote['Esquejes_Cancelados_SOP'] = esq_cancelado
        if info['plan_window'] <= 0:
            lote['Decision_SOP'] = '🛑 Sin plan de producción en ventana'
            lote['Tipo_Maniobra'] = 'Sin Plan'
            lote['Motivo_SOP'] = f"Sin plan de producción en la ventana de S{info['sem_c'][-2:]} (extemporáneo al plan)"
        elif info['need_window'] <= 0:
            lote['Decision_SOP'] = '🛑 Plan ya cubierto (pedido/ejecución)'
            lote['Tipo_Maniobra'] = 'Ya Cubierto'
            lote['Motivo_SOP'] = f"Plan de la ventana de S{info['sem_c'][-2:]} ya cubierto por ejecución y pedidos firmes"
        elif info.get('freno_camas_sop'):
            # Había plan por cubrir y material, pero no cupo ninguna cama en toda la ventana:
            # NO se cancela en silencio, se marca para REVISIÓN manual. Queda con 0 en el programa
            # (Esquejes/Tallos/camas/bandejas ya en 0 por el bloque de arriba) para no inflar plano,
            # KPI, PDF, ejecución ni cadena; la cantidad pendiente va en un campo aparte.
            mat_cargado = bool(inventario_cargado and int(material_disp_map.get(info['v'], 0) or 0) > 0)
            lote['Es_Cancelado_SOP'] = False
            lote['Tallos_Esperados'] = 0
            lote['Esquejes'] = 0
            lote['Esquejes_Cancelados_SOP'] = 0
            lote['Esquejes_Pendiente_Cama_SOP'] = esq_cancelado
            lote['Decision_SOP'] = '🟠 Revisión: sin cama libre en el ciclo'
            lote['Tipo_Maniobra'] = 'Revisión Camas'
            lote['Requiere_Revision_Camas_SOP'] = True
            _txt_mat = ("con material disponible" if mat_cargado
                        else "con material aún por recibir")
            lote['Motivo_SOP'] = (
                f"Plan sin cubrir en S{info['sem_c'][-2:]} {_txt_mat}, "
                f"pero sin camas libres en alguna semana del ciclo (siembra S{info['sem_s'][-2:]}±1 "
                f"hasta la cosecha): pendiente {esq_cancelado:,} esq por espacio (revisar)"
            )
            lote['Observaciones'] = lote['Motivo_SOP']
            tot_revision += 1
            out.append(lote)
            continue
        else:
            lote['Decision_SOP'] = '🛑 Sin cama/material para el plan'
            lote['Tipo_Maniobra'] = 'Sin Cama'
            lote['Motivo_SOP'] = f"Plan sin cubrir en S{info['sem_c'][-2:]} sin camas libres o material suficiente"
        lote['Observaciones'] = lote['Motivo_SOP']
        tot_sin_plan += 1
        tallos_sin_plan += max(0, info['tallos'])
        out.append(lote)

    c_inm = sum(1 for l in out if 'Inminente' in str(l.get('Decision_SOP', '')) or 'Freno' in str(l.get('Decision_SOP', '')))
    c_neg = sum(1 for l in out if 'Negociable' in str(l.get('Decision_SOP', '')))
    summary = {
        'lotes_adelantados_sop': tot_adel,
        'lotes_pospuestos_sop': tot_posp,
        'lotes_freno_inminente_sop': c_inm,
        'lotes_negociable_sop': c_neg,
        'lotes_estandar_sop': max(0, len(out) - tot_adel - tot_posp - c_inm - c_neg - tot_sin_plan),
        'tallos_rescatados_deficit': int(round(tallos_resc)),
        'tallos_descongestionados': int(round(tallos_desc)),
        'lotes_sin_plan_ventana_sop': tot_sin_plan,
        'tallos_sin_plan_ventana_sop': int(round(tallos_sin_plan)),
        'lotes_revision_camas_sop': tot_revision,
    }
    return out, summary


def aplicar_nivelacion_autonoma_sop(
    lotes: list[dict],
    plan_comercial_map: dict,
    harvest_forecast_map: dict,
    libro_plan: dict = None,
    material_disp_map: dict = None,
    camas_libres_map: dict = None,
    inventario_cargado: bool = False,
    ciclo_map: dict = None,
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

    SOP-LOGIC-07a: si hay libro de plan sin cubrir, manda el reparto en sublotes (c -> c+1 -> c-1)
    con tope de material y camas libres; si no, se usa el motor clásico (techo por pronóstico).
    """
    if libro_plan:
        return _aplicar_libro_con_sublotes(
            lotes, plan_comercial_map, libro_plan,
            material_disp_map=material_disp_map, camas_libres_map=camas_libres_map,
            inventario_cargado=inventario_cargado, ciclo_map=ciclo_map,
        )
    h_map = dict(harvest_forecast_map)
    libro_rem = None  # motor clásico (sin libro)
    tot_sin_plan = 0
    tallos_sin_plan = 0.0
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
        'tallos_descongestionados': int(round(tallos_desc)),
        'lotes_sin_plan_ventana_sop': tot_sin_plan,
        'tallos_sin_plan_ventana_sop': int(round(tallos_sin_plan)),
    }
    return lotes, summary


def _firma_datos_cadena(db, base_capacidad: str = ""):
    """
    Firma para invalidar la caché de la cadena. Es un HASH DE CONTENIDO POR FILA de todo lo que la
    cadena lee (pedido, plan aprobado, ejecución, inventario con bajas_descartes, cierre y plano
    congelado), más sede y base_capacidad. Así invalida la caché no solo al agregar/quitar filas o
    cambiar un total, sino también al MOVER una cantidad entre variedades o semanas (mismo total) y
    al tocar bajas_descartes o la configuración.

    Devuelve None si no se puede calcular: el llamador NO debe cachear en ese caso (nunca una llave
    de error compartida que mezcle escenarios distintos).
    """
    import hashlib
    from sqlalchemy import func
    from app.models.models import (
        PedidoConsolidado, PlanAprobado, InventarioEsquejes, CierreEnraizamiento,
        PlanoEnraizamientoCongelado,
    )
    from app.core.database import db_sede_key
    try:
        h = hashlib.sha1()
        sede = db_sede_key(db)
        h.update(f"sede={sede}|cap={base_capacidad}\n".encode())

        def _feed(tag, rows):
            h.update(f"#{tag}\n".encode())
            for r in rows:
                h.update(("|".join("" if c is None else str(c) for c in r) + "\n").encode())

        _feed("pe", db.query(
            PedidoConsolidado.semana_pedido, PedidoConsolidado.variedad, PedidoConsolidado.esquejes
        ).order_by(PedidoConsolidado.semana_pedido, PedidoConsolidado.variedad).all())
        _feed("pl", db.query(
            PlanAprobado.semana, PlanAprobado.variedad, PlanAprobado.tallos_producir
        ).order_by(PlanAprobado.semana, PlanAprobado.variedad).all())
        _feed("ej", db.query(
            EjecucionEnraizamiento.semana_enraizamiento, EjecucionEnraizamiento.variedad,
            EjecucionEnraizamiento.esquejes_reales, EjecucionEnraizamiento.esquejes_programados
        ).order_by(EjecucionEnraizamiento.semana_enraizamiento, EjecucionEnraizamiento.variedad).all())
        _feed("in", db.query(
            InventarioEsquejes.semana_enraizamiento, InventarioEsquejes.variedad,
            InventarioEsquejes.stock_cuarto_frio, InventarioEsquejes.esquejes_recepcion,
            InventarioEsquejes.bajas_descartes
        ).order_by(InventarioEsquejes.semana_enraizamiento, InventarioEsquejes.variedad).all())
        _feed("ci", db.query(
            CierreEnraizamiento.semana_enraizamiento, CierreEnraizamiento.variedad,
            CierreEnraizamiento.stock_cuarto_frio, CierreEnraizamiento.esquejes_recepcion,
            CierreEnraizamiento.bajas_descartes
        ).order_by(CierreEnraizamiento.semana_enraizamiento, CierreEnraizamiento.variedad).all())
        _feed("cong", db.query(
            PlanoEnraizamientoCongelado.semana_enraizamiento,
            PlanoEnraizamientoCongelado.fecha_congelado,
        ).order_by(PlanoEnraizamientoCongelado.semana_enraizamiento).all())
        # Siembras vivas y eventos de capacidad: ambos alteran las camas libres, así que deben
        # invalidar la caché (cargar una siembra o crear/editar un evento cambia el escenario).
        try:
            from app.models.models import Siembra
            _feed("viv", db.query(
                Siembra.variedad_id, Siembra.fecha_siembra, Siembra.plantas_sembradas, Siembra.estado
            ).order_by(Siembra.id).all())
        except Exception:
            pass
        try:
            from app.models.config_models import EventoCapacidadSede
            _feed("evcap", db.query(
                EventoCapacidadSede.sede_codigo, EventoCapacidadSede.semana_inicio,
                EventoCapacidadSede.tipo_evento, EventoCapacidadSede.delta_camas,
                EventoCapacidadSede.delta_area_m2, EventoCapacidadSede.activo,
            ).order_by(EventoCapacidadSede.id).all())
        except Exception:
            pass
        return h.hexdigest()
    except Exception as e:
        logger.warning(f"SOP-LOGIC-07a: no se pudo firmar la cadena (sin caché): {e}")
        return None


def _flag_true(x) -> bool:
    """True solo si el valor es verdadero de verdad. NaN/None/'' -> False (bool(NaN) sería True)."""
    if x is None:
        return False
    if isinstance(x, float) and math.isnan(x):
        return False
    if isinstance(x, str):
        return x.strip().lower() in ('true', '1', 'si', 'sí')
    return bool(x)


def _programa_de_plano(plano_result) -> dict:
    """Extrae {(variedad, cosecha_efectiva): tallos} del PROGRAMA de un plano (no del pedido)."""
    out: dict = {}
    df = (plano_result or {}).get('df_plano_detallado')
    if df is None or getattr(df, 'empty', True):
        return out
    for _, r in df.iterrows():
        v = str(r.get('Variedad', '')).strip().lower()
        cos = str(r.get('Semana_Cosecha_Efectiva') or r.get('Semana_Cosecha') or '').replace('S', '').split('.')[0].strip()
        t = int(r.get('Tallos_Esperados') or 0)
        if v and cos and t > 0:
            out[(v, cos)] = out.get((v, cos), 0.0) + t
    return out


def _camas_siembra_de_plano(plano_result) -> dict:
    """Extrae {(semana_siembra, variedad): camas} del PROGRAMA de un plano (no del pedido).

    Sirve para sustituir el pedido por el programa supuesto en la ocupación de camas de las
    semanas intermedias de la cadena. Las camas se derivan de Esquejes/capacidad de cada partida.
    """
    out: dict = {}
    df = (plano_result or {}).get('df_plano_detallado')
    if df is None or getattr(df, 'empty', True):
        return out
    for _, r in df.iterrows():
        # OJO: bool(NaN) == True. En un DataFrame, una columna booleana presente queda en NaN para
        # las filas que no la fijaron; hay que normalizar para no descartar los lotes normales.
        if _flag_true(r.get('Es_Cancelado_SOP')) or _flag_true(r.get('Requiere_Revision_Camas_SOP')):
            continue
        v = str(r.get('Variedad', '')).strip().lower()
        sie = str(r.get('Semana_Siembra_Efectiva') or r.get('Semana_Siembra') or '').replace('S', '').split('.')[0].strip()
        esq = float(r.get('Esquejes') or 0)
        cap = float(r.get('Capacidad_Cama_Bloque') or 5200) or 5200.0
        if v and sie and esq > 0:
            out[(sie, v)] = out.get((sie, v), 0.0) + (esq / cap)
    return out


def _camas_clavado_real_por_siembra(db, semana_enraizamiento) -> dict:
    """{(semana_siembra_proyectada, variedad): camas} de lo REALMENTE clavado en una semana de
    enraizamiento ya ejecutada. Usa camas_reales si vienen, si no esquejes_reales/capacidad."""
    from sqlalchemy import func
    out: dict = {}
    se = normalizar_codigo_semana(semana_enraizamiento)
    try:
        rows = (
            db.query(
                EjecucionEnraizamiento.semana_siembra_proyectada,
                EjecucionEnraizamiento.variedad,
                func.coalesce(func.sum(EjecucionEnraizamiento.camas_reales), 0.0),
                func.coalesce(func.sum(EjecucionEnraizamiento.esquejes_reales), 0),
            )
            .filter(EjecucionEnraizamiento.semana_enraizamiento == se)
            .group_by(EjecucionEnraizamiento.semana_siembra_proyectada, EjecucionEnraizamiento.variedad)
            .all()
        )
    except Exception:
        rows = []
    for sie, var, cam_r, esq_r in rows:
        sien = str(sie or '').replace('S', '').split('.')[0].strip()
        v = str(var or '').strip().lower()
        camas = float(cam_r or 0.0)
        if camas <= 0 and int(esq_r or 0) > 0:
            camas = float(esq_r) / float(ESQUEJES_POR_CAMA_ESTANDAR)
        if sien and v and camas > 0:
            out[(sien, v)] = out.get((sien, v), 0.0) + camas
    return out


def construir_programa_supuesto_cadena(
    db, semana_plan, archivo_pedido="PedidoConsolidado_master.xlsx", base_capacidad="std_5200"
) -> tuple:
    """
    SOP-LOGIC-07a (cadena): programa SUPUESTO acumulado de las semanas entre la última ejecutada y
    la planificada que NO tienen ejecución cargada. Cada semana aporta su PROGRAMA (no el pedido):
    plano congelado si existe, o el plano calculado encadenado (usando el supuesto de las anteriores).
    Se calcula una sola vez por semana y se cachea (invalidación por firma de datos). El GET no escribe.
    """
    firma = _firma_datos_cadena(db, base_capacidad=base_capacidad)
    if firma is None:
        # Sin firma confiable: NO cachear (caché local efímera, no compartida entre escenarios).
        cache = {}
    else:
        if firma not in _CACHE_PROGRAMA_SUPUESTO:
            _CACHE_PROGRAMA_SUPUESTO.clear()
            _CACHE_PROGRAMA_SUPUESTO[firma] = {}
        cache = _CACHE_PROGRAMA_SUPUESTO[firma]

    plan_norm = normalizar_codigo_semana(semana_plan)
    if not plan_norm.isdigit():
        return {}, {"semanas": [], "firma": firma}
    plan_ref = int(plan_norm)

    from sqlalchemy import func
    reales: dict = {}
    for se, s in (
        db.query(EjecucionEnraizamiento.semana_enraizamiento,
                 func.coalesce(func.sum(EjecucionEnraizamiento.esquejes_reales), 0))
        .group_by(EjecucionEnraizamiento.semana_enraizamiento).all()
    ):
        sn = str(se).replace('S', '').split('.')[0].strip()
        if sn.isdigit():
            reales[sn] = int(s or 0)
    ejecutadas = sorted((s for s, v in reales.items() if v > 0), key=lambda x: int(x))
    if not ejecutadas:
        return {}, {"semanas": [], "firma": firma}

    acc: dict = {}
    acc_camas: dict = {}          # {(semana_siembra, variedad): camas} reales u supuestas de la cadena
    enraiz_excluir = set()         # semanas de ENRAIZAMIENTO de la cadena (su pedido se excluye en ocupación)
    computadas = []

    # Semilla: lo REALMENTE clavado en TODAS las semanas ya ejecutadas (incl. la última, p.ej. S202652,
    # que el loop no recorre), cuya siembra proyectada AÚN NO ESTÁ EN SIEMBRAS VIVAS. El corte es la
    # última semana cargada en vivas (NO date.today()): una siembra con semana > corte todavía no se
    # cargó como viva —aunque su fecha ya haya pasado— y debe seguir ocupando cama por lo clavado;
    # cuando se cargue en vivas, deja de sumarse aparte (no se duplica). Misma función que la ocupación.
    from app.services.ocupacion_service import semana_corte_siembras_vivas
    _sem_corte_vivas = semana_corte_siembras_vivas(db)
    def _siembra_futura(sien: str) -> bool:
        s = normalizar_codigo_semana(str(sien))
        return bool(s) and s > _sem_corte_vivas  # 'YYYYWW' por texto es cronológico
    for _we in ejecutadas:
        for (sien, v), cam in _camas_clavado_real_por_siembra(db, _we).items():
            if _siembra_futura(sien):
                acc_camas[(sien, v)] = acc_camas.get((sien, v), 0.0) + cam

    # Iterar por semanas ISO reales (maneja el cruce de año: tras 202653 viene 202701).
    se = normalizar_codigo_semana(sumar_semanas_iso(str(ejecutadas[-1]), 1))
    guard = 0
    while se and se != plan_norm and guard < 120:
        guard += 1
        enraiz_excluir.add(se)  # su pedido se sustituye (por clavado real o por programa supuesto)
        if reales.get(se, 0) > 0:
            # Semana YA ejecutada dentro del tramo: ocupa por lo REALMENTE clavado (siembra futura).
            for (sien, v), cam in _camas_clavado_real_por_siembra(db, se).items():
                if _siembra_futura(sien):
                    acc_camas[(sien, v)] = acc_camas.get((sien, v), 0.0) + cam
            se = normalizar_codigo_semana(sumar_semanas_iso(se, 1))
            continue
        if es_semana_aprobada(se, None, db):
            # Aprobada (no ejecutada aún): ocupa por el PROGRAMA de su plano congelado.
            cong_ap = obtener_plano_congelado(se, db)
            if cong_ap is not None:
                for ksie, cam in _camas_siembra_de_plano(cong_ap).items():
                    acc_camas[ksie] = acc_camas.get(ksie, 0.0) + cam
            se = normalizar_codigo_semana(sumar_semanas_iso(se, 1))
            continue
        if se in cache:
            prog, camas_sie = cache[se]['prog'], cache[se]['camas']
            computadas.append((se, 'cache'))
        else:
            cong = obtener_plano_congelado(se, db)
            if cong is not None:
                prog = _programa_de_plano(cong)
                camas_sie = _camas_siembra_de_plano(cong)
                computadas.append((se, 'congelado'))
            else:
                res = generar_plano_enraizamiento_semanal(
                    db, se, archivo_pedido=archivo_pedido, base_capacidad=base_capacidad,
                    _programa_supuesto_cadena=dict(acc),
                    _camas_cadena_acc=dict(acc_camas),
                    _enraiz_excluir_acc=set(enraiz_excluir),
                    _aplicar_horizonte=False,
                )
                prog = _programa_de_plano(res)
                camas_sie = _camas_siembra_de_plano(res)
                computadas.append((se, 'calculado'))
            cache[se] = {'prog': prog, 'camas': camas_sie}
        for k, val in prog.items():
            acc[k] = acc.get(k, 0.0) + val
        for ksie, cam in camas_sie.items():
            acc_camas[ksie] = acc_camas.get(ksie, 0.0) + cam
        se = normalizar_codigo_semana(sumar_semanas_iso(se, 1))
    return acc, {"semanas": computadas, "firma": firma,
                 "enraiz_excluir": sorted(enraiz_excluir),
                 "camas_siembra": acc_camas}


def generar_plano_enraizamiento_semanal(
    db: Session, 
    semana_enraizamiento: str, 
    archivo_pedido: str = "PedidoConsolidado_master.xlsx",
    config_cuadrilla: dict = None,
    modo_plan: str = "aprobado",
    factor_expansion: float = 1.0,
    correr_variedades: bool = True,
    base_capacidad: str = "std_5200",
    df_inventario_ajustado: pd.DataFrame = None,
    _programa_supuesto_cadena: dict = None,
    _camas_cadena_acc: dict = None,
    _enraiz_excluir_acc: set = None,
    _aplicar_horizonte: bool = True,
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

    modo_norm = str(modo_plan or "").strip().lower()
    if modo_norm in ("aprobado", "max_capacidad") or "normal" in modo_norm:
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
        # ENR-SALDO-01: plan REAL de produccion de la semana, SIN respaldo del pedido.
        # Si el plan_aprobado da 0 o no tiene fila esa semana, no hay plan (0): el pedido
        # sin plan se reporta aparte, no se cuenta como "plan de la semana".
        esq_plan_real = int(round(tallos_plan_meta / aprov_pp)) if (aprov_pp > 0 and tallos_plan_meta > 0) else 0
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
            "Esquejes_Plan_Real": esq_plan_real,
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
                    comp = _safe_int(r_inv.get('Compensacion_Volumen', 0))
                    reprog = _safe_int(r_inv.get('Reprogramado_Siguiente_Semana', 0))
                    cap_cama_lote = int(lote.get('Capacidad_Cama_Bloque') or 5200)
                    # ENR-SALDO-01: distinguir "inventario sin calcular" de un "0 decidido".
                    # Si el inventario se cargo (disponible > 0) pero nunca se proceso
                    # (requeridos=0 y efectivos=0) y la semana NO esta aprobada ni tiene
                    # decision de compensacion/reprogramacion, los requeridos se toman del
                    # lote del plan y los efectivos se calculan con la regla estandar.
                    # Un 0 decidido (semana aprobada, freno, reprog o compensacion) se respeta.
                    req_inv = _safe_int(r_inv.get('Esquejes_Requeridos', 0))
                    efec_inv = _safe_int(r_inv.get('Esquejes_Efectivos_Clavar', 0))
                    disp_inv = _safe_int(r_inv.get('Total_Disponible', 0))
                    aprob_inv = 'aprobado' in str(r_inv.get('Estado_Aprobacion', '')).lower()
                    plan_req_lote = _safe_int(lote.get('Esquejes', 0))
                    sin_calcular = es_inventario_sin_calcular(
                        req_inv, efec_inv, disp_inv, plan_req_lote, comp, reprog, aprob_inv
                    )
                    if sin_calcular:
                        esq_calc = calcular_esquejes_efectivos_clavar({
                            'Esquejes_Requeridos': plan_req_lote,
                            'Compensacion_Volumen': comp,
                            'Reprogramado_Siguiente_Semana': reprog,
                            'Total_Disponible': disp_inv,
                        })
                        # Cama completa SIEMPRE (multiplo de la capacidad de cama). El tope por
                        # material usa la MISMA tolerancia despreciable de la regla existente
                        # (UMBRAL_DIFERENCIA_DESPRECIABLE, hoy 500): si falta <= ese umbral para
                        # completar la ultima cama, se programa igual (como ya hace la semana
                        # aprobada). El faltante queda visible en Diferencia_Saldo.
                        esq_efect = modular_esquejes_cama_completa(
                            esq_calc, cap_cama_lote, min_camas=1 if esq_calc >= 2600 else 0
                        )
                        if disp_inv > 0:
                            tope_material = tope_material_cama_completa(
                                disp_inv, cap_cama_lote, UMBRAL_DIFERENCIA_DESPRECIABLE
                            )
                            if esq_efect > tope_material:
                                esq_efect = tope_material
                    else:
                        esq_efect_raw = _safe_int(r_inv.get('Esquejes_Efectivos_Clavar', lote['Esquejes']), lote['Esquejes'])
                        esq_efect = modular_esquejes_cama_completa(esq_efect_raw, cap_cama_lote, min_camas=1 if esq_efect_raw >= 2600 else 0)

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

    # SOP-LOGIC-07a: Libro de "plan sin cubrir" por (variedad, cosecha) en tallos.
    # El libro NO se aplica a semanas aprobadas ni con ejecución cargada (salen idénticas al plano base).
    # Descuenta ejecutado REAL de semanas cerradas, programa SUPUESTO encadenado de semanas intermedias
    # sin ejecución, y reserva pedidos firmes futuros; cosecha por fenología de cada variedad.
    libro_plan = {}
    libro_aplicado = False
    libro_motivo = ""
    cadena_info = {}
    ciclo_map = {}
    from sqlalchemy import func as _sqlfunc
    _reales_sem = int(
        db.query(_sqlfunc.coalesce(_sqlfunc.sum(EjecucionEnraizamiento.esquejes_reales), 0))
        .filter(EjecucionEnraizamiento.semana_enraizamiento == normalizar_codigo_semana(semana_enraizamiento))
        .scalar() or 0
    )
    _es_aprobada = es_semana_aprobada(semana_enraizamiento, None, db)
    if _es_aprobada or _reales_sem > 0:
        libro_motivo = "semana aprobada o con ejecución cargada: plano base sin libro"
    else:
        try:
            from app.services.database_sync_service import obtener_pedidos_consolidados_df
            ejec_rows = [{
                'semana_enraizamiento': e.semana_enraizamiento,
                'semana_siembra_proyectada': e.semana_siembra_proyectada,
                'variedad': e.variedad,
                'esquejes_reales': int(e.esquejes_reales or 0),
            } for e in db.query(EjecucionEnraizamiento).all()]
            df_ped_libro = obtener_pedidos_consolidados_df(db=db)
            pedidos_rows = [{
                'semana_pedido': p.get('Semana_Pedido'),
                'variedad': p.get('Variedad'),
                'esquejes': p.get('Esquejes'),
            } for p in (df_ped_libro.to_dict('records') if (df_ped_libro is not None and not df_ped_libro.empty) else [])]
            _curvas_dyn_libro = calcular_curvas_dinamicas(db=db)
            fenologia_map = construir_fenologia_map(_curvas_dyn_libro, variedades_db)
            # Ciclo real por variedad para la huella de camas (semanas_ocupadas_por_ciclo):
            # (dia_inicio, duracion_corte_real, flor). 3 días de preparación son regla firme.
            ciclo_map = {}
            try:
                from app.services.capacidad_finita_service import obtener_duracion_corte_real
                _cur_low = {str(k).strip().lower(): v for k, v in (_curvas_dyn_libro or {}).items()}
                for _vn, _vo in variedades_db.items():
                    _vd = _cur_low.get(_vn)
                    _di = int((_vd or {}).get("dia_inicio") or (getattr(_vo, "dia_inicio", 0) or 0) or 70)
                    _dur = int(obtener_duracion_corte_real(_vd, _vo))
                    ciclo_map[_vn] = (_di, _dur, str(getattr(_vo, "flor", "") or ""))
            except Exception as _e_cm:
                logger.warning(f"SOP-LOGIC-07a: no se pudo construir ciclo_map: {_e_cm}")
                ciclo_map = {}
            # Programa supuesto encadenado (si lo trae la cadena, se usa tal cual y no se re-encadena).
            if _programa_supuesto_cadena is not None:
                programa_sup = _programa_supuesto_cadena
            else:
                programa_sup, cadena_info = construir_programa_supuesto_cadena(
                    db, semana_enraizamiento, archivo_pedido=archivo_pedido, base_capacidad=base_capacidad
                )
            libro_plan, libro_meta = construir_libro_plan_sin_cubrir(
                plan_comercial_map, ejec_rows, pedidos_rows, fenologia_map, semana_enraizamiento,
                programa_supuesto=programa_sup,
            )
            # Material disponible real por variedad (solo con inventario cargado para esta semana) y
            # camas libres compartidas por semana de siembra (c, c+1, c-1).
            material_disp_map = {}
            inventario_cargado = False
            try:
                from app.services.enraizamiento.recepcion_repo import cargar_inventario_recepcion
                _inv = cargar_inventario_recepcion(semana_enraizamiento, db)
                if _inv is not None and not _inv.empty and 'Total_Disponible' in _inv.columns:
                    _agg = _inv.groupby(_inv['Variedad'].astype(str).str.strip().str.lower())['Total_Disponible'].sum()
                    material_disp_map = {k: int(v) for k, v in _agg.items() if int(v) > 0}
                    inventario_cargado = bool(material_disp_map)
            except Exception as _e_inv:
                logger.warning(f"SOP-LOGIC-07a: inventario no disponible para material: {_e_inv}")
            camas_libres_map = {}
            try:
                # #3: libres NETAS, recalculando la ocupación. Se excluye el pedido por SEMANA DE
                # ENRAIZAMIENTO (no de siembra): la propia que se planifica y, en la cadena, las
                # intermedias. Así no se borra el pedido de otras semanas de enraizamiento que
                # compartan una semana de siembra (p. ej. el adelanto ±1 sobre una siembra ya
                # clavada). En su lugar se reinyecta, por semana de siembra real, lo que esas
                # semanas ocuparán de verdad: el PROGRAMA supuesto (intermedias sin ejecutar) o lo
                # REALMENTE CLAVADO (semanas ejecutadas). En la llamada encadenada no hay cadena_info;
                # se usan las camas y las semanas acumuladas que pasó la cadena (_camas_cadena_acc /
                # _enraiz_excluir_acc), para que la semana calculada dentro de la cadena coincida con
                # la que se ve en pantalla.
                # PRIORIDAD CRONOLÓGICA: la ocupación que limita a esta semana son solo las camas
                # vivas + lo YA clavado + el PROGRAMA de las semanas ANTERIORES de la cadena. Los
                # PEDIDOS posteriores (de esta semana en adelante) NO bloquean. Por eso se excluye
                # TODO el pedido y se reinyecta únicamente lo anterior (semilla de clavado real +
                # programa de intermedias que trae la cadena, o lo acumulado en la llamada encadenada).
                _camas_cad = dict(_camas_cadena_acc) if _camas_cadena_acc is not None else dict((cadena_info or {}).get('camas_siembra') or {})
                _reemp = [(normalizar_codigo_semana(_sie), _v, float(_cam)) for (_sie, _v), _cam in _camas_cad.items()]
                _netas = consultar_camas_libres_netas([], db, reemplazo_siembra=_reemp, excluir_todo_pedido=True)
                # Pasar TODAS las semanas (no solo c-1/c/c+1): el motor valida el TRAMO completo que
                # cada partida ocupa en su ciclo, no solo la semana de siembra.
                camas_libres_map = {normalizar_codigo_semana(k): float(v) for k, v in _netas.items()}
            except Exception as _e_cl:
                logger.warning(f"SOP-LOGIC-07a: camas libres netas no disponibles: {_e_cl}")
            libro_aplicado = True
        except Exception as e:
            logger.warning(f"SOP-LOGIC-07a: no se pudo construir el libro de plan sin cubrir: {e}")
            libro_plan = {}
            libro_aplicado = False
            libro_motivo = f"error construyendo el libro, se usó el techo base: {e}"

    # Aplicar Motor Autónomo de Nivelación S&OP (libro al mando, o techo base si no hay libro)
    lotes_raw, resumen_sop = aplicar_nivelacion_autonoma_sop(
        lotes_raw, plan_comercial_map, harvest_forecast_map,
        libro_plan=(libro_plan if libro_aplicado else None),
        material_disp_map=(material_disp_map if libro_aplicado else None),
        camas_libres_map=(camas_libres_map if libro_aplicado else None),
        inventario_cargado=(inventario_cargado if libro_aplicado else False),
        ciclo_map=(ciclo_map if libro_aplicado else None),
    )
    resumen_sop['libro_aplicado'] = libro_aplicado
    resumen_sop['libro_motivo'] = libro_motivo
    if cadena_info:
        resumen_sop['cadena_semanas'] = len(cadena_info.get('semanas', []))

    # AVISO informativo de sobrecupo (NO recorta): si al poner los PROGRAMAS de las semanas ya
    # planificadas (cadena + esta) MÁS los PEDIDOS posteriores, alguna semana supera la capacidad
    # efectiva, se reporta con semana y camas. Cada semana posterior se nivela cuando le toque.
    if libro_aplicado:
        try:
            _reemp_av = dict((cadena_info or {}).get('camas_siembra') or {})
            for _l in lotes_raw:
                if _flag_true(_l.get('Es_Cancelado_SOP')) or _flag_true(_l.get('Requiere_Revision_Camas_SOP')):
                    continue
                _e = float(_l.get('Esquejes', 0) or 0)
                if _e <= 0:
                    continue
                _sie = normalizar_codigo_semana(str(_l.get('Semana_Siembra_Efectiva') or _l.get('Semana_Siembra') or ''))
                _vl = str(_l.get('Variedad', '')).strip().lower()
                _cap_l = float(_l.get('Capacidad_Cama_Bloque') or 5200) or 5200.0
                _reemp_av[(_sie, _vl)] = _reemp_av.get((_sie, _vl), 0.0) + (_e / _cap_l)
            _excl_av = {normalizar_codigo_semana(semana_enraizamiento)}
            for _w in (cadena_info or {}).get('enraiz_excluir', []):
                _excl_av.add(normalizar_codigo_semana(_w))
            _reemp_av_list = [(normalizar_codigo_semana(s), v, float(c)) for (s, v), c in _reemp_av.items()]
            from app.services.ocupacion_service import calcular_ocupacion_semanal_52w as _oc52
            _df_av, _ = _oc52(db, excluir_semana_enraizamiento=_excl_av, reemplazo_siembra=_reemp_av_list)
            _avisos = []
            if _df_av is not None and not _df_av.empty:
                for _, _ra in _df_av.iterrows():
                    _pct = float(_ra.get('Ocupacion_%', 0) or 0)
                    if _pct > 100.0:
                        _ocu = float(_ra['Camas_Ocupadas'])
                        _techo = (_ocu * 100.0 / _pct) if _pct > 0 else _ocu
                        _avisos.append({
                            'semana': str(_ra['Semana']),
                            'camas_ocupadas': round(_ocu, 1),
                            'camas_techo': round(_techo, 1),
                            'camas_sobre': round(_ocu - _techo, 1),
                            'ocupacion_pct': _pct,
                        })
            resumen_sop['aviso_sobrecupo_camas'] = _avisos
        except Exception as _e_av:
            logger.warning(f"SOP-LOGIC-07a: no se pudo calcular el aviso de sobrecupo: {_e_av}")
            resumen_sop['aviso_sobrecupo_camas'] = []

    # SOP-LOGIC-07b (c): consumir los TRAMOS del nivelado del banco en el HORIZONTE (frío/banco con fecha
    # de clavado). Solo en la llamada de nivel superior (NO dentro de la cadena, para evitar recursión).
    # Los lotes con tramo traen Fecha_Clavado/Dias_Frio/Dias_Banco/Fecha_Siembra/Motivo y, si se parten,
    # una fila por tramo. Los que no tengan tramo (p.ej. semana en curso = semilla) usan el nivelado
    # semanal clásico. Si el horizonte falla o no aplica, todo cae al nivelado semanal (comportamiento previo).
    reporte_banco_07b = None
    aplicar_hz = bool(_aplicar_horizonte) and (_programa_supuesto_cadena is None)
    lotes_nivelados = None
    if aplicar_hz:
        try:
            from app.services.enraizamiento import horizonte_banco as _hz
            _hz_out = _hz.construir_nivelado_horizonte(
                db, archivo_pedido=archivo_pedido, base_capacidad=base_capacidad
            )
            _rep_hz = _hz_out.get("reporte") or {}
            _claves_sin = {tuple(p.get("clave", [])) for p in _rep_hz.get("partidas_sin_fecha", [])}
            _con, _sin = _hz.expandir_lotes_con_tramos(
                lotes_raw, _hz_out.get("tramos", {}), _claves_sin,
                asignacion_bloques=_hz_out.get("asignacion_bloques", {}),
                orden_bloques=_hz_out.get("orden_bloques", []))
            # El horizonte corrió: usar SIEMPRE el resultado, aunque no haya tramos (semana en curso =
            # semilla). Los lotes sin tramo (_sin) ya traen el Bloque_Destino de la cola de camas; si se
            # descartaran por "_con vacío", la semana en curso caería al AUTO viejo y el bloque bailaría
            # entre guardar/fijar (OBS 2). Solo el 'except' deja todo al nivelado semanal clásico.
            if _con or _sin:
                if _sin:
                    # El día definitivo lo fija el nivelado diario; la fecha/frío/banco se derivan DESPUÉS
                    # con ese día (invariante: weekday(Fecha_Clavado) == Dia_Programado). El tope de siembra
                    # considera los tramos del horizonte (tope entre semanas).
                    _sin = nivelar_distribucion_diaria(_sin)
                    _sin = _hz.derivar_fechas_sin_tramo(_sin, _hz_out.get("tramos", {}))
                else:
                    _sin = []
                lotes_nivelados = _con + _sin
                reporte_banco_07b = _hz_out.get("reporte")
        except Exception as _e_hz:
            logger.warning(f"SOP-LOGIC-07b: no se pudo aplicar el nivelado de banco del horizonte: {_e_hz}")
            lotes_nivelados = None

    # Nivelar distribución a lo largo de la semana (Lunes a Sábado) — fallback / semana en curso.
    if lotes_nivelados is None:
        lotes_nivelados = nivelar_distribucion_diaria(lotes_raw)

    # Agrupar esquejes por día definitivo de programación. La MANO DE OBRA cuenta en la semana en que el
    # clavado SE EJECUTA: si el tramo (frío) empuja el clavado a la semana SIGUIENTE, su carga NO se suma a
    # los días de esta semana sino a un bloque aparte ("próxima semana"), para que la suma de horas de todas
    # las semanas no cambie (cada clavado se cuenta una sola vez, en su semana real). Los lotes sin fecha de
    # clavado (semilla / semana en curso) se cuentan en esta semana, como antes.
    def _sem_iso_de_fecha(s):
        try:
            y, w, _ = date.fromisoformat(str(s)[:10]).isocalendar()
            return f"{y}{w:02d}"
        except Exception:
            return ""
    _sem_plano = normalizar_codigo_semana(str(semana_enraizamiento))
    dias_orden = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado"]
    esquejes_por_dia = {d: 0 for d in dias_orden}
    # Bandejas por día = SUMA de las bandejas POR FILA de ese día (criterio único: la partida es la unidad
    # física; no se re-redondea por día). Así el total diario, el semanal y el de la tabla coinciden.
    bandejas_por_dia = {d: 0 for d in dias_orden}
    esquejes_proxima_semana = 0
    for l in lotes_nivelados:
        sem_clav = _sem_iso_de_fecha(l.get('Fecha_Clavado'))
        if sem_clav and _sem_plano and sem_clav > _sem_plano:
            esquejes_proxima_semana += int(l.get('Esquejes', 0) or 0)   # se ejecuta la próxima semana
            continue
        d_prog = l.get('Dia_Programado', 'Jueves')
        if d_prog in esquejes_por_dia:
            esquejes_por_dia[d_prog] += l['Esquejes']
            bandejas_por_dia[d_prog] += int(l.get('Bandejas_112', 0) or 0)

    # Cálculo de Mano de Obra (solo lo que se clava ESTA semana en los días; lo de la próxima va aparte).
    res_mano_obra = calcular_mano_obra_enraizamiento(
        esquejes_por_dia, config_cuadrilla=config_cuadrilla, bandejas_por_dia=bandejas_por_dia)
    # Carga diferida a la próxima semana (informativa; se contará en el plano de esa semana).
    _rend = res_mano_obra.get("rendimiento_ponderado", 0) or 0
    res_mano_obra["esquejes_proxima_semana"] = int(esquejes_proxima_semana)
    res_mano_obra["horas_proxima_semana"] = round(esquejes_proxima_semana / _rend, 1) if _rend > 0 else 0.0
    res_mano_obra["semana_proxima_clavado"] = normalizar_codigo_semana(sumar_semanas_iso(_sem_plano, 1)) if _sem_plano else ""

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
        # Frío/Banco: conservar None como None (no NaN). Al mezclar int y None, pandas crea columna float con
        # NaN y el serializador (_clean_val) lo volvería 0; así la pantalla mostraría "frío 0 / banco 0" en
        # filas que NO aplican (0 esquejes, semana en curso, sin fecha viable). Con dtype object el None
        # llega como null y la pantalla muestra "—".
        for _col in ('Dias_Frio', 'Dias_Banco'):
            if _col in df_plano_detallado.columns:
                _vals = [(None if (v is None or (isinstance(v, float) and pd.isna(v))) else int(v))
                         for v in df_plano_detallado[_col]]
                # dtype=object es obligatorio: asignar una lista con None reinferiría float64 (None -> NaN).
                df_plano_detallado[_col] = pd.Series(_vals, index=df_plano_detallado.index, dtype=object)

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
            # El total del KPI (y del PDF) suma POR FILA todos los lotes del plano, igual que total_bandejas
            # (OBS-07b-1). La mano de obra (res_mano_obra) cuenta aparte solo el clavado de ESTA semana; el
            # diferido a la próxima va en esquejes_proxima_semana, así que total_esquejes NO depende de él.
            "total_esquejes": int(sum(int(l.get('Esquejes', 0) or 0) for l in lotes_nivelados)),
            "total_esquejes_pedido": sum(l.get('Esquejes_Pedido', l['Esquejes']) for l in lotes_nivelados),
            # ENR-SALDO-01: el "plan de la semana" es SOLO el plan de produccion real
            # (plan_aprobado), sin respaldo del pedido y excluyendo extemporaneos. El pedido de
            # variedades sin plan esa semana se reporta aparte (pedido_sin_plan), no como plan.
            "total_esquejes_plan": total_esquejes_plan_maestro(lotes_nivelados),
            "pedido_sin_plan": pedido_sin_plan_semana(lotes_nivelados),
            # OBS-07b-1: las bandejas se arman POR PARTIDA, así que el total del KPI (y por tanto el PDF)
            # usa la MISMA suma por fila que la tabla del plano, no la suma por día de la mano de obra
            # (res_mano_obra['total_bandejas'] sigue intacto para el cálculo de jornada/operarios).
            "total_bandejas": int(sum(int(l.get('Bandejas_112', 0) or 0) for l in lotes_nivelados)),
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
            "lotes_sin_plan_ventana_sop": resumen_sop.get('lotes_sin_plan_ventana_sop', 0),
            "tallos_sin_plan_ventana_sop": resumen_sop.get('tallos_sin_plan_ventana_sop', 0),
            "libro_aplicado": resumen_sop.get('libro_aplicado', False),
            "libro_motivo": resumen_sop.get('libro_motivo', ''),
            "cadena_semanas": resumen_sop.get('cadena_semanas', 0),
            "base_capacidad": base_capacidad
        },
        "es_ajustado_inventario": es_ajustado,
        "resumen_sop": resumen_sop,
        "reporte_banco_07b": reporte_banco_07b,
    }
