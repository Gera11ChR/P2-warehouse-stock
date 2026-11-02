# Proposal — Paridad de Reportes Inventario / Referencia y corrección de actas de Entrega

**Paquete:** `2026-10-30-reportes-inventario-referencia-paridad`
**Estado:** Completado y archivado (Fase 8, T13). Promovido a
`openspec/specs/003_inventory_dashboard/spec.md` y archivado con la salvedad
documentada del gate global §7.2.3 (deuda preexistente ajena al paquete).

## Por qué
1. Reportes › Inventario ya exporta las actas de Inventario y Referencia por
   Unidad, pero con dos botones fijos (INV / REF) y sin vista previa de
   Referencia. La subsección debe comportarse como «Entrega»: filtro de Unidad
   y un selector de documento con vista previa de la tabla.
2. Las plantillas corporativas `1 ACTA DE REPORTE NORMAL.xlsx` y
   `2 ACTA DE REPORTE EXTENSO.xlsx` se reordenaron manualmente a
   `CANT. | U.M. | DESCRIPCION` (`docs/Design Observation.txt`), y además se
   movieron la fecha (Normal: `A5`→`A6`) y el título (Extenso: `A2`→`B2`).
   `backend/app/services/plantilla_reporte.py` sigue escribiendo el mapeo
   anterior: descripción en `B:D`, U.M. en `E`, fecha en `A5` y título de
   Consumo en `A2`. Resultado: columnas invertidas, fecha perdida en Normal y
   título en la celda equivocada en Extenso.

## Qué cambia
- **Backend:** `plantilla_reporte.py` adopta la geometría por formato
  (fecha, título) y el mapeo `A` / `B:D` / `E`. Se añade una prueba de contrato
  que verifica encabezados, fecha y título de las cuatro plantillas. Los
  endpoints de Inventario y Referencia **no cambian** (OpenAPI idéntico).
- **Frontend:** la pestaña pasa a «Inventario»; nuevo selector **Documento**
  (Inventario | Referencia) con vista previa de la tabla del documento
  elegido y **un único botón dinámico** `Exportar XLSX (INV|REF)`.

## Alcance y no-alcance
- Dentro: mapeo y geometría de actas Entrega/Consumo (Normal y Extenso), prueba
  de contrato de plantillas, selector Documento, vista previa de Referencia,
  botón único, rótulo «Inventario», reinicio de feedback.
- Fuera: DDL, migraciones, Stored Functions, escrituras, filtros
  Desde/Hasta/Acta o «Todas las Unidades» en Inventario/Referencia, cambios a
  las plantillas XLSX, rediseño visual con los tokens de `Structure.txt`,
  resto de módulos de `Design Observation.txt` (métricas, login, notificaciones).

## Decisiones de clarificación (Fase 4)
- Paquete **delta**; no se reimplementa lo existente.
- Filtros: solo Unidad (estado actual) + selector de documento con vista previa.
- El defecto de las actas de Entrega se incluye en este paquete.
- Botón único dinámico (aprobado por el usuario).

## Impacto constitucional
Paquete de **solo lectura**: no altera saldos (§2.1), ledger (§2.4) ni
atomicidad (§4). Mantiene default-deny y aislamiento por Unidad (§3.1, §3.2),
validación estricta (§3.5) y contratos versionados (§5.1). Trazabilidad
`[REQ-REPACTA-NNN]` y `[REQ-REPINV-NNN]` (§1.5) mapeada a los `RF-n` de
`spec.md`.

## Gobernanza
Subagentes (roles asumidos por el orquestador, `.agents.md` §5):
`@arq-reviewer`, `@sec-ops`, `@coder`, `@tester`, `@qa-agent`,
`@ui-agent` / `@ux-agent` / `@state-agent` (tras congelar el backend) y
`@auditor` (Fase 8). No se activan `@dba-guard` ni `@form-agent`.
