import os
import sys
from streamlit.testing.v1 import AppTest

sys.stdout.reconfigure(encoding="utf-8")
MAIN_UI_PATH = os.path.abspath("app/ui/main_ui.py")

modules = [
    "Dashboard General",
    "ForeCast y Exportación",
    "Programación Diaria y Temporadas",
    "Plan de Producción (MVA)",
    "Ocupación de Área y Capacidad",
    "Pedido Material Vegetal",
    "Plan de Enraizamiento",
    "Plan de Siembra",
    "Curvas e Índices (Campo)",
    "Calibración de Curvas"
]

failed = 0
for mod in modules:
    at = AppTest.from_file(MAIN_UI_PATH, default_timeout=90)
    at.session_state["fiori_active_module"] = mod
    at.run(timeout=90)
    if at.exception:
        failed += 1
        print(f"[FAIL] {mod}:")
        for ex in at.exception:
            print(f"   Type: {ex.type}")
            print(f"   Value: {ex.value}")
            for tb in ex.stack_trace:
                print(f"     {tb}")
    else:
        print(f"[PASS] {mod}: 0 exceptions")

print(f"\nSummary: {len(modules) - failed}/{len(modules)} modules passed with 0 runtime exceptions.")
sys.exit(1 if failed > 0 else 0)
