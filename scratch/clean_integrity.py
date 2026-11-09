import sqlite3

conn = sqlite3.connect('data/planeacion.db')
c = conn.cursor()

print("==================================================")
print("     AUDITORÍA GENERAL DE INTEGRIDAD REFERENCIAL   ")
print("==================================================")

c.execute("SELECT id, UPPER(TRIM(nombre)) FROM variedades;")
rows = c.fetchall()
var_ids = set(r[0] for r in rows)
var_names = set(r[1] for r in rows if r[1])
print(f"Catálogo de Variedades: {len(var_ids)} registros válidos únicos.")

tables_to_check = [
    ("siembras", "variedad_id", "id"),
    ("siembras_activas", "variedad", "name"),
    ("historico_curvas", "variedad_id", "id"),
    ("historico_curvas", "variedad_nombre", "name"),
    ("datalake_ejecuciones", "variedad", "name"),
    ("plan_aprobado_detallado", "variedad", "name"),
    ("pedidos_consolidados", "variedad", "name")
]

all_clean = True
for t, col, match_type in tables_to_check:
    try:
        if match_type == "id":
            c.execute(f"SELECT DISTINCT {col} FROM {t} WHERE {col} IS NOT NULL;")
            ids = set(r[0] for r in c.fetchall())
            missing = ids - var_ids
            status = "✅ INTEGRIDAD 100%" if len(missing) == 0 else f"❌ {len(missing)} HUÉRFANOS"
            print(f"• Tabla '{t}.{col}' (FK ID): {len(ids)} entidades -> {status}")
            if missing:
                all_clean = False
                print(f"    Huérfanos: {list(missing)[:5]}")
        else:
            c.execute(f"SELECT DISTINCT UPPER(TRIM({col})) FROM {t} WHERE {col} IS NOT NULL;")
            names = set(r[0] for r in c.fetchall() if r[0])
            missing = names - var_names
            status = "✅ INTEGRIDAD 100%" if len(missing) == 0 else f"❌ {len(missing)} HUÉRFANOS"
            print(f"• Tabla '{t}.{col}' (Nombre): {len(names)} variedades -> {status}")
            if missing:
                all_clean = False
                print(f"    Huérfanos: {list(missing)[:5]}")
    except Exception as e:
        print(f"• Tabla '{t}.{col}': Error {e}")

print("==================================================")
if all_clean:
    print(">>> RESULTADO: INTEGRIDAD REFERENCIAL AL 100% EN TODA LA PLATAFORMA <<<")
else:
    print(">>> ALERTA: SE DETECTARON DISCREPANCIAS <<<")
print("==================================================")
conn.close()
