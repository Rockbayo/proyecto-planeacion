"""
Resolución centralizada y portable de rutas para desarrollo y ejecutables empaquetados (PyInstaller).
Evita escribir en Program Files o depender del directorio de trabajo actual (cwd).
"""

import os
import re
import shutil
import sys
from pathlib import Path

_SEDE_ID_RE = re.compile(r"^[A-Z0-9_-]{1,20}$")


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def get_bundle_dir() -> Path:
    """Directorio base de código y recursos empaquetados."""
    if is_frozen() and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parents[2]


def get_data_dir() -> Path:
    """
    Directorio escribible para SQLite, uploads y salidas locales.
    - Si SOP_DATA_DIR está definida, usa esa ruta (ideal para tests aislados o despliegues).
    - En ejecutable congelado (Windows), usa %LOCALAPPDATA%/PlaneacionSOP/data.
    - En desarrollo, usa <repo>/data.
    """
    env_dir = os.environ.get("SOP_DATA_DIR")
    if env_dir:
        data_dir = Path(env_dir)
    elif is_frozen():
        base_local = Path(os.environ.get("LOCALAPPDATA") or Path.home())
        data_dir = base_local / "PlaneacionSOP" / "data"
    else:
        data_dir = get_bundle_dir() / "data"

    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir


def get_db_path() -> Path:
    """Ruta absoluta a planeacion.db (sede principal CH), copiando la semilla del bundle si aún no existe."""
    db_path = get_data_dir() / "planeacion.db"
    if not db_path.exists():
        seed_db = (get_bundle_dir() / "data" / "planeacion.db").resolve()
        if seed_db.exists() and seed_db != db_path.resolve():
            shutil.copy2(seed_db, db_path)
    return db_path


def normalize_sede_code(sede_id: str | None) -> str:
    """Normaliza y valida el código de finca contra path traversal."""
    cod = (sede_id or "CH").strip().upper() or "CH"
    if not _SEDE_ID_RE.match(cod):
        raise ValueError(f"Identificador de finca inválido: {sede_id!r}")
    return cod


def get_sede_data_dir(sede_id: str | None = None) -> Path:
    """
    Resuelve el directorio de datos aislado por finca:
    - CH (o vacío / ALL): usa la raíz data/.
    - Otras fincas (ej. F2, F3): usa data/fincas/<SEDE>/.
    """
    cod = normalize_sede_code(sede_id)
    if cod in ("CH", "ALL"):
        return get_data_dir()
    sede_dir = get_data_dir() / "fincas" / cod
    sede_dir.mkdir(parents=True, exist_ok=True)
    return sede_dir


def get_sede_db_path(sede_id: str | None = None) -> Path:
    """
    Resuelve la ruta SQLite aislada por finca:
    - CH (o vacío / ALL): usa la BD principal data/planeacion.db.
    - Otras fincas (ej. F2, F3): usa data/fincas/<SEDE>/planeacion.db.
    """
    cod = normalize_sede_code(sede_id)
    if cod in ("CH", "ALL"):
        return get_db_path()
    return get_sede_data_dir(cod) / "planeacion.db"


def get_resource_path(relative_path: str) -> Path:
    """Busca primero en data_dir (overrides editables) y luego en bundle_dir (recursos empaquetados)."""
    candidate_data = get_data_dir() / relative_path
    if candidate_data.exists():
        return candidate_data
    return get_bundle_dir() / relative_path
