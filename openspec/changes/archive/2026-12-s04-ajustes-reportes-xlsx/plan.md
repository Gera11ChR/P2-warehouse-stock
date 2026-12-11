# Plan — S04: Official XLSX Report Adjustments

**Change ID:** `2026-12-s04-ajustes-reportes-xlsx` · **Status:** APPROVED (Checkpoint AB, 2026-12-10) · VERIFIED (Checkpoint C, 2026-12-10) · STAGING VERIFIED AND OWNER-APPROVED (2026-12-11) · ARCHIVED (2026-12-11) · **Implements:** `spec.md` v1.0
**Rule:** this file defines *how*; it adds no requirement.

## 1. Sequencing
There is no DB phase and no frontend phase: the change is a single backend render-time edit plus its tests, followed by the final independent diff review + full regression. Order: fixture guard (T01) → service + tests (T02) → Checkpoint C validation (T03). No migration, no API/contract freeze, no frontend task.

## 2. No database changes
- **No `0034` migration.** Alembic operational head stays `0033` (`consumo_directo_folios`); `app/revision.py` `EXPECTED_TENANT_REVISION = "0033"` is untouched (REQ-OPS-001).
- `actividades_reportes` remains append-only and is never written, backfilled or re-snapshotted (REQ-VALOR-003).
- The `materiales` jsonb snapshot already carries `valor_unitario` and `cantidad_consumida`; nothing is added to it.

## 3. Service change — `backend/app/services/plantilla_reporte_actividades.py`
This is the only production file that changes.

- Add `from decimal import Decimal, ROUND_HALF_UP`.
- Add a private helper:

```python
def _importe_linea(valor_unitario: float, cantidad_consumida: float) -> Decimal:
    """Importe de una línea = valor unitario × cantidad (presentación/transporte,
    aritmética Decimal exacta; REQ-VALOR-003). Cero o cantidad vacía -> 0.00."""
    if cantidad_consumida in (None, 0):
        return Decimal("0.00")
    producto = Decimal(str(valor_unitario)) * Decimal(str(cantidad_consumida))
    return producto.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
```

- In `_llenar_hoja`, replace the current write:

```python
celda_valor = ws.cell(row=fila, column=9, value=material.valor_unitario)
celda_valor.number_format = FORMATO_VALOR_UNITARIO
```

with:

```python
celda_valor = ws.cell(
    row=fila,
    column=9,
    value=_importe_linea(material.valor_unitario, material.cantidad_consumida),
)
celda_valor.number_format = FORMATO_VALOR_UNITARIO
```

- `FORMATO_VALOR_UNITARIO = "#,##0.00#"` stays unchanged (D4).
- No change to `ActividadMaterialOut` (`valor_unitario`, `cantidad_consumida` remain `float`), no change to the header, merges, styles, logo, overflow logic, formula neutralization or file naming.

## 4. Tests

### T01 — acta mapping fixture guard (new)
New `backend/tests/test_s04_acta_mapeo_columnas.py`:
- asserts the **source templates** have `CANT.`@`A9`, `U.M.`@`B9` (merged `B9:D9`), `DESCRIPCION`@`E9` (Normal) and `CANT.`@`A8`, `U.M.`@`B8` (merged `B8:D8`), `DESCRIPCION`@`E8` (Extenso);
- generates an acta per template via the public `generar_acta` with sentinel `LineaActa` values and asserts CANT→A, U.M.→B (merged B:D), DESCRIPCION→E in the first data row;
- asserts the template files on disk keep their sha256 after generation.

The existing `test_plantilla_reporte.py` (RF-1) and `test_plantilla_reporte_contrato.py` (RF-5) already cover the same geometry for all four templates; the new file is the S04-owned traceability anchor and is not a service rewrite.

### T02 — monetary tests
Update assertions in existing tests (the value changes from unit price to line total):
- `tests/test_plantilla_reporte_actividades.py`:
  - `test_req_rep_007_distribucion_basica_de_campos_y_materiales`: `I13` `12.34` → `Decimal("30.85")` (2.5 × 12.34) and `I14` `0.5` → `Decimal("3.50")` (7.0 × 0.5); keep the `number_format` assertions.
  - `test_req_rep_008_actividad_sin_materiales_genera_tabla_vacia`: unchanged (`I13` stays `None` when there is no material).
- `tests/test_reportes_actividades.py` (XLSX end-to-end): `I13` `12.34` → `Decimal("30.85")` and `I14` `0.5` → `Decimal("3.50")`.

Add new tests in `test_plantilla_reporte_actividades.py`:
- half-up rounding (`1.005 × 1 = 1.01`);
- no float residue (`0.1 × 3 = 0.30`);
- overflow: an 11th material writes its total in `I23` (and a 40th in `I52`, matching the existing overflow geometry);
- zero quantity → `Decimal("0.00")`;
- header invariant: `I12 == "VALOR UNITARIO"` and no cell contains a TOTAL label after generation;
- immutability: generating the report leaves the template file sha256 unchanged (extend the existing disk-integrity test).

Assertion style: compare `Decimal(str(cell.value))` against `Decimal` literals to avoid float-equality surprises.

## 5. No contract freeze
The OpenAPI/`hashrelation/` contract is unchanged: no route, DTO or content-type changes. `test_openapi_contract*.py` must remain green without any edit (REQ-OPS-001).

## 6. Verification (SINGLE-AGENT, `Seasons.md` §2.5)
- Executor (Codex) runs the focused suites for T01/T02: `cd backend && .venv/bin/python -m pytest tests/test_s04_acta_mapeo_columnas.py tests/test_plantilla_reporte.py tests/test_plantilla_reporte_actividades.py tests/test_plantilla_reporte_contrato.py tests/test_reportes_actividades.py` plus `.venv/bin/python -m mypy app`.
- Before Checkpoint C, a final independent diff review (Claude, authored none of the diff) + the full backend/SQL/frontend regression + mypy/lint/build run once.

## 7. Rollback
Pure revert of the one service edit and the test changes; no migration, no data, no runtime state.
