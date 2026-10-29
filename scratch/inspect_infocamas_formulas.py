import openpyxl

wb = openpyxl.load_workbook("Siembras_RPA_2.0.xlsm", data_only=False)
ws_info = wb['Informacion_Camas']

print("Formulas in Informacion_Camas column 10 (Lineas/cortina):")
for r in range(2, 20):
    c1 = ws_info.cell(r, 1).value
    c8 = ws_info.cell(r, 8).value # Cortinas
    c9 = ws_info.cell(r, 9).value # Lineas
    c10 = ws_info.cell(r, 10).value # Formula Lineas/cortina
    if r < 10 or c9:
        print(f"Row {r} | Concat: {c1} | Cortinas: {c8} | Lineas: {c9} | Formula: {c10}")

wb_val = openpyxl.load_workbook("Siembras_RPA_2.0.xlsm", data_only=True)
ws_info_val = wb_val['Informacion_Camas']
print("\nValues in Informacion_Camas column 10:")
for r in [2, 3, 20, 21, 50, 100, 200, 300, 400, 500]:
    if r <= ws_info_val.max_row:
        c1 = ws_info_val.cell(r, 1).value
        c8 = ws_info_val.cell(r, 8).value
        c9 = ws_info_val.cell(r, 9).value
        c10 = ws_info_val.cell(r, 10).value
        print(f"Row {r} | Concat: {c1} | Cortinas: {c8} | Lineas: {c9} | Val: {c10}")

