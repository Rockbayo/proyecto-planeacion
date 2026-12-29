# Análisis E2E de `Pronosticador_AL.xlsx` (Insumo para Nueva Finca `FD` / Alstroemeria)

- **Fuente:** `origin/deploy/regional-planning:data/seeds/Pronosticador_AL.xlsx` (commit `372e19d`, `5.94 MB`, `15` hojas).
- **Propósito:** Contextualizar la estructura, lógica de cálculo y requisitos de transformación para dar de alta la finca **`FD`** (cultivo **Alstroemeria**) en TerraPlan S&OP.

---

## 1. Inventario de Hojas y Función Analítica

| # | Hoja | Dimensión (`F×C`) | Función en el libro |
|---:|---|---:|---|
| 1 | `Proyeccion_Campo` | `126 × 34` | Captura/ajuste manual semanal por `Bloque + Variedad` (`Sector 2`) en tallos y `T/M2`. |
| 2 | `Prueba de Escritorio` | `49 × 24` | Comparativo `Matemático (7,4 T/M2)` vs `Reto gente (6,73 T/M2 Exportable)` por variedad. |
| 3 | `Analisis Variedad` | `205 × 76` | Participación `% X BLOQUE` y serie desde `S202201` por `Bloq_Var`. |
| 4 | `Produccion` | `170 × 370` | **Histórico maestro semanal** (`S202001` → `S202652`, 365 semanas) por `Bloq_Var`, más bloques de resumen en filas inferiores. |
| 5 | `%Nacional` | `570 × 289` | Tallos nacionales por variedad desde `S202401` (merma/mercado nacional vs exportable). |
| 6 | `Pry_Arranques` | `11.916 × 98` | Tabla plana (`Bloque`, `Color`, `Variedad`, `Semana`, `Valor`) + Pivot de renovaciones/arranques (`S202620+`). |
| 7 | `Pronóstico` | `274 × 318` | Proyección semanal de tallos por `Bloq_Var` usando `INDEX(Areas!...)` × productividad. |
| 8 | `Simulacion` | `40 × ...` | Escenario base constante por `Bloq_Var`. |
| 9 | `Hoja2` | `85 × 5` | Pivot auxiliar por bloque/variedad (`S202503–S202505`). |
| 10 | `Prod Exp` | `185 × 422` | Productividad exportable semanal (`tallos/m²/sem`, ej. `5.4–12.2`) por `Bloq_Var` desde `S202001`. |
| 11 | `Productividad 52SEM` | `453 × 240` | Ventana móvil de 52 semanas (`S202301+`). |
| 12 | `52 SEM INFORME` | `85 × 31` | Comparativo interanual (`202410` vs `202510`) y **censo de `Camas` por `Bloque + Variedad`**. |
| 13 | `Productividad Exp` | `64 × 33` | Productividad exportable vs `%Nacional`. |
| 14 | `Plantilla 52` | `110 × 119` | **Plan comercial por Grado** (`Fancy`, `Select`, `Standard`, `Super Select`) a 91 semanas (`202640` → `202825`). |
| 15 | *(Hojas de soporte / referencias)* | — | Referencia a `Areas!` en fórmulas de `Pronóstico`. |

---

## 2. Datos Maestros Extraídos para Finca `FD`

- **Tipo de flor / Cultivo:** `Alstroemeria`
- **Bloques físicos (`11`):** `01`, `02`, `03`, `04`, `05`, `06`, `07`, `08`, `10`, `11`, `7B`
- **Camas activas censadas (`52 SEM INFORME`):** **`698` camas** en **`61` combinaciones** `Bloque + Variedad`
- **Códigos de Color:** `DP` (*DarkPink*), `GR`, `LV`, `OR`, `PK`, `PU`, `RD`, `WH`, `YW`
- **Variedades representativas:** `Bali`, `Bella Star`, `Berlin`, `Bodega`, `Chicago`, `Cote dAzur`, `Dubai`, `Galaxy`, `Gypsy`, `Helena`, `Hercules`, `Himalaya`, `Hot Pepper`, `Intenz Pink`, `Kodiak`, `May Fair`, `Mila`, `Monte Azzurro`, `Nadya`, `Napoli`, `Natalya`, `Orange Queen`, `Peace`, `Platina`, `Primadonna`, `Pumori`, `Seattle`, `Senna`, `Shakira`, `Snowtime`, `Virginia`, `Whistler` *(nota: la hoja `Produccion` mezcla filas resumen numéricas en filas inferiores que deben filtrarse al parsear)*.
- **Distribución por Grado (`Plantilla 52`):** `Select` (`60%`), `Fancy` (`20%`), `Super Select` (`20%`), `Standard` (`0%`).

---

## 3. Diferencias Clave frente a `CH` (Crisantemo) y Plan E2E para Mañana

1. **Modelo Fenológico (Continuo vs. Discreto):**
   - `CH` (Crisantemo) opera por ciclos cerrados (~12 semanas: enraizamiento → siembra → corte total → arranque).
   - `FD` (Alstroemeria) es **cultivo perenne/continuo**: las camas producen semanalmente (`tallos / m² / semana` en `Prod Exp`) con renovaciones parciales (`Pry_Arranques`) y desglose por **Grado** (`Plantilla 52`) + **% Nacional** (`%Nacional`).
2. **Alta Guiada de `FD` en `/onboarding`:**
   - Paso 1: Crear sede `FD` (`Alstroemeria`), departamento/municipio y clima.
   - Paso 2: Parametrizar `Alstroemeria` como cultivo continuo (sin ciclo de arranque total a semana 12, o con parámetro de cultivo perenne).
   - Paso 3: Cargar plantillas generadas a partir de `Pronosticador_AL.xlsx`:
     - **Bloques y Camas**: `11` bloques, `698` camas (`52 SEM INFORME`).
     - **Variedades y Colores**: limpiar filas totales/numéricas de `Produccion` / `52 SEM INFORME`.
     - **Histórico de Producción / Curvas (`Prod Exp` + `Produccion`)**: ingestar las 365 semanas limpias (`S202001–S202652`) para calibración y WAPE.
     - **Plan / Presupuesto (`Plantilla 52`)**: consolidar `202640–202825` por variedad/semana (sumando grados o conservando mix de grados).
3. **Validación Multi-Finca:**
   - Verificar aislamiento estricto entre `CH` y `FD` en Dashboard, Balance, Curvas, Precisión, Capacidad, MIPE y `/movil`.
