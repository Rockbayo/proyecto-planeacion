# Benchmark Operativo — Programa de Aspersión & Rotación MIPE

> **Propósito:** Documentar la estructura, reglas agronómicas y flujos reales extraídos de la herramienta de aspersión (`Aplicación para Fumugación V24.html`), su backup operativo (`Backup_Fumigacion_28-12-2026.json`) y la matriz corporativa aprobada (`Rotacion crisantemo 2603 Sabana y Antioquia.xlsx`), para servir como guía de implementación de **MIPE Pro (Fase T8)** en TerraPlan.  
> **Freno de alcance:** Documento exclusivamente de referencia y diseño.

---

## 1. Modelo de Datos Maestros (Catálogo ICA + Seguridad)

Cada agroquímico o insumo biológico del maestro (`Dosis` / `excelDB`) se parametriza con:
- `tipo_producto`: `ACARICIDA`, `FUNGUICIDA`, `INSECTICIDA`, `FERTILIZANTE`, `COADYUVANTE`, `BIOLOGICO`, `LLENADO BIOLOGICO`, `MOLUSQUICIDA`, `BACTERICIDA`, `HERBICIDA`, `DESINFECTANTE`.
- `producto_comercial`, `casa_comercial`, `ingrediente_activo`, `formulacion`, `densidad_g_cc`.
- `dosis_litro` (foliar) y/o `dosis_cama` (drench / voleo).
- **`frac_irac`:** Código oficial de modo de acción (ej. `1B`, `4A+6`, `12A+12D`, `M04`, `30`) indispensable para controlar rotación y prevenir resistencia.
- **`registro_ica`**, `cultivos_registrados`, `blancos_biologicos`.
- **`categoria_toxicologica`** (`I`–`IV`) y **`periodo_reentrada_horas`** (ej. `4 h`, `12 h`, `24 h`) para bloquear o alertar el ingreso de personal de cosecha/labores al bloque tras la aplicación.

---

## 2. Matriz de Rotación Aprobada (`SEM` × Plaga / Estadio)

La rotación estándar organiza las moléculas por **semana de edad del cultivo (`SEM 1..N`)** y **blanco + estadio**:
- **Ácaros:** `Limpiadores de Follaje`, `Adulto`, `Huevo`
- **Áfidos**
- **Cogollero**
- **Trips:** `Adultos`, `Larvas`, `Drench`
- **Minador:** `Adultos`, `Larva`
- **Botrytis / Stemphylium:** `Preventivo`, curativo
- **Protocolos complementarios por edad/umbral:**
  - *Manejo Nemátodos* (biológicos como *Trichoderma*, *Purpureocillium*, *Pochonia*, *Bacillus* en Sem 1, 3, 5, 6 con umbral y costo).
  - *Manejo Babosas* (secuencia `Drench` → `Aspersión foliar 6 L/cama` → `Al voleo`).
  - *Desinfección de suelos pre-siembra*.

---

## 3. Reglas Operativas en Campo

1. **Monitoreo semanal por bloque (`registros`):**
   - Captura semanal por bloque/lote de incidencia (%) de plagas clave (`Trips`, `Roya Blanca`, `Botrytis`) y `num_camas`.
2. **Tanques / Mezclas Multi-Producto (`mezclaId`):**
   - Una orden de aspersión puede agrupar múltiples productos compatibles en un mismo tanque.
   - **Fórmulas automáticas:**
     - `volumen_agua_l = num_camas * vol_por_cama_l` (ej. `120 camas × 5 L/cama = 600 L` o calibración por lanza).
     - `cantidad_producto = dosis_litro * volumen_agua_l` (o `dosis_cama * num_camas` en drench).
   - **Atributos operativos:** `semana_aplicacion` (`YYYYWW`), `edad_cultivo_sem`, `dia`, `hora`, `bloque`, `equipo` (`LANZA 3 SALIDAS`), `direccion` (`LANZA EN DUCHA`), `bombero`, `asperjadores`.
3. **Motor de Rotación LRU (`selectLRU`) + Alerta `FRAC/IRAC`:**
   - Consulta las últimas 3 semanas aplicadas en el bloque (`historicoCiclos`) para sugerir la molécula menos usada recientemente y alertar si se repite un código `FRAC/IRAC` consecutivo.
4. **4 Salidas Operativas:**
   - **Orden de Almacén / Necesidades:** consolidado total de `g` / `cc` a alistar por producto.
   - **Orden de Campo:** hoja de trabajo por bloque/tanque/equipo con **hora de re-entrada segura**.
   - **Calendario Semanal** y **Etiquetas de Tanque**.
