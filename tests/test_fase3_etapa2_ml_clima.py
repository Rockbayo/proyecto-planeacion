# -*- coding: utf-8 -*-
"""
Test Suite Fase 3.0 — Etapa 2:
1. Sincronización Open-Meteo API en clima_diario_chia.
2. Pipeline unificado de calibración biológica + clima + ML híbrido.
3. WAPE backtest híbrido vs biológico base.
4. Generación y persistencia de predicciones a 13 semanas en ml_predicciones_hibridas.
"""

import sys, os
sys.path.insert(0, os.path.abspath('.'))

import unittest
from datetime import date
from sqlalchemy import text
from app.core.database import SessionLocal
from app.services.clima_service import sincronizar_clima_chia, obtener_resumen_clima_chia, obtener_clima_semanal_chia
from app.services.ml_forecast_service import entrenar_y_proyectar_hibrido_ml, obtener_predicciones_hibridas_ml, obtener_resumen_ml_metricas
from app.services.calibracion_service import ejecutar_iteraciones_segmentadas_por_flor, generar_grilla_calibracion


class TestFase3Etapa2MLClima(unittest.TestCase):

    def setUp(self):
        self.db = SessionLocal()

    def tearDown(self):
        self.db.close()

    def test_01_sincronizacion_clima_chia(self):
        """Valida que clima_diario_chia contenga datos históricos y pronósticos de Chía."""
        res = sincronizar_clima_chia(self.db)
        self.assertIn(res.get('status'), ['success', 'offline_cache'])

        # Verificar conteo y rango de fechas
        sql = text("SELECT COUNT(*), MIN(fecha), MAX(fecha) FROM clima_diario_chia;")
        row = self.db.execute(sql).fetchone()
        total_dias, fecha_min, fecha_max = row
        self.assertGreaterEqual(total_dias, 500)
        self.assertEqual(fecha_min, "2025-05-01")

        # Verificar agregación semanal
        df_sem = obtener_clima_semanal_chia(self.db)
        self.assertFalse(df_sem.empty)
        self.assertIn('gdd_semanal', df_sem.columns)
        self.assertIn('radiacion_prom_mj', df_sem.columns)
        self.assertGreater(df_sem['gdd_semanal'].mean(), 10.0)

    def test_02_pipeline_unificado_calibracion_ml(self):
        """Valida que la calibración ejecute Curvas + Clima + ML + Perfil M09 en 1 solo paso."""
        import pandas as pd
        # Tomar input desde datalake_ejecuciones
        sql_dl = text("""
        SELECT semana AS Semana_Estimada, flor AS Flor, variedad AS Variedad, 
               real_recepcionado AS Tallos_Recepcionados, estimado_proyectado AS Tallos_Estimados
        FROM datalake_ejecuciones
        WHERE estimado_proyectado > 0;
        """)
        df_input = pd.read_sql(sql_dl, self.db.bind)
        if df_input.empty:
            df_input = pd.DataFrame([{
                'Semana_Estimada': '202646', 'Flor': 'Cushion', 'Variedad': 'Allstar',
                'Tallos_Recepcionados': 10000, 'Tallos_Estimados': 9500
            }])

        alphas_g, ciclos_g = generar_grilla_calibracion(20) # 20 iteraciones rápidas para test
        res = ejecutar_iteraciones_segmentadas_por_flor(self.db, df_input, grid_alphas=alphas_g, grid_ciclos=ciclos_g)

        self.assertIn("resultado", res)
        self.assertIn("clima_summary", res)
        self.assertIn("ml_summary", res)
        self.assertIn("perfil_summary", res)

        ml_sum = res["ml_summary"]
        self.assertEqual(ml_sum.get("status"), "success")
        self.assertGreaterEqual(ml_sum.get("total_predicciones", 0), 100)

    def test_03_evaluacion_wape_backtest_y_drivers(self):
        """Valida que el motor híbrido ML registre métricas de backtest y drivers."""
        res_ml = obtener_resumen_ml_metricas(self.db)
        self.assertTrue(res_ml.get("tiene_datos"))
        self.assertGreater(res_ml.get("total_pred"), 0)
        self.assertGreater(res_ml.get("wape_bio"), 0.0)
        self.assertGreater(res_ml.get("wape_ml"), 0.0)
        # Ganancia demostrable o no-degradación
        self.assertLessEqual(res_ml.get("wape_ml"), res_ml.get("wape_bio") + 2.0)

        # Verificar predicciones a 13 semanas
        df_pred = obtener_predicciones_hibridas_ml(self.db)
        self.assertFalse(df_pred.empty)
        self.assertIn("tallos_ml_p50", df_pred.columns)
        self.assertIn("tallos_ml_p10", df_pred.columns)
        self.assertIn("tallos_ml_p90", df_pred.columns)

        # Monotonía de cuantiles: p10 <= p50 <= p90
        p10 = df_pred['tallos_ml_p10'].values
        p50 = df_pred['tallos_ml_p50'].values
        p90 = df_pred['tallos_ml_p90'].values
        self.assertTrue((p10 <= p50).all())
        self.assertTrue((p50 <= p90).all())


if __name__ == '__main__':
    unittest.main()
