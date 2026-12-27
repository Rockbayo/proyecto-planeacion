# Informe de Entrega — Fase T2 (Onboarding Wizard & Plantillas Oficiales)

- **Rama:** `feat/terraplan-premium`
- **Commit de implementación:** `d58a5ff`
- **Fase / Alcance:** **Fase T2 — Onboarding Wizard & Plantillas Oficiales Propias** (según `docs/BLUEPRINT_TERRAPLAN_PREMIUM.md`), manteniendo intactas las ramas `main` y `deploy/regional-planning`.

---

## 1. Resumen de Cambios Implementados

1. **Generador de Plantillas Oficiales & Carga de Estructura (`app/services/plantillas_service.py`, `api/routers/admin_router.py`, `api/main.py`):**
   - `GET /api/plantillas/{tipo}/download`: genera y descarga `.xlsx` limpios con hoja de datos + hoja `Instrucciones` para los 4 tipos: `bloques_camas`, `variedades`, `siembra_actual` (`Export`) y `presupuesto`.
   - `POST /api/parametrizacion/estructura/upload`: importa una plantilla Excel de bloques, naves, lados, camas y áreas (`Area_m2`) hacia `maestro_camas_fisicas`, `capacidad_bloques` y totales en `SedeConfig` de la sede activa (`X-Sede-Id`). Habilitado en `api/main.py` para roles `Planeador` y `Administrador`.
   - `GET /api/onboarding/salud`: retorna el diagnóstico de preparación de la sede activa (identidad/clima Open-Meteo, cultivos activos, bloques/camas, variedades, siembras, presupuesto y temporadas).
2. **Asistente de Onboarding en 4 Pasos (`frontend-angular/src/app/features/onboarding/onboarding-wizard.component.ts`):**
   - **Paso 1 — Identidad & Clima Satelital:** creación de nueva sede (Super Admin) o edición de la finca activa con selector geográfico DIVIPOLA y coordenadas automáticas para Open-Meteo.
   - **Paso 2 — Cultivos, Ciclos & Temporadas:** listado y alta/actualización de especies (`tipo_ciclo`, `unidad_produccion`, `dias_preparacion_cama`, `dias_ciclo`, `semanas_enraizamiento`) y creación de temporadas.
   - **Paso 3 — Estructura & Datos (Plantillas Oficiales):** descarga de las 4 plantillas `.xlsx`, previsualización previa en pantalla vía `POST /api/ingestas/preview` (hojas, filas y columnas) y confirmación de carga.
   - **Paso 4 — Primer Balance S&OP:** semáforo de salud de datos (`/api/onboarding/salud`) y acceso directo al *Resumen Ejecutivo* (`/dashboard-sop`).
3. **Integración de Navegación & API (`sop-api.service.ts`, `app.routes.ts`, `apex-shell.component.ts`, `parametrizacion.component.ts`):**
   - Ruta `/onboarding` registrada bajo permiso `Parametrización y Gobernanza`, enlace en `Inteligencia & Maestros` + `Ctrl+K` Command Palette y botón **"Asistente 4 Pasos"** en `Parametrización`.

---

## 2. Archivos Modificados / Creados

- `app/services/plantillas_service.py` *(creado)*
- `api/routers/admin_router.py` *(modificado)*
- `api/main.py` *(modificado)*
- `frontend-angular/src/app/core/services/sop-api.service.ts` *(modificado)*
- `frontend-angular/src/app/features/onboarding/onboarding-wizard.component.ts` *(creado)*
- `frontend-angular/src/app/app.routes.ts` *(modificado)*
- `frontend-angular/src/app/core/layout/apex-shell.component.ts` *(modificado)*
- `frontend-angular/src/app/features/parametrizacion/parametrizacion.component.ts` *(modificado)*
- `tests/test_onboarding_plantillas.py` *(creado)*

---

## 3. Resultados de Verificación

| Verificación | Comando | Resultado |
|---|---|---|
| Build Producción Angular | `npx ng build --configuration production` | **OK** (exit code `0`; `onboarding-wizard-component` compilado sin warnings; persisten únicamente los 2 warnings previos de Fase T1 en `apex-shell` y `login`) |
| Consistencia UI | `..\proyecto-planeacion\.venv\Scripts\python.exe scripts/check_ui_consistency.py` | **OK** (`0 duplicados base ni estilos inline prohibidos`) |
| Pruebas Backend (aisladas en `tmp/`) | `pytest tests/test_onboarding_plantillas.py tests/test_racama_v2_contracts.py tests/test_parametrizacion.py -q` | **8 passed** in `5.41s` |

---

## 4. Qué debe inspeccionar / validar el Auditor

1. **Portabilidad hacia RP (`cherry-pick` selectivo):**
   - **Portables a RP (si se desea):** `app/services/plantillas_service.py`, los 3 endpoints en `api/routers/admin_router.py`, el permiso en `api/main.py`, `sop-api.service.ts` y `onboarding-wizard.component.ts` (construido 100% con variables CSS semánticas `--bg-surface`, `--bg-subtle`, `--tp-brand-primary`, `.apex-card`, `.apex-btn`).
   - **Exclusivo de TerraPlan (NO portar):** los cambios en `apex-shell.component.ts` heredados de Fase T1.
2. **Validación funcional en navegador:**
   - Abrir `/onboarding` desde `Parametrización → Asistente 4 Pasos` o `Ctrl+K → Asistente de Finca`.
   - Probar descarga de las 4 plantillas `.xlsx`, seleccionar un Excel para verificar el preview de columnas/filas y confirmar carga de `bloques_camas` sobre una finca de prueba.
   - Verificar que el Paso 4 refleje los conteos actualizados y navegue correctamente a `/dashboard-sop`.
