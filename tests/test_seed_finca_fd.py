"""
Pruebas aisladas para FD-ALTA-01: alta e ingesta reproducible de la finca FD (Alstroemeria, perenne)
desde data/seeds/Pronosticador_AL.xlsx sin afectar data/planeacion.db ni CH.
"""
from __future__ import annotations

from pathlib import Path
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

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
