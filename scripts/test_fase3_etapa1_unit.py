# -*- coding: utf-8 -*-
import sys
import os
sys.path.insert(0, os.path.abspath('.'))

import io
import pandas as pd
from app.core.database import SessionLocal
from app.services.recepcion_diaria_service import (
    parsear_reporte_recepcion_xls,
    guardar_recepcion_diaria_sqlite,
    recalcular_perfil_biologico_m09,
    obtener_perfil_biologico_corte,
    obtener_metricas_recepcion_diaria,
    registrar_snapshot_per4
)
from app.services.mva_service import generar_forecast_3_tramos

def run_tests():
    db = SessionLocal()
    print("--- 1. Test Ingesta Sintética .xls / Excel ---")
    
    # Crear un DataFrame sintético que replica la estructura del reporte de poscosecha:
    # Fila 0, 1, 2: Metadatos/títulos
    # Fila 3: Encabezados: [None, 'Bloque', 'Variedad', '2026/11/02', '2026/11/03', '2026/11/04', '2026/11/05', '2026/11/06', '2026/11/07']
    # Filas 4+: Datos con forward-fill de bloque, variedades y tallos
    fechas = ['2026/11/02', '2026/11/03', '2026/11/04', '2026/11/05', '2026/11/06', '2026/11/07']
    
    data_matrix = [
        ['Empresa: Flores de Chía', '', '', '', '', '', '', '', ''],
        ['Reporte Diario Poscosecha', '', '', '', '', '', '', '', ''],
        ['Finca: CH', '', '', '', '', '', '', '', ''],
        ['#', 'Bloque', 'Variedad'] + fechas,
        ['', '01', 'Celebrate', 1500, 1600, 1700, 1750, 1650, 1100],
        ['', '', 'Botani', 2000, 2100, 2200, 2150, 2050, 1400],
        ['', '02', 'Alma', 1800, 1900, 1950, 1900, 1850, 1200],
        ['', '', 'Total Bloque 02', 1800, 1900, 1950, 1900, 1850, 1200],
        ['', '', 'Grand Total', 5300, 5600, 5850, 5800, 5550, 3700]
    ]
    
    df_raw = pd.DataFrame(data_matrix)
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine='openpyxl') as writer:
        df_raw.to_excel(writer, header=False, index=False)
    file_bytes = buf.getvalue()
    
    # Probar parser
    df_parsed = parsear_reporte_recepcion_xls(file_bytes, filename="test_poscosecha_s45.xlsx", db=db)
    print("Filas parseadas:", len(df_parsed))
    print(df_parsed.head(4))
    assert len(df_parsed) == 3 * 6, f"Esperado 18 registros (3 variedades x 6 días), obtenido {len(df_parsed)}"
    assert set(df_parsed['variedad'].unique()) == {'Celebrate', 'Botani', 'Alma'}
    assert 'Total Bloque 02' not in df_parsed['variedad'].values
    assert 'Grand Total' not in df_parsed['variedad'].values
    print("Parser OK!")

    print("\n--- 2. Test Guardado Idempotente (UPSERT) ---")
    res_save1 = guardar_recepcion_diaria_sqlite(df_parsed, filename="test_poscosecha_s45.xlsx", db=db)
    print("Guardado 1:", res_save1)
    
    # Re-guardar el mismo archivo para verificar 0 duplicados
    res_save2 = guardar_recepcion_diaria_sqlite(df_parsed, filename="test_poscosecha_s45.xlsx", db=db)
    print("Guardado 2 (Duplicado):", res_save2)
    
    metricas = obtener_metricas_recepcion_diaria(db)
    print("Métricas en SQLite:", metricas)
    assert metricas['total_registros'] == 18, f"Se esperaban 18 registros únicos, encontrados {metricas['total_registros']}"
    print("Idempotencia UPSERT verificada exitosamente!")

    print("\n--- 3. Test Perfil Biológico M09 ---")
    perfiles = obtener_perfil_biologico_corte(db)
    print("Perfiles activos:", perfiles)
    norm_pesos = perfiles.get('NORMAL_6D', {})
    sum_norm = sum(norm_pesos.values())
    print(f"Suma pesos NORMAL_6D: {sum_norm:.2f}%")
    assert abs(sum_norm - 100.0) < 0.05, f"La suma debe ser 100%, dio {sum_norm}"
    print("Perfil Biológico OK!")

    print("\n--- 4. Test Snapshot Automático PER4 ---")
    df_fc = generar_forecast_3_tramos(db, horizonte_semanas=14)
    res_snap = registrar_snapshot_per4("S202647", df_fc, db=db)
    print("Resultado Snapshot:", res_snap)
    assert res_snap['status'] == 'success'
    assert res_snap['semana_objetivo'] == 'S202651'
    
    # Re-guardar snapshot para verificar idempotencia
    res_snap2 = registrar_snapshot_per4("S202647", df_fc, db=db)
    assert res_snap2['status'] == 'success'
    print("Snapshot PER4 verificado exitosamente!")

    db.close()
    print("\nTODOS LOS TESTS UNITARIOS PASARON 100% OK!")

if __name__ == "__main__":
    run_tests()
