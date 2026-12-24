"""Pruebas de contrato aditivo para Backend Racama-Studio V2 en TerraPlan S&OP."""

from unittest.mock import patch
from fastapi.testclient import TestClient

from api.main import app
from app.core.cache_manager import invalidate_all_sop_caches
from app.core.normalizers import CANONICAL_V2_VOCABULARY

_CLAIMS_ADMIN = {
    "sub": "qa_v2_admin",
    "nombre": "QA V2 Admin",
    "rol": "Super Admin",
    "jti": "qa-v2-contract-jti",
}
_HEADERS = {"Authorization": "Bearer qa_v2_tok"}


def _auth_patches():
    return (
        patch("app.core.auth.decode_access_token", return_value=_CLAIMS_ADMIN),
        patch("app.core.auth.verify_active_session_jti", return_value=True),
    )


def test_01_semantic_role_y_ibcs_tier_aditivos():
    client = TestClient(app)
    p1, p2 = _auth_patches()
    with p1, p2:
        param = client.get("/api/parametrizacion", headers=_HEADERS)
        assert param.status_code == 200
        cultivos = param.json().get("cultivos", [])
        assert len(cultivos) >= 1
        for c in cultivos:
            assert "color_hex" in c
            assert c.get("semantic_role") in CANONICAL_V2_VOCABULARY["semantic_role"]
            assert c.get("ibcs_tier") in CANONICAL_V2_VOCABULARY["ibcs_tier"]

        bal = client.get("/api/m03/balance", headers=_HEADERS)
        assert bal.status_code == 200
        serie = bal.json().get("serie_semanal", [])
        assert len(serie) >= 1
        for item in serie[:5]:
            assert "color_ibcs" in item
            assert item.get("semantic_role") in CANONICAL_V2_VOCABULARY["semantic_role"]
            assert item.get("ibcs_tier") in CANONICAL_V2_VOCABULARY["ibcs_tier"]

        bre = client.get("/api/m03/brechas", headers=_HEADERS)
        assert bre.status_code == 200
        br_json = bre.json()
        assert br_json["totales"].get("semantic_role") in CANONICAL_V2_VOCABULARY["semantic_role"]
        assert br_json["totales"].get("ibcs_tier") in CANONICAL_V2_VOCABULARY["ibcs_tier"]
        assert len(br_json.get("rows", [])) >= 1
        r0 = br_json["rows"][0]
        assert "Diagnostico" in r0 and "status" in r0
        assert r0.get("semantic_role") in CANONICAL_V2_VOCABULARY["semantic_role"]
        assert r0.get("ibcs_tier") in CANONICAL_V2_VOCABULARY["ibcs_tier"]


def test_02_goal_lines_tipadas():
    client = TestClient(app)
    p1, p2 = _auth_patches()
    required_keys = {"id", "label", "value", "unit", "kind", "scope"}
    with p1, p2:
        for ep in (
            "/api/m01/dashboard",
            "/api/m03/balance",
            "/api/capacidad/ocupacion",
            "/api/enraizamiento",
        ):
            resp = client.get(ep, headers=_HEADERS)
            assert resp.status_code == 200, ep
            gl = resp.json().get("goal_lines")
            assert isinstance(gl, list) and len(gl) >= 3, f"{ep} sin goal_lines"
            for item in gl:
                assert required_keys.issubset(item.keys()), f"{ep} item incompleto: {item}"
                assert isinstance(item["value"], (int, float))


def test_03_contrato_inv_policy():
    client = TestClient(app)
    p1, p2 = _auth_patches()
    expected_keys = {
        "beds_physical",
        "beds_commercial",
        "beds_inv",
        "included_in_supply_forecast",
        "excluded_from_commercial_cap",
    }
    with p1, p2:
        for ep in ("/api/capacidad/ocupacion", "/api/m03/balance", "/api/pedido-mva"):
            resp = client.get(ep, headers=_HEADERS)
            assert resp.status_code == 200, ep
            inv_pol = resp.json().get("inv_policy")
            assert isinstance(inv_pol, dict), f"{ep} sin inv_policy"
            assert expected_keys.issubset(inv_pol.keys())
            assert inv_pol["beds_physical"] >= inv_pol["beds_commercial"]
            assert inv_pol["included_in_supply_forecast"] is True
            assert inv_pol["excluded_from_commercial_cap"] is True


def test_04_preferencias_tema_y_fallback(tmp_path):
    from app.core.cache_manager import invalidate_all_sop_caches

    client = TestClient(app)
    tmp_prefs = tmp_path / "theme_preferences.json"
    p1, p2 = _auth_patches()
    with p1, p2, patch("app.core.normalizers._theme_prefs_path", return_value=tmp_prefs):
        invalidate_all_sop_caches()
        param = client.get("/api/parametrizacion", headers=_HEADERS).json()
        assert param["brand"]["brand_accent_locked"] is False
        assert param["brand"]["theme_mode"] == "light"
        assert param["brand"]["palette"] == "cluster-agro"
        assert param["theme_preferences"]["vocabulary"] == CANONICAL_V2_VOCABULARY

        brand = client.get("/api/brand").json()
        assert brand["brand_accent_locked"] is False
        assert brand["theme_mode"] == "light"
        assert brand["palette"] == "cluster-agro"

        ok_resp = client.post(
            "/api/parametrizacion/tema",
            headers=_HEADERS,
            json={"theme_mode": "dark", "palette": "botanica"},
        ).json()
        assert ok_resp["ok"] is True
        assert ok_resp["theme_mode"] == "dark"
        assert ok_resp["palette"] == "cluster-agro"
        assert ok_resp["brand_accent_locked"] is False

        fb_resp = client.post(
            "/api/parametrizacion/tema",
            headers=_HEADERS,
            json={"theme_mode": "invalid_mode", "palette": "invalid_palette"},
        ).json()
        assert fb_resp["ok"] is True
        assert fb_resp["theme_mode"] == "light"
        assert fb_resp["palette"] == "cluster-agro"


def test_05_invalidate_all_sop_caches_limpia_servicios():
    from app.services import fenologia_service, ocupacion_service

    ocupacion_service._CACHE_OCUPACION_DICT["202652"] = {"camas_ocupadas": 1.0}
    fenologia_service._CACHE_CLIMA_SERIES["sede_id"] = "CH"
    fenologia_service._CACHE_GDD_REQUERIMIENTOS["sede_id"] = "CH"

    invalidate_all_sop_caches()

    assert ocupacion_service._CACHE_OCUPACION_DICT == {}
    assert fenologia_service._CACHE_CLIMA_SERIES == {}
    assert fenologia_service._CACHE_GDD_REQUERIMIENTOS == {}
