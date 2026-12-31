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
    db_mod._SEDE_ENGINES.clear()
    sede_ch = "CH"
    sede_f2 = "L1F2"
    try:
        with db_mod.unit_of_work(sede_ch) as ch_db:
            if not ch_db.query(SedeConfig).filter_by(codigo=sede_f2).first():
                ch_db.add(SedeConfig(codigo=sede_f2, nombre="Finca L1 F2", tipo_cultivo="perenne"))
        with db_mod.unit_of_work(sede_f2) as f2_db:
            if not f2_db.query(SedeConfig).filter_by(codigo=sede_f2).first():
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


def test_lote2_motor_perenne_mixto_y_granularidad_semanal(tmp_path: Path, monkeypatch):
    """Lote 2 Fase 5: ocupación continua perenne, convivencia mixto y proyección semanal repetitiva."""
    from datetime import date, timedelta
    from app.core import database as db_mod
    from app.core.config_provider import invalidate_config_cache
    from sqlalchemy import text
    from app.models.config_models import EspecieCultivoConfig, SedeConfig
    from app.models.models import Variedad, Ubicacion, Siembra, EstadoSiembra
    from app.services.ocupacion_service import calcular_ocupacion_semanal_52w, limpiar_cache_ocupacion
    from app.services.forecast_service import generar_forecast_13wk, limpiar_cache_curvas_dinamicas

    monkeypatch.setenv("SOP_DATA_DIR", str(tmp_path))
    db_mod._SEDE_ENGINES.clear()
    invalidate_config_cache()
    limpiar_cache_ocupacion()
    limpiar_cache_curvas_dinamicas()
    sede_mix = "L2MIX"
    try:
        hoy = date.today()
        f_antigua = hoy - timedelta(weeks=20)
        with db_mod.unit_of_work(sede_mix) as db:
            if not db.query(SedeConfig).filter_by(codigo=sede_mix).first():
                db.add(SedeConfig(codigo=sede_mix, nombre="Finca Mixta L2", tipo_cultivo="mixto"))
            db.add(EspecieCultivoConfig(
                nombre="Vainilla", tipo_ciclo="perenne", unidad_produccion="kg",
                granularidad_curva="semanal", dias_preparacion_cama=0, activa=True,
            ))
            db.add(EspecieCultivoConfig(
                nombre="Cushion", tipo_ciclo="ciclo_corto", unidad_produccion="tallos",
                granularidad_curva="diaria", dias_preparacion_cama=3, activa=True,
            ))
            u1 = Ubicacion(sede=sede_mix, bloque="01", nave="1", lado="A", cama="1", area_m2=54.0, capacidad_plantas=5200)
            u2 = Ubicacion(sede=sede_mix, bloque="01", nave="1", lado="A", cama="2", area_m2=54.0, capacidad_plantas=5200)
            v_per = Variedad(nombre="VAINILLA_L2", flor="Vainilla", color="Verde", activo=True, dia_inicio=7, dias_ciclo=14, c1=0.5, c2=0.5, aprov_pp=1.0)
            v_cor = Variedad(nombre="CUSHION_L2", flor="Cushion", color="Blanco", activo=True, dia_inicio=70, dias_ciclo=80, c1=1.0, aprov_pp=1.0)
            db.add_all([u1, u2, v_per, v_cor])
            db.flush()
            db.add(Siembra(ubicacion_id=u1.id, variedad_id=v_per.id, fecha_siembra=f_antigua, plantas_sembradas=100, estado=EstadoSiembra.EN_PRODUCCION))
            db.add(Siembra(ubicacion_id=u2.id, variedad_id=v_cor.id, fecha_siembra=f_antigua, plantas_sembradas=100, estado=EstadoSiembra.EN_PRODUCCION))

        _, sm_mix = db_mod.get_engine_for_sede(sede_mix)
        with sm_mix() as db:
            df_occ, _ = calcular_ocupacion_semanal_52w(db=db, start_date=hoy)
            assert not df_occ.empty
            # En semana futura (final del horizonte 52w):
            # ciclo_corto ya liberó su cama, pero perenne mantiene 1 cama viva continua.
            assert float(df_occ.iloc[-1]["Camas_Inventario_Vivo"]) == 1.0

            df_fc = generar_forecast_13wk(db=db, start_date=hoy)
            df_per = df_fc[df_fc["Variedad"] == "VAINILLA_L2"]
            # Al ser perenne con granularidad semanal, debe proyectar cosecha en múltiples semanas futuras
            assert not df_per.empty
            sems_con_cosecha = [
                c for c in df_per.columns
                if str(c).startswith("202") and float(df_per.iloc[0][c] or 0) > 0
            ]
            assert len(sems_con_cosecha) >= 4
    finally:
        invalidate_config_cache()
        limpiar_cache_ocupacion()
        limpiar_cache_curvas_dinamicas()
        db_mod._SEDE_ENGINES.pop(sede_mix, None)


def test_lote3_eventos_capacidad_sede_crud_y_calculo(tmp_path: Path, monkeypatch):
    """Lote 3 Fase 5: CRUD de eventos de capacidad (alta/baja) por sede y aplicación en ocupación 52w."""
    from datetime import date, timedelta
    from fastapi.testclient import TestClient
    from app.core import database as db_mod
    from app.core.config_provider import invalidate_config_cache
    from app.models.config_models import SedeConfig
    from app.services.ocupacion_service import calcular_ocupacion_semanal_52w, limpiar_cache_ocupacion

    monkeypatch.setenv("SOP_DATA_DIR", str(tmp_path))
    db_mod._SEDE_ENGINES.clear()
    invalidate_config_cache()
    limpiar_cache_ocupacion()
    sede_ev = "L3EV"
    try:
        with db_mod.unit_of_work("CH") as ch_db:
            if not ch_db.query(SedeConfig).filter_by(codigo=sede_ev).first():
                ch_db.add(SedeConfig(
                    codigo=sede_ev, nombre="Finca Eventos L3",
                    camas_comerciales_actual=500.0, camas_comerciales_reducida=500.0,
                    area_productiva_actual_m2=25000.0, area_productiva_reducida_m2=25000.0,
                ))
        with db_mod.unit_of_work(sede_ev) as ev_db:
            if not ev_db.query(SedeConfig).filter_by(codigo=sede_ev).first():
                ev_db.add(SedeConfig(
                    codigo=sede_ev, nombre="Finca Eventos L3",
                    camas_comerciales_actual=500.0, camas_comerciales_reducida=500.0,
                    area_productiva_actual_m2=25000.0, area_productiva_reducida_m2=25000.0,
                ))

        hoy = date.today()
        sem_futura_dt = hoy + timedelta(weeks=10)
        sem_ev = int(f"{sem_futura_dt.isocalendar()[0]}{sem_futura_dt.isocalendar()[1]:02d}")

        client = TestClient(app)
        super_claims = {"sub": "superadmin", "nombre": "Super Admin", "rol": "Super Administrador", "jti": "test-jti-l3"}
        headers_auth = {"Authorization": "Bearer test-token", "X-Sede-Id": sede_ev}

        with (
            patch("app.core.auth.decode_access_token", return_value=super_claims),
            patch("app.core.auth.verify_active_session_jti", return_value=True),
        ):
            r_alta = client.post(
                "/api/parametrizacion/eventos-capacidad",
                json={
                    "semana_inicio": sem_ev,
                    "bloque": "03",
                    "tipo_evento": "alta",
                    "delta_camas": 120,
                    "delta_area_m2": 6000,
                    "naves_afectadas": 4,
                    "motivo": "Ampliación Bloque 03",
                },
                headers=headers_auth,
            )
            assert r_alta.status_code == 200
            ev_id = r_alta.json()["id"]

            r_list = client.get("/api/parametrizacion/eventos-capacidad", headers=headers_auth)
            assert r_list.status_code == 200
            assert len(r_list.json()["eventos"]) == 1
            assert r_list.json()["eventos"][0]["delta_camas"] == 120.0

        _, sm_ev = db_mod.get_engine_for_sede(sede_ev)
        with sm_ev() as db:
            df_occ, _ = calcular_ocupacion_semanal_52w(db=db, start_date=hoy)
            # Antes del evento: 25,000 m2; después del evento: 31,000 m2
            assert float(df_occ.iloc[0]["Area_Capacidad_m2"]) == 25000.0
            assert float(df_occ.iloc[-1]["Area_Capacidad_m2"]) == 31000.0

        with (
            patch("app.core.auth.decode_access_token", return_value=super_claims),
            patch("app.core.auth.verify_active_session_jti", return_value=True),
        ):
            r_del = client.delete(f"/api/parametrizacion/eventos-capacidad/{ev_id}", headers=headers_auth)
            assert r_del.status_code == 200
            r_list2 = client.get("/api/parametrizacion/eventos-capacidad", headers=headers_auth)
            assert len(r_list2.json()["eventos"]) == 0
    finally:
        invalidate_config_cache()
        limpiar_cache_ocupacion()
        db_mod._SEDE_ENGINES.pop(sede_ev, None)


def test_lote5_e2e_multifinca_cluster_resumen_3_perfiles(tmp_path: Path, monkeypatch):
    """Lote 5 Fase 5: E2E 3 perfiles aislados (ciclo_corto, perenne, mixto) + /api/cluster/resumen."""
    from datetime import date
    from fastapi.testclient import TestClient
    from app.core import database as db_mod
    from app.core.config_provider import invalidate_config_cache
    from sqlalchemy import text
    from app.models.config_models import EspecieCultivoConfig, SedeConfig, EventoCapacidadSede
    from app.models.models import Variedad, Ubicacion, Siembra, EstadoSiembra

    monkeypatch.setenv("SOP_DATA_DIR", str(tmp_path))
    db_mod._SEDE_ENGINES.clear()
    invalidate_config_cache()
    sedes_extra = ["L5PER", "L5MIX"]
    try:
        hoy = date.today()
        with db_mod.unit_of_work("CH") as ch_db:
            for cod, nom, grp, tc in [
                ("L5PER", "Finca Vainilla Perenne", "Grupo Tropical", "perenne"),
                ("L5MIX", "Finca Mixta Sabana", "Grupo Sabana", "mixto"),
            ]:
                if not ch_db.query(SedeConfig).filter_by(codigo=cod).first():
                    ch_db.add(SedeConfig(
                        codigo=cod, nombre=nom, finca_grupo=grp, tipo_cultivo=tc,
                        camas_comerciales_actual=300.0, camas_comerciales_reducida=300.0,
                        area_productiva_actual_m2=15000.0, area_productiva_reducida_m2=15000.0,
                    ))

        with db_mod.unit_of_work("L5PER") as db_p:
            if not db_p.query(SedeConfig).filter_by(codigo="L5PER").first():
                db_p.add(SedeConfig(codigo="L5PER", nombre="Finca Vainilla Perenne", finca_grupo="Grupo Tropical", tipo_cultivo="perenne"))
            db_p.add(EspecieCultivoConfig(
                nombre="Vainilla", tipo_ciclo="perenne", unidad_produccion="vainas",
                granularidad_curva="semanal", dias_preparacion_cama=0, temp_base_gdd=14.0, pct_fase_vegetativa=0.45, activa=True,
            ))
            db_p.add(EventoCapacidadSede(
                sede_codigo="L5PER", semana_inicio=202710, bloque="01",
                tipo_evento="alta", delta_camas=50.0, delta_area_m2=2500.0, motivo="Expansión L5",
            ))
            u = Ubicacion(sede="L5PER", bloque="01", nave="1", lado="A", cama="1", area_m2=50.0, capacidad_plantas=1000)
            v = Variedad(nombre="VAINILLA_PLANIFOLIA", flor="Vainilla", color="Verde", activo=True, dia_inicio=7, dias_ciclo=14, c1=0.5, c2=0.5)
            db_p.add_all([u, v])
            db_p.flush()
            db_p.add(Siembra(ubicacion_id=u.id, variedad_id=v.id, fecha_siembra=hoy, plantas_sembradas=1000, estado=EstadoSiembra.EN_PRODUCCION))

        with db_mod.unit_of_work("L5MIX") as db_m:
            if not db_m.query(SedeConfig).filter_by(codigo="L5MIX").first():
                db_m.add(SedeConfig(codigo="L5MIX", nombre="Finca Mixta Sabana", finca_grupo="Grupo Sabana", tipo_cultivo="mixto"))
            db_m.add(EspecieCultivoConfig(
                nombre="Aromaticas", tipo_ciclo="perenne", unidad_produccion="kg",
                granularidad_curva="semanal", dias_preparacion_cama=0, activa=True,
            ))

        client = TestClient(app)
        super_claims = {"sub": "superadmin", "nombre": "Super Admin", "rol": "Super Administrador", "jti": "test-jti-l5"}
        headers_auth = {"Authorization": "Bearer test-token"}

        with (
            patch("app.core.auth.decode_access_token", return_value=super_claims),
            patch("app.core.auth.verify_active_session_jti", return_value=True),
        ):
            r_cl = client.get("/api/cluster/resumen", headers=headers_auth)
            assert r_cl.status_code == 200
            cl = r_cl.json()
            cods = {s["codigo"] for s in cl["por_sede"]}
            assert {"CH", "L5PER", "L5MIX"}.issubset(cods)

            r_param_per = client.get("/api/parametrizacion", headers={**headers_auth, "X-Sede-Id": "L5PER"})
            assert r_param_per.status_code == 200
            cult_per = r_param_per.json()["cultivos"]
            v_cfg = next(c for c in cult_per if c["nombre"] == "Vainilla")
            assert v_cfg["unidad_produccion"] == "vainas"
            assert v_cfg["granularidad_curva"] == "semanal"
            assert v_cfg["dias_preparacion_cama"] == 0

            r_ev_per = client.get("/api/parametrizacion/eventos-capacidad", headers={**headers_auth, "X-Sede-Id": "L5PER"})
            assert r_ev_per.status_code == 200
            assert len(r_ev_per.json()["eventos"]) == 1
            assert r_ev_per.json()["eventos"][0]["motivo"] == "Expansión L5"
    finally:
        invalidate_config_cache()
        for c in sedes_extra:
            db_mod._SEDE_ENGINES.pop(c, None)


def test_cluster_resumen_metricas_normalizadas_y_nulls(tmp_path: Path):
    from contextlib import contextmanager
    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import sessionmaker
    from app.core.database import Base
    from app.models.config_models import EspecieCultivoConfig
    from app.models.models import (
        DatalakeEjecucion,
        PresupuestoProduccion,
        RecepcionDiariaPoscosecha,
        SnapshotProyeccionPER4,
        Variedad,
    )
    from app.services.calibracion_service import _ultimas_semanas_iso_cerradas
    from app.services.plano_poscosecha_service import ensure_plano_poscosecha_tables

    eng_ch = create_engine(f"sqlite:///{(tmp_path / 'ch.db').as_posix()}", connect_args={"check_same_thread": False})
    eng_emp = create_engine(f"sqlite:///{(tmp_path / 'empty.db').as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng_ch)
    Base.metadata.create_all(bind=eng_emp)
    SessCH = sessionmaker(autocommit=False, autoflush=False, bind=eng_ch)
    SessEmp = sessionmaker(autocommit=False, autoflush=False, bind=eng_emp)

    @contextmanager
    def _isolated_uow(sede_id="CH"):
        sf = SessEmp if str(sede_id).upper() == "R_EMPTY" else SessCH
        s = sf()
        try:
            yield s
            s.commit()
        except Exception:
            s.rollback()
            raise
        finally:
            s.close()

    try:
        with _isolated_uow("CH") as ch_db:
            ch_db.add(SedeConfig(
                codigo="CH",
                nombre="Chía Principal",
                camas_comerciales_actual=100.0,
                camas_comerciales_reducida=100.0,
                area_productiva_actual_m2=1000.0,
                area_productiva_reducida_m2=1000.0,
                meta_tallos_m2_anual=104.0,
                activa=True,
            ))
            ch_db.add(SedeConfig(
                codigo="R_EMPTY",
                nombre="Finca Vacía",
                camas_comerciales_actual=50.0,
                camas_comerciales_reducida=50.0,
                area_productiva_actual_m2=500.0,
                area_productiva_reducida_m2=500.0,
                meta_tallos_m2_anual=None,
                activa=True,
            ))
            ch_db.add(EspecieCultivoConfig(nombre="Pompón", wape_pct=8.5, activa=True))
            ch_db.add(Variedad(nombre="VAR_A", flor="Pompón", color="Blanco", activo=True))
            # SOP-CAL-03 (G): el comparativo usa la precisión REAL del datalake (12 sem ISO cerradas),
            # no el wape_pct de calibración. Se siembra el datalake de CH en la ventana actual con
            # real=100/est=91.5 -> WAPE 8.5% (coincide con el valor esperado del comparativo).
            for _sem in _ultimas_semanas_iso_cerradas(12)[:4]:
                ch_db.add(DatalakeEjecucion(
                    semana=str(_sem), flor="Pompón", color="Blanco", variedad="VAR_A",
                    real_recepcionado=100.0, estimado_proyectado=91.5, balance_pct=0.0, fuente="test",
                ))
            ch_db.add(PresupuestoProduccion(
                anio=2027, semana_num=202704, semana_iso="S202704",
                unidades_semana=1000.0,
            ))
            ch_db.add(RecepcionDiariaPoscosecha(
                fecha="2027-01-25", semana_iso="S202704", dia_semana=0,
                bloque="01", variedad="VAR_A", tallos=1000,
            ))
            ch_db.add(SnapshotProyeccionPER4(
                semana_corte="S202700", semana_objetivo="S202704",
                variedad="VAR_A", tallos_proyectados=1000,
            ))
            ch_db.add(SnapshotProyeccionPER4(
                semana_corte="S202703", semana_objetivo="S202704",
                variedad="VAR_A", tallos_proyectados=950,
            ))
            ensure_plano_poscosecha_tables(ch_db)
            ch_db.execute(
                text(
                    "INSERT INTO poscosecha_clasificacion_diaria "
                    "(sede_id, fecha, bloque, variedad, tallos_recepcion, tallos_exportables, tallos_nacional, pct_nacional) "
                    "VALUES ('CH', '2027-01-25', '01', 'VAR_A', 1000, 900, 100, 10.0)"
                )
            )

        with _isolated_uow("R_EMPTY") as emp_db:
            emp_db.add(SedeConfig(
                codigo="R_EMPTY",
                nombre="Finca Vacía",
                camas_comerciales_actual=50.0,
                camas_comerciales_reducida=50.0,
                area_productiva_actual_m2=500.0,
                area_productiva_reducida_m2=500.0,
                meta_tallos_m2_anual=None,
                activa=True,
            ))

        client = TestClient(app)
        super_claims = {"sub": "superadmin", "nombre": "Super Admin", "rol": "Super Administrador", "jti": "jti-cl"}
        with (
            patch("app.core.auth.decode_access_token", return_value=super_claims),
            patch("app.core.auth.verify_active_session_jti", return_value=True),
            patch("app.core.database.unit_of_work", _isolated_uow),
        ):
            r = client.get("/api/cluster/resumen", headers={"Authorization": "Bearer test"})
            assert r.status_code == 200, r.text
            data = r.json()

            tot = data["totales"]
            assert tot["sedes"] == 2
            assert tot["cumplimiento_presupuesto_pct"] == 100.0
            assert tot["per4_cumplimiento_pct"] == 100.0
            assert tot["sedes_en_banda_per"] == 1
            assert tot["sedes_con_per"] == 1
            assert tot["wape_promedio_pct"] == 8.5

            by_cod = {s["codigo"]: s for s in data["por_sede"]}
            s_ch = by_cod["CH"]
            assert s_ch["cumplimiento_presupuesto_pct"] == 100.0
            assert s_ch["per4_cumplimiento_pct"] == 100.0
            assert s_ch["per1_cumplimiento_pct"] == 105.3
            assert s_ch["productividad_pct"] == 50.0  # (1000 / 1000) * 52 / 104 * 100
            assert s_ch["aprovechamiento_pct"] == 90.0
            assert s_ch["capacidad_camas"] == 100.0
            assert s_ch["wape_pct"] == 8.5

            s_emp = by_cod["R_EMPTY"]
            assert s_emp["cumplimiento_presupuesto_pct"] is None
            assert s_emp["per4_cumplimiento_pct"] is None
            assert s_emp["per1_cumplimiento_pct"] is None
            assert s_emp["productividad_pct"] is None
            assert s_emp["aprovechamiento_pct"] is None
            assert s_emp["wape_pct"] is None

            prod = next(p for p in data["por_producto"] if p["producto"] == "Pompón")
            ps_ch = next(s for s in prod["sedes"] if s["codigo"] == "CH")
            assert ps_ch["per4_cumplimiento_pct"] == 100.0
            assert ps_ch["per1_cumplimiento_pct"] == 105.3
            assert ps_ch["aprovechamiento_pct"] == 90.0
            assert ps_ch["productividad_pct"] == 50.0
    finally:
        eng_ch.dispose()
        eng_emp.dispose()


def test_cluster_resumen_regresion_estado_en_produccion_y_especie_padre(tmp_path: Path):
    """Regresión: /api/cluster/resumen debe contar siembras EN_PRODUCCION y agrupar subtipos bajo especie_padre."""
    from contextlib import contextmanager
    from datetime import date
    from unittest.mock import patch
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from api.main import app
    from app.models.config_models import SedeConfig, EspecieCultivoConfig
    from app.models.models import Base, Usuario, Variedad, Ubicacion, Siembra, EstadoSiembra

    db_file = tmp_path / "reg_cluster.db"
    eng = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng)
    SLocal = sessionmaker(bind=eng, autoflush=False, autocommit=False)

    @contextmanager
    def _uow(_sede: str = "CH"):
        s = SLocal()
        try:
            yield s
            s.commit()
        finally:
            s.close()

    try:
        with _uow("CH") as db:
            db.add(SedeConfig(
                codigo="CH", nombre="Jardines de Chía", finca_grupo="Principal", tipo_cultivo="ciclo_corto",
                camas_comerciales_actual=100.0, camas_comerciales_reducida=100.0,
                area_productiva_actual_m2=1000.0, area_productiva_reducida_m2=1000.0, activa=True,
            ))
            for sub in ("Daisy", "Novelty", "Cushion"):
                db.add(EspecieCultivoConfig(nombre=sub, especie_padre="Pompón", tipo_ciclo="ciclo_corto", unidad_produccion="tallos", activa=True))
            u1 = Ubicacion(sede="CH", bloque="01", nave="1", lado="A", cama="1", area_m2=30.0, capacidad_plantas=500)
            u2 = Ubicacion(sede="CH", bloque="01", nave="1", lado="A", cama="2", area_m2=30.0, capacidad_plantas=500)
            v1 = Variedad(nombre="V_DAISY", flor="Daisy", color="Blanco", activo=True)
            v2 = Variedad(nombre="V_NOV", flor="Novelty", color="Amarillo", activo=True)
            v3 = Variedad(nombre="V_CUSH", flor="Cushion", color="Verde", activo=True)
            db.add_all([u1, u2, v1, v2, v3])
            db.flush()
            db.add_all([
                Siembra(ubicacion_id=u1.id, variedad_id=v1.id, fecha_siembra=date.today(), plantas_sembradas=400, estado=EstadoSiembra.EN_PRODUCCION),
                Siembra(ubicacion_id=u2.id, variedad_id=v2.id, fecha_siembra=date.today(), plantas_sembradas=350, estado=EstadoSiembra.EN_PRODUCCION),
                Siembra(ubicacion_id=u2.id, variedad_id=v3.id, fecha_siembra=date.today(), plantas_sembradas=250, estado=EstadoSiembra.EN_PRODUCCION),
            ])

        client = TestClient(app)
        claims = {"sub": "superadmin", "nombre": "SA", "rol": "Super Administrador", "jti": "jti-reg"}
        with (
            patch("app.core.auth.decode_access_token", return_value=claims),
            patch("app.core.auth.verify_active_session_jti", return_value=True),
            patch("app.core.database.unit_of_work", _uow),
        ):
            r = client.get("/api/cluster/resumen?refresh=true", headers={"Authorization": "Bearer test"})
            assert r.status_code == 200, r.text
            d = r.json()

            s_ch = next(s for s in d["por_sede"] if s["codigo"] == "CH")
            assert s_ch["lotes_activos"] == 3
            assert s_ch["camas_ocupadas"] == 2
            assert s_ch["cultivos"] == ["Pompón"]

            prods = {p["producto"]: p for p in d["por_producto"]}
            assert "Pompón" in prods
            assert "Daisy" not in prods and "Novelty" not in prods and "Cushion" not in prods
            pom = prods["Pompón"]
            assert pom["total_lotes"] == 3
            assert pom["total_plantas"] == 1000
            assert pom["subtipos"] == ["Cushion", "Daisy", "Novelty"]
    finally:
        eng.dispose()
