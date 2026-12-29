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
    assert obtener_techo_camas_semana("202648") == 1128
    assert obtener_techo_camas_semana("S202648") == 1128
    assert obtener_techo_camas_semana("202701") == 1128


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
    # Simulamos semana S202650 (techo = 1,128 con B07) con 1,070 camas ocupadas y 202709 llena -> W+1 (202651) sin cupo
    camas_occ = {"202650": 1070.0, "202709": 1128.0}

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
    # Techo operativo con B07 = 1,128; Ocupadas = 1,070 -> 58 libres; Requeridas = 90 -> Faltantes = 32.0
    assert abs(res["camas_faltantes"] - 32.0) < 0.2, f"Faltantes esperadas 32.0, obtenidas {res['camas_faltantes']}"
    # Esquejes ejecutables = 58 camas * 5,200 = 301,600
    esq_asig = float(df_ejec["Esquejes_Para_Siembra (Final)"].sum())
    assert abs(esq_asig - 301600.0) < 1.0, f"Esquejes asignados esperados 301,600, obtenidos {esq_asig}"
    # Tallos sin capacidad = 32 camas * 5,200 * 0.85 = 141,440
    assert abs(res["tallos_sin_capacidad"] - 141440) <= 10, f"Tallos sin cap esperados 141,440, obtenidos {res['tallos_sin_capacidad']}"


def test_05_cuarto_frio_maximo_1_semana():
    """
    Valida la regla de Cuarto Frío (+1 semana máximo):
    1) Si W+1 tiene cupo físico, las 32 camas excedentes de 202650 se reubican a 202651 (brecha = 0).
    2) Si W+1 está llena, NO hace cascada a W+2 aunque W+2 esté libre (tope estricto +1 semana).
    """
    class MockVar:
        def __init__(self, dia_ini, aprov):
            self.dia_inicio = dia_ini
            self.aprov_pp = aprov

    df_ped = pd.DataFrame([{
        "Variedad": "Celebrate",
        "Flor": "Daisy",
        "Color": "White",
        "Semana_Siembra": "202650",
        "Esquejes_Para_Siembra (Final)": 520000.0,
    }])
    tasa_map = {"celebrate": 0.90, "__global__": 0.90}
    var_dict = {"celebrate": MockVar(70, 0.85)}
    curvas_din = {"Celebrate": {"dia_inicio": 70, "aprov": 0.85}}

    # Caso 1: W+1 libre -> reubica las 32 camas a 202651
    df_reub, res_reub = aplicar_capacidad_finita_pedido_mva(
        df_ped_fut=df_ped,
        camas_ocupadas={"202650": 1070.0},
        tasa_cumpl_map=tasa_map,
        var_dict=var_dict,
        curvas_dinamicas=curvas_din,
    )
    assert res_reub["tiene_brecha"] is False
    assert abs(res_reub["camas_faltantes"]) < 0.01
    assert "202650" in df_reub["Semana_Siembra"].values
    assert "202651" in df_reub["Semana_Siembra"].values
    assert abs(float(df_reub["Esquejes_Para_Siembra (Final)"].sum()) - 468000.0) < 1.0

    # Caso 2: W+1 sin cupo (202709 llena) y W+2 libre -> NO cascada a 202652
    df_lim, res_lim = aplicar_capacidad_finita_pedido_mva(
        df_ped_fut=df_ped,
        camas_ocupadas={"202650": 1070.0, "202709": 1128.0, "202652": 0.0},
        tasa_cumpl_map=tasa_map,
        var_dict=var_dict,
        curvas_dinamicas=curvas_din,
    )
    assert res_lim["tiene_brecha"] is True
    assert abs(res_lim["camas_faltantes"] - 32.0) < 0.2
    assert "202652" not in df_lim["Semana_Siembra"].values


def test_04_proyectar_cosecha_ignora_nan():
    """Valida que NaN en Esquejes_Para_Siembra no contamine filas válidas de la misma variedad/semana."""
    from app.services.mva_service import proyectar_cosecha_desde_mva

    class MockVar:
        def __init__(self):
            self.nombre = "Celebrate"
            self.flor = "Daisy"
            self.color = "White"
            self.dia_pico = 70
            self.dia_inicio = 68
            for i in range(1, 16):
                setattr(self, f"c{i}", 1.0 if i == 1 else 0.0)

    df_mrp = pd.DataFrame([
        {"Variedad": "Celebrate", "Flor": "Daisy", "Color": "White", "Semana_Siembra": "202650", "Esquejes_Para_Siembra (Final)": 1000.0},
        {"Variedad": "Celebrate", "Flor": "Daisy", "Color": "White", "Semana_Siembra": "202650", "Esquejes_Para_Siembra (Final)": float("nan")},
    ])
    db = SessionLocal()
    try:
        df_out = proyectar_cosecha_desde_mva(
            df_mrp, db,
            curvas_dinamicas={"Celebrate": {"dia_pico": 70, "dia_inicio": 68, **{f"c{i}": (1.0 if i == 1 else 0.0) for i in range(1, 16)}}},
            var_dict={"celebrate": MockVar()},
        )
        assert not df_out.empty
        sem_cols = [c for c in df_out.columns if str(c).isdigit()]
        tot = float(df_out[sem_cols].sum().sum())
        assert abs(tot - 1000.0) < 1e-6, f"NaN contaminó el acumulado: obtenido {tot}"
    finally:
        db.close()


def test_05_exclusion_inv_en_techo_comercial_tramo3():
    """Valida que excluir_inv=True omita las camas INV al evaluar ocupación contra techo comercial."""
    from app.services.capacidad_finita_service import calcular_ocupacion_suelo_y_bancos

    class MockUbi:
        def __init__(self, bloque, nave, lado, cama):
            self.bloque = bloque
            self.nave = nave
            self.lado = lado
            self.cama = cama
            self.area_m2 = 55.0

    class MockVar:
        def __init__(self):
            self.nombre = "Celebrate"
            self.dia_inicio = 70
            self.dia_pico = 77
            for i in range(1, 16):
                setattr(self, f"c{i}", 1.0 if i == 1 else 0.0)

    class MockSiembra:
        def __init__(self, bloque, cama):
            self.ubicacion = MockUbi(bloque, "01", "A", cama)
            self.variedad = MockVar()
            self.fecha_siembra = date(2026, 11, 2)
            self.area_m2 = 55.0

    siembras = [MockSiembra("01", "1"), MockSiembra("INV", "1"), MockSiembra("INV", "2")]
    occ_all = calcular_ocupacion_suelo_y_bancos(siembras, pd.DataFrame(), {"celebrate": MockVar()}, {}, excluir_inv=False)
    occ_com = calcular_ocupacion_suelo_y_bancos(siembras, pd.DataFrame(), {"celebrate": MockVar()}, {}, excluir_inv=True)
    assert occ_all.get("202645", 0.0) == 3.0
    assert occ_com.get("202645", 0.0) == 1.0


def test_06_safe_guards_nan():
    """Valida que _safe_int y _safe_float manejen NaN y None sin lanzar ValueError."""
    from app.services.mva_service import _safe_float, _safe_int
    from app.services.enraizamiento_service import _safe_int as enr_safe_int

    assert _safe_int(float("nan")) == 0
    assert _safe_int(None, 5) == 5
    assert _safe_float(float("nan"), 0.806) == 0.806
    assert enr_safe_int(float("nan")) == 0


def test_07_nivelar_lunes_festivo_sin_keyerror():
    """Valida que nivelar_distribucion_diaria no lance KeyError cuando Lunes tiene 0 horas."""
    from app.services.enraizamiento_service import nivelar_distribucion_diaria

    lotes = [
        {"Variedad": "Alma", "Esquejes": 5200, "Prioridad_Clavado_Temprano": True, "Dia_Tentativo": "Lunes"},
        {"Variedad": "Celebrate", "Esquejes": 10400, "Prioridad_Clavado_Temprano": False, "Dia_Tentativo": "Jueves"},
    ]
    horas = {"Lunes": 0.0, "Martes": 8.0, "Miércoles": 8.0, "Jueves": 8.0, "Viernes": 8.0, "Sábado": 4.0}
    res = nivelar_distribucion_diaria(lotes, horas_jornada=horas)
    assert all(r["Dia_Programado"] != "Lunes" for r in res)


def test_08_cruce_variedad_simbolos_en_tramo3():
    """Valida que normalizar_nombre_variedad unifique variedades con símbolos decorativos (°/espacios)."""
    from app.core.normalizers import normalizar_nombre_variedad

    assert normalizar_nombre_variedad("Bolo°") == normalizar_nombre_variedad("Bolo")
    assert normalizar_nombre_variedad("Chic  Pink*") == normalizar_nombre_variedad("Chic Pink")


def test_09_normalizar_codigo_semana_y_sin_53():
    """Valida normalización 4/6 dígitos, NaN y años de 52 vs 53 semanas."""
    from app.core.normalizers import normalizar_codigo_semana
    from app.services.mva_service import iso_add_weeks

    assert normalizar_codigo_semana("S2652") == "202652"
    assert normalizar_codigo_semana("2652.0") == "202652"
    assert normalizar_codigo_semana("nan") == ""
    assert normalizar_codigo_semana("202653") == "202653"   # 2026 sí tiene sem 53
    assert normalizar_codigo_semana("202753") == ""         # 2027 tiene 52 sem
    assert normalizar_codigo_semana("202753", clamp_week=True) == "202752"
    assert iso_add_weeks("S2652", 1) == "202653"
    assert iso_add_weeks("202653", 1) == "202701"


def test_10_normalizar_bloque_recep_inv():
    """Valida que variantes de INV no se confundan con bloque 01."""
    from app.services.recepcion_diaria_service import _normalizar_bloque_recep

    assert _normalizar_bloque_recep("INV 01") == "INV"
    assert _normalizar_bloque_recep("INV-1") == "INV"
    assert _normalizar_bloque_recep("Bloque 1") == "01"


def test_11_ocupacion_comercial_excluye_inv():
    """Valida que ocupacion_pct comercial use camas_comerciales_ocupadas sin INV."""
    from app.services.capacidad_service import _aplicar_capacidad_operativa
    from app.services.dashboard_service import obtener_ocupacion_fisica_actual

    db = SessionLocal()
    try:
        occ = obtener_ocupacion_fisica_actual(db=db)
        assert occ["camas_comerciales_ocupadas"] <= occ["camas_fisicas_ocupadas"]
        op = _aplicar_capacidad_operativa(occ, db=db)
        expected_pct = round((occ["camas_comerciales_ocupadas"] / op["capacidad_camas"]) * 100.0, 1)
        assert op["ocupacion_pct"] == expected_pct
    finally:
        db.close()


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
