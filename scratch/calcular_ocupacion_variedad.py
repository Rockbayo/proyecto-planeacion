import sys
import os
import pandas as pd
import sqlite3
from datetime import date, timedelta

sys.path.insert(0, r"c:\Users\oscar.robayo\Proyecto_planeacion")
from app.services.forecast_service import isocalendar_to_string

conn = sqlite3.connect('data/planeacion.db')

# 1. Leer pedido
excel_path = 'PedidoConsolidado (1).xlsx'
df_raw = pd.read_excel(excel_path)
df_clean = df_raw[
    df_raw['Variedad'].notna() &
    (df_raw['Variedad'].astype(str).str.strip().str.upper() != 'TOTAL') &
    (df_raw['Color'].astype(str).str.strip().str.upper() != 'TOTAL')
].copy()

# Identificar columnas de semanas (ej: '202701', 'S202701', o enteros 202701)
week_cols = [c for c in df_clean.columns if str(c).startswith('202') or str(c).startswith('S202')]

# 2. Leer catálogo de variedades de la BD
df_vars = pd.read_sql("""
    SELECT id, nombre, flor, color, dia_inicio, dia_pico, 
           c1, c2, c3, c4, c5, c6, c7, c8, c9, c10, c11, c12, c13, c14, c15 
    FROM variedades
""", conn)
df_vars['nombre_upper'] = df_vars['nombre'].astype(str).str.strip().str.upper()

# Diccionario de variedades: {nombre_upper: (dia_inicio, semanas_cosecha, ciclo_dias)}
var_info = {}
for _, r in df_vars.iterrows():
    c_cols = [f'c{i}' for i in range(1, 16)]
    # Duración de cosecha en semanas: última semana con c_i > 0
    last_week_with_prod = 0
    for idx, col in enumerate(c_cols, start=1):
        if r[col] is not None and r[col] > 0:
            last_week_with_prod = idx
    
    # Si no tiene curvas definidas, el estándar de flor cortada en clavel/crisantemo es 2 semanas de corte
    semanas_cosecha = last_week_with_prod if last_week_with_prod > 0 else 2
    
    dia_ini = int(r['dia_inicio']) if pd.notna(r['dia_inicio']) and r['dia_inicio'] > 0 else 77
    
    # Ciclo total fenológico = dia_inicio + (semanas_cosecha * 7)
    # Por ejemplo, si dia_inicio es 70 y cosecha dura 2 semanas (14 días), ciclo total = 84 días (12 semanas)
    ciclo_fenologico_dias = dia_ini + (semanas_cosecha * 7)
    
    # El usuario especifica:
    # "el ciclo maximo esperado es de 13 semanas + 3 dias de preparacion de camas verificacalo asi"
    # "ocupacion por variedad sembrada (ciclo total de la variedad + 3 dias de preparacion)"
    # 13 semanas = 91 días. Max esperado = 91 días de ciclo de variedad + 3 días prep = 94 días.
    ciclo_acotado = min(91, ciclo_fenologico_dias)
    dias_ocupacion_cama = ciclo_acotado + 3
    
    var_info[r['nombre_upper']] = {
        'dia_inicio': dia_ini,
        'semanas_cosecha': semanas_cosecha,
        'ciclo_fenologico_dias': ciclo_fenologico_dias,
        'ciclo_acotado_dias': ciclo_acotado,
        'dias_ocupacion_cama': dias_ocupacion_cama,
        'semanas_cama': (dias_ocupacion_cama + 6) // 7 # redondeo hacia arriba en semanas de calendario
    }

print(f"Total variedades registradas en DB: {len(var_info)}")

# Verificar cuántas variedades del pedido hacen match
matches = 0
unmatched = []
detalles_variedades_pedido = {}

for v in df_clean['Variedad'].unique():
    v_str = str(v).strip().upper()
    if v_str in var_info:
        matches += 1
        detalles_variedades_pedido[v_str] = var_info[v_str]
    else:
        # Fallback si no está en catálogo: 11 semanas fenológicas + 2 semanas cosecha = 13 semanas max + 3 días
        detalles_variedades_pedido[v_str] = {
            'dia_inicio': 77,
            'semanas_cosecha': 2,
            'ciclo_fenologico_dias': 91,
            'ciclo_acotado_dias': 91,
            'dias_ocupacion_cama': 94,
            'semanas_cama': 14
        }
        unmatched.append(v_str)

print(f"Variedades en Pedido: {len(df_clean['Variedad'].unique())}. Matches directos: {matches}, Sin match (default 13w+3d): {len(unmatched)}")
if unmatched:
    print(f"Variedades sin match: {unmatched[:5]}")

# Mostrar muestra de ciclos calculados por variedad
sample_df = pd.DataFrame([
    {
        'Variedad': k,
        'Dia Inicio': v['dia_inicio'],
        'Sem Cosecha': v['semanas_cosecha'],
        'Ciclo Variedad (días)': v['ciclo_acotado_dias'],
        'Ciclo Variedad (semanas)': round(v['ciclo_acotado_dias']/7, 1),
        'Ocupación Cama (+3d prep)': v['dias_ocupacion_cama'],
        'Semanas en Cama': v['semanas_cama']
    }
    for k, v in list(detalles_variedades_pedido.items())[:15]
])
print("\n--- MUESTRA DE CICLOS POR VARIEDAD ---")
print(sample_df.to_string(index=False))

