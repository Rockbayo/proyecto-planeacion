import openpyxl
import pandas as pd
from app.core.database import SessionLocal
from app.models.models import CamaFisica

def inspect_03B017():
    wb = openpyxl.load_workbook("Siembras_RPA_2.0.xlsm", data_only=True)
    ws = wb['Informacion_Camas']
    for r in range(2, ws.max_row + 1):
        c1 = ws.cell(r, 1).value
        if c1 in ['03B017', '03B018', '03A017', '03A018', '03A021']:
            print("Siembras_RPA_2.0 Informacion_Camas row:", [ws.cell(r, c).value for c in range(1, 12)])

    df = pd.read_csv("data/informacion_camas.csv")
    print("\ndata/informacion_camas.csv:")
    print(df[df['Concat'].isin(['03B017', '03B018', '03A017', '03A018', '03A021'])])

    db = SessionLocal()
    for concat in ['03B017', '03B018']:
        cf = db.query(CamaFisica).filter(CamaFisica.concat == concat).first()
        if cf:
            print(f"\nSQLite CamaFisica {concat}: Cortinas={cf.cortinas}, Lineas={cf.lineas}, Lineas_Cortina={cf.lineas_cortina}")
    db.close()

if __name__ == "__main__":
    inspect_03B017()

