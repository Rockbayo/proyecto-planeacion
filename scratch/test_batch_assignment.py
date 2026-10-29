import pandas as pd

def test_batch_logic():
    # Mock camas disponibles
    camas_disp = [
        {'Concat': '03A025', 'Bloque': '03', 'Lado': 'A', 'Cama': '025', 'Lineas_Cortina': 22.78, 'Capacidad_Cortinas': 9.0, 'Saldo_Cortinas': 9.0, 'Estado': 'Libre', 'cod_cama': '03-025-A'},
        {'Concat': '03A026', 'Bloque': '03', 'Lado': 'A', 'Cama': '026', 'Lineas_Cortina': 22.67, 'Capacidad_Cortinas': 9.0, 'Saldo_Cortinas': 9.0, 'Estado': 'Libre', 'cod_cama': '03-026-A'},
        {'Concat': '03A027', 'Bloque': '03', 'Lado': 'A', 'Cama': '027', 'Lineas_Cortina': 22.89, 'Capacidad_Cortinas': 9.0, 'Saldo_Cortinas': 9.0, 'Estado': 'Libre', 'cod_cama': '03-027-A'},
    ]
    
    # Asignacion en lote con 24 pl/linea
    filas_nuevas = []
    tot_pl = 0
    for c in camas_disp:
        cort = c['Saldo_Cortinas']
        lin_cort = c['Lineas_Cortina']
        pl_calc = int(lin_cort * cort * 24)
        tot_pl += pl_calc
        filas_nuevas.append({
            'Bloque': c['Bloque'], 'Lado': c['Lado'], 'Cama': c['Cama'],
            'Flor': 'Cushion', 'Variedad': 'Skylie', 'Fecha_Siembra': '2026-10-29',
            'Cama_Completa': 'Si', 'Plantas_Linea': 24, 'Cortinas': cort,
            'Lineas_Cortina': lin_cort, 'Plantas': pl_calc, 'Observaciones': 'Siembra en lote'
        })
        
    df_lote = pd.DataFrame(filas_nuevas)
    print(df_lote[['Bloque', 'Lado', 'Cama', 'Cortinas', 'Lineas_Cortina', 'Plantas']])
    print(f"Total lote: {tot_pl} plantas en {len(df_lote)} camas")
    assert len(df_lote) == 3
    assert tot_pl == (int(22.78 * 9 * 24) + int(22.67 * 9 * 24) + int(22.89 * 9 * 24))
    print("Batch test passed!")

if __name__ == "__main__":
    test_batch_logic()

