"""
Proveedor Central de Parametrización y Gobernanza S&OP
Gestiona el acceso unificado, cache en memoria y sincronización de parámetros
desde SQLite ('data/planeacion.db').
"""

import json
import os
import logging
import threading
from dataclasses import dataclass, field
from typing import Dict, List, Any, Optional
from sqlalchemy.orm import Session

from app.core.database import engine, Base, get_active_sede_id, get_engine_for_sede
from app.models.config_models import (
    TenantBrandConfig,
    SedeConfig,
    EspecieCultivoConfig,
    OperacionGobernanzaConfig,
    TemporadaFlorConfig,
)

logger = logging.getLogger(__name__)

COLORES_ESPECIES_DEFAULT = {
    "Cushion": "#1E3A8A",
    "Novelty": "#B45309",
    "Daisy": "#0D9488"
}

# Cache en memoria particionada por BD/finca
_CONFIG_CACHE: Dict[str, "GlobalConfig"] = {}


@dataclass
class GlobalConfig:
    brand: TenantBrandConfig
    sedes: Dict[str, SedeConfig]
    especies: Dict[str, EspecieCultivoConfig]
    gobernanza: OperacionGobernanzaConfig
    temporadas_flor: List[TemporadaFlorConfig] = field(default_factory=list)

    def get_sede(self, codigo: str = "CH") -> SedeConfig:
        """Obtiene la configuración de una sede por código, fallback a la primera o default."""
        sede = self.sedes.get(codigo) or next(iter(self.sedes.values()), None)
        if sede is None:
            logger.warning("Tabla sedes_config vacía; usando SedeConfig por defecto para '%s'", codigo)
            return SedeConfig(
                codigo=codigo or "CH",
                nombre="Sede Principal",
                camas_comerciales_actual=1168.0,
                camas_comerciales_reducida=1128.0,
                camas_inv=32.0,
                semana_corte_reduccion=202705,
                ancho_cama_m=1.2,
                largo_cama_m=32.0,
                area_neta_cama_m2=30.0,
                meta_tallos_m2_anual=220.0,
                plan_tallos_anual_default=15800000.0,
                ciclos_anuales_promedio=3.5,
                ocupacion_min_optima_pct=85.0,
                ocupacion_max_optima_pct=95.0,
                capacidad_techo_pct=105.0,
                capacidad_bloques_json="{}",
            )
        return sede

    def get_capacidad_camas(self, semana: Optional[Any] = None, codigo_sede: str = "CH") -> float:
        """
        Retorna la capacidad comercial dinámica en número de camas.
        Resuelve la discrepancia histórica entre 1,168 (vigente hoy) y 1,120 (post-reducción).
        """
        sede = self.get_sede(codigo_sede)
        if semana is not None:
            try:
                sem_int = int(str(semana).replace("S", "").split(" ")[0])
                if sem_int >= sede.semana_corte_reduccion:
                    return float(sede.camas_comerciales_reducida)
                return float(sede.camas_comerciales_actual)
            except Exception:
                pass
        return float(sede.camas_comerciales_actual)

    def get_area_m2(self, semana: Optional[Any] = None, codigo_sede: str = "CH") -> float:
        """Retorna el área productiva dinámica (64,878 m² vs 62,212 m² post-reducción)."""
        sede = self.get_sede(codigo_sede)
        if semana is not None:
            try:
                sem_int = int(str(semana).replace("S", "").split(" ")[0])
                if sem_int >= sede.semana_corte_reduccion:
                    return float(sede.area_productiva_reducida_m2)
                return float(sede.area_productiva_actual_m2)
            except Exception:
                pass
        return float(sede.area_productiva_actual_m2)

    def get_capacidad_bloques(self, semana: Optional[Any] = None, codigo_sede: str = "CH") -> Dict[str, float]:
        """Retorna la distribución de camas por bloque según la semana consultada."""
        sede = self.get_sede(codigo_sede)
        bloques_data = {}
        if sede.capacidad_bloques_json:
            try:
                bloques_data = json.loads(sede.capacidad_bloques_json)
            except Exception as e:
                logger.warning(f"Error parseando capacidad_bloques_json: {e}")

        # Fallback a bloques estándar SOLO para sede CH si el JSON está vacío
        sede_cod_u = str(getattr(sede, "codigo", codigo_sede) or codigo_sede).strip().upper()
        if not bloques_data and sede_cod_u == "CH":
            bloques_data = {
                "01": {"camas_actual": 240.0, "camas_reducida": 224.0},
                "02": {"camas_actual": 160.0, "camas_reducida": 144.0},
                "03": {"camas_actual": 184.0, "camas_reducida": 168.0},
                "04": {"camas_actual": 216.0, "camas_reducida": 216.0},
                "05": {"camas_actual": 184.0, "camas_reducida": 184.0},
                "06": {"camas_actual": 184.0, "camas_reducida": 184.0},
                "INV": {"camas_actual": 48.0, "camas_reducida": 48.0}
            }

        es_reducida = False
        if semana is not None:
            try:
                sem_int = int(str(semana).replace("S", "").split(" ")[0])
                es_reducida = (sem_int >= sede.semana_corte_reduccion)
            except Exception:
                pass

        resultado = {}
        for blk, info in bloques_data.items():
            if isinstance(info, dict):
                resultado[blk] = float(info.get("camas_reducida" if es_reducida else "camas_actual", 0.0))
            else:
                resultado[blk] = float(info)
        return resultado

    @property
    def tipos(self) -> Dict[str, EspecieCultivoConfig]:
        """Alias estándar de especies: tipos florales."""
        return self.especies

    def get_especies_list(self, solo_activas: bool = True) -> List[str]:
        """Retorna la lista de nombres de tipos/especies configuradas (ej. ['Cushion', 'Daisy', 'Novelty'])."""
        if solo_activas:
            return [esp.nombre for esp in self.especies.values() if esp.activa]
        return [esp.nombre for esp in self.especies.values()]

    def get_tipos_list(self, solo_activas: bool = True) -> List[str]:
        """Alias estándar para get_especies_list."""
        return self.get_especies_list(solo_activas=solo_activas)

    def get_especie(self, nombre: str) -> Optional[EspecieCultivoConfig]:
        """Obtiene la configuración agronómica de un tipo/flor por su nombre."""
        return self.especies.get(nombre)

    def get_tipo(self, nombre: str) -> Optional[EspecieCultivoConfig]:
        """Alias estándar para get_especie."""
        return self.get_especie(nombre)

    def get_paleta_colores(self) -> Dict[str, str]:
        """Retorna un mapeo flor -> color_hex para gráficos Plotly con paleta mineral armonizada."""
        paleta = dict(COLORES_ESPECIES_DEFAULT)
        for esp in self.especies.values():
            if esp.nombre and esp.color_hex:
                paleta[esp.nombre] = esp.color_hex
        return paleta

    def get_festivos(self) -> Dict[str, str]:
        """Retorna el diccionario de festivos {'YYYY-MM-DD': 'Nombre Festivo'}."""
        if self.gobernanza.festivos_json:
            try:
                return json.loads(self.gobernanza.festivos_json)
            except Exception:
                pass
        return {}

    def get_temporadas(self, especie_padre: Optional[str] = None, db: Optional[Session] = None) -> List[Dict[str, Any]]:
        """Retorna temporadas resueltas por especie_padre (o globales '*'). Sin fallback quemado."""
        rows = list(self.temporadas_flor or [])
        if db is not None and not rows:
            try:
                rows = db.query(TemporadaFlorConfig).filter(TemporadaFlorConfig.activa == True).order_by(TemporadaFlorConfig.semana_inicio.asc()).all()
            except Exception:
                rows = []

        esp_norm = str(especie_padre or "").strip().lower()
        if rows:
            if esp_norm and esp_norm not in ("all", "*"):
                especificas = [r for r in rows if str(r.especie_padre or "").strip().lower() == esp_norm]
                seleccion = especificas if especificas else [r for r in rows if str(r.especie_padre or "").strip() == "*"]
            else:
                seleccion = rows
            return [
                {
                    "id": int(t.id),
                    "especie_padre": t.especie_padre,
                    "Temporada": t.temporada,
                    "Semana Inicio": int(t.semana_inicio),
                    "Semana Fin": int(t.semana_fin),
                    "Domingo Activo": bool(t.domingo_activo),
                    "color_hex": t.color_hex or "",
                }
                for t in seleccion
            ]

        if self.gobernanza and self.gobernanza.temporadas_json:
            try:
                raw = json.loads(self.gobernanza.temporadas_json)
                if isinstance(raw, list):
                    if esp_norm and esp_norm not in ("all", "*"):
                        esp_list = [r for r in raw if str(r.get("especie_padre") or "").strip().lower() == esp_norm]
                        return esp_list if esp_list else [r for r in raw if str(r.get("especie_padre") or "*").strip() == "*"]
                    return raw
            except Exception:
                pass
        return []

    def get_rendimientos_cuadrilla(self) -> Dict[str, float]:
        """
        Retorna los rendimientos nominales unificados (esquejes/h).
        Resuelve la discrepancia de 2,016 vs 700 esquejes/h.
        """
        return {
            "normal": float(self.gobernanza.rend_prop_normal),
            "refuerzo": float(self.gobernanza.rend_prop_refuerzo),
            "aprendizaje": float(self.gobernanza.rend_prop_aprendizaje),
            "siembra": float(self.gobernanza.rend_siembra_campo)
        }

    def get_jornadas_semanales(self) -> Dict[str, float]:
        """Retorna las horas semanales efectivas de jornada ordinaria y temporada."""
        return {
            "propagacion_estandar": float(self.gobernanza.jornada_prop_estandar_h),
            "propagacion_temporada": float(self.gobernanza.jornada_prop_temporada_h),
            "cosecha_estandar": float(self.gobernanza.jornada_corte_estandar_h),
            "cosecha_temporada": float(self.gobernanza.jornada_corte_temporada_h)
        }

    def get_operacion(self) -> OperacionGobernanzaConfig:
        """Retorna la configuración operativa y de gobernanza."""
        return self.gobernanza

    def get_meta_productividad_anio(self, anio: str, codigo_sede: str = "CH") -> float:
        """Retorna la meta presupuestal de productividad (tll/m²) por año calendario (0.0 si no parametrizada en sede nueva)."""
        sede = self.get_sede(codigo_sede)
        sede_cod_u = str(getattr(sede, "codigo", codigo_sede) or codigo_sede).strip().upper()
        raw_meta = getattr(sede, "meta_tallos_m2_anual", None)
        if raw_meta is None:
            return 265.0 if (sede_cod_u == "CH" and str(anio).strip() == "2026") else (267.0 if sede_cod_u == "CH" else 0.0)
        meta_base = float(raw_meta)
        if sede_cod_u == "CH" and str(anio).strip() == "2026":
            return 265.0
        return meta_base

    def get_umbral_cumplimiento_pct(self) -> float:
        """Retorna el umbral mínimo (%) para considerar cumplimiento óptimo/en meta."""
        return float(getattr(self.gobernanza, "umbral_cumplimiento_pct", 95.0) or 95.0)

    def get_constantes_enraizamiento(self) -> Dict[str, int]:
        """Retorna las constantes operativas estándar de propagación/enraizamiento."""
        return {"esquejes_por_bandeja": 112, "esquejes_por_cama": 5200}

    @property
    def semanas_congeladas(self) -> int:
        """Semanas de la ventana congelada en piedra (S&OP)."""
        return int(getattr(self.gobernanza, 'semanas_piedra', 24))

    def get_tolerancia_sobrecupo_pct(self) -> float:
        """Retorna el porcentaje máximo permitido de sobrecupo sobre el Plan S&OP (ej. 15.0 = 115%)."""
        val = getattr(self.gobernanza, 'tolerancia_sobrecupo_pct', 15.0)
        return float(val if val is not None else 15.0)


def init_config_tables():
    """Crea las tablas de parametrización en SQLite si aún no existen."""
    Base.metadata.create_all(bind=engine)
    try:
        from sqlalchemy import text
        with engine.begin() as conn:
            cols = [r[1] for r in conn.execute(text("PRAGMA table_info(operacion_gobernanza_config)")).fetchall()]
            if cols and "tolerancia_sobrecupo_pct" not in cols:
                conn.execute(text("ALTER TABLE operacion_gobernanza_config ADD COLUMN tolerancia_sobrecupo_pct FLOAT NOT NULL DEFAULT 15.0"))
    except Exception:
        pass


def seed_default_config(db: Session):
    """
    Inicializa automáticamente los datos maestros de parametrización si las tablas están vacías.
    Absorbe los archivos JSON existentes (config_capacidad, config_temporadas, parametros_calibrados).
    """
    # 1. Identidad y Marca
    if not db.query(TenantBrandConfig).first():
        brand = TenantBrandConfig(
            razon_social="Empresa S.A.S.",
            nombre_comercial="Organización Principal",
            app_title="Planning S&OP",
            app_subtitle="S&OP Enterprise System",
            app_version="v2.6",
            monogram="S&OP",
            logo_path="",
            copyright_text="© 2026 Planning S&OP • Todos los derechos reservados",
            unidad_area="Cama",
            unidad_propagacion="Esqueje",
            unidad_cosecha="Tallo",
            unidad_envase="Bandeja"
        )
        db.add(brand)
        logger.info("Seeded TenantBrandConfig")

    # 2. Sedes e Infraestructura
    if not db.query(SedeConfig).first():
        cap_json_content = None

        sede_ch = SedeConfig(
            codigo="CH",
            nombre="Sede Principal",
            activa=True,
            camas_comerciales_actual=1168.0,
            camas_comerciales_reducida=1128.0,
            camas_inv=48.0,
            camas_totales_instaladas=1216.0,
            camas_totales_post_reduccion=1168.0,
            semana_corte_reduccion=202648,
            camas_reducidas=48.0,
            naves_reducidas=6,
            area_productiva_actual_m2=64878.0,
            area_productiva_reducida_m2=62212.0,
            ancho_cama_m=1.20,
            largo_cama_m=30.00,
            area_neta_cama_m2=36.0,
            meta_tallos_m2_anual=265.0,
            plan_tallos_anual_default=15800000.0,
            ciclos_anuales_promedio=3.5,
            ocupacion_min_optima_pct=85.0,
            ocupacion_max_optima_pct=95.0,
            capacidad_techo_pct=105.0,
            capacidad_bloques_json=cap_json_content
        )
        db.add(sede_ch)
        logger.info("Seeded SedeConfig (CH)")

    # 3. Catálogo de Especies de Cultivo y Parámetros Calibrados
    if not db.query(EspecieCultivoConfig).first():
        calib_file = "parametros_calibrados.json"
        calib_data = {}
        if os.path.exists(calib_file):
            try:
                with open(calib_file, "r", encoding="utf-8") as f:
                    calib_data = json.load(f).get("por_flor", {})
            except Exception as e:
                logger.warning(f"No se pudo leer {calib_file}: {e}")

        # Catálogo Inicial Base
        especies_seed = [
            {
                "nombre": "Cushion",
                "color_hex": "#1E3A8A", # Azul Cobalto Marino
                "densidad_estandar": 5200.0,
                "densidad_ponderada_plantas": 4639.0,
                "densidad_ponderada_esquejes": 4871.0,
                "cavidades_por_bandeja": 112,
                "bandejas_por_cama": 46.0,
                "dias_ciclo": 84,
                "semanas_a_cosecha": 11,
                "dia_pico": 70,
                "dias_desbotone": 35,
                "semanas_enraizamiento": 3,
                "dias_permanencia_banco": 21,
                "alpha_calibrado": calib_data.get("Cushion", {}).get("alpha", 0.48),
                "num_ciclos_calibrado": calib_data.get("Cushion", {}).get("num_ciclos", 4),
                "wape_pct": calib_data.get("Cushion", {}).get("wape_%", 15.88),
                "bias_pct": calib_data.get("Cushion", {}).get("bias_%", 2.29)
            },
            {
                "nombre": "Daisy",
                "color_hex": "#0D9488", # Verde Petróleo / Teal
                "densidad_estandar": 5200.0,
                "densidad_ponderada_plantas": 4639.0,
                "densidad_ponderada_esquejes": 4871.0,
                "cavidades_por_bandeja": 112,
                "bandejas_por_cama": 46.0,
                "dias_ciclo": 84,
                "semanas_a_cosecha": 11,
                "dia_pico": 70,
                "dias_desbotone": 35,
                "semanas_enraizamiento": 3,
                "dias_permanencia_banco": 21,
                "alpha_calibrado": calib_data.get("Daisy", {}).get("alpha", 1.0),
                "num_ciclos_calibrado": calib_data.get("Daisy", {}).get("num_ciclos", 1),
                "wape_pct": calib_data.get("Daisy", {}).get("wape_%", 11.09),
                "bias_pct": calib_data.get("Daisy", {}).get("bias_%", -9.31)
            },
            {
                "nombre": "Novelty",
                "color_hex": "#B45309", # Cobre Tostado
                "densidad_estandar": 5200.0,
                "densidad_ponderada_plantas": 4639.0,
                "densidad_ponderada_esquejes": 4871.0,
                "cavidades_por_bandeja": 112,
                "bandejas_por_cama": 46.0,
                "dias_ciclo": 84,
                "semanas_a_cosecha": 11,
                "dia_pico": 70,
                "dias_desbotone": 35,
                "semanas_enraizamiento": 3,
                "dias_permanencia_banco": 21,
                "alpha_calibrado": calib_data.get("Novelty", {}).get("alpha", 1.0),
                "num_ciclos_calibrado": calib_data.get("Novelty", {}).get("num_ciclos", 2),
                "wape_pct": calib_data.get("Novelty", {}).get("wape_%", 21.01),
                "bias_pct": calib_data.get("Novelty", {}).get("bias_%", 4.01)
            }
        ]

        for esp_dict in especies_seed:
            esp_obj = EspecieCultivoConfig(**esp_dict)
            db.add(esp_obj)
        logger.info("Seeded EspecieCultivoConfig (Cushion, Daisy, Novelty)")
    else:
        # Sincronizar paleta mineral en registros existentes
        for esp_obj in db.query(EspecieCultivoConfig).all():
            if esp_obj.nombre in COLORES_ESPECIES_DEFAULT and esp_obj.color_hex != COLORES_ESPECIES_DEFAULT[esp_obj.nombre]:
                esp_obj.color_hex = COLORES_ESPECIES_DEFAULT[esp_obj.nombre]

    # 4. Operación y Gobernanza S&OP
    if not db.query(OperacionGobernanzaConfig).first():
        # Cargar config_temporadas.json si existe
        temp_file = "config_temporadas.json"
        temp_content = None
        if os.path.exists(temp_file):
            try:
                with open(temp_file, "r", encoding="utf-8") as f:
                    temp_content = f.read()
            except Exception as e:
                logger.warning(f"No se pudo leer {temp_file}: {e}")

        # Festivos Oficiales Colombia (Ley Emiliani)
        festivos_colombia = {
            "2026-01-01": "Año Nuevo",
            "2026-01-12": "Reyes Magos",
            "2026-03-23": "Día de San José",
            "2026-04-02": "Jueves Santo",
            "2026-04-03": "Viernes Santo",
            "2026-05-01": "Día del Trabajo",
            "2026-05-18": "Ascensión del Señor",
            "2026-06-08": "Corpus Christi",
            "2026-06-15": "Sagrado Corazón",
            "2026-06-29": "San Pedro y San Pablo",
            "2026-07-20": "Día de la Independencia",
            "2026-08-07": "Batalla de Boyacá",
            "2026-08-17": "Asunción de la Virgen",
            "2026-10-12": "Día de la Raza",
            "2026-11-02": "Todos los Santos",
            "2026-11-16": "Independencia de Cartagena",
            "2026-12-08": "Inmaculada Concepción",
            "2026-12-25": "Navidad",
            "2027-01-01": "Año Nuevo",
            "2027-01-11": "Reyes Magos",
            "2027-03-22": "Día de San José",
            "2027-03-25": "Jueves Santo",
            "2027-03-26": "Viernes Santo",
            "2027-05-01": "Día del Trabajo",
            "2027-05-10": "Ascensión del Señor",
            "2027-05-31": "Corpus Christi",
            "2027-06-07": "Sagrado Corazón",
            "2027-07-05": "San Pedro y San Pablo",
            "2027-07-20": "Día de la Independencia",
            "2027-08-07": "Batalla de Boyacá",
            "2027-08-16": "Asunción de la Virgen",
            "2027-10-18": "Día de la Raza",
            "2027-11-01": "Todos los Santos",
            "2027-11-15": "Independencia de Cartagena",
            "2027-12-08": "Inmaculada Concepción",
            "2027-12-25": "Navidad"
        }

        # Desglose Horario Diario Estándar
        horas_diarias = {
            "propagacion_estandar": {"Lunes": 7.5, "Martes": 7.5, "Miércoles": 7.5, "Jueves": 7.5, "Viernes": 7.0, "Sábado": 5.0, "Domingo": 0.0},
            "propagacion_temporada": {"Lunes": 7.5, "Martes": 7.5, "Miércoles": 7.5, "Jueves": 7.5, "Viernes": 7.0, "Sábado": 5.0, "Domingo": 5.0},
            "cosecha_estandar": {"Lunes": 7.5, "Martes": 7.5, "Miércoles": 7.0, "Jueves": 7.5, "Viernes": 7.0, "Sábado": 5.0, "Domingo": 0.0},
            "cosecha_temporada": {"Lunes": 7.5, "Martes": 7.5, "Miércoles": 7.0, "Jueves": 7.5, "Viernes": 7.0, "Sábado": 7.0, "Domingo": 5.0}
        }

        op_gob = OperacionGobernanzaConfig(
            jornada_prop_estandar_h=42.0,
            jornada_prop_temporada_h=47.0,
            jornada_corte_estandar_h=41.5,
            jornada_corte_temporada_h=46.5,
            horas_diarias_json=json.dumps(horas_diarias),
            rend_prop_normal=2016.0,
            rend_prop_refuerzo=1700.0,
            rend_prop_aprendizaje=1000.0,
            rend_siembra_campo=1700.0,
            festivos_json=json.dumps(festivos_colombia),
            temporadas_json=temp_content,
            horizonte_corto_plazo_semanas=13,
            horizonte_mediano_plazo_semanas=24,
            horizonte_largo_plazo_semanas=52,
            semanas_piedra=24,
            buffer_cap_pct=105.0,
            tolerancia_cancelacion_pct=5.0,
            tolerancia_sobrecupo_pct=15.0,
            umbral_diferencia_despreciable=500.0,
            minimo_compensacion_esquejes=5200.0,
            alpha_global_default=1.0,
            num_ciclos_global_default=6
        )
        db.add(op_gob)
        logger.info("Seeded OperacionGobernanzaConfig")

    db.commit()


_CONFIG_LOCK = threading.RLock()


def get_config(db: Optional[Session] = None) -> GlobalConfig:
    """
    Retorna el objeto GlobalConfig cacheado en memoria por BD/finca (< 1ms).
    Si no existe o fue invalidado, lo consulta en SQLite (creando tablas y seed si es necesario).
    """
    from app.core.database import SessionLocal, db_sede_key

    with _CONFIG_LOCK:
        owns_db = False
        if db is None:
            db = SessionLocal()
            owns_db = True

        ckey = db_sede_key(db)
        if ckey in _CONFIG_CACHE:
            if owns_db:
                db.close()
            return _CONFIG_CACHE[ckey]

        if owns_db:
            init_config_tables()
        else:
            try:
                Base.metadata.create_all(bind=db.get_bind())
            except Exception:
                pass

        try:
            # Verificar si se necesita poblar con datos por defecto
            brand_row = db.query(TenantBrandConfig).first()
            if not brand_row:
                seed_default_config(db)
                brand_row = db.query(TenantBrandConfig).first()

            sedes_rows = db.query(SedeConfig).all()
            sedes_dict = {s.codigo: s for s in sedes_rows}

            especies_rows = db.query(EspecieCultivoConfig).all()
            especies_dict = {e.nombre: e for e in especies_rows}

            gob_row = db.query(OperacionGobernanzaConfig).first()
            try:
                temp_flor_rows = db.query(TemporadaFlorConfig).filter(TemporadaFlorConfig.activa == True).order_by(TemporadaFlorConfig.semana_inicio.asc()).all()
            except Exception:
                temp_flor_rows = []

            # Desacoplar instancias con atributos ya materializados para evitar DetachedInstanceError en hilos
            for obj in [brand_row, gob_row, *sedes_rows, *especies_rows, *temp_flor_rows]:
                if obj is not None:
                    _ = obj.__dict__
            db.expunge_all()

            cfg = GlobalConfig(
                brand=brand_row,
                sedes=sedes_dict,
                especies=especies_dict,
                gobernanza=gob_row,
                temporadas_flor=temp_flor_rows,
            )
            _CONFIG_CACHE[ckey] = cfg
            return cfg
        finally:
            if owns_db:
                db.close()


def invalidate_config_cache(sede_id: Optional[str] = None):
    """Limpia el caché en memoria (de una sede o de todas) para forzar recarga inmediata."""
    with _CONFIG_LOCK:
        if sede_id:
            needle = f"/{sede_id.strip().upper()}/"
            keys = [k for k in _CONFIG_CACHE if needle in k or k == sede_id.strip().upper()]
            for k in keys:
                _CONFIG_CACHE.pop(k, None)
            if not keys:
                _CONFIG_CACHE.clear()
        else:
            _CONFIG_CACHE.clear()
    logger.info("Cache de configuración global invalidado.")
