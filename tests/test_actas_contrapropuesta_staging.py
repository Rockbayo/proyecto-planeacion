"""Pruebas aisladas del flujo Plan Inicial -> Contrapropuesta EN_REVISION -> Plan Aprobado y Carga Directa."""
from contextlib import contextmanager
import io
from unittest.mock import patch

import openpyxl
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from api.main import app
from api.routers.corte_curvas_actas_router import _ACTAS_DATA_CACHE, _ACTAS_PLAN_CACHE
from app.core.config_provider import invalidate_config_cache
from app.core.database import Base, get_db
from app.models.config_models import OperacionGobernanzaConfig, SedeConfig, TenantBrandConfig
from app.models.models import PlanAprobado, Variedad


@pytest.fixture()
def isolated_actas(tmp_path):
    db_file = tmp_path / "actas_staging.db"
    eng = create_engine(f"sqlite:///{db_file.as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng)
    SessionTest = sessionmaker(autocommit=False, autoflush=False, bind=eng)

    with SessionTest() as db:
        db.add(TenantBrandConfig(nombre_comercial="Finca Actas"))
        db.add(OperacionGobernanzaConfig())
        db.add(SedeConfig(
            codigo="S2",
            nombre="Finca Sur",
            camas_comerciales_actual=200.0,
            camas_comerciales_reducida=200.0,
            area_productiva_actual_m2=7200.0,
            area_productiva_reducida_m2=7200.0,
            activa=True,
        ))
        db.add(Variedad(nombre="VAR_TEST", flor="Daisy", color="White", activo=True, aprov_pp=0.9, c1=1.0))
        db.commit()

    def _override_get_db():
        db = SessionTest()
        try:
            yield db
        finally:
            db.close()

    @contextmanager
    def _override_uow(_sede_id="CH"):
        db = SessionTest()
        try:
            yield db
            db.commit()
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    _ACTAS_PLAN_CACHE.clear()
    _ACTAS_DATA_CACHE.clear()
    invalidate_config_cache()
    auth_payload = {"sub": "test_admin", "rol": "Super Admin", "sede_codigo": "ALL", "jti": "act-jti"}
    with (
        patch("app.core.auth.decode_access_token", return_value=auth_payload),
        patch("app.core.auth.verify_active_session_jti", return_value=True),
        patch("app.core.database.unit_of_work", _override_uow),
        patch("app.core.cache_manager.invalidate_all_sop_caches", return_value=None),
    ):
        yield TestClient(app), SessionTest, {"Authorization": "Bearer test", "X-Sede-Id": "S2"}

    _ACTAS_PLAN_CACHE.clear()
    _ACTAS_DATA_CACHE.clear()
    app.dependency_overrides.clear()
    invalidate_config_cache()
    eng.dispose()


def _make_xlsx_bytes(rows: list[dict]) -> bytes:
    buf = io.BytesIO()
    pd.DataFrame(rows).to_excel(buf, index=False)
    return buf.getvalue()


def test_contrapropuesta_en_revision_persiste_y_aprueba_sin_recalcular(isolated_actas):
    client, SessionTest, headers = isolated_actas

    df_prod = pd.DataFrame([{
        "Semana": "202705",
        "Flor": "Daisy",
        "Color": "White",
        "Variedad": "VAR_TEST",
        "Tallos Pedidos (Plan)": 5000.0,
        "Tallos a Producir (Capacidad)": 4500.0,
        "Diferencia": -500.0,
    }])
    df_contra = pd.DataFrame([{
        "Semana": "202705",
        "Flower": "Daisy",
        "Color": "White",
        "Variedad": "VAR_TEST",
        "Tallos Solicitados (Plan)": 5000.0,
        "Suma de Tallos": 4500.0,
    }])
    df_bw = pd.DataFrame()
    xlsx_bytes = _make_xlsx_bytes([{"Flower": "Daisy", "Color": "White", "Variedad": "VAR_TEST", "Semana": 202705, "Suma de Tallos": 5000}])

    with patch("app.services.produccion_service.process_plan_produccion", return_value=(df_prod, df_contra, df_bw)) as mock_proc:
        r_up = client.post(
            "/api/actas/plan/upload",
            files={"file": ("plan_sem.xlsx", xlsx_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
            headers=headers,
        )
        assert r_up.status_code == 200, r_up.text
        up = r_up.json()
        assert up["estado"] == "EN_REVISION"
        assert up["tallos_solicitados"] == 5000.0
        assert up["tallos_contrapropuesta"] == 4500.0
        assert mock_proc.call_count == 1

    # Simular reinicio / días después vaciando cachés en RAM
    _ACTAS_PLAN_CACHE.clear()
    _ACTAS_DATA_CACHE.clear()

    r_act = client.get("/api/actas", headers=headers)
    assert r_act.status_code == 200, r_act.text
    pend = r_act.json().get("contrapropuesta_pendiente")
    assert pend is not None
    assert pend["estado"] == "EN_REVISION"
    assert pend["archivo"] == "plan_sem.xlsx"
    assert pend["tallos_contrapropuesta"] == 4500.0

    # Exportación multi-sede usa sheet_name = S2 (no CH fijo)
    r_exp = client.get("/api/actas/plan/contrapropuesta/export", headers=headers)
    assert r_exp.status_code == 200, r_exp.text
    wb = openpyxl.load_workbook(io.BytesIO(r_exp.content))
    assert "S2" in wb.sheetnames

    # Aprobar en firme sin volver a llamar process_plan_produccion
    with patch("app.services.produccion_service.process_plan_produccion", side_effect=AssertionError("No debe recalcular")):
        r_save = client.post("/api/actas/plan/guardar", json={"aplicar_meta_productividad": False}, headers=headers)
        assert r_save.status_code == 200, r_save.text

    _ACTAS_DATA_CACHE.clear()
    r_act2 = client.get("/api/actas", headers=headers)
    assert r_act2.status_code == 200
    assert r_act2.json().get("contrapropuesta_pendiente") is None

    with SessionTest() as db:
        saved = db.query(PlanAprobado).filter_by(variedad="VAR_TEST").all()
        assert len(saved) == 1
        assert saved[0].tallos_producir == 4500.0


def test_carga_directa_plan_aprobado_final_y_descarte(isolated_actas):
    client, SessionTest, headers = isolated_actas

    xlsx_final = _make_xlsx_bytes([
        {"Semana": 202708, "Flor": "Daisy", "Color": "White", "Variedad": "VAR_TEST", "Tallos Pedidos (Plan)": 6200, "Tallos a Producir (Capacidad)": 6200},
    ])
    with patch("app.services.produccion_service.process_plan_produccion", side_effect=AssertionError("No debe generar contrapropuesta")):
        r = client.post(
            "/api/actas/plan/aprobado/upload",
            files={"file": ("plan_aprobado_final.xlsx", xlsx_final, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
            headers=headers,
        )
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["ok"] is True
        assert d["registros_cargados"] == 1
        assert d["tallos_aprobados"] == 6200.0

    with SessionTest() as db:
        row = db.query(PlanAprobado).filter_by(semana="202708", variedad="VAR_TEST").first()
        assert row is not None
        assert row.tallos_producir == 6200.0
