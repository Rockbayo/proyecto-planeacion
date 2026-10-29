import pandas as pd
from app.core.database import SessionLocal
from app.services.siembra_service import (
    generar_plano_siembra_semanal,
    obtener_variedades_programa_semanal,
    calcular_disponibilidad_camas_con_saldos,
    actualizar_geometria_cama_en_db
)

def run_tests():
    db = SessionLocal()
    print("1. Probando obtención de variedades del plano semanal (enraizamiento)...")
    res = generar_plano_siembra_semanal(db, '202640')
    vars_prog = obtener_variedades_programa_semanal(res)
    assert len(vars_prog) > 0, "Debe haber variedades programadas"
    var_1 = vars_prog[0]
    print(f"   -> Variedad 1: {var_1['variedad']} | Flor: {var_1['flor']} | Meta: {var_1['plantas_programadas']:,d} pl.")

    print("\n2. Probando disponibilidad de camas y asignación parcial...")
    df_camas_mock = pd.DataFrame([
        {'Concat': '03A101', 'b_str': '03', 'l_str': 'A', 'c_str': '101', 'Cortinas': 10.0, 'Lineas_Cortina': 21.3},
        {'Concat': '03A102', 'b_str': '03', 'l_str': 'A', 'c_str': '102', 'Cortinas': 10.0, 'Lineas_Cortina': 21.3}
    ])
    
    # Simular siembra parcial de 4 cortinas de la variedad 1 en 101-A
    df_ejec_1 = pd.DataFrame([{
        'Bloque': '03', 'Lado': 'A', 'Cama': '101', 'Flor': var_1['flor'], 'Variedad': var_1['variedad'],
        'Fecha_Siembra': '2026-10-29', 'Cama_Completa': 'No', 'Plantas_Linea': 24, 'Cortinas': 4.0,
        'Lineas_Cortina': 21.3, 'Plantas': 2045, 'Observaciones': ''
    }])
    
    df_saldos, disponibles = calcular_disponibilidad_camas_con_saldos(df_camas_mock, {}, df_ejec_1)
    
    # 101-A debe seguir disponible pero como parcial con saldo 6.0
    cama_101 = next(c for c in disponibles if c['Concat'] == '03A101')
    assert cama_101['Estado'] == 'Parcial'
    assert cama_101['Saldo_Cortinas'] == 6.0
    print(f"   -> Cama 03A101 estado: {cama_101['Estado']}, Saldo: {cama_101['Saldo_Cortinas']} cortinas (Disponible para otra variedad)")

    print("\n3. Probando segunda siembra de otra variedad en la misma cama parcial...")
    var_2 = vars_prog[1] if len(vars_prog) > 1 else {'variedad': 'Variedad2', 'flor': 'Daisy'}
    df_ejec_2 = pd.concat([df_ejec_1, pd.DataFrame([{
        'Bloque': '03', 'Lado': 'A', 'Cama': '101', 'Flor': var_2['flor'], 'Variedad': var_2['variedad'],
        'Fecha_Siembra': '2026-10-29', 'Cama_Completa': 'No', 'Plantas_Linea': 20, 'Cortinas': 6.0,
        'Lineas_Cortina': 21.3, 'Plantas': 2556, 'Observaciones': ''
    }])], ignore_index=True)

    df_saldos_2, disponibles_2 = calcular_disponibilidad_camas_con_saldos(df_camas_mock, {}, df_ejec_2)
    disp_ids_2 = [c['Concat'] for c in disponibles_2]
    
    # 03A101 copó sus 10 cortinas -> debe estar BLOQUEADA (no disponible)
    assert '03A101' not in disp_ids_2, "Cama 03A101 debe estar bloqueada y fuera de disponibles"
    saldo_101_final = df_saldos_2.loc[df_saldos_2['Concat'] == '03A101', 'Saldo_Cortinas'].values[0]
    assert saldo_101_final == 0.0
    print(f"   -> Cama 03A101 completó sus 10 cortinas y quedó 100% BLOQUEADA (Saldo: {saldo_101_final}).")

    print("\n4. Probando calibración de cama en caliente en SQLite...")
    res_cal = actualizar_geometria_cama_en_db('03A101', 12.0, 22.5)
    assert res_cal['status'] == 'success'
    print(f"   -> Calibración exitosa: {res_cal['message']}")

    db.close()
    print("\nTODAS LAS PRUEBAS PASARON EXITOSAMENTE (100% OK)")

if __name__ == "__main__":
    run_tests()

