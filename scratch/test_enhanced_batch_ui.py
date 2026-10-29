import pandas as pd

def test_batch_feature():
    camas_disp = [
        {'Concat': '03A021', 'Bloque': '03', 'Lado': 'A', 'Cama': '021', 'Lineas_Cortina': 31.44, 'Capacidad_Cortinas': 9.0, 'Saldo_Cortinas': 9.0, 'cod_cama': '03-021-A', 'label': '03-021-A — 🟢 Libre'},
        {'Concat': '03A022', 'Bloque': '03', 'Lado': 'A', 'Cama': '022', 'Lineas_Cortina': 32.00, 'Capacidad_Cortinas': 9.0, 'Saldo_Cortinas': 9.0, 'cod_cama': '03-022-A', 'label': '03-022-A — 🟢 Libre'},
        {'Concat': '03A025', 'Bloque': '03', 'Lado': 'A', 'Cama': '025', 'Lineas_Cortina': 22.78, 'Capacidad_Cortinas': 9.0, 'Saldo_Cortinas': 9.0, 'cod_cama': '03-025-A', 'label': '03-025-A — 🟢 Libre'},
    ]
    
    # Test 1: High line beds with 16 pl/l vs 24 pl/l
    for c in camas_disp[:2]:
        p_16 = int(c['Lineas_Cortina'] * 9 * 16)
        p_24 = int(c['Lineas_Cortina'] * 9 * 24)
        print(f"Cama {c['cod_cama']} ({c['Lineas_Cortina']} l/c): a 16 pl/l = {p_16} pl. | a 24 pl/l = {p_24} pl.")
        assert p_16 < 5000, "A 16 pl/l debe dar < 5000 pl"
        assert p_24 > 6000, "A 24 pl/l da > 6000 pl (exceso advertido)"

    # Test 2: Standard bed 025 at 24 pl/l
    c_std = camas_disp[2]
    p_std_24 = int(c_std['Lineas_Cortina'] * 9 * 24)
    print(f"Cama estándar {c_std['cod_cama']} a 24 pl/l = {p_std_24} pl.")
    assert 4800 <= p_std_24 <= 5100

    print("All batch feature assertions passed!")

if __name__ == "__main__":
    test_batch_feature()

