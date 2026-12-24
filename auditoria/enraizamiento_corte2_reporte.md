# Reporte de Corte 2 de Modularización — `plano_service.py` (TerraPlan S&OP)

- **Fecha:** 2026-12-23
- **Rama activa:** `refactor/enraizamiento-modularizacion` (sobre `af8f137`, base `main` `112f609`, tag `pre-audit-sop-2026-12` intacto)
- **Respaldo congelado:** `backups/planeacion_pre_audit_20261223.db`
  - **SHA-256:** `44EB28CA2FE66F5656AD113AEF74BA7D8C715B32794961EE0FFD4E1118010289` (intacto)
- **Higiene Git:** `data/planeacion.db` revertida (`git checkout -- data/planeacion.db`), `data/seeds/` sin tocar, clon temporal `tmp/planeacion_enr_mod.db` eliminado al cerrar.

---

## 1. Submódulos extraídos desde `plano_service.py`

| Archivo | Líneas | Símbolos / Responsabilidad |
| :--- | :---: | :--- |
| `app/services/enraizamiento/mano_obra.py` | 186 | `calcular_mano_obra_enraizamiento`, `listar_meses_proyeccion_mo`, `proyectar_mano_obra_semanal` (con importación diferida de `generar_plano_enraizamiento_semanal` y `db: Session` inyectada). |
| `app/services/enraizamiento/comparativos_camas.py` | 263 | `obtener_datos_comparativos_enraizamiento_y_camas` (con importación diferida de `obtener_semanas_enraizamiento_disponibles`, `db: Session` inyectada y `logger.warning`). |
| `app/services/enraizamiento/plano_pdf.py` | 596 | `generar_pdf_plano_enraizamiento`, `generar_pdf_proyeccion_mano_obra`. |
| `app/services/enraizamiento/plano_service.py` | 1,073 | Núcleo de generación y nivelación: `obtener_semanas_enraizamiento_disponibles`, `nivelar_distribucion_diaria`, `aplicar_nivelacion_autonoma_sop`, `generar_plano_enraizamiento_semanal` (reducido desde `2,070` líneas). |
| `app/services/enraizamiento/__init__.py` | 10 | Re-exporta los 9 submódulos del paquete. |
| `app/services/enraizamiento_service.py` | 101 | Fachada de compatibilidad actualizada importando desde `mano_obra`, `comparativos_camas`, `plano_pdf` y `plano_service`. |

---

## 2. Verificación

1. **Estática SQLite:** `STATIC_OK: zero sqlite3.connect in app/services/enraizamiento/`.
2. **Pruebas aisladas en clon `tmp/` (`PY_EXIT=0`):**
   - `test_enraizamiento.test_enraizamiento_plano_y_semaforos` -> `PASSED`
   - `test_enraizamiento.test_enraizamiento_resumen_cache_e_integridad` -> `PASSED`
   - `test_capacidad_finita_mva` (`test_01` a `test_11`, 13 pruebas) -> `PASSED`
3. **Build Angular (`npx ng build --configuration production`):**
   - `NG_BUILD_EXIT=0` (bundle generado en `frontend-angular/dist/frontend-angular`).

## 3. Dictamen

**`PASS` — Corte 2 de modularización completado sin regresiones.**
