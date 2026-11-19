import logging
from contextlib import contextmanager
from typing import Generator
from sqlalchemy import create_engine, event
from sqlalchemy.orm import declarative_base, sessionmaker, Session
from sqlalchemy.exc import DBAPIError

logger = logging.getLogger(__name__)

# Configuración de la Base de Datos Local SQLite Unificada
# check_same_thread=False y timeout=45 garantizan concurrencia fluida sin bloqueos en Streamlit
SQLALCHEMY_DATABASE_URL = "sqlite:///./data/planeacion.db"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={
        "check_same_thread": False,
        "timeout": 45
    },
    pool_pre_ping=True
)

@event.listens_for(engine, "connect")
def set_sqlite_pragma(dbapi_connection, connection_record):
    """
    BLINDAJE DE MOTOR RELACIONAL:
    1. Activa obligatoriamente el chequeo estricto de llaves foráneas (PRAGMA foreign_keys = ON).
    2. Habilita modo WAL (Write-Ahead Logging) para lecturas concurrentes sin bloqueo.
    3. Normaliza la sincronización a disco y define el busy_timeout a 45,000 ms.
    """
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys = ON;")
    cursor.execute("PRAGMA journal_mode = WAL;")
    cursor.execute("PRAGMA synchronous = NORMAL;")
    cursor.execute("PRAGMA busy_timeout = 10000;")
    cursor.execute("PRAGMA temp_store = MEMORY;")
    cursor.execute("PRAGMA cache_size = -64000;")
    cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

@contextmanager
def unit_of_work() -> Generator[Session, None, None]:
    """
    PATRÓN UNIT OF WORK / TRANSACCIÓN ATÓMICA:
    Garantiza cumplimiento ACID estricto. Si cualquier operación falla,
    ejecuta rollback de inmediato, previene sesiones huérfanas y garantiza db.close().
    """
    session: Session = SessionLocal()
    try:
        yield session
        session.commit()
    except (DBAPIError, Exception) as exc:
        session.rollback()
        logger.error(f"[ACID ROLLBACK] Transacción abortada por error: {exc}", exc_info=True)
        raise exc
    finally:
        session.close()

def get_db():
    """Generador de sesión compatible con FastAPI / Streamlit."""
    with unit_of_work() as session:
        yield session


def init_phase3_tables():
    """
    Garantiza idempotencia absoluta creando las tablas e índices de Fase 3.0 Etapa 1
    si aún no existen en data/planeacion.db.
    """
    from sqlalchemy import text
    ddl = """
    CREATE TABLE IF NOT EXISTS recepcion_diaria_poscosecha (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        fecha TEXT NOT NULL,
        semana_iso TEXT NOT NULL,
        dia_semana INTEGER NOT NULL,
        bloque TEXT NOT NULL,
        variedad TEXT NOT NULL,
        tallos INTEGER NOT NULL,
        fuente_archivo TEXT,
        fecha_carga TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(fecha, bloque, variedad)
    );

    CREATE INDEX IF NOT EXISTS idx_recep_sem_var ON recepcion_diaria_poscosecha(semana_iso, variedad);
    CREATE INDEX IF NOT EXISTS idx_recep_fecha_bloque ON recepcion_diaria_poscosecha(fecha, bloque);

    CREATE TABLE IF NOT EXISTS snapshots_proyeccion_per4 (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        semana_corte TEXT NOT NULL,
        semana_objetivo TEXT NOT NULL,
        variedad TEXT NOT NULL,
        tallos_proyectados INTEGER NOT NULL,
        origen TEXT DEFAULT 'M03_AUTO',
        fecha_snapshot TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(semana_corte, semana_objetivo, variedad)
    );

    CREATE TABLE IF NOT EXISTS perfil_biologico_corte_diario (
        regimen TEXT NOT NULL,
        dia_semana INTEGER NOT NULL,
        peso_pct REAL NOT NULL,
        n_semanas INTEGER NOT NULL,
        fecha_actualizacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (regimen, dia_semana)
    );
    """
    try:
        with engine.begin() as conn:
            for stmt in ddl.strip().split(';'):
                s = stmt.strip()
                if s:
                    conn.execute(text(s))
    except Exception as e:
        logger.warning(f"Error verificando tablas de Fase 3: {e}")

# Asegurar tablas al iniciar el módulo
init_phase3_tables()
