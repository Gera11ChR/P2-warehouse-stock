# Plan — S01: Identity, Tenant, Authentication & RBAC

> **Owner-approved T21A amendment (2026-11-11, D-101):** organization lifecycle correction and technical contract below are approved for planning. T1–T20 remain APPROVED; T21 remains `AWAITING_OWNER_APPROVAL` with AC-P09-C partial. T21A is `PENDING`, not implemented or authorized to start. The T21A-only dependency exception in `tasks.md` permits future expressly authorized execution before T21 approval; T22 requires both T21 and T21A APPROVED. This annotation supersedes historical execution summaries only for this amendment.

> **Status: APPROVED at Checkpoint B (owner, 2026-11-04, D-032).** Checkpoint A is closed. Owner message: "Apruebo Checkpoint B. Autorizo iniciar T1". Execution is limited to T1; each subsequent task needs its own express authorization under the execution protocol in `tasks.md`.

**Change:** `2026-11-s01-identidad-tenant-rbac` · **Baseline:** `spec.md` v3.1 (59 active requirements, Annex A-v4 matrix) · **Method:** backend-first, simplest mechanism that satisfies each requirement, reuse existing code, no anticipatory infrastructure.
**Facts used** come from a static read of the code on 2026-11-04 (`backend/app/security.py`, `db.py`, `main.py`, `config.py`, `alembic/env.py`, `tests/conftest.py`, the 14 routers, `frontend/src/services/api.ts`, `App.tsx`, `Header.tsx`, `Sidebar.tsx`); nothing was executed.

## 1. Architecture in one page

```text
Browser (React) --cookie p2_session + X-CSRF-Token--> FastAPI
                                                         |
              get_principal (cookie -> session row -> account -> org state) ---> dms_control (PostgreSQL)
                    |                                                            accounts, sessions, permissions,
                    v                                                            organizations(+registry), security_audit,
   authorize (route -> permission table, default deny)                           legacy_actor_map, provisioning_requests,
                    |                                                            migration_manifest
                    v
   tenant session (engine cache keyed by registry entry) ----> p2  (Tenant #1 "dms-telecom", in place)
                                                          \--> dms_<slug>  (each new tenant, own database)
Local CLI (infrastructure operator) --privileged credentials--> provisioning service, activation, recovery, migrations, backups
```

Why this is enough: today every router already receives two dependencies — `ActorDep = Depends(get_current_actor)` and `SessionDep = Depends(get_session)` (14 routers, `app/api/v1/*.py`), and `get_current_actor` is the only place that opens its own database session. Replacing those **two** functions (not the routers) gives authentication, tenant routing and per-request authorization; the routers keep their handlers and receive one new router-level dependency (`authorize`). The stock engine (`fn_*`), ledgers, reports and the tenant schema stay as they are.

## 2. Data model

### 2.1 Control database `dms_control` (new Alembic chain `backend/alembic_control/`, own `alembic_control.ini`)

| Table | Purpose (only what a requirement needs) |
|---|---|
| `organizations` | tenant registry: `id uuid`, `slug` (unique), `display_name`, `db_name`, `db_host`, `db_port`, `runtime_role`, `state` (CHECK in PROVISIONING, PENDING_ADMIN_ACTIVATION, ACTIVE, FAILED, SUSPENDED), `failed_step`, timestamps. No password here. |
| `accounts` | `id uuid`, `login` (unique on `lower(login)` — global, C22), `display_name`, `role` (CHECK PA, OA, SZ, TC), `organization_id` (NULL only for PA; CHECK role=PA ⇔ NULL), `active`, `password_hash` (NULL until CLI activation), `totp_secret_enc`, `totp_last_step`, timestamps. One organization per account by construction (REQ-TENANT-008). |
| `account_permissions` | `(account_id, permission)` rows = the configurable SZ/TC grants (initial values from the register of Annex A-v4 §12.2). OA and PA have fixed permissions from code and no rows. |
| `sessions` | `token_hash` (SHA-256), `account_id`, `csrf_hash`, `persistent`, `created_at`, `last_seen_at`, `expires_at` (absolute), `revoked_at`, `elevated_until`, `totp_failures`. |
| `security_audit` | append-only central ledger (`id`, `at`, `organization_id` NULL, `actor`, `event`, `result`, `target`, `details jsonb`, `correlation_id`); triggers reject UPDATE/DELETE/TRUNCATE (same pattern as `tg_ledger_*`) and the runtime role has only INSERT/SELECT. Login-failure counters are queries over this table (no separate attempts table). |
| `legacy_actor_map` | `legacy_actor` → `account_id`, filled at cutover from the owner-supplied list (REQ-MIGR-007). |
| `provisioning_requests` | what the panel/CLI asked for (`slug`, `display_name`, first-OA login id and name, `requested_by`, `status`, `result`). The web process only INSERTs and SELECTs here. |
| `migration_manifest` | one row per (rollout, database): from/to revision, dry-run flag, outcome, error, timestamps (REQ-MIGR-003). |

### 2.2 Tenant databases (existing chain `backend/alembic/`)
- One additive revision **0031**: `equipos_integrantes.account_id uuid NULL` (+ index). The legacy `usuario` text stays; no cross-database FK. Nothing dropped; `administradores`, `actor_almacen_scopes` and the vestigial tables stay untouched and unused (REQ-MIGR-009).
- `alembic/env.py` accepts `-x tenant_url=...` (falls back to `DATABASE_URL`) so the migration runner can target each database; `EXPECTED_TENANT_REVISION` (a constant next to the chain) is what the application requires.
- `app.actor` (`set_config`) keeps working: `ActorContext.actor_id` becomes the account login, so operational audit attribution is unchanged in form.

## 3. Backend design (new code grouped in four small packages)

| Package | Content |
|---|---|
| `app/control/` | control engine/session, queries, `security_audit` writer |
| `app/auth/` | Argon2id, sessions, CSRF, throttling, TOTP, permission constants/ceilings, `get_principal`, `authorize`, `/auth` router |
| `app/tenancy/` | registry lookup, engine cache and tenant `get_session` |
| `app/provisioning/` | service, CLI (`python -m app.provisioning …`), migration runner, runner for panel requests |

### 3.1 Request flow
1. `get_principal`: reads `p2_session`, hashes it, loads session+account+organization in the control database; rejects (401) when missing, revoked, expired by idle or absolute limit, or account inactive; a non-ACTIVE organization is rejected with the existing T16 `403 TENANT_NOT_ACTIVE` (PA has no organization). Updates `last_seen_at`; for non-GET checks `X-CSRF-Token` and `Origin`. No tenant connection is opened before this succeeds (REQ-AUTHN-001). This precision preserves approved T16 behavior rather than changing its error contract.
2. `authorize` (router-level dependency added in `main.py`): looks up `(method, route template)` in `ROUTE_PERMISSIONS`; **absent = 403** (default deny); checks the principal's permission set (OA and PA fixed by role, SZ/TC from `account_permissions`) and, for routes marked `mfa=True`, `elevated_until > now`.
3. `get_current_actor` returns the existing `ActorContext` shape, extended with `account_id`, `role`, `permissions`, `organization_id`; `es_admin` is true for OA, so the `require_admin` call sites keep working. `actor_id` = login.
4. `get_session` yields a session from the engine of the principal's organization (PA → 403, no tenant). The tenant is taken only from the principal's membership (REQ-ROUTE-001); no header, path or query can select it.

### 3.2 Permission model (Annex A-v4 as data)
Permission codes: `inv_general.ver`, `inv_fo.ver`, `inv_stock.admin`, `catalogo.ver`, `catalogo.admin`, `unidades.ver`, `unidades.admin`, `unidad_inv.ver`, `unidad_config.write`, `transferencias.operar`, `movimiento.cancelar`, `consumo.ver`, `consumo.operar`, `actividades.ver`, `actividades.crear`, `referencia.ver`, `referencia.write`, `reportes.ver`, `auditoria_op.ver`, `usuarios.admin`, `permisos.admin`, `auditoria_org.ver`, `plataforma.admin`, `auditoria_central.ver`. One Python module holds: role→fixed permissions, SZ/TC **initial** sets (the 14 values of Q5 + catalog «Ver») and **ceilings** (Annex A-v4 §12.1), and `ROUTE_PERMISSIONS`. A test parses Annex A-v4 and compares it with this data, so the approved matrix and the code cannot drift.

`ROUTE_PERMISSIONS` (routers → permission; "any of" where a page needs two):

| Routes | Permission |
|---|---|
| `GET /inventario/secciones*`, `/inventario/resumen-general`, `GET /inventario/secciones/{id}` | `inv_general.ver` or `inv_fo.ver` or `transferencias.operar` (section list for the transfer screen) |
| `POST /inventario/sumar-cantidad`, `/inventario/mover`, `/ajustes/*` | `inv_stock.admin` |
| `GET /fibra` | `inv_fo.ver` or `transferencias.operar`; `POST/PATCH/DELETE /fibra/*` → `inv_stock.admin` (`valor_unitario` stays admin-only inside the handler as today) |
| `GET /catalogo*` | `catalogo.ver`; `POST/PUT/PATCH/DELETE /catalogo*` → `catalogo.admin` |
| `GET /equipos`, `GET /equipos/{id}` | `unidades.ver` (+ Unit assignment filter for SZ/TC) |
| `POST/PATCH/DELETE /equipos…` (Unit admin, members) | `unidades.admin` |
| `GET /equipos/{id}/inventario` | `unidad_inv.ver` |
| `PATCH /equipos/{id}/inventario/{material}` (local config) | `unidad_config.write` |
| `…/seguimientos` GET | `consumo.ver`; POST (create/close/add-all) → `consumo.operar` |
| `…/actividades` GET / POST, `…/actividades/pendiente` | `actividades.ver` / `actividades.crear` |
| `…/referencia` GET / POST, PATCH, DELETE | `referencia.ver` / `referencia.write` |
| `/movimientos` (all methods incl. `/procesar`) | `transferencias.operar` (list/get filtered to movements whose Unit end is assigned, for SZ) |
| `POST /movimientos/{id}/cancelar` | `movimiento.cancelar` |
| `GET /reportes/*` | `reportes.ver` (+ Unit filter via `equipos_visibles`) |
| `GET /auditoria` | `auditoria_op.ver` |

### 3.3 Unit scope and transfers (Q2, Q3)
- `assert_equipo_access` reads `equipos_integrantes WHERE equipo_id AND account_id = ctx.account_id` (OA passes). `equipos_visibles` uses the same table.
- `assert_scope` (section scope) is replaced: for `TEAMS`/`DEVOL` the handler requires `transferencias.operar` and `assert_equipo_access` on the Unit end; the General/FO end is any section of the own tenant (the tenant database contains only that tenant). No direct General/FO write is reachable by SZ (those routes need `inv_stock.admin`). Stock mutation still goes only through `fn_procesar_movimiento` and the other PostgreSQL functions; no stock logic enters Python.
- `assert_authenticated` becomes "has a role" (the real check is `authorize`).

### 3.4 Sessions, cookies, CSRF, throttling, Argon2id
- Cookie `p2_session`: `HttpOnly; SameSite=Strict; Path=/`, no `Domain`; 32 random bytes, only the SHA-256 stored. `Secure` required unless `P2_ENV=development` **and** loopback; any other combination (or `P2_ENV` unset) fails startup. HTTPS is mandatory for LAN/remote use.
- Lifetimes (owner C5): normal 30 min idle / 8 h absolute; persistent 12 h idle / 7 d absolute; checked on every request.
- **Suspension policy (D-101; `spec.md` §9.4):** suspension gates subsequent operational requests; it does not automatically revoke sessions or pause/extend their lifetime. After reactivation, only independently valid, unexpired, unrevoked sessions with current account/resource authorization may regain access. Never restore revoked/expired sessions, roles, grants or assignments. Existing logout, deactivation, membership-revocation and recovery policies remain applicable; no new authentication-route exemption is introduced.
- CSRF: per-session random token (hash stored) returned by `/auth/login` and `/auth/me`, sent as `X-CSRF-Token` on every non-GET request; `Origin` must be in `ALLOWED_ORIGINS`. In memory only on the client.
- Throttling: 5 failed logins in 15 min lock the account 15 min; 20 per source address in 15 min block that source; generic responses; counted from `security_audit`. TOTP: 5 failures close the challenge (`sessions.totp_failures`); 3 closed challenges in 15 min block elevation 15 min.
- Argon2id: `argon2-cffi` `PasswordHasher()` defaults, `check_needs_rehash` on login; password length 12–128, no composition rules. The dependency is **not** installed or added before the compatibility check of task T2.

### 3.5 TOTP and recovery
- 30 s step, 6 digits, `valid_window=1`; `totp_last_step` rejects replay; elevation 5 min (`elevated_until`). Secret Fernet-encrypted with `P2_MFA_ENCRYPTION_KEY` (required outside development, no ephemeral key); key list supports rotation with `MultiFernet` by a documented manual step.
- The unused settings `P2_TOTP_WINDOW_SECONDS` and `P2_TOTP_LOCKOUT_SECONDS` have no consumer and an undefined meaning (not asserted to conflict with the 30 s interval): they are removed with the config change and replaced only by values code actually reads (`P2_MFA_ELEVATION_TTL_SECONDS` 300, `P2_TOTP_MAX_ATTEMPTS` 5 are kept).
- Enrollment happens only in the CLI (PA and OA). Recovery of an administrative account: CLI only, privileged infrastructure identity; revokes sessions, invalidates password and TOTP, forces re-enrollment, audits the OS user and target (REQ-AUTHN-014).

### 3.6 Tenant resolution and connections
- Registry lookup per request through the principal's `organization_id`; engines created lazily and cached (LRU 20): `pool_size=5`, `max_overflow=5`, `pool_recycle=1800`; each engine is bound to one registry entry and **disposed** when that entry's credential, state or location changes (checked by a version/`updated_at` comparison on lookup). Global ceiling = cached engines × 10, verified at startup to stay below 60 % of PostgreSQL `max_connections`. All of these are settings, not constants.
- Tenant runtime credentials: `P2_TENANT_SECRETS_FILE` (JSON `{slug: password}`, mode 0600, outside the repository). Missing entry, unreachable database, control outage, non-ACTIVE state or revision ≠ `EXPECTED_TENANT_REVISION` ⇒ 503/403 for that request only; never a fallback database (REQ-ROUTE-002).
- `app.db.SessionLocal`/`engine` remain only for tests and scripts; a static test asserts that no `app/` module other than `app/db.py` imports them, which removes the implicit "default tenant" (REQ-ROUTE-002).
- **T21A integration:** the lifecycle command uses only the control database and evicts the target's local cached engine after commit. Every subsequent operational authorization checks current central organization state before tenant checkout, including other workers and the early `get_principal` rejection path; that rejection must not bypass local cache eviction or required denial auditing. Reuse the existing cache/resolver mechanisms, without connecting to the suspended database. Other workers invalidate on their next state lookup; no process-local eviction is represented as cross-worker notification.
- **In-flight boundary (D-101):** operations already authorized before suspension commits may finish under existing transaction guarantees. New authorization against SUSPENDED fails closed. Pool disposal releases checked-in resources and does not promise immediate cancellation or instantaneous closure of checked-out connections. The existing lookup-based invalidation remains the design; no numeric wall-clock release deadline is established here. AC-ROUTE-007.1's missing numeric P13 bound remains an explicit clarification limitation, not a claimed timed guarantee or authorization for a new timer/worker mechanism.

### 3.7 Provisioning, lifecycle, CLI (REQ-PROV-*)
- **Lifecycle** `PROVISIONING → PENDING_ADMIN_ACTIVATION → ACTIVE ⇄ SUSPENDED`; `PROVISIONING → FAILED → (retry) PROVISIONING`. Idempotence key: slug; a retry reuses an existing database and roles; nothing is dropped automatically.
- **Service** (`app/provisioning/service.py`): validate request → create database `dms_<slug>` and roles → apply the tenant chain with the owner role → apply grants → metadata verification → register first OA (inactive, no credential) → state `PENDING_ADMIN_ACTIVATION`. Each step audits. The verification connects with a `dms_verify` role that has CONNECT and SELECT only on `alembic_version`/catalog views (REQ-PROV-012).
- **Two entry points, one engine:** the CLI calls the service; the panel INSERTs a `provisioning_requests` row and a runner (`python -m app.provisioning run-requests`, started by the operator, holding the privileged credential) executes it. The web process never holds privileged credentials (REQ-PROV-009).
- **Roles:** new tenants: `dms_<slug>_own` (owner/migrations), `dms_<slug>_rt` (runtime: no CREATEDB/CREATEROLE/SUPERUSER, CONNECT only to its database, DML + EXECUTE, **INSERT/SELECT only** on `auditoria_eventos`, `actas_reportes`, `actividades_reportes`). For `p2`, the existing `p2admin` stays owner/migration role (**no ownership move**, lower risk than the earlier idea) and `dms_p2_rt` is created with the same grant routine. Default privileges make future migration-created tables inherit the runtime grants.
- **CLI commands:** `init-control`, `create-platform-admin` (refuses if one exists), `adopt-tenant --slug dms-telecom --db p2` (no schema change except migration 0031 via the runner; metadata check; registers first-OA pending account; `PENDING_ADMIN_ACTIVATION`), `provision-tenant`, `activate-org-admin --tenant`, `recover-admin --login`, `migrate [--tenant|--all] [--dry-run]`, `run-requests`, `backup`/`restore-drill`. Password through a hidden prompt; TOTP secret shown once and never logged; activation confirmed by a valid TOTP code; the OS user is audited.

### 3.7.1 T21A — restricted control-plane lifecycle command (D-101)

**Canonical basis:** REQ-PROV-004, REQ-RBAC-002/005/009/012, REQ-AUTHN-004/006/009/012, REQ-ROUTE-002/003, Annex A-v4 R01 and AC-P09-C; owner clarifications in `spec.md` §9.4. This completes an approved capability omitted from the API plan; T19's accepted scope/evidence (D-072) is not reopened. The five states and all provisioning/CLI transitions remain unchanged.

- The endpoint supports only `ACTIVE → SUSPENDED` and `SUSPENDED → ACTIVE`. It cannot provision, retry, activate the first OA, reset credentials, change routing metadata or assign a role. No new application permission, table, state, schema migration or UI workflow is required.
- Reuse `plataforma.admin` (fixed PA only), register the route in `ROUTE_PERMISSIONS` and `ROUTE_MFA`, and retain the five-minute TOTP elevation and existing CSRF/Origin checks. OA/SZ/TC cannot acquire this capability through grants or payload fields. The web process may now update only the lifecycle `state`/`updated_at` through this command; the provisioning-request insert/select boundary and separation from privileged provisioning credentials remain intact.
- Use a small control-plane service (proposed `app/control/organizations.py`), the existing control session and central audit writer. In one central transaction: `SELECT … FOR UPDATE` the organization, validate the locked current source/target pair, conditionally update `state` and `updated_at`, insert one `organization` success event, then commit. PostgreSQL locks serialize duplicate/opposing commands; no Python mutex is the correctness boundary. Never use a tenant connection or distributed transaction.
- Audit actor comes from the authenticated PA. Record organization UUID, target, action, `before`/`after` states, timestamp, result and request correlation identifier, without credentials. If audit insertion or commit fails, roll back the mutation and return a safe failure. Invalid transitions and denied sensitive commands must retain committed denial evidence without committing state changes; exception unwinding must not erase that evidence. Cache invalidation is post-commit and must not fabricate a database rollback if it fails; surface/record cleanup failure while central-state checks remain authoritative.
- Verify the **actual control runtime role**, not fixture owner credentials: required central SELECT/row-lock access, UPDATE on `organizations.state`/`updated_at`, audit INSERT/SELECT and required sequence access must work; ledger UPDATE/DELETE/TRUNCATE and tenant connections/DDL remain unavailable to this command. Existing broader approved auth/account privileges are not redesigned. Fixtures' broad control-table DML is not deployment evidence. If a required runtime grant is absent, report its exact idempotent least-privilege delta and stop for owner authorization before changing grant/bootstrap code or applying real-cluster privileges; never substitute an owner/superuser URL. No migration is pre-authorized.
- Test state/audit rollback, serialized duplicate and opposing commands, current-state routing, warm-cache and early-principal denial, session persistence across suspension/reactivation, revoked/expired-session non-restoration, in-flight completion and cross-tenant preservation. Complete AC-P09-C via elevated PA request → operator runner/shared provisioning service → metadata-only verification → protected CLI first-OA activation → PA suspension/query; add reactivation coverage. PA HTTP calls open no tenant connection; privileged provisioning verification is separate and metadata-only. Direct fixture SQL cannot substitute for the lifecycle command.
- Future implementation paths: `app/api/v1/plataforma.py`, `app/schemas/plataforma.py`, `app/auth/permissions.py`, the control-plane service, narrowly necessary principal/resolver integration, `tests/test_organization_lifecycle_t21a.py`, and additive matrix/routing/auth coverage. Preserve all uncommitted T21 tests and existing assertions; any required alteration of an existing assertion must be submitted under the existing owner gate.

### 3.7.2 T26 — owner-authorized restricted account-administration repair

The owner explicitly authorizes correcting the reproduced 42501 failure without broadening direct runtime DML. Existing `dms_control_rt` INSERT/UPDATE/DELETE ceilings on `accounts`/`account_permissions` remain unchanged. Owner bootstrap installs only `EXECUTE` on `public.manage_organization_account(text,text,jsonb)`, a fixed-`search_path=pg_catalog`, explicitly qualified SECURITY DEFINER function owned by the control database owner; PUBLIC EXECUTE is revoked and unexpected object ownership is refused.

Caller-supplied actor/organization IDs or session elevation columns are not sufficient proof (the runtime already writes session rows). A genuine successful OA TOTP verification issues a short-lived HttpOnly, SameSite=Strict capability cookie bound to the account, organization, current session hash and expiration. Its MAC derives from the existing private persistent MFA configuration. The function verifies that proof independently, rechecks the current active OA/session and ACTIVE organization, and serializes organization administration. It permits only OA/SZ/TC creation and same-organization edits/configurable grants, rejects PA creation, self-change and protected/foreign fields, protects the last active OA, revokes deactivated sessions, and writes immutable before/after audit in the same SQL statement. Python retains its existing authorization, CSRF, validation and tenant Unit checks; no operational Unit/historical mapping is inferred by this entry point. The cookie is cleared on logout; revoked/expired sessions and forged SQL session rows cannot supply a valid capability.

The verifier key stays in a private 0600 local file managed by the authorized operator; an owner-only control table stores only its path, keeping clear signing secrets out of logical database dumps. Secret-file recovery must accompany the separate protected MFA/runtime configuration. Installation is idempotent, never silently rotates a key, and strict deployment verification fails if the persisted key disagrees with the application's configured key. The control Alembic head and tenant chain remain unchanged; this is bounded owner bootstrap support, not a new HTTP endpoint or a change to the frozen JSON contract. Positive/negative tests must use the real restricted runtime, including direct-SQL forgery, cross-organization/PA/self rejection, expiry/revocation, immutable audit and atomic rollback. Existing negative privilege assertions remain intact.

### 3.8 Migrations, cutover of `p2`, backups
- Order: control chain first, then tenants one by one; each result is its own `migration_manifest` row (A's success is never undone by B's failure); dry run prints the plan and changes nothing; a tenant whose revision differs from `EXPECTED_TENANT_REVISION` is blocked until migrated. No N-1 window.
- **`p2` cutover (non-destructive, additive):** (1) `pg_dump -Fc p2`, restore to an isolated database, record baseline (row counts per table, checksums of ledger/stock/folio data, `auditoria_eventos` count and hash of ordered rows); (2) rehearse the whole sequence on the copy and compare; (3) on the real database only after the owner's go: create control DB, run migration 0031, create `dms_p2_rt` and grants, `adopt-tenant`, import the owner's actor list into `legacy_actor_map` and set `equipos_integrantes.account_id`, activate the first OA by CLI; (4) compare baseline: only the documented additive changes differ. Rollback = restore the dump (proved on the copy).
- Legacy actors: `administradores` → OA of Tenant #1; others only if listed by the owner; unlisted actors get no access; ledger rows are never touched.
- Backups: one script `pg_dump -Fc` per database and a restore drill into an isolated database; frequency, retention, RPO/RTO are set when production exists (REQ-MIGR-008).

### 3.9 `X-Actor` retirement
`ActorHeader`/`get_current_actor(actor)` are replaced in `security.py`; no router or frontend call keeps sending the header as identity. Existing tests move to a login fixture (see §6). No transition flag survives in the end state (REQ-AUTHN-008). `main.py` comment and CORS `allow_headers` drop `X-Actor` and add `X-CSRF-Token`.

### 3.10 Public endpoints and docs
Public: `POST /api/v1/auth/login` and `GET /api/v1/health` (`{"status":"ok"}`). Everything else needs a session, including `/auth/logout`, `/auth/me`, `/auth/totp/verify`. `/docs`, `/redoc`, `/openapi.json` are enabled only when `P2_ENV=development`; the contract snapshot is exported by a script.

## 4. API contract to freeze (new endpoints; existing payloads unchanged)

| Endpoint | Notes |
|---|---|
| `POST /auth/login` `{login, password, persistent}` → `{account, role, organization, permissions, csrf_token, mfa_enrolled}` + cookie | generic 401 on any failure; 429 when throttled |
| `POST /auth/logout`, `GET /auth/me` | `/me` returns the same shape plus `elevated_until` |
| `POST /auth/totp/verify` `{code}` | opens the 5-minute elevation |
| `GET/POST /usuarios`, `PATCH /usuarios/{id}` (edit, activate/deactivate, role, Units) | `usuarios.admin`, MFA; tenant-scoped; E1–E9 enforced |
| `GET /permisos`, `PUT /permisos/{account_id}` | `permisos.admin`, MFA; only SZ/TC cells within ceilings |
| `GET /organizacion/auditoria` | `auditoria_org.ver`, filtered by the principal's organization |
| `GET/POST /plataforma/organizaciones`, `GET /plataforma/organizaciones/{id}` | `plataforma.admin`; POST inserts a provisioning request (MFA) |
| `PATCH /plataforma/organizaciones/{organizacion_id}/estado` | T21A; PA `plataforma.admin` + MFA; restricted `state`; central transaction only (§4.1) |
| `GET /plataforma/auditoria` | `auditoria_central.ver` |
| `GET /health` | public |
Errors keep the existing canonical shape (`AuthorizationError` → 403, new `AuthenticationError` → 401). Contract freeze = OpenAPI snapshot diff against the pre-S01 snapshot where every difference is an addition or the removal of the `X-Actor` header parameter; reviewed by `@arq-reviewer`, `@sec-ops`, `@dba-guard` before any frontend work.

**Listed owner-approved T25 exception (D-115, 2026-11-16; REQ-RBAC-011 / AC-RBAC-011.1):** removal of the automatically generated `422 HTTPValidationError` response is additionally approved for exactly these GET operations: `/api/v1/catalogo/categorias`, `/api/v1/catalogo/um`, `/api/v1/equipos`, `/api/v1/fibra`, `/api/v1/inventario/resumen-general`, `/api/v1/inventario/secciones`, `/api/v1/inventario/secciones/transferibles`. Their sole validated input was the retired mandatory `X-Actor` header; their paths, methods, operationIds and successful `200` schemas remain unchanged. This authorizes no other difference, behavioral change or restoration of `X-Actor`. Exact machine-readable scope: `t25.approved-exceptions.json`; owner decision and continuation: `docs/seasontasks.md` §E.55. This exception is not approval of T25, a contract freeze, or authorization of T26/frontend work.

### 4.1 Owner-approved T21A technical contract (D-101, not yet implemented)

Full route: **`PATCH /api/v1/plataforma/organizaciones/{organizacion_id}/estado`**. Body: exactly `{"state": "SUSPENDED"}` or `{"state": "ACTIVE"}`; required literal string, no null/coercion, `extra="forbid"`. Success is `200` with existing `OrganizationSummaryOut`, including committed state/timestamps and no routing secrets. The organization UUID selects a central administrative target, never an operational routing context.

| Condition | HTTP / code |
|---|---|
| Organization absent or malformed identifier | `404 ORGANIZATION_NOT_FOUND` (existing T19 convention) |
| Current/target pair is not one of the two transitions, including repeated same-state command | **`409 ORGANIZATION_STATE_CONFLICT`**; unchanged state, no additional successful transition event |
| Invalid/missing state, extra property or malformed body | `422`, existing validation envelope |
| Missing/invalid session | Existing `401` authentication contract |
| Authenticated OA/SZ/TC or insufficient permission | Existing `403 PERMISSION_DENIED` |
| PA without current elevation | Existing `403 MFA_REQUIRED` |
| CSRF/Origin rejection | Existing deterministic CSRF/Origin contract; no mutation |
| Control or audit persistence unavailable | Safe `503 SERVICE_UNAVAILABLE`; no successful mutation |

The route, `200` shape, rejected-repeat `409` response and **`ORGANIZATION_STATE_CONFLICT`** code are explicitly owner-approved technical decisions, not inferred pre-existing endpoints. Preserve the canonical error envelope, T19 routes and T20 E01–E04 compatibility exceptions. T25 must include this addition in its later contract freeze; documentation approval does not freeze the implementation.

## 5. Frontend (after the freeze; minimal)
`api.ts`: `withCredentials`, in-memory CSRF token on non-GET, remove `X-Actor`, on 401 clear the React Query cache and show login. New `AuthProvider` (`/auth/me`), `LoginPage` (no organization selector, no demo cards), `Header` shows the read-only organization indicator (upper left) and user/role (upper right), `Sidebar` adds «Configuración → Usuarios / Permisos» for OA and the platform panel for PA, hidden controls always backed by API denial. New screens: Usuarios, Permisos, Panel de plataforma (list/create organizations, provisioning state/result, central audit; no activation or recovery). Navigation stays the existing in-memory `NavigationContext`; no router library is added. Existing pages are untouched except handling 401/403 and hiding controls the role cannot use.

## 6. Test strategy
- **Environment:** one migrated template database per chain (tenant template from the 30-revision chain + 0031; control template), cloned with `CREATE DATABASE … TEMPLATE` into isolated databases (`dms_ctl_test`, `dms_t_a_test`, `dms_t_b_test`); `p2` and the existing `p2_test` are never reused for these.
- **Existing suite:** `conftest.py` creates control accounts and logs in for the three existing fixtures (`client`, `client_sin_scope`, `client_admin`) and `client_factory` (23 `X-Actor` occurrences in 10 files, `conftest.py` included; the fixtures centralize most). Mapping keeps each test's meaning: `admin-qa` → OA; `qa` → an SZ/TC test account with the permissions the test needs; `intruso` → account without grants. Every assertion that must change is listed in a diff for owner approval; no test is deleted or weakened (REQ-ISO-006).
- **New suites (by requirement):** auth/session/CSRF/throttle/TOTP; matrix-driven `AC-P09-A` over the real route inventory plus B–F; two-tenant isolation (overlapping identifiers, forged selectors, concurrency, fail-closed, pooled reuse); provisioning (idempotent, FAILED retains and blocks, CLI activation, role privileges, metadata-only verification); migrations (A ok / B fails, dry run, unexpected revision); `p2` rehearsal on a restored copy; static checks (no `SessionLocal` outside `db.py`, no destructive statements, no `localStorage` security state).
- **T21A acceptance:** use real PostgreSQL and authenticated runtime roles in disposable T6 infrastructure; follow the explicit security/lifecycle/session/concurrency/privilege checks in `tasks.md` T21A. Run its focused suite, related auth/routing/platform/provisioning/matrix regression, full backend, SQL and MyPy checks. Record B-008 as existing type-check failure, not PASS; preserve T21's 79-case evidence and add coverage for the new route. No application tests or databases are run by the governance-only amendment.
- **Commands (existing, from `README.md`):** `pytest tests/`, `pytest sql_tests/`, `mypy app/ tests/`, `pnpm vitest run`; plus `openspec validate --specs --strict` only if the CLI is authorized (see §8).

## 7. Order of implementation, contract freeze and risks

Order (details and dependencies in `tasks.md`): baseline → dependency/config → control DB → tenant revision + grants → provisioning and CLI → auth backend → tenancy → permissions/authorize → route adaptation → users/permissions/platform APIs → test harness and suites → `p2` rehearsal → **contract freeze** → frontend → final QA, evidence, owner acceptance request. The real `p2` cutover is an owner-gated step.

**D-101 insertion:** after T21's recorded execution, T21A completes the lifecycle omission before T22. T21A requires its approved technical dependencies and a new explicit implementation authorization. Only for T21A, T21's completed partial evidence may be used while T21 remains `AWAITING_OWNER_APPROVAL`; this waives no other dependency or acceptance gate. T22 requires T21 **and** T21A APPROVED, plus its original dependencies and separate authorization. T25 also explicitly depends on T21A. T22–T33 numbering, all T1–T20 approvals, T19 evidence and the remaining task scopes are preserved.

| Risk | Handling |
|---|---|
| Existing scoped actors lose access (narrowing by Q1–Q4) | Owner-supplied actor→role list; parity report; unlisted get none (REQ-RBAC-010) |
| In-place changes on `p2` | Additive migration only, dump + rehearsal on a restored copy, baseline equality, rollback by restore |
| Touching ~72 `ActorDep` sites | Not touched: replace the dependency functions and add one router-level dependency; handlers keep their calls |
| Test churn from `X-Actor` | Fixture-level migration; assertion changes need owner approval |
| CLI operator sees secrets | Accepted (infrastructure identity); hidden prompt, secret shown once, OS user audited |
| Lockout abuse | Short fixed lock, audited, generic responses |
| Argon2 wheel unavailable for the interpreter (3.12/3.14 seen in `__pycache__`) | Compatibility check before adding (T2); stop and report if it fails |
| Frontend breaks on 401 | Single interceptor + AuthProvider; vitest for the unauthenticated path |

## 8. Tooling and approvals
- **OpenSpec CLI:** `@fission-ai/openspec` latest 1.16.0 requires Node ≥ 22.12 (machine: v24.22.1); compatibility with `openspec.yaml` `1.0.0` and `schema: spec-driven` is unverified. Proposed, needing authorization: install into a temporary directory and run `openspec validate` on the change; otherwise it stays `NOT_RUN`.
- **Subagents:** use them only where they add technical value — `@dba-guard` for T4/T7/T8/T13/T24/T26 (control schema, roles, grants, migrations, `p2` cutover), `@sec-ops` for T9/T10/T14/T15/T16/T19 (sessions, TOTP, tenant resolution, authorization), `@arq-reviewer` at the contract freeze, `@tester` for the suites, `@qa-agent`/`@auditor` once at the end; frontend agents only after the freeze. In this tool the agents are manual-only, so orchestrator-perspective reviews are recorded as such.
- **Approval path:** Checkpoint B (this plan + `tasks.md`) → explicit implementation authorization → implementation → Checkpoint C (final acceptance) → archive.
