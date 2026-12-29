"""
Pruebas aisladas para PIL-SYNC-01: selección estadística Neyman acotada,
topes (piloto_max_camas_activas / piloto_max_camas_bloque), prioridad por dispersión (Variedad, Bloque)
y publicación directa Plano Oficial -> /movil (CicloPiloto).
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from api.main import app
from api.routers.m01_m03_router import _generar_plano_camas_piloto
from app.core.database import Base, get_db
from app.models.config_models import OperacionGobernanzaConfig, SedeConfig
from app.models.models import CicloPiloto, EstadoSiembra, Siembra, Ubicacion, Variedad


def test_neyman_topes_dispersion_y_publicacion_movil(tmp_path: Path):
    eng = create_engine(f"sqlite:///{(tmp_path / 'pil_sync.db').as_posix()}", connect_args={"check_same_thread": False})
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
        db.add(OperacionGobernanzaConfig(
            piloto_max_camas_activas=4,
            piloto_max_camas_bloque=2,
            piloto_pct_ocupacion_min_bloque=90.0,
            piloto_dias_separacion_bloques=21,
        ))
        v1 = Variedad(nombre="VarAltaDisp", flor="Daisy", color="White", dia_inicio=70, corte_luz=16, dias_ciclo=84, activo=True)
        v2 = Variedad(nombre="VarEstable", flor="Daisy", color="Yellow", dia_inicio=70, corte_luz=16, dias_ciclo=84, activo=True)
        db.add_all([v1, v2])
        db.flush()

        # Bloques 01 y 02 al 100% ocupación (4 camas cada uno)
        for blq in ("01", "02"):
            for i in range(1, 5):
                u = Ubicacion(sede="CH", bloque=blq, nave="01", lado="A", cama=f"{i:03d}", area_m2=36.0, capacidad_plantas=4500)
                db.add(u)
                db.flush()
                var_use = v1 if i <= 2 else v2
                fs = date.today() - timedelta(days=30 + (i * 2 if blq == "01" else i * 3))
                db.add(Siembra(ubicacion_id=u.id, variedad_id=var_use.id, fecha_siembra=fs, area_m2=36.0, plantas_sembradas=4500, estado=EstadoSiembra.EN_PRODUCCION))

        # Dispersión histórica alta para (VarAltaDisp, Bloque 02)
        for d_ini in (68, 86, 70, 88):
            db.add(CicloPiloto(
                sede_id="CH", bloque="02", lado="A", cama=99, variedad="VarAltaDisp",
                fecha_siembra="2026-01-05", numero_plantas=4000, dias_a_inicio_corte=d_ini,
                estado="Terminado", origen_captura="EXCEL_PILOTO",
            ))
        db.commit()

        plano = _generar_plano_camas_piloto(db)
        assert plano["max_camas_activas"] == 4
        assert plano["max_camas_bloque"] == 2
        assert plano["total_camas"] <= 4
        por_blq: dict[str, int] = {}
        for it in plano["items"]:
            por_blq[it["bloque"]] = por_blq.get(it["bloque"], 0) + 1
        assert all(cnt <= 2 for cnt in por_blq.values())
        assert any(it["variedad"] == "VarAltaDisp" and it["bloque"] == "02" for it in plano["items"])

    app.dependency_overrides[get_db] = _override_db
    claims = {"sub": "admin_pil", "nombre": "Admin", "rol": "Super Admin", "jti": "jti-pil-sync"}
    try:
        with (
            patch("app.core.database.unit_of_work", _isolated_uow),
            patch("app.core.auth.decode_access_token", return_value=claims),
            patch("app.core.auth.verify_active_session_jti", return_value=True),
        ):
            client = TestClient(app)
            hdr = {"Authorization": "Bearer t", "X-Sede-Id": "CH"}

            r_pub1 = client.post("/api/m02/plano-piloto/publicar", json={}, headers=hdr)
            assert r_pub1.status_code == 200, r_pub1.text
            assert r_pub1.json()["creados"] == plano["total_camas"]
            assert r_pub1.json()["omitidos"] == 0

            # Segunda publicación no debe duplicar camas ya activas
            r_pub2 = client.post("/api/m02/plano-piloto/publicar", json={}, headers=hdr)
            assert r_pub2.status_code == 200, r_pub2.text
            assert r_pub2.json()["creados"] == 0
            assert r_pub2.json()["omitidos"] == plano["total_camas"]

            r_mov = client.get("/api/campo/piloto/ciclos?estado=Activo&origen=PLANO_OFICIAL", headers=hdr)
            assert r_mov.status_code == 200, r_mov.text
            assert len(r_mov.json()["ciclos"]) == plano["total_camas"]
    finally:
        app.dependency_overrides.pop(get_db, None)
