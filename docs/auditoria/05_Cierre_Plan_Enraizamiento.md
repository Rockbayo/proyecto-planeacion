# Informe de Estandarización y Aseguramiento: Control 1.5 - Programación de Enraizamiento

**Fecha de Cierre:** 13 de Noviembre de 2026  
**Módulo Auditado:** Control 1.5 - `Programación de Enraizamiento`  
**Archivos Intervenidos:**
- [`app/ui/enraizamiento_ui.py`](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/ui/enraizamiento_ui.py)
- [`app/ui/main_ui.py`](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/ui/main_ui.py)
- [`app/ui/fiori_components.py`](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/ui/fiori_components.py)
- [`app/ui/dashboard_sop_ui.py`](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/ui/dashboard_sop_ui.py)
- [`app/core/auth.py`](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/core/auth.py)
- [`docs/auditoria/05_Radiografia_Plan_Enraizamiento.md`](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/05_Radiografia_Plan_Enraizamiento.md)

---

## 1. Resumen Ejecutivo de la Intervención

Se completó la estandarización y blindaje de alta criticidad para el módulo **Control 1.5**, renombrado con precisión ejecutiva a **"Programación de Enraizamiento"**. 

Se respetó con estricta rigurosidad la lógica matemática subyacente y las reglas de negocio agronómicas ($W+3$, bandejas de 112 cavidades, densidad de 5,200 esquejes/cama y deducción de stock en cuarto frío). Las intervenciones resolvieron la fragmentación de interfaces (eliminando sub-pestañas anidadas), incorporaron visualización ejecutiva en Plotly con paleta `sop_mineral`, blindaron la transacción de descuento de inventario contra descuadres operativos y adoptaron el estándar SAP Fiori Table Toolbar.

---

## 2. Detalle de Mejoras por Pestaña

### Navegación y Nomenclatura Global
* **Renombramiento Oficial:** De *"Plan de Enraizamiento"* a **"Programación de Enraizamiento"**, alineándolo con su rol operativo semanal de asignación de días y mesas de propagación.
* **Sincronización:** Actualizado en RBAC (`auth.py`), metadata y enrutador (`main_ui.py`), navegación amigable (`fiori_components.py`) y botones de acceso rápido (`dashboard_sop_ui.py`).

### Pestaña 1: Inventario Cuarto Frío
* **SAP Fiori Toolbar:** El botón de descarga Excel se unificó en la misma fila del encabezado (`st.columns([4, 1], vertical_alignment="bottom")`), eliminando saltos visuales.

### Pestaña 2: Plano Operativo Semanal
* **Eliminación de Sub-Pestañas Anidadas:** Se suprimió `st.tabs` anidado, reemplazándolo por un selector horizontal `st.radio(..., horizontal=True)` con tres vistas:
  1. *Plano Detallado*
  2. *Doble Verificación S&OP*
  3. *Jornada y Cuadrilla*
* **Plotly sop_mineral en Cuadrilla:** Se incorporó un gráfico de barras ejecutivo que evalúa la carga diaria de horas requeridas vs. el techo de horas laborales disponibles:
  - **Azul Zafiro (`#1E40AF`):** Carga diaria dentro de la capacidad laboral.
  - **Rojo Alerta (`#DC2626`):** Días con sobrecarga laboral.
  - **Línea Grafito Punteada (`#0F172A`):** Techo de horas disponibles ($\text{Jornada} \times \text{Operarios}$).
* **Sustitución de Bloques LaTeX Masivos:** La sección de doble verificación reemplazó textos matemáticos extensos por tarjetas ejecutivas y un expander técnico colapsable.

### Pestaña 3: Registro de Ejecutado Real
* **Bloqueo de Seguridad Transaccional:** Se implementó una regla determinística contra descuadres:
  - Si $\text{Saldo Ejecutado} \neq 0$ ($\text{Real} \neq \text{Programado}$):
    - El botón *"Aprobar Semana y Descontar Inventario"* se deshabilita (`disabled=True`).
    - Se despliega una alerta preventiva (`st.warning`) indicando el descuadre exacto en esquejes y solicitando conciliar antes de afectar inventario.
  - En el formulario de edición activa (`btn_aprob_ejec_edit`), se valida que la suma de esquejes reales coincida con el plan antes de ejecutar el descuento en cuarto frío, evitando desbalances accidentales.
* **Toolbar Superior:** Se integró el botón *"📥 Exportar Excel"* al nivel del título de la tabla.

### Pestaña 4: Trasplante a Campo (W+3)
* **Limpieza de Espaciadores Forzados:** Se eliminaron los bloques `<div style='height: 28px;'></div>`.
* **Toolbar Fiori:** Los filtros se ubicaron en una primera fila limpia y los botones *"📄 Descargar PDF (1 pág)"* y *"📥 Descargar Excel"* se alinearon perfectamente con el título mediante `st.columns([3.0, 1.2, 1.0], vertical_alignment="bottom")`.

### Pestaña 5: Histórico y Trazabilidad
* **Eliminación de Sub-Pestañas:** Se sustituyó `st.tabs` por un `st.radio` horizontal plano (`"Detalle de Registros Históricos"` y `"Resumen Consolidado por Semana"`).
* **Toolbar Fiori:** Botón *"📥 Exportar Excel"* integrado directamente en la barra de herramientas superior.

---

## 3. Matriz de Verificación de Integridad

| Componente | Estado Anterior | Estado Actualizado | Validación |
| :--- | :--- | :--- | :--- |
| **Nombre Módulo** | Plan de Enraizamiento | Programación de Enraizamiento | Sincronizado en 5 archivos |
| **Sub-Pestañas Pestaña 2** | `st.tabs` anidadas | `st.radio` horizontal | Flujo continuo sin tabs anidados |
| **Gráfica Cuadrilla** | Solo tabla numérica | Plotly nativo `sop_mineral` con alertas | Umbrales dinámicos probados |
| **Aprobación Transaccional** | Habilitada con descuadre | `disabled=True` si $\Delta \neq 0$ | Cero riesgo de descalce de stock |
| **Espaciadores HTML P4** | Divs vacíos forzados (28px) | Removidos, flexbox nativo Streamlit | Alineación perfecta Fiori |
| **Sub-Pestañas Pestaña 5** | `st.tabs` anidadas | `st.radio` horizontal | Eliminadas sub-pestañas |
| **Fórmulas Agronómicas** | Fórmulas base intactas | Intactas ($W+3$, 112 cav., 5200/cama) | 100% Preservadas |

---

## 4. Estado de Servicios y Compilación

* **Sintaxis Python:** Verificada con `python -m py_compile` (0 advertencias, 0 errores).
* **Servidor Streamlit:** Daemon ejecutándose en `http://localhost:8501` con estado `HTTP 200 OK`.
