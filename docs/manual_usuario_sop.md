# Manual Operativo Base S&OP — Regional Planning (Clúster 6 Fincas)

> **Versión:** 4.0 · **Documento listo para exportación a PDF** (encabezados jerárquicos, tablas y pasos numerados).
> **Nota:** **Regional Planning** es un perfil/vista configurable del clúster de 6 fincas (multi-cultivo) sobre la plataforma, sin titularidad de marca sobre el motor base **TerraPlan**.

---

## 1. Propósito, alcance y roles (RBAC)

Este manual describe los flujos operativos estándar del sistema S&OP sobre SQLite SSOT (`data/planeacion.db`), aplicables tanto al perfil **TerraPlan** como al perfil white-label de **Clúster Regional (6 fincas, multi-cultivo: rosa, clavel, statice, etc.)**.

| Rol | Permisos clave | Restricciones |
| :--- | :--- | :--- |
| **Operador** | Consulta de tableros (`M01`–`M04`), carga de recepción diaria y consulta de actas. | Sin acceso a respaldo/restauración SQLite, gestión de usuarios ni parametrización crítica (`403 Forbidden`). |
| **Planeador** | Todo lo de Operador + ajustes de demanda/MVA, nivelación, corrección histórica y cierre de enraizamiento. | No puede sobrescribir semanas con estado `SELLADO_SABADO` ni reabrir una semana `W` si `W+1` ya está aprobada. |
| **Admin** | Control total + parametrización (`/api/parametrizacion/*`), usuarios/RBAC y respaldo/restauración de base de datos. | Toda mutación administrativa queda registrada en `auditoria_eventos_sop`. |

---

## 2. Flujo 1 — Planeación S&OP (52 semanas, 13 semanas y MVA)

1. **Verificación de línea base y sede (`M01` / `M04`):**
   - Confirmar que el horizonte de `52` semanas y el corto plazo de `13` semanas utilicen el calendario ISO unificado (incluyendo corte de domingo).
   - Revisar la capacidad comercial en camas físicas y área productiva (`62,212.0 m²` vía `SedeConfig`), manteniendo el bloque `INV` separado de la base comercial.
2. **Calibración y fenología (`M02` / `M09`):**
   - Ejecutar calibración `WAPE` / `Bias` y desplazamiento térmico GDD antes de emitir pedidos de material vegetal (`MVA`).
   - Revisar que los overrides manuales conserven marca de origen y registro en auditoría.
3. **Generación y exportación ERP:**
   - Generar el plan de pedido MVA en `pedido-mva` y validar la vista previa / exportación Excel (`openpyxl`) sin discrepancias de redondeo entero.
4. **Cierre semanal (`SELLADO_SABADO`):**
   - Al aprobar y sellar la semana en `actas`, el snapshot queda inmutable; cualquier intento posterior de upsert PER4 sobre semana `SELLADO_SABADO` es bloqueado por el servidor.

---

## 3. Flujo 2 — Recepción Diaria y Enraizamiento

1. **Carga de reporte de recepción (`corte-diario`):**
   - Subir el archivo de recepción diaria (`.xls`/`.xlsx`), validando formato de columnas `Bloque`, `Variedad`, `Cama Id` (si es granular) y fechas `YYYY/MM/DD`.
   - El servicio pre-agrega duplicados intra-archivo, normaliza bloques y camas contra `maestro_camas_fisicas` y registra la ingesta en `ingestas_manifest`.
2. **Ejecución y aprobación de enraizamiento (`enraizamiento`):**
   - Registrar inventario de recepción y ejecución real; ante cualquier error de SQLite se ejecuta `rollback()` automático sin retornos falsos de éxito.
   - Al aprobar la ejecución semanal, el descuento de inventario, la creación de `CierreEnraizamiento` y el rollover de `Stock_Cuarto_Frio` a `W+1` corren en una única transacción ACID.
   - La reapertura de una semana aprobada `W` está bloqueada si `W+1` ya se encuentra aprobada.

---

## 4. Flujo 3 — Conciliación PER4 vs. Recepción Real

1. **Conciliación automática / manual:**
   - Comparar los tallos proyectados PER4 contra la recepción real consolidada (`recepcion_diaria_poscosecha` / `recepcion_diaria_cama`).
   - Verificar que las semanas selladas (`SELLADO_SABADO`) permanezcan inmutables y que los ajustes queden únicamente en semanas abiertas.
2. **Invalidación reactiva de caché:**
   - Tras `commit()` de recepción o conciliación, el backend invalida las cachés S&OP para reflejar los totales actualizados en `dashboard-sop` y `capacidad-ocupacion`.

---

## 5. Flujo 4 — Respaldo, Restauración y Rollback Operativo

1. **Respaldo previo obligatorio:**
   - Descargar respaldo desde Administración (`GET /api/parametrizacion/backup/download`, solo **Admin**) o verificar el respaldo congelado de referencia (`backups/planeacion_pre_audit_20261223.db`).
2. **Restauración controlada en UI (`POST /api/parametrizacion/backup/restore`):**
   - Solo disponible para **Admin**. El sistema cierra conexiones activas (`engine.dispose()`), valida integridad estructural de las tablas esenciales, reemplaza la base, invalida sesiones activas (`invalidate_session_jti`) y registra el evento en `auditoria_eventos_sop`.
3. **Rollback de emergencia por CLI / Tag Git:**
   - Detener el servidor Uvicorn antes de manipular archivos `.db`.
   - Restaurar el código al punto de control `git checkout pre-audit-sop-2026-12` si se requiere reversión de versión.
   - Verificar integridad posterior con SQLite de solo lectura: `PRAGMA integrity_check` (`ok`) y `PRAGMA foreign_key_check` (`0` filas).

---

## 6. Configuración White-Label del Clúster (6 Fincas, Multi-Cultivo)

Para desplegar la plataforma con el perfil **Regional Planning** (sin logos propietarios ni titularidad de marca sobre el motor base **TerraPlan**):

```env
SOP_BRAND_PROFILE=regional_planning
SOP_BRAND_NAME=Regional Planning
SOP_APP_TITLE=Regional Planning
SOP_APP_SUBTITLE=Planeación S&OP · Clúster 6 Fincas (Rosa, Clavel, Statice)
SOP_BRAND_MONOGRAM=RP
SOP_BRAND_PALETTE=cluster-agro
SOP_CLUSTER_FINCAS=6
SOP_CLUSTER_CULTIVOS=Rosa,Clavel,Statice,Gypsophila,Crisantemo
```
