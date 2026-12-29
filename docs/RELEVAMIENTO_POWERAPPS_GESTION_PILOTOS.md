# Relevamiento Funcional PowerApps — `GestionPilotos` (v1.0)

> Copia archivada desde `origin/deploy/regional-planning:laboratorio/relevamiento_powerapps_gestion_pilotos.md` para referencia de Auditoría y Desarrollo al abordar el módulo móvil (`/movil`) y la APK Android.

- **Fecha de relevamiento:** 2026-12-29
- **Fuente:** PowerApps Studio (`GestionPilotos`, modo solo lectura vía agente de navegador en Oficina)
- **Propósito:** Referencia técnica y funcional para que **Auditoría** revise y **Desarrollo** replique la lógica operativa dentro del módulo móvil (`/movil`) / APK de la plataforma.

---

## 1. Arquitectura General y Fuentes de Datos

- **Pantalla inicial (`StartScreen`):** `P_Login`
- **Catálogos SharePoint (9):** `Bloques`, `Camas`, `Causas`, `OperariosAutorizados`, `Productos`, `Ramos`, `Tallos`, `Valdes`, `Variedades`
- **Listas transaccionales (3):** `CapturaCiclos` (ciclos/siembras activas), `RegistroCortes` (cosecha por corte), `RegistroPerdidas` (causas de pérdida)
- **Variables globales clave:** `gblRegistroSeleccionado`, `gblUsuarioLogueado`, `varMostrarConfirmarEliminar`, `varMostrarConfirmarFinalizar`, `varUsuarioDefault`
- **Colección local en `P_Cortes`:** `colConteosCama` (acumulador temporal de conteos antes de guardar en `RegistroCortes`)

---

## 2. Pantallas, Campos y Lógica de Negocio

### 2.1 `P_Login` — Autenticación
- **Campos:** `txtUsuario` (`Usuario`), `txtPIN` (`PIN` numérico).
- **Acción `btnIngresar` (`OnSelect`):**
  - Busca coincidencia en `OperariosAutorizados` (`Usuario = txtUsuario.Text And PIN = Value(txtPIN.Text)`).
  - Si existe, guarda en `gblUsuarioLogueado` y navega a `P_Inicio`; si no, muestra notificación de error.

### 2.2 `P_Inicio` — Gestión Pilotos (Listado de Ciclos Activos)
- **`OnVisible`:** `Refresh(CapturaCiclos)` y `Refresh(RegistroCortes)`.
- **Búsqueda (`txtBuscar`):** filtra `CapturaCiclos` con `Estado.Value = "Activo"` por coincidencia en `Bloque.Value`, `Cama.Value` o `Variedad.Value`.
- **Tarjetas (`galCiclos`):** muestran `Bloque`, `Cama`, `Lado`, `Variedad`, `FechaSiembra`, `Plantas`, `FechaDesbotone` y `FechaInicio`.
- **Acciones por fila:**
  1. **Crear (`iconNuevoCiclo` `+`):** `NewForm(formCrearSiembra)` → `P_CrearSiembra`.
  2. **Editar (`iconEditar`):** fija `gblRegistroSeleccionado` → `P_EditarSiembra`.
  3. **Cortes (`iconCortes`):** fija `gblRegistroSeleccionado` → `P_Cortes`.
  4. **Pérdidas (`iconCausas`):** fija `gblRegistroSeleccionado` → `P_Causas`.
  5. **Finalizar ciclo (`iconFinalizarCiclo`):** abre modal de confirmación → `Patch(CapturaCiclos, gblRegistroSeleccionado, {Estado: {Value: "Terminado"}})`.
  6. **Eliminar (`iconEliminar`):** abre modal de confirmación → borrado en cascada (`RemoveIf(RegistroPerdidas, ID_Ciclo.Id = ...)`, `RemoveIf(RegistroCortes, ID_Ciclo.Id = ...)` y eliminación del ciclo en `CapturaCiclos`).

### 2.3 `P_CrearSiembra` — Crear Nuevo Ciclo
- **Formulario (`formCrearSiembra` sobre `CapturaCiclos`):**
  - Campos requeridos (`*`): `Producto`, `Bloque`, `Cama`, `Lado`, `Variedad`, `FechaSiembra`, `NumeroPlantas`, `DensidadSiembra` (default `"87"`).
  - Guardar (`✓`): `SubmitForm(formCrearSiembra)`.

### 2.4 `P_EditarSiembra` — Editar Ciclo
- **Formulario (`formEditarSiembra` sobre `CapturaCiclos`):**
  - Campos requeridos (`*`): `Bloque`, `Cama`, `Lado`, `Variedad`, `FechaSiembra`, `NumeroPlantas`, `DensidadSiembra`.
  - Campos opcionales: `FechaDesbotone`, `FechaInicioProduccion`.

### 2.5 `P_Cortes` — Registro de Cortes
- **Contexto superior:** `"Bloque: ... - Cama: ... - Lado: ..."` y `"Último Corte Registrado: ..."`.
- **Captura por lotes (`colConteosCama`):**
  - Selectores: `cmbNumeroCorte`, `cmbValdes` (baldes), `cmbRamos`, `cmbTallos`.
  - Botón `+` (`iconAgregarConteo`): valida `!IsBlank(cmbNumeroCorte.Selected)` y `Value(...) > 0`, agrega a `colConteosCama` mostrando `V | R | T = subtotal` en `galConteos` (con opción de eliminar fila).
- **Guardado (`btnGuardarTotalCorte`):** suma `colConteosCama` (`lblTotalCorte`) y ejecuta `Patch(RegistroCortes, Defaults(RegistroCortes), ...)` vinculado a `ID_Ciclo`.

### 2.6 `P_Causas` — Registro de Pérdidas
- **Contexto superior:** `"Bloque: ... - Cama: ... - Lado: ..."`.
- **Captura:** `cmbCausa` + `txtCantidadCausa` + botón `+` (`iconAgregarCausa`), valida causa seleccionada y cantidad `> 0`, y ejecuta `Patch(RegistroPerdidas, Defaults(RegistroPerdidas), ...)`.
- **Listado (`galCausasRegistradas`):** `Filter(RegistroPerdidas, ID_Ciclo.Id = gblRegistroSeleccionado.ID)` con icono de eliminar por registro.

---

## 3. Brechas / Puntos a Replicar en `/movil` y APK (para Auditoría y Desarrollo)

1. **Autenticación ágil de operario:** soporte de usuario + PIN numérico corto para captura en campo.
2. **Ciclo completo de lotes piloto/campo:** crear ciclo (con `Producto` y `DensidadSiembra` default `87`), editar fechas fenológicas (`FechaDesbotone`, `FechaInicioProduccion`), finalizar (`Terminado`) y eliminar en cascada.
3. **Conteo de cosecha por Baldes × Ramos × Tallos (`colConteosCama`):** acumulador en pantalla por número de corte antes de confirmar el guardado total y visualización del último corte registrado.
4. **Registro inmediato de pérdidas por causa:** catálogo de causas + cantidad vinculada al ciclo activo.
