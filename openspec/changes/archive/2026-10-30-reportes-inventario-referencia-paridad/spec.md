# Spec — Paridad de Reportes Inventario / Referencia y corrección de actas de Entrega

Fase 3 (Especificación) + Fase 4 (Clarificación). Requisitos en sintaxis EARS;
cada `RF-n` lleva su alias constitucional (§1.5).

## Decisiones de clarificación (Fase 4)
- Paquete delta sobre `reportes_unidad` (ver `openspec/openspec.yaml`).
- Filtros de Inventario/Referencia: solo Unidad + selector **Documento**.
  Sin Desde / Hasta / Acta.
- Se incluye la corrección del mapeo de las actas de Entrega y Consumo.
- Botón de exportación único y dinámico.

## Geometría verificada de las plantillas
| Plantilla | Título | Fecha | Encabezado | Datos | Estilo | Capacidad |
|---|---|---|---|---|---|---|
| `1 ACTA DE REPORTE NORMAL` | `A2` | `A6` | fila 9 | 10–25 | fila 10 | 16 |
| `2 ACTA DE REPORTE EXTENSO` | `B2` (B2:E2) | `A5` | fila 8 | 9–28 | fila 10 | 20 |
| `REPORTE INVENTARIO` / `REPORTE REFERENCIA` | `E4` | `A6` | fila 9 | 10–25 | fila 10 | 16 |

Columnas de todas las plantillas: CANT.=`A`, U.M.=`B:D` (combinada),
DESCRIPCION=`E`.

## Historias de usuario
- **HU-1:** Como operador, quiero que las actas de Entrega y Consumo salgan con
  CANT. | U.M. | DESCRIPCIÓN y la fecha en su lugar, para imprimirlas y firmarlas.
- **HU-2:** Como operador, quiero elegir Inventario o Referencia de una Unidad,
  ver su tabla y exportar el XLSX, igual que en Entrega.

## Requisitos funcionales

| ID | Requisito (EARS) |
|---|---|
| **RF-1** `[REQ-REPACTA-001]` | **Ubiquitous.** El sistema SIEMPRE inyectará en las actas Normal y Extenso la CANT. en `A`, la U.M. en `B:D` y la DESCRIPCIÓN en `E`. |
| **RF-2** `[REQ-REPACTA-002]` | **Ubiquitous.** El sistema SIEMPRE escribirá la fecha en la celda propia de cada plantilla: `A6` en Normal y `A5` en Extenso. |
| **RF-3** `[REQ-REPACTA-003]` | **Event-driven.** CUANDO el tipo de acta sea CONSUMO, el sistema reemplazará el título en `A2` (Normal) o `B2` (Extenso). El título de ENTREGA queda intacto. |
| **RF-4** `[REQ-REPACTA-004]` | **State-driven.** MIENTRAS las líneas excedan la capacidad base (Normal 16, Extenso 20), el sistema insertará filas copiando estilo, altura y combinación `B:D`, y desplazará intactos los bloques inferiores, merges, alturas e imágenes ancladas. |
| **RF-5** `[REQ-REPACTA-005]` | **Ubiquitous.** El sistema SIEMPRE mantendrá una prueba automática de contrato que verifique encabezados (CANT./U.M./DESCRIPCION), celda de fecha y celda de título de las cuatro plantillas, de modo que una edición manual futura se detecte en CI. |
| **RF-6** `[REQ-REPINV-016]` | **Ubiquitous.** La subsección de Reportes se rotulará «Inventario» (no «INVENTARIO»). |
| **RF-7** `[REQ-REPINV-017]` | **Event-driven.** CUANDO el usuario abra Reportes › Inventario, la UI mostrará el selector de Unidad y el selector **Documento** (Inventario \| Referencia; por defecto Inventario), sin Desde, Hasta ni Acta. |
| **RF-8** `[REQ-REPINV-018]` | **State-driven.** MIENTRAS haya una Unidad seleccionada, la UI mostrará la tabla CANTIDAD / U.M. / DESCRIPCIÓN del documento elegido con los datos de `formato=json` del endpoint correspondiente, sin cálculo en el cliente. |
| **RF-9** `[REQ-REPINV-019]` | **Event-driven.** CUANDO el usuario pulse el botón único `Exportar XLSX (INV)` o `Exportar XLSX (REF)` (según el documento elegido), la UI descargará el XLSX de ese documento. |
| **RF-10** `[REQ-REPINV-020]` | **Unwanted behavior.** SI no hay Unidad, o el documento elegido está cargando, vacío o con error, ENTONCES el botón estará deshabilitado con el motivo visible y asociado por `aria-describedby`. |
| **RF-11** `[REQ-REPINV-021]` | **Unwanted behavior.** SI la Unidad no tiene Referencia, ENTONCES la UI mostrará «La Referencia de la Unidad está vacía; no hay nada que exportar» sin ofrecer descarga; la petición directa `formato=xlsx` seguirá respondiendo 404. |
| **RF-12** `[REQ-REPINV-022]` | **Event-driven.** CUANDO el usuario cambie la Unidad o el Documento, la UI reiniciará el feedback de exportación anterior. |

## Reglas de negocio
- Stock y Referencia son saldos actuales: no hay filtros temporales.
- Cantidades con hasta 3 decimales, sin redondeo.
- Solo lectura. Aplican Constitución §3.1, §3.2 y §3.5.
- Los `[REQ-REPINV-001..015]` vigentes de backend no se modifican.

## Manejo de excepciones
| Caso | Resultado |
|---|---|
| Unidad sin Referencia | RF-11 |
| Unidad sin stock (Inventario) | Botón deshabilitado con motivo (RF-10) |
| Unidad inactiva | No aparece en el selector |
| `formato=xlsx` sin líneas | 404 (sin cambios) |
| Más de 1000 líneas | 422 (sin cambios) |
| Plantilla manipulada manualmente | La prueba de contrato (RF-5) falla en CI |

## Casos límite
- Normal con 0, 3, 16, 17 y 40 líneas; Extenso con 0, 3, 20, 21 y 40.
- Consumo en Normal y Extenso (título).
- Texto con `=`, `+`, `-`, `@` y caracteres de control.
- Cambio rápido de Unidad/Documento durante una descarga.

## Criterios de aceptación
1. Entrega Normal con 3 líneas: CANT. en `A10`, U.M. en `B10`, descripción en `E10`, fecha en `A6`.
2. Consumo Extenso: título en `B2`; fecha en `A5`.
3. Normal con 17 líneas o Extenso con 21: se inserta una fila y las firmas/colaboradores bajan sin deformarse.
4. En la UI, el selector Documento cambia la tabla y el botón exporta el documento elegido.
5. Cada `RF-n` tiene al menos una prueba automática (§7.1).
6. OpenAPI vivo idéntico al snapshot vigente (los endpoints no cambian).
7. `pytest`, `mypy`, `vitest`, `eslint --max-warnings 0` y `tsc -b` + `vite build` al 100 % / 0 avisos; `openspec validate <paquete> --strict` con 0 violaciones.
8. Zero-Drift entre `spec.md`, `plan.md`, `tasks.md` y las pruebas.
