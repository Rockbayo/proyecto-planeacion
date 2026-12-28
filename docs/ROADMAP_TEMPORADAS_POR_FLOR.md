# Roadmap: Verdad Única de Temporadas por Flor Padre (Parametrización & Herencia Multi-Finca)

> **Estado:** Documentado para unificación con el agente de desarrollo.  
> **Contexto:** Levantado durante la revisión guiada de **Dashboard S&OP**, **Corte Diario** y **Parametrización**.

---

## 1. Principio Rector
- Las ventanas comerciales (`San Valentín`, `Madres`, `Fall`, `Navidad`, `Summer`, etc.) dependen del **producto / Flor Padre** (`Pompón`, `Rosa`, `Clavel`, `Alstroemeria`, etc.) y **no** deberían configurarse por separado en cada módulo ni duplicarse manualmente en cada finca nueva.
- **Parametrización** es el único punto de administración de temporadas por **Flor Padre**.

---

## 2. Herencia Automática al Crear o Subir una Finca Nueva
- Al registrar o inicializar una sede nueva con una `Flor Padre` (ej. `FD` con `Alstroemeria`), la plataforma debe **heredar automáticamente** las temporadas configuradas en el catálogo maestro para esa `Flor Padre` (desde la finca plantilla o tabla global en `fincas_registry` / catálogo maestro).
- Si la sede requiere un ajuste puntual, puede sobrescribir su ventana local sin afectar a las demás sedes.

---

## 3. Eliminar Duplicidad en `Corte Diario`
- Hoy existen dos lugares separados:
  1. `Parametrización → Temporadas Comerciales por Flor Padre` (`temporadas_flor`).
  2. `Corte Diario → Configuración de Temporadas` (`temporadas_corte`).
- **Objetivo:** `Corte Diario` debe leer las ventanas directamente desde la verdad única de **Parametrización** (conservando en Corte Diario únicamente el control operativo de `Domingo Activo` si aplica al corte semanal, sin duplicar la definición de temporadas).
