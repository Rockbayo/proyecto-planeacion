import os
import sys
import pandas as pd
import pytest
from sqlalchemy import text

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.core.database import SessionLocal, engine
from app.models.models import RecepcionDiariaCama, RecepcionDiariaPoscosecha, Siembra, Ubicacion
from app.services.ocupacion_service import inicializar_o_generar_maestro_camas
from app.services.recepcion_diaria_service import (
    parsear_reporte_recepcion_xls,
    guardar_recepcion_diaria_sqlite,
    calibrar_cohorte_camas_granulares,
    reconstruir_ciclos_cerrados_desde_recepcion,
    _normalizar_bloque_recep,
    _normalizar_cama_id_recep,
)

RUTA_MOV_REAL = os.path.join(os.path.dirname(__file__), "fixtures", "Reporte mov. recepcion.xls")


def _crear_fixture_sintetico_mov(ruta_destino: str, fecha_str: str = "2099-11-20") -> str:
    """Genera un Excel sintético y anonimizado con 33 filas y 19,784 tallos para bloques 01 y 05."""
    filas = []
    # 17 camas válidas en bloque 01 (incluyendo 063 B) y 16 en bloque 05
    camas_b01 = [f"{i:03d} A" for i in range(1, 17)] + ["063 B"]
    camas_b05 = [f"{i:03d} A" for i in range(1, 17)]
    variedades = ["VarSinteticaA", "VarSinteticaB", "VarSinteticaC"]
    col_fecha = fecha_str.replace("-", "/")

    pares = [("01", c) for c in camas_b01] + [("05", c) for c in camas_b05]
    # 32 filas x 600 + 1 fila x 584 = 19,784 tallos exactos
    for idx, (bloque, cama) in enumerate(pares):
        tallos = 584 if idx == len(pares) - 1 else 600
        filas.append({
            "Bloque": bloque,
            "Cama Id": cama,
            "Variedad": variedades[idx % len(variedades)],
            col_fecha: tallos,
        })

    pd.DataFrame(filas).to_excel(ruta_destino, index=False, engine="openpyxl")
    return ruta_destino


@pytest.fixture
def ruta_mov_recepcion(tmp_path):
    if os.path.exists(RUTA_MOV_REAL):
        return RUTA_MOV_REAL, "2026-11-20", False
    fecha_sintetica = "2099-11-20"
    ruta = _crear_fixture_sintetico_mov(str(tmp_path / "Reporte mov. recepcion.xls"), fecha_str=fecha_sintetica)
    return ruta, fecha_sintetica, True


def test_01_parseo_e_ingesta_real_reporte_mov(ruta_mov_recepcion):
    ruta_archivo, fecha_obj, es_sintetico = ruta_mov_recepcion
    assert os.path.exists(ruta_archivo), f"No se encontró {ruta_archivo}"
    db = SessionLocal()
    try:
        inicializar_o_generar_maestro_camas(db)
        df = parsear_reporte_recepcion_xls(ruta_archivo, filename="Reporte mov. recepcion.xls", db=db)
        assert not df.empty
        assert df.attrs.get("es_granular") is True
        assert len(df) == 33, f"Esperados 33 registros, encontrados {len(df)}"
        assert int(df["tallos"].sum()) == 19784, f"Esperados 19784 tallos, obtenidos {int(df['tallos'].sum())}"
        assert set(df["bloque"].unique()) == {"01", "05"}, f"Bloques inesperados: {set(df['bloque'].unique())}"
        assert all(df["cama_valida_maestro"] == 1), f"Alertas maestro inesperadas: {df.attrs.get('alertas_maestro')}"

        res = guardar_recepcion_diaria_sqlite(df, filename="Reporte mov. recepcion.xls", db=db)
        assert res["status"] == "success"
        assert res["es_granular"] is True
        assert res["registros_procesados"] == 33
        assert res["tallos_totales"] == 19784

        cnt_db, sum_db = db.execute(
            text("SELECT COUNT(*), COALESCE(SUM(tallos), 0) FROM recepcion_diaria_cama WHERE fecha = :f"),
            {"f": fecha_obj},
        ).fetchone()
        assert cnt_db == 33 and sum_db == 19784
        print("test_01_parseo_e_ingesta_real_reporte_mov PASSED (33 reg, 19,784 tallos)")
    finally:
        if es_sintetico:
            db.execute(text("DELETE FROM recepcion_diaria_cama WHERE fecha = :f"), {"f": fecha_obj})
            db.execute(text("DELETE FROM recepcion_diaria_poscosecha WHERE fecha = :f"), {"f": fecha_obj})
            db.commit()
        db.close()


def test_02_idempotencia_doble_ingesta_y_variantes_formato(ruta_mov_recepcion):
    ruta_archivo, fecha_obj, es_sintetico = ruta_mov_recepcion
    db = SessionLocal()
    try:
        df1 = parsear_reporte_recepcion_xls(ruta_archivo, filename="Reporte mov. recepcion.xls", db=db)
        guardar_recepcion_diaria_sqlite(df1, filename="Reporte mov. recepcion.xls", db=db)

        # Segunda ingesta simulando variantes de formato ('1' vs '01', '063B' vs '063 B')
        df2 = df1.copy()
        df2["bloque"] = df2["bloque"].apply(lambda x: str(int(x)))
        df2["cama_id"] = df2["cama_id"].apply(lambda x: x.replace(" ", "").lower())
        assert all(_normalizar_bloque_recep(b) in {"01", "05"} for b in df2["bloque"])
        assert _normalizar_cama_id_recep("063b") == "063 B"

        res2 = guardar_recepcion_diaria_sqlite(df2, filename="Reporte mov. recepcion_reingesta.xls", db=db)
        assert res2["status"] == "success"

        cnt_db, sum_db = db.execute(
            text("SELECT COUNT(*), COALESCE(SUM(tallos), 0) FROM recepcion_diaria_cama WHERE fecha = :f"),
            {"f": fecha_obj},
        ).fetchone()
        assert cnt_db == 33, f"Duplicados detectados: {cnt_db}"
        assert sum_db == 19784, f"Suma alterada tras re-ingesta: {sum_db}"

        sum_cons = db.execute(
            text("SELECT COALESCE(SUM(tallos), 0) FROM recepcion_diaria_poscosecha WHERE fecha = :f"),
            {"f": fecha_obj},
        ).scalar()
        assert sum_cons == 19784, f"Consolidado alterado tras re-ingesta: {sum_cons}"
        print("test_02_idempotencia_doble_ingesta_y_variantes_formato PASSED (0 duplicados, 19,784 tallos)")
    finally:
        if es_sintetico:
            db.execute(text("DELETE FROM recepcion_diaria_cama WHERE fecha = :f"), {"f": fecha_obj})
            db.execute(text("DELETE FROM recepcion_diaria_poscosecha WHERE fecha = :f"), {"f": fecha_obj})
            db.commit()
        db.close()


def test_03_preagregacion_intra_archivo():
    db = SessionLocal()
    fecha_test = "2099-01-15"
    try:
        df_dup = pd.DataFrame([
            {
                "fecha": fecha_test, "semana_iso": "S209903", "dia_semana": 3,
                "bloque": "1", "cama_id": "063B", "variedad": "Rio",
                "tallos": 250, "cama_valida_maestro": 1, "fuente_archivo": "test_dup.xls"
            },
            {
                "fecha": fecha_test, "semana_iso": "S209903", "dia_semana": 3,
                "bloque": "01", "cama_id": "063 B", "variedad": "Rio",
                "tallos": 150, "cama_valida_maestro": 1, "fuente_archivo": "test_dup.xls"
            },
        ])
        res = guardar_recepcion_diaria_sqlite(df_dup, filename="test_dup.xls", db=db)
        assert res["registros_procesados"] == 1
        assert res["tallos_totales"] == 400
        val = db.execute(
            text("SELECT tallos FROM recepcion_diaria_cama WHERE fecha = :f AND bloque = '01' AND cama_id = '063 B' AND variedad = 'Rio'"),
            {"f": fecha_test}
        ).scalar()
        assert val == 400
        print("test_03_preagregacion_intra_archivo PASSED (250 + 150 = 400)")
    finally:
        db.execute(text("DELETE FROM recepcion_diaria_cama WHERE fecha = :f"), {"f": fecha_test})
        db.execute(text("DELETE FROM recepcion_diaria_poscosecha WHERE fecha = :f"), {"f": fecha_test})
        db.commit()
        db.close()


def test_04_recalculo_sin_doble_conteo_sobre_consolidado_previo():
    db = SessionLocal()
    fecha_test = "2099-01-16"
    try:
        # 1. Insertar registro consolidado legado sin cama para Rio en fecha_test (999 tallos)
        db.execute(
            text("""
            INSERT INTO recepcion_diaria_poscosecha
            (fecha, semana_iso, dia_semana, bloque, variedad, tallos, fuente_archivo)
            VALUES (:f, 'S209903', 4, '01', 'Rio', 999, 'legacy_consolidado.xls')
            """),
            {"f": fecha_test}
        )
        db.commit()

        # 2. Montar datos granulares para Rio en fecha_test (300 + 200 = 500 tallos)
        df_gran = pd.DataFrame([
            {
                "fecha": fecha_test, "semana_iso": "S209903", "dia_semana": 4,
                "bloque": "01", "cama_id": "063 B", "variedad": "Rio",
                "tallos": 300, "cama_valida_maestro": 1, "fuente_archivo": "granular.xls"
            },
            {
                "fecha": fecha_test, "semana_iso": "S209903", "dia_semana": 4,
                "bloque": "01", "cama_id": "064 B", "variedad": "Rio",
                "tallos": 200, "cama_valida_maestro": 1, "fuente_archivo": "granular.xls"
            },
        ])
        guardar_recepcion_diaria_sqlite(df_gran, filename="granular.xls", db=db)

        tot_cons = db.execute(
            text("SELECT COALESCE(SUM(tallos), 0) FROM recepcion_diaria_poscosecha WHERE fecha = :f AND variedad = 'Rio'"),
            {"f": fecha_test}
        ).scalar()
        assert tot_cons == 500, f"Doble conteo detectado: esperado 500, obtenido {tot_cons}"
        print("test_04_recalculo_sin_doble_conteo_sobre_consolidado_previo PASSED (999 legado reemplazado por 500 granular)")
    finally:
        db.execute(text("DELETE FROM recepcion_diaria_cama WHERE fecha = :f"), {"f": fecha_test})
        db.execute(text("DELETE FROM recepcion_diaria_poscosecha WHERE fecha = :f"), {"f": fecha_test})
        db.commit()
        db.close()


def test_05_candados_anti_sobreajuste_cohorte():
    db = SessionLocal()
    try:
        # Buscar un lote real en produccion con ubicacion y variedad
        from sqlalchemy.orm import joinedload
        lote = (
            db.query(Siembra)
            .options(joinedload(Siembra.variedad), joinedload(Siembra.ubicacion))
            .filter(Siembra.fecha_siembra.isnot(None))
            .first()
        )
        assert lote is not None and lote.ubicacion and lote.variedad
        b_norm = _normalizar_bloque_recep(lote.ubicacion.bloque)
        c_raw = str(lote.ubicacion.cama).replace(".0", "").strip()
        cid = f"{int(c_raw):03d} {str(lote.ubicacion.lado).strip().upper()}"
        v_nom = lote.variedad.nombre

        dia_ini = int(lote.variedad.dia_inicio or 70)
        ventana = max(1, min(91, int(lote.variedad.dias_ciclo or 88)) - dia_ini)
        from datetime import timedelta
        f_temprana = (lote.fecha_siembra + timedelta(days=dia_ini + int(ventana * 0.20))).strftime("%Y-%m-%d")
        f_madura = (lote.fecha_siembra + timedelta(days=dia_ini + int(ventana * 0.65))).strftime("%Y-%m-%d")

        res_temp = calibrar_cohorte_camas_granulares(
            db,
            registros_cohorte=[{
                "bloque": b_norm, "cama_id": cid, "variedad": v_nom,
                "f_min": f_temprana, "f_max": f_temprana, "tot_tallos": 500
            }]
        )
        assert res_temp["abiertos_bloqueados_40pct"] == 1
        assert res_temp["detalle"][0]["factor_ajuste"] == 1.0
        assert res_temp["detalle"][0]["regla"] == "BLOQUEADO_MENOR_40PCT"

        res_mad = calibrar_cohorte_camas_granulares(
            db,
            registros_cohorte=[{
                "bloque": b_norm, "cama_id": cid, "variedad": v_nom,
                "f_min": f_temprana, "f_max": f_madura, "tot_tallos": 999999
            }]
        )
        assert res_mad["abiertos_ajustados_10pct"] == 1
        assert 0.90 <= res_mad["detalle"][0]["factor_ajuste"] <= 1.10
        assert res_mad["detalle"][0]["regla"] == "AJUSTE_SUAVIZADO_10PCT"
        print("test_05_candados_anti_sobreajuste_cohorte PASSED (0% < 40%, tope +-10% >= 40%)")
    finally:
        db.close()


if __name__ == "__main__":
    test_01_parseo_e_ingesta_real_reporte_mov()
    test_02_idempotencia_doble_ingesta_y_variantes_formato()
    test_03_preagregacion_intra_archivo()
    test_04_recalculo_sin_doble_conteo_sobre_consolidado_previo()
    test_05_candados_anti_sobreajuste_cohorte()
    # Test 06: Reconstruccion de ciclos cerrados sobre historial de 20 meses
    db_r = SessionLocal()
    try:
        rec = reconstruir_ciclos_cerrados_desde_recepcion(db_r)
        assert rec["ciclos_cerrados"] > 5000, f"Se esperaban >5000 ciclos cerrados, hay {rec['ciclos_cerrados']}"
        print(f"test_06_reconstruccion_ciclos_cerrados_20m PASSED ({rec['ciclos_cerrados']} ciclos cerrados)")
    finally:
        db_r.close()
    print("TODOS LOS TESTS DE INGESTA GRANULAR Y CALIBRACIÓN COHORTE PASARON CON ÉXITO.")
