# seasontasks.md — DMS-TELECOM (P2) Persistent Season Register

> **Purpose:** continuity record across OpenCode sessions for the six-season program. It consolidates **verified** progress, evidence, blockers and the recovery state.
> **It is NOT authoritative.** It introduces no requirements, does not redefine season boundaries or order, and does not authorize progression. Authority: Constitution → `docs/Seasons.md` (scope, dependencies, approvals) → canonical OpenSpec specs → the active change's `tasks.md`.
> **Not archived** with individual OpenSpec changes. Detailed technical tasks live in `openspec/changes/<change>/tasks.md`; task cross-references use `S0X/Tn` (e.g. `S01/T1`), keeping the `T1..Tn` identifiers of `.agents.md` §6.
> **Language:** engineering text in English; operator-facing labels remain approved Spanish.

---

## A. Project identification

| Field | Value |
|---|---|
| Project | DMS-TELECOM WMS PRO (P2) |
| Roadmap reference | `docs/Seasons.md` v1.0 (uncommitted in git); S01 register row synchronized 2026-11-04 |
| Repository | `/home/gerar/P2` (WSL Ubuntu) |
| Branch | `feature/s01-identidad-tenant-rbac` |
| Last known commit | `988a539` — "feature/s01-identidad-tenant-rbac" (contains T8–T10 work; T1–T7 work is in `6325825`) |
| Working tree at last update | HEAD `988a539`; uncommitted T11–T16 work: `M backend/app/control/audit.py`, `M backend/app/auth/totp.py`, `M backend/app/config.py`, `M backend/app/db.py`, `M backend/app/main.py`, `M backend/app/security.py`, `M backend/.env.example`, `M backend/tests/test_actor_header.py`, `M backend/tests/test_referencia.py`, `?? backend/app/provisioning/service.py`, `?? backend/app/provisioning/cli.py`, `?? backend/app/provisioning/__main__.py`, `?? backend/app/provisioning/migrate.py`, `?? backend/app/tenancy/`, `?? backend/app/auth/permissions.py`, `?? backend/app/auth/principal.py`, `?? backend/app/auth/router.py`, `?? backend/app/schemas/auth.py`, `?? backend/scripts/backup.sh`, `?? backend/scripts/restore_drill.sh`, `?? backend/tests/test_provisioning_service.py`, `?? backend/tests/test_provisioning_cli.py`, `?? backend/tests/test_provisioning_migrate.py`, `?? backend/tests/test_tenancy_routing.py`, `?? backend/tests/test_permissions_matrix.py`, `?? backend/tests/test_auth_http.py`; evidence documents modified. Earlier T8–T10 files are part of `988a539`; T2–T7 are part of `6325825`. |
| Last verifiable update | 2026-11-06 |
| Constitution | v2.0, **ratified by owner 2026-11-03** (D-001); uncommitted, so no commit hash yet |
| Governance file | `.agents.md` (root; not renamed; 27 lines changed, terminology only: `RF-x`→`REQ-<DOMAIN>-<NUMBER>`) |
| Subagents present | 11 files in `.opencode/agents/` (only `qa-agent.md` (4 lines) and `tester.md` (19 lines) had terminology changes); Task tool marks them manual-only, so **none participated**; reviews are orchestrator-perspective analysis |
| OpenSpec | `openspec/changes/archive/` (8 archived packages), 3 canonical specs; `openspec` CLI **not installed** (P18, `NOT_RUN`) |

## B. Season register

Statuses use `docs/Seasons.md` §10.1. S01 is `IMPLEMENTING` (T1 approved D-033; T2 approved D-035; T3 approved D-038; T4 approved D-040; T5 approved D-042; T7 approved D-046; T6 approved D-048; T8 approved/closed D-050; T9 approved/closed D-052; T10 approved/closed D-054; T11 approved/closed D-056; T12 approved/closed D-058; T13 approved/closed D-060; T14 approved/closed D-062; T15 approved/closed D-064; T16 authorized alone, executed/verified and `AWAITING_OWNER_APPROVAL` (D-065); T17–T33 not authorized); S02–S06 remain `NOT_STARTED`.

| Season | Status | OpenSpec change | Last validated task | Final approval |
|---|---|---|---|---|
| S01 — Identity, Tenant, Authentication & RBAC | `IMPLEMENTING` | `openspec/changes/2026-11-s01-identidad-tenant-rbac/` (Checkpoint A/B approved; T1 D-033, T2 D-035, T3 D-038, T4 D-040, T5 D-042, T7 D-046 and T6 D-048 approved/closed; T8 D-050, T9 D-052, T10 D-054, T11 D-056, T12 D-058, T13 D-060, T14 D-062 and T15 D-064 approved/closed; T1–T15 `[x]`, T16 executed/verified `AWAITING_OWNER_APPROVAL` (D-065, `[ ]`), T17–T33 `[ ]`, no next task authorized) | T1 baseline (§E.3); T2 dependency (§E.4); T3 config (§E.5); T4 control chain (§E.7); T5 control layer/audit (§E.8); T7 tenant revision 0031 (§E.9); T6 isolated environment (§E.10); T8 runtime grants (§E.11); T9 authentication primitives (§E.12); T10 TOTP primitives (§E.13); T11 provisioning service core (§E.14); T12 local CLI bootstrap/activation/recovery (§E.15); T13 migration runner/manifest/backup (§E.16); T14 tenant resolver/engine cache (§E.17); T15 permission data module (§E.18); T16 principal/auth/RBAC HTTP (§E.19, awaiting approval) | Pending |
| S02 — Three-State Stock Health & Notifications | `NOT_STARTED` | Not determined | — | Pending |
| S03 — Direct Unit Consumption, Folios & Activities | `NOT_STARTED` | Not determined | — | Pending |
| S04 — Official XLSX Report Adjustments | `NOT_STARTED` | Not determined | — | Pending |
| S05 — Configuration & Existing Catalog Relocation | `NOT_STARTED` | Not determined | — | Pending |
| S06 — Real Analytical Metrics Dashboard | `NOT_STARTED` | Not determined | — | Pending |

## C. Active season

```yaml
active_season: S01
active_sdd_phase: "3-6 approved (Checkpoints A/B closed); 7 Implementación — T1-T15 approved/closed; T16 executed/verified AWAITING_OWNER_APPROVAL; execution STOPPED; next task not authorized"
active_openspec_change: "2026-11-s01-identidad-tenant-rbac"
artifacts:
  proposal_md: "approved scope at Checkpoint A"
  spec_md: "v3.1 approved at Checkpoint A: 83 ids, 59 active, 24 reserved-inactive, 113 active scenarios, matrix Annex A-v4"
  ears_md: "derived from spec.md v3.1, one-to-one (83/83)"
  plan_md: "APPROVED at Checkpoint B (2026-11-04, D-032)"
  tasks_md: "33 tasks; T1-T15 [x] APPROVED (D-033/D-035/D-038/D-040/D-042/D-046/D-048/D-050/D-052/D-054/D-056/D-058/D-060/D-062/D-064), T16 [ ] AWAITING_OWNER_APPROVAL (D-065), T17-T33 [ ] PENDING; breakdown approved at Checkpoint B"
active_task_id: S01/T16        # executed/verified; awaiting owner approval
season_status: IMPLEMENTING
current_checkpoint: "A/B CLOSED/APPROVED; T1-T15 APPROVED/CLOSED; T16 AWAITING_OWNER_APPROVAL; execution STOPPED; next task not authorized; C/D not started"
permission_matrix_status: "APPROVED by the owner 2026-11-04 (Annex A-v4, P09)"
last_verified_task_id: S01/T16   # T16 verified; not yet approved
# Task execution protocol (tasks.md "Execution protocol"): ONE TASK -> IMPLEMENT -> VERIFY -> REPORT -> STOP -> OWNER APPROVAL -> NEXT TASK
# States: PENDING | AUTHORIZED | IN_PROGRESS | AWAITING_OWNER_APPROVAL | APPROVED | CHANGES_REQUESTED | BLOCKED. A task is closed only when APPROVED; [x] in tasks.md = verified AND owner-approved.
task_execution:
  default_state: PENDING        # T17-T33 remain PENDING
  states_other_than_pending:
    T1: APPROVED               # owner message "Apruebo T1" (D-033); closed, B-008 still open
    T2: APPROVED               # owner formal approval 2026-11-05 (D-035); closed
    T3: APPROVED               # owner formal approval 2026-11-05 (D-038); closed
    T4: APPROVED               # owner formal approval 2026-11-05 (D-040); closed
    T5: APPROVED               # owner formal approval 2026-11-05 (D-042); closed
    T7: APPROVED               # owner formal approval 2026-11-05 (D-046); closed (approved before T6, as required)
    T6: APPROVED               # owner formal approval 2026-11-05 (D-048); executed after T7 approval; closed
    T8: APPROVED               # owner formal approval 2026-11-05 (D-050); closed
    T9: APPROVED               # owner formal approval 2026-11-05 (D-052); closed
    T10: APPROVED              # owner formal approval 2026-11-05 (D-054); closed
    T11: APPROVED              # owner formal approval 2026-11-06 (D-056); closed
    T12: APPROVED              # owner formal approval 2026-11-06 (D-058); closed
    T13: APPROVED              # owner formal approval 2026-11-06 (D-060); closed
    T14: APPROVED              # owner formal approval 2026-11-06 (D-062); closed
    T15: APPROVED              # owner formal approval 2026-11-06 (D-064); closed
    T16: AWAITING_OWNER_APPROVAL  # executed/verified 2026-11-06 (D-065); checkbox held [ ]
  authorized_task: null         # T16 executed; no next task authorized
  authorization_reference: '2026-11-06: owner approved T15 and authorized exclusively T16; no later task authorized'
  last_approved_task: S01/T15
  last_approval_reference: '2026-11-06: "I formally approve T15 … I explicitly authorize the execution of T16 only" (D-064)'
  next_task_authorized: false    # no next task authorized; T17+ require a new owner instruction
last_verified_commit: 988a53961d517f59c19e97dfecdda0962a337468  # HEAD contains T8-T10; T11-T16 files remain uncommitted
spec_approval_reference: "owner message 2026-11-04 (Checkpoint A closed; D-029)"
plan_approval_reference: '2026-11-04: "Apruebo Checkpoint B. Autorizo iniciar T1" (D-032)'
final_owner_approval_reference: null
constitution_ratification_reference: "Owner decision B-001/C1, 2026-11-03 (D-001)"
implementation_authorized: false   # T1-T15 approved; T16 executed/verified awaiting approval; no next task authorized
```

## D. Milestone tracking

### S01 — Identity, Tenant, Authentication & RBAC

- [x] Constitutional baseline verified. *(v2.0 ratified by owner 2026-11-03; Ratification Record in the constitution header.)*
- [x] Current implementation inspected. *(Static audit and T1 baseline recorded; results in §E.3, including mypy FAIL.)*
- [x] OpenSpec proposal and EARS drafted. *(v3.1: 83 identifiers, 59 active, 113 active scenarios; none verified by any test.)*
- [x] Specification approved by owner. *(Checkpoint A closed 2026-11-04, D-029; includes the permission matrix Annex A-v4.)*
- [x] Technical plan approved by owner. *(Checkpoint B, 2026-11-04, D-032.)*
- [x] Season tasks approved. *(Breakdown approved at Checkpoint B; individual task acceptance is separate: T1 `[x]` D-033, T2 `[x]` D-035, T3 `[x]` D-038, T4 `[x]` D-040, T5 `[x]` D-042, T7 `[x]` D-046, T6 `[x]` D-048; T8 approved D-050; T9 approved D-052; T10 approved D-054; T11 approved D-056; T12 approved D-058; T13 approved D-060; T14 approved D-062; T15 approved D-064; T16 executed/verified awaiting approval (D-065, `[ ]`); T17–T33 `[ ]`.)*
- [ ] Backend and database implementation verified.
- [ ] Cross-database isolation tests passed.
- [ ] API contract frozen.
- [ ] Frontend integration verified.
- [ ] QA and audit evidence submitted.
- [ ] Final owner approval received.
- [ ] OpenSpec change formally archived.

### S02 — Three-State Stock Health & Notifications (backlog; checklist from Seasons.md §10.5)

- [ ] S01 owner-approved; applicable baseline verified.
- [ ] Stock/notification lifecycle decisions approved.
- [ ] Threshold and per-inventory minimum tests passed.
- [ ] Server-authorized notice events, lifecycle and API tested.
- [ ] Bell/UI integrated and regression evidence submitted.
- [ ] Owner explicitly approved S02 final completion.
- [ ] OpenSpec change archived.

### S03 — Direct Unit Consumption, Folios & Activities (backlog)

- [ ] Preconditions accepted and current consumption model inspected.
- [ ] Folio/close/Activities clarifications approved.
- [ ] Atomic DB closure, API contract and idempotency/concurrency tests passed.
- [ ] Direct-Consumo and Activities FOLIO UI integrated.
- [ ] Existing consumption XLSX trigger and regression evidence submitted.
- [ ] Owner explicitly approved S03 final completion.
- [ ] OpenSpec change archived.

### S04 — Official XLSX Report Adjustments (backlog)

- [ ] Existing report templates and exact workbook cells identified.
- [ ] Two acta column mappings and ambiguous monetary label/cell approved.
- [ ] Backend `.xlsx` generator adjusted without unwanted template changes.
- [ ] Numeric/formula, formatting, permission and report regression tests passed.
- [ ] Owner explicitly approved S04 final completion.
- [ ] OpenSpec change archived.

### S05 — Configuration & Existing Catalog Relocation (backlog)

- [ ] Existing catalog CRUD examined and minimal-diff approach approved.
- [ ] Catalog administration moved under Configuración.
- [ ] Existing category/U.M. references, permissions and inventory forms retained.
- [ ] No unnecessary DB/API recreation or stock mutation introduced.
- [ ] Owner explicitly approved S05 final completion.
- [ ] OpenSpec change archived.

### S06 — Real Analytical Metrics Dashboard (backlog)

- [ ] Analytic source-event/valuation definitions and scopes approved.
- [ ] General+FO stock-status distribution fixtures passed.
- [ ] General/FO 30-day and each-Unit 7-day coverage fixtures passed.
- [ ] Value-by-category calculations and authorized tenant scope tested.
- [ ] Charts use real values; no-data/error states tested; regressions passed.
- [ ] Owner explicitly approved S06 final completion.
- [ ] OpenSpec change archived.

## E. Last safe recovery point

| Item | Value |
|---|---|
| Last truly validated task | T1 baseline approved (D-033); T2 dependency (§E.4) approved (D-035); T3 config (§E.5) approved (D-038); T4 control chain (§E.7) approved (D-040); T5 control layer/audit (§E.8) approved (D-042); T7 tenant revision 0031 (§E.9) approved (D-046); T6 isolated environment (§E.10) approved (D-048); T8 runtime grants (§E.11) approved (D-050); T9 authentication primitives (§E.12) approved (D-052); T10 TOTP primitives (§E.13) approved (D-054); T11 provisioning service core (§E.14) approved (D-056); T12 local CLI (§E.15) approved (D-058); T13 migration runner/backup (§E.16) approved (D-060); T14 tenant resolver/engine cache (§E.17) approved (D-062); T15 permission data module (§E.18) approved (D-064); T16 principal/auth/RBAC HTTP (§E.19) verified and awaiting owner approval (D-065). T1–T15 `[x]`; T16 `[ ]` awaiting approval; T17–T33 `[ ]`. Mypy still has 8 existing errors (B-008 remains open). |
| Next task | None authorized. The owner must approve T16 or request changes; no later task may start before that decision. |
| Dependencies | T1 has none. T2–T7 depend on T1 `APPROVED` (satisfied); T6 depended on T4 ✓ + T7 ✓ and ran only after T7 was approved (order preserved). T8 depended on T7 ✓ and was authorized/executed alone; it is now approved. T9 depended on T2/T3/T5, all approved, was authorized alone and is approved. T10 depended on T3/T5, was authorized alone and is approved. T11 depended on T6/T8/T5 (all ✓), was authorized alone, executed and approved. T12 depended on T9/T10/T11 (all ✓), was authorized alone, executed and approved. T13 depended on T4/T7/T11 (all approved), was authorized alone, executed and approved. T14 depended on T5/T6/T7 (all approved), was authorized alone, executed and approved. T15 depended on T4 (approved), was authorized alone, executed and approved. T16 depended on T9/T10/T14/T15 (all approved), was authorized alone, executed and is awaiting approval. T17 needs T16/T7; T18/T19 remain gated; the rest remain gated. Later owner gates remain: existing assertion changes (T20), actor list (T24), real `p2` cutover (T26), OpenSpec CLI installation (T32). B-010 remains for real-cluster role/provisioning steps (T8 real application/T23/T24/T26) via an operator-controlled privileged path. |
| Approval state | Constitution ratified (D-001). Checkpoint A approved (D-029); Checkpoint B approved (D-032); T1 (D-033), T2 (D-035), T3 (D-038), T4 (D-040), T5 (D-042), T7 (D-046), T6 (D-048) approved. T8 authorized alone and approved/closed (D-050); T9 authorized alone, executed/verified and approved/closed (D-052); T10 authorized alone, executed/verified and approved/closed (D-054); T11 authorized alone, executed/verified and approved/closed (D-056); T12 authorized alone, executed/verified and approved/closed (D-058); T13 authorized alone, executed/verified and approved/closed (D-060); T14 authorized alone, executed/verified and approved/closed (D-062); T15 authorized alone, executed/verified and approved/closed (D-064); T16 authorized alone, executed/verified and `AWAITING_OWNER_APPROVAL` (D-065, `[ ]`); no later task authorized. C/D not started. |
| Files modified in this step (2026-11-04, Checkpoint A closure and planning) | `openspec/.../spec.md` (v3.1 status wording only), `ears.md` (regenerated), `proposal.md`, `plan.md` (rewritten for Checkpoint B), `tasks.md` (new), `docs/Seasons.md` (S01 row and one checklist item), `docs/seasontasks.md`. Not touched: `docs/constitution.md`, `.agents.md`, subagents, `backend/`, `frontend/`, tests, PostgreSQL, dependencies; no commits, nothing installed. |
| Files modified in earlier steps | `.agents.md`, `.opencode/agents/qa-agent.md`, `.opencode/agents/tester.md` (terminology only: 50 changed lines in total, 27 + 4 + 19 — the 14-line diff of D-006, the 34 `test_<RF_ID>_` lines of D-016 and the 2-line example `test_RF_001_…`→`test_REQ_CAT_001_…` corrected in the governance harmonization of 2026-11-04); `docs/Seasons.md` (S01 register row, two evidence checkboxes, five-artifact rule); `docs/seasontasks.md`; in the change dir: `proposal.md` (revised), `spec.md` (revised), `ears.md` (new), `plan.md` (new draft, later rewritten for Checkpoint B). Not touched: `backend/`, `frontend/`, `docs/constitution.md` (this step), PostgreSQL, migrations, dependencies. No commits, branches or installs. |
| Files modified in T8 (2026-11-05) | New `backend/app/provisioning/__init__.py`, `backend/app/provisioning/grants.py` and `backend/tests/test_grants_runtime.py`; evidence in `tasks.md` T8 and this register. No existing application, migration, dependency, real-database or frontend file was modified. No commit or branch created. |
| Files modified in T9 (2026-11-05) | New `backend/app/auth/` (`__init__.py`, `authentication.py`, `csrf.py`, `errors.py`, `passwords.py`, `sessions.py`, `throttle.py`, `tokens.py`) and `backend/tests/test_auth_primitives.py`; evidence in `tasks.md` T9 and this register. No migration, dependency, endpoint, frontend, real-database or tenant file was modified. No commit or branch created. |
| Files modified in T10 (2026-11-05) | New `backend/app/auth/totp.py` and `backend/tests/test_totp_primitives.py`; additive MFA error classes/exports in `backend/app/auth/errors.py` and `backend/app/auth/__init__.py`; evidence in `tasks.md` T10 and this register. No migration, dependency, endpoint, frontend, real-database or tenant file was modified. No commit or branch created. |
| Relevant contract / migration | No migration changed by T8, T9 or T10. Existing tenant head `0031_equipos_account_id`; control chain head `0001`; `X-Actor` contract still to be retired per C19. T8 adds no schema objects and creates no roles on the real cluster; T9 and T10 consume the existing `accounts`/`sessions`/`security_audit` control tables without schema changes; T10 keeps TOTP entirely local/offline. |

### E.1 Historical validations (2026-11-04, before Checkpoint B approval and T1)

| Result | Check (method) |
|---|---|
| PASS | Governance harmonization (2026-11-04, documentation only): stale status/decision references corrected in `proposal.md`, `spec.md` (text outside requirement blocks), `plan.md` (subagent task numbers), `docs/Seasons.md` (S01 precedence note), `docs/seasontasks.md`, `.agents.md` and `tester.md` (one illustrative test name); `ears.md` regenerated byte-identical; 83/59/24 ids and 113 scenarios unchanged; T1–T33 dependencies acyclic and 59/59 requirements covered; `backend/`, `frontend/`, constitution and subagent responsibilities untouched |
| PASS | `spec.md` v3.1: 83 ids, 59 active; 113 active scenarios, all unique; every active requirement has a scenario; requirement text differs from v3.0 only in the marker `[OWNER-P09]`→`[RESOLVED-P09]` and one status phrase in REQ-RBAC-002 (no obligation changed; recorded in §14.3) |
| PASS | `ears.md` one-to-one with `spec.md` v3.1: 83/83 ids, text and scenarios identical, digest equal |
| PASS | `tasks.md`: 33 tasks, all `[ ]`, no dependency cycle (topological order exists), every task references only active requirements, all 59 active requirements are covered by at least one task, every scenario cited exists in `spec.md` |
| PASS | `plan.md` and `tasks.md` are marked not approved; no `RF-x`/`RF_ID` residue; `git diff -- backend frontend` = 0 lines; governance diff unchanged |
| NOT_RUN | `openspec validate --specs --strict` (CLI absent; installation not authorized) |
| NOT_RUN | `pytest tests/`, `pytest sql_tests/`, `mypy`, `vitest`, any database operation (no code change; baseline is task T1) |

Orchestrator text checks only; not requirement-to-test evidence. No subagent participated (manual-only in this tool).

### E.2 Open blockers

| ID | Blocker | Type |
|---|---|---|
| B-001 | Constitution v2.0 ratification | **RESOLVED 2026-11-03** (D-001) |
| B-002 | Permission matrix `P09` | **RESOLVED 2026-11-04** (approved, D-029); Checkpoint A closed |
| B-003 | `openspec` CLI not on `PATH`; `openspec validate` cannot run (Constitution §12.3c); authorization covers preparation only (P18) | Blocks phase 8 validation |
| B-004 | Pre-season test baseline recorded in T1 (§E.3) | RESOLVED; T1 owner-approved (D-033); typing failure tracked separately as B-008 |
| B-005 | Constitution v2.0, `docs/Seasons.md`, governance terminology edits and this change are uncommitted; ratified text has no commit hash | Traceability gap (owner decides on commit) |
| B-006 | `RF-x`→`REQ-*` diff (14 lines) and G-4 (34 lines) applied; no incompatible marker remains | **RESOLVED 2026-11-04** |
| B-007 | **RESOLVED 2026-11-05** (T2, approved D-035): `argon2-cffi==25.1.0` pinned after compatibility PASS, `uv.lock` updated, dependency test green | Implementation-phase item |
| B-008 | T1 baseline mypy FAIL: 8 errors in `tests/test_plantilla_reporte_unidad.py` and `tests/test_reportes_unidad.py`; code unchanged | Existing typing debt; prevents claiming a clean regression/type gate. No fix or extra task authorized. |
| B-009 | **Known environment limitation (expected enforcement; not an implementation failure).** The untracked local `backend/.env` lacks `P2_ENV` and keeps `http://192.168.1.75:5173`; T3 intentionally blocks startup because `Secure` session cookies cannot be guaranteed over non-loopback HTTP (REQ-AUTHN-004 / PLAN-P01). Loopback HTTP remains supported with `P2_ENV=development`; LAN requires HTTPS. A persistent, securely managed `P2_MFA_ENCRYPTION_KEY` is also required before durable MFA enrollments; development ephemeral keys are not suitable for persistent installations. `.env` was not modified. Review: §E.6 and §E.13. | Configuration action only if LAN development is desired; does not block T3 |
| B-010 | **Partially addressed 2026-11-05 (T6, T8):** the isolated environment uses an ephemeral PostgreSQL cluster created by the test harness (`initdb`/`pg_ctl`, private socket, torn down) with template databases migrated once and cloned; T8 verified role creation, grants and cross-database denial there with `dms_p2_rt`/`dms_t_b_rt`, and the real cluster still has no `dms_*_rt` roles and `p2` remains at `0030`. Remaining for later real-cluster steps (T8 real application, T23/T24/T26 provisioning/cutover): an operator-controlled privileged procedure is still required; the application runtime role must not receive permanent CREATEDB/CREATEROLE, and the cutover must confirm that revoking PUBLIC CONNECT/TEMP on `p2`/control breaks no other role. | Environment dependency for T8 real application/T23/T24/T26 (owner/operator action); T8 verification on the isolated cluster is complete |

### E.3 S01/T1 — Pre-season baseline (2026-11-04)

**Authorization and approval:** D-032, owner: "Apruebo Checkpoint B. Autorizo iniciar T1". T1 has no dependencies. State transition: `AUTHORIZED` → `IN_PROGRESS` → `AWAITING_OWNER_APPROVAL` → `APPROVED` (owner: "Apruebo T1", 2026-11-04, D-033). T1 is closed; no next task authorized. This approval accepts the baseline recording; it does not repair or waive B-008. Original execution evidence follows unchanged.

**Git before execution:** branch `main`; HEAD `c9b74ae200dfcd2964ab8f10fa11d878eef0a9b4`. `git status --short`:

```text
 M .agents.md
 M .opencode/agents/qa-agent.md
 M .opencode/agents/tester.md
 D "docs/Design Observation.txt"
 M docs/Structure.txt
 M docs/constitution.md
?? "docs/Design Observation 2.txt"
?? docs/Seasons.md
?? docs/seasontasks.md
?? openspec/changes/2026-11-s01-identidad-tenant-rbac/
```

These changes predate T1 and were preserved. No application, executable test, migration or dependency file was edited. Approval/status records were updated in `docs/Seasons.md`, this register and the S01 artifact headers/gates; T1 evidence was added only here and to its existing Evidence line in `tasks.md`.

**Environment/reproduction:** existing `backend/.venv/bin/python` (3.12.13), pytest 9.1.1, pytest-asyncio 1.4.0, mypy 2.4.0, psycopg 3.3.6, Alembic 1.20.1; Node v24.22.1, pnpm 11.28.5, Vitest 5.0.5. No installs or dependency synchronization. Backend credentials were loaded in memory from `backend/.env` (environment takes precedence), without printing secrets. `P2_ADMIN_DATABASE_URL` used the existing local connection with the native PostgreSQL driver; `P2_TEST_DATABASE_URL` and `P2_DATABASE_URL` explicitly targeted `p2_test` using `postgresql+psycopg`. The runner asserted a local host, identical admin/test host/port/user and the exact `p2_test` target before execution.

The two database suites ran **in series**, without xdist, because they share `p2_test`. Existing fixtures apply their migration chain and truncate/reseed only that test database; existing migration tests also exercise downgrades/upgrades there. No S01 migration, real `p2` cutover or data change to `p2` was executed. Mypy and Vitest ran independently in parallel with the first suite.

| CWD | Exact command | Start (UTC) | Result / count | Exit | Tool duration |
|---|---|---|---|---|---|
| `backend/` | `.venv/bin/python -m pytest tests/` | 21:17:58 | **PASS** — 768 collected, 768 passed | 0 | 316.98 s |
| `backend/` | `.venv/bin/python -m pytest sql_tests/` | 21:23:20 | **PASS** — 50 collected, 50 passed | 0 | 5.06 s |
| `backend/` | `.venv/bin/python -m mypy app/ tests/` | 21:17:58 | **FAIL** — 8 errors in 2 files, 115 source files checked | 1 | 3.46 s (runner wall time) |
| `frontend/` | `pnpm vitest run` | 21:17:58 | **PASS** — 798 tests, 72 files | 0 | 41.83 s |

**Captured final output:**

```text
768 passed in 316.98s (0:05:16)
50 passed in 5.06s
Found 8 errors in 2 files (checked 115 source files)
Test Files  72 passed (72)
Tests       798 passed (798)
```

**Mypy failures (existing baseline, not repaired in T1):**

```text
tests/test_plantilla_reporte_unidad.py:241: error: Argument 2 to "_generar_especial" has incompatible type "None"; expected "str" [arg-type]
tests/test_plantilla_reporte_unidad.py:261: error: Argument 2 to "_generar_especial" has incompatible type "None"; expected "str" [arg-type]
tests/test_reportes_unidad.py:413: error: Item "None" of "_WorksheetOrChartsheetLike | None" has no attribute "cell" [union-attr]
tests/test_reportes_unidad.py:416: error: Item "None" of "_WorksheetOrChartsheetLike | None" has no attribute "cell" [union-attr]
tests/test_reportes_unidad.py:418: error: Value of type "_WorksheetOrChartsheetLike | None" is not indexable [index]
tests/test_reportes_unidad.py:419: error: Value of type "_WorksheetOrChartsheetLike | None" is not indexable [index]
tests/test_reportes_unidad.py:578: error: Value of type "_WorksheetOrChartsheetLike | None" is not indexable [index]
tests/test_reportes_unidad.py:579: error: Value of type "_WorksheetOrChartsheetLike | None" is not indexable [index]
```

**Preservation:** combined SHA-256 of tracked backend/frontend paths and file bytes before and after each of the four commands: `d7419242fa5bc55d5881995f953492ce34b77ff4a536ad2c1ed5c9aef87e4c71`, identical in every run. `git diff -- backend frontend` remains empty. No commit or branch created. Untracked/ignored runtime caches are not covered by this hash.

**Temporary full output:** `/tmp/opencode/s01_t1_{backend,sql,mypy,frontend}.log`, metadata in matching `.json` files; runner `/tmp/opencode/s01_t1_baseline.py`. These temporary files may disappear; the durable results, exact commands, counts, errors, Git state and hash are recorded above. No new repository evidence document was created.

**Acceptance criteria:** Git status/branch/HEAD recorded — satisfied; all four mandated commands executed and PASS/FAIL/counts recorded — satisfied; application tree unchanged — verified. T1 records a baseline and does not require repairing its findings. The regression/type baseline is **not fully green** (B-008); REQ-ISO-006 end-state acceptance is not claimed. `[x]` was withheld at report time and is now recorded after explicit owner approval (D-033). T2–T33 remain `PENDING`.

**Documentation integrity check:** PASS — 83/83 verbatim normative texts match `ears.md`, synchronization digest remains `3e0b04631227bda7c1985a905fc0301a73cb2b67d0ffd1299094111abdef50da`; 59 active requirements, 113 unique active scenarios, all referenced in EARS; T1–T33 remain unchecked, 79 dependency references and no cycles, 59/59 requirement coverage. The supplementary `git diff --check` returned 2 for existing trailing whitespace in `docs/Structure.txt` and Markdown header line breaks in `docs/constitution.md`; neither file was edited in T1. No cleanup was performed.

### E.4 S01/T2 — `argon2-cffi` dependency (2026-11-05)

**Authorization and state:** owner authorized exclusively T2 ("T2 — argon2-cffi", 2026-11-05); dependencies: T1 `APPROVED` (D-033). State `AUTHORIZED` → `IN_PROGRESS` → `AWAITING_OWNER_APPROVAL` → `APPROVED` (owner formal approval 2026-11-05, D-035); checkbox `[x]`; no next task authorized.

**Git before/after:** branch `feature/s01-identidad-tenant-rbac`, HEAD `c9b74ae200dfcd2964ab8f10fa11d878eef0a9b4`; pre-existing working-tree changes preserved. T2 changed only `backend/pyproject.toml`, `backend/uv.lock` and added `backend/tests/test_argon2_dependency.py`; `uv add` regenerated tracked `backend/p2_backend.egg-info/` metadata, which was restored as an out-of-scope build artifact. No commit or branch was created.

**Compatibility check (before the change):** PASS — project interpreter CPython 3.12.13 (`backend/.venv`), uv 0.11.14. `argon2-cffi` 25.1.0 requires Python >=3.8 and publishes `argon2_cffi-25.1.0-py3-none-any.whl`; its dependency `argon2-cffi-bindings` 26.1.0 requires >=3.10 and publishes `argon2_cffi_bindings-26.1.0-cp310-abi3-manylinux_2_26_x86_64.manylinux_2_28_x86_64.whl`. Isolated `uv add` against a copy of the existing `uv.lock` resolved 50 packages without conflict; `uv lock --check` exited 0.

**Applied change:** `argon2-cffi==25.1.0` added to `backend/pyproject.toml`; lock entries for `argon2-cffi` 25.1.0 and `argon2-cffi-bindings` 26.1.0 updated in `backend/uv.lock` (existing dependency versions unchanged; `uv` added a Python 3.14 resolution-marker partition required by the new bindings wheels); `uv pip check` PASS — 49 installed packages compatible.

**Verification:**

| Command (CWD `backend/`) | Result | Exit |
|---|---|---|
| `uv lock --check --directory backend` (repository root) | PASS — lock consistent | 0 |
| `uv pip check --python backend/.venv/bin/python` (repository root) | PASS — all installed packages compatible | 0 |
| `.venv/bin/python -m pytest tests/test_argon2_dependency.py -q` | PASS — 1 test | 0 |
| `.venv/bin/python -m mypy app/ tests/` | FAIL — 8 pre-existing errors in 2 files (116 checked vs 115 in T1) | 1 |

Test `test_REQ_AUTHN_002_argon2id_hash_and_verify` asserts the hash starts with `$argon2id$`, verifies the correct password, and rejects a wrong password with `VerifyMismatchError`. The pytest run loaded credentials in memory from `backend/.env`; `P2_TEST_DATABASE_URL`/`P2_DATABASE_URL` targeted `p2_test`, the admin URL touched `p2` only for the `p2_test` existence check, and no data in `p2` was modified. The new test adds one checked file and no mypy error; the eight errors and B-008 remain unchanged.

**Acceptance criteria:** compatibility check recorded — satisfied; pin applied and lock conflict-free — satisfied; Argon2id hash/verify unit test — satisfied. Checkbox was held at `[ ]`; owner approved T2 on 2026-11-05 (D-035), so it is now `[x]`. No full regression suite was run because T2 does not require it; B-008 remains open.

### E.5 S01/T3 — Settings and startup validation (2026-11-05)

**Authorization and state:** owner formally approved T2 and explicitly authorized T3 only (D-035); dependencies: T1 `APPROVED` (D-033). State `AUTHORIZED` → `IN_PROGRESS` → `AWAITING_OWNER_APPROVAL` → `APPROVED` (owner formal approval 2026-11-05, D-038); checkbox `[x]`; T4+ not authorized.

**Git before/after:** branch `feature/s01-identidad-tenant-rbac`, HEAD `c9b74ae200dfcd2964ab8f10fa11d878eef0a9b4`; pre-existing working-tree changes preserved. T3 modified `backend/app/config.py`, `backend/.env.example`, `backend/tests/conftest.py`, `backend/sql_tests/conftest.py` and added `backend/tests/test_config_security.py`. The two conftests set `P2_ENV=development` and loopback `ALLOWED_ORIGINS` before any `app.*` import/Alambic subprocess; this keeps both suites independent of the developer's untracked `.env`. No commit or branch was created.

**Settings added:** `P2_ENV` (`development|production`, no default; unset fails); `P2_CONTROL_DATABASE_URL` (default `postgresql+psycopg://p2admin@127.0.0.1:5432/dms_control`); `P2_TENANT_SECRETS_FILE` (optional path); MFA key list parsed from comma-separated `P2_MFA_ENCRYPTION_KEY` (alias `P2_MFA_ENCRYPTION_KEYS`) and held as `SecretStr`s, so the first key can encrypt and the rest support `MultiFernet` rotation; `P2_MFA_ELEVATION_TTL_SECONDS=300`; `P2_TOTP_MAX_ATTEMPTS=5`; session `P2_SESSION_IDLE_SECONDS=1800`, `P2_SESSION_ABSOLUTE_SECONDS=28800`, `P2_PERSISTENT_SESSION_IDLE_SECONDS=43200`, `P2_PERSISTENT_SESSION_ABSOLUTE_SECONDS=604800`; `P2_CSRF_TOKEN_BYTES=32`; login throttle `P2_LOGIN_MAX_ATTEMPTS=5`, `P2_LOGIN_WINDOW_SECONDS=900`, `P2_LOGIN_LOCKOUT_SECONDS=900`; source throttle `P2_SOURCE_MAX_ATTEMPTS=20`, `P2_SOURCE_WINDOW_SECONDS=900`, `P2_SOURCE_BLOCK_SECONDS=900`; TOTP closed-challenge `P2_TOTP_CLOSED_CHALLENGE_LIMIT=3`, `P2_TOTP_CLOSED_CHALLENGE_WINDOW_SECONDS=900`, `P2_TOTP_ELEVATION_BLOCK_SECONDS=900`. Removed `totp_window_seconds`/`TOTP_WINDOW_SECONDS` and `totp_lockout_seconds`/`TOTP_LOCKOUT_SECONDS`.

**Startup validation:** `validate_settings` raises a non-secret `ConfigError` when `P2_ENV` is unset or invalid, when production has no MFA key (no ephemeral key outside development), when a key is not valid Fernet, or when an HTTP origin outside development loopback makes `Secure` cookies impossible (production requires HTTPS origins; development permits HTTP only for `localhost`/loopback IPs). In development an ephemeral key is generated only when absent. Error text never includes key material or connection strings.

**Verification:**

| Command (CWD `backend/`) | Result | Exit |
|---|---|---|
| `.venv/bin/python -m pytest tests/test_config_security.py tests/test_config_reportes_tz.py tests/test_cors.py -q` | PASS — 29 tests | 0 |
| `.venv/bin/python -m pytest tests/ -q` | PASS — 781 tests in 314.43 s | 0 |
| `.venv/bin/python -m pytest sql_tests/ -q` | PASS — 50 tests in 5.81 s | 0 |
| `.venv/bin/python -m mypy app/ tests/` | FAIL — same 8 pre-existing errors in 2 files (117 checked vs 116 after T2) | 1 |

The 12 new tests cover the absent/invalid `P2_ENV`, production without/with a key, invalid-key non-exposure, loopback versus non-loopback HTTP, production HTTP rejection, plan defaults, control/secrets settings, CSV key-list parsing, removal of the old TOTP fields/constants, and non-secret error text. Subprocess startup scans assert the MFA key never appears in stdout/stderr on success or failure. Both PostgreSQL suites ran sequentially against `p2_test`; the `p2` database was not modified. Mypy adds no new error; B-008 is unchanged.

**Environment note:** the untracked `backend/.env` lacks `P2_ENV` and still contains `http://192.168.1.75:5173`; startup from that file is intentionally blocked because `Secure` session cookies cannot be guaranteed over non-loopback HTTP (B-009, reviewed in §E.6). This is expected policy enforcement, not an implementation failure. `.env` was not modified; `.env.example` documents the required values and the HTTPS path for LAN.

**Acceptance criteria:** settings and plan defaults — satisfied; old TOTP settings removed — satisfied; mandated startup failures with non-secret diagnostics — satisfied; secret-log scan — satisfied; required config tests — satisfied. Checkbox was held at `[ ]`; owner approved T3 on 2026-11-05 (D-038) accepting the results and the B-009 classification, so it is now `[x]`. No next task authorized.

### E.6 B-009 focused review — LAN origin and Secure cookies (2026-11-05)

**Question:** is blocking `http://192.168.1.75:5173` an implementation failure or an expected consequence of the approved S01 policy?

**Approved basis:** REQ-AUTHN-004 requires the session credential in an `HttpOnly` cookie marked `Secure` over HTTPS, with the development/LAN policy in `[PLAN-P01]`; `plan.md` §3.4 states that `Secure` is required unless `P2_ENV=development` **and** loopback, and that HTTPS is mandatory for LAN/remote use. REQ-AUTHN-012/`[PLAN-P02]` require a CSRF proof and an `Origin` within `ALLOWED_ORIGINS`.

**Observed startup matrix (no code, `.env` or database changes):**

| Case | Result |
|---|---|
| `development`, loopback `http://localhost:5173` | PASS |
| `development`, loopback `http://127.0.0.1:5173` | PASS |
| `development`, loopback `http://[::1]:5173` | PASS |
| `development`, LAN `http://192.168.1.75:5173` | **BLOCKED** |
| `development`, LAN `https://192.168.1.75:5173` | PASS |
| `production`, HTTPS origin with MFA key | PASS |
| `production`, HTTP origin with MFA key | **BLOCKED** |

**Findings:**

1. **Loopback development remains supported.** `localhost`, `127.0.0.1` and `::1` over HTTP pass only under `P2_ENV=development`.
2. **LAN access is not enabled insecurely and CSRF is not weakened.** The only CSRF setting added by T3 is the token size (`P2_CSRF_TOKEN_BYTES`); there is no bypass/disable flag. CSRF enforcement belongs to T9/T16 and remains required by REQ-AUTHN-012. A non-loopback HTTP origin prevents startup, so it cannot be used to issue insecure session cookies.
3. **The documented LAN path is clear.** `.env.example` states that HTTP is loopback-only in development, shows `https://192.168.1.75:5173` as the LAN example, and requires HTTPS for production. TLS termination itself is deployment infrastructure, not part of T3.
4. **No unrelated changes are needed for T3.** The reviewed T3 diff is limited to settings/startup validation, the example environment file, the two test bootstraps, and the new config tests. The current local `.env` is an environment-only limitation: add `P2_ENV=development` for loopback use, and use an HTTPS origin (or remove the LAN origin) for LAN use.

**Conclusion:** B-009 is an expected limitation of the approved security policy, not an implementation failure. T3 was approved by the owner on 2026-11-05 (D-038), accepting the reported results and the B-009 classification; T4+ remains unauthorized until named by the owner.

### E.7 S01/T4 — Control database chain and schema (2026-11-05)

**Authorization and state:** owner formally approved T3 and explicitly authorized T4 only (D-038); dependencies: T1 `APPROVED` (D-033), T3 `APPROVED` (D-038). State `AUTHORIZED` → `IN_PROGRESS` → `AWAITING_OWNER_APPROVAL` → `APPROVED` (owner formal approval 2026-11-05, D-040); checkbox `[x]`; T5+ not authorized.

**Git before/after:** branch `feature/s01-identidad-tenant-rbac`, HEAD `c9b74ae200dfcd2964ab8f10fa11d878eef0a9b4`; pre-existing working-tree changes preserved. T4 added `backend/alembic_control/` (`env.py`, `script.py.mako`, `versions/0001_control_schema.py`), `backend/alembic_control.ini` and `backend/tests/test_migracion_control.py`. No commit or branch was created.

**Delivered chain:** independent Alembic chain (`alembic_control.ini`, `script_location = alembic_control`) that reads only `P2_CONTROL_DATABASE_URL` — never the tenant URL — and injects the runtime role via `-x control_runtime_role` or `P2_CONTROL_RUNTIME_ROLE` (default `dms_control_rt`; simple SQL identifier enforced by regex). Revision `0001` creates the eight tables of plan §2.1 (`organizations`, `accounts`, `account_permissions`, `sessions`, `security_audit`, `legacy_actor_map`, `provisioning_requests`, `migration_manifest`) with `ck_accounts_role` (PA/OA/SZ/TC), `ck_organizations_state` (PROVISIONING/PENDING_ADMIN_ACTIVATION/ACTIVE/FAILED/SUSPENDED), `ck_accounts_pa_org` (PA ⇔ organization NULL), unique index `uq_accounts_login_lower` on `lower(login)`, append-only statement trigger `tg_security_audit_inmutable` (UPDATE/DELETE/TRUNCATE raise P0001), and `REVOKE ALL ON security_audit FROM PUBLIC` followed by `GRANT INSERT, SELECT` to the runtime role (skipped with a notice when the role does not exist yet, so the chain can run before roles are provisioned). `downgrade base` drops tables, triggers and the function.

**Environment and risks:** the real cluster role `p2admin` lacks CREATEDB/CREATEROLE and no superuser path is available (B-010), so the chain was verified on an isolated temporary cluster (`initdb`/`pg_ctl` with trust auth on a private local socket under `/tmp/opencode`, stopped and deleted at teardown). The real `p2`/`p2_test` were not touched; the real `dms_control` database is not created here (cutover scope, T24/T26). The chain does not create roles or databases, so it remains runnable with existing privileges.

**Verification:**

| Command | Result |
|---|---|
| `.venv/bin/python -m pytest tests/test_migracion_control.py -q` | PASS — 7 tests in 15.58 s |
| `.venv/bin/python -m pytest tests/ -q` | PASS — 788 tests in 296.25 s |
| `.venv/bin/python -m pytest sql_tests/ -q` | PASS — 50 tests in 5.15 s |
| `.venv/bin/python -m mypy app/ tests/` | FAIL — same 8 pre-existing errors (118 files checked) |
| `.venv/bin/python -m mypy alembic_control/` | PASS — clean |

Control suite coverage: upgrade/downgrade clean with the eight tables, CHECKs and index asserted; case-insensitive duplicate login rejected with `UniqueViolation` across organizations (AC-TENANT-005.2); membership by construction — no membership table, single `accounts.organization_id`, `CheckViolation` for PA-with-organization and OA-without-organization (AC-TENANT-008.1); runtime role has exactly INSERT/SELECT on `security_audit` (`has_table_privilege` false for UPDATE/DELETE/TRUNCATE; statements fail with `InsufficientPrivilege`) while the owner role is blocked by the append-only trigger (`RaiseException`); invalid runtime-role name rejected by `env.py`; tenant chain head `0030` unchanged across control downgrade/upgrade and control tables absent from the tenant database (AC-MIGR-004.1); no tenant operational table exists in the control database (AC-TENANT-002.* / AC-TENANT-001.1).

**Acceptance criteria:** eight tables with the required CHECKs, unique `lower(login)`, append-only triggers and runtime-role INSERT/SELECT grant — satisfied; clean upgrade/downgrade — satisfied; control chain does not touch any tenant database — satisfied (AC-MIGR-004.1). Checkbox was held at `[ ]`; owner approved T4 on 2026-11-05 (D-040), accepting the results and keeping B-010 as an environment provisioning limitation, so it is now `[x]`. No next task authorized.

### E.8 S01/T5 — Control access layer and central audit writer (2026-11-05)

**Authorization and state:** owner formally approved T4 and explicitly authorized T5 only (D-040); dependencies: T1 `APPROVED` (D-033), T4 `APPROVED` (D-040). State `AUTHORIZED` → `IN_PROGRESS` → `AWAITING_OWNER_APPROVAL` → `APPROVED` (owner formal approval 2026-11-05, D-042); checkbox `[x]`; T6+ not authorized.

**Git before/after:** branch `feature/s01-identidad-tenant-rbac`, HEAD `c9b74ae200dfcd2964ab8f10fa11d878eef0a9b4`; pre-existing working-tree changes preserved. T5 added `backend/app/control/` (`__init__.py`, `engine.py`, `audit.py`, `queries.py`), modified `backend/app/telemetry.py`, added `backend/tests/test_control_audit.py` (6 tests) and `backend/tests/helpers/cluster_temporal.py` (shared isolated-cluster fixture extracted from the T4 suite; `test_migracion_control.py` was refactored only to consume it and still passes its 7 tests). No commit or branch was created.

**Delivered:** `app/control/engine.py` builds the async engine exclusively from `CONTROL_DATABASE_URL` (`crear_engine`/`crear_sessionmaker` for isolated tests, `get_control_session` dependency; no import of `app.db`). `app/control/audit.py` defines `SecurityEventKind` — authentication, mfa, session, identity, permission, provisioning, denial, organization — and `write_security_event`, which inserts one `security_audit` row with organization, actor, event, result, target, details (jsonb) and correlation id (defaults to the current trace id), redacts sensitive detail keys (`password|secret|token|credential|key` with non-alphanumeric boundaries, covering `totp_secret`/`api_key` style names) to `[REDACTED]`, rejects unknown event types, and flushes inside the writer so a failed audit write raises instead of being swallowed. `app/control/queries.py` provides parameterized `count_events` (event/actor/organization/since) and `list_events` (organization/event/actor/limit) for future throttle counters. `app/telemetry.py` adds the `organization_id` ContextVar (set/current helpers) and `emit_log` now attaches the resolved organization and the trace/correlation id to every structured log event.

**Verification (isolated temporary cluster, control chain upgraded first):**

| Command | Result |
|---|---|
| `.venv/bin/python -m pytest tests/test_control_audit.py -q` | PASS — 6 tests in 3.42 s |
| `.venv/bin/python -m pytest tests/test_migracion_control.py -q` (post-refactor) | PASS — 7 tests |
| `.venv/bin/python -m pytest tests/ -q` | PASS — 794 tests in 315.23 s |
| `.venv/bin/python -m pytest sql_tests/ -q` | PASS — 50 tests in 5.20 s |
| `.venv/bin/python -m mypy app/ tests/` | FAIL — same 8 pre-existing errors (124 files checked) |

Coverage: each of the eight event types writes exactly one row with actor/organization/target/result/correlation; default correlation is the current trace id; unknown event types raise `ValueError`; a failing flush propagates `RuntimeError` and persists no row (failures not swallowed); secrets never reach rows (all sensitive keys `[REDACTED]`, non-sensitive fields intact) nor logs (AC-RBAC-009.1); telemetry records carry `organization_id` and `trace_id`.

**Acceptance criteria:** writer covers the eight event types with actor, organization, target, result and correlation id — satisfied; audit failure surfaces — satisfied; secrets never recorded or logged — satisfied; resolved organization and correlation id attached to structured logs — satisfied. Checkbox was held at `[ ]`; owner approved T5 on 2026-11-05 (D-042), so it is now `[x]`. B-008 remains documented and does not block this approval. No next task authorized.

### E.9 S01/T7 — Tenant revision 0031 and migration targeting (2026-11-05)

**Authorization and state:** owner acknowledged the T6 block and explicitly authorized T7 only (D-044); dependencies: T1 `APPROVED` (D-033). State `AUTHORIZED` → `IN_PROGRESS` → `AWAITING_OWNER_APPROVAL` → `APPROVED` (owner formal approval 2026-11-05, D-046); checkbox `[x]`; T6 authorized separately; T8+ not authorized.

**Git before/after:** branch `feature/s01-identidad-tenant-rbac`, HEAD `c9b74ae200dfcd2964ab8f10fa11d878eef0a9b4`; pre-existing working-tree changes preserved. T7 added `backend/alembic/versions/0031_equipos_account_id.py`, `backend/app/revision.py` (`EXPECTED_TENANT_REVISION = "0031"`) and `backend/tests/test_migracion_0031.py` (7 tests); modified `backend/alembic/env.py` (`-x tenant_url=` with fallback to `DATABASE_URL`); head-bump maintenance: `backend/tests/test_migracion_0028.py` (current-head assertion 0030→0031) and `backend/tests/test_migracion_control.py` (`_TENANT_HEAD = "0031"`). No commit or branch was created.

**Delivered:** revision 0031 is purely additive — `equipos_integrantes.account_id uuid NULL` plus non-unique index `ix_equipos_integrantes_account_id`; the legacy `usuario` column and the unique `(equipo_id, usuario)` constraint stay; nothing is dropped and the downgrade removes only the column and its index, restoring the exact 0030 schema (REQ-MIGR-009/010, REQ-RBAC-007). The tenant chain head is now 0031; the real `p2` remains untouched at revision 0030 without the new column (verified).

**Verification:**

| Command | Result |
|---|---|
| `.venv/bin/python -m pytest tests/test_migracion_0031.py -q` | PASS — 7 tests in 23.68 s |
| `.venv/bin/python -m pytest tests/test_migracion_0028.py tests/test_migracion_control.py -q` (head-bump re-run) | PASS — 19 tests in 74.88 s |
| `.venv/bin/python -m pytest tests/ -q` | PASS — 801 tests in 345.10 s |
| `.venv/bin/python -m pytest sql_tests/ -q` | PASS — 50 tests in 5.59 s (unchanged) |
| `.venv/bin/python -m mypy app/ tests/` | FAIL — same 8 pre-existing errors (126 files checked) |

Coverage: 0030→0031 adds only the column and index with ledger triggers still enabled; downgrade restores 0030 preserving existing `equipos_integrantes` rows; round trip 0030→0031→0030→0031 keeps data; static scan of the revision file contains no `DROP TABLE`, `TRUNCATE` or `DISABLE TRIGGER` (AC-MIGR-009.1); schema-equivalence head vs 0030 differs exactly by `equipos_integrantes.account_id` and `ix_equipos_integrantes_account_id` across tables, columns, constraints, indexes, triggers, functions and views (AC-MIGR-010.1); `env.py` honors `-x tenant_url=` on an isolated temporary cluster (target database migrated while the env-var database stayed untouched) and falls back to `DATABASE_URL`; `EXPECTED_TENANT_REVISION == "0031"`.

**Acceptance criteria:** additive nullable `account_id uuid` + index with clean downgrade — satisfied; `env.py` `-x tenant_url=` with `DATABASE_URL` fallback — satisfied; expected revision constant equals 0031 — satisfied; fresh head schema equals the legacy schema plus 0031 — satisfied; static scan clean — satisfied; `sql_tests` unchanged — satisfied. Checkbox was held at `[ ]`; owner approved T7 on 2026-11-05 (D-046), accepting the migration, data/trigger preservation, reversibility and results, so it is now `[x]`. B-008 remains documented and does not block. No next task authorized.

### E.10 S01/T6 — Isolated test environment (control + two tenants) (2026-11-05)

**Authorization and state:** owner approved T7 and explicitly authorized T6 only, now with dependencies T4 `APPROVED` (D-040) and T7 `APPROVED` (D-046) (D-046). State `AUTHORIZED` → `IN_PROGRESS` → `AWAITING_OWNER_APPROVAL` → `APPROVED` (owner formal approval 2026-11-05, D-048); checkbox `[x]`; session closed; T8+ not authorized.

**Git before/after:** branch `feature/s01-identidad-tenant-rbac`, HEAD `c9b74ae200dfcd2964ab8f10fa11d878eef0a9b4`; pre-existing working-tree changes preserved. T6 added `backend/tests/helpers/entorno_aislado.py`, `backend/tests/test_entorno_aislado.py` (2 tests) and the fixtures `entorno_aislado`, `control_session`, `tenant_a_session`, `tenant_b_session` in `backend/tests/conftest.py`. No commit or branch created.

**Controlled administrative procedure (B-010):** an ephemeral PostgreSQL cluster is started with `initdb`/`pg_ctl` (superuser belongs only to the temporary cluster; trust auth restricted to a private local socket under `/tmp/opencode`). One template per chain is migrated exactly once — `dms_ctl_tpl` with `alembic_control` head `0001`, `dms_t_tpl` with the tenant chain head `0031` — marked `IS_TEMPLATE`, then cloned with `CREATE DATABASE … TEMPLATE` into `dms_ctl_test`, `dms_t_a_test`, `dms_t_b_test`. The same operational identifiers are seeded in A and B (`secciones`, `equipos`, `catalogo_materiales` with identical names/codes), and the fixtures yield a control session plus the two tenant sessions. At session end the cluster is stopped and deleted. The real cluster is untouched: no `dms_*` databases were created, `p2admin` still lacks CREATEDB/CREATEROLE, and no application runtime role received grants; `p2` and `p2_test` do not exist in the isolated cluster. B-010 remains open only for later real-cluster role creation/provisioning (T8/T23/T24/T26), to be handled by an operator-controlled privileged procedure without granting permanent CREATEDB/CREATEROLE to runtime roles.

**Verification:**

| Command | Result |
|---|---|
| `.venv/bin/python -m pytest tests/test_entorno_aislado.py -q` | PASS — 2 tests in 5.16 s |
| `.venv/bin/python -m pytest tests/ -q` | PASS — 803 tests in 350.94 s |
| `.venv/bin/python -m pytest sql_tests/ -q` | PASS — 50 tests in 6.14 s |
| `.venv/bin/python -m mypy app/ tests/` | FAIL — same 8 pre-existing errors (128 files checked) |

Coverage (AC-ISO-001.1): `pg_database` shows `dms_ctl_test` plus the two distinct operational databases `dms_t_a_test`/`dms_t_b_test`, the two templates, and no `p2`/`p2_test`; control contains the eight control tables and no operational table, while each tenant contains its own operational tables and no control table; revisions are `0001` (control) and `0031` (tenants); the three fixtures report their own database identity; the overlapping seeded identifiers resolve inside each tenant, and a row inserted only in A is invisible to B.

**Acceptance criteria:** templates migrated once per chain and cloned into the three named databases — satisfied; fixtures yield control + two tenant sessions with overlapping seed identifiers — satisfied; `p2`/`p2_test` never used — satisfied; catalog test via `pg_database` with separate operational tables — satisfied; B-010 addressed without permanent CREATEDB/CREATEROLE — satisfied for T6. Checkbox was held at `[ ]`; owner approved T6 on 2026-11-05 (D-048), accepting the environment, databases, templates, separation, fixtures and results, so it is now `[x]`. B-008 and B-010 remain documented with their current status. No next task authorized.

### E.11 S01/T8 — Tenant runtime role and grant routine (2026-11-05)

**Authorization and state:** owner explicitly authorized T8 only; dependency T7 `APPROVED` (D-046). State `AUTHORIZED` → `IN_PROGRESS` → `AWAITING_OWNER_APPROVAL`; checkbox held at `[ ]` (D-049); T9+ not authorized.

**Git before/after:** branch `feature/s01-identidad-tenant-rbac`, HEAD `6325825` (clean before T8). T8 added `backend/app/provisioning/__init__.py`, `backend/app/provisioning/grants.py` and `backend/tests/test_grants_runtime.py`; no commit or branch created.

**Delivered:** one idempotent routine, `apply_tenant_runtime_grants`, operating on a privileged provisioning connection against the target tenant database. It creates or updates the runtime role with `LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS`, refuses a runtime role that owns databases, relations, functions or user schemas, and grants CONNECT only on its own database. Target privileges are USAGE on `public`, SELECT/INSERT/UPDATE/DELETE on tables, USAGE/SELECT on sequences and EXECUTE on functions; `auditoria_eventos`, `actas_reportes` and `actividades_reportes` keep only SELECT/INSERT and their append-only triggers are untouched. Default privileges cover future tables, sequences and functions. When `control_database`/`control_runtime_role` are supplied, the routine revokes PUBLIC CONNECT/TEMP on control and grants CONNECT only to the control owner and control runtime role; all peer `dms_*_rt` roles are explicitly revoked on the target and control databases. No role password, credential or secret is written.

**Verification (isolated T6 cluster; the standard pytest bootstrap still uses `p2_test`, while real `p2` is untouched):**

| Command | Result |
|---|---|
| `.venv/bin/python -m pytest tests/test_grants_runtime.py -q` | PASS — 7 tests in 6.05 s |
| `.venv/bin/python -m pytest tests/ -q` | PASS — 810 tests in 372.11 s |
| `.venv/bin/python -m pytest sql_tests/ -q` | PASS — 50 tests in 5.98 s |
| `.venv/bin/python -m mypy app/ tests/` | FAIL — same 8 pre-existing errors in 2 files (131 checked vs 128 in T6) |
| `.venv/bin/python -m mypy app/provisioning tests/test_grants_runtime.py` | PASS — 3 source files |

Coverage: identical matrix for a p2-named role (`dms_p2_rt`, database `dms_t_a_test`) and a new-tenant role (`dms_t_b_rt`, database `dms_t_b_test`); role attributes; own-database CONNECT only with actual cross-tenant and control connections denied (AC-PROV-005.1); ledger SELECT/INSERT only, UPDATE/DELETE/TRUNCATE/`DISABLE TRIGGER`/`DROP TRIGGER`/`session_replication_role` denied while the trigger still rejects owner UPDATE (AC-PROV-005.2, AC-RBAC-003.1); `CREATE DATABASE`/`CREATE ROLE`/`CREATE SCHEMA`/`CREATE TABLE`/`ALTER TABLE` denied (AC-PROV-009.1); future table/sequence/function default privileges work; second application is idempotent (`role_created=False`, one role). Real-cluster check after the run: `p2` remains at revision `0030`, no `dms_*_rt` role exists in the real cluster, and T8 created no role, database or ACL change outside the ephemeral cluster; the normal suite bootstrap migrated/truncated only `p2_test`.

**Acceptance criteria:** one grant routine for p2/new tenants — satisfied; least-privilege role attributes and own-database CONNECT only — satisfied; DML + EXECUTE, ledger INSERT/SELECT only, default privileges — satisfied; cross-tenant/control connection and provisioning denials — satisfied; privilege-denial and ledger tests — satisfied. Checkbox was held at `[ ]`; **APPROVED / CLOSED** by owner 2026-11-05, checkbox `[x]` (D-050). B-008 is unchanged; B-010 remains for the owner/operator-gated real-cluster application (T8 real role creation and T24/T26 cutover), including confirmation that revoking PUBLIC CONNECT/TEMP on `p2`/control breaks no other role. No next task authorized.

### E.12 S01/T9 — Authentication primitives (2026-11-05)

**Authorization and state:** owner approved T8 and explicitly authorized T9 only (D-050); dependencies T2 `APPROVED` (D-035), T3 `APPROVED` (D-038) and T5 `APPROVED` (D-042). State `AUTHORIZED` → `IN_PROGRESS` → `AWAITING_OWNER_APPROVAL`; checkbox held at `[ ]` (D-051); T10+ not authorized.

**Git before/after:** branch `feature/s01-identidad-tenant-rbac`, HEAD `6325825`; T9 added `backend/app/auth/` (`__init__.py`, `authentication.py`, `csrf.py`, `errors.py`, `passwords.py`, `sessions.py`, `throttle.py`, `tokens.py`) and `backend/tests/test_auth_primitives.py`; no commit or branch created.

**Delivered:** Argon2id hash/verify/rehash with 12–128 policy and dummy-hash timing equalization; opaque 32-byte session tokens with only SHA-256 stored; creation rotates a supplied prior token; validation enforces normal 30 min idle/8 h absolute and persistent 12 h/7 d, revocation and active account; single/account-wide revocation; per-session CSRF with hashed storage, rotation and `ALLOWED_ORIGINS` check; `authenticate_login` throttles from `security_audit` (5 failures/15 min per account, 20/15 min per source, 15 min lockout), audits success/denied/locked generically, and rehashes transparently. Cookie helper supplies `HttpOnly`, `SameSite=Strict`, path `/`, caller-supplied `Secure` and persistent max-age. Caller contract: the login caller must commit audit writes even when authentication raises; T16 owns HTTP mapping, cookie emission, `X-CSRF-Token`/Origin enforcement and principal loading.

**Verification (ephemeral control cluster; the standard pytest bootstrap still uses `p2_test`, real `p2` untouched):**

| Command | Result |
|---|---|
| `.venv/bin/python -m pytest tests/test_auth_primitives.py -q` | PASS — 11 tests in 7.30 s |
| `.venv/bin/python -m pytest tests/ -q` | PASS — 821 tests in 345.45 s |
| `.venv/bin/python -m pytest sql_tests/ -q` | PASS — 50 tests in 5.39 s |
| `.venv/bin/python -m mypy app/ tests/` | FAIL — same 8 pre-existing errors in 2 files (140 checked vs 131 in T8) |
| `.venv/bin/python -m mypy app/auth tests/test_auth_primitives.py` | PASS — 9 source files |

Coverage: AC-AUTHN-002.1, AC-AUTHN-003.1/013.1, AC-AUTHN-004.1/.3/.4, AC-AUTHN-005.1/.2, AC-AUTHN-006.1, AC-AUTHN-007.1 and AC-AUTHN-012.1. Session/CSRF tokens and passwords are absent from rows, audit details and logs; only hashes are stored.

**Acceptance criteria:** hashing/verification/rehash, session creation/rotation/hash-only storage, lifetime/revocation/inactive validation, CSRF, throttling from `security_audit`, and generic audited failures — satisfied. Checkbox was held at `[ ]`; **APPROVED / CLOSED** by owner 2026-11-05, checkbox `[x]` (D-052). No new limitation; B-008 is unchanged and B-003/B-009/B-010 keep their current status. T10 was separately authorized only.

### E.13 S01/T10 — TOTP primitives (2026-11-05)

**Authorization and state:** owner approved T9 and explicitly authorized T10 only (D-052); dependencies T3 `APPROVED` (D-038) and T5 `APPROVED` (D-042). State `AUTHORIZED` → `IN_PROGRESS` → `AWAITING_OWNER_APPROVAL`; checkbox held at `[ ]` (D-053); T11+ not authorized.

**Git before/after:** branch `feature/s01-identidad-tenant-rbac`, HEAD `6325825`; T10 added `backend/app/auth/totp.py` and `backend/tests/test_totp_primitives.py`, with additive MFA error classes/exports in `backend/app/auth/errors.py` and `backend/app/auth/__init__.py`; no commit or branch created.

**Delivered:** entirely offline TOTP. `enroll_totp` generates a local `pyotp` secret, encrypts it with `MultiFernet` over `P2_MFA_ENCRYPTION_KEY(S)`, stores only the encrypted value, resets `totp_last_step`, audits without the secret and returns the secret/provisioning URI once. `verify_totp` uses 30-second steps with ±1 tolerance, atomically advances `accounts.totp_last_step` (replay rejected across sessions), increments the per-session failure counter, closes the challenge at 5 failures, blocks after 3 closed challenges in 15 min for 15 min, resets failures and opens a 5-minute elevation on success; `require_elevation`/`elevation_is_valid` expose the T16 check. MFA failures are generic and audited as `denied`/`closed`/`locked` without code or secret. No external identity provider, cloud service, Internet or remote API is used; the flow remains compatible with a future HTTPS deployment without implementing it. Environment restriction: in development T3 may generate an ephemeral MFA key when `P2_MFA_ENCRYPTION_KEY` is absent, so TOTP secrets enrolled in that mode are intentionally not durable across process restarts; a stable development key is required for persistent localhost TOTP, and production still refuses to start without the key.

**Verification (ephemeral control cluster; standard pytest bootstrap uses only `p2_test`; real `p2` untouched):**

| Command | Result |
|---|---|
| `.venv/bin/python -m pytest tests/test_totp_primitives.py -q` | PASS — 6 tests in 3.48 s |
| `.venv/bin/python -m pytest tests/ -q` | PASS — 827 tests in 361.82 s |
| `.venv/bin/python -m pytest sql_tests/ -q` | PASS — 50 tests in 5.86 s |
| `.venv/bin/python -m mypy app/ tests/` | FAIL — same 8 pre-existing errors in 2 files (142 checked vs 140 in T9) |
| `.venv/bin/python -m mypy app/auth tests/test_totp_primitives.py` | PASS — 10 source files |

Coverage: AC-AUTHN-009.1/.2 (elevation required/granted/expired), AC-AUTHN-009.3 (replay), AC-AUTHN-009.4 (5 failures close the challenge), AC-AUTHN-014.1 (secret encrypted and never exposed after enrollment), plus the 3-closed-challenge block and unenrolled-account rejection.

**Acceptance criteria:** encrypted enrollment, 30 s/±1 verification, replay rejection, 5-failure closure, 5-minute elevation and secret non-exposure — satisfied. Checkbox was held at `[ ]`; **APPROVED / CLOSED** by owner 2026-11-05, checkbox `[x]` (D-054). The owner confirmed offline-first/localhost and required a persistent, securely managed `P2_MFA_ENCRYPTION_KEY` before durable MFA enrollments; development ephemeral keys are not suitable for persistent installations. B-003/B-008/B-009/B-010 keep their current status; T11 remains unauthorized. T16 owns the HTTP `/auth/totp/verify` contract and T12 the CLI activation/recovery.

### E.14 S01/T11 — Provisioning service core (2026-11-06)

**Authorization and state:** owner authorized exclusively T11 (the initial instruction used the placeholder `T[N]`; the owner clarified it as T11). Dependencies T6 `APPROVED` (D-048), T8 `APPROVED` (D-050) and T5 `APPROVED` (D-042). State `AUTHORIZED` → `IN_PROGRESS` → `AWAITING_OWNER_APPROVAL`; checkbox held at `[ ]` (D-055); T12+ not authorized.

**Git before/after:** branch `feature/s01-identidad-tenant-rbac`, HEAD `988a53961d517f59c19e97dfecdda0962a337468`. T11 added `backend/app/provisioning/service.py` and `backend/tests/test_provisioning_service.py` (6 tests), and modified `backend/app/control/audit.py` only to add `write_security_event_sync` (same validation/redaction and `security_audit` contract as T5; no existing behavior changed). No commit or branch created.

**Delivered:** one shared, synchronous provisioning service (`provision_tenant`) for the future CLI (T12) and panel runner (T19): validates the request; registers or resumes the organization in `dms_control`; creates `dms_<slug>_own` (NOLOGIN owner) and `dms_<slug>_rt` (runtime) role; creates `dms_<slug>` owned by the owner role (`template0`); applies the tenant chain as the owner via `PGOPTIONS=-c role=…`; applies the T8 grant routine (control-DB hardening included when `dms_control_rt` is supplied); verifies technical metadata through `dms_verify` (NOLOGIN with CONNECT, USAGE and SELECT only on `alembic_version`); registers exactly one inactive OA with no password/TOTP/credential; and only then marks the organization `PENDING_ADMIN_ACTIVATION` (never `ACTIVE`). Each step is audited in `security_audit` (actor, organization, target, correlation, redacted details); a failure sets `FAILED` + `failed_step`, retains the database/roles and audits the failed step; retry from `FAILED` returns to `PROVISIONING` and converges without duplicates; re-running a pending/active tenant performs no provisioning and emits an `idempotent` audit event; the module contains no `DROP DATABASE`, `DROP ROLE` or `TRUNCATE`.

**Verification (isolated T6 cluster: ephemeral `initdb`/`pg_ctl`, private socket, torn down; real `p2` untouched; the standard pytest bootstrap still uses only `p2_test`):**

| Command | Result |
|---|---|
| `.venv/bin/python -m pytest tests/test_provisioning_service.py -q` | PASS — 6 tests in 15.51 s |
| `.venv/bin/python -m pytest tests/ -q` | PASS — 833 tests in 409.59 s |
| `.venv/bin/python -m pytest sql_tests/ -q` | PASS — 50 tests in 5.90 s |
| `.venv/bin/python -m mypy app/ tests/` | FAIL — same 8 pre-existing errors in 2 files (144 checked vs 142 in T10) |
| `.venv/bin/python -m mypy app/provisioning/service.py app/control/audit.py tests/test_provisioning_service.py` | PASS — 3 source files |

Coverage: AC-PROV-004.1 (failures injected in turn at each step: `roles`, `database`, `migrations`, `grants`, `verification`, `first_oa`, `activation`; every failure left `FAILED` + `failed_step`, and the created database/roles were retained), AC-PROV-004.2 (technical success ⇒ `PENDING_ADMIN_ACTIVATION`, never `ACTIVE`; one inactive OA with NULL password/TOTP), AC-PROV-006.1/.2 and AC-PROV-003.1 (no destructive statements; retry/rerun leaves exactly one database, role set, organization row and OA), AC-PROV-012.1/.2 (with an operational row present, `dms_verify` gets `InsufficientPrivilege` on `secciones` and no SELECT on any operational table; the verification result and audit contain only database/schema/revision/state/checks), AC-TENANT-002.1/.3 (two provisioned tenants in distinct databases, each with independent tables and catalogs). Tables created by the chain are owned by `dms_<slug>_own`, confirming the owner-role migration. No secret or connection string appears in audit rows.

**Acceptance criteria:** database and roles per slug, owner-role tenant chain, grants, metadata-only verification, pending first OA without credentials, `PENDING_ADMIN_ACTIVATION`, FAILED + failed_step with retained resources, convergent retry, no automatic drops and per-step audit — satisfied. Checkbox was held at `[ ]`; **APPROVED / CLOSED** by owner 2026-11-06, checkbox `[x]` (D-056). The provisioning service, isolated database creation, grants integration, metadata-only verification, first-OA registration, lifecycle transitions, idempotent retry, failure retention and evidence were accepted; B-003/B-008/B-009/B-010 remain documented; offline-first localhost and the separation between privileged provisioning and application runtime must be preserved. B-008 remains the same pre-existing mypy debt; B-010 still requires an operator-controlled privileged path for real-cluster provisioning (T23/T24/T26) and the control runtime role is created by T12 `init-control`. No frontend file was modified (Vitest not re-run for T11). T12 was separately authorized only.

### E.15 S01/T12 — Local CLI: bootstrap, activation and recovery (2026-11-06)

**Authorization and state:** owner formally approved T11 (D-056) and explicitly authorized T12 only. Dependencies T9 `APPROVED` (D-052), T10 `APPROVED` (D-054) and T11 `APPROVED` (D-056). State `AUTHORIZED` → `IN_PROGRESS` → `AWAITING_OWNER_APPROVAL`; checkbox held at `[ ]` (D-057); T13+ not authorized.

**Git before/after:** branch `feature/s01-identidad-tenant-rbac`, HEAD `988a53961d517f59c19e97dfecdda0962a337468`. T12 added `backend/app/provisioning/cli.py`, `backend/app/provisioning/__main__.py` and `backend/tests/test_provisioning_cli.py` (5 tests), with additive reusable TOTP helpers in `backend/app/auth/totp.py` (`new_totp_secret`, `encrypt_totp_secret`, `verify_totp_code`) preserving the T10 30 s/±1/replay semantics. No commit or branch created.

**Delivered:** local operator CLI (`python -m app.provisioning`) with `init-control`, `create-platform-admin`, `activate-org-admin` and `recover-admin`. `init-control` creates the control database if absent (`template0`), creates/validates `dms_control_rt` (LOGIN, no CREATEDB/CREATEROLE/SUPERUSER) before migrating, applies the control chain, is idempotent, reasserts `security_audit` INSERT/SELECT only and audits the OS user and target. `create-platform-admin` refuses when a PA already exists or the login is taken, reads the password with hidden `getpass`, enforces the 12–128 Argon2id policy, enrolls offline TOTP showing the secret once and confirming a valid code, stores only the hash/encrypted secret and audits success or denial without secrets; concurrent bootstraps are serialized with an advisory lock. `activate-org-admin` requires one inactive first OA and `PENDING_ADMIN_ACTIVATION`, reads the password hidden, enrolls/confirms TOTP, atomically activates the account and moves the organization to `ACTIVE`, and refuses a second activation or credential overwrite with an audit. `recover-admin` accepts PA/OA only, requires local authorization by typing the target login, revokes all sessions, replaces the password and TOTP enrollment with a newly confirmed secret in one transaction, reactivates the account and audits the OS user, target and revoked-session count without any secret. No default password, demo account or embedded credential exists; the CLI is not imported by the web app and no route exposes bootstrap/activation/recovery.

**Verification (isolated ephemeral cluster; real `p2` untouched; standard pytest bootstrap uses only `p2_test`):**

| Command | Result |
|---|---|
| `.venv/bin/python -m pytest tests/test_provisioning_cli.py -q` | PASS — 5 tests in 8.16 s |
| `.venv/bin/python -m pytest tests/ -q` | PASS — 838 tests in 389.37 s |
| `.venv/bin/python -m pytest sql_tests/ -q` | PASS — 50 tests in 5.78 s |
| `.venv/bin/python -m mypy app/ tests/` | FAIL — same 8 pre-existing errors in 2 files (147 checked vs 144 in T11) |
| `.venv/bin/python -m mypy app/provisioning/cli.py app/provisioning/__main__.py app/auth/totp.py tests/test_provisioning_cli.py` | PASS — 4 source files |

Coverage: AC-AUTHN-011.1 (zero accounts in the control baseline; no `Demo123!`/default credential; Argon2id and encrypted TOTP; secret displayed once), AC-AUTHN-011.2 (second bootstrap refused, no identity created, denial audited), AC-PROV-011.1/.3/.4 (pending OA without credentials; invalid TOTP leaves the state unchanged; valid TOTP activates account and tenant; re-run refuses overwrite), AC-AUTHN-014.2 (wrong local authorization refused; correct recovery revokes the session, invalidates old password/TOTP, installs new credentials and audits without secrets), AC-AUTHN-014.3/AC-PROV-011.2 (static absence of web/panel routes) and offline-TOTP/no-network-import checks.

**Acceptance criteria:** four commands work; bootstrap refuses repetition and creates no demo/default identity; activation uses hidden input, shows/confirms TOTP once, moves the tenant to `ACTIVE` and refuses overwrite; recovery revokes sessions, invalidates password/TOTP, forces re-enrollment and audits operator/target without secrets; no web path — satisfied. Checkbox was held at `[ ]`; **APPROVED / CLOSED** by owner 2026-11-06, checkbox `[x]` (D-058). The local control bootstrap, PA creation, OA activation, administrative recovery, offline TOTP integration, security auditing and reported results were accepted; offline-first operation without external authentication services or Internet dependencies must be preserved; B-003/B-008/B-009/B-010 remain documented and unchanged; privileged real-cluster operations remain operator-controlled. Full server-side denial of web/panel activation/recovery is owned by T16/T21. No frontend file was modified (Vitest not re-run for T12). T13 was separately authorized only.

### E.16 S01/T13 — Migration runner, manifest and backup scripts (2026-11-06)

**Authorization and state:** owner formally approved T12 (D-058) and explicitly authorized T13 only. Dependencies T4 `APPROVED` (D-040), T7 `APPROVED` (D-046) and T11 `APPROVED` (D-056). State `AUTHORIZED` → `IN_PROGRESS` → `AWAITING_OWNER_APPROVAL`; checkbox held at `[ ]` (D-059); T14+ not authorized.

**Git before/after:** branch `feature/s01-identidad-tenant-rbac`, HEAD `988a53961d517f59c19e97dfecdda0962a337468`. T13 added `backend/app/provisioning/migrate.py`, `backend/scripts/backup.sh`, `backend/scripts/restore_drill.sh` and `backend/tests/test_provisioning_migrate.py` (5 tests), plus the `migrate` subcommand in `backend/app/provisioning/cli.py`. No commit or branch created.

**Delivered:** one shared `run_migrations` runner reads the control and tenant Alembic heads/known revisions, applies the control chain first, then each registered tenant (or only `--tenant <slug>`) and writes one independent `migration_manifest` row per database (`rollout`, `from_revision`, `to_revision`, `dry_run`, `outcome`, sanitized `error`). `--dry-run` executes no migration, leaves schemas/data untouched and records `planned` rows only. A success is verified against the chain head and recorded at the new revision; a failure is recorded as `failed` at its resulting previous revision without altering other tenants' rows; an unknown revision is recorded as `blocked` and left untouched while the other tenants continue. `backup.sh` creates separate `pg_dump -Fc` archives for the control database and every registered tenant, emits no URL/credential, and writes `SHA256SUMS`. `restore_drill.sh` restores a tenant or control dump into a new isolated database, compares every public table by count + ordered hash against the source, leaves other databases unchanged, keeps the drill database for evidence and only drops it with explicit `--drop`. Both scripts are executable and `bash -n` clean.

**Verification (isolated ephemeral cluster; real `p2` untouched; standard pytest bootstrap uses only `p2_test`):**

| Command | Result |
|---|---|
| `.venv/bin/python -m pytest tests/test_provisioning_migrate.py -q` | PASS — 5 tests in 21.60 s |
| `.venv/bin/python -m pytest tests/ -q` | PASS — 843 tests in 388.91 s |
| `.venv/bin/python -m pytest sql_tests/ -q` | PASS — 50 tests in 5.56 s |
| `.venv/bin/python -m mypy app/ tests/` | FAIL — same 8 pre-existing errors in 2 files (149 checked vs 147 in T12) |
| `.venv/bin/python -m mypy app/provisioning/migrate.py app/provisioning/cli.py tests/test_provisioning_migrate.py` | PASS — 3 source files |
| `bash -n backend/scripts/backup.sh backend/scripts/restore_drill.sh` | PASS |

Coverage: AC-MIGR-002.1/003.* (dry run records `planned`, no schema/data change; real run manifest rows; control first), AC-MIGR-003.1 (A succeeds / B fails, independent rows, A not invalidated, B revision/data preserved), AC-MIGR-004.2 (unexpected revision blocks only its tenant), tenant-scoped migration, AC-MIGR-008.1/.2/.3 (tenant and control restore drills PASS with equal fingerprints; other tenant untouched; no plaintext password/TOTP secret in restored control data; tenant DBs contain no credential columns), and AC-MIGR-009.1 (no destructive step; the drill drops only its own database and only with explicit `--drop`).

**Acceptance criteria:** control-first manifest runner, per-database independent results, dry run, failure containment, unexpected-revision blocking, per-database `pg_dump -Fc`, isolated tenant/control restore drills with equal data, and credential-free operational backups — satisfied. Checkbox was held at `[ ]`; **APPROVED / CLOSED** by owner 2026-11-06, checkbox `[x]` (D-060). The independent control/tenant migration runner, manifest, dry-run, failure isolation, PostgreSQL backups, isolated restore drills and reported results were accepted; B-003/B-008/B-009/B-010 remain documented and unchanged; offline-first architecture, tenant database isolation, migration compatibility and operational data must be preserved. Real-cluster migrations/backups remain operator-controlled (B-010). The runner assumes `init-control` has initialized the control database and accepts `owner_roles` overrides for adopted tenants (T24). No frontend file was modified (Vitest not re-run for T13). T14 was separately authorized only.

### E.17 S01/T14 — Tenant resolver, engine cache and tenant session (2026-11-06)

**Authorization and state:** owner formally approved T13 (D-060) and explicitly authorized T14 only. Dependencies T5 `APPROVED` (D-042), T6 `APPROVED` (D-048) and T7 `APPROVED` (D-046). State `AUTHORIZED` → `IN_PROGRESS` → `AWAITING_OWNER_APPROVAL`; checkbox held at `[ ]` (D-061); T15+ not authorized.

**Git before/after:** branch `feature/s01-identidad-tenant-rbac`, HEAD `988a53961d517f59c19e97dfecdda0962a337468`. T14 added `backend/app/tenancy/` (`__init__.py`, `errors.py`, `models.py`, `secrets.py`, `cache.py`, `resolver.py`) and `backend/tests/test_tenancy_routing.py` (9 tests); added pool settings to `backend/app/config.py` and `backend/.env.example`; added `get_session_factory` to `backend/app/db.py`; and made a minimal compatibility adjustment in `backend/app/security.py` so the legacy X-Actor path keeps its session factory until T16 while no module imports `app.db.SessionLocal`/`engine`. No commit or branch created.

**Delivered:** `TenantResolver` resolves the tenant exclusively from `principal.organization_id` (no client database/URL/schema selector), requires an ACTIVE registry row, reads `P2_TENANT_SECRETS_FILE` (`{slug: password}`, mode 0600), and obtains a cached engine. `TenantEngineCache` creates one async engine per organization with configurable `pool_size`, `max_overflow`, `pool_recycle`, `pool_timeout`, LRU `engine_cache_size` and global limit; the cache fingerprint covers database, host, port, runtime role, state, `updated_at` and the secret hash, so state, credential or location changes dispose the previous engine and pool. `tenant_session` verifies `EXPECTED_TENANT_REVISION` on a metadata query before yielding, sets/resets the organization telemetry context, and maps failures to safe errors: 403 for missing context/mapping/non-ACTIVE, 503 for control outage, unreachable tenant, missing/insecure secret or unexpected revision. No default database exists. The static scan confirms no `app/` module imports `app.db.SessionLocal`/`engine` outside `db.py`. `get_tenant_session` is the single entry point for routes, reports and background jobs (wired to HTTP in T16); the transitional X-Actor path uses a factory getter and is scheduled for removal with `X-Actor`.

**Verification (isolated ephemeral cluster; real `p2` untouched):**

| Command | Result |
|---|---|
| `.venv/bin/python -m pytest tests/test_tenancy_routing.py -q` | PASS — 9 tests in 7.02 s |
| `.venv/bin/python -m pytest tests/ -q` | PASS — 852 tests in 398.07 s |
| `.venv/bin/python -m pytest sql_tests/ -q` | PASS — 50 tests in 5.27 s |
| `.venv/bin/python -m mypy app/ tests/` | FAIL — same 8 pre-existing errors in 2 files (156 checked vs 149 in T13) |
| `.venv/bin/python -m mypy app/tenancy app/security.py app/db.py app/config.py tests/test_tenancy_routing.py` | PASS |

Coverage: AC-ROUTE-001.1 (forged tenant/database attributes ignored), AC-ROUTE-002.1/004.1/004.2 (non-ACTIVE states, missing mapping, PA context, control outage, unreachable tenant, unexpected revision and missing/insecure secret fail closed without a tenant engine), AC-ROUTE-003.1/.2 (20 concurrent A/B requests and sequential pooled reuse remain isolated), AC-ROUTE-007.1 (SUSPENDED releases the engine; credential/location changes dispose and recreate), AC-ROUTE-010.1 (per-tenant pool exhaustion returns 503 while B keeps its own pool; global limit derived from settings), AC-TENANT-004.1 (B movement invisible from A), AC-ROUTE-009.1 (B report marker/link invisible from A) and the static no-default-engine scan. The only existing-test adjustments are monkeypatch targets in `test_actor_header.py`/`test_referencia.py` pointing at the new session-factory getter; all assertions are preserved.

**Acceptance criteria:** tenant selected only from the principal; engines cached and disposed on state/credential/location change; per-tenant/global limits from settings; fail-closed 403/503 with no fallback; same resolver for report/execution paths; no `app/` import of the legacy engine outside `db.py` — satisfied at the resolver level. Checkbox was held at `[ ]`; **APPROVED / CLOSED** by owner 2026-11-06, checkbox `[x]` (D-062). The tenant resolver, authenticated organization-based routing, isolated connection pools, cache invalidation, revision validation, fail-closed behavior and reported results were accepted; B-003/B-008/B-009/B-010 remain documented; offline-first localhost, strict tenant isolation and least-privilege PostgreSQL access must be preserved; the temporary legacy X-Actor compatibility must not become an alternative authentication path and its definitive removal remains T16. HTTP binding of `get_session` to the resolver remains T16 as planned; the legacy X-Actor session-factory getter is transitional and is removed with `X-Actor`. Real-cluster credentials/pools remain operator-controlled (B-010). No frontend file was modified (Vitest not re-run for T14). T15 was separately authorized only.

### E.18 S01/T15 — Permission data module (2026-11-06)

**Authorization and state:** owner formally approved T14 (D-062) and explicitly authorized T15 only. Dependency T4 `APPROVED` (D-040). State `AUTHORIZED` → `IN_PROGRESS` → `AWAITING_OWNER_APPROVAL`; checkbox held at `[ ]` (D-063); T16+ not authorized.

**Git before/after:** branch `feature/s01-identidad-tenant-rbac`, HEAD `988a53961d517f59c19e97dfecdda0962a337468`. T15 added `backend/app/auth/permissions.py` and `backend/tests/test_permissions_matrix.py` (4 tests). No commit or branch created.

**Delivered:** the approved Annex A-v4 as code data: 24 permission codes; fixed PA (`plataforma.admin`, `auditoria_central.ver`) and OA (22 whole-tenant permissions, no platform/central-audit access) sets; SZ initial (6 Q5 values + catalog «Ver») and ceiling (adds General/FO read-only, transfers, consumption-write, activities-create); TC initial (8 Q5 values + catalog «Ver») and ceiling (adds General/FO read-only); `ROLE_DEFAULT/INITIAL/CEILING_PERMISSIONS`; `ROUTE_PERMISSIONS` for all 41 currently registered route/method pairs (with “any of” semantics on the inventory/fiber reads); `PUBLIC_ROUTES` limited to `POST /api/v1/auth/login` and `GET /api/v1/health`; and helpers `permissions_for_role`, `ceiling_for_role`, `effective_permissions` (fixed PA/OA; SZ/TC initial + grants within ceiling), `route_permissions` and `is_public_route`. No handler, inventory invariant, tenant resolver or database behavior changed.

**Verification:**

| Command | Result |
|---|---|
| `.venv/bin/python -m pytest tests/test_permissions_matrix.py -q` | PASS — 4 tests in 1.91 s |
| `.venv/bin/python -m pytest tests/ -q` | PASS — 856 tests in 403.01 s |
| `.venv/bin/python -m pytest sql_tests/ -q` | PASS — 50 tests in 5.63 s |
| `.venv/bin/python -m mypy app/ tests/` | FAIL — same 8 pre-existing errors in 2 files (158 checked vs 156 in T14) |
| `.venv/bin/python -m mypy app/auth/permissions.py tests/test_permissions_matrix.py` | PASS |

Coverage: the matrix test parses Annex A-v4 §12.1 and the §12.2 register directly from `spec.md`, verifies all 28 permission rows plus the denied R29–R31 rows, the fixed PA/OA sets, the 7 SZ and 9 TC initial register entries, the ceilings (including General/FO read-only for both SZ and TC), the 24-code integrity and `effective_permissions` ceiling behavior. The route-inventory test reads the real OpenAPI inventory (41 route/method pairs) and requires every route to be in `ROUTE_PERMISSIONS` or `PUBLIC_ROUTES`, with no stale rules and no invalid permission codes (AC-RBAC-006.1).

**Acceptance criteria:** permission codes, role defaults, SZ/TC initial sets (Q5 + catalog «Ver»), ceilings and `ROUTE_PERMISSIONS` for every registered route exist as data; matrix-vs-Annex test passes; real route inventory is fully covered; seeded defaults equal the register — satisfied. Checkbox was held at `[ ]`; **APPROVED / CLOSED** by owner 2026-11-06, checkbox `[x]` (D-064). The approved permission codes, role defaults, configurable visibility ceilings, route permission inventory, deny-by-default helpers and reported results were accepted; B-003/B-008/B-009/B-010 remain documented. Future `/auth`, `/usuarios`, `/permisos`, `/organizacion` and `/plataforma` routes remain owned by T16/T18/T19; T16 extended `AUTHENTICATED_ROUTES` and the inventory test for its auth routes. No frontend file was modified (Vitest not re-run for T15). T16 was separately authorized only.

### E.19 S01/T16 — Principal, authorization and `/auth` endpoints; retire `X-Actor` (2026-11-06)

**Authorization and state:** owner formally approved T15 (D-064) and explicitly authorized T16 only. Dependencies T9 `APPROVED` (D-052), T10 `APPROVED` (D-054), T14 `APPROVED` (D-062) and T15 `APPROVED` (D-064). State `AUTHORIZED` → `IN_PROGRESS` → `AWAITING_OWNER_APPROVAL`; checkbox held at `[ ]` (D-065); T17+ not authorized.

**Git before/after:** branch `feature/s01-identidad-tenant-rbac`, HEAD `988a53961d517f59c19e97dfecdda0962a337468`. T16 added `backend/app/auth/principal.py`, `backend/app/auth/router.py`, `backend/app/schemas/auth.py` and `backend/tests/test_auth_http.py` (12 tests); rewrote `backend/app/security.py`, `backend/app/db.py` and `backend/app/main.py`; extended `backend/app/auth/permissions.py` (`AUTHENTICATED_ROUTES`, `ROUTE_MFA`), `backend/app/tenancy/resolver.py` (`get_tenant_resolver`) and the T15 route-inventory test for the new auth routes. No commit or branch created.

**Delivered:** fully offline local authentication integrated into HTTP. `POST /auth/login` verifies Argon2id against the control DB, resolves the account organization from the control DB without any client selector, issues an opaque HttpOnly/SameSite=Strict session cookie (Secure in production) and returns account/role/organization/permissions/CSRF/mfa_enrolled; invalid credentials are generic and open no tenant connection. `/auth/me` rotates and returns the CSRF token; `/auth/logout` revokes the session; `/auth/totp/verify` opens the five-minute elevation; `/health` is public. `get_principal` validates the server-side session (revocation, idle/absolute expiry, active account, ACTIVE organization), enforces `X-CSRF-Token` and `Origin` on non-GET and does not open a tenant connection. `authorize` is a router-level dependency on the 14 operational routers: `ROUTE_PERMISSIONS` lookup with absent = 403, principal permission check and `ROUTE_MFA` elevation flag. `get_current_actor` is principal-backed (`es_admin` for OA); `get_session` uses `TenantResolver` only from `principal.organization_id` and denies PA. `X-Actor`, `ActorHeader` and the legacy header path are gone; spoofed `X-Actor`, tenant/database headers, query/path selectors are ignored or denied. CORS allows `X-CSRF-Token` and not `X-Actor`; docs/OpenAPI are enabled only in development; 401/403/429/503 handlers are registered.

**Verification:**

| Command | Result |
|---|---|
| `.venv/bin/python -m pytest tests/test_auth_http.py -q` | PASS — 12 tests in 7.97 s |
| `.venv/bin/python -m pytest` (T9/T10/T11/T12/T13/T14/T15/T16 + control/migration/grants suites) | PASS — 87 tests in 141.88 s |
| `.venv/bin/python -m pytest sql_tests/ -q` | PASS — 50 tests in 5.53 s |
| `.venv/bin/python -m mypy app/` | PASS — 94 source files |
| `.venv/bin/python -m mypy app/ tests/` | FAIL — 9 errors in 3 files: the same 8 pre-existing B-008 errors plus `test_actor_header.py` referencing the intentionally removed `ActorHeader`/`get_session_factory` (T20 migration) |
| `.venv/bin/python -m pytest tests/ -q` | 522 failed, 333 passed, 13 errors in 414.45 s — expected pre-T16 API suites still authenticating with `X-Actor` (now 401), the old CORS test expecting `X-Actor`, and the old frozen OpenAPI contract; these are the migration scope of T20/T25, not T16 functional defects |

Coverage: AC-AUTHN-001.1/.2 (login/me/cookie, invalid login generic and no tenant), AC-AUTHN-008.1/.2 (spoofed X-Actor ignored; every non-public route 401 without session), AC-AUTHN-012 (CSRF/Origin and rotation), AC-AUTHN-006 (logout replay), AC-AUTHN-009 (HTTP TOTP elevation), AC-RBAC-006.2 (permission + tenant-scoped General data), AC-ROUTE-001.1 (forged tenant selectors ignored), AC-ROUTE-002.1/004.1 (non-active tenant and control outage fail closed), plus `authorize` default-deny/MFA unit coverage and CORS `X-CSRF-Token`/no `X-Actor`.

**Acceptance criteria:** `get_principal`, `authorize` with default deny and MFA flag, new `get_current_actor`/`get_session`, `/auth/login|logout|me|totp/verify` and `/health`, X-Actor removal, development-only docs/OpenAPI and CORS `X-CSRF-Token` are implemented; the mandatory HTTP authentication/authorization/isolation tests pass — satisfied. Checkbox was held at `[ ]`; **AWAITING OWNER APPROVAL** (D-065). No external identity provider, cloud API or Internet dependency was introduced; authentication remains offline/local. Existing handlers are unchanged except for dependency wiring. The legacy `X-Actor` test fixtures and the frozen OpenAPI contract remain to be migrated by T20/T25; Unit scope replacement remains T17. B-003/B-008/B-009/B-010 remain documented; real-cluster operations remain operator-controlled (B-010). No frontend file was modified (Vitest not re-run for T16). No later task authorized.

## F. Decision log

**Reading rule:** rows are historical and keep the state recorded at their date. Superseded or completed by later rows: D-009, D-015, D-018 (matrix `PROPOSED`/`BLOCKED` → D-029); D-017 → D-025; D-019 (P25) and D-021 (Q9) → D-028; D-023 → D-027; D-025 lifecycle names → final lifecycle in `spec.md` REQ-PROV-004 (PROVISIONING / PENDING_ADMIN_ACTIVATION / ACTIVE / FAILED / SUSPENDED).

| ID | Date | Decision / event | Source | Effect |
|---|---|---|---|---|
| D-001 | 2026-11-03 | Owner ratified Constitution v2.0 including §3.4 (B-001/C1). Not an authorization to implement. | Owner message | Constitution header updated with §13.4 Ratification Record |
| D-002 | 2026-11-03 | `p2` becomes Tenant #1 in place, no data copy (C3). | Owner message | `spec.md` REQ-TENANT-006, REQ-MIGR-006 |
| D-003 | 2026-11-03 | Requirement IDs `REQ-<DOMAIN>-<N>` (C16); reconfirmed 2026-11-04. | Owner messages | `spec.md`, `ears.md` use `REQ-*` |
| D-004 | 2026-11-03 | `Design Observation 2.txt` is the current name of the former `…_arquitectura_BD.txt`; no other source excluded (C17). | Owner message | RESOLVED; no references to the old name in the repo |
| D-005 | 2026-11-03 | Documentary-write authorization for S01 (constitution header, seasontasks, proposal, spec); not backend/frontend/DB/commits. | Owner message | Scope of that step |
| D-006 | 2026-11-04 | Five artifacts per Season; keep `T1..Tn` with `S0X/Tn` cross-references (the `S01-T<NNN>` format withdrawn); 14-line terminology diff confirmed and applied. | Owner messages | `docs/Seasons.md` §2.1, `.agents.md`/agents edited; G-4 applied later (D-016) |
| D-007 | 2026-11-04 | C2 (company = tenant; Tenant #1 DMS-Telecom on `p2`), C4 (one organization per operational account; separate platform administrator), C9 (catalogs per tenant; Unit assignments in tenant DB). | Owner message | `spec.md` REQ-TENANT-001/002/005/006/008, RBAC-001/005/007/012 |
| D-008 | 2026-11-04 | C5 (Argon2id, opaque sessions, cookie/CSRF, 30 min/8 h and 12 h/7 d), C6 (offline TOTP, 5 min elevation, 5 attempts), C19 (`X-Actor` retired before acceptance). | Owner message | `spec.md` REQ-AUTHN-001..014 |
| D-009 | 2026-11-04 | C7 (roles, Unit-based Supervisor scope, no Zone entity) and C8 (all APIs authenticated). | Owner message | `spec.md` REQ-RBAC; matrix P09 `PROPOSED`/`BLOCKED` at the time; approved in D-029 |
| D-010 | 2026-11-04 | C12 (CLI + panel, one service, retain partial DBs) and C20 (central security audit vs tenant operational audit). | Owner message | REQ-PROV, REQ-RBAC-009 |
| D-011 | 2026-11-04 | C10, C11, C13, C14, C15, C18 (preparation only). | Owner message | REQ-MIGR-007/008, REQ-ROUTE-007/010, AUTHN-011 |
| D-012 | 2026-11-04 | C21 (read-only organization indicator; no tenant switching), C22 (global login uniqueness; no org selector), C23 (minimal Platform panel in S01; scope expansion approved). `REQ-ROUTE-005` retired. | Owner message | REQ-UI-001/002/003/008, REQ-ROUTE-005 RETIRED |
| D-013 | 2026-11-04 | `REQ-MIGR-003` / `AC-MIGR-003.1` precision approved (independent per-tenant results). | Owner message | `spec.md` |
| D-014 | 2026-11-04 | `P2_TOTP_WINDOW_SECONDS=600` not a demonstrated conflict with the 30 s interval; existing MFA settings are preparatory; fate = P21; `config.py`/dependencies not modified. | Owner message | `spec.md` §4.1, P21 |
| D-015 | 2026-11-04 | Annex A review: structure PA/OA/SZ/TC confirmed; six precisions (deny-by-default with documented non-denied initial values; OA admin access to its whole tenant; SZ configurable only on assigned Units; TC keeps Unit-scoped operations without advancing S03; PA gains no operational access; E1–E10 kept). Matrix revised as Annex A-v2. | Owner message | `spec.md` §12; P09 still `BLOCKED`, matrix `PROPOSED` |
| D-016 | 2026-11-04 | G-4 authorized: minimal 34-line `RF_ID`→`REQ-*` diff. | Owner message | Applied and verified; B-006 resolved |
| D-017 | 2026-11-04 | P23 proposal: first OA created by the provisioning service with secure credentials, TOTP enrollment and audit; no PA inventory access. | Owner message | `spec.md` §12.5 (PROPOSED REQ-PROV-011 not merged); P24 pending |
| D-018 | 2026-11-04 | Q1=A: OA reads General/FO by default in its tenant; SZ/TC none by default, read-only grant possible; no scope widening or write. | Owner message | Annex A R10-R12; AC-P09-006/-031 |
| D-019 | 2026-11-04 | Q2=B: SZ may create/confirm transfers/returns only when configured and within scope; TC never in S01; backend checks origin, destination, type, scope. | Owner message | Annex A R19; AC-P09-032; P25, Q10 |
| D-020 | 2026-11-04 | Q3=A: only OA writes Referencia and Unit local configuration. | Owner message | R18, R26; AC-P09-033 |
| D-021 | 2026-11-04 | Q4=A: SZ/TC read own-tenant catalog by default; no writes. | Owner message | R13; N-SZ-7, N-TC-9 (confirmation Q9); AC-P09-034 |
| D-022 | 2026-11-04 | Q5=B: the 14 initial values N-SZ-1..6, N-TC-1..8 accepted. | Owner message | `spec.md` §12.3 |
| D-023 | 2026-11-04 | *(superseded by D-027)* Q6=B: PA-initiated protected single-use recovery of an OA. | Owner message | REQ-AUTHN-015 merged; R31; E13; P26, Q12 |
| D-024 | 2026-11-04 | Q7=A: post-provisioning verification reads technical metadata only. | Owner message | REQ-PROV-012 merged |
| D-025 | 2026-11-04 | Q8=B: first OA activated only through the local CLI; lifecycle PROVISIONED / PENDING_ADMIN_ACTIVATION / ACTIVE. Supersedes the activation-credential proposal in D-017. | Owner message | REQ-PROV-011 merged; REQ-PROV-002/004, REQ-ROUTE-002, REQ-UI-008 modified; P24, Q11 |
| D-026 | 2026-11-04 | Simplification directive accepted: no target counts; merge redundant requirements keeping invariants; no states/tables/abstractions without need; technical parameters in `plan.md`; panel scope unchanged; `argon2-cffi` authorized for implementation after compatibility check (not installed). | Owner message | `spec.md` v3.0 §14.2; `plan.md` §3 |
| D-027 | 2026-11-04 | Q6 simplified: OA recovery only through the local CLI as an exceptional procedure; no PA-initiated or panel recovery. | Owner message | `REQ-AUTHN-014` (absorbs `REQ-AUTHN-015`); P26 closed |
| D-028 | 2026-11-04 | Q2 accepted for SZ (Unit-assigned end + General/FO of own tenant, via PostgreSQL functions); N-SZ-7, N-TC-9 confirmed; CLI operator treated as privileged infrastructure identity. | Owner message | `REQ-RBAC-004`, `AC-RBAC-004.3`; P25, Q9–Q12 closed |
| D-029 | 2026-11-04 | **Checkpoint A closed.** Owner approved the simplified specification (59 active requirements and scenarios as baseline), the matrix Annex A-v4 (`P09`) and C2–C23, Q1–Q12; authorized planning and tasks only. Reference: owner message 2026-11-04 ("Apruebo la simplificación documental de S01 y acepto la matriz RBAC Anexo A-v4 … Autorizo cerrar Checkpoint A"). | Owner message | `spec.md` v3.1, `ears.md`, `docs/Seasons.md` row S01 = `PLAN_REVIEW`; `plan.md`, `tasks.md` prepared |
| D-030 | 2026-11-04 | Owner directive: documentation-only harmonization of governance and S01 artifacts; no behavior, architecture, permission, identifier or API change; no commits; Checkpoint B not closed. | Owner message | Stale references corrected; canonical state unchanged: S01 `PLAN_REVIEW`, Checkpoint A approved, Checkpoint B open, implementation not authorized |
| D-031 | 2026-11-04 | Owner directive: sequential execution with mandatory owner approval per task (ONE TASK → IMPLEMENT → VERIFY → REPORT → STOP → OWNER APPROVAL → NEXT TASK); Checkpoint B approval does not authorize all tasks; `[x]` only after owner approval; seven task states; the owner selects the model per task; T26 keeps independent authorization. Documentation only: does not authorize T1, installs, code or migrations. | Owner message | `tasks.md` "Execution protocol"; `docs/seasontasks.md` §C, §E, §G, §H |
| D-032 | 2026-11-04 | "Apruebo Checkpoint B. Autorizo iniciar T1". Plan and task breakdown approved; only T1 execution authorized, not its results or any subsequent task. | Owner message | T1 AUTHORIZED → IN_PROGRESS; T2–T33 PENDING; A/B closed; no task marked `[x]` |
| D-033 | 2026-11-04 | "Apruebo T1". Owner accepts the T1 baseline recording and results as reported, including the existing mypy FAIL; this does not resolve B-008 or authorize another task. | Owner message | T1 APPROVED/CLOSED, `[x]`; last approved task S01/T1; authorized task null; T2–T33 PENDING; execution stopped |
| D-034 | 2026-11-05 | Owner authorized exclusively T2 ("T2 — argon2-cffi") after T1 approval. T2 added the pinned dependency, lock update and Argon2id unit test; compatibility PASS. No subsequent task authorized. | Owner message | T2 AWAITING_OWNER_APPROVAL, `[ ]`; B-007 resolved at implementation level; T3–T33 PENDING; execution stopped |
| D-035 | 2026-11-05 | Owner formally approved T2 as `APPROVED` and explicitly authorized T3 only; B-008 remains documented and does not block T2. T4+ not authorized. | Owner message | T2 APPROVED/CLOSED, `[x]`; last approved task S01/T2; T3 AUTHORIZED; T4–T33 PENDING |
| D-036 | 2026-11-05 | T3 executed and verified: mandatory settings/startup validation, old TOTP settings removed, secret-scan tests green; `tests/` 781 PASS and `sql_tests/` 50 PASS; mypy still the same 8 errors (B-008). Checkbox held at `[ ]`. | Orchestrator evidence | T3 AWAITING_OWNER_APPROVAL; B-009 opened for the local `.env`; T4+ not authorized; execution stopped |
| D-037 | 2026-11-05 | Focused B-009 review: blocking LAN HTTP is expected enforcement of REQ-AUTHN-004/PLAN-P01, not an implementation failure. Loopback HTTP passes; LAN HTTP is blocked; LAN HTTPS passes; no CSRF weakening; `.env.example` documents the HTTPS path. No code/`.env` change. | Owner review request; orchestrator evidence | B-009 classified as a known environment limitation; T3 remains AWAITING_OWNER_APPROVAL; T4+ not authorized |
| D-038 | 2026-11-05 | Owner formally approved T3 as `APPROVED` (configuration, verifications and the B-009 review accepted) and explicitly authorized T4 only. T5+ not authorized. | Owner message | T3 APPROVED/CLOSED, `[x]`; last approved task S01/T3; T4 AUTHORIZED; T5–T33 PENDING |
| D-039 | 2026-11-05 | T4 executed and verified: control chain `alembic_control` (8 tables, CHECKs, unique `lower(login)`, append-only `security_audit`, runtime-role INSERT/SELECT grant) verified on an isolated temporary cluster; control suite 7 PASS, `tests/` 788 PASS, `sql_tests/` 50 PASS; mypy same 8 pre-existing errors; B-010 opened (real cluster lacks CREATEDB/CREATEROLE). Checkbox held at `[ ]`. | Orchestrator evidence | T4 AWAITING_OWNER_APPROVAL; T5+ not authorized; execution stopped |
| D-040 | 2026-11-05 | Owner formally approved T4 as `APPROVED` (control chain, constraints, runtime-role restrictions and verifications accepted) and explicitly authorized T5 only. B-010 remains an environment provisioning limitation; do not grant permanent CREATEDB/CREATEROLE to the application runtime role. T6+ not authorized. | Owner message | T4 APPROVED/CLOSED, `[x]`; last approved task S01/T4; T5 AUTHORIZED; T6–T33 PENDING |
| D-041 | 2026-11-05 | T5 executed and verified: `app/control/` (engine from `CONTROL_DATABASE_URL`, `write_security_event` with 8 event kinds, redaction, flush-raises, parameterized queries) and telemetry organization/correlation context; T5 suite 6 PASS on the isolated temporary cluster, T4 suite re-run 7 PASS after shared-fixture extraction, `tests/` 794 PASS, `sql_tests/` 50 PASS; mypy same 8 pre-existing errors. Checkbox held at `[ ]`. | Orchestrator evidence | T5 AWAITING_OWNER_APPROVAL; T6+ not authorized; execution stopped |
| D-042 | 2026-11-05 | Owner formally approved T5 as `APPROVED` and explicitly authorized T6 only. B-008 remains documented and does not block the approval. T7+ not authorized. | Owner message | T5 APPROVED/CLOSED, `[x]`; last approved task S01/T5; T6 AUTHORIZED; T7–T33 PENDING |
| D-043 | 2026-11-05 | T6 dependency gate check FAILED before execution: T6 depends on T4 (approved) and T7 (`PENDING`, not approved). Per the execution protocol no task starts without approved dependencies, so T6 was not executed; state `BLOCKED`. No files changed. | Orchestrator gate check | T6 BLOCKED (authorized, awaiting T7 approval); T7+ not authorized; execution stopped |
| D-044 | 2026-11-05 | Owner acknowledged the T6 block (correct dependency check) and explicitly authorized T7 only; dependencies must not be modified or bypassed. | Owner message | T7 AUTHORIZED; T6 remains BLOCKED; T8+ not authorized |
| D-045 | 2026-11-05 | T7 executed and verified: additive revision 0031 (`equipos_integrantes.account_id uuid NULL` + index), `env.py -x tenant_url=` with fallback, `EXPECTED_TENANT_REVISION = "0031"` in `app/revision.py`; T7 suite 7 PASS, full `tests/` 801 PASS, `sql_tests/` 50 PASS; mypy same 8 pre-existing errors; real `p2` untouched at 0030. Head-bump maintenance in `test_migracion_0028.py` and `test_migracion_control.py` (`_TENANT_HEAD`). Checkbox held at `[ ]`. | Orchestrator evidence | T7 AWAITING_OWNER_APPROVAL; T6 stays BLOCKED until T7 approval; T8+ not authorized; execution stopped |
| D-046 | 2026-11-05 | Owner formally approved T7 as `APPROVED` (migration 0031, data/trigger preservation, backward compatibility, reversibility and results accepted; B-008 documented) and explicitly authorized T6 only, its dependencies now satisfied. B-010 to be handled by a controlled administrative procedure without granting permanent CREATEDB/CREATEROLE to application runtime roles. T8+ not authorized. | Owner message | T7 APPROVED/CLOSED, `[x]`; last approved task S01/T7; T6 AUTHORIZED; T8–T33 PENDING |
| D-047 | 2026-11-05 | T6 executed and verified: isolated ephemeral cluster with `dms_ctl_tpl`/`dms_t_tpl` migrated once and cloned into `dms_ctl_test`/`dms_t_a_test`/`dms_t_b_test`; fixtures for control + two tenant sessions with overlapping identifiers; T6 suite 2 PASS, `tests/` 803 PASS, `sql_tests/` 50 PASS; mypy same 8 pre-existing errors; real cluster untouched and no permanent privileges granted (B-010 partially addressed for T6). Checkbox held at `[ ]`. | Orchestrator evidence | T6 AWAITING_OWNER_APPROVAL; T8+ not authorized; execution stopped |
| D-048 | 2026-11-05 | Owner formally approved T6 as `APPROVED` (isolated environment, independent databases, templates, tenant separation, fixtures and results accepted; B-008 and B-010 remain documented with current status) and closed the session. T1–T7 verified/approved in order (T7 approved before T6 ran). No next task authorized. | Owner message | T6 APPROVED/CLOSED, `[x]`; last approved task S01/T6; authorized task null; T8–T33 PENDING; session handed off |
| D-049 | 2026-11-05 | Owner explicitly authorized T8 only (tenant runtime role and PostgreSQL grant routine), with least privilege, no CREATEDB/CREATEROLE/SUPERUSER for runtime roles, privilege-plane separation, B-010 via the controlled administrative path, real operational databases untouched, and the existing isolated test infrastructure. T8 implemented `app/provisioning/grants.py` and the T8 suite; verification PASS on the isolated cluster, full regressions green, mypy unchanged (8 pre-existing errors). T8 is `AWAITING_OWNER_APPROVAL`; checkbox held at `[ ]`. | Owner message; orchestrator evidence | T8 executed/verified; no next task authorized; T9–T33 PENDING; execution stopped |
| D-050 | 2026-11-05 | Owner formally approved T8 as `APPROVED` (runtime role, idempotent grant routine, privilege restrictions, tenant isolation and verification accepted; B-003/B-008/B-009/B-010 unchanged) and explicitly authorized T9 only. The owner additionally directed that future migrations preserve least-privilege defaults and prevent protected tables from acquiring UPDATE/DELETE. | Owner message | T8 APPROVED/CLOSED, `[x]`; last approved task S01/T8; T9 AUTHORIZED/IN_PROGRESS; T10–T33 PENDING; next task not authorized |
| D-051 | 2026-11-05 | T9 executed and verified: `app/auth/` delivers Argon2id hash/verify/rehash, hashed opaque sessions with normal and persistent lifetimes, revocation, CSRF with Origin allowlist, throttling from `security_audit`, and generic audited local login with transparent rehash. T9 suite 11 PASS on the ephemeral control cluster; full `tests/` 821 PASS; `sql_tests/` 50 PASS; mypy unchanged (8 pre-existing errors, 140 files). Checkbox held at `[ ]`. | Orchestrator evidence | T9 AWAITING_OWNER_APPROVAL; T10–T33 PENDING; execution stopped |
| D-052 | 2026-11-05 | Owner formally approved T9 as `APPROVED` (Argon2id, sessions, CSRF, throttling, audit integration and verification accepted) and explicitly authorized T10 only; HTTP authentication remains assigned to T16. | Owner message | T9 APPROVED/CLOSED, `[x]`; last approved task S01/T9; T10 AUTHORIZED/IN_PROGRESS; T11–T33 PENDING; next task not authorized |
| D-053 | 2026-11-05 | T10 executed and verified: offline TOTP enrollment/encryption, 30 s ±1 verification, atomic replay rejection, per-session 5-failure closure, 3-closed-challenge block, 5-minute elevation, MFA audit without secrets. T10 suite 6 PASS on the ephemeral control cluster; full `tests/` 827 PASS; `sql_tests/` 50 PASS; mypy unchanged (8 pre-existing errors, 142 files). Checkbox held at `[ ]`. | Orchestrator evidence | T10 AWAITING_OWNER_APPROVAL; T11–T33 PENDING; execution stopped |
| D-054 | 2026-11-05 | Owner formally approved T10 as `APPROVED` (offline TOTP, encrypted secrets, replay protection, challenge lifecycle, elevation, auditing and verification accepted). The initial deployment remains offline-first and localhost-based; a persistent, securely managed `P2_MFA_ENCRYPTION_KEY` is required before durable MFA enrollments, and development ephemeral keys are not suitable for persistent installations. B-003/B-008/B-009/B-010 remain documented. Session handed off; no next task authorized. | Owner message | T10 APPROVED/CLOSED, `[x]`; last approved task S01/T10; T11–T33 PENDING; no next task authorized; session handed off |
| D-055 | 2026-11-06 | Owner authorized exclusively T11 (the initial instruction used the placeholder `T[N]`; the owner clarified it as T11). T11 executed and verified: shared provisioning service (control registry, owner/runtime roles, database, owner-role tenant chain, T8 grants, metadata-only verification, first OA without credentials, `PENDING_ADMIN_ACTIVATION`), per-step audit, FAILED/failed_step retention, convergent retry, no destructive statements. T11 suite 6 PASS on the isolated T6 cluster; full `tests/` 833 PASS; `sql_tests/` 50 PASS; mypy unchanged (same 8 pre-existing errors, 144 files). Checkbox held at `[ ]`. | Owner message + orchestrator evidence | T11 AWAITING_OWNER_APPROVAL; T12–T33 PENDING; execution stopped; no next task authorized |
| D-056 | 2026-11-06 | Owner formally approved T11 as `APPROVED` (provisioning service, isolated database creation, grants integration, metadata-only verification, first-OA registration, lifecycle transitions, idempotent retry, failure retention and reported results accepted; B-003/B-008/B-009/B-010 remain documented; offline-first localhost and privileged/runtime separation preserved) and explicitly authorized T12 only. | Owner message | T11 APPROVED/CLOSED, `[x]`; last approved task S01/T11; T12 AUTHORIZED/IN_PROGRESS; T13–T33 PENDING; no later task authorized |
| D-057 | 2026-11-06 | T12 executed and verified: local CLI `init-control`, `create-platform-admin`, `activate-org-admin`, `recover-admin`; hidden password prompts, offline TOTP shown once/confirmed, Argon2id, no demo/default credentials, session revocation and re-enrollment, OS-user/target audit without secrets, no web/panel path. T12 suite 5 PASS; full `tests/` 838 PASS; `sql_tests/` 50 PASS; mypy unchanged (same 8 pre-existing errors, 147 files). Checkbox held at `[ ]`. | Orchestrator evidence | T12 AWAITING_OWNER_APPROVAL; T13–T33 PENDING; execution stopped; no next task authorized |
| D-058 | 2026-11-06 | Owner formally approved T12 as `APPROVED` (local control bootstrap, PA creation, OA activation, administrative recovery, offline TOTP integration, security auditing and reported results accepted; offline-first operation without external authentication services/Internet, B-003/B-008/B-009/B-010 documented, and operator-controlled real-cluster operations preserved) and explicitly authorized T13 only. | Owner message | T12 APPROVED/CLOSED, `[x]`; last approved task S01/T12; T13 AUTHORIZED/IN_PROGRESS; T14–T33 PENDING; no later task authorized |
| D-059 | 2026-11-06 | T13 executed and verified: shared migration runner with control-first ordering, independent `migration_manifest` rows, dry-run/planned rows, A-ok/B-fail containment, unexpected-revision blocking, `pg_dump -Fc` per database, isolated tenant/control restore drills with equal fingerprints and credential-free operational dumps. T13 suite 5 PASS; full `tests/` 843 PASS; `sql_tests/` 50 PASS; mypy unchanged (same 8 pre-existing errors, 149 files); scripts `bash -n` clean. Checkbox held at `[ ]`. | Orchestrator evidence | T13 AWAITING_OWNER_APPROVAL; T14–T33 PENDING; execution stopped; no next task authorized |
| D-060 | 2026-11-06 | Owner formally approved T13 as `APPROVED` (migration runner, manifest, dry-run, failure isolation, PostgreSQL backups, isolated restore drills and reported results accepted; B-003/B-008/B-009/B-010 documented; offline-first architecture, tenant isolation, migration compatibility and operational data preserved) and explicitly authorized T14 only. | Owner message | T13 APPROVED/CLOSED, `[x]`; last approved task S01/T13; T14 AUTHORIZED/IN_PROGRESS; T15–T33 PENDING; no later task authorized |
| D-061 | 2026-11-06 | T14 executed and verified: tenant resolver keyed only by principal organization, ACTIVE/registry gate, secrets file mode 0600, per-tenant engine cache with fingerprint invalidation, configurable per-tenant/global limits, revision check before yielding, safe 403/503 with no default fallback, report/execution single entry point and static no-default-engine scan. T14 suite 9 PASS; full `tests/` 852 PASS; `sql_tests/` 50 PASS; mypy unchanged (same 8 pre-existing errors, 156 files). Checkbox held at `[ ]`. | Orchestrator evidence | T14 AWAITING_OWNER_APPROVAL; T15–T33 PENDING; execution stopped; no next task authorized |
| D-062 | 2026-11-06 | Owner formally approved T14 as `APPROVED` (tenant resolver, authenticated organization-based routing, isolated pools, cache invalidation, revision validation, fail-closed behavior and reported results accepted; B-003/B-008/B-009/B-010 documented; offline-first localhost, tenant isolation and least privilege preserved; temporary X-Actor compatibility cannot become an authentication path and its removal remains T16) and explicitly authorized T15 only. | Owner message | T14 APPROVED/CLOSED, `[x]`; last approved task S01/T14; T15 AUTHORIZED/IN_PROGRESS; T16–T33 PENDING; no later task authorized |
| D-063 | 2026-11-06 | T15 executed and verified: Annex A-v4 as data (24 permission codes, fixed PA/OA sets, SZ/TC initial values from Q5 + catalog «Ver», ceilings, `ROUTE_PERMISSIONS` for all 41 current routes, minimal public set), with matrix/register parsing and real route-inventory tests. T15 suite 4 PASS; full `tests/` 856 PASS; `sql_tests/` 50 PASS; mypy unchanged (same 8 pre-existing errors, 158 files). Checkbox held at `[ ]`. | Orchestrator evidence | T15 AWAITING_OWNER_APPROVAL; T16–T33 PENDING; execution stopped; no next task authorized |
| D-064 | 2026-11-06 | Owner formally approved T15 as `APPROVED` (permission codes, role defaults, configurable ceilings, route permission inventory, deny-by-default helpers and reported results accepted; B-003/B-008/B-009/B-010 documented) and explicitly authorized T16 only. | Owner message | T15 APPROVED/CLOSED, `[x]`; last approved task S01/T15; T16 AUTHORIZED/IN_PROGRESS; T17–T33 PENDING; no later task authorized |
| D-065 | 2026-11-06 | T16 executed and verified: fully offline HTTP authentication (`/auth/login|logout|me|totp/verify`, `/health`), control-session principal, CSRF/Origin, router-level default-deny `authorize`, principal-only tenant session, PA no operational access, X-Actor and ActorHeader removed, CORS/docs hardening. T16 suite 12 PASS; related suites 87 PASS; `sql_tests/` 50 PASS; `mypy app/` PASS; full `tests/` 522 failed/333 passed/13 errors are the expected legacy X-Actor and frozen-contract migration owned by T20/T25. Checkbox held at `[ ]`. | Orchestrator evidence | T16 AWAITING_OWNER_APPROVAL; T17–T33 PENDING; execution stopped; no next task authorized |
| — | 2026-11-04 | Orchestrator simplifications, later covered by the owner's approval of the simplified specification at Checkpoint A (D-029): lifecycle reduced to PROVISIONING / PENDING_ADMIN_ACTIVATION / ACTIVE / FAILED / SUSPENDED (PROVISIONED and PENDING collapsed); REQ-TENANT-003 and REQ-MIGR-005 deferred; R28 deferred and R33 removed; TOTP recovery codes dropped. | Orchestrator | `spec.md` §14.2 |
| — | 2026-11-03 | Constitution §6.2 (direct Consumo closure) differs from current seguimiento behavior; assigned to S03. | Orchestrator | Informational |

### F.1 Clarification status (S01) — full register in `spec.md` §9

| Status | IDs |
|---|---|
| RESOLVED (behavior) | C1–C23 (C7 roles/scope; C18 preparation only) |
| Approved (Checkpoint A) | specification baseline, EARS, acceptance criteria, permission matrix `P09` (2026-11-04) |
| `DELEGATED_TO_PLAN` | P01–P05, P07, P10–P22, P24 (`spec.md` Annex B; proposals in `plan.md` §3, reviewed at Checkpoint B). Closed by owner decisions: P06, P23, P25, P26 |
| `APPROVED` | Checkpoint A and matrix P09 (D-029), Checkpoint B (D-032), T1 baseline (D-033), T2 dependency (D-035), T3 config (D-038), T4 control chain (D-040), T5 control layer/audit (D-042), T7 tenant revision (D-046), T6 isolated environment (D-048). T8 is approved/closed (D-050); T9 is approved/closed (D-052); T10 is approved/closed (D-054); T11 is approved/closed (D-056); T12 is approved/closed (D-058); T13 is approved/closed (D-060); T14 is approved/closed (D-062); T15 is approved/closed (D-064); T16 executed/verified and awaiting owner approval (D-065, `[ ]`); no later task authorized. |

### F.2 Current owner gate

1. Checkpoint B approved (D-032); T1 approved/closed (D-033); T2 approved/closed (D-035); T3 approved/closed (D-038); T4 approved/closed (D-040); T5 approved/closed (D-042); T7 approved/closed (D-046); T6 approved/closed (D-048). T1–T7 are closed in dependency order (T7 was approved before T6 ran). T8 was authorized alone (D-049), executed, verified and approved/closed (D-050). T9 was authorized alone (D-050), executed, verified and approved/closed (D-052). T10 was authorized alone (D-052), executed, verified and approved/closed (D-054). T11 was authorized alone (placeholder `T[N]` clarified as T11), executed, verified and approved/closed (D-056). T12 was authorized alone (D-056), executed, verified and approved/closed (D-058). T13 was authorized alone (D-058), executed, verified and approved/closed (D-060). T14 was authorized alone (D-060), executed, verified and approved/closed (D-062). T15 was authorized alone (D-062), executed, verified and approved/closed (D-064). T16 was authorized alone (D-064), executed, verified and is `AWAITING_OWNER_APPROVAL` (D-065, `[ ]`). No next task authorized.
2. No next task is authorized. The owner must approve T16 or request changes before any later task. After T16 approval, T17 (T16/T7) and T18/T19 remain gated by their dependencies; the rest remain gated. No automatic progression.
3. Pending owner/environment actions: configure a persistent, securely managed `P2_MFA_ENCRYPTION_KEY` before durable MFA enrollments in the local deployment (development ephemeral keys are not suitable for persistent installations); update the untracked local `backend/.env` with `P2_ENV=development` and an HTTPS (or removed) LAN origin (B-009); for real-cluster role creation/provisioning (T8 real application/T23/T24/T26), provide an operator-controlled privileged procedure (B-010) without granting permanent CREATEDB/CREATEROLE to application runtime roles, and confirm that revoking PUBLIC CONNECT/TEMP on `p2`/control breaks no other role. Optional, not requested: commit of the T11-T16 files; installation of the OpenSpec CLI (needed by T32 for `openspec validate`).

## G. NEXT SESSION RESUME CONTEXT

```text
SEASON: S01 — Identity, Tenant, Authentication & RBAC (S02–S06 NOT_STARTED)
SDD PHASE: 3-6 approved; 7 Implementación — T1-T15 approved/closed; T16 executed/verified AWAITING_OWNER_APPROVAL; execution STOPPED; next task not authorized
STATUS: IMPLEMENTING — CHECKPOINTS A/B CLOSED/APPROVED; T1-T15 APPROVED (D-033/D-035/D-038/D-040/D-042/D-046/D-048/D-050/D-052/D-054/D-056/D-058/D-060/D-062/D-064); T16 AWAITING_OWNER_APPROVAL (D-065); T17-T33 PENDING; no further execution authorized
CHANGE: openspec/changes/2026-11-s01-identidad-tenant-rbac/ — proposal.md, spec.md v3.1 (59 active reqs, matrix Annex A-v4 approved), ears.md (derived), plan.md, tasks.md (T1-T15 [x], T16 [ ] awaiting approval, T17-T33 [ ])
CONSTITUTION: v2.0 ratified 2026-11-03; §3.4 central control DB + one PostgreSQL DB per tenant
APPROACH (plan §1, §3): replace get_current_actor and get_session (the only two dependencies all 14 routers share) + one router-level `authorize` with a ROUTE_PERMISSIONS default-deny table; control DB dms_control with 8 tables; p2 adopted in place as tenant "dms-telecom" (p2admin stays owner, additive revision 0031, runtime role dms_p2_rt); provisioning service shared by CLI and panel runner; local CLI for bootstrap, first-OA activation and recovery; no X-Actor in the end state
OWNER GATES INSIDE THE PLAN: every task needs individual authorization and acceptance; existing assertion changes (T20); owner actor list (T24); real p2 cutover (T26); OpenSpec CLI installation (T32); contract freeze T25 precedes frontend
FORBIDDEN UNTIL SEPARATELY AUTHORIZED: T17-T33, further dependency installs, real p2 modifications, commits/branches, starting S02
NEXT ALLOWED ACTION: owner approves T16 or requests changes. If approved, the owner must name exactly one next eligible task (T17 is dependency-eligible; T18/T19 remain gated). Do not start anything automatically. T6 evidence in E.10; T8 E.11; T9 E.12; T10 E.13; T11 E.14; T12 E.15; T13 E.16; T14 E.17; T15 E.18; T16 E.19. A persistent, securely managed `P2_MFA_ENCRYPTION_KEY` is required before durable MFA enrollments; development ephemeral keys are not suitable. B-008 open; B-009 local `.env` limitation; B-010 remains for real-cluster role provisioning (T8 real application/T23/T24/T26) via an operator-controlled privileged path. Do not repair B-008 or change `.env`/privileges without authorization.
HANDOFF: session stopped 2026-11-06 after T16 verification, awaiting owner approval (D-065). New session: recover context from Git + these canonical documents (do not rely on prior chat), verify the working tree, and wait for the owner's decision on T16.
READ FIRST: .agents.md; docs/seasontasks.md; docs/Seasons.md §0-2, §3, §9-11; docs/constitution.md §3, §4, §10, §12, §13; the change's tasks.md, plan.md, spec.md (§5, §12 matrix)
CODE FACTS TO RE-VERIFY (not trust): X-Actor unauthenticated (backend/app/security.py); get_current_actor opens its own SessionLocal; single engine in app/db.py; each router defines SessionDep/ActorDep from get_session/get_current_actor; tenant Alembic head 0031, env.py accepts `-x tenant_url=` and falls back to DATABASE_URL; control chain head 0001 (alembic_control); single DB role p2admin; frontend api.ts hard-codes X-Actor 'demo-operador'; tests send X-Actor in 23 places (mostly conftest); T3 settings exist and validate at import but are not consumed by auth runtime yet (T9+); EXPECTED_TENANT_REVISION = "0031" in app/revision.py
ENV NOTES: PostgreSQL on local 5432; node v24.22.1; existing Python 3.12.13 environment with argon2-cffi 25.1.0 installed by T2; T9 added `app/auth/` (Argon2id passwords, opaque sessions, CSRF, login throttling/authentication) and its 11-test suite; T10 added offline TOTP (`app/auth/totp.py`, pyotp + MultiFernet) and its 6-test suite; `P2_ENV` is now mandatory and test conftests set it to `development`; B-009 is an expected limitation (loopback HTTP works; LAN HTTP blocked; LAN requires HTTPS; local `.env` not modified, review E.6); B-010 partially addressed: T6/T8 use an ephemeral cluster (`helpers/cluster_temporal.py` + `helpers/entorno_aislado.py`) with templates migrated once and clones `dms_ctl_test`/`dms_t_a_test`/`dms_t_b_test`, no real-cluster privilege changes; T8 added `app/provisioning/grants.py` (runtime role, CONNECT isolation, DML/EXECUTE, ledger SELECT/INSERT only, default privileges); remaining real-cluster role/provisioning steps (T8 real application/T23/T24/T26) need an operator-controlled privileged path without granting permanent CREATEDB/CREATEROLE to runtime roles; control chain `alembic_control` targets `P2_CONTROL_DATABASE_URL` only; tenant chain head is 0031 (`p2_test` at 0031; real `p2` untouched at 0030 and no T8 role exists there); `app/control/` provides the control engine/audit writer; `app/revision.py` holds `EXPECTED_TENANT_REVISION`; openspec CLI still missing, installation not authorized; both PostgreSQL suites ran sequentially on shared p2_test; baseline E.3, T2 E.4, T3 E.5/E.6, T4 E.7, T5 E.8, T7 E.9, T6 E.10, T8 E.11, T9 E.12, T10 E.13, T11 E.14, T12 E.15, T13 E.16, T14 E.17, T15 E.18
T11 CODE FACTS: `backend/app/provisioning/service.py` provides `provision_tenant` (registry, roles `dms_<slug>_own`/`dms_<slug>_rt`, database `dms_<slug>` owned by the owner, tenant chain via `PGOPTIONS=-c role=…`, T8 grants, `dms_verify` metadata-only verification, first OA without credentials, `PENDING_ADMIN_ACTIVATION`, per-step audit, FAILED/failed_step retention, convergent retry, no destructive statements); `backend/app/control/audit.py` adds `write_security_event_sync` reusing T5 validation/redaction; `backend/tests/test_provisioning_service.py` has 6 tests on the isolated T6 cluster. The control runtime role (`dms_control_rt` by default) is created by T12 `init-control`; real-cluster provisioning still needs the operator-controlled privileged path (B-010).
T12 CODE FACTS: `backend/app/provisioning/cli.py` provides `init_control` (creates/migrates `dms_control`, creates/validates `dms_control_rt`, reasserts `security_audit` INSERT/SELECT only), `create_platform_admin` (single PA, hidden password, Argon2id, offline TOTP shown once/confirmed, denial audit), `activate_org_admin` (one inactive OA in `PENDING_ADMIN_ACTIVATION`, atomic account + organization `ACTIVE`, no overwrite) and `recover_admin` (PA/OA, local authorization by typing the login, revokes all sessions, replaces password/TOTP, re-enrollment, audit without secrets); `backend/app/provisioning/__main__.py` exposes `python -m app.provisioning`; additive TOTP helpers in `backend/app/auth/totp.py`; `backend/tests/test_provisioning_cli.py` has 5 tests on the isolated ephemeral cluster. No web route imports the CLI; full server-side web denial remains T16/T21.
T14 CODE FACTS: `backend/app/tenancy/` provides `TenantResolver`/`TenantEngineCache` (organization-only resolution, ACTIVE gate, secrets mode 0600, per-tenant pools, LRU fingerprint invalidation on state/credential/location, configurable per-tenant/global limits, revision check, safe 403/503, telemetry organization context); `app/config.py` adds `P2_TENANT_POOL_*`, `P2_TENANT_ENGINE_CACHE_SIZE` and `P2_TENANT_GLOBAL_CONNECTION_LIMIT`; `app/db.py` adds `get_session_factory`; `app/security.py` keeps the legacy X-Actor session factory through that getter until T16; `backend/tests/test_tenancy_routing.py` has 9 tests. HTTP `get_session` wiring remains T16.
T15 CODE FACTS: `backend/app/auth/permissions.py` is the single source for Annex A-v4 data: 24 permission codes, fixed PA/OA sets, SZ/TC initial values (Q5 + catalog «Ver») and ceilings, `ROUTE_PERMISSIONS` for all 41 current route/method pairs, `PUBLIC_ROUTES` (`POST /api/v1/auth/login`, `GET /api/v1/health`) and helpers (`permissions_for_role`, `ceiling_for_role`, `effective_permissions`, `route_permissions`, `is_public_route`). `backend/tests/test_permissions_matrix.py` parses §12.1/§12.2 from `spec.md` and checks the real OpenAPI route inventory. T16/T18/T19 must extend `ROUTE_PERMISSIONS` for their new routes.
T16 CODE FACTS: `app/auth/principal.py` builds `Principal` from the control session (ACTIVE org, permissions, TOTP presence) and exposes `get_principal`; `app/auth/router.py` serves `/auth/login|logout|me|totp/verify`; `app/schemas/auth.py` holds the contracts; `app/security.py` exposes `authorize` (default deny + MFA) and the principal-backed `get_current_actor`; `app/db.py:get_session` resolves only from the principal via `TenantResolver`; `app/main.py` wires auth/health, router-level `authorize`, CORS `X-CSRF-Token`, dev-only docs and 401/403/429/503 handlers; `app/auth/permissions.py` adds `AUTHENTICATED_ROUTES`/`ROUTE_MFA`. The legacy X-Actor path is removed. Existing pre-T16 API tests still send X-Actor and fail with 401 until T20; `test_actor_header.py`/`test_cors.py`/frozen OpenAPI expectations are part of that migration/T25. T17 must migrate Unit scope; T20 must migrate fixtures; T25 must freeze the new contract.
GIT: feature/s01-identidad-tenant-rbac @ 988a53961d517f59c19e97dfecdda0962a337468; T11-T16 files are uncommitted (`M backend/app/control/audit.py`, `M backend/app/auth/totp.py`, `M backend/app/config.py`, `M backend/app/db.py`, `M backend/app/main.py`, `M backend/app/security.py`, `M backend/.env.example`, `M backend/tests/test_actor_header.py`, `M backend/tests/test_referencia.py`, `?? backend/app/provisioning/service.py`, `?? backend/app/provisioning/cli.py`, `?? backend/app/provisioning/__main__.py`, `?? backend/app/provisioning/migrate.py`, `?? backend/app/tenancy/`, `?? backend/app/auth/permissions.py`, `?? backend/app/auth/principal.py`, `?? backend/app/auth/router.py`, `?? backend/app/schemas/auth.py`, `?? backend/scripts/backup.sh`, `?? backend/scripts/restore_drill.sh`, `?? backend/tests/test_provisioning_service.py`, `?? backend/tests/test_provisioning_cli.py`, `?? backend/tests/test_provisioning_migrate.py`, `?? backend/tests/test_tenancy_routing.py`, `?? backend/tests/test_permissions_matrix.py`, `?? backend/tests/test_auth_http.py`) — do not discard or overwrite
```

## H. Sync rule (reminder)

One task at a time (`tasks.md` "Execution protocol"). When a task is finished and verified: (1) record its evidence in `tasks.md`, set its state to `AWAITING_OWNER_APPROVAL` in §C and **stop**; do not tick `[x]`. When the owner expressly approves it: (2) tick `[x]` in `tasks.md`, set `APPROVED`, update `last_approved_task`/`last_approval_reference` in §C and §D/§E; (3) leave `authorized_task` null and `next_task_authorized` false until the owner names the next task (`Apruebo T1. Autorizo iniciar T2.`); a bare `Apruebo T1` only records the approval. (4) Leave unapproved approval fields untouched. If `tasks.md` and this file disagree, reconcile from code, tests, approvals and history — a checkbox alone is not proof.
