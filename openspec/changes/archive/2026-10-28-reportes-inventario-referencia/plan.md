# Plan — Reportes de Inventario y Referencia (XLSX)

Fase 5 (Planificación). Backend-First, sin DDL ni migración.

## 1. Principios
- **D-1:** una sola fuente por reporte; `json` y `xlsx` comparten servicio de consulta.
- **D-2:** servicio de plantilla separado (`plantilla_reporte_unidad`), porque cambian las columnas y la geometría respecto a las actas Normal/Extenso.
- **D-3:** los helpers de desplazamiento de filas de `plantilla_reporte` se promueven a API pública en lugar de importar símbolos privados.
- **D-4:** solo lectura: sin migración, sin locks, sin Stored Functions.

## 2. Manejo de `openpyxl` y filas dinámicas

### Geometría (constantes del servidor)
| Constante | Valor |
|---|---|
| `primera_fila` | 10 |
| `ultima_fila` | 25 (capacidad base 16) |
| `fila_estilo` | 10 |
| `celda_fecha` | `A6` |
| Columnas | CANT.=`A` (1), U.M.=`B:D` (2–4), DESCRIPCION=`E` (5) |

Las rutas de plantilla son un `dict` constante `{"inventario": "REPORTE INVENTARIO.xlsx", "referencia": "REPORTE REFERENCIA.xlsx"}`; ningún dato de usuario participa en la ruta.

### Algoritmo
1. `load_workbook(TEMPLATES_DIR / plantilla)`; hoja activa `Hoja 1`.
2. `exceso = len(lineas) - 16`. Si `exceso > 0`, `insertar_filas_de_datos(ws, geo, 26, exceso)`:
   1. Desanclar los merges con `min_row >= 26` y recordarlos.
   2. `move_range(A26:{max_col}{max_row}, rows=exceso, translate=False)`, que mueve valor y estilo.
   3. Desplazar `row_dimensions[].height` de abajo hacia arriba.
   4. Re-crear los merges desplazados `exceso` filas (separador y firmas).
   5. Para cada fila nueva: copiar `_style` de la fila 10 (A–E), crear merge `B:D` y copiar la altura de la fila 10.
   6. Re-anclar imágenes ancladas en o bajo el punto de inserción (el logo está en la fila 0 y no se mueve).
3. Escribir la fecha en `A6`.
4. Para cada línea: `A`=cantidad (`Decimal`/numérica), `B`=U.M. sanitizada, `E`=descripción sanitizada. Las filas de la plantilla original ya son uniformes (verificado), por lo que no se requiere uniformar estilo adicional.
5. `wb.save(BytesIO)` y devolver bytes.

### Riesgos y mitigaciones
| Riesgo | Mitigación |
|---|---|
| `insert_rows` no mueve merges, alturas ni anclas | Se reutiliza el desplazamiento manual probado. |
| Pillow ausente descarta el logo en silencio | Pillow fijado (13.0.0) y test de presencia de imagen. |
| Inyección de fórmulas | `sanitizar_celda` (`=`, `+`, `-`, `@`). |
| `IllegalCharacterError` por caracteres de control | `ILLEGAL_CHARACTERS_RE.sub("", texto)` antes de sanitizar. |
| CPU-bound en el event loop | `run_in_threadpool`. |
| Libros enormes | Límite de 1000 líneas (RF-10). |

## 3. Contratos de API (FastAPI / Pydantic v2)

`GET /api/v1/reportes/inventario` y `GET /api/v1/reportes/referencia`.

**Query** (modelo con `extra="forbid"`):
- `equipo_id: int` requerido, `gt=0`, `le=2147483647`.
- `formato: Literal["json", "xlsx"] = "json"`.

**Respuestas:**
- `200 json` → `ReporteUnidadOut`:
  ```
  equipo_id: int
  equipo_nombre: str
  fecha: date            # fecha actual en REPORTES_TZ
  lineas: list[LineaReporteUnidadOut]
  LineaReporteUnidadOut { material_id: int, cantidad: CantidadDecimal, u_m: str | None, descripcion: str }
  ```
  Todos los modelos de salida con `extra="forbid"`.
- `200 xlsx` → bytes, `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`, `Content-Disposition` y `Cache-Control: no-store` (RF-13).
- Errores con `BusinessRuleError`/`AuthorizationError` y cuerpo determinista: 403, 404 (Unidad inexistente o sin líneas), 422 (validación —incluido `X-Actor` ausente/inválido— o más de 1000 líneas).

**Orden de precedencia:** validación (422, incluido el header `X-Actor` por convención de la plataforma) → Unidad existe y activa (404) → `assert_equipo_access` (403).

## 4. Capas backend

| Archivo | Responsabilidad |
|---|---|
| `app/schemas/reporte_unidad.py` (nuevo) | Query y DTOs de salida. |
| `app/services/plantilla_reporte_unidad.py` (nuevo) | Inyección sobre plantilla (sección 2). `generar_reporte_unidad(tipo, fecha, lineas) -> bytes`. |
| `app/services/reportes_unidad.py` (nuevo) | Consultas INV y REF, que devuelven `list[LineaReporteUnidadOut]`. |
| `app/api/v1/reportes_unidad.py` (nuevo) | Router; se registra en `app/main.py`. |
| `app/services/plantilla_reporte.py` (modificado) | Exponer como públicos `desplazar_filas` e `insertar_filas_de_datos` (parametrizando columnas) sin cambiar su comportamiento; los alias privados se mantienen para no romper llamadas y tests existentes. |

### Consultas (solo lectura)
- **INV:** `inventario_equipos` JOIN `catalogo_materiales` activo; LEFT JOIN `equipo_material_config` y `ums` para `COALESCE(ums.nombre, catalogo.u_m)`; `WHERE equipo_id=:id AND stock_actual > 0`; `ORDER BY descripcion, material_id`.
- **REF:** se reutiliza `referencia_svc.listar_referencia` para no duplicar la U.M. efectiva; mismo orden.

### Seguridad (`@sec-ops`)
- Default-deny: actor obligatorio.
- Unidad activa y `assert_equipo_access`, como en `api/v1/referencia.py`.
- Nombre de archivo y ruta de plantilla solo con constantes y ids numéricos.
- Sin eventos de auditoría de mutación (no hay mutación); log estructurado de la exportación con correlación.

### Fecha
`datetime.now(ZoneInfo(REPORTES_TZ)).date()`, reutilizando `app.config.REPORTES_TZ`.

## 5. Frontend (solo tras congelar el contrato)
- `Reportes.tsx`: nueva pestaña `{ value: 'inventario', label: 'INVENTARIO' }` tras Actividades; reutiliza `equipoId` compartido.
- `ReporteSubseccion.tsx`: prop retrocompatible `mostrarFechas` (por defecto `true`); el slot `acciones` existente aloja los dos botones.
- Nuevos: `ReporteInventarioSeccion`, `ReporteInventarioTable`, botones `Exportar XLSX (INV)` / `Exportar XLSX (REF)`, hook `useExportarReporteUnidad(tipo)`, hook de lectura, servicio, tipos y `queryKeys`.
- El motivo de deshabilitado del botón REF se apoya en el endpoint `formato=json` de referencia; el frontend no calcula ni agrega datos.
- Estado: `idle → loading → success | error` con `httpStatus` y `detalle`; se reinicia al cambiar de Unidad.
- Los componentes de Entrega, Consumo y Actividades no cambian de comportamiento.

## 6. Verificación
| Capa | Prueba |
|---|---|
| Servicio de plantilla | Pruebas "golden" para 0, 16, 17, 40 y 1000 líneas: merges (19+n), alturas, estilos, logo presente, firmas al final, texto con `=` y caracteres de control. |
| Consultas | Orden, filtro `stock>0`, material inactivo, U.M. efectiva. |
| API | 401, 403, 404, 422, aislamiento por Unidad, ausencia de escrituras, cabeceras. |
| Frontend | vitest de hooks, tabla, botones, accesibilidad; los tests existentes siguen en verde. |
| Gate final | `pytest` 100%, `mypy`, `tsc -b` + `vite build` sin warnings, `openspec validate --specs --strict`. |

## 7. Trazabilidad RF → componente
| RF | Componente |
|---|---|
| 1, 4, 5, 6, 11 | `plantilla_reporte_unidad` |
| 2, 3, 7, 12 | `reportes_unidad` + router |
| 8, 9, 10, 13 | router |
| 14, 15 | frontend |
