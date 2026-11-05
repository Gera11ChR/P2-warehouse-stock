# Tasks — S01: Identity, Tenant, Authentication & RBAC

> **Status: `IMPLEMENTING` — Checkpoint B APPROVED / CLOSED, owner message 2026-11-04: "Apruebo Checkpoint B. Autorizo iniciar T1" (D-032).** T1 is `APPROVED` and closed (owner: "Apruebo T1", D-033); mypy baseline FAIL remains recorded. T2 is `APPROVED` and closed (D-035). T3 is `APPROVED` and closed (D-038); B-009 remains documented as an expected environment limitation. T4 is `APPROVED` and closed (D-040); B-010 remains documented as an environment provisioning limitation. T5 is `APPROVED` and closed (D-042). T7 is `APPROVED` and closed (D-046). T6 is `APPROVED` and closed by the owner on 2026-11-05 (D-048; executed after T7's approval, preserving the dependency order). T8 was authorized alone, executed and verified on 2026-11-05 and is `APPROVED`/closed (D-050). T9 was explicitly authorized alone by the owner, executed and verified on 2026-11-05 and is `APPROVED`/closed (D-052). T10 was explicitly authorized alone, executed, verified and is `APPROVED`/closed (D-054). T11–T33 remain `PENDING` and no next task is authorized. Execution is stopped; the session is handed off. A box becomes `[x]` only when the work is done, its "Hecho cuando" and required verification criteria are satisfied, the evidence is recorded **and the owner has approved the task** (state `APPROVED`, see "Execution protocol").

## 1. Execution protocol — one task at a time, owner approval per task (owner directive)

**Rule: ONE TASK → IMPLEMENT → VERIFY → REPORT → STOP → OWNER APPROVAL → NEXT TASK.** It binds every model, agent and subagent. Approval of Checkpoint B approves the plan and enables the controlled process only; it does **not** authorize executing all tasks. Each task needs its own express authorization. Running consecutive tasks automatically is prohibited.

**Cycle for each task T1–T33:**
1. Verify that its dependencies (see "Dependency overview" and each task's *Depends on*) are `APPROVED`.
2. Confirm that the owner expressly authorized starting *that* task.
3. Execute only the scope of the authorized task; do not anticipate or optimize work belonging to other tasks.
4. Run the tests and verifications the task requires (they may be run within their limits).
5. Record changes and evidence (the task's *Evidence* line and `docs/seasontasks.md`).
6. Present a short report: task executed; files modified; results; tests run and outcomes; pending errors or risks; status of each acceptance criterion ("Hecho cuando").
7. **STOP all execution.** Start no other task in the same turn, even if its dependencies are satisfied.
8. Wait for the owner's express approval.

**Task states** (tracked in `docs/seasontasks.md` §C; all tasks start as `PENDING`):

| State | Meaning |
|---|---|
| `PENDING` | Not yet authorized. |
| `AUTHORIZED` | The owner authorized its execution. |
| `IN_PROGRESS` | Being executed. |
| `AWAITING_OWNER_APPROVAL` | Implementation and verification presented; waiting for review. |
| `APPROVED` | The owner approved the results. Only now is the task closed. |
| `CHANGES_REQUESTED` | The owner requested corrections (same task, same scope). |
| `BLOCKED` | A technical impediment or a pending authorization exists. |

**Checkboxes:** `[x]` means finished, verified **and approved by the owner**. It is never ticked merely because the agent finished coding. A task in `AWAITING_OWNER_APPROVAL` stays `[ ]`.

**Approval and transition:** approving a task only records its acceptance and does **not** authorize the next one. Starting another task requires an express owner instruction naming it, for example: `Apruebo T1. Autorizo iniciar T2.` If the owner writes only `Apruebo T1`, record the approval and stop.

**Model switching:** the owner selects manually the model that executes each task. At the end of a task do not select the next model, do not invoke another agent to begin the next task and do not run extra tasks. The next model recovers context from the canonical documents, Git and the recorded evidence.

**Exceptions and safety:** T26 keeps its independent owner authorization to touch the real `p2` database. No task approval allows changing approved requirements or decisions. Destructive or risky operations on existing data need specific authorization. If a task fails, do not advance. If a dependency is missing, stop and report the block.

**Identifiers:** tasks use `T1..Tn` (`.agents.md` §6) and are cross-referenced as `S01/T1` in `docs/seasontasks.md`. Requirement identifiers are `REQ-<DOMAIN>-<NUMBER>` from `spec.md` v3.1 (59 active). Scenario identifiers `AC-…` are in `spec.md`; `AC-P09-A..F` are in `spec.md` §12.4.
**Order:** backend-first. Frontend tasks (H) cannot start before T25 (contract freeze). Real-database work (T26) is owner-gated. Task sizing: each task is one coherent, independently verifiable change.
**Subagents:** named where they add technical value; in this tool they are manual-only, so reviews by the orchestrator are recorded as orchestrator-perspective reviews.

## 2. Context Reference Protocol per Task

### Purpose

Ensure that every model assigned to tasks T1–T33 consults the relevant project governance, specifications, technical context, and reference materials before implementation, without introducing additional phases, requirements, tasks, or unnecessary documentation.

This protocol applies to all models, agents, and subagents involved in S01.

### 1. Common Governance

Before executing an authorized task, the agent MUST identify and follow the applicable rules and constraints from:

- `docs/constitution.md`
- `.agents.md` and the assigned agent's instructions
- `docs/Seasons.md`
- `docs/seasontasks.md`
- S01 `spec.md`, `plan.md`, and `tasks.md`

The agent is not required to reread these documents in full for every task when their applicable rules have already been established and remain current. Only the relevant sections necessary to execute the authorized task correctly must be consulted.

`spec.md` is the canonical functional specification for S01. `ears.md` is a derived artifact and does not introduce independent requirements.

`docs/seasontasks.md` is a progress and continuity register, not an independent source of requirements or implementation authority.

### 2. Task-Specific Context

#### Backend and PostgreSQL — T2–T26

The agent MUST inspect the applicable requirements and relevant existing backend implementation, including:

- Models, dependencies, and API routers.
- PostgreSQL functions, transactional rules, and database schemas.
- Alembic migrations and database configuration.
- Existing tests and established application behavior.

The agent SHOULD consult `docs/Structure.txt` and `docs/Design Observation 2.txt` whenever they provide relevant context about inventory organization, Units, permissions, operational workflows, or existing business behavior.

Existing implementation patterns and approved database invariants MUST be preserved unless the authorized task explicitly requires a change.

Prefer reusing existing code and mechanisms over introducing unnecessary abstractions or rebuilding functioning components.

#### Frontend — T27–T31

Before implementing the relevant frontend functionality, the agent MUST consult the applicable sections of:

- `docs/Design Observation 2.txt`
- `docs/Structure.txt`
- `docs/DMS_TELECOM_DEMO_VISUAL_OPCION_C.html`
- Approved UI requirements and RBAC matrix in `spec.md`
- Existing components, layouts, styles, and interaction patterns in `frontend/`
- The API contract frozen during T25

The Option C HTML mockup is a visual and structural reference for S01-related interfaces, not an independent functional specification.

The agent MUST preserve its applicable visual patterns and layout conventions while implementing the approved functional behavior.

The agent MUST NOT copy simulated authentication, demonstration credentials, fictional permissions, insecure session storage, or other mockup-only behavior into the production implementation.

Existing interfaces outside the approved S01 scope MUST NOT be redesigned.

The frontend implementation MUST remain compatible with the approved backend API contract and server-enforced authorization rules.

### 3. Authority and Precedence

When a contextual or visual reference describes legacy behavior that has been superseded by an approved decision, the current canonical specification and approved implementation plan take precedence, subject to the Constitution.

Visual references MUST NOT be interpreted as authorization to introduce additional business operations, permissions, endpoints, or functionality.

Existing code represents the current implementation state and MUST NOT override approved requirements.

If a genuine functional, architectural, or security contradiction prevents the authorized task from proceeding, the agent MUST report the conflict to the owner before changing the approved behavior.

Ordinary technical implementation decisions may be resolved within the approved task scope without reopening settled decisions.

### 4. Integration with the Existing Execution Protocol

This context protocol supplements the existing **Execution protocol — one task at a time, owner approval per task**. It does not replace, duplicate, or weaken that protocol.

For each authorized task, the agent MUST:

1. Confirm the owner's explicit authorization and verify approved dependencies.
2. Identify the applicable requirements and relevant context sources.
3. Inspect the existing implementation affected by the task.
4. Implement only the authorized task scope.
5. Execute the required tests and verification procedures.
6. Record concise evidence in the existing task and Season tracking artifacts.
7. Report the results and **STOP**, awaiting the owner's express approval.

**ONE TASK → IMPLEMENT → VERIFY → REPORT → STOP → OWNER APPROVAL → NEXT TASK**

Approval of a completed task does not automatically authorize the next task.

The owner retains control over the model assigned to each task.

### 5. Scope and Maintenance

This protocol establishes how existing project documentation and implementation references must be consulted. It does not introduce new functional requirements, architectural decisions, approval gates, or implementation tasks.

The protocol MUST remain compatible with the Constitution, the approved S01 specification, the existing task dependencies, and the established SDD governance.

Do not duplicate these rules across other documents unless a specific inconsistency requires a minimal correction.

Changes to this protocol must not silently alter the approved scope, permissions, requirements, or task execution sequence.

## 3. Dependency overview

```text
T1 -> T2, T3, T7
T3 -> T4 -> T5 -> T9, T10 ; T4 + T7 -> T6
T7 -> T8 ; T6+T8+T5 -> T11 -> T12 (T9, T10) ; T4+T7+T11 -> T13
T5+T6+T7 -> T14 ; T4 -> T15 ; T9+T10+T14+T15 -> T16 -> T17 -> T18 ; T11+T16 -> T19
T16+T17+T6 -> T20 ; T15..T19 -> T21 ; T14+T16 -> T22 ; T11..T13+T19 -> T23 ; T7,T8,T11,T12,T13 -> T24
T20..T24 -> T25 (contract freeze) -> T26 (owner go), T27 -> T28 -> T29, T30 -> T31 -> T32 -> T33
```


## 4. Phase A. Preparation

### - [x] T1 — Record the pre-season baseline
- **Requirements:** REQ-ISO-006
- **Depends on:** none
- **Responsible / reviewers:** orchestrator (+ @tester)
- **Files / modules:** none (read/run only); evidence recorded in `docs/seasontasks.md`
- **Hecho cuando:** `git status`, branch, HEAD and the results of `pytest tests/`, `pytest sql_tests/`, `mypy app/ tests/`, `pnpm vitest run` on the untouched tree are recorded as PASS/FAIL with counts.
- **Mandatory tests:** the four existing suites (they need PostgreSQL and rewrite `p2_test`)
- **Evidence:** 2026-11-04, `docs/seasontasks.md` §E.3: branch `main`, HEAD `c9b74ae200dfcd2964ab8f10fa11d878eef0a9b4`; pre-existing working-tree changes recorded. `pytest tests/`: PASS 768; `pytest sql_tests/`: PASS 50; `mypy app/ tests/`: FAIL, 8 errors in 2 of 115 checked files; `pnpm vitest run`: PASS 798 tests / 72 files. Both PostgreSQL suites ran sequentially against `p2_test`; tracked backend/frontend contents unchanged (SHA-256 recorded). T1's criterion is to record PASS/FAIL, not to fix the baseline: recording is complete, typing errors remain open. **APPROVED / CLOSED** by owner message "Apruebo T1" (2026-11-04, D-033), checkbox `[x]`; B-008 remains open; no subsequent task authorized.

### - [x] T2 — Check and add the `argon2-cffi` dependency
- **Requirements:** REQ-AUTHN-002
- **Depends on:** T1
- **Responsible / reviewers:** @coder
- **Files / modules:** `backend/pyproject.toml`, `backend/uv.lock`
- **Hecho cuando:** A compatibility check (wheel for the project interpreter, no conflict in `uv.lock`) is recorded; if it passes, `argon2-cffi` is pinned and a 5-line test hashes and verifies a password with Argon2id; if it fails, work stops and the failure is reported.
- **Mandatory tests:** unit test: hash identifies `$argon2id$`; verify ok/ko
- **Gate:** Owner already authorized the addition for the implementation phase; nothing is installed before Checkpoint B approval.
- **Evidence:** 2026-11-05: owner authorized T2 ("T2 — argon2-cffi"); dependency T1 `APPROVED`. Compatibility PASS for CPython 3.12.13 (`backend/.venv`) and uv 0.11.14: `argon2-cffi` 25.1.0 requires Python >=3.8 and ships `py3-none-any`; transitive `argon2-cffi-bindings` 26.1.0 requires >=3.10 and ships `cp310-abi3-manylinux_2_26_x86_64`; isolated resolution against a copy of `uv.lock` resolved 50 packages with no conflict and `uv lock --check` exit 0. `argon2-cffi==25.1.0` pinned in `backend/pyproject.toml`; `backend/uv.lock` updated (existing dependency versions unchanged; `uv` added a Python 3.14 resolution-marker partition required by the new bindings wheels); `uv pip check` PASS (49 packages compatible). New `backend/tests/test_argon2_dependency.py::test_REQ_AUTHN_002_argon2id_hash_and_verify`: `pytest tests/test_argon2_dependency.py -q` PASS 1 in 1.04 s (asserts `$argon2id$`, verify ok, mismatch rejected); credentials were loaded in memory from `backend/.env`, the admin URL touched `p2` only for the `p2_test` existence check, and pytest wrote only to `p2_test`. `mypy app/ tests/`: FAIL with the same 8 pre-existing errors in 2 files (116 files checked vs 115 in T1; the new test adds no error), B-008 unchanged. Generated `p2_backend.egg-info` changes from `uv add` were restored as out-of-scope build artifacts. Checkbox was held at `[ ]` pending approval; **APPROVED / CLOSED** by owner 2026-11-05, checkbox `[x]` (D-035). Approval of T2 does not by itself authorize a later task; the owner separately authorized T3 only.

### - [x] T3 — Settings and startup validation
- **Requirements:** REQ-AUTHN-010, REQ-AUTHN-004, REQ-AUTHN-009
- **Depends on:** T1
- **Responsible / reviewers:** @coder (+ @sec-ops review)
- **Files / modules:** `backend/app/config.py`, `backend/.env.example`, `backend/tests/test_config_*.py`
- **Hecho cuando:** New settings exist: `P2_ENV`, control database URL, tenant secrets file path, MFA key list, session/CSRF/throttle values with the plan defaults; the unused `P2_TOTP_WINDOW_SECONDS`/`P2_TOTP_LOCKOUT_SECONDS` are removed; startup fails (non-secret message) when `P2_ENV` is unset, when production lacks `P2_MFA_ENCRYPTION_KEY`, or when `Secure` cookies are impossible outside development loopback; no secret is logged.
- **Mandatory tests:** config tests: missing/invalid env combinations; log scan for secrets (AC-AUTHN-010.1)
- **Evidence:** 2026-11-05: owner approved T2 and authorized T3 only (D-035); dependency T1 `APPROVED`. Files: `backend/app/config.py`, `backend/.env.example`, new `backend/tests/test_config_security.py` (12 tests), and the suite bootstraps `backend/tests/conftest.py` / `backend/sql_tests/conftest.py` (they set `P2_ENV=development` and loopback `ALLOWED_ORIGINS` so the mandatory startup validation does not depend on the developer's untracked `.env`). Settings added: `P2_ENV` (`development|production`, no default; unset fails), `P2_CONTROL_DATABASE_URL` (default `…/dms_control`), `P2_TENANT_SECRETS_FILE`, MFA key list parsed from comma-separated `P2_MFA_ENCRYPTION_KEY` (alias `P2_MFA_ENCRYPTION_KEYS`) as `SecretStr`s, `P2_MFA_ELEVATION_TTL_SECONDS=300`, `P2_TOTP_MAX_ATTEMPTS=5`; session `1800/28800/43200/604800`, `P2_CSRF_TOKEN_BYTES=32`; login `5/900/900`, source `20/900/900`; TOTP closed-challenge `3/900` and elevation block `900`. Removed: `totp_window_seconds`/`TOTP_WINDOW_SECONDS` and `totp_lockout_seconds`/`TOTP_LOCKOUT_SECONDS`. Startup validation raises non-secret `ConfigError`: `P2_ENV` unset, production without MFA key (no ephemeral key outside development), invalid Fernet key, or HTTP origins outside development loopback (Secure cookies impossible); in development an ephemeral key is generated only when absent. Verification: `pytest tests/test_config_security.py tests/test_config_reportes_tz.py tests/test_cors.py -q` PASS 29; `pytest tests/` PASS 781 in 314.43 s; `pytest sql_tests/` PASS 50 in 5.81 s (both suites sequentially on `p2_test`; `p2` untouched); `mypy app/ tests/` FAIL only the same 8 pre-existing errors in 2 files (117 checked vs 116 after T2), B-008 unchanged. Secret scan: success/failure startup outputs never contain the MFA key or an invalid key value. Environment limitation (B-009, reviewed 2026-11-05): untracked `backend/.env` still lacks `P2_ENV` and contains `http://192.168.1.75:5173`, so startup from that file is intentionally blocked because `Secure` cookies cannot be guaranteed over non-loopback HTTP; this is expected approved-policy enforcement, not an implementation failure. Loopback HTTP remains supported; LAN requires HTTPS. `.env` was not modified; see `docs/seasontasks.md` §E.6. Checkbox was held at `[ ]` pending approval; **APPROVED / CLOSED** by owner 2026-11-05, checkbox `[x]` (D-038). B-009 stays documented as an expected environment limitation, not an implementation defect. Approval of T3 does not by itself authorize a later task; the owner separately authorized T4 only.

## Phase B. Control database

### - [x] T4 — Control database chain and schema
- **Requirements:** REQ-TENANT-002, REQ-TENANT-005, REQ-TENANT-008, REQ-MIGR-004, REQ-RBAC-009
- **Depends on:** T3
- **Responsible / reviewers:** @dba-guard (+ @coder)
- **Files / modules:** `backend/alembic_control/`, `backend/alembic_control.ini`
- **Hecho cuando:** The control chain creates the eight tables of plan §2.1 with CHECKs (role, state, PA⇔no organization), unique `lower(login)`, append-only triggers on `security_audit` (UPDATE/DELETE/TRUNCATE rejected), and grants the runtime role INSERT/SELECT only on it; `upgrade` and `downgrade` run clean; the control chain does not touch any tenant database.
- **Mandatory tests:** migration up/down; duplicate-login rejected (AC-TENANT-005.2); second membership impossible (AC-TENANT-008.1); runtime role denied UPDATE/DELETE on `security_audit`; control migration leaves tenant revisions unchanged (AC-MIGR-004.1); no operational table in control (AC-TENANT-002.*)
- **Evidence:** 2026-11-05: owner approved T3 and authorized T4 only (D-038); dependency T3 `APPROVED`. Files: `backend/alembic_control/` (`env.py`, `script.py.mako`, `versions/0001_control_schema.py`), `backend/alembic_control.ini`, new `backend/tests/test_migracion_control.py` (7 tests). The chain targets only `P2_CONTROL_DATABASE_URL` (never the tenant URL) and creates the eight tables of plan §2.1 with `ck_accounts_role` (PA/OA/SZ/TC), `ck_organizations_state` (PROVISIONING/PENDING_ADMIN_ACTIVATION/ACTIVE/FAILED/SUSPENDED), `ck_accounts_pa_org` (PA ⇔ organization NULL), unique index `uq_accounts_login_lower` on `lower(login)`, append-only `tg_security_audit_inmutable` rejecting UPDATE/DELETE/TRUNCATE on `security_audit`, and `REVOKE ALL ON security_audit FROM PUBLIC` + `GRANT INSERT, SELECT` to the runtime role injected by `env.py` (`-x control_runtime_role` / `P2_CONTROL_RUNTIME_ROLE`, default `dms_control_rt`, identifier validated; skipped with a notice if the role does not exist yet). `downgrade base` drops everything. Verification ran on an isolated temporary PostgreSQL cluster (`initdb`/`pg_ctl` in `/tmp/opencode`, local socket, trust auth, torn down after the module) because the real cluster role `p2admin` lacks CREATEDB/CREATEROLE (B-010); the real `p2`/`p2_test` were not touched by the control chain. Control suite PASS 7 in 15.58 s: up/down clean (8 tables + `alembic_version`, CHECKs and index verified), case-insensitive duplicate login rejected with `UniqueViolation` across organizations (AC-TENANT-005.2), membership by construction single-column with no membership table and `CheckViolation` for PA-with-organization / OA-without-organization (AC-TENANT-008.1), runtime role holds only INSERT/SELECT on `security_audit` (`has_table_privilege` false for UPDATE/DELETE/TRUNCATE; statements fail with `InsufficientPrivilege`) while the owner role is blocked by the trigger (`RaiseException`) for UPDATE/DELETE/TRUNCATE, invalid runtime-role name rejected, tenant chain head `0030` unchanged across control downgrade/upgrade with control tables absent from the tenant database (AC-MIGR-004.1), and no tenant operational table present in the control database (AC-TENANT-002.* / AC-TENANT-001.1). Regressions: `pytest tests/` PASS 788 in 296.25 s; `pytest sql_tests/` PASS 50 in 5.15 s; `mypy app/ tests/` FAIL only the same 8 pre-existing errors (118 files checked), `mypy alembic_control/` clean. The real `dms_control` database is not created here (cutover scope; p2admin lacks CREATEDB). Checkbox was held at `[ ]` pending approval; **APPROVED / CLOSED** by owner 2026-11-05, checkbox `[x]` (D-040). B-010 stays documented as an environment provisioning limitation; the owner directed not to grant permanent CREATEDB/CREATEROLE to the application runtime role. Approval of T4 does not by itself authorize a later task; the owner separately authorized T5 only.

### - [x] T5 — Control access layer and central audit writer
- **Requirements:** REQ-RBAC-009
- **Depends on:** T4
- **Responsible / reviewers:** @coder
- **Files / modules:** `backend/app/control/` (engine, queries, `security_audit` writer), `backend/app/telemetry.py`
- **Hecho cuando:** A writer records authentication, MFA, session, identity, permission, provisioning, denial and organization events with actor, organization, target, result and correlation id, never secrets; a failed audit write is raised, not swallowed; the resolved organization and correlation id are attached to structured log events.
- **Mandatory tests:** unit/integration: every event type writes one row; audit failure surfaces; no secret in rows or logs (AC-RBAC-009.1)
- **Evidence:** 2026-11-05: owner approved T4 and authorized T5 only (D-040); dependency T4 `APPROVED`. Files: `backend/app/control/` (`__init__.py`, `engine.py`, `audit.py`, `queries.py`), `backend/app/telemetry.py`, new `backend/tests/test_control_audit.py` (6 tests) and `backend/tests/helpers/cluster_temporal.py` (shared isolated-cluster fixture); `backend/tests/test_migracion_control.py` was refactored only to consume that fixture (behavior unchanged, still 7 PASS). `app/control/engine.py` builds the async engine exclusively from `CONTROL_DATABASE_URL` with `crear_engine`/`crear_sessionmaker` for isolated tests and a `get_control_session` dependency. `app/control/audit.py` exposes `SecurityEventKind` (authentication, mfa, session, identity, permission, provisioning, denial, organization) and `write_security_event`, which inserts one `security_audit` row with organization, actor, event, result, target, details (jsonb) and correlation id (defaults to the current trace id), redacts sensitive detail keys (password/secret/token/credential/key, including `totp_secret`/`api_key` style names) to `[REDACTED]`, rejects unknown event types with `ValueError`, and flushes inside the writer so a failed audit write raises instead of being swallowed. `app/control/queries.py` provides parameterized `count_events` (event/actor/organization/since) and `list_events` (organization/event/actor/limit). `app/telemetry.py` adds the `organization_id` ContextVar with set/current helpers and attaches the resolved organization and the trace/correlation id to every structured log event via `emit_log`. Verification on the isolated temporary cluster (control chain upgraded first): T5 suite PASS 6 (3.42 s) — every event type writes exactly one row with actor/organization/target/result/correlation; default correlation comes from the trace id; unknown event rejected; a monkeypatched flush failure propagates (`RuntimeError`) and persists no row; secrets appear neither in rows (all redacted, readable fields intact) nor in captured logs (AC-RBAC-009.1); telemetry records carry `organization_id` and `trace_id`. T4 suite re-run after the shared-fixture refactor: PASS 7. Regressions: `pytest tests/` PASS 794 in 315.23 s; `pytest sql_tests/` PASS 50 in 5.20 s; `mypy app/ tests/` FAIL only the same 8 pre-existing errors (124 files checked) — no new error. Checkbox was held at `[ ]` pending approval; **APPROVED / CLOSED** by owner 2026-11-05, checkbox `[x]` (D-042). B-008 remains documented and does not block this approval. Approval of T5 does not by itself authorize a later task; the owner separately authorized T6 only.

### - [x] T6 — Isolated test environment (control + two tenants)
- **Requirements:** REQ-ISO-001
- **Depends on:** T4, T7
- **Responsible / reviewers:** @tester (+ @dba-guard)
- **Files / modules:** `backend/tests/conftest*.py`, `backend/tests/helpers/`
- **Hecho cuando:** Template databases (one per chain, migrated once) are cloned into `dms_ctl_test`, `dms_t_a_test`, `dms_t_b_test`; fixtures yield a control session and two tenant sessions with overlapping seed identifiers; `p2` and `p2_test` are never used by them.
- **Mandatory tests:** catalog test via `pg_database`: one control and two operational databases with separate operational tables (AC-ISO-001.1)
- **Evidence:** 2026-11-05: owner approved T7 and authorized T6 only, now with both dependencies `APPROVED` (T4 D-040, T7 D-046). Files: new `backend/tests/helpers/entorno_aislado.py` (controlled administrative procedure for B-010), new `backend/tests/test_entorno_aislado.py` (2 tests), and fixtures added to `backend/tests/conftest.py` (`entorno_aislado`, `control_session`, `tenant_a_session`, `tenant_b_session`). The environment raises an ephemeral PostgreSQL cluster with `initdb`/`pg_ctl` (trust auth on a private socket under `/tmp/opencode`, torn down at session end), migrates ONE template per chain exactly once (`dms_ctl_tpl` control chain at `0001`; `dms_t_tpl` tenant chain at `0031`), marks them `IS_TEMPLATE`, and clones them with `CREATE DATABASE … TEMPLATE` into `dms_ctl_test`, `dms_t_a_test` and `dms_t_b_test`; it seeds the same identifiers in both tenants (`secciones`/`equipos`/`catalogo_materiales` with identical names) and yields a control session plus two tenant sessions. B-010 addressed without permanent privileges: the real cluster is untouched (no `dms_*` databases created; `p2admin` still has no CREATEDB/CREATEROLE; no runtime role was granted anything), and `p2`/`p2_test` are absent from the isolated cluster. Verification: T6 suite PASS 2 in 5.16 s — `pg_database` shows the control database plus two distinct operational databases, the two templates, and no `p2`/`p2_test`; control has the eight control tables and no operational table while A/B each have their own operational tables and no control tables; revisions are `0001` (control) and `0031` (tenants); sessions report `dms_ctl_test`/`dms_t_a_test`/`dms_t_b_test`; overlapping identifiers resolve inside each tenant, and a row inserted only in A is invisible to B (AC-ISO-001.1). Regressions: `pytest tests/` PASS 803 in 350.94 s; `pytest sql_tests/` PASS 50 in 6.14 s; `mypy app/ tests/` FAIL only the same 8 pre-existing errors (128 files checked) — no new error. Checkbox was held at `[ ]` pending approval; **APPROVED / CLOSED** by owner 2026-11-05, checkbox `[x]` (D-048). The isolated environment, independent control/tenant databases, migration templates, tenant separation, fixtures and results are accepted; B-008 and B-010 remain documented with their current status. Approval of T6 does not by itself authorize a later task.

## Phase C. Tenant database

### - [x] T7 — Tenant revision 0031 and migration targeting
- **Requirements:** REQ-MIGR-010, REQ-MIGR-009, REQ-RBAC-007
- **Depends on:** T1
- **Responsible / reviewers:** @dba-guard (+ @coder)
- **Files / modules:** `backend/alembic/versions/0031_*.py`, `backend/alembic/env.py`, `backend/app/` (EXPECTED_TENANT_REVISION)
- **Hecho cuando:** Revision 0031 adds nullable `equipos_integrantes.account_id uuid` and an index, drops nothing, and its downgrade restores the previous schema; `env.py` accepts `-x tenant_url=` and falls back to `DATABASE_URL`; the expected revision constant equals 0031; a fresh database at head has the same operational schema as `p2` at head plus 0031.
- **Mandatory tests:** migration test (up/down, existing pattern `test_migracion_00NN.py`); schema-equivalence test (AC-MIGR-010.1); static scan: no DROP/TRUNCATE/trigger disable (AC-MIGR-009.1); `sql_tests` unchanged
- **Evidence:** 2026-11-05: owner acknowledged the T6 block and authorized T7 only (D-044); dependency T1 `APPROVED`. Files: `backend/alembic/versions/0031_equipos_account_id.py` (new), `backend/alembic/env.py` (`-x tenant_url=` with fallback to `DATABASE_URL`), `backend/app/revision.py` (new, `EXPECTED_TENANT_REVISION = "0031"`), `backend/tests/test_migracion_0031.py` (new, 7 tests); head-bump maintenance in `backend/tests/test_migracion_0028.py` (current-head assertion 0030→0031) and `backend/tests/test_migracion_control.py` (`_TENANT_HEAD = "0031"`). Revision 0031 is additive: `equipos_integrantes.account_id uuid NULL` plus non-unique index `ix_equipos_integrantes_account_id`; the legacy `usuario` column stays; nothing dropped; the downgrade removes only the column and its index and restores the exact 0030 schema (REQ-MIGR-009/010, REQ-RBAC-007). Verification: T7 suite PASS 7 in 23.68 s on `p2_test` (upgrade/downgrade with row preservation, ledger triggers still enabled, round trip, static scan with no DROP TABLE/TRUNCATE/DISABLE TRIGGER (AC-MIGR-009.1), schema-equivalence head vs 0030+0031 across tables/columns/constraints/indexes/triggers/functions/views (AC-MIGR-010.1), `-x tenant_url=` targeting an isolated temporary cluster with fallback to `DATABASE_URL`, and `EXPECTED_TENANT_REVISION == 0031`); real `p2` untouched (still at revision `0030`, no `account_id` column). Regressions: `pytest tests/` PASS 801 in 345.10 s; `pytest sql_tests/` PASS 50 in 5.59 s (unchanged); `mypy app/ tests/` FAIL only the same 8 pre-existing errors (126 files checked) — no new error. Checkbox was held at `[ ]` pending approval; **APPROVED / CLOSED** by owner 2026-11-05, checkbox `[x]` (D-046). The additive migration, data/trigger preservation, reversibility and results are accepted; B-008 remains documented and does not block. Approval of T7 does not by itself authorize a later task; the owner separately authorized T6 only.

### - [x] T8 — Tenant runtime role and grant routine
- **Requirements:** REQ-PROV-005, REQ-RBAC-003, REQ-PROV-009
- **Depends on:** T7
- **Responsible / reviewers:** @dba-guard
- **Files / modules:** `backend/app/provisioning/grants.py` (+ SQL), tests
- **Hecho cuando:** One grant routine, applied identically to `p2` and new tenants, creates/updates the runtime role (no CREATEDB/CREATEROLE/SUPERUSER, CONNECT only to its database, DML + EXECUTE, INSERT/SELECT only on `auditoria_eventos`, `actas_reportes`, `actividades_reportes`) and default privileges for future tables; the runtime role cannot alter or disable ledger triggers, create a database or role, or connect to another tenant or the control database.
- **Mandatory tests:** privilege tests with PostgreSQL denials (AC-PROV-005.1/.2, AC-PROV-009.1); ledger rows cannot be updated or deleted by the runtime role (AC-RBAC-003.1)
- **Evidence:** 2026-11-05: owner explicitly authorized T8 only; dependency T7 `APPROVED` (D-046). State `AUTHORIZED` → `IN_PROGRESS` → `AWAITING_OWNER_APPROVAL`; checkbox held at `[ ]` (D-049). Files: new `backend/app/provisioning/__init__.py`, new `backend/app/provisioning/grants.py`, new `backend/tests/test_grants_runtime.py` (7 tests). `apply_tenant_runtime_grants` is the single idempotent routine: it creates or updates the runtime role with `LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS`, refuses a role that owns databases, relations, functions or user schemas, revokes privileges inherited from PUBLIC and peer `dms_*_rt` roles, and grants CONNECT only on its own database. On the target database it grants USAGE on `public`, SELECT/INSERT/UPDATE/DELETE on tables, USAGE/SELECT on sequences and EXECUTE on functions; on `auditoria_eventos`, `actas_reportes` and `actividades_reportes` it leaves only SELECT/INSERT and does not touch the append-only triggers. It also sets default privileges for future tables/sequences/functions and, when `control_database`/`control_runtime_role` are supplied, revokes PUBLIC CONNECT/TEMP on the control database and grants CONNECT only to the control owner and control runtime role, denying every tenant `dms_*_rt`. Verification on the isolated T6 cluster (T8 assertions; the standard pytest bootstrap still migrated/truncated `p2_test` as for every test, while real `p2` was not modified): T8 suite PASS 7 in 6.05 s — role attributes, p2-named (`dms_p2_rt`) and new-tenant (`dms_t_b_rt`) identical matrices, own-database-only connections with cross-tenant/control attempts denied (AC-PROV-005.1), ledger SELECT/INSERT only plus UPDATE/DELETE/TRUNCATE/DISABLE/DROP TRIGGER and `session_replication_role` denied (AC-PROV-005.2, AC-RBAC-003.1), trigger still rejects owner UPDATE, `CREATE DATABASE`/`CREATE ROLE`/`CREATE SCHEMA`/`CREATE TABLE`/`ALTER TABLE` denied (AC-PROV-009.1), future-object default privileges work, and the second run reports `role_created=False` with one role. Regressions: `pytest tests/` PASS 810 in 372.11 s; `pytest sql_tests/` PASS 50 in 5.98 s; `mypy app/ tests/` FAIL only the same 8 pre-existing errors in 2 files (131 checked vs 128 in T6), while `mypy app/provisioning tests/test_grants_runtime.py` PASS (3 files). Real cluster check: `p2` remains at revision 0030 and no T8 role exists in the real cluster; T8 did not create roles, databases or ACL changes outside the ephemeral cluster. B-008 remains unchanged; B-010 remains open for the owner/operator-gated real-cluster application (`p2` role creation and cutover at T24/T26), which must also confirm that revoking PUBLIC CONNECT/TEMP on `p2`/control breaks no other role. Checkbox was held at `[ ]` pending explicit owner approval; **APPROVED / CLOSED** by owner 2026-11-05, checkbox `[x]` (D-050). Approval of T8 does not by itself authorize a later task; the owner separately authorized T9 only.

## Phase D. Auth primitives and provisioning

### - [x] T9 — Authentication primitives
- **Requirements:** REQ-AUTHN-002, REQ-AUTHN-003, REQ-AUTHN-004, REQ-AUTHN-006, REQ-AUTHN-012
- **Depends on:** T2, T3, T5
- **Responsible / reviewers:** @coder (+ @sec-ops)
- **Files / modules:** `backend/app/auth/` (passwords, sessions, csrf, throttle)
- **Hecho cuando:** Functions exist to hash/verify (Argon2id, rehash), create a session (rotates any prior identifier, stores only hashes), validate it (idle and absolute limits for normal and persistent, revoked, account inactive), revoke it, issue/verify CSRF, and decide throttling from `security_audit`; failures are generic and audited.
- **Mandatory tests:** unit/integration for lifetimes (AC-AUTHN-004.1/.3/.4, AC-AUTHN-005.1/.2), logout and deactivation effect on the next request (AC-AUTHN-006.1, AC-AUTHN-007.1), CSRF (AC-AUTHN-012.1), indistinguishable failures and lock (AC-AUTHN-003.1/.2), no clear-text password (AC-AUTHN-002.1)
- **Evidence:** 2026-11-05: owner approved T8 and explicitly authorized T9 only (D-050); dependencies T2 `APPROVED` (D-035), T3 `APPROVED` (D-038) and T5 `APPROVED` (D-042). State `AUTHORIZED` → `IN_PROGRESS` → `AWAITING_OWNER_APPROVAL`; checkbox held at `[ ]` (D-051); T10+ not authorized. Files: new `backend/app/auth/` (`__init__.py`, `authentication.py`, `csrf.py`, `errors.py`, `passwords.py`, `sessions.py`, `throttle.py`, `tokens.py`) and new `backend/tests/test_auth_primitives.py` (11 tests). Delivered: Argon2id hash/verify/rehash with the 12–128 policy, dummy-hash timing equalization and no clear-text persistence; opaque 32-byte session tokens with only SHA-256 hashes stored; session creation with prior-token rotation; server-side idle/absolute validation (normal 30 min/8 h, persistent 12 h/7 d), revocation and inactive-account rejection; single and account-wide revocation; per-session CSRF issue/verify/rotation with stored hash and Origin allowlist; `authenticate_login` that throttles from `security_audit` (5 failed logins/15 min per account, 20/15 min per source, 15 min lockout), audits success/denied/locked outcomes, returns one generic failure for unknown user, wrong password, inactive account or missing credential, and rehashes transparently; cookie helper with `HttpOnly`, `SameSite=Strict`, path `/`, `Secure` supplied by the HTTPS decision and persistent max-age. The caller contract is recorded: the login caller must commit the audit write even when `AuthenticationError`/`AuthenticationThrottledError` propagates; T16 owns HTTP status mapping, cookie emission, `X-CSRF-Token`/Origin enforcement and principal loading. Verification: T9 suite PASS 11 in 7.30 s — AC-AUTHN-002.1 (hash and DB/audit/log scans), AC-AUTHN-003.1/013.1 (indistinguishable failures and account/source lock), AC-AUTHN-004.1/.3/.4 (rotation, lifetimes, cookie attributes and hash-only storage), AC-AUTHN-005.1/.2 (persistent limits), AC-AUTHN-006.1 (logout replay), AC-AUTHN-007.1 (inactive account and revocation), AC-AUTHN-012.1 (CSRF and Origin). Regressions: `pytest tests/` PASS 821 in 345.45 s; `pytest sql_tests/` PASS 50 in 5.39 s; `mypy app/ tests/` FAIL only the same 8 pre-existing errors in 2 files (140 checked vs 131 in T8), while `mypy app/auth tests/test_auth_primitives.py` PASS (9 files). The control schema and all T9 assertions used an ephemeral PostgreSQL cluster; real `p2` was not modified and the standard pytest bootstrap touched only `p2_test`. B-008 remains unchanged; B-003/B-009/B-010 remain documented with their current status. Checkbox was held at `[ ]` pending explicit owner approval; **APPROVED / CLOSED** by owner 2026-11-05, checkbox `[x]` (D-052). Approval of T9 does not by itself authorize a later task; the owner separately authorized T10 only.

### - [x] T10 — TOTP primitives
- **Requirements:** REQ-AUTHN-009, REQ-AUTHN-014
- **Depends on:** T3, T5
- **Responsible / reviewers:** @coder (+ @sec-ops)
- **Files / modules:** `backend/app/auth/totp.py`
- **Hecho cuando:** Enrollment generates an encrypted secret (Fernet/MultiFernet key list); verification uses a 30 s step with `valid_window=1`, rejects a step already used, counts failures per challenge (closed at 5) and opens a 5-minute elevation; the secret is never returned after enrollment.
- **Mandatory tests:** tests: elevation required/granted/expired (AC-AUTHN-009.1/.2), replay rejected (AC-AUTHN-009.3), 5 failures close the challenge (AC-AUTHN-009.4), secret never exposed (AC-AUTHN-014.1)
- **Evidence:** 2026-11-05: owner approved T9 and explicitly authorized T10 only (D-052); dependencies T3 `APPROVED` (D-038) and T5 `APPROVED` (D-042). State `AUTHORIZED` → `IN_PROGRESS` → `AWAITING_OWNER_APPROVAL`; checkbox held at `[ ]` (D-053); T11+ not authorized. Files: new `backend/app/auth/totp.py`, new `backend/tests/test_totp_primitives.py` (6 tests), and additive MFA error classes/exports in `backend/app/auth/errors.py` and `backend/app/auth/__init__.py`. Delivered an entirely offline TOTP flow: `enroll_totp` generates a local `pyotp` secret, encrypts it with `MultiFernet` over the configured key list, stores only the encrypted value, resets `totp_last_step`, audits `mfa/success` with no secret and returns the secret/provisioning URI exactly once; `verify_totp` validates the session, throttles from `security_audit` (3 closed challenges in 15 min block elevation for 15 min), uses 30-second steps with ±1 tolerance, atomically advances `accounts.totp_last_step` to reject replay, increments the per-session failure counter, closes the challenge at 5 failures, opens a 5-minute elevation and resets failures on success; `require_elevation`/`elevation_is_valid` expose the T16 authorization check. MFA failures are generic and audited (`denied`, `closed`, `locked`) without code or secret. Verification on the ephemeral control cluster: T10 suite PASS 6 in 3.48 s — AC-AUTHN-009.1/.2 (elevation required, granted and expired), AC-AUTHN-009.3 (cross-session replay rejected), AC-AUTHN-009.4 (5 failures close the challenge and further attempts stay closed), AC-AUTHN-014.1 (encrypted-at-rest secret, no secret in audit/logs, no secret returned after enrollment), plus the 3-closed-challenge block and unenrolled-account rejection. Regressions: `pytest tests/` PASS 827 in 361.82 s; `pytest sql_tests/` PASS 50 in 5.86 s; `mypy app/ tests/` FAIL only the same 8 pre-existing errors in 2 files (142 checked vs 140 in T9), while `mypy app/auth tests/test_totp_primitives.py` PASS (10 files). No external identity provider, cloud service, Internet or remote API is used; the flow remains compatible with a future HTTPS deployment without implementing it. Environment restriction: in development T3 may generate an ephemeral MFA key when `P2_MFA_ENCRYPTION_KEY` is absent, so TOTP secrets enrolled in that mode are intentionally not durable across process restarts; a stable development key is required for persistent localhost TOTP, and production still refuses to start without the key. Real `p2` remains at revision 0030 and was not modified; the standard pytest bootstrap touched only `p2_test`. B-003/B-008/B-009/B-010 remain documented with their current status. The login/MFA caller must commit audit writes even when MFA errors propagate; T16 owns the HTTP `/auth/totp/verify` contract and T12 owns CLI activation/recovery. Checkbox was held at `[ ]`; **APPROVED / CLOSED** by owner 2026-11-05, checkbox `[x]` (D-054). The owner confirmed offline-first/localhost deployment and required a persistent, securely managed `P2_MFA_ENCRYPTION_KEY` before durable MFA enrollments; development ephemeral keys are not suitable for persistent installations. B-003/B-008/B-009/B-010 remain unchanged; T11+ not authorized.

### - [ ] T11 — Provisioning service core
- **Requirements:** REQ-PROV-004, REQ-PROV-006, REQ-PROV-012, REQ-TENANT-002
- **Depends on:** T6, T8, T5
- **Responsible / reviewers:** @coder (+ @dba-guard)
- **Files / modules:** `backend/app/provisioning/service.py`
- **Hecho cuando:** The service creates database and roles for a slug, applies the tenant chain with the owner role, applies grants, verifies technical metadata with a role that cannot read operational tables, registers the pending first OA (inactive, no credential) and moves the tenant to PENDING_ADMIN_ACTIVATION; a failure at any step leaves FAILED with the failed step recorded and the database retained; a retry converges without duplicates; nothing is dropped automatically; every step is audited.
- **Mandatory tests:** integration with fault injection at each step (AC-PROV-004.1/.2, AC-PROV-006.1/.2), metadata-only verification denied on operational tables (AC-PROV-012.1/.2), one database per tenant (AC-TENANT-002.1)
- **Evidence:** _not yet produced_

### - [ ] T12 — Local CLI: bootstrap, activation and recovery
- **Requirements:** REQ-AUTHN-011, REQ-AUTHN-014, REQ-PROV-011, REQ-AUTHN-009
- **Depends on:** T9, T10, T11
- **Responsible / reviewers:** @coder (+ @sec-ops)
- **Files / modules:** `backend/app/provisioning/cli.py` (`__main__`)
- **Hecho cuando:** `init-control`, `create-platform-admin` (refuses if one exists), `activate-org-admin` (hidden prompt, TOTP shown once and confirmed, tenant becomes ACTIVE, refuses to overwrite), `recover-admin` (revokes sessions, invalidates password and TOTP, forces re-enrollment) work; each audits the OS user and target and never logs a secret; none is reachable from the web process; no demo account or default credential exists.
- **Mandatory tests:** tests driving the CLI functions: AC-PROV-011.1/.3/.4, AC-AUTHN-014.2, AC-AUTHN-011.1/.2; log/audit scans without secrets
- **Evidence:** _not yet produced_

### - [ ] T13 — Migration runner, manifest and backup scripts
- **Requirements:** REQ-MIGR-003, REQ-MIGR-004, REQ-MIGR-008, REQ-MIGR-009
- **Depends on:** T4, T7, T11
- **Responsible / reviewers:** @dba-guard (+ @coder)
- **Files / modules:** `backend/app/provisioning/migrate.py`, `backend/scripts/backup.sh`, `backend/scripts/restore_drill.sh`
- **Hecho cuando:** `migrate [--tenant|--all] [--dry-run]` applies control first, tenants one by one, writes one `migration_manifest` row per database and never changes another database's record on failure; the dry run changes nothing; `pg_dump -Fc` per database and a restore into an isolated database work and the restored data equals the dump point; operational dumps contain no credential.
- **Mandatory tests:** A succeeds / B fails (AC-MIGR-003.1), dry run (AC-MIGR-003.*), unexpected revision blocks only that tenant (AC-MIGR-004.2), single-tenant and control restore drills (AC-MIGR-008.1/.2/.3)
- **Evidence:** _not yet produced_

## Phase E. Tenancy, authorization and API

### - [ ] T14 — Tenant resolver, engine cache and tenant session
- **Requirements:** REQ-ROUTE-001, REQ-ROUTE-002, REQ-ROUTE-003, REQ-ROUTE-009, REQ-TENANT-004
- **Depends on:** T5, T6, T7
- **Responsible / reviewers:** @coder (+ @sec-ops, @dba-guard)
- **Files / modules:** `backend/app/tenancy/`, `backend/app/db.py`
- **Hecho cuando:** The tenant database comes only from the principal's organization; engines are cached per registry entry and disposed on credential/state/location change; per-tenant and global limits come from settings; missing mapping, unreachable database, control outage, non-ACTIVE state or unexpected revision yield a safe 403/503 and never another database; reports and other execution paths use the same resolver; a static test shows no `app/` module outside `db.py` uses `SessionLocal`/`engine`.
- **Mandatory tests:** fail-closed matrix (AC-ROUTE-002.1, AC-ISO fail-closed cases), concurrent and pooled reuse (AC-ROUTE-003.1/.2), state change releases engines (AC-ROUTE-007.1), limits hold (AC-ROUTE-010.1), cross-tenant movement rejected (AC-TENANT-004.1), report link of another tenant denied (AC-ROUTE-009.1)
- **Evidence:** _not yet produced_

### - [ ] T15 — Permission data module
- **Requirements:** REQ-RBAC-001, REQ-RBAC-002, REQ-RBAC-006, REQ-RBAC-010
- **Depends on:** T4
- **Responsible / reviewers:** @coder (+ @sec-ops)
- **Files / modules:** `backend/app/auth/permissions.py`
- **Hecho cuando:** Permission codes, role defaults, SZ/TC initial sets (the 14 values of Q5 plus catalog «Ver»), ceilings and `ROUTE_PERMISSIONS` for every registered route exist as data; a test parses Annex A-v4 of `spec.md` and fails if the data and the approved matrix differ; a test lists the real route inventory and fails on any route absent from the table or the public set.
- **Mandatory tests:** matrix-vs-Annex test; route-inventory test (AC-RBAC-006.1); seeded defaults equal the register (AC-P09-A part)
- **Evidence:** _not yet produced_

### - [ ] T16 — Principal, authorization and `/auth` endpoints; retire `X-Actor`
- **Requirements:** REQ-AUTHN-001, REQ-AUTHN-003, REQ-AUTHN-004, REQ-AUTHN-006, REQ-AUTHN-008, REQ-AUTHN-012, REQ-RBAC-006, REQ-RBAC-011, REQ-ROUTE-001
- **Depends on:** T9, T10, T14, T15
- **Responsible / reviewers:** @coder (+ @sec-ops)
- **Files / modules:** `backend/app/security.py`, `backend/app/auth/`, `backend/app/main.py`
- **Hecho cuando:** `get_principal`, `authorize` (router-level dependency for the 14 routers; default deny; MFA flag), the new `get_current_actor`/`get_session` and `/auth/login|logout|me|totp/verify` and `/health` exist; `ActorHeader` is gone and `X-Actor` has no effect on identity or audit; docs/openapi only in development; CORS allows `X-CSRF-Token` and not `X-Actor`; the existing handlers are unchanged apart from imports.
- **Mandatory tests:** AC-AUTHN-001.1/.2, AC-AUTHN-008.1/.2, AC-RBAC-006.1/.2, session and CSRF flows over HTTP, spoofed header ignored, unauthenticated request rejected on every route
- **Evidence:** _not yet produced_

### - [ ] T17 — Unit assignment and transfers in the existing handlers
- **Requirements:** REQ-RBAC-004, REQ-RBAC-007, REQ-ISO-006
- **Depends on:** T16, T7
- **Responsible / reviewers:** @coder (+ @dba-guard)
- **Files / modules:** `backend/app/security.py`, `backend/app/services/movimientos.py`, `backend/app/api/v1/{movimientos,equipos,reportes*}.py`
- **Hecho cuando:** `assert_equipo_access` and `equipos_visibles` read `equipos_integrantes.account_id`; `assert_scope` no longer uses section scopes (transfers need `transferencias.operar` and an assigned Unit end); SZ movement list/get is filtered to assigned Units; stock still changes only through the PostgreSQL functions; existing contracts and error semantics are preserved.
- **Mandatory tests:** AC-RBAC-004.1/.2/.3, AC-P09-B, existing transfer/stock/concurrency suites unchanged in meaning
- **Evidence:** _not yet produced_

### - [ ] T18 — Users and permissions API
- **Requirements:** REQ-RBAC-007, REQ-RBAC-008, REQ-RBAC-005, REQ-TENANT-008, REQ-TENANT-005, REQ-RBAC-003, REQ-RBAC-009
- **Depends on:** T16, T17
- **Responsible / reviewers:** @coder (+ @sec-ops)
- **Files / modules:** `backend/app/api/v1/usuarios.py`, `permisos.py`, `backend/app/auth/`
- **Hecho cuando:** `/usuarios` and `/permisos` enforce E1–E9 (no self-change, grant only within ceilings and own holdings, last OA protected, no platform identity or second membership), require a TOTP elevation, audit before/after values, create the Unit assignment in the tenant database with the account id, and apply the change on the account's next request.
- **Mandatory tests:** AC-RBAC-007.1, AC-RBAC-008.1, AC-RBAC-005.1, AC-TENANT-005.2, AC-TENANT-008.1, AC-P09-D, AC-P09-E
- **Evidence:** _not yet produced_

### - [ ] T19 — Platform and organization audit API, request runner
- **Requirements:** REQ-PROV-001, REQ-PROV-010, REQ-RBAC-012, REQ-RBAC-009
- **Depends on:** T11, T16
- **Responsible / reviewers:** @coder (+ @sec-ops)
- **Files / modules:** `backend/app/api/v1/plataforma.py`, `organizacion.py`, `backend/app/provisioning/runner.py`
- **Hecho cuando:** PA can list/create organizations (inserting a provisioning request, MFA), read state/result and the central audit; OA reads its own organization's security events only; the runner executes requests through the same service as the CLI; PA has no route to any operational data and no session in a tenant.
- **Mandatory tests:** AC-PROV-001.1, AC-PROV-010.1, AC-RBAC-009.2/.3, AC-RBAC-012.1, AC-P09-C
- **Evidence:** _not yet produced_

## Phase F. Backend tests and p2 rehearsal

### - [ ] T20 — Migrate the existing test fixtures to authenticated sessions
- **Requirements:** REQ-ISO-006, REQ-AUTHN-008
- **Depends on:** T16, T17, T6
- **Responsible / reviewers:** @tester
- **Files / modules:** `backend/tests/conftest.py` and the test files that send `X-Actor` (`test_actor_header.py`, `test_referencia.py`, `test_reportes_unidad.py`, `test_reportes_actividades.py`, `test_cors.py`, `test_valor_unitario.py`, `test_seguridad.py`, `test_equipos.py`, `test_auditoria.py`)
- **Hecho cuando:** Fixtures create accounts in the control test database and log in; each fixture actor keeps its original meaning (admin → OA; regular → SZ/TC with the needed grants; no-scope → no grants); a **list of every assertion that must change** is produced and submitted to the owner before those changes are made; no test is deleted or weakened.
- **Mandatory tests:** full existing `pytest tests/` and `pytest sql_tests/` green with the owner-approved changes only
- **Gate:** Any change to an existing assertion needs owner approval.
- **Evidence:** _not yet produced_

### - [ ] T21 — Matrix-driven authorization suite
- **Requirements:** REQ-RBAC-001, REQ-RBAC-002, REQ-RBAC-003, REQ-RBAC-004, REQ-RBAC-005, REQ-RBAC-006, REQ-RBAC-008, REQ-RBAC-012, REQ-ISO-007
- **Depends on:** T15, T16, T17, T18, T19, T6
- **Responsible / reviewers:** @tester
- **Files / modules:** `backend/tests/test_rbac_matriz.py` and siblings
- **Hecho cuando:** One parameterized test over the real route inventory covers `AC-P09-A`; further tests cover `AC-P09-B` (transfers), `C` (platform without operational access), `D` (anti-escalation), `E` (ledger protection) and `F` (CLI activation/recovery); outcomes equal Annex A-v4 for every cell.
- **Mandatory tests:** the suite itself; marked `critical`
- **Evidence:** _not yet produced_

### - [ ] T22 — Cross-tenant isolation suite
- **Requirements:** REQ-ISO-002, REQ-TENANT-004, REQ-TENANT-005, REQ-ROUTE-001, REQ-ROUTE-002, REQ-ROUTE-003, REQ-RBAC-005
- **Depends on:** T14, T16, T6
- **Responsible / reviewers:** @tester
- **Files / modules:** `backend/tests/test_aislamiento_tenants.py`
- **Hecho cuando:** With tenants A/B holding overlapping identifiers, A reads/modifies only A; forged header/path/query/body selectors, deactivated identity and forged Unit scope never reach B; concurrent and sequential pooled requests leak nothing; control outage, missing mapping, non-ACTIVE tenant and expired session fail closed without a default tenant.
- **Mandatory tests:** AC-ISO-002.1 and the sub-cases, AC-TENANT-005.1, AC-ROUTE-001.1, AC-ROUTE-003.*, AC-ROUTE-004-equivalents in AC-ROUTE-002.*
- **Evidence:** _not yet produced_

### - [ ] T23 — Provisioning and migration suites
- **Requirements:** REQ-PROV-004, REQ-PROV-005, REQ-PROV-006, REQ-PROV-009, REQ-PROV-010, REQ-PROV-011, REQ-PROV-012, REQ-MIGR-003, REQ-MIGR-004, REQ-MIGR-010
- **Depends on:** T11, T12, T13, T19
- **Responsible / reviewers:** @tester (+ @dba-guard)
- **Files / modules:** `backend/tests/test_aprovisionamiento.py`, `test_migraciones_tenants.py`
- **Hecho cuando:** End-to-end provisioning of tenant B in the test cluster, idempotent re-run, failure and retry, CLI activation making it ACTIVE, role-privilege denials, metadata-only verification, A-succeeds/B-fails manifest and unexpected-revision blocking all pass.
- **Mandatory tests:** AC-PROV-004.*, 005.*, 006.*, 009.1, 010.1, 011.*, 012.*, AC-MIGR-003.1, 004.*, 010.1
- **Evidence:** _not yet produced_

### - [ ] T24 — Rehearse the `p2` cutover on a restored copy
- **Requirements:** REQ-TENANT-006, REQ-TENANT-007, REQ-MIGR-006, REQ-MIGR-007, REQ-MIGR-009
- **Depends on:** T7, T8, T11, T12, T13
- **Responsible / reviewers:** @dba-guard (+ @tester)
- **Files / modules:** `backend/scripts/baseline_p2.py`, `backend/app/provisioning/adopt.py`
- **Hecho cuando:** A baseline script records per-table row counts and checksums (stock balances, movements, folios, ordered hash of `auditoria_eventos`); on a restored copy, the sequence of plan §3.8 (migration 0031, runtime role and grants, adopt, legacy actor map from an owner-supplied list, CLI activation) runs, the baseline matches except the documented additive changes, ledger rows are byte-identical, an unmappable record halts the step, and the rollback by restore is proven.
- **Mandatory tests:** AC-TENANT-006.1, AC-TENANT-007.1, AC-MIGR-006.1/.2, AC-MIGR-007.1/.2, AC-MIGR-009.1
- **Gate:** Needs the owner-supplied actor→login→role list (data input).
- **Evidence:** _not yet produced_

## Phase G. Contract freeze and p2 cutover

### - [ ] T25 — API contract freeze
- **Requirements:** REQ-RBAC-011, REQ-RBAC-006
- **Depends on:** T20, T21, T22, T23, T24
- **Responsible / reviewers:** @arq-reviewer + @sec-ops + @dba-guard (+ @qa-agent registers approval)
- **Files / modules:** OpenAPI snapshot script; snapshot file under `openspec/changes/2026-11-s01-identidad-tenant-rbac/`
- **Hecho cuando:** The OpenAPI export is diffed against the pre-S01 snapshot; every difference is an addition from plan §4 or the removal of the `X-Actor` parameter; backend suites are green; reviewers' findings are recorded; the contract is declared frozen. Any later change reopens this task.
- **Mandatory tests:** contract diff (AC-RBAC-011.1)
- **Gate:** No frontend task starts before this task is done.
- **Evidence:** _not yet produced_

### - [ ] T26 — Execute the `p2` cutover on the real database
- **Requirements:** REQ-TENANT-006, REQ-MIGR-006, REQ-MIGR-007, REQ-MIGR-009
- **Depends on:** T24, T25
- **Responsible / reviewers:** @dba-guard (+ orchestrator)
- **Files / modules:** operational procedure; evidence in `docs/seasontasks.md`
- **Hecho cuando:** After a fresh `pg_dump` of `p2`, the rehearsed sequence is executed on `p2`; the baseline comparison equals the rehearsal; the first OA is activated by CLI; the dump is kept for rollback.
- **Mandatory tests:** baseline comparison script
- **Gate:** OWNER GO required immediately before execution; touches the live development database.
- **Evidence:** _not yet produced_

## Phase H. Frontend (after the freeze)

### - [ ] T27 — Session layer, login screen and client state
- **Requirements:** REQ-UI-001, REQ-UI-003, REQ-UI-007, REQ-AUTHN-004
- **Depends on:** T25
- **Responsible / reviewers:** @state-agent + @ui-agent (+ @ux-agent once)
- **Files / modules:** `frontend/src/services/api.ts`, new `AuthProvider`, `LoginPage`, `App.tsx`
- **Hecho cuando:** `api.ts` sends cookies and the in-memory CSRF token and no `X-Actor`; unauthenticated users see the login screen (no organization selector, no demo cards, show/hide password, «Mantener sesión iniciada»); on logout, expiry or 401 the React Query cache is cleared; no credential, token, role or routing data is stored in browser storage.
- **Mandatory tests:** vitest: login/failure/expiry/logout; storage scan (AC-UI-001.1, AC-UI-003.1, AC-UI-006-equivalent in AC-UI-007.1)
- **Evidence:** _not yet produced_

### - [ ] T28 — Header context and navigation
- **Requirements:** REQ-UI-002, REQ-UI-004
- **Depends on:** T27
- **Responsible / reviewers:** @ui-agent
- **Files / modules:** `Header.tsx`, `Sidebar.tsx`, `MainLayout.tsx`, `NavigationContext`
- **Hecho cuando:** The header shows the read-only organization indicator and the user/role from `/auth/me`; «Configuración → Usuarios / Permisos» appears for OA and the platform panel entry for PA; catalog management is not moved; controls a role cannot use are hidden and the API still denies them.
- **Mandatory tests:** vitest for entries per role; API-denial tests already in T21 (AC-UI-002.1, AC-UI-004.1)
- **Evidence:** _not yet produced_

### - [ ] T29 — Usuarios and Permisos screens
- **Requirements:** REQ-UI-004, REQ-UI-007
- **Depends on:** T28
- **Responsible / reviewers:** @ui-agent + @form-agent
- **Files / modules:** `frontend/src/pages/`, `components/`, `hooks/`, `services/` (new files)
- **Hecho cuando:** OA can list/create/edit/activate-deactivate users, assign role and Units, view and edit SZ/TC permissions within ceilings, with TOTP elevation prompts and specific accessible error messages for denial and missing MFA.
- **Mandatory tests:** vitest component tests incl. failure states (AC-UI-007.1)
- **Evidence:** _not yet produced_

### - [ ] T30 — Minimal Platform Administration panel
- **Requirements:** REQ-UI-008
- **Depends on:** T28, T19
- **Responsible / reviewers:** @ui-agent
- **Files / modules:** `frontend/src/pages/`, `components/`, `hooks/`, `services/` (new files)
- **Hecho cuando:** PA can list/create organizations, see provisioning state/result and central audit; no control exposes tenant data, activation, recovery or credentials.
- **Mandatory tests:** vitest (AC-UI-008.1/.2)
- **Evidence:** _not yet produced_

### - [ ] T31 — Frontend regression and quality gates
- **Requirements:** REQ-UI-007, REQ-ISO-006
- **Depends on:** T27, T28, T29, T30
- **Responsible / reviewers:** @tester
- **Files / modules:** existing `frontend/src/**/__tests__/`
- **Hecho cuando:** The existing vitest suite passes with only owner-approved changes (api mock/auth wrapper), type check and build are clean, and the storage/bundle scan finds no security state.
- **Mandatory tests:** `pnpm vitest run`, `pnpm build` (type check)
- **Evidence:** _not yet produced_

## Phase I. Closure

### - [ ] T32 — Full regression, validation and evidence package
- **Requirements:** REQ-ISO-008, REQ-ISO-006, REQ-ISO-007
- **Depends on:** T21, T22, T23, T26, T31
- **Responsible / reviewers:** @tester (+ orchestrator)
- **Files / modules:** evidence section in `docs/seasontasks.md` (no extra document)
- **Hecho cuando:** All suites are run with exact commands and outputs; `openspec validate` is run if the CLI was authorized, otherwise recorded `NOT_RUN`; the REQ→task→test table below is completed with real test identifiers; failed and not-run cases are listed.
- **Mandatory tests:** the four suites + validation commands
- **Evidence:** _not yet produced_

### - [ ] T33 — Audit, QA and request for owner acceptance
- **Requirements:** REQ-ISO-008
- **Depends on:** T32
- **Responsible / reviewers:** @auditor + @qa-agent (once)
- **Files / modules:** report in `docs/seasontasks.md`
- **Hecho cuando:** Drift report (code vs spec vs tests, dead code), rollback notes and the evidence package are submitted; S01 is reported `AWAITING_OWNER_APPROVAL`; nothing is archived or marked complete without the owner's express acceptance.
- **Mandatory tests:** review of the evidence package
- **Gate:** Checkpoint C: explicit owner approval.
- **Evidence:** _not yet produced_

## Requirement → task traceability (the 59 active requirements)

Test identifiers do not exist yet; the planned scenarios are in each task. T32 replaces this column's "planned" with real test names.

| Requirement | Tasks |
|---|---|
| REQ-TENANT-002 | T4, T11 |
| REQ-TENANT-004 | T14, T22 |
| REQ-TENANT-005 | T4, T18, T22 |
| REQ-TENANT-006 | T24, T26 |
| REQ-TENANT-007 | T24 |
| REQ-TENANT-008 | T4, T18 |
| REQ-AUTHN-001 | T16 |
| REQ-AUTHN-002 | T2, T9 |
| REQ-AUTHN-003 | T9, T16 |
| REQ-AUTHN-004 | T3, T9, T16, T27 |
| REQ-AUTHN-006 | T9, T16 |
| REQ-AUTHN-008 | T16, T20 |
| REQ-AUTHN-009 | T3, T10, T12 |
| REQ-AUTHN-010 | T3 |
| REQ-AUTHN-011 | T12 |
| REQ-AUTHN-012 | T9, T16 |
| REQ-AUTHN-014 | T10, T12 |
| REQ-RBAC-001 | T15, T21 |
| REQ-RBAC-002 | T15, T21 |
| REQ-RBAC-003 | T8, T18, T21 |
| REQ-RBAC-004 | T17, T21 |
| REQ-RBAC-005 | T18, T21, T22 |
| REQ-RBAC-006 | T15, T16, T21, T25 |
| REQ-RBAC-007 | T7, T17, T18 |
| REQ-RBAC-008 | T18, T21 |
| REQ-RBAC-009 | T4, T5, T18, T19 |
| REQ-RBAC-010 | T15 |
| REQ-RBAC-011 | T16, T25 |
| REQ-RBAC-012 | T19, T21 |
| REQ-ROUTE-001 | T14, T16, T22 |
| REQ-ROUTE-002 | T14, T22 |
| REQ-ROUTE-003 | T14, T22 |
| REQ-ROUTE-009 | T14 |
| REQ-PROV-001 | T19 |
| REQ-PROV-004 | T11, T23 |
| REQ-PROV-005 | T8, T23 |
| REQ-PROV-006 | T11, T23 |
| REQ-PROV-009 | T8, T23 |
| REQ-PROV-010 | T19, T23 |
| REQ-PROV-011 | T12, T23 |
| REQ-PROV-012 | T11, T23 |
| REQ-MIGR-003 | T13, T23 |
| REQ-MIGR-004 | T4, T13, T23 |
| REQ-MIGR-006 | T24, T26 |
| REQ-MIGR-007 | T24, T26 |
| REQ-MIGR-008 | T13 |
| REQ-MIGR-009 | T7, T13, T24, T26 |
| REQ-MIGR-010 | T7, T23 |
| REQ-ISO-001 | T6 |
| REQ-ISO-002 | T22 |
| REQ-ISO-006 | T1, T17, T20, T31, T32 |
| REQ-ISO-007 | T21, T32 |
| REQ-ISO-008 | T32, T33 |
| REQ-UI-001 | T27 |
| REQ-UI-002 | T28 |
| REQ-UI-003 | T27 |
| REQ-UI-004 | T28, T29 |
| REQ-UI-007 | T27, T29, T31 |
| REQ-UI-008 | T30 |

## Matrix scenarios → tasks

| Scenario | Task |
|---|---|
| AC-P09-A (matrix-driven, route inventory) | T15, T21 |
| AC-P09-B (SZ/TC transfers) | T17, T21 |
| AC-P09-C (PA without operational access) | T19, T21 |
| AC-P09-D (anti-escalation) | T18, T21 |
| AC-P09-E (ledger protection) | T8, T21 |
| AC-P09-F (CLI activation and recovery) | T12, T21 |
