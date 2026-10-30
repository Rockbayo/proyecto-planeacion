with open('app/ui/styles.py', 'r', encoding='utf-8') as f:
    text = f.read()

target = """/* Cabezote Fijo Superior: Se posiciona exactamente dentro del cabezote azul superior (top: 0)
   permanece 100% fijo cuando la página se desplaza (scroll) */
.fiori-unified-shell-banner {
    position: fixed !important;
    top: 0 !important;
    left: 0 !important;
    right: 0 !important;
    width: 100% !important;
    height: 3.6rem !important;
    z-index: 999999 !important;
    background: transparent !important;
    padding: 0 1.5rem !important;
    margin: 0 !important;
    display: flex !important;
    justify-content: space-between !important;
    align-items: center !important;
    gap: 16px !important;
    box-sizing: border-box !important;
    pointer-events: auto !important;
}

/* Cuando el sidebar está expandido, desplazar el contenido del header para no pisar el menú */
[data-testid="stSidebar"][aria-expanded="true"] ~ [data-testid="stMain"] .fiori-unified-shell-banner,
[data-testid="stAppViewContainer"]:has([data-testid="stSidebar"][aria-expanded="true"]) .fiori-unified-shell-banner {
    left: 0 !important;
}"""

replacement = """/* Cabezote Fijo Superior: Se posiciona exactamente dentro del cabezote azul superior (top: 0)
   permanece 100% fijo cuando la página se desplaza (scroll) */
.fiori-unified-shell-banner {
    position: fixed !important;
    top: 0 !important;
    left: 0 !important;
    right: 0 !important;
    width: 100% !important;
    height: 3.6rem !important;
    z-index: 999999 !important;
    background: transparent !important;
    padding: 0 4.5rem 0 3.8rem !important;
    margin: 0 !important;
    display: flex !important;
    justify-content: space-between !important;
    align-items: center !important;
    gap: 16px !important;
    box-sizing: border-box !important;
    pointer-events: none !important;
}

.fiori-unified-shell-banner * {
    pointer-events: auto !important;
}

/* Cuando el sidebar de Streamlit está expandido (ancho ~21rem / 336px) */
[data-testid="stSidebar"][aria-expanded="true"] ~ [data-testid="stMain"] .fiori-unified-shell-banner,
[data-testid="stAppViewContainer"]:has([data-testid="stSidebar"][aria-expanded="true"]) .fiori-unified-shell-banner {
    left: 21rem !important;
    width: calc(100% - 21rem) !important;
    padding-left: 1.5rem !important;
}"""

assert target in text, "target block not found in styles.py"
text = text.replace(target, replacement, 1)

with open('app/ui/styles.py', 'w', encoding='utf-8') as f:
    f.write(text)

print("styles.py padding updated!")
