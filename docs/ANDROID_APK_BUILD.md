# Compilación de APK Android — TerraPlan Campo Mobile (Capacitor)

> **REGLA OFICIAL:** Los `.apk` de **TerraPlan Campo** (`com.terraplan.campo`) **siempre** deben generarse desde **Git (GitHub Actions)** mediante `.github/workflows/android-apk.yml` (`gh workflow run android-apk.yml --ref staging/terraplan`), y nunca como entregables compilados manualmente en local. Esto garantiza trazabilidad por commit, generación automática de íconos (`scripts/generate_android_icons.py`) y permisos (`CAMERA`), y descarga reproducible del artefacto `terraplan-campo-debug-apk`.

---

## 0. Generación Oficial desde Git (GitHub Actions — Flujo Estándar)

> **Checklist obligatorio en cada entrega de APK:** no saltarse ningún paso.

1. Verificar build y consistencia antes de subir:
   ```powershell
   python scripts/check_ui_consistency.py
   cd frontend-angular && npx ng build --configuration production
   ```
2. Confirmar y subir los cambios a la rama (`git push origin staging/terraplan`).
3. Disparar el workflow en GitHub Actions:
   ```powershell
   gh workflow run android-apk.yml --ref staging/terraplan
   gh run list --workflow=android-apk.yml --limit 1
   gh run watch <RUN_ID> --exit-status
   ```
4. Descargar el artefacto `terraplan-campo-debug-apk` (`app-debug.apk`) directo a la carpeta oficial `C:\Users\ingor\TerraPlan\apk`:
   ```powershell
   gh run download <RUN_ID> -n terraplan-campo-debug-apk -D "C:\Users\ingor\TerraPlan\apk"
   ```
5. **Seguridad y conexión de la APK:**
   - En plataforma nativa Capacitor (`isNativeApk`), **cualquier usuario (incluyendo Super Admin)** queda restringido exclusivamente a `/movil`.
   - Para vincular el servidor sin escribir IP/puerto, en la web abre **Menú Usuario → QR Conexión APK Móvil** y escanéalo desde **Vincular Servidor (QR / Móvil)** en el login de la APK.

---

## 1. Requisitos Previos (Solo para debug local de Android Studio)

- **Node.js >= 20** y **npm** (instalados en el entorno).
- **Android Studio** (con **Android SDK 34+** y **Platform Tools**).
- **Java JDK 17** (incluido con Android Studio).

---

## 2. Inicializar Plataforma Android (Primera vez)

Desde `frontend-angular/`:

```bash
npm ci
npx ng build --configuration production
npx cap add android
```

*(Si la carpeta `frontend-angular/android/` ya fue generada, omitir `npx cap add android`).*

---

## 3. Sincronizar Cambios Web → Android

Cada vez que cambie el código Angular, ejecuta:

```bash
cd frontend-angular
npm run cap:sync
```

Esto compila `dist/frontend-angular/browser` en modo producción y sincroniza los assets y plugins nativos hacia `frontend-angular/android/`.

---

## 4. Generar el `.apk` (Android Studio o Gradle CLI)

### Opción A — Android Studio (GUI)
```bash
cd frontend-angular
npm run cap:android
```
En Android Studio: **Build → Build Bundle(s) / APK(s) → Build APK(s)**.
El archivo se genera en: `frontend-angular/android/app/build/outputs/apk/debug/app-debug.apk`.

### Opción B — Gradle CLI (Sin abrir IDE)
```bash
cd frontend-angular/android
./gradlew assembleDebug
```
*(Para versión firmada de producción usar `./gradlew assembleRelease` con keystore configurado en `android/app/build.gradle`).*

---

## 5. Notas de Campo & Offline-First

- **Cola Offline (`/campo-suite`):** Cuando el dispositivo pierde señal Wi-Fi/datos en invernadero, las capturas de *Cama Piloto* y *Corte Diario* se almacenan localmente en `localStorage` y se sincronizan automáticamente al recuperar red (`POST /api/campo/captura-movil`).
- **Etiquetas QR:** Generadas desde `/plano-poscosecha` con formato `terraplan://cama?b=<bloque>&n=<nave>&l=<lado>&c=<cama>&v=<variedad>`.
- **Permiso de Cámara:** Si compilas el APK, asegúrate de que `android/app/src/main/AndroidManifest.xml` incluya `<uses-permission android:name="android.permission.CAMERA" />` para el lector QR en cámara.
