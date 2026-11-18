<p align="center">
  <img src="app/assets/ingor_logo_horizontal.svg" alt="INGOR Planning Suite" height="72"/>
</p>

# INGOR Planning — S&OP Enterprise Suite (v2.6)

**Sistema Integrado de Planeación de Ventas y Operaciones (S&OP), Inteligencia Agronómica y Abastecimiento de Material Vegetal**  
**Software Vendor / Arquitectura:** INGOR Planning Solutions — Ing. Oscar Giovanni Robayo Olaya  
**Licenciatario Operativo (Tenant):** Jardines de Chía S.A.S.  

---

## 1. Resumen Ejecutivo y Propuesta de Valor

**INGOR Planning S&OP Enterprise Suite v2.6** es una plataforma de software de grado industrial diseñada para orquestar la cadena de suministro florícola de alto rendimiento bajo estándares de ingeniería y gobernanza analítica. La plataforma desacopla la arquitectura técnica del proveedor de software (*INGOR Planning Solutions*) de la operación agronómica del licenciatario (*Jardines de Chía S.A.S.*), consolidando un modelo operativo de planeación sincronizada en un horizonte rodante de 52 semanas.

El núcleo analítico de la suite articula de extremo a extremo la demanda comercial y la capacidad biológica del cultivo a través de **3 tramos biológicos acoplados**:

1. **Tramo 1 — Inventario Vivo en Suelo (Semanas 1 a 13 / PER13):**  
   Camas activas georreferenciadas con precisión a nivel de bloque, nave, lado y cama. El pronóstico de cosecha se calcula en tiempo real proyectando curvas fenológicas empíricas calibradas por días de vida transcurridos, integrando la acumulación térmica y el comportamiento histórico específico por variedad.
2. **Tramo 2 — Propagación y Enraizamiento ($W+3$ / Semanas 14 a 16):**  
   Control estricto de material vegetal en tránsito y propagación. Gobierna la recepción y cuarentena de esquejes en cuarto frío ($0-2^\circ\text{C}$), el plan de clavado y la permanencia de 21 días en bancos de nebulización sobre bandejas de 112 alvéolos bajo el estándar agronómico de 5,200 esquejes/cama.
3. **Tramo 3 — Abastecimiento MVA y Plan Maestro (Semanas 17 a 52 / Ventana en Piedra 24w):**  
   Cálculo volumétrico y de área para pedidos en firme a propagadores con una anticipación mínima garantizada de 24 semanas (+24w). Incorpora gestión reactiva y controlada de pedidos extemporáneos (<24w), política de cancelaciones y un mecanismo automático de "freno de mano" ante sobrecupo (>105% buffer), protegiendo en todo momento el piso comercial de ocupación fijado en el 95%.

---

## 2. Diagrama de Arquitectura del Sistema

La arquitectura está construida sobre un modelo de 4 capas de desacoplamiento estricto, garantizando alta cohesión, baja latencia y soberanía absoluta de datos sobre una única fuente de verdad (SSOT):

```mermaid
graph TD
    subgraph UI ["1. Capa de Presentacion Ejecutiva SAP Fiori Horizon"]
        FioriShell["Shellbar Corporativa & Identidad INGOR"]
        Views["11 Modulos Funcionales M01 a M11"]
        ExportEngine["Generador en RAM io.BytesIO Excel & CSV"]
        ReportLabEngine["Motor Vectorial PDF Planos & Cedulas Termicas 100x55mm"]
    end

    subgraph Security ["2. Capa de Seguridad, Gobernanza & Control"]
        RBAC["Control de Acceso Basado en Roles (RBAC: Admin, Planeador, Operador)"]
        BcryptSec["Criptografia Bcrypt 12 Rondas"]
        ConfigSingleton["ConfigProvider Singleton Reactivo (< 0.001 ms)"]
        AuditLog["Registro Transaccional de Auditoria de Accesos"]
    end

    subgraph Engines ["3. Motores Matematicos, Analiticos & Agronomicos"]
        Optimizer["Optimizador Fenologico Nelder-Mead / Powell (Minimizacion WAPE)"]
        Hamilton["Algoritmo Entero de Hamilton / Hare (Corte Diario & Ley Emiliani)"]
        BedBalancer["Balanceador Estacional de Capacidad de Camas"]
        CurveSmoother["Suavizador Estadistico de Curvas de Produccion"]
    end

    subgraph Persistence ["4. Persistencia Unica Relacional (Single Source of Truth)"]
        SQLiteDB[("data/planeacion.db (SQLite SSOT)")]
        WAL["Modo Write-Ahead Logging (WAL) & Foreign Keys ON"]
        RelTables["32 Tablas Relacionales Normalizadas"]
        Indexes["Indices Compuestos de Alto Rendimiento"]
    end

    Views --> FioriShell
    Views --> ExportEngine
    Views --> ReportLabEngine
    Views --> RBAC
    RBAC --> BcryptSec
    RBAC --> AuditLog
    Views --> ConfigSingleton
    Views --> Optimizer
    Views --> Hamilton
    Views --> BedBalancer
    Views --> CurveSmoother
    Optimizer --> SQLiteDB
    Hamilton --> SQLiteDB
    BedBalancer --> SQLiteDB
    CurveSmoother --> SQLiteDB
    ConfigSingleton --> SQLiteDB
    AuditLog --> SQLiteDB
    SQLiteDB --- WAL
    SQLiteDB --- RelTables
    SQLiteDB --- Indexes
```

---

## 3. Catálogo de los 11 Módulos Certificados (Fase 2.0)

| Código | Módulo Funcional | Propósito de Negocio | Tablas SQLite Gobernadas | Entregables Operativos Certificados |
| :--- | :--- | :--- | :--- | :--- |
| **M01** | **Dashboard Estratégico S&OP** | Visualización ejecutiva de KPIs de producción, área de cultivo, distribución por especie y estado de sincronización. | `historico_curvas`, `siembras`, `sedes_config` | Resumen PER13/PER52, conciliación de 207 camas y panel de salud operativa. |
| **M02** | **Calibración y Precisión (WAPE)** | Ajuste fino del pronóstico mediante algoritmos de optimización matemática y reducción de desvíos históricos. | `historico_curvas`, `siembras`, `calibracion_parametros` | Parámetros óptimos por especie (Cushion, Daisy, Novelty) y comparativo 52w (> 1,200 B). |
| **M03** | **Balance Oferta vs Demanda** | Cotejo semana a semana entre la curva de producción agronómica proyectada y la demanda comercial en firme. | `pedidos_consolidados`, `historico_curvas` | Matriz de superávit/déficit comercial y alertas de cumplimiento de pedidos. |
| **M04** | **Capacidad y Ocupación** | Modelado de ocupación física de camas por bloque y proyección de temporadas pico anuales (San Valentín, Madres). | `sedes_config`, `siembras` | Matriz 7 bloques × 52 semanas (> 2,000 B) y balance estacional de ocupación (> 450 B). |
| **M05** | **Plan de Enraizamiento ($W+3$)** | Control de recepción de esquejes, stock en frío ($0-2^\circ\text{C}$) y programa de siembra en camas de propagación. | `inventario_esquejes`, `ejecucion_enraizamiento`, `cierres_semanales_enraizamiento` | Cédulas térmicas $100 \times 55\text{ mm}$ a 203 DPI, plano de clavado PDF/Excel e inventario cuarto frío. |
| **M06** | **Abastecimiento MVA** | Programación de pedidos de material vegetal en ventana de 24 semanas, gestión de extemporáneos y cancelaciones. | `pedidos_consolidados`, `pedidos_extemporaneos_sop`, `cancelaciones_sop` | Matriz estándar ERP (24w), conciliación de camas y actas de variación. |
| **M07** | **Curvas y Labores Culturales** | Modelado fenológico de floración con corte de luz en cascada dual y cálculo de mano de obra en desbotone y arranques. | `historico_curvas`, `labores_culturales`, `calendario_emiliani` | Sábanas de desbotone ($1.0\text{ cama/h}$), sábanas de arranques y simulación de curvas. |
| **M08** | **Comité y Actas S&OP** | Gestión de sesiones de gobernanza, aprobación del Plan Maestro, congelamiento de 24w y catálogo Fast Track. | `plan_aprobado`, `plan_aprobado_detallado`, `fast_track_mva`, `actas_sop` | Plan Maestro CSV/Excel, Plan Detallado (52w), matriz RACI y actas oficiales de sesión. |
| **M09** | **Distribución Diaria de Cosecha** | Prorrateo estricto del volumen semanal a días laborales mediante algoritmo de Hamilton/Hare considerando festivos Emiliani. | `calendario_emiliani`, `plan_aprobado` | Plan de corte diario en 3 regímenes (Festivo 34h, Pre-pico 29h, Pico 46.5h) con diferencia 0 tallos. |
| **M10** | **Gobernanza y Tenant Multi-Sede** | Administración de parámetros globales, sedes productivas, catálogo de especies, calendario de festivos y backups. | `tenant_brand_config`, `sedes_config`, `especies_cultivo_config`, `operacion_gobernanza_config` | Reporte de integridad SQLite, catálogo multi-sede y copias de seguridad físicas en caliente `.db`. |
| **M11** | **Seguridad y Usuarios (RBAC)** | Control de acceso perimetral, autenticación Bcrypt, administración de privilegios y registro de auditoría. | `usuarios`, `auditoria_accesos` | Matriz de permisos por rol, log inmutable de accesos y blindaje anti-auto-lockout. |

---

## 4. Estándares Técnicos, Seguridad RBAC y Rendimiento Auditado

### Rendimiento Certificado
- **Consultas Relacionales Indexadas:** $< 5\text{ ms}$ sostenidos sobre índices compuestos de 32 tablas SQLite.
- **Simulación Anual de Ocupación (52 semanas):** $< 105\text{ ms}$ de tiempo de cómputo integral.
- **Pronóstico Multitramo en Caliente (PER13 + W+3 + MVA):** $< 200\text{ ms}$ de respuesta en memoria RAM.
- **Latencia del Proveedor de Configuración (`config_provider`):** $< 0.001\text{ ms}$ bajo patrón Singleton reactivo.

### Matriz de Privilegios RBAC

```
+-------------------------------------------------------------+
| Modulo Funcional            | Admin    | Planeador | Operador |
+-------------------------------------------------------------+
| M01 - Dashboard S&OP        | Acceso   | Acceso    | Acceso   |
| M02 - Calibracion Forecast  | Acceso   | Acceso    | Bloqueado|
| M03 - Balance Oferta/Demanda| Acceso   | Acceso    | Bloqueado|
| M04 - Capacidad y Camas     | Acceso   | Acceso    | Bloqueado|
| M05 - Enraizamiento (W+3)   | Acceso   | Acceso    | Acceso   |
| M06 - Abastecimiento MVA    | Acceso   | Acceso    | Bloqueado|
| M07 - Curvas y Labores      | Acceso   | Acceso    | Acceso   |
| M08 - Comite y Actas S&OP   | Acceso   | Acceso    | Bloqueado|
| M09 - Corte Diario (Hamilton| Acceso   | Acceso    | Acceso   |
| M10 - Gobernanza y Tenant   | Acceso   | Acceso    | Bloqueado|
| M11 - Seguridad y Usuarios  | Acceso   | Bloqueado | Bloqueado|
+-------------------------------------------------------------+
```

### Índice de Dossiers de Auditoría Técnica y Funcional E2E
Los reportes formales de validación, logs de ejecución y evidencias gráficas en alta definición se encuentran resguardados en `docs/auditoria/`:

- **Bloque Funcional 1 (M01 a M04):**
  * Especificación Técnica: [E2E_Bloque1_M01_a_M04_Funcional.md](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/E2E_Bloque1_M01_a_M04_Funcional.md)
  * Evidencia Documental: [E2E_Bloque1_M01_a_M04_Evidencia.pdf](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/E2E_Bloque1_M01_a_M04_Evidencia.pdf)
- **Bloque Funcional 2 (M05 a M07):**
  * Especificación Técnica: [E2E_Bloque2_M05_a_M07_Funcional.md](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/E2E_Bloque2_M05_a_M07_Funcional.md)
  * Evidencia Documental: [E2E_Bloque2_M05_a_M07_Evidencia.pdf](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/E2E_Bloque2_M05_a_M07_Evidencia.pdf)
- **Bloque Funcional 3 (M08 a M11):**
  * Especificación Técnica: [E2E_Bloque3_M08_a_M11_Funcional.md](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/E2E_Bloque3_M08_a_M11_Funcional.md)
  * Evidencia Documental: [E2E_Bloque3_M08_a_M11_Evidencia.pdf](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/E2E_Bloque3_M08_a_M11_Evidencia.pdf)
- **Certificación de Identidad de Marca INGOR:**
  * Dossier Gráfico: [INGOR_Certificacion_Identidad_Marca.pdf](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/INGOR_Certificacion_Identidad_Marca.pdf)

---

## 5. Guía de Despliegue y Operación Local

### Requisitos del Sistema
- Python 3.10 o superior (64-bit recomendado).
- Sistema Operativo: Windows 10/11, Windows Server, Linux (Ubuntu/Debian) o macOS.
- Navegador compatible: Google Chrome, Microsoft Edge, Mozilla Firefox (optimizado para resolución $1920 \times 1080$).

### 1. Clonación y Entorno Virtual
```powershell
# Clonar o situarse en el directorio del proyecto
cd Proyecto_planeacion

# Crear entorno virtual de aislamiento
python -m venv venv

# Activar entorno virtual
# En Windows (PowerShell):
.\venv\Scripts\Activate.ps1
# En Linux / macOS:
source venv/bin/activate
```

### 2. Instalación de Dependencias
```powershell
pip install --upgrade pip
pip install -r requirements.txt
```

### 3. Verificación de Integridad de la Base de Datos SQLite SSOT
Antes de inicializar los servicios, validar que la base de datos se encuentre íntegra y en modo WAL:
```powershell
python -c "import sqlite3; conn = sqlite3.connect('data/planeacion.db'); print('Integridad:', conn.execute('PRAGMA integrity_check;').fetchone()[0]); print('Modo Journal:', conn.execute('PRAGMA journal_mode;').fetchone()[0])"
```
*Salida esperada:*
```text
Integridad: ok
Modo Journal: wal
```

### 4. Ejecución de la Plataforma
La plataforma cuenta con un punto de entrada principal en la raíz:
```powershell
streamlit run main.py
```
*O alternativamente, invocando directamente el módulo UI:*
```powershell
streamlit run app/ui/main_ui.py
```
El servidor web desplegará la interfaz de usuario en `http://localhost:8501`.

---

## 6. Créditos y Propiedad Intelectual

Diseñado, arquitectado y desarrollado por **Ing. Oscar Giovanni Robayo Olaya** bajo el sello tecnológico **INGOR (Data Science • Demand Planning • Systems Engineering)**.

Todos los derechos reservados © 2026 INGOR Enterprise Systems.  
*Plataforma licenciada para uso exclusivo de Jardines de Chía S.A.S.*
