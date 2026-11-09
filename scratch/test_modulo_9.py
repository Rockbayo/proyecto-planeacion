import os
import sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from app.core.database import SessionLocal
from app.services.calibracion_service import (
    inicializar_o_cargar_datalake,
    cargar_parametros_calibrados,
    generar_grilla_calibracion
)

print("=== INICIANDO PRUEBAS DE MÓDULO 9 ===")
db = SessionLocal()
try:
    print("\n--- Test 1: Data Lake desde SQLite ---")
    df_dl = inicializar_o_cargar_datalake(db)
    print(f"Total registros cargados: {len(df_dl):,}")
    print(f"Columnas: {list(df_dl.columns)}")
    assert len(df_dl) > 0, "Data Lake no puede estar vacío"
    assert "Real_Recepcionado" in df_dl.columns
    assert "Estimado_Proyectado" in df_dl.columns
    print("Test 1: PASÓ (Data Lake relacional cargado correctamente)")

    print("\n--- Test 2: Cargar Parámetros Calibrados ---")
    params = cargar_parametros_calibrados()
    print(f"Parámetros detectados: {params.get('fecha_calibracion', 'Ninguno')}")
    print("Test 2: PASÓ")

    print("\n--- Test 3: Generación de Grilla ---")
    alphas, ciclos = generar_grilla_calibracion(2000)
    total_combinaciones = len(alphas) * len(ciclos) * 4
    print(f"Alphas: {len(alphas)}, Ciclos: {len(ciclos)} -> {total_combinaciones} combinaciones (4 flores)")
    assert total_combinaciones == 2000
    print("Test 3: PASÓ")

    print("\n=== TODAS LAS PRUEBAS DE SERVICIO DEL MÓDULO 9 PASARON ===")
finally:
    db.close()
