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
HORIZONTE_SEMANAS_DEF = 16          # ventana de nivelado hacia adelante desde la última ejecutada
_LOOKBACK_SEED_SEMANAS = 4          # banco máx 25 d ≈ 4 semanas: comprometidos que aún ocupan el banco

_CACHE_HORIZONTE: dict = {}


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

    # Partidas con fecha viable van al nivelador; las sin fecha se reportan aparte (no se descartan).
    sin_fecha = [p for p in partidas_libres if not p.get("pares")]
    con_fecha = [p for p in partidas_libres if p.get("pares")]

    partidas_nb = [
        {"esquejes": int(p["esquejes"] or 0), "pares": list(p["pares"]),
         "partible": bool(p.get("partible", True)), "preferido": p.get("preferido")}
        for p in con_fecha
    ]
    r = nb.nivelar_clavado(
        partidas_nb,
        cap_schedule=cap_schedule,
        tope_clavado_dia=tope_clavado_dia,
        seed_occ=seed_occ,
        seed_clav=seed_clav,
        seed_siem=seed_siem,
        prioridad=prioridad,
    )

    # Mapear tramos de vuelta a su clave (semana_siembra, variedad).
    tramos: dict = {}
    for p, asg in zip(con_fecha, r["asignaciones"]):
        tramos[p["clave"]] = [
            {"clavado": c, "siembra": s, "esquejes": int(e)} for (c, s, e) in asg if int(e) > 0
        ]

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

    reporte = {
        "tope_clavado_dia": int(tope_clavado_dia),
        "partidas_sin_fecha": [
            {"clave": list(p["clave"]), "esquejes": int(p["esquejes"] or 0)} for p in sin_fecha
        ],
        "esquejes_sin_fecha": int(sum(int(p["esquejes"] or 0) for p in sin_fecha)),
        "dias_sobre_tope_semilla": sobre_tope_seed,     # no decidibles (clavado ya mostrado/ejecutado)
        "dias_sobre_tope_futuro": sobre_tope_futuro,    # decidibles por el nivelado
        "avisos_banco": r["avisos"],                    # amarillo/rojo contra capacidad (si hay)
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
    acc_libre: dict = {}   # {(semana_enraiz, semana_siembra, variedad): esquejes}
    se = ps.normalizar_codigo_semana(ps.sumar_semanas_iso(sem_actual_n, 1))
    guard = 0
    while se and se != plan_end and guard < 120:
        guard += 1
        if not (ps.es_semana_aprobada(se, None, db) or ps.obtener_plano_congelado(se, db) is not None):
            try:
                res = ps.generar_plano_enraizamiento_semanal(
                    db, se, archivo_pedido=archivo_pedido, base_capacidad=base_capacidad,
                    _aplicar_horizonte=False)
            except Exception:
                res = None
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
        _agregar_semilla_semana(db, ps, se, festivos, seed_intervalos)
        se = ps.normalizar_codigo_semana(ps.sumar_semanas_iso(se, 1))
    # Aprobados/congelados FUTUROS (> actual) también son semilla (clavado fijado por su plano).
    se = ps.normalizar_codigo_semana(ps.sumar_semanas_iso(sem_actual, 1))
    guard = 0
    while se and se != plan_end and guard < 120:
        guard += 1
        if ps.es_semana_aprobada(se, None, db) or ps.obtener_plano_congelado(se, db) is not None:
            _agregar_semilla_semana(db, ps, se, festivos, seed_intervalos, solo_congelado=True)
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

    if firma is not None:
        _CACHE_HORIZONTE.clear()
        _CACHE_HORIZONTE[ckey] = out
    return out


def _agregar_semilla_semana(db, ps, se: str, festivos, seed_intervalos: list, solo_congelado: bool = False):
    """Añade a la semilla los intervalos de banco de UNA semana de enraizamiento comprometida.

    Clavado real (ejecutado) donde lo haya; el resto del programa, por el día MOSTRADO (Dia_Programado)
    de su plano. Sin doble conteo: el programa cuenta solo el remanente sobre lo ya ejecutado por variedad.
    """
    from app.models.models import EjecucionEnraizamiento

    se_norm = ps.normalizar_codigo_semana(se)
    real_por_var: dict = {}
    if not solo_congelado:
        rows = db.query(EjecucionEnraizamiento).filter(
            EjecucionEnraizamiento.semana_enraizamiento.in_([se_norm, f"S{se_norm}", se])
        ).all()
        for r in rows:
            esq = int(r.esquejes_reales or 0)
            if esq <= 0:
                continue
            clav = _fecha_clavado_real(r, se_norm)
            if clav is None:
                continue
            seed_intervalos.append({"clavado": clav, "siembra": clav + timedelta(days=ob.DIAS_PERMANENCIA_BANCO),
                                    "esquejes": esq, "semana_enraiz": f"S{se_norm}"})
            v = str(r.variedad).strip().lower()
            real_por_var[v] = real_por_var.get(v, 0) + esq

    # Programa del plano (congelado si existe, o calculado) por el día MOSTRADO; remanente sobre lo real.
    plano = ps.obtener_plano_congelado(se_norm, db)
    det = None
    if plano is not None:
        det = plano.get("df_plano_detallado") if isinstance(plano, dict) else getattr(plano, "df_plano_detallado", None)
    if det is None and not solo_congelado:
        try:
            res = ps.generar_plano_enraizamiento_semanal(
                db, se_norm, archivo_pedido="PedidoConsolidado_master.xlsx", _aplicar_horizonte=False)
            det = res.get("df_plano_detallado")
        except Exception:
            det = None
    if det is None or getattr(det, "empty", True):
        return
    for _, row in det.iterrows():
        v = str(row.get("Variedad", "")).strip().lower()
        esq = int(round(float(row.get("Esquejes", 0) or 0)))
        if esq <= 0:
            continue
        remanente = max(0, esq - real_por_var.get(v, 0))
        real_por_var[v] = max(0, real_por_var.get(v, 0) - esq)  # consumir lo real contra el programa
        if remanente <= 0:
            continue
        dia_prog = str(row.get("Dia_Programado") or row.get("Dia_Tentativo") or "Lunes")
        clav = ob.fecha_desde_semana_dia(f"S{se_norm}", dia_prog)
        seed_intervalos.append({"clavado": clav, "siembra": clav + timedelta(days=ob.DIAS_PERMANENCIA_BANCO),
                                "esquejes": remanente, "semana_enraiz": f"S{se_norm}"})


_DIAS_ES = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]


def _dia_semana_es(d: date) -> str:
    return _DIAS_ES[d.weekday()]


def expandir_lotes_con_tramos(lotes_raw: list, tramos: dict, claves_sin_fecha: Optional[set] = None) -> tuple:
    """(c) Reparte cada lote del plano en sus tramos del horizonte (una fila por tramo).

    Devuelve (lotes_con_tramo, lotes_sin_tramo). Cada fila con tramo trae Fecha_Clavado, Fecha_Siembra,
    Dias_Frio, Dias_Banco, Dia_Programado (día del clavado) y Motivo. Los lotes se AGRUPAN por tramo
    (misma semana_enraiz+siembra+variedad): el reparto de esquejes del tramo se prorratea entre los
    sublotes de ese grupo, para que un sublote NO reciba el tramo completo (evita el doble conteo). Los
    lotes sin tramo se devuelven aparte con Fecha vacía y Motivo (fallback / semana en curso / sin fecha).
    No cambia las cantidades del plano.
    """
    claves_sin_fecha = claves_sin_fecha or set()
    try:
        from app.services.enraizamiento.helpers import calcular_bandejas_redondeadas
    except Exception:
        calcular_bandejas_redondeadas = lambda e: int(round(e / 112.0))

    def _clave(lote):
        return (ps_norm_week(str(lote.get("Semana_Enraizamiento", ""))),
                ps_norm_week(str(lote.get("Semana_Siembra", ""))),
                str(lote.get("Variedad", "")).strip().lower())

    # Agrupar lotes por clave para prorratear cada tramo entre sus sublotes (sin duplicar).
    grupos: dict = {}
    for lote in lotes_raw:
        grupos.setdefault(_clave(lote), []).append(lote)

    con, sin = [], []
    for clave, lotes_grupo in grupos.items():
        tr = tramos.get(clave)
        if not tr:
            motivo = ("sin fecha viable (no hay frío 4-14 / banco 18-25)"
                      if clave in claves_sin_fecha else "día del plano (semana en curso o fuera del horizonte)")
            for lote in lotes_grupo:
                fila = dict(lote)
                fila["Fecha_Clavado"] = ""
                fila["Fecha_Siembra"] = ""
                fila["Dias_Frio"] = None
                fila["Dias_Banco"] = None
                fila.setdefault("Es_Tramo_Partido", False)
                fila["Motivo_Fecha"] = motivo
                sin.append(fila)
            continue

        sem_enraiz = f"S{clave[0]}"
        try:
            jueves = fb.jueves_llegada_normal(sem_enraiz)
        except Exception:
            jueves = None
        n = len(tr)
        esq_grupo = sum(int(l.get("Esquejes", 0) or 0) for l in lotes_grupo) or 1
        # Prorratear la participación de cada sublote dentro del grupo.
        for lote in lotes_grupo:
            esq_lote = int(lote.get("Esquejes", 0) or 0)
            cap_cama = int(lote.get("Capacidad_Cama_Bloque") or 5200) or 5200
            repartido = 0
            for idx, t in enumerate(tr):
                c, s = t["clavado"], t["siembra"]
                # esquejes del tramo que corresponden a este sublote (a prorrata de su peso en el grupo).
                if idx == n - 1:
                    esq_row = esq_lote - repartido
                else:
                    esq_row = int(round(esq_lote * (int(t["esquejes"]) / esq_grupo)))
                    repartido += esq_row
                if esq_row <= 0 and n > 1:
                    continue
                fila = dict(lote)
                fila["Esquejes"] = esq_row
                fila["Camas_Campo"] = round(esq_row / cap_cama, 1)
                fila["Bandejas_112"] = calcular_bandejas_redondeadas(esq_row)
                d_frio = fb.dias_frio(jueves, c) if jueves is not None else None
                d_banco = (s - c).days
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
                con.append(fila)
    return con, sin


def ps_norm_week(val: str) -> str:
    try:
        import app.services.enraizamiento.plano_service as ps
        return ps.normalizar_codigo_semana(val)
    except Exception:
        return str(val or "").replace("S", "").split(".")[0].strip()


def _fecha_clavado_real(r, se_norm: str) -> Optional[date]:
    """Fecha de clavado de un registro de ejecución: por fecha_clavado si es válida, si no por dia_clavado."""
    fc = str(getattr(r, "fecha_clavado", "") or "").strip()
    if fc:
        try:
            return date.fromisoformat(fc[:10])
        except Exception:
            pass
    dia = getattr(r, "dia_clavado", None)
    if dia:
        try:
            return ob.fecha_desde_semana_dia(f"S{se_norm}", str(dia))
        except Exception:
            pass
    return None
