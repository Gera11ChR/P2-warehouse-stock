# EARS Requirements — S02: Three-State Stock Health & Notifications

**Change ID:** `2026-12-s02-salud-stock-notificaciones` · **Artifact:** `ears.md` (derived) · **Season status:** `APPROVED_FOR_IMPLEMENTATION` — Checkpoint A approved (D-142); Checkpoint B approved (D-145).
**Derived from:** `spec.md` v1.2 (2026-12-02). **`spec.md` is the canonical source; this file is a derived, synchronized artifact and a second authority for nothing.** The normative text is copied verbatim from `spec.md`; if the two differ, `spec.md` prevails and this file must be regenerated. Markers (`[Qn]`, `[B4]`, `[RESOLVED-…]`, `[PLAN-Pnn]`) are preserved as written.
**Pattern:** the leading EARS keyword; further clauses inside a compound requirement are listed as secondary. **Verification:** automated tests per `spec.md` §6; test identifiers are assigned in `tasks.md`. **Normative-text digest:** `sha256:6f90ac2b2639821a…` (first 16 hex of the concatenated requirement texts).

## 1. Summary

| Domain | Requirements | Scenarios |
|---|---|---|
| HEALTH | 6 | 10 |
| NOTIF | 12 | 20 |
| NSEC | 5 | 7 |
| NAPI | 5 | 5 |
| NOPS | 4 | 5 |
| **Total** | **32** | **47** |

| EARS pattern (leading clause) | Count |
|---|---|
| Ubiquitous | 19 |
| Event-driven | 12 |
| State-driven | 0 |
| Option-driven | 0 |
| Unwanted behavior | 1 |
| **Total** | **32** |

## 2. Domain HEALTH — Stock classification

### REQ-HEALTH-001 — Three-state rule

- **Pattern:** Ubiquitous · **Secondary:** — · **Scenarios:** 3 (`AC-HEALTH-001.*`)

> THE SYSTEM SHALL classify an inventory record with a non-null minimum M as `CRITICO` when S <= M, `BAJO` when M < S <= 1.25 × M, and `OPTIMO` when S > 1.25 × M, using exact decimal arithmetic on the server and no rounding `[Q4]`.

### REQ-HEALTH-002 — Unclassified without a minimum

- **Pattern:** Event-driven · **Secondary:** — · **Scenarios:** 1 (`AC-HEALTH-002.*`)

> WHEN an inventory record has no applicable minimum (null), THE SYSTEM SHALL classify it as `SIN_MINIMO`, SHALL NOT open a critical episode for it, and SHALL keep `alerta_stock` false as today `[Q4]`.

### REQ-HEALTH-003 — Applicable minimum per inventory

- **Pattern:** Ubiquitous · **Secondary:** — · **Scenarios:** 2 (`AC-HEALTH-003.*`)

> THE SYSTEM SHALL use the catalog minimum (`catalogo_materiales.stock_minimo`) for General and FO records and the Unit override when set, otherwise the catalog minimum, for each Unit record; it SHALL classify each record independently and SHALL NOT introduce separate General/FO minimums `[Q6]`.

### REQ-HEALTH-004 — Single authoritative classification

- **Pattern:** Ubiquitous · **Secondary:** — · **Scenarios:** 2 (`AC-HEALTH-004.*`)

> THE SYSTEM SHALL return the stock state of every record in each inventory read response that today returns `alerta_stock`, SHALL keep `alerta_stock` with its current meaning (true exactly when the state is `CRITICO`), and the frontend SHALL display the returned state without computing thresholds itself `[Q4]`.

### REQ-HEALTH-005 — Status badges in existing views

- **Pattern:** Ubiquitous · **Secondary:** — · **Scenarios:** 1 (`AC-HEALTH-005.*`)

> THE SYSTEM SHALL show the state as a badge in the existing ALERTA STOCK column of the General, Inventario FO and Unit inventory tables (red Crítico, amber Bajo, green Óptimo, "—" when unclassified), following Option C colours, without changing columns, their order or any other part of those views `[B4]`.

### REQ-HEALTH-006 — Read-only classification

- **Pattern:** Ubiquitous · **Secondary:** — · **Scenarios:** 1 (`AC-HEALTH-006.*`)

> THE SYSTEM SHALL compute the state without writing stock, minimums, movements or audit records, and the existing "Alertas Stock" KPI SHALL keep counting `alerta_stock` rows.


## 3. Domain NOTIF — Episodes and notifications

### REQ-NOTIF-001 — Critical episode transitions

- **Pattern:** Event-driven · **Secondary:** Event-driven · **Scenarios:** 5 (`AC-NOTIF-001.*`)

> WHEN a committed change (a balance change, a minimum change, or a new inventory record) moves an inventory record into `CRITICO`, THE SYSTEM SHALL open a critical episode whose start time is the time of that transaction; WHEN a committed change moves it out of `CRITICO` (including to `SIN_MINIMO`) or removes the inventory record, THE SYSTEM SHALL close the episode with that transaction's time. Opening the notification bell SHALL NOT start an episode `[Q1, Q7]` `[RESOLVED-D1]`.

### REQ-NOTIF-002 — One active episode per record

- **Pattern:** Ubiquitous · **Secondary:** — · **Scenarios:** 1 (`AC-NOTIF-002.*`)

> THE SYSTEM SHALL enforce in the database at most one open episode per inventory record, so that concurrent or repeated processing cannot create duplicates `[Q3]`.

### REQ-NOTIF-003 — Critical-stock notification

- **Pattern:** Ubiquitous · **Secondary:** — · **Scenarios:** 2 (`AC-NOTIF-003.*`)

> THE SYSTEM SHALL produce exactly one critical-stock notification per episode, identifying its origin (the General section name, "Inventario FO", or the Unit name) and the material's short description; a new notification SHALL appear only for a new episode `[Q1]`.

### REQ-NOTIF-004 — Automatic resolution

- **Pattern:** Event-driven · **Secondary:** — · **Scenarios:** 1 (`AC-NOTIF-004.*`)

> WHEN an episode closes, or its material or its Unit is deactivated (`is_active = false`), THE SYSTEM SHALL stop returning its notification to every user, consistent with the inventory views that list only active records.

### REQ-NOTIF-005 — 24-hour expiry

- **Pattern:** Event-driven · **Secondary:** — · **Scenarios:** 2 (`AC-NOTIF-005.*`)

> WHEN 24 hours have elapsed since a notification's emission time, measured by the database clock, THE SYSTEM SHALL stop returning it; expiry SHALL NOT close the episode, SHALL NOT produce a new notification while the episode remains open, and SHALL NOT change the record's state or badge `[Q1]`.

### REQ-NOTIF-006 — Transfer notification

- **Pattern:** Event-driven · **Secondary:** — · **Scenarios:** 2 (`AC-NOTIF-006.*`)

> WHEN a `TEAMS` transfer into a Unit is confirmed, THE SYSTEM SHALL provide one transfer notification for that movement, derived from the existing confirmed-transfer records, naming the destination Unit and the confirmation time and listing no materials or quantities; returns (`DEVOL`) and drafts SHALL NOT produce notifications `[Q3]`.

### REQ-NOTIF-007 — Cancellation keeps the notice

- **Pattern:** Event-driven · **Secondary:** — · **Scenarios:** 1 (`AC-NOTIF-007.*`)

> WHEN a confirmed transfer is later cancelled, THE SYSTEM SHALL keep its transfer notification subject to the normal read, delete and expiry rules, SHALL show the transfer's current status "Cancelada" on it, and SHALL NOT remove it silently `[Q3]` `[RESOLVED-A3]`.

### REQ-NOTIF-008 — Per-user read

- **Pattern:** Event-driven · **Secondary:** — · **Scenarios:** 1 (`AC-NOTIF-008.*`)

> WHEN a user marks a visible notification as read, THE SYSTEM SHALL record it as read for that user only; repeating the action SHALL have no further effect `[Q2]`.

### REQ-NOTIF-009 — Per-user delete after read

- **Pattern:** Event-driven · **Secondary:** Unwanted behavior · **Scenarios:** 2 (`AC-NOTIF-009.*`)

> WHEN a user deletes a visible notification they have read, THE SYSTEM SHALL hide it for that user only; IF the notification is unread, THEN THE SYSTEM SHALL reject the deletion with a business error and change nothing. Deleting a critical-stock notification SHALL NOT close its episode or change the badge `[Q2]`.

### REQ-NOTIF-010 — Separation from audit evidence

- **Pattern:** Ubiquitous · **Secondary:** — · **Scenarios:** 1 (`AC-NOTIF-010.*`)

> THE SYSTEM SHALL keep notifications, episodes and per-user state separate from `auditoria_eventos` and `actas_reportes`; no notification operation (creation, read, delete, expiry, resolution) SHALL insert, update or delete audit or acta records `[Q7]`.

### REQ-NOTIF-011 — Notification bell

- **Pattern:** Ubiquitous · **Secondary:** — · **Scenarios:** 1 (`AC-NOTIF-011.*`)

> THE SYSTEM SHALL show a bell in the top header to the left of the user menu, with a counter equal to the caller's number of visible notifications and a popover listing each one (origin and material description, or destination Unit and "Cancelada" when the transfer was cancelled; emission time; read state) with a "Leída" action and a delete (trash) action enabled only for read items; labels in Spanish; empty state "Sin notificaciones pendientes".

### REQ-NOTIF-012 — Bell refresh

- **Pattern:** Ubiquitous · **Secondary:** — · **Scenarios:** 1 (`AC-NOTIF-012.*`)

> THE SYSTEM SHALL refresh the bell from the server when the application loads, after the user's own confirmed transfer, and periodically while the session is active at the interval `[PLAN-P01]`, using only the existing backend API.


## 4. Domain NSEC — Visibility and tenant security

### REQ-NSEC-001 — Notification-level authorization

- **Pattern:** Ubiquitous · **Secondary:** — · **Scenarios:** 2 (`AC-NSEC-001.*`)

> THE SYSTEM SHALL return a notification only when the caller is authorized for its origin: General with `inv_general.ver`; FO with `inv_fo.ver`; a Unit with `unidad_inv.ver` and access to that Unit under the S01 Unit-scope rule (OA within its organization); a transfer notification with access to the destination Unit under the same rule `[Q5]`.

### REQ-NSEC-002 — Current permissions apply

- **Pattern:** Ubiquitous · **Secondary:** — · **Scenarios:** 1 (`AC-NSEC-002.*`)

> THE SYSTEM SHALL evaluate visibility on every request with the caller's current permissions and Unit assignments, so that granted or revoked access takes effect on the next read `[Q5]`.

### REQ-NSEC-003 — Tenant isolation

- **Pattern:** Ubiquitous · **Secondary:** Unwanted behavior · **Scenarios:** 1 (`AC-NSEC-003.*`)

> THE SYSTEM SHALL store episodes and per-user state in the tenant's operational database, SHALL resolve the tenant and account only from the session principal, SHALL accept no client-supplied organization or account selector, and IF the principal has no organization, THEN THE SYSTEM SHALL fail closed as for other tenant routes `[Q5, Q7]`.

### REQ-NSEC-004 — Action authorization and existence hiding

- **Pattern:** Unwanted behavior · **Secondary:** — · **Scenarios:** 2 (`AC-NSEC-004.*`)

> IF a user reads or deletes a notification that is not visible to them, or that does not exist, THEN THE SYSTEM SHALL return the same not-found error and change nothing; state-changing operations SHALL require the S01 CSRF token, and no new permission SHALL be introduced.

### REQ-NSEC-005 — Minimal content

- **Pattern:** Ubiquitous · **Secondary:** — · **Scenarios:** 1 (`AC-NSEC-005.*`)

> THE SYSTEM SHALL include in a notification only its identifier, type, origin or destination label, material short description (critical-stock only), cancellation status (transfer only), emission time and the caller's read state; it SHALL NOT include quantities, balances, other users' state or actor identities.


## 5. Domain NAPI — API

### REQ-NAPI-001 — Additive stock state field

- **Pattern:** Ubiquitous · **Secondary:** — · **Scenarios:** 1 (`AC-NAPI-001.*`)

> THE SYSTEM SHALL add the stock state as a new response field (values `CRITICO`, `BAJO`, `OPTIMO`, `SIN_MINIMO`) to the existing inventory read responses that carry `alerta_stock`, without renaming, removing or retyping any existing field, route or status code.

### REQ-NAPI-002 — List notifications

- **Pattern:** Event-driven · **Secondary:** — · **Scenarios:** 1 (`AC-NAPI-002.*`)

> WHEN an authenticated tenant user requests notifications, THE SYSTEM SHALL return their visible notifications ordered by emission time, newest first, with the total visible count, capped at `[PLAN-P02]` items.

### REQ-NAPI-003 — Mark read

- **Pattern:** Event-driven · **Secondary:** — · **Scenarios:** 1 (`AC-NAPI-003.*`)

> WHEN an authenticated tenant user marks a visible notification as read, THE SYSTEM SHALL apply REQ-NOTIF-008 and return success idempotently.

### REQ-NAPI-004 — Delete

- **Pattern:** Event-driven · **Secondary:** — · **Scenarios:** 1 (`AC-NAPI-004.*`)

> WHEN an authenticated tenant user deletes a visible notification, THE SYSTEM SHALL apply REQ-NOTIF-009, using the existing `{"error": {"code", "message", "coordinates"}}` envelope for rejections.

### REQ-NAPI-005 — Contract governance

- **Pattern:** Ubiquitous · **Secondary:** — · **Scenarios:** 1 (`AC-NAPI-005.*`)

> THE SYSTEM SHALL record the S02 contract changes as an owner-approved diff and freeze the resulting snapshot under `hashrelation/s02/`, leaving the S01 snapshot and its evidence unchanged; operation paths are fixed in `[PLAN-P03]`.


## 6. Domain NOPS — Non-functional

### REQ-NOPS-001 — Offline operation

- **Pattern:** Ubiquitous · **Secondary:** — · **Scenarios:** 1 (`AC-NOPS-001.*`)

> THE SYSTEM SHALL operate notifications with the existing PostgreSQL databases and backend only, without message brokers, schedulers, push channels, email, SMS or any external service.

### REQ-NOPS-002 — Atomic episode bookkeeping

- **Pattern:** Ubiquitous · **Secondary:** — · **Scenarios:** 1 (`AC-NOPS-002.*`)

> THE SYSTEM SHALL commit each episode transition in the same transaction as the change that causes it, including the removal of an inventory record, so that a rolled-back change leaves no episode transition and a committed change never lacks one `[RESOLVED-D1]`.

### REQ-NOPS-003 — Existing workflows unchanged

- **Pattern:** Ubiquitous · **Secondary:** — · **Scenarios:** 1 (`AC-NOPS-003.*`)

> THE SYSTEM SHALL produce, for transfers, returns, cancellations, consumption closures, adjustments, FO loads and minimum edits, the same balances, movements, audit events and responses as before S02, apart from the added state field `[B4]`.

### REQ-NOPS-004 — Tenant database migration and activation

- **Pattern:** Event-driven · **Secondary:** — · **Scenarios:** 2 (`AC-NOPS-004.*`)

> WHEN S02 is activated on a tenant database by one reversible migration applied through the existing per-tenant migration process, THE SYSTEM SHALL leave existing tables' data unaltered, SHALL open one episode for each record already `CRITICO`, with start time equal to the activation transaction's time and marked as initialized at activation (its true start is unknown and SHALL NOT be backdated), and SHALL produce exactly one notification for each such episode `[RESOLVED-A2]`.
