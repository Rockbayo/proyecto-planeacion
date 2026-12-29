# Playbook de Desarrollo Multi-Agente (Worktrees + Handoff + Auditoría)

> Metodología probada para desarrollar software complejo con múltiples chats de IA en paralelo sin colisiones de archivos, sin regresiones en producción y con verificación automática + QA en navegador real.

---

## 1. ¿Cuántos agentes usar y cómo dividirlos?

### Regla de oro: **División Vertical por Módulo/Fase, NO horizontal a ciegas**
Separar un chat solo para Frontend y otro solo para Backend sobre la **misma** funcionalidad suele generar desincronización de contratos JSON, nombres de campos y estados de error.

### Configuración recomendada según tamaño del proyecto

| Escenario | Agentes recomendados | Cómo se reparten |
|---|---|---|
| **Estándar (Óptimo)** | **2 chats** (`1 Builder` + `1 Auditor/QA`) | El **Builder** implementa Back + Front + Tests de una fase vertical en su `worktree`. El **Auditor** revisa, corrige, prueba en navegador real, pasa CI y hace merge a `main`. |
| **Alta velocidad (2 módulos en paralelo)** | **3 chats** (`Builder A` + `Builder B` + `1 Auditor/QA`) | `Builder A` y `Builder B` trabajan en **módulos independientes** (sin tocar los mismos archivos), cada uno en su propio `git worktree` (`feat/mod-a`, `feat/mod-b`). El **Auditor** integra de a uno en `staging`. |
| **Equipo completo (proyectos grandes)** | **4 chats** (`Arquitecto/Contratos` + `Builder Back` + `Builder Front` + `Auditor/QA`) | Solo funciona bien si primero se congela el **contrato OpenAPI/JSON** (schemas Pydantic + endpoints mock). Sobre contrato cerrado, Back y Front pueden avanzar en paralelo. |

---

## 2. Topología de Ramas y Worktrees

Nunca pongas dos chats a editar la misma carpeta al mismo tiempo. Usa **Git Worktrees** para que cada agente tenga su propio directorio físico compartiendo el mismo repositorio `.git`:

```text
proyecto/                   -> rama: staging (usada por el Agente Auditor / QA)
proyecto-dev/               -> rama: feat/nombre-feature (usada por Builder A)
proyecto-dev-b/             -> rama: feat/otro-modulo (opcional, Builder B)
main                        -> rama protegida de producción (solo recibe PRs auditados)
```

### Comandos iniciales (una sola vez por proyecto)
```powershell
git branch staging main
git checkout staging
git worktree add ..\proyecto-dev -b feat/entrega-1 staging
```

---

## 3. Ciclo de Vida de Cada Fase (Paso a Paso)

1. **Planeación (Blueprint):** Se definen las fases en `docs/BLUEPRINT.md` con alcance cerrado (*qué entra y qué NO entra*).
2. **Desarrollo (`Builder` en `proyecto-dev`):**
   - Implementa backend, frontend y pruebas unitarias/API aisladas.
   - Ejecuta build de producción, linter/consistencia y tests sobre BD temporal.
   - Escribe el reporte en `docs/handoff/ULTIMA_ENTREGA.md`.
   - Hace commit en `feat/...` y avisa: *"Listo para auditoría"*.
   - **Freno de alcance:** No inicia la siguiente fase hasta recibir luz verde tras la auditoría.
3. **Auditoría y QA (`Auditor` en `proyecto/`):**
   - Lee `docs/handoff/ULTIMA_ENTREGA.md` y revisa el `git diff` contra `staging`.
   - Verifica: seguridad/RBAC, aislamiento multi-tenant/sede, ausencia de rutas duplicadas, manejo de memoria (`takeUntilDestroyed`), tokens CSS semánticos y que los tests no escriban sobre la BD real.
   - Hace `git merge --ff-only feat/...` sobre `staging` y aplica correcciones si encontró hallazgos.
   - Ejecuta suite completa de tests (en copia temporal `tmp/`), build de producción (0 errores, 0 warnings) y scripts de consistencia.
   - Levanta servidores locales sobre copia temporal de BD y ejecuta **QA en navegador real** (desktop + móvil si aplica), verificando **0 errores de consola** y **0 HTTP >= 400**.
4. **Integración y Sincronización (`Auditor`):**
   - Commit de fixes en `staging` → push → `gh pr create --base main --head staging`.
   - Espera a que GitHub Actions CI pase en verde (`backend-tests` + `frontend-build`).
   - Merge del PR a `main` y sincronización inmediata (`--ff-only`) de `main`, `staging` y `..\proyecto-dev`.

---

## 4. Reglas Innegociables de Seguridad y Calidad

1. **Datos reales protegidos:** Prohibido que los tests o el QA manual en navegador muten la base de datos de producción/desarrollo local. Usar siempre `tmp_path` en `pytest` o una copia en `tmp/` vía `DATABASE_URL`.
2. **Sin variables de entorno falsas en tests:** Verificar siempre qué variable lee realmente la conexión de BD (`DATABASE_URL` vs nombres heredados) o usar `app.dependency_overrides[get_db]`.
3. **Portabilidad / Marca blanca:** Si existen dos productos o despliegues (ej. versión comercial vs. versión cliente), mantener los componentes funcionales con tokens CSS semánticos y separar estrictamente el shell/branding en commits aislados.
4. **Cero deuda silenciosa:** No dejar `except Exception: pass` sin logging o sin validar nombres reales de columnas SQL, y mantener el build de producción en **0 warnings**.
