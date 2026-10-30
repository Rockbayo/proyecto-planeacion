with open('app/ui/styles.py', 'r', encoding='utf-8') as f:
    text = f.read()

# 1. Restore and configure header[data-testid="stHeader"]
old_h1 = """/* Cabezote nativo de Streamlit ocultado para usar el Shellbar institucional */
header[data-testid="stHeader"] {
    display: none !important;
    height: 0 !important;
    min-height: 0 !important;
    padding: 0 !important;
    margin: 0 !important;
    opacity: 0 !important;
    visibility: hidden !important;
    pointer-events: none !important;
}"""

new_h1 = """/* Cabezote Superior Fijo Institucional SAP Shellbar (Siempre en la parte superior) */
header[data-testid="stHeader"] {
    background-color: #1D2D3E !important;
    background: linear-gradient(180deg, #1D2D3E 0%, #15222E 100%) !important;
    border-bottom: 2px solid #0057D2 !important;
    box-shadow: 0 2px 8px rgba(0, 0, 0, 0.28) !important;
    height: 3.6rem !important;
    min-height: 3.6rem !important;
    z-index: 99990 !important;
    position: fixed !important;
    top: 0 !important;
    left: 0 !important;
    right: 0 !important;
}"""

assert old_h1 in text, "old_h1 not found in styles.py"
text = text.replace(old_h1, new_h1, 1)

# 2. Update the banner styling so it renders directly inside the fixed header area
old_banner_css = """/* Contenedor principal de la aplicación: eliminar padding superior excesivo */
.main .block-container,
[data-testid="stAppViewContainer"] .block-container {
    padding-top: 0rem !important;
    padding-bottom: 2rem !important;
    max-width: 100% !important;
}

/* Cabezote Azul Unificado Institucional (Único, Fijo en top: 0 y siempre visible al hacer scroll) */
.fiori-unified-shell-banner {
    position: sticky !important;
    top: 0 !important;
    left: 0 !important;
    right: 0 !important;
    width: calc(100% + 2rem) !important;
    z-index: 999999 !important;
    background: linear-gradient(180deg, #1D2D3E 0%, #14212E 100%) !important;
    border-bottom: 2px solid #0057D2 !important;
    box-shadow: 0 3px 10px rgba(0, 0, 0, 0.35) !important;
    padding: 10px 24px !important;
    margin: 0 -1rem 1.25rem -1rem !important;
    display: flex !important;
    justify-content: space-between !important;
    align-items: center !important;
    gap: 16px !important;
}"""

new_banner_css = """/* Contenedor principal: dejar espacio exacto para el cabezote fijo superior */
.main .block-container,
[data-testid="stAppViewContainer"] .block-container,
.stMainBlockContainer {
    padding-top: 4.2rem !important;
    padding-bottom: 2rem !important;
    max-width: 100% !important;
}

/* Cabezote Fijo Superior: Se posiciona exactamente dentro del cabezote azul superior (top: 0)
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

assert old_banner_css in text, "old_banner_css not found in styles.py"
text = text.replace(old_banner_css, new_banner_css, 1)

with open('app/ui/styles.py', 'w', encoding='utf-8') as f:
    f.write(text)

print("styles.py updated with position: fixed header inside stHeader!")
