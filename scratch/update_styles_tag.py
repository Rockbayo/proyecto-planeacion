with open('app/ui/styles.py', 'r', encoding='utf-8') as f:
    text = f.read()

target = """/* Pastillas / Chips de MultiSelect estilo Fiori Horizon */
div[data-baseweb="tag"] {
    background-color: #EFF6FF !important;
    border: 1px solid #BFDBFE !important;
    border-radius: 16px !important;
    padding: 2px 10px !important;
    margin: 2px 4px 2px 0 !important;
    box-shadow: none !important;
    height: 28px !important;
    display: inline-flex !important;
    align-items: center !important;
}

div[data-baseweb="tag"] span {
    color: #1D4ED8 !important;
    font-size: 0.82rem !important;
    font-weight: 600 !important;
    line-height: 1 !important;
}

div[data-baseweb="tag"] [role="button"],
div[data-baseweb="tag"] button,
div[data-baseweb="tag"] svg {
    color: #64748B !important;
    margin-left: 4px !important;
    border: none !important;
    background: transparent !important;
    border-radius: 50% !important;
    padding: 0 !important;
    width: 14px !important;
    height: 14px !important;
    cursor: pointer !important;
    transition: color 0.15s ease !important;
}

div[data-baseweb="tag"] [role="button"]:hover,
div[data-baseweb="tag"] button:hover {
    color: #EF4444 !important;
    background-color: rgba(239, 68, 68, 0.1) !important;
}"""

replacement = """/* Pastillas / Chips de MultiSelect estilo Fiori Horizon Sobrio (Sin saturación) */
div[data-baseweb="tag"],
span[data-baseweb="tag"],
[data-testid="stMultiSelect"] [data-baseweb="tag"],
[data-testid="stMultiSelect"] span[data-baseweb="tag"] {
    background-color: #F1F5F9 !important;
    border: 1px solid #CBD5E1 !important;
    border-radius: 6px !important;
    padding: 3px 8px !important;
    margin: 2px 4px 2px 0 !important;
    box-shadow: none !important;
    height: auto !important;
    min-height: 26px !important;
    display: inline-flex !important;
    align-items: center !important;
}

div[data-baseweb="tag"] span,
span[data-baseweb="tag"] span,
[data-testid="stMultiSelect"] [data-baseweb="tag"] span {
    color: #1E293B !important;
    font-size: 0.82rem !important;
    font-weight: 600 !important;
    line-height: 1.2 !important;
}

div[data-baseweb="tag"] [role="button"],
div[data-baseweb="tag"] button,
div[data-baseweb="tag"] svg,
span[data-baseweb="tag"] [role="button"],
span[data-baseweb="tag"] button,
span[data-baseweb="tag"] svg {
    color: #64748B !important;
    fill: #64748B !important;
    margin-left: 6px !important;
    border: none !important;
    background: transparent !important;
    border-radius: 4px !important;
    padding: 1px !important;
    width: 14px !important;
    height: 14px !important;
    cursor: pointer !important;
    transition: all 0.15s ease !important;
}

div[data-baseweb="tag"] [role="button"]:hover,
div[data-baseweb="tag"] button:hover,
span[data-baseweb="tag"] [role="button"]:hover,
span[data-baseweb="tag"] button:hover {
    color: #DC2626 !important;
    fill: #DC2626 !important;
    background-color: #FEE2E2 !important;
}"""

assert target in text, "Target tag block not found"
text = text.replace(target, replacement, 1)

with open('app/ui/styles.py', 'w', encoding='utf-8') as f:
    f.write(text)

print("styles.py tag block updated!")

