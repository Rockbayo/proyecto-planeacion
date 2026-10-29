import pandas as pd

def calcular_saldos_camas_test():
    # Simular camas fisicas
    df_camas = pd.DataFrame([
        {'Concat': '03A101', 'b_str': '03', 'l_str': 'A', 'c_str': '101', 'Cortinas': 10.0, 'Lineas_Cortina': 21.3},
        {'Concat': '03A102', 'b_str': '03', 'l_str': 'A', 'c_str': '102', 'Cortinas': 10.0, 'Lineas_Cortina': 21.3},
        {'Concat': '03A103', 'b_str': '03', 'l_str': 'A', 'c_str': '103', 'Cortinas': 10.0, 'Lineas_Cortina': 21.3},
    ])
    
    dict_ocupadas_previas = {'03A103': {'variedad': 'Antigua'}}
    
    # Simular ejecucion en curso: cama 101 con 4 cortinas parciales
    df_ejecucion = pd.DataFrame([
        {
            'Bloque': '03', 'Lado': 'A', 'Cama': '101', 'Variedad': 'Alma',
            'Cama_Completa': 'No', 'Cortinas': 4.0, 'Plantas_Linea': 24, 'Plantas': 2045
        }
    ])
    
    # Calcular saldos
    saldos = []
    for _, c in df_camas.iterrows():
        concat = c['Concat']
        cap = float(c.get('Cortinas', 10.0))
        lin_cort = float(c.get('Lineas_Cortina', 21.3))
        
        ocupadas_prev = cap if concat in dict_ocupadas_previas else 0.0
        
        # En ejecucion
        sub_ej = df_ejecucion[
            (df_ejecucion['Bloque'].astype(str).str.zfill(2) == c['b_str']) &
            (df_ejecucion['Lado'].astype(str).str.upper() == c['l_str']) &
            (df_ejecucion['Cama'].apply(lambda x: f"{int(x):03d}" if str(x).isdigit() else str(x).zfill(3)) == c['c_str'])
        ]
        
        cort_ej = 0.0
        for _, r in sub_ej.iterrows():
            comp = str(r.get('Cama_Completa', 'Si')).strip().lower() == 'si'
            if comp:
                cort_ej = cap - ocupadas_prev
                break
            else:
                cort_ej += float(r.get('Cortinas', 0.0))
                
        tot_ocup = ocupadas_prev + cort_ej
        saldo = max(0.0, cap - tot_ocup)
        
        if saldo <= 0.001 or tot_ocup >= cap:
            est = 'Ocupada'
        elif tot_ocup > 0:
            est = 'Parcial'
        else:
            est = 'Libre'
            
        saldos.append({
            'concat': concat,
            'b_str': c['b_str'],
            'l_str': c['l_str'],
            'c_str': c['c_str'],
            'capacidad': cap,
            'ocupadas': tot_ocup,
            'saldo': saldo,
            'estado': est,
            'lineas_cortina': lin_cort
        })
        
    df_res = pd.DataFrame(saldos)
    print(df_res)
    assert df_res.loc[df_res['concat'] == '03A101', 'estado'].values[0] == 'Parcial'
    assert df_res.loc[df_res['concat'] == '03A101', 'saldo'].values[0] == 6.0
    assert df_res.loc[df_res['concat'] == '03A102', 'estado'].values[0] == 'Libre'
    assert df_res.loc[df_res['concat'] == '03A102', 'saldo'].values[0] == 10.0
    assert df_res.loc[df_res['concat'] == '03A103', 'estado'].values[0] == 'Ocupada'
    assert df_res.loc[df_res['concat'] == '03A103', 'saldo'].values[0] == 0.0
    print("Test passed successfully!")

if __name__ == "__main__":
    calcular_saldos_camas_test()

