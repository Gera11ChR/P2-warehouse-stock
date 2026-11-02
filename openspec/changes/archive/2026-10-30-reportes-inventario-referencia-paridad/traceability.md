# Traceability — Reportes Inventario / Referencia y paridad de actas

All cited test files and test names were checked against the existing working tree. Paths are repository-relative; `::` separates the file from the exact test name.

## RF → automated verification

| RF | Constitutional ID | Backend verification | Frontend verification |
|---|---|---|---|
| RF-1 | REQ-REPACTA-001 | `backend/tests/test_plantilla_reporte.py::test_inyeccion_sobre_plantilla_conserva_estilo_merges_y_logo`; `backend/tests/test_plantilla_reporte.py::test_RF_1_RF_2_RF_3_RF_4_golden_limites_columnas_fecha_titulo_merges_alturas_logo_y_bloques` | — |
| RF-2 | REQ-REPACTA-002 | `backend/tests/test_plantilla_reporte.py::test_inyeccion_sobre_plantilla_conserva_estilo_merges_y_logo`; `backend/tests/test_plantilla_reporte.py::test_RF_1_RF_2_RF_3_RF_4_golden_limites_columnas_fecha_titulo_merges_alturas_logo_y_bloques` | — |
| RF-3 | REQ-REPACTA-003 | `backend/tests/test_plantilla_reporte.py::test_acta_de_consumo_ajusta_el_titulo`; `backend/tests/test_plantilla_reporte.py::test_RF_1_RF_2_RF_3_RF_4_golden_limites_columnas_fecha_titulo_merges_alturas_logo_y_bloques` | — |
| RF-4 | REQ-REPACTA-004 | `backend/tests/test_plantilla_reporte.py::test_desborde_inserta_filas_y_desplaza_firmas_merges_y_logo`; `backend/tests/test_plantilla_reporte.py::test_RF_1_RF_2_RF_3_RF_4_golden_limites_columnas_fecha_titulo_merges_alturas_logo_y_bloques` | — |
| RF-5 | REQ-REPACTA-005 | `backend/tests/test_plantilla_reporte_contrato.py::test_RF_5_contrato_plantillas_encabezado_fecha_titulo_e_inyeccion` (parametrized over Normal, Extenso, Inventario and Referencia) | — |
| RF-6 | REQ-REPINV-016 | — | `frontend/src/components/__tests__/ReportesInventarioTab.test.tsx::es la cuarta pestaña, tras Actividades` |
| RF-7 | REQ-REPINV-017 | — | `frontend/src/components/__tests__/ReportesInventarioTab.test.tsx::al abrirla: Unidad y Documento (Inventario) sin Desde/Hasta/Acta, botón único INV y la tabla de 3 columnas`; `frontend/src/components/__tests__/ReporteDocumentoSelector.test.tsx::tiene exactamente dos opciones: Inventario y Referencia, en ese orden, sin opción vacía`; `frontend/src/components/__tests__/ReporteDocumentoSelector.test.tsx::valor por defecto «inventario» deja seleccionada la opción Inventario` |
| RF-8 | REQ-REPINV-018 | `backend/tests/test_reportes_unidad.py::test_lineas_inventario_orden_filtro_y_um_efectiva`; `backend/tests/test_reportes_unidad.py::test_lineas_referencia_cantidad_semanal_y_orden` | `frontend/src/components/__tests__/ReporteInventarioSeccion.test.tsx::por defecto Documento = Inventario: una sola consulta INV, tabla con las filas del servidor y botón INV`; `frontend/src/components/__tests__/ReporteInventarioSeccion.test.tsx::cambiar a Referencia consulta REF, muestra solo sus filas y el botón pasa a REF`; `frontend/src/components/__tests__/ReporteInventarioTable.test.tsx::renderiza las líneas en el orden recibido, sin reordenar ni recalcular` |
| RF-9 | REQ-REPINV-019 | `backend/tests/test_reportes_unidad.py::test_api_cabeceras_de_descarga` | `frontend/src/components/__tests__/ReporteInventarioSeccion.test.tsx::INV: el botón único descarga el XLSX de inventario y anuncia el archivo`; `frontend/src/components/__tests__/ReporteInventarioSeccion.test.tsx::REF: tras cambiar a Referencia, el botón único descarga su XLSX y no el de Inventario`; `frontend/src/components/__tests__/ReporteUnidadExportButtons.test.tsx::al pulsar el botón invoca onExport una sola vez` |
| RF-10 | REQ-REPINV-020 | — | `frontend/src/components/__tests__/ReporteInventarioSeccion.test.tsx::no consulta nada, pide seleccionar Unidad y el botón único queda deshabilitado con motivo accesible`; `frontend/src/components/__tests__/ReporteInventarioSeccion.test.tsx::mientras carga el documento elegido: botón deshabilitado con el motivo visible y asociado`; `frontend/src/components/__tests__/ReporteInventarioSeccion.test.tsx::Inventario sin stock: botón deshabilitado con su motivo y mensaje genérico de tabla vacía`; `frontend/src/components/__tests__/ReporteInventarioSeccion.test.tsx::Inventario con error (403): aviso fail-closed, botón bloqueado con motivo y sin estado vacío`; `frontend/src/components/__tests__/ReporteInventarioSeccion.test.tsx::Referencia con error: mensaje y motivo propios de Referencia, sin estado vacío ni botón habilitado`; `frontend/src/components/__tests__/ReporteUnidadExportButtons.test.tsx::describedBy asocia el motivo visible; sin él el atributo no existe` |
| RF-11 | REQ-REPINV-021 | `backend/tests/test_reportes_unidad.py::test_api_404_sin_lineas_solo_en_xlsx` (Referencia parameterization) | `frontend/src/components/__tests__/ReporteInventarioSeccion.test.tsx::Referencia vacía (RF-11): aviso propio, botón REF deshabilitado sin descarga y sin mensaje genérico de Inventario`; `frontend/src/components/__tests__/ReportesInventarioTab.test.tsx::RF-10/RF-11: Referencia vacía muestra su aviso, mantiene REF deshabilitado y no descarga` |
| RF-12 | REQ-REPINV-022 | — | `frontend/src/components/__tests__/ReporteInventarioSeccion.test.tsx::cambiar de Unidad borra el aviso de la exportación anterior y consulta el documento elegido de la nueva Unidad`; `frontend/src/components/__tests__/ReporteInventarioSeccion.test.tsx::cambiar de Documento borra el aviso anterior y actualiza consulta y etiqueta`; `frontend/src/components/__tests__/ReporteInventarioSeccion.test.tsx::cambiar de Documento (INV→REF) con la descarga INV en vuelo: oculta el estado viejo y no muestra su éxito bajo REF`; `frontend/src/components/__tests__/ReporteInventarioSeccion.test.tsx::cambiar de Unidad (5→6) con la descarga en vuelo: no expone el feedback de la Unidad anterior` |

## Quality gates already evidenced

| Gate | Evidence |
|---|---|
| Backend `pytest` | **760 passed** |
| Backend `mypy app` | **Clean; 64 files** |
| OpenAPI live vs snapshot | **Identical by `cmp`** against `openspec/changes/archive/2026-10-28-reportes-inventario-referencia/openapi.snapshot.json` |
| Frontend `vitest run` | **72 files / 798 tests passed** |
| Frontend `eslint . --max-warnings 0` | **Clean; 0 errors and 0 warnings** |
| Frontend `pnpm run build` (`tsc -b && vite build`) | **Clean** |

## ADDED-only delta rationale

REQ-REPACTA-001..005 and REQ-REPINV-016..022 are new immutable requirement identifiers introduced by this package. No existing REQ-REPINV-001..015 requirement or scenario is replaced, and the API contracts remain unchanged; therefore this delta requires no MODIFIED section.
