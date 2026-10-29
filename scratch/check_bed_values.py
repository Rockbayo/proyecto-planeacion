import pandas as pd
from app.core.database import SessionLocal
from app.models.models import CamaFisica

def check_03A021():
    db = SessionLocal()
    c = db.query(CamaFisica).filter(CamaFisica.concat == '03A021').first()
    print("SQLite CamaFisica 03A021:")
    print("Concat:", c.concat, "Bloque:", c.bloque, "Lado:", c.lado, "Cama:", c.cama)
    print("Cortinas:", c.cortinas, "Lineas:", c.lineas, "Lineas_Cortina:", c.lineas_cortina)

    df_csv = pd.read_csv("data/informacion_camas.csv")
    row_csv = df_csv[df_csv['Concat'] == '03A021']
    print("\nCSV row 03A021:")
    print(row_csv.to_dict(orient='records'))

    db.close()

if __name__ == "__main__":
    check_03A021()

