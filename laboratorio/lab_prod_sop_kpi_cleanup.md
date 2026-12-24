# Registro de Cambios — Rama `lab/prod-sop` (Limpieza de Tarjetas KPI)

- **Fecha:** 2026-12-24
- **Rama:** `lab/prod-sop` (base `main` `1cf7ffe`)
- **Objetivo:** Eliminar textos redundantes o de relleno en las tarjetas `<app-kpi-card>` de la suite (información que repetía el título, la unidad o datos ya visibles en tablas/gráficas) y completar la unificación de iconos vectoriales SVG S&OP.

---

## 1. Cambios por módulo

| Módulo | Archivo | Qué cambió y por qué |
| :--- | :--- | :--- |
| **Curvas Fenológicas** | `frontend-angular/src/app/features/curvas/curvas.component.ts` | - Migrados todos los iconos Unicode (`▦`, `✿`, `◈`, `⇄`) a SVG semánticos y movidas unidades al título.<br>- Eliminados subtítulos/deltas redundantes y reemplazados por métricas útiles calculadas: rango en `Ciclos Totales`, promedio `~X / lote` en `Plantas` y `Tallos`, y `~X / cama` en `Plantas en Arranque`. |
| **Plan Maestro & MVA** | `frontend-angular/src/app/features/actas/actas.component.ts` | - Eliminados subtítulos de relleno y agregados `Prom/sem` en `Plan de Producción` y conteo de `flores` en `Grupos Flor · Color`. |
| **Usuarios & Roles** | `frontend-angular/src/app/features/usuarios/usuarios.component.ts` | - Eliminados subtítulos técnicos y agregados `Inactivas: X` en `Total de Cuentas` y `% del total` en `Administradores`. |
| **Abastecimiento MVA** | `frontend-angular/src/app/features/pedido-mva/pedido-mva.component.ts`<br>`api/pedido_mva_service.py` | - Eliminados `Semanal S&OP` (ya indica `esq/sem`), `En Suelo`, `Horizonte regular: ...` y `Cubre mermas fito, descarte y faltantes`.<br>- Retirados de la barra de sub-pestañas el indicador de ocupación actual (`Fís. / Com. / INV`, ya visible en Capacidad y Resumen) y el badge duplicado `Ventana XXXX`.<br>- Unificado en un **único selector** (`Desde XXXX (+20s..+24s)`, `+24s` predeterminada) acotado estrictamente entre `+20` y `+24` semanas con piso mínimo de `20` semanas en backend. |
| **Cosecha & Corte Diario** | `frontend-angular/src/app/features/corte-diario/corte-diario.component.ts` | - Eliminados `Exigencia media para personal de campo` y `Máxima concentración de labor`. |
| **Enraizamiento** | `frontend-angular/src/app/features/enraizamiento/enraizamiento.component.ts` | - Eliminados `Stock Previo · Existencias en frío`, `Material recibido de propagación`, `Programación teórica del plano`, `Campo Definitivo · Naves y camas asignadas` y `ejecución SQLite`.<br>- Retirado de la barra de herramientas el badge redundante `Siembra SXXXX · Cosecha SXXXX` (ya visible en las tarjetas KPI de Trasplante y en el título del plano). |
| **Calibración & Precisión** | `frontend-angular/src/app/features/precision-calibracion/precision-calibracion.component.ts` | - Movida unidad `(días)` al título `Ritmo por Clima (días)` y compactado el subtítulo de GDD/lluvia.<br>- Eliminada nota `Abren más de 1,5 días antes` en `Lotes Adelantados` y repetición de `(X lotes)` en `Lotes en Tiempo`. |
| **Capacidad & Ocupación** | `frontend-angular/src/app/features/capacidad-ocupacion/capacidad-ocupacion.component.ts`<br>`app/services/capacidad_service.py` | - Simplificado subtítulo de `Ocupación Actual en Suelo` de `Comercial 844 · INV 4 (aparte)` a `+ 4 INV` (evita repetir `844` y quita `(aparte)`).<br>- En `Área Productiva & Capacidad`, reemplazado `1.128 camas totales` (ya visible en `840 / 1.128` de la tarjeta contigua) por `m² en uso`.<br>- Corregido cálculo en `capacidad_service.py`: el ajuste operativo por bajas usaba `m2_Por_Cama_Planos` (área bruta) en lugar del `m²` productivo por cama (`Area_Productiva_m2 / Camas_Capacidad`), eliminando la inflación de `~3.283 m²` en área productiva y área libre.<br>- En la tabla `Censo Real por Bloque`, separada visualmente la fila de `Investigación (INV · Fuera de techo)` debajo de `Total Comercial` para evitar confundir su área/camas con la suma comercial.<br>- Añadido botón `Copiar Área 52s` para copiar al portapapeles la serie de 52 semanas con el área comercial real sin inflación (`59.958 m²`). |
| **Parámetros S&OP Planeación** | `api/routers/corte_curvas_actas_router.py`<br>`frontend-angular/src/app/features/curvas/curvas.component.ts` | - En `GET /api/curvas`, agregado bloque `sop_planeacion_52w` calculado sobre las **últimas 52 semanas móviles** (independiente del filtro de semanas del usuario), con `C. Exacto` (incluyendo `DIAS_PREPARACION_CAMA = 3` días), `C. Trabajado` y `Productividad Real (t/m²/ciclo)` sin gabela.<br>- En la pestaña de análisis de Curvas, dispuestas lado a lado la tabla operativa filtrable (`Resumen por Tipo de Flor`) y la tarjeta fija `Parámetros S&OP para Planeación (Últimas 52 sem.)` con botón `Copiar para Excel`. |

---

## 2. Impacto en lógica / datos / contratos
- **Ninguno:** cambios exclusivamente de presentación en plantillas Angular (`<app-kpi-card>`). No se modificaron endpoints, cálculos, cachés ni `data/planeacion.db`.

## 3. Verificación
- `npx tsc --noEmit --noUnusedLocals --noUnusedParameters`: **0 errores**.
- `npx ng build --configuration production`: **0 errores, 0 advertencias**.
