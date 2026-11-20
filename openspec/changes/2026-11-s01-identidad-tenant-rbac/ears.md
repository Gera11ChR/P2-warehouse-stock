# EARS Requirements — S01: Identity, Tenant, Authentication & RBAC

**Change ID:** `2026-11-s01-identidad-tenant-rbac` · **Artifact:** `ears.md` (derived) · **Season status:** `IMPLEMENTING` — Checkpoints A/B approved (2026-11-04); T1 baseline approved/closed (D-033); execution stopped, no next task authorized. Normative content remains derived from the specification approved at Checkpoint A.
**Derived from:** `spec.md` revision v3.1 (2026-11-04, Checkpoint A closed). **`spec.md` is the canonical source; this file is a derived, synchronized artifact and a second authority for nothing.** The normative text below is copied verbatim from `spec.md`; if the two differ, `spec.md` prevails and this file must be regenerated. No requirement has been invented, reworded or resolved here; `[RESOLVED-…]` / `[PLAN-Pnn]` markers are preserved as written.
**Convention:** `REQ-<DOMAIN>-<NUMBER>` (Constitution §1.5, decision D-003). The pattern follows the leading EARS keyword; further EARS clauses inside a compound requirement are listed as secondary clauses.
**Verification column:** the verification *type* planned in `spec.md` §8. Concrete test identifiers do not exist yet and are not invented. The matrix scenarios `AC-P09-A..F` (approved with Annex A-v4) stay in `spec.md` §12.4 and are not part of this file.


## 1. Summary

| Domain | Emitted | Active | Reserved-inactive (merged / deferred / retired) | Active scenarios |
|---|---|---|---|---|
| TENANT | 8 | 6 | 2 | 10 |
| AUTHN | 15 | 11 | 4 | 26 |
| RBAC | 12 | 12 | 0 | 19 |
| ROUTE | 10 | 4 | 6 | 9 |
| PROV | 12 | 8 | 4 | 18 |
| MIGR | 10 | 7 | 3 | 14 |
| ISO | 8 | 5 | 3 | 8 |
| UI | 8 | 6 | 2 | 9 |
| **Total** | **83** | **59** | **24** | **113** |

| EARS pattern (active requirements, by leading clause) | Count |
|---|---|
| Ubiquitous | 43 |
| Event-driven | 12 |
| State-driven | 0 |
| Option-driven | 1 |
| Unwanted behavior | 3 |
| **Total** | **59** |

Reserved-inactive identifiers (never reused): `REQ-TENANT-001` MERGED, `REQ-TENANT-003` DEFERRED, `REQ-AUTHN-005` MERGED, `REQ-AUTHN-007` MERGED, `REQ-AUTHN-013` MERGED, `REQ-AUTHN-015` MERGED, `REQ-ROUTE-004` MERGED, `REQ-ROUTE-005` RETIRED, `REQ-ROUTE-006` MERGED, `REQ-ROUTE-007` MERGED, `REQ-ROUTE-008` MERGED, `REQ-ROUTE-010` MERGED, `REQ-PROV-002` MERGED, `REQ-PROV-003` MERGED, `REQ-PROV-007` MERGED, `REQ-PROV-008` MERGED, `REQ-MIGR-001` MERGED, `REQ-MIGR-002` MERGED, `REQ-MIGR-005` DEFERRED, `REQ-ISO-003` MERGED, `REQ-ISO-004` MERGED, `REQ-ISO-005` MERGED, `REQ-UI-005` MERGED, `REQ-UI-006` MERGED.

**Synchronization digest** (SHA-256 over the concatenated `id` + verbatim normative text of all 83 requirements, in `spec.md` order): `3e0b04631227bda7c1985a905fc0301a73cb2b67d0ffd1299094111abdef50da`. Recompute from `spec.md` after any requirement change; a mismatch means this file is stale.

## D-101 derived clarification addendum (2026-11-11)

**Canonical source:** `spec.md` §9.4, owner-approved T21A clarification. The two clauses below are copied verbatim; they interpret existing IDs and add no requirement or scenario identifier. The original 83 requirement entries, counts and their synchronization digest are unchanged. Planned verification is T21A's lifecycle/session/concurrency suite and AC-P09-C completion; no implementation or new test result is claimed.

- **REQ-PROV-004 / REQ-AUTHN-004/006:** WHILE an organization is SUSPENDED, the system SHALL deny subsequent operational requests without automatically revoking all existing sessions or pausing/extending their approved lifetimes. WHEN the organization is reactivated, the system SHALL permit access only to sessions that independently remain valid, unexpired and unrevoked and satisfy current account, permission and resource authorization; the system SHALL NOT restore a previously revoked or expired session. Existing logout, account deactivation, membership revocation and recovery semantics remain unchanged.
- **REQ-PROV-004 / REQ-ROUTE-002/003:** WHEN suspension commits, the system SHALL deny subsequent operational authorization against the current central organization state before any tenant database checkout; operations already authorized before that commit MAY finish under their existing transactional guarantees. The system SHALL NOT represent suspension or pool disposal as immediate cancellation of in-flight transactions or guaranteed instantaneous disposal of checked-out connections.

## 2. Domain TENANT — Tenant boundary and ownership

### REQ-TENANT-001 — MERGED into REQ-TENANT-002 — Control database content
- **EARS pattern:** Not applicable (inactive)
- **Status:** MERGED (identifier reserved)
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-TENANT-001`
- **Normative text (verbatim from `spec.md`):**

> **Status: MERGED into REQ-TENANT-002 (owner-approved simplification, 2026-11-04).** The identifier is reserved and SHALL NOT be reused. Its normative content and its scenarios (AC-TENANT-001.1) now live in `REQ-TENANT-002`; scenario identifiers are unchanged.

- **Acceptance scenarios:** none active (inactive requirement)
- **Decision / parameter markers:** none
- **Planned verification type (`spec.md` §8):** n/a (inactive)

### REQ-TENANT-002 — Control database and one independent operational database per tenant
- **EARS pattern:** Ubiquitous
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-TENANT-002`
- **Normative text (verbatim from `spec.md`):**

> The system SHALL keep organizations, identities, user accounts, tenant memberships, roles, permissions and tenant routing metadata in a single central PostgreSQL control database, and SHALL NOT store operational inventory, Unit, movement, consumption, activity, operational report data or the operational Unit-to-user assignments in it `[RESOLVED-C9]`. Further, the system SHALL store the operational data of each tenant (inventories, Units, transfers, consumption, activities, operational reports, tenant-scoped operational audit, and its own materials, categories, units of measure, operational references and Unit-to-user assignments `[RESOLVED-C9]`) in exactly one PostgreSQL database dedicated to that tenant, and SHALL NOT share operational tables between tenants nor use `tenant_id` columns or separate schemas inside a shared operational database as a substitute. One company constitutes one tenant; branches, Units and internal groupings of a company belong to the same tenant and are distinguished by permissions and assignments `[RESOLVED-C2]`. (Absorbs REQ-TENANT-001.)

- **Acceptance scenarios (defined in `spec.md`):** `AC-TENANT-002.1` Distinct database identities; `AC-TENANT-002.2` No tenant discriminator as isolation; `AC-TENANT-002.3` Catalogs are per tenant; `AC-TENANT-001.1` Control schema has no operational tables
- **Decision / parameter markers:** `[RESOLVED-C2]`, `[RESOLVED-C9]`
- **Planned verification type (`spec.md` §8):** PostgreSQL catalog inspection per database; overlapping-identifier API tests; in-place registration baseline comparison

### REQ-TENANT-003 — DEFERRED — Registry independent of physical placement
- **EARS pattern:** Not applicable (inactive)
- **Status:** DEFERRED (identifier reserved)
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-TENANT-003`
- **Normative text (verbatim from `spec.md`):**

> **Status: DEFERRED — not part of S01 (owner-approved simplification, 2026-11-04).** Relocating a tenant database to another instance is not needed for the current development environment; the registry already stores the database location, so no design closes the door. The identifier is reserved. Deferred text kept for the future change that revives it: «The system SHALL identify each tenant in the control database by a stable tenant identity independent of the physical location of its database, so that relocating a tenant database requires only an authorized registry update. [former scenario AC-TENANT-003.1 deferred]»

- **Acceptance scenarios:** none active (inactive requirement)
- **Decision / parameter markers:** none
- **Planned verification type (`spec.md` §8):** n/a (inactive)

### REQ-TENANT-004 — No cross-tenant operational operations
- **EARS pattern:** Unwanted behavior
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-TENANT-004`
- **Normative text (verbatim from `spec.md`):**

> IF an operation would read or write operational data of more than one tenant (including stock transfer, cross-database join or distributed transaction), THEN the system SHALL reject it with a deterministic authorization or validation error and SHALL leave all tenant databases unchanged.

- **Acceptance scenarios (defined in `spec.md`):** `AC-TENANT-004.1` Cross-tenant transfer rejected
- **Decision / parameter markers:** none
- **Planned verification type (`spec.md` §8):** PostgreSQL catalog inspection per database; overlapping-identifier API tests; in-place registration baseline comparison

### REQ-TENANT-005 — Tenant-aware uniqueness
- **EARS pattern:** Ubiquitous
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-TENANT-005`
- **Normative text (verbatim from `spec.md`):**

> The system SHALL evaluate uniqueness of folios, material codes, section names, Unit names and similar operational identifiers within the owning tenant database, and SHALL enforce uniqueness of login identifiers (username or corporate e-mail) globally in the central control database `[RESOLVED-C22]`, so that identical operational identifiers in two tenants never produce an ambiguous lookup or record leakage and a login identifier always resolves to exactly one account.

- **Acceptance scenarios (defined in `spec.md`):** `AC-TENANT-005.1` Overlapping identifiers; `AC-TENANT-005.2` Global login identifier uniqueness
- **Decision / parameter markers:** `[RESOLVED-C22]`
- **Planned verification type (`spec.md` §8):** PostgreSQL catalog inspection per database; overlapping-identifier API tests; in-place registration baseline comparison

### REQ-TENANT-006 — Legacy database becomes Tenant #1 in place
- **EARS pattern:** Event-driven
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-TENANT-006`
- **Normative text (verbatim from `spec.md`):**

> WHEN the legacy database `p2` is adopted under this change, the system SHALL register it in the control database as the operational database of Tenant #1, the organization **DMS-Telecom** `[RESOLVED-C2]` (technical tenant name and registry key: `[PLAN-P22]`), without copying, truncating, renaming or rewriting its operational rows, subject to the migration safeguards of REQ-MIGR-006 and REQ-MIGR-009.

- **Acceptance scenarios (defined in `spec.md`):** `AC-TENANT-006.1` In-place registration preserves data
- **Decision / parameter markers:** `[PLAN-P22]`, `[RESOLVED-C2]`
- **Planned verification type (`spec.md` §8):** PostgreSQL catalog inspection per database; overlapping-identifier API tests; in-place registration baseline comparison

### REQ-TENANT-007 — Ambiguous ownership halts
- **EARS pattern:** Unwanted behavior
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-TENANT-007`
- **Normative text (verbatim from `spec.md`):**

> IF a legacy record cannot be attributed to a tenant with evidence, THEN the system SHALL stop the affected migration step, SHALL NOT assign the record implicitly, and SHALL report the record for an owner decision.

- **Acceptance scenarios (defined in `spec.md`):** `AC-TENANT-007.1` Unmappable record
- **Decision / parameter markers:** none
- **Planned verification type (`spec.md` §8):** PostgreSQL catalog inspection per database; overlapping-identifier API tests; in-place registration baseline comparison

### REQ-TENANT-008 — One organization per operational account
- **EARS pattern:** Ubiquitous (secondary clause: Unwanted behavior)
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-TENANT-008`
- **Normative text (verbatim from `spec.md`):**

> The system SHALL bind each operational user account to exactly one organization and SHALL keep Administrador de Plataforma identities separate from operational accounts `[RESOLVED-C4]`; IF an operation would add a second organization membership to an operational account, THEN the system SHALL reject it and leave memberships unchanged.

- **Acceptance scenarios (defined in `spec.md`):** `AC-TENANT-008.1` Second membership rejected
- **Decision / parameter markers:** `[RESOLVED-C4]`
- **Planned verification type (`spec.md` §8):** PostgreSQL catalog inspection per database; overlapping-identifier API tests; in-place registration baseline comparison

## 3. Domain AUTHN — Authentication, sessions, MFA

### REQ-AUTHN-001 — Server-side credential verification
- **EARS pattern:** Event-driven
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-AUTHN-001`
- **Normative text (verbatim from `spec.md`):**

> WHEN a user submits credentials, the system SHALL verify them against the control database on the server, SHALL resolve the account's single authorized organization from its membership `[RESOLVED-C22]`, and SHALL NOT open any tenant operational database connection before verification and tenant authorization succeed. The login request SHALL NOT carry an organization selection.

- **Acceptance scenarios (defined in `spec.md`):** `AC-AUTHN-001.1` Valid login; `AC-AUTHN-001.2` No tenant access before success
- **Decision / parameter markers:** `[RESOLVED-C22]`
- **Planned verification type (`spec.md` §8):** API tests (login, failure, session, logout, revoke, spoofing, recovery); log/response/DB inspection; MFA step-up tests; startup configuration tests

### REQ-AUTHN-002 — Credential storage
- **EARS pattern:** Ubiquitous
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-AUTHN-002`
- **Normative text (verbatim from `spec.md`):**

> The system SHALL store passwords only as Argon2id hashes `[RESOLVED-C5]` (parameters: `[PLAN-P04]`), SHALL operate local username-and-password authentication that requires no external service, and SHALL NOT store, log, return or transmit passwords in clear text.

- **Acceptance scenarios (defined in `spec.md`):** `AC-AUTHN-002.1` No clear text
- **Decision / parameter markers:** `[PLAN-P04]`, `[RESOLVED-C5]`
- **Planned verification type (`spec.md` §8):** API tests (login, failure, session, logout, revoke, spoofing, recovery); log/response/DB inspection; MFA step-up tests; startup configuration tests

### REQ-AUTHN-003 — Failed login handling and abuse protection
- **EARS pattern:** Unwanted behavior
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-AUTHN-003`
- **Normative text (verbatim from `spec.md`):**

> IF credentials are invalid, the account is inactive or locked, or repeated failed login or TOTP attempts or an excessive request rate are detected for an account, source or challenge, THEN the system SHALL return a generic failure that does not disclose which condition applied or whether the account exists, SHALL record an audit event, and SHALL throttle or lock further attempts per `[PLAN-P03]` `[RESOLVED-C5]` `[RESOLVED-C6]`. (Absorbs REQ-AUTHN-013.)

- **Acceptance scenarios (defined in `spec.md`):** `AC-AUTHN-003.1` Indistinguishable failures; `AC-AUTHN-013.1` Throttling engages
- **Decision / parameter markers:** `[PLAN-P03]`, `[RESOLVED-C5]`, `[RESOLVED-C6]`
- **Planned verification type (`spec.md` §8):** API tests (login, failure, session, logout, revoke, spoofing, recovery); log/response/DB inspection; MFA step-up tests; startup configuration tests

### REQ-AUTHN-004 — Server-authoritative session and persistent-session preference
- **EARS pattern:** Ubiquitous (secondary clause: Option-driven)
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-AUTHN-004`
- **Normative text (verbatim from `spec.md`):**

> The system SHALL issue, expire, renew and revoke opaque sessions exclusively on the server `[RESOLVED-C5]`; a normal session SHALL expire after 30 minutes of inactivity or 8 hours of absolute duration, whichever occurs first; WHERE the user selects «Mantener sesión iniciada», the session SHALL be persistent and expire after 12 hours of inactivity or 7 days of absolute duration, whichever occurs first, SHALL remain revocable at any moment, and the preference SHALL NOT disable any security control; the session credential SHALL travel only in a `HttpOnly` cookie, marked `Secure` over HTTPS, with the `SameSite` attribute and development/LAN policy defined in `[PLAN-P01]`; sessions SHALL be protected against fixation and unauthorized replay; the system SHALL NOT keep the session credential or any security state in browser `localStorage` or `sessionStorage`; expiry SHALL be verified on the server on every request. (Absorbs REQ-AUTHN-005; scenario `AC-AUTHN-004.2` retired as redundant with `AC-AUTHN-004.3`, identifier reserved.)

- **Acceptance scenarios (defined in `spec.md`):** `AC-AUTHN-004.1` Session identifier rotation; `AC-AUTHN-004.3` Normal session lifetimes; `AC-AUTHN-004.4` Cookie attributes; `AC-AUTHN-005.1` Bounded persistence; `AC-AUTHN-005.2` Persistent inactivity
- **Decision / parameter markers:** `[PLAN-P01]`, `[RESOLVED-C5]`
- **Planned verification type (`spec.md` §8):** API tests (login, failure, session, logout, revoke, spoofing, recovery); log/response/DB inspection; MFA step-up tests; startup configuration tests

### REQ-AUTHN-005 — MERGED into REQ-AUTHN-004 — Persistent session preference
- **EARS pattern:** Not applicable (inactive)
- **Status:** MERGED (identifier reserved)
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-AUTHN-005`
- **Normative text (verbatim from `spec.md`):**

> **Status: MERGED into REQ-AUTHN-004 (owner-approved simplification, 2026-11-04).** The identifier is reserved and SHALL NOT be reused. Its normative content and its scenarios (AC-AUTHN-005.1, AC-AUTHN-005.2) now live in `REQ-AUTHN-004`; scenario identifiers are unchanged.

- **Acceptance scenarios:** none active (inactive requirement)
- **Decision / parameter markers:** none
- **Planned verification type (`spec.md` §8):** n/a (inactive)

### REQ-AUTHN-006 — Logout, deactivation and revocation
- **EARS pattern:** Event-driven
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-AUTHN-006`
- **Normative text (verbatim from `spec.md`):**

> WHEN a user logs out, an account is deactivated, or its tenant membership is revoked, the system SHALL invalidate the affected sessions on the server immediately — every subsequent request of those sessions SHALL be rejected `[RESOLVED-C5]` — and SHALL NOT honor stale roles or permissions afterwards. (Absorbs REQ-AUTHN-007.)

- **Acceptance scenarios (defined in `spec.md`):** `AC-AUTHN-006.1` Replay after logout; `AC-AUTHN-007.1` Deactivated account
- **Decision / parameter markers:** `[RESOLVED-C5]`
- **Planned verification type (`spec.md` §8):** API tests (login, failure, session, logout, revoke, spoofing, recovery); log/response/DB inspection; MFA step-up tests; startup configuration tests

### REQ-AUTHN-007 — MERGED into REQ-AUTHN-006 — Deactivation and revocation
- **EARS pattern:** Not applicable (inactive)
- **Status:** MERGED (identifier reserved)
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-AUTHN-007`
- **Normative text (verbatim from `spec.md`):**

> **Status: MERGED into REQ-AUTHN-006 (owner-approved simplification, 2026-11-04).** The identifier is reserved and SHALL NOT be reused. Its normative content and its scenarios (AC-AUTHN-007.1) now live in `REQ-AUTHN-006`; scenario identifiers are unchanged.

- **Acceptance scenarios:** none active (inactive requirement)
- **Decision / parameter markers:** none
- **Planned verification type (`spec.md` §8):** n/a (inactive)

### REQ-AUTHN-008 — Identity only from authentication
- **EARS pattern:** Ubiquitous
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-AUTHN-008`
- **Normative text (verbatim from `spec.md`):**

> The system SHALL derive the acting identity solely from an authenticated session, and, before Season S01 can be accepted, SHALL have withdrawn `X-Actor` (and any client-supplied identity value) as a source of identity on every route, leaving no alternative path to impersonate an identity `[RESOLVED-C19]`; the transition steps that keep operation compatible until that point are `[PLAN-P19]`.

- **Acceptance scenarios (defined in `spec.md`):** `AC-AUTHN-008.1` Header spoofing; `AC-AUTHN-008.2` Unauthenticated request
- **Decision / parameter markers:** `[PLAN-P19]`, `[RESOLVED-C19]`
- **Planned verification type (`spec.md` §8):** API tests (login, failure, session, logout, revoke, spoofing, recovery); log/response/DB inspection; MFA step-up tests; startup configuration tests

### REQ-AUTHN-009 — MFA at privilege boundary
- **EARS pattern:** Event-driven
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-AUTHN-009`
- **Normative text (verbatim from `spec.md`):**

> WHEN a principal requests an operation designated as privileged — at minimum user administration, permission changes, tenant provisioning, administrative access elevation and critical configuration `[RESOLVED-C6]`; the complete list follows the approved permission matrix `[RESOLVED-P09]` — the system SHALL require offline TOTP verification before executing it, SHALL grant an administrative elevation of five minutes after a successful verification, SHALL use the standard 30-second TOTP interval with a limited, justified clock tolerance `[PLAN-P05]`, SHALL reject reuse of an already accepted code, and SHALL stop a challenge after five failed attempts.

- **Acceptance scenarios (defined in `spec.md`):** `AC-AUTHN-009.1` Step-up required; `AC-AUTHN-009.2` Valid elevation; `AC-AUTHN-009.3` Code reuse; `AC-AUTHN-009.4` Five failed attempts
- **Decision / parameter markers:** `[PLAN-P05]`, `[RESOLVED-C6]`, `[RESOLVED-P09]`
- **Planned verification type (`spec.md` §8):** API tests (login, failure, session, logout, revoke, spoofing, recovery); log/response/DB inspection; MFA step-up tests; startup configuration tests

### REQ-AUTHN-010 — Secret management and confidentiality
- **EARS pattern:** Ubiquitous
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-AUTHN-010`
- **Normative text (verbatim from `spec.md`):**

> The system SHALL obtain database credentials, signing keys and the MFA encryption key from the runtime secret mechanism approved in `[PLAN-P14]`, SHALL NOT commit them to the repository, SHALL refuse to start in a production configuration when the MFA encryption key is absent instead of generating an ephemeral per-process key, and SHALL NOT expose connection strings, database credentials or registry secrets in API responses, HTML, logs, error bodies, telemetry or commits. (Absorbs REQ-ROUTE-006.)

- **Acceptance scenarios (defined in `spec.md`):** `AC-AUTHN-010.1` Missing production key; `AC-ROUTE-006.1` Error bodies clean
- **Decision / parameter markers:** `[PLAN-P14]`
- **Planned verification type (`spec.md` §8):** API tests (login, failure, session, logout, revoke, spoofing, recovery); log/response/DB inspection; MFA step-up tests; startup configuration tests

### REQ-AUTHN-011 — Demo isolation and first administrator
- **EARS pattern:** Option-driven
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-AUTHN-011`
- **Normative text (verbatim from `spec.md`):**

> WHERE a demo or training environment is enabled, the system SHALL confine demo profiles and demo credentials to that isolated development/test environment, and the production build SHALL contain no demo account, default credential or default password; the first Administrador de Plataforma SHALL be created only through the protected local CLI bootstrap `[RESOLVED-C15]`, which sets secure credentials, enrolls TOTP, refuses to run again without authorization, and records an audit event (recovery and restrictions: `[PLAN-P17]`).

- **Acceptance scenarios (defined in `spec.md`):** `AC-AUTHN-011.1` Production has no demo identities; `AC-AUTHN-011.2` Bootstrap cannot be repeated
- **Decision / parameter markers:** `[PLAN-P17]`, `[RESOLVED-C15]`
- **Planned verification type (`spec.md` §8):** API tests (login, failure, session, logout, revoke, spoofing, recovery); log/response/DB inspection; MFA step-up tests; startup configuration tests

### REQ-AUTHN-012 — CSRF protection
- **EARS pattern:** Ubiquitous
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-AUTHN-012`
- **Normative text (verbatim from `spec.md`):**

> The system SHALL protect every state-changing request authenticated by a session cookie against cross-site request forgery with the scheme defined in `[PLAN-P02]` `[RESOLVED-C5]`, and SHALL reject such a request that lacks a valid proof.

- **Acceptance scenarios (defined in `spec.md`):** `AC-AUTHN-012.1` Forged cross-site request
- **Decision / parameter markers:** `[PLAN-P02]`, `[RESOLVED-C5]`
- **Planned verification type (`spec.md` §8):** API tests (login, failure, session, logout, revoke, spoofing, recovery); log/response/DB inspection; MFA step-up tests; startup configuration tests

### REQ-AUTHN-013 — MERGED into REQ-AUTHN-003 — Abuse protection for authentication
- **EARS pattern:** Not applicable (inactive)
- **Status:** MERGED (identifier reserved)
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-AUTHN-013`
- **Normative text (verbatim from `spec.md`):**

> **Status: MERGED into REQ-AUTHN-003 (owner-approved simplification, 2026-11-04).** The identifier is reserved and SHALL NOT be reused. Its normative content and its scenarios (AC-AUTHN-013.1) now live in `REQ-AUTHN-003`; scenario identifiers are unchanged.

- **Acceptance scenarios:** none active (inactive requirement)
- **Decision / parameter markers:** none
- **Planned verification type (`spec.md` §8):** n/a (inactive)

### REQ-AUTHN-014 — TOTP secret protection and exceptional administrative recovery
- **EARS pattern:** Ubiquitous
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-AUTHN-014`
- **Normative text (verbatim from `spec.md`):**

> The system SHALL store each TOTP secret only in encrypted form under a key obtained per REQ-AUTHN-010 and SHALL NOT return it after enrollment `[RESOLVED-C6]`. The system SHALL provide one exceptional recovery procedure for an enrolled administrative account (Administrador de Organización or Administrador de Plataforma) that lost its password or TOTP, available only through the protected local CLI operated by the infrastructure operator — a privileged infrastructure identity `[RESOLVED-Q6]`. The procedure SHALL require the local authorization defined in `[PLAN-P17]`, SHALL revoke all sessions of the account and invalidate its current password and TOTP enrollment, SHALL require a new password and a new TOTP enrollment set through the CLI before any privileged use, SHALL record an audit event identifying the operator and the target account without recording any secret, and SHALL NOT depend on e-mail, any external service or any single administrator account. The procedure SHALL NOT be initiable, redeemable or observable through any web interface or by the Administrador de Plataforma role, and SHALL NOT give that role a session as, or operational access to, the recovered account. (Absorbs REQ-AUTHN-015, simplified by decision Q6/D-026.)

- **Acceptance scenarios (defined in `spec.md`):** `AC-AUTHN-014.1` Secret never exposed; `AC-AUTHN-014.2` CLI recovery revokes and re-enrolls; `AC-AUTHN-014.3` No web or platform path
- **Decision / parameter markers:** `[PLAN-P17]`, `[RESOLVED-C6]`, `[RESOLVED-Q6]`
- **Planned verification type (`spec.md` §8):** API tests (login, failure, session, logout, revoke, spoofing, recovery); log/response/DB inspection; MFA step-up tests; startup configuration tests

### REQ-AUTHN-015 — MERGED into REQ-AUTHN-014 — Administrative recovery of an Administrador de Organización
- **EARS pattern:** Not applicable (inactive)
- **Status:** MERGED (identifier reserved)
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-AUTHN-015`
- **Normative text (verbatim from `spec.md`):**

> **Status: MERGED into REQ-AUTHN-014 (owner-approved simplification, 2026-11-04).** The identifier is reserved and SHALL NOT be reused. Its normative content and its scenarios (replaced by AC-AUTHN-014.2 and AC-AUTHN-014.3; AC-AUTHN-015.1..5 are retired, not reused) now live in `REQ-AUTHN-014`; scenario identifiers are unchanged. The earlier PA-initiated, panel-redeemable single-use authorization was withdrawn by the owner on 2026-11-04 in favor of the local CLI.

- **Acceptance scenarios:** none active (inactive requirement)
- **Decision / parameter markers:** none
- **Planned verification type (`spec.md` §8):** n/a (inactive)

## 4. Domain RBAC — Roles, permissions, resource scope, administration

### REQ-RBAC-001 — Distinct business roles
- **EARS pattern:** Ubiquitous
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-RBAC-001`
- **Normative text (verbatim from `spec.md`):**

> The system SHALL support the distinct roles Administrador de Plataforma, Administrador de Organización (UI label «Administrador»), Supervisor Zonal and Técnico Cuadrilla `[RESOLVED-C7]`, each with the permission set defined in the approved matrix `[RESOLVED-P09]` and configurable only within the constitutional limits; a role's behavior SHALL NOT be inferred from its UI label or navigation visibility.

- **Acceptance scenarios (defined in `spec.md`):** `AC-RBAC-001.1` Role effect is server-side
- **Decision / parameter markers:** `[RESOLVED-C7]`, `[RESOLVED-P09]`
- **Planned verification type (`spec.md` §8):** Matrix-driven API tests; route-inventory test; ledger-immutability tests; audit-event assertions; legacy access parity report

### REQ-RBAC-002 — Module actions and domain actions
- **EARS pattern:** Ubiquitous
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-RBAC-002`
- **Normative text (verbatim from `spec.md`):**

> The system SHALL authorize each request against the principal's role, the tenant, the module action (Ver, Crear, Editar, Eliminar) and any domain-specific action (the set and the initial matrix are defined in `[RESOLVED-P09]` — Annex A-v4, approved by the owner on 2026-11-04 —, including stock adjustment, `valor_unitario` edit, movement cancellation, export, confirmation and permission modification).

- **Acceptance scenarios (defined in `spec.md`):** `AC-RBAC-002.1` Action matrix enforced
- **Decision / parameter markers:** `[RESOLVED-P09]`
- **Planned verification type (`spec.md` §8):** Matrix-driven API tests; route-inventory test; ledger-immutability tests; audit-event assertions; legacy access parity report

### REQ-RBAC-003 — «Eliminar» never removes immutable records
- **EARS pattern:** Ubiquitous
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-RBAC-003`
- **Normative text (verbatim from `spec.md`):**

> The system SHALL NOT interpret the «Eliminar» permission as authorization to physically delete or mutate ledger, movement, acta, folio or audit records.

- **Acceptance scenarios (defined in `spec.md`):** `AC-RBAC-003.1` Ledger remains append-only
- **Decision / parameter markers:** none
- **Planned verification type (`spec.md` §8):** Matrix-driven API tests; route-inventory test; ledger-immutability tests; audit-event assertions; legacy access parity report

### REQ-RBAC-004 — Resource scope
- **EARS pattern:** Ubiquitous
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-RBAC-004`
- **Normative text (verbatim from `spec.md`):**

> The system SHALL enforce resource scope on read, write, search and export operations: the tenant always; and, for Supervisor Zonal and Técnico Cuadrilla, the Units explicitly assigned to the account `[RESOLVED-C7]`. A Zone entity is not required in S01, and no permission configuration SHALL widen a Supervisor Zonal's or Técnico's access beyond their assigned Units and authorized resources. For transfers and returns (`TEAMS`/`DEVOL`) the backend SHALL authorize the operation type, origin, destination and scope `[RESOLVED-Q2]`: the General/FO side belongs to the account's own tenant and the Unit side to an assigned Unit; a Supervisor Zonal may execute them only when granted the permission, a Técnico Cuadrilla never in S01; the permission authorizes only the transactional operation and grants no direct write on General/FO; every stock mutation continues through the PostgreSQL transactional functions and keeps the stock invariants. The legacy section-scope concept (`actor_almacen_scopes`) is not carried into the S01 role model.

- **Acceptance scenarios (defined in `spec.md`):** `AC-RBAC-004.1` Unit scope; `AC-RBAC-004.2` Configuration cannot widen scope; `AC-RBAC-004.3` Transfers by scope
- **Decision / parameter markers:** `[RESOLVED-C7]`, `[RESOLVED-Q2]`
- **Planned verification type (`spec.md` §8):** Matrix-driven API tests; route-inventory test; ledger-immutability tests; audit-event assertions; legacy access parity report

### REQ-RBAC-005 — Organization administrator is not platform administrator
- **EARS pattern:** Ubiquitous
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-RBAC-005`
- **Normative text (verbatim from `spec.md`):**

> The system SHALL NOT grant an Administrador de Organización any access to another tenant or any platform capability, and SHALL keep organization management, provisioning and central audit exclusively in the separate Administrador de Plataforma identity class `[RESOLVED-C4]`.

- **Acceptance scenarios (defined in `spec.md`):** `AC-RBAC-005.1` No lateral admin power
- **Decision / parameter markers:** `[RESOLVED-C4]`
- **Planned verification type (`spec.md` §8):** Matrix-driven API tests; route-inventory test; ledger-immutability tests; audit-event assertions; legacy access parity report

### REQ-RBAC-006 — Default deny on all routes
- **EARS pattern:** Ubiquitous
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-RBAC-006`
- **Normative text (verbatim from `spec.md`):**

> The system SHALL apply server-side authentication and authorization by default to every API endpoint, report download, internal service boundary and background job, including routes that today accept any well-formed `X-Actor` (`GET /equipos`, `GET /movimientos`, `GET /fibra`, `/catalogo*`, `/inventario/secciones*`), and SHALL expose publicly only the minimal endpoints listed in `[PLAN-P10]` (initial authentication and technical checks that disclose no sensitive information) `[RESOLVED-C8]`; visibility of Inventario General and Inventario FO SHALL be governed by the «Ver» permission, and the roles that hold it follow the approved matrix `[RESOLVED-P09]`.

- **Acceptance scenarios (defined in `spec.md`):** `AC-RBAC-006.1` Route inventory; `AC-RBAC-006.2` «Ver» governs General and FO
- **Decision / parameter markers:** `[PLAN-P10]`, `[RESOLVED-C8]`, `[RESOLVED-P09]`
- **Planned verification type (`spec.md` §8):** Matrix-driven API tests; route-inventory test; ledger-immutability tests; audit-event assertions; legacy access parity report

### REQ-RBAC-007 — Users administration
- **EARS pattern:** Event-driven
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-RBAC-007`
- **Normative text (verbatim from `spec.md`):**

> WHEN an authorized principal creates, edits, activates, deactivates a user, or assigns roles and Units, the system SHALL keep accounts, roles and memberships in the control database and the operational Unit-to-user assignments in the tenant database, linked by stable identifiers validated by the backend without cross-database foreign keys `[RESOLVED-C9]` (identifier scheme: `[PLAN-P11]`), SHALL require MFA per REQ-AUTHN-009, and SHALL record an immutable audit event with actor, tenant, affected account, timestamp, result and correlation identifier.

- **Acceptance scenarios (defined in `spec.md`):** `AC-RBAC-007.1` Audited user lifecycle
- **Decision / parameter markers:** `[PLAN-P11]`, `[RESOLVED-C9]`
- **Planned verification type (`spec.md` §8):** Matrix-driven API tests; route-inventory test; ledger-immutability tests; audit-event assertions; legacy access parity report

### REQ-RBAC-008 — Permissions administration without self-escalation
- **EARS pattern:** Event-driven
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-RBAC-008`
- **Normative text (verbatim from `spec.md`):**

> WHEN an authorized principal inspects or edits the role/permission matrix, the system SHALL apply the change only within that principal's own authority, SHALL deny any change that would raise the principal's own privileges or grant a privilege the principal does not hold or that exceeds the constitutional limits `[RESOLVED-C7]`, and SHALL audit every change.

- **Acceptance scenarios (defined in `spec.md`):** `AC-RBAC-008.1` Self-escalation denied
- **Decision / parameter markers:** `[RESOLVED-C7]`
- **Planned verification type (`spec.md` §8):** Matrix-driven API tests; route-inventory test; ledger-immutability tests; audit-event assertions; legacy access parity report

### REQ-RBAC-009 — Authorization audit coverage
- **EARS pattern:** Ubiquitous
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-RBAC-009`
- **Normative text (verbatim from `spec.md`):**

> The system SHALL record in the central control database, as immutable audit evidence, authentication successes and failures, MFA and elevation events, sessions, identity administration, role/permission/membership changes, provisioning, denied sensitive actions and organizational-context changes where they occur, each with actor, tenant where applicable, affected resources, timestamp, result and correlation context; the operational events (inventories, transfers, consumption, adjustments, activities) SHALL be recorded in each tenant's own database `[RESOLVED-C20]`. The Administrador de Plataforma SHALL be able to query the central audit; the Administrador de Organización SHALL be able to query only the events of its own organization through filtered, authorized queries; no event of another tenant and no administrative secret SHALL be exposed; the ledgers SHALL be protected against unauthorized modification or deletion (mechanism: `[PLAN-P20]`). Provisioning, activation, suspension, failure, retry and registry changes and the technical results of the post-provisioning verification SHALL be audited the same way; the resolved tenant identity and a correlation identifier SHALL be attached to audit and structured telemetry events without exposing secrets or unnecessary personal data. Audit failures SHALL NOT silently drop the event. (Absorbs REQ-PROV-008 and REQ-ROUTE-008.)

- **Acceptance scenarios (defined in `spec.md`):** `AC-RBAC-009.1` Denial recorded; `AC-RBAC-009.2` Organization audit is filtered; `AC-RBAC-009.3` Platform audit access; `AC-PROV-008.1` Trail exists; `AC-ROUTE-008.1` Correlated events
- **Decision / parameter markers:** `[PLAN-P20]`, `[RESOLVED-C20]`
- **Planned verification type (`spec.md` §8):** Matrix-driven API tests; route-inventory test; ledger-immutability tests; audit-event assertions; legacy access parity report

### REQ-RBAC-010 — Preservation of existing access rules
- **EARS pattern:** Ubiquitous
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-RBAC-010`
- **Normative text (verbatim from `spec.md`):**

> The system SHALL map the existing access semantics (administrators, section scopes, Unit membership) to the new roles and assignments without silently widening or narrowing any principal's effective access, and SHALL document every intended difference as an approved decision `[RESOLVED-P09]`, `[PLAN-P10]`, `[PLAN-P12]`.

- **Acceptance scenarios (defined in `spec.md`):** `AC-RBAC-010.1` Access parity report
- **Decision / parameter markers:** `[PLAN-P10]`, `[PLAN-P12]`, `[RESOLVED-P09]`
- **Planned verification type (`spec.md` §8):** Matrix-driven API tests; route-inventory test; ledger-immutability tests; audit-event assertions; legacy access parity report

### REQ-RBAC-011 — Existing routes preserved
- **EARS pattern:** Ubiquitous
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-RBAC-011`
- **Normative text (verbatim from `spec.md`):**

> The system SHALL apply authentication, tenant and Unit authorization to every existing read, write, search, export and administrative route while preserving existing payload contracts, error semantics and PostgreSQL stock functions, except for changes recorded in approved decisions (including `[RESOLVED-C8]`, `[RESOLVED-C19]`).

- **Acceptance scenarios (defined in `spec.md`):** `AC-RBAC-011.1` Contract diff
- **Decision / parameter markers:** `[RESOLVED-C19]`, `[RESOLVED-C8]`
- **Planned verification type (`spec.md` §8):** Matrix-driven API tests; route-inventory test; ledger-immutability tests; audit-event assertions; legacy access parity report

### REQ-RBAC-012 — Platform administrator has no operational-data access
- **EARS pattern:** Ubiquitous
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-RBAC-012`
- **Normative text (verbatim from `spec.md`):**

> The system SHALL NOT grant an Administrador de Plataforma access to a tenant's inventory or other operational data by virtue of that role, and SHALL limit the role to organization administration, provisioning and maintenance, and the authorized central security audit `[RESOLVED-C4]` `[RESOLVED-C7]`.

- **Acceptance scenarios (defined in `spec.md`):** `AC-RBAC-012.1` No automatic operational access
- **Decision / parameter markers:** `[RESOLVED-C4]`, `[RESOLVED-C7]`
- **Planned verification type (`spec.md` §8):** Matrix-driven API tests; route-inventory test; ledger-immutability tests; audit-event assertions; legacy access parity report

## 5. Domain ROUTE — Tenant resolution and connections

### REQ-ROUTE-001 — Server-side tenant resolution
- **EARS pattern:** Event-driven
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-ROUTE-001`
- **Normative text (verbatim from `spec.md`):**

> WHEN a request is authenticated, the system SHALL resolve the tenant database exclusively from the single organization membership of the principal held in the control database, and SHALL NOT accept a database name, URL, schema, credential or tenant identifier supplied by the client as a routing instruction.

- **Acceptance scenarios (defined in `spec.md`):** `AC-ROUTE-001.1` Forged selectors ignored or denied
- **Decision / parameter markers:** none
- **Planned verification type (`spec.md` §8):** Forgery matrix; concurrency and pooled-reuse tests; fault injection (control/tenant outage); secret-leak scans

### REQ-ROUTE-002 — Deny-by-default registry and fail-closed routing
- **EARS pattern:** Ubiquitous (secondary clause: Unwanted behavior)
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-ROUTE-002`
- **Normative text (verbatim from `spec.md`):**

> The system SHALL route only to tenant databases that are registered in the control database in an ACTIVE state, and SHALL deny routing to any tenant that is unregistered, not ACTIVE (including PENDING_ADMIN_ACTIVATION and PROVISIONING), suspended, failed or incompletely provisioned. IF the control database is unavailable, the tenant mapping is missing or ambiguous, the tenant database is unreachable, or authorization has expired, THEN the system SHALL deny the request with a safe authorization or service-unavailable response and SHALL NOT fall back to a default tenant or to any other database. (Absorbs REQ-ROUTE-004.)

- **Acceptance scenarios (defined in `spec.md`):** `AC-ROUTE-002.1` Non-active tenant; `AC-ROUTE-004.1` Control outage; `AC-ROUTE-004.2` Missing mapping
- **Decision / parameter markers:** none
- **Planned verification type (`spec.md` §8):** Forgery matrix; concurrency and pooled-reuse tests; fault injection (control/tenant outage); secret-leak scans

### REQ-ROUTE-003 — Request-scoped session isolation, pools and credential rotation
- **EARS pattern:** Ubiquitous
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-ROUTE-003`
- **Normative text (verbatim from `spec.md`):**

> The system SHALL bind each operational connection and ORM session to exactly one tenant and one request/unit of work, and SHALL NOT reuse a connection, session, cache entry or tenant context of one tenant for another request or tenant, including under pooling and concurrency. The system SHALL maintain a separate connection pool per tenant database with a per-tenant limit and a global limit and release idle connections `[RESOLVED-C11]` (numeric limits: `[PLAN-P13]`), SHALL support credential rotation without leaking tenant context, and SHALL release or refresh cached engines and pools when a tenant's registry entry, credential or state changes. (Absorbs REQ-ROUTE-007 and REQ-ROUTE-010.)

- **Acceptance scenarios (defined in `spec.md`):** `AC-ROUTE-003.1` Concurrent A/B requests; `AC-ROUTE-003.2` Sequential pooled reuse; `AC-ROUTE-007.1` State change invalidates routing; `AC-ROUTE-010.1` Limits hold under load
- **Decision / parameter markers:** `[PLAN-P13]`, `[RESOLVED-C11]`
- **Planned verification type (`spec.md` §8):** Forgery matrix; concurrency and pooled-reuse tests; fault injection (control/tenant outage); secret-leak scans

### REQ-ROUTE-004 — MERGED into REQ-ROUTE-002 — Fail closed
- **EARS pattern:** Not applicable (inactive)
- **Status:** MERGED (identifier reserved)
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-ROUTE-004`
- **Normative text (verbatim from `spec.md`):**

> **Status: MERGED into REQ-ROUTE-002 (owner-approved simplification, 2026-11-04).** The identifier is reserved and SHALL NOT be reused. Its normative content and its scenarios (AC-ROUTE-004.1, AC-ROUTE-004.2) now live in `REQ-ROUTE-002`; scenario identifiers are unchanged.

- **Acceptance scenarios:** none active (inactive requirement)
- **Decision / parameter markers:** none
- **Planned verification type (`spec.md` §8):** n/a (inactive)

### REQ-ROUTE-005 — RETIRED — Authenticated tenant switch
- **EARS pattern:** Not applicable (inactive)
- **Status:** RETIRED (identifier reserved)
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-ROUTE-005`
- **Normative text (verbatim from `spec.md`):**

> **Status: RETIRED (owner decision C21, 2026-11-04). The identifier is reserved and SHALL NOT be reused (Constitution §1.5).** The original text ("WHEN a principal with several memberships switches organization …") presupposed several memberships per account. Under C4 and C21 every operational account belongs to exactly one organization and the header shows the organization as a read-only indicator (REQ-UI-002); no tenant switching exists for operational accounts, and the Administrador de Plataforma has no operational context to switch (REQ-RBAC-012). Retired scenarios (IDs reserved, not reused): `AC-ROUTE-005.1`, `AC-ROUTE-005.2`. Not-applicable behavior is guarded by AC-TENANT-008.1 and AC-ROUTE-001.1.

- **Acceptance scenarios:** none active (inactive requirement)
- **Decision / parameter markers:** none
- **Planned verification type (`spec.md` §8):** n/a (inactive)

### REQ-ROUTE-006 — MERGED into REQ-AUTHN-010 — Secret confidentiality
- **EARS pattern:** Not applicable (inactive)
- **Status:** MERGED (identifier reserved)
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-ROUTE-006`
- **Normative text (verbatim from `spec.md`):**

> **Status: MERGED into REQ-AUTHN-010 (owner-approved simplification, 2026-11-04).** The identifier is reserved and SHALL NOT be reused. Its normative content and its scenarios (AC-ROUTE-006.1) now live in `REQ-AUTHN-010`; scenario identifiers are unchanged.

- **Acceptance scenarios:** none active (inactive requirement)
- **Decision / parameter markers:** none
- **Planned verification type (`spec.md` §8):** n/a (inactive)

### REQ-ROUTE-007 — MERGED into REQ-ROUTE-003 — Credential rotation and routing invalidation
- **EARS pattern:** Not applicable (inactive)
- **Status:** MERGED (identifier reserved)
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-ROUTE-007`
- **Normative text (verbatim from `spec.md`):**

> **Status: MERGED into REQ-ROUTE-003 (owner-approved simplification, 2026-11-04).** The identifier is reserved and SHALL NOT be reused. Its normative content and its scenarios (AC-ROUTE-007.1) now live in `REQ-ROUTE-003`; scenario identifiers are unchanged.

- **Acceptance scenarios:** none active (inactive requirement)
- **Decision / parameter markers:** none
- **Planned verification type (`spec.md` §8):** n/a (inactive)

### REQ-ROUTE-008 — MERGED into REQ-RBAC-009 — Tenant context in telemetry
- **EARS pattern:** Not applicable (inactive)
- **Status:** MERGED (identifier reserved)
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-ROUTE-008`
- **Normative text (verbatim from `spec.md`):**

> **Status: MERGED into REQ-RBAC-009 (owner-approved simplification, 2026-11-04).** The identifier is reserved and SHALL NOT be reused. Its normative content and its scenarios (AC-ROUTE-008.1) now live in `REQ-RBAC-009`; scenario identifiers are unchanged.

- **Acceptance scenarios:** none active (inactive requirement)
- **Decision / parameter markers:** none
- **Planned verification type (`spec.md` §8):** n/a (inactive)

### REQ-ROUTE-009 — All execution paths use the same resolution
- **EARS pattern:** Ubiquitous
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-ROUTE-009`
- **Normative text (verbatim from `spec.md`):**

> The system SHALL resolve tenant context identically for API requests, report generation and download, exports and any background job, and SHALL NOT execute a job against a tenant database selected by unvalidated input.

- **Acceptance scenarios (defined in `spec.md`):** `AC-ROUTE-009.1` Report link of another tenant
- **Decision / parameter markers:** none
- **Planned verification type (`spec.md` §8):** Forgery matrix; concurrency and pooled-reuse tests; fault injection (control/tenant outage); secret-leak scans

### REQ-ROUTE-010 — MERGED into REQ-ROUTE-003 — Independent pools and global connection limit
- **EARS pattern:** Not applicable (inactive)
- **Status:** MERGED (identifier reserved)
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-ROUTE-010`
- **Normative text (verbatim from `spec.md`):**

> **Status: MERGED into REQ-ROUTE-003 (owner-approved simplification, 2026-11-04).** The identifier is reserved and SHALL NOT be reused. Its normative content and its scenarios (AC-ROUTE-010.1) now live in `REQ-ROUTE-003`; scenario identifiers are unchanged.

- **Acceptance scenarios:** none active (inactive requirement)
- **Decision / parameter markers:** none
- **Planned verification type (`spec.md` §8):** n/a (inactive)

## 6. Domain PROV — Tenant provisioning and lifecycle

### REQ-PROV-001 — Authorized provisioning only
- **EARS pattern:** Event-driven
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-PROV-001`
- **Normative text (verbatim from `spec.md`):**

> WHEN an authenticated Administrador de Plataforma requests creation of a tenant, through the administrative CLI or the Platform Administration panel `[RESOLVED-C12]`, the system SHALL perform the provisioning workflow, SHALL deny the request to every other principal, and SHALL require MFA per REQ-AUTHN-009.

- **Acceptance scenarios (defined in `spec.md`):** `AC-PROV-001.1` Unauthorized provisioning
- **Decision / parameter markers:** `[RESOLVED-C12]`
- **Planned verification type (`spec.md` §8):** Provisioning integration tests with fault injection; role-privilege tests with PostgreSQL connect/CREATE/SELECT denial; idempotency test; CLI activation test

### REQ-PROV-002 — MERGED into REQ-PROV-004 — Lifecycle states
- **EARS pattern:** Not applicable (inactive)
- **Status:** MERGED (identifier reserved)
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-PROV-002`
- **Normative text (verbatim from `spec.md`):**

> **Status: MERGED into REQ-PROV-004 (owner-approved simplification, 2026-11-04).** The identifier is reserved and SHALL NOT be reused. Its normative content and its scenarios (AC-PROV-002.1) now live in `REQ-PROV-004`; scenario identifiers are unchanged.

- **Acceptance scenarios:** none active (inactive requirement)
- **Decision / parameter markers:** none
- **Planned verification type (`spec.md` §8):** n/a (inactive)

### REQ-PROV-003 — MERGED into REQ-PROV-006 — Idempotent provisioning
- **EARS pattern:** Not applicable (inactive)
- **Status:** MERGED (identifier reserved)
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-PROV-003`
- **Normative text (verbatim from `spec.md`):**

> **Status: MERGED into REQ-PROV-006 (owner-approved simplification, 2026-11-04).** The identifier is reserved and SHALL NOT be reused. Its normative content and its scenarios (AC-PROV-003.1) now live in `REQ-PROV-006`; scenario identifiers are unchanged.

- **Acceptance scenarios:** none active (inactive requirement)
- **Decision / parameter markers:** none
- **Planned verification type (`spec.md` §8):** n/a (inactive)

### REQ-PROV-004 — Tenant lifecycle, technical verification and activation
- **EARS pattern:** Ubiquitous (secondary clause: State-driven)
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-PROV-004`
- **Normative text (verbatim from `spec.md`):**

> The system SHALL track each tenant in the states PROVISIONING, PENDING_ADMIN_ACTIVATION, ACTIVE, FAILED and SUSPENDED and SHALL permit only the transitions defined in `[PLAN-P14]` `[RESOLVED-Q8]`. A tenant SHALL leave PROVISIONING for PENDING_ADMIN_ACTIVATION only after all of the following verifications succeed — the "provisioned" outcome of decision Q8 —: unique database created, least-privilege roles assigned, approved schema baseline revision applied and recorded, connectivity validated, and the post-provision check of REQ-PROV-012 passed `[RESOLVED-C12]`; successful automatic technical provisioning SHALL NOT by itself enable the tenant operationally, and the system SHALL mark the tenant ACTIVE only after the activation of its first Administrador de Organización of REQ-PROV-011 succeeds. WHILE a tenant is SUSPENDED, the system SHALL deny all operational access to it, SHALL preserve its data, and SHALL allow authorized lifecycle operations only. (Absorbs REQ-PROV-002 and REQ-PROV-007; the separate PROVISIONED and PENDING states were collapsed because PROVISIONED led immediately to PENDING_ADMIN_ACTIVATION.)

- **Acceptance scenarios (defined in `spec.md`):** `AC-PROV-004.1` Interrupted provisioning; `AC-PROV-004.2` Provisioned is not enabled; `AC-PROV-002.1` Invalid transition; `AC-PROV-007.1` Suspension
- **Decision / parameter markers:** `[PLAN-P14]`, `[RESOLVED-C12]`, `[RESOLVED-Q8]`
- **Planned verification type (`spec.md` §8):** Provisioning integration tests with fault injection; role-privilege tests with PostgreSQL connect/CREATE/SELECT denial; idempotency test; CLI activation test

### REQ-PROV-005 — Least-privilege database roles
- **EARS pattern:** Ubiquitous
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-PROV-005`
- **Normative text (verbatim from `spec.md`):**

> The system SHALL give each tenant database its own runtime role that can connect only to that tenant's database and holds only the privileges approved in `[PLAN-P14]`; runtime roles SHALL NOT hold CREATEDB, CREATEROLE, SUPERUSER, ownership of schema-altering rights beyond the approved set, or rights to disable ledger-protection triggers.

- **Acceptance scenarios (defined in `spec.md`):** `AC-PROV-005.1` Cross-database connect denied; `AC-PROV-005.2` Ledger protection holds for runtime role
- **Decision / parameter markers:** `[PLAN-P14]`
- **Planned verification type (`spec.md` §8):** Provisioning integration tests with fault injection; role-privilege tests with PostgreSQL connect/CREATE/SELECT denial; idempotency test; CLI activation test

### REQ-PROV-006 — Idempotent provisioning and partial failure handling
- **EARS pattern:** Ubiquitous (secondary clause: Event-driven, Unwanted behavior)
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-PROV-006`
- **Normative text (verbatim from `spec.md`):**

> The system SHALL make provisioning idempotent: re-running provisioning for the same tenant SHALL converge to the same end state without duplicating databases, roles, registry entries or migration records. IF provisioning fails after any side effect, THEN the system SHALL set the tenant to FAILED, record the failed step, retain any created database for diagnosis, block its operational use, and SHALL NOT automatically delete any partially created resource `[RESOLVED-C12]`; WHEN a retry is requested, the system SHALL permit a controlled, idempotent retry (`[PLAN-P14]`). (Absorbs REQ-PROV-003.)

- **Acceptance scenarios (defined in `spec.md`):** `AC-PROV-006.1` No silent destruction; `AC-PROV-006.2` Controlled retry converges; `AC-PROV-003.1` Re-run safe
- **Decision / parameter markers:** `[PLAN-P14]`, `[RESOLVED-C12]`
- **Planned verification type (`spec.md` §8):** Provisioning integration tests with fault injection; role-privilege tests with PostgreSQL connect/CREATE/SELECT denial; idempotency test; CLI activation test

### REQ-PROV-007 — MERGED into REQ-PROV-004 — Suspended tenant
- **EARS pattern:** Not applicable (inactive)
- **Status:** MERGED (identifier reserved)
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-PROV-007`
- **Normative text (verbatim from `spec.md`):**

> **Status: MERGED into REQ-PROV-004 (owner-approved simplification, 2026-11-04).** The identifier is reserved and SHALL NOT be reused. Its normative content and its scenarios (AC-PROV-007.1) now live in `REQ-PROV-004`; scenario identifiers are unchanged.

- **Acceptance scenarios:** none active (inactive requirement)
- **Decision / parameter markers:** none
- **Planned verification type (`spec.md` §8):** n/a (inactive)

### REQ-PROV-008 — MERGED into REQ-RBAC-009 — Provisioning audit
- **EARS pattern:** Not applicable (inactive)
- **Status:** MERGED (identifier reserved)
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-PROV-008`
- **Normative text (verbatim from `spec.md`):**

> **Status: MERGED into REQ-RBAC-009 (owner-approved simplification, 2026-11-04).** The identifier is reserved and SHALL NOT be reused. Its normative content and its scenarios (AC-PROV-008.1) now live in `REQ-RBAC-009`; scenario identifiers are unchanged.

- **Acceptance scenarios:** none active (inactive requirement)
- **Decision / parameter markers:** none
- **Planned verification type (`spec.md` §8):** n/a (inactive)

### REQ-PROV-009 — Separate privilege planes
- **EARS pattern:** Ubiquitous
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-PROV-009`
- **Normative text (verbatim from `spec.md`):**

> The system SHALL use provisioning/migration credentials distinct from runtime credentials, and the provisioning credentials SHALL NOT be available to request-serving code paths.

- **Acceptance scenarios (defined in `spec.md`):** `AC-PROV-009.1` Runtime cannot provision
- **Decision / parameter markers:** none
- **Planned verification type (`spec.md` §8):** Provisioning integration tests with fault injection; role-privilege tests with PostgreSQL connect/CREATE/SELECT denial; idempotency test; CLI activation test

### REQ-PROV-010 — Single provisioning service
- **EARS pattern:** Ubiquitous
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-PROV-010`
- **Normative text (verbatim from `spec.md`):**

> The system SHALL execute tenant provisioning through one shared provisioning service and contract used by both the administrative CLI and the Platform Administration panel, and SHALL NOT implement two independent engines with divergent rules `[RESOLVED-C12]`.

- **Acceptance scenarios (defined in `spec.md`):** `AC-PROV-010.1` Equivalent outcomes
- **Decision / parameter markers:** `[RESOLVED-C12]`
- **Planned verification type (`spec.md` §8):** Provisioning integration tests with fault injection; role-privilege tests with PostgreSQL connect/CREATE/SELECT denial; idempotency test; CLI activation test

### REQ-PROV-011 — First organization administrator activation by local CLI
- **EARS pattern:** Event-driven
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-PROV-011`
- **Normative text (verbatim from `spec.md`):**

> WHEN technical provisioning verifications succeed, the system SHALL place the tenant in PENDING_ADMIN_ACTIVATION and SHALL register exactly one first Administrador de Organización account in the control database in an inactive state, without any password, credential or TOTP secret `[RESOLVED-Q8]`, from the login identifier and display name carried by the provisioning request. The system SHALL allow that account to be activated exclusively through the protected local CLI, operated by the infrastructure operator, which sets its credentials per REQ-AUTHN-002, enrolls its TOTP per REQ-AUTHN-009 and records an audit event; the system SHALL NOT permit that activation through any web interface, including the Platform Administration panel, nor through any temporary credential issued from it; and the system SHALL NOT disclose any operational credential to the Administrador de Plataforma. The CLI interaction model is `[PLAN-P24]`.

- **Acceptance scenarios (defined in `spec.md`):** `AC-PROV-011.1` Pending account has no credential; `AC-PROV-011.2` Web activation refused; `AC-PROV-011.3` CLI activation; `AC-PROV-011.4` No second first administrator
- **Decision / parameter markers:** `[PLAN-P24]`, `[RESOLVED-Q8]`
- **Planned verification type (`spec.md` §8):** Provisioning integration tests with fault injection; role-privilege tests with PostgreSQL connect/CREATE/SELECT denial; idempotency test; CLI activation test

### REQ-PROV-012 — Post-provisioning verification limited to technical metadata
- **EARS pattern:** Ubiquitous
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-PROV-012`
- **Normative text (verbatim from `spec.md`):**

> The system SHALL limit the post-provisioning verification performed by the central provisioning service to technical metadata — database existence, schema, migration revision, tenant state and the results of the verifications — and SHALL NOT read rows of inventories, consumption, transfers, activities, reports or any other operational table, nor grant the Administrador de Plataforma any transversal operational access `[RESOLVED-Q7]`; the verification credential and its privileges are `[PLAN-P14]`; the technical results of provisioning and verification SHALL be recorded as auditable events.

- **Acceptance scenarios (defined in `spec.md`):** `AC-PROV-012.1` No operational rows read; `AC-PROV-012.2` Results audited
- **Decision / parameter markers:** `[PLAN-P14]`, `[RESOLVED-Q7]`
- **Planned verification type (`spec.md` §8):** Provisioning integration tests with fault injection; role-privilege tests with PostgreSQL connect/CREATE/SELECT denial; idempotency test; CLI activation test

## 7. Domain MIGR — Migrations, cutover, backup and recovery

### REQ-MIGR-001 — MERGED into REQ-MIGR-003 — Independent per-database revision tracking
- **EARS pattern:** Not applicable (inactive)
- **Status:** MERGED (identifier reserved)
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-MIGR-001`
- **Normative text (verbatim from `spec.md`):**

> **Status: MERGED into REQ-MIGR-003 (owner-approved simplification, 2026-11-04).** The identifier is reserved and SHALL NOT be reused. Its normative content and its scenarios (AC-MIGR-001.1) now live in `REQ-MIGR-003`; scenario identifiers are unchanged.

- **Acceptance scenarios:** none active (inactive requirement)
- **Decision / parameter markers:** none
- **Planned verification type (`spec.md` §8):** n/a (inactive)

### REQ-MIGR-002 — MERGED into REQ-MIGR-003 — Migration manifest and dry run
- **EARS pattern:** Not applicable (inactive)
- **Status:** MERGED (identifier reserved)
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-MIGR-002`
- **Normative text (verbatim from `spec.md`):**

> **Status: MERGED into REQ-MIGR-003 (owner-approved simplification, 2026-11-04).** The identifier is reserved and SHALL NOT be reused. Its normative content and its scenarios (AC-MIGR-002.1) now live in `REQ-MIGR-003`; scenario identifiers are unchanged.

- **Acceptance scenarios:** none active (inactive requirement)
- **Decision / parameter markers:** none
- **Planned verification type (`spec.md` §8):** n/a (inactive)

### REQ-MIGR-003 — Per-database revisions, manifest, dry run and failure containment
- **EARS pattern:** Ubiquitous (secondary clause: Unwanted behavior)
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-MIGR-003`
- **Normative text (verbatim from `spec.md`):**

> The system SHALL track the schema revision of the control database and of each tenant database independently and observably, SHALL produce for each rollout a manifest of target databases with source and target revisions and the outcome per database, and SHALL support a dry run before applying. IF a migration fails for one tenant database, THEN the system SHALL record that database's outcome as failed, SHALL NOT record any tenant as migrated unless that tenant's own migration completed and was verified, SHALL NOT alter, revert or invalidate the recorded result of any tenant whose migration succeeded, SHALL NOT alter other tenants' data, and SHALL leave the failed database in a state from which it can be retried or restored. The result of each database SHALL be recorded independently and truthfully. (Absorbs REQ-MIGR-001 and REQ-MIGR-002.)

- **Acceptance scenarios (defined in `spec.md`):** `AC-MIGR-003.1` A succeeds, B fails or is pending; `AC-MIGR-001.1` Revisions observable; `AC-MIGR-002.1` Dry run changes nothing
- **Decision / parameter markers:** none
- **Planned verification type (`spec.md` §8):** Manifest tests; A-succeeds/B-fails test; cutover reconciliation on a restored copy; backup/restore drills; static destructive-statement scan

### REQ-MIGR-004 — Control database migration chain
- **EARS pattern:** Ubiquitous
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-MIGR-004`
- **Normative text (verbatim from `spec.md`):**

> The system SHALL maintain the control database schema through its own migration chain, independent of the tenant chain, applied before the tenant chains `[PLAN-P15]` `[RESOLVED-C13]`, and SHALL block (fail closed) any tenant whose schema revision differs from the revision the application expects until that tenant is migrated.

- **Acceptance scenarios (defined in `spec.md`):** `AC-MIGR-004.1` Chains independent; `AC-MIGR-004.2` Unexpected revision blocks the tenant only
- **Decision / parameter markers:** `[PLAN-P15]`, `[RESOLVED-C13]`
- **Planned verification type (`spec.md` §8):** Manifest tests; A-succeeds/B-fails test; cutover reconciliation on a restored copy; backup/restore drills; static destructive-statement scan

### REQ-MIGR-005 — DEFERRED — Behavior toward out-of-date tenants (compatibility window)
- **EARS pattern:** Not applicable (inactive)
- **Status:** DEFERRED (identifier reserved)
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-MIGR-005`
- **Normative text (verbatim from `spec.md`):**

> **Status: DEFERRED — not part of S01 (owner-approved simplification, 2026-11-04).** The N-1 compatibility window is not needed in development. S01 keeps a simple rule instead: a tenant whose revision differs from the one the application expects is blocked (fail closed) until migrated, which is covered by REQ-MIGR-004 and REQ-ROUTE-002. The identifier is reserved. Deferred text kept for the future change that revives it: «WHILE a tenant database is at a schema revision outside the compatibility window defined in `[PLAN-P15]` `[RESOLVED-C13]`, the system SHALL fail closed for that tenant and SHALL NOT serve requests that depend on the missing schema. [former scenario AC-MIGR-005.1 deferred]»

- **Acceptance scenarios:** none active (inactive requirement)
- **Decision / parameter markers:** `[PLAN-P15]`, `[RESOLVED-C13]`
- **Planned verification type (`spec.md` §8):** n/a (inactive)

### REQ-MIGR-006 — Legacy cutover reconciliation
- **EARS pattern:** Event-driven
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-MIGR-006`
- **Normative text (verbatim from `spec.md`):**

> WHEN the legacy database is converted to Tenant #1 (REQ-TENANT-006), the system SHALL execute an owner-approved, tested reconciliation and cutover plan that verifies row counts, checksums, references, stock balances (non-negative), movements, audit and folio history against a recorded pre-change baseline, and that can be rolled back to the pre-change state.

- **Acceptance scenarios (defined in `spec.md`):** `AC-MIGR-006.1` Baseline equality; `AC-MIGR-006.2` Rollback proven
- **Decision / parameter markers:** none
- **Planned verification type (`spec.md` §8):** Manifest tests; A-succeeds/B-fails test; cutover reconciliation on a restored copy; backup/restore drills; static destructive-statement scan

### REQ-MIGR-007 — Legacy identity mapping without ledger rewrite
- **EARS pattern:** Ubiquitous
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-MIGR-007`
- **Normative text (verbatim from `spec.md`):**

> The system SHALL link historical free-text actors (`administradores`, `actor_almacen_scopes`, `equipos_integrantes.usuario`, and ledger/idempotency actor columns) to central accounts only through a documented, verified correspondence `[RESOLVED-C10]` (form and verification criterion: `[PLAN-P12]`), SHALL NOT assign automatically any record whose identity cannot be verified, SHALL preserve traceability between historical identifiers and current identities, and SHALL NOT update or delete append-only ledger rows to do so.

- **Acceptance scenarios (defined in `spec.md`):** `AC-MIGR-007.1` Ledger untouched; `AC-MIGR-007.2` Unverifiable actor left unassigned
- **Decision / parameter markers:** `[PLAN-P12]`, `[RESOLVED-C10]`
- **Planned verification type (`spec.md` §8):** Manifest tests; A-succeeds/B-fails test; cutover reconciliation on a restored copy; backup/restore drills; static destructive-statement scan

### REQ-MIGR-008 — Backup, restore and recovery drill
- **EARS pattern:** Ubiquitous
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-MIGR-008`
- **Normative text (verbatim from `spec.md`):**

> The system SHALL provide documented and exercised backup and restore procedures, using PostgreSQL tooling such as `pg_dump` and `pg_restore` where applicable, kept separate for the control database, for each tenant database and for the data and configuration needed for recovery, with secrets handled through protected procedures that do not place them in operational backups `[RESOLVED-C14]`; in S01 this means documented manual per-database dump and restore procedures and at least one restore drill; frequency, retention, RPO, RTO and copy location are set when production exists (`[PLAN-P16]`); restoration SHALL be tested in isolated environments, and a backup never restored in a drill SHALL NOT be counted as a validated recovery; the system SHALL NOT assume cross-database atomicity for recovery.

- **Acceptance scenarios (defined in `spec.md`):** `AC-MIGR-008.1` Single-tenant restore; `AC-MIGR-008.2` Control restore; `AC-MIGR-008.3` Secrets absent from operational backups
- **Decision / parameter markers:** `[PLAN-P16]`, `[RESOLVED-C14]`
- **Planned verification type (`spec.md` §8):** Manifest tests; A-succeeds/B-fails test; cutover reconciliation on a restored copy; backup/restore drills; static destructive-statement scan

### REQ-MIGR-009 — Non-destructive migration
- **EARS pattern:** Ubiquitous
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-MIGR-009`
- **Normative text (verbatim from `spec.md`):**

> The system SHALL NOT execute any destructive step (drop, truncate, ledger trigger disablement, implicit reassignment) as part of S01 migrations unless it is an owner-approved task with a recorded backup and rollback, and the single dispensation E-1 of migration 0028 SHALL NOT be reused.

- **Acceptance scenarios (defined in `spec.md`):** `AC-MIGR-009.1` Static scan
- **Decision / parameter markers:** none
- **Planned verification type (`spec.md` §8):** Manifest tests; A-succeeds/B-fails test; cutover reconciliation on a restored copy; backup/restore drills; static destructive-statement scan

### REQ-MIGR-010 — Tenant baseline equals existing chain
- **EARS pattern:** Ubiquitous
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-MIGR-010`
- **Normative text (verbatim from `spec.md`):**

> The system SHALL use the existing 30-revision operational migration chain (`0001`–`0030`) as the tenant schema baseline, preserving its downgrade semantics, and any tenant-baseline change SHALL be a new approved revision.

- **Acceptance scenarios (defined in `spec.md`):** `AC-MIGR-010.1` Fresh tenant equals legacy schema
- **Decision / parameter markers:** none
- **Planned verification type (`spec.md` §8):** Manifest tests; A-succeeds/B-fails test; cutover reconciliation on a restored copy; backup/restore drills; static destructive-statement scan

## 8. Domain ISO — Verified isolation and regression

### REQ-ISO-001 — Real two-database integration environment
- **EARS pattern:** Ubiquitous
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-ISO-001`
- **Normative text (verbatim from `spec.md`):**

> The system SHALL be verified in an integration environment containing one control database and at least two distinct operational PostgreSQL databases that MAY share an instance but have separate database identities and separate operational tables.

- **Acceptance scenarios (defined in `spec.md`):** `AC-ISO-001.1` Catalog proof
- **Decision / parameter markers:** none
- **Planned verification type (`spec.md` §8):** Two-tenant fixtures; full existing regression suites; evidence package with commands and outputs

### REQ-ISO-002 — Cross-tenant isolation test suite
- **EARS pattern:** Ubiquitous
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-ISO-002`
- **Normative text (verbatim from `spec.md`):**

> The system SHALL pass automated tests using tenants A and B with overlapping SKU, Unit and folio identifiers but different data, proving that A reads and modifies only A and B only B, and that A's requests using B's identifiers, routes, report links and payloads are denied and leave B unchanged. The same suite SHALL prove that forged tenant selectors, unauthorized membership, direct API access, deactivated identity and forged Unit scope cannot change the operational database selection; that no tenant context, ORM session or pooled connection leaks between requests under concurrency and sequential reuse; and that a missing or disabled mapping, a control-plane outage, a tenant database outage and an expired authorization fail closed with no default-tenant fallback. (Absorbs REQ-ISO-003, REQ-ISO-004 and REQ-ISO-005.)

- **Acceptance scenarios (defined in `spec.md`):** `AC-ISO-002.1` Read and write isolation; `AC-ISO-003.1` Forgery matrix; `AC-ISO-004.1` Stress; `AC-ISO-005.1` Outage matrix
- **Decision / parameter markers:** none
- **Planned verification type (`spec.md` §8):** Two-tenant fixtures; full existing regression suites; evidence package with commands and outputs

### REQ-ISO-003 — MERGED into REQ-ISO-002 — Isolation sub-suite
- **EARS pattern:** Not applicable (inactive)
- **Status:** MERGED (identifier reserved)
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-ISO-003`
- **Normative text (verbatim from `spec.md`):**

> **Status: MERGED into REQ-ISO-002 (owner-approved simplification, 2026-11-04).** The identifier is reserved and SHALL NOT be reused. Its normative content and its scenarios (AC-ISO-003.1) now live in `REQ-ISO-002`; scenario identifiers are unchanged.

- **Acceptance scenarios:** none active (inactive requirement)
- **Decision / parameter markers:** none
- **Planned verification type (`spec.md` §8):** n/a (inactive)

### REQ-ISO-004 — MERGED into REQ-ISO-002 — Isolation sub-suite
- **EARS pattern:** Not applicable (inactive)
- **Status:** MERGED (identifier reserved)
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-ISO-004`
- **Normative text (verbatim from `spec.md`):**

> **Status: MERGED into REQ-ISO-002 (owner-approved simplification, 2026-11-04).** The identifier is reserved and SHALL NOT be reused. Its normative content and its scenarios (AC-ISO-004.1) now live in `REQ-ISO-002`; scenario identifiers are unchanged.

- **Acceptance scenarios:** none active (inactive requirement)
- **Decision / parameter markers:** none
- **Planned verification type (`spec.md` §8):** n/a (inactive)

### REQ-ISO-005 — MERGED into REQ-ISO-002 — Isolation sub-suite
- **EARS pattern:** Not applicable (inactive)
- **Status:** MERGED (identifier reserved)
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-ISO-005`
- **Normative text (verbatim from `spec.md`):**

> **Status: MERGED into REQ-ISO-002 (owner-approved simplification, 2026-11-04).** The identifier is reserved and SHALL NOT be reused. Its normative content and its scenarios (AC-ISO-005.1) now live in `REQ-ISO-002`; scenario identifiers are unchanged.

- **Acceptance scenarios:** none active (inactive requirement)
- **Decision / parameter markers:** none
- **Planned verification type (`spec.md` §8):** n/a (inactive)

### REQ-ISO-006 — Intra-tenant regression preserved
- **EARS pattern:** Ubiquitous
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-ISO-006`
- **Normative text (verbatim from `spec.md`):**

> The system SHALL keep all existing intra-tenant behavior intact: non-negative stock, atomic transfers/returns/consumption, idempotency (keys scoped per actor within the tenant), append-only ledger, official reports and audit; the existing backend, SQL and frontend suites SHALL pass against a tenant database, and no cross-tenant operation or distributed transaction SHALL be introduced.

- **Acceptance scenarios (defined in `spec.md`):** `AC-ISO-006.1` Existing suites green
- **Decision / parameter markers:** none
- **Planned verification type (`spec.md` §8):** Two-tenant fixtures; full existing regression suites; evidence package with commands and outputs

### REQ-ISO-007 — Permission-level isolation tests
- **EARS pattern:** Ubiquitous
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-ISO-007`
- **Normative text (verbatim from `spec.md`):**

> The system SHALL pass automated tests for Administrador de Plataforma, Administrador de Organización, Supervisor Zonal and Técnico Cuadrilla enforcement at module, action, assigned-Unit and tenant level, including denied Users/Permisos edits, denied privileged operations without a TOTP elevation, and the absence of operational-data access for the platform role.

- **Acceptance scenarios (defined in `spec.md`):** `AC-ISO-007.1` Matrix-driven test
- **Decision / parameter markers:** none
- **Planned verification type (`spec.md` §8):** Two-tenant fixtures; full existing regression suites; evidence package with commands and outputs

### REQ-ISO-008 — Evidence package
- **EARS pattern:** Ubiquitous
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-ISO-008`
- **Normative text (verbatim from `spec.md`):**

> The system SHALL produce an evidence package recording exact commands, outputs, failed or not-run cases, affected databases, migration revisions, restore procedure and a requirement-to-test table covering every `REQ-*` of this change.

- **Acceptance scenarios (defined in `spec.md`):** `AC-ISO-008.1` Traceability complete
- **Decision / parameter markers:** none
- **Planned verification type (`spec.md` §8):** Two-tenant fixtures; full existing regression suites; evidence package with commands and outputs

## 9. Domain UI — Frontend (after API contract freeze only)

### REQ-UI-001 — Institutional login screen
- **EARS pattern:** Event-driven
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-UI-001`
- **Normative text (verbatim from `spec.md`):**

> WHEN an unauthenticated user opens the application, the system SHALL present a login screen with the functional groups of the observation that remain applicable — institutional header, optional demo-profile selection (only where REQ-AUTHN-011 permits), permission summary, credentials (user/e-mail and password with show/hide), the «Mantener sesión iniciada» preference, and the actions «Cancelar» and «Ingresar al sistema» — SHALL NOT present an organization selector because the backend resolves the account's organization `[RESOLVED-C22]` `[RESOLVED-C21]`, and SHALL leave all validation to the backend. (Owner-approved deviation from the seven-group description in `Design Observation 2.txt` lines 131-151: the organization-selection group is removed.)

- **Acceptance scenarios (defined in `spec.md`):** `AC-UI-001.1` Production login
- **Decision / parameter markers:** `[RESOLVED-C21]`, `[RESOLVED-C22]`
- **Planned verification type (`spec.md` §8):** vitest/component tests; Playwright visual/E2E against the frozen contract; storage and bundle scans

### REQ-UI-002 — Header identity and organization context
- **EARS pattern:** Ubiquitous
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-UI-002`
- **Normative text (verbatim from `spec.md`):**

> The system SHALL show in the header the current organization as a read-only indicator (upper left, preserving the Option C visual integration) and the effective user and role (upper right), both populated only from authorized server state, SHALL NOT offer organization switching to operational accounts, and SHALL NOT change identity or privileges through a client-side role dropdown `[RESOLVED-C21]`.

- **Acceptance scenarios (defined in `spec.md`):** `AC-UI-002.1` Read-only organization indicator
- **Decision / parameter markers:** `[RESOLVED-C21]`
- **Planned verification type (`spec.md` §8):** vitest/component tests; Playwright visual/E2E against the frozen contract; storage and bundle scans

### REQ-UI-003 — Clear client state when the session ends
- **EARS pattern:** Event-driven
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-UI-003`
- **Normative text (verbatim from `spec.md`):**

> WHEN the session ends, expires or is revoked, the system SHALL clear client-side tenant-specific views, caches and query data before any new session is shown.

- **Acceptance scenarios (defined in `spec.md`):** `AC-UI-003.1` No stale data
- **Decision / parameter markers:** none
- **Planned verification type (`spec.md` §8):** vitest/component tests; Playwright visual/E2E against the frozen contract; storage and bundle scans

### REQ-UI-004 — Configuración navigation scaffolding
- **EARS pattern:** Ubiquitous
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-UI-004`
- **Normative text (verbatim from `spec.md`):**

> The system SHALL add under «Configuración» only the navigation entries «Usuarios» and «Permisos» with the operations of REQ-RBAC-007 and REQ-RBAC-008, shown according to — but never replacing — server authorization; catalog relocation («Gestión de catálogo») is NOT part of S01 (reserved for S05).

- **Acceptance scenarios (defined in `spec.md`):** `AC-UI-004.1` Entries and exclusion
- **Decision / parameter markers:** none
- **Planned verification type (`spec.md` §8):** vitest/component tests; Playwright visual/E2E against the frozen contract; storage and bundle scans

### REQ-UI-005 — MERGED into REQ-UI-007 — Spanish terminology and visual conventions
- **EARS pattern:** Not applicable (inactive)
- **Status:** MERGED (identifier reserved)
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-UI-005`
- **Normative text (verbatim from `spec.md`):**

> **Status: MERGED into REQ-UI-007 (owner-approved simplification, 2026-11-04).** The identifier is reserved and SHALL NOT be reused. Its normative content and its scenarios (AC-UI-005.1) now live in `REQ-UI-007`; scenario identifiers are unchanged.

- **Acceptance scenarios:** none active (inactive requirement)
- **Decision / parameter markers:** none
- **Planned verification type (`spec.md` §8):** n/a (inactive)

### REQ-UI-006 — MERGED into REQ-UI-007 — No browser-held security state
- **EARS pattern:** Not applicable (inactive)
- **Status:** MERGED (identifier reserved)
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-UI-006`
- **Normative text (verbatim from `spec.md`):**

> **Status: MERGED into REQ-UI-007 (owner-approved simplification, 2026-11-04).** The identifier is reserved and SHALL NOT be reused. Its normative content and its scenarios (AC-UI-006.1) now live in `REQ-UI-007`; scenario identifiers are unchanged.

- **Acceptance scenarios:** none active (inactive requirement)
- **Decision / parameter markers:** none
- **Planned verification type (`spec.md` §8):** n/a (inactive)

### REQ-UI-007 — Accessible, deterministic and conventional interaction
- **EARS pattern:** Ubiquitous
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-UI-007`
- **Normative text (verbatim from `spec.md`):**

> The system SHALL give login, Usuarios, Permisos and the Platform Administration panel understandable labels, status feedback, focus behavior and deterministic failure states appropriate to the user's role. The system SHALL also use the approved Spanish labels and the Option C visual conventions for the touched screens only, SHALL NOT redesign unrelated screens, and SHALL NOT persist credentials, tokens, roles, permissions or tenant routing information in `localStorage`, `sessionStorage` or static bundles. (Absorbs REQ-UI-005 and REQ-UI-006.)

- **Acceptance scenarios (defined in `spec.md`):** `AC-UI-007.1` Failure states; `AC-UI-005.1` Labels; `AC-UI-006.1` Storage scan
- **Decision / parameter markers:** none
- **Planned verification type (`spec.md` §8):** vitest/component tests; Playwright visual/E2E against the frozen contract; storage and bundle scans

### REQ-UI-008 — Minimal Platform Administration panel
- **EARS pattern:** Ubiquitous
- **Status:** ACTIVE
- **Canonical source:** `spec.md`, heading `### Requirement: REQ-UI-008`
- **Normative text (verbatim from `spec.md`):**

> The system SHALL provide the Administrador de Plataforma with a minimal administrative interface limited to listing and creating organizations, requesting provisioning through the shared service of REQ-PROV-010, consulting provisioning states and results, and consulting the authorized central audit `[RESOLVED-C23]`; the panel SHALL require the MFA of REQ-AUTHN-009 for privileged actions, SHALL NOT provide access to any tenant's inventories or operational data, SHALL NOT activate the first Administrador de Organización, recover any account, nor issue, display or deliver any activation, recovery or temporary credential `[RESOLVED-Q8]` `[RESOLVED-Q6]`, and SHALL NOT include billing, metrics or tenant-user administration.

- **Acceptance scenarios (defined in `spec.md`):** `AC-UI-008.1` Panel scope; `AC-UI-008.2` No credential or activation control
- **Decision / parameter markers:** `[RESOLVED-C23]`, `[RESOLVED-Q6]`, `[RESOLVED-Q8]`
- **Planned verification type (`spec.md` §8):** vitest/component tests; Playwright visual/E2E against the frozen contract; storage and bundle scans
