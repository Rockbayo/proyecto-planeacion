import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from app.services.dashboard_service import obtener_signos_vitales_plataforma

def test_signos_vitales_estructura_y_valores():
    vitals = obtener_signos_vitales_plataforma(sede_id="CH")
    assert isinstance(vitals, dict)
    expected_keys = ["telemetria", "ml_accuracy", "calidad_piloto", "propagacion", "corte_diario", "gobernanza_per4"]
    for k in expected_keys:
        assert k in vitals, f"Falta clave {k} en signos vitales"
        item = vitals[k]
        assert "badge" in item, f"Falta badge en {k}"
        assert "badge_color" in item, f"Falta badge_color en {k}"

    # Validar valores específicos de cada dominio
    assert vitals["telemetria"]["gdd_semanal"] > 0
    assert "Chía" in vitals["telemetria"]["municipio"]
    assert vitals["ml_accuracy"]["wape_ml"] > 0
    assert vitals["calidad_piloto"]["rendimiento_neto_pct"] > 0
    assert vitals["propagacion"]["cobertura_pct"] >= 0
    assert "semana_iso" in vitals["corte_diario"]
    assert "estado_cierre" in vitals["gobernanza_per4"]

def test_topbar_sin_botones_redundantes():
    with open("app/ui/fiori_components.py", "r", encoding="utf-8") as f:
        content = f.read()
    assert "Modo Comité" not in content, "Error: Botón Modo Comité no debe existir en fiori_components.py"
    assert "☀️ Claro" not in content, "Error: Botón de tema no debe existir en fiori_components.py"

def test_sidebar_rail_56px_en_css():
    with open("app/ui/theme_ibcs.py", "r", encoding="utf-8") as f:
        content = f.read()
    assert 'section[data-testid="stSidebar"][aria-expanded="false"]' in content
    assert "width: 56px !important;" in content
    assert "min-width: 56px !important;" in content

if __name__ == "__main__":
    test_signos_vitales_estructura_y_valores()
    test_topbar_sin_botones_redundantes()
    test_sidebar_rail_56px_en_css()
    print("TESTS DE SIGNOS VITALES Y ERGONOMIA PASARON CON EXITO.")
