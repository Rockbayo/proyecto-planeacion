import logging
from sqlalchemy.orm import joinedload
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
                "camas_post_transicion": 1128.0,
                "area_post_transicion_m2": 62212.0
            }
        }

def guardar_config_capacidad(cfg: dict, db: Session = None):
    """
    Persiste la configuración de capacidad en SQLite (SedeConfig).
    """
    should_close = False
    try:
        from app.models.config_models import SedeConfig
        from app.core.database import SessionLocal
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
            limpiar_cache_ocupacion()
    except Exception as e:
        if db is not None:
            db.rollback()
        logger.warning(f"Error guardando config_capacidad en SQLite: {e}")
    finally:
        if should_close and db is not None:
            db.close()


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
    CAMAS_COMERCIALES_REDUCIDAS = 1128.0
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
    Mantiene el área bruta física de cada bloque según infraestructura y calcula el área productiva normalizada a 62,212.0 m2 (`AREA_PRODUCTIVA_TOTAL_M2` desde `SedeConfig`)
    para los bloques comerciales (01 a 06), separando el bloque INV como Investigación (2,835.02 m2).
    100% Relacional SQLite SSOT.
    """
    # Asegurar que la tabla exista en la base de datos
    Base.metadata.create_all(bind=db.get_bind(), tables=[CapacidadBloque.__table__])

    # 1. Consulta directa a SQLite: Si la tabla ya cuenta con registros, retorna sin leer archivos planos
    registros_db = db.query(CapacidadBloque).all()
    if registros_db:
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

    # Para sedes nuevas (distintas a CH), derivar e inicializar bloque base desde su propia SedeConfig
    sede_cfg = get_config(db).get_sede()
    sede_cod = str(getattr(sede_cfg, "codigo", "CH") or "CH").strip().upper()
    if sede_cod != "CH":
        camas_s = int(round(float(getattr(sede_cfg, "camas_comerciales_actual", 0) or 0)))
        area_s = float(getattr(sede_cfg, "area_productiva_actual_m2", 0) or 0.0)
        if camas_s <= 0:
            return pd.DataFrame(columns=['bloque', 'naves', 'camas', 'area_bruta_m2', 'area_productiva_m2', 'es_comercial', 'observaciones'])
        cb_init = CapacidadBloque(
            bloque='01',
            naves=max(1, camas_s // 8),
            camas=camas_s,
            area_bruta_m2=area_s,
            area_productiva_m2=area_s,
            es_comercial=True,
            observaciones=f'Capacidad base {sede_cod}',
        )
        db.add(cb_init)
        db.flush()
        return pd.DataFrame([{
            'bloque': cb_init.bloque,
            'naves': cb_init.naves,
            'camas': cb_init.camas,
            'area_bruta_m2': cb_init.area_bruta_m2,
            'area_productiva_m2': cb_init.area_productiva_m2,
            'es_comercial': cb_init.es_comercial,
            'observaciones': cb_init.observaciones,
        }])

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

def semana_corte_siembras_vivas(db: Session, _siembras_vivas=None) -> str:
    """Semana ISO ('YYYYWW') de corte de las SIEMBRAS VIVAS: la última cargada en producción.

    Es la frontera entre lo que ya está en vivas y lo que todavía no: una siembra con semana > este
    corte aún no se ha cargado como viva (aunque su fecha ya haya pasado), así que debe seguir
    ocupando cama por lo clavado. Única fuente para no duplicar; la usa tanto la ocupación como la
    cadena del plano. La comparación 'YYYYWW' por texto es cronológica (año + semana con cero)."""
    if _siembras_vivas is None:
        _siembras_vivas = db.query(Siembra).filter(Siembra.estado == EstadoSiembra.EN_PRODUCCION).all()
    return max([isocalendar_to_string(s.fecha_siembra) for s in _siembras_vivas] or ['202641'])


def calcular_ocupacion_semanal_52w(db: Session, start_date: date = None, excluir_semana_enraizamiento=None, reemplazo_siembra=None, excluir_todo_pedido=False) -> tuple:
    """
    Calcula la curva dinámica de ocupación semana a semana para las 52 semanas.
    Cruza el pedido real de material vegetal (SQLite pedidos_consolidados) contra la capacidad física
    de 1,168 camas comerciales (1,128 post-S202648 incl. Bloque 07; 1,120 en Bloques 01–06).
    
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

    # 2. Asegurar configuración de sede antes de consultar ORM (evita expiración si get_config hace seed/commit)
    _cfg_sede = get_config(db)

    # Rastrear permanencia en cama del inventario vivo
    siembras_vivas = db.query(Siembra).options(joinedload(Siembra.variedad), joinedload(Siembra.ubicacion)).filter(Siembra.estado == EstadoSiembra.EN_PRODUCCION).all()
    sem_corte_bd = semana_corte_siembras_vivas(db, _siembras_vivas=siembras_vivas)
    ocupacion_matrix = {
        s: {
            'camas_vivas': 0,
            'camas_pedido_original': 0.0,
            'camas_pedido_ajustado': 0.0,
            'siembra_camas': 0.0,
            'camas_frenadas': 0.0,
            'por_bloque_vivas': {b: 0.0 for b in ['01', '02', '03', '04', '05', '06', '07', 'INV']}
        } for s in semanas_lista
    }

    # Tracking de camas físicas únicas por semana para el inventario vivo
    camas_vivas_por_sem = {s: set() for s in semanas_lista}
    camas_vivas_por_sem_por_bloque = {s: {b: set() for b in ['01', '02', '03', '04', '05', '06', '07', 'INV']} for s in semanas_lista}

    def normalizar_bloque(b_val):
        if b_val is None:
            return '01'
        s = str(b_val).strip()
        if s.endswith('.0'):
            s = s[:-2]
        if len(s) == 1 and s.isdigit():
            return f"0{s}"
        s_upper = s.upper()
        if s_upper in ['INV', '01', '02', '03', '04', '05', '06', '07']:
            return s_upper
        return '01'

    from app.models.models import Variedad
    from app.services.forecast_service import calcular_curvas_dinamicas
    from app.services.capacidad_finita_service import (
        DIAS_PREPARACION_CAMA,
        obtener_duracion_corte_real,
        semanas_ocupadas_por_ciclo,
    )

    try:
        curvas_dyn = calcular_curvas_dinamicas(db=db) or {}
    except Exception:
        curvas_dyn = {}
    curvas_dyn_lower = {str(k).strip().lower(): v for k, v in curvas_dyn.items()}
    var_map = {str(v.nombre).strip().lower(): v for v in db.query(Variedad).all() if v.nombre}
    _cfg_sede = get_config(db)
    _especies_cfg = _cfg_sede.especies or {}
    _s_cfg = _cfg_sede.get_sede()
    _s_corte = int(getattr(_s_cfg, "semana_corte_reduccion", SEMANA_CORTE_REDUCCION_AREA) or SEMANA_CORTE_REDUCCION_AREA)
    _s_cam_act = float(getattr(_s_cfg, "camas_comerciales_actual", CAMAS_COMERCIALES_TOTALES) or CAMAS_COMERCIALES_TOTALES)
    _s_cam_red = float(getattr(_s_cfg, "camas_comerciales_reducida", _s_cam_act) or _s_cam_act)
    _s_area_act = float(getattr(_s_cfg, "area_productiva_actual_m2", AREA_PRODUCTIVA_ACTUAL_M2) or AREA_PRODUCTIVA_ACTUAL_M2)
    _s_area_red = float(getattr(_s_cfg, "area_productiva_reducida_m2", _s_area_act) or _s_area_act)

    _eventos_cap = []
    try:
        from app.models.config_models import EventoCapacidadSede
        _sede_cod_ev = str(getattr(_s_cfg, "codigo", "CH") or "CH").strip().upper()
        _eventos_cap = (
            db.query(EventoCapacidadSede)
            .filter(EventoCapacidadSede.activo == True, EventoCapacidadSede.sede_codigo == _sede_cod_ev)
            .order_by(EventoCapacidadSede.semana_inicio.asc(), EventoCapacidadSede.id.asc())
            .all()
        )
    except Exception:
        _eventos_cap = []

    # PERF-ENR-01: es función PURA de sem_int_val (cierra sobre bases y eventos fijos del cálculo) pero se
    # llama cientos de miles de veces para ~52 semanas distintas. Se memoiza por semana; el resultado solo
    # se lee (tupla), nunca se muta. Mismos valores, una sola evaluación por semana.
    _cap_ef_memo: dict = {}

    def _capacidad_efectiva_semana(sem_int_val: int) -> tuple:
        _c = _cap_ef_memo.get(sem_int_val)
        if _c is not None:
            return _c
        if sem_int_val < _s_corte or abs(_s_cam_act - _s_cam_red) < 0.5:
            cam_w = _s_cam_act
            area_w = _s_area_act
            base_lbl = "Base Actual"
        else:
            cam_w = _s_cam_red
            area_w = _s_area_red
            base_lbl = "Base Operativa"

        n_ev = 0
        for ev in _eventos_cap:
            if int(ev.semana_inicio or 0) <= sem_int_val:
                signo = 1.0 if str(ev.tipo_evento or "").strip().lower() == "alta" else -1.0
                cam_w += signo * abs(float(ev.delta_camas or 0.0))
                area_w += signo * abs(float(ev.delta_area_m2 or 0.0))
                n_ev += 1

        cam_w = max(1.0, cam_w)
        area_w = max(1.0, area_w)
        if n_ev > 0:
            base_lbl = f"{base_lbl} + {n_ev} ev."
        res = (area_w, cam_w, f"{base_lbl} ({int(round(area_w)):,} m² - {int(round(cam_w)):,} camas)")
        _cap_ef_memo[sem_int_val] = res
        return res

    def _dias_prep_flor(flor_nombre) -> int:
        esp = _especies_cfg.get(str(flor_nombre)) if flor_nombre else None
        if esp is not None and str(getattr(esp, "tipo_ciclo", "ciclo_corto") or "").strip().lower() == "perenne":
            return 0
        val = getattr(esp, "dias_preparacion_cama", None) if esp is not None else None
        return int(val) if val is not None else DIAS_PREPARACION_CAMA

    def _es_flor_perenne(flor_nombre) -> bool:
        esp = _especies_cfg.get(str(flor_nombre)) if flor_nombre else None
        return str(getattr(esp, "tipo_ciclo", "ciclo_corto") or "ciclo_corto").strip().lower() == "perenne"

    for siembra in siembras_vivas:
        if isocalendar_to_string(siembra.fecha_siembra) > sem_corte_bd:
            continue
        var = siembra.variedad
        ubi = siembra.ubicacion
        v_key = str(var.nombre).strip().lower() if (var and var.nombre) else ""
        v_dyn = curvas_dyn_lower.get(v_key)
        dia_ini = int((v_dyn or {}).get("dia_inicio") or (var.dia_inicio if (var and var.dia_inicio and var.dia_inicio > 0) else 70))
        dur_corte = obtener_duracion_corte_real(v_dyn, var)

        b_norm = normalizar_bloque(ubi.bloque if ubi else None)
        bed_id = (b_norm, ubi.nave if ubi else 0, ubi.lado if ubi else '', ubi.cama if ubi else 0)

        # Marcar semanas ocupadas según ciclo real de variedad + días de preparación por especie (perennes: ocupación continua)
        flor_s = getattr(var, "flor", None)
        if _es_flor_perenne(flor_s):
            sem_s_str = isocalendar_to_string(siembra.fecha_siembra)
            f_fin_s = getattr(siembra, "fecha_fin_cosecha", None)
            sem_fin_str = isocalendar_to_string(f_fin_s) if f_fin_s else None
            sems_occ = [
                s_w for s_w in semanas_lista
                if s_w >= sem_s_str and (sem_fin_str is None or s_w <= sem_fin_str)
            ]
        else:
            dias_prep_s = _dias_prep_flor(flor_s)
            sems_occ = list(semanas_ocupadas_por_ciclo(siembra.fecha_siembra, dia_ini, dur_corte, dias_prep_s))
        sem_hoy = isocalendar_to_string(start_date)
        if sem_hoy in ocupacion_matrix and sem_hoy not in sems_occ:
            # Mientras siga EN_PRODUCCION (sin arranque registrado), ocupa cama física en la semana actual
            sems_occ.append(sem_hoy)
        for sem_str in sems_occ:
            if sem_str in ocupacion_matrix:
                if b_norm != 'INV':
                    camas_vivas_por_sem[sem_str].add(bed_id)
                camas_vivas_por_sem_por_bloque[sem_str][b_norm].add(bed_id)

    for s in semanas_lista:
        ocupacion_matrix[s]['camas_vivas'] = min(int(round(_s_cam_act)), len(camas_vivas_por_sem[s]))
        for b in ['01', '02', '03', '04', '05', '06', '07', 'INV']:
            cap_b = CAPACIDAD_BLOQUES.get(b, 8.0 if b == '07' else 240.0)
            ocupacion_matrix[s]['por_bloque_vivas'][b] = min(cap_b, float(len(camas_vivas_por_sem_por_bloque[s][b])))

    # 3. Cruzar con el Plan Detallado Aprobado (SQLite plan_aprobado_detallado por semana y variedad).
    # Se trae también semana_enraizamiento para poder excluir por la SEMANA DE ENRAIZAMIENTO que se
    # está planificando (su pedido propio), sin borrar pedidos de otras semanas que compartan la
    # misma semana de siembra.
    siembras_var_sem = []
    _excl_enraiz = {str(x).strip().replace("S", "") for x in (excluir_semana_enraizamiento or [])}
    if not excluir_todo_pedido:
        try:
            from sqlalchemy import text
            rows_det = db.execute(text(
                "SELECT semana_siembra, variedad, semana_enraizamiento, camas FROM plan_aprobado_detallado"
            )).fetchall()
            if rows_det:
                _agg_sv = {}
                for r in rows_det:
                    _sie = str(r[0] or "").strip()
                    _var = str(r[1] or "")
                    _enr = str(r[2] or "").strip().replace("S", "")
                    _cam = float(r[3] or 0.0)
                    if _excl_enraiz and _enr in _excl_enraiz:
                        continue  # pedido propio de una semana de enraizamiento planificada: se excluye
                    _agg_sv[(_sie, _var)] = _agg_sv.get((_sie, _var), 0.0) + _cam
                siembras_var_sem = [(k[0], k[1], v) for k, v in _agg_sv.items()]
        except Exception as exc_det_occ:
            logger.warning(f"Aviso consultando plan_aprobado_detallado en ocupacion_52w: {exc_det_occ}")
    # excluir_todo_pedido=True: no se cuenta NINGÚN pedido del plan (prioridad cronológica). La
    # ocupación queda = camas vivas + reemplazo_siembra (clavado real + programa de la cadena); los
    # pedidos posteriores a la semana planificada no bloquean (se informan aparte, no recortan).

    if not siembras_var_sem and not excluir_todo_pedido:
        from app.services.mva_service import generar_plan_mva
        try:
            df_mrp = generar_plan_mva(filepath=None, week_is="Pedido", db=db)
            if not df_mrp.empty and 'Semana_Siembra' in df_mrp.columns:
                def _dens_fila(r_m) -> float:
                    fl_m = str(r_m.get('Flor') or '').strip()
                    esp_m = _especies_cfg.get(fl_m)
                    d_m = float(getattr(esp_m, "densidad_estandar", 5200.0) or 5200.0) if esp_m is not None else 5200.0
                    return d_m if d_m > 0 else 5200.0

                if 'Flor' in df_mrp.columns:
                    dens_series = df_mrp.apply(_dens_fila, axis=1)
                else:
                    first_esp = next(iter(_especies_cfg.values()), None)
                    d_def = float(getattr(first_esp, "densidad_estandar", 5200.0) or 5200.0) if first_esp is not None else 5200.0
                    dens_series = d_def if d_def > 0 else 5200.0
                df_mrp['Camas_Req'] = df_mrp['Esquejes_Para_Siembra (Final)'] / dens_series
                col_v = 'Variedad' if 'Variedad' in df_mrp.columns else None
                if col_v:
                    g = df_mrp.groupby(['Semana_Siembra', col_v])['Camas_Req'].sum().reset_index()
                    siembras_var_sem = [(str(r['Semana_Siembra']), str(r[col_v] or ""), float(r['Camas_Req'])) for _, r in g.iterrows()]
                else:
                    g = df_mrp.groupby('Semana_Siembra')['Camas_Req'].sum().reset_index()
                    siembras_var_sem = [(str(r['Semana_Siembra']), "", float(r['Camas_Req'])) for _, r in g.iterrows()]
        except Exception:
            pass

    # #3 (cadena): sustituir el PEDIDO por el PROGRAMA supuesto (o por lo realmente clavado en semanas
    # ejecutadas) en las semanas de siembra de la cadena. El pedido de esas semanas ya se excluyó por
    # semana de enraizamiento (arriba); aquí se reinyectan sus camas reales por semana de siembra.
    if reemplazo_siembra:
        for _rs in reemplazo_siembra:
            try:
                _s = str(_rs[0]).strip().replace("S", "")
                _v = str(_rs[1] or "").strip()
                _c = float(_rs[2] or 0.0)
                if _s and _c > 0:
                    siembras_var_sem.append((_s, _v, _c))
            except Exception:
                continue

    if siembras_var_sem:
        for s_str, var_name, camas_req in sorted(siembras_var_sem, key=lambda x: (x[0], x[1])):
            if s_str <= sem_corte_bd or len(s_str) < 6:
                if s_str in ocupacion_matrix:
                    ocupacion_matrix[s_str]['siembra_camas'] += camas_req
                continue

            try:
                y = int(s_str[:4])
                w = int(s_str[4:])
                dt_s = date.fromisocalendar(y, w, 1)

                v_key = var_name.strip().lower()
                v_dyn = curvas_dyn_lower.get(v_key)
                var_obj = var_map.get(v_key)
                dia_ini = int((v_dyn or {}).get("dia_inicio") or (var_obj.dia_inicio if (var_obj and var_obj.dia_inicio and var_obj.dia_inicio > 0) else 70))
                dur_corte = obtener_duracion_corte_real(v_dyn, var_obj)

                flor_p = getattr(var_obj, "flor", None)
                if _es_flor_perenne(flor_p):
                    footprint_weeks = [s_occ for s_occ in semanas_lista if s_occ >= s_str]
                else:
                    dias_prep_p = _dias_prep_flor(flor_p)
                    footprint_weeks = [
                        s_occ for s_occ in semanas_ocupadas_por_ciclo(dt_s, dia_ini, dur_corte, dias_prep_p)
                        if s_occ in ocupacion_matrix
                    ]
                for s_occ in footprint_weeks:
                    ocupacion_matrix[s_occ]['camas_pedido_original'] += camas_req

                # Freno Físico de Enraizamiento/Siembra: nunca sembrar más camas que las libres reales del ciclo
                if footprint_weeks:
                    cap_disp = min(
                        max(
                            0.0,
                            _capacidad_efectiva_semana(int(s_occ) if str(s_occ).isdigit() else 202640)[1]
                            - (ocupacion_matrix[s_occ]['camas_vivas'] + ocupacion_matrix[s_occ]['camas_pedido_ajustado'])
                        )
                        for s_occ in footprint_weeks
                    )
                    camas_ejec = min(float(camas_req), cap_disp)
                    camas_fren = max(0.0, float(camas_req) - camas_ejec)
                    for s_occ in footprint_weeks:
                        ocupacion_matrix[s_occ]['camas_pedido_ajustado'] += camas_ejec

                    # Regla Cuarto Frío (+1 semana máximo): reubicar excedente frenado a W+1 si hay cupo físico
                    if camas_fren > 0.01:
                        dt_next = dt_s + timedelta(days=7)
                        s_next = isocalendar_to_string(dt_next)
                        if _es_flor_perenne(flor_p):
                            footprint_next = [s_occ for s_occ in semanas_lista if s_occ >= s_next]
                        else:
                            footprint_next = [
                                s_occ for s_occ in semanas_ocupadas_por_ciclo(dt_next, dia_ini, dur_corte, dias_prep_p)
                                if s_occ in ocupacion_matrix
                            ]
                        if footprint_next:
                            cap_disp_next = min(
                                max(
                                    0.0,
                                    _capacidad_efectiva_semana(int(s_occ) if str(s_occ).isdigit() else 202640)[1]
                                    - (ocupacion_matrix[s_occ]['camas_vivas'] + ocupacion_matrix[s_occ]['camas_pedido_ajustado'])
                                )
                                for s_occ in footprint_next
                            )
                            camas_reub = min(camas_fren, cap_disp_next)
                            if camas_reub > 0.01:
                                for s_occ in footprint_next:
                                    ocupacion_matrix[s_occ]['camas_pedido_ajustado'] += camas_reub
                                if s_next in ocupacion_matrix:
                                    ocupacion_matrix[s_next]['siembra_camas'] += camas_reub
                                camas_fren = max(0.0, camas_fren - camas_reub)
                else:
                    camas_ejec = float(camas_req)
                    camas_fren = 0.0

                if s_str in ocupacion_matrix:
                    ocupacion_matrix[s_str]['siembra_camas'] += camas_ejec
                    ocupacion_matrix[s_str]['camas_frenadas'] += camas_fren
            except Exception:
                pass

    # 4. Formatear resultados finales
    res_semanal = []
    bloques_detalle = []

    try:
        from app.services.corte_service import cargar_config_temporadas
        saved_seasons_cache = cargar_config_temporadas(db=db)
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

        area_cap_sem, camas_cap_sem, regimen_area = _capacidad_efectiva_semana(sem_int)

        m2_cama_sem = (area_cap_sem / camas_cap_sem) if camas_cap_sem > 0 else 0.0

        # Métricas del Plan Original
        pct_orig = round((camas_tot_orig / _s_cam_act) * 100.0, 1) if _s_cam_act > 0 else 0.0

        # Métricas del Plan Ajustado al régimen vigente de la semana (sin ocultar sobrecupo)
        c_adj_real = round(camas_tot_adj, 1)
        pct_adj = round((c_adj_real / camas_cap_sem) * 100.0, 1)
        libres_adj = max(0.0, round(camas_cap_sem - c_adj_real, 1))

        area_occ_adj = round(c_adj_real * m2_cama_sem, 1)
        area_lib_adj = round(max(0.0, area_cap_sem - area_occ_adj), 1)

        # Diagnóstico de estado alineado 100% con pct_adj
        if pct_adj > 100.0:
            estado = "🔴 PICO DE CAPACIDAD (>100%)"
        elif pct_adj >= 95.0:
            estado = "🟠 ALTA DEMANDA (95%-100%)"
        elif pct_adj >= 85.0:
            estado = "🟢 ÓPTIMO SOSTENIDO (85%-95%)"
        else:
            estado = "🟡 VALLE / SUBOCUPADO"

        dif_camas = round(max(0.0, camas_tot_orig - min(camas_cap_sem, c_adj_real)), 1)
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
            "Camas_Frenadas": round(float(info.get('camas_frenadas', 0.0)), 1),
            "Esquejes_Siembra": int(round(s_camas * 5200)),
            "Camas_Inventario_Vivo": round(float(c_vivas), 1),
            "Camas_Siembras_Futuras": round(float(c_ped_adj), 1),
            "Camas_Ocupadas": c_adj_real,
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


def limpiar_cache_ocupacion() -> None:
    """Invalida el caché en memoria de disponibilidad semanal de camas."""
    global _CACHE_OCUPACION_DICT
    _CACHE_OCUPACION_DICT = {}

def consultar_camas_disponibles_campo(semana_siembra: str, db: Session = None, refrescar_cache: bool = False) -> dict:
    """
    Retorna la disponibilidad física de camas en campo para una semana de siembra específica.
    Permite validar si hay espacio libre para siembras adicionales o absorción de excedentes
    respetando el techo máximo de 1,128 camas comerciales post-reducción (S202648, incl. Bloque 07) o 1,168 pre-reducción.
    """
    from app.core.database import db_sede_key, SessionLocal
    sem_str = str(semana_siembra).strip().replace("S", "")
    sem_int = int(sem_str) if sem_str.isdigit() else 202640

    close_db = False
    if db is None:
        db = SessionLocal()
        close_db = True
    _s_cfg = get_config(db).get_sede()
    _s_corte = int(getattr(_s_cfg, "semana_corte_reduccion", SEMANA_CORTE_REDUCCION_AREA) or SEMANA_CORTE_REDUCCION_AREA)
    _s_cam_act = float(getattr(_s_cfg, "camas_comerciales_actual", CAMAS_COMERCIALES_TOTALES) or CAMAS_COMERCIALES_TOTALES)
    _s_cam_red = float(getattr(_s_cfg, "camas_comerciales_reducida", _s_cam_act) or _s_cam_act)
    techo_camas = _s_cam_red if sem_int >= _s_corte else _s_cam_act

    sede_key = db_sede_key(db)
    sede_cache = _CACHE_OCUPACION_DICT.get(sede_key)

    if refrescar_cache or not sede_cache:
        try:
            df_sem, _ = calcular_ocupacion_semanal_52w(db)
            if not df_sem.empty:
                sede_cache = {
                    str(r['Semana']).strip(): {
                        'camas_ocupadas': float(r['Camas_Ocupadas']),
                        'camas_libres': float(r['Camas_Libres']),
                        'ocupacion_pct': float(r['Ocupacion_%']),
                        'capacidad_techo': float(_s_cam_red if (int(str(r['Semana'])) if str(r['Semana']).isdigit() else 202640) >= _s_corte else _s_cam_act)
                    }
                    for _, r in df_sem.iterrows()
                }
                _CACHE_OCUPACION_DICT[sede_key] = sede_cache
            else:
                sede_cache = {}
        except Exception as e:
            logger.error(f"Error consultando ocupación de campo: {e}")
            sede_cache = {}
    if close_db and db:
        db.close()

    info = (sede_cache or {}).get(sem_str)
    if info:
        # Usar la capacidad EFECTIVA de la semana (la de calcular_ocupacion_semanal_52w, que aplica
        # los eventos_capacidad_sede), no el techo de config. Así las tres funciones de camas
        # coinciden y no aparecen camas libres falsas tras una baja/alta de capacidad.
        c_ocup = info['camas_ocupadas']
        c_lib = max(0.0, round(float(info['camas_libres']), 1))
        pct = float(info['ocupacion_pct'])
        techo_efectivo = round(c_ocup * 100.0 / pct, 1) if pct > 0 else round(c_ocup + c_lib, 1)
    else:
        c_ocup = 0.0
        c_lib = float(techo_camas)
        pct = 0.0
        techo_efectivo = float(techo_camas)

    return {
        "semana": sem_str,
        "capacidad_techo": float(techo_efectivo),
        "camas_ocupadas": float(c_ocup),
        "camas_libres": float(c_lib),
        "porcentaje_ocupacion": float(pct),
        "hay_espacio_disponible": bool(c_lib >= 0.5),
        "es_pico_saturado": bool(pct >= 99.0 or c_lib < 0.5)
    }




def consultar_camas_libres_netas(semanas_enraizamiento_planificadas, db: Session = None, reemplazo_siembra=None, excluir_todo_pedido=False) -> dict:
    """
    #3 (SOP-LOGIC-07a): disponibilidad NETA de camas por semana, recalculando la ocupación SIN el
    pedido propio de las SEMANAS DE ENRAIZAMIENTO que se están planificando (la propia y, en la
    cadena, las intermedias), y reinyectando por `reemplazo_siembra` lo que realmente ocuparán esas
    semanas (programa supuesto, o lo clavado real en semanas ejecutadas).

    Se excluye por semana de enraizamiento, no de siembra, para no borrar pedidos de OTRAS semanas
    de enraizamiento que compartan la misma semana de siembra (p. ej. el adelanto ±1 que cae en una
    siembra de una semana ya ejecutada).

    Devuelve {semana_YYYYWW: camas_libres_netas} para TODAS las semanas calculadas. No usa ni
    escribe el caché de disponibilidad (`_CACHE_OCUPACION_DICT`), que refleja el escenario CON el
    pedido propio.
    """
    from app.core.database import SessionLocal
    close_db = False
    if db is None:
        db = SessionLocal()
        close_db = True
    _s_cfg = get_config(db).get_sede()
    _s_corte = int(getattr(_s_cfg, "semana_corte_reduccion", SEMANA_CORTE_REDUCCION_AREA) or SEMANA_CORTE_REDUCCION_AREA)
    _s_cam_act = float(getattr(_s_cfg, "camas_comerciales_actual", CAMAS_COMERCIALES_TOTALES) or CAMAS_COMERCIALES_TOTALES)
    _s_cam_red = float(getattr(_s_cfg, "camas_comerciales_reducida", _s_cam_act) or _s_cam_act)

    excl = {str(x).strip().replace("S", "") for x in (semanas_enraizamiento_planificadas or [])}
    netas = {}
    try:
        df_sem, _ = calcular_ocupacion_semanal_52w(db, excluir_semana_enraizamiento=excl, reemplazo_siembra=reemplazo_siembra, excluir_todo_pedido=excluir_todo_pedido)
        if not df_sem.empty:
            for _, r in df_sem.iterrows():
                sem = str(r['Semana']).strip()
                # 'Camas_Libres' ya usa el techo efectivo de la semana (_capacidad_efectiva_semana,
                # que SÍ aplica los eventos de capacidad), así que respeta bajas/altas por semana. No
                # recalcular con camas_comerciales_actual/reducida, que ignora los eventos.
                netas[sem] = float(r['Camas_Libres'])
    except Exception as e:
        logger.error(f"Error consultando camas libres netas: {e}")
    finally:
        if close_db and db:
            db.close()
    return netas


def obtener_dimensiones_camas_bloques(db: Session = None, base_area: str = "productiva", densidad_pl_m2: float = 87.1, pct_buffer: float = 5.0) -> dict:
    """
    Retorna el dimensionamiento físico de camas para cada bloque comercial (01 a 06),
    el promedio ponderado de la finca y el estándar de 5,200.
    
    base_area: 'productiva' (normalizada a 62,212.0 m2 / `AREA_PRODUCTIVA_TOTAL_M2` desde `SedeConfig`) o 'bruta' (planos físicos)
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

def resolver_bloque_tentativo(
    sem_siembra: str,
    df_bloques_52w: pd.DataFrame = None,
    modo_bloque: str = "AUTO",
    dict_dimensiones: dict = None,
    camas_asignadas_por_bloque: dict = None,
    camas_lote: float = 0.0,
) -> tuple:
    """
    Resuelve el bloque comercial de destino y sus parámetros de dimensionamiento.
    
    modo_bloque:
    - 'AUTO': Determina el bloque con mayor disponibilidad real de camas libres en sem_siembra
              (descontando lotes ya asignados en la misma corrida cuando se pasa camas_asignadas_por_bloque)
    - 'FINCA': Promedio ponderado de la finca
    - 'STD_5200': Estándar anterior fijo de 5,200
    - '01', '02', '03', '04', '05', '06': Bloque específico
    
    Retorna: (codigo_bloque, info_dict)
    """
    if dict_dimensiones is None:
        dict_dimensiones = obtener_dimensiones_camas_bloques()

    if modo_bloque in dict_dimensiones and modo_bloque != "AUTO":
        return modo_bloque, dict_dimensiones[modo_bloque]

    # Modo AUTO: buscar bloque con mayor cantidad de camas libres reales en esa semana
    if modo_bloque == "AUTO" and df_bloques_52w is not None and not df_bloques_52w.empty:
        sem_clean = str(sem_siembra).replace("S", "").strip()
        df_sem = df_bloques_52w[
            (df_bloques_52w['Semana'].astype(str) == sem_clean) & (df_bloques_52w['Bloque'] != 'INV')
        ].copy()
        if not df_sem.empty:
            if 'Camas_Libres' in df_sem.columns:
                df_sem['_libres'] = pd.to_numeric(df_sem['Camas_Libres'], errors='coerce').fillna(0.0)
            elif 'Capacidad_Camas' in df_sem.columns and 'Camas_Ocupadas' in df_sem.columns:
                df_sem['_libres'] = (
                    pd.to_numeric(df_sem['Capacidad_Camas'], errors='coerce').fillna(0.0)
                    - pd.to_numeric(df_sem['Camas_Ocupadas'], errors='coerce').fillna(0.0)
                )
            else:
                df_sem['_libres'] = -pd.to_numeric(df_sem['Camas_Ocupadas'], errors='coerce').fillna(0.0)

            if camas_asignadas_por_bloque is not None:
                df_sem['_libres'] = df_sem.apply(
                    lambda r: float(r['_libres']) - float(camas_asignadas_por_bloque.get((sem_clean, str(r['Bloque']).strip()), 0.0)),
                    axis=1,
                )

            df_sem_sorted = df_sem.sort_values(by='_libres', ascending=False)
            best_b = str(df_sem_sorted.iloc[0]['Bloque']).strip()
            if camas_asignadas_por_bloque is not None and camas_lote > 0:
                camas_asignadas_por_bloque[(sem_clean, best_b)] = (
                    float(camas_asignadas_por_bloque.get((sem_clean, best_b), 0.0)) + float(camas_lote)
                )
            if best_b in dict_dimensiones:
                return best_b, dict_dimensiones[best_b]

    # Fallback a promedio ponderado de finca
    return "FINCA", dict_dimensiones.get("FINCA", dict_dimensiones.get("01"))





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

# Estimación promedio provisional de bloques 01-06 pendiente de planos reales de Bloque 07
AREA_BLOQUE_07_PROVISIONAL = round(sum(AREA_ESTANDAR_POR_BLOQUE.values()) / len(AREA_ESTANDAR_POR_BLOQUE), 3)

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
    que salen de operación (transición 1,168 -> 1,120 en Bloques 01–06 / 1,128 incl. Bloque 07).
    """
    from app.models.models import MaestroCamaFisica
    from app.core.database import SessionLocal

    close_db = False
    if db is None:
        db = SessionLocal()
        close_db = True
    MaestroCamaFisica.__table__.create(bind=db.get_bind(), checkfirst=True)

    try:
        existente = db.query(MaestroCamaFisica).count()
        if existente > 0 and not forzar:
            return {"status": "ok", "total": existente, "generadas": 0}

        if forzar and existente > 0:
            db.query(MaestroCamaFisica).delete()
            db.commit()

        sede_cfg = get_config(db).get_sede()
        sede_cod = str(getattr(sede_cfg, "codigo", "CH") or "CH").strip().upper()
        if sede_cod != "CH":
            camas_tot = int(round(float(getattr(sede_cfg, "camas_comerciales_actual", 0) or 0)))
            area_tot = float(getattr(sede_cfg, "area_productiva_actual_m2", 0) or 0.0)
            area_cama = round(area_tot / camas_tot, 3) if (camas_tot > 0 and area_tot > 0) else 36.0
            registros = []
            for idx in range(camas_tot):
                nave_num = (idx // 8) + 1
                pos = idx % 8
                lado = "A" if pos < 4 else "B"
                cama_num = pos + 1
                cama_str = f"{cama_num:02d}"
                nave_str = f"{nave_num:02d}"
                registros.append(MaestroCamaFisica(
                    sede=sede_cod,
                    bloque="01",
                    nave=nave_str,
                    lado=lado,
                    cama=cama_str,
                    cama_id=f"01-{nave_str}-{lado}-{cama_str}",
                    area_m2=area_cama,
                    activa=True,
                    semana_baja=None,
                ))
            if registros:
                db.bulk_save_objects(registros)
                db.commit()
            return {"status": "ok", "total": len(registros), "generadas": len(registros)}

        # Consultar áreas reales promedio o puntuales de siembra activa si existen en `camas_fisicas`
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
            "Area_m2": AREA_BLOQUE_07_PROVISIONAL if (str(r.bloque) == "07" and float(r.area_m2 or 0.0) <= 0.0) else float(r.area_m2),
            "Activa": int(r.activa),
            "Semana_Baja": r.semana_baja or "",
        }
        for r in rows
    ])


def obtener_resumen_maestro_camas(db: Session, semana_corte: str = "S202648") -> dict:
    """Calcula métricas de infraestructura del maestro (1,168 -> 1,120 en B01–06 / 1,128 con B07 en S202648) por bloque."""
    df = obtener_maestro_camas_df(db)
    if df.empty:
        return {
            "total_activas": 0,
            "bajas_programadas": 0,
            "bajas_ejecutadas": 0,
            "bajas_pendientes_por_ciclo": 0,
            "post_transicion": 0,
            "por_bloque": pd.DataFrame(),
        }

    activas = df[df["Activa"] == 1]
    total_activas = int(len(activas))
    # Bajas programadas en la semana de corte: TODAS las camas con esa semana_baja, activas o no.
    #  - bajas_ejecutadas: ya inactivas (capacidad ya retirada).
    #  - bajas_pendientes_por_ciclo: sembradas antes de la baja; siguen activas hasta erradicarlas al
    #    terminar su ciclo. NO cuentan como capacidad disponible para siembras nuevas (post_transicion),
    #    pero existen físicamente (no se marcan inactivas).
    bajas_todas = df[df["Semana_Baja"] == semana_corte]
    bajas_count = int(len(bajas_todas))
    bajas_ejecutadas = int(len(bajas_todas[bajas_todas["Activa"] == 0]))
    bajas_pendientes = int(len(bajas_todas[bajas_todas["Activa"] == 1]))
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
        "bajas_ejecutadas": bajas_ejecutadas,
        "bajas_pendientes_por_ciclo": bajas_pendientes,
        "post_transicion": post_count,
        "por_bloque": res_bloque,
    }


def _norm_num_str(val: object) -> str:
    s = str(val or "").strip()
    if not s:
        return ""
    try:
        return str(int(float(s)))
    except Exception:
        return s.lstrip("0") or "0"


def _contar_siembras_activas_fisicas(
    db: Session,
    bloque: str,
    nave: str = None,
    lado: str = None,
    cama: str = None,
) -> int:
    """Cuenta siembras activas EN_PRODUCCION en un bloque/nave/cama física normalizando formatos ('1.0' vs '001')."""
    from app.models.models import EstadoSiembra, Siembra, Ubicacion

    b_norm = str(bloque or "").strip().zfill(2)
    n_norm = _norm_num_str(nave) if nave is not None else ""
    c_norm = _norm_num_str(cama) if cama is not None else ""
    l_norm = str(lado or "").strip().upper()
    rows = (
        db.query(Ubicacion.bloque, Ubicacion.nave, Ubicacion.lado, Ubicacion.cama)
        .join(Siembra, Siembra.ubicacion_id == Ubicacion.id)
        .filter(Siembra.estado == EstadoSiembra.EN_PRODUCCION)
        .all()
    )
    cnt = 0
    for ub, un, ul, uc in rows:
        if str(ub or "").strip().zfill(2) != b_norm:
            continue
        if n_norm and _norm_num_str(un) != n_norm:
            continue
        if l_norm and str(ul or "").strip().upper() != l_norm:
            continue
        if c_norm and _norm_num_str(uc) != c_norm:
            continue
        cnt += 1
    return cnt


def actualizar_cama_maestro(
    db: Session,
    cama_pk: int | str = None,
    area_m2: float = None,
    activa: int = None,
    semana_baja: str = None,
    cama_id: str = None,
) -> dict:
    """Actualiza una cama puntual en maestro_camas_fisicas (por id numérico o cama_id)."""
    from app.models.models import MaestroCamaFisica
    ref = cama_pk if cama_pk is not None else cama_id
    cama = None
    if ref is not None:
        ref_str = str(ref).strip()
        if ref_str.isdigit():
            cama = db.query(MaestroCamaFisica).filter(MaestroCamaFisica.id == int(ref_str)).first()
        if cama is None:
            cama = db.query(MaestroCamaFisica).filter(MaestroCamaFisica.cama_id == ref_str).first()
    if not cama:
        return {"status": "error", "message": "Cama no encontrada."}
    if activa is not None and int(activa) == 0:
        act_cnt = _contar_siembras_activas_fisicas(db, cama.bloque, nave=cama.nave, lado=cama.lado, cama=cama.cama)
        if act_cnt > 0:
            return {
                "status": "error",
                "message": f"No se puede dar de baja la cama {cama.cama_id} (Bloque {cama.bloque}) porque tiene {act_cnt} siembra(s) activa(s) en producción.",
            }
    if area_m2 is not None and float(area_m2) > 0:
        cama.area_m2 = float(area_m2)
    if activa is not None:
        cama.activa = 1 if int(activa) == 1 else 0
    if semana_baja is not None:
        sb = str(semana_baja).strip().upper()
        cama.semana_baja = sb if sb else None
    db.commit()
    limpiar_cache_ocupacion()
    try:
        from app.core.cache_manager import invalidate_all_sop_caches
        invalidate_all_sop_caches()
    except Exception as exc_c_ma:
        logger.warning(f"No se pudo invalidar caché tras actualizar_cama_maestro: {exc_c_ma}")
    return {"status": "success", "cama_id": cama.cama_id, "bloque": cama.bloque}


def marcar_nave_baja_maestro(
    db: Session,
    bloque: str,
    nave: str,
    semana_baja: str = None,
    activa: int = 1,
) -> dict:
    """Marca o desmarca las 8 camas (4 A y 4 B) de una nave para baja programada."""
    from app.models.models import MaestroCamaFisica
    b_norm = str(bloque).zfill(2)
    n_norm = str(nave).zfill(2)
    if int(activa) == 0:
        act_cnt = _contar_siembras_activas_fisicas(db, b_norm, nave=n_norm)
        if act_cnt > 0:
            return {
                "status": "error",
                "message": f"No se puede dar de baja la Nave {n_norm} del Bloque {b_norm} porque tiene {act_cnt} siembra(s) activa(s) en producción.",
            }
    if semana_baja is None and int(activa) == 0:
        sb = f"S{isocalendar_to_string(date.today())}"
    else:
        sb = str(semana_baja).strip().upper() or None if semana_baja else None
    camas = (
        db.query(MaestroCamaFisica)
        .filter(MaestroCamaFisica.bloque == b_norm, MaestroCamaFisica.nave == n_norm)
        .all()
    )
    for c in camas:
        c.semana_baja = sb
        c.activa = 1 if int(activa) == 1 else 0
    db.commit()
    limpiar_cache_ocupacion()
    try:
        from app.core.cache_manager import invalidate_all_sop_caches
        invalidate_all_sop_caches()
    except Exception as exc_c_nv:
        logger.warning(f"No se pudo invalidar caché tras marcar_nave_baja_maestro: {exc_c_nv}")
    return {"status": "success", "actualizadas": len(camas), "bloque": b_norm, "nave": n_norm}




