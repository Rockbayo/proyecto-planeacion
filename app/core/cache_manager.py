"""
Bus Central de Invalidación Reactiva de Caché Inter-Módulos S&OP.
Garantiza sincronización en 0 segundos entre módulos tras cualquier operación de escritura/commit.
"""

import logging
from app.core.config_provider import invalidate_config_cache

logger = logging.getLogger(__name__)


def invalidate_all_sop_caches() -> None:
    """
    Invalida de forma reactiva todas las memorias intermedias y cachés S&OP:
    - invalidate_config_cache(): Fuerza la recarga de TenantBrandConfig, SedeConfig y Gobernanza en SQLite.
    - limpiar_cache_curvas_dinamicas(): Limpia el caché de curvas en memoria.
    Permite que cualquier cambio persistido en la base de datos se refleje de inmediato (0s de latencia).
    """
    try:
        invalidate_config_cache()
        logger.info("[CACHE_BUS] invalidate_config_cache() ejecutado con éxito.")
    except Exception as e:
        logger.warning(f"[CACHE_BUS] Advertencia al invalidar config_cache: {e}")

    try:
        from app.services.forecast_service import limpiar_cache_curvas_dinamicas
        from app.services.mva_service import limpiar_cache_forecast_3_tramos
        limpiar_cache_curvas_dinamicas()
        limpiar_cache_forecast_3_tramos()
    except Exception as e:
        logger.warning(f"[CACHE_BUS] Advertencia al limpiar cachés de forecast: {e}")
