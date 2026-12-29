# Informe de Entrega — Tickets `INT-SHELL-01`, `USR-UI-01`, `USR-RBAC-01`, `ONB-UX-01` y `PILOTO-UNIF-01`

- **Rama:** `feat/terraplan-premium`
- **Commit de implementación:** `0ca7b98`
- **Alcance:** Resolución integral de los 5 tickets abiertos de `docs/TICKETS_DESARROLLO.md`.

---

## 1. Resumen de Cambios Implementados

1. **`[INT-SHELL-01]` Margen inferior uniforme (`12px`) en Inteligencia & Maestros:**
   - `precision-calibracion.component.ts` (Tab 3 `Auditoría PER 4 / PER 1`): añadidas `.per-card` y `.per-tbl-wrap` con `flex: 1 1 0%; min-height: 0;`.
   - `onboarding-wizard.component.ts` (Paso 1 `Identidad & Clima`): `.onb-wrap` y `.onb-body` con `flex: 1 1 0%; min-height: 0;` y `.onb-actions { margin-top: auto; }` (respetando presupuesto SCSS `≤ 5.00 kB`).
   - `curvas.component.ts` (Tab 1 `Análisis por Flor y Periodo`): `.curvas-flex > .apex-grid-2 { flex: 1 1 0%; min-height: 0; align-items: stretch; }` y `.auto-card { display: flex; flex-direction: column; min-height: 0; }`.
2. **`[USR-UI-01]` Ícono SVG `"activity"` en `/usuarios`:**
   - `kpi-card.component.ts`: agregado `@case ('activity')` con ícono SVG válido en reemplazo del texto literal `"activity"`.
3. **`[USR-RBAC-01]` Sincronización de módulos y nombres en matriz RBAC:**
   - `app/core/auth.py`, `apex-shell.component.ts`, `app.routes.ts` y `usuarios.component.ts`: unificados los 18 módulos web (+ 4 submódulos móviles) con nombres exactos del menú (`Vista Regional`, `Simulador de Escenarios`, `Siembras & Poscosecha`, `Aspersión & MIPE`, `Mano de Obra (MO)`, `Alta de Nueva Finca`, `Precisión & Calibración`, `Pedidos de Material`, `Plan Maestro & Mezclas`, `Parámetros de Finca`).
4. **`[ONB-UX-01]` Botones en español y precarga DIVIPOLA en `/onboarding`:**
   - Paso 3: `<input type="file" hidden>` + botón `↑ Seleccionar Excel (.xlsx)` en español.
   - Paso 1: `precargarDivipolaSede()` resuelve Departamento y Municipio DIVIPOLA desde `municipio_ciudad` o coordenadas (`latitud`, `longitud`).
5. **`[PILOTO-UNIF-01]` Unificación de Camas Piloto en `Siembras & Poscosecha`:**
   - `plano-poscosecha.component.ts`: nueva pestaña `Camas Piloto (Sorteo WAPE)` con filtro por bloque, checkboxes `Vigilancia`/`Estables`, `Re-sortear` (`seedOffset`) e `Imprimir QR Piloto`.
   - `precision-calibracion.component.ts`: Tab 2 (`Foco de Camas Piloto (WAPE)`) deja exclusivamente la tabla analítica `Foco de Camas Piloto por Variedad` ocupando el ancho completo (`1fr`).

---

## 2. Archivos Modificados

- `app/core/auth.py`
- `frontend-angular/src/app/app.routes.ts`
- `frontend-angular/src/app/core/layout/apex-shell.component.ts`
- `frontend-angular/src/app/shared/kpi-card/kpi-card.component.ts`
- `frontend-angular/src/app/features/usuarios/usuarios.component.ts`
- `frontend-angular/src/app/features/onboarding/onboarding-wizard.component.ts`
- `frontend-angular/src/app/features/curvas/curvas.component.ts`
- `frontend-angular/src/app/features/precision-calibracion/precision-calibracion.component.ts`
- `frontend-angular/src/app/features/plano-poscosecha/plano-poscosecha.component.ts`

---

## 3. Resultados de Verificación

| Verificación | Comando | Resultado |
|---|---|---|
| Build Producción Angular | `npx ng build --configuration production` | **OK** (exit code `0`, **0 errores, 0 warnings**) |
| Consistencia UI | `..\proyecto-planeacion\.venv\Scripts\python.exe scripts/check_ui_consistency.py` | **OK** (`0 duplicados base ni estilos inline prohibidos`) |
| Pruebas RBAC | `..\proyecto-planeacion\.venv\Scripts\python.exe -m pytest tests/test_rbac_movil_apk.py -q` | **4 passed** in `11.56s` |

---

## 4. Qué debe inspeccionar / validar el Auditor

1. `INT-SHELL-01`: `gapPx === 12px` en `/precision-calibracion` Tab 3, `/onboarding` Paso 1 y `/curvas` Tab 1.
2. `USR-UI-01` & `USR-RBAC-01`: ícono SVG en `Eventos de Auditoría` y matriz RBAC completa sincronizada con `NAV_DOMAINS`.
3. `ONB-UX-01`: botones en español en Paso 3 y precarga de Departamento/Municipio en Paso 1 (`CH`).
4. `PILOTO-UNIF-01`: sorteo WAPE + QR unificados en `Siembras & Poscosecha`, y vista analítica limpia a ancho completo en `Precisión & Calibración`.
