# Cierre Operativo y Merge a `main` — TerraPlan S&OP

- **Fecha:** 2026-12-23
- **Rama origen:** `chore/sop-fase1-2-seguridad-ingesta` (commit `387fa39`)
- **Rama destino:** `main` (commit de merge `112f609`, push a `origin/main` exitoso)
- **Tag de rollback:** `pre-audit-sop-2026-12` (intacto)

---

## 1. Respaldo congelado y decisión sobre `data/planeacion.db`

- **Respaldo congelado:** `backups/planeacion_pre_audit_20261223.db`
  - **SHA-256:** `44EB28CA2FE66F5656AD113AEF74BA7D8C715B32794961EE0FFD4E1118010289` (sin modificaciones).
- **Decisión sobre `data/planeacion.db`:**
  - Se detuvo el proceso en segundo plano de Uvicorn (`task-67`) para liberar bloqueos sobre SQLite y se limpiaron los archivos sidecar `data/planeacion.db-wal` / `data/planeacion.db-shm`.
  - Se revirtió el archivo rastreado mediante `git checkout -- data/planeacion.db` (SHA-256 restaurado: `F5B4460CA945A91792442DA29EDBE83DF53381317E7AAFEBE62B0F31A134FA96`), evitando que cambios locales de runtime viajaran en el commit de código.
  - Se verificó antes del commit que `backups/`, `tmp/` y `logs/` no estuvieran incluidos en el índice ni en el commit.

---

## 2. Estado de `.github/workflows/ci.yml`, `requirements-ci.txt` y `test_02`

- **[.github/workflows/ci.yml](../.github/workflows/ci.yml):**
  - Job `backend-tests` (Python 3.13 en `ubuntu-latest`): instala `requirements-ci.txt`, clona `data/planeacion.db` a `/tmp/planeacion_ci.db` y ejecuta `SOP_DB_PATH=/tmp/planeacion_ci.db INGOR_DB_PATH=/tmp/planeacion_ci.db pytest tests/` con `SOP_AUTH_SECRET=ci-ephemeral-secret`.
  - Job `frontend-build` (Node 20 en `ubuntu-latest`): ejecuta `npm ci` y `npx ng build --configuration production` en `frontend-angular/`.
- **[requirements-ci.txt](../requirements-ci.txt):**
  - Declara `-r requirements.txt`, `pytest>=8.0.0` y `httpx>=0.27.0`.
  - En el entorno local `.venv` productivo, `python -m pytest --version` reporta `No module named pytest`; no se alteró `.venv` productivo y la ejecución de `pytest` + `httpx` queda delegada al runner CI.
- **`test_02` (`tests/test_mapa_camas_ocupacion_fisica.py`):**
  - Mantiene `pytest.skip("SKIP compartidas: snapshot actual sin camas compartidas; paridad física verificada.")` explícito cuando el snapshot activo tiene `0` camas compartidas.

---

## 3. Merge a `main` y verificación post-merge

- **Commit en `chore/sop-fase1-2-seguridad-ingesta`:** `387fa39` (`24 files changed, 373 insertions(+), 88 deletions(-)`).
- **Merge `--no-ff` en `main`:** `112f609` (`chore(release): merge chore/sop-fase1-2-seguridad-ingesta`), publicado en `origin/main` (`522bcee..112f609`).
- **Tag de rollback:** `pre-audit-sop-2026-12` confirmado presente.
- **Build Angular en `main`:** `npx ng build --configuration production` -> `NG_BUILD_EXIT=0` y existencia confirmada de `frontend-angular/dist/frontend-angular/browser/index.html`.
- **Integridad SQLite sobre copia temporal del respaldo (`tmp/planeacion_main_verify.db`, eliminada tras validar):**
  - `PRAGMA integrity_check` -> `[('ok',)]`
  - `PRAGMA foreign_key_check` -> `[]` (`0` violaciones)
