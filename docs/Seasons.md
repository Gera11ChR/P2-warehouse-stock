# Seasons.md — DMS-TELECOM WMS PRO
## Phased SDD Execution Roadmap, Agent Context & Owner Approval Ledger

> **Current checkpoint (2026-12-02, D-145): S02 Checkpoint B APPROVED — `APPROVED_FOR_IMPLEMENTATION`; only T00 (S01 regression baseline) authorized.**

> **Previous checkpoint (2026-12-02, D-144): S02 `PLAN_REVIEW` — `plan.md` approved for task decomposition; `tasks.md` submitted for final Checkpoint B.**

> **Previous checkpoint (2026-12-02, D-143): S02 `PLAN_REVIEW` — `plan.md` submitted for Checkpoint B** (independently reviewed read-only by Codex via Herdr; findings incorporated). No tasks, implementation or commits authorized.

> **Previous checkpoint (2026-12-02, D-142): S02 Checkpoint A APPROVED; Phase 4 (Clarification) complete with no unresolved issue.** `spec.md` v1.1 (32 requirements, 47 scenarios) is the approved S02 requirements baseline. Phase 5, implementation and commits not authorized.

> **Previous checkpoint (2026-12-02, D-141): S02 `SPEC_REVIEW` — Checkpoint A decisions D1 = M1, A2 and A3 incorporated; `spec.md` v1.1 (32 requirements, 47 scenarios) awaiting final Checkpoint A approval.** No plan, tasks or implementation authorized.

> **Previous checkpoint (2026-12-02, D-140): S02 `SPEC_REVIEW` — Phase 3 artifacts submitted for Checkpoint A** (`openspec/changes/2026-12-s02-salud-stock-notificaciones/`: `proposal.md`, `spec.md` v1.0 with 32 requirements, derived `ears.md`). Owner decisions Q1–Q7 recorded (D-140); open at Checkpoint A: D1 episode capture mechanism, A2 activation, A3 cancelled-transfer display. No plan, tasks or implementation authorized.

> **Previous checkpoint (2026-12-02, D-137–D-139): S01 `ARCHIVED` (Checkpoint D, D-138) at `openspec/changes/archive/2026-11-s01-identidad-tenant-rbac/`; S02 `IN_DISCOVERY` (D-139), no S02 artifact approved and no implementation authorized.** Constitution v3 ratified (D-137). S02 change reserved at `openspec/changes/2026-12-s02-salud-stock-notificaciones/` (created with `proposal.md` at Phase 3); its frozen API contract will be stored under `hashrelation/s02/` without altering the S01 evidence in `hashrelation/s01/t25/`. B4 scope interpretation recorded in D-139.

> **Previous S01 checkpoint (2026-11-17, D-136): S01 `COMPLETED_APPROVED`; T33 `[x]` APPROVED — NOT ARCHIVED.** The owner accepted the season on the §E.83–E.86 evidence (`docs/seasontasks.md` §E.86): T24/T26 evidence verified against the exact criteria and accepted as alternative verification under AC-ISO-008.1 (REQ-MIGR-006.2 satisfied; REQ-RBAC-010 satisfied on classification and restrictions, documented limitation: no standalone parity report); D-135 §12.3(c) equivalent (original `openspec validate` did NOT pass) and real offline smoke 13/13 preserved; TOTP elevation and writes unexercised in the browser. Checkpoint D (archive, master-spec update, cleanup, commit scope) and S02 need separate owner authorization. No commit/push.

> **Previous S01 checkpoint (2026-11-17, D-135; superseded): T33 `[ ] AWAITING_OWNER_APPROVAL`; §12.3(c) equivalent approved.** Original `openspec validate` did NOT pass; the owner formally approved the equivalent (59 active requirements non-strict: 0 errors, 23 length warnings accepted as non-blocking; master specs pass; no strict PASS claimed; no spec changed). Live smoke 13/13 acknowledged; TOTP elevation and writes unexercised (T26 evidence stands). Checkpoint C package complete (`docs/seasontasks.md` §E.83–E.85); **open: owner approval of the T24/T26 alternative for REQ-RBAC-010 / REQ-MIGR-006 and the explicit final acceptance naming S01.** Not `COMPLETED_APPROVED`; nothing archived.

> **Previous S01 checkpoint (2026-11-17, D-134): T33 `[ ] AWAITING_OWNER_APPROVAL` — offline verification done; §12.3(c) then open.** Real local browser-to-backend smoke (`docs/seasontasks.md` §E.84): 13/13 PASS, loopback only, no interception, read-only — the §12.4 live-integration gap is resolved within the stated limits (TOTP elevation and writes not exercised). **OpenSpec §12.3(c) remains unresolved:** the existing CLI cannot validate the root-layout package; a diagnostic copy of the 59 active requirements is valid non-strict (strict fails only on length warnings) but no PASS is claimed and no equivalent is formally approved. Not `COMPLETED_APPROVED`; nothing archived. STOP for the owner's Checkpoint C decision.

> **Previous S01 checkpoint (2026-11-17, D-133):** T33 `[ ] AWAITING_OWNER_APPROVAL`; S01 `AWAITING_OWNER_APPROVAL` for Checkpoint C. Final audit/QA package submitted (`docs/seasontasks.md` §E.83): `@auditor` and `@qa-agent` PASS WITH FINDINGS (no FAIL), drift/dead-code report, rollback notes, affected files. OpenSpec CLI 2.1.0 (isolated) — master specs pass non-strict, the S01 change fails (`no deltas`): Constitution §12.3(c) NOT MET; **authenticated live frontend-to-backend integration NOT_RUN** (§12.4). Open owner decisions D-A..D-D. Not `COMPLETED_APPROVED`; nothing archived; T1–T32 approvals preserved. No commit/push/cleanup. STOP for the owner's Checkpoint C decision.

> **Previous S01 checkpoint (2026-11-17, D-132; T32 approval unchanged): T32 `[x] APPROVED` / closed.** The owner approves T32 on the unchanged D-131 evidence: backend **1,479 PASS / 0 FAIL / 0 ERROR**, SQL **50 PASS**, MyPy clean (194 files), frontend **962/962** twice, TypeScript/ESLint/build/security scan PASS, frozen OpenAPI identical; F1/F2/F3 resolved. **`openspec validate` remains NOT_RUN; authenticated live-backend integration remains NOT RUN.** Prior BLOCKED record (D-130, §E.80) and corrections (D-131, §E.81) preserved. T1–T32 and T21A APPROVED; **T33 is next pending and NOT authorized.** S01 remains IMPLEMENTING, no final acceptance. Approval record: `docs/seasontasks.md` §E.82/D-132. No commit/push/cleanup. STOP.

> **Previous S01 checkpoint (2026-11-17, D-131; superseded by D-132): T32 `[ ] AWAITING_OWNER_APPROVAL` after bounded test-only corrections.** Backend **1,479 PASS / 0 FAIL / 0 ERROR**; SQL **50 PASS**; MyPy clean (194 files); frontend **962/962** twice; TypeScript/ESLint/build/security scan PASS; OpenAPI export identical to the frozen snapshot. Corrections touched only three test files (T21A control clone from `dms_ctl_tpl`; production account-admin gate installed in `auth_context`; lazy module preloaded in one T31 case). `openspec validate` NOT_RUN; **authenticated live-backend integration NOT RUN**. T31 remains `[x] APPROVED D-129`; T33 not authorized or started; S01 remains IMPLEMENTING, no final acceptance. Evidence: `docs/seasontasks.md` §E.81/D-131. No commit/push/cleanup. STOP for owner approval of T32.

> **Previous S01 checkpoint (2026-11-17, D-130; superseded by D-131): T32 `[ ] BLOCKED` after owner-authorized execution.** Backend **1,422 PASS / 1 FAIL / 56 ERROR of 1,479**; SQL **50 PASS**; MyPy clean (194 files); frontend first run **961 PASS / 1 FAIL** (intermittent; rerun 962/962); TypeScript/ESLint/build/security scan PASS; OpenAPI export identical to the frozen snapshot. Failures: T21A lifecycle fixture vs T26 account-admin key reference (56 errors), RBAC-008 anti-escalation 503≠404, one intermittent frontend timing failure. Nothing fixed, weakened or waived. `openspec validate` NOT_RUN; **authenticated live-backend integration NOT RUN**. T31 remains `[x] APPROVED D-129`; T33 not authorized or started; S01 remains IMPLEMENTING, no final acceptance. Evidence: `docs/seasontasks.md` §E.80/D-130. No commit/push/cleanup. STOP for owner direction.

> **Previous S01 checkpoint (2026-11-17, D-129; T31 approval unchanged): T31 `[x] APPROVED` / closed.** The owner approves T31 on the unchanged D-128 evidence: **85 files / 962 PASS / 0 FAIL / 0 SKIP**, all prior cases and the five original reproducing assertions retained/passing; TypeScript/ESLint/build/scans PASS; browser simulated integration **15 PASS / 0 FAIL**. **Authenticated live-backend integration remains NOT RUN; synthetic HTTP is not live evidence.** Prior BLOCKED record (D-127, §E.77) and correction record (D-128, §E.78) preserved. T1–T31 and T21A APPROVED; **T32 is next pending and NOT authorized; T33 pending.** S01 remains IMPLEMENTING, no final acceptance; milestone "Frontend integration verified" not complete. Approval record: `docs/seasontasks.md` §E.79/D-129. No commit/push/cleanup. STOP; older checkpoints below are historical.

> **Previous S01 checkpoint (2026-11-17, D-128; superseded by D-129): T31 `[ ] AWAITING_OWNER_APPROVAL`.** Owner-authorized targeted F1/F2/F3 corrections implemented and verified: **85 files / 962 PASS / 0 FAIL / 0 SKIP**, all prior cases and the five original reproducing assertions retained/passing. TypeScript/ESLint/build/scans PASS; browser simulated integration **15 PASS / 0 FAIL**. **Authenticated live-backend integration NOT RUN; synthetic HTTP is not live evidence.** T30 remains `[x] APPROVED D-126`; prior T24–T30 and §E.77 failure evidence/frozen API/backend/PostgreSQL unchanged. S01 remains IMPLEMENTING, no final acceptance; T32/T33 not authorized or started. New evidence: `docs/seasontasks.md` §E.78/D-128. No commit/push/cleanup. Owner acceptance followed in D-129 (above); older checkpoints below are historical.

> **Historical S01 checkpoint (2026-11-17, D-127; superseded): T31 `[ ] BLOCKED` after owner-authorized frontend verification.** Baseline 932 PASS; final **948 PASS / 5 FAIL / 0 SKIP, 84 files**, original 932 retained/passing. Three uncorrected defects: unauthorized Unit controls, late audit-cache repopulation and stale CSRF resync across accounts. TypeScript/ESLint/build/source-bundle scans PASS; browser simulated integration **13 PASS / 2 FAIL**. **Authenticated live-backend checks NOT RUN; mocked tests are not live integration evidence.** T30 remains `[x] APPROVED D-126`; T24–T30 evidence and frozen contract preserved; S01 remains IMPLEMENTING, no final acceptance. T32–T33 not authorized or started. Evidence/proposed corrections: `docs/seasontasks.md` §E.77; STOP for owner review. The older checkpoint below is history predating T31 authorization.

> **Historical S01 checkpoint (2026-11-17, D-126; superseded):** **T30 minimal Platform Administration panel owner-approved (D-126, `[x]`; evidence `docs/seasontasks.md` §§E.75–E.76; live-backend checks NOT RUN); T31 is the next pending task and is not authorized.** Earlier: **T29 Usuarios and Permisos screens owner-approved (D-124, `[x]`; evidence `docs/seasontasks.md` §§E.73–E.74; live-backend probes NOT RUN); T28 approved (D-122); T30 is the next pending task and is not authorized.** Earlier: **T27 frontend session layer, login screen and client state owner-approved (D-120, checkbox `[x]`; evidence `docs/seasontasks.md` §§E.69–E.70); T28 is the next pending task and is not authorized.** Earlier in this checkpoint: T26 actual local cutover and bounded account-runtime correction executed, verified and **owner-approved** (D-118, checkbox `[x]`); real `p2` is 0031, DMS-Telecom ACTIVE, ten approved provisional accounts operational through the loopback S01 API. T24/T25 approvals and frozen artifacts preserved. Actual evidence: `docs/seasontasks.md` §§E.66–E.68. Task approval does not by itself accept S01 or authorize progression; earlier snapshots below retain their historical meaning.

> **Document type:** Operational roadmap and execution ledger (not a constitutional amendment, canonical requirement specification, or substitute for an OpenSpec change).
>
> **Version:** 1.0 — Initial planning draft  
> **Target repository location:** `docs/Seasons.md`  
> **Project:** P2 / DMS-TELECOM WMS PRO  
> **Execution strategy:** Backend-first → Database → API → Contract Freeze → Frontend → Verification  
> **Implementation seasons:** **6**, each executing its own **9-phase SDD lifecycle**.  
> **Authorization:** Only the project owner may approve scope, authorize implementation, accept a completed season, or approve progression to the next season. An agent may record an approval only **after receiving an explicit owner instruction**.

---

## 0. Purpose and operating contract

This file gives AI agents a small, orderly **execution horizon** rather than a single enormous implementation prompt. It identifies the pending work, its dependency order, the documents to read, the outputs to produce, the tests to run, and the circumstances in which a season may be marked successful.

**This is a planning document, not permission to implement anything.** Agents MUST first inspect the existing code and canonical specifications, prepare the approved OpenSpec change, resolve uncertainties with the owner, and then implement only the authorized tasks. A season may be technically ready yet remain **AWAITING_OWNER_APPROVAL**.

### 0.1 Terminology: “season” versus SDD “phase”

- A **season** is one of the six bounded business/technical work packages in this document (`S01`–`S06`).
- An **SDD phase** is one of the nine governance steps defined in the project's agent instructions.
- Each season applies all nine phases. **Do not** rename SDD phases, invent Phase 0 or Phase 3.5, or treat the six seasons as replacements for the nine phases.
- Phases 1 (Constitution) and 2 (Agent Context) normally mean **revalidation of the approved shared sources**, not rewriting them for each season.
- Phase 9 (Evolution) allows preparation of the next proposed change **only after** the prior season has been accepted by the owner, unless the owner explicitly authorizes parallel discovery that does not change code.

### 0.2 Source documents and authority

Before preparing *each* season, read and reconcile the following repository resources:

| File / location | Role in execution | Usage constraint |
| --- | --- | --- |
| `docs/constitution.md` | Constitutional engineering and domain invariants | Binding version: **v3** (six principles), ratified by the owner 2026-12-02 (D-137; record `openspec/changes/archive/2026-12-02-constitution-v3/`, which maps former v2 `§` anchors to v3 principles). v2 `§` references in dated entries are historical. |
| `AGENTS.md` (verify actual path and contents; supersedes the former `.agents.md`) | Operational agent instructions; the nine-phase Season lifecycle is defined in §2 below | Use the **actual repository file**, not an assumed filename; honor any other relevant root or nested agent instructions. |
| `.opencode/agents/` | Specialist subagent prompts and authority boundaries | Read the agents actually available before delegating. Do not invent missing roles or assume an agent can approve its own work. |
| `openspec/specs/` | Historical pre-S01 master specs (not authority per `AGENTS.md`) | Read as the record of existing behavior a Season must preserve or modify; the active Season change's `spec.md` is canonical for its requirements, and the archived S01 change remains the approved identity/tenant/RBAC baseline. |
| `openspec/changes/` | Active changes / proposals / deltas / tasks | Use the repository's established OpenSpec naming, schema and archiving conventions. |
| `docs/Design Observation 2.txt` | **Pending business change intent** | Preserve requested Spanish labels, rules, formulas and scope. Do not rewrite this source as an implementation artifact. |
| `docs/Structure.txt` | **Pending UX/UI and technical integration reference** | Treat sample TypeScript/JSX as illustrative, not proof of production readiness or authority to replace existing architecture. |
| `docs/DMS_TELECOM_DEMO_VISUAL_OPCION_C.html` or the actual Option C filename | Visual and interactive reference | Browser-only simulation, not a production data, permissions, session, MFA or report implementation. |
| Current repository code | Baseline application behavior | Existing General, FO, Unit, Transfer, Report and Audit behavior MUST be preserved unless expressly included in an approved change. The running repository and tests decide current implementation status. |

**Authority precedence:** applicable ratified Constitution → approved canonical OpenSpec requirements and active approved deltas → subordinate architecture/design specifications → code → verified test evidence → illustrative HTML demo. This roadmap is a **coordination layer** and SHALL NOT override any source higher in this hierarchy.

**Repository path check:** The provided IDE screenshot showed `docs/constitution.md`, `docs/Design Observation 2.txt`, `docs/Structure.txt` and a root `.agents.md` (since superseded by `AGENTS.md`); **do not rename or duplicate `AGENTS.md` without explicit authorization**. The exact HTML filename may include a suffix. Resolve paths by inspection.

### 0.3 Baseline and scope protection

1. Before drafting a season, build a **current-state inventory**: `IMPLEMENTED_AND_VERIFIED`, `IMPLEMENTED_UNVERIFIED`, `PARTIAL`, `DEMO_ONLY`, or `PENDING` for each proposed capability. Base classification on inspected code, migrations, APIs, existing tests and the current application; not on the prototype alone.
2. Do **not** recreate an already functional subsystem merely because it appears as a screen or sample function in Option C.
3. Do **not** delete, rewrite or replace functional **Inventario FO**, **Inventario por Unidad**, **Transferencias**, **Reportes** or **Auditoría** outside the authorized delta. Preserve existing inventory transactions, official templates, movement semantics, ledger immutability and stock non-negativity.
4. Keep engineering specifications in **English**; retain approved user-facing Spanish nomenclature and report labels exactly as specified.
5. Existing PostgreSQL transactional boundaries and stored functions remain authoritative until a separate, approved architecture change demonstrates another safe mechanism. Do not move stock mutation into browser code.
6. No secret, demo account, clear-text password, localStorage security state, static mock metric, fixed demo tenant, or HTML-only role check is acceptable evidence of a secure production implementation.
7. No batch of unrelated cosmetic “improvements” is authorized. Preserve Option C styling only where a season explicitly touches the corresponding interface.
8. Separate **existing functionality**, **pending change**, **proposed design choice**, and **unresolved decision** in every plan and report.

---

## 1. Six-season execution map

| ID | Season | Primary dependency | Outcome / completion boundary | Status |
| --- | --- | --- | --- | --- |
| `S01` | Identity, Tenant, Authentication & RBAC | Approved baseline and access specification; ratified Constitution §3.4 (v2; now principle 5 and the approved S01 spec) | Central identity/control database + independent operational PostgreSQL database per tenant, secure routing/provisioning/migrations/isolation + trusted RBAC and administrative Users/Permissions UI | `ARCHIVED` (accepted D-136; archived D-138) |
| `S02` | Three-State Stock Health & Notifications | `S01` permissions and tenant context | Deterministic stock color rules + authorized, lifecycle-managed alerts | `APPROVED_FOR_IMPLEMENTATION` (D-145) |
| `S03` | Direct Unit Consumption, Folios & Activities | `S01`; shared inventory transactions | One-step closure + folio-linked consumption and activities | NOT_STARTED |
| `S04` | Official XLSX Report Adjustments | `S03`; existing reporting infrastructure | Targeted official templates and correct amount/column mappings | NOT_STARTED |
| `S05` | Configuration Navigation & Catalog Relocation | `S01`; existing catalog functions | Existing category/U.M. management relocated, secured and regression-verified | NOT_STARTED |
| `S06` | Analytical Metrics Dashboard | `S01`–`S05` reliable sources | Real and scope-correct stock distribution, coverage and valuation | NOT_STARTED |

### 1.1 Dependency and change sequencing

```text
Approved constitutional + agent baseline
                 |
                 v
S01 Identity / Tenant / Authentication / RBAC
                 |
                 v
S02 Stock Status / Authorized Notifications
                 |
                 v
S03 Direct Unit Consumption / Folios / Activities
                 |
                 v
S04 Existing XLSX Report Adaptations
                 |
                 v
S05 Configuration / Existing Catalog Relocation
                 |
                 v
S06 Real Metrics & Analytics
                 |
                 v
Owner accepts overall delivery; next evolution proposal may be opened
```

**Default:** one active implementing season at a time. The owner may authorize a different order only through a recorded dependency/risk assessment. An agent MAY research downstream seasons without modifying code or claiming that work is approved.

### 1.2 Scope boundary for the six seasons

The six seasons cover only the still-pending features reflected in the pending `Design Observation 2.txt`, pending `Structure.txt`, and the compatible constitutional constraints. They **do not** authorize a new greenfield WMS, wholesale redesign of pre-existing modules, full SaaS platform rollout, billing, fleet GPS, a new inventory movement model, or unrelated cloud infrastructure changes. If a season reveals a genuinely necessary dependency not described here, document it as an **explicit scope-change proposal** for owner approval; never quietly add it to `tasks.md`.

---

## 2. Standard nine-phase SDD lifecycle — REQUIRED FOR EVERY SEASON

For `S01` through `S06`, the agent MUST use the following exact lifecycle names and gates. The same season-specific OpenSpec change should be used from specification through acceptance and archive.

| SDD phase | Required action | Minimum auditable evidence | Approval / stop rule |
| --- | --- | --- | --- |
| **1. Constitución** | Read `docs/constitution.md`; confirm the ratified version (v3, D-137); check applicable invariants. | Source version/path, ratification status, applicable clauses and identified conflicts. | **STOP** if constitutional authority is unclear or the change violates binding rules. |
| **2. Contexto Agente** | Read actual `AGENTS.md`, relevant subagents, existing specs, live code, migrations, tests and the season's source sections. | Current-state map; affected files/modules; preserved behavior; selected agent responsibilities. | **STOP** for missing source-of-truth context or an unresolved existing-vs-pending contradiction. |
| **3. Especificación** | Draft an OpenSpec change (`proposal.md`, applicable `spec.md`, EARS requirements and acceptance mapping per actual repo conventions). Assign **unique** `[REQ-<DOMAIN>-<NUMBER>]` IDs; do not collide with existing IDs. | Proposed scope, in/out, requirements and evidence IDs, migration/compatibility risks. | Present change scope to owner; no implementation before approval. |
| **4. Clarificación** | Record every ambiguous rule, edge case and conflict; make decisions explicit instead of inventing requirements. | Decision log or clarification section with `OPEN/RESOLVED`, alternatives, owner decision and date. | **STOP** at unresolved decisions that affect data, security, finances, operations or acceptance tests. |
| **5. Planificación** | Prepare backend-first `plan.md`: schema/transactions → APIs/services → tests → contract freeze → UI → acceptance/rollback. Map changed files and dependencies. | Architecture reasoning, incremental migration plan, risk and test matrix, contract freeze point. | Request owner approval of the plan before coding. |
| **6. Tareas** | Prepare narrow `tasks.md` with independently verifiable ordered tasks; include owners/agents and test commands. | Task checklist, acceptance IDs, no more work than approved scope. | Only tasks approved for this season are executable. Each task needs its own owner authorization (see the change's `tasks.md` execution protocol). |
| **7. Implementación** | Execute approved tasks in sequence: **DB → API → backend validation → contract freeze → frontend → frontend validation**. | Committed diffs or working-tree references, migrations, OpenAPI/schema contract, tests and screenshots where relevant. | Do not continue after a failed gate; no unrelated refactoring or silent contract changes. |
| **8. Validación y Auditoría** | Run relevant automated tests, security/tenant checks, regression tests, static/build checks, OpenSpec validation, domain-specific acceptance and drift audit. Submit results to owner. | Exact commands, pass/fail logs, requirement-to-test traceability, unresolved issues, rollback instructions and demo/production truthfulness. | Agent reports **AWAITING_OWNER_APPROVAL**; only explicit owner acceptance permits `COMPLETED_APPROVED` and formal archive. |
| **9. Evolución** | After approval, archive the accepted OpenSpec change by the repository's formal process; record links/commit ID in this ledger and prepare the next season's discovery. | Archive identifier, canonical spec update (if applicable), approval record, next season prerequisites. | **No automatic activation of the next season.** Owner must authorize its scope separately. |

### 2.1 Required work products per season

Within the relevant, convention-compliant `openspec/changes/<season-change-id>/` directory (the exact change ID is chosen after inspecting the repository):

- `proposal.md`: justification, current-vs-target behavior, precise scope, compatibility and risks.
- `spec.md` or delta files organized as the repository requires: **requirements** and **acceptance criteria** (formal EARS) distinguished from design.
- `plan.md`: bounded backend-first technical design and migration plan.
- `tasks.md`: actionable small tasks with linked requirement IDs and verification steps.
- `clarifications.md` / `decisions.md` / QA evidence: use the existing canonical repo conventions, not a parallel documentation system if one already exists.
- **Owner rule (2026-11-04) — five artifacts per season change:** `proposal.md`, `spec.md`, `ears.md`, `plan.md` and `tasks.md` (the latter produced in phase 6 from the approved specification and plan). This **adds to, and does not reduce,** the three artifacts required by the former `.agents.md` §6 (`spec.md`, `plan.md`, `tasks.md`; superseded by `AGENTS.md`). `spec.md` is the canonical requirements source; `ears.md` is a derived artifact kept one-to-one with it and is not an independent authority. Requirement identifiers are `[REQ-<DOMAIN>-<N>]`; task identifiers remain `T1..Tn` (cross-referenced as `S0X/Tn` in `docs/seasontasks.md`).
- Tests, migration files, implementation diffs, API contracts, build evidence and approval evidence as appropriate.

**Sizing heuristic, not a rigid arbitrary cap:** Aim for one coherent change set with about 3–7 meaningful backend tasks and one narrowly scoped frontend integration block where feasible. Split large tasks or create *owner-approved subchanges* if that boundary would otherwise produce unreadable specs. Never omit a needed requirement/test solely to satisfy a numerical limit.

### 2.2 Within-phase implementation ordering and contract freeze

```text
Inspect baseline and approved requirements
  -> Migration/DB constraints and functions where needed
  -> Backend/domain service and API endpoints
  -> Backend tests + authorization + invariants
  -> OpenAPI/schema, error, permission and payload contract review
  -> OWNER/REVIEWER-CONFIRMED CONTRACT FREEZE (as designated in plan)
  -> Frontend integration using the frozen contract
  -> Unit/integration/E2E/regression checks
  -> QA + audit + evidence package
  -> Explicit owner acceptance
  -> Archive + update Seasons.md
```

If a frontend task uncovers a broken API contract, **STOP**, file a change/clarification against the same approved scope, revise backend/tests and formally re-freeze the contract before continuing. Do not compensate with unsafe frontend-only business logic.

### 2.3 Baseline and final QA rules

For every season:

- Record `git status`, branch, HEAD, existing uncommitted changes and relevant pre-season test baseline before any write. Do not overwrite uncommitted work.
- Compare before/after behavior for modules not in scope. Regression failures remain blocking.
- Respect Constitution principle 4 (evidence before completion): all **applicable** mapped suites pass, builds/type checks and spec validation pass, and invariants remain enforced. Determine the correct project commands from the actual repo; never pretend that an example command was executed.
- Check stock non-negativity, immutable audit trails, authorization/tenant boundaries, atomicity, concurrency and idempotency whenever a season can affect them.
- Record actual test results and limitations honestly (`PASS`, `FAIL`, `NOT_RUN` with reason); screenshots or code review alone are not test evidence.
- Owner approval is **separate from** technical verification. Neither an AI review nor a green test suite is approval by the owner.

---

## 3. Season S01 — Identity, Tenant, Authentication & RBAC

**CURRENT — T25 APPROVED / CLOSED; API CONTRACT FROZEN (2026-11-16, D-116).** The owner explicitly confirms T25 on the unchanged D-115/§E.57 evidence: backend **1,232 PASS**, SQL **50 PASS**, zero failures/errors/skips, complete 74-module coverage with the 18 contract cases included; 101 authorized changes; four fresh scoped reviewer PASS for `openapi.snapshot.json` SHA-256 `5759afb416ca6ed52be5bfb0561521db0d2cb4a83a4406420ad66313a858e141`. Full MyPy remains FAIL with eight existing B-008 errors only (187 files, zero new); no global type/build/release or final S01/production certification is claimed. T24 remains `[x]` D-114 rehearsal-only; T25 `[x]`; T26+/frontend unauthorized. Any later contract change reopens T25. Approval: `docs/seasontasks.md` §E.58/D-116. **B-008 was subsequently RESOLVED under D-117 (§E.59): global MyPy clean across 187 files, frozen T25 artifacts unchanged.** Earlier notices below are historical.

**PREVIOUS — T25 SEVEN-RESPONSE EXCEPTION APPROVED D-115; INCOMPLETE REGRESSION BLOCKS FREEZE (2026-11-16).** The owner explicitly approved exactly the seven automatic `422 HTTPValidationError` removals, recorded in active `t25.approved-exceptions.json`, plan §4 and `docs/seasontasks.md` §E.55. All 101 differences are authorized and focused contract tests pass 18/18. The full backend run was terminated by the 1,200-second tool timeout without final summary/JUnit (last progress 93%); no full PASS or retry. Both disposable clusters stopped. SQL/static suites and fresh required reviewer signoffs deferred; T25 stays `[ ]` BLOCKED, API **NOT FROZEN**. T24 remains `[x]` D-114, rehearsal only; T26+/frontend unauthorized. Execution evidence §E.56 and `t25.validation-results.json`; earlier notices below are historical. STOP for owner review.

**PREVIOUS — T25 OWNER-AUTHORIZED, BLOCKED AT CONTRACT-DIFF GATE (2026-11-16).** All prerequisites T20/T21/T21A/T22/T23/T24 APPROVED; T24 stays `[x]` under D-114 as a rehearsal only. Authentic pre-S01 code `c9b74ae…` was reconstructed and diffed against the actual current OpenAPI: 16 planned operations and 22 supporting schemas added; 58 approved `X-Actor` header removals; **seven legacy GET `422` response removals with no listed approved exception**. Actual `@arq-reviewer` confirms the blocker; other signoffs and backend regressions NOT_RUN at the owner's explicit stop gate. T25 stays `[ ]` `BLOCKED`; API **NOT FROZEN**. Owner resolution required; T26+, real cutover and frontend unauthorized. Evidence: active `t25.contract-review.md` / `t25.contract-diff.json`, `docs/seasontasks.md` §E.54. Earlier status notices below are historical; no production certification is implied.

**PREVIOUS — T24 APPROVED / CLOSED AS A RESTORED-COPY REHEARSAL (2026-11-16, D-114).** The owner explicitly approves T24 as a completed restored-copy migration rehearsal on the verified Phase B, Phase C (`PHASE_C_REHEARSAL_PASS`, §E.50) and isolated acceptance follow-up (`T24_ACCEPTANCE_FOLLOWUP_PASS`, §E.52) evidence; checkbox `[x]`. **Rehearsal acceptance is not production certification** (`production_certified: false`; `test_only_activation: true`): no real `p2` cutover, Tenant #1 registration in the real control database or real account was performed. The real-database clauses of AC-MIGR-006.1 and AC-TENANT-006.1 (database keeps the name `p2`) and the real-account inputs are carried forward to T26, unmet and unauthorized. AC-MIGR-009.1 evidence is the pre-existing `backend/tests/test_migracion_0031.py`, not re-executed. T25–T33 remain pending/unauthorized. Approval record and evidence: `docs/seasontasks.md` §§E.50–E.53/D-114. Earlier T24 snapshots below are historical.

**CURRENT — T23 APPROVED / CLOSED; T24 AUTHORIZED ONLY, BLOCKED AT OWNER-INPUT GATE (2026-11-12, D-113).** T23 `[x]` accepts the unchanged D-112 / §E.45 suite and results: 6 provisioning + 4 migration critical tests, focused 10 PASS, related 160 PASS, full backend 1151/0/0, SQL 50/0/0, focused MyPy clean and full MyPy eight B-008 only, on disposable T6 PostgreSQL. T24 was explicitly authorized only; dependencies T7 D-046, T8 D-050, T11 D-056, T12 D-058 and T13 D-060 are APPROVED, but execution stopped before implementation because the mandatory owner-supplied actor→login→role list is absent from the authorization and the repository. T24 remains `[ ]` **`BLOCKED`**; no code, test, restored-copy rehearsal, database or real-`p2` operation was performed. T25–T33 remain pending/unauthorized. Evidence: `docs/seasontasks.md` §E.46. **STOP for owner input.** All earlier status snapshots below are historical and superseded by this notice.

**PREVIOUS — T23 IMPLEMENTED / VERIFIED, `AWAITING_OWNER_APPROVAL` (2026-11-12, D-112; explicit T23-only Build authorization).** New `backend/tests/test_aprovisionamiento.py` (6 critical tests) and `backend/tests/test_migraciones_tenants.py` (4 critical tests) verify end-to-end tenant-B provisioning/idempotence, per-step failure/retry, runtime-role denials, metadata-only verification, CLI activation/routing, CLI-runner equivalence, A/B manifest independence, unexpected-revision isolation, control-chain independence and canonical 0031 schema equality, on disposable T6 PostgreSQL only. Focused **10 PASS**, related **160 PASS**, full backend **1151/0/0** (1141 baseline + 10), SQL **50/0/0**, focused MyPy clean and full MyPy eight B-008 only. Checkbox held `[ ]`; T24–T33 pending/unauthorized; no production/canonical change, commit or branch. Evidence: `docs/seasontasks.md` §E.45.

**PREVIOUS — T22 APPROVED / CLOSED; T23 AUTHORIZED ONLY, NOT STARTED (2026-11-12, D-111).** T22 `[x]` accepts the unchanged D-110 / §E.43 suite and results: 7 critical tests, focused 7 PASS, related 251 PASS, full backend 1141/0/0, SQL 50/0/0, focused MyPy clean and full MyPy eight B-008 only, on disposable T6 PostgreSQL. T23 remained `[ ]` `AUTHORIZED`; dependencies T11 D-056, T12 D-058, T13 D-060 and T19 D-072 are APPROVED, and the mandatory acceptance mapping is recorded in `docs/seasontasks.md` §E.44. No implementation, test, database, production/canonical, commit or branch change was made in that approval turn; T23 started only after the owner explicitly authorized the mode transition. T24–T33 remained pending/unauthorized.

**PREVIOUS — T22 IMPLEMENTED / VERIFIED, `AWAITING_OWNER_APPROVAL` (2026-11-11, D-110; explicit T22-only authorization).** New `backend/tests/test_aislamiento_tenants.py` (7 critical tests) verifies overlapping A/B identifiers, read/write isolation with B checksum preservation, forged header/path/query/body selectors, deactivated/expired/revoked identity, forged Unit scope, anonymous/PA boundaries, concurrency/pool reuse and fail-closed control outage/missing mapping/non-ACTIVE/tenant outage/revision mismatch with no default tenant, on disposable T6 PostgreSQL only. Focused **7 PASS**, related **251 PASS**, full backend **1141/0/0** (1134 baseline + 7), SQL **50/0/0**, focused MyPy clean, full MyPy eight B-008 only. T22 checkbox held `[ ]`; T1–T21/T21A remained APPROVED; T23–T33 were pending/unauthorized; no production/canonical change, commit or branch. Evidence: `docs/seasontasks.md` §E.43.

**PREVIOUS — T21A and T21 APPROVED / CLOSED (2026-11-11, separate owner decisions D-108/D-109).** T21A `[x]` accepts D-107 / `docs/seasontasks.md` §E.41 implementation, verification, completed AC-P09-C and documented limitations (D-108). T21 `[x]` separately accepts its original D-100 / §E.37 evidence together with T21A's completed residual coverage (D-109). Both evidence records remain separate and unchanged; T1–T20 and prerequisite D-106 approvals are preserved. All T22 dependencies are APPROVED: T14 D-062, T16 D-066, T6 D-048, T21 D-109 and T21A D-108. **T22 remains PENDING/unauthorized and not started; STOP for separate owner authorization.** S01 remains `IMPLEMENTING`; T23–T33 pending/unauthorized. B-008, P13's absent numeric pool-release bound, OpenSpec tooling, T25 freeze and later release/deployment gates remain unchanged. Approval/dependency record: §E.42. All earlier status snapshots below are historical and superseded by this notice.

**CURRENT — T21A IMPLEMENTED / VERIFIED, `AWAITING_OWNER_APPROVAL` (2026-11-11, D-107; D-106 authorization).** Restricted lifecycle API and AC-P09-C completion verified on actual runtime/disposable PostgreSQL: focused 56 PASS, cross-module 170 PASS, full backend **1134/0/0**, SQL **50/0/0**, focused MyPy clean, full MyPy eight B-008 only. Checkbox `[ ]`; no T21/T21A acceptance inferred. Prerequisite D-104/D-105 was approved by owner D-106; T1–T20 approvals and T21's original partial evidence/status are preserved. T22–T33 remain unauthorized, T25 freeze still future. Exact evidence, traceability and limitations: `docs/seasontasks.md` §E.41. Earlier paused/in-progress summaries below are historical. **STOP for explicit owner approval.**

**CURRENT — Runtime prerequisite correction verified, awaiting owner approval (2026-11-11, D-104/D-105).** Scope was only the D-103 control-runtime grant correction. Exact column privileges, actual `dms_control_rt` SQL/HTTP, denied operations, repeatability and atomic bootstrap audit evidence are in `docs/seasontasks.md` §E.40: relevant regression 219 PASS, SQL 50 PASS, focused MyPy clean, full MyPy eight B-008 only. T21A remains unchecked and BLOCKED/paused until explicit prerequisite acceptance and authorization to resume; no lifecycle endpoint or T22 work. T1–T20 approvals and T21 awaiting approval/AC-P09-C partial are preserved. Earlier blocked/pending annotations below are historical; STOP for owner approval.

**CURRENT — T21A BLOCKED (2026-11-11, D-102/D-103).** Owner accepted D-101 and explicitly authorized T21A only. Actual bootstrap runtime privilege verification on disposable PostgreSQL reproduced missing organization SELECT/UPDATE and account/session SELECT; five statements denied `42501`. The D-101 missing-grant owner gate is active: no endpoint/test/grant/bootstrap implementation, no T21A completion/approval. T1–T20 remain APPROVED; T21 stays `AWAITING_OWNER_APPROVAL`/AC-P09-C partial; T22–T33 remain unauthorized. Stop for a narrowly scoped owner decision on control-runtime grants; `docs/seasontasks.md` §E.39. Earlier D-101 pending/unauthorized annotations are historical.

**CURRENT — T21A governance amendment approved (2026-11-11, D-101).** T1–T20 remain APPROVED, including T19 D-072. T21 remains `AWAITING_OWNER_APPROVAL` (`[ ]`) with AC-P09-C partial; existing evidence is preserved. **T21A — Organization Lifecycle State-Change API and AC-P09-C Completion** is inserted before T22, `PENDING` and not authorized to implement. Its restricted PA/MFA lifecycle contract and session/in-flight clarifications are approved in the active S01 artifacts. The owner permits future separately authorized T21A execution before T21 approval only under the explicit exception in `tasks.md`. **T22 requires T21 and T21A APPROVED and separate authorization**; T25 explicitly depends on T21A. T22–T33 remain pending/unauthorized with their original numbering. Earlier missing-interface/pending-decision and task-state summaries below are historical; plan approval does not claim implementation or complete AC-P09-C evidence. See `docs/seasontasks.md` §E.38; STOP for T21A implementation authorization.

> **Precedence note (2026-11-04, status/evidence annotation; the scope text below is unchanged — §9.4).** The approved S01 change (`openspec/changes/2026-11-s01-identidad-tenant-rbac/`; `spec.md` v3.1 approved at Checkpoint A) takes precedence over this roadmap wherever they differ (§0.2). In particular: one company = one tenant (Tenant #1 = DMS-Telecom on `p2`); each operational account belongs to exactly one organization; a separate Administrador de Plataforma exists; roles are Administrador de Plataforma, Administrador de Organización, Supervisor Zonal (assigned Units; no Zone entity) and Técnico Cuadrilla; there is **no organization selector at login and no tenant switching** for operational accounts (the header shows a read-only organization indicator), so the S01.1/S01.3/S01.4/S01.5 wording about eligible tenants, selectors, switching and multi-tenant membership does not apply; tenant lifecycle is PROVISIONING / PENDING_ADMIN_ACTIVATION / ACTIVE / FAILED / SUSPENDED; the S01.3 clarifications are resolved by decisions C1–C23 and Q1–Q12 (`spec.md` §9). Checkpoints A/B are approved; T1–T10 approved/closed (D-033/D-035/D-038/D-040/D-042/D-046/D-048/D-050/D-052/D-054); T11 was authorized alone, executed/verified and approved (D-056); T12 was authorized alone, executed/verified and approved (D-058); T13 was authorized alone, executed/verified and approved (D-060); T14 was authorized alone, executed/verified and approved (D-062); T15 was authorized alone, executed/verified and approved (D-064); T16 was authorized alone, executed/verified, corrected for F1–F6, independently revalidated and approved (D-066); T17 was authorized alone, executed/verified and approved with transfer-read option A (D-068); T18 was authorized alone, executed/verified and approved (D-070); T19 was explicitly authorized alone (Platform and Audit API only), executed/verified and awaits owner approval (D-071); T20–T33 remain pending; execution stopped, no next task authorized.

**Priority:** 1 / 6 · **Initial status:** NOT_STARTED  
**Goal:** Establish trusted, server-enforced identity and organizational/resource authorization **on the mandatory hybrid database-per-tenant architecture**: one central identity/control database plus one independent operational PostgreSQL database per organization.  
**Source focus:** `Design Observation 2.txt` → *Inicio Sesion Usuario*, *Configuración → Usuarios / Permisos*, *Inventario general* (tenant/user selectors) and its approved database-distribution reference; `Structure.txt` → Gap Analysis *Inicio de Sesión y RBAC*, *Top Navigation Bar*, *5.1*, *5.4* and its approved architecture reference; `constitution.md` → **§3.4 (mandatory database topology)**, §§3–4, 9, 10, 11, 12.

**Constitutional prerequisite:** S01 MUST implement Constitution §3.4 **once its amendment is ratified**. If the checked-in `docs/constitution.md` still says *Proposed Amendment* and ratification evidence is absent, the agent MUST mark this as `BLOCKED` for implementation, request formal ratification, and perform discovery/specification only as authorized. The topology is **not an open choice among shared tables, shared schemas, and independent databases**. Ratification controls when it becomes binding; this roadmap does not ratify it by itself.

**T21 IMPLEMENTED / VERIFIED — 2026-11-11, `AWAITING_OWNER_APPROVAL` (not approved; checkbox `[ ]`).** T1–T20 approved/closed; T22–T33 pending/unauthorized. AC-P09-A/B/D/E/F verified; **AC-P09-C partial** (PA provisioning request/query, PA-visible `SUSPENDED`, no operational access/tenant checkout/operational role; the create→provision→verify→suspend lifecycle transition has no approved interface and remains pending an owner decision). Focused T21 79/0/0, cross-module 184/0/0, full backend 1031/0/0, SQL 50, MyPy eight B-008 only; disposable T6 only; no production/canonical change; no commit (`docs/seasontasks.md` §E.37).

**T20 APPROVED / CLOSED (2026-11-10, D-099) — supersedes every T20 status annotation below.** T1–T20 approved/closed; T21–T33 pending and unauthorized; next in sequence T21 (not authorized). Backend 952/0/0, SQL 50, MyPy eight B-008; limitations preserved for T21/T22/T25 and B-008 (`docs/seasontasks.md` §E.36).

**Latest (2026-11-10, D-097/D-098):** independent-audit findings **F1/F2 corrected and verified** (tests only): the retired section-scope test now proves General/FO read grants never authorize stock administration (exact denial, no mutation, correlated audit, OA control); E03/E04 audit assertions check exact tenant, target, correlation = `X-Trace-Id` and timestamp. Backend **952/0/0**, SQL **50**, MyPy **eight B-008 only**. T20 stays **`[ ]`, awaiting explicit owner acceptance**; evidence `docs/seasontasks.md` §E.35. T21–T33 unauthorized; no commits.

**Latest (2026-11-10, D-095/D-096; supersedes the E05/E06 stop below):** E05 and E06 Option 1 **APPLIED**. Full backend **952 PASS / 0 FAIL / 0 ERROR** (918 baseline IDs retained, all 66 baseline failures recovered, zero regressions), SQL **50 PASS**, MyPy **eight B-008 only**. T20 is **`[ ]` unchecked/unapproved, awaiting the owner's explicit acceptance** (`AWAITING_OWNER_APPROVAL`); evidence in `docs/seasontasks.md` §E.34, including the review of `test_scope_general_sin_alcance…` (unchanged; section-scope premise vestigial — optional owner decision). T21–T33 unauthorized; no commits/branches.

**Latest (2026-11-10, D-093/D-094; supersedes the E04 stop below):** E04 is **IMPLEMENTED and VERIFIED** (`security.py` now covers the catalog and FO-material `valor_unitario` PATCH denials; 15 focused guards). Quick-operator and multi-origin modules migrated. Backend **950 PASS / 2 FAIL / 0 ERROR** (918 baseline IDs retained, zero regressions), SQL **50 PASS**, MyPy **eight B-008 only**. T20 stays **`BLOCKED` `[ ]`**, incomplete/unapproved; **STOP at owner gates E05** (`test_REQ_P2_INV_001…`: actor literal `qa` vs R12 OA-only) **and E06** (`test_REQ_TRFM_006…`: retired section scope; observed 201) — exact evidence and proposals in `docs/seasontasks.md` §E.33. T21–T33 unauthorized; no commits/branches.

**Latest (2026-11-10, D-091/D-092; supersedes the compaction checkpoint below):** E03 is **IMPLEMENTED and VERIFIED** (`backend/app/security.py`, 19 focused guards; E01/E02/security regressions 178 PASS). Valor Unitario setup migrated. Backend **884 PASS / 53 FAIL / 0 ERROR** (same 918 IDs + 19 new, zero regressions), SQL **50 PASS**, MyPy **eight B-008 only**. T20 stays **`BLOCKED` `[ ]`**, incomplete/unapproved; **STOP at new owner gate E04** — PATCH `/api/v1/fibra/materiales/{id}` expects canonical `AUTHORIZATION_FAILED` for `valor_unitario`; proposal in `docs/seasontasks.md` §E.32. 52 quick-operator/multi-origin context cases remain. T21–T33 unauthorized; no commits/branches.

**Compaction checkpoint (2026-11-10, D-089/D-090; supersedes preceding status annotations only):** T1–T19 approved; T19/AC-P09-C limitation preserved (lifecycle verification remains T21). T20 **unchecked/incomplete/unapproved**; A01–A21/E01/E02 preserved. **E03's narrowly bounded correction is owner-authorized but NOT IMPLEMENTED/NOT VERIFIED.** Read `docs/seasontasks.md` §E.31 first after `/compact`; recover applicable governance/Git, then resume E03 in Build mode and subsequent authorized T20 migration until another mandatory gate. Latest verified baseline remains backend **852 PASS / 66 FAIL / 0 ERROR**, SQL **50 PASS**, **eight existing B-008 MyPy errors**, focused 111 files clean; 65 context failures plus E03, exact prior evidence §E.30. This checkpoint edits existing records only; no code/tests/DB mutation/commit/branch. T21–T33 unauthorized; no canonical requirement, architecture, scope or dependency change.

### S01.1 Business requirements in scope

1. Identify the signed-in **Usuario** and effective **Rol** in the header; only show allowed **Organización / Tenant** choices.
2. Support the documented business role concepts: **Administrador**, **Supervisor Zonal**, and **Técnico Cuadrilla**, with module-level `Ver`, `Crear`, `Editar`, `Eliminar` plus explicit domain actions where needed.
3. Enforce resource scope: organization, zone when configured, and explicitly assigned **Unidad / cuadrilla**. Tenant administrator permissions must not silently become platform-global permissions.
4. Support **Usuarios** administration: create, edit, activate/deactivate and assign roles and Units; preserve and respect the pre-existing modules' access rules.
5. Support **Permisos** administration: inspect/edit the authorization matrix as allowed; never give ordinary users a self-service privilege escalation path.
6. Produce an institutional login experience aligned with the seven conceptual groups described in the observation: header, optional demo-profile selection, permission summary, credentials, eligible organization, session preference, and actions.
7. Production sessions, password processing, MFA for privileged actions, login failure handling, account deactivation and tenant switching must be enforced through trusted backend/security boundaries. Demo profile switching is **only** a test/demo affordance and must not change identity through a client-side dropdown.
8. Add only the necessary **Usuarios / Permisos** navigation scaffolding under Configuración. **Catalog relocation is reserved for S05.**
9. **Mandatory central control database:** Provide one centralized PostgreSQL database for organizational identities, accounts, authentication/session-related authoritative records, memberships, roles, permissions, Unit/zone assignments as designed, and a protected tenant-to-database routing registry. Do not put operational tenant inventory into this control database.
10. **Mandatory independent operational database per tenant:** Provision a separate PostgreSQL **database** for every organization/tenant containing that organization's operational inventory, Units, stock movements, consumption, activities, and operational report records. A shared database with per-tenant `tenant_id` tables or separate schemas within one operational database is **not** an acceptable substitute.
11. **Shared physical infrastructure is allowed:** `dms_control` and tenant databases MAY run in the same PostgreSQL instance/server. Separate physical servers are NOT required by this season; preserving the ability to relocate a tenant database later is a design consideration, not permission for an unrequested deployment project.
12. **Tenant lifecycle and routing:** Tenant creation/onboarding, database provisioning, schema setup/migrations, activation, suspension, connection selection, database permissions, backups/recovery boundaries, and access failures MUST be specified and verified. Only the authenticated and authorized server-side tenant context may determine the operational database; a client-supplied name, URL, schema, or connection string cannot select it. A control-plane outage or unresolved mapping must fail closed.

### S01.2 Explicit exclusions and unchanged behavior

- No rewrite of General/FO/Unit inventory or transfer/return transaction engines.
- No full redesign of all module screens to match the HTML; implement only relevant authentication, header context and configuration interfaces.
- No presumption that branches, subsidiaries or zones are identical to independent tenants. **Database-per-tenant is mandatory under ratified Constitution §3.4**; deciding which business entities qualify as distinct tenants still requires approved domain mapping. Do not substitute a shared-table or schema-per-tenant model.
- No production use of the HTML's fictitious users, `Demo123!`, localStorage sessions or simulated MFA.
- No work on stock notifications, direct consumption, report recalculation, catalog movement or metrics beyond a minimal protected placeholder strictly required by the approved integration plan.
- No tenant-to-tenant stock transfers, cross-database joins for operational data, new distributed-transaction engine, forced separate physical servers, or unrelated SaaS billing/infrastructure work. Existing same-tenant transaction invariants MUST remain intact.
- No destructive legacy data migration, implicit tenant assignment of ambiguous records, or automatic dropping of partially provisioned databases without explicit approved recovery rules.

### S01.3 Clarifications requiring explicit decisions

- Definition of tenant versus company, branch, subsidiary and operational zone; **mapping into independent operational databases is fixed by Constitution §3.4**. Clarify only tenant boundaries, database routing mechanics, provisioning and recovery—not whether shared schemas/tables could replace independent databases.
- Can a user belong to several tenants? How is membership provisioned/revoked? Are roles tenant-scoped? Which identities are global?
- Which Unit/zone resources can each role read, edit, transfer from, or export? Distinguish admin of one tenant from platform superadmin.
- Existing production identity model, accounts and migrations: retain/extend/migrate rather than replace by assumption; identify where legacy operational data belongs and obtain owner approval for any ambiguous tenant attribution.
- Control database versus tenant database ownership of each entity; handling of shared catalogs, identity references, operational audit records, and cross-database identifiers without assuming direct PostgreSQL foreign keys across databases.
- Provisioning workflow: who can create a tenant, unique database identifiers, naming/connection registry, roles/credentials, migration baseline, activation criteria, suspended/incomplete tenant behavior, retry and compensating cleanup policy.
- Runtime connections: per-request tenant resolution, connection pools and cache invalidation, credential rotation, tenant switching, maximum connections, outage behavior, and avoidance of tenant context reuse across sessions/requests.
- Independent schema-version rollout and data migration strategy for all existing/new tenant databases, including dry runs, backfills, database-by-database tracking, rollback/restore evidence, and partial migration failures.
- Backup/restore and recovery scope for the control database and each tenant database, plus explicit boundaries for operations that could otherwise require a cross-database transaction.
- MFA enrollment, step-up frequency, recovery policy; secure session persistence and revocation rules.
- Role matrix for any sensitive action not covered by simple CRUD (e.g., stock adjustment, export, confirmation, permission modification).
- Whether demo-profile cards exist only in a non-production environment and how that environment is segregated.

### S01.4 Backend-first execution packages

**Mandatory architecture target (Constitution §3.4)**

```text
PostgreSQL instance(s) — may be on ONE physical server
├── dms_control                 [example name only]
│   ├── organizations / tenants
│   ├── identities / users / sessions
│   ├── memberships / roles / permissions / assignments
│   └── secure tenant database routing metadata
├── dms_tenant_a                [independent PostgreSQL database]
│   └── General / FO / Units / movements / consumption / activities / reports
└── dms_tenant_b                [independent PostgreSQL database]
    └── General / FO / Units / movements / consumption / activities / reports
```

Database names and table boundaries in this diagram are **illustrative**, not a new naming mandate. An organization's operational records MUST be in its own PostgreSQL database, even when instances/hosts are shared. The central database stores the data needed for identity/control/routing, **not pooled operational inventory**. The approved specs MUST define any shared/global reference data and where audit evidence is stored without violating tenant boundaries.

**DB / inventory of the current system (before migrations)**
- Inspect existing account, role, Unit, catalog, inventory, reports, audit schema, stored functions, Alembic revision history (or the repository's actual migration system), credentials and authorization checks. Produce a central-versus-tenant **data ownership matrix** for each existing entity/table.
- Identify any existing single-database operational records, map them to their correct organization with evidence, record row counts/checksums and references, and **STOP** on unmappable or ambiguously owned records. Preserve history and business invariants; no blind copy, deletion or reset.
- Specify which tables belong in the central control DB (identity, organizations, memberships, roles, permissions, authorized routing metadata) and which must reside in each independent operational tenant DB (inventory/Units/movements/consumptions/activities/reports and their operational support records). No cross-database foreign key is to be assumed.

**DB / provisioning, migrations and recoverability**
- Implement an **idempotent, authorized tenant provisioning workflow** as approved in `plan.md`: allocate a unique operational PostgreSQL database, set least-privilege DB roles/credentials, apply approved schema and initial migrations, register the database in the protected central control registry, and mark the tenant active **only after checks succeed**.
- Distinguish `PENDING/PROVISIONING/ACTIVE/FAILED/SUSPENDED` or an owner-approved equivalent for tenant lifecycle; handle retries/partial failures without exposing a half-initialized database or automatically destroying business data.
- Make migration execution **per database**, with independent revision/state tracking and a manifest of target databases, applied versions, dry-run results and failures. Establish safe sequencing for control-plane and operational schemas; a failed tenant migration MUST NOT silently mark other tenants as migrated.
- Define backup/restore and rollback procedures for **each tenant database and the central control database**, including a recovery drill for provisioning or migrations. Cross-database operations are not assumed atomic; design safe staged control-plane coordination without expanding the existing intra-tenant stock transaction engine.
- Migrate pre-existing records to the correct operational database only through an owner-approved, tested reconciliation/cutover plan. Verify counts, relationships, stock balances, movements, audit/folio history, and the ability to restore the pre-migration state.

**API / services and safe connection resolution**
- Keep identity, login, memberships, role/action assignments, and tenant routing decisions authoritative in the **central control database**. Resolve tenant from the authenticated principal's authorized membership (and explicit permitted selection), **not** from arbitrary request headers, database names, schema parameters or user-controlled connection URLs.
- Implement a server-side tenant database connection resolver with a **deny-by-default** allowlisted registry and well-scoped request/unit-of-work session lifecycle. Prevent accidental reuse of a previous tenant's connection or ORM session; handle pooling, timeouts, connection failures and credential rotation without secret leakage.
- Establish separate, least-privilege database credentials/permissions as approved; store connection secrets using the project's secure runtime secret mechanism rather than browser data, logs or source files.
- Apply authenticated tenant and Unit/zone authorization to existing read/write/search/export/admin routes; preserve the current API and PostgreSQL stock functions as far as compatible with the approved migration. A failed/unknown tenant mapping MUST deny access or return a safe service-unavailable response, **never default to another tenant database**.
- Ensure each committed transfer, return or consumption stays atomic **inside the authorized tenant database**. No cross-tenant transfer or simulated distributed transaction is authorized under S01. Record tenant identity in relevant server-side audit/correlation context.
- Implement authorized Users/Permissions operations with immutable audit evidence and deterministic denial behavior; do not create a duplicate authentication subsystem if existing trusted components can be adapted.

**Contract freeze**
- Freeze login/session shapes, eligible tenants, role/Unit scopes, central tenant registry resolution and error semantics, provisioning/tenant lifecycle API where authorized, per-tenant database access boundary, and administrative Users/Permissions interfaces.
- Review real two-tenant test fixtures and the versioned control/operational schema migration contract with `@arq-reviewer`, `@sec-ops`, and `@dba-guard` (or authorized equivalents) before any UI integration.

**Frontend**
- Implement login/header tenant and user context selectors and `Configuración → Usuarios / Permisos` after contract freeze. Organization switching uses an authenticated backend operation and refreshed authorized data context, never a browser-side database connection.
- Show only authorized tenant options, navigation and data; changes of tenant must clear stale client-side tenant-specific views/caches without silently granting another role or session.
- Retain approved Spanish labels and Option C visual conventions. No additional inventory redesign is authorized.

### S01.5 Acceptance evidence

**Architecture and provisioning**
- Show **one central control DB and at least two distinct PostgreSQL operational databases** in the integration environment; they MAY share a host and instance. Verify the two tenant databases have separate physical database identities and operational tables, **not merely different schemas or `tenant_id` values in shared operational tables**.
- Authorized provisioning of a new tenant creates its own DB, deploys the correct schema/migration baseline, assigns least-privilege credentials and activates the tenant only when fully ready. Re-running provisioning is safe; interrupted provisioning cannot yield an accidentally active or cross-routed tenant.
- Control-plane credentials, registry entries and operational database access are restricted and do not expose connection strings or secrets in API responses, HTML, commits or logs.

**Connection routing and isolation (automated negative tests)**
- With two tenants A/B containing overlapping SKU/Unit/folio identifiers but different data, authenticated A sees/modifies **only A's DB** and B **only B's DB**; A requests against B's IDs, routes, report links and API payloads are denied and leave B unchanged.
- Forged tenant selection/header/path, unauthorized membership, direct API access, deactivated identity and forged Unit scope cannot change operational DB selection. A user legitimately assigned to multiple tenants switches only among approved memberships and receives isolated results.
- Concurrent requests or sequential reused pooled sessions for A and B cannot leak tenant context; missing/disabled tenant mapping, DB outages and expired authorization fail closed rather than falling back to a default tenant.
- Technician/Supervisor/Admin permissions are enforced at module, action, Unit, zone and tenant level. Unauthorized Users/Permisos edits and sensitive actions are denied; privileged operations require approved MFA/re-authentication.

**Migrations, operations and regression**
- Independent per-tenant migration version/state is observable. A migration succeeds for A while B is intentionally not yet migrated (or fails in a controlled test) without falsely marking B complete or corrupting B's records; compatible rollout/fail-closed behavior is documented.
- Prove legacy cutover reconciliation: authorized tenant placement, row counts, references, stock invariants and immutable movement/audit/folio evidence match the approved baseline. Test rollback or restore of the control database and a selected tenant DB without affecting another tenant's records.
- Existing intra-tenant inventory/transfer/report/audit regression suites remain green, including non-negative stock, atomicity and idempotency. No cross-tenant operation or distributed transaction is introduced.
- Document exact verification commands, output, failed/not-run cases, affected DBs, migration revisions, restore procedure, and OpenSpec requirement-to-test IDs. Visual demo-only behavior is not proof of data isolation.

**S01 ready-for-approval definition:** mandatory database-per-tenant topology provisioned and test-verified, central authentication and authorized routing operational, per-database migrations and recovery evidenced, API/UI integrated after contract freeze, cross-database security tests and unchanged-module regressions passing, and no unresolved constitutional issue. Submit the evidence package to the owner. **Do not mark completed until expressly accepted.**

### S01.6 Specialist review sequence

`@arq-reviewer` (scope/security design) → `@sec-ops` (auth/MFA threat review) → `@dba-guard` (tenancy/migration constraints) → `@coder` (backend) → `@tester` → `@ux-agent` / `@ui-agent` (approved UI) → `@qa-agent` / `@auditor` (acceptance, drift). Use only agents actually present in repo; if a named role is unavailable, route through the repository's authorized equivalent.

---

## 4. Season S02 — Three-State Stock Health & Notifications

**Priority:** 2 / 6 · **Depends on:** S01 accepted.  
**Goal:** Consistent stock classification and tenant/Unit-aware notifications without rewriting the stock engine.  
**Source focus:** `Design Observation 2.txt` → *Alerta de Stock*, *Notificaciones*, *Inventario general*; `Structure.txt` → Gap Analysis *Alertas de Stock* and *Notificaciones*, §4(A–B), §5.1, §6.1–6.2; `constitution.md` v3 → principles 3–5 (former v2 §§2, 4, 7, 10–12; v2 §7 stock-health rules are S02 requirements, not constitutional).

### S02.1 Business requirements in scope

1. Apply the same stock-state thresholds to the **stock balance and stock minimum of the same specific inventory**:
   - **Rojo / Crítico:** `stock_actual <= stock_minimo`.
   - **Amarillo / Bajo:** `stock_minimo < stock_actual <= 1.25 * stock_minimo`.
   - **Verde / Óptimo:** `stock_actual > 1.25 * stock_minimo`.
2. Apply to General, FO and each Unit independently (a Unit's stock minimum may differ from General/FO).
3. Show a notification bell with the count of relevant, current notifications and a popover detailing originating inventory and short material description for **red** stock notices.
4. Show a simple successful-transfer notice identifying the destination Unit **without listing transferred materials**.
5. Support read status and individual deletion when allowed by the source requirement; stock notices automatically disappear from the notification list once the material exits red.
6. Clear unacted-upon notices from the UI after **24 hours**, while maintaining the actual current critical state in inventory and preserving immutable audit events.
7. Restrict notifications to the current tenant and authorized Unit/warehouse scope.

### S02.2 Explicit exclusions

- Do not modify transfer stock calculations or invent a new Transfer/DEVOL workflow.
- Do not introduce stock auto-replenishment, purchase orders, SMS/email alerts or predictive forecasting.
- Do not replace existing audit events with deleteable UI notifications.
- Do not implement analytic dashboards here: S06 consumes this stock-state contract later.

### S02.3 Clarifications requiring decisions

- Notification lifecycle when a red condition remains beyond the 24-hour UI lifetime: whether/how it generates a fresh notice, and avoidance of alert spam.
- Whether the “read before manual delete” rule applies to every type of notice; source says notices can be deleted once read.
- Same-event deduplication and race behavior with concurrent transfers or repeated stock checks.
- Meaning of `stock_minimo = 0`, zero/decimal quantities and precision of the 125% boundary; do not invent a special threshold exception.
- Visibility when users have mixed warehouse/Unit rights; what happens when switching tenants/sessions.

### S02.4 Backend-first execution packages

**DB / domain**: Inspect existing stock and minimum fields per inventory; define shared state classification as a deterministic rule, preferably implemented in a trusted domain/query layer and mirrored by a pure UI display helper. If a persistent notification model is needed, specify tenant, subject, event, actor, timestamps, read/expiry/resolution and dedupe keys; avoid unnecessary new tables.

**API / events**: Connect real committed stock/transfer events to authorized notifications; ensure retries or duplicate event delivery do not multiply notices. Define collection/list, read/ack and delete operations with server authorization; keep audit ledger separate. Avoid relying only on browser timers.

**Contract freeze**: Agree on status enums, notice types, source inventory IDs, expiry semantics, read/clear actions and pagination/filters if applicable.

**Frontend**: Apply red/amber/green badges where currently displayed and add Option C-compatible bell/count/popover. Maintain existing inventory tables and sidebars; only touch relevant columns/header.

### S02.5 Acceptance evidence

- Boundaries tested at `S = min`, slightly above `min`, `S = 1.25 × min`, and above `1.25 × min`.
- Two Units containing the same SKU but different minimums show independently computed colors.
- A confirmed transfer yields the correct Unit-level notice once, without a material list.
- A red item displays its actual origin and short description; a switch to amber/green resolves the stock notice.
- Read/individual delete, 24h UI expiry and unresolved-stock visibility obey the approved lifecycle.
- Unauthorized users never see another tenant's/Unit's notices; clearing a notice does not erase Audit or change stock.

**S02 ready-for-approval definition:** thresholds and notification lifecycle tested on actual persisted data; UI integration complete; no stock-engine regressions; owner explicitly accepts.

### S02.6 Specialist review sequence

`@arq-reviewer` / `@dba-guard` (events/consistency) → `@coder` → `@tester` (boundary/lifecycle) → `@ux-agent` / `@ui-agent` → `@sec-ops` (notice visibility) → `@qa-agent` / `@auditor`.

---

## 5. Season S03 — Direct Unit Consumption, Folios & Activities

**Priority:** 3 / 6 · **Depends on:** S01 and baseline Unit stock operations; S02 accepted in standard sequential execution.  
**Goal:** Remove the intermediate “Crear seguimiento” step while retaining safe, auditable stock consumption and linking consumed materials to Unit-specific activity folios.  
**Source focus:** `Design Observation 2.txt` → *CONSUMO*, *ACTIVIDADES*; `Structure.txt` → Gap Analysis *Consumo*/*Actividades*, §4(C), §5.3; `constitution.md` v3 → principles 2–5 (former v2 §§2, 4, 5, 8–9, 12).

### S03.1 Business requirements in scope

1. Rename only the affected Unit subsection tabs to **Inventario**, **Consumo** and **Actividades** as requested; retain unrelated tabs and configurations.
2. In **Consumo**, directly select available Unit materials, add/edit/remove lines and quantities, and finish with **Cerrar consumo** without mandatory creation of a separate *seguimiento* first.
3. At confirmed closure, validate quantities against authoritative Unit stock, atomically register the consumption and decrement stock; prevent partial closures and negative balances.
4. Generate a stable **FOLIO** associated with that Unit, tenant, closure transaction, material lines, quantities and historic values as appropriate.
5. Preserve the **existing** consumption-report behavior: initiate/create the approved XLSX report **after successful closure**, without making the DB transaction depend on whether a file download succeeds.
6. In **Actividades**, rename the field to **SOLICITANTE(S)** and use exactly this placeholder: `Ej. Acelmo Hernández, Guillermina Juárez, Organización - Nombre`.
7. Place the **FOLIO** dropdown at the upper right of **MATERIALES CONSUMIDOS**; list only closed consumption folios for the selected, authorized Unit. Selecting a folio displays exactly its stored material lines, not current stock.
8. Record the activity/folio association and preserve existing activity fields and reporting behavior; no new activity domain is inferred from the HTML beyond the approved delta.

### S03.2 Explicit exclusions

- Do not replace Unit inventory with a sparse/projection model, or change core Transfer/DEVOL semantics.
- Do not rewrite existing report templates; S04 is responsible for targeted XLSX cell/amount updates.
- Do not automatically reopen, cancel, edit or delete closed consumptions without a separately approved rule.
- Do not let users choose folios from other Units or tenants, even by crafting API requests.
- Do not force HTML sample folio IDs or fixed mocked materials into the real application.

### S03.3 Clarifications requiring decisions

- Existing consumption entity/state machine and whether the currently approved workflow has rollback/cancellation; transition plan for existing open *seguimientos* and historical records.
- Unique folio format and scope, concurrent creation, and whether historical folios remain unchanged.
- Whether activities may exist without a folio, and whether a folio can be linked to one or several activities.
- Quantity precision/units, handling repeated SKU lines, price snapshots, and time zone for closure/report dates.
- What happens if XLSX generation fails after the inventory closure: durable retry/re-generation, never implicit stock reversal.
- Authorized roles/actions for closing consumptions versus registering/viewing activities.

### S03.4 Backend-first execution packages

**DB / transactional contract**
- Inspect actual consumo, actividad, movimiento and Unit stock schema/functions; reuse them if they already support most of the flow.
- Specify only necessary schema/state changes, folio associations and migration of pre-existing data; preserve immutable history.
- Implement atomic closure through the existing approved DB transaction boundary with concurrency control, deduplication/idempotency and negative-stock rejection.

**API / services**
- Validate selected Unit/tenant/role, line quantities and version/availability at confirmation time.
- Expose authoritative closure/result plus authorized listing/details of closed Unit folios and linked activity creation using existing API conventions.
- Ensure report work begins after the committed closure and can be retried without duplicate consumption.

**Contract freeze**
- Freeze closure request/response, folio identifier, validation errors, folio history response, activity association and report-trigger result semantics.

**Frontend**
- Preserve familiar material-line selector/quantity editing; remove only the extra mandatory *crear seguimiento* step.
- Show confirmation/result, folio and appropriate report status. Add Activities folio selector and requested Spanish field labels/placeholder.

### S03.5 Acceptance evidence

- Direct flow completes without an intermediate tracking record requirement; available material selection remains intact.
- Valid multi-line closure decrements every intended Unit balance exactly once; invalid line or insufficient stock rejects the **whole** transaction.
- Concurrent closures cannot overspend stock; retried identical confirmation cannot double-consume.
- Closed folio contains exactly committed lines and is scoped to the authorized Unit/tenant; attempts to query another Unit's folio are denied.
- Activities selector changes the table to the correct historical material lines; SOLICITANTE(S) and its placeholder are correct.
- Existing consumption report generation is triggered after successful close and failure/retry semantics are tested; no report is generated from an uncommitted closure.
- Original inventory/transfer/audit regression suites remain green.

**S03 ready-for-approval definition:** end-to-end close → committed folio → Activities association → existing report path verified, with transaction/concurrency/role tests and owner sign-off.

### S03.6 Specialist review sequence

`@arq-reviewer` → `@dba-guard` (atomic stock/folio model) → `@coder` → `@tester` (concurrency/idempotency) → `@form-agent` / `@ux-agent` / `@ui-agent` → `@qa-agent` / `@auditor`.

---

## 6. Season S04 — Official XLSX Report Adjustments

**Priority:** 4 / 6 · **Depends on:** S03 accepted and official existing report templates available.  
**Goal:** Apply only the pending official spreadsheet changes to the existing reporting system without replacing or visually reimagining its approved templates.  
**Source focus:** `Design Observation 2.txt` → *ACTIVIDADES* monetary result and *Reportes* column order; `Structure.txt` → Gap Analysis *Reportes*, §5.3 and report handling; `constitution.md` v3 → principles 2–4 (former v2 §§2.7, 8, 9, 12).

### S04.1 Business requirements in scope

1. Keep all official production report exports as **`.xlsx`** (not CSV). Existing reports already in XLSX remain as they are except for specifically requested changes.
2. For **`1 ACTA DE REPORTE NORMAL`** and **`2 ACTA DE REPORTE EXTENSO`**, update the **backend data-to-cell mapping only** so the existing, already manually altered templates receive the values in this order:

   ```text
   CANT. | U.M. | DESCRIPCION
   ```

3. Do not reorder the columns of unrelated reports, or recreate the approved Excel layouts; inspect the real templates and their cell ranges.
4. For the Activities-related `.xlsx` field described as **`VALOR UNITARIO`** in the pending observation, the requested **numeric amount** is `Valor unitario × Cantidad = Valor total`. **Do not resolve the label/value contradiction by guessing**; require approval of the *exact worksheet and cell mapping* before coding.
5. Preserve pre-existing automatic report generation after confirmed transfers and consumption closure, according to their approved operational source; ensure exports use historically accurate committed data.
6. Enforce tenant, Unit, role and action permissions for listing and downloading reports.

### S04.2 Explicit exclusions

- No new CSV service, no generic redesign of all reports and no speculative new document types.
- No replacement of company-approved logos, signatures, headers, merges or formatting.
- No change to the Transfer/DEVOL state machine or to completed consumption records just to adapt spreadsheet rendering.
- No false claim that the Option C CSV export is a finished production report service.

### S04.3 Clarifications requiring decisions

- Physical paths/version identifiers of the **two exact workbook templates** and their quantity/U.M./description insertion positions.
- Which worksheet, label and cell currently says “VALOR UNITARIO”; whether the operator-approved display label is to remain while a computed line amount is written into that cell. Any change in that meaning needs owner/company acceptance.
- Whether to embed a numeric value or a formula, rounding/precision and currency display, based on the actual approved template behavior.
- Retry/versioning behavior for a previously generated report after an upstream correction, without mutating historical events.
- Handling multi-page/overflow lists, blank fields and zero quantity where existing templates have constraints.

### S04.4 Backend-first execution packages

**Existing source mapping / DB read**
- Identify current reporting endpoints/services and how they read committed movement and consumption records. No DB migration should occur unless a real, justified missing historical field is approved.

**Report backend**
- Use the established Python XLSX tooling (e.g., `openpyxl` if it is the currently approved generator), preserve workbook structure and apply the two targeted column mappings.
- Compute monetary values using decimal-safe business rules and approved historical source values; avoid accidental string-formatted numbers when Excel requires numeric cells.

**Contract freeze**
- Freeze affected report identifiers, source datasets, workbook versions, template-cell mapping, authorization, download behavior and failure semantics.

**Frontend**
- Change only affected report labels and existing XLSX download integration. Rename the designated Reportes subsección **Inventario** where still pending; do not replace the report module with the HTML's CSV demo.

### S04.5 Acceptance evidence

- Fixture comparison for both exact templates proves `CANT. | U.M. | DESCRIPCION` mapping and preserved official formatting/merged cells/logos/signatures.
- Activity monetary sample proves computed line total with proper numeric cell type and approved rounding.
- Other templates remain byte/functionally unaffected where feasible, or any differing metadata is explained.
- Report generation after confirmed closure/transfer uses the correct historical data and never invents events.
- Unauthorized report requests (other tenant/Unit) are rejected; reruns/failures are auditable and safe.

**S04 ready-for-approval definition:** company-approved XLSX fixtures visually and programmatically compared, source traceability validated, previous reports preserved and owner signs off.

### S04.6 Specialist review sequence

`@form-agent` (template/cell contracts) → `@arq-reviewer` / `@coder` (read-only reporting integration) → `@tester` (XLSX assertions) → `@qa-agent` / `@auditor` (fidelity/drift), with UI agent only if required.

---

## 7. Season S05 — Configuration & Existing Catalog Relocation

**Priority:** 5 / 6 · **Depends on:** S01 accepted; standard order after S04.  
**Goal:** Organize existing catalog management under secured Configuración without inadvertently rebuilding inventory/catalog business functions.  
**Source focus:** `Design Observation 2.txt` → *Configuración → Gestión de catálogo (Categorías y Unidades de Medida)*; `Structure.txt` → Gap Analysis *Configuración y Catálogos*, navigation hierarchy; `constitution.md` v3 → principles 3–6 (former v2 §§2.3–2.4, 4, 11–12).

### S05.1 Business requirements in scope

1. Relocate the **existing Gestión de catálogo** area for **Categorías** and **Unidades de Medida** from **Sección General** to **Configuración**.
2. Place it coherently alongside the Users/Permissions administration established in S01, honoring the approved Option C navigation and Spanish naming.
3. Preserve all existing category/U.M. records, references and allowed operations. **Do not build a duplicate catalog subsystem** merely because the demo has an Add form.
4. Authorize the existing catalog actions by tenant and role/action; ensure attempts via direct API cannot bypass access checks.
5. Maintain inventory-specific settings and material reference stability: changing an administrative category/U.M. must not directly edit stock or rewrite past transactions.
6. Keep functional read/select access to categories and U.M. from inventory forms, even though the **administration screen** is relocated.

### S05.2 Explicit exclusions

- No broad remapping of all inventory SKUs, identity or stock quantities.
- No new categories or U.M. seeded from HTML example data unless expressly approved.
- No removal or recreation of existing category/U.M. APIs if simple route/component relocation is adequate.
- No global redesign of Configuración/Users/Permissions already accepted in S01.

### S05.3 Clarifications requiring decisions

- Exact existing backend endpoints/routes and whether CRUD is already complete; distinguish *move UI* from *add missing operations*.
- Tenant-local versus platform-shared categories/U.M. based on currently approved domain architecture.
- Behavior for rename, inactive, delete and references already used by materials or historic movements; do not silently cascade-delete.
- Which roles can administer versus only select catalog values and in which inventory scopes.

### S05.4 Backend-first execution packages

**DB / API assessment**
- Inventory the current catalog schema, use cases, permissions and consumers. If no schema/API modification is needed, explicitly record **“DB/API changes: none; existing contract verified”** rather than manufacturing backend tasks.
- If authorization or catalog compatibility requires a real fix, propose the smallest necessary migration/service/API change and test it first.

**Contract freeze**
- Confirm existing read/create/edit/inactivate contracts and permission denials; freeze any modified endpoint or DTO.

**Frontend**
- Move only the management entry/view under Configuración, preserve data integration and update links/navigation; maintain read-only selectors in material forms.

### S05.5 Acceptance evidence

- Authorized administrator can reach Gestión de catálogo under Configuración; the old management navigation entry is removed without removing needed selectors.
- Existing categories/U.M. and inventory relationships remain intact; prohibited roles cannot create/edit/delete via URL or API.
- Historical materials retain meaning; unchanged stock and movements are verified.
- No duplicated category-management service, migration or inconsistent catalog screen is introduced.

**S05 ready-for-approval definition:** relocation done with minimal diff, all pre-existing catalog operations preserved and permission/stock regression tests green; owner signs off.

### S05.6 Specialist review sequence

`@arq-reviewer` / `@dba-guard` (baseline/no unnecessary migration) → `@sec-ops` (admin scope) → `@coder` if needed → `@ux-agent` / `@ui-agent` → `@tester` / `@qa-agent` / `@auditor`.

---

## 8. Season S06 — Real Analytical Metrics Dashboard

**Priority:** 6 / 6 · **Depends on:** reliable authorized data from S01–S05.  
**Goal:** Build the new **Métricas** capability from real committed inventory, consumption and valuation data, not the HTML's fixed illustrative samples.  
**Source focus:** `Design Observation 2.txt` → *Métricas* and its examples; `Structure.txt` → Gap Analysis *Módulo de Métricas*, §4(D), §5.2; `constitution.md` v3 → principles 3–5 (former v2 §§2.7, 3–4, 7, 10–12).

### S06.1 Business requirements in scope

**Metric A — Estado de stock (three-state donut)**

1. Use only materials in **Sección General + Inventario FO** for the overall **Óptimo / Bajo / Crítico** stock-health distribution.
2. Apply the shared S02 thresholds with each corresponding inventory's own minimum.
3. Show category count, percentage and a coherent denominator; **do not include Unit stock** in this particular distribution.
4. Ensure the percentage base corresponds to the authorized tenant and defined inventory/material row scope.

**Metric B — Días de cobertura (horizontal bars)**

5. Use `Días de cobertura = Existencia actual / Consumo promedio diario`, where the numerator/denominator use the **same material, inventory context and unit of measure**.
6. **General/FO:** historical consumption-oriented outflows over the last **30 days** divided by `30`.
7. **Each Unit separately:** that Unit's consumption-oriented outflows over the last **7 days** divided by `7`, without blending Unit histories.
8. Display the days result by material in horizontal bars; a General/FO versus Unit scope selector may follow the approved Structure design.
9. Never treat all transfers as final consumption by default: which outbound events count must be approved in the data specification. For `0` recorded daily consumption or insufficient history, display an explicit **No calculable / Sin consumo registrado** state rather than a fabricated finite number or division by zero.

**Metric C — Valor del Inventario por Categoría (monetary donut)**

10. Compute category value in MXN as `Σ(stock_actual × valor_unitario)` using trustworthy authorized current balances, explicit price assumptions and correct quantity units.
11. Chart **money**, not merely the number of SKUs; category slices/percentages must reconcile to the defined valuation total.
12. Explicitly specify the inventory population (General+FO, authorized Units, or another owner-approved view) before aggregating; avoid accidental double-counting or cross-tenant leakage.

### S06.2 Explicit exclusions

- No hard-coded “18 días,” fixed demo coverage figures or prototype inventory datasets in production endpoints.
- No unsupported forecasting, purchasing recommendations, automatic replenishment or predictive ML dashboard.
- No change to inventory transactions in order to fabricate analytic source events.
- No reclassification of Unit stock into the General+FO stock-state donut.

### S06.3 Clarifications requiring decisions

- Exact meaning of “salidas históricas consideradas para consumo”: distinguish Unit consumption closures, transfers to Units, returns, corrections and reversed/cancelled movements, by inventory type.
- Scope and valuation policy for the category donut; latest vs historical unit price, precision and currencies. MXN should be displayed as specified.
- What constitutes sufficient observation history and whether 30/7 calendar-day denominator remains fixed when operations have fewer recorded days.
- Behavior for stock minimum `0`, no consumption, negative/invalid price (should be rejected or explicitly excluded under established domain rules), duplicated SKUs across separate inventory contexts.
- Performance expectations, aggregate refresh policy, filtering and reporting of data gaps; no assumption of real-time stream without necessity.

### S06.4 Backend-first execution packages

**DB / read model**
- Inspect actual stock/movement/consumption ledgers and valuation sources. Establish a documented lineage for each metric and an explicit event inclusion/exclusion matrix.
- Prefer trustworthy read-only SQL queries/views or approved application aggregations; no metric endpoint should modify stock or audit history.
- Add proper tenant/Unit restrictions, handling of zero denominators, decimal values and potentially large datasets.

**API / contract freeze**
- Provide validated metric response contracts containing scope, observation window, numerator/denominator inputs where useful, totals, labels, currency, and unavailable-data indicators.
- Freeze aggregation identities and metadata before chart development; ensure results are deterministic for fixture datasets.

**Frontend**
- Build Option C-style analytical cards/charts (three-state donut, coverage horizontal bars, value-by-category donut) with Spanish labels, access restrictions, meaningful no-data/error states and real values.
- Retain the existing General KPIs and other dashboards unless a scoped approved task says otherwise.

### S06.5 Acceptance evidence

- Prepared fixture for General+FO yields exactly the expected red/yellow/green counts and percentages without including Units.
- General/FO 30-day and per-Unit 7-day coverage values agree with hand-calculated fixture examples under the **approved** event inclusion policy.
- Zero demand/insufficient data never causes a divide-by-zero, Infinity or fabricated coverage output.
- Value by category equals the sum of valid `stock × unit_price` rows and displayed slices sum to the displayed aggregate, subject to documented rounding.
- User/tenant restrictions prevent unauthorized metrics from revealing stock and prices in other organizations or Units.
- Performance, build and prior operational regression evidence is acceptable; owner signs off the final season.

**S06 ready-for-approval definition:** three data-proven metrics, approved scope/source lineage, frontend rendered with real data, no misleading demo numbers and final owner approval.

### S06.6 Specialist review sequence

`@arq-reviewer` → `@dba-guard` (read-model/source lineage) → `@coder` → `@tester` (fixture mathematics) → `@ux-agent` / `@ui-agent` → `@qa-agent` / `@auditor`.

---

## 9. Multi-agent orchestration and context containment

### 9.1 One-season context package

For any agent or model assigned to a season, supply only:

1. Applicable ratified constitutional rules (`docs/constitution.md` status confirmed) and actual agent instructions.
2. **This** file's global rules and the **single current season** section.
3. Selected excerpts from pending `Design Observation 2.txt` and `Structure.txt` explicitly cited in that season.
4. Relevant canonical OpenSpec specs/approved deltas and current code/API/schema/tests needed for the task.
5. The season's approved `proposal.md`, requirement/design `spec.md`, decisions, `plan.md` and task slice.
6. Option C HTML **only** when the current task needs visual/interaction guidance; never load its entire mock dataset into security or backend code tasks.

Avoid repeatedly feeding all six seasons, the entire repository, every agent prompt, and the entire HTML to a coding model. A specialist receives a narrow task, its authorized context, relevant files and a test target; summaries should carry precise paths/IDs, not speculative remembered states.

### 9.2 Responsibilities, not independent authority

- **Architecture reviewer:** scope, dependency choices, schema/API contracts, constitutional compliance.
- **Security specialist:** auth/MFA, RBAC, tenant isolation, abuse and credential handling.
- **DB guardian:** schema migrations, state invariants, stored functions, transaction safety and rollback.
- **Coder:** only approved backend/API/frontend changes within assigned work package.
- **Tester:** independently verifiable automated evidence; do not weaken tests to make a gate pass.
- **UX/UI/Form specialists:** only after contract freeze and only for the approved interface scope.
- **QA/Auditor:** tests, compatibility, requirement traceability, security review, drift reports and release readiness.
- **State agent / coordinator:** maintains status and evidence; never self-approves a season.

Specialist names should map to the actual installed `.opencode/agents/` filenames or current repository agent registry. Any missing/renamed agent is an assignment issue, **not** permission to fabricate its files or authority.

### 9.3 Agent handoff protocol

At the end of a task or phase, produce a short handoff containing:

```text
SEASON: S0X
SDD PHASE: 1..9 (actual phase name)
TASK IDS / REQUIREMENT IDS:
FILES INSPECTED:
FILES MODIFIED (if authorized):
DECISIONS RESOLVED / OPEN:
DB/API CONTRACT VERSION:
COMMANDS RUN + RESULTS:
REGRESSIONS / SECURITY RISKS:
NEXT ALLOWED ACTION:
OWNER APPROVAL REQUIRED: YES/NO (and for what)
```

Never mark a test as passing if it was not run. Never assume an uncommitted change has been deployed. No subagent may archive, ratify constitutional text, sign off the release or advance a season on its own.

### 9.4 Change isolation and recovery

- Prefer **one dedicated branch per approved season**, following current repo branch conventions; inspect worktree before branch creation or checkout.
- Preserve a reproducible pre-season baseline and DB migration rollback strategy; handle pre-existing uncommitted changes without deletion.
- Commit/merge only under repository's existing approval and review policy. No force push, history rewrite, data purge or production migration without express authorization.
- When an approved season is rejected by the owner, keep status `CHANGES_REQUESTED`, preserve evidence and implement corrections **within the same season's approved change scope**. Re-enter clarification/planning for any new requirement.
- Changes to `docs/Seasons.md` should normally be **status/evidence-only** after its first approval. Any alteration of season scope, priority or dependencies requires separate owner approval.

---

## 10. Owner approval and state-machine protocol

### 10.1 Allowed status values

| Status | Meaning | Who/what may set it |
| --- | --- | --- |
| `NOT_STARTED` | No approved execution has begun. | Initial state / coordinator. |
| `IN_DISCOVERY` | Inspecting baseline and drafting proposal; no implementation authority. | Agent after owner authorizes discovery. |
| `SPEC_REVIEW` | Requirement/specification and clarifications awaiting review. | Agent with evidence. |
| `PLAN_REVIEW` | Plan/task decomposition awaiting owner approval. | Agent with evidence. |
| `APPROVED_FOR_IMPLEMENTATION` | Owner explicitly accepted the season's scope and plan. | Agent **only after explicit owner instruction**. |
| `IMPLEMENTING` | Executing approved changes. | Agent after valid plan approval. |
| `VALIDATING` | Code complete; evidence and QA in progress. | Agent with accurate test status. |
| `AWAITING_OWNER_APPROVAL` | QA is complete; owner acceptance of whole season pending. | Agent after gate evidence is available. |
| `CHANGES_REQUESTED` | Owner rejected acceptance or requested in-scope revisions. | Agent after owner feedback. |
| `BLOCKED` | Constitutional, security, decision or test blocker. | Agent, with documented reason. |
| `COMPLETED_APPROVED` | Owner expressly accepted the completed season. | Agent **only after explicit owner approval for this season**. |
| `ARCHIVED` | Approved change formally archived and traceability recorded. | Agent only **after** `COMPLETED_APPROVED` and repository archive policy compliance. |

**Hard invariant:** `test suite PASS` does **not** imply `COMPLETED_APPROVED`; `COMPLETED_APPROVED` cannot be inferred from a previous season's acceptance, a screenshot, a passed OpenSpec command, or an enthusiastic non-specific message. Record the season ID, explicit acceptance wording, date and evidence before changing status.

### 10.2 Approval checkpoints (per season)

- **Checkpoint A — Scope/Specification:** Owner approves the season's `proposal.md` and EARS/acceptance scope after clarifications. Until then, only analysis and revisions are allowed.
- **Checkpoint B — Plan/Tasks:** Owner approves `plan.md`, task breakdown and migration/security choices. Only then may implementation begin.
- **Checkpoint C — Final Acceptance:** Agent submits tests, drift review, verification results, affected files, rollback notes, and demonstrated behavior. Only explicit owner approval may complete the season.
- **Checkpoint D — Archive/Evolution:** Archive accepted change using the repository process and record evidence. Opening the next season for implementation requires its own A/B approvals.

Suggested exact owner acceptance statement: **`APPROVE S0X FINAL — accepted for completion and formal archive.`** This is an *example* of unambiguous intent, not a requirement for a password-like phrase. Any equally explicit owner instruction naming the season and approval is sufficient.

### 10.3 Season register — update status only with evidence

> **Initial register. All seasons remain unstarted until the owner authorizes each step.** Agents may update timestamps/links when events actually occur, never prefill an approval or claim that work passed.

| Season | Status | Approved spec? | Approved plan/tasks? | Final owner acceptance? | Evidence/change reference |
| --- | --- | --- | --- | --- | --- |
| S01 — Tenant/Auth/RBAC | `ARCHIVED` (accepted D-136, 2026-11-17; archived D-138, 2026-12-02) | ☑ (2026-11-04; D-101 clarification addendum 2026-11-11) | ☑ (2026-11-04; T21A amendment D-101, 2026-11-11) | ☑ (2026-11-17; D-136, limitations preserved) | `openspec/changes/archive/2026-11-s01-identidad-tenant-rbac/`; T1–T33 and T21A APPROVED. T24 D-114 rehearsal-only evidence (§§E.49–§E.53), T25 D-116 frozen snapshot `5759afb4…` (§§E.57–§E.58), B-008 resolution D-117, T26 cutover/approval D-118 (§§E.66–§E.68), T27 D-120, T28 D-122, T29 D-124, T30 D-126, T31 D-129, T32 D-132 and T33 D-136 (§§E.69–§E.86) preserved. **S01 `COMPLETED_APPROVED` (D-136, 2026-11-17), not archived; Checkpoint D separate.** Limitations preserved: §12.3(c) by D-135 equivalent (no strict PASS); RBAC-010/MIGR-006.2 by accepted alternative verification; TOTP elevation and administrative writes not exercised in the browser. Post-acceptance maintenance commit `1b08f29` is recorded in `docs/seasontasks.md` §E.87 and is not part of the D-136 evidence. |
| S02 — Stock/Notifications | `APPROVED_FOR_IMPLEMENTATION` (Checkpoint A D-142; Checkpoint B D-145; T00 only authorized) | ☑ (2026-12-02; D-142) | ☑ (2026-12-02; D-145) | ☐ | Phase 3 artifacts `openspec/changes/2026-12-s02-salud-stock-notificaciones/` (`proposal.md`, `spec.md`, `ears.md`); change `openspec/changes/2026-12-s02-salud-stock-notificaciones/`; branch `feature/s02-salud-stock-notificaciones`; contract freeze target `hashrelation/s02/` |
| S03 — Consumption/Folios/Activities | `NOT_STARTED` | ☐ | ☐ | ☐ | — |
| S04 — XLSX | `NOT_STARTED` | ☐ | ☐ | ☐ | — |
| S05 — Configuration/Catalog | `NOT_STARTED` | ☐ | ☐ | ☐ | — |
| S06 — Metrics | `NOT_STARTED` | ☐ | ☐ | ☐ | — |

### 10.4 Per-season immutable acceptance record (fill after actual owner approval)

Copy this block beneath the relevant season's **approval record** section or maintain an append-only log below this template. Do not erase previous rejected/revised decisions.

```yaml
season_id: S0X
change_id: null
scope_spec_approved_at: null
scope_spec_approval_reference: null
plan_tasks_approved_at: null
plan_tasks_approval_reference: null
baseline_commit: null
completion_commit: null
contract_version_or_ref: null
verification_summary_ref: null
unresolved_critical_findings: []
owner_final_approval_at: null
owner_final_approval_reference: null
accepted_by_owner: false
openspec_archive_ref: null
next_season_authorized: false
```

**Recording rule:** When the owner approves completion, the assigned coordinating agent MAY edit only the matching season's status, checkboxes, timestamp/evidence and archive field; it MUST preserve all other seasons and requirement text verbatim. If approval concerns only a specification or intermediate milestone, update only that checkpoint—**not final completion**.

### 10.5 Detailed completion checklists (initially unchecked)

#### S01 — Approval checklist

- [x] Binding constitutional baseline/ratification verified. *(Owner ratified Constitution v2.0 on 2026-11-03; evidence: `docs/constitution.md` Ratification Record, `docs/seasontasks.md` D-001.)*
- [x] Current auth/tenant/RBAC implementation and migrations inspected. *(Read-only static inspection recorded in the S01 `proposal.md` §3, §5, §6; no tests executed.)*
- [x] EARS requirements, identity decisions and **mandatory Constitution §3.4 central-control + independent operational database-per-tenant topology** approved by owner (ratification status confirmed). *(Checkpoint A closed 2026-11-04; evidence: `docs/seasontasks.md` D-029.)*
- [x] Central DB and at least two separate tenant DBs provisioned in test; authorized onboarding, failure recovery and least-privilege access verified. *(Reconciled at Checkpoint D, D-138, from the recorded evidence in `docs/seasontasks.md` §D/§E and D-136; T21/T21A/T22.)*
- [x] Per-database migrations, legacy reconciliation, backup/restore and rollback evidence recorded. *(Reconciled at Checkpoint D, D-138, from the recorded evidence in `docs/seasontasks.md` §D/§E and D-136; T24 rehearsal-only D-114, T26 D-118; REQ-MIGR-006.2 by accepted alternative verification.)*
- [x] Server-side tenant-to-DB connection resolver, pooled-session isolation and cross-tenant negative-security tests completed. *(Reconciled at Checkpoint D, D-138, from the recorded evidence in `docs/seasontasks.md` §D/§E and D-136; T22 D-111, T32 D-132.)*
- [x] Backend identity/RBAC DB/API and negative-security tests completed. *(Reconciled at Checkpoint D, D-138, from the recorded evidence in `docs/seasontasks.md` §D/§E and D-136; T32 D-132; REQ-RBAC-010 limitation: no standalone parity report.)*
- [x] API contract frozen and UI integrated. *(Reconciled at Checkpoint D, D-138, from the recorded evidence in `docs/seasontasks.md` §D/§E and D-136; T25 D-116, T27–T31; TOTP elevation and writes not exercised in the browser.)*
- [x] Full applicable verification and audit evidence submitted. *(Reconciled at Checkpoint D, D-138, from the recorded evidence in `docs/seasontasks.md` §D/§E and D-136; T33 §E.83–E.86; strict `openspec validate` never passed, D-135 equivalent.)*
- [x] **Owner explicitly approved S01 final completion.** *(D-136, 2026-11-17.)*
- [x] OpenSpec change archived and archive link recorded. *(D-138, 2026-12-02: `openspec/changes/archive/2026-11-s01-identidad-tenant-rbac/`.)*

#### S02 — Approval checklist

- [x] S01 owner-approved; applicable baseline verified. *(T00 baseline ACCEPTED, D-146, 2026-12-02: backend 1,484 passed; SQL 50 passed; mypy clean; frontend 962 passed; eslint and vite build clean — all EXIT=0 on the private disposable cluster; the first `pg_ctl` start can fail with a socket-bind error and passes on retry.)*
- [x] Stock/notification lifecycle decisions approved. *(D-140, D-141; Checkpoint A D-142.)*
- [ ] Threshold and per-inventory minimum tests passed.
- [ ] Server-authorized notice events, lifecycle and API tested.
- [ ] Bell/UI integrated and regression evidence submitted.
- [ ] **Owner explicitly approved S02 final completion.**
- [ ] OpenSpec change archived and archive link recorded.

#### S03 — Approval checklist

- [ ] Preconditions accepted and current consumption model inspected.
- [ ] Folio/close/Activities clarifications approved.
- [ ] Atomic DB closure, API contract and idempotency/concurrency tests passed.
- [ ] Direct-Consumo and Activities FOLIO UI integrated.
- [ ] Existing consumption XLSX trigger and regression evidence submitted.
- [ ] **Owner explicitly approved S03 final completion.**
- [ ] OpenSpec change archived and archive link recorded.

#### S04 — Approval checklist

- [ ] Existing report templates and exact workbook cells identified.
- [ ] Two acta column mappings and ambiguous monetary label/cell approved.
- [ ] Backend `.xlsx` generator adjusted without unwanted template changes.
- [ ] Numeric/formula, formatting, permission and report regression tests passed.
- [ ] **Owner explicitly approved S04 final completion.**
- [ ] OpenSpec change archived and archive link recorded.

#### S05 — Approval checklist

- [ ] Existing catalog CRUD examined and minimal-diff approach approved.
- [ ] Catalog administration moved under Configuración.
- [ ] Existing category/U.M. references, permissions and inventory forms retained.
- [ ] No unnecessary DB/API recreation or stock mutation introduced.
- [ ] **Owner explicitly approved S05 final completion.**
- [ ] OpenSpec change archived and archive link recorded.

#### S06 — Approval checklist

- [ ] Analytic source-event/valuation definitions and scopes approved.
- [ ] General+FO stock-status distribution fixtures passed.
- [ ] General/FO 30-day and each-Unit 7-day coverage fixtures passed.
- [ ] Value-by-category calculations and authorized tenant scope tested.
- [ ] Charts use real values; no-data/error states tested; regressions passed.
- [ ] **Owner explicitly approved S06 final completion.**
- [ ] OpenSpec change archived and archive link recorded.

---

## 11. First execution instruction — S01 only

> **Historical:** this S01 start sequence has been completed (S01 `COMPLETED_APPROVED`, D-136); it is retained as a record, not as a live instruction.

**Current authorization state:** S01 `ARCHIVED` (D-136, D-138); S02 `IN_DISCOVERY` (D-139); S03–S06 `NOT_STARTED`; no implementation task authorized. This file defines the work but does not authorize coding.

When the owner instructs the agent to begin **S01**, follow this exact first-response sequence:

1. Identify the actual root `AGENTS.md`, `docs/constitution.md` ratification status, available subagents, existing OpenSpec conventions and current Git state.
2. Inspect existing identity/user/tenant/permissions code, current operational database topology, migration history, PostgreSQL connections/roles, API routes and verification suites. Determine exactly what is already implemented versus demo-only or missing, and map current tables to **central control** versus **independent tenant operational databases**.
3. Read S01's source passages in `docs/Design Observation 2.txt`, `docs/Structure.txt` and Option C only for its designated login/topbar/admin views.
4. Produce a small **S01 Current-State & Gap Report**, a proposed OpenSpec change and a numbered clarification list. State that **database-per-tenant is a fixed architecture requirement under ratified Constitution §3.4**, not an option to be reselected. Include a preliminary database ownership/routing/provisioning/migration/isolation-test matrix. Record existing functionality to **reuse rather than reconstruct**.
5. Verify formal ratification of Constitution §3.4 and request it if still pending. Request owner decisions on tenant identity boundaries, existing-data attribution, secure routing, provisioning, rollout/recovery and MFA details, along with approval of the specification. **Do not create databases/migrations, change APIs or modify frontend yet.**
6. After constitutional ratification and specification/clarification approval, draft the concrete **S01 `plan.md` and `tasks.md`** for a second approval checkpoint. Explicitly order: current-state/backups → control DB → tenant provisioning → per-database migrations/data reconciliation → secure backend routing/auth/RBAC → multi-database tests → API contract freeze → frontend → final QA.
7. Execute the approved backend-first tasks only when the owner explicitly authorizes implementation, then follow SDD phases 7–9 and the register above.

**Stop condition after S01:** report `AWAITING_OWNER_APPROVAL`, provide objective evidence and ask for the owner's acceptance decision. Do not mark S01 completed or start S02 without explicit approval.

---

## 12. Change-control boundary for this roadmap

This file is intended to be long-lived. The only routine edits after adoption are:

- Updating a season's lifecycle status, verification evidence, checkpoint approvals and archive link **when supported by actual events**.
- Adding an owner-approved clarification or link to its canonical OpenSpec decision.
- Recording an authorized scope/sequence amendment with its reason, affected dependencies and approval reference.

**No agent may** change season order, mark seasons complete without owner approval, rewrite the Constitution, silently resolve report-label ambiguities, treat the HTML as production code, or replace already implemented P2 functionality simply to satisfy this roadmap.

**End of file — initial state: six seasons pending; no season approved or completed.**
