# Especificación Completa — Programa de Aspersión & MIPE Pro (Fase T8)

> **Propósito:** Documentar de forma integral las reglas agronómicas, flujos operativos, fórmulas y arquitectura técnica extraídas de la herramienta de aspersión (`Aplicación para Fumugación V24.html`), su backup operativo (`Backup_Fumigacion_28-12-2026.json`) y la matriz corporativa aprobada (`Rotacion crisantemo 2603 Sabana y Antioquia.xlsx`), para construir **MIPE Pro (Fase T8)** en **TerraPlan** (`/campo-suite`).  
> **Alcance:** Exclusivo de TerraPlan (`feat/terraplan-premium` → `main`), respetando 100% variables CSS semánticas y arquitectura multi-sede.

---

## 1. Arquitectura Funcional (5 Sub-módulos MIPE)

1. **Catálogo Oficial ICA & Seguridad (`mipe_productos_catalogo`):**
   - Importable desde el Excel corporativo (hoja `Dosis`) o desde el backup JSON (`excelDB`), y editable manualmente por sede.
   - Campos clave:
     - `tipo_producto`: `ACARICIDA`, `FUNGUICIDA`, `INSECTICIDA`, `FERTILIZANTE`, `COADYUVANTE`, `BIOLOGICO`, `LLENADO BIOLOGICO`, `MOLUSQUICIDA`, `BACTERICIDA`, `HERBICIDA`, `DESINFECTANTE`.
     - `producto_comercial`, `casa_comercial`, `ingrediente_activo`, `formulacion`, `densidad_g_cc`.
     - `dosis_litro` (foliar) y `dosis_cama` (drench / voleo).
     - **`frac_irac`:** Código de modo de acción (ej. `1B`, `4A+6`, `12A+12D`, `M04`, `30`) para control de rotación y alerta anti-resistencia.
     - **`registro_ica`**, `cultivos_registrados`, `blancos_biologicos`.
     - **`categoria_toxicologica`** (`I`–`IV`) y **`periodo_reentrada_horas`** (ej. `4`, `12`, `24` horas) para calcular la **hora de re-entrada segura** del personal de cosecha/labores.

2. **Matriz de Rotación Aprobada (`mipe_rotacion_matriz`):**
   - Organizada por **semana de edad del cultivo (`SEM 1..N`)** × **plaga / blanco + estadio**:
     - *Ácaros* (`Limpiadores de Follaje`, `Adulto`, `Huevo`)
     - *Áfidos*
     - *Cogollero*
     - *Trips* (`Adultos`, `Larvas`, `Drench`)
     - *Minador* (`Adultos`, `Larva`)
     - *Botrytis / Stemphylium* (`Preventivo`, curativo)
   - Importable desde la hoja `Rotación` del Excel corporativo, preservando alternativas (`Producto A o Producto B`) y códigos `FRAC/IRAC`.
   - **Protocolos complementarios (referencia agronómica):**
     - *Manejo Nemátodos (biológicos + umbrales):* `Pratylenchus` / `Meloidogyne` (`< 40` no tratar; `40–79` protocolo biológico Sem 1, 3, 5, 6; `>= 80` tratamiento choque `BASAMID 80 g/m²` + biológico) y `Paratylenchus` (`< 1000` / `1000–1999` / `>= 2000` ind/100cc suelo o 5g raíz).
     - *Manejo Babosas:* secuencia `Drench` → `Aspersión foliar 6 L/cama` → `Al voleo`.
     - *Desinfección de suelos pre-siembra:* producto, dosis por `m²`, riegos de lavado, aireación 24h y prueba de germinación.

3. **Monitoreo Semanal de Incidencia (`mipe_monitoreo_incidencia`):**
   - Captura semanal por `sede_id`, `bloque`, `semana_cultivo` (`1..N`) y `num_camas`:
     - `% Incidencia Trips`
     - `% Incidencia Roya Blanca (RB)`
     - `% Incidencia Botrytis (BOT)`
     - Observaciones / estadio predominante.
   - Permite visualizar tendencia por bloque y disparar la programación sugerida según la edad fenológica.

4. **Programación Operativa por Tanques / Mezclas (`campo_aspersion_mipe` ampliado):**
   - **Agrupación multi-producto por tanque (`mezcla_id`):** una sola aplicación en un bloque puede combinar 1..N productos compatibles (ej. insecticida + fungicida + coadyuvante).
   - **Fórmulas automáticas:**
     - `volumen_agua_l = num_camas * vol_por_cama_l` (editable; default `5 L/cama` o calibración manual).
     - `cantidad_producto = dosis_litro * volumen_agua_l` (en foliar) o `dosis_cama * num_camas` (en drench/voleo).
   - **Parámetros operativos:** `semana_aplicacion` (`YYYYWW`), `fecha_programada`, `hora_programada`, `dia_semana`, `edad_cultivo_sem`, `bloque`, `num_camas`, `equipo` (`LANZA 3 SALIDAS`, etc.), `boquilla_direccion` (`LANZA EN DUCHA`, etc.), `bombero` y `asperjadores`.
   - **Motor de Rotación LRU + Alerta `FRAC/IRAC`:**
     - Al elegir blanco/bloque, consulta las últimas 3 semanas aplicadas en ese bloque:
       - Sugiere el producto aprobado menos usado recientemente (**LRU**).
       - Muestra **alerta visual** si el `FRAC/IRAC` seleccionado coincide con el aplicado en las últimas 2–3 semanas en el mismo bloque.
   - **Seguridad Re-entrada:** calcula y muestra `reentrada_segura` (`hora_aplicacion + max(periodo_reentrada_horas)` de la mezcla).

5. **Salidas Operativas & Trazabilidad (Histórico Real):**
   - **Orden de Almacén / Necesidades (`.xlsx` / vista imprimible):** agrupa todas las órdenes `PROGRAMADA` de una semana/fecha y totaliza `g` o `cc` por producto comercial e ingrediente activo.
   - **Orden de Campo (vista imprimible):** ficha por bloque/tanque con equipo, dirección, mezcla, dosis, volumen total, cuadrilla (`bombero`/`asperjadores`) y **hora de re-entrada segura**.
   - **Cierre y Devolución:** estados `PROGRAMADA` → `APLICADA` (registra `fecha_ejecucion`) o `CANCELADA` (trazabilidad histórica sin borrar).

---

## 2. Diseño Técnico Recomendado para Fase T8

### Backend (`app/services/mipe_pro_service.py` + `api/routers/campo_router.py`)
- Tablas SQLite idempotentes por sede (`sede_id`):
  - `mipe_productos_catalogo`
  - `mipe_rotacion_matriz`
  - `mipe_monitoreo_incidencia`
  - Ampliación compatible (`ALTER TABLE` seguro si faltan columnas) de `campo_aspersion_mipe` con `mezcla_id`, `semana_aplicacion`, `edad_cultivo_sem`, `num_camas`, `vol_por_cama_l`, `cantidad_producto`, `frac_irac`, `periodo_reentrada_h`, `equipo`, `direccion`, `bombero`.
- Endpoints sugeridos bajo `/api/campo/mipe/...`:
  - `GET /api/campo/mipe/catalogo` · `POST /api/campo/mipe/catalogo` · `POST /api/campo/mipe/catalogo/importar` (acepta `.xlsx` hoja `Dosis` o `.json` backup `excelDB`).
  - `GET /api/campo/mipe/rotacion` · `POST /api/campo/mipe/rotacion/importar` (acepta `.xlsx` hoja `Rotación`) · `GET /api/campo/mipe/sugerir` (rotación LRU + alerta `FRAC/IRAC` por `bloque`, `edad_sem`, `blanco`).
  - `GET /api/campo/mipe/monitoreo` · `POST /api/campo/mipe/monitoreo`.
  - `POST /api/campo/mipe/mezcla` (crea 1..N ítems compartiendo `mezcla_id` y calculando volumen/cantidades) y `GET /api/campo/mipe/almacen` + `GET /api/campo/mipe/almacen/export` (`.xlsx` consolidado para almacén).

### Frontend (`/campo-suite`, pestaña `Planes Aspersión & MIPE`)
- Sub-navegación limpia dentro de la pestaña MIPE:
  1. **Programación & Tanques** (armado de mezcla multi-producto, sugerencia LRU, alerta `FRAC/IRAC`, cálculo `L` y `g/cc`, hora re-entrada segura, botón **Orden Campo**).
  2. **Orden de Almacén** (consolidado de insumos a retirar + **Exportar `.xlsx`**).
  3. **Monitoreo Semanal** (incidencia `% Trips`, `% Roya Blanca`, `% Botrytis` por bloque y edad).
  4. **Catálogo ICA & Rotación** (tabla buscable con `FRAC/IRAC`, `Cat. Tox.`, `Re-entrada`, e importador `.xlsx` / `.json`).
