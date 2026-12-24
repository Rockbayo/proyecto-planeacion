# Registro de Cambios — Rama `lab/prod-sop` (Limpieza de Tarjetas KPI)

- **Fecha:** 2026-12-24
- **Rama:** `lab/prod-sop` (base `main` `1cf7ffe`)
- **Objetivo:** Eliminar textos redundantes o de relleno en las tarjetas `<app-kpi-card>` de la suite (información que repetía el título, la unidad o datos ya visibles en tablas/gráficas) y completar la unificación de iconos vectoriales SVG S&OP.

---

## 1. Cambios por módulo

| Módulo | Archivo | Qué cambió y por qué |
| :--- | :--- | :--- |
| **Curvas Fenológicas** | `frontend-angular/src/app/features/curvas/curvas.component.ts` | - Migrados todos los iconos Unicode (`▦`, `✿`, `◈`, `⇄`) a SVG semánticos (`layers`, `sprout`, `trend`, `percent`, `calendar`, `beds`, `target`, `clock`).<br>- Movidas unidades al título (`Ciclos Totales (lotes)`, `Pérdidas Totales (tallos)`, `Ciclo Promedio (días)`).<br>- Eliminados subtítulos y deltas redundantes (`Lotes cosechados evaluados`, `Total plantas en suelo`, `Producción comercial efectiva`, `Rendimiento agronómico ponderado`, `Campo Activo · Programación semanal de labores`, `Camas Piloto · Registros con trazabilidad`, `Calibrado SQLite · Promedio del subconjunto activo`). |
| **Plan Maestro & MVA** | `frontend-angular/src/app/features/actas/actas.component.ts` | - Eliminados `Solicitado · Requerimiento comercial`, `Finca Viable`, `EVERYDAY, FALL, XMASS` y `Validados · Combinaciones en temporada`.<br>- Compactados rango de semanas (`semana_min a semana_max`) y variación (`X% alineación`). |
| **Usuarios & Roles** | `frontend-angular/src/app/features/usuarios/usuarios.component.ts` | - Eliminados subtítulos técnicos/obvios (`Sistema · Usuarios registrados en SQLite`, `Con acceso habilitado`, `Seguridad · Privilegio de control total`, `Perfiles · Configurados en SQLite`). |
| **Abastecimiento MVA** | `frontend-angular/src/app/features/pedido-mva/pedido-mva.component.ts`<br>`api/pedido_mva_service.py` | - Eliminados `Semanal S&OP` (ya indica `esq/sem`), `En Suelo`, `Horizonte regular: ...` y `Cubre mermas fito, descarte y faltantes`.<br>- Retirados de la barra de sub-pestañas el indicador de ocupación actual (`Fís. / Com. / INV`, ya visible en Capacidad y Resumen) y el badge duplicado `Ventana XXXX`.<br>- Unificado en un **único selector** (`Desde XXXX (+20s..+24s)`, `+24s` predeterminada) acotado estrictamente entre `+20` y `+24` semanas con piso mínimo de `20` semanas en backend. |
| **Cosecha & Corte Diario** | `frontend-angular/src/app/features/corte-diario/corte-diario.component.ts` | - Eliminados `Exigencia media para personal de campo` y `Máxima concentración de labor`. |
| **Enraizamiento** | `frontend-angular/src/app/features/enraizamiento/enraizamiento.component.ts` | - Eliminados `Stock Previo · Existencias en frío`, `Material recibido de propagación`, `Programación teórica del plano`, `Campo Definitivo · Naves y camas asignadas` y `ejecución SQLite`. |
| **Calibración & Precisión** | `frontend-angular/src/app/features/precision-calibracion/precision-calibracion.component.ts` | - Movida unidad `(días)` al título `Ritmo por Clima (días)` y compactado el subtítulo de GDD/lluvia.<br>- Eliminada nota `Abren más de 1,5 días antes` en `Lotes Adelantados` y repetición de `(X lotes)` en `Lotes en Tiempo`. |
| **Capacidad & Ocupación** | `frontend-angular/src/app/features/capacidad-ocupacion/capacidad-ocupacion.component.ts` | - Simplificado subtítulo de `Ocupación Actual en Suelo` de `Comercial 844 · INV 4 (aparte)` a `+ 4 INV` (evita repetir `844` y quita `(aparte)`). |

---

## 2. Impacto en lógica / datos / contratos
- **Ninguno:** cambios exclusivamente de presentación en plantillas Angular (`<app-kpi-card>`). No se modificaron endpoints, cálculos, cachés ni `data/planeacion.db`.

## 3. Verificación
- `npx tsc --noEmit --noUnusedLocals --noUnusedParameters`: **0 errores**.
- `npx ng build --configuration production`: **0 errores, 0 advertencias**.
