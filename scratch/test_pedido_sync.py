import sys
sys.path.insert(0, r"c:\Users\oscar.robayo\Proyecto_planeacion")
import sqlite3
from sqlalchemy.orm import sessionmaker
from sqlalchemy import create_engine
from app.services.database_sync_service import sincronizar_plan_aprobado_detallado, obtener_plan_aprobado_df

engine = create_engine('sqlite:///data/planeacion.db')
Session = sessionmaker(bind=engine)
db = Session()

# 1. Test sync plan detallado
res = sincronizar_plan_aprobado_detallado(db=db, forzar=True)
print('Sincronizacion plan_aprobado_detallado:', res)

# 2. Verify semana_recepcion in SQLite
conn = sqlite3.connect('data/planeacion.db')
c = conn.cursor()
c.execute("""
    SELECT semana_cosecha, semana_recepcion, semana_enraizamiento, semana_siembra 
    FROM plan_aprobado_detallado 
    WHERE semana_recepcion IS NOT NULL AND semana_recepcion != '' 
    LIMIT 5
""")
print('Muestra SQLite con semana_recepcion mapeada:')
for row in c.fetchall():
    print(' ', row)

# 3. Test direct SQLite query in pedido_ui logic
df_p = obtener_plan_aprobado_df(db=db)
print('Lectura directa SQLite Plan Aprobado:', len(df_p), 'filas.')
db.close()
