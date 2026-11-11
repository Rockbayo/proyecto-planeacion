# 📘 Documentación Integral del Sistema de Planeación S&OP Florícola
**Fecha:** 11 de Noviembre de 2026  
**Versión:** 2.5 — Producción y Gobernanza S&OP  
**Autor:** Antigravity & Equipo de Planeación  

---

## 1. Resumen Ejecutivo y Arquitectura Global

El Sistema de Planeación Florícola 2.0 es una plataforma analítica y operativa de **Sales & Operations Planning (S&OP)** diseñada para sincronizar la demanda comercial, la ocupación física de suelo (1.120 camas comerciales) y la cadena de suministro de material vegetal (esquejes, enraizamiento, pedidos y cancelaciones) dentro de una **Ventana Congelada en Piedra de 24 Semanas Consecutivas**.

```mermaid
flowchart TD
    subgraph S_OP ["Gobernanza S&OP (Demanda y Campo)"]
        PA["Plan Aprobado (Capacidad de Demanda)"]
        IV["Inventario Vivo en Suelo (Siembra Actual)"]
        FC["ForeCast 52 Semanas (MVA + Curvas Históricas)"]
    end

    subgraph MOTOR ["Motor de Optimización y Paridad"]
        EXT["Módulo Extemporáneos (Déficit < 95% Plan)"]
        CANC["Módulo Cancelaciones (Excedente > 105% Plan)"]
        SUELO["Gobernanza Capacidad Suelo (Techo 1,120 Camas)"]
        HOMBRO["Compensación Hombros (±1 Semana Cosecha)"]
    end

    subgraph EJECUCION ["Cadena de Ejecución Operativa"]
        ERP["Matriz Estándar ERP (Consolidado Semanal)"]
        CEDULA["Cédulas de Enraizamiento (Bandejas 128 / 200)"]
        FRIO["Protocolo de Cuarto Frío (2-4°C / Lead Time)"]
    end

    PA --> FC
    IV --> FC
    FC --> EXT
    FC --> CANC
    SUELO --> EXT
    HOMBRO --> CANC
    EXT --> ERP
    CANC --> ERP
    ERP --> CEDULA
    CEDULA --> FRIO
```

---

## 2. Motor de Cancelaciones y Extemporáneos: Reglas de Negocio Vigentes

El sistema opera bajo reglas simétricas y matemáticamente blindadas para evitar oscilaciones (*bullwhip effect*) y proteger tanto la relación con el proveedor como el cumplimiento del plan comercial:

### 2.1. Regla del Techo Buffer al 105% (Detección de Excedentes)
* **Objetivo:** Ninguna cancelación se genera por variaciones menores del pronóstico.
* **Fórmula:** 
  $$\text{Excedente Bruto} = \max(0, \text{Tallos Forecast} - \text{Plan Aprobado} \times 1.05)$$
* **Balance a Nivel Color:** Los excedentes se netean a nivel del grupo `[Flor, Color, Semana]` para que un exceso en una variedad compense el faltante de otra variedad del mismo color antes de emitir cualquier cancelación.

### 2.2. Regla del Piso del 95% (Protección Inviolable del Plan)
* **Objetivo:** Blindar la finca contra desabastecimiento comercial.
* **Restricción:** Tras cualquier propuesta de cancelación, el saldo proyectado de la variedad debe permanecer $\ge 95\%$ del Plan Aprobado:
  $$\text{Tallos Restantes} = \text{Tallos Forecast} - (\text{Camas a Cancelar} \times 5.200 \times \text{Aprovechamiento}) \ge \text{Plan Aprobado} \times 0.95$$
* Si una cancelación de $N$ camas rompe este piso, el algoritmo reduce automáticamente la cantidad de camas a cancelar hasta el máximo entero que mantenga el cumplimiento $\ge 95\%$.

### 2.3. Compensación Bidireccional de Hombros ($\pm 1$ Semana de Cosecha)
* **Principio Biológico:** La flor no florece en un instante matemático exacto; la curva de dispersión fenológica permite cosechar flor entre 3 y 7 días antes o después del pico.
* **Mecanismo:** Si en la semana $w-1$ o $w+1$ la variedad presenta un déficit frente al $95\%$ de su plan, el excedente de la semana $w$ **se reserva biológicamente como amortiguador** y se descuenta del volumen cancelable:
  $$\text{Excedente Efectivo} = \max(0, \text{Excedente Neto} - \text{Déficit Hombro Adjacent})$$

### 2.4. Ciclo Fenológico Dinámico por Variedad (+3 Días de Tolerancia)
* En lugar de fijar una ventana estática arbitraria de $\pm 7$ días en cuarto frío o en floración, el sistema consulta los días exactos de ciclo de cada variedad desde la base de datos `variedades.dias_ciclo` (con fallback a 84 días) y añade una tolerancia agronómica máxima de **+3 días**.

### 2.5. Validación de Capacidad Instalada en Suelo (1.120 Camas Semanales)
* En la generación de extemporáneos, cada requerimiento valida la semana proyectada de siembra contra la ocupación total calculada a 52 semanas:
  * **🟢 Siembra Directa:** Cuando la ocupación proyectada de la semana es $\le 1.120$ camas.
  * **🟡 Requiere Sustitución Quirúrgica:** Cuando la semana excede las 1.120 camas, indicando que debe liberarse suelo de mayor volumen o retrasar siembra mediante cuarto frío (hasta 14 días a 2–4°C).

### 2.6. Blindaje de Proceso y Exclusión Mutua entre los 3 Pedidos
* **1. Pedido Mensual (Horizonte Firme $\ge 24$ Semanas):**
  * Programa regular consolidado de compras a largo plazo. Establece la base contractual con proveedores y propagación.
* **2. Pedido Extemporáneo (Ventana Congelada $< 24$ Semanas):**
  * Adiciones reactivas para cubrir quiebres fitosanitarios o desajustes biológicos que dejen la proyección por debajo del $95\%$ del plan.
* **3. Cancelaciones (Ventana Congelada $< 24$ Semanas):**
  * Reducciones de sobrecupos que superen el techo buffer del $105\%$, respetando lead time de preaviso y acotados al volumen previamente confirmado.
* **4. Regla de Exclusión Mutua (Anti-Doble Vía):**
  * Si una variedad en una semana de recepción tiene un **Pedido Extemporáneo activo**, queda **estrictamente blindada y excluida de sugerencias de cancelación** en esa misma semana.
  * Si una variedad tiene una **Cancelación activa** en una semana, queda **excluida de sugerencias de extemporáneos** en esa misma semana.
  * En la pestaña **Conciliación S&OP**, el auditor verifica automáticamente que $\text{Solapamientos} = 0$, asegurando paridad y congruencia absoluta.

---

## 3. Arquitectura del Módulo de Cédulas y Enraizamiento (Módulos 7 y 8)

| Componente | Funcionalidad Implementada | Estado |
| :--- | :--- | :--- |
| **Cédulas de Enraizamiento** | Desglose por variedad, bandeja (128 / 200), esquejes por cama (5.200) y fecha de clavado. | 🟢 Operativo |
| **Planos Visuales de Enraizamiento** | Distribución espacial multi-bloque de camas con semaforización de ocupación. | 🟢 Operativo |
| **Cierre Semanal de Enraizamiento** | Registro de ejecución real vs programado, mermas de esqueje y descarte agronómico. | 🟢 Operativo |
| **Exportación a Formatos Operativos** | Generación de matrices Excel con validación de lead times y formatos estandarizados. | 🟢 Operativo |

---

## 4. Control de Acceso Basado en Roles (RBAC) y Dashboard S&OP (Módulo 0)

* **Autenticación Centralizada ([`app/core/auth.py`](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/core/auth.py)):**
  * Roles configurados: `GERENTE`, `PLANIFICADOR`, `OPERADOR`, `AUDITOR`.
  * Sesión protegida en Streamlit con reseteo de módulos al cerrar sesión.
* **Dashboard Ejecutivo S&OP ([`app/ui/dashboard_sop_ui.py`](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/ui/dashboard_sop_ui.py)):**
  * Tarjetas KPI Fiori con métricas de paridad de esquejes, ocupación de camas, cumplimiento comercial y alertas de quiebre de stock.
* **Gestión de Usuarios ([`app/ui/usuarios_ui.py`](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/ui/usuarios_ui.py)):**
  * Interfaz administrativa para creación, edición de roles y cambio de contraseñas con hash seguro.

---

## 5. Auditoría Técnica y Depuración de Código Huérfano

Durante esta jornada se ejecutó un saneamiento profundo del repositorio:

1. **Eliminación de Scripts Temporales:**
   * Se eliminaron 18 scripts de prueba y depuración en `scratch/` (`test_*.py`, `simulate_*.py`, `debug_*.py`), dejando el directorio limpio con su `.gitkeep`.
2. **Eliminación de Archivos Basura y Descargas Duplicadas:**
   * Se eliminó el archivo `Cancelacion_Consolidada_24w_S202647_S202716 (6).xlsx` derivado de descargas repetidas del navegador.
3. **Limpieza de Imports Huérfanos:**
   * Depurados imports no utilizados en [`scripts/export_plataforma.py`](file:///c:/Users/oscar.robayo/Proyecto_planeacion/scripts/export_plataforma.py) (`generar_forecast_13wk`, `SessionLocal`) y [`scripts/ingestar_variedades.py`](file:///c:/Users/oscar.robayo/Proyecto_planeacion/scripts/ingestar_variedades.py) (`numpy`).
4. **Optimización de Estilos CSS ([`app/ui/styles.py`](file:///c:/Users/oscar.robayo/Proyecto_planeacion/app/ui/styles.py)):**
   * Eliminadas más de 3.100 líneas de reglas CSS duplicadas y estilos no utilizados.
5. **Verificación Estática Pyflakes:**
   * El paquete completo `app` y `scripts` compila con **0 errores y 0 advertencias**.

---

## 6. Inventario de Datos Operativos Consolidados

* **Base de Datos SQLite:** [`data/planeacion.db`](file:///c:/Users/oscar.robayo/Proyecto_planeacion/data/planeacion.db) (3.02 MB) — Estructura íntegra con tablas de variedades, siembras, curvas, pedidos y usuarios.
* **Plan Aprobado Detallado:** [`Plan_Aprobado_Detallado.csv`](file:///c:/Users/oscar.robayo/Proyecto_planeacion/Plan_Aprobado_Detallado.csv) — 265 KB con las 52 semanas de demanda oficial.
* **Histórico de Curvas:** [`Historico_Curvas.csv`](file:///c:/Users/oscar.robayo/Proyecto_planeacion/Historico_Curvas.csv) — 203 KB con parámetros de calibración biológica actualizados.
* **Pedido Maestro S&OP:** [`PedidoConsolidado_master.xlsx`](file:///c:/Users/oscar.robayo/Proyecto_planeacion/PedidoConsolidado_master.xlsx) sincronizado con SQLite.
* **Pedidos de Soporte Operativo:** `PedidoExtemporaneo234.xlsx` (885.800 esquejes), `PedidoMensual236.xlsx` y `PedidoConsolidado (3).xlsx`.
