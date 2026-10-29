import openpyxl

wb = openpyxl.load_workbook('Siembras_RPA_2.0.xlsm', data_only=True)
ws = wb['Informacion_Camas']
for b in ['01', '02', '03', '04', '05', '06']:
    vals = [ws.cell(r, 10).value for r in range(2, ws.max_row+1) if str(ws.cell(r, 1).value).startswith(b)]
    valid = []
    for x in vals:
        try:
            if x is not None and float(x) > 0:
                valid.append(float(x))
        except (ValueError, TypeError):
            pass
    print(f'Bloque {b}: {len(valid)} con lineas validas de {len(vals)} camas. Promedio: {sum(valid)/len(valid) if valid else 0:.2f}')

