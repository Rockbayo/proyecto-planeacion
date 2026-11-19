# Certificación de Evidencia Técnica — Fase 3.0 (Etapa 1)
**Sistema S&OP Enterprise INGOR Planning**  
**Fecha de Certificación:** 19 de Noviembre de 2026  
**Alcance:** Ingesta de Recepción Diaria a Poscosecha (.xls), Snapshot Automático PER4 y Calibración Biológica de Corte Diario (M09).  
**Gobernanza:** 100% SQLite SSOT (Modo WAL), Transacciones ACID e Idempotencia Absoluta.

---

## 1. Resumen Ejecutivo

En cumplimiento de los requerimientos de la **Fase 3.0 — Etapa 1**, se ha implementado la infraestructura de datos, servicios analíticos y componentes de interfaz para conectar la recepción diaria física en poscosecha con el motor de planificación S&OP:

1. **Persistencia Relacional Unificada:** Creación de las 3 tablas maestras (`recepcion_diaria_poscosecha`, `snapshots_proyeccion_per4`, `perfil_biologico_corte_diario`) e índices optimizados en `data/planeacion.db`.
2. **Ingesta Granular Diaria:** Motor de decodificación OLE2/Excel (`xlrd` / `openpyxl`) con *forward-fill* automático de bloques, limpieza de subtotales y normalización de variedades.
3. **Fotografía / Snapshot PER4:** Registro automático congelado de la oferta proyectada para la semana $W+4$ (`semana_corte + 4 semanas`) durante la exportación de plantillas PER13 y botón de cierre en 1 clic.
4. **Calibración Biológica de Corte Diario (M09):** Aprendizaje empírico de curvas de cosecha diaria (`NORMAL_6D` y `LUNES_FESTIVO_5D`) con el algoritmo de Hamilton/Hare garantizando **0 tallos de diferencia**.

---

## 2. Radiografía de Base de Datos y Esquemas DDL

### 2.1. Tabla `recepcion_diaria_poscosecha`
Permite almacenar el desglose diario por bloque y variedad recibido físicamente en poscosecha:
```sql
CREATE TABLE IF NOT EXISTS recepcion_diaria_poscosecha (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha TEXT NOT NULL,
    semana_iso TEXT NOT NULL,
    dia_semana INTEGER NOT NULL,
    bloque TEXT NOT NULL,
    variedad TEXT NOT NULL,
    tallos INTEGER NOT NULL,
    fuente_archivo TEXT,
    fecha_carga TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(fecha, bloque, variedad)
);

CREATE INDEX IF NOT EXISTS idx_recep_sem_var ON recepcion_diaria_poscosecha(semana_iso, variedad);
CREATE INDEX IF NOT EXISTS idx_recep_fecha_bloque ON recepcion_diaria_poscosecha(fecha, bloque);
```
- **Idempotencia:** La restricción `UNIQUE(fecha, bloque, variedad)` asegura que al reingestar el mismo archivo semanal o semestral, la base de datos ejecute `UPSERT` sin duplicar filas.

### 2.2. Tabla `snapshots_proyeccion_per4`
Congela la fotografía de la proyección aprobada para la ventana $W+4$:
```sql
CREATE TABLE IF NOT EXISTS snapshots_proyeccion_per4 (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    semana_corte TEXT NOT NULL,
    semana_objetivo TEXT NOT NULL,
    variedad TEXT NOT NULL,
    tallos_proyectados INTEGER NOT NULL,
    origen TEXT DEFAULT 'M03_AUTO',
    fecha_snapshot TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(semana_corte, semana_objetivo, variedad)
);
```

### 2.3. Tabla `perfil_biologico_corte_diario`
Almacena los pesos porcentuales aprendidos por régimen operativo:
```sql
CREATE TABLE IF NOT EXISTS perfil_biologico_corte_diario (
    regimen TEXT NOT NULL,
    dia_semana INTEGER NOT NULL,
    peso_pct REAL NOT NULL,
    n_semanas INTEGER NOT NULL,
    fecha_actualizacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (regimen, dia_semana)
);
```

---

## 3. Servicios Implementados

### 3.1. Servicio de Recepción Diaria (`app/services/recepcion_diaria_service.py`)
- **`parsear_reporte_recepcion_xls(file_bytes, filename)`**:
  - Detección dinámica de filas de encabezado mediante búsqueda de celdas `Bloque` y `Variedad`.
  - Extracción y normalización de columnas de fecha (`YYYY-MM-DD`).
  - *Forward-fill* de bloques (formateados a dos dígitos: `01`..`06`).
  - Descarte estricto de filas de subtotales (`Total`, `Grand Total`, valores `<= 0`).
  - Cálculo automático de `semana_iso` (`SYYYYWW`) y `dia_semana` (`0=Lun .. 6=Dom`).
- **`guardar_recepcion_diaria_sqlite(df, filename)`**:
  - `INSERT INTO ... ON CONFLICT(fecha, bloque, variedad) DO UPDATE SET tallos=excluded.tallos, ...`
  - Recomputa automáticamente `recalcular_perfil_biologico_m09()` e invalida cachés.
- **`recalcular_perfil_biologico_m09()`**:
  - Clasifica semanas en régimen `NORMAL_6D` (semanas de lunes a sábado) o `LUNES_FESTIVO_5D` (semanas festivas).
  - Normaliza la suma de participación diaria exactamente al **100.0%**.
- **`registrar_snapshot_per4(semana_corte, df_forecast)`**:
  - Calcula la semana $W+4$ (`sumar_semanas_iso(semana_corte, 4)`).
  - Extrae las proyecciones agrupadas por variedad y persiste la foto con idempotencia.

---

## 4. Auditoría de Módulos Visuales (SAP Fiori Horizon)

### 4.1. Módulo 2: Precisión y Calibración S&OP (`app/ui/accuracy_ui.py`)
- Mantiene intacto el cargador de reportes Webflowers histórico.
- Expander adicionado: **"Ingesta de Recepción Diaria a Poscosecha (.xls — Semanal W-1 o Histórico)"** con uploader multi-archivo.
- 3 Indicadores compactos en tiempo real:
  1. *Rango de Fechas en SQLite:* `YYYY-MM-DD a YYYY-MM-DD`.
  2. *Registros y Tallos Diarios:* Conteo consolidado en SQLite.
  3. *Transición PER4 (W+4):* Fotos oficiales congeladas en SQLite.

### 4.2. Módulo 3: Balance de Oferta y Demanda S&OP (`app/ui/balance_sop_ui.py`)
- **Snapshot Automático Silencioso:** Se ejecuta cada vez que el usuario procesa o descarga plantillas PER13 en la Pestaña 4.
- **Botón Manual Discreto:** `Congelar Foto PER4 (W+4)` en la barra de herramientas superior para cierres manuales en 1 clic.

### 4.3. Módulo 9: Programación y Corte Diario (`app/ui/corte_ui.py`)
- Selector de Criterio de Distribución:
  1. `Perfil Laboral Reglamentario (41.5h)`
  2. `Perfil Biológico Real (Poscosecha)`
- Aplica los pesos aprendidos del régimen correspondiente (`NORMAL_6D` o `LUNES_FESTIVO_5D`).
- Cuadre exacto mediante algoritmo de cuotas enteras de Hamilton/Hare (**0 tallos de diferencia** vs. volumen semanal).

---

## 5. Matriz de Pruebas Unitarias y Validación E2E

| Prueba | Componente | Entrada / Condición | Resultado Esperado | Resultado Obtenido | Estado |
| :--- | :--- | :--- | :--- | :--- | :---: |
| **T01** | Parser `.xls` | Reporte sintético multi-día con totales | 18 registros extraídos, 0 totales | 18 registros, 0 totales | **EXITOSA** |
| **T02** | UPSERT Recepción | Carga de archivo idéntico duplicado | 0 registros duplicados en SQLite | 18 actualizados, 0 duplicados | **EXITOSA** |
| **T03** | Suma Perfil Biológico | `recalcular_perfil_biologico_m09()` | Suma de pesos diarios = 100.0% | Suma = 100.00% | **EXITOSA** |
| **T04** | Balance Corte M09 | Modo Laboral (Hamilton/Hare) | 0 tallos de diferencia vs semanal | 0 tallos de diferencia | **EXITOSA** |
| **T05** | Balance Corte M09 | Modo Biológico (Hamilton/Hare) | 0 tallos de diferencia vs semanal | 0 tallos de diferencia | **EXITOSA** |
| **T06** | Snapshot PER4 M03 | Proyección W+4 desde semana S202647 | Proyección congelada para S202651 | 24 variedades / 215,064 tallos | **EXITOSA** |
| **T07** | E2E Playwright | Navegación M02, M03 y M09 (1080p) | 0 excepciones `stException` | 0 excepciones detectadas | **EXITOSA** |

---

## 6. Evidencias Visuales Certificadas

1. **M02 — Ingesta Diaria e Indicadores SQLite:**  
   `docs/auditoria/fase3_m02_recepcion_diaria.png`
2. **M03 — Barra de Herramientas y Confirmación Snapshot PER4:**  
   `docs/auditoria/fase3_m03_congelar_per4.png`
3. **M09 — Modo Biológico Real y Cuadre de Tallos 0 Dif:**  
   `docs/auditoria/fase3_m09_perfil_biologico.png`
