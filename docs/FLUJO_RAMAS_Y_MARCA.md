# Regla Oficial de Flujo de Ramas, Identidad y Despliegue

> **Aplica a:** Todo el equipo y agentes IA en **Auditoría/Debug** y **Oficina**.  
> **Propósito:** Mantener separadas de forma permanente la marca comercial **TerraPlan** (`main` / `staging/terraplan`) y la identidad operativa **Regional Planning** (`deploy/regional-planning`), protegiendo `main` con una rama intermedia de pruebas.

---

## 1. Mapa de Ramas e Identidades

| Rama | Identidad / Marca | Uso | Regla de Fusión |
|---|---|---|---|
| `main` | **TerraPlan + INGOR** (verde bosque, salvia, terracota) | Producción comercial aprobada | **Blindada.** Solo recibe cambios 100% aprobados y validados desde `staging/terraplan`. Nunca se descarga en la oficina. |
| `staging/terraplan` | **TerraPlan + INGOR** | **Pruebas, auditoría y QA local** | Recibe cambios funcionales de `deploy/regional-planning` (vía `cherry-pick`) o desarrollos nuevos antes de pasar a `main`. |
| `deploy/regional-planning` | **Regional Planning** (Navy-Cobalto, logo geométrico S&OP, login propio) | **Única rama de la oficina** (desarrollo, pruebas, commits y despliegue) | Recibe correcciones y módulos aprobados sin activos ni textos de TerraPlan/INGOR. |

*(Nota: la rama anterior `lab/prod-sop` queda deprecada).*

---

## 2. Reglas Obligatorias para el Agente / Equipo de Oficina

1. **Bloqueo de `main` en oficina (configuración única):**
   ```bash
   git fetch origin
   git checkout deploy/regional-planning
   git branch -D main
   git config remote.origin.fetch "+refs/heads/deploy/regional-planning:refs/remotes/origin/deploy/regional-planning"
   git remote prune origin
   ```
2. **Todo el trabajo de oficina ocurre en `deploy/regional-planning`:**
   - Actualizar con `git pull origin deploy/regional-planning`.
   - Desarrollar, probar y subir commits directamente a `deploy/regional-planning` (`git push origin deploy/regional-planning`).
   - `iniciar_servidor.bat` solo permite levantar servicios desde `deploy/regional-planning`.
4. **Regla de Freno y Alcance Estricto (Prohibido crear por crear):**
   - **Ningún agente debe implementar módulos, fases futuras, endpoints ni cambios fuera de lo solicitado explícitamente por el usuario.**
   - Las hojas de ruta (`docs/ROADMAP_COMERCIAL_TERRAPLAN.md`, `docs/DESACOPLAMIENTO_REGLAS_POR_SEDE_Y_CULTIVO.md`, `laboratorio/hoja_ruta_multifinca.md`) son **solo referencia**, nunca una orden de implementación automática.
   - Se puede **proponer o sugerir** en texto, pero **jamás codificar** funcionalidades no aprobadas ni adelantarse a la siguiente fase sin autorización expresa.
5. **Prohibido mezclar marcas:**
   - No introducir en `deploy/regional-planning` textos, logotipos, imágenes o selectores de `TerraPlan` o `INGOR`.
   - No introducir en `staging/terraplan` ni en `main` activos o estilos exclusivos de `Regional Planning`.
   - Los archivos de datos locales (`data/planeacion.db`, `data/siembra_upload_meta.json`, `data/siembra_activa.xlsx`) no se versionan ni se modifican en commits de código.
6. **Compilación de APK Android siempre desde Git (GitHub Actions):**
   - Los archivos `.apk` de TerraPlan Campo Mobile **siempre** deben generarse desde Git mediante el workflow `.github/workflows/android-apk.yml` (`gh workflow run android-apk.yml --ref <rama>`), nunca como entregables compilados manualmente en local. Esto garantiza trazabilidad por commit, generación automática de íconos (`scripts/generate_android_icons.py`) y permisos (`CAMERA`), y descarga reproducible del artefacto `terraplan-campo-debug-apk`.

---

## 3. Reglas para Auditoría & Debug (`staging/terraplan` → `main`)

- **De `deploy/regional-planning` hacia `staging/terraplan`:** traer los commits funcionales con `git cherry-pick <sha>`, auditar, corregir y probar en vivo (`pytest`, `ng build` e inspección visual).
- **De `staging/terraplan` hacia `main`:** solo cuando el usuario apruebe la prueba completa y CI/tests estén en verde.


---

## 4. Regla de Ramas por Producto / Cultivo (Decisión 2026-12-29)

- **Línea actual (`staging/terraplan` ↔ rama local de Desarrollo ↔ `deploy/regional-planning`):** dedicada **exclusivamente a Pompón / Crisantemo (`CH`)** hasta cerrar y estabilizar el 100% de sus módulos (operación, calibración, PowerApps/APK y Mano de Obra).
- **Expansión a nuevos cultivos:** cuando se retome un producto distinto (ej. Alstroemeria/`FD`, Rosa, Clavel, Vainilla, Aromáticas), se abrirá una **rama dedicada por producto** (ej. `feat/alstroemeria-fd`) nacida desde `staging/terraplan` estable, evitando mezclar lógica experimental de otros cultivos con la operación principal de Crisantemo.
