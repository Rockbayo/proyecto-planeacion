import openpyxl

wb = openpyxl.load_workbook("Siembras_RPA_2.0.xlsm", data_only=True)
ws = wb['Informacion_Camas']
b03_camas = []
for r in range(2, ws.max_row + 1):
    c1 = str(ws.cell(r, 1).value or '')
    if c1.startswith('03'):
        b03_camas.append({
            'concat': c1,
            'cama': ws.cell(r, 6).value,
            'area': ws.cell(r, 7).value,
            'cortinas': ws.cell(r, 8).value,
            'lineas': ws.cell(r, 9).value,
            'lin_cort': ws.cell(r, 10).value
        })

print(f"Total camas en Bloque 03: {len(b03_camas)}")
import pandas as pd
df_b03 = pd.DataFrame(b03_camas)
print(df_b03.head(30))
print("\nStats lineas Bloque 03:")
print(df_b03[df_b03['lineas'].notnull()]['lineas'].describe())

