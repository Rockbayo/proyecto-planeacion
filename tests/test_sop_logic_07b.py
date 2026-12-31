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
    # pone donde deja el menor pico de banco → la aleja, el pico queda en 100k.
    base = {"esquejes": 100_000, "pares": [(date(2027, 1, 10), date(2027, 1, 22))]}
    a = {"esquejes": 50_000,
         "pares": [(date(2027, 1, 10), date(2027, 1, 22)),    # solapa la base (pico 150k)
                   (date(2027, 1, 25), date(2027, 2, 12))]}   # fuera del pico (pico 50k)
    r = nb.nivelar_clavado([base, a], tope_clavado_dia=115_000)
    assert r["carga_maxima"][1] == 100_000     # no se solapan: pico 100k
    assert r["asignaciones"][1] == 1           # A tomó el par que reparte
    assert r["max_clavado_dia"] == 100_000
    assert r["max_siembra_dia"] == 100_000


def test_tope_por_dia_fuerza_solape_y_deja_aviso():
    # base y A se separan; pero B solo tiene un par que clava el 25-ene, donde A ya dejó 100k: no cabe bajo
    # el tope de 115k y no tiene alternativa, así que se solapa con A y queda el aviso rojo.
    base = {"esquejes": 100_000, "pares": [(date(2027, 1, 1), date(2027, 1, 22))]}
    a = {"esquejes": 100_000, "pares": [(date(2027, 1, 1), date(2027, 1, 22)),     # solapa la base
                                         (date(2027, 1, 25), date(2027, 2, 15))]}  # se va al 25-ene
    b = {"esquejes": 100_000, "pares": [(date(2027, 1, 25), date(2027, 2, 16))]}   # forzado al 25-ene
    sched = [{"desde": "S202601", "normal": 120_000, "maximo": 150_000, "adicional": 0}]
    r = nb.nivelar_clavado([base, a, b], cap_schedule=sched, tope_clavado_dia=115_000)
    assert r["carga_maxima"][1] == 200_000     # A+B se solapan: B no tenía otra opción
    assert any(av["nivel"] == nb.ROJO for av in r["avisos"])


def test_carga_clavado_y_siembra_por_dia():
    p1 = {"esquejes": 60_000, "pares": [(date(2027, 1, 10), date(2027, 1, 31))]}
    p2 = {"esquejes": 40_000, "pares": [(date(2027, 1, 10), date(2027, 2, 1))]}
    clav, siem = nb.cargas_clavado_siembra([p1, p2], [0, 0])
    assert clav[date(2027, 1, 10)] == 100_000           # ambos clavan el 10-ene
    assert siem[date(2027, 1, 31)] == 60_000 and siem[date(2027, 2, 1)] == 40_000
