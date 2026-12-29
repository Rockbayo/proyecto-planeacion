"""Pruebas aisladas del Simulador What-If: regla 2 vs 3 tramos, Contingencia MVA y Arranque/Fitosanitario."""
from datetime import date
from contextlib import contextmanager
from unittest.mock import patch

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from api.main import app
from app.core.config_provider import invalidate_config_cache
from app.core.database import Base, get_db
from app.models.config_models import EspecieCultivoConfig, OperacionGobernanzaConfig, SedeConfig, TenantBrandConfig
from app.models.models import DistribucionMVA, EstadoSiembra, Siembra, Ubicacion, Variedad


@pytest.fixture()
def isolated_whatif(tmp_path):
    def _make_env(tipo_cultivo: str = "ciclo_corto"):
        db_file = tmp_path / f"whatif_{tipo_cultivo}.db"
        eng = create_engine(f"sqlite:///{db_file.as_posix()}", connect_args={"check_same_thread": False})
        Base.metadata.create_all(bind=eng)
        SessionTest = sessionmaker(autocommit=False, autoflush=False, bind=eng)

        with SessionTest() as db:
            db.add(TenantBrandConfig(nombre_comercial="Finca WhatIf"))
            db.add(OperacionGobernanzaConfig())
            db.add(SedeConfig(
                codigo="CH",
                nombre="Finca Simulador",
                tipo_cultivo=tipo_cultivo,
                camas_comerciales_actual=200.0,
                camas_comerciales_reducida=200.0,
                area_productiva_actual_m2=7200.0,
                area_productiva_reducida_m2=7200.0,
                activa=True,
            ))
            if tipo_cultivo == "perenne":
                db.add(EspecieCultivoConfig(nombre="Rosa", tipo_ciclo="perenne", dias_ciclo=120, activa=True))
                db.add(EspecieCultivoConfig(nombre="Alstroemeria", tipo_ciclo="perenne", dias_ciclo=140, activa=True))
            else:
                db.add(EspecieCultivoConfig(nombre="Daisy", tipo_ciclo="ciclo_corto", dias_ciclo=84, activa=True))
                db.add(Variedad(
                    nombre="Phoenix Eagle", flor="Daisy", color="Red",
                    dias_ciclo=84, aprov_pp=0.85, corte_luz=16, activo=True, c1=1.0,
                ))
                db.add(Variedad(
                    nombre="Redbone", flor="Daisy", color="Red",
                    dias_ciclo=91, aprov_pp=0.92, corte_luz=18, activo=False, c1=1.0,
                ))
                db.add(DistribucionMVA(
                    finca="ALL", temporada="EVERYDAY", flor="Daisy", color="Red",
                    variedad_nombre="Phoenix Eagle", porcentaje=1.0,
                ))
            db.commit()

        def _override_get_db():
            db = SessionTest()
            try:
                yield db
            finally:
                db.close()

        @contextmanager
        def _override_uow(_sede_id="CH"):
            db = SessionTest()
            try:
                yield db
                db.commit()
            finally:
                db.close()

        app.dependency_overrides[get_db] = _override_get_db
        invalidate_config_cache()
        auth_payload = {"sub": "test_admin", "rol": "Super Admin", "sede_codigo": "ALL", "jti": "wi-jti"}
        return eng, _override_uow, auth_payload

    yield _make_env
    app.dependency_overrides.clear()
    invalidate_config_cache()


def _mock_m03_base(df_fc: pd.DataFrame, sems: list[str]):
    return {"df_fc": df_fc, "sems_h": sems}


def test_sede_perenne_2_tramos_y_especies_dinamicas(isolated_whatif):
    eng, uow, auth_payload = isolated_whatif("perenne")
    sems = [f"2027{i:02d}" for i in range(1, 21)]
    df_fc = pd.DataFrame([
        {"Flor": "Rosa", **{s: 1000.0 for s in sems}},
        {"Flor": "Alstroemeria", **{s: 500.0 for s in sems}},
    ])
    df_fc.attrs["tramos"] = {"sems_t1": sems[:8], "sems_t2": sems[8:12], "sems_t3": sems[12:]}

    try:
        with (
            patch("app.core.auth.decode_access_token", return_value=auth_payload),
            patch("app.core.auth.verify_active_session_jti", return_value=True),
            patch("app.core.database.unit_of_work", uow),
            patch("api.routers.m01_m03_router._obtener_m03_base", return_value=_mock_m03_base(df_fc, sems)),
            patch("api.routers.m01_m03_router.obtener_serie_plan_maestro_52w", return_value={"serie_plan": [1500.0] * len(sems)}),
        ):
            client = TestClient(app)
            r_op = client.get("/api/simulador/whatif/opciones", headers={"Authorization": "Bearer t"})
            assert r_op.status_code == 200
            ctx = r_op.json()["contexto_sede"]
            assert ctx["es_perenne"] is True
            assert ctx["num_tramos"] == 2
            assert ctx["especies_activas"] == ["Rosa", "Alstroemeria"]

            r_sim = client.post(
                "/api/simulador/whatif",
                json={"tipo_escenario": "clima_capacidad", "horizonte": 20, "mix_flor_deltas": {"rosa": 20}},
                headers={"Authorization": "Bearer t"},
            )
            assert r_sim.status_code == 200
            d = r_sim.json()
            assert d["contexto_sede"]["num_tramos"] == 2
            tramos_usados = {r["tramo"] for r in d["serie"]}
            assert tramos_usados == {"T1 Campo / Siembras", "T2 Pedidos / Plan"}
            assert all("Enraizamiento" not in t for t in tramos_usados)
            flores = {f["flor"]: f for f in d["por_flor"]}
            assert "Rosa" in flores and "Alstroemeria" in flores
            assert flores["Rosa"]["simulada"] > flores["Rosa"]["base"]
    finally:
        eng.dispose()


def test_contingencia_mva_phoenix_eagle_a_redbone(isolated_whatif):
    eng, uow, auth_payload = isolated_whatif("ciclo_corto")
    sems = [f"2027{i:02d}" for i in range(1, 21)]
    df_fc = pd.DataFrame([
        {"Flor": "Daisy", "Variedad": "Phoenix Eagle", **{s: 1000.0 for s in sems}},
    ])
    df_fc.attrs["tramos"] = {"sems_t1": sems[:8], "sems_t2": sems[8:12], "sems_t3": sems[12:]}

    try:
        with (
            patch("app.core.auth.decode_access_token", return_value=auth_payload),
            patch("app.core.auth.verify_active_session_jti", return_value=True),
            patch("app.core.database.unit_of_work", uow),
            patch("api.routers.m01_m03_router._obtener_m03_base", return_value=_mock_m03_base(df_fc, sems)),
            patch("api.routers.m01_m03_router.obtener_serie_plan_maestro_52w", return_value={"serie_plan": [1000.0] * len(sems)}),
        ):
            client = TestClient(app)
            r = client.post(
                "/api/simulador/whatif",
                json={
                    "tipo_escenario": "contingencia_mva",
                    "horizonte": 20,
                    "temporada": "EVERYDAY",
                    "grupo_color": "Daisy · Red",
                    "variedad_saliente": "Phoenix Eagle",
                    "variedad_entrante": "Redbone",
                    "pct_reemplazo": 100,
                },
                headers={"Authorization": "Bearer t"},
            )
            assert r.status_code == 200, r.text
            d = r.json()
            ct = d["comparativo_tecnico"]
            assert ct["status_entrante"] == "BackUp"
            assert ct["delta_dias_ciclo"] == 7.0
            assert ct["delta_aprovechamiento_pct"] == 7.0
            assert ct["delta_dias_luces"] == 2
            assert ct["delta_productividad_m2"] > 0
            assert d["impacto_sop"]["delta_camas_requeridas"] < 0
            assert d["impacto_sop"]["delta_esquejes_propagacion"] < 0
            assert d["mva_propuesta"]["variedad_entrante"] == "Redbone"
    finally:
        eng.dispose()


def test_arranque_anticipado_y_resiembra(isolated_whatif):
    eng, uow, auth_payload = isolated_whatif("ciclo_corto")
    sems = [f"2027{i:02d}" for i in range(1, 25)]
    df_fc = pd.DataFrame([
        {"Flor": "Daisy", "Variedad": "Phoenix Eagle", **{s: 20000.0 for s in sems}},
    ])
    df_fc.attrs["tramos"] = {"sems_t1": sems[:8], "sems_t2": sems[8:12], "sems_t3": sems[12:]}

    try:
        with (
            patch("app.core.auth.decode_access_token", return_value=auth_payload),
            patch("app.core.auth.verify_active_session_jti", return_value=True),
            patch("app.core.database.unit_of_work", uow),
            patch("api.routers.m01_m03_router._obtener_m03_base", return_value=_mock_m03_base(df_fc, sems)),
            patch("api.routers.m01_m03_router.obtener_serie_plan_maestro_52w", return_value={"serie_plan": [20000.0] * len(sems)}),
        ):
            client = TestClient(app)
            r = client.post(
                "/api/simulador/whatif",
                json={
                    "tipo_escenario": "arranque_fitosanitario",
                    "horizonte": 24,
                    "bloque": "01",
                    "variedad": "Phoenix Eagle",
                    "camas_arranque": 10,
                    "semana_arranque": "202703",
                    "semana_resiembra": "202706",
                    "variedad_resiembra": "Redbone",
                },
                headers={"Authorization": "Bearer t"},
            )
            assert r.status_code == 200, r.text
            d = r.json()
            ar = d["arranque_resumen"]
            assert ar["recorte_t1_tallos"] > 0
            assert ar["recuperacion_tallos"] > 0
            assert ar["semana_pico_recuperacion"] is not None

            by_sem = {row["semana"]: row for row in d["serie"]}
            assert by_sem["S202703"]["oferta_simulada"] < by_sem["S202703"]["oferta_base"]
            pico = ar["semana_pico_recuperacion"]
            assert by_sem[pico]["oferta_simulada"] > by_sem[pico]["oferta_base"]
    finally:
        eng.dispose()


def test_variacion_demanda_y_alerta_sobrecapacidad(isolated_whatif):
    eng, uow, auth_payload = isolated_whatif("ciclo_corto")
    sems = [f"2027{i:02d}" for i in range(1, 13)]
    df_fc = pd.DataFrame([{"Flor": "Daisy", "Variedad": "Phoenix Eagle", **{s: 70000.0 for s in sems}}])
    df_fc.attrs["tramos"] = {"sems_t1": sems[:6], "sems_t2": sems[6:9], "sems_t3": sems[9:]}

    try:
        with (
            patch("app.core.auth.decode_access_token", return_value=auth_payload),
            patch("app.core.auth.verify_active_session_jti", return_value=True),
            patch("app.core.database.unit_of_work", uow),
            patch("api.routers.m01_m03_router._obtener_m03_base", return_value=_mock_m03_base(df_fc, sems)),
            patch("api.routers.m01_m03_router.obtener_serie_plan_maestro_52w", return_value={"serie_plan": [75000.0] * len(sems)}),
        ):
            client = TestClient(app)
            r = client.post(
                "/api/simulador/whatif",
                json={"tipo_escenario": "clima_capacidad", "horizonte": 12, "variacion_demanda_pct": 50},
                headers={"Authorization": "Bearer t"},
            )
            assert r.status_code == 200, r.text
            d = r.json()
            assert d["kpis"]["oferta_total_simulada"] == d["kpis"]["oferta_total_base"]
            assert d["kpis"]["ocupacion_requerida_pico_pct"] > 100.0
            assert d["kpis"]["alerta_sobrecapacidad"] is True
            assert d["kpis"]["semanas_sobrecapacidad"] > 0
            assert all(row["sobrecapacidad"] is True for row in d["serie"])
    finally:
        eng.dispose()


def test_arranque_granular_camas_especificas(isolated_whatif):
    eng, uow, auth_payload = isolated_whatif("ciclo_corto")
    with uow("CH") as db:
        v = db.query(Variedad).filter_by(nombre="Phoenix Eagle").first()
        u1 = Ubicacion(sede="CH", bloque="01", nave="1", lado="A", cama="1", area_m2=36.0, capacidad_plantas=5200)
        u2 = Ubicacion(sede="CH", bloque="01", nave="1", lado="A", cama="2", area_m2=36.0, capacidad_plantas=5200)
        db.add_all([u1, u2])
        db.flush()
        db.add_all([
            Siembra(ubicacion_id=u1.id, variedad_id=v.id, fecha_siembra=date(2027, 1, 4), area_m2=36.0, plantas_sembradas=5200, estado=EstadoSiembra.EN_PRODUCCION),
            Siembra(ubicacion_id=u2.id, variedad_id=v.id, fecha_siembra=date(2027, 1, 4), area_m2=36.0, plantas_sembradas=5200, estado=EstadoSiembra.EN_PRODUCCION),
        ])

    sems = [f"2027{i:02d}" for i in range(1, 25)]
    df_fc = pd.DataFrame([{"Flor": "Daisy", "Variedad": "Phoenix Eagle", **{s: 20000.0 for s in sems}}])
    df_fc.attrs["tramos"] = {"sems_t1": sems[:15], "sems_t2": sems[15:19], "sems_t3": sems[19:]}

    try:
        with (
            patch("app.core.auth.decode_access_token", return_value=auth_payload),
            patch("app.core.auth.verify_active_session_jti", return_value=True),
            patch("app.core.database.unit_of_work", uow),
            patch("api.routers.m01_m03_router._obtener_m03_base", return_value=_mock_m03_base(df_fc, sems)),
            patch("api.routers.m01_m03_router.obtener_serie_plan_maestro_52w", return_value={"serie_plan": [20000.0] * len(sems)}),
        ):
            client = TestClient(app)
            r_list = client.get("/api/m03/what-if/siembras-activas?bloque=01", headers={"Authorization": "Bearer t"})
            assert r_list.status_code == 200
            siembras = r_list.json()["siembras"]
            assert len(siembras) == 2
            ids = [s["siembra_id"] for s in siembras]

            r = client.post(
                "/api/simulador/whatif",
                json={"tipo_escenario": "arranque_fitosanitario", "horizonte": 24, "bloque": "01", "siembra_ids": ids, "semana_arranque": "202704"},
                headers={"Authorization": "Bearer t"},
            )
            assert r.status_code == 200, r.text
            ar = r.json()["arranque_resumen"]
            assert ar["camas_liberadas"] == 2.0
            assert len(ar["camas_detalle"]) == 2
            assert ar["recorte_t1_tallos"] > 0
    finally:
        eng.dispose()


def test_no_siembra_tramo2_y_bloqueo_en_perenne(isolated_whatif):
    eng, uow, auth_payload = isolated_whatif("ciclo_corto")
    sems = [f"2027{i:02d}" for i in range(1, 25)]
    df_fc = pd.DataFrame([{"Flor": "Daisy", "Variedad": "Phoenix Eagle", **{s: 25000.0 for s in sems}}])
    df_fc.attrs["tramos"] = {"sems_t1": sems[:8], "sems_t2": sems[8:12], "sems_t3": sems[12:]}

    try:
        with (
            patch("app.core.auth.decode_access_token", return_value=auth_payload),
            patch("app.core.auth.verify_active_session_jti", return_value=True),
            patch("app.core.database.unit_of_work", uow),
            patch("api.routers.m01_m03_router._obtener_m03_base", return_value=_mock_m03_base(df_fc, sems)),
            patch("api.routers.m01_m03_router.obtener_serie_plan_maestro_52w", return_value={"serie_plan": [25000.0] * len(sems)}),
        ):
            client = TestClient(app)
            r = client.post(
                "/api/simulador/whatif",
                json={"tipo_escenario": "no_siembra_tramo2", "horizonte": 24, "semana_pedido": "202705", "variedad": "Phoenix Eagle", "camas_descarte": 5},
                headers={"Authorization": "Bearer t"},
            )
            assert r.status_code == 200, r.text
            ns = r.json()["no_siembra_resumen"]
            assert ns["camas_liberadas"] == 5.0
            assert ns["esquejes_descartados"] > 0
            assert ns["impacto_tallos"] > 0
    finally:
        eng.dispose()

    # En sede perenne debe rechazarse el escenario Tramo 2
    eng_p, uow_p, auth_p = isolated_whatif("perenne")
    df_p = pd.DataFrame([{"Flor": "Rosa", **{s: 1000.0 for s in sems}}])
    try:
        with (
            patch("app.core.auth.decode_access_token", return_value=auth_p),
            patch("app.core.auth.verify_active_session_jti", return_value=True),
            patch("app.core.database.unit_of_work", uow_p),
            patch("api.routers.m01_m03_router._obtener_m03_base", return_value=_mock_m03_base(df_p, sems)),
            patch("api.routers.m01_m03_router.obtener_serie_plan_maestro_52w", return_value={"serie_plan": [1000.0] * len(sems)}),
        ):
            client = TestClient(app)
            r_err = client.post(
                "/api/simulador/whatif",
                json={"tipo_escenario": "no_siembra_tramo2", "horizonte": 20, "semana_pedido": "202705", "camas_descarte": 2},
                headers={"Authorization": "Bearer t"},
            )
            assert r_err.status_code == 400
    finally:
        eng_p.dispose()


def test_variedades_operativas_sede_filtra_historicas_y_fallback(isolated_whatif):
    from app.services.campo_suite_service import listar_capturas_movil
    from app.services.capacidad_service import obtener_estado_bloque07
    from app.services.plano_poscosecha_service import listar_plano_vivo, listar_poscosecha_operativa
    from app.services.variedad_service import obtener_nombres_variedades_operativas_sede

    eng, uow, auth_payload = isolated_whatif("ciclo_corto")
    try:
        with uow("CH") as db:
            # Redbone tiene activo=False y no está sembrada ni en MVA; HIST_999 tiene activo=True pero nunca sembrada ni en MVA
            v_hist = Variedad(nombre="HIST_999", flor="Daisy", color="Yellow", activo=True, c1=1.0)
            v_mva = Variedad(nombre="MVA_ACTIVE", flor="Daisy", color="White", activo=True, c1=1.0)
            db.add_all([v_hist, v_mva])
            db.flush()

            v_pe = db.query(Variedad).filter_by(nombre="Phoenix Eagle").first()
            u1 = Ubicacion(sede="CH", bloque="01", nave="1", lado="A", cama="10", area_m2=36.0, capacidad_plantas=5200)
            db.add(u1)
            db.flush()
            db.add(Siembra(
                ubicacion_id=u1.id, variedad_id=v_pe.id, fecha_siembra=date(2027, 1, 4),
                area_m2=36.0, plantas_sembradas=5200, estado=EstadoSiembra.EN_PRODUCCION,
            ))
            db.add(DistribucionMVA(
                finca="CH", temporada="EVERYDAY", flor="Daisy", color="White",
                variedad_nombre="MVA_ACTIVE", porcentaje=0.5,
            ))
            # MVA_ZERO tiene porcentaje 0 -> no debe incluirse
            db.add(DistribucionMVA(
                finca="CH", temporada="EVERYDAY", flor="Daisy", color="Yellow",
                variedad_nombre="HIST_999", porcentaje=0.0,
            ))

        with uow("CH") as db:
            nombres = obtener_nombres_variedades_operativas_sede(db, "CH")
            assert set(nombres) == {"MVA_ACTIVE", "Phoenix Eagle"}
            assert "HIST_999" not in nombres
            assert "Redbone" not in nombres

            assert set(listar_plano_vivo(db, sede_id="CH")["variedades"]) == {"MVA_ACTIVE", "Phoenix Eagle"}
            assert set(listar_poscosecha_operativa(db, "CH")["variedades"]) == {"MVA_ACTIVE", "Phoenix Eagle"}
            assert set(listar_capturas_movil(db, "CH")["variedades"]) == {"MVA_ACTIVE", "Phoenix Eagle"}
            b07_vars = {v["nombre"] for v in obtener_estado_bloque07(db)["variedades"]}
            assert b07_vars == {"MVA_ACTIVE", "Phoenix Eagle"}

        with (
            patch("app.core.auth.decode_access_token", return_value=auth_payload),
            patch("app.core.auth.verify_active_session_jti", return_value=True),
            patch("app.core.database.unit_of_work", uow),
        ):
            client = TestClient(app)
            r_op = client.get("/api/simulador/whatif/opciones", headers={"Authorization": "Bearer t"})
            assert r_op.status_code == 200
            op_vars = {v["nombre"] for v in r_op.json()["variedades"]}
            assert op_vars == {"MVA_ACTIVE", "Phoenix Eagle"}
    finally:
        eng.dispose()

    # Fallback seguro en finca nueva vacía sin siembras ni MVA: retorna Variedad.activo == True
    eng_new, uow_new, _ = isolated_whatif("perenne")
    try:
        with uow_new("CH") as db_n:
            db_n.add(Variedad(nombre="ROSA_ACTIVA", flor="Rosa", color="Red", activo=True))
            db_n.add(Variedad(nombre="ROSA_INACTIVA", flor="Rosa", color="Pink", activo=False))
        with uow_new("CH") as db_n:
            assert obtener_nombres_variedades_operativas_sede(db_n, "S_NEW") == ["ROSA_ACTIVA"]
    finally:
        eng_new.dispose()
