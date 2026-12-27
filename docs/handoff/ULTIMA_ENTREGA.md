# Informe de Entrega — Fase T7 (TerraPlan Campo Mobile: Capacitor + Offline-First + QR)

- **Rama:** `feat/terraplan-premium`
- **Commit de implementación:** `b1eeb68`
- **Fase / Alcance:** **Fase T7 — TerraPlan Campo Mobile (Capacitor Android + Cola Offline-First + QR Camas Piloto)**, exclusivo de TerraPlan manteniendo 100% variables CSS semánticas.

---

## 1. Resumen de Cambios Implementados

1. **Cola Offline-First en `/campo-suite` (`offline-campo-queue.service.ts`, `campo-suite.component.ts`):**
   - Servicio `OfflineCampoQueueService` sobre `localStorage` + listeners `online`/`offline` (`navigator.onLine`).
   - En `/campo-suite`, muestra badge de conectividad (`En línea` / `Sin red (Offline)`), badge y botón **Sincronizar (`N`)** para capturas pendientes, y auto-sincronización al recuperar conexión (`POST /api/campo/captura-movil`).
   - Si no hay red o falla por error de red (`status === 0`), la captura de *Cama Piloto* / *Corte Diario* se encola localmente sin pérdida de datos.
2. **QR por Cama Piloto (`plano-poscosecha.component.ts`, `campo-suite.component.ts`):**
   - En `/plano-poscosecha`: botón **QR** por cama y **Imprimir QR Lote** para generar e imprimir etiquetas QR con payload `terraplan://cama?b=...&n=...&l=...&c=...&v=...` usando `qrcode`.
   - En `/campo-suite`: lector QR en *Captura Móvil* mediante cámara web (`BarcodeDetector`) o entrada/pegado rápido (`Aplicar QR`), autocompletando `Bloque`, `Nave`, `Lado`, `Cama`, `Variedad` y activando `Cama Piloto`.
3. **Configuración Capacitor para APK Android (`capacitor.config.ts`, `package.json`, `angular.json`, `docs/ANDROID_APK_BUILD.md`):**
   - Instalados `@capacitor/core`, `@capacitor/cli`, `@capacitor/android` y `qrcode` (`allowedCommonJsDependencies` en `angular.json`).
   - Configurado `capacitor.config.ts` (`appId: 'com.terraplan.campo'`, `webDir: 'dist/frontend-angular/browser'`), scripts `cap:sync` y `cap:android` en `package.json`, y guía paso a paso en `docs/ANDROID_APK_BUILD.md`.

---

## 2. Archivos Modificados / Creados

- `frontend-angular/src/app/core/services/offline-campo-queue.service.ts` *(creado)*
- `frontend-angular/src/app/features/campo-suite/campo-suite.component.ts` *(modificado)*
- `frontend-angular/src/app/features/plano-poscosecha/plano-poscosecha.component.ts` *(modificado)*
- `frontend-angular/capacitor.config.ts` *(creado)*
- `frontend-angular/package.json` *(modificado)*
- `frontend-angular/package-lock.json` *(modificado)*
- `frontend-angular/angular.json` *(modificado)*
- `docs/ANDROID_APK_BUILD.md` *(creado)*

---

## 3. Resultados de Verificación

| Verificación | Comando | Resultado |
|---|---|---|
| Build Producción Angular | `npx ng build --configuration production` | **OK** (exit code `0`, **0 errores, 0 warnings**) |
| Consistencia UI | `..\proyecto-planeacion\.venv\Scripts\python.exe scripts/check_ui_consistency.py` | **OK** (`0 duplicados base ni estilos inline prohibidos`) |
| Pruebas Backend (aisladas) | `pytest tests/test_plano_poscosecha.py tests/test_campo_suite.py tests/test_whatif_per_auditoria.py -q` | **6 passed** in `4.29s` |

---

## 4. Qué debe inspeccionar / validar el Auditor

1. **Aislamiento de rama:** Fase T7 es exclusiva de TerraPlan (`feat/terraplan-premium`), manteniendo `100%` de variables CSS semánticas.
2. **Validación funcional en navegador:**
   - En `/plano-poscosecha`, pulsar **QR** en una fila o **Imprimir QR Lote** y verificar la etiqueta `terraplan://cama?...` y la vista de impresión.
   - En `/campo-suite`, pegar ese URI en el lector QR y comprobar que autocompleta `Bloque`, `Nave`, `Lado`, `Cama`, `Variedad` y selecciona `Cama Piloto`.
   - En DevTools → Network → **Offline**, registrar una captura y verificar el badge **Sincronizar (1)**; al volver a **Online**, verificar que sincroniza automáticamente.
   - Revisar `docs/ANDROID_APK_BUILD.md` y `frontend-angular/capacitor.config.ts`.
