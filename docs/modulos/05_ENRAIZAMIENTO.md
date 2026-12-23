# 05 · Enraizamiento (`enraizamiento`)

---

## 1. Propósito Operativo en S&OP
Planifica y controla semanalmente el área de **propagación y enraizamiento**: compara stock de cuarto frío, recepciones de esqueje, bajas/descartes y requerimientos del Plan Maestro; genera el **Plano Operativo Semanal** (nivelado por día hábil y capacidad de cuadrilla), permite **fijar/reabrir** el plano, registra la **Ejecución Real (Clavado)** con aprobación final y proyecta mano de obra y trasplante.

---

## 2. Mapa de Archivos y Dependencias

| Capa | Archivo / Símbolo | Rol |
|---|---|---|
| **Frontend Component** | `frontend-angular/src/app/features/enraizamiento/enraizamiento.component.ts` | Standalone `OnPush`, filtros semanales, selector de cuadrilla/capacidad, sub-tabs de inventario, plano operativo, ejecución real, proyección MO, trasplante e histórico, con totales recalculados sobre `invFiltrado()` y `fmtInt` en conteos de camas/esquejes/bandejas. |
| **Router FastAPI** | `api/routers/enraizamiento_router.py` | 15 endpoints (`/api/enraizamiento*`), normalización de inventario/ejecución a múltiplos de `cap_cama`, `goal_lines` y `plan_header`. |
| **Servicios Python** | `app/services/enraizamiento_service.py` (`generar_plano_enraizamiento_semanal`, `nivelar_distribucion_diaria`, `aplicar_nivelacion_autonoma_sop`, `calcular_mano_obra_enraizamiento`, `modular_esquejes_cama_completa`, `cargar_inventario_recepcion`, `guardar_inventario_recepcion`, `ejecutar_compensacion_inventario`, `aprobar_ejecucion_y_descontar_inventario`, `cargar_ejecucion_real`, `guardar_ejecucion_real`, `obtener_plano_congelado`, `guardar_plano_congelado`, `eliminar_plano_congelado`, `es_semana_aprobada`, `reabrir_semana_aprobada`, `verificar_bloqueo_semana_anterior`, `proyectar_mano_obra_semanal`, `generar_pdf_plano_enraizamiento`, `generar_pdf_proyeccion_mano_obra`) | Motor completo de enraizamiento, nivelación diaria, compensación, flujo de aprobación y PDFs. |
| **Tablas SQLite** | `ejecucion_enraizamiento`, `inventario_esquejes`, `cierre_enraizamiento`, `plan_aprobado_detallado`, `variedades`, `config_sede`, tabla dinámica de plano congelado (`ensure_plano_congelado_table`) | Lectura y escritura transaccional con rollback ante fallos. |

---

## 3. Contratos de API (`api/routers/enraizamiento_router.py`)

### Consultas (`GET`)
- `GET /api/enraizamiento`: resumen histórico y últimas 3 semanas (`kpis`: `total_registros`, `esquejes_3w`, `camas_3w` entero, `cumplimiento_global_pct`; `por_semana` últimas 12 con `camas` entero; `detalle` primeros 120; `goal_lines` de 3 metas).
- `GET /api/enraizamiento/plano`: estado completo de la semana (`semana` normalizada con `normalizar_codigo_semana`, aceptando `S2653` → `202653`), `estado_semana` (`"APROBADO"` | `"FIJADO"` | `"BORRADOR_PLANO"` | `"SIN_INVENTARIO"`), `constantes` (`esquejes_por_bandeja=112`, `esquejes_por_cama=5200`), `kpis_tab1` (`total_camas`, `camas_niveladas` enteros), `kpis_tab2`, `kpis_tab3`, `plano_totales` (`esq`, `band`, `camas`, `camas_fisicas`, `tallos` enteros), `inventario`, `ejecucion`, `catalogo_variedades`, `goal_lines` (3), `meta`, `vocabulary`, `plan_header`.
- `GET /api/enraizamiento/proyeccion-mano-obra`: proyección semanal de horas y operarios requeridos vs. disponibles.
- `GET /api/enraizamiento/trasplante`: programación de trasplante semanal.
- `GET /api/enraizamiento/historico`: historial de cierres/ejecuciones.

### Mutaciones y PDFs (`POST`)
- `POST /api/enraizamiento/inventario/guardar`: guarda inventario semanal y ejecuta `invalidate_all_sop_caches()`.
- `POST /api/enraizamiento/plano/fijar` / `reabrir`: congela o descongela el plano semanal con trazabilidad de actor.
- `POST /api/enraizamiento/semana/reabrir-aprobada`: revierte una semana ya aprobada.
- `POST /api/enraizamiento/ejecucion/guardar` / `aprobar`: guarda clavado real y aprueba descontando inventario (`aprobar_ejecucion_y_descontar_inventario`), invalidando cachés.
- `POST /api/enraizamiento/historico/corregir`: corrección auditada de histórico.
- `POST /api/enraizamiento/plano/pdf`, `siembra/pdf`, `proyeccion-mano-obra/pdf`: generación de PDFs operativos.

---

## 4. Lógica Matemática y Reglas de Negocio

1. **Modularidad a Cama Completa (`base_capacidad == "std_5200"`):**
   - `modular_esquejes_cama_completa(esq, cap_cama=5200, min_camas=...)` redondea requerimientos a múltiplos exactos de `cap_cama` (con `umbral_min = cap_cama // 2` para asignar al menos 1 cama cuando `esq >= 2600`).
   - Cuando la semana no está aprobada y `base_capacidad == "std_5200"`, `_normalizar_inventario_cama_estandar` y `_sincronizar_ejecucion_desde_plano` mantienen alineados `Esquejes_Requeridos`, `Esquejes_Efectivos_Clavar` y `Esquejes_Programados` como múltiplos de `5200`.
2. **Nivelación Diaria y Festivos (`nivelar_distribucion_diaria`):**
   - Construye `dias_activos` únicamente con días presentes en `target_por_dia` y usa fallback seguro cuando un día (por ejemplo, lunes festivo) tiene `0` horas disponibles, evitando `KeyError`.
3. **Semáforos del Plano (`get_enraizamiento_plano`):**
   - **Inventario (`kpis_tab1`):** `saldo_status = "optimal"` si `tot_inv_saldo >= 0`, si no `"critical"`.
   - **Ejecución (`kpis_tab3`):** `cumplimiento_status = "optimal"` si `cumpl_pct >= 99`, si no `"warning"`; etiquetas `"Óptimo"` (`>=99`), `"En Tolerancia"` (`>=90`) y `"Bajo Meta"` (`<90`).
4. **Normalización de Semanas ISO:**
   - `normalizar_codigo_semana(semana)` convierte entradas cortas (`S2653` → `202653`) antes de validar contra `sem_codes`.
5. **Enteros vs. Decimales:**
   - Conteos de camas (`total_camas`, `camas_niveladas`, `camas_reales`, `camas_3w`, `plano_totales.camas`), esquejes y bandejas son enteros (`int(round(...))` y `fmtInt` en Angular). Horas requeridas/disponibles, operarios y `%` conservan precisión decimal (`fmtDec1` / `fmtPct`).

---

## 5. Lógica Frontend (`enraizamiento.component.ts`)
- Muestra estado de semana (`SIN_INVENTARIO`, `BORRADOR_PLANO`, `FIJADO`, `APROBADO`) y bloqueo si la semana anterior sigue pendiente.
- Recalcula `invTotales()` sobre `invFiltrado()` para reflejar totales exactos al filtrar inventario.
- Muestra `meta.semana_corte` desde `plan_header` y renderiza contadores enteros con `tabular-nums`.

---

## 6. Caché, Concurrencia y Restricciones
- **Caché TTL:** `_ENRAIZAMIENTO_CACHE["summary"]` (`120.0s`, `_ENRAIZAMIENTO_LOCK`), invalidado por `limpiar_cache_enraizamiento()` / `invalidate_all_sop_caches()`.
- **Restricción crítica:** nunca romper la regla de múltiplos de `5200` en `std_5200` ni permitir aprobar una semana con semana anterior bloqueada sin reabrirla explícitamente.

---

## 7. Pruebas Asociadas
- `tests/test_enraizamiento.py`:
  - `test_enraizamiento_resumen_cache_e_integridad`: valida `allow_nan=False` y hit de caché `< 25 ms`.
  - `test_enraizamiento_plano_y_semaforos`: valida `esquejes_por_bandeja == 112`, `esquejes_por_cama == 5200`, múltiplos exactos de `5200` en plano/inventario/ejecución, `modular_esquejes_cama_completa` y `get_enraizamiento_trasplante`.
- `tests/test_plan_header_contracts.py` y `tests/test_racama_v2_contracts.py`: validan `goal_lines`, `meta` y `plan_header` en `/api/enraizamiento` y `/api/enraizamiento/plano`.
