# Proposal — S01: Identity, Tenant, Authentication & RBAC (central control DB + database-per-tenant)

> **Current amendment (2026-11-11, owner D-101):** §11 records the approved T21A governance correction. T1–T20 remain APPROVED; T21 remains `AWAITING_OWNER_APPROVAL`, AC-P09-C partial; T21A and T22–T33 are PENDING and unauthorized. Earlier implementation-state summaries below are historical. The approved restricted lifecycle contract is planned, not implemented.

**Change ID:** `2026-11-s01-identidad-tenant-rbac` · **Season:** S01 of S01–S06 · **SDD phase:** 3–6 approved at Checkpoints A/B; 7 active
**Status:** `IMPLEMENTING` — Checkpoints A/B CLOSED/APPROVED (2026-11-04). T1 baseline approved/closed by owner message "Apruebo T1" (D-033); execution stopped, no subsequent task authorized.
**Implementation authority:** owner message "Apruebo Checkpoint B. Autorizo iniciar T1" (D-032 in `docs/seasontasks.md`) authorized only the T1 baseline run. This proposal and constitutional ratification grant no blanket authorization; T2–T33 require express individual authorization.
**Base:** branch `main`, commit `c9b74ae`; working tree carries pre-existing uncommitted documentation changes (see §9).
**Governance:** `docs/constitution.md` v2.0 (ratified 2026-11-03), `.agents.md`, `docs/Seasons.md` §0–§2, §3 (S01), §9–§11.
**Requirement convention:** `REQ-<DOMAIN>-<NNN>` (owner decisions D-003/C16, reconfirmed 2026-11-04; Constitution §1.5). Artifacts of this change: `proposal.md`, `spec.md` (canonical), `ears.md` (derived), `plan.md` and `tasks.md` (T1–T33, plan and breakdown approved at Checkpoint B; individual task acceptance is separate).

---

## 1. Motivation

DMS-TELECOM today has **no authentication**. The actor is whatever string arrives in the `X-Actor` header (`backend/app/security.py:18-35`), the frontend hard-codes `demo-operador` (`frontend/src/services/api.ts:10`), there is a single PostgreSQL database `p2`, and one database role (`p2admin`) owns every object. There is no tenant, organization, user account, password, session, MFA, role matrix, or tenant-to-database routing.

The ratified Constitution v2.0 requires, among other things:

- §3.4 — one **central PostgreSQL control database** (identities, accounts, organizations, memberships, roles, permissions, tenant routing metadata) plus **one independent PostgreSQL operational database per tenant organization**; shared tables with `tenant_id` or schema-per-tenant are explicitly not acceptable substitutes.
- §3.1/§3.2/§3.5, §4.1–§4.9, §9.2, §10.2, §11.2/§11.3 — default-deny, resource-scoped authorization, MFA at privilege boundaries, account lifecycle, server-authoritative sessions, secret isolation, audit coverage, and the Configuración → Usuarios / Permisos area.

S01 closes that gap as the **first and foundational season**: every later season (S02–S06) depends on its permissions and tenant context.

## 2. Ratification record and owner decisions already taken

| ID | Date | Decision (owner) | Status |
|---|---|---|---|
| D-001 (B-001 / C1) | 2026-11-03 | Owner **ratified Constitution v2.0**, including §3.4. Ratification is **not** authorization to implement S01. Header of `docs/constitution.md` updated with a §13.4 Ratification Record. | RESOLVED |
| D-002 (C3) | 2026-11-03 | The existing operational database `p2` becomes the operational database of **Tenant #1 in place** (no data copy), registered in the central control database. Which organization Tenant #1 *is* remains open (C2). | RESOLVED (scope of C3 only) |
| D-003 (C16) | 2026-11-03 | Requirement IDs use `REQ-<DOMAIN>-<N>`. `RF-n` is not used for new requirements. The conflicting text in `.agents.md` §6 is registered (§8.1) and a correction is **proposed, not applied**. | RESOLVED |
| D-004 (C17) | 2026-11-03 | `docs/Design Observation 2.txt` is the current name of the former `Design Observation 2_arquitectura_BD.txt` (content unchanged). It replaces only that name; all other context sources keep their roles. A repository search found no references to the old name, so no reference needed correcting. | RESOLVED |
| D-005 | 2026-11-03 | Owner authorized documentary writes for S01 only (constitution header, `docs/seasontasks.md`, `proposal.md`, `spec.md`); not `backend/`, `frontend/`, migrations, databases, commits, branches. | RESOLVED |
| D-006 | 2026-11-04 | Governance: five artifacts per Season (`proposal.md`, `spec.md`, `ears.md`, `plan.md`, `tasks.md`); keep `T1..Tn` and cross-reference as `S01/T1`; the 14-line `RF-x`→`REQ-<DOMAIN>-<NUMBER>` terminology diff confirmed and applied. | RESOLVED / APPLIED |
| D-007 | 2026-11-04 | Group 1: C2 (one company = one tenant; Tenant #1 = DMS-Telecom on `p2`), C4 (one organization per operational account; separate Administrador de Plataforma), C9 (catalogs per tenant; assignments in tenant DB). | RESOLVED |
| D-008 | 2026-11-04 | Group 2: C5 (local Argon2id, opaque sessions, cookie/CSRF, lifetimes 30 min/8 h and 12 h/7 d), C6 (offline TOTP, 5-min elevation, 5 attempts), C19 (`X-Actor` fully retired before acceptance). | RESOLVED |
| D-009 | 2026-11-04 | Group 3: C7 (roles, Unit-based Supervisor scope, no Zone entity required) and C8 (all APIs authenticated; General/FO visibility by «Ver»). Matrix P09 still pending. | RESOLVED (matrix BLOCKED) |
| D-010 | 2026-11-04 | Group 4: C12 (CLI and panel over one provisioning service; retain partial DBs; no auto-deletion) and C20 (central security audit vs tenant operational audit). | RESOLVED |
| D-011 | 2026-11-04 | Group 5: C10, C11, C13, C14, C15, C18 (preparation only; nothing installed or created). | RESOLVED (parameters pending) |
| D-012 | 2026-11-04 | C21 (read-only organization indicator; no tenant switching; `REQ-ROUTE-005` retired), C22 (globally unique login identifier; no organization selector at login), C23 (minimal Platform Administration panel inside S01). | RESOLVED |
| D-013 | 2026-11-04 | `REQ-MIGR-003` / `AC-MIGR-003.1` precision approved: per-tenant migration results recorded independently; B's failure never invalidates A's verified success. | APPROVED (wording) |
| D-014 | 2026-11-04 | MFA configuration: `P2_TOTP_WINDOW_SECONDS=600` is **not** treated as conflicting with the 30 s TOTP interval (no code consumes it; meaning undefined). Existing MFA settings/dependencies are preparatory and prove nothing; fate is `TECHNICAL_PARAMETER_PENDING` (P21). `config.py` and dependencies unchanged. | RESOLVED |
| D-015 | 2026-11-04 | Annex A review: owner confirmed the PA/OA/SZ/TC structure and set six precisions (deny-by-default with every non-denied initial value documented; OA admin access to all inventories of its own tenant; SZ configurable only within assigned Units; TC keeps Unit-scoped inventory/consumption/activities/reports without advancing S03; PA gains no operational access by administering an organization; E1–E10 kept). Matrix revised as Annex A-v2 (`spec.md` §12): still `PROPOSED`, P09 still `BLOCKED`. | PROPOSED (not approved) |
| D-016 | 2026-11-04 | G-4 authorized and applied: 34 `test_<RF_ID>_` lines replaced by `test_REQ_<DOMAIN>_<NUMBER>_` in `.agents.md`, `qa-agent.md`, `tester.md`; verified terminology-only. | APPLIED |
| D-017 | 2026-11-04 | *(superseded by D-025/Q8)* P23: owner proposed protected creation of the first OA through the provisioning service (secure credentials, TOTP enrollment, audit, no PA inventory access). Refined in `spec.md` §12.5 (option A, single-use activation, proposed REQ-PROV-011 not merged); parameters P24 pending. | PROPOSED (not approved) |
| D-018 | 2026-11-04 | Q1=A: OA reads General/FO by default in its tenant; SZ/TC no default read, grantable read-only; no scope widening or write. | RESOLVED (matrix PROPOSED) |
| D-019 | 2026-11-04 | Q2=B: SZ may create/confirm transfers and returns only when configured and within its Units/resources; TC never in S01; backend checks origin, destination, type and scope; stock invariants intact. Open: counterpart bound (P25). | RESOLVED (parameter pending) |
| D-020 | 2026-11-04 | Q3=A: only OA writes Referencia and Unit local configuration; SZ/TC read only. | RESOLVED |
| D-021 | 2026-11-04 | Q4=A: SZ/TC read their own organization's catalog by default; no writes; no other tenant. | RESOLVED (two derived initial values await confirmation) |
| D-022 | 2026-11-04 | Q5=B: the 14 initial values N-SZ-1..6, N-TC-1..8 accepted; checked consistent with Q1–Q4. | RESOLVED |
| D-023 | 2026-11-04 | *(superseded by D-027)* Q6=B: PA-initiated protected, audited, single-use recovery of an OA; no secrets visible; no OA session for PA; sessions revoked and TOTP re-enrolled at redemption; emergency path. Merged as `REQ-AUTHN-015`; mechanism P26. | RESOLVED (parameter pending) |
| D-024 | 2026-11-04 | Q7=A: post-provisioning verification limited to technical metadata. Merged as `REQ-PROV-012`. | RESOLVED |
| D-025 | 2026-11-04 | Q8=B: first OA activated only through the protected local CLI; lifecycle PROVISIONED / PENDING_ADMIN_ACTIVATION / ACTIVE. Merged as `REQ-PROV-011`; supersedes the earlier activation-credential proposal (D-017). | RESOLVED (parameter pending) |
| D-026 | 2026-11-04 | Simplification directive: orientation accepted; no target counts; merge redundant requirements without losing invariants; no states, tables or abstractions without need; ordinary technical parameters resolved in `plan.md`; panel scope unchanged (C23); `argon2-cffi` authorized for the implementation phase after a compatibility check (nothing installed). | RESOLVED |
| D-027 | 2026-11-04 | Q6 simplified: OA recovery only as an exceptional procedure through the **local CLI** (authorization, audit, invalidation of credentials and sessions); no PA-initiated or panel recovery; no automatic operational access for PA. Replaces `REQ-AUTHN-015` (merged into `REQ-AUTHN-014`). | RESOLVED |
| D-028 | 2026-11-04 | Q2 accepted for SZ: transfers only with the permission, only to/from assigned Units of its organization (other end: General/FO of its own tenant), always through the backend and PostgreSQL transactional functions; section scope not carried over. Q4 values N-SZ-7/N-TC-9 confirmed; the CLI operator is a privileged infrastructure identity (risk accepted). | RESOLVED |
| D-029 | 2026-11-04 | **Checkpoint A closed.** Owner approved the simplified specification (59 active requirements and their scenarios as baseline), the permission matrix Annex A-v4 (`P09`) and decisions C2–C23, Q1–Q12; authorized planning and tasks for S01. Not an authorization to implement code, migrations or dependencies. | APPROVED (Checkpoint A) |

**Reading rule for this table.** Status values show the state at the date each row was recorded and are kept as history. Later rows supersede or complete them: D-002 "which organization Tenant #1 is remains open" → D-007 (C2); D-003 "correction proposed, not applied" → D-006 and D-016 (applied); D-009, D-015 and D-018 (matrix `PROPOSED`/`BLOCKED`) → D-029 (matrix A-v4 approved); D-011 "parameters pending" → delegated to `plan.md` (`spec.md` Annex B); D-017 → D-025; D-019 "counterpart bound pending" and D-021 "two derived values await confirmation" → D-028; D-023 → D-027; the lifecycle names in D-025 (PROVISIONED / PENDING_ADMIN_ACTIVATION / ACTIVE) → the final lifecycle PROVISIONING / PENDING_ADMIN_ACTIVATION / ACTIVE / FAILED / SUSPENDED (`spec.md` REQ-PROV-004).

Behavior decisions C2, C4–C15, C18–C23 were taken by the owner on 2026-11-04 (rows D-006 to D-029 below; full register in `spec.md` §9). Their ordinary technical parameters are delegated to `plan.md` (`spec.md` Annex B); the permission matrix (`P09`, `spec.md` Annex A-v4) was approved by the owner on 2026-11-04 together with Checkpoint A (D-029). **None of these decisions authorizes implementation.**

## 3. Current state versus target (kept separate per Seasons.md §0.3.8)

### 3.1 Existing functionality — reuse, do not rebuild

| Capability | Classification | Evidence |
|---|---|---|
| `X-Actor` shape validation (1..100 chars, no control chars; 422 before DB) | IMPLEMENTED_UNVERIFIED | `backend/app/security.py:18-35`, `tests/test_actor_header.py` (tests not run in this discovery) |
| Admin / section-scope / Unit-membership checks (`administradores`, `actor_almacen_scopes`, `equipos_integrantes`) and helpers `assert_scope`, `assert_authenticated`, `require_admin`, `assert_equipo_access`, `equipos_visibles` | PARTIAL | `security.py:45-152`; binary admin flag only; Python-side only |
| Transactional stock engine (`fn_*` PL/pgSQL), idempotency table, append-only ledger triggers, 30 linear Alembic revisions | IMPLEMENTED_UNVERIFIED | `backend/alembic/versions/0001..0030`; `openspec/openspec.yaml` `domain_rules` |
| Per-request async session, structured error model, `X-Trace-Id` telemetry, CORS allow-list | IMPLEMENTED_UNVERIFIED | `app/db.py`, `app/errors.py`, `app/telemetry.py`, `app/main.py` |
| Test infrastructure (pytest + one shared `p2_test`, `sql_tests`, vitest) | IMPLEMENTED_UNVERIFIED | `tests/conftest.py`, `sql_tests/conftest.py` |

These are **preserved**. S01 must not rewrite the General/FO/Unit inventory, transfer, consumption, report or audit engines (Seasons.md §S01.2).

### 3.2 Pending change (S01 target)

Login and server-side sessions (local Argon2id, opaque cookie sessions, CSRF); offline TOTP MFA at privileged boundaries; organizations and single-organization memberships; roles Administrador de Plataforma, Administrador de Organización, Supervisor Zonal (assigned Units) and Técnico Cuadrilla with Ver/Crear/Editar/Eliminar and domain actions (matrix `PROPOSED`, Q1–Q5 applied); Usuarios and Permisos administration; central control database; per-tenant operational databases; server-side tenant routing with per-tenant pools; one shared provisioning service (CLI and panel) with metadata-only verification (Q7) and lifecycle PROVISIONED / PENDING_ADMIN_ACTIVATION / ACTIVE; first Administrador de Organización activated only through the protected local CLI (Q8); exceptional account recovery only through the local CLI (Q6); independent per-database migrations; backup/restore evidence; legacy `p2` registered as Tenant #1 (DMS-Telecom) in place; complete retirement of `X-Actor`; login screen (no organization selector), header read-only organization indicator and user/role, `Configuración → Usuarios / Permisos`, and a minimal Platform Administration panel that cannot activate, recover or issue credentials.

### 3.3 Demo-only (not evidence of implementation)

Option C login, header selectors, demo profile cards, simulated MFA, `Demo123!` credentials, `localStorage` sessions (`docs/DMS_TELECOM_DEMO_VISUAL_OPCION_C.html`). None of these may reach production (Constitution §4.9, §11.5).

### 3.4 Proposed design choices (this proposal)

- Database-per-tenant is **fixed by §3.4**, not a choice. Its mechanics are recorded in `plan.md`, approved at Checkpoint B (`spec.md` Annexes A/B).
- Identity stays authoritative in the control database; the tenant database stores opaque, backend-validated account identifiers (no cross-database foreign keys, C9).
- The permission matrix (`spec.md` Annex A-v4) was prepared by the orchestrator and approved by the owner at Checkpoint A (2026-11-04, D-029).

### 3.5 Unresolved decisions

All behavior clarifications are resolved and approved with the specification (Checkpoint A closed, D-029). Checkpoint B is also approved (D-032), and T1 results are approved (D-033); the current gate is express owner authorization naming a subsequent task.

## 4. Scope

### 4.1 In scope

1. Central control database `dms_control` (illustrative name) and its schema, migration chain and backup/restore boundary.
2. One independent operational PostgreSQL database per tenant; separate physical database identity (not schemas, not `tenant_id`).
3. Authorized tenant provisioning and lifecycle (`PROVISIONING / PENDING_ADMIN_ACTIVATION / ACTIVE / FAILED / SUSPENDED`, `spec.md` REQ-PROV-004), idempotent and fail-closed.
4. Server-side tenant resolution and connection routing with a deny-by-default allow-list, pooled-session isolation and outage fail-closed behaviour.
5. Authentication (local credentials with Argon2id, opaque cookie sessions, CSRF, "Mantener sesión iniciada", logout, immediate revocation, abuse protection) and offline TOTP MFA at privileged operations; complete retirement of `X-Actor` as identity source.
6. RBAC: roles, module actions, domain actions, resource scope; Usuarios and Permisos administration with immutable audit.
7. Applying authenticated tenant and Unit authorization to existing read/write/search/export/admin routes, **preserving existing API contracts and PostgreSQL stock functions** as far as compatible.
8. Per-database migration orchestration with manifest and independent revision tracking; legacy `p2` registered as Tenant #1 in place (D-002) with reconciliation evidence.
9. Cross-database isolation test suite with at least two tenant databases and overlapping identifiers.
10. Frontend (after contract freeze only): login (no organization selector), header read-only organization indicator and user/role, `Configuración → Usuarios / Permisos` scaffolding.
11. Minimal Platform Administration panel for the Administrador de Plataforma (organizations, provisioning request/status, authorized central audit); no access to tenant inventories; not a SaaS platform (C23, scope expansion approved by the owner).

### 4.2 Out of scope (unchanged behaviour)

- Rewrite of General/FO/Unit inventory, transfer/return or consumption engines; new inventory movement model.
- Stock notifications and bell (S02), direct consumption/folios/activities (S03), XLSX adjustments (S04), catalog relocation (S05), metrics (S06). Only a minimal protected placeholder strictly required by the approved integration plan is allowed.
- Cross-tenant stock transfers, cross-database joins for operational data, distributed-transaction engines, separate physical servers, billing, fleet GPS, unrelated cloud infrastructure.
- Destructive or implicit legacy migration; automatic dropping of partially provisioned databases; implicit tenant attribution of ambiguous records.
- Production use of demo accounts, `Demo123!`, localStorage sessions or simulated MFA.
- Any visual redesign beyond login, header context, the Configuración scaffolding and the minimal Platform Administration panel; passkeys/WebAuthn, external SSO and e-mail recovery (postponed).

## 5. Architecture target and preliminary data-ownership matrix

```text
PostgreSQL instance(s) — may be ONE physical server (Constitution §3.4)
├── dms_control        [illustrative name]   organizations/tenants, tenant DB registry, identities,
│                                            credentials/MFA/sessions, memberships, roles, permissions,
│                                            assignments, security audit, provisioning/migration manifest
├── p2                 [existing DB → Tenant #1 in place, D-002]   operational
└── <tenant B DB>      [provisioned]                               operational
```

| Entity group | Owner | Status |
|---|---|---|
| Organizations/tenants, tenant DB registry, lifecycle state | control | proposed |
| Identities, credentials, TOTP secrets/elevations, sessions | control | proposed |
| Memberships (one organization per operational account), roles, permissions, role→action matrix | control | RESOLVED (C4, C9) |
| Central security audit (authentication, MFA, sessions, identity administration, role/permission/membership changes, provisioning, denials, context changes) | control | RESOLVED (C20); mechanism P20 |
| Provisioning and migration manifests | control | proposed |
| `categorias`, `catalogo_materiales`, `ums` (catalogs) | tenant DB, independent per company | RESOLVED (C9) |
| `secciones`, `inventario_almacen`, `inventario_fibra`, `inventario_equipos`, `equipo_material_config`, `referencia_materiales` | tenant | proposed |
| `equipos` (Units) and operational Unit-to-user assignments (`equipos_integrantes` successor) | tenant (opaque, backend-validated account identifier, P11) | RESOLVED (C9) |
| `movimientos_*`, `seguimientos*`, `actas_reportes`, `actividades_reportes`, `historial_importaciones` | tenant | proposed |
| `auditoria_eventos` (operational ledger), `operaciones_idempotencia` | tenant (operational audit) | RESOLVED (C20) |
| `administradores`, `actor_almacen_scopes` | superseded by central roles; mapping P12 | pending parameter |
| Legacy/vestigial tables (`audit_logs`, `user_warehouse_scopes`, `user_mfa_seeds`, `mfa_elevations`, `mfa_attempts`, `skus`, `warehouses`, `stock_*`, `vehicles`, `fleet_allocations`, …) | excluded from the new tenant baseline; **not dropped** in S01 without an approved task | pending decision in plan |

Status labels `proposed` / `pending parameter` in this table date from the discovery stage; the technical mechanisms are fixed in `plan.md` (approved at Checkpoint B, D-032) and the behavior decisions are approved with the specification (D-029).

No cross-database foreign keys are assumed; cross-database identifiers are opaque and application-validated.

## 6. Compatibility and risk summary

| # | Risk | Mitigation direction (to be fixed in `plan.md`) |
|---|---|---|
| R1 | Default-deny gap: reads such as `GET /equipos`, `/movimientos`, `/fibra`, `/catalogo*`, `/inventario/secciones*` currently accept any well-formed `X-Actor`; `tests/test_seguridad.py:51` pins this. | Explicit decision C8; contract-versioned change; tests rewritten only with owner approval. |
| R2 | Single DB role `p2admin` owns all objects; ledger immutability relies on triggers an owner can disable. | Separate provisioning, migration and runtime roles; least privilege; role-ownership plan for `p2` in place. |
| R3 | Actor identity is free text in seven places (`administradores`, `actor_almacen_scopes`, `equipos_integrantes.usuario`, `auditoria_eventos.usuario`, `seguimientos.usuario`, `movimientos_cabecera.usuario`, `operaciones_idempotencia.actor`); the ledger is append-only. | Mapping table or preserve legacy text (C10); never rewrite ledger rows; E-1 (migration 0028) is a one-time dispensation and is not reusable. |
| R4 | Alembic is bound to one URL (`alembic/env.py:7,32`); tests use one shared `p2_test` with `TRUNCATE`. | New orchestrator and manifest; two-tenant fixtures; baseline tests recorded before any write. |
| R5 | Global uniqueness today (`ums.nombre`, `secciones.nombre`, global folio sequence `R0001…`). | Becomes per-tenant by construction; compatibility documented per Constitution §3.5/§9.4. |
| R6 | No backup/restore, CI, container or secret-manager tooling exists. | Specified and verified in S01 (REQ-MIGR). |
| R7 | In-place conversion of `p2` (D-002) changes role ownership and connection credentials of a live database. | Pre-change backup, dry run on a restored copy, rollback evidence; owner approval of the cutover plan. |
| R8 | `openspec` CLI is not installed; `openspec validate --specs --strict` (Constitution §12.3c) cannot be run today. | C18 authorizes preparation only; version and procedure are P18; nothing installed. |
| R9 | `db/ddl.sql` is at revision 0029 while head is 0030. | Regenerate under an approved task; not part of this discovery. |
| R10 | `X-Actor` retirement (C19) changes FastAPI dependencies, the React client and existing tests (`tests/test_actor_header.py`, `tests/test_seguridad.py:51`). | Planned explicitly; test changes need owner approval; tests are never weakened (P19). |
| R11 | An Argon2id library is not declared in `backend/pyproject.toml`; `pyotp` and `cryptography` are declared but unused. | Dependency addition requires owner authorization (P04). |
| R12 | The Platform Administration panel (C23) widens frontend scope beyond `Seasons.md` S01.1. | Owner-approved expansion; scope fixed to four functions (REQ-UI-008). |
| R13 | C21/C22 deviate from `Design Observation 2.txt` (organization selector at login and in header) and `Structure.txt`. | Recorded as owner-approved deviation in `spec.md` §14. |
| R14 | Preparatory MFA settings may be mistaken for working MFA. | `spec.md` §4.1 states they are preparatory; P21. |
| R15 | The CLI operator (activation and recovery) has host access and can observe a typed password or displayed TOTP secret; "PA never sees credentials" is procedural. | Accepted by the owner (infrastructure identity); hidden prompt, secret shown once, audit with OS user (`plan.md` §3.8). |
| R16 | Legacy actors with section scopes have no role in the S01 model; Q2 drops the section-scope concept. | Owner-supplied actor→role list at cutover; unlisted actors get no access; parity report (`plan.md` §3.4). |
| R17 | Q8 refines C12's "automatic ACTIVE": ACTIVE only after the CLI activation. | Applied (`REQ-PROV-004`); recorded in `spec.md` §9.3 X4. |

## 7. Subagent plan (responsibilities, not authority)

The `.opencode/agents/` directory contains all 11 agents. In this session they are marked manual-only for the Task tool, so reviews performed by the orchestrator in their perspective (`.agents.md` §5) must be recorded as **orchestrator-perspective reviews**, not as subagent approvals. Planned sequence for S01: `@arq-reviewer` → `@sec-ops` → `@dba-guard` → `@coder` → `@tester` → `@ux-agent`/`@ui-agent` (after contract freeze) → `@qa-agent`/`@auditor`; `@state-agent` for evidence and `docs/seasontasks.md`. No agent approves its own work, ratifies text, or advances a season.

## 8. Governance discrepancies and their status

### 8.1 `.agents.md` used `RF-n`; Constitution §1.5 and decision D-003 use `REQ-<DOMAIN>-<N>` — **APPLIED and verified (terminology only)**

History preserved: the discrepancy was registered on 2026-11-03 (occurrences in `.agents.md` lines 18, 75, 617, 706, 712, 1285, 1295, 1914, 1933; `qa-agent.md` 19, 108, 114; `tester.md` 20, 30). On 2026-11-04 the owner confirmed the 14-line diff and it was applied: `RF-x`/`RF-1..RF-n` → `REQ-<DOMAIN>-<NUMBER>`, and `test_<RF_ID>_...` → `test_REQ_<DOMAIN>_<NUMBER>_...` on the two lines that define the rule (`.agents.md` 1285, `tester.md` 20). Verified by `git diff` (14 insertions, 14 deletions, no other line changed) and by `grep` (no `RF-x`/`RF-n` remains in `.agents.md` or `.opencode/agents/`). Historical `RF-3`/`RF-5` in `openspec/specs/001_core_logistics` are untouched. All responsibilities, restrictions, audit criteria and the obligation that every requirement has a passing test were preserved.
**G-4 applied (2026-11-04, owner-authorized):** the 34 lines (34 occurrences, all in the form `test_<RF_ID>_`; `.agents.md` 17, `qa-agent.md` 1, `tester.md` 16) now read `test_REQ_<DOMAIN>_<NUMBER>_`. Verification: `git diff` vs HEAD over the three files = 48 changed lines (14 + 34); a normalizer mapping both spellings to one token finds 0 non-terminology differences; `grep` finds no `RF_ID`, `RF-x` or `RF-n` in `.agents.md` or `.opencode/agents/`; no `RF-*` in `docs/Seasons.md`, `docs/constitution.md` or `openspec/openspec.yaml`; historical `RF-3`/`RF-5` in `openspec/specs/001_core_logistics` untouched; no competence, restriction, description or existing test name altered. Terminology is now aligned in `.agents.md`, the two subagents, `Seasons.md` and the S01 artifacts, so this discrepancy is **closed**; the S01 artifacts keep the history.

**Harmonization (2026-11-04):** the remaining example `test_RF_001_categoria_persisted` (`.agents.md`, `tester.md`) became `test_REQ_CAT_001_categoria_persisted`; the three files now differ from HEAD by 50 lines (14 + 34 + 2), terminology only.

### 8.2 Artifact set and task identifiers — RESOLVED by the owner

Five artifacts per Season (D-006) are recorded in `docs/Seasons.md`; the three artifacts of `.agents.md` §6 are not reduced. Task identifiers stay `T1..Tn`; `docs/seasontasks.md` uses `S01/T1` cross-references. The earlier `S01-T<NNN>` proposal is withdrawn.

### 8.3 `openspec/openspec.yaml` rule `actor_header`

It records an unauthenticated `X-Actor` as a "known deviation from Constitution §3.1/§3.3". C19 resolves that `X-Actor` is fully retired before S01 acceptance; the canonical rule is amended through the approved OpenSpec delta in the implementation phase (P19). The file is not edited now.

### 8.4 `docs/Seasons.md` register

§10.3 row for S01 is synchronized to `SPEC_REVIEW` then `PLAN_REVIEW` after Checkpoint A (2026-11-04) (status/evidence only, as allowed by §9.4/§12) and the five-artifact rule is recorded; all other content is unchanged.

### 8.5 Constitution editorial notes

§6 and §11 lack subsections 6.1, 6.6 and 11.1; §6.2 differs from current seguimiento-based behavior (assigned to S03). Recorded in the Ratification Record; no normative change. Constitution §3.2 (organization selector shows only entitled tenants) is satisfied by C21/C22: each operational account is entitled to exactly one organization, so the header shows a read-only indicator and there is no selector or switching; Informative Appendix A rows mentioning a tenant selector are informative and are refined by those owner decisions. No conflict requiring a Constitution change was found.

### 8.6 Missing tooling

`openspec` CLI absent from `PATH`; `openspec validate` is `NOT_RUN`. Authorization covers preparation only (C18/P18).

## 9. Working-tree baseline and write set

At the start of this revision (`main` @ `c9b74ae`): ` D docs/Design Observation.txt`, ` M docs/Structure.txt`, ` M docs/constitution.md`, `?? docs/Design Observation 2.txt`, `?? docs/Seasons.md`, `?? docs/seasontasks.md`, `?? openspec/changes/2026-11-s01-identidad-tenant-rbac/`. Revision v2 modifies only documentation: `.agents.md` and `.opencode/agents/{qa-agent,tester}.md` (terminology, 14 lines), `docs/Seasons.md` (S01 register row and artifact rule), `docs/seasontasks.md`, and the files of this change. Nothing in `backend/`, `frontend/`, migrations or PostgreSQL is touched; no dependency installed; no commit or branch created. Recommendation (not performed): commit the ratified constitution on its own so that the Ratification Record can cite a hash.

## 10. Artifacts and approval gates

| Artifact | State |
|---|---|
| `proposal.md` (this file) | approved scope at Checkpoint A; updated 2026-11-04 |
| `spec.md` (canonical v3.1: 83 identifiers, 59 active, 24 reserved-inactive; active scenarios per §5; Annex A-v4 matrix) | **APPROVED — Checkpoint A, 2026-11-04** |
| `ears.md` (derived from `spec.md` v3.1, one-to-one with it) | approved baseline (derived) |
| `plan.md` | **APPROVED — Checkpoint B, 2026-11-04 (D-032)** |
| `tasks.md` | **Breakdown approved — Checkpoint B; T1 `[x]` approved (D-033), T2–T33 `[ ]` pending** |

**Checkpoints A/B: CLOSED — APPROVED by the owner on 2026-11-04.** T1 baseline approved/closed (D-033). Execution stopped; no subsequent task is authorized.

## 11. Owner-approved T21A governance recovery (2026-11-11, D-101)

The owner accepted the read-only architectural assessment and authorized documentation amendments only. Approved R01, REQ-PROV-004 and AC-P09-C already require PA lifecycle administration, but plan §4 and T19 omitted a state-change command. T19 remains APPROVED under D-072 with its original implementation/evidence; T21 remains `AWAITING_OWNER_APPROVAL` and AC-P09-C partial. This amendment assigns the residual implementation and verification to **T21A — Organization Lifecycle State-Change API and AC-P09-C Completion**, without changing T22–T33 numbering or unrelated S01 scope.

Accepted decisions: restricted `PATCH /api/v1/plataforma/organizaciones/{organizacion_id}/estado`, existing `plataforma.admin`, MFA and CSRF/Origin, only `ACTIVE ⇄ SUSPENDED`, central atomic state/audit update, and the explicitly approved `409 ORGANIZATION_STATE_CONFLICT` contract (`plan.md` §§3.7.1/4.1). Suspension denies subsequent operational access without mass session revocation; reactivation admits only independently valid, unexpired, unrevoked and currently authorized sessions. Already-authorized operations may finish; no immediate cancellation or instantaneous checked-out connection disposal is promised. These observable clarifications are recorded against existing IDs in `spec.md` §9.4 and mirrored in `ears.md`; no requirement body, identifier, matrix cell or baseline count is replaced.

One narrow dependency exception permits future **separately authorized** T21A execution using T21's completed partial evidence before T21 approval. It does not approve T21 or start T21A. T22 requires both tasks APPROVED and separate authorization; T25 explicitly includes T21A. Runtime privilege verification must use the real control runtime role; fixture-owner/broad-DML success is insufficient. No new state, application permission, table, schema migration, privileged web credential or frontend workflow is required. Existing provisioning/CLI boundaries, offline-first behavior and operational records are preserved. The unresolved numeric P13 pool-release bound stays visible, without inventing a timed guarantee.

Effective documentation set: this proposal, `spec.md` clarification addendum, derived `ears.md` addendum, `plan.md`, `tasks.md`, `docs/Seasons.md` and `docs/seasontasks.md`. Approval source: owner message **“S01 — Owner Approval: T21A Governance Amendment”**, recorded as D-101. Designated implementation/review responsibilities and acceptance checks are in T21A; no independent specialist approval or implementation result is implied. No code/tests/DB/migration/commit/branch is authorized in this amendment turn. **STOP for explicit T21A implementation authorization.**
