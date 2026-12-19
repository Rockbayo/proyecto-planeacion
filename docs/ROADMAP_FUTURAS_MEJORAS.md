# Roadmap de Ideas y Desarrollos Futuros — TerraPlan S&OP

Documento vivo para registrar ideas estratégicas, comerciales y mejoras técnicas identificadas durante la evolución de la plataforma, listas para priorizar en próximos ciclos de desarrollo.

---

## 1. Arquitectura Multi-Finca (Cluster) y Multi-Cliente

### 1.1 Modo Cluster (Múltiples fincas paralelas bajo una misma gerencia)
- **Objetivo:** Permitir que un gerente general administre varias fincas **en paralelo** desde un único acceso, comparando desempeño individual y consolidado del cluster.
- **Jerarquía real:** El nivel superior es el **Cluster / Grupo Empresarial** (`BrandConfig` corporativo del grupo o gerente). **Jardines de Chía (`CH`)** es una finca/sede más al mismo nivel paralelo que cualquier otra finca nueva que se cree (ej. `CH`, `F2`, `F3`...), nunca subordinada una debajo de otra.
- **Base ya existente:** `SedeConfig` (`config_models.py`), `Usuario.sede_codigo` (`models.py`), creación/selección de sedes paralelas en *Configuración Finca* (`admin_router.py`) y señal `sedeId` (`sop-api.service.ts`).
- **Estado:**
  - **[COMPLETADO] Paso 1 — Jerarquía superior:** `TenantBrandConfig.nombre_comercial` movido a **`Gerencia General (Regional)`**, dejando a **Jardines de Chía (`CH`)** como una finca/sede paralela en `SedeConfig`.
  - **[PROGRAMADO PARA EL LUNES] Paso 2 — Separación operativa Multi-Finca:**
    1. Agregar columna `sede_codigo` / `finca_codigo` a las tablas operativas (`ubicaciones`, `siembras`, `plan_aprobado`, `pedidos_consolidados`, `ejecucion_enraizamiento`, `recepcion_diaria_poscosecha`, `datalake_ejecuciones`), asignando los registros actuales a `CH`.
    2. Selector global en el Topbar para roles globales (**Super Admin / Gerencia**) con opción **`Todas (Consolidado Regional)`** o finca individual (`CH`, `F2`, `F3`...).
    3. Propagar el filtro `sede_id` (o `ALL`) en servicios/routers y agregar comparativa finca vs. finca en **Resumen Ejecutivo** y **Capacidad y Ocupación**.

### 1.2 Despliegue Multi-Cliente (Empresas independientes)
- **Objetivo:** Ofrecer **TerraPlan S&OP** a nuevos clientes y cultivos (ej. cultivo de vainilla, berries, etc.) sin encasillar la plataforma a floricultura.
- **Estrategia:** Mantener aislamiento estricto mediante instancias independientes (`planeacion.db` propia por cliente) aprovechando el sistema **Identidad y Marca (White-Label)** para configurar razón social, logo y unidades de dominio (*Lote / Planta / Vaina* o *Cama / Esqueje / Tallo*).

---

## 2. Identidad de Marca y Material Comercial (TerraPlan S&OP)

- **Identidad definida:** **TerraPlan S&OP — by INGOR Engineering**.
- **Paleta oficial implementada en plataforma:**
  - **Modo Claro (Editorial / Gerencia):** Lienzo piedra `#F6F7F5`, tarjetas `#FFFFFF`, Sidebar Verde Bosque Profundo `#0B2922`, primario `#0E9F6E`.
  - **Modo Oscuro (Operación diaria):** Carbón Neutro `#09090B`, tarjetas `#121316`, primario Esmeralda `#10B981`, acento firma Terracota `#EA580C`.
- **Pendiente:**
  1. Finalizar diseño de brochure comercial multipropósito (agroindustria de precisión, enfocado inicialmente a cultivo de vainilla / gerencia agrícola) usando capturas reales de la plataforma en Modo Claro Editorial y Modo Oscuro Carbón.
  2. Consolidar logotipo oficial definitivo con firma *by INGOR Engineering* y cargarlo en **Identidad y Marca** (también se refleja automáticamente en la marca de agua del lienzo).

---

## 3. Mejoras Técnicas y UX (Backlog)

### 3.1 Enraizamiento — Disponibilidad y Liberación de Camas
- **Contexto:** Actualmente `Balance_Disponibilidad_3d` calcula rotación pura partiendo de `0` camas libres iniciales (`camas liberadas - camas requeridas`).
- **Mejora futura:** Evaluar incorporar el saldo inicial real de camas vacías actuales en campo para que el indicador refleje disponibilidad física total (además de la rotación semanal).

### 3.2 Limpieza y Optimización Adicional (Frontend y Backend)
- **Frontend:**
  - Adoptar progresivamente los helpers compartidos ya creados en `core/utils/formatters.ts` (`downloadBlob`, `downloadCsv`, `isNum`) en los componentes que aún tienen su lógica local de descarga CSV/Excel.
  - Depurar reglas CSS locales repetidas en los componentes de `features/` que ya viven en `styles.scss` (`.subtabs-wrap`, `.subtabs-bar`, `.tab-tools`, `.scroll-body`, `.compact-tbl`, `.loading-box`).
  - Optimizar frecuencia del heartbeat de sesión en `apex-shell.component.ts` (ej. de `10s` a `60s` si se busca reducir tráfico en despliegues con muchos usuarios simultáneos).
- **Backend:**
  - En `api/routers/m01_m03_router.py`: unificar la doble lectura de `obtener_serie_plan_maestro_52w` en `get_m03_balance` y delegar consultas directas de `snapshots_proyeccion_per4` a `SnapshotsRepository`.
  - Unificar el helper de filtrado de cédulas en `capacidad_router.py` y el helper `_preparar_plan_vs_forecast` en `pedido_mva_service.py`.
  - Evaluar retiro de modelos SQLAlchemy sin uso (`FastTrackMVA`, `RegistroCorte`, `RegistroPerdida` en `app/models/models.py`) cuando se ejecute una migración formal de esquema.
- **Empaquetado a Producción:**
  - Excluir `legacy_v1_streamlit.zip` del paquete/contenedor productivo.
