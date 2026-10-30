# Proposal — Reportes de Inventario y Referencia (XLSX)

**Paquete:** `2026-10-28-reportes-inventario-referencia`
**Estado:** Aprobado (Fases 3–6) — Fase 7 pendiente de ejecución tarea por tarea.

## Por qué
Operaciones necesita imprimir y firmar el inventario actual de una Unidad y su
Referencia semanal de materiales usando las plantillas corporativas
`REPORTE INVENTARIO.xlsx` y `REPORTE REFERENCIA.xlsx`
(`backend/app/templates/`). Hoy solo existen actas de Entrega, Consumo y
Actividades.

## Qué cambia
- **Backend:** dos endpoints de solo lectura (`GET /api/v1/reportes/inventario`
  y `GET /api/v1/reportes/referencia`) con `formato=json|xlsx`, un servicio de
  inyección sobre plantilla con inserción dinámica de filas que preserva el
  formato, y reutilización de los helpers de desplazamiento ya existentes.
- **Frontend:** nueva pestaña **INVENTARIO** en Reportes con selector de
  Unidad, tabla CANTIDAD / U.M. / DESCRIPCIÓN y los botones
  `Exportar XLSX (INV)` y `Exportar XLSX (REF)`.

## Alcance y no-alcance
- Dentro: lectura de `inventario_equipos` y `referencia_materiales`,
  generación XLSX, UI de la pestaña.
- Fuera: DDL, migraciones, Stored Functions, escrituras, auditoría de
  mutaciones, columna Categoría, filtros Desde/Hasta/Acta, vista previa de
  Referencia en la tabla, cambios a las plantillas XLSX.

## Impacto constitucional
Paquete de **solo lectura**: no altera saldos (§2.1), ledger (§2.4),
atomicidad (§4) ni contratos existentes. Aplica default-deny y aislamiento por
Unidad (§3.1, §3.2), validación estricta de entradas (§3.5) y contratos
versionados (§5.1). Trazabilidad `[REQ-REPINV-NNN]` (§1.5) mapeada a los
`RF-n` de `spec.md`.

## Gobernanza
Subagentes: `@arq-reviewer` (spec/plan), `@sec-ops`, `@coder`, `@tester`,
`@qa-agent`, `@ui-agent`/`@ux-agent`/`@state-agent` (tras congelar el
contrato), `@auditor` (Fase 8). No se activan `@dba-guard` ni `@form-agent`.
