# Plan — Paridad de Reportes Inventario / Referencia y corrección de actas de Entrega

Fase 5 (Planificación). Backend-First, sin DDL ni migración.

## 1. Principios
- **D-1:** solo lectura; sin Stored Functions ni locks.
- **D-2:** los endpoints `/reportes/inventario` y `/reportes/referencia` no cambian; el OpenAPI debe quedar idéntico al snapshot vigente.
- **D-3:** la geometría de cada plantilla (fecha, título) es dato por formato, no un valor por defecto compartido.
- **D-4:** no hay validación de plantilla en tiempo de ejecución; el guard es una prueba de contrato (RF-5).
- **D-5:** `insertar_filas_de_datos` conserva sus valores numéricos de columna (merge 2→4); solo se renombran las constantes para reflejar el nuevo mapeo.

## 2. Extracción de datos (sin cambios; `@dba-guard` no se activa)
- **Inventario:** `inventario_equipos` JOIN `catalogo_materiales` activo; LEFT JOIN `equipo_material_config` y `ums` con `COALESCE(ums.nombre, catalogo.u_m)`; `stock_actual > 0`; `ORDER BY descripcion, material_id`.
- **Referencia:** `referencia_materiales.cantidad_semanal` mediante `referencia_svc.listar_referencia`.

## 3. Contratos de API (Pydantic v2, sin cambios)
`GET /api/v1/reportes/{inventario|referencia}`
- Query `FiltrosReporteUnidad` (`extra="forbid"`): `equipo_id: int` (`gt=0`, `le=2147483647`), `formato: Literal["json","xlsx"] = "json"`.
- 200 json → `ReporteUnidadOut{equipo_id, equipo_nombre, fecha, lineas: [LineaReporteUnidadOut{material_id, cantidad, u_m, descripcion}]}`.
- 200 xlsx → bytes, `Content-Disposition` y `Cache-Control: no-store`.
- Errores: 403, 404, 422 con `BusinessRuleError` (precedencia: validación → Unidad → pertenencia).

Los endpoints de Entrega y Consumo (`/reportes/entrega`, `/reportes/consumo`) tampoco cambian de contrato; solo cambia el contenido del XLSX.

## 4. Inyección con `openpyxl` (corrección en `plantilla_reporte.py`)

### Geometría por formato
| Formato | `celda_fecha` | `celda_titulo` | Datos | Estilo |
|---|---|---|---|---|
| normal | `A6` | `A2` | 10–25 | 10 |
| extenso | `A5` | `B2` | 9–28 | 10 |

`_Geometria` conserva sus campos; `_GEOMETRIA["normal"]` y `["extenso"]` pasan a fijar `celda_fecha`/`celda_titulo` explícitamente.

### Columnas
Constantes: `_COL_CANT=1`, `_COL_UM=2`, `_COL_UM_FIN=4`, `_COL_DESC=5`. Por línea:
`A`=CANT. (numérica), `B`=U.M. sanitizada (merge B:D), `E`=DESCRIPCIÓN sanitizada.
Se actualizan las llamadas a `insertar_filas_de_datos` y a `_uniformar_estilo_fila` sin cambiar su comportamiento.

### Riesgos
| Riesgo | Mitigación |
|---|---|
| Regresión del desborde en Extenso (merges B9:D9…B28:D28, bloque COLABORADORES) | Pruebas golden con 20, 21 y 40 líneas |
| Regresión en Inventario/Referencia por tocar helpers compartidos | `test_plantilla_reporte_unidad.py` y `test_reportes_unidad.py` deben pasar sin cambios |
| Las plantillas vuelven a editarse a mano | Prueba de contrato (RF-5) |
| Inyección de fórmulas | `sanitizar_celda` + `ILLEGAL_CHARACTERS_RE` (sin cambios) |
| Tests existentes de Entrega asumen el mapeo viejo | Se enmiendan en la misma fase (T3, T4), según §1.3 de la Constitución |

### Pruebas que se enmiendan (Zero-Drift)
- `backend/tests/test_plantilla_reporte.py`: mapeo de columnas, `A5`→celda por formato, título, celda maliciosa (`B10`/`E10`).
- `backend/tests/test_reportes.py`: aserciones de columnas y fecha.

## 5. Frontend (solo tras congelar el backend en T6)
- `Reportes.tsx`: `label: 'Inventario'`.
- `ReporteDocumentoSelector.tsx` (nuevo): selector **Documento** (Inventario | Referencia), por defecto Inventario, mismo estilo que el selector de Acta; se inyecta por el slot `acciones` de `ReporteSubseccion`.
- `ReporteSubseccion.tsx`: prop opcional retrocompatible para el texto de la opción vacía del selector de Unidad («Selecciona una Unidad» en lugar de «Todos»). Sin la prop, comportamiento idéntico.
- `ReporteInventarioSeccion.tsx`: estado `documento`; `useReporteUnidad(documento, equipoId)` alimenta la tabla; un único botón.
- `ReporteUnidadExportButtons.tsx`: un solo botón con etiqueta `Exportar XLSX (INV|REF)`, `aria-busy` mientras exporta y `aria-describedby` al motivo.
- Hooks, servicio y `queryKeys` se conservan. Cambiar Unidad o Documento llama `reiniciar()` de la exportación.
- El frontend no calcula ni agrega datos. No se aplican los tokens de `Structure.txt` (otro paquete).

## 6. Verificación
| Capa | Prueba |
|---|---|
| Contrato de plantillas | Encabezados, fecha y título de las 4 plantillas |
| Servicio de plantilla | Golden: columnas, fecha, título, merges, alturas, logo, firmas/colaboradores desplazados |
| API Entrega/Consumo | Suite `test_reportes.py` enmendada |
| Regresión Inventario/Referencia | Suites existentes sin cambios |
| Contrato OpenAPI | `cmp` vivo vs snapshot vigente |
| Frontend | vitest: selector, tabla, botón único, motivos, reinicio, a11y |
| Gate final | `pytest`, `mypy`, `vitest`, `eslint --max-warnings 0`, `tsc -b` + `vite build`, `openspec validate <paquete> --strict` |

Nota: `openspec validate --specs --strict` global (Constitución §7.2.3) puede arrastrar deuda ajena a este paquete; su estado se comprueba antes de T13 y, si falla, se consulta al usuario.

## 7. Trazabilidad RF → componente
| RF | Componente |
|---|---|
| 1, 2, 3, 4 | `plantilla_reporte.py` |
| 5 | prueba de contrato de plantillas |
| 6 | `Reportes.tsx` |
| 7 | `ReporteDocumentoSelector`, `ReporteSubseccion` |
| 8, 9, 10, 11, 12 | `ReporteInventarioSeccion`, `ReporteUnidadExportButtons`, hooks |
