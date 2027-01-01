"""
SOP-LOGIC-07b (Parte 1): frío (4..14 d) y banco (18..25 d) por días exactos; el clavado es cualquier
día operativo (lun-sáb), no el jueves (que es la LLEGADA). Fechas de los casos de la auditoría; la
fecha de referencia ("hoy") se inyecta para que sean reproducibles.
"""
from datetime import date

from app.services.enraizamiento import frio_banco as fb

REF = date(2026, 12, 1)  # referencia temprana: nada de enero es fecha pasada


def test_jueves_llegada_y_lunes_siembra():
    assert fb.jueves_llegada_normal("S202653") == date(2026, 12, 24)  # jueves de S202652
    assert fb.jueves_llegada_normal("S202701") == date(2026, 12, 31)  # jueves de S202653
    assert fb.lunes_de_semana("S202705") == date(2027, 2, 1)
    assert fb.lunes_de_semana("S202704") == date(2027, 1, 25)


def test_clavado_lunes_28dic_frio_4_banco_segun_siembra():
    # Caso auditoría: pedido S202653, clavado lun 28-dic = 4 de frío.
    j = fb.jueves_llegada_normal("S202653")
    assert fb.dias_frio(j, date(2026, 12, 28)) == 4
    # siembra lun 18-ene = 21 (viable), vie 15-ene = 18 (viable), lun 11-ene = 14 (no viable)
    assert fb.evaluar_siembra(j, date(2027, 1, 18), REF, clavado_fijo=date(2026, 12, 28))["dias_banco"] == 21
    assert fb.evaluar_siembra(j, date(2027, 1, 18), REF, clavado_fijo=date(2026, 12, 28))["viable"] is True
    assert fb.evaluar_siembra(j, date(2027, 1, 15), REF, clavado_fijo=date(2026, 12, 28))["dias_banco"] == 18
    assert fb.evaluar_siembra(j, date(2027, 1, 15), REF, clavado_fijo=date(2026, 12, 28))["viable"] is True
    r_no = fb.evaluar_siembra(j, date(2027, 1, 11), REF, clavado_fijo=date(2026, 12, 28))
    assert r_no["dias_banco"] == 14 and r_no["viable"] is False


def test_clavado_lunes_4ene_frio_11_banco_21():
    j = fb.jueves_llegada_normal("S202653")
    assert fb.dias_frio(j, date(2027, 1, 4)) == 11
    r = fb.evaluar_siembra(j, date(2027, 1, 25), REF, clavado_fijo=date(2027, 1, 4))
    assert r["viable"] is True and r["dias_banco"] == 21


def test_no_propone_frio_0_mismo_jueves():
    # El clavado más temprano propuesto es el lunes siguiente (frío 4), nunca el jueves de llegada.
    j = fb.jueves_llegada_normal("S202653")
    cands = fb.clavados_candidatos(j, REF)
    assert j not in cands
    assert min(fb.dias_frio(j, c) for c in cands) == 4
    assert all(4 <= fb.dias_frio(j, c) <= 14 for c in cands)
    assert all(c.isoweekday() <= 6 for c in cands)  # ninguno en domingo


def test_propuesta_auto_banco_cercano_a_21():
    # Sin nivelado, propone banco más cercano a 21. Pedido S202653, siembra 25-ene -> clavado 4-ene (21).
    j = fb.jueves_llegada_normal("S202653")
    r = fb.evaluar_siembra(j, date(2027, 1, 25), REF)
    assert r["viable"] is True and r["dias_banco"] == 21 and r["dias_frio"] == 11
    assert r["clavado"] == date(2027, 1, 4)


def test_siembra_demasiado_lejos_no_viable():
    # Pedido S202653 (llega 24-dic): siembra 8-feb -> aun con 14 de frío el banco sería 32 (>25).
    j = fb.jueves_llegada_normal("S202653")
    r = fb.evaluar_siembra(j, date(2027, 2, 8), REF)
    assert r["viable"] is False and "32" in r["motivo"]


def test_ya_clavado_solo_mueve_siembra():
    # Karlo ya clavado jue 31-dic: siembra 25-ene viable (25); 1-feb no (32).
    j = fb.jueves_llegada_normal("S202701")
    assert fb.evaluar_siembra(j, date(2027, 1, 25), REF, clavado_fijo=date(2026, 12, 31))["dias_banco"] == 25
    assert fb.evaluar_siembra(j, date(2027, 1, 25), REF, clavado_fijo=date(2026, 12, 31))["viable"] is True
    assert fb.evaluar_siembra(j, date(2027, 2, 1), REF, clavado_fijo=date(2026, 12, 31))["viable"] is False


def test_fecha_pasada_contra_referencia_inyectada():
    j = fb.jueves_llegada_normal("S202653")
    # Con referencia posterior a todos los clavados candidatos, no hay viables.
    r = fb.evaluar_siembra(j, date(2027, 1, 25), date(2027, 3, 1))
    assert r["viable"] is False


# --- Ocupación diaria de banco -------------------------------------------------
from app.services.enraizamiento import ocupacion_banco as ob


def test_ocupacion_intervalo_abierto_en_siembra():
    # Clava lun 4-ene, siembra lun 25-ene: ocupa [4-ene, 25-ene) = 21 días, NO el 25.
    p = {"esquejes": 5200, "clavado": date(2027, 1, 4), "siembra": date(2027, 1, 25)}
    ocup = ob.ocupacion_diaria([p])
    assert len(ocup) == 21
    assert ocup[date(2027, 1, 4)] == 5200
    assert ocup[date(2027, 1, 24)] == 5200
    assert date(2027, 1, 25) not in ocup  # el día de siembra ya no ocupa banco


def test_ocupacion_suma_partidas_solapadas():
    p1 = {"esquejes": 1000, "clavado": date(2027, 1, 4), "siembra": date(2027, 1, 25)}
    p2 = {"esquejes": 300, "clavado": date(2027, 1, 10), "siembra": date(2027, 1, 20)}
    ocup = ob.ocupacion_diaria([p1, p2])
    assert ocup[date(2027, 1, 9)] == 1000          # solo p1
    assert ocup[date(2027, 1, 10)] == 1300         # p1 + p2
    assert ocup[date(2027, 1, 20)] == 1000         # p2 ya salió


def test_banco_fijo_comparacion_normal_adelanta_pospone():
    # 3 semanas de desfase = 21 (normal); 2 = 14 (adelantada); 4 = 28 (pospuesta).
    assert ob.banco_fijo_dias("S202653", "S202703") == 21  # S202653 -> +3 semanas
    assert ob.banco_fijo_dias("S202653", "S202702") == 14
    assert ob.banco_fijo_dias("S202653", "S202704") == 28


def test_partida_comparacion_siembra_mismo_dia_semana():
    p = ob.partida_comparacion("S202653", "S202703", "Miércoles", 5200)
    assert p["clavado"].isoweekday() == 3 and p["siembra"].isoweekday() == 3
    assert (p["siembra"] - p["clavado"]).days == 21


def test_pico_por_semana_y_carga_maxima():
    p1 = {"esquejes": 100, "clavado": date(2027, 1, 4), "siembra": date(2027, 1, 11)}
    p2 = {"esquejes": 500, "clavado": date(2027, 1, 6), "siembra": date(2027, 1, 8)}
    ocup = ob.ocupacion_diaria([p1, p2])
    picos = ob.pico_por_semana(ocup)
    # Semana del 4-10 ene 2027 = S202701; pico = 100+500 = 600 el 6 ó 7
    assert picos["S202701"][1] == 600
    f, e = ob.carga_maxima_diaria(ocup)
    assert e == 600


# --- Nivelado suave de banco + capacidad por vigencia --------------------------
from app.services.enraizamiento import nivelado_banco as nb


def test_capacidad_vigente_tramo_y_adicional():
    sched = [
        {"desde": "S202601", "normal": 1_493_000, "maximo": 1_560_000, "adicional": 0},
        {"desde": "S202706", "normal": 1_493_000, "maximo": 1_560_000, "adicional": 100_000},
    ]
    assert nb.capacidad_vigente(sched, "S202705")["normal"] == 1_493_000
    c = nb.capacidad_vigente(sched, "S202710")
    assert c["normal"] == 1_593_000 and c["maximo"] == 1_660_000  # suma el adicional
    assert nb.capacidad_vigente(None, "S202705") is None  # sin capacidad configurada


def test_clasificar_dia_verde_amarillo_rojo():
    cap = {"normal": 1_493_000, "maximo": 1_560_000}
    assert nb.clasificar_dia(1_400_000, cap) == nb.VERDE
    assert nb.clasificar_dia(1_520_000, cap) == nb.AMARILLO
    assert nb.clasificar_dia(1_600_000, cap) == nb.ROJO
    assert nb.clasificar_dia(9_000_000, None) == nb.VERDE  # sin capacidad no hay aviso


def test_contraejemplo_auditoria_clavado_semana_siguiente():
    # Auditoría: pedido S202703 (llega jue 14-ene). Clavar mar 26-ene (12 de frío) y sembrar sáb 13-feb
    # (18 de banco) es VIABLE, conserva la semana de siembra (S202706) y el 23-ene NO está en banco.
    j = fb.jueves_llegada_normal("S202703")
    assert j == date(2027, 1, 14)
    r = fb.evaluar_siembra(j, date(2027, 2, 13), date(2026, 12, 1), clavado_fijo=date(2027, 1, 26))
    assert r["viable"] is True and r["dias_frio"] == 12 and r["dias_banco"] == 18
    assert not (date(2027, 1, 26) <= date(2027, 1, 23) < date(2027, 2, 13))  # 23-ene fuera del banco


def test_nivelar_elige_par_que_reparte_el_banco():
    # Base cubre [10,22); A puede quedarse ahí o irse a un par que no solapa a la base. El constructivo la
    # pone donde deja el menor pico de banco → la aleja en UN solo tramo; el pico queda en 104.000.
    base = {"esquejes": 104_000, "pares": [(date(2027, 1, 10), date(2027, 1, 22))]}   # 20 camas
    a = {"esquejes": 52_000,                                                           # 10 camas
         "pares": [(date(2027, 1, 10), date(2027, 1, 22)),     # solapa la base
                   (date(2027, 1, 25), date(2027, 2, 12))]}    # fuera del pico
    r = nb.nivelar_clavado([base, a], tope_clavado_dia=200_000)
    assert r["carga_maxima"][1] == 104_000     # no se solapan: pico 104k
    assert r["asignaciones"][1] == [(date(2027, 1, 25), date(2027, 2, 12), 52_000)]  # un tramo que reparte
    assert r["max_clavado_dia"] == 104_000
    assert r["max_siembra_dia"] == 104_000


def test_partir_en_camas_cuando_el_tope_obliga():
    # 3 camas (15.600) y tope de 1 cama/día: se reparten en 3 tramos de 5.200 en pares disjuntos.
    p = {"esquejes": 15_600, "pares": [(date(2027, 1, 4), date(2027, 1, 25)),
                                       (date(2027, 2, 1), date(2027, 2, 22)),
                                       (date(2027, 3, 1), date(2027, 3, 22))]}
    r = nb.nivelar_clavado([p], tope_clavado_dia=5_200, tope_siembra_dia=5_200)
    assert len(r["asignaciones"][0]) == 3                 # tres tramos
    assert all(esq == 5_200 for _, _, esq in r["asignaciones"][0])
    assert r["max_clavado_dia"] == 5_200 and r["max_siembra_dia"] == 5_200
    assert sum(esq for _, _, esq in r["asignaciones"][0]) == 15_600  # la suma no cambia


def test_no_parte_si_cabe_en_un_par():
    # 3 camas con tope holgado → un solo tramo (pocos tramos).
    p = {"esquejes": 15_600, "pares": [(date(2027, 1, 4), date(2027, 1, 25)),
                                       (date(2027, 2, 1), date(2027, 2, 22))]}
    r = nb.nivelar_clavado([p], tope_clavado_dia=100_000)
    assert len(r["asignaciones"][0]) == 1


def test_partible_false_un_solo_tramo():
    # Ya clavado (no partible): un solo tramo aunque supere el tope.
    p = {"esquejes": 15_600, "partible": False, "pares": [(date(2027, 1, 4), date(2027, 1, 25))]}
    r = nb.nivelar_clavado([p], tope_clavado_dia=5_200)
    assert r["asignaciones"][0] == [(date(2027, 1, 4), date(2027, 1, 25), 15_600)]


def test_seed_ocupacion_comprometida_suma_y_avisa():
    # Ocupación ya comprometida de 1.490.000 el 20-ene; una partida de 52.000 la empuja a amarillo.
    seed = {date(2027, 1, 20): 1_490_000}
    cap = [{"desde": "S202601", "normal": 1_493_000, "maximo": 1_560_000, "adicional": 0}]
    p = {"esquejes": 52_000, "pares": [(date(2027, 1, 15), date(2027, 2, 5))]}  # cubre el 20-ene
    r = nb.nivelar_clavado([p], cap_schedule=cap, seed_occ=seed)
    assert r["carga_maxima"][1] == 1_542_000                      # 1.490.000 + 52.000
    assert any(av["nivel"] == nb.AMARILLO and av["fecha"] == date(2027, 1, 20) for av in r["avisos"])


def test_carga_clavado_y_siembra_por_dia():
    asign = [[(date(2027, 1, 10), date(2027, 1, 31), 60_000)],
             [(date(2027, 1, 10), date(2027, 2, 1), 40_000)]]
    clav, siem = nb.cargas_clavado_siembra(asign)
    assert clav[date(2027, 1, 10)] == 100_000           # ambos clavan el 10-ene
    assert siem[date(2027, 1, 31)] == 60_000 and siem[date(2027, 2, 1)] == 40_000


def test_nivelado_determinista_mismos_datos():
    # Mismos datos -> mismo resultado (requisito de estabilidad).
    parts = [
        {"esquejes": 52_000, "pares": [(date(2027, 1, 4), date(2027, 1, 25)),
                                       (date(2027, 1, 11), date(2027, 2, 1))]},
        {"esquejes": 26_000, "pares": [(date(2027, 1, 5), date(2027, 1, 26)),
                                       (date(2027, 1, 12), date(2027, 2, 2))]},
        {"esquejes": 15_600, "pares": [(date(2027, 1, 6), date(2027, 1, 27))]},
    ]
    r1 = nb.nivelar_clavado([dict(p) for p in parts], tope_clavado_dia=20_000)
    r2 = nb.nivelar_clavado([dict(p) for p in parts], tope_clavado_dia=20_000)
    assert r1["asignaciones"] == r2["asignaciones"]
    assert r1["carga_maxima"] == r2["carga_maxima"]


def test_prioridad_tope_respeta_el_tope_si_hay_solucion():
    # 2 camas que caben en 2 días disjuntos de 1 cama cada uno; con prioridad=tope ningún día supera el tope.
    p = {"esquejes": 10_400, "pares": [(date(2027, 1, 4), date(2027, 1, 25)),
                                       (date(2027, 2, 1), date(2027, 2, 22))]}
    r = nb.nivelar_clavado([p], tope_clavado_dia=5_200, tope_siembra_dia=5_200, prioridad="tope")
    assert r["max_clavado_dia"] <= 5_200 and r["max_siembra_dia"] <= 5_200


def test_clavados_candidatos_excluye_festivos():
    # Festivo en un día que sería candidato de clavado: no debe aparecer.
    j = fb.jueves_llegada_normal("S202701")   # jueves de llegada
    sin_fest = fb.clavados_candidatos(j, date(2026, 12, 1))
    # tomar un candidato y marcarlo festivo
    objetivo = sin_fest[len(sin_fest) // 2]
    con_fest = fb.clavados_candidatos(j, date(2026, 12, 1), festivos={objetivo.isoformat()})
    assert objetivo in sin_fest and objetivo not in con_fest


# ---------------------------------------------------------------------------------------------------
# INTEGRACIÓN (c): nivelado del HORIZONTE y expansión del plano en tramos (núcleo puro, sin BD).
# ---------------------------------------------------------------------------------------------------
from app.services.enraizamiento import horizonte_banco as hz


def test_horizonte_core_evita_semilla_solo_por_maximo():
    # Con el MÁXIMO del banco de por medio, la libre evita la ventana de la semilla; la partida sin fecha
    # se reporta (no se descarta) y la semilla se contabiliza. Sin capacidad, no habría razón para evitar.
    c1, s1 = date(2027, 1, 4), date(2027, 1, 25)     # banco 21; solapa la semilla (28-dic..17-ene)
    c2, s2 = date(2027, 2, 1), date(2027, 2, 22)     # banco 21; fuera de la semilla
    cap = [{"desde": "S202601", "normal": 90_000, "maximo": 100_000, "adicional": 0}]
    libres = [
        {"clave": ("202701", "202704", "vara"), "esquejes": 15_600, "pares": [(c1, s1), (c2, s2)], "partible": True},
        {"clave": ("202702", "202705", "varc"), "esquejes": 10_400, "pares": [], "partible": True},  # sin fecha
    ]
    seed = [{"clavado": date(2026, 12, 28), "siembra": date(2027, 1, 18), "esquejes": 93_600}]
    out = hz.nivelar_horizonte_core(libres, seed_intervalos=seed, cap_schedule=cap,
                                    tope_clavado_dia=100_000, semana_corte_seed="S202653")
    # 93.600 + 15.600 = 109.200 > máximo 100.000 en el solape => elige el par fuera de la semilla.
    assert out["tramos"][("202701", "202704", "vara")] == [{"clavado": c2, "siembra": s2, "esquejes": 15_600}]
    assert out["reporte"]["esquejes_sin_fecha"] == 10_400
    assert [p["clave"] for p in out["reporte"]["partidas_sin_fecha"]] == [["202702", "202705", "varc"]]
    assert out["clavado_por_dia"][date(2026, 12, 28)] == 93_600


def test_horizonte_core_conserva_dia_sin_capacidad():
    # Sin capacidad y sin beneficio de pico (pares de la MISMA semana de siembra, como los reales),
    # no hay razón para mover ni partir: conserva el día del plano (preferido) de una sola vez.
    s = date(2027, 1, 25)                 # lunes de siembra (misma semana para ambos pares)
    c1 = date(2027, 1, 4)                 # banco 21 d (día del plano)
    c2 = date(2027, 1, 5)                 # banco 20 d
    libres = [{"clave": ("202701", "202704", "vara"), "esquejes": 15_600,
               "pares": [(c1, s), (c2, s)], "preferido": c1, "partible": True}]
    out = hz.nivelar_horizonte_core(libres, tope_clavado_dia=100_000)
    assert out["tramos"][("202701", "202704", "vara")] == [{"clavado": c1, "siembra": s, "esquejes": 15_600}]


def test_horizonte_core_separa_exceso_semilla_de_futuro():
    # Un día de semilla (dic-2026) y un día futuro (feb-2027) por encima del tope: el reporte los separa.
    seed = [{"clavado": date(2026, 12, 21), "siembra": date(2027, 1, 11), "esquejes": 150_000}]  # semilla > tope
    # dos partidas futuras que, partibles=False, se clavan el mismo día futuro y pasan el tope
    libres = [
        {"clave": ("202704", "202707", "v1"), "esquejes": 90_000, "partible": False,
         "pares": [(date(2027, 2, 1), date(2027, 2, 22))]},
        {"clave": ("202704", "202707", "v2"), "esquejes": 90_000, "partible": False,
         "pares": [(date(2027, 2, 1), date(2027, 2, 22))]},
    ]
    out = hz.nivelar_horizonte_core(libres, seed_intervalos=seed, tope_clavado_dia=115_000,
                                    semana_corte_seed="S202653")
    fechas_seed = {f["fecha"] for f in out["reporte"]["dias_sobre_tope_semilla"]}
    fechas_fut = {f["fecha"] for f in out["reporte"]["dias_sobre_tope_futuro"]}
    assert "2026-12-21" in fechas_seed
    assert "2027-02-01" in fechas_fut
    assert "2026-12-21" not in fechas_fut


def test_expandir_lotes_en_tramos_y_fallback():
    # Un lote con 2 tramos se parte en 2 filas (total conservado); un lote sin tramo va al fallback.
    tramos = {
        ("202701", "202704", "skylie"): [
            {"clavado": date(2027, 1, 4), "siembra": date(2027, 1, 25), "esquejes": 10_400},
            {"clavado": date(2027, 1, 5), "siembra": date(2027, 1, 26), "esquejes": 5_200},
        ]
    }
    lotes = [
        {"Variedad": "Skylie", "Semana_Enraizamiento": "202701", "Semana_Siembra": "202704",
         "Esquejes": 15_600, "Capacidad_Cama_Bloque": 5_200, "Bandejas_112": 139, "Camas_Campo": 3.0},
        {"Variedad": "Otra", "Semana_Enraizamiento": "202701", "Semana_Siembra": "202704",
         "Esquejes": 5_200, "Capacidad_Cama_Bloque": 5_200, "Bandejas_112": 46, "Camas_Campo": 1.0},
    ]
    con, sin = hz.expandir_lotes_con_tramos(lotes, tramos)
    assert len(con) == 2 and len(sin) == 1
    assert sum(f["Esquejes"] for f in con) == 15_600          # total conservado
    assert con[0]["Fecha_Clavado"] == "2027-01-04" and con[0]["Dia_Programado"] == "Lunes"
    assert con[0]["Dias_Banco"] == 21 and con[0]["Es_Tramo_Partido"] is True
    assert sin[0]["Variedad"] == "Otra"


def test_expandir_desambigua_por_semana_enraizamiento():
    # La misma (siembra, variedad) de OTRA semana de enraizamiento NO toma el tramo: cae al fallback.
    tramos = {("202701", "202704", "skylie"): [
        {"clavado": date(2027, 1, 4), "siembra": date(2027, 1, 25), "esquejes": 5_200}]}
    lote_otro = [{"Variedad": "Skylie", "Semana_Enraizamiento": "202653", "Semana_Siembra": "202704",
                  "Esquejes": 5_200, "Capacidad_Cama_Bloque": 5_200}]
    con, sin = hz.expandir_lotes_con_tramos(lote_otro, tramos)
    assert con == [] and len(sin) == 1


# ---------------------------------------------------------------------------------------------------
# A4: ejecución sin duplicar (llave por fecha de tramo), fechas de semilla reales, fecha derivada al guardar
# ---------------------------------------------------------------------------------------------------
import pandas as pd
from types import SimpleNamespace


def test_sincronizar_no_funde_dos_martes_ni_dos_siembras():
    # A4.1 (grave): dos clavados en martes DISTINTOS (misma variedad y semana de siembra) y dos tramos
    # del mismo día con siembra distinta NO deben fundirse: la suma de la ejecución = la del plano.
    from api.routers.enraizamiento_router import _sincronizar_ejecucion_desde_plano
    plano_rows = [
        # Dos martes distintos, misma variedad y semana de siembra, mismo bloque.
        {"Variedad": "Champagne", "Semana_Siembra": "202705", "Fecha_Clavado": "2027-01-05",
         "Fecha_Siembra": "2027-01-26", "Dia_Clavado": "Martes", "Bloque_Destino": "Bloque 01", "Esquejes": 50_000},
        {"Variedad": "Champagne", "Semana_Siembra": "202705", "Fecha_Clavado": "2027-01-12",
         "Fecha_Siembra": "2027-02-02", "Dia_Clavado": "Martes", "Bloque_Destino": "Bloque 01", "Esquejes": 30_000},
        # Dos siembras distintas el MISMO día de clavado (sábado), misma variedad.
        {"Variedad": "Amor Fancy", "Semana_Siembra": "202706", "Fecha_Clavado": "2027-01-16",
         "Fecha_Siembra": "2027-02-06", "Dia_Clavado": "Sábado", "Bloque_Destino": "Bloque 02", "Esquejes": 20_800},
        {"Variedad": "Amor Fancy", "Semana_Siembra": "202707", "Fecha_Clavado": "2027-01-16",
         "Fecha_Siembra": "2027-02-13", "Dia_Clavado": "Sábado", "Bloque_Destino": "Bloque 02", "Esquejes": 5_200},
    ]
    plano = {"df_plano_detallado": pd.DataFrame(plano_rows)}
    # La ejecución precargada: una fila por tramo, con sus fechas (como las deja precargar_ejecucion).
    ejec = pd.DataFrame([
        {"Variedad": r["Variedad"], "Semana_Siembra_Proyectada": r["Semana_Siembra"],
         "Fecha_Clavado": r["Fecha_Clavado"], "Fecha_Siembra": r["Fecha_Siembra"],
         "Dia_Clavado": r["Dia_Clavado"], "Bloque_Destino": r["Bloque_Destino"],
         "Esquejes_Programados": 0} for r in plano_rows
    ])
    out = _sincronizar_ejecucion_desde_plano(ejec, plano, 5_200)
    assert int(out["Esquejes_Programados"].sum()) == 106_000          # 50k+30k+20.8k+5.2k, sin doblar
    # Cada fila recupera su propio tramo, no la suma del día/semana.
    vals = sorted(int(x) for x in out["Esquejes_Programados"])
    assert vals == [5_200, 20_800, 30_000, 50_000]


def test_fecha_clavado_real_usa_semana_dia_si_la_fecha_no_cuadra():
    # A4.2: fecha_clavado de otra semana (carga en bloque) se ignora; vale semana + día.
    r_falsa = SimpleNamespace(fecha_clavado="2026-12-07", dia_clavado="Lunes")   # 2026-12-07 es S202650
    assert hz._fecha_clavado_real(r_falsa, "202649") == ob.fecha_desde_semana_dia("S202649", "Lunes")
    # fecha_clavado consistente (misma semana y día) sí se respeta.
    d_ok = ob.fecha_desde_semana_dia("S202649", "Miércoles")
    r_ok = SimpleNamespace(fecha_clavado=d_ok.isoformat(), dia_clavado="Miércoles")
    assert hz._fecha_clavado_real(r_ok, "202649") == d_ok


def test_siembra_seed_usa_semana_de_siembra_no_21_fijos():
    # A4.2: la siembra de la semilla cae en la semana de siembra de la partida (día dentro de 18-25).
    clav = date(2026, 12, 28)
    s = hz._siembra_seed(clav, "202703", set())     # S202703 = semana del 18-ene
    assert 18 <= (s - clav).days <= 25
    y, w, _ = s.isocalendar()
    assert f"{y:04d}{w:02d}" == "202703"
    # Sin semana válida, cae a clavado + 21.
    assert hz._siembra_seed(clav, "nan", set()) == clav + __import__("datetime").timedelta(days=21)


def test_guardar_ejecucion_deriva_fecha_clavado_vacia(tmp_path):
    # A4.3: al guardar, una fila sin fecha de tramo NO queda con fecha vacía: se deriva de semana + día.
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.core.database import _ensure_sede_schema
    from app.models.models import Base, EjecucionEnraizamiento
    from app.services.enraizamiento.ejecucion_tx import guardar_ejecucion_real
    eng = create_engine(f"sqlite:///{(tmp_path / 'ej.db').as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng)
    _ensure_sede_schema(eng)
    Sess = sessionmaker(bind=eng, autoflush=False, autocommit=False)
    db = Sess()
    try:
        df = pd.DataFrame([{
            "Semana_Enraizamiento": "202701", "Dia_Clavado": "Miércoles", "Fecha_Clavado": "",
            "Fecha_Siembra": "2027-01-27", "Variedad": "Zippo", "Bloque_Destino": "Bloque 01",
            "Bandejas_Programadas": 10, "Esquejes_Programados": 1120, "Bandejas_Reales": 0,
            "Esquejes_Reales": 0, "Semana_Siembra_Proyectada": "202704",
        }])
        assert guardar_ejecucion_real(df, "202701", db=db) is True
        row = db.query(EjecucionEnraizamiento).one()
        assert row.fecha_clavado == ob.fecha_desde_semana_dia("S202701", "Miércoles").isoformat()
        assert row.fecha_siembra == "2027-01-27"
    finally:
        db.close()


def test_semilla_semana_cerrada_solo_real(tmp_path):
    # A4.2: una semana con ejecución real ocupa el banco SOLO por lo real (sin remanente de programa).
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.core.database import _ensure_sede_schema
    from app.models.models import Base, EjecucionEnraizamiento
    import app.services.enraizamiento.plano_service as ps
    eng = create_engine(f"sqlite:///{(tmp_path / 'seed.db').as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng)
    _ensure_sede_schema(eng)
    Sess = sessionmaker(bind=eng, autoflush=False, autocommit=False)
    db = Sess()
    try:
        db.add(EjecucionEnraizamiento(
            semana_enraizamiento="202649", dia_clavado="Lunes", fecha_clavado="2026-12-07",
            variedad="Zippo", esquejes_reales=52_000, semana_siembra_proyectada="202652"))
        db.add(EjecucionEnraizamiento(
            semana_enraizamiento="202649", dia_clavado="Martes", fecha_clavado="2026-12-07",
            variedad="Nivea", esquejes_reales=26_000, semana_siembra_proyectada="202652"))
        db.commit()
        seed = []
        hz._agregar_semilla_semana(db, ps, "202649", set(), seed)
        assert len(seed) == 2                                   # solo las dos filas reales
        assert sum(s["esquejes"] for s in seed) == 78_000
        # clavado derivado de semana + día (la fecha guardada 2026-12-07 no es de S202649).
        clavs = sorted(s["clavado"] for s in seed)
        assert clavs[0] == ob.fecha_desde_semana_dia("S202649", "Lunes")
        # siembra en la semana de siembra proyectada, no clavado + 21 fijo.
        for s in seed:
            y, w, _ = s["siembra"].isocalendar()
            assert f"{y:04d}{w:02d}" == "202652"
    finally:
        db.close()


# ---------------------------------------------------------------------------------------------------
# Ticket B: cola de camas por antigüedad de desocupación (núcleo puro)
# ---------------------------------------------------------------------------------------------------
from app.services.enraizamiento import cola_camas as coca


def _camas(bloque, naves, disp):
    """Helper: genera camas (4 camas x 2 lados por nave) con una fecha de disponibilidad por nave."""
    out = []
    for nv in naves:
        for num in range(1, 5):
            for lado in ("A", "B"):
                out.append({"bloque": bloque, "nave": f"{nv:02d}", "lado": lado,
                            "cama": f"{num:03d}", "cama_id": f"{num:03d} {lado}", "disponible": disp})
    return out


def test_cola_orden_por_mediana_no_por_cama_suelta():
    # B05 libre temprano (todo), B02 con una nave temprana suelta y el resto tardío: 05 va antes que 02.
    camas = _camas("05", [1, 2], date(2026, 11, 15))
    camas += _camas("02", [1], date(2026, 11, 7))          # 1 nave suelta temprana
    camas += _camas("02", [2, 3, 4], date(2027, 2, 20))    # grueso tardío
    out = coca.asignar_cola(camas, [], date(2026, 12, 31))
    assert out["orden_bloques"].index("05") < out["orden_bloques"].index("02")


def test_cola_07_contiguo_al_04():
    camas = _camas("04", [1], date(2026, 12, 13)) + _camas("07", [1], date(2027, 1, 14)) + _camas("03", [1], date(2027, 1, 20))
    out = coca.asignar_cola(camas, [], date(2026, 12, 31))
    orden = out["orden_bloques"]
    assert orden.index("07") == orden.index("04") + 1   # 07 justo después del 04


def test_cola_no_parte_programa_por_camas_sueltas():
    # Bloque abierto 05 con solo 2 camas listas; una partida de 5 camas NO se parte: va entera al 04.
    camas = _camas("05", [1], date(2026, 11, 15))[:2]       # solo 2 camas listas en 05
    camas += _camas("04", [1, 2], date(2026, 12, 13))        # 16 camas en 04
    demanda = [{"clave": ("202704", "202707", "v"), "fecha_siembra": date(2027, 1, 25), "camas": 5,
                "variedad": "v", "sem_siembra": "202707"}]
    out = coca.asignar_cola(camas, demanda, date(2026, 12, 31))
    a = out["asignaciones"][("202704", "202707", "v")]
    assert a["bloques"] == {"04": 5} and a["camas_faltantes"] == 0   # entera en 04, sin partir


def test_cola_preferencia_no_reduce_programa_reporta_faltante():
    # Si no hay camas listas suficientes, se asigna lo que haya y se reporta el faltante (no se reduce).
    camas = _camas("05", [1], date(2026, 11, 15))[:3]       # 3 camas listas
    demanda = [{"clave": ("202701", "202704", "v"), "fecha_siembra": date(2027, 1, 25), "camas": 10,
                "variedad": "v", "sem_siembra": "202704"}]
    out = coca.asignar_cola(camas, demanda, date(2026, 12, 31))
    a = out["asignaciones"][("202701", "202704", "v")]
    assert sum(a["bloques"].values()) == 3 and a["camas_faltantes"] == 7


def test_cola_determinista():
    camas = _camas("05", [1, 2], date(2026, 11, 15)) + _camas("04", [1], date(2026, 12, 13))
    dem = [{"clave": ("202701", "202704", "v"), "fecha_siembra": date(2027, 1, 25), "camas": 4,
            "variedad": "v", "sem_siembra": "202704"}]
    o1 = coca.asignar_cola(camas, dem, date(2026, 12, 31))
    o2 = coca.asignar_cola(camas, dem, date(2026, 12, 31))
    assert o1 == o2


# -------------------- SOP-LOGIC-07b (B2): estabilidad de bloque y motivo por desocupación --------------------
def test_cola_partida_cero_camas_toma_bloque_determinista():
    """Una partida de 0 camas (0 esquejes, p.ej. cancelada) no consume camas, pero recibe un bloque
    DETERMINISTA (el más antiguo de la cola), para que no quede al AUTO viejo (OBS 2)."""
    camas = _camas("05", [1], date(2026, 11, 15)) + _camas("04", [1], date(2026, 12, 13))
    dem = [{"clave": ("202653", "202703", "cancelada"), "fecha_siembra": date(2027, 1, 18), "camas": 0,
            "variedad": "cancelada", "sem_siembra": "202703"}]
    out = coca.asignar_cola(camas, dem, date(2026, 12, 31))
    a = out["asignaciones"][("202653", "202703", "cancelada")]
    assert a["bloque_principal"] == out["orden_bloques"][0] == "05"
    assert a["bloques"] == {} and a["camas_faltantes"] == 0  # no consume camas


def test_cola_motivo_desde_si_pasado_hacia_si_futuro():
    """El motivo del bloque usa la fecha de DESOCUPACIÓN (sin +3) y dice 'desde' si ya pasó, 'hacia' si
    aún no (cama todavía sembrada)."""
    ref = date(2026, 12, 31)
    pas = [dict(c, disponible=date(2026, 11, 15), desocupado=date(2026, 11, 12)) for c in _camas("05", [1], None)]
    fut = [dict(c, disponible=date(2027, 2, 4), desocupado=date(2027, 2, 1)) for c in _camas("04", [1], None)]
    d_pas = [{"clave": ("202701", "202704", "a"), "fecha_siembra": date(2027, 1, 25), "camas": 2,
              "variedad": "a", "sem_siembra": "202704"}]
    out = coca.asignar_cola(pas + fut, d_pas, ref)
    assert "desocupado desde el 2026-11-12" in out["asignaciones"][("202701", "202704", "a")]["motivo"]
    # Solo el bloque futuro disponible: siembra tardía que alcanza su desocupación.
    d_fut = [{"clave": ("202705", "202710", "b"), "fecha_siembra": date(2027, 2, 8), "camas": 2,
              "variedad": "b", "sem_siembra": "202710"}]
    out2 = coca.asignar_cola(fut, d_fut, ref)
    assert "se desocupa hacia el 2027-02-01" in out2["asignaciones"][("202705", "202710", "b")]["motivo"]


def test_expandir_fila_cero_esquejes_bloque_determinista():
    """expandir_lotes_con_tramos: una fila de 0 esquejes sin asignación de cola recibe el bloque más
    antiguo (orden_bloques[0]) de forma determinista, no el que trajera del AUTO."""
    lote = {"Variedad": "X", "Semana_Enraizamiento": "202653", "Semana_Siembra": "202703",
            "Esquejes": 0, "Bloque_Destino": "Bloque 02"}
    con, sin = hz.expandir_lotes_con_tramos([lote], tramos={}, claves_sin_fecha=set(),
                                            asignacion_bloques={}, orden_bloques=["05", "04", "07"])
    assert len(sin) == 1 and con == []
    assert sin[0]["Bloque_Destino"] == "Bloque 05"
    assert "0 esquejes" in sin[0]["Motivo_Bloque"]


# -------------------- SOP-LOGIC-07b (B3): lo ya clavado consume su bloque antes que los programas --------------------
def test_cola_reservas_consumen_bloque_registrado_antes_que_programas():
    """Las reservas (material ya clavado pendiente de sembrar) consumen su bloque_destino REGISTRADO
    antes que cualquier programa; el programa nuevo arranca en el siguiente bloque más antiguo."""
    camas = _camas("05", [1], date(2026, 11, 15)) + _camas("04", [1], date(2026, 12, 13))  # 8 y 8
    dem = [{"clave": ("202701", "202704", "v"), "fecha_siembra": date(2027, 1, 25), "camas": 4,
            "variedad": "v", "sem_siembra": "202704"}]
    reservas = [{"bloque": "05", "camas": 8, "sie": date(2027, 1, 18), "sem_siembra": "202703"}]
    out = coca.asignar_cola(camas, dem, date(2026, 12, 31), reservas=reservas)
    a = out["asignaciones"][("202701", "202704", "v")]
    assert a["bloque_principal"] == "04"            # B05 quedó reservado completo -> programa al 04
    assert out["resumen"]["camas_reservadas_clavado"] == {"05": 8}
    assert out["resumen"]["avisos_reserva"] == []


def test_cola_reserva_sin_camas_suficientes_avisa_y_no_reasigna():
    """Si el bloque registrado no tiene tantas camas libres, se consume lo que haya, se avisa y NO se
    reasigna a otro bloque (la cama sigue 'debiéndose' en su bloque)."""
    camas = _camas("05", [1], date(2026, 11, 15))[:4]   # solo 4 libres en B05
    reservas = [{"bloque": "05", "camas": 10, "sie": date(2027, 1, 18), "sem_siembra": "202703"}]
    out = coca.asignar_cola(camas, [], date(2026, 12, 31), reservas=reservas)
    assert out["resumen"]["camas_reservadas_clavado"] == {"05": 4}
    assert out["resumen"]["avisos_reserva"] == [{"bloque": "05", "faltan": 6, "sem_siembra": "202703"}]


# -------------------- SOP-LOGIC-07b (B4): camas en baja no se resiembran --------------------
def _cama_baja(bloque, nave, disp, baja_ini, desocupado=None):
    """Una cama con fecha de disponibilidad y fecha de baja (lunes de la semana de baja)."""
    return {"bloque": bloque, "nave": f"{nave:02d}", "lado": "A", "cama": "001", "cama_id": "001 A",
            "disponible": disp, "desocupado": desocupado or disp, "baja_ini": baja_ini,
            "semana_baja": "S202705", "motivo": "baja"}


def _dem1(camas_n=1, fs=None):
    return [{"clave": ("202701", "202704", "v"), "fecha_siembra": fs or date(2027, 1, 4), "camas": camas_n,
             "variedad": "v", "sem_siembra": "202704"}]


def test_cola_cama_en_baja_con_ciclo_vivo_no_se_resiembra():
    # Cama libre pronto (fin de ciclo vivo) pero su baja no deja terminar un ciclo nuevo -> no se ofrece.
    camas = [_cama_baja("03", 20, date(2026, 11, 15), date(2027, 1, 25))]
    out = coca.asignar_cola(camas, _dem1(), date(2026, 12, 31))
    a = out["asignaciones"][("202701", "202704", "v")]
    assert a["bloque_principal"] == "" and a["camas_faltantes"] == 1   # no hay cama usable


def test_cola_cama_en_baja_vacia_no_se_ofrece():
    camas = [_cama_baja("03", 21, date(2026, 10, 1), date(2027, 1, 25))]   # vacía hace rato, pero en baja
    out = coca.asignar_cola(camas, _dem1(), date(2026, 12, 31))
    assert out["asignaciones"][("202701", "202704", "v")]["camas_faltantes"] == 1


def test_cola_cama_en_baja_con_fecha_manual_no_se_ofrece():
    # Aunque tenga disponibilidad "manual" temprana, la baja manda: no se resiembra.
    camas = [_cama_baja("03", 20, date(2026, 12, 1), date(2027, 1, 25))]
    out = coca.asignar_cola(camas, _dem1(), date(2026, 12, 31))
    assert out["asignaciones"][("202701", "202704", "v")]["camas_faltantes"] == 1


def test_cola_cama_en_baja_se_usa_si_el_ciclo_termina_antes():
    # Baja MUY posterior: un ciclo nuevo termina antes de la baja -> la cama sí entra a la cola.
    camas = [_cama_baja("03", 22, date(2026, 11, 15), date(2027, 12, 1))]
    out = coca.asignar_cola(camas, _dem1(), date(2026, 12, 31))
    a = out["asignaciones"][("202701", "202704", "v")]
    assert a["bloque_principal"] == "03" and a["camas_faltantes"] == 0


def test_cola_reserva_no_cae_en_cama_en_baja():
    # Una reserva (material clavado) tampoco debe consumir una cama en baja; si el bloque solo tiene baja,
    # se avisa y no se coloca.
    camas = [_cama_baja("03", 20, date(2026, 11, 15), date(2027, 1, 25))]
    reservas = [{"bloque": "03", "camas": 1, "sie": date(2027, 1, 18), "sem_siembra": "202703"}]
    out = coca.asignar_cola(camas, [], date(2026, 12, 31), reservas=reservas)
    assert out["resumen"]["avisos_reserva"] == [{"bloque": "03", "faltan": 1, "sem_siembra": "202703"}]
    assert out["resumen"]["camas_reservadas_clavado"].get("03", 0) == 0


# -------------------- SOP-LOGIC-07b (PDF/MO): fecha por tramo y mano de obra por semana de ejecución --------------------
def test_pdf_formato_fecha_corta():
    from app.services.enraizamiento.plano_pdf import _fmt_fecha_corta
    assert _fmt_fecha_corta("2027-01-26") == "26-ene"
    assert _fmt_fecha_corta("2027-02-01") == "01-feb"
    assert _fmt_fecha_corta("") == ""
    assert _fmt_fecha_corta("no-fecha") == ""


# -------------------- SOP-LOGIC-07b B5: reparto por tramos SIN duplicar columnas aditivas --------------------
def _lote_demo_b5():
    # Los valores son FIJOS (no se recalculan con ninguna fórmula del código): la prueba compara contra ellos.
    return {
        "Variedad": "TestVar", "Flor": "Pompon", "Color": "Amarillo",
        "Semana_Enraizamiento": "202701", "Semana_Siembra": "202704", "Semana_Cosecha": "202716",
        "Esquejes": 100000, "Capacidad_Cama_Bloque": 5200,
        "Camas_Campo": round(100000 / 5200, 1), "Bandejas_112": 893, "Esquejes_Bandejas": 893 * 112,
        "Tallos_Esperados": 82000, "Tallos_Rescatados_Deficit": 1500, "Tallos_Descongestionados": 0,
        "Esquejes_Cancelados_SOP": 3000, "Esquejes_Pendiente_Cama_SOP": 0,
        "Esquejes_Pedido": 105000, "Esquejes_Meta_Plan": 98000, "Esquejes_Plan_Real": 97000,
        "Tallos_Plan_Meta": 80000, "Camas_Meta_Plan": 18.8, "Diferencia_Esquejes_Plan": 2000,
    }


def _tramos_demo_b5(clave):
    return {clave: [
        {"clavado": date(2027, 1, 4), "siembra": date(2027, 1, 25), "esquejes": 33333},
        {"clavado": date(2027, 1, 5), "siembra": date(2027, 1, 26), "esquejes": 33333},
        {"clavado": date(2027, 1, 6), "siembra": date(2027, 1, 27), "esquejes": 33334},
    ]}


def _clave_demo_b5():
    return (hz.ps_norm_week("202701"), hz.ps_norm_week("202704"), "testvar")


def test_reparto_tramos_suma_exacta_aditivas():
    # Un lote partido en 3 tramos con redondeo NO exacto: la suma de las filas = el valor del lote.
    lote = _lote_demo_b5()
    con, sin = hz.expandir_lotes_con_tramos([lote], _tramos_demo_b5(_clave_demo_b5()))
    assert len(con) == 3 and not sin
    assert [r["Esquejes"] for r in con] == [33333, 33333, 33334]   # última fila = resto
    assert sum(r["Esquejes"] for r in con) == 100000
    # Tallos esperados: valor FIJO (82000), NO recalculado con esquejes*aprovechamiento.
    assert sum(r["Tallos_Esperados"] for r in con) == 82000
    # Toda columna aditiva por fila suma exactamente lo del lote.
    for col in hz.COLS_ADITIVAS:
        assert sum(int(r.get(col, 0)) for r in con) == int(lote[col]), col


def test_reparto_tramos_plan_no_se_fracciona():
    # Plan/meta/pedido de nivel variedad+semana: íntegras en la 1.ª fila, 0 en el resto; total sin cambio.
    lote = _lote_demo_b5()
    con, _ = hz.expandir_lotes_con_tramos([lote], _tramos_demo_b5(_clave_demo_b5()))
    for col in hz.COLS_PLAN_NO_REPARTIR:
        assert con[0][col] == lote[col], col
        assert all(r[col] == 0 for r in con[1:]), col
        assert sum(r[col] for r in con) == lote[col], col


def test_reparto_un_solo_tramo_conserva_valores():
    # Un solo tramo: no se parte; conserva todas las columnas (la firma del plano no cambia).
    lote = _lote_demo_b5()
    tr = {_clave_demo_b5(): [{"clavado": date(2027, 1, 4), "siembra": date(2027, 1, 25), "esquejes": 100000}]}
    con, _ = hz.expandir_lotes_con_tramos([lote], tr)
    assert len(con) == 1
    r = con[0]
    assert r["Es_Tramo_Partido"] is False
    for col in list(hz.COLS_ADITIVAS) + list(hz.COLS_PLAN_NO_REPARTIR) + ["Esquejes"]:
        assert r[col] == lote[col], col


def test_mano_obra_bandejas_un_solo_criterio():
    # Las bandejas por día pasadas POR FILA se respetan y el total semanal es su suma (sin re-redondear).
    from app.services.enraizamiento.mano_obra import calcular_mano_obra_enraizamiento
    esq = {"Lunes": 10000, "Martes": 5000, "Miércoles": 0, "Jueves": 0, "Viernes": 0, "Sábado": 0}
    band = {"Lunes": 89, "Martes": 45, "Miércoles": 0, "Jueves": 0, "Viernes": 0, "Sábado": 0}
    out = calcular_mano_obra_enraizamiento(esq, bandejas_por_dia=band)
    assert out["bandejas_por_dia"]["Lunes"] == 89 and out["bandejas_por_dia"]["Martes"] == 45
    assert out["total_bandejas"] == 134


# -------------------- SOP-LOGIC-07b B5 (item 4): fechas en la tabla de ejecución/planificación --------------------
def test_reparto_sin_tramo_sin_fecha_hasta_derivar():
    # expandir NO deriva la fecha de los lotes sin tramo: queda vacía con el flag interno, para derivarla
    # DESPUÉS de nivelar el día (invariante día = fecha).
    lote = _lote_demo_b5()
    con, sin = hz.expandir_lotes_con_tramos([lote], {})
    assert not con and len(sin) == 1
    r = sin[0]
    assert r["Fecha_Clavado"] == "" and r["Fecha_Siembra"] == ""
    assert r["Dias_Frio"] is None and r["Dias_Banco"] is None
    assert r.get("_sin_fecha_viable") is False


def test_derivar_fechas_sin_tramo_usa_dia_definitivo():
    # La derivación usa el Dia_Programado DEFINITIVO: el día de la semana de Fecha_Clavado coincide con él,
    # y la siembra queda con banco 18–25 (cerca de 21), con Dias_Banco/Dias_Frio reales.
    lote = _lote_demo_b5()
    con, sin = hz.expandir_lotes_con_tramos([lote], {})
    # el nivelado diario dejó el día en "Martes" (definitivo)
    sin[0]["Dia_Programado"] = "Martes"
    out = hz.derivar_fechas_sin_tramo(sin, {})
    r = out[0]
    assert date.fromisoformat(r["Fecha_Clavado"]).weekday() == 1        # martes
    assert r["Dia_Clavado"] == "Martes"
    assert r["Dias_Banco"] is not None and 18 <= r["Dias_Banco"] <= 25
    assert r["Dias_Frio"] is not None and "fuera" not in r["Motivo_Fecha"]


def test_mejor_dia_siembra_banco_en_rango_y_aviso():
    # Fechas fijas (criterio de Auditoría): conservando la semana de siembra, elegir el día con banco 18–25.
    from app.services.enraizamiento.horizonte_banco import _mejor_dia_siembra
    # clavado 2026-12-28 / siembra S202702 -> 15 o 16 de enero, en rango.
    d1, b1, m1 = _mejor_dia_siembra(date(2026, 12, 28), "S202702", 5200, {})
    assert d1.isoformat() in ("2027-01-15", "2027-01-16") and 18 <= b1 <= 25 and "fuera" not in m1
    # clavado 2026-12-29 / siembra S202704 -> mínimo 27 días, con aviso, el día más cercano (25-ene).
    d2, b2, m2 = _mejor_dia_siembra(date(2026, 12, 29), "S202704", 5200, {})
    assert d2.isoformat() == "2027-01-25" and b2 == 27 and "fuera" in m2
    # clavado 2026-12-31 / siembra S202704 -> 25 días, en rango.
    d3, b3, m3 = _mejor_dia_siembra(date(2026, 12, 31), "S202704", 5200, {})
    assert d3.isoformat() == "2027-01-25" and b3 == 25 and "fuera" not in m3


def test_mejor_dia_siembra_respeta_tope_diario():
    # Si el día más cercano a 21 ya está saturado, se elige otro día EN RANGO por debajo del tope.
    from app.services.enraizamiento.horizonte_banco import _mejor_dia_siembra
    # clavado 2027-01-05 (mar) / siembra S202704: Mon..Sat dan banco 20..25; el más cercano a 21 es el martes
    # 26 (21 d). Si ese día ya tiene el tope lleno, debe irse a otro día en rango bajo el tope.
    carga = {"2027-01-26": 115_000}
    d, b, m = _mejor_dia_siembra(date(2027, 1, 5), "S202704", 5200, carga)
    assert d.isoformat() != "2027-01-26" and 18 <= b <= 25 and "fuera" not in m


def test_reparto_sin_fecha_viable_queda_en_blanco():
    # "Sin fecha viable" NO inventa fecha: queda en blanco (la pantalla mostrará "—") incluso tras derivar.
    lote = _lote_demo_b5()
    con, sin = hz.expandir_lotes_con_tramos([lote], {}, claves_sin_fecha={_clave_demo_b5()})
    out = hz.derivar_fechas_sin_tramo(sin, {})
    assert len(out) == 1
    r = out[0]
    assert r["Fecha_Clavado"] == "" and r["Fecha_Siembra"] == ""
    assert "sin fecha viable" in r["Motivo_Fecha"]


def test_invariante_dia_igual_fecha_plano_completo():
    # INVARIANTE (por generar_plano completo): para toda fila con Fecha_Clavado, el día de la semana de esa
    # fecha coincide con Dia_Programado/Dia_Clavado. La semana en curso pasa por el nivelado diario (que
    # mueve el día) y la derivación posterior, que es justo donde fallaba.
    import datetime
    from app.core.database import SessionLocal
    from app.services.enraizamiento.plano_service import generar_plano_enraizamiento_semanal
    _DIAS = {"Lunes": 0, "Martes": 1, "Miércoles": 2, "Jueves": 3, "Viernes": 4, "Sábado": 5}
    db = SessionLocal()
    try:
        iso = datetime.date.today().isocalendar()
        sem = f"{iso[0]}{iso[1]:02d}"   # semana en curso -> filas sin tramo (el nivelado diario mueve el día)
        plano = generar_plano_enraizamiento_semanal(db, sem)
        df = plano.get("df_plano_detallado")
        if df is None or getattr(df, "empty", True):
            import pytest
            pytest.skip("sin datos de plano para la semana en curso en esta base")
        n = 0
        for r in df.to_dict("records"):
            fc = r.get("Fecha_Clavado")
            if fc and str(fc).lower() not in ("", "nan", "none"):
                wd = datetime.date.fromisoformat(str(fc)[:10]).weekday()
                dia = r.get("Dia_Programado") or r.get("Dia_Clavado")
                assert dia in _DIAS and _DIAS[dia] == wd, \
                    f"{r.get('Variedad')}: Dia={dia!r} no coincide con Fecha_Clavado={fc!r}"
                n += 1
        assert n > 0, "no hubo filas con Fecha_Clavado para comprobar el invariante"
    finally:
        db.close()
