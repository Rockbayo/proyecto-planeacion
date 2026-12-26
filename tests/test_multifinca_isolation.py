"""
Pruebas de aislamiento Multi-BD por Finca (Fase 1 Multi-Finca).
Verifica que cada finca (CH vs F2) opere sobre su propia base SQLite aislada.
"""
from __future__ import annotations

from pathlib import Path
from app.core import database as db_mod
from app.core.paths import get_sede_db_path
from app.models.config_models import SedeConfig
from app.models.models import Variedad


def test_multifinca_isolated_sqlite_dbs(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("SOP_DATA_DIR", str(tmp_path))

    p_ch = get_sede_db_path("CH")
    p_f2 = get_sede_db_path("F2")
    assert p_ch == tmp_path / "planeacion.db"
    assert p_f2 == tmp_path / "fincas" / "F2" / "planeacion.db"
    assert p_ch != p_f2

    # Limpiar cache de engines solo para la sede sintética F2_TEST
    sede_test = "F2_TEST"
    p_test = get_sede_db_path(sede_test)
    assert p_test == tmp_path / "fincas" / sede_test / "planeacion.db"

    try:
        with db_mod.unit_of_work(sede_test) as f2_db:
            f2_db.add(SedeConfig(codigo=sede_test, nombre="Finca Perenne Test", tipo_cultivo="perenne"))
            f2_db.add(Variedad(nombre="VAINILLA_TEST_ISO", flor="Vainilla", color="Verde", activo=True))

        # Verificar que en F2_TEST existe la sede y la variedad con tipo_cultivo='perenne'
        with db_mod.unit_of_work(sede_test) as f2_db:
            s = f2_db.query(SedeConfig).filter(SedeConfig.codigo == sede_test).first()
            v = f2_db.query(Variedad).filter(Variedad.nombre == "VAINILLA_TEST_ISO").first()
            assert s is not None
            assert s.tipo_cultivo == "perenne"
            assert v is not None

        # Verificar que en CH (BD principal) NO aparece la variedad de F2_TEST
        with db_mod.unit_of_work("CH") as ch_db:
            v_ch = ch_db.query(Variedad).filter(Variedad.nombre == "VAINILLA_TEST_ISO").first()
            assert v_ch is None
    finally:
        db_mod._SEDE_ENGINES.pop(sede_test, None)
