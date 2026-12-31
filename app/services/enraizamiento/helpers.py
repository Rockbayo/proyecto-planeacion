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


logger = logging.getLogger(__name__)

try:
    from app.core.config_provider import get_config
    _cfg_enr = get_config()
    _gob = _cfg_enr.gobernanza
    CAVIDADES_POR_BANDEJA = 112
    DIAS_PERMANENCIA_BANCO = 21
    SEMANAS_ENRAIZAMIENTO = 3
    MAX_EXCESO_PLAN_PCT = 0.15
    TOLERANCIA_MAX_PLAN_SOP = 1.0 + MAX_EXCESO_PLAN_PCT
    TOLERANCIA_MAX_PLAN_PCT = TOLERANCIA_MAX_PLAN_SOP * 100.0
    RENDIMIENTO_NORMAL = float(_gob.rend_prop_normal)
    RENDIMIENTO_REFUERZO = float(_gob.rend_prop_refuerzo)
    RENDIMIENTO_APRENDIZAJE = float(_gob.rend_prop_aprendizaje)
    TOTAL_HORAS_SEMANA_ESTANDAR = float(_gob.jornada_prop_estandar_h)
    TOTAL_HORAS_SEMANA_TEMPORADA = float(_gob.jornada_prop_temporada_h)
except Exception:
    CAVIDADES_POR_BANDEJA = 112
    DIAS_PERMANENCIA_BANCO = 21
    SEMANAS_ENRAIZAMIENTO = 3
    MAX_EXCESO_PLAN_PCT = 0.15
    TOLERANCIA_MAX_PLAN_SOP = 1.0 + MAX_EXCESO_PLAN_PCT
    TOLERANCIA_MAX_PLAN_PCT = TOLERANCIA_MAX_PLAN_SOP * 100.0
    RENDIMIENTO_NORMAL = 2016.0
    RENDIMIENTO_REFUERZO = 1700.0
    RENDIMIENTO_APRENDIZAJE = 1000.0
    TOTAL_HORAS_SEMANA_ESTANDAR = 42.0
    TOTAL_HORAS_SEMANA_TEMPORADA = 47.0



# ==============================================================================
# MÓDULOS DE PERSISTENCIA: RECEPCIÓN, INVENTARIO Y EJECUCIÓN REAL DE ENRAIZAMIENTO
# ==============================================================================

# Constantes agronómicas y umbrales de negocio (esquejes y camas)
ESQUEJES_POR_CAMA_ESTANDAR = 5200
BANDEJAS_POR_CAMA_ESTANDAR = 46       # 46 bandejas de 112 cavidades = 5,152 esquejes
try:
    from app.core.config_provider import get_config
    _gob_comp = get_config().gobernanza
    MINIMO_COMPENSACION_ESQUEJES = float(_gob_comp.minimo_compensacion_esquejes)
    UMBRAL_DIFERENCIA_DESPRECIABLE = float(_gob_comp.umbral_diferencia_despreciable)
except Exception:
    MINIMO_COMPENSACION_ESQUEJES = 5200  # Umbral mínimo agronómico de cama completa (5,200) para viabilizar compensación
    UMBRAL_DIFERENCIA_DESPRECIABLE = 500 # Diferencias ≤ 500 esquejes son despreciables (absorbidas en campo)


def calcular_bandejas_redondeadas(esquejes: float) -> int:
    """
    Calcula el número de bandejas de 112 cavidades redondeando al entero más cercano (round).
    Ejemplo de negocio: 46.4 bandejas -> 46 bandejas (no 47).
    Si esquejes <= 0, retorna 0. Si esquejes > 0, garantiza al menos 1 bandeja.
    """
    if not esquejes or float(esquejes) <= 0:
        return 0
    return max(1, int(round(float(esquejes) / CAVIDADES_POR_BANDEJA)))

HORAS_JORNADA = {
    "Lunes": 7.5,       # 6:00 am - 2:00 pm (8.0h brutas - 0.5h almuerzo = 7.5h)
    "Martes": 7.5,      # 6:00 am - 2:00 pm (8.0h brutas - 0.5h almuerzo = 7.5h)
    "Miércoles": 7.0,   # 6:00 am - 1:30 pm (7.5h brutas - 0.5h almuerzo = 7.0h)
    "Jueves": 7.5,      # 6:00 am - 2:00 pm (8.0h brutas - 0.5h almuerzo = 7.5h) - Clavado clave
    "Viernes": 7.5,     # 6:00 am - 2:00 pm (8.0h brutas - 0.5h almuerzo = 7.5h)
    "Sábado": 5.0,      # 6:00 am - 11:00 am (5.0h sin almuerzo = 5.0h)
    "Domingo": 0.0      # 0h estándar (descanso protegido)
}

HORAS_JORNADA_TEMPORADA = {
    "Lunes": 7.5,
    "Martes": 7.5,
    "Miércoles": 7.0,
    "Jueves": 7.5,
    "Viernes": 7.5,
    "Sábado": 5.0,
    "Domingo": 5.0      # 5.0h activas en temporadas pico (San Valentín / Madres)
}

def normalizar_codigo_semana(val) -> str:
    """Normaliza cualquier representación de semana (ej. 202640.0, 'S202640', 202640, '2640', 'S2640') al estándar canónico YYYYWW."""
    from app.core.normalizers import normalizar_codigo_semana as _norm_sem_canon
    return _norm_sem_canon(val)

def restar_semanas_iso(sem_str: str, n_semanas: int = 3) -> str:
    """Resta n semanas de calendario ISO manejando transiciones de año."""
    from app.core.normalizers import normalizar_codigo_semana as _norm_sem_canon
    s = _norm_sem_canon(sem_str, clamp_week=True)
    if not s or len(s) != 6 or not s.isdigit():
        return ""
    try:
        dt = date.fromisocalendar(int(s[:4]), int(s[4:]), 1) - timedelta(weeks=n_semanas)
        iso = dt.isocalendar()
        return f"{iso.year}{iso.week:02d}"
    except ValueError:
        return ""

def sumar_semanas_iso(sem_str: str, n_semanas: int = 3) -> str:
    """Suma n semanas de calendario ISO manejando transiciones de año."""
    from app.core.normalizers import normalizar_codigo_semana as _norm_sem_canon
    s = _norm_sem_canon(sem_str, clamp_week=True)
    if not s or len(s) != 6 or not s.isdigit():
        return ""
    try:
        dt = date.fromisocalendar(int(s[:4]), int(s[4:]), 1) + timedelta(weeks=n_semanas)
        iso = dt.isocalendar()
        return f"{iso.year}{iso.week:02d}"
    except ValueError:
        return ""

def cargar_temporadas_config(especie_padre: Optional[str] = None, db=None) -> list[dict]:
    """Carga las ventanas oficiales de temporada desde SQLite SSOT, resueltas por especie_padre (sin fallback quemado)."""
    try:
        from app.core.config_provider import get_config
        cfg = get_config(db) if db is not None else get_config()
        temps = cfg.get_temporadas(especie_padre=especie_padre, db=db) if cfg else []
        return temps or []
    except Exception as exc_tmp:
        logger.warning(f"Error cargando temporadas desde config_provider: {exc_tmp}")
    return []


def clasificar_temporada_semana(sem_int: int, especie_padre: Optional[str] = None, db=None) -> str:
    """Asigna la temporada comercial según las ventanas oficiales de la especie_padre/sede.
    Si no hay temporadas configuradas, retorna '' (sin banda comercial)."""
    seasons = cargar_temporadas_config(especie_padre=especie_padre, db=db)
    if not seasons:
        return ""
    for s in seasons:
        ini = int(s.get("Semana Inicio", 0) or 0)
        fin = int(s.get("Semana Fin", 0) or 0)
        if ini <= sem_int <= fin:
            return s.get("Temporada", "Regular")

        # Validación de módulo 100 por año
        w_ini = ini % 100 if ini > 100 else ini
        w_fin = fin % 100 if fin > 100 else fin
        w_curr = sem_int % 100
        if w_ini <= w_fin and w_ini <= w_curr <= w_fin:
            return s.get("Temporada", "Regular")
        elif w_ini > w_fin and (w_curr >= w_ini or w_curr <= w_fin):
            return s.get("Temporada", "Regular")

    return "Every Day / Regular"

def calcular_dia_tentativo_enraizamiento(dia_pico: int = 0) -> str:
    """
    Calcula el día tentativo de enraizamiento para que el pico de cosecha ocurra los JUEVES.
    Formula adaptada del libro legacy: fecha base jueves - dia_pico modulo 7.
    Si cae en domingo, se traslada a lunes.
    """
    # 8 de enero de 2026 fue Jueves (referencia ISO estándar de la empresa)
    dia_base_jueves = 3  # Lunes=0, Martes=1, Miércoles=2, Jueves=3, Viernes=4, Sábado=5, Domingo=6
    offset = (dia_pico or 0) % 7
    dia_num = (dia_base_jueves - offset) % 7
    dias_nombres = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]
    dia_nombre = dias_nombres[dia_num]
    if dia_nombre == "Domingo":
        dia_nombre = "Lunes"
    return dia_nombre

def modular_esquejes_cama_completa(esq: int, cap_cama: int = 5200, min_camas: int = 0) -> int:
    """Modula una cantidad de esquejes al múltiplo entero más cercano de cap_cama (5,200 por defecto) para evitar retazos."""
    if esq <= 0 or cap_cama <= 0:
        return 0
    camas = int(round(esq / float(cap_cama)))
    if min_camas > 0:
        camas = max(min_camas, camas)
    return camas * int(cap_cama)

def calcular_transferencia_compensacion(needed: int, surplus_val: int) -> int:
    """
    Calcula el volumen exacto de esquejes a transferir respetando las reglas de cama completa:
    1. Umbral mínimo de cama completa (5,200 esquejes / ~46 bandejas de 112 cavidades).
       Tanto el déficit como el excedente disponible deben permitir al menos 1 cama completa (≥ 2,600 para aproximar a 5,200).
       Déficits menores se absorben en campo o se reprograman para no fraccionar camas.
    2. Respeto estricto de capacidad de camas:
       La transferencia se modula en múltiplos enteros de camas completas (1 cama = 5,200 esquejes).
    """
    if needed < 2600 or surplus_val < 2600:
        return 0
    
    max_posible = min(needed, surplus_val)
    camas = int(round(max_posible / 5200.0))
    if camas < 1:
        return 0
        
    volumen_modulado = camas * 5200
    if volumen_modulado > max_posible and (camas - 1) >= 1:
        volumen_modulado = (camas - 1) * 5200
    elif volumen_modulado > max_posible:
        return 0
        
    return volumen_modulado

def _safe_int(val, default: int = 0) -> int:
    num = pd.to_numeric(val, errors='coerce')
    if pd.isna(num):
        return default
    return int(num)

def calcular_esquejes_efectivos_clavar(row: dict | pd.Series) -> int:
    """
    Calcula los esquejes efectivos a clavar en banco:
    - Para variedades del plano maestro (Esquejes_Requeridos > 0):
      Requerido + Compensacion_Volumen - Reprogramado_Siguiente_Semana.
    - Para variedades extemporáneas (Esquejes_Requeridos == 0):
      Si asumió compensación (Compensacion_Volumen > 0): clava al menos ese volumen compensado.
      Si no compensó a nadie (Compensacion_Volumen == 0): clava el Total_Disponible físico que llegó/existe.
    """
    req = _safe_int(row.get('Esquejes_Requeridos', 0))
    comp = _safe_int(row.get('Compensacion_Volumen', 0))
    rep = _safe_int(row.get('Reprogramado_Siguiente_Semana', 0))
    disp = _safe_int(row.get('Total_Disponible', 0))

    if req > 0:
        raw_val = max(0, req + comp - rep)
    else:
        # Variedad Extemporánea: solo se clava si asumió compensación; de lo contrario queda en cuarto frío
        raw_val = max(0, min(disp, comp)) if (comp > 0 and disp > 0) else (max(0, comp) if comp > 0 else 0)
    mod_val = modular_esquejes_cama_completa(raw_val, ESQUEJES_POR_CAMA_ESTANDAR, min_camas=1 if raw_val >= 2600 else 0)
    if disp > 0 and mod_val > disp:
        # Tope físico por inventario real en múltiplos enteros de bandejas de 112
        mod_val = (disp // 112) * 112
    return mod_val

def calcular_estado_disponibilidad(row: dict | pd.Series) -> str:
    """
    Clasifica el estado del inventario aplicando la regla de negocio:
    - Si la variedad es extemporánea (Esquejes_Requeridos == 0): distintivo morado 🟣 con volumen a clavar o aportado.
    - Diferencias de volumen <= 500 esquejes son DESPRECIABLES y se consideran en tolerancia 🟢.
    - Solo se alertan como faltante crítico 🔴 si el déficit supera los 500 esquejes.
    """
    rep = _safe_int(row.get('Reprogramado_Siguiente_Semana', 0))
    comp = _safe_int(row.get('Compensacion_Volumen', 0))
    dif = _safe_int(row.get('Diferencia_Saldo', 0))
    req = _safe_int(row.get('Esquejes_Requeridos', 0))
    clavar = _safe_int(row.get('Esquejes_Efectivos_Clavar', 0))

    curr_est = str(row.get('Estado_Disponibilidad', ''))
    if "Excedente Aprovechado" in curr_est:
        return curr_est
    if "Excedente en Frío" in curr_est:
        return curr_est

    # Variedad extemporánea (no estaba en el plano maestro semanal, req == 0)
    if req == 0:
        if comp > 0:
            return f"🟣 Extemporáneo (Compensó {comp:,d})"
        elif clavar > 0:
            return f"🟣 Extemporáneo ({clavar:,d} a clavar)"
        elif dif > 0:
            return f"🟣 Extemporáneo (+{dif:,d} en frío)"
        else:
            return "🟣 Extemporáneo (0)"

    if rep > UMBRAL_DIFERENCIA_DESPRECIABLE:
        return f"🔴 Reprog. Sig. Sem. (-{rep:,d})"
    elif comp > 0:
        return f"🟡 Asume Compensación (+{comp:,d})"
    elif comp < 0:
        return f"🟢 Déficit Cubierto ({comp:,d})"
    elif abs(dif) <= UMBRAL_DIFERENCIA_DESPRECIABLE:
        if dif == 0:
            return "🟢 Completo (100%)"
        elif dif > 0:
            return f"🟢 En Tolerancia (+{dif:,d})"
        else:
            return f"🟢 En Tolerancia ({dif:,d})"
    elif dif > UMBRAL_DIFERENCIA_DESPRECIABLE:
        if dif < MINIMO_COMPENSACION_ESQUEJES:
            return f"🔵 Remanente Frío (<0.5 cam, +{dif:,d})"
        else:
            return f"🔵 Excedente Viable (≥0.5 cam, +{dif:,d})"
    else: # dif < -500
        if abs(dif) < MINIMO_COMPENSACION_ESQUEJES:
            return f"🔴 Faltante (<0.5 cam, {dif:,d})"
        else:
            return f"🔴 Faltante Crítico ({dif:,d})"

def es_inventario_sin_calcular(req_inv, efec_inv, disp_inv, plan_req_lote, comp, reprog, aprobado) -> bool:
    """
    ENR-SALDO-01: decide si una fila de inventario es "sin calcular" frente a un "0 decidido".

    Es "sin calcular" (hay que tomar el requerido del plan y calcular los efectivos) SOLO si:
      - requeridos y efectivos del inventario estan en 0,
      - hay disponible fisico (>0),
      - el lote del plan pide algo (>0),
      - no hay decision de compensacion ni reprogramacion,
      - y la semana NO esta aprobada.

    Cualquier otro caso es un "0 decidido" (semana aprobada, compensacion/reprog, lote
    descartado por techo con plan_req=0, o variedad del plan sin stock disp=0) y se respeta.
    """
    return (
        _safe_int(req_inv) == 0
        and _safe_int(efec_inv) == 0
        and _safe_int(disp_inv) > 0
        and _safe_int(plan_req_lote) > 0
        and _safe_int(comp) == 0
        and _safe_int(reprog) == 0
        and not bool(aprobado)
    )


def tope_material_cama_completa(disp_inv, cap_cama, umbral) -> int:
    """
    ENR-SALDO-01: maximo en CAMAS COMPLETAS (multiplo de cap_cama) que permite el material
    disponible, admitiendo un faltante <= umbral (tolerancia despreciable, hoy 500) para
    completar la ultima cama, igual que hace la semana aprobada. Devuelve 0 sin material.
    """
    disp_inv = _safe_int(disp_inv)
    cap = int(cap_cama or 5200)
    umbral = _safe_int(umbral)
    if disp_inv <= 0 or cap <= 0:
        return 0
    return ((disp_inv + umbral) // cap) * cap


def total_esquejes_plan_maestro(lotes, campo: str = 'Esquejes_Plan_Real') -> int:
    """
    ENR-SALDO-01: suma de un campo de esquejes del plan de la semana, EXCLUYENDO variedades
    extemporaneas (Es_Extemporaneo), que no forman parte del plan.
    Por defecto suma 'Esquejes_Plan_Real' (plan de produccion real, sin respaldo del pedido).
    Con campo='Esquejes_Meta_Plan' suma el plan con respaldo del pedido donde el plan calla.
    """
    return sum(
        _safe_int(l.get(campo, 0))
        for l in (lotes or [])
        if not l.get('Es_Extemporaneo', False)
    )


def prog_plano_por_variedad(det_rows) -> dict:
    """
    ENR-SALDO-01: fuente UNICA para la columna PROG. PLANO del inventario = el plano
    corregido por variedad (los mismos esquejes que clava el plano, KPI incluido).
    Incluye extemporaneos (fuera del plan) para que tabla = KPI = plano (p.ej. Hertz 5.200).
    Devuelve {variedad.lower(): {"esquejes": int, "motivo": str, "extemporaneo": bool}}.
    """
    mapa = {}
    for r in (det_rows or []):
        vk = str(r.get("Variedad") or "").strip().lower()
        if not vk:
            continue
        esq = _safe_int(r.get("Esquejes", 0))
        es_ext = bool(r.get("Es_Extemporaneo", False))
        if es_ext:
            motivo = "Fuera del plan de produccion (extemporaneo)"
        elif esq == 0:
            motivo = str(r.get("Decision_SOP") or "")
        else:
            motivo = ""
        # SOP-LOGIC-07a: con sublotes hay varias filas por variedad -> SUMAR esquejes (no sobrescribir),
        # para que tabla = KPI = plano. El motivo informativo se conserva del primer sublote con esquejes>0;
        # si todos son 0, el de la ultima fila.
        if vk in mapa:
            mapa[vk]["esquejes"] += esq
            mapa[vk]["extemporaneo"] = mapa[vk]["extemporaneo"] or es_ext
            if not mapa[vk].get("motivo") and motivo:
                mapa[vk]["motivo"] = motivo
        else:
            mapa[vk] = {"esquejes": esq, "motivo": motivo, "extemporaneo": es_ext}
    return mapa


def pedido_sin_plan_semana(lotes) -> int:
    """
    ENR-SALDO-01: esquejes pedidos para variedades SIN plan de produccion esa semana
    (plan_aprobado = 0 o sin fila). Es la diferencia entre el plan con respaldo (Meta_Plan)
    y el plan real, sobre lotes no extemporaneos. Se muestra aparte, NO como plan.
    """
    return (
        total_esquejes_plan_maestro(lotes, 'Esquejes_Meta_Plan')
        - total_esquejes_plan_maestro(lotes, 'Esquejes_Plan_Real')
    )


def _norm_sem_libro(s) -> str:
    """Normaliza una semana a 'YYYYWW' sin la 'S' ni decimales."""
    return str(s if s is not None else '').replace('S', '').split('.')[0].strip()


def construir_fenologia_map(curvas_dyn: dict, variedades_db: dict,
                            dia_pico_default: int = 77, aprov_default: float = 0.806) -> dict:
    """
    SOP-LOGIC-07a: mapa de fenologia por variedad (misma fuente y regla que el corrimiento del plano):
        semanas_cosecha = round(dia_pico / 7)   y   aprovechamiento biologico.
    Prioriza curvas_dyn (77 dias default), luego variedades_db (dia_pico, aprov_pp), luego defaults.
    Devuelve {variedad_lower: {'sc': semanas_cosecha, 'aprov': aprov}}.
    """
    out: dict = {}
    curvas_dyn = curvas_dyn or {}
    # curvas_dyn viene con el nombre tal cual de la variedad; indexar por lower para buscar.
    cdyn_low = {}
    for nombre, info in curvas_dyn.items():
        cdyn_low[str(nombre).strip().lower()] = info
    nombres = set(cdyn_low) | set((variedades_db or {}).keys())
    for v in nombres:
        dp = None
        aprov = None
        info = cdyn_low.get(v)
        if info:
            dp = int(info.get('dia_pico') or 0) or None
            aprov = float(info.get('aprov') or 0) or None
        vo = (variedades_db or {}).get(v)
        if dp is None and vo is not None:
            dp = int(getattr(vo, 'dia_pico', 0) or 0) or None
        if aprov is None and vo is not None:
            aprov = float(getattr(vo, 'aprov_pp', 0) or 0) or None
        dp = dp or dia_pico_default
        aprov = aprov if (aprov and aprov > 0) else aprov_default
        out[v] = {'sc': int(round(dp / 7.0)), 'aprov': aprov}
    return out


def construir_libro_plan_sin_cubrir(
    plan_comercial_map: dict,
    ejec_rows: list,
    pedidos_rows: list,
    fenologia_map: dict,
    semana_enraiz_plan: str,
    programa_supuesto: dict = None,
    aprov_default: float = 0.806,
    semanas_cosecha_default: int = 11,
) -> tuple:
    """
    SOP-LOGIC-07a: Construye el "libro" de plan sin cubrir por (variedad, semana_cosecha), EN TALLOS.

        libro[(v, cosecha)] = max(0, plan_real - ejecutado_real - pedidos_firmes_futuros - programa_supuesto)

    Todo en tallos (misma unidad que plan_comercial_map). La semana de cosecha se calcula por la
    FENOLOGIA de cada variedad: cosecha = siembra + round(dia_pico/7) (fenologia_map[v]['sc']),
    igual que el corrimiento del plano; el aprovechamiento sale de la misma fuente (fenologia_map[v]['aprov']).

    - EJECUTADO: solo semanas de enraizamiento CERRADAS (< la planificada) y CARGADAS
      (suma de esquejes_reales de la semana > 0). En una semana cargada, real 0 es 0 de verdad.
      Siembra = semana_siembra_proyectada; fallback enraiz + SEMANAS_ENRAIZAMIENTO.
    - PROGRAMA SUPUESTO: semanas intermedias SIN ejecucion cargada aportan su PROGRAMA (no el pedido),
      ya calculado y encadenado fuera (plano congelado o cadena), como {(v, cosecha): tallos}.
    - PEDIDOS firmes futuros: enraiz = semana_pedido + 1, luego siembra y cosecha por fenologia.
      Solo se reservan los de enraizamiento ESTRICTAMENTE posterior a la planificada.

    Devuelve (libro, meta) con meta = {ejec_tallos, ped_fut_tallos, sup_tallos}.
    """
    plan_norm = _norm_sem_libro(semana_enraiz_plan)
    plan_ref = int(plan_norm) if plan_norm.isdigit() else None
    fenologia_map = fenologia_map or {}

    def _sc(v):
        info = fenologia_map.get(v)
        return int(info['sc']) if info and info.get('sc') else semanas_cosecha_default

    def _aprov(v):
        info = fenologia_map.get(v)
        a = float(info['aprov']) if info and info.get('aprov') else 0.0
        return a if a > 0 else aprov_default

    ejec_tallos: dict = {}
    ped_tallos: dict = {}

    # --- Ejecutado real por cosecha (solo semanas cerradas y cargadas) ---
    reales_por_sem: dict = {}
    for r in (ejec_rows or []):
        se = _norm_sem_libro(r.get('semana_enraizamiento'))
        if se.isdigit():
            reales_por_sem[se] = reales_por_sem.get(se, 0) + int(r.get('esquejes_reales') or 0)

    for r in (ejec_rows or []):
        se = _norm_sem_libro(r.get('semana_enraizamiento'))
        if not se.isdigit():
            continue
        if plan_ref is not None and int(se) >= plan_ref:
            continue  # solo semanas cerradas
        if reales_por_sem.get(se, 0) <= 0:
            continue  # semana NO cargada (sin filas con reales) -> va por programa supuesto
        v = str(r.get('variedad', '')).strip().lower()
        if not v:
            continue
        esq = int(r.get('esquejes_reales') or 0)  # en semana cargada, real 0 es 0 de verdad
        if esq <= 0:
            continue
        ss = _norm_sem_libro(r.get('semana_siembra_proyectada'))
        if not ss.isdigit():
            ss = sumar_semanas_iso(se, SEMANAS_ENRAIZAMIENTO)
        cos = _norm_sem_libro(sumar_semanas_iso(ss, _sc(v)))
        ejec_tallos[(v, cos)] = ejec_tallos.get((v, cos), 0.0) + esq * _aprov(v)

    # --- Pedidos firmes futuros por cosecha (fenologia por variedad) ---
    for r in (pedidos_rows or []):
        sp = _norm_sem_libro(r.get('semana_pedido'))
        if not sp.isdigit():
            continue
        enraiz_ped = _norm_sem_libro(sumar_semanas_iso(sp, 1))
        if not enraiz_ped.isdigit():
            continue
        if plan_ref is not None and int(enraiz_ped) <= plan_ref:
            continue  # no reservar la semana en curso ni anteriores
        v = str(r.get('variedad', '')).strip().lower()
        if not v:
            continue
        esq = float(r.get('esquejes') or 0.0)
        if esq <= 0:
            continue
        ss = sumar_semanas_iso(enraiz_ped, SEMANAS_ENRAIZAMIENTO)
        cos = _norm_sem_libro(sumar_semanas_iso(ss, _sc(v)))
        ped_tallos[(v, cos)] = ped_tallos.get((v, cos), 0.0) + esq * _aprov(v)

    # --- Programa supuesto de semanas intermedias (ya en tallos, por cosecha) ---
    sup_tallos: dict = {}
    for k, val in (programa_supuesto or {}).items():
        v = str(k[0]).strip().lower()
        cos = _norm_sem_libro(k[1])
        sup_tallos[(v, cos)] = sup_tallos.get((v, cos), 0.0) + float(val or 0.0)

    # --- Libro: plan sin cubrir (tallos) ---
    libro: dict = {}
    claves = set(plan_comercial_map) | set(ejec_tallos) | set(ped_tallos) | set(sup_tallos)
    for k in claves:
        plan = float(plan_comercial_map.get(k, 0) or 0)
        cubierto = ejec_tallos.get(k, 0.0) + ped_tallos.get(k, 0.0) + sup_tallos.get(k, 0.0)
        libro[k] = max(0.0, plan - cubierto)

    return libro, {
        "ejec_tallos": ejec_tallos,
        "ped_fut_tallos": ped_tallos,
        "sup_tallos": sup_tallos,
    }


def calcular_semana_siembra_desde_enraizamiento(sem_enraizamiento_str: str) -> str:
    """
    Calcula la semana ISO de siembra a campo a partir de la semana de enraizamiento.
    Regla agronómica: 3 semanas bajo cámara de nebulización / bancos (Sem_Siembra = Sem_Enraizamiento + 3).
    """
    res = sumar_semanas_iso(str(sem_enraizamiento_str), SEMANAS_ENRAIZAMIENTO)
    if res:
        return res
    logger.warning(f"No se pudo calcular semana de siembra desde enraizamiento '{sem_enraizamiento_str}'")
    return str(sem_enraizamiento_str)

def obtener_tolerancia_sobrecupo_sop() -> tuple[float, float, float]:
    """
    Lee el porcentaje máximo de sobrecupo parametrizado en Configuración Finca
    (por defecto 15% -> 115% máximo sobre el Plan S&OP).
    Retorna (exceso_decimal, factor_max, pct_max), ej. (0.15, 1.15, 115.0).
    """
    try:
        from app.core.config_provider import get_config
        pct = float(get_config().get_tolerancia_sobrecupo_pct())
        pct = max(0.0, min(pct, 50.0))
        exceso = round(pct / 100.0, 4)
        factor = round(1.0 + exceso, 4)
        return exceso, factor, round(factor * 100.0, 1)
    except Exception as exc_tol:
        logger.warning(f"Error consultando tolerancia sobrecupo S&OP: {exc_tol}")
        return MAX_EXCESO_PLAN_PCT, TOLERANCIA_MAX_PLAN_SOP, TOLERANCIA_MAX_PLAN_PCT

def obtener_catalogo_variedades_enraizamiento(db: Session = None) -> tuple[list[str], dict[str, tuple[str, str]]]:
    """
    Retorna (lista_nombres_ordenados, mapa_variedad_lower) desde SQLite (tabla variedades).
    Cada entrada en mapa_variedad_lower mapea nombre.lower() -> (flor, color).
    """
    close_sess = db is None
    session = db if db is not None else SessionLocal()
    mapa_variedad: dict[str, tuple[str, str]] = {}
    nombres: set[str] = set()
    try:
        filas = session.query(Variedad).order_by(Variedad.nombre).all()
        for v in filas:
            if v.nombre and str(v.nombre).strip():
                nom = str(v.nombre).strip()
                nombres.add(nom)
                mapa_variedad[nom.lower()] = (
                    str(v.flor).strip() if v.flor else "Estándar",
                    str(v.color).strip() if v.color else "Mix"
                )
        return sorted(nombres), mapa_variedad
    except Exception as e:
        logger.error(f"Error consultando catálogo de variedades: {e}")
        return [], {}
    finally:
        if close_sess:
            session.close()

