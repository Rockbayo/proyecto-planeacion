# Benchmark Operativo — Verdad Única & WebFlowers (Guía para Finca Autónoma sin ERP)

> **Propósito:** Documentar los hallazgos de la exploración de **solo lectura** realizada sobre **Verdad Única** (`verdadunica.ghtcorp.com`) y **WebFlowers** (`webflowersch.azurewebsites.net`), y servir como **guía de referencia arquitectónica** para que TerraPlan S&OP pueda implementarse en fincas que **no cuentan con ERP ni herramienta de gestión previa**.  
> **Separación por producto:** Los módulos autónomos derivados de este benchmark aplican **exclusivamente al producto comercial TerraPlan** (`main` / `staging/terraplan`), **nunca** a `deploy/regional-planning` (donde la operación ya utiliza WebFlowers y Verdad Única).  
> **Freno de alcance:** Documento exclusivamente de referencia estratégica y diseño. **PROHIBIDO** implementar módulos o cambios derivados de este documento sin instrucción explícita del usuario.

---

## 1. Flujo General del Ecosistema (WebFlowers → Verdad Única)

En la operación actual observada:
1. **WebFlowers** actúa como **ERP operativo** de la finca: registra la infraestructura física (`Bloque → Nave → Lado → Cama`), catálogos de variedades, propiedades fenológicas, siembras en campo, planes de producción (`P-C-A`), estimados semanales (`PER 1`..`PER 13`), oferta exportable, poscosecha (recepción, clasificación, boncheo) y despachos.
2. **Verdad Única** actúa como **portal analítico y de auditoría** (workspaces `VU_Production` y `VU_MG` en Power BI): consolida los cortes semanales congelados (`PER 4`, `PER 1`, `Plan`) contra la ejecución real (`Recepción`, `Nacional`, `Exportable`, `Despachos`) para medir adherencia, precisión de pronósticos y productividad.

---

## 2. Verdad Única (`verdadunica.ghtcorp.com`) — Módulos y KPIs Clave

### Estructura de Menús
- **Production**
  - `Consolidado Producción`
  - **Pronósticos producción:** `Cumplimiento Estimados Producción`, `Estimados Producción Finca`, `Ranking Estimados Producción` (95–110)
  - **Planeación producción:** `Seguimiento Planes Prod`, `Cumplimiento Planes Prod`, `Cierre Planeación UP`
  - **Producción:** *Planos de siembra* (`Siembra actual`, `Propiedades de la siembra`) · *Productividad* (`Productividad exportable`, `Aprovechamientos`)
  - **Poscosecha:** `Aseguramiento OFEX`, `Consolidado Poscosecha`
- **Digital Transformation → MG:** `Acomp_Superv` (Gestión Local)
- **Capacidades transversales:** Monitor de salud de servicios, `Crear novedad` (reporte de anomalías de datos con criticidad), sello `Certificado`, favoritos/recientes y exportación.

### Tableros y Métricas Principales
1. **`Cumplimiento Estimados Producción` (*Cumplimientos PER 4–PER 1*):**
   - Horizontes: `Semana` (ej. `202651`), `Acumulado 3 semanas`, `Acumulado 6 semanas`, más vistas `Per 1 a 6`, `Per 1-2 y 4`, `Per 1 a 13`, `Históricos`, `Estimados vs. Recepción`.
   - Matriz comparativa por `Flor Familia`: **Real** vs. **PER 4** (pronóstico 4 semanas antes: `PER 4`, `Dif.`, `%Cump.`), **PER 1** (1 semana antes) y **Plan** (`Plan`, `Dif.`, `%Cump plan`).
2. **`Seguimiento Planes Prod`:**
   - Compara `Plan` vs. `Producción` / `Exportable` a lo largo de 53 semanas (`202601`–`202653`), con pestañas `Plan y producción` y `Plan y despachos`, resaltando picos estacionales (San Valentín S03–S04, Madres S16–S17) y alertas visuales en desviaciones altas.
3. **`Consolidado Producción`:**
   - Desglose de `Recepción`, `Nacional`, `Exportable` y `% Nacional` por `Año-Mes`, `Semana`, `Día`, `Bloque-nave-cama`, `Grupos de trabajo`, `Temporada`, `Curvas` y `Tendencia 7 días`.
4. **`Estimados Producción Finca`:**
   - Pestañas `Detalle por emisión`, `Diferencias entre emisiones` y `52 Semanas`; matriz `Semana emisión × Semanas estimadas` para auditar cómo evoluciona cada emisión semanal del pronóstico.
5. **`Ranking Estimados Producción` (95–110):**
   - Evalúa a cada finca/sede por `Per` y `Flor` midiendo el `% de semanas dentro de la banda objetivo 95–110%` vs. `<95%` en ventanas móviles de **17 y 52 semanas** contra el periodo anterior, además de vistas de `MAPE` y `Desempeño por PER`.
   - Semáforos direccionales de evolución: **Verde ↑** (mejora), **Amarilla →** (neutro), **Roja ↓** (deterioro).
6. **`Cumplimiento Planes Prod` y `Cierre Planeación UP`:**
   - `Cumplimiento Planes Prod`: mezcla por `Grupo Color`, cumplimiento por `Sede × Semana (YYYYWW)` y tabla resumen (`Exportable`, `Plan`, `Diferencia`, `% Cump.`).
   - `Cierre Planeación UP`: consolida planes finales aprobados por Unidad Productiva en horizonte multianual (`2025`–`2028`) y su distribución porcentual por color.
7. **`Siembra actual` y `Propiedades de la siembra`:**
   - `Siembra actual`: KPIs físicos (`Bloques`, `Camas`, `Productos`, `Variedades`) y variación YoY de `Área (m²)` y `Plantas` por flor.
   - `Propiedades de la siembra` (11 pestañas): confirma atributos agronómicos multi-cultivo (`Breeder - Desinfección`, `Formación, patrón, tipo planta`, `Pinch`, `Gypso-Poda`, `Noches Luz`, `Esquejes`, `Grupos`, `Ocupaciones`, `Fiestas`).
8. **`Productividad exportable` y `Aprovechamientos`:**
   - `Productividad exportable`: **tallos exportables / m² / año** (`Final` vs `Inicial`, `Variación %`, `Área m²`), segmentado por `Tipo cama` (`Suelo contenida`, `Suelo no contenida`), `Tipo contenedor`, `Sustrato` y `Bloque`.
   - `Aprovechamientos`: relación porcentual entre plantas sembradas y tallos recibidos por semana de recepción y ciclo.
9. **`Aseguramiento OFEX` y `Consolidado Poscosecha`:**
   - `Aseguramiento OFEX`: compara `Ofex Original` vs `Ofex Ejecutado` (`Ajuste OFEX %`), con **6 medidores de avance acumulado diario (`Lun`–`Sab`)** y `% Cumplimiento` diario.
   - `Consolidado Poscosecha`: `Recepción`, `Clasificación`, `Tallos Nacional`, `% Nacional`, `Boncheo`, `Indicador Procesos`, `Seguimiento Órdenes` (`Total Cajas` y `Total Tallos`).
10. **`Acomp_Superv` (Transformación Digital → MG):**
    - Seguimiento de acompañamientos/coaching a supervisores de campo por `Sede`, `Proceso` (`ALZ`, `ALY`, etc.) y semana.

---

## 3. WebFlowers (`webflowersch.azurewebsites.net`) — Inventario Completo de Módulos

1. **Favoritos** (accesos directos)
2. **General:** `Log Eventos`, `Custom Calendars`
3. **Recursos Humanos:** `Empleados`, `Roles`, `Rol de Empleados`, `Tiempos de Trabajo`, `Gestión del Trabajo`
4. **Proveedores (Estimados):** `Corte Semana`, `Despacho Semana`, `Despacho Día`
5. **Oferta Exportable:** `Oferta Exportable`, `Parametrizaciones`
6. **Flores:** `Variedad`, `Lista`, `Grados de Flor`, `Unidades Estándar de Empaque`, `Configuración Local`, `Configuración Niveles PMG`
7. **Compras (Ramos):** `Nueva Compra`, `Órdenes de Compra`
8. **Ventas:** `Órdenes`, `Órdenes de Salida`, `Transferencia de Flor`, `Planes Manufactura` (`Balance`, `Planeación Órdenes`, `Pedido a Campo`, `Oferta/Reserva/Reporte de Exceso`, etc.), `Planeación de Materiales`
9. **Central Autorizaciones:** `Solicitud cambio`
10. **INV (Variedades Nuevas / I+D):** Códigos INV, etiquetas, monitoreo Fusarium, labores vegetativas, nacional/causas, camas y tamaños INV, planos de siembra INV
11. **Pos Cosecha:** Recepción (`Entrada Manual`, Touch Screen), Boncheo, Inventario (`Guarde/Rotación`, `Bunches Sin Destino`), Etiquetas (`Recepción`, `Producción`, `Despacho`, `UPC`), `Areas Siembra`, `Desagregado Nacional`, `Rainbow`
12. **Producción:**
    - *Planos de Siembras:* `Areas`, `Siembras`, `Asignación` (pilotos), `Asignación masiva de empleados a camas`, `Grupos de Trabajo`, `Propiedades de Siembras`
    - *MIPE:* Monitoreos, tiempos fuera, frecuencias, Wipest
    - *Labores:* `Configurar Variedades`, `Definición de parámetros`
    - *Curvas de Producción:* `Curva estándar`, `Edición datos corte`
13. **Planeación:** `Planes de producción` (flujo P–C–A)
14. **SEM (Fertirriego / Riego):** Válvulas, demanda nutricional, programación de tanques/pulsos, balance de fertilizantes, aseguramiento
15. **Inventario:** `Recibo de Compra`, `Inventario Físico`
16. **Despacho:** `Única Tienda`, `Seguimiento Cajas`, `Despacho Órdenes`, `Inventario producto terminado`, `Check List`
17. **Contabilidad:** `Auditoría de Cuentas`
18. **Reportes** (SSRS/ASPX operativos) e **Informes** (Power BI embebido: `Mediciones`, `Planos de Siembra`, `Poscosecha`, `Propagación`, `Productividad`, `Ind Gerenciales`, `SEM`)

---

## 4. Guía de Parametrización para Implementar una Finca Autónoma (Sin ERP)

Para que **TerraPlan** pueda desplegarse desde cero en una finca que no tenga ERP ni herramientas previas, este es el **modelo mínimo de datos maestros y captura** observado en WebFlowers:

### 4.1 Estructura Física de la Finca (`Producción → Planos de Siembras → Areas`)
Jerarquía física de 4 niveles: **Bloque → Nave → Lado/Sección (`A` / `B`) → Cama**.

- **Maestro de Bloques:**
  - `Bloque` (código/nombre, ej. `01`..`06`, `INV`)
  - `Sigla`
  - `Sede` (asociación a la finca/unidad productiva)
  - `Id` (autogenerado)
  - `Área (m²)` (calculada automáticamente como suma del área de sus camas)
  - `Fecha Construcción` y sub-registro de `Polietileno` (cobertura/edad del invernadero)
- **Detalle de Naves y Camas:**
  - `Nave` (`01`..`30`), `Lado` (`A` o `B`), `Número de Cama` (`001`..`120`)
  - `Área de cama (m²)` (ej. `58.625 m²`)
  - `Válvula de riego asociada` (útil para cruce futuro con riego/SEM)

### 4.2 Catálogos Maestros de Producto y Fenología
1. **Catálogo Global de Flores y Variedades (`Flores → Lista`):**
   - `Tipo de flor` (familia/especie), `Color Primario` (incluyendo tinturados), `Nombre` (variedad), `1er color`, `2do color`, `Sustituto 1`, `Sustituto 2`, `Imagen`.
2. **Configuración Local por Sede (`Flores → Configuración Local`):**
   - Por `Tipo de flor + Color + Variedad`: `Ciclo de Vida` (`Ciclo Corto` | `Ciclo Largo`), `Días Guarde` y `Días Rotación` (vida útil en cuarto frío).
3. **Propiedades de Siembra (`Producción → Propiedades de Siembras`):**
   - Parámetros agronómicos por variedad (con unidad configurable: `Año`, `Mes`, `Semana`, `Día`, `Número`):
     - `Noches de Luz (DL)` (ej. `14` días)
     - `Desbotone` (ej. `60` días)
     - `Inicio Floración` (ej. `74` días)
     - `Pico Floración` (ej. `83` días)
     - `Aprovechamiento` (ej. `82%`)
4. **Curva Estándar de Producción (`Producción → Curva estándar`):**
   - Carga mediante plantilla Excel o tabla por: `Semana`, `Flor`, `Color`, `Variedad`, `Tipo Siembra` (`Producción` | `Propagación` | `INV`) y tipo de `Índice` (`Índice M2 invernadero` o `Índice por planta`).
5. **Calendario Agrícola (`General → Custom Calendars`):**
   - `Código`, `Descripción` y tabla de semanas (`Año`, `Semana YYYYWW`, `Desde`, `Hasta`) para estandarizar cortes semanales.
6. **Grados y Empaque (`Flores → Grados de Flor` / `Unidades Estándar de Empaque`):**
   - Clasificación comercial (grados) y tallos por ramo/caja.

### 4.3 Carga y Registro de Siembras (`Producción → Planos de Siembras → Siembras`)
En WebFlowers coexisten **dos mecanismos complementarios** que explican cómo operar sin ERP:

1. **Grilla Visual Directa en Plano Físico (para el día a día en finca):**
   - El usuario selecciona un `Bloque` y ve el plano por `Nave` (`Lado A | Nave | Lado B`) cama por cama.
   - **Campos por cama:** `Cama`, `Área m²`, `Fecha` (siembra `AA/MM/DD`), `Producto` (tipo de flor), `Variedad` (o `Multi..` si hay varias variedades en una misma cama), `Plantas` (cantidad de esquejes/plantas), `Piloto` (marca de cama piloto), `Empleado`, `Supervisor`, `Grupo de Trabajo`.
   - **Acciones:** `Siembras`, `Histórico`, `Arranques`, `Camas Piloto`, `Remover Piloto`, `Asignación Corte`, `Edición Siembras`, `Eliminar Siembra`, `Exportar` y `Guardar`.
2. **Carga de Planes de Producción por Archivo (`Planeación → Planes de producción`):**
   - Plantillas Excel por `Temporada` (`ValentinesDay-Easter`, `MothersDay-Summer`, `Fall-Christmas`) y `Año`, con flujo de negociación **P–C–A**:
     - `P`: *Propuesta Plan - Planeación*
     - `C`: *Contrapropuesta Plan - Finca*
     - `A`: *Acuerdo Plan - Común*
   - Trazabilidad de estado (`Pendiente`, `Aprobado`, `Rechazado`) y comentarios por revisión.

### 4.4 Cálculo de Oferta Exportable (`Oferta Exportable`)
Descomposición explícita en 8 pestañas operativas:
$$\text{Oferta Exportable} = \text{Pronóstico Corte} \times (1 - \%\text{Nacional}) \times \%\text{Corte Diario} \times \%\text{Grados Clasificación} + \text{Inventarios}$$
Donde los inventarios considerados son: `Guarde/Rotación`, `Ramos Sin Destino` y `Recepción`.

- **Parametrizaciones (`Settings/ExportableOfferSettings.aspx`):** Configura por `Tipo de Flor` y `Variedad` las 3 reglas base con trazabilidad de auditoría (`Usuario/Fecha Creación y Modificación`): `Desperdicio Guarde` (`%`), `Días Apertura` e `Inventarios`.

### 4.5 Labores (CRP), Fitosanidad (MIPE), Captura de Corte, Empaque y RRHH
Para que una finca sin ERP ni herramientas externas opere su ciclo completo, estas son las tablas y reglas adicionales observadas en WebFlowers:

1. **Programación Agronómica de Labores y Aplicaciones (`Producción → Labores → Definición de parámetros` / *CRP RULES*):**
   - Vincula cada `Flor` y `Variedad` con una `Semana de vida`, una `Aplicación` (catálogo de ~80+ tratamientos y labores: reguladores de crecimiento como `Daminozide`/`Giberélico`, `Drench`, `Basales`, `Espolvoreo`, `Lavado de Ácaros`, control de `Botrytis`/`Trips`, fertilización foliar/edáfica) y su `Monitoreo` asociado.
   - *(Nota: `Configurar Variedades`, `Adm Frecuencias` y `Conf Wipest` redirigen a una herramienta externa embebida — **Wipest** — que requiere autenticación independiente; TerraPlan puede unificar esto de forma nativa).*
2. **Configuración Fitosanitaria (`Producción → MIPE → Configuración Monitoreos`):**
   - Parámetros de muestreo: `Tipo` (`Directo`), `Monitoreo` (`DIPE`), `Frecuencia` (`Semanal`, diferenciando `Sitios` en `Semana Par` e `Impar`), `Muestra` (`Camas 100%`) y `Submuestra` (`5 sitios`).
   - Catálogo de **85 Blancos Biológicos** (`Botrytis`, `Alternaria`, `Phoma`, `Trips/Lepidoptera`, `Minador`, `Malezas`, `Goteras`, etc.) con flag `Aplicar (Si/No)` y `Grados de Severidad` configurables.
3. **Captura Diaria de Corte y Camas Piloto:**
   - **Edición Datos de Corte (`CaptureCPC.aspx`):** Captura por `Semana Corte (YYYYWW)`, `Fecha Corte`, `Bloque`, `Nave`, `Cama`, `Flor` y `Variedad`.
   - **Asignación Automática de Pilotos (`AutomaticPilotsAssignment.aspx`):** Asigna camas piloto por `Producto`, rango `Semana/Inicio`–`Semana/Final` y `Fiesta/Año`, con tabla `Bloque / Nave / Lado / Cama / Variedad / Fecha`.
4. **Grados, Empaque y Niveles PMG (`Flores → Configuración`):**
   - `Grados de Flor`: `Nombre`, `Estándar`, `Tipo`, `Código`.
   - `Unidades Estándar de Empaque`: por `Tipo`, `Variedad` y `Color`, define `Unidad Empaque` (`Bunches` | `Stems`), `Unidades/Caja`, `Balde`, `Empaque bolsa`, `Lona` y `Tabaco`.
   - `Niveles PMG`: jerarquía numérica por `Tipo de Flor` (ej. `Cremon: 0`, `Micropompon: 0`, `Daisy: 1`, `Cushion: 2`, `Novelty: 3`).
5. **Recursos Humanos y Tiempos (`Recursos Humanos → Tiempos de Trabajo` / `Gestión del Trabajo`):**
   - Agrupación por `Departamentos` operativos (`Enraizamiento`, `Monitor MIPE`, `Monitor MIRFE`, `Poscosecha`, `Seguimiento Fenológico`), `Tipo de empleado` (`Full Time`, `Temporary`, `Agency`), `Grupos de Trabajo`, registro de `Entrada/Salida/Descansos/Horas Trabajadas` y catálogo semanal de turnos/descansos (`Dom`–`Sab`).

---

## 5. Oportunidades Estratégicas para TerraPlan S&OP

1. **Onboarding "Cero ERP" en TerraPlan:** Replicar en el futuro módulo maestro de TerraPlan la jerarquía `Bloque → Nave → Lado → Cama` + grilla visual de siembras + `Propiedades de Siembra` (`DL`, `Desbotone`, `Inicio/Pico Floración`, `Aprovechamiento`), permitiendo que una finca sin WebFlowers gestione sus planos físicos directamente en TerraPlan.
2. **Flujo P–C–A Nativo:** Reemplazar el intercambio de archivos Excel `P/C/A` por un flujo estructurado dentro de TerraPlan con comparación de versiones y estados de aprobación.
3. **Snapshots Congelados (`PER 4`, `PER 2`, `PER 1`, `PER 13`):** Guardar automáticamente fotos semanales de la proyección para medir `% Cumplimiento` y acumulados de 3 y 6 semanas al estilo Verdad Única.
4. **Descomposición de Oferta Exportable y Alertas de Desviación:** Incorporar `% Nacional`, `% Corte Diario`, `% Grados`, `Desperdicio Guarde`, `Días Apertura` e inventarios de poscosecha, junto con alertas visuales cuando la variación `Plan vs. Proyección` supere ±15–20% en temporadas pico.
5. **Taxonomía Estándar Compatible:** Mantener claves `YYYYWW` / `YYYYMM` y jerarquías `Zona → Sede (UP) → Bloque-Nave-Cama` y `Flor Familia → Flor Tipo → Color → Variedad → Grado` para garantizar compatibilidad tanto con fincas que migran desde WebFlowers/Verdad Única como con fincas independientes.
6. **Unificación Nativa de Labores (CRP), Aspersión y MIPE (Sin Wipest):** Combinar la programación fenológica por `Semana de vida` (`CRP RULES`) con el catálogo de `Blancos Biológicos` / `Grados de Severidad` y rendimientos de `Mano de Obra` por departamento/labor en una sola experiencia dentro de TerraPlan, eliminando la fragmentación en herramientas externas.
7. **Ranking de Precisión (Banda 95–110% / MAPE) y Aseguramiento Diario OFEX:** Incorporar el indicador de calidad de pronóstico al estilo `Ranking 95–110` (ventanas móviles 17 y 52 semanas con semáforo de tendencia `↑ / → / ↓`) y el seguimiento acumulado diario (`Lun`–`Sab`) de `Ofex Original vs. Ejecutado`.
8. **Propiedades Agronómicas Multi-Cultivo Configurables:** Modelar de forma parametrizable por especie los atributos observados en `Propiedades de la siembra` (`Noches Luz` para Crisantemo, `Formación/Patrón` para Rosa, `Pinch` para Clavel, `Poda` para Gypsophila, `Tipo cama/Sustrato`), evitando quemar reglas de un solo cultivo.
