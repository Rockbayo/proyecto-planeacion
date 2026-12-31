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
CAMA_ESQUEJES = 5_200                  # esquejes por cama estándar (unidad de partición)
MIN_TRAMO_CAMAS_DEF = 1                # mínimo de camas por tramo al partir; parámetro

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


def cargas_clavado_siembra(asignaciones: list) -> tuple:
    """(clavado_por_dia, siembra_por_dia): esquejes clavados y sembrados cada día, sumando TODOS los tramos.

    asignaciones: lista (por partida) de tramos [(clavado, siembra, esquejes), ...]."""
    clav: dict = {}
    siem: dict = {}
    for tramos in asignaciones:
        for c, s, esq in tramos:
            clav[c] = clav.get(c, 0) + int(esq)
            siem[s] = siem.get(s, 0) + int(esq)
    return dict(sorted(clav.items())), dict(sorted(siem.items()))


def nivelar_clavado(
    partidas: list,
    cap_schedule: Optional[list] = None,
    tope_clavado_dia: int = TOPE_MOVIMIENTO_DIARIO_DEF,
    tope_siembra_dia: Optional[int] = None,
    cama: int = CAMA_ESQUEJES,
    min_tramo_camas: int = MIN_TRAMO_CAMAS_DEF,
    seed_occ: Optional[dict] = None,
    seed_clav: Optional[dict] = None,
    seed_siem: Optional[dict] = None,
) -> dict:
    """Reparte cada partida en uno o varios tramos (día de clavado, día de siembra) nivelando el banco suave.

    partidas: cada una {"esquejes": int, "pares": [(clavado:date, siembra:date), ...], "partible": bool}.
    Los pares ya respetan frío 4-14 y banco 18-25, CONSERVANDO la semana de siembra (día de siembra libre
    lun-sáb, sin domingos ni festivos) y permitiendo que el clavado pase a la semana siguiente. El par o
    tramos elegidos sirven para plano, banco y mano de obra (día único por tramo).

    Partición (Auditoría): una partida que supera el tope diario, o que ayuda a nivelar, se reparte en camas
    completas (cama esquejes) por varios días DE LA MISMA semana de siembra. Se parte solo cuando hace falta
    y con pocos tramos: se llena el mejor par hasta el tope antes de abrir otro; un tramo nuevo no baja de
    min_tramo_camas camas salvo que sea el último resto o no haya alternativa. Si no hay solución bajo el
    tope, se admite el exceso (queda el aviso). "partible": False (p.ej. ya clavado) => un solo tramo.

    seed_occ/seed_clav/seed_siem: ocupación de banco y cargas de clavado/siembra YA COMPROMETIDAS (clavado
    real con su fecha y programas fijados). Se nivela ENCIMA de ellas; los topes y avisos salen de la suma.

    Algoritmo CONSTRUCTIVO determinista: procesa de mayor a menor (desempate por primer día de clavado).
    Devuelve asignaciones (tramos por partida), ocupacion, picos, carga_maxima, avisos, cargas y sus máximos.
    """
    if tope_siembra_dia is None:
        tope_siembra_dia = tope_clavado_dia

    n = len(partidas)
    asign: list = [[] for _ in range(n)]
    occ: dict = dict(seed_occ or {})
    clav: dict = dict(seed_clav or {})
    siem: dict = dict(seed_siem or {})

    def _pico_marginal(c, s, esq) -> int:
        pk = 0
        d = c
        while d < s:
            v = occ.get(d, 0) + esq
            if v > pk:
                pk = v
            d += timedelta(days=1)
        return pk

    def _colocar(c, s, esq):
        d = c
        while d < s:
            occ[d] = occ.get(d, 0) + esq
            d += timedelta(days=1)
        clav[c] = clav.get(c, 0) + esq
        siem[s] = siem.get(s, 0) + esq

    orden = sorted(
        range(n),
        key=lambda i: (-int(partidas[i].get("esquejes", 0) or 0),
                       (_pares_validos(partidas[i]) or [(None,)])[0][0]),
    )
    for i in orden:
        pares = _pares_validos(partidas[i])
        if not pares:
            continue
        esq_total = int(partidas[i].get("esquejes", 0) or 0)
        if esq_total <= 0:
            continue
        partible = bool(partidas[i].get("partible", True)) and esq_total > cama

        if not partible:
            # Un solo tramo: el par de menor pico marginal; si empata, banco más cercano a 21.
            c, s = min(pares, key=lambda cs: (_pico_marginal(cs[0], cs[1], esq_total),
                                              abs((cs[1] - cs[0]).days - 21), cs[0]))
            _colocar(c, s, esq_total)
            asign[i].append((c, s, esq_total))
            continue

        # Partible: repartir en camas completas, llenando el mejor par hasta el tope antes de abrir otro.
        rem = esq_total // cama  # camas (los esquejes son múltiplos de cama)
        while rem > 0:
            evaluadas = []
            for c, s in pares:
                head = min(tope_clavado_dia - clav.get(c, 0), tope_siembra_dia - siem.get(s, 0))
                cap_camas = head // cama if head > 0 else 0
                evaluadas.append((cap_camas, _pico_marginal(c, s, cama), abs((s - c).days - 21), c, s))
            con_cap = [e for e in evaluadas if e[0] >= 1]
            # Evitar tramos menores a min_tramo_camas si aún queda bastante y hay par que lo admita.
            if rem >= min_tramo_camas:
                aptos = [e for e in con_cap if e[0] >= min_tramo_camas]
                con_cap = aptos or con_cap
            if con_cap:
                cap_camas, _, _, c, s = min(con_cap, key=lambda e: (e[1], e[2], e[3]))
                chunk = min(rem, cap_camas)
            else:
                # Ningún día tiene holgura bajo el tope: repartir el exceso de a una cama en el día de clavado
                # MENOS cargado (nivela el excedente en vez de apilarlo), desempatando por menor pico y fecha.
                c, s = min(pares, key=lambda cs: (clav.get(cs[0], 0),
                                                  _pico_marginal(cs[0], cs[1], cama),
                                                  abs((cs[1] - cs[0]).days - 21), cs[0]))
                chunk = 1
            _colocar(c, s, chunk * cama)
            asign[i].append((c, s, chunk * cama))
            rem -= chunk

    # Fusionar tramos con el mismo par (clavado, siembra) para no fragmentar de más.
    for i in range(n):
        if len(asign[i]) <= 1:
            continue
        acc: dict = {}
        for c, s, esq in asign[i]:
            acc[(c, s)] = acc.get((c, s), 0) + esq
        asign[i] = [(c, s, e) for (c, s), e in sorted(acc.items())]

    clav_tot, siem_tot = cargas_clavado_siembra(asign)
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
