"""
SOP-LOGIC-07b (Parte 1): ocupación diaria de los bancos de enraizamiento.

Una partida ocupa banco en el intervalo [clavado, siembra): entra el día que se clava y deja de ocupar
el día que se siembra (ese día ya sale a campo). El pico por semana ISO es el día de mayor ocupación de
esa semana. No hay tope en el código; el tope (capacidad normal/máxima) lo aplica el nivelador y la UI.

Dos formas de fechar una partida (se comparan para auditar el modelo):

- COMPARACIÓN (banco fijo por desfase de semanas): clavado = lunes de la semana de enraizamiento + día
  programado; siembra = mismo día de la semana, en la semana de siembra. El banco queda en múltiplos de 7
  (2 sem = 14 adelantada, 3 = 21 normal, 4 = 28 pospuesta). Es el modelo con el que la auditoría sacó los
  picos de referencia.
- DEFINITIVO (fechas exactas): cada partida trae su fecha de clavado y de siembra propuestas por
  frio_banco (banco 18..25, no atado al día de la semana del clavado).

Los "reales" ya clavados (hasta la semana de corte) traen su fecha de clavado real y permanecen
DIAS_PERMANENCIA_BANCO días salvo que se indique otra siembra.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Iterable, Optional

from app.services.enraizamiento.helpers import DIAS_PERMANENCIA_BANCO
from app.services.enraizamiento.frio_banco import lunes_de_semana

DIAS_ORDEN = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]
_DIA_OFFSET = {d: i for i, d in enumerate(DIAS_ORDEN)}


def _offset_dia(dia_nombre: Optional[str]) -> int:
    return _DIA_OFFSET.get(str(dia_nombre or "Lunes").strip().capitalize(), 0)


def fecha_desde_semana_dia(sem: str, dia_nombre: Optional[str]) -> date:
    """Fecha del día nombrado dentro de la semana ISO (Lunes = lunes de la semana)."""
    return lunes_de_semana(sem) + timedelta(days=_offset_dia(dia_nombre))


def banco_fijo_dias(sem_enraiz: str, sem_siembra: str) -> int:
    """Días de banco del modelo de comparación: (semanas de desfase) * 7."""
    c = fecha_desde_semana_dia(sem_enraiz, "Lunes")
    s = fecha_desde_semana_dia(sem_siembra, "Lunes")
    return (s - c).days


def partida_comparacion(sem_enraiz: str, sem_siembra: str, dia_programado: str, esquejes: int) -> dict:
    """Partida fechada en el modelo de comparación: siembra atada al mismo día de la semana del clavado."""
    clavado = fecha_desde_semana_dia(sem_enraiz, dia_programado)
    siembra = fecha_desde_semana_dia(sem_siembra, dia_programado)
    return {"esquejes": int(esquejes or 0), "clavado": clavado, "siembra": siembra}


def partida_real(sem_enraiz: str, dia_clavado: str, esquejes: int,
                 permanencia_dias: int = DIAS_PERMANENCIA_BANCO, siembra: Optional[date] = None) -> dict:
    """Partida ya clavada (real): clavado por semana+día; siembra = clavado + permanencia salvo que se dé."""
    clavado = fecha_desde_semana_dia(sem_enraiz, dia_clavado)
    s = siembra if siembra is not None else clavado + timedelta(days=permanencia_dias)
    return {"esquejes": int(esquejes or 0), "clavado": clavado, "siembra": s}


def ocupacion_diaria(partidas: Iterable[dict], inicio: Optional[date] = None,
                     fin: Optional[date] = None) -> dict:
    """Esquejes en banco por día. Cada partida ocupa [clavado, siembra). Devuelve {date: esquejes}."""
    ocup: dict = {}
    for p in partidas:
        clav = p["clavado"]
        siem = p["siembra"]
        esq = int(p.get("esquejes", 0) or 0)
        if esq <= 0 or siem <= clav:
            continue
        d = clav
        while d < siem:
            if (inicio is None or d >= inicio) and (fin is None or d <= fin):
                ocup[d] = ocup.get(d, 0) + esq
            d += timedelta(days=1)
    return ocup


def pico_por_semana(ocupacion: dict) -> dict:
    """De {date: esquejes} a {semana_iso 'SYYYYWW': (fecha_pico, esquejes_pico)}."""
    por_sem: dict = {}
    for d, esq in ocupacion.items():
        y, w, _ = d.isocalendar()
        sem = f"S{y:04d}{w:02d}"
        if sem not in por_sem or esq > por_sem[sem][1]:
            por_sem[sem] = (d, esq)
    return dict(sorted(por_sem.items()))


def carga_maxima_diaria(ocupacion: dict) -> tuple:
    """(fecha, esquejes) del día de mayor ocupación de todo el horizonte; (None, 0) si vacío."""
    if not ocupacion:
        return (None, 0)
    d = max(ocupacion, key=lambda k: ocupacion[k])
    return (d, ocupacion[d])
