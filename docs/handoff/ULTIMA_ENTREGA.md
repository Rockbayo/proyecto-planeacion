# Última Entrega — `[APK-OFFLINE-03]`

## Alcance Implementado
- **Ticket:** `[APK-OFFLINE-03]` — Reflejo visual optimista inmediato en pantalla y caché offline para capturas de Pérdidas, Desbotone, Cortes, Cerrar y Crear, con badge `Pendiente` hasta sincronizar.
- **Ramas actualizadas y subidas a `origin`:**
  - `staging/terraplan` (`feat/terraplan-premium`): commit `f6ccbd1`
  - `deploy/regional-planning`: commit `8243a9d`

## Archivos Modificados
1. `frontend-angular/src/app/core/services/offline-campo-queue.service.ts`:
   - `readCatalogCache()` ahora conserva y retorna `pilotoCiclos`, `causales` y `productos` guardados en `localStorage` para que los cambios optimistas sigan visibles al volver a abrir `/movil` sin red.
   - `syncAll()` procesa la cola en orden cronológico (FIFO) y mapea `local_ciclo_id -> realId` cuando se crea una cama offline y luego recibe ediciones/cortes/pérdidas antes de sincronizar.
2. `frontend-angular/src/app/features/movil-campo/movil-campo.component.ts`:
   - Agregado `applyOptimisticMutation(kind, payload)` que actualiza inmediatamente `ciclosPiloto()`, `cicloActivo()` y `saveCatalogCache({ pilotoCiclos })` en modo offline o ante fallo de red para:
     - **Pérdidas (`piloto_perdida`)**: suma/agrega causal con `pendingSync: true`, recalcula `total_perdido`, muestra pill `Pendiente` junto a la fila y reinicia `perdidaForm.cantidad = 0` para evitar duplicados por doble toque.
     - **Desbotone / Editar (`piloto_ciclo_editar`)**: actualiza `fecha_desbotone`, `observaciones` y demás campos, desbloqueando al instante **`Cortes`** y **`Cerrar`** en la tarjeta.
     - **Cortes (`piloto_corte`)**: agrega el corte (`C1..C15`) con `pendingSync: true`, actualiza `ultimo_corte`, `total_cortado` y `fecha_inicio_produccion` (si es C1), y avanza `corteNumero` para evitar repetir el mismo corte offline.
     - **Cerrar (`piloto_ciclo_finalizar`)**: marca la tarjeta como `Terminado` + badge `Pendiente`.
     - **Crear (`piloto_ciclo_crear`)**: inserta la nueva cama en `ciclosPiloto()` con badge `Pendiente`.
   - Agregado `effect()` sobre `offlineQueue.lastSyncedAt()` y recarga en `sincronizarPendientes()` para reemplazar las marcas `Pendiente` con datos confirmados del servidor apenas finalice la sincronización.

## Resultados de Verificación
- **En `staging/terraplan` (`f6ccbd1`):**
  - `scripts/check_ui_consistency.py`: `UI Consistency Check OK (0 duplicados base ni estilos inline prohibidos).`
  - `npx ng build --configuration production`: 0 errores, 0 warnings
  - `npx cap sync android`: `Sync finished in 0.161s` (`@capacitor-mlkit/barcode-scanning@9.0.0`)
- **En `deploy/regional-planning` (`8243a9d`):**
  - `scripts/check_ui_consistency.py`: `UI Consistency Check OK (0 duplicados base ni estilos inline prohibidos).`
  - `npx ng build --configuration production`: 0 errores, 0 warnings
  - `npx cap sync android`: `Sync finished in 0.134s` (`@capacitor-mlkit/barcode-scanning@9.0.0`)
