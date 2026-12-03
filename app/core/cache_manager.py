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
    1. st.cache_data.clear(): Limpia datos cacheados en Dashboard M01, Calibración M02, Balance M03 y Pedidos M06 (si Streamlit está activo).
    2. invalidate_config_cache(): Fuerza la recarga de TenantBrandConfig, SedeConfig y Gobernanza en SQLite.
    Permite que cualquier cambio persistido en la base de datos se refleje de inmediato (0s de latencia).
    """
    try:
        import streamlit as st
        st.cache_data.clear()
        logger.info("[CACHE_BUS] st.cache_data.clear() ejecutado con éxito.")
    except ImportError:
        pass
    except Exception as e:
        logger.warning(f"[CACHE_BUS] Advertencia al limpiar st.cache_data: {e}")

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
