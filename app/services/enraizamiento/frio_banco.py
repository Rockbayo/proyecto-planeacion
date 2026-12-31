"""
SOP-LOGIC-07b (Parte 1): viabilidad de una semana de siembra por DÍAS EXACTOS de cuarto frío y banco.

Reglas de negocio fijadas por el usuario (los límites son constantes nuevas de 07b; NO tocan
SEMANAS_ENRAIZAMIENTO=3 ni DIAS_PERMANENCIA_BANCO=21, que siguen siendo el calendario normal):

- Jueves de llegada normal = jueves de la semana ANTERIOR a la del pedido. El material que llegó
  anticipado también cuenta su frío desde su jueves normal.
- Días de frío  = fecha de clavado - jueves de llegada normal; máx 14.
- Días de banco = fecha de siembra - fecha de clavado; 18..25.
- El jueves es la LLEGADA, no el clavado. Se clava cualquier día operativo (lunes a sábado) que cumpla
  frío ≤14 y banco 18..25. No se propone clavar el mismo jueves de llegada (frío 0): el material se
  registra el lunes siguiente tras revisarlo, así que el clavado más temprano es ese lunes (4 días de
  frío) y lo normal es esa semana siguiente.
- Una semana de siembra es viable solo si existe un día de clavado que cumpla AMBOS rangos y no sea una
  fecha ya pasada (contra una fecha de referencia inyectada, no el reloj). Entre los clavados viables se
  elige el de banco más cercano a 21; si empatan, el de menos frío (clavado más temprano). Lo ya clavado
  no vuelve a frío: su frío queda fijo y solo se mueve la siembra dentro de 18..25.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Optional

from app.services.enraizamiento_service import restar_semanas_iso, normalizar_codigo_semana

FRIO_MIN_DIAS = 4   # primer día operativo (lunes siguiente a la llegada del jueves): registro tras revisión
FRIO_MAX_DIAS = 14
BANCO_MIN_DIAS = 18
BANCO_MAX_DIAS = 25
BANCO_OBJETIVO_DIAS = 21


def _iso_a_partes(sem: str) -> tuple:
    s = normalizar_codigo_semana(str(sem)).replace("S", "").strip()
    return int(s[:4]), int(s[4:])


def jueves_llegada_normal(sem_pedido: str) -> date:
    """Jueves de la semana anterior a la del pedido (día de llegada normal del material)."""
    y, w = _iso_a_partes(restar_semanas_iso(sem_pedido, 1))
    return date.fromisocalendar(y, w, 4)  # ISO weekday 4 = jueves


def lunes_de_semana(sem: str) -> date:
    y, w = _iso_a_partes(sem)
    return date.fromisocalendar(y, w, 1)  # ISO weekday 1 = lunes


def _es_operativo(d: date, festivos: Optional[set] = None) -> bool:
    # lunes(1) a sábado(6); domingo(7) y festivos no son operativos.
    if d.isoweekday() > 6:
        return False
    if festivos and d.isoformat() in festivos:
        return False
    return True


def dias_frio(jueves_llegada: date, clavado: date) -> int:
    return (clavado - jueves_llegada).days


def dias_banco(clavado: date, siembra: date) -> int:
    return (siembra - clavado).days


def clavados_candidatos(jueves_llegada: date, ref: Optional[date] = None,
                        festivos: Optional[set] = None) -> list:
    """Días de clavado posibles: operativos (lun-sáb, sin festivos) con frío entre 4 (lunes siguiente a la
    llegada) y 14, que no sean fecha pasada frente a la referencia inyectada. festivos: set de 'YYYY-MM-DD'."""
    ref = ref or date.today()
    out = []
    for k in range(FRIO_MIN_DIAS, FRIO_MAX_DIAS + 1):
        d = jueves_llegada + timedelta(days=k)
        if _es_operativo(d, festivos) and d >= ref:
            out.append(d)
    return out


def clavados_viables(jueves_llegada: date, siembra: date, ref: Optional[date] = None,
                     festivos: Optional[set] = None) -> list:
    """Clavados candidatos cuyo banco cae en 18..25 para esa siembra. Lista de (clavado, frio, banco)."""
    out = []
    for clav in clavados_candidatos(jueves_llegada, ref, festivos):
        banco = dias_banco(clav, siembra)
        if BANCO_MIN_DIAS <= banco <= BANCO_MAX_DIAS:
            out.append((clav, dias_frio(jueves_llegada, clav), banco))
    return out


def evaluar_siembra(
    jueves_llegada: date,
    siembra: date,
    hoy: Optional[date] = None,
    clavado_fijo: Optional[date] = None,
) -> dict:
    """
    ¿Es viable sembrar esa semana respetando frío (4..14) y banco (18..25)?

    Devuelve dict: viable, clavado, dias_frio, dias_banco, motivo. Con clavado_fijo (lote ya clavado) el
    frío no se limita: solo se valida el banco. Sin él, propone el clavado por el criterio 4 (banco más
    cercano a 21; si empata, menos frío). El nivelado de banco (criterios 2 y 3) lo hace el asignador
    global, que usa clavados_viables; aquí queda el criterio de respaldo y la viabilidad.
    """
    hoy = hoy or date.today()

    if clavado_fijo is not None:
        banco = (siembra - clavado_fijo).days
        frio = max(0, (clavado_fijo - jueves_llegada).days)
        if siembra < hoy:
            return {"viable": False, "clavado": clavado_fijo, "dias_frio": frio, "dias_banco": banco,
                    "motivo": "la siembra propuesta ya pasó"}
        if BANCO_MIN_DIAS <= banco <= BANCO_MAX_DIAS:
            return {"viable": True, "clavado": clavado_fijo, "dias_frio": frio, "dias_banco": banco,
                    "motivo": f"ya clavado: {banco} días de banco"}
        return {"viable": False, "clavado": clavado_fijo, "dias_frio": frio, "dias_banco": banco,
                "motivo": f"banco {banco} días fuera de 18–25 para lo ya clavado"}

    viables = clavados_viables(jueves_llegada, siembra, hoy)
    if not viables:
        # Explicar por qué no hay clavado viable (banco mínimo/máximo contra el frío disponible).
        clav_tope = jueves_llegada + timedelta(days=FRIO_MAX_DIAS)
        clav_piso = jueves_llegada + timedelta(days=FRIO_MIN_DIAS)
        banco_min_posible = (siembra - clav_tope).days   # con el máximo frío (clavado más tarde)
        banco_max_posible = (siembra - clav_piso).days   # con el mínimo frío operativo (clavado más temprano)
        if banco_min_posible > BANCO_MAX_DIAS:
            motivo = (f"aun con 14 días de frío el banco sería {banco_min_posible} días (>25): "
                      f"la siembra queda demasiado lejos del clavado")
        elif banco_max_posible < BANCO_MIN_DIAS:
            motivo = (f"aun con el mínimo frío el banco sería {banco_max_posible} días (<18): "
                      f"la siembra queda demasiado cerca del clavado")
        else:
            motivo = "no hay día operativo de clavado que cumpla frío ≤14 y banco 18–25 sin fecha pasada"
        return {"viable": False, "clavado": None, "dias_frio": None, "dias_banco": None, "motivo": motivo}

    # Mejor: banco más cercano a 21; si empatan, menos frío (clavado más temprano).
    clav, frio, banco = min(viables, key=lambda t: (abs(t[2] - BANCO_OBJETIVO_DIAS), t[1]))
    return {"viable": True, "clavado": clav, "dias_frio": frio, "dias_banco": banco,
            "motivo": f"{frio} días de frío y {banco} de banco"}
