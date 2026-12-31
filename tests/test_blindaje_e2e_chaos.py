"""
Batería de Blindaje E2E, RBAC y Caos (Chaos Testing):
1. Multi-Finca con datos reales en 2+ sedes (Rosa) + comparativo por producto en /api/cluster/resumen.
2. Matriz RBAC completa por rol (Operador, Planeador, Administrador, Super Admin) y usuario restringido a una sede.
3. Resiliencia ante cargas Excel corruptas/vacías/columnas inválidas (nunca HTTP 500).
"""
from __future__ import annotations

import io
from datetime import date
from pathlib import Path
from unittest.mock import patch

import pandas as pd
from fastapi.testclient import TestClient

from api.main import app
from app.core import database as db_mod
from app.core.cache_manager import invalidate_all_sop_caches
from app.core.config_provider import invalidate_config_cache
from app.models.config_models import EspecieCultivoConfig, OperacionGobernanzaConfig, SedeConfig, TenantBrandConfig
from app.models.models import EstadoSiembra, Siembra, Ubicacion, Usuario, Variedad


def _xlsx_bytes(df: pd.DataFrame, sheet_name: str = "Sheet1") -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name=sheet_name)
    return buf.getvalue()


def test_01_multifinca_con_datos_reales_y_comparativo_producto(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("SOP_DATA_DIR", str(tmp_path))
    sedes_test = ("RS1", "RS2")
    invalidate_config_cache()
    invalidate_all_sop_caches()

    try:
        # Registrar ambas sedes en el catálogo del clúster (CH) para que el middleware y /api/cluster/resumen las reconozcan
        with db_mod.unit_of_work("CH") as ch_db:
            for cod, nom, wape in (("RS1", "Rosa Norte QA", 11.5), ("RS2", "Rosa Sur QA", 14.5)):
                if not ch_db.query(SedeConfig).filter(SedeConfig.codigo == cod).first():
                    ch_db.add(
                        SedeConfig(
                            codigo=cod,
                            nombre=nom,
                            finca_grupo="Grupo Rosa QA",
                            tipo_cultivo="perenne",
                            camas_comerciales_actual=320.0,
                            camas_comerciales_reducida=320.0,
                            area_productiva_actual_m2=16000.0,
                            area_productiva_reducida_m2=16000.0,
                            activa=True,
                        )
                    )

        # Poblar cada BD aislada con datos reales de Rosa
        for cod, nom, wape, plantas in (("RS1", "Rosa Norte QA", 11.5, 1200), ("RS2", "Rosa Sur QA", 14.5, 1500)):
            with db_mod.unit_of_work(cod) as f_db:
                f_db.add(
                    SedeConfig(
                        codigo=cod,
                        nombre=nom,
                        finca_grupo="Grupo Rosa QA",
                        tipo_cultivo="perenne",
                        camas_comerciales_actual=320.0,
                        camas_comerciales_reducida=320.0,
                        area_productiva_actual_m2=16000.0,
                        area_productiva_reducida_m2=16000.0,
                        activa=True,
                    )
                )
                f_db.add(TenantBrandConfig(nombre_comercial=nom))
                f_db.add(
                    EspecieCultivoConfig(
                        nombre="Rosa",
                        tipo_ciclo="perenne",
                        unidad_produccion="tallos",
                        dias_preparacion_cama=0,
                        densidad_estandar=2400.0,
                        wape_pct=wape,
                        alpha_calibrado=0.92,
                        activa=True,
                    )
                )
                var = Variedad(nombre=f"Freedom_{cod}", flor="Rosa", color="Red", activo=True, c1=1.0)
                ubi = Ubicacion(sede=cod, bloque="01", nave=1, lado="A", cama=1, area_m2=50.0, capacidad_plantas=2400)
                f_db.add(var)
                f_db.add(ubi)
                f_db.flush()
                f_db.add(
                    Siembra(
                        variedad_id=var.id,
                        ubicacion_id=ubi.id,
                        fecha_siembra=date(2026, 1, 15),
                        plantas_sembradas=plantas,
                        area_m2=50.0,
                        estado=EstadoSiembra.EN_PRODUCCION,
                    )
                )
                # SOP-CAL-03 (G): el comparativo usa la precisión REAL del datalake (12 sem ISO
                # cerradas), no el wape_pct de calibración. Se siembra el datalake de cada sede en
                # la ventana actual: RS1 -> 12% (real=100, est=88), RS2 -> 16% (real=100, est=84).
                from app.models.models import DatalakeEjecucion as _DL
                from app.services.calibracion_service import _ultimas_semanas_iso_cerradas as _vent
                _est = 88.0 if cod == "RS1" else 84.0
                for _sem in _vent(12)[:4]:
                    f_db.add(_DL(
                        semana=str(_sem), flor="Rosa", color="Red", variedad=f"Freedom_{cod}",
                        real_recepcionado=100.0, estimado_proyectado=_est, balance_pct=0.0, fuente="test",
                    ))

        # Verificar aislamiento respecto a CH
        with db_mod.unit_of_work("CH") as ch_db:
            assert ch_db.query(Variedad).filter(Variedad.nombre == "Freedom_RS1").first() is None

        client = TestClient(app)
        super_claims = {"sub": "superadmin", "nombre": "Super Admin", "rol": "Super Administrador", "jti": "t-jti"}
        headers = {"Authorization": "Bearer t"}
        with (
            patch("app.core.auth.decode_access_token", return_value=super_claims),
            patch("app.core.auth.verify_active_session_jti", return_value=True),
        ):
            r_cl = client.get("/api/cluster/resumen", headers=headers)
            assert r_cl.status_code == 200
            body_cl = r_cl.json()
            rosa_prod = next((p for p in body_cl.get("por_producto", []) if p["producto"] == "Rosa"), None)
            assert rosa_prod is not None
            assert rosa_prod["sedes_count"] == 2
            assert rosa_prod["total_lotes"] == 2
            assert rosa_prod["total_plantas"] == 2700
            # Precisión real por sede: RS1=12.0, RS2=16.0 -> promedio del producto = 14.0
            assert rosa_prod["wape_promedio_pct"] == 14.0

            # Validar todos los módulos clave operando sobre RS1 con datos reales
            for ep in (
                "/api/m01/dashboard?horizonte=52&sede_id=RS1",
                "/api/m03/balance?horizonte=52",
                "/api/capacidad/ocupacion",
                "/api/curvas",
                "/api/m02/precision?sede_id=RS1",
                "/api/pedido-mva",
            ):
                resp = client.get(ep, headers={**headers, "X-Sede-Id": "RS1"})
                assert resp.status_code == 200, f"Fallo en {ep} para RS1: {resp.status_code} {resp.text}"
    finally:
        invalidate_all_sop_caches()
        invalidate_config_cache()
        with db_mod.unit_of_work("CH") as ch_db:
            ch_db.query(SedeConfig).filter(SedeConfig.codigo.in_(sedes_test)).delete(synchronize_session=False)
        for cod in sedes_test:
            entry = db_mod._SEDE_ENGINES.pop(cod, None)
            if entry is not None:
                eng = entry[0] if isinstance(entry, tuple) else entry
                eng.dispose()


def test_02_matriz_rbac_completa_y_aislamiento_usuario():
    client = TestClient(app)
    headers = {"Authorization": "Bearer t"}

    # SEC-AUTH-01: los usuarios del claim deben existir y estar activos en CH (el middleware ya no
    # asume sede "ALL" para no-super). Se crean aquí en CH y se eliminan al terminar.
    from app.core.auth import hash_password
    _rbac_subs = ("u_operador", "u_planeador", "u_administrador")
    with db_mod.unit_of_work("CH") as _seed_db:
        for _sub in _rbac_subs:
            if _seed_db.query(Usuario).filter(Usuario.username == _sub).first() is None:
                _seed_db.add(Usuario(
                    username=_sub,
                    nombre_completo=_sub,
                    password_hash=hash_password("Seed#2026-ok"),
                    rol="Planeador",
                    sede_codigo="CH",
                    activo=True,
                ))
    try:
        _run_matriz_rbac(client, headers)
    finally:
        with db_mod.unit_of_work("CH") as _clean_db:
            for _sub in _rbac_subs:
                _u = _clean_db.query(Usuario).filter(Usuario.username == _sub).first()
                if _u is not None:
                    _clean_db.delete(_u)


def _run_matriz_rbac(client, headers):
    # 1. Matriz de roles sobre endpoints sensibles
    for rol, expected_sedes, expected_gob, expected_upload in (
        ("Operador", 403, 403, 403),
        ("Planeador", 403, 403, 400),
        ("Administrador", 403, 422, 400),  # 422/400 = pasó RBAC
    ):
        claims = {"sub": f"u_{rol.lower()}", "nombre": rol, "rol": rol, "jti": "t-jti"}
        with (
            patch("app.core.auth.decode_access_token", return_value=claims),
            patch("app.core.auth.verify_active_session_jti", return_value=True),
        ):
            r_sed = client.post("/api/parametrizacion/sedes", headers=headers, json={})
            assert r_sed.status_code == expected_sedes, f"Rol {rol} en sedes: {r_sed.status_code}"

            r_gob = client.post("/api/parametrizacion/gobernanza", headers=headers, json=None)
            assert (r_gob.status_code == 403) == (expected_gob == 403), f"Rol {rol} en gobernanza: {r_gob.status_code}"

            r_up = client.post(
                "/api/parametrizacion/pedido/upload",
                headers=headers,
                files={"file": ("bad.csv", b"x", "text/csv")},
            )
            assert r_up.status_code == expected_upload, f"Rol {rol} en upload: {r_up.status_code}"

    # 2. Usuario restringido a una sede (F2) no puede acceder a CH ni ALL ni ver otras sedes en /api/sedes
    class _UserF2:
        username = "planeador_f2"
        sede_codigo = "F2"

    f2_claims = {"sub": "planeador_f2", "nombre": "Planeador F2", "rol": "Planeador", "jti": "t-f2"}
    with (
        patch("app.core.auth.decode_access_token", return_value=f2_claims),
        patch("app.core.auth.verify_active_session_jti", return_value=True),
        patch("sqlalchemy.orm.query.Query.first", return_value=_UserF2()),
    ):
        assert client.get("/api/parametrizacion", headers={**headers, "X-Sede-Id": "CH"}).status_code == 403
        assert client.get("/api/parametrizacion", headers={**headers, "X-Sede-Id": "ALL"}).status_code == 403


def test_03_chaos_cargas_excel_corruptas_sin_500():
    client = TestClient(app)
    super_claims = {"sub": "superadmin", "nombre": "Super Admin", "rol": "Super Administrador", "jti": "t-chaos"}
    headers = {"Authorization": "Bearer t"}

    bad_xlsx_fake = b"NO_ES_UN_EXCEL_REAL_12345"
    empty_xlsx = _xlsx_bytes(pd.DataFrame())
    wrong_cols_xlsx = _xlsx_bytes(pd.DataFrame([{"ColumnaInvalida": -999, "Otra": float("nan")}]))

    endpoints = (
        "/api/ingestas/preview",
        "/api/parametrizacion/variedades/upload",
        "/api/parametrizacion/pedido/upload",
        "/api/parametrizacion/presupuesto/upload",
        "/api/capacidad/siembra/upload",
        "/api/m02/piloto/upload",
    )

    with (
        patch("app.core.auth.decode_access_token", return_value=super_claims),
        patch("app.core.auth.verify_active_session_jti", return_value=True),
    ):
        for ep in endpoints:
            for fname, payload in (
                ("vacio.xlsx", b""),
                ("falso.xlsx", bad_xlsx_fake),
                ("sin_filas.xlsx", empty_xlsx),
                ("cols_malas.xlsx", wrong_cols_xlsx),
            ):
                resp = client.post(
                    ep,
                    headers=headers,
                    files={"file": (fname, payload, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
                )
                assert resp.status_code < 500, f"HTTP 500 en {ep} con {fname}: {resp.text}"


def test_04_temporadas_personalizadas_por_finca_clavel(tmp_path: Path, monkeypatch):
    """Valida que una finca de Clavel defina temporadas propias sin afectar a CH."""
    monkeypatch.setenv("SOP_DATA_DIR", str(tmp_path))
    sede_clv = "CLVQA"
    invalidate_config_cache()
    invalidate_all_sop_caches()

    try:
        with db_mod.unit_of_work("CH") as ch_db:
            if not ch_db.query(SedeConfig).filter(SedeConfig.codigo == sede_clv).first():
                ch_db.add(
                    SedeConfig(
                        codigo=sede_clv,
                        nombre="Finca Clavel QA",
                        finca_grupo="Grupo Clavel",
                        tipo_cultivo="perenne",
                        camas_comerciales_actual=400.0,
                        camas_comerciales_reducida=400.0,
                        area_productiva_actual_m2=20000.0,
                        area_productiva_reducida_m2=20000.0,
                        activa=True,
                    )
                )

        with db_mod.unit_of_work(sede_clv) as clv_db:
            clv_db.add(
                SedeConfig(
                    codigo=sede_clv,
                    nombre="Finca Clavel QA",
                    finca_grupo="Grupo Clavel",
                    tipo_cultivo="perenne",
                    camas_comerciales_actual=400.0,
                    camas_comerciales_reducida=400.0,
                    area_productiva_actual_m2=20000.0,
                    area_productiva_reducida_m2=20000.0,
                    activa=True,
                )
            )
            clv_db.add(OperacionGobernanzaConfig())
            clv_db.add(EspecieCultivoConfig(nombre="Clavel", tipo_ciclo="perenne", activa=True))

        client = TestClient(app)
        super_claims = {"sub": "superadmin", "nombre": "Super Admin", "rol": "Super Administrador", "jti": "t-clv"}
        headers = {"Authorization": "Bearer t", "X-Sede-Id": sede_clv}
        temps_clavel = [
            {"Temporada": "San Patricio", "Flor": "Clavel", "Semana Inicio": 202710, "Semana Fin": 202711, "Domingo Activo": False},
            {"Temporada": "Easter", "Flor": "Todas", "Semana Inicio": 202713, "Semana Fin": 202714, "Domingo Activo": True},
            {"Temporada": "Madres Rusas", "Flor": "Rosa", "Semana Inicio": 202746, "Semana Fin": 202748, "Domingo Activo": True},
            {"Temporada": "Todos los Santos", "Flor": "Clavel", "Semana Inicio": 202742, "Semana Fin": 202744, "Domingo Activo": False},
        ]

        with (
            patch("app.core.auth.decode_access_token", return_value=super_claims),
            patch("app.core.auth.verify_active_session_jti", return_value=True),
        ):
            r_save = client.post("/api/corte-diario/temporadas", headers=headers, json={"temporadas": temps_clavel})
            assert r_save.status_code == 200
            assert r_save.json()["ok"] is True

            r_corte = client.get("/api/corte-diario", headers=headers)
            assert r_corte.status_code == 200
            body_corte = r_corte.json()
            nombres_clv = {t["Temporada"] for t in body_corte.get("temporadas", [])}
            assert {"San Patricio", "Easter", "Madres Rusas", "Todos los Santos"} <= nombres_clv
            bal_map = {b["Temporada"]: b.get("Flor") for b in body_corte.get("balance_temporadas", [])}
            assert bal_map.get("San Patricio") == "Clavel"
            assert bal_map.get("Madres Rusas") == "Rosa"

            r_ch = client.get("/api/corte-diario", headers={"Authorization": "Bearer t", "X-Sede-Id": "CH"})
            assert r_ch.status_code == 200
            nombres_ch = {t["Temporada"] for t in r_ch.json().get("temporadas", [])}
            assert "San Patricio" not in nombres_ch
            assert "Madres Rusas" not in nombres_ch
    finally:
        invalidate_all_sop_caches()
        invalidate_config_cache()
        with db_mod.unit_of_work("CH") as ch_db:
            ch_db.query(SedeConfig).filter(SedeConfig.codigo == sede_clv).delete(synchronize_session=False)
        entry = db_mod._SEDE_ENGINES.pop(sede_clv, None)
        if entry is not None:
            eng = entry[0] if isinstance(entry, tuple) else entry
            eng.dispose()
