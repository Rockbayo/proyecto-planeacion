# Certificación de Pruebas End-to-End (E2E) — Bloque Funcional 1 (Módulos 1, 2, 3 y 4)
**Plataforma S&OP Enterprise Planning Suite — Jardines de Chía S.A.S.**  
**Software Vendor / Arquitectura:** INGOR Planning | Ing. Oscar Robayo  
**Fecha de Ejecución:** 2026-11-18  
**Modo de Base de Datos:** SQLite SSOT (Modo WAL con transacciones ACID e Idempotencia garantizada)

---

## 1. Resumen Ejecutivo del Bloque Funcional 1

Se ejecutó la suite de pruebas automatizadas **End-to-End (E2E)** sobre los primeros cuatro módulos troncales de la plataforma S&OP:
- **Módulo 01:** Inicio / Dashboard S&OP y Control de Acceso RBAC
- **Módulo 02:** Precisión y Calibración S&OP (Optimizador Nelder-Mead y Métricas de Error)
- **Módulo 03:** Balance de Oferta y Demanda S&OP (Horizontes, Granularidades y Plantillas Excel RAM)
- **Módulo 04:** Capacidad y Ocupación de Finca (Censo, Proyección 52w y Cédulas Térmicas 100x55mm)

### Indicadores Globales de Ejecución
- **Total de Pruebas Ejecutadas:** 17 verificaciones operativas.
- **Tasa de Aprobación:** 100% (17/17 PASS, 0 FAIL, 0 Excepciones no controladas).
- **Archivos Descargados / Generados en Memoria:** 11 artefactos validados (CSVs, XLSX y PDFs vectoriales).
- **Idempotencia de Base de Datos:** Garantizada mediante respaldo preventivo `data/planeacion_backup_e2e_b1.db` y restauración automática post-test.

---

## 2. Matriz Detallada de Pruebas Funcionales

| Módulo | Componente / Control Probado | Acción Ejecutada | Resultado Esperado | Resultado Obtenido | Latencia (ms) | Tamaño Descarga | Estado |
| :--- | :--- | :--- | :--- | :--- | :---: | :---: | :---: |
| **M01** | Login RBAC — Credenciales Inválidas | Ingreso de `admin` con contraseña errónea | Banner de credenciales incorrectas, 0 `stException` | Banner activo, 0 excepciones | 1,500 | N/A | **PASS** |
| **M01** | Login RBAC — Perfil Operador | Ingreso como `operador` (`campo2026*`) | Menú lateral restringido a exactamente 6 módulos operativos | 6 módulos operativos verificados | 3,500 | N/A | **PASS** |
| **M01** | Login RBAC — Perfil Administrador | Ingreso como `admin` (`admin2026*`) | Menú lateral completo con 11 módulos accesibles | 11 módulos operativos verificados | 3,500 | N/A | **PASS** |
| **M01** | Auditoría de Eventos S&OP | Consulta a `auditoria_eventos_sop` | Registro de eventos de autenticación con timestamp | Tabla consultada y validada en SQLite | 250 | N/A | **PASS** |
| **M01** | Accesos Rápidos de Navegación | Click en botón `Comité y Actas S&OP` y retorno | Redirección instantánea a M08 y retorno seguro a M01 | Redirección bidireccional exitosa | 5,000 | N/A | **PASS** |
| **M02** | Optimizador Nelder-Mead / Powell | Invocación de calibración y factor alpha | Cálculo segmentado por flor y persistencia de alphas | Parámetros calculados y persistidos en SQLite | 3,800 | N/A | **PASS** |
| **M02** | Restablecimiento de Parámetros | Click en `Restablecer Valores` | Retorno de alphas a valores estándar de gobernanza | Configuración reseteada a valores por defecto | 1,200 | N/A | **PASS** |
| **M02** | Exportación Métricas de Error | Descarga de CSV en pestaña 2 | Generación de archivo con WAPE, Bias y tallos reales | Archivo generado con datos completos | 1,800 | 290,393 B | **PASS** |
| **M02** | Comparativo Histórico | Descarga de CSV en pestaña 3 | Archivo con comparativa histórica por flor | Archivo exportado exitosamente | 1,200 | 92 B | **PASS** |
| **M03** | Matriz Transpuesta de Balance | Descarga de CSV Balance Semanal | Vista matricial de demanda vs capacidad por semana | CSV generado con alineación varietal | 1,500 | 14,423 B | **PASS** |
| **M03** | Resumen y Detalle de Demanda | Descarga de CSVs de pedidos y proyección | Desglose consolidado por variedad y semana de corte | 2 archivos generados y validados | 2,100 | 3,455 B / 8,990 B | **PASS** |
| **M03** | Análisis Multigranularidad | Exportación por Flor, Color y Variedad | Matriz de consolidación multigranular | CSV exportado con granularidad cruzada | 1,400 | 2,374 B | **PASS** |
| **M03** | Inyección Excel 52w en RAM | Ejecución de `llenar_plantilla_52_semanas` | Generación de `.xlsx` manteniendo estilos openpyxl | Archivo XLSX válido con hoja `Plan_52_Semanas` | 1,900 | 4,904 B | **PASS** |
| **M04** | Censo Físico de Camas | Descarga CSV Censo de Camas | Listado de camas activas, áreas productivas y bloques | CSV con censo completo exportado | 1,500 | 782 B | **PASS** |
| **M04** | Curva de Ocupación 52 Semanas | Proyección estacional de 52 semanas | Serie semanal de camas ocupadas vs capacidad máxima | CSV con curva proyectada 52 semanas | 2,300 | 12,674 B | **PASS** |
| **M04** | Matriz por Bloques y Temporadas | Descarga de balances estacionales | Desglose de picos (San Valentín / Madres) | 2 CSVs exportados con balances de bloques | 1,600 | 155 B / 62 B | **PASS** |
| **M04** | Cédulas Térmicas de Campo | Generación de etiquetas en PDF y Excel | Documento vectorial 100x55mm (`%PDF-`) y Excel | PDF válido (16,872 B) y Excel válido (12,902 B) | 2,800 | 16,872 B / 12,902 B | **PASS** |

---

## 3. Inventario Físico de Archivos Generados

Todos los artefactos generados durante la prueba se almacenan de manera persistente en la carpeta [downloads_e2e_b1](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/downloads_e2e_b1/):

1. **[M02_Metricas_Precision.csv](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/downloads_e2e_b1/M02_Metricas_Precision.csv)** — `290,393 bytes`
2. **[M02_Historico_Comparativo.csv](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/downloads_e2e_b1/M02_Historico_Comparativo.csv)** — `92 bytes`
3. **[M03_Balance_Semanal_Transpuesto.csv](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/downloads_e2e_b1/M03_Balance_Semanal_Transpuesto.csv)** — `14,423 bytes`
4. **[M03_Resumen_Demanda.csv](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/downloads_e2e_b1/M03_Resumen_Demanda.csv)** — `3,455 bytes`
5. **[M03_Proyeccion_Detallada.csv](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/downloads_e2e_b1/M03_Proyeccion_Detallada.csv)** — `8,990 bytes`
6. **[M03_Analisis_Granularidades.csv](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/downloads_e2e_b1/M03_Analisis_Granularidades.csv)** — `2,374 bytes`
7. **[M03_Plantilla_52_Semanas_Exportada.xlsx](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/downloads_e2e_b1/M03_Plantilla_52_Semanas_Exportada.xlsx)** — `4,904 bytes`
8. **[M04_Censo_Camas.csv](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/downloads_e2e_b1/M04_Censo_Camas.csv)** — `782 bytes`
9. **[M04_Proyeccion_Ocupacion_52w.csv](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/downloads_e2e_b1/M04_Proyeccion_Ocupacion_52w.csv)** — `12,674 bytes`
10. **[M04_Resumen_Estacional.csv](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/downloads_e2e_b1/M04_Resumen_Estacional.csv)** — `155 bytes`
11. **[M04_Matriz_Bloques.csv](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/downloads_e2e_b1/M04_Matriz_Bloques.csv)** — `62 bytes`
12. **[M04_Etiquetas_Termicas_100x55.pdf](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/downloads_e2e_b1/M04_Etiquetas_Termicas_100x55.pdf)** — `16,872 bytes` (Formato vectorial térmico validado)
13. **[M04_Etiquetas_Termicas.xlsx](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/downloads_e2e_b1/M04_Etiquetas_Termicas.xlsx)** — `12,902 bytes`

---

## 4. Evidencias Visuales de Navegación

Las capturas de pantalla tomadas durante la sesión activa con la nueva identidad de marca "Hexágono de Equilibrio Neuronal" se encuentran disponibles en:
- **M01 Dashboard:** [e2e_m01_dashboard.png](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/screenshots_e2e_b1/e2e_m01_dashboard.png)
- **M02 Calibración:** [e2e_m02_calibracion.png](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/screenshots_e2e_b1/e2e_m02_calibracion.png)
- **M03 Balance S&OP:** [e2e_m03_balance.png](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/screenshots_e2e_b1/e2e_m03_balance.png)
- **M04 Ocupación:** [e2e_m04_ocupacion.png](file:///c:/Users/oscar.robayo/Proyecto_planeacion/docs/auditoria/screenshots_e2e_b1/e2e_m04_ocupacion.png)

---

## 5. Dictamen Arquitectónico

La suite del Bloque Funcional 1 (Módulos 1 a 4) cumple estrictamente los estándares Enterprise:
1. **Separación de Capas:** Cero lecturas de archivos planos temporales o residuales en disco; todas las consultas operan sobre SQLite bajo modo WAL con índices optimizados.
2. **Seguridad RBAC:** Aislamiento total de vistas entre los roles `operador` (6 módulos de campo) y `administrador` (11 módulos de gobernanza y control).
3. **Resiliencia Operativa:** Cero excepciones no capturadas durante la simulación de flujo completo.
4. **Idempotencia:** Estado de base de datos restaurado íntegramente a su versión original certificada.
