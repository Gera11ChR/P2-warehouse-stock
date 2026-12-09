# Tasks — S02: Three-State Stock Health & Notifications

**Change ID:** `2026-12-s02-salud-stock-notificaciones` · **SDD phase:** 6 (Task Decomposition) — submitted for final Checkpoint B · **Season status:** `APPROVED_FOR_IMPLEMENTATION` (Checkpoint B approved, D-145)
**Derived from:** `spec.md` v1.2 (32 REQ / 47 AC; requirement text unchanged since Checkpoint A, D-142) and `plan.md` (approved for task decomposition, D-144). This file adds no requirement and no design; section references (`plan §n`) point to the approved mechanism.

## 0. Rules for every task
- **Authorization:** each task needs its own explicit owner authorization. Approving this file (Checkpoint B) authorizes none of them. After each task: implement → independent verification → submit → **stop** until the owner authorizes the next one. A verification PASS is not owner approval.
- **Sequence:** backend-first. T00 → database (T01–T05) → backend (T06–T08) → contract (T09) → frontend (T10–T11) → regression (T12). Order may change only with owner approval.
- **Roles:**
  - **Pi** (Herdr pane `w1:p5`) is the session orchestrator only: it coordinates Herdr panes, routes each Claude-authored dispatch to the approved executor pane, monitors execution, prevents duplicate execution, and collects executor/verifier reports. Pi does not author or change requirements, design tasks, modify application code, verify results, approve checkpoints, or advance the SDD lifecycle.
  - **Claude** (Coordinator, Herdr pane `w1:p2`) owns SDD coordination: requirement traceability (§3); writing each dispatch (file scope, acceptance criteria, verification commands); checking that the diff stays in scope; verifying independently (re-running the commands, reviewing against `spec.md` and `plan.md`); recording progress in `docs/seasontasks.md` and `MEMORY.md`; and every approval gate. Claude authors the dispatch; Pi delivers it. Claude does not implement a task an executor is executing, and does not verify its own code.
  - **Executors** (Codex `w1:p3`, OpenCode `w1:p1`) execute exactly one authorized task: only its approved file scope, acceptance criteria and verification commands; they report failures and blockers, and stop immediately after the task. Each dispatch carries these prohibitions:
    - no other files;
    - no commits, merges or pushes;
    - no venv or dependency changes;
    - no operational `p2` database or shared PostgreSQL target, only the private disposable test cluster;
    - no work on the next task.

    An executor never verifies its own implementation.

- **Executor and model routing** (owner-approved):
  | Task | Executor | Model | Effort |
  |---|---|---|---|
  | T00 | Codex | GPT-6.1-Sol | Medium |
  | T01 | Codex | GPT-6.2-Sol | High |
  | T02 | Codex | GPT-6.2-Astra | High |
  | T03 | Codex | GPT-6.2-Sol | High |
  | T04 | Codex | GPT-6.2-Astra | High |
  | T05 | Codex | GPT-6.2-Astra | High |
  | T06 | OpenCode | DeepSeek V4.1 Flash 1017 | High |
  | T07 | Codex | GPT-6.2-Sol | High |
  | T08 | Codex | GPT-6.2-Astra | High |
  | T09 | Codex | GPT-6.1-Sol | Medium |
  | T10 | Codex | GPT-6.2-Sol | High |
  | T11 | Codex | GPT-6.2-Sol | High |
  | T12 | OpenCode | DeepSeek V4.1 Flash 1017 | High |

  Claude is the independent verifier for every task. If an assigned model is unavailable: preserve task state, report the issue, propose a fallback, and obtain owner approval before changing executor or model. Never silently switch models or launch a duplicate execution.

- **Temporary routing override (owner, 2026-12-03, D-151):**
  - T05 is executed by Claude `w1:p2` (Opus 5.5, high) while Codex is quota-held.
  - The verifier for T05 is Pi `w1:p5`, independent and read-only (re-runs the commands, reviews the diff and the database assertions).
  - T07, T08, T10 and T11 remain with Codex; T06 and T12 remain with OpenCode.
  - The override expires when Codex's 5-hour quota resets (17:34) or when the owner revokes it. T05 keeps its exact scope, acceptance criteria and stop rules.

- **Frontend routing override (owner, 2026-12-04, D-160):**
  - For T10 and T11 ONLY, the executor is Claude `w1:p2` (Sonnet 5.5, high effort), and the independent verifier/auditor is Codex `w1:p3` (GPT-6.2-Sol, high). This supersedes the T10/T11 rows of the routing table and the T10/T11 line of the D-151 block.
  - Codex does not implement T10/T11. It audits the diff against tasks.md §1 (T10, T11) and plan §5, checks the exact file scope, and independently runs `cd frontend && pnpm test && pnpm lint && pnpm build`. Claude never verifies its own code.
  - T10/T11 keep their exact scope, acceptance criteria and stop rules (each needs its own owner authorization; a PASS never authorizes the next task). No backend, contract or S01 artifact may be touched.
  - At T12 the normal matrix is restored: Claude returns to Coordinator/Verifier and OpenCode `w1:p1` (DeepSeek V4.1 Flash 1017, high) executes T12.
  - The override expires after T11 acceptance or when the owner revokes it.

- **Specialist subagent delegation** (mandatory evaluation, optional spawning):
  - For each newly authorized task, the assigned executor evaluates whether specialist subagents would materially improve the implementation.
  - OpenCode uses the existing `.opencode/agents/` definitions, respecting their documented responsibilities. Codex uses its own native subagent capabilities when supported and beneficial; OpenCode agent definitions are not assumed to be executable in Codex.
  - Specialists inherit the parent task's file scope, restrictions, dependencies and acceptance criteria. No specialist may authorize additional tasks, modify governance requirements, expand scope, or initiate unauthorized operations; and a specialist never acts as the independent verifier of its own work.
  - Only the Coordinator (Claude) delegates. Pi coordinates dispatch and monitoring without inventing specialist roles or changing task requirements.
  - Verification stays with Claude and reuses existing valid evidence; do not repeat successful suites or add redundant verification agents. A verification PASS never authorizes the next task.
- **Commands** (from the worktree, with its own venv):
  - backend `cd backend && .venv/bin/python -m pytest <paths> -q`;
  - SQL `cd backend && .venv/bin/python -m pytest sql_tests/ -q`;
  - types `cd backend && .venv/bin/python -m mypy app tests` (scope used for the S01 evidence);
  - frontend `cd frontend && pnpm test && pnpm lint && pnpm build`.

  Tests run only on the private disposable cluster that `tests/conftest.py` creates.
- **Evidence for each task:**
  - changed files;
  - commands with their PASS/FAIL counts;
  - the ACs covered;
  - open risks;
  - `git diff --stat` limited to the task scope;
  - executor and model used;
  - specialist subagents actually invoked (if any);
  - implementation outcome, verification result, and blockers or deviations (if any);
  - next task awaiting authorization (never started without explicit owner authorization).
- **Stop rules:**
  - Any failure in an existing test, a deadlock reproduced, or a needed change outside the task scope stops the task and goes to the owner.
  - A failure is never worked around in `fn_*`, existing services, the audit ledger or the S01 contract artifacts.

## 1. Tasks

### T00 — S01 regression baseline (precondition, D-144)
- **Depends on:** none. **Executor:** Codex runs the commands only; no file edits. **Verifier:** Claude reviews the raw output.
- **Scope:** read-only. Frontend `node_modules` already exists, so no install is planned; any install or venv change is ASK FIRST.
- **Acceptance:**
  - backend, SQL and frontend suites, mypy, lint and build all pass on this worktree at the current branch head;
  - counts are recorded and compared with the last S01 evidence (D-132: 1,479 backend, 50 SQL, 962 frontend; later approved deltas allowed).

  Any failure is reported, not fixed.
- **Verify:** the four command groups in §0.
- **Gate:** T01 cannot be authorized until the owner accepts the T00 baseline.

### T01 — Migration 0032: classification function, tables, revision pin (plan §2, §2.1, §2.2, §2.7) — scope amended (owner, 2026-12-03)
- **Depends on:** T00. **Executor:** Codex. **Verifier:** Claude.
- **Scope — deliverables (original):**
  - new `backend/alembic/versions/0032_salud_stock_notificaciones.py` with the function and both tables, plus the downgrade for them;
  - `backend/app/revision.py` (`EXPECTED_TENANT_REVISION = "0032"`);
  - `backend/app/models/notificacion.py`;
  - new `backend/tests/test_migracion_0032.py` and `backend/tests/test_s02_estado_stock.py` (function level).
- **Scope — existing test files where `"0031"` means the current tenant head (amendment).** Line numbers are at `3046135`.
  - **Rule:** replace each current-head literal with `EXPECTED_TENANT_REVISION`, imported from `app.revision`. Keep every genuinely historical `"0030"`/`"0031"` literal, and the 0030 starting state a test deliberately prepares. The approved literal values are the minimum; no other behaviour changes. No new test files.
  - `backend/tests/helpers/entorno_aislado.py`: 28 (`TENANT_REVISION`), 159 (message).
  - `backend/tests/test_migracion_0031.py`:
    - 358, 361 and 362 (`upgrade head`) are current head;
    - 249 and 379 become explicit historical checks: the test upgrades to `"0031"` explicitly, `0031` keeps `down_revision = "0030"`, and the pin is no longer asserted to equal `"0031"`;
    - all other literals are historical.
  - `backend/tests/test_migraciones_tenants.py`:
    - current head: 287, 295, 298, 376, 394 and 419 (target of the row), 408, 462, 515, 519, 605, 611, 646;
    - in the AC-MIGR-010.1 test (≈615–666), the fresh tenant is compared with a template copy at the head; the 0030→0031 column/index difference is computed between copies explicitly at `"0031"` (647) and `"0030"`;
    - historical: 63, 273–280, 377, 396, 620–621, 639, 648, 663.
  - `backend/tests/test_provisioning_migrate.py`:
    - current head: 285, 287, 310, 311, 324 (target), 325 (both), 354, 368 (target), 400, 422, 429, 442;
    - historical starting state: 239–247, 284, 286, 355, 370.
  - `backend/tests/test_migracion_control.py`: 44 (`_TENANT_HEAD`).
  - `backend/tests/test_migracion_0028.py`: 402 and its comment.
  - `backend/tests/test_tenancy_routing.py`: 218, 318, 357, 386.
  - `backend/tests/test_auth_http.py`: 262.
  - `backend/tests/test_unit_scope_t17.py`: 184.
  - `backend/tests/test_users_permissions_t18.py`: 258.
  - `backend/tests/test_platform_audit_t19.py`: 419.
  - `backend/tests/test_aprovisionamiento.py`: 271, 295, 493, 624, 651, 662, 781, 892.
  - `backend/tests/test_provisioning_service.py`: 287, 332, 447, 611.
  - `backend/tests/test_aislamiento_tenants.py`: 812.
- **Unchanged, historical only:**
  - `tests/test_adopcion_p2.py` and `tests/test_preflight_p2_cutover_t26.py` (valid against the 0031 adoption target);
  - `tests/test_baseline_p2.py` (synthetic 0030→0031 cutover baselines);
  - `tests/test_production_target_t26.py` (mocked cutover);
  - `tests/test_preflight_p2_cutover_t26.py` 102–111 and 394–396 (pre-cutover inputs).
- **Scope — legacy P2 adoption path stays at its historical 0031 target (Option (a), owner 2026-12-03).** Only these two application files change:
  - `backend/app/provisioning/service.py` — `apply_tenant_chain` gains a keyword `target_revision: str = "head"`, used as the `alembic upgrade` argument in place of the hard-coded `"head"`. The default keeps provisioning (`service.py:950`) and the runner (`migrate.py:524`) unchanged; no other change.
  - `backend/app/provisioning/adopt.py` — the adoption migration step (≈942) passes `target_revision="0031"` and `expected_revision="0031"`, and the adoption verification step (≈964) passes `expected_revision="0031"` to `verify_tenant_metadata`. The default for that call is `EXPECTED_TENANT_REVISION`, which would otherwise fail at 0032. No other change.
  - **Unchanged:** `LEGACY_REVISIONS` (`adopt.py:76`), the post-migration verifier (`adopt.py:1030`) and `scripts/baseline_p2.py:364` already accept exactly 0030→0031. The historical `"0031"` literals in `tests/test_adopcion_p2.py` (296) and `tests/test_preflight_p2_cutover_t26.py` (580) stay valid; both files are not edited.
  - **Accepted residual:** a legacy-adopted tenant stays at 0031, and the fail-closed resolver denies it until the owner-approved 0032 rollout window (plan §8) migrates it through the runner.
- **Covers:** AC-HEALTH-001.1, 001.2, 001.3, 002.1 (function level); the table constraints behind REQ-NOTIF-002 and REQ-NOTIF-009 (partial unique index, read-before-delete CHECK).
- **Acceptance:**
  - `fn_estado_stock` returns the exact spec boundaries;
  - a second open episode for the same record is rejected;
  - a state row with `eliminada_en` and no `leida_en` is rejected;
  - upgrade and downgrade on a disposable tenant leave existing tables and data identical;
  - the runner and provisioning accept 0032 and reject other revisions;
  - every current-head literal listed above uses `EXPECTED_TENANT_REVISION`, and every historical literal is preserved;
  - legacy P2 adoption still ends at `0031` and its post-migration verifier passes (`tests/test_adopcion_p2.py`, `tests/test_preflight_p2_cutover_t26.py` unchanged and passing); normal provisioning and the runner still migrate to `head` = `EXPECTED_TENANT_REVISION`;
  - the full backend pytest suite passes.
- **Verify:**
  - focused: `cd backend && .venv/bin/python -m pytest tests/test_migracion_0032.py tests/test_s02_estado_stock.py tests/test_migraciones_tenants.py tests/test_provisioning_migrate.py tests/test_migracion_0031.py tests/test_adopcion_p2.py tests/test_preflight_p2_cutover_t26.py -q -rfEs`;
  - full backend pytest suite: `cd backend && .venv/bin/python -m pytest tests/ -q -rfEs` and `cd backend && .venv/bin/python -m pytest sql_tests/ -q -rfEs`.
- **Note:** T02 and T03 extend the same, never-applied revision file. Revision 0032 is never applied outside disposable clusters before T05 closes, so this is not an edit of an applied revision.

### T02 — Reconciliation function and deferred triggers (plan §2.3, §2.4)
- **Depends on:** T01. **Executor:** Codex. **Verifier:** Claude.
- **Scope:**
  - `0032_salud_stock_notificaciones.py` (reconcile function, five wrapper functions, five `DEFERRABLE INITIALLY DEFERRED` constraint triggers with the material lock, and their downgrade);
  - new `backend/tests/test_s02_episodios.py`.
- **Covers:** AC-NOTIF-001.1–001.5, AC-NOTIF-003.2 (database part: re-entry opens a new episode), AC-NOPS-002.1, AC-HEALTH-003.1/003.2 (override and fallback drive episodes per Unit).
- **Acceptance:**
  - transfer, minimum edit, continuing episode, resolution and FO record removal give the expected open/closed episodes, with times equal to the causing transaction's `now()`;
  - a minimum change plus a stock change in one transaction (the FO `PATCH` path) produces only the final-state transition;
  - a rolled-back change leaves no episode change;
  - the triggers write no `auditoria_eventos` or `actas_reportes` rows;
  - no existing `fn_*`, trigger or test changes.
- **Verify:** `pytest tests/test_s02_episodios.py tests/test_migracion_0032.py` plus the existing stock-workflow tests `pytest tests/ -q -k "movimiento or transfer or devol or seguimiento or fibra or ajuste"` (all PASS).

### T03 — Activation without a write gap (plan §2.6)
- **Depends on:** T02. **Executor:** Codex. **Verifier:** Claude.
- **Scope:** `0032_salud_stock_notificaciones.py` (`LOCK TABLE … SHARE ROW EXCLUSIVE`, backfill); `tests/test_migracion_0032.py`.
- **Covers:** AC-NOPS-004.1 (complete upgrade/downgrade with triggers), AC-NOPS-004.2.
- **Acceptance:**
  - every record already critical at upgrade gets exactly one open episode with `iniciado_en` = migration transaction time and `inicializado_en_activacion = true`;
  - non-critical and no-minimum records get none;
  - a writer blocked during the upgrade is reconciled by the triggers after commit (two connections);
  - downgrade removes only S02 objects and leaves existing data byte-identical.
- **Verify:** `pytest tests/test_migracion_0032.py`.

### T04 — Concurrency matrix (plan §2.5)
- **Depends on:** T03. **Executor:** Codex (tests only). **Verifier:** Claude.
- **Scope:** `tests/test_s02_episodios.py` (concurrency section; two real connections on the private cluster). No production-code change; if one is needed, **stop**.
- **Covers:** AC-NOTIF-002.1 and the write-skew/deadlock analysis in plan §2.5.
- **Acceptance:**
  - for each stock path (transfer, cancellation, return, consumption closure, FO adjustment) against each minimum path (catalog minimum edit, Unit override edit), plus a first transfer into a Unit against a catalog minimum edit: no deadlock, no lock timeout, at most one open episode per record, and the final episodes match the committed state;
  - concurrent transfers into the same Unit give one episode.
- **Verify:** `pytest tests/test_s02_episodios.py -k concurr` run 5 consecutive times, all PASS.

### T05 — Tenant isolation and runtime-role privileges (plan §2.8)
- **Depends on:** T03. **Executor:** Codex (tests only). **Verifier:** Claude.
- **Scope:** extend `tests/test_grants_runtime.py` (or a new `tests/test_s02_runtime_role.py`); no grant code change. If privileges are missing, **stop** and report.
- **Covers:** AC-NSEC-003.1 (database part).
- **Acceptance:**
  - on a tenant migrated to 0032 by the existing runner, the `dms_*_rt` role can fire the triggers (stock write → episode written) and read/write `notificaciones_estado_usuario`;
  - the role still cannot UPDATE or DELETE the ledger tables;
  - an episode written in tenant A is absent from tenant B's database.
- **Verify:** `pytest tests/test_grants_runtime.py tests/test_s02_runtime_role.py tests/test_aprovisionamiento.py`.

### T06 — `estado_stock` on inventory reads (plan §3.1)
- **Depends on:** T01 (function), T05. **Executor:** OpenCode. **Verifier:** Claude.
- **Scope:**
  - `backend/app/schemas/inventario.py` (4 schemas);
  - `backend/app/services/inventario.py`, `backend/app/api/v1/fibra.py`, `backend/app/api/v1/equipos.py` (add `func.fn_estado_stock(...)` to the existing queries);
  - `tests/test_s02_estado_stock.py` (API level).
- **Covers:** AC-HEALTH-001.1–003.2 (API level), AC-HEALTH-004.1, AC-HEALTH-006.1; REQ-NAPI-001 (field present).
- **Acceptance:**
  - General, FO (list and post-`PATCH` response) and Unit reads return the state computed by `fn_estado_stock`;
  - General, FO and Unit agree for equal stock/minimum;
  - `alerta_stock` and every other field are unchanged;
  - reads write nothing.
- **Verify:** `pytest tests/test_s02_estado_stock.py` plus the existing inventory, FO and Unit API tests (`-k "inventario or fibra or equipo"`).
- **Expected contract drift:** `test_AC_RBAC_011_1_real_offline_export_matches_candidate` is expected to fail from T06 until T09. It is reported as expected drift, never "fixed" by editing S01 artifacts.

### T07 — Notification service: visibility predicates (plan §3.2, §3.3)
- **Depends on:** T06. **Executor:** Codex. **Verifier:** Claude.
- **Scope:** `backend/app/schemas/notificacion.py`, `backend/app/services/notificaciones.py`, new `tests/test_s02_notificaciones_service.py`.
- **Covers:** AC-NOTIF-003.1, 003.2, 004.1, 005.1, 005.2, 006.1, 006.2, 007.1, AC-NSEC-001.1, 001.2 (service level).
- **Acceptance:**
  - stock notices carry origin label and material description;
  - transfer notices are one per confirmed TEAMS movement into a Unit, emitted at the first `TEAMS_TRANSFERENCIA` audit time, and `DEVOL` and drafts are never included;
  - a cancelled transfer is kept with `cancelada = true`;
  - 24 h boundary on both kinds;
  - resolved episodes disappear;
  - ordering newest first, `total` exact, list capped at 50, and the identifier filter applied before the cap;
  - activation episodes yield exactly one notice each, expire at 24 h and are not re-notified (AC-NOPS-004.2, notification part);
  - malformed historical `detalles` don't break the query.
- **Explicit deactivation tests (REQ-NOTIF-004):**
  - **D1:** a material with `is_active = false` hides its stock notices in General, FO and Units;
  - **D2:** a Unit with `is_active = false` hides its stock and transfer notices;
  - **D3:** a section with `is_active = false` hides its General notices;
  - **D4:** reactivation within 24 h shows the same notices again, with the same id and read state;
  - **D5:** deactivation writes nothing and doesn't close the episode.
- **Verify:** `pytest tests/test_s02_notificaciones_service.py`.

### T08 — Notification endpoints and authorization (plan §3.4)
- **Depends on:** T07. **Executor:** Codex. **Verifier:** Claude.
- **Scope:**
  - `backend/app/api/v1/notificaciones.py` and router registration in `backend/app/main.py`;
  - `backend/app/auth/permissions.py` (three `ROUTE_PERMISSIONS` entries with `{inv_general.ver, inv_fo.ver, unidad_inv.ver, unidades.ver}`);
  - new `tests/test_s02_notificaciones_api.py`.
  - `backend/tests/test_rbac_matriz.py` — ONE line only: add `"notificacion_id": _MISSING_ID,` to the values map in `_real_path()` (~line 120-134), so the S01 role-route matrix evaluates `DELETE /api/v1/notificaciones/{notificacion_id}` and `POST /api/v1/notificaciones/{notificacion_id}/leida`. No matrix rule, assertion, parametrisation or expected-code change; this is required because the harness formats every `ROUTE_PERMISSIONS` template and the new parameter was unknown to it (owner-approved bounded scope addition, 2026-12-03).

  No change to `authorize()`, `get_principal`, the S01 permission matrix or roles.
- **Covers:** AC-NOTIF-008.1, 009.1, 009.2, 010.1, AC-NSEC-001.1, 001.2, 002.1, 003.1, 004.1, 004.2, 005.1, AC-NAPI-002.1, 003.1, 004.1; deactivation D1–D4 repeated at API level.
- **Acceptance:**
  - per-user read and delete;
  - deleting an unread notice returns 409 `NOTIFICACION_NO_LEIDA` in the standard envelope;
  - a foreign, expired, malformed or nonexistent id gives the same 404 and changes nothing;
  - POST and DELETE without CSRF are rejected;
  - a tenant user holding none of the four permissions gets 403 (D-144), and PA gets the existing S01 response;
  - revoking a permission takes effect on the next request;
  - a cross-tenant id gives 404;
  - the payload contains only the REQ-NSEC-005 fields;
  - audit and acta row counts are unchanged;
  - `test_route_inventory_covered` and `test_permissions_matrix.py` pass unchanged.
  - the S01 role-route matrix passes for the two new routes with the same decision classes as every other route, and no S01 assertion was altered.
- **Verify:** `pytest tests/test_s02_notificaciones_api.py tests/test_permissions_matrix.py` plus the route-inventory test module and `tests/test_s02_notificaciones_service.py`.

### T09 — S02 contract freeze (plan §4) — owner approval stop inside the task
- **Depends on:** T08. **Executor:** Codex prepares the export and diff; the freeze is written only after the owner approves the exact diff. **Verifier:** Claude.
- **Scope:**
  - new `hashrelation/s02/t09/` (export, diff record, `openapi.snapshot.json`, `.sha256`);
  - new `backend/tests/test_openapi_contract_s02.py`;
  - in `backend/tests/test_openapi_contract.py`, only the live-export test moves out; the S01 historical checks stay as they are.

  `hashrelation/s01/` is never written.
- **Covers:** AC-NAPI-001.1, AC-NAPI-005.1.
- **Acceptance:**
  - the diff contains exactly `estado_stock` on 4 schemas, 3 operations and their 2 schemas;
  - the owner approves it;
  - the S02 test compares the live export byte-for-byte with the S02 snapshot;
  - sha256 of every file under `hashrelation/s01/t25/` is identical before and after;
  - all S01 contract tests still pass.
- **Verify:** `sha256sum hashrelation/s01/t25/*` (before/after) and `pytest tests/test_openapi_contract.py tests/test_openapi_contract_s02.py`.

### T10 — Frontend: three-state badges (plan §5)
- **Depends on:** T09 (frozen contract). **Executor:** Codex. **Verifier:** Claude.
- **Scope:**
  - `frontend/src/types.ts`, the Zod schemas that parse inventory rows, `frontend/src/utils/stockLevel.ts`;
  - `InventoryTable.tsx`, `EquipoInventoryTable.tsx`, `pages/FibraOptica.tsx`;
  - tests in sibling `__tests__/`.

  KPI cards unchanged.
- **Covers:** AC-HEALTH-004.2, AC-HEALTH-005.1.
- **Acceptance:**
  - the badge is taken only from `estado_stock`: Crítico red, Bajo amber, Óptimo green, "—";
  - no client threshold remains (the 1.5× and stock ≤ 0 rules are removed);
  - column set and order are unchanged;
  - the "Alertas Stock" KPI still counts `alerta_stock`.
- **Verify:** `cd frontend && pnpm test && pnpm lint && pnpm build`.

### T11 — Frontend: notification bell (plan §5)
- **Depends on:** T10. **Executor:** Codex. **Verifier:** Claude.
- **Scope:**
  - `frontend/src/services/notificaciones.ts`, `src/schemas/notificacion.ts`, `src/hooks/useNotificaciones.ts`, `src/hooks/queryKeys.ts`;
  - new `src/components/NotificationBell.tsx`, `src/components/Header.tsx`;
  - the existing transfer-confirmation mutation hook (invalidation only);
  - tests in `__tests__/`.
- **Covers:** AC-NOTIF-011.1, AC-NOTIF-012.1.
- **Acceptance:**
  - bell left of the user menu, only for principals with an organization;
  - counter = `total`;
  - popover "Centro de Alertas" with stock and transfer items and the "Cancelada" chip;
  - "Leída" action, and a "Borrar notificación" button disabled until the item is read;
  - empty state "Sin notificaciones pendientes";
  - refetch every 60 s, on window focus and after the user's own confirmed transfer;
  - write calls carry CSRF through the existing `api.ts` client.
- **Verify:** `cd frontend && pnpm test && pnpm lint && pnpm build`.

### T12 — Full regression, traceability and Checkpoint C package
- **Depends on:** T11. **Executor:** OpenCode runs the commands; Claude prepares the drift and traceability review. **Verifier:** Claude.
- **Scope:** no code; evidence only.
- **Covers:** AC-NOPS-001.1, AC-NOPS-003.1.
- **Acceptance:**
  - full backend, SQL, mypy, frontend test, lint and build pass, with counts compared to T00;
  - suites pass with network access disabled for the test processes;
  - every one of the 47 ACs maps to a passing test (§3);
  - `git diff` against the branch baseline is limited to the files declared in T01–T11.
- **Verify:** §0 commands, plus the T00 comparison.
- **Next, not in this file:** integration in `P2-Test_Imp`, any application of 0032 to a non-disposable database, and promotion to `main` are separate owner authorizations (plan §8).

## 2. Dependency graph
```
T00 → T01 → T02 → T03 ─┬→ T04
                       └→ T05 → T06 → T07 → T08 → T09 → T10 → T11 → T12
```
T04 must PASS before T12; it may run in parallel with T05–T11 only if the owner authorizes both.

## 3. Acceptance traceability (47 / 47)
| AC | Task(s) | AC | Task(s) |
|---|---|---|---|
| HEALTH-001.1, 001.2, 001.3, 002.1 | T01, T06 | NOTIF-008.1, 009.1, 009.2, 010.1 | T08 |
| HEALTH-003.1, 003.2 | T02, T06 | NOTIF-011.1, 012.1 | T11 |
| HEALTH-004.1, 006.1 | T06 | NSEC-001.1, 001.2 | T07, T08 |
| HEALTH-004.2, 005.1 | T10 | NSEC-002.1, 004.1, 004.2, 005.1 | T08 |
| NOTIF-001.1–001.5 | T02 | NSEC-003.1 | T05, T08 |
| NOTIF-002.1 | T04 | NAPI-001.1, 005.1 | T09 |
| NOTIF-003.1, 004.1, 005.1, 005.2, 006.1, 006.2, 007.1 | T07 | NAPI-002.1, 003.1, 004.1 | T08 |
| NOTIF-003.2 | T02, T07 | NOPS-001.1, 003.1 | T12 |
| REQ-NOTIF-004 deactivation (no scenario; D1–D5) | T07, T08 | NOPS-002.1 | T02 |
| | | NOPS-004.1 | T01, T03 |
| | | NOPS-004.2 | T01, T03 (episode part), T07 (notification part) |

## 4. Material risks for Checkpoint B
| Risk | Where it is contained |
|---|---|
| Deferred trigger error aborts a stock commit | T02 path tests, T04 matrix; stop rule (§0) |
| Deadlock between the material lock and existing row locks | T04 (5 runs); stop and report |
| Contract test red from T06 to T09 | Recorded as expected drift; S01 artifacts never touched; closed by T09 |
| Runtime-role privileges on new objects | T05; existing grants routine only |
| Migration 0032 briefly blocks writes per tenant | Applied only on disposable clusters in S02 tasks; any real tenant needs an owner-approved window (plan §8) |
| Executor and verifier separation (Codex/OpenCode) | Codex and OpenCode never verify their own task; Claude re-runs the commands and reviews the diff against scope |
