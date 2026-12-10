# Tasks — S03: Direct Unit Consumption, Folios & Activities

**Change ID:** `2026-12-s03-consumo-directo-folios` · **Status:** DRAFT, submitted for Checkpoint AB · **Derived from:** `spec.md` v1.0 (28 REQ / 47 AC) and `plan.md`. This file adds no requirement.

## 0. Rules for every task
- **Authorization:** Per-task owner approval applies until the batch rule in `Seasons.md` §2.4 is ratified. Stop at each **OWNER GATE**, on verifier FAIL/BLOCKED, and before Checkpoint C. Verification and owner approval are separate.
- **Tier STRICT:**
  - the implementer never verifies its own task;
  - each task gets an independent verification before the next starts;
  - DB tasks need DB-level evidence (`plan` §6).
- **Precondition:** before T01, the Coordinator records a regression baseline at the branch head (backend, SQL and frontend suites, mypy, lint, build). Failures are reported, not fixed.
- **Executor prohibitions:**
  - only the task's file scope;
  - no commits, merges or pushes;
  - no venv or dependency changes;
  - only the private disposable cluster (never `p2` or a shared PostgreSQL);
  - no work on the next task.
- **Task gate commands:**
  - backend: `cd backend && .venv/bin/python -m pytest tests/<focused>` plus `.venv/bin/python -m mypy app`;
  - frontend: `cd frontend && pnpm test && pnpm lint && pnpm build`.
- **Never edited:** `hashrelation/s01/` and `s02/`. Generated `__pycache__` under `hashrelation/` is deleted, never committed.
- **Records:** the Coordinator updates `docs/seasontasks.md` and `MEMORY.md` after each task.

## 1. Tasks

> **OWNER GATE — STOP.** Owner approval is required before T01, because it introduces the schema/migration `0033`.

### T01 — Migration 0033: folio table, functions, backfill, revision pin (plan §2)
- **Subagents:** `@coder` + `@dba-guard` + `@arq-reviewer`
- **Depends on:** the baseline is accepted and the approved plan resolves folio allocation before immutable writes, lock order with movements, runtime grants and the rollout downgrade boundary.
- **Scope:**
  - `backend/alembic/versions/0033_consumo_directo_folios.py`;
  - `backend/app/revision.py` (`"0033"`);
  - `backend/app/models/consumo_folio.py` and `backend/app/models/__init__.py`;
  - `backend/app/provisioning/grants.py` if required by the approved ACL approach;
  - `backend/tests/test_migracion_0033.py`;
  - affected migration and provisioning fixtures listed in the dispatch, including the grant fixture that runs before migration.
- **Acceptance:**
  - upgrade and downgrade pass on a disposable cluster;
  - the backfill gives folios in (`closed_at`, `id`) order with null `valor_unitario`;
  - rows and contents of actas, activities and audit are unchanged;
  - runtime ACLs on the new ledger are verified for upgraded and newly provisioned tenants, and grants still apply at the legacy adoption revision;
  - a tenant at `0032` is denied;
  - the functions exist with the plan §2 signatures.
- **Covers:** AC-COPS-003.1, AC-FOLIO-003.1, AC-FOLIO-003.2, AC-CDIR-001.1 (schema), AC-CDIR-007.1 (function).

### T02 — DB-level evidence: atomicity, concurrency, idempotency, folios (plan §6)
- **Subagents:** `@coder` + `@dba-guard` + `@arq-reviewer`
- **Depends on:** T01.
- **Scope:** new `backend/tests/test_s03_consumo_directo_bd.py` (SQL-level, two-session concurrency). Corrections to the T01 migration follow the owner authorization at the migration gate.
- **Acceptance:**
  - full rollback on an invalid line;
  - concurrent overspend leaves exactly one winner;
  - a direct close can commit while the Unit has a legacy `ABIERTA` row;
  - serial and concurrent same-key claims leave one consumption and one stored result;
  - a different actor's claim is rejected without exposing the result;
  - folios stay contiguous under concurrency and after a rollback;
  - `UPDATE`/`DELETE` on `consumo_folios` is rejected;
  - legacy close issues a folio;
  - frozen versus backfilled activity price;
  - the late-night closure is dated in the local day;
  - exercise concurrent closure with legacy drain, multi-origin `TEAMS` and `DEVOL`, including S02 stock-health reconciliation.
- **Covers:** AC-CDIR-001.1, 002.1, 002.2, 003.1, 003.2, 004.1, 005.1, 005.2, 005.4, 006.1, 007.1, 008.1; AC-FOLIO-001.1–001.3, 002.1; AC-ACTV-002.1, 002.2; AC-COPS-001.1, 002.1.

### T03 — API: direct closure, retired routes, report dates (plan §3)
- **Subagents:** `@coder` + `@arq-reviewer` + `@tester`
- **Depends on:** T02 and one owner-approved idempotency-key transport in the AB artifacts.
- **Scope:**
  - `backend/app/schemas/seguimiento.py` (or a new `schemas/consumo.py`);
  - `api/v1/seguimientos.py`, `services/transaccional.py`, `services/seguimientos.py`, `auth/permissions.py` (`ROUTE_PERMISSIONS` only);
  - `services/reportes.py`, `api/v1/reportes.py` (TZ only);
  - new `backend/tests/test_s03_consumo_directo_api.py` and affected route callers and fixtures listed in the dispatch, including RBAC, Unit scope and reports. Seed pre-S03 open rows in fixtures for the legacy-drain tests.
- **Acceptance:**
  - `201` with folio and `acta_id`, `200` with the original response on serial and concurrent replay, `422` without a key, and `409` for another actor. Check the Unit of the stored result on both replay paths; a key replayed against a different Unit gives 409 without disclosing the result (the DB raises SQLSTATE 23505 — map it to the intended code);
  - the retired routes are absent;
  - role matrix: Técnico OK, default Supervisor 403;
  - the legacy close route issues a folio and preserves its response shape;
  - consumption report filters and document date follow `P2_REPORTES_TZ`, with delivery report semantics preserved;
  - export one committed acta three times, including a failed attempt, and compare stock, lines and folios.

  Contract tests are expected red until T05.
- **Covers:** AC-CDIR-001.2, 002.1, 002.2, 003.1, 003.2, 005.1–005.4, 007.1; AC-FOLIO-001.1, 004.1; AC-CSEC-001.1; AC-COPS-001.2, 002.1.

### T04 — API: folio list/detail, activity linkage, scoping (plan §3)
- **Subagents:** `@coder` + `@arq-reviewer` + `@tester`
- **Depends on:** T03.
- **Scope:**
  - new `backend/app/api/v1/folios.py` (or within `actividades.py`), `services/folios.py`, schemas, `main.py` router registration, `auth/permissions.py` (`ROUTE_PERMISSIONS` only);
  - new `backend/tests/test_s03_folios_api.py` and affected activity fixtures listed in the dispatch, including `backend/sql_tests/test_fase_actividades.py` and `backend/tests/test_actividades.py`.
- **Acceptance:**
  - list newest first with the local date and linked `R` folio;
  - detail returns stored lines after stock changes and preserves null historical prices and nullable acta IDs;
  - another Unit's folio gives 404; a non-member gets 403; missing `actividades.ver` gives 403;
  - cross-tenant isolation;
  - a second activity on a folio gives 409 and an activity naming another Unit's closure gives 404;
  - the existing activity and activity-report suites stay green.
  - present the exact offline OpenAPI diff for the T05 gate before snapshot writes.
- **Covers:** AC-FOLIO-005.1, 005.2; AC-ACTV-001.1, 001.2, 002.1, 002.2, 003.1; AC-CSEC-001.2, 002.1, 002.2.

> **OWNER GATE — STOP.** Owner approval of the exact OpenAPI diff is required before T05 writes `hashrelation/s03/`.

### T05 — S03 contract freeze (plan §4)
- **Subagents:** `@coder` + `@arq-reviewer` + `@tester`
- **Depends on:** T04 and the owner-approved diff.
- **Scope:**
  - new `hashrelation/s03/t05/` (snapshot, diff record, `.sha256`);
  - new `backend/tests/test_openapi_contract_s03.py`;
  - `test_openapi_contract_s02.py` loses only its live-export test.
- **Acceptance:**
  - the approved diff accounts for +3 and −2 operations, their exact schema changes and the direct-close `200` replay response;
  - the live export equals the S03 snapshot;
  - the sha256 of `hashrelation/s01/` and `s02/` is identical before and after;
  - all contract suites pass;
  - no retired or reversal route is present.
- **Covers:** AC-COPS-004.1, AC-CDIR-008.1 (API part).

### T06 — Frontend: tabs and Consumo (plan §5)
- **Subagents:** `@coder` + `@form-agent` + `@ux-agent` + `@ui-agent`
- **Depends on:** T05.
- **Scope:**
  - `frontend/src/pages/InventarioPorEquipos.tsx`;
  - `components/SeguimientoNuevaListaForm.tsx`, `SeguimientoPanel.tsx` and `SeguimientoCierreForm.tsx` if needed for legacy drain;
  - `utils/agregarTodo.ts`;
  - a new `hooks/useCerrarConsumo.ts`, direct-close service and Zod schema, affected seguimiento hooks/services, query keys and `types.ts`;
  - sibling `__tests__/`.
- **Acceptance:**
  - tabs Inventario/Configuración/Consumo/Actividades, with existing tab values and Configuración permissions;
  - "Agregar todo" adds lines with blank quantities;
  - one confirmed "Cerrar consumo" request with a per-draft key;
  - the folio notice and "Exportar acta" requesting that `acta_id` with an existing XLSX format (`normal` or `extenso`);
  - an export failure shows an error, stays retryable and resends no closure;
  - the legacy drain panel appears only while an `ABIERTA` record exists.
- **Covers:** AC-CUI-001.1, 002.1, 002.2, 003.1, 003.2.

### T07 — Frontend: Actividades FOLIO selector and SOLICITANTE(S) (plan §5)
- **Subagents:** `@coder` + `@form-agent` + `@ux-agent` + `@ui-agent`
- **Depends on:** T06.
- **Scope:**
  - `frontend/src/components/ActividadesPanel.tsx`, `ActividadesMaterialesConsumidos.tsx`, `ActividadesFormulario.tsx`;
  - folio hooks, `services/` calls, Zod schemas and cache invalidation after activity confirmation;
  - sibling `__tests__/`.
- **Acceptance:**
  - the FOLIO select sits at the upper right of MATERIALES CONSUMIDOS and lists only API folios;
  - it defaults to the newest pending folio;
  - selection shows stored lines and distinguishes an unavailable historical price from zero;
  - a registered folio is read-only with its `R` folio;
  - an empty list shows a notice and no mock data;
  - the exact SOLICITANTE(S) label and placeholder.
- **Covers:** AC-CUI-004.1, 005.1, 005.2, 005.3.

### T08 — Final Checkpoint C validation
- **Subagents:** `@tester` + `@qa-agent` (OpenCode w1:p1) + `@auditor` (Claude w1:p2)
- **Depends on:** T07.
- **Scope:** read-only, except the evidence record in `docs/seasontasks.md` (Coordinator).
- **Acceptance:**
  - full backend, SQL and frontend suites, mypy, lint and build pass against the baseline counts;
  - 47/47 ACs traced to passing tests;
  - DB-level evidence is re-run independently;
  - the diff is limited to the declared paths;
  - `hashrelation/s01/` and `s02/` are byte-identical;
  - the Checkpoint C package goes to the owner.
- **Covers:** AC-COPS-005.1, AC-ACTV-003.1 (final).

## 2. Dependency graph
```
baseline → [GATE] → T01 → T02 → T03 → T04 → [GATE] → T05 → T06 → T07 → T08 → Checkpoint C
```

## 3. Acceptance traceability (47 / 47)
| AC | Task(s) |
|---|---|
| CDIR-001.1 | T01, T02 |
| CDIR-001.2 | T03 |
| CDIR-002.1, 002.2, 003.1, 003.2 | T02, T03 |
| CDIR-004.1, 006.1 | T02 |
| CDIR-005.1, 005.4 | T02, T03 |
| CDIR-005.2 | T02, T03 |
| CDIR-005.3 | T03 |
| CDIR-007.1 | T01, T02, T03 |
| CDIR-008.1 | T02, T05 |
| FOLIO-001.1 | T02, T03 |
| FOLIO-001.2, 001.3, 002.1 | T02 |
| FOLIO-003.1, 003.2 | T01 |
| FOLIO-004.1 | T03 |
| FOLIO-005.1, 005.2 | T04 |
| ACTV-001.1, 001.2 | T04 |
| ACTV-002.1, 002.2 | T02, T04 |
| ACTV-003.1 | T04, T08 |
| CSEC-001.1 | T03 |
| CSEC-001.2, 002.1, 002.2 | T04 |
| CUI-001.1, 002.1, 002.2, 003.1, 003.2 | T06 |
| CUI-004.1, 005.1, 005.2, 005.3 | T07 |
| COPS-001.1 | T02 |
| COPS-001.2 | T03 |
| COPS-002.1 | T02, T03 |
| COPS-003.1 | T01 |
| COPS-004.1 | T05 |
| COPS-005.1 | T08 |
