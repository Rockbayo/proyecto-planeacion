# Paso Futuro: Aislamiento de Propiedad Intelectual (PI) y Refactorización RP ↔ TerraPlan

> **Estado:** `Planificado (Paso futuro tras FD, APK PowerApps y Módulo MO)`

## Objetivo
Garantizar la separación técnica, comercial y de propiedad intelectual entre **TerraPlan S&OP** (producto comercial) y **Regional Planning (RP)** (operación interna), evitando mezcla de marcas, fuga de datos propietarios o conflictos de titularidad al comercializar.

---

## 1. Separación de Marca y Configuración (`ARCH-BRAND-01`)
- Extraer toda referencia de marca (`appName`, `mobileName`, `shortBadge`, `templatePrefix`, `poweredBy`, `logoVariant`, `loginBg`, `appId` móvil) a un archivo de configuración (`brand.config.ts`).
- Ningún componente (`apex-shell`, `login`, `mipe-pro-panel`, `movil-campo`, `onboarding-wizard`, `capacitor.config.ts`) debe contener cadenas literales de marca.
- Usar perfiles de compilación separados en `angular.json` (`--configuration=terraplan` y `--configuration=rp`) con intercambio automático de tokens SCSS (`Verde Bosque` vs `Navy-Cobalto`) e `index.html`.

## 2. Repositorios e Historial Git Independientes
- Mantener **repositorios separados** (no solo ramas dentro del mismo repo), usando `.github/workflows/sync-regional-mirror.yml` (`MIRROR_REPO`) o un repo espejo dedicado para publicar hacia RP sin arrastrar historial de autores/commits de `TerraPlan`, y viceversa.

## 3. Aislamiento Total de Datos y Semillas Propietarias
- **En `TerraPlan` (comercial):**
  - Prohibido incluir insumos reales de la operación actual (`Pronosticador_AL.xlsx`, backups JSON reales, nombres reales de operarios/jefes, códigos internos reales de sedes como `CH` = *Jardines de Chía* o `FD`).
  - Todas las semillas y plantillas de demostración deben usar datos 100% sintéticos.
- **En `RP` (`deploy/regional-planning`):**
  - Prohibido incluir activos, logotipos, imágenes o textos de `TerraPlan` / `INGOR`.

## 4. Desacoplamiento y Titularidad del Motor Compartido (PI)
- **Desacoplamiento por configuración:** mover reglas específicas de cada cliente/cultivo fuera del código fuente hacia configuración en BD (`SedeConfig` / catálogos JSON).
- **Resguardo legal / técnico de PI:** limpiar marcas y separar repositorios evita confusión comercial y fuga de datos, pero si ambos productos ejecutan el mismo motor (`app/services/*`, `api/*`), debe formalizarse la titularidad/licencia del código base o reescribir/aislar los módulos propietarios de `TerraPlan` antes de su comercialización.
