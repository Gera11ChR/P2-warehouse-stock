# Tasks — S04: Official XLSX Report Adjustments

**Change ID:** `2026-12-s04-ajustes-reportes-xlsx` · **Status:** APPROVED (Checkpoint AB, 2026-12-10) · VERIFIED (Checkpoint C, 2026-12-10) · STAGING VERIFIED AND OWNER-APPROVED (2026-12-11) · ARCHIVED (2026-12-11) · **Derived from:** `spec.md` v1.0 (7 REQ / 14 AC) and `plan.md`. This file adds no requirement.

> **Execution record (2026-12-10 / 2026-12-11).** T01 `[x]` VERIFIED (Codex; gate 49 passed). T02 `[x]` VERIFIED (Codex; gate 94 passed, mypy clean). T03 `[x]` VERIFIED — Checkpoint C PASS (Claude, independent): backend 1,628 passed / 0 failed (S03 baseline 1,620 + 8), sql_tests 50, mypy 116 files clean, frontend 97 files / 1,034 tests, lint and build OK; 14/14 ACs (12 PROVEN, 2 INDIRECT: AC-VALOR-001.1, AC-OPS-002.1; 0 MISSING). Scope: 4 code/test paths + governance; `hashrelation/s01..s03/` and templates byte-identical; no `0034`; `EXPECTED_TENANT_REVISION = "0033"`. **Manual staging validation approved by the owner 2026-12-11** (isolated staging stack on ports `:8001`/`:5174`/`:55432` with its own disposable cluster, never `:8000`/`:5432`); staging stack torn down and verified stopped on 2026-12-11. **Owner close authorization (2026-12-11):** archive, commit on `S04`, merge into `main`; no push.

## 0. Rules for every task
- **Tier SINGLE-AGENT** (`docs/Seasons.md` §2.5): one executor end to end; the final independent diff review is a different agent that authored none of the diff. Per-task gates run only the focused tests; the full regression runs once at Checkpoint C.
- **Delegation (owner, 2026-12-10):** backend edits + backend tests = Codex; final independent diff review + full regression = Claude (authoring nothing); OpenCode/DeepSeek has no backend/frontend code in S04 and is idle unless the owner requests a parallel read-only audit.
- **Precondition:** before T01, the Coordinator records the regression baseline at the branch head (backend, SQL and frontend suites, mypy, lint, build). Failures are reported, not fixed.
- **Executor prohibitions:** only the task's file scope; no commits/merges/pushes; no venv or dependency changes; no `p2`/shared PostgreSQL access (tests use the private disposable cluster); no work on the next task; no migration, no OpenAPI/hashrelation edit, no frontend edit.
- **Task gate commands (backend):** `cd backend && .venv/bin/python -m pytest tests/<focused>` plus `.venv/bin/python -m mypy app`.
- **Never edited:** `hashrelation/s01/`, `s02/`, `s03/`, and the five template files under `backend/app/templates/`. Generated `__pycache__` is deleted, never committed.
- **Records:** the Coordinator updates `docs/seasontasks.md` and `MEMORY.md` after each task.

## 1. Tasks

### T01 — Acta mapping fixture guard (new test only; no service rewrite)
- **Executor:** Codex (backend)
- **Depends on:** baseline accepted.
- **Scope:** new `backend/tests/test_s04_acta_mapeo_columnas.py`.
- **Acceptance:**
  - asserts the two acta template source files carry `CANT.`/`U.M.`/`DESCRIPCION` at `A9`/`B9`(merged `B9:D9`)/`E9` (Normal) and `A8`/`B8`(merged `B8:D8`)/`E8` (Extenso);
  - sentinel generation via public `generar_acta` lands CANT→A, U.M.→B (merged `B:D`), DESCRIPCION→E in the first data row of each format;
  - both template files keep their sha256 after generation;
  - `test_plantilla_reporte.py` and `test_plantilla_reporte_contrato.py` stay green.
- **Covers:** AC-ACTA-001.1, AC-ACTA-001.2.

### T02 — Computed `VALOR UNITARIO` line total (service + tests)
- **Executor:** Codex (backend)
- **Depends on:** T01.
- **Scope:**
  - `backend/app/services/plantilla_reporte_actividades.py` (add `Decimal`/`ROUND_HALF_UP`, `_importe_linea`, and write its result into column I);
  - `backend/tests/test_plantilla_reporte_actividades.py` (update I13/I14 assertions; add rounding, no-residue, overflow, zero-quantity, header/no-TOTAL, and immutability tests);
  - `backend/tests/test_reportes_actividades.py` (update the two XLSX I-column assertions).
- **Acceptance:**
  - column I holds `Decimal(str(valor_unitario)) * Decimal(str(cantidad_consumida))` quantized `ROUND_HALF_UP` to 2 dp, numeric;
  - `I12` still `VALOR UNITARIO`; no TOTAL label anywhere; `number_format == "#,##0.00#"` preserved;
  - zero/blank quantity → numeric `0.00` (never `None`);
  - overflow rows `23+` carry their computed totals;
  - `actividades_reportes` and the template file are byte-identical after generation (no writes);
  - focused suites (`test_plantilla_reporte*.py`, `test_reportes_actividades.py`) and `mypy app` green; contract suites stay green unedited.
- **Covers:** AC-VALOR-001.1, 002.1, 002.2, 003.1, 003.2, 003.3, 004.1, 004.2; AC-OPS-001.1 (no-migration part).

### T03 — Final Checkpoint C validation
- **Executor:** Claude (independent diff review; authoring nothing) + auditor read-only
- **Depends on:** T02.
- **Scope:** read-only; only the evidence record in `docs/seasontasks.md` (Coordinator).
- **Acceptance:**
  - full backend, SQL and frontend suites, mypy, lint and build pass against the baseline counts;
  - 14/14 ACs traced to passing tests;
  - the diff is limited to the declared paths (`plantilla_reporte_actividades.py` + the three test files + the new fixture test);
  - `hashrelation/s01/`, `s02/`, `s03/` byte-identical; OpenAPI export equals the S03 snapshot; no `0034` migration and `EXPECTED_TENANT_REVISION` still `"0033"`;
  - the Checkpoint C package goes to the owner.
- **Covers:** AC-OPS-001.1, AC-OPS-002.1, 002.2, 002.3.

## 2. Dependency graph
```
baseline → T01 → T02 → T03 → Checkpoint C
```

## 3. Acceptance traceability (14 / 14)
| AC | Task(s) |
|---|---|
| ACTA-001.1, 001.2 | T01 |
| VALOR-001.1 | T02 |
| VALOR-002.1, 002.2 | T02 |
| VALOR-003.1, 003.2, 003.3 | T02 |
| VALOR-004.1, 004.2 | T02 |
| OPS-001.1 | T02, T03 |
| OPS-002.1, 002.2, 002.3 | T03 |
