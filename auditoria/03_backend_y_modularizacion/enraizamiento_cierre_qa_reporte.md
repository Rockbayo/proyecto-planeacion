# Reporte de Regresión, CI y Cierre de Rama — `refactor/enraizamiento-modularizacion`

- **Fecha:** 2026-12-23
- **Rama activa:** `refactor/enraizamiento-modularizacion` (sobre `ac2faf9`, base `main` `112f609`, tag `pre-audit-sop-2026-12` intacto)
- **Respaldo congelado:** `backups/planeacion_pre_audit_20261223.db`
  - **SHA-256:** `44EB28CA2FE66F5656AD113AEF74BA7D8C715B32794961EE0FFD4E1118010289` (intacto)
- **Higiene Git y `tmp/`:** `data/planeacion.db` revertida (`git checkout -- data/planeacion.db`), `data/seeds/` sin tocar, clon temporal `tmp/planeacion_regresion_cierre.db` eliminado al cerrar (`tmp/` vacío).

---

## 1. Regresión focalizada en clon aislado (`tmp/planeacion_regresion_cierre.db`)

- **Integridad SQLite:** `PRAGMA integrity_check = ok`, `PRAGMA foreign_key_check = 0`.
- **Resultados (`PY_EXIT=0`, `ALL_REGRESION_CIERRE_PASSED`):**
  - `test_enraizamiento` (`2/2`): `PASSED`
  - `test_capacidad_finita_mva` (`13/13`): `PASSED`
  - `test_balance_precision` (`2/2`): `PASSED`
  - `test_corte_diario` (`1/1`): `PASSED`
  - `test_usuarios_rbac` (`1/1`): `PASSED`
  - `test_mapa_camas_ocupacion_fisica` (`3/3` incluyendo `test_02_ocupacion_fisica_exacta_850_camas_compartidas`): `PASSED`
  - `test_backup_endpoints` (validado vía ASGI directo contra `api.main.app`: `403` para rol `Operador` en `/download` y `/restore`, y `200` + registro en `auditoria_eventos_sop` en restore válido): `PASSED`

---

## 2. Validación CI y entorno local

- **`.github/workflows/ci.yml`:** Configurado para instalar `requirements-ci.txt`, clonar `data/planeacion.db` a `/tmp/planeacion_ci.db`, ejecutar `pytest tests/` con `SOP_DB_PATH`/`INGOR_DB_PATH` aislados y construir el bundle Angular de producción.
- **`requirements-ci.txt`:** Declara `-r requirements.txt`, `pytest>=8.0.0` y `httpx>=0.27.0`.
- **Entorno `.venv` local:** `.\.venv\Scripts\python.exe -m pytest --version` -> `No module named pytest` (sin alterar el entorno productivo; pruebas de `TestClient`/`pytest` delegadas al runner CI).

---

## 3. Verificación de submódulos y build Angular

- **Submódulos (`mano_obra.py`, `comparativos_camas.py`, `plano_pdf.py` y todo `app/services/enraizamiento/`):**
  - `STATIC_OK: zero sqlite3.connect in app/services/enraizamiento/`.
  - Eliminado último `except Exception: pass` en `comparativos_camas.py:L235` reemplazado por `logger.warning(...)`.
- **Build Angular:** `npx ng build --configuration production` en `frontend-angular/` -> `NG_BUILD_EXIT=0`.

---

## 4. Dictamen final

**`GO` — Rama `refactor/enraizamiento-modularizacion` lista para merge limpio (`--no-ff`) a `main`.**
