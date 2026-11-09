import sys
sys.path.insert(0, '.')
from app.ui.styles import render_fiori_status_band
items = [
    '📋 <b>Meta Plano:</b> 367,083 esq.',
    '❄️ <b>Cuarto Frío:</b> 97,243 esq.',
    '🚚 <b>Recepción:</b> 367,083 esq.',
    "⚖️ <b>Saldo Neto:</b> <span style='font-weight: 700; color: #047857;'>+0 esq. (100.0% cob.)</span>"
]
render_fiori_status_band(items)
print("SUCCESS!")
