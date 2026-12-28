# Informe de Alcance Planificado — Fase 5 Multi-Finca y Multi-Cultivo

- **Fecha del informe:** 2026-12-28
- **Rama actual:** `deploy/regional-planning` (commit base local: `7c35c3c`)
- **Estado de sincronización:** Local está 14 commits por detrás de `origin/deploy/regional-planning` (sin `pull` ejecutado por solicitud de no modificar el entorno).
- **Documentos de referencia:** `laboratorio/hoja_ruta_multifinca.md`, `docs/DESACOPLAMIENTO_REGLAS_POR_SEDE_Y_CULTIVO.md`

---

## 1. Contexto: Qué ya quedó cubierto (Fases 1 a 4)

1. **Fase 1:** Aislamiento físico por finca/sede (`data/fincas/<SEDE>/planeacion.db`), sesión SQLAlchemy dinámica por `sede_id`, cachés TTL particionadas por sede y suite inicial de aislamiento.
2. **Fase 2:** Jerarquía `finca_grupo` (`Finca -> N Sedes`) y soporte estructural para `tipo_cultivo` (`ciclo_corto`, `perenne`, `mixto`) en sede y especie.
3. **Fase 3:** Endpoint gerencial `/api/cluster/resumen` y primera adaptación de UI para el selector multi-finca y vista consolidada (`ALL`).
4. **Fase 4 (`7c35c3c`):** Desacoplamiento de reglas puntuales de `CH` (Jardines de Chía) en backend:
   - Baja de `Bloque 07` y reducciones de capacidad aisladas de nuevas sedes (`capacidad_service.py`, `ocupacion_service.py`).
   - `dias_preparacion_cama` por especie/sede (`corte_curvas_actas_router.py`).
   - Lectura de temporadas desde BD y eliminación del fallback forzado a `'Novelty'` (`mva_service.py`, `variedad_service.py`).

---

## 2. Qué estaba planeado para la Fase 5 (Alcance Exacto)

La **Fase 5** corresponde al **cierre funcional del motor Perenne/Mixto, parametrización completa de curvas/climatología/eventos por sede y adaptación integral de la UI y pruebas E2E**, con cinco frentes concretos:

### Frente 1 — Motor Agronómico `perenne` y `mixto` en Backend
- **Proyección continua para cultivos perennes:** implementar el cálculo de oferta/producción para especies `perenne` sin ciclo semanal de siembra-cosecha-arranque ni plano de enraizamiento (`W-3`/`W+3`), operando sobre plantación estable, edad de planta, eventos de poda/flujo y productividad continua por $m^2/\text{año}$.
- **Convivencia real en sedes `mixto`:** asegurar que dentro de una misma BD de sede coexistan especies `ciclo_corto` (con arranque y preparación de cama) y `perenne` (`dias_preparacion_cama = 0`, sin arranque), aplicando la lógica fenológica correspondiente por especie/lote.

### Frente 2 — Granularidad de Curvas (`diaria` | `semanal`) y Climatología por Sede
- **Curvas semanales además de diarias:** habilitar en `EspecieCultivoConfig` y en el motor de proyección/curvas el soporte nativo para cultivos cuya curva fenológica es semanal (ej. Vainilla, Aromáticas) sin forzar curvas diarias.
- **Desacoplamiento climático residual:** eliminar constantes fijas de Chía (`GDD_DIARIO_NORMAL_DEFAULT = 4.35`, proporciones `62% veg / 38% rep`) calculando el GDD normal promedio directamente desde `clima_diario_sede` de cada sede y leyendo `temp_base_gdd` y proporciones fenológicas desde la configuración de cada especie.

### Frente 3 — Gestión Data-Driven de Eventos de Capacidad por Sede
- Exponer en BD/API/UI el módulo de **Eventos de Capacidad Programados por Sede** (altas y bajas de camas/naves por bloque y semana), de modo que cualquier finca pueda registrar cambios futuros de infraestructura como datos configurables sin tocar código.

### Frente 4 — UI Adaptativa por Cultivo, Labores y Unidades de Dominio
- **Visibilidad adaptativa de módulos en Angular:** ocultar o adaptar pestañas y flujos que no apliquen a los cultivos activos de la sede (por ejemplo, ocultar *Enraizamiento W+3*, *Arranques* o *Desbotone* en fincas exclusivamente perennes).
- **Unidades y labores dinámicas:** propagar de extremo a extremo la unidad de medida de `EspecieCultivoConfig` (`tallos`, `kg`, `manojos`, `ramos`, `vainas`) y las labores configuradas (Desbotone, Arranque, Poda, Tutorado, Cosecha continua) en KPIs, tablas y exportaciones.

### Frente 5 — Validación E2E Multi-Finca / Multi-Cultivo
- Suite de pruebas E2E cubriendo al menos tres perfiles aislados en paralelo:
  1. Sede `ciclo_corto` (`CH` / Crisantemo).
  2. Sede `perenne` (ej. Vainilla o Aromáticas con curva semanal y unidad `kg`/`vainas`).
  3. Sede `mixto` (convivencia de ambos motores en una misma BD).
- Verificación de cero fugas de constantes de `CH`, integridad del consolidado `/api/cluster/resumen` y paridad visual en UI.

---

## 3. Nota de Sincronización Previa Antes de Ejecutar Fase 5

Antes de iniciar cualquier implementación de Fase 5 en esta rama, se deberá hacer `git pull origin deploy/regional-planning` (actualmente hay **14 commits** adelante en remoto con ajustes de auditoría, seguridad RBAC, comparativo por producto y desacoplamientos ya avanzados) para evitar reprocesos o conflictos.
