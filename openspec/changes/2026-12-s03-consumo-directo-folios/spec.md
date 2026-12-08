# Specification — S03: Direct Unit Consumption, Folios & Activities

**Change ID:** `2026-12-s03-consumo-directo-folios` · **Status:** DRAFT, submitted for Checkpoint AB · **Revision:** v1.0 (2026-12-08)
**Canonical source:** this file is canonical. `ears.md` is derived from it; `plan.md` holds mechanisms.
**Convention:** `REQ-<DOMAIN>-<NNN>`, scenarios `AC-<DOMAIN>-<NNN>.<k>`. Domains: `CDIR` (direct consumption), `FOLIO`, `ACTV` (activities), `CSEC` (security), `CUI` (UI), `COPS` (operations/contract). Markers `[D1]`–`[D6]`, `[#1]`–`[#7]` refer to the owner decisions in `proposal.md` §3.

## 1. Purpose
Close a Unit consumption in one direct, atomic, idempotent step that issues a stable Unit folio, and link each activity to one folio.

## 2. Scope
As in `proposal.md` §4.

## 3. Glossary
- **Closure:** one committed consumption of a Unit: a `seguimientos` row in `CERRADA` state with its lines.
- **Folio:** the consumption identifier `C-NNNN`, unique per tenant, issued once per closure.
- **Stored lines:** the materials, quantities and frozen `valor_unitario` recorded with a folio.
- **Pending folio:** a folio without an activity.

## 4. Fixed constraints
- PostgreSQL decides stock, folios and frozen values; balances never go negative (principle 3).
- Audit, actas, activities and folios are append-only.
- Identity, tenant and RBAC follow the S01 mechanisms (principle 5).
- `TEAMS`/`DEVOL` are unchanged.

## 5. Requirements

### 5.1 Domain CDIR — direct consumption

### Requirement: REQ-CDIR-001 Direct closure without a draft
WHEN an authorized user confirms "Cerrar consumo" for a Unit, THE SYSTEM SHALL register a closed consumption in one transaction without creating an `ABIERTA` record `[D1]`.

#### Scenario: AC-CDIR-001.1 No draft row
- **WHEN** a valid direct closure commits
- **THEN** exactly one `CERRADA` record with its lines exists for it, and no `ABIERTA` record was ever written

#### Scenario: AC-CDIR-001.2 Retired routes
- **WHEN** a client calls `POST /equipos/{id}/seguimientos` or `POST .../agregar-todo`
- **THEN** the route does not exist and nothing is written

### Requirement: REQ-CDIR-002 Line validation
WHEN a closure is submitted, THE SYSTEM SHALL reject the whole request unless the Unit is active, there is at least one line, every material is active and appears once, and every quantity is > 0 with at most 3 decimals `[D4]`.

#### Scenario: AC-CDIR-002.1 Repeated material
- **WHEN** two lines name the same material
- **THEN** the closure is rejected and nothing is written

#### Scenario: AC-CDIR-002.2 Non-positive or over-precise quantity
- **WHEN** a quantity is 0, negative or has 4 decimals
- **THEN** the closure is rejected and nothing is written

### Requirement: REQ-CDIR-003 Atomic decrement against authoritative stock
WHEN a closure is confirmed, THE SYSTEM SHALL check every line against the locked Unit balance and either decrement every line exactly once or persist nothing.

#### Scenario: AC-CDIR-003.1 Multi-line success
- **WHEN** a 3-line closure is within stock
- **THEN** each of the 3 Unit balances drops by exactly its quantity

#### Scenario: AC-CDIR-003.2 One line insufficient
- **WHEN** one line exceeds its Unit balance (a missing balance row counts as 0)
- **THEN** the request is rejected and the balances, audit, acta, folio and lines are unchanged

### Requirement: REQ-CDIR-004 Concurrent closures
WHILE closures for the same Unit run concurrently, THE SYSTEM SHALL never let their combined consumption exceed the stock or drive a balance negative.

#### Scenario: AC-CDIR-004.1 Overspend race
- **WHEN** two concurrent closures each need 6 of a balance of 10
- **THEN** exactly one commits, the other is rejected, and the balance ends at 4

### Requirement: REQ-CDIR-005 Mandatory idempotency key
WHEN a direct closure is submitted, THE SYSTEM SHALL require an idempotency key and return the original result, without a second consumption, for a repeat of that key by the same actor `[#1]`.

#### Scenario: AC-CDIR-005.1 Retry
- **WHEN** the same actor resends a committed closure with the same key
- **THEN** the original folio and result are returned and stock is decremented once

#### Scenario: AC-CDIR-005.2 Concurrent duplicate
- **WHEN** two requests with the same key run concurrently
- **THEN** one consumption and one folio exist, and both responses carry that folio

#### Scenario: AC-CDIR-005.3 Missing key
- **WHEN** the key is absent or empty
- **THEN** the request is rejected with a validation error and nothing is written

#### Scenario: AC-CDIR-005.4 Another actor's key
- **WHEN** a different actor reuses the key
- **THEN** the request is rejected with 409 without disclosing the original result

### Requirement: REQ-CDIR-006 Audit and acta in the closing transaction
WHEN a closure commits, THE SYSTEM SHALL write one audit event per line and one CONSUMO acta snapshot in the same transaction.

#### Scenario: AC-CDIR-006.1 Evidence
- **WHEN** a 2-line closure commits
- **THEN** 2 line audit events and 1 CONSUMO acta referencing the closure exist; on rollback none exist

### Requirement: REQ-CDIR-007 Legacy drain
WHILE a Unit has an `ABIERTA` record created before S03, THE SYSTEM SHALL allow it to be closed through the existing close route, issuing a folio, and SHALL offer no way to create new `ABIERTA` records `[D1]`.

#### Scenario: AC-CDIR-007.1 Drain an open record
- **WHEN** an existing `ABIERTA` record is closed via `POST .../seguimientos/{id}/cerrar`
- **THEN** it becomes `CERRADA` with a new folio, as in REQ-FOLIO-001

### Requirement: REQ-CDIR-008 No reversal
THE SYSTEM SHALL provide no operation that reopens, cancels, edits or deletes a closed consumption or its folio `[D1][#3]`.

#### Scenario: AC-CDIR-008.1 Immutable folio
- **WHEN** an `UPDATE` or `DELETE` is attempted on a folio row
- **THEN** the database rejects it, and no API route offers such an action

### 5.2 Domain FOLIO

### Requirement: REQ-FOLIO-001 Folio issuance
WHEN a closure commits, THE SYSTEM SHALL assign it exactly one folio `C-` + number (at least 4 digits, never truncated), unique within the tenant and consecutive among committed closures `[D2]`.

#### Scenario: AC-FOLIO-001.1 Format
- **WHEN** folio numbers 1 and 10000 are issued
- **THEN** they read `C-0001` and `C-10000`

#### Scenario: AC-FOLIO-001.2 Concurrent issuance
- **WHEN** two closures for different Units commit concurrently
- **THEN** they get distinct consecutive numbers

#### Scenario: AC-FOLIO-001.3 Rollback consumes no number
- **WHEN** a closure is rejected
- **THEN** the next committed closure gets the number following the last committed one

### Requirement: REQ-FOLIO-002 Stored folio content
WHEN a folio is issued, THE SYSTEM SHALL store, append-only, its Unit, closure, acta, closure time and stored lines, including `valor_unitario` frozen at closure `[D4]`.

#### Scenario: AC-FOLIO-002.1 Price change after closure
- **WHEN** a material's catalog `valor_unitario` changes after closure
- **THEN** the folio's stored lines keep the closure-time value

### Requirement: REQ-FOLIO-003 Backfill of closed history
WHEN migration `0033` runs, THE SYSTEM SHALL issue one folio to every existing `CERRADA` record in (`closed_at`, `id`) order, with a null `valor_unitario`, and leave `R` folios, actas and activities unchanged `[D2][D4]`.

#### Scenario: AC-FOLIO-003.1 Order
- **WHEN** three closed records with increasing `closed_at` are migrated
- **THEN** they receive `C-0001`, `C-0002` and `C-0003` in that order

#### Scenario: AC-FOLIO-003.2 History untouched
- **WHEN** the migration completes
- **THEN** the row counts and contents of `actas_reportes`, `actividades_reportes` and `auditoria_eventos` are unchanged

### Requirement: REQ-FOLIO-004 Closure result
WHEN a direct closure commits, THE SYSTEM SHALL return its `folio`, `folio_num`, `acta_id`, closure id, closure time and stored lines `[D5]`.

#### Scenario: AC-FOLIO-004.1 Response
- **WHEN** a closure commits
- **THEN** the response carries a folio and an `acta_id` that `/reportes/consumo?acta_id=` can export

### Requirement: REQ-FOLIO-005 Folio list and detail
WHEN an authorized user reads a Unit's folios, THE SYSTEM SHALL list that Unit's folios newest first, each with its local date and linked activity `R` folio or none, and SHALL return a folio's stored lines rather than current stock.

#### Scenario: AC-FOLIO-005.1 List
- **WHEN** a Unit has 3 folios, one with an activity
- **THEN** the list shows 3 entries newest first, and only that one carries an `R` folio

#### Scenario: AC-FOLIO-005.2 Stored lines
- **WHEN** Unit stock changes after a closure
- **THEN** that folio's detail still shows the closure quantities

### 5.3 Domain ACTV — activities

### Requirement: REQ-ACTV-001 Mandatory one-to-one link
WHEN an activity is confirmed, THE SYSTEM SHALL require a folio of the same Unit that has no activity yet `[D3]`.

#### Scenario: AC-ACTV-001.1 Second activity
- **WHEN** an activity is submitted for a folio that already has one
- **THEN** it is rejected with 409

#### Scenario: AC-ACTV-001.2 Another Unit's closure
- **WHEN** an activity names a closure of another Unit
- **THEN** it is rejected with 404 and nothing is written

### Requirement: REQ-ACTV-002 Price copied from the folio
WHEN an activity is confirmed, THE SYSTEM SHALL copy each line's `valor_unitario` from the folio, and SHALL use the catalog value at confirmation only when the folio's value is null (backfilled folios) `[D4]`.

#### Scenario: AC-ACTV-002.1 Frozen price
- **WHEN** the catalog price changes between closure and activity
- **THEN** the activity carries the closure-time price

#### Scenario: AC-ACTV-002.2 Backfilled folio
- **WHEN** an activity is confirmed on a backfilled folio
- **THEN** it carries the catalog price at confirmation, as before S03

### Requirement: REQ-ACTV-003 Existing activity behavior preserved
THE SYSTEM SHALL keep the existing activity fields, `R` folio numbering, history and activity XLSX report unchanged.

#### Scenario: AC-ACTV-003.1 Regression
- **WHEN** the existing activity and activity-report suites run
- **THEN** they pass without changes to their assertions, apart from the price source in REQ-ACTV-002

### 5.4 Domain CSEC — authorization and scoping

### Requirement: REQ-CSEC-001 Roles and permissions
WHEN a consumption, activity or folio operation is requested, THE SYSTEM SHALL require Unit membership (organization admin exempt) plus `consumo.operar` to close, `actividades.crear` to register and `actividades.ver` to read folios, with the role matrix unchanged and no new MFA step-up `[D6]`.

#### Scenario: AC-CSEC-001.1 Defaults
- **WHEN** a default Técnico and a default Supervisor who are members of the Unit try to close
- **THEN** the Técnico succeeds and the Supervisor gets 403

#### Scenario: AC-CSEC-001.2 Folio read permission
- **WHEN** a Unit member without `actividades.ver` lists folios
- **THEN** the response is 403

### Requirement: REQ-CSEC-002 Unit and tenant scoping
IF a request names a folio or closure outside the caller's authorized Unit or tenant, THEN THE SYSTEM SHALL deny it without revealing that it exists.

#### Scenario: AC-CSEC-002.1 Crafted folio of another Unit
- **WHEN** a member of Unit A requests `/equipos/A/folios/{n}` for a folio of Unit B
- **THEN** the response is 404

#### Scenario: AC-CSEC-002.2 Non-member and other tenant
- **WHEN** a non-member requests Unit A's folios, or a user of tenant X requests tenant Y's folios
- **THEN** the non-member gets 403 and tenant Y's database is never queried

### 5.5 Domain CUI — operator interface (Spanish labels)

### Requirement: REQ-CUI-001 Unit tab names
THE SYSTEM SHALL label the Unit tabs **Inventario**, **Configuración**, **Consumo** and **Actividades** `[#5]`.

#### Scenario: AC-CUI-001.1 Tabs
- **WHEN** the Unit page renders
- **THEN** those four labels appear and `Consulta`, `CONSUMO` and `ACTIVIDADES` do not

### Requirement: REQ-CUI-002 Direct Consumo form
WHEN the user opens Consumo, THE SYSTEM SHALL offer the existing positive-stock material selector with add/edit/remove lines, and a confirmed **Cerrar consumo** action instead of "Crear Seguimiento". "Agregar todo" adds the missing materials with blank quantities `[#2]`.

#### Scenario: AC-CUI-002.1 Agregar todo
- **WHEN** "Agregar todo" is pressed
- **THEN** every stocked material missing from the draft is added with an empty quantity

#### Scenario: AC-CUI-002.2 Single step
- **WHEN** the user fills the lines and confirms "Cerrar consumo"
- **THEN** one closure request is sent and no "Crear Seguimiento" step exists

### Requirement: REQ-CUI-003 Closure result and acta export
WHEN a closure succeeds, THE SYSTEM SHALL show its folio and an **Exportar acta** button that exports that acta. An export failure shows an error, stays retryable and changes no stock `[D5]`.

#### Scenario: AC-CUI-003.1 Result
- **WHEN** a closure succeeds
- **THEN** the folio is shown and "Exportar acta" requests that `acta_id`

#### Scenario: AC-CUI-003.2 Export failure
- **WHEN** the export request fails
- **THEN** an error is shown, the button stays enabled and no closure request is resent

### Requirement: REQ-CUI-004 SOLICITANTE(S) field
THE SYSTEM SHALL label the activity requester field **SOLICITANTE(S)** with the placeholder `Ej. Acelmo Hernández, Guillermina Juárez, Organización - Nombre`.

#### Scenario: AC-CUI-004.1 Label and placeholder
- **WHEN** the Actividades form renders
- **THEN** the label and placeholder match exactly

### Requirement: REQ-CUI-005 FOLIO selector
WHEN Actividades opens for a Unit, THE SYSTEM SHALL show a **FOLIO** select at the upper right of MATERIALES CONSUMIDOS. It lists only that Unit's folios from the API, defaults to the newest pending one, and shows the selected folio's stored lines. A folio that already has an activity is shown read-only with its `R` folio `[D3]`.

#### Scenario: AC-CUI-005.1 Default and change
- **WHEN** the Unit has pending folios and the user selects another folio
- **THEN** the newest pending folio is preselected, and the table switches to the selected folio's stored lines

#### Scenario: AC-CUI-005.2 Registered folio
- **WHEN** a folio with an activity is selected
- **THEN** its `R` folio is shown and the form cannot be submitted

#### Scenario: AC-CUI-005.3 No mock data
- **WHEN** the API returns no folios
- **THEN** the select is empty with a notice, and no sample folios or materials appear

### 5.6 Domain COPS — operations and contract

### Requirement: REQ-COPS-001 Report after commit, independent of download
THE SYSTEM SHALL produce the consumption XLSX only from a committed acta, on demand and repeatably, and SHALL never change stock or consumption when an export fails or repeats `[D5]`.

#### Scenario: AC-COPS-001.1 No report from a failed closure
- **WHEN** a closure rolls back
- **THEN** no acta exists to export

#### Scenario: AC-COPS-001.2 Repeated export
- **WHEN** one acta is exported three times, one attempt failing
- **THEN** stock, lines and folios are unchanged

### Requirement: REQ-COPS-002 Business dates in P2_REPORTES_TZ
THE SYSTEM SHALL derive every business date of S03 closures, folios and consumption reports (record date, folio date, report filters and document date) in `P2_REPORTES_TZ` `[D4]`.

#### Scenario: AC-COPS-002.1 Late-night closure
- **WHEN** a closure commits at 23:30 in `America/Mexico_City` (05:30 UTC the next day)
- **THEN** its record date, folio date and `desde`/`hasta` report filter match the local day

### Requirement: REQ-COPS-003 Tenant migration and revision pin
WHEN migration `0033` is applied to a tenant database at `0032`, THE SYSTEM SHALL create the S03 objects and backfill in that database only, and SHALL deny tenants not at `0033` (fail-closed) `[#7]`.

#### Scenario: AC-COPS-003.1 Upgrade and pin
- **WHEN** `0033` is applied on a disposable cluster
- **THEN** the upgrade and downgrade succeed, and a tenant left at `0032` is denied

### Requirement: REQ-COPS-004 Contract governance
THE SYSTEM SHALL freeze the S03 OpenAPI contract under `hashrelation/s03/` after the owner approves its exact diff, leaving `hashrelation/s01/` and `s02/` byte-identical `[#6]`.

#### Scenario: AC-COPS-004.1 Freeze
- **WHEN** the S03 contract test runs
- **THEN** the live export equals the S03 snapshot, and the S01/S02 sha256 values are unchanged

### Requirement: REQ-COPS-005 Regression
THE SYSTEM SHALL keep the existing inventory, transfer (`TEAMS`/`DEVOL`), audit, S01 and S02 suites green.

#### Scenario: AC-COPS-005.1 Full regression
- **WHEN** the full backend, SQL and frontend suites run at Checkpoint C
- **THEN** all pass, and changed assertions are limited to the S03 deltas
