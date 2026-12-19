# Reglas de Negocio S&OP — Planeación y Capacidad

Este documento consolida las reglas operativas y de visualización vigentes en la plataforma para mantener alineados los criterios de Gerencia, Planeación y Operaciones.

---

## 1. Plan Original vs. Plan Ajustado por Capacidad

| Vista / Módulo | Serie de Plan Utilizada | Propósito de Negocio |
| :--- | :--- | :--- |
| **Resumen Ejecutivo (Dashboard)** | **Plan de Producción Original** (`Tallos Pedidos (Plan)`) | Comparar la demanda comercial real frente al **Presupuesto oficial** y la **Oferta Proyectada**, sin distorsiones operativas. |
| **Balance Oferta vs. Demanda** | **Plan Ajustado por Capacidad** (`Tallos a Producir (Capacidad)`) | Arena operativa para gestionar la finca: buscar la máxima producción posible aprovechando la capacidad disponible dentro de los límites permitidos. |

> Si en algún escenario no existe la columna de capacidad ajustada, el sistema utiliza el plan original como respaldo.

---

## 2. Margen Parametrizable de Exceso sobre el Plan (+15% por defecto)

- **Parámetro global:** `Margen Exceso Plan (%)` en **Parametrización / Gobernanza S&OP** (`tolerancia_sobrecupo_pct`).
  - **Valor por defecto:** `15%` (equivalente a un tope máximo de **115%** de cumplimiento sobre el Plan S&OP).
  - **Rango configurable:** `0%` a `50%`, ajustable según las necesidades de la finca.
- **Separación entre Capacidad Física y Cumplimiento del Plan:**
  - La **capacidad física de la finca** (`1,128` camas máximas, incluyendo las `8` camas del Bloque 07) es un límite físico estricto que nunca se rebasa.
  - El **margen de exceso (+15%)** aplica sobre la meta de producción comercial: siempre que haya camas físicas disponibles, se permite producir hasta ese colchón por encima del plan original.
- **Cómo actúa en la operación:**
  1. **Múltiplos de cama estándar (`5,200` esquejes/cama):** Al redondear o completar camas, solo se absorbe excedente si no se supera el tope `100% + Margen Exceso Plan (%)`.
  2. **Nivelación autónoma (Buffer en cuarto frío `+1 sem`):** Cuando una semana supera el tope de sobrecupo (por defecto `>115%`), el sistema intenta desplazar parte del lote una semana adelante si la semana siguiente tiene espacio dentro del margen.
  3. **Alertas operativas:** Los lotes que rebasan el margen configurado se marcan con alerta de **Sobrecupo Plan** en el plano operativo.
  4. **Tope de reprogramación por faltante (máximo `+1 semana`):** Si un material no llega para la ejecución de la semana actual (`W`), se reprograma una sola vez para la semana siguiente (`W+1`). Si en `W+1` tampoco llega, **no se vuelve a reprogramar hacia `W+2`** (evitando arrastres infinitos hacia el futuro).

---

## 3. Presupuesto Oficial, Temporadas y Horizonte Anual

- **Presupuesto:** Se carga sobre las **Unidades Semana** oficiales (sin ajustes de mercadeo).
- **Temporadas (Holidays):** La clasificación semanal de cada temporada (San Valentín, Madres, Summer, Fall, Navidad, Regular) se rige por la **configuración propia de temporadas en la plataforma**, no por las etiquetas del archivo de presupuesto.
- **Filtro por Año en Resumen Ejecutivo:** Al seleccionar un año específico (ej. `2027`), el sistema amplía automáticamente el horizonte consultado para mostrar las **52 semanas completas** de ese año.

---

## 4. Regla General de Diseño y Scroll en Vistas (Sin Desbordamiento)

Para evitar barras de desplazamiento externas o parásitas en cualquier módulo de la plataforma:
1. **Contenedor raíz de la aplicación (`.apex-canvas`):** Debe mantenerse acotado al alto de la pantalla (`flex: 1 1 0%; min-height: 0;`), nunca con crecimiento libre (`flex: 1 0 auto`).
2. **Módulos con tablas o matrices:** El componente de vista debe fijar su alto al contenedor (`height: 100%; min-height: 0; overflow: hidden; display: flex; flex-direction: column;`).
3. **Scroll exclusivo en datos:** Únicamente los contenedores internos de tablas/matrices (`flex: 1; min-height: 0; overflow: auto;`) deben mostrar scroll cuando el volumen de filas o columnas lo requiera, manteniendo encabezados fijos (`position: sticky`).

---

## Referencias Técnicas en el Código

- Parámetro global de sobrecupo: `app/core/config_provider.py` (`get_tolerancia_sobrecupo_pct`) y `frontend-angular/src/app/features/parametrizacion/parametrizacion.component.ts`
- Selección de Plan Original vs. Capacidad: `app/services/balance_service.py` (`obtener_serie_plan_maestro_52w`), `app/services/dashboard_service.py` (`obtener_plan_maestro_unificado_52w`) y `api/routers/m01_m03_router.py` (`get_m01_dashboard`)
- Motor de nivelación y múltiplos de cama: `app/services/enraizamiento_service.py` (`obtener_tolerancia_sobrecupo_sop`)
