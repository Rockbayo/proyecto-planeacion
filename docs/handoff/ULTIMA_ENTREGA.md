# Última Entrega — `[APK-NATIVE-01]` & `[APK-OFFLINE-02]` (Listo para Auditoría)

- **Ramas actualizadas y subidas a `origin`:**
  - `feat/terraplan-premium` (para integración a `staging/terraplan`): `05b4519` (`[APK-NATIVE-01]`) + `67b4415` (`[APK-OFFLINE-02]`)
  - `deploy/regional-planning`: `bd0a719` (`[APK-NATIVE-01]`) + `1f10376` (`[APK-OFFLINE-02]`)
- **Alcance:** Tickets `[APK-NATIVE-01]` y `[APK-OFFLINE-02]` de `docs/TICKETS_DESARROLLO.md` en ambas ramas, respetando la identidad de cada marca.

## Resumen de cambios
1. **`[APK-NATIVE-01]` Rediseño Nativo APK + Login Único + Modal QR Reactivo:**
   - `movil-campo.component.ts` & `styles.scss`: cabecera única edge-to-edge (`env(safe-area-inset-top)`), carrusel horizontal 5×5 (`scroll-snap-type: x mandatory`) con dots táctiles (`.mv-dots`), tarjetas limpias sin scroll vertical anidado, 1 fila de 4 botones agro (`>= 42px`) y footer institucional (`Powered by INGOR` en TerraPlan vs `Regional Planning · Ejecución de Campo` en RP).
   - `login.component.ts`: formulario único estándar (`Usuario` + `Contraseña`).
   - `apex-shell.component.ts`: `qrApkUrl` convertido a `signal('')` con precarga inmediata de `window.location.origin` en `abrirQrApk()`.
2. **`[APK-OFFLINE-02]` Conectividad Real al Servidor + Fallback Offline Automático + Sesión Persistente:**
   - `offline-campo-queue.service.ts`: sonda real `checkServerReachable()` (`GET /api/health`, timeout `2500 ms`) cada `15 s` en `/movil`, en `visibilitychange`, eventos `online`/`offline`, y método `markOffline()`. Al caer el servidor LAN (ej. WiFi apagado con datos 4G/5G), `online.set(false)` bloquea `Salir` con candado automáticamente.
   - `movil-campo.component.ts`: fallback offline automático (`isNetworkFailure(err)` para `status === 0`, `502..504`, `TimeoutError`) en `guardarDesbotone`, `guardarCicloPiloto`, `ejecutarConfirmacionCiclo` (`finalizar`), `guardarCorteCiclo`, `guardarPerdidaCiclo`, `marcarAplicada`, `guardarPoscosecha` y `guardarAlerta`.
   - `api/routers/auth_router.py`, `auth.service.ts` & `login.component.ts`: checkbox `"Recordar usuario y mantener sesión"` (`remember_me`), TTL largo en JWT (`canal: "apk"` -> `30` días; web con `remember_me` -> `7` días), y atributos `id`, `name`, `autocomplete="username"` / `"current-password"` para Autofill nativo.

## Verificación ejecutada (ambas ramas)
- `pytest tests/test_movil_pilotos_crud.py tests/test_rbac_movil_apk.py -q`: `7 passed` (aislado en `tmp_path`).
- `scripts/check_ui_consistency.py`: `UI Consistency Check OK (0 duplicados base ni estilos inline prohibidos).`
- `npx ng build --configuration production`: **0 errores y 0 advertencias**.
- `npx cap sync android`: `Found 1 Capacitor plugin for android: @capacitor-mlkit/barcode-scanning@9.0.0`, `Sync finished` sin errores.
