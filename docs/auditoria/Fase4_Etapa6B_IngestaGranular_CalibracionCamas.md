# Auditoría Técnica y Certificación S&OP — Fase 4.0 (Etapa 6B)
## Ingesta Granular de Recepción de Poscosecha por Cama (`A`/`B`), Idempotencia en 4 Niveles y Calibración Cohorte

**Empresa:** Jardines de Chía S.A.S.  
**Plataforma:** Motor S&OP Enterprise — INGOR Planning  
**Módulos Auditados:** M01 (*Dashboard S&OP*), M02 (*Precisión y Calibración S&OP — Ingesta Recepción Diaria*) y M03 (*Balance S&OP*)  
**Autor:** Antigravity Agent (Google DeepMind)  
**Fecha:** 20 de Noviembre de 2026  
**Estado:** Certificado con Éxito (`33` registros / `19,784` tallos en `Reporte mov. recepcion.xls`, `0` duplicados, `0` doble conteo, `9/9` Tests PASSED, `stException == 0`)

---

### 1. Resumen Ejecutivo de los Ajustes Realizados

1. **Actualización Nativa del Módulo Existente de Recepción Diaria ([recepcion_diaria_service.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/services/recepcion_diaria_service.py), [accuracy_ui.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/ui/accuracy_ui.py), [models.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/models/models.py)):**
   - Sin crear cargadores paralelos, `parsear_reporte_recepcion_xls()` y `guardar_recepcion_diaria_sqlite()` soportan nativamente el formato granular por cama (`Bloque`, `Cama Id` `A`/`B`, `Variedad` y columnas dinámicas `YYYY/MM/DD`) manteniendo compatibilidad hacia atrás con los archivos consolidados previos.
   - Se incorporó la tabla granular `recepcion_diaria_cama` en SQLite (modo WAL) con llave única `UNIQUE(bloque, cama_id, variedad, fecha)`, donde cada registro con lado `A` o `B` representa **`1.0` cama física completa**.

2. **Validación contra `maestro_camas_fisicas` e Idempotencia Estricta en 4 Niveles:**
   - **Normalización canónica:** Estandariza `bloque` a 2 dígitos (`'01'`, `'05'`), `cama_id` a 3 dígitos + espacio + lado en mayúscula (`'063 B'`, `'065 A'`), `variedad` contra catálogo SQLite y `fecha` en `YYYY-MM-DD`, detectando encabezados en fila 0 o fila 1.
   - **Cruce con `maestro_camas_fisicas`:** Valida cada `(bloque, cama_id)` y emite alertas limpias para camas inexistentes o inactivas sin interrumpir el cargue válido.
   - **Pre-agregación intra-archivo:** Suma automáticamente múltiples tiquetes/filas dentro del mismo archivo para la misma llave `(bloque, cama_id, variedad, fecha)` antes del `UPSERT`.
   - **UPSERT idempotente + Recálculo limpio sin doble conteo:** Ejecuta `ON CONFLICT(bloque, cama_id, variedad, fecha) DO UPDATE` y recalcula `recepcion_diaria_poscosecha` directamente como `SUM(tallos)` desde `recepcion_diaria_cama` para cada `(variedad, fecha)` tocada, reemplazando cualquier consolidado legado sin cama para esa pareja y preservando intactas todas las fechas históricas previas.

3. **Cruce Cohorte (`M02`) y Candados Anti Sobre-Ajuste (`calibrar_cohorte_camas_granulares`):**
   - **Ciclos cerrados:** Alimenta aprovechamiento real por variedad/época, distribución de pases y fecha real de desocupación (`ultimo_corte + 3 días` de preparación, tope máximo **13 semanas / `91 días`**).
   - **Camas activas abiertas:** Prohibido modificar la proyección antes del **`40%`** de la ventana esperada de cosecha (`factor_ajuste = 1.0`, `0%` cambio); a partir del `40%`, aplica ajuste suavizado estrictamente acotado a **`±10%` (`[0.90, 1.10]`)**.

---

### 2. Resultados sobre `Reporte mov. recepcion.xls` (`2026-11-20`)

| Métrica de Auditoría | Resultado Verificado |
|---|---|
| Archivo real validado | `Reporte mov. recepcion.xls` (`2026-11-20`, Bloques `01` y `05`) |
| Registros granulares (`A`/`B`) | **33 registros** (`cama_valida_maestro == 1` en 100%) |
| Volumen total integrado | **19,784 tallos** |
| Re-ingesta doble + variantes de formato (`'1'`/`'063b'`) | **33 registros · 19,784 tallos (`0` duplicados)** |
| Pre-agregación intra-archivo (`250 + 150`) | **1 registro · 400 tallos** |
| Recálculo sobre consolidado legado (`999 -> 500`) | **500 tallos (`0` doble conteo)** |

---

### 3. Matriz de Pruebas, Arquitectura y Evidencias Visuales (`1920×1080`)

| Suite / Verificación | Alcance | Resultado |
|---|---|---|
| [test_ingesta_recepcion_granular.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/tests/test_ingesta_recepcion_granular.py) | Parseo real `19,784` tallos, doble ingesta, pre-agregación, cero doble conteo y candados `<40%` / `±10%` | **5 / 5 PASSED** |
| [test_arquitectura_desacoplada.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/tests/test_arquitectura_desacoplada.py) | `0 SQL en UI`, `0 Streamlit en Services/Repositories`, ingesta y snapshots inmutables | **4 / 4 PASSED** |
| [verify_phase4_etapa6b.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/scripts/verify_phase4_etapa6b.py) | Playwright E2E `1920×1080` en M01, M02 (Ingesta Granular) y M03 | **4 / 4 (`stException == 0`)** |

#### Evidencias Visuales E2E (`docs/auditoria/screenshots_fase4_etapa6b/`)
- **M01 Tab 1:** [verify_m01_tab1_etapa6b.png](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/screenshots_fase4_etapa6b/verify_m01_tab1_etapa6b.png)
- **M02 Precisión y Calibración:** [verify_m02_precision_etapa6b.png](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/screenshots_fase4_etapa6b/verify_m02_precision_etapa6b.png)
- **M02 Cargador Granular de Recepción Diaria:** [verify_m02_ingesta_granular_etapa6b.png](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/screenshots_fase4_etapa6b/verify_m02_ingesta_granular_etapa6b.png)
- **M03 Balance S&OP:** [verify_m03_balance_etapa6b.png](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/screenshots_fase4_etapa6b/verify_m03_balance_etapa6b.png)
- **Dossier PDF:** [Fase4_Etapa6B_IngestaGranular_CalibracionCamas.pdf](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/Fase4_Etapa6B_IngestaGranular_CalibracionCamas.pdf)
