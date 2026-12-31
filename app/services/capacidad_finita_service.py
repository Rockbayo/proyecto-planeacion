# -*- coding: utf-8 -*-
"""
Servicio de Capacidad Finita y Cumplimiento Histórico para Pedido MVA (Tramo 3)
=============================================================================
Fase 4.0 — Etapa 5:
1. Techo Dinámico de Camas de Producción:
   - Hasta S202647 inclusive: 1,168 camas comerciales instaladas (1,176 físicas incl. Bloque 07).
   - Desde S202648 en adelante: 1,128 camas comerciales (1,120 en Bloques 01–06 + 8 en Bloque 07).
2. Ocupación Real por Cama:
   - Ciclo completo de variedad (fecha_siembra + dia_inicio + duracion_corte) + 3 días de preparación.
3. Índice Histórico de Cumplimiento de Siembra (acotado [0.70, 1.00]):
   - Ajusta los esquejes pedidos por el cumplimiento histórico por variedad/flor.
   - Topa estrictamente la oferta ejecutable a las camas libres disponibles por semana,
     registrando la brecha física sin capacidad (tallos_sin_capacidad / camas_faltantes).

Arquitectura Desacoplada:
- 0 dependencias de Streamlit.
- 0 SQL directo en capas UI.
"""

import logging
import math
from functools import lru_cache
from datetime import date, timedelta
from typing import Dict, Any, List, Optional, Tuple

import pandas as pd
from sqlalchemy import text
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

TECHO_HASTA_S202647 = 1168
TECHO_DESDE_S202648 = 1128
PLANTAS_POR_CAMA_ESTANDAR = 5200.0
DIAS_PREPARACION_CAMA = 3
DURACION_CORTE_DIAS = 15


def obtener_semanas_cosecha_protegidas(db: Optional[Session] = None) -> set:
    """
    Lee dinámicamente las temporadas designadas en el Módulo de Temporadas (`corte_service.cargar_config_temporadas`)
    y retorna el conjunto de semanas ISO de cosecha ('YYYYWW') protegidas (todas las que tienen
    Domingo Activo = True, ej. San Valentín, Madres, etc., replicadas para años del horizonte).
    """
    sems_prot = set()
    try:
        from app.services.corte_service import cargar_config_temporadas
        from app.services.enraizamiento_service import sumar_semanas_iso

        temps = cargar_config_temporadas(db=db)
        for t in temps:
            # Proteger todas las temporadas configuradas con Domingo Activo o marcadas como pico
            es_critica = bool(t.get("Domingo Activo", False))
            if not es_critica:
                continue
            s_ini = str(t.get("Semana Inicio", "")).replace("S", "").split(".")[0].strip()
            s_fin = str(t.get("Semana Fin", "")).replace("S", "").split(".")[0].strip()
            if not (s_ini.isdigit() and s_fin.isdigit()):
                continue

            # Incluir 1 semana previa de preparación/empalme comercial
            cur = sumar_semanas_iso(s_ini, -1)
            for _ in range(15):
                sems_prot.add(cur)
                # Proyectar también el equivalente +1 año (52 semanas) para horizontes largos
                sems_prot.add(sumar_semanas_iso(cur, 52))
                if cur == s_fin:
                    break
                cur = sumar_semanas_iso(cur, 1)
    except Exception as e:
        logger.warning(f"Aviso cargando temporadas protegidas: {e}")

    return sems_prot


def _obtener_parametros_techo_dinamico() -> Tuple[int, int, int]:
    """
    Lee dinámicamente la capacidad comercial instalada y la transición programada desde SQLite
    (`ocupacion_service.obtener_config_capacidad`).
    Retorna: (camas_base, camas_post_transicion, semana_corte_int).
    """
    try:
        from app.services.ocupacion_service import obtener_config_capacidad
        cfg = obtener_config_capacidad()
        nom = cfg.get("capacidad_nominal", {})
        camas_base = int(round(sum(
            float(v.get("camas", 0)) for v in nom.values()
            if str(v.get("uso", "Comercial")).lower() == "comercial"
        )))
        if camas_base <= 0:
            camas_base = TECHO_HASTA_S202647

        trans = cfg.get("transicion_capacidad", {})
        if trans.get("activo", False):
            camas_post = int(round(float(trans.get("camas_post_transicion", TECHO_DESDE_S202648))))
            sem_corte = int(trans.get("semana_corte", 202648))
        else:
            camas_post = camas_base
            sem_corte = 999999
        return camas_base, camas_post, sem_corte
    except Exception:
        return TECHO_HASTA_S202647, TECHO_DESDE_S202648, 202648


def obtener_techo_camas_semana(semana_iso: str) -> int:
    """
    Retorna la capacidad instalada de camas según la semana ISO leyendo dinámicamente
    la configuración de capacidad y transición de SQLite.
    """
    camas_base, camas_post, sem_corte = _obtener_parametros_techo_dinamico()
    s_clean = str(semana_iso).upper().replace("S", "").strip()
    if "." in s_clean:
        s_clean = s_clean.split(".")[0]
    try:
        s_int = int(s_clean)
    except Exception:
        s_int = sem_corte
    return camas_base if s_int < sem_corte else camas_post


def lunes_de_semana_iso(semana_iso: str) -> date:
    """Convierte '202648' o 'S202648' al lunes de dicha semana ISO."""
    s_clean = str(semana_iso).upper().replace("S", "").strip()
    if "." in s_clean:
        s_clean = s_clean.split(".")[0]
    try:
        anio = int(s_clean[:4])
        sem = int(s_clean[4:6])
        return date.fromisocalendar(anio, sem, 1)
    except Exception:
        return date.today()


def obtener_duracion_corte_real(v_dyn: Dict[str, Any], var_obj: Any = None) -> int:
    """
    Obtiene dinámicamente el número real de días hasta el último corte activo (> 0.5% de plantas)
    de la curva de cada variedad. Si no hay curva histórica, deriva la duración desde
    el catálogo de variedades en SQLite (dias_ciclo - dia_inicio).
    """
    if v_dyn:
        c_vals = [float(v_dyn.get(f"c{i}", 0.0) or 0.0) for i in range(1, 16)]
        activos = [i for i, val in enumerate(c_vals, 1) if val > 0.005]
        if activos:
            return max(activos)
    if var_obj is not None:
        d_ciclo = getattr(var_obj, "dias_ciclo", None)
        d_ini = getattr(var_obj, "dia_inicio", None)
        if d_ciclo and d_ini and int(d_ciclo) > int(d_ini):
            return int(d_ciclo) - int(d_ini)
    return 10


@lru_cache(maxsize=8192)
def _semanas_ocupadas_cached(fecha_siembra: date, dia_inicio: int, duracion_corte: int,
                            dias_prep: int) -> tuple:
    """Núcleo PURO y memoizado de semanas_ocupadas_por_ciclo (PERF-ENR-01): mismas entradas -> mismas
    semanas. Devuelve una tupla (inmutable) para poder cachearla sin riesgo de que un llamador la mute."""
    total_dias = max(1, int(dia_inicio) + int(duracion_corte) + int(dias_prep))
    n_semanas = max(1, math.ceil(total_dias / 7.0))

    sems = []
    seen = set()
    for w_idx in range(n_semanas):
        cur = fecha_siembra + timedelta(days=w_idx * 7)
        iso_y, iso_w, _ = cur.isocalendar()
        s_str = f"{iso_y}{iso_w:02d}"
        if s_str not in seen:
            seen.add(s_str)
            sems.append(s_str)

    fecha_fin = fecha_siembra + timedelta(days=total_dias)
    fin_y, fin_w, _ = fecha_fin.isocalendar()
    s_fin = f"{fin_y}{fin_w:02d}"
    if s_fin not in seen:
        sems.append(s_fin)
    return tuple(sems)


def semanas_ocupadas_por_ciclo(
    fecha_siembra: date,
    dia_inicio: int,
    duracion_corte: int,
    dias_prep: int = DIAS_PREPARACION_CAMA
) -> List[str]:
    """
    Calcula las semanas ISO ('YYYYWW') en que una cama permanece bloqueada según el ciclo
    real específico de cada variedad:
    desde fecha_siembra hasta (fecha_siembra + dia_inicio + duracion_corte_real + dias_prep).
    """
    if not fecha_siembra:
        return []
    # Lista NUEVA por llamada (los llamadores pueden mutarla); el cálculo pesado se memoiza.
    return list(_semanas_ocupadas_cached(fecha_siembra, int(dia_inicio), int(duracion_corte), int(dias_prep)))


def calcular_indice_cumplimiento_siembra(db: Session) -> Dict[str, float]:
    """
    Calcula desde el histórico real de ejecuciones (`datalake_ejecuciones`) el Índice Real
    de Cumplimiento de Siembra (`tasa_ejecucion_hist`), acotado entre 0.70 y 1.00.
    Incluye respaldo jerárquico por tipo de flor y promedio global finca.
    """
    tasa_map: Dict[str, float] = {}
    try:
        sql = text("""
        SELECT variedad, flor, SUM(real_recepcionado) as tot_real, SUM(estimado_proyectado) as tot_est
        FROM datalake_ejecuciones
        WHERE estimado_proyectado > 0
        GROUP BY variedad, flor;
        """)
        rows = db.execute(sql).fetchall()

        flor_sums: Dict[str, List[float]] = {}
        global_vals: List[float] = []

        for r in rows:
            v_nom = str(r[0] or "").strip().lower()
            fl_nom = str(r[1] or "Daisy").strip().lower()
            t_real = float(r[2] or 0.0)
            t_est = float(r[3] or 0.0)

            if t_est > 0 and t_real > 0:
                ratio = max(0.70, min(1.00, t_real / t_est))
                if v_nom:
                    tasa_map[v_nom] = round(ratio, 4)
                if fl_nom not in flor_sums:
                    flor_sums[fl_nom] = []
                flor_sums[fl_nom].append(ratio)
                global_vals.append(ratio)

        for fl_nom, vals in flor_sums.items():
            if vals:
                tasa_map[f"__flor_{fl_nom}"] = round(sum(vals) / len(vals), 4)

        tasa_map["__global__"] = round(sum(global_vals) / len(global_vals), 4) if global_vals else 0.95
    except Exception as e:
        logger.warning(f"Aviso calculando índice de cumplimiento histórico: {e}")
        tasa_map["__global__"] = 0.95

    return tasa_map


AREA_ESTANDAR_BLOQUE_DEFAULT = {
    "01": 58.625,
    "02": 59.063,
    "03": 61.156,
    "04": 54.933,
    "05": 52.040,
    "06": 51.573,
}


def _normalizar_bloque_str(val: Any) -> str:
    s = str(val or "").replace(".0", "").strip()
    return f"0{s}" if len(s) == 1 and s.isdigit() else s.upper()


def calcular_fraccion_cama_lotes(siembras: List[Any]) -> Dict[int, float]:
    """
    Calcula la fracción de cama física ocupada por cada lote sembrado.
    Si dos o más variedades comparten la misma cama física (ej. 42 camas compartidas),
    computa fraccion_cama = min(1.0, area_lote / area_estandar_cama) (o 1.0 / sublotes si no hay área),
    garantizando que la cama física compartida sume 1.0 en lugar de 2.0.
    """
    grupos: Dict[Tuple[str, str, str], List[Any]] = {}
    for idx, s in enumerate(siembras):
        ubi = getattr(s, "ubicacion", None)
        if ubi is not None:
            b_norm = _normalizar_bloque_str(getattr(ubi, "bloque", ""))
            l_norm = str(getattr(ubi, "lado", "") or "").strip().upper()
            c_raw = str(getattr(ubi, "cama", "") or "").replace(".0", "").strip()
            c_norm = c_raw.zfill(3) if c_raw.isdigit() else c_raw
            bed_key = (b_norm, l_norm, c_norm)
        else:
            ubi_id = getattr(s, "ubicacion_id", None)
            bed_key = ("__UID__", str(ubi_id) if ubi_id is not None else f"__IDX_{idx}", "")
        grupos.setdefault(bed_key, []).append(s)

    fracciones: Dict[int, float] = {}
    for bed_key, lotes in grupos.items():
        sublotes = len(lotes)
        b_norm = bed_key[0]
        area_std_bloque = AREA_ESTANDAR_BLOQUE_DEFAULT.get(b_norm, 58.625)
        ubi0 = getattr(lotes[0], "ubicacion", None)
        area_ubi = float(getattr(ubi0, "area_m2", 0.0) or 0.0) if ubi0 is not None else 0.0
        areas_lotes = [float(getattr(x, "area_m2", 0.0) or 0.0) for x in lotes]
        sum_areas = sum(areas_lotes)
        todas_con_area = all(a > 0.0 for a in areas_lotes)

        if sublotes == 1:
            area_ref = area_ubi if area_ubi > 0 else (areas_lotes[0] if areas_lotes[0] > 0 else area_std_bloque)
            frac = min(1.0, areas_lotes[0] / area_ref) if areas_lotes[0] > 0 and area_ref > 0 else 1.0
            fracciones[id(lotes[0])] = frac
        else:
            area_cama = area_ubi if area_ubi > 0 else (sum_areas if sum_areas > 0 else area_std_bloque)
            denom = max(area_cama, sum_areas) if todas_con_area else 0.0
            for lot, a_lot in zip(lotes, areas_lotes):
                if todas_con_area and denom > 0:
                    frac = min(1.0, a_lot / denom)
                else:
                    frac = 1.0 / float(sublotes)
                fracciones[id(lot)] = frac

    return fracciones


def _cargar_especies_cfg() -> dict:
    """Carga el mapa de especies configuradas para la sede activa sin exigir Session explícita."""
    try:
        from app.core.config_provider import get_config
        return get_config().especies or {}
    except Exception:
        return {}


def _dias_prep_flor(flor_nom, especies_cfg: dict) -> int:
    esp = especies_cfg.get(str(flor_nom)) if flor_nom and especies_cfg else None
    val = getattr(esp, "dias_preparacion_cama", None) if esp is not None else None
    return int(val) if val is not None else DIAS_PREPARACION_CAMA


def calcular_ocupacion_suelo_y_bancos(
    siembras: List[Any],
    df_bancos: pd.DataFrame,
    var_dict: Dict[str, Any],
    curvas_dinamicas: Dict[str, Any],
    plantas_por_cama: float = PLANTAS_POR_CAMA_ESTANDAR,
    excluir_inv: bool = False,
    resolver_estacional=None,
) -> Dict[str, float]:
    """
    Calcula la ocupación semanal de suelo (en número de camas físicas reales) generada por:
    - Tramo 1: Camas activas en producción (siembras), ponderadas por fracción física de cama.
    - Tramo 2: Lotes en enraizamiento ejecutado en bancos (df_bancos).
    Considera el ciclo completo de cada variedad + 3 días de preparación de cama.
    Si excluir_inv=True, omite las camas de Investigación ('INV') al evaluar contra el techo comercial.
    """
    camas_ocupadas: Dict[str, float] = {}
    siembras_eval = (
        [
            s for s in siembras
            if str(getattr(getattr(s, "ubicacion", None), "bloque", "") or "").strip().upper() != "INV"
        ]
        if excluir_inv
        else siembras
    )
    fracciones_cama = calcular_fraccion_cama_lotes(siembras_eval)
    especies_cfg = _cargar_especies_cfg()

    sems_cache: Dict[Tuple[date, int, int, int], List[str]] = {}
    dur_cache: Dict[str, int] = {}
    lunes_cache: Dict[str, date] = {}

    def _sems_cached(f_siem: date, d_ini: int, d_corte: int, dias_prep: int) -> List[str]:
        k = (f_siem, d_ini, d_corte, dias_prep)
        res = sems_cache.get(k)
        if res is None:
            res = semanas_ocupadas_por_ciclo(
                fecha_siembra=f_siem,
                dia_inicio=d_ini,
                duracion_corte=d_corte,
                dias_prep=dias_prep,
            )
            sems_cache[k] = res
        return res

    # 1. Tramo 1: Siembras en producción (ponderadas por fracción física de cama)
    for s in siembras_eval:
        var = s.variedad
        if not var or not s.fecha_siembra:
            continue
        v_nom = var.nombre
        woy_s = s.fecha_siembra.isocalendar()[1]
        v_est = resolver_estacional(v_nom, woy_s) if resolver_estacional else None
        v_dyn = v_est if v_est else curvas_dinamicas.get(v_nom, {})
        dia_ini = int(v_dyn.get("dia_inicio", var.dia_inicio or 70))
        dc_key = (v_nom, woy_s)
        dur_corte = dur_cache.get(dc_key)
        if dur_corte is None:
            dur_corte = obtener_duracion_corte_real(v_dyn, var)
            dur_cache[dc_key] = dur_corte
        dias_prep_v = _dias_prep_flor(getattr(var, "flor", None), especies_cfg)
        sems_occ = _sems_cached(s.fecha_siembra, dia_ini, dur_corte, dias_prep_v)
        frac_cama = fracciones_cama.get(id(s), 1.0)
        for sem in sems_occ:
            camas_ocupadas[sem] = camas_ocupadas.get(sem, 0.0) + frac_cama

    # 2. Tramo 2: Enraizamiento Ejecutado en bancos (df_bancos)
    if df_bancos is not None and not df_bancos.empty:
        for r in df_bancos.to_dict("records"):
            v_nom = str(r.get("Variedad", "")).strip()
            v_low = v_nom.lower()
            sem_siem = str(r.get("Semana_Siembra", "")).strip()
            esq = float(r.get("Esquejes_Para_Siembra (Final)", 0.0))
            if esq <= 0 or not sem_siem:
                continue

            var_obj = var_dict.get(v_low)
            try:
                woy_b = int(str(sem_siem)[4:6])
            except (TypeError, ValueError):
                woy_b = None
            v_est = resolver_estacional(v_nom, woy_b) if (resolver_estacional and woy_b) else None
            v_dyn = v_est if v_est else curvas_dinamicas.get(v_nom, {})
            dia_ini = int(v_dyn.get("dia_inicio", var_obj.dia_inicio if var_obj else 70))
            dc_key = (v_nom, woy_b)
            dur_corte = dur_cache.get(dc_key)
            if dur_corte is None:
                dur_corte = obtener_duracion_corte_real(v_dyn, var_obj)
                dur_cache[dc_key] = dur_corte

            f_siem = lunes_cache.get(sem_siem)
            if f_siem is None:
                f_siem = lunes_de_semana_iso(sem_siem)
                lunes_cache[sem_siem] = f_siem
            camas_b = esq / plantas_por_cama
            dias_prep_b = _dias_prep_flor(getattr(var_obj, "flor", None) or r.get("Flor"), especies_cfg)

            for sem in _sems_cached(f_siem, dia_ini, dur_corte, dias_prep_b):
                camas_ocupadas[sem] = camas_ocupadas.get(sem, 0.0) + camas_b

    return camas_ocupadas


def _fecha_lunes_semana_iso(sem) -> date:
    """Convierte 'AAAASS' / 'SAAAASS' / '202701.0' al lunes de esa semana ISO."""
    s = str(sem).upper().replace("S", "").split(".")[0].strip()
    return date.fromisocalendar(int(s[:4]), int(s[4:6]), 1)


def _sugerir_semanas_reabsorcion(
    semanas_ord: List[str],
    semanas_saturadas: List[str],
    occ_sim: Dict[str, float],
    techo_fn,
    max_sugerencias: int = 6,
) -> List[Dict[str, Any]]:
    """
    Semanas con holgura física para reabsorber el excedente, ordenadas por cercanía a la semana
    saturada. La distancia se mide en SEMANAS ISO reales (no por posición en `semanas_ord`, que
    solo contiene semanas con pedido), cruzando correctamente el cambio de año y años con semana 53.
    """
    sat_set = set(semanas_saturadas)
    sat_fechas: Dict[str, date] = {}
    for w in semanas_saturadas:
        try:
            sat_fechas[w] = _fecha_lunes_semana_iso(w)
        except (ValueError, TypeError):
            continue
    cands = []
    for w_cand in semanas_ord:
        # Una semana saturada no puede ser su propia reabsorción (aunque le queden camas sueltas,
        # su brecha la causan las semanas que bloquea su ciclo): se excluye de las candidatas.
        if w_cand in sat_set:
            continue
        libres_w = round(float(techo_fn(w_cand)) - occ_sim.get(w_cand, 0.0), 1)
        if libres_w < 1.0:
            continue
        try:
            d_cand = _fecha_lunes_semana_iso(w_cand)
        except (ValueError, TypeError):
            continue
        if sat_fechas:
            best_w = min(sat_fechas, key=lambda w: abs((d_cand - sat_fechas[w]).days))
            delta_days = (d_cand - sat_fechas[best_w]).days
            dist_w = int(round(abs(delta_days) / 7.0))
            dir_w = "adelanto" if delta_days < 0 else "atraso"
            sat_ref = best_w
        else:
            dist_w = 0
            dir_w = "adelanto"
            sat_ref = ""
        cands.append((dist_w, -libres_w, {
            "semana": w_cand,
            "camas_libres": libres_w,
            "distancia_semanas": dist_w,
            "direccion": dir_w,
            "semana_saturada_ref": sat_ref,
        }))
    cands.sort(key=lambda x: (x[0], x[1]))
    return [item[2] for item in cands[:max_sugerencias]]


def aplicar_capacidad_finita_pedido_mva(
    df_ped_fut: pd.DataFrame,
    camas_ocupadas: Dict[str, float],
    tasa_cumpl_map: Dict[str, float],
    var_dict: Dict[str, Any],
    curvas_dinamicas: Dict[str, Any],
    plantas_por_cama: float = PLANTAS_POR_CAMA_ESTANDAR,
    sems_cosecha_protegidas: Optional[set] = None,
    resolver_estacional=None,
) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """
    Aplica el Índice Real de Cumplimiento de Siembra, el Blindaje Dinámico de Temporadas
    (desde el Módulo de Temporadas) y el tope físico de camas a los pedidos futuros del Tramo 3.
    - Paso 1 (Blindaje Temporada): Reserva primero el espacio físico para las semanas designadas
      de temporada (ej. San Valentín, Madres, etc.).
    - Paso 2 (Semanas Normales): Asigna cupo a semanas fuera de temporada respetando holguras
      futuras para no invadir ninguna cama reservada por una temporada.
    """
    if df_ped_fut is None or df_ped_fut.empty:
        return pd.DataFrame(), {
            "tiene_brecha": False,
            "tallos_sin_capacidad": 0,
            "camas_faltantes": 0.0,
            "camas_faltantes_temporada": 0.0,
            "semanas_saturadas": [],
            "tasa_cumplimiento_promedio": tasa_cumpl_map.get("__global__", 0.95),
            "detalle_semanal": []
        }

    if sems_cosecha_protegidas is None:
        sems_cosecha_protegidas = obtener_semanas_cosecha_protegidas()

    # Pre-cargar parámetros de techo una sola vez (evita N+1 queries a SQLite dentro del bucle)
    camas_base, camas_post, sem_corte_dyn = _obtener_parametros_techo_dinamico()
    techo_cache: Dict[str, int] = {}

    def _techo_semana(semana_iso: str) -> int:
        val = techo_cache.get(semana_iso)
        if val is not None:
            return val
        s_clean = str(semana_iso).upper().replace("S", "").strip()
        if "." in s_clean:
            s_clean = s_clean.split(".")[0]
        try:
            s_int = int(s_clean)
        except Exception:
            s_int = sem_corte_dyn
        val = camas_base if s_int < sem_corte_dyn else camas_post
        techo_cache[semana_iso] = val
        return val

    lunes_cache: Dict[str, date] = {}
    dur_cache: Dict[str, int] = {}
    sems_cache: Dict[Tuple[date, int, int, int], List[str]] = {}
    especies_cfg = _cargar_especies_cfg()

    df_in = df_ped_fut.copy()
    col_esq = "Esquejes_Para_Siembra (Final)" if "Esquejes_Para_Siembra (Final)" in df_in.columns else "Esquejes"
    df_in["sem_str"] = df_in["Semana_Siembra"].astype(str).str.replace(r"\.0$", "", regex=True).str.strip()
    df_in = df_in.sort_values("sem_str").reset_index(drop=True)

    # Preparar ítems con metadata completa y etiqueta de temporada
    items_por_sem: Dict[str, List[Dict[str, Any]]] = {}
    tasas_aplicadas = []

    for row in df_in.to_dict("records"):
        sem_w = str(row["sem_str"])
        v_nom = str(row.get("Variedad", "")).strip()
        v_low = v_nom.lower()
        fl_nom = str(row.get("Flor", "Daisy")).strip()
        fl_low = fl_nom.lower()

        esq_raw = float(row.get(col_esq, 0.0))
        if esq_raw <= 0:
            continue

        tasa_ej = tasa_cumpl_map.get(
            v_low,
            tasa_cumpl_map.get(f"__flor_{fl_low}", tasa_cumpl_map.get("__global__", 0.95))
        )
        tasas_aplicadas.append(tasa_ej)

        esq_ajust = esq_raw * tasa_ej
        camas_req = esq_ajust / plantas_por_cama

        var_obj = var_dict.get(v_low)
        try:
            woy_w = int(str(sem_w)[4:6])
        except (TypeError, ValueError):
            woy_w = None
        v_est = resolver_estacional(v_nom, woy_w) if (resolver_estacional and woy_w) else None
        v_dyn = v_est if v_est else curvas_dinamicas.get(v_nom, {})
        aprov_v = float(v_dyn.get("aprov", var_obj.aprov_pp if var_obj and getattr(var_obj, "aprov_pp", None) else 0.85))
        dia_ini = int(v_dyn.get("dia_inicio", var_obj.dia_inicio if var_obj else 70))
        dc_key = (v_nom, woy_w)
        dur_corte = dur_cache.get(dc_key)
        if dur_corte is None:
            dur_corte = obtener_duracion_corte_real(v_dyn, var_obj)
            dur_cache[dc_key] = dur_corte

        f_siem_w = lunes_cache.get(sem_w)
        if f_siem_w is None:
            f_siem_w = lunes_de_semana_iso(sem_w)
            lunes_cache[sem_w] = f_siem_w

        sem_cos_col = str(row.get("Semana_Cosecha", "")).replace("S", "").split(".")[0].strip()
        if not sem_cos_col or not sem_cos_col.isdigit():
            f_cos = f_siem_w + timedelta(days=dia_ini)
            sem_cos_col = f"{f_cos.isocalendar()[0]}{f_cos.isocalendar()[1]:02d}"

        es_temp = sem_cos_col in sems_cosecha_protegidas
        dias_prep_v = _dias_prep_flor(getattr(var_obj, "flor", None) or row.get("Flor"), especies_cfg)
        k_blk = (f_siem_w, dia_ini, dur_corte, dias_prep_v)
        sems_bloqueo = sems_cache.get(k_blk)
        if sems_bloqueo is None:
            sems_bloqueo = semanas_ocupadas_por_ciclo(
                fecha_siembra=f_siem_w,
                dia_inicio=dia_ini,
                duracion_corte=dur_corte,
                dias_prep=dias_prep_v,
            )
            sems_cache[k_blk] = sems_bloqueo

        if sem_w not in items_por_sem:
            items_por_sem[sem_w] = []
        items_por_sem[sem_w].append({
            "row": row,
            "sem_w": sem_w,
            "v_nom": v_nom,
            "esq_ajust": esq_ajust,
            "camas_req": camas_req,
            "aprov_v": aprov_v,
            "dia_ini": dia_ini,
            "dur_corte": dur_corte,
            "dias_prep": dias_prep_v,
            "f_siem_w": f_siem_w,
            "es_temporada": es_temp,
            "sems_bloqueo": sems_bloqueo,
            "camas_asig": 0.0,
            "esq_ejec": 0.0,
            "tallos_sin_cap": 0.0
        })

    occ_sim = dict(camas_ocupadas)
    semanas_ord = sorted(items_por_sem.keys())

    # PASO 1: Blindaje de Temporadas — reservar primero todo lo marcado como es_temporada
    for sem_w in semanas_ord:
        temp_items = [it for it in items_por_sem[sem_w] if it["es_temporada"]]
        if not temp_items:
            continue
        req_tot = sum(it["camas_req"] for it in temp_items)
        min_holgura = min(
            max(0.0, float(_techo_semana(sb)) - occ_sim.get(sb, 0.0))
            for it in temp_items for sb in it["sems_bloqueo"]
        ) if temp_items else 0.0
        factor = 1.0 if req_tot <= min_holgura else (min_holgura / req_tot if req_tot > 0 else 0.0)
        for it in temp_items:
            c_asig = it["camas_req"] * factor
            it["camas_asig"] = c_asig
            it["esq_ejec"] = it["esq_ajust"] * factor
            it["tallos_sin_cap"] = (it["esq_ajust"] - it["esq_ejec"]) * it["aprov_v"]
            if c_asig > 0:
                for sb in it["sems_bloqueo"]:
                    occ_sim[sb] = occ_sim.get(sb, 0.0) + c_asig

    # PASO 2: Semanas Normales — ajustar contra espacio residual (respetando reservas de Temporada)
    for sem_w in semanas_ord:
        norm_items = [it for it in items_por_sem[sem_w] if not it["es_temporada"]]
        if not norm_items:
            continue
        req_tot = sum(it["camas_req"] for it in norm_items)
        # Mínima holgura disponible en cualquiera de las semanas que bloqueará la siembra normal
        min_holgura = min(
            max(0.0, float(_techo_semana(sb)) - occ_sim.get(sb, 0.0))
            for it in norm_items for sb in it["sems_bloqueo"]
        ) if norm_items else 0.0
        factor = 1.0 if req_tot <= min_holgura else (min_holgura / req_tot if req_tot > 0 else 0.0)
        for it in norm_items:
            c_asig = it["camas_req"] * factor
            it["camas_asig"] = c_asig
            it["esq_ejec"] = it["esq_ajust"] * factor
            it["tallos_sin_cap"] = (it["esq_ajust"] - it["esq_ejec"]) * it["aprov_v"]
            if c_asig > 0:
                for sb in it["sems_bloqueo"]:
                    occ_sim[sb] = occ_sim.get(sb, 0.0) + c_asig

    # PASO 3: Regla Cuarto Frío (+1 semana máximo) — reubicar excedente no asignado hacia W+1 si hay cupo físico
    extra_rows_reub = []
    for sem_w in semanas_ord:
        rem_items = [it for it in items_por_sem[sem_w] if (it["camas_req"] - it["camas_asig"]) > 0.01]
        if not rem_items:
            continue
        f_next = rem_items[0]["f_siem_w"] + timedelta(days=7)
        sem_next = f"{f_next.isocalendar()[0]}{f_next.isocalendar()[1]:02d}"
        # Calcular holgura disponible en W+1 sin cascada adicional (máximo +1 semana)
        req_rem_tot = sum(it["camas_req"] - it["camas_asig"] for it in rem_items)
        sems_blk_next_map = {}
        holguras_next = []
        for idx_it, it in enumerate(rem_items):
            k_n = (f_next, it["dia_ini"], it["dur_corte"], it["dias_prep"])
            sb_next = sems_cache.get(k_n)
            if sb_next is None:
                sb_next = semanas_ocupadas_por_ciclo(
                    fecha_siembra=f_next,
                    dia_inicio=it["dia_ini"],
                    duracion_corte=it["dur_corte"],
                    dias_prep=it["dias_prep"],
                )
                sems_cache[k_n] = sb_next
            sems_blk_next_map[idx_it] = sb_next
            for sb in sb_next:
                holguras_next.append(max(0.0, float(_techo_semana(sb)) - occ_sim.get(sb, 0.0)))
        min_holgura_next = min(holguras_next) if holguras_next else 0.0
        factor_next = min(1.0, min_holgura_next / req_rem_tot) if (req_rem_tot > 0 and min_holgura_next > 0.01) else 0.0
        if factor_next > 0:
            for idx_it, it in enumerate(rem_items):
                c_rem = it["camas_req"] - it["camas_asig"]
                c_reub = c_rem * factor_next
                if c_reub <= 0.001:
                    continue
                esq_reub = c_reub * plantas_por_cama
                it["camas_asig"] += c_reub
                it["tallos_sin_cap"] = max(0.0, it["tallos_sin_cap"] - (esq_reub * it["aprov_v"]))
                for sb in sems_blk_next_map[idx_it]:
                    occ_sim[sb] = occ_sim.get(sb, 0.0) + c_reub
                reub_row = dict(it["row"])
                reub_row["Semana_Siembra"] = sem_next
                reub_row["sem_str"] = sem_next
                reub_row["Esquejes_Para_Siembra (Final)"] = esq_reub
                reub_row["Esquejes"] = esq_reub
                extra_rows_reub.append(reub_row)

    # Compilar resultados consolidados y métricas
    rows_ejecutables = []
    tot_tallos_sin_cap = 0.0
    tot_camas_faltantes = 0.0
    tot_camas_faltantes_temp = 0.0
    semanas_saturadas = []
    detalle_semanal = []

    for sem_w in semanas_ord:
        items_w = items_por_sem[sem_w]
        techo_w = _techo_semana(sem_w)
        req_w = sum(it["camas_req"] for it in items_w)
        asig_w = sum(it["camas_asig"] for it in items_w)
        falt_w = max(0.0, req_w - asig_w)
        falt_temp_w = sum(max(0.0, it["camas_req"] - it["camas_asig"]) for it in items_w if it["es_temporada"])
        tallos_sin_w = sum(it["tallos_sin_cap"] for it in items_w)

        for it in items_w:
            new_row = it["row"]
            new_row["Esquejes_Para_Siembra (Final)"] = it["esq_ejec"]
            new_row["Esquejes"] = it["esq_ejec"]
            rows_ejecutables.append(new_row)

        if falt_w > 0.5:
            semanas_saturadas.append(sem_w)
            tot_camas_faltantes += falt_w
            tot_camas_faltantes_temp += falt_temp_w
            tot_tallos_sin_cap += tallos_sin_w

        detalle_semanal.append({
            "semana_siembra": sem_w,
            "techo_camas": techo_w,
            "ocupacion_final": round(occ_sim.get(sem_w, 0.0), 1),
            "camas_requeridas": round(req_w, 1),
            "camas_asignadas": round(asig_w, 1),
            "camas_faltantes": round(falt_w, 1),
            "camas_faltantes_temporada": round(falt_temp_w, 1),
            "tallos_sin_capacidad": int(round(tallos_sin_w))
        })

    df_ejec = pd.DataFrame(rows_ejecutables + extra_rows_reub) if (rows_ejecutables or extra_rows_reub) else pd.DataFrame(columns=df_in.columns)
    tasa_prom = sum(tasas_aplicadas) / len(tasas_aplicadas) if tasas_aplicadas else tasa_cumpl_map.get("__global__", 0.95)

    semanas_sugeridas = (
        _sugerir_semanas_reabsorcion(semanas_ord, semanas_saturadas, occ_sim, _techo_semana)
        if tot_camas_faltantes > 0.5 else []
    )

    resumen = {
        "tiene_brecha": tot_camas_faltantes > 0.5,
        "tallos_sin_capacidad": int(round(tot_tallos_sin_cap)),
        "camas_faltantes": round(tot_camas_faltantes, 1),
        "camas_faltantes_temporada": round(tot_camas_faltantes_temp, 1),
        "techo_vigente": camas_post,
        "semana_corte_techo": f"S{sem_corte_dyn}",
        "semanas_saturadas": semanas_saturadas,
        "semanas_sugeridas_reabsorcion": semanas_sugeridas,
        "tasa_cumplimiento_promedio": round(tasa_prom, 4),
        "detalle_semanal": detalle_semanal
    }
    return df_ejec, resumen
