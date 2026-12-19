"""
Resolución centralizada y portable de rutas para desarrollo y ejecutables empaquetados (PyInstaller).
Evita escribir en Program Files o depender del directorio de trabajo actual (cwd).
"""

import os
import shutil
import sys
from pathlib import Path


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
    """Ruta absoluta a planeacion.db, copiando la semilla del bundle si aún no existe en SOP_DATA_DIR o modo empaquetado."""
    db_path = get_data_dir() / "planeacion.db"
    if not db_path.exists():
        seed_db = (get_bundle_dir() / "data" / "planeacion.db").resolve()
        if seed_db.exists() and seed_db != db_path.resolve():
            shutil.copy2(seed_db, db_path)
    return db_path


def get_resource_path(relative_path: str) -> Path:
    """Busca primero en data_dir (overrides editables) y luego en bundle_dir (recursos empaquetados)."""
    candidate_data = get_data_dir() / relative_path
    if candidate_data.exists():
        return candidate_data
    return get_bundle_dir() / relative_path
