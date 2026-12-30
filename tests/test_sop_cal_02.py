from datetime import date, timedelta
from pathlib import Path
import pandas as pd
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.models.models import Base, HistoricoCurva, Variedad


def test_sop_cal_02_score_bias_mediana_y_estacional(tmp_path: Path):
    from app.services.calibracion_service import (
        calcular_score_con_bias,
        ejecutar_iteraciones_segmentadas_por_flor,
    )

    # 1. Penalización 0.15 * abs(bias_v) rompe empates de WAPE a favor de menor sesgo
    s_bajo_bias = calcular_score_con_bias(wape_compuesto=12.0, bias_v=1.0)
    s_alto_bias = calcular_score_con_bias(wape_compuesto=12.0, bias_v=-8.0)
    assert s_bajo_bias < s_alto_bias
    assert abs((s_alto_bias - s_bajo_bias) - 0.15 * 7.0) < 1e-6

    # 2. Integración en calibrador con outlier en Dias_Inicio y mezcla estacional ±6 semanas
    eng = create_engine(f"sqlite:///{(tmp_path / 'sop_cal_02.db').as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng)
    Sess = sessionmaker(bind=eng, autoflush=False, autocommit=False)

    with Sess() as db:
        v = Variedad(nombre="Zippo", flor="Daisy", color="Yellow", dia_inicio=70, corte_luz=16, dias_ciclo=84, activo=True)
        db.add(v)
        db.flush()

        hoy = date.today()
        base_fs = date(2026, hoy.month, min(hoy.day, 28)) - timedelta(days=365)
        for idx in range(5):
            fs = base_fs + timedelta(days=idx * 2)
            db.add(HistoricoCurva(
                variedad_id=v.id,
                variedad_nombre="Zippo",
                fecha_siembra=fs,
                fecha_inicio_produccion=fs + timedelta(days=70),
                numero_plantas=1000,
                corte_1=450.0,
                corte_2=400.0,
            ))
        # Outlier extremo en fecha_inicio_produccion
        fs_out = date(2026, 6, 1)
        db.add(HistoricoCurva(
            variedad_id=v.id,
            variedad_nombre="Zippo",
            fecha_siembra=fs_out,
            fecha_inicio_produccion=fs_out + timedelta(days=145),
            numero_plantas=1000,
            corte_1=200.0,
            corte_2=200.0,
        ))
        db.commit()

        df_wf = pd.DataFrame([
            {"Semana_Estimada": "202650", "Flor": "Daisy", "Variedad": "Zippo", "Tallos_Estimados": 1000.0, "Tallos_Recepcionados": 950.0},
            {"Semana_Estimada": "202651", "Flor": "Daisy", "Variedad": "Zippo", "Tallos_Estimados": 1000.0, "Tallos_Recepcionados": 970.0},
            {"Semana_Estimada": "202652", "Flor": "Daisy", "Variedad": "Zippo", "Tallos_Estimados": 1000.0, "Tallos_Recepcionados": 980.0},
        ])
        res = ejecutar_iteraciones_segmentadas_por_flor(db=db, df_wf=df_wf, grid_alphas=[0.2, 0.5, 0.8], grid_ciclos=[3, 5])
        assert "resultado" in res
        assert "por_flor" in res["resultado"]
        assert "Daisy" in res["resultado"]["por_flor"]
        assert res["resultado"]["global"]["wape_%"] >= 0.0
        eng.dispose()
