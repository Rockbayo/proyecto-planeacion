"""
Test de Arquitectura Desacoplada y Verificación Matemática de Camas Piloto.
Fase 4.0 - Etapa 1.
"""

import os
import sys
import glob

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app.core.database import SessionLocal, init_phase4_tables
from app.services.piloto_service import (
    parsear_y_guardar_reporte_piloto,
    obtener_resumen_ejecutivo_piloto,
    obtener_pareto_causales_perdida,
    obtener_desempeno_por_bloque_y_variedad,
    obtener_perfil_merma_para_ml
)


def test_arquitectura_ui_sin_sqlite3():
    """Valida que la capa API (api/*.py) no importe sqlite3 ni ejecute SQL directo fuera de servicios."""
    api_files = glob.glob("api/*.py")
    assert len(api_files) > 0, "No se encontraron archivos en api/"

    violaciones = []
    for f in api_files:
        with open(f, "r", encoding="utf-8") as fh:
            for line_no, line in enumerate(fh, 1):
                clean = line.strip()
                if clean.startswith("#"):
                    continue
                if "import sqlite3" in clean or "sqlite3.connect" in clean:
                    violaciones.append(f"{f}:{line_no} -> {clean}")

    assert not violaciones, f"Violación de arquitectura: SQL/sqlite3 encontrado en API:\n" + "\n".join(violaciones)


def test_arquitectura_services_repos_sin_streamlit():
    """Valida que ningún archivo en app/services/ o app/repositories/ importe streamlit."""
    domain_files = glob.glob("app/services/*.py") + glob.glob("app/repositories/*.py")
    assert len(domain_files) > 0, "No se encontraron archivos de dominio"

    violaciones = []
    for f in domain_files:
        with open(f, "r", encoding="utf-8") as fh:
            for line_no, line in enumerate(fh, 1):
                clean = line.strip()
                if clean.startswith("#"):
                    continue
                if "import streamlit" in clean or "from streamlit" in clean:
                    violaciones.append(f"{f}:{line_no} -> {clean}")

    assert not violaciones, f"Violación de arquitectura: streamlit encontrado en servicios/repositorios:\n" + "\n".join(violaciones)


def test_ingesta_y_totales_matematicos_piloto():
    """Verifica con exactitud matemática los totales esperados de Reporte_Camas_Piloto.xlsx en DB aislada."""
    import shutil
    import tempfile
    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import sessionmaker
    from app.core.paths import get_db_path

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_db_path = os.path.join(tmp_dir, "piloto_test.db")
        shutil.copy2(get_db_path(), tmp_db_path)
        tmp_engine = create_engine(f"sqlite:///{tmp_db_path}", connect_args={"check_same_thread": False})
        TmpSession = sessionmaker(autocommit=False, autoflush=False, bind=tmp_engine)
        db = TmpSession()
        try:
            db.execute(text("DELETE FROM ciclos_piloto;"))
            db.commit()

            res = parsear_y_guardar_reporte_piloto("tests/fixtures/Reporte_Camas_Piloto.xlsx", db=db)
            assert res["status"] == "success", f"Error en ingesta: {res.get('mensaje')}"

            assert res["camas_procesadas"] == 95, f"Esperado 95 camas, obtenido {res['camas_procesadas']}"
            assert res["variedades_procesadas"] == 41, f"Esperado 41 variedades, obtenido {res['variedades_procesadas']}"
            assert res["total_comerciales"] == 350035, f"Esperado 350,035 comerciales, obtenido {res['total_comerciales']}"
            assert res["total_perdidos"] == 35860, f"Esperado 35,860 perdidos, obtenido {res['total_perdidos']}"
            assert res["tres_puntos_tallos"] == 23275, f"Esperado 23,275 Tres Puntos, obtenido {res['tres_puntos_tallos']}"
            assert abs(res["tres_puntos_pct"] - 64.9) < 0.2, f"Esperado 64.9% Tres Puntos, obtenido {res['tres_puntos_pct']}"

            # Resumen ejecutivo
            resumen = obtener_resumen_ejecutivo_piloto(db=db)
            assert resumen["tiene_datos"] is True
            assert resumen["total_camas"] == 95
            assert resumen["total_comerciales"] == 350035
            assert resumen["total_perdidos"] == 35860

            # Pareto
            df_p = obtener_pareto_causales_perdida(db=db)
            assert not df_p.empty
            assert df_p.iloc[0]["causal"] == "Tres Puntos"
            assert df_p.iloc[0]["tallos_perdidos"] == 23275

            # Feature Map ML
            merma_map = obtener_perfil_merma_para_ml(db=db)
            assert len(merma_map) > 0
            sample_v = next(iter(merma_map.values()))
            assert "merma_historica_var_pct" in sample_v
            assert "aprov_bruto_var_pct" in sample_v
        finally:
            db.close()
            tmp_engine.dispose()


def test_gobernanza_snapshots_inmutables():
    """Valida la gobernanza S&OP: Sobrescritura en ventana provisional y bloqueo inmutable tras sellado de sábado."""
    from app.repositories.snapshots_repository import SnapshotsRepository, SnapshotInmutableError
    from app.services.recepcion_diaria_service import sellar_snapshots_vencidos
    from sqlalchemy import text

    db = SessionLocal()
    try:
        SnapshotsRepository.init_columns(db)
        sem_test = "S209950"
        sem_obj = "S209952"
        # Limpiar pruebas anteriores
        db.execute(text("DELETE FROM snapshots_proyeccion_per4 WHERE semana_corte = :sem"), {"sem": sem_test})
        db.commit()

        # 1. Inserción inicial provisional
        lote_1 = [{"semana_corte": sem_test, "semana_objetivo": sem_obj, "variedad": "TEST_VAR_A", "tallos_proyectados": 5000, "origen": "TEST_AUTO"}]
        res_1 = SnapshotsRepository.upsert_snapshot_lote(db, sem_test, sem_obj, lote_1)
        assert res_1["status"] == "success"
        assert res_1["estado_cierre"] == "PROVISIONAL"
        assert SnapshotsRepository.obtener_estado_snapshot(db, sem_test) == "PROVISIONAL"

        # 2. Sobrescritura permitida mientras esté provisional (ventana Miércoles a Sábado)
        lote_2 = [{"semana_corte": sem_test, "semana_objetivo": sem_obj, "variedad": "TEST_VAR_A", "tallos_proyectados": 5500, "origen": "TEST_RECALC"}]
        res_2 = SnapshotsRepository.upsert_snapshot_lote(db, sem_test, sem_obj, lote_2)
        assert res_2["status"] == "success"
        assert res_2["tallos_congelados"] == 5500

        # 3. Sello de sábado (vencimiento de semana)
        sem_siguiente = "S209951"
        sellados = sellar_snapshots_vencidos(semana_vigente=sem_siguiente, db=db)
        assert sellados >= 1
        assert SnapshotsRepository.obtener_estado_snapshot(db, sem_test) == "SELLADO_SABADO"

        # 4. Intento de modificación sobre registro sellado -> DEBE LANZAR SnapshotInmutableError
        bloqueado = False
        try:
            lote_3 = [{"semana_corte": sem_test, "semana_objetivo": sem_obj, "variedad": "TEST_VAR_A", "tallos_proyectados": 6000, "origen": "TEST_ILLEGAL"}]
            SnapshotsRepository.upsert_snapshot_lote(db, sem_test, sem_obj, lote_3)
        except SnapshotInmutableError:
            bloqueado = True

        assert bloqueado is True, "ERROR DE GOBERNANZA: Se permitió modificar un snapshot con SELLADO_SABADO."

        # Limpiar
        db.execute(text("DELETE FROM snapshots_proyeccion_per4 WHERE semana_corte = :sem"), {"sem": sem_test})
        db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    test_arquitectura_ui_sin_sqlite3()
    print("test_arquitectura_ui_sin_sqlite3: PASSED")
    test_arquitectura_services_repos_sin_streamlit()
    print("test_arquitectura_services_repos_sin_streamlit: PASSED")
    test_ingesta_y_totales_matematicos_piloto()
    print("test_ingesta_y_totales_matematicos_piloto: PASSED")
    test_gobernanza_snapshots_inmutables()
    print("test_gobernanza_snapshots_inmutables: PASSED")
    print("TODOS LOS TESTS DE ARQUITECTURA, DOMINIO Y GOBERNANZA PASARON CON EXCELENCIA.")
