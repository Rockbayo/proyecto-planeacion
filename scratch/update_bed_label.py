with open('app/services/siembra_service.py', 'r', encoding='utf-8') as f:
    text = f.read()

old_label = 'badge = "🟢 Libre" if estado == "Libre" else f"⚠️ Parcial ({saldo_cort:.1f}/{cap_cort:.1f} cort.)"\n            item_disp = dict(item)\n            item_disp[\'label\'] = f"{b_str}-{c_str}-{l_str} — {badge}"'
new_label = 'estado_txt = "Libre" if estado == "Libre" else f"Parcial ({saldo_cort:.1f}/{cap_cort:.1f} cort.)"\n            item_disp = dict(item)\n            item_disp[\'label\'] = f"{b_str}-{c_str}-{l_str} ({estado_txt})"'

assert old_label in text, "old_label not found in siembra_service.py"
text = text.replace(old_label, new_label, 1)

with open('app/services/siembra_service.py', 'w', encoding='utf-8') as f:
    f.write(text)

print("siembra_service.py bed label updated!")

