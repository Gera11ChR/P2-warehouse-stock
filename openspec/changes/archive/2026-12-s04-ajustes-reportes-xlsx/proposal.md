# Proposal — S04: Official XLSX Report Adjustments

**Change ID:** `2026-12-s04-ajustes-reportes-xlsx` · **Status:** APPROVED (Checkpoint AB, 2026-12-10) · VERIFIED (Checkpoint C, 2026-12-10) · STAGING VERIFIED AND OWNER-APPROVED (2026-12-11) · ARCHIVED (2026-12-11) · **Tier:** SINGLE-AGENT (`docs/Seasons.md` §2.5; owner S04 delegation matrix recorded in `MEMORY.md`)
**Governance:** Constitution v3 principles 2–4, `AGENTS.md`, `docs/Seasons.md` §0.4 and §6, owner decisions D1–D4 (2026-12-10).
**Sources:** `docs/Design Observation 2.txt` (ACTIVIDADES monetary result; Reportes column order); `docs/Structure.txt` (Reportes gap analysis); `docs/Seasons.md` §6.
**Companions:** `spec.md` (canonical), `ears.md` (derived), `plan.md`, `tasks.md`.

## 1. Motivation
The two official acta templates were already manually altered by the company to the `CANT. | U.M. | DESCRIPCION` order, and the backend already maps those columns. The one outstanding official-spreadsheet defect is in `REPORTE DE ACTIVIDADES.xlsx`: the cell labelled **`VALOR UNITARIO`** (column I) currently shows the *unit price* instead of the line's monetary result `valor unitario × cantidad`. S04 fixes that single mapping without touching the template, the stored snapshots, the JSON API, or any database object.

## 2. Current state versus target

**Reuse (verified in code at `24117e3`):**
- `backend/app/services/plantilla_reporte.py` already writes `CANT.`→`A`, `U.M.`→`B` (merged `B:D`), `DESCRIPCION`→`E` for both actas, matching the altered templates (`_COL_CANT=1`, `_COL_UM=2`, `_COL_UM_FIN=4`, `_COL_DESC=5`).
- `backend/app/services/plantilla_reporte_actividades.py` already loads `REPORTE DE ACTIVIDADES.xlsx`, injects materials at rows 13–22 (overflow 23+), keeps styles/merges/logo, and formats column I with `#,##0.00#`.
- `actividades_reportes.materiales` (jsonb, frozen at closure by `0029 fn_crear_actividad`) already stores both `cantidad_consumida` and `valor_unitario` per line; the table is append-only.
- `ActividadMaterialOut` already exposes `cantidad_consumida` and `valor_unitario` (as numbers) to the report service.
- Existing tests `test_plantilla_reporte.py` (RF-1) and `test_plantilla_reporte_contrato.py` (RF-5) already pin the acta `A`/`B:D`/`E` geometry.

**Delta:**
- `plantilla_reporte_actividades.py`: column I writes the computed line total `valor_unitario × cantidad_consumida` (Decimal, `ROUND_HALF_UP` to 2 dp) instead of the raw unit price.
- New/updated tests cover the two acta templates' mapping and the computed monetary value.

## 3. Owner decisions recorded (2026-12-10)
- **D1** The acta `CANT. | U.M. | DESCRIPCION` (`A`, `B:D`, `E`) alignment is already correct. Cover both templates with regression/fixture tests; no redundant code rewrite unless an edge case fails.
- **D2** Keep the `I12` header label **`VALOR UNITARIO`** untouched (no template-header edits, no grand TOTAL row). Write the computed line total into column `I` (`I13:I22` and overflow rows `23+`).
- **D3** Do not alter `actividades_reportes` or backfill immutable historical JSONB. Compute `Decimal(str(valor_unitario)) * Decimal(str(cantidad_consumida))` at report-render/DTO-mapping time (pure presentation/transport; zero writes/mutations to stored snapshots).
- **D4** Decimal arithmetic with `ROUND_HALF_UP` to 2 decimal places; preserve the cell `number_format` `#,##0.00#`; zero/blank quantity yields `0.00`, never `None`/error.

## 4. Scope

**In:**
- one focused service change in `backend/app/services/plantilla_reporte_actividades.py` (computed line total in column I);
- updated + new backend tests for the monetary value and the acta mapping fixture.

**Out:**
- any migration/schema change (Alembic head stays `0033`), and any write to `actividades_reportes`, `auditoria_eventos` or stored snapshots;
- any JSON API / OpenAPI / `hashrelation/` change (the HTTP contract is byte-identical);
- any frontend change (the XLSX is a server-generated download; the download flow is unchanged). The `Reportes` subsección rename mentioned in `docs/Seasons.md` §6.4 is **not** part of this confirmed scope;
- any change to `1 ACTA DE REPORTE NORMAL.xlsx` / `2 ACTA DE REPORTE EXTENSO.xlsx` templates or the other report templates (`REPORTE INVENTARIO.xlsx`, `REPORTE REFERENCIA.xlsx`);
- any new report type, CSV service, formula, or grand-total row.

## 5. Compatibility and risks
- **No contract break:** no route, DTO, or binary content-type changes; the OpenAPI export stays equal to the `hashrelation/s03/` snapshot.
- **Immutable history preserved:** the report service performs zero writes; existing activity snapshots keep their frozen `valor_unitario` and `cantidad_consumida`.
- **Precision:** the DTO fields are `float` (JSON numbers). `Decimal(str(x))` is exact for the ≤12-digit column values (per `_tipos.py` rationale), so no binary-float arithmetic is introduced.
- **Zero/blank quantity:** the snapshot filters `cantidad_consumida > 0`, but the renderer is defensive and yields `0.00` instead of `None`/error (D4).
- **Backfilled folios with null price:** out of scope — `ActividadMaterialOut.valor_unitario` is a required number today; a null price would already fail DTO construction before reaching the renderer. S04 does not change that contract.
