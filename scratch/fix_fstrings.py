with open('app/ui/siembra_ui.py', 'r', encoding='utf-8') as f:
    text = f.read()

target1 = 'f"📋 **Valores Registrados en Base de Datos:'
repl1 = '"📋 **Valores Registrados en Base de Datos:'
target2 = 'f"💡 **Valores Estándar del Bloque:'
repl2 = '"💡 **Valores Estándar del Bloque:'

assert target1 in text, "target1 not found"
assert target2 in text, "target2 not found"

text = text.replace(target1, repl1, 1).replace(target2, repl2, 1)

with open('app/ui/siembra_ui.py', 'w', encoding='utf-8') as f:
    f.write(text)

print("Fixed f-string placeholders!")

