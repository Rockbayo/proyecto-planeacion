# Biblioteca de Investigación Agronómica — TerraPlan S&OP

Repositorio académico de **estudios revisados por pares y guías técnicas validadas** (*HortScience*, *Scientia Horticulturae*, *ISHS*, *Wageningen UR*, *PubMed/PMC*, *SciELO*, *AGROSAVIA*, *Asocolflores/Ceniflores*) utilizado como base científica para calibrar los motores de proyección, fenología GDD, clima, capacidad y mano de obra (MO) de la plataforma.

---

## Documentos de la Biblioteca

| Archivo | Cultivo(s) | Foco Analítico Principal |
|---|---|---|
| [CATALOGO_ARTICULOS_CIENTIFICOS.md](./CATALOGO_ARTICULOS_CIENTIFICOS.md) | **Todos (C1–C5, A1–A3, V1–V3, H1)** | **Fichas bibliográficas con autores, años, DOIs/PMCIDs y aplicación directa en TerraPlan.** |
| [01_CRISANTEMO_CHRYSANTHEMUM.md](./01_CRISANTEMO_CHRYSANTHEMUM.md) | **Crisantemo / Pompón** (*Chrysanthemum × morifolium*) | Fotoperiodo días cortos, *Heat Delay* (`>28–30 °C`), tiempo térmico no lineal (`Tb`, `Topt`, `Tmax`) y control de altura (`DIF`). |
| [02_ALSTROEMERIA.md](./02_ALSTROEMERIA.md) | **Alstroemeria** (*Alstroemeria hybrida*) | Ondas de brotación (*flushing*), temperatura de suelo (`15–18 °C`), entresaque/activación (*pulling* 75/25) y calibración base `2025` en `FD`. |
| [03_VAINILLA_Y_AROMATICAS.md](./03_VAINILLA_Y_AROMATICAS.md) | **Vainilla** (*V. planifolia*) y **Aromáticas** (Albahaca, Menta, Romero, Tomillo) | Fotosíntesis CAM e iluminación (`17–31%`), polinización manual, ciclos multicorte en invernadero colombiano (`AGROSAVIA`) y rendimientos `t/ha`. |
| [04_ROSA_Y_CLAVEL.md](./04_ROSA_Y_CLAVEL.md) | **Rosa / Rosa Spray** y **Clavel / Miniclavel** | *Bending* (agobio), ciclos GDD `45–55 d`, *pinching* (`18–24 sem`), y *calyx splitting* por frío/amplitud térmica. |
| [05_VERANO_Y_COMPLEMENTOS_BOUQUET.md](./05_VERANO_Y_COMPLEMENTOS_BOUQUET.md) | **Cremones, Statice/Limonium, Verónica, Godetia, Hortensia, Gypsophila** | Desbotone, vernalización (`2–13 °C`) y desvernalización (`>25–30 °C`), día largo (`>13–14 h`), `DIF` negativo y pH/Aluminio. |
| [06_PORTAFOLIO_SECTOR_Y_HORTALIZAS.md](./06_PORTAFOLIO_SECTOR_Y_HORTALIZAS.md) | **Portafolio Sectorial + Tomate, Pimentón, Lechuga** | Grupos exportadores (Elite Flower, Sunshine, GHT, Analdex) y parámetros de hortalizas bajo cubierta (`AGROSAVIA`). |

---

## Matriz Comparativa de Parámetros Cuantitativos para TerraPlan

| Cultivo | Tipo de Ciclo | Temp. Óptima (`Topt`) / Umbral Crítico | Fotoperiodo / Luz | Intervalo / Ciclo Productivo | Labor Crítica de MO |
|---|---|---|---|---|---|
| **Crisantemo** | Discreto (`ciclo_corto`) | `18–22 °C` · **Alerta Heat Delay `>28–30 °C`** (`Tb ~0–7 °C`) | Día corto obligatorio (`11–12 h` oscuridad continua) | `~11–13 sem` (vegetativo LD + iniciación SD + antesis) | Enraizamiento, siembra, desbotone, corte único |
| **Alstroemeria** | Continuo (`perenne`, 2–10 años) | Suelo **`15–18 °C`** · **Dormancia/ciegos `>20–22 °C`** | Día largo cuantitativo (`12–14 h`) + radiación | Ondas naturales `6–8 sem`; **pico tras activación `12–20 sem`** | **Entresaque/activación (*pulling*)** + cosecha continua |
| **Vainilla** | Perenne (`CAM`) | Tropico húmedo; estrés térmico/lumínico | **Sombra `17–31%` RI** (fotoinhibición a `67%`) | `2–3 años` a 1.ª cosecha; floración estacional | **Polinización manual** diaria en ventana floral |
| **Albahaca** | Anual / multicorte | Invernadero templado-cálido (`1.800–2.600 msnm`) | Alta radiación cubierta | `8–12 sem` a 1.er corte; **cortes c/ `15–20 días`** | Despunte (*pinching*) y cortes sucesivos |
| **Menta** | Perenne multicorte | Invernadero pasivo andino | Alta radiación cubierta | `8–10 sem` a 1.er corte; **cortes c/ `3–4 sem`** | Cortes seriados + control sanitario suelo |
| **Romero / Tomillo** | Arbustivo / semi-leñoso perenne | Invernadero andino (buen drenaje) | Plena exposición cubierta | `10–24 sem` establecimiento; **cortes c/ `6–8 sem`** | Poda selectiva de puntas tiernas |
