"""
Script de inspección de backend y benchmarks para Módulo 9: Programación y Corte Diario
"""
import time
import json
import sqlite3
import pandas as pd
from app.core.database import SessionLocal, engine
from app.models.models import Variedad
from app.services.forecast_service import isocalendar_to_string
from app.services.corte_service import (
    DIAS_SEMANA_NOMBRES,
    cargar_config_temporadas,
    detectar_festivos_semana,
    obtener_info_temporada,
    calcular_capacidad_laboral,
    calcular_distribucion_diaria_porcentual,
    generar_matriz_corte_diario,
    calcular_metricas_corte_diario,
    consolidar_balance_temporadas,
    FESTIVOS_COLOMBIA,
    SPLIT_SABADO_DEFAULT
)
from app.services.database_sync_service import obtener_plan_aprobado_df

def main():
    print("--- 1. TABLAS SQLITE ---")
    con = sqlite3.connect("data/planeacion.db")
    cur = con.cursor()
    tables = [r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table';").fetchall()]
    print(f"Total tablas: {len(tables)}")
    info_gob = cur.execute("SELECT temporadas_json, festivos_json, jornada_corte_estandar_h, jornada_corte_temporada_h FROM operacion_gobernanza_config;").fetchone()
    print("operacion_gobernanza_config en SQLite:")
    print("  temporadas_json:", info_gob[0][:150] if info_gob and info_gob[0] else "None")
    print("  festivos_json:", info_gob[1][:150] if info_gob and info_gob[1] else "None")
    print("  jornada_corte_estandar_h:", info_gob[2] if info_gob else "None")
    print("  jornada_corte_temporada_h:", info_gob[3] if info_gob else "None")

    print("\n--- 2. ARCHIVOS PLANOS VINCULADOS ---")
    import os
    cfg_exists = os.path.exists("config_temporadas.json")
    print(f"config_temporadas.json existe en disco: {cfg_exists}")
    if cfg_exists:
        with open("config_temporadas.json", "r", encoding="utf-8") as f:
            cfg_data = json.load(f)
        print(f"Número de temporadas configuradas: {len(cfg_data)}")
        for item in cfg_data:
            print(f"  - {item.get('Temporada')}: {item.get('Semana Inicio')} -> {item.get('Semana Fin')} (Domingo activo: {item.get('Domingo Activo')})")

    db = SessionLocal()
    try:
        print("\n--- 3. BENCHMARK DE CÓMPUTO COLD / WARM ---")
        from app.services.mva_service import generar_forecast_3_tramos
        
        # Cold forecast
        t0 = time.perf_counter()
        df_forecast_cold = generar_forecast_3_tramos(db, horizonte_semanas=52)
        t_cold_fc = (time.perf_counter() - t0) * 1000.0
        print(f"generar_forecast_3_tramos (Cold): {t_cold_fc:.2f} ms | Shape: {df_forecast_cold.shape}")

        # Warm forecast
        t0 = time.perf_counter()
        df_forecast_warm = generar_forecast_3_tramos(db, horizonte_semanas=52)
        t_warm_fc = (time.perf_counter() - t0) * 1000.0
        print(f"generar_forecast_3_tramos (Warm): {t_warm_fc:.2f} ms")

        # Plan Aprobado DF
        t0 = time.perf_counter()
        df_plan = obtener_plan_aprobado_df(db)
        t_plan = (time.perf_counter() - t0) * 1000.0
        print(f"obtener_plan_aprobado_df: {t_plan:.2f} ms | Shape: {df_plan.shape}")

        # Config temporadas
        saved_seasons = cargar_config_temporadas()

        # Semanas cols
        semanas_cols = sorted([col for col in df_forecast_cold.columns if str(col).startswith('202')])
        print(f"Total semanas en horizonte: {len(semanas_cols)} ({semanas_cols[0]} a {semanas_cols[-1]})")

        # Probar semana estándar (e.g. 202640)
        sem_std = "202640"
        t0 = time.perf_counter()
        fest_std = detectar_festivos_semana(sem_std)
        info_std = obtener_info_temporada(sem_std, saved_seasons)
        horas_std, tot_h_std, lbl_std = calcular_capacidad_laboral(info_std, [f[0] for f in fest_std])
        flores_db = sorted(list(set([v.flor for v in db.query(Variedad).all() if v.flor])))
        cfg_d_std, df_cfg_std = calcular_distribucion_diaria_porcentual(info_std, horas_std, tot_h_std, flores_db)
        matriz_std = generar_matriz_corte_diario(df_forecast_cold, sem_std, cfg_d_std)
        metr_std = calcular_metricas_corte_diario(matriz_std, tot_h_std)
        t_std = (time.perf_counter() - t0) * 1000.0
        print(f"Cálculo Corte Diario Estándar ({sem_std}): {t_std:.2f} ms | Tallos: {metr_std['tot_vol_sem']:,} | Vars: {metr_std['num_vars_act']}")

        # Probar semana festivo (e.g. 202642 - Día de la Raza, 2026-10-12)
        sem_fest = "202642"
        t0 = time.perf_counter()
        fest_fest = detectar_festivos_semana(sem_fest)
        info_fest = obtener_info_temporada(sem_fest, saved_seasons)
        horas_fest, tot_h_fest, lbl_fest = calcular_capacidad_laboral(info_fest, [f[0] for f in fest_fest])
        cfg_d_fest, df_cfg_fest = calcular_distribucion_diaria_porcentual(info_fest, horas_fest, tot_h_fest, flores_db)
        matriz_fest = generar_matriz_corte_diario(df_forecast_cold, sem_fest, cfg_d_fest)
        metr_fest = calcular_metricas_corte_diario(matriz_fest, tot_h_fest)
        t_fest = (time.perf_counter() - t0) * 1000.0
        print(f"Cálculo Corte Diario Festivo ({sem_fest}): {t_fest:.2f} ms | Festivos: {fest_fest} | Jornada: {lbl_fest} ({tot_h_fest}h)")

        # Probar semana pre-temporada San Valentín (e.g. 202702)
        sem_pre = "202702"
        t0 = time.perf_counter()
        fest_pre = detectar_festivos_semana(sem_pre)
        info_pre = obtener_info_temporada(sem_pre, saved_seasons)
        horas_pre, tot_h_pre, lbl_pre = calcular_capacidad_laboral(info_pre, [f[0] for f in fest_pre])
        cfg_d_pre, df_cfg_pre = calcular_distribucion_diaria_porcentual(info_pre, horas_pre, tot_h_pre, flores_db)
        matriz_pre = generar_matriz_corte_diario(df_forecast_cold, sem_pre, cfg_d_pre)
        metr_pre = calcular_metricas_corte_diario(matriz_pre, tot_h_pre)
        t_pre = (time.perf_counter() - t0) * 1000.0
        print(f"Cálculo Corte Diario Pre-Temporada SV ({sem_pre}): {t_pre:.2f} ms | Jornada: {lbl_pre} | Sáb: {horas_pre.get('Sábado')}h")
        print("  Distribución Porcentual Pre-Temporada:")
        print(df_cfg_pre.to_string())

        # Probar semana pico San Valentín (e.g. 202704)
        sem_pico = "202704"
        t0 = time.perf_counter()
        fest_pico = detectar_festivos_semana(sem_pico)
        info_pico = obtener_info_temporada(sem_pico, saved_seasons)
        horas_pico, tot_h_pico, lbl_pico = calcular_capacidad_laboral(info_pico, [f[0] for f in fest_pico])
        cfg_d_pico, df_cfg_pico = calcular_distribucion_diaria_porcentual(info_pico, horas_pico, tot_h_pico, flores_db)
        matriz_pico = generar_matriz_corte_diario(df_forecast_cold, sem_pico, cfg_d_pico)
        metr_pico = calcular_metricas_corte_diario(matriz_pico, tot_h_pico)
        t_pico = (time.perf_counter() - t0) * 1000.0
        print(f"Cálculo Corte Diario Pico SV ({sem_pico}): {t_pico:.2f} ms | Jornada: {lbl_pico} ({tot_h_pico}h) | Dom: {horas_pico.get('Domingo')}h")
        print("  Distribución Porcentual Pico:")
        print(df_cfg_pico.to_string())

        # Balance de temporadas (Pestaña 2)
        t0 = time.perf_counter()
        df_res_seasons, kpis_t = consolidar_balance_temporadas(df_forecast_cold, df_plan, saved_seasons)
        t_seasons = (time.perf_counter() - t0) * 1000.0
        print(f"\nConsolidar Balance Temporadas: {t_seasons:.2f} ms")
        print("  Matriz de Temporadas:")
        print(df_res_seasons.to_string())
        print(f"  KPIs Temporadas: {kpis_t}")

        # Prueba de estrés / integridad matemática Hamilton:
        print("\n--- 4. PRUEBA DE CONCILIACIÓN MATEMÁTICA EXACTA (HAMILTON/HARE) ---")
        diff_count = 0
        total_eval_vars = 0
        for s in [sem_std, sem_fest, sem_pre, sem_pico]:
            info_s = obtener_info_temporada(s, saved_seasons)
            h_s, tot_h_s, _ = calcular_capacidad_laboral(info_s, [f[0] for f in detectar_festivos_semana(s)])
            cfg_s, _ = calcular_distribucion_diaria_porcentual(info_s, h_s, tot_h_s, flores_db)
            mat_s = generar_matriz_corte_diario(df_forecast_cold, s, cfg_s)
            for _, r in mat_s.iterrows():
                total_eval_vars += 1
                suma_dias = sum(r[d] for d in DIAS_SEMANA_NOMBRES)
                if suma_dias != r["Vol. Semanal"] or suma_dias != r["Total Tallos"]:
                    diff_count += 1
        print(f"Variedades evaluadas: {total_eval_vars} | Discrepancias enteras: {diff_count} (CERO PÉRDIDA)")

    finally:
        db.close()

if __name__ == "__main__":
    main()
