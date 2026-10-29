import openpyxl
import pandas as pd

def inspect_files():
    print("=== INSPECTING Siembra Actual (16).xlsx ===")
    try:
        wb = openpyxl.load_workbook("Siembra Actual (16).xlsx", data_only=False)
        print("Sheets in Siembra Actual:", wb.sheetnames)
        ws = wb.active
        for r in range(1, 10):
            row_vals = [ws.cell(r, c).value for c in range(1, 20)]
            if any(row_vals):
                print(f"Row {r}: {row_vals}")
    except Exception as e:
        print("Error reading Siembra Actual:", e)

    print("\n=== INSPECTING Siembras_RPA_2.0.xlsm ===")
    try:
        wb_rpa = openpyxl.load_workbook("Siembras_RPA_2.0.xlsm", data_only=False)
        print("Sheets in Siembras_RPA_2.0:", wb_rpa.sheetnames)
        ws_rpa = wb_rpa.active
        for r in range(1, 15):
            row_vals = [ws_rpa.cell(r, c).value for c in range(1, 25)]
            if any(row_vals):
                print(f"Row {r}: {row_vals}")
    except Exception as e:
        print("Error reading Siembras_RPA_2.0:", e)

    print("\n=== INSPECTING data/informacion_camas.csv ===")
    try:
        df_cam = pd.read_csv("data/informacion_camas.csv")
        print(df_cam.head(5))
        print("Columns:", df_cam.columns.tolist())
    except Exception as e:
        print("Error reading informacion_camas.csv:", e)

if __name__ == "__main__":
    inspect_files()

