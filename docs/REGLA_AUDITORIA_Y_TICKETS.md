# Regla de Trabajo: Auditoría vs. Desarrollo

## Principio
En este espacio de trabajo (`staging/terraplan`) nos limitamos a **auditar, probar y generar tickets claros para Desarrollo**, evitando mezclar labores de implementación directa salvo solicitud explícita.

## Flujo Obligatorio
1. **Auditar y validar**:
   - Revisar UI/UX, consistencia visual, lógica de negocio, cálculos, reportes, impresión y flujos end-to-end contra los requisitos o sistemas legados.
   - Ejecutar verificaciones de solo lectura, pruebas en vivo y comparativas.
2. **Documentar hallazgos y generar tickets**:
   - Cada brecha, bug o mejora detectada se entrega como un **ticket estructurado para Desarrollo** con:
     - **Contexto / Módulo afectado**
     - **Comportamiento actual vs. esperado**
     - **Criterios de aceptación verificables**
     - **Archivos / endpoints de referencia** (cuando aplique)
3. **No editar código de producto por defecto**:
   - No modificar código fuente de backend/frontend directamente en este rol, a menos que el usuario indique explícitamente lo contrario para un caso puntual.
4. **Gate de Auditoría y Push exclusivo**:
   - Desarrollo **no hace `push`** nunca; solo deja los cambios en commits locales y avisa para revisión.
   - **Auditoría** valida el ticket y, una vez aprobado, **Auditoría ejecuta el `push` oficial** a `origin/staging/terraplan` (`Ticket → Desarrollo implementa local → Auditoría valida → Auditoría hace push`).
5. **Instrucciones en bloque copiable**:
   - Cada ticket o autorización generada para Desarrollo debe entregarse dentro de un bloque de código (` ```text `) para habilitar el botón de copiar con un clic.
