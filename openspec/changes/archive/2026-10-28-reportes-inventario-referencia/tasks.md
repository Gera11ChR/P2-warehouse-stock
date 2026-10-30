# Tasks — Reportes de Inventario y Referencia (XLSX)

Fase 6 (Tareas). Ejecución atómica: **una tarea por interacción**. Al
terminar, se marca `[x]`, se muestra el resumen de código modificado y el
agente se detiene hasta recibir confirmación explícita del usuario.

Backend-First: T1–T8 (backend) deben completarse y congelarse antes de T9–T12 (frontend).

- [x] **T1** — Promover a públicos los helpers de `plantilla_reporte` (`desplazar_filas`, `insertar_filas_de_datos` parametrizando columnas), manteniendo alias privados. Cubre: base de RF-6.
  **Hecho cuando:** los tests existentes de `backend/tests/test_plantilla_reporte.py` pasan sin cambios y `mypy` queda limpio.

- [x] **T2** — Schemas Pydantic v2 en `app/schemas/reporte_unidad.py` (query y DTOs de salida con `extra="forbid"`). Cubre: RF-7, RF-8.
  **Hecho cuando:** los modelos validan `equipo_id` (`gt=0`, `le=2147483647`) y `formato`, rechazan campos desconocidos y los parámetros inválidos producen 422.

- [x] **T3** — Servicio `app/services/plantilla_reporte_unidad.py` (fecha, mapeo A / B:D / E, desborde, sanitización, límite de líneas). Cubre: RF-1, RF-4, RF-5, RF-6, RF-11.
  **Hecho cuando:** `generar_reporte_unidad` produce un XLSX válido, con plantilla correcta por tipo, para 0, 16, 17 y 40 líneas.

- [x] **T4** — Pruebas golden del servicio de plantilla en `backend/tests/test_plantilla_reporte_unidad.py`. Cubre: RF-1, RF-4, RF-5, RF-6, RF-11.
  **Hecho cuando:** pasan en verde las verificaciones de merges (19+n), alturas, estilos copiados de la fila 10, logo presente, separador y firmas al final, fecha en `A6`, texto con `=`/`+`/`-`/`@`, caracteres de control y 1000 líneas.

- [x] **T5** — Servicios de consulta INV y REF en `app/services/reportes_unidad.py`. Cubre: RF-2, RF-3, RF-7, RF-12.
  **Hecho cuando:** orden (`descripcion`, `material_id`), filtro `stock_actual > 0`, exclusión de materiales inactivos y U.M. efectiva coinciden con la spec, con pruebas de integración y sin ninguna escritura.

- [x] **T6** — Router `app/api/v1/reportes_unidad.py` (`/reportes/inventario`, `/reportes/referencia`) y registro en `app/main.py`. Cubre: RF-2, RF-3, RF-7, RF-9, RF-10, RF-13.
  **Hecho cuando:** ambos endpoints responden json y xlsx por HTTP, con cabeceras `Content-Disposition` y `Cache-Control: no-store`, 404 sin líneas y 422 sobre 1000 líneas.

- [x] **T7** — Pruebas de API en `backend/tests/test_reportes_unidad.py`. Cubre: RF-8, RF-9, RF-10, RF-12, RF-13.
  **Hecho cuando:** pasan 422 (X-Actor ausente/inválido y parámetros), 403, 404 (Unidad inexistente, inactiva y sin líneas), aislamiento por Unidad, precedencia de errores y la comprobación de que no hay escrituras.

- [x] **T8** — Verificación y congelación contractual del backend (`@qa-agent`, `@sec-ops`). Cubre: RF-1..RF-13.
  **Hecho cuando:** `pytest` backend está al 100%, `mypy` limpio, el contrato OpenAPI queda congelado y `openspec validate 2026-10-28-reportes-inventario-referencia --strict` da 0 violaciones (validación acotada a este paquete por decisión del usuario; las specs maestras legacy quedan fuera de alcance).

- [x] **T9** — Frontend: tipos, servicio, hooks (lectura y exportación) y `queryKeys`. Cubre: RF-7, RF-15.
  **Hecho cuando:** los tests vitest de la capa de estado pasan, incluidos 404, 422, 403 y reinicio al cambiar de Unidad.

- [x] **T10** — Componentes: prop `mostrarFechas` en `ReporteSubseccion`, `ReporteInventarioTable`, `ReporteInventarioSeccion` y botones `Exportar XLSX (INV)` / `Exportar XLSX (REF)` con feedback. Cubre: RF-14, RF-15.
  **Hecho cuando:** los tests de componentes (incluida accesibilidad: `aria-describedby`, `aria-busy`) pasan y los tests existentes de Entrega, Consumo y Actividades siguen en verde.

- [x] **T11** — Integrar la pestaña INVENTARIO en `frontend/src/pages/Reportes.tsx`. Cubre: RF-14.
  **Hecho cuando:** la vista coincide con la captura `docs/REPORTE_INVENTARIO&REFERNCIA.png`, el selector de Unidad es compartido y cambiarlo reinicia el estado de exportación.

- [x] **T12** — Calidad del frontend (`@qa-agent`). Cubre: RF-14, RF-15.
  **Hecho cuando:** `npm run build` (`tsc -b` + `vite build`) y `eslint` terminan con 0 errores y 0 warnings, y `vitest run` está al 100%.

- [x] **T13** — Fase 8: validación y auditoría (`@tester`, `@arq-reviewer`, `@auditor`, `@qa-agent`). Cubre: RF-1..RF-15.
  **Hecho cuando:** existen el informe de drift y la matriz RF → prueba, constan las aprobaciones de `@arq-reviewer`, `@auditor` y `@qa-agent`, y se promueven las specs y se archiva el paquete.
