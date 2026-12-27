"""Pruebas de Fase T2: Plantillas oficiales, importación de Bloques/Camas y Salud Onboarding."""
import io
import shutil
import tempfile
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from api.main import app
from app.core.auth import create_access_token


@pytest.fixture()
def isolated_client(monkeypatch):
    src_db = Path(__file__).resolve().parent.parent / "data" / "planeacion.db"
    tmp_dir = Path(tempfile.mkdtemp(prefix="tp_onb_"))
    dst_db = tmp_dir / "planeacion.db"
    shutil.copy2(src_db, dst_db)
    monkeypatch.setenv("PLANEACION_DB_PATH", str(dst_db))
    monkeypatch.setattr("app.core.auth.verify_active_session_jti", lambda *_args, **_kwargs: True)

    token = create_access_token({"sub": "test_admin", "rol": "Super Admin", "sede_codigo": "ALL", "jti": "test-jti"})
    headers = {"Authorization": f"Bearer {token}", "X-Sede-Id": "CH"}

    yield TestClient(app), headers

    shutil.rmtree(tmp_dir, ignore_errors=True)


def test_generar_plantillas_oficiales(isolated_client):
    client, headers = isolated_client
    for tipo in ("bloques_camas", "variedades", "siembra_actual", "presupuesto"):
        resp = client.get(f"/api/plantillas/{tipo}/download", headers=headers)
        assert resp.status_code == 200, f"Fallo plantilla {tipo}: {resp.text}"
        xl = pd.ExcelFile(io.BytesIO(resp.content))
        assert len(xl.sheet_names) >= 2
        assert "Instrucciones" in xl.sheet_names

    bad = client.get("/api/plantillas/invalida/download", headers=headers)
    assert bad.status_code == 400


def test_importar_estructura_bloques_camas_y_salud(isolated_client):
    from app.core.database import unit_of_work
    from app.services.plantillas_service import importar_estructura_excel, obtener_salud_onboarding

    df = pd.DataFrame([
        {"Bloque": "01", "Nave": "01", "Lado": "A", "Cama": "001", "Area_m2": 36.0, "Es_Comercial": "SI", "Activa": "SI"},
        {"Bloque": "01", "Nave": "01", "Lado": "B", "Cama": "001", "Area_m2": 36.0, "Es_Comercial": "SI", "Activa": "SI"},
        {"Bloque": "02", "Nave": "01", "Lado": "A", "Cama": "001", "Area_m2": 40.0, "Es_Comercial": "SI", "Activa": "SI"},
        {"Bloque": "INV", "Nave": "01", "Lado": "A", "Cama": "001", "Area_m2": 30.0, "Es_Comercial": "NO", "Activa": "SI"},
    ])
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Estructura")

    with unit_of_work("CH") as db:
        res = importar_estructura_excel(buf.getvalue(), db=db, sede_codigo="CH")
        assert res["ok"] is True
        assert res["bloques"] == 3
        assert res["camas_totales"] == 4
        assert res["camas_comerciales"] == 3
        assert res["camas_inv"] == 1
        assert res["area_comercial_m2"] == 112.0

        salud = obtener_salud_onboarding(db, sede_codigo="CH")
        assert salud["bloques_count"] == 3
        assert salud["camas_maestro_count"] == 4
        assert len(salud["checks"]) == 6
