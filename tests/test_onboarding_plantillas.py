"""Pruebas de Fase T2: Plantillas oficiales, importación de Bloques/Camas y Salud Onboarding."""
import io
from pathlib import Path
from unittest.mock import patch

import pandas as pd
from fastapi.testclient import TestClient

from api.main import app
from app.core import database as db_mod
from app.core.cache_manager import invalidate_all_sop_caches
from app.core.config_provider import invalidate_config_cache
from app.models.config_models import SedeConfig


def test_generar_plantillas_oficiales():
    client = TestClient(app)
    super_claims = {"sub": "test_admin", "nombre": "Test Admin", "rol": "Super Admin", "jti": "test-jti"}
    headers = {"Authorization": "Bearer t", "X-Sede-Id": "CH"}

    with (
        patch("app.core.auth.decode_access_token", return_value=super_claims),
        patch("app.core.auth.verify_active_session_jti", return_value=True),
    ):
        for tipo in ("bloques_camas", "variedades", "siembra_actual", "presupuesto"):
            resp = client.get(f"/api/plantillas/{tipo}/download", headers=headers)
            assert resp.status_code == 200, f"Fallo plantilla {tipo}: {resp.text}"
            xl = pd.ExcelFile(io.BytesIO(resp.content))
            assert len(xl.sheet_names) >= 2
            assert "Instrucciones" in xl.sheet_names

        bad = client.get("/api/plantillas/invalida/download", headers=headers)
        assert bad.status_code == 400


def test_importar_estructura_bloques_camas_y_salud_aislada(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("SOP_DATA_DIR", str(tmp_path))
    sede_qa = "ONBQA"
    invalidate_config_cache()
    invalidate_all_sop_caches()

    try:
        with db_mod.unit_of_work("CH") as ch_db:
            if not ch_db.query(SedeConfig).filter(SedeConfig.codigo == sede_qa).first():
                ch_db.add(SedeConfig(codigo=sede_qa, nombre="Finca Onboarding QA", tipo_cultivo="perenne", activa=True))
        with db_mod.unit_of_work(sede_qa) as qa_db:
            qa_db.add(SedeConfig(codigo=sede_qa, nombre="Finca Onboarding QA", tipo_cultivo="perenne", activa=True))

        df = pd.DataFrame([
            {"Bloque": "01", "Nave": "01", "Lado": "A", "Cama": "001", "Area_m2": 36.0, "Es_Comercial": "SI", "Activa": "SI"},
            {"Bloque": "01", "Nave": "01", "Lado": "B", "Cama": "001", "Area_m2": 36.0, "Es_Comercial": "SI", "Activa": "SI"},
            {"Bloque": "02", "Nave": "01", "Lado": "A", "Cama": "001", "Area_m2": 40.0, "Es_Comercial": "SI", "Activa": "SI"},
            {"Bloque": "INV", "Nave": "01", "Lado": "A", "Cama": "001", "Area_m2": 30.0, "Es_Comercial": "NO", "Activa": "SI"},
        ])
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine="openpyxl") as writer:
            df.to_excel(writer, index=False, sheet_name="Estructura")

        client = TestClient(app)
        super_claims = {"sub": "test_admin", "nombre": "Test Admin", "rol": "Super Admin", "jti": "test-jti-onb"}
        headers = {"Authorization": "Bearer t", "X-Sede-Id": sede_qa}

        with (
            patch("app.core.auth.decode_access_token", return_value=super_claims),
            patch("app.core.auth.verify_active_session_jti", return_value=True),
        ):
            r_up = client.post(
                "/api/parametrizacion/estructura/upload",
                headers=headers,
                files={"file": ("estructura.xlsx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
            )
            assert r_up.status_code == 200, r_up.text
            res = r_up.json()["resultado"]
            assert res["bloques"] == 3
            assert res["camas_totales"] == 4
            assert res["camas_comerciales"] == 3
            assert res["camas_inv"] == 1
            assert res["area_comercial_m2"] == 112.0

            r_sal = client.get("/api/onboarding/salud", headers=headers)
            assert r_sal.status_code == 200
            salud = r_sal.json()
            assert salud["bloques_count"] == 3
            assert salud["camas_maestro_count"] == 4
            # El onboarding evalúa 8 pasos (se añadieron temporadas y presupuesto); se valida
            # el conjunto EXACTO de claves, no solo la cantidad.
            assert {c["key"] for c in salud["checks"]} == {
                "identidad", "metas", "temporadas", "cultivos",
                "estructura", "variedades", "siembras", "presupuesto",
            }
    finally:
        invalidate_all_sop_caches()
        invalidate_config_cache()
        with db_mod.unit_of_work("CH") as ch_db:
            ch_db.query(SedeConfig).filter(SedeConfig.codigo == sede_qa).delete(synchronize_session=False)
        entry = db_mod._SEDE_ENGINES.pop(sede_qa, None)
        if entry is not None:
            eng = entry[0] if isinstance(entry, tuple) else entry
            eng.dispose()
