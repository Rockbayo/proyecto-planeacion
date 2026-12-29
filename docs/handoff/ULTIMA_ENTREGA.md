# Última Entrega — `[MOV-UX-05]` Botones de Acción con Íconos SVG en `/movil`

- **Rama:** `feat/terraplan-premium` (commit de implementación: `b1a441c`)
- **Alcance:** Ticket `[MOV-UX-05]` de `docs/TICKETS_DESARROLLO.md` (sin push a remoto; pendiente de auditoría).

## Archivos modificados
1. `frontend-angular/src/app/features/movil-campo/movil-campo.component.ts`
   - Reemplazados los 5 botones de texto de cada tarjeta en `Camas Piloto` (`Cortes`, `Pérdidas`, `Editar`, `Finalizar`, `Eliminar`) por botones táctiles `.mv-ico-btn` (`38×38px`) con íconos SVG `17×17`:
     - **Cortes** (`apex-btn primary`): tijeras (`title="Cortes"`, `aria-label="Cortes"`).
     - **Pérdidas**: triángulo de alerta (`title="Pérdidas"`, `aria-label="Pérdidas"`).
     - **Editar**: lápiz (`title="Editar ciclo"`, `aria-label="Editar ciclo"`).
     - **Finalizar** (`@if (c.estado === 'Activo')`): check circular (`title="Finalizar ciclo"`, `aria-label="Finalizar ciclo"`).
     - **Eliminar** (`mv-btn-danger`): papelera (`title="Eliminar ciclo"`, `aria-label="Eliminar ciclo"`).
   - Compactación de reglas `border: 1px solid var(--border-subtle)` compartidas para mantener el presupuesto CSS bajo `5.00 kB`.

## Verificación ejecutada
1. **Consistencia UI:**
   - Comando: `..\proyecto-planeacion\.venv\Scripts\python.exe scripts/check_ui_consistency.py`
   - Resultado: `UI Consistency Check OK (0 duplicados base ni estilos inline prohibidos).`
2. **Build Angular Producción:**
   - Comando: `npx ng build --configuration production`
   - Resultado: 0 errores y 0 advertencias (`Application bundle generation complete.`).
3. **Capacitor Android Sync:**
   - Comando: `npx cap add android` + `npx cap sync android` (limpiando `frontend-angular/android/` al finalizar).
   - Resultado: `Sync finished in 0.238s` sin errores.

## Qué debe validar el Auditor
1. En `/movil` -> `Camas Piloto`: verificar que cada tarjeta muestra los 5 botones de ícono SVG (`38×38px`, Cortes primario verde y Eliminar rojo) alineados sin desbordar ni ocupar demasiado ancho en móvil/escritorio, con tooltips `title` y `aria-label` descriptivos.
