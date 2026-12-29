"""Pruebas aisladas de Fase T6: Plano de Siembras Vivo (CRUD) y Poscosecha Operativa (sin PLANEACION_DB_PATH)."""
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from api.main import app
from app.core.database import Base, get_db
from app.models.config_models import SedeConfig


@pytest.fixture()
def isolated_client(tmp_path):
    db_file = tmp_path / "test_t6.db"
    eng = create_engine(f"sqlite:///{db_file.as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng)
    SessionTest = sessionmaker(autocommit=False, autoflush=False, bind=eng)

    with SessionTest() as seed_db:
        seed_db.add(SedeConfig(
            codigo="CH",
            nombre="Finca Prueba T6",
            area_productiva_actual_m2=10000.0,
            camas_comerciales_actual=250.0,
        ))
        seed_db.commit()

    def _override_get_db():
        db = SessionTest()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    auth_payload = {"sub": "test_admin", "rol": "Super Admin", "sede_codigo": "ALL", "jti": "t6-jti"}
    with patch("app.core.auth.decode_access_token", return_value=auth_payload), patch(
        "app.core.auth.verify_active_session_jti", return_value=True
    ), patch("app.core.cache_manager.invalidate_all_sop_caches", return_value=None):
        yield TestClient(app), {"Authorization": "Bearer test", "X-Sede-Id": "CH"}

    app.dependency_overrides.clear()
    eng.dispose()


def test_plano_vivo_crud_cama_a_cama(isolated_client):
    client, headers = isolated_client

    r_create = client.post(
        "/api/campo/plano-vivo",
        json={
            "bloque": "01",
            "nave": "02",
            "lado": "A",
            "cama": "005",
            "variedad": "Daisy Polar",
            "fecha_siembra": "2026-12-01",
            "plantas_sembradas": 4600,
            "area_m2": 36.0,
            "pinch": "Simple",
            "noches_luz": 14,
            "observaciones": "Siembra prueba",
        },
        headers=headers,
    )
    assert r_create.status_code == 200, r_create.text
    sid = r_create.json()["id"]

    r_list = client.get("/api/campo/plano-vivo?bloque=01&q=Polar", headers=headers)
    assert r_list.status_code == 200
    items = r_list.json()["items"]
    assert len(items) == 1
    assert items[0]["pinch"] == "Simple"
    assert items[0]["noches_luz"] == 14

    r_patch = client.patch(
        f"/api/campo/plano-vivo/{sid}",
        json={"pinch": "Doble", "noches_luz": 21, "plantas_sembradas": 4800, "plantas_muertas": 50},
        headers=headers,
    )
    assert r_patch.status_code == 200

    r_list2 = client.get("/api/campo/plano-vivo?bloque=01", headers=headers)
    assert r_list2.json()["items"][0]["pinch"] == "Doble"
    assert r_list2.json()["items"][0]["noches_luz"] == 21
    assert r_list2.json()["items"][0]["plantas_vivas"] == 4750

    r_close = client.post(f"/api/campo/plano-vivo/{sid}/cerrar", headers=headers)
    assert r_close.status_code == 200

    r_act = client.get("/api/campo/plano-vivo?solo_activas=true", headers=headers)
    assert len(r_act.json()["items"]) == 0


def test_poscosecha_operativa_y_export(isolated_client):
    client, headers = isolated_client

    r_post = client.post(
        "/api/campo/poscosecha",
        json={
            "fecha": "2026-12-27",
            "bloque": "01",
            "variedad": "Daisy Polar",
            "tallos_recepcion": 10000,
            "tallos_exportables": 9200,
        },
        headers=headers,
    )
    assert r_post.status_code == 200, r_post.text

    r_get = client.get("/api/campo/poscosecha", headers=headers)
    assert r_get.status_code == 200
    kpis = r_get.json()["kpis"]
    assert kpis["tallos_recepcion"] == 10000
    assert kpis["tallos_exportables"] == 9200
    assert kpis["tallos_nacional"] == 800
    assert kpis["pct_nacional"] == 8.0
    assert kpis["productividad_exportable_m2_anual"] > 0

    r_exp = client.get("/api/campo/poscosecha/export", headers=headers)
    assert r_exp.status_code == 200
    assert len(r_exp.content) > 100
