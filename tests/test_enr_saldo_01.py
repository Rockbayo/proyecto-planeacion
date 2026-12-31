"""
ENR-SALDO-01 — El plano de Enraizamiento cuando el inventario esta cargado pero sin calcular.

Pruebas CONTRA LA REGLA y con datos sinteticos (no contra cifras de una copia concreta de BD):
distinguir "inventario sin calcular" de un "0 decidido", calcular efectivos por la regla
estandar (con tope fisico y sin stock), respetar el techo S&OP, y excluir extemporaneos del
plan de la semana.
"""
import pytest

from app.services.enraizamiento.helpers import (
    es_inventario_sin_calcular,
    total_esquejes_plan_maestro,
    pedido_sin_plan_semana,
    prog_plano_por_variedad,
    tope_material_cama_completa,
    calcular_esquejes_efectivos_clavar,
)

CAMA = 5200


# ----------------------------------------------------------------------------
# es_inventario_sin_calcular: distinguir "sin calcular" de "0 decidido"
# ----------------------------------------------------------------------------

def test_sin_calcular_activa_con_disponible_y_plan_sin_aprobar():
    # Inventario cargado (disp>0) pero nunca procesado (req=0, efec=0), con pedido en el plan
    # y semana no aprobada: ES "sin calcular".
    assert es_inventario_sin_calcular(
        req_inv=0, efec_inv=0, disp_inv=713000, plan_req_lote=5200,
        comp=0, reprog=0, aprobado=False
    ) is True


def test_cero_decidido_semana_aprobada_se_respeta():
    # (e) semana aprobada: aunque req=efec=0 y haya disponible, NO es sin calcular.
    assert es_inventario_sin_calcular(
        req_inv=0, efec_inv=0, disp_inv=713000, plan_req_lote=5200,
        comp=0, reprog=0, aprobado=True
    ) is False


def test_cero_decidido_por_techo_plan_req_cero():
    # (e) lote descartado por techo S&OP: el lote del plan ya trae 0 -> NO sin calcular (se queda en 0).
    assert es_inventario_sin_calcular(
        req_inv=0, efec_inv=0, disp_inv=46700, plan_req_lote=0,
        comp=0, reprog=0, aprobado=False
    ) is False


def test_cero_decidido_por_compensacion_o_reprog():
    # Hubo decision de compensacion o reprogramacion: se respeta lo guardado, no es sin calcular.
    assert es_inventario_sin_calcular(0, 0, 10000, 5200, comp=5200, reprog=0, aprobado=False) is False
    assert es_inventario_sin_calcular(0, 0, 10000, 5200, comp=0, reprog=5200, aprobado=False) is False


def test_variedad_del_plan_sin_stock_no_es_sin_calcular():
    # (e) variedad del plan sin stock (Champagne Yellow, disp=0): NO sin calcular -> se queda en 0.
    assert es_inventario_sin_calcular(
        req_inv=0, efec_inv=0, disp_inv=0, plan_req_lote=15600,
        comp=0, reprog=0, aprobado=False
    ) is False


def test_variedad_fuera_del_plan_no_es_sin_calcular():
    # (e) variedad extemporanea (no esta en el plan, plan_req=0): no entra por esta regla.
    assert es_inventario_sin_calcular(
        req_inv=0, efec_inv=0, disp_inv=5400, plan_req_lote=0,
        comp=0, reprog=0, aprobado=False
    ) is False


def test_inventario_ya_calculado_no_es_sin_calcular():
    # Si ya tiene efectivos>0, no se recalcula.
    assert es_inventario_sin_calcular(
        req_inv=5200, efec_inv=5040, disp_inv=5100, plan_req_lote=5200,
        comp=0, reprog=0, aprobado=False
    ) is False


# ----------------------------------------------------------------------------
# calcular_esquejes_efectivos_clavar: la regla con que se calculan los efectivos
# ----------------------------------------------------------------------------

def test_efectivos_toma_requerido_del_plan_con_disponible_amplio():
    # Disponible amplio: se clava el requerido del plan (modular a cama completa).
    efe = calcular_esquejes_efectivos_clavar({
        'Esquejes_Requeridos': 5200, 'Compensacion_Volumen': 0,
        'Reprogramado_Siguiente_Semana': 0, 'Total_Disponible': 5400,
    })
    assert efe == 5200


def test_variedad_sin_stock_queda_en_cero_por_el_gate():
    # La proteccion "variedad del plan sin stock => 0" vive en el GATE es_inventario_sin_calcular
    # (exige disponible>0), NO en calcular_esquejes_efectivos_clavar (que sin disponible conocido
    # devolveria el requerido). Al no entrar por sin_calcular, el plano respeta el 0 guardado.
    assert es_inventario_sin_calcular(0, 0, 0, 15600, 0, 0, False) is False
    efe_directo = calcular_esquejes_efectivos_clavar({
        'Esquejes_Requeridos': 15600, 'Compensacion_Volumen': 0,
        'Reprogramado_Siguiente_Semana': 0, 'Total_Disponible': 0,
    })
    assert efe_directo == 15600  # documenta que el tope fisico solo aplica con disponible>0


def test_efectivos_topa_al_disponible_fisico():
    # Requerido > disponible: se topa al disponible fisico en multiplos de 112 (bandeja).
    efe = calcular_esquejes_efectivos_clavar({
        'Esquejes_Requeridos': 5200, 'Compensacion_Volumen': 0,
        'Reprogramado_Siguiente_Semana': 0, 'Total_Disponible': 5100,
    })
    assert efe == (5100 // 112) * 112  # 5040
    assert efe <= 5100


# ----------------------------------------------------------------------------
# total_esquejes_plan_maestro: el plan de la semana excluye extemporaneos
# ----------------------------------------------------------------------------

def test_plan_maestro_solo_plan_real_sin_respaldo_pedido():
    # Plan REAL (default): solo Esquejes_Plan_Real, excluyendo extemporaneos.
    # A y B tienen plan real; C tiene pedido (Meta_Plan) pero plan real 0 (sin plan esa semana);
    # Hertz es extemporaneo. El plan de la semana son solo A+B.
    lotes = [
        {'Variedad': 'A', 'Esquejes_Meta_Plan': 41600, 'Esquejes_Plan_Real': 41600, 'Es_Extemporaneo': False},
        {'Variedad': 'B', 'Esquejes_Meta_Plan': 15600, 'Esquejes_Plan_Real': 15600, 'Es_Extemporaneo': False},
        {'Variedad': 'C', 'Esquejes_Meta_Plan': 36400, 'Esquejes_Plan_Real': 0, 'Es_Extemporaneo': False},
        {'Variedad': 'Hertz', 'Esquejes': 5200, 'Es_Extemporaneo': True},
    ]
    assert total_esquejes_plan_maestro(lotes) == 41600 + 15600
    assert total_esquejes_plan_maestro(lotes, 'Esquejes_Meta_Plan') == 41600 + 15600 + 36400


def test_pedido_sin_plan_es_la_diferencia():
    # El pedido sin plan es Meta_Plan - Plan_Real sobre no extemporaneos (variedad C = 36.400).
    lotes = [
        {'Variedad': 'A', 'Esquejes_Meta_Plan': 41600, 'Esquejes_Plan_Real': 41600, 'Es_Extemporaneo': False},
        {'Variedad': 'C', 'Esquejes_Meta_Plan': 36400, 'Esquejes_Plan_Real': 0, 'Es_Extemporaneo': False},
        {'Variedad': 'Hertz', 'Esquejes_Meta_Plan': 5200, 'Esquejes_Plan_Real': 0, 'Es_Extemporaneo': True},
    ]
    assert pedido_sin_plan_semana(lotes) == 36400


def test_plan_maestro_lista_vacia():
    assert total_esquejes_plan_maestro([]) == 0
    assert total_esquejes_plan_maestro(None) == 0
    assert pedido_sin_plan_semana([]) == 0


# ----------------------------------------------------------------------------
# prog_plano_por_variedad: misma fuente para tabla, KPI y plano (incl. extemporaneos)
# ----------------------------------------------------------------------------

def test_prog_plano_incluye_extemporaneos_y_suma_al_plano():
    # La columna PROG. PLANO debe cuadrar con el KPI y con el plano: misma fuente, y los
    # extemporaneos (Hertz) cuentan como "fuera del plan" (no en 0), para que tabla=KPI=plano.
    det = [
        {"Variedad": "A", "Esquejes": 41600, "Es_Extemporaneo": False, "Decision_SOP": ""},
        {"Variedad": "B", "Esquejes": 0, "Es_Extemporaneo": False,
         "Decision_SOP": "🛑 Descartado por Techo S&OP (115%)"},
        {"Variedad": "Hertz", "Esquejes": 5200, "Es_Extemporaneo": True},
    ]
    mapa = prog_plano_por_variedad(det)
    # Suma de la columna == suma de Esquejes del plano (KPI = total_esquejes).
    assert sum(info["esquejes"] for info in mapa.values()) == 41600 + 0 + 5200
    # Hertz aparece (no se salta) y marcado fuera del plan.
    assert mapa["hertz"]["esquejes"] == 5200
    assert mapa["hertz"]["extemporaneo"] is True
    assert "Fuera del plan" in mapa["hertz"]["motivo"]
    # Un lote en 0 por techo arrastra su motivo real (no "COMPENSADO").
    assert "Techo" in mapa["b"]["motivo"]
    # Un lote normal con esquejes no lleva motivo.
    assert mapa["a"]["motivo"] == ""


# ----------------------------------------------------------------------------
# tope_material_cama_completa: cama completa con tolerancia despreciable (<=500)
# ----------------------------------------------------------------------------

CAP = 5200
UMBRAL = 500


def test_tope_completa_cama_con_faltante_despreciable():
    # Faltan <= 500 para la cama completa: se permite la cama (como la semana aprobada).
    assert tope_material_cama_completa(5100, CAP, UMBRAL) == 5200   # Yolanda: falta 100
    assert tope_material_cama_completa(4900, CAP, UMBRAL) == 5200   # Parisa: falta 300
    assert tope_material_cama_completa(4700, CAP, UMBRAL) == 5200   # falta 500 (limite exacto)
    assert tope_material_cama_completa(25500, CAP, UMBRAL) == 26000 # Aquarel Pink: falta 500
    assert tope_material_cama_completa(25700, CAP, UMBRAL) == 26000 # Melrose Dark: falta 300


def test_tope_no_completa_si_faltante_supera_umbral():
    # Falta > 500: no se completa la cama, se baja a la cama entera que si cabe.
    assert tope_material_cama_completa(4699, CAP, UMBRAL) == 0      # falta 501
    assert tope_material_cama_completa(11000, CAP, UMBRAL) == 10400 # 2 camas (falta 400 para 3)


def test_tope_sin_material_es_cero():
    assert tope_material_cama_completa(0, CAP, UMBRAL) == 0
    assert tope_material_cama_completa(-10, CAP, UMBRAL) == 0
