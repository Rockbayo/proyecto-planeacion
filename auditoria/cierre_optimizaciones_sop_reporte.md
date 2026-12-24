# Optimización de Cierre en `main` — TerraPlan S&OP

## Candidatos de extracción futura (sin refactorizar en este PR)
1. **`app/services/recepcion_diaria_service.py`:** separar el parser/normalizador Excel (`parsear_reporte_recepcion_xls`, `_normalizar_*`) de la persistencia/conciliación SQLite (`guardar_recepcion_diaria_sqlite`, `conciliar_per4_con_recepcion_diaria`) y la calibración de cohorte (`calibrar_cohorte_camas_granulares`).
2. **`app/services/mva_service.py` y `app/services/ocupacion_service.py`:** extraer los constructores de series/resúmenes UI y exportación (`obtener_resumen_*`, `generar_excel_*`) hacia módulos de proyección/reporte, dejando en el núcleo únicamente el motor de cálculo 52s/13s.
3. **`api/routers/m01_m03_router.py`:** dividir por dominio funcional en sub-routers (`m01_dashboard_router.py`, `m02_calibracion_router.py`, `m03_balance_router.py`) cuando se incorporen nuevos endpoints.
