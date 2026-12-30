from datetime import date, timedelta
from pathlib import Path
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.models.models import Base, HistoricoCurva, Variedad


def test_sop_curv_01_mediana_shape_scale_estacional_y_espejo(tmp_path: Path):
    from app.core.database import _ensure_sede_schema
    from app.services.forecast_service import calcular_curvas_dinamicas, limpiar_cache_curvas_dinamicas

    eng = create_engine(f"sqlite:///{(tmp_path / 'sop_curv_01.db').as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng)
    Sess = sessionmaker(bind=eng, autoflush=False, autocommit=False)

    with Sess() as db:
        v_td = Variedad(nombre="Top Dollar", flor="Daisy", color="Yellow", dia_inicio=70, corte_luz=18, dias_ciclo=88, activo=True)
        v_tdp = Variedad(nombre="Top Dollar Pink", flor="Daisy", color="Pink", dia_inicio=68, corte_luz=16, dias_ciclo=84, activo=True)
        db.add_all([v_td, v_tdp])
        db.flush()

        # 5 ciclos normales (70 días a inicio) + 1 outlier extremo (140 días a inicio, baja cosecha)
        hoy = date.today()
        base_fs = date(2026, hoy.month, min(hoy.day, 28)) - timedelta(days=365)
        for idx in range(5):
            fs = base_fs + timedelta(days=idx * 2)
            db.add(HistoricoCurva(
                variedad_id=v_td.id,
                variedad_nombre="Top Dollar",
                fecha_siembra=fs,
                fecha_inicio_produccion=fs + timedelta(days=70),
                numero_plantas=1000,
                corte_1=500.0,
                corte_2=350.0,
            ))
        # Outlier extremo en los últimos ciclos
        fs_out = date(2026, 6, 1)
        db.add(HistoricoCurva(
            variedad_id=v_td.id,
            variedad_nombre="Top Dollar",
            fecha_siembra=fs_out,
            fecha_inicio_produccion=fs_out + timedelta(days=140),
            numero_plantas=1000,
            corte_1=100.0,
            corte_2=100.0,
        ))
        db.commit()

    _ensure_sede_schema(eng)
    limpiar_cache_curvas_dinamicas()

    with Sess() as db:
        curvas = calcular_curvas_dinamicas(alpha=0.5, num_ciclos=3, db=db)
        assert "Top Dollar" in curvas
        td = curvas["Top Dollar"]

        # (a) Mediana inmune al outlier de 140 días (debe mantenerse en 70 días)
        assert td["dia_inicio"] == 70

        # (b) Invariante Shape-Scale: sum(c1..c15) == aprov (tolerancia 1e-6)
        suma_c = sum(td[f"c{i}"] for i in range(1, 16))
        assert abs(suma_c - td["aprov"]) < 1e-6

        # (c) Compatibilidad con variedad_espejo [SOP-VAR-01]
        assert "Top Dollar Pink" in curvas
        tdp = curvas["Top Dollar Pink"]
        assert abs(sum(tdp[f"c{i}"] for i in range(1, 16)) - tdp["aprov"]) < 1e-6
        assert tdp["dias_ciclo"] == 84
        assert tdp["corte_luz"] == 16
        eng.dispose()
