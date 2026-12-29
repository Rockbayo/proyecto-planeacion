"""
Pruebas aisladas para FD-ALTA-01: alta e ingesta reproducible de la finca FD (Alstroemeria, perenne)
desde data/seeds/Pronosticador_AL.xlsx sin afectar data/planeacion.db ni CH.
"""
from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from api.main import app
from app.core.database import Base
from app.models.config_models import EspecieCultivoConfig, SedeConfig, TemporadaFlorConfig
from app.models.models import (
    CapacidadBloque,
    MaestroCamaFisica,
    PlanAprobado,
    PresupuestoProduccion,
    RecepcionDiariaPoscosecha,
    Siembra,
    Variedad,
)
from app.services.capacidad_service import limpiar_cache_capacidad, obtener_capacidad_base
from scripts.seed_finca_fd import DEFAULT_EXCEL, seed_finca_fd_in_sessions


@pytest.mark.skipif(not DEFAULT_EXCEL.exists(), reason="data/seeds/Pronosticador_AL.xlsx no disponible en el entorno")
def test_seed_finca_fd_aislado_y_capacidad_698(tmp_path: Path):
    eng_ch = create_engine(f"sqlite:///{(tmp_path / 'ch.db').as_posix()}", connect_args={"check_same_thread": False})
    eng_fd = create_engine(f"sqlite:///{(tmp_path / 'fd.db').as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng_ch)
    Base.metadata.create_all(bind=eng_fd)
    SessCH = sessionmaker(autocommit=False, autoflush=False, bind=eng_ch)
    SessFD = sessionmaker(autocommit=False, autoflush=False, bind=eng_fd)

    with SessCH() as ch_db, SessFD() as fd_db:
        ch_db.add(SedeConfig(codigo="CH", nombre="Jardines de Chía", tipo_cultivo="ciclo_corto", activa=True))
        ch_db.commit()

        res = seed_finca_fd_in_sessions(ch_db, fd_db, DEFAULT_EXCEL)
        assert res["sede"] == "FD"
        assert res["bloques"] == 11
        assert res["camas_activas"] == 698
        assert res["variedades"] >= 30
        assert res["recepcion_rows"] > 10000
        assert res["plan_rows"] > 1000

        # Verificar que CH solo recibió el registro de sede FD sin contaminar siembras/variedades
        assert ch_db.query(SedeConfig).filter(SedeConfig.codigo == "FD").first() is not None
        assert ch_db.query(Siembra).count() == 0
        assert ch_db.query(Variedad).count() == 0

        # Verificar FD
        sede_fd = fd_db.query(SedeConfig).filter(SedeConfig.codigo == "FD").first()
        assert sede_fd is not None
        assert sede_fd.tipo_cultivo == "perenne"
        esp_fd = fd_db.query(EspecieCultivoConfig).filter(EspecieCultivoConfig.nombre == "Alstroemeria").first()
        assert esp_fd is not None and esp_fd.tipo_ciclo == "perenne"
        assert fd_db.query(TemporadaFlorConfig).filter(TemporadaFlorConfig.sede_codigo == "FD", TemporadaFlorConfig.especie_padre == "Alstroemeria").count() >= 4
        assert fd_db.query(CapacidadBloque).count() == 11
        assert fd_db.query(MaestroCamaFisica).count() == 698
        assert fd_db.query(Siembra).count() == 698
        assert fd_db.query(RecepcionDiariaPoscosecha).count() == res["recepcion_rows"]
        assert fd_db.query(PlanAprobado).count() == res["plan_rows"]
        assert fd_db.query(PresupuestoProduccion).count() == res["presupuesto_semanas"]

        limpiar_cache_capacidad()
        cap = obtener_capacidad_base(fd_db)
        assert cap["censo_totales"]["capacidad"] == 698
        assert cap["censo_totales"]["ocupadas"] == 698

    @contextmanager
    def _isolated_uow(sede_id: str | None = None):
        sf = SessFD if str(sede_id or "CH").upper() == "FD" else SessCH
        with sf() as s:
            yield s

    super_claims = {"sub": "admin_fd_qa", "nombre": "Super Admin", "rol": "Super Admin", "jti": "jti-fd-qa"}
    with (
        patch("app.core.database.unit_of_work", _isolated_uow),
        patch("app.core.auth.decode_access_token", return_value=super_claims),
        patch("app.core.auth.verify_active_session_jti", return_value=True),
    ):
        client = TestClient(app)
        r_sedes = client.get("/api/sedes", headers={"Authorization": "Bearer t"})
        assert r_sedes.status_code == 200, r_sedes.text
        sedes = r_sedes.json().get("sedes", [])
        fd_entry = next((s for s in sedes if s.get("codigo") == "FD"), None)
        assert fd_entry is not None, f"FD no devuelta por /api/sedes: {sedes}"
        assert fd_entry["tipo_cultivo"] == "perenne"

    # FD-OFE-01: verificar que generar_forecast_3_tramos(fd_db) proyecta oferta continua > 0
    from app.services.mva_service import _CACHE_FORECAST_3_TRAMOS, generar_forecast_3_tramos
    _CACHE_FORECAST_3_TRAMOS.clear()
    with SessFD() as fd_db:
        df_fc = generar_forecast_3_tramos(fd_db, horizonte_semanas=52)
        assert not df_fc.empty
        sem_cols = [c for c in df_fc.columns if str(c).isdigit()]
        assert len(sem_cols) >= 52
        for col in sem_cols[:14]:
            assert float(df_fc[col].sum()) > 0
        assert float(df_fc[sem_cols[-1]].sum()) > 0
