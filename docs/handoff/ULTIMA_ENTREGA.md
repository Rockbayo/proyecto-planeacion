# Informe de Entrega — Ticket `PIL-SYNC-01` (Selección Estadística Neyman + Publicación a `/movil`)

- **Rama:** `feat/terraplan-premium`
- **Commit local:** `19f087d`
- **Alcance:** Parametrización de capacidad de muestreo en `OperacionGobernanzaConfig`, algoritmo Neyman Acotado + Dispersión `(Variedad, Bloque)` + Rotación 80/20 en `_generar_plano_camas_piloto`, endpoint `POST /api/m02/plano-piloto/publicar` y filtro `Asignadas (Plano Oficial)` en `/movil`.

---

## 1. Resumen de Cambios Implementados (`19f087d`)

1. **Parametrización y Migración (`app/models/config_models.py`, `app/core/database.py`):**
   - Agregados a `OperacionGobernanzaConfig` (`operacion_gobernanza_config`) con migración `ALTER TABLE` idempotente: `piloto_max_camas_activas` (`24`), `piloto_max_camas_bloque` (`8`), `piloto_pct_ocupacion_min_bloque` (`90.0%`) y `piloto_dias_separacion_bloques` (`21`).
2. **Algoritmo Estadístico Neyman Acotado (`api/routers/m01_m03_router.py`):**
   - Calcula peso por variedad $I_v = \text{Volumen}_v \times \text{WAPE}_v \times (1 + 0.15 \times \text{semanas\_sin\_piloto})$, asignando **80%** del cupo a alto impacto y **20%** rotativo a variedades con más semanas sin muestreo.
   - Puntúa bloques aptos (`>= piloto_pct_ocupacion_min_bloque` y sin cruce `< piloto_dias_separacion_bloques`) usando dispersión real `std(dias_a_inicio_corte)` por `(Variedad, Bloque)` en `ciclos_piloto` / `historico_curvas` con respaldo jerárquico.
   - Respeta estrictamente `piloto_max_camas_activas` y `piloto_max_camas_bloque`.
3. **Publicación Directa Plano Oficial → `/movil` (`app/services/piloto_service.py`, `api/routers/m01_m03_router.py`, `api/routers/campo_router.py`):**
   - `POST /api/m02/plano-piloto/publicar` (`publicar_plano_piloto_a_movil`): registra las camas oficiales en `ciclos_piloto` con `origen_captura='PLANO_OFICIAL'` sin duplicar ubicaciones ya activas.
   - `GET /api/campo/piloto/ciclos` soporta filtro `origen` y ordena primero las camas de `PLANO_OFICIAL`.
4. **Frontend (`precision-calibracion.component.ts`, `movil-campo.component.ts`, `sop-api.service.ts`):**
   - Botón **Publicar a `/movil`** en la previsualización del Plano de Camas Piloto.
   - Selector `Asignadas (Plano Oficial)` / `Todas las camas` en `/movil` (`Camas Piloto`).

---

## 2. Archivos Modificados (`19f087d`)

- `app/models/config_models.py`
- `app/core/database.py`
- `app/services/piloto_service.py`
- `api/routers/m01_m03_router.py`
- `api/routers/campo_router.py`
- `frontend-angular/src/app/core/services/sop-api.service.ts`
- `frontend-angular/src/app/features/precision-calibracion/precision-calibracion.component.ts`
- `frontend-angular/src/app/features/movil-campo/movil-campo.component.ts`
- `tests/test_pil_sync_plano_oficial.py`

---

## 3. Resultados de Verificación

| Verificación | Comando | Resultado |
|---|---|---|
| Pruebas Backend | `..\proyecto-planeacion\.venv\Scripts\python.exe -m pytest tests/test_pil_sync_plano_oficial.py tests/test_movil_pilotos_crud.py tests/test_rbac_movil_apk.py -q` | **6 passed** in `6.12s` |
| Consistencia UI | `..\proyecto-planeacion\.venv\Scripts\python.exe scripts/check_ui_consistency.py` | **OK** (`0 duplicados base ni estilos inline prohibidos`) |
| Build Producción Angular | `npx ng build --configuration production` | **OK** (exit code `0`, **0 errores, 0 warnings**, `19.654 s`) |
| Capacitor Android Sync | `npx cap add android && npx cap sync android` | **OK** (`Sync finished in 0.144s`) |

---

## 4. Qué debe inspeccionar / validar el Auditor

1. En **Precisión & Calibración → Foco de Camas Piloto**, abrir la previsualización del Plano Oficial (verificando topes `24` camas / `8` por bloque) y pulsar **Publicar a `/movil`**.
2. En `/movil` → **Camas Piloto**, confirmar que aparecen automáticamente bajo **Asignadas (Plano Oficial)** listas para Desbotone, Inicio, Cortes y Pérdidas. *(Commits locales en `feat/terraplan-premium`, sin `git push`).*
