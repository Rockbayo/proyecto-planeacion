"""Pruebas de Fase T4: Suite Autónoma de Campo (Mano de Obra, MIPE y Captura Móvil)."""
import shutil
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api.main import app
from app.core.auth import create_access_token


@pytest.fixture()
def isolated_client(monkeypatch):
    src_db = Path(__file__).resolve().parent.parent / "data" / "planeacion.db"
    tmp_dir = Path(tempfile.mkdtemp(prefix="tp_campo_"))
    dst_db = tmp_dir / "planeacion.db"
    shutil.copy2(src_db, dst_db)
    monkeypatch.setenv("PLANEACION_DB_PATH", str(dst_db))
    monkeypatch.setattr("app.core.auth.verify_active_session_jti", lambda *_args, **_kwargs: True)

    token = create_access_token({"sub": "test_admin", "rol": "Super Admin", "sede_codigo": "ALL", "jti": "test-jti"})
    headers = {"Authorization": f"Bearer {token}", "X-Sede-Id": "CH"}

    yield TestClient(app), headers

    shutil.rmtree(tmp_dir, ignore_errors=True)


def test_campo_mano_obra_crud(isolated_client):
    client, headers = isolated_client
    r_post = client.post(
        "/api/campo/mano-obra",
        json={
            "semana": "202652",
            "labor": "Cosecha",
            "operarios_requeridos": 10,
            "operarios_asignados": 8,
            "horas_totales": 332.0,
            "costo_hora": 9500.0,
        },
        headers=headers,
    )
    assert r_post.status_code == 200, r_post.text
    item_id = r_post.json()["id"]

    r_get = client.get("/api/campo/mano-obra", headers=headers)
    assert r_get.status_code == 200
    data = r_get.json()
    assert data["kpis"]["registros"] >= 1
    assert data["kpis"]["brecha_operarios"] == -2

    r_del = client.delete(f"/api/campo/mano-obra/{item_id}", headers=headers)
    assert r_del.status_code == 200


def test_campo_mipe_y_captura_movil(isolated_client):
    client, headers = isolated_client
    r_mipe = client.post(
        "/api/campo/mipe",
        json={
            "fecha_programada": "2026-12-28",
            "bloque": "01",
            "objetivo_plaga": "Trips",
            "producto_ingrediente": "Spinosad",
            "dosis_ha": "1.2 cc/L",
            "volumen_agua_l": 450,
            "responsable": "Supervisor Campo",
        },
        headers=headers,
    )
    assert r_mipe.status_code == 200, r_mipe.text
    orden_id = r_mipe.json()["id"]

    r_patch = client.patch(f"/api/campo/mipe/{orden_id}/estado", json={"estado": "APLICADA"}, headers=headers)
    assert r_patch.status_code == 200

    r_cap = client.post(
        "/api/campo/captura-movil",
        json={
            "tipo": "PILOTO_CORTE",
            "fecha": "2026-12-27",
            "bloque": "01",
            "nave": "01",
            "lado": "A",
            "cama": "001",
            "variedad": "Daisy White",
            "tallos_cosechados": 1200,
            "tallos_descarte": 40,
            "causal_merma": "Trips",
        },
        headers=headers,
    )
    assert r_cap.status_code == 200, r_cap.text

    r_list = client.get("/api/campo/captura-movil", headers=headers)
    assert r_list.status_code == 200
    assert r_list.json()["kpis"]["tallos_cosechados"] >= 1200
