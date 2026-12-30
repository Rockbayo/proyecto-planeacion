from datetime import date, timedelta
from pathlib import Path
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.models.models import Base, HistoricoCurva, Variedad


def test_sop_logic_06_curva_estacional_y_conformal_sede(tmp_path: Path):
    from app.core.database import _ensure_sede_schema
    from app.services.forecast_service import limpiar_cache_curvas_dinamicas, obtener_curva_estacional
    from app.services.ml_forecast_service import obtener_bandas_conformal_balance

    eng = create_engine(f"sqlite:///{(tmp_path / 'sop_logic_06.db').as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng)
    _ensure_sede_schema(eng)
    Sess = sessionmaker(bind=eng, autoflush=False, autocommit=False)

    with Sess() as db:
        v = Variedad(nombre="Zippo", flor="Daisy", color="Yellow", dia_inicio=70, corte_luz=16, dias_ciclo=84, activo=True)
        db.add(v)
        db.flush()

        # Ciclos de mitad de año (semana ~26 -> junio/julio) con alto aprov (0.95)
        for i in range(4):
            fs = date(2025, 6, 20) + timedelta(days=i * 3)
            db.add(HistoricoCurva(
                variedad_id=v.id, variedad_nombre="Zippo",
                fecha_siembra=fs, fecha_inicio_produccion=fs + timedelta(days=70),
                numero_plantas=1000, corte_1=550.0, corte_2=400.0,
            ))
        # Ciclos de fin de año (semana ~50 -> diciembre) con menor aprov (0.60)
        for i in range(4):
            fs = date(2025, 12, 10) + timedelta(days=i * 3)
            db.add(HistoricoCurva(
                variedad_id=v.id, variedad_nombre="Zippo",
                fecha_siembra=fs, fecha_inicio_produccion=fs + timedelta(days=75),
                numero_plantas=1000, corte_1=350.0, corte_2=250.0,
            ))

        db.execute(text("""
            INSERT INTO ml_predicciones_hibridas
            (semana_iso, variedad, sede_id, tallos_biologico, tallos_ml_p50, tallos_ml_p10, tallos_ml_p90, factor_ajuste_ml)
            VALUES
            ('S202701', 'Zippo', 'CH', 1000, 1000, 900, 1100, 1.0),
            ('S202701', 'Alba', 'FD', 1000, 1000, 500, 1500, 1.0);
        """))
        db.commit()

    limpiar_cache_curvas_dinamicas()
    with Sess() as db:
        c_mid = obtener_curva_estacional("Zippo", woy_siembra=26, alpha=0.5, num_ciclos=3, db=db)
        c_dec = obtener_curva_estacional("Zippo", woy_siembra=50, alpha=0.5, num_ciclos=3, db=db)
        assert c_mid is not None and c_dec is not None
        # La ventana estacional de mitad de año (woy=26) refleja mayor aprovechamiento que la de diciembre (woy=50)
        assert c_mid["aprov"] > c_dec["aprov"]

        # Aislamiento por sede_id en obtener_bandas_conformal_balance
        b_ch = obtener_bandas_conformal_balance(db, ["202701"], [100000.0], sede_id="CH")
        b_fd = obtener_bandas_conformal_balance(db, ["202701"], [100000.0], sede_id="FD")
        assert b_ch[0] != b_fd[0]
        assert (b_fd[0][1] - b_fd[0][0]) > (b_ch[0][1] - b_ch[0][0])
        eng.dispose()
