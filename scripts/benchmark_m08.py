import time
import os
import sys
sys.path.insert(0, os.getcwd())
import sqlite3
import pandas as pd
from app.core.database import SessionLocal
from app.services.produccion_service import obtener_resumen_plan_vigente

db = SessionLocal()

print("--- BENCHMARK MÓDULO 8: COMITÉ Y ACTAS S&OP ---")

# 1. obtener_resumen_plan_vigente Cold / Warm
t0 = time.perf_counter()
res_cold = obtener_resumen_plan_vigente(db=db)
t_cold = (time.perf_counter() - t0) * 1000

t0 = time.perf_counter()
res_warm = obtener_resumen_plan_vigente(db=db)
t_warm = (time.perf_counter() - t0) * 1000

print(f"obtener_resumen_plan_vigente (Cold): {t_cold:.2f} ms")
print(f"obtener_resumen_plan_vigente (Warm): {t_warm:.2f} ms")
print(f"Plan activo: {res_cold.get('activo')}, Semanas: {res_cold.get('num_semanas')}, Total Pedidos: {res_cold.get('total_pedidos'):,.0f}")

# 2. Consultas SQLite directas
conn = sqlite3.connect('data/planeacion.db')

queries = [
    ("plan_aprobado", "SELECT * FROM plan_aprobado"),
    ("plan_aprobado_detallado", "SELECT * FROM plan_aprobado_detallado"),
    ("distribucion_mva", "SELECT * FROM distribucion_mva"),
    ("fast_track_mva", "SELECT * FROM fast_track_mva"),
    ("actas_sop", "SELECT * FROM actas_sop"),
    ("actas_sop_compromisos", "SELECT * FROM actas_sop_compromisos")
]

for name, q in queries:
    t0 = time.perf_counter()
    df = pd.read_sql_query(q, conn)
    t = (time.perf_counter() - t0) * 1000
    print(f"Query {name}: {t:.2f} ms ({len(df)} registros)")

# 3. Comparativa con archivo CSV físico si existe
if os.path.exists("Plan_Aprobado.csv"):
    t0 = time.perf_counter()
    df_csv = pd.read_csv("Plan_Aprobado.csv")
    t_csv = (time.perf_counter() - t0) * 1000
    print(f"Lectura física Plan_Aprobado.csv: {t_csv:.2f} ms ({len(df_csv)} registros)")

conn.close()
db.close()
