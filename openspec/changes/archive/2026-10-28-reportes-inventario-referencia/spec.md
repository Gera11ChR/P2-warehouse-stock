# Spec — Reportes de Inventario y Referencia (XLSX)

Fase 3 (Especificación) + Fase 4 (Clarificación). Requisitos en sintaxis EARS;
cada `RF-n` lleva su alias constitucional `[REQ-REPINV-NNN]` (§1.5).

## Decisiones de clarificación (Fase 4)
- **INV** = stock actual de la Unidad (`inventario_equipos`).
- **REF** = `referencia_materiales.cantidad_semanal` de la Unidad.
- **Filtros:** solo Unidad. Sin Desde / Hasta / Acta.
- **Columnas:** exactamente CANTIDAD, U.M., DESCRIPCIÓN, en ese orden. Está
  PROHIBIDA la columna Categoría u otra variante.
- **Mapeo en plantilla:** respeta los encabezados rotulados: CANT.→`A`,
  U.M.→`B:D` (combinada), DESCRIPCION→`E`.

## Historias de usuario
- **HU-1:** Como operador, quiero exportar el inventario actual de mi Unidad
  en el acta corporativa, para imprimirla y firmarla.
- **HU-2:** Como operador, quiero exportar la Referencia semanal de mi Unidad
  en su acta corporativa, para la misma firma.

## Geometría de las plantillas (verificada)
| Zona | Contenido |
|---|---|
| `E4` | Título fijo (`ACTA DE INVENTARIO` / `ACTA DE REFERENCIA`). No se modifica. |
| `A6` | `FECHA: DD / MES / AAAA`. |
| Fila 9 | Encabezado: `A9`=CANT., `B9:D9`=U.M., `E9`=DESCRIPCION. |
| Filas 10–25 | 16 filas de datos, `B:D` combinada por fila. |
| Fila 26 | Separador sin bordes (`B26:D26` combinada). |
| Fila 27 | Firmas (`A27:E27` combinada, altura 105.6). |
| Logo | `OneCellAnchor` en `E1` (fila 0). |

## Requisitos funcionales

| ID | Requisito (EARS) |
|---|---|
| **RF-1** `[REQ-REPINV-001]` | **Ubiquitous.** El sistema SIEMPRE cargará `REPORTE INVENTARIO.xlsx` o `REPORTE REFERENCIA.xlsx` desde `backend/app/templates/` e inyectará datos en ellas, sin generar jamás un workbook desde cero; conservará estilos, celdas combinadas y el logo embebido. |
| **RF-2** `[REQ-REPINV-002]` | **Event-driven.** CUANDO un actor autorizado solicite `GET /api/v1/reportes/inventario?equipo_id=N&formato=xlsx`, el sistema responderá un XLSX con una fila por material activo de la Unidad con `stock_actual > 0`: CANT.=stock actual, U.M.=U.M. efectiva de la Unidad, DESCRIPCION=descripción del catálogo. |
| **RF-3** `[REQ-REPINV-003]` | **Event-driven.** CUANDO un actor autorizado solicite `GET /api/v1/reportes/referencia?equipo_id=N&formato=xlsx`, el sistema responderá un XLSX con una fila por línea de Referencia de la Unidad cuyo material esté activo: CANT.=`cantidad_semanal`. |
| **RF-4** `[REQ-REPINV-004]` | **Ubiquitous.** El sistema SIEMPRE escribirá en `A6` el texto `FECHA: DD / MES / AAAA` con la fecha actual en la zona horaria `REPORTES_TZ`. |
| **RF-5** `[REQ-REPINV-005]` | **Ubiquitous.** El sistema SIEMPRE poblará únicamente CANT. (`A`), U.M. (`B:D`) y DESCRIPCION (`E`), en ese orden; NUNCA generará columna de categoría. |
| **RF-6** `[REQ-REPINV-006]` | **State-driven.** MIENTRAS el número de líneas `L` exceda 16, el sistema insertará `L−16` filas antes de la fila 26, copiando de la fila 10 estilo (A–E), altura y combinación `B:D`, y desplazará separador, firmas, merges, alturas e imágenes ancladas bajo el punto de inserción, ANTES de inyectar datos. Con `L ≤ 16` las filas sobrantes quedan como en la plantilla. |
| **RF-7** `[REQ-REPINV-007]` | **Option-driven.** DONDE `formato=json` (valor por defecto), el sistema devolverá las mismas líneas, con el mismo orden (`descripcion`, `material_id`), que el XLSX; esa respuesta es la fuente única de la tabla de la UI. |
| **RF-8** `[REQ-REPINV-008]` | **Unwanted behavior.** SI `equipo_id` falta o es inválido, ENTONCES 422; SI el header `X-Actor` falta o es inválido, ENTONCES 422 sin consultar la base de datos (convención de la plataforma, RF-3 de seguridad: la identidad no es autenticada sino validada, por lo que no existe el 401); SI la Unidad no existe o está inactiva, ENTONCES 404; SI el actor no pertenece a la Unidad (y no es administrador), ENTONCES 403. Precedencia: validación → existencia/actividad de la Unidad → pertenencia. |
| **RF-9** `[REQ-REPINV-009]` | **Unwanted behavior.** SI `formato=xlsx` y no hay líneas, ENTONCES el sistema responderá 404 (`BusinessRuleError`) y no generará archivo. |
| **RF-10** `[REQ-REPINV-010]` | **Unwanted behavior.** SI las líneas exceden 1000, ENTONCES el sistema responderá 422 con coordenadas y no generará archivo. |
| **RF-11** `[REQ-REPINV-011]` | **Ubiquitous.** El sistema SIEMPRE sanitizará todo texto inyectado: prefijo `'` si, sin espacios líderes, comienza por `=`, `+`, `-` o `@`, y eliminará los caracteres de control no permitidos por XLSX. |
| **RF-12** `[REQ-REPINV-012]` | **Ubiquitous.** El sistema SIEMPRE operará en solo lectura: sin escrituras, sin `FOR UPDATE`, sin aritmética de stock ni acceso al ledger; transportará cantidades `Decimal` de hasta 3 decimales sin redondeo. |
| **RF-13** `[REQ-REPINV-013]` | **Ubiquitous.** El sistema SIEMPRE responderá el XLSX con `Content-Disposition: attachment; filename="acta-{inventario\|referencia}-unidad-{equipo_id}-{YYYY-MM-DD}.xlsx"` (construido solo con constantes, id numérico y fecha) y `Cache-Control: no-store`. |
| **RF-14** `[REQ-REPINV-014]` | **Event-driven.** CUANDO el usuario abra Reportes, la UI mostrará la pestaña **INVENTARIO** (tras Actividades) con selector de Unidad y tabla CANTIDAD / U.M. / DESCRIPCIÓN, sin filtros Desde/Hasta/Acta. |
| **RF-15** `[REQ-REPINV-015]` | **State-driven.** MIENTRAS no haya Unidad seleccionada, o la lista esté cargando, vacía o en error, los botones `Exportar XLSX (INV)` y `Exportar XLSX (REF)` estarán deshabilitados con el motivo visible y asociado por `aria-describedby`; MIENTRAS una exportación esté en curso, ambos se bloquearán con `aria-busy` y la UI mostrará feedback de éxito o error. |

## Reglas de inyección de datos en Excel
1. Fecha en `A6` (RF-4); el título `E4` no se toca.
2. Línea `i` (base 0) va en la fila `10 + i`: `A`=cantidad (numérica),
   `B`=U.M. (texto, merge `B:D`), `E`=descripción (texto).
3. Capacidad base 16 (filas 10–25). Desborde según RF-6.
4. U.M. nula se escribe vacía; no se inventa valor.
5. Todo texto pasa por sanitización (RF-11); los números no.
6. Filas de datos no usadas conservan el estilo de la plantilla.

## Casos límite
- 0 líneas (404), 16 (sin inserción), 17 (1 fila nueva), 40, 1000 y 1001 (422).
- Material sin U.M.; cantidad con 3 decimales; cantidad entera.
- Descripción que empieza por `=cmd`, `+`, `-` o `@`.
- Descripción con caracteres de control.
- Unidad inactiva; Referencia vacía; material inactivo con Referencia.
- Cambio de Unidad durante una descarga en curso.
- Fecha cercana a medianoche respecto a `REPORTES_TZ`.
- Descripciones largas: sin ajuste de línea, igual que la plantilla.

## Criterios de finalización
- Cada `RF-n` tiene al menos una prueba automática (§7.1).
- Pruebas backend y frontend al 100% de aprobación.
- Build del frontend (`tsc -b` + `vite build`) con 0 errores y 0 warnings.
- `openspec validate 2026-10-28-reportes-inventario-referencia --strict` con 0 violaciones (validación acotada al paquete por decisión del usuario en T8; el comando global `--specs` falla por deuda legacy de las specs maestras 001/003, ajena a este paquete).
- Invariantes constitucionales intactas: no hay escrituras ni cambios de saldo.
- Zero-Drift entre `spec.md`, `plan.md`, `tasks.md` y las pruebas.
