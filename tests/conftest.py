import os
import sys
import tempfile

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

# SOP-CAL-03 (B): BLINDAJE — ninguna prueba debe tocar la BD real del repo (data/). Antes de que
# cualquier módulo importe la app (y, por tanto, antes de que app.core.database ligue el engine de
# CH a SOP_DATA_DIR), se fija SOP_DATA_DIR a un directorio TEMPORAL exclusivo de la sesión de
# pruebas. Se usa setdefault: si el entorno ya definió SOP_DATA_DIR (CI o una corrida manual que
# apunta a una copia), se respeta; si no, se crea un temporal y así `pytest` a secas nunca escribe
# en data/. La BD de CH se materializa copiando la semilla del bundle dentro de este temporal.
if not os.environ.get("SOP_DATA_DIR"):
    _TMP_DATA_DIR = tempfile.mkdtemp(prefix="terraplan_pytest_")
    os.environ["SOP_DATA_DIR"] = _TMP_DATA_DIR
