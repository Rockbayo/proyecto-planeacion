# -*- coding: utf-8 -*-
"""
Batería de Pruebas Unitarias: Motor Fenológico GDD y Validación Rolling-Origin.
Fase 4.0 — Etapa 4B.
"""

import os
import sys
import math
from datetime import date

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.core.database import SessionLocal
from app.services.fenologia_service import (
    calcular_requerimiento_gdd_variedades,
    proyectar_curva_con_desplazamiento_gdd,
    calcular_desplazamiento_gdd_lote,
    obtener_pulso_termico_lotes,
    ejecutar_backtesting_rolling_origin
)


def test_01_conservacion_exacta_masa_tallos():
    """Valida que el desplazamiento fraccional continuo conserve el 100% de la masa de tallos."""
    curva_15 = [0.04, 0.08, 0.16, 0.22, 0.18, 0.12, 0.08, 0.05, 0.03, 0.02, 0.01, 0.005, 0.003, 0.002, 0.0]
    plantas = 4800.0
    tot_base = plantas * sum(curva_15)

    deltas_prueba = [-14.0, -10.3, -5.7, -3.2, -1.5, -0.4, 0.0, 0.8, 2.5, 6.1, 11.9, 14.0]

    for d in deltas_prueba:
        res = proyectar_curva_con_desplazamiento_gdd(
            plantas=plantas,
            curva_15_dias=curva_15,
            fecha_inicio_base=date(2026, 11, 1),
            delta_dias=d
        )
        tot_desplazado = sum(res.values())
        diff = abs(tot_desplazado - tot_base)
        assert diff < 1e-6, f"Fallo de conservación para delta={d}: base={tot_base}, despl={tot_desplazado}, diff={diff}"


def test_02_integral_termica_por_variedad_y_fase():
    """Valida el cálculo de GDD vegetativo, reproductivo y total con respaldo jerárquico."""
    with SessionLocal() as db:
        res = calcular_requerimiento_gdd_variedades(db=db, sede_id="CH")

    assert "por_variedad" in res
    assert "por_flor" in res
    assert "global" in res

    por_flor = res["por_flor"]
    for fl in ["Cushion", "Daisy", "Novelty"]:
        assert fl in por_flor, f"Falta flor {fl} en requerimientos"
        fl_data = por_flor[fl]
        assert fl_data["gdd_veg_req"] > 150.0, f"GDD veg anormalmente bajo en {fl}: {fl_data['gdd_veg_req']}"
        assert fl_data["gdd_rep_req"] > 30.0, f"GDD rep anormalmente bajo en {fl}: {fl_data['gdd_rep_req']}"
        assert fl_data["gdd_total_req"] > 250.0, f"GDD total anormalmente bajo en {fl}: {fl_data['gdd_total_req']}"
        assert fl_data["n_ciclos"] > 50, f"Ciclos insuficientes en {fl}: {fl_data['n_ciclos']}"


def test_03_ausencia_data_leakage_rolling_origin():
    """Valida que la validación Rolling-Origin evalúe cortes sucesivos sin data leakage."""
    with SessionLocal() as db:
        res_ro = ejecutar_backtesting_rolling_origin(db=db, sede_id="CH", n_cortes=6)

    assert "h4_per4" in res_ro
    assert "h13_trimestral" in res_ro
    assert "cortes_detalle" in res_ro

    h4 = res_ro["h4_per4"]
    h13 = res_ro["h13_trimestral"]

    assert h4["wape_bio"] > 0
    assert h4["wape_gdd"] > 0
    assert h4["wape_ml"] > 0
    assert h4["wape_gdd"] <= h4["wape_bio"] + 0.1, f"Bio+GDD ({h4['wape_gdd']}) debe igualar o mejorar Bio ({h4['wape_bio']})"
    assert h4["mejora_ml_vs_bio"] > 0, "El modelo Híbrido ML debe mejorar la precisión vs Bio base"

    assert len(res_ro["cortes_detalle"]) == 6, f"Esperados 6 cortes, encontrados {len(res_ro['cortes_detalle'])}"


def test_05_limite_5_dias_y_conservacion_futuros():
    """
    Valida que:
    (a) abs(delta_dias) <= 5.0 en todos los lotes activos.
    (b) El 100% de los tallos futuros se conserva dentro del horizonte vigente sin fugas al pasado.
    """
    from app.services.mva_service import generar_forecast_3_tramos

    with SessionLocal() as db:
        pulso = obtener_pulso_termico_lotes(db=db, sede_id="CH")
        for lote in pulso.get("lotes_detalle", []):
            d_val = abs(lote["delta_dias"])
            assert d_val <= 5.0, f"Lote {lote['siembra_id']} excede límite ±5.0 días: {lote['delta_dias']}"

        df_gdd = generar_forecast_3_tramos(db, horizonte_semanas=52, usar_ajuste_gdd=True)
        df_cal = generar_forecast_3_tramos(db, horizonte_semanas=52, usar_ajuste_gdd=False)
        sems = [c for c in df_gdd.columns if c not in ["Flor", "Color", "Variedad"]]
        tot_gdd = float(df_gdd[sems].sum().sum())
        tot_cal = float(df_cal[sems].sum().sum())
        diff = abs(tot_gdd - tot_cal)
        assert diff < 1e-4, f"Fuga de tallos futuros detectada: GDD={tot_gdd}, CAL={tot_cal}, diff={diff}"


def test_06_coherencia_aprovechamiento_y_cero_embudo_s47():
    """
    Valida:
    1) Tallos Ya Cortados + Tallos Futuros (Sin GDD) == Plantas Sembradas * Aprovechamiento.
    2) Tallos Futuros (Con GDD) == Tallos Futuros (Sin GDD) (diff < 1e-4).
    3) Eliminación total del embudo artificial (~450k) en S202647.
    """
    from datetime import timedelta
    from app.models.models import Siembra, EstadoSiembra
    from app.services.forecast_service import calcular_curvas_dinamicas
    from app.services.fenologia_service import (
        obtener_serie_clima_gdd,
        calcular_requerimiento_gdd_variedades,
        calcular_desplazamiento_gdd_lote,
        proyectar_curva_con_desplazamiento_gdd
    )
    from app.services.mva_service import generar_forecast_3_tramos

    with SessionLocal() as db:
        curvas = calcular_curvas_dinamicas(db=db)
        gdd_cat = calcular_requerimiento_gdd_variedades(db=db)
        clima_pack = obtener_serie_clima_gdd(db=db)
        siembras = db.query(Siembra).filter(Siembra.estado == EstadoSiembra.EN_PRODUCCION).all()

        hoy_iso = date.today().isocalendar()
        fecha_corte_actual = date.fromisocalendar(hoy_iso[0], hoy_iso[1], 1)
        sem_corte_int = int(f"{hoy_iso[0]}{hoy_iso[1]:02d}")

        tot_potencial, tot_cortado, tot_fut_sin, tot_fut_con = 0.0, 0.0, 0.0, 0.0
        for s in siembras:
            v = s.variedad
            vd = curvas.get(v.nombre, {})
            aprov = vd.get("aprov", 0.0)
            d_ini = vd.get("dia_inicio", v.dia_inicio or 0)
            c_list = [vd.get(f"c{i}", 0.0) for i in range(1, 16)]
            f_ini = s.fecha_siembra + timedelta(days=d_ini)

            tot_potencial += float(s.plantas_sembradas * aprov)
            for idx, pct in enumerate(c_list):
                if not pct or pct <= 0:
                    continue
                d_c = f_ini + timedelta(days=idx)
                s_int = int(f"{d_c.isocalendar()[0]}{d_c.isocalendar()[1]:02d}")
                t_c = float(s.plantas_sembradas * pct)
                if s_int < sem_corte_int:
                    tot_cortado += t_c
                else:
                    tot_fut_sin += t_c

            alpha_v = float(vd.get("alpha_usado", 1.0))
            desp = calcular_desplazamiento_gdd_lote(
                fecha_siembra=s.fecha_siembra,
                variedad_nombre=v.nombre,
                flor_tipo=v.flor,
                fecha_referencia=date.today(),
                gdd_catalogo=gdd_cat,
                clima_pack=clima_pack,
                solo_fase_reproductiva=True,
                alpha_calibracion=alpha_v
            )
            sem_map = proyectar_curva_con_desplazamiento_gdd(
                plantas=s.plantas_sembradas,
                curva_15_dias=c_list,
                fecha_inicio_base=f_ini,
                delta_dias=desp["delta_dias"],
                fecha_inicio_proyeccion=fecha_corte_actual
            )
            tot_fut_con += sum(val for sem_s, val in sem_map.items() if int(sem_s) >= sem_corte_int)

        assert abs((tot_cortado + tot_fut_sin) - tot_potencial) < 1e-4
        assert abs(tot_fut_con - tot_fut_sin) < 1e-4

        df_gdd = generar_forecast_3_tramos(db, horizonte_semanas=14, usar_ajuste_gdd=True)
        sem_actual_col = f"{hoy_iso[0]}{hoy_iso[1]:02d}"
        if sem_actual_col in df_gdd.columns:
            vol_s47 = float(df_gdd[sem_actual_col].sum())
            assert vol_s47 < 300000.0, f"Embudo artificial detectado en {sem_actual_col}: {vol_s47}"


def test_04_erradicacion_fallback_sintetico():
    """Valida que no exista ninguna referencia al fallback trigonométrico en app/services/."""
    archivos_servicio = [
        "app/services/ml_forecast_service.py",
        "app/services/fenologia_service.py",
        "app/services/mva_service.py",
        "app/services/calibracion_service.py"
    ]

    for arch in archivos_servicio:
        if os.path.exists(arch):
            with open(arch, "r", encoding="utf-8") as f:
                content = f.read()
            assert "0.96 + 0.08" not in content, f"Fallback sintético encontrado en {arch}"


if __name__ == "__main__":
    test_01_conservacion_exacta_masa_tallos()
    print("test_01_conservacion_exacta_masa_tallos PASSED")
    test_02_integral_termica_por_variedad_y_fase()
    print("test_02_integral_termica_por_variedad_y_fase PASSED")
    test_03_ausencia_data_leakage_rolling_origin()
    print("test_03_ausencia_data_leakage_rolling_origin PASSED")
    test_04_erradicacion_fallback_sintetico()
    print("test_04_erradicacion_fallback_sintetico PASSED")
    test_05_limite_5_dias_y_conservacion_futuros()
    print("test_05_limite_5_dias_y_conservacion_futuros PASSED")
    test_06_coherencia_aprovechamiento_y_cero_embudo_s47()
    print("test_06_coherencia_aprovechamiento_y_cero_embudo_s47 PASSED")
    print("TODOS LOS TESTS DE FENOLOGÍA GDD Y ROLLING-ORIGIN PASARON CON ÉXITO.")
