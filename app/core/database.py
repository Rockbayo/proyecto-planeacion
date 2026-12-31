import logging
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Generator, Optional
from fastapi import HTTPException, Request
from sqlalchemy import create_engine, event
from sqlalchemy.orm import declarative_base, sessionmaker, Session
from sqlalchemy.exc import DBAPIError
from sqlalchemy.pool import NullPool

from app.core.paths import get_db_path, get_sede_db_path, normalize_sede_code

logger = logging.getLogger(__name__)

# Configuración de la Base de Datos Local SQLite Unificada
# check_same_thread=False y timeout=45 garantizan concurrencia fluida sin bloqueos
SQLALCHEMY_DATABASE_URL = f"sqlite:///{get_db_path().as_posix()}"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={
        "check_same_thread": False,
        "timeout": 45
    },
    poolclass=NullPool,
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
    cursor.execute("PRAGMA busy_timeout = 45000;")
    cursor.execute("PRAGMA temp_store = MEMORY;")
    cursor.execute("PRAGMA cache_size = -64000;")
    cursor.close()

_CH_SESSION_LOCAL = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

_SEDE_LOCK = threading.Lock()
_SEDE_ENGINES: dict[str, tuple[object, sessionmaker]] = {"CH": (engine, _CH_SESSION_LOCAL)}
_ACTIVE_SEDE_ID: ContextVar[str] = ContextVar("_ACTIVE_SEDE_ID", default="CH")


def SessionLocal() -> Session:
    """Retorna una sesión SQLAlchemy aislada para la finca activa en ContextVar."""
    _, sm = get_engine_for_sede(get_active_sede_id())
    return sm()


def get_active_sede_id() -> str:
    return _ACTIVE_SEDE_ID.get()


def set_active_sede_id(sede_id: Optional[str]):
    return _ACTIVE_SEDE_ID.set(_normalize_sede_id(sede_id))


def reset_active_sede_id(token) -> None:
    try:
        _ACTIVE_SEDE_ID.reset(token)
    except ValueError:
        _ACTIVE_SEDE_ID.set("CH")


def _normalize_sede_id(sede_id: Optional[str]) -> str:
    cod = normalize_sede_code(sede_id)
    return "CH" if cod == "ALL" else cod


def resolver_sede_efectiva(header_sede: Optional[str], query_sede: Optional[str]) -> Optional[str]:
    """SEC-AUTH-01: una sola sede efectiva por petición. Normaliza la cabecera X-Sede-Id y el
    parámetro ?sede_id; si ambos vienen y NO coinciden tras normalizar, lanza ValueError (→ 400).
    Devuelve el código normalizado presente (ALL incluido, que se mapea a CH a nivel de datos), o
    None si no vino ninguno. Es la ÚNICA fuente de verdad usada por el middleware y por get_db."""
    h = normalize_sede_code(header_sede) if (header_sede not in (None, "")) else None
    q = normalize_sede_code(query_sede) if (query_sede not in (None, "")) else None
    if h and q and h != q:
        raise ValueError(
            f"Cabecera X-Sede-Id ('{h}') y parámetro sede_id ('{q}') no coinciden; use uno solo o iguales."
        )
    return h or q


def _verificar_sede_registrada(cod: str) -> None:
    """SEC-AUTH-01 (punto 3): rechaza con 404 una finca != CH no registrada o inactiva ANTES de crear
    su engine/carpeta (get_sede_data_dir hace mkdir). Consulta siempre el catálogo de CH."""
    if cod == "CH":
        return
    from app.models.config_models import SedeConfig
    # Resolver CH por el registro vivo de engines (no por _CH_SESSION_LOCAL, que queda ligado al engine
    # de import y puede divergir si se recrea el engine de CH): así la verificación lee el MISMO CH que
    # usará unit_of_work para abrir la sesión de la petición.
    _, sm_ch = get_engine_for_sede("CH")
    s = sm_ch()
    try:
        row = (
            s.query(SedeConfig)
            .filter(SedeConfig.codigo == cod, SedeConfig.activa == True)  # noqa: E712
            .first()
        )
    except Exception:
        row = None
    finally:
        s.close()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Finca '{cod}' no registrada o inactiva")


def liberar_engine_sede(sede_id: Optional[str]) -> None:
    """SEC-AUTH-01 (punto 7): libera (dispose) el engine de la finca indicada para que se recree
    contra el archivo nuevo tras un restore. Para CH conserva la entrada (motor global) ya liberado;
    para otras fincas la descarta del registro."""
    cod = _normalize_sede_id(sede_id)
    with _SEDE_LOCK:
        entry = _SEDE_ENGINES.get(cod)
        if entry is not None:
            try:
                entry[0].dispose()
            except Exception:
                pass
            if cod != "CH":
                _SEDE_ENGINES.pop(cod, None)


def _seed_geo_municipios(target_engine) -> None:
    """Puebla geo_municipios_colombia de forma idempotente desde data/seeds/divipola_colombia.json."""
    import json
    from sqlalchemy import text
    from app.core.paths import get_bundle_dir, get_resource_path
    try:
        with target_engine.begin() as conn:
            cnt = conn.execute(text("SELECT COUNT(*) FROM geo_municipios_colombia")).scalar() or 0
            if cnt > 0:
                return
            seed_path = get_resource_path("seeds/divipola_colombia.json")
            if not seed_path.exists():
                seed_path = get_bundle_dir() / "data" / "seeds" / "divipola_colombia.json"
            if not seed_path.exists():
                return
            raw = json.loads(seed_path.read_text(encoding="utf-8"))
            rows = []
            for dpto in raw.get("departamentos", []):
                cd = str(dpto.get("codigo") or "")
                dn = str(dpto.get("nombre") or "")
                for mp in dpto.get("municipios", []):
                    rows.append({
                        "pais": "Colombia",
                        "cod_dpto": cd,
                        "departamento": dn,
                        "cod_mpio": str(mp.get("codigo") or ""),
                        "municipio": str(mp.get("nombre") or ""),
                        "latitud": float(mp.get("latitud") or 0.0),
                        "longitud": float(mp.get("longitud") or 0.0),
                    })
            if rows:
                conn.execute(
                    text(
                        "INSERT OR IGNORE INTO geo_municipios_colombia "
                        "(pais, cod_dpto, departamento, cod_mpio, municipio, latitud, longitud) "
                        "VALUES (:pais, :cod_dpto, :departamento, :cod_mpio, :municipio, :latitud, :longitud)"
                    ),
                    rows,
                )
    except Exception as exc:
        logger.warning(f"Aviso poblando geo_municipios_colombia: {exc}")


def _sede_de_engine(target_engine) -> str:
    """Deriva el código de finca desde la ruta del engine (…/fincas/<COD>/… -> COD; 'CH' por defecto)."""
    try:
        import re
        ruta = str(getattr(target_engine.url, "database", "") or "").replace("\\", "/")
        m = re.search(r"/fincas/([^/]+)/", ruta)
        if m:
            return normalize_sede_code(m.group(1))
    except Exception:
        pass
    return "CH"


def _ensure_sede_schema(target_engine) -> None:
    """Crea tablas base e índices idempotentes en la BD de una finca."""
    from sqlalchemy import text
    Base.metadata.create_all(bind=target_engine)
    try:
        with target_engine.begin() as conn:
            res = conn.execute(text("PRAGMA table_info(sedes_config);")).fetchall()
            cols = [r[1] for r in res]
            if cols and "tipo_cultivo" not in cols:
                conn.execute(text("ALTER TABLE sedes_config ADD COLUMN tipo_cultivo VARCHAR(30) NOT NULL DEFAULT 'ciclo_corto';"))
            if cols and "finca_grupo" not in cols:
                conn.execute(text("ALTER TABLE sedes_config ADD COLUMN finca_grupo VARCHAR(120) NOT NULL DEFAULT 'Principal';"))
            if cols and "pais" not in cols:
                conn.execute(text("ALTER TABLE sedes_config ADD COLUMN pais VARCHAR(80) NOT NULL DEFAULT 'Colombia';"))
            if cols and "departamento" not in cols:
                conn.execute(text("ALTER TABLE sedes_config ADD COLUMN departamento VARCHAR(100) NOT NULL DEFAULT '';"))
            # Migrar columnas que pasaron a nullable (Cero Fallbacks CH) en BDs SQLite existentes
            if any(r[1] == "meta_tallos_m2_anual" and r[3] == 1 for r in res):
                from app.models.config_models import SedeConfig
                res_curr = conn.execute(text("PRAGMA table_info(sedes_config);")).fetchall()
                curr_cols = ", ".join(r[1] for r in res_curr)
                idxs = conn.execute(text("PRAGMA index_list(sedes_config);")).fetchall()
                for idx_row in idxs:
                    idx_name = str(idx_row[1] or "")
                    if idx_name and not idx_name.startswith("sqlite_autoindex_"):
                        conn.execute(text(f'DROP INDEX IF EXISTS "{idx_name}";'))
                conn.execute(text("ALTER TABLE sedes_config RENAME TO sedes_config_legacy_nn;"))
                SedeConfig.__table__.create(bind=conn)
                conn.execute(text(f"INSERT INTO sedes_config ({curr_cols}) SELECT {curr_cols} FROM sedes_config_legacy_nn;"))
                conn.execute(text("DROP TABLE sedes_config_legacy_nn;"))
            res_esp = conn.execute(text("PRAGMA table_info(especies_cultivo_config);")).fetchall()
            cols_esp = [r[1] for r in res_esp]
            if cols_esp and "especie_padre" not in cols_esp:
                conn.execute(text("ALTER TABLE especies_cultivo_config ADD COLUMN especie_padre VARCHAR(60);"))
            if cols_esp and "tipo_ciclo" not in cols_esp:
                conn.execute(text("ALTER TABLE especies_cultivo_config ADD COLUMN tipo_ciclo VARCHAR(30) NOT NULL DEFAULT 'ciclo_corto';"))
            if cols_esp and "unidad_produccion" not in cols_esp:
                conn.execute(text("ALTER TABLE especies_cultivo_config ADD COLUMN unidad_produccion VARCHAR(30) NOT NULL DEFAULT 'tallos';"))
            if cols_esp and "granularidad_curva" not in cols_esp:
                conn.execute(text("ALTER TABLE especies_cultivo_config ADD COLUMN granularidad_curva VARCHAR(20) NOT NULL DEFAULT 'diaria';"))
            if cols_esp and "dias_preparacion_cama" not in cols_esp:
                conn.execute(text("ALTER TABLE especies_cultivo_config ADD COLUMN dias_preparacion_cama INTEGER NOT NULL DEFAULT 3;"))
            if cols_esp and "temp_base_gdd" not in cols_esp:
                conn.execute(text("ALTER TABLE especies_cultivo_config ADD COLUMN temp_base_gdd FLOAT NOT NULL DEFAULT 10.0;"))
            if cols_esp and "pct_fase_vegetativa" not in cols_esp:
                conn.execute(text("ALTER TABLE especies_cultivo_config ADD COLUMN pct_fase_vegetativa FLOAT NOT NULL DEFAULT 0.62;"))
            res_gob = conn.execute(text("PRAGMA table_info(operacion_gobernanza_config);")).fetchall()
            cols_gob = [r[1] for r in res_gob]
            if cols_gob and "piloto_max_camas_activas" not in cols_gob:
                conn.execute(text("ALTER TABLE operacion_gobernanza_config ADD COLUMN piloto_max_camas_activas INTEGER NOT NULL DEFAULT 30;"))
            elif cols_gob and "piloto_max_camas_activas" in cols_gob:
                conn.execute(text("UPDATE operacion_gobernanza_config SET piloto_max_camas_activas = 30 WHERE piloto_max_camas_activas = 24;"))
            if cols_gob and "piloto_max_camas_bloque" not in cols_gob:
                conn.execute(text("ALTER TABLE operacion_gobernanza_config ADD COLUMN piloto_max_camas_bloque INTEGER NOT NULL DEFAULT 8;"))
            if cols_gob and "piloto_pct_ocupacion_min_bloque" not in cols_gob:
                conn.execute(text("ALTER TABLE operacion_gobernanza_config ADD COLUMN piloto_pct_ocupacion_min_bloque FLOAT NOT NULL DEFAULT 90.0;"))
            if cols_gob and "piloto_dias_separacion_bloques" not in cols_gob:
                conn.execute(text("ALTER TABLE operacion_gobernanza_config ADD COLUMN piloto_dias_separacion_bloques INTEGER NOT NULL DEFAULT 21;"))
            res_var = conn.execute(text("PRAGMA table_info(variedades);")).fetchall()
            cols_var = [r[1] for r in res_var]
            if cols_var and "variedad_espejo" not in cols_var:
                conn.execute(text("ALTER TABLE variedades ADD COLUMN variedad_espejo VARCHAR(120);"))
            if cols_var:
                conn.execute(text("""
                    UPDATE variedades
                    SET variedad_espejo = 'Top Dollar'
                    WHERE LOWER(TRIM(nombre)) = 'top dollar pink'
                      AND (variedad_espejo IS NULL OR TRIM(variedad_espejo) = '')
                      AND EXISTS (SELECT 1 FROM variedades v2 WHERE LOWER(TRIM(v2.nombre)) = 'top dollar');
                """))
            # SOP-LOGIC-07b A4: fecha_siembra en la ejecución (desambigua tramos del mismo día y variedad).
            res_eje = conn.execute(text("PRAGMA table_info(ejecucion_enraizamiento);")).fetchall()
            cols_eje = [r[1] for r in res_eje]
            if cols_eje and "fecha_siembra" not in cols_eje:
                conn.execute(text("ALTER TABLE ejecucion_enraizamiento ADD COLUMN fecha_siembra VARCHAR(20);"))
            res_ml = conn.execute(text("PRAGMA table_info(ml_predicciones_hibridas);")).fetchall()
            cols_ml = [r[1] for r in res_ml]
            if cols_ml and "sede_id" not in cols_ml:
                conn.execute(text("ALTER TABLE ml_predicciones_hibridas ADD COLUMN sede_id VARCHAR(16) DEFAULT 'CH';"))
            if cols_ml:
                # Etiquetado IDEMPOTENTE: en una BD por finca todas las filas pertenecen a esa finca.
                # Corrige tanto la primera migración como una BD de finca ya abierta con una versión
                # previa del esquema, donde el DEFAULT 'CH' dejó mal etiquetadas sus filas y el filtro
                # por sede del Balance las perdía (SOP-LOGIC-06, fix #3). En CH es un no-op.
                sede_eng = _sede_de_engine(target_engine)
                if sede_eng != "CH":
                    conn.execute(
                        text(
                            "UPDATE ml_predicciones_hibridas SET sede_id = :s "
                            "WHERE sede_id IS NULL OR TRIM(sede_id) = '' OR UPPER(sede_id) = 'CH';"
                        ),
                        {"s": sede_eng},
                    )
    except Exception as exc:
        logger.warning(f"Aviso migrando sedes_config: {exc}")
    init_phase3_tables(target_engine)
    init_phase4_tables(target_engine)
    init_ingestas_manifest_table(target_engine)
    if target_engine is engine:
        _seed_geo_municipios(target_engine)


def get_engine_for_sede(sede_id: Optional[str] = None):
    """Retorna (engine, sessionmaker) aislado para la finca indicada."""
    cod = _normalize_sede_id(sede_id)
    with _SEDE_LOCK:
        if cod in _SEDE_ENGINES:
            return _SEDE_ENGINES[cod]
        db_url = f"sqlite:///{get_sede_db_path(cod).as_posix()}"
        eng = create_engine(
            db_url,
            connect_args={"check_same_thread": False, "timeout": 45},
            poolclass=NullPool,
        )
        event.listen(eng, "connect", set_sqlite_pragma)
        sm = sessionmaker(autocommit=False, autoflush=False, bind=eng)
        _SEDE_ENGINES[cod] = (eng, sm)
    _ensure_sede_schema(eng)
    return eng, sm


@contextmanager
def unit_of_work(sede_id: Optional[str] = None) -> Generator[Session, None, None]:
    """
    PATRÓN UNIT OF WORK / TRANSACCIÓN ATÓMICA (Multi-BD por Finca):
    Garantiza cumplimiento ACID estricto en la BD de la finca indicada.
    """
    _, sm = get_engine_for_sede(sede_id)
    tok = set_active_sede_id(sede_id)
    session: Session = sm()
    try:
        yield session
        session.commit()
    except (DBAPIError, Exception) as exc:
        session.rollback()
        logger.error(f"[ACID ROLLBACK] Transacción abortada por error (sede={sede_id or 'CH'}): {exc}", exc_info=True)
        raise exc
    finally:
        session.close()
        reset_active_sede_id(tok)


def db_sede_key(db: Optional[Session]) -> str:
    """Identificador estable de la BD SQLite vinculada a la sesión (aislamiento de caché multi-finca)."""
    if db is None:
        return "CH"
    try:
        bind = db.get_bind()
        url_str = str(getattr(bind, "url", "") or "")
        return url_str or "CH"
    except Exception:
        return "CH"


def get_db(request: Request = None, sede_id: Optional[str] = None):
    """Generador de sesión para FastAPI con soporte multi-finca.

    SEC-AUTH-01: la sede efectiva es única por petición. La cabecera X-Sede-Id y el parámetro
    ?sede_id deben coincidir tras normalizar; si difieren → 400 (ya no gana el query). Si no vino
    ninguno, se usa la sede activa fijada por el middleware (CH por defecto). Una finca != CH no
    registrada o inactiva se rechaza con 404 ANTES de crear su engine/carpeta.
    """
    header_sede = request.headers.get("X-Sede-Id") if request is not None else None
    query_sede = sede_id
    if query_sede in (None, "") and request is not None:
        query_sede = request.query_params.get("sede_id")
    try:
        efectiva = resolver_sede_efectiva(header_sede, query_sede)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    cod = _normalize_sede_id(efectiva if efectiva is not None else get_active_sede_id())
    _verificar_sede_registrada(cod)
    with unit_of_work(cod) as session:
        yield session


def get_db_ch():
    """SEC-AUTH-01 (puntos 1 y 6): sesión SIEMPRE en CH, ignorando X-Sede-Id y ?sede_id. La usan la
    autenticación (login / login-pin / movil-pin) y el CRUD de usuarios/roles, que leen y auditan
    únicamente contra la BD de CH y nunca crean archivos de otra finca."""
    with unit_of_work("CH") as session:
        yield session


def init_phase3_tables(target_engine=None):
    """
    Garantiza idempotencia absoluta creando las tablas e índices de Fase 3.0 Etapa 1
    si aún no existen en la BD indicada (por defecto data/planeacion.db).
    """
    eng = target_engine or engine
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
        estado_cierre TEXT DEFAULT 'PROVISIONAL',
        ultima_actualizacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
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

    CREATE TABLE IF NOT EXISTS clima_diario_sede (
        sede_id TEXT NOT NULL,
        fecha TEXT NOT NULL,
        semana_iso TEXT NOT NULL,
        temp_max REAL,
        temp_min REAL,
        temp_media REAL,
        gdd_base REAL,
        radiacion_mj REAL,
        precipitacion_mm REAL,
        humedad_relativa REAL,
        amplitud_termica REAL,
        tipo_dato TEXT DEFAULT 'HISTORICO',
        fecha_sync TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (sede_id, fecha)
    );

    CREATE INDEX IF NOT EXISTS idx_clima_sede_sem ON clima_diario_sede(sede_id, semana_iso);

    CREATE TABLE IF NOT EXISTS ml_modelo_metadata (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        estado TEXT NOT NULL,
        sede_id TEXT DEFAULT 'CH',
        wape_bio_backtest REAL,
        wape_ml_backtest REAL,
        mejora_precision_pct REAL,
        total_skus_proyectados INTEGER,
        semanas_evaluadas_backtest INTEGER,
        drivers_json TEXT,
        semana_clima_referencia TEXT,
        gdd_semanal_ref REAL,
        radiacion_semanal_ref REAL,
        lluvia_semanal_ref REAL,
        rolling_metrics_json TEXT,
        fecha_entrenamiento TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS ml_predicciones_hibridas (
        semana_iso TEXT NOT NULL,
        variedad TEXT NOT NULL,
        tallos_biologico INTEGER NOT NULL,
        tallos_ml_p50 INTEGER NOT NULL,
        tallos_ml_p10 INTEGER NOT NULL,
        tallos_ml_p90 INTEGER NOT NULL,
        factor_ajuste_ml REAL NOT NULL,
        wape_bio_backtest REAL,
        wape_ml_backtest REAL,
        fecha_entrenamiento TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (semana_iso, variedad)
    );
    """
    try:
        with eng.begin() as conn:
            for stmt in ddl.strip().split(';'):
                s = stmt.strip()
                if s:
                    conn.execute(text(s))
            # Saneamiento de registros sintéticos de prueba
            conn.execute(text("DELETE FROM recepcion_diaria_poscosecha WHERE fuente_archivo LIKE '%sintetico%' OR fuente_archivo LIKE '%test%';"))
    except Exception as e:
        logger.warning(f"Error verificando tablas de Fase 3: {e}")


def init_phase4_tables(target_engine=None):
    """
    Garantiza idempotencia creando las tablas relacionales de Fase 4.0 Etapa 1:
    - ciclos_piloto
    - ciclos_piloto_cortes
    - ciclos_piloto_perdidas
    """
    from sqlalchemy import text
    ddl_f4 = """
    CREATE TABLE IF NOT EXISTS ciclos_piloto (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        sede_id TEXT NOT NULL DEFAULT 'CH',
        bloque TEXT NOT NULL,
        lado TEXT NOT NULL,
        cama INTEGER NOT NULL,
        variedad TEXT NOT NULL,
        fecha_siembra TEXT NOT NULL,
        numero_plantas INTEGER NOT NULL,
        densidad_siembra REAL,
        fecha_desbotone TEXT,
        fecha_inicio_produccion TEXT,
        dias_a_desbotone INTEGER,
        dias_a_inicio_corte INTEGER,
        estado TEXT DEFAULT 'Terminado',
        origen_captura TEXT DEFAULT 'EXCEL_PILOTO',
        observaciones TEXT,
        fecha_carga TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(sede_id, bloque, lado, cama, fecha_siembra)
    );

    CREATE INDEX IF NOT EXISTS idx_ciclos_piloto_var ON ciclos_piloto(variedad);
    CREATE INDEX IF NOT EXISTS idx_ciclos_piloto_bloque ON ciclos_piloto(bloque);
    CREATE INDEX IF NOT EXISTS idx_ciclos_piloto_sede ON ciclos_piloto(sede_id);

    CREATE TABLE IF NOT EXISTS ciclos_piloto_cortes (
        ciclo_id INTEGER NOT NULL,
        numero_corte INTEGER NOT NULL,
        tallos_comerciales INTEGER NOT NULL DEFAULT 0,
        fecha_registro TEXT,
        PRIMARY KEY (ciclo_id, numero_corte),
        FOREIGN KEY (ciclo_id) REFERENCES ciclos_piloto(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS ciclos_piloto_perdidas (
        ciclo_id INTEGER NOT NULL,
        causal TEXT NOT NULL,
        tallos_perdidos INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (ciclo_id, causal),
        FOREIGN KEY (ciclo_id) REFERENCES ciclos_piloto(id) ON DELETE CASCADE
    );
    """
    eng = target_engine or engine
    try:
        with eng.begin() as conn:
            for stmt in ddl_f4.strip().split(';'):
                s = stmt.strip()
                if s:
                    conn.execute(text(s))
            # Migración idempotente para snapshots_proyeccion_per4
            try:
                res_cols = conn.execute(text("PRAGMA table_info(snapshots_proyeccion_per4);")).fetchall()
                existing_cols = [r[1] for r in res_cols]
                if "estado_cierre" not in existing_cols:
                    conn.execute(text("ALTER TABLE snapshots_proyeccion_per4 ADD COLUMN estado_cierre TEXT DEFAULT 'PROVISIONAL';"))
                if "ultima_actualizacion" not in existing_cols:
                    conn.execute(text("ALTER TABLE snapshots_proyeccion_per4 ADD COLUMN ultima_actualizacion TIMESTAMP;"))
            except Exception as e_mig:
                logger.warning(f"Aviso migrando snapshots_proyeccion_per4: {e_mig}")
            # Migración idempotente para iteraciones_calibracion en operacion_gobernanza_config
            try:
                res_gob = conn.execute(text("PRAGMA table_info(operacion_gobernanza_config);")).fetchall()
                gob_cols = [r[1] for r in res_gob]
                if gob_cols and "iteraciones_calibracion" not in gob_cols:
                    conn.execute(text("ALTER TABLE operacion_gobernanza_config ADD COLUMN iteraciones_calibracion INTEGER DEFAULT 4000;"))
            except Exception as e_gob:
                logger.warning(f"Aviso migrando operacion_gobernanza_config: {e_gob}")
            # Migración idempotente para observaciones en ciclos_piloto
            try:
                res_cp = conn.execute(text("PRAGMA table_info(ciclos_piloto);")).fetchall()
                cp_cols = [r[1] for r in res_cp]
                if cp_cols and "observaciones" not in cp_cols:
                    conn.execute(text("ALTER TABLE ciclos_piloto ADD COLUMN observaciones TEXT;"))
            except Exception as e_cp:
                logger.warning(f"Aviso migrando ciclos_piloto: {e_cp}")
            # Saneamiento idempotente (PIL-SYNC-02): eliminar de historico_curvas filas de ciclos_piloto activos
            try:
                res_del = conn.execute(text("""
                    DELETE FROM historico_curvas
                    WHERE (
                        EXISTS (
                            SELECT 1 FROM ciclos_piloto cp
                            WHERE LOWER(TRIM(cp.variedad)) = LOWER(TRIM(historico_curvas.variedad_nombre))
                              AND cp.fecha_siembra = CAST(historico_curvas.fecha_siembra AS TEXT)
                              AND COALESCE(cp.numero_plantas, 0) = COALESCE(historico_curvas.numero_plantas, 0)
                              AND COALESCE(TRIM(cp.estado), '') NOT IN ('Terminado', 'Cosechado')
                        )
                        AND NOT EXISTS (
                            SELECT 1 FROM ciclos_piloto cp2
                            WHERE LOWER(TRIM(cp2.variedad)) = LOWER(TRIM(historico_curvas.variedad_nombre))
                              AND cp2.fecha_siembra = CAST(historico_curvas.fecha_siembra AS TEXT)
                              AND COALESCE(cp2.numero_plantas, 0) = COALESCE(historico_curvas.numero_plantas, 0)
                              AND TRIM(cp2.estado) IN ('Terminado', 'Cosechado')
                        )
                    )
                    OR (
                        LOWER(TRIM(variedad_nombre)) = 'zippo'
                        AND CAST(fecha_siembra AS TEXT) = '2026-11-20'
                        AND COALESCE(numero_plantas, 0) = 5064
                        AND COALESCE(corte_1, 0) = 525
                        AND COALESCE(corte_2, 0) = 0
                    )
                    OR (
                        LOWER(TRIM(variedad_nombre)) = 'zippo'
                        AND CAST(fecha_siembra AS TEXT) = '2026-12-29'
                        AND COALESCE(numero_plantas, 0) = 1000
                        AND COALESCE(corte_1, 0) = 300
                        AND COALESCE(corte_2, 0) = 0
                    );
                """))
                if getattr(res_del, "rowcount", 0) and res_del.rowcount > 0:
                    try:
                        from app.services.fenologia_service import limpiar_cache_fenologia
                        from app.core.cache import invalidate_all_sop_caches
                        limpiar_cache_fenologia()
                        invalidate_all_sop_caches()
                    except Exception:
                        pass
            except Exception as e_hc:
                logger.debug(f"Aviso saneando historico_curvas (PIL-SYNC-02): {e_hc}")
    except Exception as e:
        logger.warning(f"Error verificando tablas de Fase 4: {e}")

def init_ingestas_manifest_table(target_engine=None):
    """Garantiza idempotencia creando la tabla de auditoría e idempotencia ingestas_manifest."""
    eng = target_engine or engine
    from sqlalchemy import text
    ddl_manifest = """
    CREATE TABLE IF NOT EXISTS ingestas_manifest (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        modulo TEXT NOT NULL,
        filename TEXT NOT NULL,
        sha256 TEXT NOT NULL,
        uploaded_at TEXT NOT NULL,
        filas_procesadas INTEGER NOT NULL DEFAULT 0
    );

    CREATE INDEX IF NOT EXISTS idx_ingestas_manifest_mod_sha ON ingestas_manifest(modulo, sha256);
    """
    try:
        with eng.begin() as conn:
            for stmt in ddl_manifest.strip().split(';'):
                s = stmt.strip()
                if s:
                    conn.execute(text(s))
    except Exception as e:
        logger.warning(f"Error verificando tabla ingestas_manifest: {e}")


def existe_ingesta_sha256(modulo: str, sha256: str) -> dict | None:
    """Retorna el registro previo si el mismo sha256 ya fue ingestado para el módulo."""
    from sqlalchemy import text
    try:
        with engine.connect() as conn:
            row = conn.execute(
                text(
                    "SELECT id, modulo, filename, sha256, uploaded_at, filas_procesadas "
                    "FROM ingestas_manifest WHERE modulo = :modulo AND sha256 = :sha256 "
                    "ORDER BY id DESC LIMIT 1"
                ),
                {"modulo": modulo, "sha256": sha256},
            ).fetchone()
            if row:
                return {
                    "id": int(row[0]),
                    "modulo": row[1],
                    "filename": row[2],
                    "sha256": row[3],
                    "uploaded_at": row[4],
                    "filas_procesadas": int(row[5] or 0),
                }
    except Exception as e:
        logger.warning(f"Error consultando ingestas_manifest: {e}")
    return None


def registrar_ingesta_manifest(modulo: str, filename: str, sha256: str, filas_procesadas: int, uploaded_at: str | None = None) -> str:
    """Registra una ingesta exitosa en ingestas_manifest y retorna la marca temporal UTC."""
    from datetime import datetime, timezone
    from sqlalchemy import text
    ts = uploaded_at or datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO ingestas_manifest (modulo, filename, sha256, uploaded_at, filas_procesadas) "
                "VALUES (:modulo, :filename, :sha256, :uploaded_at, :filas_procesadas)"
            ),
            {
                "modulo": modulo,
                "filename": filename,
                "sha256": sha256,
                "uploaded_at": ts,
                "filas_procesadas": int(filas_procesadas or 0),
            },
        )
    return ts


def obtener_ultima_ingesta_manifest(modulo: str) -> dict | None:
    """Obtiene la última ingesta registrada en ingestas_manifest para un módulo."""
    from sqlalchemy import text
    try:
        with engine.connect() as conn:
            row = conn.execute(
                text(
                    "SELECT modulo, filename, sha256, uploaded_at, filas_procesadas "
                    "FROM ingestas_manifest WHERE modulo = :modulo ORDER BY id DESC LIMIT 1"
                ),
                {"modulo": modulo},
            ).fetchone()
            if row:
                return {
                    "modulo": row[0],
                    "filename": row[1],
                    "sha256": row[2],
                    "uploaded_at": row[3],
                    "filas_procesadas": int(row[4] or 0),
                }
    except Exception as e:
        logger.warning(f"Error leyendo última ingesta de ingestas_manifest: {e}")
    return None


# Asegurar tablas al iniciar el módulo
_ensure_sede_schema(engine)
init_phase3_tables()
init_phase4_tables()
init_ingestas_manifest_table()
