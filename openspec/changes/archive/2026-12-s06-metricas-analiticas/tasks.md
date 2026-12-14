# Tasks — S06: Real Analytical Metrics Dashboard

**Change ID:** `2026-12-s06-metricas-analiticas` · **Status:** Checkpoint AB APPROVED 2026-12-15 (D-177) · T01-T03 APPROVED · Checkpoint C APPROVED after manual UAT (D-185) · ARCHIVED · **Derived from:** `spec.md` v1.0 (19 REQ / 28 AC) and `plan.md`. This file adds no requirement.

## 0. Rules for every task
- **Roles (Q12).**
  - Pi (Coordinator): dispatches, makes every git write, updates `docs/seasontasks.md` and `MEMORY.md`.
  - Claude: Lead Planner, all frontend + Vitest, independent Checkpoint C.
  - Codex: backend/DB/RBAC execution and isolated verification.
  - OpenCode (`DeepSeek 1214`): read-only audits and bounded test boilerplate.
  - A verifier PASS is not owner approval.
- **Precondition (baseline at `5c7b297`).** Pi records it from the S05 Checkpoint C evidence (D-174/D-175; `5c7b297` adds only governance to the code verified there):
  - backend 1,629 passed / 0 failed;
  - `sql_tests` 50;
  - mypy 116 files clean;
  - frontend 98 files / 1,045 tests, lint and build OK.

  Not re-run; T03 is the first full S06 regression.
- **Executor prohibitions.**
  - Stay within the task's file scope.
  - No commits, merges or pushes.
  - No venv or dependency changes.
  - No access to `p2` or the shared PostgreSQL (`:5432`): tests use the private disposable cluster only.
  - No migration, view, index or `fn_*`; no edit to `backend/alembic*/`, `hashrelation/s01..s03/` or archived OpenSpec changes.
  - Do not start the next task.
- **Batch stops (`docs/Seasons.md` §2.4).** Hand back to the owner on:
  - the `OWNER GATE` in T01;
  - any need for a schema/index or out-of-plan contract change;
  - a FAIL or BLOCKED verdict, or a failed gate.

## 1. Tasks

### T01 — Backend metrics service, routes, RBAC, tests and contract freeze `[x]` APPROVED

- **Evidence (2026-12-15, D-178, contract OWNER GATE approved; pre-freeze, `[ ]`):** Codex implemented step 1 only (service, schemas, 3 routes, `metricas.ver`, tests incl. volume probe). Gate A 136 passed, mypy 119 files clean; volume probe max 0.338 s (all <= 3 s); head 0033; `hashrelation/s01..s03` unchanged. Contract diff vs `hashrelation/s03/t05/`: +3 paths / +3 operations / +6 schemas, 0 removed, 0 existing changed. Awaiting owner approval before freezing `hashrelation/s06/t01/` and running Gate B.
> **Authorization (2026-12-15, D-177):** owner approved Checkpoint AB (D1–D6 ratified; <= 3 s volume-probe bound confirmed with zero upfront indexes; Metric C includes soft-deleted stock). T01 AUTHORIZED: Codex executes step 1 (service/routes/RBAC/tests), runs Gate A, produces the contract diff vs `hashrelation/s03/t05/`, then **STOPS at the OWNER GATE** before step 5 (freezing `hashrelation/s06/t01/`).
- **Agents:**
  - Codex: executes.
  - Claude: independent verifier (authored none of T01); re-runs the gates and traces the ACs.
  - OpenCode: read-only lineage audit of `app/services/metricas.py` against `spec.md` §4.1–§4.4, each row CONFIRMED or DISPUTED.
- **Files in scope** (`plan.md` §3, §5):
  - New: `backend/app/services/metricas.py`, `backend/app/schemas/metricas.py`, `backend/app/api/v1/metricas.py`, `backend/tests/test_s06_metricas.py`, `backend/tests/test_openapi_contract_s06.py`, `hashrelation/s06/t01/*` (after the gate only).
  - Edit: `backend/app/main.py`, `backend/app/auth/permissions.py`, `backend/tests/test_permissions_matrix.py`, `backend/tests/test_rbac_matriz.py`, `backend/tests/test_openapi_contract_s03.py` (remove only the live-export test).
- **Non-goals:**
  - frontend changes;
  - indexes or views;
  - caching;
  - changing the existing `resumen-general` KPI or S02 notifications;
  - editing the archived S01 spec;
  - extra endpoints, query parameters or sub-routes.
- **Steps:**
  1. Implement the service, routes and RBAC, plus `test_s06_metricas.py`, including the volume probe (`plan.md` §6).
  2. Run gate A.
  3. Produce the contract diff against `hashrelation/s03/t05/` (`plan.md` §5.1).
  4. **STOP — OWNER GATE (contract).**
  5. After approval: freeze `hashrelation/s06/t01/`, add the S06 contract suite, move the S03 live-export test.
  6. Run gate B.
- **Gate A (pre-freeze; contract suites excluded, because the S03 live-export test is expected red until step 5):**
  ```bash
  cd backend && .venv/bin/python -m pytest -q tests/test_s06_metricas.py tests/test_permissions_matrix.py tests/test_rbac_matriz.py tests/test_users_permissions_t18.py tests/test_aislamiento_tenants.py tests/test_s02_notificaciones_api.py && .venv/bin/python -m mypy app
  ```
- **Gate B (post-freeze):**
  ```bash
  cd backend && .venv/bin/python -m pytest -q tests/test_s06_metricas.py tests/test_permissions_matrix.py tests/test_rbac_matriz.py tests/test_openapi_contract.py tests/test_openapi_contract_s02.py tests/test_openapi_contract_s03.py tests/test_openapi_contract_s06.py && .venv/bin/python -m mypy app
  ```
  Then delete any generated `hashrelation/**/__pycache__/`.
- **STOP:**
  - the OWNER GATE;
  - the contract diff contains anything beyond the 3 operations and their schemas;
  - the volume probe exceeds 3 s (an index decision goes to the owner);
  - an AC needs a schema change or a change to `fn_estado_stock`;
  - any path outside the scope changes;
  - a gate fails.
- **Covers:** AC-STK-001.1, AC-STK-002.1, AC-STK-002.2, AC-COB-001.1, AC-COB-001.2, AC-COB-002.1, AC-COB-002.2, AC-COB-003.1, AC-COB-003.2, AC-VAL-001.1, AC-VAL-002.1, AC-VAL-003.1, AC-SEC-001.1, AC-SEC-002.1, AC-SEC-002.2, AC-SEC-003.1, AC-API-001.1, AC-API-001.2, AC-API-002.1, AC-OPS-002.1, AC-OPS-003.1.

- **Evidence (2026-12-15, D-178, `AWAITING_OWNER_APPROVAL` at the contract OWNER GATE, `[ ]`):** Codex implemented step 1 only (service, schemas, 3 routes, `metricas.ver`, tests incl. volume probe). Gate A 136 passed, mypy 119 files clean; volume probe max 0.338 s (all <= 3 s); head 0033; `hashrelation/s01..s03` unchanged. Contract diff vs `hashrelation/s03/t05/`: +3 paths / +3 operations / +6 schemas, 0 removed, 0 existing changed. Awaiting owner approval before freezing `hashrelation/s06/t01/` and running Gate B.

- **Verification (2026-12-15, D-179, `AWAITING_OWNER_APPROVAL`, `[ ]`):** freeze `hashrelation/s06/t01/` written from the approved diff (snapshot sha256 `a8ddca51…b567`); `test_openapi_contract_s06.py` added; S03 live-export test moved; Gate B **135 passed / 0 failed**, mypy 119 clean; OpenCode lineage audit **PASS** (7/7 CONFIRMED); Claude independent verification **PASS** (21/21 T01 ACs PROVEN); volume probe max 0.382 s; head `0033`; `hashrelation/s01..s03` byte-identical.
- **Approval (2026-12-15, D-180):** owner APPROVED T01. `[x]` closed; non-blocking findings kept as recorded residuals (no spec change).
### T02 — Frontend Métricas page `[x]` APPROVED
- **Agents:** Claude executes; Codex is the independent diff reviewer and re-runs the gate.
- **Depends on:** T01 verified and the S06 contract frozen.
- **Files in scope** (`plan.md` §7):
  - New: `frontend/src/services/metricas.ts`, `frontend/src/schemas/metricas.ts`, `frontend/src/hooks/useMetricas.ts`, `frontend/src/pages/Metricas.tsx`, `frontend/src/pages/__tests__/Metricas.test.tsx`, `frontend/src/services/__tests__/metricas.test.ts`.
  - Edit: `frontend/src/hooks/queryKeys.ts`, `frontend/src/auth/navAccess.ts`, `frontend/src/components/Sidebar.tsx`, `frontend/src/layouts/MainLayout.tsx`, `frontend/src/utils/permisosEtiquetas.ts`, `frontend/src/test/permisosPorRol.ts`, `layouts/__tests__/MainLayout.test.tsx`, `components/__tests__/Sidebar.test.tsx`, `auth/__tests__/navAccess.test.ts`.
- **Non-goals:**
  - a chart library or any new dependency;
  - coverage colour thresholds;
  - a top KPI row;
  - export;
  - a URL router;
  - changes to `KpiCards`/`SeccionGeneral`;
  - any backend change;
  - client-side metric arithmetic beyond display formatting and bar width.
- **Gate (Claude, re-run by Codex):** `cd frontend && pnpm test && pnpm lint && pnpm build`.
- **STOP:**
  - the page needs an API field or endpoint that is not in the frozen S06 snapshot;
  - a file outside the scope changes;
  - the gate fails.
- **Covers:** AC-UI-001.1, AC-UI-002.1, AC-UI-002.2, AC-UI-003.1, AC-VAL-003.2.

- **Evidence (2026-12-15, D-181, `CHANGES_REQUESTED`):** executor Claude — 6 new + 9 edited frontend files per plan §7; gate 100 files / 1,069 tests (+24), lint 0, build 0. Independent review Codex: **VERDICT FAIL** — scope confirmed; AC-UI-001.1, UI-003.1, VAL-003.2 PASS; **AC-UI-002.1 partial** (valuation donut zero-length arc for a positive 0.1% slice); **AC-UI-002.2 fail** (no loading state while `GET /equipos` pending; negative General/FO assertion uses `expect.anything()` excluding the real `null`). Residual: stale Unit id in `general_fo` query key.
- **Correction + re-verification (2026-12-15, D-182, `AWAITING_OWNER_APPROVAL`, `[ ]`):** bounded correction inside the 15 T02 files — ISO-8601-with-offset `generated_at`; `general_fo` query keys normalized; Unit view loading state + exact `null` assertion; strictly positive donut arcs for positive shares. Gate 100 files / 1,073 tests (+4), lint 0, build 0. Codex independent re-verification **VERDICT PASS** — all 4 findings resolved, AC-UI-002.1 and AC-UI-002.2 PASS.
- **Approval (2026-12-15, D-183):** owner APPROVED T02. `[x]` closed.
### T03 — Independent verification and Checkpoint C `[x]` APPROVED
- **Agents:**
  - OpenCode: read-only static sweep of the whole S06 diff (`plan.md` §8), including the T02 frontend diff, which it did not author.
  - Claude: Checkpoint C review and the single full regression.
- **Depends on:** T02 verified.
- **Files in scope:** read-only. Only Pi writes the evidence record in `docs/seasontasks.md`.
- **Non-goals:** fixing findings (they go back to the Coordinator); re-running per-task gates in place of the full regression.
- **Acceptance:**
  - every `plan.md` §8 check holds;
  - 28/28 ACs are traced to passing checks;
  - E1–E7 (`spec.md` §6) each have at least one passing automated check;
  - the full regression passes against the baseline plus the S06 deltas;
  - the Checkpoint C package goes to the owner.
- **Gate (Claude, run once):**
  ```bash
  cd backend && .venv/bin/python -m pytest tests/ -q && .venv/bin/python -m pytest sql_tests/ -q && .venv/bin/python -m mypy app
  cd ../frontend && pnpm test && pnpm lint && pnpm build
  ```
  Then delete any generated `hashrelation/**/__pycache__/`.
- **STOP:** any FAIL or BLOCKED verdict, or a §8 check that does not hold. Otherwise stop at Checkpoint C for owner sign-off. No commit, promotion or archive without explicit owner authorization.
- **Covers:** AC-OPS-001.1, AC-OPS-003.2. Re-confirms all ACs.

## 2. Dependency graph
```
baseline → T01 (gate A → OWNER GATE: contract → freeze → gate B) → T02 → T03 → Checkpoint C (owner)
```

## 3. Acceptance traceability (28 / 28)
| AC | Task |
|---|---|
| STK-001.1, STK-002.1, STK-002.2 | T01 |
| COB-001.1, COB-001.2, COB-002.1, COB-002.2, COB-003.1, COB-003.2 | T01 |
| VAL-001.1, VAL-002.1, VAL-003.1 | T01 |
| VAL-003.2 | T02 |
| SEC-001.1, SEC-002.1, SEC-002.2, SEC-003.1 | T01 |
| API-001.1, API-001.2, API-002.1 | T01 |
| UI-001.1, UI-002.1, UI-002.2, UI-003.1 | T02 |
| OPS-002.1, OPS-003.1 | T01 |
| OPS-001.1, OPS-003.2 | T03 |
- **Verification (2026-12-15, D-184, `AWAITING_OWNER_APPROVAL`, `[ ]`):** OpenCode static sweep PASS (8/8 plan §8 checks, T02 diff reviewed independently); Claude Checkpoint C **VERDICT PASS** — backend 1,650 passed / 0 failed, `sql_tests` 50, mypy 119 clean, frontend 100 files / 1,073 tests, lint 0, build 0; 28/28 ACs PROVEN (0 INDIRECT, 0 MISSING); E1–E7 all PASS; volume probe max 0.449 s. Backend delta +21 vs S05 (16 new S06 tests + 3 contract − 1 moved + 3 RBAC matrix routes).
- **Approval (2026-12-15, D-185):** owner manual UAT passed on the isolated staging stack (`:5174`/`:8001`/`:55432`, never `:5432`/`:8000`), then torn down; Checkpoint C APPROVED; T03 `[x]` closed; change archived to `openspec/changes/archive/2026-12-s06-metricas-analiticas/`; committed on `S06` and merged into `P2-Implementations` and `main`.
