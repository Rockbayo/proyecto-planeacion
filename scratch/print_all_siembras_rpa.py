import openpyxl

wb = openpyxl.load_workbook("Siembras_RPA_2.0.xlsm", data_only=True)
ws = wb['Siembras']

rows = []
for r in range(2, ws.max_row + 1):
    c_concat = ws.cell(r, 1).value
    bloque = ws.cell(r, 2).value
    lado = ws.cell(r, 3).value
    cama = ws.cell(r, 4).value
    flor = ws.cell(r, 5).value
    var = ws.cell(r, 6).value
    plantas = ws.cell(r, 7).value
    f_siem = ws.cell(r, 8).value
    c_comp = ws.cell(r, 9).value
    pl_lin = ws.cell(r, 10).value
    cort = ws.cell(r, 11).value
    sem = ws.cell(r, 12).value
    if var and str(var).strip():
        rows.append({
            'row': r, 'concat': c_concat, 'bloque': bloque, 'lado': lado, 'cama': cama,
            'flor': flor, 'var': var, 'plantas': plantas, 'fecha': f_siem, 'completa': c_comp,
            'pl_lin': pl_lin, 'cortinas': cort, 'semana': sem
        })

print(f"Total filas con variedad en Siembras_RPA_2.0.xlsm: {len(rows)}")
for r in rows:
    print(r)

