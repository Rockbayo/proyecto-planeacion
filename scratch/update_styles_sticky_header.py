with open('app/ui/styles.py', 'r', encoding='utf-8') as f:
    text = f.read()

# Replace the first header[data-testid="stHeader"] block
h1_target = """header[data-testid="stHeader"] {

    background-color: var(--sap-shell-bg) !important;

    border-bottom: 1px solid rgba(255, 255, 255, 0.1) !important;

    height: 3.5rem !important;

}"""

h1_repl = """/* Cabezote nativo de Streamlit ocultado para usar el Shellbar institucional */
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

if h1_target in text:
    text = text.replace(h1_target, h1_repl, 1)
    print("Replaced h1_target successfully")
else:
    print("Notice: h1_target not found exactly")

# Now update the second block around fiori-unified-shell-banner
target_banner_block = """/* Ajustar el header nativo de Streamlit para que no compita y funcione como base */
header[data-testid="stHeader"] {
    background-color: var(--sap-shell-bg) !important;
    border-bottom: 1px solid rgba(255, 255, 255, 0.12) !important;
    height: 3.2rem !important;
    z-index: 99990 !important;
}

/* Banner Fiori Horizon Unificado y Sticky */
.fiori-unified-shell-banner {
    position: sticky !important;
    top: 3.2rem !important;
    z-index: 99980 !important;
    background: linear-gradient(180deg, #1D2D3E 0%, #162433 100%) !important;
    border-bottom: 2px solid #0057D2 !important;
    box-shadow: 0 4px 12px rgba(10, 20, 30, 0.25) !important;
    padding: 8px 18px !important;
    margin: -1rem -1rem 1rem -1rem !important;
    border-radius: 0 0 8px 8px !important;
    display: flex !important;
    justify-content: space-between !important;
    align-items: center !important;
    flex-wrap: wrap !important;
    gap: 10px !important;
}"""

repl_banner_block = """/* Contenedor principal de la aplicación: eliminar padding superior excesivo */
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

if target_banner_block in text:
    text = text.replace(target_banner_block, repl_banner_block, 1)
    print("Replaced target_banner_block successfully")
else:
    print("Notice: target_banner_block not found exactly")

with open('app/ui/styles.py', 'w', encoding='utf-8') as f:
    f.write(text)

print("styles.py saved!")

