# Regla Oficial de Flujo de Ramas, Identidad y Despliegue

> **Aplica a:** Todo el equipo y agentes IA en entornos de **Auditoría/Debug** y **Oficina/Laboratorio**.  
> **Propósito:** Mantener separadas de forma permanente la marca comercial **TerraPlan** (`main`) y la identidad operativa **Regional Planning** (`deploy/regional-planning` y `lab/prod-sop`), compartiendo únicamente lógica de negocio, correcciones y módulos nuevos.

---

## 1. Mapa de Ramas e Identidades

| Rama | Identidad / Marca | Uso | Regla de Fusión |
|---|---|---|---|
| `main` | **TerraPlan + INGOR** (verde bosque, salvia, terracota) | Producto comercial y evolución base | **Nunca** se fusiona hacia ni desde `deploy/regional-planning` de forma directa; tampoco se descarga en la oficina. |
| `deploy/regional-planning` | **Regional Planning** (Navy-Cobalto, logo geométrico S&OP, login propio) | **Única rama permitida** para levantar servicios en producción/oficina | Recibe mejoras de lógica/módulos mediante `cherry-pick` selectivo sin activos ni textos de TerraPlan/INGOR. |
| `lab/prod-sop` | **Regional Planning** (alineada con `deploy/regional-planning`) | Rama de pruebas y commits de la oficina/laboratorio | Sus commits se revisan en Auditoría y se integran vía `cherry-pick` a `main` y `deploy/regional-planning`. |

---

## 2. Reglas Obligatorias para el Agente / Equipo de Oficina

1. **Bloqueo de `main` en oficina (configuración única):**
   ```bash
   git fetch origin
   git checkout deploy/regional-planning
   git branch -D main
   git config remote.origin.fetch "+refs/heads/deploy/regional-planning:refs/remotes/origin/deploy/regional-planning"
   git config --add remote.origin.fetch "+refs/heads/lab/prod-sop:refs/remotes/origin/lab/prod-sop"
   git remote prune origin
   ```
2. **Los servicios solo se levantan desde `deploy/regional-planning`:**
   - Antes de iniciar backend/frontend, verificar que la rama activa sea `deploy/regional-planning`.
   - `iniciar_servidor.bat` bloquea automáticamente el arranque si se ejecuta desde cualquier otra rama.
3. **Commits de oficina van únicamente a `lab/prod-sop`:**
   - Hacer cambios/pruebas en `lab/prod-sop` y subir con `git push origin lab/prod-sop`.
   - Al terminar, volver a `deploy/regional-planning` (`git checkout deploy/regional-planning && git pull origin deploy/regional-planning`) para dejar los servicios activos.
4. **Prohibido mezclar marcas:**
   - No introducir en `deploy/regional-planning` ni en `lab/prod-sop` textos, logotipos, imágenes o selectores de `TerraPlan` o `INGOR`.
   - No introducir en `main` activos o estilos exclusivos de `Regional Planning`.
   - Los archivos de datos locales (`data/planeacion.db`, `data/siembra_upload_meta.json`, `data/siembra_activa.xlsx`) no se versionan ni se modifican en commits de código.

---

## 3. Reglas para Auditoría & Debug (Sincronización de Lógica)

- **De `lab/prod-sop` hacia `main` y `deploy/regional-planning`:** revisar cada commit de `lab/prod-sop`, depurar si aplica e integrar con `git cherry-pick <sha>` en ambas ramas.
- **De `main` hacia `deploy/regional-planning` y `lab/prod-sop`:** cuando se desarrolle nueva lógica, endpoints o módulos en `main`, aplicar los cambios funcionales con `git cherry-pick` (excluyendo cualquier archivo de identidad/marca) y mantener `lab/prod-sop` alineada con `deploy/regional-planning`.
