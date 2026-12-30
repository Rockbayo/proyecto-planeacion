from datetime import date
from pathlib import Path
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.models.models import Base, CicloPiloto, HistoricoCurva, Siembra, Ubicacion, Variedad


def test_sop_ml_04_ptq_mint_y_conformal(tmp_path: Path):
    from app.core.database import init_phase4_tables
    from app.services.ml_forecast_service import (
        LABELS_DRIVERS,
        obtener_bandas_conformal_balance,
        reconciliar_jerarquico_mint,
    )

    assert "ptq_semanal" in LABELS_DRIVERS
    assert "ptq_semanal_lag1" in LABELS_DRIVERS
    assert "ptq_semanal_lag2" in LABELS_DRIVERS

    proy = [
        {"semana_iso": "S202652", "variedad": "Alba", "tallos_ml_p50": 1003, "tallos_ml_p10": 880, "tallos_ml_p90": 1150},
        {"semana_iso": "S202652", "variedad": "Zippo", "tallos_ml_p50": 2005, "tallos_ml_p10": 1750, "tallos_ml_p90": 2300},
        {"semana_iso": "S202652", "variedad": "CushionRed", "tallos_ml_p50": 1502, "tallos_ml_p10": 1300, "tallos_ml_p90": 1720},
    ]
    var_flor = {"alba": "Daisy", "zippo": "Daisy", "cushionred": "Cushion"}
    rec = reconciliar_jerarquico_mint(proy, var_flor, target_por_semana={"S202652": 4600})
    assert sum(r["tallos_ml_p50"] for r in rec) == 4600
    assert sum(r["tallos_ml_p50"] for r in rec if r["flor_nivel1"] == "Daisy") + sum(
        r["tallos_ml_p50"] for r in rec if r["flor_nivel1"] == "Cushion"
    ) == 4600
    for r in rec:
        assert 0 <= r["tallos_ml_p10"] <= r["tallos_ml_p50"] <= r["tallos_ml_p90"]

    eng = create_engine(f"sqlite:///{(tmp_path / 'sop_ml_04.db').as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng)
    init_phase4_tables(eng)
    Sess = sessionmaker(bind=eng, autoflush=False, autocommit=False)
    with Sess() as db:
        db.execute(text("""
            INSERT INTO ml_predicciones_hibridas (semana_iso, variedad, tallos_biologico, tallos_ml_p50, tallos_ml_p10, tallos_ml_p90, factor_ajuste_ml)
            VALUES ('S202652', 'Alba', 1000, 1000, 850, 1180, 1.0);
        """))
        db.execute(text("INSERT INTO ml_modelo_metadata (sede_id, estado, wape_ml_backtest) VALUES ('CH', 'CALIBRADO', 14.0);"))
        db.commit()

        bandas = obtener_bandas_conformal_balance(db, ["202652", "202701"], [50000.0, 60000.0], sede_id="CH")
        assert len(bandas) == 2
        assert bandas[0][0] < 50000.0 < bandas[0][1]
        assert bandas[1][0] < 60000.0 < bandas[1][1]

        # SOP-ML-05: crecimiento monótono T1 < T2 < T3 sin salto invertido en semana 13
        sems_52 = [f"2027{w:02d}" for w in range(1, 53)]
        of_52 = [100000.0] * 52
        bandas_52 = obtener_bandas_conformal_balance(db, sems_52, of_52, sede_id="CH")
        half_w = [((hi - lo) / (2.0 * 100000.0)) for lo, hi in bandas_52]
        avg_t1 = sum(half_w[:10]) / 10.0
        avg_t2 = sum(half_w[10:14]) / 4.0
        avg_t3 = sum(half_w[14:]) / len(half_w[14:])
        assert avg_t1 < avg_t2 < avg_t3
        assert half_w[13] >= half_w[12]
        assert max(half_w[:10]) <= 0.14
        eng.dispose()


def test_sop_ml_04_desbotone_y_aprovechamiento_real(tmp_path: Path):
    from app.core.database import init_phase4_tables
    from app.services.fenologia_service import calcular_desplazamiento_desbotone_piloto
    from app.services.recepcion_diaria_service import calcular_aprovechamiento_resumen

    eng = create_engine(f"sqlite:///{(tmp_path / 'sop_ml_04_b.db').as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng)
    init_phase4_tables(eng)
    Sess = sessionmaker(bind=eng, autoflush=False, autocommit=False)

    with Sess() as db:
        v = Variedad(nombre="Zippo", flor="Daisy", color="Yellow", dia_inicio=70, corte_luz=16, dias_ciclo=84, activo=True)
        u = Ubicacion(bloque="01", nave="01", lado="A", cama=1, area_m2=36.0, capacidad_plantas=1000)
        db.add_all([v, u])
        db.flush()

        # Histórico: 45 días a desbotone, 85% aprovechamiento
        db.add(HistoricoCurva(
            variedad_id=v.id, variedad_nombre="Zippo",
            fecha_siembra=date(2026, 7, 1),
            fecha_desbotone=date(2026, 8, 15),
            fecha_inicio_produccion=date(2026, 9, 10),
            numero_plantas=1000, corte_1=500.0, corte_2=350.0,
        ))
        # Piloto activo con desbotone adelantado (40 días -> delta -5 días)
        db.add(CicloPiloto(
            sede_id="CH", bloque="01", lado="A", cama=1, variedad="Zippo",
            fecha_siembra="2026-10-01", numero_plantas=1000,
            fecha_desbotone="2026-11-10", dias_a_desbotone=40, estado="Activo",
        ))
        # Siembra activa cosechando en semana de 2026-12-24 (2026-10-01 + 84d = 2026-12-24 -> S202652)
        db.add(Siembra(
            ubicacion_id=u.id, variedad_id=v.id,
            fecha_siembra=date(2026, 10, 1), plantas_sembradas=1000,
        ))
        from app.models.models import RecepcionDiariaPoscosecha
        db.add(RecepcionDiariaPoscosecha(
            fecha="2026-12-24", semana_iso="S202652", dia_semana=3,
            bloque="01", variedad="Zippo", tallos=780,
        ))
        db.commit()

        desb = calcular_desplazamiento_desbotone_piloto(db=db, sede_id="CH")
        assert desb["muestras"] == 1
        assert -7.0 <= desb["delta_global_dias"] <= 7.0
        assert desb["delta_global_dias"] == -5.0

        res = calcular_aprovechamiento_resumen(db)
        assert res["tiene_datos"] is True
        assert res["mensual_pct"] == 85.0
        assert res["aprovechamiento_poscosecha_real_pct"] == 78.0
        assert res["brecha_aprov_piloto_vs_finca_pp"] == 7.0

        # Denominador incompleto (> 120%) debe devolver None en aprovechamiento_poscosecha_real_pct
        db.add(RecepcionDiariaPoscosecha(
            fecha="2026-12-25", semana_iso="S202652", dia_semana=4,
            bloque="02", variedad="Zippo", tallos=100000,
        ))
        db.commit()
        res_inc = calcular_aprovechamiento_resumen(db)
        assert res_inc["aprovechamiento_poscosecha_real_pct"] is None
        eng.dispose()
