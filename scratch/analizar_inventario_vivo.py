import sys
import pandas as pd
import sqlite3
from datetime import date, timedelta

sys.path.insert(0, r"c:\Users\oscar.robayo\Proyecto_planeacion")
from app.services.forecast_service import isocalendar_to_string

conn = sqlite3.connect('data/planeacion.db')

df_vivas = pd.read_sql("""
    SELECT s.id, s.ubicacion_id, s.variedad_id, s.fecha_siembra, s.plantas_sembradas, s.estado,
           v.nombre as variedad, v.dia_inicio, u.bloque, u.nave, u.cama
    FROM siembras s
    LEFT JOIN variedades v ON s.variedad_id = v.id
    LEFT JOIN ubicaciones u ON s.ubicacion_id = u.id
    WHERE s.estado = 'EN_PRODUCCION'
""", conn)

print(f"Total camas EN_PRODUCCION: {len(df_vivas)}")
if not df_vivas.empty:
    df_vivas['fecha_siembra'] = pd.to_datetime(df_vivas['fecha_siembra'])
    print(f"Rango fechas siembra viva: {df_vivas['fecha_siembra'].min().strftime('%Y-%m-%d')} a {df_vivas['fecha_siembra'].max().strftime('%Y-%m-%d')}")
    
    # Calcular cuándo se desocupan las camas vivas
    df_vivas['dia_inicio_clean'] = df_vivas['dia_inicio'].fillna(77).astype(int)
    # ciclo variedad + 3 días preparación (acotado a 13 semanas = 91 días max variedad + 3 días prep = 94 días)
    df_vivas['dias_permanencia'] = df_vivas['dia_inicio_clean'].apply(lambda d: min(91, d + 14) + 3)
    df_vivas['fecha_fin_prep'] = df_vivas['fecha_siembra'] + pd.to_timedelta(df_vivas['dias_permanencia'], unit='D')
    df_vivas['semana_fin'] = df_vivas['fecha_fin_prep'].apply(lambda d: isocalendar_to_string(d.date()))
    print("\nÚltimas semanas donde se liberan camas vivas:")
    print(df_vivas['semana_fin'].value_counts().sort_index().tail(15))
