# Nota de Revisión de Laboratorio — Cuarto Frío (+1 Semana) y Diagnóstico de Oferta

- **Fecha:** 2026-12-29
- **Rama:** `deploy/regional-planning` (sobre `0ffdd20` / `RP-SYNC-01`)
- **Commits de código asociados:**
  - `68edccb` — `fix(ocupacion): aplicar desplazamiento de cuarto frio maximo +1 semana antes de frenar siembra` (`app/services/ocupacion_service.py`)
  - `7a5bfb7` — `fix(capacidad-finita): alinear regla cuarto frio +1 semana en Tramo 3` (`app/services/capacidad_finita_service.py`)

---

## 1. Problema Detectado en Revisión de Capacidad & Ocupación

- Al alcanzar el techo físico de **`1.128` camas (`100%`)** en **`S202704`** (`18.1` camas frenadas) y **`S202705`** (`32.0` camas frenadas), el freno anterior descartaba definitivamente esas **`50.1` camas**.
- Ese recorte arrastraba un hueco durante las 12–13 semanas siguientes del ciclo (`S202706`–`S202715`), bajando la ocupación a **`93.9%–98.0%`** aunque había **`23` a `69.3` camas libres**.

---

## 2. Ajuste Implementado (Regla Cuarto Frío Máximo `+1 Semana`)

1. **`app/services/ocupacion_service.py` (`68edccb`):**
   - Cuando una siembra excede el techo físico de la semana `W`, en lugar de descartar el excedente de inmediato, se intenta reubicar **máximo una semana adelante (`W → W+1`, sin cascada a `W+2`)** si `W+1` tiene cupo físico libre (`<= 1.128`).
   - **Resultado verificado (`S202704`–`S202715`):**
     - `Camas_Frenadas`: `50.1` → **`0.0`**.
     - `S202706` y `S202709`–`S202714`: **`100.0%` (`1.128` camas exactas, `0` sobreocupación)**.
     - `S202707`–`S202708`: suben de `93.9%–95.1%` a **`98.3%–99.6%`**.

2. **`app/services/capacidad_finita_service.py` (`7a5bfb7`):**
   - Agregado **PASO 3** en `aplicar_capacidad_finita_pedido_mva` con la misma regla de cuarto frío máximo **`+1 semana`** (`W → W+1` sin cascada a `W+2`), alineando el motor de Tramo 3 con `ocupacion_service.py`.
   - **Nota operativa observada en `S202702`–`S202704` (`55.8` camas / `247.956` tallos):** al estar `S202705` al `100%` (`1.128`), mover `+1 semana` desde `202702→202703`, `202703→202704` o `202704→202705` sigue pisando `202705` dentro del ciclo de 12–13 semanas, por lo que ese excedente puntual solo puede reabsorberse mediante pedidos nuevos a partir de `202706`–`202708` (sin violar el tope de `1` semana en cuarto frío).

---

## 3. Verificación de Pruebas

- `pytest tests/test_multifinca_isolation.py tests/test_mejoras_cierre_sop.py -v`: **14/14 pruebas aprobadas** (`16.53s`).
- `data/planeacion.db`, `data/siembra_activa.xlsx`, `data/siembra_upload_meta.json` y `.vscode/` se mantienen fuera de commit.
