"""
INGOR Planning — S&OP Enterprise Suite (v2.6)
Punto de Entrada Principal (Trampoline)

Permite la ejecucion directa mediante:
    streamlit run main.py
o alternativamente:
    streamlit run app/ui/main_ui.py
"""
import sys
from pathlib import Path
import runpy

# Asegurar que la raiz del proyecto este en sys.path
BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

# Ejecutar el modulo principal de interfaz
main_ui_path = BASE_DIR / "app" / "ui" / "main_ui.py"
runpy.run_path(str(main_ui_path), run_name="__main__")
