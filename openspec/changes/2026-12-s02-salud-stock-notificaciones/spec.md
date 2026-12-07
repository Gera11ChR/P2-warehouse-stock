# Specification — S02: Three-State Stock Health & Notifications

**Change ID:** `2026-12-s02-salud-stock-notificaciones` · **SDD phase:** 3 approved at Checkpoint A (D-142, 2026-12-02); 4 (Clarification) complete; 5 `plan.md` approved for task decomposition (D-144); 6 `tasks.md` submitted · **Season status:** `APPROVED_FOR_IMPLEMENTATION` (Checkpoint B approved, D-145)
**Companion:** `proposal.md`. **Derived:** `ears.md`. **Governance:** `docs/constitution.md` v3 (D-137), `AGENTS.md`, `docs/Seasons.md` §4, owner decisions D-139, D-140, D-141 and D-142 (Checkpoint A approval).
**Canonical source:** this file is the canonical requirements source for S02; `ears.md` is derived from it and is a second authority for nothing.
**Separation rule (Constitution principle 2):** this document defines *what* must be true; mechanisms belong to `plan.md` (approved for task decomposition, D-144).
**Convention:** identifiers `REQ-<DOMAIN>-<NNN>`; scenarios `AC-<DOMAIN>-<NNN>.<k>` are the acceptance criteria. Domains: `HEALTH` (classification), `NOTIF` (episodes and notifications), `NSEC` (visibility and tenant security), `NAPI` (API), `NOPS` (non-functional). None collides with existing domains (`ACT, AUTHN, CAT, DASH, DEC, FO, ISO, MAT, MIGR, PROV, PURGA, RBAC, REF, REP, REPACTA, REPINV, ROUTE, STOCK, TEAM, TENANT, UI, UNI, VALOR`).
**Markers:** `[Q1]`–`[Q7]` = owner decision D-140. `[B4]` = owner scope decision D-139. `[RESOLVED-D1]`, `[RESOLVED-A2]`, `[RESOLVED-A3]` = owner Checkpoint A decision D-141 (§7). `[PLAN-Pnn]` = technical parameter fixed in `plan.md` (§8); it does not change behavior.
**Revision:** v1.1 (2026-12-02), Checkpoint A decisions incorporated (§9).

---

## 1. Purpose
Give every inventory record one server-authoritative stock-health state and notify authorized users of critical stock and of transfers into Units, without changing how stock, movements or audit history work.

## 2. Scope
In scope and out of scope as in `proposal.md` §4. Existing behavior of Inventario FO, Inventario por Unidad, Transferencias and Auditoría is preserved; S02 adds only the classification, badges, notifications and bell `[B4]`.

## 3. Glossary
- **Inventory record:** one balance row for a material in one origin: a General section (`inventario_almacen`), Inventario FO (`inventario_fibra`) or one Unit (`inventario_equipos`).
- **S, M:** the record's `stock_actual` (NUMERIC(12,3)) and its applicable minimum (REQ-HEALTH-003).
- **Stock state:** `CRITICO`, `BAJO`, `OPTIMO` or `SIN_MINIMO` (unclassified). UI labels: Crítico, Bajo, Óptimo; unclassified shows "—" as today.
- **Critical episode:** the continuous period during which one inventory record is `CRITICO`.
- **Notification:** a disposable presentation item, either *critical-stock* (one per episode) or *transfer* (one per confirmed transfer into a Unit). It is not an audit or inventory record.
- **Emission time:** episode start for critical-stock notifications; transfer confirmation time for transfer notifications.
- **Visible notification:** one the caller is authorized to see (§5.3) that is not resolved, not expired and not deleted by the caller.

## 4. Fixed constraints
PostgreSQL remains the authority for balances and transactions (principle 3); notifications never change stock, movements or audit history. Authentication, tenant resolution, RBAC and CSRF are the S01 mechanisms (principle 5). English engineering, Spanish UI (principle 6).

## 5. Requirements

### 5.1 Domain HEALTH — stock classification

### Requirement: REQ-HEALTH-001 Three-state rule
THE SYSTEM SHALL classify an inventory record with a non-null minimum M as `CRITICO` when S <= M, `BAJO` when M < S <= 1.25 × M, and `OPTIMO` when S > 1.25 × M, using exact decimal arithmetic on the server and no rounding `[Q4]`.

#### Scenario: AC-HEALTH-001.1 Boundaries
- **WHEN** M = 8 and S is 8.000, 8.001, 10.000 and 10.001
- **THEN** the states are `CRITICO`, `BAJO`, `BAJO` and `OPTIMO` respectively

#### Scenario: AC-HEALTH-001.2 Zero minimum is valid
- **WHEN** M = 0 and S is 0.000 and 0.001
- **THEN** the states are `CRITICO` and `OPTIMO`

#### Scenario: AC-HEALTH-001.3 Decimal precision
- **WHEN** M = 3 and S is 3.750 and 3.751
- **THEN** the states are `BAJO` and `OPTIMO`, with no floating-point error

### Requirement: REQ-HEALTH-002 Unclassified without a minimum
WHEN an inventory record has no applicable minimum (null), THE SYSTEM SHALL classify it as `SIN_MINIMO`, SHALL NOT open a critical episode for it, and SHALL keep `alerta_stock` false as today `[Q4]`.

#### Scenario: AC-HEALTH-002.1 Null minimum
- **WHEN** a record has S = 0 and no minimum
- **THEN** its state is `SIN_MINIMO`, no critical-stock notification exists for it, and the view shows "—"

### Requirement: REQ-HEALTH-003 Applicable minimum per inventory
THE SYSTEM SHALL use the catalog minimum (`catalogo_materiales.stock_minimo`) for General and FO records and the Unit override when set, otherwise the catalog minimum, for each Unit record; it SHALL classify each record independently and SHALL NOT introduce separate General/FO minimums `[Q6]`.

#### Scenario: AC-HEALTH-003.1 Independent Units
- **WHEN** two Units hold the same material with S = 5, one with override 5 and one with override 2
- **THEN** the first is `CRITICO` and the second is `OPTIMO`

#### Scenario: AC-HEALTH-003.2 Override fallback
- **WHEN** a Unit record has no override and the catalog minimum is 4
- **THEN** it is classified against 4

### Requirement: REQ-HEALTH-004 Single authoritative classification
THE SYSTEM SHALL return the stock state of every record in each inventory read response that today returns `alerta_stock`, SHALL keep `alerta_stock` with its current meaning (true exactly when the state is `CRITICO`), and the frontend SHALL display the returned state without computing thresholds itself `[Q4]`.

#### Scenario: AC-HEALTH-004.1 Consistency
- **WHEN** General, FO and Unit inventories are read
- **THEN** every row carries a state, and `alerta_stock` is true for exactly the `CRITICO` rows

#### Scenario: AC-HEALTH-004.2 No client thresholds
- **WHEN** the frontend renders a row
- **THEN** its colour and badge derive only from the server state (the 1.5 × and stock ≤ 0 client rules no longer apply)

### Requirement: REQ-HEALTH-005 Status badges in existing views
THE SYSTEM SHALL show the state as a badge in the existing ALERTA STOCK column of the General, Inventario FO and Unit inventory tables (red Crítico, amber Bajo, green Óptimo, "—" when unclassified), following Option C colours, without changing columns, their order or any other part of those views `[B4]`.

#### Scenario: AC-HEALTH-005.1 Badge per state
- **WHEN** a table contains rows in each state
- **THEN** each row shows the matching badge in the ALERTA STOCK column and the column order is unchanged

### Requirement: REQ-HEALTH-006 Read-only classification
THE SYSTEM SHALL compute the state without writing stock, minimums, movements or audit records, and the existing "Alertas Stock" KPI SHALL keep counting `alerta_stock` rows.

#### Scenario: AC-HEALTH-006.1 No side effects
- **WHEN** inventories are read repeatedly
- **THEN** balances, minimums, movements and `auditoria_eventos` are unchanged

### 5.2 Domain NOTIF — episodes and notifications

### Requirement: REQ-NOTIF-001 Critical episode transitions
WHEN a committed change (a balance change, a minimum change, or a new inventory record) moves an inventory record into `CRITICO`, THE SYSTEM SHALL open a critical episode whose start time is the time of that transaction; WHEN a committed change moves it out of `CRITICO` (including to `SIN_MINIMO`) or removes the inventory record, THE SYSTEM SHALL close the episode with that transaction's time. Opening the notification bell SHALL NOT start an episode `[Q1, Q7]` `[RESOLVED-D1]`.

#### Scenario: AC-NOTIF-001.1 Start by transfer
- **WHEN** a confirmed transfer leaves a General record at S <= M at time t
- **THEN** an episode for that record exists with start time t, whether or not any user is online

#### Scenario: AC-NOTIF-001.2 Start by minimum change
- **WHEN** an administrator raises a catalog minimum so that a record becomes `CRITICO`
- **THEN** an episode opens at the time of that change

#### Scenario: AC-NOTIF-001.3 Continuing episode
- **WHEN** a critical record decreases further
- **THEN** the same episode continues and no new episode opens

#### Scenario: AC-NOTIF-001.4 Resolution
- **WHEN** a return, adjustment or minimum change moves the record to `BAJO`, `OPTIMO` or `SIN_MINIMO`
- **THEN** the episode closes at that transaction's time

#### Scenario: AC-NOTIF-001.5 Record removed
- **WHEN** a critical FO record is physically removed
- **THEN** its episode closes at the time of the removing transaction

### Requirement: REQ-NOTIF-002 One active episode per record
THE SYSTEM SHALL enforce in the database at most one open episode per inventory record, so that concurrent or repeated processing cannot create duplicates `[Q3]`.

#### Scenario: AC-NOTIF-002.1 Concurrent transfers
- **WHEN** two concurrent transactions both leave the same record `CRITICO`
- **THEN** exactly one open episode exists for it

### Requirement: REQ-NOTIF-003 Critical-stock notification
THE SYSTEM SHALL produce exactly one critical-stock notification per episode, identifying its origin (the General section name, "Inventario FO", or the Unit name) and the material's short description; a new notification SHALL appear only for a new episode `[Q1]`.

#### Scenario: AC-NOTIF-003.1 Content
- **WHEN** an FO record becomes critical
- **THEN** one notification shows "Inventario FO" and the material description

#### Scenario: AC-NOTIF-003.2 Re-entry
- **WHEN** a record leaves red and later re-enters it
- **THEN** a second, distinct notification exists for the new episode

### Requirement: REQ-NOTIF-004 Automatic resolution
WHEN an episode closes, or its material or its Unit is deactivated (`is_active = false`), THE SYSTEM SHALL stop returning its notification to every user, consistent with the inventory views that list only active records.

#### Scenario: AC-NOTIF-004.1 Leaves red
- **WHEN** a record moves from `CRITICO` to `BAJO`
- **THEN** its notification disappears from all bells on their next read

### Requirement: REQ-NOTIF-005 24-hour expiry
WHEN 24 hours have elapsed since a notification's emission time, measured by the database clock, THE SYSTEM SHALL stop returning it; expiry SHALL NOT close the episode, SHALL NOT produce a new notification while the episode remains open, and SHALL NOT change the record's state or badge `[Q1]`.

#### Scenario: AC-NOTIF-005.1 Expired but still critical
- **WHEN** an episode is still open 24 hours after it started
- **THEN** its notification is no longer returned, no replacement is created, and the inventory view still shows Crítico

#### Scenario: AC-NOTIF-005.2 Before expiry
- **WHEN** 23 h 59 min have elapsed
- **THEN** the notification is still returned

### Requirement: REQ-NOTIF-006 Transfer notification
WHEN a `TEAMS` transfer into a Unit is confirmed, THE SYSTEM SHALL provide one transfer notification for that movement, derived from the existing confirmed-transfer records, naming the destination Unit and the confirmation time and listing no materials or quantities; returns (`DEVOL`) and drafts SHALL NOT produce notifications `[Q3]`.

#### Scenario: AC-NOTIF-006.1 Multi-line transfer
- **WHEN** a transfer with three lines from two origins is confirmed into Unit U
- **THEN** exactly one notification names U and contains no material

#### Scenario: AC-NOTIF-006.2 Return
- **WHEN** a `DEVOL` movement is confirmed
- **THEN** no transfer notification is produced

### Requirement: REQ-NOTIF-007 Cancellation keeps the notice
WHEN a confirmed transfer is later cancelled, THE SYSTEM SHALL keep its transfer notification subject to the normal read, delete and expiry rules, SHALL show the transfer's current status "Cancelada" on it, and SHALL NOT remove it silently `[Q3]` `[RESOLVED-A3]`.

#### Scenario: AC-NOTIF-007.1 Cancelled transfer
- **WHEN** a confirmed transfer is cancelled one hour after confirmation
- **THEN** its notification is still returned, now marked "Cancelada", until read-and-deleted or expired, and its emission time is unchanged

### Requirement: REQ-NOTIF-008 Per-user read
WHEN a user marks a visible notification as read, THE SYSTEM SHALL record it as read for that user only; repeating the action SHALL have no further effect `[Q2]`.

#### Scenario: AC-NOTIF-008.1 Independent users
- **WHEN** user A reads a notification also visible to user B
- **THEN** it is read for A and unread for B

### Requirement: REQ-NOTIF-009 Per-user delete after read
WHEN a user deletes a visible notification they have read, THE SYSTEM SHALL hide it for that user only; IF the notification is unread, THEN THE SYSTEM SHALL reject the deletion with a business error and change nothing. Deleting a critical-stock notification SHALL NOT close its episode or change the badge `[Q2]`.

#### Scenario: AC-NOTIF-009.1 Unread delete rejected
- **WHEN** a user deletes an unread notification
- **THEN** the request fails with the standard error envelope and the notification remains

#### Scenario: AC-NOTIF-009.2 Delete affects one user
- **WHEN** user A deletes a read notification
- **THEN** user B still sees it, and the inventory record remains Crítico if it was

### Requirement: REQ-NOTIF-010 Separation from audit evidence
THE SYSTEM SHALL keep notifications, episodes and per-user state separate from `auditoria_eventos` and `actas_reportes`; no notification operation (creation, read, delete, expiry, resolution) SHALL insert, update or delete audit or acta records `[Q7]`.

#### Scenario: AC-NOTIF-010.1 Ledger untouched
- **WHEN** notifications are read, deleted and expire
- **THEN** the audit and acta tables are unchanged by those actions

### Requirement: REQ-NOTIF-011 Notification bell
THE SYSTEM SHALL show a bell in the top header to the left of the user menu, with a counter equal to the caller's number of visible notifications and a popover listing each one (origin and material description, or destination Unit and "Cancelada" when the transfer was cancelled; emission time; read state) with a "Leída" action and a delete (trash) action enabled only for read items; labels in Spanish; empty state "Sin notificaciones pendientes".

#### Scenario: AC-NOTIF-011.1 Counter
- **WHEN** a user has two critical-stock and one transfer notification visible, one of them read
- **THEN** the counter shows 3 and the popover lists all three, with delete enabled only on the read one

### Requirement: REQ-NOTIF-012 Bell refresh
THE SYSTEM SHALL refresh the bell from the server when the application loads, after the user's own confirmed transfer, and periodically while the session is active at the interval `[PLAN-P01]`, using only the existing backend API.

#### Scenario: AC-NOTIF-012.1 New notice appears
- **WHEN** another user's transfer opens an episode visible to a signed-in user
- **THEN** the counter updates within `[PLAN-P01]` without a page reload

### 5.3 Domain NSEC — visibility and tenant security

### Requirement: REQ-NSEC-001 Notification-level authorization
THE SYSTEM SHALL return a notification only when the caller is authorized for its origin: General with `inv_general.ver`; FO with `inv_fo.ver`; a Unit with `unidad_inv.ver` and access to that Unit under the S01 Unit-scope rule (OA within its organization); a transfer notification with access to the destination Unit under the same rule `[Q5]`.

#### Scenario: AC-NSEC-001.1 Mixed rights
- **WHEN** a TC assigned only to Unit U1 has `unidad_inv.ver` and no General or FO permission
- **THEN** it sees only notifications for U1 records and transfers into U1

#### Scenario: AC-NSEC-001.2 OA
- **WHEN** an OA reads notifications
- **THEN** it sees those of every origin in its organization for which it holds the read permissions

### Requirement: REQ-NSEC-002 Current permissions apply
THE SYSTEM SHALL evaluate visibility on every request with the caller's current permissions and Unit assignments, so that granted or revoked access takes effect on the next read `[Q5]`.

#### Scenario: AC-NSEC-002.1 Revocation
- **WHEN** an OA removes a user's assignment to Unit U
- **THEN** that user's next read returns no notification for U

### Requirement: REQ-NSEC-003 Tenant isolation
THE SYSTEM SHALL store episodes and per-user state in the tenant's operational database, SHALL resolve the tenant and account only from the session principal, SHALL accept no client-supplied organization or account selector, and IF the principal has no organization, THEN THE SYSTEM SHALL fail closed as for other tenant routes `[Q5, Q7]`.

#### Scenario: AC-NSEC-003.1 Cross-tenant
- **WHEN** users of two organizations have identical material and Unit identifiers
- **THEN** each sees only its own organization's notifications

### Requirement: REQ-NSEC-004 Action authorization and existence hiding
IF a user reads or deletes a notification that is not visible to them, or that does not exist, THEN THE SYSTEM SHALL return the same not-found error and change nothing; state-changing operations SHALL require the S01 CSRF token, and no new permission SHALL be introduced.

#### Scenario: AC-NSEC-004.1 Foreign notification
- **WHEN** a user submits the identifier of a notification visible only to another Unit
- **THEN** the response equals that for a nonexistent identifier

#### Scenario: AC-NSEC-004.2 Missing CSRF
- **WHEN** a mark-read or delete request lacks a valid CSRF token
- **THEN** it is rejected as other S01 writes are

### Requirement: REQ-NSEC-005 Minimal content
THE SYSTEM SHALL include in a notification only its identifier, type, origin or destination label, material short description (critical-stock only), cancellation status (transfer only), emission time and the caller's read state; it SHALL NOT include quantities, balances, other users' state or actor identities.

#### Scenario: AC-NSEC-005.1 Payload
- **WHEN** a notification is returned
- **THEN** it contains none of the excluded fields

### 5.4 Domain NAPI — API

### Requirement: REQ-NAPI-001 Additive stock state field
THE SYSTEM SHALL add the stock state as a new response field (values `CRITICO`, `BAJO`, `OPTIMO`, `SIN_MINIMO`) to the existing inventory read responses that carry `alerta_stock`, without renaming, removing or retyping any existing field, route or status code.

#### Scenario: AC-NAPI-001.1 Contract diff
- **WHEN** the S02 OpenAPI export is compared with the S01 snapshot
- **THEN** existing operations differ only by the added state field

### Requirement: REQ-NAPI-002 List notifications
WHEN an authenticated tenant user requests notifications, THE SYSTEM SHALL return their visible notifications ordered by emission time, newest first, with the total visible count, capped at `[PLAN-P02]` items.

#### Scenario: AC-NAPI-002.1 Count and order
- **WHEN** a user has N visible notifications
- **THEN** the response count is N and items are newest first

### Requirement: REQ-NAPI-003 Mark read
WHEN an authenticated tenant user marks a visible notification as read, THE SYSTEM SHALL apply REQ-NOTIF-008 and return success idempotently.

#### Scenario: AC-NAPI-003.1 Idempotent
- **WHEN** the same notification is marked read twice
- **THEN** both requests succeed and the state is read

### Requirement: REQ-NAPI-004 Delete
WHEN an authenticated tenant user deletes a visible notification, THE SYSTEM SHALL apply REQ-NOTIF-009, using the existing `{"error": {"code", "message", "coordinates"}}` envelope for rejections.

#### Scenario: AC-NAPI-004.1 Unread
- **WHEN** an unread notification is deleted
- **THEN** a business-rule error with that envelope is returned

### Requirement: REQ-NAPI-005 Contract governance
THE SYSTEM SHALL record the S02 contract changes as an owner-approved diff and freeze the resulting snapshot under `hashrelation/s02/`, leaving the S01 snapshot and its evidence unchanged; operation paths are fixed in `[PLAN-P03]`.

#### Scenario: AC-NAPI-005.1 S01 evidence intact
- **WHEN** the S02 contract is frozen
- **THEN** `hashrelation/s01/t25/` is byte-identical to before

### 5.5 Domain NOPS — non-functional

### Requirement: REQ-NOPS-001 Offline operation
THE SYSTEM SHALL operate notifications with the existing PostgreSQL databases and backend only, without message brokers, schedulers, push channels, email, SMS or any external service.

#### Scenario: AC-NOPS-001.1 Isolated host
- **WHEN** the system runs on a host without internet access
- **THEN** classification, episodes and notifications work fully

### Requirement: REQ-NOPS-002 Atomic episode bookkeeping
THE SYSTEM SHALL commit each episode transition in the same transaction as the change that causes it, including the removal of an inventory record, so that a rolled-back change leaves no episode transition and a committed change never lacks one `[RESOLVED-D1]`.

#### Scenario: AC-NOPS-002.1 Rolled-back transfer
- **WHEN** a transfer fails and rolls back
- **THEN** no episode was opened or closed by it

### Requirement: REQ-NOPS-003 Existing workflows unchanged
THE SYSTEM SHALL produce, for transfers, returns, cancellations, consumption closures, adjustments, FO loads and minimum edits, the same balances, movements, audit events and responses as before S02, apart from the added state field `[B4]`.

#### Scenario: AC-NOPS-003.1 Regression
- **WHEN** the existing backend and frontend suites run after S02
- **THEN** they pass with only owner-approved contract updates

### Requirement: REQ-NOPS-004 Tenant database migration and activation
WHEN S02 is activated on a tenant database by one reversible migration applied through the existing per-tenant migration process, THE SYSTEM SHALL leave existing tables' data unaltered, SHALL open one episode for each record already `CRITICO`, with start time equal to the activation transaction's time and marked as initialized at activation (its true start is unknown and SHALL NOT be backdated), and SHALL produce exactly one notification for each such episode `[RESOLVED-A2]`.

#### Scenario: AC-NOPS-004.1 Upgrade and downgrade
- **WHEN** the migration is applied and reverted on a disposable tenant database
- **THEN** existing data is identical before and after, and the downgrade removes only S02 objects

#### Scenario: AC-NOPS-004.2 Activation
- **WHEN** two records are `CRITICO` and one is `BAJO` at activation
- **THEN** exactly two episodes open, each with the activation time and the activation marker, each with one notification that expires 24 hours later and is not re-notified while the record stays critical

## 6. Acceptance mapping
Every `AC-*` above is verified by automated tests on the private disposable PostgreSQL cluster (backend and SQL) or by frontend unit tests (AC-HEALTH-004.2, AC-HEALTH-005.1, AC-NOTIF-011.1, AC-NOTIF-012.1); AC-NOPS-001.1 by running the suites without network access. Test identifiers are assigned in `tasks.md`.

## 7. Decisions resolved at Checkpoint A (D-141, 2026-12-02)
- **D1 = M1** (REQ-NOTIF-001, REQ-NOPS-002): minimal PostgreSQL triggers on inventory and minimum changes record episode transitions atomically; existing workflows, transactions and audit invariants are preserved (`proposal.md` §5).
- **A2** (REQ-NOPS-004): records already `CRITICO` at activation get an episode started at activation time, marked as such, and are notified once; no historical timestamp is invented.
- **A3** (REQ-NOTIF-007, REQ-NOTIF-011, REQ-NSEC-005): cancelled-transfer notifications are kept and show "Cancelada".

## 8. Plan parameters
- `[PLAN-P01]` bell refresh interval (proposed ≤ 60 s).
- `[PLAN-P02]` maximum items per list response (count stays exact).
- `[PLAN-P03]` notification operation paths under `/api/v1/`, registered in the existing route-permission map with the existing read permissions (any one suffices; a tenant user holding none receives 403, D-144), with per-notification filtering.

## 9. Change log
- v1.2 (2026-12-02): wording-only alignment with the approved plan (D-144): `[PLAN-P03]` route registration (§8) and status lines. No requirement or scenario text changed.
- v1.0 (2026-12-02): initial specification for Checkpoint A.
- v1.1 approved by the owner at Checkpoint A (D-142, 2026-12-02); Phase 4 found no unresolved issue, no text change.
- v1.1 (2026-12-02): owner decisions D-141 incorporated (D1 in REQ-NOTIF-001/REQ-NOPS-002; A2 in REQ-NOPS-004 and AC-NOPS-004.2; A3 in REQ-NOTIF-007/011 and REQ-NSEC-005). Consistency correction: removing an inventory record closes its episode (physical FO record removal exists; REQ-NOTIF-001, AC-NOTIF-001.5, REQ-NOPS-002). Still 32 requirements; 47 scenarios.
