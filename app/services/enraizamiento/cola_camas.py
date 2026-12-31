"""
SOP-LOGIC-07b (Ticket B): COLA DE CAMAS por antigüedad de desocupación.

Convierte el orden de siembra en una cola de camas físicas: primero las camas que llevan más tiempo
vacías, completando el bloque abierto (naves seguidas) antes de pasar al siguiente. Es una PREFERENCIA:
nunca reduce, aplaza ni parte un programa (el total semanal lo decide la capacidad). Propone el
Bloque_Destino y las naves sugeridas; NO escribe ubicaciones. Determinista; se calcula una vez para el
horizonte y lo leen los dos puntos de plano_service. Datos reales SOLO de lectura.

Desocupación de una cama (fecha en que queda libre para una siembra nueva):
- Con siembra viva: fecha_siembra + dia_inicio + duración_corte + 3 d de preparación (la MISMA fórmula de
  la ocupación, semanas_ocupadas_por_ciclo).
- Sin siembra viva: último corte en recepcion_diaria_cama + 3 d.
- Sin dato: NO es "libre". Se marca y no se ofrece antes que las que tienen dato (salvo override manual).
Excluidas: activa=0 (naves banco). Con semana_baja: ocupadas hasta terminar su ciclo, no se resiembran.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Optional

DIAS_PREPARACION_CAMA = 3
# (B4) Ciclo COMPLETO conservador (días) para decidir si una cama en baja alcanza a terminar un ciclo
# nuevo antes de su baja. Se usa un valor amplio (dia_inicio ~70 + corte largo + preparación) para NUNCA
# resembrar una cama cuya baja no deje terminar el ciclo; si en algo yerra, es por no ofrecerla (seguro).
CICLO_SIEMBRA_DIAS_DEF = 130
# Vecindad de bloques confirmada (07 contiguo al 04). Parámetro: solo 04-07 confirmada.
VECINDAD_BLOQUES = {"04": "07"}


def _lunes_semana(sem) -> Optional["date"]:
    """Lunes (date) de un código de semana ISO 'YYYYWW'/'SYYYYWW'. None si no es válido."""
    s = "".join(ch for ch in str(sem or "") if ch.isdigit())
    if len(s) != 6:
        return None
    try:
        return date.fromisocalendar(int(s[:4]), int(s[4:]), 1)
    except Exception:
        return None
# Bloques que NO son de siembra comercial por cola (banco de enraizamiento).
BLOQUES_BANCO = {"03": {"03", "04"}}  # bloque -> naves que son banco (activa=0). Informativo.


# --------------------------------------------------------------------------------------------------
# NÚCLEO PURO (sin BD): dada la disponibilidad por cama y la demanda cronológica, asigna bloque y naves.
# --------------------------------------------------------------------------------------------------
def _orden_bloques(camas: list, ref: date) -> list:
    """Orden de bloques por ANTIGÜEDAD de desocupación del BLOQUE (su disponibilidad representativa, no la
    de una cama suelta): se usa la MEDIANA de las fechas de sus camas, para que unas pocas camas libres
    tempranas (p.ej. 2 sueltas del 02) no adelanten un bloque cuyo grueso libera tarde. Las camas sin
    fecha pesan como "muy tarde" (date.max). Los bloques sin ninguna cama con fecha van al final. El 07
    se reubica contiguo al 04 (04 -> 07)."""
    por_bloque: dict = {}
    for c in camas:
        por_bloque.setdefault(c["bloque"], []).append(c)

    def _mediana_fecha(b):
        fechas = sorted((c["disponible"] or date.max) for c in por_bloque[b])
        if not fechas:
            return date.max
        n = len(fechas)
        return fechas[n // 2] if n % 2 == 1 else fechas[n // 2 - 1]

    def _clave(b):
        return (_mediana_fecha(b), b)
    orden = sorted([b for b in por_bloque if b != "07"], key=_clave)
    # 07 contiguo al 04: insertarlo inmediatamente después del 04 (nunca en medio de otros).
    if "07" in por_bloque:
        if "04" in orden:
            orden.insert(orden.index("04") + 1, "07")
        else:
            orden.append("07")
    return orden


def asignar_cola(camas: list, demanda: list, ref: date,
                 vecindad: Optional[dict] = None, reservas: Optional[list] = None) -> dict:
    """Asigna cada partida (en orden cronológico de siembra) a camas físicas de la cola.

    camas: [{"cama_id","bloque","nave","lado","cama","disponible": date|None,"motivo": str}]
    demanda: [{"clave","fecha_siembra": date,"camas": int,"variedad","sem_siembra"}] YA en orden
             cronológico (primero lo clavado pendiente de sembrar, luego los programas, por fecha).
    reservas: camas YA comprometidas por material clavado pendiente de sembrar (ejecución real), que
             CONSUMEN su bloque_destino REGISTRADO antes que cualquier programa (regla 6). Cada una:
             {"bloque","camas": int,"sie": date|None,"sem_siembra"}. Si el bloque no tiene tantas camas
             libres, se avisa y NO se reasigna a otro bloque.
    Devuelve: {"asignaciones": {clave: {"bloques": {b: camas}, "naves": {b: [naves]},
               "bloque_principal": b, "motivo": str, "camas_faltantes": int}},
               "orden_bloques": [...], "resumen": {...}}
    Es preferencia: si no hay camas listas suficientes, se asigna lo que haya y se reporta el faltante;
    NUNCA se reduce la demanda de camas.
    """
    vecindad = vecindad or VECINDAD_BLOQUES
    # Camas disponibles por bloque, en orden físico (naves seguidas, luego lado/cama).
    disp: dict = {}
    for c in camas:
        disp.setdefault(c["bloque"], []).append(dict(c, _usada=False))
    for b in disp:
        disp[b].sort(key=lambda x: (str(x.get("nave", "")).zfill(3), str(x.get("lado", "")),
                                    str(x.get("cama", "")).zfill(4)))

    orden = _orden_bloques(camas, ref)
    pos_bloque = {b: i for i, b in enumerate(orden)}

    # (REGLA 6) PRE-CONSUMO de lo YA CLAVADO pendiente de sembrar: estas camas ya tienen dueño en su
    # bloque_destino REGISTRADO, así que se descuentan ANTES que cualquier programa, de las camas libres
    # (con fecha) de ese bloque, por orden de siembra. No se reasignan a otro bloque: si el bloque no
    # alcanza, se avisa. Así los programas nuevos arrancan en el siguiente bloque más antiguo.
    avisos_reserva: list = []
    camas_reservadas_bloque: dict = {}
    for rv in sorted(reservas or [], key=lambda r: (r.get("sie") or date.max, str(r.get("bloque")))):
        b = str(rv.get("bloque") or "")
        need = int(rv.get("camas") or 0)
        if not b or need <= 0:
            continue
        # (B4) las camas en baja no reciben material (ni reservas ni programas): se excluyen.
        libres = [x for x in disp.get(b, []) if (not x["_usada"]) and x.get("disponible") is not None
                  and x.get("baja_ini") is None]
        toma = min(need, len(libres))
        for x in libres[:toma]:
            x["_usada"] = True
        camas_reservadas_bloque[b] = camas_reservadas_bloque.get(b, 0) + toma
        if toma < need:
            avisos_reserva.append({"bloque": b, "faltan": int(need - toma),
                                   "sem_siembra": rv.get("sem_siembra")})

    # Fecha de DESOCUPACIÓN más antigua por bloque (para el motivo de cada fila): la fecha en que la cama
    # quedó/queda vacía (último corte o fin de cosecha), SIN los 3 d de preparación, no la "disponible".
    desocup_bloque: dict = {}
    for b, lst in disp.items():
        fechas = [x["desocupado"] for x in lst if x.get("desocupado") is not None]
        if not fechas:
            fechas = [x["disponible"] for x in lst if x.get("disponible") is not None]
        desocup_bloque[b] = min(fechas) if fechas else None

    def _cama_usable_con_baja(x, fecha_siembra):
        # (B4) Cama en baja: solo se resiembra si un ciclo COMPLETO termina ANTES del lunes de la baja.
        # Cubre los tres casos (ciclo vivo, vacía, fecha manual) y la baja pasada (nunca termina antes).
        bi = x.get("baja_ini")
        if bi is None:
            return True
        return (fecha_siembra + timedelta(days=CICLO_SIEMBRA_DIAS_DEF)) <= bi

    def _camas_listas(b, fecha_siembra):
        return [x for x in disp.get(b, []) if (not x["_usada"]) and x.get("disponible") is not None
                and x["disponible"] <= fecha_siembra and _cama_usable_con_baja(x, fecha_siembra)]

    asignaciones: dict = {}
    # Puntero del "bloque abierto": avanza solo cuando el actual se agota.
    for part in demanda:
        fs = part["fecha_siembra"]
        need = int(part["camas"] or 0)
        asg_bloques: dict = {}
        asg_naves: dict = {}
        faltan = 0
        if need <= 0:
            # Partida vacía (0 esquejes, p.ej. cancelada): no consume camas, pero se le fija un bloque
            # DETERMINISTA (el más antiguo de la cola) para que no quede al AUTO viejo, que baila entre
            # guardar/fijar (OBS 2). El bloque es cosmético porque no hay camas.
            b0 = orden[0] if orden else ""
            asignaciones[part["clave"]] = {"bloques": {}, "naves": {b0: []} if b0 else {},
                                           "bloque_principal": b0,
                                           "motivo": "sin camas requeridas (0 esquejes)", "camas_faltantes": 0}
            continue
        restante = need
        # 1) Preferir alojar la partida COMPLETA en el bloque MÁS ANTIGUO que tenga camas listas
        #    suficientes esa semana (así unas pocas camas sueltas no parten un programa).
        destino = next((b for b in orden if len(_camas_listas(b, fs)) >= need), None)
        if destino is not None:
            listas = _camas_listas(destino, fs)[:need]
            for x in listas:
                x["_usada"] = True
            asg_bloques[destino] = need
            asg_naves[destino] = sorted({str(x["nave"]) for x in listas}, key=lambda n: n.zfill(3))
            restante = 0
        else:
            # 2) No cabe entera en ningún bloque: repartir oldest-first (único caso de partición).
            for b in orden:
                if restante <= 0:
                    break
                listas = _camas_listas(b, fs)
                if not listas:
                    continue
                toma = min(restante, len(listas))
                for x in listas[:toma]:
                    x["_usada"] = True
                asg_bloques[b] = asg_bloques.get(b, 0) + toma
                asg_naves[b] = sorted({str(x["nave"]) for x in listas[:toma]}, key=lambda n: n.zfill(3))
                restante -= toma
        if restante > 0:
            faltan = restante  # preferencia: no se reduce la demanda; se reporta el faltante
        principal = max(asg_bloques, key=lambda b: asg_bloques[b]) if asg_bloques else ""
        if principal:
            f_des = desocup_bloque.get(principal)
            if f_des is None:
                motivo = f"Bloque {principal}: sin fecha de desocupación"
            elif f_des <= ref:
                motivo = f"Bloque {principal}: desocupado desde el {f_des.isoformat()}"
            else:
                motivo = f"Bloque {principal}: se desocupa hacia el {f_des.isoformat()}"
            if len(asg_bloques) > 1:
                motivo += f" (partida repartida en {len(asg_bloques)} bloques por capacidad)"
        else:
            motivo = "sin camas listas esta semana (preferencia; el programa no se reduce)"
        asignaciones[part["clave"]] = {
            "bloques": asg_bloques, "naves": asg_naves, "bloque_principal": principal,
            "motivo": motivo, "camas_faltantes": int(faltan),
        }

    resumen = {"orden_bloques": orden, "camas_totales": len(camas),
               "camas_con_fecha": sum(1 for c in camas if c.get("disponible") is not None),
               "camas_reservadas_clavado": camas_reservadas_bloque,
               "avisos_reserva": avisos_reserva}
    return {"asignaciones": asignaciones, "orden_bloques": orden, "resumen": resumen}


# --------------------------------------------------------------------------------------------------
# CAPA DE DATOS (BD): disponibilidad real por cama (solo lectura) + override manual. Cacheada.
# --------------------------------------------------------------------------------------------------
_CACHE_COLA: dict = {}


def override_disponibilidad_camas(db) -> dict:
    """Fechas de disponibilidad MANUAL por cama o nave (no van en datos reales). {(bloque, nave|None,
    cama_id|None): 'YYYY-MM-DD'}. Mandan hasta que haya un registro real posterior. Vacío si no hay.

    Caso del Bloque 07 (usuario): sus 8 camas están ocupadas hoy aunque la base no tenga dato; se libera
    hacia el 14-ene y se siembra desde el lun 18-ene. Esa fecha se carga aquí a mano, no en recepción.
    """
    try:
        from app.core.config_provider import get_config
        getter = getattr(get_config(db), "get_override_disponibilidad_camas", None)
        if callable(getter):
            return getter() or {}
    except Exception:
        pass
    return {}


def _ultimo_corte_por_cama(db) -> dict:
    """{(bloque, cama_id): date} del último corte en recepcion_diaria_cama (solo lectura)."""
    from sqlalchemy import text
    out: dict = {}
    try:
        rows = db.execute(text(
            "SELECT bloque, cama_id, MAX(fecha) AS f FROM recepcion_diaria_cama GROUP BY bloque, cama_id"
        )).fetchall()
    except Exception:
        rows = []
    for b, cid, f in rows:
        try:
            out[(str(b).strip().zfill(2), str(cid).strip())] = date.fromisoformat(str(f)[:10])
        except Exception:
            continue
    return out


def _fin_ciclo_por_cama(db) -> dict:
    """{(bloque, cama_id): date} de fin de ciclo + preparación de las siembras vivas (misma fórmula de la
    ocupación: fecha_siembra + dia_inicio + duración_corte + 3). Solo lectura."""
    from sqlalchemy.orm import joinedload
    from app.models.models import Siembra, EstadoSiembra
    try:
        from app.services.capacidad_finita_service import obtener_duracion_corte_real, DIAS_PREPARACION_CAMA as _PREP
    except Exception:
        obtener_duracion_corte_real = lambda v_dyn, var: int((getattr(var, "dias_ciclo", 88) or 88)) - int((getattr(var, "dia_inicio", 70) or 70))
        _PREP = DIAS_PREPARACION_CAMA
    out: dict = {}
    try:
        vivas = (db.query(Siembra).options(joinedload(Siembra.variedad), joinedload(Siembra.ubicacion))
                 .filter(Siembra.estado == EstadoSiembra.EN_PRODUCCION).all())
    except Exception:
        vivas = []
    for s in vivas:
        ubi = getattr(s, "ubicacion", None); var = getattr(s, "variedad", None)
        if not ubi or not s.fecha_siembra:
            continue
        b = str(ubi.bloque or "").strip().zfill(2)
        cnum = str(ubi.cama or "").replace(".0", "").strip()
        lado = str(ubi.lado or "").strip().upper()
        cid = f"{int(cnum):03d} {lado}" if cnum.isdigit() else f"{cnum} {lado}".strip()
        dia_ini = int((var.dia_inicio if (var and var.dia_inicio and var.dia_inicio > 0) else 70))
        dur = int(obtener_duracion_corte_real(None, var))
        fin = s.fecha_siembra + timedelta(days=dia_ini + dur + _PREP)
        prev = out.get((b, cid))
        out[(b, cid)] = max(prev, fin) if prev else fin
    return out


def _camas_bloque_07() -> list:
    """Bloque 07 sintético: 8 camas (1 nave, 4 camas x 2 lados). No está en el maestro comercial; se
    representa aquí para la cola. Sin dato de corte: su disponibilidad llega por override manual."""
    out = []
    for num in range(1, 5):
        cama = f"{num:03d}"
        for lado in ("A", "B"):
            out.append({"bloque": "07", "nave": "01", "lado": lado, "cama": cama,
                        "cama_id": f"{cama} {lado}"})
    return out


def construir_disponibilidad_camas(db, ref: Optional[date] = None) -> list:
    """Lista de camas físicas activas con su fecha de disponibilidad (desocupación + 3) y su motivo.

    Excluye activa=0 (naves banco). Con semana_baja: se mantiene mientras tenga ciclo vivo y NO se
    resiembra (se marca sin fecha -> no se ofrece). Override manual manda sobre la fecha calculada.
    """
    from app.services.ocupacion_service import obtener_maestro_camas_df
    ref = ref or date.today()
    ult_corte = _ultimo_corte_por_cama(db)
    fin_ciclo = _fin_ciclo_por_cama(db)
    override = override_disponibilidad_camas(db) or {}

    try:
        dfm = obtener_maestro_camas_df(db)
        maestro = dfm.to_dict("records") if dfm is not None and not dfm.empty else []
    except Exception:
        maestro = []
    # Maestro comercial (01-06) + Bloque 07 sintético.
    base = []
    for r in maestro:
        if int(r.get("Activa", 1)) != 1:
            continue  # activa=0: banco, excluida
        base.append({"bloque": str(r.get("Bloque")).strip().zfill(2), "nave": str(r.get("Nave")).strip(),
                     "lado": str(r.get("Lado")).strip().upper(), "cama": str(r.get("Cama")).strip(),
                     "cama_id": str(r.get("Cama_ID")).strip(), "semana_baja": str(r.get("Semana_Baja") or "").strip()})
    if not any(c["bloque"] == "07" for c in base):
        for c in _camas_bloque_07():
            base.append(dict(c, semana_baja=""))

    def _ov(c):
        for k in ((c["bloque"], c["nave"], c["cama_id"]), (c["bloque"], c["nave"], None), (c["bloque"], None, None)):
            if k in override:
                try:
                    return date.fromisoformat(str(override[k])[:10])
                except Exception:
                    return None
        return None

    camas = []
    for c in base:
        key = (c["bloque"], c["cama_id"])
        ov = _ov(c)
        # Con siembra viva: fin de ciclo. Sin ella: último corte + 3. Override manual manda.
        # `disponible` = lista para resembrar (desocupado + preparación). `desocupado` = el día en que la
        # cama queda VACÍA (último corte real, o fin de cosecha), SIN los 3 d de preparación: es la fecha
        # que se muestra en el motivo ("desocupado desde el ..." / "se desocupa hacia el ...").
        disp = None
        desocupado = None
        motivo = "sin dato de desocupación"
        if ov is not None:
            disp, desocupado, motivo = ov, ov, "disponibilidad manual"
        elif key in fin_ciclo:
            disp = fin_ciclo[key]
            desocupado = fin_ciclo[key] - timedelta(days=DIAS_PREPARACION_CAMA)
            motivo = "fin de ciclo de siembra viva"
        elif key in ult_corte:
            disp = ult_corte[key] + timedelta(days=DIAS_PREPARACION_CAMA)
            desocupado = ult_corte[key]
            motivo = f"último corte {ult_corte[key].isoformat()} + {DIAS_PREPARACION_CAMA} d"
        # (B4) Baja de la cama: lunes de la semana de baja. La cama solo puede resembrarse si un ciclo
        # NUEVO alcanza a terminar ANTES de esa fecha; de lo contrario no entra a la cola (tenga ciclo
        # vivo, esté vacía o tenga fecha manual). El filtro lo aplica asignar_cola con baja_ini.
        baja_ini = _lunes_semana(c.get("semana_baja"))
        if baja_ini is not None:
            motivo = f"baja {c['semana_baja']}: solo si el ciclo termina antes del {baja_ini.isoformat()}"
        camas.append({"bloque": c["bloque"], "nave": c["nave"], "lado": c["lado"], "cama": c["cama"],
                      "cama_id": c["cama_id"], "disponible": disp, "desocupado": desocupado,
                      "baja_ini": baja_ini, "semana_baja": c.get("semana_baja") or "", "motivo": motivo})
    return camas


def _firma_datos_camas(db) -> tuple:
    """Firma de los DATOS REALES que alimentan la cola (NO el plan): maestro + recepción + siembras vivas.
    Así guardar/fijar el plano NO cambia la cola (OBS 2: mismos bloques en GET/guardar/fijar)."""
    from sqlalchemy import text
    def _scalar(sql):
        try:
            return db.execute(text(sql)).scalar()
        except Exception:
            return None
    return (
        _scalar("SELECT COUNT(*) FROM maestro_camas_fisicas"),
        _scalar("SELECT COUNT(*) FROM recepcion_diaria_cama"),
        _scalar("SELECT MAX(fecha) FROM recepcion_diaria_cama"),
        _scalar("SELECT COUNT(*) FROM siembras"),
        _scalar("SELECT MAX(id) FROM siembras"),
    )


def construir_asignacion_bloques_horizonte(db, demanda: list, ref: Optional[date] = None,
                                           reservas: Optional[list] = None) -> dict:
    """Asignación de bloque para TODA la demanda del horizonte, calculada una vez y cacheada por la firma
    de los datos reales de camas (no del plan). `demanda` debe venir en orden cronológico de siembra.
    `reservas` (regla 6): camas ya comprometidas por lo clavado pendiente de sembrar, que se descuentan
    de su bloque_destino REGISTRADO antes de asignar los programas.
    """
    ref = ref or date.today()
    try:
        firma = _firma_datos_camas(db)
    except Exception:
        firma = None
    clave_dem = tuple((d["clave"], d["fecha_siembra"].isoformat(), int(d["camas"])) for d in demanda)
    clave_res = tuple(sorted((str(r.get("bloque")), int(r.get("camas") or 0),
                              (r.get("sie").isoformat() if r.get("sie") else ""))
                             for r in (reservas or [])))
    ckey = (firma, ref.isoformat(), clave_dem, clave_res)
    if firma is not None and ckey in _CACHE_COLA:
        return _CACHE_COLA[ckey]
    camas = construir_disponibilidad_camas(db, ref=ref)
    out = asignar_cola(camas, demanda, ref, reservas=reservas)
    if firma is not None:
        _CACHE_COLA.clear()
        _CACHE_COLA[ckey] = out
    return out


def limpiar_cache_cola() -> None:
    _CACHE_COLA.clear()
