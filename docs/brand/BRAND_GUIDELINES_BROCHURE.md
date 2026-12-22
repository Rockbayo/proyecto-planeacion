# Manual de Identidad de Marca & Kit de Brochure — TerraPlan S&OP

**Versión:** 1.0 (Identidad Definitiva 6C Bosque)  
**Respaldo tecnológico:** INGOR · Data Science & S&OP

---

## 1. Posicionamiento de Marca
- **Nombre oficial:** **TerraPlan S&OP**
- **Definición corta:** Plataforma empresarial (White-Label) de Planeación de Ventas y Operaciones (S&OP) para agroindustria y floricultura de exportación.
- **Personalidad:** *Editorial Agro + Ingeniería de Precisión* — rigor técnico, claridad analítica (estándar IBCS), control agronómico y confiabilidad industrial.
- **Respaldo institucional:** **INGOR** (siempre en bloque limpio de respaldo/crédito, sin lemas adicionales incrustados en el isotipo).

---

## 2. Sistema Cromático (Digital + Impresión)

| Rol | Nombre | HEX | RGB | Uso principal |
| --- | --- | --- | --- | --- |
| **Primario Institucional** | Bosque Profundo | `#0B2922` | `11, 41, 34` | Isotipo 6C, palabra *Plan*, portadas oscuras y barra lateral |
| **Estructural / Texto** | Pizarra Oscuro | `#18202C` | `24, 32, 44` | Palabra *Terra*, titulares principales y texto de alto contraste |
| **Agro / Secundario** | Salvia / Teal | `#0F766E` | `15, 118, 110` | Gráficas primarias, acentos de sección y badges óptimos |
| **Acento de Precisión** | Terracota (`brand_accent_locked`) | `#EA580C` | `234, 88, 12` | Brote superior del isotipo, vértice INGOR y alertas críticas |
| **INGOR Institucional** | Acero Pizarra | `#1E3A5F` | `30, 58, 95` | Wordmark y hexágono de respaldo INGOR |
| **Superficie Clara** | Papel Técnico | `#F8FAFC` | `248, 250, 252` | Fondos de brochure, tarjetas y encabezados de reporte |

---

## 3. Tipografía
- **Principal:** `Inter` (Web / Impresión) y `Geist` (UI).
  - **Wordmark:** `Inter Bold (700)`, tracking `-0.02em`, `Terra` (`#18202C`) + `Plan` (`#0B2922`).
  - **Titulares de brochure:** `Inter Bold (700)` o `SemiBold (600)`.
  - **Cifras y KPIs:** usar siempre **números tabulares** (`tabular-nums`).

---

## 4. Reglas del Logotipo (6C Bosque)
- **Anatomía:** Silueta pentagonal de invernadero (`#0B2922`) con tallo limpio desde el borde inferior (`#F8FAFC`), hoja izquierda (`#F8FAFC`) y brote superior derecho (`#EA580C`).
- **Área de seguridad:** Mínimo `0.25×` el ancho del isotipo libre alrededor de todo el perímetro.
- **Tamaño mínimo:** `16px` (favicon), `24px` (UI compacta), `12mm` (impresión).
- **Sobre fondo oscuro (`#0B2922` / `#121316`):** añadir trazo sutil `#10B981` (`42%` opacidad) alrededor del pentágono o usar `terraplan-logo-horizontal-dark.svg`.
- **Impresión 1 tinta / B&N:** usar `terraplan-mark-mono-black.svg` o `terraplan-mark-mono-white.svg`.

---

## 5. Textos Listos para el Brochure Corporativo

### Portada
- **Título:** **TerraPlan S&OP**
- **Subtítulo:** Inteligencia Agronómica y Planeación de Ventas y Operaciones en un solo sistema.
- **Pie de portada:** Powered by **INGOR** · Data Science · S&OP

### Sección 1 — El Desafío
> Las operaciones agrícolas de exportación enfrentan una desconexión constante entre la demanda comercial, la biología del cultivo y la capacidad física instalada. Planear en hojas de cálculo fragmentadas genera sobrecostos, brechas de cumplimiento en temporadas pico (San Valentín, Madres, Fall, Navidad) y pérdida de trazabilidad.

### Sección 2 — La Solución: Modelo de 3 Tramos a 52 Semanas
**TerraPlan S&OP** unifica en una sola fuente de verdad (SSOT):
1. **Tramo 1 — Inventario Vivo en Suelo:** Censo real por bloque, nave, lado y cama, excluyendo áreas de investigación (`INV`) del techo comercial.
2. **Tramo 2 — Enraizamiento y Cuarto Frío:** Control semanal de recepción, bajas sanitarias, compensación modular por cama completa y plano operativo congelado.
3. **Tramo 3 — Abastecimiento MVA:** Proyección de pedidos en firme (`+24 semanas`), extemporáneos reactivos, cancelaciones (`>105%`) y conciliación neta.

### Sección 3 — Capacidades Clave (11 Módulos Integrados)
- **Planeación S&OP:** Resumen Ejecutivo, Balance Oferta vs. Plan de Producción, Diagnóstico de Brechas por SKU/Variedad/Color.
- **Operación & Precisión:** Calibración ML y Fenológica (`WAPE` y grados-día `GDD`), Capacidad & Ocupación Física (`52` semanas + Cédulas PDF), Enraizamiento, Abastecimiento MVA y Cosecha & Corte Diario.
- **Gobernanza & White-Label:** Curvas Fenológicas, Plan Maestro & MVA, Configuración Finca multi-sede/multi-paleta y Usuarios & Roles (`RBAC` + auditoría).

### Sección 4 — Estándar Analítico y Respaldo
- **Visualización IBCS:** Reglas cromáticas claras (cumplimiento, vigilancia y déficit real sin ruido visual).
- **Arquitectura White-Label:** Personalizable por empresa, marca, unidades y sedes con respaldo de ingeniería **INGOR**.

### Contraportada / Llamado a la Acción
- **Titular:** *Del invernadero a la decisión ejecutiva, con precisión matemática.*
- **Crédito:** Desarrollado por **INGOR** · Data Science & Demand Planning.

---

## 6. Inventario de Archivos del Kit (`docs/brand/assets/`)
- `terraplan-logo-horizontal-light.svg` — Lockup vectorial para fondos claros
- `terraplan-logo-horizontal-dark.svg` — Lockup vectorial para fondos oscuros (`#0B2922` / `#121316`)
- `terraplan-mark-mono-black.svg` / `terraplan-mark-mono-white.svg` — Sellos monocromáticos 1 tinta
- `terraplan-mark-1024.png` — Ícono `1024×1024` transparente alta resolución
- `terraplan-lockup-light-2400.png` — Lockup `2400×720` fondo claro para diseño de brochure
- `terraplan-lockup-dark-2400.png` — Lockup `2400×720` fondo oscuro `#0B2922` para portada/contraportada
- `ingor-logo-clean.svg` / `ingor-mark-1024.png` — Respaldo oficial INGOR
