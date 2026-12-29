# Informe de Entrega — Cierre `FD-ALTA-01` (Registro Maestro `CH` + Validación `/api/sedes`)

- **Rama:** `feat/terraplan-premium`
- **Commits locales:** `5c0d3f1` (`FD-ALTA-01` inicial) y `1cc8d6c` (refuerzo registro maestro `CH` + test `GET /api/sedes`)
- **Alcance:** Asegurar que `scripts/seed_finca_fd.py` registre `FD` (`tipo_cultivo='perenne'`, `finca_grupo='Alstroemeria'`, `activa=True`) en `sedes_config` del maestro (`CH`) además de `data/fincas/FD/planeacion.db`, y validar en `tests/test_seed_finca_fd.py` que `GET /api/sedes` devuelva `FD`.

---

## 1. Resumen de Cambios Implementados (`1cc8d6c`)

1. **`scripts/seed_finca_fd.py`:**
   - Ejecuta `Base.metadata.create_all(bind=ch_db.get_bind())` y `ch_db.flush(); ch_db.commit()` explícitos antes de retornar.
   - Reporta `"ch_sedes_activas"` en la salida JSON del script para verificar en consola que `FD` quedó activa en el maestro `CH` (`["CH", "QAROSA", "QAROSA2", "RSQA", "ONBT2", "FD"]`).
   - Re-ejecutado en local sobre `proyecto-planeacion-dev` dejando `data/planeacion.db` (`CH`) y `data/fincas/FD/planeacion.db` sincronizadas.
2. **`tests/test_seed_finca_fd.py`:**
   - Agregada prueba con `TestClient(app)` y rol `Super Admin` sobre sesiones aisladas (`tmp_path`) verificando `GET /api/sedes` -> `200`, presencia de `"FD"` y `tipo_cultivo == "perenne"`.

---

## 2. Archivos Modificados (`1cc8d6c`)

- `scripts/seed_finca_fd.py`
- `tests/test_seed_finca_fd.py`

---

## 3. Resultados de Verificación

| Verificación | Comando | Resultado |
|---|---|---|
| Seed CLI local | `..\proyecto-planeacion\.venv\Scripts\python.exe scripts/seed_finca_fd.py` | **OK** (`camas_activas=698`, `ch_sedes_activas=["CH", "QAROSA", "QAROSA2", "RSQA", "ONBT2", "FD"]`) |
| Pruebas Aisladas | `..\proyecto-planeacion\.venv\Scripts\python.exe -m pytest tests/test_multifinca_isolation.py tests/test_temporadas_flor_y_cerofallbacks.py tests/test_seed_finca_fd.py -q` | **13 passed** in `13.82s` |
| Consistencia UI | `..\proyecto-planeacion\.venv\Scripts\python.exe scripts/check_ui_consistency.py` | **OK** (`0 duplicados base ni estilos inline prohibidos`) |
| Build Producción Angular | `npx ng build --configuration production` | **OK** (exit code `0`, **0 errores, 0 warnings**, `19.851 s`) |

---

## 4. Qué debe inspeccionar / validar el Auditor

1. Verificar en `/api/sedes` y el selector de fincas de la UI que `FD` aparece junto a `CH` (`tipo_cultivo = 'perenne'`, `Alstroemeria`) y carga **Resumen Ejecutivo**, **Capacidad & Ocupación** (`698` camas), **Balance**, **Curvas**, **Precisión** y **Vista Regional** sin errores ni fallbacks de `CH`. *(Commits locales en `feat/terraplan-premium`, sin `git push`).*
