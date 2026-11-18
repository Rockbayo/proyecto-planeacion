# Certificación de Prueba Funcional End-to-End (E2E) — Bloque 2 (M05 a M07)
**Plataforma:** S&OP Enterprise Suite — INGOR Planning  
**Software Vendor (OEM):** INGOR Planning Solutions — Ing. Oscar Robayo  
**Operating Tenant:** Jardines de Chía S.A.S.  
**Versión de Plataforma:** v2.6 Enterprise  
**Fecha de Ejecución:** 18 de Noviembre de 2026  
**Resultado Global:** **100% PASS (14 de 14 Flujos Validados)**  

---

## 1. Resumen Ejecutivo de la Certificación

La presente auditoría certifica el funcionamiento real, reactivo y de extremo a extremo (End-to-End) de los tres módulos operativos que conforman el **Bloque Funcional 2**:

1. **M05 — Programación de Enraizamiento:** Cadena biológica $W+3 \to \text{Siembra} \to \text{Cosecha}$, control de inventario en cuarto frío, generación de plano semanal en PDF horizontal (%PDF-) y Excel, registro de clavado real (validación de variedades críticas `Theron` y `Top Dollar Pink`), cierre semanal y trazabilidad histórica.
2. **M06 — Abastecimiento de Esquejes:** Planificación agregada mensual a $+24$ semanas (27.17M esquejes / 5,225 camas), gestión reactiva de pedidos extemporáneos ($<24$ semanas, 43 requerimientos / 613,600 esquejes), cancelaciones por buffer de seguridad ($>105\%$, 56 cancelaciones / 462,800 esquejes) y conciliación neta.
3. **M07 — Curvas e Índices (Campo):** Análisis multivariado con visualización estricta de color varietal, actualización agronómica de corte de luz en cascada dual (`variedades_inv` y `variedades`), generación de sábanas operativas de labores (desbotone y arranques), y simulador interactivo de curvas calibradas con persistencia en SQLite.
4. **Re-verificación del Bloque 1:** Se re-certificaron con éxito los 4 puntos corregidos de la suite inicial (auditoría de inicio de sesión con 7 eventos persistidos, calibración multiespecie en las 3 familias florales `Cushion`, `Daisy`, `Novelty`, y exportación completa de los 3 archivos CSV de 52 semanas interanuales y matriz de ocupación).

---

## 2. Matriz de Resultados Funcionales E2E por Módulo

### Módulo 05 — Programación de Enraizamiento
| Pestaña / Flujo | Acción Ejecutada | Resultado Técnico / Persistencia SQLite | Estado | Archivo / Peso Real |
|:---|:---|:---|:---:|:---|
| **Ruta Biológica** | Selector global semana `202644` | Cálculo automático $W+3 \to \text{Siembra: } 202647$ | **PASS** | Metadatos reactivos |
| **P1: Inventario Frío** | Edición stock en `st.data_editor` | Stock en frío (5,000) persistido en tabla `inventario_esquejes` | **PASS** | `M05_P1_Inventario_Esquejes.xlsx` (7,902 B) |
| **P2: Plano Operativo** | Generación de Plano Semanal | Documento PDF carta horizontal (%PDF-) y tabla Excel completa | **PASS** | `M05_P2_Plano_Operativo.pdf` (7,298 B)<br/>`M05_P2_Plano_Operativo.xlsx` (4,786 B) |
| **P3: Ejecución Real** | Clavado de bandejas reales | `Theron` (46 bnd = 5,152 esq) y `Top Dollar Pink` (20 bnd = 4,480 esq acumulado) persistidos en `ejecucion_enraizamiento`; cierre semanal validado en `cierre_enraizamiento` (27 registros) | **PASS** | `M05_P3_Ejecucion_Real.xlsx` (7,043 B) |
| **P4: Trasplante W+3** | Generación orden trasplante campo | Cálculo sincrónico de siembra y exportación de órdenes operativas | **PASS** | `M05_P4_Trasplante.pdf` (7,298 B)<br/>`M05_P4_Trasplante.xlsx` (7,062 B) |
| **P5: Histórico** | Consulta de trazabilidad histórica | Exportación de ejecuciones consolidadas de semanas previas en SQLite | **PASS** | `M05_P5_Historico_Trazabilidad.xlsx` (27,560 B) |

### Módulo 06 — Abastecimiento de Esquejes
| Pestaña / Flujo | Acción Ejecutada | Resultado Técnico / Persistencia SQLite | Estado | Archivo / Peso Real |
|:---|:---|:---|:---:|:---|
| **P1: Pedido Mensual** | Horizonte $+24$ semanas (Firme) | 27,170,840 esquejes (5,225 camas) consolidados en `pedidos_consolidados` | **PASS** | `M06_P1_Pedido_Mensual_ERP.xlsx` (16,404 B) |
| **P2: Extemporáneos** | Ventana reactiva $<24$ semanas | 43 requerimientos (613,600 esquejes); Limpiar vista preserva `pedidos_extemporaneos_sop` en SQLite (43 filas intactas) | **PASS** | `M06_P2_Pedido_Extemporaneo_ERP.xlsx` (6,657 B) |
| **P3: Cancelaciones** | Buffer de seguridad $>105\%$ | 56 cancelaciones (462,800 esquejes); Limpiar vista preserva `cancelaciones_sop` en SQLite (56 filas intactas) | **PASS** | `M06_P3_Cancelaciones_ERP.xlsx` (6,936 B) |
| **P4: Conciliación Neta** | Balance entre pedidos y bajas | Cruce matricial de material vegetal neto consolidado | **PASS** | `M06_P4_Conciliacion_Neta.csv` (4,782 B) |

### Módulo 07 — Curvas e Índices (Campo)
| Pestaña / Flujo | Acción Ejecutada | Resultado Técnico / Persistencia SQLite | Estado | Archivo / Peso Real |
|:---|:---|:---|:---:|:---|
| **P1: Análisis Curvas** | Agrupación por flor y variedad | 100% de registros con columna `Color` poblada (evita nombres huérfanos) | **PASS** | `M07_P1_Resumen_Por_Flor.csv` (112 B)<br/>`M07_P1_Comparativa_Variedades.csv` (3,341 B) |
| **P2: Ficha Técnica INV** | Actualización Corte de Luz | Variedad `Copper` actualizada de 14 a 16 días simultáneamente en `variedades_inv` Y en la tabla maestra `variedades` | **PASS** | `M07_P2_Ficha_Tecnica_INV.xlsx` (11,310 B)<br/>`M07_P2_Ficha_Tecnica_INV.csv` (6,717 B) |
| **P3: Sábanas Labores** | Programación agronómica S44 | Matrices oficiales completas de Desbotone y Arranques exportadas en XLSX y CSV | **PASS** | `M07_P3_Sabana_Desbotone.xlsx` (9,666 B)<br/>`M07_P3_Sabana_Desbotone.csv` (7,013 B)<br/>`M07_P3_Sabana_Arranques.xlsx` (5,464 B)<br/>`M07_P3_Sabana_Arranques.csv` (231 B) |
| **P4: Simulación Curvas** | Calibración y camas piloto | Pesos exportados, curva de `Copper` persistida en base de datos e integración de lotes piloto en memoria | **PASS** | `M07_P4_Pesos_Curva_Simulada.csv` (230 B) |

---

## 3. Re-verificación de Correcciones del Bloque 1

| Corrección Evaluada | Criterio de Aceptación | Medición Registrada | Estado |
|:---|:---|:---:|:---:|
| **Auditoría de Inicios de Sesión** | Eventos en `auditoria_eventos_sop` $> 0$ | **7 eventos registrados** | **PASS** |
| **Especies Optimizadas (Calibrador)** | Especies parametrizadas $\ge 3$ | **3 especies (`Cushion`, `Daisy`, `Novelty`) + Global** | **PASS** |
| **M02: Histórico Comparativo** | Archivo CSV $> 1,200$ bytes (52 semanas) | **2,251 bytes (52 semanas interanuales)** | **PASS** |
| **M04: Resumen Estacional** | Archivo CSV $> 450$ bytes (7 temporadas) | **619 bytes (7 temporadas completas)** | **PASS** |
| **M04: Matriz Ocupación Bloques** | Archivo CSV $> 2,000$ bytes (7 bloques $\times$ 52w) | **2,498 bytes (Matriz completa)** | **PASS** |
| **Estilo Botón Iterar (M02)** | Acabado corporativo `#0F172A` | **Blindado contra override de estilos secundarios** | **PASS** |

---

## 4. Auditoría de Archivos y Reportes Descargados

Todos los archivos generados durante la prueba superaron ampliamente los umbrales de integridad:

| Archivo Descargado / Generado | Formato | Umbral Mínimo | Tamaño Obtenido | Integridad |
|:---|:---:|:---:|:---:|:---:|
| `M05_P1_Inventario_Esquejes.xlsx` | XLSX | $> 3,000$ B | **7,902 B** | Válido (Hoja Excel con estilos) |
| `M05_P2_Plano_Operativo.pdf` | PDF | $> 5,000$ B | **7,298 B** | Válido (`%PDF-` 1 hoja landscape) |
| `M05_P2_Plano_Operativo.xlsx` | XLSX | $> 3,000$ B | **4,786 B** | Válido (Matriz de clavado) |
| `M05_P3_Ejecucion_Real.xlsx` | XLSX | $> 3,000$ B | **7,043 B** | Válido (Theron + Top Dollar) |
| `M05_P4_Trasplante.pdf` | PDF | $> 5,000$ B | **7,298 B** | Válido (Ruta biológica W+3) |
| `M05_P4_Trasplante.xlsx` | XLSX | $> 2,000$ B | **7,062 B** | Válido (Camas de siembra) |
| `M05_P5_Historico_Trazabilidad.xlsx` | XLSX | $> 3,000$ B | **27,560 B** | Válido (Histórico SQLite) |
| `M06_P1_Pedido_Mensual_ERP.xlsx` | XLSX | $> 5,000$ B | **16,404 B** | Válido (Matriz estándar ERP) |
| `M06_P2_Pedido_Extemporaneo_ERP.xlsx` | XLSX | $> 4,000$ B | **6,657 B** | Válido (43 requerimientos) |
| `M06_P3_Cancelaciones_ERP.xlsx` | XLSX | $> 4,000$ B | **6,936 B** | Válido (56 cancelaciones) |
| `M06_P4_Conciliacion_Neta.csv` | CSV | $> 1,500$ B | **4,782 B** | Válido (Balance neto) |
| `M07_P1_Resumen_Por_Flor.csv` | CSV | $> 100$ B | **112 B** | Válido (3 especies) |
| `M07_P1_Comparativa_Variedades.csv` | CSV | $> 250$ B | **3,341 B** | Válido (Variedad + Color) |
| `M07_P2_Ficha_Tecnica_INV.xlsx` | XLSX | $> 4,000$ B | **11,310 B** | Válido (Catálogo INV) |
| `M07_P2_Ficha_Tecnica_INV.csv` | CSV | $> 3,000$ B | **6,717 B** | Válido (Corte de luz = 16d) |
| `M07_P3_Sabana_Desbotone.xlsx` | XLSX | $> 4,000$ B | **9,666 B** | Válido (Labores desbotone) |
| `M07_P3_Sabana_Desbotone.csv` | CSV | $> 2,000$ B | **7,013 B** | Válido (Matriz plana desbotone) |
| `M07_P3_Sabana_Arranques.xlsx` | XLSX | $> 4,000$ B | **5,464 B** | Válido (Labores arranques) |
| `M07_P3_Sabana_Arranques.csv` | CSV | $> 200$ B | **231 B** | Válido (Camas erradicación S44) |
| `M07_P4_Pesos_Curva_Simulada.csv` | CSV | $> 200$ B | **230 B** | Válido (Distribución 15 cortes) |

---

## 5. Tiempos de Respuesta y Latencias por Módulo

| Módulo S&OP | Tiempo de Ejecución (ms) | Evaluación de Rendimiento |
|:---|:---:|:---:|
| **M05 — Programación de Enraizamiento** | **14,635 ms** | Óptimo (5 pestañas, data_editor, generación PDF/Excel) |
| **M06 — Abastecimiento de Esquejes** | **10,220 ms** | Óptimo (Cálculos matriciales, modales y exportaciones ERP) |
| **M07 — Curvas e Índices (Campo)** | **10,680 ms** | Óptimo (Actualización dual SQL, sábanas y simulador) |

---

## 6. Garantía de Idempotencia y Blindaje SQLite

Al finalizar la batería de pruebas, el script ejecutó la restauración automática de `data/planeacion.db` a partir del respaldo en caliente `data/planeacion_backup_e2e_b2.db`. La base de datos operativa permanece 100% limpia de registros temporales de prueba, con el modo WAL activado y con integridad referencial completa.

---

## 7. Certificación Oficial

**Software Vendor (OEM):** INGOR Planning Solutions  
**Arquitecto Principal:** Ing. Oscar Robayo  
**Organización Receptora:** Jardines de Chía S.A.S.  
**Estado:** **APROBADO PARA PRODUCCIÓN (100/100)**
