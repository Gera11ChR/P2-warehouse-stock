# Specification — S01: Identity, Tenant, Authentication & RBAC

**Change ID:** `2026-11-s01-identidad-tenant-rbac` · **SDD phase:** 3–6 approved; 7 active · **Season status:** `IMPLEMENTING` — Checkpoints A/B CLOSED/APPROVED (2026-11-04); T1 APPROVED/CLOSED (D-033); execution stopped, no next task authorized. Current task states and approval references: `docs/seasontasks.md` §C.
**Companion:** `proposal.md`. **Governance:** `docs/constitution.md` v2.0 (ratified 2026-11-03), `.agents.md`, `docs/Seasons.md` §3, `openspec/openspec.yaml`.
**Sources consulted:** `docs/Design Observation 2.txt` (lines 4-6 architecture reference; 20-21 header selectors; 100-235 login/RBAC/Configuración), `docs/Structure.txt` (lines 4, 33, 47, 140-178), Option C HTML (login/header only), `backend/app/security.py`, `backend/app/db.py`, `backend/alembic/`.
**Separation rule (Constitution §1.2):** this document defines *what* must be true. Mechanisms are in `plan.md`, approved at Checkpoint B; each task still requires individual authorization and acceptance.
**Convention:** identifiers are `REQ-<DOMAIN>-<NNN>` (decision D-003). Domains: `TENANT`, `AUTHN`, `RBAC`, `PROV`, `ROUTE`, `MIGR`, `ISO`, `UI`. None collides with existing canonical domains (`ACT, CAT, DASH, DEC, FO, MAT, PURGA, REF, REP, REPACTA, REPINV, STOCK, TEAM, UNI, VALOR`). Scenario identifiers `AC-<DOMAIN>-<NNN>.<k>` are the acceptance-criteria IDs.
**Markers:** `[RESOLVED-Cnn]` / `[RESOLVED-Qn]` = behavior decision approved by the owner (§9, §9.2). `[PLAN-Pnn]` = ordinary technical parameter delegated to `plan.md` (Annex B); it is not an owner question and does not change behavior, but the requirement cannot be verified as final until `plan.md` fixes it. `[RESOLVED-P09]` = the permission matrix (Annex A-v4), approved by the owner on 2026-11-04. `[PROPOSED]` = an orchestrator proposal that is **not** an owner decision.
**Revision:** v3.1 (v3.0 simplification, approved by the owner on 2026-11-04 as the baseline of S01 — Checkpoint A closed; v3.1 only updates status wording, §14.3): 59 active requirements and the active scenarios of §5. Merged requirements stay as reserved `MERGED` identifiers; change log in §14. Later requirement changes need a traceable change recorded in §14 and a regenerated `ears.md`.

---

## 1. Purpose

Establish trusted, server-enforced identity and organization/resource authorization on the mandatory hybrid architecture of Constitution §3.4: one central PostgreSQL control database plus one independent operational PostgreSQL database per tenant organization, with secure routing, provisioning, independent migrations, recovery, and verified isolation, while preserving all existing intra-tenant inventory behavior.

## 2. Scope

**In:** see `proposal.md` §4.1. **Out:** see `proposal.md` §4.2. Season boundaries (S02–S06) are not altered.

## 3. Glossary and nomenclature

- **Control database (`dms_control`, illustrative):** the single central PostgreSQL database for identity, organization, membership, role, permission and routing metadata. Contains no operational inventory.
- **Tenant:** a company (organization) with its own operational database (C2, RESOLVED 2026-11-04: one company = one tenant; branches, Units and groupings live inside the tenant). Database-per-tenant is fixed by Constitution §3.4.
- **Tenant database / operational database:** the independent PostgreSQL database holding that tenant's inventory, Units, movements, consumption, activities, reports and operational audit.
- **Principal:** an authenticated account acting through a session. Two identity classes exist and are never merged: **operational accounts** (belong to exactly one tenant) and **Administrador de Plataforma** identities (central; no tenant, no operational-data access).
- **Membership:** the control-database relation binding an operational account to its **single** organization (tenant) and role (C4, C21).
- **Resolver:** the server-side component that maps an authenticated, authorized principal and permitted tenant selection to a tenant database connection.
- **Legacy database:** the existing single database `p2` (decision D-002: becomes Tenant #1 in place).
- **Official Spanish UI labels (unchanged unless noted):** Administrador (UI label of Administrador de Organización), Administrador de Plataforma, Supervisor Zonal, Técnico Cuadrilla, Organización / Tenant (read-only indicator, C21), Usuario, Rol, Usuarios, Permisos, Configuración, Ver, Crear, Editar, Eliminar, "Mantener sesión iniciada", Cancelar, "Ingresar al sistema", Unidad/Unidades, Inventario FO. Engineering text is English.
- **Identifier note:** in code and routes the technical identifier for Unidad remains `equipo`/`equipo_id`.

## 4. Fixed constraints inherited from the ratified Constitution

| Constraint | Source |
|---|---|
| Central control DB + one independent operational DB per tenant; `tenant_id`-only or schema-only separation is forbidden as a substitute | §3.4 |
| Client-supplied connection strings, database names or credentials never control routing | §3.4 |
| Same instance/server allowed; separate servers not mandatory | §3.4 |
| Default deny; UI hiding is never a control | §4.1, §9.2 |
| Admin of one tenant is not platform-wide admin | §4.3 |
| MFA at privilege boundary; account lifecycle audited; secrets never in repo or browser-persistent data | §4.4–§4.7 |
| Audit of authentication, MFA, denials, role/permission changes and tenant switches **where relevant** (no switching exists for operational accounts, C21) | §10.2 |
| The organization indicator exposes only the account's own tenant (consistent with §3.2; no cross-tenant selector for operational accounts) | §3.2, §11.3 |
| Existing records are never discarded to match a prototype; compatibility and migration are tested | §9.4, §12.5 |
| Stock non-negative, atomic transfers, append-only ledger, idempotency stay intact within each tenant | §2, §5 |

### 4.1 Existing preparatory MFA configuration (current state; **not** evidence that MFA works)

Inspection of `backend/app/config.py`, `.env.example`, migration `0007_mfa.py` and `README.md:402,419` shows: settings `P2_MFA_ENCRYPTION_KEY`, `P2_MFA_ELEVATION_TTL_SECONDS` (300), `P2_TOTP_MAX_ATTEMPTS` (5), `P2_TOTP_WINDOW_SECONDS` (600), `P2_TOTP_LOCKOUT_SECONDS` (900) are declared and re-exported but **no code consumes them**; `pyotp` and `cryptography` are declared dependencies but `pyotp` is not imported in `app/`; the legacy tables `user_mfa_seeds`, `mfa_elevations`, `mfa_attempts` exist in the schema without models or code. There are no MFA endpoints. The current configuration is **preparatory** and requires integration and tests. Only the 300 s and 5-attempt defaults coincide numerically with decision C6; the meaning of `P2_TOTP_WINDOW_SECONDS` (attempt-counting window versus clock tolerance) is **undefined** in the repository and is **not** asserted to conflict with the 30-second TOTP interval (the interval is a `pyotp` parameter, not one of these variables). Whether to reuse, rename or replace these variables is `[PLAN-P21]`. No setting, dependency or code is modified by this change.

## 5. Requirements

Each requirement uses EARS syntax (Constitution §1.4). Scenarios use WHEN/THEN as in existing canonical specs.

### 5.1 Domain TENANT — tenant boundary and ownership

### Requirement: REQ-TENANT-001 MERGED into REQ-TENANT-002 — Control database content
**Status: MERGED into REQ-TENANT-002 (owner-approved simplification, 2026-11-04).** The identifier is reserved and SHALL NOT be reused. Its normative content and its scenarios (AC-TENANT-001.1) now live in `REQ-TENANT-002`; scenario identifiers are unchanged.

### Requirement: REQ-TENANT-002 Control database and one independent operational database per tenant
The system SHALL keep organizations, identities, user accounts, tenant memberships, roles, permissions and tenant routing metadata in a single central PostgreSQL control database, and SHALL NOT store operational inventory, Unit, movement, consumption, activity, operational report data or the operational Unit-to-user assignments in it `[RESOLVED-C9]`. Further, the system SHALL store the operational data of each tenant (inventories, Units, transfers, consumption, activities, operational reports, tenant-scoped operational audit, and its own materials, categories, units of measure, operational references and Unit-to-user assignments `[RESOLVED-C9]`) in exactly one PostgreSQL database dedicated to that tenant, and SHALL NOT share operational tables between tenants nor use `tenant_id` columns or separate schemas inside a shared operational database as a substitute. One company constitutes one tenant; branches, Units and internal groupings of a company belong to the same tenant and are distinguished by permissions and assignments `[RESOLVED-C2]`. (Absorbs REQ-TENANT-001.)

#### Scenario: AC-TENANT-002.1 Distinct database identities
- **WHEN** two active tenants are provisioned in the integration environment
- **THEN** `pg_database` lists two distinct operational databases, each containing its own copy of the operational tables, and no operational table contains rows of both tenants

#### Scenario: AC-TENANT-002.2 No tenant discriminator as isolation
- **WHEN** the tenant database schema is inspected
- **THEN** isolation does not depend on a tenant discriminator column or on schema separation within a shared database

#### Scenario: AC-TENANT-002.3 Catalogs are per tenant
- **WHEN** tenants A and B each hold a material, a category and a unit of measure with identical names
- **THEN** each catalog entry exists only in its own tenant database and changing it in A leaves B unchanged

#### Scenario: AC-TENANT-001.1 Control schema has no operational tables
- **WHEN** the control database catalog is inspected after the S01 baseline is applied
- **THEN** it contains none of the operational tables listed in the approved data-ownership matrix as tenant-owned

### Requirement: REQ-TENANT-003 DEFERRED — Registry independent of physical placement
**Status: DEFERRED — not part of S01 (owner-approved simplification, 2026-11-04).** Relocating a tenant database to another instance is not needed for the current development environment; the registry already stores the database location, so no design closes the door. The identifier is reserved. Deferred text kept for the future change that revives it: «The system SHALL identify each tenant in the control database by a stable tenant identity independent of the physical location of its database, so that relocating a tenant database requires only an authorized registry update. [former scenario AC-TENANT-003.1 deferred]»

### Requirement: REQ-TENANT-004 No cross-tenant operational operations
IF an operation would read or write operational data of more than one tenant (including stock transfer, cross-database join or distributed transaction), THEN the system SHALL reject it with a deterministic authorization or validation error and SHALL leave all tenant databases unchanged.

#### Scenario: AC-TENANT-004.1 Cross-tenant transfer rejected
- **WHEN** an authenticated principal of tenant A requests a movement whose destination is a Unit or section of tenant B
- **THEN** the request is rejected and the data of A and B is unchanged

### Requirement: REQ-TENANT-005 Tenant-aware uniqueness
The system SHALL evaluate uniqueness of folios, material codes, section names, Unit names and similar operational identifiers within the owning tenant database, and SHALL enforce uniqueness of login identifiers (username or corporate e-mail) globally in the central control database `[RESOLVED-C22]`, so that identical operational identifiers in two tenants never produce an ambiguous lookup or record leakage and a login identifier always resolves to exactly one account.

#### Scenario: AC-TENANT-005.1 Overlapping identifiers
- **WHEN** tenants A and B each hold a material code, a Unit name and a folio with identical values but different data
- **THEN** every lookup by a principal of A returns only A's record and every lookup by a principal of B returns only B's record

#### Scenario: AC-TENANT-005.2 Global login identifier uniqueness
- **WHEN** an account is created whose login identifier already exists in the control database, in the same or in another organization
- **THEN** the creation is rejected and no account is created or modified

### Requirement: REQ-TENANT-006 Legacy database becomes Tenant #1 in place
WHEN the legacy database `p2` is adopted under this change, the system SHALL register it in the control database as the operational database of Tenant #1, the organization **DMS-Telecom** `[RESOLVED-C2]` (technical tenant name and registry key: `[PLAN-P22]`), without copying, truncating, renaming or rewriting its operational rows, subject to the migration safeguards of REQ-MIGR-006 and REQ-MIGR-009.

#### Scenario: AC-TENANT-006.1 In-place registration preserves data
- **WHEN** Tenant #1 is registered
- **THEN** row counts, checksums, stock balances, movement, audit and folio history of `p2` equal the recorded pre-change baseline and the database keeps its name `p2`

### Requirement: REQ-TENANT-007 Ambiguous ownership halts
IF a legacy record cannot be attributed to a tenant with evidence, THEN the system SHALL stop the affected migration step, SHALL NOT assign the record implicitly, and SHALL report the record for an owner decision.

#### Scenario: AC-TENANT-007.1 Unmappable record
- **WHEN** reconciliation finds a record with no evidenced tenant attribution
- **THEN** the step halts with a report listing the record and no row is modified or deleted

### Requirement: REQ-TENANT-008 One organization per operational account
The system SHALL bind each operational user account to exactly one organization and SHALL keep Administrador de Plataforma identities separate from operational accounts `[RESOLVED-C4]`; IF an operation would add a second organization membership to an operational account, THEN the system SHALL reject it and leave memberships unchanged.

#### Scenario: AC-TENANT-008.1 Second membership rejected
- **WHEN** an authorized administrator attempts to grant an existing operational account a membership in another organization
- **THEN** the operation is rejected, audited, and the account's single membership is unchanged

### 5.2 Domain AUTHN — authentication, sessions, MFA

### Requirement: REQ-AUTHN-001 Server-side credential verification
WHEN a user submits credentials, the system SHALL verify them against the control database on the server, SHALL resolve the account's single authorized organization from its membership `[RESOLVED-C22]`, and SHALL NOT open any tenant operational database connection before verification and tenant authorization succeed. The login request SHALL NOT carry an organization selection.

#### Scenario: AC-AUTHN-001.1 Valid login
- **WHEN** a valid active operational account submits correct credentials
- **THEN** a server-authoritative session is issued and the backend resolves the account's organization without any client-supplied organization

#### Scenario: AC-AUTHN-001.2 No tenant access before success
- **WHEN** credentials are invalid
- **THEN** no tenant database connection is opened for that request

### Requirement: REQ-AUTHN-002 Credential storage
The system SHALL store passwords only as Argon2id hashes `[RESOLVED-C5]` (parameters: `[PLAN-P04]`), SHALL operate local username-and-password authentication that requires no external service, and SHALL NOT store, log, return or transmit passwords in clear text.

#### Scenario: AC-AUTHN-002.1 No clear text
- **WHEN** the control database, application logs and API responses of a login flow are inspected
- **THEN** no clear-text password or reversible equivalent is present and stored hashes identify the Argon2id scheme

### Requirement: REQ-AUTHN-003 Failed login handling and abuse protection
IF credentials are invalid, the account is inactive or locked, or repeated failed login or TOTP attempts or an excessive request rate are detected for an account, source or challenge, THEN the system SHALL return a generic failure that does not disclose which condition applied or whether the account exists, SHALL record an audit event, and SHALL throttle or lock further attempts per `[PLAN-P03]` `[RESOLVED-C5]` `[RESOLVED-C6]`. (Absorbs REQ-AUTHN-013.)

#### Scenario: AC-AUTHN-003.1 Indistinguishable failures
- **WHEN** a login is attempted with an unknown user, a wrong password, and a deactivated account
- **THEN** the three responses are indistinguishable to the client and three audit events exist

#### Scenario: AC-AUTHN-013.1 Throttling engages
- **WHEN** failed attempts exceed the approved threshold
- **THEN** further attempts are throttled or locked, an audit event exists, and the response does not disclose account existence

### Requirement: REQ-AUTHN-004 Server-authoritative session and persistent-session preference
The system SHALL issue, expire, renew and revoke opaque sessions exclusively on the server `[RESOLVED-C5]`; a normal session SHALL expire after 30 minutes of inactivity or 8 hours of absolute duration, whichever occurs first; WHERE the user selects «Mantener sesión iniciada», the session SHALL be persistent and expire after 12 hours of inactivity or 7 days of absolute duration, whichever occurs first, SHALL remain revocable at any moment, and the preference SHALL NOT disable any security control; the session credential SHALL travel only in a `HttpOnly` cookie, marked `Secure` over HTTPS, with the `SameSite` attribute and development/LAN policy defined in `[PLAN-P01]`; sessions SHALL be protected against fixation and unauthorized replay; the system SHALL NOT keep the session credential or any security state in browser `localStorage` or `sessionStorage`; expiry SHALL be verified on the server on every request. (Absorbs REQ-AUTHN-005; scenario `AC-AUTHN-004.2` retired as redundant with `AC-AUTHN-004.3`, identifier reserved.)

#### Scenario: AC-AUTHN-004.1 Session identifier rotation
- **WHEN** a principal authenticates
- **THEN** any pre-authentication session identifier is discarded and a new one is issued

#### Scenario: AC-AUTHN-004.3 Normal session lifetimes
- **WHEN** a normal session is idle for more than 30 minutes, or reaches 8 hours since issuance despite activity
- **THEN** the next request is rejected by the server and re-authentication is required

#### Scenario: AC-AUTHN-004.4 Cookie attributes
- **WHEN** a session cookie is issued over HTTPS
- **THEN** it carries `HttpOnly` and `Secure` and the approved `SameSite` value, and it is absent from any script-readable storage

#### Scenario: AC-AUTHN-005.1 Bounded persistence
- **WHEN** a persistent session reaches 7 days since issuance
- **THEN** it is rejected and re-authentication is required

#### Scenario: AC-AUTHN-005.2 Persistent inactivity
- **WHEN** a persistent session is idle for more than 12 hours
- **THEN** it is rejected on the next request

### Requirement: REQ-AUTHN-005 MERGED into REQ-AUTHN-004 — Persistent session preference
**Status: MERGED into REQ-AUTHN-004 (owner-approved simplification, 2026-11-04).** The identifier is reserved and SHALL NOT be reused. Its normative content and its scenarios (AC-AUTHN-005.1, AC-AUTHN-005.2) now live in `REQ-AUTHN-004`; scenario identifiers are unchanged.

### Requirement: REQ-AUTHN-006 Logout, deactivation and revocation
WHEN a user logs out, an account is deactivated, or its tenant membership is revoked, the system SHALL invalidate the affected sessions on the server immediately — every subsequent request of those sessions SHALL be rejected `[RESOLVED-C5]` — and SHALL NOT honor stale roles or permissions afterwards. (Absorbs REQ-AUTHN-007.)

#### Scenario: AC-AUTHN-006.1 Replay after logout
- **WHEN** the previous session credential is replayed after logout
- **THEN** the request is rejected

#### Scenario: AC-AUTHN-007.1 Deactivated account
- **WHEN** an administrator deactivates an account that holds an active session
- **THEN** the very next request of that session is rejected and the event is audited

### Requirement: REQ-AUTHN-007 MERGED into REQ-AUTHN-006 — Deactivation and revocation
**Status: MERGED into REQ-AUTHN-006 (owner-approved simplification, 2026-11-04).** The identifier is reserved and SHALL NOT be reused. Its normative content and its scenarios (AC-AUTHN-007.1) now live in `REQ-AUTHN-006`; scenario identifiers are unchanged.

### Requirement: REQ-AUTHN-008 Identity only from authentication
The system SHALL derive the acting identity solely from an authenticated session, and, before Season S01 can be accepted, SHALL have withdrawn `X-Actor` (and any client-supplied identity value) as a source of identity on every route, leaving no alternative path to impersonate an identity `[RESOLVED-C19]`; the transition steps that keep operation compatible until that point are `[PLAN-P19]`.

#### Scenario: AC-AUTHN-008.1 Header spoofing
- **WHEN** a request with a valid session also sends `X-Actor` naming another account
- **THEN** the effective actor is the session's principal and the header has no effect on authorization or audit attribution

#### Scenario: AC-AUTHN-008.2 Unauthenticated request
- **WHEN** a request to any protected route carries no valid session
- **THEN** it is rejected with a deterministic authentication error and no data

(Scenario `AC-AUTHN-008.3` retired as redundant with `AC-AUTHN-008.1`/`.2`; identifier reserved.)

### Requirement: REQ-AUTHN-009 MFA at privilege boundary
WHEN a principal requests an operation designated as privileged — at minimum user administration, permission changes, tenant provisioning, administrative access elevation and critical configuration `[RESOLVED-C6]`; the complete list follows the approved permission matrix `[RESOLVED-P09]` — the system SHALL require offline TOTP verification before executing it, SHALL grant an administrative elevation of five minutes after a successful verification, SHALL use the standard 30-second TOTP interval with a limited, justified clock tolerance `[PLAN-P05]`, SHALL reject reuse of an already accepted code, and SHALL stop a challenge after five failed attempts.

#### Scenario: AC-AUTHN-009.1 Step-up required
- **WHEN** a principal without a valid MFA elevation requests a permission change
- **THEN** the request is rejected, the denial is audited, and no permission changes

#### Scenario: AC-AUTHN-009.2 Valid elevation
- **WHEN** the principal has completed TOTP verification within the last five minutes
- **THEN** the privileged operation is authorized subject to REQ-RBAC checks, and after five minutes a new verification is required

#### Scenario: AC-AUTHN-009.3 Code reuse
- **WHEN** a TOTP code that was already accepted is submitted again
- **THEN** it is rejected and the attempt is audited

#### Scenario: AC-AUTHN-009.4 Five failed attempts
- **WHEN** five consecutive verification attempts of one challenge fail
- **THEN** the challenge is closed, no elevation is granted, and further attempts follow REQ-AUTHN-013

### Requirement: REQ-AUTHN-010 Secret management and confidentiality
The system SHALL obtain database credentials, signing keys and the MFA encryption key from the runtime secret mechanism approved in `[PLAN-P14]`, SHALL NOT commit them to the repository, SHALL refuse to start in a production configuration when the MFA encryption key is absent instead of generating an ephemeral per-process key, and SHALL NOT expose connection strings, database credentials or registry secrets in API responses, HTML, logs, error bodies, telemetry or commits. (Absorbs REQ-ROUTE-006.)

#### Scenario: AC-AUTHN-010.1 Missing production key
- **WHEN** the service starts in production mode without the MFA encryption key
- **THEN** startup fails with a non-secret diagnostic

#### Scenario: AC-ROUTE-006.1 Error bodies clean
- **WHEN** a tenant database connection fails
- **THEN** the response and logs contain no host credentials, password or full connection string

### Requirement: REQ-AUTHN-011 Demo isolation and first administrator
WHERE a demo or training environment is enabled, the system SHALL confine demo profiles and demo credentials to that isolated development/test environment, and the production build SHALL contain no demo account, default credential or default password; the first Administrador de Plataforma SHALL be created only through the protected local CLI bootstrap `[RESOLVED-C15]`, which sets secure credentials, enrolls TOTP, refuses to run again without authorization, and records an audit event (recovery and restrictions: `[PLAN-P17]`).

#### Scenario: AC-AUTHN-011.1 Production has no demo identities
- **WHEN** a production build and its control database baseline are inspected
- **THEN** no demo account, `Demo123!` or default credential exists

#### Scenario: AC-AUTHN-011.2 Bootstrap cannot be repeated
- **WHEN** the bootstrap CLI is run a second time without the approved authorization
- **THEN** it refuses, creates no identity, and the attempt is recorded

### Requirement: REQ-AUTHN-012 CSRF protection
The system SHALL protect every state-changing request authenticated by a session cookie against cross-site request forgery with the scheme defined in `[PLAN-P02]` `[RESOLVED-C5]`, and SHALL reject such a request that lacks a valid proof.

#### Scenario: AC-AUTHN-012.1 Forged cross-site request
- **WHEN** a state-changing request with a valid session cookie but without a valid CSRF proof is submitted
- **THEN** it is rejected and no state changes

### Requirement: REQ-AUTHN-013 MERGED into REQ-AUTHN-003 — Abuse protection for authentication
**Status: MERGED into REQ-AUTHN-003 (owner-approved simplification, 2026-11-04).** The identifier is reserved and SHALL NOT be reused. Its normative content and its scenarios (AC-AUTHN-013.1) now live in `REQ-AUTHN-003`; scenario identifiers are unchanged.

### Requirement: REQ-AUTHN-014 TOTP secret protection and exceptional administrative recovery
The system SHALL store each TOTP secret only in encrypted form under a key obtained per REQ-AUTHN-010 and SHALL NOT return it after enrollment `[RESOLVED-C6]`. The system SHALL provide one exceptional recovery procedure for an enrolled administrative account (Administrador de Organización or Administrador de Plataforma) that lost its password or TOTP, available only through the protected local CLI operated by the infrastructure operator — a privileged infrastructure identity `[RESOLVED-Q6]`. The procedure SHALL require the local authorization defined in `[PLAN-P17]`, SHALL revoke all sessions of the account and invalidate its current password and TOTP enrollment, SHALL require a new password and a new TOTP enrollment set through the CLI before any privileged use, SHALL record an audit event identifying the operator and the target account without recording any secret, and SHALL NOT depend on e-mail, any external service or any single administrator account. The procedure SHALL NOT be initiable, redeemable or observable through any web interface or by the Administrador de Plataforma role, and SHALL NOT give that role a session as, or operational access to, the recovered account. (Absorbs REQ-AUTHN-015, simplified by decision Q6/D-026.)

#### Scenario: AC-AUTHN-014.1 Secret never exposed
- **WHEN** the control database, API responses and logs are inspected after enrollment
- **THEN** no plaintext TOTP secret is present and no endpoint returns it after enrollment

#### Scenario: AC-AUTHN-014.2 CLI recovery revokes and re-enrolls
- **WHEN** the infrastructure operator recovers an administrative account through the local CLI
- **THEN** all sessions of the account are revoked, its previous password and TOTP enrollment are invalid, a new password and TOTP enrollment are required before any privileged action, and the audit record names the operator and target and contains no secret

#### Scenario: AC-AUTHN-014.3 No web or platform path
- **WHEN** a recovery is attempted through the web API or the Platform Administration panel, or an Administrador de Plataforma tries to initiate it or to obtain a session as the recovered account
- **THEN** it is rejected and audited, no session as that account exists, and no operational connection is opened

### Requirement: REQ-AUTHN-015 MERGED into REQ-AUTHN-014 — Administrative recovery of an Administrador de Organización
**Status: MERGED into REQ-AUTHN-014 (owner-approved simplification, 2026-11-04).** The identifier is reserved and SHALL NOT be reused. Its normative content and its scenarios (replaced by AC-AUTHN-014.2 and AC-AUTHN-014.3; AC-AUTHN-015.1..5 are retired, not reused) now live in `REQ-AUTHN-014`; scenario identifiers are unchanged. The earlier PA-initiated, panel-redeemable single-use authorization was withdrawn by the owner on 2026-11-04 in favor of the local CLI.

### 5.3 Domain RBAC — roles, permissions, resource scope, administration

### Requirement: REQ-RBAC-001 Distinct business roles
The system SHALL support the distinct roles Administrador de Plataforma, Administrador de Organización (UI label «Administrador»), Supervisor Zonal and Técnico Cuadrilla `[RESOLVED-C7]`, each with the permission set defined in the approved matrix `[RESOLVED-P09]` and configurable only within the constitutional limits; a role's behavior SHALL NOT be inferred from its UI label or navigation visibility.

#### Scenario: AC-RBAC-001.1 Role effect is server-side
- **WHEN** a Técnico issues, by direct API call, an action that only Administrador de Organización may perform
- **THEN** the call is denied regardless of what the UI displays

### Requirement: REQ-RBAC-002 Module actions and domain actions
The system SHALL authorize each request against the principal's role, the tenant, the module action (Ver, Crear, Editar, Eliminar) and any domain-specific action (the set and the initial matrix are defined in `[RESOLVED-P09]` — Annex A-v4, approved by the owner on 2026-11-04 —, including stock adjustment, `valor_unitario` edit, movement cancellation, export, confirmation and permission modification).

#### Scenario: AC-RBAC-002.1 Action matrix enforced
- **WHEN** each role calls each protected operation in the approved matrix
- **THEN** allowed combinations succeed and every other combination is denied with the deterministic authorization error

### Requirement: REQ-RBAC-003 «Eliminar» never removes immutable records
The system SHALL NOT interpret the «Eliminar» permission as authorization to physically delete or mutate ledger, movement, acta, folio or audit records.

#### Scenario: AC-RBAC-003.1 Ledger remains append-only
- **WHEN** a principal holding «Eliminar» on a module attempts to delete or update an audit-ledger row through any route
- **THEN** the attempt is rejected and the ledger triggers remain enforced

### Requirement: REQ-RBAC-004 Resource scope
The system SHALL enforce resource scope on read, write, search and export operations: the tenant always; and, for Supervisor Zonal and Técnico Cuadrilla, the Units explicitly assigned to the account `[RESOLVED-C7]`. A Zone entity is not required in S01, and no permission configuration SHALL widen a Supervisor Zonal's or Técnico's access beyond their assigned Units and authorized resources. For transfers and returns (`TEAMS`/`DEVOL`) the backend SHALL authorize the operation type, origin, destination and scope `[RESOLVED-Q2]`: the General/FO side belongs to the account's own tenant and the Unit side to an assigned Unit; a Supervisor Zonal may execute them only when granted the permission, a Técnico Cuadrilla never in S01; the permission authorizes only the transactional operation and grants no direct write on General/FO; every stock mutation continues through the PostgreSQL transactional functions and keeps the stock invariants. The legacy section-scope concept (`actor_almacen_scopes`) is not carried into the S01 role model.

#### Scenario: AC-RBAC-004.1 Unit scope
- **WHEN** a Técnico assigned to Unit U1 requests Unit U2's inventory, referencia, activities or reports
- **THEN** access is denied (including list, detail and export routes)

#### Scenario: AC-RBAC-004.2 Configuration cannot widen scope
- **WHEN** the permission matrix grants a Supervisor Zonal an action and the Supervisor calls it on a Unit not assigned to them
- **THEN** the call is denied

#### Scenario: AC-RBAC-004.3 Transfers by scope
- **WHEN** a Supervisor Zonal granted the transfer permission executes TEAMS and DEVOL against assigned and unassigned Units, and a Técnico attempts the same
- **THEN** the Supervisor succeeds only with the Unit end on an assigned Unit and the other end in General/FO of its own tenant, every other case including every Técnico case is denied, no stock becomes negative, and no direct General/FO write is possible

### Requirement: REQ-RBAC-005 Organization administrator is not platform administrator
The system SHALL NOT grant an Administrador de Organización any access to another tenant or any platform capability, and SHALL keep organization management, provisioning and central audit exclusively in the separate Administrador de Plataforma identity class `[RESOLVED-C4]`.

#### Scenario: AC-RBAC-005.1 No lateral admin power
- **WHEN** the Administrador de Organización of tenant A calls an administrative operation targeting tenant B or a platform capability
- **THEN** the call is denied and B is unchanged

### Requirement: REQ-RBAC-006 Default deny on all routes
The system SHALL apply server-side authentication and authorization by default to every API endpoint, report download, internal service boundary and background job, including routes that today accept any well-formed `X-Actor` (`GET /equipos`, `GET /movimientos`, `GET /fibra`, `/catalogo*`, `/inventario/secciones*`), and SHALL expose publicly only the minimal endpoints listed in `[PLAN-P10]` (initial authentication and technical checks that disclose no sensitive information) `[RESOLVED-C8]`; visibility of Inventario General and Inventario FO SHALL be governed by the «Ver» permission, and the roles that hold it follow the approved matrix `[RESOLVED-P09]`.

#### Scenario: AC-RBAC-006.1 Route inventory
- **WHEN** a generated list of all registered routes is checked against the authorization matrix and the public-endpoint list
- **THEN** every route has an explicit rule and an unauthenticated call to each non-public route returns the authentication error

#### Scenario: AC-RBAC-006.2 «Ver» governs General and FO
- **WHEN** an account without «Ver» on Inventario General or Inventario FO requests it
- **THEN** access is denied, and an account with «Ver» within its tenant receives only its own tenant's data

### Requirement: REQ-RBAC-007 Users administration
WHEN an authorized principal creates, edits, activates, deactivates a user, or assigns roles and Units, the system SHALL keep accounts, roles and memberships in the control database and the operational Unit-to-user assignments in the tenant database, linked by stable identifiers validated by the backend without cross-database foreign keys `[RESOLVED-C9]` (identifier scheme: `[PLAN-P11]`), SHALL require MFA per REQ-AUTHN-009, and SHALL record an immutable audit event with actor, tenant, affected account, timestamp, result and correlation identifier.

#### Scenario: AC-RBAC-007.1 Audited user lifecycle
- **WHEN** an administrator creates, edits, deactivates and reactivates an account and assigns a role and a Unit
- **THEN** each action produces one immutable audit event, the control-database state matches, and the Unit assignment exists only in the tenant database

### Requirement: REQ-RBAC-008 Permissions administration without self-escalation
WHEN an authorized principal inspects or edits the role/permission matrix, the system SHALL apply the change only within that principal's own authority, SHALL deny any change that would raise the principal's own privileges or grant a privilege the principal does not hold or that exceeds the constitutional limits `[RESOLVED-C7]`, and SHALL audit every change.

#### Scenario: AC-RBAC-008.1 Self-escalation denied
- **WHEN** a principal attempts to grant itself a permission it lacks
- **THEN** the change is denied and audited

### Requirement: REQ-RBAC-009 Authorization audit coverage
The system SHALL record in the central control database, as immutable audit evidence, authentication successes and failures, MFA and elevation events, sessions, identity administration, role/permission/membership changes, provisioning, denied sensitive actions and organizational-context changes where they occur, each with actor, tenant where applicable, affected resources, timestamp, result and correlation context; the operational events (inventories, transfers, consumption, adjustments, activities) SHALL be recorded in each tenant's own database `[RESOLVED-C20]`. The Administrador de Plataforma SHALL be able to query the central audit; the Administrador de Organización SHALL be able to query only the events of its own organization through filtered, authorized queries; no event of another tenant and no administrative secret SHALL be exposed; the ledgers SHALL be protected against unauthorized modification or deletion (mechanism: `[PLAN-P20]`). Provisioning, activation, suspension, failure, retry and registry changes and the technical results of the post-provisioning verification SHALL be audited the same way; the resolved tenant identity and a correlation identifier SHALL be attached to audit and structured telemetry events without exposing secrets or unnecessary personal data. Audit failures SHALL NOT silently drop the event. (Absorbs REQ-PROV-008 and REQ-ROUTE-008.)

#### Scenario: AC-RBAC-009.1 Denial recorded
- **WHEN** a sensitive action is denied
- **THEN** an immutable audit event with result and correlation identifier exists in the central ledger and is readable only by authorized principals

#### Scenario: AC-RBAC-009.2 Organization audit is filtered
- **WHEN** an Administrador de Organización of tenant A queries the audit
- **THEN** it receives only A's events and none of B's or of platform administration

#### Scenario: AC-RBAC-009.3 Platform audit access
- **WHEN** an Administrador de Plataforma queries the central security audit with a valid MFA elevation
- **THEN** the central events are returned without any tenant operational data

#### Scenario: AC-PROV-008.1 Trail exists
- **WHEN** a tenant is provisioned, suspended and reactivated
- **THEN** an audit event exists for each transition

#### Scenario: AC-ROUTE-008.1 Correlated events
- **WHEN** a request mutates tenant data
- **THEN** its audit and log events carry tenant identity and the same correlation identifier

### Requirement: REQ-RBAC-010 Preservation of existing access rules
The system SHALL map the existing access semantics (administrators, section scopes, Unit membership) to the new roles and assignments without silently widening or narrowing any principal's effective access, and SHALL document every intended difference as an approved decision `[RESOLVED-P09]`, `[PLAN-P10]`, `[PLAN-P12]`.

#### Scenario: AC-RBAC-010.1 Access parity report
- **WHEN** the migration maps legacy `administradores`, `actor_almacen_scopes` and `equipos_integrantes` rows
- **THEN** a before/after effective-access report exists and every difference is listed with its approving decision

### Requirement: REQ-RBAC-011 Existing routes preserved
The system SHALL apply authentication, tenant and Unit authorization to every existing read, write, search, export and administrative route while preserving existing payload contracts, error semantics and PostgreSQL stock functions, except for changes recorded in approved decisions (including `[RESOLVED-C8]`, `[RESOLVED-C19]`).

#### Scenario: AC-RBAC-011.1 Contract diff
- **WHEN** the frozen OpenAPI contract is diffed against the pre-S01 snapshot
- **THEN** every difference is an addition required by this change or a listed approved exception

### Requirement: REQ-RBAC-012 Platform administrator has no operational-data access
The system SHALL NOT grant an Administrador de Plataforma access to a tenant's inventory or other operational data by virtue of that role, and SHALL limit the role to organization administration, provisioning and maintenance, and the authorized central security audit `[RESOLVED-C4]` `[RESOLVED-C7]`.

#### Scenario: AC-RBAC-012.1 No automatic operational access
- **WHEN** an Administrador de Plataforma calls any inventory, Unit, movement, consumption, activity or operational-report route
- **THEN** the call is denied and no tenant operational database connection is opened for it

### 5.4 Domain ROUTE — tenant resolution and connections

### Requirement: REQ-ROUTE-001 Server-side tenant resolution
WHEN a request is authenticated, the system SHALL resolve the tenant database exclusively from the single organization membership of the principal held in the control database, and SHALL NOT accept a database name, URL, schema, credential or tenant identifier supplied by the client as a routing instruction.

#### Scenario: AC-ROUTE-001.1 Forged selectors ignored or denied
- **WHEN** a principal of A forges a tenant header, path segment, query parameter, database name or connection string naming B
- **THEN** the request is denied (or the value ignored) and no connection to B's database is opened

### Requirement: REQ-ROUTE-002 Deny-by-default registry and fail-closed routing
The system SHALL route only to tenant databases that are registered in the control database in an ACTIVE state, and SHALL deny routing to any tenant that is unregistered, not ACTIVE (including PENDING_ADMIN_ACTIVATION and PROVISIONING), suspended, failed or incompletely provisioned. IF the control database is unavailable, the tenant mapping is missing or ambiguous, the tenant database is unreachable, or authorization has expired, THEN the system SHALL deny the request with a safe authorization or service-unavailable response and SHALL NOT fall back to a default tenant or to any other database. (Absorbs REQ-ROUTE-004.)

#### Scenario: AC-ROUTE-002.1 Non-active tenant
- **WHEN** a member of a tenant whose state is PROVISIONING, PENDING_ADMIN_ACTIVATION, FAILED or SUSPENDED issues a request
- **THEN** the request is denied with a safe error and no operational connection is made

#### Scenario: AC-ROUTE-004.1 Control outage
- **WHEN** the control database is made unreachable
- **THEN** operational requests are denied or return service-unavailable and no operational query runs against any database

#### Scenario: AC-ROUTE-004.2 Missing mapping
- **WHEN** a valid membership references a tenant with no registry entry
- **THEN** the request is denied and no default database is used

### Requirement: REQ-ROUTE-003 Request-scoped session isolation, pools and credential rotation
The system SHALL bind each operational connection and ORM session to exactly one tenant and one request/unit of work, and SHALL NOT reuse a connection, session, cache entry or tenant context of one tenant for another request or tenant, including under pooling and concurrency. The system SHALL maintain a separate connection pool per tenant database with a per-tenant limit and a global limit and release idle connections `[RESOLVED-C11]` (numeric limits: `[PLAN-P13]`), SHALL support credential rotation without leaking tenant context, and SHALL release or refresh cached engines and pools when a tenant's registry entry, credential or state changes. (Absorbs REQ-ROUTE-007 and REQ-ROUTE-010.)

#### Scenario: AC-ROUTE-003.1 Concurrent A/B requests
- **WHEN** many concurrent requests for tenants A and B run through shared worker processes
- **THEN** every response contains only the issuing tenant's data

#### Scenario: AC-ROUTE-003.2 Sequential pooled reuse
- **WHEN** a pooled connection served A and the next request is for B
- **THEN** B's request observes only B's database state and no session state of A

#### Scenario: AC-ROUTE-007.1 State change invalidates routing
- **WHEN** a tenant becomes SUSPENDED while pooled connections exist
- **THEN** new requests are denied and its pooled connections are released within the bound defined in `[PLAN-P13]`

#### Scenario: AC-ROUTE-010.1 Limits hold under load
- **WHEN** concurrent load for tenants A and B exceeds the per-tenant and global limits in a test
- **THEN** no pool exceeds its limit, requests of one tenant never use the other's pool, and excess requests wait or fail safely

### Requirement: REQ-ROUTE-004 MERGED into REQ-ROUTE-002 — Fail closed
**Status: MERGED into REQ-ROUTE-002 (owner-approved simplification, 2026-11-04).** The identifier is reserved and SHALL NOT be reused. Its normative content and its scenarios (AC-ROUTE-004.1, AC-ROUTE-004.2) now live in `REQ-ROUTE-002`; scenario identifiers are unchanged.

### Requirement: REQ-ROUTE-005 RETIRED — Authenticated tenant switch
**Status: RETIRED (owner decision C21, 2026-11-04). The identifier is reserved and SHALL NOT be reused (Constitution §1.5).** The original text ("WHEN a principal with several memberships switches organization …") presupposed several memberships per account. Under C4 and C21 every operational account belongs to exactly one organization and the header shows the organization as a read-only indicator (REQ-UI-002); no tenant switching exists for operational accounts, and the Administrador de Plataforma has no operational context to switch (REQ-RBAC-012). Retired scenarios (IDs reserved, not reused): `AC-ROUTE-005.1`, `AC-ROUTE-005.2`. Not-applicable behavior is guarded by AC-TENANT-008.1 and AC-ROUTE-001.1.

### Requirement: REQ-ROUTE-006 MERGED into REQ-AUTHN-010 — Secret confidentiality
**Status: MERGED into REQ-AUTHN-010 (owner-approved simplification, 2026-11-04).** The identifier is reserved and SHALL NOT be reused. Its normative content and its scenarios (AC-ROUTE-006.1) now live in `REQ-AUTHN-010`; scenario identifiers are unchanged.

### Requirement: REQ-ROUTE-007 MERGED into REQ-ROUTE-003 — Credential rotation and routing invalidation
**Status: MERGED into REQ-ROUTE-003 (owner-approved simplification, 2026-11-04).** The identifier is reserved and SHALL NOT be reused. Its normative content and its scenarios (AC-ROUTE-007.1) now live in `REQ-ROUTE-003`; scenario identifiers are unchanged.

### Requirement: REQ-ROUTE-008 MERGED into REQ-RBAC-009 — Tenant context in telemetry
**Status: MERGED into REQ-RBAC-009 (owner-approved simplification, 2026-11-04).** The identifier is reserved and SHALL NOT be reused. Its normative content and its scenarios (AC-ROUTE-008.1) now live in `REQ-RBAC-009`; scenario identifiers are unchanged.

### Requirement: REQ-ROUTE-009 All execution paths use the same resolution
The system SHALL resolve tenant context identically for API requests, report generation and download, exports and any background job, and SHALL NOT execute a job against a tenant database selected by unvalidated input.

#### Scenario: AC-ROUTE-009.1 Report link of another tenant
- **WHEN** a principal of A requests a report download or link that belongs to B
- **THEN** it is denied and B's data is not read

### Requirement: REQ-ROUTE-010 MERGED into REQ-ROUTE-003 — Independent pools and global connection limit
**Status: MERGED into REQ-ROUTE-003 (owner-approved simplification, 2026-11-04).** The identifier is reserved and SHALL NOT be reused. Its normative content and its scenarios (AC-ROUTE-010.1) now live in `REQ-ROUTE-003`; scenario identifiers are unchanged.

### 5.5 Domain PROV — tenant provisioning and lifecycle

### Requirement: REQ-PROV-001 Authorized provisioning only
WHEN an authenticated Administrador de Plataforma requests creation of a tenant, through the administrative CLI or the Platform Administration panel `[RESOLVED-C12]`, the system SHALL perform the provisioning workflow, SHALL deny the request to every other principal, and SHALL require MFA per REQ-AUTHN-009.

#### Scenario: AC-PROV-001.1 Unauthorized provisioning
- **WHEN** an Administrador de Organización or any other principal without the platform role requests a new tenant
- **THEN** the request is denied, audited, and no database or registry entry is created

### Requirement: REQ-PROV-002 MERGED into REQ-PROV-004 — Lifecycle states
**Status: MERGED into REQ-PROV-004 (owner-approved simplification, 2026-11-04).** The identifier is reserved and SHALL NOT be reused. Its normative content and its scenarios (AC-PROV-002.1) now live in `REQ-PROV-004`; scenario identifiers are unchanged.

### Requirement: REQ-PROV-003 MERGED into REQ-PROV-006 — Idempotent provisioning
**Status: MERGED into REQ-PROV-006 (owner-approved simplification, 2026-11-04).** The identifier is reserved and SHALL NOT be reused. Its normative content and its scenarios (AC-PROV-003.1) now live in `REQ-PROV-006`; scenario identifiers are unchanged.

### Requirement: REQ-PROV-004 Tenant lifecycle, technical verification and activation
The system SHALL track each tenant in the states PROVISIONING, PENDING_ADMIN_ACTIVATION, ACTIVE, FAILED and SUSPENDED and SHALL permit only the transitions defined in `[PLAN-P14]` `[RESOLVED-Q8]`. A tenant SHALL leave PROVISIONING for PENDING_ADMIN_ACTIVATION only after all of the following verifications succeed — the "provisioned" outcome of decision Q8 —: unique database created, least-privilege roles assigned, approved schema baseline revision applied and recorded, connectivity validated, and the post-provision check of REQ-PROV-012 passed `[RESOLVED-C12]`; successful automatic technical provisioning SHALL NOT by itself enable the tenant operationally, and the system SHALL mark the tenant ACTIVE only after the activation of its first Administrador de Organización of REQ-PROV-011 succeeds. WHILE a tenant is SUSPENDED, the system SHALL deny all operational access to it, SHALL preserve its data, and SHALL allow authorized lifecycle operations only. (Absorbs REQ-PROV-002 and REQ-PROV-007; the separate PROVISIONED and PENDING states were collapsed because PROVISIONED led immediately to PENDING_ADMIN_ACTIVATION.)

#### Scenario: AC-PROV-004.1 Interrupted provisioning
- **WHEN** provisioning is interrupted at each step in turn (fault injection)
- **THEN** the tenant never reaches PENDING_ADMIN_ACTIVATION or ACTIVE and is never routable until a successful completion

#### Scenario: AC-PROV-004.2 Provisioned is not enabled
- **WHEN** all technical verifications succeed
- **THEN** the tenant is PENDING_ADMIN_ACTIVATION, is not routable, and becomes ACTIVE only after the first Administrador de Organización has been activated

#### Scenario: AC-PROV-002.1 Invalid transition
- **WHEN** a transition not in the approved lifecycle is requested (for example FAILED to ACTIVE without a successful retry, or PENDING_ADMIN_ACTIVATION to ACTIVE without the CLI activation)
- **THEN** it is rejected and the state is unchanged

#### Scenario: AC-PROV-007.1 Suspension
- **WHEN** a tenant is suspended
- **THEN** its members receive denial on operational routes and its data is unchanged

### Requirement: REQ-PROV-005 Least-privilege database roles
The system SHALL give each tenant database its own runtime role that can connect only to that tenant's database and holds only the privileges approved in `[PLAN-P14]`; runtime roles SHALL NOT hold CREATEDB, CREATEROLE, SUPERUSER, ownership of schema-altering rights beyond the approved set, or rights to disable ledger-protection triggers.

#### Scenario: AC-PROV-005.1 Cross-database connect denied
- **WHEN** tenant A's runtime role attempts to connect to tenant B's database or to the control database
- **THEN** PostgreSQL denies the connection

#### Scenario: AC-PROV-005.2 Ledger protection holds for runtime role
- **WHEN** the runtime role attempts to alter or disable ledger-immutability triggers
- **THEN** PostgreSQL denies the statement

### Requirement: REQ-PROV-006 Idempotent provisioning and partial failure handling
The system SHALL make provisioning idempotent: re-running provisioning for the same tenant SHALL converge to the same end state without duplicating databases, roles, registry entries or migration records. IF provisioning fails after any side effect, THEN the system SHALL set the tenant to FAILED, record the failed step, retain any created database for diagnosis, block its operational use, and SHALL NOT automatically delete any partially created resource `[RESOLVED-C12]`; WHEN a retry is requested, the system SHALL permit a controlled, idempotent retry (`[PLAN-P14]`). (Absorbs REQ-PROV-003.)

#### Scenario: AC-PROV-006.1 No silent destruction
- **WHEN** schema baseline application fails
- **THEN** the tenant is FAILED, the database is retained and unusable operationally, and no data-destroying command was executed

#### Scenario: AC-PROV-006.2 Controlled retry converges
- **WHEN** a retry of a FAILED provisioning is requested and succeeds
- **THEN** exactly one database, one role set and one registry entry exist and the tenant reaches PENDING_ADMIN_ACTIVATION only after the verifications of REQ-PROV-004

#### Scenario: AC-PROV-003.1 Re-run safe
- **WHEN** provisioning is executed twice for the same tenant request
- **THEN** exactly one database, one role set and one registry entry exist

### Requirement: REQ-PROV-007 MERGED into REQ-PROV-004 — Suspended tenant
**Status: MERGED into REQ-PROV-004 (owner-approved simplification, 2026-11-04).** The identifier is reserved and SHALL NOT be reused. Its normative content and its scenarios (AC-PROV-007.1) now live in `REQ-PROV-004`; scenario identifiers are unchanged.

### Requirement: REQ-PROV-008 MERGED into REQ-RBAC-009 — Provisioning audit
**Status: MERGED into REQ-RBAC-009 (owner-approved simplification, 2026-11-04).** The identifier is reserved and SHALL NOT be reused. Its normative content and its scenarios (AC-PROV-008.1) now live in `REQ-RBAC-009`; scenario identifiers are unchanged.

### Requirement: REQ-PROV-009 Separate privilege planes
The system SHALL use provisioning/migration credentials distinct from runtime credentials, and the provisioning credentials SHALL NOT be available to request-serving code paths.

#### Scenario: AC-PROV-009.1 Runtime cannot provision
- **WHEN** the runtime credential attempts `CREATE DATABASE` or `CREATE ROLE`
- **THEN** PostgreSQL denies it

### Requirement: REQ-PROV-010 Single provisioning service
The system SHALL execute tenant provisioning through one shared provisioning service and contract used by both the administrative CLI and the Platform Administration panel, and SHALL NOT implement two independent engines with divergent rules `[RESOLVED-C12]`.

#### Scenario: AC-PROV-010.1 Equivalent outcomes
- **WHEN** the same provisioning request is submitted through the CLI and through the panel in separate test runs
- **THEN** both invoke the same service, apply the same validations and produce the same registry state and audit events

### Requirement: REQ-PROV-011 First organization administrator activation by local CLI
WHEN technical provisioning verifications succeed, the system SHALL place the tenant in PENDING_ADMIN_ACTIVATION and SHALL register exactly one first Administrador de Organización account in the control database in an inactive state, without any password, credential or TOTP secret `[RESOLVED-Q8]`, from the login identifier and display name carried by the provisioning request. The system SHALL allow that account to be activated exclusively through the protected local CLI, operated by the infrastructure operator, which sets its credentials per REQ-AUTHN-002, enrolls its TOTP per REQ-AUTHN-009 and records an audit event; the system SHALL NOT permit that activation through any web interface, including the Platform Administration panel, nor through any temporary credential issued from it; and the system SHALL NOT disclose any operational credential to the Administrador de Plataforma. The CLI interaction model is `[PLAN-P24]`.

#### Scenario: AC-PROV-011.1 Pending account has no credential
- **WHEN** a tenant enters PENDING_ADMIN_ACTIVATION and the first Administrador de Organización is registered
- **THEN** exactly one inactive OA account exists with no password, no TOTP secret and no credential or activation token stored or returned, and an audit event exists

#### Scenario: AC-PROV-011.2 Web activation refused
- **WHEN** activation of the pending OA is attempted through the web API, the login screen or the Platform Administration panel
- **THEN** it is rejected and audited, and no credential is created or returned

#### Scenario: AC-PROV-011.3 CLI activation
- **WHEN** the protected local CLI activates the pending OA with a password meeting the approved policy and a confirmed TOTP code
- **THEN** the account becomes active with an Argon2id password and an enrolled TOTP, the tenant becomes ACTIVE, an audit event is recorded, and no credential or TOTP secret was disclosed to the Administrador de Plataforma

#### Scenario: AC-PROV-011.4 No second first administrator
- **WHEN** provisioning or the CLI activation is re-run after the first OA exists or is active
- **THEN** no second first-OA is created, the activation refuses to overwrite credentials, and the attempt is audited

### Requirement: REQ-PROV-012 Post-provisioning verification limited to technical metadata
The system SHALL limit the post-provisioning verification performed by the central provisioning service to technical metadata — database existence, schema, migration revision, tenant state and the results of the verifications — and SHALL NOT read rows of inventories, consumption, transfers, activities, reports or any other operational table, nor grant the Administrador de Plataforma any transversal operational access `[RESOLVED-Q7]`; the verification credential and its privileges are `[PLAN-P14]`; the technical results of provisioning and verification SHALL be recorded as auditable events.

#### Scenario: AC-PROV-012.1 No operational rows read
- **WHEN** a tenant database containing operational rows is verified after provisioning
- **THEN** the verification credential is denied `SELECT` on every operational table by PostgreSQL, the verification still succeeds from metadata, and no operational row appears in its result, logs or audit

#### Scenario: AC-PROV-012.2 Results audited
- **WHEN** the post-provisioning verification finishes
- **THEN** its technical results (database, schema, revision, state, outcome per check) are recorded as audit events without operational data

### 5.6 Domain MIGR — migrations, cutover, backup and recovery

### Requirement: REQ-MIGR-001 MERGED into REQ-MIGR-003 — Independent per-database revision tracking
**Status: MERGED into REQ-MIGR-003 (owner-approved simplification, 2026-11-04).** The identifier is reserved and SHALL NOT be reused. Its normative content and its scenarios (AC-MIGR-001.1) now live in `REQ-MIGR-003`; scenario identifiers are unchanged.

### Requirement: REQ-MIGR-002 MERGED into REQ-MIGR-003 — Migration manifest and dry run
**Status: MERGED into REQ-MIGR-003 (owner-approved simplification, 2026-11-04).** The identifier is reserved and SHALL NOT be reused. Its normative content and its scenarios (AC-MIGR-002.1) now live in `REQ-MIGR-003`; scenario identifiers are unchanged.

### Requirement: REQ-MIGR-003 Per-database revisions, manifest, dry run and failure containment
The system SHALL track the schema revision of the control database and of each tenant database independently and observably, SHALL produce for each rollout a manifest of target databases with source and target revisions and the outcome per database, and SHALL support a dry run before applying. IF a migration fails for one tenant database, THEN the system SHALL record that database's outcome as failed, SHALL NOT record any tenant as migrated unless that tenant's own migration completed and was verified, SHALL NOT alter, revert or invalidate the recorded result of any tenant whose migration succeeded, SHALL NOT alter other tenants' data, and SHALL leave the failed database in a state from which it can be retried or restored. The result of each database SHALL be recorded independently and truthfully. (Absorbs REQ-MIGR-001 and REQ-MIGR-002.)

#### Scenario: AC-MIGR-003.1 A succeeds, B fails or is pending
- **WHEN** a migration succeeds and is verified for tenant A while tenant B fails or is intentionally left unmigrated
- **THEN** A is recorded at the new revision, B is recorded as failed or pending at its previous revision, each result is recorded independently, A's recorded success is not invalidated by B, and B's records are uncorrupted

#### Scenario: AC-MIGR-001.1 Revisions observable
- **WHEN** the manifest is queried
- **THEN** it lists every database with its applied revision, timestamp and result

#### Scenario: AC-MIGR-002.1 Dry run changes nothing
- **WHEN** a dry run is executed against tenant databases
- **THEN** no schema or data changes and the manifest records the planned steps

### Requirement: REQ-MIGR-004 Control database migration chain
The system SHALL maintain the control database schema through its own migration chain, independent of the tenant chain, applied before the tenant chains `[PLAN-P15]` `[RESOLVED-C13]`, and SHALL block (fail closed) any tenant whose schema revision differs from the revision the application expects until that tenant is migrated.

#### Scenario: AC-MIGR-004.1 Chains independent
- **WHEN** a control migration is applied
- **THEN** no tenant database revision changes

#### Scenario: AC-MIGR-004.2 Unexpected revision blocks the tenant only
- **WHEN** a tenant database is at a revision different from the expected one
- **THEN** its requests are denied with a safe error while other tenants are served

### Requirement: REQ-MIGR-005 DEFERRED — Behavior toward out-of-date tenants (compatibility window)
**Status: DEFERRED — not part of S01 (owner-approved simplification, 2026-11-04).** The N-1 compatibility window is not needed in development. S01 keeps a simple rule instead: a tenant whose revision differs from the one the application expects is blocked (fail closed) until migrated, which is covered by REQ-MIGR-004 and REQ-ROUTE-002. The identifier is reserved. Deferred text kept for the future change that revives it: «WHILE a tenant database is at a schema revision outside the compatibility window defined in `[PLAN-P15]` `[RESOLVED-C13]`, the system SHALL fail closed for that tenant and SHALL NOT serve requests that depend on the missing schema. [former scenario AC-MIGR-005.1 deferred]»

### Requirement: REQ-MIGR-006 Legacy cutover reconciliation
WHEN the legacy database is converted to Tenant #1 (REQ-TENANT-006), the system SHALL execute an owner-approved, tested reconciliation and cutover plan that verifies row counts, checksums, references, stock balances (non-negative), movements, audit and folio history against a recorded pre-change baseline, and that can be rolled back to the pre-change state.

#### Scenario: AC-MIGR-006.1 Baseline equality
- **WHEN** cutover completes on a restored copy and then on the real database
- **THEN** all recorded baseline measures are equal before and after, and the audit ledger row count only increases by the documented cutover events

#### Scenario: AC-MIGR-006.2 Rollback proven
- **WHEN** the rollback procedure is executed on the restored copy
- **THEN** the pre-change state is recovered with identical baseline measures

### Requirement: REQ-MIGR-007 Legacy identity mapping without ledger rewrite
The system SHALL link historical free-text actors (`administradores`, `actor_almacen_scopes`, `equipos_integrantes.usuario`, and ledger/idempotency actor columns) to central accounts only through a documented, verified correspondence `[RESOLVED-C10]` (form and verification criterion: `[PLAN-P12]`), SHALL NOT assign automatically any record whose identity cannot be verified, SHALL preserve traceability between historical identifiers and current identities, and SHALL NOT update or delete append-only ledger rows to do so.

#### Scenario: AC-MIGR-007.1 Ledger untouched
- **WHEN** identity mapping is applied
- **THEN** all `auditoria_eventos` rows and their `usuario` values are byte-identical to the baseline

#### Scenario: AC-MIGR-007.2 Unverifiable actor left unassigned
- **WHEN** a historical actor has no verifiable correspondence
- **THEN** it is listed in the mapping report as unassigned and no account is linked to it

### Requirement: REQ-MIGR-008 Backup, restore and recovery drill
The system SHALL provide documented and exercised backup and restore procedures, using PostgreSQL tooling such as `pg_dump` and `pg_restore` where applicable, kept separate for the control database, for each tenant database and for the data and configuration needed for recovery, with secrets handled through protected procedures that do not place them in operational backups `[RESOLVED-C14]`; in S01 this means documented manual per-database dump and restore procedures and at least one restore drill; frequency, retention, RPO, RTO and copy location are set when production exists (`[PLAN-P16]`); restoration SHALL be tested in isolated environments, and a backup never restored in a drill SHALL NOT be counted as a validated recovery; the system SHALL NOT assume cross-database atomicity for recovery.

#### Scenario: AC-MIGR-008.1 Single-tenant restore
- **WHEN** one tenant database is restored from backup in a drill
- **THEN** its data equals the backup point and no other tenant's data changes

#### Scenario: AC-MIGR-008.2 Control restore
- **WHEN** the control database is restored in a drill
- **THEN** identities, memberships and registry match the backup point and tenant databases are unchanged

#### Scenario: AC-MIGR-008.3 Secrets absent from operational backups
- **WHEN** an operational backup is inspected
- **THEN** it contains no credential, connection secret or TOTP key in clear text, and the drill ran in an isolated environment

### Requirement: REQ-MIGR-009 Non-destructive migration
The system SHALL NOT execute any destructive step (drop, truncate, ledger trigger disablement, implicit reassignment) as part of S01 migrations unless it is an owner-approved task with a recorded backup and rollback, and the single dispensation E-1 of migration 0028 SHALL NOT be reused.

#### Scenario: AC-MIGR-009.1 Static scan
- **WHEN** the S01 migration set is scanned
- **THEN** it contains no unapproved destructive statement

### Requirement: REQ-MIGR-010 Tenant baseline equals existing chain
The system SHALL use the existing 30-revision operational migration chain (`0001`–`0030`) as the tenant schema baseline, preserving its downgrade semantics, and any tenant-baseline change SHALL be a new approved revision.

#### Scenario: AC-MIGR-010.1 Fresh tenant equals legacy schema
- **WHEN** a fresh tenant database is provisioned and the schema of `p2` at head is dumped
- **THEN** the operational schemas are equivalent apart from approved S01 revisions

### 5.7 Domain ISO — verified isolation and regression

### Requirement: REQ-ISO-001 Real two-database integration environment
The system SHALL be verified in an integration environment containing one control database and at least two distinct operational PostgreSQL databases that MAY share an instance but have separate database identities and separate operational tables.

#### Scenario: AC-ISO-001.1 Catalog proof
- **WHEN** the test environment is inspected through `pg_database` and per-database catalogs
- **THEN** it shows one control database and at least two operational databases, not merely schemas or discriminator values

### Requirement: REQ-ISO-002 Cross-tenant isolation test suite
The system SHALL pass automated tests using tenants A and B with overlapping SKU, Unit and folio identifiers but different data, proving that A reads and modifies only A and B only B, and that A's requests using B's identifiers, routes, report links and payloads are denied and leave B unchanged. The same suite SHALL prove that forged tenant selectors, unauthorized membership, direct API access, deactivated identity and forged Unit scope cannot change the operational database selection; that no tenant context, ORM session or pooled connection leaks between requests under concurrency and sequential reuse; and that a missing or disabled mapping, a control-plane outage, a tenant database outage and an expired authorization fail closed with no default-tenant fallback. (Absorbs REQ-ISO-003, REQ-ISO-004 and REQ-ISO-005.)

#### Scenario: AC-ISO-002.1 Read and write isolation
- **WHEN** A reads, creates, updates and exports using B's identifiers
- **THEN** every attempt is denied or returns only A's records and B's database checksum is unchanged

#### Scenario: AC-ISO-003.1 Forgery matrix
- **WHEN** each forgery vector is attempted by a principal of A
- **THEN** none connects to or reads B, and all attempts are audited where required by REQ-RBAC-009

#### Scenario: AC-ISO-004.1 Stress
- **WHEN** a randomized interleaving of A and B requests runs for the approved duration/volume
- **THEN** zero cross-tenant rows are observed

#### Scenario: AC-ISO-005.1 Outage matrix
- **WHEN** each failure is injected
- **THEN** requests are denied or return service-unavailable and no query reaches an unintended database

### Requirement: REQ-ISO-003 MERGED into REQ-ISO-002 — Isolation sub-suite
**Status: MERGED into REQ-ISO-002 (owner-approved simplification, 2026-11-04).** The identifier is reserved and SHALL NOT be reused. Its normative content and its scenarios (AC-ISO-003.1) now live in `REQ-ISO-002`; scenario identifiers are unchanged.

### Requirement: REQ-ISO-004 MERGED into REQ-ISO-002 — Isolation sub-suite
**Status: MERGED into REQ-ISO-002 (owner-approved simplification, 2026-11-04).** The identifier is reserved and SHALL NOT be reused. Its normative content and its scenarios (AC-ISO-004.1) now live in `REQ-ISO-002`; scenario identifiers are unchanged.

### Requirement: REQ-ISO-005 MERGED into REQ-ISO-002 — Isolation sub-suite
**Status: MERGED into REQ-ISO-002 (owner-approved simplification, 2026-11-04).** The identifier is reserved and SHALL NOT be reused. Its normative content and its scenarios (AC-ISO-005.1) now live in `REQ-ISO-002`; scenario identifiers are unchanged.

### Requirement: REQ-ISO-006 Intra-tenant regression preserved
The system SHALL keep all existing intra-tenant behavior intact: non-negative stock, atomic transfers/returns/consumption, idempotency (keys scoped per actor within the tenant), append-only ledger, official reports and audit; the existing backend, SQL and frontend suites SHALL pass against a tenant database, and no cross-tenant operation or distributed transaction SHALL be introduced.

#### Scenario: AC-ISO-006.1 Existing suites green
- **WHEN** the existing `pytest tests/`, `pytest sql_tests/`, `mypy app/ tests/` and `vitest run` suites are executed against the S01 end state with only owner-approved test updates
- **THEN** all applicable tests pass and the diff of the test suite is limited to approved changes (for example the rewritten public-read expectation of `tests/test_seguridad.py:51` if C8 so decides)

### Requirement: REQ-ISO-007 Permission-level isolation tests
The system SHALL pass automated tests for Administrador de Plataforma, Administrador de Organización, Supervisor Zonal and Técnico Cuadrilla enforcement at module, action, assigned-Unit and tenant level, including denied Users/Permisos edits, denied privileged operations without a TOTP elevation, and the absence of operational-data access for the platform role.

#### Scenario: AC-ISO-007.1 Matrix-driven test
- **WHEN** a matrix-driven test enumerates role × operation × scope
- **THEN** actual outcomes equal the approved matrix for every cell

### Requirement: REQ-ISO-008 Evidence package
The system SHALL produce an evidence package recording exact commands, outputs, failed or not-run cases, affected databases, migration revisions, restore procedure and a requirement-to-test table covering every `REQ-*` of this change.

#### Scenario: AC-ISO-008.1 Traceability complete
- **WHEN** the evidence package is reviewed
- **THEN** every REQ has at least one passing automated test or an approved alternative verification, and nothing is reported as passed that was not executed

### 5.8 Domain UI — frontend (after API contract freeze only)

### Requirement: REQ-UI-001 Institutional login screen
WHEN an unauthenticated user opens the application, the system SHALL present a login screen with the functional groups of the observation that remain applicable — institutional header, optional demo-profile selection (only where REQ-AUTHN-011 permits), permission summary, credentials (user/e-mail and password with show/hide), the «Mantener sesión iniciada» preference, and the actions «Cancelar» and «Ingresar al sistema» — SHALL NOT present an organization selector because the backend resolves the account's organization `[RESOLVED-C22]` `[RESOLVED-C21]`, and SHALL leave all validation to the backend. (Owner-approved deviation from the seven-group description in `Design Observation 2.txt` lines 131-151: the organization-selection group is removed.)

#### Scenario: AC-UI-001.1 Production login
- **WHEN** the production build renders the login screen
- **THEN** no demo-profile cards, demo credentials or organization selector are shown, and the permission summary reflects server data

### Requirement: REQ-UI-002 Header identity and organization context
The system SHALL show in the header the current organization as a read-only indicator (upper left, preserving the Option C visual integration) and the effective user and role (upper right), both populated only from authorized server state, SHALL NOT offer organization switching to operational accounts, and SHALL NOT change identity or privileges through a client-side role dropdown `[RESOLVED-C21]`.

#### Scenario: AC-UI-002.1 Read-only organization indicator
- **WHEN** an operational account opens the header
- **THEN** its organization is displayed as a non-interactive indicator, no switching control exists, and the user and role come from server state

### Requirement: REQ-UI-003 Clear client state when the session ends
WHEN the session ends, expires or is revoked, the system SHALL clear client-side tenant-specific views, caches and query data before any new session is shown.

#### Scenario: AC-UI-003.1 No stale data
- **WHEN** a user logs out and another account logs in on the same browser
- **THEN** no record of the previous account remains visible or cached in client state

### Requirement: REQ-UI-004 Configuración navigation scaffolding
The system SHALL add under «Configuración» only the navigation entries «Usuarios» and «Permisos» with the operations of REQ-RBAC-007 and REQ-RBAC-008, shown according to — but never replacing — server authorization; catalog relocation («Gestión de catálogo») is NOT part of S01 (reserved for S05).

#### Scenario: AC-UI-004.1 Entries and exclusion
- **WHEN** an Administrador opens «Configuración»
- **THEN** «Usuarios» and «Permisos» are present, catalog management has not been moved, and a Técnico direct-calls the same APIs and is denied

### Requirement: REQ-UI-005 MERGED into REQ-UI-007 — Spanish terminology and visual conventions
**Status: MERGED into REQ-UI-007 (owner-approved simplification, 2026-11-04).** The identifier is reserved and SHALL NOT be reused. Its normative content and its scenarios (AC-UI-005.1) now live in `REQ-UI-007`; scenario identifiers are unchanged.

### Requirement: REQ-UI-006 MERGED into REQ-UI-007 — No browser-held security state
**Status: MERGED into REQ-UI-007 (owner-approved simplification, 2026-11-04).** The identifier is reserved and SHALL NOT be reused. Its normative content and its scenarios (AC-UI-006.1) now live in `REQ-UI-007`; scenario identifiers are unchanged.

### Requirement: REQ-UI-007 Accessible, deterministic and conventional interaction
The system SHALL give login, Usuarios, Permisos and the Platform Administration panel understandable labels, status feedback, focus behavior and deterministic failure states appropriate to the user's role. The system SHALL also use the approved Spanish labels and the Option C visual conventions for the touched screens only, SHALL NOT redesign unrelated screens, and SHALL NOT persist credentials, tokens, roles, permissions or tenant routing information in `localStorage`, `sessionStorage` or static bundles. (Absorbs REQ-UI-005 and REQ-UI-006.)

#### Scenario: AC-UI-007.1 Failure states
- **WHEN** login fails, or an operation is denied for lack of permission or MFA
- **THEN** a specific, accessible message is shown and focus moves predictably

#### Scenario: AC-UI-005.1 Labels
- **WHEN** the touched screens are reviewed
- **THEN** the labels listed in §3 appear exactly and no unrelated screen changed

#### Scenario: AC-UI-006.1 Storage scan
- **WHEN** browser storage and the built bundle are inspected after login
- **THEN** no credential, token, role matrix or database coordinate is present

### Requirement: REQ-UI-008 Minimal Platform Administration panel
The system SHALL provide the Administrador de Plataforma with a minimal administrative interface limited to listing and creating organizations, requesting provisioning through the shared service of REQ-PROV-010, consulting provisioning states and results, and consulting the authorized central audit `[RESOLVED-C23]`; the panel SHALL require the MFA of REQ-AUTHN-009 for privileged actions, SHALL NOT provide access to any tenant's inventories or operational data, SHALL NOT activate the first Administrador de Organización, recover any account, nor issue, display or deliver any activation, recovery or temporary credential `[RESOLVED-Q8]` `[RESOLVED-Q6]`, and SHALL NOT include billing, metrics or tenant-user administration.

#### Scenario: AC-UI-008.1 Panel scope
- **WHEN** an Administrador de Plataforma opens the panel
- **THEN** only organization listing/creation, provisioning request and status, and central audit are available, and no control exposes tenant operational data

#### Scenario: AC-UI-008.2 No credential or activation control
- **WHEN** the panel is inspected for a tenant in PENDING_ADMIN_ACTIVATION
- **THEN** it shows the state only, with no control that activates the OA, creates a password, issues a temporary credential or displays any secret

## 6. Edge cases (must be covered by scenarios or decisions)

Operational account with no membership (must be denied); platform administrator session with no tenant context; a user whose organization becomes SUSPENDED mid-session; tenant database restored to an older point while sessions exist; two simultaneous provisioning requests for the same tenant name; tenant database name collisions; credential rotation during an open transaction; control database restored to an older point (stale memberships); clock skew affecting session or TOTP windows; extremely long usernames or control characters (the existing 1..100 rule for actors is not to be weakened); a Técnico assigned to a Unit that no longer exists; legacy actors that appear in the ledger but have no account; an attempt to create a second membership for an operational account; a TOTP code reused within its validity window.

## 7. Out of scope (restated)

Notifications/bell (S02), direct consumption/folios (S03), XLSX (S04), catalog relocation (S05), metrics (S06); inventory redesign; cross-tenant transfers; separate physical servers; billing; fleet GPS; destructive migrations.

## 8. Verification overview (requirement → verification type)

| Domain | Minimum verification evidence |
|---|---|
| TENANT | PostgreSQL catalog inspection per database; overlapping-identifier API tests; in-place registration baseline comparison |
| AUTHN | API tests (login, failure, session, logout, revoke, spoofing); log/response/DB inspection; MFA step-up tests; startup config tests |
| RBAC | Matrix-driven API tests; route-inventory test; ledger-immutability tests; audit-event assertions; legacy access parity report |
| ROUTE | Forgery matrix; concurrency and pooled-reuse tests; fault injection (control/tenant outage); secret-leak scans |
| PROV | Provisioning integration tests with fault injection; role-privilege tests with PostgreSQL `connect`/`CREATE` denial; idempotency test |
| MIGR | Manifest tests; A-succeeds/B-fails test; cutover reconciliation on a restored copy; backup/restore drills; static destructive-statement scan |
| ISO | Two-tenant fixtures; full existing regression suites; evidence package with commands and outputs |
| UI | vitest/component tests; Playwright visual/E2E against the frozen contract; storage and bundle scans |

Every active requirement is mapped to task IDs in `tasks.md` (requirement→task table approved at Checkpoint B). S01 test identifiers are assigned during implementation and recorded as evidence; T1 records the existing-suite baseline only.

## 9. Clarification and decision register (SDD phase 4)

Status vocabulary: `RESOLVED` = behavior decision approved by the owner; `DELEGATED_TO_PLAN` = ordinary technical parameter resolved in `plan.md` (Annex B); `APPROVED` = formal approval of an artifact or checkpoint, recorded only on express owner instruction. **Approved so far:** Checkpoint A (specification baseline, EARS, acceptance criteria), the permission matrix `P09` / Annex A-v4, Checkpoint B (`plan.md`/task breakdown, D-032), and T1 baseline (D-033), by owner messages of 2026-11-04. No subsequent task is authorized; task approval records are in `docs/seasontasks.md`.

| ID | Topic | Status | Owner decision (summary) | Linked REQs | Pending parameters |
|---|---|---|---|---|---|
| C1 (B-001) | Constitution v2.0 ratification | RESOLVED 2026-11-03 | Ratified incl. §3.4; not an implementation authorization | all | — |
| C2 | Tenant definition; Tenant #1 | RESOLVED 2026-11-04 | One company = one tenant; branches/Units/groupings are inside the tenant; first organization **DMS-Telecom**, operational DB `p2` (no rename, reinitialization or destructive change) | TENANT-002/006 | P22 (delegated to plan) |
| C3 | Legacy DB `p2` | RESOLVED 2026-11-03 | Tenant #1 in place, conditioned on verified data preservation | TENANT-006, MIGR-006 | — |
| C4 | Identity, memberships, platform admin | RESOLVED 2026-11-04 | Each operational account belongs to exactly one organization; separate Administrador de Plataforma identity without automatic operational-data access; Administrador de Organización has no platform privilege | TENANT-008, RBAC-001/005/012 | — |
| C5 | Authentication and sessions | RESOLVED 2026-11-04 | Local username/password; Argon2id; opaque revocable server sessions; HttpOnly/Secure/SameSite cookie; CSRF; logout; abuse protection; audit; immediate revocation. Normal 30 min idle / 8 h absolute; persistent 12 h idle / 7 d absolute | AUTHN-002..007, 012, 013 | P01–P04 (delegated to plan) |
| C6 | MFA | RESOLVED 2026-11-04 | Offline TOTP mandatory for privileged operations; 30 s interval; limited clock tolerance; no code reuse; 5 failed attempts per challenge; 5-minute elevation; rate limiting; secure controlled recovery; secret protection. Passkeys/WebAuthn, external SSO, e-mail recovery postponed (postponement does not waive TOTP) | AUTHN-009, 013, 014 | P05, P07, P21 (delegated to plan) |
| C7 | Roles and permissions | RESOLVED (roles and scope); matrix approved 2026-11-04 (P09) | Configurable RBAC by action and resource scope; roles Administrador de Plataforma / de Organización / Supervisor Zonal (explicitly assigned Units, no Zone entity required) / Técnico Cuadrilla; ten invariant rules recorded in REQ-RBAC | RBAC-001..012, ISO-007 | none (matrix `P09` approved 2026-11-04) |
| C8 | API authentication and visibility | RESOLVED 2026-11-04 | All operational APIs require authentication and authorization; only minimal public endpoints; General/FO visibility configurable via «Ver» | RBAC-006/010/011 | P10 (delegated to plan) |
| C9 | Ownership of catalogs and assignments | RESOLVED 2026-11-04 | Catalogs per tenant; accounts/roles/permissions/memberships central; Unit-to-user assignments in the tenant DB; stable identifiers validated by backend; no cross-DB FKs | TENANT-001/002, RBAC-007 | P11 (delegated to plan) |
| C10 | Historical identities | RESOLVED 2026-11-04 | Preserve history; documented verified correspondence; no automatic assignment of unverifiable identities; ledger untouched | MIGR-007, RBAC-010 | P12 (delegated to plan) |
| C11 | Connections | RESOLVED 2026-11-04 | Independent pools per tenant, per-tenant and global limits, idle release, invalidation on credential/state change, leakage prevention, concurrency tests | ROUTE-007/010 | P13 (delegated to plan) |
| C12 | Provisioning | RESOLVED 2026-11-04 | CLI and Platform panel over one shared service; privileged process separate from request credentials; ACTIVE only after all verifications and the CLI activation of the first OA (refined by Q8, §9.3 X4); retain partial DBs, block use, controlled idempotent retry, no automatic deletion | PROV-001..010 | P14 (delegated to plan) |
| C13 | Migrations | RESOLVED 2026-11-04 | Gradual, verified, per-database registry; independent revisions; no cross-database atomicity; A's success is never invalidated by B's failure | MIGR-001..005 | P15 (delegated to plan) |
| C14 | Backups | RESOLVED 2026-11-04 | Independent backups (`pg_dump`/`pg_restore` as applicable), separate procedures, protected secrets, isolated restore tests; unrestored backup is not validated recovery | MIGR-008 | P16 (delegated to plan) |
| C15 | First platform administrator | RESOLVED 2026-11-04 | Protected local CLI bootstrap; no default passwords; TOTP; not repeatable without authorization; audited; demo profiles only in isolated dev/test | AUTHN-011 | P17 (delegated to plan) |
| C16 | Requirement ID convention | RESOLVED 2026-11-03 | `REQ-<DOMAIN>-<N>`; reconfirmed 2026-11-04 | all | — |
| C17 | `Design Observation 2.txt` | RESOLVED 2026-11-03 | Current name of the former `…_arquitectura_BD.txt`; no other source excluded | — | — |
| C18 | OpenSpec and test environments | RESOLVED (preparation only; `argon2-cffi` authorized for implementation after compatibility check, nothing installed) 2026-11-04 | Prepare controlled OpenSpec installation and isolated PostgreSQL test-database design; execution requires the corresponding checkpoint authorization; `p2` untouched | ISO-001, ISO-008 | P18 (delegated to plan) |
| C19 | Retirement of `X-Actor` | RESOLVED 2026-11-04 | Full retirement as identity source before S01 acceptance; FastAPI deps, React clients, existing tests and audit updated; no impersonation path remains | AUTHN-008, RBAC-011 | P19 (delegated to plan) |
| C20 | Audit separation | RESOLVED 2026-11-04 | Central DB: authentication, MFA, sessions, identity administration, role/permission/membership changes, provisioning, security denials, organizational-context changes; tenant DB: inventories, transfers, consumption, adjustments, activities, auditable operations; org admin sees only own tenant | RBAC-009 | P20 (delegated to plan) |
| C21 | Organization selector | RESOLVED 2026-11-04 | Header shows the current organization as a read-only indicator (Option C integration); no tenant switching for operational accounts; `REQ-ROUTE-005` retired | UI-002, ROUTE-005 (RETIRED) | — |
| C22 | Login identifier uniqueness | RESOLVED 2026-11-04 | Globally unique in control DB; backend resolves organization; no organization selector at login | TENANT-005, AUTHN-001, UI-001 | — |
| C23 | Platform Administration UI | RESOLVED 2026-11-04 | Minimal panel in S01: manage organizations, request provisioning, view state/results, authorized central audit; no automatic access to inventories; not a SaaS platform | UI-008 | — |

### 9.1 Governance items

| ID | Item | Status |
|---|---|---|
| G-1 | Five artifacts per Season (`proposal.md`, `spec.md`, `ears.md`, `plan.md`, `tasks.md`) in addition to the three required by `.agents.md` §6 | RESOLVED (owner); recorded in `docs/Seasons.md` §2.1 |
| G-2 | Task identifiers: keep `T1..Tn`; cross-reference as `S01/T1` in `docs/seasontasks.md` (the `S01-T<NNN>` proposal is withdrawn) | RESOLVED (owner) |
| G-3 | `RF-x`→`REQ-<DOMAIN>-<NUMBER>` terminology diff, 14 lines in `.agents.md`, `qa-agent.md`, `tester.md` | APPLIED 2026-11-04 (owner-confirmed diff); historical `RF-3`/`RF-5` in `openspec/specs/001_core_logistics` untouched |
| G-4 | 34 lines (34 occurrences, all `test_<RF_ID>_`) in example test names — `.agents.md` 17, `qa-agent.md` 1, `tester.md` 16 — replaced by the single token `test_REQ_<DOMAIN>_<NUMBER>_` | **APPLIED 2026-11-04** (owner-authorized minimal diff). Verified: `git diff` vs HEAD over the three files = 48 changed lines (14 from G-3 + 34 from G-4); a normalizer that maps both spellings to one token finds **0 non-terminology differences**; no `RF_ID`/`RF-x`/`RF-n` remains in `.agents.md` or `.opencode/agents/`; historical `RF-3`/`RF-5` untouched; no subagent competence, restriction or example description altered |

### 9.2 Owner decisions Q1–Q12 and the simplification directive, 2026-11-04

Status `RESOLVED` = behavior decision of the owner. When these decisions were recorded none of them approved Checkpoint A, the permission matrix (P09) or any implementation; Checkpoint A and the matrix were approved afterwards on 2026-11-04 (§11). Implementation is not authorized.

| ID | Topic | Owner decision (summary) | Effect |
|---|---|---|---|
| Q1=A | General/FO visibility | OA reads General/FO by default in its tenant; SZ/TC no default read, grantable read-only by an OA; never widens scope or confers write | Annex A R10–R12 |
| Q2=B (accepted again 2026-11-04) | Transfers and returns | OA keeps them; SZ only when granted and only to/from assigned Units of its organization (the other end is General/FO of its own tenant, no direct write); TC never in S01; all inventory change through the backend and PostgreSQL transactional functions; section-scope concept not carried into S01 | REQ-RBAC-004, `AC-RBAC-004.3`, R19. **P25 and Q10 closed** |
| Q3=A | Unit config and Referencia | Only OA writes; SZ/TC read | R18, R25, R26 |
| Q4=A | Catalog read | SZ/TC read own-organization catalog by default; no writes. **N-SZ-7 and N-TC-9 confirmed** (closes Q9) | R13, R14 |
| Q5=B | Initial values | 14 values N-SZ-1..6, N-TC-1..8 accepted | §12.3 |
| Q6=B, **simplified** | OA recovery | Exceptional procedure through the **local CLI only**, with authorization, audit and invalidation of compromised credentials and sessions; **no PA-initiated or panel recovery**; no automatic operational access for PA. The CLI operator is a privileged infrastructure identity. **Q12 closed** | REQ-AUTHN-014 (absorbs REQ-AUTHN-015) |
| Q7=A | Provisioning verification | Technical metadata only; no operational rows | REQ-PROV-012 |
| Q8=B | First OA activation | Only through the protected local CLI; no web/panel activation or temporary credential; the host-operator risk is accepted (closes the risk question of Q11) | REQ-PROV-011, REQ-PROV-004 |
| Simplification | Directive of 2026-11-04 | No target counts; merge redundant requirements without losing invariants; no states, tables or abstractions without demonstrated need; ordinary technical parameters resolved in `plan.md`; panel scope unchanged; `argon2-cffi` authorized for the implementation phase after a compatibility check (not installed) | §14, Annex B |

### 9.3 Findings of the harmonization and their resolution

| # | Finding | Resolution |
|---|---|---|
| X1 | Precision 3 (SZ only on assigned Units) vs Q1 (tenant-level read grants) | Read-only General/FO and catalog «Ver» are the only tenant-level exception; they never widen Unit scope or confer write |
| X2 | Q2 transfers always touch tenant-level General/FO stock | Closed by the owner: transfers are Unit-assigned on one end, General/FO of the own tenant on the other, only through the transactional functions |
| X4 | Q8 vs C12 wording ("automatic ACTIVE") | Q8 (later decision) governs: technical provisioning ends in PENDING_ADMIN_ACTIVATION; ACTIVE only after the CLI activation. Applied; not separately re-confirmed by the owner |
| X5 | Q6 vs Q8 and PA takeover risk | Removed by recovery through local CLI only |
| X6 | Host operator may observe CLI sessions | Accepted by the owner: the CLI operator is a privileged infrastructure identity (plan: hidden password prompt, TOTP secret shown once and never logged) |
| X7 | Narrowing versus today's access (REQ-RBAC-010) | Each narrowing is an owner decision (Q1–Q4); the access-parity report stays mandatory. Legacy actors with section scopes (`actor_almacen_scopes`) need an owner-supplied actor→role list at cutover; unlisted actors get no access |

### 9.4 Owner-approved lifecycle clarification — T21A (2026-11-11, D-101)

These EARS clarifications interpret existing requirements; their identifiers, original requirement bodies, lifecycle, matrix and acceptance-scenario IDs remain unchanged. The explicit owner approval is recorded in `docs/seasontasks.md` D-101; API mechanics belong in `plan.md` §§3.7.1/4.1. No implementation is authorized by this clarification.

- **REQ-PROV-004 / REQ-AUTHN-004/006:** WHILE an organization is SUSPENDED, the system SHALL deny subsequent operational requests without automatically revoking all existing sessions or pausing/extending their approved lifetimes. WHEN the organization is reactivated, the system SHALL permit access only to sessions that independently remain valid, unexpired and unrevoked and satisfy current account, permission and resource authorization; the system SHALL NOT restore a previously revoked or expired session. Existing logout, account deactivation, membership revocation and recovery semantics remain unchanged.
- **REQ-PROV-004 / REQ-ROUTE-002/003:** WHEN suspension commits, the system SHALL deny subsequent operational authorization against the current central organization state before any tenant database checkout; operations already authorized before that commit MAY finish under their existing transactional guarantees. The system SHALL NOT represent suspension or pool disposal as immediate cancellation of in-flight transactions or guaranteed instantaneous disposal of checked-out connections.

R01 and the existing lifecycle authorize only `ACTIVE → SUSPENDED` and `SUSPENDED → ACTIVE` through the new PA state-change command. First-OA activation remains exclusively local CLI. T21 remains `AWAITING_OWNER_APPROVAL` with AC-P09-C partial; the T21A-only execution-dependency exception is defined in `tasks.md`, not an approval of T21 or an implementation authorization. The absent numeric P13 pool-release bound remains visible in `plan.md` §3.6; this clarification does not invent a timed guarantee.

## 10. Completion definition (ready for owner approval of the season)

Database-per-tenant topology provisioned and test-verified; central authentication and routing operational; per-database migrations and recovery evidenced; API/UI integrated after contract freeze; isolation tests and unchanged-module regressions passing; `X-Actor` withdrawn as identity source; no unresolved constitutional issue. Submitting this evidence does not complete S01; only explicit owner acceptance does (Seasons.md §10.1).

## 11. Approval status of this specification

| Gate | State |
|---|---|
| Constitution v2.0 ratified | Yes — owner, 2026-11-03 (D-001) |
| Behavior decisions C1–C23, Q1–Q12, simplification directive | Recorded (§9, §9.2) and approved together with the specification at Checkpoint A |
| Checkpoint A (specification, EARS, acceptance criteria, permission matrix P09) | **CLOSED — APPROVED by the owner on 2026-11-04** (baseline: 59 active requirements and their scenarios; matrix Annex A-v4; simplification v3.0). Approval reference: owner message 2026-11-04 "Apruebo la simplificación documental de S01 y acepto la matriz RBAC Anexo A-v4 … Autorizo cerrar Checkpoint A" |
| Checkpoint B (plan, tasks, migration and security choices) | **CLOSED — APPROVED** 2026-11-04, owner: "Apruebo Checkpoint B. Autorizo iniciar T1" (D-032) |
| Implementation | T1 baseline approved/closed (D-033); execution stopped. T2–T33 not authorized. |

## 12. Annex A — Permission matrix (C7), revision A-v4 — APPROVED by the owner on 2026-11-04

**Status: APPROVED by the owner on 2026-11-04 (`P09`, Annex A-v4).** A-v4 applies the owner's six precisions and decisions Q1–Q12; it supersedes A-v3 (see §14). Recording decisions does not approve the matrix, and approval of the RBAC model does not approve any individual permission.

**Principles.** (1) Deny by default: anything that is not a row below is denied for every role, OA included; every initial value other than "denied" is in the register of §12.2 and a value not in it does not exist. (2) OA administers every inventory of its own tenant and never another. (3) SZ/TC grants apply within assigned Units; the only tenant-level grants are read-only General/FO «Ver» (Q1) and catalog «Ver» (Q4). (4) TC keeps its Unit operations on the current seguimiento flow (no S03 change) and never transfers. (5) PA gains no operational access by creating, provisioning, verifying or administering an organization. (6) E1–E13 below.

Legend: `✓` allowed and fixed for the role (PA and OA sets are not editable through Permisos). For SZ and TC each permission has an **initial** value and a **ceiling** (the most an OA may configure). `—` = denied (initial: until granted; ceiling: not grantable in S01). `Asg.` = only on explicitly assigned Units. `MFA` = TOTP elevation (REQ-AUTHN-009). PA = Administrador de Plataforma; OA = Administrador de Organización; SZ = Supervisor Zonal; TC = Técnico Cuadrilla. «Eliminar» never removes immutable records (REQ-RBAC-003).

### 12.1 Matrix

| Id | Module / operation | PA | OA | SZ initial | SZ ceiling | TC initial | TC ceiling |
|---|---|---|---|---|---|---|---|
| R01 | Organizaciones: listar / crear / cambiar estado | ✓ MFA (write) | — | — | — | — | — |
| R02 | Aprovisionamiento: solicitar / consultar estado y resultado | ✓ MFA (request) | — | — | — | — | — |
| R03 | Registrar la cuenta pendiente del primer OA (login id and name only; no credential) | ✓ MFA | — | — | — | — | — |
| R04 | Auditoría central de seguridad: Ver | ✓ | — | — | — | — | — |
| R05 | Auditoría de seguridad de la organización: Ver | — | ✓ own tenant | — | — | — | — |
| R06 | Usuarios: Ver | — | ✓ | — | — | — | — |
| R07 | Usuarios: crear / editar / activar-desactivar / asignar rol y Unidades | — | ✓ MFA | — | — | — | — |
| R08 | Permisos: Ver | — | ✓ | — | — | — | — |
| R09 | Permisos: Editar (only configurable SZ/TC cells) | — | ✓ MFA | — | — | — | — |
| R10 | Inventario General: Ver | — | ✓ | — | Ver (read-only) | — | Ver (read-only) |
| R11 | Inventario FO: Ver | — | ✓ | — | Ver (read-only) | — | Ver (read-only) |
| R12 | General / FO: carga inicial, +Cantidad, Mover, ajuste de existencias | — | ✓ | — | — | — | — |
| R13 | Catálogo de su organización: Ver | — | ✓ | **Ver** | Ver | **Ver** | Ver |
| R14 | Catálogo: crear / editar / desactivar; `valor_unitario` | — | ✓ | — | — | — | — |
| R15 | Unidades: Ver | — | ✓ all | Ver Asg. | Ver Asg. | Ver Asg. | Ver Asg. |
| R16 | Unidades: crear / editar / desactivar / asignar integrantes | — | ✓ | — | — | — | — |
| R17 | Inventario por Unidad: Ver | — | ✓ | Ver Asg. | Ver Asg. | Ver Asg. | Ver Asg. |
| R18 | Inventario por Unidad: configuración local (escritura) | — | ✓ | — | — | — | — |
| R19 | Transferencias / devoluciones (TEAMS / DEVOL): crear y confirmar; Unit end Asg., other end General/FO of own tenant | — | ✓ | — | Crear + confirmar | — | — |
| R20 | Cancelación de movimiento confirmado | — | ✓ | — | — | — | — |
| R21 | Consumo (flujo actual de seguimiento): Ver | — | ✓ | Ver Asg. | Ver Asg. | Ver Asg. | Ver Asg. |
| R22 | Consumo (flujo actual de seguimiento): crear / cerrar | — | ✓ | — | Crear + cerrar Asg. | Crear + cerrar Asg. | Crear + cerrar Asg. |
| R23 | Actividades: Ver | — | ✓ | Ver Asg. | Ver Asg. | Ver Asg. | Ver Asg. |
| R24 | Actividades: Crear | — | ✓ | — | Crear Asg. | Crear Asg. | Crear Asg. |
| R25 | Referencia por Unidad: Ver | — | ✓ | Ver Asg. | Ver Asg. | Ver Asg. | Ver Asg. |
| R26 | Referencia por Unidad: crear / editar / eliminar | — | ✓ | — | — | — | — |
| R27 | Reportes de Unidad: Ver / exportar | — | ✓ | Ver/exportar Asg. | Ver/exportar Asg. | Ver/exportar Asg. | Ver/exportar Asg. |
| R28 | Auditoría operativa por Unidad para SZ/TC | — | ✓ whole tenant (R-OA) | — | — (deferred) | — | — |
| R29 | Dato operativo de cualquier tenant | — | — | — | — | — | — |
| R30 | Recurso de otro tenant | — | — | — | — | — | — |
| R31 | Recuperación de cuenta administrativa y activación del primer OA: **solo CLI local protegido** (no web, no panel, no PA) | — | — | — | — | — | — |

R32–R33 of A-v3 were removed: PA-initiated recovery (R31 old) was replaced by the CLI (decision Q6), and OA TOTP reset of other users (R33) is moot because only PA and OA enroll TOTP in S01. The OA audit view R05 covers organization-scoped security events; the OA also sees the operational audit of its whole tenant.

**Unit restrictions (SZ, TC).** Lists, details, searches and exports are filtered server-side by assigned Units; reports without `equipo_id` are limited to them; an existing unassigned Unit keeps the current contract (403 "sin acceso a la Unidad"; 404 first for non-existent or inactive Units); assignments live in the tenant database and are validated by the backend against the account's single organization (C9, `[PLAN-P11]`); no configuration widens access; a tenant-level read grant makes no Unit visible.

**Current-code evidence (static inspection, not executed).** General/FO reads accept any well-formed `X-Actor` today (`inventario.py`, `fibra.py`, `tests/test_seguridad.py:51`); movements require section scope on the General/FO end plus Unit membership on the Unit end (`services/movimientos.py:95-125`); Unit members can write Referencia and local config (`referencia.py:104,130,154`); catalog reads need only a well-formed actor and writes are admin-only (`catalog.py`). The narrowings above versus these behaviors are listed in the impact table of `plan.md` §6.

### 12.2 Register of initial values different from "denied"

Nothing here is `APPROVED`; deleting a line makes that initial value denied. `RESOLVED` = accepted by the owner.

| Id | Role | Row | Module / action | Scope | Initial | Ceiling | State |
|---|---|---|---|---|---|---|---|
| N-SZ-1 | SZ | R15 | Unidades: Ver | assigned Units | Ver | Ver | RESOLVED (Q5) |
| N-SZ-2 | SZ | R17 | Inventario por Unidad: Ver | assigned Units | Ver | Ver | RESOLVED (Q5) |
| N-SZ-3 | SZ | R21 | Consumo: Ver | assigned Units | Ver | Ver (write is R22: Crear + cerrar) | RESOLVED (Q5) |
| N-SZ-4 | SZ | R23 | Actividades: Ver | assigned Units | Ver | Ver (write is R24) | RESOLVED (Q5) |
| N-SZ-5 | SZ | R25 | Referencia: Ver | assigned Units | Ver | Ver | RESOLVED (Q5) |
| N-SZ-6 | SZ | R27 | Reportes: Ver/exportar | assigned Units | Ver/exportar | Ver/exportar | RESOLVED (Q5) |
| N-SZ-7 | SZ | R13 | Catálogo: Ver | own tenant | Ver | Ver | RESOLVED (Q4, confirmed 2026-11-04) |
| N-TC-1 | TC | R15 | Unidades: Ver | assigned Units | Ver | Ver | RESOLVED (Q5) |
| N-TC-2 | TC | R17 | Inventario por Unidad: Ver | assigned Units | Ver | Ver | RESOLVED (Q5) |
| N-TC-3 | TC | R21 | Consumo: Ver | assigned Units | Ver | Ver | RESOLVED (Q5) |
| N-TC-4 | TC | R22 | Consumo: crear / cerrar (current seguimiento flow) | assigned Units | Crear + cerrar | Crear + cerrar | RESOLVED (Q5) |
| N-TC-5 | TC | R23 | Actividades: Ver | assigned Units | Ver | Ver | RESOLVED (Q5) |
| N-TC-6 | TC | R24 | Actividades: Crear | assigned Units | Crear | Crear | RESOLVED (Q5) |
| N-TC-7 | TC | R25 | Referencia: Ver | assigned Units | Ver | Ver | RESOLVED (Q5) |
| N-TC-8 | TC | R27 | Reportes: Ver/exportar | assigned Units | Ver/exportar | Ver/exportar | RESOLVED (Q5) |
| N-TC-9 | TC | R13 | Catálogo: Ver | own tenant | Ver | Ver | RESOLVED (Q4, confirmed 2026-11-04) |
| N-PA-1 | PA | R01–R04 | Platform administration, provisioning, central audit; no operational data | platform | ✓ (MFA on writes and requests) | fixed | RESOLVED (P09, approved 2026-11-04) |
| N-OA-1 | OA | R05–R28 | Whole-tenant administration of all inventories and users | own tenant | ✓ (MFA on R07, R09) | fixed | RESOLVED (P09, approved 2026-11-04) |

Consistency check of the 14 values of Q5 (N-SZ-1..6, N-TC-1..8) against Q1–Q4 (documentary): none grants General/FO read (Q1), a transfer (Q2), a Referencia or local-config write (Q3), and none exceeds its ceiling. Ceilings above the initial value (R10, R11 → Ver; R19 SZ → Crear + confirmar; R22 SZ → Crear + cerrar; R24 SZ → Crear) are **not** initial permissions.

### 12.3 Anti-escalation rules (E1–E13) — approved with the matrix

| # | Rule |
|---|---|
| E1 | No principal may change its own role, permissions, Unit assignments or activation state. |
| E2 | A principal may grant only permissions it holds, within its own tenant and scope; `—` ceilings are never grantable. |
| E3 | PA and OA permission sets are fixed; Permisos edits apply only to SZ/TC cells whose ceiling is above their value, never above the ceiling. |
| E4 | PA identities are never created through any API reachable by an operational account; only through the protected local CLI (C15). |
| E5 | An OA cannot create, edit or deactivate a platform identity, nor add a second organization membership to any account (REQ-TENANT-008). |
| E6 | The last active OA of a tenant cannot be deactivated, demoted or deleted. |
| E7 | Every role, permission, membership, Unit-assignment and activation change requires a valid TOTP elevation, is audited with before/after values and correlation id, and applies on the account's next request (permissions evaluated server-side per request). |
| E8 | No API accepts a role or permission value in a payload targeting the caller's own account. |
| E9 | «Eliminar» never deletes ledger, movement, acta, folio or audit records (REQ-RBAC-003). |
| E10 | Recovery of an administrative account is the exceptional local-CLI procedure of REQ-AUTHN-014; no web role resets another account's TOTP in S01. |
| E11 | The first OA is registered without credentials by the provisioning service (R03) and activated only through the local CLI (R31); every later operational account is created by an OA (R07). |
| E12 | The PA class is never combined with an operational role; no PA action returns tenant operational data or yields a session in a tenant. |
| E13 | PA cannot initiate, redeem or observe account recovery or first activation, and gets no session as or operational access to the recovered or activated account; the CLI operator is a privileged infrastructure identity and is audited. |

### 12.4 Acceptance scenarios for the matrix — approved with the matrix; kept here (not merged into §5, to keep the Checkpoint A baseline unchanged) and mapped to tasks in `tasks.md`

Six scenarios replace the former 34-item `AC-P09` list. On approval of P09 each is merged under its target requirement with a final identifier and `ears.md` is regenerated. None has been executed. Former identifiers are folded as shown and retired, not reused.

| Id | Target | WHEN | THEN | Folds former |
|---|---|---|---|---|
| AC-P09-A (matrix-driven, one parameterized test over the real route inventory) | REQ-RBAC-002/004/006 | Every role (and a fresh SZ/TC account with initial values) calls every row/route, with and without grants, on assigned/unassigned Units and on another tenant | Outcomes equal Annex A-v4 for every cell: initial values equal the register of §12.2, configurable cells never exceed their ceiling, SZ/TC without grant cannot read General/FO, a General/FO read grant is read-only and shows no Unit, Referencia/local-config/catalog writes are denied to SZ/TC, an unlisted route is denied, OA reaches only its own tenant, TC consumption keeps the current seguimiento contract | 001–011, 031, 033, 034 |
| AC-P09-B | REQ-RBAC-004 | An OA grants SZ the transfer permission; SZ and TC try TEAMS and DEVOL with assigned and unassigned Units, valid and out-of-scope ends | SZ succeeds only with the Unit end assigned and the other end General/FO of its own tenant; everything else, including every TC attempt, is denied; stock invariants hold; no direct General/FO write exists | 032 |
| AC-P09-C | REQ-RBAC-012 | A PA creates, provisions, verifies, suspends and queries an organization, then calls any operational route; an attempt gives a PA an operational role | No operational route works with the PA session, no operational connection is opened, the verification reads only metadata, the role assignment is rejected | 012–014, 028 |
| AC-P09-D | REQ-RBAC-008 | An OA tries self-change, editing PA/OA sets, deactivating the last OA, creating a platform identity or second membership, a change without a TOTP elevation, and supplying role values for its own account | All rejected and audited; with a valid elevation an allowed change is audited with before/after and applies on the affected account's next request | 015–019, 021 |
| AC-P09-E | REQ-RBAC-003/009 | A holder of «Eliminar» tries to alter an audit-ledger row; the runtime DB role tries to update or delete a permission-change audit record | Rejected; PostgreSQL denies the statement | 020, 023 |
| AC-P09-F | REQ-AUTHN-014 / REQ-PROV-011 | The local CLI activates the first OA and later recovers it | Both audited naming the operator; no secret in any log; PA has no path (see `AC-PROV-011.*`, `AC-AUTHN-014.*`) | 022, 024–030 |

## 13. Annex B — Technical parameters delegated to `plan.md`

Owner directive of 2026-11-04: ordinary technical parameters are resolved in `plan.md` with justification, without new rounds of questions, provided they do not change a decision on behavior, security limits, architecture or invariants. `plan.md` was approved at Checkpoint B (D-032); execution remains individually owner-gated per task.

| ID | Parameter | Resolved in `plan.md` |
|---|---|---|
| P01 | Cookie attributes and development/LAN policy | §3.1 |
| P02 | CSRF scheme | §3.1 |
| P03 | Login throttling and lockout (absorbs former P08) | §3.1 |
| P04 | Argon2id parameters and password policy; `argon2-cffi` dependency authorized by the owner for the implementation phase after compatibility check | §3.1 |
| P05 | TOTP tolerance and replay protection | §3.2 |
| P07 | TOTP secret protection and key rotation | §3.2 |
| P10 | Public endpoints and `/docs` policy | §3.3 |
| P11 | Cross-database identifier scheme | §3.4 |
| P12 | Historical-actor correspondence | §3.4 |
| P13 | Pool limits | §3.5 |
| P14 | Provisioning privileges, naming, secret store, lifecycle transitions, retry | §3.6 |
| P15 | Migration order and expected-revision rule | §3.7 |
| P16 | Backup and restore procedure (numbers when production exists) | §3.7 |
| P17 | CLI bootstrap and local authorization for recovery | §3.8 |
| P18 | OpenSpec CLI version and procedure (needs authorization to install; nothing installed) | §3.9 |
| P19 | `X-Actor` retirement steps | §3.10 |
| P20 | Central ledger immutability and tenant column | §3.10 |
| P21 | Fate of the unused MFA settings (`P2_TOTP_WINDOW_SECONDS` etc.) | §3.2 |
| P22 | Tenant technical name | §3.4 |
| P24 | First-OA CLI interaction model | §3.8 |
| `P09` | Permission matrix | **Approved by the owner 2026-11-04 (Annex A-v4)** |

Closed by owner decisions: P06 (recovery by local CLI only), P23 (first OA registered by the provisioning service, activated by local CLI), P25 (SZ transfers), P26 (OA recovery).

## 14. Change log

### 14.1 Revisions v2 to v2.3 (summary; details in git history of this change and `docs/seasontasks.md`)

v2: decisions C2–C23 integrated, `REQ-ROUTE-005` retired, 8 requirements added (TENANT-008, AUTHN-012/013/014, RBAC-012, PROV-010, ROUTE-010, UI-008), `REQ-MIGR-003` clarified. v2.1–v2.2: Annexes A/B/C and owner precisions. v2.3: Q1–Q8 merged (REQ-PROV-011/012, REQ-AUTHN-015, lifecycle changes).

### 14.2 Revision v3.0 — simplification (2026-11-04)

Owner-approved simplification. No target counts were imposed; merges were made only where text was redundant and every invariant was carried over. A merged identifier stays in the file as `MERGED into REQ-X` and is reserved; its scenarios moved to the surviving requirement with unchanged identifiers.

| Surviving requirement | Absorbed (reserved ids) |
|---|---|
| REQ-AUTHN-003 | REQ-AUTHN-013 |
| REQ-AUTHN-004 | REQ-AUTHN-005 |
| REQ-AUTHN-006 | REQ-AUTHN-007 |
| REQ-AUTHN-010 | REQ-ROUTE-006 |
| REQ-AUTHN-014 | REQ-AUTHN-015 (rewritten: recovery by local CLI only) |
| REQ-TENANT-002 | REQ-TENANT-001 |
| REQ-RBAC-009 | REQ-PROV-008, REQ-ROUTE-008 |
| REQ-ROUTE-002 | REQ-ROUTE-004 |
| REQ-ROUTE-003 | REQ-ROUTE-007, REQ-ROUTE-010 |
| REQ-PROV-004 | REQ-PROV-002, REQ-PROV-007 (lifecycle states reduced to PROVISIONING, PENDING_ADMIN_ACTIVATION, ACTIVE, FAILED, SUSPENDED) |
| REQ-PROV-006 | REQ-PROV-003 |
| REQ-MIGR-003 | REQ-MIGR-001, REQ-MIGR-002 |
| REQ-ISO-002 | REQ-ISO-003, REQ-ISO-004, REQ-ISO-005 |
| REQ-UI-007 | REQ-UI-005, REQ-UI-006 |

| Other change | Item | Justification |
|---|---|---|
| Deferred (ids reserved, text kept) | REQ-TENANT-003 (physical relocation), REQ-MIGR-005 (N-1 compatibility window) | Not needed in development; replaced in S01 by "unexpected revision blocks the tenant" in REQ-MIGR-004 (new `AC-MIGR-004.2`) |
| Modified | REQ-RBAC-004 (+ transfers clause, `AC-RBAC-004.3`), REQ-PROV-011 (registration from the provisioning request; states), REQ-MIGR-004, REQ-MIGR-008 (manual per-database dump/restore and one drill), REQ-UI-008 (no recovery), REQ-AUTHN-014 | Q2, Q6, Q8 and simplification |
| Scenarios retired (ids reserved) | AC-AUTHN-004.2 (covered by .3), AC-AUTHN-008.3 (covered by .1/.2), AC-AUTHN-015.1–.5 (replaced by AC-AUTHN-014.2/.3), AC-TENANT-003.1 and AC-MIGR-005.1 (deferred with their requirements) | Redundant or deferred |
| Scenarios added | AC-AUTHN-014.2, AC-AUTHN-014.3, AC-MIGR-004.2, AC-RBAC-004.3 | New or rewritten behavior |
| Annexes | Annex A rewritten as A-v4 (compact; R28 ceiling `—`, R32/R33 removed, N-SZ-7/N-TC-9 confirmed); AC-P09 list folded into six scenarios; Annex B converted to a delegation table; Annex C (proposals) and Annex D (compatibility table) moved to `plan.md` §3 and §6 | Avoid duplicate documents |
| Unchanged | all other requirements and scenarios, byte-identical to v2.3 (verified by script) | — |

### 14.3 Revision v3.1 — Checkpoint A closed (2026-11-04)

Owner approval of the simplified specification (v3.0) and of the permission matrix Annex A-v4 (`P09`); Checkpoint A closed. Only status wording changed: the marker `[OWNER-P09]` in the text of REQ-AUTHN-009, REQ-RBAC-001, REQ-RBAC-002, REQ-RBAC-006 and REQ-RBAC-010 became `[RESOLVED-P09]`, and REQ-RBAC-002 now says "approved by the owner on 2026-11-04" instead of "PROPOSED, not approved". No obligation, condition, identifier or scenario changed. The six matrix scenarios `AC-P09-A..F` stay in §12.4 (not merged into §5) so that the approved baseline of 59 active requirements and its scenarios stays untouched; `tasks.md` maps them to tests.

**Counts (computed by script, v3.0):** requirement identifiers emitted **83**; active **59**; reserved-inactive **24** (21 merged, 2 deferred, 1 retired); active acceptance scenarios **113**. No count was a target.

### 14.4 D-101 clarification addendum — T21A (2026-11-11)

Owner-approved §9.4 makes suspension/session and in-flight semantics explicit against existing IDs. No §5 requirement body, scenario, identifier or Annex A-v4 cell changes; baseline counts and the requirement-text synchronization digest remain unchanged. `ears.md` mirrors the two clarification clauses separately. The implementation omission, restricted technical API contract and task exception are recorded in `proposal.md` §11, `plan.md` and `tasks.md`; T21A implementation remains unauthorized.
