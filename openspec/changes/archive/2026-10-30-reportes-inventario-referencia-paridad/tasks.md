# Tasks — Paridad de Reportes Inventario / Referencia y corrección de actas de Entrega

Fase 6 (Tareas). Ejecución atómica: **una tarea por interacción**. Al
terminar, se marca `[x]`, se muestra el resumen del código modificado y el
agente se detiene hasta recibir confirmación explícita del usuario (pausa
obligatoria para el cambio manual de modelo).

Backend-First: T1–T6 (backend) deben completarse y congelarse antes de T7–T12 (frontend).

- [x] **T1** — Prueba de contrato de plantillas: encabezados (CANT./U.M./DESCRIPCION), celda de fecha y celda de título de las 4 plantillas (`@tester`). Cubre: RF-5.
  **Hecho cuando:** la prueba pasa para Inventario y Referencia y falla de forma explícita para Normal y Extenso (rojo esperado, evidencia del defecto).

- [x] **T2** — Geometría por formato y mapeo A / B:D / E en `plantilla_reporte.py` (`@coder`, `@sec-ops`). Cubre: RF-1, RF-2, RF-3, RF-4.
  **Hecho cuando:** la prueba de T1 pasa y `generar_reporte_unidad` produce una salida equivalente a la actual (sin cambios en Inventario/Referencia).

- [x] **T3** — Enmendar `backend/tests/test_plantilla_reporte.py` y añadir pruebas golden: Normal con 3, 16 y 17 líneas; Extenso con 3, 20, 21 y 40 (`@tester`). Cubre: RF-1..RF-4.
  **Hecho cuando:** verifican columnas, fecha, título, merges, alturas, logo y bloques inferiores desplazados, y pasan en verde.

- [x] **T4** — Enmendar `backend/tests/test_reportes.py` (API de Entrega y Consumo) (`@tester`). Cubre: RF-1, RF-2, RF-3.
  **Hecho cuando:** el 100 % de la suite de reportes del backend pasa.

- [x] **T5** — Revisión `@sec-ops` y regresión de Inventario y Referencia. Cubre: RF-1, RF-4.
  **Hecho cuando:** `test_plantilla_reporte_unidad.py` y `test_reportes_unidad.py` pasan sin modificaciones, la sanitización sigue activa y `mypy` queda limpio.

- [x] **T6** — Verificación y congelación del backend (`@qa-agent`). Cubre: RF-1..RF-5.
  **Hecho cuando:** `pytest` backend al 100 %, `cmp` del OpenAPI vivo contra el snapshot vigente idéntico, y `openspec/openspec.yaml` documenta la geometría y el mapeo corregidos.

- [x] **T7** — Rótulo «Inventario» en `Reportes.tsx` y sus tests (`@ui-agent`). Cubre: RF-6.
  **Hecho cuando:** el test de pestañas busca «Inventario» y los tests de Entrega, Consumo y Actividades siguen en verde.

- [x] **T8** — `ReporteDocumentoSelector` y prop opcional del texto de la opción vacía de Unidad en `ReporteSubseccion` (`@ui-agent`, `@ux-agent`). Cubre: RF-7.
  **Hecho cuando:** los tests de componente (a11y, teclado, valor por defecto Inventario) pasan y, sin la prop, Entrega, Consumo y Actividades se renderizan igual.

- [x] **T9** — Refactor de `ReporteInventarioSeccion` y `ReporteUnidadExportButtons`: documento elegido, vista previa y botón único dinámico (`@state-agent`, `@ui-agent`). Cubre: RF-8, RF-9, RF-10, RF-11.
  **Hecho cuando:** pasan los casos Referencia vacía, Inventario sin stock, sin Unidad, carga, error, 404, 422 y 403, con `aria-busy` y `aria-describedby`.

- [x] **T10** — Reinicio del feedback de exportación al cambiar Unidad o Documento (`@state-agent`). Cubre: RF-12.
  **Hecho cuando:** un test comprueba que el aviso de otra Unidad o documento no persiste.

- [x] **T11** — Enmendar los tests de frontend que asumen dos botones (`@tester`). Cubre: RF-9, RF-10.
  **Hecho cuando:** `vitest run` pasa al 100 %.

- [x] **T12** — Calidad del frontend (`@qa-agent`). Cubre: RF-6..RF-12.
  **Hecho cuando:** `npm run build` (`tsc -b` + `vite build`) y `eslint . --max-warnings 0` terminan con 0 errores y 0 avisos, y `vitest run` está al 100 %.

- [x] **T13** — Fase 8: informe de drift, matriz RF → prueba, `openspec validate <paquete> --strict`, aprobaciones y archivado (`@auditor`, `@arq-reviewer`, `@tester`, `@qa-agent`). Cubre: RF-1..RF-12.
  **Hecho cuando:** existe el informe de drift sin hallazgos abiertos, constan las aprobaciones, el estado de `openspec validate --specs --strict` global está documentado (y consultado con el usuario si falla por deuda ajena), y el paquete queda promovido y archivado.
