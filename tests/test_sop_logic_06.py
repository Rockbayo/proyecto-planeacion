from datetime import date, timedelta
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.models.models import Base, HistoricoCurva, Variedad


def _sembrar_historico(db, variedad_nombre="Zippo", flor="Daisy"):
    """Crea una variedad y curvas históricas: mitad de año con aprov alto, fin de año con aprov bajo."""
    v = Variedad(nombre=variedad_nombre, flor=flor, color="Yellow", dia_inicio=70, corte_luz=16, dias_ciclo=84, activo=True)
    db.add(v)
    db.flush()
    # Ciclos de mitad de año (semana ~26) con alto aprovechamiento (0.95)
    for i in range(4):
        fs = date(2025, 6, 20) + timedelta(days=i * 3)
        db.add(HistoricoCurva(
            variedad_id=v.id, variedad_nombre=variedad_nombre,
            fecha_siembra=fs, fecha_inicio_produccion=fs + timedelta(days=70),
            numero_plantas=1000, corte_1=550.0, corte_2=400.0,
        ))
    # Ciclos de fin de año (semana ~50) con menor aprovechamiento (0.60)
    for i in range(4):
        fs = date(2025, 12, 10) + timedelta(days=i * 3)
        db.add(HistoricoCurva(
            variedad_id=v.id, variedad_nombre=variedad_nombre,
            fecha_siembra=fs, fecha_inicio_produccion=fs + timedelta(days=75),
            numero_plantas=1000, corte_1=350.0, corte_2=250.0,
        ))
    return v


def _nueva_db(tmp_path: Path, nombre="sop_logic_06.db"):
    from app.core.database import _ensure_sede_schema
    eng = create_engine(f"sqlite:///{(tmp_path / nombre).as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng)
    _ensure_sede_schema(eng)
    Sess = sessionmaker(bind=eng, autoflush=False, autocommit=False)
    return eng, Sess


def test_estacionalidad_llega_al_tramo3_via_proyeccion(tmp_path: Path):
    """BLOQUEANTE 1: el mismo pedido sembrado en woy 26 vs woy 50 debe dar tallos distintos,
    recorriendo proyectar_cosecha_desde_mva (el flujo real de Balance), no la función aislada."""
    from app.services.forecast_service import limpiar_cache_curvas_dinamicas, calcular_curvas_dinamicas, construir_resolver_estacional
    from app.services.mva_service import proyectar_cosecha_desde_mva

    eng, Sess = _nueva_db(tmp_path)
    with Sess() as db:
        _sembrar_historico(db)
        db.commit()

    limpiar_cache_curvas_dinamicas()
    with Sess() as db:
        curvas_hoy = calcular_curvas_dinamicas(alpha=0.5, num_ciclos=3, db=db)
        var_dict = {v.nombre.strip().lower(): v for v in db.query(Variedad).all()}
        resolver = construir_resolver_estacional(db=db, alpha=0.5, num_ciclos=3)

        def _total_tallos(semana_siembra):
            df = pd.DataFrame([{
                "Variedad": "Zippo",
                "Flor": "Daisy",
                "Color": "Yellow",
                "Semana_Siembra": semana_siembra,
                "Esquejes_Para_Siembra (Final)": 10000.0,
            }])
            proy = proyectar_cosecha_desde_mva(df, db, curvas_dinamicas=curvas_hoy, var_dict=var_dict, resolver_estacional=resolver)
            if proy.empty:
                return 0.0
            return float(proy.select_dtypes("number").to_numpy().sum())

        t_mid = _total_tallos("202726")   # mitad de año (aprov alto)
        t_dec = _total_tallos("202650")   # fin de año (aprov bajo)

        assert t_mid > 0 and t_dec > 0
        # La estacionalidad SÍ llega al Tramo 3: woy 26 rinde más tallos que woy 50.
        assert t_mid > t_dec, f"Estacionalidad sin efecto en Tramo 3: woy26={t_mid} woy50={t_dec}"
    eng.dispose()


def test_reabsorcion_distancia_por_semanas_iso():
    """BLOQUEANTE 2: la distancia se mide en semanas ISO reales (no por posición en la lista de
    semanas con pedido), cruzando el cambio de año. Verifica el invariante distancia == |días|/7."""
    from app.services.capacidad_finita_service import _sugerir_semanas_reabsorcion

    def _fecha(sem):
        s = str(sem)
        return date.fromisocalendar(int(s[:4]), int(s[4:6]), 1)

    # Semana saturada cerca del cambio de año y candidatas con hueco grande + cruce de año.
    sem_sat = "202651"
    semanas_ord = ["202651", "202652", "202702", "202710"]
    techo = 1128
    # 202651 ocupada por encima del techo (no es candidata); el resto, libre.
    occ_sim = {"202651": 2000.0, "202652": 0.0, "202702": 0.0, "202710": 0.0}

    sugeridas = _sugerir_semanas_reabsorcion(semanas_ord, [sem_sat], occ_sim, lambda s: techo)
    por_sem = {s["semana"]: s for s in sugeridas}

    # Las tres semanas libres aparecen como sugerencias.
    assert set(por_sem) == {"202652", "202702", "202710"}, por_sem

    # Invariante ISO en todas: distancia y dirección según fechas reales.
    for sg in sugeridas:
        delta_days = (_fecha(sg["semana"]) - _fecha(sg["semana_saturada_ref"])).days
        assert sg["distancia_semanas"] == int(round(abs(delta_days) / 7.0)), f"distancia por posición, no ISO: {sg}"
        assert sg["direccion"] == ("adelanto" if delta_days < 0 else "atraso")

    # Casos concretos: la adyacente es 1 semana (atraso); la lejana 202710 conserva su distancia
    # ISO real (~11 semanas), imposible bajo el conteo por posición (que daría 3).
    assert por_sem["202652"]["distancia_semanas"] == 1 and por_sem["202652"]["direccion"] == "atraso"
    assert por_sem["202710"]["distancia_semanas"] >= 6, por_sem["202710"]
    # Orden por cercanía: la primera sugerencia es la más cercana a la semana saturada.
    assert sugeridas[0]["semana"] == "202652"


def test_reabsorcion_no_sugiere_la_propia_semana_saturada():
    """BLOQUEANTE B: una semana saturada con camas libres (la satura el ciclo de semanas que
    bloquea, no su propia ocupación) NO puede sugerirse como su propia reabsorción."""
    from app.services.capacidad_finita_service import _sugerir_semanas_reabsorcion

    sem_sat = "202703"
    semanas_ord = ["202703", "202705", "202708"]
    techo = 1128
    # La saturada tiene camas libres (occ < techo); las otras también libres.
    occ_sim = {"202703": 100.0, "202705": 0.0, "202708": 0.0}

    sugeridas = _sugerir_semanas_reabsorcion(semanas_ord, [sem_sat], occ_sim, lambda s: techo)
    semanas = {s["semana"] for s in sugeridas}

    assert sem_sat not in semanas, f"Se sugirió la propia semana saturada: {sugeridas}"
    assert semanas == {"202705", "202708"}
    # Ninguna sugerencia tiene distancia 0 ni se refiere a sí misma.
    for sg in sugeridas:
        assert not (sg["distancia_semanas"] == 0 and sg["semana"] == sg["semana_saturada_ref"])


def test_conformal_aislamiento_por_sede(tmp_path: Path):
    """BLOQUEANTE 3: obtener_bandas_conformal_balance filtra por sede; FD no ve las filas de CH."""
    from app.services.forecast_service import limpiar_cache_curvas_dinamicas
    from app.services.ml_forecast_service import obtener_bandas_conformal_balance

    eng, Sess = _nueva_db(tmp_path)
    with Sess() as db:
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
        b_ch = obtener_bandas_conformal_balance(db, ["202701"], [100000.0], sede_id="CH")
        b_fd = obtener_bandas_conformal_balance(db, ["202701"], [100000.0], sede_id="FD")
        assert b_ch[0] != b_fd[0]
        # FD tiene mayor dispersión (p10=500,p90=1500) que CH (900..1100) -> banda más ancha.
        assert (b_fd[0][1] - b_fd[0][0]) > (b_ch[0][1] - b_ch[0][0])
    eng.dispose()


def test_migracion_etiqueta_filas_con_su_sede(tmp_path: Path):
    """BLOQUEANTE 3 (datos): una BD de finca con filas previas (sin columna sede_id) queda
    etiquetada con SU sede tras migrar, no con 'CH'."""
    from app.core.database import _ensure_sede_schema

    sede_dir = tmp_path / "fincas" / "FD"
    sede_dir.mkdir(parents=True, exist_ok=True)
    eng = create_engine(f"sqlite:///{(sede_dir / 'planeacion.db').as_posix()}", connect_args={"check_same_thread": False})

    # Esquema ANTIGUO: tabla sin columna sede_id, con una fila preexistente.
    with eng.begin() as conn:
        conn.execute(text("""
            CREATE TABLE ml_predicciones_hibridas (
                semana_iso VARCHAR(10) NOT NULL,
                variedad VARCHAR(100) NOT NULL,
                tallos_biologico INTEGER NOT NULL,
                tallos_ml_p50 INTEGER NOT NULL,
                tallos_ml_p10 INTEGER NOT NULL,
                tallos_ml_p90 INTEGER NOT NULL,
                factor_ajuste_ml FLOAT,
                PRIMARY KEY (semana_iso, variedad)
            );
        """))
        conn.execute(text("""
            INSERT INTO ml_predicciones_hibridas
            (semana_iso, variedad, tallos_biologico, tallos_ml_p50, tallos_ml_p10, tallos_ml_p90, factor_ajuste_ml)
            VALUES ('S202701', 'Zippo', 1000, 1000, 900, 1100, 1.0);
        """))

    _ensure_sede_schema(eng)

    with eng.connect() as conn:
        sede = conn.execute(text("SELECT sede_id FROM ml_predicciones_hibridas WHERE variedad='Zippo';")).scalar()
    assert sede == "FD", f"La fila previa quedó como {sede!r}, se esperaba 'FD'"
    eng.dispose()


def test_migracion_corrige_finca_ya_migrada_a_ch(tmp_path: Path):
    """BLOQUEANTE 3 (gap #2): una BD de finca que YA tiene la columna sede_id con 'CH' (abierta con
    una versión previa del fix) debe re-etiquetarse a su sede real en una migración posterior."""
    from app.core.database import _ensure_sede_schema

    sede_dir = tmp_path / "fincas" / "FD"
    sede_dir.mkdir(parents=True, exist_ok=True)
    eng = create_engine(f"sqlite:///{(sede_dir / 'planeacion.db').as_posix()}", connect_args={"check_same_thread": False})

    # Estado 'c1afb56': la columna sede_id YA existe y la fila quedó etiquetada 'CH' por el DEFAULT.
    with eng.begin() as conn:
        conn.execute(text("""
            CREATE TABLE ml_predicciones_hibridas (
                semana_iso VARCHAR(10) NOT NULL,
                variedad VARCHAR(100) NOT NULL,
                sede_id VARCHAR(16) DEFAULT 'CH',
                tallos_biologico INTEGER NOT NULL,
                tallos_ml_p50 INTEGER NOT NULL,
                tallos_ml_p10 INTEGER NOT NULL,
                tallos_ml_p90 INTEGER NOT NULL,
                factor_ajuste_ml FLOAT,
                PRIMARY KEY (semana_iso, variedad)
            );
        """))
        conn.execute(text("""
            INSERT INTO ml_predicciones_hibridas
            (semana_iso, variedad, sede_id, tallos_biologico, tallos_ml_p50, tallos_ml_p10, tallos_ml_p90, factor_ajuste_ml)
            VALUES ('S202701', 'Zippo', 'CH', 1000, 1000, 900, 1100, 1.0);
        """))

    _ensure_sede_schema(eng)

    with eng.connect() as conn:
        sede = conn.execute(text("SELECT sede_id FROM ml_predicciones_hibridas WHERE variedad='Zippo';")).scalar()
    assert sede == "FD", f"La fila mal etiquetada no se corrigió: quedó {sede!r}, se esperaba 'FD'"
    eng.dispose()
