# REPORTE LOTE A — PARIDAD UI Y REDONDEOS (`W-01`, `W-02`)

- **Fecha:** 2026-12-23
- **Rama activa:** `fix/sop-waivers-mayores-2026-12` (base `46686fe`)
- **Respaldo intacto:** `backups/planeacion_pre_audit_20261223.db` (`SHA256: 44EB28CA2FE66F5656AD113AEF74BA7D8C715B32794961EE0FFD4E1118010289`)
- **Restricciones cumplidas:** Sin cambios en `data/seeds/`, `backups/` ni código fuera del alcance de `W-01` / `W-02`.

---

## 1. `git diff --stat` y detalle exacto de cambios

```text
 data/planeacion.db                                 | Bin 22155264 -> 22155264 bytes
 frontend-angular/src/app/core/utils/formatters.ts  |   8 ++++----
 .../dashboard-sop/dashboard-sop.component.ts       |  22 +++++++++++++++++++--
 3 files changed, 24 insertions(+), 6 deletions(-)
```

| Waiver | Archivo:Líneas | Cambio aplicado |
| :--- | :--- | :--- |
| **W-01** (`O4-01` / `F-05`) | `frontend-angular/src/app/core/utils/formatters.ts:L32-L47` | Se reemplazó `roundHalf(n)` (`Math.round(n * 2) / 2`) por `roundDec1(n)` (`Math.round(n * 10) / 10`, normalizando `-0` a `0`) en `fmtPct` y `fmtDec1`, manteniendo `DEC1_FMT` (`es-CO`) y sin alterar `fmtInt`. Se verificó que no existían otros *callers* de `roundHalf` en `frontend-angular/src/`. |
| **W-02** (`O4-02` / `O3-04` UI) | `frontend-angular/src/app/features/dashboard-sop/dashboard-sop.component.ts:L83-L90, L508-L523` | Se agregaron `ocupacionPctComercial(occ)` (calcula `(camas_comerciales_ocupadas / capacidad_camas) * 100` con fallback a `occ.ocupacion_pct`) y `ocupacionSub(kpis)` (desglosa `· INV N` cuando `camas_fisicas_ocupadas > camas_comerciales_ocupadas`), alineando `[value]`, `[delta]` y `[subtitle]` de la tarjeta KPI con `capacidad-ocupacion.component.ts:L41-L44`. |

---

## 2. Casos de prueba de redondeo verificados

Ejecución directa con Node (`Intl.NumberFormat('es-CO', ...)` + `roundDec1`):
- `fmtPct(94.3)` -> **`94,3%`** (antes `94,5%`)
- `fmtDec1(265.2)` -> **`265,2`** (antes `265,0`)
- `fmtDec1(-0.04)` -> **`0,0`** (sin `-0,0`)
- `fmtPct(100)` -> **`100,0%`**
- `fmtInt(94.6)` -> **`95`** (sin cambios en enteros)

---

## 3. Consistencia M01 vs. M04 (`ocupacion_pct` vs. cociente comercial)

- **M01 (`dashboard-sop.component.ts:L84-L86`):**
  - `[value]` usa `fmtPct(ocupacionPctComercial(d.kpis.ocupacion_camas))` -> `camas_comerciales_ocupadas / capacidad_camas`.
  - `[delta]` usa `camas_comerciales_ocupadas / capacidad_camas`.
  - `[subtitle]` desglosa `· INV <n>` si `camas_fisicas_ocupadas - camas_comerciales_ocupadas > 0`.
- **M04 (`capacidad-ocupacion.component.ts:L41-L44`):**
  - `[value]` muestra `camas_comerciales_ocupadas / capacidad_camas`, `[delta]` muestra `fmtPct(ocupacion_pct)` comercial y `[subtitle]` desglosa `INV` aparte.
- Ambos módulos quedan alineados sobre la misma base comercial en UI y backend (`O3-04` + `W-02`).

---

## 4. Resultado de build y veredicto

- **Comando:** `npx ng build --configuration production` (en `frontend-angular/`)
- **Salida:** `NG_BUILD_EXIT=0` (`13.279 s`, bundle inicial `377.41 kB` < `500 kB`)
- **Artefacto principal (`Test-Path "frontend-angular\dist\frontend-angular\browser\index.html"`):** `True`
- **Veredicto Lote A:** **`PASS`**
