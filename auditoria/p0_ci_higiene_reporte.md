# Reporte P0 — Validación CI Remoto e Higiene Local (TerraPlan S&OP)

- **Fecha:** 2026-12-23
- **Rama y commit base:** `main` en `63ef0120f30afbcb73f48a7c980275e455222c3b` (sincronizado con `origin/main`, tag `pre-audit-sop-2026-12` intacto)
- **Respaldo congelado:** `backups/planeacion_pre_audit_20261223.db`
  - **SHA-256:** `44EB28CA2FE66F5656AD113AEF74BA7D8C715B32794961EE0FFD4E1118010289` (intacto)

---

## 1. Verificación de CI Remoto (GitHub Actions sobre `63ef012`)

- **Workflow:** `.github/workflows/ci.yml` (`TerraPlan S&OP CI`)
- **Run ID:** `51475620303` (`run_number: 3`, evento `push`, URL: `https://github.com/Rockbayo/proyecto-planeacion/actions/runs/51475620303`)
- **Estado global:** `completed` — **`failure`**

| Job | Job ID | Estado | Conclusión | Detalle de pasos |
| :--- | :--- | :--- | :--- | :--- |
| `frontend-build` | `159075403149` | `completed` | **`success`** | `actions/checkout@v4`, `setup-node@v4` y `Build Angular production bundle` (`npm ci` + `npx ng build --configuration production`) en verde. |
| `backend-tests` | `159075403713` | `completed` | **`failure`** | `Set up job`, `checkout@v4`, `setup-python@v5` y `Install CI dependencies` (`requirements-ci.txt`) en verde; falló en **Step 5: `Run pytest against isolated DB clone`**. |

- **Acceso al log detallado:** No hay `gh` CLI instalado en el entorno local y la descarga del log por API REST (`GET /actions/jobs/159075403713/logs`) devolvió `HTTP 403 Forbidden` sin token autenticado, por lo que el traceback exacto de `pytest` dentro de Step 5 debe consultarse en la UI web de GitHub Actions del Run `51475620303`.

---

## 2. Higiene Local, Respaldo y Ramas

- **`git status -s`:** limpio (sin cambios rastreados ni archivos sin seguimiento en el árbol de trabajo).
- **`data/planeacion.db`:** sin archivos `-wal` ni `-shm` residuales (`planeacion.db` únicamente, `22,155,264` bytes) y sin cambios rastreados.
- **`backups/planeacion_pre_audit_20261223.db`:** SHA-256 verificado idéntico (`44EB28CA2FE66F5656AD113AEF74BA7D8C715B32794961EE0FFD4E1118010289`).
- **Rama `refactor/enraizamiento-modularizacion`:** **CONSERVADA** (no eliminada con `git branch -d`) debido al fallo en `backend-tests` del CI remoto (`Run 51475620303`).

---

## 3. Dictamen P0

**`HOLD` (Bloqueo CI Backend)** — `frontend-build` en verde, higiene local limpia y respaldo intacto; queda pendiente inspeccionar el log autenticado de `backend-tests` (`Job 159075403713`, Step 5) en GitHub Actions para corregir el fallo de `pytest` antes de eliminar la rama local `refactor/enraizamiento-modularizacion`.
