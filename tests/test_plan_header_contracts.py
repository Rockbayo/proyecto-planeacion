"""Pruebas de contrato aditivo para Fase 2: plan_header, meta, SSOT cap_cama y hojas _meta."""

import io
from unittest.mock import patch
import openpyxl
from fastapi.testclient import TestClient

from api.main import app
from app.core.config_provider import get_config
from app.core.database import SessionLocal

_CLAIMS_ADMIN = {
    "sub": "qa_phase2_admin",
    "nombre": "QA Phase 2 Admin",
    "rol": "Super Admin",
    "jti": "qa-phase2-jti",
}
_HEADERS = {"Authorization": "Bearer qa_phase2_tok"}


def _auth_patches():
    return (
        patch("app.core.auth.decode_access_token", return_value=_CLAIMS_ADMIN),
        patch("app.core.auth.verify_active_session_jti", return_value=True),
    )


def test_01_plan_header_en_endpoints_operativos():
    client = TestClient(app)
    p1, p2 = _auth_patches()
    meta_keys = {"schema_version", "module", "sede_id", "semana_corte", "horizonte_semanas", "generated_at", "taxonomy_keys"}
    header_keys = {"meta", "inv_policy", "goal_lines", "vocabulary"}
    with p1, p2:
        for ep in (
            "/api/m01/dashboard",
            "/api/m03/balance",
            "/api/m03/brechas",
            "/api/enraizamiento/plano",
            "/api/pedido-mva",
            "/api/actas",
        ):
            r = client.get(ep, headers=_HEADERS)
            assert r.status_code == 200, ep
            d = r.json()
            assert "meta" in d and meta_keys.issubset(d["meta"].keys()), f"{ep} meta incompleta"
            assert "plan_header" in d and header_keys.issubset(d["plan_header"].keys()), f"{ep} plan_header incompleto"
            assert "vocabulary" in d and "semantic_role" in d["vocabulary"]


def test_02_estandar_cama_mva_coherente_con_config_provider():
    client = TestClient(app)
    p1, p2 = _auth_patches()
    with SessionLocal() as db:
        cap_cfg = int((get_config(db).get_constantes_enraizamiento() or {}).get("cap_cama", 5200) or 5200)
    with p1, p2:
        r = client.get("/api/pedido-mva", headers=_HEADERS)
        assert r.status_code == 200
        d = r.json()
        assert d["kpis"]["estandar_cama"] == cap_cfg
        gl_cama = [g for g in d.get("goal_lines", []) if g.get("id") == "estandar_cama_mva"]
        assert len(gl_cama) == 1
        assert int(gl_cama[0]["value"]) == cap_cfg


def test_03_exportaciones_xlsx_conservan_hojas_principales_y_agregan_meta():
    client = TestClient(app)
    p1, p2 = _auth_patches()
    with p1, p2:
        r_mva = client.get("/api/pedido-mva/export?tipo=mensual", headers=_HEADERS)
        assert r_mva.status_code == 200
        wb_mva = openpyxl.load_workbook(io.BytesIO(r_mva.content), read_only=True)
        assert "Pedido_Mensual" in wb_mva.sheetnames
        assert "_meta" in wb_mva.sheetnames

        r_pil = client.get("/api/m02/plano-piloto/export", headers=_HEADERS)
        assert r_pil.status_code == 200
        wb_pil = openpyxl.load_workbook(io.BytesIO(r_pil.content), read_only=True)
        assert "Plano_Camas_Piloto" in wb_pil.sheetnames
        assert "_meta" in wb_pil.sheetnames


def test_04_ingestas_manifest_y_siembra_activa_ssot(tmp_path, monkeypatch):
    from sqlalchemy import create_engine, text
    from app.core import database
    from app.services.ingestar_siembra_service import SIEMBRA_ACTIVA_FILENAME

    assert SIEMBRA_ACTIVA_FILENAME == "siembra_activa.xlsx"

    with database.engine.connect() as conn:
        tbl = conn.execute(
            text("SELECT name FROM sqlite_master WHERE type='table' AND name='ingestas_manifest'")
        ).fetchone()
        assert tbl is not None

    tmp_db = tmp_path / "test_manifest.db"
    tmp_engine = create_engine(f"sqlite:///{tmp_db.as_posix()}")
    monkeypatch.setattr(database, "engine", tmp_engine)
    database.init_ingestas_manifest_table()

    sha = "a" * 64
    assert database.existe_ingesta_sha256("siembra_activa", sha) is None
    ts = database.registrar_ingesta_manifest("siembra_activa", "siembra_activa.xlsx", sha, 42, "2026-12-22 13:25")
    assert ts == "2026-12-22 13:25"
    prev = database.existe_ingesta_sha256("siembra_activa", sha)
    assert prev is not None and prev["filas_procesadas"] == 42
    ult = database.obtener_ultima_ingesta_manifest("siembra_activa")
    assert ult is not None and ult["filename"] == "siembra_activa.xlsx"
    tmp_engine.dispose()
