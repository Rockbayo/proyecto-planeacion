"""
Bus Central de Invalidación Reactiva de Caché Inter-Módulos S&OP.
Garantiza sincronización en 0 segundos entre módulos tras cualquier operación de escritura/commit.
"""

import logging
from app.core.config_provider import invalidate_config_cache

logger = logging.getLogger(__name__)


def invalidate_admin_caches() -> None:
    """Invalida únicamente las cachés administrativas (usuarios y RBAC) sin afectar cálculos analíticos."""
    try:
        from api.routers.admin_router import limpiar_cache_admin
        limpiar_cache_admin()
        logger.info("[CACHE_BUS] invalidate_admin_caches() ejecutado con éxito.")
    except Exception as e:
        logger.warning(f"[CACHE_BUS] Advertencia al limpiar caché admin: {e}")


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
        from app.services.ocupacion_service import limpiar_cache_ocupacion
        from app.services.fenologia_service import limpiar_cache_fenologia
        limpiar_cache_curvas_dinamicas()
        limpiar_cache_forecast_3_tramos()
        limpiar_cache_ocupacion()
        limpiar_cache_fenologia()
    except Exception as e:
        logger.warning(f"[CACHE_BUS] Advertencia al limpiar cachés de forecast/ocupación/fenología: {e}")

    try:
        from api.routers.m01_m03_router import limpiar_cache_dashboard, limpiar_cache_m02_m03
        from app.services.capacidad_service import limpiar_cache_capacidad
        from api.routers.enraizamiento_router import limpiar_cache_enraizamiento
        from api.routers.pedido_mva_router import limpiar_cache_mva
        from api.routers.corte_curvas_actas_router import limpiar_cache_corte_curvas_actas
        limpiar_cache_dashboard()
        limpiar_cache_m02_m03()
        limpiar_cache_capacidad()
        limpiar_cache_enraizamiento()
        limpiar_cache_mva()
        limpiar_cache_corte_curvas_actas()
        invalidate_admin_caches()
    except Exception as e:
        logger.warning(f"[CACHE_BUS] Advertencia al limpiar cachés de routers S&OP: {e}")
