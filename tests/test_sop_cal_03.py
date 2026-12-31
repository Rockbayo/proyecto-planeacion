"""SOP-CAL-03 — Precisión real fuera de muestra y aislamiento de la BD en calibración.

Cubre:
  - La medida C: sum|real-estimado| / sum(real) sobre datalake_ejecuciones en las últimas 12
    semanas ISO cerradas; por flor y global.
  - D: con menos de 4 semanas -> 'Sin datos suficientes' (suficiente=False, sin %).
  - A: guardar/cargar calibración usan SIEMPRE la sesión recibida; calibrar con una sesión temporal
    NO cambia la BD por defecto, y calibrar una finca != CH no cambia la configuración de CH.

Todo trabaja sobre BD temporales o SOP_DATA_DIR temporal (conftest): nunca se toca data/.
"""
from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.models.models import Base, DatalakeEjecucion, HistoricoCurva, Variedad
from app.models.config_models import EspecieCultivoConfig, OperacionGobernanzaConfig

_HOY = date(2026, 12, 30)  # semana ISO 53 -> ventana de 12 cerradas = 202641..202652


def _engine_tmp(tmp_path: Path, nombre: str):
    eng = create_engine(f"sqlite:///{(tmp_path / nombre).as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng)
    return eng, sessionmaker(bind=eng, autoflush=False, autocommit=False)


def _add_dl(db, semana, flor, variedad, real, est):
    db.add(DatalakeEjecucion(
        semana=str(semana), flor=flor, color="X", variedad=variedad,
        real_recepcionado=float(real), estimado_proyectado=float(est),
        balance_pct=0.0, fuente="test",
    ))


# ---------------------------------------------------------------------------
# C — medida de precisión reproducible
# ---------------------------------------------------------------------------
def test_precision_datalake_formula_y_ventana(tmp_path):
    from app.services.calibracion_service import calcular_precision_datalake, _ultimas_semanas_iso_cerradas

    ventana = _ultimas_semanas_iso_cerradas(12, hoy=_HOY)
    assert ventana[0] == "202641" and ventana[-1] == "202652"

    eng, Sess = _engine_tmp(tmp_path, "prec.db")
    with Sess() as db:
        # 5 semanas con real=100, est=90 -> |10|/100 = 10% exacto
        for i, sem in enumerate(ventana[:5]):
            _add_dl(db, sem, "Daisy", f"V{i}", 100, 90)
        # una semana fuera de ventana (no debe contar)
        _add_dl(db, "202630", "Daisy", "Vx", 100, 0)
        db.commit()

        res = calcular_precision_datalake(db=db, hoy=_HOY)
        assert res["suficiente"] is True  # 5 >= 4
        assert res["n_semanas_usadas"] == 5
        assert res["por_flor"]["Daisy"]["wape_%"] == 10.0
        assert res["global"]["wape_%"] == 10.0
        assert res["periodo"] == {"desde": "202641", "hasta": "202652"}
    eng.dispose()


def test_precision_excluye_semanas_sin_recepcion(tmp_path):
    from app.services.calibracion_service import calcular_precision_datalake, _ultimas_semanas_iso_cerradas
    ventana = _ultimas_semanas_iso_cerradas(12, hoy=_HOY)
    eng, Sess = _engine_tmp(tmp_path, "prec2.db")
    with Sess() as db:
        for sem in ventana[:4]:
            _add_dl(db, sem, "Daisy", "V", 100, 95)
        # semana con recepción 0 -> excluida e informada
        _add_dl(db, ventana[4], "Daisy", "V", 0, 50)
        db.commit()
        res = calcular_precision_datalake(db=db, hoy=_HOY)
        assert ventana[4] in res["semanas_sin_recepcion"]
        assert res["n_semanas_usadas"] == 4
        assert res["suficiente"] is True
    eng.dispose()


def test_precision_pocas_semanas_sin_datos_suficientes(tmp_path):
    from app.services.calibracion_service import calcular_precision_datalake, _ultimas_semanas_iso_cerradas
    ventana = _ultimas_semanas_iso_cerradas(12, hoy=_HOY)
    eng, Sess = _engine_tmp(tmp_path, "prec3.db")
    with Sess() as db:
        _add_dl(db, ventana[0], "Daisy", "V", 100, 90)  # una sola semana
        db.commit()
        res = calcular_precision_datalake(db=db, hoy=_HOY)
        assert res["suficiente"] is False
        assert res["n_semanas_usadas"] == 1
    eng.dispose()


def test_suficiencia_por_flor_independiente(tmp_path):
    """Ajuste 2: la suficiencia se evalúa POR FLOR. Una flor con < 4 semanas queda
    'suficiente' False y wape None aunque otra flor sí tenga datos."""
    from app.services.calibracion_service import calcular_precision_datalake, _ultimas_semanas_iso_cerradas
    ventana = _ultimas_semanas_iso_cerradas(12, hoy=_HOY)
    eng, Sess = _engine_tmp(tmp_path, "prec_pf.db")
    with Sess() as db:
        for sem in ventana[:4]:               # Daisy: 4 semanas -> suficiente
            _add_dl(db, sem, "Daisy", "V", 100, 90)
        for sem in ventana[:2]:               # Rosa: solo 2 semanas -> insuficiente
            _add_dl(db, sem, "Rosa", "R", 100, 90)
        db.commit()
        res = calcular_precision_datalake(db=db, hoy=_HOY)
        assert res["por_flor"]["Daisy"]["suficiente"] is True
        assert res["por_flor"]["Daisy"]["wape_%"] == 10.0
        assert res["por_flor"]["Rosa"]["suficiente"] is False
        assert res["por_flor"]["Rosa"]["wape_%"] is None
    eng.dispose()


def test_semanas_faltantes_en_sin_recepcion(tmp_path):
    """Ajuste 3: las semanas de la ventana SIN ninguna fila también se informan como
    semanas_sin_recepcion (no solo las que tienen recepción 0)."""
    from app.services.calibracion_service import calcular_precision_datalake, _ultimas_semanas_iso_cerradas
    ventana = _ultimas_semanas_iso_cerradas(12, hoy=_HOY)
    eng, Sess = _engine_tmp(tmp_path, "prec_falt.db")
    with Sess() as db:
        for sem in ventana[:4]:               # solo 4 de 12 semanas tienen filas
            _add_dl(db, sem, "Daisy", "V", 100, 90)
        db.commit()
        res = calcular_precision_datalake(db=db, hoy=_HOY)
        faltantes = ventana[4:]               # las 8 semanas sin ninguna fila
        for sem in faltantes:
            assert sem in res["semanas_sin_recepcion"], f"{sem} debería estar en sin_recepcion"
        assert res["n_semanas_usadas"] == 4
    eng.dispose()


def test_wape_no_filtra_estimado_cero(tmp_path):
    """Duda 1 (resuelta): tallos recibidos SIN estimado son error real; NO se filtra
    estimado>0. real=100 est=0 en 4 semanas -> WAPE 100%."""
    from app.services.calibracion_service import calcular_precision_datalake, _ultimas_semanas_iso_cerradas
    ventana = _ultimas_semanas_iso_cerradas(12, hoy=_HOY)
    eng, Sess = _engine_tmp(tmp_path, "prec_est0.db")
    with Sess() as db:
        for sem in ventana[:4]:
            _add_dl(db, sem, "Daisy", "V", 100, 0)   # estimado 0, recibido 100
        db.commit()
        res = calcular_precision_datalake(db=db, hoy=_HOY)
        assert res["suficiente"] is True
        assert res["por_flor"]["Daisy"]["wape_%"] == 100.0
        assert res["global"]["wape_%"] == 100.0
    eng.dispose()


# ---------------------------------------------------------------------------
# A — aislamiento de la BD: calibrar NO toca la BD por defecto
# ---------------------------------------------------------------------------
def _snapshot_especies(db):
    return {
        e.nombre: (e.alpha_calibrado, e.num_ciclos_calibrado, e.wape_pct, e.bias_pct)
        for e in db.query(EspecieCultivoConfig).all()
    }


def _poblar_calibracion_fuente(db):
    """Variedad + histórico + especie + gobernanza para poder ejecutar la calibración."""
    v = Variedad(nombre="Zippo", flor="Daisy", color="Yellow", dia_inicio=70, corte_luz=16, dias_ciclo=84, activo=True)
    db.add(v)
    db.flush()
    base_fs = date(2026, _HOY.month, min(_HOY.day, 28)) - timedelta(days=365)
    for idx in range(5):
        fs = base_fs + timedelta(days=idx * 2)
        db.add(HistoricoCurva(
            variedad_id=v.id, variedad_nombre="Zippo", fecha_siembra=fs,
            fecha_inicio_produccion=fs + timedelta(days=70), numero_plantas=1000,
            corte_1=450.0, corte_2=400.0,
        ))
    db.add(EspecieCultivoConfig(nombre="Daisy", especie_padre="Pompón", alpha_calibrado=1.0, num_ciclos_calibrado=9))
    db.add(OperacionGobernanzaConfig())
    db.commit()


def _df_wf():
    return pd.DataFrame([
        {"Semana_Estimada": "202650", "Flor": "Daisy", "Variedad": "Zippo", "Tallos_Estimados": 1000.0, "Tallos_Recepcionados": 950.0},
        {"Semana_Estimada": "202651", "Flor": "Daisy", "Variedad": "Zippo", "Tallos_Estimados": 1000.0, "Tallos_Recepcionados": 970.0},
        {"Semana_Estimada": "202652", "Flor": "Daisy", "Variedad": "Zippo", "Tallos_Estimados": 1000.0, "Tallos_Recepcionados": 980.0},
    ])


def test_estrategia_profundo_por_error_real_no_wape_guardado(tmp_path):
    """F: la estrategia (Ligero/Estándar/Profundo) se decide con el ERROR REAL del pronóstico
    (calcular_precision_datalake), no con el WAPE de ajuste guardado. Con wape_pct guardado = 1.33
    (que daría 'Ligero') pero error real ~20% -> 'Profundo'."""
    from app.services.calibracion_service import (
        ejecutar_iteraciones_segmentadas_por_flor,
        _ultimas_semanas_iso_cerradas,
    )
    eng, Sess = _engine_tmp(tmp_path, "cal_estr.db")
    with Sess() as db:
        _poblar_calibracion_fuente(db)
        # WAPE de ajuste guardado muy bajo (1.33 -> habría sido 'Ligero')
        daisy = db.query(EspecieCultivoConfig).filter_by(nombre="Daisy").first()
        daisy.wape_pct = 1.33
        # Error real ~20% en la ventana vigente (hoy real, igual que lee el servicio)
        ventana = _ultimas_semanas_iso_cerradas(12)
        for sem in ventana[:4]:
            _add_dl(db, sem, "Daisy", "Zippo", 100, 80)   # |100-80|/100 = 20%
        db.commit()

        out = ejecutar_iteraciones_segmentadas_por_flor(
            db=db, df_wf=_df_wf(), grid_alphas=[0.2, 0.5, 0.8], grid_ciclos=[3, 5]
        )
        res = out["resultado"]
        assert res["por_flor"]["Daisy"]["estrategia"] == "Profundo"
        assert res["global"]["estrategia"] == "Profundo"
    eng.dispose()


def test_calibrar_sesion_temporal_no_cambia_default(tmp_path):
    """Calibrar con una sesión de BD temporal escribe en ESA BD, no en la BD por defecto (CH)."""
    from app.core.database import SessionLocal
    from app.services.calibracion_service import ejecutar_iteraciones_segmentadas_por_flor

    # Snapshot de la configuración de CH (BD por defecto del SOP_DATA_DIR temporal del conftest)
    with SessionLocal() as ch:
        antes = _snapshot_especies(ch)

    eng, Sess = _engine_tmp(tmp_path, "cal_iso.db")
    with Sess() as db:
        _poblar_calibracion_fuente(db)
        ejecutar_iteraciones_segmentadas_por_flor(db=db, df_wf=_df_wf(), grid_alphas=[0.2, 0.5, 0.8], grid_ciclos=[3, 5])
        # La especie de la BD temporal recibió la calibración (alpha o wape poblados)
        daisy_tmp = db.query(EspecieCultivoConfig).filter_by(nombre="Daisy").first()
        assert daisy_tmp is not None and daisy_tmp.wape_pct is not None

    # La BD por defecto (CH) no cambió
    with SessionLocal() as ch:
        despues = _snapshot_especies(ch)
    assert despues == antes, "Calibrar sobre una sesión temporal NO debe modificar la BD por defecto"
    eng.dispose()


def test_calibrar_finca_distinta_no_cambia_ch(tmp_path, monkeypatch):
    """Calibrar una finca != CH no cambia especies_cultivo_config ni gobernanza de CH."""
    from app.core import database as db_mod
    from app.services.calibracion_service import ejecutar_iteraciones_segmentadas_por_flor

    with db_mod.unit_of_work("CH") as ch:
        antes = _snapshot_especies(ch)

    # Sembrar datos de calibración en una finca temporal y calibrar con su sesión/sede activa
    with db_mod.unit_of_work("QAFINCA") as f_db:
        _poblar_calibracion_fuente(f_db)
    tok = db_mod.set_active_sede_id("QAFINCA")
    try:
        with db_mod.unit_of_work("QAFINCA") as f_db:
            ejecutar_iteraciones_segmentadas_por_flor(db=f_db, df_wf=_df_wf(), grid_alphas=[0.2, 0.5, 0.8], grid_ciclos=[3, 5])
    finally:
        db_mod.reset_active_sede_id(tok)

    with db_mod.unit_of_work("CH") as ch:
        despues = _snapshot_especies(ch)
    assert despues == antes, "Calibrar una finca != CH NO debe modificar la configuración de CH"
