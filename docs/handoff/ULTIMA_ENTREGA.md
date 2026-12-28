# Informe de Entrega — Unificación de Variedades Operativas Activas por Sede

- **Rama:** `feat/terraplan-premium`
- **Commit de implementación:** `75762cf`
- **Alcance:** Centralización en `obtener_variedades_operativas_sede(db)` de la fuente única de variedades activas en operación por sede (`Siembra` `EN_PRODUCCION` ∪ `DistribucionMVA` con `porcentaje > 0`, con fallback seguro a `Variedad.activo == True` en fincas nuevas vacías) y conexión de todos los módulos operativos.

---

## 1. Resumen de Cambios Implementados

1. **Helper Central (`app/services/variedad_service.py`):**
   - `obtener_ids_variedades_en_operacion(db, sede_id)`: retorna IDs de variedades con al menos 1 registro en `Siembra` (`EN_PRODUCCION`) o participación `> 0` en `DistribucionMVA` (`finca.in_([sede_id, "ALL"])`).
   - `obtener_variedades_operativas_sede(db, sede_id)` y `obtener_nombres_variedades_operativas_sede(db, sede_id)`: retornan las variedades operativas de la sede con fallback seguro a `Variedad.activo == True` cuando la sede aún no tiene siembras ni MVA.
2. **Conexión en Módulos Operativos:**
   - `app/services/plano_poscosecha_service.py`: `listar_plano_vivo` y `listar_poscosecha_operativa` usan `obtener_nombres_variedades_operativas_sede(db, sede)`.
   - `app/services/campo_suite_service.py`: `listar_capturas_movil` usa `obtener_nombres_variedades_operativas_sede(db, sede)`.
   - `app/services/capacidad_service.py`: `obtener_estado_bloque07` usa `obtener_variedades_operativas_sede(db)`.
   - `api/routers/corte_curvas_actas_router.py`: `get_curvas` y `get_actas` (`catalogo_variedades`) usan `obtener_variedades_operativas_sede(db)` sin restringir `Parametrización`.
   - `app/services/whatif_service.py`: `obtener_opciones_whatif` reutiliza `obtener_variedades_operativas_sede(db)`.

---

## 2. Archivos Modificados

- `app/services/variedad_service.py` *(modificado)*
- `app/services/plano_poscosecha_service.py` *(modificado)*
- `app/services/campo_suite_service.py` *(modificado)*
- `app/services/capacidad_service.py` *(modificado)*
- `api/routers/corte_curvas_actas_router.py` *(modificado)*
- `app/services/whatif_service.py` *(modificado)*
- `tests/test_whatif_3_modos.py` *(modificado)*

---

## 3. Resultados de Verificación

| Verificación | Comando | Resultado |
|---|---|---|
| Consistencia UI | `..\proyecto-planeacion\.venv\Scripts\python.exe scripts/check_ui_consistency.py` | **OK** (`0 duplicados base ni estilos inline prohibidos`) |
| Pruebas Backend (aisladas en `tmp_path`) | `..\proyecto-planeacion\.venv\Scripts\python.exe -m pytest tests/test_whatif_3_modos.py tests/test_multifinca_isolation.py -q` | **16 passed** in `12.57s` |

---

## 4. Qué debe inspeccionar / validar el Auditor

1. **Filtrado en `CH`:** Confirmar que Plano Vivo, Poscosecha, Campo Suite, Bloque 07, Curvas/Actas y Simulador What-If muestran únicamente variedades sembradas (`EN_PRODUCCION`) o activas en MVA (`> 0%`), excluyendo códigos históricos sin operación.
2. **Fallback en finca nueva:** Confirmar que una sede sin siembras ni MVA cae de forma segura a `Variedad.activo == True`.
