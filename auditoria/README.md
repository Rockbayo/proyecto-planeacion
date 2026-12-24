# Índice de Auditoría y QA — TerraPlan / Regional Planning S&OP

Esta carpeta está organizada por proceso para facilitar la trazabilidad entre auditoría, fixes, backend, frontend/QA y cierres de release:

| Subcarpeta | Alcance | Contenido |
| :--- | :--- | :--- |
| `01_oleadas/` | Auditoría base por oleadas (`0`–`4` y `3b`) | Diagnóstico inicial SSOT, núcleo matemático S&OP, RBAC, concurrencia SQLite y UI Angular. |
| `02_remediacion_y_lotes/` | Fixes de Blockers y Waivers (`A`–`D`, Fases `1`–`2`) | Remediación de los 16 Blockers, paridad UI, SSOT/capacidad, portabilidad y pruebas negativas. |
| `03_backend_y_modularizacion/` | Backend (`enraizamiento/`, `P1`, `P3`, `P4`) | Modularización de `enraizamiento_service.py`, auditoría línea a línea de servicios pesados, borde/WAL y P4 (`mva`, `recepcion`, `ocupacion`, `fenologia`, `calibracion`, `ml_forecast`). |
| `04_frontend_y_qa/` | Frontend Angular y QA UI (`P2`, Responsividad) | Auditoría de contratos HTTP/RBAC en Angular y hoja de ruta QA de responsividad (`48/48 PASS`). |
| `05_ci_y_cierres/` | CI/CD, Cobertura y Cierres de `main` | Verificación de GitHub Actions, inventario de cobertura, endurecimiento CSV/regresión y actas de cierre hacia `main`. |

> **Regla operativa:** Todo PR o lote de mejora cerrado hacia `main` debe incluir su reporte de evidencia en la subcarpeta correspondiente antes del merge.
