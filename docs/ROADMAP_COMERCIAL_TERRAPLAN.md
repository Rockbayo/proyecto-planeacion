# Roadmap Estratégico — Evolución Comercial de TerraPlan S&OP

> **Objetivo:** Convertir la plataforma en una solución S&OP agrícola integral, independiente de sistemas heredados externos y adaptable a cualquier cultivo y tamaño de operación.  
> **Freno de alcance:** Este documento es **exclusivamente un backlog de visión futura**. **PROHIBIDO** implementar cualquiera de estas fases sin instrucción explícita y puntual del usuario para cada módulo.

---

## Fase Futura 4 — Módulo Completo de Presupuesto de Mano de Obra (MO)

- **Situación actual:** existen rendimientos básicos y una proyección puntual informativa dentro del plano operativo de Enraizamiento, pero no alimentan un presupuesto integral.
- **Alcance objetivo:**
  - Catálogo de **labores por cultivo** (`siembra`, `riego`, `aspersión`, `desbotone`, `tutorado`, `poda`, `cosecha`, `poscosecha`, etc.).
  - Parámetros por labor: **rendimiento nominal** (unidades/hora o m²/hora), **frecuencia fenológica** (días/semanas del ciclo) y **jornada laboral vigente** por sede.
  - Cálculo automático de **requerimiento de horas y personas** con vista **semanal, mensual y anual**, comparando capacidad disponible vs. demanda operativa y picos de temporada.
  - **Generación de planes y programas de aspersión (fitosanidad):** programación semanal/por ciclo de aplicaciones preventivas y correctivas por cultivo, bloque y edad fenológica (cruzada con clima/humedad), rotación de ingredientes activos, cálculo de mezcla/volumen por área y vínculo directo con las horas de mano de obra requeridas.

---

## Fase Futura 5 — Captura Directa en Campo (Camas Piloto & Labores)

- **Situación actual:** el seguimiento de camas piloto y conteos depende de archivos Excel cargados manualmente.
- **Alcance objetivo:**
  - Interfaz móvil/tablet (PWA ligera o app conectada al API con soporte *offline-first*) para capturar directamente en invernadero/lote:
    - Lecturas diarias/semanales de **camas piloto** (conteo de botones, apertura, estado fenológico).
    - Avance real de **siembra, corte y labores** en campo.
  - Eliminación de archivos intermedios y sincronización directa hacia la BD de cada sede.

---

## Fase Futura 6 — Plantillas Oficiales Propias de TerraPlan (Cero Dependencia de ERPs Externos)

- **Situación actual:** varios formatos de ingesta provienen de exportaciones específicas de la plataforma interna de la organización actual.
- **Alcance objetivo:**
  - Juego de **plantillas Excel/CSV oficiales y descargables de TerraPlan** (Catálogo de Variedades, Capacidad/Bloques, Siembras Actuales, Histórico de Curvas/Cosecha, Plan/Presupuesto, Labores) listas para cualquier cliente nuevo, incluso sin ERP previo.
  - **Asistente de mapeo de columnas** opcional para clientes que ya exportan desde otros sistemas, manteniendo un único formato canónico interno de TerraPlan.
