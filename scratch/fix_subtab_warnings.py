with open('app/ui/siembra_ui.py', 'r', encoding='utf-8') as f:
    c = f.read()

# 1. Imports
target_imp = "    actualizar_geometria_cama_en_db,\n    RUTA_SHAREPOINT_SIEMBRAS"
repl_imp = "    actualizar_geometria_cama_en_db,\n    ARCHIVO_EJECUCION_REAL_SIEMBRA_DETALLE,\n    RUTA_SHAREPOINT_SIEMBRAS"
assert target_imp in c, "target_imp not found"
c = c.replace(target_imp, repl_imp, 1)

# 2. Card text
target_card1 = '<b style="font-size: 0.95rem; color: #1E293B;">{meta_pl_var:,d} pl.</b>'
repl_card1 = '<b style="font-size: 0.95rem; color: #1E293B;">{meta_pl_var:,d} pl. <small style="color: #64748B;">({meta_camas_var} c.)</small></b>'

target_card2 = '<b style="font-size: 0.95rem; color: #0070F2;">{pl_ejec_var:,d} pl. ({camas_ejec_var} camas)</b>'
repl_card2 = '<b style="font-size: 0.95rem; color: #0070F2;">{pl_ejec_var:,d} pl. <small style="color: #64748B;">({pct_var_cumpl:.1f}%)</small></b>'

assert target_card1 in c, "target_card1 not found"
assert target_card2 in c, "target_card2 not found"
c = c.replace(target_card1, repl_card1, 1)
c = c.replace(target_card2, repl_card2, 1)

with open('app/ui/siembra_ui.py', 'w', encoding='utf-8') as f:
    f.write(c)

print("Warnings fixed successfully!")

