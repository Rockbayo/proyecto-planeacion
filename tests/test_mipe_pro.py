"""Pruebas aisladas de Fase T8: MIPE Pro (Catálogo, Rotación LRU, Mezclas, Monitoreo y Almacén) sin PLANEACION_DB_PATH."""
import io
import json
from unittest.mock import patch

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from api.main import app
from app.core.database import Base, get_db
from app.models.config_models import SedeConfig


@pytest.fixture()
def isolated_client(tmp_path):
    db_file = tmp_path / "test_t8_mipe.db"
    eng = create_engine(f"sqlite:///{db_file.as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng)
    SessionTest = sessionmaker(autocommit=False, autoflush=False, bind=eng)

    with SessionTest() as seed_db:
        seed_db.add(SedeConfig(codigo="CH", nombre="Finca MIPE T8"))
        seed_db.commit()

    def _override_get_db():
        db = SessionTest()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    auth_payload = {"sub": "test_admin", "rol": "Super Admin", "sede_codigo": "ALL", "jti": "t8-jti"}
    with patch("app.core.auth.decode_access_token", return_value=auth_payload), patch(
        "app.core.auth.verify_active_session_jti", return_value=True
    ):
        yield TestClient(app), {"Authorization": "Bearer test", "X-Sede-Id": "CH"}

    app.dependency_overrides.clear()
    eng.dispose()


def test_mipe_catalogo_importar_json_y_excel_y_rotacion(isolated_client):
    client, headers = isolated_client

    # 1. Importar JSON excelDB
    json_payload = json.dumps({
        "excelDB": [
            {"producto": "VERTIMEC", "tipo": "ACARICIDA", "ingrediente_activo": "Abamectina", "dosis_litro": 0.6, "frac_irac": "6", "reentrada": 12, "blancos": "Acaros, Minador"},
            {"producto": "TRACER", "tipo": "INSECTICIDA", "ingrediente_activo": "Spinosad", "dosis_litro": 0.4, "frac_irac": "5", "reentrada": 4, "blancos": "Trips"},
        ]
    }).encode("utf-8")
    r_j = client.post(
        "/api/campo/mipe/catalogo/importar",
        files={"file": ("Backup_Fumigacion.json", json_payload, "application/json")},
        headers=headers,
    )
    assert r_j.status_code == 200, r_j.text
    assert r_j.json()["importados"] == 2

    # 2. Importar hoja Dosis Excel
    df_dosis = pd.DataFrame([
        {"Tipo": "FUNGUICIDA", "Producto Comercial": "SWITCH", "Ingrediente Activo": "Cyprodinil+Fludioxonil", "Dosis/L": 0.8, "FRAC/IRAC": "9+12", "Reentrada": 12, "Blancos": "Botrytis"},
    ])
    buf_d = io.BytesIO()
    with pd.ExcelWriter(buf_d, engine="openpyxl") as w:
        df_dosis.to_excel(w, index=False, sheet_name="Dosis")
    r_x = client.post(
        "/api/campo/mipe/catalogo/importar",
        files={"file": ("Catalogo.xlsx", buf_d.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        headers=headers,
    )
    assert r_x.status_code == 200, r_x.text

    r_cat = client.get("/api/campo/mipe/catalogo", headers=headers)
    assert r_cat.status_code == 200
    assert r_cat.json()["total"] == 3

    # 3. Importar hoja Rotación Excel
    df_rot = pd.DataFrame([
        {"Semana": "SEM 4", "Blanco/Plaga": "Trips", "Estadio": "Adultos", "Producto Sugerido": "TRACER", "Alternativo": "VERTIMEC", "FRAC/IRAC": "5"},
    ])
    buf_r = io.BytesIO()
    with pd.ExcelWriter(buf_r, engine="openpyxl") as w:
        df_rot.to_excel(w, index=False, sheet_name="Rotación")
    r_rot = client.post(
        "/api/campo/mipe/rotacion/importar",
        files={"file": ("Rotacion.xlsx", buf_r.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        headers=headers,
    )
    assert r_rot.status_code == 200, r_rot.text
    assert r_rot.json()["importados"] == 1


def test_mipe_mezcla_lru_alerta_frac_monitoreo_y_almacen(isolated_client):
    client, headers = isolated_client

    # Crear mezcla multi-producto en Bloque 01
    r_mix = client.post(
        "/api/campo/mipe/mezcla",
        json={
            "fecha_programada": "2026-12-28",
            "hora_programada": "06:00",
            "semana_aplicacion": "202653",
            "bloque": "01",
            "edad_cultivo_sem": 4,
            "num_camas": 10,
            "vol_por_cama_l": 5.0,
            "equipo": "LANZA 3 SALIDAS",
            "direccion": "LANZA EN DUCHA",
            "bombero": "Carlos",
            "productos": [
                {"producto_ingrediente": "TRACER", "objetivo_plaga": "Trips", "dosis_litro": 0.5, "frac_irac": "5", "periodo_reentrada_h": 4},
                {"producto_ingrediente": "SWITCH", "objetivo_plaga": "Botrytis", "dosis_litro": 1.0, "frac_irac": "9+12", "periodo_reentrada_h": 12},
            ],
        },
        headers=headers,
    )
    assert r_mix.status_code == 200, r_mix.text
    mix_res = r_mix.json()
    assert mix_res["volumen_agua_l"] == 50.0
    assert mix_res["reentrada_segura_hora"] == "18:00"
    assert len(mix_res["ids"]) == 2

    # Sugerencia LRU debe detectar FRAC '5' aplicado recientemente en Bloque 01
    r_sug = client.get("/api/campo/mipe/sugerir?bloque=01&frac_check=5", headers=headers)
    assert r_sug.status_code == 200
    assert r_sug.json()["alerta_frac"] is True

    # Monitoreo Semanal
    r_mon = client.post(
        "/api/campo/mipe/monitoreo",
        json={"fecha": "2026-12-28", "bloque": "01", "semana_cultivo": 4, "num_camas": 10, "pct_trips": 3.5, "pct_rb": 0.5, "pct_bot": 1.2},
        headers=headers,
    )
    assert r_mon.status_code == 200
    r_mon_get = client.get("/api/campo/mipe/monitoreo", headers=headers)
    assert r_mon_get.json()["kpis"]["prom_trips_pct"] == 3.5

    # Orden de Almacén + Export .xlsx
    r_alm = client.get("/api/campo/mipe/almacen?semana=202653", headers=headers)
    assert r_alm.status_code == 200
    prods = {i["producto"]: i["cantidad_total"] for i in r_alm.json()["items"]}
    assert prods["TRACER"] == 25.0
    assert prods["SWITCH"] == 50.0

    r_exp = client.get("/api/campo/mipe/almacen/export?semana=202653", headers=headers)
    assert r_exp.status_code == 200
    assert len(r_exp.content) > 100


def test_mipe_importacion_formatos_reales_json_y_matriz(isolated_client):
    client, headers = isolated_client

    # 1. JSON estilo Backup_Fumigacion (claves MAYÚSCULAS + NBSP)
    json_real = json.dumps({
        "excelDB": [{
            "TIPO DE AGROQUIMICO": "ACARICIDAS ",
            "PRODUCTO (NOMBRE COMERCIAL)": "IMPERIUS",
            "CASA\xa0COMERCIAL": "INTEROC S.A",
            "INGREDIENTE ACTIVO": "DIAFENTHIURION 312.5 + TETRADIFON 160",
            "DOSIS / LITRO": "0.8",
            "FRAC/IRAC": "12A+12D",
            "REGISTRO VENTA ICA O REGISTRO NACIONAL ICA": "PL00003682022",
            "CULTIVOS REGISTRADOS": "ORNAMENTALES",
            "BLANCOS BIOLOGICOS DE REGISTRO": "ACAROS",
            "CATEGORIA TOXICOLOGICA": "IV",
            "PERIODO DE RE-ENTRADA": "12 HORAS\xa0",
        }]
    }).encode("utf-8")
    r_j = client.post(
        "/api/campo/mipe/catalogo/importar",
        files={"file": ("Backup.json", json_real, "application/json")},
        headers=headers,
    )
    assert r_j.status_code == 200
    assert r_j.json()["importados"] == 1
    cat_items = client.get("/api/campo/mipe/catalogo", headers=headers).json()["items"]
    assert cat_items[0]["producto_comercial"] == "IMPERIUS"
    assert cat_items[0]["periodo_reentrada_horas"] == 12.0

    # 2. Excel estilo Rotacion corporativa (encabezado Dosis en fila 5 y matriz SEM en filas 7-8)
    df_dosis_real = pd.DataFrame([
        ["ROTACION PLAGUICIDAS", "", "", "", ""],
        ["", "", "", "", ""],
        ["", "", "", "", ""],
        ["TIPO PRODUCTO", "PRODUCTO (NOMBRE COMERCIAL)", "DOSIS / LITRO o DOSIS/CAMA (DRENCH)", "FRAC / IRAC", "PERIODO RE-ENTRADA"],
        ["ACARICIDA", "ARACNIUM PRO", "0.3", "20D", "4 HORAS"],
    ])
    buf_d = io.BytesIO()
    with pd.ExcelWriter(buf_d, engine="openpyxl") as w:
        df_dosis_real.to_excel(w, index=False, header=False, sheet_name="Dosis")
    r_xd = client.post(
        "/api/campo/mipe/catalogo/importar",
        files={"file": ("Rotacion_Real.xlsx", buf_d.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        headers=headers,
    )
    assert r_xd.status_code == 200, r_xd.text
    assert r_xd.json()["importados"] == 1

    df_rot_real = pd.DataFrame([
        ["TITULO", "", "", ""],
        ["SEM", "ACAROS", "", "TRIPS"],
        ["", "ADULTO", "HUEVO", "DRENCH"],
        [1, "IMPERIUS (12A+12D) o POLO 500 SC (12A)", "", "ACUAFIN 440 EW (1B)"],
    ])
    buf_r = io.BytesIO()
    with pd.ExcelWriter(buf_r, engine="openpyxl") as w:
        df_rot_real.to_excel(w, index=False, header=False, sheet_name="Rotación")
    r_xr = client.post(
        "/api/campo/mipe/rotacion/importar",
        files={"file": ("Rotacion_Real.xlsx", buf_r.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        headers=headers,
    )
    assert r_xr.status_code == 200, r_xr.text
    assert r_xr.json()["importados"] == 2
    rot_items = client.get("/api/campo/mipe/rotacion", headers=headers).json()["items"]
    assert any(x["blanco_plaga"] == "ACAROS" and x["frac_irac"] == "12A+12D" for x in rot_items)
    assert any(x["blanco_plaga"] == "TRIPS" and x["metodo"] == "Drench" for x in rot_items)
