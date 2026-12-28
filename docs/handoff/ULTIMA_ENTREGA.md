# Informe de Entrega — Separación Oficina (`/campo`) vs. App Móvil (`/movil`) y Permiso RBAC APK

- **Rama:** `feat/terraplan-premium`
- **Commit de implementación:** `467845a`
- **Alcance:** Implementación de `docs/ROADMAP_CAMPO_MOVIL_Y_MIPE.md`: módulo RBAC `"App Móvil / Captura en Campo (APK)"` y rol `"Operador Móvil (APK)"`, protección de endpoints `/api/campo/captura-movil`, ruta mobile-first `/movil` sin sidebar gerencial S&OP, redirección automática para usuarios exclusivamente móviles y separación de `/campo` (solo Oficina: `Planes Aspersión & MIPE` + `Mano de Obra (MO)`).

---

## 1. Resumen de Cambios Implementados

1. **RBAC & Permiso APK (`app/core/auth.py`, `api/main.py`):**
   - Agregado `"App Móvil / Captura en Campo (APK)"` a `ALL_SOP_MODULES` (expuesto automáticamente en `modulos_disponibles` de `/api/usuarios` para activación/desactivación desde `Usuarios & Roles`).
   - Creado rol predefinido `"Operador Móvil (APK)"` en `ROLE_PERMISSIONS` con únicamente `"App Móvil / Captura en Campo (APK)"` y siembra idempotente por nombre en `asegurar_roles_base`.
   - Middleware en `api/main.py` valida el permiso `"App Móvil / Captura en Campo (APK)"` en `/api/campo/captura-movil*` retornando `403` si el rol/usuario no lo tiene.
2. **Rutas, Guard y Shell (`app.routes.ts`, `auth.guard.ts`, `auth.service.ts`, `login.component.ts`, `apex-shell.component.ts`):**
   - Ruta dedicada `/movil` sin sidebar S&OP protegida por `authGuard` exigiendo `"App Móvil / Captura en Campo (APK)"`, más ruta `/campo` (manteniendo `/campo-suite`).
   - `AuthService.isMovilOnly` redirige automáticamente a `/movil` al iniciar sesión o intentar entrar a rutas S&OP, y oculta la navegación S&OP en `ApexShellComponent`.
3. **Separación de Superficies reutilizando `/api/campo/*`:**
   - **Oficina (`/campo` — `campo-suite.component.ts`):** conserva exclusivamente `Planes Aspersión & MIPE` (`MipeProPanelComponent`) y `Mano de Obra (MO)`.
   - **App Móvil (`/movil` — `movil-campo.component.ts`):** 4 flujos táctiles de campo: *Camas Piloto (QR + cola Offline)*, *Órdenes MIPE `PROGRAMADA` (reentrada segura + Marcar APLICADA)*, *Poscosecha (QR / Barras WF)* y *Alerta Fitosanitaria hacia Monitoreo Semanal*.

---

## 2. Archivos Modificados / Creados

- `app/core/auth.py` *(modificado)*
- `api/main.py` *(modificado)*
- `frontend-angular/src/app/core/services/auth.service.ts` *(modificado)*
- `frontend-angular/src/app/core/guards/auth.guard.ts` *(modificado)*
- `frontend-angular/src/app/features/login/login.component.ts` *(modificado)*
- `frontend-angular/src/app/core/layout/apex-shell.component.ts` *(modificado)*
- `frontend-angular/src/app/app.routes.ts` *(modificado)*
- `frontend-angular/src/app/features/campo-suite/campo-suite.component.ts` *(modificado)*
- `frontend-angular/src/app/features/movil-campo/movil-campo.component.ts` *(creado)*
- `tests/test_rbac_movil_apk.py` *(creado)*

---

## 3. Resultados de Verificación

| Verificación | Comando | Resultado |
|---|---|---|
| Build Producción Angular | `npx ng build --configuration production` | **OK** (exit code `0`, **0 errores, 0 warnings**) |
| Consistencia UI | `..\proyecto-planeacion\.venv\Scripts\python.exe scripts/check_ui_consistency.py` | **OK** (`0 duplicados base ni estilos inline prohibidos`) |
| Pruebas Backend (aisladas en `tmp_path`) | `..\proyecto-planeacion\.venv\Scripts\python.exe -m pytest tests/test_rbac_movil_apk.py tests/test_mipe_pro.py tests/test_plano_poscosecha.py -q` | **7 passed** in `8.19s` |

---

## 4. Qué debe inspeccionar / validar el Auditor

1. **RBAC APK:** Verificar en `Usuarios & Roles` el check `"App Móvil / Captura en Campo (APK)"` y el rol `"Operador Móvil (APK)"`; confirmar `403` en `/api/campo/captura-movil` sin permiso.
2. **Redirección & Shell:** Iniciar sesión con un usuario exclusivamente móvil y verificar redirección automática a `/movil` sin sidebar S&OP.
3. **Separación Oficina vs. Móvil:** Confirmar que `/campo` muestra solo `Planes Aspersión & MIPE` y `Mano de Obra (MO)`, y `/movil` los 4 flujos de campo.
4. **Portabilidad a RP:** 100% variables CSS semánticas y `check_ui_consistency.py` en `0`.
