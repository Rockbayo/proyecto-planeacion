# Auditoría Técnica y Certificación S&OP — Fase 4.0 (Etapa 6A)
## Mapa Maestro de Camas Físicas, Ocupación Real en Camas Compartidas (`850.0`) y Plan Maestro Unificado (52 Semanas)

**Empresa:** Jardines de Chía S.A.S.  
**Plataforma:** Motor S&OP Enterprise — INGOR Planning  
**Módulos Auditados:** M01 (*Dashboard S&OP*), M03 (*Balance S&OP*) y *Capacidad y Ocupación*  
**Autor:** Antigravity Agent (Google DeepMind)  
**Fecha:** 20 de Noviembre de 2026  
**Estado:** Certificado con Éxito (`1,168 -> 1,120` camas en `S202648`, `850.0` camas físicas = `72.8%`, `diff Plan Maestro M01/M03 == 0.0`, 18/18 Tests PASSED, 0 Excepciones E2E)

---

### 1. Resumen Ejecutivo de las Mejoras Implementadas

1. **Tabla Maestra Granular de Camas Físicas (`maestro_camas_fisicas` en SQLite WAL — [models.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/models/models.py), [ocupacion_service.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/services/ocupacion_service.py)):**
   - Catálogo completo de **1,168 camas físicas comerciales** (`146` naves × `8` camas completas por nave: `4` en Lado `A` y `4` en Lado `B`) con llave única `(sede, bloque, nave, lado, cama)` y llave de cruce rápido `(bloque, cama_id)` en formato `"{cama} {lado}"` (ej. `063 B`, `068 A`), validando `nave = (num_cama - 1) // 4 + 1` y área estándar por bloque (`01`: `58.625 m²`, `02`: `59.063 m²`, `03`: `61.156 m²`, `04`: `54.933 m²`, `05`: `52.040 m²`, `06`: `51.573 m²`).
   - Registro explícito de **`semana_baja = 'S202648'`** para las **48 camas / 6 naves** que salen de operación (`Bloque 01` naves `29–30`, `Bloque 02` naves `08–09`, `Bloque 03` naves `03–04`), reflejando la transición dinámica `1,168 -> 1,120` camas desde `S202648`.
   - Nueva pestaña administrativa **Maestro de Camas (A/B)** en [ocupacion_ui.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/ui/ocupacion_ui.py) con filtros por Bloque/Nave/Lado, programación/reversión de bajas por nave (`8` camas) y edición de excepciones puntuales (`0 SQL en app/ui/`).

2. **Conteo Exacto de Ocupación Física por Área en Camas Compartidas (`850.0` Camas Físicas — [capacidad_finita_service.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/services/capacidad_finita_service.py), [dashboard_service.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/services/dashboard_service.py)):**
   - Se implementó `calcular_fraccion_cama_lotes()` para ponderar cada lote por su fracción física de cama (`min(1.0, area_lote / area_estandar_cama)` o `1.0 / sublotes_en_cama`), manteniendo intacto el cálculo biológico de tallos (`plantas_sembradas × aprovechamiento_variedad`).
   - Los **`892` lotes sembrados** ocupan exactamente **`850.0` camas físicas únicas** (**`72.8%`** de `1,168` camas), asegurando que cada una de las **`42` camas compartidas** sume exactamente **`1.0`** cama física en lugar de `2.0`.

3. **Unificación de la Referencia Oficial del Plan Maestro a 52 Semanas ([balance_service.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/services/balance_service.py), [dashboard_sop_ui.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/ui/dashboard_sop_ui.py), [balance_sop_ui.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/ui/balance_sop_ui.py)):**
   - Se centralizó `obtener_serie_plan_maestro_52w()` en `balance_service.py` (y `obtener_plan_maestro_unificado_52w()` en `dashboard_service.py`) para que **M01** (KPI `OFERTA PROYECTADA` y `Waterfall Bridge`) y **M03** (vista `PER52`) lean exactamente la misma serie de 52 semanas (`15,529,445` tallos, **`diff == 0.0`**).

---

### 2. Resumen de Infraestructura Física (`maestro_camas_fisicas`)

| Bloque | Naves | Camas Activas (`< S202648`) | Lado `A` | Lado `B` | Bajas `S202648` | Camas `>= S202648` | Área Estándar (`m²/cama`) |
|---|---|---|---|---|---|---|---|
| `01` | 30 | 240 | 120 | 120 | 16 | **224** | 58.625 |
| `02` | 20 | 160 | 80 | 80 | 16 | **144** | 59.063 |
| `03` | 23 | 184 | 92 | 92 | 16 | **168** | 61.156 |
| `04` | 29 | 232 | 116 | 116 | 0 | **232** | 54.933 |
| `05` | 20 | 160 | 80 | 80 | 0 | **160** | 52.040 |
| `06` | 24 | 192 | 96 | 96 | 0 | **192** | 51.573 |
| **Total** | **146** | **1,168** | **584** | **584** | **48** | **1,120** | — |

---

### 3. Matriz de Pruebas Automatizadas, Arquitectura y Evidencias Visuales (`1920×1080`)

| Suite / Verificación | Alcance | Resultado |
|---|---|---|
| [test_mapa_camas_ocupacion_fisica.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/tests/test_mapa_camas_ocupacion_fisica.py) | Jerarquía `1,168 -> 1,120`, `850.0` camas físicas (`72.8%`, `42` compartidas = `1.0`), Plan Maestro M01/M03 (`diff == 0.0`) | **3 / 3 PASSED** |
| [test_capacidad_finita_mva.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/tests/test_capacidad_finita_mva.py) | Transición `1,168->1,120`, ciclo real + 3d, cumplimiento `95.8%`, blindaje dinámico | **5 / 5 PASSED** |
| [test_fenologia_gdd_rolling.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/tests/test_fenologia_gdd_rolling.py) | Conservación de tallos, rolling-origin, GDD `±5` días, cero embudo `S47` | **6 / 6 PASSED** |
| [test_arquitectura_desacoplada.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/tests/test_arquitectura_desacoplada.py) | `0 SQL en UI`, `0 Streamlit en Services/Repos`, gobernanza snapshots | **4 / 4 PASSED** |
| [verify_phase4_etapa6a.py](file:///c:/Users/oscar.robayo/Proyecto_planeacion/scripts/verify_phase4_etapa6a.py) | Playwright E2E `1920×1080` en M01 (Tab 1/2), M03 y Capacidad y Ocupación (Tab 6) | **4 / 4 (`stException == 0`)** |

#### Evidencias Visuales E2E (`docs/auditoria/screenshots_fase4_etapa6a/`)
- **M01 Tab 1 (Ocupación `850 / 1,168` = `72.8%` y Plan Unificado):** [verify_m01_tab1_etapa6a.png](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/screenshots_fase4_etapa6a/verify_m01_tab1_etapa6a.png)
- **M01 Tab 2 (Waterfall Bridge Unificado):** [verify_m01_tab2_etapa6a.png](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/screenshots_fase4_etapa6a/verify_m01_tab2_etapa6a.png)
- **M03 Balance S&OP (PER52 Unificado):** [verify_m03_balance_etapa6a.png](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/screenshots_fase4_etapa6a/verify_m03_balance_etapa6a.png)
- **Capacidad y Ocupación — Maestro de Camas (A/B):** [verify_ocupacion_maestro_etapa6a.png](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/screenshots_fase4_etapa6a/verify_ocupacion_maestro_etapa6a.png)
- **Dossier PDF:** [Fase4_Etapa6A_MapaCamas_OcupacionFisica.pdf](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/Fase4_Etapa6A_MapaCamas_OcupacionFisica.pdf)
