# Informe de Entrega — Fase T1 (TerraPlan Premium)

- **Rama:** `feat/terraplan-premium`
- **Commit de implementación:** `ce3b7c1`
- **Fase / Alcance:** **Fase T1 — Rebranding & Shell Premium de TerraPlan** (según `docs/BLUEPRINT_TERRAPLAN_PREMIUM.md`), sin tocar lógica backend ni ramas `main` / `deploy/regional-planning`.

---

## 1. Resumen de Cambios Implementados

1. **Paleta *Botanical Precision* y Tipografía (`index.html`, `_tokens-apex-ibcs.scss`, `styles.scss`):**
   - Tipografía `Plus Jakarta Sans` + `Inter` + `JetBrains Mono` (`.tabular-nums` / `.font-mono` con `tabular-nums lining-nums`).
   - Modo claro (*Editorial Agro-Tech*): fondo `#FAF9F6` (*Warm Alabaster*), tarjetas `#FFFFFF`, borde `#E6E4DD`, primario `#114232` (*Deep Forest*), acento `#1D6F52` (*Botanical Emerald*), alertas `#D97706` / `#DC2626`.
   - Modo oscuro (*Executive Night*): fondo `#0B1210` (*Obsidian*), superficies `#121C18` y `#192621`, bordes `#22352E` / `#2E473E`.
   - Se conservan intactas todas las variables CSS semánticas (`--bg-app`, `--bg-surface`, `--bg-subtle`, `--border-subtle`, `--text-primary`, `--tp-brand-primary`, `.apex-card`, `.apex-btn`, etc.) y las paletas alternativas (`oliva`, `botanica`, `cluster-agro`).
2. **Shell Superior por Dominios & Command Palette (`apex-shell.component.ts`, `command-palette.component.ts`):**
   - Reemplazo del sidebar lateral por navegación superior unificada en 4 dominios de decisión:
     - `Clúster & Dirección` (`Resumen Ejecutivo`)
     - `Planeación S&OP` (`Balance Oferta vs. Plan`, `Plan Maestro & MVA`, `Abastecimiento MVA`)
     - `Operación & Campo` (`Capacidad & Ocupación`, `Cosecha & Corte Diario`, `Enraizamiento` oculto si `tipoCultivoActivo() === 'perenne'`)
     - `Inteligencia & Maestros` (`Calibración & Precisión`, `Curvas Fenológicas`, `Configuración Finca`, `Usuarios & Roles`)
   - Sub-barra contextual con título/subtítulo del módulo activo y acceso directo en 1 clic a los submódulos del dominio, más drawer móvil para `< 960px`.
   - **Command Palette (`Ctrl+K` / `Cmd+K`):** buscador universal para saltar a módulos autorizados, cambiar de finca/sede (`api.sedesDisponibles()`), alternar tema claro/oscuro o cerrar sesión.
3. **Login Comercial Split-Screen (`login.component.ts`):**
   - Panel izquierdo *Botanical Precision* con posicionamiento **TerraPlan · Agro S&OP & Execution Cloud** y grilla de capacidades vigentes (respetando modo white-label cuando `api.isWhiteLabelCluster()` está activo).
   - Panel derecho limpio con recordar usuario, visibilidad de contraseña y validaciones de acceso.

---

## 2. Archivos Modificados / Creados

- `frontend-angular/src/index.html` *(modificado)*
- `frontend-angular/src/styles/_tokens-apex-ibcs.scss` *(modificado)*
- `frontend-angular/src/styles.scss` *(modificado)*
- `frontend-angular/src/app/core/layout/apex-shell.component.ts` *(modificado)*
- `frontend-angular/src/app/core/layout/command-palette.component.ts` *(creado)*
- `frontend-angular/src/app/features/login/login.component.ts` *(modificado)*

---

## 3. Resultados de Verificación

| Verificación | Comando | Resultado |
|---|---|---|
| Build Producción Angular | `npx ng build --configuration production` | **OK** (exit code `0`; 2 warnings de presupuesto CSS `anyComponentStyle` > 5 kB en `apex-shell.component.ts` [6.61 kB] y `login.component.ts` [5.40 kB], por debajo del límite de error de 8 kB) |
| Consistencia UI | `..\proyecto-planeacion\.venv\Scripts\python.exe scripts/check_ui_consistency.py` | **OK** (`0 duplicados base ni estilos inline prohibidos`) |
| Pruebas Backend (aisladas en `tmp/`) | `pytest tests/test_racama_v2_contracts.py -q` (sobre copia en `tmp/planeacion_test.db`) | **5 passed** in `7.54s` |

---

## 4. Qué debe inspeccionar / validar el Auditor

1. **Exclusividad de marca (NO portar a RP):** Toda esta **Fase T1** (`apex-shell`, `command-palette`, `login`, `_tokens-apex-ibcs.scss`, `index.html`) es **exclusiva de TerraPlan** (`feat/terraplan-premium` / `staging/terraplan` / `main`) y **NO debe** llevarse a `deploy/regional-planning`.
2. **Portabilidad preservada:** Ningún módulo en `features/*` (salvo `login`) ni `shared/*` fue modificado; las variables CSS semánticas se mantuvieron compatibles.
3. **Validación visual en navegador (claro y oscuro):**
   - Revisar en desktop (`> 1160px`), tablet (`960px–1160px`) y móvil (`< 960px`) la barra superior de dominios, dropdowns, sub-barra contextual y el footer.
   - Probar `Ctrl+K` / `Cmd+K` (navegación con flechas, `Enter`, `Esc`, cambio de finca y cambio de tema).
   - Revisar `login` en modo estándar TerraPlan y en modo `white_label_active` (si aplica) y comprobar contraste en ambos temas (`Warm Alabaster` y `Obsidian`).
4. **Decisión opcional:** Si el Auditor prefiere 0 warnings en `ng build`, ajustar el presupuesto de `anyComponentStyle` o mover reglas auxiliares de `apex-shell` / `login`.
