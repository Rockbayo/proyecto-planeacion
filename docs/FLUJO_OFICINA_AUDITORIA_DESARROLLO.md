# Flujo de Trabajo: Oficina · Auditoría · Desarrollo

Este documento define las responsabilidades, ramas y pasos operativos entre los tres frentes de trabajo para evitar duplicidad de tareas, olvidos de sincronización o preguntas repetitivas.

---

## 1. Roles y Responsabilidades

| Frente | Rama principal | Qué hace | Qué NO hace |
| :--- | :--- | :--- | :--- |
| **Oficina** (Laboratorio & Negocio) | `deploy/regional-planning` (o `laboratorio/`) | • Pruebas de negocio con datos reales.<br>• Relevamientos funcionales de herramientas legadas (ej. PowerApps `GestionPilotos`, Excel).<br>• Ajustes rápidos de laboratorio/RP.<br>• **Regla clave:** si ajusta lógica del motor **Crisantemo (`CH`)**, debe avisar para portarla a `staging/terraplan`. | • No aprueba pushes a `staging/terraplan`.<br>• No salta el gate de Auditoría. |
| **Auditoría** (QA & Arquitectura) | `staging/terraplan` | • Audita entregables en vivo (lógica, `pytest`, UI/UX, `gapPx === 12px`, `docHasVScroll === false`, `check_ui_consistency.py`, `ng build`).<br>• Contrasta relevamientos de Oficina vs. la plataforma.<br>• Redacta tickets en [TICKETS_DESARROLLO.md](./TICKETS_DESARROLLO.md) con instrucción en bloque `text` copiable.<br>• **Única responsable de ejecutar `git push`** en `staging/terraplan` (y coordinar sync a `deploy/regional-planning`). | • No edita código de producto directamente por defecto (salvo solicitud explícita o `cherry-pick` puntual autorizado). |
| **Desarrollo** (Implementación) | `staging/terraplan` | • Hace `git pull` antes de empezar.<br>• Implementa los tickets asignados de `docs/TICKETS_DESARROLLO.md`.<br>• Ejecuta `pytest`, `check_ui_consistency.py` y `ng build --configuration production` (`0` errores, `0` advertencias).<br>• Hace **commit local** y avisa para auditoría. | • **Nunca hace `git push`** directo sin aprobación de Auditoría.<br>• No cambia alcance fuera del ticket. |

---

## 2. Ciclo Operativo Estándar

```mermaid
flowchart LR
    O["Oficina (Exploración / Lab / Negocio)"] -->|"Sube relevamiento o ajuste CH"| A["Auditoría (staging/terraplan)"]
    A -->|"Genera ticket + bloque copiable"| D["Desarrollo (Implementa + Commit local)"]
    D -->|"Avisa entrega lista"| A
    A -->|"Valida (pytest + UI + build) y hace git push"| R["origin/staging/terraplan"]
    R -->|"Sync aprobado cuando aplique"| RP["origin/deploy/regional-planning"]
```

### Paso a paso resumido
1. **Oficina** explora o detecta una mejora/necesidad (en `deploy/regional-planning` o en operación) y la sube o la reporta.
2. **Auditoría** revisa el hallazgo (o el commit de Oficina), verifica si aplica a `CH` y redacta el ticket en [TICKETS_DESARROLLO.md](./TICKETS_DESARROLLO.md), entregando una instrucción corta en bloque `text` para copiar.
3. El usuario copia esa instrucción y se la pasa a **Desarrollo**.
4. **Desarrollo** hace `git pull`, implementa, valida pruebas/build, guarda **commit local** (sin `push`) y avisa que terminó.
5. El usuario avisa a **Auditoría** (`"listo para auditoría"`).
6. **Auditoría** prueba en vivo/backend:
   - Si falta algo → deja hallazgo en el ticket y entrega nueva instrucción copiable a Desarrollo.
   - Si todo pasa → marca el ticket `Aprobado` y **Auditoría ejecuta `git push`**.

---

## 3. Reglas Complementarias Vigentes

1. **Fuente única de verdad de Crisantemo (`CH`):** `staging/terraplan` es la rama maestra del cierre de Crisantemo (`CH`). Cualquier mejora de motor `CH` hecha en Oficina se integra en `staging/terraplan` (`cherry-pick` o ticket) para evitar deriva entre ramas.
2. **Ramas por producto:** Ver [FLUJO_RAMAS_Y_MARCA.md](./FLUJO_RAMAS_Y_MARCA.md). Mientras no se cierre `CH`, las rondas de Auditoría y Desarrollo se mantienen 100% enfocadas en Crisantemo (`CH`); otros cultivos/sedes esperan su rama dedicada.
3. **Regla de tickets y push:** Ver [REGLA_AUDITORIA_Y_TICKETS.md](./REGLA_AUDITORIA_Y_TICKETS.md).
