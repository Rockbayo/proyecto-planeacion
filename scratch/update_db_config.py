# 1. Update app/core/database.py
with open('app/core/database.py', 'r', encoding='utf-8') as f:
    db_code = f.read()

new_db_code = '''from sqlalchemy import create_engine, event
from sqlalchemy.orm import declarative_base, sessionmaker

# Configuración de la Base de Datos Local SQLite Unificada
# check_same_thread=False y timeout=30 garantizan concurrencia fluida sin bloqueos en Streamlit
SQLALCHEMY_DATABASE_URL = "sqlite:///./data/planeacion.db"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={
        "check_same_thread": False,
        "timeout": 30
    }
)

@event.listens_for(engine, "connect")
def set_sqlite_pragma(dbapi_connection, connection_record):
    """Habilita modo WAL (Write-Ahead Logging) y optimiza tiempos de respuesta en SQLite."""
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA synchronous=NORMAL")
    cursor.execute("PRAGMA busy_timeout=30000")
    cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
'''

with open('app/core/database.py', 'w', encoding='utf-8') as f:
    f.write(new_db_code)
print("app/core/database.py updated!")

# 2. Update app/services/ocupacion_service.py to ensure db.close() in finally
with open('app/services/ocupacion_service.py', 'r', encoding='utf-8') as f:
    oc_code = f.read()

old_oc1 = '''            close_db = False
            if db is None:
                from app.core.database import SessionLocal
                db = SessionLocal()
                close_db = True
            df_sem, _ = calcular_ocupacion_semanal_52w(db)
            if close_db:
                db.close()'''

new_oc1 = '''            close_db = False
            if db is None:
                from app.core.database import SessionLocal
                db = SessionLocal()
                close_db = True
            try:
                df_sem, _ = calcular_ocupacion_semanal_52w(db)
            finally:
                if close_db and db:
                    db.close()'''

assert old_oc1 in oc_code, "old_oc1 not found"
oc_code = oc_code.replace(old_oc1, new_oc1, 1)

old_oc2 = '''    if db is None:
        from app.core.database import SessionLocal
        local_db = SessionLocal()
        close_on_exit = True
    else:
        local_db = db
        close_on_exit = False

    try:
        inicializar_o_cargar_capacidad(local_db)
        bloques = local_db.query(CapacidadBloque).filter(CapacidadBloque.es_comercial == True).order_by(CapacidadBloque.bloque).all()'''

# Let's inspect how the function ends
target_func_end = '''        info["STD_5200"] = {
            "bloque": "STD_5200",
            "nombre": "Estándar Fijo Anterior (5,200)",
            "camas": tot_camas,
            "area_total_m2": round(tot_area, 2),
            "m2_cama": 56.71,
            "densidad_pl_m2": densidad_pl_m2,
            "plantas_cama": round(5200 / (1.0 + (pct_buffer / 100.0))),
            "pct_buffer": pct_buffer,
            "esquejes_cama": 5200,
            "dif_vs_5200": 0
        }

        return info'''

replacement_func_end = '''        info["STD_5200"] = {
            "bloque": "STD_5200",
            "nombre": "Estándar Fijo Anterior (5,200)",
            "camas": tot_camas,
            "area_total_m2": round(tot_area, 2),
            "m2_cama": 56.71,
            "densidad_pl_m2": densidad_pl_m2,
            "plantas_cama": round(5200 / (1.0 + (pct_buffer / 100.0))),
            "pct_buffer": pct_buffer,
            "esquejes_cama": 5200,
            "dif_vs_5200": 0
        }

        return info
    finally:
        if close_on_exit and local_db:
            local_db.close()'''

assert target_func_end in oc_code, "target_func_end not found"
oc_code = oc_code.replace(target_func_end, replacement_func_end, 1)

with open('app/services/ocupacion_service.py', 'w', encoding='utf-8') as f:
    f.write(oc_code)
print("app/services/ocupacion_service.py updated!")

# 3. Update app/ui/main_ui.py to ensure session closure at script termination
with open('app/ui/main_ui.py', 'r', encoding='utf-8') as f:
    main_code = f.read()

# Replace db = next(get_db()) with clean session
old_main_db = '''def get_db():

    db = SessionLocal()

    try:

        yield db

    finally:

        db.close()



db = next(get_db())'''

new_main_db = '''# Obtener sesión limpia para el render del script
db = SessionLocal()'''

if old_main_db in main_code:
    main_code = main_code.replace(old_main_db, new_main_db, 1)
else:
    print("Notice: old_main_db variation found")

# At the end of main_ui.py, close db
if "db.close()" not in main_code[-200:]:
    main_code = main_code.rstrip() + "\n\n# Asegurar cierre limpio de sesión al finalizar cada ciclo de render\ntry:\n    db.close()\nexcept Exception:\n    pass\n"

with open('app/ui/main_ui.py', 'w', encoding='utf-8') as f:
    f.write(main_code)
print("app/ui/main_ui.py updated!")

