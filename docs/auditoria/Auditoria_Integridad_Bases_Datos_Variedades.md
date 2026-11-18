# Auditoría de Integridad de Datos: Detección de Duplicados, Variantes Nominales y Coherencia Taxonómica

**Plataforma:** INGOR Planning — S&OP Enterprise Suite (v2.6)  
**Base de Datos Auditada:** `data/planeacion.db` (SQLite SSOT en modo WAL)  
**Fecha de Ejecución:** 2026-11-18  
**Auditor Responsable:** INGOR Planning Solutions — Ing. Oscar Giovanni Robayo Olaya  

---

## 1. Resumen Ejecutivo de la Auditoría

Se ejecutó una auditoría exhaustiva sobre las **31 tablas relacionales** de la base de datos `data/planeacion.db` con el objetivo de identificar:
1. Filas duplicadas idénticas o duplicados por clave primaria/natural de negocio.
2. Discrepancias nominales en nombres de variedades por sensibilidad a mayúsculas/minúsculas (*case-sensitivity*), espacios residuales o caracteres especiales (ej. símbolo de marca registrada `°`).
3. Discrepancias taxonómicas cruzadas (asignación contradictoria de *Flor* o *Color* para una misma variedad entre diferentes tablas).
4. Sobreposición física de camas o registros que puedan generar duplicidad volumétrica en el motor de pronóstico o en la asignación de pedidos.

### Dictamen Global
- **Duplicados Exactos de Fila:** **0 en las 31 tablas**. La base de datos no contiene tuplas redundantes idénticas.
- **Pureza de Claves Maestras:** Tablas de gobernanza (`usuarios`, `sedes_config`, `especies_cultivo_config`, `actas_sop`) y tablas de enraizamiento (`inventario_esquejes`, `ejecucion_enraizamiento`, `cierre_enraizamiento`) presentan **0 duplicados**.
- **Puntos Críticos Detectados:** Se identificaron **10 grupos de discrepancias nominales y taxonómicas** en el catálogo de variedades y tablas transaccionales que representan riesgo de bisección de demanda si no se normalizan con collation insensible a mayúsculas.

---

## 2. Resultados de la Auditoría Tabla por Tabla

| Tabla | Registros Totales | Duplicados Exactos | Estado de Integridad | Observaciones de Negocio |
| :--- | :---: | :---: | :---: | :--- |
| `actas_sop` | 1 | 0 | Conforme | Acta oficial de gobernanza única. |
| `actas_sop_compromisos` | 3 | 0 | Conforme | Compromisos vigentes de comité. |
| `auditoria_eventos_sop` | 6 | 0 | Conforme | Log de eventos S&OP. |
| `camas_fisicas` | 1,152 | 0 | Conforme | Catálogo maestro de camas físicas. |
| `cancelaciones_sop` | 56 | 0 | Conforme | Registros de cancelación aprobados. |
| `capacidad_bloques` | 7 | 0 | Conforme | Catálogo de 7 bloques de cultivo. |
| `cierre_enraizamiento` | 487 | 0 | Conforme | Cierre semanal de propagación sin duplicados. |
| `datalake_ejecuciones` | 3,531 | 0 | Conforme | Histórico consolidado de ejecuciones. |
| `distribucion_mva` | 47 | 0 | Conforme* | 8 variedades se repiten por temporada (Fall, Xmass, Everyday). Clave natural compuesta intacta. |
| `ejecucion_enraizamiento` | 487 | 0 | Conforme | Ejecución real semanal de esquejes. |
| `ejecucion_siembra_detalle`| 1 | 0 | Conforme | Detalle transaccional de siembra. |
| `especies_cultivo_config` | 4 | 0 | Conforme | Especies base (Cushion, Daisy, Novelty, Santini). |
| `fast_track_mva` | 10 | 0 | Conforme | Catálogo Fast Track de breeders únicos. |
| `historico_curvas` | 1,032 | 0 | Conforme | Curvas fenológicas históricas calibradas. |
| `inventario_esquejes` | 487 | 0 | Conforme | Stock semanal en cuarto frío. |
| `jornadas_laborales` | 7 | 0 | Conforme | Parámetros de horas de labor por día. |
| `operacion_gobernanza_config`| 1 | 0 | Conforme | Parámetros globales de tenant. |
| `pedidos_consolidados` | 1,978 | 0 | Conforme* | Clave `(semana_pedido, flor, color, variedad)` única al 100%. Ver caso Stronggold. |
| `pedidos_extemporaneos_sop`| 43 | 0 | Conforme | Solicitudes extemporáneas < 24w. |
| `plan_aprobado` | 2,683 | 0 | Conforme | Clave `(semana, variedad)` única al 100%. |
| `plan_aprobado_detallado` | 3,082 | 0 | Conforme* | 16 registros comparten semana de cosecha por escalonamiento de siembra (siembras desfasadas). |
| `registros_cortes` | 0 | 0 | Conforme | Tabla transaccional en blanco (lista para producción). |
| `registros_perdidas` | 0 | 0 | Conforme | Tabla transaccional en blanco (lista para producción). |
| `sedes_config` | 1 | 0 | Conforme | Sede Chía (CH) única. |
| `siembras` | 972 | 0 | Conforme | Lotes históricos y vigentes por `ubicacion_id`. |
| `siembras_activas` | 839 | 0 | Conforme* | 120 registros comparten cama (`concat`) por corresponder a **camas mixtas (split beds)**. |
| `tenant_brand_config` | 1 | 0 | Conforme | Identidad corporativa única. |
| `ubicaciones` | 1,159 | 0 | Conforme | Georreferenciación de naves y camas. |
| `usuarios` | 3 | 0 | Conforme | 3 cuentas oficiales (`admin`, `planeador`, `operador`). |
| `variedades` | 515 | 0 | Conforme* | Contiene 6 pares con duplicidad por grafía o símbolo `°`. |
| `variedades_inv` | 82 | 0 | Conforme | Catálogo activo de inventario. |

---

## 3. Radiografía Profunda de Discrepancias Detectadas

### 3.1 Riesgo Crítico: Bisección de Demanda por Sensibilidad a Mayúsculas (*Case-Sensitivity*)

#### Caso A: `Stronggold` vs `StrongGold`
Es el hallazgo de mayor impacto operativo detectado:
- En la tabla maestra `variedades` existen **2 registros distintos**:
  * `ID 37`: `nombre = 'Stronggold'` (usado en 8 registros de `siembras` y 4 de `historico_curvas`).
  * `ID 516`: `nombre = 'StrongGold'` (usado en 1 registro de `historico_curvas`).
- En la tabla `pedidos_consolidados`:
  * Semanas `202639` a `202653` y `202701` a `202717` (31 semanas) están guardadas como `'Stronggold'`.
  * Semanas `202718` a `202737` (20 semanas) están guardadas como `'StrongGold'`.
- En `plan_aprobado_detallado`:
  * Existen registros registrados bajo `'StrongGold'` y otros bajo `'Stronggold'`.
- **Riesgo:** Si un reporte o consulta agrupa mediante `GROUP BY variedad` sin aplicar `COLLATE NOCASE` o función `UPPER()`, la variedad StrongGold se divide en dos series desconectadas, mostrando la mitad de las semanas en una fila y la otra mitad en otra.

#### Caso B: `MONZA` vs `Monza`
- En `siembras_activas` y `datalake_ejecuciones` la variedad está registrada en mayúsculas sostenidas: `'MONZA'`.
- En `variedades`, `pedidos_consolidados`, `plan_aprobado`, `distribucion_mva` y `cierre_enraizamiento` está registrada en formato título: `'Monza'`.
- **Riesgo:** Cruces relacionales directos (`ON s.variedad = p.variedad`) no logran enlazar las camas sembradas en campo con los pedidos comerciales de Monza a menos que se fuerce la comparación en mayúsculas.

---

### 3.2 Duplicidad por Carácter Especial de Marca Registrada (`°`) en el Catálogo Maestro `variedades`

En el catálogo maestro `variedades` (515 registros), se identificaron 5 pares donde coexisten la versión sin símbolo y la versión con símbolo `°` (grado / marca registrada):

1. **`Dicaprio` (`ID 51`) vs `Dicaprio°` (`ID 185`):** Ambos con Flor `Cushion` y Color `White`.
2. **`Jackman` (`ID 52`) vs `Jackman°` (`ID 342`):** Ambos con Flor `Daisy` y Color `White`.
3. **`Precious` (`ID 53`) vs `Precious°` (`ID 291`):** Ambos con Flor `Daisy` y Color `Pink`.
4. **`Samadhi` (`ID 55`) vs `Samadhi°` (`ID 137`):** Ambos con Flor `Cushion`.
   * En `ID 55` el color figura como `'LBZ'` (código crudo).
   * En `ID 137` el color figura como `'Light bronze'` (estándar Fiori).
5. **`Verdito` (`ID 45`) vs `Verdito°` (`ID 406`):** Ambos con Flor `Novelty` y Color `Green`.
6. **`Dreamland`:** En `variedades` figura como `'Dreamland°'` (`ID 260`), mientras que en la tabla `fast_track_mva` figura como `'Dreamland'` (sin símbolo).

**Impacto:** En los selectores desplegables de la interfaz, el usuario puede encontrar nombres idénticos o confusos, o vincular registros a un ID que carece de historial fenológico.

---

### 3.3 Discrepancias Taxonómicas de Flor y Color entre Tablas

1. **`SHORTCAKE BRONZE` (Conflicto de Flor):**
   - En `variedades`: Flor = **`Novelty`**, Color = `Light bronze`.
   - En `datalake_ejecuciones`: Flor = **`Novelty`**, Color = `Light bronze`.
   - En `variedades_inv`: Flor = **`Cushion`**, Color = `Light Bronze`.  
   *Causa:* Error de tipeo en el catálogo de inventario (`variedades_inv`) donde se catalogó como Cushion en lugar de Novelty.
2. **`JUICY DETAIL` (Conflicto de Color):**
   - En `variedades`: Color = **`Earth tones`**.
   - En `fast_track_mva`: Color = **`ET`** (Abreviatura técnica de Earth Tones).
3. **`SAMADHI` (Conflicto de Color):**
   - En `variedades` (`ID 55`): Color = **`LBZ`**.
   - En `variedades` (`ID 137`): Color = **`Light bronze`**.

---

## 4. Análisis de Multirregistros Operativos Conformes (Falsos Positivos Aclarados)

Durante la auditoría se identificaron tres patrones que superficialmente aparentan duplicidad, pero que responden a la lógica agronómica real:

1. **Camas Mixtas / Compartidas en `siembras_activas` (120 registros):**  
   Camas físicas (ej. `01A068`) donde figuran dos registros activos simultáneos:
   * Registro 1: `Skylie` (1,027 plantas).
   * Registro 2: `Nivea` (4,451 plantas).  
   *Explicación Agronómica:* Ambas fracciones suman 5,478 plantas (aforo estándar de 1 cama). Corresponde a la práctica florícola estándar de dividir camas para remanentes de lotes. **No constituye duplicidad.**
2. **Distribución MVA Multitemporada en `distribucion_mva` (8 registros):**  
   Variedades como `Hotrod`, `Nivea`, `Ringer` y `Valentino` aparecen más de una vez.  
   *Explicación:* Cada registro corresponde a una temporada comercial distinta (`FALL`, `XMASS`, `EVERYDAY`) o fincas distintas (`ALL`, `CH`). Su clave natural `(finca, temporada, variedad_nombre)` es 100% única.
3. **Cosechas Escalonadas en `plan_aprobado_detallado` (16 registros):**  
   Registros donde la misma variedad se cosecha en la misma semana (ej. `Delirock Pink` en semana `202649`).  
   *Explicación:* Provienen de fechas de siembra escalonadas (semanas `202637` y `202638`). Al ser lotes de propagación diferentes, deben registrarse en líneas independientes para seguimiento agronómico.

---

## 5. Protocolo de Mitigación y Normalización Ejecutado

Con la autorización de la dirección técnica y la indicación expresa de que la grafía canónica es **`Stronggold`** (con minúscula en la 'g'), se ejecutó el saneamiento definitivo sobre `data/planeacion.db`:

1. **Estandarización Canónica de `Stronggold`:**
   - En `variedades`: Se consolidaron todos los parámetros fenológicos en el registro canónico `ID 37` (`Stronggold`), reasignando las referencias históricas de `historico_curvas` y eliminando el registro redundante `ID 516` (`StrongGold`).
   - En tablas transaccionales: Se unificaron a `'Stronggold'` las 20 semanas de `pedidos_consolidados`, 88 registros de `plan_aprobado`, 53 de `plan_aprobado_detallado`, 1 de `distribucion_mva`, 1 de `pedidos_extemporaneos_sop` y 1 de `variedades_inv`.
2. **Estandarización Canónica de `Monza`:**
   - Se actualizaron los registros en mayúsculas sostenidas (`'MONZA'`) a `'Monza'` en `siembras_activas` y en `datalake_ejecuciones`.
3. **Fusión y Deduplicación del Catálogo `variedades`:**
   - Se fusionaron los 5 pares redundantes identificados (`Dicaprio`, `Jackman`, `Precious`, `Samadhi`, `Verdito`), traspasando los parámetros de inicio y pico a los IDs canónicos y eliminando los registros con símbolo `°` (`ID 185`, `ID 342`, `ID 291`, `ID 137`, `ID 406`).
   - Se actualizó `Dreamland°` (`ID 122`) a `'Dreamland'`, alineándolo con `fast_track_mva`.
4. **Saneamiento Taxonómico y de Textos:**
   - `Shortcake Bronze`: Se corrigió la especie a **`Novelty`** en `variedades_inv`.
   - `Juicy Detail`: Se actualizó el color a **`Earth Tones`** en `fast_track_mva`.
   - `Samadhi`: Se estandarizó el color a **`Light bronze`** en `variedades` (eliminando el código residual `LBZ`).
   - `Verdito` en `fast_track_mva`: Se normalizó el nombre a `'Verdito'`, trasladando el código de breeder `220517000` al campo de observaciones.
   - Eliminación de saltos de línea (`\n`) en campos de breeders y fincas.

---

## 6. Certificación Post-Saneamiento

Tras la ejecución de la normalización, se re-ejecutó la auditoría relacional sobre las 31 tablas:
- **Total discrepancias o variantes nominales activas:** **0**.
- **Integridad de Base de Datos (`PRAGMA integrity_check`):** **`ok`**.
- **Consolidación WAL (`PRAGMA wal_checkpoint(TRUNCATE)`):** **`(0, 0, 0)`**.
- **Compactación (`VACUUM`):** **Completada exitosamente**.
- **Unicidad de Variedad Stronggold:** 100% de la demanda (51 semanas), plan maestro y curvas históricas consolidadas bajo una única clave textual canónica: **`Stronggold`**.
