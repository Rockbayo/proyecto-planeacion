"""
Pruebas de aislamiento Multi-BD y Cachés TTL por Finca (Fases 1 y 2 Multi-Finca).
Verifica que cada finca (CH vs F2) opere sobre su propia base SQLite, cachés TTL,
SessionLocal() dinámico, archivos de ingesta y seguridad X-Sede-Id / DIVIPOLA.
"""
from __future__ import annotations

from pathlib import Path
from unittest.mock import patch
import pytest
from fastapi.testclient import TestClient

from api.main import app
from app.core import database as db_mod
from app.core.config_provider import get_config, invalidate_config_cache
from app.core.paths import get_sede_db_path
from app.models.config_models import SedeConfig, TenantBrandConfig
from app.models.models import Variedad


def test_multifinca_isolated_sqlite_dbs_and_caches(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("SOP_DATA_DIR", str(tmp_path))

    p_ch = get_sede_db_path("CH")
    p_f2 = get_sede_db_path("F2")
    assert p_ch == tmp_path / "planeacion.db"
    assert p_f2 == tmp_path / "fincas" / "F2" / "planeacion.db"
    assert p_ch != p_f2

    sede_test = "F2_TEST"
    p_test = get_sede_db_path(sede_test)
    assert p_test == tmp_path / "fincas" / sede_test / "planeacion.db"

    invalidate_config_cache()
    try:
        with db_mod.unit_of_work(sede_test) as f2_db:
            f2_db.add(SedeConfig(codigo=sede_test, nombre="Finca Perenne Test", tipo_cultivo="perenne"))
            f2_db.add(TenantBrandConfig(nombre_comercial="Finca Perenne Test"))
            f2_db.add(Variedad(nombre="VAINILLA_TEST_ISO", flor="Vainilla", color="Verde", activo=True, c1=1.0))

        # Verificar aislamiento de datos y get_config() entre CH y F2_TEST
        with db_mod.unit_of_work(sede_test) as f2_db, db_mod.unit_of_work("CH") as ch_db:
            cfg_f2 = get_config(f2_db)
            cfg_ch = get_config(ch_db)
            assert cfg_f2.brand.nombre_comercial == "Finca Perenne Test"
            assert cfg_ch.brand.nombre_comercial != "Finca Perenne Test"
            assert sede_test in cfg_f2.sedes
            assert cfg_f2.sedes[sede_test].tipo_cultivo == "perenne"

            v_f2 = f2_db.query(Variedad).filter(Variedad.nombre == "VAINILLA_TEST_ISO").first()
            v_ch = ch_db.query(Variedad).filter(Variedad.nombre == "VAINILLA_TEST_ISO").first()
            assert v_f2 is not None
            assert v_ch is None

            # Verificar aislamiento de caché en get_curvas
            from api.routers.corte_curvas_actas_router import get_curvas
            curvas_f2 = get_curvas(flor=None, q=None, sem_desde=None, sem_hasta=None, db=f2_db)
            curvas_ch = get_curvas(flor=None, q=None, sem_desde=None, sem_hasta=None, db=ch_db)
            assert curvas_f2["total_catalogo"] == 1
            assert curvas_ch["total_catalogo"] != 1 or any(
                x["nombre"] != "VAINILLA_TEST_ISO" for x in curvas_ch["catalogo"]
            )

            # Fase 4: Verificar desacoplamiento de Bloque 07 / bajas de CH en finca nueva
            from app.services.ocupacion_service import inicializar_o_cargar_capacidad
            from app.services.capacidad_service import obtener_capacidad_base
            s_f2 = f2_db.query(SedeConfig).filter(SedeConfig.codigo == sede_test).first()
            s_f2.camas_comerciales_actual = 500.0
            s_f2.camas_comerciales_reducida = 500.0
            s_f2.area_productiva_actual_m2 = 25000.0
            s_f2.area_productiva_reducida_m2 = 25000.0
            f2_db.flush()
            invalidate_config_cache(sede_test)
            df_blq_f2 = inicializar_o_cargar_capacidad(f2_db)
            assert int(df_blq_f2["camas"].sum()) == 500
            assert "07" not in df_blq_f2["bloque"].astype(str).tolist()
            cap_f2 = obtener_capacidad_base(f2_db)
            assert "07" not in cap_f2["censo_bloques"]["Bloque"].astype(str).tolist()
            assert cap_f2["censo_totales"]["capacidad"] == 500

        # Verificar que SessionLocal() y get_sede_data_dir() resuelven la finca activa
        from app.core.paths import get_sede_data_dir
        assert get_sede_data_dir("CH") == tmp_path
        assert get_sede_data_dir(sede_test) == tmp_path / "fincas" / sede_test
        tok = db_mod.set_active_sede_id(sede_test)
        try:
            with db_mod.SessionLocal() as dyn_db:
                assert db_mod.db_sede_key(dyn_db) != db_mod.db_sede_key(db_mod._CH_SESSION_LOCAL())
                assert dyn_db.query(Variedad).filter(Variedad.nombre == "VAINILLA_TEST_ISO").first() is not None
        finally:
            db_mod.reset_active_sede_id(tok)
    finally:
        invalidate_config_cache()
        db_mod._SEDE_ENGINES.pop(sede_test, None)


def test_multifinca_path_traversal_rejected():
    for bad in ("../evil", "F2/hack", "..\\secret", "A B", "FINCA$1"):
        with pytest.raises(ValueError):
            get_sede_db_path(bad)


def test_multifinca_api_sedes_y_seguridad_x_sede_id(tmp_path: Path, monkeypatch):
    client = TestClient(app)
    super_claims = {"sub": "superadmin", "nombre": "Super Admin", "rol": "Super Administrador", "jti": "test-jti"}
    headers_auth = {"Authorization": "Bearer test-token"}

    with (
        patch("app.core.auth.decode_access_token", return_value=super_claims),
        patch("app.core.auth.verify_active_session_jti", return_value=True),
    ):
        r_sedes = client.get("/api/sedes", headers=headers_auth)
        assert r_sedes.status_code == 200
        body = r_sedes.json()
        assert body["sede_asignada"] == "ALL"
        assert any(s["codigo"] == "CH" for s in body["sedes"])

        r_bad = client.get("/api/parametrizacion", headers={**headers_auth, "X-Sede-Id": "../evil"})
        assert r_bad.status_code == 400

        r_unknown = client.get("/api/parametrizacion", headers={**headers_auth, "X-Sede-Id": "NO_EXISTE_99"})
        assert r_unknown.status_code == 404

        r_cluster = client.get("/api/cluster/resumen", headers=headers_auth)
        assert r_cluster.status_code == 200
        cl_body = r_cluster.json()
        assert cl_body["totales"]["sedes"] >= 1
        assert len(cl_body["por_finca"]) >= 1
        assert any(s["codigo"] == "CH" for s in cl_body["por_sede"])
        assert isinstance(cl_body.get("por_producto"), list)
        assert all("cultivos" in s for s in cl_body["por_sede"])

    # Usuario restringido a sede F2 no puede escapar a CH usando X-Sede-Id: ALL
    class _FakeUser:
        sede_codigo = "F2"

    f2_claims = {"sub": "user_f2", "nombre": "User F2", "rol": "Planeador", "jti": "test-jti-2"}
    with (
        patch("app.core.auth.decode_access_token", return_value=f2_claims),
        patch("app.core.auth.verify_active_session_jti", return_value=True),
        patch("sqlalchemy.orm.query.Query.first", return_value=_FakeUser()),
    ):
        r_escape = client.get("/api/parametrizacion", headers={**headers_auth, "X-Sede-Id": "ALL"})
        assert r_escape.status_code == 403


def test_geo_ubicaciones_colombia_divipola():
    client = TestClient(app)
    super_claims = {"sub": "superadmin", "nombre": "Super Admin", "rol": "Super Administrador", "jti": "test-jti"}
    headers_auth = {"Authorization": "Bearer test-token"}

    with (
        patch("app.core.auth.decode_access_token", return_value=super_claims),
        patch("app.core.auth.verify_active_session_jti", return_value=True),
    ):
        r = client.get("/api/geo/ubicaciones", headers=headers_auth)
        assert r.status_code == 200
        data = r.json()
        assert data["pais_default"] == "Colombia"
        dptos = data["departamentos"]
        assert len(dptos) == 33
        total_mpios = sum(len(d["municipios"]) for d in dptos)
        assert total_mpios >= 1120
        cund = next((d for d in dptos if "Cundinamarca" in d["nombre"]), None)
        assert cund is not None
        assert any("Chía" in m["nombre"] for m in cund["municipios"])


def test_lote1_especie_granularidad_y_cache_clima_por_sede(tmp_path: Path, monkeypatch):
    """Lote 1 Fase 5: granularidad_curva, temp_base_gdd, pct_fase_vegetativa y caché climática particionada por sede."""
    from fastapi.testclient import TestClient
    from sqlalchemy import text
    from app.core import database as db_mod
    from app.core.config_provider import invalidate_config_cache
    from app.services.fenologia_service import obtener_serie_clima_gdd, limpiar_cache_fenologia

    limpiar_cache_fenologia()
    monkeypatch.setenv("SOP_DATA_DIR", str(tmp_path))
    sede_ch = "CH"
    sede_f2 = "L1F2"
    try:
        with db_mod.unit_of_work(sede_ch) as ch_db:
            ch_db.add(SedeConfig(codigo=sede_f2, nombre="Finca L1 F2", tipo_cultivo="perenne"))
        with db_mod.unit_of_work(sede_f2) as f2_db:
            f2_db.add(SedeConfig(codigo=sede_f2, nombre="Finca L1 F2", tipo_cultivo="perenne"))

        _, sm_ch = db_mod.get_engine_for_sede(sede_ch)
        _, sm_f2 = db_mod.get_engine_for_sede(sede_f2)

        client = TestClient(app)
        super_claims = {"sub": "superadmin", "nombre": "Super Admin", "rol": "Super Administrador", "jti": "test-jti-l1"}
        headers_auth = {"Authorization": "Bearer test-token", "X-Sede-Id": sede_f2}

        with (
            patch("app.core.auth.decode_access_token", return_value=super_claims),
            patch("app.core.auth.verify_active_session_jti", return_value=True),
        ):
            # 1. Crear cultivo perenne con granularidad semanal y parámetros térmicos propios en sede_f2
            res_post = client.post(
                "/api/parametrizacion/cultivo",
                json={
                    "nombre": "Vainilla",
                    "tipo_ciclo": "perenne",
                    "unidad_produccion": "kg",
                    "granularidad_curva": "semanal",
                    "dias_preparacion_cama": 0,
                    "temp_base_gdd": 14.5,
                    "pct_fase_vegetativa": 0.45,
                },
                headers=headers_auth,
            )
            assert res_post.status_code == 200
            assert res_post.json()["ok"] is True

            res_get = client.get("/api/parametrizacion", headers=headers_auth)
            assert res_get.status_code == 200
            cultivos = res_get.json()["cultivos"]
            vainilla = next(c for c in cultivos if c["nombre"] == "Vainilla")
            assert vainilla["granularidad_curva"] == "semanal"
            assert vainilla["temp_base_gdd"] == 14.5
            assert vainilla["pct_fase_vegetativa"] == 0.45
            assert vainilla["dias_preparacion_cama"] == 0

        # 2. Verificar que la caché de obtener_serie_clima_gdd no se sobreescribe entre sedes
        with sm_ch() as db_ch:
            db_ch.execute(text("DELETE FROM clima_diario_sede WHERE sede_id = :s"), {"s": sede_ch})
            db_ch.execute(
                text("INSERT INTO clima_diario_sede (sede_id, fecha, semana_iso, gdd_base, tipo_dato) VALUES (:s, '2026-06-01', '202623', 4.2, 'REAL')"),
                {"s": sede_ch},
            )
            db_ch.commit()
            pack_ch = obtener_serie_clima_gdd(db=db_ch, sede_id=sede_ch)

        with sm_f2() as db_f2:
            db_f2.execute(text("DELETE FROM clima_diario_sede WHERE sede_id = :s"), {"s": sede_f2})
            db_f2.execute(
                text("INSERT INTO clima_diario_sede (sede_id, fecha, semana_iso, gdd_base, tipo_dato) VALUES (:s, '2026-06-01', '202623', 8.9, 'REAL')"),
                {"s": sede_f2},
            )
            db_f2.commit()
            pack_f2 = obtener_serie_clima_gdd(db=db_f2, sede_id=sede_f2)

        assert pack_ch["gdd_global_avg"] == 4.2
        assert pack_f2["gdd_global_avg"] == 8.9
        # Re-consulta desde caché sin tocar BD debe mantener valores aislados
        assert obtener_serie_clima_gdd(db=None, sede_id=sede_ch)["gdd_global_avg"] == 4.2
        assert obtener_serie_clima_gdd(db=None, sede_id=sede_f2)["gdd_global_avg"] == 8.9
    finally:
        invalidate_config_cache()
        limpiar_cache_fenologia()
        db_mod._SEDE_ENGINES.pop(sede_ch, None)
        db_mod._SEDE_ENGINES.pop(sede_f2, None)
