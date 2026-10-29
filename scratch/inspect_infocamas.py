import openpyxl

wb = openpyxl.load_workbook("Siembras_RPA_2.0.xlsm", data_only=True)
ws = wb['Informacion_Camas']
print("Headers in Informacion_Camas:")
headers = [ws.cell(1, c).value for c in range(1, 15)]
print(headers)

for r in range(2, 20):
    row_vals = [ws.cell(r, c).value for c in range(1, 15)]
    if any(row_vals):
        print(f"Row {r}: {row_vals}")

# Search for bed 04B095 and 03A021 and 03A026
found = {}
for r in range(2, ws.max_row + 1):
    c_val = ws.cell(r, 1).value
    if c_val in ['04B095', '03A021', '03A022', '03A026', '01A001', '03A101']:
        found[c_val] = [ws.cell(r, c).value for c in range(1, 15)]

print("\nSpecific beds found in Informacion_Camas:")
for k, v in found.items():
    print(k, ":", v)

