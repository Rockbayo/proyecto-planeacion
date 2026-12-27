# Informe de Entrega — Fase T6 (Plano de Siembras Vivo & Poscosecha S&OP)

- **Rama:** `feat/terraplan-premium`
- **Commit de implementación:** `e04decd`
- **Fase / Alcance:** **Fase T6 — Plano de Siembras Vivo (CRUD cama a cama) & Poscosecha Operativa (Exportable vs. Nacional + Productividad/m²)**, exclusivo de TerraPlan manteniendo 100% variables CSS semánticas.

---

## 1. Resumen de Cambios Implementados

1. **Plano de Siembras Vivo (`app/services/plano_poscosecha_service.py`, `api/routers/campo_router.py`):**
   - `GET /api/campo/plano-vivo`: consulta siembras por sede con filtros de `bloque`, `q` (cama/variedad) y `solo_activas`, uniendo `siembras` + `ubicaciones` + `variedades` + tabla auxiliar idempotente `siembra_manejo_cama` (`pinch`, `noches_luz`, `observaciones`).
   - `POST /api/campo/plano-vivo`: crea una nueva siembra cama a cama (`Bloque / Nave / Lado / Cama`) directamente en `siembras` e invalida cachés (`invalidate_all_sop_caches()`), sin resubir todo el Excel.
   - `PATCH /api/campo/plano-vivo/{siembra_id}`: edita `pinch`, `noches_luz`, `plantas_sembradas`, `plantas_muertas`, `variedad`, `fecha_siembra`, `area_m2` y `observaciones`.
   - `POST /api/campo/plano-vivo/{siembra_id}/cerrar`: erradica / cierra una siembra (`estado = TERMINADO`) y registra en auditoría.
2. **Poscosecha Operativa (`app/services/plano_poscosecha_service.py`, `api/routers/campo_router.py`):**
   - Tabla idempotente `poscosecha_clasificacion_diaria` por sede.
   - `GET /api/campo/poscosecha`: lista clasificación diaria (`tallos_recepcion`, `tallos_exportables`, `tallos_nacional`, `% nacional`) y calcula **Productividad Exportable (`tallos exportables / m² / año`)** sobre `SedeConfig.area_productiva_actual_m2`.
   - `POST /api/campo/poscosecha`: registra clasificación diaria (calculando `tallos_nacional` y `% nacional` automáticamente si no se especifica).
   - `GET /api/campo/poscosecha/export`: exporta a `.xlsx` (`Poscosecha_Diaria` + `Productividad_KPIs`).
3. **Frontend & Navegación (`plano-poscosecha.component.ts`, `sop-api.service.ts`, `app.routes.ts`, `apex-shell.component.ts`):**
   - Componente standalone `PlanoPoscosechaComponent` con 100% variables CSS semánticas (`--bg-surface`, `--bg-subtle`, `--border-subtle`, `--text-primary`, `--tp-brand-primary`, `.apex-card`, `.apex-btn`).
   - Ruta `/plano-poscosecha` registrada bajo `Operación & Campo` (+ `Ctrl+K`).

---

## 2. Archivos Modificados / Creados

- `app/services/plano_poscosecha_service.py` *(creado)*
- `api/routers/campo_router.py` *(modificado)*
- `frontend-angular/src/app/core/services/sop-api.service.ts` *(modificado)*
- `frontend-angular/src/app/features/plano-poscosecha/plano-poscosecha.component.ts` *(creado)*
- `frontend-angular/src/app/app.routes.ts` *(modificado)*
- `frontend-angular/src/app/core/layout/apex-shell.component.ts` *(modificado)*
- `tests/test_plano_poscosecha.py` *(creado)*

---

## 3. Resultados de Verificación

| Verificación | Comando | Resultado |
|---|---|---|
| Build Producción Angular | `npx ng build --configuration production` | **OK** (exit code `0`, **0 errores, 0 warnings**) |
| Consistencia UI | `..\proyecto-planeacion\.venv\Scripts\python.exe scripts/check_ui_consistency.py` | **OK** (`0 duplicados base ni estilos inline prohibidos`) |
| Pruebas Backend (aisladas sin `PLANEACION_DB_PATH`) | `pytest tests/test_plano_poscosecha.py -q` (SQLite temporal en `tmp_path` + `app.dependency_overrides[get_db]`) | **2 passed** in `3.73s` |

---

## 4. Qué debe inspeccionar / validar el Auditor

1. **Aislamiento de rama:** Fase T6 es exclusiva de TerraPlan (`feat/terraplan-premium`), manteniendo `100%` de variables CSS semánticas.
2. **Validación funcional en navegador:**
   - Abrir `/plano-poscosecha` desde `Operación & Campo` o `Ctrl+K`.
   - Probar en **Plano de Siembras Vivo**: crear siembra en una cama, editar `pinch` / `noches_luz` / `plantas` y erradicar/cerrar una siembra activa.
   - Probar en **Poscosecha Operativa**: registrar clasificación diaria, verificar el cálculo de `% nacional` y `Productividad Exportable (t/m²/año)`, y descargar `.xlsx`.
