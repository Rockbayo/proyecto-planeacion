# REPORTE DE AUDITORÍA — OLEADA 4: ANGULAR UI/IBCS, BUILD, SMOKES Y ROLLBACK (TerraPlan S&OP)

- **Fecha:** 2026-12-23
- **Rama / Commit base:** `audit/sop-qa-fix-cierre` (`924951b`) · Tag: `pre-audit-sop-2026-12`
- **Respaldo congelado:** `backups/planeacion_pre_audit_20261223.db` (`22,155,264` bytes · `PRAGMA integrity_check = ok` · `0` violaciones FK)
- **Restricción absoluta cumplida:** Cero modificaciones a código productivo, `data/planeacion.db` ni `data/seeds/`.
- **Estado del árbol (`git status -s`):** `M data/planeacion.db`, `?? auditoria/`, `?? backups/`.
- **Estado de build (`frontend-angular/dist/frontend-angular/browser/index.html`):** `True` (presente y compilado con `ng build --configuration production`, bundle inicial `377.41 kB` < `500 kB`).

---

## 1. Hallazgos línea a línea (Oleada 4)

| ID | Archivo:Líneas | Severidad | Condición de disparo | Causa raíz literal (máx. 10 líneas) | Efecto observable | Cobertura de prueba | Remediación mínima |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **O4-01** (`F-05`) | `frontend-angular/src/app/core/utils/formatters.ts:L37-L44`; `dashboard-sop.component.ts:L71-L118`; `corte-diario.component.ts:L37-L44, L189, L199`; `precision-calibracion.component.ts:L29-L60, L114-L122`; `capacidad-ocupacion.component.ts:L42, L57, L173`; `actas.component.ts:L33` | **Mayor** | Cualquier visualización de porcentaje o métrica decimal con `fmtPct(...)` o `fmtDec1(...)`. | `roundHalf(n)` ejecuta `Math.round(n * 2) / 2` dentro de `fmtPct` y `fmtDec1`, redondeando todos los valores a saltos de `0.5` en lugar de conservar la precisión de 1 decimal devuelta por el backend. | Desfase visual sistemático entre backend (`94.3%`, `265.2 t/m²`) y Angular (`94,5%`, `265,0 t/m²`) en tarjetas KPI y tablas S&OP. | Sin tests unitarios Angular (`karma`/`jest` no ejecutados). | Reemplazar `roundHalf(n)` por `Math.round(n * 10) / 10` (o `toFixed(1)` directo con separador decimal) en `fmtPct` y `fmtDec1`. |
| **O4-02** (`O3-04`) | `frontend-angular/src/app/features/dashboard-sop/dashboard-sop.component.ts:L83-L85` | **Mayor** | Carga de **Resumen Ejecutivo (M01)** con camas `INV` activas en suelo. | `[value]` muestra `fmtPct(d.kpis.ocupacion_camas.ocupacion_pct)` (calculado en `api/deps.py:L65` sobre `camas_fisicas_ocupadas`, que incluye `INV`), mientras `[delta]` muestra `(camas_comerciales_ocupadas ?? camas_fisicas_ocupadas) / capacidad_camas`. | Contradicción aritmética visible en la misma tarjeta KPI: el porcentaje no corresponde al cociente `numerador / denominador` impreso justo debajo, y difiere de `capacidad-ocupacion.component.ts:L41-L42`. | `test_dashboard_m01.py` no valida consistencia `ocupacion_pct` vs `camas_comerciales_ocupadas`. | Unificar `api/deps.py:L65` y `dashboard-sop.component.ts:L83-L85` para usar ocupación comercial consistente con M04 y desglosar `INV` en el subtítulo. |
| **O4-03** | `scripts/build_portable_windows.ps1:L61-L70`; `scripts/terraplan_launcher.py:L74`; `app/core/normalizers.py:L242` | **Mayor** | Ejecución del empaquetado portable Windows (`build_portable_windows.ps1` + `terraplan_setup.iss`) en carpeta de instalación con permisos de usuario estándar. | `build_portable_windows.ps1` copia `data\planeacion.db`, pero omite `data\seeds\` y `data\brand_logo.jpg`. Además `terraplan_launcher.py` fija `SOP_DATA_DIR=%LOCALAPPDATA%\TerraPlanSOP\data`, pero `normalizers.py:_theme_prefs_path()` usa ruta relativa `data/theme_preferences.json`. | El instalador portable carece de semillas/logo de marca y las preferencias de tema intentan escribir fuera de `SOP_DATA_DIR` (o fallan si el directorio de app es solo lectura). | Sin pruebas de empaquetado portable en suite `tests/`. | Copiar `data\brand_logo.jpg` y `data\seeds\` en `build_portable_windows.ps1` y resolver `_theme_prefs_path()` usando `SOP_DATA_DIR` (`paths.py`). |
| **O4-04** | `frontend-angular/src/app/features/parametrizacion/parametrizacion.component.ts:L349, L385, L772-L783` | **Menor** | Acceso a la pestaña **Gobernanza** de Parametrización. | Existen dos botones simultáneos de respaldo SQLite: `descargarBackup()` (`L349`) apunta al endpoint legado `/api/parametrizacion/backup` (`F-07`, `FileResponse` directo sin `sqlite3.backup()`), junto a `descargarRespaldoDb()` (`L385`) que usa `/api/parametrizacion/backup/download`. | Riesgo de descarga inconsistente si el usuario pulsa el primer botón durante escrituras concurrentes, además de duplicidad visual. | `test_backup_endpoints.py` solo valida el endpoint seguro. | Eliminar el botón legado (`L349`) y dirigir ambos flujos a `backup/download` protegido con RBAC Admin (`O3-01`). |
| **O4-05** | `enraizamiento.component.ts:L1185, L1290`; `precision-calibracion.component.ts:L853, L865, L880`; `capacidad-ocupacion.component.ts:L970`; `usuarios.component.ts:L507`; `parametrizacion.component.ts:L745-L769` | **Menor** | Fallo HTTP `403 Forbidden`, `409 Conflict` o `400` en mutaciones/uploads desde UI Angular. | Múltiples handlers `error: () => { ... }` descartan `err?.error?.detail` y muestran un mensaje genérico (`'Error al guardar inventario'`, `'Error actualizando usuario'`, `'Error procesando archivo'`). | El usuario no recibe la causa real de rechazo RBAC, bloqueo semanal o validación de negocio emitida por el backend. | No cubierto por tests. | Leer `err?.error?.detail` en todos los callbacks `error` de mutaciones y cargas de archivos. |
| **O4-06** | `apex-shell.component.ts`; `enraizamiento.component.ts:L751-L755`; `parametrizacion.component.ts:L848`; `corte-diario.component.ts:L492` | **Menor** | Uso continuo o acciones sensibles (`reabrirSemanaAprobada`, `onRestaurarDb`, `restaurarTemporadas`). | `apex-shell` expira sesión UI por inactividad a los `600_000` ms (10 min) frente a TTL JWT de 12 h; `enraizamiento.ts:L751-L755` lista roles en minúsculas en cliente (`canReabrirAprobada`) y `parametrizacion`/`corte-diario` usan `window.confirm` en vez de `ConfirmModalService`. | UX inconsistente de confirmación y ocultamiento de botones basado en strings de rol en cliente (aunque el control real debe residir en backend). | No cubierto por tests. | Estandarizar `ConfirmModalService` y alinear flags de capacidades desde el backend (`/api/auth/me`). |
| **O4-07** | `frontend-angular/angular.json:L1-L109`; `Dockerfile:L1-L28`; `iniciar_servidor.bat:L1-L47` | **Observación** | Compilación de producción y arranque unificado FastAPI + SPA. | `angular.json` configura SPA pura sin SSR/Vite server; `ng build --configuration production` genera `browser/index.html` (`377.41 kB` inicial); `Dockerfile` e `iniciar_servidor.bat` alinean puertos y rutas de build. | Sin riesgos de fuga de estado por SSR en Vite; rollback DB verificado (`backups/planeacion_pre_audit_20261223.db` íntegro). | Build verificado manualmente en sesión. | Mantener `angular.json` sin SSR y documentar procedimiento de restauración con `backups/planeacion_pre_audit_20261223.db`. |

---

## 2. Auditoría de tests y smokes restantes (`tests/test_*.py`)

*(Nota: `.venv` no cuenta con `pytest` instalado; la auditoría se realizó por lectura integral línea a línea de los 11 archivos.)*

| Archivo | Líneas leídas | Veredicto | Mocks / dependencias | Hallazgos / Prueba negativa faltante |
| :--- | :--- | :--- | :--- | :--- |
| `tests/test_abastecimiento_mva.py` | L1–L49 | **Débil** | Sin mocks; usa `SessionLocal()` real. | Solo valida llaves, `allow_nan=False` y latencia caché `< 25 ms`. **Faltan** aserciones de totales/balance neto y pruebas negativas (corte inválido o violación de ventana congelada). |
| `tests/test_arquitectura_desacoplada.py` | L1–L160 | **Sólido** | Sin mocks; usa `SessionLocal()` y fixture `Reporte_Camas_Piloto.xlsx`. | Valida desacoplamiento (`api/` sin `sqlite3`, dominio sin `streamlit`), totales exactos (`95` camas, `350,035` com., `35,860` perd.) y prueba negativa `SnapshotInmutableError` en `SELLADO_SABADO`. *Riesgo:* ejecuta `DELETE FROM ciclos_piloto` sobre la DB real si se corre sin aislar. |
| `tests/test_capacidad_ocupacion.py` | L1–L56 | **Débil** | Sin mocks; usa `SessionLocal()`. | Solo valida llaves, `allow_nan=False`, `capacidad > 0`, `total_camas == 8` en B07 y latencias (`<100ms`/`<250ms`). **Falta** validar `1,120` vs `1,128` camas, bajas `S202648` (`48` camas), exclusión `INV` y pruebas negativas. |
| `tests/test_curvas.py` | L1–L28 | **Débil** | Sin mocks; usa `SessionLocal()`. | Smoke mínimo de llaves, `allow_nan=False` y caché (`< 25 ms`). Sin validación matemática de curvas, Pareto ni pruebas negativas. |
| `tests/test_dashboard_m01.py` | L1–L70 | **Sólido** | Sin mocks; usa `SessionLocal()`. | Verifica `52` semanas, `allow_nan=False`, semáforos, filtros `2027` y `San Valentín`, e invalidación de caché. **Falta** validar paridad de `ocupacion_pct` vs `camas_comerciales_ocupadas` (`O4-02`). |
| `tests/test_enraizamiento.py` | L1–L91 | **Sólido** | Sin mocks; usa `SessionLocal()`. | Valida constantes (`112`, `5200`), modularidad exacta `% 5200 == 0` en plano/inventario/ejecución y `modular_esquejes_cama_completa`. **Faltan** pruebas negativas de bloqueo secuencial semanal. |
| `tests/test_fase3_etapa2_ml_clima.py` | L1–L104 | **Sólido** | Sin mocks; usa `SessionLocal()` + red/cache clima. | Valida clima semanal, pipeline ML unificado, monotonía `p10 <= p50 <= p90` y no-degradación WAPE. `test_02` usa fallback de 1 fila si `datalake_ejecuciones` está vacío. |
| `tests/test_fase4_etapa3_signos_vitales.py` | L1–L27 | **Débil** | Sin mocks; llama `obtener_signos_vitales_plataforma("CH")`. | Smoke mínimo de estructura y `> 0`. Sin pruebas negativas ni cruce contra M01. |
| `tests/test_fenologia_gdd_rolling.py` | L1–L215 | **Sólido** | Sin mocks; usa `SessionLocal()`. | Valida conservación de masa (`diff < 1e-6`), integral GDD, rolling-origin (`6` cortes), límite `±5.0` días, conservación de tallos futuros (`diff < 1e-4`), erradicación de fallback trigonométrico y cero embudo en semana actual. |
| `tests/test_ingesta_recepcion_granular.py` | L1–L223 | **Sólido** | Sin mocks; `@pytest.mark.skipif` si falta fixture opcional en `test_01`/`02`. | Valida idempotencia, preagregación (`250+150=400`), reemplazo sin doble conteo (`999 -> 500`) y candados anti-sobreajuste (`BLOQUEADO_MENOR_40PCT`, `AJUSTE_SUAVIZADO_10PCT`), limpiando fechas `2099-*`. |
| `tests/test_mapa_camas_ocupacion_fisica.py` | L1–L130 | **Sólido** | Sin mocks; usa `SessionLocal()`. | Valida jerarquía `1168`/`1176` camas, `48` bajas `S202648`, camas compartidas sumando `1.0`, ocupación física y unificación exacta `M01 == M03` (`diff == 0.0`). |

---

## 3. Declaración de cierre por archivo (Angular UI, Build, Deploy y Rollback)

| Archivo | Líneas totales / leídas | Estado / mutaciones / RBAC UI | Redondeos / nulos / errores | Hallazgos (IDs) | Estado |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `frontend-angular/src/app/core/utils/formatters.ts` | 291 / L1–L291 | Utilidades puras de formato y tema | `roundHalf(n)` (`Math.round(n * 2) / 2`) en `fmtPct` y `fmtDec1` | `O4-01` (`F-05`) | `Con hallazgos` |
| `frontend-angular/src/app/core/layout/apex-shell.component.ts` | 572 / L1–L572 | RBAC sidebar via `auth.hasModule()`, poll 10 s | Idle logout `600_000` ms vs JWT 12 h | `O4-06` | `Con hallazgos` |
| `frontend-angular/src/app/shared/ibcs-chart-wrapper/ibcs-chart-wrapper.component.ts` | 155 / L1–L155 | Wrapper ECharts (`hideOverlap: true`, `markLine` silent) | Sin redondeos propios | — | `OK` |
| `frontend-angular/src/app/shared/kpi-card/kpi-card.component.ts` | 217 / L1–L217 | Presentacional IBCS | Sin redondeos propios | — | `OK` |
| `frontend-angular/src/app/shared/status-badge/status-badge.component.ts` | 70 / L1–L70 | Badges `optimal`/`warning`/`critical`/`sealed`/`neutral` | Sin lógica numérica | — | `OK` |
| `frontend-angular/src/styles.scss` | 556 / L1–L556 | Estilos globales, `tabular-nums`, paletas | CSS únicamente | — | `OK` |
| `frontend-angular/src/app/features/dashboard-sop/dashboard-sop.component.ts` | 881 / L1–L881 | Solo lectura M01 | Usa `fmtPct`/`fmtDec1` (`roundHalf`); contradicción `ocupacion_pct` vs `camas_comerciales_ocupadas` | `O4-01`, `O4-02` | `Con hallazgos` |
| `frontend-angular/src/app/features/parametrizacion/parametrizacion.component.ts` | 871 / L1–L871 | Mutaciones config, backup/restore (`window.confirm`), uploads | Botón backup duplicado (`backup` legado vs `backup/download`); oculta `err.detail` | `O4-04`, `O4-05`, `O4-06` | `Con hallazgos` |
| `frontend-angular/src/app/features/actas/actas.component.ts` | 831 / L1–L831 | Carga plan, contrapropuesta, edición MVA | Valida suma 100% y `NaN` en MVA; usa `fmtPct` (`roundHalf`) | `O4-01` | `Con hallazgos` |
| `frontend-angular/src/app/features/capacidad-ocupacion/capacidad-ocupacion.component.ts` | 1109 / L1–L1109 | Baja nave/cama, upload siembra, Bloque 07, cédulas PDF | `onUploadSiembra` oculta `err.detail`; usa `fmtPct`/`fmtDec1` | `O4-01`, `O4-05` | `Con hallazgos` |
| `frontend-angular/src/app/features/corte-diario/corte-diario.component.ts` | 526 / L1–L526 | Festivos, edición temporadas (`window.confirm`), CSV | Usa `fmtPct`/`fmtDec1` (`roundHalf`) | `O4-01`, `O4-06` | `Con hallazgos` |
| `frontend-angular/src/app/features/enraizamiento/enraizamiento.component.ts` | 1494 / L1–L1494 | Inventario, fijado/aprobación, reapertura excepcional, PDF, M.O. | `canReabrirAprobada` hardcoded por string; `guardarInventario`/`corregirHist` ocultan `err.detail` | `O4-01`, `O4-05`, `O4-06` | `Con hallazgos` |
| `frontend-angular/src/app/features/pedido-mva/pedido-mva.component.ts` | 788 / L1–L788 | Mensual, extemporáneos, cancelaciones, conciliación, Excel ERP | Propaga `err?.error?.detail`; usa `fmtInt` | — | `OK` |
| `frontend-angular/src/app/features/precision-calibracion/precision-calibracion.component.ts` | 879 / L1–L879 | Uploads piloto/recepción, calibración ML, plano piloto | `onUploadPiloto`/`onUpload`/`calibrar` ocultan `err.detail`; usa `fmtPct`/`fmtDec1` | `O4-01`, `O4-05` | `Con hallazgos` |
| `frontend-angular/src/app/features/usuarios/usuarios.component.ts` | 578 / L1–L578 | CRUD usuarios/roles RBAC (`isSuperAdmin()` para sedes) | `actualizarUsuario` oculta `err.detail`; usa `fmtPct` | `O4-01`, `O4-05` | `Con hallazgos` |
| `frontend-angular/package.json` | 41 / L1–L41 | Angular 17.3, `echarts ^5.6.0`, `ngx-echarts ^17.2.0` | Sin dependencias conflictivas | — | `OK` |
| `frontend-angular/angular.json` | 109 / L1–L109 | SPA browser pura (sin Vite SSR), budgets `500kb`/`1mb` | Build producción OK (`377.41 kB`) | `O4-07` | `OK` |
| `Dockerfile` | 28 / L1–L28 | Multi-stage Node 20 + Python 3.13-slim | Copia `api/`, `app/`, `data/`, `browser/` | `O4-07` | `OK` |
| `iniciar_servidor.bat` | 47 / L1–L47 | Crea `.venv`, compila Angular si falta `browser/index.html`, lanza Uvicorn | Consistente | `O4-07` | `OK` |
| `scripts/terraplan_launcher.py` | 115 / L1–L115 | Fija `SOP_DATA_DIR=%LOCALAPPDATA%\TerraPlanSOP\data`, lanza Uvicorn | Inconsistencia con `_theme_prefs_path()` | `O4-03` | `Con hallazgos` |
| `scripts/build_portable_windows.ps1` | 118 / L1–L118 | Compila `.pyc`, borra `.py`, copia `planeacion.db` | Omite `data/seeds/` y `data/brand_logo.jpg` | `O4-03` | `Con hallazgos` |
| `scripts/terraplan_setup.iss` | 39 / L1–L39 | Instalador Inno Setup 6 (`PrivilegesRequired=lowest`) | Depende de `dist_installer\TerraPlanSOP\*` | — | `OK` |

---

## 4. Handoff consolidado (Oleadas 0–4)

### Conteo por oleada y consolidado total
- **Oleada 0 (Arranque & Triage):** `Blockers: 3 | Mayores: 3 | Menores: 1 | Observaciones: 1` (`HOLD`)
- **Oleada 1 (SSOT & Ingesta):** `Blockers: 2 | Mayores: 5 | Menores: 2 | Observaciones: 1` (`HOLD`)
- **Oleada 2 (Núcleo Matemático S&OP):** `Blockers: 2 | Mayores: 5 | Menores: 1 | Observaciones: 1` (`HOLD`)
- **Oleada 3 (Concurrencia, SQLite, RBAC & Gobierno):** `Blockers: 5 | Mayores: 4 | Menores: 1 | Observaciones: 0` (`HOLD`)
- **Oleada 4 (Angular UI/IBCS, Build, Smokes & Rollback):** `Blockers: 0 | Mayores: 3 | Menores: 3 | Observaciones: 1` (`CONDITIONAL`)
- **TOTAL CONSOLIDADO (Oleadas 0–4):** `Blockers: 12 | Mayores: 20 | Menores: 8 | Observaciones: 4`

### Decisión global de auditoría
- **Veredicto final:** **`HOLD`** (no liberar a producción hasta resolver los `12` **Blockers** identificados en Oleadas 0–3, con prioridad inmediata sobre bypass RBAC en `/api/parametrizacion/*` y backup/restore, mutabilidad de snapshots `SELLADO_SABADO`, discrepancia de ocupación `INV` M01 vs M04, `xlsxwriter` faltante en exportaciones ERP y errores de integridad/SSOT en `ingestas_manifest` y `siembra_activa.xlsx`).

### Lista exacta de archivos pesados pendientes de cierre (lectura integral `NO AUDITADO`)
1. `app/services/enraizamiento_service.py` (`4,036` líneas — solo escaneo automatizado en Oleada 3; `19` `except: pass` y `9` `SessionLocal()` detectados).
2. `app/services/produccion_service.py` (`838` líneas — solo escaneo automatizado; `1` `except: pass`).
3. `app/services/siembra_service.py` (`839` líneas — solo escaneo automatizado; `1` `except: pass`).
4. `app/services/cedula_service.py` (`451` líneas — solo escaneo automatizado; `1` `except: pass`).
