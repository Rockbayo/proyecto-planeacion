import logging
from sqlalchemy.orm import joinedload
import os
import glob
import pandas as pd
from datetime import date, timedelta
from sqlalchemy.orm import Session
from app.models.models import Siembra, EstadoSiembra, CapacidadBloque
from app.core.database import Base, engine
from app.services.forecast_service import isocalendar_to_string
import json

logger = logging.getLogger(__name__)

# app/services/ocupacion_service.py (100% SQLite SSOT)
def obtener_config_capacidad(db: Session = None) -> dict:
    """
    Obtiene la configuración maestra de capacidad física directamente desde SQLite (SedeConfig).
    SSOT: tabla 'sede_config' en data/planeacion.db.
    """
    try:
        from app.core.config_provider import get_config
        cfg = get_config(db)
        sede = cfg.get_sede("CH")
        cap_nominal = json.loads(sede.capacidad_bloques_json) if sede.capacidad_bloques_json else {}
        return {
            "meta_finca": {
                "tallos_m2_anual": float(sede.meta_tallos_m2_anual),
                "ciclos_anuales_promedio": float(sede.ciclos_anuales_promedio),
                "ancho_cama_m": float(sede.ancho_cama_m),
                "largo_cama_m": float(sede.largo_cama_m),
                "area_neta_cama_m2": float(sede.area_neta_cama_m2)
            },
            "capacidad_nominal": cap_nominal,
            "transicion_capacidad": {
                "activo": True,
                "semana_corte": int(sede.semana_corte_reduccion),
                "descripcion": "Transición programada: ajuste de camas en Bloques 01, 02 y 03",
                "bloques_afectados": {
                    "01": {"naves_menos": 2, "camas_menos": 16.0},
                    "02": {"naves_menos": 2, "camas_menos": 16.0},
                    "03": {"naves_menos": 2, "camas_menos": 16.0}
                },
                "total_camas_menos": float(sede.camas_reducidas),
                "camas_post_transicion": float(sede.camas_comerciales_reducida),
                "area_post_transicion_m2": float(sede.area_productiva_reducida_m2)
            }
        }
    except Exception as e:
        logger.warning(f"Fallback memoria config_capacidad desde SQLite: {e}")
        return {
            "meta_finca": {
                "tallos_m2_anual": 265.0,
                "ciclos_anuales_promedio": 3.5,
                "ancho_cama_m": 1.20,
                "largo_cama_m": 30.00,
                "area_neta_cama_m2": 36.0
            },
            "capacidad_nominal": {
                "01": {"naves": 30, "camas": 240, "area_m2": 14070.0, "uso": "Comercial"},
                "02": {"naves": 27, "camas": 160, "area_m2": 9450.08, "uso": "Comercial"},
                "03": {"naves": 25, "camas": 184, "area_m2": 11154.856, "uso": "Comercial"},
                "04": {"naves": 29, "camas": 232, "area_m2": 12744.456, "uso": "Comercial"},
                "05": {"naves": 20, "camas": 160, "area_m2": 8326.4, "uso": "Comercial"},
                "06": {"naves": 24, "camas": 192, "area_m2": 9902.016, "uso": "Comercial"},
                "INV": {"naves": 8, "camas": 48, "area_m2": 2835.024, "uso": "Investigación"}
            },
            "transicion_capacidad": {
                "activo": True,
                "semana_corte": 202648,
                "descripcion": "Transición programada: ajuste de camas en Bloques 01, 02 y 03",
                "bloques_afectados": {
                    "01": {"naves_menos": 2, "camas_menos": 16.0},
                    "02": {"naves_menos": 2, "camas_menos": 16.0},
                    "03": {"naves_menos": 2, "camas_menos": 16.0}
                },
                "total_camas_menos": 48.0,
                "camas_post_transicion": 1120.0,
                "area_post_transicion_m2": 62212.0
            }
        }

def guardar_config_capacidad(cfg: dict, db: Session = None):
    """
    Persiste la configuración de capacidad en SQLite (SedeConfig).
    """
    try:
        from app.models.config_models import SedeConfig
        from app.core.database import SessionLocal
        should_close = False
        if db is None:
            db = SessionLocal()
            should_close = True
        sede = db.query(SedeConfig).filter(SedeConfig.codigo == "CH").first()
        if sede:
            meta = cfg.get("meta_finca", {})
            if "tallos_m2_anual" in meta:
                sede.meta_tallos_m2_anual = float(meta["tallos_m2_anual"])
            if "ciclos_anuales_promedio" in meta:
                sede.ciclos_anuales_promedio = float(meta["ciclos_anuales_promedio"])
            if "ancho_cama_m" in meta:
                sede.ancho_cama_m = float(meta["ancho_cama_m"])
            if "largo_cama_m" in meta:
                sede.largo_cama_m = float(meta["largo_cama_m"])
            if "area_neta_cama_m2" in meta:
                sede.area_neta_cama_m2 = float(meta["area_neta_cama_m2"])
            if "capacidad_nominal" in cfg:
                sede.capacidad_bloques_json = json.dumps(cfg["capacidad_nominal"])
            db.commit()
        if should_close:
            db.close()
    except Exception as e:
        logger.warning(f"Error guardando config_capacidad en SQLite: {e}")


# Constantes Maestras de la Finca y Cronograma de Transición (SSOT: config_provider)
try:
    from app.core.config_provider import get_config
    _cfg = get_config()
    _sede = _cfg.get_sede("CH")
    SEMANA_CORTE_REDUCCION_AREA = _sede.semana_corte_reduccion
    CAMAS_COMERCIALES_TOTALES = _sede.camas_comerciales_actual
    CAMAS_COMERCIALES_REDUCIDAS = _sede.camas_comerciales_reducida
    CAMAS_INV_TOTALES = _sede.camas_inv
    CAMAS_TOTALES_INSTALADAS = _sede.camas_totales_instaladas
    CAMAS_TOTALES_POST_REDUCCION = _sede.camas_totales_post_reduccion
    AREA_PRODUCTIVA_ACTUAL_M2 = _sede.area_productiva_actual_m2
    AREA_PRODUCTIVA_REDUCIDA_M2 = _sede.area_productiva_reducida_m2
    AREA_PRODUCTIVA_TOTAL_M2 = _sede.area_productiva_reducida_m2
    AREA_PRODUCTIVA_ANTERIOR_M2 = _sede.area_productiva_actual_m2
    ANCHO_CAMA_M = _sede.ancho_cama_m
    LARGO_CAMA_M = _sede.largo_cama_m
    AREA_NETA_CAMA_M2 = _sede.area_neta_cama_m2
    META_TALLOS_M2_ANUAL = _sede.meta_tallos_m2_anual
    PLAN_TALLOS_ANUAL_DEFAULT = _sede.plan_tallos_anual_default
    CICLOS_ANUALES_PROMEDIO = _sede.ciclos_anuales_promedio
except Exception:
    SEMANA_CORTE_REDUCCION_AREA = 202648
    CAMAS_COMERCIALES_TOTALES = 1168.0
    CAMAS_COMERCIALES_REDUCIDAS = 1120.0
    CAMAS_INV_TOTALES = 48.0
    CAMAS_TOTALES_INSTALADAS = 1216.0
    CAMAS_TOTALES_POST_REDUCCION = 1168.0
    AREA_PRODUCTIVA_ACTUAL_M2 = 64878.0
    AREA_PRODUCTIVA_REDUCIDA_M2 = 62212.0
    AREA_PRODUCTIVA_TOTAL_M2 = 62212.0
    AREA_PRODUCTIVA_ANTERIOR_M2 = 64878.0
    ANCHO_CAMA_M = 1.20
    LARGO_CAMA_M = 30.00
    AREA_NETA_CAMA_M2 = 36.0
    META_TALLOS_M2_ANUAL = 265.0
    PLAN_TALLOS_ANUAL_DEFAULT = 15800000.0
    CICLOS_ANUALES_PROMEDIO = 3.5

CAMAS_REDUCIDAS_TOTALES = 48.0
NAVES_REDUCIDAS_TOTALES = 6
NAVES_POR_BLOQUE_REDUCIDAS = {'01': 2, '02': 2, '03': 2, '04': 0, '05': 0, '06': 0, 'INV': 0}
CAMAS_POR_BLOQUE_REDUCIDAS = {'01': 16.0, '02': 16.0, '03': 16.0, '04': 0.0, '05': 0.0, '06': 0.0, 'INV': 0.0}

CAPACIDAD_BLOQUES_ACTUAL = {
    '01': 240.0, '02': 160.0, '03': 184.0, '04': 232.0, '05': 160.0, '06': 192.0, 'INV': 48.0
}
CAPACIDAD_BLOQUES_REDUCIDA = {
    '01': 224.0, '02': 144.0, '03': 168.0, '04': 232.0, '05': 160.0, '06': 192.0, 'INV': 48.0
}
CAPACIDAD_BLOQUES = CAPACIDAD_BLOQUES_ACTUAL
FACTOR_AJUSTE_AREA = CAMAS_COMERCIALES_REDUCIDAS / CAMAS_COMERCIALES_TOTALES

def inicializar_o_cargar_capacidad(db: Session) -> pd.DataFrame:
    """
    Inicializa o sincroniza la tabla 'capacidad_bloques' a partir de SQLite (Fuente Única de Verdad).
    Mantiene el área bruta física de cada bloque según infraestructura y calcula el área productiva normalizada a 61,878 m2
    para los bloques comerciales (01 a 06), separando el bloque INV como Investigación (2,835.02 m2).
    100% Relacional SQLite SSOT.
    """
    # Asegurar que la tabla exista en la base de datos
    Base.metadata.create_all(bind=engine, tables=[CapacidadBloque.__table__])

    # 1. Consulta directa a SQLite: Si la tabla ya cuenta con registros, retorna sin leer archivos planos
    registros_db = db.query(CapacidadBloque).all()
    if registros_db and len(registros_db) >= 7:
        return pd.DataFrame([
            {
                'bloque': cb.bloque,
                'naves': cb.naves,
                'camas': cb.camas,
                'area_bruta_m2': cb.area_bruta_m2,
                'area_productiva_m2': cb.area_productiva_m2,
                'es_comercial': cb.es_comercial,
                'observaciones': cb.observaciones
            }
            for cb in registros_db
        ])

    datos_default = [
        {"bloque": "INV", "naves": 8, "camas": 48, "area_bruta_m2": 2835.024, "es_comercial": False, "obs": "Investigación / I+D"},
        {"bloque": "01", "naves": 30, "camas": 240, "area_bruta_m2": 14070.0, "es_comercial": True, "obs": "Comercial"},
        {"bloque": "02", "naves": 27, "camas": 160, "area_bruta_m2": 9450.08, "es_comercial": True, "obs": "Comercial"},
        {"bloque": "03", "naves": 25, "camas": 184, "area_bruta_m2": 11154.856, "es_comercial": True, "obs": "Comercial"},
        {"bloque": "04", "naves": 29, "camas": 232, "area_bruta_m2": 12744.456, "es_comercial": True, "obs": "Comercial"},
        {"bloque": "05", "naves": 20, "camas": 160, "area_bruta_m2": 8326.4, "es_comercial": True, "obs": "Comercial"},
        {"bloque": "06", "naves": 24, "camas": 192, "area_bruta_m2": 9902.016, "es_comercial": True, "obs": "Comercial"},
    ]
    df_raw = pd.DataFrame(datos_default)

    # Limpieza numérica y tipado
    df_raw['bloque'] = df_raw['bloque'].astype(str).str.replace('"', '').str.strip()
    df_raw['naves'] = pd.to_numeric(df_raw['naves'].astype(str).str.replace('"', ''), errors='coerce').fillna(0).astype(int)
    df_raw['camas'] = pd.to_numeric(df_raw['camas'].astype(str).str.replace('"', ''), errors='coerce').fillna(0).astype(int)
    df_raw['area_bruta_m2'] = pd.to_numeric(df_raw['area_bruta_m2'].astype(str).str.replace('"', ''), errors='coerce').fillna(0.0)

    # Normalización del área productiva comercial a 61,878 m2
    mask_comercial = df_raw['bloque'].str.upper() != 'INV'
    tot_bruta_comercial = df_raw.loc[mask_comercial, 'area_bruta_m2'].sum()
    if tot_bruta_comercial > 0:
        factor_prod = AREA_PRODUCTIVA_TOTAL_M2 / tot_bruta_comercial
    else:
        factor_prod = 1.0

    records_to_db = []
    for _, row in df_raw.iterrows():
        b_name = row['bloque']
        es_com = (b_name.upper() != 'INV')
        bruta = float(row['area_bruta_m2'])
        if es_com:
            prod = round(bruta * factor_prod, 2)
            obs = "Bloque Comercial"
        else:
            prod = round(bruta, 2)
            obs = "Bloque de Investigación (I+D / Pruebas / Madres)"

        records_to_db.append({
            'bloque': b_name,
            'naves': int(row['naves']),
            'camas': int(row['camas']),
            'area_bruta_m2': bruta,
            'area_productiva_m2': prod,
            'es_comercial': es_com,
            'observaciones': obs
        })

    # Guardar / Actualizar en DB
    for r in records_to_db:
        cb = db.query(CapacidadBloque).filter(CapacidadBloque.bloque == r['bloque']).first()
        if not cb:
            cb = CapacidadBloque(
                sede="CH",
                bloque=r['bloque'],
                naves=r['naves'],
                camas=r['camas'],
                area_bruta_m2=r['area_bruta_m2'],
                area_productiva_m2=r['area_productiva_m2'],
                es_comercial=r['es_comercial'],
                observaciones=r['observaciones']
            )
            db.add(cb)
        else:
            cb.naves = r['naves']
            cb.camas = r['camas']
            cb.area_bruta_m2 = r['area_bruta_m2']
            cb.area_productiva_m2 = r['area_productiva_m2']
            cb.es_comercial = r['es_comercial']
            cb.observaciones = r['observaciones']

    db.commit()
    try:
        from app.core.cache_manager import invalidate_all_sop_caches
        invalidate_all_sop_caches()
    except Exception:
        pass
    return pd.DataFrame(records_to_db)

def obtener_estado_ocupacion_actual(db: Session) -> pd.DataFrame:
    """
    Compara las siembras vivas actuales (en producción) contra la capacidad física
    de cada bloque, identificando camas físicas ocupadas, lotes sembrados, área real y densidad.
    
    Regla Física Clave:
    - Una cama física se identifica unívocamente por (Nave, Lado, Cama).
    - Si una cama tiene varias variedades (lotes compartidos), cuenta como 1 única cama física ocupada.
    - La ocupación física de camas jamás puede exceder el 100% de la capacidad del bloque.
    """
    inicializar_o_cargar_capacidad(db)
    bloques_cap = db.query(CapacidadBloque).order_by(CapacidadBloque.bloque).all()

    # Obtener todas las siembras vivas en producción
    siembras_vivas = db.query(Siembra).options(joinedload(Siembra.variedad), joinedload(Siembra.ubicacion)).filter(Siembra.estado == EstadoSiembra.EN_PRODUCCION).all()
    bloque_data = {}

    for s in siembras_vivas:
        ubi = s.ubicacion
        b_raw = str(ubi.bloque if ubi else '').replace('.0', '').strip()
        b_norm = f"0{b_raw}" if (len(b_raw) == 1 and b_raw.isdigit()) else b_raw.upper()
        if b_norm not in bloque_data:
            bloque_data[b_norm] = {
                'beds': set(),
                'lotes': 0,
                'area_sembrada': 0.0,
                'plantas': 0
            }
        bed_key = (ubi.nave if ubi else None, ubi.lado if ubi else None, ubi.cama if ubi else None)
        bloque_data[b_norm]['beds'].add(bed_key)
        bloque_data[b_norm]['lotes'] += 1
        bloque_data[b_norm]['area_sembrada'] += (s.area_m2 or 0.0)
        bloque_data[b_norm]['plantas'] += (s.plantas_sembradas or 0)

    rows = []
    for b in bloques_cap:
        b_key = b.bloque
        camas_cap = b.camas
        d = bloque_data.get(b_key, {'beds': set(), 'lotes': 0, 'area_sembrada': 0.0, 'plantas': 0})
        
        # Camas físicas ocupadas reales: dedup de (Nave, Lado, Cama) y con tope estricto al 100% de capacidad
        camas_unicas_count = len(d['beds'])
        camas_occ = min(camas_cap, camas_unicas_count)
        camas_lib = max(0, camas_cap - camas_occ)
        pct_occ = (camas_occ / camas_cap * 100.0) if camas_cap > 0 else 0.0

        # Dimensiones reales de cama según planos de la finca
        m2_cama_planos = round(b.area_bruta_m2 / camas_cap, 2) if camas_cap > 0 else 0.0
        m2_cama_prod = round(b.area_productiva_m2 / camas_cap, 2) if camas_cap > 0 else 0.0

        # Área productiva ocupada y libre
        if camas_occ >= camas_cap:
            area_occ = b.area_productiva_m2
        else:
            area_occ = round(camas_occ * m2_cama_prod, 2)
        area_lib = round(max(0.0, b.area_productiva_m2 - area_occ), 2)

        # Densidad de siembra real en campo (plantas / m2 sembrado)
        densidad_pl_m2 = round((d['plantas'] / d['area_sembrada']), 1) if d['area_sembrada'] > 0 else 0.0
        
        # Camas compartidas / multivariedad
        camas_compartidas = max(0, d['lotes'] - camas_unicas_count)

        rows.append({
            "Bloque": b_key,
            "Uso": "Comercial" if b.es_comercial else "Investigación",
            "Naves": b.naves,
            "Camas_Capacidad": camas_cap,
            "Camas_Ocupadas_Hoy": camas_occ,
            "Camas_Libres_Hoy": camas_lib,
            "Ocupacion_%": round(pct_occ, 1),
            "Lotes_Sembrados": d['lotes'],
            "Camas_Compartidas": camas_compartidas,
            "Area_Planos_m2": b.area_bruta_m2,
            "m2_Por_Cama_Planos": m2_cama_planos,
            "Area_Productiva_m2": b.area_productiva_m2,
            "Area_Ocupada_m2": area_occ,
            "Area_Libre_m2": area_lib,
            "Densidad_pl_m2": densidad_pl_m2
        })

    return pd.DataFrame(rows)

def clasificar_temporada_oficial_sop(sem_int: int, saved_seasons: list = None) -> str:
    """
    Clasifica la semana operativa según las ventanas oficiales de la Matriz de Balance y Cobertura (M09).
    Ventanas estacionales oficiales S&OP:
    - Fall: 202632 a 202646
    - Navidad: 202648 a 202650
    - San valentin: 202703 a 202705
    - Madres: 202715 a 202717
    - Summer: 202719 a 202731
    - Every Day: Semanas restantes
    """
    if saved_seasons is None:
        try:
            from app.services.corte_service import cargar_config_temporadas
            saved_seasons = cargar_config_temporadas()
        except Exception:
            saved_seasons = None

    if saved_seasons:
        for s in saved_seasons:
            s_name = s.get("Temporada", "")
            s_ini = int(float(s.get("Semana Inicio", 0)))
            s_fin = int(float(s.get("Semana Fin", 0)))
            if s_ini <= sem_int <= s_fin:
                return s_name

    # Fallback canónico oficial
    if 202632 <= sem_int <= 202646:
        return "Fall"
    elif 202648 <= sem_int <= 202650:
        return "Navidad"
    elif 202703 <= sem_int <= 202705:
        return "San valentin"
    elif 202715 <= sem_int <= 202717:
        return "Madres"
    elif 202719 <= sem_int <= 202731:
        return "Summer"

    return "Every Day"

def calcular_ocupacion_semanal_52w(db: Session, start_date: date = None) -> tuple:
    """
    Calcula la curva dinámica de ocupación semana a semana para las 52 semanas.
    Cruza el pedido real de material vegetal (SQLite pedidos_consolidados) contra la capacidad física
    de 1,168 camas comerciales (1,120 post-S202648).
    
    Compara:
    1. Plan Original (calculado sobre el área previa de 64,878 m2): Puede superar el 100% de capacidad en picos.
    2. Plan Ajustado (escalado a la capacidad real actual de 61,878 m2 mediante factor 0.95376):
       Se mantiene siempre dentro de los techos físicos de la finca.
    """
    if not start_date:
        start_date = date.today()


    # 1. Calendario de las 52 semanas
    semanas_lista = []
    d_iter = start_date - timedelta(weeks=2) # Incluir 2 semanas hacia atrás
    for _ in range(54):
        semanas_lista.append(isocalendar_to_string(d_iter))
        d_iter += timedelta(days=7)

    # 2. Rastrear permanencia en cama del inventario vivo
    siembras_vivas = db.query(Siembra).options(joinedload(Siembra.variedad), joinedload(Siembra.ubicacion)).filter(Siembra.estado == EstadoSiembra.EN_PRODUCCION).all()
    sem_corte_bd = max([isocalendar_to_string(s.fecha_siembra) for s in siembras_vivas] or ['202641'])
    ocupacion_matrix = {
        s: {
            'camas_vivas': 0,
            'camas_pedido_original': 0.0,
            'camas_pedido_ajustado': 0.0,
            'siembra_camas': 0.0,
            'por_bloque_vivas': {b: 0.0 for b in ['01', '02', '03', '04', '05', '06', 'INV']}
        } for s in semanas_lista
    }

    # Tracking de camas físicas únicas por semana para el inventario vivo
    camas_vivas_por_sem = {s: set() for s in semanas_lista}
    camas_vivas_por_sem_por_bloque = {s: {b: set() for b in ['01', '02', '03', '04', '05', '06', 'INV']} for s in semanas_lista}

    def normalizar_bloque(b_val):
        if b_val is None:
            return '01'
        s = str(b_val).strip()
        if s.endswith('.0'):
            s = s[:-2]
        if len(s) == 1 and s.isdigit():
            return f"0{s}"
        s_upper = s.upper()
        if s_upper in ['INV', '01', '02', '03', '04', '05', '06']:
            return s_upper
        return '01'

    for siembra in siembras_vivas:
        if isocalendar_to_string(siembra.fecha_siembra) > sem_corte_bd:
            continue
        var = siembra.variedad
        ubi = siembra.ubicacion
        dia_ini = var.dia_inicio if (var and var.dia_inicio and var.dia_inicio > 0) else 84
        
        # Duración: días a inicio + 14 días de cosecha + 7 días (1 semana) de rotación/descanso de suelo
        dias_permanencia = dia_ini + 21
        f_siem = siembra.fecha_siembra
        f_fin_rotacion = f_siem + timedelta(days=dias_permanencia)

        b_norm = normalizar_bloque(ubi.bloque if ubi else None)
        bed_id = (b_norm, ubi.nave if ubi else 0, ubi.lado if ubi else '', ubi.cama if ubi else 0)

        # Marcar semanas ocupadas
        f_check = f_siem
        while f_check <= f_fin_rotacion:
            sem_str = isocalendar_to_string(f_check)
            if sem_str in ocupacion_matrix:
                camas_vivas_por_sem[sem_str].add(bed_id)
                camas_vivas_por_sem_por_bloque[sem_str][b_norm].add(bed_id)
            f_check += timedelta(days=7)

    for s in semanas_lista:
        ocupacion_matrix[s]['camas_vivas'] = min(int(CAMAS_COMERCIALES_TOTALES), len(camas_vivas_por_sem[s]))
        for b in ['01', '02', '03', '04', '05', '06', 'INV']:
            cap_b = CAPACIDAD_BLOQUES.get(b, 240.0)
            ocupacion_matrix[s]['por_bloque_vivas'][b] = min(cap_b, float(len(camas_vivas_por_sem_por_bloque[s][b])))

    # 3. Cruzar con el Plan Detallado Aprobado (SQLite plan_aprobado_detallado con latencia < 5ms)
    siembras_por_sem = {}
    try:
        from sqlalchemy import text
        from app.core.database import engine
        with engine.connect() as conn:
            rows_det = conn.execute(text("SELECT semana_siembra, sum(camas) FROM plan_aprobado_detallado GROUP BY semana_siembra")).fetchall()
            if rows_det:
                siembras_por_sem = {str(r[0]): float(r[1]) for r in rows_det}
    except Exception:
        pass

    if not siembras_por_sem:
        from app.services.mva_service import generar_plan_mva
        try:
            df_mrp = generar_plan_mva(filepath=None, week_is="Pedido")
            if not df_mrp.empty and 'Semana_Siembra' in df_mrp.columns:
                df_mrp['Camas_Req'] = df_mrp['Esquejes_Para_Siembra (Final)'] / 5200.0
                siembras_por_sem = df_mrp.groupby('Semana_Siembra')['Camas_Req'].sum().to_dict()
        except Exception:
            pass

    if siembras_por_sem:
        for sem_s, camas_req in siembras_por_sem.items():
            s_str = str(sem_s)
            if s_str in ocupacion_matrix:
                ocupacion_matrix[s_str]['siembra_camas'] += camas_req

            if s_str <= sem_corte_bd or len(s_str) < 6:
                continue

            try:
                y = int(s_str[:4])
                w = int(s_str[4:])
                dt_s = date.fromisocalendar(y, w, 1)

                for sem_offset in range(14):
                    dt_occ = dt_s + timedelta(weeks=sem_offset)
                    s_occ = isocalendar_to_string(dt_occ)
                    if s_occ in ocupacion_matrix:
                        ocupacion_matrix[s_occ]['camas_pedido_original'] += camas_req
                        s_int = int(s_occ) if str(s_occ).isdigit() else 202640
                        if s_int >= SEMANA_CORTE_REDUCCION_AREA:
                            ocupacion_matrix[s_occ]['camas_pedido_ajustado'] += (camas_req * FACTOR_AJUSTE_AREA)
                        else:
                            ocupacion_matrix[s_occ]['camas_pedido_ajustado'] += camas_req
            except Exception:
                pass

    # 4. Formatear resultados finales
    res_semanal = []
    bloques_detalle = []

    try:
        from app.services.corte_service import cargar_config_temporadas
        saved_seasons_cache = cargar_config_temporadas()
    except Exception:
        saved_seasons_cache = None

    def clasificar_temporada(sem_int):
        return clasificar_temporada_oficial_sop(sem_int, saved_seasons_cache)

    for sem in sorted(semanas_lista):
        info = ocupacion_matrix[sem]
        c_vivas = info['camas_vivas']
        c_ped_orig = info['camas_pedido_original']
        c_ped_adj = info['camas_pedido_ajustado']

        # La ocupación total es la suma aditiva de camas vivas remanentes + siembras futuras en suelo
        camas_tot_orig = float(c_vivas + c_ped_orig)
        camas_tot_adj = float(c_vivas + c_ped_adj)

        sem_int = int(sem) if sem.isdigit() else 202640
        temp = clasificar_temporada(sem_int)

        if sem_int < SEMANA_CORTE_REDUCCION_AREA:
            area_cap_sem = AREA_PRODUCTIVA_ACTUAL_M2
            camas_cap_sem = CAMAS_COMERCIALES_TOTALES
            regimen_area = "Base Actual (64,878 m² - 1,168 camas)"
        else:
            area_cap_sem = AREA_PRODUCTIVA_REDUCIDA_M2
            camas_cap_sem = CAMAS_COMERCIALES_REDUCIDAS
            regimen_area = "Base Reducida (62,212 m² - 1,120 camas, -48 camas en B01, B02, B03)"

        m2_cama_sem = area_cap_sem / camas_cap_sem

        # Métricas del Plan Original (Base 64,878 m2 / 1,168 camas)
        pct_orig = round((camas_tot_orig / CAMAS_COMERCIALES_TOTALES) * 100.0, 1)

        # Métricas del Plan Ajustado al régimen vigente de la semana
        c_adj_clamped = min(camas_cap_sem, round(camas_tot_adj, 1))
        pct_adj = round((c_adj_clamped / camas_cap_sem) * 100.0, 1)
        libres_adj = max(0.0, camas_cap_sem - c_adj_clamped)

        area_occ_adj = round(c_adj_clamped * m2_cama_sem, 1)
        area_lib_adj = round(max(0.0, area_cap_sem - area_occ_adj), 1)

        # Diagnóstico de estado
        if pct_orig > 100.0:
            estado = "🔴 PICO DE CAPACIDAD (>100%)"
        elif pct_adj >= 95.0:
            estado = "🟠 ALTA DEMANDA (95%-100%)"
        elif pct_adj >= 85.0:
            estado = "🟢 ÓPTIMO SOSTENIDO (85%-95%)"
        else:
            estado = "🟡 VALLE / SUBOCUPADO"

        dif_camas = round(max(0.0, camas_tot_orig - c_adj_clamped), 1)
        ahorro_esquejes = int(round(dif_camas * 5200))
        s_camas = round(info['siembra_camas'], 1)

        res_semanal.append({
            "Semana": sem,
            "Semana_Num": f"S{sem[-2:]}",
            "Semana_Label": f"S{sem[2:]}",
            "Temporada": temp,
            "Regimen_Area": regimen_area,
            "Area_Capacidad_m2": area_cap_sem,
            "Camas_Siembra": s_camas,
            "Esquejes_Siembra": int(round(s_camas * 5200)),
            "Camas_Inventario_Vivo": round(float(c_vivas), 1),
            "Camas_Siembras_Futuras": round(float(c_ped_adj), 1),
            "Camas_Ocupadas": round(c_adj_clamped, 1),
            "Camas_Libres": round(libres_adj, 1),
            "Ocupacion_%": pct_adj,
            "Camas_Plan_Original": round(camas_tot_orig, 1),
            "Ocupacion_Original_%": pct_orig,
            "Diferencia_Camas": dif_camas,
            "Ahorro_Esquejes": ahorro_esquejes,
            "Area_Ocupada_m2": area_occ_adj,
            "Area_Libre_m2": area_lib_adj,
            "Estado_Capacidad": estado
        })

        # Detalle por bloques para cada semana (aplica reducción en B01, B02, B03 desde S2648)
        for b_code in ['01', '02', '03', '04', '05', '06', 'INV']:
            if sem_int < SEMANA_CORTE_REDUCCION_AREA:
                cap_b = CAPACIDAD_BLOQUES_ACTUAL.get(b_code, 240.0)
                ratio_b = (cap_b / CAMAS_COMERCIALES_TOTALES) if b_code != 'INV' else 0.0
            else:
                cap_b = CAPACIDAD_BLOQUES_REDUCIDA.get(b_code, 240.0)
                ratio_b = (cap_b / CAMAS_COMERCIALES_REDUCIDAS) if b_code != 'INV' else 0.0

            c_vivas_b = info['por_bloque_vivas'].get(b_code, 0.0)
            c_ped_orig_b = c_ped_orig * ratio_b
            c_ped_adj_b = c_ped_adj * ratio_b
            s_camas_b = round(s_camas * ratio_b, 1)
            esquejes_b = int(round(s_camas_b * 5200))

            camas_tot_orig_b = round(c_vivas_b + c_ped_orig_b, 1)
            camas_tot_adj_b = min(cap_b, round(c_vivas_b + c_ped_adj_b, 1))
            camas_niv_b = min(cap_b, camas_tot_orig_b)

            pct_orig_b = round((camas_tot_orig_b / cap_b * 100.0), 1) if cap_b > 0 else 0.0
            pct_adj_b = round((camas_tot_adj_b / cap_b * 100.0), 1) if cap_b > 0 else 0.0
            pct_niv_b = round((camas_niv_b / cap_b * 100.0), 1) if cap_b > 0 else 0.0
            libres_b = round(max(0.0, cap_b - camas_niv_b), 1)
            dif_camas_b = round(max(0.0, camas_tot_orig_b - camas_niv_b), 1)
            ahorro_esq_b = int(round(dif_camas_b * 5200))

            if pct_orig_b > 100.0:
                estado_b = "🔴 PICO DE CAPACIDAD (>100%)"
            elif pct_niv_b >= 95.0:
                estado_b = "🟠 ALTA DEMANDA (95%-100%)"
            elif pct_niv_b >= 85.0:
                estado_b = "🟢 ÓPTIMO SOSTENIDO (85%-95%)"
            else:
                estado_b = "🟡 VALLE / SUBOCUPADO"

            bloques_detalle.append({
                "Semana": sem,
                "Semana_Num": f"S{sem[-2:]}",
                "Semana_Label": f"S{sem[2:]}",
                "Bloque": b_code,
                "Capacidad_Camas": cap_b,
                "Camas_Capacidad": cap_b,
                "Camas_Siembra": s_camas_b,
                "Esquejes_Siembra": esquejes_b,
                "Camas_Inventario_Vivo": round(float(c_vivas_b), 1),
                "Camas_Siembras_Futuras": round(float(c_ped_adj_b), 1),
                "Camas_Ocupadas": round(camas_tot_adj_b, 1),
                "Camas_Niveladas_OpB": round(camas_niv_b, 1),
                "Camas_Plan_Original": round(camas_tot_orig_b, 1),
                "Camas_Libres": round(libres_b, 1),
                "Ocupacion_%": pct_adj_b,
                "Ocupacion_Nivelada_%": pct_niv_b,
                "Ocupacion_Original_%": pct_orig_b,
                "Diferencia_Camas": dif_camas_b,
                "Ahorro_Esquejes": ahorro_esq_b,
                "Temporada": temp,
                "Estado_Capacidad": estado_b
            })

    return pd.DataFrame(res_semanal), pd.DataFrame(bloques_detalle)

_CACHE_OCUPACION_DICT = {}

def consultar_camas_disponibles_campo(semana_siembra: str, db: Session = None, refrescar_cache: bool = False) -> dict:
    """
    Retorna la disponibilidad física de camas en campo para una semana de siembra específica.
    Permite validar si hay espacio libre para siembras adicionales o absorción de excedentes
    respetando el techo máximo de 1,120 camas comerciales post-reducción (S202648) o 1,168 pre-reducción.
    """
    global _CACHE_OCUPACION_DICT
    sem_str = str(semana_siembra).strip().replace("S", "")
    sem_int = int(sem_str) if sem_str.isdigit() else 202640
    techo_camas = CAMAS_COMERCIALES_REDUCIDAS if sem_int >= SEMANA_CORTE_REDUCCION_AREA else CAMAS_COMERCIALES_TOTALES

    if refrescar_cache or not _CACHE_OCUPACION_DICT:
        try:
            close_db = False
            if db is None:
                from app.core.database import SessionLocal
                db = SessionLocal()
                close_db = True
            try:
                df_sem, _ = calcular_ocupacion_semanal_52w(db)
            finally:
                if close_db and db:
                    db.close()
            if not df_sem.empty:
                _CACHE_OCUPACION_DICT = {
                    str(r['Semana']).strip(): {
                        'camas_ocupadas': float(r['Camas_Ocupadas']),
                        'camas_libres': float(r['Camas_Libres']),
                        'ocupacion_pct': float(r['Ocupacion_%']),
                        'capacidad_techo': float(CAMAS_COMERCIALES_REDUCIDAS if (int(str(r['Semana'])) if str(r['Semana']).isdigit() else 202640) >= SEMANA_CORTE_REDUCCION_AREA else CAMAS_COMERCIALES_TOTALES)
                    }
                    for _, r in df_sem.iterrows()
                }
        except Exception as e:
            logger.error(f"Error consultando ocupación de campo: {e}")
            _CACHE_OCUPACION_DICT = {}

    info = _CACHE_OCUPACION_DICT.get(sem_str)
    if info:
        c_ocup = info['camas_ocupadas']
        c_lib = max(0.0, round(techo_camas - c_ocup, 1))
        pct = round((c_ocup / techo_camas) * 100.0, 1)
    else:
        c_ocup = 0.0
        c_lib = float(techo_camas)
        pct = 0.0

    return {
        "semana": sem_str,
        "capacidad_techo": float(techo_camas),
        "camas_ocupadas": float(c_ocup),
        "camas_libres": float(c_lib),
        "porcentaje_ocupacion": float(pct),
        "hay_espacio_disponible": bool(c_lib >= 0.5),
        "es_pico_saturado": bool(pct >= 99.0 or c_lib < 0.5)
    }

def calcular_balanceo_estacional(df_semanal: pd.DataFrame, meta_tallos_m2: float = META_TALLOS_M2_ANUAL) -> dict:
    """
    Analiza el desempeño estacional de la finca frente a la meta de 265 tallos/m2 (16.4M tallos)
    y genera las recomendaciones de optimización para picos (Madres/Valentín) y valles (Summer).
    """
    res_por_temporada = []
    
    # Agrupar por temporada
    for temp, grp in df_semanal.groupby("Temporada"):
        sems_cnt = len(grp)
        prom_occ_camas = grp["Camas_Ocupadas"].mean()
        prom_occ_pct = grp["Ocupacion_%"].mean()
        prom_area_occ = grp["Area_Ocupada_m2"].mean()
        prom_area_lib = grp["Area_Libre_m2"].mean()
        camas_libres_prom = grp["Camas_Libres"].mean()

        # Tallos estimados producidos en la temporada a 3.5 ciclos y meta 265 tallos/m2
        tallos_temp_est = (prom_area_occ * meta_tallos_m2 * (sems_cnt / 52.0))

        res_por_temporada.append({
            "Temporada": temp,
            "Semanas_Duracion": sems_cnt,
            "Camas_Ocupadas_Prom": round(prom_occ_camas, 1),
            "Camas_Libres_Prom": round(camas_libres_prom, 1),
            "Ocupacion_%": round(prom_occ_pct, 1),
            "Area_Ocupada_m2": round(prom_area_occ, 1),
            "Area_Libre_m2": round(prom_area_lib, 1),
            "Tallos_Proyectados": int(round(tallos_temp_est))
        })

    df_temp_summary = pd.DataFrame(res_por_temporada).sort_values(by="Temporada")

    # Diagnóstico de Picos y Summer
    recomendaciones = []

    # Ajuste por Reducción de Área (64,878 m2 -> 62,212 m2, -48 camas en B01, B02, B03)
    dif_m2 = AREA_PRODUCTIVA_ANTERIOR_M2 - AREA_PRODUCTIVA_TOTAL_M2
    dif_tallos_meta = int(round(dif_m2 * meta_tallos_m2))
    dif_tallos_plan = int(round(PLAN_TALLOS_ANUAL_DEFAULT * (1.0 - FACTOR_AJUSTE_AREA)))
    recomendaciones.append({
        "Tipo": "Ajuste Mandatorio por Reducción Física (6 Naves / 48 Camas en B01, B02, B03)",
        "Diagnostico": f"A partir de S{SEMANA_CORTE_REDUCCION_AREA}, la finca reduce físicamente 6 naves (48 camas en total: 2 naves / 16 camas en B01, 2 naves / 16 camas en B02 y 2 naves / 16 camas en B03). La capacidad comercial pasa de 1,168 a 1,120 camas (62,212 m², -4.11%).",
        "Accion_Optima": f"Aplicar el Factor de Escalamiento Real de {FACTOR_AJUSTE_AREA:.5f} (-4.11%) y las cancelaciones dirigidas sobre los bloques 1, 2 y 3 para operar dentro del nuevo techo físico de 1,120 camas comerciales."
    })
    
    # Summer
    row_summer = df_temp_summary[df_temp_summary['Temporada'].str.contains('Summer', case=False, na=False)]
    if not row_summer.empty:
        camas_lib_summer = row_summer['Camas_Libres_Prom'].iloc[0]
        area_lib_summer = row_summer['Area_Libre_m2'].iloc[0]
        recomendaciones.append({
            "Tipo": "Estrategia Summer (Valle de Baja Demanda)",
            "Diagnostico": f"Durante las 17 semanas de Summer se liberan en promedio {camas_lib_summer:.0f} camas (~{area_lib_summer:,.0f} m² desocupados).",
            "Accion_Optima": "Concentrar siembras en Bloques 01, 02 y 05 al 100%, y PROGRAMAR PARADA TOTAL de los Bloques 03 y 04 para solarización profunda del suelo y mantenimiento mayor de riego, ahorrando costos de iluminación nocturna y jornales."
        })

    # San Valentín y Madres
    recomendaciones.append({
        "Tipo": "Estrategia Picos (San Valentín y Madres)",
        "Diagnostico": "La demanda de las semanas pico supera la capacidad instantánea si se concentra en 3 semanas.",
        "Accion_Optima": "Aplicar Suavizado de Siembras (Planting Smoothing): Escalonar un 20% de las siembras de pico hacia semanas previas (S-1 y S-2) utilizando variedades con mayor vida en florero y almacenamiento en frío para cosechar sin superar las 1,168 camas comerciales."
    })

    return {
        "df_temporadas": df_temp_summary,
        "recomendaciones": recomendaciones,
        "kpis_maestros": {
            "area_productiva_m2": AREA_PRODUCTIVA_TOTAL_M2,
            "area_anterior_m2": AREA_PRODUCTIVA_ANTERIOR_M2,
            "factor_ajuste": FACTOR_AJUSTE_AREA,
            "reduccion_pct": round((1.0 - FACTOR_AJUSTE_AREA) * 100.0, 2),
            "camas_comerciales": int(CAMAS_COMERCIALES_TOTALES),
            "camas_inv": int(CAMAS_INV_TOTALES),
            "meta_tallos_m2": META_TALLOS_M2_ANUAL,
            "meta_tallos_anual": int(AREA_PRODUCTIVA_TOTAL_M2 * META_TALLOS_M2_ANUAL),
            "meta_tallos_anual_anterior": int(AREA_PRODUCTIVA_ANTERIOR_M2 * META_TALLOS_M2_ANUAL),
            "diferencia_tallos_meta": dif_tallos_meta,
            "diferencia_tallos_plan": dif_tallos_plan,
            "ciclos_anuales": CICLOS_ANUALES_PROMEDIO,
            "dimensiones_cama": f"{ANCHO_CAMA_M} m x {LARGO_CAMA_M} m ({AREA_NETA_CAMA_M2} m² netos)"
        }
    }

def aplicar_nivelacion_quirurgica_picos(db: Session, max_camas: float = CAMAS_COMERCIALES_TOTALES, df_52w: pd.DataFrame = None) -> dict:
    """
    Implementa la Opción B (Nivelación Quirúrgica en Picos):
    - Identifica las semanas donde la demanda acumulada del Plan Original supera las 1,168 camas comerciales.
    - Aplica un ajuste de escalonamiento y reducción exclusivamente en las siembras que componen los picos de sobrecupo.
    - Mantiene al 100% intactas todas las semanas regulares y las 17 semanas de Summer (donde la ocupación es baja y sobra área).
    
    Retorna:
    - df_semanal_nivelado: Curva de 52 semanas con picos nivelados dentro de 1,168 camas.
    - df_pedido_nivelado: Pedido de material vegetal con los volúmenes nivelados por variedad y semana.
    - kpis_nivelacion: Resumen cuantitativo de camas y esquejes ajustados vs conservados.
    """
    from app.services.mva_service import generar_plan_mva

    df_mrp = generar_plan_mva(filepath=None, week_is="Pedido")
    if df_mrp.empty or 'Semana_Siembra' not in df_mrp.columns:
        return {
            "df_semanal_nivelado": pd.DataFrame(),
            "df_pedido_nivelado": pd.DataFrame(),
            "kpis_nivelacion": {}
        }

    # Estimar camas requeridas por fila (a 5,200 esquejes por cama comercial)
    df_mrp['Camas_Req'] = df_mrp['Esquejes_Para_Siembra (Final)'] / 5200.0
    siembras_orig = df_mrp.groupby('Semana_Siembra')['Camas_Req'].sum().to_dict()

    # Función auxiliar para calcular ocupación acumulada de 14 semanas por cama
    def calcular_ocupacion_matriz(siem_dict):
        occ_map = {}
        for s, c in sorted(siem_dict.items()):
            try:
                y = int(str(s)[:4])
                w = int(str(s)[4:])
                dt_s = date.fromisocalendar(y, w, 1)
                for sem_offset in range(14):
                    s_occ = isocalendar_to_string(dt_s + timedelta(weeks=sem_offset))
                    occ_map[s_occ] = occ_map.get(s_occ, 0.0) + c
            except Exception:
                pass
        return occ_map

    occ_orig = calcular_ocupacion_matriz(siembras_orig)
    siembras_niveladas = dict(siembras_orig)

    # Nivelación iterativa exclusivamente sobre las semanas con sobrecupo (> techo_semana)
    for _ in range(6):
        occ_curr = calcular_ocupacion_matriz(siembras_niveladas)
        over_weeks = {}
        for s, v in occ_curr.items():
            if '202635' <= s <= '202752':
                s_int = int(s) if str(s).isdigit() else 202640
                techo_sem = CAMAS_COMERCIALES_REDUCIDAS if s_int >= SEMANA_CORTE_REDUCCION_AREA else max_camas
                if v > techo_sem:
                    over_weeks[s] = (v, techo_sem)
        if not over_weeks:
            break
        for s_over, (v_over, t_over) in over_weeks.items():
            exceso = v_over - t_over
            y_o = int(str(s_over)[:4])
            w_o = int(str(s_over)[4:])
            dt_o = date.fromisocalendar(y_o, w_o, 1)

            # Identificar las semanas de siembra activas en esta semana de exceso
            active_siems = []
            for s_cand in sorted(siembras_niveladas.keys()):
                y_c = int(str(s_cand)[:4])
                w_c = int(str(s_cand)[4:])
                dt_c = date.fromisocalendar(y_c, w_c, 1)
                diff_sem = (dt_o - dt_c).days // 7
                if 0 <= diff_sem < 14 and siembras_niveladas[s_cand] > 0:
                    active_siems.append((s_cand, siembras_niveladas[s_cand]))

            if active_siems:
                tot_act = sum(c for _, c in active_siems)
                if tot_act > 0:
                    factor = max(0.85, (tot_act - exceso) / tot_act)
                    for s_c, _ in active_siems:
                        siembras_niveladas[s_c] *= factor

    occ_nivelada = calcular_ocupacion_matriz(siembras_niveladas)

    # Calcular factores de ajuste por semana de siembra
    factores_por_semana = {}
    for s_sem in siembras_orig.keys():
        c_orig = siembras_orig[s_sem]
        c_niv = siembras_niveladas.get(s_sem, c_orig)
        factores_por_semana[s_sem] = (c_niv / c_orig) if c_orig > 0 else 1.0

    # Actualizar el dataframe de pedido detallado
    df_ped_niv = df_mrp.copy()
    df_ped_niv['Factor_Ajuste_OpB'] = df_ped_niv['Semana_Siembra'].map(factores_por_semana).fillna(1.0)
    df_ped_niv['Esquejes_Para_Siembra (Final)'] = (df_ped_niv['Esquejes_Para_Siembra (Final)'] * df_ped_niv['Factor_Ajuste_OpB']).round().astype(int)
    df_ped_niv['Esquejes_Pedido_MV'] = df_ped_niv['Esquejes_Para_Siembra (Final)']
    df_ped_niv['Camas_Req'] = df_ped_niv['Esquejes_Para_Siembra (Final)'] / 5200.0

    # Construir curva semanal nivelada
    res_semanal = []
    if df_52w is not None and not df_52w.empty:
        semanas_52 = sorted(list(df_52w['Semana'].unique()))
        orig_camas_map = dict(zip(df_52w['Semana'], df_52w['Camas_Plan_Original']))
        siembra_camas_map = dict(zip(df_52w['Semana'], df_52w['Camas_Siembra'])) if 'Camas_Siembra' in df_52w.columns else {}
        vivas_camas_map = dict(zip(df_52w['Semana'], df_52w['Camas_Inventario_Vivo'])) if 'Camas_Inventario_Vivo' in df_52w.columns else {}
        siembras_fut_map = dict(zip(df_52w['Semana'], df_52w['Camas_Siembras_Futuras'])) if 'Camas_Siembras_Futuras' in df_52w.columns else {}
    else:
        semanas_todas = sorted(list(set(list(occ_orig.keys()) + list(occ_nivelada.keys()))))
        semanas_52 = [s for s in semanas_todas if '202640' <= s <= '202740']
        orig_camas_map = {}
        siembra_camas_map = {}
        vivas_camas_map = {}
        siembras_fut_map = {}

    try:
        from app.services.corte_service import cargar_config_temporadas
        saved_seasons_cache_niv = cargar_config_temporadas()
    except Exception:
        saved_seasons_cache_niv = None

    def clasificar_temporada(sem_int):
        return clasificar_temporada_oficial_sop(sem_int, saved_seasons_cache_niv)

    for s in semanas_52:
        sem_int = int(s) if str(s).isdigit() else 202640
        techo_sem_actual = CAMAS_COMERCIALES_REDUCIDAS if sem_int >= SEMANA_CORTE_REDUCCION_AREA else max_camas
        c_orig = round(float(orig_camas_map.get(s, occ_orig.get(s, 0.0))), 1)
        c_niv = round(min(techo_sem_actual, c_orig), 1)
        s_camas = round(float(siembra_camas_map.get(s, 0.0)), 1)
        c_vivas = round(float(vivas_camas_map.get(s, 0.0)), 1)
        # En el plan operativo nivelado, las siembras proyectadas en campo no pueden exceder la capacidad total nivelada menos el inventario vivo
        c_fut = round(max(0.0, c_niv - c_vivas), 1)
        pct_orig = round((c_orig / techo_sem_actual) * 100.0, 1)
        pct_niv = round((c_niv / techo_sem_actual) * 100.0, 1)
        libres_niv = round(max(0.0, techo_sem_actual - c_niv), 1)
        dif_c = round(max(0.0, c_orig - c_niv), 1)
        dif_esq = int(round(dif_c * 5200))

        temp = clasificar_temporada(sem_int)

        if c_orig > techo_sem_actual:
            est = "🟢 CAPACIDAD COMPLETA (100%)"
        elif pct_niv >= 95.0:
            est = "🟠 ALTA DEMANDA (95%-100%)"
        elif pct_niv >= 85.0:
            est = "🟢 ÓPTIMO SOSTENIDO (85%-95%)"
        else:
            est = "🟡 VALLE / SUBOCUPADO"

        res_semanal.append({
            "Semana": s,
            "Semana_Num": f"S{s[-2:]}",
            "Semana_Label": f"S{s[2:]}",
            "Temporada": temp,
            "Camas_Siembra": s_camas,
            "Esquejes_Siembra": int(round(s_camas * 5200)),
            "Camas_Inventario_Vivo": c_vivas,
            "Camas_Siembras_Futuras": c_fut,
            "Camas_Plan_Original": c_orig,
            "Ocupacion_Original_%": pct_orig,
            "Camas_Niveladas_OpB": c_niv,
            "Ocupacion_Nivelada_%": pct_niv,
            "Camas_Libres": libres_niv,
            "Ajuste_Camas": dif_c,
            "Ajuste_Esquejes": dif_esq,
            "Estado": est
        })

    df_semanal_niv = pd.DataFrame(res_semanal)

    # Identificar semanas intervenidas vs semanas 100% conservadas
    sems_intervenidas = [s for s, f in factores_por_semana.items() if f < 0.999]
    sems_intactas = [s for s, f in factores_por_semana.items() if f >= 0.999]

    camas_tot_orig = sum(siembras_orig.values())
    camas_tot_niv = sum(siembras_niveladas.values())
    camas_dif_anual = round(camas_tot_orig - camas_tot_niv, 1)

    kpis_niv = {
        "max_camas_original": max([v for s, v in occ_orig.items() if s in semanas_52] or [1168.0]),
        "max_camas_nivelado": max(df_semanal_niv['Camas_Niveladas_OpB']) if not df_semanal_niv.empty else max_camas,
        "techo_comercial": max_camas,
        "camas_ajustadas_total_anio": camas_dif_anual,
        "esquejes_ajustados_total_anio": int(round(camas_dif_anual * 5200)),
        "semanas_pico_intervenidas": len(sems_intervenidas),
        "semanas_intactas_100pct": len(sems_intactas),
        "lista_semanas_pico": sorted(sems_intervenidas)
    }

    return {
        "df_semanal_nivelado": df_semanal_niv,
        "df_pedido_nivelado": df_ped_niv,
        "kpis_nivelacion": kpis_niv
    }

def exportar_pedido_nivelado_excel(df_pedido_nivelado: pd.DataFrame) -> bytes:
    """
    Exporta el Pedido Consolidado Nivelado por Opción B a formato Excel con la estructura
    estándar para la plataforma ERP (Matriz de semanas S{YYYYWW} en columnas).
    """
    import io
    if df_pedido_nivelado.empty:
        out = io.BytesIO()
        with pd.ExcelWriter(out, engine='xlsxwriter') as writer:
            pd.DataFrame().to_excel(writer, sheet_name='Pedido_Nivelado_OpB', index=False)
        return out.getvalue()

    col_sem = 'Semana_Pedido_MV' if 'Semana_Pedido_MV' in df_pedido_nivelado.columns else 'Semana_Siembra'
    df_pivot = df_pedido_nivelado.groupby(['Flor', 'Color', 'Variedad', col_sem])['Esquejes_Para_Siembra (Final)'].sum().unstack(fill_value=0).reset_index()
    
    # Formatear nombres de columnas con prefijo S
    cols_nuevas = []
    for c in df_pivot.columns:
        c_str = str(c)
        if c_str.isdigit() and len(c_str) == 6:
            cols_nuevas.append(f"S{c_str}")
        else:
            cols_nuevas.append(c_str)
    df_pivot.columns = cols_nuevas

    out = io.BytesIO()
    with pd.ExcelWriter(out, engine='xlsxwriter') as writer:
        df_pivot.to_excel(writer, sheet_name='Pedido_Nivelado_OpB', index=False)
    return out.getvalue()

def obtener_dimensiones_camas_bloques(db: Session = None, base_area: str = "productiva", densidad_pl_m2: float = 87.1, pct_buffer: float = 5.0) -> dict:
    """
    Retorna el dimensionamiento físico de camas para cada bloque comercial (01 a 06),
    el promedio ponderado de la finca y el estándar de 5,200.
    
    base_area: 'productiva' (normalizada a 61,878 m2) o 'bruta' (planos físicos)
    densidad_pl_m2: Densidad agronómica de siembra (default 87.1 plantas / m2)
    pct_buffer: Margen de seguridad para cubrir pérdidas de enraizamiento/transporte (default 5.0%)
    """
    if db is None:
        from app.core.database import SessionLocal
        local_db = SessionLocal()
        close_on_exit = True
    else:
        local_db = db
        close_on_exit = False

    try:
        inicializar_o_cargar_capacidad(local_db)
        bloques = local_db.query(CapacidadBloque).filter(CapacidadBloque.es_comercial == True).order_by(CapacidadBloque.bloque).all()

        info = {}
        tot_camas = 0
        tot_area = 0.0

        for b in bloques:
            b_code = str(b.bloque).strip()
            camas = b.camas
            area = b.area_productiva_m2 if base_area == "productiva" else b.area_bruta_m2
            m2_cama = round(area / camas, 2) if camas > 0 else 0.0
            plantas_cama = round(m2_cama * densidad_pl_m2)
            esquejes_cama = round(plantas_cama * (1.0 + (pct_buffer / 100.0)))
            dif_vs_5200 = esquejes_cama - 5200

            tot_camas += camas
            tot_area += area

            info[b_code] = {
                "bloque": b_code,
                "nombre": f"Bloque {b_code}",
                "camas": camas,
                "area_total_m2": area,
                "m2_cama": m2_cama,
                "densidad_pl_m2": densidad_pl_m2,
                "plantas_cama": plantas_cama,
                "pct_buffer": pct_buffer,
                "esquejes_cama": esquejes_cama,
                "dif_vs_5200": dif_vs_5200
            }

        m2_cama_finca = round(tot_area / tot_camas, 2) if tot_camas > 0 else 52.98
        pl_cama_finca = round(m2_cama_finca * densidad_pl_m2)
        esq_cama_finca = round(pl_cama_finca * (1.0 + (pct_buffer / 100.0)))

        info["FINCA"] = {
            "bloque": "FINCA",
            "nombre": "Promedio Ponderado Finca (62,212 m²)",
            "camas": tot_camas,
            "area_total_m2": round(tot_area, 2),
            "m2_cama": m2_cama_finca,
            "densidad_pl_m2": densidad_pl_m2,
            "plantas_cama": pl_cama_finca,
            "pct_buffer": pct_buffer,
            "esquejes_cama": esq_cama_finca,
            "dif_vs_5200": esq_cama_finca - 5200
        }

        info["STD_5200"] = {
            "bloque": "STD_5200",
            "nombre": "Estándar Fijo Anterior (5,200)",
            "camas": tot_camas,
            "area_total_m2": round(tot_area, 2),
            "m2_cama": 56.71,
            "densidad_pl_m2": densidad_pl_m2,
            "plantas_cama": round(5200 / (1.0 + (pct_buffer / 100.0))),
            "pct_buffer": pct_buffer,
            "esquejes_cama": 5200,
            "dif_vs_5200": 0
        }

        return info
    finally:
        if close_on_exit and local_db:
            local_db.close()

def resolver_bloque_tentativo(sem_siembra: str, df_bloques_52w: pd.DataFrame = None, modo_bloque: str = "AUTO", dict_dimensiones: dict = None) -> tuple:
    """
    Resuelve el bloque comercial de destino y sus parámetros de dimensionamiento.
    
    modo_bloque:
    - 'AUTO': Determina el bloque con menor ocupación en sem_siembra
    - 'FINCA': Promedio ponderado de la finca
    - 'STD_5200': Estándar anterior fijo de 5,200
    - '01', '02', '03', '04', '05', '06': Bloque específico
    
    Retorna: (codigo_bloque, info_dict)
    """
    if dict_dimensiones is None:
        dict_dimensiones = obtener_dimensiones_camas_bloques()

    if modo_bloque in dict_dimensiones and modo_bloque != "AUTO":
        return modo_bloque, dict_dimensiones[modo_bloque]

    # Modo AUTO: buscar bloque con menor ocupación en esa semana
    if modo_bloque == "AUTO" and df_bloques_52w is not None and not df_bloques_52w.empty:
        sem_clean = str(sem_siembra).replace("S", "").strip()
        df_sem = df_bloques_52w[(df_bloques_52w['Semana'].astype(str) == sem_clean) & (df_bloques_52w['Bloque'] != 'INV')]
        if not df_sem.empty:
            df_sem_sorted = df_sem.sort_values(by='Camas_Ocupadas', ascending=True)
            best_b = str(df_sem_sorted.iloc[0]['Bloque']).strip()
            if best_b in dict_dimensiones:
                return best_b, dict_dimensiones[best_b]

    # Fallback a promedio ponderado de finca
    return "FINCA", dict_dimensiones.get("FINCA", dict_dimensiones.get("01"))

def calcular_cancelaciones_reduccion_area_s2648(archivo_pedido: str = None, sem_inicio: str = None, sem_fin: str = None, db: Session = None) -> pd.DataFrame:
    """
    Calcula el excedente de material vegetal derivado de la reducción física de 48 camas en 6 naves 
    (2 naves en B01, 2 naves en B02 y 2 naves en B03, pasando de 1,168 a 1,120 camas, -4.11%) 
    a partir de la semana de siembra 202648.
    
    100% Relacional SQLite SSOT (pedidos_consolidados / plan_aprobado_detallado).
    Identifica para cada orden en la ventana ejecutable (< 24 semanas) los esquejes 
    que no tienen cama disponible y deben ser cancelados para evitar sobrecostos.
    """
    from datetime import date, timedelta
    from app.services.mva_service import generar_plan_mva

    hoy = date.today()
    if not sem_inicio:
        y, w, _ = (hoy + timedelta(weeks=1)).isocalendar()
        sem_inicio = f"S{y}{w:02d}"
    if not sem_fin:
        y, w, _ = (hoy + timedelta(weeks=24)).isocalendar()
        sem_fin = f"S{y}{w:02d}"

    sem_ini_clean = sem_inicio if sem_inicio.startswith("S") else f"S{sem_inicio}"
    sem_fin_clean = sem_fin if sem_fin.startswith("S") else f"S{sem_fin}"

    df_mrp = generar_plan_mva(filepath=archivo_pedido, week_is="Pedido", db=db)
    if df_mrp.empty or "Semana_Siembra" not in df_mrp.columns:
        return pd.DataFrame()

    df_mrp['Sem_Ped_Clean'] = 'S' + df_mrp['Semana_Pedido_MV'].astype(str)
    df_mrp['Sem_Siem_Clean'] = df_mrp['Semana_Siembra'].astype(str)

    # Filtrar por semanas de siembra >= 202648 y ventana ejecutable de pedido
    mask = (
        (df_mrp['Sem_Siem_Clean'] >= str(SEMANA_CORTE_REDUCCION_AREA)) &
        (df_mrp['Sem_Ped_Clean'] >= sem_ini_clean) &
        (df_mrp['Sem_Ped_Clean'] < sem_fin_clean)
    )
    df_filt = df_mrp[mask].copy()
    if df_filt.empty:
        return pd.DataFrame()

    FACTOR_REDUCCION = CAMAS_COMERCIALES_REDUCIDAS / CAMAS_COMERCIALES_TOTALES

    # Cargar Plan Detallado Aprobado directamente desde SQLite para proteger el surtido al 100% y validar techo +10%
    plan_map = {}
    try:
        from app.services.database_sync_service import obtener_plan_aprobado_detallado_df
        df_det = obtener_plan_aprobado_detallado_df(db=None)
        if not df_det.empty:
            df_det['Semana_Siembra'] = df_det['Semana_Siembra'].astype(str)
            df_det['Var_Norm'] = df_det['Variedad'].astype(str).str.strip().str.lower()
            plan_map = df_det.groupby(['Var_Norm', 'Semana_Siembra'])['Esquejes'].sum().to_dict()
    except Exception:
        plan_map = {}

    # Agrupar pedidos consolidados por variedad y semana
    df_agg = df_filt.groupby(['Flor', 'Color', 'Variedad', 'Sem_Siem_Clean', 'Sem_Ped_Clean'])['Esquejes_Para_Siembra (Final)'].sum().reset_index()

    records = []
    for _, row in df_agg.iterrows():
        v = str(row['Variedad']).strip()
        v_norm = v.lower()
        sem_s = str(row['Sem_Siem_Clean'])
        esq_ped = int(row['Esquejes_Para_Siembra (Final)'])
        
        plan_esq = plan_map.get((v_norm, sem_s), 0)
        
        if plan_esq > 0:
            # Regla S&OP: Se permite hasta un +10% sobre el Plan Aprobado
            max_permitido = int(round(plan_esq * 1.10))
            if esq_ped > max_permitido:
                exceso_esq = esq_ped - max_permitido
                camas_canc = int(exceso_esq // 5200)
                
                # Regla de Gobernanza: Mínimo 1 cama completa y proteger 100% del Plan (surtido intacto)
                if camas_canc >= 1:
                    esq_canc = camas_canc * 5200
                    esq_restante = esq_ped - esq_canc
                    if esq_restante < plan_esq:
                        camas_canc = int(max(0, (esq_ped - plan_esq) // 5200))
                        esq_canc = camas_canc * 5200
                        esq_restante = esq_ped - esq_canc
                    
                    if camas_canc >= 1:
                        cump_pct = round((esq_restante / plan_esq) * 100.0, 1) if plan_esq > 0 else 100.0
                        records.append({
                            "Flor": str(row.get('Flor', '')).strip(),
                            "Color": str(row.get('Color', '')).strip(),
                            "Variedad": v,
                            "Semana_Siembra": f"S{sem_s}",
                            "Semana_Cancelacion": row['Sem_Ped_Clean'],
                            "Tallos_Plan": plan_esq,
                            "Plan_con_Colchon_10%": max_permitido,
                            "Tallos_ForeCast": esq_ped,
                            "Excedente_Color_Neto": f"Exceso >10% Plan: {exceso_esq:,} esq",
                            "Excedente_Tallos": exceso_esq,
                            "Aprovechamiento_%": 100.0,
                            "Camas_a_Cancelar": camas_canc,
                            "Esquejes_a_Cancelar": esq_canc,
                            "Finca_Cumplimiento_%": cump_pct,
                            "Finca_Margen_Tallos": esq_restante - plan_esq,
                            "Gobernanza_Riesgo": "🟢 Segura (Mín. 1 Cama / Protege 100% Plan)",
                            "Es_Segura": True,
                            "Motivo": f"Excedente supera el límite máximo permitido (+10% sobre Plan) y libera {camas_canc} cama(s) completa(s)"
                        })
        else:
            # Si no hay registro en Plan Detallado, evaluar reducción física de área (-4.11%, 48 camas)
            exceso_area = esq_ped * (1.0 - FACTOR_REDUCCION)
            camas_canc = int(exceso_area // 5200)
            if camas_canc >= 1:
                esq_canc = camas_canc * 5200
                records.append({
                    "Flor": str(row.get('Flor', '')).strip(),
                    "Color": str(row.get('Color', '')).strip(),
                    "Variedad": v,
                    "Semana_Siembra": f"S{sem_s}",
                    "Semana_Cancelacion": row['Sem_Ped_Clean'],
                    "Tallos_Plan": esq_ped,
                    "Plan_con_Colchon_10%": int(round(esq_ped * 1.10)),
                    "Tallos_ForeCast": esq_ped,
                    "Excedente_Color_Neto": f"Exceso Reducción 48 Camas: {esq_canc:,} esq",
                    "Excedente_Tallos": int(round(exceso_area)),
                    "Aprovechamiento_%": 100.0,
                    "Camas_a_Cancelar": camas_canc,
                    "Esquejes_a_Cancelar": esq_canc,
                    "Finca_Cumplimiento_%": 100.0,
                    "Finca_Margen_Tallos": 0,
                    "Gobernanza_Riesgo": "🟢 Mandatorio (48 Camas Reducidas en B01, B02, B03)",
                    "Es_Segura": True,
                    "Motivo": f"Ajuste por reducción física de 48 camas (6 naves en B01, B02, B03) a partir de S{SEMANA_CORTE_REDUCCION_AREA} (libera {camas_canc} cama(s))"
                })

    return pd.DataFrame(records)


def aplicar_cancelaciones_a_planes_maestros(
    df_canc: pd.DataFrame,
    detailed_file: str = None,
    pedido_file: str = None,
    db: Session = None
) -> dict:
    """
    Aplica de manera permanente las cancelaciones aprobadas directamente sobre SQLite (Single Source of Truth).
    Actualiza las tablas 'plan_aprobado_detallado' y 'pedidos_consolidados'.
    
    Retorna un resumen de camas y esquejes descontados y semanas afectadas.
    """
    if df_canc.empty:
        return {"status": "warning", "message": "No hay cancelaciones para aplicar.", "camas": 0, "esquejes": 0}

    tot_esq_canc = int(df_canc['Esquejes_a_Cancelar'].sum())
    tot_cam_canc = int(df_canc['Camas_a_Cancelar'].sum())
    afectados_det = 0
    afectados_ped = 0

    # 1. Actualizar Base de Datos SQLite (Single Source of Truth)
    try:
        from app.core.database import SessionLocal
        from app.models.models import PlanAprobadoDetallado, PedidoConsolidado
        from sqlalchemy import func
        from app.services.mva_service import iso_add_weeks
        
        should_close = False
        db_session = db
        if db_session is None:
            db_session = SessionLocal()
            should_close = True
            
        for _, row in df_canc.iterrows():
            v_clean = str(row['Variedad']).strip()
            sem_canc = str(row.get('Semana_Cancelacion', '')).replace('S', '').strip()
            sem_s = str(row.get('Semana_Siembra', '')).replace('S', '').strip()
            if not sem_s or sem_s.lower() == 'nan':
                sem_s = iso_add_weeks(sem_canc, 4) if sem_canc else ""
            esq_canc = int(row['Esquejes_a_Cancelar'])
            cam_canc = float(row['Camas_a_Cancelar'])

            # Descontar en PlanAprobadoDetallado
            det_rows = db_session.query(PlanAprobadoDetallado).filter(
                func.lower(PlanAprobadoDetallado.variedad) == v_clean.lower(),
                PlanAprobadoDetallado.semana_siembra == sem_s
            ).all()
            for d_row in det_rows:
                d_row.esquejes = max(0, int(round((d_row.esquejes or 0) - esq_canc)))
                d_row.camas = max(0.0, round((d_row.camas or 0.0) - cam_canc, 1))
                afectados_det += 1

            # Descontar en PedidoConsolidado
            sem_p_clean = sem_canc
            sem_p_s = f"S{sem_canc}"
            ped_rows = db_session.query(PedidoConsolidado).filter(
                func.lower(PedidoConsolidado.variedad) == v_clean.lower(),
                (PedidoConsolidado.semana_pedido == sem_p_clean) | (PedidoConsolidado.semana_pedido == sem_p_s)
            ).all()
            for p_row in ped_rows:
                p_row.esquejes = max(0, int(round((p_row.esquejes or 0) - esq_canc)))
                afectados_ped += 1

        db_session.commit()
        try:
            from app.core.cache_manager import invalidate_all_sop_caches
            invalidate_all_sop_caches()
        except Exception:
            pass
        if should_close:
            db_session.close()
    except Exception as e_sql:
        logger.warning(f"Aviso actualizando SQLite en cancelaciones: {e_sql}")

    # 2. Espejo opcional en disco SOLO si se especifica y existe físicamente
    if detailed_file and os.path.exists(detailed_file):
        try:
            df_det = pd.read_csv(detailed_file)
            df_det['Var_Norm'] = df_det['Variedad'].astype(str).str.strip().str.lower()
            df_det['Sem_Siem_Clean'] = df_det['Semana_Siembra'].astype(str).str.replace('S', '').str.strip()

            from app.services.mva_service import iso_add_weeks
            for _, row in df_canc.iterrows():
                v_norm = str(row['Variedad']).strip().lower()
                sem_s = str(row.get('Semana_Siembra', '')).replace('S', '').strip()
                if not sem_s or sem_s.lower() == 'nan':
                    sem_canc = str(row.get('Semana_Cancelacion', '')).replace('S', '').strip()
                    sem_s = iso_add_weeks(sem_canc, 4) if sem_canc else ""
                esq_canc = int(row['Esquejes_a_Cancelar'])
                cam_canc = float(row['Camas_a_Cancelar'])

                mask = (df_det['Var_Norm'] == v_norm) & (df_det['Sem_Siem_Clean'] == sem_s)
                if mask.any():
                    idx = df_det[mask].index[0]
                    esq_act = int(df_det.at[idx, 'Esquejes'])
                    cam_act = float(df_det.at[idx, 'Camas'])
                    
                    df_det.at[idx, 'Esquejes'] = max(0, esq_act - esq_canc)
                    df_det.at[idx, 'Camas'] = max(0.0, round(cam_act - cam_canc, 1))

            df_det = df_det.drop(columns=['Var_Norm', 'Sem_Siem_Clean'], errors='ignore')
            df_det.to_csv(detailed_file, index=False)
        except Exception:
            pass

    # 3. Espejo opcional en PedidoConsolidado_master.xlsx SOLO si se especifica y existe físicamente
    if pedido_file and os.path.exists(pedido_file):
        try:
            df_ped = pd.read_excel(pedido_file)
            df_ped['Var_Norm'] = df_ped['Variedad'].astype(str).str.strip().str.lower()

            for _, row in df_canc.iterrows():
                v_norm = str(row['Variedad']).strip().lower()
                sem_ped = str(row.get('Semana_Cancelacion', '')).strip()
                if not sem_ped.startswith('S'):
                    sem_ped = f"S{sem_ped}"
                esq_canc = int(row['Esquejes_a_Cancelar'])

                if sem_ped in df_ped.columns:
                    mask = df_ped['Var_Norm'] == v_norm
                    if mask.any():
                        idx = df_ped[mask].index[0]
                        val_act = pd.to_numeric(df_ped.at[idx, sem_ped], errors='coerce') or 0
                        df_ped.at[idx, sem_ped] = max(0, int(round(val_act - esq_canc)))

            df_ped = df_ped.drop(columns=['Var_Norm'], errors='ignore')
            cols_sem = [c for c in df_ped.columns if str(c).startswith('S202')]
            if 'Total' in df_ped.columns and cols_sem:
                df_ped['Total'] = df_ped[cols_sem].sum(axis=1)

            with pd.ExcelWriter(pedido_file, engine='xlsxwriter') as writer:
                df_ped.to_excel(writer, sheet_name='Hoja1', index=False)
        except Exception:
            pass

    return {
        "status": "success",
        "message": f"Se aplicaron con éxito las cancelaciones de {tot_cam_canc} camas ({tot_esq_canc:,} esquejes).",
        "camas": tot_cam_canc,
        "esquejes": tot_esq_canc,
        "ordenes_detallado": afectados_det,
        "ordenes_pedido": afectados_ped
    }


# =============================================================================
# MAESTRO DE INFRAESTRUCTURA FÍSICA DE CAMAS (BLOQUE -> NAVE -> LADO -> CAMA)
# =============================================================================

AREA_ESTANDAR_POR_BLOQUE = {
    "01": 58.625,
    "02": 59.063,
    "03": 61.156,
    "04": 54.933,
    "05": 52.040,
    "06": 51.573,
}

MALLA_BLOQUES_COMERCIALES = {
    "01": (1, 30),   # 30 naves -> 240 camas
    "02": (8, 27),   # 20 naves -> 160 camas
    "03": (3, 25),   # 23 naves -> 184 camas
    "04": (1, 29),   # 29 naves -> 232 camas
    "05": (1, 20),   # 20 naves -> 160 camas
    "06": (1, 24),   # 24 naves -> 192 camas
}

NAVES_BAJA_DEFAULT_S202648 = {
    "01": {29, 30},  # 2 naves = 16 camas
    "02": {8, 9},    # 2 naves = 16 camas
    "03": {3, 4},    # 2 naves = 16 camas
}


def inicializar_o_generar_maestro_camas(db: Session = None, forzar: bool = False) -> dict:
    """
    Genera e inicializa en SQLite (WAL) el catálogo granular `maestro_camas_fisicas`
    con jerarquía Bloque -> Nave -> Lado (A/B) -> Cama (8 camas completas por nave: 4 A y 4 B),
    validando nave = (num_cama - 1) // 4 + 1 y asignando semana_baja='S202648' a las 48 camas / 6 naves
    que salen de operación (transición 1,168 -> 1,120 camas).
    """
    from app.models.models import MaestroCamaFisica
    from app.core.database import SessionLocal

    MaestroCamaFisica.__table__.create(bind=engine, checkfirst=True)
    close_db = False
    if db is None:
        db = SessionLocal()
        close_db = True

    try:
        existente = db.query(MaestroCamaFisica).count()
        if existente > 0 and not forzar:
            return {"status": "ok", "total": existente, "generadas": 0}

        if forzar and existente > 0:
            db.query(MaestroCamaFisica).delete()
            db.commit()

        # Consultar áreas reales promedio o puntuales de Siembra Actual si existen en `camas_fisicas`
        registros = []
        for bloque, (nave_ini, nave_fin) in MALLA_BLOQUES_COMERCIALES.items():
            area_std = AREA_ESTANDAR_POR_BLOQUE[bloque]
            naves_baja = NAVES_BAJA_DEFAULT_S202648.get(bloque, set())
            for nave_num in range(nave_ini, nave_fin + 1):
                nave_str = f"{nave_num:02d}"
                sem_baja = "S202648" if nave_num in naves_baja else None
                cama_inicio = (nave_num - 1) * 4 + 1
                for offset in range(4):
                    num_cama = cama_inicio + offset
                    assert (num_cama - 1) // 4 + 1 == nave_num, (
                        f"Nave inválida para cama {num_cama}: esperada {nave_num}"
                    )
                    cama_str = f"{num_cama:03d}"
                    for lado in ("A", "B"):
                        registros.append(
                            MaestroCamaFisica(
                                sede="CH",
                                bloque=bloque,
                                nave=nave_str,
                                lado=lado,
                                cama=cama_str,
                                cama_id=f"{cama_str} {lado}",
                                area_m2=area_std,
                                activa=1,
                                semana_baja=sem_baja,
                            )
                        )

        db.bulk_save_objects(registros)
        db.commit()
        return {"status": "created", "total": len(registros), "generadas": len(registros)}
    finally:
        if close_db:
            db.close()


def obtener_maestro_camas_df(db: Session, bloque: str = None) -> pd.DataFrame:
    """Retorna el maestro granular de camas físicas desde SQLite."""
    from app.models.models import MaestroCamaFisica
    inicializar_o_generar_maestro_camas(db)
    q = db.query(MaestroCamaFisica)
    if bloque and bloque != "Todos":
        q = q.filter(MaestroCamaFisica.bloque == str(bloque).zfill(2))
    rows = q.order_by(
        MaestroCamaFisica.bloque,
        MaestroCamaFisica.nave,
        MaestroCamaFisica.cama,
        MaestroCamaFisica.lado,
    ).all()
    return pd.DataFrame([
        {
            "ID": r.id,
            "Sede": r.sede,
            "Bloque": r.bloque,
            "Nave": r.nave,
            "Lado": r.lado,
            "Cama": r.cama,
            "Cama_ID": r.cama_id,
            "Area_m2": float(r.area_m2),
            "Activa": int(r.activa),
            "Semana_Baja": r.semana_baja or "",
        }
        for r in rows
    ])


def obtener_resumen_maestro_camas(db: Session, semana_corte: str = "S202648") -> dict:
    """Calcula métricas de infraestructura del maestro (1,168 -> 1,120 en S202648) por bloque."""
    df = obtener_maestro_camas_df(db)
    if df.empty:
        return {"total_activas": 0, "bajas_programadas": 0, "post_transicion": 0, "por_bloque": pd.DataFrame()}

    activas = df[df["Activa"] == 1]
    total_activas = int(len(activas))
    bajas = activas[activas["Semana_Baja"] == semana_corte]
    bajas_count = int(len(bajas))
    post_count = int(len(activas[(activas["Semana_Baja"] == "") | (activas["Semana_Baja"] > semana_corte)]))

    res_bloque = (
        activas.groupby("Bloque")
        .agg(
            Naves=("Nave", "nunique"),
            Camas_Activas=("Cama_ID", "count"),
            Camas_Lado_A=("Lado", lambda s: int((s == "A").sum())),
            Camas_Lado_B=("Lado", lambda s: int((s == "B").sum())),
            Bajas_S202648=("Semana_Baja", lambda s: int((s == semana_corte).sum())),
            Area_Estandar_m2=("Area_m2", "mean"),
            Area_Total_m2=("Area_m2", "sum"),
        )
        .reset_index()
    )
    res_bloque["Camas_Post_S202648"] = res_bloque["Camas_Activas"] - res_bloque["Bajas_S202648"]

    return {
        "total_activas": total_activas,
        "bajas_programadas": bajas_count,
        "post_transicion": post_count,
        "por_bloque": res_bloque,
    }


def actualizar_cama_maestro(
    db: Session,
    cama_pk: int,
    area_m2: float = None,
    activa: int = None,
    semana_baja: str = None,
) -> dict:
    """Actualiza una cama puntual en maestro_camas_fisicas."""
    from app.models.models import MaestroCamaFisica
    cama = db.query(MaestroCamaFisica).filter(MaestroCamaFisica.id == int(cama_pk)).first()
    if not cama:
        return {"status": "error", "message": "Cama no encontrada."}
    if area_m2 is not None and float(area_m2) > 0:
        cama.area_m2 = float(area_m2)
    if activa is not None:
        cama.activa = 1 if int(activa) == 1 else 0
    if semana_baja is not None:
        sb = str(semana_baja).strip().upper()
        cama.semana_baja = sb if sb else None
    db.commit()
    return {"status": "success", "cama_id": cama.cama_id, "bloque": cama.bloque}


def marcar_nave_baja_maestro(
    db: Session,
    bloque: str,
    nave: str,
    semana_baja: str = "S202648",
    activa: int = 1,
) -> dict:
    """Marca o desmarca las 8 camas (4 A y 4 B) de una nave para baja programada."""
    from app.models.models import MaestroCamaFisica
    b_norm = str(bloque).zfill(2)
    n_norm = str(nave).zfill(2)
    sb = str(semana_baja).strip().upper() or None
    camas = (
        db.query(MaestroCamaFisica)
        .filter(MaestroCamaFisica.bloque == b_norm, MaestroCamaFisica.nave == n_norm)
        .all()
    )
    for c in camas:
        c.semana_baja = sb
        c.activa = 1 if int(activa) == 1 else 0
    db.commit()
    return {"status": "success", "actualizadas": len(camas), "bloque": b_norm, "nave": n_norm}




