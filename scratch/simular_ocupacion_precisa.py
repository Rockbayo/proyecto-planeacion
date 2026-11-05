import sys
import os
import pandas as pd
import numpy as np
import sqlite3
from datetime import date, timedelta

sys.path.insert(0, r"c:\Users\oscar.robayo\Proyecto_planeacion")
from app.services.forecast_service import isocalendar_to_string
from app.services.mva_service import iso_add_weeks

# Constantes del negocio
CAPACIDAD_CAMAS_COMERCIALES = 1120.0  # 1,120 camas comerciales post-transición (62,212 m2)
CAPACIDAD_CAMAS_PREVIA = 1168.0

conn = sqlite3.connect('data/planeacion.db')

# 1. Catálogo maestro de variedades con ciclos específicos
df_vars = pd.read_sql("""
    SELECT id, nombre, flor, color, dia_inicio, dia_pico,
           c1, c2, c3, c4, c5, c6, c7, c8, c9, c10, c11, c12, c13, c14, c15
    FROM variedades
""", conn)
df_vars['nombre_upper'] = df_vars['nombre'].astype(str).str.strip().str.upper()

dict_variedades = {}
for _, r in df_vars.iterrows():
    c_cols = [f'c{i}' for i in range(1, 16)]
    last_c = 0
    for idx, col in enumerate(c_cols, 1):
        if r[col] is not None and r[col] > 0:
            last_c = idx
    sem_cosecha = last_c if last_c > 0 else 2
    dias_cosecha = sem_cosecha * 7
    dia_ini = int(r['dia_inicio']) if pd.notna(r['dia_inicio']) and r['dia_inicio'] > 0 else 77
    ciclo_bruto = dia_ini + dias_cosecha
    # Regla: ciclo máximo esperado de 13 semanas (91 días) + 3 días de preparación
    ciclo_acotado = min(91, ciclo_bruto)
    dias_cama = ciclo_acotado + 3
    
    dict_variedades[r['nombre_upper']] = {
        'dia_inicio': dia_ini,
        'semanas_cosecha': sem_cosecha,
        'dias_cosecha': dias_cosecha,
        'ciclo_variedad_dias': ciclo_acotado,
        'ciclo_semanas': round(ciclo_acotado / 7.0, 2),
        'dias_ocupacion_total': dias_cama, # variedad + 3 días
        'semanas_en_cama': (dias_cama + 6) // 7
    }

# 2. Leer archivo de pedido sin vicios (filtrar fila Total)
df_raw = pd.read_excel('PedidoConsolidado (1).xlsx')
df_clean = df_raw[
    df_raw['Variedad'].notna() &
    (df_raw['Variedad'].astype(str).str.strip().str.upper() != 'TOTAL') &
    (df_raw['Color'].astype(str).str.strip().str.upper() != 'TOTAL')
].copy()

cols_semanas = [c for c in df_clean.columns if str(c).startswith('S202') or str(c).startswith('202')]

# Despivotar pedido
df_melt = pd.melt(
    df_clean,
    id_vars=['Variedad', 'Color', 'Flor'] if 'Flor' in df_clean.columns else ['Variedad', 'Color'],
    value_vars=cols_semanas,
    var_name='Semana_Pedido_Raw',
    value_name='Esquejes'
)
df_melt = df_melt[df_melt['Esquejes'] > 0].copy()
df_melt['Semana_Pedido'] = df_melt['Semana_Pedido_Raw'].astype(str).str.replace('S', '')
df_melt['Semana_Siembra'] = df_melt['Semana_Pedido'].apply(lambda s: iso_add_weeks(s, 4))
df_melt['Variedad_Clean'] = df_melt['Variedad'].astype(str).str.strip().str.upper()

# Asociar métricas de ciclo por variedad
def get_var_metric(v, key):
    if v in dict_variedades:
        return dict_variedades[v][key]
    # Fallback si no existe: 11 semanas ini + 2 cosecha = 91 días max + 3 días prep
    if key == 'dia_inicio': return 77
    if key == 'semanas_cosecha': return 2
    if key == 'dias_cosecha': return 14
    if key == 'ciclo_variedad_dias': return 91
    if key == 'ciclo_semanas': return 13.0
    if key == 'dias_ocupacion_total': return 94
    if key == 'semanas_en_cama': return 14
    return None

for k in ['dia_inicio', 'dias_cosecha', 'ciclo_variedad_dias', 'dias_ocupacion_total']:
    df_melt[k] = df_melt['Variedad_Clean'].apply(lambda v: get_var_metric(v, k))

# Fechas exactas de inicio y fin de ocupación de cama
def get_fechas(row):
    sem_s = str(row['Semana_Siembra'])
    y = int(sem_s[:4])
    w = int(sem_s[4:])
    f_ini = date.fromisocalendar(y, w, 1) # Lunes de siembra
    f_fin = f_ini + timedelta(days=int(row['dias_ocupacion_total'])) # + ciclo variedad + 3 días prep
    return pd.Series([f_ini, f_fin], index=['Fecha_Siembra', 'Fecha_Liberacion'])

df_melt[['Fecha_Siembra', 'Fecha_Liberacion']] = df_melt.apply(get_fechas, axis=1)

# 3. Analizar inventario vivo en suelo actualmente (de data/planeacion.db)
df_vivas = pd.read_sql("""
    SELECT s.id, s.variedad_id, s.fecha_siembra, s.plantas_sembradas, s.estado,
           v.nombre as variedad, v.dia_inicio
    FROM siembras s
    LEFT JOIN variedades v ON s.variedad_id = v.id
    WHERE s.estado = 'EN_PRODUCCION'
""", conn)
df_vivas['fecha_siembra'] = pd.to_datetime(df_vivas['fecha_siembra']).dt.date
df_vivas['dia_inicio_clean'] = df_vivas['dia_inicio'].fillna(77).astype(int)
df_vivas['dias_ocupacion'] = df_vivas['dia_inicio_clean'].apply(lambda d: min(91, d + 14) + 3)
df_vivas['fecha_liberacion'] = df_vivas.apply(lambda r: r['fecha_siembra'] + timedelta(days=int(r['dias_ocupacion'])), axis=1)

# 4. Generar lista de semanas calendario a evaluar (desde 202645 hasta 202735)
semanas_eval = []
d_curr = date(2026, 11, 2) # Lunes de S202645
d_end = date(2027, 8, 30)  # Fin de agosto 2027 (semana 35)
while d_curr <= d_end:
    semanas_eval.append(isocalendar_to_string(d_curr))
    d_curr += timedelta(days=7)

# Densidades a simular
densidades = {
    'Histórica_4478': 4478.0,
    'Técnica_5152': 5152.0,
    'Comercial_5200': 5200.0
}

resultados_semanales = []

for sem_str in semanas_eval:
    y = int(sem_str[:4])
    w = int(sem_str[4:])
    d_lunes = date.fromisocalendar(y, w, 1)
    d_domingo = d_lunes + timedelta(days=6)
    
    # Camas vivas ocupadas en esta semana
    # Una cama viva está ocupada si [fecha_siembra, fecha_liberacion] solapa con [d_lunes, d_domingo]
    mask_vivas = (df_vivas['fecha_siembra'] <= d_domingo) & (df_vivas['fecha_liberacion'] >= d_lunes)
    camas_vivas_activas = mask_vivas.sum()
    
    # Nuevas siembras del pedido que caen exactamente en esta semana
    mask_siembra_sem = (df_melt['Semana_Siembra'] == sem_str)
    esquejes_sembrados_sem = df_melt[mask_siembra_sem]['Esquejes'].sum()
    
    # Batches del pedido que están ACTIVOS en campo durante esta semana
    # Solape: Fecha_Siembra <= d_domingo y Fecha_Liberacion >= d_lunes
    mask_pedido_activo = (df_melt['Fecha_Siembra'] <= d_domingo) & (df_melt['Fecha_Liberacion'] >= d_lunes)
    df_activos = df_melt[mask_pedido_activo]
    
    esquejes_en_tierra = df_activos['Esquejes'].sum()
    
    # Calcular camas requeridas según cada densidad
    camas_pedido_4478 = esquejes_en_tierra / 4478.0
    camas_pedido_5152 = esquejes_en_tierra / 5152.0
    camas_pedido_5200 = esquejes_en_tierra / 5200.0
    
    # Camas nuevas sembradas esa semana
    camas_nuevas_5152 = esquejes_sembrados_sem / 5152.0
    
    total_4478 = camas_vivas_activas + camas_pedido_4478
    total_5152 = camas_vivas_activas + camas_pedido_5152
    total_5200 = camas_vivas_activas + camas_pedido_5200
    
    resultados_semanales.append({
        'Semana': sem_str,
        'Fecha_Lunes': d_lunes.strftime('%Y-%m-%d'),
        'Camas_Vivas_2026': camas_vivas_activas,
        'Esquejes_Siembra_Sem': esquejes_sembrados_sem,
        'Camas_Siembra_Sem_5152': round(camas_nuevas_5152, 1),
        'Esquejes_Activos_Tierra': esquejes_en_tierra,
        'Camas_Pedido_4478': round(camas_pedido_4478, 1),
        'Total_Camas_4478': round(total_4478, 1),
        'Pct_4478': round((total_4478 / CAPACIDAD_CAMAS_COMERCIALES) * 100, 1),
        'Camas_Pedido_5152': round(camas_pedido_5152, 1),
        'Total_Camas_5152': round(total_5152, 1),
        'Pct_5152': round((total_5152 / CAPACIDAD_CAMAS_COMERCIALES) * 100, 1),
        'Total_Camas_5200': round(total_5200, 1),
        'Pct_5200': round((total_5200 / CAPACIDAD_CAMAS_COMERCIALES) * 100, 1),
    })

df_res_sem = pd.DataFrame(resultados_semanales)

print("\n=========================================================================================")
print("  REPORTE PRECISO DE OCUPACIÓN DE CAMAS: CICLO POR VARIEDAD + 3 DÍAS DE PREPARACIÓN")
print("  Capacidad Máxima Comercial: 1,120 Camas Físicas (Post-Reducción)")
print("=========================================================================================\n")

# Mostrar período crítico de semanas (202648 a 202720)
filtro_critico = df_res_sem[(df_res_sem['Semana'] >= '202648') & (df_res_sem['Semana'] <= '202720')]
cols_mostrar = ['Semana', 'Fecha_Lunes', 'Camas_Vivas_2026', 'Camas_Siembra_Sem_5152', 'Total_Camas_4478', 'Pct_4478', 'Total_Camas_5152', 'Pct_5152', 'Total_Camas_5200', 'Pct_5200']
print(filtro_critico[cols_mostrar].to_string(index=False))

# Hallar picos máximos
pico_4478 = df_res_sem.loc[df_res_sem['Total_Camas_4478'].idxmax()]
pico_5152 = df_res_sem.loc[df_res_sem['Total_Camas_5152'].idxmax()]
pico_5200 = df_res_sem.loc[df_res_sem['Total_Camas_5200'].idxmax()]

print("\n--- ANÁLISIS DE PICOS MÁXIMOS DE OCUPACIÓN ---")
print(f"Pico a Densidad 4,478 pl/cama: Semana {pico_4478['Semana']} ({pico_4478['Fecha_Lunes']}) -> {pico_4478['Total_Camas_4478']} camas ({pico_4478['Pct_4478']}%). "
      f"{'DEFICIT: ' + str(round(pico_4478['Total_Camas_4478'] - 1120, 1)) + ' CAMAS' if pico_4478['Total_Camas_4478'] > 1120 else 'OK'}")

print(f"Pico a Densidad 5,152 pl/cama: Semana {pico_5152['Semana']} ({pico_5152['Fecha_Lunes']}) -> {pico_5152['Total_Camas_5152']} camas ({pico_5152['Pct_5152']}%). "
      f"{'DEFICIT: ' + str(round(pico_5152['Total_Camas_5152'] - 1120, 1)) + ' CAMAS' if pico_5152['Total_Camas_5152'] > 1120 else 'OK DENTRO DE CAPACIDAD'}")

print(f"Pico a Densidad 5,200 pl/cama: Semana {pico_5200['Semana']} ({pico_5200['Fecha_Lunes']}) -> {pico_5200['Total_Camas_5200']} camas ({pico_5200['Pct_5200']}%). "
      f"{'DEFICIT: ' + str(round(pico_5200['Total_Camas_5200'] - 1120, 1)) + ' CAMAS' if pico_5200['Total_Camas_5200'] > 1120 else 'OK DENTRO DE CAPACIDAD'}")

# Guardar resultados en scratch para consulta
df_res_sem.to_csv('scratch/ocupacion_precisa_resultado.csv', index=False)

