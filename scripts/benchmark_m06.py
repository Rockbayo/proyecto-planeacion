import sys
import os
sys.path.insert(0, os.path.abspath("."))
import time
import sqlite3
import pandas as pd
import app.services.mva_service as mva
from app.core.database import SessionLocal

db = SessionLocal()

print("=== LATENCY BENCHMARKS ===")
# 1. generar_forecast_3_tramos
t0 = time.perf_counter()
fc = mva.generar_forecast_3_tramos(db, horizonte_semanas=24)
t1 = time.perf_counter()
cold_fc = (t1 - t0) * 1000

t0 = time.perf_counter()
fc2 = mva.generar_forecast_3_tramos(db, horizonte_semanas=24)
t1 = time.perf_counter()
warm_fc = (t1 - t0) * 1000

print(f"generar_forecast_3_tramos (24 sem): Cold = {cold_fc:.2f} ms | Warm = {warm_fc:.2f} ms | Rows: {len(fc)}")

# 2. SQLite queries for M06 tables
conn = sqlite3.connect("data/planeacion.db")
t0 = time.perf_counter()
df_ped = pd.read_sql("SELECT * FROM pedidos_consolidados", conn)
t1 = time.perf_counter()
lat_ped = (t1 - t0) * 1000

t0 = time.perf_counter()
df_dist = pd.read_sql("SELECT * FROM distribucion_mva", conn)
t1 = time.perf_counter()
lat_dist = (t1 - t0) * 1000

t0 = time.perf_counter()
df_ft = pd.read_sql("SELECT * FROM fast_track_mva", conn)
t1 = time.perf_counter()
lat_ft = (t1 - t0) * 1000

t0 = time.perf_counter()
df_plan = pd.read_sql("SELECT * FROM plan_aprobado", conn)
t1 = time.perf_counter()
lat_plan = (t1 - t0) * 1000

print(f"Query pedidos_consolidados ({len(df_ped)} rows): {lat_ped:.2f} ms")
print(f"Query distribucion_mva ({len(df_dist)} rows): {lat_dist:.2f} ms")
print(f"Query fast_track_mva ({len(df_ft)} rows): {lat_ft:.2f} ms")
print(f"Query plan_aprobado ({len(df_plan)} rows): {lat_plan:.2f} ms")

print("\n=== RECONCILIACIÓN MATEMÁTICA CON DASHBOARD M01 ===")
df_canc_db = pd.read_sql("SELECT count(id) as c, sum(esquejes_a_cancelar) as esq, sum(camas_a_cancelar) as cam FROM cancelaciones_sop WHERE estado='VIGENTE'", conn)
df_ext_db = pd.read_sql("SELECT count(id) as c, sum(esquejes) as esq, sum(camas_5200) as cam FROM pedidos_extemporaneos_sop WHERE estado='VIGENTE'", conn)
print(f"Cancelaciones SOP (SQLite): {df_canc_db['c'].values[0]} filas | {int(df_canc_db['cam'].values[0])} camas | {int(df_canc_db['esq'].values[0]):,} esquejes")
print(f"Extemporáneos SOP (SQLite): {df_ext_db['c'].values[0]} filas | {int(df_ext_db['cam'].values[0])} camas | {int(df_ext_db['esq'].values[0]):,} esquejes")
net_cam_db = int(df_ext_db['cam'].values[0]) - int(df_canc_db['cam'].values[0])
net_esq_db = int(df_ext_db['esq'].values[0]) - int(df_canc_db['esq'].values[0])
print(f"Balance Neto S&OP (SQLite): {net_cam_db:+d} camas | {net_esq_db:+,} esquejes")

conn.close()
db.close()
