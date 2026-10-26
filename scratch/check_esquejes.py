import re

with open('app/ui/actas_ui.py', 'r', encoding='utf-8') as f:
    text_actas = f.read()

for line_no, line in enumerate(text_actas.splitlines(), 1):
    if 'esqueje' in line.lower():
        print(f"actas_ui.py:{line_no}: {line.strip()}")

with open('app/ui/main_ui.py', 'r', encoding='utf-8') as f:
    text_main = f.read()

start_idx = text_main.find('elif modulo == "Plan de Producción (MVA)":')
end_idx = text_main.find('elif modulo == "Ocupación de Área y Capacidad":')
mod4 = text_main[start_idx:end_idx]

for line_no, line in enumerate(mod4.splitlines(), 1):
    if 'esqueje' in line.lower():
        print(f"main_ui.py (mod4):{line_no}: {line.strip()}")

