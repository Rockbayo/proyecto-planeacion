from datetime import date
from pathlib import Path
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.models.models import Base, HistoricoCurva, Variedad


def test_sop_var_01_espejo_curvas_fenologia_y_api(tmp_path: Path):
    from api.main import app
    from app.core.auth import create_access_token, hash_password
    from app.core.database import _ensure_sede_schema, get_db
    from app.models.models import Usuario
    from app.services.curvas_service import resolver_curva_variedad_con_espejo
    from app.services.fenologia_service import calcular_requerimiento_gdd_variedades, limpiar_cache_fenologia
    from app.services.forecast_service import calcular_curvas_dinamicas, limpiar_cache_curvas_dinamicas

    eng = create_engine(f"sqlite:///{(tmp_path / 'sop_var_01.db').as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng)
    Sess = sessionmaker(bind=eng, autoflush=False, autocommit=False)

    with Sess() as db:
        v_td = Variedad(nombre="Top Dollar", flor="Daisy", color="Yellow", dia_inicio=70, corte_luz=18, dias_ciclo=88, activo=True)
        v_tdp = Variedad(nombre="Top Dollar Pink", flor="Daisy", color="Pink", dia_inicio=68, corte_luz=16, dias_ciclo=84, activo=True)
        db.add_all([v_td, v_tdp])
        db.flush()

        # 6 ciclos reales para Top Dollar, 0 para Top Dollar Pink
        for idx in range(6):
            db.add(HistoricoCurva(
                variedad_id=v_td.id,
                variedad_nombre="Top Dollar",
                fecha_siembra=date(2026, 7, 1 + idx),
                fecha_desbotone=date(2026, 8, 15 + idx),
                fecha_inicio_produccion=date(2026, 9, 10 + idx),
                numero_plantas=1000,
                corte_1=450.0,
                corte_2=400.0,
            ))
        db.commit()

    # Migración idempotente asigna automáticamente 'Top Dollar Pink' -> 'Top Dollar'
    _ensure_sede_schema(eng)
    limpiar_cache_curvas_dinamicas()
    limpiar_cache_fenologia()

    with Sess() as db:
        row_tdp = db.query(Variedad).filter(Variedad.nombre == "Top Dollar Pink").first()
        assert row_tdp is not None
        assert row_tdp.variedad_espejo == "Top Dollar"

        curvas = calcular_curvas_dinamicas(alpha=0.5, num_ciclos=5, db=db)
        assert "Top Dollar" in curvas
        assert "Top Dollar Pink" in curvas
        assert curvas["Top Dollar Pink"]["c1"] == curvas["Top Dollar"]["c1"]
        assert curvas["Top Dollar Pink"]["aprov"] == curvas["Top Dollar"]["aprov"]
        assert curvas["Top Dollar Pink"]["dias_ciclo"] == 84
        assert curvas["Top Dollar Pink"]["corte_luz"] == 16

        # Shrinkage n=2 -> peso propio 0.4
        shrink = resolver_curva_variedad_con_espejo(
            curva_propia={"aprov": 0.50, "dia_inicio": 65, "c1": 0.25, "c2": 0.25},
            n_ciclos_propios=2,
            curva_espejo={"aprov": 0.85, "dia_inicio": 70, "c1": 0.45, "c2": 0.40},
            dias_ciclo_propio=84,
            corte_luz_propio=16,
            nombre_espejo="Top Dollar",
        )
        assert shrink is not None
        assert abs(shrink["aprov"] - (0.50 * 0.4 + 0.85 * 0.6)) < 1e-4

        gdd = calcular_requerimiento_gdd_variedades(db=db, sede_id="CH")
        assert "top dollar pink" in gdd["por_variedad"]
        tdp_gdd = gdd["por_variedad"]["top dollar pink"]
        assert tdp_gdd["origen"] == "Espejo (top dollar)"
        assert tdp_gdd["corte_luz"] == 16
        assert tdp_gdd["dias_total_ref"] == 84

    with Sess() as db:
        db.add(Usuario(
            username="qa_admin",
            nombre_completo="QA Admin",
            password_hash=hash_password("1234"),
            rol="Super Admin",
            sede_codigo="CH",
            session_jti="jti_test",
            activo=True,
        ))
        db.commit()

    from contextlib import contextmanager
    from unittest.mock import patch

    @contextmanager
    def _isolated_uow(sede_id=None, read_only=False):
        with Sess() as s:
            yield s

    def _override_db():
        with Sess() as s:
            yield s

    app.dependency_overrides[get_db] = _override_db
    try:
        with patch("app.core.database.unit_of_work", _isolated_uow):
            client = TestClient(app)
            r_log = client.post("/api/auth/login", json={"username": "qa_admin", "password": "1234"})
            assert r_log.status_code == 200, r_log.text
            tok = r_log.json()["access_token"]
            r_patch = client.patch(
                f"/api/parametrizacion/variedades/{row_tdp.id}/espejo",
                json={"variedad_espejo": "Top Dollar"},
                headers={"Authorization": f"Bearer {tok}", "X-Sede-Id": "CH"},
            )
            assert r_patch.status_code == 200, r_patch.text
            assert r_patch.json()["variedad_espejo"] == "Top Dollar"
    finally:
        app.dependency_overrides.pop(get_db, None)
        eng.dispose()
