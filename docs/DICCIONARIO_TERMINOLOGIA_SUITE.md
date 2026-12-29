# Diccionario de Terminología de la Suite TerraPlan S&OP

> **Estado:** Documentado para implementación futura (post-validación funcional).  
> **Objetivo:** Eliminar acrónimos y términos internos heredados de una compañía específica, estandarizando la suite bajo terminología universal **Agro-S&OP** (y permitiendo opcionalmente sobreescritura por cliente/tenant mediante un diccionario configurable).

---

## 1. Principio Rector

1. **Cero acoplamiento a jerga interna:** Ninguna vista, KPI, botón, tooltip o exportación debe exigir conocer siglas internas de una empresa puntual para entenderse.
2. **Terminología estándar de industria (S&OP Florícola / Agrícola):** Todo concepto debe nombrarse por su significado operativo real (p. ej. *Horizonte de Corte*, *Proyección T-4*, *Mezcla Varietal*, *Muestreo de Campo*).
3. **Diccionario configurable (White-Label / Tenant):** Si una compañía desea ver su propio alias en pantalla, se resuelve desde una tabla/configuración de terminología (`terminologia_suite`), manteniendo en código y BD los nombres canónicos neutros.

---

## 2. Mapeo Inicial de Términos a Estandarizar

| Término actual en UI/Código | Significado real | Término Estándar TerraPlan (Propuesto) | Clave de Diccionario |
| :--- | :--- | :--- | :--- |
| `PER 4` | Proyección congelada 4 semanas antes de la cosecha | **Pronóstico T-4 (4 sem.)** | `forecast_t4_label` |
| `PER 1` | Proyección congelada 1 semana antes de la cosecha | **Pronóstico T-1 (1 sem.)** | `forecast_t1_label` |
| `PER 13 + Actual` | Ventana operativa de 14 semanas (semana actual + 13) | **14 Semanas (Corto Plazo)** | `horizon_short_label` |
| `Banda 95–110% (PER)` | Rango objetivo de adherencia al pronóstico | **Adherencia al Pronóstico (95–110%)** | `forecast_adherence_band` |
| `MVA` / `Mezcla MVA` | Mezcla varietal / distribución de variedades por color | **Mezcla Varietal** | `varietal_mix_label` |
| `Pedido MVA` | Solicitud consolidada de material vegetal / esquejes | **Pedido de Propagación** | `propagation_order_label` |
| `Camas Piloto` | Camas muestreadas en campo para calibración fenológica | **Muestreo de Campo** | `field_sampling_label` |
| `INV 4` | Invernadero / zona reservada o en aislamiento/investigación | **Área Reservada / Ensayos** | `reserved_area_label` |
| `Every Day` | Semanas comerciales regulares fuera de pico/holiday | **Demanda Regular** | `regular_season_label` |
| `Actas` / `Acta S&OP` | Registro de aprobación de cambios del Plan Maestro | **Bitácora de Plan Maestro** | `master_plan_log_label` |

---

## 3. Plan de Implementación Sugerido (Cuando se Priorice)

1. **Backend (`config_models.py` / `brand`):**
   - Exponer un objeto `terminologia` dentro de `/api/brand` (con los valores estándar TerraPlan por defecto y override opcional por tenant/sede).
2. **Frontend (`SopApiService` + Pipe/Signal `tpTerm`):**
   - Centralizar la traducción de etiquetas en un mapa reactivo (`api.term('forecast_t4_label')`) reutilizable en todos los módulos y en las gráficas ECharts.
3. **Exportaciones y Documentos:**
   - Usar las mismas claves en encabezados de Excel/PDF para mantener **Verdad Única terminológica**.
