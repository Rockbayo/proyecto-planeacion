# Blueprint Comercial y UX — TerraPlan S&OP & Execution Cloud

> **Propósito:** Definir la identidad, el posicionamiento comercial y el rediseño visual/funcional de **TerraPlan** para diferenciarlo completamente de **Regional Planning (RP)** y convertirlo en un producto SaaS agrícola vendible a cualquier empresa y cultivo.  
> **Freno de alcance:** Documento maestro de diseño y arquitectura. **PROHIBIDO** iniciar cambios de código derivados de este blueprint sin aprobación explícita del usuario por cada fase.  
> **Aislamiento de marca:** Este diseño aplica **exclusivamente** a `main` / `staging/terraplan` (**nunca** a `deploy/regional-planning`).

---

## 1. Posicionamiento de Producto

- **Categoría:** **Agro S&OP & Execution Cloud** *(Planeación Táctica-Operativa Agrícola + Ejecución de Campo)*.
- **Qué NO es:** No es un CRM comercial ni un ERP contable/nómina.
- **Propuesta de valor:** *"El cerebro S&OP que convierte datos de campo y clima satelital en oferta exportable precisa — listo para conectarse a tu ERP actual o para operar 100% autónomo sin herramientas previas."*
- **Dos segmentos comerciales:**
  1. **Grupos / Fincas con ERP (ej. WebFlowers):** TerraPlan se conecta vía cargas/API para resolver lo que el ERP no hace bien (calibración ML, ajuste térmico GDD, capacidad finita, balance 3 tramos, simulaciones y consolidación multi-finca).
  2. **Fincas independientes sin ERP:** TerraPlan opera de principio a fin con plantillas oficiales propias, planos físicos de camas, captura en campo, presupuesto de mano de obra y programas fitosanitarios.

---

## 2. Separación Clara: `TerraPlan` vs. `Regional Planning (RP)`

| Dimensión | Regional Planning (`deploy/regional-planning`) | TerraPlan (`main` / `staging/terraplan`) |
|---|---|---|
| **Objetivo** | Entregable corporativo para operación en `CH` / clúster | Producto SaaS comercial multi-empresa y multi-cultivo |
| **Layout / Shell** | Sidebar lateral clásico + topbar operativo | Navegación superior contextual por flujo + `Ctrl+K` Command Palette |
| **Identidad Visual** | Navy Slate & Cobalt Blue (sobrio corporativo) | *Botanical Precision* (Deep Forest / Obsidian + Warm Alabaster) |
| **Onboarding** | Alta técnica en *Configuración Finca* | **Wizard guiado en 4 pasos** + descarga de plantillas propias |
| **Capacidades exclusivas** | Solo núcleo S&OP (no duplica WF/VU) | Simulador *What-If*, planos físicos, captura móvil, MO, MIPE/Aspersión |

---

## 3. Nuevo Sistema Visual y Experiencia de Usuario (TerraPlan Premium)

### 3.1 Shell y Navegación (Ruptura visual con RP)
- **Topbar unificado por dominios de decisión** (en lugar del mismo menú lateral de RP):
  1. **`Clúster & Dirección`** *(Resumen Ejecutivo, Comparativa por Producto, Ranking 95–110%)*
  2. **`Planeación S&OP`** *(Balance Oferta vs. Plan, Simulador What-If, Plan Maestro P–C–A, Abastecimiento MVA)*
  3. **`Operación & Campo`** *(Capacidad & Planos, Corte/Cosecha, Enraizamiento, Mano de Obra & Aspersión)*
  4. **`Inteligencia & Maestros`** *(Calibración & Clima GDD, Curvas Fenológicas, Configuración Finca)*
- **Command Palette (`Ctrl+K`):** buscador universal para saltar al instante entre fincas, módulos, variedades o acciones rápidas (*"Cambiar a Finca Rosa"*, *"Descargar plantilla siembras"*).

### 3.2 Paleta y Tipografía (*Botanical Precision*)
- **Modo Claro (Editorial Agro-Tech):** Fondo `Warm Alabaster (#FAF9F6)`, tarjetas `#FFFFFF` con borde sutil `#E6E4DD`, primario `Deep Forest (#114232)`, acento `Botanical Emerald (#1D6F52)`, alertas `Harvest Amber (#D97706)` y `Crimson (#DC2626)`.
- **Modo Oscuro (Executive Night):** Fondo `Obsidian (#0B1210)`, superficies `#121C18` y `#192621`.
- **Tipografía:** `Plus Jakarta Sans` para títulos/UI + `JetBrains Mono` / `Inter` con `tabular-nums` en todas las cifras financieras y agronómicas.
- **KPIs de nueva generación:** Tarjetas limpias con micro-gráficos (*sparklines* de 12 semanas) y delta contextual en lugar de bloques estáticos.

### 3.3 Pantalla de Login Comercial
- Diseño *split-screen* SaaS: panel izquierdo con marca **TerraPlan**, resumen de capacidades multi-cultivo y vista previa limpia; panel derecho con acceso seguro y estado del entorno.

---

## 4. Onboarding Guiado ("Finca Lista en 15 Minutos")

Para cualquier cliente nuevo sin ERP, al crear una sede se activa un **Asistente de 4 Pasos**:
1. **Identidad & Clima Satelital:** Nombre, grupo, país/municipio (DIVIPOLA / coordenadas) y conexión automática a Open-Meteo.
2. **Cultivos, Ciclos & Temporadas:** Selección de especies (`Ciclo Corto` / `Perenne` / `Mixto`), unidades (`tallos`, `kg`, `ramos`), `dias_preparacion_cama` y temporadas propias (con filtro por flor).
3. **Estructura & Datos (Plantillas Oficiales TerraPlan):** Descarga guiada de plantillas Excel limpias (*Bloques/Camas*, *Variedades*, *Siembra Actual*, *Plan/Presupuesto*) con validación previa en pantalla (`/api/ingestas/preview`).
4. **Primer Balance S&OP:** Verificación automática de salud de datos y acceso directo al *Resumen Ejecutivo*.

---

## 5. Diferenciadores Comerciales Exclusivos de TerraPlan

1. **Simulador de Escenarios *"What-If"*:**
   - Permite clonar temporalmente la proyección vigente y mover variables (*±°C / anomalía térmica*, *% reducción o ampliación de camas*, *cambio de mezcla por variedad/color*) para ver el impacto inmediato en oferta y cobertura de temporadas antes de aprobar un plan.
2. **Negociación `P–C–A` y Snapshots `PER 4 / PER 1` (`Banda 95–110%`):**
   - Flujo nativo *Propuesta → Contrapropuesta → Acuerdo* y auditoría automática de precisión semanal sin depender de hojas externas.
3. **Suite Autónoma de Campo (Cero ERP):**
   - Integración progresiva de los módulos definidos en [ROADMAP_COMERCIAL_TERRAPLAN.md](file:///c:/Users/ingor/TerraPlan/proyecto-planeacion/docs/ROADMAP_COMERCIAL_TERRAPLAN.md) y [BENCHMARK_OPERATIVO_VU_WEBFLOWERS.md](file:///c:/Users/ingor/TerraPlan/proyecto-planeacion/docs/BENCHMARK_OPERATIVO_VU_WEBFLOWERS.md): Planos `Bloque → Nave → Cama`, Captura móvil en campo, Presupuesto de Mano de Obra (MO) y Programas de Aspersión/MIPE.

---

## 6. Fases Sugeridas de Evolución (Solo Bajo Aprobación Explícita)

- **Fase T1 — Rebranding & Shell Premium de TerraPlan:** Nuevo layout superior contextual, paleta *Botanical Precision*, login split-screen, tipografía y `Ctrl+K` Command Palette (manteniendo intacta la lógica backend y sin tocar `deploy/regional-planning`).
- **Fase T2 — Onboarding Wizard & Plantillas Oficiales Propias:** Flujo guiado de alta de fincas en 4 pasos + generador/validador de plantillas descargables (*Bloques/Camas*, *Variedades*, *Siembras*, *Plan*).
- **Fase T3 — Simulador *"What-If"* + `PER 4 / PER 1` (`Banda 95–110%`):** Capa analítica de alto impacto para demos comerciales y gerencia.
- **Fase T4 — Suite Autónoma de Campo:** Mano de Obra (MO), Planes de Aspersión/MIPE y Captura móvil de camas piloto y corte.

---

## 7. Regla de Portabilidad de Módulos (`TerraPlan` ↔ `RP`)

Para que cualquier módulo nuevo pueda subirse a **Regional Planning** con un simple `git cherry-pick` y se adapte automáticamente a su interfaz:
1. **Capa de Marca/Shell aislada:** solo cambian por rama el shell (`apex-shell`), el `login`, los logos y el archivo de tokens CSS (`_tokens-*.scss`).
2. **Módulos 100% agnósticos a marca y layout:** todo componente en `features/*` y `shared/*` consume exclusivamente variables semánticas (`--bg-card`, `--bg-subtle`, `--tp-brand-primary`, `--border-subtle`, `--text-main`, `.apex-card`, `.apex-btn`, `.apex-table`), sin colores hexadecimales quemados ni supuestos sobre sidebar vs. topbar.
3. **Validación continua:** `scripts/check_ui_consistency.py` garantiza que se cumpla esta regla en cada commit.
