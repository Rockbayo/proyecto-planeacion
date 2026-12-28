"""Pruebas de Temporadas por Flor Padre (especie_padre) y Cero Fallbacks de CH."""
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
from app.models.config_models import (
    EspecieCultivoConfig,
    OperacionGobernanzaConfig,
    SedeConfig,
    TemporadaFlorConfig,
    TenantBrandConfig,
)
from app.services.enraizamiento.helpers import cargar_temporadas_config, clasificar_temporada_semana


@pytest.fixture()
def isolated_env(tmp_path):
    db_file = tmp_path / "test_temporadas.db"
    eng = create_engine(f"sqlite:///{db_file.as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng)
    SessionTest = sessionmaker(autocommit=False, autoflush=False, bind=eng)

    with SessionTest() as db:
        db.add(TenantBrandConfig(nombre_comercial="Finca Test"))
        db.add(OperacionGobernanzaConfig())
        db.add(SedeConfig(
            codigo="S2",
            nombre="Finca Nueva Sin Parametrizar",
            camas_comerciales_actual=100.0,
            camas_comerciales_reducida=100.0,
            area_productiva_actual_m2=3600.0,
            area_productiva_reducida_m2=3600.0,
            meta_tallos_m2_anual=None,
            plan_tallos_anual_default=None,
            ciclos_anuales_promedio=None,
            ocupacion_min_optima_pct=None,
            ocupacion_max_optima_pct=None,
            capacidad_techo_pct=None,
            latitud=None,
            longitud=None,
            municipio_ciudad="",
        ))
        db.add(EspecieCultivoConfig(nombre="Pompón", activa=True))
        db.add(EspecieCultivoConfig(nombre="Rosa", activa=True))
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
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    auth_payload = {"sub": "test_admin", "rol": "Super Admin", "sede_codigo": "ALL", "jti": "tf-jti"}
    invalidate_config_cache()
    with patch("app.core.auth.decode_access_token", return_value=auth_payload), patch(
        "app.core.auth.verify_active_session_jti", return_value=True
    ), patch("app.core.database.unit_of_work", _override_uow), patch(
        "app.core.cache_manager.invalidate_all_sop_caches", return_value=None
    ):
        yield TestClient(app), SessionTest, {"Authorization": "Bearer test", "X-Sede-Id": "S2"}

    app.dependency_overrides.clear()
    invalidate_config_cache()
    eng.dispose()


def test_sede_nueva_sin_temporadas_ni_metas_cero_fallbacks(isolated_env):
    client, SessionTest, headers = isolated_env

    # 1. Sin temporadas en BD -> cargar_temporadas_config() == [] y clasificar_temporada_semana() == ""
    with SessionTest() as db:
        assert cargar_temporadas_config(especie_padre="Pompón", db=db) == []
        assert clasificar_temporada_semana(202704, especie_padre="Pompón", db=db) == ""

    # 2. /api/parametrizacion en sede nueva no rellena valores quemados de CH
    r_param = client.get("/api/parametrizacion?sede=S2", headers=headers)
    assert r_param.status_code == 200, r_param.text
    d = r_param.json()
    assert d["sede"]["meta_tallos_m2_anual"] is None
    assert d["sede"]["ocupacion_min_optima_pct"] is None
    assert d["sede"]["ocupacion_max_optima_pct"] is None
    assert d["sede"]["latitud"] is None
    assert len(d["pendientes_parametrizacion"]) >= 3


def test_pompon_vs_rosa_ventanas_distintas_en_dashboard(isolated_env):
    client, SessionTest, headers = isolated_env

    # Configurar ventanas distintas de San Valentín para Pompón (202703-202705) y Rosa (202705-202707)
    r1 = client.post(
        "/api/parametrizacion/temporadas",
        json={"especie_padre": "Pompón", "temporada": "San Valentín", "semana_inicio": 202703, "semana_fin": 202705, "domingo_activo": True},
        headers=headers,
    )
    assert r1.status_code == 200, r1.text

    r2 = client.post(
        "/api/parametrizacion/temporadas",
        json={"especie_padre": "Rosa", "temporada": "San Valentín", "semana_inicio": 202705, "semana_fin": 202707, "domingo_activo": True},
        headers=headers,
    )
    assert r2.status_code == 200, r2.text

    sems = ["202703", "202704", "202705", "202706", "202707"]
    df_fc = pd.DataFrame([{"Flor": "Pompón", **{s: 1000.0 for s in sems}}])
    df_fc.attrs["tramos"] = {"sems_t1": sems, "sems_t2": [], "sems_t3": []}

    with patch("api.routers.m01_m03_router.generar_forecast_3_tramos", return_value=df_fc), patch(
        "api.routers.m01_m03_router.obtener_plan_aprobado_df", return_value=pd.DataFrame()
    ), patch(
        "api.routers.m01_m03_router.obtener_plan_maestro_unificado_52w", return_value={"serie_plan": [0.0] * len(sems)}
    ), patch(
        "app.services.presupuesto_service.obtener_mapa_presupuesto", return_value={}
    ), patch(
        "api.routers.m01_m03_router.obtener_metricas_semana_actual_clima", return_value={"municipio_ciudad": "Test", "semana_iso": "202701"}
    ):
        resp_pomp = client.get("/api/m01/dashboard?horizonte=52&sede_id=S2&especie_padre=Pomp%C3%B3n", headers=headers)
        assert resp_pomp.status_code == 200, resp_pomp.text
        map_p = {x["semana_num"]: x["holiday"] for x in resp_pomp.json()["serie_semanal"]}
        assert map_p["202703"] == "San Valentín"
        assert map_p["202706"] == "Every Day"

        resp_rosa = client.get("/api/m01/dashboard?horizonte=52&sede_id=S2&especie_padre=Rosa", headers=headers)
        assert resp_rosa.status_code == 200, resp_rosa.text
        map_r = {x["semana_num"]: x["holiday"] for x in resp_rosa.json()["serie_semanal"]}
        assert map_r["202703"] == "Every Day"
        assert map_r["202706"] == "San Valentín"
