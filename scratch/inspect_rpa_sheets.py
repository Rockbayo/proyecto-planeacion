import openpyxl

wb = openpyxl.load_workbook("Siembras_RPA_2.0.xlsm", data_only=False)
for sname in ['Siembras', 'Plantilla Siembras', 'Informacion_Camas', 'Datos_Base']:
    print(f"\n================ SHEET: {sname} ================")
    ws = wb[sname]
    for r in range(1, 15):
        row_vals = [ws.cell(r, c).value for c in range(1, 20)]
        if any(row_vals):
            print(f"Row {r}: {row_vals}")

wb_val = openpyxl.load_workbook("Siembras_RPA_2.0.xlsm", data_only=True)
for sname in ['Siembras', 'Plantilla Siembras']:
    print(f"\n================ VALUES SHEET: {sname} ================")
    ws = wb_val[sname]
    for r in range(1, 10):
        row_vals = [ws.cell(r, c).value for c in range(1, 20)]
        if any(row_vals):
            print(f"Row {r}: {row_vals}")

