# Script para actualizar siembra_service.py y siembra_ui.py

# 1. Actualizar siembra_service.py
with open('app/services/siembra_service.py', 'r', encoding='utf-8') as f:
    srv_code = f.read()

target_srv = """        cap_cort = float(c.get('Cortinas', 10.0)) if pd.notnull(c.get('Cortinas')) and float(c.get('Cortinas', 0)) > 0 else 10.0
        lin_cort = float(c.get('Lineas_Cortina', 21.3)) if pd.notnull(c.get('Lineas_Cortina')) and float(c.get('Lineas_Cortina', 0)) > 0 else 21.3"""

repl_srv = """        fallbacks_lin_cort = {
            '01': 20.91, '02': 21.35, '03': 22.67, '04': 21.43, '05': 20.50, '06': 21.30
        }
        fallbacks_cortinas = {
            '01': 10.0, '02': 10.0, '03': 10.0, '04': 9.0, '05': 9.0, '06': 10.0
        }
        cap_def = fallbacks_cortinas.get(b_str, 10.0)
        lin_def = fallbacks_lin_cort.get(b_str, 21.30)

        cap_cort = float(c.get('Cortinas', cap_def)) if pd.notnull(c.get('Cortinas')) and float(c.get('Cortinas', 0)) > 0 else cap_def
        lin_cort = float(c.get('Lineas_Cortina', lin_def)) if pd.notnull(c.get('Lineas_Cortina')) and float(c.get('Lineas_Cortina', 0)) > 0 else lin_def"""

assert target_srv in srv_code, "Target not found in siembra_service.py"
srv_code = srv_code.replace(target_srv, repl_srv, 1)

# En verificar_y_completar_detalle_siembra asegurar INT exacto
target_srv_round = "plantas_calc = int(round(ratio_uso * cort_val * pl_lin_val))"
repl_srv_round = "plantas_calc = int(float(ratio_uso) * float(cort_val) * int(pl_lin_val))"
if target_srv_round in srv_code:
    srv_code = srv_code.replace(target_srv_round, repl_srv_round, 1)

with open('app/services/siembra_service.py', 'w', encoding='utf-8') as f:
    f.write(srv_code)

print("siembra_service.py actualizado exitosamente.")

