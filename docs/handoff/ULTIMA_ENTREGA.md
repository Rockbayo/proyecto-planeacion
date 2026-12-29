# Informe de Entrega — Ticket `PIL-AUTO-01` (Automatización Semanal Plano Piloto + Login PIN)

- **Rama:** `feat/terraplan-premium`
- **Commit local:** `65b7dcb`
- **Alcance:** Ventana `-7 días` pre-cosecha/desbotone en `_generar_plano_camas_piloto`, auto-cierre de ciclos vencidos (`>= 28 días` post-inicio o erradicados), auto-publicación semanal en `/movil`, semáforo de cumplimiento en `/precision-calibracion`, acceso por PIN numérico en `/login` y etiquetas de etapa + apertura directa por QR en `/movil`.

---

## 1. Resumen de Cambios Implementados (`65b7dcb`)

1. **Ventana `-7 días` Pre-Cosecha / Desbotone (`api/routers/m01_m03_router.py`):**
   - Clasifica cada cama candidata en `PRE_COSECHA` (`fecha_corte_est - 7 días <= hoy`), `POR_DESBOTONAR` (`fecha_desbotone_est - 7 días <= hoy`) o `PROXIMA` (respaldo si faltan camas para completar el cupo).
   - Incluye `etapa`, `dias_para_corte` y el resumen `cumplimiento` en `/api/m02/plano-piloto`.
2. **Auto-Cierre y Auto-Publicación Semanal (`app/services/piloto_service.py`):**
   - `auto_cerrar_ciclos_piloto_vencidos`: cierra (`Terminado` + sync `historico_curvas`) ciclos `PLANO_OFICIAL` con `>= 28 días` desde `fecha_inicio_produccion` o cuya siembra fue cerrada/erradicada.
   - `asegurar_plano_oficial_semana_actual`: se ejecuta automáticamente al consultar `GET /api/campo/piloto/ciclos?origen=PLANO_OFICIAL&estado=Activo`, publicando el plano de la semana ISO vigente si aún no se publicó (respetando `24` camas / `8` por bloque).
   - `obtener_cumplimiento_plano_piloto`: calcula `asignadas`, `capturadas`, `con_desbotone`, `con_inicio`, `con_cortes` y `cumplimiento_pct`.
3. **Frontend (`precision-calibracion.component.ts`, `login.component.ts`, `auth.service.ts`, `movil-campo.component.ts`):**
   - `/precision-calibracion`: muestra `Capturadas: X/Y (%) · Desb · Ini · Cortes` en la tarjeta **Plano de Camas Piloto**.
   - `/login`: selector **Contraseña | Ingreso Operario (PIN)** conectado a `POST /api/campo/movil-pin` (`auth.loginPin`).
   - `/movil`: badges de etapa (`En Cosecha`, `Pre-Cosecha`, `Desbotone`, `Desarrollo`) y apertura directa de cama al escanear QR (`terraplan://cama?...` o `BLOQUE|CAMA`).

---

## 2. Archivos Modificados (`65b7dcb`)

- `app/services/piloto_service.py`
- `api/routers/m01_m03_router.py`
- `frontend-angular/src/app/core/services/auth.service.ts`
- `frontend-angular/src/app/features/login/login.component.ts`
- `frontend-angular/src/app/features/precision-calibracion/precision-calibracion.component.ts`
- `frontend-angular/src/app/features/movil-campo/movil-campo.component.ts`
- `tests/test_pil_sync_plano_oficial.py`

---

## 3. Resultados de Verificación

| Verificación | Comando | Resultado |
|---|---|---|
| Pruebas Backend | `..\proyecto-planeacion\.venv\Scripts\python.exe -m pytest tests/test_pil_sync_plano_oficial.py tests/test_movil_pilotos_crud.py tests/test_rbac_movil_apk.py -q` | **7 passed** in `6.20s` |
| Consistencia UI | `..\proyecto-planeacion\.venv\Scripts\python.exe scripts/check_ui_consistency.py` | **OK** (`0 duplicados base ni estilos inline prohibidos`) |
| Build Producción Angular | `npx ng build --configuration production` | **OK** (exit code `0`, **0 errores, 0 warnings**, `17.312 s`) |
| Capacitor Android Sync | `npx cap add android && npx cap sync android` | **OK** (`Sync finished in 0.137s`) |

---

## 4. Qué debe inspeccionar / validar el Auditor

1. En `/login`, verificar el tab **Ingreso Operario (PIN)** con usuario y PIN numérico.
2. En `/precision-calibracion` → **Foco de Camas Piloto**, verificar el semáforo `Capturadas: X / Y` en la tarjeta **Plano de Camas Piloto**.
3. En `/movil` → **Camas Piloto**, verificar la auto-publicación semanal, badges de etapa y apertura directa por QR `BLOQUE|CAMA`. *(Commits locales en `feat/terraplan-premium`, sin `git push`).*
