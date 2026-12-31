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
    prioridad: str = "tope",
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

    prioridad: "tope" (defecto, modo único de Auditoría) resuelve en este orden lexicográfico: 1º no pasar el
    tope de clavado/siembra por día; 2º el menor pico de banco; 3º banco cercano a 21; 4º estabilidad (fecha
    temprana). Lo hace con dos pasadas locales deterministas sin scipy: FASE 1 saca camas de los días que
    superan el tope hacia días con holgura (aunque suba el pico); FASE 2, con el tope ya respetado en lo
    posible, baja el pico moviendo camas de a una desde los días del pico a pares con holgura, sin crear
    exceso de tope. "pico" (compatibilidad) hace solo la FASE 1 y además sin subir el pico (más suave, deja
    más exceso de tope). Sin scipy no se busca el óptimo conjunto exacto; el exceso o pico que quede se informa.

    Algoritmo CONSTRUCTIVO determinista: procesa de mayor a menor (desempate por primer día de clavado) y
    una pasada final de rebalanceo. Mismos datos => mismo resultado.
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

    # Máximo físico del banco por día (límite DURO: "no cabe"). El tope de clavado/siembra es un supuesto de
    # mano de obra y cede ante el máximo: ningún movimiento de nivelado puede dejar un día por encima del máximo.
    _max_cache: dict = {}

    def _maximo_dia(d: date) -> Optional[int]:
        if not cap_schedule:
            return None
        y, w, _ = d.isocalendar()
        key = (y, w)
        if key not in _max_cache:
            cap = capacidad_vigente(cap_schedule, f"S{y:04d}{w:02d}")
            _max_cache[key] = cap.get("maximo") if cap else None
        return _max_cache[key]

    def _cabe_bajo_maximo(c, s, add) -> bool:
        """True si poner add esquejes en el banco [c, s) no deja ningún día por encima del máximo."""
        d = c
        while d < s:
            mx = _maximo_dia(d)
            if mx is not None and occ.get(d, 0) + add > mx:
                return False
            d += timedelta(days=1)
        return True

    # Nivel NORMAL del banco por día (con caminos). Regla de Auditoría: solo "concentrar"/mover para bajar el
    # banco cuando SUPERARÍA lo normal; si no, conservar el día del plano y repartir parejo el tope.
    _norm_cache: dict = {}

    def _normal_dia(d: date) -> Optional[int]:
        if not cap_schedule:
            return None
        y, w, _ = d.isocalendar()
        key = (y, w)
        if key not in _norm_cache:
            cap = capacidad_vigente(cap_schedule, f"S{y:04d}{w:02d}")
            nrm = cap.get("normal") if cap else None
            _norm_cache[key] = nrm if nrm is not None else (cap.get("maximo") if cap else None)
        return _norm_cache[key]

    def _sobre_normal(c, s, add) -> int:
        """Esquejes que, al poner add en [c, s), quedarían por ENCIMA de lo normal (0 si el banco no se pasa)."""
        if not cap_schedule:
            return 0
        t = 0
        d = c
        while d < s:
            nrm = _normal_dia(d)
            if nrm is not None:
                nuevo = occ.get(d, 0) + add
                if nuevo > nrm:
                    t += nuevo - nrm
            d += timedelta(days=1)
        return t

    def _carga_dia(c, s):
        # Carga del día = lo más cargado entre clavado y siembra (balance de ambos frentes).
        return max(clav.get(c, 0), siem.get(s, 0))

    def _par_preferido(pares, pref):
        # Par cuyo clavado cae en el día del plano (pref); si no hay, el de clavado más cercano a pref.
        if pref is None:
            return None
        exactos = [cs for cs in pares if cs[0] == pref]
        base = exactos or pares
        return min(base, key=lambda cs: (abs((cs[0] - pref).days), abs((cs[1] - cs[0]).days - 21), cs[0]))

    def _cabe_entero(c, s, esq):
        return (clav.get(c, 0) + esq <= tope_clavado_dia
                and siem.get(s, 0) + esq <= tope_siembra_dia
                and _cabe_bajo_maximo(c, s, esq))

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
        pref = partidas[i].get("preferido")
        partible = bool(partidas[i].get("partible", True)) and esq_total > cama

        # Selector (REGLA Auditoría): REPARTIR PAREJO con jerarquía tope → banco. 1º preferir días con holgura
        # de tope (no pasar el tope si hay otro día viable con espacio); 2º el MENOS cargado (reparte parejo,
        # no concentra); 3º el que menos suba el banco sobre lo normal; el día del plano solo como desempate.
        # El pico de banco se baja aparte en la FASE 2; el máximo es límite duro en los candidatos.
        def _elige(cands, esq):
            con_tope = [cs for cs in cands
                        if clav.get(cs[0], 0) + esq <= tope_clavado_dia
                        and siem.get(cs[1], 0) + esq <= tope_siembra_dia]
            pool = con_tope or cands
            return min(pool, key=lambda cs: (_carga_dia(cs[0], cs[1]),
                                             _sobre_normal(cs[0], cs[1], esq),
                                             abs((cs[0] - pref).days) if pref else 0,
                                             abs((cs[1] - cs[0]).days - 21), cs[0]))

        if not partible:
            # Un solo tramo: día que no suba el banco y menos cargado; si ninguno cabe bajo el máximo, el de
            # menor exceso de banco (se programa con aviso rojo).
            bajo_max = [cs for cs in pares if _cabe_bajo_maximo(cs[0], cs[1], esq_total)]
            if bajo_max:
                c, s = _elige(bajo_max, esq_total)
            else:
                c, s = min(pares, key=lambda cs: (_pico_marginal(cs[0], cs[1], esq_total),
                                                  abs((cs[1] - cs[0]).days - 21), cs[0]))
            _colocar(c, s, esq_total)
            asign[i].append((c, s, esq_total))
            continue

        # Partible. 1) Entera en el día MENOS cargado que no suba el banco y caiga bajo tope y máximo.
        enteros = [cs for cs in pares if _cabe_entero(cs[0], cs[1], esq_total)]
        if enteros:
            c, s = _elige(enteros, esq_total)
            _colocar(c, s, esq_total)
            asign[i].append((c, s, esq_total))
            continue
        # 3) No cabe entera: partir en camas repartiendo parejo (día MENOS cargado con holgura de tope; banco
        #    como desempate). Pocos tramos: llena ese día hasta su holgura. Respeta el máximo; si ningún día
        #    tiene holgura de tope, 1 cama en el menos cargado (aviso de tope); todo bajo el máximo si se puede.
        rem = esq_total // cama  # camas (los esquejes son múltiplos de cama)
        while rem > 0:
            bajo_max = [cs for cs in pares if _cabe_bajo_maximo(cs[0], cs[1], cama)]
            base = bajo_max or pares

            def _head(cs):
                return min(tope_clavado_dia - clav.get(cs[0], 0), tope_siembra_dia - siem.get(cs[1], 0))

            con_head = [cs for cs in base if _head(cs) >= cama]
            if con_head:
                # menos cargado primero (reparte parejo), banco de desempate; luego llena su holgura.
                c, s = min(con_head, key=lambda cs: (_carga_dia(cs[0], cs[1]), _sobre_normal(cs[0], cs[1], cama),
                                                     abs((cs[1] - cs[0]).days - 21), cs[0]))
                chunk = min(rem, _head((c, s)) // cama)
            else:
                # Ningún día tiene holgura bajo el tope: 1 cama en el menos cargado (reparte el excedente).
                c, s = _elige(base, cama)
                chunk = 1
            chunk = max(1, chunk)
            _colocar(c, s, chunk * cama)
            asign[i].append((c, s, chunk * cama))
            rem -= chunk

    # PASADA FINAL (sin scipy): mover camas desde los días que superan el tope a días con holgura, dentro
    # de los pares de la misma partida (conserva semana de siembra y banco 18-25). Baja max_clavado/siembra
    # hacia el tope cuando hay solución; si no, el exceso queda y se informa. Determinista.
    def _dia_excedido():
        for d, v in clav.items():
            if v > tope_clavado_dia:
                return ("clav", d)
        for d, v in siem.items():
            if v > tope_siembra_dia:
                return ("siem", d)
        return None

    _guardas = 0
    while _guardas < 20000:
        exc = _dia_excedido()
        if exc is None:
            break
        dim, dia = exc
        pico_actual = max(occ.values()) if occ else 0
        movido = False
        for i in range(n):
            if not bool(partidas[i].get("partible", True)):
                continue
            pares = _pares_validos(partidas[i])
            for ti, (c, s, esq) in enumerate(asign[i]):
                if esq < cama:
                    continue
                if (dim == "clav" and c != dia) or (dim == "siem" and s != dia):
                    continue
                # Buscar par destino con holgura en AMBOS topes que además deje el MENOR pico de banco
                # (no acercar la cama al pico); desempate por banco más cercano a 21 y fecha de clavado.
                destino = None
                dkey = None
                for (c2, s2) in pares:
                    if (c2, s2) == (c, s):
                        continue
                    if clav.get(c2, 0) + cama <= tope_clavado_dia and siem.get(s2, 0) + cama <= tope_siembra_dia:
                        if not _cabe_bajo_maximo(c2, s2, cama):
                            continue  # el máximo del banco manda: no crear un día rojo por bajar el tope
                        pm = _pico_marginal(c2, s2, cama)
                        if prioridad == "pico" and pm > pico_actual:
                            continue  # prioridad=pico: no empeorar el pico de banco por bajar el tope
                        # destino = día MENOS cargado (reparte parejo), no el de menor banco (concentraba).
                        k = (max(clav.get(c2, 0), siem.get(s2, 0)), abs((s2 - c2).days - 21), c2)
                        if dkey is None or k < dkey:
                            dkey, destino = k, (c2, s2)
                if destino is None:
                    continue
                c2, s2 = destino
                # mover una cama: origen -> destino
                _colocar(c, s, -cama)
                _colocar(c2, s2, cama)
                asign[i][ti] = (c, s, esq - cama)
                asign[i].append((c2, s2, cama))
                movido = True
                break
            if movido:
                break
        if not movido:
            break  # exceso inevitable bajo el tope: queda y se informa
        _guardas += 1

    # FASE 2 (solo modo "tope"): con el tope ya respetado, bajar el banco de los días que SUPERAN lo normal
    # (capacidad con caminos) moviendo camas de a una a pares con holgura de tope, sin empeorar el exceso de
    # banco en otro día. Solo actúa si hay capacidad configurada; así no parte partidas que caben de sobra.
    # Acepta solo si baja el exceso total sobre lo normal; desempate por banco cercano a 21 y fecha temprana.
    if prioridad != "pico" and cap_schedule:
        def _exceso_banco() -> int:
            t = 0
            for d, v in occ.items():
                nrm = _normal_dia(d)
                if nrm is not None and v > nrm:
                    t += v - nrm
            return t

        def _dist21_total() -> int:
            t = 0
            for tr in asign:
                for c, s, esq in tr:
                    if esq > 0:
                        t += abs((s - c).days - 21) * max(1, esq // cama)
            return t

        _g2 = 0
        while _g2 < 20000:
            _g2 += 1
            exc_banco = _exceso_banco()
            if exc_banco <= 0:
                break
            # Días que superan lo normal: solo mover tramos que cubran alguno de ellos.
            dias_altos = [d for d, v in occ.items()
                          if (_normal_dia(d) is not None and v > _normal_dia(d))]
            base_d21 = _dist21_total()
            mejor_key = None
            mejor_mov = None  # (i, ti, c, s, c2, s2)
            for i in range(n):
                if not bool(partidas[i].get("partible", True)):
                    continue
                pares = _pares_validos(partidas[i])
                for ti, (c, s, esq) in enumerate(asign[i]):
                    if esq < cama:
                        continue
                    if not any(c <= d < s for d in dias_altos):
                        continue
                    for (c2, s2) in pares:
                        if (c2, s2) == (c, s):
                            continue
                        if clav.get(c2, 0) + cama > tope_clavado_dia or siem.get(s2, 0) + cama > tope_siembra_dia:
                            continue
                        if not _cabe_bajo_maximo(c2, s2, cama):
                            continue  # no crear un día rojo al bajar el banco de otro día
                        # Mover una cama (tentativo) y medir el exceso de banco resultante.
                        _colocar(c, s, -cama)
                        _colocar(c2, s2, cama)
                        ne = _exceso_banco()
                        _colocar(c2, s2, -cama)
                        _colocar(c, s, cama)
                        if ne >= exc_banco:
                            continue  # no mejora (o empeora) el exceso de banco
                        nd = base_d21 - abs((s - c).days - 21) + abs((s2 - c2).days - 21)
                        k = (ne, nd, c2)
                        if mejor_key is None or k < mejor_key:
                            mejor_key, mejor_mov = k, (i, ti, c, s, c2, s2)
            if mejor_mov is None:
                break  # ningún movimiento de una cama baja el banco: queda y se informa el aviso
            i, ti, c, s, c2, s2 = mejor_mov
            _colocar(c, s, -cama)
            _colocar(c2, s2, cama)
            c0, s0, e0 = asign[i][ti]
            asign[i][ti] = (c0, s0, e0 - cama)
            asign[i].append((c2, s2, cama))

    # Fusionar tramos con el mismo par (clavado, siembra) y descartar los de 0 esquejes (vaciados al mover).
    for i in range(n):
        acc: dict = {}
        for c, s, esq in asign[i]:
            if esq > 0:
                acc[(c, s)] = acc.get((c, s), 0) + esq
        asign[i] = [(c, s, e) for (c, s), e in sorted(acc.items())]

    # Totales por día = lo asignado ahora MÁS la semilla ya comprometida (el día cuenta todo lo que ocurre).
    clav_asig, siem_asig = cargas_clavado_siembra(asign)
    clav_tot = dict(seed_clav or {})
    for d, e in clav_asig.items():
        clav_tot[d] = clav_tot.get(d, 0) + e
    siem_tot = dict(seed_siem or {})
    for d, e in siem_asig.items():
        siem_tot[d] = siem_tot.get(d, 0) + e
    clav_tot = dict(sorted(clav_tot.items()))
    siem_tot = dict(sorted(siem_tot.items()))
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
