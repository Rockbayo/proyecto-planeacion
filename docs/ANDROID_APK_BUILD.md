# Compilación de APK Android — TerraPlan Campo Mobile (Capacitor)

> Guía rápida para empaquetar **TerraPlan Campo** (`com.terraplan.campo`) como aplicación Android `.apk` desde `frontend-angular/` usando **Capacitor** y **Android Studio / Gradle**.

---

## 1. Requisitos Previos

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
