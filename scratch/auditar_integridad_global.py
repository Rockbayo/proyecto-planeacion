import sqlite3

conn = sqlite3.connect('data/planeacion.db')
c = conn.cursor()

c.execute("SELECT * FROM siembras_activas WHERE UPPER(TRIM(variedad)) = 'DESCONOCIDA';")
rows = c.fetchall()
print(f"Total rows with DESCONOCIDA in siembras_activas: {len(rows)}")
for r in rows:
    print(r)

conn.close()
