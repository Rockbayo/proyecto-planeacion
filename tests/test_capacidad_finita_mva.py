# -*- coding: utf-8 -*-
"""
Batería de Pruebas Unitarias: Capacidad Finita y Cumplimiento Histórico en Pedido MVA.
Fase 4.0 — Etapa 5.
"""

import os
import sys
from datetime import date, timedelta
import pandas as pd

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.services.capacidad_finita_service import (
    obtener_techo_camas_semana,
    semanas_ocupadas_por_ciclo,
    aplicar_capacidad_finita_pedido_mva,
    calcular_indice_cumplimiento_siembra
)
from app.core.database import SessionLocal


def test_01_transicion_estricta_techo_camas():
    """Valida la transición exacta de 1,168 a 1,120 camas a partir de S202648."""
    assert obtener_techo_camas_semana("S202646") == 1168
    assert obtener_techo_camas_semana("202647") == 1168
    assert obtener_techo_camas_semana("S202647") == 1168
    assert obtener_techo_camas_semana("202648") == 1120
    assert obtener_techo_camas_semana("S202648") == 1120
    assert obtener_techo_camas_semana("202701") == 1120


def test_02_bloqueo_ciclo_mas_3_dias_preparacion():
    """Valida que la cama quede bloqueada por dia_inicio + 15 días de corte + 3 días de preparación."""
    f_siem = date(2026, 11, 2)  # Lunes S202645
    # dia_inicio=70, duracion_corte=15, dias_prep=3 -> total 88 días
    sems_con_prep = semanas_ocupadas_por_ciclo(f_siem, dia_inicio=70, duracion_corte=15, dias_prep=3)
    sems_sin_prep = semanas_ocupadas_por_ciclo(f_siem, dia_inicio=70, duracion_corte=15, dias_prep=0)

    # Con 88 días (12 semanas y 4 días), debe cubrir al menos 13 semanas ISO
    assert len(sems_con_prep) >= 13, f"Esperadas >= 13 semanas ocupadas, obtenidas: {len(sems_con_prep)}"
    assert "202645" in sems_con_prep
    assert sems_con_prep[-1] >= sems_sin_prep[-1]


def test_03_tope_fisico_y_brecha_sin_capacidad():
    """
    Valida que cuando la demanda excede las camas libres bajo techo 1,120,
    la oferta ejecutable nunca excede el techo y se registra la brecha exacta sin capacidad.
    """
    # Simulamos semana S202650 (techo = 1,120) con 1,070 camas ya ocupadas -> sólo 50 camas libres
    camas_occ = {"202650": 1070.0}

    # Pedido de 100 camas (520,000 esquejes a 5,200/cama) con tasa de cumplimiento 0.90 -> 90 camas requeridas
    df_ped = pd.DataFrame([
        {
            "Variedad": "Celebrate",
            "Flor": "Daisy",
            "Color": "White",
            "Semana_Siembra": "202650",
            "Esquejes_Para_Siembra (Final)": 520000.0
        }
    ])
    tasa_map = {"celebrate": 0.90, "__global__": 0.90}

    class MockVar:
        def __init__(self, dia_ini, aprov):
            self.dia_inicio = dia_ini
            self.aprov_pp = aprov

    var_dict = {"celebrate": MockVar(70, 0.85)}
    curvas_din = {"Celebrate": {"dia_inicio": 70, "aprov": 0.85}}

    df_ejec, res = aplicar_capacidad_finita_pedido_mva(
        df_ped_fut=df_ped,
        camas_ocupadas=camas_occ,
        tasa_cumpl_map=tasa_map,
        var_dict=var_dict,
        curvas_dinamicas=curvas_din
    )

    assert res["tiene_brecha"] is True, "Debía detectarse brecha física de capacidad"
    # Requeridas ajustadas = 90 camas; Libres = 50 camas -> Faltantes = 40 camas
    assert abs(res["camas_faltantes"] - 40.0) < 0.2, f"Faltantes esperadas 40.0, obtenidas {res['camas_faltantes']}"
    # Esquejes ejecutables = 50 camas * 5,200 = 260,000
    esq_asig = float(df_ejec["Esquejes_Para_Siembra (Final)"].sum())
    assert abs(esq_asig - 260000.0) < 1.0, f"Esquejes asignados esperados 260,000, obtenidos {esq_asig}"
    # Tallos sin capacidad = 40 camas * 5,200 * 0.85 = 176,800
    assert abs(res["tallos_sin_capacidad"] - 176800) <= 10, f"Tallos sin cap esperados 176,800, obtenidos {res['tallos_sin_capacidad']}"


def test_04_indice_cumplimiento_acotado():
    """Valida que el índice histórico de cumplimiento esté estrictamente acotado entre 0.70 y 1.00."""
    with SessionLocal() as db:
        tasa_map = calcular_indice_cumplimiento_siembra(db)
    assert len(tasa_map) > 0
    for k, val in tasa_map.items():
        assert 0.70 <= val <= 1.00, f"Tasa fuera de rango [0.70, 1.00] para {k}: {val}"


def test_05_blindaje_dinamico_temporadas():
    """
    Valida que el blindaje dinámico leído desde el Módulo de Temporadas
    proteja al 100% las siembras de temporada (camas_faltantes_temporada == 0.0).
    """
    from app.services.mva_service import generar_forecast_3_tramos
    from app.services.capacidad_finita_service import obtener_semanas_cosecha_protegidas

    with SessionLocal() as db:
        sems_prot = obtener_semanas_cosecha_protegidas(db)
        assert len(sems_prot) > 0, "Deben cargarse semanas protegidas desde Módulo de Temporadas"

        df = generar_forecast_3_tramos(db, horizonte_semanas=52)
        cap = df.attrs.get("capacidad_finita", {})
        assert cap.get("camas_faltantes_temporada", 0.0) == 0.0, (
            f"Se perdieron camas de temporada protegida: {cap.get('camas_faltantes_temporada')}"
        )


if __name__ == "__main__":
    test_01_transicion_estricta_techo_camas()
    print("test_01_transicion_estricta_techo_camas PASSED")
    test_02_bloqueo_ciclo_mas_3_dias_preparacion()
    print("test_02_bloqueo_ciclo_mas_3_dias_preparacion PASSED")
    test_03_tope_fisico_y_brecha_sin_capacidad()
    print("test_03_tope_fisico_y_brecha_sin_capacidad PASSED")
    test_04_indice_cumplimiento_acotado()
    print("test_04_indice_cumplimiento_acotado PASSED")
    test_05_blindaje_dinamico_temporadas()
    print("test_05_blindaje_dinamico_temporadas PASSED")
    print("TODOS LOS TESTS DE CAPACIDAD FINITA MVA PASARON CON ÉXITO.")
