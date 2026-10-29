import openpyxl
import pandas as pd
from app.core.database import SessionLocal
from app.models.models import CamaFisica

def compare_camas():
    # 1. Leer Informacion_Camas de Siembras_RPA_2.0.xlsm
    wb = openpyxl.load_workbook("Siembras_RPA_2.0.xlsm", data_only=True)
    ws = wb['Informacion_Camas']
    rpa_camas = {}
    for r in range(2, ws.max_row + 1):
        concat = ws.cell(r, 1).value
        if concat:
            cortinas = ws.cell(r, 8).value
            lineas = ws.cell(r, 9).value
            lin_cort = ws.cell(r, 10).value
            rpa_camas[str(concat).strip()] = {
                'cortinas': cortinas,
                'lineas': lineas,
                'lin_cort': lin_cort
            }

    print(f"Total camas en Siembras_RPA_2.0: {len(rpa_camas)}")
    
    # Cuántas tienen lineas > 0
    con_lineas = [k for k, v in rpa_camas.items() if v['lineas'] is not None and v['lineas'] > 0]
    print(f"Camas con líneas medidas en Siembras_RPA_2.0: {len(con_lineas)} de {len(rpa_camas)}")

    # 2. Leer data/informacion_camas.csv
    df_csv = pd.read_csv("data/informacion_camas.csv")
    print(f"Total camas en data/informacion_camas.csv: {len(df_csv)}")
    csv_con_lineas = df_csv[df_csv['Lineas'].notnull() & (df_csv['Lineas'] > 0)]
    print(f"Camas con líneas en CSV: {len(csv_con_lineas)}")

    # 3. Leer SQLite
    db = SessionLocal()
    camas_sql = db.query(CamaFisica).all()
    sql_con_lineas = [c for c in camas_sql if c.lineas and c.lineas > 0]
    print(f"Camas en SQLite con líneas: {len(sql_con_lineas)} de {len(camas_sql)}")

    # Ver qué camas tienen datos en RPA
    print("\nEjemplos con datos en Siembras_RPA_2.0:")
    for k in con_lineas[:10]:
        print(k, rpa_camas[k])

    db.close()

if __name__ == "__main__":
    compare_camas()

