# Roadmap: Separación Oficina (MIPE & MO) vs. App Móvil (APK) + Permiso RBAC

> **Estado:** Especificación aprobada para implementación en `feat/terraplan-premium`.
> **Auditoría previa:** `MipeProPanelComponent` (`frontend-angular/src/app/features/campo-suite/mipe-pro-panel.component.ts`).

---

## 1. Resultado de Auditoría de `MipeProPanelComponent` (MIPE Pro)

El panel actual de MIPE en TerraPlan ya cubre de extremo a extremo la lógica del programa HTML de oficina del Director de Producción:

1. **Programación & Tanques (`tanques`):**
   - Constructor de mezcla con fecha/hora programada, bloque, edad del cultivo (sem), número de camas, volumen por cama (`L`), equipo, dirección, bombero y cálculo automático de volumen total de agua.
   - **Sugerencia LRU** (producto menos recientemente usado) y **alerta FRAC/IRAC** (`alerta_frac`) para evitar resistencia por repetición de grupo químico.
   - Generación de **Orden de Campo** imprimible (`imprimirOrdenCampo`) con hora de reentrada segura (`reentrada_segura_hora`) y cambio de estado (`PROGRAMADA` → `APLICADA` / `CANCELADA`).
2. **Orden de Almacén (`almacen`):**
   - Consolidación automática de insumos por producto comercial y código FRAC/IRAC para todas las órdenes en estado `PROGRAMADA`, filtrable por semana `YYYYWW` y exportable a `.xlsx`.
3. **Monitoreo Semanal (`monitoreo`):**
   - Registro y seguimiento semanal de incidencia/severidad fitosanitaria por bloque.
4. **Catálogo ICA & Rotación (`catalogo`):**
   - Maestro de productos comerciales, ingredientes activos, código FRAC/IRAC, dosis y periodo de reentrada (`PR(h)`).

**Conclusión técnica:** **No se requiere crear nuevos endpoints paralelos de MIPE.** El backend actual (`/api/campo/*`) ya soporta toda la lógica. El problema es de **mezcla de interfaz y permisos**: hoy `CampoSuiteComponent` aglomera en una sola vista la planeación de oficina del Director (`Mano de Obra` + `Planes Aspersión & MIPE`) y la captura operativa de campo (`Captura Móvil (Piloto & Corte)`).

---

## 2. Arquitectura Propuesta: Oficina vs. App Móvil (APK)

Separar la experiencia en dos superficies sobre los **mismos endpoints `/api/campo/*`** y la misma base de datos:

### A. Superficie Web — Oficina (`Director de Producción` / `Planeador`)
- **Módulo:** `Aspersión, MIPE & Labores` (ruta `/campo`, permiso `"Curvas e Índices (Campo)"` o `"Aspersión, MIPE & Labores"`).
- **Pestañas exclusivas de oficina:**
  1. `Planes Aspersión & MIPE` (`MipeProPanelComponent`: Programación & Tanques, Orden de Almacén `.xlsx`, Monitoreo Semanal, Catálogo ICA).
  2. `Mano de Obra (MO)` (requerimiento de jornales y programación semanal).
- **Sin aglomeración móvil:** Se retira la pestaña de `Captura Móvil` del flujo principal de escritorio (o queda solo como vista de supervisión/auditoría), dejando el espacio limpio para gestión de oficina.

### B. Superficie Móvil — App Móvil / Android APK (`Operario en Invernadero`)
- **Ruta dedicada:** `/movil` (layout mobile-first sin sidebar de S&OP, optimizado para pantalla táctil y uso como PWA / Capacitor Android APK).
- **4 flujos operativos permitidos en campo:**
  1. **Captura de Camas Piloto (QR + Offline):** Escaneo de QR de cama piloto, registro semanal de tallos/botones/estado fenológico, y cola local offline con sincronización automática al recuperar señal.
  2. **Check de Órdenes MIPE:** Visualización de órdenes `PROGRAMADA` del día por bloque, verificación de `reentrada_segura_hora`, y botón para marcar `APLICADA` al terminar la aspersión.
  3. **Lectura de Código de Barras / QR en Poscosecha (Corte Diario):** Escaneo rápido de etiquetas de producción (WF) que llegan del corte para registrar recepción/clasificación diaria.
  4. **Alerta Fitosanitaria Rápida:** Reporte puntual en invernadero (Bloque + Cama + Plaga/Enfermedad + Severidad) que alimenta directamente el `Monitoreo Semanal` del Director en oficina.

---

## 3. Permiso de Uso de APK desde `Usuarios & Roles` (RBAC)

El acceso a la aplicación móvil / APK se controla explícitamente desde la matriz de **Administración → Usuarios & Roles**:

1. **Backend (`app/core/auth.py` y `api/routers/admin_router.py`):**
   - Agregar el módulo `"App Móvil / Captura en Campo (APK)"` a `ALL_SOP_MODULES` (mismo listado que alimenta `modulos_disponibles` en `admin_router.py`).
   - Opcional recomendado: crear el rol predefinido `Operador Móvil (APK)` en `ROLE_PERMISSIONS` con **únicamente** `"App Móvil / Captura en Campo (APK)"`, de modo que por principio de mínimo privilegio un operario con APK no tenga acceso a balances S&OP, precios, ni administración.
   - Validar el permiso `"App Móvil / Captura en Campo (APK)"` en la autenticación móvil / endpoints de captura de campo desde APK (retornar `403 Forbidden` si el usuario no tiene el módulo asignado).
2. **Frontend (`usuarios.component.ts`, `auth.guard.ts`, `apex-shell.component.ts`):**
   - En **Usuarios & Roles**, el administrador puede activar o desactivar el check `"App Móvil / Captura en Campo (APK)"` por rol o usuario.
   - Al iniciar sesión: si el usuario **solo** tiene `"App Móvil / Captura en Campo (APK)"`, redirigir automáticamente a `/movil` y ocultar la navegación gerencial de S&OP en `apex-shell.component.ts` y `auth.guard.ts`.
   - Si el usuario intenta abrir `/movil` sin el permiso `"App Móvil / Captura en Campo (APK)"`, bloquear el acceso y mostrar aviso de permisos insuficientes.
