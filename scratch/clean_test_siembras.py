import pandas as pd
from app.core.database import SessionLocal
from app.models.models import EjecucionSiembraDetalle

def clean_test_data():
    # 1. Limpiar Ejecucion_Real_Siembra_Detalle.csv
    cols = [
        'Semana_Siembra', 'Fecha_Siembra', 'Bloque', 'Lado', 'Cama', 'Flor', 'Variedad',
        'Cama_Completa', 'Plantas_Linea', 'Cortinas', 'Lineas_Cortina', 'Plantas',
        'Observaciones', 'Fecha_Registro'
    ]
    df_empty = pd.DataFrame(columns=cols)
    df_empty.to_csv("Ejecucion_Real_Siembra_Detalle.csv", index=False, encoding='utf-8')
    print("Ejecucion_Real_Siembra_Detalle.csv limpiado exitosamente.")

    # 2. Limpiar tabla SQLite ejecucion_siembra_detalle
    db = SessionLocal()
    num_deleted = db.query(EjecucionSiembraDetalle).delete()
    db.commit()
    print(f"Se eliminaron {num_deleted} registros de prueba de la tabla 'ejecucion_siembra_detalle' en SQLite.")
    db.close()

if __name__ == "__main__":
    clean_test_data()

