with open('app/services/siembra_service.py', 'r', encoding='utf-8') as f:
    text = f.read()

target = """        cap_cort = float(c.get('Cortinas', cap_def)) if pd.notnull(c.get('Cortinas')) and float(c.get('Cortinas', 0)) > 0 else cap_def
        lin_cort = float(c.get('Lineas_Cortina', lin_def)) if pd.notnull(c.get('Lineas_Cortina')) and float(c.get('Lineas_Cortina', 0)) > 0 else lin_def"""

replacement = """        cap_cort = float(c.get('Cortinas', cap_def)) if pd.notnull(c.get('Cortinas')) and float(c.get('Cortinas', 0)) > 0 else cap_def
        lin_cort = float(c.get('Lineas_Cortina', lin_def)) if pd.notnull(c.get('Lineas_Cortina')) and float(c.get('Lineas_Cortina', 0)) > 0 else lin_def
        val_lin = c.get('Lineas')
        tot_lineas = float(val_lin) if pd.notnull(val_lin) and float(val_lin) > 0 else round(cap_cort * lin_cort, 1)"""

assert target in text, "Target 1 not found"
text = text.replace(target, replacement, 1)

target2 = """            'Lineas_Cortina': lin_cort,
            'Estado': estado,"""

replacement2 = """            'Lineas_Cortina': lin_cort,
            'Lineas': tot_lineas,
            'Nave': str(c.get('Nave', '')).strip(),
            'Estado': estado,"""

assert target2 in text, "Target 2 not found"
text = text.replace(target2, replacement2, 1)

with open('app/services/siembra_service.py', 'w', encoding='utf-8') as f:
    f.write(text)

print("siembra_service.py updated successfully!")

