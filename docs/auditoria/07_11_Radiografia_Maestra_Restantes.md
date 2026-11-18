# Radiografía Maestra Consolidada S&OP: Módulos M7 a M11
**Modo de Auditoría:** 100% Solo Lectura (Inspección Estática y Dinámica de Código)  
**Fecha de Emisión:** 17 de Noviembre de 2026  
**Sistema:** INGOR Planning | S&OP Enterprise Suite 2026  
**Base de Datos Activa:** `data/planeacion.db` (SQLite 3 - 27 Tablas Relacionales)  
**Evidencia Visual Asociada:** `docs/auditoria/07_11_Evidencia_Visual_Restantes.pdf` (Capturas Full HD 1920x1080)

---

## 1. Resumen Ejecutivo del Alcance

En estricto cumplimiento del principio de **Cero Modificaciones** en la capa de aplicación (`app/`), se ejecutó la radiografía técnica y funcional de los 5 módulos restantes del menú lateral del sistema:

1. **Módulo 7 (M07):** Curvas e Índices (Campo) — Calibración Agronómica y Labores.
2. **Módulo 8 (M08):** Comité y Actas S&OP — Formalización Ejecutiva y Matriz RACI.
3. **Módulo 9 (M09):** Programación y Corte Diario — Desagregación Táctica Diaria de Cosecha.
4. **Módulo 10 (M10):** Parametrización y Gobernanza — Consola White-Label y Sincronización SQLite.
5. **Módulo 11 (M11):** Gestión de Usuarios — Control de Acceso Basado en Roles (RBAC).

A continuación se detalla la radiografía exhaustiva por cada módulo bajo los 5 ejes requeridos por el estándar corporativo S&OP.

---

## 2. Módulo 7: Curvas e Índices (Campo)

### a) Archivos Python y Tablas SQLite Involucradas
* **Capa de Presentación UI:** `app/ui/curvas_ui.py` (1,028 líneas de código).
* **Capa de Servicios y Calibración:**
  * `app/services/curvas_service.py` (439 líneas de código).
  * `app/services/variedades_inv_service.py` (791 líneas de código).
* **Tablas SQLite Operativas (`data/planeacion.db`):**
  * `datalake_ejecuciones`: 1,032 registros históricos de floración real por lote/bloque.
  * `variedades`: 515 variedades de catálogo activo (Standard, Miniclavel, Spray).
  * `siembras_activas`: 260 registros vivos de camas sembradas en suelo.
  * `curvas_calibradas`: Modelo de persistencia para parámetros $\alpha$ y WAPE por variedad.

### b) Propósito de Negocio y Evaluación de Nombre Ejecutivo
* **Propósito en la Cadena S&OP:** Modela la función biológica de floración (curvas de distribución sigmoidea y de densidad de corte) y calcula las semanas de intervención crítica de campo (desbotone y arranque de camas). Traduce la fecha de siembra en una curva proyectada de corte semanal ($Y_t$).
* **Evaluación del Nombre en Menú Lateral:**
  * *Nombre Actual:* "Curvas e Índices (Campo)".
  * *Diagnóstico:* Es excesivamente operativo y de taller agrícola; en una mesa directiva S&OP resta visibilidad al impacto en el forecast de oferta.
  * *Nombre Recomendado:* **"Calibración Agronómica y Curvas"** o **"Curvas y Fenología de Cosecha"**.

### c) Inventario de Pestañas, Filtros y Controles Interactivos
El módulo opera mediante 4 pestañas maestras (`st.tabs`):

1. **Pestaña 1: "Análisis por Flor y Periodo"**
   * *Controles:* `st.selectbox` de Especie ("Carnation", "Mini Carnation"), `st.slider` de rango de semanas (S202601 a S202652), `st.radio` para alternar entre "Curva Semanal" y "Curva Acumulada (%)", y `st.toggle` para superposición de curvas reales vs. modelo teórico.
2. **Pestaña 2: "Ficha Técnica INV"**
   * *Controles:* `st.selectbox` de Variedad con búsqueda incremental sobre 515 cultivares, selector de tipo de flor, visualizador de parámetros fenológicos (días ciclo, día pico, semanas de floración).
3. **Pestaña 3: "Programación de Labores en Cultivo"**
   * *Controles:* Selectores de semana de ejecución, cuadrilla y bloque.
   * *Anidación Detectada:* Contiene dos sub-pestañas internas anidadas: `tab_desb, tab_arr = st.tabs(["Sábana de Desbotone", "Sábana de Arranques de Camas"])`.
   * *Acciones:* Botón de descarga para despacho a supervisores de campo.
4. **Pestaña 4: "Ingreso y Simulación de Datos"**
   * *Controles:* `st.file_uploader` para ingesta de registros de datalake, sliders de simulación de parámetro $\alpha$ (0.05 a 1.0) y botón de re-calibración matemática.

### d) Tarjetas KPI y Lógica Matemática / Gobernanza
* **KPIs Actuales:** Utiliza llamadas a `render_fiori_status_band` en lugar de las tarjetas oficiales `render_fiori_kpi_cards`. Métricas: "Días Ciclo Promedio", "WAPE Calibrado", "Varianza Pico", "Camas por Intervenir".
* **Lógica Matemática del Backend (`curvas_service.py`):**
  * *Suavizamiento Exponencial de Floración:*
    $$S_t = \alpha \cdot Y_t + (1 - \alpha) \cdot S_{t-1}$$
  * *Métrica de Error Ponderado (WAPE):*
    $$\text{WAPE} = \frac{\sum_{t=1}^{T} |Y_t - \hat{Y}_t|}{\sum_{t=1}^{T} Y_t} \times 100\%$$
  * *Proyección de Desbotone Agronómico:*
    $$\text{Semana}_{\text{desbotone}} = \text{Semana}_{\text{siembra}} + \left\lceil \frac{\text{Días Desbotone}}{7} \right\rceil$$
  * *Proyección de Arranque de Camas (Erradicación):*
    $$\text{Semana}_{\text{arranque}} = \text{Semana}_{\text{siembra}} + \left\lceil \frac{\text{Días Ciclo Vegetativo}}{7} \right\rceil$$
* **Gobernanza:** Parámetros leídos dinámicamente desde `EspecieCultivoConfig` en `config_provider.py`.

### e) Diagnóstico de Gráficas, Tablas y Brechas Corporativas
* **Gráficas:** Emplea Plotly Graph Objects (`go.Figure`).
  * *Brecha de Leyenda:* En la línea 302 de `curvas_ui.py`, la leyenda está posicionada en `x=1, xanchor="right"`, chocando con la barra de herramientas de Plotly. Requiere reubicación a `x=0, xanchor="left", y=1.14`.
* **Tablas:** Las sábanas de desbotone y arranque se renderizan con `render_fiori_table_html`, pero las tablas intermedias de parámetros usan `st.dataframe` sin formato corporativo.
* **Brechas Críticas Detectadas:**
  1. *Sub-pestañas anidadas en Pestaña 3:* Infracción del estándar Fiori de jerarquía plana de nivel único.
  2. *Uso de `render_fiori_status_band`:* Desalineado del componente satinado `render_fiori_kpi_cards`.
  3. *Emojis remanentes:* Carácter `ℹ️` presente en líneas 210, 744, 817 y 909.

---

## 3. Módulo 8: Comité y Actas S&OP

### a) Archivos Python y Tablas SQLite Involucradas
* **Capa de Presentación UI:**
  * `app/ui/main_ui.py`: Líneas 320 a 665 (345 líneas de renderizado embebido en el router principal).
  * `app/ui/actas_ui.py`: 487 líneas de código (módulo alterno desvinculado parcialmente).
* **Capa de Servicios:** `app/services/produccion_service.py` (973 líneas de código).
* **Tablas SQLite Operativas (`data/planeacion.db`):**
  * `actas_sop`: 1 registro maestro de acta formalizada.
  * `actas_sop_compromisos`: 3 registros de compromisos y asignaciones RACI.
  * `planes_anuales_corporativos`: 1 registro de meta presupuestal.
  * `plan_aprobado`: 2,717 filas del plan oficial congelado.

### b) Propósito de Negocio y Evaluación de Nombre Ejecutivo
* **Propósito en la Cadena S&OP:** Es el punto de control neurálgico del ciclo mensual S&OP. Consolida el consenso entre Dirección General, Operaciones, Ventas y Finanzas. Formaliza el cierre del mes anterior, ratifica el plan comercial, aprueba la ventana en piedra y registra los compromisos y firmas del comité.
* **Evaluación del Nombre en Menú Lateral:**
  * *Nombre Actual:* "Comité y Actas S&OP".
  * *Diagnóstico:* Cumple al 100% con la taxonomía estándar APICS/ASCM para la fase de Executive S&OP. Se mantiene sin cambios.

### c) Inventario de Pestañas, Filtros y Controles Interactivos
El punto de renderizado activo en producción (`main_ui.py`) despliega 2 pestañas ejecutivas:

1. **Pestaña 1: "Planificación y Contrapropuesta"**
   * *Controles:* Selector de escenario de planificación, comparativa de demanda presupuestada vs. capacidad real instalada, visualización de cuotas para San Valentín, Madres y Everyday.
   * *Acciones:* Botón de "Aprobar Contrapropuesta y Congelar Plan".
2. **Pestaña 2: "Gestión de Distribución MVA"**
   * *Controles:* Selector de flor y variedad, distribución de cuotas de esquejes por semana.
   * *Componentes:* Sub-tablas con `st.data_editor` para ajuste manual de cuotas asignadas.

*(Nota: En `app/ui/actas_ui.py` existe una versión con pestañas de "Histórico de Actas", "Registrar Nueva Acta" y "Compromisos y Seguimiento RACI" que se encuentra desarticulada del flujo de `main_ui.py`).*

### d) Tarjetas KPI y Lógica Matemática / Gobernanza
* **KPIs Actuales:** Utiliza `render_fiori_kpi_cards` con tarjetas para:
  1. *Cumplimiento de Plan (%):* $\frac{\text{Producción Programada}}{\text{Presupuesto Comercial}} \times 100\%$
  2. *Capacidad Saturada (Camas):* Camas ocupadas vs. Capacidad Nominal (928 camas).
  3. *Brecha Neta (Tallos):* Oferta Proyectada - Demanda Confirmada.
  4. *Compromisos Abiertos:* Conteo en `actas_sop_compromisos` con estado "Pendiente".
* **Gobernanza:** Valida que el plan no exceda el 105% de capacidad de camas antes de permitir el congelamiento formal en base de datos.

### e) Diagnóstico de Gráficas, Tablas y Brechas Corporativas
* **Deuda Arquitectónica Crítica:** Existen 345 líneas de código de interfaz de usuario incrustadas directamente dentro de `app/ui/main_ui.py` (`def _render_comite_actas`), generando dispersión y deuda técnica con respecto a `app/ui/actas_ui.py`.
* **Tablas:** Emplea `st.data_editor` directamente en pantalla sin contenedor de contención de altura dinámica, provocando estiramiento vertical en pantallas de baja resolución.
* **Cero Emojis:** El módulo ya cumple con la regla de Cero Emojis en sus textos ejecutivos.

---

## 4. Módulo 9: Programación y Corte Diario

### a) Archivos Python y Tablas SQLite Involucradas
* **Capa de Presentación UI:** `app/ui/corte_ui.py` (460 líneas de código).
* **Capa de Servicios:** `app/services/corte_service.py` (494 líneas de código).
* **Tablas SQLite Operativas (`data/planeacion.db`):**
  * `programacion_corte_diario`: Estructura transaccional para el desglose diario por cuadrilla.
  * `siembras_activas`: 260 registros de camas en suelo para determinación de fecha de corte.
  * `camas_fisicas`: 928 camas registradas con su ubicación física por bloque y nave.

### b) Propósito de Negocio y Evaluación de Nombre Ejecutivo
* **Propósito en la Cadena S&OP:** Desagrega el forecast semanal de corte del Plan Aprobado en una programación operativa diaria (Lunes a Sábado). Asigna lotes a cosechar por variedad, balancea la carga de tallos por cuadrilla según rendimientos nominales y genera la orden de trabajo para supervisores de campo.
* **Evaluación del Nombre en Menú Lateral:**
  * *Nombre Actual:* "Programación y Corte Diario".
  * *Diagnóstico:* Denominación exacta, clara y funcional para los líderes de campo y gerencia de producción. Se mantiene.

### c) Inventario de Pestañas, Filtros y Controles Interactivos
El módulo opera mediante 2 pestañas estructuradas:

1. **Pestaña 1: "Distribución de Corte Diario"**
   * *Filtros de Cabecera:* Selector de Semana de Corte (S202647 por defecto), selector de Fecha de Inicio de Jornada y selector multivariedad.
   * *Acciones:* Botón de cálculo de corte automático balanceado por cuadrilla y exportador de sábanas operativas.
2. **Pestaña 2: "Seguimiento y Balance de Temporadas"**
   * *Controles:* Selector de Temporada (Everyday, Madres, San Valentín), visualización de tallos cosechados acumulados vs. plan de corte presupuestado.

### d) Tarjetas KPI y Lógica Matemática / Gobernanza
* **KPIs Superiores (Fiori Horizon):**
  1. *Tallos a Cosechar:* Sumatoria total de tallos en punto de corte de la semana.
  2. *Camas a Intervenir:* Recuento de camas físicas únicas a cosechar.
  3. *Jornales Requeridos:* Estimación de mano de obra según rendimiento.
  4. *Rendimiento Promedio:* Estándar nominal de cosecha (tallos/hora).
* **Fórmulas de Mano de Obra y Capacidad:**
  $$\text{Horas Totales Requeridas} = \frac{\sum \text{Tallos Programados}}{\text{Rendimiento Nominal (tallos/h)}}$$
  $$\text{Jornales Requeridos} = \frac{\text{Horas Totales Requeridas}}{\text{Jornada Laboral Efectiva (h)}}$$
* **Gobernanza:** Los rendimientos y jornadas se leen directamente de `OperacionGobernanzaConfig` (500 tallos/h y 46 h/semana estándar).

### e) Diagnóstico de Gráficas, Tablas y Brechas Corporativas
* **Gráficas:** Gráfico Plotly de barras de distribución por bloque/día. Posición de leyenda: Lado derecho (`x=1.0, xanchor="right"`), requiriendo alineación a la izquierda.
* **Tablas:** Utiliza `render_fiori_table_html` en la sábana de corte con buena presentación.
* **Brechas Detectadas:**
  * Emojis remanentes: Presencia de `ℹ️` en las líneas 86, 221 y 349.
  * Leyenda de gráfico desalineada respecto a la directriz corporativa S&OP (`x=0, xanchor="left", y=1.14"`).

---

## 5. Módulo 10: Parametrización y Gobernanza

### a) Archivos Python y Tablas SQLite Involucradas
* **Capa de Presentación UI:** `app/ui/parametrizacion_ui.py` (576 líneas de código).
* **Capa de Configuración Central:**
  * `app/core/config_provider.py` (503 líneas de código).
  * `app/models/config_models.py` (220 líneas de código).
  * `app/services/database_sync_service.py` (350 líneas de código).
* **Tablas SQLite Operativas (`data/planeacion.db`):**
  * `tenant_brand_config`: 1 registro (identidad corporativa, razón social, monograma, unidades).
  * `sede_config`: 1 registro (capacidad de camas sede Chía, corte de reducción, m²).
  * `especie_cultivo_config`: 3 registros (Carnation, Mini Carnation, Standard).
  * `operacion_gobernanza_config`: 1 registro (horizontes, ventana en piedra, buffers).
  * Tablas maestras sincronizadas: `camas_fisicas`, `siembras_activas`, `ejecucion_siembra_detalle`, `plan_aprobado`, `plan_aprobado_detallado`, `pedidos_consolidados`, `datalake_ejecuciones`, `cierres_semanales_enraizamiento`.

### b) Propósito de Negocio y Evaluación de Nombre Ejecutivo
* **Propósito en la Cadena S&OP:** Consola maestra de administración del sistema. Permite personalizar la plataforma bajo arquitectura White-Label (marca, monograma, títulos), administrar el catálogo dinámico de especies agronómicas y sus ciclos, gobernar las capacidades físicas de finca, estandarizar las jornadas y rendimientos laborales, y coordinar la sincronización bi-direccional entre archivos maestros y SQLite.
* **Evaluación del Nombre en Menú Lateral:**
  * *Nombre Actual:* "Parametrización y Gobernanza".
  * *Diagnóstico:* Denominación ejecutiva de alto nivel, adecuada y formal. Se mantiene sin modificaciones.

### c) Inventario de Pestañas, Filtros y Controles Interactivos
Estructurado en 5 pestañas de configuración:

1. **Pestaña 1: "Identidad y Marca"**
   * *Formulario:* Razón Social, Nombre Comercial, App Title, Monograma (sigla de 4 caracteres), Versión, Copyright, Unidades de Dominio (Área, Propagación, Cosecha, Envase). Botón de guardado con invalidación de caché.
2. **Pestaña 2: "Cultivos y Fenología"**
   * *Controles:* Tabla resumen de especies activas, `st.selectbox` ("+ Nuevo Cultivo..." o cultivar existente), `st.color_picker` para paleta gráfica, entradas numéricas para densidad estándar (5,200), densidades reales, días de ciclo (84 días), día pico (70) y días de desbotone (35).
3. **Pestaña 3: "Capacidad e Infraestructura"**
   * *Formulario:* Camas comerciales vigentes (928), camas post-reducción, camas I+D (INV), semana de corte de reducción, m² productivos, áreas netas de cama, metas de productividad (tallos/m²/año) y umbrales semafóricos (90%, 100%, 105%).
4. **Pestaña 4: "Mano de Obra y Calendario"**
   * *Formulario:* Jornadas laborales semanales (Propagación y Corte, Estándar vs. Temporada Alta), rendimientos nominales unificados (normal, refuerzo, aprendizaje, siembra en campo). Visualizador de 18 días festivos colombianos (Ley Emiliani).
5. **Pestaña 5: "Gobernanza S&OP y Datos Maestros"**
   * *Formulario:* Horizontes de planeación (Corto 12w, Mediano 24w, Largo 52w), ventana congelada (24 semanas en piedra), techo buffer (105%), tolerancias de cancelación y umbrales de compensación.
   * *Consola de Sincronización:* Tabla de estado físico de 8 archivos maestros en disco vs. SQLite con botón de "Ejecutar Sincronización Total".
   * *Cargadores Manuales:* 3 contenedores con `st.file_uploader` para Catálogo de Variedades, Plano de Siembra y Pedido Consolidado Master.

### d) Tarjetas KPI y Lógica Matemática / Gobernanza
* **KPIs Superiores (Fiori Horizon):**
  1. *Organización Activa:* Razón social y App Title vigentes.
  2. *Capacidad Comercial:* Camas vigentes y corte de reducción.
  3. *Catálogo de Cultivos:* Conteo de especies agronómicas activas.
  4. *Ventana de Congelamiento:* Semanas en piedra y techo buffer.
* **Gobernanza:** Almacenamiento seguro en SQLite e invalidación inmediata del caché mediante `invalidate_config_cache()`, propagando los cambios en caliente a todos los módulos.

### e) Diagnóstico de Gráficas, Tablas y Brechas Corporativas
* **Tablas:** Emplea `st.dataframe` sin personalización en el catálogo de especies, tabla de festivos y tabla de sincronización de archivos maestros.
* **Cero Emojis:** Limpio al 100% de emojis decorativos.
* **Brechas:** Requiere integrar `render_fiori_table_html` en las tablas de visualización y estandarizar los botones de sincronización con el Fiori Table Toolbar.

---

## 6. Módulo 11: Gestión de Usuarios

### a) Archivos Python y Tablas SQLite Involucradas
* **Capa de Presentación UI:** `app/ui/usuarios_ui.py` (212 líneas de código).
* **Capa de Autenticación y Criptografía:** `app/core/auth.py` (345 líneas de código).
* **Tablas SQLite Operativas (`data/planeacion.db`):**
  * `usuarios`: 3 registros de prueba/operación (`admin`, `planeador`, `operador`).

### b) Propósito de Negocio y Evaluación de Nombre Ejecutivo
* **Propósito en la Cadena S&OP:** Garantiza la seguridad perimetral y el cumplimiento del principio de menor privilegio mediante Control de Acceso Basado en Roles (RBAC). Permite el alta de usuarios, asignación de perfiles (Administrador, Planeador, Operador), reseteo de claves y suspensión de accesos.
* **Evaluación del Nombre en Menú Lateral:**
  * *Nombre Actual:* "Gestión de Usuarios".
  * *Diagnóstico:* Adecuado y comprensible. Para un estándar bancario/farmacéutico S&OP se sugiere evolucionarlo a **"Seguridad y Usuarios (RBAC)"**.

### c) Inventario de Pestañas, Filtros y Controles Interactivos
El módulo opera mediante 3 pestañas protegidas por verificación de rol (`RolUsuario.ADMINISTRADOR`):

1. **Pestaña 1: "Directorio de Usuarios"**
   * *Visualización:* Directorio de cuentas con ID, Usuario, Nombre Completo, Email, Rol, Estado (Activo/Bloqueado) y Último Acceso.
2. **Pestaña 2: "Registrar Nuevo Usuario"**
   * *Formulario:* Nombre de usuario (login), Nombre completo, Correo electrónico, Selector de Rol RBAC, Contraseña temporal y confirmación.
3. **Pestaña 3: "Modificar Rol y Credenciales"**
   * *Controles:* Selector de usuario registrado, selector de nuevo rol RBAC, toggle de activación/bloqueo de cuenta, y sub-formulario para reseteo forzoso de contraseña.

### d) Tarjetas KPI y Lógica Matemática / Gobernanza
* **KPIs Superiores (Fiori Horizon):**
  1. *Total de Cuentas:* Número de registros en base de datos.
  2. *Cuentas Activas:* Conteo con bandera `activo = True`.
  3. *Administradores:* Conteo con privilegio de control total.
  4. *Planeadores / Operadores:* Balance de perfiles operativos.
* **Seguridad Criptográfica:** Hashing mediante Bcrypt con 12 rondas de salting (`bcrypt.gensalt(12)`). Validación de longitud mínima (6 caracteres) y formato seguro de username.

### e) Diagnóstico de Gráficas, Tablas y Brechas Corporativas
* **Brecha de Regla 1 (Zero-Scroll):** La tabla de usuarios utiliza `render_fiori_table_html(df_usuarios, max_height="380px")` con una altura forzada hardcoded de 380px, lo que genera scroll parásito innecesario cuando hay pocos registros o trunca la vista en pantallas pequeñas.
* **Cero Emojis:** Cumple plenamente con la regla de Cero Emojis.

---

## 7. Matriz Comparativa Consolidada de Brechas Técnicas (M7 a M11)

| Módulo | Nombre Actual | Nombre Ejecutivo Recomendado | Motor Gráfico / Posición Leyenda | Motor de Tablas Principal | Brechas Críticas Detectadas |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **M07** | Curvas e Índices (Campo) | Calibración Agronómica y Curvas | Plotly (Leyenda Derecha `x=1`) | Mixto (`render_fiori_table_html` + `st.dataframe`) | Sub-pestañas anidadas en Tab 3; uso de `render_fiori_status_band`; emojis `ℹ️`. |
| **M08** | Comité y Actas S&OP | Comité y Actas S&OP *(Aprobado)* | N/A (Enfoque tabular) | `render_fiori_table_html` + `st.data_editor` | 345 líneas de UI inline en `main_ui.py`; `st.data_editor` con altura rígida. |
| **M09** | Programación y Corte Diario | Programación y Corte Diario *(Aprobado)* | Plotly (Leyenda Derecha `x=1.0`) | `render_fiori_table_html` | Leyenda derecha en Plotly; emojis `ℹ️` en textos de ayuda. |
| **M10** | Parametrización y Gobernanza | Parametrización y Gobernanza *(Aprobado)* | N/A (Configurador) | `st.dataframe` genérico | Tablas sin Fiori CSS; falta Fiori Table Toolbar para exportar sincronizaciones. |
| **M11** | Gestión de Usuarios | Seguridad y Usuarios (RBAC) | N/A (Seguridad) | `render_fiori_table_html` | Altura forzada fija `max_height="380px"`; falta Toolbar de exportación a CSV. |

---

## 8. Certificación de Evidencia Visual y Conclusión

Se ha compilado el documento PDF institucional con la evidencia gráfica completa de todas las pestañas de los módulos M7 a M11 en:
* **Ruta de Evidencia:** `docs/auditoria/07_11_Evidencia_Visual_Restantes.pdf`
* **Especificaciones:** Landscape A4, membrete institucional, paginación dinámica (`NumberedCanvas`), resolución nativa Full HD (1920x1080).

El sistema se mantiene en operación limpia en `http://localhost:8501` sin haber alterado ningún archivo de la carpeta `app/`.
