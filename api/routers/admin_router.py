from fastapi import APIRouter
from datetime import datetime
import io
import json
import logging
import os
import threading
import time
from typing import Any, Optional
from fastapi import Body, Depends, File, HTTPException, Query, UploadFile
import pandas as pd
from sqlalchemy.orm import Session
from app.core.database import get_db, get_db_ch
from app.models.models import PresupuestoProduccion, Siembra, Usuario, Variedad
from app.services.auditoria_service import obtener_historial_auditoria
from app.services.ocupacion_service import obtener_config_capacidad
from app.services.recepcion_diaria_service import (
    importar_siembras_historicas_excel,
)
from app.services.variedad_service import procesar_archivos_variedades

logger = logging.getLogger("sop.api")
from api.deps import (
    _clean_val,
    _current_actor,
    _parse_num,
    _resolve_logo_path,
)

router = APIRouter()

_PARAMETRIZACION_CACHE: dict[tuple[str, str, str], tuple[float, dict]] = {}
_USUARIOS_CACHE: dict[str, tuple[float, dict]] = {}
_ADMIN_LOCK = threading.Lock()
_ADMIN_TTL_SEC = 120.0
_USUARIOS_TTL_SEC = 30.0


def limpiar_cache_admin() -> None:
    """Invalida el caché en memoria de Parametrización, Gobernanza y Usuarios."""
    with _ADMIN_LOCK:
        _PARAMETRIZACION_CACHE.clear()
        _USUARIOS_CACHE.clear()


@router.get("/api/parametrizacion")
def get_parametrizacion(sede: Optional[str] = Query(None), db: Session = Depends(get_db)):
    from app.core.config_provider import get_config
    from app.models.config_models import EspecieCultivoConfig
    from app.models.models import (
        JornadaLaboral, MaestroCamaFisica, PlanAprobado, PedidoConsolidado,
        HistoricoCurva, EjecucionEnraizamiento, AuditoriaEventoSOP, RolPermiso,
    )

    from app.core.database import db_sede_key
    actor_name = str(_current_actor()[0] or "")
    sede_key = (sede or "").strip().upper()
    cache_key = (db_sede_key(db), sede_key, actor_name)
    now = time.monotonic()
    with _ADMIN_LOCK:
        hit = _PARAMETRIZACION_CACHE.get(cache_key)
        if hit and (now - hit[0]) < _ADMIN_TTL_SEC:
            return hit[1]

    cfg = obtener_config_capacidad(db=db)
    gc = get_config(db)
    b = gc.brand
    s0 = gc.sedes.get(sede_key) if (sede_key and sede_key in gc.sedes) else next(iter(gc.sedes.values()), None)
    if s0 is None:
        raise HTTPException(status_code=404, detail="No hay sedes configuradas en el sistema.")
    g = gc.gobernanza

    from app.core.normalizers import (
        CANONICAL_V2_VOCABULARY,
        obtener_preferencias_tema,
        obtener_perfil_whitelabel,
    )

    theme_prefs = obtener_preferencias_tema()
    wl = obtener_perfil_whitelabel()
    logo_disponible = False if wl["disable_proprietary_logo"] else bool(_resolve_logo_path(b.logo_path))
    brand_dict = {
        "razon_social": wl["nombre_comercial"] or b.razon_social,
        "nombre_comercial": wl["nombre_comercial"] or b.nombre_comercial,
        "app_title": wl["app_title"] or b.app_title,
        "app_subtitle": wl["app_subtitle"] or b.app_subtitle,
        "app_version": b.app_version,
        "monogram": wl["monogram"] or b.monogram,
        "logo_path": "" if wl["disable_proprietary_logo"] else (b.logo_path or ""),
        "logo_disponible": logo_disponible,
        "copyright_text": f"© 2026 {wl['nombre_comercial'] or 'Regional Planning'}" if wl["white_label_active"] else b.copyright_text,
        "unidad_area": b.unidad_area,
        "unidad_propagacion": b.unidad_propagacion,
        "unidad_cosecha": b.unidad_cosecha,
        "unidad_envase": b.unidad_envase,
        "brand_accent_locked": not wl["white_label_active"],
        "theme_mode": theme_prefs["theme_mode"],
        "palette": wl["palette_override"] or theme_prefs["palette"],
        "brand_profile": wl["profile"],
        "white_label_active": wl["white_label_active"],
        "cluster_fincas_total": wl["cluster_fincas_total"],
        "cluster_cultivos": wl["cluster_cultivos"],
    }
    from app.core.normalizers import resolver_semantic_role_especie

    cultivos_list = []
    for c in db.query(EspecieCultivoConfig).order_by(EspecieCultivoConfig.id.asc()).all():
        sem_role, ibcs_tier = resolver_semantic_role_especie(c.nombre, bool(c.activa))
        cultivos_list.append({
            "id": c.id,
            "nombre": c.nombre,
            "color_hex": c.color_hex,
            "tipo_ciclo": str(getattr(c, "tipo_ciclo", "ciclo_corto") or "ciclo_corto"),
            "unidad_produccion": str(getattr(c, "unidad_produccion", "tallos") or "tallos"),
            "granularidad_curva": str(getattr(c, "granularidad_curva", "diaria") or "diaria"),
            "dias_preparacion_cama": int(getattr(c, "dias_preparacion_cama", 3) if getattr(c, "dias_preparacion_cama", None) is not None else 3),
            "temp_base_gdd": float(getattr(c, "temp_base_gdd", 10.0) if getattr(c, "temp_base_gdd", None) is not None else 10.0),
            "pct_fase_vegetativa": float(getattr(c, "pct_fase_vegetativa", 0.62) if getattr(c, "pct_fase_vegetativa", None) is not None else 0.62),
            "semantic_role": sem_role,
            "ibcs_tier": ibcs_tier,
            "activa": bool(c.activa),
            "densidad_estandar": float(c.densidad_estandar or 5200),
            "densidad_ponderada_plantas": float(c.densidad_ponderada_plantas or 4639),
            "densidad_ponderada_esquejes": float(c.densidad_ponderada_esquejes or 4871),
            "cavidades_por_bandeja": int(c.cavidades_por_bandeja or 112),
            "bandejas_por_cama": float(c.bandejas_por_cama or 46),
            "dias_ciclo": int(c.dias_ciclo or 84),
            "semanas_a_cosecha": int(c.semanas_a_cosecha or 11),
            "dia_pico": int(c.dia_pico or 70),
            "dias_desbotone": int(c.dias_desbotone or 35),
            "semanas_enraizamiento": int(c.semanas_enraizamiento or 3),
            "alpha_calibrado": float(c.alpha_calibrado or 1.0),
            "num_ciclos_calibrado": int(c.num_ciclos_calibrado or 6),
            "wape_pct": float(c.wape_pct) if c.wape_pct is not None else None,
        })

    is_ch = str(s0.codigo or "").strip().upper() == "CH"
    def _num_or_none(val, ch_default: float | None = None, as_int: bool = False):
        if val is not None:
            return int(val) if as_int else float(val)
        if is_ch and ch_default is not None:
            return int(ch_default) if as_int else float(ch_default)
        return None

    sede_dict = {
        "codigo": s0.codigo,
        "nombre": s0.nombre,
        "finca_grupo": str(getattr(s0, "finca_grupo", "Principal") or "Principal"),
        "tipo_cultivo": str(getattr(s0, "tipo_cultivo", "ciclo_corto") or "ciclo_corto"),
        "camas_comerciales_actual": float(s0.camas_comerciales_actual if s0.camas_comerciales_actual is not None else (1168 if is_ch else 0)),
        "camas_comerciales_reducida": float(s0.camas_comerciales_reducida if s0.camas_comerciales_reducida is not None else (1128 if is_ch else 0)),
        "camas_inv": float(s0.camas_inv if s0.camas_inv is not None else (48 if is_ch else 0)),
        "semana_corte_reduccion": _num_or_none(s0.semana_corte_reduccion, 202648 if is_ch else None, as_int=True),
        "camas_reducidas": float(s0.camas_reducidas if s0.camas_reducidas is not None else (48 if is_ch else 0)),
        "naves_reducidas": int(s0.naves_reducidas if s0.naves_reducidas is not None else (6 if is_ch else 0)),
        "area_productiva_actual_m2": float(s0.area_productiva_actual_m2 if s0.area_productiva_actual_m2 is not None else (64878 if is_ch else 0)),
        "area_productiva_reducida_m2": float(s0.area_productiva_reducida_m2 if s0.area_productiva_reducida_m2 is not None else (62212 if is_ch else 0)),
        "ancho_cama_m": round(float(v), 4) if (v := _num_or_none(s0.ancho_cama_m, 1.2 if is_ch else None)) is not None else None,
        "largo_cama_m": round(float(v), 4) if (v := _num_or_none(s0.largo_cama_m, 30.0 if is_ch else None)) is not None else None,
        "area_neta_cama_m2": round(float(v), 4) if (v := _num_or_none(s0.area_neta_cama_m2, 36.0 if is_ch else None)) is not None else None,
        "meta_tallos_m2_anual": _num_or_none(s0.meta_tallos_m2_anual, 265.0 if is_ch else None),
        "plan_tallos_anual_default": _num_or_none(s0.plan_tallos_anual_default, 15800000 if is_ch else None),
        "ciclos_anuales_promedio": _num_or_none(s0.ciclos_anuales_promedio, 3.5 if is_ch else None),
        "ocupacion_min_optima_pct": _num_or_none(s0.ocupacion_min_optima_pct, 85.0 if is_ch else None),
        "ocupacion_max_optima_pct": _num_or_none(s0.ocupacion_max_optima_pct, 95.0 if is_ch else None),
        "capacidad_techo_pct": _num_or_none(s0.capacidad_techo_pct, 105.0 if is_ch else None),
        "pais": getattr(s0, "pais", "Colombia") or "Colombia",
        "departamento": getattr(s0, "departamento", "") or "",
        "municipio_ciudad": s0.municipio_ciudad or ("Ciudad Principal" if is_ch else ""),
        "latitud": round(float(v), 4) if (v := _num_or_none(s0.latitud, 4.86 if is_ch else None)) is not None else None,
        "longitud": round(float(v), 4) if (v := _num_or_none(s0.longitud, -74.06 if is_ch else None)) is not None else None,
        "timezone": s0.timezone or "America/Bogota",
    }

    festivos_list: Any = {}
    try:
        festivos_list = json.loads(g.festivos_json or "{}")
    except Exception as exc:
        logger.warning("Error parseando festivos_json: %s", exc)
        festivos_list = {}

    gob_dict = {
        "jornada_prop_estandar_h": float(g.jornada_prop_estandar_h or 42.0),
        "jornada_prop_temporada_h": float(g.jornada_prop_temporada_h or 47.0),
        "jornada_corte_estandar_h": float(g.jornada_corte_estandar_h or 41.5),
        "jornada_corte_temporada_h": float(g.jornada_corte_temporada_h or 46.5),
        "rend_prop_normal": float(g.rend_prop_normal or 2016),
        "rend_prop_refuerzo": float(g.rend_prop_refuerzo or 1700),
        "rend_prop_aprendizaje": float(g.rend_prop_aprendizaje or 1000),
        "rend_siembra_campo": float(g.rend_siembra_campo or 1700),
        "horizonte_corto_plazo_semanas": int(g.horizonte_corto_plazo_semanas or 13),
        "horizonte_mediano_plazo_semanas": int(g.horizonte_mediano_plazo_semanas or 24),
        "horizonte_largo_plazo_semanas": int(g.horizonte_largo_plazo_semanas or 52),
        "semanas_piedra": int(g.semanas_piedra or 24),
        "buffer_cap_pct": float(g.buffer_cap_pct or 105.0),
        "tolerancia_cancelacion_pct": float(g.tolerancia_cancelacion_pct or 5.0),
        "tolerancia_sobrecupo_pct": float(getattr(g, "tolerancia_sobrecupo_pct", 15.0) if getattr(g, "tolerancia_sobrecupo_pct", None) is not None else 15.0),
        "umbral_diferencia_despreciable": float(g.umbral_diferencia_despreciable or 500),
        "minimo_compensacion_esquejes": float(g.minimo_compensacion_esquejes or 5200),
        "alpha_global_default": float(g.alpha_global_default or 0.5),
        "iteraciones_calibracion": int(g.iteraciones_calibracion or 4000),
        "meta_wape_pct": float(getattr(g, "meta_wape_pct", 18.0) or 18.0),
        "festivos": festivos_list,
    }

    jornadas_list = [{
        "dia": j.dia,
        "horas_ordinarias": float(j.horas_ordinarias or 0),
        "es_laborable": bool(j.es_laborable),
        "descripcion": j.descripcion or "",
    } for j in db.query(JornadaLaboral).order_by(JornadaLaboral.id.asc()).all()]

    from app.services.presupuesto_service import ensure_presupuesto_table
    ensure_presupuesto_table(db)
    tablas_ssot = [
        {"entidad": "Catálogo Maestro de Variedades", "tabla": "variedades", "registros": db.query(Variedad).count(), "desc": "Tipos, colores y ciclos fenológicos"},
        {"entidad": "Infraestructura de Camas Físicas", "tabla": "maestro_camas_fisicas", "registros": db.query(MaestroCamaFisica).count(), "desc": "Distribución de bloques y capacidad de nave"},
        {"entidad": "Inventario Vivo de Siembras", "tabla": "siembras", "registros": db.query(Siembra).count(), "desc": "Siembras activas georreferenciadas en suelo"},
        {"entidad": "Plan Aprobado S&OP", "tabla": "plan_aprobado", "registros": db.query(PlanAprobado).count(), "desc": "Metas comerciales aprobadas por comité"},
        {"entidad": "Pedido Consolidado Master (MVA)", "tabla": "pedidos_consolidados", "registros": db.query(PedidoConsolidado).count(), "desc": "Compromisos consolidados de exportación"},
        {"entidad": "Presupuesto de Producción", "tabla": "presupuesto_produccion", "registros": db.query(PresupuestoProduccion).count(), "desc": "Metas semanales Cp_IngresoSemana por Holiday"},
        {"entidad": "Ejecución Semanal Enraizamiento", "tabla": "ejecucion_enraizamiento", "registros": db.query(EjecucionEnraizamiento).count(), "desc": "Trazabilidad operativa en propagación"},
        {"entidad": "Histórico de Curvas y Calibración", "tabla": "historico_curvas", "registros": db.query(HistoricoCurva).count(), "desc": "Parámetros fenológicos calibrados"},
        {"entidad": "Bitácora de Auditoría S&OP", "tabla": "auditoria_eventos_sop", "registros": db.query(AuditoriaEventoSOP).count(), "desc": "Eventos de trazabilidad SSOT"},
    ]

    roles_db = [r.nombre for r in db.query(RolPermiso).all()] or ["Administrador", "Planeador", "Operador"]
    from app.models.config_models import SedeConfig

    sedes = [{"codigo": s.codigo, "nombre": s.nombre} for s in db.query(SedeConfig).order_by(SedeConfig.id.asc()).all()]
    # Usuarios SIEMPRE desde CH (SEC-AUTH-01) con el mismo control de alcance que GET /api/usuarios
    # (SEC-AUTH-01b): un admin de sede X no ve cuentas de otras fincas, de ALL ni Super Admin.
    from app.core.database import unit_of_work as _uow_ch
    usuarios = []
    with _uow_ch("CH") as _ch_db:
        _actor_u, actor_is_super, actor_sede = _resolver_alcance_actor(_ch_db)
        for u in _ch_db.query(Usuario).order_by(Usuario.id.asc()).all():
            u_rol = str(getattr(u, "rol", "Operador"))
            u_sede = str(getattr(u, "sede_codigo", "ALL") or "ALL").upper()
            if not _puede_gestionar_usuario(actor_is_super, actor_sede, u_rol, u_sede):
                continue
            usuarios.append({
                "id": u.id,
                "username": u.username,
                "nombre": getattr(u, "nombre_completo", None) or u.username,
                "email": getattr(u, "email", "") or "",
                "rol": u_rol,
                "sede_codigo": u_sede,
                "activo": bool(getattr(u, "activo", True)),
            })

    from app.models.config_models import TemporadaFlorConfig
    TemporadaFlorConfig.__table__.create(bind=db.get_bind(), checkfirst=True)
    temporadas_flor = [{
        "id": t.id,
        "sede_codigo": t.sede_codigo,
        "especie_padre": t.especie_padre,
        "temporada": t.temporada,
        "semana_inicio": int(t.semana_inicio),
        "semana_fin": int(t.semana_fin),
        "domingo_activo": bool(t.domingo_activo),
        "color_hex": t.color_hex or "",
        "activa": bool(t.activa),
    } for t in db.query(TemporadaFlorConfig).order_by(TemporadaFlorConfig.especie_padre.asc(), TemporadaFlorConfig.semana_inicio.asc()).all()]

    pendientes_param: list[str] = []
    if sede_dict["meta_tallos_m2_anual"] is None:
        pendientes_param.append("Meta productividad (t/m²/año)")
    if sede_dict["ocupacion_min_optima_pct"] is None or sede_dict["ocupacion_max_optima_pct"] is None:
        pendientes_param.append("Rangos óptimos de ocupación (%)")
    if sede_dict["latitud"] is None or sede_dict["longitud"] is None:
        pendientes_param.append("Coordenadas climáticas (Open-Meteo)")
    if not temporadas_flor and not gc.get_temporadas():
        pendientes_param.append("Temporadas comerciales por Flor Padre")

    cultivos_activos_list = [c["nombre"] for c in cultivos_list if c.get("activa")]
    payload = _clean_val({
        "brand": brand_dict,
        "cultivos": cultivos_list,
        "cultivos_resumen": {
            "activos": len(cultivos_activos_list),
            "nombres": ", ".join(cultivos_activos_list) if cultivos_activos_list else "-",
        },
        "sede": sede_dict,
        "sedes": sedes,
        "temporadas_flor": temporadas_flor,
        "pendientes_parametrizacion": pendientes_param,
        "actor_is_super": actor_is_super,
        "gobernanza": gob_dict,
        "jornadas_laborales": jornadas_list,
        "tablas_ssot": tablas_ssot,
        "config_capacidad": cfg,
        "usuarios": usuarios,
        "roles_disponibles": roles_db,
        "maestros": {
            "total_variedades": db.query(Variedad).count(),
            "total_siembras": db.query(Siembra).count(),
            "total_pedidos": db.query(PedidoConsolidado).count(),
        },
        "variedades_maestro": [
            {
                "id": v.id,
                "nombre": v.nombre,
                "flor": v.flor,
                "color": v.color,
                "dias_ciclo": int(v.dias_ciclo or 0),
                "corte_luz": int(v.corte_luz or 0),
                "variedad_espejo": getattr(v, "variedad_espejo", None) or None,
                "activo": bool(v.activo),
            }
            for v in db.query(Variedad).order_by(Variedad.nombre.asc()).all()
        ],
        "theme_preferences": {
            **theme_prefs,
            "palette": wl["palette_override"] or theme_prefs["palette"],
            "brand_accent_locked": not wl["white_label_active"],
            "white_label_active": wl["white_label_active"],
            "vocabulary": CANONICAL_V2_VOCABULARY,
        },
    })
    with _ADMIN_LOCK:
        _PARAMETRIZACION_CACHE[cache_key] = (time.monotonic(), payload)
    return payload


@router.post("/api/parametrizacion/identidad")
def post_parametrizacion_identidad(payload: dict = Body(...), db: Session = Depends(get_db)):
    from app.models.config_models import TenantBrandConfig
    from app.core.cache_manager import invalidate_all_sop_caches
    from app.core.normalizers import guardar_preferencias_tema, obtener_preferencias_tema
    from app.services.auditoria_service import registrar_evento_auditoria

    b = db.query(TenantBrandConfig).first()
    if not b:
        raise HTTPException(status_code=404, detail="Configuración de marca no encontrada")
    for k in (
        "razon_social", "nombre_comercial", "app_title", "app_subtitle", "app_version",
        "monogram", "logo_path", "copyright_text", "unidad_area", "unidad_propagacion",
        "unidad_cosecha", "unidad_envase",
    ):
        if k in payload and payload[k] is not None:
            setattr(b, k, str(payload[k]))
    prefs = (
        guardar_preferencias_tema(payload.get("theme_mode"), payload.get("palette"))
        if ("theme_mode" in payload or "palette" in payload)
        else obtener_preferencias_tema()
    )
    db.commit()
    invalidate_all_sop_caches()
    registrar_evento_auditoria(db, *_current_actor(), f"Actualización Identidad y Marca ({b.nombre_comercial})")
    return _clean_val({"ok": True, **prefs})


@router.post("/api/parametrizacion/tema")
def post_parametrizacion_tema(payload: dict = Body(default={}), db: Session = Depends(get_db)):
    from app.core.cache_manager import invalidate_all_sop_caches
    from app.core.normalizers import guardar_preferencias_tema, obtener_perfil_whitelabel

    prefs = guardar_preferencias_tema(
        payload.get("theme_mode"),
        payload.get("palette"),
        payload.get("brand_profile"),
    )
    wl = obtener_perfil_whitelabel()
    invalidate_all_sop_caches()
    return _clean_val({
        "ok": True,
        **prefs,
        "white_label_active": wl["white_label_active"],
        "palette": wl["palette_override"] or prefs["palette"],
        "brand_accent_locked": not wl["white_label_active"],
    })


@router.get("/api/brand")
def get_public_brand(db: Session = Depends(get_db)):
    from app.models.config_models import SedeConfig, TenantBrandConfig
    from app.core.normalizers import obtener_preferencias_tema, obtener_perfil_whitelabel

    prefs = obtener_preferencias_tema()
    wl = obtener_perfil_whitelabel()
    b = db.query(TenantBrandConfig).first()
    sedes_map = {}
    try:
        for s in db.query(SedeConfig).filter(SedeConfig.activo == 1).all():
            sedes_map[str(s.codigo).upper()] = str(s.nombre)
    except Exception:
        pass
    if not b:
        return _clean_val({
            "razon_social": wl["nombre_comercial"] or "Empresa",
            "nombre_comercial": wl["nombre_comercial"] or "Sede Principal",
            "app_title": wl["app_title"] or "Planning S&OP",
            "app_subtitle": wl["app_subtitle"] or "Enterprise",
            "monogram": wl["monogram"] or "SP",
            "logo_disponible": False,
            "logo_path": "",
            "logo_url": "",
            "sedes_map": sedes_map,
            **prefs,
            "brand_accent_locked": not wl["white_label_active"],
            "palette": wl["palette_override"] or prefs["palette"],
            "brand_profile": wl["profile"],
            "white_label_active": wl["white_label_active"],
            "cluster_fincas_total": wl["cluster_fincas_total"],
            "cluster_cultivos": wl["cluster_cultivos"],
        })
    resolved_logo = None if wl["disable_proprietary_logo"] else _resolve_logo_path(b.logo_path)
    has_logo = bool(resolved_logo)
    ver = int(os.path.getmtime(resolved_logo)) if resolved_logo else 0
    return _clean_val({
        "razon_social": wl["nombre_comercial"] or b.razon_social,
        "nombre_comercial": wl["nombre_comercial"] or b.nombre_comercial,
        "app_title": wl["app_title"] or b.app_title,
        "app_subtitle": wl["app_subtitle"] or b.app_subtitle,
        "monogram": wl["monogram"] or b.monogram,
        "logo_disponible": has_logo,
        "logo_path": "" if wl["disable_proprietary_logo"] else (b.logo_path or ""),
        "logo_url": f"/api/parametrizacion/logo?v={ver}" if has_logo else "",
        "sedes_map": sedes_map,
        **prefs,
        "brand_accent_locked": not wl["white_label_active"],
        "palette": wl["palette_override"] or prefs["palette"],
        "brand_profile": wl["profile"],
        "white_label_active": wl["white_label_active"],
        "cluster_fincas_total": wl["cluster_fincas_total"],
        "cluster_cultivos": wl["cluster_cultivos"],
    })


@router.get("/api/parametrizacion/logo")
def get_parametrizacion_logo(db: Session = Depends(get_db)):
    from fastapi.responses import FileResponse
    from app.models.config_models import TenantBrandConfig

    b = db.query(TenantBrandConfig).first()
    resolved_logo = _resolve_logo_path(b.logo_path) if b else None
    if not resolved_logo:
        raise HTTPException(status_code=404, detail="Logotipo no configurado")
    return FileResponse(resolved_logo)


@router.post("/api/parametrizacion/logo")
async def post_parametrizacion_logo(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    from app.models.config_models import TenantBrandConfig
    from app.core.cache_manager import invalidate_all_sop_caches
    from app.services.auditoria_service import registrar_evento_auditoria

    fname = (file.filename or "logo.png").lower()
    ext = os.path.splitext(fname)[1]
    if ext not in (".png", ".jpg", ".jpeg", ".webp", ".svg"):
        raise HTTPException(status_code=400, detail="Formato no soportado. Use .png, .jpg, .webp o .svg")
    content = await file.read()
    if not content or len(content) > 2 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Archivo vacío o supera 2 MB")

    from app.core.paths import get_data_dir
    data_dir = get_data_dir()
    for old_ext in (".png", ".jpg", ".jpeg", ".webp", ".svg"):
        old_p = data_dir / f"brand_logo{old_ext}"
        if old_p.exists():
            try:
                old_p.unlink()
            except Exception:
                pass

    dest_path = data_dir / f"brand_logo{ext}"
    with open(dest_path, "wb") as fh:
        fh.write(content)

    b = db.query(TenantBrandConfig).first()
    if not b:
        raise HTTPException(status_code=404, detail="Configuración de marca no encontrada")
    b.logo_path = str(dest_path).replace("\\", "/")
    db.commit()
    invalidate_all_sop_caches()
    registrar_evento_auditoria(db, *_current_actor(), f"Carga Logotipo Corporativo ({file.filename})")
    return _clean_val({"ok": True, "logo_path": b.logo_path, "logo_disponible": True})


@router.post("/api/parametrizacion/cultivo")
def post_parametrizacion_cultivo(payload: dict = Body(...), db: Session = Depends(get_db)):
    from app.models.config_models import EspecieCultivoConfig
    from app.core.cache_manager import invalidate_all_sop_caches
    from app.services.auditoria_service import registrar_evento_auditoria

    cid = payload.get("id")
    nombre = str(payload.get("nombre") or "").strip()
    if not nombre:
        raise HTTPException(status_code=400, detail="Nombre de cultivo requerido")
    c = db.query(EspecieCultivoConfig).filter(EspecieCultivoConfig.id == cid).first() if cid else None
    if not c:
        c = db.query(EspecieCultivoConfig).filter(EspecieCultivoConfig.nombre.ilike(nombre)).first()
    if not c:
        c = EspecieCultivoConfig(nombre=nombre)
        db.add(c)
    c.nombre = nombre
    if "color_hex" in payload: c.color_hex = str(payload["color_hex"])
    if "activa" in payload: c.activa = bool(payload["activa"])
    if "tipo_ciclo" in payload and payload["tipo_ciclo"] is not None:
        tc = str(payload["tipo_ciclo"]).strip().lower()
        if tc in ("ciclo_corto", "perenne"):
            c.tipo_ciclo = tc
    if "unidad_produccion" in payload and payload["unidad_produccion"] is not None:
        c.unidad_produccion = str(payload["unidad_produccion"]).strip()[:30] or "tallos"
    if "granularidad_curva" in payload and payload["granularidad_curva"] is not None:
        gc = str(payload["granularidad_curva"]).strip().lower()
        if gc in ("diaria", "semanal"):
            c.granularidad_curva = gc
    if "temp_base_gdd" in payload and payload["temp_base_gdd"] is not None:
        tbg = _parse_num(payload["temp_base_gdd"], "temp_base_gdd")
        c.temp_base_gdd = max(0.0, min(30.0, tbg))
    if "pct_fase_vegetativa" in payload and payload["pct_fase_vegetativa"] is not None:
        pfv = _parse_num(payload["pct_fase_vegetativa"], "pct_fase_vegetativa")
        c.pct_fase_vegetativa = max(0.05, min(0.95, pfv))
    for fk in ("densidad_estandar", "densidad_ponderada_plantas", "densidad_ponderada_esquejes", "bandejas_por_cama", "alpha_calibrado"):
        if fk in payload and payload[fk] is not None:
            setattr(c, fk, _parse_num(payload[fk], fk))
    for ik in ("cavidades_por_bandeja", "dias_ciclo", "semanas_a_cosecha", "dia_pico", "dias_desbotone", "semanas_enraizamiento", "dias_preparacion_cama"):
        if ik in payload and payload[ik] is not None:
            setattr(c, ik, _parse_num(payload[ik], ik, as_int=True))
    db.commit()
    invalidate_all_sop_caches()
    registrar_evento_auditoria(db, *_current_actor(), f"Actualización cultivo '{c.nombre}'")
    return _clean_val({"ok": True, "id": c.id})


@router.delete("/api/parametrizacion/cultivo/{cultivo_id}")
def delete_parametrizacion_cultivo(cultivo_id: int, db: Session = Depends(get_db)):
    from app.models.config_models import EspecieCultivoConfig
    from app.core.cache_manager import invalidate_all_sop_caches
    from app.services.auditoria_service import registrar_evento_auditoria

    c = db.query(EspecieCultivoConfig).filter(EspecieCultivoConfig.id == cultivo_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Cultivo no encontrado")
    cnt_vars = db.query(Variedad).filter(Variedad.flor.ilike(c.nombre)).count()
    if cnt_vars > 0:
        raise HTTPException(status_code=400, detail=f"No se puede eliminar '{c.nombre}': tiene {cnt_vars} variedad(es) asociada(s)")
    nombre = c.nombre
    db.delete(c)
    db.commit()
    invalidate_all_sop_caches()
    registrar_evento_auditoria(db, *_current_actor(), f"Eliminación cultivo '{nombre}'")
    return _clean_val({"ok": True, "nombre": nombre})


@router.get("/api/parametrizacion/eventos-capacidad")
def get_eventos_capacidad(db: Session = Depends(get_db)):
    from app.models.config_models import EventoCapacidadSede, SedeConfig
    sede_row = db.query(SedeConfig).order_by(SedeConfig.id.asc()).first()
    sede_cod = str(getattr(sede_row, "codigo", "CH") or "CH").strip().upper()
    rows = (
        db.query(EventoCapacidadSede)
        .filter(EventoCapacidadSede.sede_codigo == sede_cod)
        .order_by(EventoCapacidadSede.semana_inicio.asc(), EventoCapacidadSede.id.asc())
        .all()
    )
    return _clean_val({
        "sede": sede_cod,
        "eventos": [
            {
                "id": e.id,
                "sede_codigo": e.sede_codigo,
                "semana_inicio": int(e.semana_inicio),
                "bloque": e.bloque,
                "tipo_evento": e.tipo_evento,
                "delta_camas": float(e.delta_camas or 0.0),
                "delta_area_m2": float(e.delta_area_m2 or 0.0),
                "naves_afectadas": int(e.naves_afectadas or 0),
                "motivo": e.motivo or "",
                "activo": bool(e.activo),
            }
            for e in rows
        ],
    })


@router.post("/api/parametrizacion/eventos-capacidad")
def upsert_evento_capacidad(payload: dict, db: Session = Depends(get_db)):
    from app.models.config_models import EventoCapacidadSede, SedeConfig
    from app.core.cache_manager import invalidate_all_sop_caches
    from app.services.auditoria_service import registrar_evento_auditoria

    sede_row = db.query(SedeConfig).order_by(SedeConfig.id.asc()).first()
    sede_cod = str(getattr(sede_row, "codigo", "CH") or "CH").strip().upper()

    sem_ini = _parse_num(payload.get("semana_inicio"), "semana_inicio", as_int=True)
    if sem_ini < 202001 or sem_ini > 209953:
        raise HTTPException(status_code=400, detail="semana_inicio debe tener formato YYYYWW válido")

    tipo = str(payload.get("tipo_evento") or "baja").strip().lower()
    if tipo not in ("alta", "baja"):
        raise HTTPException(status_code=400, detail="tipo_evento debe ser 'alta' o 'baja'")

    ev_id = payload.get("id")
    ev = db.query(EventoCapacidadSede).filter(EventoCapacidadSede.id == ev_id).first() if ev_id else None
    if not ev:
        ev = EventoCapacidadSede(sede_codigo=sede_cod)
        db.add(ev)

    ev.sede_codigo = sede_cod
    ev.semana_inicio = sem_ini
    ev.bloque = str(payload.get("bloque") or "GENERAL").strip().upper()[:20] or "GENERAL"
    ev.tipo_evento = tipo
    ev.delta_camas = abs(_parse_num(payload.get("delta_camas", 0), "delta_camas"))
    ev.delta_area_m2 = abs(_parse_num(payload.get("delta_area_m2", 0), "delta_area_m2"))
    ev.naves_afectadas = max(0, _parse_num(payload.get("naves_afectadas", 0), "naves_afectadas", as_int=True))
    ev.motivo = str(payload.get("motivo") or "").strip()[:255]
    if "activo" in payload:
        ev.activo = bool(payload["activo"])

    db.commit()
    invalidate_all_sop_caches()
    registrar_evento_auditoria(db, *_current_actor(), f"Evento capacidad ({ev.tipo_evento} {ev.delta_camas} camas en S{ev.semana_inicio})")
    return _clean_val({"ok": True, "id": ev.id})


@router.delete("/api/parametrizacion/eventos-capacidad/{evento_id}")
def delete_evento_capacidad(evento_id: int, db: Session = Depends(get_db)):
    from app.models.config_models import EventoCapacidadSede
    from app.core.cache_manager import invalidate_all_sop_caches
    from app.services.auditoria_service import registrar_evento_auditoria

    ev = db.query(EventoCapacidadSede).filter(EventoCapacidadSede.id == evento_id).first()
    if not ev:
        raise HTTPException(status_code=404, detail="Evento de capacidad no encontrado")
    desc = f"{ev.tipo_evento} {ev.delta_camas} camas S{ev.semana_inicio}"
    db.delete(ev)
    db.commit()
    invalidate_all_sop_caches()
    registrar_evento_auditoria(db, *_current_actor(), f"Eliminación evento capacidad ({desc})")
    return _clean_val({"ok": True, "id": evento_id})


@router.get("/api/geo/ubicaciones")
def get_geo_ubicaciones():
    """Catálogo geográfico en cascada (País -> Departamento -> Municipio) desde geo_municipios_colombia."""
    from app.core.database import unit_of_work, _CH_SESSION_LOCAL, _seed_geo_municipios
    from app.models.config_models import GeoMunicipioColombia

    paises = ["Colombia", "Ecuador", "México", "Perú", "Chile", "Estados Unidos", "Otro"]
    with _CH_SESSION_LOCAL() as seed_db:
        if seed_db.query(GeoMunicipioColombia).count() == 0:
            _seed_geo_municipios(seed_db.get_bind())

    with unit_of_work("CH") as cluster_db:
        rows = cluster_db.query(GeoMunicipioColombia).order_by(
            GeoMunicipioColombia.departamento.asc(),
            GeoMunicipioColombia.municipio.asc(),
        ).all()
        dptos: dict[str, dict] = {}
        for r in rows:
            d = dptos.setdefault(
                r.cod_dpto,
                {"codigo": r.cod_dpto, "nombre": r.departamento, "municipios": []},
            )
            d["municipios"].append({
                "codigo": r.cod_mpio,
                "nombre": r.municipio,
                "latitud": float(r.latitud or 0.0),
                "longitud": float(r.longitud or 0.0),
            })
        return _clean_val({
            "pais_default": "Colombia",
            "paises": paises,
            "departamentos": sorted(dptos.values(), key=lambda x: x["nombre"]),
        })


@router.get("/api/sedes")
def get_sedes_disponibles():
    """Lista las fincas activas del cluster autorizadas para el actor actual."""
    from app.core.database import unit_of_work
    from app.models.config_models import SedeConfig
    from app.models.models import Usuario

    un, _, rol = _current_actor()
    with unit_of_work("CH") as cluster_db:
        u = cluster_db.query(Usuario).filter(Usuario.username == un).first()
        u_sede = str(getattr(u, "sede_codigo", "ALL") or "ALL").strip().upper()
        if "super" in str(rol or "").lower():
            u_sede = "ALL"
        q = cluster_db.query(SedeConfig).filter(SedeConfig.activa == True).order_by(SedeConfig.id.asc())
        if u_sede != "ALL":
            q = q.filter(SedeConfig.codigo == u_sede)
        rows = q.all()
        return _clean_val({
            "sede_asignada": u_sede,
            "sedes": [{
                "codigo": str(s.codigo).upper(),
                "nombre": str(s.nombre),
                "finca_grupo": str(getattr(s, "finca_grupo", "Principal") or "Principal"),
                "tipo_cultivo": str(getattr(s, "tipo_cultivo", "ciclo_corto") or "ciclo_corto"),
                "municipio_ciudad": str(getattr(s, "municipio_ciudad", "") or ""),
            } for s in rows],
        })


_CLUSTER_RESUMEN_CACHE: dict[tuple[str, str], tuple[float, dict]] = {}
_CLUSTER_RESUMEN_LOCK = __import__("threading").Lock()
_CLUSTER_RESUMEN_TTL = 120.0


@router.get("/api/cluster/resumen")
def get_cluster_resumen(refresh: bool = Query(False)):
    """Resumen consolidado multi-finca, por sede y comparativo objetivo por producto (solo lectura)."""
    import time as _time
    from sqlalchemy import text as _sqlt
    from app.core.database import unit_of_work
    from app.models.config_models import SedeConfig, EspecieCultivoConfig
    from app.models.models import Usuario, Siembra, EstadoSiembra, Variedad, PresupuestoProduccion

    def _avg_non_null(vals: list[float | None]) -> float | None:
        valid = [float(v) for v in vals if v is not None]
        return round(sum(valid) / len(valid), 1) if valid else None

    un, _, rol = _current_actor()
    with unit_of_work("CH") as cluster_db:
        u = cluster_db.query(Usuario).filter(Usuario.username == un).first()
        u_sede = str(getattr(u, "sede_codigo", "ALL") or "ALL").strip().upper()
        if "super" in str(rol or "").lower():
            u_sede = "ALL"

        cache_key = (str(cluster_db.get_bind().url), u_sede)
        if not refresh:
            now_ts = _time.monotonic()
            with _CLUSTER_RESUMEN_LOCK:
                hit = _CLUSTER_RESUMEN_CACHE.get(cache_key)
                if hit and (now_ts - hit[0]) < _CLUSTER_RESUMEN_TTL:
                    return hit[1]

        q = cluster_db.query(SedeConfig).filter(SedeConfig.activa == True).order_by(SedeConfig.id.asc())
        if u_sede != "ALL":
            q = q.filter(SedeConfig.codigo == u_sede)
        sedes_meta = [{
            "codigo": str(s.codigo).upper(),
            "nombre": str(s.nombre),
            "finca_grupo": str(getattr(s, "finca_grupo", "Principal") or "Principal"),
            "tipo_cultivo": str(getattr(s, "tipo_cultivo", "ciclo_corto") or "ciclo_corto"),
            "municipio_ciudad": str(getattr(s, "municipio_ciudad", "") or ""),
            "camas_cap": float(s.camas_comerciales_reducida or s.camas_comerciales_actual or 0.0),
            "area_m2": float(s.area_productiva_reducida_m2 or s.area_productiva_actual_m2 or 0.0),
            "meta_tallos_m2_anual": float(s.meta_tallos_m2_anual) if s.meta_tallos_m2_anual is not None else None,
        } for s in q.all()]

    sedes_out = []
    fincas_acc: dict[str, dict] = {}
    productos_acc: dict[str, dict] = {}

    for sm in sedes_meta:
        cod = sm["codigo"]
        lotes_activos = 0
        camas_ocupadas = 0
        variedades_activas = 0
        cultivos_sede: list[str] = []
        wape_global_pct = None
        cumpl_presup_pct = None
        plan_cumpl_pct = None
        per4_cumpl_pct = None
        per1_cumpl_pct = None
        productividad_pct = None
        aprovechamiento_pct = None
        try:
            with unit_of_work(cod) as f_db:
                s_loc = f_db.query(SedeConfig).filter(SedeConfig.codigo == cod).first() or f_db.query(SedeConfig).first()
                if s_loc:
                    sm["camas_cap"] = float(s_loc.camas_comerciales_reducida or s_loc.camas_comerciales_actual or sm["camas_cap"])
                    sm["area_m2"] = float(s_loc.area_productiva_reducida_m2 or s_loc.area_productiva_actual_m2 or sm["area_m2"])
                    if s_loc.meta_tallos_m2_anual is not None:
                        sm["meta_tallos_m2_anual"] = float(s_loc.meta_tallos_m2_anual)
                vars_all = f_db.query(Variedad.id, Variedad.nombre, Variedad.flor).filter(Variedad.activo == True).all()
                variedades_activas = len(vars_all)
                var_flor_by_name = {str(v_nom or "").strip().lower(): str(v_fl or "").strip() for _vid, v_nom, v_fl in vars_all if v_nom}

                lotes_por_flor: dict[str, int] = {}
                plantas_por_flor: dict[str, int] = {}
                camas_count_por_flor: dict[str, int] = {}
                tot_row = f_db.execute(_sqlt(
                    "SELECT COUNT(s.id), COUNT(DISTINCT CASE WHEN UPPER(TRIM(COALESCE(u.bloque, ''))) != 'INV' THEN s.ubicacion_id END) "
                    "FROM siembras s LEFT JOIN ubicaciones u ON u.id = s.ubicacion_id "
                    "WHERE UPPER(REPLACE(s.estado, ' ', '_')) = 'EN_PRODUCCION'"
                )).fetchone()
                if tot_row:
                    lotes_activos = int(tot_row[0] or 0)
                    camas_ocupadas = int(tot_row[1] or 0)
                fl_rows = f_db.execute(_sqlt(
                    "SELECT COALESCE(v.flor, ''), COUNT(s.id), COALESCE(SUM(s.plantas_sembradas), 0), "
                    "COUNT(DISTINCT CASE WHEN UPPER(TRIM(COALESCE(u.bloque, ''))) != 'INV' THEN s.ubicacion_id END) "
                    "FROM siembras s LEFT JOIN variedades v ON v.id = s.variedad_id "
                    "LEFT JOIN ubicaciones u ON u.id = s.ubicacion_id "
                    "WHERE UPPER(REPLACE(s.estado, ' ', '_')) = 'EN_PRODUCCION' GROUP BY COALESCE(v.flor, '')"
                )).fetchall()
                for fl_raw, cnt_l, sum_p, cnt_c in fl_rows:
                    fl_nom = str(fl_raw or "").strip()
                    if fl_nom:
                        lotes_por_flor[fl_nom] = int(cnt_l or 0)
                        plantas_por_flor[fl_nom] = int(sum_p or 0)
                        camas_count_por_flor[fl_nom] = int(cnt_c or 0)

                # Recepción real por semana y por flor padre
                recep_sem: dict[str, float] = {}
                recep_flor_sem: dict[str, dict[str, float]] = {}
                try:
                    rec_rows = f_db.execute(_sqlt(
                        "SELECT semana_iso, variedad, SUM(COALESCE(tallos, 0)) "
                        "FROM recepcion_diaria_poscosecha GROUP BY semana_iso, variedad"
                    )).fetchall()
                    for sem_iso, var_nom, tot_t in rec_rows:
                        lbl = str(sem_iso or "").strip().upper()
                        if not lbl:
                            continue
                        if not lbl.startswith("S"):
                            lbl = f"S{lbl}"
                        val = float(tot_t or 0.0)
                        recep_sem[lbl] = recep_sem.get(lbl, 0.0) + val
                        fl_r = var_flor_by_name.get(str(var_nom or "").strip().lower(), "")
                        if fl_r:
                            recep_flor_sem.setdefault(fl_r, {})[lbl] = recep_flor_sem.get(fl_r, {}).get(lbl, 0.0) + val
                except Exception:
                    pass

                # Cumplimiento presupuesto (%)
                try:
                    presup_rows = f_db.query(PresupuestoProduccion.semana_iso, PresupuestoProduccion.unidades_semana).all()
                    presup_map = {}
                    for s_iso, unid in presup_rows:
                        lbl = str(s_iso or "").strip().upper()
                        if lbl and not lbl.startswith("S"):
                            lbl = f"S{lbl}"
                        if lbl:
                            presup_map[lbl] = float(unid or 0.0)
                    p_sum = 0.0
                    r_sum = 0.0
                    for lbl, r_val in recep_sem.items():
                        p_val = presup_map.get(lbl, 0.0)
                        if p_val > 0 and r_val > 0:
                            p_sum += p_val
                            r_sum += r_val
                    if p_sum > 0 and r_sum > 0:
                        cumpl_presup_pct = round(r_sum * 100.0 / p_sum, 1)
                    elif presup_map:
                        try:
                            from app.services.mva_service import generar_forecast_3_tramos
                            df_fc = generar_forecast_3_tramos(f_db)
                            if df_fc is not None and not df_fc.empty:
                                fp_sum = 0.0
                                pp_sum = 0.0
                                for col_s in df_fc.columns:
                                    s_dig = "".join(ch for ch in str(col_s) if ch.isdigit())
                                    if len(s_dig) == 6:
                                        lbl = f"S{s_dig}"
                                        p_val = presup_map.get(lbl, 0.0)
                                        if p_val > 0:
                                            pp_sum += p_val
                                            fp_sum += float(df_fc[col_s].sum() or 0.0)
                                if pp_sum > 0 and fp_sum > 0:
                                    cumpl_presup_pct = round(fp_sum * 100.0 / pp_sum, 1)
                        except Exception:
                            pass
                except Exception:
                    pass

                # Cumplimiento Plan de Producción (%) desde plan_aprobado vs recepción real
                plan_flor_sem: dict[str, dict[str, float]] = {}
                try:
                    plan_rows = f_db.execute(_sqlt(
                        "SELECT semana, flor, SUM(COALESCE(tallos_producir, 0)) FROM plan_aprobado GROUP BY semana, flor"
                    )).fetchall()
                    plan_sem_tot: dict[str, float] = {}
                    for sem_p, fl_p, unid_p in plan_rows:
                        lbl = str(sem_p or "").strip().upper()
                        if lbl and not lbl.startswith("S"):
                            lbl = f"S{lbl}"
                        val_p = float(unid_p or 0.0)
                        if not lbl or val_p <= 0:
                            continue
                        plan_sem_tot[lbl] = plan_sem_tot.get(lbl, 0.0) + val_p
                        fl_clean = str(fl_p or "").strip()
                        if fl_clean:
                            plan_flor_sem.setdefault(fl_clean, {})[lbl] = plan_flor_sem.get(fl_clean, {}).get(lbl, 0.0) + val_p
                    pl_sum = sum(plan_sem_tot.get(lbl, 0.0) for lbl, r_val in recep_sem.items() if plan_sem_tot.get(lbl, 0.0) > 0 and r_val > 0)
                    rp_sum = sum(r_val for lbl, r_val in recep_sem.items() if plan_sem_tot.get(lbl, 0.0) > 0 and r_val > 0)
                    if pl_sum > 0 and rp_sum > 0:
                        plan_cumpl_pct = round(rp_sum * 100.0 / pl_sum, 1)
                except Exception:
                    pass

                # Productividad (%) vs meta_tallos_m2_anual
                meta_m2 = sm.get("meta_tallos_m2_anual")
                if meta_m2 and meta_m2 > 0 and sm["area_m2"] > 0 and recep_sem:
                    tot_rec = sum(recep_sem.values())
                    if tot_rec > 0:
                        prod_anual = (tot_rec / sm["area_m2"]) * (52.0 / max(1, len(recep_sem)))
                        productividad_pct = round(prod_anual * 100.0 / float(meta_m2), 1)

                # PER4 y PER1 cumplimiento (%) por sede y por flor padre (agregación directa en SQL)
                # PER1 exige snapshot de la semana inmediatamente anterior (sumar_semanas_iso(corte, 1) == objetivo)
                p4_flor_sem: dict[str, dict[str, float]] = {}
                p1_flor_sem: dict[str, dict[str, float]] = {}
                try:
                    snap_agg = f_db.execute(_sqlt(
                        "WITH b AS ("
                        "  SELECT semana_objetivo, MIN(semana_corte) AS mn, MAX(semana_corte) AS mx "
                        "  FROM snapshots_proyeccion_per4 GROUP BY semana_objetivo"
                        ") "
                        "SELECT sp.semana_objetivo, sp.semana_corte, sp.variedad, "
                        "  b.mn AS min_corte, b.mx AS max_corte, "
                        "  SUM(COALESCE(sp.tallos_proyectados, 0)) AS tallos "
                        "FROM snapshots_proyeccion_per4 sp "
                        "JOIN b ON b.semana_objetivo = sp.semana_objetivo "
                        "WHERE sp.semana_corte = b.mn OR sp.semana_corte = b.mx "
                        "GROUP BY sp.semana_objetivo, sp.semana_corte, sp.variedad, b.mn, b.mx"
                    )).fetchall()
                    p4_sem: dict[str, float] = {}
                    p1_sem: dict[str, float] = {}
                    for s_obj, s_corte, var_nom, min_c, max_c, tallos_p in snap_agg:
                        so = str(s_obj or "").strip().upper()
                        sc = str(s_corte or "").strip().upper()
                        if not so or not sc:
                            continue
                        lbl = so if so.startswith("S") else f"S{so}"
                        fl_s = var_flor_by_name.get(str(var_nom or "").strip().lower(), "")
                        tp = float(tallos_p or 0.0)
                        if tp <= 0:
                            continue
                        if sc == str(min_c or "").strip().upper():
                            p4_sem[lbl] = p4_sem.get(lbl, 0.0) + tp
                            if fl_s:
                                p4_flor_sem.setdefault(fl_s, {})[lbl] = p4_flor_sem.get(fl_s, {}).get(lbl, 0.0) + tp
                        if sc == str(max_c or "").strip().upper():
                            p1_sem[lbl] = p1_sem.get(lbl, 0.0) + tp
                            if fl_s:
                                p1_flor_sem.setdefault(fl_s, {})[lbl] = p1_flor_sem.get(fl_s, {}).get(lbl, 0.0) + tp

                    r4_sum = sum(recep_sem[k] for k in recep_sem if p4_sem.get(k, 0.0) > 0 and recep_sem[k] > 0)
                    p4_sum = sum(p4_sem[k] for k in recep_sem if p4_sem.get(k, 0.0) > 0 and recep_sem[k] > 0)
                    if p4_sum > 0 and r4_sum > 0:
                        per4_cumpl_pct = round(r4_sum * 100.0 / p4_sum, 1)

                    r1_sum = sum(recep_sem[k] for k in recep_sem if p1_sem.get(k, 0.0) > 0 and recep_sem[k] > 0)
                    p1_sum = sum(p1_sem[k] for k in recep_sem if p1_sem.get(k, 0.0) > 0 and recep_sem[k] > 0)
                    if p1_sum > 0 and r1_sum > 0:
                        per1_cumpl_pct = round(r1_sum * 100.0 / p1_sum, 1)
                except Exception:
                    pass

                # Aprovechamiento (%) alineado con Verdad Única (Curvas Fenológicas - último mes operativo)
                aprov_flor_acc: dict[str, list[float]] = {}
                try:
                    from app.services.recepcion_diaria_service import calcular_aprovechamiento_resumen
                    ap_res = calcular_aprovechamiento_resumen(f_db)
                    if ap_res.get("tiene_datos"):
                        aprovechamiento_pct = round(float(ap_res.get("mensual_pct") or 0.0), 1)
                except Exception:
                    pass
                try:
                    pos_rows = f_db.execute(_sqlt(
                        "SELECT variedad, SUM(COALESCE(tallos_recepcion, 0)), SUM(COALESCE(tallos_exportables, 0)) "
                        "FROM poscosecha_clasificacion_diaria GROUP BY variedad"
                    )).fetchall()
                    tot_pos_rec = 0.0
                    tot_pos_exp = 0.0
                    for v_nom, t_rec, t_exp in pos_rows:
                        r_v = float(t_rec or 0.0)
                        e_v = float(t_exp or 0.0)
                        tot_pos_rec += r_v
                        tot_pos_exp += e_v
                        fl_p = var_flor_by_name.get(str(v_nom or "").strip().lower(), "")
                        if fl_p:
                            acc_fp = aprov_flor_acc.setdefault(fl_p, [0.0, 0.0])
                            acc_fp[0] += r_v
                            acc_fp[1] += e_v
                    if aprovechamiento_pct is None and tot_pos_rec > 0:
                        aprovechamiento_pct = round(tot_pos_exp * 100.0 / tot_pos_rec, 1)
                except Exception:
                    pass

                especies = f_db.query(EspecieCultivoConfig).filter(EspecieCultivoConfig.activa == True).all()
                esp_map = {str(e.nombre).strip(): e for e in especies if str(e.nombre or "").strip()}
                all_flores = sorted(set(esp_map.keys()) | set(lotes_por_flor.keys()))

                # SOP-CAL-03 (G): el comparativo usa la MISMA medida de precisión que M02 (WAPE fuera
                # de muestra sobre el datalake de ESTA sede, 12 semanas ISO cerradas), no el error de
                # ajuste de calibración. Global volumétrico; por flor para el detalle. Sin datos
                # suficientes, no se reporta % (None).
                from app.services.calibracion_service import calcular_precision_datalake
                precision_sede = calcular_precision_datalake(db=f_db)
                prec_suf = bool(precision_sede.get("suficiente"))
                prec_pf = precision_sede.get("por_flor") or {}
                prec_g = precision_sede.get("global") or {}

                def _padre_de(fl_nom: str) -> str:
                    e = esp_map.get(fl_nom)
                    ep = str(getattr(e, "especie_padre", "") or "").strip() if e else ""
                    if ep:
                        return ep
                    if fl_nom.lower() in ("daisy", "novelty", "cushion"):
                        return "Pompón"
                    return fl_nom

                cultivos_sede = sorted({_padre_de(fl) for fl in all_flores})

                # Precisión global de la sede = WAPE volumétrico del datalake (no promedio simple de flores).
                if prec_suf and prec_g.get("wape_%") is not None:
                    wape_global_pct = round(float(prec_g["wape_%"]), 1)

                for fl_nom in all_flores:
                    esp = esp_map.get(fl_nom)
                    padre_nom = _padre_de(fl_nom)
                    fl_key = padre_nom.lower()
                    p_acc = productos_acc.setdefault(fl_key, {
                        "producto": padre_nom,
                        "subtipos": set(),
                        "sedes_map": {},
                    })
                    if fl_nom.lower() != fl_key:
                        p_acc["subtipos"].add(fl_nom)
                    # Precisión por flor = WAPE del datalake de la flor (misma medida que M02).
                    # SOP-CAL-03 (ajuste 2): suficiencia POR FLOR, no la global de la sede.
                    _pf = prec_pf.get(fl_nom) or prec_pf.get(padre_nom)
                    w_val = round(float(_pf["wape_%"]), 1) if (_pf and _pf.get("suficiente") and _pf.get("wape_%") is not None) else None
                    a_val = round(float(esp.alpha_calibrado), 2) if (esp is not None and esp.alpha_calibrado is not None) else None

                    camas_fl = camas_count_por_flor.get(fl_nom, 0)
                    rf_map = recep_flor_sem.get(fl_nom, {})
                    plf_map = plan_flor_sem.get(fl_nom, {})
                    r_plf = sum(rf_map[k] for k in rf_map if plf_map.get(k, 0.0) > 0 and rf_map[k] > 0)
                    p_plf = sum(plf_map[k] for k in rf_map if plf_map.get(k, 0.0) > 0 and rf_map[k] > 0)
                    plan_fl = round(r_plf * 100.0 / p_plf, 1) if (p_plf > 0 and r_plf > 0) else None
                    p4f_map = p4_flor_sem.get(fl_nom, {})
                    p1f_map = p1_flor_sem.get(fl_nom, {})
                    r4f = sum(rf_map[k] for k in rf_map if p4f_map.get(k, 0.0) > 0 and rf_map[k] > 0)
                    p4f = sum(p4f_map[k] for k in rf_map if p4f_map.get(k, 0.0) > 0 and rf_map[k] > 0)
                    per4_fl = round(r4f * 100.0 / p4f, 1) if (p4f > 0 and r4f > 0) else None
                    r1f = sum(rf_map[k] for k in rf_map if p1f_map.get(k, 0.0) > 0 and rf_map[k] > 0)
                    p1f = sum(p1f_map[k] for k in rf_map if p1f_map.get(k, 0.0) > 0 and rf_map[k] > 0)
                    per1_fl = round(r1f * 100.0 / p1f, 1) if (p1f > 0 and r1f > 0) else None

                    prod_fl = None
                    if meta_m2 and meta_m2 > 0 and sm["area_m2"] > 0 and rf_map:
                        tot_rf = sum(rf_map.values())
                        if tot_rf > 0:
                            prod_fl = round(((tot_rf / sm["area_m2"]) * (52.0 / max(1, len(rf_map)))) * 100.0 / float(meta_m2), 1)

                    aprov_fl = None
                    if fl_nom in aprov_flor_acc and aprov_flor_acc[fl_nom][0] > 0:
                        aprov_fl = round(aprov_flor_acc[fl_nom][1] * 100.0 / aprov_flor_acc[fl_nom][0], 1)

                    s_entry = p_acc["sedes_map"].setdefault(cod, {
                        "codigo": cod,
                        "nombre": sm["nombre"],
                        "finca_grupo": sm["finca_grupo"],
                        "tipo_ciclo": str(getattr(esp, "tipo_ciclo", sm["tipo_cultivo"]) or sm["tipo_cultivo"]),
                        "unidad_produccion": str(getattr(esp, "unidad_produccion", "tallos") or "tallos"),
                        "lotes_activos": 0,
                        "plantas_activas": 0,
                        "camas_ocupadas": 0,
                        "capacidad_camas": round(sm["camas_cap"], 1),
                        "ocupacion_pct": 0.0,
                        "area_m2": round(sm["area_m2"], 1),
                        "cultivos": [padre_nom],
                        "_wapes": [],
                        "_alphas": [],
                        "_plans": [],
                        "_per4s": [],
                        "_per1s": [],
                        "_prods": [],
                        "_aprovs": [],
                        "cumplimiento_presupuesto_pct": cumpl_presup_pct,
                    })
                    s_entry["lotes_activos"] += lotes_por_flor.get(fl_nom, 0)
                    s_entry["plantas_activas"] += plantas_por_flor.get(fl_nom, 0)
                    s_entry["camas_ocupadas"] += camas_fl
                    s_entry["ocupacion_pct"] = round((s_entry["camas_ocupadas"] / sm["camas_cap"] * 100.0) if sm["camas_cap"] > 0 else 0.0, 1)
                    if w_val is not None:
                        s_entry["_wapes"].append(w_val)
                    if a_val is not None:
                        s_entry["_alphas"].append(a_val)
                    if plan_fl is not None:
                        s_entry["_plans"].append(plan_fl)
                    if per4_fl is not None:
                        s_entry["_per4s"].append(per4_fl)
                    if per1_fl is not None:
                        s_entry["_per1s"].append(per1_fl)
                    if prod_fl is not None:
                        s_entry["_prods"].append(prod_fl)
                    if aprov_fl is not None:
                        s_entry["_aprovs"].append(aprov_fl)
        except Exception as exc:
            logger.warning(f"No se pudo leer resumen de sede {cod}: {exc}")

        cap = sm["camas_cap"]
        occ_pct = round((camas_ocupadas / cap * 100.0) if cap > 0 else 0.0, 1)
        row = {
            **sm,
            "sede_id": cod,
            "capacidad_camas": round(cap, 1),
            "lotes_activos": lotes_activos,
            "camas_ocupadas": camas_ocupadas,
            "ocupacion_pct": occ_pct,
            "variedades_activas": variedades_activas,
            "cultivos": cultivos_sede,
            "wape_global_pct": wape_global_pct,
            "wape_pct": wape_global_pct,
            "cumplimiento_presupuesto_pct": cumpl_presup_pct,
            "plan_cumplimiento_pct": plan_cumpl_pct,
            "per4_cumplimiento_pct": per4_cumpl_pct,
            "per1_cumplimiento_pct": per1_cumpl_pct,
            "productividad_pct": productividad_pct,
            "aprovechamiento_pct": aprovechamiento_pct,
        }
        sedes_out.append(row)

        fg = sm["finca_grupo"]
        acc = fincas_acc.setdefault(fg, {
            "finca_grupo": fg,
            "sedes_count": 0,
            "camas_cap": 0.0,
            "camas_ocupadas": 0,
            "area_m2": 0.0,
            "lotes_activos": 0,
        })
        acc["sedes_count"] += 1
        acc["camas_cap"] += cap
        acc["camas_ocupadas"] += camas_ocupadas
        acc["area_m2"] += sm["area_m2"]
        acc["lotes_activos"] += lotes_activos

    fincas_out = [{
        **f,
        "ocupacion_pct": round((f["camas_ocupadas"] / f["camas_cap"] * 100.0) if f["camas_cap"] > 0 else 0.0, 1),
    } for f in fincas_acc.values()]

    productos_out = []
    for p in productos_acc.values():
        s_list = []
        for s_raw in p["sedes_map"].values():
            wapes_s = s_raw.pop("_wapes")
            alphas_s = s_raw.pop("_alphas")
            plans_s = s_raw.pop("_plans")
            per4s_s = s_raw.pop("_per4s")
            per1s_s = s_raw.pop("_per1s")
            prods_s = s_raw.pop("_prods")
            aprovs_s = s_raw.pop("_aprovs")
            s_raw["wape_pct"] = _avg_non_null(wapes_s)
            s_raw["alpha_calibrado"] = round(sum(alphas_s) / len(alphas_s), 2) if alphas_s else None
            s_raw["plan_cumplimiento_pct"] = _avg_non_null(plans_s)
            s_raw["per4_cumplimiento_pct"] = _avg_non_null(per4s_s)
            s_raw["per1_cumplimiento_pct"] = _avg_non_null(per1s_s)
            s_raw["productividad_pct"] = _avg_non_null(prods_s)
            s_raw["aprovechamiento_pct"] = _avg_non_null(aprovs_s)
            s_list.append(s_raw)
        wapes = [s["wape_pct"] for s in s_list if s["wape_pct"] is not None]
        productos_out.append({
            "producto": p["producto"],
            "especie_padre": p["producto"],
            "subtipos": sorted(p["subtipos"]),
            "sedes_count": len(s_list),
            "total_lotes": sum(s["lotes_activos"] for s in s_list),
            "total_plantas": sum(s["plantas_activas"] for s in s_list),
            "wape_promedio_pct": round(sum(wapes) / len(wapes), 1) if wapes else None,
            "plan_promedio_pct": _avg_non_null([s.get("plan_cumplimiento_pct") for s in s_list]),
            "per4_promedio_pct": _avg_non_null([s.get("per4_cumplimiento_pct") for s in s_list]),
            "per1_promedio_pct": _avg_non_null([s.get("per1_cumplimiento_pct") for s in s_list]),
            "productividad_promedio_pct": _avg_non_null([s.get("productividad_pct") for s in s_list]),
            "aprovechamiento_promedio_pct": _avg_non_null([s.get("aprovechamiento_pct") for s in s_list]),
            "sedes": s_list,
        })
    productos_out.sort(key=lambda x: (-x["sedes_count"], -x["total_lotes"], x["producto"]))

    tot_cap = sum(s["camas_cap"] for s in sedes_out)
    tot_occ = sum(s["camas_ocupadas"] for s in sedes_out)
    per4_vals = [s["per4_cumplimiento_pct"] for s in sedes_out if s["per4_cumplimiento_pct"] is not None]
    sedes_en_banda = sum(1 for v in per4_vals if 95.0 <= v <= 110.0)
    payload = _clean_val({
        "totales": {
            "fincas": len(fincas_out),
            "sedes": len(sedes_out),
            "productos": len(productos_out),
            "camas_cap": round(tot_cap, 1),
            "capacidad_camas": round(tot_cap, 1),
            "camas_ocupadas": tot_occ,
            "ocupacion_pct": round((tot_occ / tot_cap * 100.0) if tot_cap > 0 else 0.0, 1),
            "area_m2": round(sum(s["area_m2"] for s in sedes_out), 1),
            "lotes_activos": sum(s["lotes_activos"] for s in sedes_out),
            "cumplimiento_presupuesto_pct": _avg_non_null([s["cumplimiento_presupuesto_pct"] for s in sedes_out]),
            "plan_cumplimiento_pct": _avg_non_null([s["plan_cumplimiento_pct"] for s in sedes_out]),
            "per4_cumplimiento_pct": _avg_non_null(per4_vals),
            "per1_cumplimiento_pct": _avg_non_null([s["per1_cumplimiento_pct"] for s in sedes_out]),
            "productividad_pct": _avg_non_null([s["productividad_pct"] for s in sedes_out]),
            "aprovechamiento_pct": _avg_non_null([s["aprovechamiento_pct"] for s in sedes_out]),
            "wape_promedio_pct": _avg_non_null([s["wape_pct"] for s in sedes_out]),
            "sedes_en_banda_per": sedes_en_banda,
            "sedes_con_per": len(per4_vals),
        },
        "por_finca": fincas_out,
        "por_sede": sedes_out,
        "por_producto": productos_out,
    })
    with _CLUSTER_RESUMEN_LOCK:
        _CLUSTER_RESUMEN_CACHE[cache_key] = (_time.monotonic(), payload)
    return payload


@router.post("/api/parametrizacion/sedes")
def post_parametrizacion_sede(payload: dict = Body(...), db: Session = Depends(get_db)):
    from app.core.database import unit_of_work
    from app.core.paths import normalize_sede_code
    from app.models.config_models import SedeConfig, OperacionGobernanzaConfig, TenantBrandConfig
    from app.core.cache_manager import invalidate_all_sop_caches
    from app.services.auditoria_service import registrar_evento_auditoria

    raw_codigo = str(payload.get("codigo") or "").strip().upper()
    nombre = str(payload.get("nombre") or "").strip()
    finca_grupo = str(payload.get("finca_grupo") or nombre or "Principal").strip()[:120]
    tipo_cultivo = str(payload.get("tipo_cultivo") or "ciclo_corto").strip().lower()
    if tipo_cultivo not in ("ciclo_corto", "perenne", "mixto"):
        tipo_cultivo = "ciclo_corto"
    if not raw_codigo or not nombre:
        raise HTTPException(status_code=400, detail="Código y nombre de finca son requeridos")
    try:
        codigo = normalize_sede_code(raw_codigo)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if codigo == "ALL":
        raise HTTPException(status_code=400, detail="Código de finca 'ALL' está reservado")

    with unit_of_work("CH") as cluster_db:
        if cluster_db.query(SedeConfig).filter(SedeConfig.codigo == codigo).first():
            raise HTTPException(status_code=400, detail=f"Ya existe una finca con código '{codigo}'")

        pais = str(payload.get("pais") or "Colombia").strip() or "Colombia"
        departamento = str(payload.get("departamento") or "").strip()
        municipio = str(payload.get("municipio_ciudad") or "").strip()
        tz = str(payload.get("timezone") or "America/Bogota").strip()
        camas_act = _parse_num(payload.get("camas_comerciales_actual", 0), "camas_comerciales_actual")
        area_act = _parse_num(payload.get("area_productiva_actual_m2", 0), "area_productiva_actual_m2")
        lat_raw = payload.get("latitud")
        lon_raw = payload.get("longitud")
        if (lat_raw is None or lon_raw is None) and pais.lower() == "colombia" and municipio:
            from app.models.config_models import GeoMunicipioColombia
            q_geo = cluster_db.query(GeoMunicipioColombia).filter(GeoMunicipioColombia.municipio.ilike(municipio))
            if departamento:
                q_geo = q_geo.filter(GeoMunicipioColombia.departamento.ilike(departamento))
            g_match = q_geo.first()
            if g_match:
                if lat_raw is None:
                    lat_raw = g_match.latitud
                if lon_raw is None:
                    lon_raw = g_match.longitud
                if not departamento:
                    departamento = g_match.departamento
        lat = _parse_num(lat_raw, "latitud") if lat_raw is not None else None
        lon = _parse_num(lon_raw, "longitud") if lon_raw is not None else None

        meta_t = _parse_num(payload["meta_tallos_m2_anual"], "meta_tallos_m2_anual") if payload.get("meta_tallos_m2_anual") is not None else None
        occ_min = _parse_num(payload["ocupacion_min_optima_pct"], "ocupacion_min_optima_pct") if payload.get("ocupacion_min_optima_pct") is not None else None
        occ_max = _parse_num(payload["ocupacion_max_optima_pct"], "ocupacion_max_optima_pct") if payload.get("ocupacion_max_optima_pct") is not None else None
        cap_techo = _parse_num(payload["capacidad_techo_pct"], "capacidad_techo_pct") if payload.get("capacidad_techo_pct") is not None else None

        s = SedeConfig(
            codigo=codigo,
            nombre=nombre,
            finca_grupo=finca_grupo,
            tipo_cultivo=tipo_cultivo,
            pais=pais,
            departamento=departamento,
            municipio_ciudad=municipio,
            timezone=tz,
            camas_comerciales_actual=camas_act,
            camas_comerciales_reducida=camas_act,
            camas_inv=0.0,
            camas_reducidas=0.0,
            naves_reducidas=0,
            area_productiva_actual_m2=area_act,
            area_productiva_reducida_m2=area_act,
            meta_tallos_m2_anual=meta_t,
            plan_tallos_anual_default=None,
            ciclos_anuales_promedio=None,
            ocupacion_min_optima_pct=occ_min,
            ocupacion_max_optima_pct=occ_max,
            capacidad_techo_pct=cap_techo,
            latitud=lat,
            longitud=lon,
        )
        cluster_db.add(s)
        cluster_db.flush()
        sede_id_new = s.id

    # Inicializar la BD SQLite aislada para la nueva finca (sin valores quemados de CH)
    if codigo != "CH":
        with unit_of_work(codigo) as finca_db:
            if not finca_db.query(SedeConfig).filter(SedeConfig.codigo == codigo).first():
                finca_db.add(SedeConfig(
                    codigo=codigo,
                    nombre=nombre,
                    finca_grupo=finca_grupo,
                    tipo_cultivo=tipo_cultivo,
                    pais=pais,
                    departamento=departamento,
                    municipio_ciudad=municipio,
                    timezone=tz,
                    camas_comerciales_actual=camas_act,
                    camas_comerciales_reducida=camas_act,
                    camas_inv=0.0,
                    camas_reducidas=0.0,
                    naves_reducidas=0,
                    area_productiva_actual_m2=area_act,
                    area_productiva_reducida_m2=area_act,
                    meta_tallos_m2_anual=meta_t,
                    plan_tallos_anual_default=None,
                    ciclos_anuales_promedio=None,
                    ocupacion_min_optima_pct=occ_min,
                    ocupacion_max_optima_pct=occ_max,
                    capacidad_techo_pct=cap_techo,
                    latitud=lat,
                    longitud=lon,
                ))
            if not finca_db.query(OperacionGobernanzaConfig).first():
                finca_db.add(OperacionGobernanzaConfig())
            if not finca_db.query(TenantBrandConfig).first():
                finca_db.add(TenantBrandConfig(nombre_comercial=nombre))
            # SEC-AUTH-01 (punto 5): el alta de finca NO siembra usuarios. La autenticación y el CRUD
            # de usuarios operan siempre contra CH; la finca nueva nace con 0 usuarios.

    invalidate_all_sop_caches()
    registrar_evento_auditoria(db, *_current_actor(), f"Creación finca '{codigo} - {nombre}' ({tipo_cultivo})")
    return _clean_val({"ok": True, "id": sede_id_new, "codigo": codigo, "nombre": nombre, "tipo_cultivo": tipo_cultivo})


@router.post("/api/parametrizacion/infraestructura")
def post_parametrizacion_infraestructura(payload: dict = Body(...), db: Session = Depends(get_db)):
    from app.models.config_models import SedeConfig
    from app.core.cache_manager import invalidate_all_sop_caches
    from app.services.auditoria_service import registrar_evento_auditoria

    cod = str(payload.get("codigo") or "").strip().upper()
    s = db.query(SedeConfig).filter(SedeConfig.codigo == cod).first() if cod else db.query(SedeConfig).first()
    if not s:
        raise HTTPException(status_code=404, detail="Sede no encontrada")
    for fk in (
        "camas_comerciales_actual", "camas_comerciales_reducida", "camas_inv", "camas_reducidas",
        "area_productiva_actual_m2", "area_productiva_reducida_m2", "ancho_cama_m", "largo_cama_m",
        "area_neta_cama_m2", "meta_tallos_m2_anual", "plan_tallos_anual_default", "ciclos_anuales_promedio",
        "ocupacion_min_optima_pct", "ocupacion_max_optima_pct", "capacidad_techo_pct", "latitud", "longitud",
    ):
        if fk in payload and payload[fk] is not None:
            setattr(s, fk, _parse_num(payload[fk], fk))
    for ik in ("semana_corte_reduccion", "naves_reducidas"):
        if ik in payload and payload[ik] is not None:
            setattr(s, ik, _parse_num(payload[ik], ik, as_int=True))
    for sk in ("finca_grupo", "pais", "departamento", "municipio_ciudad", "timezone"):
        if sk in payload and payload[sk] is not None:
            setattr(s, sk, str(payload[sk]))
    if "tipo_cultivo" in payload and payload["tipo_cultivo"] is not None:
        tc = str(payload["tipo_cultivo"]).strip().lower()
        if tc in ("ciclo_corto", "perenne", "mixto"):
            setattr(s, "tipo_cultivo", tc)
    db.commit()
    invalidate_all_sop_caches()
    registrar_evento_auditoria(db, *_current_actor(), f"Actualización Infraestructura sede {s.codigo}")
    return _clean_val({"ok": True})


@router.post("/api/parametrizacion/mano-obra")
def post_parametrizacion_mano_obra(payload: dict = Body(...), db: Session = Depends(get_db)):
    from app.models.config_models import OperacionGobernanzaConfig
    from app.core.cache_manager import invalidate_all_sop_caches
    from app.services.auditoria_service import registrar_evento_auditoria

    g = db.query(OperacionGobernanzaConfig).first()
    if not g:
        raise HTTPException(status_code=404, detail="Gobernanza no encontrada")
    for fk in (
        "jornada_prop_estandar_h", "jornada_prop_temporada_h", "jornada_corte_estandar_h", "jornada_corte_temporada_h",
        "rend_prop_normal", "rend_prop_refuerzo", "rend_prop_aprendizaje", "rend_siembra_campo",
    ):
        if fk in payload and payload[fk] is not None:
            setattr(g, fk, _parse_num(payload[fk], fk))
    db.commit()
    invalidate_all_sop_caches()
    registrar_evento_auditoria(db, *_current_actor(), "Actualización Jornadas y Rendimientos")
    return _clean_val({"ok": True})


@router.get("/api/parametrizacion/temporadas")
def get_parametrizacion_temporadas(especie_padre: Optional[str] = Query(None), db: Session = Depends(get_db)):
    from app.models.config_models import TemporadaFlorConfig
    TemporadaFlorConfig.__table__.create(bind=db.get_bind(), checkfirst=True)
    q = db.query(TemporadaFlorConfig).filter(TemporadaFlorConfig.activa == True)
    if especie_padre and especie_padre.strip() and especie_padre.strip().upper() != "ALL":
        q = q.filter(TemporadaFlorConfig.especie_padre.ilike(especie_padre.strip()))
    rows = q.order_by(TemporadaFlorConfig.especie_padre.asc(), TemporadaFlorConfig.semana_inicio.asc()).all()
    return _clean_val({
        "temporadas": [{
            "id": t.id,
            "sede_codigo": t.sede_codigo,
            "especie_padre": t.especie_padre,
            "temporada": t.temporada,
            "semana_inicio": int(t.semana_inicio),
            "semana_fin": int(t.semana_fin),
            "domingo_activo": bool(t.domingo_activo),
            "color_hex": t.color_hex or "",
        } for t in rows],
    })


@router.post("/api/parametrizacion/temporadas")
def post_parametrizacion_temporadas(payload: dict = Body(...), db: Session = Depends(get_db)):
    from app.models.config_models import TemporadaFlorConfig
    from app.core.cache_manager import invalidate_all_sop_caches
    from app.core.database import get_active_sede_id
    from app.services.auditoria_service import registrar_evento_auditoria

    TemporadaFlorConfig.__table__.create(bind=db.get_bind(), checkfirst=True)
    tid = payload.get("id")
    especie_padre = str(payload.get("especie_padre") or "*").strip() or "*"
    temporada = str(payload.get("temporada") or "").strip()
    if not temporada:
        raise HTTPException(status_code=400, detail="Nombre de temporada requerido")
    sem_ini = _parse_num(payload.get("semana_inicio"), "semana_inicio", as_int=True)
    sem_fin = _parse_num(payload.get("semana_fin"), "semana_fin", as_int=True)
    dom_act = bool(payload.get("domingo_activo", False))
    color_hex = str(payload.get("color_hex") or "").strip() or None
    sede_cod = get_active_sede_id()

    t = db.query(TemporadaFlorConfig).filter(TemporadaFlorConfig.id == int(tid)).first() if tid else None
    if not t:
        t = TemporadaFlorConfig(sede_codigo=sede_cod)
        db.add(t)
    t.especie_padre = especie_padre
    t.temporada = temporada
    t.semana_inicio = sem_ini
    t.semana_fin = sem_fin
    t.domingo_activo = dom_act
    t.color_hex = color_hex
    t.activa = True
    db.commit()
    invalidate_all_sop_caches()
    registrar_evento_auditoria(db, *_current_actor(), f"Temporada '{temporada}' ({especie_padre}: {sem_ini}-{sem_fin})")
    return _clean_val({"ok": True, "id": t.id})


@router.delete("/api/parametrizacion/temporadas/{temp_id}")
def delete_parametrizacion_temporadas(temp_id: int, db: Session = Depends(get_db)):
    from app.models.config_models import TemporadaFlorConfig
    from app.core.cache_manager import invalidate_all_sop_caches
    from app.services.auditoria_service import registrar_evento_auditoria

    TemporadaFlorConfig.__table__.create(bind=db.get_bind(), checkfirst=True)
    t = db.query(TemporadaFlorConfig).filter(TemporadaFlorConfig.id == int(temp_id)).first()
    if not t:
        raise HTTPException(status_code=404, detail="Temporada no encontrada")
    nom = t.temporada
    esp = t.especie_padre
    db.delete(t)
    db.commit()
    invalidate_all_sop_caches()
    registrar_evento_auditoria(db, *_current_actor(), f"Eliminación temporada '{nom}' ({esp})")
    return _clean_val({"ok": True})


@router.post("/api/parametrizacion/gobernanza")
def post_parametrizacion_gobernanza(payload: dict = Body(...), db: Session = Depends(get_db)):
    from app.models.config_models import OperacionGobernanzaConfig
    from app.core.cache_manager import invalidate_all_sop_caches
    from app.services.auditoria_service import registrar_evento_auditoria

    g = db.query(OperacionGobernanzaConfig).first()
    if not g:
        raise HTTPException(status_code=404, detail="Gobernanza no encontrada")
    for ik in ("horizonte_corto_plazo_semanas", "horizonte_mediano_plazo_semanas", "horizonte_largo_plazo_semanas", "semanas_piedra", "iteraciones_calibracion"):
        if ik in payload and payload[ik] is not None:
            setattr(g, ik, _parse_num(payload[ik], ik, as_int=True))
    for fk in ("buffer_cap_pct", "tolerancia_cancelacion_pct", "tolerancia_sobrecupo_pct", "umbral_diferencia_despreciable", "minimo_compensacion_esquejes", "alpha_global_default", "meta_wape_pct"):
        if fk in payload and payload[fk] is not None:
            setattr(g, fk, _parse_num(payload[fk], fk))
    db.commit()
    invalidate_all_sop_caches()
    registrar_evento_auditoria(db, *_current_actor(), "Actualización Reglas de Gobernanza S&OP")
    return _clean_val({"ok": True})


@router.get("/api/parametrizacion/backup")
def get_parametrizacion_backup():
    # SEC-AUTH-01 (punto 7): opera sobre la BD de la sede EFECTIVA autorizada. Para CH, el middleware
    # ya exige Super Admin; para fincas != CH, el admin autorizado en esa finca accede a su propia BD.
    from fastapi.responses import FileResponse
    from app.core.paths import get_sede_db_path
    from app.core.database import get_active_sede_id
    db_path = get_sede_db_path(get_active_sede_id())
    if not db_path.exists():
        raise HTTPException(status_code=404, detail="Base de datos no encontrada")
    return FileResponse(str(db_path), media_type="application/octet-stream", filename="planeacion_backup.db")


_ROLES_SUPER = ("super admin", "superadmin", "super administrador")


def _resolver_alcance_actor(db) -> tuple[object, bool, str]:
    """SEC-AUTH-01b: alcance del actor para el CRUD de usuarios/roles (siempre en CH).

    - Super Admin (determinado por el rol del CLAIM): acceso total, SIN requerir fila en CH
      (el middleware no obliga a un Super Admin a existir en CH) -> (None, True, "ALL").
    - No-super: el middleware ya exige que exista y esté activo en CH; se relee su fila para
      obtener la sede REAL (no se confía la sede al claim). Si no existe o está inactivo -> 403
      (nunca se asume "ALL" para un actor desconocido).

    Devuelve (actor_u, is_super, actor_sede). actor_sede == "ALL" => administrador global.
    """
    actor_name, _, actor_rol_claim = _current_actor()
    actor_name = str(actor_name or "")
    if str(actor_rol_claim or "").lower().strip() in _ROLES_SUPER:
        return None, True, "ALL"
    actor_u = db.query(Usuario).filter(Usuario.username == actor_name).first()
    if actor_u is None or not bool(getattr(actor_u, "activo", True)):
        raise HTTPException(status_code=403, detail="Actor no autorizado para la gestión de usuarios")
    actor_sede = str(getattr(actor_u, "sede_codigo", "") or "").upper() or "ALL"
    return actor_u, False, actor_sede


def _puede_gestionar_usuario(is_super: bool, actor_sede: str, target_rol: str, target_sede: str) -> bool:
    """True si el actor puede ver/modificar al usuario objetivo (SEC-AUTH-01b).
    - Una cuenta Super Admin solo la gestiona un Super Admin.
    - Super Admin o Administrador global (sede ALL): cualquier usuario no-super.
    - Administrador de sede X (incluida CH): solo usuarios con sede_codigo == X (ni ALL ni otras)."""
    if "super" in str(target_rol or "").lower():
        return bool(is_super)
    if is_super or actor_sede == "ALL":
        return True
    return str(target_sede or "ALL").upper() == actor_sede


def _exigir_alcance_roles(is_super: bool, actor_sede: str) -> None:
    """Los roles RBAC son globales (viven en CH): solo Super Admin o Administrador de ALL/CH
    puede crearlos, editarlos o eliminarlos. Otra finca -> 403 (SEC-AUTH-01b)."""
    if not (is_super or actor_sede in ("ALL", "CH")):
        raise HTTPException(
            status_code=403,
            detail="Solo un Super Admin o un Administrador de CH/ALL puede gestionar roles globales",
        )


@router.get("/api/usuarios")
def get_usuarios_rbac(db: Session = Depends(get_db_ch)):  # SEC-AUTH-01 (punto 6): usuarios siempre en CH
    from app.models.models import RolPermiso
    from app.core.auth import ALL_SOP_MODULES
    from app.models.config_models import SedeConfig

    from app.core.database import db_sede_key
    actor_name = str(_current_actor()[0] or "")
    ukey = f"{db_sede_key(db)}:{actor_name}"
    now = time.monotonic()
    with _ADMIN_LOCK:
        hit = _USUARIOS_CACHE.get(ukey)
        if hit and (now - hit[0]) < _USUARIOS_TTL_SEC:
            return hit[1]

    _actor_u, actor_is_super, actor_sede = _resolver_alcance_actor(db)

    sedes = [{"codigo": s.codigo, "nombre": s.nombre} for s in db.query(SedeConfig).order_by(SedeConfig.id.asc()).all()]
    q_users = db.query(Usuario).order_by(Usuario.id.asc()).all()
    usuarios = []
    for u in q_users:
        u_rol = str(getattr(u, "rol", "Operador"))
        u_sede = str(getattr(u, "sede_codigo", "ALL") or "ALL").upper()
        # Visibilidad por alcance: solo aparecen los usuarios que el actor puede gestionar
        # (SEC-AUTH-01b). Un admin de sede X no ve cuentas de otras fincas, ALL ni Super Admin.
        if not _puede_gestionar_usuario(actor_is_super, actor_sede, u_rol, u_sede):
            continue
        usuarios.append({
            "id": u.id,
            "username": u.username,
            "nombre": getattr(u, "nombre_completo", None) or u.username,
            "email": getattr(u, "email", "") or "",
            "rol": u_rol,
            "sede_codigo": u_sede,
            "activo": bool(getattr(u, "activo", True)),
        })
    roles = []
    for r in db.query(RolPermiso).order_by(RolPermiso.id.asc()).all():
        try:
            mods = json.loads(r.modulos_json or "[]")
        except Exception as exc:
            logger.warning("Error parseando modulos_json para rol '%s': %s", r.nombre, exc)
            mods = []
        roles.append({
            "id": r.id,
            "nombre": r.nombre,
            "descripcion": r.descripcion or "",
            "modulos": mods,
            "es_sistema": bool(r.es_sistema),
        })
    df_aud = obtener_historial_auditoria(db)
    auditoria = []
    if isinstance(df_aud, pd.DataFrame) and not df_aud.empty:
        for _, r in df_aud.head(120).iterrows():
            auditoria.append({
                "id": r.get("ID"),
                "usuario": r.get("Usuario", "-"),
                "nombre": r.get("Nombre", "-"),
                "rol": r.get("Rol Asignado", "-"),
                "evento": r.get("Evento Registrado", "-"),
                "fecha_hora": r.get("Fecha y Hora", "-"),
                "origen": r.get("Terminal / Origen", "-"),
            })
    tot_cuentas = len(usuarios)
    cuentas_activas = sum(1 for u in usuarios if u["activo"])
    pct_activas = round((cuentas_activas * 100.0 / tot_cuentas), 1) if tot_cuentas > 0 else 100.0
    admins_count = sum(1 for u in usuarios if "admin" in str(u["rol"] or "").lower())
    roles_asignables = roles if actor_is_super else [r for r in roles if "super" not in str(r["nombre"] or "").lower()]

    payload = _clean_val({
        "kpis": {
            "total_cuentas": tot_cuentas,
            "cuentas_activas": cuentas_activas,
            "pct_activas": pct_activas,
            "admins_count": admins_count,
            "roles_count": len(roles),
        },
        "usuarios": usuarios,
        "roles": roles,
        "roles_asignables": roles_asignables,
        "sedes": sedes,
        "modulos_disponibles": list(ALL_SOP_MODULES),
        "auditoria": auditoria,
    })
    with _ADMIN_LOCK:
        _USUARIOS_CACHE[ukey] = (time.monotonic(), payload)
    return payload


@router.post("/api/usuarios/rol")
def post_usuarios_rol(payload: dict = Body(...), db: Session = Depends(get_db_ch)):  # SEC-AUTH-01: roles en CH
    from app.core.auth import guardar_rol_rbac
    from app.core.cache_manager import invalidate_admin_caches
    from app.services.auditoria_service import registrar_evento_auditoria

    _actor_u, is_super, actor_sede = _resolver_alcance_actor(db)
    _exigir_alcance_roles(is_super, actor_sede)
    nombre = str(payload.get("nombre") or "").strip()
    descripcion = str(payload.get("descripcion") or "").strip()
    modulos = payload.get("modulos") or []
    es_nuevo = bool(payload.get("es_nuevo", False))
    ok, msg = guardar_rol_rbac(db, nombre=nombre, modulos=modulos, descripcion=descripcion, es_nuevo=es_nuevo)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    registrar_evento_auditoria(db, *_current_actor(), f"Permisos RBAC guardados para rol '{nombre}'")
    invalidate_admin_caches()
    return _clean_val({"ok": True, "mensaje": msg})


@router.delete("/api/usuarios/rol/{nombre}")
def delete_usuarios_rol(nombre: str, db: Session = Depends(get_db_ch)):  # SEC-AUTH-01: roles en CH
    from app.core.auth import eliminar_rol_rbac
    from app.core.cache_manager import invalidate_admin_caches
    from app.services.auditoria_service import registrar_evento_auditoria

    _actor_u, is_super, actor_sede = _resolver_alcance_actor(db)
    _exigir_alcance_roles(is_super, actor_sede)
    ok, msg = eliminar_rol_rbac(db, nombre)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    registrar_evento_auditoria(db, *_current_actor(), f"Rol RBAC eliminado: '{nombre}'")
    invalidate_admin_caches()
    return _clean_val({"ok": True, "mensaje": msg})


@router.post("/api/parametrizacion/usuarios")
def post_parametrizacion_usuario(payload: dict = Body(...), db: Session = Depends(get_db_ch)):  # SEC-AUTH-01: usuarios en CH
    from app.core.auth import hash_password, validate_password_strength, validate_username
    from app.services.auditoria_service import registrar_evento_auditoria

    username = str(payload.get("username") or "").strip().lower()
    nombre = str(payload.get("nombre_completo") or username).strip()
    email = str(payload.get("email") or "").strip()
    rol = str(payload.get("rol") or "Operador").strip()
    _actor_u, actor_is_super, actor_sede = _resolver_alcance_actor(db)
    if not actor_is_super:
        if "super" in rol.lower():
            raise HTTPException(status_code=403, detail="Solo Super Admin puede asignar el rol Super Admin")
        # Un admin de sede X crea siempre en su propia finca; un admin global (ALL) puede elegir sede.
        sede_codigo = actor_sede if actor_sede != "ALL" else str(payload.get("sede_codigo") or "ALL").strip().upper()
    else:
        sede_codigo = "ALL" if "super" in rol.lower() else str(payload.get("sede_codigo") or "ALL").strip().upper()
    password = str(payload.get("password") or "").strip()
    ok_u, msg_u = validate_username(username)
    if not ok_u:
        raise HTTPException(status_code=400, detail=msg_u)
    ok_p, msg_p = validate_password_strength(password)
    if not ok_p:
        raise HTTPException(status_code=400, detail=msg_p)
    if db.query(Usuario).filter(Usuario.username == username).first():
        raise HTTPException(status_code=400, detail=f"El usuario '{username}' ya existe")

    u = Usuario(
        username=username,
        nombre_completo=nombre,
        email=email or f"{username}@flores.com",
        password_hash=hash_password(password),
        rol=rol,
        sede_codigo=sede_codigo,
        activo=True,
        creado_en=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    )
    db.add(u)
    db.commit()
    db.refresh(u)
    from app.core.cache_manager import invalidate_admin_caches
    registrar_evento_auditoria(db, *_current_actor(), f"Creación de usuario '{u.username}' ({u.rol})")
    invalidate_admin_caches()
    return _clean_val({"ok": True, "id": u.id, "username": u.username})


@router.patch("/api/parametrizacion/usuarios/{user_id}")
def patch_parametrizacion_usuario(user_id: int, payload: dict = Body(...), db: Session = Depends(get_db_ch)):  # SEC-AUTH-01: usuarios en CH
    from app.core.auth import hash_password, invalidate_session_jti, validate_password_strength
    from app.services.auditoria_service import registrar_evento_auditoria

    u = db.query(Usuario).filter(Usuario.id == user_id).first()
    if not u:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    _actor_u, actor_is_super, actor_sede = _resolver_alcance_actor(db)
    # Control de alcance por finca (SEC-AUTH-01b): un admin de sede X solo puede modificar usuarios
    # de su propia finca; nunca cuentas de ALL, de otras fincas ni Super Admin.
    if not _puede_gestionar_usuario(actor_is_super, actor_sede, str(u.rol or ""), str(getattr(u, "sede_codigo", "ALL") or "ALL")):
        if "super" in str(u.rol or "").lower():
            raise HTTPException(status_code=403, detail="Solo Super Admin puede modificar una cuenta Super Admin")
        raise HTTPException(status_code=403, detail="El usuario está fuera de su alcance de finca")
    changes = []
    if "rol" in payload and payload["rol"]:
        new_rol = str(payload["rol"]).strip()
        if not actor_is_super and "super" in new_rol.lower():
            raise HTTPException(status_code=403, detail="Solo Super Admin puede asignar el rol Super Admin")
        u.rol = new_rol
        if "super" in u.rol.lower():
            u.sede_codigo = "ALL"
        changes.append(f"rol={u.rol}")
    if "sede_codigo" in payload and payload["sede_codigo"] is not None:
        if not actor_is_super:
            raise HTTPException(status_code=403, detail="Solo Super Admin puede reasignar fincas")
        u.sede_codigo = "ALL" if "super" in str(u.rol).lower() else str(payload["sede_codigo"]).strip().upper()
        changes.append(f"finca={u.sede_codigo}")
    if "activo" in payload and payload["activo"] is not None:
        u.activo = bool(payload["activo"])
        changes.append(f"activo={u.activo}")
    if "nombre_completo" in payload and payload["nombre_completo"]:
        u.nombre_completo = str(payload["nombre_completo"]).strip()
    if "password" in payload and str(payload["password"] or "").strip():
        new_pwd = str(payload["password"]).strip()
        ok_p, msg_p = validate_password_strength(new_pwd)
        if not ok_p:
            raise HTTPException(status_code=400, detail=msg_p)
        u.password_hash = hash_password(new_pwd)
        changes.append("clave restablecida")
    db.commit()
    if not bool(u.activo) or ("rol" in payload and payload["rol"]):
        invalidate_session_jti(u.username, db=db)
    from app.core.cache_manager import invalidate_admin_caches
    if changes:
        registrar_evento_auditoria(db, *_current_actor(), f"Actualización usuario '{u.username}': {', '.join(changes)}")
    invalidate_admin_caches()
    return _clean_val({"ok": True, "id": u.id, "rol": u.rol, "activo": bool(u.activo)})


@router.patch("/api/parametrizacion/variedades/{variedad_id}/espejo")
def patch_parametrizacion_variedad_espejo(
    variedad_id: int,
    payload: dict = Body(...),
    db: Session = Depends(get_db),
):
    from app.core.cache_manager import invalidate_all_sop_caches
    v = db.query(Variedad).filter(Variedad.id == int(variedad_id)).first()
    if not v:
        raise HTTPException(status_code=404, detail="Variedad no encontrada")
    espejo_raw = str(payload.get("variedad_espejo") or "").strip()
    if espejo_raw and espejo_raw.lower() == str(v.nombre or "").strip().lower():
        raise HTTPException(status_code=400, detail="Una variedad no puede ser espejo de sí misma")
    v.variedad_espejo = espejo_raw or None
    db.commit()
    invalidate_all_sop_caches()
    with _ADMIN_LOCK:
        _PARAMETRIZACION_CACHE.clear()
    return _clean_val({"ok": True, "id": v.id, "nombre": v.nombre, "variedad_espejo": v.variedad_espejo})


@router.post("/api/parametrizacion/variedades/upload")
async def post_parametrizacion_variedades_upload(file: UploadFile = File(...), db: Session = Depends(get_db)):
    from app.core.upload_validator import validar_y_leer_upload

    content = await validar_y_leer_upload(file, (".xlsx", ".xls"))
    buf = io.BytesIO(content)
    buf.name = file.filename or "variedades.xlsx"
    try:
        from app.core.cache_manager import invalidate_all_sop_caches
        res = procesar_archivos_variedades([buf], db=db)
        invalidate_all_sop_caches()
        return _clean_val({"ok": True, "archivo": file.filename, "resultado": res})
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/api/parametrizacion/siembras-historicas/upload")
async def post_parametrizacion_siembras_hist(file: UploadFile = File(...), db: Session = Depends(get_db)):
    from app.core.upload_validator import validar_y_leer_upload

    content = await validar_y_leer_upload(file, (".xlsx", ".xls"))
    buf = io.BytesIO(content)
    buf.name = file.filename or "siembras_historicas.xlsx"
    try:
        from app.core.cache_manager import invalidate_all_sop_caches
        res = importar_siembras_historicas_excel(buf, db=db)
        invalidate_all_sop_caches()
        return _clean_val({"ok": True, "archivo": file.filename, "resultado": res})
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/api/parametrizacion/pedido/upload")
async def post_parametrizacion_pedido_upload(file: UploadFile = File(...)):
    from app.services.mva_service import sincronizar_pedido_consolidado_master
    from app.core.cache_manager import invalidate_all_sop_caches
    from app.core.upload_validator import validar_y_leer_upload

    content = await validar_y_leer_upload(file, (".xlsx", ".xls"))
    buf = io.BytesIO(content)
    buf.name = file.filename or "PedidoConsolidado.xlsx"
    res = sincronizar_pedido_consolidado_master(buf)
    if res.get("status") != "success":
        raise HTTPException(status_code=400, detail=res.get("message", "Error procesando Pedido Consolidado"))
    invalidate_all_sop_caches()
    return _clean_val({"ok": True, "archivo": file.filename, "resultado": res})


@router.post("/api/parametrizacion/presupuesto/upload")
async def post_parametrizacion_presupuesto_upload(file: UploadFile = File(...), db: Session = Depends(get_db)):
    from app.services.presupuesto_service import importar_presupuesto_excel
    from app.core.cache_manager import invalidate_all_sop_caches
    from app.core.upload_validator import validar_y_leer_upload
    from app.services.auditoria_service import registrar_evento_auditoria

    content = await validar_y_leer_upload(file, (".xlsx", ".xls"))
    try:
        res = importar_presupuesto_excel(content, db=db, filename=file.filename or "")
        invalidate_all_sop_caches()
        registrar_evento_auditoria(db, *_current_actor(), f"Carga Presupuesto Producción {res.get('anio')}")
        return _clean_val({"ok": True, "archivo": file.filename, "resultado": res})
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/api/plantillas/{tipo}/download")
def get_plantilla_download(tipo: str, db: Session = Depends(get_db)):
    """Descarga una plantilla oficial .xlsx de TerraPlan para onboarding y cargas masivas."""
    from fastapi import Response
    from app.core.database import get_active_sede_id
    from app.services.plantillas_service import generar_plantilla_excel

    try:
        xlsx_bytes, filename = generar_plantilla_excel(tipo, sede_codigo=get_active_sede_id())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@router.post("/api/parametrizacion/estructura/upload")
async def post_parametrizacion_estructura_upload(file: UploadFile = File(...), db: Session = Depends(get_db)):
    """Importa Bloques, Naves, Camas y Áreas desde plantilla Excel a SQLite de la sede activa."""
    from app.core.cache_manager import invalidate_all_sop_caches
    from app.core.database import get_active_sede_id
    from app.core.upload_validator import validar_y_leer_upload
    from app.services.auditoria_service import registrar_evento_auditoria
    from app.services.plantillas_service import importar_estructura_excel

    content = await validar_y_leer_upload(file, (".xlsx", ".xls"))
    try:
        res = importar_estructura_excel(content, db=db, sede_codigo=get_active_sede_id())
        invalidate_all_sop_caches()
        registrar_evento_auditoria(
            db,
            *_current_actor(),
            f"Carga Estructura Bloques/Camas ({res.get('bloques')} bloques, {res.get('camas_totales')} camas)",
        )
        return _clean_val({"ok": True, "archivo": file.filename, "resultado": res})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/api/onboarding/salud")
def get_onboarding_salud(db: Session = Depends(get_db)):
    """Retorna diagnóstico de preparación de la sede activa para el Asistente de Onboarding."""
    from app.core.database import get_active_sede_id
    from app.services.plantillas_service import obtener_salud_onboarding

    return _clean_val(obtener_salud_onboarding(db, sede_codigo=get_active_sede_id()))


@router.get("/api/parametrizacion/backup/download")
def get_parametrizacion_backup_download(db: Session = Depends(get_db)):
    """Genera y descarga un respaldo consistente en caliente de la base de datos SQLite (SSOT)."""
    import sqlite3
    import tempfile
    from datetime import datetime
    from pathlib import Path
    from fastapi import Response
    from app.core.paths import get_sede_db_path
    from app.core.database import get_active_sede_id
    from app.services.auditoria_service import registrar_evento_auditoria

    # SEC-AUTH-01 (punto 7): respaldo de la BD de la sede EFECTIVA autorizada (CH solo Super Admin).
    db_path = get_sede_db_path(get_active_sede_id())
    if not db_path.exists():
        raise HTTPException(status_code=404, detail="Base de datos SQLite no encontrada")

    tmp_fd, tmp_name = tempfile.mkstemp(suffix=".db")
    os.close(tmp_fd)
    tmp_path = Path(tmp_name)
    try:
        src = sqlite3.connect(str(db_path), timeout=30)
        dst = sqlite3.connect(str(tmp_path), timeout=30)
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()
        payload = tmp_path.read_bytes()
    finally:
        tmp_path.unlink(missing_ok=True)

    ts = datetime.now().strftime("%Y%m%d_%H%M")
    registrar_evento_auditoria(db, *_current_actor(), f"Descarga respaldo SQLite ({len(payload)} bytes)")
    return Response(
        content=payload,
        media_type="application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="planeacion_backup_{ts}.db"'},
    )


@router.post("/api/parametrizacion/backup/restore")
async def post_parametrizacion_backup_restore(file: UploadFile = File(...), db: Session = Depends(get_db)):
    """Valida integridad y restaura una copia de respaldo (.db) sobre la base de datos SQLite activa."""
    import shutil
    import sqlite3
    import tempfile
    from datetime import datetime
    from pathlib import Path
    from app.core.cache_manager import invalidate_all_sop_caches
    from app.core.database import get_active_sede_id, liberar_engine_sede
    from app.core.paths import get_sede_db_path
    from app.services.auditoria_service import registrar_evento_auditoria

    # SEC-AUTH-01 (punto 7): restaura sobre la BD de la sede EFECTIVA autorizada y libera el engine de
    # ESA sede (no solo el de CH). Para CH, el middleware ya exige Super Admin.
    sede_efectiva = get_active_sede_id()
    content = await file.read()
    if not content or not content.startswith(b"SQLite format 3\x00"):
        raise HTTPException(status_code=400, detail="El archivo no corresponde a una base de datos SQLite válida (.db).")

    tmp_fd, tmp_name = tempfile.mkstemp(suffix=".db")
    os.close(tmp_fd)
    tmp_path = Path(tmp_name)
    try:
        tmp_path.write_bytes(content)
        conn = sqlite3.connect(str(tmp_path), timeout=15)
        try:
            chk = conn.execute("PRAGMA integrity_check").fetchone()
            if not chk or str(chk[0]).lower() != "ok":
                raise HTTPException(status_code=400, detail="El respaldo falló la verificación de integridad SQLite.")
            tbls = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            requeridas = {"usuarios", "sedes_config", "variedades"}
            faltantes = requeridas - tbls
            if faltantes:
                raise HTTPException(
                    status_code=400,
                    detail=f"El respaldo no contiene tablas esenciales de TerraPlan ({', '.join(sorted(faltantes))}).",
                )
        finally:
            conn.close()

        db_path = get_sede_db_path(sede_efectiva)
        db.close()
        liberar_engine_sede(sede_efectiva)

        if db_path.exists():
            # Copia previa automática antes de reemplazar (SEC-AUTH-01 CUIDADO: conservarla).
            bak_path = db_path.with_name(f"{db_path.stem}.pre_restore_{datetime.now().strftime('%Y%m%d_%H%M%S')}.bak")
            shutil.copy2(db_path, bak_path)

        # Limpiar WAL/SHM previos si existen antes de reemplazar
        for suffix in ("-wal", "-shm"):
            sidecar = Path(f"{db_path}{suffix}")
            if sidecar.exists():
                sidecar.unlink(missing_ok=True)

        shutil.copy2(tmp_path, db_path)
        from app.core.auth import invalidate_session_jti
        from app.core.database import SessionLocal
        invalidate_all_sop_caches()
        invalidate_session_jti(None)
        audit_db = SessionLocal()
        try:
            registrar_evento_auditoria(audit_db, *_current_actor(), f"Restauración respaldo SQLite: {file.filename}")
        finally:
            audit_db.close()
        return _clean_val({"ok": True, "archivo": file.filename, "bytes": len(content)})
    finally:
        tmp_path.unlink(missing_ok=True)


@router.post("/api/exportar-excel")
def exportar_tabla_excel(payload: dict[str, Any] = Body(...)):
    """Genera un archivo .xlsx formateado a partir de cabeceras y filas tabulares."""
    import re
    from fastapi.responses import Response
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    raw_name = str(payload.get("filename") or "export.xlsx").strip()
    safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", raw_name)
    if not safe_name.lower().endswith(".xlsx"):
        safe_name = f"{safe_name}.xlsx"
    sheet_name = re.sub(r"[:\\/?*\[\]]+", " ", str(payload.get("sheet_name") or "Datos")).strip()[:31] or "Datos"
    headers = [str(h) for h in (payload.get("headers") or [])]
    rows = payload.get("rows") or []

    wb = Workbook()
    ws = wb.active
    ws.title = sheet_name

    hdr_fill = PatternFill(start_color="1B4332", end_color="1B4332", fill_type="solid")
    hdr_font = Font(bold=True, color="FFFFFF", size=10)
    hdr_align = Alignment(horizontal="center", vertical="center")

    if headers:
        ws.append(headers)
        for col_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=1, column=col_idx)
            cell.fill = hdr_fill
            cell.font = hdr_font
            cell.alignment = hdr_align
        ws.freeze_panes = "A2"

    for row in rows:
        ws.append([("" if v is None else v) for v in (row or [])])

    for col_idx in range(1, max(len(headers), 1) + 1):
        max_len = 10
        for r_idx in range(1, ws.max_row + 1):
            val = ws.cell(row=r_idx, column=col_idx).value
            if val is not None:
                max_len = max(max_len, min(42, len(str(val)) + 3))
        ws.column_dimensions[get_column_letter(col_idx)].width = max_len

    buf = io.BytesIO()
    wb.save(buf)
    return Response(
        content=buf.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}"'},
    )


@router.get("/api/system/lan-info")
def obtener_lan_info():
    """Detecta la IP LAN local del servidor para generar el QR de vinculación APK."""
    import socket

    lan_ip = "127.0.0.1"
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            lan_ip = s.getsockname()[0]
    except Exception:
        try:
            lan_ip = socket.gethostbyname(socket.gethostname())
        except Exception:
            lan_ip = "127.0.0.1"
    port = int(os.getenv("PORT", "8000") or 8000)
    return {"lan_ip": lan_ip, "port": port, "suggested_url": f"http://{lan_ip}:{port}"}



