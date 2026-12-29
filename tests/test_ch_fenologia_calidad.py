"""
Pruebas aisladas para CH-FEN-01 (curva térmica cardinal, corte_luz real, Heat Delay)
y CH-CAL-01 (indicadores DLI / relación fototérmica y DIF).
"""
from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.core.database import Base
from app.models.models import Variedad
from app.services.clima_service import calcular_indicadores_calidad_clima
from app.services.fenologia_service import (
    calcular_desplazamiento_gdd_lote,
    calcular_gdd_cardinal_diario,
    calcular_requerimiento_gdd_variedades,
    limpiar_cache_fenologia,
    obtener_serie_clima_gdd,
)


def _setup_clima_table(conn) -> None:
    conn.execute(text("""
        CREATE TABLE IF NOT EXISTS clima_diario_sede (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sede_id VARCHAR(20) NOT NULL,
            fecha VARCHAR(10) NOT NULL,
            semana_iso VARCHAR(10),
            temp_max FLOAT,
            temp_min FLOAT,
            temp_media FLOAT,
            gdd_base FLOAT,
            radiacion_mj FLOAT,
            precipitacion_mm FLOAT,
            humedad_relativa FLOAT,
            amplitud_termica FLOAT,
            tipo_dato VARCHAR(20),
            fecha_sync TIMESTAMP
        )
    """))


def test_curva_cardinal_no_lineal_penaliza_calor_extremo():
    g_opt = calcular_gdd_cardinal_diario(temp_max=24.0, temp_min=16.0, temp_media=20.0)
    g_cool = calcular_gdd_cardinal_diario(temp_max=18.0, temp_min=10.0, temp_media=14.0)
    g_hot = calcular_gdd_cardinal_diario(temp_max=34.0, temp_min=26.0, temp_media=30.0)
    g_fb = calcular_gdd_cardinal_diario(temp_max=None, temp_min=None, temp_media=None, gdd_fallback=4.35)

    assert g_opt > g_cool > 0.0
    assert g_hot < g_opt, "Por encima de T_opt (20°C) la curva cardinal debe penalizar"
    assert g_fb == 4.35


def test_corte_luz_real_y_heat_delay_en_induccion_sd(tmp_path: Path):
    eng = create_engine(f"sqlite:///{(tmp_path / 'fen.db').as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng)
    Sess = sessionmaker(autocommit=False, autoflush=False, bind=eng)

    with Sess() as db:
        _setup_clima_table(db.connection())
        db.add(Variedad(nombre="AlbaTest", flor="Daisy", color="White", dia_inicio=70, corte_luz=18, dias_ciclo=84, activo=True))

        # Sembrar 60 días de clima: días 0..17 (LD) normales, días 18..35 (SD) con ola de calor >= 29°C
        f_siembra = date(2026, 6, 1)
        for d in range(60):
            dt = f_siembra + timedelta(days=d)
            is_hd = 18 <= d < 28
            tmax = 30.5 if is_hd else 21.0
            tmin = 15.5 if is_hd else 9.0
            tmed = (tmax + tmin) / 2.0
            db.execute(text(
                "INSERT INTO clima_diario_sede (sede_id, fecha, semana_iso, temp_max, temp_min, temp_media, gdd_base, radiacion_mj, amplitud_termica) "
                "VALUES ('CH', :f, :s, :tx, :tn, :tm, 4.5, 16.0, :amp)"
            ), {
                "f": dt.isoformat(),
                "s": f"S{dt.isocalendar()[0]}{dt.isocalendar()[1]:02d}",
                "tx": tmax,
                "tn": tmin,
                "tm": tmed,
                "amp": tmax - tmin,
            })
        db.commit()

        limpiar_cache_fenologia()
        gdd_cat = calcular_requerimiento_gdd_variedades(db=db, sede_id="CH")
        clima_pack = obtener_serie_clima_gdd(db=db, sede_id="CH")

        assert gdd_cat["corte_luz_por_variedad"].get("albatest") == 18

        res = calcular_desplazamiento_gdd_lote(
            fecha_siembra=f_siembra,
            variedad_nombre="AlbaTest",
            flor_tipo="Daisy",
            fecha_referencia=f_siembra + timedelta(days=45),
            gdd_catalogo=gdd_cat,
            clima_pack=clima_pack,
            solo_fase_reproductiva=True,
        )
        assert res["corte_luz_dias"] == 18
        assert res["heat_delay_alerta"] is True
        assert res["heat_delay_dias"] >= 5
        assert res["delta_dias"] > 0.0, "Heat Delay debe atrasar (delta_dias > 0), nunca adelantar"
        assert res["estado_termico"] == "Heat Delay"


def test_indicadores_dli_y_dif_calidad_clima(tmp_path: Path):
    eng = create_engine(f"sqlite:///{(tmp_path / 'cal.db').as_posix()}", connect_args={"check_same_thread": False})
    Sess = sessionmaker(autocommit=False, autoflush=False, bind=eng)

    with Sess() as db:
        _setup_clima_table(db.connection())
        f0 = date(2026, 8, 1)
        # Caso riesgo bajo calibre (radiación baja 4.5 MJ) + DIF alto (15°C)
        for d in range(30):
            dt = f0 + timedelta(days=d)
            db.execute(text(
                "INSERT INTO clima_diario_sede (sede_id, fecha, semana_iso, temp_max, temp_min, temp_media, gdd_base, radiacion_mj, amplitud_termica) "
                "VALUES ('CH', :f, 'S202632', 23.0, 8.0, 15.5, 4.3, 4.5, 15.0)"
            ), {"f": dt.isoformat()})
        db.commit()

        ind = calcular_indicadores_calidad_clima(sede_id="CH", db=db)
        assert ind["dli_invernadero_mol"] < 8.0
        assert ind["riesgo_calibre"] == "alto"
        assert ind["dif_prom_c"] == 15.0
        assert ind["alerta_dif"] is True
