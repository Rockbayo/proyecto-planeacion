"""
SOP-LOGIC-07b (Parte 1): elección del día de clavado con nivelado SUAVE del banco.

Objetivo del usuario: las naves 3 y 4 se quedan como banco y NO quiere apretar los procesos. Entonces el
nivelado no persigue un tope: reparte el clavado para bajar el pico de banco sin concentrar clavado ni
siembra en días extremos, y solo mientras el movimiento diario no pase de un tope parametrizable
(TOPE_MOVIMIENTO_DIARIO_DEF, supuesto de Auditoría ≈115.000 esquejes/día). Si bajar más el pico exigiera
mover por encima de ese tope, se deja el AVISO de banco en vez de forzar.

Capacidad de banco por sede y vigencia (NO se guardan cifras reales en el código):
- normal  = con caminos.
- maximo  = sin caminos (apretado).
- adicional = espacio extra por vigencia (p.ej. naves usadas como banco), que suma a ambos sin contarse
  como camas de siembra.
Aviso por día: verde ≤ normal; amarillo entre normal y maximo ("requiere trabajar sin caminos"); rojo por
encima de maximo ("no cabe").

Este módulo trabaja con fechas y cantidades ya resueltas; no toca la base ni genera el plano.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Iterable, Optional

from app.services.enraizamiento.ocupacion_banco import (
    ocupacion_diaria,
    pico_por_semana,
    carga_maxima_diaria,
)

TOPE_MOVIMIENTO_DIARIO_DEF = 115_000  # supuesto de Auditoría; parámetro, no regla fija

VERDE, AMARILLO, ROJO = "verde", "amarillo", "rojo"


def capacidad_vigente(cap_schedule: Optional[list], sem_iso: str) -> Optional[dict]:
    """Capacidad efectiva para una semana ISO 'SYYYYWW'.

    cap_schedule: lista de tramos {"desde": "S202601", "normal": int, "maximo": int, "adicional": int}
    ordenados o no; se toma el tramo vigente más reciente con desde <= sem. Devuelve
    {"normal", "maximo"} ya con el adicional sumado, o None si no hay capacidad configurada.
    """
    if not cap_schedule:
        return None
    vig = None
    for t in sorted(cap_schedule, key=lambda x: str(x.get("desde", ""))):
        if str(t.get("desde", "")) <= str(sem_iso):
            vig = t
    if vig is None:
        return None
    adic = int(vig.get("adicional", 0) or 0)
    normal = vig.get("normal")
    maximo = vig.get("maximo")
    return {
        "normal": (int(normal) + adic) if normal is not None else None,
        "maximo": (int(maximo) + adic) if maximo is not None else None,
    }


def clasificar_dia(esquejes: int, cap: Optional[dict]) -> str:
    """verde/amarillo/rojo para la ocupación de un día contra la capacidad vigente (o verde si no hay)."""
    if not cap:
        return VERDE
    maximo = cap.get("maximo")
    normal = cap.get("normal")
    if maximo is not None and esquejes > maximo:
        return ROJO
    if normal is not None and esquejes > normal:
        return AMARILLO
    return VERDE


def avisos_banco(ocupacion: dict, cap_schedule: Optional[list]) -> list:
    """Días con aviso amarillo/rojo. Lista de dicts {fecha, esquejes, nivel, excedente, texto}."""
    out = []
    for d in sorted(ocupacion):
        esq = ocupacion[d]
        y, w, _ = d.isocalendar()
        cap = capacidad_vigente(cap_schedule, f"S{y:04d}{w:02d}")
        nivel = clasificar_dia(esq, cap)
        if nivel == VERDE:
            continue
        if nivel == ROJO:
            exced = esq - cap["maximo"]
            texto = f"no cabe: {exced:,} esquejes sobre el máximo"
        else:
            exced = esq - cap["normal"]
            texto = f"requiere trabajar sin caminos: {exced:,} sobre lo normal"
        out.append({"fecha": d, "esquejes": esq, "nivel": nivel, "excedente": exced, "texto": texto})
    return out


def _pares_validos(p: dict) -> list:
    """Pares (clavado, siembra) de una partida, como lista de tuplas date."""
    return [tuple(par) for par in (p.get("pares") or []) if par]


def _idx_base(p: dict) -> int:
    """Par de arranque: el de banco más cercano a 21; si empatan, el clavado más temprano."""
    pares = _pares_validos(p)
    if not pares:
        return -1
    if p.get("base") is not None and 0 <= p["base"] < len(pares):
        return p["base"]
    return min(range(len(pares)),
               key=lambda k: (abs((pares[k][1] - pares[k][0]).days - 21), pares[k][0]))


def cargas_clavado_siembra(partidas: list, asign: list) -> tuple:
    """(clavado_por_dia, siembra_por_dia): esquejes clavados y sembrados cada día según la asignación."""
    clav: dict = {}
    siem: dict = {}
    for i, p in enumerate(partidas):
        pares = _pares_validos(p)
        if asign[i] < 0 or asign[i] >= len(pares):
            continue
        c, s = pares[asign[i]]
        esq = int(p.get("esquejes", 0) or 0)
        clav[c] = clav.get(c, 0) + esq
        siem[s] = siem.get(s, 0) + esq
    return dict(sorted(clav.items())), dict(sorted(siem.items()))


def nivelar_clavado(
    partidas: list,
    cap_schedule: Optional[list] = None,
    tope_clavado_dia: int = TOPE_MOVIMIENTO_DIARIO_DEF,
    tope_siembra_dia: Optional[int] = None,
) -> dict:
    """Elige para cada partida UN par (día de clavado, día de siembra), nivelando el banco de forma suave.

    partidas: cada una {"esquejes": int, "pares": [(clavado:date, siembra:date), ...]}. Los pares ya
    respetan frío 4-14 y banco 18-25, CONSERVANDO la semana de siembra (el día de siembra es libre de lunes
    a sábado dentro de esa semana) y permitiendo que el clavado pase a la semana siguiente. El par elegido
    sirve para plano, banco y mano de obra (día único).

    Algoritmo CONSTRUCTIVO determinista: procesa las partidas de mayor a menor (desempate por primer día de
    clavado) y a cada una le da el par que, respetando los topes de clavado y siembra por día, deja el menor
    pico de banco; si empata, el banco más cercano a 21. Los topes son SUAVES: si una sola partida ya supera
    el tope no se puede repartir y se admite igual (queda el aviso); el pico que no baje más sin forzar se
    deja como aviso. Devuelve asignaciones (índice de par), ocupacion, picos, carga_maxima, avisos, cargas y
    sus máximos.
    """
    if tope_siembra_dia is None:
        tope_siembra_dia = tope_clavado_dia

    n = len(partidas)
    asign = [-1] * n
    occ: dict = {}
    clav: dict = {}
    siem: dict = {}

    def _pico_par(c, s, esq) -> int:
        pk = 0
        d = c
        while d < s:
            v = occ.get(d, 0) + esq
            if v > pk:
                pk = v
            d += timedelta(days=1)
        return pk

    orden = sorted(
        range(n),
        key=lambda i: (-int(partidas[i].get("esquejes", 0) or 0),
                       (_pares_validos(partidas[i]) or [(None,)])[0][0]),
    )
    for i in orden:
        pares = _pares_validos(partidas[i])
        if not pares:
            continue
        esq = int(partidas[i].get("esquejes", 0) or 0)
        mejor = None  # (clave, j)
        for j, (c, s) in enumerate(pares):
            over_c = max(0, clav.get(c, 0) + esq - tope_clavado_dia)
            over_s = max(0, siem.get(s, 0) + esq - tope_siembra_dia)
            clave = (over_c + over_s, _pico_par(c, s, esq), abs((s - c).days - 21), c)
            if mejor is None or clave < mejor[0]:
                mejor = (clave, j)
        j = mejor[1]
        asign[i] = j
        c, s = pares[j]
        d = c
        while d < s:
            occ[d] = occ.get(d, 0) + esq
            d += timedelta(days=1)
        clav[c] = clav.get(c, 0) + esq
        siem[s] = siem.get(s, 0) + esq

    clav_tot, siem_tot = cargas_clavado_siembra(partidas, asign)
    return {
        "asignaciones": asign,
        "ocupacion": dict(sorted(occ.items())),
        "picos": pico_por_semana(occ),
        "carga_maxima": carga_maxima_diaria(occ),
        "avisos": avisos_banco(occ, cap_schedule),
        "clavado_por_dia": clav_tot,
        "siembra_por_dia": siem_tot,
        "max_clavado_dia": max(clav_tot.values()) if clav_tot else 0,
        "max_siembra_dia": max(siem_tot.values()) if siem_tot else 0,
    }
