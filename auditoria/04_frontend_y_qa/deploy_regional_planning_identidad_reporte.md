# Reporte de Implementación — Rama `deploy/regional-planning` (Identidad Propia)

**Fecha:** 2026-12-24  
**Rama:** `deploy/regional-planning` (derivada de `main` en `47743a2`)  
**Objetivo:** Consolidar la identidad completa y autónoma de **Regional Planning** para el entorno de oficina/clúster, eliminando la marca comercial `TerraPlan`, los activos de `INGOR` y el selector de perfil visual en `Configuración Finca`, manteniendo `main` intacta como rama comercial de `TerraPlan`.

---

## 1. Identidad Visual y Logo Propio (`Regional Planning`)

- **Componente SVG propio:** [`rp-logo.component.ts`](file:///c:/Users/ingor/TerraPlan/proyecto-planeacion/frontend-angular/src/app/shared/rp-logo/rp-logo.component.ts) (`app-rp-logo`) con variantes `icon`, `compact` y `stacked`, emblema geométrico de clúster multi-finca (`#0F2E3D` -> `#1F6F8B`, nodos `#38BDF8` y `#2A9D8F`).
- **Título y Favicon:** [`index.html`](file:///c:/Users/ingor/TerraPlan/proyecto-planeacion/frontend-angular/src/index.html) actualizado a `Regional Planning — S&OP` con favicon SVG propio.
- **Shell y Sidebar:** [`apex-shell.component.ts`](file:///c:/Users/ingor/TerraPlan/proyecto-planeacion/frontend-angular/src/app/core/layout/apex-shell.component.ts) muestra `<app-rp-logo>` en el encabezado del sidebar (expandido y colapsado) y el pie `Regional Planning · Clúster 6 Fincas · S&OP` sin referencias a `TerraPlan` ni `INGOR`.
- **Login:** [`login.component.ts`](file:///c:/Users/ingor/TerraPlan/proyecto-planeacion/frontend-angular/src/app/features/login/login.component.ts) rediseñado con gradiente `cluster-agro`, `<app-rp-logo variant="icon">` en el panel editorial, `<app-rp-logo variant="stacked">` en la tarjeta de acceso y crédito `Acceso corporativo cifrado SSL · Regional Planning`.

## 2. Eliminación de Marca Comercial y Selector de Temas

- **Activos eliminados en esta rama:**
  - `frontend-angular/src/assets/brand/terraplan/` (`banner-hero.jpg`, `logo-primary.svg`, `mark-square-32.png`, `mark-square.png`)
  - `frontend-angular/src/assets/brand/ingor/` (`logo-engineering-dark.svg`, `logo-engineering-light.svg`, `mark-precision.png`, `mark-precision.svg`)
  - `frontend-angular/src/assets/ui/og-covers/terraplan-og.svg`
  - `frontend-angular/src/app/shared/terraplan-logo/terraplan-logo.component.ts`
- **Configuración Finca:** [`parametrizacion.component.ts`](file:///c:/Users/ingor/TerraPlan/proyecto-planeacion/frontend-angular/src/app/features/parametrizacion/parametrizacion.component.ts) ya no expone el selector `Perfil Visual de Marca` (`TerraPlan` vs. `Regional Planning`), la etiqueta `Acento INGOR bloqueado` ni la franja editorial `editorial-brand-strip`.
- **Backend y Estado Inicial:**
  - [`normalizers.py`](file:///c:/Users/ingor/TerraPlan/proyecto-planeacion/app/core/normalizers.py): `DEFAULT_BRAND_PROFILE = "regional_planning"`, `DEFAULT_PALETTE = "cluster-agro"` y `normalizar_brand_profile()` fijado a `"regional_planning"`.
  - [`sop-api.service.ts`](file:///c:/Users/ingor/TerraPlan/proyecto-planeacion/frontend-angular/src/app/core/services/sop-api.service.ts): paleta inicial por defecto `cluster-agro` y fallback de título `Regional Planning`.

## 3. Verificación y Resultados

| Verificación | Comando | Resultado |
|---|---|---|
| Consistencia UI | `.\.venv\Scripts\python.exe scripts\check_ui_consistency.py` | **OK** (`0` duplicados base ni estilos inline prohibidos) |
| Build Angular Producción | `npx ng build --configuration production` | **OK** (`0` errores, `0` warnings) |
| Suite `pytest` (clon aislado `tmp/planeacion_rp.db`) | `.\.venv\Scripts\python.exe -m pytest -q` | **69 passed** (`0` fallos, `3` warnings de librerías externas) |

---

## 4. Flujo de Trabajo Recomendado entre Ramas

- **`main`:** Producto comercial **TerraPlan** (para desarrollo de marca comercial, nuevas funcionalidades y evolución visual).
- **`deploy/regional-planning`:** Despliegue dedicado del clúster de fincas (**Regional Planning**). No debe fusionarse hacia `main`; los cambios funcionales aprobados en `main` se pueden traer puntualmente con `git cherry-pick` o `git merge main` resolviendo únicamente archivos de marca si aplicara.
- **En el equipo de la oficina:**
  ```bash
  git fetch origin
  git checkout deploy/regional-planning
  git pull origin deploy/regional-planning
  ```
