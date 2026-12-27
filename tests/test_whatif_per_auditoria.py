from unittest.mock import patch

from fastapi.testclient import TestClient

from api.main import app


_AUTH_PAYLOAD = {
    "sub": "qa_whatif",
    "role": "admin",
    "sede_id": "CH",
    "jti": "qa-whatif-jti",
}


def _headers(sede_id: str = "CH") -> dict[str, str]:
    return {"Authorization": "Bearer fake-token", "X-Sede-Id": sede_id}


def test_whatif_simular_escenario_sin_mutar_bd():
    with patch("app.core.auth.decode_access_token", return_value=_AUTH_PAYLOAD), patch(
        "app.core.auth.verify_active_session_jti", return_value=True
    ):
        client = TestClient(app)
        base_resp = client.post(
            "/api/m03/what-if/simular",
            json={"horizonte": 24, "delta_temp_c": 0.0, "ajuste_camas_pct": 0.0, "mix_flor_deltas": {}},
            headers=_headers("CH"),
        )
        assert base_resp.status_code == 200
        base_data = base_resp.json()
        assert "kpis" in base_data
        assert "serie" in base_data
        assert len(base_data["serie"]) > 0

        sim_resp = client.post(
            "/api/m03/what-if/simular",
            json={
                "horizonte": 24,
                "delta_temp_c": 2.0,
                "ajuste_camas_pct": 10.0,
                "mix_flor_deltas": {"daisy": 15.0, "cushion": -10.0},
            },
            headers=_headers("CH"),
        )
        assert sim_resp.status_code == 200
        sim_data = sim_resp.json()
        assert sim_data["parametros"]["shift_semanas"] == -1
        assert sim_data["kpis"]["oferta_total_base"] == base_data["kpis"]["oferta_total_base"]
        assert sim_data["kpis"]["oferta_total_simulada"] != base_data["kpis"]["oferta_total_base"]

        # Desplazamiento térmico negativo no debe duplicar semanas en el borde inicial
        shift_resp = client.post(
            "/api/m03/what-if/simular",
            json={"horizonte": 24, "delta_temp_c": -3.0, "ajuste_camas_pct": 0.0, "mix_flor_deltas": {}},
            headers=_headers("CH"),
        )
        assert shift_resp.status_code == 200
        shift_data = shift_resp.json()
        assert shift_data["parametros"]["shift_semanas"] == 1
        assert shift_data["serie"][0]["oferta_simulada"] == 0.0
        assert shift_data["kpis"]["oferta_total_simulada"] <= base_data["kpis"]["oferta_total_base"]


def test_per_auditoria_banda_95_110():
    with patch("app.core.auth.decode_access_token", return_value=_AUTH_PAYLOAD), patch(
        "app.core.auth.verify_active_session_jti", return_value=True
    ):
        client = TestClient(app)
        resp = client.get("/api/m03/per-auditoria?limite=24", headers=_headers("CH"))
        assert resp.status_code == 200
        data = resp.json()
        assert "kpis" in data
        assert "registros" in data
        assert data["kpis"]["semanas_snapshot"] >= len(data["registros"])
        if data["registros"]:
            row = data["registros"][0]
            assert "semana_objetivo" in row
            assert "tallos_per4" in row
            assert "tallos_per1" in row
            assert "en_banda_95_110" in row

        r_exp = client.get("/api/m03/per-auditoria/export?limite=12", headers=_headers("CH"))
        assert r_exp.status_code == 200
        assert len(r_exp.content) > 100
