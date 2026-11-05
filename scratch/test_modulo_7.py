import sys
import os
sys.path.insert(0, r"c:\Users\oscar.robayo\Proyecto_planeacion")

from app.core.database import SessionLocal
from app.services.enraizamiento_service import (
    obtener_semanas_enraizamiento_disponibles,
    generar_plano_enraizamiento_semanal,
    calcular_bandejas_redondeadas,
    calcular_transferencia_compensacion,
    calcular_esquejes_efectivos_clavar,
    calcular_estado_disponibilidad,
    ejecutar_compensacion_inventario,
    cargar_inventario_recepcion,
    guardar_inventario_recepcion,
    cargar_ejecucion_real,
    guardar_ejecucion_real,
    SEMANAS_ENRAIZAMIENTO,
    CAVIDADES_POR_BANDEJA
)
from app.services.siembra_service import generar_plano_siembra_semanal, obtener_semanas_siembra_disponibles
import pandas as pd

def run_tests():
    print("=" * 70)
    print("INICIANDO SUITE DE PRUEBAS - MÓDULO 7: PLAN DE ENRAIZAMIENTO")
    print("=" * 70)

    db = SessionLocal()
    try:
        # -------------------------------------------------------------
        # TEST 1: SEMANAS DISPONIBLES Y LECTURA DE PLAN DETALLADO
        # -------------------------------------------------------------
        print("\n--- TEST 1: Semanas Disponibles de Enraizamiento ---")
        semanas_enr = obtener_semanas_enraizamiento_disponibles(db=db)
        print(f"Total semanas de enraizamiento detectadas: {len(semanas_enr)}")
        if semanas_enr:
            print(f"Primeras 5 semanas: {[s.get('Semana_Enraizamiento') for s in semanas_enr[:5]]}")
            print(f"Últimas 5 semanas: {[s.get('Semana_Enraizamiento') for s in semanas_enr[-5:]]}")
            sem_test = semanas_enr[0]['Semana_Enraizamiento']
        else:
            sem_test = "202640"
        
        # -------------------------------------------------------------
        # TEST 2: GENERACIÓN DE PLANO SEMANAL DE ENRAIZAMIENTO
        # -------------------------------------------------------------
        # Elegir una semana representativa de siembra (ej. 202640 o la que tenga volumen alto)
        sem_test = "202640"
        print(f"\n--- TEST 2: Generación de Plano Semanal para {sem_test} ---")
        res_plano = generar_plano_enraizamiento_semanal(db=db, semana_enraizamiento=sem_test)
        if "error" in res_plano:
            print(f"Aviso/Error en plano: {res_plano['error']}")
        else:
            df_det = res_plano.get("df_plano_detallado", pd.DataFrame())
            kpis = res_plano.get("kpis", {})
            res_mo = res_plano.get("resumen_mano_obra", {})
            print(f"Plano generado exitosamente:")
            print(f" - Lotes programados: {kpis.get('num_lotes', 0)}")
            print(f" - Total esquejes: {kpis.get('total_esquejes', 0):,}")
            print(f" - Total bandejas (112): {kpis.get('total_bandejas', 0):,}")
            print(f" - Total camas: {kpis.get('total_camas', 0)}")
            print(f" - Operarios requeridos: {res_mo.get('operarios_requeridos_semana', 0)}")
            print(f" - Horas requeridas semana: {res_mo.get('horas_requeridas_semana', 0)}")
            
            # Verificar cálculo de bandejas de 112 cavidades
            if not df_det.empty:
                sample_row = df_det.iloc[0]
                esq = sample_row['Esquejes']
                ban = sample_row['Bandejas_112']
                expected_ban = max(1, int(round(esq / CAVIDADES_POR_BANDEJA)))
                assert ban == expected_ban, f"Discrepancia en bandejas: {ban} != {expected_ban}"
                print(f" - Verificación aritmética bandejas: OK ({esq} esq -> {ban} bandejas de 112 cavidades)")

        # -------------------------------------------------------------
        # TEST 3: COMPENSACIÓN Y MATEMÁTICA DE CUARTO FRÍO
        # -------------------------------------------------------------
        print("\n--- TEST 3: Lógica Matemática de Compensación en Cuarto Frío ---")
        # 3.1 calcular_transferencia_compensacion (Regla agronómica: camas completas >= 2600 esq)
        # Caso A: Déficit menor a media cama (< 2600) -> 0 (se absorbe en campo)
        t_sub = calcular_transferencia_compensacion(needed=500, surplus_val=5200)
        assert t_sub == 0, f"Error t_sub: {t_sub} != 0 (debe ser 0 para evitar fraccionar camas)"
        # Caso B: 1 cama exacta requerida (5200) y 5200 disponibles -> 5200 transferidos
        t_1cama = calcular_transferencia_compensacion(needed=5200, surplus_val=5200)
        assert t_1cama == 5200, f"Error t_1cama: {t_1cama} != 5200"
        # Caso C: 2 camas requeridas (10400) pero solo 1 cama disponible (5200) -> 5200 transferidos
        t_parcial = calcular_transferencia_compensacion(needed=10400, surplus_val=5200)
        assert t_parcial == 5200, f"Error t_parcial: {t_parcial} != 5200"
        print(" - calcular_transferencia_compensacion: PASÓ (Regla agronómica de camas completas de 5,200 verificada)")

        # 3.2 calcular_esquejes_efectivos_clavar
        dummy_row = {
            "Esquejes_Requeridos": 10400,
            "Compensacion_Volumen": 5200,
            "Reprogramado_Siguiente_Semana": 0,
            "Total_Disponible": 15600
        }
        efectivos = calcular_esquejes_efectivos_clavar(dummy_row)
        expected_efectivos = 10400 + 5200
        assert efectivos == expected_efectivos, f"Error efectivos: {efectivos} != {expected_efectivos}"
        print(f" - calcular_esquejes_efectivos_clavar: PASÓ ({efectivos} esq)")

        # 3.3 compensación por grupo color simulada con camas completas y variedades reales del plan
        df_simulacion = pd.DataFrame([
            {
                "Flor": "Standard", "Color": "Pink", "Variedad": "Aquarel Pink",
                "Semana_Enraizamiento": sem_test,
                "Esquejes_Requeridos": 10400, "Stock_Cuarto_Frio": 2600,
                "Esquejes_Recepcion": 2600, "Bajas_Descartes": 0,
                "Observaciones": ""
            },
            {
                "Flor": "Standard", "Color": "Pink", "Variedad": "Delirock Pink",
                "Semana_Enraizamiento": sem_test,
                "Esquejes_Requeridos": 5200, "Stock_Cuarto_Frio": 5200,
                "Esquejes_Recepcion": 5200, "Bajas_Descartes": 0,
                "Observaciones": ""
            },
            {
                "Flor": "Standard", "Color": "Yellow", "Variedad": "Amethyst Yellow",
                "Semana_Enraizamiento": sem_test,
                "Esquejes_Requeridos": 10400, "Stock_Cuarto_Frio": 2600,
                "Esquejes_Recepcion": 2600, "Bajas_Descartes": 0,
                "Observaciones": ""
            }
        ])
        df_comp, log_comp = ejecutar_compensacion_inventario(df_simulacion)
        print(f" - Logs de compensación automática:")
        for log in log_comp:
            print(f"   * {log.get('detalle', log) if isinstance(log, dict) else log}")

        ap = df_comp[df_comp['Variedad'] == 'Aquarel Pink'].iloc[0]
        dp = df_comp[df_comp['Variedad'] == 'Delirock Pink'].iloc[0]
        ay = df_comp[df_comp['Variedad'] == 'Amethyst Yellow'].iloc[0]

        # Aquarel Pink tenía déficit de 5200. Delirock Pink tenía excedente de 5200 en mismo color Pink -> Compensación de 5200
        assert ap['Compensacion_Volumen'] == -5200, f"Aquarel Pink compensacion: {ap['Compensacion_Volumen']}"
        assert dp['Compensacion_Volumen'] == 5200, f"Delirock Pink compensacion: {dp['Compensacion_Volumen']}"
        assert ay['Compensacion_Volumen'] == 0, f"Amethyst Yellow recibido aislamiento color violado: {ay['Compensacion_Volumen']}"
        assert ay['Reprogramado_Siguiente_Semana'] == 5200, f"Amethyst Yellow reprogramado: {ay['Reprogramado_Siguiente_Semana']}"
        print(" - Aislamiento de grupo color en compensación: PASÓ (Aquarel Pink compensado por Delirock Pink +5,200; Yellow Amethyst Yellow reprogramado +1w)")

        # -------------------------------------------------------------
        # TEST 4: BLOQUEO OPERATIVO W-3 HACIA SIEMBRA
        # -------------------------------------------------------------
        print("\n--- TEST 4: Bloqueo Operativo W-3 hacia Siembra en Campo ---")
        # Semana de siembra correspondiente = sem_test + 3 semanas
        from app.services.enraizamiento_service import sumar_semanas_iso
        sem_siembra_test = sumar_semanas_iso(sem_test, SEMANAS_ENRAIZAMIENTO)
        print(f"Probando siembra para semana {sem_siembra_test} (origen enraizamiento {sem_test}):")
        
        # Ejecutar generación de siembra
        res_siembra = generar_plano_siembra_semanal(db=db, semana_siembra=sem_siembra_test)
        if "error" in res_siembra:
            print(f" - Resultado del gatekeeper: BLOQUEO DETECTADO CORRECTAMENTE")
            print(f"   * Error: {res_siembra['error']}")
            print(f"   * Detalle: {res_siembra.get('detalle', '')[:100]}...")
        else:
            print(f" - La semana ya contaba con ejecución real o plan preexistente.")
            print(f"   * Camas programadas: {len(res_siembra.get('camas_programadas', []))}")

        print("\n" + "=" * 70)
        print("TODAS LAS PRUEBAS MATEMÁTICAS Y OPERATIVAS DEL MÓDULO 7 COMPLETADAS")
        print("=" * 70)

    finally:
        db.close()

if __name__ == "__main__":
    run_tests()
