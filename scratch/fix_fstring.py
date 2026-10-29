with open('app/ui/siembra_ui.py', 'r', encoding='utf-8') as f:
    c = f.read()

c2 = c.replace('f"➕ Asignar Cama"', '"➕ Asignar Cama"')

with open('app/ui/siembra_ui.py', 'w', encoding='utf-8') as f:
    f.write(c2)

print('Fixed f-string successfully')

