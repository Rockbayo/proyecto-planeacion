import os
import logging
from datetime import date, datetime, timedelta
import pandas as pd
from sqlalchemy.orm import Session, joinedload
from app.models.models import Variedad, Siembra, EstadoSiembra, InventarioEsquejes, EjecucionEnraizamiento
from app.core.database import SessionLocal
from app.services.forecast_service import isocalendar_to_string, calcular_curvas_dinamicas
from app.services.mva_service import (
    generar_plan_mva,
    sincronizar_plan_detallado_desde_pedido_master
)

logger = logging.getLogger(__name__)
from app.services.ocupacion_service import (
    resolver_bloque_tentativo, 
    calcular_ocupacion_semanal_52w,
    consultar_camas_disponibles_campo,
    obtener_dimensiones_camas_bloques
)

def asegurar_sincronizacion_pedido_y_plan_detallado(db: Session = None, archivo_pedido: str = "PedidoConsolidado_master.xlsx") -> None:
    """
    Verifica que la base de datos SQLite (tabla plan_aprobado_detallado) esté sincronizada
    con pedidos_consolidados de forma determinística sin depender de archivos estáticos.
    """
    from app.models.models import PlanAprobadoDetallado, PedidoConsolidado

    close_db = False
    if db is None:
        db = SessionLocal()
        close_db = True
    try:
        count_det = db.query(PlanAprobadoDetallado).count()
        count_ped = db.query(PedidoConsolidado).count()
        if count_det == 0 and count_ped > 0:
            sincronizar_plan_detallado_desde_pedido_master(db=db)
    except Exception:
        pass
    finally:
        if close_db:
            db.close()


# Constantes Maestras de Enraizamiento y Propagación (SSOT: config_provider)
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

def calcular_bandejas_redondeadas(esquejes: float) -> int:
    """
    Calcula el número de bandejas de 112 cavidades redondeando al entero más cercano (round).
    Ejemplo de negocio: 46.4 bandejas -> 46 bandejas (no 47).
    Si esquejes <= 0, retorna 0. Si esquejes > 0, garantiza al menos 1 bandeja.
    """
    if not esquejes or float(esquejes) <= 0:
        return 0
    return max(1, int(round(float(esquejes) / CAVIDADES_POR_BANDEJA)))

# Jornadas Laborales Efectivas (con deducción de 30 min de almuerzo Lunes a Viernes)
HORAS_JORNADA = {
    "Lunes": 7.5,       # 6:00 am - 2:00 pm (8.0h brutas - 0.5h almuerzo = 7.5h)
    "Martes": 7.5,      # 6:00 am - 2:00 pm (8.0h brutas - 0.5h almuerzo = 7.5h)
    "Miércoles": 7.0,   # 6:00 am - 1:30 pm (7.5h brutas - 0.5h almuerzo = 7.0h)
    "Jueves": 7.5,      # 6:00 am - 2:00 pm (8.0h brutas - 0.5h almuerzo = 7.5h) - Clavado clave
    "Viernes": 7.5,     # 6:00 am - 2:00 pm (8.0h brutas - 0.5h almuerzo = 7.5h)
    "Sábado": 5.0,      # 6:00 am - 11:00 am (5.0h sin almuerzo = 5.0h)
    "Domingo": 0.0      # 0h estándar (descanso protegido)
}

# Jornada en Temporada Pico (Domingo activo)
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
    if pd.isna(val):
        return ""
    s = str(val).strip()
    if s.endswith('.0'):
        s = s[:-2]
    s = s.replace('S', '').replace('s', '').strip()
    if len(s) == 4 and s.isdigit():
        return f"20{s}"
    return s

def restar_semanas_iso(sem_str: str, n_semanas: int = 3) -> str:
    """Resta n semanas de calendario ISO manejando transiciones de año."""
    s = normalizar_codigo_semana(sem_str)
    if not s or len(s) < 6:
        return ""
    y = int(s[:4])
    w = int(s[4:])
    dt = date.fromisocalendar(y, w, 1) - timedelta(weeks=n_semanas)
    iso = dt.isocalendar()
    return f"{iso.year}{iso.week:02d}"

def sumar_semanas_iso(sem_str: str, n_semanas: int = 3) -> str:
    """Suma n semanas de calendario ISO manejando transiciones de año."""
    s = normalizar_codigo_semana(sem_str)
    if not s or len(s) < 6:
        return ""
    y = int(s[:4])
    w = int(s[4:])
    dt = date.fromisocalendar(y, w, 1) + timedelta(weeks=n_semanas)
    iso = dt.isocalendar()
    return f"{iso.year}{iso.week:02d}"

def cargar_temporadas_config() -> list[dict]:
    """Carga las ventanas oficiales de temporada desde la configuración SQLite SSOT."""
    try:
        from app.core.config_provider import get_config
        cfg = get_config()
        temps = cfg.get_temporadas() if cfg else []
        if temps:
            return temps
    except Exception:
        pass
    return [
        {"Temporada": "Fall", "Semana Inicio": 202632, "Semana Fin": 202646},
        {"Temporada": "Navidad", "Semana Inicio": 202648, "Semana Fin": 202650},
        {"Temporada": "San valentin", "Semana Inicio": 202703, "Semana Fin": 202705},
        {"Temporada": "Madres", "Semana Inicio": 202716, "Semana Fin": 202718},
        {"Temporada": "Summer", "Semana Inicio": 202719, "Semana Fin": 202731}
    ]

def clasificar_temporada_semana(sem_int: int) -> str:
    """Asigna la temporada comercial según las ventanas oficiales de la empresa."""
    seasons = cargar_temporadas_config()
    for s in seasons:
        ini = s.get("Semana Inicio", 0)
        fin = s.get("Semana Fin", 0)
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

def aplicar_corrimiento_fenologico_a_plan(df_det: pd.DataFrame, db: Session = None) -> pd.DataFrame:
    """
    Enriquece el plan aprobado con parámetros fenológicos y biológicos dinámicos:
    - Semana_Enraizamiento = restar_semanas_iso(Semana_Siembra, 3).
    - Semana_Pedido_MV = restar_semanas_iso(Semana_Siembra, 4).
    - Asigna dia_pico, dia_inicio y aprovechamiento biológico individual por variedad.
    - Semana_Cosecha biológica real = sumar_semanas_iso(Semana_Siembra, round(dia_pico / 7.0)).
    - Asigna el día tentativo de clavado (Lunes a Sábado) para que el pico de corte coincida
      con el JUEVES de la semana de cosecha objetivo (calcular_dia_tentativo_enraizamiento).
    - Proyecta los tallos comerciales esperados según el aprovechamiento biológico de cada variedad.
    """
    if df_det.empty:
        return df_det

    vars_db = {}
    curvas_dyn = {}
    if db is not None:
        try:
            vars_db = {v.nombre.strip().lower(): v for v in db.query(Variedad).all()}
            curvas_dyn = calcular_curvas_dinamicas(db=db)
        except Exception:
            pass

    records = []
    for _, r in df_det.iterrows():
        v_name = str(r['Variedad']).strip()
        v_norm = v_name.lower()
        esq = int(r['Esquejes'])
        sem_s_orig = int(r['Semana_Siembra'])
        sem_s = str(sem_s_orig)
        sem_e = restar_semanas_iso(sem_s, SEMANAS_ENRAIZAMIENTO)
        sem_p = restar_semanas_iso(sem_s, 4)

        dp = 77
        aprov = 0.806
        dia_ini = 70
        if v_name in curvas_dyn:
            dp = int(curvas_dyn[v_name].get('dia_pico', 77))
            aprov = float(curvas_dyn[v_name].get('aprov', 0.806))
            dia_ini = int(curvas_dyn[v_name].get('dia_inicio', 70))
        elif v_norm in vars_db:
            vo = vars_db[v_norm]
            dp = int(vo.dia_pico) if vo.dia_pico else 77
            aprov = float(vo.aprov_pp) if vo.aprov_pp else 0.806
            dia_ini = int(vo.dia_inicio) if vo.dia_inicio else 70

        # Semana de cosecha biológica esperada
        sem_c = sumar_semanas_iso(sem_s, int(round(dp / 7.0)))

        camas = round(esq / 5200.0, 1)
        bandejas = calcular_bandejas_redondeadas(esq)
        tallos_esp = int(round(esq * aprov))
        dia_tentativo = calcular_dia_tentativo_enraizamiento(dp)

        records.append({
            "Flor": r.get('Flor', 'Standard'),
            "Color": r.get('Color', 'Mix'),
            "Variedad": v_name,
            "Esquejes": esq,
            "Camas": camas,
            "Bandejas_112": bandejas,
            "Dia_Inicio": dia_ini,
            "Dia_Pico": dp,
            "Dia_Tentativo": dia_tentativo,
            "Aprov_PP": aprov,
            "Tallos_Esperados": tallos_esp,
            "Semana_Siembra_Original": sem_s_orig,
            "Semana_Siembra": sem_s,
            "Semana_Enraizamiento": sem_e,
            "Semana_Pedido_MV": sem_p,
            "Semana_Cosecha": sem_c,
            "Es_Corrimiento": False
        })

    return pd.DataFrame(records)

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
        except Exception:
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
            except Exception:
                pass

    # Modo plataforma base o fallback consultando SQLite directamente
    try:
        df_mrp = generar_plan_mva(filepath=None, week_is="Pedido")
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
    except Exception:
        return []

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
    dias_activos = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado"]

    for lote in lotes_ordenados:
        es_temprano = lote.get('Prioridad_Clavado_Temprano', False)
        dia_tentativo = lote.get('Dia_Tentativo', 'Lunes' if es_temprano else 'Jueves')
        if dia_tentativo not in carga_actual or dia_tentativo == 'Domingo':
            dia_tentativo = 'Lunes' if es_temprano else 'Jueves'

        # Si el lote tiene prioridad de clavado temprano, intentar Lunes primero, luego Martes
        if es_temprano:
            if (carga_actual.get('Lunes', 0) + lote['Esquejes']) <= max_por_dia.get('Lunes', 999999):
                lote['Dia_Programado'] = 'Lunes'
                carga_actual['Lunes'] += lote['Esquejes']
            elif (carga_actual.get('Martes', 0) + lote['Esquejes']) <= max_por_dia.get('Martes', 999999):
                lote['Dia_Programado'] = 'Martes'
                carga_actual['Martes'] += lote['Esquejes']
            elif (carga_actual.get(dia_tentativo, 0) + lote['Esquejes']) <= max_por_dia.get(dia_tentativo, 999999):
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
        except Exception:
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
            except Exception:
                pass

    if df_sem.empty:
        df_mrp = generar_plan_mva(filepath=None, week_is="Pedido")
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
            df_inv_disco = cargar_inventario_recepcion(semana_enraizamiento)
            if df_inv_disco is not None and not df_inv_disco.empty:
                df_inventario_ajustado = df_inv_disco
        except Exception:
            pass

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
                    esq_efect_raw = int(pd.to_numeric(r_inv.get('Esquejes_Efectivos_Clavar', lote['Esquejes']), errors='coerce') or 0)
                    cap_cama_lote = int(lote.get('Capacidad_Cama_Bloque') or 5200)
                    esq_efect = modular_esquejes_cama_completa(esq_efect_raw, cap_cama_lote, min_camas=1 if esq_efect_raw >= 2600 else 0)
                    comp = int(pd.to_numeric(r_inv.get('Compensacion_Volumen', 0), errors='coerce') or 0)
                    reprog = int(pd.to_numeric(r_inv.get('Reprogramado_Siguiente_Semana', 0), errors='coerce') or 0)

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
                    esq_efect_raw = int(pd.to_numeric(r_inv.get('Esquejes_Efectivos_Clavar', 0), errors='coerce') or 0)
                    if esq_efect_raw <= 0:
                        # Si no se calculó previamente, los extemporáneos clavan su total disponible físico
                        esq_efect_raw = int(pd.to_numeric(r_inv.get('Total_Disponible', 0), errors='coerce') or 0)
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
                        comp_ext = int(pd.to_numeric(r_inv.get('Compensacion_Volumen', 0), errors='coerce') or 0)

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
        import sqlite3
        from app.core.paths import get_db_path
        conn_canc = sqlite3.connect(str(get_db_path()))
        try:
            df_canc_vig = pd.read_sql(
                "SELECT variedad as Variedad, semana_clavado as Semana_Clavado, semana_cancelacion as Semana_Cancelacion, "
                "semana_siembra as Semana_Siembra, esquejes_a_cancelar as Esquejes_a_Cancelar, severidad_sop as Severidad_SOP, "
                "accion_operativa as Accion_Operativa, motivo_gobernanza as Motivo_Gobernanza, descontar_plano as Descontar_Plano "
                "FROM cancelaciones_sop WHERE estado = 'VIGENTE'",
                conn_canc
            )
        finally:
            conn_canc.close()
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
                        esq_canc = int(pd.to_numeric(r_canc.get('Esquejes_a_Cancelar', 0), errors='coerce') or 0)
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
    semanas_base = obtener_semanas_enraizamiento_disponibles(modo_plan="plataforma_base")
    dict_plat = {s['Semana_Enraizamiento']: s['Total_Esquejes'] for s in semanas_base}

    # Proyección Plan Aprobado / Dinámico
    dict_ana = {}
    dict_camas_siembra = {}
    dict_tallos_cosecha = {}

    df_det = pd.DataFrame()
    try:
        from app.services.database_sync_service import obtener_plan_aprobado_detallado_df
        df_det = obtener_plan_aprobado_detallado_df(db=db)
    except Exception:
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
        except Exception:
            pass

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
        except Exception:
            pass

    return {
        "df_comp_enraizamiento": df_comp_enraizamiento,
        "df_liberacion_camas": df_liberacion_camas,
        "df_cosecha_vs_plan": df_cosecha_vs_plan
    }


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

def calcular_esquejes_efectivos_clavar(row: dict | pd.Series) -> int:
    """
    Calcula los esquejes efectivos a clavar en banco:
    - Para variedades del plano maestro (Esquejes_Requeridos > 0):
      Requerido + Compensacion_Volumen - Reprogramado_Siguiente_Semana.
    - Para variedades extemporáneas (Esquejes_Requeridos == 0):
      Si asumió compensación (Compensacion_Volumen > 0): clava al menos ese volumen compensado.
      Si no compensó a nadie (Compensacion_Volumen == 0): clava el Total_Disponible físico que llegó/existe.
    """
    req = int(pd.to_numeric(row.get('Esquejes_Requeridos', 0), errors='coerce') or 0)
    comp = int(pd.to_numeric(row.get('Compensacion_Volumen', 0), errors='coerce') or 0)
    rep = int(pd.to_numeric(row.get('Reprogramado_Siguiente_Semana', 0), errors='coerce') or 0)
    disp = int(pd.to_numeric(row.get('Total_Disponible', 0), errors='coerce') or 0)

    if req > 0:
        raw_val = max(0, req + comp - rep)
    else:
        # Variedad Extemporánea
        if comp > 0:
            raw_val = max(0, min(disp, comp)) if disp > 0 else max(0, comp)
        else:
            raw_val = max(0, disp)
    return modular_esquejes_cama_completa(raw_val, ESQUEJES_POR_CAMA_ESTANDAR, min_camas=1 if raw_val >= 2600 else 0)

def calcular_estado_disponibilidad(row: dict | pd.Series) -> str:
    """
    Clasifica el estado del inventario aplicando la regla de negocio:
    - Si la variedad es extemporánea (Esquejes_Requeridos == 0): distintivo morado 🟣 con volumen a clavar o aportado.
    - Diferencias de volumen <= 500 esquejes son DESPRECIABLES y se consideran en tolerancia 🟢.
    - Solo se alertan como faltante crítico 🔴 si el déficit supera los 500 esquejes.
    """
    rep = int(pd.to_numeric(row.get('Reprogramado_Siguiente_Semana', 0), errors='coerce') or 0)
    comp = int(pd.to_numeric(row.get('Compensacion_Volumen', 0), errors='coerce') or 0)
    dif = int(pd.to_numeric(row.get('Diferencia_Saldo', 0), errors='coerce') or 0)
    req = int(pd.to_numeric(row.get('Esquejes_Requeridos', 0), errors='coerce') or 0)
    clavar = int(pd.to_numeric(row.get('Esquejes_Efectivos_Clavar', 0), errors='coerce') or 0)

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

def cargar_inventario_recepcion(semana_enraizamiento: str = None, db: Session = None) -> pd.DataFrame:
    """
    Carga el inventario de esquejes disponible desde SQLite (Fuente Única de Verdad: tabla inventario_esquejes)
    con fallback a Recepcion_Inventario_Esquejes.csv.
    """
    cols_order = [
        "Semana_Enraizamiento", "Fecha_Ingreso", "Flor", "Color", "Variedad",
        "Stock_Cuarto_Frio", "Esquejes_Recepcion", "Bajas_Descartes",
        "Total_Disponible", "Esquejes_Requeridos", "Diferencia_Recepcion",
        "Compensacion_Volumen", "Reprogramado_Siguiente_Semana", "Esquejes_Efectivos_Clavar",
        "Diferencia_Saldo", "Bandejas_112_Disponibles", "Remanente_Final",
        "Estado_Disponibilidad", "Estado_Aprobacion", "Observaciones"
    ]

    # 1. Intentar lectura prioritaria desde SQLite
    try:
        session = db if db is not None else SessionLocal()
        close_sess = db is None
        try:
            q = session.query(InventarioEsquejes)
            if semana_enraizamiento:
                sem_clean = normalizar_codigo_semana(semana_enraizamiento)
                q = q.filter(InventarioEsquejes.semana_enraizamiento.in_([sem_clean, str(semana_enraizamiento)]))
            records = q.all()
            if records:
                rows = []
                for r in records:
                    tot_disp = int(r.stock_cuarto_frio or 0) + int(r.esquejes_recepcion or 0) - int(r.bajas_descartes or 0)
                    esq_efec = int(r.esquejes_efectivos_clavar or 0)
                    dif_saldo = tot_disp - esq_efec
                    rows.append({
                        "Semana_Enraizamiento": str(r.semana_enraizamiento),
                        "Fecha_Ingreso": str(r.fecha_ingreso or ""),
                        "Flor": str(r.flor or ""),
                        "Color": str(r.color or ""),
                        "Variedad": str(r.variedad or ""),
                        "Stock_Cuarto_Frio": int(r.stock_cuarto_frio or 0),
                        "Esquejes_Recepcion": int(r.esquejes_recepcion or 0),
                        "Esquejes_Recibidos": int(r.esquejes_recepcion or 0),
                        "Bajas_Descartes": int(r.bajas_descartes or 0),
                        "Total_Disponible": tot_disp,
                        "Esquejes_Requeridos": int(r.esquejes_requeridos or 0),
                        "Diferencia_Recepcion": int(r.diferencia_recepcion or (int(r.esquejes_recepcion or 0) - int(r.esquejes_requeridos or 0))),
                        "Compensacion_Volumen": int(r.compensacion_volumen or 0),
                        "Reprogramado_Siguiente_Semana": int(r.reprogramado_siguiente_semana or 0),
                        "Esquejes_Efectivos_Clavar": esq_efec,
                        "Diferencia_Saldo": dif_saldo,
                        "Bandejas_112_Disponibles": int(r.bandejas_112_disponibles or calcular_bandejas_redondeadas(esq_efec)),
                        "Remanente_Final": int(r.remanente_final or max(0, dif_saldo)),
                        "Estado_Disponibilidad": str(r.estado_disponibilidad or "Disponible"),
                        "Estado_Aprobacion": str(r.estado_aprobacion or "Pendiente Aprobación"),
                        "Observaciones": str(r.observaciones or "")
                    })
                df_db = pd.DataFrame(rows)
                cols_presentes = [c for c in cols_order if c in df_db.columns]
                return df_db[cols_presentes]
        finally:
            if close_sess:
                session.close()
    except Exception:
        pass
    cols_str = ["Semana_Enraizamiento", "Fecha_Ingreso", "Flor", "Color", "Variedad", "Estado_Disponibilidad", "Estado_Aprobacion", "Observaciones"]
    cols_int = [
        "Stock_Cuarto_Frio", "Esquejes_Recepcion", "Esquejes_Recibidos", "Bajas_Descartes",
        "Total_Disponible", "Esquejes_Requeridos", "Diferencia_Recepcion", "Compensacion_Volumen",
        "Reprogramado_Siguiente_Semana", "Esquejes_Efectivos_Clavar", "Diferencia_Saldo",
        "Bandejas_112_Disponibles", "Esquejes_Clavados_Reales", "Remanente_Final"
    ]

    try:
        from app.services.database_sync_service import obtener_inventario_esquejes_df
        df = obtener_inventario_esquejes_df()
        if df is not None and not df.empty:
            df['Semana_Enraizamiento'] = df['Semana_Enraizamiento'].astype(str).apply(normalizar_codigo_semana)
            if semana_enraizamiento:
                sem_target = normalizar_codigo_semana(semana_enraizamiento)
                df = df[df['Semana_Enraizamiento'] == sem_target].copy()

            if not df.empty:
                    # Sincronización de nombres Recepción / Recibidos
                    if 'Esquejes_Recepcion' not in df.columns and 'Esquejes_Recibidos' in df.columns:
                        df['Esquejes_Recepcion'] = df['Esquejes_Recibidos']
                    elif 'Esquejes_Recibidos' not in df.columns and 'Esquejes_Recepcion' in df.columns:
                        df['Esquejes_Recibidos'] = df['Esquejes_Recepcion']
                    elif 'Esquejes_Recepcion' not in df.columns and 'Esquejes_Recibidos' not in df.columns:
                        df['Esquejes_Recepcion'] = 0
                        df['Esquejes_Recibidos'] = 0

                    # Retrocompatibilidad de columnas
                    if 'Stock_Cuarto_Frio' not in df.columns:
                        df['Stock_Cuarto_Frio'] = 0
                    if 'Bajas_Descartes' not in df.columns:
                        df['Bajas_Descartes'] = 0
                    if 'Compensacion_Volumen' not in df.columns:
                        df['Compensacion_Volumen'] = 0
                    if 'Reprogramado_Siguiente_Semana' not in df.columns:
                        df['Reprogramado_Siguiente_Semana'] = 0
                    if 'Esquejes_Clavados_Reales' not in df.columns:
                        df['Esquejes_Clavados_Reales'] = 0
                    if 'Estado_Aprobacion' not in df.columns:
                        df['Estado_Aprobacion'] = "Pendiente Aprobación"

                    for c in cols_int:
                        if c not in df.columns:
                            df[c] = 0
                        df[c] = pd.to_numeric(df[c], errors='coerce').fillna(0).astype(int)

                    # Cálculos automáticos de diferencias y totales
                    df['Esquejes_Recibidos'] = df['Esquejes_Recepcion']
                    df['Total_Disponible'] = df['Stock_Cuarto_Frio'] + df['Esquejes_Recepcion'] - df['Bajas_Descartes']
                    df['Diferencia_Recepcion'] = df['Esquejes_Recepcion'] - df['Esquejes_Requeridos']
                    df['Esquejes_Efectivos_Clavar'] = df.apply(calcular_esquejes_efectivos_clavar, axis=1)
                    df['Diferencia_Saldo'] = df['Total_Disponible'] - df['Esquejes_Efectivos_Clavar']
                    df['Remanente_Final'] = df['Diferencia_Saldo'].apply(lambda x: max(0, x))
                    df['Bandejas_112_Disponibles'] = df['Esquejes_Efectivos_Clavar'].apply(calcular_bandejas_redondeadas)
                    df['Estado_Disponibilidad'] = df.apply(calcular_estado_disponibilidad, axis=1)

                    for c in cols_str:
                        if c in df.columns:
                            df[c] = df[c].fillna("").astype(str)

                    cols_order = [
                        "Semana_Enraizamiento", "Fecha_Ingreso", "Flor", "Color", "Variedad",
                        "Stock_Cuarto_Frio", "Esquejes_Recepcion", "Bajas_Descartes",
                        "Total_Disponible", "Esquejes_Requeridos", "Diferencia_Recepcion",
                        "Compensacion_Volumen", "Reprogramado_Siguiente_Semana", "Esquejes_Efectivos_Clavar",
                        "Diferencia_Saldo", "Bandejas_112_Disponibles", "Remanente_Final",
                        "Estado_Disponibilidad", "Estado_Aprobacion", "Observaciones"
                    ]
                    cols_final = [c for c in cols_order if c in df.columns]
                    return df[cols_final]
    except Exception:
        pass

    return pd.DataFrame(columns=[
        "Semana_Enraizamiento", "Fecha_Ingreso", "Flor", "Color", "Variedad",
        "Stock_Cuarto_Frio", "Esquejes_Recepcion", "Bajas_Descartes",
        "Total_Disponible", "Esquejes_Requeridos", "Diferencia_Recepcion",
        "Compensacion_Volumen", "Reprogramado_Siguiente_Semana", "Esquejes_Efectivos_Clavar",
        "Diferencia_Saldo", "Bandejas_112_Disponibles", "Remanente_Final",
        "Estado_Disponibilidad", "Estado_Aprobacion", "Observaciones"
    ])

# Alias para compatibilidad con código existente
cargar_inventario_lunes = cargar_inventario_recepcion


def guardar_inventario_recepcion(df_inventario_semana: pd.DataFrame, semana_enraizamiento: str = None, db: Session = None) -> bool:
    """
    Guarda o actualiza los registros de inventario (Cuarto Frío + Recepción - Bajas + Compensación)
    en SQLite (tabla inventario_esquejes) de forma transaccional ACID y sincroniza Recepcion_Inventario_Esquejes.csv como espejo.
    """
    if df_inventario_semana is None or df_inventario_semana.empty:
        return False
    try:
        df_copy = df_inventario_semana.copy()
        sem = normalizar_codigo_semana(semana_enraizamiento if semana_enraizamiento else df_copy['Semana_Enraizamiento'].iloc[0])
        df_copy['Semana_Enraizamiento'] = sem

        # Persistencia Transaccional en SQLite (Fuente Única de Verdad)
        try:
            session = db if db is not None else SessionLocal()
            close_sess = db is None
            try:
                # Borrar registros anteriores de la semana para evitar duplicidad
                session.query(InventarioEsquejes).filter(
                    InventarioEsquejes.semana_enraizamiento.in_([str(sem), normalizar_codigo_semana(sem)])
                ).delete(synchronize_session=False)

                for _, row in df_copy.iterrows():
                    inv_rec = InventarioEsquejes(
                        semana_enraizamiento=str(sem),
                        fecha_ingreso=str(row.get('Fecha_Ingreso', '')),
                        flor=str(row.get('Flor', '')),
                        color=str(row.get('Color', '')),
                        variedad=str(row.get('Variedad', '')),
                        stock_cuarto_frio=int(pd.to_numeric(row.get('Stock_Cuarto_Frio', 0), errors='coerce') or 0),
                        esquejes_recepcion=int(pd.to_numeric(row.get('Esquejes_Recepcion', 0), errors='coerce') or 0),
                        diferencia_recepcion=int(pd.to_numeric(row.get('Diferencia_Recepcion', 0), errors='coerce') or 0),
                        total_disponible=int(pd.to_numeric(row.get('Total_Disponible', 0), errors='coerce') or 0),
                        esquejes_requeridos=int(pd.to_numeric(row.get('Esquejes_Requeridos', 0), errors='coerce') or 0),
                        diferencia_saldo=int(pd.to_numeric(row.get('Diferencia_Saldo', 0), errors='coerce') or 0),
                        bandejas_112_disponibles=int(pd.to_numeric(row.get('Bandejas_112_Disponibles', 0), errors='coerce') or 0),
                        estado_disponibilidad=str(row.get('Estado_Disponibilidad', 'Disponible')),
                        observaciones=str(row.get('Observaciones', '')),
                        bajas_descartes=int(pd.to_numeric(row.get('Bajas_Descartes', 0), errors='coerce') or 0),
                        compensacion_volumen=int(pd.to_numeric(row.get('Compensacion_Volumen', 0), errors='coerce') or 0),
                        reprogramado_siguiente_semana=int(pd.to_numeric(row.get('Reprogramado_Siguiente_Semana', 0), errors='coerce') or 0),
                        esquejes_efectivos_clavar=int(pd.to_numeric(row.get('Esquejes_Efectivos_Clavar', 0), errors='coerce') or 0),
                        remanente_final=int(pd.to_numeric(row.get('Remanente_Final', 0), errors='coerce') or 0),
                        estado_aprobacion=str(row.get('Estado_Aprobacion', 'Aprobado')),
                        bandejas_programadas=int(pd.to_numeric(row.get('Bandejas_Programadas', 0), errors='coerce') or 0),
                        esquejes_clavados_reales=int(pd.to_numeric(row.get('Esquejes_Clavados_Reales', 0), errors='coerce') or 0)
                    )
                    session.add(inv_rec)
                session.commit()
            except Exception:
                session.rollback()
                raise
            finally:
                if close_sess:
                    session.close()
        except Exception as e_sql:
            logger.warning(f"Aviso SQLite inventario_esquejes: {e_sql}")

        # Normalizar nombres Recepción / Recibidos
        if 'Esquejes_Recepcion' not in df_copy.columns and 'Esquejes_Recibidos' in df_copy.columns:
            df_copy['Esquejes_Recepcion'] = df_copy['Esquejes_Recibidos']
        elif 'Esquejes_Recibidos' not in df_copy.columns and 'Esquejes_Recepcion' in df_copy.columns:
            df_copy['Esquejes_Recibidos'] = df_copy['Esquejes_Recepcion']
        
        # Conversión y recálculo de campos numéricos
        cols_num = [
            "Stock_Cuarto_Frio", "Esquejes_Recepcion", "Esquejes_Recibidos", "Bajas_Descartes",
            "Total_Disponible", "Esquejes_Requeridos", "Diferencia_Recepcion", "Compensacion_Volumen",
            "Reprogramado_Siguiente_Semana", "Esquejes_Efectivos_Clavar", "Diferencia_Saldo",
            "Bandejas_112_Disponibles", "Esquejes_Clavados_Reales", "Remanente_Final"
        ]
        for cn in cols_num:
            if cn not in df_copy.columns:
                df_copy[cn] = 0
            df_copy[cn] = pd.to_numeric(df_copy[cn], errors='coerce').fillna(0).astype(int)

        df_copy['Esquejes_Recibidos'] = df_copy['Esquejes_Recepcion']
        df_copy['Total_Disponible'] = df_copy['Stock_Cuarto_Frio'] + df_copy['Esquejes_Recepcion'] - df_copy['Bajas_Descartes']
        df_copy['Diferencia_Recepcion'] = df_copy['Esquejes_Recepcion'] - df_copy['Esquejes_Requeridos']
        df_copy['Esquejes_Efectivos_Clavar'] = df_copy.apply(calcular_esquejes_efectivos_clavar, axis=1)
        df_copy['Diferencia_Saldo'] = df_copy['Total_Disponible'] - df_copy['Esquejes_Efectivos_Clavar']
        df_copy['Remanente_Final'] = df_copy['Diferencia_Saldo'].apply(lambda x: max(0, x))
        df_copy['Bandejas_112_Disponibles'] = df_copy['Esquejes_Efectivos_Clavar'].apply(calcular_bandejas_redondeadas)
        df_copy['Estado_Disponibilidad'] = df_copy.apply(calcular_estado_disponibilidad, axis=1)

        cols_str = ["Semana_Enraizamiento", "Fecha_Ingreso", "Flor", "Color", "Variedad", "Estado_Disponibilidad", "Estado_Aprobacion", "Observaciones"]
        for c in cols_str:
            if c in df_copy.columns:
                df_copy[c] = df_copy[c].fillna("").astype(str)

        cols_order = [
            "Semana_Enraizamiento", "Fecha_Ingreso", "Flor", "Color", "Variedad",
            "Stock_Cuarto_Frio", "Esquejes_Recepcion", "Bajas_Descartes",
            "Total_Disponible", "Esquejes_Requeridos", "Diferencia_Recepcion",
            "Compensacion_Volumen", "Reprogramado_Siguiente_Semana", "Esquejes_Efectivos_Clavar",
            "Diferencia_Saldo", "Bandejas_112_Disponibles", "Remanente_Final",
            "Estado_Disponibilidad", "Estado_Aprobacion", "Observaciones"
        ]
        cols_final = [c for c in cols_order if c in df_copy.columns]
        df_to_save = df_copy[cols_final]

        if 'Variedad' in df_to_save.columns:
            df_to_save = df_to_save.drop_duplicates(subset=['Semana_Enraizamiento', 'Variedad'], keep='last')

        # Sincronizar automáticamente con plan_aprobado_detallado en SQLite
        try:
            sincronizar_plan_detallado_con_inventario_ajustado(sem, df_to_save, db=db)
        except Exception:
            pass

        try:
            from app.core.cache_manager import invalidate_all_sop_caches
            invalidate_all_sop_caches()
        except Exception:
            pass

        return True
    except Exception as e:
        logger.error(f"Error al guardar inventario recepción: {e}")
        return False

# Alias para compatibilidad con código existente
guardar_inventario_lunes = guardar_inventario_recepcion


def _obtener_reprogramados_semana_anterior(sem_actual: str, db: Session = None, solo_aprobada: bool = True) -> dict[str, int]:
    """Obtiene los esquejes reprogramados desde W-1 para evitar arrastrarlos más de +1 semana."""
    reprogramados_previos: dict[str, int] = {}
    if not sem_actual:
        return reprogramados_previos
    try:
        sem_ant = normalizar_codigo_semana(restar_semanas_iso(normalizar_codigo_semana(sem_actual), 1))
        from app.services.database_sync_service import obtener_inventario_esquejes_df, obtener_cierre_enraizamiento_df
        for df_hist in [obtener_inventario_esquejes_df(), obtener_cierre_enraizamiento_df()]:
            if df_hist is not None and not df_hist.empty and 'Semana_Enraizamiento' in df_hist.columns:
                df_hist['Semana_Enraizamiento'] = df_hist['Semana_Enraizamiento'].astype(str).apply(normalizar_codigo_semana)
                df_ant = df_hist[df_hist['Semana_Enraizamiento'] == str(sem_ant)]
                if not df_ant.empty:
                    if solo_aprobada:
                        ant_aprobada = False
                        if "Estado_Aprobacion" in df_ant.columns:
                            ant_aprobada = bool(df_ant["Estado_Aprobacion"].astype(str).str.contains("Aprobado", case=False, na=False).any())
                        if not ant_aprobada and db is not None:
                            ant_aprobada = es_semana_aprobada(sem_ant, df_ant, db)
                        if not ant_aprobada:
                            break
                    for _, r_a in df_ant.iterrows():
                        v = str(r_a.get('Variedad', '')).strip()
                        rep = int(pd.to_numeric(r_a.get('Reprogramado_Siguiente_Semana', 0), errors='coerce') or 0)
                        if rep > 0:
                            reprogramados_previos[v] = max(reprogramados_previos.get(v, 0), rep)
                    break
    except Exception:
        pass
    return reprogramados_previos


def precargar_inventario_desde_plano(res_plano: dict, db: Session = None) -> pd.DataFrame:
    """
    Genera la plantilla base de inventario disponible (Cuarto Frío + Recepción - Bajas),
    a partir de las variedades y requerimientos calculados en el plano operativo de la semana.
    Arrastra automáticamente el saldo remanente de cuarto frío de la semana anterior si existe,
    e incorpora faltantes que hayan sido reprogramados de semanas anteriores.
    """
    df_det = res_plano.get('df_plano_detallado', pd.DataFrame())
    if df_det.empty:
        return pd.DataFrame()
    
    _iso_now = date.today().isocalendar()
    sem_e = str(res_plano.get('semana_enraizamiento') or f"{_iso_now[0]}{_iso_now[1]:02d}")
    today_str = date.today().strftime('%Y-%m-%d')

    grp = df_det.groupby(['Flor', 'Color', 'Variedad']).agg(
        Esquejes_Requeridos=('Esquejes', 'sum')
    ).reset_index()

    grp['Semana_Enraizamiento'] = sem_e
    grp['Fecha_Ingreso'] = today_str

    # Arrastrar remanente de la semana previa SOLO si W-1 ya fue aprobada/descontada
    sem_ant = normalizar_codigo_semana(restar_semanas_iso(sem_e, 1))
    remanentes_previos = {}
    reprogramados_previos = _obtener_reprogramados_semana_anterior(sem_e, db=db, solo_aprobada=True)
    try:
        from app.services.database_sync_service import obtener_inventario_esquejes_df, obtener_cierre_enraizamiento_df
        for df_hist in [obtener_inventario_esquejes_df(), obtener_cierre_enraizamiento_df()]:
            if df_hist is not None and not df_hist.empty and 'Semana_Enraizamiento' in df_hist.columns:
                df_hist['Semana_Enraizamiento'] = df_hist['Semana_Enraizamiento'].astype(str).apply(normalizar_codigo_semana)
                df_ant = df_hist[df_hist['Semana_Enraizamiento'] == str(sem_ant)]
                if not df_ant.empty:
                    ant_aprobada = False
                    if "Estado_Aprobacion" in df_ant.columns:
                        ant_aprobada = bool(df_ant["Estado_Aprobacion"].astype(str).str.contains("Aprobado", case=False, na=False).any())
                    if not ant_aprobada and db is not None:
                        ant_aprobada = es_semana_aprobada(sem_ant, df_ant, db)
                    if ant_aprobada:
                        for _, r_a in df_ant.iterrows():
                            v = str(r_a.get('Variedad', '')).strip()
                            rem = int(pd.to_numeric(r_a.get('Remanente_Final', r_a.get('Diferencia_Saldo', 0)), errors='coerce') or 0)
                            if rem > 0:
                                remanentes_previos[v] = max(remanentes_previos.get(v, 0), rem)
                    break
    except Exception:
        pass

    grp['Stock_Cuarto_Frio'] = grp['Variedad'].apply(lambda v: remanentes_previos.get(str(v).strip(), 0))
    # Incorporar reprogramaciones de la semana anterior a la demanda
    reprog_prev = grp['Variedad'].apply(lambda v: reprogramados_previos.get(str(v).strip(), 0))
    grp['Esquejes_Requeridos'] = grp['Esquejes_Requeridos'] + reprog_prev

    grp['Esquejes_Recepcion'] = 0
    grp['Esquejes_Recibidos'] = 0
    grp['Bajas_Descartes'] = 0
    grp['Total_Disponible'] = grp['Stock_Cuarto_Frio'] + grp['Esquejes_Recepcion'] - grp['Bajas_Descartes']
    grp['Diferencia_Recepcion'] = 0
    grp['Compensacion_Volumen'] = 0
    grp['Reprogramado_Siguiente_Semana'] = 0
    grp['Esquejes_Efectivos_Clavar'] = grp['Esquejes_Requeridos']
    grp['Diferencia_Saldo'] = grp['Total_Disponible'] - grp['Esquejes_Efectivos_Clavar']
    grp['Remanente_Final'] = grp['Diferencia_Saldo'].apply(lambda x: max(0, x))
    grp['Bandejas_112_Disponibles'] = grp['Esquejes_Efectivos_Clavar'].apply(calcular_bandejas_redondeadas)
    grp['Esquejes_Clavados_Reales'] = 0
    grp['Estado_Disponibilidad'] = "🟢 Completo (100%)"
    grp['Estado_Aprobacion'] = "Pendiente Aprobación"
    grp['Observaciones'] = "Ingreso lote estándar"

    cols_order = [
        "Semana_Enraizamiento", "Fecha_Ingreso", "Flor", "Color", "Variedad",
        "Stock_Cuarto_Frio", "Esquejes_Recepcion", "Bajas_Descartes",
        "Total_Disponible", "Esquejes_Requeridos", "Diferencia_Recepcion",
        "Compensacion_Volumen", "Reprogramado_Siguiente_Semana", "Esquejes_Efectivos_Clavar",
        "Diferencia_Saldo", "Bandejas_112_Disponibles", "Remanente_Final",
        "Estado_Disponibilidad", "Estado_Aprobacion", "Observaciones"
    ]
    return grp[cols_order]


def calcular_semana_siembra_desde_enraizamiento(sem_enraizamiento_str: str) -> str:
    """
    Calcula la semana ISO de siembra a campo a partir de la semana de enraizamiento.
    Regla agronómica: 3 semanas bajo cámara de nebulización / bancos (Sem_Siembra = Sem_Enraizamiento + 3).
    """
    try:
        s_clean = str(sem_enraizamiento_str).replace('S', '').strip()
        y = int(s_clean[:4])
        w = int(s_clean[4:])
        dt = date.fromisocalendar(y, w, 1) + timedelta(weeks=3)
        return isocalendar_to_string(dt)
    except Exception:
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
    except Exception:
        return MAX_EXCESO_PLAN_PCT, TOLERANCIA_MAX_PLAN_SOP, TOLERANCIA_MAX_PLAN_PCT


def absorber_excedentes_inventario_a_campo(
    df_inventario: pd.DataFrame,
    semana_enraizamiento: str,
    db: Session = None,
    max_exceso_pct: float = None
) -> tuple[pd.DataFrame, list[dict]]:
    """
    Evalúa los excedentes de inventario físico disponibles en cuarto frío / recepción:
    1. Hasta el margen parametrizable sobre el Plan de Producción (por defecto +15% = 115%)
       y dentro del techo físico de 1,120 camas en W+3: se incorpora para clavar en W.
    2. Excedente restante (>techo parametrizado o sin camas en W+3): se cruza contra la demanda de W+1
       para sugerir Retener en Cuarto Frío (+1W) o Descarte Sugerido en Cuarto Frío.
    """
    if df_inventario is None or df_inventario.empty:
        return df_inventario, []

    if max_exceso_pct is None:
        max_exceso_pct = obtener_tolerancia_sobrecupo_sop()[0]
    pct_techo_lbl = int(round((1.0 + max_exceso_pct) * 100))

    df = df_inventario.copy()
    df['Retener_Frio_1W'] = 0
    df['Descarte_Sugerido_Frio'] = 0
    advertencias = []

    sem_siembra = calcular_semana_siembra_desde_enraizamiento(semana_enraizamiento)
    disp_campo = consultar_camas_disponibles_campo(sem_siembra, db=db)
    camas_libres_disponibles = float(disp_campo.get('camas_libres', 0.0))
    es_pico_saturado = bool(disp_campo.get('es_pico_saturado', False))

    # Consultar demanda de W+1 y capacidad libre en W+4 para ruteo inteligente a Cuarto Frío
    sem_enr_w1 = sumar_semanas_iso(normalizar_codigo_semana(semana_enraizamiento), 1)
    sem_siem_w1 = calcular_semana_siembra_desde_enraizamiento(sem_enr_w1)
    disp_campo_w1 = consultar_camas_disponibles_campo(sem_siem_w1, db=db)
    camas_libres_w1 = float(disp_campo_w1.get('camas_libres', 0.0))
    demanda_w1_map = {}
    try:
        from app.services.database_sync_service import obtener_plan_aprobado_detallado_df
        df_det_w1 = obtener_plan_aprobado_detallado_df(db=db)
        if df_det_w1 is not None and not df_det_w1.empty and 'Semana_Enraizamiento' in df_det_w1.columns:
            df_det_w1['_sem_e'] = df_det_w1['Semana_Enraizamiento'].astype(str).apply(normalizar_codigo_semana)
            sub_w1 = df_det_w1[df_det_w1['_sem_e'] == sem_enr_w1]
            if not sub_w1.empty:
                demanda_w1_map = {
                    str(k).strip().lower(): int(v)
                    for k, v in sub_w1.groupby('Variedad')['Esquejes'].sum().items()
                }
    except Exception:
        demanda_w1_map = {}

    for idx in df.index:
        var = str(df.loc[idx, 'Variedad']).strip()
        var_k = var.lower()
        disp = int(pd.to_numeric(df.loc[idx, 'Total_Disponible'], errors='coerce') or 0)
        efect = int(pd.to_numeric(df.loc[idx, 'Esquejes_Efectivos_Clavar'], errors='coerce') or 0)
        req = int(pd.to_numeric(df.loc[idx, 'Esquejes_Requeridos'], errors='coerce') or 0)

        saldo_remanente = disp - efect
        if saldo_remanente <= 0:
            continue

        # 1. Absorción en W hasta el techo global de 110% (+10%) y camas libres en W+3
        if saldo_remanente >= MINIMO_COMPENSACION_ESQUEJES and not es_pico_saturado and camas_libres_disponibles >= 0.5:
            tope_mercado = int(round(req * max_exceso_pct)) if req > 0 else 5200
            absorbible = min(saldo_remanente, tope_mercado)
            if absorbible >= 5200:
                absorbible = (absorbible // 5200) * 5200
            elif absorbible >= 2600:
                absorbible = 2600
            else:
                absorbible = 0

            if absorbible >= MINIMO_COMPENSACION_ESQUEJES:
                camas_add = round(absorbible / 5200.0, 1)
                if camas_add <= camas_libres_disponibles:
                    df.loc[idx, 'Compensacion_Volumen'] = int(df.loc[idx, 'Compensacion_Volumen']) + absorbible
                    df.loc[idx, 'Esquejes_Efectivos_Clavar'] = efect + absorbible
                    df.loc[idx, 'Bandejas_112_Disponibles'] = calcular_bandejas_redondeadas(df.loc[idx, 'Esquejes_Efectivos_Clavar'])
                    df.loc[idx, 'Diferencia_Saldo'] = df.loc[idx, 'Total_Disponible'] - df.loc[idx, 'Esquejes_Efectivos_Clavar']
                    df.loc[idx, 'Remanente_Final'] = max(0, df.loc[idx, 'Diferencia_Saldo'])
                    df.loc[idx, 'Estado_Disponibilidad'] = f"🟢 Excedente Aprovechado (+{absorbible:,d} esq / {camas_add:.1f} cam)"
                    camas_libres_disponibles = max(0.0, round(camas_libres_disponibles - camas_add, 1))
                    efect = int(df.loc[idx, 'Esquejes_Efectivos_Clavar'])
                    saldo_remanente = disp - efect
                    advertencias.append({
                        'Nivel': '🟢 Excedente Aprovechado',
                        'Tipo': 'success',
                        'Mensaje': (
                            f"Excedente de {absorbible:,d} esquejes ({camas_add:.1f} camas) en [{var}] agregado dentro del "
                            f"margen global {pct_techo_lbl}% para siembra en Sem {sem_siembra}."
                        )
                    })

        # 2. Ruteo inteligente del excedente por encima del 110% (o sin camas): Retener +1W vs Descarte Sugerido
        if saldo_remanente > 0:
            req_w1 = int(demanda_w1_map.get(var_k, 0))
            tope_w1 = int(round(req_w1 * (1.0 + max_exceso_pct))) if req_w1 > 0 else 0
            cap_w1_esq = int(max(0.0, camas_libres_w1) * 5200.0)
            retener_frio = min(saldo_remanente, tope_w1, cap_w1_esq)
            descarte_sug = max(0, saldo_remanente - retener_frio)

            df.loc[idx, 'Retener_Frio_1W'] = int(retener_frio)
            df.loc[idx, 'Descarte_Sugerido_Frio'] = int(descarte_sug)
            if retener_frio > 0 and camas_libres_w1 > 0:
                camas_libres_w1 = max(0.0, round(camas_libres_w1 - (retener_frio / 5200.0), 1))

            if descarte_sug > 0 and retener_frio > 0:
                df.loc[idx, 'Estado_Disponibilidad'] = f"🟡 Retener {retener_frio:,d} (+1W) · Descartar {descarte_sug:,d}"
            elif descarte_sug > 0:
                df.loc[idx, 'Estado_Disponibilidad'] = f"🔴 Descarte Sugerido en Frío ({descarte_sug:,d})"
            elif retener_frio > 0:
                df.loc[idx, 'Estado_Disponibilidad'] = f"🔵 Retener en Frío +1W ({retener_frio:,d})"

            if descarte_sug >= MINIMO_COMPENSACION_ESQUEJES:
                advertencias.append({
                    'Nivel': '🔴 Descarte Sugerido en Frío',
                    'Tipo': 'warning',
                    'Mensaje': (
                        f"[{var}] excede el tope global {pct_techo_lbl}% y la demanda/espacio de {sem_enr_w1}: "
                        f"sugerido descartar {descarte_sug:,d} esquejes en Cuarto Frío (retener {retener_frio:,d} para +1W)."
                    )
                })

    return df, advertencias


def sincronizar_plan_detallado_con_inventario_ajustado(
    semana_enraizamiento: str,
    df_inventario: pd.DataFrame,
    detailed_file: str = "Plan_Aprobado_Detallado.csv",
    db = None
) -> bool:
    """
    Sincroniza Plan_Aprobado_Detallado.csv con los esquejes efectivos a clavar y camas
    resultantes del ajuste de inventario y absorción de excedentes para esa semana.
    Asegura que los módulos de Siembras, ForeCast a 52 semanas y Ocupación operen
    con la información 100% viva y unificada.
    """
    if df_inventario is None or df_inventario.empty:
        return False
    try:
        def clean_sem_str(val):
            if pd.isna(val) or str(val).lower() == 'nan':
                return ""
            try:
                return str(int(float(val)))
            except Exception:
                return str(val).strip().replace('S', '')

        sem_e = clean_sem_str(semana_enraizamiento)
        from app.services.database_sync_service import obtener_plan_aprobado_detallado_df, sincronizar_plan_aprobado_detallado
        df_det = obtener_plan_aprobado_detallado_df(db=db)
        if df_det.empty or 'Variedad' not in df_det.columns:
            return False

        if 'Semana_Enraizamiento' not in df_det.columns:
            df_det['Semana_Enraizamiento'] = df_det['Semana_Siembra'].apply(lambda s: restar_semanas_iso(clean_sem_str(s), SEMANAS_ENRAIZAMIENTO))

        # Sanitizar Sem_Enr_Clean convirtiendo floats '202643.0' a '202643'
        df_det['Sem_Enr_Clean'] = df_det['Semana_Enraizamiento'].apply(clean_sem_str)
        # Fallback a Sem_Siembra - 3 si Sem_Enr_Clean está vacío
        mask_empty_enr = (df_det['Sem_Enr_Clean'] == "") & ('Semana_Siembra' in df_det.columns)
        if mask_empty_enr.any():
            df_det.loc[mask_empty_enr, 'Sem_Enr_Clean'] = df_det.loc[mask_empty_enr, 'Semana_Siembra'].apply(
                lambda s: restar_semanas_iso(clean_sem_str(s), SEMANAS_ENRAIZAMIENTO)
            )

        df_det['Var_Norm'] = df_det['Variedad'].astype(str).str.strip().str.lower()

        new_rows = []
        for _, row in df_inventario.iterrows():
            v_name = str(row['Variedad']).strip()
            var_norm = v_name.lower()
            esq_efect = int(pd.to_numeric(row.get('Esquejes_Efectivos_Clavar', 0), errors='coerce') or 0)
            if esq_efect <= 0:
                continue

            camas_calc = round(esq_efect / 5200.0, 1)
            mask = (df_det['Sem_Enr_Clean'] == sem_e) & (df_det['Var_Norm'] == var_norm)
            if mask.any():
                idx = df_det[mask].index[0]
                aprov = float(df_det.at[idx, 'Aprov_PP']) if 'Aprov_PP' in df_det.columns and pd.notna(df_det.at[idx, 'Aprov_PP']) else 0.835
                df_det.at[idx, 'Esquejes'] = esq_efect
                df_det.at[idx, 'Camas'] = camas_calc
                if 'Tallos_Esperados' in df_det.columns:
                    df_det.at[idx, 'Tallos_Esperados'] = int(round(esq_efect * aprov))
            else:
                # Variedad extemporánea o adicional del inventario
                sem_s_calc = sumar_semanas_iso(sem_e, SEMANAS_ENRAIZAMIENTO)
                sem_c_calc = sumar_semanas_iso(sem_s_calc, 11)
                new_rows.append({
                    'Flor': str(row.get('Flor', 'Standard')),
                    'Color': str(row.get('Color', 'Mix')),
                    'Variedad': v_name,
                    'Semana_Cosecha': sem_c_calc,
                    'Semana_Siembra': sem_s_calc,
                    'Semana_Enraizamiento': sem_e,
                    'Semana_Pedido_MV': restar_semanas_iso(sem_s_calc, 4),
                    'Esquejes': esq_efect,
                    'Camas': camas_calc,
                    'Aprov_PP': 0.835,
                    'Tallos_Esperados': int(round(esq_efect * 0.835)),
                    'Dia_Pico': 77,
                    'Dia_Inicio': 70
                })

        if new_rows:
            df_new = pd.DataFrame(new_rows)
            df_det = pd.concat([df_det, df_new], ignore_index=True)

        df_det = df_det.drop(columns=['Sem_Enr_Clean', 'Var_Norm'], errors='ignore')

        # Sincronizar atómicamente SQLite plan_aprobado_detallado (SSOT)
        try:
            sincronizar_plan_aprobado_detallado(db=db, forzar=True, df=df_det)
        except Exception as e_sql:
            logger.warning(f"Aviso sync SQLite plan_aprobado_detallado tras inventario: {e_sql}")

        return True
    except Exception as e:
        logger.error(f"Error sincronizando Plan_Aprobado_Detallado con inventario: {e}")
        return False


def ejecutar_compensacion_inventario(
    df_inventario: pd.DataFrame,
    semana_enraizamiento: str = None,
    absorber_excedentes_a_campo: bool = True,
    db: Session = None
) -> tuple[pd.DataFrame, list[dict]]:
    """
    Aplica la regla de compensación jerárquica agronómica de la empresa:
    1. Regla Agronómica de Mínimo Media Cama (≥0.5 camas / ≥2,500 esquejes / ≥23 bandejas):
       - Si la compensación entre dos variedades no es de al menos media cama (≥2,500 esquejes), NO SE COMPENSA.
       - No se permite fraccionar camas con micro-lotes ("llenar las camas de mil variedades").
       - El volumen transferido se modula en múltiplos de media cama (0.5 camas = 2,600 esquejes) o cama completa (1.0 cama = 5,200),
         evitando sobrepasar la capacidad de las camas o generar cantidades irreales de siembra en campo.
    2. Jerarquía de compensación:
       - Nivel 1 (Flor-Color): Buscar variedades donantes con excedente ≥ media cama que compartan MISMO TIPO DE FLOR y MISMO COLOR.
       - Nivel 2 (Color): Si aún queda déficit ≥ media cama, buscar variedades donantes con excedente ≥ media cama que compartan
         MISMO COLOR (independiente de la flor).
       - Nivel 3 (Reprogramación):
         * Si déficit > 500 esquejes pero < 2,500 esquejes: No alcanza media cama; se reprograma para el plan de la siguiente semana (+1w)
           sin partir camas.
         * Si déficit ≥ 2,500 esquejes y no hubo donante viable: Se reprograma para el plan de la siguiente semana (+1w).
         * Si déficit ≤ 500 esquejes: Es despreciable (absorbido por variación de densidad en campo y buffer).
    Retorna el DataFrame con compensaciones calculadas y una lista estructurada de advertencias operativas.
    """
    if df_inventario is None or df_inventario.empty:
        return df_inventario, []

    df = df_inventario.copy()

    # Asegurar tipos numéricos
    cols_num = ["Stock_Cuarto_Frio", "Esquejes_Recepcion", "Bajas_Descartes", "Esquejes_Requeridos"]
    for c in cols_num:
        if c not in df.columns:
            df[c] = 0
        df[c] = pd.to_numeric(df[c], errors='coerce').fillna(0).astype(int)

    df['Total_Disponible'] = df['Stock_Cuarto_Frio'] + df['Esquejes_Recepcion'] - df['Bajas_Descartes']
    df['Saldo_Preliminar'] = df['Total_Disponible'] - df['Esquejes_Requeridos']
    df['Compensacion_Volumen'] = 0
    df['Reprogramado_Siguiente_Semana'] = 0

    # Variedades con excedente disponible (incluye variedades programadas y extemporáneas con saldo > 0)
    surplus = {idx: int(val) for idx, val in df[df['Saldo_Preliminar'] > 0]['Saldo_Preliminar'].items()}
    # Variedades con déficit (Saldo_Preliminar < 0)
    deficits = {idx: abs(int(val)) for idx, val in df[df['Saldo_Preliminar'] < 0]['Saldo_Preliminar'].items()}

    advertencias = []

    # Nivel 1: Mismo Flor y Mismo Color (Solo si needed >= MINIMO_COMPENSACION_ESQUEJES)
    for d_idx, needed in list(deficits.items()):
        if needed < MINIMO_COMPENSACION_ESQUEJES:
            continue
        f_d = str(df.loc[d_idx, 'Flor']).strip()
        c_d = str(df.loc[d_idx, 'Color']).strip()
        var_d = str(df.loc[d_idx, 'Variedad']).strip()

        for s_idx, sur_val in list(surplus.items()):
            if sur_val < MINIMO_COMPENSACION_ESQUEJES or s_idx == d_idx:
                continue
            f_s = str(df.loc[s_idx, 'Flor']).strip()
            c_s = str(df.loc[s_idx, 'Color']).strip()

            if f_s.lower() == f_d.lower() and c_s.lower() == c_d.lower():
                var_s = str(df.loc[s_idx, 'Variedad']).strip()
                transfer = calcular_transferencia_compensacion(needed, sur_val)
                if transfer < MINIMO_COMPENSACION_ESQUEJES:
                    continue

                surplus[s_idx] -= transfer
                needed -= transfer
                df.loc[d_idx, 'Compensacion_Volumen'] -= transfer
                df.loc[s_idx, 'Compensacion_Volumen'] += transfer

                es_extemp = int(df.loc[s_idx, 'Esquejes_Requeridos']) == 0
                tag_extemp = " (Variedad Extemporánea / No Programada)" if es_extemp else ""
                camas_eq = transfer / float(ESQUEJES_POR_CAMA_ESTANDAR)
                ban_eq = calcular_bandejas_redondeadas(transfer)

                advertencias.append({
                    'Nivel': '🟢 Flor-Color',
                    'Tipo': 'success',
                    'Mensaje': (
                        f"Déficit de {transfer:,d} esquejes ({camas_eq:.1f} camas / {ban_eq:,d} bandejas) en [{var_d}] "
                        f"compensado aumentando volumen de [{var_s}]{tag_extemp} ({f_d} - {c_d}). "
                        f"Cumple regla de mínimo media cama."
                    )
                })
                if needed < MINIMO_COMPENSACION_ESQUEJES:
                    break
        deficits[d_idx] = needed

    # Nivel 2: Mismo Color (diferente flor si aún queda déficit >= MINIMO_COMPENSACION_ESQUEJES)
    for d_idx, needed in list(deficits.items()):
        if needed < MINIMO_COMPENSACION_ESQUEJES:
            continue
        c_d = str(df.loc[d_idx, 'Color']).strip()
        var_d = str(df.loc[d_idx, 'Variedad']).strip()

        for s_idx, sur_val in list(surplus.items()):
            if sur_val < MINIMO_COMPENSACION_ESQUEJES or s_idx == d_idx:
                continue
            c_s = str(df.loc[s_idx, 'Color']).strip()

            if c_s.lower() == c_d.lower():
                var_s = str(df.loc[s_idx, 'Variedad']).strip()
                f_s = str(df.loc[s_idx, 'Flor']).strip()
                transfer = calcular_transferencia_compensacion(needed, sur_val)
                if transfer < MINIMO_COMPENSACION_ESQUEJES:
                    continue

                surplus[s_idx] -= transfer
                needed -= transfer
                df.loc[d_idx, 'Compensacion_Volumen'] -= transfer
                df.loc[s_idx, 'Compensacion_Volumen'] += transfer

                es_extemp = int(df.loc[s_idx, 'Esquejes_Requeridos']) == 0
                tag_extemp = " (Variedad Extemporánea / Suple Color)" if es_extemp else ""
                camas_eq = transfer / float(ESQUEJES_POR_CAMA_ESTANDAR)
                ban_eq = calcular_bandejas_redondeadas(transfer)

                advertencias.append({
                    'Nivel': '🟡 Mismo Color',
                    'Tipo': 'warning',
                    'Mensaje': (
                        f"Déficit de {transfer:,d} esquejes ({camas_eq:.1f} camas / {ban_eq:,d} bandejas) en [{var_d}] "
                        f"compensado aumentando volumen de [{var_s}]{tag_extemp} (Mismo Color: {c_d}, Flor: {f_s}). "
                        f"Cumple regla de mínimo media cama."
                    )
                })
                if needed < MINIMO_COMPENSACION_ESQUEJES:
                    break
        deficits[d_idx] = needed

    # Nivel 3: Reprogramación para la siguiente semana (+1w máximo, sin re-reprogramar infinitamente)
    # REGLAS DEL NEGOCIO:
    # 1. Si needed > UMBRAL_DIFERENCIA_DESPRECIABLE (500):
    #    - Lo que ya venía reprogramado desde W-1 y tampoco llegó NO se vuelve a reprogramar (tope +1w).
    #    - Solo el faltante nuevo de esta semana se reprograma para W+1.
    # 2. Si 0 < needed <= 500: Es despreciable (absorbido por margen de densidad).
    sem_eff = semana_enraizamiento or (str(df['Semana_Enraizamiento'].iloc[0]) if 'Semana_Enraizamiento' in df.columns and not df.empty else "")
    reprog_prev_map = _obtener_reprogramados_semana_anterior(sem_eff, db=db, solo_aprobada=True)

    for d_idx, needed in list(deficits.items()):
        var_d = str(df.loc[d_idx, 'Variedad']).strip()
        ya_reprog = int(reprog_prev_map.get(var_d, 0) or 0)
        reprog_nuevo = max(0, needed - ya_reprog)

        if ya_reprog > 0 and reprog_nuevo < needed:
            descartado_reprog = needed - reprog_nuevo
            advertencias.append({
                'Nivel': '⛔ Reprogramación Vencida (Máx +1w)',
                'Tipo': 'warning',
                'Mensaje': (
                    f"[{var_d}]: {descartado_reprog:,d} esquejes provenientes de reprogramación previa (+1w) "
                    f"tampoco llegaron esta semana; no se vuelven a reprogramar (límite máximo +1 semana)."
                )
            })

        if reprog_nuevo > UMBRAL_DIFERENCIA_DESPRECIABLE:
            df.loc[d_idx, 'Reprogramado_Siguiente_Semana'] = reprog_nuevo
            camas_reprog = reprog_nuevo / float(ESQUEJES_POR_CAMA_ESTANDAR)
            ban_reprog = calcular_bandejas_redondeadas(reprog_nuevo)

            if reprog_nuevo < MINIMO_COMPENSACION_ESQUEJES:
                advertencias.append({
                    'Nivel': '🔴 Reprogramado (+1w)',
                    'Tipo': 'error',
                    'Mensaje': (
                        f"Faltante de {reprog_nuevo:,d} esquejes ({camas_reprog:.2f} camas / {ban_reprog:,d} bandejas) en [{var_d}] "
                        f"no alcanza el mínimo agronómico de media cama (≥2,500 esquejes). No se compensa para evitar fraccionar "
                        f"camas con micro-lotes ('llenar las camas de mil variedades'); se reprograma para el plan de la siguiente semana."
                    )
                })
            else:
                advertencias.append({
                    'Nivel': '🔴 Reprogramado (+1w)',
                    'Tipo': 'error',
                    'Mensaje': (
                        f"Faltante crítico de {reprog_nuevo:,d} esquejes ({camas_reprog:.1f} camas / {ban_reprog:,d} bandejas) en [{var_d}] "
                        f"(≥media cama) no encontró excedentes compatibles viables (≥2,500 esquejes). Se reprograma para el plan de la siguiente semana."
                    )
                })
        elif reprog_nuevo > 0:
            advertencias.append({
                'Nivel': '⚪ En Tolerancia (≤500)',
                'Tipo': 'info',
                'Mensaje': (
                    f"Diferencia de {reprog_nuevo:,d} esquejes en [{var_d}] (≤500 esquejes) es despreciable "
                    f"y se absorbe por el margen de densidad de siembra en campo."
                )
            })

    # Recalcular valores preliminares
    df['Esquejes_Efectivos_Clavar'] = df.apply(calcular_esquejes_efectivos_clavar, axis=1)
    df['Diferencia_Saldo'] = df['Total_Disponible'] - df['Esquejes_Efectivos_Clavar']
    df['Remanente_Final'] = df['Diferencia_Saldo'].apply(lambda x: max(0, x))
    df['Bandejas_112_Disponibles'] = df['Esquejes_Efectivos_Clavar'].apply(calcular_bandejas_redondeadas)
    df['Estado_Disponibilidad'] = df.apply(calcular_estado_disponibilidad, axis=1)

    # Nivel 4: Absorción Productiva de Excedentes Restantes a Campo si hay espacio físico (<1,120 camas)
    if absorber_excedentes_a_campo and semana_enraizamiento:
        df, adv_abs = absorber_excedentes_inventario_a_campo(df, semana_enraizamiento, db=db)
        advertencias.extend(adv_abs)

    return df, advertencias




def aprobar_ejecucion_y_descontar_inventario(
    semana_enraizamiento: str,
    df_ejecucion_semana: pd.DataFrame,
    df_inventario_semana: pd.DataFrame
) -> dict:
    """
    Aprueba la ejecución real de clavado y descuenta automáticamente los esquejes reales
    del inventario disponible de la semana. Guarda el Remanente_Final y lo transfiere
    automáticamente como Stock_Cuarto_Frio de la siguiente semana (+1w).
    Persiste de forma atómica y completa en SQLite (tablas ejecucion_enraizamiento y cierre_enraizamiento)
    y en los archivos CSV downstream.
    """
    if df_inventario_semana is None or df_inventario_semana.empty:
        return {"exito": False, "mensaje": "Inventario vacío"}
    
    try:
        sem = str(semana_enraizamiento)
        sem_sig = sumar_semanas_iso(sem, 1)

        df_inv = df_inventario_semana.copy()
        df_ej = df_ejecucion_semana.copy() if df_ejecucion_semana is not None else pd.DataFrame()

        # 1. Asegurar y persistir la ejecución real de clavado en SQLite y CSV
        if not df_ej.empty:
            guardar_ejecucion_real(df_ej, semana_enraizamiento=sem)

        # 2. Calcular esquejes reales clavados por variedad
        ejec_por_var = {}
        if not df_ej.empty and 'Variedad' in df_ej.columns and 'Esquejes_Reales' in df_ej.columns:
            ejec_por_var = {
                str(k).strip().lower(): int(v)
                for k, v in df_ej.groupby('Variedad')['Esquejes_Reales'].sum().items()
            }

        for idx in df_inv.index:
            var = str(df_inv.loc[idx, 'Variedad']).strip()
            var_k = var.lower()
            if var_k in ejec_por_var:
                clavados = int(ejec_por_var[var_k])
            else:
                clavados = int(df_inv.loc[idx, 'Esquejes_Efectivos_Clavar'])
            tot_disp = int(df_inv.loc[idx, 'Total_Disponible'])
            rem_final = max(0, tot_disp - clavados)
            df_inv.loc[idx, 'Esquejes_Clavados_Reales'] = clavados
            df_inv.loc[idx, 'Remanente_Final'] = rem_final
            df_inv.loc[idx, 'Estado_Aprobacion'] = "✅ Aprobado y Descontado"

        # 3. Guardar en inventario SQLite
        guardar_inventario_recepcion(df_inv, semana_enraizamiento=sem)

        sem_norm = normalizar_codigo_semana(sem)
        df_inv['Semana_Enraizamiento'] = sem_norm
        if 'Variedad' in df_inv.columns:
            df_inv = df_inv.drop_duplicates(subset=['Semana_Enraizamiento', 'Variedad'], keep='last')

        # Persistencia en SQLite tabla cierre_enraizamiento + rollover a siguiente semana en inventario_esquejes
        try:
            from app.models.models import CierreEnraizamiento
            session = SessionLocal()
            try:
                sem_int = int(sem_norm)
                session.query(CierreEnraizamiento).filter(CierreEnraizamiento.semana_enraizamiento == sem_int).delete(synchronize_session=False)
                for _, r_cierre in df_inv.iterrows():
                    c_obj = CierreEnraizamiento(
                        semana_enraizamiento=sem_int,
                        fecha_ingreso=str(r_cierre.get('Fecha_Ingreso', date.today().strftime('%Y-%m-%d'))),
                        flor=str(r_cierre.get('Flor', '')),
                        color=str(r_cierre.get('Color', '')),
                        variedad=str(r_cierre.get('Variedad', '')),
                        stock_cuarto_frio=int(pd.to_numeric(r_cierre.get('Stock_Cuarto_Frio', 0), errors='coerce') or 0),
                        esquejes_recepcion=int(pd.to_numeric(r_cierre.get('Esquejes_Recepcion', 0), errors='coerce') or 0),
                        bajas_descartes=int(pd.to_numeric(r_cierre.get('Bajas_Descartes', 0), errors='coerce') or 0),
                        total_disponible=int(pd.to_numeric(r_cierre.get('Total_Disponible', 0), errors='coerce') or 0),
                        esquejes_requeridos=int(pd.to_numeric(r_cierre.get('Esquejes_Requeridos', 0), errors='coerce') or 0),
                        diferencia=int(pd.to_numeric(r_cierre.get('Diferencia_Saldo', 0), errors='coerce') or 0),
                        observaciones=str(r_cierre.get('Observaciones', ''))
                    )
                    session.add(c_obj)

                # Rollover a la siguiente semana en inventario_esquejes (SQLite)
                sem_sig_norm = normalizar_codigo_semana(sem_sig)
                remanentes_dict = df_inv.set_index('Variedad')['Remanente_Final'].to_dict() if 'Variedad' in df_inv.columns else {}
                inv_sig = session.query(InventarioEsquejes).filter(
                    InventarioEsquejes.semana_enraizamiento == str(sem_sig_norm)
                ).all()
                for item_sig in inv_sig:
                    v_s = str(item_sig.variedad or "").strip()
                    if v_s in remanentes_dict:
                        item_sig.stock_cuarto_frio = int(remanentes_dict[v_s])
                        item_sig.total_disponible = int(item_sig.stock_cuarto_frio) + int(item_sig.esquejes_recepcion or 0) - int(item_sig.bajas_descartes or 0)

                session.commit()
            except Exception as e_sqlcierre:
                session.rollback()
                logger.warning(f"Aviso SQLite cierre_enraizamiento: {e_sqlcierre}")
            finally:
                session.close()
        except Exception:
            pass

        tot_clav = int(df_inv['Esquejes_Clavados_Reales'].sum())
        tot_rem = int(df_inv['Remanente_Final'].sum())
        return {
            "exito": True,
            "total_clavado": tot_clav,
            "total_remanente": tot_rem,
            "semana_siguiente": sem_sig,
            "df_inv_actualizado": df_inv
        }
    except Exception as e:
        return {"exito": False, "mensaje": str(e)}


def cargar_ejecucion_real(semana_enraizamiento: str = None, db: Session = None) -> pd.DataFrame:
    """
    Carga los registros de ejecución real de clavado/enraizamiento desde SQLite (Fuente Única de Verdad: tabla ejecucion_enraizamiento)
    con fallback a Ejecucion_Real_Enraizamiento.csv.
    """
    cols_ejec_order = [
        "Semana_Enraizamiento", "Dia_Clavado", "Fecha_Clavado", "Flor", "Color",
        "Variedad", "Bloque_Destino", "Bandejas_Programadas", "Esquejes_Programados",
        "Bandejas_Reales", "Esquejes_Reales", "Camas_Reales",
        "Cumplimiento_Pct", "Semana_Siembra_Proyectada", "Estado", "Observaciones"
    ]

    try:
        session = db if db is not None else SessionLocal()
        close_sess = db is None
        try:
            q = session.query(EjecucionEnraizamiento)
            if semana_enraizamiento:
                sem_norm = normalizar_codigo_semana(semana_enraizamiento)
                q = q.filter(EjecucionEnraizamiento.semana_enraizamiento.in_([sem_norm, str(semana_enraizamiento)]))
            records = q.all()
            if records:
                rows = []
                for r in records:
                    rows.append({
                        "Semana_Enraizamiento": str(r.semana_enraizamiento),
                        "Dia_Clavado": str(r.dia_clavado or "Lunes"),
                        "Fecha_Clavado": str(r.fecha_clavado or ""),
                        "Flor": str(r.flor or ""),
                        "Color": str(r.color or ""),
                        "Variedad": str(r.variedad or ""),
                        "Bloque_Destino": str(r.bloque_destino or "Bloque 01"),
                        "Bandejas_Programadas": int(r.bandejas_programadas or 0),
                        "Esquejes_Programados": int(r.esquejes_programados or 0),
                        "Bandejas_Reales": int(r.bandejas_reales or 0),
                        "Esquejes_Reales": int(r.esquejes_reales or 0),
                        "Camas_Reales": float(r.camas_reales or 0.0),
                        "Cumplimiento_Pct": float(r.cumplimiento_pct or 0.0),
                        "Semana_Siembra_Proyectada": str(r.semana_siembra_proyectada or ""),
                        "Estado": str(r.estado or "🔴 Pendiente"),
                        "Observaciones": str(r.observaciones or "")
                    })
                df_db = pd.DataFrame(rows)
                return df_db[[c for c in cols_ejec_order if c in df_db.columns]]
        finally:
            if close_sess:
                session.close()
    except Exception:
        pass
    return pd.DataFrame(columns=[
        "Semana_Enraizamiento", "Dia_Clavado", "Fecha_Clavado", "Flor", "Color",
        "Variedad", "Bloque_Destino", "Bandejas_Programadas", "Esquejes_Programados",
        "Bandejas_Reales", "Esquejes_Reales", "Camas_Reales",
        "Cumplimiento_Pct", "Semana_Siembra_Proyectada", "Estado", "Observaciones"
    ])


def guardar_ejecucion_real(df_ejecucion_semana: pd.DataFrame, semana_enraizamiento: str = None, db: Session = None) -> bool:
    """
    Guarda o actualiza la ejecución real de enraizamiento en SQLite (tabla ejecucion_enraizamiento) de forma transaccional ACID
    y sincroniza Ejecucion_Real_Enraizamiento.csv como espejo downstream.
    Normaliza y calcula todas las métricas operativas (Bandejas, Esquejes, Cumplimiento %, Camas y Estado)
    antes de la persistencia para garantizar consistencia absoluta.
    """
    if df_ejecucion_semana is None or df_ejecucion_semana.empty:
        return False
    try:
        df_copy = df_ejecucion_semana.copy()
        sem = normalizar_codigo_semana(semana_enraizamiento if semana_enraizamiento else df_copy['Semana_Enraizamiento'].iloc[0])
        df_copy['Semana_Enraizamiento'] = sem

        # 1. Normalización y sincronización bidireccional inteligente de métricas operativas
        b_series = pd.to_numeric(df_copy['Bandejas_Reales'], errors='coerce').fillna(0).astype(int) if 'Bandejas_Reales' in df_copy.columns else pd.Series(0, index=df_copy.index)
        e_series = pd.to_numeric(df_copy['Esquejes_Reales'], errors='coerce').fillna(0).astype(int) if 'Esquejes_Reales' in df_copy.columns else pd.Series(0, index=df_copy.index)

        # Si el usuario ingresó esquejes reales directamente y bandejas es 0, inferir bandejas
        mask_e_only = (e_series > 0) & (b_series == 0)
        b_series[mask_e_only] = (e_series[mask_e_only] / float(CAVIDADES_POR_BANDEJA)).round().astype(int).clip(lower=1)

        # Si el usuario ingresó bandejas reales y esquejes es 0, calcular esquejes
        mask_b_only = (b_series > 0) & (e_series == 0)
        e_series[mask_b_only] = b_series[mask_b_only] * CAVIDADES_POR_BANDEJA

        df_copy['Bandejas_Reales'] = b_series
        df_copy['Esquejes_Reales'] = e_series
        df_copy['Camas_Reales'] = (df_copy['Esquejes_Reales'] / 5200.0).round(2)

        if 'Bandejas_Programadas' in df_copy.columns:
            df_copy['Bandejas_Programadas'] = pd.to_numeric(df_copy['Bandejas_Programadas'], errors='coerce').fillna(0).astype(int)
        else:
            df_copy['Bandejas_Programadas'] = 0

        if 'Esquejes_Programados' in df_copy.columns:
            df_copy['Esquejes_Programados'] = pd.to_numeric(df_copy['Esquejes_Programados'], errors='coerce').fillna(0).astype(int)
        else:
            df_copy['Esquejes_Programados'] = df_copy['Bandejas_Programadas'] * CAVIDADES_POR_BANDEJA

        def calc_cumpl(row):
            prog = int(row.get('Esquejes_Programados', 0))
            real = int(row.get('Esquejes_Reales', 0))
            if prog > 0:
                return round((real / prog * 100.0), 1)
            return 100.0 if real > 0 else 0.0

        df_copy['Cumplimiento_Pct'] = df_copy.apply(calc_cumpl, axis=1)

        def calc_estado(row):
            b_real = int(row.get('Bandejas_Reales', 0))
            e_real = int(row.get('Esquejes_Reales', 0))
            cump = float(row.get('Cumplimiento_Pct', 0.0))
            if b_real == 0 and e_real == 0:
                return "🔴 Pendiente"
            elif cump >= 99.0:
                return "🟢 Completo"
            else:
                return f"🟡 Parcial ({cump:.0f}%)"

        df_copy['Estado'] = df_copy.apply(calc_estado, axis=1)

        if 'Semana_Siembra_Proyectada' not in df_copy.columns or df_copy['Semana_Siembra_Proyectada'].isna().any():
            if 'Semana_Siembra' in df_copy.columns and df_copy['Semana_Siembra'].notna().all():
                df_copy['Semana_Siembra_Proyectada'] = df_copy['Semana_Siembra'].apply(normalizar_codigo_semana)
            else:
                df_copy['Semana_Siembra_Proyectada'] = sumar_semanas_iso(sem, SEMANAS_ENRAIZAMIENTO)
        else:
            df_copy['Semana_Siembra_Proyectada'] = df_copy['Semana_Siembra_Proyectada'].apply(normalizar_codigo_semana)

        # 2. Persistencia Transaccional en SQLite (Fuente Única de Verdad)
        try:
            session = db if db is not None else SessionLocal()
            close_sess = db is None
            try:
                session.query(EjecucionEnraizamiento).filter(
                    EjecucionEnraizamiento.semana_enraizamiento.in_([str(sem), normalizar_codigo_semana(sem)])
                ).delete(synchronize_session=False)

                for _, row in df_copy.iterrows():
                    ej_obj = EjecucionEnraizamiento(
                        semana_enraizamiento=str(sem),
                        dia_clavado=str(row.get('Dia_Clavado', 'Lunes')),
                        fecha_clavado=str(row.get('Fecha_Clavado', '')),
                        flor=str(row.get('Flor', '')),
                        color=str(row.get('Color', '')),
                        variedad=str(row.get('Variedad', '')),
                        bloque_destino=str(row.get('Bloque_Destino', 'Bloque 01')),
                        bandejas_programadas=int(row.get('Bandejas_Programadas', 0)),
                        esquejes_programados=int(row.get('Esquejes_Programados', 0)),
                        bandejas_reales=int(row.get('Bandejas_Reales', 0)),
                        esquejes_reales=int(row.get('Esquejes_Reales', 0)),
                        camas_reales=float(row.get('Camas_Reales', 0.0)),
                        cumplimiento_pct=float(row.get('Cumplimiento_Pct', 0.0)),
                        semana_siembra_proyectada=str(row.get('Semana_Siembra_Proyectada', '')),
                        estado=str(row.get('Estado', '🔴 Pendiente')),
                        observaciones=str(row.get('Observaciones', ''))
                    )
                    session.add(ej_obj)
                session.commit()
            except Exception:
                session.rollback()
                raise
            finally:
                if close_sess:
                    session.close()
        except Exception as e_sqlej:
            logger.warning(f"Aviso SQLite ejecucion_enraizamiento: {e_sqlej}")

        try:
            from app.core.cache_manager import invalidate_all_sop_caches
            invalidate_all_sop_caches()
        except Exception:
            pass
        return True
    except Exception as e:
        logger.error(f"Error al guardar ejecucion real: {e}")
        return False


def precargar_ejecucion_desde_plano(res_plano: dict) -> pd.DataFrame:
    """
    Genera la planilla base para captura del ejecutado real,
    precargando los lotes programados desde el plano operativo semanal.
    """
    df_det = res_plano.get('df_plano_detallado', pd.DataFrame())
    if df_det.empty:
        return pd.DataFrame()

    _iso_now = date.today().isocalendar()
    sem_e = str(res_plano.get('semana_enraizamiento') or f"{_iso_now[0]}{_iso_now[1]:02d}")
    sem_s = str(res_plano.get('semana_siembra', sumar_semanas_iso(sem_e, SEMANAS_ENRAIZAMIENTO)))
    today_str = date.today().strftime('%Y-%m-%d')

    # Arrastrar reprogramaciones previas de la semana anterior desde SQLite (SSOT)
    sem_ant = normalizar_codigo_semana(restar_semanas_iso(sem_e, 1))
    reprogramados_previos = {}
    try:
        from app.services.database_sync_service import obtener_inventario_esquejes_df, obtener_cierre_enraizamiento_df
        for df_hist in [obtener_inventario_esquejes_df(), obtener_cierre_enraizamiento_df()]:
            if df_hist is not None and not df_hist.empty and 'Semana_Enraizamiento' in df_hist.columns:
                df_hist['Semana_Enraizamiento'] = df_hist['Semana_Enraizamiento'].astype(str).apply(normalizar_codigo_semana)
                df_ant = df_hist[df_hist['Semana_Enraizamiento'] == str(sem_ant)]
                if not df_ant.empty:
                    for _, r_a in df_ant.iterrows():
                        v = str(r_a.get('Variedad', '')).strip()
                        rep = int(pd.to_numeric(r_a.get('Reprogramado_Siguiente_Semana', 0), errors='coerce') or 0)
                        if rep > 0:
                            reprogramados_previos[v] = max(reprogramados_previos.get(v, 0), rep)
                    break
    except Exception:
        pass

    rows = []
    reprog_asignadas = set()
    for _, r in df_det.iterrows():
        var_name = str(r.get('Variedad', '')).strip()
        e_prog = int(r.get('Esquejes', 0))
        if var_name in reprogramados_previos and var_name not in reprog_asignadas:
            extra_rep = reprogramados_previos[var_name]
            e_prog += extra_rep
            reprog_asignadas.add(var_name)
        b_prog = int(r.get('Bandejas_112', 0))
        if var_name in reprogramados_previos:
            b_prog = calcular_bandejas_redondeadas(e_prog)
        
        rows.append({
            "Semana_Enraizamiento": sem_e,
            "Dia_Clavado": str(r.get('Dia_Programado', 'Lunes')),
            "Fecha_Clavado": today_str,
            "Flor": str(r.get('Flor', 'Standard')),
            "Color": str(r.get('Color', 'Mix')),
            "Variedad": var_name,
            "Bloque_Destino": str(r.get('Bloque_Destino', 'Bloque 01')),
            "Bandejas_Programadas": b_prog,
            "Esquejes_Programados": e_prog,
            "Bandejas_Reales": 0,
            "Esquejes_Reales": 0,
            "Camas_Reales": 0.0,
            "Cumplimiento_Pct": 0.0,
            "Semana_Siembra_Proyectada": str(r.get('Semana_Siembra', sem_s)),
            "Estado": "Pendiente",
            "Observaciones": ""
        })
    return pd.DataFrame(rows)


def procesar_carga_masiva_ejecucion(df_input: pd.DataFrame, db: Session = None) -> dict:
    """
    Procesa un archivo Excel o DataFrame con registros de ejecucion real.
    REGLA DE NEGOCIO CRITICA:
    La meta programada (Esquejes_Programados y Bandejas_Programadas) proviene
    estrictamente del Pedido de Material Vegetal / Plano Semanal oficial.
    El archivo de ejecucion unicamente suministra los datos reales ejecutados
    (Esquejes_Reales, Bandejas_Reales, Dia_Clavado, Observaciones).
    """
    if df_input is None or df_input.empty:
        return {"exito": False, "mensaje": "El archivo esta vacio."}
        
    try:
        df = df_input.copy()
        col_map = {}
        for c in df.columns:
            c_low = str(c).strip().lower().replace(' ', '_').replace('á', 'a').replace('é', 'e').replace('í', 'i').replace('ó', 'o').replace('ú', 'u')
            if 'semana' in c_low and ('enraiz' in c_low or 'clav' in c_low):
                col_map[c] = 'Semana_Enraizamiento'
            elif 'semana' in c_low and 'siembr' in c_low:
                col_map[c] = 'Semana_Siembra_Proyectada'
            elif 'variedad' in c_low or 'variety' in c_low:
                col_map[c] = 'Variedad'
            elif 'bandeja' in c_low and ('real' in c_low or 'clav' in c_low):
                col_map[c] = 'Bandejas_Reales'
            elif 'ejecutad' in c_low or ('esqueje' in c_low and ('real' in c_low or 'clav' in c_low)):
                col_map[c] = 'Esquejes_Reales'
            elif 'flor' in c_low:
                col_map[c] = 'Flor'
            elif 'color' in c_low:
                col_map[c] = 'Color'
            elif 'bloque' in c_low:
                col_map[c] = 'Bloque_Destino'
            elif 'dia' in c_low:
                col_map[c] = 'Dia_Clavado'
            elif 'observ' in c_low or 'oserv' in c_low:
                col_map[c] = 'Observaciones'
                
        df = df.rename(columns=col_map)
        
        if 'Variedad' not in df.columns:
            return {"exito": False, "mensaje": "No se encontro la columna 'Variedad' en el archivo."}
            
        # Filtrar de inmediato filas vacias y totales de resumen
        df['Variedad'] = df['Variedad'].astype(str).str.strip()
        df = df.dropna(subset=['Variedad'])
        df = df[~df['Variedad'].str.lower().isin(['total', 'totales', 'nan', '', 'none'])]
        if df.empty:
            return {"exito": False, "mensaje": "No se encontraron filas de variedades validas en el archivo."}

        def _clean_sem(val):
            s = str(val).strip().replace('S', '').replace('.0', '')
            if len(s) == 4: return f"20{s}"
            return s
            
        if 'Semana_Enraizamiento' not in df.columns:
            if 'Semana_Siembra_Proyectada' in df.columns:
                df['Semana_Siembra_Proyectada'] = df['Semana_Siembra_Proyectada'].apply(_clean_sem)
                df['Semana_Enraizamiento'] = df['Semana_Siembra_Proyectada'].apply(lambda s: restar_semanas_iso(s, SEMANAS_ENRAIZAMIENTO))
            else:
                return {"exito": False, "mensaje": "No se encontro columna de semana ('Semana_Enraizamiento' o 'Semana Siembra')."}
        else:
            df['Semana_Enraizamiento'] = df['Semana_Enraizamiento'].apply(_clean_sem)
            
        df['Semana_Enraizamiento'] = df['Semana_Enraizamiento'].apply(normalizar_codigo_semana)
        semanas_cargadas = sorted(list(set(df['Semana_Enraizamiento'].unique()) - {"", "nan"}))
        if not semanas_cargadas:
            return {"exito": False, "mensaje": "No se pudo identificar ninguna semana de enraizamiento valida."}

        def _clean_dia(d_val):
            d_str = str(d_val).strip().capitalize()
            d_clean = d_str.replace('Miercoles', 'Miércoles').replace('Sabado', 'Sábado').replace('Sbado', 'Sábado')
            dias_validos = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado"]
            for dv in dias_validos:
                if dv.lower() in d_clean.lower():
                    return dv
            return "Lunes"

        close_sess = False
        session = db
        if session is None:
            session = SessionLocal()
            close_sess = True

        try:
            from app.models.models import Variedad
            vars_db = {v.nombre.strip().lower(): v for v in session.query(Variedad).all()}
        except Exception:
            vars_db = {}

        total_esq_guardados = 0
        total_ban_guardadas = 0
        total_regs_guardados = 0

        for sem_carga in semanas_cargadas:
            df_sem_in = df[df['Semana_Enraizamiento'] == sem_carga].copy()
            
            # 1. Obtener el plano oficial del Pedido de Material Vegetal para la semana
            plano = generar_plano_enraizamiento_semanal(session, sem_carga)
            df_plano = precargar_ejecucion_desde_plano(plano)

            # 2. Diccionario de lo ejecutado reportado en el archivo
            ejec_dict = {}
            for _, r in df_sem_in.iterrows():
                v_name = str(r['Variedad']).strip()
                v_norm = v_name.lower()
                val_e = pd.to_numeric(r.get('Esquejes_Reales', 0), errors='coerce')
                esq_r = int(0 if pd.isna(val_e) else val_e)

                val_b = pd.to_numeric(r.get('Bandejas_Reales', 0), errors='coerce')
                if pd.isna(val_b) or val_b <= 0:
                    ban_r = int(round(esq_r / float(CAVIDADES_POR_BANDEJA)))
                else:
                    ban_r = int(val_b)

                dia_c = _clean_dia(r.get('Dia_Clavado', 'Lunes'))
                obs = str(r.get('Observaciones', '')) if pd.notna(r.get('Observaciones')) else ''

                ejec_dict[v_norm] = {
                    'Variedad': v_name,
                    'Esquejes_Reales': esq_r,
                    'Bandejas_Reales': ban_r,
                    'Dia_Clavado': dia_c,
                    'Observaciones': obs
                }

            # 3. Conciliar Plano Oficial (Pedido MV) con Ejecucion Real
            records = []
            matched_vars = set()

            if not df_plano.empty:
                for _, r_plano in df_plano.iterrows():
                    v_norm = str(r_plano['Variedad']).strip().lower()
                    rec = r_plano.to_dict()
                    if v_norm in ejec_dict:
                        ej = ejec_dict[v_norm]
                        rec['Esquejes_Reales'] = ej['Esquejes_Reales']
                        rec['Bandejas_Reales'] = ej['Bandejas_Reales']
                        rec['Dia_Clavado'] = ej['Dia_Clavado']
                        if ej['Observaciones']:
                            rec['Observaciones'] = ej['Observaciones']
                        matched_vars.add(v_norm)
                    else:
                        rec['Esquejes_Reales'] = 0
                        rec['Bandejas_Reales'] = 0
                        rec['Cumplimiento_Pct'] = 0.0
                        rec['Estado'] = "🔴 Pendiente"
                    records.append(rec)

            # 4. Agregar variedades ejecutadas que NO estaban programadas en el plano (extemporaneas)
            sem_s_proj = sumar_semanas_iso(sem_carga, SEMANAS_ENRAIZAMIENTO)
            for v_norm, ej in ejec_dict.items():
                if v_norm not in matched_vars:
                    # Ignorar si no hubo ejecucion real
                    if ej['Esquejes_Reales'] <= 0 and ej['Bandejas_Reales'] <= 0:
                        continue
                    flor = 'Estándar'
                    color = 'Mix'
                    if v_norm in vars_db:
                        vo = vars_db[v_norm]
                        flor = vo.flor or 'Estándar'
                        color = vo.color or 'Mix'
                    records.append({
                        'Semana_Enraizamiento': sem_carga,
                        'Dia_Clavado': ej['Dia_Clavado'],
                        'Fecha_Clavado': date.today().strftime('%Y-%m-%d'),
                        'Flor': flor,
                        'Color': color,
                        'Variedad': ej['Variedad'],
                        'Bloque_Destino': 'Bloque 01',
                        'Bandejas_Programadas': 0,
                        'Esquejes_Programados': 0,
                        'Bandejas_Reales': ej['Bandejas_Reales'],
                        'Esquejes_Reales': ej['Esquejes_Reales'],
                        'Camas_Reales': round(ej['Esquejes_Reales'] / 5200.0, 2),
                        'Cumplimiento_Pct': 100.0,
                        'Semana_Siembra_Proyectada': sem_s_proj,
                        'Estado': '🟣 Extemporáneo',
                        'Observaciones': ej['Observaciones'] or 'Ejecucion extemporanea no programada en pedido'
                    })

            df_sem_consolidado = pd.DataFrame(records)
            guardar_ejecucion_real(df_sem_consolidado, semana_enraizamiento=sem_carga, db=session)
            
            total_regs_guardados += len(df_sem_consolidado)
            total_esq_guardados += int(df_sem_consolidado['Esquejes_Reales'].sum())
            total_ban_guardadas += int(df_sem_consolidado['Bandejas_Reales'].sum())

        return {
            "exito": True,
            "semanas": semanas_cargadas,
            "total_registros": total_regs_guardados,
            "total_esquejes": total_esq_guardados,
            "total_bandejas": total_ban_guardadas
        }
    except Exception as e:
        return {"exito": False, "mensaje": str(e)}
    finally:
        if close_sess:
            session.close()


def cargar_historico_enraizamiento(tipo_registro: str = "cierres", db: Session = None) -> pd.DataFrame:
    """
    Carga el histórico unificado directamente desde SQLite (Fuente Única de Verdad: tablas
    'ejecucion_enraizamiento', 'inventario_esquejes' o 'cierre_enraizamiento').
    100% Relacional SQLite SSOT.
    """
    try:
        from app.core.database import SessionLocal
        from app.models.models import CierreEnraizamiento
        session = db if db is not None else SessionLocal()
        close_sess = db is None
        try:
            if "ejecuci" in tipo_registro.lower():
                df_db = cargar_ejecucion_real(semana_enraizamiento=None, db=session)
                if df_db is not None and not df_db.empty:
                    return df_db
            elif "inventario" in tipo_registro.lower() or "recepci" in tipo_registro.lower():
                df_db = cargar_inventario_recepcion(semana_enraizamiento=None, db=session)
                if df_db is not None and not df_db.empty:
                    return df_db
            else:
                # Cierres consolidados: cruzar CierreEnraizamiento (inventario) con EjecucionEnraizamiento (programado vs real)
                cierres_db = session.query(CierreEnraizamiento).all()
                df_ej_all = cargar_ejecucion_real(semana_enraizamiento=None, db=session)

                ej_agg = {}
                if df_ej_all is not None and not df_ej_all.empty:
                    df_ej_tmp = df_ej_all.copy()
                    df_ej_tmp['Semana_Enraizamiento'] = df_ej_tmp['Semana_Enraizamiento'].apply(normalizar_codigo_semana)
                    df_ej_tmp['var_key'] = df_ej_tmp['Variedad'].astype(str).str.strip().str.lower()
                    for col_n in ['Bandejas_Programadas', 'Esquejes_Programados', 'Bandejas_Reales', 'Esquejes_Reales']:
                        if col_n not in df_ej_tmp.columns:
                            df_ej_tmp[col_n] = 0
                        df_ej_tmp[col_n] = pd.to_numeric(df_ej_tmp[col_n], errors='coerce').fillna(0).astype(int)
                    grp_ej = df_ej_tmp.groupby(['Semana_Enraizamiento', 'var_key'], as_index=False).agg({
                        'Bandejas_Programadas': 'sum',
                        'Esquejes_Programados': 'sum',
                        'Bandejas_Reales': 'sum',
                        'Esquejes_Reales': 'sum'
                    })
                    for _, re in grp_ej.iterrows():
                        ej_agg[(str(re['Semana_Enraizamiento']), str(re['var_key']))] = {
                            'Bandejas_Programadas': int(re['Bandejas_Programadas']),
                            'Esquejes_Programados': int(re['Esquejes_Programados']),
                            'Bandejas_Reales': int(re['Bandejas_Reales']),
                            'Esquejes_Reales': int(re['Esquejes_Reales']),
                        }

                if cierres_db:
                    rows = []
                    for c in cierres_db:
                        sem_k = normalizar_codigo_semana(c.semana_enraizamiento)
                        var_s = str(c.variedad or '').strip()
                        ej_info = ej_agg.get((sem_k, var_s.lower()), {})
                        esq_prog = ej_info.get('Esquejes_Programados', int(c.esquejes_requeridos or 0))
                        ban_prog = ej_info.get('Bandejas_Programadas', calcular_bandejas_redondeadas(esq_prog))
                        esq_real = ej_info.get('Esquejes_Reales', 0)
                        ban_real = ej_info.get('Bandejas_Reales', calcular_bandejas_redondeadas(esq_real))
                        tot_disp = int(c.total_disponible or 0)
                        dif_ej = esq_real - esq_prog
                        cump_pct = round((esq_real / esq_prog) * 100.0, 1) if esq_prog > 0 else (100.0 if esq_real > 0 else 0.0)
                        rows.append({
                            "Semana_Enraizamiento": sem_k,
                            "Fecha_Ingreso": str(c.fecha_ingreso or ''),
                            "Flor": str(c.flor or ''),
                            "Color": str(c.color or ''),
                            "Variedad": var_s,
                            "Bandejas_Programadas": ban_prog,
                            "Esquejes_Programados": esq_prog,
                            "Bandejas_Reales": ban_real,
                            "Esquejes_Reales": esq_real,
                            "Diferencia_Ejecucion": dif_ej,
                            "Cumplimiento_Pct": cump_pct,
                            "Stock_Cuarto_Frio": int(c.stock_cuarto_frio or 0),
                            "Esquejes_Recepcion": int(c.esquejes_recepcion or 0),
                            "Bajas_Descartes": int(c.bajas_descartes or 0),
                            "Total_Disponible": tot_disp,
                            "Esquejes_Requeridos": int(c.esquejes_requeridos or 0),
                            "Diferencia_Saldo": int(c.diferencia or 0),
                            "Remanente_Final": max(0, tot_disp - esq_real),
                            "Observaciones": str(c.observaciones or '')
                        })
                    df_res = pd.DataFrame(rows)
                    if not df_res.empty:
                        return df_res
        finally:
            if close_sess:
                session.close()
    except Exception as e_sql:
        logger.warning(f"Error consultando histórico en SQLite: {e_sql}")

    # Fallback downstream si aún no existen registros
    try:
        from app.services.database_sync_service import (
            obtener_ejecucion_enraizamiento_df,
            obtener_inventario_esquejes_df,
            obtener_cierre_enraizamiento_df,
        )
        if "ejecuci" in tipo_registro.lower():
            df = obtener_ejecucion_enraizamiento_df()
        elif "inventario" in tipo_registro.lower() or "recepci" in tipo_registro.lower():
            df = obtener_inventario_esquejes_df()
        else:
            df = obtener_cierre_enraizamiento_df()
        if df is not None and not df.empty and 'Semana_Enraizamiento' in df.columns:
            df['Semana_Enraizamiento'] = df['Semana_Enraizamiento'].apply(normalizar_codigo_semana)
        return df if df is not None else pd.DataFrame()
    except Exception as e:
        logger.error(f"Error al cargar historico ({tipo_registro}): {e}")
        return pd.DataFrame()


def guardar_correccion_historica(tipo_registro: str, df_corregido: pd.DataFrame, semana: str = None) -> bool:
    """
    Guarda o actualiza registros históricos directamente en SQLite (SSOT) aplicando idempotencia estricta.
    """
    if df_corregido is None or df_corregido.empty:
        return False
    try:
        df_copy = df_corregido.copy()
        if 'Semana_Enraizamiento' in df_copy.columns:
            df_copy['Semana_Enraizamiento'] = df_copy['Semana_Enraizamiento'].apply(normalizar_codigo_semana)

        sems_target = [normalizar_codigo_semana(s) for s in df_copy['Semana_Enraizamiento'].dropna().unique()] if 'Semana_Enraizamiento' in df_copy.columns else []
        if not sems_target and semana and str(semana).strip() not in ['(Todas las Semanas)', '']:
            sems_target = [normalizar_codigo_semana(semana)]

        if "ejecuci" in tipo_registro.lower():
            for s in sems_target:
                sub = df_copy[df_copy['Semana_Enraizamiento'] == s] if 'Semana_Enraizamiento' in df_copy.columns else df_copy
                guardar_ejecucion_real(sub, semana_enraizamiento=s)
        elif "inventario" in tipo_registro.lower() or "recepci" in tipo_registro.lower():
            for s in sems_target:
                sub = df_copy[df_copy['Semana_Enraizamiento'] == s] if 'Semana_Enraizamiento' in df_copy.columns else df_copy
                guardar_inventario_recepcion(sub, semana_enraizamiento=s)
        else:
            from app.models.models import CierreEnraizamiento
            session = SessionLocal()
            try:
                for s in sems_target:
                    if not str(s).strip().isdigit():
                        continue
                    sub = df_copy[df_copy['Semana_Enraizamiento'] == s] if 'Semana_Enraizamiento' in df_copy.columns else df_copy
                    session.query(CierreEnraizamiento).filter(CierreEnraizamiento.semana_enraizamiento == int(s)).delete(synchronize_session=False)
                    for _, r_c in sub.iterrows():
                        session.add(CierreEnraizamiento(
                            semana_enraizamiento=int(s),
                            fecha_ingreso=str(r_c.get('Fecha_Ingreso', date.today().strftime('%Y-%m-%d'))),
                            flor=str(r_c.get('Flor', '')),
                            color=str(r_c.get('Color', '')),
                            variedad=str(r_c.get('Variedad', '')),
                            stock_cuarto_frio=int(pd.to_numeric(r_c.get('Stock_Cuarto_Frio', 0), errors='coerce') or 0),
                            esquejes_recepcion=int(pd.to_numeric(r_c.get('Esquejes_Recepcion', 0), errors='coerce') or 0),
                            bajas_descartes=int(pd.to_numeric(r_c.get('Bajas_Descartes', 0), errors='coerce') or 0),
                            total_disponible=int(pd.to_numeric(r_c.get('Total_Disponible', 0), errors='coerce') or 0),
                            esquejes_requeridos=int(pd.to_numeric(r_c.get('Esquejes_Requeridos', 0), errors='coerce') or 0),
                            diferencia=int(pd.to_numeric(r_c.get('Diferencia_Saldo', 0), errors='coerce') or 0),
                            observaciones=str(r_c.get('Observaciones', ''))
                        ))
                session.commit()
            except Exception:
                session.rollback()
                raise
            finally:
                session.close()
        return True
    except Exception as e:
        logger.error(f"Error en guardar_correccion_historica: {e}")
        return False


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


_PLANO_CONGELADO_TABLE_READY = False


def ensure_plano_congelado_table(db: Session) -> None:
    """Crea de forma idempotente la tabla plano_enraizamiento_congelado si no existe."""
    global _PLANO_CONGELADO_TABLE_READY
    if _PLANO_CONGELADO_TABLE_READY:
        return
    try:
        from app.models.models import PlanoEnraizamientoCongelado
        PlanoEnraizamientoCongelado.__table__.create(bind=db.get_bind(), checkfirst=True)
        _PLANO_CONGELADO_TABLE_READY = True
    except Exception as exc:
        logger.warning(f"No se pudo verificar tabla plano_enraizamiento_congelado: {exc}")


def obtener_plano_congelado(semana: str, db: Session) -> dict | None:
    """Retorna el snapshot congelado del Plano Operativo para la semana si existe."""
    import json
    from app.models.models import PlanoEnraizamientoCongelado
    ensure_plano_congelado_table(db)
    sem_norm = normalizar_codigo_semana(semana)
    row = db.query(PlanoEnraizamientoCongelado).filter(
        PlanoEnraizamientoCongelado.semana_enraizamiento == sem_norm
    ).first()
    if not row:
        return None
    det = json.loads(row.plano_json or "[]")
    res_d = json.loads(row.resumen_diario_json or "[]")
    return {
        "semana_enraizamiento": row.semana_enraizamiento,
        "semana_siembra_label": row.semana_siembra_label or "",
        "semana_cosecha_label": row.semana_cosecha_label or "",
        "temporada": row.temporada or "Regular",
        "kpis": json.loads(row.kpis_json or "{}"),
        "df_plano_detallado": pd.DataFrame(det),
        "df_resumen_diario": pd.DataFrame(res_d),
        "resumen_mano_obra": json.loads(row.resumen_mano_obra_json or "{}"),
        "congelado_por": row.congelado_por or "",
        "fecha_congelado": row.fecha_congelado or "",
    }


def guardar_plano_congelado(semana: str, plano: dict, actor: str, db: Session) -> dict:
    """Guarda o actualiza el snapshot inmutable del Plano Operativo para la semana."""
    import json
    from app.models.models import PlanoEnraizamientoCongelado
    ensure_plano_congelado_table(db)
    sem_norm = normalizar_codigo_semana(semana)

    def _to_records(val):
        if isinstance(val, pd.DataFrame):
            return val.where(pd.notnull(val), None).to_dict(orient="records")
        return list(val or [])

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    row = db.query(PlanoEnraizamientoCongelado).filter(
        PlanoEnraizamientoCongelado.semana_enraizamiento == sem_norm
    ).first()
    if not row:
        row = PlanoEnraizamientoCongelado(semana_enraizamiento=sem_norm)
        db.add(row)
    row.semana_siembra_label = str(plano.get("semana_siembra_label") or "")
    row.semana_cosecha_label = str(plano.get("semana_cosecha_label") or "")
    row.temporada = str(plano.get("temporada") or "Regular")
    row.kpis_json = json.dumps(plano.get("kpis") or {}, default=str)
    row.plano_json = json.dumps(_to_records(plano.get("df_plano_detallado")), default=str)
    row.resumen_diario_json = json.dumps(_to_records(plano.get("df_resumen_diario")), default=str)
    row.resumen_mano_obra_json = json.dumps(plano.get("resumen_mano_obra") or {}, default=str)
    row.congelado_por = actor
    row.fecha_congelado = now_str
    db.commit()
    return {"semana": sem_norm, "fecha_congelado": now_str, "congelado_por": actor}


def eliminar_plano_congelado(semana: str, db: Session) -> bool:
    """Elimina el snapshot congelado (solo para reapertura autorizada)."""
    from app.models.models import PlanoEnraizamientoCongelado
    ensure_plano_congelado_table(db)
    sem_norm = normalizar_codigo_semana(semana)
    deleted = db.query(PlanoEnraizamientoCongelado).filter(
        PlanoEnraizamientoCongelado.semana_enraizamiento == sem_norm
    ).delete(synchronize_session=False)
    db.commit()
    return bool(deleted)


def es_semana_aprobada(semana: str, df_inv: pd.DataFrame, db: Session) -> bool:
    """
    Determina si la semana ya fue cerrada/aprobada Y cuenta con ejecución real (>0 esquejes)
    en ejecucion_enraizamiento.
    """
    marcada_aprobada = False
    if isinstance(df_inv, pd.DataFrame) and not df_inv.empty and "Estado_Aprobacion" in df_inv.columns:
        if df_inv["Estado_Aprobacion"].astype(str).str.contains("Aprobado", case=False, na=False).any():
            marcada_aprobada = True
    try:
        from sqlalchemy import func
        from app.models.models import CierreEnraizamiento, EjecucionEnraizamiento
        sem_norm = normalizar_codigo_semana(semana)
        sem_int = int(sem_norm)
        if not marcada_aprobada:
            marcada_aprobada = db.query(CierreEnraizamiento).filter(CierreEnraizamiento.semana_enraizamiento == sem_int).first() is not None
        if not marcada_aprobada:
            return False
        tot_real = (
            db.query(func.coalesce(func.sum(EjecucionEnraizamiento.esquejes_reales), 0))
            .filter(EjecucionEnraizamiento.semana_enraizamiento == sem_norm)
            .scalar()
        ) or 0
        return int(tot_real) > 0
    except Exception:
        return False


def reabrir_semana_aprobada(semana: str, db: Session) -> dict:
    """
    Revierte el estado de cierre/aprobación de una semana de Enraizamiento sin borrar
    los conteos ni las ejecuciones ya registradas, dejando el plano en estado FIJADO
    para agregar variedades extemporáneas o corregir bandejas y volver a aprobar.
    """
    from app.models.models import CierreEnraizamiento, EjecucionEnraizamiento, InventarioEsquejes

    sem_norm = normalizar_codigo_semana(semana)
    sem_int = int(sem_norm)
    c_del = (
        db.query(CierreEnraizamiento)
        .filter(CierreEnraizamiento.semana_enraizamiento == sem_int)
        .delete(synchronize_session=False)
    )
    inv_upd = (
        db.query(InventarioEsquejes)
        .filter(
            InventarioEsquejes.semana_enraizamiento == sem_norm,
            InventarioEsquejes.estado_aprobacion.ilike("%aprobado%"),
        )
        .update({"estado_aprobacion": "Pendiente (Reabierto)"}, synchronize_session=False)
    )
    ej_upd = (
        db.query(EjecucionEnraizamiento)
        .filter(EjecucionEnraizamiento.semana_enraizamiento == sem_norm)
        .update({"estado": "Borrador"}, synchronize_session=False)
    )
    db.commit()
    return {
        "semana": sem_norm,
        "cierre_eliminado": int(c_del or 0),
        "inv_reabiertos": int(inv_upd or 0),
        "ejec_reabiertas": int(ej_upd or 0),
    }


def verificar_bloqueo_semana_anterior(semana: str, db: Session) -> tuple[bool, str]:
    """
    Verifica que no existan semanas abiertas sin aprobar entre la última semana
    aprobada y la semana consultada (evita saltarse semanas, ej. 202653 -> 202701).
    Retorna (bloqueado, primera_semana_pendiente).
    """
    sem_norm = normalizar_codigo_semana(semana)
    if not sem_norm:
        return False, ""

    # Determinar la última semana aprobada en SQLite (CierreEnraizamiento o InventarioEsquejes)
    max_aprobada = ""
    try:
        from app.models.models import CierreEnraizamiento, InventarioEsquejes
        c_max = db.query(CierreEnraizamiento.semana_enraizamiento).order_by(CierreEnraizamiento.semana_enraizamiento.desc()).first()
        if c_max and c_max[0]:
            max_aprobada = normalizar_codigo_semana(str(c_max[0]))
        inv_aprob = (
            db.query(InventarioEsquejes.semana_enraizamiento)
            .filter(InventarioEsquejes.estado_aprobacion.ilike("%aprobado%"))
            .order_by(InventarioEsquejes.semana_enraizamiento.desc())
            .first()
        )
        if inv_aprob and inv_aprob[0]:
            s_inv = normalizar_codigo_semana(str(inv_aprob[0]))
            if s_inv > max_aprobada:
                max_aprobada = s_inv
    except Exception:
        max_aprobada = ""

    if max_aprobada:
        if sem_norm <= max_aprobada:
            return False, ""
        cursor = sumar_semanas_iso(max_aprobada, 1)
        guard = 0
        while cursor < sem_norm and guard < 60:
            df_inv_c = cargar_inventario_recepcion(semana_enraizamiento=cursor, db=db)
            if not es_semana_aprobada(cursor, df_inv_c, db):
                return True, cursor
            cursor = sumar_semanas_iso(cursor, 1)
            guard += 1
        return False, ""

    # Fallback si aún no hay ninguna semana aprobada en el sistema
    sem_ant = normalizar_codigo_semana(restar_semanas_iso(sem_norm, 1))
    if not sem_ant or sem_ant == sem_norm:
        return False, ""
    df_inv_ant = cargar_inventario_recepcion(semana_enraizamiento=sem_ant, db=db)
    tiene_inv_ant = isinstance(df_inv_ant, pd.DataFrame) and not df_inv_ant.empty
    tiene_cong_ant = obtener_plano_congelado(sem_ant, db) is not None
    if not tiene_inv_ant and not tiene_cong_ant:
        return False, sem_ant
    return (not es_semana_aprobada(sem_ant, df_inv_ant, db)), sem_ant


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
        ops_req = round(h_req / 42.0, 1) if h_req > 0 else 0.0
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


