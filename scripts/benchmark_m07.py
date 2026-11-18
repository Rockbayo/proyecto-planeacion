import sys
import os
sys.path.insert(0, os.path.abspath("."))
import time
import sqlite3
import pandas as pd
from app.core.database import SessionLocal
import app.services.curvas_service as cs
import app.services.variedades_inv_service as vis

db = SessionLocal()
conn = sqlite3.connect("data/planeacion.db")

print("=== LATENCY BENCHMARKS M07 ===")
# 1. obtener_historico_curvas_df
t0 = time.perf_counter()
df_hc = cs.obtener_historico_curvas_df(db=db)
t1 = time.perf_counter()
cold_hc = (t1 - t0) * 1000

t0 = time.perf_counter()
df_hc2 = cs.obtener_historico_curvas_df(db=db)
t1 = time.perf_counter()
warm_hc = (t1 - t0) * 1000
print(f"obtener_historico_curvas_df: Cold = {cold_hc:.2f} ms | Warm = {warm_hc:.2f} ms | Rows: {len(df_hc)}")

# 2. inicializar_datos_variedades_inv y sabanas
t0 = time.perf_counter()
df_inv = vis.inicializar_datos_variedades_inv()
t1 = time.perf_counter()
cold_inv = (t1 - t0) * 1000

t0 = time.perf_counter()
df_inv2 = vis.inicializar_datos_variedades_inv()
t1 = time.perf_counter()
warm_inv = (t1 - t0) * 1000
print(f"inicializar_datos_variedades_inv: Cold = {cold_inv:.2f} ms | Warm = {warm_inv:.2f} ms | Rows: {len(df_inv)}")

t0 = time.perf_counter()
df_desb, df_arr = vis.obtener_sabanas_labores_semanales(db, semana_target=47, anio_target=2026)
t1 = time.perf_counter()
print(f"obtener_sabanas_labores_semanales (S202647): {(t1-t0)*1000:.2f} ms | Desbotone rows: {len(df_desb)} | Arranques rows: {len(df_arr)}")

# 3. Consultas directas SQLite
t0 = time.perf_counter()
df_sql_hc = pd.read_sql("SELECT * FROM historico_curvas", conn)
t1 = time.perf_counter()
print(f"Query historico_curvas ({len(df_sql_hc)} rows): {(t1-t0)*1000:.2f} ms")

t0 = time.perf_counter()
df_sql_dl = pd.read_sql("SELECT * FROM datalake_ejecuciones", conn)
t1 = time.perf_counter()
print(f"Query datalake_ejecuciones ({len(df_sql_dl)} rows): {(t1-t0)*1000:.2f} ms")

t0 = time.perf_counter()
df_sql_v = pd.read_sql("SELECT * FROM variedades", conn)
t1 = time.perf_counter()
print(f"Query variedades ({len(df_sql_v)} rows): {(t1-t0)*1000:.2f} ms")

print("\n=== TRAZA MATEMÁTICA FENOLÓGICA Y LABORES DE CULTIVO ===")
# Ciclos y curvas de cosecha
print(f"Columnas en historico_curvas: {[c for c in df_sql_hc.columns if 'dia' in c or 'corte' in c or 'pico' in c or 'aprov' in c or 'c' in c][:12]}")
# Desbotone y arranques en siembras activas
df_siem = pd.read_sql("SELECT count(*), sum(plantas_sembradas) FROM siembras WHERE estado='EN_PRODUCCION'", conn)
print(f"Siembras en Producción: {df_siem.iloc[0, 0]} lotes | {int(df_siem.iloc[0, 1]):,} plantas sembradas")

conn.close()
db.close()
