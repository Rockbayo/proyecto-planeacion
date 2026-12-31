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
    AREA_BLOQUE_07_PROVISIONAL,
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
        assert res_gen["total"] in (1168, 1176), f"Esperadas 1168 o 1176 camas (con B07), encontradas {res_gen['total']}"

        df = obtener_maestro_camas_df(db)
        assert len(df) == res_gen["total"], f"DataFrame debe tener {res_gen['total']} filas, tiene {len(df)}"
        tiene_b07 = "07" in df["Bloque"].astype(str).values

        # 8 camas completas por nave; bloques 01-06 tienen 4 en A y 4 en B (B07 tiene 8 camas en A)
        for (blq, nv), grp in df.groupby(["Bloque", "Nave"]):
            assert len(grp) == 8, f"Bloque {blq} Nave {nv} debe tener 8 camas, tiene {len(grp)}"
            if str(blq) != "07":
                assert (grp["Lado"] == "A").sum() == 4
                assert (grp["Lado"] == "B").sum() == 4
            expected_area = AREA_BLOQUE_07_PROVISIONAL if str(blq) == "07" else AREA_ESTANDAR_POR_BLOQUE[blq]
            for _, r in grp.iterrows():
                num_cama = int(r["Cama"])
                if str(blq) != "07":
                    assert (num_cama - 1) // 4 + 1 == int(nv)
                    assert r["Cama_ID"] == f"{r['Cama']} {r['Lado']}"
                else:
                    assert r["Cama_ID"] == f"07-01-{r['Lado']}-{r['Cama']}"
                assert abs(float(r["Area_m2"]) - expected_area) < 1e-6

        res = obtener_resumen_maestro_camas(db, semana_corte="S202648")
        # Baja parcial en S202648: bajas programadas = ejecutadas + pendientes por ciclo. Se validan
        # RELACIONES por semana_baja/activa, no totales fijos ni qué camas son (seguirán pasando al
        # erradicar las pendientes, estén en el bloque/nave que estén).
        assert res["bajas_programadas"] == 48
        assert res["post_transicion"] == 1128
        assert res["bajas_programadas"] == res["bajas_ejecutadas"] + res["bajas_pendientes_por_ciclo"]
        assert res["total_activas"] == res["post_transicion"] + res["bajas_pendientes_por_ciclo"]
        print("test_01_jerarquia_maestro_camas_y_transicion PASSED")
    finally:
        db.close()


def test_02_estado_final_erradicadas_mantiene_relaciones(tmp_path):
    """Punto 4 / estado final: al erradicar las camas pendientes, las relaciones siguen cumpliéndose
    con bajas_pendientes_por_ciclo == 0. BD temporal con camas propias (no depende de las reales ni
    de qué bloque/nave son); el cálculo usa solo semana_baja y activa."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    eng = create_engine(
        f"sqlite:///{(tmp_path / 'maestro_final.db').as_posix()}",
        connect_args={"check_same_thread": False},
    )
    MaestroCamaFisica.__table__.create(bind=eng, checkfirst=True)
    Sess = sessionmaker(bind=eng, autoflush=False, autocommit=False)

    corte = "S202648"
    try:
        with Sess() as db:
            filas = []
            # 48 bajas en el corte, TODAS ya ejecutadas (las pendientes fueron erradicadas): activa=0.
            # Bloque sintético "BA" (no representa ningún bloque real); lo que importa es semana_baja/activa.
            for i in range(48):
                nave = str(i // 8 + 1).zfill(2); cama = str(i % 8 + 1).zfill(3); lado = "A" if i % 2 == 0 else "B"
                filas.append(MaestroCamaFisica(
                    sede="CH", bloque="BA", nave=nave, lado=lado, cama=cama,
                    cama_id=f"{cama} {lado}", area_m2=36.0, activa=0, semana_baja=corte,
                ))
            # 100 camas operativas vigentes (sin baja). Bloque sintético "BO".
            for i in range(100):
                nave = str(i // 8 + 1).zfill(2); cama = str(i % 8 + 1).zfill(3); lado = "A" if i % 2 == 0 else "B"
                filas.append(MaestroCamaFisica(
                    sede="CH", bloque="BO", nave=nave, lado=lado, cama=cama,
                    cama_id=f"{cama} {lado}", area_m2=36.0, activa=1, semana_baja=None,
                ))
            db.add_all(filas)
            db.commit()

            res = obtener_resumen_maestro_camas(db, semana_corte=corte)
            assert res["bajas_pendientes_por_ciclo"] == 0
            assert res["bajas_ejecutadas"] == 48
            assert res["bajas_programadas"] == 48
            # Mismas relaciones que en el estado parcial, ahora con pendientes = 0.
            assert res["bajas_programadas"] == res["bajas_ejecutadas"] + res["bajas_pendientes_por_ciclo"]
            assert res["total_activas"] == res["post_transicion"] + res["bajas_pendientes_por_ciclo"]
            assert res["total_activas"] == 100
            assert res["post_transicion"] == 100
        print("test_02_estado_final_erradicadas_mantiene_relaciones PASSED")
    finally:
        eng.dispose()


def test_02_ocupacion_fisica_exacta_850_camas_compartidas():
    db = SessionLocal()
    try:
        siembras = (
            db.query(Siembra)
            .options(joinedload(Siembra.ubicacion))
            .filter(Siembra.estado == EstadoSiembra.EN_PRODUCCION)
            .all()
        )
        assert len(siembras) > 0, "No se encontraron lotes en producción"

        fracs = calcular_fraccion_cama_lotes(siembras)
        total_camas_fisicas = round(sum(fracs.values()), 6)
        assert total_camas_fisicas > 0

        # Verificar que cada cama compartida sume 1.0 cama física
        camas_grp = {}
        for s in siembras:
            u = s.ubicacion
            b = str(u.bloque).replace(".0", "").strip().zfill(2)
            c = str(u.cama).replace(".0", "").strip().zfill(3)
            key = (b, str(u.lado).strip().upper(), c)
            camas_grp.setdefault(key, []).append(fracs[id(s)])

        compartidas = {k: v for k, v in camas_grp.items() if len(v) > 1}
        for k, v in compartidas.items():
            assert abs(sum(v) - 1.0) < 1e-4, f"Cama compartida {k} suma {sum(v)} != 1.0"

        occ = obtener_ocupacion_fisica_actual(db)
        assert abs(occ["camas_fisicas_ocupadas"] - total_camas_fisicas) < 1e-4
        assert 0.0 < occ["ocupacion_pct"] <= 120.0
        if not compartidas:
            try:
                import pytest
                pytest.skip("Snapshot actual sin camas compartidas (>1 lote/cama); paridad física verificada.")
            except ImportError:
                print("SKIP compartidas: snapshot actual sin camas compartidas; paridad física verificada.")
                return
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
        assert res_temp["San Valentin"]["plan"] > 0
        assert res_temp["Madres"]["plan"] > 0
        print(f"test_03_unificacion_plan_maestro_52w_m01_m03 PASSED (plan={res_m01['total_plan']:,.0f}, diff=0.0)")
    finally:
        db.close()


if __name__ == "__main__":
    test_01_jerarquia_maestro_camas_y_transicion()
    test_02_ocupacion_fisica_exacta_850_camas_compartidas()
    test_03_unificacion_plan_maestro_52w_m01_m03()
    print("TODOS LOS TESTS DE MAPA DE CAMAS Y OCUPACIÓN FÍSICA PASARON CON ÉXITO.")
