# Hoja de Ruta QA — Pruebas de Responsividad (TerraPlan / Regional Planning S&OP)

- **Rama de auditoría:** `audit/prod-review-sop` (base `main` `1cf7ffe`)
- **Respaldo congelado:** `backups/planeacion_pre_audit_20261223.db` (`SHA-256: 44EB28CA2FE66F5656AD113AEF74BA7D8C715B32794961EE0FFD4E1118010289`)
- **Entorno de prueba:** clon aislado en `tmp/` + Chromium headless (`playwright-core`) en ambos perfiles (`terraplan` y `regional_planning`).

---

## 1. Matriz de Viewports Obligatorios

| ID | Perfil de Dispositivo | Resolución (`W × H`) | Breakpoint CSS asociado | Objetivo QA |
| :-: | :--- | :--- | :--- | :--- |
| **VP-1** | Desktop HD / Portátil | `1366 × 768` | Base / `<= 1440px, <= 840px` | Cero scroll horizontal, KPIs en fila, gráficas completas, sidebar expandido (`260px`). |
| **VP-2** | Tablet Landscape | `1024 × 768` | `<= 1024px` (`_tokens-apex-ibcs.scss`, `dashboard-sop`) | Sidebar colapsado (`68px`) sin tapar contenido, grids adaptados sin solapamiento. |
| **VP-3** | Tablet Portrait | `768 × 1024` | `<= 960px` / `<= 768px` | Split-screens (`login`, `balance`, `curvas`, `calibracion`) apilados a `1fr`, tablas con scroll interno controlado (`overflow-x: auto`). |
| **VP-4** | Móvil Estándar | `390 × 844` | `<= 560px` (`styles.scss`) | Cero desbordamiento de `document.documentElement.scrollWidth > clientWidth`, formularios/modales utilizables, botones sin recorte ni solapamiento. |

---

## 2. Cobertura Completa de Rutas (12 Módulos)

| Orden | Ruta Angular | Módulo | Riesgos críticos a inspeccionar | Estado |
| :-: | :--- | :--- | :--- | :--- |
| 1 | `/login` | Acceso (`LoginComponent`) | Panel split `1.08fr / 0.92fr`, hero oculto o apilado en `<= 960px`, inputs sin zoom/overflow en `390px`. | `[x] PASS (4/4 VP)` |
| 2 | `/dashboard-sop` | Resumen Ejecutivo (`M01`) | Grid de 5 KPI cards, gráfica ECharts 52s, Mix por Tipo y tabla Temporadas. | `[x] PASS (4/4 VP)` |
| 3 | `/balance-sop` | Balance Oferta vs Plan | Gráfica 3 tramos + brecha IBCS, tabla transpuesta 52 columnas (scroll horizontal interno, no de página). | `[x] PASS (4/4 VP)` |
| 4 | `/capacidad-ocupacion` | Capacidad & Ocupación (`M04`) | Subtabs, 2 gráficas ECharts lado a lado, tabla Censo Real por Bloque. | `[x] PASS (4/4 VP)` |
| 5 | `/precision-calibracion` | Calibración & Precisión (`M02/M09`) | Split `1150px` / `1100px` / `960px`, tabla parámetros y comparativo anual ECharts. | `[x] PASS (4/4 VP)` |
| 6 | `/enraizamiento` | Programación Enraizamiento | Toolbar filtros semana, tabla operativa editable (inputs en tabla) y vista `@media print`. | `[x] PASS (4/4 VP)` |
| 7 | `/pedido-mva` | Abastecimiento MVA | KPIs superiores, tabla horizonte `+24s` con scroll horizontal contenido. | `[x] PASS (4/4 VP)` |
| 8 | `/corte-diario` | Cosecha & Corte Diario | Selector de fecha/temporada, carga granular y tabla diaria. | `[x] PASS (4/4 VP)` |
| 9 | `/curvas` | Curvas Fenológicas | Split maestro/detalle (`<= 1100px`), altura `max-height: 70vh` en `<= 960px`, ECharts curva. | `[x] PASS (4/4 VP)` |
| 10 | `/actas` | Plan Maestro & MVA | Gráfica Plan vs Capacidad, tabla Plan Aprobado y badges `SELLADO_SABADO`. | `[x] PASS (4/4 VP)` |
| 11 | `/parametrizacion` | Configuración Finca | Subtabs (`identidad`, `cultivos`, `infra`, `mano`, `gobernanza`), toggle TerraPlan/RP, grid paletas. | `[x] PASS (4/4 VP)` |
| 12 | `/usuarios` | Usuarios & Roles | Tabla de cuentas, asignación de módulos y modales de confirmación (`ConfirmModalComponent`). | `[x] PASS (4/4 VP)` |

---

## 3. Criterios QA Estrictos (Pass / Fail Automático + Visual)

Cada combinación `(Ruta × Viewport)` debe cumplir **todos** los siguientes criterios para marcarse `PASS`:

1. **Cero desbordamiento horizontal de página:** `document.documentElement.scrollWidth <= window.innerWidth` (tolerancia `0–1 px`).
2. **Contención de tablas anchas:** las tablas de 13–52 semanas deben scrollear dentro de su contenedor `.table-wrap` (`overflow-x: auto`) sin empujar el layout ni romper el viewport.
3. **ECharts responsivos:** todo `<canvas>` de ECharts debe tener `width > 0`, `height > 0` y no salirse del ancho de su tarjeta padre (`rect.right <= parentRect.right + 2`).
4. **Cero solapamiento o recorte de texto/botones:** botones de toolbar, `collapse-pill`, KPIs, tabs y badges sin texto cortado fuera de su caja ni superpuestos.
5. **Shell y navegación en `<= 1024px` y `390px`:** sidebar colapsado o drawer funcional sin tapar el `router-outlet` ni el `topbar`.
6. **Modales y formularios:** `ConfirmModalComponent` y formularios de login/parametrización centrados y completamente visibles dentro de `390 × 844`.

---

## 4. Fases de Ejecución

- **Fase 1 — Barrido automatizado DOM + Capturas (`48` combinaciones = `12` rutas × `4` viewports):** script Playwright sobre clon aislado en `tmp/` midiendo `scrollWidth`, bounding boxes de ECharts, tablas, botones y capturando evidencias de fallos.
- **Fase 2 — Triage por severidad (`Blocker` / `Mayor` / `Menor`):** clasificación de cualquier desbordamiento, tabla sin wrapper o gráfica desalineada.
- **Fase 3 — Remediación mínima y re-verificación:** parches CSS/SCSS/componentes, `npx ng build --configuration production` (`NG_BUILD_EXIT=0`), re-corrida Playwright hasta `48/48 PASS` y revisión visual de capturas en `768px` y `390px`.
- **Fase 4 — Cierre QA:** reporte final con evidencias, limpieza de `tmp/` y PR hacia `main`.

---

## 5. Resultados Ejecutados (Evidencia Playwright)

- **Corrida inicial (Fase 1):** `TOTAL=48 PASS=30 FAIL=18` (`VP-1` `12/12`, `VP-2` `12/12`, `VP-3` `5/12` por `button.logout-btn` en topbar, `VP-4` `1/12` por `button.logout-btn` + `.apex-segmented` en `/balance-sop` y `/precision-calibracion`).
- **Remediación aplicada (Fase 3):**
  - `frontend-angular/src/app/core/layout/apex-shell.component.ts`: auto-colapso del sidebar cuando `window.innerWidth <= 1024`, `.topbar-left` con `flex: 1; min-width: 0; overflow: hidden;`, truncamiento con `text-overflow: ellipsis` en `.topbar-title` / `.topbar-sub`, `.topbar-right` con `flex-shrink: 0;` y ocultamiento progresivo de `.u-role` (`<= 960px`) y `.topbar-sub` / `.u-name` (`<= 640px`).
  - `frontend-angular/src/styles.scss`: `.apex-segmented` con `max-width: 100%` y `flex-wrap: wrap` en `<= 640px`.
- **Re-verificación final (Fase 3):** `npx ng build --configuration production` (`NG_BUILD_EXIT=0`, `11.329 s`) + barrido Playwright → **`TOTAL=48 PASS=48 FAIL=0`**.
