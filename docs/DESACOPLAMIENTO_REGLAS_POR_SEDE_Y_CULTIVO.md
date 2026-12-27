# Principio de Diseño — Desacoplamiento de Reglas por Sede y Cultivo

> **Principio rector:** *La herramienta se adapta al negocio, nunca al revés.*  
> Ninguna regla puntual de una finca (`CH` / Jardines de Chía) ni de un cultivo específico (Crisantemo) debe quedar quemada como constante global del motor S&OP.

---

## 1. Objetivo Estratégico

La plataforma nació dedicada a un entorno específico, pero su evolución hacia **Multi-Finca y Multi-Cultivo** exige que el mismo motor pueda operar:
- **Flores de ciclo corto:** Crisantemo (`Cushion`, `Daisy`, `Novelty`), Girasol, Astromelia.
- **Cultivos perennes o semiperennes:** Rosa, Clavel, **Vainilla**, **Aromáticas** (Albahaca, Menta, Romero, Tomillo) o fincas mixtas.
- **Diferentes escalas y reglas laborales/climáticas** sin obligar a cada empresa o finca a amoldarse a supuestos fijos.

---

## 2. Reglas Puntuales Actuales a Desacoplar

| # | Constante / Regla puntual detectada | Ubicación actual | Reemplazo configurable (Data-Driven) |
|---|---|---|---|
| **1** | **Baja de 48 camas / 6 naves en `S202648` y `Bloque 07`** (`1.168 → 1.128`, `64.878 → 62.212 m²`) | `ocupacion_service.py`, `m01_m03_router.py`, `pedido_mva_service.py`, `capacidad_router.py` | Tabla/módulo de **Eventos de Capacidad por Sede** (altas/bajas programadas por bloque/semana). `CH` conserva su evento `S202648`; nuevas sedes inician sin reducciones forzadas. |
| **2** | **Temporadas quemadas 2026/2027** (`202648–202650` Navidad, `202703–202705` San Valentín) | `ocupacion_service.py`, `produccion_service.py` | Leer **100%** desde `temporadas_json` en `OperacionGobernanzaConfig` por sede/año. |
| **3** | **Especies pre-sembradas (`Cushion`, `Daisy`, `Novelty`)** y fallback a `'Novelty'` | `config_provider.py`, `variedad_service.py`, `normalizers.py` | Sembrar ese catálogo solo como plantilla opcional (o en `CH`). Respetar exclusivamente `EspecieCultivoConfig` de cada finca sin mapear desconocidas a `'Novelty'`. |
| **4** | **Climatología fija de Chía** (`GDD_DIARIO_NORMAL_DEFAULT = 4.35`, `62% veg / 38% rep`, `4.86, -74.06`) | `fenologia_service.py`, `clima_service.py` | Calcular el GDD normal promedio desde `clima_diario_sede` de cada sede y configurar `temp_base_gdd` y proporciones fenológicas por especie. |
| **5** | **Labores y preparación de ciclo corto** (`DIAS_PREPARACION_CAMA = 3`, Desbotone/Arranques, `Ley 2101`) | `corte_curvas_actas_router.py`, `variedades_inv_service.py`, `parametrizacion.component.ts` | Mover `dias_preparacion_cama` a `EspecieCultivoConfig` / `OperacionGobernanzaConfig` (`0` en perennes) y activar labores (Desbotone, Arranque, Poda, Tutorado, Cosecha continua) según el perfil de cada cultivo. |

---

## 3. Reglas de Desarrollo para Todo Nuevo Código

1. **Cero constantes de una finca en servicios:** si una regla aplica solo a `CH` (o a un bloque/fecha puntual), se modela como dato/evento en BD, nunca como `if` o constante global en Python/Angular.
2. **Parametrización por cultivo (`EspecieCultivoConfig`):** cada especie/producto define su `tipo_ciclo` (`ciclo_corto` | `perenne`), unidad de medida (`tallos`, `kg`, `manojos`, `ramos`), **granularidad de curva** (`diaria` | `semanal`, ya que no todos los cultivos tienen curvas diarias y varios operan por semanas), días de preparación, temperatura base GDD y curva/flujo de cosecha.
3. **Módulos adaptativos en UI:** ocultar o adaptar en frontend únicamente los módulos que no apliquen a los cultivos activos de la sede (ej. en una finca solo de Vainilla o Aromáticas perennes, no exigir plano semanal de esqueje `W+3` ni arranques).
