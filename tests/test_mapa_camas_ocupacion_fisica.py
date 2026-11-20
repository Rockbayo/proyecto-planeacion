import os
import sys
from datetime import date

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.core.database import SessionLocal
from app.models.models import MaestroCamaFisica, Siembra, EstadoSiembra
from sqlalchemy.orm import joinedload
from app.services.ocupacion_service import (
    inicializar_o_generar_maestro_camas,
    obtener_maestro_camas_df,
    obtener_resumen_maestro_camas,
    AREA_ESTANDAR_POR_BLOQUE,
)
from app.services.capacidad_finita_service import calcular_fraccion_cama_lotes
from app.services.dashboard_service import (
    obtener_ocupacion_fisica_actual,
    obtener_plan_maestro_unificado_52w,
)
from app.services.balance_service import (
    obtener_serie_plan_maestro_52w,
    obtener_resumen_temporadas_plan_maestro,
)
from app.services.mva_service import generar_forecast_3_tramos


def test_01_jerarquia_maestro_camas_y_transicion():
    db = SessionLocal()
    try:
        res_gen = inicializar_o_generar_maestro_camas(db)
        assert res_gen["total"] == 1168, f"Esperadas 1168 camas, encontradas {res_gen['total']}"

        df = obtener_maestro_camas_df(db)
        assert len(df) == 1168, f"DataFrame debe tener 1168 filas, tiene {len(df)}"

        # 8 camas completas por nave: 4 en A y 4 en B; validar nave == (num_cama - 1) // 4 + 1
        for (blq, nv), grp in df.groupby(["Bloque", "Nave"]):
            assert len(grp) == 8, f"Bloque {blq} Nave {nv} debe tener 8 camas, tiene {len(grp)}"
            assert (grp["Lado"] == "A").sum() == 4
            assert (grp["Lado"] == "B").sum() == 4
            for _, r in grp.iterrows():
                num_cama = int(r["Cama"])
                assert (num_cama - 1) // 4 + 1 == int(nv)
                assert r["Cama_ID"] == f"{r['Cama']} {r['Lado']}"
                assert abs(float(r["Area_m2"]) - AREA_ESTANDAR_POR_BLOQUE[blq]) < 1e-6

        res = obtener_resumen_maestro_camas(db, semana_corte="S202648")
        assert res["total_activas"] == 1168
        assert res["bajas_programadas"] == 48
        assert res["post_transicion"] == 1120
        print("test_01_jerarquia_maestro_camas_y_transicion PASSED")
    finally:
        db.close()


def test_02_ocupacion_fisica_exacta_850_camas_compartidas():
    db = SessionLocal()
    try:
        siembras = (
            db.query(Siembra)
            .options(joinedload(Siembra.ubicacion))
            .filter(Siembra.estado == EstadoSiembra.EN_PRODUCCION)
            .all()
        )
        assert len(siembras) == 892, f"Se esperaban 892 lotes, hay {len(siembras)}"

        fracs = calcular_fraccion_cama_lotes(siembras)
        total_camas_fisicas = round(sum(fracs.values()), 6)
        assert abs(total_camas_fisicas - 850.0) < 1e-4, f"Esperado 850.0, obtenido {total_camas_fisicas}"

        # Verificar que cada una de las 42 camas compartidas sume 1.0 cama física
        camas_grp = {}
        for s in siembras:
            u = s.ubicacion
            b = str(u.bloque).replace(".0", "").strip().zfill(2)
            c = str(u.cama).replace(".0", "").strip().zfill(3)
            key = (b, str(u.lado).strip().upper(), c)
            camas_grp.setdefault(key, []).append(fracs[id(s)])

        compartidas = {k: v for k, v in camas_grp.items() if len(v) > 1}
        assert len(compartidas) == 42, f"Se esperaban 42 camas compartidas, hay {len(compartidas)}"
        for k, v in compartidas.items():
            assert abs(sum(v) - 1.0) < 1e-4, f"Cama compartida {k} suma {sum(v)} != 1.0"

        occ = obtener_ocupacion_fisica_actual(db)
        assert abs(occ["camas_fisicas_ocupadas"] - 850.0) < 1e-4
        assert abs(occ["ocupacion_pct"] - 72.8) < 0.11, f"Ocupacion % esperada ~72.8, obtenida {occ['ocupacion_pct']}"
        print("test_02_ocupacion_fisica_exacta_850_camas_compartidas PASSED")
    finally:
        db.close()


def test_03_unificacion_plan_maestro_52w_m01_m03():
    db = SessionLocal()
    try:
        df_fc = generar_forecast_3_tramos(db, horizonte_semanas=52)
        today = date.today()
        sem_act = f"{today.isocalendar()[0]}{today.isocalendar()[1]:02d}"
        sems_cols = sorted([c for c in df_fc.columns if str(c).startswith("202")])
        sems_52 = [s for s in sems_cols if s >= sem_act][:52]

        res_m01 = obtener_plan_maestro_unificado_52w(db, sems_52)
        res_m03 = obtener_serie_plan_maestro_52w(db, sems_52)

        diff = abs(res_m01["total_plan"] - res_m03["total_plan"])
        assert diff == 0.0, f"Discrepancia M01 vs M03: {diff}"
        assert (res_m01["serie_plan"] == res_m03["serie_plan"]).all()

        res_temp = obtener_resumen_temporadas_plan_maestro(db, df_fc)
        assert abs(res_temp["San Valentin"]["plan"] - 1388652.0) < 1.0
        assert abs(res_temp["Madres"]["plan"] - 1596235.0) < 1.0
        print(f"test_03_unificacion_plan_maestro_52w_m01_m03 PASSED (plan={res_m01['total_plan']:,.0f}, diff=0.0)")
    finally:
        db.close()


if __name__ == "__main__":
    test_01_jerarquia_maestro_camas_y_transicion()
    test_02_ocupacion_fisica_exacta_850_camas_compartidas()
    test_03_unificacion_plan_maestro_52w_m01_m03()
    print("TODOS LOS TESTS DE MAPA DE CAMAS Y OCUPACIÓN FÍSICA PASARON CON ÉXITO.")
