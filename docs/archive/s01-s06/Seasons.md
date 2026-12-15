# Seasons.md — DMS-TELECOM WMS PRO
## Phased SDD Execution Roadmap, Agent Context & Owner Approval Ledger

> **CURRENT (2026-12-15):** S06 is `ARCHIVED` (accepted, Checkpoint C approved after owner manual UAT, archived 2026-12-15; no migration, operational head stays `0033`; new contract frozen at `hashrelation/s06/t01/`; merged into `main`). S05 is `ARCHIVED` (2026-12-14, D-175). S04 is `ARCHIVED` (2026-12-11). S03 was promoted as `eeb0343` and S02 as `c03087e`.

See [historical checkpoint banners](archive/seasons_history_S01_S02.md) for the S01–S02 record.

> **Document type:** Operational roadmap and execution ledger (not a constitutional amendment, canonical requirement specification, or substitute for an OpenSpec change).
>
> **Version:** 2.0 — lean rewrite *(owner-ratified 2026-12-07)*. Removed S01/S02 roadmap text remains in Git history (`git show f0fa434:docs/Seasons.md`).
> **Target repository location:** `docs/Seasons.md`  
> **Project:** P2 / DMS-TELECOM WMS PRO  
> **Execution strategy:** Backend-first → Database → API → Contract Freeze → Frontend → Verification  
> **Implementation seasons:** **6**, each executing its own **9-phase SDD lifecycle**.  
> **Authorization:** Only the project owner may approve scope, authorize implementation, accept a completed season, or approve progression to the next season. An agent may record an approval only **after receiving an explicit owner instruction**.
>
> **Ratification marker:** text marked is proposed policy. It takes effect only when the owner ratifies it; until then Checkpoints A and B stay separate, each task needs its own owner authorization and is verified independently. A marker on a heading covers only what this rewrite changed in that section; unchanged rules stay in force.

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

**Paths:** **do not rename or duplicate `AGENTS.md` without explicit authorization**. The exact HTML filename may include a suffix. Resolve paths by inspection.

### 0.3 Baseline and scope protection

1. Before drafting a season, build a **current-state inventory**: `IMPLEMENTED_AND_VERIFIED`, `IMPLEMENTED_UNVERIFIED`, `PARTIAL`, `DEMO_ONLY`, or `PENDING` for each proposed capability. Base classification on inspected code, migrations, APIs, existing tests and the current application; not on the prototype alone.
2. Do **not** recreate an already functional subsystem merely because it appears as a screen or sample function in Option C.
3. Do **not** delete, rewrite or replace functional **Inventario FO**, **Inventario por Unidad**, **Transferencias**, **Reportes** or **Auditoría** outside the authorized delta. Preserve existing inventory transactions, official templates, movement semantics, ledger immutability and stock non-negativity.
4. Keep engineering specifications in **English**; retain approved user-facing Spanish nomenclature and report labels exactly as specified.
5. Existing PostgreSQL transactional boundaries and stored functions remain authoritative until a separate, approved architecture change demonstrates another safe mechanism. Do not move stock mutation into browser code.
6. No secret, demo account, clear-text password, localStorage security state, static mock metric, fixed demo tenant, or HTML-only role check is acceptable evidence of a secure production implementation.
7. No batch of unrelated cosmetic “improvements” is authorized. Preserve Option C styling only where a season explicitly touches the corresponding interface.
8. Separate **existing functionality**, **pending change**, **proposed design choice**, and **unresolved decision** in every plan and report.

### 0.4 Standing invariants (every season)

Restated here from the Constitution, `AGENTS.md` and the S01/S02 baselines, which prevail. No season, tier or batch rule relaxes them.

**Stock, transactions and audit**
- Balances (General, FO, each Unidad) never go negative. PostgreSQL is the sole authority for stock transactions and persisted valuations; Python/React may only compute display values.
- Transfers, returns and consumption closure are single atomic, idempotent transactions (`operaciones_idempotencia`), atomic **inside the authorized tenant database**.
- `auditoria_eventos` and `actas_reportes` are append-only (migration 0022); correct with counter-transactions. Never edit applied Alembic revisions; historical rows keep legacy values.
- Notifications never replace or erase audit events; clearing a notice does not change stock.

**Identity, authorization and tenancy**
- Identity comes only from the server session cookie (+ `X-CSRF-Token`); no header/query/body selects user or organization. Privileged operations require MFA step-up. Authorization is default-deny and enforced server-side.
- Tenant is resolved only from `principal.organization_id`, fail-closed, never from client input or a default DB. A client-supplied name, URL, schema or connection string cannot select a database; a control-plane outage or unresolved mapping denies access or returns a safe service-unavailable response, **never default to another tenant database**.
- One central control database plus **one independent operational PostgreSQL database per organization** (they MAY share a server/instance). Shared `tenant_id` tables or per-tenant schemas are **not** an acceptable substitute. Do not put operational tenant inventory into the control database.
- No cross-tenant transfers, cross-database joins for operational data or distributed-transaction engine.
- Concurrent requests and reused pooled sessions never carry one tenant's context into another's.
- Identity, permission and administrative operations leave immutable audit evidence.
- Tenant administrator permissions never silently become platform-global; ordinary users get no self-service privilege escalation path. Notices, reports and metrics stay within the authorized tenant and Unit scope.

**Operations and secrets**
- Migrations are per database, with independent revision state; a failed tenant migration MUST NOT silently mark other tenants as migrated. A tenant is activated only after its checks succeed.
- No destructive legacy data migration, implicit tenant assignment of ambiguous records, or automatic dropping of partially provisioned databases without explicit approved recovery rules. **STOP** on unmappable or ambiguously owned records: no blind copy, deletion or reset.
- Database roles are least-privilege. Connection strings and secrets never appear in API responses, HTML, browser data, commits or logs.

**Contracts**
- Contract evidence under `hashrelation/` (`s01/t25/`, `s02/t09/`) is frozen and never edited to absorb drift. `hashrelation/s01/t25/openapi.snapshot.json` is the frozen HTTP contract (`tests/test_openapi_contract.py`); it does not replace DB invariants, migrations or runtime authorization.

---

## 1. Six-season execution map

| ID | Season | Primary dependency | Outcome / completion boundary | Status |
| --- | --- | --- | --- | --- |
| `S01` | Identity, Tenant, Authentication & RBAC | Approved baseline and access specification; ratified Constitution §3.4 (v2; now principle 5 and the approved S01 spec) | Central identity/control database + independent operational PostgreSQL database per tenant, secure routing/provisioning/migrations/isolation + trusted RBAC and administrative Users/Permissions UI | `ARCHIVED` (accepted D-136; archived D-138) |
| `S02` | Three-State Stock Health & Notifications | `S01` permissions and tenant context | Deterministic stock color rules + authorized, lifecycle-managed alerts | `CHECKPOINT_C_SIGNED_OFF` (D-163); promoted to `main`; not archived |
| `S03` | Direct Unit Consumption, Folios & Activities | `S01`; shared inventory transactions | One-step closure + folio-linked consumption and activities | `ARCHIVED` (accepted and archived 2026-12-10) |
| `S04` | Official XLSX Report Adjustments | `S03`; existing reporting infrastructure | Targeted official templates and correct amount/column mappings | `ARCHIVED` (accepted and archived 2026-12-11) |
| `S05` | Configuration Navigation & Catalog Relocation | `S01`; existing catalog functions | Existing category/U.M. management relocated, secured and regression-verified | `ARCHIVED` (accepted and archived 2026-12-14, D-175) |
| `S06` | Analytical Metrics Dashboard | `S01`–`S05` reliable sources | Real and scope-correct stock distribution, coverage and valuation | `ARCHIVED` (accepted and archived 2026-12-15, D-185) |

### 1.1 Dependency and change sequencing

`S01 → S02 → S03 → S04 → S05 → S06 → owner accepts overall delivery; next evolution proposal may be opened`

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
| **3. Especificación** | Draft an OpenSpec change (`proposal.md`, applicable `spec.md`, EARS requirements and acceptance mapping per actual repo conventions). Assign **unique** `[REQ-<DOMAIN>-<NUMBER>]` IDs; do not collide with existing IDs. | Proposed scope, in/out, requirements and evidence IDs, migration/compatibility risks. | No separate owner sign-off here: it goes to Checkpoint AB with plan and tasks. No implementation before AB. |
| **4. Clarificación** | Record every ambiguous rule, edge case and conflict; make decisions explicit instead of inventing requirements. | Decision log or clarification section with `OPEN/RESOLVED`, alternatives, owner decision and date. | **STOP** at unresolved decisions that affect data, security, finances, operations or acceptance tests. |
| **5. Planificación** | Prepare backend-first `plan.md`: schema/transactions → APIs/services → tests → contract freeze → UI → acceptance/rollback. Map changed files and dependencies. | Architecture reasoning, incremental migration plan, risk and test matrix, contract freeze point. | No separate re-approval between spec and plan. No coding before Checkpoint AB. |
| **6. Tareas** | Prepare narrow `tasks.md` with independently verifiable ordered tasks; include owners/agents and test commands. | Task checklist, acceptance IDs, no more work than approved scope. | Submit all five artifacts at Checkpoint AB (§10.2). Only tasks approved for this season are executable (§2.4). |
| **7. Implementación** | Execute approved tasks in sequence: **DB → API → backend validation → contract freeze → frontend → frontend validation**. | Committed diffs or working-tree references, migrations, OpenAPI/schema contract, tests and screenshots where relevant. | Do not continue after a failed gate; no unrelated refactoring or silent contract changes. Batch and stop rules: §2.4. |
| **8. Validación y Auditoría** | Run relevant automated tests, security/tenant checks, regression tests, static/build checks, OpenSpec validation, domain-specific acceptance and drift audit. Submit results to owner. Verification depth follows the season tier (§2.5). | Exact commands, pass/fail logs, requirement-to-test traceability, unresolved issues, rollback instructions and demo/production truthfulness. | Agent reports **AWAITING_OWNER_APPROVAL**; only explicit owner acceptance permits `COMPLETED_APPROVED` and formal archive. |
| **9. Evolución** | After approval, archive the accepted OpenSpec change by the repository's formal process; record links/commit ID in this ledger and prepare the next season's discovery. | Archive identifier, canonical spec update (if applicable), approval record, next season prerequisites. | **No automatic activation of the next season.** Owner must authorize its scope separately. |

### 2.1 Required work products per season

Within the relevant, convention-compliant `openspec/changes/<season-change-id>/` directory (the exact change ID is chosen after inspecting the repository):

- `proposal.md`: justification, current-vs-target behavior, precise scope, compatibility and risks.
- `spec.md` or delta files organized as the repository requires: **requirements** and **acceptance criteria** (formal EARS) distinguished from design.
- `plan.md`: bounded backend-first technical design and migration plan.
- `tasks.md`: actionable small tasks with linked requirement IDs and verification steps.
- `clarifications.md` / `decisions.md` / QA evidence: use the existing canonical repo conventions, not a parallel documentation system if one already exists.
- **Five artifacts per season change (owner rule, 2026-11-04):** `proposal.md`, `spec.md`, `ears.md`, `plan.md` and `tasks.md`. `spec.md` is the canonical requirements source; `ears.md` is a derived artifact kept one-to-one with it and is not an independent authority. Requirement identifiers are `[REQ-<DOMAIN>-<N>]`; task identifiers remain `T1..Tn` (cross-referenced as `S0X/Tn` in `docs/seasontasks.md`).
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

### 2.4 Batch execution inside an approved scope

The Checkpoint AB approval authorizes the approved tasks `T01..Tn` as one continuous batch, in order, unless the owner's wording narrows it (for example, to a baseline task only). Each task is verified, as its tier requires, **before the next task starts**; no owner approval is needed between tasks.

The batch **MUST stop and hand back to the owner** on any of:

- **(a)** a contract change (`hashrelation/` or OpenAPI);
- **(b)** a schema or migration change;
- **(c)** a `FAIL` from the verifier;
- **(d)** crossing into a new season;
- **(e)** an explicit owner gate marker in `tasks.md` (write it as `OWNER GATE`).

How the stops apply:

- Stop **before** making an (a) or (b) change or passing an (e) marker, even if the approved plan already describes it; stop at once if one is discovered mid-task.
- Only a passing verification starts the next task: a `BLOCKED` verdict or a failed check stops the batch like a `FAIL`.
- After a stop, work resumes only on an explicit owner instruction.
- A verified task is recorded as verified, **not** as owner-approved. A PASS is not owner approval.
- The batch rule relaxes none of the `AGENTS.md` Boundaries (ASK FIRST / NEVER), the STOP rules of §2 or the contract re-freeze of §2.2.

### 2.5 Verification tiers by blast radius

| Season | Risk tier | Executor rule | Verification rule | Owner gates |
| --- | --- | --- | --- | --- |
| `S03` — direct consumption: stock mutations, atomicity, non-negative balances | **STRICT** | Implementer MUST differ from verifier | Independent verification of each task; multi-agent review (independent verifier + at least one auditor), full regression and DB-level evidence | AB · §2.4 stops · C |
| `S04` — XLSX mapping | **SINGLE-AGENT** | One agent executes end to end | Executor verifies each task; final independent diff review + full regression before the season closes | AB (incl. exact worksheet/cell mapping) · §2.4 stops · C |
| `S05` — UI catalog relocation | **MULTI-AGENT** (owner, D-169, 2026-12-14; replaces the original single-agent tier) | Claude Planner + Frontend; Codex backend/DB/RBAC verification and independent T02 diff review; OpenCode `DeepSeek 1214` bounded test-only drafts and read-only audits; Pi Coordinator | Independent verification of each task (T01 Codex, T02 Codex, T03 OpenCode sweep + Claude Checkpoint C); final full regression before the season closes | AB · §2.4 stops · C · owner manual UAT |
| `S06` — read-only dashboard | **MULTI-AGENT** (owner, D-177, 2026-12-15; replaces the original single-agent tier) | Claude Planner + Frontend; Codex backend/DB/RBAC execution and independent T02 diff review; OpenCode `DeepSeek 1214` bounded test-only drafts and read-only audits; Pi Coordinator | Independent verification of each task (T01 Claude verifier + OpenCode lineage audit, T02 Codex, T03 OpenCode sweep + Claude Checkpoint C); final full regression before the season closes | AB (incl. event-inclusion and valuation policy) · §2.4 stops · C · T01 contract owner gate |

- **Independent** means the reviewer authored none of the diff under review. Verifiers and auditors do not fix what they review.
- **DB-level evidence** means results observed in PostgreSQL on the private disposable cluster: atomic rollback, concurrency, idempotency, negative-balance rejection and the resulting ledger/audit rows.
- In the single-agent tier, "verifier" in §2.4(c) means the executor's per-task checks and the final independent reviewer.
- **Per-task gate scope (owner, 2026-12-08).** Per-task gates run only the task's focused checks (`pytest tests/<focused>` + `mypy app`, or `pnpm test && pnpm lint && pnpm build`); the full repository regression runs once at Checkpoint C.
- This narrows execution cost only: §2.3 evidence rules, independent verification and the DB-level evidence for stock tasks are unchanged.
- Every tier keeps the evidence rules of §2.3 and needs owner acceptance. `S01` and `S02` are not re-tiered.

---

## 3. Season S01 — Identity, Tenant, Authentication & RBAC (closed)

`COMPLETED_APPROVED` (D-136) and `ARCHIVED` (D-138). The approved requirements baseline is `openspec/changes/archive/2026-11-s01-identidad-tenant-rbac/`; it governs identity, tenant, authentication, MFA and RBAC behavior, including that operational accounts belong to exactly one organization, with **no organization selector at login and no tenant switching**. Its permanent rules are in §0.4.

- **API contract frozen** (D-116). Any later contract change reopens T25.
- **Accepted limitations, still true:** strict `openspec validate` never passed (D-135 equivalent); REQ-RBAC-010 has no standalone parity report and REQ-MIGR-006.2 rests on accepted alternative verification; TOTP elevation and administrative writes were not exercised in a browser; T24 was a rehearsal only, not production certification (D-114).

---

## 4. Season S02 — Three-State Stock Health & Notifications (closed to implementation)

Checkpoint C signed off (D-163, 47/47 ACs traced) and promoted to `main`. Requirements: `openspec/changes/2026-12-s02-salud-stock-notificaciones/`; contract: `hashrelation/s02/t09/`; accepted residuals: `docs/archive/seasons_history_S01_S02.md`. Archive (Checkpoint D) is not recorded.

**Shared stock-state contract (consumed by S06)**, applied to the balance and minimum of the same specific inventory (General, FO and each Unit independently):

- **Rojo / Crítico:** `stock_actual <= stock_minimo`.
- **Amarillo / Bajo:** `stock_minimo < stock_actual <= 1.25 * stock_minimo`.
- **Verde / Óptimo:** `stock_actual > 1.25 * stock_minimo`.

The approved S02 spec governs the remaining cases (including no minimum defined) and the notification lifecycle.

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

**Tier: STRICT (§2.5).** `@arq-reviewer` → `@dba-guard` (atomic stock/folio model) → `@coder` → `@tester` (concurrency/idempotency) → `@form-agent` / `@ux-agent` / `@ui-agent` → `@qa-agent` / `@auditor`.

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

### S04.6 Review focus

**Tier: SINGLE-AGENT (§2.5).** For the executor and the final independent diff review: template/cell contracts, read-only reporting integration, XLSX assertions, template fidelity and drift.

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

### S05.6 Review focus

**Tier: MULTI-AGENT (§2.5), amended status-only 2026-12-14 at Checkpoint AB (D-169).** S05 runs under the owner-approved delegation matrix: Pi Coordinator (governance, dispatch, git); Claude Lead Planner, all Frontend tasks and independent Checkpoint C review; Codex backend/DB/RBAC verification and focused gates; OpenCode (`DeepSeek 1214`) bounded test-only drafts and read-only audits. Claude never self-approves its own T02 frontend diff: it is reviewed independently by OpenCode (static sweep, T03) and Codex (independent diff review). No requirement text changes. For the executor and the final independent diff review: baseline with no unnecessary migration, administrative permission scope, preserved selectors and references, regression and drift.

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

### S06.6 Review focus

**Tier: MULTI-AGENT (§2.5), amended status-only 2026-12-15 at Checkpoint AB (D-177).** S06 runs under the owner-approved delegation matrix: Pi Coordinator (governance, dispatch, git); Claude Lead Planner, all Frontend tasks and independent Checkpoint C review; Codex backend/DB/RBAC execution and focused gates; OpenCode (`DeepSeek 1214`) bounded test-only drafts and read-only audits. T01 (backend) is verified independently by Claude and audited read-only by OpenCode; T02 (frontend) is reviewed independently by Codex. No requirement text changes. For the executor and the final independent diff review: read-model source lineage, fixture mathematics, tenant/Unit scope, real data in the UI, drift.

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


Specialist names should map to the actual installed `.opencode/agents/` filenames or current repository agent registry. Any missing/renamed agent is an assignment issue, **not** permission to fabricate its files or authority. These are responsibilities, not a required headcount: the season tier (§2.5) sets how many agents take part.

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

## 10. Owner approval and state-machine protocol

### 10.1 Allowed status values

| Status | Meaning | Who/what may set it |
| --- | --- | --- |
| `NOT_STARTED` | No approved execution has begun. | Initial state / coordinator. |
| `IN_DISCOVERY` | Inspecting baseline and drafting proposal; no implementation authority. | Agent after owner authorizes discovery. |
| `SPEC_REVIEW` | Specification and clarifications being drafted and resolved; not a separate approval gate. | Agent with evidence. |
| `PLAN_REVIEW` | Full Checkpoint AB package awaiting owner approval. | Agent with evidence. |
| `APPROVED_FOR_IMPLEMENTATION` | Owner explicitly approved Checkpoint AB (scope, plan and tasks). | Agent **only after explicit owner instruction**. |
| `IMPLEMENTING` | Executing approved changes. | Agent after valid plan approval. |
| `VALIDATING` | Code complete; evidence and QA in progress. | Agent with accurate test status. |
| `AWAITING_OWNER_APPROVAL` | QA is complete; owner acceptance of whole season pending. | Agent after gate evidence is available. |
| `CHANGES_REQUESTED` | Owner rejected acceptance or requested in-scope revisions. | Agent after owner feedback. |
| `BLOCKED` | Constitutional, security, decision or test blocker. | Agent, with documented reason. |
| `COMPLETED_APPROVED` | Owner expressly accepted the completed season. | Agent **only after explicit owner approval for this season**. |
| `ARCHIVED` | Approved change formally archived and traceability recorded. | Agent only **after** `COMPLETED_APPROVED` and repository archive policy compliance. |

**Hard invariant:** `test suite PASS` does **not** imply `COMPLETED_APPROVED`; `COMPLETED_APPROVED` cannot be inferred from a previous season's acceptance, a screenshot, a passed OpenSpec command, or an enthusiastic non-specific message. Record the season ID, explicit acceptance wording, date and evidence before changing status.

### 10.2 Approval checkpoints (per season)

- **Checkpoint AB — Spec + Plan sign-off:** one owner approval covers `proposal.md`, `spec.md`, `ears.md`, `plan.md` and `tasks.md`, including migration/security choices and any owner gate markers. There is no separate re-approval between spec and plan. Until then, only analysis and revisions are allowed; only after it may implementation begin.
  - Clarifications that affect data, security, finances, operations or acceptance tests are resolved by the owner before the package is submitted.
  - **Traceability:** every requirement and scenario/AC maps to at least one task and its verification; before Checkpoint C every AC is traced to evidence, with any indirect proof declared (the S02 standard: 47/47 ACs).
  - A later change to approved requirements, scope or plan returns that change to Checkpoint AB.
- **Checkpoint C — Final Acceptance:** Agent submits tests, drift review, verification results, affected files, rollback notes, and demonstrated behavior. Only explicit owner approval may complete the season.
- **Checkpoint D — Archive/Evolution:** Archive accepted change using the repository process and record evidence. Opening the next season for implementation requires its own AB approval.

Every season needs owner acceptance. Suggested exact owner acceptance statement: **`APPROVE S0X FINAL — accepted for completion and formal archive.`** This is an *example* of unambiguous intent, not a requirement for a password-like phrase. Any equally explicit owner instruction naming the season and approval is sufficient.

S01 and S02 passed under the former separate A and B checkpoints; their records are not rewritten.

### 10.3 Season register — update status only with evidence

> Agents may update timestamps/links when events actually occur, never prefill an approval or claim that work passed.

| Season | Status | Checkpoint AB (spec + plan/tasks)? | Final owner acceptance? | Evidence/change reference |
| --- | --- | --- | --- | --- |
| S01 — Tenant/Auth/RBAC | `ARCHIVED` | ☑ (A and B 2026-11-04; amendment D-101) | ☑ (D-136, 2026-11-17) | `openspec/changes/archive/2026-11-s01-identidad-tenant-rbac/` (D-138); `docs/archive/seasons_history_S01_S02.md` |
| S02 — Stock/Notifications | `CHECKPOINT_C_SIGNED_OFF` | ☑ (A D-142; B D-145) | ☑ (D-163, 2026-12-04) | `openspec/changes/2026-12-s02-salud-stock-notificaciones/`; `hashrelation/s02/t09/`; `main` `c03087e` |
| S03 — Consumption/Folios/Activities | `ARCHIVED` | ☑ (2026-12-08) | ☑ (2026-12-10) | `openspec/changes/archive/2026-12-s03-consumo-directo-folios/`; `hashrelation/s03/t05/`; `main` `eeb0343` |
| S04 — XLSX | `ARCHIVED` | ☑ (2026-12-10) | ☑ (2026-12-11) | `openspec/changes/archive/2026-12-s04-ajustes-reportes-xlsx/`; no contract change |
| S05 — Configuration/Catalog | `ARCHIVED` | ☑ (D-169, 2026-12-14) | ☑ (D-175, 2026-12-14) | `openspec/changes/archive/2026-12-s05-configuracion-reubicacion-catalogo/`; no contract change |
| S06 — Metrics | `ARCHIVED` | ☑ (D-177, 2026-12-15) | ☑ (D-185, 2026-12-15) | `openspec/changes/archive/2026-12-s06-metricas-analiticas/`; `hashrelation/s06/t01/` |

### 10.4 Per-season immutable acceptance record (fill after actual owner approval)


Copy this block beneath the relevant season's **approval record** section or maintain an append-only log below this template. Do not erase previous rejected/revised decisions.

```yaml
season_id: S0X
change_id: null
spec_plan_approved_at: null
spec_plan_approval_reference: null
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

#### S03 — Approval checklist

- [x] Preconditions accepted and current consumption model inspected.
- [x] Folio/close/Activities clarifications approved.
- [x] Atomic DB closure, API contract and idempotency/concurrency tests passed.
- [x] Direct-Consumo and Activities FOLIO UI integrated.
- [x] Existing consumption XLSX trigger and regression evidence submitted.
- [x] **Owner explicitly approved S03 final completion.**
- [x] OpenSpec change archived and archive link recorded.

#### S04 — Approval checklist

- [x] Existing report templates and exact workbook cells identified.
- [x] Two acta column mappings and ambiguous monetary label/cell approved.
- [x] Backend `.xlsx` generator adjusted without unwanted template changes.
- [x] Numeric/formula, formatting, permission and report regression tests passed.
- [x] **Owner explicitly approved S04 final completion.** *(2026-12-11)*
- [x] OpenSpec change archived and archive link recorded: `openspec/changes/archive/2026-12-s04-ajustes-reportes-xlsx/`.

The `Reportes` subsection rename mentioned in §S04.4 was outside the approved S04 scope (`proposal.md` §4) and was not done.

#### S05 — Approval checklist

- [x] Existing catalog CRUD examined and minimal-diff approach approved. *(Checkpoint AB, D-169)*
- [x] Catalog administration moved under Configuración. *(T02 APPROVED D-173)*
- [x] Existing category/U.M. references, permissions and inventory forms retained. *(T01 + T03 evidence; owner manual UAT)*
- [x] No unnecessary DB/API recreation or stock mutation introduced. *(T03: drift diff exit 0; no `0034`; head `0033`)*
- [x] **Owner explicitly approved S05 final completion.** *(Checkpoint C signed off 2026-12-14 after manual UAT passed; D-175)*
- [x] OpenSpec change archived and archive link recorded: `openspec/changes/archive/2026-12-s05-configuracion-reubicacion-catalogo/` (D-175).

#### S06 — Approval checklist

- [x] Analytic source-event/valuation definitions and scopes approved. *(Q1–Q12 D-176; D1–D6 ratified D-177)*
- [x] General+FO stock-status distribution fixtures passed. *(T01)*
- [x] General/FO 30-day and each-Unit 7-day coverage fixtures passed. *(T01)*
- [x] Value-by-category calculations and authorized tenant scope tested. *(T01)*
- [x] Charts use real values; no-data/error states tested; regressions passed. *(T03: backend 1,650/0, sql 50, mypy 119 clean, frontend 100 files / 1,073 tests; 28/28 ACs)*
- [x] **Owner explicitly approved S06 final completion.** *(Checkpoint C approved 2026-12-15 after manual UAT passed; D-185)*
- [x] OpenSpec change archived and archive link recorded: `openspec/changes/archive/2026-12-s06-metricas-analiticas/` (D-185).

---

## 11. Starting a season (S03–S06)

Discovery starts only when the owner instructs it. This file defines the work but does not authorize coding.

1. Record the baseline (§2.3). Identify the actual `AGENTS.md`, `docs/constitution.md` ratification status, available subagents, OpenSpec conventions and Git state.
2. Inspect the current code, schema, migrations, APIs and tests the season touches; classify each capability (§0.3.1) and record existing functionality to **reuse rather than reconstruct**.
3. Read only the season's cited source passages (§9.1).
4. Report current state and gaps with a numbered clarification list; get owner decisions on the open items.
5. Draft the five artifacts and submit them once, as the Checkpoint AB package. **Do not create databases/migrations, change APIs or modify frontend yet.**
6. After AB approval, execute backend-first under the batch rule (§2.4) and the season tier (§2.5).
7. Report `AWAITING_OWNER_APPROVAL` with objective evidence and ask for the acceptance decision. Do not mark the season completed or start the next one without explicit approval.

---

## 12. Change-control boundary for this roadmap

This file is intended to be long-lived. The only routine edits after adoption are:

- Updating a season's lifecycle status, verification evidence, checkpoint approvals and archive link **when supported by actual events**.
- Adding an owner-approved clarification or link to its canonical OpenSpec decision.
- Recording an authorized scope/sequence amendment with its reason, affected dependencies and approval reference.

**No agent may** change season order, mark seasons complete without owner approval, rewrite the Constitution, silently resolve report-label ambiguities, treat the HTML as production code, or replace already implemented P2 functionality simply to satisfy this roadmap.

**End of file.**
