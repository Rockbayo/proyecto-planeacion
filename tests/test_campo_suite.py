"""Pruebas de Fase T4: Suite Autónoma de Campo (Mano de Obra, MIPE y Captura Móvil)."""
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from api.main import app


_AUTH_PAYLOAD = {
    "sub": "qa_campo",
    "rol": "admin",
    "sede_id": "CH",
    "jti": "qa-campo-jti",
}


@pytest.fixture(autouse=True)
def _seed_qa_campo_en_ch():
    """SEC-AUTH-01: el middleware exige que el usuario del claim exista y esté activo en CH.
    Se crea 'qa_campo' en la BD de CH y se elimina al terminar (no se tocan usuarios reales)."""
    from app.core.auth import hash_password
    from app.core.database import unit_of_work
    from app.models.models import Usuario

    with unit_of_work("CH") as db:
        if db.query(Usuario).filter(Usuario.username == "qa_campo").first() is None:
            db.add(Usuario(
                username="qa_campo",
                nombre_completo="QA Campo",
                password_hash=hash_password("Seed#2026-ok"),
                rol="admin",
                sede_codigo="CH",
                activo=True,
            ))
    yield
    with unit_of_work("CH") as db:
        u = db.query(Usuario).filter(Usuario.username == "qa_campo").first()
        if u is not None:
            db.delete(u)


def _headers(sede_id: str = "CH") -> dict[str, str]:
    return {"Authorization": "Bearer fake-token", "X-Sede-Id": sede_id}


def test_campo_mano_obra_crud():
    with patch("app.core.auth.decode_access_token", return_value=_AUTH_PAYLOAD), patch(
        "app.core.auth.verify_active_session_jti", return_value=True
    ):
        client = TestClient(app)
        headers = _headers("CH")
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
        assert data["kpis"]["brecha_operarios"] <= -2

        r_del = client.delete(f"/api/campo/mano-obra/{item_id}", headers=headers)
        assert r_del.status_code == 200


def test_campo_mipe_y_captura_movil():
    with patch("app.core.auth.decode_access_token", return_value=_AUTH_PAYLOAD), patch(
        "app.core.auth.verify_active_session_jti", return_value=True
    ):
        client = TestClient(app)
        headers = _headers("CH")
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

        for mod in ("movil", "mo", "mipe"):
            r_exp = client.get(f"/api/campo/export?modulo={mod}", headers=headers)
            assert r_exp.status_code == 200
            assert len(r_exp.content) > 100
