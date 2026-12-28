# Hoja de Ruta — Arquitectura Multi-Finca (BD por Finca + Ciclo Corto / Perenne)

- **Fecha:** 2026-12-28
- **Rama base:** `deploy/regional-planning`
- **Estado:** **Fases 1–5 implementadas y verificadas** (Multi-BD aislada + Cachés TTL particionadas + `finca_grupo`/`mixto`/perenne + `/api/cluster/resumen` + desacoplamiento `CH` + Fase 5 Lotes 1–5: `granularidad_curva`/`temp_base_gdd`/`pct_fase_vegetativa`, motor perenne/mixto, `EventoCapacidadSede` CRUD, UI adaptativa y validación E2E 3 perfiles).
- **Principio rector:** **Cada finca tiene su propia base de datos SQLite** (`data/fincas/<SEDE>/planeacion.db`), porque manejan productos diferentes, variedades distintas y lógicas agronómicas diferentes (cultivos de **ciclo corto** vs. cultivos **perennes**).

---

## Por qué BD separada por Finca (en vez de `sede_codigo` en una sola BD)
1. **Aislamiento total:** cada finca conserva sus propias variedades, bloques/camas, curvas, historial, presupuestos, parámetros climáticos y planes sin mezclar registros ni requerir `sede_codigo` en 25+ tablas.
2. **Lógicas de cultivo independientes:** permite que una finca opere con motor de **ciclo corto** (ej. crisantemo: enraizamiento → siembra → cosecha → arranque → 3 días prep.) y otra con motor **perenne** (plantación estable, podas/picos o cosecha continua sin arranque semanal).
3. **Portabilidad y backups:** respaldar, restaurar o migrar una finca equivale a copiar su propio archivo `.db` sin afectar a las demás.

---

## Arquitectura Objetivo

### 1. Capa Corporativa / Cluster (`data/cluster.db` o registro maestro)
Contiene únicamente lo transversal al grupo:
- **Fincas (`SedeConfig`):** código (`CH`, `F2`, ...), nombre, ruta de su BD, **tipo de cultivo / motor (`ciclo_corto` | `perenne`)**, especie y unidades (`EspecieCultivoConfig`).
- **Usuarios y RBAC (`Usuario`, `RolPermiso`):** autenticación única con lista de fincas autorizadas (`sede_codigo` o acceso global `ALL`).
- **Identidad corporativa (`TenantBrandConfig`):** branding de gerencia y paleta por defecto.

### 2. Capa Operativa por Finca (`data/fincas/<SEDE>/planeacion.db`)
Cada finca tiene su esquema operativo completo e independiente:
- Infraestructura (`ubicaciones`, `capacidad_bloques`, `sedes_config` local), `variedades`, `siembras`, `historico_curvas`, `clima_diario_sede`, `plan_aprobado`, `pedidos_consolidados`, `recepcion_diaria_*`, `presupuesto_produccion`, etc.
- **`get_db` dinámico por `sede_id`:** en FastAPI, un resolver de sesiones por finca mantiene un diccionario de engines/SessionLocal por `sede_id` (validado contra permisos del usuario), y todas las cachés TTL en memoria se particionan por `sede_id`.

### 3. Abstracción de Motor por Tipo de Cultivo (`ciclo_corto` vs. `perenne`)
- **Motor `ciclo_corto` (actual, ej. `CH`):** rotación en camas, plano de enraizamiento (`W-3` / `W+3`), arranques y `DIAS_PREPARACION_CAMA = 3`.
- **Motor `perenne` (nuevo perfil para fincas perennes):** camas/lotes permanentes sin arranque ni plano de enraizamiento de esqueje semanal; proyección por curvas de flujo/poda, edad de planta y productividad continua por m²/año.
- La UI oculta o adapta módulos que no aplican al perfil de la finca activa (ej. en finca perenne no se muestra *Enraizamiento W+3* ni *Arranques*).

### 4. Selector Global y Consolidado Gerencial (`ALL`)
- **Topbar:** selector de finca para usuarios globales; al cambiar de finca, cambia el `sede_id` activo y recarga los datos desde la `.db` de esa finca.
- **Modo `Todas (Consolidado)`:** solo lectura; consulta en paralelo un resumen ligero de cada `.db` autorizada (área productiva, ocupación %, cumplimiento de plan/presupuesto) para comparativa lado a lado sin mezclar tablas operativas.

### 5. Requerimientos Adicionales Incorporados para Fase 2
- **Fincas multi-producto y mixtas (`ciclo_corto` + `perenne` en la misma sede):** agregar `tipo_ciclo` (`ciclo_corto` | `perenne`) por producto/especie en `EspecieCultivoConfig` (y soportar `mixto` en `SedeConfig.tipo_cultivo`), de modo que dentro de una misma finca puedan convivir cultivos de ciclo corto y cultivos perennes con su propia lógica fenológica.
- **Fincas con más de una sede física (`Finca -> N Sedes`):** agregar campo padre `finca_nombre` (o `finca_grupo`) en `SedeConfig` manteniendo una BD SQLite aislada por cada sede (por su municipio/clima Open-Meteo, bloques y siembras propios), permitiendo filtrar o consolidar tanto por **Sede**, por **Finca** (agrupando sus sedes) y por **Clúster completo**.
