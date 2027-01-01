"""
SOP-LOGIC-07b (Parte 1, INTEGRACIÓN): nivelado del banco en el HORIZONTE, una sola vez.

Tres fases, sin recursión (Auditoría):
- (a) CANTIDADES: por (semana_siembra, variedad) del horizonte. Las libres (semanas futuras no
      comprometidas) salen del PROGRAMA de la cadena (construir_programa_supuesto_cadena). Lo ya
      comprometido —clavado real y planos aprobados/congelados, más la semana en curso que ya se muestra—
      entra como SEMILLA con el día MOSTRADO/ejecutado (no Dia_Tentativo).
- (b) NIVELADO una vez sobre TODAS las partidas libres, encima de la semilla. No cambia cantidades.
- (c) generar_plano(sem) toma sus tramos de aquí (ver plano_service). Mismo resultado desde cualquier semana.

El máximo del banco es un límite DURO que sale de la capacidad configurada + adicional por vigencia
(naves usadas como banco). Sin capacidad configurada no hay límite duro ni aviso: el tope de mano de obra
es un supuesto. No se guardan cifras reales en el código.

Determinista; se cachea por la MISMA firma de datos de la cadena (invalida por inventario, ejecución,
siembra, plan, pedido). El GET no escribe.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Optional

from app.services.enraizamiento import frio_banco as fb
from app.services.enraizamiento import ocupacion_banco as ob
from app.services.enraizamiento import nivelado_banco as nb

SEMANAS_ENRAIZAMIENTO = 3
HORIZONTE_SEMANAS_DEF = 12          # ventana de nivelado hacia adelante (Auditoría: 12 sem por tiempo)
_LOOKBACK_SEED_SEMANAS = 4          # banco máx 25 d ≈ 4 semanas: comprometidos que aún ocupan el banco
CAMA_ESQUEJES = nb.CAMA_ESQUEJES    # unidad entera de partición (esquejes por cama estándar)

# Pesos del objetivo lexicográfico del MILP, en el orden que pidió Auditoría:
# 1) exceso sobre el tope de clavado/siembra, 2) exceso sobre la capacidad normal del banco,
# 3) pico del banco, 4) cercanía al día del plano y a los 21 días de banco.
_W_TOPE = 1e7
_W_NORMAL = 1e3
_W_PICO = 1.0
_W_CERCANIA = 1e-3
_MILP_TIME_LIMIT = 6.0              # s; límite duro del solver (meta global 8 s en frío)
_MILP_REL_GAP = 1e-3

_CACHE_HORIZONTE: dict = {}


# --------------------------------------------------------------------------------------------------
# SOLVER (scipy / HiGHS): un solo camino. Camas enteras (milp), límite de tiempo y desempate fijo.
# --------------------------------------------------------------------------------------------------
def _par_conserva(p: dict):
    """Par (clavado, siembra) que conserva el día del plano: el preferido si está entre los viables,
    si no el de banco más cercano a 21 d. Desempate fijo por fecha. None si la partida no tiene pares."""
    pares = [tuple(par) for par in (p.get("pares") or []) if par]
    if not pares:
        return None
    pref = p.get("preferido")
    cand = [par for par in pares if pref is not None and par[0] == pref] or pares
    return min(cand, key=lambda cs: (abs((cs[1] - cs[0]).days - ob.DIAS_PERMANENCIA_BANCO), cs[0], cs[1]))


def _asignaciones_conserva(partidas: list) -> list:
    """Fallback SIN segunda heurística: cada partida en el día de su plano (par que conserva el día),
    con todos sus esquejes. Se usa solo si el cálculo del banco no está disponible o no da solución."""
    out = []
    for p in partidas:
        par = _par_conserva(p)
        esq = int(p.get("esquejes", 0) or 0)
        out.append([(par[0], par[1], esq)] if (par is not None and esq > 0) else [])
    return out


def resolver_banco_scipy(
    partidas: list,
    seed_clav: Optional[dict] = None,
    seed_siem: Optional[dict] = None,
    seed_occ: Optional[dict] = None,
    cap_schedule: Optional[list] = None,
    tope_clavado_dia: int = nb.TOPE_MOVIMIENTO_DIARIO_DEF,
    cama: int = CAMA_ESQUEJES,
    time_limit: float = _MILP_TIME_LIMIT,
) -> tuple:
    """Reparte las camas de cada partida entre sus pares (clavado, siembra) viables con scipy (HiGHS).

    Variables enteras = camas por (partida, par). Restricción de demanda por partida. Objetivo
    lexicográfico (pesos): exceso sobre el tope de clavado y de siembra por día (incluida la semilla),
    exceso sobre la capacidad NORMAL del banco por día, pico del banco y, al final, cercanía al día del
    plano y a los 21 días. El tope y la capacidad son blandos (penalizados) para no volver inviable el
    cálculo; los avisos rojos/amarillos salen aparte contra la capacidad configurada.

    Devuelve (asignaciones, estado): asignaciones = lista por partida de tramos (clavado, siembra, esquejes).
    estado = "optimo" | "tiempo" (límite de tiempo, solución factible) | "conserva" (sin solución: se
    conservan los días del plano, SIN segunda heurística).
    """
    seed_clav = seed_clav or {}
    seed_siem = seed_siem or {}
    seed_occ = seed_occ or {}

    con_fecha = [p for p in partidas if (p.get("pares") and int(p.get("esquejes", 0) or 0) > 0)]
    if not con_fecha:
        return _asignaciones_conserva(partidas), "optimo"

    try:
        import numpy as np
        from scipy.optimize import milp, Bounds, LinearConstraint
        from scipy.sparse import lil_matrix
    except Exception:
        # scipy no disponible: un solo camino -> conservar los días del plano y avisar.
        return _asignaciones_conserva(partidas), "conserva"

    cama = float(cama) or 5200.0
    tope_camas = float(tope_clavado_dia) / cama

    # Camas enteras por partida (mínimo 1 para no perder una partida pequeña).
    camas_n = [max(1, int(round(int(p["esquejes"]) / cama))) for p in con_fecha]

    # Variables x por (partida, par), ordenadas de forma determinista.
    vx = []          # (n_part, clavado, siembra)
    gi = []          # partida de cada variable
    for n, p in enumerate(con_fecha):
        pares = sorted({(c, s) for (c, s) in ((tuple(par)[0], tuple(par)[1]) for par in p["pares"])})
        pref = p.get("preferido")
        for (c, s) in pares:
            vx.append((n, c, s))
            gi.append(n)
    nx = len(vx)

    # Universo de días (ocupación/clavado/siembra de variables + semilla).
    dias = set()
    for (_, c, s) in vx:
        d = c
        while d < s:
            dias.add(d); d += timedelta(days=1)
        dias.add(c); dias.add(s)
    for d in list(seed_clav) + list(seed_siem) + list(seed_occ):
        dias.add(d)
    dias = sorted(dias)
    nd = len(dias)
    idx = {d: i for i, d in enumerate(dias)}

    # Vector de variables: [x(nx)] [U:tope clavado(nd)] [S:tope siembra(nd)] [Wn:sobre normal(nd)] [P:pico(1)]
    oU, oS, oW, oP = nx, nx + nd, nx + 2 * nd, nx + 3 * nd
    ntot = nx + 3 * nd + 1

    seed_occ_c = {idx[d]: v / cama for d, v in seed_occ.items()}
    seed_clav_c = {idx[d]: v / cama for d, v in seed_clav.items()}
    seed_siem_c = {idx[d]: v / cama for d, v in seed_siem.items()}

    def _cap_norm(d):
        y, w, _ = d.isocalendar()
        cap = nb.capacidad_vigente(cap_schedule, f"S{y:04d}{w:02d}")
        return (cap or {}).get("normal") if cap else None

    # Filas de desigualdad: pico, sobre-tope clavado, sobre-tope siembra, sobre-normal (solo donde hay normal).
    filas, b = [], []
    # activos por día (ocupación) y por clavado/siembra para armar columnas.
    activos = [[] for _ in range(nd)]
    clav_en = [[] for _ in range(nd)]
    siem_en = [[] for _ in range(nd)]
    for j, (_, c, s) in enumerate(vx):
        clav_en[idx[c]].append(j)
        siem_en[idx[s]].append(j)
        d = c
        while d < s:
            activos[idx[d]].append(j); d += timedelta(days=1)

    A = lil_matrix((4 * nd, ntot))
    row = 0
    rows_norm = []
    for i, d in enumerate(dias):
        # pico: sum activos - P <= -seed_occ
        for j in activos[i]:
            A[row, j] = 1.0
        A[row, oP] = -1.0
        b.append(-seed_occ_c.get(i, 0.0)); row += 1
        # sobre-tope clavado: sum clav - U_i <= tope - seed_clav
        for j in clav_en[i]:
            A[row, j] = 1.0
        A[row, oU + i] = -1.0
        b.append(tope_camas - seed_clav_c.get(i, 0.0)); row += 1
        # sobre-tope siembra: sum siem - S_i <= tope - seed_siem
        for j in siem_en[i]:
            A[row, j] = 1.0
        A[row, oS + i] = -1.0
        b.append(tope_camas - seed_siem_c.get(i, 0.0)); row += 1
        # sobre-normal (solo si hay capacidad normal esa semana): sum activos - Wn_i <= normal - seed_occ
        nrm = _cap_norm(d)
        if nrm is not None:
            for j in activos[i]:
                A[row, j] = 1.0
            A[row, oW + i] = -1.0
            b.append(float(nrm) / cama - seed_occ_c.get(i, 0.0)); row += 1
            rows_norm.append(i)
    A = A[:row].tocsr()
    b = np.array(b[:row])

    # Igualdad de demanda por partida.
    E = lil_matrix((len(con_fecha), ntot))
    for j, n in enumerate(gi):
        E[n, j] = 1.0
    E = E.tocsr()
    beq = np.array([float(c) for c in camas_n])

    # Objetivo.
    cost = np.zeros(ntot)
    for j, (n, c, s) in enumerate(vx):
        pref = con_fecha[n].get("preferido")
        dist21 = abs((s - c).days - ob.DIAS_PERMANENCIA_BANCO)
        dpref = abs((c - pref).days) if pref is not None else 0
        cost[j] = _W_CERCANIA * (dist21 + dpref)
    cost[oU:oU + nd] = _W_TOPE
    cost[oS:oS + nd] = _W_TOPE
    cost[oW:oW + nd] = _W_NORMAL
    cost[oP] = _W_PICO

    # Enteras solo las camas; auxiliares continuas. Cotas >= 0 (x acotada por su demanda).
    integ = np.zeros(ntot); integ[:nx] = 1
    lb = np.zeros(ntot)
    ub = np.full(ntot, np.inf)
    for j, n in enumerate(gi):
        ub[j] = float(camas_n[n])

    cons = [LinearConstraint(A, -np.inf, b), LinearConstraint(E, beq, beq)]
    try:
        res = milp(c=cost, constraints=cons, integrality=integ, bounds=Bounds(lb, ub),
                   options={"time_limit": float(time_limit), "mip_rel_gap": _MILP_REL_GAP,
                            "presolve": True, "disp": False})
    except Exception:
        return _asignaciones_conserva(partidas), "conserva"

    if res is None or res.x is None:
        return _asignaciones_conserva(partidas), "conserva"
    estado = "optimo" if res.status == 0 else "tiempo"

    # Reconstruir tramos: camas por par -> esquejes repartidos de forma que sumen EXACTO el esq de la partida.
    camas_por_part = [[] for _ in range(len(con_fecha))]
    for j, (n, c, s) in enumerate(vx):
        k = int(round(res.x[j]))
        if k > 0:
            camas_por_part[n].append((c, s, k))

    asg_con = []
    for n, p in enumerate(con_fecha):
        esq_total = int(p["esquejes"])
        tramos_n = sorted(camas_por_part[n], key=lambda t: (t[0], t[1]))
        tot_camas = sum(k for _, _, k in tramos_n)
        if tot_camas <= 0:
            par = _par_conserva(p)
            asg_con.append([(par[0], par[1], esq_total)] if par is not None else [])
            continue
        tramos, rep = [], 0
        for i, (c, s, k) in enumerate(tramos_n):
            esq_t = esq_total - rep if i == len(tramos_n) - 1 else int(round(esq_total * (k / tot_camas)))
            rep += esq_t
            if esq_t > 0:
                tramos.append((c, s, esq_t))
        asg_con.append(tramos)

    # Reensamblar en el orden original de `partidas` (las sin fecha quedan vacías aquí; el core las reporta).
    it = iter(asg_con)
    salida = []
    for p in partidas:
        if p.get("pares") and int(p.get("esquejes", 0) or 0) > 0:
            salida.append(next(it))
        else:
            salida.append([])
    return salida, estado


# --------------------------------------------------------------------------------------------------
# NÚCLEO PURO (sin BD): dado partidas libres + semilla, produce tramos y el reporte. Testeable.
# --------------------------------------------------------------------------------------------------
def nivelar_horizonte_core(
    partidas_libres: list,
    seed_intervalos: Optional[list] = None,
    cap_schedule: Optional[list] = None,
    tope_clavado_dia: int = nb.TOPE_MOVIMIENTO_DIARIO_DEF,
    semana_corte_seed: Optional[str] = None,
    prioridad: str = "tope",
) -> dict:
    """Nivela el horizonte.

    partidas_libres: [{"clave": (semana_siembra, variedad), "esquejes": int,
                       "pares": [(clavado:date, siembra:date), ...], "partible": bool}]
                     (si "pares" viene vacío, la partida NO tiene fecha viable: se reporta, no se descarta).
    seed_intervalos: [{"clavado": date, "siembra": date, "esquejes": int, "semana_enraiz": "SYYYYWW"}]
                     ocupación de banco ya comprometida (real + planos mostrados/congelados).
    semana_corte_seed: semana ISO 'SYYYYWW' que separa lo comprometido (<=) de lo futuro (>), para
                       reportar el exceso de tope de la SEMILLA aparte del de los días decidibles.
    Devuelve: tramos por clave, ocupacion, picos, carga_maxima, avisos, cargas y un reporte separado.
    """
    seed_intervalos = seed_intervalos or []

    # Semilla -> ocupación diaria y cargas de clavado/siembra ya comprometidas.
    seed_occ = ob.ocupacion_diaria(
        [{"clavado": s["clavado"], "siembra": s["siembra"], "esquejes": s["esquejes"]} for s in seed_intervalos]
    )
    seed_clav: dict = {}
    seed_siem: dict = {}
    for s in seed_intervalos:
        e = int(s.get("esquejes", 0) or 0)
        if e <= 0 or s["siembra"] <= s["clavado"]:
            continue
        seed_clav[s["clavado"]] = seed_clav.get(s["clavado"], 0) + e
        seed_siem[s["siembra"]] = seed_siem.get(s["siembra"], 0) + e

    # Partidas sin fecha viable: se reportan aparte (no se descartan).
    sin_fecha = [p for p in partidas_libres if not p.get("pares")]

    # SOLVER scipy (HiGHS): un solo camino. Reparte las camas de cada partida entre sus pares viables.
    asignaciones, estado_solver = resolver_banco_scipy(
        partidas_libres,
        seed_clav=seed_clav,
        seed_siem=seed_siem,
        seed_occ=seed_occ,
        cap_schedule=cap_schedule,
        tope_clavado_dia=tope_clavado_dia,
    )

    # Mapear tramos de vuelta a su clave (semana_enraiz, semana_siembra, variedad) y cargas/ocupación.
    tramos: dict = {}
    intervalos = list(seed_intervalos)
    for p, asg in zip(partidas_libres, asignaciones):
        if not asg:
            continue
        tramos[p["clave"]] = [
            {"clavado": c, "siembra": s, "esquejes": int(e)} for (c, s, e) in asg if int(e) > 0
        ]
        for (c, s, e) in asg:
            if int(e) > 0:
                intervalos.append({"clavado": c, "siembra": s, "esquejes": int(e)})

    clavado_por_dia, siembra_por_dia = nb.cargas_clavado_siembra(asignaciones)
    for d, e in seed_clav.items():
        clavado_por_dia[d] = clavado_por_dia.get(d, 0) + int(e)
    for d, e in seed_siem.items():
        siembra_por_dia[d] = siembra_por_dia.get(d, 0) + int(e)
    clavado_por_dia = dict(sorted(clavado_por_dia.items()))
    siembra_por_dia = dict(sorted(siembra_por_dia.items()))

    ocupacion = ob.ocupacion_diaria(intervalos)
    carga_maxima = ob.carga_maxima_diaria(ocupacion)
    picos = ob.pico_por_semana(ocupacion)
    avisos = nb.avisos_banco(ocupacion, cap_schedule)
    r = {"asignaciones": asignaciones, "ocupacion": ocupacion, "picos": picos,
         "carga_maxima": carga_maxima, "avisos": avisos,
         "clavado_por_dia": clavado_por_dia, "siembra_por_dia": siembra_por_dia}

    # --- Reporte: días sobre el tope, separando semilla (no decidible) de futuro (decidible). ---
    def _es_seed_dia(d: date) -> bool:
        if semana_corte_seed is None:
            return False
        y, w, _ = d.isocalendar()
        return f"S{y:04d}{w:02d}" <= semana_corte_seed  # 'SYYYYWW' por texto es cronológico

    sobre_tope_seed, sobre_tope_futuro = [], []
    for d, v in sorted(r["clavado_por_dia"].items()):
        if v > tope_clavado_dia:
            fila = {"fecha": d.isoformat(), "dia": d.strftime("%a"), "clavado": int(v),
                    "exceso": int(v - tope_clavado_dia)}
            (sobre_tope_seed if _es_seed_dia(d) else sobre_tope_futuro).append(fila)

    # Siembra sobre el tope: no decidible cuando la SEMILLA (siembras ya comprometidas) ya pasa el tope
    # ese día por sí sola; decidible cuando el reparto del solver contribuye al exceso.
    sobre_tope_siem_seed, sobre_tope_siem_fut = [], []
    for d, v in sorted(r["siembra_por_dia"].items()):
        if v > tope_clavado_dia:
            s_seed = int(seed_siem.get(d, 0))
            fila = {"fecha": d.isoformat(), "dia": d.strftime("%a"), "siembra": int(v),
                    "exceso": int(v - tope_clavado_dia), "semilla": s_seed}
            (sobre_tope_siem_seed if s_seed >= tope_clavado_dia else sobre_tope_siem_fut).append(fila)

    reporte = {
        "tope_clavado_dia": int(tope_clavado_dia),
        "partidas_sin_fecha": [
            {"clave": list(p["clave"]), "esquejes": int(p["esquejes"] or 0)} for p in sin_fecha
        ],
        "esquejes_sin_fecha": int(sum(int(p["esquejes"] or 0) for p in sin_fecha)),
        "dias_sobre_tope_semilla": sobre_tope_seed,     # clavado no decidible (ya ejecutado/mostrado)
        "dias_sobre_tope_futuro": sobre_tope_futuro,    # clavado decidible por el nivelado
        "dias_sobre_tope_siembra_semilla": sobre_tope_siem_seed,  # siembra ya comprometida
        "dias_sobre_tope_siembra_futuro": sobre_tope_siem_fut,    # siembra decidible por el nivelado
        "avisos_banco": r["avisos"],                    # amarillo/rojo contra capacidad (si hay)
        "estado_solver": estado_solver,                 # optimo | tiempo | conserva (sin cálculo)
    }

    return {
        "tramos": tramos,
        "ocupacion": r["ocupacion"],
        "picos": r["picos"],
        "carga_maxima": r["carga_maxima"],
        "avisos": r["avisos"],
        "clavado_por_dia": r["clavado_por_dia"],
        "siembra_por_dia": r["siembra_por_dia"],
        "reporte": reporte,
    }


# --------------------------------------------------------------------------------------------------
# HOOK de capacidad (Auditoría la carga con el usuario; aquí sin cifras reales).
# --------------------------------------------------------------------------------------------------
def capacidad_banco_schedule(db) -> Optional[list]:
    """cap_schedule configurado del banco (normal/máximo/adicional por vigencia), o None si no hay.

    Devuelve None mientras la capacidad del banco no esté configurada: entonces no hay límite duro ni
    aviso de banco (el tope de mano de obra es solo un supuesto). Cuando se configure, este hook la lee.
    """
    try:
        from app.core.config_provider import get_config
        getter = getattr(get_config(db), "get_capacidad_banco", None)
        if callable(getter):
            cap = getter()
            return cap or None
    except Exception:
        pass
    return None


# --------------------------------------------------------------------------------------------------
# CAPA DE DATOS (BD): arma partidas libres + semilla desde la cadena y lo comprometido. Cacheado.
# --------------------------------------------------------------------------------------------------
def _esquejes_siembra_de_plano(res) -> dict:
    """{(semana_siembra, variedad): (esquejes, dia_programado)} del PROGRAMA de un plano (no del pedido).

    Usa Semana_Siembra_Efectiva (corrimiento fenológico) si está. Incluye TODO lo que se va a clavar
    (también lo frenado/por cancelar inminente: ocupa banco y día), salvo lo explícitamente cancelado.
    dia_programado es el día MOSTRADO del plano (para conservarlo como preferido en el nivelado).
    """
    out: dict = {}
    df = (res or {}).get("df_plano_detallado") if isinstance(res, dict) else None
    if df is None or getattr(df, "empty", True):
        return out
    def _sem(x):
        s = str(x or "").replace("S", "").split(".")[0].strip()
        return s if s.lower() not in ("", "nan", "none", "nat") else ""
    for _, r in df.iterrows():
        v = str(r.get("Variedad", "")).strip().lower()
        sie = _sem(r.get("Semana_Siembra_Efectiva")) or _sem(r.get("Semana_Siembra"))
        esq = int(round(float(r.get("Esquejes") or 0)))
        if v and sie and esq > 0:
            prev_e, prev_d = out.get((sie, v), (0, None))
            dia = prev_d or str(r.get("Dia_Programado") or r.get("Dia_Tentativo") or "") or None
            out[(sie, v)] = (prev_e + esq, dia)
    return out


def _bloque2(b) -> str:
    """'Bloque 05' / 'B05' / '5' -> '05'. '' si no hay dígitos."""
    s = "".join(ch for ch in str(b or "") if ch.isdigit())
    return s.zfill(2) if s else ""


def _reservas_clavado(db, ps, sem_actual_n: str, ref: date) -> tuple:
    """(B3, regla 6) Camas YA comprometidas por material clavado pendiente de sembrar.

    Lee ejecucion_enraizamiento con esquejes_reales>0 cuya SIEMBRA proyectada es >= semana actual (sigue
    pendiente) y descuenta lo que ya figure en siembras vivas (para no contar dos veces una cama que ya
    está ocupada). Devuelve:
      reservas: [{"bloque","camas","sie": date|None,"sem_siembra"}] por (siembra, bloque_destino). Estas
                camas se consumen de su bloque REGISTRADO antes de los programas.
      subtract_ejec: {(semana_enraiz, siembra, variedad): esquejes} de lo ejecutado en semanas de
                enraizamiento >= actual, para restarlo del PROGRAMA (lo clavado cuenta como reserva, el
                resto como programa) y no doble-contar.
    """
    from sqlalchemy import text
    from collections import defaultdict
    reservas_map: dict = defaultdict(float)   # (sie_n, bloque2) -> camas
    subtract_ejec: dict = defaultdict(int)    # (se_n, sie_n, v) -> esquejes
    try:
        rows = db.execute(text(
            "SELECT semana_enraizamiento se, semana_siembra_proyectada sie, variedad v, "
            "bloque_destino b, COALESCE(esquejes_reales,0) er FROM ejecucion_enraizamiento "
            "WHERE COALESCE(esquejes_reales,0) > 0"
        )).fetchall()
    except Exception:
        rows = []
    for se, sie, v, b, er in rows:
        sie_n = ps.normalizar_codigo_semana(str(sie or ""))
        if not sie_n.isdigit() or sie_n < sem_actual_n:   # solo siembras pendientes (>= actual)
            continue
        bloque = _bloque2(b)
        if not bloque:
            continue
        reservas_map[(sie_n, bloque)] += float(er or 0) / 5200.0
        se_n = ps.normalizar_codigo_semana(str(se or ""))
        if se_n.isdigit() and se_n >= sem_actual_n:   # porción ejecutada de semanas forward
            subtract_ejec[(se_n, sie_n, str(v).strip().lower())] += int(er or 0)

    # Descuento de siembras vivas ya sembradas esa semana en ese bloque (una sola vez).
    vivas_sb = _siembras_vivas_por_sem_bloque(db, ps)
    reservas = []
    for (sie_n, bloque), camas in reservas_map.items():
        ya = vivas_sb.get((sie_n, bloque), 0)
        neto = int(round(camas)) - int(ya)
        if neto <= 0:
            continue
        try:
            fs = ob.fecha_desde_semana_dia(f"S{sie_n}", "Lunes")
        except Exception:
            fs = None
        reservas.append({"bloque": bloque, "camas": neto, "sie": fs, "sem_siembra": sie_n})
    return reservas, dict(subtract_ejec)


def _siembras_vivas_por_sem_bloque(db, ps) -> dict:
    """{(semana_siembra_ISO, bloque2): nº de camas de siembras vivas sembradas esa semana en ese bloque}."""
    from sqlalchemy.orm import joinedload
    from app.models.models import Siembra, EstadoSiembra
    out: dict = {}
    try:
        vivas = (db.query(Siembra).options(joinedload(Siembra.ubicacion))
                 .filter(Siembra.estado == EstadoSiembra.EN_PRODUCCION).all())
    except Exception:
        vivas = []
    for s in vivas:
        ubi = getattr(s, "ubicacion", None)
        if not ubi or not s.fecha_siembra:
            continue
        iso_y, iso_w, _ = s.fecha_siembra.isocalendar()
        sem = f"{iso_y}{iso_w:02d}"
        bloque = _bloque2(ubi.bloque)
        if not bloque:
            continue
        out[(sem, bloque)] = out.get((sem, bloque), 0) + 1
    return out


def _pares_viables(sem_enraiz: str, sem_siembra: str, ref: date, festivos: Optional[set]) -> list:
    """Pares (clavado, siembra) con frío 4-14 y banco 18-25, siembra lun-sáb operativa, clavado >= ref."""
    jueves = fb.jueves_llegada_normal(sem_enraiz)
    clavs = fb.clavados_candidatos(jueves, ref, festivos)
    lun = ob.fecha_desde_semana_dia(sem_siembra, "Lunes")
    siembras = [lun + timedelta(days=k) for k in range(6)
                if fb._es_operativo(lun + timedelta(days=k), festivos)]
    return [(c, s) for c in clavs for s in siembras if fb.BANCO_MIN_DIAS <= (s - c).days <= fb.BANCO_MAX_DIAS]


def construir_nivelado_horizonte(
    db,
    *,
    archivo_pedido: str = "PedidoConsolidado_master.xlsx",
    base_capacidad: str = "std_5200",
    tope_clavado_dia: int = nb.TOPE_MOVIMIENTO_DIARIO_DEF,
    horizonte_semanas: int = HORIZONTE_SEMANAS_DEF,
    ref_hoy: Optional[date] = None,
    cap_schedule: Optional[list] = None,
) -> dict:
    """Construye (y cachea) el nivelado del banco del horizonte completo. Mismo resultado desde cualquier
    semana. No escribe. Se invalida con la firma de la cadena (inventario/ejecución/siembra/plan/pedido)."""
    import app.services.enraizamiento.plano_service as ps
    from app.core.config_provider import get_config
    from app.services.ocupacion_service import semana_corte_siembras_vivas
    from app.models.models import EjecucionEnraizamiento
    from sqlalchemy import func

    ref = ref_hoy or date.today()
    try:
        festivos = set((get_config(db).get_festivos() or {}).keys())
    except Exception:
        festivos = set()
    if cap_schedule is None:
        cap_schedule = capacidad_banco_schedule(db)

    # Clave de caché: firma de la cadena + parámetros del nivelado (no cambia cantidades).
    try:
        firma = ps._firma_datos_cadena(db, base_capacidad=base_capacidad)
    except Exception:
        firma = None
    ckey = (firma, int(tope_clavado_dia), int(horizonte_semanas), ref.isoformat(),
            bool(cap_schedule), base_capacidad)
    if firma is not None and ckey in _CACHE_HORIZONTE:
        return _CACHE_HORIZONTE[ckey]

    # Última semana de enraizamiento con ejecución real (> 0).
    reales_sem = {}
    for se, s in (
        db.query(EjecucionEnraizamiento.semana_enraizamiento,
                 func.coalesce(func.sum(EjecucionEnraizamiento.esquejes_reales), 0))
        .group_by(EjecucionEnraizamiento.semana_enraizamiento).all()
    ):
        sn = str(se).replace("S", "").split(".")[0].strip()
        if sn.isdigit() and int(s or 0) > 0:
            reales_sem[sn] = int(s or 0)
    ejec = sorted(reales_sem, key=lambda x: int(x))
    sem_actual = ps.normalizar_codigo_semana(ps.isocalendar_to_string(ref)) if hasattr(ps, "isocalendar_to_string") else None
    if sem_actual is None:
        y, w, _ = ref.isocalendar()
        sem_actual = f"{y:04d}{w:02d}"
    base_sem = ejec[-1] if ejec else sem_actual
    sem_corte_vivas = semana_corte_siembras_vivas(db)

    plan_end = ps.normalizar_codigo_semana(ps.sumar_semanas_iso(base_sem, horizonte_semanas))
    sem_actual_n = ps.normalizar_codigo_semana(sem_actual)

    # (a) PARTIDAS LIBRES: semanas de enraizamiento ESTRICTAMENTE futuras (> actual) y NO comprometidas
    # (no aprobadas ni congeladas). De cada una se toma su PROGRAMA de siembra (esquejes por
    # (semana_siembra, variedad), con el corrimiento fenológico de su propio plano). Las <= actual, o las
    # aprobadas/congeladas, van a la SEMILLA con su día mostrado (no se re-optimizan).
    # Clave por (semana_enraizamiento, semana_siembra, variedad): una misma (siembra, variedad) la pueden
    # clavar semanas de enraizamiento distintas; el tramo (y su clavado) pertenece a UNA de ellas.
    # (PERF-ENR-01) Memo LOCAL a este build: el plano semanal SIN horizonte (_aplicar_horizonte=False) es
    # determinista para la misma semana/pedido/base y se pedía hasta 3 veces por semana (acc_libre, demanda
    # y semilla). Se calcula una sola vez por (semana, pedido, base). Vive solo dentro de esta llamada (la BD
    # no cambia durante el build); el objeto devuelto solo se lee, nunca se muta.
    _plano_memo: dict = {}

    def _gen_plano_sin_hz(se_, archivo_, base_):
        k = (ps.normalizar_codigo_semana(str(se_)), str(archivo_), str(base_))
        if k in _plano_memo:
            return _plano_memo[k]
        try:
            r = ps.generar_plano_enraizamiento_semanal(
                db, se_, archivo_pedido=archivo_, base_capacidad=base_, _aplicar_horizonte=False)
        except Exception:
            r = None
        _plano_memo[k] = r
        return r

    acc_libre: dict = {}   # {(semana_enraiz, semana_siembra, variedad): esquejes}
    se = ps.normalizar_codigo_semana(ps.sumar_semanas_iso(sem_actual_n, 1))
    guard = 0
    while se and se != plan_end and guard < 120:
        guard += 1
        if not (ps.es_semana_aprobada(se, None, db) or ps.obtener_plano_congelado(se, db) is not None):
            res = _gen_plano_sin_hz(se, archivo_pedido, base_capacidad)
            for (sie, v), (esq, dia) in _esquejes_siembra_de_plano(res).items():
                sie_n = ps.normalizar_codigo_semana(str(sie))
                k = (se, sie_n, str(v).strip().lower())
                prev_e, prev_d = acc_libre.get(k, (0, None))
                acc_libre[k] = (prev_e + int(esq), prev_d or dia)
        se = ps.normalizar_codigo_semana(ps.sumar_semanas_iso(se, 1))

    partidas_libres = []
    for (se_cl, ss_n, v), (esq, dia) in acc_libre.items():
        if esq <= 0:
            continue
        # Semana de enraizamiento/siembra inválida (p.ej. fila frenada sin siembra): sin fecha viable.
        pares = (_pares_viables(f"S{se_cl}", f"S{ss_n}", ref, festivos)
                 if (str(se_cl).isdigit() and str(ss_n).isdigit()) else [])
        # preferido = día del plano (Dia_Programado) en la semana de enraizamiento; conservarlo si cabe.
        preferido = ob.fecha_desde_semana_dia(f"S{se_cl}", dia) if dia else None
        partidas_libres.append({"clave": (se_cl, ss_n, v), "esquejes": int(esq),
                                "pares": pares, "preferido": preferido, "partible": True})

    # SEMILLA: comprometido que aún ocupa el banco (ejecutado real + aprobados/congelados + semana en curso).
    seed_intervalos = []
    se_ini = ps.normalizar_codigo_semana(ps.restar_semanas_iso(base_sem, _LOOKBACK_SEED_SEMANAS))
    se = se_ini
    guard = 0
    while se and se <= ps.normalizar_codigo_semana(sem_actual) and guard < 120:
        guard += 1
        _agregar_semilla_semana(db, ps, se, festivos, seed_intervalos, gen_plano=_gen_plano_sin_hz)
        se = ps.normalizar_codigo_semana(ps.sumar_semanas_iso(se, 1))
    # Aprobados/congelados FUTUROS (> actual) también son semilla (clavado fijado por su plano).
    se = ps.normalizar_codigo_semana(ps.sumar_semanas_iso(sem_actual, 1))
    guard = 0
    while se and se != plan_end and guard < 120:
        guard += 1
        if ps.es_semana_aprobada(se, None, db) or ps.obtener_plano_congelado(se, db) is not None:
            _agregar_semilla_semana(db, ps, se, festivos, seed_intervalos, solo_congelado=True,
                                    gen_plano=_gen_plano_sin_hz)
        se = ps.normalizar_codigo_semana(ps.sumar_semanas_iso(se, 1))

    out = nivelar_horizonte_core(
        partidas_libres,
        seed_intervalos=seed_intervalos,
        cap_schedule=cap_schedule,
        tope_clavado_dia=tope_clavado_dia,
        semana_corte_seed=f"S{ps.normalizar_codigo_semana(sem_actual)}",
    )
    out["meta"] = {"firma": firma, "base_sem": base_sem, "sem_actual": sem_actual,
                   "plan_end": plan_end, "cap_configurada": bool(cap_schedule),
                   "n_libres": len(partidas_libres), "n_seed": len(seed_intervalos)}

    # (B) COLA DE CAMAS: asignación de bloque por antigüedad de desocupación sobre TODA la demanda del
    # horizonte (semana en curso + comprometidas + libres), para que el bloque sea el MISMO desde cualquier
    # semana y estable ante guardar/fijar (OBS 2). Preferencia: no cambia cantidades ni fechas. Reutiliza
    # acc_libre para las semanas libres; de las demás lee su plano (congelado/cacheado).
    try:
        from app.services.enraizamiento import cola_camas as coca
        # (B3, regla 6) RESERVAS de lo ya clavado pendiente de sembrar (ejecución real, siembra futura y
        # aún no sembrada): consumen su bloque_destino REGISTRADO antes de cualquier programa. El recorrido
        # de la demanda arranca en sem_actual y solo avanza, así que lo clavado en semanas ANTERIORES no
        # entra a demanda_map; estas reservas lo representan. `subtract_ejec` descuenta la porción ya
        # ejecutada de las semanas forward (>= actual) para no contarla dos veces (reserva + programa).
        reservas, subtract_ejec = _reservas_clavado(db, ps, sem_actual_n, ref)

        demanda_map: dict = {}   # (se, sie, v) -> esquejes
        for (se_cl, ss_n, v), (esq, _dia) in acc_libre.items():
            demanda_map[(se_cl, ss_n, v)] = demanda_map.get((se_cl, ss_n, v), 0) + int(esq or 0)
        se = sem_actual_n
        guard = 0
        libres_se = {k[0] for k in acc_libre}
        while se and se != plan_end and guard < 120:
            guard += 1
            if se not in libres_se:   # las libres ya están en acc_libre (no regenerar)
                plano_se = ps.obtener_plano_congelado(se, db)
                if plano_se is None:
                    plano_se = _gen_plano_sin_hz(se, archivo_pedido, base_capacidad)
                for (sie, v), (esq, _d) in _esquejes_siembra_de_plano(plano_se).items():
                    sie_n = ps.normalizar_codigo_semana(str(sie))
                    k = (se, sie_n, str(v).strip().lower())
                    demanda_map[k] = demanda_map.get(k, 0) + int(esq or 0)
            se = ps.normalizar_codigo_semana(ps.sumar_semanas_iso(se, 1))

        # Descontar del PROGRAMA la porción ya ejecutada de las semanas forward (lo que ya está clavado se
        # cuenta como reserva, el resto como programa): evita el doble conteo de camas.
        for k, esq_ej in subtract_ejec.items():
            if k in demanda_map:
                demanda_map[k] = max(0, int(demanda_map[k]) - int(esq_ej))

        demanda = []
        for (se_cl, ss_n, v), esq in demanda_map.items():
            if not str(ss_n).isdigit():
                continue
            try:
                fs = ob.fecha_desde_semana_dia(f"S{ss_n}", "Lunes")
            except Exception:
                continue
            # Las partidas de 0 esquejes (p.ej. canceladas) entran con camas=0: no consumen banco ni
            # camas, pero la cola les fija un bloque DETERMINISTA para que no queden al AUTO (OBS 2).
            esq_i = int(esq or 0)
            camas_i = max(1, int(round(esq_i / 5200.0))) if esq_i > 0 else 0
            demanda.append({"clave": (se_cl, ss_n, v), "fecha_siembra": fs,
                            "camas": camas_i, "variedad": v, "sem_siembra": ss_n})
        demanda.sort(key=lambda d: (d["fecha_siembra"], d["clave"]))
        cola = coca.construir_asignacion_bloques_horizonte(db, demanda, ref=ref, reservas=reservas)
        out["asignacion_bloques"] = cola.get("asignaciones", {})
        out["orden_bloques"] = cola.get("orden_bloques", [])
        _resumen_cola = cola.get("resumen", {}) or {}
        if isinstance(out.get("reporte"), dict):
            out["reporte"]["orden_bloques"] = out["orden_bloques"]  # para API/pantalla
            out["reporte"]["camas_reservadas_clavado"] = _resumen_cola.get("camas_reservadas_clavado", {})
            out["reporte"]["avisos_reserva_clavado"] = _resumen_cola.get("avisos_reserva", [])
    except Exception:
        out["asignacion_bloques"] = {}
        out["orden_bloques"] = []

    if firma is not None:
        _CACHE_HORIZONTE.clear()
        _CACHE_HORIZONTE[ckey] = out
    return out


def _siembra_seed(clav: date, sem_siembra: str, festivos) -> date:
    """Fecha de siembra de un intervalo de semilla (SOP-LOGIC-07b A4): un día de la semana de siembra de
    la partida que caiga dentro de 18-25 d del clavado (el más cercano a 21); si no hay, clavado + 21."""
    ss = str(sem_siembra or "").replace("S", "").split(".")[0].strip()
    if ss.isdigit():
        try:
            lun = ob.fecha_desde_semana_dia(f"S{ss}", "Lunes")
            cands = [lun + timedelta(days=k) for k in range(6) if fb._es_operativo(lun + timedelta(days=k), festivos)]
            viables = [d for d in cands if fb.BANCO_MIN_DIAS <= (d - clav).days <= fb.BANCO_MAX_DIAS]
            if viables:
                return min(viables, key=lambda d: (abs((d - clav).days - ob.DIAS_PERMANENCIA_BANCO), d))
        except Exception:
            pass
    return clav + timedelta(days=ob.DIAS_PERMANENCIA_BANCO)


def _agregar_semilla_semana(db, ps, se: str, festivos, seed_intervalos: list, solo_congelado: bool = False,
                            gen_plano=None):
    """Añade a la semilla los intervalos de banco de UNA semana de enraizamiento comprometida.

    Regla (A4): una semana CERRADA (con ejecución real) ocupa el banco SOLO por lo realmente clavado, en
    su fecha real (semana + día si la fecha guardada no es consistente). Una semana SIN real todavía (en
    curso, aprobada o congelada) ocupa por su PROGRAMA, en el día MOSTRADO. La siembra de cada intervalo
    usa la semana de siembra de la partida (día dentro de 18-25), no 21 d fijos.
    """
    from app.models.models import EjecucionEnraizamiento

    se_norm = ps.normalizar_codigo_semana(se)

    rows = []
    if not solo_congelado:
        rows = db.query(EjecucionEnraizamiento).filter(
            EjecucionEnraizamiento.semana_enraizamiento.in_([se_norm, f"S{se_norm}", se])
        ).all()
    tiene_real = any(int(r.esquejes_reales or 0) > 0 for r in rows)

    # Semana CERRADA: solo lo REALMENTE clavado (sin sumar remanente de programa no ejecutado).
    if tiene_real:
        for r in rows:
            esq = int(r.esquejes_reales or 0)
            if esq <= 0:
                continue
            clav = _fecha_clavado_real(r, se_norm)
            if clav is None:
                continue
            sem_sie = ps.normalizar_codigo_semana(str(getattr(r, "semana_siembra_proyectada", "") or ""))
            seed_intervalos.append({"clavado": clav, "siembra": _siembra_seed(clav, sem_sie, festivos),
                                    "esquejes": esq, "semana_enraiz": f"S{se_norm}"})
        return

    # Semana SIN real: ocupa por su PROGRAMA (congelado si existe, o calculado), por el día MOSTRADO.
    plano = ps.obtener_plano_congelado(se_norm, db)
    det = None
    if plano is not None:
        det = plano.get("df_plano_detallado") if isinstance(plano, dict) else getattr(plano, "df_plano_detallado", None)
    if det is None and not solo_congelado:
        try:
            if gen_plano is not None:   # (PERF) memo local al build (misma semana/pedido/base)
                res = gen_plano(se_norm, "PedidoConsolidado_master.xlsx", "std_5200")
            else:
                res = ps.generar_plano_enraizamiento_semanal(
                    db, se_norm, archivo_pedido="PedidoConsolidado_master.xlsx", _aplicar_horizonte=False)
            det = res.get("df_plano_detallado") if res else None
        except Exception:
            det = None
    if det is None or getattr(det, "empty", True):
        return
    for _, row in det.iterrows():
        esq = int(round(float(row.get("Esquejes", 0) or 0)))
        if esq <= 0:
            continue
        dia_prog = str(row.get("Dia_Programado") or row.get("Dia_Tentativo") or "Lunes")
        clav = ob.fecha_desde_semana_dia(f"S{se_norm}", dia_prog)
        sem_sie = str(row.get("Semana_Siembra_Efectiva") or row.get("Semana_Siembra") or "")
        seed_intervalos.append({"clavado": clav, "siembra": _siembra_seed(clav, sem_sie, festivos),
                                "esquejes": esq, "semana_enraiz": f"S{se_norm}"})


_DIAS_ES = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]


def _dia_semana_es(d: date) -> str:
    return _DIAS_ES[d.weekday()]


def _aplicar_bloque_cola(fila: dict, clave, asignacion_bloques: Optional[dict],
                         orden_bloques: Optional[list] = None):
    """(B) Fija Bloque_Destino + naves sugeridas + motivo desde la cola de camas, si hay asignación para
    la clave. Es preferencia: si no hay asignación, se deja el bloque que traía el lote.

    Excepción (OBS 2): una fila VACÍA (0 esquejes, p.ej. cancelada) no entra en la cola, así que su bloque
    quedaría al AUTO viejo y bailaría entre guardar/fijar. Para esas, se fija el bloque más antiguo de la
    cola (orden_bloques[0]) de forma determinista. El bloque es cosmético porque no tiene camas."""
    a = (asignacion_bloques or {}).get(tuple(clave))
    if not a or not a.get("bloque_principal"):
        if int(float(fila.get("Esquejes", 0) or 0)) <= 0 and orden_bloques:
            b0 = str(orden_bloques[0])
            fila["Bloque_Destino"] = f"Bloque {b0}" if not b0.startswith("Bloque") else b0
            fila["Naves_Sugeridas"] = ""
            fila["Motivo_Bloque"] = "sin camas requeridas (0 esquejes)"
        return
    b = str(a["bloque_principal"])
    fila["Bloque_Destino"] = f"Bloque {b}" if not b.startswith("Bloque") else b
    naves = a.get("naves", {}).get(b, [])
    fila["Naves_Sugeridas"] = ", ".join(naves)
    fila["Motivo_Bloque"] = a.get("motivo", "")
    if int(a.get("camas_faltantes", 0) or 0) > 0:
        fila["Motivo_Bloque"] += f" · faltan {a['camas_faltantes']} camas listas (preferencia, no reduce el programa)"


# SOP-LOGIC-07b — clasificación de columnas al PARTIR un lote en tramos (frío/banco):
#  · COLS_ADITIVAS: cantidades que escalan con los esquejes del tramo. Se PRORRATEAN por esquejes y la
#    última fila emitida recibe el RESTO, para que la suma de las filas sea EXACTAMENTE la del lote.
#    (Esquejes, Camas_Campo, Bandejas_112 y Esquejes_Bandejas se derivan aparte de los esquejes del tramo.)
#  · COLS_PLAN_NO_REPARTIR: plan/meta/pedido de nivel variedad+semana; NO se fraccionan. Como hay
#    consumidores que las suman POR FILA (kpis del plano), se atribuyen ÍNTEGRAS a la PRIMERA fila emitida
#    y 0 en las demás, así el total por variedad/semana no cambia al partir el lote.
COLS_ADITIVAS = ("Tallos_Esperados", "Tallos_Rescatados_Deficit", "Tallos_Descongestionados",
                 "Esquejes_Cancelados_SOP", "Esquejes_Pendiente_Cama_SOP")
COLS_PLAN_NO_REPARTIR = ("Esquejes_Pedido", "Esquejes_Meta_Plan", "Esquejes_Plan_Real",
                         "Tallos_Plan_Meta", "Camas_Meta_Plan", "Diferencia_Esquejes_Plan")


def _mejor_dia_siembra(clavado: date, sem_siembra: str, esq: int, siembra_carga: dict,
                       tope: int = nb.TOPE_MOVIMIENTO_DIARIO_DEF, festivos=None):
    """Para un clavado FIJO, elige el día de siembra (Lun–Sáb) de la semana pedida que deja el banco en
    18–25 días lo más cerca de 21, sin pasar el tope diario de siembra (sumando lo ya colocado ese día por
    otras semanas). Si ningún día de esa semana cae en 18–25, elige el más cercano al rango y lo avisa.
    Devuelve (fecha_siembra, dias_banco, motivo). La regla del banco manda sobre el tope (blando)."""
    try:
        lun = fb.lunes_de_semana(sem_siembra)
    except Exception:
        return None, None, ""
    cands = [lun + timedelta(days=k) for k in range(6) if fb._es_operativo(lun + timedelta(days=k), festivos)]
    if not cands:
        return None, None, ""

    def _dist_rango(b: int) -> int:
        return max(fb.BANCO_MIN_DIAS - b, b - fb.BANCO_MAX_DIAS, 0)

    opciones = []
    for d in cands:
        b = (d - clavado).days
        sobre_tope = 0 if (siembra_carga.get(d.isoformat(), 0) + max(0, esq)) <= tope else 1
        # Orden: 1) dentro del rango 18–25, 2) no pasar el tope, 3) más cerca de 21, 4) día más temprano.
        opciones.append((_dist_rango(b), sobre_tope, abs(b - fb.BANCO_OBJETIVO_DIAS), b, d))
    opciones.sort()
    dist0, sobre_tope, _cerca, banco, dia = opciones[0]
    motivo = (f"banco {banco} d" if dist0 == 0
              else f"banco {banco} d, fuera de {fb.BANCO_MIN_DIAS}–{fb.BANCO_MAX_DIAS}")
    if sobre_tope:
        motivo += " · tope de siembra superado"
    return dia, banco, motivo


def expandir_lotes_con_tramos(lotes_raw: list, tramos: dict, claves_sin_fecha: Optional[set] = None,
                              asignacion_bloques: Optional[dict] = None,
                              orden_bloques: Optional[list] = None) -> tuple:
    """(c) Reparte cada lote del plano en sus tramos del horizonte (una fila por tramo).

    Devuelve (lotes_con_tramo, lotes_sin_tramo). Cada fila con tramo trae Fecha_Clavado, Fecha_Siembra,
    Dias_Frio, Dias_Banco, Dia_Programado (día del clavado) y Motivo. Los lotes se AGRUPAN por tramo
    (misma semana_enraiz+siembra+variedad): el reparto de esquejes del tramo se prorratea entre los
    sublotes de ese grupo, para que un sublote NO reciba el tramo completo (evita el doble conteo). Los
    lotes sin tramo se devuelven aparte con Fecha vacía y Motivo (fallback / semana en curso / sin fecha).
    Si se pasa asignacion_bloques (cola de camas, ticket B), fija Bloque_Destino por clave. No cambia las
    cantidades del plano.
    """
    claves_sin_fecha = claves_sin_fecha or set()
    try:
        from app.services.enraizamiento.helpers import calcular_bandejas_redondeadas, CAVIDADES_POR_BANDEJA
    except Exception:
        calcular_bandejas_redondeadas = lambda e: int(round(e / 112.0))
        CAVIDADES_POR_BANDEJA = 112

    def _clave(lote):
        return (ps_norm_week(str(lote.get("Semana_Enraizamiento", ""))),
                ps_norm_week(str(lote.get("Semana_Siembra", ""))),
                str(lote.get("Variedad", "")).strip().lower())

    # Agrupar lotes por clave para prorratear cada tramo entre sus sublotes (sin duplicar).
    grupos: dict = {}
    for lote in lotes_raw:
        grupos.setdefault(_clave(lote), []).append(lote)

    con, sin = [], []
    grupos_con = [(k, g) for k, g in grupos.items() if tramos.get(k)]
    grupos_sin = [(k, g) for k, g in grupos.items() if not tramos.get(k)]

    # 1) Grupos CON tramo (horizonte): el nivelado ya fijó clavado/siembra; aquí se reparten.
    for clave, lotes_grupo in grupos_con:
        tr = tramos.get(clave)
        sem_enraiz = f"S{clave[0]}"
        try:
            jueves = fb.jueves_llegada_normal(sem_enraiz)
        except Exception:
            jueves = None
        n = len(tr)
        esq_grupo = sum(int(l.get("Esquejes", 0) or 0) for l in lotes_grupo) or 1
        # Prorratear la participación de cada sublote dentro del grupo (sin duplicar al partir).
        for lote in lotes_grupo:
            esq_lote = int(lote.get("Esquejes", 0) or 0)
            cap_cama = int(lote.get("Capacidad_Cama_Bloque") or 5200) or 5200
            # 1) Esquejes de ESTE sublote por tramo (a prorrata de su peso en el grupo; último = resto).
            #    Decide qué filas emiten: un tramo con 0 esquejes no genera fila (salvo lote de un solo tramo).
            esq_por_tramo, repartido = [], 0
            for idx, t in enumerate(tr):
                if idx == n - 1:
                    er = esq_lote - repartido
                else:
                    er = int(round(esq_lote * (int(t["esquejes"]) / esq_grupo)))
                    repartido += er
                esq_por_tramo.append(er)
            emitidos = [i for i, er in enumerate(esq_por_tramo) if er > 0 or n == 1]
            if not emitidos:
                continue
            idx_primero, idx_ultimo = emitidos[0], emitidos[-1]
            # 2) Totales del lote de cada columna ADITIVA presente, para prorratear con resto exacto.
            tot_adit = {k: int(round(float(lote.get(k, 0) or 0))) for k in COLS_ADITIVAS if k in lote}
            acc_adit = {k: 0 for k in tot_adit}
            for idx in emitidos:
                t = tr[idx]
                c, s = t["clavado"], t["siembra"]
                esq_row = esq_por_tramo[idx]
                fila = dict(lote)
                # Cantidades derivadas de los esquejes del tramo.
                fila["Esquejes"] = esq_row
                fila["Camas_Campo"] = round(esq_row / cap_cama, 1)
                fila["Bandejas_112"] = calcular_bandejas_redondeadas(esq_row)
                if "Esquejes_Bandejas" in fila:
                    fila["Esquejes_Bandejas"] = int(fila["Bandejas_112"]) * CAVIDADES_POR_BANDEJA
                # Columnas aditivas: prorrata por esquejes; la ÚLTIMA fila emitida recibe el resto exacto.
                if idx == idx_ultimo:
                    for k in tot_adit:
                        fila[k] = tot_adit[k] - acc_adit[k]
                else:
                    frac = (esq_row / esq_lote) if esq_lote else 0.0
                    for k in tot_adit:
                        v = int(round(tot_adit[k] * frac))
                        acc_adit[k] += v
                        fila[k] = v
                # Plan/meta de nivel variedad+semana: íntegras en la primera fila, 0 en las demás
                # (no se fraccionan, pero el total por variedad/semana no cambia al partir).
                if idx != idx_primero:
                    for k in COLS_PLAN_NO_REPARTIR:
                        if k in fila:
                            fila[k] = 0
                # Una partida de 0 esquejes no muestra frío 0 / banco 0, sino "—" (Dias_* = None).
                if esq_row > 0:
                    d_frio = fb.dias_frio(jueves, c) if jueves is not None else None
                    d_banco = (s - c).days
                else:
                    d_frio = d_banco = None
                fila["Fecha_Clavado"] = c.isoformat()
                fila["Fecha_Siembra"] = s.isoformat()
                fila["Dias_Frio"] = d_frio
                fila["Dias_Banco"] = d_banco
                fila["Dia_Programado"] = _dia_semana_es(c)
                fila["Dia_Clavado"] = _dia_semana_es(c)
                fila["Es_Nivelado"] = True
                fila["Es_Tramo_Partido"] = n > 1
                fila["Motivo_Fecha"] = (f"frío {d_frio} d, banco {d_banco} d"
                                        + (f" (tramo {idx + 1}/{n})" if n > 1 else ""))
                _aplicar_bloque_cola(fila, clave, asignacion_bloques, orden_bloques)
                con.append(fila)

    # 2) Grupos SIN tramo (semana en curso / fuera del horizonte): las fechas NO se derivan aquí. El día
    #    definitivo lo fija nivelar_distribucion_diaria DESPUÉS; la fecha, el frío y el banco se derivan en
    #    derivar_fechas_sin_tramo con ese día ya definitivo (invariante: día = weekday(Fecha_Clavado)).
    for clave, lotes_grupo in grupos_sin:
        sin_fecha_viable = clave in claves_sin_fecha
        for lote in lotes_grupo:
            fila = dict(lote)
            fila["Fecha_Clavado"] = ""
            fila["Fecha_Siembra"] = ""
            fila["Dias_Frio"] = None
            fila["Dias_Banco"] = None
            fila.setdefault("Es_Tramo_Partido", False)
            fila["Motivo_Fecha"] = ("sin fecha viable (no hay frío 4-14 / banco 18-25)" if sin_fecha_viable
                                    else "día del plano (semana en curso o fuera del horizonte)")
            fila["_sin_fecha_viable"] = bool(sin_fecha_viable)   # lo consume derivar_fechas_sin_tramo
            _aplicar_bloque_cola(fila, clave, asignacion_bloques, orden_bloques)
            sin.append(fila)
    return con, sin


def derivar_fechas_sin_tramo(lotes_sin: list, tramos_horizonte: Optional[dict] = None,
                             festivos=None) -> list:
    """Deriva Fecha_Clavado/Fecha_Siembra/Dias_Frio/Dias_Banco/Motivo_Fecha de los lotes SIN tramo con el
    Dia_Programado YA definitivo (después de nivelar_distribucion_diaria), para que el día de la semana de
    Fecha_Clavado coincida SIEMPRE con Dia_Programado/Dia_Clavado. El clavado es (semana + día); la siembra
    se elige en su semana con banco 18–25 cerca de 21, respetando el tope diario que ya suman los tramos del
    horizonte (tope ENTRE semanas). "sin fecha viable" queda en blanco; 0 esquejes deja frío/banco en None."""
    siembra_carga: dict = {}
    for tr_list in (tramos_horizonte or {}).values():
        for t in tr_list:
            s = t.get("siembra")
            e = int(t.get("esquejes", 0) or 0)
            if s is not None and e > 0:
                key = s.isoformat() if hasattr(s, "isoformat") else str(s)
                siembra_carga[key] = siembra_carga.get(key, 0) + e
    for fila in lotes_sin:
        sin_fecha_viable = bool(fila.pop("_sin_fecha_viable", False))
        esq = int(fila.get("Esquejes", 0) or 0)
        dia = str(fila.get("Dia_Programado") or fila.get("Dia_Clavado")
                  or fila.get("Dia_Tentativo") or "Lunes")
        fila["Dia_Clavado"] = dia   # día definitivo, consistente con la fecha que se deriva abajo
        sem_e = ps_norm_week(str(fila.get("Semana_Enraizamiento", "")))
        sem_s = ps_norm_week(str(fila.get("Semana_Siembra", "")))
        f_clav = ""
        d_frio = d_banco = None
        fila["Fecha_Siembra"] = ""
        motivo = ("sin fecha viable (no hay frío 4-14 / banco 18-25)" if sin_fecha_viable
                  else "día del plano (semana en curso o fuera del horizonte)")
        if not sin_fecha_viable and sem_e and sem_s:
            try:
                clav = ob.fecha_desde_semana_dia(f"S{sem_e}", dia)
                f_clav = clav.isoformat()
                d_sie, banco, motivo_s = _mejor_dia_siembra(clav, f"S{sem_s}", esq, siembra_carga)
                if d_sie is not None:
                    fila["Fecha_Siembra"] = d_sie.isoformat()
                    motivo = motivo_s
                    if esq > 0:
                        d_banco = banco
                        try:
                            d_frio = fb.dias_frio(fb.jueves_llegada_normal(f"S{sem_e}"), clav)
                        except Exception:
                            d_frio = None
                        siembra_carga[d_sie.isoformat()] = siembra_carga.get(d_sie.isoformat(), 0) + esq
            except Exception:
                f_clav = ""
                fila["Fecha_Siembra"] = ""
        fila["Fecha_Clavado"] = f_clav
        fila["Dias_Frio"] = d_frio
        fila["Dias_Banco"] = d_banco
        fila["Motivo_Fecha"] = motivo
    return lotes_sin


def ps_norm_week(val: str) -> str:
    try:
        import app.services.enraizamiento.plano_service as ps
        return ps.normalizar_codigo_semana(val)
    except Exception:
        return str(val or "").replace("S", "").split(".")[0].strip()


def _fecha_clavado_real(r, se_norm: str) -> Optional[date]:
    """Fecha de clavado REAL de un registro de ejecución (SOP-LOGIC-07b A4).

    Usa fecha_clavado SOLO si cae en la semana ISO de enraizamiento Y coincide con dia_clavado; de lo
    contrario (p.ej. semanas cargadas en bloque, donde fecha_clavado es la fecha de carga), se deriva de
    semana + dia_clavado. Así la semilla no muestra todas las filas el mismo lunes de la semana siguiente.
    """
    dia = str(getattr(r, "dia_clavado", "") or "").strip()
    por_dia = None
    if dia:
        try:
            por_dia = ob.fecha_desde_semana_dia(f"S{se_norm}", dia)
        except Exception:
            por_dia = None
    fc = str(getattr(r, "fecha_clavado", "") or "").strip()
    if fc and fc.lower() not in ("nan", "none", "nat", "0", "0.0"):
        try:
            d = date.fromisoformat(fc[:10])
            y, w, _ = d.isocalendar()
            misma_semana = f"{y:04d}{w:02d}" == se_norm
            mismo_dia = (por_dia is None) or (_dia_semana_es(d) == _dia_semana_es(por_dia))
            if misma_semana and mismo_dia:
                return d
        except Exception:
            pass
    return por_dia
