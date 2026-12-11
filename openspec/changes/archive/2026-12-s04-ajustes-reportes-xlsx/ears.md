# EARS Requirements — S04: Official XLSX Report Adjustments

**Change ID:** `2026-12-s04-ajustes-reportes-xlsx` · **Derived from:** `spec.md` v1.0 (2026-12-10). The sentences are copied verbatim; if they differ from `spec.md`, `spec.md` prevails and this file is regenerated.
**Totals:** 7 requirements and 14 scenarios: ACTA 1/2, VALOR 4/8, OPS 2/4. Patterns: event-driven 5, unwanted behavior 1, ubiquitous 1.

## ACTA — acta column mapping
| REQ | EARS |
|---|---|
| REQ-ACTA-001 | WHEN an acta is generated for either template, THE SYSTEM SHALL write `CANT.` into column A, `U.M.` into column B (merged `B:D`) and `DESCRIPCION` into column E, under the header row of that template, without altering the template's headers, merges, styles or logo. |

## VALOR — computed line total
| REQ | EARS |
|---|---|
| REQ-VALOR-001 | THE SYSTEM SHALL leave the template header `VALOR UNITARIO` (`I12`) and every other header, merge and style unchanged, and SHALL NOT add a grand TOTAL row. |
| REQ-VALOR-002 | WHEN a material line is rendered, THE SYSTEM SHALL write its computed line total `valor unitario × cantidad_consumida` as a numeric value into column I of that material's row (`I13:I22` and overflow rows `23+`). |
| REQ-VALOR-003 | THE SYSTEM SHALL compute each line total with `Decimal(str(valor_unitario)) * Decimal(str(cantidad_consumida))` rounded `ROUND_HALF_UP` to 2 decimal places, at report-render time, without writing to or mutating `actividades_reportes` or its stored snapshots. |
| REQ-VALOR-004 | THE SYSTEM SHALL write `0.00` when the quantity is zero or blank (never `None` or an error) and SHALL keep the cell `number_format` `#,##0.00#` on column I. |

## OPS — operations, immutability and regression
| REQ | EARS |
|---|---|
| REQ-OPS-001 | THE SYSTEM SHALL introduce no migration, no schema change and no OpenAPI/`hashrelation/` change; the operational Alembic head stays `0033`. |
| REQ-OPS-002 | THE SYSTEM SHALL keep the JSON activity API, the acta and other report templates, and tenant/Unit/role authorization unchanged, and SHALL keep all existing suites green. |
