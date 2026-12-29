"""
Módulo de Modelos de Parametrización y Gobernanza S&OP
Almacena la configuración institucional, sedes, catálogo dinámico de cultivos,
mano de obra, calendarios y reglas de gobernanza en data/planeacion.db.
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, Boolean, Text, DateTime
from app.core.database import Base


class TenantBrandConfig(Base):
    """Identidad Corporativa, Marca y White-Labeling del Sistema."""
    __tablename__ = "tenant_brand_config"

    id = Column(Integer, primary_key=True)
    razon_social = Column(String(200), nullable=False, default="Empresa S.A.S.")
    nombre_comercial = Column(String(200), nullable=False, default="Organización Principal")
    app_title = Column(String(100), nullable=False, default="Planning S&OP")
    app_subtitle = Column(String(150), nullable=False, default="S&OP Enterprise System")
    app_version = Column(String(50), nullable=False, default="v2.6")
    monogram = Column(String(20), nullable=False, default="S&OP")
    logo_path = Column(String(500), nullable=True, default="")
    copyright_text = Column(String(200), nullable=False, default="© 2026 Planning S&OP • Todos los derechos reservados")
    
    # Unidades de Medida y Negocio Paramétricas
    unidad_area = Column(String(50), nullable=False, default="Cama")
    unidad_propagacion = Column(String(50), nullable=False, default="Esqueje")
    unidad_cosecha = Column(String(50), nullable=False, default="Tallo")
    unidad_envase = Column(String(50), nullable=False, default="Bandeja")

    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class SedeConfig(Base):
    """Configuración Física, Capacidad Instalada e Infraestructura por Sede."""
    __tablename__ = "sedes_config"

    id = Column(Integer, primary_key=True)
    codigo = Column(String(20), unique=True, index=True, nullable=False, default="CH")
    nombre = Column(String(150), nullable=False, default="Sede Principal")
    finca_grupo = Column(String(120), nullable=False, default="Principal")
    tipo_cultivo = Column(String(30), nullable=False, default="ciclo_corto")  # "ciclo_corto" | "perenne" | "mixto"
    activa = Column(Boolean, nullable=False, default=True)

    # Capacidad Física de Camas
    camas_comerciales_actual = Column(Float, nullable=False, default=1168.0)
    camas_comerciales_reducida = Column(Float, nullable=False, default=1128.0)
    camas_inv = Column(Float, nullable=False, default=48.0)
    camas_totales_instaladas = Column(Float, nullable=False, default=1216.0)
    camas_totales_post_reduccion = Column(Float, nullable=False, default=1168.0)

    # Reglas de Transición y Reducción
    semana_corte_reduccion = Column(Integer, nullable=False, default=202648)
    camas_reducidas = Column(Float, nullable=False, default=48.0)
    naves_reducidas = Column(Integer, nullable=False, default=6)

    # Dimensiones y Superficies en Metros Cuadrados
    area_productiva_actual_m2 = Column(Float, nullable=False, default=64878.0)
    area_productiva_reducida_m2 = Column(Float, nullable=False, default=62212.0)
    ancho_cama_m = Column(Float, nullable=False, default=1.20)
    largo_cama_m = Column(Float, nullable=False, default=30.00)
    area_neta_cama_m2 = Column(Float, nullable=False, default=36.0)

    # Metas Presupuestales y Productividad (nullable para sedes nuevas sin parametrizar)
    meta_tallos_m2_anual = Column(Float, nullable=True)
    plan_tallos_anual_default = Column(Float, nullable=True)
    ciclos_anuales_promedio = Column(Float, nullable=True)

    # Rangos de Semáforo de Ocupación (nullable para sedes nuevas sin parametrizar)
    ocupacion_min_optima_pct = Column(Float, nullable=True)
    ocupacion_max_optima_pct = Column(Float, nullable=True)
    capacidad_techo_pct = Column(Float, nullable=True)

    # Distribución Física Detallada por Bloques (JSON serializado)
    capacidad_bloques_json = Column(Text, nullable=True)

    # Geolocalización y Telemetría Satelital por Sede (Open-Meteo)
    pais = Column(String(80), nullable=False, default="Colombia")
    departamento = Column(String(100), nullable=False, default="")
    municipio_ciudad = Column(String(150), nullable=False, default="")
    latitud = Column(Float, nullable=True)
    longitud = Column(Float, nullable=True)
    timezone = Column(String(100), nullable=False, default="America/Bogota")

    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class EspecieCultivoConfig(Base):
    """Catálogo Dinámico de Tipos de Flor / Cultivo y Factores Agronómicos."""
    __tablename__ = "especies_cultivo_config"

    id = Column(Integer, primary_key=True)
    nombre = Column(String(100), unique=True, index=True, nullable=False) # 'Cushion', 'Daisy', 'Novelty'
    especie_padre = Column(String(60), nullable=True)  # Flor padre ej. 'Pompón', 'Rosa', 'Clavel'
    color_hex = Column(String(20), nullable=False, default="#3B82F6")
    tipo_ciclo = Column(String(30), nullable=False, default="ciclo_corto")  # "ciclo_corto" | "perenne"
    unidad_produccion = Column(String(30), nullable=False, default="tallos")  # "tallos" | "kg" | "manojos" | "ramos"
    granularidad_curva = Column(String(20), nullable=False, default="diaria")  # "diaria" | "semanal"
    dias_preparacion_cama = Column(Integer, nullable=False, default=3)
    temp_base_gdd = Column(Float, nullable=False, default=10.0)
    pct_fase_vegetativa = Column(Float, nullable=False, default=0.62)
    activa = Column(Boolean, nullable=False, default=True)

    # Factores de Conversión y Densidades Agronómicas
    densidad_estandar = Column(Float, nullable=False, default=5200.0)
    densidad_ponderada_plantas = Column(Float, nullable=False, default=4639.0)
    densidad_ponderada_esquejes = Column(Float, nullable=False, default=4871.0)
    cavidades_por_bandeja = Column(Integer, nullable=False, default=112)
    bandejas_por_cama = Column(Float, nullable=False, default=46.0)

    # Ciclos Fenológicos y Biológicos
    dias_ciclo = Column(Integer, nullable=False, default=84)
    semanas_a_cosecha = Column(Integer, nullable=False, default=11)
    dia_pico = Column(Integer, nullable=False, default=70)
    dias_desbotone = Column(Integer, nullable=False, default=35)
    semanas_enraizamiento = Column(Integer, nullable=False, default=3)
    dias_permanencia_banco = Column(Integer, nullable=False, default=21)

    # Parámetros de Calibración WAPE / PER4
    alpha_calibrado = Column(Float, nullable=False, default=1.0)
    num_ciclos_calibrado = Column(Integer, nullable=False, default=4)
    wape_pct = Column(Float, nullable=True)
    bias_pct = Column(Float, nullable=True)

    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class OperacionGobernanzaConfig(Base):
    """Jornadas de Mano de Obra, Rendimientos, Festivos y Reglas de Gobernanza S&OP."""
    __tablename__ = "operacion_gobernanza_config"

    id = Column(Integer, primary_key=True)

    # Jornadas Laborales Semanales Efectivas (Horas)
    jornada_prop_estandar_h = Column(Float, nullable=False, default=42.0)
    jornada_prop_temporada_h = Column(Float, nullable=False, default=47.0)
    jornada_corte_estandar_h = Column(Float, nullable=False, default=41.5)
    jornada_corte_temporada_h = Column(Float, nullable=False, default=46.5)

    # Desglose Diario de Turnos (JSON serializado)
    horas_diarias_json = Column(Text, nullable=True)

    # Rendimientos Estándar de Cuadrilla (Esquejes / Hora)
    rend_prop_normal = Column(Float, nullable=False, default=2016.0)
    rend_prop_refuerzo = Column(Float, nullable=False, default=1700.0)
    rend_prop_aprendizaje = Column(Float, nullable=False, default=1000.0)
    rend_siembra_campo = Column(Float, nullable=False, default=1700.0)

    # Festivos y Temporadas (JSON serializados)
    festivos_json = Column(Text, nullable=True)
    temporadas_json = Column(Text, nullable=True)

    # Horizontes de Planeación S&OP (Semanas)
    horizonte_corto_plazo_semanas = Column(Integer, nullable=False, default=13)
    horizonte_mediano_plazo_semanas = Column(Integer, nullable=False, default=24)
    horizonte_largo_plazo_semanas = Column(Integer, nullable=False, default=52)

    # Reglas de Gobernanza y Tolerancias
    semanas_piedra = Column(Integer, nullable=False, default=24)
    buffer_cap_pct = Column(Float, nullable=False, default=105.0)
    tolerancia_cancelacion_pct = Column(Float, nullable=False, default=5.0)
    tolerancia_sobrecupo_pct = Column(Float, nullable=False, default=15.0)
    umbral_diferencia_despreciable = Column(Float, nullable=False, default=500.0)
    minimo_compensacion_esquejes = Column(Float, nullable=False, default=5200.0)

    # Calibración Global de Respaldo
    alpha_global_default = Column(Float, nullable=False, default=1.0)
    num_ciclos_global_default = Column(Integer, nullable=False, default=6)
    iteraciones_calibracion = Column(Integer, nullable=False, default=4000)
    meta_wape_pct = Column(Float, nullable=False, default=18.0)

    # Capacidad de Muestreo Estadístico de Camas Piloto (PIL-SYNC-01)
    piloto_max_camas_activas = Column(Integer, nullable=False, default=24)
    piloto_max_camas_bloque = Column(Integer, nullable=False, default=8)
    piloto_pct_ocupacion_min_bloque = Column(Float, nullable=False, default=90.0)
    piloto_dias_separacion_bloques = Column(Integer, nullable=False, default=21)

    # Parámetros Agroclimáticos para Motor Predictivo ML
    temp_base_gdd = Column(Float, nullable=False, default=10.0)
    clima_vars_activas_json = Column(Text, nullable=False, default='["gdd_semanal", "radiacion_prom_mj", "lluvia_semanal_mm", "humedad_prom_pct", "amplitud_termica"]')

    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class TemporadaFlorConfig(Base):
    """Ventanas oficiales de Temporadas Comerciales parametrizadas por Flor Padre (especie_padre)."""
    __tablename__ = "temporadas_flor_config"

    id = Column(Integer, primary_key=True, index=True)
    sede_codigo = Column(String(20), nullable=False, default="CH", index=True)
    especie_padre = Column(String(80), nullable=False, default="*", index=True)
    temporada = Column(String(80), nullable=False)
    semana_inicio = Column(Integer, nullable=False)
    semana_fin = Column(Integer, nullable=False)
    domingo_activo = Column(Boolean, nullable=False, default=False)
    color_hex = Column(String(20), nullable=True)
    activa = Column(Boolean, nullable=False, default=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class GeoMunicipioColombia(Base):
    """Catálogo oficial DANE (DIVIPOLA) de departamentos y municipios de Colombia."""
    __tablename__ = "geo_municipios_colombia"
    __table_args__ = {"keep_existing": True}

    id = Column(Integer, primary_key=True)
    pais = Column(String(80), nullable=False, default="Colombia", index=True)
    cod_dpto = Column(String(10), nullable=False, index=True)
    departamento = Column(String(100), nullable=False, index=True)
    cod_mpio = Column(String(10), unique=True, nullable=False, index=True)
    municipio = Column(String(150), nullable=False, index=True)
    latitud = Column(Float, nullable=False, default=0.0)
    longitud = Column(Float, nullable=False, default=0.0)


class EventoCapacidadSede(Base):
    """Eventos programados de alta o baja de capacidad (camas/m2) por bloque y semana ISO en la sede."""
    __tablename__ = "eventos_capacidad_sede"

    id = Column(Integer, primary_key=True)
    sede_codigo = Column(String(20), nullable=False, index=True, default="CH")
    semana_inicio = Column(Integer, nullable=False, index=True)  # Formato YYYYWW, ej: 202710
    bloque = Column(String(20), nullable=False, default="GENERAL")  # Ej: '07', '03', 'GENERAL'
    tipo_evento = Column(String(20), nullable=False, default="baja")  # 'alta' | 'baja'
    delta_camas = Column(Float, nullable=False, default=0.0)
    delta_area_m2 = Column(Float, nullable=False, default=0.0)
    naves_afectadas = Column(Integer, nullable=False, default=0)
    motivo = Column(String(255), nullable=False, default="")
    activo = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
