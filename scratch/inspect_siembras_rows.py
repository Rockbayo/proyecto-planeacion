import openpyxl

wb = openpyxl.load_workbook("Siembras_RPA_2.0.xlsm", data_only=True)
ws = wb['Siembras']

print("Row | Concat | Bloque | Lado | Cama | Variedad | Plantas_Excel | Pl/Linea | Cortinas | Lin_Cort_Lookup | Formula_Calc")
ws_info = wb['Informacion_Camas']
info_camas = {}
for r in range(2, ws_info.max_row + 1):
    c_concat = ws_info.cell(r, 1).value
    if c_concat:
        lin_cort = ws_info.cell(r, 10).value
        cort = ws_info.cell(r, 8).value
        lines = ws_info.cell(r, 9).value
        info_camas[str(c_concat).strip()] = {
            'lin_cort': lin_cort,
            'cortinas': cort,
            'lines': lines
        }

for r in range(2, 30):
    concat = ws.cell(r, 1).value
    bloque = ws.cell(r, 2).value
    lado = ws.cell(r, 3).value
    cama = ws.cell(r, 4).value
    var = ws.cell(r, 6).value
    plantas_excel = ws.cell(r, 7).value
    pl_lin = ws.cell(r, 10).value
    cortinas = ws.cell(r, 11).value
    
    if var and str(var).strip():
        c_k = f"{str(bloque).zfill(2)}{str(lado).strip()}{str(cama).zfill(3)}"
        lin_cort_val = info_camas.get(c_k, {}).get('lin_cort', 0)
        formula_val = int(lin_cort_val * cortinas * pl_lin) if lin_cort_val else 'No info'
        print(f"{r} | {c_k} | {bloque} | {lado} | {cama} | {var} | Excel: {plantas_excel} | Pl/L: {pl_lin} | Cort: {cortinas} | Lin/Cort: {lin_cort_val} | Calc: {formula_val}")

