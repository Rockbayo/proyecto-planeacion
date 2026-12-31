"""Fachada de compatibilidad para enraizamiento_service (modularizado en app/services/enraizamiento/)."""
from app.core.database import SessionLocal  # noqa: F401
from app.services.ocupacion_service import obtener_dimensiones_camas_bloques  # noqa: F401
from app.services.enraizamiento.helpers import (  # noqa: F401
    BANDEJAS_POR_CAMA_ESTANDAR,
    CAVIDADES_POR_BANDEJA,
    DIAS_PERMANENCIA_BANCO,
    ESQUEJES_POR_CAMA_ESTANDAR,
    HORAS_JORNADA,
    HORAS_JORNADA_TEMPORADA,
    MAX_EXCESO_PLAN_PCT,
    MINIMO_COMPENSACION_ESQUEJES,
    RENDIMIENTO_APRENDIZAJE,
    RENDIMIENTO_NORMAL,
    RENDIMIENTO_REFUERZO,
    SEMANAS_ENRAIZAMIENTO,
    TOLERANCIA_MAX_PLAN_PCT,
    TOLERANCIA_MAX_PLAN_SOP,
    TOTAL_HORAS_SEMANA_ESTANDAR,
    TOTAL_HORAS_SEMANA_TEMPORADA,
    UMBRAL_DIFERENCIA_DESPRECIABLE,
    _safe_int,
    calcular_bandejas_redondeadas,
    calcular_dia_tentativo_enraizamiento,
    calcular_esquejes_efectivos_clavar,
    calcular_estado_disponibilidad,
    calcular_semana_siembra_desde_enraizamiento,
    calcular_transferencia_compensacion,
    cargar_temporadas_config,
    clasificar_temporada_semana,
    logger,
    modular_esquejes_cama_completa,
    normalizar_codigo_semana,
    obtener_catalogo_variedades_enraizamiento,
    obtener_tolerancia_sobrecupo_sop,
    prog_plano_por_variedad,
    construir_libro_plan_sin_cubrir,
    construir_fenologia_map,
    restar_semanas_iso,
    sumar_semanas_iso,
)
from app.services.enraizamiento.cierre_policy import (  # noqa: F401
    _PLANO_CONGELADO_TABLE_READY,
    eliminar_plano_congelado,
    ensure_plano_congelado_table,
    es_semana_aprobada,
    guardar_plano_congelado,
    obtener_plano_congelado,
    reabrir_semana_aprobada,
    verificar_bloqueo_semana_anterior,
)
from app.services.enraizamiento.sync_plan import (  # noqa: F401
    aplicar_corrimiento_fenologico_a_plan,
    asegurar_sincronizacion_pedido_y_plan_detallado,
    sincronizar_plan_detallado_con_inventario_ajustado,
)
from app.services.enraizamiento.mano_obra import (  # noqa: F401
    calcular_mano_obra_enraizamiento,
    listar_meses_proyeccion_mo,
    proyectar_mano_obra_semanal,
)
from app.services.enraizamiento.comparativos_camas import (  # noqa: F401
    obtener_datos_comparativos_enraizamiento_y_camas,
)
from app.services.enraizamiento.plano_pdf import (  # noqa: F401
    generar_pdf_plano_enraizamiento,
    generar_pdf_proyeccion_mano_obra,
)
from app.services.enraizamiento.plano_service import (  # noqa: F401
    aplicar_nivelacion_autonoma_sop,
    generar_plano_enraizamiento_semanal,
    nivelar_distribucion_diaria,
    obtener_semanas_enraizamiento_disponibles,
)
from app.services.enraizamiento.recepcion_repo import (  # noqa: F401
    _obtener_reprogramados_semana_anterior,
    absorber_excedentes_inventario_a_campo,
    cargar_inventario_lunes,
    cargar_inventario_recepcion,
    ejecutar_compensacion_inventario,
    guardar_inventario_lunes,
    guardar_inventario_recepcion,
    precargar_inventario_desde_plano,
)
from app.services.enraizamiento.ejecucion_tx import (  # noqa: F401
    aprobar_ejecucion_y_descontar_inventario,
    cargar_ejecucion_real,
    cargar_historico_enraizamiento,
    guardar_correccion_historica,
    guardar_ejecucion_real,
    precargar_ejecucion_desde_plano,
)
