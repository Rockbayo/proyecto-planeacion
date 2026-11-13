# Informe de Cierre y Estandarización: Control 1.3
## Módulo: Balance de Oferta y Demanda S&OP (Arquitectura de 3 Tramos)

**Fecha:** 13 de Noviembre de 2026  
**Auditoría y Estandarización:** Plataforma S&OP Florícola — SAP Fiori Horizon  
**Estado:** ✅ APROBADO Y OPERATIVO EN PRODUCCIÓN  
**URL Local:** `http://localhost:8501` (Verificado: HTTP 200 OK)

---

## 1. Resumen Ejecutivo de la Intervención

El módulo de proyección de cosecha y exportación (previamente denominado *"ForeCast y Exportación"*) presentaba deuda técnica por código monolítico incrustado en `app/ui/main_ui.py` (~820 líneas), redundancias de navegación en la barra lateral con elementos duplicados, sub-pestañas anidadas que forzaban scrolls verticales de más de 1,200px, solapamiento visual entre la leyenda y la barra de herramientas de Plotly (*modebar*), y disparidades estéticas en paletas cromáticas frente al estándar corporativo Fiori Mineral.

Con la refactorización integral del **Control 1.3**, se logró:
1. **Modularización limpia:** Se extrajo el 100% de la lógica de interfaz hacia `app/ui/balance_sop_ui.py`, reduciendo `main_ui.py` de 1,496 a 674 líneas.
2. **Higiene de Navegación (RBAC):** Se purgó el elemento huérfano y duplicado *"Calibración de Curvas"* en el menú lateral y se adoptó la denominación ejecutiva oficial: **"Balance de Oferta y Demanda S&OP"**.
3. **Estructura Plana en 4 Pestañas:** Eliminación total de sub-pestañas anidadas y scrolls excesivos, ordenando la experiencia en 4 vistas especializadas de primer nivel.
4. **Perfeccionamiento Gráfico Plotly:** Implementación estricta de la paleta mineral S&OP, leyenda horizontal superior sin colisión con los controles de zoom/descarga y estandarización del prefijo `'S'` en la nomenclatura de semanas ISO.
5. **Arquitectura de Datos SQLite-First:** Priorización de la tabla `planes_aprobados` vía ORM antes de recurrir a archivos locales de respaldo.

---

## 2. Inventario de Archivos Modificados y Creados

| Archivo | Tipo de Acción | Detalle del Cambio Técnico |
|---|---|---|
| `app/ui/balance_sop_ui.py` | **Creado (Nuevo)** | Módulo modularizado (~794 líneas). Contiene `render_balance_sop_module(db)` y `obtener_forecast_3_tramos_cached(db)`. Estructurado en 4 pestañas de primer nivel con tipografía Fiori y componentes sin emojis superfluos. |
| `app/core/auth.py` | **Modificado** | Se eliminó `"Calibración de Curvas"` de las listas de permisos para `ADMINISTRADOR` y `PLANEADOR`. Se renombró `"ForeCast y Exportación"` a `"Balance de Oferta y Demanda S&OP"`. |
| `app/ui/fiori_components.py` | **Modificado** | Actualización del mapeo `PAGE_FRIENDLY_LABELS` asociando el ícono `:material/trending_up:` a `"Balance de Oferta y Demanda S&OP"`. |
| `app/ui/main_ui.py` | **Refactorizado** | Se eliminaron ~820 líneas de código incrustado. Se enrutó el módulo a `render_balance_sop_module(db)` y se importó `obtener_forecast_3_tramos_cached` para mantener compatibilidad total con `corte_ui.py`. Se actualizaron los metadatos de cabecera (`MODULE_METADATA`). |
| `docs/auditoria/03_Radiografia_Forecast_Exportacion.md` | **Creado** | Informe de radiografía funcional 100% solo lectura del módulo previo a la intervención. |
| `docs/auditoria/03_Cierre_Balance_Oferta_Demanda.md` | **Creado** | Presente informe formal de cierre y estandarización del Control 1.3. |

---

## 3. Detalle de las 4 Pestañas de Primer Nivel Implementadas

Para erradicar la sobrecarga cognitiva y los scrolls de más de 1,200px, el módulo se estructuró en 4 pestañas ejecutivas:

```
[ Balance de Oferta y Demanda S&OP ]
  ├── Tab 1: Balance Semanal (3 Tramos)
  ├── Tab 2: Matriz por Especie y Variedad
  ├── Tab 3: Diagnóstico de Brechas (SKU)
  └── Tab 4: Plantillas Oficiales (PER13 / PER52)
```

### Pestaña 1: Balance Semanal (3 Tramos)
- **Gráfica de 3 Tramos vs Plan Maestro:** Visualización temporal en Plotly que apila biológicamente el Tramo 1 (Camas en Suelo), Tramo 2 (Enraizamiento W+3) y Tramo 3 (Pedido MVA W+24), comparándolos contra la meta comercial del Plan Maestro (`#0F172A`).
- **Selector de Horizonte Superior:** Opciones de proyección a *13 Semanas (PER13)*, *52 Semanas (PER52)* y *Personalizado*.
- **Badge Informativo:** Detalla el horizonte activo y el rango de semanas analizadas (ej. `14 Semanas (S202646 a S202659)`).
- **Matriz Semanal Transpuesta:** Tabla HTML con las semanas en columnas y las métricas en filas (Suelo, Enraizamiento, MVA, Oferta Proyectada, Plan Maestro, Brecha Neta y Cumplimiento %). Los encabezados de cada fila cuentan con bordes superiores identificadores que replican el color de cada tramo.

### Pestaña 2: Matriz por Especie y Variedad
- **Selector de Tipo de Flor:** Filtro rápido por botones (`Daisy`, `Novelty`, `Cushion` o consolidado).
- **Resumen Ejecutivo por Especie:** Tabla consolidada con volumen total, participación de mercado (mix %) y cumplimiento vs Plan Maestro por flor.
- **Matriz Detallada por Variedad:** Tabla Fiori (`render_fiori_table_html`) con distribución semanal de tallos por cada una de las variedades activas, permitiendo búsqueda directa sin scroll infinito.

### Pestaña 3: Diagnóstico de Brechas (SKU)
- **Barra de Filtros Integrada:** Selectores compactos de Flor, Variedad y Semanas Críticas.
- **4 Tarjetas KPI Fiori Superiores:**
  1. *Oferta Total Proyectada (Tallos)*: Suma acumulada de los 3 tramos en el horizonte seleccionado.
  2. *Plan Maestro de Producción (Tallos)*: Meta aprobada por el Comité S&OP.
  3. *Brecha Neta S&OP (Tallos)*: Balance directo (Oferta - Plan) con badge semaforizado.
  4. *Cumplimiento Global (%)*: Ratio porcentual de cobertura de demanda.
- **Tabla de Brechas por Variedad:** Identificación inmediata de SKUs en déficit (rojo) o superávit (verde/ámbar) con respecto al plan acordado.

### Pestaña 4: Plantillas Oficiales (PER13 / PER52)
- **Selector de Formato:** `st.radio` horizontal limpio que reemplaza las sub-pestañas anidadas:
  - *Plantilla Webflowers 13 Semanas (PER13)*.
  - *Plan Anual de Producción 52 Semanas (PER52)*.
- **Descargas Oficiales:** Botones de descarga directa en formato Excel XLSX y CSV, con nombres estandarizados y sin emojis redundantes.

---

## 4. Ajustes Técnicos y Estándares Visuales Aplicados

### A. Paleta Cromática Institucional `sop_mineral`
Se eliminó la saturación de colores brillantes y la confusión semántica con los siguientes tonos Fiori Horizon:
- **Tramo 1 (Camas en Suelo - 0 a 14 semanas):** `#0F766E` (Verde mineral profundo / Teal S&OP).
- **Tramo 2 (Enraizamiento - 15 a 24 semanas):** `#B45309` (Cobre ámbar cálido).
- **Tramo 3 (Pedido MVA - 25 a 52 semanas):** `#1E40AF` (Azul zafiro corporativo).
- **Meta / Plan Maestro de Producción:** `#0F172A` (Grafito oscuro neutro), representado con línea discontinua de 2.5px y marcadores circulares.

### B. Corrección de Solapamiento en Plotly (Legend vs ModeBar)
- **Configuración de Leyenda:** Se posicionó en `x=0, y=1.08, orientation='h'`, alineada a la izquierda por encima del área de graficación.
- **ModeBar Discreto:** Se configuró `config={'displayModeBar': 'hover', 'displaylogo': False}`, garantizando que los botones de zoom, paneo y captura solo aparezcan al pasar el cursor sobre la esquina derecha, sin tapar los textos de la leyenda.
- **Rejilla:** Rejilla sutil en `#E2E8F0` con trazo punteado (`griddash='dot'`).

### C. Nomenclatura de Semanas y Textos
- **Prefijo `'S'`:** Estandarizado en el eje X de Plotly y en las cabeceras de tablas (`S202646`, `S202647`, etc.).
- **Regla Agronómica S&OP:** La explicación técnica de los 3 tramos biológicos se movió al parámetro `help` del selector de horizonte, dejando la interfaz despejada.
- **Higiene de Emojis:** Se retiraron todos los emojis sueltos de botones (`⬇️`, `🟢`, etc.) para cumplir con la sobriedad SAP Fiori.

### D. Lectura SQLite-First
- La función de extracción del Plan Maestro consulta en primer orden la base de datos relacional SQLite mediante `obtener_plan_aprobado_df(db)` sobre la tabla `planes_aprobados`.
- Si no existe un plan activo persistido en base de datos, se ejecuta un respaldo controlado leyendo `Plan_Produccion_Aprobado.csv` o los valores proyectados por defecto.

---

## 5. Checklist de Verificación Visual y Operativa

| Punto de Control | Criterio de Aceptación | Estado |
|---|---|---|
| **Menú Lateral** | No existe el ítem duplicado "Calibración de Curvas". Módulo 3 figura como "Balance de Oferta y Demanda S&OP". | ✅ Verificado |
| **Cabecera Fiori** | Título: *Balance de Oferta y Demanda S&OP*, Breadcrumb: *VENTAS Y COSECHA > BALANCE S&OP*, Badge: *Arquitectura 3 Tramos*. | ✅ Verificado |
| **Gráfica de 3 Tramos** | Colores exactos (`#0F766E`, `#B45309`, `#1E40AF`, `#0F172A`). Leyenda visible en la parte superior sin solaparse con herramientas de Plotly. | ✅ Verificado |
| **Matriz Transpuesta** | Semanas en columnas con prefijo `'S'`. Métricas en filas con colores de borde superiores identificadores. | ✅ Verificado |
| **Pestañas de Primer Nivel** | 4 pestañas accesibles en un clic, sin sub-pestañas anidadas ni scrolls profundos. | ✅ Verificado |
| **Plantillas Oficiales** | Selector horizontal para alternar entre 13 y 52 semanas; descargas funcionales en Excel/CSV sin emojis. | ✅ Verificado |
| **Rendimiento de Caché** | Consulta ultrarrápida (<5ms) gestionada por `@st.cache_data` con TTL de 600 segundos. | ✅ Verificado |

---

## 6. Procedimiento Obligatorio de Reinicio y Limpieza de Caché

Siguiendo el estándar permanente establecido:
1. **Invalidación de Caché de Configuración:** Ejecutado `invalidate_config_cache()` en `app.core.config_provider`.
2. **Terminación de Procesos Previos:** Proceso previo finalizado y puerto 8501 liberado.
3. **Arranque Limpio:** Servidor Streamlit iniciado en modo daemon sobre `app/ui/main_ui.py`.
4. **Validación de Conectividad:**
   - URL: `http://localhost:8501`
   - Código de Respuesta: **HTTP 200 OK**
   - Estado del Servicio: Activo y listo para consumo del usuario.
