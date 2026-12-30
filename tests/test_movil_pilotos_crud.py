"""
Pruebas aisladas para MOV-PIL-01: flujo operativo PowerApps GestionPilotos en /movil y APK
(CRUD ciclos piloto, edición de fechas fenológicas, Cortes Baldes*Ramos*Tallos anti-duplicado,
Pérdidas por causa, Finalización -> historico_curvas, Eliminación en cascada y PIN móvil).
"""
from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from api.main import app
from app.core.auth import hash_password
from app.core.database import Base, get_db
from app.models.config_models import SedeConfig
from app.models.models import CicloPilotoCorte, CicloPilotoPerdida, HistoricoCurva, Usuario, Variedad


def test_movil_piloto_ciclo_completo_cortes_perdidas_y_pin(tmp_path: Path):
    eng = create_engine(f"sqlite:///{(tmp_path / 'mov_pil.db').as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng)
    Sess = sessionmaker(autocommit=False, autoflush=False, bind=eng)

    def _override_db():
        with Sess() as s:
            yield s

    @contextmanager
    def _isolated_uow(sede_id: str | None = None):
        with Sess() as s:
            yield s

    with Sess() as db:
        db.add(SedeConfig(codigo="CH", nombre="Jardines de Chía", tipo_cultivo="ciclo_corto", activa=True))
        db.add(Variedad(nombre="AlbaPiloto", flor="Daisy", color="White", dia_inicio=70, corte_luz=16, dias_ciclo=84, activo=True))
        db.add(Usuario(
            username="op_pin",
            nombre_completo="Operario Campo",
            password_hash=hash_password("4321"),
            rol="Capturador Piloto (APK)",
            sede_codigo="CH",
            activo=True,
        ))
        db.commit()

    app.dependency_overrides[get_db] = _override_db
    try:
        with patch("app.core.database.unit_of_work", _isolated_uow):
            client = TestClient(app)

            # 1. Login por PIN numérico corto
            r_pin = client.post("/api/campo/movil-pin", json={"username": "op_pin", "pin": "4321"})
            assert r_pin.status_code == 200, r_pin.text
            token = r_pin.json()["access_token"]
            hdr = {"Authorization": f"Bearer {token}", "X-Sede-Id": "CH"}

            # 2. Crear ciclo piloto (densidad default 87)
            r_cre = client.post("/api/campo/piloto/ciclos", json={
                "producto": "Pompón",
                "bloque": "03",
                "cama": 12,
                "lado": "A",
                "variedad": "AlbaPiloto",
                "fecha_siembra": "2026-09-01",
                "numero_plantas": 1200,
            }, headers=hdr)
            assert r_cre.status_code == 200, r_cre.text
            ciclo = r_cre.json()["ciclo"]
            cid = ciclo["id"]
            assert ciclo["densidad_siembra"] == 87.0
            assert ciclo["estado"] == "Activo"

            # 3. Editar fechas fenológicas (Desbotone e Inicio Producción) + validar Poka-Yoke fechas imposibles
            r_bad1 = client.patch(f"/api/campo/piloto/ciclos/{cid}", json={"fecha_desbotone": "2026-08-20"}, headers=hdr)
            assert r_bad1.status_code == 400
            r_bad2 = client.patch(f"/api/campo/piloto/ciclos/{cid}", json={"fecha_inicio_produccion": "2026-08-25"}, headers=hdr)
            assert r_bad2.status_code == 400

            r_ed = client.patch(f"/api/campo/piloto/ciclos/{cid}", json={
                "fecha_desbotone": "2026-10-15",
                "fecha_inicio_produccion": "2026-11-10",
                "observaciones": "Variedad no coincide · Revisar plano",
            }, headers=hdr)
            assert r_ed.status_code == 200, r_ed.text
            assert r_ed.json()["ciclo"]["fecha_desbotone"] == "2026-10-15"
            assert r_ed.json()["ciclo"]["fecha_inicio_produccion"] == "2026-11-10"
            assert r_ed.json()["ciclo"]["observaciones"] == "Variedad no coincide · Revisar plano"

            # Limpiar observaciones con cadena vacía -> None en BD y "" en API
            r_clr = client.patch(f"/api/campo/piloto/ciclos/{cid}", json={"observaciones": ""}, headers=hdr)
            assert r_clr.status_code == 200, r_clr.text
            assert r_clr.json()["ciclo"]["observaciones"] == ""

            r_bad3 = client.patch(f"/api/campo/piloto/ciclos/{cid}", json={"fecha_inicio_produccion": "2026-10-10"}, headers=hdr)
            assert r_bad3.status_code == 400

            # 4. Registrar Corte 1 con Baldes * Ramos * Tallos y bloquear duplicado
            r_c1 = client.post(f"/api/campo/piloto/ciclos/{cid}/cortes", json={
                "numero_corte": 1,
                "conteos": [
                    {"valdes": 2, "ramos": 10, "tallos": 10},
                    {"valdes": 1, "ramos": 5, "tallos": 10},
                ],
            }, headers=hdr)
            assert r_c1.status_code == 200, r_c1.text
            assert r_c1.json()["ciclo"]["ultimo_corte"] == 1
            assert r_c1.json()["ciclo"]["total_cortado"] == 250

            r_dup = client.post(f"/api/campo/piloto/ciclos/{cid}/cortes", json={
                "numero_corte": 1,
                "total_corte": 100,
            }, headers=hdr)
            assert r_dup.status_code == 400

            # 5. Registrar y eliminar pérdida por causa
            r_p1 = client.post(f"/api/campo/piloto/ciclos/{cid}/perdidas", json={
                "causal": "Torcido",
                "cantidad": 18,
            }, headers=hdr)
            assert r_p1.status_code == 200, r_p1.text
            assert r_p1.json()["ciclo"]["total_perdido"] == 18

            # 6. Finalizar ciclo: cambia a Terminado sin modificar historico_curvas durante la semana;
            # la sincronización ocurre en lote semanal al cargar Recepción.
            r_fin = client.post(f"/api/campo/piloto/ciclos/{cid}/finalizar", headers=hdr)
            assert r_fin.status_code == 200, r_fin.text
            assert r_fin.json()["ciclo"]["estado"] == "Terminado"

            from app.services.piloto_service import sincronizar_ciclos_terminados_a_historico_curvas
            with Sess() as db:
                assert db.query(HistoricoCurva).filter(HistoricoCurva.variedad_nombre == "AlbaPiloto").first() is None
                sincronizar_ciclos_terminados_a_historico_curvas(db)
                hc = db.query(HistoricoCurva).filter(HistoricoCurva.variedad_nombre == "AlbaPiloto").first()
                assert hc is not None
                assert float(hc.corte_1 or 0) == 250.0
                assert str(hc.fecha_desbotone) == "2026-10-15"

            # 7. Eliminar en cascada
            r_del = client.delete(f"/api/campo/piloto/ciclos/{cid}", headers=hdr)
            assert r_del.status_code == 200, r_del.text
            with Sess() as db:
                assert db.query(CicloPilotoCorte).filter(CicloPilotoCorte.ciclo_id == cid).count() == 0
                assert db.query(CicloPilotoPerdida).filter(CicloPilotoPerdida.ciclo_id == cid).count() == 0
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_corte1_autollenado_fecha_inicio_produccion_y_validacion(tmp_path: Path):
    eng = create_engine(f"sqlite:///{(tmp_path / 'mov_pil_c1.db').as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng)
    Sess = sessionmaker(autocommit=False, autoflush=False, bind=eng)

    def _override_db():
        with Sess() as s:
            yield s

    @contextmanager
    def _isolated_uow(sede_id: str | None = None):
        with Sess() as s:
            yield s

    with Sess() as db:
        db.add(SedeConfig(codigo="CH", nombre="Jardines de Chía", tipo_cultivo="ciclo_corto", activa=True))
        db.add(Variedad(nombre="AlbaC1", flor="Daisy", color="White", dia_inicio=70, corte_luz=16, dias_ciclo=84, activo=True))
        db.add(Usuario(
            username="op_c1",
            nombre_completo="Operario C1",
            password_hash=hash_password("1234"),
            rol="Capturador Piloto (APK)",
            sede_codigo="CH",
            activo=True,
        ))
        db.commit()

    app.dependency_overrides[get_db] = _override_db
    try:
        with patch("app.core.database.unit_of_work", _isolated_uow):
            client = TestClient(app)
            r_pin = client.post("/api/campo/movil-pin", json={"username": "op_c1", "pin": "1234"})
            assert r_pin.status_code == 200, r_pin.text
            hdr = {"Authorization": f"Bearer {r_pin.json()['access_token']}", "X-Sede-Id": "CH"}

            r_cre = client.post("/api/campo/piloto/ciclos", json={
                "producto": "Pompón",
                "bloque": "04",
                "cama": 5,
                "lado": "B",
                "variedad": "AlbaC1",
                "fecha_siembra": "2026-09-01",
                "fecha_desbotone": "2026-10-15",
                "numero_plantas": 1000,
            }, headers=hdr)
            assert r_cre.status_code == 200, r_cre.text
            cid = r_cre.json()["ciclo"]["id"]
            assert not r_cre.json()["ciclo"]["fecha_inicio_produccion"]

            # Rechaza Corte 1 anterior a siembra o desbotone
            r_err_s = client.post(f"/api/campo/piloto/ciclos/{cid}/cortes", json={
                "numero_corte": 1,
                "fecha_registro": "2026-08-25",
                "total_corte": 120,
            }, headers=hdr)
            assert r_err_s.status_code == 400

            r_err_d = client.post(f"/api/campo/piloto/ciclos/{cid}/cortes", json={
                "numero_corte": 1,
                "fecha_registro": "2026-10-10",
                "total_corte": 120,
            }, headers=hdr)
            assert r_err_d.status_code == 400

            # Corte 1 válido llena fecha_inicio_produccion y dias_a_inicio_corte,
            # pero NO sincroniza historico_curvas mientras estado == 'Activo' (PIL-SYNC-02)
            r_ok = client.post(f"/api/campo/piloto/ciclos/{cid}/cortes", json={
                "numero_corte": 1,
                "fecha_registro": "2026-11-10",
                "total_corte": 180,
            }, headers=hdr)
            assert r_ok.status_code == 200, r_ok.text
            ciclo_upd = r_ok.json()["ciclo"]
            assert ciclo_upd["fecha_inicio_produccion"] == "2026-11-10"
            assert ciclo_upd["dias_a_inicio_corte"] == 70

            with Sess() as db:
                hc = db.query(HistoricoCurva).filter(HistoricoCurva.variedad_nombre == "AlbaC1").first()
                assert hc is None

            # Finalizar durante la semana deja estado == 'Terminado' sin sincronizar aún a historico_curvas
            r_fin = client.post(f"/api/campo/piloto/ciclos/{cid}/finalizar", headers=hdr)
            assert r_fin.status_code == 200, r_fin.text
            assert r_fin.json()["ciclo"]["estado"] == "Terminado"

            from app.services.piloto_service import sincronizar_ciclos_terminados_a_historico_curvas
            with Sess() as db:
                assert db.query(HistoricoCurva).filter(HistoricoCurva.variedad_nombre == "AlbaC1").first() is None
                sincronizar_ciclos_terminados_a_historico_curvas(db)
                hc = db.query(HistoricoCurva).filter(HistoricoCurva.variedad_nombre == "AlbaC1").first()
                assert hc is not None
                assert str(hc.fecha_inicio_produccion) == "2026-11-10"
                assert float(hc.corte_1 or 0) == 180.0
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_pil_sync_02_saneamiento_activos_y_guardia(tmp_path: Path):
    from datetime import date
    from app.core.database import init_phase4_tables
    from app.models.models import CicloPiloto, HistoricoCurva, Variedad
    from app.services.piloto_service import _sync_ciclo_to_historico_curvas

    eng = create_engine(f"sqlite:///{(tmp_path / 'pil_sync_02.db').as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng)
    init_phase4_tables(eng)
    Sess = sessionmaker(bind=eng, autoflush=False, autocommit=False)

    with Sess() as db:
        var = Variedad(nombre="Zippo", flor="Daisy", color="Yellow", dia_inicio=70, corte_luz=16, dias_ciclo=84, activo=True)
        db.add(var)
        db.flush()
        # Ciclo Activo + registro parcial en historico_curvas (como los reportados en PIL-SYNC-02)
        c_act = CicloPiloto(
            sede_id="CH", bloque="B01", lado="A", cama=11, variedad="Zippo",
            fecha_siembra="2026-11-20", numero_plantas=5064, estado="Activo",
        )
        c_term = CicloPiloto(
            sede_id="CH", bloque="B01", lado="A", cama=12, variedad="Zippo",
            fecha_siembra="2026-10-09", numero_plantas=4560, estado="Terminado",
        )
        db.add_all([c_act, c_term])
        db.flush()
        # Guardia directa en _sync_ciclo_to_historico_curvas
        _sync_ciclo_to_historico_curvas(db, c_act)
        assert db.query(HistoricoCurva).count() == 0

        # Simular filas parciales ya insertadas antes del fix
        db.add(HistoricoCurva(
            variedad_id=var.id, variedad_nombre="Zippo", fecha_siembra=date(2026, 11, 20),
            numero_plantas=5064, corte_1=525.0,
        ))
        db.add(HistoricoCurva(
            variedad_id=var.id, variedad_nombre="Zippo", fecha_siembra=date(2026, 12, 29),
            numero_plantas=1000, corte_1=300.0,
        ))
        db.add(HistoricoCurva(
            variedad_id=var.id, variedad_nombre="Zippo", fecha_siembra=date(2026, 10, 9),
            numero_plantas=4560, corte_1=700.0, corte_2=1340.0,
        ))
        db.commit()

    # Al ejecutar init_phase4_tables (arranque), deben eliminarse las 2 parciales y mantenerse la Terminado
    init_phase4_tables(eng)
    with Sess() as db:
        rows = db.query(HistoricoCurva).all()
        assert len(rows) == 1
        assert str(rows[0].fecha_siembra) == "2026-10-09"
        assert float(rows[0].corte_1 or 0) == 700.0
        eng.dispose()


def test_publicar_plano_piloto_calcula_densidad_real(tmp_path: Path):
    from app.models.models import CicloPiloto, Ubicacion
    from app.services.piloto_service import publicar_plano_piloto_a_movil

    eng = create_engine(f"sqlite:///{(tmp_path / 'mov_pil_dens.db').as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng)
    Sess = sessionmaker(autocommit=False, autoflush=False, bind=eng)

    with Sess() as db:
        db.add(SedeConfig(codigo="CH", nombre="Jardines de Chía", tipo_cultivo="ciclo_corto", area_neta_cama_m2=36.0, activa=True))
        db.add(Ubicacion(sede="CH", bloque="01", nave="01", lado="A", cama="44", area_m2=36.0, capacidad_plantas=5088))
        db.commit()

        res = publicar_plano_piloto_a_movil(
            db,
            items=[
                {"bloque": "01", "lado": "A", "cama": 44, "variedad": "Allstar", "fecha_siembra": "2026-09-01", "plantas": 5088},
                {"bloque": "02", "lado": "B", "cama": 10, "variedad": "Alba", "fecha_siembra": "2026-09-01", "plantas": 3600},
            ],
            sede_id="CH",
        )
        assert res["creados"] == 2
        c1 = db.query(CicloPiloto).filter(CicloPiloto.bloque == "01", CicloPiloto.cama == 44).first()
        c2 = db.query(CicloPiloto).filter(CicloPiloto.bloque == "02", CicloPiloto.cama == 10).first()
        assert c1 is not None and c1.densidad_siembra == 141.3
        assert c2 is not None and c2.densidad_siembra == 100.0
