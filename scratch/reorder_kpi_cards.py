import re

with open('app/ui/main_ui.py', 'r', encoding='utf-8') as f:
    content = f.read()

# -------------------------------------------------------------
# 1. AJUSTE EN MÓDULO 2: ForeCast y Exportación
# -------------------------------------------------------------
# Buscamos la sección de ForeCast y Exportación
start_fc = content.find('elif modulo == "ForeCast y Exportación":')
start_corte = content.find('elif modulo == "Programación Diaria y Temporadas":')
assert start_fc != -1 and start_corte != -1, "Indices not found"

fc_block = content[start_fc:start_corte]

# En fc_block, movemos las tarjetas que estaban dentro de tab_balance a antes de st.tabs
# Busquemos donde se calculan tot_fc, tot_plan, brecha_tot, cumpl_global
# Y donde se definen tab_balance, tab_matriz, tab_export = st.tabs(...)

# Let's inspect fc_block structure
print("fc_block length:", len(fc_block))

