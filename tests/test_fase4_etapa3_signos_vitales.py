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
    assert 0.0 < vitals["ml_accuracy"]["wape_ml"] < 100.0
    assert 0.0 < vitals["calidad_piloto"]["rendimiento_neto_pct"] <= 100.0
    assert vitals["propagacion"]["cobertura_pct"] >= 0
    assert "semana_iso" in vitals["corte_diario"]
    assert "estado_cierre" in vitals["gobernanza_per4"]

    # Prueba negativa: sede inexistente retorna estructura completa sin excepción
    vitals_neg = obtener_signos_vitales_plataforma(sede_id="__INEXISTENTE__")
    assert isinstance(vitals_neg, dict)
    for k in expected_keys:
        assert k in vitals_neg, f"Falta clave {k} con sede inexistente"

if __name__ == "__main__":
    test_signos_vitales_estructura_y_valores()
    print("TESTS DE SIGNOS VITALES PASARON CON EXITO.")
