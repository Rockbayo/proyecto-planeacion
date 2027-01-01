"""Submódulo de cálculo y proyección de mano de obra de Enraizamiento."""
from sqlalchemy.orm import Session

from app.services.enraizamiento.helpers import (
    HORAS_JORNADA,
    RENDIMIENTO_APRENDIZAJE,
    RENDIMIENTO_NORMAL,
    RENDIMIENTO_REFUERZO,
    TOTAL_HORAS_SEMANA_ESTANDAR,
    calcular_bandejas_redondeadas,
    normalizar_codigo_semana,
    sumar_semanas_iso,
)


def calcular_mano_obra_enraizamiento(esquejes_por_dia: dict, config_cuadrilla: dict = None,
                                     bandejas_por_dia: dict = None) -> dict:
    """
    Calcula las horas-hombre y operarios requeridos por día y por semana,
    según la composición de la cuadrilla y sus rendimientos estándar.

    bandejas_por_dia (opcional): bandejas ya sumadas POR FILA para cada día (criterio único del plano). Si
    se pasa, se usan tal cual y el total semanal es su suma; si no, se redondea a partir de los esquejes del
    día (compatibilidad), lo que puede diferir por unidades del total por fila.
    """
    if not config_cuadrilla:
        config_cuadrilla = {
            "num_normal": 6,
            "num_refuerzo": 0,
            "num_aprendizaje": 0,
            "rend_normal": RENDIMIENTO_NORMAL,
            "rend_refuerzo": RENDIMIENTO_REFUERZO,
            "rend_aprendizaje": RENDIMIENTO_APRENDIZAJE
        }

    n_norm = int(config_cuadrilla.get("num_normal", 6))
    n_ref = int(config_cuadrilla.get("num_refuerzo", 0))
    n_apr = int(config_cuadrilla.get("num_aprendizaje", 0))
    total_operarios_fijos = n_norm + n_ref + n_apr

    r_norm = float(config_cuadrilla.get("rend_normal", RENDIMIENTO_NORMAL))
    r_ref = float(config_cuadrilla.get("rend_refuerzo", RENDIMIENTO_REFUERZO))
    r_apr = float(config_cuadrilla.get("rend_aprendizaje", RENDIMIENTO_APRENDIZAJE))

    if total_operarios_fijos > 0:
        rendimiento_ponderado = (
            (n_norm * r_norm) + (n_ref * r_ref) + (n_apr * r_apr)
        ) / total_operarios_fijos
    else:
        rendimiento_ponderado = r_norm

    horas_requeridas_por_dia = {}
    operarios_requeridos_por_dia = {}
    balance_operarios_por_dia = {}
    estados_por_dia = {}

    dias = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado"]

    # Captura las bandejas por fila recibidas ANTES de reutilizar el nombre para la salida por día.
    bandejas_in = bandejas_por_dia or {}
    bandejas_por_dia = {}
    for d in dias:
        esq_d = esquejes_por_dia.get(d, 0)
        h_jornada = HORAS_JORNADA.get(d, 7.5)
        # Criterio único: si llegan las bandejas ya sumadas por fila, se usan; si no, se redondean del día.
        bandejas_por_dia[d] = int(bandejas_in[d]) if d in bandejas_in else calcular_bandejas_redondeadas(esq_d)

        h_req = round(esq_d / rendimiento_ponderado, 2) if rendimiento_ponderado > 0 else 0.0
        horas_requeridas_por_dia[d] = h_req

        # Operarios requeridos para cumplir la meta en la jornada legal del día
        op_req = round(h_req / h_jornada, 1) if h_jornada > 0 else 0.0
        operarios_requeridos_por_dia[d] = op_req

        # Balance vs cuadrilla disponible
        balance = round(total_operarios_fijos - op_req, 1)
        balance_operarios_por_dia[d] = balance

        if op_req == 0:
            estados_por_dia[d] = "⚪ SIN CLAVADO"
        elif balance >= 0:
            estados_por_dia[d] = "🟢 CAPACIDAD CUBIERTA"
        elif balance >= -1.0:
            estados_por_dia[d] = "🟡 AJUSTADO (Posible H. Extra)"
        else:
            estados_por_dia[d] = f"🔴 SOBRECARGA (+{abs(balance):.0f} refuerzos necesarios)"

    total_esquejes_sem = sum(esquejes_por_dia.get(d, 0) for d in dias)
    total_horas_req_sem = sum(horas_requeridas_por_dia.values())
    total_bandejas_sem = sum(bandejas_por_dia.values())
    prom_operarios_req = (
        round(total_horas_req_sem / TOTAL_HORAS_SEMANA_ESTANDAR, 1)
        if TOTAL_HORAS_SEMANA_ESTANDAR > 0 else 0.0
    )

    return {
        "rendimiento_ponderado": round(rendimiento_ponderado, 1),
        "total_operarios_fijos": total_operarios_fijos,
        "total_esquejes": total_esquejes_sem,
        "total_bandejas": total_bandejas_sem,
        "total_horas_requeridas": round(total_horas_req_sem, 1),
        "promedio_operarios_requeridos": prom_operarios_req,
        "balance_semanal_operarios": round(total_operarios_fijos - prom_operarios_req, 1),
        "horas_requeridas_por_dia": horas_requeridas_por_dia,
        "operarios_requeridos_por_dia": operarios_requeridos_por_dia,
        "balance_operarios_por_dia": balance_operarios_por_dia,
        "bandejas_por_dia": bandejas_por_dia,
        "estados_por_dia": estados_por_dia
    }

def listar_meses_proyeccion_mo(semana_base: str, horizonte: int = 52) -> tuple[list[dict], list[tuple[str, str, str]]]:
    """Retorna en <1ms los meses disponibles y la lista (sem_i, mes_key, mes_label) sin calcular planos."""
    from datetime import date as _date
    _MESES_ES = ("", "Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic")
    sem_base_norm = normalizar_codigo_semana(semana_base)
    n_sems = max(1, min(int(horizonte or 52), 52))
    meses_disp: list[dict] = []
    vistos: set[str] = set()
    semanas_meta: list[tuple[str, str, str]] = []
    for offset in range(1, n_sems + 1):
        sem_i = normalizar_codigo_semana(sumar_semanas_iso(sem_base_norm, offset))
        try:
            d_lun = _date.fromisocalendar(int(sem_i[:4]), int(sem_i[4:6]), 1)
            mes_key = f"{d_lun.year:04d}-{d_lun.month:02d}"
            mes_label = f"{_MESES_ES[d_lun.month]} {d_lun.year}"
        except Exception:
            mes_key = ""
            mes_label = ""
        semanas_meta.append((sem_i, mes_key, mes_label))
        if mes_key and mes_key not in vistos:
            vistos.add(mes_key)
            meses_disp.append({"key": mes_key, "label": mes_label})
    return meses_disp, semanas_meta

def proyectar_mano_obra_semanal(
    db: Session,
    semana_base: str,
    horizonte: int = 52,
    config_cuadrilla: dict = None,
    meses_filtro: list[str] | None = None,
) -> list[dict]:
    """
    Genera la proyección de mano de obra en totales semanales únicamente para las
    semanas de los meses solicitados en `meses_filtro` (o todas si `meses_filtro` es None).
    """
    from app.services.enraizamiento.plano_service import generar_plano_enraizamiento_semanal
    _, semanas_meta = listar_meses_proyeccion_mo(semana_base, horizonte)
    filtro_set = {m.strip() for m in (meses_filtro or []) if m.strip()}
    filas = []
    for sem_i, mes_key, mes_label in semanas_meta:
        if meses_filtro is not None and mes_key not in filtro_set:
            continue
        plano_i = generar_plano_enraizamiento_semanal(
            db=db,
            semana_enraizamiento=sem_i,
            config_cuadrilla=config_cuadrilla,
            base_capacidad="std_5200",
        )
        kpis_i = plano_i.get("kpis", {}) if isinstance(plano_i, dict) else {}
        mo_i = plano_i.get("resumen_mano_obra", {}) if isinstance(plano_i, dict) else {}
        tot_esq = int(round(float(kpis_i.get("total_esquejes", 0) or 0)))
        tot_ban = int(round(float(kpis_i.get("total_bandejas", 0) or 0)))
        tot_cam = round(float(kpis_i.get("total_camas", 0) or 0), 1)
        h_req = round(float(mo_i.get("total_horas_requeridas", kpis_i.get("horas_requeridas", 0)) or 0), 1)
        h_disp = round(float(mo_i.get("total_horas_disponibles", kpis_i.get("horas_disponibles", 0)) or 0), 1)
        ops_fijos = int(mo_i.get("total_operarios_fijos", 4) or 4)
        h_std_sem = TOTAL_HORAS_SEMANA_ESTANDAR if TOTAL_HORAS_SEMANA_ESTANDAR > 0 else 42.0
        ops_req = round(h_req / h_std_sem, 1) if h_req > 0 else 0.0
        brecha_ops = round(ops_fijos - ops_req, 1)
        if tot_esq == 0:
            estado = "Sin Demanda"
        elif brecha_ops >= 0:
            estado = "Capacidad Cubierta"
        elif brecha_ops >= -1.5:
            estado = "Ajustado / Refuerzo Leve"
        else:
            estado = "Requiere Refuerzo"
        filas.append({
            "semana": sem_i,
            "semana_label": f"S{sem_i[2:]}" if len(sem_i) >= 6 else sem_i,
            "mes_key": mes_key,
            "mes_label": mes_label,
            "temporada": str(plano_i.get("temporada") or "Regular"),
            "total_esquejes": tot_esq,
            "total_bandejas": tot_ban,
            "total_camas": tot_cam,
            "horas_requeridas": h_req,
            "horas_disponibles": h_disp,
            "operarios_fijos": ops_fijos,
            "operarios_requeridos": ops_req,
            "brecha_operarios": brecha_ops,
            "estado": estado,
        })
    return filas
