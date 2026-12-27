"""Pruebas de Fase T3: Simulador What-If en memoria y Auditoría PER 4 / PER 1 (Banda 95-110%)."""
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
    tmp_dir = Path(tempfile.mkdtemp(prefix="tp_whatif_"))
    dst_db = tmp_dir / "planeacion.db"
    shutil.copy2(src_db, dst_db)
    monkeypatch.setenv("PLANEACION_DB_PATH", str(dst_db))
    monkeypatch.setattr("app.core.auth.verify_active_session_jti", lambda *_args, **_kwargs: True)

    token = create_access_token({"sub": "test_planner", "rol": "Planeador", "sede_codigo": "ALL", "jti": "test-jti"})
    headers = {"Authorization": f"Bearer {token}", "X-Sede-Id": "CH"}

    yield TestClient(app), headers

    shutil.rmtree(tmp_dir, ignore_errors=True)


def test_whatif_simular_escenario_sin_mutar_bd(isolated_client):
    client, headers = isolated_client
    r_base = client.post(
        "/api/m03/what-if/simular",
        json={"horizonte": 13, "delta_temp_c": 0.0, "ajuste_camas_pct": 0.0, "mix_flor_deltas": {}},
        headers=headers,
    )
    assert r_base.status_code == 200, r_base.text
    d_base = r_base.json()
    assert d_base["kpis"]["semanas_totales"] == len(d_base["serie"])
    assert d_base["kpis"]["delta_tallos"] == 0

    r_sim = client.post(
        "/api/m03/what-if/simular",
        json={"horizonte": 13, "delta_temp_c": 2.0, "ajuste_camas_pct": 10.0, "mix_flor_deltas": {"daisy": 10}},
        headers=headers,
    )
    assert r_sim.status_code == 200, r_sim.text
    d_sim = r_sim.json()
    assert d_sim["parametros"]["delta_temp_c"] == 2.0
    assert d_sim["parametros"]["ajuste_camas_pct"] == 10.0
    if d_base["kpis"]["oferta_total_base"] > 0:
        assert d_sim["kpis"]["oferta_total_simulada"] > d_base["kpis"]["oferta_total_base"]


def test_per_auditoria_banda_95_110(isolated_client):
    client, headers = isolated_client
    r = client.get("/api/m03/per-auditoria?limite=12", headers=headers)
    assert r.status_code == 200, r.text
    data = r.json()
    assert "kpis" in data and "registros" in data
    assert "en_banda_95_110" in data["kpis"]
    assert "snapshots_sellados" in data["kpis"]
