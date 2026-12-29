# Última Entrega — `[APK-CAM-01]` Vincular Servidor en RP + Lector Nativo Android QR/Barras

- **Ramas actualizadas (sin `git push`):**
  - `feat/terraplan-premium`: commit `cd7898b`
  - `deploy/regional-planning`: commit `55f1117`
- **Alcance:** Ticket `[APK-CAM-01]` de `docs/TICKETS_DESARROLLO.md` en ambas ramas.

## Archivos modificados
1. `frontend-angular/package.json` & `frontend-angular/package-lock.json`
   - Instalado `@capacitor-mlkit/barcode-scanning` (`^9.0.0`, compatible con `@capacitor/core` `^9.2.1`).
2. `frontend-angular/src/app/core/services/barcode-scanner.service.ts` (nuevo)
   - Servicio compartido `BarcodeScannerService` que detecta `Capacitor.isNativePlatform()`, solicita permiso `camera`, verifica/instala el módulo Google Barcode Scanner en Android y ejecuta `BarcodeScanner.scan({ formats })` para `QR_CODE`, `CODE_128` y `EAN_13`.
3. `frontend-angular/src/app/features/login/login.component.ts`
   - En `feat/terraplan-premium`: conectado `BarcodeScannerService` en `toggleQrCam()` con fallback web `getUserMedia` + `BarcodeDetector`.
   - En `deploy/regional-planning`: adoptado el diseño nuevo con `Vincular Servidor (QR / Móvil)` (`getApiBaseUrl`, `setApiBaseUrl`, `aplicarServidor()`, `toggleQrCam()` con `BarcodeScannerService`) y `Ingreso Operario (PIN)`, adaptado 100% a **Regional Planning** (`RpLogoComponent`, `login-bg.jpg`, cero textos visibles `TerraPlan` o `INGOR`).
4. `frontend-angular/src/app/features/movil-campo/movil-campo.component.ts`
   - Conectado `BarcodeScannerService` en `toggleCamara('qr' | 'barcode')` tanto en `Camas Piloto` (QR) como en `Poscosecha WF` (Código de Barras), manteniendo fallback web y entrada manual.
5. `.github/workflows/android-apk.yml`
   - Garantizado permiso `<uses-permission android:name="android.permission.CAMERA" />` y agregado `<meta-data android:name="com.google.mlkit.vision.DEPENDENCIES" android:value="barcode_ui" />` en `AndroidManifest.xml`.

## Verificación ejecutada (ambas ramas)
- `feat/terraplan-premium` (`cd7898b`):
  - `scripts/check_ui_consistency.py`: `UI Consistency Check OK (0 duplicados base ni estilos inline prohibidos).`
  - `npx ng build --configuration production`: 0 errores y 0 advertencias.
  - `npx cap sync android`: `Found 1 Capacitor plugin for android: @capacitor-mlkit/barcode-scanning@9.0.0`, `Sync finished in 0.159s`.
- `deploy/regional-planning` (`55f1117`):
  - `scripts/check_ui_consistency.py`: `UI Consistency Check OK (0 duplicados base ni estilos inline prohibidos).`
  - `npx ng build --configuration production`: 0 errores y 0 advertencias.
  - `npx cap sync android`: `Found 1 Capacitor plugin for android: @capacitor-mlkit/barcode-scanning@9.0.0`, `Sync finished in 0.148s`.
