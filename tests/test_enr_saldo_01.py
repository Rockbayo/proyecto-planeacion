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

def test_plan_maestro_excluye_extemporaneos():
    lotes = [
        {'Variedad': 'A', 'Esquejes_Meta_Plan': 41600, 'Es_Extemporaneo': False},
        {'Variedad': 'B', 'Esquejes_Meta_Plan': 15600, 'Es_Extemporaneo': False},
        # Extemporaneo (Hertz): no fija Esquejes_Meta_Plan y NO debe sumar al plan.
        {'Variedad': 'Hertz', 'Esquejes': 5200, 'Es_Extemporaneo': True},
    ]
    assert total_esquejes_plan_maestro(lotes) == 41600 + 15600


def test_plan_maestro_lista_vacia():
    assert total_esquejes_plan_maestro([]) == 0
    assert total_esquejes_plan_maestro(None) == 0
