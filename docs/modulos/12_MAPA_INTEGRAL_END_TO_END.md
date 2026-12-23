# 12 · Mapa Integral End-to-End — TerraPlan S&OP

Este documento conecta de extremo a extremo el flujo de datos, cálculos y dependencias entre los 11 módulos de **TerraPlan S&OP** sobre la SSOT `data/planeacion.db`.

---

## 1. Flujo Integral de Datos y Decisiones

```mermaid
flowchart LR
    ETL["Canales ETL / Staging<br/>(siembra_activa.xlsx, Recepción .xls,<br/>Piloto .xlsx, Plan .xlsx, Presupuesto)"] -->|"SHA-256 ingestas_manifest<br/>+ Transacciones ACID"| DB[("SQLite SSOT<br/>data/planeacion.db<br/>(Modo WAL)")]

    DB --> M08["08 · Curvas Fenológicas<br/>c1..c15 dinámicas, GDD, Pareto"]
    DB --> M04["04 · Capacidad & Ocupación<br/>Comercial vs INV, Bloque 07, Cédulas"]
    DB --> M10["10 · Configuración Finca<br/>Sede, cap_cama, Gobernanza, Tema"]

    M08 -->|"Curvas + Pulso GDD"| M03["03 · Calibración & Precisión<br/>WAPE, Bias, PER4, Camas Piloto"]
    M10 -->|"cap_cama, tolerancia 1.15,<br/>temporadas, ciclos"| MVA["Motor 3 Tramos MVA<br/>T1 Campo · T2 Enr. · T3 Plan"]
    M04 -->|"Exclusión INV del techo"| MVA
    DB --> MVA

    MVA --> M01["01 · Resumen Ejecutivo<br/>Oferta vs Plan vs Presupuesto, YTD m²"]
    MVA --> M02["02 · Balance Oferta vs Plan<br/>IBCS, Brechas SKU, Plantillas PER13/52"]
    MVA --> M05["05 · Enraizamiento<br/>Múltiplos 5200, Nivelación Diaria, MO"]
    MVA --> M06["06 · Abastecimiento MVA<br/>Mensual, Extemporáneo, Cancelaciones, ERP"]
    MVA --> M07["07 · Cosecha & Corte Diario<br/>Biológico 6D/5D, Festivos, Temporadas"]

    M09["09 · Plan Maestro & MVA<br/>Upload -> Contrapropuesta -> Guardar<br/>+ Matriz MVA 100%"] -->|"Actualiza plan_aprobado<br/>y distribucion_mva"| DB

    M11["11 · Usuarios & Roles<br/>RBAC, session_jti, Auditoría"] -->|"Permisos & Actor"| DB
    DB -->|"invalidate_all_sop_caches()"| M01
```

---

## 2. Índice Maestro de Documentación (`docs/modulos/`)

| # | Documento | Módulo Oficial | Router Principal |
|---|---|---|---|
| `00` | [00_ARQUITECTURA_SSOT_Y_CONTRATOS.md](./00_ARQUITECTURA_SSOT_Y_CONTRATOS.md) | Transversal (SSOT, RBAC, V2, Caché) | `api/main.py` |
| `01` | [01_RESUMEN_EJECUTIVO.md](./01_RESUMEN_EJECUTIVO.md) | **Resumen Ejecutivo** | `m01_m03_router.py` (`/api/m01/dashboard`) |
| `02` | [02_BALANCE_OFERTA_VS_PLAN.md](./02_BALANCE_OFERTA_VS_PLAN.md) | **Balance Oferta vs Plan de Producción** | `m01_m03_router.py` (`/api/m03/*`) |
| `03` | [03_CALIBRACION_Y_PRECISION.md](./03_CALIBRACION_Y_PRECISION.md) | **Calibración & Precisión** | `m01_m03_router.py` (`/api/m02/*`) |
| `04` | [04_CAPACIDAD_Y_OCUPACION.md](./04_CAPACIDAD_Y_OCUPACION.md) | **Capacidad & Ocupación** | `capacidad_router.py` (`/api/capacidad/*`) |
| `05` | [05_ENRAIZAMIENTO.md](./05_ENRAIZAMIENTO.md) | **Enraizamiento** | `enraizamiento_router.py` (`/api/enraizamiento/*`) |
| `06` | [06_ABASTECIMIENTO_MVA.md](./06_ABASTECIMIENTO_MVA.md) | **Abastecimiento MVA** | `pedido_mva_router.py` (`/api/pedido-mva/*`) |
| `07` | [07_COSECHA_Y_CORTE_DIARIO.md](./07_COSECHA_Y_CORTE_DIARIO.md) | **Cosecha & Corte Diario** | `corte_curvas_actas_router.py` (`/api/corte-diario*`) |
| `08` | [08_CURVAS_FENOLOGICAS.md](./08_CURVAS_FENOLOGICAS.md) | **Curvas Fenológicas** | `corte_curvas_actas_router.py` (`/api/curvas*`) |
| `09` | [09_PLAN_MAESTRO_Y_MVA.md](./09_PLAN_MAESTRO_Y_MVA.md) | **Plan Maestro & MVA** | `corte_curvas_actas_router.py` (`/api/actas*`) |
| `10` | [10_CONFIGURACION_FINCA.md](./10_CONFIGURACION_FINCA.md) | **Configuración Finca** | `admin_router.py` (`/api/parametrizacion*`, `/api/brand`) |
| `11` | [11_USUARIOS_Y_ROLES.md](./11_USUARIOS_Y_ROLES.md) | **Usuarios & Roles** | `admin_router.py` (`/api/usuarios*`) |
| `12` | [12_MAPA_INTEGRAL_END_TO_END.md](./12_MAPA_INTEGRAL_END_TO_END.md) | **Mapa Integral End-to-End** | Todos |

---

## 3. Reglas Inviolables de Mantenimiento ("No Romper")
1. **Capa API delgada:** 0 SQL directo y 0 lógica de negocio duplicada en `api/routers/*`.
2. **SSOT única:** `data/planeacion.db` en modo `WAL`; toda consulta lee de SQLite y toda ingesta registra `sha256` / transacciones ACID.
3. **Política `INV`:** incluida en oferta biológica (`included_in_supply_forecast: true`), excluida del techo comercial de camas (`excluded_from_commercial_cap: true`).
4. **Conciliación M01 ↔ M03:** mantener el tope `tolerancia_sobrecupo_pct` (`1.15`) tanto en `obtener_serie_plan_maestro_52w` como en `get_m03_brechas`.
5. **Contratos aditivos V2:** conservar `goal_lines`, `inv_policy`, `plan_header`, `semantic_role`, `ibcs_tier` y hoja `_meta` en `.xlsx` sin eliminar campos legacy.
6. **Bus de caché:** toda mutación persistente debe llamar a `invalidate_all_sop_caches()` (o `invalidate_admin_caches()` para cuentas/RBAC).
