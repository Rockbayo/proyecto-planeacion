import io
from unittest.mock import patch

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from api.main import app
from app.core.cache_manager import invalidate_all_sop_caches
from app.core.database import SessionLocal
from app.services.mva_service import generar_forecast_3_tramos, limpiar_cache_forecast_3_tramos

_HEADERS = {"Authorization": "Bearer test-token"}


@pytest.fixture(autouse=True)
def _seed_qa_user_en_ch():
    """SEC-AUTH-01: el middleware exige que el usuario del claim exista y esté activo en CH.
    Se crea 'qa_user' en la BD de CH y se elimina al terminar (no se tocan usuarios reales).
    El rol efectivo lo aporta el claim en cada prueba; aquí solo se garantiza existencia+activo."""
    from app.core.auth import hash_password
    from app.core.database import unit_of_work
    from app.models.models import Usuario

    with unit_of_work("CH") as db:
        if db.query(Usuario).filter(Usuario.username == "qa_user").first() is None:
            db.add(Usuario(
                username="qa_user",
                nombre_completo="QA User",
                password_hash=hash_password("Seed#2026-ok"),
                rol="Planeador",
                sede_codigo="CH",
                activo=True,
            ))
    yield
    with unit_of_work("CH") as db:
        u = db.query(Usuario).filter(Usuario.username == "qa_user").first()
        if u is not None:
            db.delete(u)


def _auth_for(role: str):
    return (
        patch(
            "app.core.auth.decode_access_token",
            return_value={"sub": "qa_user", "nombre": "QA User", "rol": role, "jti": "qa-jti"},
        ),
        patch("app.core.auth.verify_active_session_jti", return_value=True),
    )


def test_01_upload_validator_y_endpoints_ingestas():
    client = TestClient(app)
    p1, p2 = _auth_for("Planeador")
    with p1, p2:
        # Formato inválido (.csv) -> 400
        r_bad = client.post(
            "/api/ingestas/preview",
            headers=_HEADERS,
            files={"file": ("datos.csv", b"a,b\n1,2", "text/csv")},
        )
        assert r_bad.status_code == 400

        # Archivo vacío -> 400
        r_empty = client.post(
            "/api/ingestas/preview",
            headers=_HEADERS,
            files={"file": ("vacio.xlsx", b"", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )
        assert r_empty.status_code == 400

        # Excel válido -> preview sin mutar DB
        buf = io.BytesIO()
        pd.DataFrame([{"Bloque": "01", "Variedad": "Rio", "Tallos": 120}]).to_excel(
            buf, index=False, engine="openpyxl"
        )
        buf.seek(0)
        r_ok = client.post(
            "/api/ingestas/preview",
            headers=_HEADERS,
            files={"file": ("recep_test.xlsx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )
        assert r_ok.status_code == 200
        body = r_ok.json()
        assert body["ok"] is True
        assert body["filas"] == 1
        assert "Bloque" in body["columnas"]

        # Estado de frescura SSOT
        r_est = client.get("/api/ingestas/estado", headers=_HEADERS)
        assert r_est.status_code == 200
        fuentes = r_est.json().get("fuentes", [])
        claves = {f["clave"] for f in fuentes}
        assert {"siembra_activa", "recepcion_diaria", "camas_piloto", "pedido_consolidado", "presupuesto"}.issubset(claves)


def test_02_rbac_planner_vs_operador_en_parametrizacion_uploads():
    client = TestClient(app)

    # Operador no puede subir pedido en /api/parametrizacion/pedido/upload -> 403
    op1, op2 = _auth_for("Operador")
    with op1, op2:
        r_op = client.post(
            "/api/parametrizacion/pedido/upload",
            headers=_HEADERS,
            files={"file": ("bad.csv", b"x", "text/csv")},
        )
        assert r_op.status_code == 403

    # Planeador sí pasa RBAC en los 4 uploads de planeación (llega a validación de extensión -> 400)
    pl1, pl2 = _auth_for("Planeador")
    with pl1, pl2:
        for ep in (
            "/api/parametrizacion/variedades/upload",
            "/api/parametrizacion/siembras-historicas/upload",
            "/api/parametrizacion/pedido/upload",
            "/api/parametrizacion/presupuesto/upload",
        ):
            r_pl = client.post(
                ep,
                headers=_HEADERS,
                files={"file": ("bad.csv", b"x", "text/csv")},
            )
            assert r_pl.status_code == 400, f"Esperado 400 (RBAC ok) en {ep}, obtenido {r_pl.status_code}"

        # Planeador sigue bloqueado en rutas estrictamente Admin -> 403
        r_tema = client.post("/api/parametrizacion/tema", headers=_HEADERS, json={"theme_mode": "light"})
        assert r_tema.status_code == 403
        r_bak = client.post(
            "/api/parametrizacion/backup/restore",
            headers=_HEADERS,
            files={"file": ("fake.db", b"x", "application/octet-stream")},
        )
        assert r_bak.status_code == 403


def test_03_empalme_t1_t2_sin_valores_negativos():
    db = SessionLocal()
    try:
        limpiar_cache_forecast_3_tramos()
        df = generar_forecast_3_tramos(db, horizonte_semanas=52)
        assert not df.empty
        sem_cols = [c for c in df.columns if str(c).isdigit()]
        assert len(sem_cols) >= 40
        for c in sem_cols:
            assert (df[c] >= 0).all(), f"Valores negativos en semana {c}"
    finally:
        db.close()


def test_04_toggle_brand_profile_terraplan_regional_planning(tmp_path, monkeypatch):
    monkeypatch.delenv("SOP_BRAND_PROFILE", raising=False)
    tmp_prefs = tmp_path / "theme_preferences.json"
    client = TestClient(app)
    ad1, ad2 = _auth_for("Administrador")
    with ad1, ad2, patch("app.core.normalizers._theme_prefs_path", return_value=tmp_prefs):
        invalidate_all_sop_caches()
        b0 = client.get("/api/brand").json()
        assert b0["brand_accent_locked"] is True
        assert b0.get("white_label_active", False) is False

        r_rp = client.post(
            "/api/parametrizacion/tema",
            headers=_HEADERS,
            json={"brand_profile": "regional_planning", "palette": "cluster-agro"},
        )
        assert r_rp.status_code == 200
        rp = r_rp.json()
        assert rp["white_label_active"] is True
        assert rp["palette"] == "cluster-agro"
        assert rp["brand_accent_locked"] is False

        b1 = client.get("/api/brand").json()
        assert b1["monogram"] == "RP"
        assert b1["logo_disponible"] is False
        assert b1["logo_path"] == ""
        assert b1["palette"] == "cluster-agro"

        r_tp = client.post(
            "/api/parametrizacion/tema",
            headers=_HEADERS,
            json={"brand_profile": "terraplan", "palette": "salvia"},
        )
        assert r_tp.status_code == 200
        assert r_tp.json()["white_label_active"] is False
        assert r_tp.json()["brand_accent_locked"] is True
        invalidate_all_sop_caches()
