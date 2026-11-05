import sys
import os
import pandas as pd
import sqlite3
from datetime import date, timedelta

sys.path.insert(0, r"c:\Users\oscar.robayo\Proyecto_planeacion")
from app.services.mva_service import iso_add_weeks, generar_plan_mva
from app.services.forecast_service import isocalendar_to_string
from app.ui.pedido_ui import sumar_semanas_iso

print("=== PRUEBA 6.1: CRONOLOGÍA LOGÍSTICA DE TIEMPOS ===")
# Siembra = Pedido + 4 semanas
# Recepción = Siembra - 4 semanas
# Enraizamiento = Siembra - 3 semanas
test_semanas = ["202645", "202652", "202701", "202702", "202716"]
for s in test_semanas:
    s_siem = iso_add_weeks(s, 4)
    s_enr = iso_add_weeks(s_siem, -3)
    s_rec = iso_add_weeks(s_siem, -4)
    print(f"Semana Pedido: {s} -> Siembra: {s_siem} -> Enraizamiento: {s_enr} -> Recepción: {s_rec} (Coincide con Pedido: {s == s_rec})")

print("\n=== PRUEBA 6.2: FILTRO ANTI-TOTALES EN PEDIDOS ===")
# Verificar cómo generar_plan_mva lee PedidoConsolidado_master.xlsx o PedidoConsolidado (1).xlsx
master_file = "PedidoConsolidado_master.xlsx"
if os.path.exists(master_file):
    df_m = pd.read_excel(master_file)
    print(f"Filas brutas en {master_file}: {len(df_m)}")
    # Filtrar
    has_total = df_m['Variedad'].astype(str).str.strip().str.lower().isin(['total']) | df_m['Flor'].astype(str).str.strip().str.lower().isin(['total'])
    print(f"Filas con 'Total' en Variedad/Flor: {has_total.sum()}")
    df_mva = generar_plan_mva(master_file, week_is="Pedido")
    print(f"Filas resultantes en generar_plan_mva: {len(df_mva)}")
    print(f"¿Alguna variedad resultante es 'Total'?: {'TOTAL' in df_mva['Variedad'].str.upper().values}")

print("\n=== PRUEBA 6.3: ESTADO DE PEDIDOS CONSOLIDADOS EN SQLITE ===")
conn = sqlite3.connect('data/planeacion.db')
c = conn.cursor()
c.execute("SELECT count(*) FROM pedidos_consolidados")
count_ped = c.fetchone()[0]
print(f"Registros en tabla SQLite 'pedidos_consolidados': {count_ped}")
if count_ped > 0:
    c.execute("SELECT semana_pedido, sum(esquejes) FROM pedidos_consolidados GROUP BY semana_pedido ORDER BY semana_pedido LIMIT 10")
    print("Muestra semanal en SQLite:")
    for r in c.fetchall():
        print(f"  Semana {r[0]}: {r[1]:,.0f} esquejes")

