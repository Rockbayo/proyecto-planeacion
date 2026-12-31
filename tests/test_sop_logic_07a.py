"""
SOP-LOGIC-07a: pruebas del libro de plan sin cubrir con fenología por variedad,
y del motor aplicar_nivelacion_autonoma_sop con el libro al mando.

Las semanas esperadas se calculan con la fenología de CADA variedad (round(dia_pico/7)),
NO con +11 fijo, para no enmascarar el bloqueante 1.
"""
import pytest

from app.services.enraizamiento.helpers import (
    construir_libro_plan_sin_cubrir,
    construir_fenologia_map,
    sumar_semanas_iso,
    modular_esquejes_cama_completa,
)
from app.services.enraizamiento.plano_service import aplicar_nivelacion_autonoma_sop


# Fenología distinta de 11: Nivea 9 sem (dia_pico 63), Parisa 13 (91), estándar 11 (77).
FEN = {
    "nivea": {"sc": 9, "aprov": 0.80},
    "parisa": {"sc": 13, "aprov": 0.80},
    "sherpa": {"sc": 10, "aprov": 0.80},
}


def _cos(siembra, sc):
    return str(sumar_semanas_iso(siembra, sc)).replace("S", "").split(".")[0].strip()


# ---------------- construir_fenologia_map ----------------

class _V:
    def __init__(self, dp, aprov):
        self.dia_pico = dp
        self.aprov_pp = aprov


def test_fenologia_map_usa_dia_pico_por_variedad():
    curvas = {"Nivea": {"dia_pico": 63, "aprov": 0.78}}
    vars_db = {"parisa": _V(91, 0.82), "nivea": _V(70, 0.70)}
    fm = construir_fenologia_map(curvas, vars_db)
    assert fm["nivea"]["sc"] == 9          # 63/7 = 9, curvas_dyn prioriza sobre db
    assert fm["nivea"]["aprov"] == pytest.approx(0.78)
    assert fm["parisa"]["sc"] == 13        # 91/7 = 13 desde db


# ---------------- construir_libro: fenología en ejecutado y pedido ----------------

def test_ejecutado_mapea_por_fenologia_no_por_11():
    # Nivea (sc=9): enraiz 202650 cerrada+cargada, siembra proyectada 202701 -> cosecha 202701+9.
    enraiz = "202650"; ss = "202701"
    cos9 = _cos(ss, 9)
    cos11 = _cos(ss, 11)
    assert cos9 != cos11
    plan = {("nivea", cos9): 8000 * 0.80, ("nivea", cos11): 8000 * 0.80}
    ejec = [{"semana_enraizamiento": enraiz, "semana_siembra_proyectada": ss,
             "variedad": "Nivea", "esquejes_reales": 8000}]
    libro, meta = construir_libro_plan_sin_cubrir(plan, ejec, [], FEN, "202653")
    assert libro[("nivea", cos9)] == pytest.approx(0.0)         # descuenta en la cosecha fenológica
    assert libro[("nivea", cos11)] == pytest.approx(8000 * 0.80)  # NO en la de +11


def test_pedido_futuro_mapea_por_fenologia():
    # Parisa (sc=13): pedido 202654 -> enraiz 202655? usa semanas ISO. Verifica cosecha = siembra+13.
    sp = "202655"
    enraiz = sumar_semanas_iso(sp, 1)
    siembra = sumar_semanas_iso(enraiz, 3)
    cos13 = _cos(siembra, 13)
    plan = {("parisa", cos13): 5000 * 0.80}
    pedidos = [{"semana_pedido": sp, "variedad": "Parisa", "esquejes": 5000}]
    libro, meta = construir_libro_plan_sin_cubrir(plan, [], pedidos, FEN, "202653")
    assert libro[("parisa", cos13)] == pytest.approx(0.0)


def test_semana_cargada_real_cero_no_es_supuesto():
    enraiz = "202650"; ss = "202701"
    cos = _cos(ss, 10)
    plan = {("sherpa", cos): 10000 * 0.80}
    ejec = [
        {"semana_enraizamiento": enraiz, "semana_siembra_proyectada": ss,
         "variedad": "Otra", "esquejes_reales": 5000},   # hace la semana "cargada"
        {"semana_enraizamiento": enraiz, "semana_siembra_proyectada": ss,
         "variedad": "Sherpa", "esquejes_reales": 0},     # real 0 en semana cargada = 0 real
    ]
    libro, meta = construir_libro_plan_sin_cubrir(plan, ejec, [], FEN, "202653")
    assert libro[("sherpa", cos)] == pytest.approx(10000 * 0.80)  # no se descuenta


def test_programa_supuesto_descuenta_del_plan():
    cos = "202710"
    plan = {("sherpa", cos): 10000 * 0.80}
    sup = {("sherpa", cos): 6000 * 0.80}
    libro, meta = construir_libro_plan_sin_cubrir(plan, [], [], FEN, "202653", programa_supuesto=sup)
    assert libro[("sherpa", cos)] == pytest.approx((10000 - 6000) * 0.80)


# ---------------- aplicar_nivelacion_autonoma_sop con libro ----------------

def _lote(variedad, cos, siembra, enraiz, esq, aprov=0.80, cap=5200):
    return {
        "Variedad": variedad, "Semana_Cosecha": cos, "Semana_Siembra": siembra,
        "Semana_Enraizamiento": enraiz, "Esquejes": esq, "Tallos_Esperados": int(round(esq * aprov)),
        "Aprov_PP": aprov, "Capacidad_Cama_Bloque": cap,
    }


def _por_var(out, variedad):
    return [l for l in out if l.get("Variedad") == variedad]


def test_sube_por_encima_del_pedido_con_inventario_cargado():
    # Pedido 5.200; material 33.600 (6 camas) y plan sin cubrir grande -> sube a 6 camas.
    lote = _lote("Ringer", "202714", "202703", "202700", 5200)
    libro = {("ringer", "202714"): 27000.0}
    out, _ = aplicar_nivelacion_autonoma_sop(
        [lote], {("ringer", "202714"): 30000}, {}, libro_plan=dict(libro),
        material_disp_map={"ringer": 33600}, camas_libres_map={"202703": 999}, inventario_cargado=True,
    )
    subs = _por_var(out, "Ringer")
    tot = sum(s["Esquejes"] for s in subs)
    assert tot == 31200                           # 6 camas por material (33.600 + tol 500)
    assert all(s["Esquejes"] % 5200 == 0 for s in subs)


def test_sin_inventario_no_sube_por_encima_del_pedido():
    lote = _lote("Ringer", "202714", "202703", "202700", 5200)
    libro = {("ringer", "202714"): 27000.0}
    out, _ = aplicar_nivelacion_autonoma_sop(
        [lote], {("ringer", "202714"): 30000}, {}, libro_plan=dict(libro),
        material_disp_map=None, camas_libres_map={"202703": 999}, inventario_cargado=False,
    )
    tot = sum(s["Esquejes"] for s in _por_var(out, "Ringer"))
    assert tot <= 5200                            # sin inventario no crece por encima del pedido


def test_reparto_en_sublotes_cubre_c_y_c_mas_1():
    # Necesidad en c y c+1 -> dos sublotes con cosechas/siembras distintas (no cae a 0).
    lote = _lote("Nivea", "202712", "202703", "202700", 20800)
    c = "202712"; c1 = sumar_semanas_iso(c, 1)
    libro = {("nivea", c): 8000.0, ("nivea", c1): 8000.0}
    out, _ = aplicar_nivelacion_autonoma_sop(
        [lote], {("nivea", c): 10000, ("nivea", c1): 10000}, {}, libro_plan=dict(libro),
        material_disp_map={"nivea": 20800}, camas_libres_map={"202702": 99, "202703": 99, "202704": 99},
        inventario_cargado=True,
    )
    subs = _por_var(out, "Nivea")
    cosechas = {s["Semana_Cosecha"] for s in subs}
    assert sum(s["Esquejes"] for s in subs) > 0
    assert len(cosechas) >= 2                     # se repartió en al menos dos cosechas


def test_sin_plan_en_ventana_cancela_con_cancelados_positivos():
    # BLOQUEANTE 5: Esquejes_Cancelados_SOP se guarda ANTES de poner Esquejes en 0.
    lote = _lote("Lovato", "202714", "202703", "202700", 5200)
    libro = {("otra", "202714"): 10000.0}        # libro activo, pero sin plan para Lovato
    out, _ = aplicar_nivelacion_autonoma_sop(
        [lote], {}, {}, libro_plan=dict(libro), inventario_cargado=False,
    )
    can = _por_var(out, "Lovato")[0]
    assert can["Es_Cancelado_SOP"] is True
    assert can["Esquejes_Cancelados_SOP"] == 5200
    assert can["Tallos_Esperados"] == 0
    assert "Sin plan" in can["Decision_SOP"]


def test_sin_libro_no_cancela_por_plan_sin_cubrir():
    # libro_plan=None -> motor clásico (techo), no la lógica del libro.
    lote = _lote("Sherpa", "202713", "202703", "202700", 5200)
    out, _ = aplicar_nivelacion_autonoma_sop([lote], {}, {}, libro_plan=None)
    assert "Sin plan de producción" not in str(out[0].get("Decision_SOP", ""))


# ---------------- B4: pool de camas BLOQUEANTE y revisión (no cancelación silenciosa) ----------------

def test_camas_limitan_asignacion_bloqueante():
    # Material para 6 camas, pero solo 2 camas libres netas en la semana de siembra ->
    # se asignan como máximo 2 camas (no 6), con aviso de freno por camas.
    lote = _lote("Ringer", "202714", "202703", "202700", 5200)
    libro = {("ringer", "202714"): 27000.0}
    out, _ = aplicar_nivelacion_autonoma_sop(
        [lote], {("ringer", "202714"): 30000}, {}, libro_plan=dict(libro),
        material_disp_map={"ringer": 33600}, camas_libres_map={"202703": 2}, inventario_cargado=True,
    )
    subs = [s for s in _por_var(out, "Ringer") if not s.get("Es_Cancelado_SOP")]
    tot = sum(s["Esquejes"] for s in subs)
    assert tot == 2 * 5200                         # limitado a 2 camas libres, no a 6 de material
    assert any(s.get("Freno_Camas_SOP") for s in subs)


def test_sin_cama_libre_va_a_revision_no_cancela():
    # Hay plan y material, pero 0 camas libres en toda la ventana -> REVISIÓN, no cancelación.
    lote = _lote("Ringer", "202714", "202703", "202700", 5200)
    libro = {("ringer", "202714"): 27000.0}
    out, res = aplicar_nivelacion_autonoma_sop(
        [lote], {("ringer", "202714"): 30000}, {}, libro_plan=dict(libro),
        material_disp_map={"ringer": 33600},
        camas_libres_map={"202702": 0, "202703": 0, "202704": 0}, inventario_cargado=True,
    )
    r = _por_var(out, "Ringer")[0]
    assert r.get("Es_Cancelado_SOP") is False
    assert r.get("Requiere_Revision_Camas_SOP") is True
    assert "Revisión" in r.get("Decision_SOP", "")
    assert res.get("lotes_revision_camas_sop", 0) >= 1
    # #2: 0 en el programa (Esquejes/Tallos), cantidad pendiente en campo aparte.
    assert int(r.get("Esquejes", -1)) == 0
    assert int(r.get("Tallos_Esperados", -1)) == 0
    assert int(r.get("Esquejes_Pendiente_Cama_SOP", 0)) == 5200


# ---------------- #1: sincronización de ejecución por (variedad, siembra), no por total ----------------

def test_sincronizar_ejecucion_por_variedad_y_siembra():
    # Una variedad con 3 partidas en distintas siembras: cada fila de ejecución debe tomar su
    # propia cantidad, no la de la última partida repartida a todas (bug plano_esq_map por variedad).
    import pandas as pd
    import api.routers.enraizamiento_router as R
    det = pd.DataFrame([
        {"Variedad": "Botani", "Semana_Siembra": "202703", "Dia_Programado": "Lunes",
         "Bloque_Destino": "Bloque 01", "Esquejes": 15600},
        {"Variedad": "Botani", "Semana_Siembra": "202704", "Dia_Programado": "Lunes",
         "Bloque_Destino": "Bloque 01", "Esquejes": 15600},
        {"Variedad": "Botani", "Semana_Siembra": "202702", "Dia_Programado": "Lunes",
         "Bloque_Destino": "Bloque 01", "Esquejes": 15600},
    ])
    plano = {"df_plano_detallado": det}
    df_ej = pd.DataFrame([
        {"Variedad": "Botani", "Semana_Siembra_Proyectada": "202703", "Dia_Clavado": "Lunes",
         "Bloque_Destino": "Bloque 01", "Esquejes_Programados": 0},
        {"Variedad": "Botani", "Semana_Siembra_Proyectada": "202704", "Dia_Clavado": "Lunes",
         "Bloque_Destino": "Bloque 01", "Esquejes_Programados": 0},
        {"Variedad": "Botani", "Semana_Siembra_Proyectada": "202702", "Dia_Clavado": "Lunes",
         "Bloque_Destino": "Bloque 01", "Esquejes_Programados": 0},
    ])
    out = R._sincronizar_ejecucion_desde_plano(df_ej.copy(), plano, 5200)
    por_sie = {str(r["Semana_Siembra_Proyectada"]): int(r["Esquejes_Programados"]) for _, r in out.iterrows()}
    assert por_sie == {"202703": 15600, "202704": 15600, "202702": 15600}
    assert int(out["Esquejes_Programados"].sum()) == 46800


# ---------------- Punto 3 (2do pase): tramo del ciclo, flag NaN-safe, exclusión por enraiz ----------------

def test_flag_true_es_seguro_ante_nan():
    import math as _m
    from app.services.enraizamiento.plano_service import _flag_true
    assert _flag_true(float("nan")) is False
    assert _flag_true(None) is False
    assert _flag_true(True) is True
    assert _flag_true("true") is True
    assert _flag_true(0) is False


def test_tramo_bloquea_por_semana_lejana_del_ciclo():
    # Hay cama en la semana de siembra, pero una semana posterior del ciclo tiene 0 ->
    # la partida se limita por el MÍNIMO del tramo (no solo por la siembra).
    from app.services.enraizamiento.plano_service import _tramo_ciclo
    lote = _lote("Ringer", "202714", "202703", "202700", 5200)
    libro = {("ringer", "202714"): 27000.0}
    # siembra 202703 con 6 camas, pero 202710 (dentro del ciclo) con 0
    cl = {w: 6 for w in _tramo_ciclo("202703", "202714")}
    cl["202710"] = 0
    out, _ = aplicar_nivelacion_autonoma_sop(
        [lote], {("ringer", "202714"): 30000}, {}, libro_plan=dict(libro),
        material_disp_map={"ringer": 33600}, camas_libres_map=cl, inventario_cargado=True,
    )
    subs = [s for s in _por_var(out, "Ringer") if not s.get("Es_Cancelado_SOP")
            and not s.get("Requiere_Revision_Camas_SOP")]
    assert sum(s["Esquejes"] for s in subs) == 0  # una semana del ciclo en 0 bloquea todo el tramo
    rev = [s for s in _por_var(out, "Ringer") if s.get("Requiere_Revision_Camas_SOP")]
    assert len(rev) == 1


def test_tramo_descuenta_todas_las_semanas_del_ciclo():
    # Al asignar, se descuentan camas en TODAS las semanas del ciclo, no solo en la siembra.
    from app.services.enraizamiento.plano_service import _tramo_ciclo
    tramo = _tramo_ciclo("202703", "202706")
    assert tramo[0] == "202703" and "202706" in tramo
    assert "202708" in tramo  # cola de corte (cosecha + 2)
    assert len(tramo) >= 6


# ---------------- Punto 3 (4to pase): footprint por semanas_ocupadas_por_ciclo ----------------

def test_footprint_usa_ciclo_map_semanas_ocupadas():
    # Con ciclo_map, la huella se calcula con semanas_ocupadas_por_ciclo (dia_inicio+dur+3 prep).
    # Una semana lejana del ciclo con 0 libres bloquea aunque la siembra tenga cama.
    from app.services.capacidad_finita_service import semanas_ocupadas_por_ciclo
    from datetime import date
    dt_s = date.fromisocalendar(2027, 3, 1)   # siembra 202703
    ciclo = semanas_ocupadas_por_ciclo(dt_s, 70, 10, 3)  # ~ (70+10+3)/7 ≈ 12 semanas
    assert ciclo[0] == "202703"
    assert len(ciclo) >= 11
    lote = _lote("Ringer", "202714", "202703", "202700", 5200)
    libro = {("ringer", "202714"): 27000.0}
    cl = {w: 6 for w in ciclo}
    cl[ciclo[8]] = 0  # una semana avanzada del ciclo sin cama
    out, _ = aplicar_nivelacion_autonoma_sop(
        [lote], {("ringer", "202714"): 30000}, {}, libro_plan=dict(libro),
        material_disp_map={"ringer": 33600}, camas_libres_map=cl, inventario_cargado=True,
        ciclo_map={"ringer": (70, 10, "Daisy")},
    )
    subs = [s for s in _por_var(out, "Ringer")
            if not s.get("Es_Cancelado_SOP") and not s.get("Requiere_Revision_Camas_SOP")]
    assert sum(s["Esquejes"] for s in subs) == 0  # bloqueado por la semana lejana del ciclo


def test_corte_vivas_comparacion_cronologica_texto():
    # 'YYYYWW' por texto ordena cronológicamente también en el cruce de año: una siembra de S202701
    # es posterior al corte S202652 (la del adelanto no "desaparece" por el salto de año).
    assert "202701" > "202652"
    assert "202653" > "202652"
    assert not ("202652" > "202652")   # ya cargada en vivas -> deja de contar aparte (no duplica)


def _lote_freno(variedad, cos, siembra, enraiz, pedido, aprov=0.80, cap=5200):
    # Lote frenado por Cancelación Inminente: quedó en 0 pero conserva el pedido original.
    return {
        "Variedad": variedad, "Semana_Cosecha": cos, "Semana_Siembra": siembra,
        "Semana_Enraizamiento": enraiz, "Esquejes": 0, "Tallos_Esperados": 0,
        "Aprov_PP": aprov, "Capacidad_Cama_Bloque": cap,
        "Es_Cancelado_SOP": True, "Esquejes_Originales": pedido,
        "Esquejes_Cancelados_SOP": pedido,
        "Decision_SOP": "🛑 Freno S&OP: Cancelación Inminente",
    }


def test_freno_vacio_programa_plan_sin_cubrir_y_deja_excedente():
    # SOP-LOGIC-07a (hallazgo Freno): el freno dejó el pedido 20.800 en 0, pero el plan de la cosecha
    # pide 7.720 tll sin cubrir -> se programan 10.400 (2 camas) y el resto (10.400) queda como
    # EXCEDENTE cancelado, no cancelación total. Sin plan en c±1 (no hay fast-track que absorba el resto).
    lote = _lote_freno("Spartak", "202717", "202707", "202704", 20800)
    libro = {("spartak", "202717"): 7720.0}   # solo plan sin cubrir en la cosecha, nada en c±1
    out, _ = aplicar_nivelacion_autonoma_sop(
        [lote], {("spartak", "202717"): 7720}, {}, libro_plan=dict(libro),
        material_disp_map=None, camas_libres_map={w: 99 for w in (
            "202706", "202707", "202708", "202717", "202718", "202719")},
        inventario_cargado=False,
    )
    spk = _por_var(out, "Spartak")
    prog = [s for s in spk if not s.get("Es_Cancelado_SOP")]
    exc = [s for s in spk if s.get("Es_Cancelado_SOP")]
    assert sum(s["Esquejes"] for s in prog) == 10400          # lo que pedía el plan, en camas completas
    assert all(s["Esquejes"] % 5200 == 0 for s in prog)
    assert len(exc) == 1 and exc[0]["Esquejes"] == 0
    assert exc[0]["Esquejes_Cancelados_SOP"] == 10400         # excedente = pedido - programado
    assert "Freno" in exc[0]["Decision_SOP"]


def test_freno_vacio_con_inventario_sin_stock_no_programa():
    # Con inventario cargado y sin stock, el freno que vuelve por pedido NO programa material inexistente.
    lote = _lote_freno("Spartak", "202717", "202707", "202704", 20800)
    libro = {("spartak", "202717"): 20000.0}
    out, _ = aplicar_nivelacion_autonoma_sop(
        [lote], {("spartak", "202717"): 20000}, {}, libro_plan=dict(libro),
        material_disp_map={"spartak": 0}, camas_libres_map={w: 99 for w in (
            "202706", "202707", "202708", "202717", "202718", "202719")},
        inventario_cargado=True,
    )
    prog = [s for s in _por_var(out, "Spartak") if not s.get("Es_Cancelado_SOP")]
    assert sum(s["Esquejes"] for s in prog) == 0


def test_freno_vacio_con_inventario_una_cama_de_stock():
    # Con stock de una cama (5.200), el freno programa a lo sumo esa cama aunque el plan pida más.
    lote = _lote_freno("Spartak", "202717", "202707", "202704", 20800)
    libro = {("spartak", "202717"): 20000.0}
    out, _ = aplicar_nivelacion_autonoma_sop(
        [lote], {("spartak", "202717"): 20000}, {}, libro_plan=dict(libro),
        material_disp_map={"spartak": 5200}, camas_libres_map={w: 99 for w in (
            "202706", "202707", "202708", "202717", "202718", "202719")},
        inventario_cargado=True,
    )
    prog = [s for s in _por_var(out, "Spartak") if not s.get("Es_Cancelado_SOP")]
    assert sum(s["Esquejes"] for s in prog) == 5200


def test_freno_vacio_sin_plan_no_revive():
    # "No revivir lotes sin plan en la ventana": el freno sin plan por cubrir se respeta tal cual.
    lote = _lote_freno("Spartak", "202717", "202707", "202704", 20800)
    libro = {("otra", "202717"): 10000.0}      # libro activo pero sin plan para Spartak
    out, _ = aplicar_nivelacion_autonoma_sop(
        [lote], {}, {}, libro_plan=dict(libro),
        camas_libres_map={w: 99 for w in ("202706", "202707", "202708")}, inventario_cargado=False,
    )
    spk = _por_var(out, "Spartak")
    assert len(spk) == 1
    assert spk[0]["Esquejes"] == 0
    assert spk[0]["Es_Cancelado_SOP"] is True
    assert "Freno" in spk[0]["Decision_SOP"]   # no se relabela a "Sin plan", se mantiene el freno
