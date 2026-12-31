from sqlalchemy import Column, Integer, String, Float, Boolean, Date, DateTime, ForeignKey, Enum, CheckConstraint, UniqueConstraint, Index, Text
from sqlalchemy.orm import relationship
import enum
from datetime import datetime
from app.core.database import Base

class EstadoSiembra(enum.Enum):
    PROGRAMADA = "Programada"
    ENRAIZAMIENTO = "Enraizamiento"
    EN_PRODUCCION = "En Produccion"
    TERMINADO = "Terminado"

class Variedad(Base):
    __tablename__ = "variedades"

    id = Column(Integer, primary_key=True, index=True)
    nombre = Column(String, unique=True, index=True, nullable=False)
    flor = Column(String, index=True, nullable=False)   # Ej: Cushion, Daisy, Novelty
    color = Column(String, nullable=False)
    
    # Tiempos fenologicos (Dias)
    dia_inicio = Column(Integer, nullable=False, default=0)
    dia_pico = Column(Integer, nullable=False, default=0)
    dias_desb = Column(Integer, nullable=False, default=0)
    corte_luz = Column(Integer, nullable=False, default=16)
    dias_ciclo = Column(Integer, nullable=False, default=84)
    
    # Rendimiento esperado general
    aprov_pp = Column(Float, nullable=False, default=1.0) # Ej: 0.95 (95%)
    
    # Curva de extraccin histrica (Porcentajes semanales C1 a C15)
    c1 = Column(Float, default=0.0)
    c2 = Column(Float, default=0.0)
    c3 = Column(Float, default=0.0)
    c4 = Column(Float, default=0.0)
    c5 = Column(Float, default=0.0)
    c6 = Column(Float, default=0.0)
    c7 = Column(Float, default=0.0)
    c8 = Column(Float, default=0.0)
    c9 = Column(Float, default=0.0)
    c10 = Column(Float, default=0.0)
    c11 = Column(Float, default=0.0)
    c12 = Column(Float, default=0.0)
    c13 = Column(Float, default=0.0)
    c14 = Column(Float, default=0.0)
    c15 = Column(Float, default=0.0)

    activo = Column(Boolean, default=True) # Para cuando el comit (Acta INV) las retira del MVA
    variedad_espejo = Column(String, nullable=True)

    siembras = relationship("Siembra", back_populates="variedad")


class Ubicacion(Base):
    __tablename__ = "ubicaciones"

    id = Column(Integer, primary_key=True, index=True)
    sede = Column(String, nullable=False, default="CH")
    bloque = Column(String, nullable=False, index=True)
    nave = Column(String, nullable=False)
    lado = Column(String, nullable=False)
    cama = Column(String, nullable=False, index=True)
    
    # Variables fsicas
    area_m2 = Column(Float, nullable=False)
    capacidad_plantas = Column(Integer, nullable=False) # Calculado a partir de la densidad estndar
    
    siembras = relationship("Siembra", back_populates="ubicacion")


class CapacidadBloque(Base):
    """
    Representa la capacidad física instalada por bloque o sección de la finca
    según el archivo maestro 'Planos sección.csv'.
    """
    __tablename__ = "capacidad_bloques"

    id = Column(Integer, primary_key=True, index=True)
    sede = Column(String, default="CH")
    bloque = Column(String, unique=True, index=True, nullable=False) # 'INV', '01', '02', '03', '04', '05', '06'
    naves = Column(Integer, nullable=False, default=0)
    camas = Column(Integer, nullable=False, default=0)
    area_bruta_m2 = Column(Float, nullable=False, default=0.0)
    area_productiva_m2 = Column(Float, nullable=False, default=0.0)
    es_comercial = Column(Boolean, default=True)                     # False para INV
    observaciones = Column(String, nullable=True)



class Siembra(Base):
    """
    Representa un 'Lote' o un ciclo específico sembrado en una cama (siembra activa en SSOT).
    """
    __tablename__ = "siembras"

    __table_args__ = (
        CheckConstraint("plantas_sembradas >= 0", name="chk_siembra_plantas_pos"),
        CheckConstraint("plantas_muertas >= 0", name="chk_siembra_muertas_pos"),
    )

    id = Column(Integer, primary_key=True, index=True)
    ubicacion_id = Column(Integer, ForeignKey("ubicaciones.id", ondelete="RESTRICT"), nullable=False, index=True)
    variedad_id = Column(Integer, ForeignKey("variedades.id", ondelete="RESTRICT"), nullable=False, index=True)
    
    fecha_siembra = Column(Date, nullable=False, index=True)
    area_m2 = Column(Float, nullable=False, default=0.0)
    plantas_sembradas = Column(Integer, nullable=False)
    plantas_muertas = Column(Integer, default=0)
    
    # El estado avanza a medida que pasa el tiempo
    estado = Column(Enum(EstadoSiembra), default=EstadoSiembra.PROGRAMADA, index=True)
    version_id = Column(Integer, nullable=False, default=1)

    __mapper_args__ = {
        "version_id_col": version_id
    }

    ubicacion = relationship("Ubicacion", back_populates="siembras")
    variedad = relationship("Variedad", back_populates="siembras")
    cortes = relationship("RegistroCorte", back_populates="siembra", cascade="all, delete")
    perdidas = relationship("RegistroPerdida", back_populates="siembra", cascade="all, delete")


class RegistroCorte(Base):
    """
    Guarda la extraccin real de tallos por cada semana del ciclo (Corte 1 a Corte 15)
    Esto alimenta el reclculo de los ndices de la curva de variedad.
    """
    __tablename__ = "registros_cortes"

    id = Column(Integer, primary_key=True, index=True)
    siembra_id = Column(Integer, ForeignKey("siembras.id", ondelete="CASCADE"), nullable=False, index=True)
    
    semana_corte = Column(Integer, nullable=False) # 1, 2, ..., 15
    tallos_recolectados = Column(Integer, nullable=False, default=0)

    siembra = relationship("Siembra", back_populates="cortes")


class RegistroPerdida(Base):
    """
    Guarda las prdidas por factores cualitativos (Torcidos, Trips, Acaros, etc).
    Esto es vital para recalcular el % APROV de la variedad.
    """
    __tablename__ = "registros_perdidas"

    id = Column(Integer, primary_key=True, index=True)
    siembra_id = Column(Integer, ForeignKey("siembras.id", ondelete="CASCADE"), nullable=False, index=True)
    
    causa = Column(String, nullable=False) # Ej: "Torcidos", "Mecanico", "Trips"
    cantidad = Column(Integer, nullable=False, default=0)

    siembra = relationship("Siembra", back_populates="perdidas")


class DistribucionMVA(Base):
    """
    Tabla de parámetros del "Mix" de participación por variedad y temporada.
    Proviene de las Actas del Comité INV.
    """
    __tablename__ = "distribucion_mva"

    id = Column(Integer, primary_key=True, index=True)
    finca = Column(String, index=True, nullable=False, default="ALL") # Para futura parametrización por finca
    temporada = Column(String, index=True, nullable=False)            # Ej: 'Every Day', 'Fall', 'Xmass'
    flor = Column(String, nullable=False)                             # Ej: Cushion, Daisy, Novelty
    color = Column(String, nullable=False)                            # Ej: White, Yellow, etc.
    variedad_nombre = Column(String, nullable=False)                  # Nombre de la variedad
    porcentaje = Column(Float, nullable=False, default=0.0)           # Ej: 0.9 (90%)

    __table_args__ = (
        UniqueConstraint("finca", "temporada", "flor", "color", "variedad_nombre", name="uq_distribucion_mva"),
    )


class FastTrackMVA(Base):
    """
    Tabla para las variedades de prueba (Fast Track) que se deben pedir 
    pero corren de forma paralela e independiente de la distribución de MVA general.
    """
    __tablename__ = "fast_track_mva"

    id = Column(Integer, primary_key=True, index=True)
    finca = Column(String, index=True, nullable=False, default="ALL")
    flor = Column(String, nullable=False)                             # Ej: CU, DA, NV
    color = Column(String, nullable=False)                            # Ej: WH, PU, PC
    variedad_nombre = Column(String, nullable=False)                  # Ej: Dropshot, Linette
    breeder = Column(String, nullable=True)
    observaciones = Column(String, nullable=True)

    __table_args__ = (
        UniqueConstraint("finca", "flor", "color", "variedad_nombre", name="uq_fasttrack_mva"),
    )


# =============================================================================
# MODELOS DE LA BASE DE DATOS UNIFICADA (SINGLE SOURCE OF TRUTH)
# =============================================================================

class MaestroCamaFisica(Base):
    """
    Catálogo maestro granular de infraestructura física por cama (Bloque -> Nave -> Lado -> Cama).
    Incluye llave de cruce rápido (bloque, cama_id) con formato '063 B' / '068 A',
    área estándar por bloque y control de vigencia (activa, semana_baja).
    """
    __tablename__ = "maestro_camas_fisicas"

    id = Column(Integer, primary_key=True, index=True)
    sede = Column(String(10), default="CH", nullable=False)
    bloque = Column(String(5), index=True, nullable=False)               # '01' a '06'
    nave = Column(String(5), index=True, nullable=False)                 # '01' a '30'
    lado = Column(String(2), nullable=False)                             # 'A' o 'B'
    cama = Column(String(5), nullable=False)                             # '001' a '120'
    cama_id = Column(String(10), index=True, nullable=False)             # '063 B', '068 A'
    area_m2 = Column(Float, nullable=False, default=58.625)
    activa = Column(Integer, nullable=False, default=1)                  # 1 / 0
    semana_baja = Column(String(10), nullable=True, index=True)          # ej. 'S202648'

    __table_args__ = (
        UniqueConstraint("sede", "bloque", "nave", "lado", "cama", name="uq_maestro_camas_fisicas_ubicacion"),
        Index("ix_maestro_camas_bloque_cama_id", "bloque", "cama_id"),
    )


class EjecucionSiembraDetalle(Base):
    """
    Histórico transaccional oficial de las siembras diarias ejecutadas en campo.
    Alimenta los cierres semanales y la emisión del archivo de ingesta WebFlowers RPA.
    """
    __tablename__ = "ejecucion_siembra_detalle"

    id = Column(Integer, primary_key=True, index=True)
    semana_siembra = Column(String(10), index=True, nullable=False)     # '202646'
    fecha_siembra = Column(String(15), index=True, nullable=False)      # 'YYYY-MM-DD'
    bloque = Column(String(5), nullable=False)
    lado = Column(String(2), nullable=False)
    cama = Column(String(10), nullable=False)                           # '06-002-B' o '002'
    flor = Column(String(50), nullable=True)
    variedad = Column(String(100), index=True, nullable=False)
    cama_completa = Column(String(5), default="Si", nullable=False)
    plantas_linea = Column(Integer, default=24, nullable=False)
    cortinas = Column(Float, default=10.0, nullable=False)
    lineas_cortina = Column(Float, default=21.3, nullable=False)
    plantas = Column(Integer, default=0, nullable=False)
    posicion_rpa = Column(String(30), nullable=True)                    # '06:01:B:002'
    fecha_registro = Column(String(30), nullable=True)                  # Timestamp de inserción
    observaciones = Column(String(255), nullable=True)


class PlanAprobado(Base):
    """
    Plan Maestro S&OP Aprobado por la Dirección Comercial y Operativa (Semanas del ciclo).
    Alimenta la programación, MVA y comparativas de capacidad.
    """
    __tablename__ = "plan_aprobado"

    id = Column(Integer, primary_key=True, index=True)
    semana = Column(Integer, index=True, nullable=False)                # 202640 a 202720
    flor = Column(String(50), nullable=False)
    color = Column(String(50), nullable=False)
    variedad = Column(String(100), index=True, nullable=False)
    tallos_pedidos = Column(Float, default=0.0, nullable=False)
    tallos_producir = Column(Float, default=0.0, nullable=False)
    diferencia = Column(Float, default=0.0, nullable=False)


class CierreEnraizamiento(Base):
    """
    Cierre semanal oficial del área de propagación y enraizamiento.
    Controla inventarios en frío, bajas de descarte y balance de esquejes.
    """
    __tablename__ = "cierre_enraizamiento"

    id = Column(Integer, primary_key=True, index=True)
    semana_enraizamiento = Column(Integer, index=True, nullable=False)
    fecha_ingreso = Column(String(15), nullable=True)
    flor = Column(String(50), nullable=True)
    color = Column(String(50), nullable=True)
    variedad = Column(String(100), index=True, nullable=False)
    stock_cuarto_frio = Column(Integer, default=0, nullable=False)
    esquejes_recepcion = Column(Integer, default=0, nullable=False)
    bajas_descartes = Column(Integer, default=0, nullable=False)
    total_disponible = Column(Integer, default=0, nullable=False)
    esquejes_requeridos = Column(Integer, default=0, nullable=False)
    diferencia = Column(Integer, default=0, nullable=False)
    observaciones = Column(String(255), nullable=True)


class InventarioEsquejes(Base):
    """
    Balance de inventario físico y recepciones de esquejes al inicio de semana (Lunes).
    Controla stock de cuarto frío, recepciones, descartes y saldo disponible para clavado.
    """
    __tablename__ = "inventario_esquejes"

    id = Column(Integer, primary_key=True, index=True)
    semana_enraizamiento = Column(String(10), index=True, nullable=False)
    fecha_ingreso = Column(String(20), nullable=True)
    flor = Column(String(50), nullable=True)
    color = Column(String(50), nullable=True)
    variedad = Column(String(100), index=True, nullable=False)
    stock_cuarto_frio = Column(Integer, default=0, nullable=False)
    esquejes_recepcion = Column(Integer, default=0, nullable=False)
    diferencia_recepcion = Column(Integer, default=0, nullable=False)
    total_disponible = Column(Integer, default=0, nullable=False)
    esquejes_requeridos = Column(Integer, default=0, nullable=False)
    diferencia_saldo = Column(Integer, default=0, nullable=False)
    bandejas_112_disponibles = Column(Integer, default=0, nullable=False)
    estado_disponibilidad = Column(String(50), nullable=True)
    observaciones = Column(String(255), nullable=True)
    bajas_descartes = Column(Integer, default=0, nullable=False)
    compensacion_volumen = Column(Integer, default=0, nullable=False)
    reprogramado_siguiente_semana = Column(Integer, default=0, nullable=False)
    esquejes_efectivos_clavar = Column(Integer, default=0, nullable=False)
    remanente_final = Column(Integer, default=0, nullable=False)
    estado_aprobacion = Column(String(50), nullable=True)
    bandejas_programadas = Column(Integer, default=0, nullable=False)
    esquejes_clavados_reales = Column(Integer, default=0, nullable=False)


class EjecucionEnraizamiento(Base):
    """
    Ejecución real y diaria de enraizamiento y clavado de esquejes en camas/bloques de propagación.
    """
    __tablename__ = "ejecucion_enraizamiento"

    id = Column(Integer, primary_key=True, index=True)
    semana_enraizamiento = Column(String(10), index=True, nullable=False)
    dia_clavado = Column(String(20), nullable=True)
    fecha_clavado = Column(String(20), nullable=True)
    fecha_siembra = Column(String(20), nullable=True)  # SOP-LOGIC-07b A4: fecha del tramo (desambigua el cruce)
    flor = Column(String(50), nullable=True)
    color = Column(String(50), nullable=True)
    variedad = Column(String(100), index=True, nullable=False)
    bloque_destino = Column(String(20), nullable=True)
    bandejas_programadas = Column(Integer, default=0, nullable=False)
    esquejes_programados = Column(Integer, default=0, nullable=False)
    bandejas_reales = Column(Integer, default=0, nullable=False)
    esquejes_reales = Column(Integer, default=0, nullable=False)
    camas_reales = Column(Float, default=0.0, nullable=False)
    cumplimiento_pct = Column(Float, default=0.0, nullable=False)
    semana_siembra_proyectada = Column(String(10), nullable=True)
    estado = Column(String(50), nullable=True)
    observaciones = Column(String(255), nullable=True)


class HistoricoCurva(Base):
    """
    Historico de curvas de floracion y produccion real por variedad y cama piloto.
    Mantiene integridad referencial contra la tabla 'variedades' y trazabilidad por bloque, cama y defectos.
    """
    __tablename__ = "historico_curvas"

    id = Column(Integer, primary_key=True, index=True)
    variedad_id = Column(Integer, ForeignKey("variedades.id", ondelete="RESTRICT"), nullable=False, index=True)
    variedad_nombre = Column(String(100), index=True, nullable=False)
    fecha_siembra = Column(Date, index=True, nullable=True)
    numero_plantas = Column(Integer, default=0, nullable=False)
    fecha_desbotone = Column(Date, nullable=True)
    fecha_inicio_produccion = Column(Date, index=True, nullable=True)

    # Cortes semanales de produccion (tallos cortados)
    corte_1 = Column(Float, default=0.0)
    corte_2 = Column(Float, default=0.0)
    corte_3 = Column(Float, default=0.0)
    corte_4 = Column(Float, default=0.0)
    corte_5 = Column(Float, default=0.0)
    corte_6 = Column(Float, default=0.0)
    corte_7 = Column(Float, default=0.0)
    corte_8 = Column(Float, default=0.0)
    corte_9 = Column(Float, default=0.0)
    corte_10 = Column(Float, default=0.0)
    corte_11 = Column(Float, default=0.0)
    corte_12 = Column(Float, default=0.0)
    corte_13 = Column(Float, default=0.0)
    corte_14 = Column(Float, default=0.0)
    corte_15 = Column(Float, default=0.0)

    # Defectos y mermas fitosanitarias / mecanicas (tallos descartados)
    torcidos = Column(Float, default=0.0)
    tres_puntos = Column(Float, default=0.0)
    ramificado = Column(Float, default=0.0)
    delgados = Column(Float, default=0.0)
    d_mecanico = Column(Float, default=0.0)
    vegetativo = Column(Float, default=0.0)
    corto = Column(Float, default=0.0)
    acaros = Column(Float, default=0.0)
    trips = Column(Float, default=0.0)
    pseudomonas = Column(Float, default=0.0)
    flor_centro_amarillo = Column(Float, default=0.0)
    mezcla = Column(Float, default=0.0)
    flor_abierta = Column(Float, default=0.0)

    # Trazabilidad agronomica y ubicacion fisica
    bloque = Column(String(50), nullable=True)
    lado = Column(String(20), nullable=True)
    cama = Column(String(50), nullable=True)
    densidad_siembra = Column(Float, default=0.0)
    estado = Column(String(50), default="Cosechado")

    # Relacion ORM
    variedad = relationship("Variedad", backref="curvas_historicas")

class JornadaLaboral(Base):
    """
    Parametros de jornadas laborales efectivas por dia de la semana.
    Estandar agroindustrial de la Sabana de Bogota (42.0h semanales ordinarias):
    - Lunes a Viernes: 7.5h (6:00 am - 2:00 pm con 0.5h de almuerzo)
    - Sabado: 5.0h (6:00 am - 11:00 am sin almuerzo)
    - Domingo: 0.0h (descanso dominical protegido, no laborable)
    """
    __tablename__ = "jornadas_laborales"

    id = Column(Integer, primary_key=True, index=True)
    dia = Column(String(20), unique=True, nullable=False)
    horas_ordinarias = Column(Float, nullable=False, default=7.5)
    es_laborable = Column(Boolean, nullable=False, default=True)
    descripcion = Column(String(100), nullable=True)


class PlanAprobadoDetallado(Base):
    """
    Plan de Produccion Detallado con fechas sincronizadas de Cosecha, Siembra, Enraizamiento
    y Recepcion en Cuarto Frio, esquejes y camas proyectadas por variedad.
    """
    __tablename__ = "plan_aprobado_detallado"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    flor = Column(String(50), nullable=False, index=True)
    color = Column(String(50), nullable=True)
    variedad = Column(String(100), nullable=False, index=True)
    semana_cosecha = Column(String(20), nullable=False, index=True)
    semana_siembra = Column(String(20), nullable=False, index=True)
    semana_enraizamiento = Column(String(20), nullable=True, index=True)
    semana_recepcion = Column(String(20), nullable=True, index=True)
    esquejes = Column(Float, default=0.0)
    camas = Column(Float, default=0.0)


class PedidoConsolidado(Base):
    """
    Matriz consolidada de pedidos de material vegetal (esquejes requeridos) por semana de pedido
    y variedad, sincronizada con PedidoConsolidado_master.xlsx.
    """
    __tablename__ = "pedidos_consolidados"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    semana_pedido = Column(String(20), nullable=False, index=True)
    flor = Column(String(50), nullable=False, index=True)
    color = Column(String(50), nullable=True)
    variedad = Column(String(100), nullable=False, index=True)
    esquejes = Column(Float, default=0.0)


class DatalakeEjecucion(Base):
    """
    Registro historico consolidado de recepciones vs estimados proyectados de poscosecha.
    """
    __tablename__ = "datalake_ejecuciones"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    semana = Column(String(20), nullable=False, index=True)
    flor = Column(String(50), nullable=False, index=True)
    color = Column(String(50), nullable=True)
    variedad = Column(String(100), nullable=False, index=True)
    real_recepcionado = Column(Float, default=0.0)
    estimado_proyectado = Column(Float, default=0.0)
    balance_pct = Column(Float, default=0.0)
    fuente = Column(String(100), nullable=True)
    fecha_registro = Column(String(30), nullable=True)


class CancelacionSOP(Base):
    """
    Registro transaccional de cancelaciones S&OP validadas frente a buffer del 105%.
    """
    __tablename__ = "cancelaciones_sop"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    flor = Column(String(50), nullable=True)
    color = Column(String(50), nullable=True)
    variedad = Column(String(100), nullable=False, index=True)
    semana_cosecha = Column(String(20), nullable=True)
    semana_siembra = Column(String(20), nullable=True)
    semana_clavado = Column(String(20), nullable=True)
    semana_recepcion_frio = Column(String(20), nullable=True)
    semana_cancelacion = Column(String(20), nullable=True, index=True)
    ciclo_dias = Column(Integer, default=0)
    ciclo_max_dias = Column(Integer, default=0)
    severidad_sop = Column(String(50), default="Estándar")
    accion_operativa = Column(String(100), nullable=True)
    motivo_gobernanza = Column(String(255), nullable=True)
    descontar_plano = Column(Boolean, default=True)
    camas_libres_campo = Column(Float, default=0.0)
    cumplimiento_fc_pct = Column(Float, default=0.0)
    fasttrack_hombro = Column(String(50), default="Estándar")
    esquejes_confirmados = Column(Integer, default=0)
    camas_a_cancelar = Column(Integer, default=0)
    esquejes_a_cancelar = Column(Integer, default=0)
    esquejes_restantes = Column(Integer, default=0)
    tallos_plan = Column(Float, default=0.0)
    plan_piso_95 = Column(Float, default=0.0)
    plan_con_buffer_105 = Column(Float, default=0.0)
    tallos_forecast = Column(Float, default=0.0)
    excedente_color_neto = Column(String(100), nullable=True)
    excedente_tallos = Column(Float, default=0.0)
    excedente_bruto = Column(Float, default=0.0)
    deficit_hombro_protegido = Column(Float, default=0.0)
    aprovechamiento_pct = Column(Float, default=0.0)
    finca_cumplimiento_pct = Column(Float, default=0.0)
    finca_margen_tallos = Column(Float, default=0.0)
    gobernanza_riesgo = Column(String(50), nullable=True)
    es_segura = Column(Boolean, default=True)
    motivo = Column(String(255), nullable=True)
    estado = Column(String(50), default="VIGENTE")


class PedidoExtemporaneoSOP(Base):
    """
    Registro transaccional de pedidos extemporáneos reactivos en ventana cerrada (<24w).
    """
    __tablename__ = "pedidos_extemporaneos_sop"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    flor = Column(String(50), nullable=True)
    color = Column(String(50), nullable=True)
    variedad = Column(String(100), nullable=False, index=True)
    semana_cosecha = Column(String(20), nullable=True)
    semana_siembra = Column(String(20), nullable=True)
    semana_clavado = Column(String(20), nullable=True)
    semana_recepcion_frio = Column(String(20), nullable=True)
    semana_pedido = Column(String(20), nullable=True, index=True)
    ciclo_dias = Column(Integer, default=0)
    ciclo_max_dias = Column(Integer, default=0)
    camas_5200 = Column(Integer, default=0)
    esquejes = Column(Integer, default=0)
    camas_libres_suelo = Column(Float, default=0.0)
    camas_ocupadas_suelo = Column(Float, default=0.0)
    gobernanza_capacidad = Column(String(100), nullable=True)
    requiere_sustitucion = Column(Boolean, default=False)
    fasttrack_hombro = Column(String(50), default="Estándar")
    tallos_plan = Column(Float, default=0.0)
    plan_piso_95 = Column(Float, default=0.0)
    tallos_forecast = Column(Float, default=0.0)
    balance_color_neto = Column(String(100), nullable=True)
    deficit_tallos = Column(Float, default=0.0)
    deficit_bruto = Column(Float, default=0.0)
    excedente_hombro_absorbido = Column(Float, default=0.0)
    aprovechamiento_pct = Column(Float, default=0.0)
    plantas_teoricas = Column(Integer, default=0)
    estandar_cama = Column(String(20), default="5,200")
    metodo_curva = Column(String(100), nullable=True)
    motivo = Column(String(255), nullable=True)
    estado = Column(String(50), default="VIGENTE")


class VariedadINV(Base):
    """
    Ficha Técnica de Variedades Evaluadas para Comités INV.
    Persistencia 100% relacional en SQLite SSOT.
    """
    __tablename__ = "variedades_inv"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    flor = Column(String(50), nullable=False, index=True)
    color = Column(String(50), nullable=True, index=True)
    variedad = Column(String(100), nullable=False, unique=True, index=True)
    aprovechamiento = Column(Float, default=0.80)
    dia_inicio = Column(Integer, default=0)
    dia_pico = Column(Integer, default=0)
    dias_ciclo = Column(Float, default=0.0)
    span_dias = Column(Float, nullable=True)
    dias_desb = Column(Integer, default=0)
    desb_corte = Column(Float, nullable=True)
    corte_luz = Column(Float, default=16.0)
    dia_siembra = Column(String(50), nullable=True)
    fecha_actualizacion = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class RolUsuario(str, enum.Enum):
    ADMINISTRADOR = "Administrador"
    PLANEADOR = "Planeador"
    OPERADOR = "Operador"


class Usuario(Base):
    """
    Modelo de Usuario para Autenticación Corporativa y Control de Acceso Basado en Roles (RBAC).
    """
    __tablename__ = "usuarios"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    username = Column(String(50), unique=True, nullable=False, index=True)
    nombre_completo = Column(String(100), nullable=False)
    email = Column(String(100), nullable=True)
    password_hash = Column(String(255), nullable=False)
    rol = Column(String(50), nullable=False, default="Operador")
    sede_codigo = Column(String(30), nullable=False, default="ALL")
    activo = Column(Boolean, nullable=False, default=True)
    ultimo_login = Column(String(30), nullable=True)
    creado_en = Column(String(30), nullable=True)
    session_jti = Column(String(64), nullable=True)


class AuditoriaEventoSOP(Base):
    """
    Bitácora Transaccional e Historial Inmutable de Auditoría S&OP (RBAC y Operaciones Maestras).
    Persistida al 100% en la tabla relacional 'auditoria_eventos_sop' (SQLite SSOT).
    """
    __tablename__ = "auditoria_eventos_sop"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    usuario = Column(String(50), nullable=False, index=True)
    nombre = Column(String(100), nullable=False)
    rol = Column(String(50), nullable=False)
    evento = Column(String(200), nullable=False)
    estado_cuenta = Column(String(50), default="Habilitada")
    fecha_hora = Column(String(30), nullable=False, default=lambda: datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    terminal = Column(String(100), default="127.0.0.1 (Localhost)")
    estado_token = Column(String(50), default="Token Activo")
    cifrado = Column(String(50), default="Bcrypt (12 rounds)")


# =========================================================================
# FASE 3.0 — ETAPA 1: RECEPCIÓN DIARIA, SNAPSHOTS PER4 Y CORTE BIOLÓGICO
# =========================================================================

class RecepcionDiariaPoscosecha(Base):
    """
    Registro diario granular de tallos recepcionados en poscosecha por bloque y variedad.
    Garantiza idempotencia total mediante restricción UNIQUE(fecha, bloque, variedad).
    """
    __tablename__ = "recepcion_diaria_poscosecha"
    __table_args__ = (
        UniqueConstraint('fecha', 'bloque', 'variedad', name='uq_recep_fecha_bloque_var'),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    fecha = Column(String(10), nullable=False, index=True) # YYYY-MM-DD
    semana_iso = Column(String(10), nullable=False, index=True) # ej. S202646
    dia_semana = Column(Integer, nullable=False) # 0=Lun .. 6=Dom
    bloque = Column(String(20), nullable=False) # 01..06
    variedad = Column(String(100), nullable=False)
    tallos = Column(Integer, nullable=False)
    fuente_archivo = Column(String(255), nullable=True)
    fecha_carga = Column(DateTime, default=datetime.utcnow)


class RecepcionDiariaCama(Base):
    """
    Registro diario granular por cama física (Bloque + Cama Id A/B + Variedad + Fecha).
    Cada registro con lado A o B representa 1.0 cama física completa.
    Garantiza idempotencia estricta mediante UNIQUE(bloque, cama_id, variedad, fecha).
    """
    __tablename__ = "recepcion_diaria_cama"
    __table_args__ = (
        UniqueConstraint("bloque", "cama_id", "variedad", "fecha", name="uq_recep_cama_bloque_cid_var_fecha"),
        Index("ix_recep_cama_var_fecha", "variedad", "fecha"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    fecha = Column(String(10), nullable=False, index=True)          # YYYY-MM-DD
    semana_iso = Column(String(10), nullable=False, index=True)     # SYYYYWW
    dia_semana = Column(Integer, nullable=False)                    # 0=Lun .. 6=Dom
    bloque = Column(String(10), nullable=False, index=True)         # '01'..'06'
    cama_id = Column(String(10), nullable=False, index=True)        # '063 B', '065 A'
    variedad = Column(String(100), nullable=False, index=True)
    tallos = Column(Integer, nullable=False)
    cama_valida_maestro = Column(Integer, nullable=False, default=1)
    fuente_archivo = Column(String(255), nullable=True)
    fecha_carga = Column(DateTime, default=datetime.utcnow)


class SnapshotProyeccionPER4(Base):
    """
    Fotografía congelada de proyecciones S&OP a 4 semanas (W+4) para calibración de exactitud PER4.
    """
    __tablename__ = "snapshots_proyeccion_per4"
    __table_args__ = (
        UniqueConstraint('semana_corte', 'semana_objetivo', 'variedad', name='uq_snap_per4_corte_obj_var'),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    semana_corte = Column(String(10), nullable=False, index=True)
    semana_objetivo = Column(String(10), nullable=False, index=True)
    variedad = Column(String(100), nullable=False, index=True)
    tallos_proyectados = Column(Integer, nullable=False)
    origen = Column(String(50), default="M03_AUTO")
    estado_cierre = Column(String(20), default="PROVISIONAL")
    fecha_snapshot = Column(DateTime, default=datetime.utcnow)
    ultima_actualizacion = Column(DateTime, default=datetime.utcnow)


class PerfilBiologicoCorteDiario(Base):
    """
    Distribución biológica porcentual empírica de cosecha diaria para semanas normales (6D)
    y semanas con Lunes Festivo Ley Emiliani (5D).
    """
    __tablename__ = "perfil_biologico_corte_diario"

    regimen = Column(String(30), primary_key=True) # NORMAL_6D, LUNES_FESTIVO_5D
    dia_semana = Column(Integer, primary_key=True) # 0..6
    peso_pct = Column(Float, nullable=False)
    n_semanas = Column(Integer, nullable=False)
    fecha_actualizacion = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


# =========================================================================
# FASE 3.0 — ETAPA 2: TELEMETRÍA AGROCLIMÁTICA POR SEDE Y MOTOR HÍBRIDO ML
# =========================================================================

class ClimaDiarioSede(Base):
    """
    Datos agroclimáticos diarios parametrizados por Sede (Open-Meteo API).
    Incluye grados-día (GDD), radiación solar acumulada, precipitación, humedad y amplitud térmica.
    """
    __tablename__ = "clima_diario_sede"

    sede_id = Column(String(20), primary_key=True, default="CH")
    fecha = Column(String(10), primary_key=True) # YYYY-MM-DD
    semana_iso = Column(String(10), nullable=False, index=True) # SYYYYWW
    temp_max = Column(Float, nullable=True)
    temp_min = Column(Float, nullable=True)
    temp_media = Column(Float, nullable=True)
    gdd_base = Column(Float, nullable=True)
    radiacion_mj = Column(Float, nullable=True)
    precipitacion_mm = Column(Float, nullable=True)
    humedad_relativa = Column(Float, nullable=True)
    amplitud_termica = Column(Float, nullable=True)
    tipo_dato = Column(String(20), default="HISTORICO") # HISTORICO o PRONOSTICO
    fecha_sync = Column(DateTime, default=datetime.utcnow)


class MLModeloMetadata(Base):
    """
    Metadatos reales y trazabilidad del modelo de Machine Learning híbrido.
    Almacena el estado ('CALIBRADO' o 'PENDIENTE_INGESTA'), métricas de backtesting,
    y pesos reales de importancia de variables calculados en SQLite sin hardcoding.
    """
    __tablename__ = "ml_modelo_metadata"

    id = Column(Integer, primary_key=True, autoincrement=True)
    estado = Column(String(50), nullable=False, default="CALIBRADO")
    sede_id = Column(String(20), default="CH")
    wape_bio_backtest = Column(Float, nullable=True)
    wape_ml_backtest = Column(Float, nullable=True)
    mejora_precision_pct = Column(Float, nullable=True)
    total_skus_proyectados = Column(Integer, default=0)
    semanas_evaluadas_backtest = Column(Integer, default=0)
    drivers_json = Column(Text, nullable=True)
    semana_clima_referencia = Column(String(10), nullable=True)
    gdd_semanal_ref = Column(Float, nullable=True)
    radiacion_semanal_ref = Column(Float, nullable=True)
    lluvia_semanal_ref = Column(Float, nullable=True)
    rolling_metrics_json = Column(Text, nullable=True)
    fecha_entrenamiento = Column(DateTime, default=datetime.utcnow)


class MLPrediccionesHibridas(Base):
    """
    Pronósticos híbridos fenológico-climáticos generados por Gradient Boosting (Poisson/Quantile).
    Contiene la proyección central P50 y el intervalo de riesgo biológico (P10 - P90).
    """
    __tablename__ = "ml_predicciones_hibridas"

    # DECISIÓN SOP-LOGIC-06 (aprobada): la PK se mantiene en (semana_iso, variedad) y NO incluye
    # sede_id. El aislamiento entre fincas se garantiza por el modelo multi-BD (una BD por finca),
    # por lo que dos sedes no coexisten en la misma tabla y el upsert no se pisa. `sede_id` queda
    # como etiqueta/índice para el filtro de Balance. Si en el futuro varias sedes compartieran BD,
    # habría que elevar sede_id a clave primaria.
    semana_iso = Column(String(10), primary_key=True)
    variedad = Column(String(100), primary_key=True)
    sede_id = Column(String(16), nullable=True, default="CH", index=True)
    tallos_biologico = Column(Integer, nullable=False)
    tallos_ml_p50 = Column(Integer, nullable=False)
    tallos_ml_p10 = Column(Integer, nullable=False)
    tallos_ml_p90 = Column(Integer, nullable=False)
    factor_ajuste_ml = Column(Float, nullable=False)
    wape_bio_backtest = Column(Float, nullable=True)
    wape_ml_backtest = Column(Float, nullable=True)
    fecha_entrenamiento = Column(DateTime, default=datetime.utcnow)


class CicloPiloto(Base):
    """
    Registro maestro de ciclos de camas piloto para validación fenológica,
    calibración de curvas y auditoría agronómica de pérdidas.
    """
    __tablename__ = "ciclos_piloto"

    id = Column(Integer, primary_key=True, autoincrement=True)
    sede_id = Column(String(10), nullable=False, default="CH", index=True)
    bloque = Column(String(10), nullable=False, index=True)
    lado = Column(String(5), nullable=False)
    cama = Column(Integer, nullable=False)
    variedad = Column(String(100), nullable=False, index=True)
    fecha_siembra = Column(String(20), nullable=False)
    numero_plantas = Column(Integer, nullable=False)
    densidad_siembra = Column(Float, nullable=True)
    fecha_desbotone = Column(String(20), nullable=True)
    fecha_inicio_produccion = Column(String(20), nullable=True)
    dias_a_desbotone = Column(Integer, nullable=True)
    dias_a_inicio_corte = Column(Integer, nullable=True)
    estado = Column(String(50), default="Terminado")
    origen_captura = Column(String(50), default="EXCEL_PILOTO")
    observaciones = Column(Text, nullable=True)
    fecha_carga = Column(DateTime, default=datetime.utcnow)

    cortes = relationship("CicloPilotoCorte", back_populates="ciclo", cascade="all, delete-orphan")
    perdidas = relationship("CicloPilotoPerdida", back_populates="ciclo", cascade="all, delete-orphan")


class CicloPilotoCorte(Base):
    """Extracción real de tallos comerciales por corte semanal (Corte 1 a Corte 15)."""
    __tablename__ = "ciclos_piloto_cortes"

    ciclo_id = Column(Integer, ForeignKey("ciclos_piloto.id", ondelete="CASCADE"), primary_key=True)
    numero_corte = Column(Integer, primary_key=True)
    tallos_comerciales = Column(Integer, nullable=False, default=0)
    fecha_registro = Column(String(20), nullable=True)

    ciclo = relationship("CicloPiloto", back_populates="cortes")


class CicloPilotoPerdida(Base):
    """Pérdidas cualitativas por ciclo en las 13 causales oficiales."""
    __tablename__ = "ciclos_piloto_perdidas"

    ciclo_id = Column(Integer, ForeignKey("ciclos_piloto.id", ondelete="CASCADE"), primary_key=True)
    causal = Column(String(100), primary_key=True)
    tallos_perdidos = Column(Integer, nullable=False, default=0)

    ciclo = relationship("CicloPiloto", back_populates="perdidas")


class RolPermiso(Base):
    """
    Catálogo dinámico de Roles RBAC y sus módulos permitidos (SSOT en SQLite).
    """
    __tablename__ = "roles_permisos"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    nombre = Column(String(50), unique=True, nullable=False, index=True)
    descripcion = Column(String(200), nullable=True)
    modulos_json = Column(Text, nullable=False, default="[]")
    es_sistema = Column(Boolean, nullable=False, default=False)
    creado_en = Column(String(30), nullable=True)


class PlanoEnraizamientoCongelado(Base):
    """Snapshot inmutable del Plano Operativo de Enraizamiento por semana."""
    __tablename__ = "plano_enraizamiento_congelado"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    semana_enraizamiento = Column(String(20), unique=True, nullable=False, index=True)
    semana_siembra_label = Column(String(20), nullable=True)
    semana_cosecha_label = Column(String(20), nullable=True)
    temporada = Column(String(50), nullable=True)
    kpis_json = Column(Text, nullable=False, default="{}")
    plano_json = Column(Text, nullable=False, default="[]")
    resumen_diario_json = Column(Text, nullable=False, default="[]")
    resumen_mano_obra_json = Column(Text, nullable=False, default="{}")
    congelado_por = Column(String(100), nullable=True)
    fecha_congelado = Column(String(30), nullable=True)


class PresupuestoProduccion(Base):
    """
    Presupuesto Anual de Producción (Cp_IngresoSemana) por semana ISO y Holiday (SSOT en SQLite).
    """
    __tablename__ = "presupuesto_produccion"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    anio = Column(Integer, nullable=False, index=True)
    semana_num = Column(Integer, nullable=False)
    semana_iso = Column(String(10), unique=True, nullable=False, index=True)
    fechas = Column(String(40), nullable=True)
    holiday = Column(String(60), nullable=False, default="Everyday")
    area_productiva_m2 = Column(Float, nullable=False, default=61878.0)
    unidades_semana = Column(Float, nullable=False, default=0.0)
    unids_m2p = Column(Float, nullable=False, default=0.0)
    dumps_presupuesto = Column(Float, nullable=False, default=0.0)
    mes = Column(String(10), nullable=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
