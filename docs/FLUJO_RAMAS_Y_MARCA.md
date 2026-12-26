# Regla Oficial de Flujo de Ramas, Identidad y Despliegue (2 Ramas)

> **Aplica a:** Todo el equipo y agentes IA en **Auditoría/Debug** y **Oficina**.  
> **Propósito:** Mantener separadas de forma permanente la marca comercial **TerraPlan** (`main`) y la identidad operativa **Regional Planning** (`deploy/regional-planning`), compartiendo únicamente lógica de negocio, correcciones y módulos nuevos.

---

## 1. Mapa de Ramas e Identidades

| Rama | Identidad / Marca | Uso | Regla de Fusión |
|---|---|---|---|
| `main` | **TerraPlan + INGOR** (verde bosque, salvia, terracota) | Producto comercial y evolución base | **Nunca** se fusiona directamente hacia/desde `deploy/regional-planning`; tampoco se descarga en la oficina. |
| `deploy/regional-planning` | **Regional Planning** (Navy-Cobalto, logo geométrico S&OP, login propio) | **Única rama de la oficina** (desarrollo, pruebas, commits y despliegue) | Recibe mejoras de lógica/módulos desde `main` vía `cherry-pick` selectivo sin activos ni textos de TerraPlan/INGOR. |

*(Nota: la rama anterior `lab/prod-sop` queda deprecada para evitar duplicar trabajo).*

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
   - No introducir en `main` activos o estilos exclusivos de `Regional Planning`.
   - Los archivos de datos locales (`data/planeacion.db`, `data/siembra_upload_meta.json`, `data/siembra_activa.xlsx`) no se versionan ni se modifican en commits de código.

---

## 3. Reglas para Auditoría & Debug (Sincronización de Lógica)

- **De `deploy/regional-planning` hacia `main`:** revisar los commits funcionales nuevos de la oficina, depurar si aplica e integrar la lógica con `git cherry-pick <sha>` en `main` (excluyendo cualquier cambio de marca).
- **De `main` hacia `deploy/regional-planning`:** cuando se desarrolle nueva lógica, endpoints o módulos en `main`, aplicar los cambios funcionales con `git cherry-pick <sha>` en `deploy/regional-planning` sin tocar la identidad visual.
