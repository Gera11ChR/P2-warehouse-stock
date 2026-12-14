# Tasks — S05: Configuration Navigation & Catalog Relocation

**Change ID:** `2026-12-s05-configuracion-reubicacion-catalogo` · **Status:** Checkpoint AB APPROVED 2026-12-14 (D-169) · T01 APPROVED (D-171) · T02 APPROVED (D-173) · T03 APPROVED, Checkpoint C SIGNED OFF, ARCHIVED (D-175) · **Derived from:** `spec.md` v1.0 (11 REQ / 12 AC) and `plan.md`. This file adds no requirement.

> **Execution record (2026-12-14).** T01 `[x]` APPROVED (owner D-171): verified PASS by Codex (13/13 audit rows CONFIRMED, 146 passed / 0 failed / 0 skipped, mypy 116 clean); R1 report-only, residual for future hardening. T02 `[x]` APPROVED by owner (D-173) after the bounded correction and Codex re-verification PASS (only `MainLayout.test.tsx` changed, PA `navegar('catalogo')` rejection asserted, AC-NAV-002.1; gate 98 files / 1,045 tests, lint 0, build 0). T03 executed (D-174): OpenCode static sweep PASS (7/7 checks, T02 diff rows PASS); Claude Checkpoint C **VERDICT PASS** — backend 1,629 passed / 0 failed, `sql_tests` 50, mypy 116 files clean, frontend 98 files / 1,045 tests, lint 0, build 0; 12/12 ACs (11 PROVEN, 1 INDIRECT: SEC-002.1), E1–E5 all with passing checks. `AWAITING_OWNER_APPROVAL` (Checkpoint C sign-off); no commit, archive or merge.
> **Final record (D-175, 2026-12-14).** Manual UAT **passed** on an isolated staging stack (`:5174` frontend, `:8001` backend, `:55432` disposable PostgreSQL cluster; never `:5432`/`:8000`), then torn down and verified stopped. Owner signed Checkpoint C; T03 `[x]` APPROVED; change archived to `openspec/changes/archive/2026-12-s05-configuracion-reubicacion-catalogo/`; committed on `S05` and merged into `main`.

## 0. Rules for every task
- **Roles (Q10).** Pi is the Coordinator: it dispatches tasks, makes every git write, and updates `docs/seasontasks.md` and `MEMORY.md`. The executors for each task are named below. A verifier PASS is not owner approval.
- **Precondition.** Before T01, Pi records the regression baseline at `2d76e5f`: backend `tests/`, `sql_tests/`, mypy, and frontend test/lint/build. Failures are reported, not fixed. *(Recorded 2026-12-14 from the S04 Checkpoint C evidence, tree `2d76e5f` = S04 merge `eb63234` + 2 governance lines: backend 1,628 passed / 0 failed, `sql_tests` 50, mypy 116 files clean, frontend 97 files / 1,034 tests, lint/build OK. Not re-run by Pi; T03 is the first full regression of S05.)*
- **Executor prohibitions.**
  - Stay within the task's file scope.
  - No commits, merges or pushes.
  - No venv or dependency changes.
  - No access to `p2` or the shared PostgreSQL (`:5432`): tests use the private disposable cluster only.
  - No migration and no edit to `backend/app/`, `backend/alembic/`, `hashrelation/` or OpenAPI.
  - Do not start the next task.
- **Batch stops (`docs/Seasons.md` §2.4).** Hand back to the owner on any of:
  - a contract or schema change becoming necessary;
  - an `OWNER GATE`;
  - a FAIL or BLOCKED verdict, or a failed gate.

## 1. Tasks

### T01 — Q8 RBAC audit (read-only) and stock-invariance test `[x]` APPROVED
- **Agents:**
  - OpenCode (DeepSeek 1214): writes the audit table and the test file.
  - Codex: verifies the audit against the code and runs the gate.
- **Files in scope:**
  - Read only: `backend/app/auth/permissions.py`, `backend/app/api/v1/catalog.py`, `backend/app/security.py`, `backend/app/services/catalogo.py`, `backend/tests/test_rbac_matriz.py`, `backend/tests/test_catalogo_admin.py`.
  - Write: only the new `backend/tests/test_s05_catalogo_invariantes.py` (`plan.md` §4).
- **Non-goals:** fixing any RBAC finding; editing `conftest.py`, existing tests or any `app/` file; covering `nueva_categoria`, reactivation or inactive-category behavior (R1–R3).
- **Acceptance:**
  - the audit table covers every `/api/v1/catalogo*` route and the four explicit points in `plan.md` §5, and Codex marks each row CONFIRMED or DISPUTED;
  - the invariance test passes;
  - all existing catalog, RBAC, tenant and contract suites pass unedited.
- **Gate (Codex):**
  ```bash
  cd backend && .venv/bin/python -m pytest -q tests/test_s05_catalogo_invariantes.py tests/test_catalogo_admin.py tests/test_catalogo.py tests/test_rbac_matriz.py tests/test_permissions_matrix.py tests/test_aislamiento_tenants.py tests/test_openapi_contract.py tests/test_openapi_contract_s02.py tests/test_openapi_contract_s03.py && .venv/bin/python -m mypy app
  ```
- **STOP:**
  - **OWNER GATE** if the audit finds an inconsistency whose fix would need an `app/`, permission or contract change. Report it; do not fix it.
  - Stop if the gate fails.
  - Stop if any path outside the one test file changes.
- **Covers:** AC-CAT-002.1, AC-CAT-003.1, AC-SEC-001.1, AC-SEC-001.2, AC-SEC-002.1.
- **Evidence (2026-12-14, D-170, `AWAITING_OWNER_APPROVAL`, `[ ]`):** executor OpenCode `DeepSeek 1214` — audit of all 13 `/api/v1/catalogo*` operations + the 4 §5 points, R1 report-only (docstring vs route gate), R4 confirmed, no privilege-escalation path, no OWNER GATE; wrote only `backend/tests/test_s05_catalogo_invariantes.py`. Independent verifier Codex: **VERDICT PASS**, 13/13 rows CONFIRMED, gate 146 passed / 0 failed / 0 skipped (disposable Unix-socket cluster), mypy 116 files clean, scope and conftest unchanged.
- **Approval (2026-12-14, D-171):** owner APPROVED T01. `[x]` closed. R1 recorded as a residual for a possible future hardening season (no code/contract change).

### T02 — Frontend relocation to Configuración `[x]` APPROVED
- **Agent:** Claude (frontend and Vitest).
- **Depends on:** T01 verified.
- **Files in scope:**
  - Code: `frontend/src/auth/navAccess.ts`, `frontend/src/components/Sidebar.tsx`, `frontend/src/layouts/MainLayout.tsx`, the new `frontend/src/pages/GestionCatalogo.tsx`, `frontend/src/pages/SeccionGeneral.tsx`.
  - Tests: `layouts/__tests__/MainLayout.test.tsx`, `components/__tests__/Sidebar.test.tsx`, `auth/__tests__/navAccess.test.ts`, `components/__tests__/SeccionGeneral.test.tsx`, the new `pages/__tests__/GestionCatalogo.test.tsx` (`plan.md` §3).
- **Non-goals:**
  - editing `CatalogManagementPanel.tsx`, the catalog hooks, services, schemas or permission labels;
  - adding new permission codes, any URL router or any redesign of `Usuarios`/`Permisos`;
  - adding a reactivate button;
  - any backend change.
- **Acceptance:**
  - `OA` sees `Usuarios`, `Permisos`, `Gestión de catálogo` under `Configuración`, the panel renders, and the breadcrumb is correct;
  - `SZ`/`TC`/`PA` see no entry and `navegar('catalogo')` is ignored;
  - `Sección General` has no catalog block;
  - the material selectors and the panel tests are green unedited.
- **Gate (Claude):** `cd frontend && pnpm test && pnpm lint && pnpm build`.
- **STOP:**
  - the relocation needs an API, permission-code or backend change;
  - any file outside the scope changes;
  - the gate fails.
- **Covers:** AC-NAV-001.1, AC-NAV-002.1, AC-NAV-003.1, AC-NAV-004.1, AC-CAT-001.1.
- **Evidence (2026-12-14, D-170, `CHANGES_REQUESTED`):** executor Claude — 8 modified + 2 new files, all five `plan.md` §3 rows correct; own gate 98 files / 1,044 tests, lint 0, build 0. Independent review Codex (AB addition): **VERDICT FAIL — test coverage only**. AC-NAV-002.1: `navegar('catalogo')` ignored is asserted for SZ/TC but not for PA (PA only asserts the hidden entry + `puedeVerPagina` false). Implementation, scope and re-run (98/1,044, lint 0, build 0) confirmed. Correction awaited from owner.
- **Correction (2026-12-14, D-171, `IN_PROGRESS`):** owner authorized a bounded correction — Claude adds only the missing PA `navegar({ page: 'catalogo' })`-rejected assertion (route stays on `Panel de plataforma`) in `frontend/src/layouts/__tests__/MainLayout.test.tsx`; gate `pnpm exec vitest run src/layouts/__tests__/MainLayout.test.tsx` + `pnpm test`; then Codex re-verifies.
- **Re-verification (2026-12-14, D-172, `AWAITING_OWNER_APPROVAL`, `[ ]`):** correction executed by Claude — focused run 18 passed (was 17), `pnpm test` 98 files / 1,045 tests. Independent re-verification Codex: **VERDICT PASS** — `MainLayout.test.tsx` is the only T02 file changed since the first review, production files unchanged, existing assertions preserved, AC-NAV-002.1 proven for PA through the production `navegar()` path, gate 98 files / 1,045 tests, lint 0, build 0, no residual findings.
- **Approval (2026-12-14, D-173):** owner APPROVED T02. `[x]` closed.

### T03 — Pre-Checkpoint C static sweep and Checkpoint C review `[x]` APPROVED
- **Agents:**
  - OpenCode (DeepSeek 1214): read-only static sweep of the whole S05 diff, including the T02 frontend diff, which it did not author.
  - Claude: Checkpoint C review and the single full regression.
- **Depends on:** T02 verified.
- **Files in scope:** read-only. Only Pi writes the evidence record in `docs/seasontasks.md`.
- **Non-goals:** fixing anything found (findings go back to the Coordinator); re-running per-task gates in place of the full regression.
- **Acceptance:**
  - every static check in `plan.md` §5 holds;
  - 12/12 ACs are traced to passing checks;
  - every §S05.5 bullet E1–E5 (`spec.md` §7) has at least one passing automated check;
  - the full regression passes against the baseline counts plus the S05 deltas;
  - the Checkpoint C package goes to the owner.
- **Gate (Claude, run once):**
  ```bash
  cd backend && .venv/bin/python -m pytest tests/ -q && .venv/bin/python -m pytest sql_tests/ -q && .venv/bin/python -m mypy app
  cd ../frontend && pnpm test && pnpm lint && pnpm build
  ```
  Afterwards, delete any generated `hashrelation/s01/t25/__pycache__/`.
- **STOP:** any FAIL or BLOCKED verdict, or a static check that does not hold. Otherwise stop at Checkpoint C for owner sign-off. No commit, promotion or archive without explicit owner authorization.
- **Covers:** AC-OPS-001.1, AC-OPS-002.1. Re-confirms all ACs.
- **Evidence (2026-12-14, D-174, `AWAITING_OWNER_APPROVAL`):** Part 1 OpenCode static sweep **PASS** — `git diff --exit-code 2d76e5f -- backend/app backend/alembic hashrelation` exit 0; `git status --porcelain` only declared S05 paths; `0034` count 0; `EXPECTED_TENANT_REVISION = "0033"`; `CatalogManagementPanel` imported in non-test code only by itself and `pages/GestionCatalogo.tsx`; `hashrelation/` only `s01/ s02/ s03/`, no `s05/`, no `__pycache__`; protected frontend files unchanged; T02 diff rows all PASS. Part 2 Claude Checkpoint C **VERDICT PASS** — backend `tests/` **1,629 passed / 0 failed** (1,405 s, disposable cluster), `sql_tests` **50**, mypy **116 files clean**, frontend **98 files / 1,045 tests**, lint 0, build 0; **12/12 ACs** (11 PROVEN, 1 INDIRECT: SEC-002.1 because `test_aislamiento_tenants.py` does not fingerprint `ums` and no isolation test calls the category/U.M. endpoints), **E1–E5** all with passing checks. Residuals unchanged (R1 report-only, R2, R3, R4 holds). Non-blocking notes: add `ums` to the isolation fingerprint in a later hardening pass; the moved page keeps its `<h3>`.
- **Approval (2026-12-14, D-175):** owner manual UAT passed (isolated staging stack, torn down), Checkpoint C signed off, T03 `[x]` closed, change archived.

## 2. Dependency graph
```
baseline → T01 → T02 → T03 → Checkpoint C (owner)
```

## 3. Acceptance traceability (12 / 12)
| AC | Task |
|---|---|
| NAV-001.1, NAV-002.1, NAV-003.1, NAV-004.1 | T02 |
| CAT-001.1 | T02 (diff checked in T03) |
| CAT-002.1, CAT-003.1 | T01 |
| SEC-001.1, SEC-001.2, SEC-002.1 | T01 |
| OPS-001.1, OPS-002.1 | T03 |
