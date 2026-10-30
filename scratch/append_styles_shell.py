with open('app/ui/styles.py', 'r', encoding='utf-8') as f:
    text = f.read()

# Add CSS for .fiori-unified-shell-banner
shell_banner_css = """
/* ====================================================================
   CABEZOTE SUPERIOR INTEGRADO Y FIJO AL HACER SCROLL (UNIFIED SHELLBAR)
   Aprovecha el cabezote azul corporativo y mantiene visible el header
   ==================================================================== */

/* Ajustar el header nativo de Streamlit para que no compita y funcione como base */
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
}

.fiori-shell-content-left {
    display: flex !important;
    flex-direction: column !important;
    gap: 2px !important;
    min-width: 0 !important;
    flex: 1 1 auto !important;
}

.fiori-shell-breadcrumb {
    font-size: 0.68rem !important;
    font-weight: 700 !important;
    text-transform: uppercase !important;
    letter-spacing: 0.06em !important;
    color: #94A3B8 !important;
    line-height: 1 !important;
}

.fiori-shell-title-row {
    display: flex !important;
    align-items: center !important;
    gap: 8px !important;
    flex-wrap: wrap !important;
}

.fiori-shell-page-title {
    font-size: 1.22rem !important;
    font-weight: 800 !important;
    color: #FFFFFF !important;
    letter-spacing: -0.01em !important;
    line-height: 1.2 !important;
}

.fiori-shell-subtitle-sep {
    color: #64748B !important;
    font-size: 0.90rem !important;
}

.fiori-shell-subtitle-text {
    font-size: 0.82rem !important;
    color: #CBD5E1 !important;
    line-height: 1.2 !important;
    white-space: nowrap !important;
    overflow: hidden !important;
    text-overflow: ellipsis !important;
    max-width: 600px !important;
}

.fiori-shell-content-right {
    display: flex !important;
    align-items: center !important;
    gap: 8px !important;
    flex-shrink: 0 !important;
}

.fiori-shell-week-badge {
    background-color: rgba(0, 87, 210, 0.25) !important;
    color: #93C5FD !important;
    border: 1px solid rgba(147, 197, 253, 0.4) !important;
    font-weight: 600 !important;
    font-size: 0.76rem !important;
    padding: 3px 9px !important;
    border-radius: 4px !important;
}

.fiori-shell-status-badge {
    font-weight: 600 !important;
    font-size: 0.76rem !important;
    padding: 3px 9px !important;
    border-radius: 4px !important;
}
"""

text = text + "\n" + shell_banner_css

with open('app/ui/styles.py', 'w', encoding='utf-8') as f:
    f.write(text)

print("styles.py updated with unified shell banner CSS!")

