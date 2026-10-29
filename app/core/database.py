from sqlalchemy import create_engine, event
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
