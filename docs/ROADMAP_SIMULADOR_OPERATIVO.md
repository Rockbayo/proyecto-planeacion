# Roadmap: Simulador Operativo S&OP & Regla de Tramos por Cultivo

> **Estado:** Documentado para implementación en fase dedicada con el agente de desarrollo.  
> **Contexto:** Levantado durante la revisión guiada de **Planeación S&OP** con casos reales de operación florícola.

---

## 1. Regla Agronómica de Tramos (2 Tramos vs. 3 Tramos)

- **Cultivos de Ciclo Corto con Enraizamiento (`ciclo_corto` — ej. Crisantemo / Pompón):**
  - **3 Tramos:**
    1. `T1 · Campo` (siembras activas en invernadero).
    2. `T2 · Enraizamiento` (material en banco de propagación / enraizamiento W-3..W+3).
    3. `T3 · Plan / Pedido` (pedidos firmes y proyección futura).
- **Cultivos Perennes / Ciclo Largo sin Enraizamiento (`perenne` — ej. Rosa, Alstroemeria, Clavel):**
  - **2 Tramos:**
    1. `T1 · Siembras / Campo` (plantación estable y flujos/podas en campo).
    2. `T2 · Pedidos / Plan` (pedidos futuros y plan maestro).
  - *Nota:* En sedes `perenne`, toda la UI (Balance, Simulador, Dashboard) debe omitir referencias a `Enraizamiento` / `3 Tramos` y mostrar `2 Tramos`.

---

## 2. Nuevos Modos del Simulador What-If (`Simulador Operativo`)

Para mantener la pantalla limpia, el Simulador What-If contará con un selector de **Tipo de Escenario** en la cabecera del panel izquierdo:

### Modo 1: Clima & Capacidad *(vigente)*
- Anomalía térmica (`±°C` sobre GDD), ajuste de camas (`%`), mezcla por flor (`%`) — **dinámica según las especies activas de la sede**, sin quemar `Daisy / Cushion / Novelty` en fincas de Rosa o Alstroemeria.

### Modo 2: Contingencia de Variedad / MVA *(Caso real: Phoenix Eagle → Redbone)*
Permite simular el reemplazo parcial o total de una variedad cuando Propagación reporta falta de entrega o baja calidad:
- **Entradas:** `Temporada` (ej. `Fall`), `Grupo Flor · Color` (ej. `Daisy · Red`), `Variedad saliente` (`Phoenix Eagle`, `% actual → % nuevo`) y `Variedad reemplazo / BackUp` (`Redbone`, `% nuevo`).
- **Comparativo técnico-agronómico automático:**
  - `Δ Días de ciclo` (ej. `73 → 78` días = `+5 días` de corrimiento en curva).
  - `Δ Productividad (m²/año)` y `% Aprovechamiento` (ej. `403 → 378` = `-6,2%`).
  - `Δ Días de luces` (ej. `18 → 14` días = ahorro de bloques con luz).
  - `Δ Distribución de grados/calibres` (`4F / 5F / 6F`).
- **Salidas S&OP:** `Δ Tallos`, `Δ Camas requeridas`, `Δ Esquejes a Propagación`, impacto semanal en gráfica Base vs. Simulada y acción directa **"Aplicar cambio al MVA / Acta"**.

### Modo 3: Arranque Anticipado / Fitosanitario en Campo
Permite simular decisiones de choque en invernadero:
- **Entradas:** `Bloque` (o `Variedad`), `Semana de Siembra` y **selección de camas específicas** (ej. camas `1–4` del `Bloque 01` leyendo su siembra activa real: variedad, plantas y fecha), `Semana de arranque` y opcionalmente `Semana de resiembra` + `Variedad nueva`.
- **Salidas S&OP:** caída exacta en las semanas futuras donde iba a cosechar esa siembra específica, camas liberadas y recuperación/nuevo pico si se programa resiembra.

### Modo 4 / Mejoras Adicionales Levantadas
1. **Demanda / Meta vs. Capacidad Instalada (reemplaza "Ajuste de Camas %"):**
   - En lugar de simular más camas de las que caben físicamente en la finca, simular **Variación de Demanda / Meta de Producción (`-30%` a `+50%`)** y calcular **camas requeridas y `% Ocupación vs. Capacidad Instalada`**, alertando cuando el escenario exceda el `100%` de capacidad instalada.
2. **No Siembra / Descarte de Material Pedido (Tramo 2):**
   - Simular qué ocurre en la oferta futura si no se realiza una siembra de material ya pedido o en enraizamiento (seleccionando semana de pedido/siembra, variedad y camas/esquejes), mostrando el impacto exacto en las semanas de cosecha correspondientes y las camas que quedarían libres.
