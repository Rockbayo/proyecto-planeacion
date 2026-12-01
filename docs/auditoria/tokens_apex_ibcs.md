# Mapeo de Tokens de Diseño: Apex Dashboard Angular → INGOR Planning S&OP (IBCS)

Extraído en vivo desde `https://apex-angular.dashboardpack.com/mail` en viewport `1920x1080` mediante Playwright.

## 1. Dimensiones y Estructura del Shell
| Elemento | Valor en Apex Dashboard | Aplicación en INGOR Planning S&OP |
| :--- | :--- | :--- |
| **Sidebar expandido** | `260px` | `260px` (`--apex-sidebar-width`) |
| **Sidebar colapsado** | `72px` (botón circular en borde) | `72px` (`--apex-sidebar-collapsed-width`) con botón circular flotante |
| **Topbar fijo** | `64px` altura, `border-bottom: 1px solid` | `64px` altura con selector Finca/Cultivo, corte semanal y toggle tema |
| **Canvas principal** | `padding: 24px`, fondo `oklch(0.985 0.002 230)` | `padding: 24px`, `#f8fafc` (modo claro) |
| **Tarjetas (Cards)** | `border-radius: 10px`, `1px solid`, `box-shadow: none` | `border-radius: 10px`, `1px solid #e2e8f0`, sin sombras pesadas |
| **Botones e Inputs** | `border-radius: 8px` | `border-radius: 8px` |

## 2. Tipografía y Jerarquía
| Token | Valor en Apex Dashboard | Uso en S&OP |
| :--- | :--- | :--- |
| **Familia base** | `"Geist Sans", ui-sans-serif, system-ui, sans-serif` | Interfaz ejecutiva y KPIs tabulares (`font-variant-numeric: tabular-nums`) |
| **Título H1** | `24px / 700` | Encabezado de módulo (`M01`–`M03`, `Capacidad`) |
| **Subtítulo** | `14px / 400`, `--muted-foreground` | Contexto operativo de sede y semana ISO |
| **Etiquetas KPI** | `11px–12px / 600` uppercase | Títulos de tarjetas KPI y cabeceras de grupo |

## 3. Paleta Semántica Apex + Reglas IBCS
| Token CSS | Valor Apex (OKLCh / Hex) | Significado Semántico S&OP / IBCS |
| :--- | :--- | :--- |
| `--apex-bg` | `oklch(0.985 0.002 230)` (`#f8fafc`) | Fondo principal de trabajo |
| `--apex-card` | `oklch(1 0 0)` (`#ffffff`) | Superficie de tarjetas, tablas y gráficas |
| `--apex-border` | `oklch(0.895 0.005 230)` (`#e2e8f0`) | Bordes sutiles `1px` |
| `--apex-sidebar` | `oklch(0.14 0.015 170)` (`#0f1916`) | Barra lateral oscura esmeralda-carbón |
| `--apex-sidebar-accent` | `oklch(0.2 0.015 170)` (`#192823`) | Estado activo / hover en navegación |
| `--apex-primary` | `oklch(0.55 0.175 160)` (`#10b981`) | Acción primaria y acento de marca |
| `--ibcs-optimal` | `#16a34a` (`--success`) | Óptimo / En meta / Superávit controlado (`95%–105%`) |
| `--ibcs-warning` | `#d97706` (`--warning`) | Alerta moderada / Sobrecupo leve / Revisión |
| `--ibcs-critical` | `#dc2626` (`--destructive`) | Déficit crítico / Incumplimiento WAPE / Riesgo alto |
| `--ibcs-sealed` | `#475569` | Corte sellado W+4 inmutable / Plan base IBCS |
