# Specification — S04: Official XLSX Report Adjustments

**Change ID:** `2026-12-s04-ajustes-reportes-xlsx` · **Status:** APPROVED (Checkpoint AB, 2026-12-10) · VERIFIED (Checkpoint C, 2026-12-10) · STAGING VERIFIED AND OWNER-APPROVED (2026-12-11) · ARCHIVED (2026-12-11) · **Revision:** v1.0 (2026-12-10)
**Canonical source:** this file is canonical. `ears.md` is derived from it; `plan.md` holds mechanisms.
**Convention:** `REQ-<DOMAIN>-<NNN>`, scenarios `AC-<DOMAIN>-<NNN>.<k>`. Domains: `ACTA` (acta column mapping), `VALOR` (computed line total), `OPS` (operations/immutability/regression). Markers `[D1]`–`[D4]` refer to the owner decisions in `proposal.md` §3.

## 1. Purpose
Make the two official acta templates provably keep the `CANT. | U.M. | DESCRIPCION` column mapping, and make the Activities report's `VALOR UNITARIO` cell hold the computed line total `valor unitario × cantidad` — without altering templates, stored snapshots, the JSON API, or any database object.

## 2. Scope
As in `proposal.md` §4.

## 3. Glossary
- **Acta templates:** `1 ACTA DE REPORTE NORMAL.xlsx` and `2 ACTA DE REPORTE EXTENSO.xlsx`.
- **Activities report:** `REPORTE DE ACTIVIDADES.xlsx`, business sheet `401-450`.
- **Line total:** the monetary result `valor unitario × cantidad_consumida` of one material line.
- **Snapshot:** the append-only `actividades_reportes.materiales` jsonb, frozen at closure.

## 4. Fixed constraints
- PostgreSQL is the authority for stock and persisted values (principle 3); the renderer performs zero writes.
- `actividades_reportes`, `actas_reportes` and `auditoria_eventos` are append-only and never mutated by S04.
- Identity, tenant, Unit and RBAC scoping are unchanged (principle 5).
- Templates on disk are never written; workbooks are generated in memory.

## 5. Requirements

### 5.1 Domain ACTA — acta column mapping

### Requirement: REQ-ACTA-001 `CANT. | U.M. | DESCRIPCION` mapping
WHEN an acta is generated for either template, THE SYSTEM SHALL write `CANT.` into column A, `U.M.` into column B (merged `B:D`) and `DESCRIPCION` into column E, under the header row of that template, without altering the template's headers, merges, styles or logo `[D1]`.

#### Scenario: AC-ACTA-001.1 Normal template
- **WHEN** an acta is generated on `1 ACTA DE REPORTE NORMAL.xlsx` with sentinel lines
- **THEN** the header cells are `CANT.`@`A9`, `U.M.`@`B9` (merged `B9:D9`), `DESCRIPCION`@`E9`, and the first data row (10) carries the sentinel quantity in `A10`, the sentinel U.M. in `B10` (merged `B10:D10`) and the sentinel description in `E10`

#### Scenario: AC-ACTA-001.2 Extenso template
- **WHEN** an acta is generated on `2 ACTA DE REPORTE EXTENSO.xlsx` with sentinel lines
- **THEN** the header cells are `CANT.`@`A8`, `U.M.`@`B8` (merged `B8:D8`), `DESCRIPCION`@`E8`, and the first data row (9) carries the sentinel quantity in `A9`, the sentinel U.M. in `B9` (merged `B9:D9`) and the sentinel description in `E9`

### 5.2 Domain VALOR — computed line total

### Requirement: REQ-VALOR-001 Header and structure untouched
THE SYSTEM SHALL leave the template header `VALOR UNITARIO` (`I12`) and every other header, merge and style unchanged, and SHALL NOT add a grand TOTAL row `[D2]`.

#### Scenario: AC-VALOR-001.1 No header or total mutation
- **WHEN** an activities report is generated
- **THEN** `I12` still reads `VALOR UNITARIO`, no cell in the workbook contains a total label, and the header row and merged ranges are structurally identical to the template

### Requirement: REQ-VALOR-002 Computed line total in column I
WHEN a material line is rendered, THE SYSTEM SHALL write its computed line total `valor unitario × cantidad_consumida` as a numeric value into column I of that material's row (`I13:I22` and overflow rows `23+`) `[D2]`.

#### Scenario: AC-VALOR-002.1 Numeric line total
- **WHEN** a material has `valor_unitario = 12.34` and `cantidad_consumida = 2.5`
- **THEN** its column-I cell is a numeric cell whose value equals `30.85` (not text, not the unit price `12.34`)

#### Scenario: AC-VALOR-002.2 Overflow rows
- **WHEN** an activity has more than 10 materials
- **THEN** every material row, including inserted overflow rows at `23+`, carries its computed line total in column I

### Requirement: REQ-VALOR-003 Decimal arithmetic, render-time, no mutation
THE SYSTEM SHALL compute each line total with `Decimal(str(valor_unitario)) * Decimal(str(cantidad_consumida))` rounded `ROUND_HALF_UP` to 2 decimal places, at report-render time, without writing to or mutating `actividades_reportes` or its stored snapshots `[D3][D4]`.

#### Scenario: AC-VALOR-003.1 Half-up rounding
- **WHEN** a line total has a third decimal of 5 (for example `valor_unitario = 1.005`, `cantidad_consumida = 1`)
- **THEN** the cell value is `1.01` (half-up), not `1.00`

#### Scenario: AC-VALOR-003.2 No binary-float artifacts
- **WHEN** `valor_unitario = 0.1` and `cantidad_consumida = 3`
- **THEN** the cell value equals exactly `0.30`, with no trailing float residue

#### Scenario: AC-VALOR-003.3 Immutability
- **WHEN** an activities report is generated for an existing activity
- **THEN** the `actividades_reportes` row and its `materiales` jsonb are byte-identical before and after, and the renderer issues no write

### Requirement: REQ-VALOR-004 Zero/blank and format
THE SYSTEM SHALL write `0.00` when the quantity is zero or blank (never `None` or an error) and SHALL keep the cell `number_format` `#,##0.00#` on column I `[D4]`.

#### Scenario: AC-VALOR-004.1 Zero quantity
- **WHEN** a material line has `cantidad_consumida == 0`
- **THEN** its column-I cell is a numeric `0.00`, not `None`

#### Scenario: AC-VALOR-004.2 Number format
- **WHEN** any material line is rendered
- **THEN** its column-I cell keeps `number_format == "#,##0.00#"`

### 5.3 Domain OPS — operations, immutability and regression

### Requirement: REQ-OPS-001 No schema, migration or contract change
THE SYSTEM SHALL introduce no migration, no schema change and no OpenAPI/`hashrelation/` change; the operational Alembic head stays `0033` `[D3]`.

#### Scenario: AC-OPS-001.1 Frozen baseline
- **WHEN** the S04 change is applied
- **THEN** `EXPECTED_TENANT_REVISION` remains `"0033"`, no `0034` migration exists, `hashrelation/s01/`, `s02/` and `s03/` are byte-identical, and the live OpenAPI export equals the S03 snapshot

### Requirement: REQ-OPS-002 Preserve behavior and regressions
THE SYSTEM SHALL keep the JSON activity API, the acta and other report templates, and tenant/Unit/role authorization unchanged, and SHALL keep all existing suites green.

#### Scenario: AC-OPS-002.1 JSON API unchanged
- **WHEN** `GET /reportes/actividades?formato=json` (and the per-Unit activities list) is called
- **THEN** each material still exposes `valor_unitario` and `cantidad_consumida` separately as numbers, exactly as before

#### Scenario: AC-OPS-002.2 Authorization and other templates
- **WHEN** an unauthorized actor (other tenant or Unit) requests a report
- **THEN** it is still denied (403/404), and the acta, inventory and reference reports keep their current bytes/behavior

#### Scenario: AC-OPS-002.3 Regression green
- **WHEN** the full backend, SQL and frontend suites plus mypy/lint/build run
- **THEN** they pass against the pre-season baseline counts
